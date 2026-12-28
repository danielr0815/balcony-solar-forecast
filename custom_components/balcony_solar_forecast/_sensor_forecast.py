"""Served AC forecasts, internal DC forecasts and daily uncertainty bands."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.util import dt as dt_util

from ._forecast_access import current_forecast
from ._sensor_base import BalconyForecastEntity, _DiagnosticSensor
from .const import (
    ATTR_COMPUTED_AT,
    ATTR_WATTS,
    ATTR_WH_PERIOD,
    ATTR_WH_PERIOD_AC,
    ATTR_WH_PERIOD_AC_P10,
    ATTR_WH_PERIOD_AC_P90,
    ATTR_WH_PERIOD_P10,
    ATTR_WH_PERIOD_P50,
    ATTR_WH_PERIOD_P90,
    DATA_KEY_BAND_SOURCE_AC,
    DATA_KEY_BAND_SOURCE_BY_DAY_AC,
    DATA_KEY_ENERGY_TODAY_AC_P10,
    DATA_KEY_QUANTILE_CURVES,
    DATA_KEY_QUANTILE_CURVES_AC,
    FORECAST_RESP_KEY_P10,
    FORECAST_RESP_KEY_P90,
    SENSOR_POWER_NOW,
    SENSOR_POWER_NOW_DC,
    STATUS_PHYSICS_FALLBACK,
)

_KEY_POWER_NOW_W = "power_now_w"
# AC-side (Phase 2): the operator-facing power sensor reads the served-AC key;
# the DC key above backs the new *_dc diagnostic.
_KEY_POWER_NOW_W_AC = "power_now_w_ac"
_KEY_WATTS = "watts"
_KEY_WH_PERIOD = "wh_period"
# Served-AC curve siblings in the coordinator payload (SPEC §14.4); the band
# pair is absent when no bands were issued this cycle.
_KEY_WH_PERIOD_AC = "wh_period_ac"
_KEY_WH_PERIOD_AC_P10 = "wh_period_ac_p10"
_KEY_WH_PERIOD_AC_P90 = "wh_period_ac_p90"
_KEY_SLOT_STARTS = "slot_starts"
# The three daily-energy keys, indexed by day offset (today=0). ``_ENERGY_KEYS``
# is the model-internal DC roll-up (now read by the *_dc diagnostic sensors);
# ``_ENERGY_KEYS_AC`` is the served-AC roll-up the main energy sensors report
# (AC is the operator-facing standard, Phase 2).
_ENERGY_KEYS = ("energy_today_kwh", "energy_tomorrow_kwh", "energy_d2_kwh")
_ENERGY_KEYS_AC = (
    "energy_today_kwh_ac",
    "energy_tomorrow_kwh_ac",
    "energy_d2_kwh_ac",
)

# Sub-keys inside the DATA_KEY_QUANTILE_CURVES dict (15-min band Wh curves keyed
# by ISO-UTC slot start), matching the get_forecast response block names.
_Q_P10 = FORECAST_RESP_KEY_P10
_Q_P90 = FORECAST_RESP_KEY_P90


class EnergyProductionSensor(BalconyForecastEntity, SensorEntity):
    """Daily forecast energy (kWh) with the full 15-min curve as attributes.

    No ``state_class``: a *forecast* must never feed long-term statistics
    (matches the rany2 integration and battery_manager's forecast sensor).
    The bulky ``watts`` / ``wh_period`` dicts are kept out of the recorder via
    :mod:`recorder` ``exclude_attributes`` (and ``_unrecorded_attributes``).

    State is the coordinator's day roll-up (``energy_{today,tomorrow,d2}_kwh``,
    already bucketed to local calendar days). The attribute curve is this
    sensor's own day sliced out of the site-total ``watts`` / ``wh_period``
    dicts by local date, so each daily sensor carries just its day.
    """

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    # Keep the curves and their per-calculation stamp out of the recorder to
    # avoid a state history entry on each recompute (SPEC §14.4).
    _unrecorded_attributes = frozenset(
        {
            ATTR_COMPUTED_AT,
            ATTR_WATTS,
            ATTR_WH_PERIOD,
            ATTR_WH_PERIOD_P10,
            ATTR_WH_PERIOD_P50,
            ATTR_WH_PERIOD_P90,
            ATTR_WH_PERIOD_AC,
            ATTR_WH_PERIOD_AC_P10,
            ATTR_WH_PERIOD_AC_P90,
        }
    )

    def __init__(self, coordinator: Any, key: str, day_offset: int) -> None:
        super().__init__(coordinator, key)
        self._day_offset = day_offset
        # AC is the operator-facing standard (Phase 2): the headline reads the
        # served-AC day roll-up. The plain 15-min ``watts`` / ``wh_period`` /
        # band curve attributes stay the DC model curve; their
        # ``wh_period_ac*`` siblings carry the served 15-min AC curve (the base
        # the headline rolls up from — Σ over a day == state for tomorrow/d2;
        # today keeps the intraday nowcast in the curve, SPEC §14.1/§14.4).
        self._energy_key = _ENERGY_KEYS_AC[day_offset]

    def _target_date(self):
        """Local calendar date this sensor sums (today + offset)."""
        return dt_util.now().date() + timedelta(days=self._day_offset)

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data or {}
        value = data.get(self._energy_key)
        return None if value is None else round(float(value), 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        watts_all = data.get(_KEY_WATTS) or {}
        wh_all = data.get(_KEY_WH_PERIOD) or {}
        # Served-AC siblings (SPEC §14.4): the 15-min AC curve + its band pair.
        # wh_period_ac rides the coordinator payload always (until the learned
        # eta is trusted the config eta stands); the band pair is absent when no
        # bands were issued — sliced to empty dicts then, like the DC bands.
        wh_ac_all = data.get(_KEY_WH_PERIOD_AC) or {}
        wh_ac_p10_all = data.get(_KEY_WH_PERIOD_AC_P10) or {}
        wh_ac_p90_all = data.get(_KEY_WH_PERIOD_AC_P90) or {}
        # v0.4 band curves (SPEC §11.2/§14.4): 15-min P10/P90 Wh, sliced to this day
        # like the served curve. Empty when quantiles are off / cold-started, so
        # the attrs are simply empty dicts (no fabricated spread).
        curves = data.get(DATA_KEY_QUANTILE_CURVES)
        p10_all = curves.get(_Q_P10) if isinstance(curves, dict) else None
        p90_all = curves.get(_Q_P90) if isinstance(curves, dict) else None
        p10_all = p10_all if isinstance(p10_all, dict) else {}
        p90_all = p90_all if isinstance(p90_all, dict) else {}
        target = self._target_date()
        watts: dict[str, float] = {}
        wh_period: dict[str, float] = {}
        wh_p10: dict[str, float] = {}
        wh_p90: dict[str, float] = {}
        wh_ac: dict[str, float] = {}
        wh_ac_p10: dict[str, float] = {}
        wh_ac_p90: dict[str, float] = {}
        for iso in data.get(_KEY_SLOT_STARTS, []):
            local = _local_date_of(iso)
            if local != target:
                continue
            if iso in watts_all:
                watts[iso] = watts_all[iso]
            if iso in wh_all:
                wh_period[iso] = wh_all[iso]
            if iso in p10_all:
                wh_p10[iso] = p10_all[iso]
            if iso in p90_all:
                wh_p90[iso] = p90_all[iso]
            if iso in wh_ac_all:
                wh_ac[iso] = wh_ac_all[iso]
            if iso in wh_ac_p10_all:
                wh_ac_p10[iso] = wh_ac_p10_all[iso]
            if iso in wh_ac_p90_all:
                wh_ac_p90[iso] = wh_ac_p90_all[iso]
        attrs: dict[str, Any] = {
            ATTR_WATTS: watts,
            ATTR_WH_PERIOD: wh_period,
            ATTR_WH_PERIOD_P10: wh_p10,
            ATTR_WH_PERIOD_P90: wh_p90,
            ATTR_WH_PERIOD_AC: wh_ac,
            ATTR_WH_PERIOD_AC_P10: wh_ac_p10,
            ATTR_WH_PERIOD_AC_P90: wh_ac_p90,
        }
        computed_at = current_forecast(self.coordinator).get(ATTR_COMPUTED_AT)
        if (wh_period or wh_ac) and isinstance(computed_at, str) and computed_at:
            attrs[ATTR_COMPUTED_AT] = computed_at
        readiness = data.get("quantile_readiness")
        if isinstance(readiness, dict):
            attrs["quantile_readiness"] = readiness
        return attrs


class PowerNowSensor(BalconyForecastEntity, SensorEntity):
    """Instantaneous forecast AC power for the slot covering *now* (W).

    AC is the operator-facing standard (Phase 2): the state is the served-AC
    power (``power_now_w_ac``); the model-internal DC value moves to the
    ``power_production_now_dc`` diagnostic. The per-group DC->AC efficiency ride
    along as the ``inverter_efficiency`` attribute (the factor that maps the DC
    model to this AC output).
    """

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_POWER_NOW)

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data or {}
        value = data.get(_KEY_POWER_NOW_W_AC)
        return None if value is None else round(float(value), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # Per-group configured DC->AC efficiency (eta_inv), a lean static summary
        # of the transform behind this AC output. Empty when no groups configured.
        site = getattr(self.coordinator, "_site", None)
        groups = getattr(site, "groups", ()) if site is not None else ()
        attrs: dict[str, Any] = {
            "inverter_efficiency": {
                g.name: g.inverter_efficiency for g in groups
            }
        }
        # Site-level LEARNED eta_inv (AC-side Phase 3): the AC-meter calibration's
        # current EMA + folded-sample count, and the ``effective`` eta actually
        # applied to the AC curve (None until trusted -> the config eta stands).
        # Added only once the calibration has folded a sample (n > 0), so a site
        # without an AC meter keeps the pre-Phase-3 attribute shape (plus the
        # source label below).
        learned = None
        getter = getattr(self.coordinator, "inverter_efficiency_learned", None)
        if callable(getter):
            learned = getter()
        physics_only = (self.coordinator.data or {}).get("status") == STATUS_PHYSICS_FALLBACK
        calibrated = not physics_only and learned is not None and learned.get("effective") is not None
        # Shown once the calibration folded a sample OR produced raw gated
        # ratios (v0.20): an all-out-of-band night (n stays 0) must still
        # surface its ``raw`` evidence — that case is exactly the mis-scaled
        # DC-sensor diagnosis the raw block exists for.
        if learned is not None and (learned.get("n", 0) or learned.get("raw")):
            attrs["inverter_efficiency_learned"] = {**learned, "effective": None} if physics_only else learned
        # Provenance label (v0.19.2 status honesty): without an AC meter the
        # per-group eta is a verbatim CONFIG echo that never changes — identical
        # values across all groups misread as a learned calibration result.
        attrs["inverter_efficiency_source"] = (
            "learned" if calibrated else "config"
        )
        return attrs


class DayProjectionSensor(BalconyForecastEntity, SensorEntity):
    """Expected net AC energy at local midnight, including production so far."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    @property
    def native_value(self) -> float | None:
        return ((self.coordinator.data or {}).get(self._key) or {}).get("expected_kwh")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        values = (self.coordinator.data or {}).get(self._key) or {}
        attrs = {key: value for key, value in values.items() if key != "expected_kwh"}
        if status := (self.coordinator.data or {}).get("day_projection_status"):
            attrs["status"] = status
        return attrs


