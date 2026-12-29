"""HA adapter uses only configured DC sources, preserves forecasts and unloads."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.balcony_solar_forecast import _panel_weather
from custom_components.balcony_solar_forecast.core.types import (
    InverterGroup,
    PlaneConfig,
    SiteConfig,
    WeatherSlot,
)


def observer():
    at = datetime(2026, 6, 21, 10, tzinfo=UTC)
    planes = tuple(PlaneConfig(str(i), 90 if i < 2 else 180, 30, 400,
                              actual_entity=f"sensor.p{i}") for i in range(3))
    site = SiteConfig(0, 0, planes, (InverterGroup("A", ("0", "1"), 800),
                                    InverterGroup("B", ("2",), 800)))
    states = {p.actual_entity: SimpleNamespace(state="100", last_reported=at,
                                               attributes={"unit_of_measurement": "W"}) for p in planes}
    result = SimpleNamespace(slot_starts=tuple(at + timedelta(minutes=i) for i in (-30, -15, 0, 15, 30)))
    coord = SimpleNamespace(hass=SimpleNamespace(states=SimpleNamespace(get=states.get)),
                            _site=site, _last_result=result, last_update_success=True,
                            _intraday_reference=lambda result, at: {str(i): 100 for i in range(3)},
                            _cached_weather=lambda: None)
    return _panel_weather.PanelWeatherObserver(coord), coord, states, at


def test_common_change_with_kw_source_is_observational():
    monitor, coord, states, at = observer()
    states["sensor.p0"].state = ".1"
    states["sensor.p0"].attributes["unit_of_measurement"] = "kW"
    monitor.sample(at)
    assert monitor.summary()["state"] == "warming_up"
    at += timedelta(minutes=5)
    for key, state in states.items():
        state.last_reported = at
        state.state = ".06" if key == "sensor.p0" else "60"
    original = coord._last_result
    monitor.sample(at)
    assert monitor.summary()["state"] == "common_change"
    assert monitor.summary()["mode"] == "observational"
    assert coord._last_result is original


def test_failed_forecast_and_stale_ports_are_unknown():
    monitor, coord, states, at = observer()
    coord.last_update_success = False
    monitor.sample(at)
    assert monitor.summary()["reason"] == "forecast_unavailable"
    coord.last_update_success = True
    monitor.sample(at + timedelta(minutes=3))
    assert monitor.summary()["state"] == "unknown"


def test_start_is_idempotent_and_stop_unsubscribes(monkeypatch):
    monitor, coord, states, at = observer()
    subscriptions, removals = [], []
    def track(hass, action, **kwargs):
        subscriptions.append(kwargs)
        return lambda: removals.append(True)
    monkeypatch.setattr(_panel_weather, "async_track_time_change", track)
    monitor.start()
    monitor.start()
    monitor.stop()
    monitor.stop()
    assert subscriptions == [{"second": 0}]
    assert removals == [True]


@pytest.mark.parametrize('condition', ['clipped', 'ungrouped', 'horizontal', 'invalid_eta'])
def test_non_independent_or_electrically_limited_panels_are_unknown(condition):
    monitor, coord, states, at = observer()
    if condition == 'clipped':
        coord._site = replace(coord._site, groups=tuple(replace(g, ac_limit_w=100) for g in coord._site.groups))
    elif condition == 'ungrouped':
        coord._site = replace(coord._site, groups=())
    elif condition == 'horizontal':
        coord._site = replace(coord._site, planes=tuple(replace(p, tilt_deg=0) for p in coord._site.planes))
    else:
        coord._site = replace(coord._site, groups=tuple(replace(g, inverter_efficiency=0) for g in coord._site.groups))
    monitor.sample(at)
    assert monitor.summary()['state'] == 'unknown'
    assert monitor.summary()['reason'] == 'insufficient_diversity'


def test_weather_prior_uses_current_interval_and_model_change_restarts_history(monkeypatch):
    monitor, coord, states, at = observer()
    slot = WeatherSlot(start=at-timedelta(minutes=15), dni=0, dhi=0, temp_c=10, cloud_low=0, cloud_mid=0,
                           cloud_high=0, visibility_m=10000, ghi=1)
    current = WeatherSlot(start=at, dni=0, dhi=0, temp_c=10, cloud_low=100, cloud_mid=100,
                              cloud_high=100, visibility_m=10000, ghi=2)
    coord._generation = SimpleNamespace(
        result=coord._last_result, site=coord._site,
        weather=SimpleNamespace(slots=(slot, current)), provenance={},
    )
    monkeypatch.setattr(_panel_weather.bias, 'classify_cloud',
                        lambda **kwargs: 'overcast' if kwargs['ghi'] == 2 else 'clear')
    monitor.sample(at)
    assert monitor.summary()['forecast_class'] == 'overcast'
    coord._generation.weather = SimpleNamespace(slots=(replace(slot, start=at),))
    monitor.sample(at+timedelta(seconds=1))
    assert monitor.summary()['forecast_class'] == 'clear'
    at += timedelta(minutes=5)
    for state in states.values():
        state.last_reported = at
        state.state = '60'
    coord._last_result = SimpleNamespace(slot_starts=coord._last_result.slot_starts)
    monitor.sample(at)
    assert monitor.summary()['state'] == 'warming_up'
    assert monitor.summary()['common_ramp'] is None


def test_adjacent_azimuth_bins_are_not_independent_weather_evidence(monkeypatch):
    monitor,coord,states,at=observer()
    coord._site=replace(coord._site,planes=tuple(replace(p,azimuth_deg=22.4 if i<2 else 22.6,tilt_deg=70) for i,p in enumerate(coord._site.planes)))
    monkeypatch.setattr(_panel_weather.solpos,'sun_position',lambda *args:(22.5,45))
    monitor.sample(at)
    assert monitor.summary()['reason']=='insufficient_diversity'


def test_moving_shadow_edge_removes_one_orientation(monkeypatch):
    monitor, coord, states, at = observer()
    monkeypatch.setattr(_panel_weather.solpos, 'sun_position',
                        lambda time, *_: (180 if time <= at else 181, 50))
    monkeypatch.setattr(_panel_weather.plane_physics, 'static_beam_tau',
                        lambda plane, az, *_: 0 if plane.name == "2" and az > 180 else 1)
    monitor.sample(at)
    assert monitor.summary()["reason"] == "insufficient_diversity"


def test_fog_survives_minute_refresh_of_same_reference(monkeypatch):
    monitor, coord, states, at = observer()
    slot = WeatherSlot(start=at, dni=0, dhi=0, temp_c=10, cloud_low=100, cloud_mid=0, cloud_high=0,
                           visibility_m=200, ghi=100)
    weather = SimpleNamespace(slots=(slot,))
    monkeypatch.setattr(_panel_weather.bias, 'classify_cloud', lambda **kwargs: 'fog')
    monkeypatch.setattr(_panel_weather.solpos, 'sun_position', lambda *args: (135, 45))
    for minute in range(12):
        now = at + timedelta(minutes=minute)
        for state in states.values():
            state.last_reported = now
            state.state = '55'
        starts = coord._last_result.slot_starts
        planes = [SimpleNamespace(name=p.name, slow_watts=[100]*len(starts))
                  for p in coord._site.planes]
        result = SimpleNamespace(slot_starts=starts, plane_results=planes)
        coord._last_result = result
        coord._generation = SimpleNamespace(
            result=result, site=coord._site, weather=weather, day_factor={},
            provenance={"weather_sha256": "a" if minute < 11 else "b"},
        )
        monitor.sample(now)
        assert monitor.summary()["fog_likely"] == (minute == 10)


def test_history_snapshot_binds_measurement_to_reference_present_at_sampling(monkeypatch):
    monitor, coord, _, at = observer()
    previous_issue = at - timedelta(minutes=14)
    coord.data = {"issued_at": previous_issue.isoformat()}
    captured_at = at + timedelta(milliseconds=250)
    monkeypatch.setattr(_panel_weather.dt_util, "utcnow", lambda: captured_at)
    assert monitor.history_snapshot() is None

    monitor.sample(at)
    coord.data = {"issued_at": (at + timedelta(seconds=1)).isoformat()}
    coord._last_result = SimpleNamespace(slot_starts=coord._last_result.slot_starts)
    snapshot = monitor.history_snapshot()
    assert snapshot["state"] == "warming_up"
    assert snapshot["sampled_at"] == at.isoformat()
    assert snapshot["captured_at"] == captured_at.isoformat()
    assert snapshot["reference_issued_at"] == previous_issue.isoformat()
    assert snapshot["forecast_generation"] == "1"

    next_sample = at + timedelta(minutes=1)
    captured_at = next_sample + timedelta(milliseconds=250)
    monitor.sample(next_sample)
    assert monitor.history_snapshot()["forecast_generation"] == "2"

    coord.last_update_success = False
    monitor.sample(at + timedelta(minutes=2))
    assert monitor.history_snapshot() is None


@pytest.mark.parametrize("role", ["DC", "AC"])
def test_observer_and_dashboard_use_canonical_unambiguous_ports(monkeypatch, role):
    from custom_components.balcony_solar_forecast._services import _measured_entities

    monitor, coord, _, at = observer()
    a, b, c = coord._site.planes
    coord._site = replace(
        coord._site,
        planes=(a, replace(b, actual_entity="Sensor.P0") if role == "DC" else b,
                replace(c, actual_entity="Sensor.P2")),
        ac_actual_entity="Sensor.P1" if role == "AC" else None,
    )
    frames = []
    original = monitor._monitor.observe

    def observe(frame, **kwargs):
        frames.append(frame)
        return original(frame, **kwargs)

    monkeypatch.setattr(monitor._monitor, "observe", observe)
    monitor.sample(at)
    expected = [("0", "sensor.p0"), ("2", "sensor.p2")] if role == "AC" else [("2", "sensor.p2")]
    actual = ([panel.source for panel in frames[0].panels], _measured_entities(coord))
    assert actual == ([entity for _, entity in expected], expected)


@pytest.mark.parametrize(("visibility", "regime", "likely"), [
    (0, "visibility_fog", True), (999, "visibility_fog", True),
    (1000, "low_cloud", False), (None, "low_cloud_unknown_visibility", False),
])
def test_winter_clouds_need_visibility_for_a_local_fog_hint(monkeypatch, visibility, regime, likely):
    monitor, coord, states, summer = observer()
    at = summer.replace(month=12)
    slot = WeatherSlot(at, 30, 0, 30, 4, cloud_low=100, visibility_m=visibility)
    monkeypatch.setattr(_panel_weather.solpos, "sun_position", lambda *args: (135, 45))
    starts = tuple(t.replace(month=12) for t in coord._last_result.slot_starts)
    result = SimpleNamespace(slot_starts=starts, plane_results=[
        SimpleNamespace(name=p.name, slow_watts=[100]*len(starts)) for p in coord._site.planes
    ])
    coord._last_result = result
    coord._generation = SimpleNamespace(
        result=result, site=coord._site, weather=SimpleNamespace(slots=(slot,)),
        day_factor={}, provenance={"weather_sha256": "winter"},
    )
    for minute in range(11):
        now = at + timedelta(minutes=minute)
        for state in states.values():
            state.last_reported = now
            state.state = "55"
        monitor.sample(now)
    evidence = monitor.summary()
    assert evidence["forecast_class"] == "fog" and evidence["persistent_damping"]
    assert evidence["fog_likely"] is likely
    assert evidence.get("forecast_regime") == regime
