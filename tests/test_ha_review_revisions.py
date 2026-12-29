"""Recorder revisions, local-day boundaries and measurement integrity."""
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _ac_score,
    _bootstrap,
    _dc_review,
    _shadow_trial,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers import bootstrap as boot
from tests.helpers import dc_review as dr
from tests.helpers import parallel_forecast as trial
from tests.helpers.dc_review import dc_review_site as dc_review_site
from tests.helpers.parallel_forecast import parallel_coordinator as parallel_coordinator
from tests.helpers.recorder import _patch_day_statistics
from tests.helpers.score_evidence import make_ac_score_day
from tests.helpers.store import FakeStore


@pytest.mark.parametrize("remove_meter", [True, False])
async def test_ac_veto_during_scoreboard_pause(monkeypatch, remove_meter):
    day = date(2026, 9, 8)
    iso = day.isoformat()
    c, start, snap = make_ac_score_day(monkeypatch, day, 24, "UTC")
    c._store = ForecastStore(None, "e1", store=FakeStore())
    snap = replace(snap, issued_at=(start + timedelta(hours=2)).isoformat(), issue_time_zone="UTC")
    c._store.record_issued(iso, snap.to_dict())
    c._async_read_ac_actuals = AsyncMock(return_value=snap.corrected_ac_hourly_wh)
    await _ac_score.assess_ac_day(c, day)
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == 1
    c._scoreboard_enabled = False
    original = c._site
    if remove_meter:
        c._site = replace(original, ac_actual_entity=None)
    # Recorder catches up at the end of the three-day window. Verified DC starts before issuance.
    c._read_actuals_safe = AsyncMock(return_value=(
        {"M1": 10, "M2": 10},
        {k: {start.isoformat(): 10.0} for k in ("M1", "M2")},
    ))
    await c._async_nightly_job(start + timedelta(days=3, hours=2))
    assert c._store.confirmed_late_issued(iso) == snap.issued_at
    c._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(c._store._data)))
    await c._store.async_load()
    c._site = original
    c._scoreboard_enabled = True
    c._scoreboard_state = c._store.get_scoreboard_state()
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == 0


