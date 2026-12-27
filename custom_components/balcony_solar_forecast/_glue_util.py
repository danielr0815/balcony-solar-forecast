"""Shared pure helpers for the coordinator's concern-group modules.

Owner: glue (shared utilities). Small, HA-light building blocks lifted verbatim
out of ``coordinator.py`` so the extracted concern modules (``_actuals``,
``_nightly``, ``_scoreboard_glue``) and the coordinator itself share ONE copy:

  * ISO / hour-key formatting (``_iso`` / ``_hour_key`` / ``_round3``);
  * the 15-min slot walk (``_power_at`` / ``_slot_index_at`` / ``_power_now`` /
    ``_raw_power_now``);
  * the LOCAL calendar-day roll-ups (``_local_daily_kwh`` /
    ``_daily_kwh_from_hourly`` / ``_filter_hourly_to_local_day``);
  * the frozen-dataclass copy ``_replace_drift``;
  * the live-actual state guard ``_usable_power`` (SPEC §9.8 label gates) with its
    ``_UNUSABLE_STATES`` constant.

Pure functions only — no coordinator state, no I/O. ``coordinator.py`` re-imports
every name here so the historical ``coordinator._usable_power`` /
``coordinator._filter_hourly_to_local_day`` / … import paths (used by the tests)
keep resolving.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any

from homeassistant.core import State
from homeassistant.util import dt as dt_util

from .const import LABEL_FROZEN_STALE_SECONDS, SLOT_HOURS, SLOT_MINUTES
from .core.measurement_quality import dc_power, power_source_problem
from .core.types import DriftState, ForecastResult, IssuedSnapshot, _finite_json_float

# Live-actual state guards: states we never treat as a measurement.
_UNUSABLE_STATES = ("unknown", "unavailable", "none", "")


def time_zone_state(coord: Any, at: datetime) -> tuple[str, tzinfo | None]:
    """Bind the configured name and the timezone used by HA's local helpers."""
    return coord.hass.config.time_zone, dt_util.as_local(at).tzinfo


def issue_time_zone_matches(coord, issue_time_zone: object) -> bool:
    """An explicitly zoned issue belongs to its original local-day boundaries."""
    if issue_time_zone is None:
        return True
    configured, local_tz = time_zone_state(coord, dt_util.utcnow())
    return issue_time_zone == configured == str(local_tz)


def daily_dc_wh(actuals: dict) -> float | None:
    """A partial sum cannot represent the measured energy of the site."""
    total = 0.0
    for value in actuals.values():
        wh = _finite_json_float(value)
        if wh is None or wh < 0:
            return None
        total += wh
    return _finite_json_float(total)


def _replace_drift(state: DriftState, **changes) -> DriftState:
    """Return a copy of a DriftState with fields replaced (frozen dataclass)."""
    from dataclasses import replace

    return replace(state, **changes)


def _usable_power(
    state: State | None,
    now: datetime,
    *,
    max_w: float | None = None,
) -> float | None:
    """Numeric live power from a state, or None if unusable / frozen.

    Guards (SPEC §9.8 label gates applied live): missing state, unknown /
    unavailable / empty state, non-numeric, non-finite or negative value, an
    optional physical ``max_w`` breach, or a stale reading whose
    ``last_updated`` is older than LABEL_FROZEN_STALE_SECONDS (a frozen sensor
    holding an old value — treated as missing). A fresh zero is a legitimate
    night/shade reading and IS usable.
    """
    if state is None:
        return None
    raw = (state.state or "").strip().lower()
    if raw in _UNUSABLE_STATES:
        return None
    attrs = getattr(state, "attributes", {})
    if power_source_problem(attrs):
        return None
    value = dc_power(state.state, attrs.get("unit_of_measurement", "W"))
    if value is None:
        return None
    if max_w is not None and value > max_w:
        return None
    last_updated = getattr(state, "last_reported", None) or getattr(state, "last_updated", None)
    if last_updated is not None:
        age = (dt_util.as_utc(now) - dt_util.as_utc(last_updated)).total_seconds()
        if age > LABEL_FROZEN_STALE_SECONDS:
            # Frozen: the sensor stopped reporting (value held). Skip it.
            return None
    return value


def _parse_aware_issue_stamp(value: str | None) -> datetime | None:
    try:
        stamp = dt_util.parse_datetime(value or "")
        return dt_util.as_utc(stamp) if stamp is not None and stamp.tzinfo is not None else None
    except (OverflowError, ValueError):
        return None


def _effective_issue_time(snap: IssuedSnapshot) -> datetime | None:
    # Only the publication timestamp establishes that a forecast was issued.
    # A recorded computation time is a lower bound on when this could happen.
    issued = _parse_aware_issue_stamp(snap.issued_at)
    if issued is None:
        return None
    computed = _parse_aware_issue_stamp(snap.computed_at)
    return max(issued, computed) if computed is not None else issued


def _iso(dt: datetime) -> str:
    return dt_util.as_utc(dt).isoformat()


def _hour_key(dt: datetime) -> str:
    """ISO-UTC hour-start key for an aligned slot start."""

    return (
        dt_util.as_utc(dt)
        .replace(minute=0, second=0, microsecond=0)
        .astimezone(UTC)
        .isoformat()
    )


