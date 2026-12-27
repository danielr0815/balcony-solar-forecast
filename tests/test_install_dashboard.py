"""Tests for the ``install_dashboard`` service (SPEC §18.2).

Two halves:

  * PURE builder tests (``_dashboard.build_dashboard_config`` /
    ``collect_entity_map``): four-view card inventory, the bundled
    shade-profile card wired to the three real ids, missing-entity omission, and
    the entity-map prefix/disabled/foreign-entry filtering.
  * HANDLER tests driven against fake hass / lovelace / coordinator doubles
    (mirrors ``test_services_learning.py`` + ``test_frontend_resource.py``):
    the safety gate in each case, the storage/YAML/absent-lovelace guards, and
    the response counts.

Needs Home Assistant (the handler imports ServiceValidationError / the lovelace
+ entity-registry helpers); skipped on the plain-core path.
"""

from __future__ import annotations

import json

import homeassistant.helpers.entity_registry as er_mod
import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("voluptuous")

from balcony_solar_forecast import _dashboard as d  # noqa: E402
from balcony_solar_forecast import _services as svc  # noqa: E402
from balcony_solar_forecast.const import (  # noqa: E402
    DOMAIN,
    INTEGRATION_VERSION,
    SENSOR_ENERGY_TOMORROW,
)
from homeassistant.components.lovelace.const import (  # noqa: E402
    LOVELACE_DATA,
    ConfigNotFound,
)
from homeassistant.exceptions import (  # noqa: E402
    HomeAssistantError,
    ServiceValidationError,
)

# --------------------------------------------------------------------------
# Pure builder: build_dashboard_config.
# --------------------------------------------------------------------------


def _full_entity_map() -> dict[str, str]:
    """A real entity_id for every integration key the dashboard references."""
    return {key: f"sensor.real_{key}" for key in d.DASHBOARD_ENTITY_KEYS}


def _cards(config: dict) -> list[dict]:
    return [card for view in config["views"] for card in view["cards"]]


def _card_types(config: dict) -> list[str]:
    return [c["type"] for c in _cards(config)]