@pytest.mark.parametrize("revision", ["duplicate", "expired", "late"])
async def test_full_day_recorder_revision(monkeypatch, revision, parallel_coordinator):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    c = parallel_coordinator
    c._store = ForecastStore(None, "e1", store=FakeStore())
    await trial.publish(c)
    await c._snapshot_issued(trial.DAY)
    now = trial.NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: now)
    c._catchup_days = lambda *_: [trial.DAY]
    c._snapshot_issued = AsyncMock()
    c.async_update_listeners = lambda: None
    start = trial.NOW.replace(hour=0, minute=0)

    def row(i):
        value = (100 + i // 12 % 2 * 10) if 72 <= i < 204 else 0
        return dict(start=(start + timedelta(minutes=5 * i)).timestamp(), min=value, mean=value, max=value)

    rows = {k: [row(i) for i in range(288)] for k in ("sensor.m4", "sensor.m8")}
    _patch_day_statistics(monkeypatch, lambda *_: rows)

    def window():
        return _shadow_trial.summary(c)["wall_phases"]["days"][trial.ISO]["operating_window"]["n"]

    await c._async_nightly_job(now)
    initial = window()
    assert initial > 0
    labels = deepcopy(c._store.get_hourly_actuals(trial.ISO))
    learners = deepcopy((c._bias_state, c._shademap_state, c._quantile_state))
    if revision == "expired":
        rows.clear()
    elif revision == "late":
        rows["sensor.m4"][0].update(min=15, mean=15, max=15)
    else:
        rows["sensor.m4"].append(row(144))
    await c._async_nightly_job(now + timedelta(days=1))
    assert c._store.get_hourly_actuals(trial.ISO) == labels
    assert (c._bias_state, c._shademap_state, c._quantile_state) == learners
    if revision == "expired":
        assert window() == initial and _dc_review.recent(c)[trial.ISO]["n"] == 11
        return
    if revision == "late":
        assert _dc_review.exclusions(c) == {trial.ISO: "late"}
        assert _shadow_trial.summary(c)["wall_phases"]["days"][trial.ISO]["status"] == "late"
        return
    fresh = await _dc_review.historical(c, trial.DAY)
    assert _dc_review.recent(c)[trial.ISO]["n"] == fresh["n"] == 10
    assert fresh["shadow_phases"]["operating_window"]["n"] == initial - 1
    assert window() == initial - 1


@pytest.mark.parametrize("dry_run", [True, False])
@pytest.mark.parametrize("stage", ["weather", "accumulator"])
async def test_bootstrap_moves_time_zone(monkeypatch, dry_run, stage):
    boot._patch_pipeline(monkeypatch)
    c = boot._FakeCoordinator()
    h = boot._FakeHass({"e1": c})
    h.config.time_zone = "UTC"

    async def weather(*args):
        h.config.time_zone = "Asia/Tokyo"
        return ["weather"], True

    if stage == "weather":
        monkeypatch.setattr(_bootstrap, "_fetch_weather", weather)
    else:
        def accumulate(*args):
            h.config.time_zone = "Asia/Tokyo"
            return boot._canned_acc()

        monkeypatch.setattr(_bootstrap, "_build_accumulator", accumulate)
    c.async_import_bootstrap = AsyncMock(wraps=c.async_import_bootstrap)
    with pytest.raises(ServiceValidationError, match="time zone"):
        await _bootstrap.async_run_bootstrap(h, boot._Call({"dry_run": dry_run}))
    c.async_import_bootstrap.assert_not_awaited()


async def test_service_after_zone_change(monkeypatch, parallel_coordinator):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    c = parallel_coordinator
    await trial.publish(c)
    await c._snapshot_issued(trial.DAY)
    before = trial.service(c)
    c.hass.config.time_zone = "Pacific/Kiritimati"
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("Pacific/Kiritimati"))
    after = trial.service(c)
    assert before["available"] and len(before["hourly_wh"]) == 24
    assert not after["available"] and after["reason"] == "time_zone_changed"
    assert "daily_wh" not in after and "shadow_trial" not in after
    c._store.get_issued(trial.ISO).pop("issue_time_zone")
    assert trial.service(c)["available"]  # Legacy archives follow HA's local calendar.


@pytest.mark.parametrize("invalid", ["missing", "0", True, -1, float("inf"), float("nan")])
async def test_invalid_module_value_loses_verification(monkeypatch, invalid, dc_review_site):
    from custom_components.balcony_solar_forecast.const import STORE_KEY_ACTUALS_LOG
    c = dc_review_site
    c.samples = {k: [dr._row(i) if 96 <= i < 204 else dict(dr._row(i), min=0, mean=0, max=0)
                     for i in range(288)] for k in c.samples}
    now = dr.START + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    initial = c._scoreboard_state.days[dr.ISO]
    damaged = deepcopy(c._store._data)
    damaged[STORE_KEY_ACTUALS_LOG][dr.ISO]["M1"] = invalid
    c._store = ForecastStore(None, "e1", store=FakeStore(damaged))
    await c._store.async_load()
    assert not c._store.has_verified_power(dr.ISO)
    await c._async_nightly_job(now + timedelta(days=1))
    after = c._scoreboard_state.days[dr.ISO]
    assert initial.measured_kwh == after.measured_kwh


async def test_weather_rejects_booleans(monkeypatch):
    from tests.helpers.weather import NOW, _FakeFetcher, _om_payload, _warm_coordinator

    good = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat())
    c = _warm_coordinator(monkeypatch, good, timedelta(minutes=45))
    bad = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat())
    for name in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
        bad["minutely_15"][name] = [False] * 8
    c._fetcher = _FakeFetcher([bad])
    await c._async_update_data()
    assert c._weather.payload is good


