"""Weather, learning, scoreboard and curve stability diagnostics."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfTime,
)

from ._forecast_access import current_forecast
from ._sensor_base import _DiagnosticSensor
from .const import (
    DATA_KEY_BIAS_CELLS,
    DATA_KEY_CURVE_AUDIT,
    DATA_KEY_DRIFT_MAE,
    DATA_KEY_INTRADAY_SCALAR,
    DATA_KEY_LEARNER_STATUS,
    DATA_KEY_SCOREBOARD,
    LEARNER_LAYER_DAY_AHEAD,
    LEARNER_STATUS_VALUES,
    SENSOR_CURVE_AUDIT,
    SENSOR_DRIFT_BIAS_CORRECTED,
    SENSOR_DRIFT_MAE_CORRECTED,
    SENSOR_FORECAST_DAILY_KWH_MAE,
    SENSOR_FORECAST_HOURLY_MAE,
    SENSOR_INTRADAY_SCALAR,
    SENSOR_LAST_FETCH_AGE,
    SENSOR_SOURCE_STATUS,
    STATUS_CACHED,
    STATUS_FRESH,
    STATUS_PHYSICS_FALLBACK,
    STATUS_UNAVAILABLE,
)

_KEY_STATUS = "status"
_KEY_WEATHER_AGE_S = "weather_age_seconds"

# Sub-keys inside the coordinator's DATA_KEY_SCOREBOARD summary dict (the shape
# core.scoreboard.scoreboard_summary emits; see that module's docstring). Read
# defensively — the scoreboard is optional/disable-able and the coordinator may
# not have populated it yet (validate-and-clamp: a missing field -> None).
_SB_ENGINE_DAILY_MAE = "engine_daily_kwh_mae"
_SB_ENGINE_HOURLY_MAE = "engine_hourly_mae"


class LastFetchAgeSensor(_DiagnosticSensor):
    """Minutes since the last good Open-Meteo payload (weather-image age)."""

    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_LAST_FETCH_AGE)

    @property
    def native_value(self) -> float | None:
        # Prefer the coordinator's LIVE age so this always-available diagnostic
        # keeps climbing during an outage instead of freezing at the last
        # computed value (SPEC §13). Fall back to the frozen snapshot only if the
        # live property is unavailable.
        age_s = getattr(self.coordinator, "weather_age_seconds_live", None)
        if age_s is None:
            data = self.coordinator.data or {}
            age_s = data.get(_KEY_WEATHER_AGE_S)
        return None if age_s is None else round(float(age_s) / 60.0, 1)


class SourceStatusSensor(_DiagnosticSensor):
    """Current rung of the degradation ladder (fresh/cached/physics/unavail)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        STATUS_FRESH,
        STATUS_CACHED,
        STATUS_PHYSICS_FALLBACK,
        STATUS_UNAVAILABLE,
    ]

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_SOURCE_STATUS)

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data or {}
        if not self.coordinator.last_update_success:
            # No fresh/cached/physics curve was issued this cycle.
            return STATUS_UNAVAILABLE
        return data.get(_KEY_STATUS)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = current_forecast(self.coordinator)
        readiness = data.get("quantile_readiness")
        return {"quantile_readiness": readiness} if isinstance(readiness, dict) else {}


# ---------------------------------------------------------------------------
# Learning-layer diagnostics (v0.2.0 + v0.3.0, SPEC §9/§14.7)
# ---------------------------------------------------------------------------


