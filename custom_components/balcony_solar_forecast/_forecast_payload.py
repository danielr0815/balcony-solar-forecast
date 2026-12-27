"""Project one engine result onto public DC and AC curves, without HA state writes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ._dayahead import DayAhead
from ._glue_util import (
    _complete_local_days,
    _iso,
    _local_daily_kwh,
    _local_daily_kwh_ac,
    _round3,
    _slot_index_at,
)
from .const import (
    BAND_SOURCE_LEARNED,
    CORRECTION_SOURCE_NONE,
    DATA_KEY_BAND_SOURCE,
    DATA_KEY_CORRECTED_HOURLY_WH,
    DATA_KEY_CORRECTION_SOURCE,
    DATA_KEY_ENERGY_TODAY_AC_P10,
    DATA_KEY_QUANTILE_CURVES_AC,
    DATA_KEY_RAW_HOURLY_WH,
    FORECAST_RESP_KEY_P10,
    FORECAST_RESP_KEY_P50,
    FORECAST_RESP_KEY_P90,
    SLOT_HOURS,
)
from .core import ForecastResult
from .core.time_axis import complete_utc_hours


@dataclass(frozen=True)
class ForecastWindow:
    """One validity mask and calendar for both electrical bases."""

    result: ForecastResult
    now: datetime
    local_today: date
    hours: list[str]
    days: set[str]
    now_idx: int | None

    @classmethod
    def from_result(cls, result: ForecastResult, now: datetime) -> ForecastWindow:
        local_now = dt_util.as_local(now)
        local_today = local_now.date()
        invalid = result.invalid_weather_slots
        hours = sorted(_iso(hour) for hour in complete_utc_hours(result.slot_starts, invalid))
        days = _complete_local_days(result.slot_starts, invalid, local_now.tzinfo or UTC)
        return cls(result, now, local_today, hours, days, _slot_index_at(result.slot_starts, now))

    @property
    def today_complete(self) -> bool:
        return self.local_today.isoformat() in self.days

    def current_power(self, values: Sequence[float]) -> float | None:
        idx = self.now_idx
        if idx is None or idx >= len(values) or self.result.slot_starts[idx] in self.result.invalid_weather_slots:
            return None
        return round(values[idx], 1)

    def complete_hourly(self, values: Mapping[str, float]) -> dict[str, float]:
        # Four valid dark slots establish a known zero even if the engine omits it.
        return {hour: values.get(hour, 0.0) for hour in self.hours}


def slot_curve(
    result: ForecastResult, values: Sequence[float], scale: float, digits: int,
) -> dict[str, float]:
    return {
        _iso(start): round(value * scale, digits)
        for start, value in zip(result.slot_starts, values, strict=False)
        if start not in result.invalid_weather_slots
    }


def dc_payload(
    window: ForecastWindow, headlines: DayAhead, corrected_hourly: Mapping[str, float],
    provenance: dict[str, str],
) -> dict[str, Any]:
    """Project served DC values and preserve the distinct RAW hourly reference."""
    result, now = window.result, window.now
    invalid = result.invalid_weather_slots
    daily = {day: value for day, value in _local_daily_kwh(result).items() if day in window.days}
    corrected_complete = window.complete_hourly(corrected_hourly)
    raw_hourly = result.raw_hourly_wh or result.hourly_wh
    data: dict[str, Any] = {
        "power_now_w": window.current_power(result.total_watts),
        # Day-ahead (scalar-free) headline: stable across the day. The live
        # intraday nowcast stays in the watts/wh_period curve below, so on
        # the current day energy_today_kwh != sum(today's wh_period) by
        # design (they still match exactly for tomorrow/d2). See
        # DayAhead.dc_kwh for why.
        "energy_today_kwh": headlines.dc_kwh(result, now) if window.today_complete else None,
        "energy_tomorrow_kwh": _round3(
            daily.get((window.local_today + timedelta(days=1)).isoformat())
        ),
        "energy_d2_kwh": _round3(
            daily.get((window.local_today + timedelta(days=2)).isoformat())
        ),
        "watts": slot_curve(result, result.total_watts, 1.0, 1),
        "wh_period": slot_curve(result, result.total_watts, SLOT_HOURS, 2),
        "hourly_wh": corrected_complete,
        "daily_kwh": dict(daily),
        "slot_starts": [_iso(s) for s in result.slot_starts],
        "plane_watts": {
            pr.name: [
                None if start in invalid else round(watts, 1)
                for start, watts in zip(result.slot_starts, pr.watts, strict=False)
            ]
            for pr in result.plane_results
        },
        "computed_at": _iso(now),
        "provenance": provenance,
    }
    # --- v0.2/v0.3 additive learner keys ---
    data[DATA_KEY_RAW_HOURLY_WH] = window.complete_hourly(raw_hourly)
    data["invalid_weather_slots"] = [_iso(slot) for slot in sorted(result.invalid_weather_slots)]
    data["night_zero_slots"] = [_iso(slot) for slot in sorted(result.night_zero_slots)]
    data[DATA_KEY_CORRECTED_HOURLY_WH] = corrected_complete
    data[DATA_KEY_CORRECTION_SOURCE] = result.correction_source or CORRECTION_SOURCE_NONE
    data[DATA_KEY_BAND_SOURCE] = BAND_SOURCE_LEARNED
    return data


def ac_payload(
    window: ForecastWindow, headlines: DayAhead, meter_source: str | None,
) -> dict[str, Any]:
    """Project served AC values, optional bands and the publication's meter."""
    result, now = window.result, window.now
    daily_ac = {day: value for day, value in _local_daily_kwh_ac(result).items() if day in window.days}
    data: dict[str, Any] = {}
    data["power_now_w_ac"] = window.current_power(result.ac_watts)
    data["energy_today_kwh_ac"] = headlines.ac_kwh(result, now) if window.today_complete else None
    data["energy_tomorrow_kwh_ac"] = _round3(
        daily_ac.get((window.local_today + timedelta(days=1)).isoformat())
    )
    data["energy_d2_kwh_ac"] = _round3(
        daily_ac.get((window.local_today + timedelta(days=2)).isoformat())
    )
    data["watts_ac"] = slot_curve(result, result.ac_watts, 1.0, 1)
    data["wh_period_ac"] = slot_curve(result, result.ac_watts, SLOT_HOURS, 2)
    # Served 15-min AC BAND curves (SPEC §14.4): the wh_period_p10/p90
    # siblings on the AC base, from the engine's per-slot AC band watts.
    # Only when bands were issued this cycle — omitted otherwise (quantiles
    # off / cold start), mirroring DATA_KEY_QUANTILE_CURVES above.
    if result.ac_p10_watts:
        data["wh_period_ac_p10"] = slot_curve(result, result.ac_p10_watts, SLOT_HOURS, 2)
    if result.ac_p90_watts:
        data["wh_period_ac_p90"] = slot_curve(result, result.ac_p90_watts, SLOT_HOURS, 2)
    data["hourly_wh_ac"] = window.complete_hourly(result.ac_hourly_wh) if result.ac_watts else {}
    data["daily_kwh_ac"] = dict(daily_ac)
    # Bind the diagnostic comparison to this publication, even if the
    # site meter changes before the nightly snapshot is written.
    data["ac_meter_source"] = meter_source
    # AC band curves (Phase 2): {p10/p90: {iso_hour: Wh}} HOURLY, only present
    # when the engine issued AC bands this cycle (bands active); absent
    # otherwise so the AC band sensors degrade to unknown (no fake spread).
    quantile_curves_ac = _quantile_curves_ac(result, window.hours)
    if quantile_curves_ac:
        data[DATA_KEY_QUANTILE_CURVES_AC] = quantile_curves_ac
    # Daily AC P10 headline with the intraday scalar stripped asymmetrically
    # (FOR-7): the served band curve above keeps the scalar, but the P10 day
    # aggregate must not balloon under a spike. None when no AC band issued.
    data[DATA_KEY_ENERGY_TODAY_AC_P10] = headlines.ac_p10_kwh(
        result, now
    ) if window.today_complete else None
    return data


