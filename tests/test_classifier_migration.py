"""One-way weather-cell cutover, with the old model retained before any reset."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast.const import (
    DAY_AHEAD_BIAS_RESEED_N,
    RLS_INIT_COVARIANCE,
)
from custom_components.balcony_solar_forecast.core import bias, clearsky, solpos
from custom_components.balcony_solar_forecast.core.config_fingerprint import (
    site_fingerprint,
)
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    DriftState,
    IssuedSnapshot,
    LearnerSnapshot,
    QuantileState,
    ShademapBin,
    ShademapState,
    WeatherSlot,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.store import FakeStore

CELL = "clear|midday"
DAY = "2026-06-15"


@pytest.mark.parametrize("hour,minute,index,expected", [(4, 15, .62, "mixed"), (17, 30, .65, "clear")])
def test_low_sun_classification_uses_the_same_midpoint_as_irradiance(hour, minute, index, expected):
    start = datetime(2026, 6, 15, hour, minute, tzinfo=UTC)
    _, elevation = solpos.sun_position(start + timedelta(seconds=450), 48.5, 12.15)
    assert elevation > 5
    slot = WeatherSlot(start, index * clearsky.haurwitz_ghi(elevation), 0, 0, 25,
                       cloud_low=50, cloud_mid=50)
    assert bias.classify_forecast_slot(slot, latitude=48.5, longitude=12.15, month=6) == expected


class RecordingStore(FakeStore):
    def __init__(self, initial=None, *, fail_at=0):
        super().__init__(initial)
        self.writes = []
        self.fail_at = fail_at

    async def async_save(self, data):
        if len(self.writes) + 1 == self.fail_at:
            raise OSError("disk full")
        self.writes.append(deepcopy(data))


def legacy_data(*, fingerprint):
    store = ForecastStore(None, "e1", store=FakeStore())
    coord = _make_coordinator(store)
    if fingerprint:
        store.set_config_fingerprint(site_fingerprint(coord._site, classifier_version=2))
    theta = BiasState(cells={CELL: BiasCell(theta=.72, covariance=.0001, n=200)})
    quantile = QuantileState(bins={CELL: [[DAY, 1.1]]})
    shade = ShademapState(channels={"M1": {"10:15:1": ShademapBin(.7, 42)}})
    store.set_bias_state(theta)
    store.set_quantile_state(quantile)
    store.set_shademap_state(shade)
    store.set_drift_state(DriftState(slow_disabled=True, slow_loss_streak=3, version=2))
    store.push_snapshot(LearnerSnapshot(DAY + "T01:00:00+00:00", theta, shade, quantile))
    store.record_issued(DAY, IssuedSnapshot(
        issued_at=DAY + "T00:00:00+00:00", status="fresh", raw_hourly_wh={}, corrected_hourly_wh={},
    ).to_dict())
    store.record_actuals(DAY, {"M1": 125.0})
    store._data.pop("classifier_version", None)
    return deepcopy(store._data)


async def startup(backend, monkeypatch):
    store = ForecastStore(None, "e1", store=backend)
    await store.async_load()
    coord = _make_coordinator(store)
    coord._learner_states_loaded = False
    coord.data = None
    monkeypatch.setattr(coord, "_raise_repair_issue", lambda *_: None)
    await coord.async_prime_from_store()
    return coord


@pytest.mark.parametrize("fingerprint", [False, True])
async def test_cutover_backs_up_before_relearning_and_never_blends_old_bands(monkeypatch, fingerprint):
    old = legacy_data(fingerprint=fingerprint)
    backend = RecordingStore(old)
    coord = await startup(backend, monkeypatch)
    assert len(backend.writes) == 2
    safe, new = backend.writes
    backup = safe["classifier_backup"]
    for key in ("bias_state", "quantile_state", "shademap_state", "drift_state", "learner_snapshots"):
        assert backup[key] == old[key] == safe[key]
    assert new["classifier_version"] == 3 and new["classifier_backup"] == backup
    assert not coord._quantile_state.bins and not coord._store.get_snapshots()
    assert coord._drift_state.slow_disabled and coord._drift_state.slow_loss_streak == 0
    assert coord._shademap_state.channels["M1"]["10:15:1"].n == 42
    cell = coord._bias_state.cells[CELL]
    assert (cell.theta, cell.covariance, cell.n) == (.72, RLS_INIT_COVARIANCE, DAY_AHEAD_BIAS_RESEED_N)
    assert coord._store.has_changed_config_fingerprint()
    assert coord._store.get_config_fingerprint() == coord._config_fingerprint()
    assert coord._store.get_actuals(DAY) == {"M1": 125.0}
    assert coord._store.get_issued(DAY)["issued_at"] == DAY + "T00:00:00+00:00"
    restarted = RecordingStore(new)
    again = await startup(restarted, monkeypatch)
    assert not restarted.writes
    assert again._store._data["classifier_backup"] == backup
    assert not again._store.get_quantile_state().bins


@pytest.mark.parametrize("failed_write", [1, 2])
async def test_failed_migration_can_restart_from_the_last_confirmed_checkpoint(monkeypatch, failed_write):
    old = legacy_data(fingerprint=True)
    backend = RecordingStore(old, fail_at=failed_write)
    with pytest.raises(OSError, match="disk full"):
        await startup(backend, monkeypatch)
    latest = backend.writes[-1] if backend.writes else old
    assert latest["quantile_state"] == old["quantile_state"]
    assert latest["bias_state"] == old["bias_state"]
    recovery = RecordingStore(latest)
    coord = await startup(recovery, monkeypatch)
    assert coord._store._data["classifier_backup"]["drift_state"] == old["drift_state"]
    assert not coord._quantile_state.bins


@pytest.mark.parametrize("old_hash", [False, True])
async def test_old_issued_cells_cannot_refill_midpoint_quantiles(monkeypatch, old_hash):
    from custom_components.balcony_solar_forecast.core.provenance import (
        MODEL_CONTRACT,
        digest,
    )

    coord = await startup(RecordingStore(legacy_data(fingerprint=old_hash)), monkeypatch)
    day = datetime(2026, 6, 15, tzinfo=UTC)
    hour = day.replace(hour=12).isoformat()
    corrected = {hour: 600.0}
    actuals = {"M1": 250.0, "M2": 260.0}
    coord._store.record_verified_actuals(
        DAY, actuals, {name: {hour: wh} for name, wh in actuals.items()},
        bindings={"M1": "sensor.m1", "M2": "sensor.m2"},
    )
    old = site_fingerprint(coord._site, classifier_version=2)
    raw = IssuedSnapshot(
        issued_at=day.isoformat(), status="fresh", raw_hourly_wh=corrected,
        corrected_hourly_wh=corrected, cloud_class_by_hour={hour: "clear"},
        complete_weather_hours=(hour,), weather_day_complete=True,
        per_plane_daily_wh={name: {"raw": 300.0, "corrected": 300.0} for name in actuals},
    ).to_dict()
    if old_hash:
        raw["provenance"] = {"config_sha256": digest(old), "model_contract": MODEL_CONTRACT}
    coord._store.record_issued(DAY, raw)
    coord._train_quantiles_day(day.date())
    assert not coord._quantile_state.bins
    assert coord._store.get_issued(DAY)["corrected_hourly_wh"] == corrected

    # Only an eligible post-cutover issue contributes a first new sample.
    fresh = {**raw, "provenance": {
        "config_sha256": digest(coord._config_fingerprint()), "model_contract": MODEL_CONTRACT,
    }}
    coord._store.record_issued(DAY, fresh)
    coord._train_quantiles_day(day.date())
    assert coord._quantile_state.bins[CELL] == [[DAY, .85]]


@pytest.mark.parametrize("reason", ["truncated", "stale"])
async def test_partial_or_stale_backup_does_not_authorize_an_irreversible_cutover(monkeypatch, reason):
    old = legacy_data(fingerprint=True)
    backup = {"bias_state": {}}
    if reason == "stale":
        first = RecordingStore(old, fail_at=2)
        with pytest.raises(OSError):
            await startup(first, monkeypatch)
        backup = first.writes[0]["classifier_backup"]
        backup["quantile_state"] = QuantileState().to_dict()
    old["classifier_backup"] = backup
    backend = RecordingStore(old)
    await startup(backend, monkeypatch)
    assert len(backend.writes) == 2
    safe, new = backend.writes
    assert safe["quantile_state"] == old["quantile_state"]
    for key in ("bias_state", "quantile_state", "shademap_state", "drift_state", "learner_snapshots"):
        assert safe["classifier_backup"][key] == new["classifier_backup"][key] == old[key]


@pytest.mark.parametrize(("limited", "expected"), [(False, 1.4), (True, .87)])
async def test_first_update_after_classifier_migration_respects_explicit_limit(monkeypatch, limited, expected):
    backend = RecordingStore(legacy_data(fingerprint=True))
    coord = await startup(backend, monkeypatch)
    coord.entry.options = {"limit_day_ahead_updates": limited}
    coord.rebuild_learner_config()
    cell = coord._bias_state.cells[CELL]
    assert (cell.theta, cell.n, cell.covariance) == (.72, 20, RLS_INIT_COVARIANCE)
    hour = "2026-07-01T11:00:00+00:00"
    issued = IssuedSnapshot(
        issued_at="2026-07-01T00:00:00+00:00", status="fresh",
        raw_hourly_wh={hour: 1000.0}, cloud_class_by_hour={hour: "clear"},
    ).to_dict()
    coord._train_day_ahead("2026-07-01", issued, {"M1": 1400.0})
    updated = coord._store.get_bias_state().cells[CELL]
    assert updated.theta == pytest.approx(expected)
    assert updated.n == 21
    assert updated.covariance < cell.covariance
    assert coord._store._data["classifier_backup"] == backend.writes[0]["classifier_backup"]
