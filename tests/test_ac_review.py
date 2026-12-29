"""Independent measurements of the same AC day must not change its learned state."""

import json
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _ac_review, _dc_edges, _services
from custom_components.balcony_solar_forecast._site_validation import (
    SiteValidationError,
    validate_site,
)
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core.ac_comparison import inverter_binding
from custom_components.balcony_solar_forecast.core.config_changes import site_changes
from custom_components.balcony_solar_forecast.core.provenance import (
    dc_bindings_digest,
    digest,
)
from custom_components.balcony_solar_forecast.core.types import (
    AcDayScore,
    InverterCalState,
    InverterGroup,
    WeatherSeries,
    WeatherSlot,
)
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics, power_metadata
from tests.helpers.score_evidence import _row, make_ac_score_day
from tests.helpers.setup_flow import make_setup_flow

DAY = date(2026, 9, 8)
ISO = DAY.isoformat()
START = datetime(2026, 9, 8, tzinfo=UTC)
NOON = (START + timedelta(hours=12)).isoformat()
GROUPS = (
    InverterGroup("East", ("M1",), 400.0, ac_actual_entity="sensor.east"),
    InverterGroup("West", ("M2",), 400.0, ac_actual_entity="sensor.west"),
)


def _bind(c):
    raw = c._store.get_issued(ISO)
    raw.update(
        issue_time_zone="UTC", inverter_ac_source=inverter_binding("e1", c._site),
        dc_source=dc_bindings_digest("e1", c._site), provenance={"config_sha256": digest(c._config_fingerprint())},
    )
    return raw


@pytest.fixture
def ac_site(monkeypatch):
    c, _, _ = make_ac_score_day(monkeypatch, DAY, 24, "UTC")
    c._site = replace(c._site, groups=GROUPS)
    _bind(c)
    # Two hours of 300 W DC, 286 W across both inverters, 282 W at the meter.
    c.samples = {
        entity: [_row(START + timedelta(minutes=i*5), power if 144 <= i < 168 else 0)
                 for i in (range(288) if entity == "sensor.ac" else range(144, 168))]
        for entity, power in (("sensor.m1", 100), ("sensor.m2", 200), ("sensor.east", 96),
                              ("sensor.west", 190), ("sensor.ac", -282))
    }
    c.reads = []

    def read(_hass, start, end, ids, period, units, fields):
        c.reads.append((start, end, ids, period, units, fields))
        return c.samples

    _patch_day_statistics(monkeypatch, read)
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(return_value={
        "M1": {"status": "sleep_consistent"}, "M2": {"status": "edges_unverified"},
    }))
    return c


async def test_guided_inverter_sensor_checks_units_collisions_and_can_be_removed(monkeypatch):
    state = SimpleNamespace(attributes={"unit_of_measurement": "kWh"})
    flow, writes = make_setup_flow(monkeypatch, {"sensor.energy": state})
    await flow.async_step_guided({"name": "PV", "latitude": 51, "longitude": 8, "ac_actual_entity": "sensor.ac"})
    form = await flow.async_step_guided_panel({
        "name": "M", "wp": 400, "azimuth_deg": 180, "tilt_deg": 60, "actual_entity": "sensor.dc",
    })
    assert "ac_actual_entity" in form["data_schema"].schema
    payload = {"name": "WR", "ac_limit_w": 400, "inverter_efficiency": .96}
    for source, problem in (("sensor.energy", "invalid_power_source"), ("sensor.dc", "measurement_role_collision"),
                            ("sensor.ac", "measurement_role_collision"), ("switch.wr", "invalid_sensor_id")):
        error = await flow.async_step_guided_group({**payload, "ac_actual_entity": source})
        assert error["errors"] == {"base": problem} and not writes
    review = await flow.async_step_guided_group({**payload, "ac_actual_entity": " SENSOR.WR "})
    assert "sensor.wr" in review["description_placeholders"]["groups"]
    await flow.async_step_guided_review({"action": "edit_group"})
    edit = await flow.async_step_guided_choose({"name": "WR"})
    field = next(x for x in edit["data_schema"].schema if x.schema == "ac_actual_entity")
    assert field.description["suggested_value"] == "sensor.wr"
    await flow.async_step_guided_group(payload)
    await flow.async_step_guided_review({"action": "create"})
    assert "ac_actual_entity" not in writes[0]["data"]["site"]["groups"][0]