def _round3(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


def _power_at(slot_starts, watts, now: datetime) -> float:
    """Instantaneous power at the 15-min slot containing ``now`` (shared walk)."""
    now_utc = dt_util.as_utc(now)
    slot = timedelta(minutes=SLOT_MINUTES)
    for start, w in zip(slot_starts, watts, strict=False):
        start_utc = dt_util.as_utc(start)
        if start_utc <= now_utc < start_utc + slot:
            return w
        if start_utc > now_utc:
            break
    return 0.0


def _slot_index_at(slot_starts, now: datetime) -> int | None:
    """Index of the 15-min slot containing ``now``, or None if out of range."""
    now_utc = dt_util.as_utc(now)
    slot = timedelta(minutes=SLOT_MINUTES)
    for i, start in enumerate(slot_starts):
        start_utc = dt_util.as_utc(start)
        if start_utc <= now_utc < start_utc + slot:
            return i
        if start_utc > now_utc:
            break
    return None


def _power_now(result: ForecastResult, now: datetime) -> float:
    """Instantaneous site power at the 15-min slot containing ``now``."""
    return _power_at(result.slot_starts, result.total_watts, now)


def _raw_power_now(result: ForecastResult, now: datetime) -> float:
    """Instantaneous RAW site power at the slot containing ``now``."""
    series = result.raw_total_watts or result.total_watts
    return _power_at(result.slot_starts, series, now)


def _power_now_ac(result: ForecastResult, now: datetime) -> float:
    """Instantaneous site AC power at the 15-min slot containing ``now``.

    The AC analogue of :func:`_power_now`, over ``result.ac_watts`` (the served
    AC curve). An empty AC curve (v0.1 / older cached result) yields 0.0.
    """
    return _power_at(result.slot_starts, result.ac_watts, now)


def _complete_local_days(
    starts: Iterable[datetime], invalid: Iterable[datetime], tz: tzinfo,
) -> set[str]:
    """Return local dates covered by valid quarter starts, including DST days."""
    valid = {start.astimezone(UTC) for start in starts}
    valid.difference_update(start.astimezone(UTC) for start in invalid)
    days = {start.astimezone(tz).date() for start in valid}
    return {day.isoformat() for day in days if _covers_local_day(valid, day, tz)}


def _covers_local_day(valid: set[datetime], day: date, tz: tzinfo) -> bool:
    first = datetime.combine(day, time.min, tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time.min, tz).astimezone(UTC)
    step = timedelta(minutes=SLOT_MINUTES)
    # Compare the UTC intervals to avoid duplicated or missing wall-clock times
    # on DST changes and to support zones offset by a fraction of an hour.
    return all(first + i * step in valid for i in range((end - first) // step))


def _local_daily_kwh(result: ForecastResult) -> dict[str, float]:
    """Roll the 15-min curve up to LOCAL calendar-day kWh."""
    daily: dict[str, float] = {}
    for start, watts in zip(result.slot_starts, result.total_watts, strict=False):
        local_day = dt_util.as_local(dt_util.as_utc(start)).date().isoformat()
        daily[local_day] = daily.get(local_day, 0.0) + watts * SLOT_HOURS / 1000.0
    return {k: round(v, 3) for k, v in daily.items()}


def _local_daily_kwh_ac(result: ForecastResult) -> dict[str, float]:
    """Roll the 15-min AC curve up to LOCAL calendar-day kWh (AC analogue).

    Mirrors :func:`_local_daily_kwh` over ``result.ac_watts``; an empty AC curve
    yields an empty dict.
    """
    daily: dict[str, float] = {}
    for start, watts in zip(result.slot_starts, result.ac_watts, strict=False):
        local_day = dt_util.as_local(dt_util.as_utc(start)).date().isoformat()
        daily[local_day] = daily.get(local_day, 0.0) + watts * SLOT_HOURS / 1000.0
    return {k: round(v, 3) for k, v in daily.items()}


def _filter_hourly_to_local_day(
    hourly_wh: dict[str, float], iso_day: str
) -> dict[str, float]:
    """Keep only hour keys whose LOCAL calendar date equals ``iso_day``.

    The issued curves span the full FORECAST_DAYS window; every trainer/guard
    compares them against ONE day of measured actuals, so they must only ever
    see that day's hours (a 22:00 UTC hour belongs to the NEXT local day in
    CET/CEST — bucket by local date, exactly like _daily_kwh_from_hourly).
    """
    return {key: float(wh) for key, wh in hourly_wh.items() if _is_on_local_day(key, iso_day)}


def _is_on_local_day(iso_stamp: str, iso_day: str) -> bool:
    dt = dt_util.parse_datetime(iso_stamp)
    return dt is not None and dt_util.as_local(dt_util.as_utc(dt)).date().isoformat() == iso_day


def _daily_kwh_from_hourly(hourly_wh: dict[str, float]) -> dict[str, float]:
    """Roll an ISO-UTC-hour Wh curve up to LOCAL calendar-day kWh."""
    daily: dict[str, float] = {}
    for hkey, wh in hourly_wh.items():
        dt = dt_util.parse_datetime(hkey)
        if dt is None:
            continue
        local_day = dt_util.as_local(dt_util.as_utc(dt)).date().isoformat()
        daily[local_day] = daily.get(local_day, 0.0) + float(wh) / 1000.0
    return {k: round(v, 3) for k, v in daily.items()}
