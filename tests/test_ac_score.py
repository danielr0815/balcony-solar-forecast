"""AC is an independent whole-meter check, never a partial DC label."""
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _ac_score
from custom_components.balcony_solar_forecast.core.scoreboard import ac_daily_summary
from custom_components.balcony_solar_forecast.core.types import (
    AcDayScore,
    IssuedSnapshot,
    ScoreboardState,
)
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics


def _setup(monkeypatch, day, hours, zone="Europe/Berlin"):
    tz = ZoneInfo(zone)
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", tz)
    coord = _make_coordinator()
    coord._site = replace(coord._site, ac_actual_entity="sensor.ac", ac_actual_invert=True)
    coord.hass.config.time_zone = zone
    coord.data = None
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [day])
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    curve = {(start + timedelta(hours=i)).isoformat(): 150.0 if i == 12 else 0.0 for i in range(hours)}
    snap = IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        corrected_ac_hourly_wh=curve, complete_weather_hours=tuple(curve), weather_day_complete=True,
        ac_meter_source=coord._ac_comparison_source(),
    )
    coord._store.record_issued(day.isoformat(), snap.to_dict())
    return coord, start, snap


@pytest.mark.parametrize("day,hours", [
    (date(2026, 3, 29), 23), (date(2026, 12, 3), 24), (date(2026, 10, 25), 25),
])
async def test_ac_needs_every_five_minute_sample_even_when_dc_cannot_score(monkeypatch, day, hours):
    coord, start, _ = _setup(monkeypatch, day, hours)
    values = [1] * 12 + [0] * (11 * 12) + [-100] * 12 + [0] * (12 * (hours - 13))
    rows = [{"start": (start + timedelta(minutes=5*i)).timestamp(),
             "min": w, "mean": w, "max": w} for i, w in enumerate(values)]
    last = rows.pop()
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.ac": rows})

    async def no_dc(_):
        return {}, {}

    monkeypatch.setattr(coord, "_read_actuals_safe", no_dc)
    tomorrow = start + timedelta(hours=hours + 2)
    await coord._async_nightly_job(tomorrow)
    assert coord._scoreboard_summary()["ac_daily"]["scored_days"] == 0
    rows.append(last)
    await coord._async_nightly_job(tomorrow)
    summary = coord._scoreboard_summary()
    assert summary["basis"] == "DC" and summary["scored_days"] == 0
    assert summary["ac_daily"]["mae_wh"] == 51  # net 100 - 1 Wh after inversion
    assert summary["ac_daily"]["bias_wh"] == 51
    assert summary["ac_daily"]["oldest_scored_date"] == day.isoformat()
    assert coord._store.get_scoreboard_state() == coord._scoreboard_state
    assert coord._inverter_cal_state.n == 0
    coord._site = replace(coord._site, ac_actual_invert=False)
    assert coord._scoreboard_summary()["ac_daily"]["scored_days"] == 0
    await coord._async_nightly_job(tomorrow)
    assert coord._scoreboard_summary()["ac_daily"]["scored_days"] == 0


@pytest.mark.parametrize("change", ["missing", "no_time", "late", "weather", "old", "negative", "fractional"])
async def test_unverified_ac_curve_is_never_reconstructed(monkeypatch, change):
    day = date(2026, 4, 8)
    coord, start, snap = _setup(monkeypatch, day, 24, "Asia/Kolkata" if change == "fractional" else "UTC")
    raw = snap.to_dict()
    if change == "missing":
        raw["corrected_ac_hourly_wh"].pop(start.isoformat())
    elif change == "no_time":
        raw["issued_at"] = "invalid"
    elif change == "late":
        raw["issued_at"] = (start + timedelta(hours=9)).isoformat()
    elif change == "weather":
        raw["invalid_weather_hours"] = [start.isoformat()]
    elif change == "old":
        raw.pop("ac_meter_source")
    elif change == "negative":
        raw["corrected_ac_hourly_wh"][start.isoformat()] = -1
    coord._store.record_issued(day.isoformat(), raw)

    async def forbidden(_):
        pytest.fail("No separate meter read without trustworthy AC forecast")

    coord._async_read_ac_actuals = forbidden
    assert await _ac_score.assess_ac_day(coord, day) is None
    assert not coord._scoreboard_state.ac_days


