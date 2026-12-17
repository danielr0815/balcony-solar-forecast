"""Compact history of published intraday forecasts attached to a nightly issue."""

from __future__ import annotations

from datetime import date, datetime, tzinfo
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _parse_aware_issue_stamp
from .const import DATA_KEY_INTRADAY_SCALAR, STATUS_FRESH
from .core.measurement_quality import power_watts
from .core.provenance import bounded_provenance, digest

_KEY = "intraday_history"
# A quarter-hour cadence needs at most 100 records even on a 25-hour day.
_MAX_POINTS = 100
_VALUE_KEYS = (
    "energy_today_kwh", "energy_today_kwh_ac", "power_now_w", "power_now_w_ac",
    DATA_KEY_INTRADAY_SCALAR,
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


def _changed(point: dict[str, Any], previous: dict[str, Any]) -> bool:
    return any(point[key] != previous[key] for key in _VALUE_KEYS)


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
    last = _archive_time(raw)
    if tz is None or last is None:
        return []
    clean = []
    for raw_point in points[-_MAX_POINTS:]:
        point = _point(raw_point, last, day, tz)
        if point is not None and (not clean or _changed(point, clean[-1])):
            clean.append(point)
            last = datetime.fromisoformat(point["issued_at"])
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
    points = public(raw, day)
    if points and (issued <= datetime.fromisoformat(points[-1]["issued_at"]) or not _changed(point, points[-1])):
        return
    # Existing delayed saves and the final flush serialize this same issue
    # object. Intraday updates must not schedule their own writes (SPEC §16.3).
    # Also keep its identity for any shadow trial still in flight.
    raw[_KEY] = {"time_zone": zone, "points": [*points[-(_MAX_POINTS - 1):], point]}