def test_build_four_view_inventory():
    entity_map = _full_entity_map()
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[("M1", "sensor.m1"), ("M2", "sensor.m2")],
        version=INTEGRATION_VERSION,
    )
    # Marker present, carries the version.
    assert config[d.MANAGED_MARKER] == INTEGRATION_VERSION
    assert d.is_managed(config)
    views = config["views"]
    assert [(view["path"], view["title"]) for view in views] == [
        ("forecast", "Today"), ("history", "History"), ("modules", "Modules"),
        ("diagnostics", "Diagnostics"),
    ]
    assert [card.get("title") for card in views[0]["cards"]][:2] == [
        "AC power and energy", "Expected end-of-day energy (AC)",
    ]
    assert any(card["type"] == "custom:balcony-power-history-card" for card in views[1]["cards"])
    assert any(card["type"] == "custom:balcony-shade-profile-card" for card in views[2]["cards"])
    assert any(card["title"] == "Last forecast evaluation (DC)" for card in views[3]["cards"])
    cards = _cards(config)
    types = _card_types(config)
    for required in ("markdown", "entities", "history-graph"):
        assert required in types
    # The redundant per-module LTS card is not generated (still in the shipped
    # built-ins-only YAML, where the bundled card does not exist).
    assert "statistics-graph" not in types
    # The redundant shade-profile controls entities card is gone from the builder.
    assert not any(
        c.get("title") == "Shade profile (per date & module)" for c in cards
    )
    # The bundled shade-profile card replaces the opt-in apexcharts snippet,
    # wired to the three real ids.
    custom = [c for c in cards if c["type"] == "custom:balcony-shade-profile-card"]
    assert len(custom) == 1
    cc = custom[0]
    assert cc["sensor"] == "sensor.real_shade_profile"
    assert cc["module_select"] == "sensor.real_shade_profile_module"
    assert cc["date_entity"] == "sensor.real_shade_profile_date"
    assert cc["title"]
    # No custom apexcharts card leaks in.
    assert not any(str(t).startswith("custom:apexcharts") for t in types)
    # The measured-DC-power history-graph is replaced by the bundled
    # power-history card, wired to the measured-total + forecast-today ids.
    power_hist = next(
        c for c in cards if c["type"] == "custom:balcony-power-history-card"
    )
    assert power_hist["total_sensor"] == "sensor.real_measured_dc_power_total"
    assert power_hist["forecast_sensor"] == "sensor.real_energy_production_today"
    # Title spells out the SHARED DC basis: measured DC bars AND a DC forecast
    # line (wh_period is the DC model curve; the issued ring's hourly_wh is
    # explicitly DC — SPEC §18.4). An "AC" claim here misread the overlay.
    assert power_hist["title"] == "Production per module (measured DC · forecast DC)"
    # No leftover per-module measured history-graph (its data is in the card).
    assert not any(
        c.get("title", "").startswith("Measured DC power") for c in cards
    )
    # The pointless today-vs-tomorrow juxtaposition is gone: tomorrow's kWh is
    # referenced nowhere in the built config, and the card is retitled.
    assert SENSOR_ENERGY_TOMORROW not in json.dumps(config)
    assert not any(
        c.get("title") == "Forecast (today kWh) vs recent horizon" for c in cards
    )
    assert not any(
        c.get("title") == "Forecast power (time-accurate)" for c in cards
    )
    # The forecast card is now a pure W-vs-W comparison: Forecast AC (power_now)
    # vs Measured. The full map carries the AC meter (measured_ac_power), so the
    # card pairs AC-vs-AC and is retitled "(AC power)".
    fvm = next(
        c for c in cards if c.get("title") == "Forecast vs. measured (AC power)"
    )
    assert [(r["entity"], r["name"]) for r in fvm["entities"]] == [
        ("sensor.real_power_production_now", "Forecast"),
        ("sensor.real_measured_ac_power", "Measured"),
    ]
    # The Phase-4 DC-model diagnostic card: the two DC diagnostic rows + the
    # learned-eta attribute row on the AC power sensor.
    dc = next(
        c
        for c in cards
        if c.get("title") == "DC model & inverter calibration (diagnostic)"
    )
    assert dc["type"] == "entities"
    dc_rows = dc["entities"]
    assert (dc_rows[0]["entity"], dc_rows[0]["name"]) == (
        "sensor.real_power_production_now_dc",
        "Forecast power now (DC model)",
    )
    assert (dc_rows[1]["entity"], dc_rows[1]["name"]) == (
        "sensor.real_energy_production_today_dc",
        "Forecast energy today (DC model)",
    )
    eta_row = dc_rows[2]
    assert eta_row["type"] == "attribute"
    assert eta_row["entity"] == "sensor.real_power_production_now"
    assert eta_row["attribute"] == "inverter_efficiency_learned"
    # The shademap markdown no longer hardcodes the reference site's obstructions.
    shademap = next(
        c
        for c in cards
        if c["type"] == "markdown" and c.get("title", "").startswith("Shademap")
    )
    assert "East hill" not in shademap["content"]
    assert "dump_shademap" in shademap["content"]  # the how-to is kept
    # The scoreboard card carries the two engine rows (no comparison section —
    # the external comparisons were removed).
    scoreboard = next(c for c in cards if c.get("title") == "Skill scoreboard")
    names = [r.get("name") for r in scoreboard["entities"]]
    assert names == ["Forecast daily-kWh MAE", "Forecast hourly MAE"]
    learners = next(
        c for c in cards if c.get("title") == "Learners, drift & degradation"
    )
    learner_names = [r.get("name") for r in learners["entities"]]
    assert "Drift MAE (hourly error magnitude, 7d)" in learner_names
    assert "Corrected daily bias (+ over / − under, 7d)" in learner_names
    drift = next(
        c
        for c in cards
        if c.get("title") == "Correction error: magnitude & direction (7d)"
    )
    assert drift["entities"] == [
        {
            "entity": "sensor.real_drift_mae_corrected",
            "name": "Hourly MAE · magnitude (Wh)",
        },
        {
            "entity": "sensor.real_drift_bias_corrected",
            "name": "Daily bias · +over / −under (Wh)",
        },
    ]
    # Full map -> nothing missing.
    assert d.missing_entity_keys(entity_map) == []


