"""Meter bindings, state listeners and measured DC and AC power."""

from __future__ import annotations

import math
from time import monotonic
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfPower,
)
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from ._meter_bindings import conflicting_meters, meter_id, usable_ac_binding
from ._sensor_base import BalconyForecastEntity
from .const import (
    CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC,
    CHANNEL_PLAUSIBILITY_MAX_WP_FRAC,
    SENSOR_MEASURED_AC_POWER,
    SENSOR_MEASURED_DC_TOTAL,
)
from .core.measurement_quality import power_source_problem, power_watts


class MeasuredDcTotalSensor(BalconyForecastEntity, SensorEntity):
    """Measured site-total DC power: the live sum of the per-module measured
    DC-power sensors (SPEC §14.3 ground truth) — the time-accurate partner of
    the forecast power sensor.

    Source entities are the configured planes' ``actual_entity`` ids (planes
    without one skipped, de-duplicated, plane order preserved); the sensor is
    not created at all when that list is empty (nothing to sum). State is the
    sum of the sources' current numeric states; a source that is unknown /
    unavailable / non-numeric / non-finite / negative or above 2 x its plane's
    Wp is skipped, so a partial DTU dropout or corrupt frame reads as the
    reduced live total rather than poisoning the recorded site total.

    Two design points worth calling out:
      * ``available`` is DECOUPLED from the coordinator — True while AT LEAST ONE
        source reports a numeric value, unavailable only when every source is
        dead. Measured production is ground truth and must keep being recorded
        even while the FORECAST is degraded/unavailable; the base class ties
        availability to ``coordinator.last_update_success``, so this override is
        essential.
      * ``MEASUREMENT`` + ``POWER`` + ``W`` => Home Assistant keeps long-term
        statistics, and there are no bulky curve attributes, so this sensor is
        deliberately NOT excluded from the recorder: its history IS the point.

    It never reads ``coordinator.data``: it subscribes to the source entities
    directly via ``async_track_state_change_event`` (auto-unsubscribed on removal
    through ``async_on_remove`` — HA best practice, no manual teardown) and
    recomputes on every change plus once on add, so it is fully independent of
    the forecast recompute cadence.
    """

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    _waiting_since: float | None = None

    def __init__(
        self,
        coordinator: Any,
        source_ids: list[str],
        source_wps: list[float] | None = None,
    ) -> None:
        super().__init__(coordinator, SENSOR_MEASURED_DC_TOTAL)
        limits = source_wps if source_wps is not None else [math.inf] * len(source_ids)
        unique_sources: dict[str, float] = {}
        for source, wp in zip(source_ids, limits, strict=True):
            if entity := meter_id(source):
                unique_sources.setdefault(entity, wp)
        self._source_ids = list(unique_sources)
        self._source_wps = list(unique_sources.values())
        self._value: float | None = None
        self._reporting = 0
        self._rejected_sources: list[str] = []

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Track the source sensors directly (ground truth is independent of the
        # forecast coordinator's tick). async_on_remove auto-unsubscribes when
        # the entity is removed — no manual unsub bookkeeping needed.
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, self._source_ids, self._handle_source_event
            )
        )
        # Seed the cached state before the first write so it is correct on add.
        self._recompute()

    @callback
    def _handle_source_event(self, event: Any) -> None:
        """Recompute + publish on any source-sensor state change."""
        self._recompute()
        self.async_write_ha_state()

    def _recompute(self) -> None:
        """Cache the summed value + reporting count from the current states."""
        total = 0.0
        reporting = 0
        rejected: list[str] = []
        source_wps = getattr(self, "_source_wps", [math.inf] * len(self._source_ids))
        for entity_id, wp in zip(self._source_ids, source_wps, strict=False):
            value = _numeric_state(self.hass.states.get(entity_id))
            if value is None:
                continue
            if value < 0.0 or value > CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC * wp:
                rejected.append(entity_id)
                continue
            total += value
            reporting += 1
        if bool(reporting) != bool(self._reporting) or not hasattr(self.coordinator, "dc_reporting"):
            self._report_transition(bool(reporting))
        self._reporting = reporting
        self._rejected_sources = rejected
        self._value = round(total, 1) if reporting else None

    def _report_transition(self, available: bool) -> None:
        """Distinguish startup from later silence without holding any stale watts."""
        now = monotonic()
        stats = getattr(self.coordinator, "dc_reporting", {"gaps": 0})
        if available:
            duration = 0.0 if self._waiting_since is None else round(now - self._waiting_since, 2)
            field = "last_gap_s" if "initial_wait_s" in stats else "initial_wait_s"
            self.coordinator.dc_reporting = {**stats, "phase": "reporting", field: duration}
            self._waiting_since = None
        else:
            self._waiting_since = now
            started = "initial_wait_s" in stats
            self.coordinator.dc_reporting = {
                **stats, "phase": "no_sources" if started else "waiting_for_sources",
                "gaps": stats["gaps"] + int(started),
            }

    @property
    def available(self) -> bool:
        # Ground truth: available while >=1 source reports, decoupled from the
        # coordinator's last_update_success (panels produce even when the
        # forecast is unavailable).
        return self._reporting > 0

    @property
    def native_value(self) -> float | None:
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # Entity states are shared with every reader of this total. Module
        # bindings require individual source permissions at the read endpoint.
        return {
            "channels_total": len(self._source_ids),
            "channels_reporting": self._reporting,
            "channels_rejected": len(getattr(self, "_rejected_sources", [])),
        }


