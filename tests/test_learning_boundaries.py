"""Regression cases for learning evidence, rollback scope and DC/AC separation."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast._actuals import _actuals_from_stats
from custom_components.balcony_solar_forecast._forecast_payload import (
    _quantile_curves_ac,
    quantile_curves,
)
from custom_components.balcony_solar_forecast.core.bias import (
    IntradaySample,
    compute_intraday_scalar,
)
from custom_components.balcony_solar_forecast.core.bootstrap_build import (
    BootstrapAccumulator,
    build_bootstrap_json,
)
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    DriftState,
    ForecastResult,
    InverterCalState,
    InverterGroup,
    IssuedSnapshot,
    LearnerConfig,
    LearnerSnapshot,
    QuantileState,
    ShademapBin,
    ShademapState,
)
from tests.helpers.coordinator import _make_coordinator


def test_bootstrap_preserves_bias_theta_and_covariance():
    coord = _make_coordinator()
    acc = BootstrapAccumulator(bias={"clear|midday": BiasCell(theta=1.08, covariance=0.25, n=7)})
    expected = {"clear|midday": {"theta": 1.08, "covariance": 0.25, "n": 7}}

    payload = build_bootstrap_json(acc, coord._site)

    assert payload["bias_state"]["cells"] == expected
    assert BiasState.from_dict(payload["bias_state"]).cells["clear|midday"] == BiasCell(
        theta=1.08, covariance=0.25, n=7,
    )


def test_intraday_meter_spike_matches_sample_at_upper_ratio_limit():
    now = datetime(2026, 6, 21, 12, tzinfo=UTC)
    healthy = [
        IntradaySample(at=now - timedelta(minutes=15 * slots_ago),
                       measured_kc=1.0, modeled_kc=1.0, modeled_wh=100.0)
        for slots_ago in range(1, 11)
    ]
    capped = IntradaySample(at=now, measured_kc=2.5, modeled_kc=1.0, modeled_wh=100.0)
    # For equal energies the ten prior weights form a geometric series
    # with a 90-minute time constant. Only the newest ratio exceeds one.
    from math import exp

    decay = exp(-15 / 90)
    expected = 1 + 1.5 * (1 - decay) / (1 - decay ** 11)
    assert compute_intraday_scalar([*healthy, capped], now=now) == pytest.approx(expected)

    # The capped input still changes the estimate and stays below the output limit.
    assert 1.0 < expected < 2.5
    spike = replace(capped, measured_kc=100.0)
    assert compute_intraday_scalar([*healthy, spike], now=now) == pytest.approx(expected)


@pytest.mark.parametrize(("dc_at_first_inverter", "samples"), [(400.0, 0), (399.0, 1)])
async def test_eta_calibration_checks_each_inverter_at_its_clip_threshold(
    dc_at_first_inverter, samples,
):
    coord = _make_coordinator()
    coord._site = replace(coord._site, ac_actual_entity="sensor.site_ac", groups=(
        InverterGroup("first", ("M1",), 400.0, 0.9),
        InverterGroup("second", ("M2",), 800.0, 0.9),
    ))
    day = date(2026, 7, 5)
    stamp = "2026-07-05T12:00:00+00:00"
    coord._store.hourly_actuals[day.isoformat()] = {
        "M1": {stamp: dc_at_first_inverter}, "M2": {stamp: 100.0},
    }

    async def read_ac(_day):
        return {stamp: 0.96 * (dc_at_first_inverter + 100.0)}

    coord._async_read_ac_actuals = read_ac
    await coord._train_inverter_cal(day)

    # At exactly 360 W calculated AC, the first 400 W inverter has reached 90%.
    # The second inverter has ample reserve and the whole-site ratio is valid.
    assert coord._store.get_inverter_cal_state().n == samples
    assert coord._inverter_cal_state.n == samples


def test_night_hours_cannot_replace_one_missing_daylight_hour():
    day = date(2026, 6, 21)
    midnight = datetime(2026, 6, 21, tzinfo=UTC)
    daylight = {midnight + timedelta(hours=hour) for hour in range(10, 13)}
    missing = midnight + timedelta(hours=12)
    night = [midnight + timedelta(hours=hour) for hour in range(6)]
    rows = [{"start": hour.timestamp(), "mean": 100.0 + hour.hour if hour in daylight else 0.0}
            for hour in sorted([*(daylight - {missing}), *night])]
    kwargs = {
        "expected_daylight_hours": len(daylight),
        "expected_daylight_hour_keys": {hour.isoformat() for hour in daylight},
        "day": day,
    }

    assert _actuals_from_stats({"sensor.p": rows}, {"P": "sensor.p"}, **kwargs) == ({}, {})

    rows.append({"start": missing.timestamp(), "mean": 112.0})
    daily, hourly = _actuals_from_stats({"sensor.p": rows}, {"P": "sensor.p"}, **kwargs)
    assert daily == {"P": 333.0}
    assert hourly["P"][missing.isoformat()] == 112.0


def test_new_config_fingerprint_resets_comparison_evidence_only(monkeypatch):
    coord = _make_coordinator()
    store = coord._store
    iso = "2026-06-21"
    issued = IssuedSnapshot(issued_at=f"{iso}T00:00:00+00:00", status="fresh").to_dict()
    store.issued[iso] = issued.copy()
    store.actuals[iso] = {"M1": 125.0}
    store.hourly_actuals[iso] = {"M1": {f"{iso}T12:00:00+00:00": 125.0}}
    snapshot = LearnerSnapshot(f"{iso}T00:00:00+00:00", BiasState(), ShademapState())
    store.push_snapshot(snapshot)
    before_store = (store.issued, store.actuals, store.hourly_actuals, store.get_snapshots())

    expected_store = deepcopy(before_store)
    coord._quantile_state = QuantileState(bins={"clear|midday": [[iso, 0.9]]})
    coord._drift_state = DriftState(
        daily_mae={iso: {"raw": 10.0, "corrected": 15.0}},
        loss_evidence={iso: {"day_ahead": True}},
        slow_disabled=True, day_ahead_disabled=True, day_ahead_loss_streak=3,
        collapse_frozen_date=iso,
    )
    store.set_config_fingerprint("previous-geometry")
    store.set_quantile_state(coord._quantile_state)
    store.set_drift_state(coord._drift_state)
    monkeypatch.setattr(coord, "_raise_repair_issue", lambda *_: None)

    coord._reconcile_config_fingerprint()

    expected_drift = DriftState(slow_disabled=True, day_ahead_disabled=True)
    assert store.get_quantile_state() == coord._quantile_state == QuantileState()
    assert store.get_drift_state() == coord._drift_state == expected_drift
    assert (store.issued, store.actuals, store.hourly_actuals, store.get_snapshots()) == expected_store


async def test_rollback_restores_only_the_three_persisted_forecast_learners(monkeypatch):
    coord = _make_coordinator()
    snapshot = LearnerSnapshot(
        "2026-06-21T00:00:00+00:00",
        BiasState(cells={"clear|midday": BiasCell(theta=1.04, covariance=0.1, n=12)}),
        ShademapState(channels={"M1": {"1:1:0": ShademapBin(tau=0.75, n=7)}}),
        QuantileState(bins={"clear|midday": [["2026-06-20", 0.89]]}),
    )
    coord._store.push_snapshot(snapshot)
    eta = InverterCalState(eta=0.96, n=40)
    learner_config = LearnerConfig(fast_enabled=False, slow_enabled=False)
    drift = DriftState(day_ahead_disabled=True)
    coord._learner_config = learner_config
    coord._drift_state = drift
    coord._inverter_cal_state = eta
    coord._store.set_inverter_cal_state(eta)
    coord._intraday_scalar = 1.3

    async def refresh():
        pass

    monkeypatch.setattr(coord, "async_request_refresh", refresh)

    await coord.async_rollback_learners()

    assert coord._store.get_bias_state() == coord._bias_state == snapshot.bias
    assert coord._store.get_shademap_state() == coord._shademap_state == snapshot.shademap
    assert coord._store.get_quantile_state() == coord._quantile_state == snapshot.quantile
    assert coord._store.get_inverter_cal_state() == coord._inverter_cal_state == eta
    assert coord._intraday_scalar == 1.3
    assert coord._learner_config == learner_config
    assert coord._drift_state == drift


def test_changing_only_ac_band_output_preserves_dc_band_payload():
    start = datetime(2026, 6, 21, 12, tzinfo=UTC)
    key = start.isoformat()
    result = ForecastResult(
        slot_starts=(start,), total_watts=(200.0,), hourly_wh={key: 50.0}, plane_results=(),
        p10_watts=(120.0,), p50_watts=(200.0,), p90_watts=(300.0,),
        ac_p90_watts=(240.0,), ac_p90_hourly_wh={key: 60.0},
    )
    changed_ac = replace(result, ac_p90_watts=(200.0,), ac_p90_hourly_wh={key: 50.0})

    assert _quantile_curves_ac(result, [key])["p90"] == {key: 60.0}
    assert _quantile_curves_ac(changed_ac, [key])["p90"] == {key: 50.0}
    assert quantile_curves(result) == quantile_curves(changed_ac) == {
        "p10": {key: 30.0}, "p50": {key: 50.0}, "p90": {key: 75.0},
    }