def test_build_omits_missing_entities():
    entity_map = _full_entity_map()
    # Drop the entities that gate whole cards + one entities-card row.
    for gone in (
        "drift_mae_corrected",  # together these gate the drift trend
        "drift_bias_corrected",
        "shade_profile_date",  # the bundled custom card (needs all three ids)
    ):
        entity_map.pop(gone)
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[],  # no measured cards either
        version="1.2.3",
    )
    types = _card_types(config)
    # Whole cards dropped.
    assert "custom:balcony-shade-profile-card" not in types
    assert "statistics-graph" not in types  # never generated at all
    assert types.count("history-graph") == 1  # forecast graph only; drift + measured gone
    # The one static markdown card (the shademap how-to) remains.
    markdowns = [
        c for c in _cards(config) if c.get("title", "").startswith("Shademap")
    ]
    assert len(markdowns) == 1
    # Scoreboard survived with its two engine rows.
    scoreboard = next(
        c for c in _cards(config) if c.get("title") == "Skill scoreboard"
    )
    names = [r.get("name") for r in scoreboard["entities"]]
    assert names == ["Forecast daily-kWh MAE", "Forecast hourly MAE"]
    # Still a valid, marker-bearing shape.
    assert d.is_managed(config)
    assert not d.config_is_empty(config)
    assert set(d.missing_entity_keys(entity_map)) == {
        "drift_bias_corrected",
        "drift_mae_corrected",
        "shade_profile_date",
    }


def test_build_measured_cards_use_measured_entities():
    config = d.build_dashboard_config(
        entity_map=_full_entity_map(),
        measured_entities=[("M1", "sensor.a"), ("M2", "sensor.b"), ("M3", "sensor.c")],
        version="0.0.0",
    )
    cards = _cards(config)
    # With the measured-total sensor present, the per-module view is the bundled
    # power-history card (it reads its own module list + hourly LTS), not a
    # per-module history-graph.
    power_hist = next(
        c for c in cards if c["type"] == "custom:balcony-power-history-card"
    )
    assert power_hist["total_sensor"] == "sensor.real_measured_dc_power_total"
    assert power_hist["forecast_sensor"] == "sensor.real_energy_production_today"
    assert not any(
        c.get("title", "").startswith("Measured DC power") for c in cards
    )
    # No LTS statistics-graph alongside it: the bundled card supersedes it.
    assert not any(c["type"] == "statistics-graph" for c in cards)


def test_missing_total_sensor_does_not_publish_private_module_bindings():
    """Generated configs are shared, even when individual meters are restricted."""
    entity_map = _full_entity_map()
    entity_map.pop("measured_dc_power_total")
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[("Private east module", "sensor.private_east"), ("Private west module", "sensor.private_west")],
        version="0.0.0",
    )
    serialized = json.dumps(config)
    assert "private_east" not in serialized
    assert "private_west" not in serialized
    assert "Private east module" not in serialized
    assert "Private west module" not in serialized
    history = next(view["cards"] for view in config["views"] if view["path"] == "history")
    assert not any(c["type"] == "custom:balcony-power-history-card" for c in history)
    assert any(c.get("content") == "Module history requires an available DC total sensor." for c in history)


def test_forecast_card_survives_without_measured_row():
    """An installation without meters still shows the operator-facing AC forecast."""
    entity_map = _full_entity_map()
    entity_map.pop("measured_ac_power")
    entity_map.pop("measured_dc_power_total")
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[],
        version="0.0.0",
    )
    card = next(
        c
        for c in _cards(config)
        if c.get("title") == "Forecast (AC power)"
    )
    assert [(r["entity"], r["name"]) for r in card["entities"]] == [
        ("sensor.real_power_production_now", "Forecast"),
    ]


def test_forecast_card_dc_fallback_without_ac_meter():
    """The DC-total sensor is paired with the forecast on the same basis."""
    entity_map = _full_entity_map()
    entity_map.pop("measured_ac_power")
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[],
        version="0.0.0",
    )
    card = next(
        c
        for c in _cards(config)
        if c.get("title") == "Forecast vs. measured (DC power)"
    )
    assert [(r["entity"], r["name"]) for r in card["entities"]] == [
        ("sensor.real_power_production_now_dc", "Forecast"),
        ("sensor.real_measured_dc_power_total", "Measured (metered modules)"),
    ]


def test_forecast_card_without_dc_forecast_does_not_mix_bases():
    entity_map = _full_entity_map()
    entity_map.pop("measured_ac_power")
    entity_map.pop("power_production_now_dc")
    config = d.build_dashboard_config(
        entity_map=entity_map, measured_entities=[], version="0.0.0",
    )
    card = next(c for c in _cards(config) if c.get("title") == "Forecast (AC power)")
    assert card["entities"] == [{"entity": "sensor.real_power_production_now", "name": "Forecast"}]


