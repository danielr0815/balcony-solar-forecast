"""Nightly training / guard sweep (idempotent, date-keyed) — SPEC §9.7/§9.8.

Owner: glue (nightly trainer). Runs at ~01:30 local (and once on startup as a
catch-up): snapshot today's issued forecast, read each closed day's measured
per-module energy, take a rollback snapshot, run the collapse detector, train
the day-ahead RLS bias + the shademap under the SPEC §9.8 label gates, sample the
quantile ring, and drive the rolling-MAE drift monitor with its auto-disable +
repair-issue + rollback ring.

The coordinator delegates also expose the measurement, quality and training
helpers imported below. Keep learner mutations and their ordering here.
"""

from __future__ import annotations

import logging
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta, tzinfo

from homeassistant.util import dt as dt_util

from . import _channel_health
from ._actuals import _next_utc_hour_boundary
from ._generation import generation_for, has_current_time_zone, time_zone_state
from ._glue_util import (
    _complete_local_days,
    _filter_hourly_to_local_day,
    _hour_key,
    _replace_drift,
    daily_dc_wh,
    issue_time_zone_matches,
)
from ._meter_bindings import (
    conflicting_meters,
    usable_ac_binding,
)
from ._nightly_inputs import (
    _hourly_learning_weather,
    day_ahead_training_samples,
    quantile_samples,
    shademap_inputs,
)
from ._nightly_inputs import cloud_class_by_hour as cloud_class_by_hour
from ._nightly_inputs import day_ahead_samples as day_ahead_samples
from ._nightly_inputs import day_part_for_hourkey as day_part_for_hourkey
from ._nightly_inputs import per_plane_modeled as per_plane_modeled
from ._nightly_inputs import train_channel as train_channel
from ._nightly_measurements import (
    _actuals_need_refresh,
    _bindings_match,
    _local_day_bounds,
    _local_day_hour_keys,
    actual_meter_bindings,
    actuals_match_metering,
    archived_day_matches_time_zone,
    needs_power_verification,
)
from ._nightly_measurements import daylight_weather_gaps as daylight_weather_gaps
from ._nightly_measurements import (
    expected_production_hours as expected_production_hours,
)
from ._nightly_measurements import has_daylight_weather_gap as has_daylight_weather_gap
from ._nightly_measurements import (
    has_fractional_utc_day_boundary as has_fractional_utc_day_boundary,
)
from ._nightly_measurements import metered_local_day_wh as metered_local_day_wh
from ._nightly_measurements import metered_modeled_hourly as metered_modeled_hourly
from ._nightly_measurements import site_measured_hourly as site_measured_hourly
from ._nightly_measurements import store_hourly_actuals as store_hourly_actuals
from ._nightly_quality import (
    _evaluate_drift_day,
    _issued_matches_learning_basis,
)
from ._nightly_quality import day_is_measured_clear as day_is_measured_clear
from ._nightly_quality import is_collapse_day as is_collapse_day
from ._nightly_quality import learning_basis_digest as learning_basis_digest
from .const import (
    CORRECTION_SOURCE_ALL,
    CORRECTION_SOURCE_BOTH,
    CORRECTION_SOURCE_SHADEMAP,
    CORRECTION_SOURCE_SHADEMAP_DAY_AHEAD,
    DATA_KEY_CORRECTED_HOURLY_WH,
    DATA_KEY_RAW_HOURLY_WH,
    DAY_AHEAD_BIAS_RESEED_N,
    DRIFT_LOSS_STREAK_DAYS,
    INVERTER_CAL_CLIP_HEADROOM_FRAC,
    INVERTER_CAL_MAX,
    INVERTER_CAL_MIN,
    ISSUE_FAST_LEARNER_DISABLED,
    ISSUE_SLOW_LEARNER_DISABLED,
    LEARNER_LAYER_DAY_AHEAD,
    LEARNER_LAYER_FAST,
    LEARNER_LAYER_SLOW,
    NIGHTLY_CATCHUP_MAX_DAYS,
    SLOT_HOURS,
)
from .core import (
    InverterCalState,
    IssuedSnapshot,
    LearnerSnapshot,
    QuantileState,
    drift,
    electrical,
)
from .core import bias as bias_mod
from .core import inverter_cal as inverter_cal_mod
from .core import quantiles as quantiles_mod
from .core.drift import loss_streak as _loss_streak
from .core.learning_inputs import (
    DayAheadSample as _DayAheadSample,  # noqa: F401 - coordinator compatibility
)
from .core.provenance import bounded_provenance
from .core.time_axis import complete_utc_hours
from .core.training_plan import TrainingContext, plan_training
from .core.types import ScoreboardExclusion as Exclusion

_LOGGER = logging.getLogger(__name__)

# Nightly training/snapshot job local wall-clock (SPEC §2: ~01:30 local).
_NIGHTLY_HOUR = 1
_NIGHTLY_MINUTE = 30


