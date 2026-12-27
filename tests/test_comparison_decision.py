"""Repeated intraday targets are not a substitute for holdout day diversity."""
import pytest

from scripts.validation.comparison_decision import paired_day_decision


def decide(days, **kwargs):
    return paired_day_decision(days, baseline_available=100, candidate_available=100, **kwargs)


def test_many_targets_from_one_day_stay_insufficient():
    result = decide({'2026-09-01': [(100, 50)]*1000})
    assert result['status'] == 'insufficient_days'
    assert result['gain_ci95_wh'] is None


def test_day_cluster_reproducibility_and_availability_gate():
    days = {f'day{i:02d}': [(100, 50), (50, 25)] for i in range(30)}
    first = decide(days)
    assert first == decide(dict(reversed(list(days.items()))))
    assert first['gain_ci95_wh'] == [37.5, 37.5]
    assert first['status'] == 'promising_requires_regime_review'
    result = paired_day_decision(days, baseline_available=100, candidate_available=99)
    assert result['status'] == 'availability_regression'


def test_consistent_regression_and_small_effect_are_distinguished():
    assert decide({str(i): [(10, 20)] for i in range(30)})['status'] == 'worse'
    assert decide({str(i): [(100, 99)] for i in range(30)})['status'] == 'inconclusive'
    with pytest.raises(ValueError):
        decide({}, minimum_days=29)


def test_practical_gain_cannot_be_lowered_below_five_percent():
    days = {str(i): [(100, 96)] for i in range(30)}
    with pytest.raises(ValueError):
        decide(days, minimum_relative_gain=.04)


def test_positive_point_gain_needs_a_positive_interval_lower_bound():
    days = {str(i): [(100, 60 if i < 20 else 160)] for i in range(30)}
    result = decide(days)
    assert result['relative_mae_gain'] > .05
    assert result['gain_ci95_wh'][0] < 0
    assert result['status'] == 'inconclusive'


@pytest.mark.parametrize(("day_count", "candidate", "status"), [
    (29, 95, "insufficient_days"),
    (30, 95, "promising_requires_regime_review"),
    (30, 95.01, "inconclusive"),
])
def test_exact_gain_and_day_threshold(day_count, candidate, status):
    # Constant errors make the expected gain independent of resampling.
    result = decide({str(day): [(100, candidate)] for day in range(day_count)})
    assert result["status"] == status
    assert result["relative_mae_gain"] == pytest.approx((100 - candidate) / 100)
    assert result["activation"] == "never_automatic"


def test_lost_reference_cannot_be_offset_by_extra_targets():
    days = {str(day): [(100, 50)] for day in range(30)}
    result = paired_day_decision(days, baseline_available=30, candidate_available=31,
                                 lost_baseline_targets=1)
    assert result["gain_ci95_wh"] == [50, 50]
    assert result["status"] == "availability_regression"
