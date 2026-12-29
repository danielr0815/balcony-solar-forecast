"""Independent, matched DC hours and observed edge energy (SPEC §15.2).

No value produced here enters a training label, a strict DayScore or an
inverter calibration. A missing bucket never implies a power reading of zero.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from math import fsum, isfinite

from homeassistant.util import dt as dt_util

from . import _actuals, _nightly, _shadow_trial
from ._generation import time_zone_state
from ._glue_util import _parse_aware_issue_stamp
from ._meter_bindings import conflicting_meters, dc_bindings, meter_id
from ._scoreboard_glue import (
    IssueTiming,
    _has_publication_veto,
    issue_timing,
    publication_timing,
)
from .const import (
    CHANNEL_PLAUSIBILITY_MAX_WP_FRAC,
    CLOUD_CLASSES,
    HOURLY_ACTUALS_RING_DAYS,
)
from .core import IssuedSnapshot
from .core.dc_operating_window import window_day, window_summary
from .core.learning_inputs import issued_plane_names
from .core.measurement_quality import dc_power, production_collapsed
from .core.provenance import dc_bindings_digest, digest
from .core.scoreboard import normalized_hourly_error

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


def _weather_errors(coord, snap, common, measured, baseline, forecast):
    """Compare layers on identical ports and hours, never infer missing classes."""
    if not snap.slow_only_hourly_wh:
        return {}
    slow = _nightly.metered_modeled_hourly(coord, snap, snap.slow_only_hourly_wh, layer="slow")
    if not slow:
        return {}
    curves = {"raw": baseline, "slow": slow, "corrected": forecast}
    result = {}
    for weather in CLOUD_CLASSES:
        hours = [h for h in common if h in baseline and h in slow and snap.cloud_class_by_hour.get(h) == weather]
        if hours:
            result[weather] = {
                "n": len(hours),
                **{f"{name}_mae_wh": round(fsum(abs(curve[h] - measured[h]) for h in hours) / len(hours), 3)
                   for name, curve in curves.items()},
            }
    return result


def _capacity_basis(coord):
    """The denominator belongs to exactly the DC planes contributing measurements."""
    metered = dc_bindings(coord._site)
    ratings = [p.wp for p in coord._site.planes if p.name in metered]
    if not ratings or any(type(wp) not in (float, int) or not isfinite(wp) or wp <= 0 for wp in ratings):
        return None
    return _binding(coord), digest(coord._config_fingerprint()), fsum(ratings)


def _issued_capacity(raw, basis):
    if not basis:
        return None
    binding, fingerprint, wp = basis
    provenance = raw.get("provenance")
    if (raw.get("dc_source") == binding and isinstance(provenance, dict)
            and provenance.get("config_sha256") == fingerprint):
        return wp
    return None


def _forecast_problem(day, raw, snap):
    hours = _nightly._local_day_hour_keys(day)
    curve = raw.get("corrected_hourly_wh")
    if (not isinstance(curve, dict) or not curve.keys() >= hours
            or any(type(curve[h]) not in (int, float) or dc_power(curve[h]) is None for h in hours)):
        return "invalid_forecast_curve"
    if (snap.weather_day_complete is not True or set(snap.complete_weather_hours or ()) != hours
            or any(not snap.weather_hour_usable(h) for h in hours)):
        return "missing_weather_evidence"
    return None


def _metered_curves(coord, snap):
    forecast = _nightly.metered_modeled_hourly(coord, snap, snap.corrected_hourly_wh, layer="corrected")
    baseline = _nightly.metered_modeled_hourly(coord, snap, snap.raw_hourly_wh, layer="raw")
    return (forecast, baseline) if forecast and baseline else None


async def _build(coord, day, raw, reading):
    iso = day.isoformat()
    snap = IssuedSnapshot.from_dict(raw)
    if problem := _forecast_problem(day, raw, snap):
        return {"status": problem}, None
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
    if not (curves := _metered_curves(coord, snap)):
        return {"status": "missing_forecast_curve"}, None
    forecast, baseline = curves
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
    if not reading.hourly and _retained_exclusions(coord).get(iso) == "production_collapse":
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
    # The daily coverage gate can still pass after Recorder has expired
    # every productive interval. Partial hours contribute to observed_wh
    # too, even if they never belonged to the matched hourly comparison.
    if (reading.hourly and production_collapsed(sum(baseline.values()), observed_wh)
            and not _lost_history(coord, iso, phase_input)):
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
        "first_positive_interval": min(positive, default=None),
        # A positive complete hour on just one port establishes a production
        # hour even when twilight geometry and the forecast both say zero.
        "positive_meter_hours": sorted({h for rows in hourly.values() for h, wh in rows.items() if wh > 0}),
        "observed_wh": round(observed_wh, 3),
        "paired_wh": round(fsum(measured[h] for h in common), 3),
        "forecast_paired_wh": round(fsum(forecast[h] for h in common), 3),
        "abs_error_wh": fsum(map(abs, errors)),
        "mae_wh": round(fsum(map(abs, errors)) / len(common), 3) if common else None,
        "bias_wh": round(fsum(errors) / len(common), 3) if common else None,
    }
    if comparison := _weather_errors(coord, snap, common, measured, baseline, forecast):
        report["correction_by_weather"] = comparison
    if errors and (wp := _issued_capacity(raw, _capacity_basis(coord))) is not None:
        squared = fsum(error * error for error in errors)
        if (pct := normalized_hourly_error(squared, len(errors), wp)) is not None:
            report.update(squared_error_wh2=squared, nrmse_pct=pct, nrmse_n=len(errors), nrmse_wp=wp)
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


async def read_revision(coord, day):
    """Retry eligible comparisons without touching Recorder training labels."""
    try:
        raw = coord._store.get_issued(day.isoformat())
        if _problem(coord, day, raw) or raw.get("weather_day_complete") is not True:
            return None
        reading = await _actuals.read_dc_day(coord.hass, coord._site, day)
        if reading and any(reading.stats.values()):
            return reading
    except Exception:
        _LOGGER.warning("DC revision unavailable for %s", day, exc_info=True)
    return None


def _interval_masks(report, buckets):
    """Only gapped ports need a bitmap. Bit zero denotes their first valid sample."""
    masks = {}
    for module, row in report["modules"].items():
        if not row["internal_gap"] or not row.get("first_interval"):
            continue
        first = datetime.fromisoformat(row["first_interval"])
        mask = 0
        for hour, samples in buckets[module].items():
            for minute, sample in samples.items():
                if sample is not None:
                    offset = (hour + timedelta(minutes=minute) - first) // timedelta(minutes=5)
                    mask |= 1 << offset
        masks[module] = format(mask, "x")
    return masks


def _lost_history(coord, iso, buckets):
    """Check all previously observed intervals, including both partial edges."""
    previous = recent(coord).get(iso)
    if not previous:
        return False
    saved = coord._store.dc_reviews().get(iso) or {}
    masks = saved.get("interval_masks")
    if (not isinstance(masks, dict)
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in masks.items())
            or saved.get("mask_checksum") != digest([saved.get("checksum"), masks])):
        masks = {}
    step = timedelta(minutes=5)
    missing = False
    for module, row in previous["modules"].items():
        if not row.get("samples") or not row.get("first_interval") or not row.get("last_interval"):
            continue
        first = datetime.fromisoformat(row["first_interval"])
        last = datetime.fromisoformat(row["last_interval"])
        width = (last - first) // step + 1
        mask = masks.get(module, "")
        known = None
        if mask and len(mask) == (width + 3) // 4 and all(ch in "0123456789abcdef" for ch in mask):
            bits = int(mask, 16)
            if bits & 1 and bits.bit_length() == width and bits.bit_count() == row["samples"]:
                known = bits
        seen = 0
        for hour, samples in (buckets or {}).get(module, {}).items():
            for minute, sample in samples.items():
                stamp = hour + timedelta(minutes=minute)
                if not first <= stamp <= last:
                    continue
                offset = (stamp - first) // step
                if known is not None and not (known & (1 << offset)):
                    continue
                # A duplicate or invalid sample contradicts the old evidence.
                # A numeric zero, by contrast, counts as fully observed.
                if sample is None:
                    if (not row["internal_gap"] or known is not None or stamp in (first, last)
                            or hour.isoformat() in previous["hours"]):
                        return False
                    continue
                seen += 1
        # A legacy gapped report cannot identify all prior positions. A
        # full reread of its recorded span resolves even that uncertainty.
        required = width if row["internal_gap"] and known is None else row["samples"]
        missing |= seen < required
    return missing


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
        if (status in ("available", "dead_channel")
                and _lost_history(coord, iso, buckets)):
            # The phase comparison has its own interval-level retention rule.
            return buckets, None
        if status == "available":
            # Successful revisions replace obsolete estimates, even if a
            # newly proven internal gap reduces the number of usable hours.
            saved = {"binding": binding, "zone": zone[0], "report": report, "checksum": digest(report)}
            if masks := _interval_masks(report, buckets):
                saved["interval_masks"] = masks
                saved["mask_checksum"] = digest([saved["checksum"], masks])
            coord._store.record_dc_review(iso, saved)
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


def _retained_exclusions(coord):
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


def _closed_issues(coord, yesterday, window_days):
    for offset in reversed(range(window_days)):
        day = yesterday - timedelta(days=offset)
        if raw := coord._store.get_issued(day.isoformat()):
            yield day, raw


def exclusions(coord):
    """A missing legacy binding prevents the review itself, leaving no stored row."""
    result = _retained_exclusions(coord)
    if getattr(coord, "_scoreboard_enabled", False) and hasattr(getattr(coord, "_store", None), "dc_reviews"):
        yesterday = dt_util.now().date() - timedelta(days=1)
        for day, raw in _closed_issues(coord, yesterday, HOURLY_ACTUALS_RING_DAYS):
            if "dc_source" not in raw and _problem(coord, day, raw) == "unverified_binding":
                result[day.isoformat()] = "unverified_binding"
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


def _normalized_summary(coord, rows):
    """Combine unrounded squared errors, never averages of daily percentages."""
    candidates = [row for row in rows.values() if "squared_error_wh2" in row]
    if not candidates or not (basis := _capacity_basis(coord)):
        return {}
    wp = basis[2]
    compatible = [
        row for row in candidates
        if row.get("nrmse_wp") == wp and row.get("nrmse_n") == row["n"]
        and _issued_capacity(coord._store.get_issued(row["date"]), basis) == wp
    ]
    n = sum(row["n"] for row in compatible)
    squared = fsum(row["squared_error_wh2"] for row in compatible)
    pct = normalized_hourly_error(squared, n, wp)
    return {} if pct is None else {"nrmse_pct": pct, "nrmse_n": n, "nrmse_wp": wp}


def summary(coord, rows=None):
    if rows is None:
        rows = recent(coord)
    if not rows:
        return None
    n = sum(row["n"] for row in rows.values())
    return {
        "basis": "DC", "first": min(rows), "latest": max(rows),
        "latest_quality": rows[max(rows)]["quality"], "n": n,
        **_normalized_summary(coord, rows),
        "expected": sum(row["expected"] for row in rows.values()),
        "mae_wh": round(fsum(row["abs_error_wh"] for row in rows.values()) / n, 3) if n else None,
    }


def _operating_curve_problem(coord, day, raw, snap):
    """Validate the actual operands before reducing a partially metered site."""
    baseline = raw.get("raw_hourly_wh")
    if not baseline:
        return "missing_forecast_curve"
    if (not isinstance(baseline, dict) or not _nightly._local_day_hour_keys(day).issubset(baseline)
            or any(type(wh) not in (int, float) or dc_power(wh) is None for wh in baseline.values())):
        return "invalid_forecast_curve"
    metered = dc_bindings(coord._site).keys()
    if metered != issued_plane_names(snap):
        # The snapshot loader omits damaged entries. Check the original
        # curves so a bad port cannot disappear or cancel a sibling's error.
        planes = raw.get("per_plane")
        for name in metered:
            plane = planes.get(name) if isinstance(planes, dict) else None
            for layer, total in (("raw_wh", baseline), ("corrected_wh", raw["corrected_hourly_wh"])):
                curve = plane.get(layer) if isinstance(plane, dict) else None
                if not isinstance(curve, dict) or not curve or any(wh > 0 and h not in curve for h, wh in total.items()):
                    return "missing_forecast_curve"
                if any(type(wh) not in (int, float) or dc_power(wh) is None for wh in curve.values()):
                    return "invalid_forecast_curve"
    return None


def _review_interval(day, value):
    """Only a real five-minute boundary of this local day can prove timing."""
    stamp = _parse_aware_issue_stamp(value) if isinstance(value, str) else None
    if (stamp is None or stamp.minute % 5 or stamp.second or stamp.microsecond
            or dt_util.as_local(stamp).date() != day):
        return None
    return stamp


def _operating_timing(coord, day, snap, report):
    """Retain the same five-minute publication guard even if computed_at changes."""
    first = report.get("first_positive_interval")
    if first is not None:
        if _review_interval(day, first) is None:
            return IssueTiming.UNVERIFIED
        return issue_timing(coord, snap, day, additional_curves=({first: 1.0},))[0]
    timing, ready = issue_timing(coord, snap, day)
    if timing is not IssueTiming.ELIGIBLE:
        return timing
    if "first_positive_interval" in report:
        if report["observed_wh"] > 0 or report.get("positive_meter_hours"):
            return IssueTiming.UNVERIFIED
        return timing

    # A legacy review proves its own publication was timely, not that a
    # later computation preceded production in an incomplete leading hour.
    confirmed = _parse_aware_issue_stamp(report["issued_at"])
    if confirmed is None or ready is None or report["issued_at"] != snap.issued_at:
        return IssueTiming.UNVERIFIED
    if ready <= confirmed:
        return timing
    starts = [_review_interval(day, row.get("first_interval")) for row in report["modules"].values()]
    if not starts or None in starts:
        return IssueTiming.UNVERIFIED
    return publication_timing(ready, possible_production=min(starts))


def _operating_day(coord, day, raw, report, exclusion):
    """Recheck the archived issue against today's context before using its paired sums."""
    def exclude(reason):
        return {"status": "excluded", "exclusion": reason}

    if problem := _problem(coord, day, raw):
        return exclude(problem)
    if exclusion:
        return exclude(exclusion)
    iso = day.isoformat()
    if (_has_publication_veto(coord, iso)
            or (raw.get("issued_at") and coord._store.dc_review_late(iso) == raw["issued_at"])):
        return exclude("late")
    if not report:
        return exclude("missing_review")
    modules = report.get("modules")
    if (not isinstance(modules, dict) or modules.keys() != dc_bindings(coord._site).keys()
            or any(not isinstance(row, dict) for row in modules.values())):
        return exclude("invalid_meters")
    snap = IssuedSnapshot.from_dict(raw)
    if problem := _forecast_problem(day, raw, snap):
        return exclude(problem)
    if problem := _operating_curve_problem(coord, day, raw, snap):
        return exclude(problem)
    if not (curves := _metered_curves(coord, snap)):
        return exclude("missing_forecast_curve")
    forecast, baseline = curves
    timing = _operating_timing(coord, day, snap, report)
    if timing is not IssueTiming.ELIGIBLE:
        return exclude(timing.value)
    # Rebuild the entire denominator in both directions. Older reports
    # cannot prove a measurement-only hour from rounded daily sums.
    required = _nightly.expected_production_hours(coord, day, forecast, {})
    required.update(report.get("positive_meter_hours", ()))
    if (required != set(report["hours"]) | set(report["missing_hours"])
            or not required.issubset(forecast)
            or round(fsum(forecast[h] for h in report["hours"]), 3) != report["forecast_paired_wh"]):
        return exclude("invalid_forecast_curve")
    observed_wh = fsum(row["observed_wh"] for row in modules.values())
    if report["quality"] != "low_coverage" and production_collapsed(sum(baseline.values()), observed_wh):
        return exclude("production_collapse")
    return window_day(report)


def operating_window(coord, rows, yesterday):
    """Bound the read-only view by calendar age, independently of the strict score ring."""
    if not getattr(coord, "_scoreboard_enabled", False) or not hasattr(coord._store, "dc_reviews"):
        return None
    window_days = min(HOURLY_ACTUALS_RING_DAYS, max(1, coord._scoreboard_window_days))
    excluded = _retained_exclusions(coord)
    by_date = {}
    for day, raw in _closed_issues(coord, yesterday, window_days):
        iso = day.isoformat()
        try:
            by_date[iso] = _operating_day(coord, day, raw, rows.get(iso), excluded.get(iso))
        except (ValueError, KeyError, TypeError, OverflowError):
            by_date[iso] = {"status": "excluded", "exclusion": "invalid_review"}
    return {"window_days": window_days, **window_summary(by_date)}
