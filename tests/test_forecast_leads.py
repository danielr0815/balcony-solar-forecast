"""Passive evidence across real forecast publication, storage and nightly boundaries."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _lead_time,
    _services,
)
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core import lead_archive
from custom_components.balcony_solar_forecast.core.provenance import digest
from custom_components.balcony_solar_forecast.core.types import IssuedSnapshot
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics
from tests.helpers.store import FakeStore
from tests.helpers.weather import _FakeFetcher, _om_payload

NOW = datetime(2026, 7, 5, 9, tzinfo=UTC)
ISO = NOW.date().isoformat()
START = (NOW + timedelta(minutes=15)).isoformat()


async def _published(monkeypatch, *, enabled=True):
    backend = FakeStore()
    coord = _make_coordinator(ForecastStore(None, "e1", store=backend))
    coord._scoreboard_enabled = enabled
    coord._fetch_interval = timedelta(minutes=30)
    coord._fetcher = _FakeFetcher([_om_payload(n_quarters=192, start_iso="2026-07-05T00:00")])
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW)
    monkeypatch.setattr(dt_util, "now", lambda: NOW)
    coord.data = await coord._async_update_data()
    return coord, backend


def _night_issue(c, issued_at):
    start = NOW.replace(hour=0)
    curve = {(start + timedelta(hours=h)).isoformat(): 150 if 8 <= h <= 16 else 0 for h in range(24)}
    raw = IssuedSnapshot(
        issued_at=issued_at.isoformat(), status="fresh", issue_time_zone="UTC",
        weather_day_complete=True, complete_weather_hours=tuple(curve),
        corrected_hourly_wh=curve, raw_hourly_wh=curve,
    ).to_dict()
    raw["dc_source"] = c._generation.dc_bindings
    raw["per_plane"] = {name: {"raw_wh": curve, "corrected_wh": curve} for name in ("M1", "M2")}
    c._store.record_issued(ISO, raw)
    return raw


async def test_production_publication_captures_frozen_weather_and_served_slots(monkeypatch):
    coord, backend = await _published(monkeypatch)
    day = coord._store.lead_day(ISO)
    issued = day["issues"][NOW.isoformat()]
    point = issued["targets"]["15"]
    assert point["start"] == START and point["served_wh"] == coord.data["wh_period"][START] > 0
    assert point["ghi"] == 500 and point["temp_c"] == 22
    assert issued["learner"] == coord.data["provenance"]["learner_sha256"]
    assert day["identity"]["binding"] == coord._generation.dc_bindings
    assert day["identity"]["zone"] == "UTC"
    assert issued["features"] is None
    tomorrow = coord._store.lead_day("2026-07-06")
    assert tomorrow["issues"][NOW.isoformat()]["targets"]["1440"]["start"] == "2026-07-06T09:00:00+00:00"
    assert backend.delay_saves == 1 and not backend.immediate_saves
    before = deepcopy(day)
    coord.data["wh_period"][START] = 0
    assert day == before
    restarted = ForecastStore(None, "e1", store=FakeStore(deepcopy(backend.pending_snapshot())))
    await restarted.async_load()
    assert restarted.lead_day(ISO) == before
    assert restarted.lead_day("2026-07-06") == tomorrow


async def test_off_switch_publication_cutoff_missing_weather_and_late_feature(monkeypatch):
    coord, _ = await _published(monkeypatch, enabled=False)
    assert coord._store.lead_day(ISO) is None
    coord._scoreboard_enabled = True
    late = NOW + timedelta(microseconds=1)
    frame = {"state": "steady", "residual_ratio": 1.2, "sum_ratio": 1.15,
             "reference_issued_at": NOW.isoformat(),
             "sampled_at": NOW.isoformat(), "captured_at": (late + timedelta(seconds=1)).isoformat()}
    coord._panel_weather = SimpleNamespace(history_snapshot=lambda: frame)
    data = {**coord.data, "issued_at": late.isoformat()}
    _lead_time.capture(coord, data, coord._generation)
    key = late.isoformat()
    issue = coord._store.lead_day(ISO)["issues"][key]
    assert issue["targets"]["15"]["start"] == "2026-07-05T09:30:00+00:00"
    assert issue["features"] is None
    frame["captured_at"] = late.isoformat()
    data["issued_at"] = (NOW + timedelta(seconds=3)).isoformat()
    invalid = replace(coord._last_result, invalid_weather_slots={NOW + timedelta(minutes=30)})
    _lead_time.capture(coord, data, replace(coord._generation, result=invalid))
    new = coord._store.lead_day(ISO)["issues"][data["issued_at"]]
    assert "15" not in new["targets"] and new["features"]["panel_ratio"] == 1.2
    assert new["features"]["sum_ratio"] == 1.15
    _lead_time.capture(coord, {**data, "issued_at": late.isoformat()}, coord._generation)
    assert coord._store.lead_day(ISO)["issues"][data["issued_at"]] == new
    _lead_time.capture(coord, {**coord.data, "status": "cached"}, coord._generation)
    assert NOW.isoformat() not in coord._store.lead_day(ISO)["issues"]


async def test_closed_day_uses_bound_measurements_only_and_never_resurrects_collapse(monkeypatch):
    c, _ = await _published(monkeypatch)
    bins = {name: {NOW: {m: (100, 110) for m in (15, 20, 25)}} for name in ("M1", "M2")}
    reading = SimpleNamespace(dropout=None)
    def close(collapse):
        _lead_time.close_day(c, NOW.date(), bins, collapse, reading)
        return c._store.lead_day(ISO)
    assert close(False)["status"] == "awaiting_measurements"
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(days=1))
    monkeypatch.setattr(dt_util, "now", lambda: NOW + timedelta(days=1))
    c.entry.entry_id = "another"
    assert not close(False)["actual_wh"]
    c.entry.entry_id = "e1"
    assert close(False)["actual_wh"] == {START: 50}
    diag = _lead_time.diagnostics(c)
    assert diag["leads"]["15"]["matched"] == 1 and "binding" not in str(diag)
    bins["M2"][NOW].pop(20)
    assert close(None)["actual_wh"] == {START: 50}
    assert close(True)["actual_wh"] == {}
    bins["M2"][NOW][20] = (100, 110)
    assert close(None)["status"] == "production_collapse"
    assert close(False)["status"] == "partial"
    assert c._store.get_hourly_actuals(ISO) is None


@pytest.mark.parametrize("damage", ["checksum", "target", "future", "extra", "type", "bad_zone"])
async def test_corrupt_evidence_isolated_to_one_day(monkeypatch, damage):
    coord, backend = await _published(monkeypatch)
    state = deepcopy(backend.pending_snapshot())
    item = state[lead_archive.KEY][ISO]
    issue = item["value"]["issues"][NOW.isoformat()]
    point = issue["targets"]["15"]
    if damage == "target":
        point["start"] = NOW.isoformat()
    elif damage == "future":
        issue["weather_at"] = START
    elif damage == "extra":
        point["entity"] = "private"
    elif damage == "type":
        point["served_wh"] = True
    elif damage == "bad_zone":
        item["value"]["identity"]["zone"] = "../invalid"
    item["checksum"] = digest(item["value"]) if damage != "checksum" else "0" * 64
    store = ForecastStore(None, "e1", store=FakeStore(state))
    await store.async_load()
    assert store.lead_day(ISO) is None
    assert store.lead_day("2026-07-06") == coord._store.lead_day("2026-07-06")
    assert store.get_last_payload() == coord._store.get_last_payload()


async def test_admin_export_is_detached_and_requires_closed_dates(monkeypatch):
    c, _ = await _published(monkeypatch)
    hass = SimpleNamespace(data={DOMAIN: {"e1": c}})
    async def read(key):
        return (await _services._handle_review_forecast_leads(hass, SimpleNamespace(data={"date": key})))["result"]
    for bad in (ISO, "20260701", "bad"):
        with pytest.raises(ServiceValidationError):
            await read(bad)
    assert (await read("2026-07-04"))["status"] == "missing_capture"
    monkeypatch.setattr(dt_util, "now", lambda: NOW + timedelta(days=1))
    result = await read(ISO)
    assert result["summary"]["leads"]["15"]["captured"] == 1
    assert "sensor.m1" not in str(result) and "latitude" not in str(result)
    result["evidence"]["issues"].clear()
    assert (await read(ISO))["evidence"]["issues"]


async def test_year_tool_preserves_missing_days_and_runs_frozen_candidates(tmp_path, monkeypatch):
    import json

    from scripts.validation.forecast_leads import audit

    c, _ = await _published(monkeypatch, enabled=False)
    c._scoreboard_enabled = True
    frame = {"state": "steady", "residual_ratio": .5, "sum_ratio": .75, "sampled_at": NOW.isoformat(),
             "reference_issued_at": NOW.isoformat(), "captured_at": NOW.isoformat()}
    c._panel_weather = SimpleNamespace(history_snapshot=lambda: frame)
    _lead_time.capture(c, c.data, c._generation)
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(days=1))
    bins = {name: {NOW: {m: (160, 160) for m in (15, 20, 25)}} for name in ("M1", "M2")}
    _lead_time.close_day(c, NOW.date(), bins, False, SimpleNamespace(dropout=None))
    result = _lead_time.review(c, NOW.date())
    file = tmp_path / (ISO + ".json")
    file.write_text(json.dumps({"result": result}))
    first = NOW.date() - timedelta(days=364)
    report = audit(tmp_path, first, NOW.date())
    assert len(report["missing_days"]) == 364
    series, = report["series"]
    assert report["assessment"] == "descriptive_only"
    compared = series["persistence"]["15"]
    assert all(v["n"] == 1 for v in compared.values())
    base = result["evidence"]["issues"][NOW.isoformat()]["targets"]["15"]["day_ahead_wh"]
    assert compared["panel"]["bias_wh"] == pytest.approx(base * (1 - .5 * 105 / 120) - 80)
    assert compared["sum"]["bias_wh"] == pytest.approx(base * (1 - .25 * 105 / 120) - 80)
    assert series["summary"]["measured"] == 1
    result["evidence"]["actual_wh"][START] = 100
    file.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="Invalid evidence"):
        audit(tmp_path, first, NOW.date())
    with pytest.raises(ValueError, match="365"):
        audit(tmp_path, first - timedelta(days=1), NOW.date())


async def test_lead_day_storage_is_bounded_and_rejects_mixed_series(monkeypatch):
    coord, _ = await _published(monkeypatch)
    day = coord._store.lead_day(ISO)
    different = replace(coord._generation, provenance={**coord._generation.provenance, "series_config_sha256": "1"*64})
    _lead_time.capture(coord, {**coord.data, "issued_at": START}, different)
    assert coord._store.lead_day(ISO) == day
    for i in range(1, 46):
        coord._store.set_lead_day((NOW.date()+timedelta(days=i)).isoformat(), day)
    assert coord._store.lead_day(ISO) is None
    assert len(coord._store._data[lead_archive.KEY]) == 45


async def test_capture_keeps_the_last_valid_publication_per_target(monkeypatch):
    coord, _ = await _published(monkeypatch, enabled=False)
    coord._scoreboard_enabled = True
    first = NOW + timedelta(minutes=1)
    later = NOW + timedelta(minutes=10)
    _lead_time.capture(coord, {**coord.data, "issued_at": first.isoformat()}, coord._generation)
    invalid = replace(coord._last_result, invalid_weather_slots={NOW + timedelta(minutes=30)})
    _lead_time.capture(coord, {**coord.data, "issued_at": later.isoformat()}, replace(coord._generation, result=invalid))
    issues = coord._store.lead_day(ISO)["issues"].values()
    sources = [(lead, item["issued_at"]) for item in issues for lead in item["targets"]]
    assert sources.count(("15", first.isoformat())) == 1
    assert sources.count(("30", later.isoformat())) == 1
    assert len(sources) == len(set(lead for lead, _ in sources))
    # A duplicate late delivery cannot displace the newer valid rows either.
    _lead_time.capture(coord, {**coord.data, "issued_at": first.isoformat()}, coord._generation)
    assert list(coord._store.lead_day(ISO)["issues"].values()) == list(issues)


@pytest.mark.parametrize("reason", [None, "frozen_channel", "implausible_channel"])
async def test_nightly_retracts_contradicted_but_not_expired_measurements(monkeypatch, reason):
    c, _ = await _published(monkeypatch)
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(days=1))
    readings = SimpleNamespace(dropout=None, stats={})
    bins = {name: {NOW: {m: (100, 110) for m in (15, 20, 25, 30, 35, 40)}} for name in ("M1", "M2")}
    _lead_time.close_day(c, NOW.date(), bins, False, readings)
    assert c._store.lead_day(ISO)["actual_wh"][START] == 50
    if reason:
        readings.dropout = {"reason": reason}
    else:
        bins["M2"][NOW][20] = None  # explicit duplicate / invalid peak
    _lead_time.close_day(c, NOW.date(), bins, None, readings)
    actual = c._store.lead_day(ISO)["actual_wh"]
    assert START not in actual
    assert len(actual) == (0 if reason else 1)


async def test_nightly_compares_live_issues_even_if_night_archive_is_missing(monkeypatch):
    c, _ = await _published(monkeypatch)
    tomorrow = NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: tomorrow)
    monkeypatch.setattr(dt_util, "now", lambda: tomorrow)
    samples = [{"start": (NOW + timedelta(minutes=m)).timestamp(), "mean": 100, "min": 99, "max": 101}
               for m in (15, 20, 25)]
    calls = []
    def stats(*args):
        calls.append(args)
        return {"sensor.m1": samples, "sensor.m2": samples}
    _patch_day_statistics(monkeypatch, stats)
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [NOW.date()])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    await c._async_nightly_job(tomorrow)
    assert c._store.get_issued(ISO) is None
    assert len(calls) == 1
    assert c._store.lead_day(ISO)["actual_wh"] == {START: 50}
    assert c._store.get_hourly_actuals(ISO) is None


async def test_invalid_last_record_does_not_evict_a_valid_day(monkeypatch):
    c, _ = await _published(monkeypatch)
    template = c._store.lead_day(ISO)
    raw = {"9999-12-31": {"value": {}, "checksum": "0"*64}}
    for n in range(45):
        stamp = NOW + timedelta(days=n)
        day = {**template, "planned": [stamp.isoformat()], "issues": {}}
        raw[stamp.date().isoformat()] = {"value": day, "checksum": digest(day)}
    valid = lead_archive.restore(raw)
    assert len(valid) == 45 and ISO in valid


async def test_admin_requires_a_closed_day_in_the_archived_zone_too(monkeypatch):
    from zoneinfo import ZoneInfo

    c, _ = await _published(monkeypatch)
    hass = SimpleNamespace(data={DOMAIN: {"e1": c}})
    zone = ZoneInfo("Pacific/Kiritimati")
    c.hass.config.time_zone = zone.key
    monkeypatch.setattr(dt_util, "async_get_time_zone", AsyncMock(return_value=UTC))
    monkeypatch.setattr(dt_util, "now", lambda: NOW.replace(hour=18).astimezone(zone))
    report = _lead_time.diagnostics(c)
    assert report["days"][ISO] == "different_series"
    assert "leads" not in report
    with pytest.raises(ServiceValidationError):
        await _services._handle_review_forecast_leads(hass, SimpleNamespace(data={"date": ISO}))


async def test_history_rejects_boolean_version_future_days_and_duplicate_fields(monkeypatch, tmp_path):
    import json

    from scripts.validation.forecast_leads import audit

    c, _ = await _published(monkeypatch)
    result = _lead_time.review(c, NOW.date())
    file = tmp_path / (ISO + ".json")
    file.write_text(json.dumps({**result, "schema_version": True}))
    with pytest.raises(ValueError):
        audit(tmp_path, NOW.date(), NOW.date())
    file.write_text('{"schema_version": 1,' + json.dumps(result)[1:])
    with pytest.raises(ValueError):
        audit(tmp_path, NOW.date(), NOW.date())
    far = NOW.date().replace(year=9998)
    with pytest.raises(ValueError):
        audit(tmp_path, far, far)


async def test_nightly_quarantines_proven_collapse_despite_a_late_night_issue(monkeypatch):
    c, _ = await _published(monkeypatch)
    start = NOW.replace(hour=0)
    raw = _night_issue(c, NOW.replace(hour=10))
    tomorrow = NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: tomorrow)
    monkeypatch.setattr(dt_util, "now", lambda: tomorrow)
    rows = [{"start": (start + timedelta(minutes=5*m)).timestamp(), "min": 0, "max": 0, "mean": 0}
            for m in range(288)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [NOW.date()])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    await c._async_nightly_job(tomorrow)
    assert c._is_collapse_day(ISO, raw, c._store.get_actuals(ISO))
    assert c._store.lead_day(ISO)["status"] == "production_collapse"
    assert c._store.lead_day(ISO)["actual_wh"] == {}


async def test_nightly_frozen_sibling_still_withdraws_previously_complete_quarters(monkeypatch):
    c, _ = await _published(monkeypatch)
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(days=1))
    bins = {name: {NOW: {m: (100, 110) for m in (15, 20, 25)}} for name in ("M1", "M2")}
    _lead_time.close_day(c, NOW.date(), bins, False, SimpleNamespace(dropout=None))
    assert c._store.lead_day(ISO)["actual_wh"] == {START: 50}
    rows = [{"start": (NOW + timedelta(minutes=5*m)).timestamp(), "min": 100, "max": 100, "mean": 100}
            for m in range(48)]
    reading = SimpleNamespace(dropout={"reason": "dead_channel"}, stats={"M1": rows[:6], "M2": rows})
    _lead_time.close_day(c, NOW.date(), {"M1": bins["M1"]}, None, reading)
    assert c._store.lead_day(ISO)["status"] == "invalid_measurements"
    assert c._store.lead_day(ISO)["actual_wh"] == {}


async def test_capture_uses_final_publication_time_when_projection_crosses_cutoff(monkeypatch):
    from custom_components.balcony_solar_forecast import _day_projection

    c, _ = await _published(monkeypatch, enabled=False)
    c._scoreboard_enabled = True
    stamp = NOW + timedelta(minutes=15) - timedelta(microseconds=5)
    monkeypatch.setattr(dt_util, "utcnow", lambda: stamp)
    monkeypatch.setattr(dt_util, "now", lambda: stamp)
    def advance_clock(*args):
        nonlocal stamp
        stamp += timedelta(milliseconds=5)
    monkeypatch.setattr(_day_projection, "project", advance_clock)
    c.data = await c._async_update_data()
    assert c.data["issued_at"] == stamp.isoformat()
    issue, = c._store.lead_day(ISO)["issues"].values()
    assert issue["targets"]["15"]["start"] == (NOW + timedelta(minutes=45)).isoformat()


@pytest.mark.parametrize("over_limit_first", [False, True])
@pytest.mark.parametrize("has_issue", [False, True])
async def test_nightly_checks_sustained_power_of_every_channel_before_pairing(
    monkeypatch, over_limit_first, has_issue,
):
    c, _ = await _published(monkeypatch)
    tomorrow = NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: tomorrow)
    monkeypatch.setattr(dt_util, "now", lambda: tomorrow)
    bins = {name: {NOW: {m: (100, 110) for m in (15, 20, 25)}} for name in ("M1", "M2")}
    _lead_time.close_day(c, NOW.date(), bins, False, SimpleNamespace(dropout=None))
    assert c._store.lead_day(ISO)["actual_wh"] == {START: 50}
    if has_issue:
        _night_issue(c, NOW.replace(hour=0))
    short = [{"start": (NOW + timedelta(minutes=m)).timestamp(), "min": 100, "max": 100, "mean": 100}
             for m in range(0, 30, 5)]
    sustained = short + [{"start": (NOW + timedelta(minutes=m)).timestamp(), "min": 900, "max": 900, "mean": 900}
                         for m in range(60, 120, 5)]
    stats = {"sensor.m1": sustained if over_limit_first else short,
             "sensor.m2": short if over_limit_first else sustained}
    _patch_day_statistics(monkeypatch, lambda *_: stats)
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [NOW.date()])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    await c._async_nightly_job(tomorrow)
    assert c._store.lead_day(ISO)["status"] == "invalid_measurements"
    assert c._store.lead_day(ISO)["actual_wh"] == {}


async def test_nightly_never_applies_a_reconfigured_power_limit_to_an_older_issue(monkeypatch):
    c, _ = await _published(monkeypatch)
    monkeypatch.setattr(dt_util, "utcnow", lambda: NOW + timedelta(days=1))
    original = c._site
    bins = {name: {NOW: {m: (100, 110) for m in (15, 20, 25)}} for name in ("M1", "M2")}
    reading = SimpleNamespace(dropout=None)
    def close():
        _lead_time.close_day(c, NOW.date(), bins, False, reading)
        return c._store.lead_day(ISO)["actual_wh"]
    assert close() == {START: 50}
    c._site = replace(original, planes=(replace(original.planes[0], wp=800), original.planes[1]))
    bins["M1"][NOW] = {m: (700, 700) for m in (15, 20, 25)}
    assert close() == {START: 50}
    c._site = original
    assert close() == {}
