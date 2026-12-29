"""Prepare issued training data without mutating learner or store state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date

from homeassistant.util import dt as dt_util

from ._generation import generation_for, has_current_time_zone
from ._glue_util import _filter_hourly_to_local_day
from ._nightly_measurements import (
    has_daylight_weather_gap,
    metered_modeled_hourly,
)
from ._nightly_quality import _issued_matches_learning_basis
from .core import (
    IssuedSnapshot,
    PlaneHourlyModeled,
    ShademapState,
    learning_inputs,
    solpos,
)
from .core import bias as bias_mod
from .core import quantiles as quantiles_mod
from .core import shademap as shademap_mod
from .core.learning_inputs import DayAheadSample as _DayAheadSample


def cloud_class_by_hour(coord, iso: str) -> dict[str, str]:
    """Per-hour forecast cloud classes of the published weather generation."""
    return _hourly_learning_weather(coord, iso)[0]


def _hourly_learning_weather(
    coord, iso: str,
) -> tuple[dict[str, str], tuple[str, ...], tuple[str, ...], dict[str, str]]:
    generation = generation_for(coord, getattr(coord, "_last_result", None))
    if generation is None or not has_current_time_zone(coord, generation):
        return {}, (), (), {}
    return learning_inputs.hourly_weather_evidence(
        generation.site, generation.weather, generation.result, iso, generation.tz or UTC,
    )


def per_plane_modeled(
    coord, iso: str, *, covered_hours: set[str] | None = None,
) -> dict[str, PlaneHourlyModeled]:
    """Bind the timezone and the archive's optional UTC-hour coverage."""
    result = getattr(coord, "_last_result", None)
    generation = generation_for(coord, result)
    if generation is not None and not has_current_time_zone(coord, generation):
        return {}
    site = generation.site if generation is not None else coord._site
    tz = generation.tz if generation is not None else dt_util.get_time_zone(coord.hass.config.time_zone)
    return learning_inputs.per_plane_modeled(site, result, iso, tz or UTC, covered_hours=covered_hours)


def day_ahead_samples(coord, raw_hourly: dict[str, float], actuals: dict, snap: IssuedSnapshot,
                      site_measured_hourly: dict[str, float] | None) -> list[_DayAheadSample]:
    """Build samples against the original slow curve with production solar bins."""
    site = getattr(coord, "_site", None)
    if site is None:
        return []
    return learning_inputs.day_ahead_samples(site, raw_hourly, actuals, snap, site_measured_hourly,
                                            day_part=coord._day_part_for_hourkey)


def day_part_for_hourkey(coord, hkey: str) -> str | None:
    """SOLAR day part for an ISO-UTC hour key (core/bias.day_part_for_solar).

    Bins by APPARENT SOLAR time (solpos.hours_from_solar_noon at the hour
    START, longitude from the site), NOT the wall clock — so training uses the
    SAME solar boundary the coordinator applies (v0.19). If the site longitude
    is somehow unavailable, falls back to the legacy local-clock binning so
    training still runs rather than dropping every sample.
    """
    dt = dt_util.parse_datetime(hkey)
    if dt is None:
        return None
    lon = getattr(getattr(coord, "_site", None), "longitude", None)
    if lon is not None:
        hfn = solpos.hours_from_solar_noon(dt_util.as_utc(dt), lon)
        return bias_mod.day_part_for_solar(hfn)
    return bias_mod.day_part_for_hour(dt_util.as_local(dt).hour)


def train_channel(coord, state: ShademapState, channel: str, modeled: PlaneHourlyModeled,
                  measured_by_hour: dict[str, float], *,
                  censored_hours: set[str] | None = None) -> tuple[ShademapState, bool]:
    """Production and replay share the identical issued beam-reference trainer."""
    return learning_inputs.train_channel(
        coord._site, state, channel, modeled, measured_by_hour, censored_hours=censored_hours,
    )