async def async_nightly_job(coord, now: datetime | None = None) -> None:
    """Snapshot today's issued forecast, log actuals, train + guard.

    Order (all idempotent, keyed by ISO date):
      1) snapshot the issued (v2 dual-curve) forecast for today;
      2) read yesterday's measured per-module energy from LTS (day gate);
      3) take a rollback snapshot of the pre-training learner state;
      4) collapse detector on yesterday (freeze BOTH learners today if
         dropout);
      5) train the day-ahead RLS bias + the shademap under label gates;
      6) drift monitor: update rolling MAE, auto-disable a losing layer.

    Every step is wrapped so a single failure never aborts the rest or
    crashes HA (SPEC §9.7). Recorder reads run in the recorder executor.
    """
    from . import _dc_review, _shadow_trial
    from ._scoreboard_glue import (
        discard_scoreboard_day,
        record_scoreboard_check,
        remember_confirmed_late_issue,
    )

    stamp = now or dt_util.utcnow()
    zone = time_zone_state(coord, stamp)
    today = dt_util.as_local(stamp).date()

    coord._load_learner_states()
    reconcile_drift_learning_basis(coord)

    # 1) Snapshot the forecast we are issuing today (v2 dual-curve).
    await coord._snapshot_issued(today)
    if time_zone_state(coord, stamp) != zone:
        return

    # 2-6) Catch-up sweep: run the actuals-read + training/guard logic for
    # every closed day back to the last one we processed, bounded to a few
    # days (SPEC §9.7 idempotent/date-keyed). A missed 01:30 job (HA down at
    # night, multi-day outage) would otherwise silently lose those days'
    # training, drift and collapse detection.
    yesterday = today - timedelta(days=1)
    coord._counter_checks = {}
    for day in coord._catchup_days(yesterday):
        if time_zone_state(coord, stamp) != zone:
            return
        iso = day.isoformat()
        if not archived_day_matches_time_zone(coord, iso):
            continue
        if conflicting_meters(coord._site):
            # A DC binding conflict disqualifies whole-site DC evidence,
            # including old verified labels. An independent AC meter can score.
            if usable_ac_binding(coord._site):
                from ._ac_score import assess_ac_day

                try:
                    await assess_ac_day(coord, day)
                except Exception:
                    _LOGGER.warning("AC comparison failed for %s", day, exc_info=True)
            continue
        verified = coord._store.has_verified_actuals(iso)
        trained = coord._store.is_day_trained(iso)
        confirmed_late = False
        needs_units = verified and not coord._store.has_verified_power(iso)
        if verified and not needs_units:
            _shadow_trial.assess(coord, day, before_refresh=True)
            # Preserve the chronology established by the stored readings
            # before a reread can replace them. Old verified labels can prove
            # production even when their original entity IDs are unavailable.
            previous_issue = coord._store.get_issued(iso)
            if previous_issue and remember_confirmed_late_issue(coord, IssuedSnapshot.from_dict(previous_issue), day):
                confirmed_late = True
                discard_scoreboard_day(coord, iso)
                _discard_drift_day(coord, iso)
        changed_binding = verified and not _bindings_match(coord, iso)
        recorded_bindings = coord._store.actuals_bindings(iso) if verified else None
        preserve_dc = verified and iso in coord._scoreboard_state.days and (
            needs_units or changed_binding or recorded_bindings is None
        )
        refreshed = False
        reading = None
        actuals_reason = Exclusion.MISSING_ACTUALS
        missing_hours = None
        if not preserve_dc and (
            needs_units or changed_binding or (verified and _actuals_need_refresh(coord, day)) or (not verified and not trained)
        ):
            coord._last_actuals_local_edges_complete = False
            coord._last_actuals_first_edge_production = None
            coord._last_actuals_shademap_clip_hours = {}
            read = await coord._read_actuals_safe(day)
            if time_zone_state(coord, stamp) != zone:
                return
            if read is None:
                actuals_reason = Exclusion.ACTUALS_READ_FAILED
            else:
                reading = getattr(read, "reading", None)
                daily, hourly = read
                # A day that failed the frozen-channel gate returns empty;
                # do NOT record it, so a later manual re-run can fill it.
                if daily and hourly:
                    refreshed = coord._store.record_verified_actuals(
                        iso, daily, hourly,
                        local_day_edges_complete=coord._last_actuals_local_edges_complete,
                        first_edge_production=coord._last_actuals_first_edge_production,
                        shademap_clip_hours=coord._last_actuals_shademap_clip_hours,
                        # The Store compares the retained binding exactly. A
                        # legacy spelling of the same ID still names this port.
                        bindings=(recorded_bindings if recorded_bindings and not changed_binding
                                  else actual_meter_bindings(coord)),
                        replace_binding=changed_binding,
                    )
                elif (dropout := getattr(coord, "_last_actuals_dropout", None)):
                    actuals_reason = Exclusion(dropout["reason"])
                    missing_hours = dropout.get("missing_hours")
                # Learning visibility (0.23.1): fold the outcome into the
                # persisted discard streak so "we ran all week and learned
                # NOTHING" becomes a repair issue naming the responsible gate,
                # instead of a warning line per night. Only reached when a read
                # actually happened — an already-recorded day was counted when
                # it was first read, and a recorder IO failure (read is None) is
                # not a label-gate verdict.
                if not verified:
                    coord._record_actuals_outcome(day, accepted=bool(daily and hourly))
        elif verified and not preserve_dc and not confirmed_late:
            # Complete training labels need no refresh. Five-minute revisions
            # belong only to the independent interval and phase comparisons.
            reading = await _dc_review.read_revision(coord, day)
            if time_zone_state(coord, stamp) != zone:
                return
        # AC totals remain independently verifiable when a DC channel sleeps
        # at dawn. The same Recorder read also serves inverter calibration.
        ac_read = None
        if coord._site.ac_actual_entity:
            from ._ac_score import assess_ac_day

            try:
                ac_read = await assess_ac_day(coord, day)
            except Exception:
                _LOGGER.warning("AC comparison failed for %s", iso, exc_info=True)
        if time_zone_state(coord, stamp) != zone:
            return

        buckets, collapse = None, None
        if reading is not None and not confirmed_late:
            buckets, collapse = await _dc_review.nightly(coord, day, reading)
            if time_zone_state(coord, stamp) != zone:
                return
        if reading is not None:
            from . import _lead_time

            _lead_time.close_day(coord, day, buckets, collapse, reading)
        _shadow_trial.assess(coord, day, five_minute=buckets, collapse=collapse)
        await _shadow_trial.check_counters(coord, day)
        if time_zone_state(coord, stamp) != zone:
            return
        if preserve_dc:
            # Preserve a scored day's original common forecast/measurement basis.
            reason = Exclusion.METER_BINDING_CHANGED if changed_binding else Exclusion.UNKNOWN_METER_BINDING
            record_scoreboard_check(coord, iso, reason)
            continue
        if not coord._store.has_verified_power(iso):
            if not confirmed_late:
                record_scoreboard_check(coord, iso, actuals_reason, missing_hours)
            continue
        if not actuals_match_metering(coord, iso):
            if not confirmed_late:
                record_scoreboard_check(coord, iso, Exclusion.METER_BINDING_CHANGED)
            continue
        issued = coord._store.get_issued(iso)
        # Older snapshots stay readable, but only an archive with affirmative
        # slot evidence can authorize new training and quality scores.
        if issued is None:
            record_scoreboard_check(coord, iso, Exclusion.MISSING_ISSUE)
        elif IssuedSnapshot.from_dict(issued).complete_weather_hours is None:
            if not confirmed_late:
                record_scoreboard_check(coord, iso, Exclusion.MISSING_WEATHER_EVIDENCE)
        else:
            await _train_and_score_day(coord, day, reevaluate_drift=trained and refreshed)
        # Calibration compares the two meters directly, independent of the
        # issued weather. Both sides need complete five-minute evidence.
        try:
            if ac_read is None:
                await coord._train_inverter_cal(day)
            else:
                await train_inverter_cal(coord, day, ac_read=ac_read)
        except Exception:  # pragma: no cover - never crash the scheduler
            _LOGGER.warning(
                "Nightly inverter calibration failed for %s", day, exc_info=True
            )

    # Older retained counter days need a preceding day for the lifetime
    # baseline. Never replay learning, calibration or AC scoring here.
    for age in range(9, NIGHTLY_CATCHUP_MAX_DAYS, -1):
        if time_zone_state(coord, stamp) != zone:
            return
        await _shadow_trial.check_counters(coord, today - timedelta(days=age), backfill=True)


