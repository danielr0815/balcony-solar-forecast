"""Nightly score evidence has an exact local day, issuance time and meter basis."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD
from custom_components.balcony_solar_forecast.core.types import (
    IssuedSnapshot,
    PlaneHourlyModeled,
)
from custom_components.balcony_solar_forecast.store import (
    ForecastStore,
    _validate_v3,
)
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics
from tests.helpers.store import FakeStore
from tests.helpers.weather import _coord, _FakeFetcher, _om_payload


def _recorded_coordinator(monkeypatch, tz, *, latitude, longitude):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", tz)
    c = _make_coordinator()
    c._site = replace(c._site, latitude=latitude, longitude=longitude)
    c.hass.config.time_zone = tz.key
    c.data = None
    store = ForecastStore(None, "e1", store=FakeStore())
    c._store = store
    day = date(2026, 6, 21)
    monkeypatch.setattr(c, "_catchup_days", lambda _: [day])
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    return c, day, start


def _row(start, watts):
    return {"start": start.timestamp(), "min": watts, "mean": watts, "max": watts}


def _polar_day(monkeypatch, *, issue_minutes=0, include_last_hour=True):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("Asia/Kolkata"), latitude=78.2, longitude=15.6)
    base = start.replace(minute=0) + timedelta(hours=1)
    curve = {(base + timedelta(hours=i)).isoformat(): 220.0 for i in range(24 if include_last_hour else 23)}
    planes = {
        p.name: PlaneHourlyModeled(raw_wh=dict.fromkeys(curve, 110), corrected_wh=dict.fromkeys(curve, 110))
        for p in c._site.planes
    }
    snapshot = IssuedSnapshot(
        issued_at=(start + timedelta(minutes=issue_minutes)).isoformat(),
        status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        raw_daily_kwh={day.isoformat(): 5.28}, corrected_daily_kwh={day.isoformat(): 5.28},
        complete_weather_hours=tuple(curve), weather_day_complete=True, per_plane=planes,
        leading_edge_forecast_known=True,
        per_plane_daily_wh={p.name: {"raw": 2640, "corrected": 2640} for p in c._site.planes},
    )
    c._store.record_issued(day.isoformat(), snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 + (i // 12) % 8) for i in range(294)]
    return c, day, start, snapshot, rows


@pytest.mark.parametrize("already_reloaded", [False, True])
async def test_late_first_production_withdraws_persisted_score_and_drift(monkeypatch, already_reloaded):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=62, longitude=0)
    iso = day.isoformat()
    curve = {(start + timedelta(hours=h)).isoformat(): 200.0 if h == 12 else 0.0 for h in range(24)}
    snapshot = IssuedSnapshot(
        issued_at=(start + timedelta(hours=1, minutes=30)).isoformat(),
        status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve, complete_weather_hours=tuple(curve),
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    )
    c._store.record_issued(iso, snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 2 if i < 12 else 100 if i // 12 == 12 else 0)
            for i in range(288)]
    partial = rows[:11] + rows[12:]
    now = start + timedelta(days=1, hours=2)
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": partial, "sensor.m2": partial})
    await c._async_nightly_job(now)
    assert c._scoreboard_state.days[iso].measured_kwh == .2
    assert iso in c._drift_state.daily_mae
    assert iso in c._drift_state.loss_evidence
    trained = (c._bias_state, c._shademap_state, c._quantile_state)
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    if already_reloaded:
        daily, hourly = await c._async_read_actuals(day)
        c._store.record_verified_actuals(iso, daily, hourly, local_day_edges_complete=True)
    await c._async_nightly_job(now)
    assert sum(c._store.get_actuals(iso).values()) == 204
    assert c._issued_after_cutoff(snapshot, day)
    assert iso not in c._store.get_scoreboard_state().days
    summary = c._scoreboard_summary()
    assert summary.get("last_checked_day") == {
        "date": iso, "outcome": "excluded", "reason": "late_issue", "missing_hours": None,
    }
    assert summary["newest_scored_date"] is None
    drift = c._store.get_drift_state()
    assert iso not in drift.daily_mae and iso not in drift.loss_evidence
    assert c._store.is_day_trained(iso)
    assert (c._bias_state, c._shademap_state, c._quantile_state) == trained


@pytest.mark.parametrize("include_last_weather_hour", [False, True])
async def test_local_day_score_does_not_need_following_day_buckets(monkeypatch, include_last_weather_hour):
    c, day, start, _, rows = _polar_day(monkeypatch, include_last_hour=include_last_weather_hour)
    iso = day.isoformat()
    local_only = rows[:288]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": local_only, "sensor.m2": local_only})
    await c._async_nightly_job(start + timedelta(days=1, hours=2))
    score = c._scoreboard_state.days.get(iso)
    assert score is not None
    assert score.engine_kwh == 5.28
    assert score.measured_kwh == pytest.approx(sum(row["mean"] for row in local_only) * 2 / 12000)
    assert score.engine_hourly_mae == pytest.approx(
        sum(abs(220 - 2 * sum(row["mean"] for row in rows[6 + i*12:18 + i*12]) / 12) for i in range(23)) / 23
    )
    assert c._drift_state.daily_mae[iso]["corrected_daily_bias"] == pytest.approx(5280 - score.measured_kwh * 1000)


@pytest.mark.parametrize("first_positive_minute", [0, 20])
async def test_measured_leading_local_fragment_sets_cutoff(monkeypatch, first_positive_minute):
    c, day, start, snapshot, rows = _polar_day(monkeypatch, issue_minutes=15)
    for i in range(first_positive_minute // 5):
        rows[i] = _row(start + timedelta(minutes=i * 5), 0)
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    await c._async_nightly_job(start + timedelta(days=1, hours=2))
    eligible = first_positive_minute > 15
    assert c._issued_after_cutoff(snapshot, day) is not eligible
    assert (day.isoformat() in c._scoreboard_state.days) is eligible


async def test_archived_modeled_leading_quarter_sets_cutoff_before_recorder_labels(monkeypatch):
    tz = ZoneInfo("Asia/Kolkata")
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", tz)
    day = date(2026, 6, 21)
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    c = _coord()
    c.hass.config.time_zone = tz.key
    c._site = replace(c._site, latitude=78.2, longitude=15.6)
    c._fetcher = _FakeFetcher([_om_payload(n_quarters=100, start_iso=(start - timedelta(minutes=15)).isoformat())])
    monkeypatch.setattr(dt_util, "utcnow", lambda: start + timedelta(minutes=15))
    c.data = await c._async_update_data()
    c.last_update_success = True
    assert c.data["wh_period"][start.isoformat()] > 0
    await c._snapshot_issued(day)
    issued = IssuedSnapshot.from_dict(c._store.get_issued(day.isoformat()))
    assert c._issued_after_cutoff(issued, day)


@pytest.mark.parametrize("detach", [True, False])
async def test_binding_change_preserves_completed_score_on_original_basis(monkeypatch, detach):
    c, day, start, _, rows = _polar_day(monkeypatch)
    iso = day.isoformat()
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    now = start + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    old_score = c._scoreboard_state.days[iso]
    old_actuals = dict(c._store.get_actuals(iso))
    a, b = c._site.planes
    c._site = replace(c._site, planes=(a, replace(b, actual_entity=None if detach else "sensor.new_m2")))
    replacement = [_row(start + timedelta(minutes=i * 5), 180 + (i // 12) % 8) for i in range(294)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows, "sensor.new_m2": replacement})
    await c._async_nightly_job(now)
    assert c._scoreboard_state.days[iso] == old_score
    assert c._store.get_actuals(iso) == old_actuals
    summary = c._scoreboard_summary()
    assert summary["newest_scored_date"] == iso
    assert summary.get("last_checked_day") == {
        "date": iso, "outcome": "retained", "reason": "meter_binding_changed", "missing_hours": None,
    }


async def test_unscored_date_can_replace_the_source_for_same_module(monkeypatch):
    c, day, start, _, rows = _polar_day(monkeypatch)
    iso = day.isoformat()
    missing_leading = rows[:1] + rows[6:]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": missing_leading})
    now = start + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    assert c._store.has_verified_actuals(iso)
    assert iso not in c._scoreboard_state.days
    assert c._scoreboard_summary().get("last_checked_day") == {
        "date": iso, "outcome": "excluded", "reason": "missing_actual_local_day_edges", "missing_hours": None,
    }
    a, b = c._site.planes
    c._site = replace(c._site, planes=(a, replace(b, actual_entity="sensor.new_m2")))
    replacement = [_row(start + timedelta(minutes=i * 5), 180 + (i // 12) % 8) for i in range(288)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows[:288], "sensor.new_m2": replacement})
    await c._async_nightly_job(now)
    score = c._scoreboard_state.days.get(iso)
    assert score is not None
    assert score.measured_kwh == pytest.approx(sum(row["mean"] for row in rows[:288] + replacement) / 12000)


async def test_nightly_publishes_persists_and_revises_the_latest_checked_day(monkeypatch):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=78.2, longitude=15.6)
    iso = day.isoformat()
    hours = [(start + timedelta(hours=h)).isoformat() for h in range(24)]
    curve = dict.fromkeys(hours, 220.0)
    snapshot = IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(hours), weather_day_complete=True,
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    )
    c._store.record_issued(iso, snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 + i // 12) for i in range(288)]
    now = start + timedelta(days=1, hours=2)
    # Skip today's snapshot, whose existing forecast payload isn't part of the scoring check.
    c._store.record_issued(now.date().isoformat(), snapshot.to_dict())
    c.data = {"status": "stale", DATA_KEY_SCOREBOARD: c._scoreboard_summary()}
    c.last_update_success = False
    publications = []
    monkeypatch.setattr(c, "async_update_listeners", lambda: publications.append(c.data))

    # One five-minute gap on one channel invalidates that UTC hour for the site.
    partial = rows[:132] + rows[133:]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": partial})
    await c._async_nightly_job(now)
    excluded = {
        "date": iso, "outcome": "excluded", "reason": "incomplete_hourly_evidence",
        "missing_hours": [hours[11]],
    }
    assert c._store.has_verified_actuals(iso)
    assert c.data[DATA_KEY_SCOREBOARD].get("last_checked_day") == excluded
    assert c.data[DATA_KEY_SCOREBOARD]["newest_scored_date"] is None
    assert publications == [c.data]
    assert c.data["status"] == "stale"
    assert c.last_update_success is False

    # A restart revalidates the complete outer v3 payload.
    restored_store = ForecastStore(None, "e1", store=FakeStore(_validate_v3(c._store._data)))
    await restored_store.async_load()
    c._store = restored_store
    c._scoreboard_state = restored_store.get_scoreboard_state()
    assert c._scoreboard_summary().get("last_checked_day") == excluded

    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    await c._async_nightly_job(now)
    scored = {"date": iso, "outcome": "scored", "reason": None, "missing_hours": None}
    assert c.data[DATA_KEY_SCOREBOARD]["last_checked_day"] == scored
    assert c.data[DATA_KEY_SCOREBOARD]["newest_scored_date"] == iso
    # A repeat and a sweep limited to an older day cannot republish, erase or
    # replace the verdict for the newest target.
    scoreboard_writes = []
    store_scoreboard = restored_store.set_scoreboard_state
    def record_scoreboard_write(state):
        scoreboard_writes.append(state)
        store_scoreboard(state)

    monkeypatch.setattr(restored_store, "set_scoreboard_state", record_scoreboard_write)
    await c._async_nightly_job(now)
    monkeypatch.setattr(c, "_catchup_days", lambda _: [day - timedelta(days=1)])
    await c._async_nightly_job(now)
    assert c.data[DATA_KEY_SCOREBOARD]["last_checked_day"] == scored
    assert len(publications) == 2
    assert scoreboard_writes == []


async def test_nightly_reports_hourly_evidence_at_the_gate_that_rejected_the_day(monkeypatch):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=78.2, longitude=15.6)
    iso = day.isoformat()
    hours = [(start + timedelta(hours=h)).isoformat() for h in range(24)]
    missing_weather = [hours[12], hours[13]]
    curve = dict.fromkeys(set(hours) - set(missing_weather), 220.0)
    snapshot = IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(curve),
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    )
    c._store.record_issued(iso, snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 + i // 12) for i in range(288)]
    now = start + timedelta(days=1, hours=2)
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows[84:]})
    await c._async_nightly_job(now)
    assert c._scoreboard_summary().get("last_checked_day") == {
        "date": iso, "outcome": "excluded", "reason": "low_coverage", "missing_hours": hours[:7],
    }

    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    await c._async_nightly_job(now)
    assert c._scoreboard_summary()["last_checked_day"] == {
        "date": iso, "outcome": "excluded", "reason": "daylight_weather_gap", "missing_hours": missing_weather,
    }


@pytest.mark.parametrize("already_verified", [False, True])
async def test_confirmed_late_issue_keeps_one_stable_verdict_with_scoring_disabled(
    monkeypatch, already_verified,
):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=62, longitude=0)
    iso = day.isoformat()
    hour = (start + timedelta(hours=12)).isoformat()
    curve = {hour: 200.0}
    snapshot = IssuedSnapshot(
        issued_at=(start + timedelta(hours=12)).isoformat(),
        status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(curve),
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    )
    c._store.record_issued(iso, snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 if i // 12 == 12 else 0)
            for i in range(288)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    if already_verified:
        c._store.record_verified_actuals(
            iso, {"M1": 100.0, "M2": 100.0}, {"M1": {hour: 100.0}, "M2": {hour: 100.0}},
            bindings={"M1": "sensor.m1", "M2": "sensor.m2"},
        )
    c._scoreboard_enabled = False
    scoreboard_writes = []
    store_scoreboard = c._store.set_scoreboard_state

    def record_scoreboard_write(state):
        scoreboard_writes.append(state)
        store_scoreboard(state)

    monkeypatch.setattr(c._store, "set_scoreboard_state", record_scoreboard_write)
    now = start + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    await c._async_nightly_job(now)
    assert c._scoreboard_summary()["last_checked_day"] == {
        "date": iso, "outcome": "excluded", "reason": "late_issue", "missing_hours": None,
    }
    assert len(scoreboard_writes) == 1


async def test_identical_nightly_verdict_retries_a_failed_store_write(monkeypatch):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=62, longitude=0)
    iso = day.isoformat()
    rows = [_row(start + timedelta(minutes=i * 5), 100 if i // 12 == 12 else 0)
            for i in range(288)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.m1": rows, "sensor.m2": rows})
    writes = []
    save_scoreboard = c._store.set_scoreboard_state

    def fail_first_write(state):
        writes.append(state)
        if len(writes) == 1:
            raise OSError("test append failure")
        save_scoreboard(state)

    monkeypatch.setattr(c._store, "set_scoreboard_state", fail_first_write)
    now = start + timedelta(days=1, hours=2)
    await c._async_nightly_job(now)
    verdict = {
        "date": iso, "outcome": "excluded", "reason": "missing_issue", "missing_hours": None,
    }
    assert c._scoreboard_summary().get("last_checked_day") == verdict
    assert c._store.get_scoreboard_state().last_check is None

    await c._async_nightly_job(now)
    await c._async_nightly_job(now)
    assert len(writes) == 2
    assert c._store.get_scoreboard_state() == c._scoreboard_state


async def test_case_only_legacy_bindings_allow_verified_recorder_label_refresh(monkeypatch):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=62, longitude=0)
    iso = day.isoformat()
    noon = start.replace(hour=12).isoformat()
    bindings = {"M1": "Sensor.M1", "M2": "Sensor.M2"}
    assert c._store.record_verified_actuals(
        iso, {"M1": 100, "M2": 100}, {"M1": {noon: 100}, "M2": {noon: 100}},
        bindings=bindings,
    )
    monkeypatch.setattr(c, "_scoreboard_enabled", False)
    fresh = {hour.isoformat(): wh for hour, wh in ((start.replace(hour=12), 100), (start.replace(hour=13), 110))}

    async def read(_):
        c._last_actuals_local_edges_complete = True
        return {"M1": 210, "M2": 210}, {"M1": fresh, "M2": fresh}

    monkeypatch.setattr(c, "_read_actuals_safe", read)
    await c._async_nightly_job(start + timedelta(days=1, hours=2))
    assert c._store.get_hourly_actuals(iso) == {"M1": fresh, "M2": fresh}
    assert c._store.actuals_bindings(iso) == bindings
    assert c._store.has_verified_local_day_edges(iso)
