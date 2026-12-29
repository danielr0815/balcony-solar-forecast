"""Measured DC history for display (SPEC §18.4), independent of label gates."""
from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime, timedelta

from .measurement_quality import FiveMinuteBuckets


def history_energy(
    buckets: FiveMinuteBuckets,
    hourly: Iterable[tuple[datetime, float | None]],
    start: datetime, end: datetime, limit_w: float,
) -> list[dict[str, int | float | None]]:
    """Integrate observed intervals without extrapolating across missing bins.

    An old hourly mean cannot prove how long the meter was reporting. Never
    substitute it for missing or damaged samples within an observed hour.
    """
    estimates: dict[datetime, float | None] = {}
    for hour, mean in hourly:
        if (start <= hour <= end - timedelta(hours=1)
                and not (hour.minute or hour.second or hour.microsecond)):
            estimates[hour] = mean if hour not in estimates else None

    result = []
    for hour in sorted(buckets.keys() | estimates.keys()):
        if hour < start or hour >= end:
            continue
        if hour in buckets:
            values = [
                sample[0] for minute, sample in buckets[hour].items()
                if sample is not None and sample[1] <= limit_w
                and hour + timedelta(minutes=minute + 5) <= end
            ]
            if not values:
                continue
            wh, samples = math.fsum(values) / 12, len(values)
        else:
            estimate = estimates[hour]
            if estimate is None or not 0 <= estimate <= limit_w:
                continue
            wh, samples = estimate, None
        result.append({"start": int(hour.timestamp() * 1000), "wh": wh, "samples": samples})
    return result