async def _train_and_score_day(coord, day: date, *, reevaluate_drift: bool = False) -> None:
    """Apply independent learner and scoring steps to verified nightly inputs."""
    try:
        iso = day.isoformat()
        issued = coord._store.get_issued(iso)
        if issued and not issue_time_zone_matches(coord, issued.get("issue_time_zone")):
            return
        snap = IssuedSnapshot.from_dict(issued) if issued else None
        if snap and coord._issued_after_cutoff(snap, day):
            _withdraw_if_confirmed_late(coord, iso, snap, day)
        elif reevaluate_drift:
            # Refreshed measurements can replace a verdict only if the
            # archived curve still describes the current learning basis.
            if snap is not None and _issued_matches_learning_basis(coord, issued):
                actuals = coord._store.get_actuals(iso)
                if not coord._is_collapse_day(iso, issued, actuals):
                    coord._update_drift(iso, issued, actuals)
        else:
            await coord._train_and_guard(day)
    except Exception:  # pragma: no cover - never crash the scheduler
        _LOGGER.warning("Nightly training/guard failed for %s", day, exc_info=True)
    try:
        await coord._score_scoreboard_day(day)
    except Exception:  # never crash the scheduler on scorer or store failure
        _LOGGER.warning("Nightly scoreboard scoring failed for %s", day, exc_info=True)
        from ._scoreboard_glue import record_scoreboard_check

        record_scoreboard_check(coord, day.isoformat(), Exclusion.SCORING_ERROR)


def catchup_days(coord, latest: date) -> list[date]:
    """Revisit the bounded window, including holes before newer recorded days.

    Actuals, training, scoring and inverter calibration have independent
    date guards: a successful newer step must never hide an older failed one.
    """
    return [latest - timedelta(days=offset)
            for offset in reversed(range(NIGHTLY_CATCHUP_MAX_DAYS))]