class MeasuredAcPowerSensor(BalconyForecastEntity, SensorEntity):
    """Measured site-total AC power: the live reading of the site's SINGLE AC
    meter behind all inverters (SiteConfig.ac_actual_entity) — the AC ground-
    truth partner of :class:`MeasuredDcTotalSensor` and the time-accurate mate of
    the forecast AC power sensor.

    Unlike the DC total (a SUM over per-module sensors) this tracks ONE entity:
    only the aggregate site AC is metered, never per-inverter AC. Created only
    when ``ac_actual_entity`` is configured (nothing to read otherwise). Same two
    design points as the DC total:
      * ``available`` is DECOUPLED from the coordinator — True while the AC meter
        reports a numeric value, unavailable only when it is dead. Measured
        production is ground truth and must keep being recorded even while the
        FORECAST is degraded/unavailable.
      * ``MEASUREMENT`` + ``POWER`` + ``W`` => Home Assistant keeps long-term
        statistics, and there are no bulky curve attributes, so this sensor is
        deliberately NOT excluded from the recorder: its history IS the point.

    It never reads ``coordinator.data``: it subscribes to the AC meter directly
    via ``async_track_state_change_event`` (auto-unsubscribed on removal) and
    recomputes on every change plus once on add — independent of the forecast
    recompute cadence.
    """

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: Any, source_id: str) -> None:
        super().__init__(coordinator, SENSOR_MEASURED_AC_POWER)
        self._source_id = source_id
        self._value: float | None = None
        self._reporting = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Track the single AC meter directly (ground truth is independent of the
        # forecast coordinator's tick). async_on_remove auto-unsubscribes.
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._source_id], self._handle_source_event
            )
        )
        # Seed the cached state before the first write so it is correct on add.
        self._recompute()

    @callback
    def _handle_source_event(self, event: Any) -> None:
        """Recompute + publish on any AC-meter state change."""
        self._recompute()
        self.async_write_ha_state()

    def _recompute(self) -> None:
        """Cache the AC meter's current numeric value (None if unusable).

        The site meter can be SIGN-INVERTED (SiteConfig.ac_actual_invert): the
        operator's meter reports fed-in balcony-solar AC as a negated value, so
        negate ONCE here so the dashboard shows measured AC as a positive number.
        """
        value = _numeric_state(self.hass.states.get(self._source_id))
        self._reporting = value is not None
        if value is None:
            self._value = None
            return
        site = getattr(self.coordinator, "_site", None)
        if getattr(site, "ac_actual_invert", False):
            value = -value
        self._value = round(value, 1)

    @property
    def available(self) -> bool:
        # Ground truth: available while the AC meter reports a numeric value,
        # decoupled from the coordinator's last_update_success.
        return self._reporting

    @property
    def native_value(self) -> float | None:
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"source": self._source_id}


def _numeric_state(state: Any) -> float | None:
    """Current numeric value of a source state, or None if unusable.

    None for a missing state, an unknown/unavailable state, or a non-numeric
    value — the caller then skips that channel when summing.
    """
    if state is None:
        return None
    raw = getattr(state, "state", None)
    if raw is None or raw in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    attrs = getattr(state, "attributes", {})
    if power_source_problem(attrs):
        return None
    return power_watts(raw, attrs.get("unit_of_measurement", "W"), signed=True)


def _measurement_source_attributes(
    source_ids: list[str], source_names: list[str], source_wps: list[float],
) -> dict[str, Any]:
    """Serialize authorized bindings for the dashboard read APIs."""
    return {
        "sources": source_ids,
        "source_names": source_names,
        # Hourly means use the sustained-power gate.
        "source_limits_w": [round(CHANNEL_PLAUSIBILITY_MAX_WP_FRAC * wp, 3) for wp in source_wps],
    }


def _measured_sources(coordinator: Any) -> list[tuple[str, str, float]]:
    """Ordered ``(entity id, plane name, Wp)`` sources from the site.

    Each plane's ``actual_entity`` (the HA sensor of that module's measured DC
    power) paired with the plane's NAME (M1…M8); planes without an
    ``actual_entity`` and ambiguous bindings are skipped while preserving plane order.
    Empty when no plane has an ``actual_entity`` — the platform then omits the
    summing sensor entirely (nothing to sum).
    """
    site = getattr(coordinator, "_site", None)
    if site is None:
        return []
    out: list[tuple[str, str, float]] = []
    conflicts = conflicting_meters(site)
    for plane in getattr(site, "planes", ()):
        entity_id = meter_id(getattr(plane, "actual_entity", None))
        if entity_id is not None and entity_id not in conflicts:
            name = getattr(plane, "label", None) or getattr(plane, "name", None)
            wp = getattr(plane, "wp", None)
            if not isinstance(wp, (int, float)) or not math.isfinite(wp) or wp <= 0:
                continue
            out.append(
                (
                    entity_id,
                    name if isinstance(name, str) and name else entity_id,
                    float(wp),
                )
            )
    return out


def _measured_ac_source(coordinator: Any) -> str | None:
    """The site's single AC meter entity id (SiteConfig.ac_actual_entity), or None.

    The whole-site AC calibration target behind all inverters. None (the sensor
    is then omitted) when the site has no configured AC meter. Never raises.
    """
    site = getattr(coordinator, "_site", None)
    if site is None:
        return None
    return usable_ac_binding(site)