async def test_ac_recheck_withdraws_late_evidence_and_respects_source_change(monkeypatch):
    day = date(2026, 9, 8)
    coord, _, snap = _setup(monkeypatch, day, 24)
    calls = []

    async def read(_):
        calls.append(day)
        if len(calls) == 1:
            coord._site = replace(coord._site, ac_actual_invert=False)
        return snap.corrected_ac_hourly_wh

    coord._async_read_ac_actuals = read
    await _ac_score.assess_ac_day(coord, day)
    assert not coord._scoreboard_state.ac_days
    coord._site = replace(coord._site, ac_actual_invert=True)
    await _ac_score.assess_ac_day(coord, day)
    await _ac_score.assess_ac_day(coord, day)
    assert len(calls) == 2 and coord._scoreboard_summary()["ac_daily"]["mae_wh"] == 0
    coord._store.record_late_issued(day.isoformat(), snap.issued_at)
    await _ac_score.assess_ac_day(coord, day)
    assert not coord._scoreboard_state.ac_days


def test_references_compare_same_targets_and_require_consecutive_calendar_days():
    source = "a" * 64
    days = {f"2026-03-{i:02}": AcDayScore(source, actual, 500)
            for i, actual in [(1, 100), (2, 200), (3, 300), (4, 600), (6, 900)]}
    days["2026-03-05"] = AcDayScore("b" * 64, 800, 700)
    summary = ac_daily_summary(days, source)
    assert summary["scored_days"] == 5
    assert summary["prior_1d"] == {"paired_days": 3, "model_mae_wh": 200, "reference_mae_wh": 500/3}
    assert summary["prior_3d"] == {"paired_days": 1, "model_mae_wh": 100, "reference_mae_wh": 400}
    stored = ScoreboardState(ac_days=days).to_dict()
    stored["ac_days"]["bogus"] = days["2026-03-01"].to_dict()
    stored["ac_days"]["2026-03-07"] = {"source": source, "measured_wh": True, "forecast_wh": 100}
    assert ScoreboardState.from_dict(stored).ac_days == days
    assert "ac_days" not in ScoreboardState().to_dict()


async def test_archive_uses_meter_at_publication_and_reuses_one_read_for_calibration(monkeypatch):
    from custom_components.balcony_solar_forecast.core.types import (
        WeatherSeries,
        WeatherSlot,
    )

    day = date(2026, 9, 8)
    coord, start, _ = _setup(monkeypatch, day, 24, "UTC")
    coord._store.issued.clear()
    source = coord._ac_comparison_source()
    weather = WeatherSeries(tuple(WeatherSlot(start + timedelta(minutes=15*i), 0, 0, 0, 15) for i in range(96)))
    coord._cached_weather = lambda: weather
    generation = await coord._compute(weather, start)
    result = generation.result
    coord._generation = generation
    coord.data = coord._build_data(result, result.hourly_wh, start, "fresh", timedelta(), generation=generation)
    coord.data["issued_at"] = start.isoformat()
    coord._site = replace(coord._site, ac_actual_invert=False)
    await coord._snapshot_issued(day)
    snapshot = IssuedSnapshot.from_dict(coord._store.get_issued(day.isoformat()))
    assert snapshot.ac_meter_source == source
    assert snapshot.weather_day_complete and len(snapshot.corrected_ac_hourly_wh) == 24
    coord._site = replace(coord._site, ac_actual_invert=True)
    coord.data = None
    reads = []

    async def ac_read(_):
        reads.append(day)
        return {k: 380 if i == 12 else 0 for i, k in enumerate(sorted(snapshot.corrected_ac_hourly_wh))}

    async def dc_read(_):
        return {"M1": 200, "M2": 200}, {
            m: {(start + timedelta(hours=12)).isoformat(): 200} for m in ("M1", "M2")
        }

    monkeypatch.setattr(coord, "_async_read_ac_actuals", ac_read)
    monkeypatch.setattr(coord, "_read_actuals_safe", dc_read)
    await coord._async_nightly_job(start + timedelta(hours=26))
    assert reads == [day]
    assert coord._scoreboard_summary()["ac_daily"]["mae_wh"] == 380
    assert coord._inverter_cal_state.n == 1


async def test_ac_evidence_precedes_publication_without_any_dc_readings(monkeypatch):
    day = date(2026, 12, 4)
    coord, start, snap = _setup(monkeypatch, day, 24, "UTC")
    issued = replace(snap, issued_at=(start + timedelta(hours=4)).isoformat())
    coord._store.record_issued(day.isoformat(), issued.to_dict())

    async def ac_read(_):
        return {**snap.corrected_ac_hourly_wh, (start + timedelta(hours=2)).isoformat(): 90}

    coord._async_read_ac_actuals = ac_read
    await _ac_score.assess_ac_day(coord, day)
    assert not coord._scoreboard_state.ac_days


