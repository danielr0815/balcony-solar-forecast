"""Nightly skill-scoreboard scorer — SPEC §15.2.

Owner: scoreboard (glue). The LEAK-FREE IO around the pure ``core/scoreboard.py``
math: score each closed local day's engine forecast AS ISSUED (from the issued
ring) against the measured site energy (from the actuals ring), then persist a
DayScore into the rolling window.

Every function takes the coordinator as ``coord`` and reads exactly the same
attributes the methods did (``coord._store`` / ``coord._site`` /
``coord._scoreboard_state`` / …); the persistence and the shared nightly helpers
(``_store_hourly_actuals`` / ``_site_measured_hourly``) stay on the coordinator
and are reached back through ``coord``. The coordinator exposes each of these as
a 1-2 line delegate (the tests build it via ``__new__`` and call the delegates
directly).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta
from enum import Enum
from math import isclose
from typing import Any

from homeassistant.util import dt as dt_util

from ._actuals import _daylight_hour_keys_in_local_day, _next_utc_hour_boundary
from ._glue_util import (
    _effective_issue_time,
    _filter_hourly_to_local_day,
    _parse_aware_issue_stamp,
    daily_dc_wh,
)
from ._nightly import (
    actuals_match_metering,
    daylight_weather_gaps,
    expected_production_hours,
    has_fractional_utc_day_boundary,
    issue_time_zone_matches,
    metered_local_day_wh,
    metered_modeled_hourly,
)
from .const import CLOUD_CLASS_CLEAR, SLOT_MINUTES
from .core import IssuedSnapshot, ScoreboardState
from .core import scoreboard as scoreboard_mod
from .core.measurement_quality import dc_power
from .core.types import ScoreboardCheck
from .core.types import ScoreboardExclusion as Exclusion

_LOGGER = logging.getLogger(__name__)

# Scoreboard leakage guard: a day is only scored when its issued snapshot was
# logged BEFORE this local-hour cutoff of the scored day. A snapshot issued
# later (e.g. a mid-day startup catch-up recomputed from a fresh Open-Meteo
# fetch that has assimilated the scored day's observed weather) is a
# hindcast/nowcast, not a day-ahead forecast, and must not flatter the engine.
_SCOREBOARD_ISSUE_CUTOFF_HOUR = 6


async def score_scoreboard_day(coord, day: date) -> None:
    """Score one closed local ``day`` into the rolling scoreboard window.

    NO-LEAKAGE (SPEC §15.2):
      * the ENGINE number is the forecast AS ISSUED for ``day`` — read from
        the issued ring's snapshot logged during that day (the CORRECTED
        served curve, sliced to the local day), NEVER recomputed with today's
        learned state;
      * the MEASURED number is the sum of the per-module actuals in the
        actuals ring for ``day``.
    Idempotent + date-keyed: a day already present in the ring is re-scored
    (engine + measured are deterministic from the rings, so a re-run is a
    no-op).
    """
    iso = day.isoformat()
    issued = coord._store.get_issued(iso)
    if issued and not issue_time_zone_matches(coord, issued.get("issue_time_zone")):
        return
    if not coord._scoreboard_enabled and iso not in coord._scoreboard_state.days:
        # A confirmed late issue may already have been withdrawn by the
        # nightly preflight. Keep that verdict for this exact issued version.
        if _has_publication_veto(coord, iso):
            return discard_scoreboard_day(coord, iso)
        return record_scoreboard_check(coord, iso, Exclusion.DISABLED)
    actuals = coord._store.get_actuals(iso)
    # Need both the issued snapshot and the measured actuals to score a day;
    # a day missing either is retried by a later catch-up (like training).
    if not issued:
        return record_scoreboard_check(coord, iso, Exclusion.MISSING_ISSUE)
    if not actuals:
        return record_scoreboard_check(coord, iso, Exclusion.MISSING_ACTUALS)
    if not actuals_match_metering(coord, iso):
        return record_scoreboard_check(coord, iso, Exclusion.METER_BINDING_CHANGED)
    if (iso in coord._scoreboard_state.days and coord._store.has_verified_actuals(iso)
            and coord._store.actuals_bindings(iso) is None):
        # Preserve a historical score whose original entity binding is unknown.
        return record_scoreboard_check(coord, iso, Exclusion.UNKNOWN_METER_BINDING)

    snap = IssuedSnapshot.from_dict(issued)
    # LEAKAGE GUARD (SPEC §15.2): only score a day whose snapshot was issued
    # before the early-morning cutoff of that local day. A snapshot issued
    # later (a mid-day startup catch-up recomputed from a fresh weather fetch
    # that has assimilated the scored day's observed weather) is a
    # hindcast/nowcast, not a day-ahead forecast; leave the day UNSCORED so
    # it never flatters the engine.
    if coord._issued_after_cutoff(snap, day):
        _LOGGER.debug(
            "Skipping scoreboard for %s: snapshot timing is ineligible "
            "(issued_at=%s)", iso, snap.issued_at,
        )
        if remember_confirmed_late_issue(coord, snap, day):
            return discard_scoreboard_day(coord, iso)
        if _effective_issue_time(snap) is None:
            stamp = issued.get("issued_at")
            return record_scoreboard_check(
                coord, iso, Exclusion.MISSING_ISSUE_TIME if stamp in (None, "")
                else Exclusion.INVALID_ISSUE_TIME,
            )
        return record_scoreboard_check(coord, iso, Exclusion.UNVERIFIED_ISSUE_TIMING)
    if not coord._scoreboard_enabled:
        return record_scoreboard_check(coord, iso, Exclusion.DISABLED)

    has_corrected = "corrected_hourly_wh" in issued
    curve_key = "corrected_hourly_wh" if has_corrected else "raw_hourly_wh"
    if curve_key not in issued:
        return record_scoreboard_check(coord, iso, Exclusion.MISSING_FORECAST_CURVE)
    original_curve = issued[curve_key]
    if not isinstance(original_curve, dict) or any(
        not isinstance(stamp, str) or isinstance(value, bool)
        or not isinstance(value, (int, float)) or dc_power(value) is None
        for stamp, value in original_curve.items()
    ):
        # The loader may sanitize individual entries for display. Scoring the
        # surviving subtotal as a whole-day forecast would fabricate a miss;
        # falling back to RAW would silently change the evaluated model.
        return record_scoreboard_check(coord, iso, Exclusion.INVALID_FORECAST_CURVE)
    if not original_curve:
        return record_scoreboard_check(coord, iso, Exclusion.MISSING_FORECAST_CURVE)
    # Snow / total dropout is not a forecast label. Keep it out of the skill
    # window for the same reason the nightly learner quarantine does.
    if coord._is_collapse_day(iso, issued, actuals):
        return record_scoreboard_check(coord, iso, Exclusion.PRODUCTION_COLLAPSE)

    fractional_day = has_fractional_utc_day_boundary(day)
    if not fractional_day and (gaps := set(daylight_weather_gaps(coord, snap, day))):
        return record_scoreboard_check(coord, iso, Exclusion.DAYLIGHT_WEATHER_GAP, gaps)

    # Engine AS ISSUED: the CORRECTED served hourly curve, sliced to the day.
    corrected_hourly = _filter_hourly_to_local_day(
        snap.corrected_hourly_wh if has_corrected else snap.raw_hourly_wh, iso
    )
    corrected_hourly = metered_modeled_hourly(
        coord, snap, corrected_hourly, layer="corrected"
    )
    corrected_hourly = {
        hour: wh for hour, wh in (corrected_hourly or {}).items()
        if snap.weather_hour_usable(hour)
    }
    if not corrected_hourly:
        # Missing/corrupt curves are unknown, whereas an explicit zero-valued
        # hour is valid energy. An empty sum must never become a zero forecast.
        return record_scoreboard_check(coord, iso, Exclusion.MISSING_FORECAST_CURVE)

    hourly_actuals = coord._store_hourly_actuals(iso)
    measured_hourly = coord._site_measured_hourly(iso, hourly_actuals)
    if snap.complete_weather_hours is not None:
        expected = expected_production_hours(coord, day, corrected_hourly, hourly_actuals or {})
        missing = expected - ((measured_hourly or {}).keys() & corrected_hourly.keys())
        if missing:
            return record_scoreboard_check(coord, iso, Exclusion.INCOMPLETE_HOURLY_EVIDENCE, missing)
    elif hourly_actuals:
        missing_weather = {
            hour for hour, wh in (measured_hourly or {}).items()
            if wh > 0.0 and not snap.weather_hour_usable(hour)
        }
        if missing_weather:
            return record_scoreboard_check(coord, iso, Exclusion.DAYLIGHT_WEATHER_GAP, missing_weather)
        # The primary scoreboard number is DAILY kWh MAE, not an error over an
        # arbitrary covered subset. A current store with recorder gaps must
        # therefore leave the day unscored. The daily-only fallback below is
        # reserved for a genuine legacy store with no hourly ring at all.
        start = dt_util.start_of_local_day(
            datetime(day.year, day.month, day.day)
        )
        end = dt_util.start_of_local_day(
            datetime(day.year, day.month, day.day) + timedelta(days=1)
        )
        expected = (
            _daylight_hour_keys_in_local_day(coord._site, start, end)
            & set(corrected_hourly)
        )
        missing = expected - (measured_hourly or {}).keys()
        if not measured_hourly or missing:
            return record_scoreboard_check(coord, iso, Exclusion.INCOMPLETE_HOURLY_EVIDENCE, missing or None)
    if fractional_day:
        if not coord._store.has_verified_local_day_edges(iso):
            return record_scoreboard_check(coord, iso, Exclusion.MISSING_ACTUAL_LOCAL_DAY_EDGES)
        engine_wh = metered_local_day_wh(coord, issued, snap, iso, layer="corrected")
        if engine_wh is None:
            # UTC hour pairs may span local midnight. A day score needs the
            # separately archived local-day energy on the DC metering basis.
            return record_scoreboard_check(coord, iso, Exclusion.MISSING_FORECAST_LOCAL_DAY_ENERGY)
    else:
        engine_wh = sum(corrected_hourly.values())
    engine_kwh = engine_wh / 1000.0
    # Measured site energy for the day = sum of the per-module actuals.
    measured_wh = daily_dc_wh(actuals)
    if measured_wh is None:
        return record_scoreboard_check(coord, iso, Exclusion.INVALID_DAY_ENERGY)
    measured_kwh = measured_wh / 1000.0
    weather_class = coord._dominant_weather_class(snap, iso)

    # Engine hourly MAE: issued corrected hourly (Wh) vs measured hourly (Wh).
    engine_hourly_mae = None
    if measured_hourly:
        if snap.complete_weather_hours is not None:
            paired = measured_hourly.keys() & corrected_hourly.keys()
            measured_hourly = {hour: measured_hourly[hour] for hour in paired}
            corrected_hourly = {hour: corrected_hourly[hour] for hour in paired}
        engine_hourly_mae = scoreboard_mod.hourly_mae(
            corrected_hourly, measured_hourly
        )

    day_score = scoreboard_mod.score_day(
        iso_date=iso,
        weather_class=weather_class,
        measured_kwh=measured_kwh,
        engine_kwh=engine_kwh,
        engine_hourly_mae=engine_hourly_mae,
    )
    if day_score is None:
        # Non-finite / negative measured or engine number: the day stays
        # UNSCORED — no ring entry, no persist (a fabricated 0.0-kWh day
        # would poison the window, SPEC §15.2).
        _LOGGER.warning(
            "Scoreboard: %s unscorable (measured=%r, engine=%r); day skipped",
            iso, measured_kwh, engine_kwh,
        )
        return record_scoreboard_check(coord, iso, Exclusion.INVALID_DAY_ENERGY)

    state = coord._scoreboard_state
    if state.days.get(iso) != day_score:
        state = scoreboard_mod.trim_window(
            replace(state, days={**state.days, iso: day_score}),
            window_days=coord._scoreboard_window_days,
        )
    reason = None if iso in state.days else Exclusion.OUTSIDE_WINDOW
    record_scoreboard_check(coord, iso, reason, state=state)


def record_scoreboard_check(
    coord, iso: str, reason: Exclusion | None, missing_hours: set[str] | None = None,
    *, state: ScoreboardState | None = None,
) -> None:
    """Persist the latest target's verdict together with any ring changes."""
    previous = coord._scoreboard_state
    state = previous if state is None else state
    last = previous.last_check
    if last is None or iso >= last.date:
        check = ScoreboardCheck(iso, reason, tuple(sorted(missing_hours)) if missing_hours else None)
        state = replace(state, last_check=check)
    save_scoreboard_state(coord, iso, state)


