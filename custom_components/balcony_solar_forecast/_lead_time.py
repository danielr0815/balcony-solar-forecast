"""Passive lead-time study. Never refresh weather, read the Recorder or change a learner."""

from __future__ import annotations

import logging
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _parse_aware_issue_stamp
from ._meter_bindings import conflicting_meters, dc_bindings
from .const import (
    CHANNEL_PLAUSIBILITY_MAX_WP_FRAC,
    DATA_KEY_INTRADAY_SCALAR,
    DROPOUT_REASON_DEAD_CHANNEL,
    DROPOUT_REASON_LOW_COVERAGE,
    SLOT_HOURS,
    STATUS_FRESH,
)
from .core import bias, lead_archive
from .core.lead_time import (
    LEADS,
    RETAIN_DAYS,
    cutoff,
    observed_energy,
    planned_starts,
    summarize,
)
from .core.provenance import dc_bindings_digest, digest

_LOGGER = logging.getLogger(__name__)


def _features(coord, at: datetime, generation) -> dict | None:
    """Freeze the last available panel frame. Never recreate a feature from future observations."""
    observer = getattr(coord, "_panel_weather", None)
    frame = observer.history_snapshot() if observer else None
    # The observer sampled the preceding published generation. A fresh clock
    # alone cannot bind a frame across a reconfiguration or a service reload.
    previous = getattr(coord, "data", None)
    if (not frame or frame.get("state") == "unknown" or not isinstance(previous, dict)
            or frame.get("reference_issued_at") != previous.get("issued_at")
            or previous.get("forecast_dc_bindings_sha256") != generation.dc_bindings
            or previous.get("provenance", {}).get("series_config_sha256")
            != generation.provenance["series_config_sha256"]):
        return None
    end = _parse_aware_issue_stamp(frame.get("sampled_at"))
    available = _parse_aware_issue_stamp(frame.get("captured_at"))
    reference = _parse_aware_issue_stamp(frame.get("reference_issued_at"))
    ratio = frame.get("residual_ratio")
    if (not end or not available or not reference or not reference <= end <= available <= at
            or at - end > timedelta(seconds=90) or not lead_archive.valid_number(ratio)):
        return None
    return {
        "reference_issued_at": reference.isoformat(),
        "feature_end": end.isoformat(), "feature_available_at": available.isoformat(),
        "panel_ratio": ratio, "sum_ratio": frame.get("sum_ratio"),
    }


def _target(generation, index: int, slot) -> dict | None:
    result, site = generation.result, generation.site
    if (not slot.usable or slot.start in result.invalid_weather_slots
            or min(slot.ghi, slot.dni, slot.dhi) < 0 or slot.start != result.slot_starts[index]):
        return None
    curves = (result.raw_total_watts, result.dayahead_watts, result.total_watts)
    if any(index >= len(curve) or not isfinite(curve[index]) or curve[index] < 0 for curve in curves):
        return None
    raw, slow, served = (round(curve[index] * SLOT_HOURS, 2) for curve in curves)
    cloud = bias.classify_forecast_slot(
        slot, latitude=site.latitude, longitude=site.longitude,
        month=slot.start.astimezone(generation.tz).month,
    )
    regime = bias.forecast_regime(slot, cloud, latitude=site.latitude, longitude=site.longitude)
    return {
        "start": slot.start.astimezone(UTC).isoformat(), "cloud": cloud, "regime": regime,
        "raw_wh": raw, "day_ahead_wh": slow, "served_wh": served,
        "ghi": slot.ghi, "dni": slot.dni, "dhi": slot.dhi, "temp_c": slot.temp_c,
    }


def _measurement_limits(site) -> dict[str, float]:
    """The same entity can be reused for a different panel after reconfiguration."""
    return {p.name: p.wp * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC for p in site.planes}


def _capture(coord, data: dict, generation) -> None:
    at = _parse_aware_issue_stamp(data.get("issued_at"))
    site, tz = generation.site, generation.tz
    if (data.get("status") != STATUS_FRESH or at is None or tz is None
            or not generation.fetched_at or not generation.fetched_at <= generation.now <= at
            or conflicting_meters(site) or len(dc_bindings(site)) != len(site.planes) or not site.planes):
        return
    origin = generation.provenance
    identity = {
        "version": origin["integration_version"], "model": origin["model_contract"],
        "series": origin["series_config_sha256"], "binding": generation.dc_bindings,
        "zone": generation.time_zone, "limits": digest(_measurement_limits(site)),
    }
    inputs = {
        "issued_at": at.isoformat(), "weather_at": generation.fetched_at.astimezone(UTC).isoformat(),
        "weather": origin["weather_sha256"], "learner": origin["learner_sha256"],
        "scalar": data[DATA_KEY_INTRADAY_SCALAR], "features": _features(coord, at, generation),
    }
    base = cutoff(at)
    days: dict[date, dict[int, datetime]] = {}
    for lead in LEADS:
        stamp = base + timedelta(minutes=lead)
        days.setdefault(stamp.astimezone(tz).date(), {})[lead] = stamp
    slots = {s.start: (i, s) for i, s in enumerate(generation.weather.slots)}
    for local, candidates in days.items():
        iso = local.isoformat()
        day = coord._store.lead_day(iso)
        if day is None:
            day = {
                "identity": dict(identity), "issues": {}, "actual_wh": {},
                "status": "awaiting_measurements", "checked_at": None,
                "planned": planned_starts(local, tz, site.latitude, site.longitude),
            }
        # A series change is a hard boundary even when the new site looks similar.
        if day["identity"] != identity or day["checked_at"]:
            continue
        targets = {}
        for lead, start in candidates.items():
            if start.isoformat() not in day["planned"] or start not in slots:
                continue
            if point := _target(generation, *slots[start]):
                targets[str(lead)] = point
        if not targets:
            continue
        issue = {**deepcopy(inputs), "targets": targets}
        if lead_archive.valid_issue(issue["issued_at"], issue, set(day["planned"])):
            updated = lead_archive.merge_issue(day["issues"], issue)
            if updated is not day["issues"]:
                coord._store.set_lead_day(iso, {**day, "issues": updated})


