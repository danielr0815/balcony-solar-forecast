"""Historical local-day evidence survives a change of HA timezone."""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _ac_score, _nightly, _shadow_trial
from custom_components.balcony_solar_forecast._scoreboard_glue import (
    IssueTiming,
    issue_timing,
    remember_confirmed_late_issue,
)
from custom_components.balcony_solar_forecast.core.types import (
    AcDayScore,
    DayScore,
    IssuedSnapshot,
)
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.weather import NOW

DAY = NOW.date()
ISO = DAY.isoformat()
MIDNIGHT = NOW.replace(hour=0)


def _set_zone(monkeypatch, coord, zone):
    coord.hass.config.time_zone = zone
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo(zone))


@pytest.fixture
def archive(monkeypatch):
    coord = _make_coordinator()
    coord.data = None
    coord._site = replace(coord._site, ac_actual_entity="sensor.total_ac")
    _set_zone(monkeypatch, coord, "UTC")
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])
    curve = {(MIDNIGHT + timedelta(hours=i)).isoformat(): 240.0 if i == 12 else 0.0 for i in range(24)}
    ac_curve = {hour: wh * .9 for hour, wh in curve.items()}
    snapshot = IssuedSnapshot(
        issued_at=MIDNIGHT.isoformat(), issue_time_zone="UTC", status="fresh",
        raw_hourly_wh=curve, corrected_hourly_wh=curve, corrected_ac_hourly_wh=ac_curve,
        complete_weather_hours=tuple(curve), weather_day_complete=True,
        ac_meter_source=coord._ac_comparison_source(),
    )
    coord._store.record_issued(ISO, snapshot.to_dict())
    power = {NOW.isoformat(): 115.0}
    coord._store.record_verified_actuals(
        ISO, {"M1": 115.0, "M2": 115.0}, {"M1": power, "M2": power},
        bindings=_nightly.actual_meter_bindings(coord),
    )
    coord._scoreboard_state = replace(
        coord._scoreboard_state,
        days={ISO: DayScore(ISO, "clear", .23, .24, .01, 10.0)},
        ac_days={ISO: AcDayScore(snapshot.ac_meter_source, 215.0, 216.0)},
    )
    coord._drift_state = replace(coord._drift_state, daily_mae={ISO: {"raw": 10.0, "corrected": 10.0}})
    return coord, snapshot


def test_timezone_change_leaves_issue_timing_unverified_without_permanent_late_flag(monkeypatch, archive):
    coord, snapshot = archive
    assert issue_timing(coord, snapshot, DAY)[0] is IssueTiming.ELIGIBLE
    _set_zone(monkeypatch, coord, "Asia/Tokyo")
    assert not remember_confirmed_late_issue(coord, snapshot, DAY)
    assert issue_timing(coord, snapshot, DAY)[0] is IssueTiming.UNVERIFIED
    assert coord._store.confirmed_late_issued(ISO) is None
    # Without an explicit archived zone the historic interpretation still applies.
    assert issue_timing(coord, replace(snapshot, issue_time_zone=None), DAY)[0] is IssueTiming.LATE
    _set_zone(monkeypatch, coord, "UTC")
    assert issue_timing(coord, snapshot, DAY)[0] is IssueTiming.ELIGIBLE


async def test_timezone_change_skips_nightly_day_and_preserves_its_evidence(monkeypatch, archive):
    coord, snapshot = archive
    reads = []

    async def actuals(day):
        reads.append(day)
        return {"M1": 120.0, "M2": 120.0}, {"M1": {NOW.isoformat(): 120.0}, "M2": {NOW.isoformat(): 120.0}}

    monkeypatch.setattr(coord, "_read_actuals_safe", actuals)
    scores = coord._scoreboard_state
    drift = coord._drift_state
    hourly = deepcopy(coord._store.get_hourly_actuals(ISO))
    issued = deepcopy(coord._store.get_issued(ISO))
    now = MIDNIGHT + timedelta(days=1, hours=2)
    _set_zone(monkeypatch, coord, "Asia/Tokyo")
    await coord._async_nightly_job(now)
    assert reads == []
    assert coord._store.get_hourly_actuals(ISO) == hourly
    assert coord._store.get_issued(ISO) == issued
    assert coord._scoreboard_state == scores
    assert coord._drift_state == drift
    assert coord._store.confirmed_late_issued(ISO) is None
    assert not _nightly._actuals_need_refresh(coord, DAY)

    _set_zone(monkeypatch, coord, "UTC")
    await coord._async_nightly_job(now)
    assert reads == [DAY]
    assert coord._store.get_hourly_actuals(ISO)["M1"] == {NOW.isoformat(): 120.0}
    assert issue_timing(coord, snapshot, DAY)[0] is IssueTiming.ELIGIBLE


async def test_timezone_change_preserves_scores_in_direct_evaluators(monkeypatch, archive):
    coord, _ = archive
    scores = coord._scoreboard_state
    # Even if the config still advertises UTC, HA's local-day boundaries may
    # already have switched. In that case the AC meter identity stays equal.
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("Asia/Tokyo"))
    await _ac_score.assess_ac_day(coord, DAY)
    assert coord._scoreboard_state.ac_days == scores.ac_days
    await coord._score_scoreboard_day(DAY)
    assert coord._scoreboard_state == scores
    assert coord._store.confirmed_late_issued(ISO) is None


async def test_configured_timezone_change_skips_direct_shadow_counter_read(monkeypatch, archive):
    coord, _ = archive
    considered = []
    coord.hass.config.time_zone = "Asia/Tokyo"

    def resolve_bindings(_coord):
        considered.append(DAY)
        return {}

    monkeypatch.setattr(_shadow_trial, "_counter_bindings", resolve_bindings)
    await _shadow_trial.assess_daily(coord, DAY)
    assert considered == []
    coord.hass.config.time_zone = "UTC"
    await _shadow_trial.assess_daily(coord, DAY)
    assert considered == [DAY]


async def test_timezone_change_during_recorder_read_discards_refresh(monkeypatch, archive):
    coord, _ = archive
    hourly = deepcopy(coord._store.get_hourly_actuals(ISO))
    reads = []

    async def actuals(day):
        reads.append(day)
        _set_zone(monkeypatch, coord, "Asia/Tokyo")
        return {"M1": 999.0, "M2": 999.0}, {"M1": {NOW.isoformat(): 999.0}, "M2": {NOW.isoformat(): 999.0}}

    monkeypatch.setattr(coord, "_read_actuals_safe", actuals)
    await coord._async_nightly_job(MIDNIGHT + timedelta(days=1, hours=2))
    assert reads == [DAY]
    assert coord._store.get_hourly_actuals(ISO) == hourly
