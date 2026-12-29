"""Bound and validate the optional forecast evidence without touching learner state."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .bias import regime_matches
from .lead_time import LEADS, RETAIN_DAYS, cutoff
from .measurement_quality import power_watts
from .provenance import digest

KEY = "forecast_leads"
_HASH = re.compile(r"[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,80}")
_SERIES = {"version", "model", "series", "binding", "zone", "limits"}
_DAY = {"identity", "planned", "issues", "actual_wh", "checked_at", "status"}
_POINT = {"start", "raw_wh", "day_ahead_wh", "served_wh", "cloud", "regime", "ghi", "dni", "dhi", "temp_c"}
_ISSUE = {"issued_at", "weather_at", "weather", "learner", "targets", "scalar", "features"}
_STATUSES = {"awaiting_measurements", "scored", "partial", "no_measurements",
             "production_collapse", "invalid_measurements"}


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo != UTC or parsed.isoformat() != value:
        raise ValueError("Noncanonical lead timestamp")
    return parsed


def valid_number(value: object, *, signed: bool = False) -> bool:
    return (isinstance(value, (float, int)) and power_watts(value, signed=signed) is not None
            and abs(value) <= 1e9)


def valid_issue(key: str, issue: dict, plan: set[str]) -> bool:
    if not isinstance(issue, dict) or issue.keys() != _ISSUE:
        return False
    at = _utc(issue["issued_at"])
    base = cutoff(at)
    if (issue["issued_at"] != key or _utc(issue["weather_at"]) > at
            or not _HASH.fullmatch(issue["weather"]) or not _HASH.fullmatch(issue["learner"])
            or not valid_number(issue["scalar"]) or issue["scalar"] <= 0):
        return False
    features = issue["features"]
    if features is not None:
        if not isinstance(features, dict) or features.keys() != {
            "feature_end", "feature_available_at", "reference_issued_at", "panel_ratio", "sum_ratio",
        }:
            return False
        end = _utc(features["feature_end"])
        if (_utc(features["reference_issued_at"]) > end
                or not at - timedelta(seconds=90) <= end <= _utc(features["feature_available_at"]) <= at):
            return False
        if not valid_number(features["panel_ratio"]) or (
            features["sum_ratio"] is not None and not valid_number(features["sum_ratio"])
        ):
            return False
    targets = issue["targets"]
    if not isinstance(targets, dict) or not targets or not targets.keys() <= set(map(str, LEADS)):
        return False
    for lead, point in targets.items():
        if not isinstance(point, dict) or point.keys() != _POINT:
            return False
        if (point["start"] not in plan or _utc(point["start"]) != base + timedelta(minutes=int(lead))
                or not regime_matches(point["cloud"], point["regime"])
                or not all(valid_number(point[k], signed=k == "temp_c")
                           for k in _POINT - {"start", "cloud", "regime"})):
            return False
    return True


def _valid_day(iso: str, day: dict) -> bool:
    if not isinstance(day, dict) or day.keys() != _DAY or day["status"] not in _STATUSES:
        return False
    identity = day["identity"]
    if (not isinstance(identity, dict) or identity.keys() != _SERIES
            or not all(_HASH.fullmatch(identity[k]) for k in ("series", "binding", "limits"))
            or not all(_TOKEN.fullmatch(identity[k]) for k in ("model", "version"))
            or not isinstance(identity["zone"], str) or len(identity["zone"]) > 80):
        return False
    tz = ZoneInfo(identity["zone"])
    planned, actual, issues = day["planned"], day["actual_wh"], day["issues"]
    if (not isinstance(planned, list) or not 1 <= len(planned) <= 100
            or planned != sorted(set(planned)) or not isinstance(actual, dict)
            or not actual.keys() <= set(planned) or not all(valid_number(v) for v in actual.values())
            or not isinstance(issues, dict) or len(issues) > len(LEADS) * len(planned)):
        return False
    local = date.fromisoformat(iso)
    if local.isoformat() != iso:
        return False
    for start in planned:
        stamp = _utc(start)
        if stamp != cutoff(stamp) or stamp.astimezone(tz).date() != local:
            return False
    if day["checked_at"] is None:
        if actual or day["status"] != "awaiting_measurements":
            return False
    elif day["status"] == "awaiting_measurements" or _utc(day["checked_at"]).astimezone(tz).date() <= local:
        return False
    if (day["status"] in ("scored", "partial")) != bool(actual):
        return False
    if (day["status"] == "scored") != (len(planned) == len(actual)):
        return False
    plan = set(planned)
    seen: set[tuple[str, str]] = set()
    for key, issue in issues.items():
        if not valid_issue(key, issue, plan):
            return False
        for lead, point in issue["targets"].items():
            pair = (lead, point["start"])
            if pair in seen:
                return False
            seen.add(pair)
    return True


def merge_issue(issues: dict[str, dict], incoming: dict) -> dict[str, dict]:
    """Select the last valid publication separately per target and keep its inputs."""
    at = _utc(incoming["issued_at"])
    base = cutoff(at)
    if incoming["issued_at"] in issues:
        return issues
    targets = dict(incoming["targets"])
    result = dict(issues)
    for key, previous in issues.items():
        previous_at = _utc(key)
        if cutoff(previous_at) != base:
            continue
        overlap = previous["targets"].keys() & targets.keys()
        if not overlap:
            continue
        if previous_at > at:
            for lead in overlap:
                targets.pop(lead)
            continue
        remaining = {lead: point for lead, point in previous["targets"].items() if lead not in overlap}
        if remaining:
            result[key] = {**previous, "targets": remaining}
        else:
            del result[key]
    if not targets:
        return issues
    result[incoming["issued_at"]] = {**incoming, "targets": targets}
    return result


def restore(raw: Any) -> dict[str, dict]:
    """A bad date cannot discard another date, the forecast cache or local learners."""
    if not isinstance(raw, dict):
        return {}
    clean: dict[str, dict] = {}
    for iso in sorted((k for k in raw if isinstance(k, str) and len(k) == 10), reverse=True):
        if len(clean) == RETAIN_DAYS:
            break
        item = raw[iso]
        try:
            if (isinstance(item, dict) and item.keys() == {"value", "checksum"}
                    and _valid_day(iso, item["value"])
                    and digest(item["value"]) == item["checksum"]):
                clean[iso] = item
        except (ValueError, KeyError, TypeError, OverflowError, OSError):
            continue
    return clean