async def snapshot_issued(coord, today: date) -> None:
    """Record today's issued forecast as a v2 dual-curve snapshot."""
    if (coord.data is None or not getattr(coord, "last_update_success", True)
            or coord._store.get_issued(today.isoformat()) is not None):
        return
    # Slice the full-horizon curves to the snapshot's own LOCAL day so the
    # 90-day issued ring never carries 4 days of hours per snapshot (store
    # size / flash-wear) and every nightly consumer sees exactly one day.
    iso = today.isoformat()
    data = coord.data
    generation = getattr(coord, "_last_result", None)
    context = generation_for(coord, generation)
    if context is not None and not has_current_time_zone(coord, context):
        return
    time_zone = context.time_zone if context is not None else coord.hass.config.time_zone
    tz = (context.tz if context is not None else dt_util.get_time_zone(time_zone)) or UTC
    raw_hourly = _filter_hourly_to_local_day(
        data.get(DATA_KEY_RAW_HOURLY_WH, {}), iso)
    corrected_hourly = _filter_hourly_to_local_day(
        data.get(DATA_KEY_CORRECTED_HOURLY_WH, {}), iso)
    # Consume the published generation synchronously. The weather cache and
    # learner states can already have advanced while its successor is computing.
    cloud_classes, cell_transitions, snow_hours, regimes = _hourly_learning_weather(coord, iso)
    eta, _eta_source = coord._forecast_inverter_eta(generation)
    invalid_weather_hours: tuple[str, ...] = ()
    hours = None
    complete_hours = None
    complete_day = None
    raw_daily: dict[str, float] = {}
    corrected_daily: dict[str, float] = {}
    plane_daily = None
    if generation is not None:
        hours = _issued_weather_hours(generation, iso, tz)
        complete_hours = tuple(sorted(hours))
        invalid_weather_hours = tuple(sorted(_local_day_hour_keys(today, tz=tz) - hours))
        complete_day = iso in _complete_local_days(
            generation.slot_starts, generation.invalid_weather_slots, tz,
        )
        if complete_day:
            # Core results integrate quarter-hours by local date before any
            # UTC-hour grouping. A known all-dark day can have no energy bucket.
            raw_daily[iso] = generation.raw_daily_kwh.get(iso, 0.0)
            corrected_daily[iso] = generation.daily_kwh.get(iso, 0.0)
            indices = [i for i, start in enumerate(generation.slot_starts)
                       if start.astimezone(tz).date() == today]
            plane_daily = {
                plane.name: {
                    layer: sum(values[i] for i in indices) * SLOT_HOURS
                    for layer, values in (
                        ("raw", plane.raw_watts), ("slow", plane.slow_watts), ("corrected", plane.watts),
                    )
                    if len(values) == len(generation.slot_starts)
                }
                for plane in generation.plane_results
            }
    per_plane = coord._per_plane_modeled(iso, covered_hours=hours)
    provenance = bounded_provenance(data.get("provenance"))
    bands = {}
    quantile_curves = data.get("quantile_curves") or {}
    for key in ("p10", "p50", "p90"):
        if isinstance(quantile_curves.get(key), dict):
            bands[f"dc_{key}_slot_wh"] = _filter_hourly_to_local_day(quantile_curves[key], iso)
    for key in ("p10", "p90"):
        if isinstance(data.get(f"wh_period_ac_{key}"), dict):
            bands[f"ac_{key}_slot_wh"] = _filter_hourly_to_local_day(data[f"wh_period_ac_{key}"], iso)
    computed = data.get("computed_at")
    issued = data.get("issued_at")
    archived = dt_util.utcnow().isoformat()
    snapshot = IssuedSnapshot(
        issued_at=issued if isinstance(issued, str) else "",
        computed_at=computed if isinstance(computed, str) else None,
        archived_at=archived,
        issue_time_zone=time_zone,
        ac_meter_source=data.get("ac_meter_source"),
        corrected_ac_hourly_wh=(
            _filter_hourly_to_local_day(data["hourly_wh_ac"], iso)
            if isinstance(data.get("hourly_wh_ac"), dict) else None
        ),
        status=str(data.get("status", "")),
        raw_hourly_wh=raw_hourly,
        corrected_hourly_wh=corrected_hourly,
        raw_daily_kwh=raw_daily,
        corrected_daily_kwh=corrected_daily,
        per_plane=per_plane,
        cloud_class_by_hour=cloud_classes,
        cell_transition_hours=cell_transitions,
        snow_hours=snow_hours,
        # Slow-only (shademap ∘ physics, no day-ahead) curve for the drift
        # monitor's per-layer attribution (audit #13b); {} when the slow layer
        # is inactive (slow-only == raw, so nothing extra is stored).
        slow_only_hourly_wh=_slow_only_hourly(generation, raw_hourly),
        # Site DC->AC efficiency in effect right now, so the issued AC curve can be
        # reconstructed later without hindsight (IRC-5/SCT-4).
        eta=eta,
        provenance=provenance,
        bands=bands or None,
        invalid_weather_hours=invalid_weather_hours,
        complete_weather_hours=complete_hours,
        weather_day_complete=complete_day,
        per_plane_daily_wh=plane_daily,
        first_local_edge_production=_first_modeled_local_edge(generation, today, tz),
        leading_edge_forecast_known=True if complete_day else None,
    )
    raw = snapshot.to_dict()
    if regimes:
        raw["forecast_regime_by_hour"] = regimes
    if isinstance(binding := data.get("forecast_dc_bindings_sha256"), str):
        raw["dc_source"] = binding
    if context is not None and any(g.ac_actual_entity for g in context.site.groups):
        from .core.ac_comparison import inverter_binding

        raw["inverter_ac_source"] = inverter_binding(coord.entry.entry_id, context.site)
    if complete_day:
        from . import _forecast_history

        _forecast_history.freeze_headline(raw, data, context, today)
    coord._store.record_issued(iso, raw)
    # The normal archive is durable independently of the optional calculation.
    try:
        from . import _shadow_trial

        await _shadow_trial.capture(coord, today, raw, generation, data)
    except Exception:
        _LOGGER.warning("Shadow calculation failed for %s", iso, exc_info=True)


def _first_modeled_local_edge(generation, day: date, tz: tzinfo) -> str | None:
    if generation is None:
        return None
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    cutoff = _next_utc_hour_boundary(start)
    if start == cutoff:
        return None
    invalid = set(generation.invalid_weather_slots)
    for index, slot in enumerate(generation.slot_starts):
        if slot >= cutoff:
            break
        if start <= slot and slot not in invalid and any(
            index < len(curve) and curve[index] > 0.0
            for curve in (generation.raw_total_watts, generation.total_watts)
        ):
            return dt_util.as_utc(slot).isoformat()
    return None


def _issued_weather_hours(generation, iso: str, tz: tzinfo) -> set[str]:
    return {
        hour.isoformat()
        for hour in complete_utc_hours(generation.slot_starts, generation.invalid_weather_slots)
        if hour.astimezone(tz).date().isoformat() == iso
    }


def _slow_only_hourly(result, raw_hourly: dict[str, float]) -> dict[str, float]:
    """Aggregate the engine's shademap-only DC, before any scalar correction."""
    if result is None or result.correction_source not in {
        CORRECTION_SOURCE_SHADEMAP, CORRECTION_SOURCE_BOTH,
        CORRECTION_SOURCE_SHADEMAP_DAY_AHEAD, CORRECTION_SOURCE_ALL,
    }:
        return {}
    series = [plane.slow_watts for plane in result.plane_results]
    out: dict[str, float] = {}
    for start, planes in zip(result.slot_starts, zip(*series, strict=False), strict=False):
        hour = _hour_key(start)
        if hour in raw_hourly:
            out[hour] = out.get(hour, 0.0) + sum(planes) * SLOT_HOURS
    return out


