"""One passive DC experiment per published local day. No control or training writes."""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date, datetime, timedelta
from math import fsum

from homeassistant.util import dt as dt_util

from . import _dc_counters, _nightly
from .const import (
    CLOUD_CLASSES,
    NIGHTLY_CATCHUP_MAX_DAYS,
)
from .core import IssuedSnapshot, shadow_trial
from .core.measurement_quality import dc_power
from .core.provenance import dc_bindings_digest, digest

_LOGGER = logging.getLogger(__name__)
_MODEL = "m48-beam5-v1"
_MODULES = ("M4", "M8")
_GROUPS = (*_MODULES, "pair_hourly_10_14", "pair_production_day")
_ERROR_FIELDS = ("production_abs_error_wh", "candidate_abs_error_wh")
_BIAS_FIELDS = ("production_error_wh", "candidate_error_wh")
_MAX_HOURLY_WH = 1000


def _identity(coord):
    return digest((
        _MODEL, coord.hass.config.time_zone, coord._config_fingerprint(),
        dc_bindings_digest(coord.entry.entry_id, coord._site),
    ))


def _curve(values, hours):
    return (isinstance(values, dict) and values.keys() == hours
            and all(type(v) in (float, int) and dc_power(v) is not None and v <= _MAX_HOURLY_WH
                    for v in values.values()))


async def capture(coord, day, raw, generation, data):
    """The normal issue has already been saved. Never rebind to later weather."""
    context = getattr(coord, "_result_trial_context", None)
    if (not context or context[0] is not generation or not coord._scoreboard_enabled
            or raw.get("weather_day_complete") is not True):
        return
    _, site, weather, now, tz, hooks = context
    if (site is not coord._site or not shadow_trial.matches_site(site)
            or data.get("forecast_dc_bindings_sha256") != dc_bindings_digest(coord.entry.entry_id, site)
            or not _nightly._issued_matches_learning_basis(coord, raw)
            or not set(_MODULES).issubset(_nightly.actual_meter_bindings(coord))):
        return
    snap = IssuedSnapshot.from_dict(raw)
    if coord._issued_after_cutoff(snap, day):
        return
    identity = _identity(coord)
    candidate = await coord.hass.async_add_executor_job(
        shadow_trial.calculate, site, weather, now, tz, hooks, day,
    )
    iso = day.isoformat()
    if (not candidate or coord._store.get_issued(iso) is not raw
            or identity != _identity(coord) or not coord._scoreboard_enabled):
        return
    # The challenger cannot inherit an earlier publication timestamp.
    finished = dt_util.utcnow().isoformat()
    if coord._issued_after_cutoff(replace(snap, issued_at=finished), day):
        return
    hours = _nightly._local_day_hour_keys(day)
    if not all(_curve(candidate.get(m), hours) for m in _MODULES):
        return
    trial = {
        "model": _MODEL, "identity": identity, "computed_at": finished,
        "forecast": {m: {k: round(v, 2) for k, v in candidate[m].items()} for m in _MODULES},
    }
    bindings = _counter_bindings(coord)
    if sources := {m: bindings[m].source for m in _MODULES if m in bindings}:
        trial["counter_sources"] = sources
    coord._store.record_issued(iso, {**raw, "shadow_trial": trial})


