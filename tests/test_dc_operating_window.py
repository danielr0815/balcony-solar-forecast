"""The paired DC window is independent of strict days and pooled hourly errors."""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _actuals,
    _dc_edges,
    _dc_review,
    _nightly_measurements,
    diagnostics,
)
from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD
from custom_components.balcony_solar_forecast.core.provenance import digest
from custom_components.balcony_solar_forecast.sensor import EngineDailyKwhMaeSensor
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.dc_review import DAY, ISO, START, _row
from tests.helpers.dc_review import dc_review_site as dc_review_site
from tests.helpers.store import FakeStore


@pytest.fixture
def site(dc_review_site, monkeypatch):
    site = dc_review_site
    site.clock = START + timedelta(days=1, hours=2)
    monkeypatch.setattr(dt_util, "now", lambda: site.clock)
    site.edges = AsyncMock(return_value={m: {"status": "sleep_consistent"} for m in ("M1", "M2")})
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", site.edges)
    return site


async def _review(site, day=DAY):
    reading = await _actuals.read_dc_day(site.hass, site._site, day)
    await _dc_review.nightly(site, day, reading)


def _window(site):
    window = site._scoreboard_summary().get("dc_operating_window")
    assert window is not None, "DC comparison missing for the closed calendar window"
    return window


async def test_sleeping_edges_compare_only_shared_energy_without_new_labels(site, monkeypatch):
    await site._async_nightly_job(site.clock)
    before = deepcopy(site._store._data)
    read = AsyncMock(side_effect=AssertionError("summary must reuse retained evidence"))
    monkeypatch.setattr(_actuals, "read_dc_day", read)
    sb = site._scoreboard_summary()
    assert sb["scored_days"] == 0 and sb["engine_daily_kwh_mae"] is None
    assert sb["dc_observed_hours"]["mae_wh"] == 10
    assert site._store.get_actuals(ISO) == {"M1": 740, "M2": 740}
    window = _window(site)
    # Seven hours. Errors alternate -10/+10, so the signed sum is -10 Wh.
    # Neither the 150 Wh of measured edges nor the forecast edges belong here.
    assert window["by_date"][ISO] == {
        "status": "scored", "quality": "sleep_consistent", "n": 7, "expected": 9,
        "forecast_paired_wh": 1470, "paired_wh": 1480, "error_wh": -10,
    }
    assert window["basis"] == "DC" and window["days"] == 1
    assert window["mae_wh"] == 10 and window["bias_wh"] == -10
    assert window["days_behind"] == 0 and window["stale"] is False
    site.data = {DATA_KEY_SCOREBOARD: sb}
    sensor = EngineDailyKwhMaeSensor(site)
    assert sensor.native_value is None
    assert sensor.extra_state_attributes["dc_operating_window"] == window
    assert "dc_operating_window" in sensor._unrecorded_attributes
    assert diagnostics._scoreboard_summary(site, site.data)["dc_operating_window"] == window
    assert site._store._data == before
    read.assert_not_awaited()
    site.edges.assert_awaited_once()
    site._store = ForecastStore(None, "e1", store=FakeStore(before))
    await site._store.async_load()
    assert _window(site) == window


