"""Tests for the FAST learner (intraday scalar + day-ahead RLS bias).

Pure pytest, no Home Assistant imports (SPEC §2). Owner: bias.

Covers every edge case the contract calls out:
  - intraday: no data / too little coverage -> neutral; k_c-space geometry
    cancellation (plane mix invariance); exponential recency weighting;
    modeled-Wh gate; future / stale-window / clock-jump samples; clamps;
    linear forward decay in apply; past hours untouched; corrupt keys/values.
  - day-ahead: cloud classification (fog precedence, thresholds, NaN inputs);
    day-part mapping incl. out-of-range hours; RLS convergence toward the true
    multiplicative bias, numerical stability, clamps, min-sample gate, junk /
    dark-day rejection, purity (input state untouched), unknown class/part.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast.const import (
    CLOUD_CLASS_CLEAR,
    CLOUD_CLASS_FOG,
    CLOUD_CLASS_MIXED,
    CLOUD_CLASS_OVERCAST,
    DAY_AHEAD_BIAS_MAX,
    DAY_AHEAD_BIAS_MIN,
    DAY_AHEAD_BIAS_NEUTRAL,
    DAY_PART_AFTERNOON,
    DAY_PART_MIDDAY,
    DAY_PART_MORNING,
    INTRADAY_APPLY_HORIZON_MINUTES,
    INTRADAY_MIN_MODELED_WH,
    INTRADAY_NEUTRAL,
    INTRADAY_SCALAR_MAX,
    INTRADAY_SCALAR_MIN,
    INTRADAY_TAU_MINUTES,
    MIDDAY_SOLAR_HALFWIDTH_H,
    RLS_INIT_COVARIANCE,
    RLS_MIN_DAY_SECTION_MODELED_WH,
    RLS_MIN_SAMPLES,
)
from balcony_solar_forecast.core.bias import (
    DayAheadSample,
    IntradaySample,
    apply_day_ahead_bias,
    apply_intraday_scalar,
    classify_cloud,
    compute_intraday_scalar,
    day_ahead_factor,
    day_ahead_factor_solar,
    day_part_for_hour,
    day_part_for_solar,
    reseed_day_ahead_bias,
    train_day_ahead_bias,
)
from balcony_solar_forecast.core.types import BiasCell, BiasState

# ===========================================================================
# Helpers
# ===========================================================================


def _now() -> datetime:
    return datetime(2026, 6, 21, 12, 0, tzinfo=UTC)


def _trailing_samples(
    now: datetime,
    *,
    ratio: float,
    n: int = 12,
    step_min: int = 15,
    modeled_kc: float = 1.0,
    modeled_wh: float = 100.0,
    start_age_min: int = 5,
) -> list[IntradaySample]:
    """Build a run of samples covering the trailing window at a fixed ratio.

    ``ratio`` = measured_kc / modeled_kc for every sample. Ages run from
    ``start_age_min`` back in ``step_min`` increments (so coverage spans
    (n-1)*step_min minutes).
    """
    out: list[IntradaySample] = []
    for i in range(n):
        age = start_age_min + i * step_min
        out.append(
            IntradaySample(
                at=now - timedelta(minutes=age),
                measured_kc=modeled_kc * ratio,
                modeled_kc=modeled_kc,
                modeled_wh=modeled_wh,
            )
        )
    return out


# ===========================================================================
# compute_intraday_scalar
# ===========================================================================


def test_intraday_empty_is_neutral():
    assert compute_intraday_scalar([], now=_now()) == INTRADAY_NEUTRAL


def test_intraday_insufficient_coverage_is_neutral():
    now = _now()
    # Two very recent samples only -> span < INTRADAY_MIN_TRAILING_MINUTES.
    samples = _trailing_samples(now, ratio=1.4, n=2, step_min=15)
    assert compute_intraday_scalar(samples, now=now) == INTRADAY_NEUTRAL


def test_intraday_constant_ratio_recovers_ratio():
    now = _now()
    samples = _trailing_samples(now, ratio=1.4, n=12, step_min=15)
    s = compute_intraday_scalar(samples, now=now)
    assert s == pytest.approx(1.4, rel=1e-9)


def test_intraday_ratio_below_one():
    now = _now()
    samples = _trailing_samples(now, ratio=0.6, n=12, step_min=15)
    assert compute_intraday_scalar(samples, now=now) == pytest.approx(0.6, rel=1e-9)


def test_intraday_geometry_cancels_plane_mix_invariance():
    """k_c-space ratio-of-sums must be identical for different plane mixes.

    Same measured/modeled proportion, wildly different modeled magnitudes per
    slot (simulating different plane geometry contributing different energy):
    the recovered scalar is unchanged.
    """
    now = _now()
    ratio = 1.25
    uniform = _trailing_samples(now, ratio=ratio, n=12, step_min=15, modeled_kc=1.0)
    # Now a very uneven "plane mix": vary modeled_kc per slot but keep the same
    # measured/modeled proportion everywhere.
    uneven: list[IntradaySample] = []
    for i, s in enumerate(uniform):
        mk = 0.3 + 0.5 * (i % 4)  # 0.3, 0.8, 1.3, 1.8 cycling
        uneven.append(
            IntradaySample(
                at=s.at,
                measured_kc=mk * ratio,
                modeled_kc=mk,
                modeled_wh=100.0,
            )
        )
    su = compute_intraday_scalar(uniform, now=now)
    sv = compute_intraday_scalar(uneven, now=now)
    assert su == pytest.approx(ratio, rel=1e-9)
    assert sv == pytest.approx(ratio, rel=1e-9)
    assert su == pytest.approx(sv, rel=1e-9)


def test_intraday_recency_weighting():
    """Recent samples dominate: a step change is pulled toward the recent value."""
    now = _now()
    samples: list[IntradaySample] = []
    # Older half ratio 0.5, recent half ratio 1.5, evenly spread over window.
    for i in range(12):
        age = 5 + i * 18  # spans ~200 min
        ratio = 1.5 if age < 100 else 0.5
        samples.append(
            IntradaySample(
                at=now - timedelta(minutes=age),
                measured_kc=ratio,
                modeled_kc=1.0,
                modeled_wh=100.0,
            )
        )
    s = compute_intraday_scalar(samples, now=now)
    # Recency-weighted mean must sit strictly above the unweighted mean (1.0)
    # because the recent samples (1.5) carry more weight than the old (0.5).
    assert s > 1.0


def test_intraday_tau_weighting_matches_manual():
    """Eight valid quarter-hours verify the exact exp-weighted ratio."""
    now = _now()
    ages = list(range(0, 120, 15))
    samples = [
        IntradaySample(at=now - timedelta(minutes=age), measured_kc=1.0 + idx / 10,
                       modeled_kc=1.0, modeled_wh=100.0)
        for idx, age in enumerate(ages)
    ]
    weights = [math.exp(-age / INTRADAY_TAU_MINUTES) for age in ages]
    expected = sum(w * (1.0 + i / 10) for i, w in enumerate(weights)) / sum(weights)
    s = compute_intraday_scalar(samples, now=now)
    assert s == pytest.approx(expected, rel=1e-9)


def test_intraday_clamp_high():
    now = _now()
    samples = _trailing_samples(now, ratio=10.0, n=12, step_min=15)
    assert compute_intraday_scalar(samples, now=now) == INTRADAY_SCALAR_MAX


def test_intraday_single_extreme_outlier_cannot_dominate_healthy_window():
    """One corrupt meter sample must not pin the fast learner at its ceiling."""
    now = _now()
    samples = _trailing_samples(now, ratio=1.0, n=10, step_min=15)
    samples.append(
        IntradaySample(
            at=now,
            measured_kc=100_000.0,
            modeled_kc=1.0,
            modeled_wh=100.0,
        )
    )
    scalar = compute_intraday_scalar(samples, now=now)
    assert 1.0 < scalar < 1.3


def test_intraday_clamp_low():
    now = _now()
    samples = _trailing_samples(now, ratio=0.01, n=12, step_min=15)
    assert compute_intraday_scalar(samples, now=now) == INTRADAY_SCALAR_MIN


def test_intraday_modeled_wh_gate_excludes_dim_slots():
    """Slots at/below the modeled-Wh gate must not contribute."""
    now = _now()
    # A run of good samples at ratio 1.0 for coverage, plus one huge-ratio slot
    # that is BELOW the Wh gate and must be ignored.
    samples = _trailing_samples(now, ratio=1.0, n=12, step_min=15, modeled_wh=100.0)
    samples.append(
        IntradaySample(
            at=now - timedelta(minutes=30),
            measured_kc=50.0,  # absurd ratio
            modeled_kc=1.0,
            modeled_wh=INTRADAY_MIN_MODELED_WH,  # at the gate -> excluded (<=)
        )
    )
    s = compute_intraday_scalar(samples, now=now)
    assert s == pytest.approx(1.0, rel=1e-9)


def test_intraday_future_samples_dropped():
    now = _now()
    samples = _trailing_samples(now, ratio=1.3, n=12, step_min=15)
    # Add a future sample with a poison ratio; must be dropped.
    samples.append(
        IntradaySample(at=now + timedelta(minutes=30), measured_kc=100.0,
                       modeled_kc=1.0, modeled_wh=100.0)
    )
    assert compute_intraday_scalar(samples, now=now) == pytest.approx(1.3, rel=1e-9)


def test_intraday_stale_samples_beyond_window_dropped():
    now = _now()
    # All samples older than the trailing window -> nothing in-window -> neutral.
    samples = [
        IntradaySample(at=now - timedelta(hours=10 + i), measured_kc=2.0,
                       modeled_kc=1.0, modeled_wh=100.0)
        for i in range(6)
    ]
    assert compute_intraday_scalar(samples, now=now) == INTRADAY_NEUTRAL


def test_intraday_clock_jump_backwards_collapses_to_neutral():
    """A backwards clock jump makes every sample 'future' -> neutral, not stale act."""
    real_now = _now()
    samples = _trailing_samples(real_now, ratio=1.8, n=12, step_min=15)
    jumped_now = real_now - timedelta(hours=3)  # clock went back
    assert compute_intraday_scalar(samples, now=jumped_now) == INTRADAY_NEUTRAL


def test_intraday_nonfinite_samples_skipped():
    now = _now()
    good = _trailing_samples(now, ratio=1.2, n=12, step_min=15)
    bad = [
        IntradaySample(at=now - timedelta(minutes=20), measured_kc=float("nan"),
                       modeled_kc=1.0, modeled_wh=100.0),
        IntradaySample(at=now - timedelta(minutes=25), measured_kc=1.0,
                       modeled_kc=float("inf"), modeled_wh=100.0),
        IntradaySample(at=now - timedelta(minutes=30), measured_kc=1.0,
                       modeled_kc=1.0, modeled_wh=float("nan")),
    ]
    s = compute_intraday_scalar(good + bad, now=now)
    assert s == pytest.approx(1.2, rel=1e-9)
    assert math.isfinite(s)


def test_intraday_zero_modeled_kc_skipped():
    now = _now()
    good = _trailing_samples(now, ratio=1.1, n=12, step_min=15)
    good.append(
        IntradaySample(at=now - timedelta(minutes=20), measured_kc=5.0,
                       modeled_kc=0.0, modeled_wh=100.0)
    )
    assert compute_intraday_scalar(good, now=now) == pytest.approx(1.1, rel=1e-9)


def test_intraday_result_always_in_band():
    now = _now()
    for ratio in [0.001, 0.3, 1.0, 1.7, 3.0, 100.0]:
        samples = _trailing_samples(now, ratio=ratio, n=12, step_min=15)
        s = compute_intraday_scalar(samples, now=now)
        assert INTRADAY_SCALAR_MIN <= s <= INTRADAY_SCALAR_MAX


def test_intraday_neutral_floor_skips_dim_both_sides():
    """SPEC §9.4 neutral floor: measured AND modeled both < 25 Wh -> skipped.

    The dim slot carries a poison ratio; skipped, the run recovers 1.2 exactly.
    (The 25.0 floor is INTRADAY_NEUTRAL_FLOOR_WH, kept as a literal so this
    file still imports against pre-floor code for the rule-6 check.)
    """
    now = _now()
    samples = _trailing_samples(now, ratio=1.2, n=12, step_min=15, modeled_wh=100.0)
    samples.append(
        IntradaySample(
            at=now - timedelta(minutes=45),
            measured_kc=0.05,   # measured Wh = 0.05 * 20 / 0.2 = 5 < 25
            modeled_kc=0.2,
            modeled_wh=20.0,    # < 25: BOTH sides dim -> meaningless ratio
        )
    )
    s = compute_intraday_scalar(samples, now=now)
    assert s == pytest.approx(1.2, rel=1e-9)


def test_intraday_neutral_floor_all_dim_collapses_to_neutral():
    """When the floor empties the window the neutral fallback fires."""
    now = _now()
    # modeled 20 Wh (< 25) and measured 0.5 * 20 = 10 Wh (< 25): every sample
    # is floor-skipped, so no coverage remains -> neutral, not 0.5.
    samples = _trailing_samples(now, ratio=0.5, n=12, step_min=15, modeled_wh=20.0)
    assert compute_intraday_scalar(samples, now=now) == INTRADAY_NEUTRAL


def test_intraday_neutral_floor_one_sided_high_still_counts():
    """Modeled high + measured low is a REAL over-forecast: never floor-skipped."""
    now = _now()
    good = _trailing_samples(now, ratio=1.0, n=12, step_min=15, modeled_wh=100.0)
    # measured Wh = 0.2 * 100 = 20 < 25, but modeled 100 >= 25 -> one-sided.
    over = _trailing_samples(now, ratio=0.2, n=12, step_min=15, modeled_wh=100.0)
    s = compute_intraday_scalar(good + over, now=now)
    # Same ages and energies on both runs -> exactly the mean of the ratios.
    assert s == pytest.approx(0.6, rel=1e-9)


def test_intraday_energy_weighting_high_production_dominates():
    """SPEC §9.4: weights are exp(-age/tau) x modeled_wh — verified exactly.

    High-production slots (400 Wh, ratio 1.5) vs dim-but-above-floor slots
    (30 Wh, ratio 0.5): the time-only weighted value (~1.12) the dim slots
    used to pull the scalar to must become ~1.46.
    """
    now = _now()
    spec = [
        (0.0, 1.5, 400.0),
        (30.0, 0.5, 30.0),
        (60.0, 1.5, 400.0),
        (90.0, 0.5, 30.0),
        (120.0, 1.5, 400.0),
        (150.0, 0.5, 30.0),
        (180.0, 1.5, 400.0),
        (210.0, 0.5, 30.0),
    ]
    samples = [
        IntradaySample(at=now - timedelta(minutes=age),
                       measured_kc=ratio, modeled_kc=1.0, modeled_wh=wh)
        for age, ratio, wh in spec
    ]
    num = sum(math.exp(-a / INTRADAY_TAU_MINUTES) * wh * r for a, r, wh in spec)
    den = sum(math.exp(-a / INTRADAY_TAU_MINUTES) * wh for a, r, wh in spec)
    s = compute_intraday_scalar(samples, now=now)
    assert s == pytest.approx(num / den, rel=1e-9)
    # The dim slots carry ~5 % of the weight: the scalar stays near 1.5.
    assert s > 1.4


# ===========================================================================
# apply_intraday_scalar
# ===========================================================================


def _hourly(now: datetime, hours: int = 12, wh: float = 100.0) -> dict[str, float]:
    """Hourly curve keyed by ISO UTC hour start, from the hour containing now."""
    base = now.replace(minute=0, second=0, microsecond=0)
    return {
        (base + timedelta(hours=h)).isoformat(): wh
        for h in range(hours)
    }


def test_apply_neutral_scalar_is_identity():
    now = _now()
    curve = _hourly(now)
    out = apply_intraday_scalar(curve, INTRADAY_NEUTRAL, now=now)
    assert out == curve
    assert out is not curve  # new dict


def test_apply_does_not_mutate_input():
    now = _now()
    curve = _hourly(now)
    snapshot = dict(curve)
    apply_intraday_scalar(curve, 1.5, now=now)
    assert curve == snapshot


def test_apply_full_scalar_at_current_hour():
    now = _now()
    curve = _hourly(now, hours=12, wh=100.0)
    out = apply_intraday_scalar(curve, 1.5, now=now)
    base = now.replace(minute=0, second=0, microsecond=0)
    # Hour containing now (start == base, age 0) gets full scalar.
    assert out[base.isoformat()] == pytest.approx(150.0)


def test_apply_linear_decay_to_one_over_horizon():
    now = _now()
    curve = _hourly(now, hours=12, wh=100.0)
    scalar = 1.5
    out = apply_intraday_scalar(curve, scalar, now=now)
    base = now.replace(minute=0, second=0, microsecond=0)
    horizon = INTRADAY_APPLY_HORIZON_MINUTES
    for h in range(12):
        key = (base + timedelta(hours=h)).isoformat()
        age_min = h * 60.0
        if age_min >= horizon:
            expected_factor = 1.0
        else:
            expected_factor = 1.0 + (scalar - 1.0) * (1.0 - age_min / horizon)
        assert out[key] == pytest.approx(100.0 * expected_factor, rel=1e-9)


def test_apply_beyond_horizon_unchanged():
    now = _now()
    curve = _hourly(now, hours=12, wh=100.0)
    out = apply_intraday_scalar(curve, 2.0, now=now)
    base = now.replace(minute=0, second=0, microsecond=0)
    # Hours at/after the horizon are exactly unchanged.
    horizon_h = int(INTRADAY_APPLY_HORIZON_MINUTES // 60)
    for h in range(horizon_h, 12):
        key = (base + timedelta(hours=h)).isoformat()
        assert out[key] == pytest.approx(100.0)


def test_apply_past_hours_untouched():
    now = _now()
    base = now.replace(minute=0, second=0, microsecond=0)
    # A past hour (start well before now) must not be scaled.
    past_key = (base - timedelta(hours=3)).isoformat()
    curve = {past_key: 100.0, base.isoformat(): 100.0}
    out = apply_intraday_scalar(curve, 2.0, now=now)
    assert out[past_key] == pytest.approx(100.0)
    assert out[base.isoformat()] == pytest.approx(200.0)


def test_apply_factor_stays_in_band_even_for_extreme_scalar():
    now = _now()
    curve = _hourly(now, hours=12, wh=100.0)
    # Scalar already clamped by compute, but apply must clamp too.
    out = apply_intraday_scalar(curve, 99.0, now=now)
    base = now.replace(minute=0, second=0, microsecond=0)
    for h in range(12):
        key = (base + timedelta(hours=h)).isoformat()
        factor = out[key] / 100.0
        assert INTRADAY_SCALAR_MIN <= factor <= INTRADAY_SCALAR_MAX + 1e-9


def test_apply_unparseable_key_passes_through():
    now = _now()
    curve = {"not-a-date": 100.0, now.replace(minute=0, second=0, microsecond=0).isoformat(): 100.0}
    out = apply_intraday_scalar(curve, 1.5, now=now)
    assert out["not-a-date"] == pytest.approx(100.0)


def test_apply_z_suffix_key_parsed():
    now = _now()
    base = now.replace(minute=0, second=0, microsecond=0)
    key = base.strftime("%Y-%m-%dT%H:%M:%SZ")
    out = apply_intraday_scalar({key: 100.0}, 1.5, now=now)
    assert out[key] == pytest.approx(150.0)


def test_apply_non_dict_returns_empty():
    assert apply_intraday_scalar(None, 1.5, now=_now()) == {}  # type: ignore[arg-type]


def test_apply_nonfinite_wh_passed_through():
    now = _now()
    base = now.replace(minute=0, second=0, microsecond=0)
    curve = {base.isoformat(): float("nan")}
    out = apply_intraday_scalar(curve, 1.5, now=now)
    assert math.isnan(out[base.isoformat()])


# ===========================================================================
# classify_cloud
# ===========================================================================


def test_classify_clear():
    assert classify_cloud(cloud_low=5, cloud_mid=5, cloud_high=5,
                          visibility_m=20000, month=6) == CLOUD_CLASS_CLEAR


def test_classify_overcast():
    assert classify_cloud(cloud_low=90, cloud_mid=90, cloud_high=90,
                          visibility_m=20000, month=6) == CLOUD_CLASS_OVERCAST


def test_classify_mixed():
    # A single 50% deck -> total cover 50 -> mixed. (Three stacked 50% decks are
    # 87.5% total and now overcast, so the canonical mixed case is one half-deck.)
    assert classify_cloud(cloud_low=50, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6) == CLOUD_CLASS_MIXED


def test_classify_fog_by_visibility_overrides_cover():
    # Low visibility -> fog even with clear skies and in summer.
    assert classify_cloud(cloud_low=0, cloud_mid=0, cloud_high=0,
                          visibility_m=500, month=6) == CLOUD_CLASS_FOG


def test_classify_fog_by_winter_low_cloud():
    # High low-cloud in a fog month -> fog, even with good visibility.
    assert classify_cloud(cloud_low=90, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=12) == CLOUD_CLASS_FOG


def test_classify_no_fog_high_low_cloud_summer():
    # Same high low-cloud but a summer month is NOT the fog rule -> falls to the
    # cover split. Under random-overlap total cover a 90% low deck is 90 ->
    # overcast (a single opaque deck overcasts the sky; the old mean-of-three
    # would have mislabelled it "mixed").
    assert classify_cloud(cloud_low=90, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6) == CLOUD_CLASS_OVERCAST


def test_classify_fog_precedence_over_overcast():
    # Very low visibility with full overcast still classifies as fog (fog first).
    assert classify_cloud(cloud_low=100, cloud_mid=100, cloud_high=100,
                          visibility_m=100, month=1) == CLOUD_CLASS_FOG


def test_classify_nan_visibility_does_not_fire_fog():
    # Unusable visibility must not spuriously trigger fog.
    r = classify_cloud(cloud_low=5, cloud_mid=5, cloud_high=5,
                       visibility_m=float("nan"), month=6)
    assert r == CLOUD_CLASS_CLEAR


def test_classify_none_visibility_is_unknown_not_fog():
    # None means "no reading" (provider hole) — the sentinel-free taxonomy
    # (SPEC §8): unknown NEVER fires the fog rule, in no month.
    r = classify_cloud(cloud_low=5, cloud_mid=5, cloud_high=5,
                       visibility_m=None, month=1)
    assert r == CLOUD_CLASS_CLEAR


def test_classify_zero_visibility_is_real_fog():
    # A MEASURED 0 m visibility is dense fog, not a sentinel: the fetcher no
    # longer fabricates 0.0 for gaps, so 0.0 reaching the classifier is real.
    r = classify_cloud(cloud_low=5, cloud_mid=5, cloud_high=5,
                       visibility_m=0.0, month=6)
    assert r == CLOUD_CLASS_FOG


def test_classify_nan_cover_treated_as_zero():
    r = classify_cloud(cloud_low=float("nan"), cloud_mid=float("nan"),
                       cloud_high=float("nan"), visibility_m=20000, month=6)
    assert r == CLOUD_CLASS_CLEAR


def test_classify_returns_known_class():
    for args in [
        dict(cloud_low=0, cloud_mid=0, cloud_high=0, visibility_m=20000, month=6),
        dict(cloud_low=100, cloud_mid=100, cloud_high=100, visibility_m=20000, month=6),
        dict(cloud_low=40, cloud_mid=40, cloud_high=40, visibility_m=20000, month=6),
        dict(cloud_low=0, cloud_mid=0, cloud_high=0, visibility_m=100, month=6),
    ]:
        assert classify_cloud(**args) in (
            CLOUD_CLASS_CLEAR, CLOUD_CLASS_MIXED, CLOUD_CLASS_OVERCAST, CLOUD_CLASS_FOG
        )


def test_classify_single_full_low_deck_is_overcast():
    # THE defect (audit #16): one opaque low deck (100/0/0) fully overcasts the
    # sky. The old arithmetic mean was 33 -> "mixed"; total cover is 100.
    assert classify_cloud(cloud_low=100, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6) == CLOUD_CLASS_OVERCAST


def test_classify_single_half_deck_is_mixed():
    # A lone 50% deck (any layer) -> total cover 50 -> mixed (below the 75 floor).
    assert classify_cloud(cloud_low=0, cloud_mid=50, cloud_high=0,
                          visibility_m=20000, month=6) == CLOUD_CLASS_MIXED


def test_classify_thin_scattered_layers_stay_clear():
    # 10/5/5 -> total 100*(1 - 0.9*0.95*0.95) ~= 18.6 (< 25) -> clear. (A 20/10/0
    # pair would already reach 28 -> mixed, so the inputs are chosen to genuinely
    # land clear under the random-overlap rule.)
    assert classify_cloud(cloud_low=10, cloud_mid=5, cloud_high=5,
                          visibility_m=20000, month=6) == CLOUD_CLASS_CLEAR


def test_classify_three_stacked_half_decks_are_overcast():
    # Three 40% decks stack to 100*(1 - 0.6^3) = 78.4% total cover -> overcast
    # (defensible: stacked partial decks leave little clear sky).
    assert classify_cloud(cloud_low=40, cloud_mid=40, cloud_high=40,
                          visibility_m=20000, month=6) == CLOUD_CLASS_OVERCAST


def test_classify_fog_still_overrides_single_full_deck():
    # Fog is tested FIRST: a 100% low deck (now overcast on cover) still
    # classifies fog when visibility collapses.
    assert classify_cloud(cloud_low=100, cloud_mid=0, cloud_high=0,
                          visibility_m=500, month=6) == CLOUD_CLASS_FOG


# ---------------------------------------------------------------------------
# classify_cloud — clear-sky-index (k_c) split (A5). haurwitz_ghi(50 deg) ~= 779
# W/m^2, so kc = ghi/779; thresholds 0.65 (clear) / 0.30 (overcast).
# ---------------------------------------------------------------------------


def test_classify_kc_clear_overrides_high_cirrus_cover():
    # High cirrus deck (60%) that the OLD layer-cover rule would call mixed, but a
    # near-clear-sky GHI => kc ~= 0.90 => clear. Proves the class follows realised
    # irradiance, not the raw cloud layers.
    assert classify_cloud(cloud_low=0, cloud_mid=0, cloud_high=60,
                          visibility_m=20000, month=6,
                          ghi=700.0, elevation_deg=50.0) == CLOUD_CLASS_CLEAR


def test_classify_kc_overcast_at_midday_despite_clear_layers():
    # Cloud-cover fields say clear (0/0/0) but the midday GHI collapsed
    # (kc ~= 0.19) => overcast. kc overrides the layer cover.
    assert classify_cloud(cloud_low=0, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6,
                          ghi=150.0, elevation_deg=50.0) == CLOUD_CLASS_OVERCAST


def test_classify_kc_mixed_between_thresholds():
    # kc ~= 0.50 (between 0.30 and 0.65) => mixed regardless of the layer fields.
    assert classify_cloud(cloud_low=0, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6,
                          ghi=390.0, elevation_deg=50.0) == CLOUD_CLASS_MIXED


def test_classify_kc_twilight_falls_back_to_layer_cover():
    # Below CLOUD_KC_MIN_ELEVATION_DEG the Haurwitz reference is unreliable, so a
    # low-sun slot ignores kc and uses the layer cover. An overcast layer deck
    # (100/0/0) classifies overcast even though its tiny dawn GHI would give a
    # spuriously clear-ish kc against the near-zero reference.
    assert classify_cloud(cloud_low=100, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6,
                          ghi=20.0, elevation_deg=3.0) == CLOUD_CLASS_OVERCAST


def test_classify_kc_missing_ghi_falls_back_to_layer_cover():
    # A usable elevation but no GHI (None) => layer-cover fallback (10/5/5 -> clear).
    assert classify_cloud(cloud_low=10, cloud_mid=5, cloud_high=5,
                          visibility_m=20000, month=6,
                          ghi=None, elevation_deg=50.0) == CLOUD_CLASS_CLEAR


def test_classify_kc_nonfinite_ghi_falls_back_to_layer_cover():
    # Non-finite GHI degrades to the layer cover rather than the kc split.
    assert classify_cloud(cloud_low=100, cloud_mid=0, cloud_high=0,
                          visibility_m=20000, month=6,
                          ghi=float("nan"), elevation_deg=50.0) == CLOUD_CLASS_OVERCAST


def test_classify_kc_fog_still_takes_precedence():
    # Fog is tested BEFORE the kc split: a clear-sky GHI with collapsed visibility
    # still classifies fog.
    assert classify_cloud(cloud_low=0, cloud_mid=0, cloud_high=0,
                          visibility_m=500, month=6,
                          ghi=700.0, elevation_deg=50.0) == CLOUD_CLASS_FOG


# ===========================================================================
# day_part_for_hour
# ===========================================================================


def test_day_part_morning():
    for h in [0, 5, 8, 9]:
        assert day_part_for_hour(h) == DAY_PART_MORNING


def test_day_part_midday():
    for h in [10, 11, 12, 13]:
        assert day_part_for_hour(h) == DAY_PART_MIDDAY


def test_day_part_afternoon():
    for h in [14, 17, 20, 23]:
        assert day_part_for_hour(h) == DAY_PART_AFTERNOON


def test_day_part_out_of_range_wraps():
    # 25 % 24 == 1 -> morning; -1 % 24 == 23 -> afternoon.
    assert day_part_for_hour(25) == DAY_PART_MORNING
    assert day_part_for_hour(-1) == DAY_PART_AFTERNOON


def test_day_part_non_int_safe():
    assert day_part_for_hour("nope") in (  # type: ignore[arg-type]
        DAY_PART_MORNING, DAY_PART_MIDDAY, DAY_PART_AFTERNOON
    )


# ===========================================================================
# train_day_ahead_bias / apply_day_ahead_bias (RLS)
# ===========================================================================


def test_train_returns_new_state_input_untouched():
    state = BiasState()
    samples = [
        DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                       measured_wh=120.0, modeled_wh=100.0)
    ]
    out = train_day_ahead_bias(state, samples)
    assert out is not state
    assert state.cells == {}  # original untouched


def test_train_converges_to_true_bias():
    """Feed a consistent measured = 1.2 * modeled; theta -> ~1.2."""
    state = BiasState()
    for _ in range(30):
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_MIXED, day_part=DAY_PART_MORNING,
                            measured_wh=1200.0, modeled_wh=1000.0)],
        )
    bias = state.get_bias(CLOUD_CLASS_MIXED, DAY_PART_MORNING)
    assert bias == pytest.approx(1.2, abs=0.02)


def test_train_converges_to_bias_below_one():
    state = BiasState()
    for _ in range(30):
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_OVERCAST, day_part=DAY_PART_AFTERNOON,
                            measured_wh=700.0, modeled_wh=1000.0)],
        )
    bias = state.get_bias(CLOUD_CLASS_OVERCAST, DAY_PART_AFTERNOON)
    assert bias == pytest.approx(0.7, abs=0.02)


def test_train_min_samples_gate():
    """Below RLS_MIN_SAMPLES trained days the applied bias is neutral."""
    state = BiasState()
    for _ in range(RLS_MIN_SAMPLES - 1):
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                            measured_wh=1500.0, modeled_wh=1000.0)],
        )
    assert state.get_bias(CLOUD_CLASS_CLEAR, DAY_PART_MIDDAY) == DAY_AHEAD_BIAS_NEUTRAL
    # One more crosses the gate -> non-neutral.
    state = train_day_ahead_bias(
        state,
        [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                        measured_wh=1500.0, modeled_wh=1000.0)],
    )
    assert state.get_bias(CLOUD_CLASS_CLEAR, DAY_PART_MIDDAY) != DAY_AHEAD_BIAS_NEUTRAL


def test_train_clamps_extreme_bias():
    """A wildly high measured/modeled ratio is clamped into the band."""
    state = BiasState()
    for _ in range(40):
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MORNING,
                            measured_wh=10000.0, modeled_wh=1000.0)],  # ratio 10
        )
    bias = state.get_bias(CLOUD_CLASS_CLEAR, DAY_PART_MORNING)
    assert bias == DAY_AHEAD_BIAS_MAX


def test_train_clamps_low_bias():
    state = BiasState()
    for _ in range(40):
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_FOG, day_part=DAY_PART_MORNING,
                            measured_wh=10.0, modeled_wh=1000.0)],  # ratio 0.01
        )
    bias = state.get_bias(CLOUD_CLASS_FOG, DAY_PART_MORNING)
    assert bias == DAY_AHEAD_BIAS_MIN


def test_train_skips_dark_day_zero_modeled():
    """A modeled ~0 day carries no information and must not create/advance a cell."""
    state = BiasState()
    state = train_day_ahead_bias(
        state,
        [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                        measured_wh=0.0, modeled_wh=0.0)],
    )
    key = BiasState.cell_key(CLOUD_CLASS_CLEAR, DAY_PART_MIDDAY)
    assert key not in state.cells


def test_train_skips_nonfinite_energies():
    state = BiasState()
    state = train_day_ahead_bias(
        state,
        [
            DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                           measured_wh=float("nan"), modeled_wh=1000.0),
            DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                           measured_wh=1000.0, modeled_wh=float("inf")),
        ],
    )
    key = BiasState.cell_key(CLOUD_CLASS_CLEAR, DAY_PART_MIDDAY)
    assert key not in state.cells


def test_train_skips_dim_day_section_below_modeled_floor():
    """A winter-dark day SECTION whose aggregated modeled energy stays under
    RLS_MIN_DAY_SECTION_MODELED_WH carries no bias information and is skipped.

    The RLS regressor here is a whole (cloud class x day part) day-section
    aggregate, not a 15-min slot: the 5 Wh INTRADAY_MIN_MODELED_WH floor was
    written for slots and let near-dark sections (a December 'morning' cell
    with ~10 Wh) train on pure noise."""
    state = BiasState()
    state = train_day_ahead_bias(
        state,
        [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MORNING,
                        measured_wh=12.0, modeled_wh=10.0)],
    )
    key = BiasState.cell_key(CLOUD_CLASS_CLEAR, DAY_PART_MORNING)
    assert key not in state.cells
    # Just above the section floor the same day trains normally.
    state = train_day_ahead_bias(
        state,
        [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MORNING,
                        measured_wh=40.0, modeled_wh=RLS_MIN_DAY_SECTION_MODELED_WH + 1.0)],
    )
    assert key in state.cells


def test_train_skips_unknown_class_or_part():
    state = BiasState()
    state = train_day_ahead_bias(
        state,
        [
            DayAheadSample(cloud_class="bogus", day_part=DAY_PART_MIDDAY,
                           measured_wh=1200.0, modeled_wh=1000.0),
            DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part="whenever",
                           measured_wh=1200.0, modeled_wh=1000.0),
        ],
    )
    assert state.cells == {}


def test_train_independent_cells():
    """Different (class, part) cells train independently."""
    state = BiasState()
    for _ in range(30):
        state = train_day_ahead_bias(state, [
            DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MORNING,
                           measured_wh=1300.0, modeled_wh=1000.0),
            DayAheadSample(cloud_class=CLOUD_CLASS_OVERCAST, day_part=DAY_PART_AFTERNOON,
                           measured_wh=800.0, modeled_wh=1000.0),
        ])
    assert state.get_bias(CLOUD_CLASS_CLEAR, DAY_PART_MORNING) == pytest.approx(1.3, abs=0.03)
    assert state.get_bias(CLOUD_CLASS_OVERCAST, DAY_PART_AFTERNOON) == pytest.approx(0.8, abs=0.03)


def test_train_numerical_stability_many_steps():
    """Long training run stays finite and in-band (covariance never explodes)."""
    state = BiasState()
    for i in range(500):
        # Noisy true bias 1.1 +/- small oscillation.
        noise = 0.05 * math.sin(i)
        state = train_day_ahead_bias(
            state,
            [DayAheadSample(cloud_class=CLOUD_CLASS_MIXED, day_part=DAY_PART_MIDDAY,
                            measured_wh=1000.0 * (1.1 + noise), modeled_wh=1000.0)],
        )
    cell = state.cells[BiasState.cell_key(CLOUD_CLASS_MIXED, DAY_PART_MIDDAY)]
    assert math.isfinite(cell.theta)
    assert math.isfinite(cell.covariance)
    assert cell.covariance > 0.0
    assert DAY_AHEAD_BIAS_MIN <= cell.clamped_theta() <= DAY_AHEAD_BIAS_MAX
    assert state.get_bias(CLOUD_CLASS_MIXED, DAY_PART_MIDDAY) == pytest.approx(1.1, abs=0.05)


def test_train_empty_samples_noop():
    state = BiasState(cells={"clear|midday": BiasCell(theta=1.2, covariance=5.0, n=4)})
    out = train_day_ahead_bias(state, [])
    assert out.cells == state.cells


def test_train_preserves_version():
    state = BiasState(version=1)
    out = train_day_ahead_bias(state, [
        DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                       measured_wh=1200.0, modeled_wh=1000.0)
    ])
    assert out.version == 1


def test_from_dict_discards_unknown_version(caplog):
    """SPEC §16.1: an unknown / FUTURE section version is discarded to the
    empty state with a warning — never guessed at (a v2 layout read by v1
    code would silently mis-train every cell)."""
    import logging

    blob = {
        "version": 99,
        "cells": {"clear|midday": {"theta": 1.4, "covariance": 5.0, "n": 50}},
    }
    with caplog.at_level(logging.WARNING):
        st = BiasState.from_dict(blob)
    assert st.cells == {}
    assert st.version == 1
    assert any("version" in r.message.lower() for r in caplog.records)
    # The current version round-trips untouched (no over-eager discard).
    ok = BiasState.from_dict(blob | {"version": 1})
    assert ok.cells["clear|midday"].theta == pytest.approx(1.4)


# --- reseed_day_ahead_bias (A4/FOR-4) --------------------------------------


def test_reseed_caps_n_and_reopens_covariance_keeps_theta():
    state = BiasState(
        cells={
            "clear|midday": BiasCell(theta=0.7, covariance=2e-8, n=100),
            "clear|morning": BiasCell(theta=1.4, covariance=1e-7, n=15),
        }
    )
    out = reseed_day_ahead_bias(state, n_cap=20)
    mid = out.cells["clear|midday"]
    morn = out.cells["clear|morning"]
    # n capped only where it exceeds the cap; theta preserved; covariance re-opened.
    assert mid.n == 20
    assert morn.n == 15  # already below the cap -> unchanged
    assert mid.theta == pytest.approx(0.7)
    assert morn.theta == pytest.approx(1.4)
    assert mid.covariance == pytest.approx(RLS_INIT_COVARIANCE)
    assert morn.covariance == pytest.approx(RLS_INIT_COVARIANCE)


def test_reseed_empty_state_is_noop():
    assert reseed_day_ahead_bias(BiasState(), n_cap=20).cells == {}


def test_reseed_does_not_mutate_input():
    state = BiasState(cells={"clear|midday": BiasCell(theta=0.7, covariance=2e-8, n=100)})
    reseed_day_ahead_bias(state, n_cap=20)
    assert state.cells["clear|midday"].n == 100
    assert state.cells["clear|midday"].covariance == pytest.approx(2e-8)


def test_reseed_reopened_cell_readapts_faster_than_steady_state():
    """The re-opened covariance is the whole point: one training step on a
    re-seeded (P0) cell moves theta far more than on a converged (tiny-P) cell."""
    sample = [DayAheadSample(cloud_class=CLOUD_CLASS_CLEAR, day_part=DAY_PART_MIDDAY,
                             measured_wh=1000.0, modeled_wh=1000.0)]
    converged = BiasState(cells={"clear|midday": BiasCell(theta=0.7, covariance=2e-8, n=100)})
    reseeded = reseed_day_ahead_bias(converged, n_cap=20)

    step_converged = train_day_ahead_bias(converged, sample).cells["clear|midday"].theta
    step_reseeded = train_day_ahead_bias(reseeded, sample).cells["clear|midday"].theta
    # Both start at theta 0.7 and see the same measured==modeled day (pulls toward
    # 1.0); the re-opened cell moves much closer in a single step.
    assert (step_reseeded - 0.7) > 10 * (step_converged - 0.7)


# --- apply_day_ahead_bias --------------------------------------------------


def test_apply_bias_neutral_when_untrained():
    state = BiasState()
    assert apply_day_ahead_bias(state, cloud_class=CLOUD_CLASS_CLEAR,
                                day_part=DAY_PART_MIDDAY, wh=500.0) == pytest.approx(500.0)


def test_apply_bias_scales_trained_cell():
    state = BiasState()
    for _ in range(30):
        state = train_day_ahead_bias(state, [
            DayAheadSample(cloud_class=CLOUD_CLASS_MIXED, day_part=DAY_PART_MORNING,
                           measured_wh=1200.0, modeled_wh=1000.0)
        ])
    out = apply_day_ahead_bias(state, cloud_class=CLOUD_CLASS_MIXED,
                               day_part=DAY_PART_MORNING, wh=1000.0)
    assert out == pytest.approx(1200.0, abs=20.0)


def test_apply_bias_nonfinite_wh_returns_zero():
    state = BiasState()
    assert apply_day_ahead_bias(state, cloud_class=CLOUD_CLASS_CLEAR,
                                day_part=DAY_PART_MIDDAY, wh=float("nan")) == 0.0


def test_apply_bias_never_negative():
    state = BiasState()
    assert apply_day_ahead_bias(state, cloud_class=CLOUD_CLASS_CLEAR,
                                day_part=DAY_PART_MIDDAY, wh=-50.0) == 0.0


def test_apply_bias_missing_cell_neutral():
    state = BiasState(cells={"clear|midday": BiasCell(theta=1.3, covariance=1.0, n=10)})
    # A different cell -> neutral.
    assert apply_day_ahead_bias(state, cloud_class=CLOUD_CLASS_FOG,
                                day_part=DAY_PART_AFTERNOON, wh=100.0) == pytest.approx(100.0)


# ===========================================================================
# Restart semantics: intraday scalar is never persisted (store contract).
# ===========================================================================


def test_intraday_has_no_persisted_state_type():
    """SPEC §9.4: the intraday scalar is transient. Assert there is no dataclass
    for it in types and that BiasState (the ONLY persisted FAST state) carries
    day-ahead cells only — never an intraday field."""
    import balcony_solar_forecast.core.types as types_mod

    # No 'IntradayState'-like persisted type exists.
    assert not hasattr(types_mod, "IntradayState")
    # BiasState fields are exactly the day-ahead RLS cells + version.
    fields = set(BiasState.__dataclass_fields__.keys())
    assert fields == {"cells", "version"}
    assert "scalar" not in fields
    assert "intraday" not in fields


# ---------------------------------------------------------------------------
# day_ahead_factor: continuous (blended) application across day-part boundaries
# ---------------------------------------------------------------------------


def _trained_state():
    """A bias state with DISTINCT trained cells for CLOUD_CLASS_MIXED.

    morning 1.3, midday 0.8, afternoon 1.0 (all >= RLS_MIN_SAMPLES trained
    days, so get_bias returns the clamped theta, not neutral).
    """
    key = BiasState.cell_key
    return BiasState(
        cells={
            key(CLOUD_CLASS_MIXED, DAY_PART_MORNING): BiasCell(
                theta=1.3, n=RLS_MIN_SAMPLES
            ),
            key(CLOUD_CLASS_MIXED, DAY_PART_MIDDAY): BiasCell(
                theta=0.8, n=RLS_MIN_SAMPLES
            ),
            key(CLOUD_CLASS_MIXED, DAY_PART_AFTERNOON): BiasCell(
                theta=1.0, n=RLS_MIN_SAMPLES
            ),
        }
    )


def test_day_ahead_factor_pure_away_from_boundaries():
    # Well inside a day part -> exactly the pure per-part get_bias.
    state = _trained_state()
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=8, local_minute=0
    ) == pytest.approx(1.3)
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=12, local_minute=0
    ) == pytest.approx(0.8)
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=16, local_minute=0
    ) == pytest.approx(1.0)


def test_day_ahead_factor_blends_50_50_at_the_boundary():
    # Exactly at 10:00 -> mean of the morning (1.3) and midday (0.8) cells.
    state = _trained_state()
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=10, local_minute=0
    ) == pytest.approx(0.5 * (1.3 + 0.8))
    # And at 14:00 -> mean of midday (0.8) and afternoon (1.0).
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=14, local_minute=0
    ) == pytest.approx(0.5 * (0.8 + 1.0))


def test_day_ahead_factor_has_no_hard_step_across_the_boundary():
    # The whole point: sampling every 15 min across the 10:00 boundary, no two
    # adjacent slots jump by more than a small ramp increment (vs the 0.5 cliff
    # the pure per-part step produced between 09:45 and 10:00).
    state = _trained_state()
    tod = []
    for hour in (9, 10):
        for minute in (0, 15, 30, 45):
            tod.append((hour, minute))
    factors = [
        day_ahead_factor(
            state, cloud_class=CLOUD_CLASS_MIXED,
            local_hour=h, local_minute=m,
        )
        for h, m in tod
    ]
    steps = [abs(factors[i + 1] - factors[i]) for i in range(len(factors) - 1)]
    # The ramp is (1.3-0.8) over the 90-min transition -> ~0.083 per 15 min;
    # every adjacent step must stay well under the old 0.5 cliff.
    assert max(steps) < 0.1
    # Monotone decreasing across the morning->midday ramp (1.3 down to 0.8).
    assert factors == sorted(factors, reverse=True)


def test_day_ahead_factor_neutral_when_cells_untrained():
    # An unseen cloud class -> both blended cells are neutral -> neutral, at a
    # boundary and away from it alike (no fabricated correction).
    state = _trained_state()
    for hour in (8, 10, 12, 14, 16):
        assert day_ahead_factor(
            state, cloud_class=CLOUD_CLASS_FOG, local_hour=hour
        ) == pytest.approx(DAY_AHEAD_BIAS_NEUTRAL)


def test_day_ahead_factor_stays_in_band_and_never_raises():
    # A convex blend of two in-band cells stays in [MIN, MAX]; junk inputs are
    # coerced, never raise.
    state = _trained_state()
    for hour in range(0, 24):
        for minute in (0, 30):
            f = day_ahead_factor(
                state, cloud_class=CLOUD_CLASS_MIXED,
                local_hour=hour, local_minute=minute,
            )
            assert DAY_AHEAD_BIAS_MIN - 1e-9 <= f <= DAY_AHEAD_BIAS_MAX + 1e-9
    # coercion of out-of-range / bad inputs
    assert day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=99, local_minute=-5
    ) == pytest.approx(day_ahead_factor(
        state, cloud_class=CLOUD_CLASS_MIXED, local_hour=3, local_minute=0
    ))


# ===========================================================================
# day_part_for_solar / day_ahead_factor_solar (v0.19: SOLAR-time binning)
# ===========================================================================


def test_day_part_for_solar_boundaries():
    # Morning is inclusive of the negative boundary, afternoon of the positive;
    # the open interval in between is midday. Symmetric about solar noon (0).
    hw = MIDDAY_SOLAR_HALFWIDTH_H
    assert day_part_for_solar(-hw - 1.0) == DAY_PART_MORNING
    assert day_part_for_solar(-hw) == DAY_PART_MORNING
    assert day_part_for_solar(-hw + 0.01) == DAY_PART_MIDDAY
    assert day_part_for_solar(0.0) == DAY_PART_MIDDAY
    assert day_part_for_solar(hw - 0.01) == DAY_PART_MIDDAY
    assert day_part_for_solar(hw) == DAY_PART_AFTERNOON
    assert day_part_for_solar(hw + 1.0) == DAY_PART_AFTERNOON


def test_day_part_for_solar_non_finite_safe():
    # NaN / bad input coerces to midday (neutral-ish), never raises.
    assert day_part_for_solar(float("nan")) == DAY_PART_MIDDAY
    assert day_part_for_solar("nope") == DAY_PART_MIDDAY  # type: ignore[arg-type]


def test_day_ahead_factor_solar_pure_away_from_boundaries():
    # Well inside a solar day part -> exactly the pure per-part get_bias.
    state = _trained_state()
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=-4.0
    ) == pytest.approx(1.3)
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=0.0
    ) == pytest.approx(0.8)
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=4.0
    ) == pytest.approx(1.0)


def test_day_ahead_factor_solar_blends_50_50_at_the_boundary():
    # Exactly at the morning/midday boundary (-halfwidth) -> mean of the two.
    state = _trained_state()
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED,
        hours_from_noon=-MIDDAY_SOLAR_HALFWIDTH_H,
    ) == pytest.approx(0.5 * (1.3 + 0.8))
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED,
        hours_from_noon=MIDDAY_SOLAR_HALFWIDTH_H,
    ) == pytest.approx(0.5 * (0.8 + 1.0))


def test_day_ahead_factor_solar_has_no_hard_step_across_the_boundary():
    # Sampling densely across the morning->midday boundary, no adjacent pair
    # jumps by more than a small ramp increment (the whole point of the blend).
    state = _trained_state()
    xs = [-MIDDAY_SOLAR_HALFWIDTH_H - 1.0 + 0.05 * i for i in range(0, 60)]
    factors = [
        day_ahead_factor_solar(
            state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=x
        )
        for x in xs
    ]
    steps = [abs(factors[i + 1] - factors[i]) for i in range(len(factors) - 1)]
    assert max(steps) < 0.05
    # Monotone decreasing across the morning(1.3)->midday(0.8) ramp.
    assert factors == sorted(factors, reverse=True)


def test_day_ahead_factor_solar_neutral_and_in_band():
    # Unseen cloud class -> neutral everywhere; a trained blend stays in band.
    state = _trained_state()
    for h in (-4.0, -MIDDAY_SOLAR_HALFWIDTH_H, 0.0, MIDDAY_SOLAR_HALFWIDTH_H, 4.0):
        assert day_ahead_factor_solar(
            state, cloud_class=CLOUD_CLASS_FOG, hours_from_noon=h
        ) == pytest.approx(DAY_AHEAD_BIAS_NEUTRAL)
    for i in range(-120, 121):
        f = day_ahead_factor_solar(
            state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=i / 10.0
        )
        assert DAY_AHEAD_BIAS_MIN - 1e-9 <= f <= DAY_AHEAD_BIAS_MAX + 1e-9
    # Non-finite input coerces (treated as solar noon), never raises.
    assert day_ahead_factor_solar(
        state, cloud_class=CLOUD_CLASS_MIXED, hours_from_noon=float("nan")
    ) == pytest.approx(0.8)


@pytest.mark.parametrize(("visibility", "low", "month", "expected"), [
    (False, 0, 7, "clear"),
    (-1, 0, 7, "clear"),
    (0, 0, 7, "fog"),
    (999, 0, 7, "fog"),
    (1000, 0, 7, "clear"),
    (None, 85, 10, "clear"),
    (None, 86, 9, "clear"),
    (None, 86, 10, "fog"),
    (None, 86, 2, "fog"),
    (None, 86, 3, "clear"),
])
def test_fog_edges_override_sunny_irradiance_only_inside_the_contract(visibility, low, month, expected):
    # A sunny weather grid point must not override local fog evidence.
    assert classify_cloud(cloud_low=low, cloud_mid=0, cloud_high=0, month=month,
                          visibility_m=visibility, ghi=750, elevation_deg=45) == expected


@pytest.mark.parametrize(("elevation", "index", "expected"), [
    (4.999, .65, "overcast"),
    (5, .65, "clear"),
    (5, .64999, "mixed"),
    (5, .30001, "mixed"),
    (5, .30, "overcast"),
])
def test_exact_clear_sky_cutoffs_and_elevation_switch(monkeypatch, elevation, index, expected):
    from balcony_solar_forecast.core import bias

    # Inject the ratio, avoiding rounding in the irradiance-to-index conversion.
    monkeypatch.setattr(bias, "clear_sky_index", lambda ghi, angle: index)
    assert classify_cloud(cloud_low=100, cloud_mid=0, cloud_high=0, visibility_m=None,
                          month=6, ghi=50, elevation_deg=elevation) == expected


def test_missing_cloud_layer_keeps_other_layers_and_real_fog():
    def classify(low=0, mid=0, high=0, visibility=None):
        return classify_cloud(cloud_low=low, cloud_mid=mid, cloud_high=high,
                              visibility_m=visibility, month=6)

    assert classify(low=float("inf")) == "clear"
    assert classify(mid=float("nan"), high=50) == "mixed"
    assert classify(low=float("nan"), mid=100) == "overcast"
    assert classify(high=float("-inf"), visibility=0) == "fog"


def test_step_limit_preserves_cold_start_rejections_and_uncertainty():
    sample = DayAheadSample("fog", "midday", measured_wh=1400, modeled_wh=1000)
    key = "fog|midday"
    for n in (0, 1, 2, 3, 300):
        start = BiasState({key: BiasCell(theta=.5, n=n)})
        baseline = train_day_ahead_bias(start, [sample]).cells[key]
        candidate = train_day_ahead_bias(start, [sample], limit_updates=True).cells[key]
        assert baseline.theta == pytest.approx(1.4, abs=.001)
        assert candidate.theta == pytest.approx(.65 if n >= 3 else baseline.theta)
        assert candidate.covariance == baseline.covariance
        assert candidate.n == baseline.n == n + 1
        assert start.cells[key].theta == .5
        rejected = [DayAheadSample("fog", "midday", y, x) for y, x in (
            (0., RLS_MIN_DAY_SECTION_MODELED_WH), (-1., 1000.), (math.nan, 1000.),
        )]
        assert train_day_ahead_bias(start, rejected, limit_updates=True) == start


def test_repeated_evidence_moves_limited_anchor_up_to_global_limit():
    key = "fog|midday"
    state = BiasState({key: BiasCell(theta=.5, n=20)})
    sample = DayAheadSample("fog", "midday", measured_wh=3000, modeled_wh=1000)
    for expected in (.65, .80, .95, 1.10, 1.25, 1.40, 1.50, 1.50):
        state = train_day_ahead_bias(state, [sample], limit_updates=True)
        assert state.cells[key].theta == pytest.approx(expected)