class IntradayScalarSensor(_DiagnosticSensor):
    """The FAST learner's currently applied intraday clear-sky-index scalar.

    Unitless multiplier in [INTRADAY_SCALAR_MIN, MAX]; 1.0 == no correction.
    Transient (re-inits to 1.0 on restart, never persisted — SPEC §9.4), so it is
    read straight from the coordinator's live ``self.data`` snapshot. Stays
    available even during a degraded forecast so the operator can see the
    learner is neutralised.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_INTRADAY_SCALAR)

    @property
    def native_value(self) -> float | None:
        data = current_forecast(self.coordinator)
        value = data.get(DATA_KEY_INTRADAY_SCALAR)
        return None if value is None else round(float(value), 3)


class DriftMaeCorrectedSensor(_DiagnosticSensor):
    """Rolling 7-day daylight MAE of the CORRECTED (served) curve (SPEC §9.8).

    The drift monitor's headline number: mean absolute error of the learner-
    corrected forecast against measured production over the trailing
    DRIFT_WINDOW_DAYS. Wh unit. The paired raw-physics and baseline MAE ride
    along as attributes so the operator can see at a glance whether the
    learners are winning (corrected < raw) or losing (which auto-disables the
    layer after DRIFT_LOSS_STREAK_DAYS).
    """

    # No device_class: an MAE is not an energy quantity, and ENERGY +
    # MEASUREMENT is an invalid combination HA rejects at entity-add time
    # (energy needs total/total_increasing). Keep the Wh unit + measurement
    # state class like the other error-metric sensors.
    _attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_DRIFT_MAE_CORRECTED)

    def _mae(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        mae = data.get(DATA_KEY_DRIFT_MAE)
        return mae if isinstance(mae, dict) else {}

    @property
    def native_value(self) -> float | None:
        value = self._mae().get("corrected")
        return None if value is None else round(float(value), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        mae = self._mae()

        def _r(key: str) -> float | None:
            v = mae.get(key)
            return None if v is None else round(float(v), 1)

        return {
            "raw_mae": _r("raw"),
            "corrected_mae": _r("corrected"),
            "baseline_mae": _r("baseline"),
        }


class DriftBiasCorrectedSensor(_DiagnosticSensor):
    """Rolling signed daily-energy bias of the corrected forecast.

    Positive means overforecast, negative means underforecast. It deliberately
    complements rather than replaces MAE: opposite hourly errors can cancel in
    the bias, while MAE continues to report their magnitude.
    """

    _attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_DRIFT_BIAS_CORRECTED)

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data or {}
        metrics = data.get(DATA_KEY_DRIFT_MAE)
        if not isinstance(metrics, dict):
            return None
        value = metrics.get("corrected_bias")
        return None if value is None else round(float(value), 1)


class LearnerStatusSensor(_DiagnosticSensor):
    """Per-layer learner status ENUM (active / off / disabled_by_drift / frozen).

    One instance per learner layer (fast intraday, slow shademap, day-ahead
    bias). Reads ``self.data[DATA_KEY_LEARNER_STATUS][<layer>]`` — a string the
    coordinator sets from the resolved kill switch + drift-disable flag +
    collapse freeze (SPEC §14.7). Unknown/missing values report ``None`` (unknown)
    rather than inventing a status. Always available so the operator can always
    see why a layer is or is not correcting.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(LEARNER_STATUS_VALUES)

    def __init__(self, coordinator: Any, key: str, layer: str) -> None:
        super().__init__(coordinator, key)
        self._layer = layer

    @property
    def native_value(self) -> str | None:
        data = current_forecast(self.coordinator)
        status_map = data.get(DATA_KEY_LEARNER_STATUS)
        if not isinstance(status_map, dict):
            return None
        value = status_map.get(self._layer)
        # Only advertise values we declared as ENUM options; anything else is
        # treated as unknown so HA does not log an invalid-enum-state warning.
        if value in LEARNER_STATUS_VALUES:
            return value
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose the learned day-ahead RLS bias cells (v0.19).

        Only the day-ahead layer carries them: the currently-applied
        multiplier per (cloud_class, solar day_part) plus the raw ``theta`` and
        trained-day count ``n``, so the operator can see the bias the forecast
        is using (and spot a mis-trained cell like the midday one) directly in
        the UI instead of only in a diagnostics download. With NO learned cells
        the attributes stay present as ``bias_cells: {}`` / ``cells_n: 0``
        (v0.19.2): a deliberately reset or cold-starting learner must be
        distinguishable from a broken attribute pipeline — a vanishing
        attribute looked identical to a bug. The other layers add no
        attributes.
        """
        if self._layer != LEARNER_LAYER_DAY_AHEAD:
            return None
        data = self.coordinator.data or {}
        cells = data.get(DATA_KEY_BIAS_CELLS)
        if not isinstance(cells, dict):
            cells = {}
        if not self.coordinator.last_update_success:
            cells = {key: {**cell, "applied": None} for key, cell in cells.items() if isinstance(cell, dict)}
        return {"bias_cells": cells, "cells_n": len(cells)}


# ---------------------------------------------------------------------------
# v0.4 skill-scoreboard diagnostics (SPEC §15.5 — the kill-gate metrics)
# ---------------------------------------------------------------------------


class _ScoreboardSensor(_DiagnosticSensor):
    """Base for the always-available scoreboard metric sensors.

    Reads the coordinator's ``DATA_KEY_SCOREBOARD`` summary dict (the shape
    ``core.scoreboard.scoreboard_summary`` emits). All fields are read
    defensively: the scoreboard is optional and disable-able, and the
    coordinator may not have populated it yet, so a missing summary or field
    yields ``None`` (never a fabricated zero — SPEC §15.2).
    """

    def _summary(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        sb = data.get(DATA_KEY_SCOREBOARD)
        return sb if isinstance(sb, dict) else {}


class EngineDailyKwhMaeSensor(_ScoreboardSensor):
    """Engine daily-kWh MAE over the rolling window (SPEC §15.1 primary metric).

    The engine forecast AS ISSUED for each scored day, mean absolute daily-kWh
    error vs. the measured site energy. kWh unit; no device_class (an MAE is not
    a cumulative energy quantity). ``None`` until the window has a scored day.
    Attributes describe the scored window and the last checked target day.
    """

    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT

    _unrecorded_attributes = frozenset({"last_checked_day", "ac_daily", "dc_observed_hours", "dc_operating_window"})

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_FORECAST_DAILY_KWH_MAE)

    @property
    def native_value(self) -> float | None:
        value = self._summary().get(_SB_ENGINE_DAILY_MAE)
        return None if value is None else round(float(value), 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        sb = self._summary()
        return {
            **sb.get("dc_freshness", {}).get("daily", {}),
            "window_days": sb.get("window_days"),
            **{k: sb[k] for k in ("basis", "oldest_scored_date", "ac_daily", "dc_observed_hours",
                                  "dc_operating_window") if k in sb},
            "scored_days": sb.get("scored_days"),
            "newest_scored_date": sb.get("newest_scored_date"),
            "last_checked_day": sb.get("last_checked_day"),
        }


class EngineHourlyMaeSensor(_ScoreboardSensor):
    """Engine hourly MAE over the window (SPEC §15.1 second metric).

    Mean per-daylight-hour Wh error of the issued corrected curve vs. measured.
    Wh unit; ``None`` until at least one day in the window has an hourly MAE.
    """

    _attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_FORECAST_HOURLY_MAE)

    @property
    def native_value(self) -> float | None:
        value = self._summary().get(_SB_ENGINE_HOURLY_MAE)
        return None if value is None else round(float(value), 1)


    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._summary().get("dc_freshness", {}).get("hourly", {})


class CurveAuditSensor(_DiagnosticSensor):
    """Published-headline stability audit (SPEC §14.4), compact and recorded.

    State: today's count of significant (> HEADLINE_REVISION_THRESHOLD_KWH)
    revisions of the three published AC day headlines (``energy_*_kwh_ac``),
    summed across the day offsets — the planner-facing stability number a
    consumer audit needs, without recorder access to the bulky (excluded)
    curve attributes. The compact day-scalar block (per-day wh_period /
    wh_period_ac sums on both bases, the published AC state, the effective
    site eta with its source) plus yesterday's counters and the last
    revision's provenance ride along as attributes. Always available, None
    before the first payload (no fabricated zero).
    """

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_CURVE_AUDIT)

    def _audit(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        audit = data.get(DATA_KEY_CURVE_AUDIT)
        return audit if isinstance(audit, dict) else {}

    @property
    def native_value(self) -> int | None:
        revisions = self._audit().get("revisions_today")
        if not isinstance(revisions, dict):
            return None
        return sum(v for v in revisions.values() if isinstance(v, int))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self._audit())
