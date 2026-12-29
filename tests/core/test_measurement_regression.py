"""Small independent witnesses for local AC/DC measurements, without Recorder."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from balcony_solar_forecast.core.intraday import quarter_observations
from balcony_solar_forecast.core.measurement_quality import (
    ac_prefix,
    unexpected_dark_ac,
)

START = datetime(2026, 12, 28, tzinfo=UTC)


@pytest.mark.parametrize("invert", [False, True])
@pytest.mark.parametrize(("watts", "reject"), [(15, True), (30, True), (14.99, False), (-30, False)])
def test_night_guard_sign_threshold_and_closed_interval(invert, watts, reject):
    site = SimpleNamespace(latitude=51, longitude=10, ac_actual_invert=invert)
    signed = -watts if invert else watts
    bins = {START: {m: (signed, signed) for m in (55, 50, 45)}}
    assert unexpected_dark_ac(bins, site, START, START + timedelta(hours=1)) is reject
    assert not unexpected_dark_ac(bins, site, START, START + timedelta(minutes=59))
    bins[START][50] = None
    assert not unexpected_dark_ac(bins, site, START, START + timedelta(hours=1))


def test_closed_ac_prefix_does_not_bridge_invalid_or_missing_measurements():
    at = START + timedelta(minutes=55)
    hour = START + timedelta(hours=1)
    end = hour + timedelta(minutes=15)
    bins = {START: {55: (-60, -50)}, hour: {0: (-120, -100)}}
    assert ac_prefix(bins, at, end, invert=True) == (hour + timedelta(minutes=5), [5, 10])
    assert ac_prefix({}, at, end, invert=False) == (at, [])
    bins[hour][10] = (0, 0)
    assert ac_prefix(bins, at, end, invert=True) is None
    bins[hour][5] = None
    assert ac_prefix(bins, at, end, invert=True) is None


@pytest.mark.parametrize("bad", [None, (240, 501)])
def test_rearm_measured_subset_and_peak_order(bad):
    live = {START: {0: (90, 100), 5: (60, 75), 10: (30, 50)}}
    partial = {START: {0: (240, 500), 5: bad, 10: (240, 500)}}
    ports = {"M1": (live, 100), "M2": (partial, 500), "M3": (live, 100)}
    measured, peaks = quarter_observations(START, {"M1": 60, "M2": 240}, ports)
    assert measured == {"M1": 60}
    assert peaks == [{"M1": 100}, {"M1": 75}, {"M1": 50}]


def test_slow_intraday_reference_and_measured_clip_boundary():
    from balcony_solar_forecast.core.intraday import censored_sample, reference_power
    from balcony_solar_forecast.core.types import InverterGroup

    plane = SimpleNamespace(name="M1", slow_watts=(200,), raw_watts=(240,), watts=(110,))
    reference = reference_power(SimpleNamespace(plane_results=[plane]), 0, .8)
    assert reference == {"M1": 160}
    group = InverterGroup("micro", ("M1",), ac_limit_w=90, inverter_efficiency=.9)
    for measured, censored in ((94.99, False), (95, True)):
        assert censored_sample(reference, [group], measured, {"M1"}, measured={"M1": measured}) is censored


def test_disjoint_pairs_remain_unknown_until_both_modules_report():
    from balcony_solar_forecast.core.shadow_trial_phases import (
        PHASES,
        evidence,
        for_diagnostics,
    )

    first, second = START.isoformat(), (START + timedelta(minutes=15)).isoformat()
    schedule = {"M4": {first: 5, second: 6}, "M8": {first: 4, second: 3}}
    saved = {"integration_version": "test", "phase_by_slot": {first: PHASES[0], second: PHASES[1]},
             "production": schedule, "candidate": schedule}
    samples = {"M4": {START: dict.fromkeys((0, 5, 10), (0, 0))},
               "M8": {START: dict.fromkeys((15, 20, 25), (0, 0))}}

    def report():
        raw = evidence(saved, samples, status="assessed", ready=START)
        return for_diagnostics(saved, raw, START)

    window = report()["operating_window"]
    assert window["matched_slots_utc"] == []
    assert window["energy_wh"]["pair"] == {"observed": None, "production": None, "candidate": None}
    samples["M8"][START].update(samples["M4"][START])
    complete = report()
    assert complete["operating_window"]["matched_slots_utc"] == [first]
    assert complete["operating_window"]["energy_wh"]["pair"] == {"observed": 0, "production": 9, "candidate": 9}
    assert [complete["phases"][phase]["n"] for phase in PHASES[:2]] == [1, 0]
