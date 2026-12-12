"""One passive DC experiment per published local day. No control or training writes."""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date, datetime
from math import fsum

from homeassistant.util import dt as dt_util

from . import _nightly
from .core import IssuedSnapshot, shadow_trial
from .core.measurement_quality import dc_power
from .core.provenance import dc_bindings_digest, digest

_LOGGER = logging.getLogger(__name__)
_MODEL = "m48-beam5-v1"
_MODULES = ("M4", "M8")
_GROUPS = (*_MODULES, "pair_hourly_10_14", "pair_production_day")
_ERROR_FIELDS = ("production_abs_error_wh", "candidate_abs_error_wh")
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
    return {
        **{m: _error_sums(list(pairs[m].values())) for m in _MODULES},
        "pair_hourly_10_14": _error_sums(window),
        "pair_production_day": _error_sums(daily),
    }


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
            updated = {**trial, "late": True, "evidence": None}
        elif before_refresh or not coord._scoreboard_enabled:
            return
        else:
            evidence = _evidence(coord, day, raw, trial)
            if trial.get("evidence") == evidence:
                return
            updated = {**trial, "evidence": evidence}
        coord._store.record_issued(iso, {**raw, "shadow_trial": updated})
    except Exception:
        _LOGGER.warning("Shadow comparison skipped for %s", iso, exc_info=True)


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
        if not isinstance(stats, dict) or stats.keys() != {"n", *_ERROR_FIELDS}:
            return False
        n = stats["n"]
        max_count, max_error = hour_count, _MAX_HOURLY_WH
        if group == "pair_hourly_10_14":
            max_error *= 2
        elif group == "pair_production_day":
            max_count, max_error = 1, 2 * hour_count * _MAX_HOURLY_WH
        if type(n) is not int or not 0 <= n <= max_count or any(
            type(stats[field]) not in (int, float) or not 0 <= stats[field] <= n * max_error
            for field in _ERROR_FIELDS
        ):
            return False
    return evidence["M4"]["n"] == evidence["M8"]["n"] > 0 and (
        evidence["pair_hourly_10_14"]["n"] <= evidence["M4"]["n"]
    )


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
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    if not dates:
        return None
    return {"model": _MODEL, "basis": "DC", "archived_days": len(dates),
            "latest_archive": max(dates), "paired_days": len(paired),
            "latest_paired_date": max(paired, default=None), "hourly": {m: _errors(scores, m) for m in _MODULES},
            "pair_hourly_10_14": _errors(scores, "pair_hourly_10_14"),
            "pair_production_day": _errors(scores, "pair_production_day")}