def quantile_curves(result: ForecastResult) -> dict[str, dict[str, float]]:
    """Build ``{p10/p50/p90: {iso_slot: Wh}}`` 15-min band curves from result.

    The engine populates ``p10_watts`` / ``p50_watts`` / ``p90_watts`` only
    when band_by_slot was applied (non-empty); each is aligned to
    ``result.slot_starts``. Convert instantaneous watts to per-slot Wh
    (w * SLOT_HOURS). Returns an empty dict when no bands were issued (quantiles
    off / cold start), so the caller omits DATA_KEY_QUANTILE_CURVES.
    """
    p10w = result.p10_watts
    p50w = result.p50_watts
    p90w = result.p90_watts
    if not p10w and not p50w and not p90w:
        return {}
    return {
        FORECAST_RESP_KEY_P10: slot_curve(result, p10w, SLOT_HOURS, 2),
        FORECAST_RESP_KEY_P50: slot_curve(result, p50w, SLOT_HOURS, 2),
        FORECAST_RESP_KEY_P90: slot_curve(result, p90w, SLOT_HOURS, 2),
    }


def _quantile_curves_ac(
    result: ForecastResult, hours: list[str],
) -> dict[str, dict[str, float]]:
    """Build ``{p10/p90: {iso_hour: Wh}}`` AC band curves from result.

    The engine populates ``ac_p10_hourly_wh`` / ``ac_p90_hourly_wh`` (HOURLY
    Wh, keyed by ISO-UTC hour, capped at the per-slot AC ceiling) only when
    AC bands were issued this cycle. ``ac_watts`` is the point forecast,
    not the empirical median; no separate AC-P50 curve is exposed.
    Returns an empty dict when no AC bands were issued (quantiles off / cold
    start), so the caller omits ``DATA_KEY_QUANTILE_CURVES_AC``.
    """
    p10 = result.ac_p10_hourly_wh
    p90 = result.ac_p90_hourly_wh
    if not result.ac_p10_watts and not result.ac_p90_watts:
        return {}
    return {
        FORECAST_RESP_KEY_P10: {hour: round(p10.get(hour, 0.0), 2) for hour in hours},
        FORECAST_RESP_KEY_P90: {hour: round(p90.get(hour, 0.0), 2) for hour in hours},
    }
