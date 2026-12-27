"""Transient Intraday DC sampling. No coordinator state or publication here."""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import _actuals
from ._glue_util import _raw_power_now, _slot_index_at, _usable_power
from ._meter_bindings import conflicting_meters, dc_bindings
from .const import (
    CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC,
    INTRADAY_MAX_STEP_PER_TICK,
    INTRADAY_MIN_MODELED_WH,
    INTRADAY_MIN_SUN_ELEVATION_DEG,
    INTRADAY_NEUTRAL,
    INTRADAY_TRAILING_WINDOW_MINUTES,
    SLOT_HOURS,
    SLOT_MINUTES,
)
from .core import ForecastResult, SiteConfig, bias, clearsky, solpos
from .core.bias import IntradaySample
from .core.intraday import censored_sample, reference_power

_LOGGER = logging.getLogger(f"{__package__}.coordinator")


@dataclass(slots=True)
class IntradayTick:
    scalar: float
    samples: deque[IntradaySample]
    rearmed: bool


def advance(intraday: IntradayTick, now: datetime, sample: IntradaySample | None) -> None:
    """Advance only the staged ring. A missing measurement does not trim it."""
    if sample is not None:
        intraday.samples.append(sample)
        cutoff = now - timedelta(minutes=INTRADAY_TRAILING_WINDOW_MINUTES)
        while intraday.samples and intraday.samples[0].at < cutoff:
            intraday.samples.popleft()
    try:
        new_scalar = bias.compute_intraday_scalar(
            list(intraday.samples), now=now)
    except NotImplementedError:
        intraday.scalar = INTRADAY_NEUTRAL
    except Exception:  # pragma: no cover - defensive
        _LOGGER.debug("compute_intraday_scalar failed", exc_info=True)
        intraday.scalar = INTRADAY_NEUTRAL
    else:
        # Rate limit (SPEC §9.4): |new - prev| <= INTRADAY_MAX_STEP_PER_TICK
        # per 15-min recompute tick, so a full correction spreads over
        # ~1.5-2 h and one-tick jumps (live-observed 1.0 -> 0.38 in the
        # evening oscillation) become impossible. The reload start value
        # is INTRADAY_NEUTRAL, so the first tick moves at most one step.
        prev = intraday.scalar
        step = new_scalar - prev
        intraday.scalar = prev + max(
            -INTRADAY_MAX_STEP_PER_TICK, min(INTRADAY_MAX_STEP_PER_TICK, step))


def sun_elevation(site: SiteConfig, at: datetime) -> float:
    """The elevation gate and Haurwitz normalization share the slot midpoint."""
    midpoint = at + timedelta(minutes=SLOT_MINUTES / 2)
    return solpos.sun_position(midpoint, site.latitude, site.longitude)[1]


def clear_sky_wh(site: SiteConfig, at: datetime) -> float:
    return clearsky.haurwitz_ghi(sun_elevation(site, at)) * SLOT_HOURS


