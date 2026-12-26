"""A rejected forecast leaves the served curves and their references intact."""

import asyncio
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.balcony_solar_forecast import _day_projection
from custom_components.balcony_solar_forecast import coordinator as coord_mod
from tests.helpers.weather import NOW, _om_payload, _warm_coordinator


@pytest.mark.parametrize("stage", ["payload", "executor"])
async def test_cancelled_publication_leaves_intraday_state_and_previous_result(monkeypatch, stage):
    coord = _warm_coordinator(monkeypatch, _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat()), timedelta(minutes=20))
    coord.data = await coord._async_update_data()
    issued = coord.data
    result = coord._last_result
    scalar = coord._intraday_scalar
    samples = tuple(coord._intraday_samples)
    rearmed = getattr(coord, "_intraday_rearmed", False)
    monkeypatch.setattr(coord_mod.bias_mod, "compute_intraday_scalar", lambda *args, **kwargs: 0.6)

    async def cancel_executor(*args):
        raise asyncio.CancelledError

    def cancel_payload(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(coord_mod.dt_util, "utcnow", lambda: NOW + timedelta(minutes=1))
    with monkeypatch.context() as patch:
        if stage == "executor":
            patch.setattr(coord.hass, "async_add_executor_job", cancel_executor)
        else:
            patch.setattr(coord, "_build_data", cancel_payload)
        with pytest.raises(asyncio.CancelledError):
            await coord._async_update_data()
    assert coord.data is issued and coord._last_result is result
    assert (coord._intraday_scalar, tuple(coord._intraday_samples)) == (scalar, samples)
    assert getattr(coord, "_intraday_rearmed", False) is rearmed

    coord.data = await coord._async_update_data()
    assert coord._last_result is not result
    assert coord.data["intraday_scalar"] < scalar


async def test_failed_audit_write_cannot_advance_revision_baseline(monkeypatch):
    coord = _warm_coordinator(monkeypatch, _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat()), timedelta(minutes=20))
    build = coord._build_data
    headline = 1.0

    def with_headline(*args, **kwargs):
        data = build(*args, **kwargs)
        data["energy_tomorrow_kwh_ac"] = headline
        return data

    monkeypatch.setattr(coord, "_build_data", with_headline)
    coord.data = await coord._async_update_data()
    first_publication = coord.data
    result = coord._last_result
    headline = 2.0

    def fail_audit(_data):
        raise RuntimeError("save scheduling failed")

    with monkeypatch.context() as patch:
        patch.setattr(coord._store, "set_curve_audit", fail_audit)
        with pytest.raises(RuntimeError, match="save scheduling failed"):
            await coord._async_update_data()
    assert coord._last_result is result and coord.data is first_publication
    assert coord._store.get_curve_audit()["revisions_today"]["d1"] == 0

    # Compare against 1.0, the only published headline. A failed 2.0 attempt
    # must neither increment the counter nor become the comparison baseline.
    headline = 1.1
    coord.data = await coord._async_update_data()
    assert coord.data["curve_audit"]["revisions_today"]["d1"] == 0
    assert coord.data["curve_audit"]["last_revision"] is None


@pytest_asyncio.fixture
async def issued_timezone_forecast(monkeypatch):
    start = NOW.replace(hour=0) + timedelta(minutes=15)
    payload = _om_payload(start_iso=start.isoformat(), n_quarters=192)
    coord = _warm_coordinator(monkeypatch, payload, timedelta(minutes=20))
    monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    coord.data = await coord._async_update_data()
    assert coord.data["energy_today_kwh_ac"] is not None
    return coord