def test_dc_diagnostics_card_gated_on_dc_sensors():
    """The DC-model diagnostic card is dropped when its two DC diagnostic sensors
    are absent, present (with the learned-eta attribute row) when they exist."""
    # Present in the full map.
    full = d.build_dashboard_config(
        entity_map=_full_entity_map(),
        measured_entities=[],
        version="0.0.0",
    )
    assert any(
        c.get("title") == "DC model & inverter calibration (diagnostic)"
        for c in _cards(full)
    )
    # Drop both DC diagnostic sensors -> the whole card is omitted.
    entity_map = _full_entity_map()
    entity_map.pop("power_production_now_dc")
    entity_map.pop("energy_production_today_dc")
    gone = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[],
        version="0.0.0",
    )
    assert not any(
        c.get("title") == "DC model & inverter calibration (diagnostic)"
        for c in _cards(gone)
    )


def test_forecast_card_omitted_without_forecast_entities():
    """Metered entities alone cannot produce a forecast comparison card."""
    entity_map = _full_entity_map()
    entity_map.pop("power_production_now")
    entity_map.pop("power_production_now_dc")
    config = d.build_dashboard_config(
        entity_map=entity_map,
        measured_entities=[],
        version="0.0.0",
    )
    assert not any(
        str(c.get("title", "")).startswith(("Forecast vs. measured", "Forecast (AC power)"))
        for c in _cards(config)
    )


# --------------------------------------------------------------------------
# Pure builder: collect_entity_map.
# --------------------------------------------------------------------------


class _RegEntry:
    def __init__(self, unique_id, entity_id, disabled_by=None):
        self.unique_id = unique_id
        self.entity_id = entity_id
        self.disabled_by = disabled_by


def test_collect_entity_map_prefix_disabled_foreign():
    entries = [
        _RegEntry("e1_energy_production_today", "sensor.today"),
        _RegEntry("e1_degraded", "binary_sensor.degraded"),
        # Disabled -> skipped (no live entity to bind).
        _RegEntry("e1_hourly_mae", "sensor.hourly", disabled_by="user"),
        # Foreign entry_id prefix -> skipped.
        _RegEntry("e2_energy_production_today", "sensor.other_today"),
        # Missing/blank entity_id -> skipped.
        _RegEntry("e1_source_status", ""),
        # Non-string unique_id -> skipped.
        _RegEntry(None, "sensor.junk"),
    ]
    out = d.collect_entity_map(entries, "e1")
    assert out == {
        "energy_production_today": "sensor.today",
        "degraded": "binary_sensor.degraded",
    }
    assert "hourly_mae" not in out
    assert "energy_production_today" in out and out["energy_production_today"] != "sensor.other_today"


# --------------------------------------------------------------------------
# Handler fakes.
# --------------------------------------------------------------------------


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


# --------------------------------------------------------------------------
# Handler: guards.
# --------------------------------------------------------------------------


async def test_lovelace_absent_errors():
    hass = _FakeHass({"e1": _FakeCoordinator()}, lovelace=None)
    with pytest.raises(ServiceValidationError, match="Lovelace is not set up"):
        await svc._handle_install_dashboard(hass, _Call({}))


async def test_unknown_dashboard_lists_available_and_hint():
    lovelace = _FakeLovelace({"other-dash": _FakeDash()})
    hass = _FakeHass({"e1": _FakeCoordinator()}, lovelace=lovelace)
    with pytest.raises(ServiceValidationError) as exc:
        await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    msg = str(exc.value)
    assert "balcony-solar" in msg  # the missing url + the creation hint
    assert "Settings → Dashboards → Add dashboard" in msg
    assert "other-dash" in msg  # available storage dashboards listed
    assert "hyphen" in msg


async def test_yaml_mode_dashboard_errors():
    lovelace = _FakeLovelace({"balcony-solar": _FakeDash(mode="yaml")})
    hass = _FakeHass({"e1": _FakeCoordinator()}, lovelace=lovelace)
    with pytest.raises(ServiceValidationError, match="YAML-managed"):
        await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))


# --------------------------------------------------------------------------
# Handler: the safety gate.
# --------------------------------------------------------------------------


