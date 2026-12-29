"""Check module-level authorization and degraded diagnostic output."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")

from homeassistant.helpers import entity_registry
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _services
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    PlaneConfig,
)
from custom_components.balcony_solar_forecast.sensor import MeasuredDcTotalSensor
from tests.helpers.recorder import power_metadata
from tests.helpers.weather import NOW, _coord, _om_payload


def test_available_total_exposes_no_module_bindings():
    coord = _coord()
    sensor = MeasuredDcTotalSensor(coord, ["sensor.hidden"], source_wps=[400.0])
    sensor._value = 200.0
    sensor._reporting = 1
    sensor._rejected_sources = ["sensor.other_private"]
    assert sensor.available
    assert sensor.native_value == 200.0
    assert sensor.extra_state_attributes == {
        "channels_total": 1, "channels_reporting": 1, "channels_rejected": 1,
    }


@pytest.mark.parametrize("revoke", [None, "sensor.readable", "sensor.total", "outage", "no_meter", "complete", "bad_unit"])
async def test_history_checks_each_source_and_rechecks_permissions(monkeypatch, revoke):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import statistics

    coord = SimpleNamespace(_site=SimpleNamespace(planes=(
        PlaneConfig("Readable", 180.0, 0.0, 400.0, actual_entity="sensor.readable"),
        PlaneConfig("Hidden", 180.0, 0.0, 500.0, actual_entity="sensor.hidden"),
    )))
    if revoke in ("complete", "bad_unit"):
        coord._site.planes = coord._site.planes[:1]
    if revoke == "no_meter":
        coord._site.planes = (coord._site.planes[0], PlaneConfig("Unused", 180, 0, 400))
    hass = SimpleNamespace(
        data={DOMAIN: {"site": coord}},
        services=SimpleNamespace(has_service=lambda *_: False, async_register=lambda *a, **kw: None),
    )
    row = SimpleNamespace(platform=DOMAIN, config_entry_id="site", unique_id="site_measured_dc_power_total", disabled_by=None)
    monkeypatch.setattr(entity_registry, "async_get", lambda _hass: SimpleNamespace(async_get=lambda _entity: row))
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(hours=1))
    grants = {"sensor.total", "sensor.readable"}
    queries, replies, errors = [], [], []

    def read(_hass, start, end, statistic_ids, period, units, fields):
        queries.append((statistic_ids, period, units, fields))
        row = {"start": NOW.timestamp(), "mean": 100.0, "min": 90.0, "max": 110.0}
        return {"sensor.readable": [row], "sensor.hidden": [row]}

    async def executor(target):
        if revoke == "outage":
            raise RuntimeError("sensitive Recorder details")
        result = target()
        if revoke in grants:
            grants.remove(revoke)
        return result

    monkeypatch.setattr(statistics, "get_metadata", (lambda *a, **k: {}) if revoke == "bad_unit" else power_metadata)
    monkeypatch.setattr(statistics, "statistics_during_period", read)
    monkeypatch.setattr(recorder, "get_instance", lambda _hass: SimpleNamespace(async_add_executor_job=executor))
    connection = SimpleNamespace(
        user=SimpleNamespace(permissions=SimpleNamespace(check_entity=lambda entity, _policy: entity in grants)),
        send_result=lambda *args: replies.append(args), send_error=lambda *args: errors.append(args),
    )
    _services.async_register_services(hass)
    endpoint = hass.data["websocket_api"].get(f"{DOMAIN}/measurement_history")
    assert endpoint is not None, "Recorder history must be read through the per-source checked endpoint"
    handle, schema = endpoint
    msg = schema({
        "id": 1, "type": f"{DOMAIN}/measurement_history", "entity_id": "sensor.total", "entry_id": "site",
        "start_time": NOW.isoformat(), "end_time": (NOW + timedelta(hours=1)).isoformat(),
    })
    await handle.__wrapped__(hass, connection, msg)
    if revoke == "outage":
        assert not replies and errors == [(1, "recorder_unavailable", "Recorder unavailable")]
        return
    if revoke == "bad_unit":
        assert not queries and not errors
        assert replies[0][1].get("site_comparable") is False
        assert replies[0][1]["rejected_sources"] == {"sensor.readable": "missing_statistics_metadata"}
        return
    assert queries == [
        ({"sensor.readable"}, "hour", {"power": "W"}, {"mean"}),
        ({"sensor.readable"}, "5minute", {"power": "W"}, {"min", "mean", "max"}),
    ]
    if revoke == "sensor.total":
        assert errors and errors[0][:2] == (1, "unauthorized")
        assert not replies
    elif revoke == "sensor.readable":
        assert not errors
        assert replies == [(1, {"sources": [], "source_names": [], "source_limits_w": [], "site_comparable": False, "statistics": {}, "hourly_energy": {}})]
    else:
        assert not errors
        assert replies == [(1, {
            "sources": ["sensor.readable"], "source_names": ["Readable"], "source_limits_w": [500.0],
            "site_comparable": revoke == "complete",
            "statistics": {"sensor.readable": [{"start": int(NOW.timestamp() * 1000), "mean": 100.0}]},
            "hourly_energy": {"sensor.readable": [
                {"start": int(NOW.timestamp() * 1000), "wh": 100 / 12, "samples": 1},
            ]},
        })]


async def test_history_rejects_more_than_eight_days_before_recorder_access(monkeypatch):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import statistics

    coord = SimpleNamespace(_site=SimpleNamespace(planes=(
        PlaneConfig("Readable", 180.0, 0.0, 400.0, actual_entity="sensor.readable"),
    )))
    hass = SimpleNamespace(
        data={DOMAIN: {"site": coord}},
        services=SimpleNamespace(has_service=lambda *_: False, async_register=lambda *a, **kw: None),
    )
    row = SimpleNamespace(platform=DOMAIN, config_entry_id="site", unique_id="site_measured_dc_power_total", disabled_by=None)
    monkeypatch.setattr(entity_registry, "async_get", lambda _hass: SimpleNamespace(async_get=lambda _entity: row))
    reads, recorder_accesses, replies, errors = [], [], [], []

    def read(_hass, start, end, statistic_ids, period, units, fields):
        reads.append((start, end, statistic_ids))
        return {}

    async def executor(target):
        return target()

    def get_recorder(hass_arg):
        recorder_accesses.append(hass_arg)
        return SimpleNamespace(async_add_executor_job=executor)

    monkeypatch.setattr(statistics, "get_metadata", power_metadata)
    monkeypatch.setattr(statistics, "statistics_during_period", read)
    monkeypatch.setattr(recorder, "get_instance", get_recorder)
    connection = SimpleNamespace(
        user=SimpleNamespace(permissions=SimpleNamespace(check_entity=lambda entity, _policy: entity in {
            "sensor.total", "sensor.readable",
        })),
        send_result=lambda *args: replies.append(args), send_error=lambda *args: errors.append(args),
    )
    _services.async_register_services(hass)
    handle, schema = hass.data["websocket_api"][f"{DOMAIN}/measurement_history"]
    limit = NOW + timedelta(days=8)
    request = {
        "id": 1, "type": f"{DOMAIN}/measurement_history", "entity_id": "sensor.total", "entry_id": "site",
        "start_time": NOW.isoformat(), "end_time": limit.isoformat(),
    }

    await handle.__wrapped__(hass, connection, schema(request))
    assert [reply[0] for reply in replies] == [1]
    assert not errors

    too_long = dict(request, id=2, end_time=(limit + timedelta(seconds=1)).isoformat())
    await handle.__wrapped__(hass, connection, schema(too_long))
    assert errors == [(2, "invalid_format", "Invalid measurement history window")]
    assert [reply[0] for reply in replies] == [1]
    assert recorder_accesses == [hass]
    assert reads == [(NOW, limit, {"sensor.readable"})] * 2


async def test_fallback_reports_only_active_corrections_from_its_generation(monkeypatch):
    coord = _coord()
    coord._weather.restore({
        "payload": _om_payload(start_iso="2026-07-05T12:15"),
        "fetched_at": (NOW - timedelta(hours=30)).isoformat(),
    })
    coord._last_attempt_at = NOW
    coord._intraday_scalar = 1.3
    coord._bias_state = BiasState(cells={"clear|midday": BiasCell(theta=1.3, covariance=1.0, n=99)})
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW)
    data = await coord._async_update_data()
    assert data["status"] == "physics_fallback"
    assert data["correction_source"] == "none"
    assert data["intraday_scalar"] == 1.0
    status = data["learner_status"]
    assert not status["fast_active"] and not status["slow_active"]
    assert status["fast"] == "frozen"
    assert status["day_ahead"] == "frozen"
    assert data["bias_cells"]["clear|midday"] == {
        "cloud_class": "clear", "day_part": "midday", "theta": 1.3, "n": 99, "applied": 1.0, "clamped": False,
    }
    assert coord._intraday_scalar == 1.3


async def test_history_integrates_only_closed_unambiguous_dc_intervals(monkeypatch):
    """A sparse hour does not earn one hour of production or coverage."""
    from homeassistant.components import recorder
    from homeassistant.components.recorder import statistics

    site = SimpleNamespace(planes=(PlaneConfig("East", 180, 0, 400, actual_entity="sensor.east"),))
    hass = SimpleNamespace(data={DOMAIN: {"site": SimpleNamespace(_site=site)}})
    row = SimpleNamespace(platform=DOMAIN, config_entry_id="site", unique_id="site_measured_dc_power_total", disabled_by=None)
    monkeypatch.setattr(entity_registry, "async_get", lambda _hass: SimpleNamespace(async_get=lambda _entity: row))
    replies = []
    connection = SimpleNamespace(
        user=SimpleNamespace(permissions=SimpleNamespace(check_entity=lambda *_: True)),
        send_result=lambda _id, reply: replies.append(reply), send_error=lambda *_: pytest.fail("history unavailable"),
    )
    now = NOW + timedelta(hours=8, minutes=8)
    monkeypatch.setattr(dt_util, "utcnow", lambda: now)

    def sample(minutes, watts=120, **overrides):
        return {"start": (NOW + timedelta(minutes=minutes)).timestamp(),
                "mean": watts, "min": watts, "max": watts, **overrides}

    def read(_hass, start, end, statistic_ids, period, units, fields):
        assert statistic_ids == {"sensor.east"}
        if period == "hour":
            return {"sensor.east": [
                *(sample(i * 60) for i in range(7)), sample(360), sample(420, 501), sample(480),
            ]}
        assert period == "5minute" and fields == {"min", "mean", "max"}
        return {"sensor.east": [
            sample(-5), sample(0), sample(5), sample(5, None), sample(10, -1), sample(15, True),
            sample(20, 501), sample(25, max=501), sample(30, min=121), sample(35, float("nan")),
            sample(40), sample(40), sample(46),
            *(sample(60 + i * 5, 0) for i in range(12)),
            sample(120, None), sample(125, -1),
            *(sample(240 + i * 5, 150) for i in reversed(range(12))),
            sample(301), sample(480), sample(485), sample(540),
        ]}

    async def executor(target):
        return target()

    monkeypatch.setattr(statistics, "get_metadata", power_metadata)
    monkeypatch.setattr(statistics, "statistics_during_period", read)
    monkeypatch.setattr(recorder, "get_instance", lambda _hass: SimpleNamespace(async_add_executor_job=executor))
    request = {
        "id": 1, "entity_id": "sensor.total", "entry_id": "site",
        "start_time": NOW.isoformat(), "end_time": (NOW + timedelta(hours=10)).isoformat(),
    }
    await _services._websocket_measurement_history.__wrapped__(hass, connection, request)
    result = replies[0]
    energy = result.get("hourly_energy", {}).get("sensor.east")
    # Read the pre-extension contract too, so the parent fails on measured
    # energy rather than a missing field or a changed callable signature.
    first = energy[0]["wh"] if energy else result["statistics"]["sensor.east"][0]["mean"]
    assert first == 10, "one closed five-minute sample at 120 W supplies only 10 Wh"
    assert energy == [
        {"start": int((NOW + timedelta(hours=h)).timestamp() * 1000), "wh": wh, "samples": n}
        for h, wh, n in [(0, 10, 1), (1, 0, 12), (3, 120, None), (4, 150, 12), (8, 10, 1)]
    ]

    # Query endpoints can also be earlier than the current time. Reject
    # a split leading hour and the final bin still open at the requested end.
    request.update(start_time=(NOW + timedelta(minutes=2)).isoformat(),
                   end_time=(NOW + timedelta(minutes=69)).isoformat())
    await _services._websocket_measurement_history.__wrapped__(hass, connection, request)
    assert replies[1]["hourly_energy"]["sensor.east"] == [
        {"start": int((NOW + timedelta(hours=1)).timestamp() * 1000), "wh": 0, "samples": 1},
    ]