def test_group_sensors_are_exclusive_and_leave_learning_and_comparison_identity_unchanged():
    c = _make_coordinator()
    bare = replace(c._site, groups=tuple(replace(g, ac_actual_entity=None) for g in GROUPS))
    c._site = bare
    before = c._calculation_provenance(None)
    old = bare.to_dict()
    assert old["groups"][0] == {"name": "East", "plane_names": ["M1"], "ac_limit_w": 400}
    c._site = validate_site(replace(bare, groups=GROUPS).to_dict())
    assert c._site.groups == GROUPS
    assert c._calculation_provenance(None) == before
    assert site_changes(bare, c._site) == {"model_changed": False, "modules": {}, "site_fields": ["groups"]}
    duplicate = c._site.to_dict()
    duplicate["groups"][1]["ac_actual_entity"] = " Sensor.EAST "
    with pytest.raises(SiteValidationError) as error:
        validate_site(duplicate)
    assert error.value.code == "measurement_role_collision"
    assert error.value.path == "site.groups[1].ac_actual_entity"


async def test_archive_uses_inverter_sources_at_publication_without_changing_the_forecast(ac_site):
    c = ac_site
    c._store.issued.clear()
    weather = WeatherSeries(tuple(WeatherSlot(START + timedelta(minutes=15*i), 240, 150, 100, 15) for i in range(96)))
    c._cached_weather = lambda: weather
    first = await c._compute(weather, START)
    c._site = replace(c._site, groups=tuple(replace(g, ac_actual_entity=None) for g in GROUPS))
    second = await c._compute(weather, START)
    assert first.result == second.result
    c._generation = first
    c.data = c._build_data(first.result, first.result.hourly_wh, START, "fresh", timedelta(), generation=first)
    c.data["issued_at"] = START.isoformat()
    await c._snapshot_issued(DAY)
    raw = c._store.get_issued(ISO)
    assert raw["inverter_ac_source"] == inverter_binding("e1", first.site)
    assert "sensor.east" not in json.dumps(raw)
    c._store.issued.clear()
    c._generation = second
    c.data = c._build_data(second.result, second.result.hourly_wh, START, "fresh", timedelta(), generation=second)
    await c._snapshot_issued(DAY)
    assert "inverter_ac_source" not in c._store.get_issued(ISO)


async def test_review_action_separates_signed_daily_score_matched_paths_and_recorded_training(ac_site):
    c = ac_site
    old = AcDayScore(c._ac_comparison_source(), 535, 150)
    c._scoreboard_state = replace(c._scoreboard_state, ac_days={ISO: old})
    c._store.record_inverter_training(ISO, InverterCalState(eta=.94, n=1, source=c._inverter_cal_source()))
    c._store.set_learning_health({"eta_source": c._inverter_cal_source(), "eta_oob_last_day": ISO})
    hass = SimpleNamespace(data={DOMAIN: {"e1": c}})
    before = deepcopy(vars(c._store))
    result = await _services._handle_review_ac_day(hass, SimpleNamespace(data={"date": ISO}))
    report = result["result"]
    assert c.reads == [(START, START + timedelta(days=1), set(c.samples), "5minute", {"power": "W"},
                        {"min", "mean", "max"})]
    assert vars(c._store) == before and c._scoreboard_state.ac_days == {ISO: old}
    assert "sensor." not in json.dumps(report, allow_nan=False)
    assert report["status"] == "complete" and report["meter"]["intervals"] == 288
    assert report["hourly"][NOON] == {"forecast_wh": 150, "measured_wh": 282}
    assert report["forecast_minus_measured_wh"] == 150 - 564
    assert report["stored_score"] == {"status": "recorded", "measured_wh": 535, "forecast_wh": 150}
    calibration = report["calibration"]
    assert calibration["recorded"] == "trained" and calibration["recorded_median"] == "out_of_band"
    assert calibration["pair_check"]["eligible_hours"] == 2
    assert calibration["pair_check"]["ratios"][NOON] == .94
    assert calibration["pair_check"]["excluded"] == {"missing_dc_hour": 22}
    inverters = report["inverters"]
    assert inverters["dark_intervals"] > 0
    pair = inverters["paths"]["with_dc"]
    assert pair["paired_intervals"] == 24 and pair["inverter_ac_wh"] == 572
    assert pair["dc_wh"] == 600 and pair["site_ac_wh"] == 564 and pair["site_minus_inverter_wh"] == -8
    assert pair["inverter_ac_per_dc"] == pytest.approx(.953333) and pair["site_ac_per_dc"] == .94
    assert pair["expected_intervals"] + inverters["dark_intervals"] == 288
    assert pair["excluded"] == {"unobserved_edge": pair["expected_intervals"] - 24}
    assert inverters["groups"]["East"]["inverter_ac_per_dc"] == .96
    assert inverters["groups"]["West"]["inverter_ac_per_dc"] == .95
    assert inverters["groups"]["East"]["dc"]["M1"]["edge_status"] == "sleep_consistent"
    assert inverters["groups"]["West"]["dc"]["M2"]["edge_status"] == "edges_unverified"


