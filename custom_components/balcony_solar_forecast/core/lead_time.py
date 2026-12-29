"""Passive evaluation of issued DC quarter-hours on identical UTC targets (SPEC §15.2)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from math import fsum
from typing import Any

from ..const import SLOT_HOURS, SLOT_MINUTES
from .intraday import quarter_observations
from .measurement_quality import FiveMinuteBuckets
from .solpos import sun_position

LEADS = (15, 30, 60, 120, 360, 1440)
QUARTER = timedelta(minutes=SLOT_MINUTES)
RETAIN_DAYS = 45


def cutoff(issued: datetime) -> datetime:
    """Anchor a publication in (cutoff - 15 min, cutoff], even across DST folds."""
    utc = issued.astimezone(UTC)
    floor = utc.replace(minute=utc.minute // SLOT_MINUTES * SLOT_MINUTES, second=0, microsecond=0)
    return floor if utc == floor else floor + QUARTER


def planned_starts(day: date, tz: tzinfo, latitude: float, longitude: float) -> list[str]:
    """Plan before observing the weather. Sleeping inverters leave real gaps."""
    start = datetime.combine(day, time(), tz).astimezone(UTC)
    stop = datetime.combine(day + timedelta(days=1), time(), tz).astimezone(UTC)
    slot = cutoff(start)
    plan = []
    while slot + QUARTER <= stop:
        if sun_position(slot + QUARTER / 2, latitude, longitude)[1] > 0:
            plan.append(slot.isoformat())
        slot += QUARTER
    return plan


def observed_energy(
    plan: Iterable[str], limits: Mapping[str, float], buckets: Mapping[str, FiveMinuteBuckets],
    *, previous: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Require the same physical set of modules as the site forecast in every bin."""
    if not limits or not buckets.keys() <= limits.keys():
        return {}
    channels = {name: (buckets.get(name, {}), limit) for name, limit in limits.items()}
    result = {}
    for key in plan:
        stamp = datetime.fromisoformat(key)
        measured, _ = quarter_observations(stamp, limits, channels)
        if measured.keys() == limits.keys():
            result[key] = round(fsum(measured.values()) * SLOT_HOURS, 6)
        elif previous and key in previous:
            # Expired statistics are no contradiction. A duplicate, invalid
            # extremum or explicitly rejected sample withdraws the whole pair.
            hour = stamp.replace(minute=0)
            contradicted = False
            for samples, limit in channels.values():
                row = samples.get(hour, {})
                for minute in range(stamp.minute, stamp.minute + SLOT_MINUTES, 5):
                    if minute in row:
                        sample = row[minute]
                        if sample is None or sample[1] > limit:
                            contradicted = True
            if not contradicted:
                result[key] = previous[key]
    return result


def _errors(pairs: list[tuple[float, float]]) -> dict[str, float | None]:
    if not pairs:
        return {"mae_wh": None, "bias_wh": None, "wape_pct": None}
    errors = [forecast - actual for forecast, actual in pairs]
    absolute = fsum(map(abs, errors))
    denominator = fsum(actual for _, actual in pairs)
    return {
        "mae_wh": round(absolute / len(pairs), 3),
        "bias_wh": round(fsum(errors) / len(pairs), 3),
        "wape_pct": round(100 * absolute / denominator, 3) if denominator else None,
    }


def _metrics(rows: list[tuple[dict, float]]) -> dict[str, Any]:
    """Decompose errors against the same measurements, never sum absolute effects."""
    return {
        "matched": len(rows),
        **{layer: _errors([(values[layer], actual) for values, actual in rows])
           for layer in ("raw_wh", "day_ahead_wh", "served_wh")},
    }


def summarize(days: Iterable[dict]) -> dict[str, Any]:
    """Give each lead its own availability and an additional all-leads intersection."""
    received: dict[int, int] = defaultdict(int)
    matched: dict[int, list] = defaultdict(list)
    paired: dict[int, list] = defaultdict(list)
    regimes: dict[int, dict[str, list]] = {lead: defaultdict(list) for lead in LEADS}
    planned = measured = 0
    for day in days:
        planned += len(day["planned"])
        actual = day["actual_wh"]
        measured += len(actual)
        targets: dict[str, dict[int, dict]] = defaultdict(dict)
        for issue in day["issues"].values():
            for lead_key, point in issue["targets"].items():
                lead = int(lead_key)
                received[lead] += 1
                targets[point["start"]][lead] = point
        for key, observed in actual.items():
            forecasts = targets[key]
            for lead, point in forecasts.items():
                pair = (point, observed)
                matched[lead].append(pair)
                regimes[lead][point["regime"]].append(pair)
                if len(forecasts) == len(LEADS):
                    paired[lead].append(pair)
    return {
        "basis": "DC", "interval_minutes": SLOT_MINUTES, "planned": planned, "measured": measured,
        "leads": {
            str(lead): {
                "captured": received[lead],
                "coverage_pct": round(100 * len(matched[lead]) / planned, 2) if planned else None,
                **_metrics(matched[lead]),
                "common_targets": _metrics(paired[lead]),
                "by_forecast_regime": {name: _metrics(rows) for name, rows in regimes[lead].items()},
            } for lead in LEADS
        },
    }
