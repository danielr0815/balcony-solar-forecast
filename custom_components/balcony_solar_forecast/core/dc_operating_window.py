"""Energy error over matched DC operating hours, independent of DayScore (SPEC §15.2)."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import fsum

from ..const import DAY_ACTUALS_MIN_DAYLIGHT_COVERAGE
from .measurement_quality import dc_power

# A short fragment can cover most of a very short winter day. Keep such
# fragments in the hourly diagnostic only.
_MIN_HOURS = 3


def _outage_in_window(module: dict, first: datetime, end: datetime) -> bool:
    """A brief outage can be hidden inside a valid five-minute statistic."""
    events = module.get("internal_transitions", ())
    if len(events) % 2:
        return True
    for down, up in zip(events[::2], events[1::2], strict=True):
        start, stop = datetime.fromisoformat(down["at"]), datetime.fromisoformat(up["at"])
        if (down["available"] is not False or up["available"] is not True
                or stop <= start or (start < end and stop > first)):
            return True
    return False


def window_day(report: dict) -> dict:
    """Classify a source- and time-verified report without extrapolating its edges."""
    n, expected = report["n"], report["expected"]
    quality = report["quality"]
    hours, missing = report["hours"], report["missing_hours"]
    modules = report["modules"].values()
    counts = {"n": n, "expected": expected}

    def exclude(reason: str) -> dict:
        return {"status": "excluded", "exclusion": reason, **counts}

    if quality == "internal_gap" or any(module["internal_gap"] for module in modules):
        return exclude("internal_gap")
    if quality == "low_coverage" or n < _MIN_HOURS or n < expected * DAY_ACTUALS_MIN_DAYLIGHT_COVERAGE:
        return exclude("low_coverage")
    if (quality not in ("complete_hours", "sleep_consistent", "unverified_edges")
            or len(set(hours)) != n or len(set(hours) | set(missing)) != expected
            or (quality == "complete_hours") != (not missing)
            or (quality == "sleep_consistent" and any(m.get("status") != quality for m in modules))):
        return exclude("invalid_review")
    first, last = min(hours), max(hours)
    if any(first <= h <= last for h in missing):
        return exclude("internal_gap")
    start = datetime.fromisoformat(first)
    end = datetime.fromisoformat(last) + timedelta(hours=1)
    # Pair status is shared, but transition timestamps belong only to the
    # affected port. With no timestamps at all, the outage cannot be located.
    flagged = [module for module in modules if module.get("status") == "internal_power_outage"]
    if ((flagged and not any(module.get("internal_transitions") for module in flagged))
            or any(_outage_in_window(module, start, end) for module in modules)):
        return exclude("internal_power_outage")
    forecast, measured = report["forecast_paired_wh"], report["paired_wh"]
    if any(type(wh) not in (int, float) or dc_power(wh) is None for wh in (forecast, measured)):
        return exclude("invalid_review")
    return {
        "status": "partial" if quality == "unverified_edges" else "scored",
        "quality": quality, **counts,
        "forecast_paired_wh": forecast, "paired_wh": measured, "error_wh": round(forecast - measured, 3),
    }


def window_summary(by_date: dict[str, dict]) -> dict:
    """Every admitted date has one vote, regardless of day length."""
    scored = {iso: row for iso, row in by_date.items() if row["status"] == "scored"}
    errors = [row["error_wh"] for row in scored.values()]
    return {
        "basis": "DC", "by_date": by_date, "days": len(errors),
        "first": min(scored, default=None), "latest": max(scored, default=None),
        "n": sum(row["n"] for row in scored.values()),
        "expected": sum(row["expected"] for row in scored.values()),
        "mae_wh": round(fsum(map(abs, errors)) / len(errors), 3) if errors else None,
        "bias_wh": round(fsum(errors) / len(errors), 3) if errors else None,
    }
