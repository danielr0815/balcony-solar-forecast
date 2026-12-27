"""Sensor platform for the Balcony Solar Forecast integration.

Consumer-facing outputs (SPEC §14):

  * ``energy_production_today`` / ``_tomorrow`` / ``_d2`` — daily kWh with the
    full 15-min curve as ``watts`` / ``wh_period`` dict attributes, plus their
    served-AC siblings ``wh_period_ac`` / ``wh_period_ac_p10`` /
    ``wh_period_ac_p90`` (all excluded from the recorder via :mod:`recorder`;
    SPEC §14.4). Deliberately compatible with the
    rany2 open-meteo-solar-forecast entity pattern so battery_manager only
    re-points its three forecast entity pickers, no code change.
  * ``power_production_now`` — instantaneous site AC power (W, measurement).
  * diagnostic ``last_fetch_age_min`` and ``source_status`` — the degradation
    ladder made visible (SPEC §13).

Forecast response helpers are re-exported from _forecast_presenter.
"""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import (
    dt as dt_util,  # noqa: F401 -- shared clock for platform tests
)

from ._forecast_presenter import (
    _band_blocks,  # noqa: F401 -- historical import surface
    _build_forecast_response,  # noqa: F401 -- historical import surface
    _empty_forecast_entry,  # noqa: F401 -- historical import surface
    _hourly_from_slots,  # noqa: F401 -- historical import surface
    _iter_curve,  # noqa: F401 -- historical import surface
)
from ._sensor_base import BalconyForecastEntity as BalconyForecastEntity
from ._sensor_diagnostics import (
    CurveAuditSensor,
    DriftBiasCorrectedSensor,
    DriftMaeCorrectedSensor,
    EngineDailyKwhMaeSensor,
    EngineHourlyMaeSensor,
    IntradayScalarSensor,
    LastFetchAgeSensor,
    LearnerStatusSensor,
    SourceStatusSensor,
)
from ._sensor_forecast import (
    _ENERGY_KEYS,
    _Q_P10,
    _Q_P90,
    DayProjectionSensor,
    EnergyBandSensor,
    EnergyProductionDcSensor,
    EnergyProductionSensor,
    PowerNowDcSensor,
    PowerNowSensor,
)
from ._sensor_measurements import (
    MeasuredAcPowerSensor,
    MeasuredDcTotalSensor,
    _measured_ac_source,
    _measured_sources,
)
from ._sensor_measurements import (
    _measurement_source_attributes as _measurement_source_attributes,
)
from ._sensor_shade import ShadeProfileSensor
from .const import (
    DOMAIN,
    LEARNER_LAYER_DAY_AHEAD,
    LEARNER_LAYER_FAST,
    LEARNER_LAYER_SLOW,
    LEARNER_STATUS_ACTIVE,
    LEARNER_STATUS_DISABLED_BY_DRIFT,
    LEARNER_STATUS_FROZEN,
    LEARNER_STATUS_OFF,
    LEARNER_STATUS_VALUES,
    SENSOR_DAY_PROJECTION,
    SENSOR_ENERGY_D2,
    SENSOR_ENERGY_D2_DC,
    SENSOR_ENERGY_TODAY,
    SENSOR_ENERGY_TODAY_DC,
    SENSOR_ENERGY_TODAY_P10,
    SENSOR_ENERGY_TODAY_P90,
    SENSOR_ENERGY_TOMORROW,
    SENSOR_ENERGY_TOMORROW_DC,
    SENSOR_LEARNER_STATUS_DAY_AHEAD,
    SENSOR_LEARNER_STATUS_FAST,
    SENSOR_LEARNER_STATUS_SLOW,
)
from .const import SENSOR_LAST_FETCH_AGE as SENSOR_LAST_FETCH_AGE
from .const import SENSOR_SOURCE_STATUS as SENSOR_SOURCE_STATUS