def capture(coord, data: dict, generation) -> None:
    """Run after atomic publication. Missing passive evidence must not fail the forecast."""
    if not getattr(coord, "_scoreboard_enabled", False):
        return
    try:
        _capture(coord, data, generation)
    except Exception:
        _LOGGER.warning("Lead-time evidence unavailable for this forecast", exc_info=True)


def _invalid_channel(local, buckets, limits) -> bool:
    """Daily label validation can stop at an earlier, partially missing port."""
    from ._actuals import _complete_hourly_rows, frozen_hourly
    from ._nightly_measurements import _local_day_bounds

    start, end = map(dt_util.as_utc, _local_day_bounds(local))
    for name, samples in (buckets or {}).items():
        if name not in limits:
            return True
        hourly = {}
        for row in _complete_hourly_rows(samples):
            if start <= row["start"] and row["start"] + timedelta(hours=1) <= end:
                if row["mean"] > limits[name]:
                    return True
                hourly[row["start"].isoformat()] = row["mean"]
        if frozen_hourly(hourly):
            return True
    return False


def close_day(coord, local: date, buckets, collapse: bool | None, reading) -> None:
    """Bind the existing nightly UTC buckets to the corresponding fixed issue plan."""
    if not getattr(coord, "_scoreboard_enabled", False):
        return
    try:
        iso = local.isoformat()
        day = coord._store.lead_day(iso)
        if not day:
            return
        now = dt_util.utcnow()
        site = coord._site
        limits = _measurement_limits(site)
        if (day["identity"]["binding"] != dc_bindings_digest(coord.entry.entry_id, site)
                or day["identity"]["limits"] != digest(limits)
                or day["identity"]["zone"] != coord.hass.config.time_zone
                or local >= dt_util.as_local(now).date() or conflicting_meters(site)):
            return
        # Night scoring can lack a curve, drop a frozen sibling or mask
        # individual peaks. If the daily check stopped early, inspect all
        # original channels before deciding which old observations survive.
        dropout = reading.dropout or {}
        if (dropout or buckets is None or buckets.keys() != limits.keys()) and reading.stats:
            from ._actuals import _five_minute_buckets

            buckets = {name: _five_minute_buckets(rows) for name, rows in reading.stats.items()}
        # A late night publication cannot score the day, but still supplies
        # independent evidence of a production collapse on the same sources.
        if (collapse is None and (raw := coord._store.get_issued(iso))
                and raw.get("dc_source") == day["identity"]["binding"]
                and coord._is_collapse_day(iso, raw, coord._store.get_actuals(iso))):
            collapse = True
        actual = {}
        if collapse is True:
            status = "production_collapse"
        elif day["status"] == "production_collapse" and collapse is not False:
            return
        elif (dropout.get("statistics_rejections")
              or dropout.get("reason") not in (None, DROPOUT_REASON_LOW_COVERAGE, DROPOUT_REASON_DEAD_CHANNEL)
              or _invalid_channel(local, buckets, limits)):
            status = "invalid_measurements"
        else:
            actual = observed_energy(day["planned"], limits, buckets or {}, previous=day["actual_wh"])
            status = ("no_measurements" if not actual else
                      "scored" if len(actual) == len(day["planned"]) else "partial")
        if day["status"] != status or actual != day["actual_wh"]:
            coord._store.set_lead_day(iso, {
                **day, "actual_wh": actual, "checked_at": now.isoformat(), "status": status,
            })
    except Exception:
        _LOGGER.warning("Lead-time observations unavailable for %s", local, exc_info=True)


def review(coord, local: date) -> dict[str, Any]:
    """Admin-only single-day export. Never expose mutable storage references."""
    iso = local.isoformat()
    day = coord._store.lead_day(iso)
    if not day:
        return {"date": iso, "status": "missing_capture"}
    return {"date": iso, "status": day["status"], "schema_version": 1,
            "evidence": deepcopy(day), "checksum": digest(day), "summary": summarize([day])}


def diagnostics(coord) -> dict[str, Any]:
    """Only anonymous aggregates for the most recent homogeneous comparison series."""
    today = dt_util.now().date()
    result: dict[str, Any] = {"enabled": coord._scoreboard_enabled, "retained_days": RETAIN_DAYS}
    if not getattr(coord, "_scoreboard_enabled", False):
        return result
    series = []
    statuses = {}
    for n in range(1, 15):
        iso = (today - timedelta(days=n)).isoformat()
        day = coord._store.lead_day(iso)
        if day is None:
            statuses[iso] = "missing_capture"
        elif (day["identity"]["zone"] != coord.hass.config.time_zone
              or (series and series[0]["identity"] != day["identity"])):
            statuses[iso] = "different_series"
        else:
            statuses[iso] = day["status"]
            series.append(day)
    result["days"] = statuses
    if series:
        result.update(summarize(series))
        result["version"] = series[0]["identity"]["version"]
    return result