@pytest.mark.parametrize(("night_hours", "expected_actual"), [
    ((2.45, -0.75), 151.7),
    ((2.0, 1.0), 153.0),
    ((2.0, 1.01), None),
    ((3.01, -2.0), None),
])
async def test_ac_preissue_night_noise_does_not_change_net_energy(monkeypatch, night_hours, expected_actual):
    day = date(2026, 12, 16)
    coord, start, snap = _setup(monkeypatch, day, 24)
    stamp = start + timedelta(hours=1, minutes=16)
    coord._store.record_issued(day.isoformat(), replace(snap, issued_at=stamp.isoformat()).to_dict())
    readings = {
        **snap.corrected_ac_hourly_wh,
        start.isoformat(): night_hours[0],
        (start + timedelta(hours=1)).isoformat(): night_hours[1],
    }

    async def ac_read(_):
        return readings

    coord._async_read_ac_actuals = ac_read
    assert await _ac_score.assess_ac_day(coord, day) == (coord._inverter_cal_source(), readings)
    score = coord._scoreboard_state.ac_days.get(day.isoformat())
    if expected_actual is None:
        assert score is None
    else:
        assert score.measured_wh == pytest.approx(expected_actual)
        assert score.forecast_wh == 150


async def test_ac_small_positive_preissue_energy_at_daylight_is_production(monkeypatch):
    day = date(2026, 6, 21)
    coord, start, snap = _setup(monkeypatch, day, 24)
    # Tromsø at the solstice has midnight sun, even before a nominal night issue.
    coord._site = replace(coord._site, latitude=69.65, longitude=18.96)
    stamp = start + timedelta(hours=1, minutes=16)
    coord._store.record_issued(day.isoformat(), replace(snap, issued_at=stamp.isoformat()).to_dict())

    async def ac_read(_):
        return {**snap.corrected_ac_hourly_wh, start.isoformat(): 0.1}

    coord._async_read_ac_actuals = ac_read
    await _ac_score.assess_ac_day(coord, day)
    assert not coord._scoreboard_state.ac_days


@pytest.mark.parametrize("reason", ["late", "forecast", "dc"])
async def test_ac_noise_exception_keeps_publication_and_forecast_checks(monkeypatch, reason):
    day = date(2026, 12, 16)
    coord, start, snap = _setup(monkeypatch, day, 24)
    stamp = start + (timedelta(hours=6, minutes=1) if reason == "late" else timedelta(hours=1))
    if reason == "forecast":
        snap = replace(snap, corrected_ac_hourly_wh={**snap.corrected_ac_hourly_wh, start.isoformat(): 0.1})
    elif reason == "dc":
        coord._store.record_verified_actuals(
            day.isoformat(), {"M1": 0.1}, {"M1": {start.isoformat(): 0.1}},
        )
    coord._store.record_issued(day.isoformat(), replace(snap, issued_at=stamp.isoformat()).to_dict())

    async def forbidden(_):
        pytest.fail("A failed publication check precedes the AC meter read")

    coord._async_read_ac_actuals = forbidden
    assert await _ac_score.assess_ac_day(coord, day) is None


async def test_retained_dc_score_does_not_block_ac_or_mix_local_dates(monkeypatch):
    from custom_components.balcony_solar_forecast.core.types import DayScore

    day = date(2026, 12, 4)
    coord, start, snap = _setup(monkeypatch, day, 24, "UTC")
    iso = day.isoformat()
    old = DayScore(iso, "fog", 0.1, 0.2, 0.1)
    coord._scoreboard_state = ScoreboardState(days={iso: old})
    coord._store.record_verified_actuals(iso, {"M1": 100}, {"M1": {(start + timedelta(hours=12)).isoformat(): 100}})

    async def ac_read(_):
        return snap.corrected_ac_hourly_wh

    coord._async_read_ac_actuals = ac_read
    await coord._async_nightly_job(start + timedelta(hours=26))
    assert coord._scoreboard_summary()["ac_daily"]["scored_days"] == 1
    assert coord._scoreboard_state.days[iso] == old
    coord.hass.config.time_zone = "Europe/Berlin"
    assert coord._scoreboard_summary()["ac_daily"]["scored_days"] == 0


def test_ac_reference_distinguishes_no_pair_from_perfect_zero_across_leap_day():
    source = "e" * 64
    zero = AcDayScore(source, 0, 0)
    days = {"2024-02-28": zero, "2024-03-01": zero}
    summary = ac_daily_summary(days, source)
    assert summary["mae_wh"] == 0
    unknown = {"paired_days": 0, "model_mae_wh": None, "reference_mae_wh": None}
    assert summary["prior_1d"] == summary["prior_3d"] == unknown
    days["2024-02-29"] = zero
    summary = ac_daily_summary(days, source)
    assert summary["prior_1d"] == {"paired_days": 2, "model_mae_wh": 0, "reference_mae_wh": 0}
    assert summary["prior_3d"] == unknown
