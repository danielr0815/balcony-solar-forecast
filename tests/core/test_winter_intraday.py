"""Regression cases for transient correction of sustained low DC production."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast.core.bias import (
    IntradaySample,
    compute_intraday_scalar,
)

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)


def _samples(measurements, modeled_wh=10.0):
    return [
        IntradaySample(NOW - timedelta(minutes=15 * offset), measured / 100, modeled_wh / 100, modeled_wh)
        for offset, measured in enumerate(measurements)
        if measured is not None
    ]


@pytest.mark.parametrize(("measured", "modeled", "expected"), [
    (20.0, 10.0, 1.5),
    (15.0, 20.0, 0.875),
    (12.5, 10.0, 1.125),
])
def test_sustained_low_power_corrects_conservatively(measured, modeled, expected):
    assert compute_intraday_scalar(_samples([measured] * 8, modeled), now=NOW) == pytest.approx(expected)


def test_lone_meter_spike_cannot_set_the_weak_signal_strength():
    samples = _samples([2_000.0, *[20.0] * 7])
    assert compute_intraday_scalar(samples, now=NOW) == pytest.approx(1.5)


def test_closed_low_light_slots_can_rearm_before_the_first_live_sample():
    samples = _samples([None, *[20.0] * 8])
    assert compute_intraday_scalar(samples, now=NOW) == pytest.approx(1.5)


@pytest.mark.parametrize("measurements", [
    [12.49] * 8,
    [20.0] * 7,
    [20.0] * 4 + [None] + [20.0] * 4,
    [None] * 2 + [20.0] * 8,
])
def test_neutral_without_recent_continuous_measured_signal(measurements):
    samples = _samples(measurements)
    assert compute_intraday_scalar(samples, now=NOW) == 1.0


def test_repeated_timestamps_cannot_supply_low_light_coverage():
    samples = _samples([20.0] * 7)
    assert compute_intraday_scalar(samples + [samples[-1]] * 9, now=NOW) == 1.0


def test_conflicting_weak_ratios_remain_neutral():
    samples = _samples([15.0, 24.0] * 4, modeled_wh=18.0)
    assert compute_intraday_scalar(samples, now=NOW) == 1.0


def test_low_light_does_not_bridge_a_window_with_half_regular_power():
    samples = _samples([30.0, 20.0] * 4)
    assert compute_intraday_scalar(samples, now=NOW) == 1.0


def test_low_light_rejects_a_modeled_denominator_at_the_minimum():
    samples = _samples([20.0] * 8, modeled_wh=5.0)
    assert compute_intraday_scalar(samples, now=NOW) == 1.0


def test_normal_estimator_takes_precedence_over_a_recent_weak_run():
    normal = _samples([30.0] * 8, modeled_wh=60.0)
    weak = _samples([20.0] * 8)
    assert compute_intraday_scalar(normal + weak, now=NOW) == pytest.approx(0.5)
