"""Archived forecasts train the current stack only on a compatible basis."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock

import pytest

from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD
from custom_components.balcony_solar_forecast.core.provenance import (
    MODEL_CONTRACT,
    digest,
)
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    DayScore,
    DriftState,
    IssuedSnapshot,
    QuantileState,
    ScoreboardState,
    WeatherSeries,
    WeatherSlot,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.store import FakeStore

DAY = date(2026, 7, 1)
ISO = DAY.isoformat()
NOW = datetime(2026, 7, 2, 1, 30, tzinfo=UTC)
HOURS = tuple(f"{ISO}T{hour:02d}:00:00+00:00" for hour in range(24))
MIDDAY = HOURS[12]
BINDINGS = {"M1": "sensor.m1", "M2": "sensor.m2"}
DAILY = {"M1": 240.0, "M2": 240.0}
HOURLY = {plane: dict.fromkeys(HOURS, 0.0) | {MIDDAY: wh} for plane, wh in DAILY.items()}


def _issued(config_sha256, model_contract):
    curve = dict.fromkeys(HOURS, 0.0) | {MIDDAY: 600.0}
    return IssuedSnapshot(
        issued_at=f"{ISO}T01:00:00+00:00", status="fresh",
        raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=HOURS, weather_day_complete=True,
        per_plane_daily_wh={name: {"raw": 300.0, "corrected": 300.0} for name in DAILY},
        leading_edge_forecast_known=True,
        provenance={key: value for key, value in (
            ("config_sha256", config_sha256), ("model_contract", model_contract),
            ("learner_sha256", "b" * 64), ("weather_sha256", "c" * 64),
        ) if value is not None},
    ).to_dict()


@pytest.mark.parametrize("basis", ["changed_profile", "changed_model", "same", "legacy"])
async def test_nightly_catchup_uses_issued_compatibility_only_for_forecast_learners(monkeypatch, basis):
    coord = _make_coordinator()
    coord.data = None
    coord._site = replace(coord._site, ac_actual_entity="sensor.ac")
    previous = coord._config_fingerprint()
    config_hash = digest(previous)
    contract = MODEL_CONTRACT
    if basis == "changed_profile":
        # Reconcile a real geometry change, which clears pre-existing quantiles.
        coord._store.set_config_fingerprint(previous)
        coord._quantile_state = QuantileState(bins={"clear|midday": [["2026-06-30", 0.9]]})
        first, second = coord._site.planes
        coord._site = replace(coord._site, planes=(replace(first, tilt_deg=45), second))
        monkeypatch.setattr(coord, "_raise_repair_issue", Mock())
        coord._reconcile_config_fingerprint()
        assert coord._quantile_state == QuantileState()
    elif basis == "changed_model":
        contract = "older-model-contract"
    elif basis == "legacy":
        config_hash = contract = None

    archived = _issued(config_hash, contract)
    coord._store.record_issued(ISO, archived)
    coord._store.record_verified_actuals(ISO, DAILY, HOURLY, bindings=BINDINGS)
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])
    reads = []

    async def read_dc(day):
        reads.append(day)
        return DAILY, HOURLY

    async def read_ac(_):
        return {MIDDAY: 432.0}

    monkeypatch.setattr(coord, "_read_actuals_safe", read_dc)
    monkeypatch.setattr(coord, "_async_read_ac_actuals", read_ac)
    shademap = Mock(wraps=coord._train_shademap)
    bias = Mock(wraps=coord._train_day_ahead)
    rollback = Mock(wraps=coord._maybe_push_rollback_snapshot)
    monkeypatch.setattr(coord, "_train_shademap", shademap)
    monkeypatch.setattr(coord, "_train_day_ahead", bias)
    monkeypatch.setattr(coord, "_maybe_push_rollback_snapshot", rollback)

    await coord._async_nightly_job(NOW)

    if basis.startswith("changed"):
        assert not coord._quantile_state.bins
        assert not coord._store.is_day_trained(ISO)
        assert ISO not in coord._drift_state.daily_mae
        shademap.assert_not_called()
        bias.assert_not_called()
        rollback.assert_not_called()
    else:
        entries, = coord._quantile_state.bins.values()
        assert entries[0] == [ISO, pytest.approx(0.8)]
        assert coord._store.is_day_trained(ISO)
        assert ISO in coord._drift_state.daily_mae
        shademap.assert_called_once()
        bias.assert_called_once()
        rollback.assert_called_once()

    score = coord._scoreboard_state.days[ISO]
    assert score.engine_kwh == pytest.approx(0.6)
    assert score.measured_kwh == pytest.approx(0.48)
    assert coord._inverter_cal_state.eta == pytest.approx(0.9)
    assert coord._inverter_cal_state.n == 1
    assert coord._store.get_issued(ISO) == archived

    await coord._async_nightly_job(NOW + timedelta(hours=1))

    assert reads == []
    assert coord._scoreboard_state.days[ISO] == score
    assert coord._inverter_cal_state.n == 1


async def test_nightly_refresh_cannot_reapply_drift_for_a_stale_issued_configuration(monkeypatch):
    coord = _make_coordinator()
    coord.data = {"status": "stale", DATA_KEY_SCOREBOARD: coord._scoreboard_summary()}
    coord.last_update_success = False
    listener = Mock()
    monkeypatch.setattr(coord, "async_update_listeners", listener)
    coord._store.record_issued(ISO, _issued("a" * 64, MODEL_CONTRACT))
    partial = {plane: {hour: wh for hour, wh in samples.items() if hour != HOURS[0]}
               for plane, samples in HOURLY.items()}
    coord._store.record_verified_actuals(ISO, DAILY, partial, bindings=BINDINGS)
    coord._store.mark_day_trained(ISO)
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])

    async def read_dc(_):
        return DAILY, HOURLY

    monkeypatch.setattr(coord, "_read_actuals_safe", read_dc)

    await coord._async_nightly_job(NOW)

    assert coord._store.get_hourly_actuals(ISO) == HOURLY
    assert coord._scoreboard_state.days[ISO].engine_kwh == pytest.approx(0.6)
    summary = coord.data[DATA_KEY_SCOREBOARD]
    assert summary["newest_scored_date"] == ISO
    assert summary["last_checked_day"] == {
        "date": ISO, "outcome": "scored", "reason": None, "missing_hours": None,
    }
    assert coord._store.get_scoreboard_state().last_check is not None
    assert coord._store.get_scoreboard_state().last_check.date == ISO
    listener.assert_called_once_with()
    assert ISO not in coord._drift_state.daily_mae
    assert ISO not in coord._drift_state.loss_evidence


async def test_legacy_forecast_stays_unconsumed_after_reconfigured_entry_restarts(monkeypatch):
    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    await store.async_load()
    before = _make_coordinator(store)
    before._reconcile_config_fingerprint()
    before._quantile_state = QuantileState(bins={"clear|midday": [["2026-06-30", 0.9]]})
    before._persist_quantile_state()
    store.record_issued(ISO, _issued(None, MODEL_CONTRACT))
    store.record_verified_actuals(ISO, DAILY, HOURLY, bindings=BINDINGS)

    after = _make_coordinator(store)
    after._learner_states_loaded = False
    after._load_learner_states()
    assert after._quantile_state == before._quantile_state
    after._site = replace(after._site, albedo=0.3)
    monkeypatch.setattr(after, "_raise_repair_issue", Mock())
    after._reconcile_config_fingerprint()
    assert after._quantile_state == QuantileState()
    await store.async_flush()

    reloaded = ForecastStore(None, "entry", store=FakeStore(backend.saved))
    await reloaded.async_load()
    restarted = _make_coordinator(reloaded)
    restarted._site = after._site
    restarted.data = None
    restarted._learner_states_loaded = False
    await restarted.async_prime_from_store()
    monkeypatch.setattr(restarted, "_catchup_days", lambda _: [DAY])

    await restarted._async_nightly_job(NOW)

    assert not restarted._quantile_state.bins
    assert not reloaded.is_day_trained(ISO)
    assert restarted._scoreboard_state.days[ISO].engine_kwh == pytest.approx(0.6)


@pytest.mark.parametrize("view", ["mae_and_bias", "collapse_freeze"])
@pytest.mark.parametrize("changed", [True, False])
async def test_reconciled_config_scopes_active_drift_to_current_geometry(monkeypatch, changed, view):
    coord = _make_coordinator()
    coord.data = None
    monkeypatch.setattr("custom_components.balcony_solar_forecast.coordinator.dt_util.utcnow", lambda: NOW)
    coord._reconcile_config_fingerprint()

    yesterday = (DAY - timedelta(days=1)).isoformat()
    historical = DayScore(yesterday, "clear", 0.4, 0.5, 0.1)
    coord._scoreboard_state = ScoreboardState(days={yesterday: historical})
    coord._persist_scoreboard_state()
    coord._drift_state = DriftState(
        daily_mae={yesterday: {"raw": 25.0, "corrected": 45.0, "corrected_daily_bias": -90.0}},
        slow_disabled=True, day_ahead_disabled=True, fast_disabled=True,
        collapse_frozen_date=NOW.date().isoformat(),
    )
    coord._persist_drift_state()
    if changed:
        coord._site = replace(coord._site, albedo=0.3)
    monkeypatch.setattr(coord, "_raise_repair_issue", Mock())

    coord._reconcile_config_fingerprint()

    if view == "mae_and_bias":
        expected = {} if changed else {"raw": 25.0, "corrected": 45.0, "corrected_bias": -90.0}
        assert coord._latest_drift_mae() == expected
        assert coord._store.get_drift_state().daily_mae == coord._drift_state.daily_mae
    else:
        expected = None if changed else NOW.date().isoformat()
        assert coord._slow_frozen() is not changed
        assert coord._store.get_drift_state().collapse_frozen_date == expected
    assert coord._drift_state.slow_disabled
    assert coord._drift_state.day_ahead_disabled
    assert coord._drift_state.fast_disabled
    assert coord._store.get_scoreboard_state().days == {yesterday: historical}

    if changed:
        coord._store.record_issued(ISO, _issued(digest(coord._config_fingerprint()), MODEL_CONTRACT))
        coord._store.record_verified_actuals(ISO, DAILY, HOURLY, bindings=BINDINGS)
        monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])
        await coord._async_nightly_job(NOW)

        assert coord._store.is_day_trained(ISO)
        assert coord._latest_drift_mae()["corrected_bias"] == pytest.approx(120.0)
        assert coord._scoreboard_state.days[yesterday] == historical


@pytest.mark.parametrize("provenance", [
    {"config_sha256": "bad-digest"},
    {"config_sha256": None},
    {"model_contract": "invalid/model"},
    [],
])
async def test_malformed_identity_is_ineligible_after_store_reload(monkeypatch, provenance):
    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    await store.async_load()
    archived = _issued(None, None)
    archived["provenance"] = provenance
    store.record_issued(ISO, archived)
    store.record_verified_actuals(ISO, DAILY, HOURLY, bindings=BINDINGS)
    await store.async_flush()
    restored = ForecastStore(None, "entry", store=FakeStore(backend.saved))
    await restored.async_load()
    coord = _make_coordinator(restored)
    coord.data = None
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])

    await coord._async_nightly_job(NOW)

    assert not restored.is_day_trained(ISO)
    assert not coord._quantile_state.bins
    assert coord._scoreboard_state.days[ISO].engine_kwh == pytest.approx(0.6)
    assert restored.get_issued(ISO) == archived


async def test_upgrade_with_same_site_withdraws_stale_drift_verdicts_before_new_loss(monkeypatch):
    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    await store.async_load()
    original = _make_coordinator(store)
    fingerprint = original._config_fingerprint()
    store.set_config_fingerprint(fingerprint)
    config_hash = digest(fingerprint)
    stale_days = [(DAY - timedelta(days=offset)).isoformat() for offset in range(1, 7)]
    compatible = (DAY - timedelta(days=8)).isoformat()
    compatible_mae = {"raw": 10.0, "corrected": 5.0}
    all_mae = dict.fromkeys(stale_days, {"raw": 20.0, "corrected": 120.0})
    store.set_drift_state(DriftState(
        daily_mae=all_mae | {compatible: compatible_mae},
        loss_evidence=dict.fromkeys(stale_days, {"day_ahead": True}) | {
            compatible: {"day_ahead": False},
        },
        day_ahead_loss_streak=6, fast_loss_streak=6,
        collapse_frozen_date=ISO,
    ))
    for stale in stale_days:
        store.record_issued(stale, _issued(config_hash, "older-model-contract"))
    store.record_issued(compatible, _issued(config_hash, MODEL_CONTRACT))
    archive = _issued(config_hash, MODEL_CONTRACT)
    archive["corrected_hourly_wh"][MIDDAY] = 900.0  # one genuine new loss
    store.record_issued(ISO, archive)
    store.record_verified_actuals(ISO, DAILY, HOURLY, bindings=BINDINGS)
    await store.async_flush()

    restored = ForecastStore(None, "entry", store=FakeStore(backend.saved))
    await restored.async_load()
    coord = _make_coordinator(restored)
    coord.data = None
    coord._learner_states_loaded = False
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])
    monkeypatch.setattr(coord, "_raise_repair_issue", Mock())

    await coord.async_prime_from_store()
    await coord._async_nightly_job(NOW)

    state = restored.get_drift_state()
    assert not state.day_ahead_disabled
    assert state.day_ahead_loss_streak == 1
    assert state.loss_evidence == {compatible: {"day_ahead": False}, ISO: {"day_ahead": True}}
    assert set(state.daily_mae) == {compatible, ISO}
    assert state.daily_mae[compatible] == compatible_mae
    assert state.collapse_frozen_date is None


@pytest.mark.parametrize("change", ["slow_option", "day_ahead_option", "slow_drift", "day_ahead_drift"])
async def test_archive_survives_reload_but_cannot_train_after_correction_change(monkeypatch, change):
    from custom_components.balcony_solar_forecast.const import (
        CONF_DAY_AHEAD_BIAS_ENABLED,
        CONF_SLOW_LEARNER_ENABLED,
    )

    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    await store.async_load()
    original = _make_coordinator(store)
    original.rebuild_learner_config()
    original._bias_state = BiasState(cells={"clear|midday": BiasCell(theta=0.8, n=99)})
    midnight = datetime.combine(DAY, datetime.min.time(), UTC)
    starts = [midnight + timedelta(minutes=15 * i) for i in range(96)]
    weather = WeatherSeries(tuple(
        WeatherSlot(start, 800, 700, 150, 20) if start.hour == 12 else WeatherSlot(start, 0, 0, 0, 20)
        for start in starts
    ))
    generation = await original._compute(weather, midnight)
    result = generation.result
    original._generation = generation
    original.data = original._build_data(result, result.hourly_wh, midnight, "fresh", timedelta(), generation=generation)
    original.data["issued_at"] = midnight.isoformat()
    await original._snapshot_issued(DAY)
    archived = store.get_issued(ISO)
    assert archived["corrected_hourly_wh"][MIDDAY] < archived["raw_hourly_wh"][MIDDAY]
    observed = {module: values["corrected_wh"][MIDDAY] * 0.8
                for module, values in archived["per_plane"].items()}
    curves = {module: dict.fromkeys(HOURS, 0.0) | {MIDDAY: wh} for module, wh in observed.items()}
    store.record_verified_actuals(ISO, observed, curves, bindings=BINDINGS)
    store.set_quantile_state(QuantileState(bins={"clear|midday": [["2026-06-30", 0.9]]}))
    if change.endswith("_drift"):
        # Auto-disable has already reopened the quantile ring.
        flags = {"slow_disabled": True} if change == "slow_drift" else {"day_ahead_disabled": True}
        store.set_drift_state(replace(store.get_drift_state(), **flags))
        store.set_quantile_state(QuantileState())
    await store.async_flush()

    restored = ForecastStore(None, "entry", store=FakeStore(backend.saved))
    await restored.async_load()
    assert restored.get_issued(ISO)["forecast_regime_by_hour"][MIDDAY] == "clear"
    coord = _make_coordinator(restored)
    coord.data = None
    if change.endswith("_option"):
        flag = CONF_SLOW_LEARNER_ENABLED if change == "slow_option" else CONF_DAY_AHEAD_BIAS_ENABLED
        coord.entry.options = {flag: False}
    coord._learner_states_loaded = False
    monkeypatch.setattr(coord, "_raise_repair_issue", Mock())
    await coord.async_prime_from_store()
    assert coord._quantile_state == QuantileState()
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [DAY])
    monkeypatch.setattr(coord, "_raise_repair_issue", Mock())

    await coord._async_nightly_job(NOW)
    coord._train_quantiles_day(DAY)
    coord._update_drift(ISO, archived, observed)

    assert coord._quantile_state == QuantileState()
    assert not restored.is_day_trained(ISO)
    assert ISO not in coord._drift_state.daily_mae
    assert coord._scoreboard_state.days[ISO].engine_kwh > 0
    assert restored.get_issued(ISO) == archived
