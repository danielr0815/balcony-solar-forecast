"""Independent, matched DC hours and observed edge energy (SPEC §15.2).

No value produced here enters a training label, a strict DayScore or an
inverter calibration. A missing bucket never implies a power reading of zero.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from math import fsum

from homeassistant.util import dt as dt_util

from . import _actuals, _nightly, _shadow_trial
from ._generation import time_zone_state
from ._meter_bindings import conflicting_meters, dc_bindings, meter_id
from ._scoreboard_glue import IssueTiming, issue_timing
from .const import CHANNEL_PLAUSIBILITY_MAX_WP_FRAC
from .core import IssuedSnapshot
from .core.measurement_quality import dc_power, production_collapsed
from .core.provenance import dc_bindings_digest, digest

_LOGGER = logging.getLogger(__name__)


def _binding(coord):
    return dc_bindings_digest(coord.entry.entry_id, coord._site)


def _problem(coord, day, raw):
    if not raw:
        return "missing_issue"
    if not coord._scoreboard_enabled:
        return "disabled"
    if not _nightly.issue_time_zone_matches(coord, raw.get("issue_time_zone")):
        return "time_zone_changed"
    if _nightly.has_fractional_utc_day_boundary(day):
        # The review compares whole hours only. Do not mix local-day fragments.
        return "fractional_boundary"
    active = dc_bindings(coord._site)
    if not active or conflicting_meters(coord._site):
        return "invalid_meters"
    if "dc_source" in raw:
        if raw["dc_source"] != _binding(coord):
            return "meter_binding_changed"
    else:
        recorded = coord._store.legacy_review_bindings(day.isoformat())
        if not recorded or {m: meter_id(k) for m, k in recorded.items()} != active:
            return "unverified_binding"
    return None


def _buckets(coord, reading, day):
    start, end = map(dt_util.as_utc, _nightly._local_day_bounds(day))
    result = {}
    for plane in coord._site.planes:
        if plane.name not in reading.stats:
            continue
        limit = plane.wp * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC
        rows = _actuals._five_minute_buckets(reading.stats[plane.name])
        result[plane.name] = {
            hour: {minute: sample if sample and sample[1] <= limit else None
                   for minute, sample in samples.items()}
            for hour, samples in rows.items() if start <= hour < end
        }
    return result


def _module_report(buckets, required, measured, evidence):
    valid = [(hour + timedelta(minutes=minute), sample[0] / 12)
             for hour, samples in buckets.items() for minute, sample in samples.items() if sample]
    first = min((stamp for stamp, _ in valid), default=None)
    last = max((stamp for stamp, _ in valid), default=None)
    internal = bool(first and last and last - first != timedelta(minutes=5 * (len(valid) - 1)))
    return {
        "first_interval": first.isoformat() if first else None,
        "last_interval": last.isoformat() if last else None,
        "samples": len(valid),
        "observed_wh": round(fsum(v for _, v in valid), 4) if valid else None,
        "missing_hours": sorted(required - measured.keys()),
        "internal_gap": internal,
        **evidence,
    }


async def _build(coord, day, raw, reading):
    iso = day.isoformat()
    snap = IssuedSnapshot.from_dict(raw)
    hours = _nightly._local_day_hour_keys(day)
    curve = raw.get("corrected_hourly_wh")
    if (not isinstance(curve, dict) or not curve.keys() >= hours
            or any(type(curve[h]) not in (int, float) or dc_power(curve[h]) is None for h in hours)):
        return {"status": "invalid_forecast_curve"}, None
    if (snap.weather_day_complete is not True or set(snap.complete_weather_hours or ()) != hours
            or any(not snap.weather_hour_usable(h) for h in hours)):
        return {"status": "missing_weather_evidence"}, None
    buckets = _buckets(coord, reading, day)
    # Keep trial inputs independent of the site's daily training gate.
    # A missing/damaged third channel must not erase measured M4/M8 quarters.
    hourly = reading.hourly
    if not hourly:
        hourly = {
            m: {r["start"].isoformat(): r["mean"] for r in _actuals._complete_hourly_rows(rows)}
            for m, rows in buckets.items()
        }
    frozen = {m for m, rows in hourly.items() if _actuals.frozen_hourly(rows)}
    if frozen:
        buckets = {m: rows for m, rows in buckets.items() if m not in frozen}
    # Even a single surviving port can establish that publication was late.
    phase_input = buckets if any(buckets.values()) else None
    forecast = _nightly.metered_modeled_hourly(coord, snap, snap.corrected_hourly_wh, layer="corrected")
    baseline = _nightly.metered_modeled_hourly(coord, snap, snap.raw_hourly_wh, layer="raw")
    if not forecast or not baseline:
        return {"status": "missing_forecast_curve"}, None
    # Unlike a completed hourly statistic, a partial five-minute value
    # cannot prove any production before the start of its own interval.
    positive = {(hour + timedelta(minutes=minute)).isoformat(): 1.0
                for rows in buckets.values() for hour, samples in rows.items()
                for minute, sample in samples.items() if sample and sample[0] > 0}
    timing, _ = issue_timing(coord, snap, day, additional_curves=(positive,))
    if coord._store.dc_review_late(iso) == snap.issued_at:
        timing = IssueTiming.LATE
    if timing is not IssueTiming.ELIGIBLE:
        return {"status": timing.value}, phase_input
    if not reading.hourly and exclusions(coord).get(iso) == "production_collapse":
        return {"status": "production_collapse"}, phase_input
    reason = (reading.dropout or {}).get("reason")
    if frozen or (reason and reason != "low_coverage"):
        return {"status": reason or "frozen_channel"}, phase_input
    measured = _nightly.site_measured_hourly(coord, iso, hourly) or {}
    required = _nightly.expected_production_hours(coord, day, forecast, hourly)
    common = sorted(required & measured.keys() & forecast.keys())
    if not required or not required.issubset(forecast):
        return {"status": "missing_forecast_curve"}, None
    missing = sorted(required - set(common))
    evidence = {}
    if missing:
        try:
            from ._dc_edges import async_edge_evidence

            evidence = await async_edge_evidence(coord, day, reading.stats)
        except Exception:
            # Port history is optional. Its absence cannot disprove a whole hour.
            _LOGGER.warning("Inverter edge evidence unavailable for %s", iso)
        timing, _ = issue_timing(coord, snap, day, additional_curves=(positive,))
        if timing is IssueTiming.LATE or coord._store.dc_review_late(iso) == snap.issued_at:
            return {"status": "late"}, phase_input
    modules = {
        m: _module_report(rows, required, hourly[m], evidence.get(m, {}))
        for m, rows in buckets.items()
    }
    observed_wh = fsum(row["observed_wh"] for row in modules.values())
    if reading.hourly and production_collapsed(sum(baseline.values()), observed_wh):
        return {"status": "production_collapse"}, phase_input
    if any(row["internal_gap"] for row in modules.values()):
        quality = "internal_gap"
    elif reason == "low_coverage":
        quality = "low_coverage"
    elif not missing:
        quality = "complete_hours"
    elif all(row.get("status") == "sleep_consistent" for row in modules.values()):
        quality = "sleep_consistent"
    else:
        quality = "unverified_edges"
    errors = [forecast[h] - measured[h] for h in common]
    report = {
        "status": "available", "quality": quality, "basis": "DC", "date": iso,
        "issued_at": snap.issued_at, "n": len(common), "expected": len(required),
        "missing_hours": missing, "hours": common, "modules": modules,
        "observed_wh": round(observed_wh, 3),
        "paired_wh": round(fsum(measured[h] for h in common), 3),
        "forecast_paired_wh": round(fsum(forecast[h] for h in common), 3),
        "abs_error_wh": fsum(map(abs, errors)),
        "mae_wh": round(fsum(map(abs, errors)) / len(common), 3) if common else None,
        "bias_wh": round(fsum(errors) / len(common), 3) if common else None,
    }
    if quality == "sleep_consistent":
        # Separate estimate, never a synthesized time series or strict score.
        report["estimated_day_wh"] = round(observed_wh, 3)
        report["estimated_day_error_wh"] = round(fsum(forecast.values()) - observed_wh, 3)
    return report, phase_input


def _collapse_verdict(status, reading):
    """Only re-open a collapsed day with positive evidence of recovery."""
    if status == "production_collapse":
        return True
    if status == "available" and reading.hourly:
        return False
    return None


async def nightly(coord, day, reading):
    """Reuse the ordinary Recorder read, keeping forecasts and labels untouched."""
    iso = day.isoformat()
    try:
        raw = coord._store.get_issued(iso)
        if _problem(coord, day, raw):
            return None, None
        zone = time_zone_state(coord, dt_util.utcnow())
        binding = _binding(coord)
        report, buckets = await _build(coord, day, raw, reading)
        if (coord._store.get_issued(iso) is not raw or zone != time_zone_state(coord, dt_util.utcnow())
                or binding != _binding(coord) or _problem(coord, day, raw)):
            return None, None
        status = report["status"]
        if status == "available":
            # Successful revisions replace obsolete estimates, even if a
            # newly proven internal gap reduces the number of usable hours.
            coord._store.record_dc_review(iso, {
                "binding": binding, "zone": zone[0], "report": report, "checksum": digest(report),
            })
        else:
            if status == "late":
                coord._store.record_dc_review_late(iso, raw["issued_at"])
            coord._store.record_dc_review(iso, {
                "binding": binding, "zone": zone[0], "issued_at": raw.get("issued_at"), "status": status,
            })
        return buckets, _collapse_verdict(status, reading)
    except Exception:
        _LOGGER.exception("DC interval review failed for %s", iso)
        return None, None


async def historical(coord, day: date):
    """Single-day, read-only re-evaluation. Never refresh the live learner rings."""
    iso = day.isoformat()
    if day >= dt_util.now().date():
        return {"status": "day_not_closed"}
    raw = coord._store.get_issued(iso)
    if reason := _problem(coord, day, raw):
        return {"status": reason}
    site = coord._site
    zone = time_zone_state(coord, dt_util.utcnow())
    reading = await _actuals.read_dc_day(coord.hass, site, day)
    report, buckets = await _build(coord, day, raw, reading)
    if (coord._site is not site or raw is not coord._store.get_issued(iso)
            or zone != time_zone_state(coord, dt_util.utcnow()) or _problem(coord, day, raw)):
        return {"status": "context_changed"}
    if buckets and raw.get("shadow_trial"):
        report["shadow_phases"] = _shadow_trial.phase_review(
            coord, day, buckets, collapse=_collapse_verdict(report["status"], reading),
        )
    return report


_EXCLUSIONS = (
    "late", "unverified", "production_collapse", "dead_channel", "frozen_channel", "implausible_channel",
    "invalid_forecast_curve", "missing_forecast_curve", "missing_weather_evidence",
)


def exclusions(coord):
    """Return only public reason codes tied to the original issue and meters."""
    store = getattr(coord, "_store", None)
    if not getattr(coord, "_scoreboard_enabled", False) or not hasattr(store, "dc_reviews"):
        return {}
    result = {}
    for iso, row in store.dc_reviews().items():
        raw = store.get_issued(iso)
        if (not raw or not isinstance(row, dict) or row.get("zone") != coord.hass.config.time_zone
                or row.get("binding") != _binding(coord) or conflicting_meters(coord._site)):
            continue
        issued = raw.get("issued_at")
        if issued and (store.dc_review_late(iso) == issued or store.confirmed_late_issued(iso) == issued):
            result[iso] = "late"
        elif row.get("issued_at") == issued and row.get("status") in _EXCLUSIONS:
            result[iso] = row["status"]
    return result


def recent(coord):
    """Only show retained evidence from this entry, source set and issue."""
    store = getattr(coord, "_store", None)
    if not getattr(coord, "_scoreboard_enabled", False) or not hasattr(store, "dc_reviews"):
        return {}
    result = {}
    for iso, row in sorted(store.dc_reviews().items()):
        try:
            raw = store.get_issued(iso)
            report = row["report"]
            if (raw and report["date"] == iso and report["issued_at"] == raw.get("issued_at")
                    and row["zone"] == coord.hass.config.time_zone and row["binding"] == _binding(coord)
                    and row["checksum"] == digest(report) and not store.confirmed_late_issued(iso)
                    and store.dc_review_late(iso) != raw.get("issued_at")
                    and not conflicting_meters(coord._site)):
                result[iso] = report
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
    return result


def summary(coord):
    rows = recent(coord)
    if not rows:
        return None
    n = sum(row["n"] for row in rows.values())
    return {
        "basis": "DC", "first": min(rows), "latest": max(rows),
        "latest_quality": rows[max(rows)]["quality"], "n": n,
        "expected": sum(row["expected"] for row in rows.values()),
        "mae_wh": round(fsum(row["abs_error_wh"] for row in rows.values()) / n, 3) if n else None,
    }