# ---------------------------------------------------------------------------
# Model-internal DC diagnostics (Phase 2 — the pre-AC-clamp forecast view)
# ---------------------------------------------------------------------------
# Phase 2 makes the served AC the operator-facing standard on the main power /
# energy sensors; the DC curve remains the self-learning / scoreboard truth and
# is surfaced here as DIAGNOSTIC sensors reading the coordinator's UNCHANGED DC
# data keys (power_now_w / energy_{today,tomorrow,d2}_kwh).


class PowerNowDcSensor(_DiagnosticSensor):
    """Model-internal DC forecast power for the slot covering *now* (W).

    The DC counterpart of :class:`PowerNowSensor` (reads ``power_now_w``). The DC
    curve stays the learner/scoreboard truth; this diagnostic keeps it visible
    now that the main power sensor reports AC (Phase 2).
    """

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator, SENSOR_POWER_NOW_DC)

    @property
    def native_value(self) -> float | None:
        data = current_forecast(self.coordinator)
        value = data.get(_KEY_POWER_NOW_W)
        return None if value is None else round(float(value), 1)


class EnergyProductionDcSensor(_DiagnosticSensor):
    """Model-internal DC daily forecast energy (kWh), one per day offset.

    The DC counterpart of :class:`EnergyProductionSensor` (reads the coordinator's
    DC day roll-up ``energy_{today,tomorrow,d2}_kwh``). No ``state_class`` — a
    *forecast* never feeds long-term statistics. Diagnostic + always available so
    the operator can compare the DC model view against the AC headline.
    """

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: Any, key: str, data_key: str) -> None:
        super().__init__(coordinator, key)
        self._data_key = data_key

    @property
    def native_value(self) -> float | None:
        data = current_forecast(self.coordinator)
        value = data.get(self._data_key)
        return None if value is None else round(float(value), 3)


