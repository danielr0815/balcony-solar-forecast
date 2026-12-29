"""Diagnostic AC comparison for complete local days, independent of DC coverage."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date, datetime, timedelta
from math import isfinite

from homeassistant.util import dt as dt_util

from ._generation import time_zone_state
from ._nightly import (
    _local_day_hour_keys,
    archived_day_matches_time_zone,
    has_fractional_utc_day_boundary,
)
from ._scoreboard_glue import (
    IssueTiming,
    issue_timing,
    save_scoreboard_state,
)
from .core.solpos import sun_position
from .core.types import AcDayScore, IssuedSnapshot

_LOGGER = logging.getLogger(__name__)

# A small signed-meter offset can integrate to a few Wh in deep darkness.
# This budget is for the entire pre-issue period, regardless of its length.
_PREISSUE_NOISE_MAX_WH = 3.0
_DARK_SAMPLE_MAX_ELEVATION_DEG = -7.0


def _preissue_production(coord, measured: dict[str, float], stamp: datetime) -> bool:
    positive = [(datetime.fromisoformat(hour), wh) for hour, wh in measured.items() if wh > 0]
    preissue = [(hour, wh) for hour, wh in positive if hour < stamp]
    if sum(wh for _, wh in preissue) > _PREISSUE_NOISE_MAX_WH:
        return True
    site = coord._site
    # Check the whole UTC hour, including a possible dawn after issue. The
    # one-degree margin below civil twilight covers solar motion within each
    # five-minute interval around its midpoint.
    return not all(
        sun_position(hour + timedelta(seconds=minute * 60 + 150), site.latitude, site.longitude)[1]
        <= _DARK_SAMPLE_MAX_ELEVATION_DEG
        for hour, _ in preissue
        for minute in range(0, 60, 5)
    )


def check_publication(coord, day: date, source: str) -> tuple[float, datetime] | str:
    """Same publication gates for the nightly score and an explicit historical review."""
    raw = coord._store.get_issued(day.isoformat())
    if not raw or not raw.get("ac_meter_source"):
        return "unverified_ac_binding"
    if raw.get("ac_meter_source") != source:
        return "ac_source_changed"
    snap = IssuedSnapshot.from_dict(raw)
    curve = snap.corrected_ac_hourly_wh
    # The AC archive has UTC hour totals only. At a fractional day boundary
    # they cannot establish the exact energy on either side of midnight.
    if has_fractional_utc_day_boundary(day):
        return "fractional_boundary"
    if not curve:
        return "missing_ac_curve"
    hours = _local_day_hour_keys(day)
    if curve.keys() != hours or raw["corrected_ac_hourly_wh"].keys() != hours:
        return "invalid_ac_curve"
    if (snap.weather_day_complete is not True or snap.complete_weather_hours is None
            or not all(snap.weather_hour_usable(h) for h in hours)):
        return "missing_weather_evidence"
    total = sum(curve.values())
    timing, stamp = issue_timing(coord, snap, day, additional_curves=(curve,))
    if timing is not IssueTiming.ELIGIBLE or stamp is None:
        return timing.value
    if not isfinite(total):
        return "invalid_ac_curve"
    return total, stamp


def _forecast(coord, day: date, source: str) -> tuple[float, datetime] | None:
    result = check_publication(coord, day, source)
    return None if isinstance(result, str) else result


async def assess_ac_day(coord, day: date) -> tuple[str, dict[str, float]] | None:
    """Return the signed Recorder read for calibration, even on a partial day."""
    meter = coord._inverter_cal_source()
    source = coord._ac_comparison_source()
    if not source or not coord._scoreboard_enabled:
        return None
    iso = day.isoformat()
    if not archived_day_matches_time_zone(coord, iso):
        return None
    now = dt_util.utcnow()
    zone = time_zone_state(coord, now)
    state = coord._scoreboard_state
    previous = state.ac_days.get(iso)
    publication = _forecast(coord, day, source)
    forecast = publication[0] if publication else None
    if previous is not None and previous.source == source:
        if previous.forecast_wh != forecast:
            # Newly arrived DC evidence can prove a once accepted issue late.
            days = dict(state.ac_days)
            del days[iso]
            save_scoreboard_state(coord, iso, replace(state, ac_days=days))
        else:
            save_scoreboard_state(coord, iso, state)  # retry a pending save
            return None
    if publication is None:
        return None
    forecast, stamp = publication
    try:
        measured = await coord._async_read_ac_actuals(day)
    except Exception:
        _LOGGER.warning("AC meter read failed for %s", iso, exc_info=True)
        return meter, {}
    if time_zone_state(coord, now) != zone or not archived_day_matches_time_zone(coord, iso):
        return None
    if coord._ac_comparison_source() != source or not coord._scoreboard_enabled:
        return meter, {}
    # Recheck the archive and take the latest ring after the Recorder await.
    if (measured and measured.keys() == _local_day_hour_keys(day)
            and _forecast(coord, day, source) == publication
            and not _preissue_production(coord, measured, stamp)):
        actual = sum(measured.values())
        if isfinite(actual) and actual >= 0:
            state = coord._scoreboard_state
            days = {**state.ac_days, iso: AcDayScore(source, actual, forecast)}
            keep = sorted(days)[-max(1, coord._scoreboard_window_days):]
            save_scoreboard_state(coord, iso, replace(state, ac_days={k: days[k] for k in keep}))
    return meter, measured
