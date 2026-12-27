"""Contracts at the editor, issued forecast, diagnostics and store boundaries."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.balcony_solar_forecast import _sensor_forecast
from custom_components.balcony_solar_forecast._issued_response import (
    issued_forecast_response,
)
from custom_components.balcony_solar_forecast._site_validation import (
    SiteValidationError,
    validate_site,
)
from custom_components.balcony_solar_forecast.const import (
    DATA_KEY_BAND_SOURCE_AC,
    DATA_KEY_ENERGY_TODAY_AC_P10,
    FORECAST_RESP_KEY_P10,
    STORAGE_DATA_VERSION_V3,
    STORE_KEY_BIAS_STATE,
    STORE_KEY_COMPARISON_RING,
    STORE_KEY_DRIFT_STATE,
)
from custom_components.balcony_solar_forecast.core import learning_inputs
from custom_components.balcony_solar_forecast.core.types import (
    DriftState,
    ForecastResult,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)
from custom_components.balcony_solar_forecast.store import ForecastStore, validate_state
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.setup_flow import make_setup_flow
from tests.helpers.store import FakeStore


def _site():
    return {
        "latitude": 52,
        "longitude": 13,
        "planes": [{"name": "Panel", "azimuth_deg": 180, "tilt_deg": 45, "wp": 400}],
    }


def test_seasonal_horizon_requires_leafed_tau_even_with_zero_bare_tau():
    site = _site()
    row = {"azimuth_deg": 180, "elevation_deg": 30, "tau": 0.4,
           "seasonal": True, "tau_bare": 0}
    site["planes"][0]["horizon"] = [row]
    with pytest.raises(SiteValidationError) as invalid:
        validate_site(site)
    assert (invalid.value.code, invalid.value.path) == (
        "seasonal_missing_tau", "site.planes[0].horizon[0].tau_leafed",
    )
    row["tau_leafed"] = 1
    horizon, = validate_site(site).planes[0].horizon
    assert (horizon.tau_leafed, horizon.tau_bare) == (1, 0)


async def test_advanced_editor_rejects_boolean_wp_before_conversion(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    site = _site()
    site["planes"][0]["wp"] = True
    payload = {"name": "Terrasse", "site": site,
               "fetch_interval_seconds": 1800, "recompute_interval_seconds": 900}
    form = await flow.async_step_advanced(payload)
    assert form["type"] == "form" and writes == []
    assert form["errors"] == {"site": "bad_wp"}
    assert form["description_placeholders"]["validation_path"] == "site.planes[0].wp"

    site["planes"][0]["wp"] = 1
    site["groups"] = []
    assert (await flow.async_step_advanced(payload))["type"] == "create_entry"
    assert writes[0]["data"]["site"]["planes"][0]["wp"] == 1
    assert writes[0]["data"]["site"]["groups"] == []


def test_hourly_diagnostics_choose_energy_and_keep_first_class_on_tie(monkeypatch):
    start = datetime(2026, 7, 5, 12, tzinfo=UTC)
    stamps = tuple(start + timedelta(minutes=15 * index) for index in range(8))
    # Three clear slots contribute 120 Wh. The single later overcast slot
    # contributes 130 Wh in the first hour and exactly 120 Wh in the second.
    watts = (160, 160, 160, 520, 160, 160, 160, 480)
    weather = WeatherSeries(tuple(WeatherSlot(stamp, 100, 100, 100, 20) for stamp in stamps))
    monkeypatch.setattr(learning_inputs.bias, "classify_forecast_slot",
                        lambda slot, **_: "overcast" if slot.start.minute == 45 else "clear")
    result = ForecastResult(stamps, watts, (), {})
    day = start.date().isoformat()
    first = start.isoformat()
    second = (start + timedelta(hours=1)).isoformat()

    classes, transitions, _ = learning_inputs.hourly_learning_weather(
        SiteConfig(52, 13, (), ()), weather, result, day, UTC,
    )
    assert classes == {first: "overcast", second: "clear"}
    assert transitions == (first, second)


def test_p10_band_source_tracks_authoritative_value_even_at_zero():
    coord = SimpleNamespace(last_update_success=True, data={
        DATA_KEY_ENERGY_TODAY_AC_P10: None,
        DATA_KEY_BAND_SOURCE_AC: "ensemble",
    })
    sensor = _sensor_forecast.EnergyBandSensor.__new__(_sensor_forecast.EnergyBandSensor)
    sensor.coordinator = coord
    sensor._band = FORECAST_RESP_KEY_P10
    assert sensor.native_value is None
    assert sensor.extra_state_attributes is None

    coord.data[DATA_KEY_ENERGY_TODAY_AC_P10] = 0.0
    assert sensor.native_value == 0.0
    assert sensor.extra_state_attributes == {"band_source": "ensemble"}


async def test_corrupt_bias_load_is_neutral_and_keeps_valid_drift():
    state = {
        "schema_version": STORAGE_DATA_VERSION_V3,
        STORE_KEY_BIAS_STATE: ["invalid section"],
        STORE_KEY_DRIFT_STATE: DriftState(fast_disabled=True, fast_option_seen=True).to_dict(),
    }
    store = ForecastStore(None, "entry", store=FakeStore(state))
    await store.async_load()
    coordinator = _make_coordinator(store)
    coordinator._learner_states_loaded = False
    coordinator._load_learner_states()

    assert coordinator._learner_states_loaded
    assert coordinator._bias_state.cells == {}
    assert coordinator._drift_state.fast_disabled is True


def test_legacy_comparison_ring_retains_latest_valid_days():
    first = date(2026, 1, 1)
    days = [(first + timedelta(days=index)).isoformat() for index in range(92)]
    # Reverse insertion order so retaining by dictionary order drops the wrong days.
    ring = {day: {"Meter": 2.5} for day in reversed(days)}
    ring[days[-1]] = "invalid row"
    ring[days[-2]] = {"Meter": 3.25, "Invalid": float("inf")}
    state = validate_state({
        "schema_version": STORAGE_DATA_VERSION_V3,
        STORE_KEY_COMPARISON_RING: ring,
    })

    expected = dict.fromkeys(days[1:-2], {"Meter": 2.5})
    expected[days[-2]] = {"Meter": 3.25}
    assert state[STORE_KEY_COMPARISON_RING] == expected


def test_legacy_issued_site_curve_survives_explicit_request_for_module_curves(monkeypatch):
    from homeassistant.util import dt as dt_util

    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", UTC)
    monkeypatch.setattr(dt_util, "as_local", lambda when: when.astimezone(UTC))
    day = date(2026, 7, 5)
    stamp = "2026-07-05T12:00:00+00:00"
    stored = {"version": 1, "issued_at": "2026-07-04T23:00:00+00:00",
              "status": "fresh", "hourly_wh": {stamp: 100}, "daily_kwh": {day.isoformat(): 0.1}}
    response = issued_forecast_response(
        day, stored, day.isoformat(), zone_matches=True, current_eta=lambda: 0.92,
        include_history=False, include_planes=True,
    )["result"]

    assert response["available"] is True
    assert response["hourly_wh"] == {stamp: 100.0}
    assert response["hourly_wh_ac"] == {stamp: 92.0}
    assert response["daily_wh"] is None
    assert response["per_plane"] == {}


def test_new_site_preloads_exactly_one_neutral_400_wp_plane():
    from custom_components.balcony_solar_forecast.config_flow import _current_values

    values = _current_values(None, hass_config=SimpleNamespace(latitude=-34.9, longitude=138.6))
    site = validate_site(values["site"])
    plane, = site.planes
    assert (site.latitude, site.longitude) == (-34.9, 138.6)
    assert (plane.wp, plane.actual_entity, plane.horizon) == (400.0, None, ())


def test_editor_efficiency_upper_boundary():
    site = _site()
    site["planes"][0]["efficiency"] = 1.0
    assert validate_site(site).planes[0].efficiency == 1.0
    site["planes"][0]["efficiency"] = 1.01
    with pytest.raises(SiteValidationError) as invalid:
        validate_site(site)
    assert (invalid.value.code, invalid.value.path) == ("bad_efficiency", "site.planes[0].efficiency")


def test_editor_group_ac_limit_upper_boundary():
    from custom_components.balcony_solar_forecast._site_validation import AC_LIMIT_MAX_W

    site = _site()
    group = {"name": "Inverter", "plane_names": ["Panel"], "ac_limit_w": AC_LIMIT_MAX_W}
    site["groups"] = [group]
    assert validate_site(site).groups[0].ac_limit_w == AC_LIMIT_MAX_W
    group["ac_limit_w"] += 1
    with pytest.raises(SiteValidationError) as invalid:
        validate_site(site)
    assert (invalid.value.code, invalid.value.path) == ("bad_ac_limit", "site.groups[0].ac_limit_w")


def test_future_store_schema_warns_and_discards_evidence(caplog):
    import logging

    with caplog.at_level(logging.WARNING):
        state = validate_state({
            "schema_version": 999,
            STORE_KEY_DRIFT_STATE: DriftState(fast_disabled=True).to_dict(),
        })

    assert state["schema_version"] == STORAGE_DATA_VERSION_V3
    assert state[STORE_KEY_DRIFT_STATE]["fast_disabled"] is False
    assert any("schema 999" in record.message for record in caplog.records)


def test_empty_store_bias_has_no_learning_evidence():
    store = ForecastStore(None, "entry", store=FakeStore())
    assert store.get_bias_state().get_bias("overcast", "midday") == 1.0
    assert not store.get_shademap_state().channels
    assert not store.get_drift_state().daily_mae
    assert not store.get_drift_state().loss_evidence


async def test_scoreboard_day_keeps_full_value_through_flush_and_reload():
    from custom_components.balcony_solar_forecast.core.types import (
        DayScore,
        ScoreboardState,
    )

    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    day = "2026-07-06"
    score = DayScore(day, "clear", measured_kwh=9, engine_kwh=10,
                     engine_daily_abs_err=1, engine_hourly_mae=142.5)
    store.set_scoreboard_state(ScoreboardState(days={day: score}))
    await store.async_flush()
    reloaded = ForecastStore(None, "entry", store=FakeStore(backend.saved))
    await reloaded.async_load()
    assert reloaded.get_scoreboard_state().days == {day: score}


async def test_drift_repair_issue_stays_scoped_and_persistent_on_reload(monkeypatch):
    from homeassistant.helpers import issue_registry
    from homeassistant.helpers.issue_registry import IssueSeverity

    from custom_components.balcony_solar_forecast import _nightly
    from custom_components.balcony_solar_forecast.core.drift import DriftDecision

    issues = {}
    monkeypatch.setattr(issue_registry, "async_create_issue",
                        lambda hass, domain, key, **fields: issues.update({(domain, key): fields}))
    monkeypatch.setattr(issue_registry, "async_delete_issue",
                        lambda hass, domain, key: issues.pop((domain, key), None))
    backend = FakeStore()
    store = ForecastStore(None, "e1", store=backend)
    coordinator = _make_coordinator(store)
    coordinator.entry.data = {"day_ahead_bias_enabled": True}
    coordinator.rebuild_learner_config()
    monkeypatch.setattr(coordinator, "_restore_layer_snapshot", lambda *_: None)
    _nightly._apply_drift_decision(
        coordinator, DriftDecision({}, {}, 7, 0, date(2026, 7, 5), None),
    )
    key = ("balcony_solar_forecast", "fast_learner_auto_disabled_e1")
    assert set(issues) == {key}
    assert issues[key]["is_persistent"] is True
    assert issues[key]["severity"] is IssueSeverity.WARNING
    assert issues[key]["translation_key"] == "fast_learner_auto_disabled"

    await store.async_flush()
    reloaded = ForecastStore(None, "e1", store=FakeStore(backend.saved))
    await reloaded.async_load()
    restarted = _make_coordinator(reloaded)
    restarted.entry.data = coordinator.entry.data.copy()
    restarted._learner_states_loaded = False
    restarted._load_learner_states()
    restarted.rebuild_learner_config()

    assert restarted._drift_state.day_ahead_disabled is True
    assert set(issues) == {key}


async def test_reconfigure_preview_names_geometrically_changed_module(monkeypatch):
    from copy import deepcopy

    flow, _ = make_setup_flow(monkeypatch)
    before = {"site": _site(), "fetch_interval_seconds": 1800, "recompute_interval_seconds": 900}
    entry = SimpleNamespace(data=deepcopy(before), options={})
    updates = []
    flow.hass.config_entries.async_update_entry = lambda *args, **kwargs: updates.append(kwargs)
    monkeypatch.setattr(flow, "_get_reconfigure_entry", lambda: entry)
    proposed = deepcopy(before)
    proposed["site"]["planes"][0]["tilt_deg"] = 65

    form = await flow.async_step_reconfigure(proposed)

    assert form["step_id"] == "confirm_changes"
    preview = form["description_placeholders"]
    assert preview["modules"] == "Panel"
    assert "tilt_deg" in preview["fields"]
    assert "reopens learning" in preview["learning_effect"]
    assert entry.data == before
    assert updates == []