async def test_windows_weight_dates_equally_and_retract_with_age_and_veto(site):
    await _review(site)
    start = START + timedelta(days=1)
    day = start.date()
    iso = day.isoformat()
    raw = site._store.get_issued(ISO)
    curve = {(start + timedelta(hours=h)).isoformat(): 220.0 if 8 <= h <= 16 else 0.0 for h in range(24)}
    site._store.record_issued(iso, {
        **raw, "issued_at": start.isoformat(), "raw_hourly_wh": curve,
        "corrected_hourly_wh": curve, "complete_weather_hours": list(curve),
    })
    site.samples = {k: [_row(i + 288) for i in range(96, 204)] for k in site.samples}
    await _review(site, day)
    assert list(_window(site)["by_date"]) == [ISO]  # today is not closed yet
    site.clock += timedelta(days=1)
    window = _window(site)
    assert window["first"] == ISO and window["latest"] == iso
    assert (window["n"], window["expected"], window["days"]) == (16, 18, 2)
    assert window["by_date"][iso]["quality"] == "complete_hours"
    assert window["by_date"][iso]["error_wh"] == 100  # 9 × 220 - (5 × 200 + 4 × 220)
    assert (window["mae_wh"], window["bias_wh"]) == (55, 45)
    site._store.record_dc_review_late(iso, start.isoformat())
    window = _window(site)
    assert window["by_date"][iso] == {"status": "excluded", "exclusion": "late"}
    assert window["days"] == 1 and window["days_behind"] == 1 and window["stale"] is True
    assert window["latest"] == ISO and window["bias_wh"] == -10
    site._scoreboard_window_days = 1
    window = _window(site)
    assert window["days"] == 0 and window["mae_wh"] is window["bias_wh"] is None
    assert window["latest"] is window["days_behind"] is window["stale"] is None
    site._scoreboard_window_days = 90
    site.clock += timedelta(days=14)
    assert _window(site)["window_days"] == 14 and not _window(site)["by_date"]
    assert _dc_review.summary(site)["n"] == 7  # existing retained-hour view is independent


@pytest.mark.parametrize("hour", [None, 16, 12, "unknown"])
async def test_unverified_edges_never_count_and_outages_inside_window_forbid_comparison(site, hour):
    site.edges.return_value = {}
    if hour:
        # _dc_edges._pair_evidence assigns the status to BOTH ports, but
        # only the port with an actual transition has outage timestamps.
        site.edges.return_value = {m: {"status": "internal_power_outage"} for m in ("M1", "M2")}
    if isinstance(hour, int):
        at = START.replace(hour=hour, minute=3)
        site.edges.return_value["M1"]["internal_transitions"] = [
            {"at": at.isoformat(), "available": False},
            {"at": (at + timedelta(seconds=125)).isoformat(), "available": True},
        ]
    await _review(site)
    assert _dc_review.summary(site)["n"] == 7
    window = _window(site)
    assert window["days"] == 0 and window["mae_wh"] is None
    row = window["by_date"][ISO]
    if hour in (12, "unknown"):
        assert row["status"] == "excluded" and row["exclusion"] == "internal_power_outage"
        assert "error_wh" not in row
    else:
        assert row["status"] == "partial" and row["quality"] == "unverified_edges"
        assert row["error_wh"] == -10 and row["n"] == 7


@pytest.mark.parametrize("kind", ["internal_gap", "low_coverage", "implausible_channel", "production_collapse"])
async def test_operating_window_rejects_bad_dc_evidence(site, kind):
    if kind == "internal_gap":
        site.samples = {k: [_row(i) for i in range(96, 204)] for k in site.samples}
        site.samples["sensor.m2"].pop(40)  # 8/9 hours still clear the numeric gate
    elif kind == "low_coverage":
        site.samples = {k: [_row(i) for i in range(120, 180)] for k in site.samples}
    elif kind == "implausible_channel":
        for row in site.samples["sensor.m1"][6:18]:
            row.update(min=1000, mean=1000, max=1000)
    else:
        for rows in site.samples.values():
            for row in rows:
                row.update(min=0, mean=0, max=0)
    await _review(site)
    row = _window(site)["by_date"][ISO]
    assert row["status"] == "excluded" and row["exclusion"] == kind
    assert "error_wh" not in row


@pytest.mark.parametrize(("observed", "expected", "accepted"), [(3, 4, True), (2, 2, False), (5, 7, False)])
async def test_joint_coverage_has_its_own_minimum(site, monkeypatch, observed, expected, accepted):
    # Both modules clear the geometric daylight gate. A longer forecast
    # can still leave the *common* production window too small.
    daylight = {(START + timedelta(hours=h)).isoformat() for h in range(10, 10 + observed)}
    for module in (_actuals, _nightly_measurements):
        monkeypatch.setattr(module, "_daylight_hour_keys_in_local_day", lambda *_: daylight)
    raw = site._store.get_issued(ISO)
    curve = {(START + timedelta(hours=h)).isoformat(): 210.0 if 10 <= h < 10 + expected else 0.0
             for h in range(24)}
    raw.update(corrected_hourly_wh=curve, raw_hourly_wh=curve)
    site.samples = {k: [_row(i) for i in range(120, 120 + observed * 12)] for k in site.samples}
    await _review(site)
    assert _dc_review.summary(site)["n"] == observed
    row = _window(site)["by_date"][ISO]
    assert (row["status"] == "scored") is accepted
    if not accepted:
        assert row["exclusion"] == "low_coverage"


