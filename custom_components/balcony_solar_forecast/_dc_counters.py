"""Read paired Hoymiles port counters as a firmware-side energy reference."""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import fsum
from typing import Literal

from homeassistant.helpers import entity_registry as er

from ._actuals import _five_minute_buckets
from .const import CHANNEL_PLAUSIBILITY_MAX_WP_FRAC
from .core.provenance import digest

_LOGGER = logging.getLogger(__name__)

# Verified against inverter AC output on this measurement chain; the counters
# follow the firmware's derived AC output. Never apply this to actual DC power.
FIRMWARE_FACTOR = 0.9472
BASIS = "hoymiles_firmware_ac_estimate"
_PLATFORM = "hoymiles_wifi"
_POWER_ID = re.compile(r"(hoymiles_[^\s]+_pv_data\[\d+\])\.power")
_SYNC_TOLERANCE = timedelta(seconds=2)
_WAKE_WINDOW = timedelta(minutes=5)


@dataclass(frozen=True)
class CounterBinding:
    daily: str
    total: str
    source: str
    valid_from: datetime


@dataclass(frozen=True)
class CounterDay:
    wh: int
    # The first measured increment lies after the lower bound and by the
    # upper bound. Even a rounded counter cannot locate it more precisely.
    first_increment_after: datetime | None
    first_increment_by: datetime | None
    last_increment_by: datetime | None = None


@dataclass(frozen=True)
class PowerSpan:
    """Observed DC integral, with no imputed energy outside the reporting span."""

    wh: float | None = None
    samples: int = 0
    start: datetime | None = None
    end: datetime | None = None

    def comparison(self, counter: CounterDay | None) -> dict:
        if not counter or not counter.wh or self.wh is None or self.start is None or self.end is None:
            return {}
        # A counter cannot locate an increment more precisely than the two
        # bracketing readings. Do not compare an arbitrary daytime fragment.
        if (counter.first_increment_after is None or counter.last_increment_by is None
                or self.start > counter.first_increment_after or self.end <= counter.last_increment_by):
            return {}
        missing = (self.end - self.start) // timedelta(minutes=5) - self.samples
        if missing:
            return {"internal_missing_samples": missing}
        return {
            "internal_missing_samples": 0,
            "observed_dc_minus_counter_wh": round(self.wh - counter.wh, 3),
            "counter_to_observed_dc": round(counter.wh / self.wh, 5) if self.wh > 0 else None,
        }


@dataclass(frozen=True)
class CounterRead:
    observations: dict[str, CounterDay]
    integrated: dict[str, PowerSpan]
    power_error: Literal["recorder_error"] | None = None


def resolve_bindings(hass, powers: dict[str, str]) -> dict[str, CounterBinding]:
    """Resolve the installed platform's same-device, same-port Registry entries."""
    if er.DATA_REGISTRY not in getattr(hass, "data", {}):
        return {}
    registry = er.async_get(hass)
    counts = Counter(powers.values())
    result = {}
    for module, entity_id in powers.items():
        power = registry.async_get(entity_id)
        if (counts[entity_id] != 1 or power is None or power.platform != _PLATFORM
                or power.device_id is None or power.config_entry_id is None
                or power.disabled or power.unit_of_measurement != "W"
                or power.original_device_class != "power"):
            continue
        match = _POWER_ID.fullmatch(power.unique_id)
        if match is None:
            continue
        prefix = match[1]
        daily_id = registry.async_get_entity_id("sensor", _PLATFORM, prefix + ".energy_daily")
        total_id = registry.async_get_entity_id("sensor", _PLATFORM, prefix + ".energy_total")
        if not daily_id or not total_id or daily_id == total_id:
            continue
        daily = registry.async_get(daily_id)
        total = registry.async_get(total_id)
        if not all(
            entry is not None and not entry.disabled
            and entry.platform == _PLATFORM
            and entry.unique_id == prefix + suffix
            and entry.device_id == power.device_id and entry.config_entry_id == power.config_entry_id
            and entry.unit_of_measurement == "Wh" and entry.original_device_class == "energy"
            and (entry.capabilities or {}).get("state_class") == "total_increasing"
            for entry, suffix in ((daily, ".energy_daily"), (total, ".energy_total"))
        ):
            continue
        entries = (power, daily, total)
        source = digest(tuple(
            (entry.entity_id, entry.id, entry.unique_id, entry.device_id,
             entry.config_entry_id, entry.unit_of_measurement, entry.created_at.isoformat())
            for entry in entries
        ))
        result[module] = CounterBinding(
            daily_id, total_id, source, max(entry.modified_at for entry in entries),
        )
    return result


