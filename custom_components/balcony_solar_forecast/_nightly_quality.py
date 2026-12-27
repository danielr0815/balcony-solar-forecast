"""Read-only decisions about learning provenance, geometry, collapse and drift."""

from __future__ import annotations

from datetime import date

from ._glue_util import (
    _filter_hourly_to_local_day,
    _is_on_local_day,
    daily_dc_wh,
    issue_time_zone_matches,
)
from ._nightly_measurements import (
    actuals_match_metering,
    expected_production_hours,
    has_daylight_weather_gap,
    has_fractional_utc_day_boundary,
    metered_local_day_wh,
    metered_modeled_hourly,
)
from .core import (
    IssuedSnapshot,
    drift,
)
from .core import shademap as shademap_mod
from .core.measurement_quality import production_collapsed
from .core.provenance import MODEL_CONTRACT, digest


def learning_basis_digest(coord, *, frozen: bool = False, physics_only: bool = False) -> str:
    """Identify the DC correction policy independently of evolving fitted values."""
    config = coord._learner_config
    drift = coord._drift_state
    return digest({
        "slow": config.slow_enabled and not drift.slow_disabled and not frozen and not physics_only,
        "day_ahead": config.day_ahead_enabled and not drift.day_ahead_disabled
        and not drift.fast_disabled and not frozen and not physics_only,
        "intraday": config.fast_enabled and not physics_only,
        "physics_only": physics_only,
    })


def _issued_matches_learning_basis(coord, issued: dict) -> bool:
    """Check whether an archived curve can update the current learners."""
    # Check the stored evidence before the display parser drops malformed
    # values. Only genuinely absent identities get legacy treatment.
    provenance = issued.get("provenance", {})
    if not isinstance(provenance, dict) or provenance.get("model_contract", MODEL_CONTRACT) != MODEL_CONTRACT:
        return False
    if "learning_basis_sha256" in provenance and provenance["learning_basis_sha256"] != learning_basis_digest(coord):
        return False
    if "config_sha256" not in provenance:
        # After an observed change legacy curves cannot be attributed to the
        # new configuration. New archives carry the configuration hash.
        return not coord._store.has_changed_config_fingerprint()
    # Learner-state and weather hashes normally evolve after issuance.
    return provenance["config_sha256"] == digest(coord._config_fingerprint())


def day_is_measured_clear(
    coord,
    iso: str,
    snap: IssuedSnapshot,
    hourly_actuals: dict[str, dict[str, float]],
) -> bool:
    """Measured-side clearness gate for shademap training (SPEC §9.1).

    The candidate day's measured site energy must be at least
    SHADEMAP_MEASURED_CLEAR_MIN_FRAC of the modeled RAW forecast; otherwise
    the forecast over-predicted clearness (overcast reality) and training
    would write weather error into the geometry. The modeled reference is the
    gated RAW hourly total (what the engine issued), sliced to the day and
    RESTRICTED to the metered planes (:func:`metered_modeled_hourly`) — an
    unmetered plane would otherwise read as a permanent under-production and
    reject every clear day. Returns False when the restriction is impossible
    (no metered plane / legacy snapshot without the per-plane breakdown):
    an unverifiable day trains nothing.
    """
    modeled_hourly = _filter_hourly_to_local_day(
        snap.raw_hourly_wh or snap.corrected_hourly_wh, iso
    )
    metered_hourly = metered_modeled_hourly(
        coord, snap, modeled_hourly, layer="raw"
    )
    if metered_hourly is None:
        return False
    modeled = sum(metered_hourly.values())
    measured = 0.0
    metered = {plane.name for plane in coord._site.planes if plane.actual_entity}
    for channel in metered:
        for hkey, wh in hourly_actuals.get(channel, {}).items():
            if modeled <= 0.0:
                # A physically dark RAW forecast can still carry ungated beam
                # evidence. Require its hour to have a positive real DC label.
                plane = snap.per_plane.get(channel)
                if hkey not in modeled_hourly or plane is None or plane.beam_wh.get(hkey, 0.0) <= 0.0:
                    continue
            if _is_on_local_day(hkey, iso):
                measured += float(wh)
    return shademap_mod.day_energy_supports_geometry(modeled, measured)


def is_collapse_day(
    coord, iso: str, issued: dict | None, actuals: dict | None
) -> bool:
    """Total-dropout day: measured << forecast (snow / channel loss).

    True when the modeled day is non-trivial (> COLLAPSE_FORECAST_MIN_WH)
    yet the measured site energy is below COLLAPSE_MEASURED_MAX_FRAC of it
    (SPEC §9.8). The modeled total is sliced to the training LOCAL day so an
    old 4-day snapshot cannot inflate the threshold (FIX-2). Absent either
    side, not a collapse (can't tell).
    """
    if not issued or not actuals or not actuals_match_metering(coord, iso):
        return False
    if not issue_time_zone_matches(coord, issued.get("issue_time_zone")):
        return False
    snap = IssuedSnapshot.from_dict(issued)
    day = date.fromisoformat(iso)
    fractional_day = has_fractional_utc_day_boundary(day)
    if not fractional_day and has_daylight_weather_gap(coord, snap, day):
        return False
    raw_hourly = _filter_hourly_to_local_day(
        snap.raw_hourly_wh or snap.corrected_hourly_wh, iso
    )
    metered_hourly = metered_modeled_hourly(
        coord, snap, raw_hourly, layer="raw"
    )
    if metered_hourly is None:
        return False
    if snap.complete_weather_hours is not None:
        hourly_actuals = coord._store_hourly_actuals(iso) or {}
        measured_hourly = coord._site_measured_hourly(iso, hourly_actuals) or {}
        expected = expected_production_hours(coord, day, metered_hourly, hourly_actuals)
        if not expected.issubset(measured_hourly.keys() & metered_hourly.keys()):
            return False
    forecast_wh = sum(metered_hourly.values())
    if fractional_day:
        if not coord._store.has_verified_local_day_edges(iso):
            return False
        forecast_wh = metered_local_day_wh(coord, issued, snap, iso, layer="raw")
        if forecast_wh is None:
            return False
    measured_wh = daily_dc_wh(actuals)
    if measured_wh is None:
        return False
    return production_collapsed(forecast_wh, measured_wh)