@dataclass(frozen=True, slots=True)
class SamplingBasis:
    """Pair a previous forecast with its own frozen θ, never the transient scalar."""

    site: SiteConfig
    result: ForecastResult
    factors: Mapping[datetime, float]

    def reference(self, now: datetime) -> dict[str, float]:
        idx = _slot_index_at(self.result.slot_starts, now)
        if idx is None:
            return {}
        theta = self.factors.get(self.result.slot_starts[idx], 1.0)
        return reference_power(self.result, idx, theta)

    def modeled_power(self, now: datetime, plane_names: set[str]) -> float:
        """Match usable DC ports. Only legacy results need a site RAW fallback."""
        return self._subset_power(now, plane_names, self.reference(now))

    def _subset_power(
        self, now: datetime, plane_names: set[str], reference: Mapping[str, float],
    ) -> float:
        if not reference:
            idx = _slot_index_at(self.result.slot_starts, now)
            theta = self.factors.get(self.result.slot_starts[idx], 1.0) if idx is not None else 1.0
            return _raw_power_now(self.result, now) * theta
        return sum(watts for name, watts in reference.items() if name in plane_names)

    def live_sample(self, now: datetime, measured: dict[str, float]) -> IntradaySample | None:
        """Use the same DC subset and pre-clip Slow × θ for censoring and k_c."""
        if not measured:
            return None
        measured_w, usable_planes = sum(measured.values()), set(measured)
        reference = self.reference(now)
        if censored_sample(reference, self.site.groups, measured_w, usable_planes, measured=measured):
            return None
        modeled_w = self._subset_power(now, usable_planes, reference)
        modeled_wh = modeled_w * SLOT_HOURS
        if modeled_wh < INTRADAY_MIN_MODELED_WH:
            return None
        measured_wh = measured_w * SLOT_HOURS

        cs_ref_wh = clear_sky_wh(self.site, now)
        if cs_ref_wh <= 0.0:
            return None
        return IntradaySample(
            at=now,
            measured_kc=measured_wh / cs_ref_wh,
            modeled_kc=modeled_wh / cs_ref_wh,
            modeled_wh=modeled_wh,
        )

    def recorder_samples(
        self, rows: dict[str, list[dict]], now: datetime,
    ) -> list[IntradaySample]:
        """Only complete closed slots with finite Slow power and three usable peaks."""
        result = self.result
        if not rows:
            return []
        conflicts = conflicting_meters(self.site)
        bindings = dc_bindings(self.site)
        channels = {
            plane.name: (
                _actuals._five_minute_buckets(rows[entity]),
                CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC * plane.wp,
            )
            for plane in self.site.planes
            if (entity := bindings.get(plane.name)) in rows and entity not in conflicts
        }
        now = dt_util.as_utc(now)
        cutoff = now - timedelta(minutes=INTRADAY_TRAILING_WINDOW_MINUTES)
        samples: list[IntradaySample] = []
        factors = self.factors
        for idx, stamp in enumerate(result.slot_starts):
            slot = dt_util.as_utc(stamp)
            if (slot < cutoff or slot + timedelta(minutes=SLOT_MINUTES) > now
                    or sun_elevation(self.site, slot) < INTRADAY_MIN_SUN_ELEVATION_DEG):
                continue
            theta = factors.get(stamp, 1.0)
            reference = {
                plane.name: plane.slow_watts[idx] * theta for plane in result.plane_results
                if idx < len(plane.slow_watts) and math.isfinite(plane.slow_watts[idx] * theta)
                and plane.slow_watts[idx] * theta >= 0
            }
            hour = slot.replace(minute=0)
            moments = range(slot.minute, slot.minute + SLOT_MINUTES, 5)
            measured: dict[str, float] = {}
            peaks: list[dict[str, float]] = [{}, {}, {}]
            for name in reference.keys() & channels.keys():
                buckets, max_w = channels[name]
                bins = [buckets.get(hour, {}).get(minute) for minute in moments]
                usable = [row for row in bins if row is not None and row[1] <= max_w]
                if len(usable) != len(peaks):
                    continue
                measured[name] = math.fsum(mean / len(peaks) for mean, _ in usable)
                for peak, (_, high) in zip(peaks, usable, strict=True):
                    peak[name] = high
            if not measured:
                continue
            names = set(measured)
            if any(censored_sample(reference, self.site.groups, sum(peak.values()), names, measured=peak)
                   for peak in peaks):
                continue
            modeled_wh = math.fsum(reference[name] for name in names) * SLOT_HOURS
            cs_ref_wh = clear_sky_wh(self.site, slot)
            if modeled_wh <= INTRADAY_MIN_MODELED_WH or cs_ref_wh <= 0.0:
                continue
            samples.append(IntradaySample(
                at=slot,
                measured_kc=math.fsum(measured.values()) * SLOT_HOURS / cs_ref_wh,
                modeled_kc=modeled_wh / cs_ref_wh,
                modeled_wh=modeled_wh,
            ))
        return samples


def read_live_actuals(hass: HomeAssistant, site: SiteConfig, now: datetime) -> dict[str, float]:
    """Keep channel identity until both dropout and saturation gates ran."""
    measured: dict[str, float] = {}
    bindings = dc_bindings(site)
    conflicts = conflicting_meters(site)
    for plane in site.planes:
        entity = bindings.get(plane.name)
        if entity is None or entity in conflicts:
            continue
        value = _usable_power(
            hass.states.get(entity), now,
            max_w=CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC * plane.wp,
        )
        if value is not None:
            measured[plane.name] = value
    return measured


async def read_port_stats(
    hass: HomeAssistant, entities: set[str], now: datetime,
) -> dict[str, list[dict]]:
    """Read all relevant short-term power series in one Recorder job."""
    from functools import partial

    now = dt_util.as_utc(now)
    end = now.replace(minute=now.minute - now.minute % SLOT_MINUTES, second=0, microsecond=0)
    start = now - timedelta(minutes=INTRADAY_TRAILING_WINDOW_MINUTES)
    try:
        from homeassistant.components.recorder import get_instance

        return await get_instance(hass).async_add_executor_job(partial(
            _actuals.power_statistics, hass, start, end, entities, signed=False,
        ))
    except Exception:  # Recorder may be unavailable.
        _LOGGER.debug("Intraday re-arm stats read failed", exc_info=True)
        return {}