async def test_foreign_nonempty_without_overwrite_refused(monkeypatch):
    foreign = {"views": [{"cards": [{"type": "markdown", "content": "mine"}]}]}
    dash = _FakeDash(existing=foreign)
    hass = _FakeHass(
        {"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    _patch_registry(monkeypatch, _registry_for_all_keys())
    with pytest.raises(ServiceValidationError, match="did not create"):
        await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    assert dash.saved is None  # nothing written


async def test_foreign_nonempty_with_overwrite_saved(monkeypatch):
    foreign = {"views": [{"cards": [{"type": "markdown", "content": "mine"}]}]}
    dash = _FakeDash(existing=foreign)
    hass = _FakeHass(
        {"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    _patch_registry(monkeypatch, _registry_for_all_keys())
    resp = await svc._handle_install_dashboard(
        hass, _Call({"dashboard": "balcony-solar", "overwrite": True})
    )
    assert dash.saved is not None
    assert d.is_managed(dash.saved)
    assert resp["result"]["dashboard"] == "balcony-solar"


async def test_marker_bearing_refreshed_without_overwrite(monkeypatch):
    managed = {
        d.MANAGED_MARKER: "0.6.0",
        "views": [{"cards": [{"type": "markdown", "content": "old"}]}],
    }
    dash = _FakeDash(existing=managed)
    hass = _FakeHass(
        {"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    _patch_registry(monkeypatch, _registry_for_all_keys())
    resp = await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    # Idempotent refresh: overwritten freely, marker re-stamped with our version.
    assert dash.saved is not None
    assert dash.saved[d.MANAGED_MARKER] == INTEGRATION_VERSION
    assert resp["result"]["views"] == 4


async def test_empty_dashboard_saved_with_counts(monkeypatch):
    dash = _FakeDash(load_missing=True)  # ConfigNotFound -> empty
    coord = _FakeCoordinator(
        entry=_FakeEntry(),
        planes=["sensor.inv_1", "sensor.inv_2"],
    )
    hass = _FakeHass(
        {"e1": coord}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    _patch_registry(monkeypatch, _registry_for_all_keys())
    coord._site.ac_actual_entity = "sensor.ac"
    resp = await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    assert dash.saved is not None
    result = resp["result"]
    assert result["dashboard"] == "balcony-solar"
    assert result["views"] == 4
    assert result["cards"] > 0
    assert result["missing_entities"] == []  # all keys registered
    cards = _cards(dash.saved)
    all_ids = _all_entity_ids(cards)
    # Shared Lovelace configuration does not carry individual meter IDs.
    # The bundled history card resolves its sources for the current reader.
    assert "sensor.inv_1" not in all_ids and "sensor.inv_2" not in all_ids
    power_hist = next(
        c for c in cards if c["type"] == "custom:balcony-power-history-card"
    )
    assert power_hist["entry_id"] == "e1"
    assert "total_sensor" not in power_hist


async def test_empty_dashboard_reports_missing_keys(monkeypatch):
    dash = _FakeDash(load_missing=True)
    hass = _FakeHass(
        {"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    # Registry has only a couple of keys -> the rest are reported missing.
    partial = [
        _RegEntry("e1_energy_production_today", "sensor.today"),
        _RegEntry("e1_degraded", "binary_sensor.degraded"),
    ]
    _patch_registry(monkeypatch, partial)
    resp = await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    missing = resp["result"]["missing_entities"]
    assert "daily_kwh_mae" in missing
    assert "energy_production_today" not in missing
    assert dash.saved is not None


async def test_save_error_surfaced_as_validation_error(monkeypatch):
    dash = _FakeDash(load_missing=True, save_error=HomeAssistantError("recovery mode"))
    hass = _FakeHass(
        {"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({"balcony-solar": dash})
    )
    _patch_registry(monkeypatch, _registry_for_all_keys())
    with pytest.raises(ServiceValidationError, match="Could not write dashboard"):
        await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))


def _all_entity_ids(cards):
    ids = set()
    for card in cards:
        ent = card.get("entity")
        if isinstance(ent, str):
            ids.add(ent)
        for row in card.get("entities", []) or []:
            if isinstance(row, str):
                ids.add(row)
            elif isinstance(row, dict) and isinstance(row.get("entity"), str):
                ids.add(row["entity"])
        for key in ("sensor", "module_select", "date_entity"):
            val = card.get(key)
            if isinstance(val, str):
                ids.add(val)
    return ids


async def test_generated_cards_bind_services_to_selected_entry(monkeypatch):
    """Installed custom cards follow their selected entry through registry changes."""
    dash = _FakeDash(load_missing=True)
    selected = _FakeCoordinator(entry=_FakeEntry("e2"), planes=["sensor.dc"])
    selected._site.ac_actual_entity = "sensor.ac"
    hass = _FakeHass(
        {"e1": _FakeCoordinator(), "e2": selected},
        lovelace=_FakeLovelace({"balcony-solar": dash}),
    )
    _patch_registry(monkeypatch, _registry_for_all_keys("e2"))
    await svc._handle_install_dashboard(
        hass, _Call({"dashboard": "balcony-solar", "entry_id": "e2"})
    )
    cards = [c for c in _cards(dash.saved)
             if c["type"].startswith("custom:balcony-")]
    assert len(cards) == 6
    assert all(c.get("entry_id") == "e2" for c in cards)
    for card in cards:
        assert not set(card) & {
            "total_sensor", "forecast_sensor", "sensor", "module_select", "date_entity",
            "projection_sensor", "score_sensor", "dc_sensor", "ac_sensor",
        }


@pytest.mark.parametrize(("mask", "expected"), [
    (0b0000, None), (0b0001, "solo_ac"), (0b0010, None), (0b0011, "pair_ac"),
    (0b0100, "solo_dc"), (0b0101, "solo_ac"), (0b0110, "solo_dc"), (0b0111, "pair_ac"),
    (0b1000, None), (0b1001, "solo_ac"), (0b1010, None), (0b1011, "pair_ac"),
    (0b1100, "pair_dc"), (0b1101, "pair_dc"), (0b1110, "pair_dc"), (0b1111, "pair_ac"),
])
def test_forecast_history_all_registry_combinations(mask, expected):
    keys = (
        "power_production_now", "measured_ac_power",
        "power_production_now_dc", "measured_dc_power_total",
    )
    entity_map = {key: f"sensor.key_{key}" for i, key in enumerate(keys) if mask & (1 << i)}
    config = d.build_dashboard_config(entity_map=entity_map, measured_entities=[], version="1")
    graphs = [c for c in _cards(config) if c["type"] == "history-graph"]
    if expected is None:
        assert graphs == []
        return
    title, indices = {
        "solo_ac": ("Forecast (AC power)", (0,)),
        "solo_dc": ("Forecast (DC power)", (2,)),
        "pair_ac": ("Forecast vs. measured (AC power)", (0, 1)),
        "pair_dc": ("Forecast vs. measured (DC power)", (2, 3)),
    }[expected]
    assert len(graphs) == 1
    assert graphs[0]["title"] == title
    assert [row["entity"] for row in graphs[0]["entities"]] == [f"sensor.key_{keys[i]}" for i in indices]


def test_partial_dc_measurement_is_not_compared_with_full_site_forecast():
    config = d.build_dashboard_config(
        entity_map={"power_production_now_dc": "sensor.forecast",
                    "measured_dc_power_total": "sensor.partial_measurement"},
        measured_entities=[("East", "sensor.east")], version="1", dc_full_site=False,
    )
    graph, = (c for c in _cards(config) if c["type"] == "history-graph")
    assert graph["title"] == "Forecast (DC power)"
    assert graph["entities"] == [{"entity": "sensor.forecast", "name": "Forecast"}]


@pytest.mark.parametrize(("language", "expected"), [
    ("de-DE", ("Heute", "Verlauf", "Module", "Diagnose")),
    ("fr", ("Today", "History", "Modules", "Diagnostics")),
])
def test_localized_views_keep_user_module_bindings_private(language, expected):
    config = d.build_dashboard_config(
        entity_map={"power_production_now_dc": "sensor.forecast"},
        measured_entities=[("Measured", "sensor.east")], version="1", language=language,
    )
    assert tuple(view["title"] for view in config["views"]) == expected
    assert "sensor.east" not in json.dumps(config)
    fallback = ("Der Modulverlauf setzt einen verfügbaren DC-Summensensor voraus."
                if language == "de-DE" else "Module history requires an available DC total sensor.")
    assert any(card.get("content") == fallback for card in _cards(config))


async def test_install_uses_home_assistant_language_and_existing_dashboard_selection(monkeypatch):
    empty = _FakeDash(load_missing=True)
    customized = _FakeDash(existing={
        d.MANAGED_MARKER: "0.6.0",
        "views": [{"cards": [{"type": "markdown", "content": "Meine Änderungen"}]}],
    })
    hass = _FakeHass({"e1": _FakeCoordinator()}, lovelace=_FakeLovelace({
        "balcony-solar": empty, "mein-dashboard": customized,
    }), language="de")
    _patch_registry(monkeypatch, _registry_for_all_keys())
    await svc._handle_install_dashboard(hass, _Call({"dashboard": "balcony-solar"}))
    assert tuple(v["title"] for v in empty.saved["views"]) == ("Heute", "Verlauf", "Module", "Diagnose")
    assert customized.saved is None


def test_generated_live_summaries_do_not_use_server_side_templates():
    config = d.build_dashboard_config(
        entity_map=_full_entity_map(), measured_entities=[], version="1", language="de",
    )
    cards = _cards(config)
    for card in cards:
        if card["type"] == "markdown":
            assert not any(delimiter in card["content"] for delimiter in ("{{", "{%", "{#"))
    summaries = [card for card in cards if card["type"] == "custom:balcony-forecast-summary-card"]
    assert summaries == [
        {"type": "custom:balcony-forecast-summary-card", "display": "projection",
         "title": "Erwarteter Tagesertrag (AC)", "projection_sensor": "sensor.real_day_projection_ac"},
        {"type": "custom:balcony-forecast-summary-card", "display": "health",
         "title": "Verfügbarkeit der Messungen", "dc_sensor": "sensor.real_measured_dc_power_total",
         "ac_sensor": "sensor.real_measured_ac_power"},
        {"type": "custom:balcony-forecast-summary-card", "display": "health",
         "title": "Verfügbarkeit der Messungen", "dc_sensor": "sensor.real_measured_dc_power_total",
         "ac_sensor": "sensor.real_measured_ac_power"},
        {"type": "custom:balcony-forecast-summary-card", "display": "score",
         "title": "Letzte Prognosebewertung (DC)", "score_sensor": "sensor.real_daily_kwh_mae"},
    ]


@pytest.mark.parametrize("ac,dc", [(False, True), (True, False), (False, False)])
async def test_ui_reconfigured_meter_bindings(monkeypatch, ac, dc):
    """The registry retains removed entities, configured meters may be offline."""
    dash = _FakeDash(load_missing=True)
    coord = _FakeCoordinator(planes=["sensor.dc" if dc else None])
    coord._site.ac_actual_entity = "sensor.ac" if ac else None
    hass = _FakeHass({"e1": coord}, lovelace=_FakeLovelace({"balcony-solar": dash}))
    _patch_registry(monkeypatch, _registry_for_all_keys())
    await svc._handle_install_dashboard(hass, _Call({}))
    rendered = json.dumps(dash.saved)
    assert (f"sensor.{d.SENSOR_MEASURED_AC_POWER}" in rendered) == ac
    assert any(card.get("display") == "projection" for card in _cards(dash.saved)) == ac
    assert ("custom:balcony-power-history-card" in rendered) == dc
    assert ("Forecast vs. measured (DC power)" in rendered) == dc
    assert ("Forecast vs. measured (AC power)" in rendered) == ac


@pytest.mark.parametrize("ac,dc", [(False, True), (True, False), (True, True), (False, False)])
def test_generated_health_roles_survive_registry_resolution(ac, dc):
    """SPEC §18.2 keeps roles, never the transient sensor names."""
    bindings = _full_entity_map()
    if not ac:
        del bindings[d.SENSOR_MEASURED_AC_POWER]
    if not dc:
        del bindings[d.SENSOR_MEASURED_DC_TOTAL]
    config = d.build_dashboard_config(entity_map=bindings, measured_entities=[], version="1", entry_id="demo")
    cards = [card for card in _cards(config) if card.get("display") == "health"]
    assert len(cards) == (2 if ac or dc else 0)
    for card in cards:
        assert set(card.get("measurement_roles", ["ac_sensor", "dc_sensor"])) == {
            role for role, present in (("ac_sensor", ac), ("dc_sensor", dc)) if present
        }
        assert "ac_sensor" not in card and "dc_sensor" not in card
