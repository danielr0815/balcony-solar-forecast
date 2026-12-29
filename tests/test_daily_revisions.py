"""Published local-day headline history and its private evidence (ADR-0037)."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast import _forecast_history as history
from custom_components.balcony_solar_forecast import _nightly, _services
from custom_components.balcony_solar_forecast.const import RLS_MIN_SAMPLES
from custom_components.balcony_solar_forecast.core import shademap, solpos
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    ShademapBin,
    ShademapState,
    WeatherSeries,
    WeatherSlot,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.services import _Call, _FakeHass, _IssuedCoordinator
from tests.helpers.store import FakeStore
from tests.helpers.weather import _FakeFetcher, _om_payload

_DAY = date(2026, 6, 21)
_DATE = _DAY.isoformat()


def _archive():
    return {
        "version": 2, "status": "fresh", "issue_time_zone": "UTC",
        "computed_at": _DATE + "T01:14:59+00:00", "issued_at": _DATE + "T01:15:00+00:00",
        "archived_at": _DATE + "T01:30:01+00:00", "weather_day_complete": True,
        "corrected_daily_kwh": {_DATE: 5.2},
        "corrected_ac_hourly_wh": {_DATE + "T12:00:00+00:00": 4700},
        "night_headline": {"energy_today_kwh": 4.5, "energy_today_kwh_ac": 4.25,
                           "daily_origin": ["a" * 64, "b" * 64, "c" * 64] + [""] * 12},
        "intraday_history": {"time_zone": "UTC", "points": []},
    }


def _point(hour, dc, ac, *, weather="b", learner="c", series="a"):
    return {
        "issued_at": f"{_DATE}T{hour:02}:00:00+00:00",
        "energy_today_kwh": dc, "energy_today_kwh_ac": ac,
        "power_now_w": hour * 10, "power_now_w_ac": hour * 9, "intraday_scalar": 1.15,
        "daily_origin": [series * 64, weather * 64, learner * 64] + [""] * 12,
    }


def _result(raw, include=True, zone="UTC"):
    coord = _IssuedCoordinator({_DATE: raw}, eta=0.5)
    hass = coord.hass = _FakeHass({"e1": coord})
    hass.config.time_zone = zone
    request = _services.GET_ISSUED_FORECAST_SCHEMA({"date": _DATE, "include_history": include})
    return _services._handle_get_issued_forecast(hass, _Call(request))["result"]


def test_daily_revisions_are_opt_in_and_use_published_headlines_only():
    raw = _archive()
    raw["intraday_history"]["points"] = [
        _point(2, 4.5, 4.25),  # power changed, not the headline
        _point(3, 4.499, 4.25, weather="d"),
        _point(4, 4.499, 4.2, weather="d", learner="e"),
        _point(5, 5, 4.7, weather="f", learner="b"),
        _point(6, 5, 4.7, weather="f", learner="b"),
        _point(7, 0, 0, weather="f", learner="b"),
    ]
    before = deepcopy(raw)
    default = _result(raw, include=False)
    assert "daily_revisions" not in default and "intraday_history" not in default
    result = _result(raw)
    assert result["daily_wh"] == 5200  # corrected curve sum, distinct from the DC headline
    assert len(result["intraday_history"]) == 6
    rows = result["daily_revisions"]
    assert rows[0] == {
        "kind": "night", "issued_at": _DATE + "T01:15:00+00:00", "energy_today_kwh": 4.5,
        "energy_today_kwh_ac": 4.25, "delta_dc_kwh": None, "delta_ac_kwh": None, "reason": "unknown",
    }
    assert [(row["issued_at"][11:16], row["delta_dc_kwh"], row["delta_ac_kwh"], row["reason"])
            for row in rows[1:]] == [
        ("03:00", -0.001, 0, "weather"),
        ("04:00", 0, -0.05, "learner"),
        ("05:00", 0.501, 0.5, "mixed"),
        ("07:00", -5, -4.7, "unknown"),
    ]
    assert all(row["kind"] == "revision" for row in rows[1:])
    assert "daily_origin" not in str(result)
    assert raw == before
    assert _result(raw, zone="Europe/Berlin")["reason"] == "time_zone_changed"
    assert "daily_revisions" not in _result(raw, zone="Europe/Berlin")
    # More frequent manual refreshes may already have displaced early points.
    # Keep the frozen baseline plus at most the latest 100 actual publications.
    start = datetime(2026, 6, 21, 2, tzinfo=UTC)
    raw["intraday_history"]["points"] = [
        {**_point(2, 5 + i / 100, 4), "issued_at": (start + timedelta(minutes=i)).isoformat()}
        for i in range(105)
    ]
    bounded = _result(raw)["daily_revisions"]
    assert len(bounded) == 101
    assert bounded[0] == rows[0]
    assert bounded[1]["issued_at"] == "2026-06-21T02:05:00+00:00"
    assert bounded[1]["delta_dc_kwh"] == 0.55


@pytest.mark.parametrize("defect", ["absent", "late_computation", "old_day", "incomplete", "bool", "nan", "negative"])
def test_missing_night_heading_never_uses_curve_sums_or_current_eta(defect):
    raw = _archive()
    if defect == "absent":
        del raw["night_headline"]
    elif defect == "late_computation":
        raw["computed_at"] = _DATE + "T01:16:00+00:00"
    elif defect == "old_day":
        raw["computed_at"] = "2026-06-20T23:59:59+00:00"
    elif defect == "incomplete":
        raw["weather_day_complete"] = False
    else:
        raw["night_headline"]["energy_today_kwh_ac"] = {"bool": True, "nan": float("nan"), "negative": -1}[defect]
    assert "daily_revisions" not in _result(raw)
    first, second = _point(3, 2, 1.8), _point(4, 3, 2.7)
    del first["daily_origin"]
    raw["intraday_history"]["points"] = [first, second]
    rows = _result(raw)["daily_revisions"]
    assert [(row["kind"], row["delta_dc_kwh"], row["delta_ac_kwh"], row["reason"]) for row in rows] == [
        ("initial", None, None, "unknown"), ("revision", 1, 0.9, "unknown"),
    ]
    raw["version"] = 1
    assert "daily_revisions" not in _result(raw)


@pytest.mark.parametrize("origin", [None, "bad", [], ["a" * 64, "z" * 64, "b" * 64] + [""] * 12,
                                    ["a" * 64, "f" * 64, "c" * 64] + ["invalid"] * 12,
                                    ["e" * 64, "f" * 64, "c" * 64] + [""] * 12])
def test_corrupt_or_different_series_keeps_delta_without_attribution(origin):
    raw = _archive()
    raw["intraday_history"]["points"] = [{**_point(4, 4.9, 4.4), "daily_origin": origin}]
    _, row = _result(raw)["daily_revisions"]
    assert row["delta_ac_kwh"] == 0.15 and row["reason"] == "unknown"


def test_repeated_autumn_hour_and_midnight_are_assigned_to_local_day():
    day = date(2026, 10, 25)
    raw = _archive()
    raw.update(issue_time_zone="Europe/Berlin", computed_at="2026-10-24T23:00:00Z",
               issued_at="2026-10-24T23:00:01Z", archived_at="2026-10-24T23:30:00Z")
    raw["intraday_history"] = {
        "time_zone": "Europe/Berlin",
        "points": [{**_point(i, 2 + i, 1 + i), "issued_at": stamp} for i, stamp in enumerate([
            "2026-10-25T02:15:00+02:00", "2026-10-25T02:15:00+01:00",
            "2026-10-25T02:10:00+01:00", "2026-10-25T23:00:00Z",
        ])],
    }
    rows = history.response_fields(raw, day)["daily_revisions"]
    assert [row["issued_at"] for row in rows] == [
        "2026-10-24T23:00:01+00:00", "2026-10-25T00:15:00+00:00", "2026-10-25T01:15:00+00:00",
    ]


async def test_daily_origin_ignores_tomorrow_nowcast_and_untrained_bias(monkeypatch):
    coord = _make_coordinator()
    now = datetime(2026, 6, 21, 12, tzinfo=UTC)
    today = WeatherSlot(now, 500, 600, 150, 22, visibility_m=20)
    tomorrow = replace(today, start=now + timedelta(days=1))
    first = await coord._compute(WeatherSeries((today, tomorrow)), now)
    coord._intraday_scalar = 1.2
    coord._bias_state = BiasState(cells={"fog|midday": BiasCell(theta=1.1, n=RLS_MIN_SAMPLES - 1)})
    second = await coord._compute(WeatherSeries((today, replace(tomorrow, ghi=750))), now)
    assert first.provenance["weather_sha256"] != second.provenance["weather_sha256"]
    assert first.provenance["learner_sha256"] != second.provenance["learner_sha256"]
    assert first.daily_origin == second.daily_origin
    coord._bias_state = BiasState(cells={"fog|midday": BiasCell(theta=1.1, n=RLS_MIN_SAMPLES)})
    async def executor(run):
        coord._bias_state = BiasState()  # a later update cannot rewrite the bound computation
        return run()
    monkeypatch.setattr(coord.hass, "async_add_executor_job", executor)
    third = await coord._compute(WeatherSeries((today, tomorrow)), now)
    assert third.daily_origin[:2] == first.daily_origin[:2]
    assert history._reason(first.daily_origin, third.daily_origin) == "learner"


async def test_real_nightly_and_live_outputs_survive_archive_reload(monkeypatch):
    backend = FakeStore()
    coord = _make_coordinator(ForecastStore(None, "e1", store=backend))
    coord._fetch_interval = timedelta(minutes=10)
    payload = _om_payload(n_quarters=104, start_iso=_DATE + "T00:00")
    revised = deepcopy(payload)
    revised["minutely_15"]["direct_normal_irradiance"] = [200] * 104
    coord._fetcher = _FakeFetcher([payload, revised])
    now = datetime(2026, 6, 21, 1, 15, tzinfo=UTC)
    monkeypatch.setattr(history.dt_util, "utcnow", lambda: now)
    first = coord.data = await coord._async_update_data()
    coord.last_update_success = True
    now += timedelta(minutes=15)
    await _nightly.snapshot_issued(coord, _DAY)
    raw = coord._store.get_issued(_DATE)
    baseline, = _result(raw)["daily_revisions"]
    assert baseline["issued_at"] == "2026-06-21T01:15:00+00:00"
    assert baseline["energy_today_kwh"] == first["energy_today_kwh"]
    assert baseline["energy_today_kwh_ac"] == first["energy_today_kwh_ac"]
    now += timedelta(hours=5)
    second = coord.data = await coord._async_update_data()
    await coord._store.async_flush()
    loaded = ForecastStore(None, "e1", store=FakeStore(deepcopy(backend.saved)))
    await loaded.async_load()
    rows = _result(loaded.get_issued(_DATE))["daily_revisions"]
    assert len(rows) == 2 and rows[0] == baseline
    assert rows[1]["energy_today_kwh"] == second["energy_today_kwh"] < first["energy_today_kwh"]
    assert rows[1]["energy_today_kwh_ac"] == second["energy_today_kwh_ac"] < first["energy_today_kwh_ac"]
    assert rows[1]["reason"] == "weather"


async def test_daily_bias_compares_only_cells_applied_to_either_issue():
    """An unused fog coefficient must not turn a DNI revision into a mixed change."""
    coord = _make_coordinator()
    now = datetime(2026, 6, 21, tzinfo=UTC)
    slots = tuple(WeatherSlot(now + timedelta(minutes=15 * i), 500, 600, 150, 22) for i in range(96))
    first = await coord._compute(WeatherSeries(slots), now)
    coord._bias_state = BiasState(cells={"fog|morning": BiasCell(theta=1.18, n=RLS_MIN_SAMPLES)})
    changed_weather = WeatherSeries(tuple(replace(slot, dni=300) for slot in slots))
    second = await coord._compute(changed_weather, now)
    assert not first.day_factor and not second.day_factor
    assert sum(second.result.dayahead_watts) < sum(first.result.dayahead_watts)
    assert history._reason(first.daily_origin, second.daily_origin) == "weather"

    # Visibility alone selects a different cell. The trained value itself
    # already existed in the preceding generation and has not changed.
    fog = WeatherSeries(tuple(replace(slot, visibility_m=20) for slot in changed_weather.slots))
    third = await coord._compute(fog, now)
    assert third.day_factor and sum(third.result.dayahead_watts) > sum(second.result.dayahead_watts)
    assert history._reason(second.daily_origin, third.daily_origin) == "weather"
    assert history._reason(third.daily_origin, second.daily_origin) == "weather"
    assert history._reason(first.daily_origin, third.daily_origin) == "mixed"
    assert history._reason(third.daily_origin, first.daily_origin) == "mixed"

    # The private evidence also has to survive serialization and validation.
    raw = _archive()
    raw["night_headline"]["daily_origin"] = list(second.daily_origin)
    raw["intraday_history"]["points"] = [
        {**_point(4, 5, 4.7), "daily_origin": list(third.daily_origin)},
        {**_point(5, 4.8, 4.3), "daily_origin": list(first.daily_origin)},
    ]
    assert [r["reason"] for r in _result(raw)["daily_revisions"]] == ["unknown", "weather", "mixed"]

    # At this longitude 09:30 UTC is already in the solar midday bin,
    # but the morning coefficient still carries positive interpolation weight.
    blend = WeatherSeries((fog.slots[38],))
    noon = WeatherSeries((fog.slots[45],))
    transition = await coord._compute(blend, now)
    midday = await coord._compute(noon, now)
    assert 1 < transition.day_factor[blend.slots[0].start] < 1.18
    assert not midday.day_factor
    coord._bias_state = BiasState()
    neutral = await coord._compute(blend, now)
    unused = await coord._compute(noon, now)
    assert history._reason(transition.daily_origin, neutral.daily_origin) == "learner"
    assert history._reason(midday.daily_origin, unused.daily_origin) == "unknown"


async def test_daily_shade_compares_effective_solar_positions_not_the_entire_map():
    coord = _make_coordinator()
    now = datetime(2026, 6, 21, 10, tzinfo=UTC)
    slot = WeatherSlot(now, 500, 600, 150, 22)
    first = await coord._compute(WeatherSeries((slot,)), now)
    # A bin from the opposite half-year cannot affect this sun position.
    trained = ShademapBin(tau=0.25, n=30)
    coord._shademap_state = ShademapState(channels={"M1": {"0:0:1": trained}})
    revised = WeatherSeries((replace(slot, dni=300),))
    second = await coord._compute(revised, now)
    assert first.result.dayahead_watts != second.result.dayahead_watts
    assert history._reason(first.daily_origin, second.daily_origin) == "weather"
    az, el = solpos.sun_position(slot.midpoint, coord._site.latitude, coord._site.longitude)
    key = shademap.shademap_bin_key(az, el, slot.midpoint.timetuple().tm_yday)
    coord._shademap_state = ShademapState(channels={"M1": {key: trained}})
    third = await coord._compute(revised, now)
    assert third.result.dayahead_watts[0] < second.result.dayahead_watts[0]
    assert history._reason(second.daily_origin, third.daily_origin) == "learner"
    assert history._reason(first.daily_origin, third.daily_origin) == "mixed"