# ---------------------------------------------------------------------------
# v0.4 quantile daily band sensors (SPEC §11.2 — today's P10 / P90 energy)
# ---------------------------------------------------------------------------


class EnergyBandSensor(BalconyForecastEntity, SensorEntity):
    """Today's forecast energy at one quantile band (P10 or P90), kWh.

    AC is the operator-facing standard (Phase 2): sums the AC band Wh curve
    (``DATA_KEY_QUANTILE_CURVES_AC[band]``, HOURLY Wh) over the hours that fall
    on the local *today*, mirroring the served AC energy sensor. A *forecast*, so
    no ``state_class`` (never feeds long-term statistics, like the served energy
    sensors). ``None`` when no band was issued (quantiles off / cold start) — the
    band honestly collapses rather than fabricating a spread. Follows the
    coordinator's availability (not a diagnostic).
    """

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    # The per-day provenance map is a nested dict that shifts every cycle: keep it
    # visible in the live state but OUT of the recorder (SCT-4, Recorder budget).
    _unrecorded_attributes = frozenset({"band_source_by_day"})

    def __init__(self, coordinator: Any, key: str, band: str) -> None:
        super().__init__(coordinator, key)
        self._band = band

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data or {}
        # P10 day aggregate: the coordinator strips the transient intraday scalar
        # asymmetrically (FOR-7) so a spike does not lift the daily P10 above the
        # end-of-day actual. Its value is authoritative (None == no band today);
        # only fall back to the served-curve sum on older data without the key.
        if self._band == _Q_P10 and DATA_KEY_ENERGY_TODAY_AC_P10 in data:
            return data[DATA_KEY_ENERGY_TODAY_AC_P10]
        target = dt_util.now().date()
        complete_days = data.get("daily_kwh_ac")
        if isinstance(complete_days, dict) and target.isoformat() not in complete_days:
            return None
        # The slot curve follows the local date even in a time zone whose
        # midnight divides a UTC hour.
        curve = data.get(_KEY_WH_PERIOD_AC_P90)
        if curve is None:
            curves = data.get(DATA_KEY_QUANTILE_CURVES_AC)
            curve = curves.get(self._band) if isinstance(curves, dict) else None
        if not isinstance(curve, dict) or not curve:
            return None
        total_wh = 0.0
        seen = False
        for iso, wh in curve.items():
            if _local_date_of(iso) != target or not isinstance(wh, (int, float)):
                continue
            total_wh += float(wh)
            seen = True
        return round(total_wh / 1000.0, 3) if seen else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose which source shaped today's band (v0.16, SPEC §11.3).

        ``band_source`` summarises today's slots: "learned" (residual ring only),
        "ensemble" (learned collapsed everywhere and the ensemble supplied the
        whole spread — the cold-start win) or "envelope" (the ensemble widened at
        least one slot over the learned band). Defaults to "learned" when the
        ensemble is off or contributed nothing today.

        Only present while a band actually EXISTS (state is not None): labelling
        a non-existent band "learned" claimed a trained source on an unknown
        sensor (v0.19.2 status honesty) — with no band there is no source.

        ``band_source_by_day`` (SCT-4) breaks the same taxonomy down PER LOCAL DAY
        as per-slot counts (``bin`` / ``envelope`` / ``ensemble`` / ``neutral``),
        so a consumer can see which forecast days actually carry a trained band.
        Kept out of the recorder (``_unrecorded_attributes``); present only when
        the coordinator emitted it (quantiles on).
        """
        if self.native_value is None:
            return None
        data = current_forecast(self.coordinator)
        if not data:
            return None
        attrs: dict[str, Any] = {
            "band_source": data.get(DATA_KEY_BAND_SOURCE_AC, "learned")
        }
        by_day = data.get(DATA_KEY_BAND_SOURCE_BY_DAY_AC)
        if isinstance(by_day, dict) and by_day:
            attrs["band_source_by_day"] = by_day
        readiness = data.get("quantile_readiness")
        if isinstance(readiness, dict):
            attrs["quantile_readiness"] = readiness
        return attrs


def _local_date_of(iso: str):
    """Local calendar date of an ISO-8601 UTC slot-start string, or None."""
    parsed = dt_util.parse_datetime(iso)
    if parsed is None:
        return None
    return dt_util.as_local(parsed).date()
