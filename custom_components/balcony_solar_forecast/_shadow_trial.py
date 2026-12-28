"""One passive DC experiment per published local day. No control or training writes."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from math import fsum

from homeassistant.util import dt as dt_util

from . import _dc_counters, _nightly
from ._generation import generation_for, has_current_time_zone, time_zone_state
from ._meter_bindings import conflicting_meters
from ._scoreboard_glue import IssueTiming, issue_timing, publication_timing
from .const import (
    CLOUD_CLASSES,
    NIGHTLY_CATCHUP_MAX_DAYS,
)
from .core import IssuedSnapshot, shadow_trial, shadow_trial_phases
from .core.config_fingerprint import site_fingerprint
from .core.measurement_quality import dc_power
from .core.provenance import dc_bindings_digest, digest

_LOGGER = logging.getLogger(__name__)
_MODEL = "m48-beam5-v1"
# The original trial identity included this salt. The trial measures both
# forecasts as archived, independently of the learner's current class schema.
_IDENTITY_CLASSIFIER_VERSION = 2
_MODULES = ("M4", "M8")
_GROUPS = (*_MODULES, "pair_hourly_10_14", "pair_production_day")
_ERROR_FIELDS = ("production_abs_error_wh", "candidate_abs_error_wh")
_BIAS_FIELDS = ("production_error_wh", "candidate_error_wh")
_MAX_HOURLY_WH = 1000


def _identity(coord):
    return digest((
        _MODEL, coord.hass.config.time_zone,
        site_fingerprint(coord._site, classifier_version=_IDENTITY_CLASSIFIER_VERSION),
        dc_bindings_digest(coord.entry.entry_id, coord._site),
    ))


def _curve(values, hours):
    return (isinstance(values, dict) and values.keys() == hours
            and all(type(v) in (float, int) and dc_power(v) is not None and v <= _MAX_HOURLY_WH
                    for v in values.values()))


async def capture(coord, day, raw, generation, data):
    """The normal issue has already been saved. Never rebind to later weather."""
    context = generation_for(coord, generation)
    if (context is None or not has_current_time_zone(coord, context) or not coord._scoreboard_enabled
            or raw.get("weather_day_complete") is not True):
        return
    site = context.site
    if (site is not coord._site or not shadow_trial.matches_site(site)
            or data.get("forecast_dc_bindings_sha256") != dc_bindings_digest(coord.entry.entry_id, site)
            or not set(_MODULES).issubset(_nightly.actual_meter_bindings(coord))):
        return
    snap = IssuedSnapshot.from_dict(raw)
    if coord._issued_after_cutoff(snap, day):
        return
    identity = _identity(coord)
    curves = await coord.hass.async_add_executor_job(
        shadow_trial.calculate_curves, site, context.weather, context.now, context.tz, context.hooks, day,
    )
    iso = day.isoformat()
    if (curves is None or not has_current_time_zone(coord, context) or coord._store.get_issued(iso) is not raw
            or identity != _identity(coord) or not coord._scoreboard_enabled):
        return
    # The challenger cannot inherit an earlier publication timestamp.
    finished = dt_util.utcnow().isoformat()
    hours = _nightly._local_day_hour_keys(day)
    candidate = curves.hourly_wh
    if not all(_curve(candidate.get(m), hours) for m in _MODULES):
        return
    trial = {
        "model": _MODEL, "identity": identity, "computed_at": finished,
        "forecast": {m: {k: round(v, 2) for k, v in candidate[m].items()} for m in _MODULES},
    }
    timing, _ = _trial_timing(coord, snap, day, {**trial, "forecast": candidate})
    if timing is not IssueTiming.ELIGIBLE:
        return
    if phase_forecast := shadow_trial_phases.capture(
        raw, generation, day, context.tz, curves, hours, context.dc_bindings,
    ):
        trial["phase_forecast"] = phase_forecast
    bindings = _counter_bindings(coord)
    if sources := {m: bindings[m].source for m in _MODULES if m in bindings}:
        trial["counter_sources"] = sources
    coord._store.record_issued(iso, {**raw, "shadow_trial": trial})


def _evidence(coord, day, raw, trial):
    iso = day.isoformat()
    snap = IssuedSnapshot.from_dict(raw)
    if (not coord._store.has_verified_actuals(iso)
            or coord._store.actuals_bindings(iso) is None
            or not _nightly.actuals_match_metering(coord, iso)
            or snap.weather_day_complete is not True
            or coord._is_collapse_day(iso, raw, coord._store.get_actuals(iso))):
        return None
    hours = _nightly._local_day_hour_keys(day)
    if set(snap.complete_weather_hours or ()) != hours:
        return None
    observed = coord._store.get_hourly_actuals(iso) or {}
    candidate = trial["forecast"]
    if not all(_curve(candidate.get(m), hours) for m in _MODULES):
        return None
    # The production archive intentionally drops dark hours. A missing
    # prediction or Recorder hour is never manufactured as a paired zero.
    common = set(hours)
    for m in _MODULES:
        common &= observed.get(m, {}).keys() & snap.per_plane[m].corrected_wh.keys()
    required = _nightly.expected_production_hours(
        coord, day, {k: sum(candidate[m][k] + snap.per_plane[m].corrected_wh.get(k, 0)
                            for m in _MODULES) for k in hours},
        {m: observed.get(m, {}) for m in _MODULES},
    )
    if not common:
        return None
    actual = {m: {k: observed[m][k] for k in sorted(common)} for m in _MODULES}
    baseline = {m: {k: snap.per_plane[m].corrected_wh[k] for k in common} for m in _MODULES}
    if not all(_curve(curves[m], common) for curves in (actual, baseline) for m in _MODULES):
        return None
    pairs = {m: {k: (baseline[m][k], candidate[m][k], actual[m][k]) for k in actual[m]}
             for m in _MODULES}
    combined = {k: tuple(map(sum, zip(pairs["M4"][k], pairs["M8"][k], strict=True)))
                for k in actual["M4"]}
    window = [v for k, v in combined.items()
              if 10 <= dt_util.as_local(datetime.fromisoformat(k)).hour < 14]
    daily = [tuple(map(sum, zip(*combined.values(), strict=True)))] if required and required <= common else []
    # Keep only sufficient statistics in the issued ring. Recorder corrections
    # replace the daily sums, and the original measurements expire as before.
    overall = {
        **{m: _error_sums(list(pairs[m].values())) for m in _MODULES},
        "pair_hourly_10_14": _error_sums(window),
        "pair_production_day": _error_sums(daily),
    }
    by_weather = {}
    for label in CLOUD_CLASSES:
        keys = [k for k, row in combined.items()
                if any(row) and snap.cloud_class_by_hour.get(k) == label
                and k not in snap.cell_transition_hours]
        if keys:
            by_weather[label] = {m: _error_sums([pairs[m][k] for k in keys]) for m in _MODULES}
    return overall, by_weather


def _error_sums(pairs):
    return {"n": len(pairs),
            **{name: fsum(abs(row[i] - row[2]) for row in pairs)
               for i, name in enumerate(_ERROR_FIELDS)}}


def _phase_evidence(coord, day, raw, trial, five_minute, ready, *, collapse=None):
    saved = shadow_trial_phases.archive(raw, trial, trial["forecast"]["M4"])
    if (saved is None or not _matches_phase_binding(coord, saved)
            or ready is None or dt_util.utcnow() < dt_util.as_utc(_nightly._local_day_bounds(day)[1])):
        return None
    iso = day.isoformat()
    previous = trial.get("phase_evidence")
    if isinstance(previous, dict) and previous.get("status") == "late":
        status = "late"
    else:
        status = shadow_trial_phases.timing(saved, five_minute or {}, ready)
        # A partial reread cannot overturn a previously proven collapse.
        unresolved = collapse is None and isinstance(previous, dict) and previous.get("status") == "collapse_day"
        if status != "late" and (collapse or unresolved or coord._is_collapse_day(iso, raw, coord._store.get_actuals(iso))):
            status = "collapse_day"
    if five_minute is None and status == "assessed":
        return None
    return saved, shadow_trial_phases.evidence(saved, five_minute or {}, status=status, ready=ready)


def _matches_phase_binding(coord, saved):
    return saved.get("dc_bindings_sha256") == dc_bindings_digest(coord.entry.entry_id, coord._site)


def _phase_report(raw, saved, evidence, ready, *, issue_status=None):
    return {
        **shadow_trial_phases.for_diagnostics(saved, evidence, ready, issue_status=issue_status),
        "issue_time_zone": raw.get("issue_time_zone"),
        "effective_issue_at_utc": dt_util.as_utc(ready).isoformat() if ready is not None else None,
    }


def phase_review(coord, day, five_minute, *, collapse=None):
    """Reassess the recorded quarter-hour issue without writing a diagnostic or score."""
    if not getattr(coord, "_scoreboard_enabled", False) or conflicting_meters(coord._site):
        return None
    raw = coord._store.get_issued(day.isoformat())
    trial = _archived_trial(raw, day, _identity(coord))
    if trial is None:
        return None
    timing, ready = _trial_timing(coord, IssuedSnapshot.from_dict(raw), day, trial)
    if timing is not IssueTiming.ELIGIBLE:
        return None
    review = _phase_evidence(coord, day, raw, trial, five_minute, ready, collapse=collapse)
    if review is None:
        return None
    saved, evidence = review
    return _phase_report(raw, saved, evidence, ready)


def assess(coord, day, *, before_refresh=False, five_minute=None, collapse=None):
    """Refresh only measurement evidence, never the two archived forecasts."""
    if conflicting_meters(coord._site):
        return
    iso = day.isoformat()

    try:
        raw = coord._store.get_issued(iso)
        if (not raw or not raw.get("shadow_trial")
                or not _nightly.issue_time_zone_matches(coord, raw.get("issue_time_zone"))):
            return
        trial = _archived_trial(raw, day, _identity(coord))
        if trial is None or trial.get("late"):
            return
        snap = IssuedSnapshot.from_dict(raw)
        timing, ready = _trial_timing(coord, snap, day, trial)
        if timing is IssueTiming.LATE:
            updated = _late_trial(trial)
        elif (timing is IssueTiming.UNVERIFIED or before_refresh
                or not coord._scoreboard_enabled):
            return
        else:
            updated = trial
            if not _nightly.needs_power_verification(coord, iso):
                evidence, weather = _evidence(coord, day, raw, trial) or (None, None)
                if trial.get("evidence") != evidence or (trial.get("weather_evidence") or None) != (weather or None):
                    updated = {**trial, "evidence": evidence, "weather_evidence": weather}
            if trial.get("phase_forecast"):
                # The trial's old sums remain usable when the optional new evidence fails.
                try:
                    reviewed = _phase_evidence(coord, day, raw, trial, five_minute, ready, collapse=collapse)
                    if reviewed is not None:
                        saved, current = reviewed
                        previous = trial.get("phase_evidence")
                        evidence = shadow_trial_phases.retain_after_gap(
                            saved, previous, current, ready, five_minute or {},
                        )
                        if evidence != previous:
                            updated = {**updated, "phase_evidence": evidence}
                except Exception:
                    _LOGGER.warning("Shadow phase comparison skipped for %s", iso, exc_info=True)
        if updated != trial:
            coord._store.record_issued(iso, {**raw, "shadow_trial": updated})
    except Exception:
        _LOGGER.warning("Shadow comparison skipped for %s", iso, exc_info=True)


def _counter_bindings(coord):
    return _dc_counters.resolve_bindings(coord.hass, _nightly.actual_meter_bindings(coord))


def _daily_model(raw, name, hours):
    values = (raw.get("per_plane_daily_wh") or {}).get(name)
    value = values.get("corrected") if isinstance(values, dict) else None
    return value if type(value) in (int, float) and 0 <= value <= len(hours) * _MAX_HOURLY_WH else None


def _weather_day_usable(day, snap):
    hours = _nightly._local_day_hour_keys(day)
    return (snap.weather_day_complete is True and not _nightly.has_fractional_utc_day_boundary(day)
            and set(snap.complete_weather_hours or ()) == hours
            and all(snap.weather_hour_usable(h) for h in hours))


def _archived_trial(raw, day, identity):
    trial = (raw or {}).get("shadow_trial")
    if not isinstance(trial, dict) or trial.get("identity") != identity or not public_day(raw, day):
        return None
    return trial


def _trial_timing(coord, snap, day, trial):
    if trial.get("late"):
        return IssueTiming.LATE, None
    paired_curves = [trial["forecast"][m] for m in _MODULES]
    paired_curves.extend(snap.per_plane[m].corrected_wh for m in _MODULES if m in snap.per_plane)
    return issue_timing(
        coord, snap, day, candidate_at=trial["computed_at"], additional_curves=paired_curves,
    )


def _late_trial(trial):
    updated = {**trial, "late": True, "evidence": None, "counter_evidence": None, "weather_evidence": None}
    updated.pop("phase_evidence", None)
    return updated


def _counter_issue(coord, day, raw, snap, trial):
    if trial is None or trial.get("late"):
        return raw, trial, None
    timing, ready = _trial_timing(coord, snap, day, trial)
    if timing is IssueTiming.LATE:
        trial = _late_trial(trial)
        raw = {**raw, "shadow_trial": trial}
        coord._store.record_issued(day.isoformat(), raw)
    if (timing is not IssueTiming.ELIGIBLE
            or coord._is_collapse_day(day.isoformat(), raw, coord._store.get_actuals(day.isoformat()))):
        ready = None
    return raw, trial, ready


async def check_counters(coord, day, *, backfill=False):
    """Keep failures local to one day and expose only a bounded status code."""
    iso = day.isoformat()
    if not _nightly.archived_day_matches_time_zone(coord, iso):
        return
    try:
        status = await assess_daily(coord, day, backfill=backfill)
    except Exception:
        _LOGGER.warning("Inverter counter comparison skipped for %s", day, exc_info=True)
        status = "comparison_error"
    if status or not backfill:
        coord._counter_checks[iso] = status or "not_assessed"


async def assess_daily(coord, day, *, backfill=False):
    """Assess the independent port-counter day, even without verified DC hours."""
    if not getattr(coord, "_scoreboard_enabled", False):
        return
    if conflicting_meters(coord._site):
        return "measurement_bindings"
    iso = day.isoformat()
    raw = coord._store.get_issued(iso)
    if not raw:
        return
    snap = IssuedSnapshot.from_dict(raw)
    if not _nightly.issue_time_zone_matches(coord, snap.issue_time_zone) or not _weather_day_usable(day, snap):
        return
    bindings = _counter_bindings(coord)
    if not bindings:
        return
    identity = _identity(coord)
    trial = _archived_trial(raw, day, identity)
    selected = bindings
    if backfill:
        # Only the trial has durable proof of the port identity at issue.
        raw, trial, effective_issue = _counter_issue(coord, day, raw, snap, trial)
        if effective_issue is None:
            return
        sources = trial.get("counter_sources")
        saved = trial.get("counter_evidence") or {}
        if not isinstance(sources, dict) or not isinstance(saved, dict):
            return
        selected = {m: bindings[m] for m in _MODULES if m in bindings
                   and sources.get(m) == bindings[m].source and m not in saved}
        if not selected:
            return
    powers = {} if backfill else _nightly.actual_meter_bindings(coord)
    wp = {plane.name: plane.wp for plane in coord._site.planes}
    start, end = map(dt_util.as_utc, _nightly._local_day_bounds(day))
    before = dt_util.as_utc(_nightly._local_day_bounds(day - timedelta(days=1))[0])
    after = min(dt_util.utcnow(), dt_util.as_utc(_nightly._local_day_bounds(day + timedelta(days=1))[1]))
    if after <= end:
        return
    bounds = before, start, end, after
    now = dt_util.utcnow()
    zone = time_zone_state(coord, now)
    result = await _dc_counters.read(coord.hass, selected, powers, wp, bounds)
    measured, power = result.observations, result.integrated
    if (time_zone_state(coord, now) != zone or not coord._scoreboard_enabled
            or coord._store.get_issued(iso) is not raw or identity != _identity(coord) or bindings != _counter_bindings(coord)):
        return

    hours = _nightly._local_day_hour_keys(day)
    # Meter labels may have arrived while Recorder was reading the counters.
    raw, trial, effective_issue = _counter_issue(coord, day, raw, snap, trial)
    sources = (trial or {}).get("counter_sources", {})
    previous_scores = (trial or {}).get("counter_evidence")
    # Recorder retention or a temporarily missing entity cannot contradict
    # a previously proven day. Only replace evidence with a verified revision.
    scores = dict(previous_scores) if effective_issue is not None and isinstance(previous_scores, dict) else {}
    modules = {}
    late = False
    for index, plane in enumerate(coord._site.planes, start=1):
        module = plane.name
        binding = bindings.get(module)
        observation = measured.get(module)
        production = _daily_model(raw, module, hours)
        candidate = fsum(trial["forecast"][module].values()) if trial and module in _MODULES else None
        span = power.get(module, _dc_counters.PowerSpan())
        modules[f"module_{index}"] = {
            "shadow_module": module if module in _MODULES else None,
            "production_dc_wh": production, "candidate_dc_wh": candidate,
            "counter_daily_wh": observation.wh if observation else None,
            "counter_total_delta_wh": observation.wh if observation else None,
            "counter_status": ("verified" if observation else "unproven_day" if binding else "unverified_source"),
            "integrated_dc_wh": round(span.wh, 3) if span.wh is not None else None,
            **span.comparison(observation),
            "integrated_samples": span.samples, "expected_5min_samples": 12 * len(hours),
        }
        if (observation is None or effective_issue is None or production is None or candidate is None
                or not isinstance(sources, dict) or sources.get(module) != binding.source):
            continue
        # Only a meter identified at issue can invalidate that issue permanently.
        timing = publication_timing(
            effective_issue, first_production=observation.first_increment_by,
            possible_production=observation.first_increment_after,
        )
        if timing is IssueTiming.LATE:
            late = True
        if timing is not IssueTiming.ELIGIBLE:
            scores.pop(module, None)
            continue
        errors = [value * _dc_counters.FIRMWARE_FACTOR - observation.wh for value in (production, candidate)]
        scores[module] = {"source": binding.source, **dict(zip(_BIAS_FIELDS, errors, strict=True))}

    if not backfill:
        _remember_counter_report(coord, identity, bindings, iso, modules)
    status = "power_error" if result.power_error else "checked" if measured else "unproven_day"
    if trial is None:
        return status
    if late:
        updated = _late_trial(trial)
    elif scores != (trial.get("counter_evidence") or {}):
        updated = {**trial, "counter_evidence": scores}
    else:
        return status
    coord._store.record_issued(iso, {**raw, "shadow_trial": updated})
    return status


def _counter_report_identity(identity, bindings):
    return digest((identity, {m: binding.source for m, binding in bindings.items()}))


def _remember_counter_report(coord, identity, bindings, iso, modules):
    current = _counter_report_identity(identity, bindings)
    previous, days = getattr(coord, "_counter_daily_report", (None, {}))
    if current != previous:
        days = {}
    days = {**days, iso: modules}
    coord._counter_daily_report = current, {k: days[k] for k in sorted(days)[-NIGHTLY_CATCHUP_MAX_DAYS:]}


def daily_summary(coord):
    """Per-module counter score plus recent absolute readings held only in RAM."""
    store = getattr(coord, "_store", None)
    if not getattr(coord, "_scoreboard_enabled", False) or not hasattr(store, "issued_dates"):
        return None
    bindings = _counter_bindings(coord)
    if not bindings:
        return None
    identity = _identity(coord)
    errors = {m: [] for m in _MODULES}
    for iso in store.issued_dates():
        try:
            day = date.fromisoformat(iso)
        except (TypeError, ValueError):
            continue
        raw = store.get_issued(iso)
        if day.isoformat() != iso or not isinstance(raw, dict):
            continue
        trial = _archived_trial(raw, day, identity)
        if trial is None:
            continue
        timing, _ = _trial_timing(coord, IssuedSnapshot.from_dict(raw), day, trial)
        if timing is not IssueTiming.ELIGIBLE:
            continue
        saved = trial.get("counter_evidence")
        sources = trial.get("counter_sources")
        if not isinstance(saved, dict) or not isinstance(sources, dict):
            continue
        for module in errors.keys() & bindings.keys():
            stats = saved.get(module)
            if (isinstance(stats, dict) and stats.get("source") == sources.get(module) == bindings[module].source
                    and all(type(stats.get(key)) in (int, float)
                            and abs(stats[key]) <= 25 * _MAX_HOURLY_WH for key in _BIAS_FIELDS)):
                errors[module].append(stats)
    previous, days = getattr(coord, "_counter_daily_report", (None, {}))
    return {
        "basis": _dc_counters.BASIS,
        "forecast_dc_factor": _dc_counters.FIRMWARE_FACTOR,
        "daily": {m: {
            "n": len(values),
            **{name: round(fsum(abs(v[field]) for v in values) / len(values), 3) if values else None
               for name, field in zip(("production_mae_wh", "candidate_mae_wh"), _BIAS_FIELDS, strict=True)},
            **{name: round(fsum(v[field] for v in values) / len(values), 3) if values else None
               for name, field in zip(("production_bias_wh", "candidate_bias_wh"), _BIAS_FIELDS, strict=True)},
        } for m, values in errors.items()},
        "recent_days": days if previous == _counter_report_identity(identity, bindings) else {},
    }


def public_day(raw, day):
    """Whitelist the optional service response. Internal fingerprints stay local."""
    trial = raw.get("shadow_trial")
    if not isinstance(trial, dict) or trial.get("model") != _MODEL:
        return None
    try:
        hours = _nightly._local_day_hour_keys(day)
        curves = trial["forecast"]
        stamp = datetime.fromisoformat(trial["computed_at"])
        if stamp.tzinfo is None or not all(_curve(curves[m], hours) for m in _MODULES):
            return None
        result = {"model": _MODEL, "basis": "DC", "computed_at": stamp.isoformat(),
                  "hourly_wh": {m: dict(curves[m]) for m in _MODULES}}
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if saved := shadow_trial_phases.archive(raw, trial, hours):
        result["quarter_hourly_wh"] = shadow_trial_phases.public(saved)
    return result


def _valid_evidence(evidence, hour_count):
    if not isinstance(evidence, dict) or evidence.keys() != set(_GROUPS):
        return False
    for group in _GROUPS:
        stats = evidence[group]
        max_count, max_error = hour_count, _MAX_HOURLY_WH
        if group == "pair_hourly_10_14":
            max_error *= 2
        elif group == "pair_production_day":
            max_count, max_error = 1, 2 * hour_count * _MAX_HOURLY_WH
        if not _valid_error_sums(stats, max_count, max_error):
            return False
    return evidence["M4"]["n"] == evidence["M8"]["n"] > 0 and (
        evidence["pair_hourly_10_14"]["n"] <= evidence["M4"]["n"]
    )


def _valid_error_sums(stats, max_count, max_error):
    if not isinstance(stats, dict) or stats.keys() != {"n", *_ERROR_FIELDS}:
        return False
    n = stats["n"]
    return type(n) is int and 0 <= n <= max_count and all(
        type(stats[field]) in (int, float) and 0 <= stats[field] <= n * max_error
        for field in _ERROR_FIELDS
    )


def _valid_weather_evidence(weather, hour_count):
    if not isinstance(weather, dict) or not weather.keys() <= set(CLOUD_CLASSES):
        return False
    return all(
        isinstance(group, dict) and group.keys() == set(_MODULES)
        and all(_valid_error_sums(group[m], hour_count, _MAX_HOURLY_WH) for m in _MODULES)
        and group["M4"]["n"] == group["M8"]["n"] > 0
        for group in weather.values()
    ) and sum(group["M4"]["n"] for group in weather.values()) <= hour_count


def _errors(evidence, group):
    n = sum(day[group]["n"] for day in evidence)
    return {"n": n,
            **{name: round(fsum(day[group][field] for day in evidence) / n, 3) if n else None
               for name, field in zip(("production_mae_wh", "candidate_mae_wh"),
                                      _ERROR_FIELDS, strict=True)}}


def summary(coord):
    """On-demand diagnostics over the retained issues, including expired meter days."""
    store = getattr(coord, "_store", None)
    if not getattr(coord, "_scoreboard_enabled", False) or not hasattr(store, "issued_dates"):
        return None
    dates, paired, scores = [], [], []
    phase_days = {}
    by_weather = {label: [] for label in CLOUD_CLASSES}
    identity = None
    try:
        dates_in_store = store.issued_dates()
    except Exception:
        return None
    for iso in dates_in_store:
        try:
            raw = store.get_issued(iso)
            if not isinstance(raw, dict) or not raw.get("shadow_trial"):
                continue
            day = date.fromisoformat(iso)
            trial = raw["shadow_trial"]
            identity = identity or _identity(coord)
            if trial.get("identity") != identity or not public_day(raw, day):
                continue
            dates.append(iso)
            evidence = trial.get("evidence")
            timing, ready = _trial_timing(coord, IssuedSnapshot.from_dict(raw), day, trial)
            saved = shadow_trial_phases.archive(raw, trial, trial["forecast"]["M4"])
            if saved is not None and _matches_phase_binding(coord, saved):
                phase_days[iso] = _phase_report(
                    raw, saved, trial.get("phase_evidence"), ready,
                    issue_status=timing.value if timing is not IssueTiming.ELIGIBLE else None,
                )
            if timing is not IssueTiming.ELIGIBLE or not _valid_evidence(evidence, len(trial["forecast"]["M4"])):
                continue
            paired.append(iso)
            scores.append(evidence)
            weather = trial.get("weather_evidence")
            if _valid_weather_evidence(weather, evidence["M4"]["n"]):
                for label, group in weather.items():
                    by_weather[label].append(group)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    if not dates:
        return None
    return {"model": _MODEL, "basis": "DC", "archived_days": len(dates),
            "latest_archive": max(dates), "paired_days": len(paired),
            "latest_paired_date": max(paired, default=None), "hourly": {m: _errors(scores, m) for m in _MODULES},
            "hourly_by_weather": {label: {m: _errors(groups, m) for m in _MODULES}
                                  for label, groups in by_weather.items()},
            "pair_hourly_10_14": _errors(scores, "pair_hourly_10_14"),
            "pair_production_day": _errors(scores, "pair_production_day"),
            **({"wall_phases": shadow_trial_phases.summary(phase_days)} if phase_days else {})}
