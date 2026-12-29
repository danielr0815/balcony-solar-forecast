"""Verify the independently metered shadow day and its publication safeguards."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("homeassistant")

from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _actuals,
    _dc_counters,
    _nightly,
    _shadow_trial,
)
from custom_components.balcony_solar_forecast.core.types import (
    IssuedSnapshot,
    PlaneHourlyModeled,
)
from tests.helpers.coordinator import _make_coordinator

DAY = date(2026, 12, 14)
START = datetime(2026, 12, 14, tzinfo=UTC)
ISO = DAY.isoformat()
BOUNDS = tuple(START + timedelta(days=i) for i in (-1, 0, 1, 2))
HOUR = START.replace(hour=12).isoformat()
ATTRS = {"state_class": "total_increasing", "unit_of_measurement": "Wh", "device_class": "energy"}


def _state(entity, at, value, attrs=ATTRS):
    return SimpleNamespace(entity_id=entity, last_updated=at, state=str(value), attributes=attrs)


def _events(binding, amount=90, bounds=BOUNDS):
    before, start, end, _ = bounds
    previous = before + timedelta(hours=15)
    zero = start + timedelta(hours=8)
    above_zero = start + timedelta(hours=9)
    last = start + timedelta(hours=15)
    next_wake = end + timedelta(hours=8)
    return {
        binding.daily: [_state(binding.daily, zero, 0), _state(binding.daily, above_zero, 1),
                        _state(binding.daily, last, amount),
                        _state(binding.daily, last + timedelta(minutes=10), "unavailable"),
                        _state(binding.daily, next_wake, 0)],
        binding.total: [_state(binding.total, previous, 1500),
                        _state(binding.total, zero, 1500),
                        _state(binding.total, above_zero, 1501),
                        _state(binding.total, last, 1500 + amount),
                        _state(binding.total, last + timedelta(minutes=10), "unavailable"),
                        _state(binding.total, next_wake, 1500 + amount)],
    }


@pytest.mark.parametrize("reason", [
    "midday_reset", "missing_following_wake", "lifetime_disagrees", "missing_preceding_day",
    "reported_kwh", "timestamp_unsorted", "outage_between_increments", "stale_source",
])
def test_counter_measurement_fails_closed(reason):
    binding = _dc_counters.CounterBinding("daily", "total", "source", BOUNDS[0])
    history = _events(binding)
    if reason == "midday_reset":
        history["daily"].insert(2, _state("daily", START.replace(hour=10), 0))
    elif reason == "missing_following_wake":
        history["total"].pop()
    elif reason == "lifetime_disagrees":
        history["total"][-1].state = "1591"
    elif reason == "missing_preceding_day":
        history["total"].pop(0)
    elif reason == "reported_kwh":
        history["daily"][2].attributes = {**ATTRS, "unit_of_measurement": "kWh"}
    elif reason == "timestamp_unsorted":
        history["daily"] = list(reversed(history["daily"]))
    elif reason == "outage_between_increments":
        history["daily"].insert(2, _state("daily", START.replace(hour=10), "unavailable"))
    elif reason == "stale_source":
        binding = replace(binding, valid_from=START)
    assert _dc_counters.measure(binding, history, BOUNDS, 2000) is None


def test_counter_uses_local_midnights_on_the_long_dst_day():
    zone = ZoneInfo("Europe/Berlin")
    start = datetime(2026, 10, 25, tzinfo=zone)
    bounds = tuple(start + timedelta(days=i) for i in (-1, 0, 1, 2))
    binding = _dc_counters.CounterBinding("daily", "total", "source", bounds[0])
    history = _events(binding, bounds=bounds)
    assert bounds[2].astimezone(UTC) - bounds[1].astimezone(UTC) == timedelta(hours=25)
    measured = _dc_counters.measure(binding, history, bounds, 2000)
    assert measured.wh == 90
    assert measured.first_increment_after.astimezone(zone).hour == 8
    assert measured.first_increment_by.astimezone(zone).hour == 9


@pytest.mark.parametrize("reason", [None, "one_counter", "new_energy", "prolonged"])
def test_only_the_shared_zero_energy_wake_gap_is_accepted(reason):
    binding = _dc_counters.CounterBinding("daily", "total", "source", BOUNDS[0])
    history = _events(binding)
    unavailable = START.replace(hour=8, minute=3, second=43)
    awake = START.replace(hour=8, minute=4, second=18)
    if reason == "prolonged":
        awake = START.replace(hour=8, minute=12)
    history["daily"][1:1] = [_state("daily", unavailable, "unavailable"), _state("daily", awake, 0)]
    if reason != "one_counter":
        history["total"][2:2] = [
            _state("total", unavailable, "unavailable"),
            _state("total", awake, 1501 if reason == "new_energy" else 1500),
        ]
    measured = _dc_counters.measure(binding, history, BOUNDS, 2000)
    if reason is None:
        assert measured is not None
        assert measured.wh == 90
        assert measured.first_increment_after == awake
    else:
        assert measured is None


def _registry_entry(sensor, field, unit, device_class, *, port=0, device="dev"):
    return SimpleNamespace(
        entity_id=sensor, unique_id=f"hoymiles_serial_pv_data[{port}].{field}",
        platform="hoymiles_wifi", device_id=device, config_entry_id="config", id=sensor,
        disabled=False, unit_of_measurement=unit, original_device_class=device_class,
        capabilities={"state_class": "total_increasing"}, created_at=BOUNDS[0], modified_at=BOUNDS[0],
    )


def test_bindings_follow_registry_serial_and_port_even_for_renamed_entities(monkeypatch):
    power, daily, total = "sensor.custom_power", "sensor.renamed_day", "sensor.renamed_total"
    entries = {
        power: _registry_entry(power, "power", "W", "power"),
        daily: _registry_entry(daily, "energy_daily", "Wh", "energy"),
        total: _registry_entry(total, "energy_total", "Wh", "energy"),
    }
    registry = SimpleNamespace(
        async_get=entries.get,
        async_get_entity_id=lambda domain, platform, unique: next(
            (entry.entity_id for entry in entries.values() if entry.unique_id == unique), None,
        ),
    )
    hass = SimpleNamespace(data={_dc_counters.er.DATA_REGISTRY: registry})
    monkeypatch.setattr(_dc_counters.er, "async_get", lambda hass: registry)
    bindings = _dc_counters.resolve_bindings(hass, {"M4": power})
    assert (bindings["M4"].daily, bindings["M4"].total) == (daily, total)
    entries[daily].modified_at = START
    refreshed = _dc_counters.resolve_bindings(hass, {"M4": power})
    assert refreshed["M4"].source == bindings["M4"].source
    assert refreshed["M4"].valid_from == START
    assert _dc_counters.resolve_bindings(hass, {"M4": power, "M8": power}) == {}
    entries[total].device_id = "other_device"
    assert _dc_counters.resolve_bindings(hass, {"M4": power}) == {}
    entries[total].device_id = "dev"
    entries[daily].unit_of_measurement = "kWh"
    assert _dc_counters.resolve_bindings(hass, {"M4": power}) == {}


@pytest.fixture
def trial_site(monkeypatch):
    c = _make_coordinator()
    original = c._site.planes[0]
    c._site = replace(c._site, planes=tuple(
        replace(original, name=m, actual_entity=f"sensor.power_{i}")
        for i, m in enumerate(("M4", "M8", "name_to_hide"))
    ))
    c._store.issued_dates = lambda: sorted(c._store.issued)
    hours = _nightly._local_day_hour_keys(DAY)
    stamp = START.replace(hour=1).isoformat()
    raw = IssuedSnapshot(
        issued_at=stamp, status="fresh", weather_day_complete=True,
        complete_weather_hours=tuple(sorted(hours)), per_plane_daily_wh={
            m: {"corrected": 100.0} for m in ("M4", "M8", "name_to_hide")
        },
        per_plane={m: PlaneHourlyModeled(corrected_wh={HOUR: 100.0}) for m in ("M4", "M8")},
    ).to_dict()
    bindings = {
        m: _dc_counters.CounterBinding(m + "_daily", m + "_total", m + "_proof", BOUNDS[0])
        for m in ("M4", "M8", "name_to_hide")
    }
    raw["shadow_trial"] = {
        "model": "m48-beam5-v1", "identity": _shadow_trial._identity(c), "computed_at": stamp,
        "forecast": {m: {h: 120.0 if h == HOUR else 0.0 for h in hours} for m in ("M4", "M8")},
        "counter_sources": {m: binding.source for m, binding in bindings.items()},
    }
    c._store.record_issued(ISO, raw)
    monkeypatch.setattr(_shadow_trial, "_counter_bindings", lambda coord: bindings)
    monkeypatch.setattr(dt_util, "utcnow", lambda: BOUNDS[2].replace(hour=9))
    return c, raw, bindings


async def test_counter_comparison_rates_both_forecasts_without_verified_power_hours(monkeypatch, trial_site):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import history

    coord, raw, bindings = trial_site
    in_executor = False
    calculate_counter = _dc_counters.measure
    calculate_power = _dc_counters.integrate_power

    async def executor(job):
        nonlocal in_executor
        in_executor = True
        try:
            return job()
        finally:
            in_executor = False

    def counter_history(_hass, start, end, **kwargs):
        assert in_executor
        assert (start, end) == (BOUNDS[0], BOUNDS[2].replace(hour=9))
        assert kwargs["include_start_time_state"] is False
        return {k: v for binding in bindings.values() for k, v in _events(binding).items()}

    def power_history(_hass, start, end, entities):
        assert in_executor
        assert (start, end) == (BOUNDS[1], BOUNDS[2])
        assert entities == {"sensor.power_0", "sensor.power_1", "sensor.power_2"}
        return {"sensor.power_0": [{"start": START.replace(hour=12).timestamp(), "mean": 60, "min": 55, "max": 65}]}

    def measure(*args):
        assert in_executor
        return calculate_counter(*args)

    def integrate(*args):
        assert in_executor
        return calculate_power(*args)

    monkeypatch.setattr(recorder, "get_instance", lambda _hass: SimpleNamespace(async_add_executor_job=executor))
    monkeypatch.setattr(history, "get_significant_states", counter_history)
    monkeypatch.setattr(_actuals, "power_statistics", power_history)
    monkeypatch.setattr(_dc_counters, "measure", measure)
    monkeypatch.setattr(_dc_counters, "integrate_power", integrate)
    assert not coord._store.has_verified_actuals(ISO)
    await _shadow_trial.assess_daily(coord, DAY)
    await _shadow_trial.assess_daily(coord, DAY)
    result = _shadow_trial.daily_summary(coord)
    assert result["basis"] == "hoymiles_firmware_ac_estimate"
    assert result["daily"]["M4"] == {
        "n": 1, "production_mae_wh": 4.72, "candidate_mae_wh": 23.664,
        "production_bias_wh": 4.72, "candidate_bias_wh": 23.664,
    }
    assert result["daily"]["M8"] == result["daily"]["M4"]
    modules = result["recent_days"][ISO]
    assert set(modules) == {"module_1", "module_2", "module_3"}
    assert modules["module_1"] == {
        "shadow_module": "M4", "production_dc_wh": 100.0, "candidate_dc_wh": 120.0,
        "counter_daily_wh": 90, "counter_total_delta_wh": 90, "counter_status": "verified",
        "integrated_dc_wh": 5.0, "integrated_samples": 1, "expected_5min_samples": 288,
    }
    assert modules["module_3"]["counter_daily_wh"] == 90
    assert modules["module_3"]["integrated_dc_wh"] is None
    archived = coord._store.get_issued(ISO)["shadow_trial"]
    assert archived["forecast"] == raw["shadow_trial"]["forecast"]
    assert set(archived["counter_evidence"]["M4"]) == {"source", "production_error_wh", "candidate_error_wh"}
    assert "evidence" not in archived  # The hourly comparison still has no label.
    bindings["M4"] = replace(bindings["M4"], source="different_registry_entry")
    changed = _shadow_trial.daily_summary(coord)
    assert changed["daily"]["M4"]["n"] == 0
    assert changed["daily"]["M8"]["n"] == 1
    assert changed["recent_days"] == {}


@pytest.mark.parametrize("read_power", [False, True])
async def test_counter_read_preserves_observations_without_power_statistics(monkeypatch, trial_site, read_power):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import history

    coord, _, bindings = trial_site

    async def executor(job):
        return job()

    calls = []

    def power_history(*args):
        calls.append(args)
        raise ValueError("statistics metadata query failed")

    histories = {k: v for binding in bindings.values() for k, v in _events(binding).items()}
    monkeypatch.setattr(recorder, "get_instance", lambda _: SimpleNamespace(async_add_executor_job=executor))
    monkeypatch.setattr(history, "get_significant_states", lambda *a, **kw: histories)
    monkeypatch.setattr(_actuals, "power_statistics", power_history)
    powers = _nightly.actual_meter_bindings(coord) if read_power else {}
    wp = {plane.name: plane.wp for plane in coord._site.planes}

    result = await _dc_counters.read(coord.hass, bindings, powers, wp, BOUNDS)

    assert len(calls) == int(read_power)
    assert {module: data.wh for module, data in result.observations.items()} == {module: 90 for module in bindings}
    assert result.integrated == {}
    assert result.power_error == ("recorder_error" if read_power else None)


async def test_counter_rejects_later_issue_and_does_not_restore_after_revision(monkeypatch, trial_site):
    coord, raw, bindings = trial_site
    histories = {k: v for binding in bindings.values() for k, v in _events(binding).items()}

    async def read(_hass, bindings, _powers, _wp, bounds):
        return _dc_counters.CounterRead({
            module: observation
            for module, binding in bindings.items()
            if (observation := _dc_counters.measure(binding, histories, bounds, 2000)) is not None
        }, {})

    monkeypatch.setattr(_dc_counters, "read", read)
    await _shadow_trial.assess_daily(coord, DAY)
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 1
    # Revised Recorder evidence proves actual production at 00:45, before
    # the 01:00 issue that originally passed the fixed cutoff.
    for key, events in histories.items():
        offset = int(key.endswith("_total"))
        events[offset].last_updated = START.replace(minute=40)
        events[offset + 1].last_updated = START.replace(minute=45)
    await _shadow_trial.assess_daily(coord, DAY)
    assert coord._store.get_issued(ISO)["shadow_trial"]["late"]
    histories.clear()
    await _shadow_trial.assess_daily(coord, DAY)
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 0
    assert raw["shadow_trial"]["forecast"] == coord._store.get_issued(ISO)["shadow_trial"]["forecast"]


async def test_counter_preserves_confirmed_score_when_a_reread_cannot_verify_it(monkeypatch, trial_site):
    coord, _, bindings = trial_site
    histories = {k: v for binding in bindings.values() for k, v in _events(binding).items()}

    async def read(_hass, bindings, _powers, _wp, bounds):
        return _dc_counters.CounterRead({
            module: observation
            for module, binding in bindings.items()
            if (observation := _dc_counters.measure(binding, histories, bounds, 2000)) is not None
        }, {})

    monkeypatch.setattr(_dc_counters, "read", read)
    await _shadow_trial.assess_daily(coord, DAY)
    original = deepcopy(coord._store.get_issued(ISO)["shadow_trial"]["counter_evidence"])
    m4, m8 = bindings["M4"], bindings.pop("M8")
    histories.clear()
    await _shadow_trial.assess_daily(coord, DAY)
    assert coord._store.get_issued(ISO)["shadow_trial"]["counter_evidence"] == original
    bindings["M8"] = m8
    histories.update(_events(m4, amount=95))
    await _shadow_trial.assess_daily(coord, DAY)
    updated = coord._store.get_issued(ISO)["shadow_trial"]["counter_evidence"]
    assert updated["M4"]["production_error_wh"] == pytest.approx(-0.28)
    assert updated["M8"] == original["M8"]


def test_daily_summary_rejects_noncanonical_dates_and_invalid_archived_candidate(trial_site):
    coord, raw, bindings = trial_site
    raw["shadow_trial"]["counter_evidence"] = {
        "M4": {"source": bindings["M4"].source, "production_error_wh": 5, "candidate_error_wh": -10},
    }
    coord._store.record_issued("20261214", deepcopy(raw))
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 1
    raw["shadow_trial"]["forecast"]["M4"][HOUR] = True
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 0


@pytest.mark.parametrize("winter_break", [False, True])
def test_weather_breakout_uses_explicit_stable_common_hours_and_survives_meter_expiry(trial_site, winter_break):
    coord, raw, _ = trial_site
    stamps = [START.replace(hour=h).isoformat() for h in (9, 10, 11, 12, 13, 14)]
    raw["cloud_class_by_hour"] = dict(zip(stamps, ["clear", "clear", "fog", "overcast", "fog", "mixed"], strict=True))
    raw["cell_transition_hours"] = [stamps[1]]
    if winter_break:
        # A change in GHI can split the regime without changing the fog cell.
        raw["cloud_class_by_hour"][stamps[1]] = "fog"
        raw["forecast_regime_by_hour"] = {stamps[1]: "changing", stamps[2]: "low_cloud"}
    curves = {"M4": {}, "M8": {}}
    for m in curves:
        for i, h in enumerate(stamps):
            raw["per_plane"][m]["corrected_wh"][h] = 100.0 if i < 5 else 0.0
            raw["shadow_trial"]["forecast"][m][h] = 120.0 if i < 5 else 0.0
            curves[m][h] = 90.0 if i < 5 else 0.0
    del curves["M8"][stamps[4]]  # The missing module never becomes a zero.
    measurements = {m: sum(curve.values()) for m, curve in curves.items()}
    for m in _nightly.actual_meter_bindings(coord).keys() - curves.keys():
        measurements[m] = 0.0
        curves[m] = {}
    coord._store.record_verified_actuals(ISO, measurements, curves, bindings=_nightly.actual_meter_bindings(coord))
    _shadow_trial.assess(coord, DAY)
    summary = _shadow_trial.summary(coord)
    assert summary["hourly"]["M4"]["n"] == summary["hourly"]["M8"]["n"] == 5
    report = summary["hourly_by_weather"]
    expected = {"n": 1, "production_mae_wh": 10.0, "candidate_mae_wh": 30.0}
    assert report["clear"]["M4"] == report["fog"]["M4"] == report["overcast"]["M8"] == expected
    assert report["mixed"]["M4"]["n"] == 0
    original = deepcopy(report)
    coord._store.hourly_actuals.clear()
    assert _shadow_trial.summary(coord)["hourly_by_weather"] == original
    coord._store.get_issued(ISO)["shadow_trial"]["weather_evidence"]["clear"]["M4"]["n"] = 99
    assert _shadow_trial.summary(coord)["hourly_by_weather"]["clear"]["M4"]["n"] == 0


async def test_unbound_counter_cannot_disqualify_archived_shadow_trial(monkeypatch, trial_site):
    coord, raw, bindings = trial_site
    bindings["M4"] = replace(bindings["M4"], source="replacement")

    async def read(*args):
        early = START + timedelta(minutes=10)
        return _dc_counters.CounterRead({"M4": _dc_counters.CounterDay(10, START, early)}, {})

    monkeypatch.setattr(_dc_counters, "read", read)
    await _shadow_trial.assess_daily(coord, DAY)
    assert not coord._store.get_issued(ISO)["shadow_trial"].get("late")


@pytest.mark.parametrize(("age", "replaced", "expected"), [
    (4, False, {"M4", "M8"}), (9, True, {"M8"}), (10, False, set()),
])
async def test_nightly_repairs_only_missing_bound_counter_scores(monkeypatch, trial_site, age, replaced, expected):
    coord, raw, bindings = trial_site
    coord.data = None
    if replaced:
        bindings["M4"] = replace(bindings["M4"], source="replacement")
    today = START + timedelta(days=age, hours=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: today)
    calls = []

    async def read(hass, selected, powers, wp, bounds):
        calls.append((set(selected), powers, bounds))
        return _dc_counters.CounterRead({
            m: _dc_counters.CounterDay(90, START.replace(hour=8), START.replace(hour=9))
            for m in selected
        }, {})

    monkeypatch.setattr(_dc_counters, "read", read)
    for _ in range(2):
        await coord._async_nightly_job(today)
    assert calls == ([(expected, {}, BOUNDS)] if expected else [])
    trial = coord._store.get_issued(ISO)["shadow_trial"]
    assert set(trial.get("counter_evidence", {})) == expected
    assert not coord._store.is_day_trained(ISO)
    assert ISO not in coord._scoreboard_state.days and ISO not in coord._scoreboard_state.ac_days
    assert not _shadow_trial.daily_summary(coord)["recent_days"]


async def test_counter_error_codes_are_scoped_to_the_day(monkeypatch, trial_site):
    coord, _, _ = trial_site
    coord._counter_checks = {}

    async def read(*args):
        raise RuntimeError("private details")

    monkeypatch.setattr(_dc_counters, "read", read)
    await _shadow_trial.check_counters(coord, DAY)
    assert coord._counter_checks == {ISO: "comparison_error"}

    async def degraded(*args):
        return _dc_counters.CounterRead({"M4": _dc_counters.CounterDay(90, None, None)}, {}, "recorder_error")

    monkeypatch.setattr(_dc_counters, "read", degraded)
    await _shadow_trial.check_counters(coord, DAY)
    assert coord._counter_checks == {ISO: "power_error"}
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 1


@pytest.mark.parametrize("age", [1, 3, 4, 9])
@pytest.mark.parametrize("first_energy", [None, "reference", "candidate", "counter"])
async def test_shadow_times_have_identical_cutoffs_at_all_counter_ages(
    monkeypatch, trial_site, age, first_energy,
):
    coord, raw, _ = trial_site
    coord.data = None
    producing_hour = START.replace(hour=4).isoformat()
    raw["shadow_trial"]["computed_at"] = START.replace(hour=4, minute=30).isoformat()
    raw["shadow_trial"]["forecast"]["M4"][producing_hour] = 2.0 if first_energy == "candidate" else 0
    raw["per_plane"]["M4"]["corrected_wh"][producing_hour] = 2.0 if first_energy == "reference" else 0
    today = START + timedelta(days=age, hours=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: today)

    async def read_actuals(_day):
        return None

    monkeypatch.setattr(coord, "_read_actuals_safe", read_actuals)

    async def read(_hass, selected, _powers, _wp, _bounds):
        first = START.replace(hour=4 if first_energy == "counter" else 9)
        return _dc_counters.CounterRead({
            m: _dc_counters.CounterDay(90, first - timedelta(minutes=5), first)
            for m in selected
        }, {})

    monkeypatch.setattr(_dc_counters, "read", read)
    await coord._async_nightly_job(today)

    trial = coord._store.get_issued(ISO)["shadow_trial"]
    if first_energy is None:
        assert set(trial["counter_evidence"]) == {"M4", "M8"}
        assert not trial.get("late")
    else:
        assert not trial.get("counter_evidence")
        assert trial.get("late") is True


def test_classifier_change_preserves_historical_counter_comparison(monkeypatch, trial_site):
    from custom_components.balcony_solar_forecast import coordinator
    from custom_components.balcony_solar_forecast.core.config_fingerprint import (
        site_fingerprint,
    )
    from custom_components.balcony_solar_forecast.core.provenance import (
        dc_bindings_digest,
        digest,
    )

    coord, raw, bindings = trial_site
    raw["shadow_trial"]["identity"] = digest((
        "m48-beam5-v1", "UTC", site_fingerprint(coord._site, classifier_version=2),
        dc_bindings_digest(coord.entry.entry_id, coord._site),
    ))
    raw["shadow_trial"]["counter_evidence"] = {
        "M4": {"source": bindings["M4"].source, "production_error_wh": 5, "candidate_error_wh": -10},
    }
    monkeypatch.setattr(coordinator, "CLASSIFIER_VERSION", 3)
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 1

    coord._site = replace(coord._site, albedo=0.3)
    assert _shadow_trial.daily_summary(coord)["daily"]["M4"]["n"] == 0


def test_counter_ratio_needs_complete_increment_span():
    meter = _dc_counters.CounterDay(95, START, START + timedelta(minutes=10), START + timedelta(minutes=55))
    rows = [{"start": (START + timedelta(minutes=m)).timestamp(), "mean": 100, "min": 99, "max": 101}
            for m in range(0, 60, 5)]

    def compare(series, counter=meter):
        span = _dc_counters.integrate_power(series, START, START + timedelta(hours=1), 370)
        return span.comparison(counter)

    assert compare(rows[::-1]) == {
        "internal_missing_samples": 0, "observed_dc_minus_counter_wh": 5.0, "counter_to_observed_dc": 0.95,
    }
    assert compare(rows[:3] + rows[4:]) == {"internal_missing_samples": 1}
    assert compare([*rows, rows[2]]) == {"internal_missing_samples": 1}
    assert compare(rows[1:]) == compare(rows[:-1]) == compare(rows, None) == {}
