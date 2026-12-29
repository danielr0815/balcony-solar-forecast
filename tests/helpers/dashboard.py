"""Lovelace dashboard and entity registry doubles for install tests."""

from __future__ import annotations

import homeassistant.helpers.entity_registry as er_mod
from balcony_solar_forecast import _dashboard as d
from balcony_solar_forecast.const import DOMAIN
from homeassistant.components.lovelace.const import LOVELACE_DATA, ConfigNotFound


class _RegEntry:
    def __init__(self, unique_id, entity_id, disabled_by=None):
        self.unique_id = unique_id
        self.entity_id = entity_id
        self.disabled_by = disabled_by


class _FakeEntry:
    def __init__(self, entry_id="e1", data=None, options=None):
        self.entry_id = entry_id
        self.data = data or {}
        self.options = options or {}


class _FakePlane:
    def __init__(self, actual_entity):
        self.actual_entity = actual_entity


class _FakeSite:
    def __init__(self, planes):
        self.planes = tuple(planes)


class _FakeCoordinator:
    def __init__(self, *, entry=None, planes=()):
        self.entry = entry if entry is not None else _FakeEntry()
        self._site = _FakeSite([_FakePlane(p) for p in planes])


class _FakeDash:
    """Minimal LovelaceStorage stand-in recording the saved config."""

    def __init__(self, *, mode="storage", existing=None, load_missing=False,
                 save_error=None):
        self.mode = mode
        self._existing = existing
        self._load_missing = load_missing
        self._save_error = save_error
        self.saved = None

    async def async_load(self, force):
        if self._load_missing:
            raise ConfigNotFound
        return self._existing

    async def async_save(self, config):
        if self._save_error is not None:
            raise self._save_error
        self.saved = config


class _FakeLovelace:
    def __init__(self, dashboards):
        self.dashboards = dashboards


class _FakeHass:
    def __init__(self, store, lovelace, language="en"):
        self.config = type("Config", (), {"language": language})()
        self.data = {DOMAIN: store}
        if lovelace is not None:
            self.data[LOVELACE_DATA] = lovelace


class _Call:
    def __init__(self, data):
        self.data = data


def _patch_registry(monkeypatch, entity_map_entries):
    """Make the real entity_registry helpers return controlled entries."""
    monkeypatch.setattr(er_mod, "async_get", lambda hass: object())
    monkeypatch.setattr(
        er_mod,
        "async_entries_for_config_entry",
        lambda registry, entry_id: list(entity_map_entries),
    )


def _registry_for_all_keys(entry_id="e1"):
    """Registry entries covering every dashboard key."""
    return [
        _RegEntry(f"{entry_id}_{key}", f"sensor.{key}")
        for key in d.DASHBOARD_ENTITY_KEYS
    ]
