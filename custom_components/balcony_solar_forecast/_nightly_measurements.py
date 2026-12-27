"""Local-day coverage, meter identity and comparable DC energy for training and scoring."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta, tzinfo

from homeassistant.util import dt as dt_util

from ._actuals import _daylight_hour_keys_in_local_day, _next_utc_hour_boundary
from ._glue_util import issue_time_zone_matches
from ._meter_bindings import (
    conflicting_meters,
    dc_bindings,
    meter_id,
)
from .const import SLOT_MINUTES
from .core import (
    IssuedSnapshot,
    learning_inputs,
    solpos,
)
from .core.measurement_quality import dc_power


def archived_day_matches_time_zone(coord, iso: str) -> bool:
    issued = coord._store.get_issued(iso)
    return not issued or issue_time_zone_matches(coord, issued.get("issue_time_zone"))


def _actuals_need_refresh(coord, day: date) -> bool:
    iso = day.isoformat()
    if not archived_day_matches_time_zone(coord, iso):
        return False
    hourly = coord._store.get_hourly_actuals(iso) or {}
    expected = _local_day_hour_keys(day)
    if has_fractional_utc_day_boundary(day):
        # The leading local-day segment belongs to the previous UTC hour and
        # can arrive independently of the hourly coverage map.
        return True
    return any(
        plane.actual_entity and not expected.issubset(hourly.get(plane.name, {}))
        for plane in coord._site.planes
    )


def _local_day_bounds(day: date) -> tuple[datetime, datetime]:
    start = dt_util.start_of_local_day(datetime.combine(day, datetime.min.time()))
    end = dt_util.start_of_local_day(
        datetime.combine(day + timedelta(days=1), datetime.min.time())
    )
    return start, end


def _local_day_hour_keys(day: date, *, tz: tzinfo | None = None) -> set[str]:
    if tz is None:
        start, end = _local_day_bounds(day)
    else:
        start = datetime.combine(day, datetime.min.time(), tz)
        end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tz)
    hour = _next_utc_hour_boundary(start)
    last = _next_utc_hour_boundary(end)
    keys: set[str] = set()
    while hour < last:
        keys.add(hour.isoformat())
        hour += timedelta(hours=1)
    return keys


def has_fractional_utc_day_boundary(day: date) -> bool:
    """Whether the local day starts or ends inside a UTC hour."""
    return any(
        dt_util.as_utc(bound) != _next_utc_hour_boundary(bound)
        for bound in _local_day_bounds(day)
    )


def actual_meter_bindings(coord) -> dict[str, str]:
    return dc_bindings(coord._site)


def needs_power_verification(coord, iso: str) -> bool:
    """Earlier releases proved interval coverage but did not check units."""
    return coord._store.has_verified_actuals(iso) and not coord._store.has_verified_power(iso)


def actuals_match_metering(coord, iso: str) -> bool:
    """New scores require both compatible meter bindings and power evidence."""
    return not needs_power_verification(coord, iso) and _bindings_match(coord, iso)


def _bindings_match(coord, iso: str) -> bool:
    if conflicting_meters(coord._site):
        return False
    if not coord._store.has_verified_actuals(iso):
        return True  # historical, non-Recorder call paths retain their legacy contract
    active = actual_meter_bindings(coord)
    recorded = coord._store.actuals_bindings(iso)
    return (
        active.keys() == (coord._store.get_actuals(iso) or {}).keys()
        and (recorded is None or {name: meter_id(value) for name, value in recorded.items()} == active)
    )


def metered_local_day_wh(
    coord, issued: dict, snap: IssuedSnapshot, iso: str, *, layer: str,
) -> float | None:
    """Use exact local-slot archive energy on the same DC metering basis."""
    if issued.get("weather_day_complete") is not True:
        return None
    metered = {plane.name for plane in coord._site.planes if plane.actual_entity}
    if not metered:
        return None
    if metered == learning_inputs.issued_plane_names(snap):
        totals = snap.raw_daily_kwh if layer == "raw" else snap.corrected_daily_kwh
        value = totals.get(iso)
        if value is not None:
            return dc_power(value * 1000)
    per_plane = issued.get("per_plane_daily_wh")
    if not isinstance(per_plane, dict):
        return None
    total = 0.0
    for name in metered:
        values = per_plane.get(name)
        value = dc_power(values.get(layer)) if isinstance(values, dict) else None
        if value is None:
            return None
        total += value
    return dc_power(total)


def expected_production_hours(
    coord, day: date, modeled: dict[str, float], hourly_actuals: dict[str, dict[str, float]],
) -> set[str]:
    """Hours that must be present on both sides of a whole-day comparison."""
    start, end = _local_day_bounds(day)
    expected = (
        _daylight_hour_keys_in_local_day(coord._site, start, end)
        | {hour for curve in (modeled, *hourly_actuals.values()) for hour, wh in curve.items() if wh > 0}
    )
    utc_end = dt_util.as_utc(end)
    if utc_end != _next_utc_hour_boundary(utc_end):
        # Daily sums use only the in-day fraction. The next day's bins may
        # complete a UTC hour for separate hourly comparisons (but not this gate).
        expected.discard(utc_end.replace(minute=0, second=0, microsecond=0).isoformat())
    return expected


def has_daylight_weather_gap(coord, snap: IssuedSnapshot, day: date) -> bool:
    """An unknown production hour invalidates a whole-day comparison."""
    return next(daylight_weather_gaps(coord, snap, day), None) is not None


def daylight_weather_gaps(coord, snap: IssuedSnapshot, day: date) -> Iterator[str]:
    """Missing usable weather hours that can carry local production."""
    if snap.weather_day_complete is True:
        return
    candidates = snap.invalid_weather_hours
    if snap.complete_weather_hours is not None:
        candidates = tuple(key for key in _local_day_hour_keys(day) if not snap.weather_hour_usable(key))
    for key in candidates:
        hour = dt_util.parse_datetime(key)
        if hour is None:
            continue
        for minute in range(0, 60, SLOT_MINUTES):
            midpoint = hour + timedelta(minutes=minute + SLOT_MINUTES / 2)
            _, elevation = solpos.sun_position(midpoint, coord._site.latitude, coord._site.longitude)
            if elevation > -6:  # include civil twilight, when diffuse yield is possible
                yield key
                break


def site_measured_hourly(
    coord, iso: str, hourly_actuals: dict[str, dict[str, float]] | None
) -> dict[str, float] | None:
    """Sum complete per-channel hourly measured Wh into a site total.

    Only configured, metered planes participate. An hour is returned only when
    EVERY such channel has a value for that exact hour; otherwise summing the
    surviving channels would manufacture a site-wide production collapse.
    Returns ``{iso_hour: wh}`` sliced to local day ``iso``, or None when no
    complete hour exists.
    """
    if not hourly_actuals:
        return None
    metered_names = tuple(
        plane.name
        for plane in getattr(getattr(coord, "_site", None), "planes", ())
        if plane.actual_entity
    )
    if not metered_names:
        return None
    by_channel: dict[str, dict[str, float]] = {}
    for name in metered_names:
        hours = hourly_actuals.get(name)
        if not hours:
            return None
        valid: dict[str, float] = {}
        for hkey, wh in hours.items():
            dt = dt_util.parse_datetime(hkey)
            if dt is None:
                continue
            if dt_util.as_local(dt_util.as_utc(dt)).date().isoformat() != iso:
                continue
            valid[hkey] = float(wh)
        if not valid:
            return None
        by_channel[name] = valid
    common_hours = set.intersection(
        *(set(hours) for hours in by_channel.values())
    )
    if not common_hours:
        return None
    return {
        hkey: sum(by_channel[name][hkey] for name in metered_names)
        for hkey in common_hours
    }


def metered_modeled_hourly(coord, snap: IssuedSnapshot, modeled_hourly: dict[str, float], *, layer: str = "raw") -> dict[str, float] | None:
    """Preserve the HA seam; exact metered-subset reduction is HA-free."""
    site = getattr(coord, "_site", None)
    if site is None:
        return None
    return learning_inputs.metered_modeled_hourly(site, snap, modeled_hourly, layer=layer)


def store_hourly_actuals(coord, iso: str) -> dict[str, dict[str, float]] | None:
    """Per-plane hourly measured energy for a day from the store ring."""
    try:
        return coord._store.get_hourly_actuals(iso)
    except Exception:  # pragma: no cover - defensive
        return None