async def test_gaps_duplicates_extrema_and_overrated_dc_only_remove_matching_intervals(ac_site):
    c = ac_site
    c.samples["sensor.m2"][1]["max"] = 600
    c.samples["sensor.west"].append(c.samples["sensor.west"][2])
    c.samples["sensor.east"].pop(3)
    c.samples["sensor.ac"][148]["mean"] = float("nan")
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "incomplete_measurement" and report["missing_hours"] == [NOON]
    assert report["hourly"][NOON]["measured_wh"] is None and "measured_wh" not in report
    paths = report["inverters"]["paths"]
    assert paths["paired_intervals"] == 21
    pair = paths["with_dc"]
    assert pair["paired_intervals"] == 20
    assert pair["excluded"]["invalid_interval"] == 3 and pair["excluded"]["internal_gap"] == 1
    assert pair["dc_wh"] == 500 and pair["site_ac_wh"] == 470
    assert report["inverters"]["groups"]["East"]["paired_intervals"] == 23
    assert report["inverters"]["groups"]["West"]["paired_intervals"] == 22
    assert report["calibration"]["pair_check"]["eligible_hours"] == 1
    c.samples["sensor.east"] = [_row(START + timedelta(hours=12, minutes=i*5), 1e308) for i in range(24)]
    damaged = await _ac_review.historical(c, DAY)
    assert damaged["inverters"]["groups"]["East"]["status"] == "invalid_energy_total"
    assert damaged["status"] == "incomplete_measurement"
    json.dumps(damaged, allow_nan=False)


@pytest.mark.parametrize(("key", "value", "status"), [
    ("corrected_ac_hourly_wh", None, "missing_ac_curve"),
    ("corrected_ac_hourly_wh", {NOON: 0.0}, "invalid_ac_curve"),
    ("weather_day_complete", False, "missing_weather_evidence"),
    ("issued_at", (START + timedelta(hours=14)).isoformat(), "late"),
    ("issued_at", "invalid", "unverified"),
    ("issue_time_zone", "Europe/Berlin", "time_zone_changed"),
    ("ac_meter_source", "other", "ac_source_changed"),
    ("ac_meter_source", None, "unverified_ac_binding"),
])
async def test_unverified_archive_never_falls_back_to_current_eta(ac_site, key, value, status):
    c = ac_site
    c._store.get_issued(ISO)[key] = value
    c._effective_inverter_eta = lambda: pytest.fail("A current eta cannot repair an archive")
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == status and "forecast_wh" not in report
    if key == "ac_meter_source":
        assert "sensor.ac" not in c.reads[0][2]
        assert report["inverters"]["paths"]["status"] == status
    elif key == "issue_time_zone":
        assert not c.reads