async def test_unverified_archive_reports_reason_without_storing_a_review(site):
    site._store.get_issued(ISO).pop("dc_source")
    await site._async_nightly_job(site.clock)
    assert site._store.has_verified_power(ISO) and not site._store.dc_reviews()
    assert _dc_review.exclusions(site).get(ISO) == "unverified_binding"
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": "unverified_binding"}
    site._scoreboard_enabled = False
    assert "dc_operating_window" not in site._scoreboard_summary() and not _dc_review.exclusions(site)


@pytest.mark.parametrize(("key", "changed", "reason"), [
    ("dc_source", "other", "meter_binding_changed"),
    ("issue_time_zone", "Europe/Berlin", "time_zone_changed"),
    ("computed_at", START.replace(hour=7).isoformat(), "late"),
    ("weather_day_complete", False, "missing_weather_evidence"),
])
async def test_retained_window_rechecks_source_and_publication(site, key, changed, reason):
    await _review(site)
    site._store.get_issued(ISO)[key] = changed
    window = _window(site)
    assert window["days"] == 0 and window["by_date"][ISO]["exclusion"] == reason


async def test_strict_late_veto_precedes_a_missing_review(site):
    # The strict nightly chronology guard may stop the review before it starts.
    stamp = START.replace(hour=7).isoformat()
    site._store.get_issued(ISO)["computed_at"] = stamp
    site._store.record_late_issued(ISO, stamp)
    assert not site._store.dc_reviews()
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": "late"}


@pytest.mark.parametrize("hour", [7, 11])
async def test_replaced_curve_cannot_reuse_old_paired_sums_or_coverage(site, hour):
    await _review(site)
    key = START.replace(hour=hour).isoformat()
    site._store.get_issued(ISO)["corrected_hourly_wh"][key] += 10
    row = _window(site)["by_date"][ISO]
    assert row == {"status": "excluded", "exclusion": "invalid_forecast_curve"}


@pytest.mark.parametrize("legacy", [False, True])
async def test_removing_forecast_only_edge_withdraws_retained_coverage(site, legacy):
    await _review(site)
    if legacy:
        saved = site._store.dc_reviews()[ISO]
        saved["report"].pop("positive_meter_hours", None)
        saved["checksum"] = digest(saved["report"])
    assert _window(site)["by_date"][ISO]["expected"] == 9
    # 16:00 is after geometric daylight and has only three measured intervals.
    # Its forecast is the only reason it belongs to the original denominator.
    site._store.get_issued(ISO)["corrected_hourly_wh"][START.replace(hour=16).isoformat()] = 0
    assert (await _dc_review.historical(site, DAY))["expected"] == 8
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": "invalid_forecast_curve"}


async def test_measurement_only_edge_needs_retained_proof(site):
    # At 16:00 only the first port measures a complete positive hour. It
    # establishes production, but cannot supply a matched two-port actual.
    site.samples["sensor.m1"].extend(_row(i) for i in range(195, 204))
    site._store.get_issued(ISO)["corrected_hourly_wh"][START.replace(hour=16).isoformat()] = 0
    await _review(site)
    assert _window(site)["by_date"][ISO]["expected"] == 9
    saved = site._store.dc_reviews()[ISO]
    saved["report"].pop("positive_meter_hours", None)
    saved["checksum"] = digest(saved["report"])
    assert _window(site)["days"] == 0  # an old summary cannot prove positivity


@pytest.mark.parametrize(("damage", "reason"), [
    ("missing", "missing_forecast_curve"), ("collapse", "production_collapse"),
])
async def test_retained_window_needs_the_same_raw_reference_as_a_fresh_review(site, damage, reason):
    await _review(site)
    assert _window(site)["days"] == 1
    raw = site._store.get_issued(ISO)
    raw["raw_hourly_wh"] = {} if damage == "missing" else dict.fromkeys(raw["raw_hourly_wh"], 2000)
    assert (await _dc_review.historical(site, DAY))["status"] == reason
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": reason}