def test_weather_scalar_validity_after_cache_restore():
    from custom_components.balcony_solar_forecast._weather_cache import WeatherCache
    from tests.helpers.weather import NOW, _om_payload

    payload = _om_payload(start_iso=(NOW + timedelta(minutes=15)).isoformat())
    fields = payload["minutely_15"]
    fields["shortwave_radiation"][:2] = [False, 0]
    fields["temperature_2m"][:2] = [True, 0]
    cache = WeatherCache()
    cache.restore({"payload": payload, "fetched_at": NOW.isoformat()})
    bad, zero = cache.weather().slots[:2]
    assert not bad.radiation_complete and not bad.ghi_present and bad.temp_c is None
    assert zero.radiation_complete and zero.ghi_present and zero.ghi == zero.temp_c == 0


async def test_bootstrap_stops_between_weather_windows(monkeypatch):
    coordinator = boot._FakeCoordinator()
    hass = boot._FakeHass({"e1": coordinator})
    monkeypatch.setattr(_bootstrap.aiohttp_client, "async_get_clientsession", lambda _: object())
    zones = []

    async def weather(session, **kwargs):
        zones.append(str(kwargs["tz"]))
        hass.config.time_zone = "Asia/Tokyo"
        return [], True

    monkeypatch.setattr(_bootstrap, "fetch_weather_range", weather)
    start = date(2026, 1, 1)
    end = start + timedelta(days=_bootstrap.BOOTSTRAP_WEATHER_CHUNK_DAYS)
    with pytest.raises(ServiceValidationError, match="time zone"):
        await _bootstrap._fetch_weather(hass, coordinator._site, start, end)
    assert zones == ["Europe/Berlin"]


@pytest.mark.parametrize("day,hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)])
def test_archive_keeps_dst_day_boundaries(monkeypatch, day, hours):
    from types import SimpleNamespace

    from custom_components.balcony_solar_forecast import _services
    from custom_components.balcony_solar_forecast.const import DOMAIN

    c, _, snap = make_ac_score_day(monkeypatch, day, hours)
    c.hass.data = {DOMAIN: {"e1": c}}
    raw = c._store.get_issued(day.isoformat())
    raw["issue_time_zone"] = "Europe/Berlin"
    call = SimpleNamespace(data={"date": day.isoformat()})
    result = _services._handle_get_issued_forecast(c.hass, call)["result"]
    assert result["hourly_wh"] == snap.corrected_hourly_wh
    assert len(result["hourly_wh"]) == hours
    c.hass.config.time_zone = "UTC"
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    changed = _services._handle_get_issued_forecast(c.hass, call)["result"]
    assert not changed["available"] and changed["reason"] == "time_zone_changed"


def test_corrupt_dc_channel_cannot_trigger_collapse():
    from tests.helpers.coordinator import _issued_snapshot, _make_coordinator

    c = _make_coordinator()
    issued = _issued_snapshot(raw_daily_wh=2000, hours=[("2026-01-15T11:00:00+00:00", 2000)])
    assert not c._is_collapse_day("2026-01-15", issued, {"M1": 5, "M2": "missing"})
    assert c._is_collapse_day("2026-01-15", issued, {"M1": 5, "M2": 0})


async def test_legacy_ac_score_obeys_only_matching_persisted_veto(monkeypatch):
    day = date(2026, 9, 8)
    iso = day.isoformat()
    c, start, snap = make_ac_score_day(monkeypatch, day, 24, "UTC")
    c._store = ForecastStore(None, "e1", store=FakeStore())
    c._store.record_issued(iso, snap.to_dict())
    c._async_read_ac_actuals = AsyncMock(return_value=snap.corrected_ac_hourly_wh)
    await _ac_score.assess_ac_day(c, day)
    c._store.record_late_issued(iso, (start + timedelta(hours=2)).isoformat())
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == 1
    # Older stores may still contain the AC score beside its persisted veto.
    c._store.record_late_issued(iso, snap.issued_at)
    c._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(c._store._data)))
    await c._store.async_load()
    c._scoreboard_state = c._store.get_scoreboard_state()
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == 0