async def train_and_guard(coord, day: date) -> None:
    """Steps 3-6 of the nightly job for a closed calendar ``day``."""
    if conflicting_meters(coord._site):
        return
    iso = day.isoformat()
    if needs_power_verification(coord, iso):
        return
    # Idempotence guard (verify finding 2026-07-06): the startup catch-up
    # re-sweeps the last processed day on EVERY restart / options reload,
    # and neither the RLS update nor the drift-streak counters are
    # internally idempotent — an unguarded re-run double-counts the same
    # training sample and double-increments the loss streak (spurious
    # auto-disable after 4 restarts on a bad-weather streak).
    if coord._store.is_day_trained(iso):
        _LOGGER.debug("Training for %s already recorded; skipping", iso)
        return
    # The day whose SERVED forecast the geometric freeze protects: the day
    # AFTER the analyzed collapse (snow still on the panels the next day).
    next_iso = (day + timedelta(days=1)).isoformat()

    issued = coord._store.get_issued(iso)
    actuals = coord._store.get_actuals(iso)

    # A late startup can archive today's nowcast. Preserve it for inspection,
    # but keep retrospective targets out of all whole-day learner decisions.
    if issued:
        snap = IssuedSnapshot.from_dict(issued)
        if coord._issued_after_cutoff(snap, day):
            return
        if not _issued_matches_learning_basis(coord, issued):
            # Leave the date unconsumed. Historical scoring still uses the
            # archived curve, and calibration can use the independent meters.
            _LOGGER.debug("Skipping training for %s: issued learning basis changed", iso)
            return

    context = TrainingContext(
        day=day, already_trained=False, has_issued=bool(issued), has_actuals=bool(actuals),
        collapsed=coord._is_collapse_day(iso, issued, actuals),
        frozen_date=coord._drift_state.collapse_frozen_date,
    )
    plan = plan_training(context)
    # The pure plan exposes intended mutations. Keep the historical application
    # order: rollback first, freeze, geometry, empirical bands, drift, date marker.
    if plan.rollback_snapshot:
        coord._maybe_push_rollback_snapshot(iso)
    if plan.freeze_changed:
        coord._set_collapse_frozen_date(plan.freeze_date)
    if context.collapsed:
        _LOGGER.info("Collapse detected for %s: freezing geometric learners for %s",
                     iso, next_iso)
    if plan.train_geometric:
        coord._train_day_ahead(iso, issued, actuals)
        coord._train_shademap(iso, issued, actuals)
    if plan.train_empirical:
        coord._train_quantiles_day(day)
        coord._update_drift(iso, issued, actuals)
    if plan.mark_consumed:
        coord._store.mark_day_trained(iso)


def set_collapse_frozen_date(coord, iso: str | None) -> None:
    """Persist the collapse-freeze date into DriftState (survives restart)."""
    if coord._drift_state.collapse_frozen_date == iso:
        return
    coord._drift_state = _replace_drift(
        coord._drift_state, collapse_frozen_date=iso
    )
    coord._persist_drift_state()


def train_quantiles_day(coord, day: date) -> None:
    """Sample one closed ``day`` into the quantile relative-error ring.

    NO-LEAKAGE + consistent frame (SPEC §11.1): the relative error is
    ``measured_hourly / issued-CORRECTED-hourly`` — the SAME issued corrected
    curve the scoreboard scores and the bands are later applied to, RESTRICTED
    to the metered planes (:func:`metered_modeled_hourly`): the measured sum
    only ever covers planes with an ``actual_entity``, so an unmetered plane
    inside the modeled total would read as a permanent fractional deficit and
    drag every relerr (hence P50) down by the metering share. Each daylight
    hour whose corrected Wh exceeds QUANTILE_MIN_FORECAST_WH becomes
    one sample, classed by the issued snapshot's forecast cloud class for that
    hour (``cloud_class_by_hour``) x the local day part — the identical
    (class x part) taxonomy the day-ahead bias and the applier use. Gated on
    the quantiles kill switch; needs both the issued snapshot and hourly
    actuals for the day, else it is a no-op (retried by a later catch-up).
    Idempotence is provided by the same ``is_day_trained`` marker as the
    learners (see :meth:`_train_and_guard`).
    """
    if not coord._quantiles_enabled:
        return
    samples = quantile_samples(coord, day)
    if not samples:
        return
    # Date-stamp every sample with the trained day's ISO date so the ring is
    # date-windowed and the collapse gate can count distinct days (SPEC §11.1).
    coord._quantile_state = quantiles_mod.train_quantiles(
        coord._quantile_state, samples, training_date=day.isoformat()
    )
    coord._persist_quantile_state()