@pytest.mark.parametrize("layer", ["raw_wh", "corrected_wh"])
@pytest.mark.parametrize("retained", [False, True])
async def test_partial_site_rejects_offsetting_negative_module_forecasts(site, layer, retained):
    raw = site._store.get_issued(ISO)
    third = {hour: wh / 3 for hour, wh in raw["corrected_hourly_wh"].items()}
    raw["per_plane"] = {m: {"raw_wh": dict(third), "corrected_wh": dict(third)}
                        for m in ("M1", "M2", "M3")}
    if retained:
        await _review(site)
        assert _window(site)["by_date"][ISO]["forecast_paired_wh"] == 980
    key = START.replace(hour=12).isoformat()
    # M3 is unmetered. Both the metered sum and the site total stay intact.
    raw["per_plane"]["M1"][layer][key] = -10
    raw["per_plane"]["M2"][layer][key] = 150
    if not retained:
        await _review(site)
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": "invalid_forecast_curve"}


@pytest.mark.parametrize(("legacy", "minute", "exclusion"), [
    (False, 30, None), (False, 40, "late"), (True, 30, None), (True, 40, "unverified"),
])
async def test_retained_timing_includes_positive_partial_hour_after_reload(site, legacy, minute, exclusion):
    site._site = replace(site._site, longitude=30.0)
    curve = {START.replace(hour=h).isoformat(): 210.0 if 6 <= h <= 14 else 0.0 for h in range(24)}
    site._store.get_issued(ISO).update(raw_hourly_wh=curve, corrected_hourly_wh=curve)
    site.samples = {k: [_row(i) for i in range(66, 180)] for k in site.samples}
    await _review(site)
    row = _window(site)["by_date"][ISO]
    assert row["status"] == "scored" and row["n"] == row["expected"] == 9
    if legacy:
        saved = site._store.dc_reviews()[ISO]
        saved["report"].pop("first_positive_interval", None)
        saved["report"].pop("positive_meter_hours", None)
        saved["checksum"] = digest(saved["report"])
    site._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(site._store._data)))
    await site._store.async_load()
    site._store.get_issued(ISO)["computed_at"] = START.replace(hour=5, minute=minute).isoformat()
    # The first full production hour starts at 06:00, but 05:30 already
    # carried power. A legacy report knows only when statistics started.
    fresh = await _dc_review.historical(site, DAY)
    assert fresh["status"] == ("available" if minute == 30 else "late")
    if exclusion:
        assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": exclusion}
    else:
        assert _window(site)["by_date"][ISO] == row


async def test_legacy_timing_remains_bound_to_original_issue(site):
    # A legacy review can prove its original time despite earlier *zero*
    # intervals. It cannot confer that proof on a replacement publication.
    site.samples = {k: [dict(_row(i), min=0, mean=0, max=0) for i in range(1, 102)] + rows
                    for k, rows in site.samples.items()}
    raw = site._store.get_issued(ISO)
    raw["issued_at"] = START.replace(hour=1).isoformat()
    await _review(site)
    saved = site._store.dc_reviews()[ISO]
    saved["report"].pop("first_positive_interval", None)
    saved["report"].pop("positive_meter_hours", None)
    saved["checksum"] = digest(saved["report"])
    assert _window(site)["days"] == 1
    raw["issued_at"] = START.replace(hour=2).isoformat()
    assert _window(site)["days"] == 0


@pytest.mark.parametrize("stamp", [None, 42, "bad", "2025-12-20T05:30:00+00:00", "2025-12-21T05:31:00+00:00"])
async def test_corrupt_first_positive_interval_cannot_authorize_timing(site, stamp):
    await _review(site)
    saved = site._store.dc_reviews()[ISO]
    saved["report"]["first_positive_interval"] = stamp
    saved["checksum"] = digest(saved["report"])
    assert _window(site)["by_date"][ISO] == {"status": "excluded", "exclusion": "unverified"}
