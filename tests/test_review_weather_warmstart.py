"""An unusable restored image cannot masquerade as an available forecast."""

from datetime import timedelta

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.balcony_solar_forecast import coordinator as coord_mod
from custom_components.balcony_solar_forecast.const import (
    MAX_PAYLOAD_AGE_HOURS,
    STATUS_CACHED,
    STATUS_PHYSICS_FALLBACK,
)
from tests.helpers.weather import (
    NOW,
    _coord,
    _FakeFetcher,
    _om_payload,
    _warm_coordinator,
)


@pytest.mark.parametrize("kind", ["expired_intervals", "missing_components"])
async def test_warm_start_requires_usable_weather_after_failed_fetch(monkeypatch, kind):
    if kind == "expired_intervals":
        # Last slot ends precisely now. The payload is young, but every slot
        # lies wholly in the past after applying the backward-average shift.
        payload = _om_payload(start_iso=NOW.isoformat(), n_quarters=1)
    else:
        payload = _om_payload()
        payload["minutely_15"]["direct_normal_irradiance"] = [
            None for _ in payload["minutely_15"]["time"]
        ]
    coord = _warm_coordinator(monkeypatch, payload, timedelta(minutes=20))
    with pytest.raises(UpdateFailed, match="no usable future intervals"):
        await coord._async_update_data()
    assert coord._last_result is None
    assert coord._last_error == "provider down"


@pytest.mark.parametrize(("age", "status"), [
    (timedelta(minutes=20), STATUS_CACHED),
    (timedelta(hours=MAX_PAYLOAD_AGE_HOURS, minutes=1), STATUS_PHYSICS_FALLBACK),
])
async def test_in_progress_usable_slot_preserves_age_ladder(monkeypatch, age, status):
    payload = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat(), n_quarters=1)
    # Five minutes after the start of the still-usable backward-average slot.
    coord = _warm_coordinator(monkeypatch, payload, age)
    monkeypatch.setattr(coord_mod.dt_util, "utcnow", lambda: NOW + timedelta(minutes=5))
    data = await coord._async_update_data()
    assert data["status"] == status
    assert data["degraded"]
    assert data["weather_age_seconds"] == (age + timedelta(minutes=5)).total_seconds()


async def test_current_response_exports_raw_curve_publication_and_weather_mask(monkeypatch):
    from custom_components.balcony_solar_forecast._forecast_presenter import (
        _build_forecast_response,
    )
    from custom_components.balcony_solar_forecast.const import DOMAIN

    payload = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat())
    payload["minutely_15"]["diffuse_radiation"][0] = None
    coord = _warm_coordinator(monkeypatch, payload, timedelta(minutes=20))
    coord.data = await coord._async_update_data()
    coord.last_update_success = True
    coord.hass.data = {DOMAIN: {"synthetic": coord}}
    entry = _build_forecast_response(coord.hass, "synthetic")["entries"]["synthetic"]
    assert entry.get("published_at") == NOW.isoformat()
    assert entry.get("raw_hourly_wh") == coord.data["raw_hourly_wh"]
    assert entry.get("invalid_weather_slots") == [NOW.isoformat()]