async def train_inverter_cal(
    coord, day: date, *, ac_read: tuple[str, dict[str, float]] | None = None,
) -> None:
    """Calibrate the site inverter DC->AC efficiency for a closed ``day``.

    NEVER load-bearing (AC-side Phase 3). Gated + degrading at every step:
      * no ``ac_actual_entity`` configured -> no-op (no whole-site AC meter);
      * no stored per-module DC hourly actuals for the day -> no-op (the DC
        learners read + persisted them earlier in the sweep);
      * an empty / failed AC-meter read -> no-op.

    For each hour present in BOTH the summed per-module DC hourly actuals AND the
    whole-site AC meter, form ``(p_ac_w, p_dc_w) = (ac_wh, dc_wh)`` (Wh over one
    hour == mean W) and build an eligible ratio: the DC must clear
    INVERTER_CAL_MIN_LOAD_W and the hour must be UNCLIPPED (clip-headroom proxy:
    datasheet-derived AC of EACH group sits below
    INVERTER_CAL_CLIP_HEADROOM_FRAC of that group's AC ceiling — gated on the
    INDEPENDENT DC side so a meter glitch cannot both pass the gate and corrupt
    the ratio). Groupless sites have no modeled clip ceiling. The eligible ratios fold
    into the EMA via ``inverter_cal.update`` (out-of-band ratios self-drop), and
    the state is persisted only when it actually changed. A day with 0 eligible
    (or only out-of-band) hours leaves the calibration untouched.
    """
    iso = day.isoformat()
    if not archived_day_matches_time_zone(coord, iso):
        return
    stamp = dt_util.utcnow()
    zone = time_zone_state(coord, stamp)
    site = coord._site
    if conflicting_meters(site):
        return
    source = coord._inverter_cal_source()
    if source is None:
        _channel_health.reconcile_eta_source(coord, source)
        return  # no whole-site AC meter -> calibration is a pure no-op
    if needs_power_verification(coord, iso):
        return
    if (coord._inverter_cal_state.source == source
            and coord._store.is_inverter_day_trained(iso)):
        return
    # Summed per-module DC hourly actuals (already read + stored for the DC
    # learners earlier in the sweep): {iso_hour: wh}. Absent -> nothing to
    # calibrate against (a later catch-up re-runs the day once LTS is complete).
    hourly_actuals = coord._store_hourly_actuals(iso)
    if any(
        not plane.actual_entity
        or not (hourly_actuals or {}).get(plane.name)
        for plane in site.planes
    ):
        # The AC meter covers the whole site. A partial DC denominator would
        # inflate AC/DC and either poison eta or make every sample look
        # implausible; calibration therefore requires complete DC metering.
        return
    # Coverage is a per-HOUR invariant too: the shared aggregator only returns
    # the local-day intersection carried by every metered plane, so an AC/DC
    # ratio can never receive a partial denominator after a recorder gap.
    site_dc_by_hour = coord._site_measured_hourly(iso, hourly_actuals)
    dc_by_hour = site_dc_by_hour or {}
    if not dc_by_hour:
        return
    # Whole-site AC hourly energy from the meter (sign-corrected at the read
    # boundary). A recorder read failure is contained HERE (defense-in-depth with
    # the sweep-level guard) so an AC-read hiccup never aborts the DC nightly job.
    try:
        if ac_read is None:
            ac_by_hour = await coord._async_read_ac_actuals(day)
        elif ac_read[0] == source:
            ac_by_hour = ac_read[1]
        else:
            return
    except Exception:  # pragma: no cover - recorder is best-effort
        _LOGGER.warning(
            "Inverter-cal AC-meter read failed for %s; calibration untouched",
            iso, exc_info=True,
        )
        return
    if not ac_by_hour or coord._inverter_cal_source() != source or time_zone_state(coord, stamp) != zone:
        return
    # An overlapping invocation may have folded this date during the meter read.
    if (coord._inverter_cal_state.source == source
            and coord._store.is_inverter_day_trained(iso)):
        return

    ratios: list[float] = []
    for hkey, dc_wh in dc_by_hour.items():
        ac_wh = ac_by_hour.get(hkey)
        if ac_wh is None:
            continue
        dc_w = float(dc_wh)  # Wh over 1 h == mean W
        ac_w = float(ac_wh)
        # Test headroom per configured inverter, not against one summed site
        # ceiling. A heavily loaded group cannot borrow unused headroom from a
        # sibling. Ungrouped sites have no modeled clip and are therefore
        # eligible; ungrouped planes on a mixed site likewise do not consume a
        # configured group's headroom.
        clip_headroom_ok = True
        for group in site.groups:
            group_dc = sum(
                float(hourly_actuals.get(name, {}).get(hkey, 0.0))
                for name in group.plane_names
            )
            eta = electrical._clamp_eta(group.inverter_efficiency)
            if eta * group_dc >= (
                group.ac_limit_w * INVERTER_CAL_CLIP_HEADROOM_FRAC
            ):
                clip_headroom_ok = False
                break
        r = inverter_cal_mod.eligible_ratio(
            ac_w, dc_w, clip_headroom_ok=clip_headroom_ok
        )
        if r is not None:
            ratios.append(r)
    if not ratios:
        return
    # RAW-ratio diagnostic (v0.20): record the measured AC/DC ratio BEFORE the
    # plausibility band, incl. out-of-band samples the EMA will drop. When the
    # DC sensors themselves mis-scale (e.g. ports reading ~25 % high), the true
    # ratio sits OUTSIDE [INVERTER_CAL_MIN, INVERTER_CAL_MAX] — the calibration
    # then correctly refuses to fold it, but without this diagnostic the
    # operator would never SEE the evidence (n stays 0, eta unknown). Kept
    # transient on the coordinator (not persisted): it is evidence, not state,
    # and the next nightly refreshes it.
    srt = sorted(ratios)
    mid = len(srt) // 2
    raw_median = (
        srt[mid] if len(srt) % 2 else (srt[mid - 1] + srt[mid]) / 2.0
    )
    in_band = sum(
        1 for r in ratios if INVERTER_CAL_MIN <= r <= INVERTER_CAL_MAX
    )
    coord._inverter_cal_raw_source = source
    coord._inverter_cal_raw = {
        "date": iso,
        "median_ratio": round(raw_median, 4),
        "n": len(ratios),
        "in_band_n": in_band,
    }
    # η plausibility watchdog (SPEC §10): fold the day's median into the
    # persisted out-of-band streak — raises ISSUE_ETA_OUT_OF_BAND after
    # INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS consecutive out-of-band days, clears
    # it on the first day back in band. Pure visibility, never load-bearing.
    _channel_health.record_eta_calibration_outcome(
        coord, day, median_ratio=raw_median
    )
    previous = coord._inverter_cal_state
    baseline = previous if previous.source == source else InverterCalState(source=source)
    new_state = inverter_cal_mod.update(baseline, ratios)
    if new_state is baseline:
        return  # every ratio was out of band -> nothing folded, state unchanged
    coord._inverter_cal_state = new_state
    coord._store.record_inverter_training(iso, new_state)


def train_day_ahead(
    coord, iso: str, issued: dict | None, actuals: dict | None
) -> None:
    """Train the day-ahead RLS bias from the issued (slow-only) vs actuals day.

    Aggregates the issued slow-only hourly curve (shademap ∘ physics; B2) and
    the measured site energy into
    (cloud class x day part) day-parts and runs one RLS step per part. The
    cloud class is derived from the issued snapshot's per-plane k_c/ghi where
    available; absent that (v0.1 issued), we fall back to CLEAR so the RLS
    still learns a coarse bias. Idempotent: a night already reflected in the
    state is guarded by the date-keyed nightly scheduling.
    """
    if not coord._learner_config.day_ahead_enabled:
        return
    if (
        coord._drift_state.day_ahead_disabled
        or coord._drift_state.fast_disabled  # legacy v1 alias
    ):
        return
    if not issued or not actuals:
        return
    samples = day_ahead_training_samples(coord, iso, issued, actuals)
    if not samples:
        return
    try:
        coord._bias_state = bias_mod.train_day_ahead_bias(
            coord._bias_state, samples, limit_updates=coord._learner_config.limit_day_ahead_updates,
        )
    except NotImplementedError:
        return
    except Exception:  # pragma: no cover - defensive
        _LOGGER.debug("train_day_ahead_bias failed", exc_info=True)
        return
    coord._persist_bias_state()