def quantile_samples(coord, day: date) -> list[quantiles_mod.QuantileSample]:
    """Pair issued corrected DC energy with complete hours on the metered subset."""
    iso = day.isoformat()
    issued = coord._store.get_issued(iso)
    if not issued or not _issued_matches_learning_basis(coord, issued):
        return []
    snap = IssuedSnapshot.from_dict(issued)
    if coord._issued_after_cutoff(snap, day):
        return []
    corrected_hourly = _filter_hourly_to_local_day(
        snap.corrected_hourly_wh or snap.raw_hourly_wh, iso
    )
    if not corrected_hourly:
        return []
    # Teilmengen-Regel: modeled side restricted to the metered planes; None
    # means the comparison is impossible (no metered plane / legacy snapshot
    # on a partially metered site) -> the day is skipped, never poisoned.
    corrected_hourly = metered_modeled_hourly(
        coord, snap, corrected_hourly, layer="corrected"
    )
    if corrected_hourly is None:
        return []
    hourly_actuals = coord._store_hourly_actuals(iso)
    measured_hourly = coord._site_measured_hourly(iso, hourly_actuals)
    if not measured_hourly:
        return []

    samples: list[quantiles_mod.QuantileSample] = []
    for hkey, corrected_wh in corrected_hourly.items():
        if hkey not in measured_hourly or not snap.weather_hour_usable(hkey):
            continue
        part = coord._day_part_for_hourkey(hkey)
        if part is None:
            continue
        cc = snap.training_cloud_class(hkey)
        if cc is None:
            continue
        samples.append(
            quantiles_mod.QuantileSample(
                cloud_class=cc,
                day_part=part,
                measured_wh=float(measured_hourly[hkey]),
                corrected_wh=float(corrected_wh),
            )
        )
    return samples


def day_ahead_training_samples(
    coord, iso: str, issued: dict, actuals: dict,
) -> list[_DayAheadSample]:
    """Prepare slow-only observations, retaining the legacy daily-only fallback."""
    snap = IssuedSnapshot.from_dict(issued)
    day = date.fromisoformat(iso)
    if coord._issued_after_cutoff(snap, day) or has_daylight_weather_gap(coord, snap, day):
        return []
    # The modeled side of the day-ahead RLS is the SLOW-ONLY curve (shademap ∘
    # physics, no day-ahead factor) rather than pure raw (B2/SCT-3): theta is
    # APPLIED on top of the shademap-corrected curve, so training it against pure
    # raw would double-correct the same shading error once the shademap learns.
    # slow_only is {} when the slow layer is inactive (slow-only == raw) or on a
    # legacy snapshot -> fall back to raw (then corrected) so the RLS still trains.
    # Defense-in-depth: an old-code snapshot's rings can span 4 days; slice the
    # modeled curve to the training day before aggregating (FIX-2).
    raw_hourly = _filter_hourly_to_local_day(
        snap.slow_only_hourly_wh or snap.raw_hourly_wh or snap.corrected_hourly_wh,
        iso,
    )
    if not raw_hourly:
        return []
    # Prefer TRUE per-hour measured site energy (from the hourly-actuals
    # ring): it gives an independent per-part signal AND real per-part cloud
    # conditioning. Fall back to the daily-apportioned path only when hourly
    # actuals are absent.
    hourly_actuals = coord._store_hourly_actuals(iso)
    site_measured_hourly = coord._site_measured_hourly(iso, hourly_actuals)
    if hourly_actuals and site_measured_hourly is None:
        # Hourly records exist, but no hour is complete across every measured
        # channel. Falling back to the daily total here would silently turn an
        # incomplete recorder day into a valid label.
        return []
    return coord._day_ahead_samples(
        raw_hourly, actuals, snap, site_measured_hourly
    )


@dataclass(frozen=True)
class ShademapInput:
    """One plane's issued reference, DC measurements and excluded hours."""

    channel: str
    modeled: PlaneHourlyModeled
    measured_by_hour: dict[str, float]
    censored_hours: set[str]


def shademap_inputs(coord, iso: str, issued: dict) -> list[ShademapInput]:
    """Apply the daily RAW gate, then exclude clipping and snow per channel."""
    snap = IssuedSnapshot.from_dict(issued)
    day = date.fromisoformat(iso)
    if coord._issued_after_cutoff(snap, day) or has_daylight_weather_gap(coord, snap, day):
        return []
    if not snap.per_plane:
        return []  # v0.1 issued or engine breakdown absent: nothing to train
    hourly_actuals = coord._store_hourly_actuals(iso)
    if not hourly_actuals:
        return []
    # Measured-side clearness gate at the DAY level: reject days the forecast
    # called clear but reality was overcast (a transient weather bust must
    # not darken a geometric bin, SPEC §9.1). Uses the RAW gated modeled total
    # (the forecast the engine issued) vs the measured site total.
    if not coord._day_is_measured_clear(iso, snap, hourly_actuals):
        return []
    censored = shademap_mod.censored_actual_hours(coord._site.groups, hourly_actuals)
    for channel, hours in coord._store.actuals_shademap_clip_hours(iso).items():
        censored.setdefault(channel, set()).update(hours)
    samples = []
    for channel, modeled in snap.per_plane.items():
        measured_by_hour = hourly_actuals.get(channel)
        if not measured_by_hour:
            continue
        samples.append(ShademapInput(
            channel, modeled, measured_by_hour,
            censored.get(channel, set()).union(snap.snow_hours),
        ))
    return samples