def save_scoreboard_state(coord, iso: str, state: ScoreboardState) -> None:
    """Persist either window without changing the other window's verdict."""
    previous = coord._scoreboard_state
    # Identical nightly reruns or older backfills without ring changes need no save.
    if state != previous or getattr(coord, "_scoreboard_state_needs_save", False):
        coord._scoreboard_state = state
        # Keep the live ring usable after a synchronous save failure and retry
        # even when the next run computes exactly the same score and verdict.
        coord._scoreboard_state_needs_save = True
        try:
            coord._persist_scoreboard_state()
        except Exception:  # noqa: BLE001 -- diagnostic writes must not abort the sweep
            _LOGGER.warning("Could not persist scoreboard for %s", iso, exc_info=True)
        else:
            coord._scoreboard_state_needs_save = False


def discard_scoreboard_day(coord, iso: str) -> None:
    state = coord._scoreboard_state
    if iso in state.days:
        days = dict(state.days)
        del days[iso]
        state = replace(state, days=days)
    if iso in state.ac_days:
        # The publication veto also applies while AC scoring is paused.
        state = replace(state, ac_days={day: score for day, score in state.ac_days.items() if day != iso})
    record_scoreboard_check(coord, iso, Exclusion.LATE_ISSUE, state=state)


def _has_publication_veto(coord, iso: str) -> bool:
    """Older stores may retain a score alongside a confirmed veto."""
    stamp = coord._store.confirmed_late_issued(iso)
    if stamp is None:
        return False
    raw = coord._store.get_issued(iso)
    effective = _effective_issue_time(IssuedSnapshot.from_dict(raw)) if raw else None
    return effective is not None and effective.isoformat() == stamp