async def test_opt_in_capture_metadata_binds_published_result_and_confirms_night(monkeypatch):
    from custom_components.balcony_solar_forecast._forecast_presenter import (
        _build_forecast_response,
    )
    from custom_components.balcony_solar_forecast.const import DOMAIN
    from scripts.validation.capture_lead_time import _binding_sha256

    night = NOW.replace(hour=0)
    payload = _om_payload(start_iso=(night + timedelta(minutes=15)).isoformat(), n_quarters=4)
    m15 = payload["minutely_15"]
    m15.update({field: [0] * 4 for field in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation")})
    m15["direct_normal_irradiance"][1] = None
    coord = _warm_coordinator(monkeypatch, payload, timedelta(minutes=20))
    coord._last_fetched_at = night - timedelta(minutes=20)
    monkeypatch.setattr(coord_mod.dt_util, "utcnow", lambda: night)
    coord.data = await coord._async_update_data()
    coord.last_update_success = True
    eid = coord.entry.entry_id
    coord.hass.data = {DOMAIN: {eid: coord}}
    default = _build_forecast_response(coord.hass, eid)["entries"][eid]
    assert "dc_bindings_sha256" not in default
    assert "forecast_series" not in default
    original = coord.data["provenance"]
    # Later live state must not change the identity of this published curve.
    monkeypatch.setattr(coord, "_config_fingerprint", lambda: "different-live-geometry")
    meta = _build_forecast_response(coord.hass, eid, include_capture_metadata=True)["entries"][eid]
    expected = _binding_sha256({
        "entry_id": eid,
        "dc_sources": {p.name: p.actual_entity for p in coord._site.planes if p.actual_entity},
    })
    assert meta["dc_bindings_sha256"] == meta["forecast_dc_bindings_sha256"] == expected
    assert meta.get("forecast_series") == {
        "config_sha256": original["series_config_sha256"],
        "model_contract": original["model_contract"],
        "integration_version": original["integration_version"],
        "status": coord.data["status"],
    }
    assert meta["night_zero_slots"] == [
        (night + timedelta(minutes=15 * i)).isoformat() for i in (0, 2, 3)
    ]
    assert meta["invalid_weather_slots"] == [(night + timedelta(minutes=15)).isoformat()]


@pytest.mark.parametrize("change", ["switch", "geometry", "bands", "weather_zone", "evolving_state"])
def test_capture_series_separates_static_inputs_but_not_ongoing_learning(change):
    from dataclasses import replace

    from custom_components.balcony_solar_forecast._forecast_presenter import (
        _build_forecast_response,
    )
    from custom_components.balcony_solar_forecast.const import DOMAIN

    coord = _coord()
    coord.last_update_success = True
    eid = coord.entry.entry_id
    coord.hass.data = {DOMAIN: {eid: coord}}

    def issue():
        coord.data = {"status": "fresh", "provenance": coord._calculation_provenance(None)}
        entry = _build_forecast_response(coord.hass, eid, include_capture_metadata=True)["entries"][eid]
        return entry["forecast_series"]["config_sha256"]

    original = issue()
    if change == "switch":
        coord._learner_config = replace(coord._learner_config, slow_enabled=not coord._learner_config.slow_enabled)
    elif change == "bands":
        coord._quantiles_enabled = not coord._quantiles_enabled
    elif change == "geometry":
        p, other = coord._site.planes
        coord._site = replace(coord._site, planes=(replace(p, tilt_deg=p.tilt_deg + .0001), other))
    elif change == "weather_zone":
        coord.hass.config.time_zone = "Pacific/Auckland"
    else:
        coord._intraday_scalar = .711
    if change == "evolving_state":
        assert issue() == original
    else:
        assert issue() != original


@pytest.mark.parametrize(("hours", "status"), [
    (2, STATUS_CACHED), (25, STATUS_PHYSICS_FALLBACK),
])
async def test_cancelled_forecast_keeps_published_source_in_diagnostics(monkeypatch, hours, status):
    import asyncio
    from types import SimpleNamespace

    from custom_components.balcony_solar_forecast.const import DOMAIN
    from custom_components.balcony_solar_forecast.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    payload = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat(), n_quarters=12)
    coord = _warm_coordinator(monkeypatch, payload, timedelta(hours=hours))
    coord.data = await coord._async_update_data()
    coord.last_update_success = True
    assert coord.data["status"] == status
    eid = coord.entry.entry_id
    coord.hass.data = {DOMAIN: {eid: coord}}
    entry = SimpleNamespace(entry_id=eid, data={}, options={}, title="Test")
    coord._fetcher = _FakeFetcher([payload])
    monkeypatch.setattr(coord_mod.dt_util, "utcnow", lambda: NOW + timedelta(minutes=31))

    async def cancel_after_fetch(*args):
        raise asyncio.CancelledError

    with monkeypatch.context() as patch:
        patch.setattr(coord.hass, "async_add_executor_job", cancel_after_fetch)
        with pytest.raises(asyncio.CancelledError):
            await coord._async_update_data()

    assert coord.weather_age_seconds_live == 0
    state = (await async_get_config_entry_diagnostics(coord.hass, entry))["state"]
    assert state["source_status"] == status
    assert state["degraded"] is True
    assert state["weather_age_seconds"] == hours * 3600 + 31 * 60
    assert state["last_fetch_age_min"] == 0
    assert state["last_error"] == "provider down"
    coord.data = await coord._async_update_data()
    assert coord.forecast_provenance["source_status"] == "fresh"
    assert coord.forecast_provenance["last_error"] is None


async def test_refresh_preserves_score_published_during_engine(monkeypatch):
    from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD

    payload = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat())
    coord = _warm_coordinator(monkeypatch, payload, timedelta(hours=1))
    coord.data = await coord._async_update_data()
    new_score = {"newest_scored_date": "2026-07-04"}
    run = coord.hass.async_add_executor_job

    async def score_day(*args):
        monkeypatch.setattr(coord, "_scoreboard_summary", lambda: new_score.copy())

    async def nightly_during_engine(*args):
        await coord._async_nightly_job(NOW)
        assert coord.data[DATA_KEY_SCOREBOARD] == new_score
        return await run(*args)

    monkeypatch.setattr(coord, "async_update_listeners", lambda: None, raising=False)
    monkeypatch.setattr(coord_mod._nightly, "async_nightly_job", score_day)
    monkeypatch.setattr(coord.hass, "async_add_executor_job", nightly_during_engine)
    coord.data = await coord._async_update_data()
    assert coord.data[DATA_KEY_SCOREBOARD] == new_score
