"""Shared AC and DC label boundaries for recorder, bootstrap and diagnostics."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from ..const import (
    COLLAPSE_FORECAST_MIN_WH,
    COLLAPSE_MEASURED_MAX_FRAC,
    LABEL_FROZEN_MIN_REPEATS,
)
from . import solpos

if TYPE_CHECKING:
    from .types import SiteConfig


def power_watts(value: object, unit: str = "W", *, signed: bool = False) -> float | None:
    """Finite nonnegative watts; energy units and boolean states are invalid."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        watts = float(value)
    except (ValueError, OverflowError):
        return None
    if unit not in ("W", "kW") or not math.isfinite(watts) or (watts < 0.0 and not signed):
        return None
    normalized = watts * (1000.0 if unit == "kW" else 1.0)
    return normalized if math.isfinite(normalized) else None


def dc_power(value: object, unit: str = "W") -> float | None:
    """DC power never permits a negative signed meter convention."""
    return power_watts(value, unit)


def frozen_nonzero(values: Sequence[float]) -> bool:
    """Repeated positive hourly means indicate a stuck channel, unlike zero."""
    run = 1
    for previous, current in zip(values, values[1:], strict=False):
        run = run + 1 if current == previous and current != 0.0 else 1
        if run >= LABEL_FROZEN_MIN_REPEATS:
            return True
    return False


def frozen_hourly(hourly_means: Mapping[str, float]) -> bool:
    """Detect repeated positive means across consecutive observed UTC hours."""
    observations: list[tuple[datetime, float]] = []
    for key, value in hourly_means.items():
        try:
            stamp = datetime.fromisoformat(key)
        except ValueError:
            continue
        if stamp.tzinfo is not None:
            observations.append((stamp, value))
    run: list[float] = []
    previous: datetime | None = None
    step = timedelta(hours=1)
    for hour, value in sorted(observations):
        if previous is not None and hour - previous != step:
            if frozen_nonzero(run):
                return True
            run.clear()
        run.append(value)
        previous = hour
    return frozen_nonzero(run)


def production_collapsed(forecast_wh: float, measured_wh: float) -> bool:
    """Quarantine negligible production only against a meaningful forecast."""
    return (forecast_wh >= COLLAPSE_FORECAST_MIN_WH
            and measured_wh < COLLAPSE_MEASURED_MAX_FRAC * forecast_wh)


def power_source_problem(attributes: dict) -> str | None:
    """Validate explicit source metadata without treating unavailable as zero.

    Absent metadata is unknown (e.g. a temporarily unavailable registered sensor),
    not proof of unsuitable units. Recorder access remains a separate runtime
    capability; a measurement state_class alone cannot guarantee retention.
    """
    if attributes.get('unit_of_measurement') not in (None, 'W', 'kW'):
        return 'invalid_power_source'
    if attributes.get('device_class') not in (None, 'power'):
        return 'invalid_power_source'
    if attributes.get('state_class') not in (None, 'measurement'):
        return 'invalid_power_source'
    return None


FiveMinuteBuckets = dict[datetime, dict[int, tuple[float, float] | None]]


def unexpected_dark_ac(
    buckets: FiveMinuteBuckets, site: SiteConfig, start: datetime, end: datetime,
) -> bool:
    """Reject sustained apparent generation on a shared AC path, never subtract it.

    Three consecutive 15 W means exceed the 3 Wh pre-issue noise budget.
    Unlike the publication guard this also detects charging after issue.
    """
    step = timedelta(minutes=5)
    previous = None
    consecutive = 0
    sign = -1 if site.ac_actual_invert else 1
    for hour in sorted(buckets):
        for minute, sample in sorted(buckets[hour].items()):
            if sample is None or sign * sample[0] < 15:
                continue
            at = hour + timedelta(minutes=minute)
            if not start <= at <= end - step:
                continue
            if solpos.sun_position(at + step / 2, site.latitude, site.longitude)[1] > -7:
                continue
            consecutive = consecutive + 1 if previous is not None and at - previous == step else 1
            if consecutive == 3:
                return True
            previous = at
    return False


def ac_prefix(
    bins: FiveMinuteBuckets, start: datetime, until: datetime, *, invert: bool,
) -> tuple[datetime, list[float]] | None:
    """Return end and Wh per closed bin. The caller checks freshness before summing."""
    cursor = start
    wh = []
    sign = -1 if invert else 1
    while cursor < until:
        row = bins.get(cursor.replace(minute=0), {}).get(cursor.minute)
        if row is None:
            if any(h + timedelta(minutes=m) >= cursor for h, samples in bins.items() for m in samples):
                return None
            break
        wh.append(sign * row[0] / 12)
        cursor += timedelta(minutes=5)
    return cursor, wh
