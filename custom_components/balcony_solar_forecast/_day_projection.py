"""Today's measured AC prefix plus the non-overlapping served AC forecast."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from math import fsum, isfinite

from homeassistant.util import dt as dt_util

from ._actuals import _five_minute_buckets, power_statistics, unexpected_dark_ac
from ._meter_bindings import ac_binding, usable_ac_binding
from .const import SLOT_MINUTES, STATUS_FRESH

_LOGGER = logging.getLogger(__name__)
_STEP = timedelta(minutes=5)
_SLOT = timedelta(minutes=SLOT_MINUTES)
_MAX_LAG = timedelta(minutes=15)


async def _read(hass, entity, start, end):
    from homeassistant.components.recorder import get_instance

    def query():
        stats = power_statistics(hass, start, end, {entity})
        return _five_minute_buckets(stats.get(entity), signed=True)

    return await get_instance(hass).async_add_executor_job(query)


async def prefix(coord, now, status, *, diagnostic=None):
    """Only contiguous, closed Recorder bins count. A stale tail is not a forecast."""
    def unavailable(reason):
        if diagnostic is not None:
            diagnostic["status"] = reason
        return None

    site = coord._site
    if status != STATUS_FRESH:
        return unavailable("weather_not_fresh")
    if not ac_binding(site):
        return unavailable("not_configured")
    entity = usable_ac_binding(site)
    if entity is None:
        return unavailable("measurement_bindings")
    tz = dt_util.get_time_zone(coord.hass.config.time_zone)
    if tz is None:
        return unavailable("invalid_time_zone")
    day = now.astimezone(tz).date()
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tz).astimezone(UTC)
    until = now.replace(minute=now.minute // 5 * 5, second=0, microsecond=0)
    if start >= until or start.minute % 5:
        return unavailable("no_closed_interval")
    source = coord._ac_comparison_source()
    try:
        async with asyncio.timeout(3):
            bins = await _read(coord.hass, entity, start, until)
        if source != coord._ac_comparison_source():
            return unavailable("source_changed")
        if unexpected_dark_ac(bins, site, start, until):
            return unavailable("unexpected_dark_ac")
        cursor = start
        wh = []
        sign = -1 if site.ac_actual_invert else 1
        while cursor < until:
            row = bins.get(cursor.replace(minute=0), {}).get(cursor.minute)
            if row is None:
                # A missing internal interval, malformed reading or duplicate
                # is never replaced with an estimate.
                if any(h + timedelta(minutes=m) >= cursor for h, samples in bins.items()
                       for m in samples):
                    return unavailable("internal_gap")
                break
            wh.append(sign * row[0] / 12)
            cursor += _STEP
        if not wh or now - cursor > _MAX_LAG:
            return unavailable("no_samples" if not wh else "stale_measurements")
        return source, day, cursor, end, fsum(wh)
    except TimeoutError:
        return unavailable("recorder_timeout")
    except Exception:
        _LOGGER.debug("No complete AC measurement prefix", exc_info=True)
        return unavailable("recorder_error")


def project(coord, data, prefix_data, now):
    """Split the current slot at both the Recorder watermark and publication."""
    if prefix_data is None or data.get("energy_today_kwh_ac") is None:
        return None
    source, day, cursor, end, measured = prefix_data
    if (source != coord._ac_comparison_source() or not cursor <= now < end
            or now - cursor > _MAX_LAG):
        return None
    curve = data["wh_period_ac"]
    start = cursor.replace(minute=cursor.minute // SLOT_MINUTES * SLOT_MINUTES)
    bridge = remaining = 0.0
    while start < end:
        wh = curve.get(start.isoformat())
        if type(wh) not in (int, float) or not isfinite(wh) or wh < 0:
            return None
        stop = min(start + _SLOT, end)
        bridge += wh * (max(timedelta(), min(stop, now) - max(start, cursor)) / _SLOT)
        remaining += wh * (max(timedelta(), stop - max(start, now)) / _SLOT)
        start += _SLOT
    return {
        "date": day.isoformat(), "measured_until": cursor.isoformat(),
        "as_of": now.isoformat(), "measured_wh": round(measured, 2),
        "estimated_gap_wh": round(bridge, 2), "remaining_wh": round(remaining, 2),
        "expected_kwh": round(max(0, measured + bridge + remaining) / 1000, 3),
    }