class IssueTiming(Enum):
    ELIGIBLE = "eligible"
    LATE = "late"
    UNVERIFIED = "unverified"


def publication_timing(
    ready: datetime | None, *, cutoff: datetime | None = None,
    first_production: datetime | None = None, possible_production: datetime | None = None,
) -> IssueTiming:
    """Compare publication with deterministic deadlines and the earliest possible production."""
    if ready is None:
        return IssueTiming.UNVERIFIED
    if (cutoff is not None and cutoff < ready) or (first_production is not None and first_production < ready):
        return IssueTiming.LATE
    if possible_production is not None and possible_production < ready:
        return IssueTiming.UNVERIFIED
    return IssueTiming.ELIGIBLE


def _positive_starts(curve: dict[str, float]) -> Iterable[datetime]:
    for key, wh in curve.items():
        if dc_power(wh) and (stamp := _parse_aware_issue_stamp(key)) is not None:
            yield stamp


def remember_confirmed_late_issue(coord, snap: IssuedSnapshot, day: date) -> bool:
    """Retain proven lateness even if another source replaces the labels."""
    timing, issued = issue_timing(coord, snap, day)
    if timing is not IssueTiming.LATE or issued is None:
        return False
    coord._store.record_late_issued(day.isoformat(), issued.isoformat())
    return True


