"""Read-only review of one closed AC day and optional inverter measurements."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from math import isfinite

from homeassistant.util import dt as dt_util

from . import _ac_score, _actuals, _dc_edges
from ._glue_util import _effective_issue_time, issue_time_zone_matches, time_zone_state
from ._meter_bindings import (
    ac_binding,
    conflicting_meters,
    dc_bindings,
    meter_id,
    usable_ac_binding,
)
from ._nightly_measurements import (
    _local_day_bounds,
    _local_day_hour_keys,
    has_fractional_utc_day_boundary,
)
from ._scoreboard_glue import _has_publication_veto
from .const import CHANNEL_PLAUSIBILITY_MAX_WP_FRAC
from .core.ac_comparison import (
    Track,
    balance,
    calibration_screen,
    daylight_bins,
    inverter_binding,
)
from .core.measurement_quality import frozen_hourly, unexpected_dark_ac
from .core.provenance import dc_bindings_digest, digest
from .core.types import IssuedSnapshot


def _track(rows, start, end, *, site, role, problem=None, max_w=None) -> Track:
    """Apply the same extrema, sign, duplicate and darkness rules as nightly."""
    signed = role == "site"
    inverted = signed and site.ac_actual_invert
    bins = {h: samples for h, samples in _actuals._five_minute_buckets(rows, signed=signed).items()
            if start <= h < end}
    if role != "dc" and unexpected_dark_ac(bins, replace(site, ac_actual_invert=inverted), start, end):
        problem = "unexpected_dark_ac"
    watts, invalid = {}, set()
    for hour, samples in bins.items():
        for minute, value in samples.items():
            at = hour + timedelta(minutes=minute)
            if value is None or (max_w is not None and value[1] > max_w):
                invalid.add(at)
                samples[minute] = None
                continue
            watts[at] = -value[0] if inverted else value[0]
    if not watts:
        problem = problem or ("invalid_intervals" if invalid else "missing_statistics")
    try:
        hours = _actuals._ac_hourly_from_stats(_actuals._complete_hourly_rows(bins), invert=inverted)
    except OverflowError:
        return Track(watts, {}, invalid, problem or "invalid_energy_total")
    if role == "dc" and frozen_hourly(hours):
        problem = "frozen_channel"
    return Track(watts, hours, invalid, problem)


def _sources(coord, raw):
    site = coord._site
    ac = coord._ac_comparison_source()
    ac_error = None
    if not ac:
        ac_error = "invalid_meters" if ac_binding(site) else "no_site_meter"
    elif not raw.get("ac_meter_source"):
        ac_error = "unverified_ac_binding"
    elif raw["ac_meter_source"] != ac:
        ac_error = "ac_source_changed"

    dc = dc_bindings(site)
    dc_error = None
    if conflicting_meters(site):
        dc_error = "invalid_meters"
    elif not raw.get("dc_source"):
        dc_error = "unverified_dc_binding"
    elif raw["dc_source"] != dc_bindings_digest(coord.entry.entry_id, site):
        dc_error = "dc_source_changed"
    else:
        identity = raw.get("provenance")
        if not isinstance(identity, dict) or not identity.get("config_sha256"):
            dc_error = "unverified_config"
        elif identity["config_sha256"] != digest(coord._config_fingerprint()):
            dc_error = "config_changed"

    groups = {g.name: entity for g in site.groups if (entity := meter_id(g.ac_actual_entity))}
    group_error = None
    members = [name for g in site.groups for name in g.plane_names]
    if not groups:
        group_error = "not_configured"
    elif (len(set(groups.values())) != len(groups) or len({g.name for g in site.groups}) != len(site.groups)
          or set(groups.values()) & {*dc.values(), ac_binding(site)}
          or len(set(members)) != len(members) or not set(members) <= {p.name for p in site.planes}
          or any(not g.plane_names for g in site.groups)):
        group_error = "invalid_group_bindings"
    elif not raw.get("inverter_ac_source") or not raw.get("issue_time_zone"):
        group_error = "unverified_inverter_binding"
    elif raw["inverter_ac_source"] != inverter_binding(coord.entry.entry_id, site):
        group_error = "inverter_source_changed"
    return ac_error, dc_error, group_error


async def _read(coord, day, problems):
    """Read only bound sources. Never publish or cache these revised readings."""
    from homeassistant.components.recorder import get_instance

    ac_error, dc_error, group_error = problems
    start, end = map(dt_util.as_utc, _local_day_bounds(day))
    site = coord._site
    meter = ac_binding(site)
    groups = {g.name: entity for g in site.groups if not group_error and (entity := meter_id(g.ac_actual_entity))}
    ports = dc_bindings(site) if not dc_error and (groups or not ac_error) else {}
    ids = set(groups.values()) | set(ports.values())
    if not ac_error:
        ids.add(meter)

    def collect():
        rejected = {}
        stats = _actuals.power_statistics(coord.hass, start, end, ids, rejected_out=rejected)

        def channel(entity, role, *, max_w=None):
            return _track(stats.get(entity), start, end, site=site, role=role, max_w=max_w,
                          problem=rejected.get(entity))

        ac = channel(meter, "site") if not ac_error else Track({}, {}, set(), ac_error)
        inverters = {name: channel(entity, "inverter") for name, entity in groups.items()}
        dc = {p.name: channel(ports[p.name], "dc", max_w=p.wp * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC)
              for p in site.planes if p.name in ports}
        return ac, inverters, dc, {p: stats.get(entity, []) for p, entity in ports.items()}

    if not ids:
        return Track({}, {}, set(), ac_error), {}, {}, {}
    ac, inverters, dc, rows = await get_instance(coord.hass).async_add_executor_job(collect)
    evidence = {}
    if (coord._site is site and inverters and rows
            and any(len(port.hours) < (end - start) // timedelta(hours=1) for port in dc.values())):
        try:
            evidence = await _dc_edges.async_edge_evidence(coord, day, rows)
        except Exception:
            # Port state and paired counter history are optional corroboration.
            evidence = {}
    return ac, inverters, dc, evidence


def _inverter_report(site, start, end, meter, groups, dc, evidence, problems):
    _, dc_error, group_error = problems
    if group_error:
        return {"status": group_error}
    daylight = daylight_bins(site, start, end)
    items = {}
    for g in site.groups:
        if g.name not in groups:
            items[g.name] = {"status": "not_configured"}
            continue
        if dc_error or not all(p in dc for p in g.plane_names):
            pair = {"status": dc_error or "missing_dc_binding"}
        else:
            pair = balance(daylight, inverters=[groups[g.name]], ports=[dc[p] for p in g.plane_names])
        items[g.name] = {
            **pair, "ac": groups[g.name].summary(),
            "dc": {p: {**dc[p].summary(), "edge_status": evidence.get(p, {}).get("status", "unverified")}
                   for p in g.plane_names if p in dc},
        }

    all_grouped = {p.name for p in site.planes} == {p for g in site.groups for p in g.plane_names}
    if len(groups) != len(site.groups) or not all_grouped:
        paths = {"status": "incomplete_inverter_coverage"}
    elif meter.problem:
        paths = {"status": meter.problem}
    else:
        # Keep a two-meter AC balance available even if no DC denominator
        # can be established. Efficiencies require the three-way intersection.
        inverters = list(groups.values())
        paths = balance(daylight, meter=meter, inverters=inverters, ports=[])
        if dc_error or len(dc) != len(site.planes):
            paths["with_dc"] = {"status": dc_error or "missing_dc_binding"}
        else:
            paths["with_dc"] = balance(daylight, meter=meter, inverters=inverters, ports=list(dc.values()))
    return {
        "status": "reviewed", "interval_minutes": 5,
        "dark_intervals": (end - start) // timedelta(minutes=5) - len(daylight),
        "groups": items, "paths": paths,
    }


def _recorded_calibration(coord, iso):
    """The nightly trainer can fold a measured pair without an issued forecast."""
    source = coord._inverter_cal_source()
    if not source or not usable_ac_binding(coord._site):
        return {"recorded": "unverified"}
    stored = coord._store.get_inverter_cal_state()
    trained = stored.source == source and stored.n > 0 and coord._store.is_inverter_day_trained(iso)
    result = {"recorded": "trained" if trained else "unverified"}
    # A rejected median does not prove that every individual ratio failed.
    # Keep it separate from the durable marker for at least one actual fold.
    health = coord._store.get_learning_health()
    if health.get("eta_source") == source and health.get("eta_oob_last_day") == iso:
        result["recorded_median"] = "out_of_band"
    return result


def _calibration(coord, iso, hours, meter, ports, problems):
    _, dc_error, _ = problems
    problem = meter.problem or dc_error
    if (not problem and (len(ports) != len(coord._site.planes)
                         or any(name not in ports for g in coord._site.groups for name in g.plane_names))):
        problem = "missing_dc_binding"
    if not problem:
        problem = next((p.problem for p in ports.values() if p.problem), None)
    screen = ({"status": problem} if problem else
              calibration_screen(coord._site, hours, meter, ports))
    return {**_recorded_calibration(coord, iso), "pair_check": screen}


def _retained_score(coord, iso):
    score = coord._scoreboard_state.ac_days.get(iso)
    if score is None:
        return {"status": "not_retained"}
    if score.source != coord._ac_comparison_source():
        return {"status": "ac_source_changed"}
    if _has_publication_veto(coord, iso):
        return {"status": "late"}
    return {"status": "recorded", "forecast_wh": score.forecast_wh, "measured_wh": score.measured_wh}


def _day_comparison(coord, day, raw, hours, meter, source_error):
    if source_error:
        return {"status": source_error}
    publication = _ac_score.check_publication(coord, day, coord._ac_comparison_source())
    if isinstance(publication, str):
        return {"status": publication}
    forecast, stamp = publication
    curve = IssuedSnapshot.from_dict(raw).corrected_ac_hourly_wh
    pairs = {key: {"forecast_wh": curve[key], "measured_wh": meter.hours.get(key)} for key in hours}
    missing = [key for key in hours if key not in meter.hours]
    if meter.problem:
        return {"status": meter.problem, "hourly": pairs, "missing_hours": missing}
    if _ac_score._preissue_production(coord, meter.hours, stamp):
        return {"status": "preissue_production", "hourly": pairs, "missing_hours": missing}
    if missing:
        return {"status": "incomplete_measurement", "hourly": pairs, "missing_hours": missing}
    actual = sum(meter.hours.values())
    if not isfinite(actual) or actual < 0:
        return {"status": "invalid_ac_total", "hourly": pairs}
    return {
        "status": "complete", "hourly": pairs, "forecast_wh": forecast,
        "measured_wh": actual, "forecast_minus_measured_wh": forecast - actual,
    }


async def historical(coord, day: date):
    """Return original scoring evidence separately from current Recorder evidence."""
    iso = day.isoformat()
    if day >= dt_util.now().date():
        return {"status": "day_not_closed"}
    raw = coord._store.get_issued(iso)
    if not raw:
        return {
            "date": iso, "basis": "AC", "status": "missing_issue",
            "scoreboard_enabled": coord._scoreboard_enabled, "stored_score": _retained_score(coord, iso),
            "calibration": {**_recorded_calibration(coord, iso), "pair_check": {"status": "missing_issue"}},
        }
    if not issue_time_zone_matches(coord, raw.get("issue_time_zone")):
        return {"status": "time_zone_changed"}
    if has_fractional_utc_day_boundary(day):
        return {"status": "fractional_boundary"}
    site = coord._site
    now = dt_util.utcnow()
    zone = time_zone_state(coord, now)
    problems = _sources(coord, raw)
    start, end = map(dt_util.as_utc, _local_day_bounds(day))
    hours = sorted(_local_day_hour_keys(day))
    meter, groups, dc, evidence = await _read(coord, day, problems)
    if (coord._site is not site or raw is not coord._store.get_issued(iso)
            or zone != time_zone_state(coord, now) or _sources(coord, raw) != problems
            or not issue_time_zone_matches(coord, raw.get("issue_time_zone"))):
        return {"status": "context_changed"}
    issued = _effective_issue_time(IssuedSnapshot.from_dict(raw))
    return {
        "date": iso, "basis": "AC", "time_zone": zone[0],
        "issued_at": issued.isoformat() if issued is not None else None,
        "expected_hours": len(hours), "meter": meter.summary(),
        "scoreboard_enabled": coord._scoreboard_enabled, "stored_score": _retained_score(coord, iso),
        "calibration": _calibration(coord, iso, hours, meter, dc, problems),
        "inverters": _inverter_report(site, start, end, meter, groups, dc, evidence, problems),
        **_day_comparison(coord, day, raw, hours, meter, problems[0]),
    }