@pytest.mark.parametrize(("key", "value", "status"), [
    ("inverter_ac_source", None, "unverified_inverter_binding"),
    ("inverter_ac_source", "other", "inverter_source_changed"),
    ("dc_source", "other", "dc_source_changed"),
    ("dc_source", None, "unverified_dc_binding"),
    ("provenance", None, "unverified_config"),
    ("provenance", {"config_sha256": "other"}, "config_changed"),
])
async def test_changed_optional_sources_cannot_invalidate_unchanged_site_meter(ac_site, key, value, status):
    c = ac_site
    c._store.get_issued(ISO)[key] = value
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "complete"
    if key == "inverter_ac_source":
        assert report["inverters"]["status"] == status and "sensor.east" not in c.reads[0][2]
    else:
        assert report["inverters"]["paths"]["with_dc"]["status"] == status
        assert report["calibration"]["pair_check"]["status"] == status and "sensor.m1" not in c.reads[0][2]


async def test_partial_or_ambiguous_inverter_sets_never_stand_in_for_all_outputs(ac_site):
    c = ac_site
    c._site = replace(c._site, groups=(GROUPS[0], replace(GROUPS[1], ac_actual_entity=None)))
    _bind(c)
    report = await _ac_review.historical(c, DAY)
    assert report["inverters"]["groups"]["East"]["inverter_ac_per_dc"] == .96
    assert report["inverters"]["groups"]["West"]["status"] == "not_configured"
    assert report["inverters"]["paths"] == {"status": "incomplete_inverter_coverage"}
    c._site = replace(c._site, groups=(replace(GROUPS[0], ac_actual_entity="sensor.m1"), GROUPS[1]))
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "complete" and report["inverters"] == {"status": "invalid_group_bindings"}
    c._site = replace(c._site, groups=())
    _bind(c)
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "complete" and report["inverters"] == {"status": "not_configured"}
    assert report["calibration"]["pair_check"]["eligible_hours"] == 2


@pytest.mark.parametrize("role", ["sensor.ac", "sensor.east"])
async def test_sustained_dark_ac_quarantines_only_affected_measurement_path(ac_site, role):
    c = ac_site
    night = [_row(START + timedelta(minutes=i*5), -15 if role == "sensor.ac" else 15) for i in range(3)]
    c.samples[role][:3 if role == "sensor.ac" else 0] = night
    report = await _ac_review.historical(c, DAY)
    if role == "sensor.ac":
        assert report["status"] == "unexpected_dark_ac"
        assert report["calibration"]["pair_check"]["status"] == "unexpected_dark_ac"
        assert report["inverters"]["groups"]["West"]["paired_intervals"] == 24
    else:
        assert report["status"] == "complete"
        assert report["inverters"]["paths"]["reasons"] == ["unexpected_dark_ac"]
        assert report["calibration"]["pair_check"]["eligible_hours"] == 2


async def test_invalid_units_and_expired_statistics_are_explicit_and_never_zeros(ac_site, monkeypatch):
    from homeassistant.components.recorder import statistics

    def metadata(hass, *, statistic_ids):
        meta = power_metadata(hass, statistic_ids=statistic_ids)
        meta["sensor.east"][1]["unit_of_measurement"] = "kWh"
        return meta

    monkeypatch.setattr(statistics, "get_metadata", metadata)
    c = ac_site
    c.samples.pop("sensor.m2")
    c.samples.pop("sensor.ac")
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "missing_statistics" and "measured_wh" not in report
    assert report["inverters"]["groups"]["East"]["reasons"] == ["not_power"]
    assert report["inverters"]["groups"]["West"]["reasons"] == ["missing_statistics"]
    assert "sensor.east" not in c.reads[0][2]