def _proved_zero_local_edges(snap: IssuedSnapshot, start: datetime, day: date) -> bool:
    """A complete nonnegative day can prove both edges zero by its interior."""
    if snap.weather_day_complete is not True or snap.complete_weather_hours is None:
        return False
    local_end = dt_util.start_of_local_day(datetime.combine(day + timedelta(days=1), datetime.min.time()))
    end = dt_util.as_utc(local_end)
    hour = _next_utc_hour_boundary(start)
    step = timedelta(hours=1)
    inside = set()
    while hour + step <= end:
        inside.add(hour.isoformat())
        hour += step
    if not all(snap.weather_hour_usable(key) for key in inside):
        return False
    iso = day.isoformat()
    return all(
        iso in daily and inside.issubset(curve) and isclose(
            daily[iso] * 1000, sum(curve[key] for key in sorted(inside)), rel_tol=0.0, abs_tol=1e-9,
        )
        for daily, curve in ((snap.raw_daily_kwh, snap.raw_hourly_wh),
                             (snap.corrected_daily_kwh, snap.corrected_hourly_wh))
    )


def _legacy_leading_edge_known(snap: IssuedSnapshot, start: datetime, edge_end: datetime) -> bool:
    """The previous writer archived the first positive quarter in this edge."""
    if (
        snap.version != 2 or snap.leading_edge_forecast_known is not None
        or snap.weather_day_complete is not True or snap.complete_weather_hours is None
    ):
        return False
    first = dt_util.parse_datetime(snap.first_local_edge_production or "")
    if first is None or first.tzinfo is None:
        return False
    first = dt_util.as_utc(first)
    # Complete slot coverage makes the writer's scan proof of zeros before
    # this time. Its time marker belongs only to the leading fragment.
    return start <= first < edge_end and not (first - start) % timedelta(minutes=SLOT_MINUTES)