async def read(hass, bindings: dict[str, CounterBinding], powers: dict[str, str], wp, bounds) -> CounterRead:
    """Fetch and reduce state transitions and power buckets in Recorder."""
    from homeassistant.components.recorder import get_instance, history

    from ._actuals import power_statistics

    before, start, end, after = bounds
    entities = sorted({entity for binding in bindings.values() for entity in (binding.daily, binding.total)})
    hours = (end - start).total_seconds() / 3600

    def collect() -> CounterRead:
        counters = history.get_significant_states(
            hass, before, after, entity_ids=entities, include_start_time_state=False,
            significant_changes_only=False,
        )
        observations = {
            module: observation
            for module, binding in bindings.items()
            if (observation := measure(binding, counters, bounds,
                                       hours * wp[module] * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC)) is not None
        }
        if not powers:
            return CounterRead(observations, {})
        # The paired firmware counters have their own proof. An optional DC
        # diagnostic can fail even when that proof is complete.
        try:
            power = power_statistics(hass, start, end, set(powers.values()))
            integrated = {
                module: integrate_power(power.get(entity), start, end, wp[module])
                for module, entity in powers.items()
            }
        except Exception:
            _LOGGER.debug("Could not read integrated DC power for counter comparison", exc_info=True)
            return CounterRead(observations, {}, "recorder_error")
        return CounterRead(observations, integrated)

    return await get_instance(hass).async_add_executor_job(collect)


def integrate_power(rows, start: datetime, end: datetime, wp: float) -> PowerSpan:
    """Integrate only measured, bounded five-minute samples for plain diagnostics."""
    step = timedelta(minutes=5)
    usable = {}
    for hour, samples in _five_minute_buckets(rows).items():
        for minute, sample in samples.items():
            at = hour + timedelta(minutes=minute)
            if (start <= at and at + step <= end and sample is not None
                    and sample[1] <= wp * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC):
                usable[at] = sample[0] / 12
    if not usable:
        return PowerSpan()
    return PowerSpan(fsum(usable.values()), len(usable), min(usable), max(usable) + step)


def _events(rows, entity_id, bounds, valid_from):
    """Split actual Recorder events into the preceding, target and following day."""
    before, start, end, after = bounds
    days = ([], [], [])
    previous = before
    for row in rows:
        stamp = row.last_updated
        if stamp.tzinfo is None or row.entity_id != entity_id:
            return None
        stamp = stamp.astimezone(UTC)
        if not before < stamp < after or stamp <= previous:
            return None
        previous = stamp
        if stamp < valid_from:
            continue
        index = 0 if stamp < start else 1 if stamp < end else 2
        if row.state == "unavailable":
            days[index].append((stamp, None))
            continue
        if (not row.state.isascii() or not row.state.isdecimal() or len(row.state) > 12
                or row.attributes.get("unit_of_measurement") != "Wh"
                or row.attributes.get("device_class") != "energy"
                or row.attributes.get("state_class") != "total_increasing"):
            return None
        days[index].append((stamp, int(row.state)))
    return days


def _span(events, zero):
    """Keep distinct increments and locate a brief, unchanged restart at wake."""
    values = []
    outage = None
    wake_gap = None
    for at, value in events:
        if value is None:
            if values and outage is None:
                outage = at
            continue
        if outage is not None:
            if (wake_gap is not None or not value == values[-1][1] == zero
                    or at - values[0][0] > _WAKE_WINDOW):
                return None
            wake_gap = outage, at
            outage = None
        if values and value < values[-1][1]:
            return None
        if not values or value != values[-1][1]:
            values.append((at, value))
    return (values, wake_gap) if values else None


def _same_increments(daily, total, zero):
    return len(daily) == len(total) and all(
        dv == tv - zero and abs(dt - tt) <= _SYNC_TOLERANCE
        for (dt, dv), (tt, tv) in zip(daily, total, strict=True)
    )


def measure(binding: CounterBinding, history, bounds, max_wh: float) -> CounterDay | None:
    """Prove the day's reset, matched counter increments, and both boundaries."""
    daily = _events(history.get(binding.daily, ()), binding.daily, bounds, binding.valid_from)
    total = _events(history.get(binding.total, ()), binding.total, bounds, binding.valid_from)
    if daily is None or total is None:
        return None
    _, start, _, _ = bounds
    _, daily_day, daily_next = daily
    total_previous, total_day, total_next = total
    previous = next((value for _, value in reversed(total_previous) if value is not None), None)
    if previous is None:
        return None
    daily_span, total_span = _span(daily_day, 0), _span(total_day, previous)
    if daily_span is None or total_span is None:
        return None
    day_updates, daily_gap = daily_span
    total_updates, total_gap = total_span
    # The daily zero and unchanged lifetime value must bracket the same
    # brief wake interruption. An outage after any increment is ambiguous.
    if (bool(daily_gap) != bool(total_gap)
            or (daily_gap and total_gap and any(
                abs(a - b) > _SYNC_TOLERANCE for a, b in zip(daily_gap, total_gap, strict=True)
            ))):
        return None
    # The first paired update after the following midnight must reconcile with
    # this day's final total, even if the inverter sleeps through midnight.
    next_daily = next(((at, v) for at, v in daily_next if v is not None), None)
    next_total = next(((at, v) for at, v in total_next if v is not None), None)
    if (next_daily is None or next_total is None
            or not _same_increments(day_updates, total_updates, previous)
            or not _same_increments([next_daily], [next_total], total_updates[-1][1])):
        return None
    maximum = day_updates[-1][1]
    if maximum > max_wh:
        return None
    first = next((stamp for stamp, value in day_updates if value > 0), None)
    zero = max((stamp for stamp, value in daily_day if value == 0), default=start)
    last = next((stamp for stamp, value in day_updates if value == maximum), None)
    return CounterDay(maximum, zero if first else None, first, last if first else None)