def train_shademap(
    coord, iso: str, issued: dict | None, actuals: dict | None
) -> None:
    """Train the shademap from the issued per-plane hourly modeled vs LTS.

    For each plane and each hour with a quasi-clear sample, compute the
    beam-referenced transmittance ``T = (P_measured - P_diffuse) / P_beam``
    (against the UNGATED beam reference the snapshot stores, FIX-3) and
    EMA-update the matched bin (SPEC §9.1). Measured hourly per-plane energy
    comes from the store's hourly-actuals ring (populated by the nightly LTS
    read); when absent the shademap does not train that night (SPEC §12.1
    attempt-not-blocker).

    Measured-side clearness gate: the whole day must have
    measured site energy within a band of the modeled forecast, otherwise the
    forecast wrongly called it clear and every hour would write pure weather
    error into the geometric map. A day that fails this gate trains nothing.
    """
    if not coord._learner_config.slow_enabled:
        return
    if coord._drift_state.slow_disabled:
        return
    if coord._slow_frozen():
        return  # collapse freeze silences the geometric learner today/next
    if not issued:
        return
    samples = shademap_inputs(coord, iso, issued)
    if not samples:
        return
    state = coord._shademap_state
    trained = False
    for sample in samples:
        state, changed = coord._train_channel(
            state, sample.channel, sample.modeled, sample.measured_by_hour,
            censored_hours=sample.censored_hours,
        )
        trained = trained or changed
    if trained:
        coord._shademap_state = state
        coord._persist_shademap_state()


def reconcile_drift_learning_basis(coord) -> None:
    """Withdraw persisted verdicts from archives with an incompatible basis."""
    state = coord._drift_state
    days = state.daily_mae.keys() | state.loss_evidence.keys()
    freeze_source = None
    if state.collapse_frozen_date is not None:
        with suppress(ValueError, OverflowError):
            freeze_source = (date.fromisoformat(state.collapse_frozen_date) - timedelta(days=1)).isoformat()
        if freeze_source is not None:
            days.add(freeze_source)
    stale = {
        day for day in days
        if (issued := coord._store.get_issued(day)) is not None
        and issue_time_zone_matches(coord, issued.get("issue_time_zone"))
        and not _issued_matches_learning_basis(coord, issued)
    }
    _discard_drift_days(coord, stale, clear_freeze=freeze_source in stale)


def _discard_drift_day(coord, iso: str) -> None:
    """Withdraw a date later shown to have an ineligible issued forecast."""
    _discard_drift_days(coord, {iso})


def _discard_drift_days(coord, skipped: set[str], *, clear_freeze: bool = False) -> None:
    state = coord._drift_state
    if not clear_freeze and not (skipped & (state.daily_mae.keys() | state.loss_evidence.keys())):
        return
    daily = {day: entry for day, entry in state.daily_mae.items() if day not in skipped}
    evidence = {day: legs for day, legs in state.loss_evidence.items() if day not in skipped}
    day_ahead, _ = _loss_streak(evidence, LEARNER_LAYER_DAY_AHEAD)
    slow, _ = _loss_streak(evidence, LEARNER_LAYER_SLOW)
    if state.day_ahead_disabled or state.fast_disabled:
        day_ahead = 0
    if state.slow_disabled:
        slow = 0
    coord._drift_state = _replace_drift(
        state, daily_mae=daily, loss_evidence=evidence, day_ahead_loss_streak=day_ahead,
        fast_loss_streak=day_ahead, slow_loss_streak=slow,
        collapse_frozen_date=None if clear_freeze else state.collapse_frozen_date,
    )
    coord._persist_drift_state()


def _withdraw_if_confirmed_late(coord, iso: str, snap: IssuedSnapshot, day: date) -> None:
    from ._scoreboard_glue import discard_scoreboard_day, remember_confirmed_late_issue

    if remember_confirmed_late_issue(coord, snap, day):
        discard_scoreboard_day(coord, iso)
        _discard_drift_day(coord, iso)


def update_drift(
    coord, iso: str, issued: dict | None, actuals: dict | None
) -> None:
    """Rolling daylight-MAE drift monitor with per-layer auto-disable (SPEC §9.8).

    Decomposes the persisted stack as ``corrected = slow ∘ day-ahead`` and attributes a
    "losing" day to the GUILTY layer only, so an innocent layer is never
    auto-disabled and rolled back alongside a drifting sibling (audit #13b). A
    layer is "losing" when its challenger daylight-hour MAE beats its reference by
    more than DRIFT_LOSS_MARGIN (relative) AND by more than DRIFT_LOSS_MIN_ABS_WH
    (absolute) — the absolute floor keeps a rounding-scale delta on a
    well-trained/clear day from counting as a loss:
      * SLOW (shademap): slow-only MAE vs raw physics MAE — the shademap made
        pure physics worse;
      * DAY-AHEAD: corrected MAE vs slow-only MAE — the day-ahead factor
        made the slow-only curve worse.
    The two streaks advance INDEPENDENTLY from their own signal (a non-losing
    leg resets only that layer's streak). DRIFT_LOSS_STREAK_DAYS consecutive
    losing days auto-disables that layer, raises a repair issue and rolls it
    back; the flag stays until the user re-enables in the options flow. The
    window is trimmed to DRIFT_WINDOW_DAYS.

    LEGACY fallback: without a slow-only curve the monitor can still judge the
    day-ahead leg against RAW, but does not invent a slow-layer verdict.

    Scope note (FIX-1 residual): the 01:30 issued snapshot's corrected-vs-raw
    delta reflects shademap + day-ahead only (the intraday scalar is neutral
    at night). That is intentional — this monitor bounds the two PERSISTED
    learners; the intraday scalar is transient, restart-neutral and clamped
    to [0.25, 2.5], so it needs no drift bound.
    """
    if not issued or not actuals or not actuals_match_metering(coord, iso):
        return
    snap = IssuedSnapshot.from_dict(issued)
    day = date.fromisoformat(iso)
    if coord._issued_after_cutoff(snap, day):
        _withdraw_if_confirmed_late(coord, iso, snap, day)
        return
    if not _issued_matches_learning_basis(coord, issued):
        return
    measured_wh = daily_dc_wh(actuals)
    if measured_wh is None:
        return
    decision = _evaluate_drift_day(coord, iso, issued, snap, day, measured_wh)
    if decision is not None:
        _apply_drift_decision(coord, decision)