def _evaluate_drift_day(
    coord, iso: str, issued: dict, snap: IssuedSnapshot, day: date, measured_wh: float,
) -> drift.DriftDecision | None:
    """Align the local DC curves and establish hourly and whole-day eligibility."""
    # Slice both curves to the training LOCAL day (FIX-2): an old 4-day
    # snapshot would otherwise blow the MAE up to ~4x the true one-day error.
    raw_hourly = _filter_hourly_to_local_day(
        snap.raw_hourly_wh or snap.corrected_hourly_wh, iso)
    corrected_hourly = _filter_hourly_to_local_day(
        snap.corrected_hourly_wh or snap.raw_hourly_wh, iso)
    raw_hourly = metered_modeled_hourly(
        coord, snap, raw_hourly, layer="raw"
    )
    corrected_hourly = metered_modeled_hourly(
        coord, snap, corrected_hourly, layer="corrected"
    )
    if raw_hourly is None or corrected_hourly is None:
        return None
    raw_total = sum(raw_hourly.values())
    corrected_total = sum(corrected_hourly.values())
    if raw_total <= 0.0 and corrected_total <= 0.0 and measured_wh <= 0.0:
        return None
    # Slow-only curve (shademap ∘ physics, no day-ahead) sliced the SAME way.
    # Empty on a legacy snapshot / slow-inactive day / failed compute: slow-only
    # cannot be judged independently; only day-ahead-vs-raw remains attributable.
    slow_site_hourly = _filter_hourly_to_local_day(
        snap.slow_only_hourly_wh, iso
    )
    slow_hourly = (
        metered_modeled_hourly(
            coord, snap, slow_site_hourly, layer="slow"
        )
        if slow_site_hourly
        else None
    )
    has_slow = bool(slow_hourly)
    slow_total = sum(slow_hourly.values()) if slow_hourly else raw_total
    fractional_day = has_fractional_utc_day_boundary(day)

    hourly_actuals = coord._store_hourly_actuals(iso)
    measured_hourly = coord._site_measured_hourly(iso, hourly_actuals)
    if hourly_actuals and not measured_hourly:
        # Hourly data exists but has no complete cross-channel hour. This is
        # not a legacy daily-only store and must not silently downgrade to a
        # coarser metric that can hide the recorder gap.
        return None

    slow_curve = slow_hourly or raw_hourly
    if measured_hourly:
        errors = drift.daylight_errors(snap, measured_hourly, raw_hourly, corrected_hourly, slow_curve)
        if errors is None:
            return None
    else:
        # A legacy daily-only label cannot be restricted to covered hours.
        if (snap.complete_weather_hours is not None
                or fractional_day or has_daylight_weather_gap(coord, snap, day)):
            return None
        errors = drift.DriftErrors(
            abs(raw_total - measured_wh), abs(corrected_total - measured_wh), abs(slow_total - measured_wh)
        )

    entry = {
        "raw": round(errors.raw, 2),
        "corrected": round(errors.corrected, 2),
        "baseline": round(errors.raw, 2),
        "hourly_basis": 1.0 if measured_hourly else 0.0,
    }
    whole_day = (
        snap.weather_day_complete is True and coord._store.has_verified_local_day_edges(iso)
        if fractional_day else not has_daylight_weather_gap(coord, snap, day)
    )
    if whole_day and snap.complete_weather_hours is not None:
        expected = expected_production_hours(coord, day, corrected_hourly, hourly_actuals or {})
        whole_day = expected.issubset(
            (measured_hourly or {}).keys() & raw_hourly.keys() & corrected_hourly.keys() & slow_curve.keys()
        ) and all(snap.weather_hour_usable(hour) for hour in expected)
    if whole_day:
        daily_raw = metered_local_day_wh(coord, issued, snap, iso, layer="raw") if fractional_day else raw_total
        daily_corrected = (
            metered_local_day_wh(coord, issued, snap, iso, layer="corrected")
            if fractional_day else corrected_total
        )
        if daily_raw is not None and daily_corrected is not None:
            entry.update(
                raw_daily_abs=round(abs(daily_raw - measured_wh), 2),
                corrected_daily_abs=round(abs(daily_corrected - measured_wh), 2),
                corrected_daily_bias=round(daily_corrected - measured_wh, 2),
            )
    # Record the slow-only leg's MAE only when the snapshot carried a slow-only
    # curve (keep the dict shape stable on legacy/slow-inactive days).
    if has_slow:
        entry["slow"] = round(errors.slow, 2)
    day_ahead_on = (
        coord._learner_config.day_ahead_enabled
        and not coord._drift_state.day_ahead_disabled
        and not coord._drift_state.fast_disabled
    )
    slow_on = coord._learner_config.slow_enabled and not coord._drift_state.slow_disabled
    return drift.evaluate_day(
        coord._drift_state, iso, entry, errors, whole_day=whole_day, has_slow=has_slow,
        day_ahead_on=day_ahead_on, slow_on=slow_on,
    )
