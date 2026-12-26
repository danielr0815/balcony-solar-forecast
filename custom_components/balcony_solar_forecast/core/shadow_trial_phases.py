"""Quarter-hour archives and paired DC evidence for the M4/M8 wall experiment."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from math import fsum

from ..const import SLOT_HOURS
from .measurement_quality import dc_power
from .provenance import bounded_provenance
from .shadow_trial import PHASE_WINDOW_AZ, PHASES

_SCHEMA = "m48-wall-az-v1"
_MODULES = ("M4", "M8")
_GROUPS = (*_MODULES, "pair")
_MODELS = ("production", "candidate")
_MAX_SLOT_WH = 250
_MISSING = (*_MODULES, "both")
_ERROR_FIELDS = tuple(f"{model}_{metric}_wh" for model in _MODELS for metric in ("abs_error", "error"))


def _quarter_starts(hours):
    return {datetime.fromisoformat(hour) + timedelta(minutes=minute)
            for hour in hours for minute in (0, 15, 30, 45)}


def _version(raw):
    return (bounded_provenance(raw.get("provenance")) or {}).get("integration_version")


def _quarter_curve(curves, expected):
    return (
        isinstance(curves, dict) and curves.keys() == set(_MODULES)
        and all(isinstance(curve, dict) and curve.keys() == expected
                and all(type(value) in (float, int) and 0 <= value <= _MAX_SLOT_WH for value in curve.values())
                for curve in curves.values())
    )


def capture(raw, generation, day, tz, candidate, hours, bindings):
    """Retain the production slots from the issued generation alongside the candidate."""
    if not (version := _version(raw)):
        return None
    starts = _quarter_starts(hours)
    expected = {start.isoformat() for start in starts}
    indices = [(i, start) for i, start in enumerate(generation.slot_starts)
               if start.astimezone(tz).date() == day]
    if (len(indices) != len(starts) or {start for _, start in indices} != starts
            or not starts.isdisjoint(generation.invalid_weather_slots)):
        return None
    production = {
        plane.name: {start.astimezone(UTC).isoformat(): plane.watts[i] * SLOT_HOURS for i, start in indices}
        for plane in generation.plane_results
        if plane.name in _MODULES and len(plane.watts) == len(generation.slot_starts)
    }
    if not (_quarter_curve(production, expected) and _quarter_curve(candidate.quarter_hourly_wh, expected)):
        return None
    return {
        "schema": _SCHEMA, "integration_version": version, "dc_bindings_sha256": bindings,
        "production": production, "candidate": candidate.quarter_hourly_wh,
        "phase_by_slot": candidate.phase_by_slot,
    }


def archive(raw, trial, hours):
    """Validate the optional forecast layer independently of the original trial fields."""
    saved = trial.get("phase_forecast")
    if not isinstance(saved, dict) or saved.get("schema") != _SCHEMA:
        return None
    version = _version(raw)
    expected = {start.isoformat() for start in _quarter_starts(hours)}
    phases = saved.get("phase_by_slot")
    if (version is None or saved.get("integration_version") != version
            or not all(_quarter_curve(saved.get(model), expected) for model in _MODELS)
            or not isinstance(phases, dict) or not phases.keys() <= expected
            or not all(phase in PHASES for phase in phases.values())):
        return None
    return saved


def public(saved):
    return {
        "schema": _SCHEMA,
        "integration_version": saved["integration_version"],
        "azimuth_window_deg": list(PHASE_WINDOW_AZ),
        **{model: {m: dict(curve) for m, curve in saved[model].items()} for model in _MODELS},
        "phase_by_slot": dict(saved["phase_by_slot"]),
    }


def _interval_wh(sample, *, max_watts=float("inf")):
    if not isinstance(sample, tuple) or len(sample) != 2:
        return None
    mean, high = map(dc_power, sample)
    if mean is None or high is None or not mean <= high <= max_watts:
        return None
    return mean / 12


def timing(saved, five_minute, ready):
    """Catch pre-publication production on any bound DC channel."""
    if any(datetime.fromisoformat(key) < ready for key in saved["phase_by_slot"]):
        return "late"
    day_hours = {datetime.fromisoformat(key).replace(minute=0) for key in saved["production"]["M4"]}
    for samples_by_hour in five_minute.values():
        for hour in day_hours & samples_by_hour.keys():
            if hour >= ready:
                continue
            for minute, sample in samples_by_hour[hour].items():
                if (0 <= minute < 60 and minute % 5 == 0 and hour.replace(minute=minute) < ready
                        and (energy := _interval_wh(sample)) is not None and energy > 0.0):
                    return "late"
    return "assessed"


def _operating_slots(saved, ready):
    return [key for key in sorted(saved["production"]["M4"])
            if ready is not None and datetime.fromisoformat(key) >= ready]


def _intervals(saved, five_minute, key):
    stamp = datetime.fromisoformat(key)
    hour = stamp.replace(minute=0)
    rows = {}
    for module in _MODULES:
        samples = five_minute.get(module, {}).get(hour, {})
        intervals = [_interval_wh(samples.get(minute), max_watts=_MAX_SLOT_WH / SLOT_HOURS)
                     for minute in range(stamp.minute, stamp.minute + 15, 5)]
        if None not in intervals:
            rows[module] = (*(saved[model][module][key] for model in _MODELS), fsum(intervals))
    return rows


def _evidence_group(common, missing):
    return {
        "n": len(common["pair"]), "missing_or_invalid": missing,
        "errors": {
            group: {
                key: value
                for i, model in enumerate(_MODELS)
                for key, value in (
                    (f"{model}_abs_error_wh", fsum(abs(row[i] - row[2]) for row in rows)),
                    (f"{model}_error_wh", fsum(row[i] - row[2] for row in rows)),
                )
            }
            for group, rows in common.items()
        },
    }


def evidence(saved, five_minute, *, status, ready):
    phase_rows = {phase: {group: [] for group in _GROUPS} for phase in PHASES}
    missing = {phase: dict.fromkeys(_MISSING, 0) for phase in PHASES}
    all_rows = {group: [] for group in _GROUPS}
    all_missing = dict.fromkeys(_MISSING, 0)
    slots = []
    if status == "assessed":
        for key in _operating_slots(saved, ready):
            rows = _intervals(saved, five_minute, key)
            phase = saved["phase_by_slot"].get(key)
            if len(rows) == len(_MODULES):
                slots.append(key)
                rows["pair"] = tuple(map(fsum, zip(*rows.values(), strict=True)))
                for group, row in rows.items():
                    all_rows[group].append(row)
                    if phase is not None:
                        phase_rows[phase][group].append(row)
            else:
                absent = next(module for module in _MODULES if module not in rows) if rows else "both"
                all_missing[absent] += 1
                if phase is not None:
                    missing[phase][absent] += 1
    return {
        "status": status, "integration_version": saved["integration_version"],
        "phases": {phase: _evidence_group(groups, missing[phase]) for phase, groups in phase_rows.items()},
        "operating_window": {
            **_evidence_group(all_rows, all_missing), "matched_slots_utc": slots,
            "energy_wh": {
                group: {model: fsum(row[i] for row in rows) for i, model in enumerate((*_MODELS, "observed"))}
                for group, rows in all_rows.items()
            },
        },
    }


def _valid_totals(stats, n, bound):
    return (
        isinstance(stats, dict) and stats.keys() == set(_ERROR_FIELDS)
        and all(type(stats[field]) in (int, float) for field in _ERROR_FIELDS)
        and all(0 <= abs(stats[f"{model}_error_wh"]) <= stats[f"{model}_abs_error_wh"] <= n * bound
                for model in _MODELS)
    )


def _valid_group(row, expected, assessed):
    if not isinstance(row, dict):
        return False
    n = row.get("n")
    missing, errors = row.get("missing_or_invalid"), row.get("errors")
    if (type(n) is not int or not 0 <= n <= expected
            or not isinstance(missing, dict) or missing.keys() != set(_MISSING)
            or not all(type(count) is int and 0 <= count <= expected for count in missing.values())
            or not isinstance(errors, dict) or errors.keys() != set(_GROUPS)
            or not all(_valid_totals(errors[group], n, (2 if group == "pair" else 1) * _MAX_SLOT_WH)
                       for group in _GROUPS)):
        return False
    return n + sum(missing.values()) == (expected if assessed else 0)


def _valid_window(window, schedule, assessed):
    if not _valid_group(window, len(schedule), assessed):
        return False
    slots, energy = window.get("matched_slots_utc"), window.get("energy_wh")
    n = window["n"]
    return (
        isinstance(slots, list) and len(slots) == n
        and all(isinstance(key, str) for key in slots) and slots == sorted(set(slots)) and set(slots) <= set(schedule)
        and isinstance(energy, dict) and energy.keys() == set(_GROUPS)
        and all(
            isinstance(energy[group], dict) and energy[group].keys() == {*_MODELS, "observed"}
            and all(type(value) in (float, int) and 0 <= value <= n * (2 if group == "pair" else 1) * _MAX_SLOT_WH
                    for value in energy[group].values())
            for group in _GROUPS
        )
    )


def _validated_evidence(saved, report, ready):
    if (not isinstance(report, dict) or report.get("integration_version") != saved["integration_version"]
            or report.get("status") not in ("assessed", "late", "collapse_day")):
        return None
    phases = report.get("phases")
    if not isinstance(phases, dict) or phases.keys() != set(PHASES):
        return None
    assessed = report["status"] == "assessed"
    phase_counts = Counter(saved["phase_by_slot"].values())
    if not all(_valid_group(row, phase_counts[phase], assessed) for phase, row in phases.items()):
        return None
    if "operating_window" in report and not _valid_window(report["operating_window"], _operating_slots(saved, ready), assessed):
        return None
    return report


def _invalidated(key, five_minute):
    stamp = datetime.fromisoformat(key)
    for module in _MODULES:
        samples = five_minute.get(module, {}).get(stamp.replace(minute=0), {})
        for minute in range(stamp.minute, stamp.minute + 15, 5):
            if minute in samples and _interval_wh(samples[minute], max_watts=_MAX_SLOT_WH / SLOT_HOURS) is None:
                return True
    return False


def retain_after_gap(saved, previous, current, ready, five_minute):
    """Retain expired history unless a previously matched interval was disproved."""
    prior = _validated_evidence(saved, previous, ready)
    if prior is None or current["status"] != "assessed":
        return current
    if not any(five_minute.values()) and prior["status"] == "assessed":
        return prior
    old_window, new_window = prior.get("operating_window"), current["operating_window"]
    if old_window is not None:
        lost = set(old_window["matched_slots_utc"]).difference(new_window["matched_slots_utc"])
        # Aggregated errors cannot be corrected by subtracting an unknown
        # historic sample. Rebuild on the current common intervals instead.
        if lost and not any(_invalidated(key, five_minute) for key in lost):
            return prior
    elif any(prior["phases"][phase]["n"] > current["phases"][phase]["n"] for phase in PHASES):
        return prior
    return current


def for_diagnostics(saved, report, ready, *, issue_status=None):
    verified = _validated_evidence(saved, report, ready)
    status = issue_status or (verified["status"] if verified is not None else "unassessed")
    phases = {phase: [] for phase in PHASES}
    for key, phase in sorted(saved["phase_by_slot"].items()):
        phases[phase].append(key)
    schedule = _operating_slots(saved, ready)
    window = {"planned": len(schedule), "first_slot_utc": schedule[0] if schedule else None,
              "last_slot_utc": schedule[-1] if schedule else None}
    if status == "assessed" and (row := verified.get("operating_window")) is not None:
        window.update({
            **_public_evidence(row), "matched_slots_utc": list(row["matched_slots_utc"]),
            "energy_wh": {group: {model: value if row["n"] else None for model, value in values.items()}
                          for group, values in row["energy_wh"].items()},
            "mae_and_bias_wh": _error_averages([row], row["n"]),
        })
    return {
        "status": status, "integration_version": saved["integration_version"],
        "operating_window": window,
        "basis": "DC", "measurement_source": "recorder_5min_means",
        "phases": {
            phase: {
                "planned": len(keys),
                "first_slot_utc": keys[0] if keys else None,
                "last_slot_utc": keys[-1] if keys else None,
                **(_public_evidence(verified["phases"][phase]) if status == "assessed" else {}),
            }
            for phase, keys in phases.items()
        },
    }


def _public_evidence(row):
    return {
        "n": row["n"], "missing_or_invalid": dict(row["missing_or_invalid"]),
        "errors": {group: dict(errors) for group, errors in row["errors"].items()},
    }


def summary(days):
    versions = sorted({row["integration_version"] for row in days.values()})
    return {
        "schema": _SCHEMA, "basis": "DC", "azimuth_window_deg": list(PHASE_WINDOW_AZ),
        "excluded_days": dict(Counter(row["status"] for row in days.values() if row["status"] != "assessed")),
        "by_integration_version": {
            version: {
                phase: _summarize_phase([day for day in days.values() if day["integration_version"] == version], phase)
                for phase in PHASES
            }
            for version in versions
        },
        "operating_window_by_integration_version": {
            version: _summarize_window([day["operating_window"] for day in days.values()
                                        if day["integration_version"] == version])
            for version in versions
        },
        "days": days,
    }


def _summarize_phase(days, phase):
    all_planned = sum(day["phases"][phase]["planned"] for day in days)
    reviewed = [day["phases"][phase] for day in days if day["status"] == "assessed"]
    return _aggregate(reviewed, all_planned)


def _summarize_window(windows):
    reviewed = [window for window in windows if "n" in window]
    result = _aggregate(reviewed, sum(window["planned"] for window in windows))
    result["energy_wh"] = {
        group: {
            model: fsum(window["energy_wh"][group][model] for window in reviewed if window["n"])
            if result["n"] else None
            for model in (*_MODELS, "observed")
        }
        for group in _GROUPS
    }
    return result


def _aggregate(reviewed, all_planned):
    n = sum(row["n"] for row in reviewed)
    return {
        "planned": all_planned, "assessed_slots": sum(row["planned"] for row in reviewed),
        "n": n, "missing_or_invalid": {group: sum(row["missing_or_invalid"][group] for row in reviewed)
                                       for group in _MISSING},
        "errors": _error_averages(reviewed, n),
    }


def _error_averages(reviewed, n):
    return {
        group: {
            f"{model}_{metric}_wh": (
                round(fsum(row["errors"][group][f"{model}_{field}_wh"] for row in reviewed) / n, 3) if n else None
            )
            for model in _MODELS for metric, field in (("mae", "abs_error"), ("bias", "error"))
        }
        for group in _GROUPS
    }