async def test_eta_screen_explains_each_hour_without_claiming_historical_rejection(ac_site):
    c = ac_site
    for entity, power in (("sensor.m1", 35), ("sensor.m2", 50)):
        c.samples[entity][:12] = [_row(START + timedelta(hours=12, minutes=i*5), power) for i in range(12)]
    c.samples["sensor.ac"][156:168] = [_row(START + timedelta(hours=13, minutes=i*5), -120) for i in range(12)]
    first = (await _ac_review.historical(c, DAY))["calibration"]
    assert first["recorded"] == "unverified"
    assert first["pair_check"]["excluded"] == {"low_dc_load": 1, "out_of_band": 1, "missing_dc_hour": 22}
    c._site = replace(c._site, groups=(GROUPS[0], replace(GROUPS[1], ac_limit_w=200)))
    _bind(c)
    second = (await _ac_review.historical(c, DAY))["calibration"]["pair_check"]
    assert second["excluded"] == {"low_dc_load": 1, "near_clipping": 1, "missing_dc_hour": 22}
    assert second["eligible_hours"] == 0 and second["ratios"] == {}


@pytest.mark.parametrize(("day", "hours"), [(date(2025, 3, 30), 23), (date(2025, 10, 26), 25)])
async def test_dst_uses_both_local_midnights_and_no_group_sensor_is_required(monkeypatch, day, hours):
    c, start, _ = make_ac_score_day(monkeypatch, day, hours)
    samples = [_row(start + timedelta(minutes=i*5), -50 if i // 12 == 12 else 0) for i in range(hours*12)]
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.ac": samples})
    report = await _ac_review.historical(c, day)
    assert report["status"] == "complete" and report["meter"]["complete_hours"] == hours
    assert len(report["hourly"]) == hours and report["forecast_minus_measured_wh"] == 100
    assert report["calibration"]["pair_check"]["status"] == "unverified_dc_binding"


async def test_invalid_dates_and_concurrent_changes_never_publish_stale_evidence(ac_site, monkeypatch):
    c = ac_site
    hass = SimpleNamespace(data={DOMAIN: {"e1": c}})
    for value in ("2026-W01-1", "invalid"):
        with pytest.raises(ServiceValidationError):
            await _services._handle_review_ac_day(hass, SimpleNamespace(data={"date": value}))
    assert (await _ac_review.historical(c, dt_util.now().date()))["status"] == "day_not_closed"
    assert (await _ac_review.historical(c, DAY - timedelta(days=1)))["status"] == "missing_issue"

    async def concurrent_reconfigure(*_):
        assert c._operations.lock.locked()
        c._site = replace(c._site, ac_actual_entity="sensor.other")
        return {}

    monkeypatch.setattr(_dc_edges, "async_edge_evidence", concurrent_reconfigure)
    call = SimpleNamespace(data={"date": ISO})
    assert await _services._handle_review_ac_day(hass, call) == {"result": {"status": "context_changed"}}
    monkeypatch.setattr(_ac_review, "historical", AsyncMock(side_effect=RuntimeError("private")))
    with pytest.raises(HomeAssistantError, match="Could not verify the AC") as error:
        await _services._handle_review_ac_day(hass, call)
    assert "private" not in str(error.value)


async def test_missing_site_meter_and_unmetered_ports_do_not_invent_denominators(ac_site):
    c = ac_site
    c._site = replace(c._site, ac_actual_entity=None, ac_actual_invert=False,
                      planes=(c._site.planes[0], replace(c._site.planes[1], actual_entity=None)))
    _bind(c).pop("ac_meter_source")
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "no_site_meter"
    assert report["inverters"]["groups"]["East"]["dc_wh"] == 200
    assert report["inverters"]["groups"]["West"]["status"] == "missing_dc_binding"
    assert report["inverters"]["paths"] == {"status": "no_site_meter"}
    assert c.reads[0][2] == {"sensor.east", "sensor.west", "sensor.m1"}
    c._site = replace(c._site, groups=())
    _bind(c)
    assert (await _ac_review.historical(c, DAY))["status"] == "no_site_meter"
    assert len(c.reads) == 1


async def test_same_signed_preissue_noise_and_total_checks_apply_with_paused_scoreboard(ac_site):
    c = ac_site
    c._scoreboard_enabled = False
    c._store.get_issued(ISO)["issued_at"] = (START + timedelta(hours=1)).isoformat()
    for watts, expected in ((-3, "complete"), (-4, "preissue_production"), (600, "invalid_ac_total")):
        c.samples["sensor.ac"][:12] = [_row(START + timedelta(minutes=i*5), watts) for i in range(12)]
        report = await _ac_review.historical(c, DAY)
        assert not report["scoreboard_enabled"] and report["status"] == expected
        if expected == "complete":
            assert report["measured_wh"] == 567
        else:
            assert "measured_wh" not in report
    assert not c._scoreboard_state.ac_days


async def test_fractional_day_and_prior_publication_veto_block_daily_comparison(ac_site, monkeypatch):
    c = ac_site
    c._store.record_late_issued(ISO, START.isoformat())
    c._scoreboard_state = replace(c._scoreboard_state, ac_days={ISO: AcDayScore(c._ac_comparison_source(), 535, 150)})
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == report["stored_score"]["status"] == "late"
    fractional, _, _ = make_ac_score_day(monkeypatch, DAY, 24, "Asia/Kolkata")
    assert await _ac_review.historical(fractional, DAY) == {"status": "fractional_boundary"}


async def test_zero_dc_and_unknown_sleep_never_create_a_conversion_factor(ac_site, monkeypatch):
    c = ac_site
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(side_effect=RuntimeError))
    c.samples["sensor.m1"] = [_row(START + timedelta(hours=12, minutes=i*5), 0) for i in range(24)]
    c.samples["sensor.west"] = [_row(START + timedelta(hours=15, minutes=i*5), 120) for i in range(24)]
    report = await _ac_review.historical(c, DAY)
    groups = report["inverters"]["groups"]
    assert groups["East"]["dc_wh"] == 0 and groups["East"]["inverter_ac_per_dc"] is None
    assert groups["East"]["dc"]["M1"]["edge_status"] == "unverified"
    assert groups["West"]["status"] == "no_common_intervals"
    assert report["inverters"]["paths"]["status"] == "no_common_intervals"


@pytest.mark.parametrize("third_source", [None, "sensor.m3"])
async def test_removing_an_ungrouped_module_cannot_retroactively_complete_the_ac_balance(ac_site, third_source):
    c = ac_site
    original = c._site
    third = replace(original.planes[0], name="M3", actual_entity=third_source)
    c._site = replace(original, planes=(*original.planes, third))
    _bind(c)
    initial = await _ac_review.historical(c, DAY)
    assert initial["inverters"]["paths"] == {"status": "incomplete_inverter_coverage"}
    c._site = original
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == "complete"
    assert report["inverters"] == {"status": "inverter_source_changed"}
    assert "sensor.east" not in c.reads[-1][2]


@pytest.mark.parametrize("status", ["missing_issue", "unverified_ac_binding", "ac_source_changed"])
async def test_retained_eta_and_score_have_their_own_source_evidence_without_a_bound_issue(ac_site, status):
    c = ac_site
    if status == "missing_issue":
        c._store.issued.clear()
    else:
        c._store.get_issued(ISO)["ac_meter_source"] = None if status == "unverified_ac_binding" else "other"
    c._store.record_hourly_actuals(ISO, {"M1": {NOON: 100}, "M2": {NOON: 200}})
    await c._train_inverter_cal(DAY)
    assert c._store.is_inverter_day_trained(ISO) and c._store.get_inverter_cal_state().n == 1
    old = AcDayScore(c._ac_comparison_source(), 535, 150)
    c._scoreboard_state = replace(c._scoreboard_state, ac_days={ISO: old})
    c.reads.clear()
    before = deepcopy(vars(c._store))
    report = await _ac_review.historical(c, DAY)
    assert report["status"] == status and "forecast_wh" not in report and "hourly" not in report
    assert report.get("calibration", {}).get("recorded") == "trained"
    assert report["calibration"]["pair_check"] == {"status": status}
    assert report["stored_score"] == {"status": "recorded", "measured_wh": 535, "forecast_wh": 150}
    assert all("sensor.ac" not in read[2] for read in c.reads)
    if status == "missing_issue":
        assert not c.reads
    c._site = replace(c._site, ac_actual_invert=False)
    changed = await _ac_review.historical(c, DAY)
    assert changed["stored_score"] == {"status": "ac_source_changed"}
    assert changed["calibration"]["recorded"] == "unverified"
    assert vars(c._store) == before