# Per-layer learner status values + layer names (SPEC §14.7) live in const now
# (shared with the coordinator, which writes exactly these strings). Re-exported
# here so the display code and its tests keep importing them from this module.
__all__ = [
    "LEARNER_STATUS_ACTIVE",
    "LEARNER_STATUS_OFF",
    "LEARNER_STATUS_DISABLED_BY_DRIFT",
    "LEARNER_STATUS_FROZEN",
    "LEARNER_STATUS_VALUES",
    "LEARNER_LAYER_FAST",
    "LEARNER_LAYER_SLOW",
    "LEARNER_LAYER_DAY_AHEAD",
]

# Coordinator-centralised I/O — entity updates are local, no throttling needed.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Balcony Solar Forecast sensors."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = [
        EnergyProductionSensor(coordinator, SENSOR_ENERGY_TODAY, day_offset=0),
        EnergyProductionSensor(coordinator, SENSOR_ENERGY_TOMORROW, day_offset=1),
        EnergyProductionSensor(coordinator, SENSOR_ENERGY_D2, day_offset=2),
        PowerNowSensor(coordinator),
        # --- model-internal DC diagnostics (Phase 2): the pre-AC-clamp view ---
        PowerNowDcSensor(coordinator),
        EnergyProductionDcSensor(
            coordinator, SENSOR_ENERGY_TODAY_DC, _ENERGY_KEYS[0]
        ),
        EnergyProductionDcSensor(
            coordinator, SENSOR_ENERGY_TOMORROW_DC, _ENERGY_KEYS[1]
        ),
        EnergyProductionDcSensor(
            coordinator, SENSOR_ENERGY_D2_DC, _ENERGY_KEYS[2]
        ),
        LastFetchAgeSensor(coordinator),
        SourceStatusSensor(coordinator),
        # --- learning-layer diagnostics (v0.2.0 + v0.3.0, SPEC §9) ---
        IntradayScalarSensor(coordinator),
        DriftMaeCorrectedSensor(coordinator),
        DriftBiasCorrectedSensor(coordinator),
        LearnerStatusSensor(
            coordinator, SENSOR_LEARNER_STATUS_FAST, LEARNER_LAYER_FAST
        ),
        LearnerStatusSensor(
            coordinator, SENSOR_LEARNER_STATUS_SLOW, LEARNER_LAYER_SLOW
        ),
        LearnerStatusSensor(
            coordinator,
            SENSOR_LEARNER_STATUS_DAY_AHEAD,
            LEARNER_LAYER_DAY_AHEAD,
        ),
        # --- v0.4 skill scoreboard (SPEC §15.5) ---
        EngineDailyKwhMaeSensor(coordinator),
        EngineHourlyMaeSensor(coordinator),
        # --- curve audit (SPEC §14.4): published-headline stability ---
        CurveAuditSensor(coordinator),
        # --- v0.4 quantile bands (SPEC §11.2): today's P10/P90 ---
        EnergyBandSensor(coordinator, SENSOR_ENERGY_TODAY_P10, _Q_P10),
        EnergyBandSensor(coordinator, SENSOR_ENERGY_TODAY_P90, _Q_P90),
        # --- Shade-profile diagram data (SPEC §17.1) ---
        ShadeProfileSensor(coordinator),
    ]

    # Measured site-total DC power (ground truth): the live sum of the planes'
    # actual_entity sensors. Added ONLY when at least one plane has an
    # actual_entity — with none configured there is nothing to sum, so the
    # sensor is omitted rather than published permanently unavailable.
    measured = _measured_sources(coordinator)
    if measured:
        entities.append(
            MeasuredDcTotalSensor(
                coordinator,
                [eid for eid, _name, _wp in measured],
                [wp for _eid, _name, wp in measured],
            )
        )

    # Measured site-total AC power (ground truth): the live reading of the site's
    # single AC meter. Added ONLY when ac_actual_entity is configured — with none
    # there is nothing to read, so the sensor is omitted rather than published
    # permanently unavailable (mirrors the DC-total gate above).
    ac_source = _measured_ac_source(coordinator)
    if ac_source:
        entities.append(MeasuredAcPowerSensor(coordinator, ac_source))
        entities.append(DayProjectionSensor(coordinator, SENSOR_DAY_PROJECTION))

    async_add_entities(entities)
