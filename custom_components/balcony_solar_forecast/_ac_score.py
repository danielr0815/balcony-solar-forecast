"""Diagnostic AC comparison for complete local days, independent of DC coverage."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date, datetime
from math import isfinite

from ._nightly import _local_day_hour_keys, has_fractional_utc_day_boundary
from ._scoreboard_glue import (
    _effective_issue_time,
    issued_after_cutoff,
    save_scoreboard_state,
)
from .core.types import AcDayScore, IssuedSnapshot

_LOGGER = logging.getLogger(__name__)


def _forecast(coord, day: date, source: str) -> tuple[float, datetime] | None:
    raw = coord._store.get_issued(day.isoformat())
    if not raw or raw.get("ac_meter_source") != source:
        return None
    snap = IssuedSnapshot.from_dict(raw)
    curve = snap.corrected_ac_hourly_wh
    # The AC archive has UTC hour totals only. At a fractional day boundary
    # they cannot establish the exact energy on either side of midnight.
    if (not curve or snap.weather_day_complete is not True
            or snap.complete_weather_hours is None or has_fractional_utc_day_boundary(day)
            or issued_after_cutoff(coord, snap, day)):
        return None
    hours = _local_day_hour_keys(day)
    if (curve.keys() != hours or raw["corrected_ac_hourly_wh"].keys() != hours
            or not all(snap.weather_hour_usable(h) for h in hours)):
        return None
    total = sum(curve.values())
    stamp = _effective_issue_time(snap)
    if stamp is None or not isfinite(total):
        return None
    if any(wh > 0 and datetime.fromisoformat(h) < stamp for h, wh in curve.items()):
        return None
    return total, stamp


async def assess_ac_day(coord, day: date) -> tuple[str, dict[str, float]] | None:
    """Return the signed Recorder read for calibration, even on a partial day."""
    meter = coord._inverter_cal_source()
    source = coord._ac_comparison_source()
    if not source or not coord._scoreboard_enabled:
        return None
    iso = day.isoformat()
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
    if coord._ac_comparison_source() != source or not coord._scoreboard_enabled:
        return meter, {}
    # Recheck the archive and take the latest ring after the Recorder await.
    if (measured and measured.keys() == _local_day_hour_keys(day)
            and _forecast(coord, day, source) == publication
            and not any(wh > 0 and datetime.fromisoformat(h) < stamp for h, wh in measured.items())):
        actual = sum(measured.values())
        if isfinite(actual) and actual >= 0:
            state = coord._scoreboard_state
            days = {**state.ac_days, iso: AcDayScore(source, actual, forecast)}
            keep = sorted(days)[-max(1, coord._scoreboard_window_days):]
            save_scoreboard_state(coord, iso, replace(state, ac_days={k: days[k] for k in keep}))
    return meter, measured