@pytest.mark.parametrize("stage", ["prefix", "executor", "configured_zone_only"])
async def test_timezone_change_discards_running_refresh(monkeypatch, issued_timezone_forecast, stage):
    coord = issued_timezone_forecast
    issued = coord.data
    result = coord._last_result
    audit = coord._store.get_curve_audit()
    projection_prefix = _day_projection.prefix
    executor = coord.hass.async_add_executor_job

    def change_zone():
        coord.hass.config.time_zone = "America/Los_Angeles"
        if stage != "configured_zone_only":
            monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("America/Los_Angeles"))

    async def shift_at_prefix(*args, **kwargs):
        prefix = await projection_prefix(*args, **kwargs)
        change_zone()
        return prefix

    async def shift_at_executor(*args):
        result = await executor(*args)
        change_zone()
        return result

    with monkeypatch.context() as patch:
        if stage == "prefix":
            patch.setattr(_day_projection, "prefix", shift_at_prefix)
        else:
            patch.setattr(coord.hass, "async_add_executor_job", shift_at_executor)
        with pytest.raises(UpdateFailed, match="timezone changed"):
            await coord._async_update_data()
    assert coord.data is issued and coord._last_result is result
    assert coord._store.get_curve_audit() == audit

    # A new refresh may issue in the new timezone once HA is consistent again.
    monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("America/Los_Angeles"))
    coord.data = await coord._async_update_data()
    assert coord._last_result is not result
    assert coord.data["energy_today_kwh_ac"] is not None
    assert coord.data["provenance"]["series_config_sha256"] != issued["provenance"]["series_config_sha256"]


@pytest.mark.parametrize("change", ["configured_zone_only", "local_zone_only", "both"])
async def test_nightly_cannot_archive_a_forecast_from_a_different_timezone(
    monkeypatch, issued_timezone_forecast, change,
):
    coord = issued_timezone_forecast
    day = NOW.date()
    coord.last_update_success = True
    assert coord._cloud_class_by_hour(day.isoformat())
    assert coord._per_plane_modeled(day.isoformat())

    if change != "local_zone_only":
        coord.hass.config.time_zone = "America/Los_Angeles"
    if change != "configured_zone_only":
        monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("America/Los_Angeles"))
    await coord._snapshot_issued(day)
    assert coord._store.get_issued(day.isoformat()) is None
    assert coord._cloud_class_by_hour(day.isoformat()) == {}
    assert coord._per_plane_modeled(day.isoformat()) == {}

    coord.hass.config.time_zone = "America/Los_Angeles"
    monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("America/Los_Angeles"))
    coord.data = await coord._async_update_data()
    await coord._snapshot_issued(day)
    archived = coord._store.get_issued(day.isoformat())
    assert archived["issue_time_zone"] == "America/Los_Angeles"
    assert archived["weather_day_complete"]
    assert archived["complete_weather_hours"][0] == "2026-07-05T07:00:00+00:00"


async def test_timezone_change_rebases_audit_without_losing_next_revision(monkeypatch):
    # A single sunny UTC day has a different total when moved to local midnight.
    start = NOW.replace(hour=0) - timedelta(days=1) + timedelta(minutes=15)
    payload = _om_payload(n_quarters=96 * 4, start_iso=start.isoformat())
    for field in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
        values = payload["minutely_15"][field]
        values[:96] = [0.0] * 96
        values[192:] = [0.0] * 192
    coord = _warm_coordinator(monkeypatch, payload, timedelta(minutes=20))
    coord.hass.config.time_zone = "UTC"
    monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    initial = coord.data = await coord._async_update_data()

    coord.hass.config.time_zone = "Pacific/Honolulu"
    monkeypatch.setattr(coord_mod.dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("Pacific/Honolulu"))
    local = coord.data = await coord._async_update_data()
    assert initial["wh_period_ac"] == local["wh_period_ac"]
    assert initial["energy_today_kwh_ac"] - local["energy_today_kwh_ac"] > 0.5
    assert local["curve_audit"]["revisions_today"] == initial["curve_audit"]["revisions_today"]
    assert local["curve_audit"]["last_revision"] is None

    # The next change within the same zone must still compare to this first value.
    build = coord._build_data

    def change_energy(*args, **kwargs):
        data = build(*args, **kwargs)
        data["energy_today_kwh_ac"] += 1.0
        return data

    monkeypatch.setattr(coord, "_build_data", change_energy)
    coord.data = await coord._async_update_data()
    audit = coord.data["curve_audit"]
    assert audit["revisions_today"]["d0"] == 1
    assert audit["last_revision"]["old_kwh"] == local["energy_today_kwh_ac"]