def issue_timing(
    coord, snap: IssuedSnapshot, day: date, *,
    candidate_at: str | None = None, additional_curves: Iterable[dict[str, float]] = (),
) -> tuple[IssueTiming, datetime | None]:
    """Apply the same forecast and metering chronology to both archived legs."""
    if not issue_time_zone_matches(coord, snap.issue_time_zone):
        return IssueTiming.UNVERIFIED, None
    issued = _effective_issue_time(snap)
    if issued is None:
        return IssueTiming.UNVERIFIED, None
    ready = issued
    if candidate_at is not None:
        candidate_ready = _parse_aware_issue_stamp(candidate_at)
        if candidate_ready is None:
            return IssueTiming.UNVERIFIED, None
        ready = max(issued, candidate_ready)

    iso = day.isoformat()
    if coord._store.confirmed_late_issued(iso) == issued.isoformat():
        return IssueTiming.LATE, ready
    local_start = dt_util.start_of_local_day(datetime.combine(day, datetime.min.time()))
    start = dt_util.as_utc(local_start)
    cutoff = dt_util.as_utc(local_start + timedelta(hours=_SCOREBOARD_ISSUE_CUTOFF_HOUR))
    deadline = publication_timing(ready, cutoff=cutoff)
    if ready <= start or deadline is IssueTiming.LATE:
        return deadline, ready

    trusted = coord._store.has_verified_power(iso)
    actuals = (coord._store_hourly_actuals(iso) or {}) if trusted else {}
    first_edge = (
        snap.first_local_edge_production,
        coord._store.first_actuals_edge_production(iso) if trusted else None,
    )
    starts = [parsed for stamp in first_edge if (parsed := _parse_aware_issue_stamp(stamp))]
    for curve in (snap.raw_hourly_wh, snap.corrected_hourly_wh, *additional_curves, *actuals.values()):
        starts.extend(_positive_starts(curve))
    first = min((stamp for stamp in starts if dt_util.as_local(stamp).date() == day), default=None)
    edge_end = _next_utc_hour_boundary(start)
    edge_unknown = start < edge_end and not (
        snap.leading_edge_forecast_known is True
        or _legacy_leading_edge_known(snap, start, edge_end)
        or _proved_zero_local_edges(snap, start, day)
    )
    return publication_timing(
        ready, first_production=first, possible_production=start if edge_unknown else None,
    ), ready


def issued_after_cutoff(coord, snap: IssuedSnapshot, day: date) -> bool:
    """Reject unproven publication, confirmed lateness and unresolved early edges."""
    timing, _ = issue_timing(coord, snap, day)
    return timing is not IssueTiming.ELIGIBLE