def _apply_drift_decision(coord, decision: drift.DriftDecision) -> None:
    """Roll back before resetting dependent learners and persisting the verdict."""
    day_ahead_disabled = (
        coord._drift_state.day_ahead_disabled
        or coord._drift_state.fast_disabled
    )
    slow_disabled = coord._drift_state.slow_disabled
    if decision.day_ahead_start is not None:
        day_ahead_disabled = True
        coord._restore_layer_snapshot(LEARNER_LAYER_DAY_AHEAD, decision.day_ahead_start)
        coord._raise_repair_issue(ISSUE_FAST_LEARNER_DISABLED)
        _LOGGER.warning(
            "Day-ahead learner auto-disabled after %d losing days",
            DRIFT_LOSS_STREAK_DAYS,
        )
    if decision.slow_start is not None:
        slow_disabled = True
        coord._restore_layer_snapshot(LEARNER_LAYER_SLOW, decision.slow_start)
        coord._raise_repair_issue(ISSUE_SLOW_LEARNER_DISABLED)
        _LOGGER.warning("Slow learner auto-disabled after %d losing days", DRIFT_LOSS_STREAK_DAYS)

        # Day-ahead theta is fitted on Slow-only. Removing Slow changes that
        # feature basis immediately, so reopen RLS adaptation while retaining
        # theta as a bounded starting estimate.
        coord._bias_state = bias_mod.reseed_day_ahead_bias(
            coord._bias_state, n_cap=DAY_AHEAD_BIAS_RESEED_N
        )
        coord._persist_bias_state()
    if decision.day_ahead_start is not None or decision.slow_start is not None:
        # Quantile residuals are relative to the issued corrected stack. Once a
        # layer is removed, the old population no longer describes served P50.
        coord._quantile_state = QuantileState()
        coord._persist_quantile_state()

    # Preserve the option-seen + collapse-freeze fields (replace, not
    # reconstruct, so the FIX-5 transition memory + FIX-7 freeze survive).
    coord._drift_state = _replace_drift(
        coord._drift_state,
        daily_mae=decision.daily,
        loss_evidence=decision.evidence,
        day_ahead_loss_streak=decision.day_ahead_streak,
        # Keep v1 aliases synchronized for old dashboards/store readers.
        fast_loss_streak=decision.day_ahead_streak,
        slow_loss_streak=decision.slow_streak,
        day_ahead_disabled=day_ahead_disabled,
        fast_disabled=day_ahead_disabled,
        slow_disabled=slow_disabled,
        version=2,
    )
    coord._persist_drift_state()


def restore_layer_snapshot(coord, layer: str, first_loss: date) -> str | None:
    """Roll the auto-disabled layer back to its pre-streak state (SPEC §9.8).

    A tagged pre-training snapshot proves which targets were absent even if
    written after the first loss closed. An untagged snapshot is safe only
    if taken before that first target could be trained. Keep the layer
    disabled when no snapshot establishes a pre-streak state.
    """
    try:
        snaps = coord._store.get_snapshots()
    except Exception:  # pragma: no cover - defensive
        snaps = []
    cutoff = dt_util.as_utc(_local_day_bounds(first_loss)[1])
    candidates = []
    for snap in snaps:
        taken_at = dt_util.parse_datetime(snap.taken_at)
        if taken_at is None or taken_at.tzinfo is None:
            continue
        try:
            training_before = date.fromisoformat(snap.training_before_day or "")
        except ValueError:
            training_before = None
        if (training_before is not None and training_before <= first_loss) or taken_at < cutoff:
            candidates.append((taken_at, snap))
    if not candidates:
        _LOGGER.warning(
            "No pre-streak rollback snapshot for %s (losses started %s)",
            layer, first_loss,
        )
        return None
    _, snap = max(candidates, key=lambda candidate: candidate[0])
    if layer in (LEARNER_LAYER_FAST, LEARNER_LAYER_DAY_AHEAD):
        coord._bias_state = snap.bias
        coord._persist_bias_state()
        coord._store.restore_bootstrap_provenance(snap, "bias")
    else:
        coord._shademap_state = snap.shademap
        coord._persist_shademap_state()
        coord._store.restore_bootstrap_provenance(snap, "shademap")
    _LOGGER.warning(
        "Rolled %s learner state back to pre-streak snapshot %s",
        layer, snap.taken_at,
    )
    return snap.taken_at


def maybe_push_rollback_snapshot(coord, iso: str) -> None:
    """Push a pre-training rollback snapshot into the ring (idempotent/day).

    Keeps the last LEARNER_SNAPSHOT_RING snapshots (which exceeds
    DRIFT_LOSS_STREAK_DAYS, so a pre-streak good state survives an
    auto-disable, SPEC §9.8) via the store's ``push_snapshot`` /
    ``get_snapshots`` (the real ForecastStore API). One snapshot per nightly
    run: the snapshot's ``taken_at`` UTC date is the idempotence key, so a
    second run the same night is a no-op. ``iso`` (the training day) is
    accepted for symmetry; the guard keys on the run's own date.
    """
    try:
        existing = coord._store.get_snapshots()
    except Exception:  # pragma: no cover - defensive
        existing = []
    now = dt_util.utcnow()
    run_date = now.date().isoformat()
    # Idempotence: at most one snapshot per calendar run-day.
    for snap in existing:
        if str(snap.taken_at).startswith(run_date):
            return
    latest = coord._store.latest_trained_day()
    try:
        training_before = (
            (date.fromisoformat(latest) + timedelta(days=1)).isoformat()
            if latest is not None else date.min.isoformat()
        )
    except (ValueError, OverflowError):
        training_before = None
    snapshot = LearnerSnapshot(
        taken_at=now.isoformat(),
        bias=coord._bias_state,
        shademap=coord._shademap_state,
        quantile=coord._quantile_state,
        training_before_day=training_before,
    )
    try:
        coord._store.push_snapshot(snapshot)
    except Exception:  # pragma: no cover - defensive
        _LOGGER.debug("Could not push rollback snapshot", exc_info=True)