@pytest.mark.parametrize("matching", [True, False])
async def test_ac_veto_survives_archive_rotation(monkeypatch, matching):
    day = date(2026, 9, 8)
    iso = day.isoformat()
    c, start, snap = make_ac_score_day(monkeypatch, day, 24, "UTC")
    c._store = ForecastStore(None, "e1", store=FakeStore())
    c._store.record_issued(iso, snap.to_dict())
    c._async_read_ac_actuals = AsyncMock(return_value=snap.corrected_ac_hourly_wh)
    await _ac_score.assess_ac_day(c, day)
    stamp = snap.issued_at if matching else (start + timedelta(hours=2)).isoformat()
    c._store.record_late_issued(iso, stamp)

    async def restart():
        c._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(c._store._data)))
        await c._store.async_load()
        c._scoreboard_state = c._store.get_scoreboard_state()

    await restart()
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == int(not matching)
    c._scoreboard_enabled = False
    for i in range(1, 91):
        new = start + timedelta(days=i)
        c._store.record_issued(new.date().isoformat(), {"issued_at": new.isoformat()})
    assert not c._store.get_issued(iso)
    c._scoreboard_enabled = True
    assert c._scoreboard_summary()["ac_daily"]["scored_days"] == int(not matching)
    await restart()
    assert (iso in c._scoreboard_state.ac_days) == (not matching)


@pytest.mark.parametrize("failure", ["one_port_missing", "deleted_channel", "partial_expiry", "all_missing"])
async def test_dc_under_incomplete_history(monkeypatch, failure, dc_review_site):
    from custom_components.balcony_solar_forecast.const import STORE_KEY_ACTUALS_LOG
    c = dc_review_site
    c.samples = {k: [dr._row(i) if 96 <= i < 204 else dict(dr._row(i), min=0, mean=0, max=0)
                     for i in range(288)] for k in c.samples}
    now = dr.START + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    initial = deepcopy(_dc_review.recent(c)[dr.ISO])
    assert initial["n"] == 9
    if failure == "deleted_channel":
        damaged = deepcopy(c._store._data)
        del damaged[STORE_KEY_ACTUALS_LOG][dr.ISO]["M1"]
        c._store = ForecastStore(None, "e1", store=FakeStore(damaged))
        await c._store.async_load()
        assert not c._store.has_verified_power(dr.ISO)
        return
    if failure == "one_port_missing":
        c.samples.pop("sensor.m1")
    elif failure == "partial_expiry":
        c.samples = {k: v[12 * 13:] for k, v in c.samples.items()}
    else:
        c.samples.clear()
    await c._async_nightly_job(now + timedelta(days=1))
    assert _dc_review.recent(c).get(dr.ISO) == initial


async def test_numeric_zero_replaces_bad_night_energy(monkeypatch, dc_review_site):
    c = dc_review_site
    c.samples = {k: [dr._row(i) if 96 <= i < 204 else dict(dr._row(i), min=0, mean=0, max=0)
                     for i in range(288)] for k in c.samples}
    # The previously positive night hour can legitimately leave the target
    # set when all twelve replacement samples explicitly show no production.
    for i in range(36, 48):
        c.samples["sensor.m1"][i].update(min=40, mean=40, max=40)
    now = dr.START + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    initial = _dc_review.recent(c)[dr.ISO]
    assert initial["n"] == 10
    for i in range(36, 48):
        c.samples["sensor.m1"][i].update(min=0, mean=0, max=0)
    await c._async_nightly_job(now + timedelta(days=1))
    after = _dc_review.recent(c)[dr.ISO]
    fresh = await _dc_review.historical(c, dr.DAY)
    assert after["n"] == fresh["n"] == 9
    assert after["observed_wh"] == fresh["observed_wh"] == initial["observed_wh"] - 40
