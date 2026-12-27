"""Shared device identity and diagnostic availability."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    INTEGRATION_NAME,
    INTEGRATION_VERSION,
)


class BalconyForecastEntity(CoordinatorEntity):
    """Common device grouping + honest availability for all our entities.

    Availability follows the coordinator: an entity is available while the
    last update succeeded (the coordinator raises ``UpdateFailed`` for the
    unavailable rung of the degradation ladder — SPEC §13). Diagnostic
    entities override this to stay available so the operator can always read
    *why* the forecast is degraded.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: Any, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.entry.entry_id
        self._key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=INTEGRATION_NAME,
            manufacturer="Balcony Solar Forecast",
            model="Multi-plane PV forecast",
            sw_version=INTEGRATION_VERSION,
        )


class _DiagnosticSensor(BalconyForecastEntity, SensorEntity):
    """Base for always-available diagnostic sensors (SPEC §13 visibility)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        # Diagnostics stay available even when the forecast is unavailable, so
        # the operator can always see the age and the reason. We only require
        # the coordinator entity to be wired (not its last update to succeed).
        return True