def dominant_weather_class(coord, snap: IssuedSnapshot, iso: str) -> str:
    """Yesterday's DOMINANT cloud class from the issued snapshot (SPEC §15.2).

    The issued snapshot stores the forecast cloud class per ISO-UTC hour
    (``cloud_class_by_hour``); the dominant class is the one carrying the most
    forecast ENERGY over the local day (weighted by the issued Wh per hour),
    so nocturnal / near-zero-Wh hours cannot outvote the handful of daylight
    hours where the PV error actually lives — a radiation-fog morning is filed
    under 'fog', not 'clear'. Ties broken by the const CLOUD_CLASSES order.
    Falls back to CLEAR when the snapshot carries no per-hour classes (v0.1
    issued / empty), so a day is never left unstratified.
    """
    weight_by_hour = snap.corrected_hourly_wh or snap.raw_hourly_wh or {}
    weights: dict[str, float] = {}
    for hkey, cc in snap.cloud_class_by_hour.items():
        dt = dt_util.parse_datetime(hkey)
        if dt is None:
            continue
        if dt_util.as_local(dt_util.as_utc(dt)).date().isoformat() != iso:
            continue
        # Weight by issued Wh (daylight energy); a near-zero-Wh night hour
        # contributes essentially nothing. Fall back to an equal +1 vote when
        # no Wh curve exists so an all-zero-weight day still stratifies.
        w = weight_by_hour.get(hkey, 0.0)
        weights[cc] = weights.get(cc, 0.0) + (float(w) if w > 0.0 else 0.0)
    if not any(v > 0.0 for v in weights.values()):
        # No daylight-energy signal: fall back to an unweighted hour count so
        # a Wh-less (legacy) snapshot still gets a class.
        weights = {}
        for hkey, cc in snap.cloud_class_by_hour.items():
            dt = dt_util.parse_datetime(hkey)
            if dt is None:
                continue
            if dt_util.as_local(dt_util.as_utc(dt)).date().isoformat() != iso:
                continue
            weights[cc] = weights.get(cc, 0.0) + 1.0
    if not weights:
        return CLOUD_CLASS_CLEAR
    best_n = max(weights.values())
    from .const import CLOUD_CLASSES

    for cls in CLOUD_CLASSES:
        if abs(weights.get(cls, 0.0) - best_n) < 1e-9:
            return cls
    # A class outside the canonical tuple (defensive): return any max.
    return max(weights, key=lambda c: weights[c])


def scoreboard_summary(coord) -> dict[str, Any]:
    """The current scoreboard aggregate view for ``self.data`` / platforms."""
    # A reload can shrink the window before the next write trims the ring.
    # Exclude malformed legacy keys without mutating persisted evidence.
    valid_days = {}
    for iso, score in coord._scoreboard_state.days.items():
        try:
            if date.fromisoformat(iso).isoformat() == iso:
                valid_days[iso] = score
        except (TypeError, ValueError):
            continue
    stored = coord._scoreboard_state
    vetoed = {iso for iso in valid_days.keys() | stored.ac_days.keys() if _has_publication_veto(coord, iso)}
    for iso in vetoed:
        valid_days.pop(iso, None)
    ac_days = {iso: score for iso, score in stored.ac_days.items() if iso not in vetoed}
    state = scoreboard_mod.trim_window(
        replace(stored, days=valid_days, ac_days=ac_days), window_days=coord._scoreboard_window_days,
    )
    summary = scoreboard_mod.scoreboard_summary(state, window_days=coord._scoreboard_window_days)
    summary["oldest_scored_date"] = min(state.days, default=None)
    summary["basis"] = "DC"
    yesterday = dt_util.now().date() - timedelta(days=1)

    def freshness(latest):
        lag = max(0, (yesterday - date.fromisoformat(latest)).days) if latest else None
        return {"latest": latest, "days_behind": lag, "stale": lag > 0 if lag is not None else None}

    summary["dc_freshness"] = {
        "daily": freshness(summary["newest_scored_date"]),
        "hourly": freshness(max((iso for iso, score in state.days.items()
                                 if score.engine_hourly_mae is not None), default=None)),
    }
    from . import _dc_review

    rows = _dc_review.recent(coord)
    if coverage := _dc_review.summary(coord, rows):
        summary["dc_observed_hours"] = coverage
    if window := _dc_review.operating_window(coord, rows, yesterday):
        summary["dc_operating_window"] = {**window, **freshness(window["latest"])}
    source = coord._ac_comparison_source()
    if source and coord._scoreboard_enabled:
        summary["ac_daily"] = scoreboard_mod.ac_daily_summary(state.ac_days, source)
    return summary