def _evidence(coord, day, raw, trial):
    iso = day.isoformat()
    snap = IssuedSnapshot.from_dict(raw)
    if (not coord._store.has_verified_actuals(iso)
            or coord._store.actuals_bindings(iso) != _nightly.actual_meter_bindings(coord)
            or not _nightly.actuals_match_metering(coord, iso)
            or not _nightly._issued_matches_learning_basis(coord, raw)
            or snap.weather_day_complete is not True
            or coord._issued_after_cutoff(snap, day)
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


def assess(coord, day, *, before_refresh=False):
    """Refresh only measurement evidence, never the two archived forecasts."""
    iso = day.isoformat()
    from ._scoreboard_glue import _confirmed_late_issue, _effective_issue_time

    try:
        raw = coord._store.get_issued(iso)
        trial = (raw or {}).get("shadow_trial")
        if not trial or trial.get("model") != _MODEL or trial.get("late"):
            return
        if trial.get("identity") != _identity(coord):
            return
        # A later candidate can be disqualified independently of the original
        # publication. Preserve this proof before Recorder replaces old values.
        snap = IssuedSnapshot.from_dict(raw)
        later = replace(snap, issued_at=trial["computed_at"])
        stamp = _effective_issue_time(later)
        if stamp is None:
            return
        if _confirmed_late_issue(coord, later, day, stamp) or any(
            v > 0 and datetime.fromisoformat(k) < stamp
            for m in _MODULES for k, v in trial["forecast"][m].items()
        ):
            updated = {**trial, "late": True, "evidence": None, "counter_evidence": None,
                       "weather_evidence": None}
        elif before_refresh or not coord._scoreboard_enabled:
            return
        else:
            evidence, weather = _evidence(coord, day, raw, trial) or (None, None)
            if trial.get("evidence") == evidence and (trial.get("weather_evidence") or None) == (weather or None):
                return
            updated = {**trial, "evidence": evidence, "weather_evidence": weather}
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


def _counter_trial(coord, raw, snap, day, identity):
    from ._scoreboard_glue import _effective_issue_time

    trial = raw.get("shadow_trial")
    if (not isinstance(trial, dict) or trial.get("identity") != identity
            or not public_day(raw, day)):
        return None, None
    later = replace(snap, issued_at=trial["computed_at"])
    issued = _effective_issue_time(snap)
    ready = _effective_issue_time(later)
    if (trial.get("late") or issued is None or ready is None
            or coord._issued_after_cutoff(snap, day) or coord._issued_after_cutoff(later, day)
            or coord._is_collapse_day(day.isoformat(), raw, coord._store.get_actuals(day.isoformat()))):
        return trial, None
    return trial, max(issued, ready)


async def check_counters(coord, day, *, backfill=False):
    """Keep failures local to one day and expose only a bounded status code."""
    try:
        status = await assess_daily(coord, day, backfill=backfill)
    except Exception:
        _LOGGER.warning("Inverter counter comparison skipped for %s", day, exc_info=True)
        status = "comparison_error"
    if status or not backfill:
        coord._counter_checks[day.isoformat()] = status or "not_assessed"


async def assess_daily(coord, day, *, backfill=False):
    """Assess the independent port-counter day, even without verified DC hours."""
    if not getattr(coord, "_scoreboard_enabled", False):
        return
    iso = day.isoformat()
    raw = coord._store.get_issued(iso)
    if not raw or not _nightly._issued_matches_learning_basis(coord, raw):
        return
    snap = IssuedSnapshot.from_dict(raw)
    if not _weather_day_usable(day, snap):
        return
    bindings = _counter_bindings(coord)
    if not bindings:
        return
    identity = _identity(coord)
    selected = bindings
    if backfill:
        # Only the trial has durable proof of the port identity at issue.
        trial, issued = _counter_trial(coord, raw, snap, day, identity)
        if issued is None:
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
    result = await _dc_counters.read(coord.hass, selected, powers, wp, bounds)
    measured, power = result.observations, result.integrated
    if (not coord._scoreboard_enabled or coord._store.get_issued(iso) is not raw
            or identity != _identity(coord) or bindings != _counter_bindings(coord)):
        return

    hours = _nightly._local_day_hour_keys(day)
    trial, effective_issue = _counter_trial(coord, raw, snap, day, identity)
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
        integrated, samples = power.get(module, (None, 0))
        modules[f"module_{index}"] = {
            "shadow_module": module if module in _MODULES else None,
            "production_dc_wh": production, "candidate_dc_wh": candidate,
            "counter_daily_wh": observation.wh if observation else None,
            "counter_total_delta_wh": observation.wh if observation else None,
            "counter_status": ("verified" if observation else "unproven_day" if binding else "unverified_source"),
            "integrated_dc_wh": round(integrated, 3) if integrated is not None else None,
            "integrated_samples": samples, "expected_5min_samples": 12 * len(hours),
        }
        if (observation is None or effective_issue is None or production is None or candidate is None
                or not isinstance(sources, dict) or sources.get(module) != binding.source):
            continue
        # Only a meter identified at issue can invalidate that issue permanently.
        if observation.first_increment_by is not None and observation.first_increment_by < effective_issue:
            late = True
        if observation.first_increment_after is not None and observation.first_increment_after < effective_issue:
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
        updated = {**trial, "late": True, "evidence": None, "counter_evidence": None,
                   "weather_evidence": None}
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
        trial = raw.get("shadow_trial")
        if (not isinstance(trial, dict) or trial.get("identity") != identity
                or trial.get("late") or not public_day(raw, day)):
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
        return {"model": _MODEL, "basis": "DC", "computed_at": stamp.isoformat(),
                "hourly_wh": {m: dict(curves[m]) for m in _MODULES}}
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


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
            if trial.get("late") or not _valid_evidence(evidence, len(trial["forecast"]["M4"])):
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
            "pair_production_day": _errors(scores, "pair_production_day")}
