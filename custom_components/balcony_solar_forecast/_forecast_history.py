"""Compact history of published intraday forecasts attached to a nightly issue."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _parse_aware_issue_stamp
from .const import DATA_KEY_INTRADAY_SCALAR, STATUS_FRESH
from .core.bias import regime_matches
from .core.measurement_quality import power_watts
from .core.provenance import bounded_provenance, digest

_KEY = "intraday_history"
# A quarter-hour cadence needs at most 100 records even on a 25-hour day.
_MAX_POINTS = 100
_VALUE_KEYS = (
    "energy_today_kwh", "energy_today_kwh_ac", "power_now_w", "power_now_w_ac",
    DATA_KEY_INTRADAY_SCALAR,
)
_PANEL_WEATHER = "panel_weather"
_WEATHER_AGE = timedelta(seconds=90)
_WEATHER_VALUES = (
    "state", "reason", "forecast_class", "persistent_damping", "fog_likely", "forecast_generation",
)


def _stamp(value: object) -> datetime | None:
    return _parse_aware_issue_stamp(value) if isinstance(value, str) else None


def _archive_time(raw: dict[str, Any]) -> datetime | None:
    issued = _stamp(raw.get("issued_at"))
    archived = _stamp(raw.get("archived_at"))
    return max(issued, archived) if issued is not None and archived is not None else None


def _zone(value: object) -> tzinfo | None:
    if not isinstance(value, str):
        return None
    try:
        return dt_util.get_time_zone(value)
    except ValueError:
        return None


def _local_day(stamp: datetime, tz: tzinfo) -> date | None:
    try:
        return stamp.astimezone(tz).date()
    except (OverflowError, ValueError):
        return None


def _point(raw: object, not_before: datetime, day: date, tz: tzinfo) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    stamp = _stamp(raw.get("issued_at"))
    if stamp is None or stamp <= not_before or _local_day(stamp, tz) != day:
        return None
    point: dict[str, Any] = {"issued_at": stamp.isoformat()}
    for key in _VALUE_KEYS:
        value = raw.get(key)
        number = power_watts(value) if isinstance(value, (int, float)) else None
        if number is None or (key == DATA_KEY_INTRADAY_SCALAR and number == 0):
            return None
        point[key] = number
    return point


def _weather(
    raw: object, archived: datetime, issued: datetime, day: date, tz: tzinfo,
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    sampled = _stamp(raw.get("sampled_at"))
    captured = _stamp(raw.get("captured_at"))
    reference = _stamp(raw.get("reference_issued_at"))
    if (sampled is None or captured is None or reference is None
            or not reference <= sampled <= captured <= issued or sampled <= archived
            or issued - sampled > _WEATHER_AGE or _local_day(sampled, tz) != day):
        return None
    state, reason, forecast_class = (raw.get(key) for key in ("state", "reason", "forecast_class"))
    persistent, fog_likely = raw.get("persistent_damping"), raw.get("fog_likely")
    generation = raw.get("forecast_generation")
    if (state not in ("unknown", "warming_up", "steady", "common_change", "common_damping")
            or not isinstance(reason, str) or re.fullmatch(r"[a-z_]{1,64}", reason) is None
            or forecast_class not in ("unknown", "clear", "mixed", "overcast", "fog")
            or not isinstance(persistent, bool) or not isinstance(fog_likely, bool)
            or (persistent and state == "unknown")
            or (fog_likely and (not persistent or forecast_class != "fog"))
            or not isinstance(generation, str) or re.fullmatch(r"[1-9][0-9]{0,19}", generation) is None):
        return None
    regime = raw.get("forecast_regime")
    if "forecast_regime" in raw and (
        not regime_matches(forecast_class, regime) or (fog_likely and regime != "visibility_fog")
    ):
        return None
    return {
        **{key: raw[key] for key in _WEATHER_VALUES},
        **({"forecast_regime": regime} if regime is not None else {}),
        "sampled_at": sampled.isoformat(),
        "captured_at": captured.isoformat(),
        "reference_issued_at": reference.isoformat(),
    }


def _changed(point: dict[str, Any], previous: dict[str, Any]) -> bool:
    if any(point[key] != previous[key] for key in _VALUE_KEYS):
        return True
    weather = point.get(_PANEL_WEATHER, {})
    previous_weather = previous.get(_PANEL_WEATHER, {})
    return any(weather.get(key) != previous_weather.get(key) for key in (*_WEATHER_VALUES, "forecast_regime"))


def public(raw: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Return bounded, chronological rows with only the published fields."""
    history = raw.get(_KEY)
    if not isinstance(history, dict):
        return []
    points = history.get("points")
    zone = history.get("time_zone")
    if not isinstance(points, list) or zone != raw.get("issue_time_zone"):
        return []
    tz = _zone(zone)
    archived = _archive_time(raw)
    if tz is None or archived is None:
        return []
    last = archived
    clean = []
    for raw_point in points[-_MAX_POINTS:]:
        point = _point(raw_point, last, day, tz)
        if point is None:
            continue
        issued = datetime.fromisoformat(point["issued_at"])
        weather = _weather(raw_point.get(_PANEL_WEATHER), archived, issued, day, tz)
        if weather is not None:
            point[_PANEL_WEATHER] = weather
        if not clean or _changed(point, clean[-1]):
            clean.append(point)
            last = issued
    return clean


def record(coord, data: dict[str, Any]) -> None:
    """Attach the published values to an existing issue of the same configuration."""
    if data.get("status") != STATUS_FRESH:
        return
    issued = _stamp(data.get("issued_at"))
    computed = _stamp(data.get("computed_at"))
    zone = coord.hass.config.time_zone
    tz = _zone(zone)
    if tz is None or issued is None or computed is None or computed > issued:
        return
    day = _local_day(issued, tz)
    if day is None or _local_day(computed, tz) != day:
        return
    raw = coord._store.get_issued(day.isoformat())
    if not raw or raw.get("issue_time_zone") != zone:
        return
    previous_issue = _archive_time(raw)
    if previous_issue is None:
        return
    point = _point(data, previous_issue, day, tz)
    if point is None:
        return
    live_config = digest(coord._config_fingerprint())
    for provenance in (data.get("provenance"), raw.get("provenance")):
        if (bounded_provenance(provenance) or {}).get("config_sha256") != live_config:
            return
    history = raw.get(_KEY)
    if isinstance(history, dict) and history.get("time_zone") != zone:
        return
    observer = getattr(coord, "_panel_weather", None)
    if observer is not None:
        weather = _weather(observer.history_snapshot(), previous_issue, issued, day, tz)
        if weather is not None:
            point[_PANEL_WEATHER] = weather
    points = public(raw, day)
    if points and (issued <= datetime.fromisoformat(points[-1]["issued_at"]) or not _changed(point, points[-1])):
        return
    # Existing delayed saves and the final flush serialize this same issue
    # object. Intraday updates must not schedule their own writes (SPEC §16.3).
    # Also keep its identity for any shadow trial still in flight.
    raw[_KEY] = {"time_zone": zone, "points": [*points[-(_MAX_POINTS - 1):], point]}
