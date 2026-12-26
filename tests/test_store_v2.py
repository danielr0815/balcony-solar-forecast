"""Tests for the versioned store, schema v2 (owner: store).

Covers the store contract (SPEC §16):

  * v1 -> v2 migration is lossless (existing live install survives; the three
    v1 rings are preserved byte-for-byte, learner sections injected neutral);
  * a corrupt learner blob loads to NEUTRAL factors, never raising;
  * an unknown/future schema is discarded to an empty, well-formed state;
  * bootstrap ingestion validates the schema, clamps insane values, and caps
    the backfilled shademap bin credit (BOOTSTRAP_MAX_BIN_N);
  * routine weather and learner writes share a fixed save cadence;
  * ring trims, idempotent record_*, snapshot ring, getters/setters.

``store.py`` imports Home Assistant (``Store``), so this whole module is
skipped where HA is not installed. The class is driven end-to-end against a
FakeStore (recording the async_* calls) — no running ``hass`` is needed — and
the pure state functions are exercised directly.
"""

from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("homeassistant")

from custom_components.balcony_solar_forecast.const import (  # noqa: E402
    BOOTSTRAP_KEY_BIAS,
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SCHEMA,
    BOOTSTRAP_KEY_SHADEMAP,
    BOOTSTRAP_MAX_BIN_N,
    BOOTSTRAP_SCHEMA_VERSION,
    DAY_AHEAD_BIAS_MAX,
    DAY_AHEAD_BIAS_MIN,
    LEARNER_SNAPSHOT_RING,
    RLS_MIN_SAMPLES,
    SHADEMAP_TAU_MAX,
    SHADEMAP_TAU_MIN,
    STORAGE_DATA_VERSION,
    STORAGE_DATA_VERSION_V2,
    STORAGE_DATA_VERSION_V3,
    STORE_KEY_ACTUALS_LOG,
    STORE_KEY_BIAS_STATE,
    STORE_KEY_CURVE_AUDIT,
    STORE_KEY_DRIFT_STATE,
    STORE_KEY_ISSUED_LOG,
    STORE_KEY_LAST_PAYLOAD,
    STORE_KEY_LEARNER_SNAPSHOTS,
    STORE_KEY_SHADEMAP_STATE,
)
from custom_components.balcony_solar_forecast.core.types import (  # noqa: E402
    BiasCell,
    BiasState,
    DriftState,
    LearnerSnapshot,
    QuantileState,
    ShademapBin,
    ShademapState,
)
from custom_components.balcony_solar_forecast.store import (  # noqa: E402
    ForecastStore,
    _cap_shademap_credit,
    ingest_bootstrap,
    validate_state,
)

_SCHEMA_KEY = "schema_version"


# ===========================================================================
# Fake HA Store (records the four async_* methods; no hass needed)
# ===========================================================================


from tests.helpers.store import FakeStore as FakeStore  # noqa: E402


def _store(initial=None) -> ForecastStore:
    """A ForecastStore wired to a FakeStore (no hass)."""
    return ForecastStore(None, "entry", store=FakeStore(initial))  # type: ignore[arg-type]


# ===========================================================================
# Fixtures: representative v1 / v2 payloads
# ===========================================================================


def _v1_payload():
    """A realistic v1 blob (rings only, no learner sections)."""
    return {
        _SCHEMA_KEY: STORAGE_DATA_VERSION,  # == 1
        STORE_KEY_LAST_PAYLOAD: {
            "fetched_at": "2026-07-06T10:00:00+00:00",
            "payload": {"minutely_15": {"shortwave_radiation": [1.0, 2.0]}},
        },
        STORE_KEY_ISSUED_LOG: {
            "2026-07-05": {
                "issued_at": "2026-07-05T01:30:00+00:00",
                "hourly_wh": {"2026-07-05T10:00:00+00:00": 123.0},
                "daily_kwh": {"2026-07-05": 6.5},
                "status": "fresh",
            }
        },
        STORE_KEY_ACTUALS_LOG: {
            "2026-07-05": {"M1": 300.0, "M4": 250.0},
        },
    }


# ===========================================================================
# Migration: v1 -> v2 lossless + schema advance
# ===========================================================================


def test_v1_migrates_losslessly():
    v1 = _v1_payload()
    state = validate_state(v1)

    # Schema advanced to the current inner schema (v1 -> v2 -> v3, additive).
    assert state[_SCHEMA_KEY] == STORAGE_DATA_VERSION_V3

    # The three v1 rings are preserved exactly.
    assert state[STORE_KEY_LAST_PAYLOAD] == v1[STORE_KEY_LAST_PAYLOAD]
    assert state[STORE_KEY_ISSUED_LOG] == v1[STORE_KEY_ISSUED_LOG]
    assert state[STORE_KEY_ACTUALS_LOG] == v1[STORE_KEY_ACTUALS_LOG]

    # Learner sections injected at neutral defaults.
    assert state[STORE_KEY_BIAS_STATE] == BiasState().to_dict()
    assert state[STORE_KEY_SHADEMAP_STATE] == ShademapState().to_dict()
    assert state[STORE_KEY_DRIFT_STATE] == DriftState().to_dict()
    assert state[STORE_KEY_LEARNER_SNAPSHOTS] == []


async def test_load_migrates_and_schedules_writeback():
    """Loading a v1 blob migrates it AND schedules a save so disk advances."""
    fake = FakeStore(_v1_payload())
    store = ForecastStore(None, "e", store=fake)  # type: ignore[arg-type]
    await store.async_load()

    assert fake.delay_saves == 1  # migration written back
    # The pending snapshot is at the current schema and keeps the rings.
    pending = fake.pending_snapshot()
    assert pending[_SCHEMA_KEY] == STORAGE_DATA_VERSION_V3
    assert store.get_actuals("2026-07-05") == {"M1": 300.0, "M4": 250.0}
    assert store.get_issued("2026-07-05") is not None


async def test_load_v2_no_needless_writeback():
    """A blob already at v2 loads without a migration writeback."""
    fake = FakeStore(validate_state(_v1_payload()))  # already v2
    store = ForecastStore(None, "e", store=fake)  # type: ignore[arg-type]
    await store.async_load()
    assert fake.delay_saves == 0


async def test_first_ever_empty_load_is_lazy():
    """A brand-new install (async_load -> None) writes nothing eagerly."""
    fake = FakeStore(None)
    store = ForecastStore(None, "e", store=fake)  # type: ignore[arg-type]
    await store.async_load()
    assert fake.delay_saves == 0
    assert store.get_last_payload() is None
    assert store.get_bias_state().cells == {}


# ===========================================================================
# Validate-and-clamp: corrupt / unknown blobs never crash
# ===========================================================================


@pytest.mark.parametrize("junk", [None, 42, "nope", [], {"no_schema": 1}])
def test_non_dict_or_schemaless_blob_yields_empty(junk):
    state = validate_state(junk)
    assert state[_SCHEMA_KEY] == STORAGE_DATA_VERSION_V3
    assert state[STORE_KEY_BIAS_STATE] == BiasState().to_dict()


def test_unknown_future_schema_discarded():
    state = validate_state({_SCHEMA_KEY: 999, STORE_KEY_ACTUALS_LOG: {"x": {"M1": 1}}})
    # Discarded to empty (do NOT trust an unknown future shape).
    assert state[STORE_KEY_ACTUALS_LOG] == {}
    assert state[_SCHEMA_KEY] == STORAGE_DATA_VERSION_V3


def test_corrupt_learner_blob_loads_neutral():
    """A v2 blob with garbage learner sections degrades to neutral factors."""
    corrupt = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_LAST_PAYLOAD: None,
        STORE_KEY_ISSUED_LOG: {},
        STORE_KEY_ACTUALS_LOG: {},
        STORE_KEY_BIAS_STATE: "not-a-dict",
        STORE_KEY_SHADEMAP_STATE: [1, 2, 3],
        STORE_KEY_DRIFT_STATE: 3.14,
        STORE_KEY_LEARNER_SNAPSHOTS: "garbage",
    }
    state = validate_state(corrupt)
    bias = BiasState.from_dict(state[STORE_KEY_BIAS_STATE])
    shade = ShademapState.from_dict(state[STORE_KEY_SHADEMAP_STATE])
    drift = DriftState.from_dict(state[STORE_KEY_DRIFT_STATE])
    assert bias.cells == {}
    assert shade.channels == {}
    assert drift.fast_loss_streak == 0 and not drift.fast_disabled
    assert state[STORE_KEY_LEARNER_SNAPSHOTS] == []


def test_corrupt_bias_cell_clamped_into_band():
    """Insane per-cell values are clamped into the day-ahead band on load."""
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_BIAS_STATE: {
            "version": 1,
            "cells": {
                "clear|midday": {"theta": 99.0, "covariance": -5.0, "n": 10},
                "fog|morning": {"theta": float("nan"), "covariance": 1.0, "n": 4},
            },
        },
    }
    state = validate_state(blob)
    bias = BiasState.from_dict(state[STORE_KEY_BIAS_STATE])
    c1 = bias.cells["clear|midday"]
    assert c1.theta == DAY_AHEAD_BIAS_MAX  # 99 -> clamped high
    assert c1.covariance >= 0.0  # negative P repaired
    c2 = bias.cells["fog|morning"]
    assert DAY_AHEAD_BIAS_MIN <= c2.theta <= DAY_AHEAD_BIAS_MAX  # NaN -> band


def test_corrupt_shademap_tau_clamped():
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_SHADEMAP_STATE: {
            "version": 1,
            "channels": {
                "M4": {
                    "10:15:1": {"tau": 5.0, "n": 3},  # over max
                    "9:14:0": {"tau": -2.0, "n": 100},  # under min
                }
            },
        },
    }
    state = validate_state(blob)
    shade = ShademapState.from_dict(state[STORE_KEY_SHADEMAP_STATE])
    assert shade.channels["M4"]["10:15:1"].tau == SHADEMAP_TAU_MAX
    assert shade.channels["M4"]["9:14:0"].tau == SHADEMAP_TAU_MIN


# ===========================================================================
# Ring trims
# ===========================================================================


def test_issued_ring_trimmed_on_load():
    ring = {f"2026-01-{d:02d}": {"status": "fresh"} for d in range(1, 32)}
    ring.update({f"2026-02-{d:02d}": {"status": "fresh"} for d in range(1, 29)})
    ring.update({f"2026-03-{d:02d}": {"status": "fresh"} for d in range(1, 31)})
    # 31 + 28 + 30 = 89 -> add 5 more to exceed 90.
    ring.update({f"2026-04-{d:02d}": {"status": "fresh"} for d in range(1, 6)})
    assert len(ring) == 94
    state = validate_state({_SCHEMA_KEY: STORAGE_DATA_VERSION_V2, STORE_KEY_ISSUED_LOG: ring})
    kept = state[STORE_KEY_ISSUED_LOG]
    assert len(kept) == 90
    # Newest kept, oldest dropped.
    assert "2026-04-05" in kept
    assert "2026-01-01" not in kept


def test_actuals_ring_drops_non_dict_values():
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_ACTUALS_LOG: {
            "2026-07-01": {"M1": 1.0},
            "2026-07-02": "bogus",  # non-dict -> dropped
            123: {"M1": 2.0},  # non-str key -> dropped
        },
    }
    state = validate_state(blob)
    assert set(state[STORE_KEY_ACTUALS_LOG]) == {"2026-07-01"}


# ===========================================================================
# Rings: idempotent record + runtime trim
# ===========================================================================


def test_record_issued_idempotent_and_trims():
    store = _store()
    for d in range(1, 96):
        store.record_issued(f"2026-01-{d:03d}", {"status": "fresh", "n": d})
    assert len(store.issued_dates()) == 90
    # Overwrite is idempotent (same key replaces, no growth).
    before = len(store.issued_dates())
    store.record_issued("2026-01-095", {"status": "cached"})
    assert len(store.issued_dates()) == before
    assert store.get_issued("2026-01-095")["status"] == "cached"


def test_record_actuals_copies_input():
    store = _store()
    src = {"M1": 100.0}
    store.record_actuals("2026-07-06", src)
    src["M1"] = 999.0  # mutate caller's dict
    assert store.get_actuals("2026-07-06") == {"M1": 100.0}  # stored copy intact
    assert store.has_actuals("2026-07-06")


# ===========================================================================
# Learner getters / setters round-trip
# ===========================================================================


def test_bias_state_roundtrip():
    store = _store()
    bs = BiasState(
        cells={
            BiasState.cell_key("clear", "midday"): BiasCell(theta=1.2, covariance=5.0, n=4),
        }
    )
    store.set_bias_state(bs)
    got = store.get_bias_state()
    # n >= RLS_MIN_SAMPLES so it applies.
    assert RLS_MIN_SAMPLES <= 4
    assert got.get_bias("clear", "midday") == pytest.approx(1.2)


def test_shademap_state_roundtrip():
    store = _store()
    ss = ShademapState(channels={"M4": {"10:15:1": ShademapBin(tau=0.3, n=25)}})
    store.set_shademap_state(ss)
    got = store.get_shademap_state()
    assert got.channels["M4"]["10:15:1"].tau == pytest.approx(0.3)
    assert got.channels["M4"]["10:15:1"].n == 25


def test_drift_state_roundtrip():
    store = _store()
    ds = DriftState(
        daily_mae={"2026-07-05": {"raw": 1.0, "corrected": 0.8, "baseline": 1.2}},
        fast_loss_streak=3,
        slow_disabled=True,
    )
    store.set_drift_state(ds)
    got = store.get_drift_state()
    assert got.fast_loss_streak == 3
    assert got.slow_disabled is True
    assert got.daily_mae["2026-07-05"]["corrected"] == pytest.approx(0.8)


def test_get_bias_state_neutral_when_absent():
    store = _store()  # empty state
    assert store.get_bias_state().cells == {}
    assert store.get_shademap_state().channels == {}
    assert store.get_drift_state().fast_loss_streak == 0


# ===========================================================================
# Snapshot rollback ring
# ===========================================================================


def _snap(tag: str) -> LearnerSnapshot:
    return LearnerSnapshot(
        taken_at=f"2026-07-{tag}T01:30:00+00:00",
        bias=BiasState(cells={"clear|midday": BiasCell(theta=1.0 + int(tag) / 100)}),
        shademap=ShademapState(),
    )


def test_snapshot_ring_trims_to_capacity():
    store = _store()
    for i in range(LEARNER_SNAPSHOT_RING + 3):
        store.push_snapshot(_snap(f"{i + 1:02d}"))
    snaps = store.get_snapshots()
    assert len(snaps) == LEARNER_SNAPSHOT_RING
    # Newest kept (last pushed), oldest dropped.
    latest = store.latest_snapshot()
    assert latest is not None
    assert latest.taken_at == snaps[-1].taken_at
    expected_last = f"2026-07-{LEARNER_SNAPSHOT_RING + 3:02d}T01:30:00+00:00"
    assert latest.taken_at == expected_last


def test_latest_snapshot_none_when_empty():
    store = _store()
    assert store.latest_snapshot() is None
    assert store.get_snapshots() == []


def test_snapshots_validated_on_read():
    """A corrupt snapshot in the on-disk ring reads back as a neutral one."""
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_LEARNER_SNAPSHOTS: [
            {"taken_at": "2026-07-05T01:30:00+00:00", "bias": "junk", "shademap": 5},
        ],
    }
    state = validate_state(blob)
    # _coerce_snapshots already normalised it; reading yields a neutral snap.
    store = _store(state)
    store._data = state  # inject validated state directly
    snaps = store.get_snapshots()
    assert len(snaps) == 1
    assert snaps[0].bias.cells == {}
    assert snaps[0].shademap.channels == {}


def test_snapshot_ring_over_capacity_on_load_trimmed():
    ring = [
        LearnerSnapshot(
            taken_at=f"2026-07-{i:02d}T01:30:00+00:00",
            bias=BiasState(),
            shademap=ShademapState(),
        ).to_dict()
        for i in range(1, LEARNER_SNAPSHOT_RING + 5)
    ]
    state = validate_state(
        {_SCHEMA_KEY: STORAGE_DATA_VERSION_V2, STORE_KEY_LEARNER_SNAPSHOTS: ring}
    )
    assert len(state[STORE_KEY_LEARNER_SNAPSHOTS]) == LEARNER_SNAPSHOT_RING
    # Kept the newest.
    kept_dates = [s["taken_at"] for s in state[STORE_KEY_LEARNER_SNAPSHOTS]]
    assert kept_dates[-1] == f"2026-07-{LEARNER_SNAPSHOT_RING + 4:02d}T01:30:00+00:00"


# ===========================================================================
# Bootstrap ingestion
# ===========================================================================


def _bootstrap(shademap_bins=None, bias_cells=None, schema=BOOTSTRAP_SCHEMA_VERSION):
    return {
        BOOTSTRAP_KEY_SCHEMA: schema,
        BOOTSTRAP_KEY_SHADEMAP: {
            "version": 1,
            "channels": {"M4": shademap_bins or {}},
        },
        BOOTSTRAP_KEY_BIAS: {
            "version": 1,
            "cells": bias_cells or {},
        },
    }


def test_bootstrap_rejects_wrong_schema():
    with pytest.raises(ValueError):
        ingest_bootstrap(ShademapState(), BiasState(), _bootstrap(schema=999))


def test_bootstrap_rejects_non_dict():
    with pytest.raises(ValueError):
        ingest_bootstrap(ShademapState(), BiasState(), ["not", "a", "dict"])
    with pytest.raises(ValueError):
        ingest_bootstrap(ShademapState(), BiasState(), None)


def test_bootstrap_caps_bin_credit():
    payload = _bootstrap(
        shademap_bins={
            "10:15:1": {"tau": 0.4, "n": 500},  # way over the cap
            "9:14:0": {"tau": 0.9, "n": 2},  # already under cap
        }
    )
    shademap, _bias = ingest_bootstrap(ShademapState(), BiasState(), payload)
    assert shademap.channels["M4"]["10:15:1"].n == BOOTSTRAP_MAX_BIN_N
    assert shademap.channels["M4"]["9:14:0"].n == 2  # untouched
    # tau still learned (and clamped).
    assert shademap.channels["M4"]["10:15:1"].tau == pytest.approx(0.4)


def test_bootstrap_clamps_insane_values():
    payload = _bootstrap(
        shademap_bins={"5:8:0": {"tau": 42.0, "n": 3}},
        bias_cells={"overcast|afternoon": {"theta": -10.0, "covariance": 1.0, "n": 5}},
    )
    shademap, bias = ingest_bootstrap(ShademapState(), BiasState(), payload)
    assert shademap.channels["M4"]["5:8:0"].tau == SHADEMAP_TAU_MAX  # 42 -> 1.1
    # bias theta clamped into band (applied value).
    assert bias.get_bias("overcast", "afternoon") == DAY_AHEAD_BIAS_MIN


def test_import_bootstrap_replaces_and_snapshots():
    """import_bootstrap swaps learner state and pushes a rollback snapshot."""
    store = _store()
    # Prime some existing learner state so we can prove the rollback captured it.
    store.set_shademap_state(
        ShademapState(channels={"M1": {"1:1:0": ShademapBin(tau=0.7, n=30)}})
    )
    store.set_bias_state(
        BiasState(cells={"clear|morning": BiasCell(theta=1.1, covariance=1.0, n=5)})
    )
    before_snaps = len(store.get_snapshots())

    payload = _bootstrap(
        shademap_bins={"10:15:1": {"tau": 0.3, "n": 99}},
        bias_cells={"fog|midday": {"theta": 0.9, "covariance": 2.0, "n": 4}},
    )
    store.import_bootstrap(payload, allow_unverified_training=True)

    # New state is the (n-capped) bootstrap; the old M1 channel is gone (REPLACE).
    shade = store.get_shademap_state()
    assert "M1" not in shade.channels
    assert shade.channels["M4"]["10:15:1"].n == BOOTSTRAP_MAX_BIN_N

    # Rollback snapshot captured the PRIOR state.
    assert len(store.get_snapshots()) == before_snaps + 1
    rolled = store.latest_snapshot()
    assert rolled is not None
    assert rolled.shademap.channels["M1"]["1:1:0"].tau == pytest.approx(0.7)
    assert rolled.bias.get_bias("clear", "morning") == pytest.approx(1.1)


def test_import_bootstrap_raises_on_bad_schema_no_mutation():
    store = _store()
    store.set_shademap_state(
        ShademapState(channels={"M1": {"1:1:0": ShademapBin(tau=0.7, n=30)}})
    )
    with pytest.raises(ValueError):
        store.import_bootstrap(_bootstrap(schema=7))
    # State untouched, no snapshot pushed.
    assert "M1" in store.get_shademap_state().channels
    assert store.get_snapshots() == []


def test_import_bootstrap_with_quantile_key_replaces_ring():
    """A bootstrap carrying the quantile section REPLACES the live ring (A6)."""
    store = _store()
    # Prime a different live quantile ring so we can prove the replace.
    store.set_quantile_state(
        QuantileState(bins={"overcast|midday": [["2026-04-01", 1.2]]})
    )
    payload = _bootstrap()
    payload[BOOTSTRAP_KEY_QUANTILE] = {
        "version": 1,
        "bins": {"clear|midday": [["2026-07-01", 0.9], ["2026-07-02", 1.1]]},
    }
    store.import_bootstrap(payload, allow_unverified_training=True)

    q = store.get_quantile_state()
    assert "clear|midday" in q.bins
    assert "overcast|midday" not in q.bins  # replaced, not merged
    # The rollback snapshot captured the PRIOR quantile ring.
    rolled = store.latest_snapshot()
    assert rolled is not None
    assert "overcast|midday" in rolled.quantile.bins


def test_import_bootstrap_without_quantile_key_preserves_ring():
    """A legacy backfill file (no quantile key) must NOT wipe the live ring."""
    store = _store()
    store.set_quantile_state(
        QuantileState(bins={"clear|morning": [["2026-06-01", 1.05]]})
    )
    payload = _bootstrap(
        bias_cells={"fog|midday": {"theta": 0.9, "covariance": 2.0, "n": 4}}
    )
    assert BOOTSTRAP_KEY_QUANTILE not in payload  # older backfill shape
    store.import_bootstrap(payload, allow_unverified_training=True)

    # Bias/shademap swapped as usual, but the quantile ring is untouched.
    assert store.get_bias_state().cells  # bootstrap bias applied
    q = store.get_quantile_state()
    assert q.bins == {"clear|morning": [["2026-06-01", 1.05]]}


def test_rollback_snapshot_roundtrips_quantile_state():
    """LearnerSnapshot persists + restores the quantile ring through the store."""
    store = _store()
    snap = LearnerSnapshot(
        taken_at="2026-07-10T01:30:00+00:00",
        bias=BiasState(),
        shademap=ShademapState(),
        quantile=QuantileState(bins={"clear|afternoon": [["2026-07-09", 0.8]]}),
    )
    store.push_snapshot(snap)
    read = store.latest_snapshot()
    assert read is not None
    assert read.quantile.bins == {"clear|afternoon": [["2026-07-09", 0.8]]}


def test_learner_snapshot_empty_quantile_is_byte_faithful():
    """An empty quantile ring is omitted from to_dict (v2->v3 migration parity)."""
    d = LearnerSnapshot(
        taken_at="2026-07-10T01:30:00+00:00",
        bias=BiasState(),
        shademap=ShademapState(),
    ).to_dict()
    assert "quantile" not in d
    # A populated ring IS emitted.
    d2 = LearnerSnapshot(
        taken_at="2026-07-10T01:30:00+00:00",
        bias=BiasState(),
        shademap=ShademapState(),
        quantile=QuantileState(bins={"clear|midday": [["2026-07-09", 1.0]]}),
    ).to_dict()
    assert "quantile" in d2


def test_cap_shademap_credit_pure():
    ss = ShademapState(
        channels={
            "M4": {
                "a": ShademapBin(tau=0.5, n=100),
                "b": ShademapBin(tau=0.9, n=1),
            }
        }
    )
    capped = _cap_shademap_credit(ss, BOOTSTRAP_MAX_BIN_N)
    assert capped.channels["M4"]["a"].n == BOOTSTRAP_MAX_BIN_N
    assert capped.channels["M4"]["b"].n == 1
    # tau preserved.
    assert capped.channels["M4"]["a"].tau == pytest.approx(0.5)


# ===========================================================================
# Last-good payload write gating (unchanged from v1 behaviour)
# ===========================================================================


def test_first_payload_write_scheduled():
    store = _store()
    fake = store._store  # type: ignore[attr-defined]
    store.set_last_payload({"p": 1}, "2026-07-06T10:00:00+00:00")
    assert fake.delay_saves == 1
    assert store.get_last_payload()["payload"] == {"p": 1}


def test_weather_updates_ride_the_pending_routine_save():
    """Further weather updates use the existing deadline and latest data."""
    store = _store()
    fake = store._store  # type: ignore[attr-defined]

    store.set_last_payload({"p": 1}, "t1")
    assert fake.delay_saves == 1
    store.set_last_payload({"p": 2}, "t2")
    assert fake.delay_saves == 1
    assert fake.pending_snapshot()[STORE_KEY_LAST_PAYLOAD]["payload"] == {"p": 2}


async def test_flush_writes_immediately_and_replaces_pending_save():
    store = _store()
    fake = store._store  # type: ignore[attr-defined]

    store.set_last_payload({"p": 1}, "t1")
    assert fake.delay_saves == 1  # first payload scheduled a delayed save
    await store.async_flush()
    assert fake.immediate_saves == 1
    assert fake.saved[STORE_KEY_LAST_PAYLOAD]["payload"] == {"p": 1}

    # An urgent flush consumes the pending save. New changes can use the next
    # routine deadline without charging the routine budget for the flush.
    store.set_last_payload({"p": 2}, "t2")
    assert fake.delay_saves == 2


@pytest.mark.parametrize("write_fails", [False, True])
async def test_cancelling_checkpoint_joins_the_inflight_store_write(write_fails):
    entered, finish = asyncio.Event(), asyncio.Event()

    class BlockingStore(FakeStore):
        async def async_save(self, data):
            entered.set()
            await finish.wait()
            if write_fails:
                raise OSError("injected checkpoint failure")
            await super().async_save(data)

    backend = BlockingStore()
    store = ForecastStore(None, "entry", store=backend)
    store.mark_day_trained("2026-07-01")
    task = asyncio.create_task(store.async_flush())
    try:
        await entered.wait()
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done(), "unload must wait for the in-flight write"
    finally:
        finish.set()
        (outcome,) = await asyncio.gather(task, return_exceptions=True)
    if write_fails:
        assert isinstance(outcome, OSError)
        assert store._dirty and store._changed_since_checkpoint
    else:
        assert task.cancelled()
        assert backend.saved["trained_days"] == ["2026-07-01"]


async def test_remove_deletes_file():
    store = _store()
    await store.async_remove()
    assert store._store.removed is True  # type: ignore[attr-defined]


# ===========================================================================
# Setters schedule bundled writes
# ===========================================================================


def test_setters_schedule_saves():
    store = _store()
    fake = store._store  # type: ignore[attr-defined]
    store.set_bias_state(BiasState())
    store.set_shademap_state(ShademapState())
    store.set_drift_state(DriftState())
    store.push_snapshot(_snap("01"))
    store.record_issued("2026-07-06", {"status": "fresh"})
    store.record_actuals("2026-07-06", {"M1": 1.0})
    assert fake.delay_saves == 1


# ===========================================================================
# DriftState option-seen round-trip (FIX-5) + safe-int load contract
# ===========================================================================


def test_drift_state_option_seen_roundtrip():
    ds = DriftState(fast_option_seen=False, slow_option_seen=True,
                    collapse_frozen_date="2026-01-16")
    got = DriftState.from_dict(ds.to_dict())
    assert got.fast_option_seen is False
    assert got.slow_option_seen is True
    assert got.collapse_frozen_date == "2026-01-16"
    # An absent key round-trips as None (legacy blob, not a transition).
    legacy = DriftState.from_dict({"slow_disabled": True})
    assert legacy.fast_option_seen is None
    assert legacy.slow_option_seen is None


def test_corrupt_scalar_does_not_crash_load():
    """A v2 blob with string/NaN garbage in int/float fields loads neutral,
    never raising (types:523)."""
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V2,
        STORE_KEY_DRIFT_STATE: {"version": "x", "fast_loss_streak": "?"},
        STORE_KEY_BIAS_STATE: {
            "version": 1,
            "cells": {"clear|midday": {"theta": 1.0, "covariance": "abc", "n": "?"}},
        },
        STORE_KEY_SHADEMAP_STATE: {
            "version": 1,
            "channels": {"M4": {"1:1:0": {"tau": 0.5, "n": "nope"}}},
        },
    }
    # validate_state must not raise.
    state = validate_state(blob)
    drift = DriftState.from_dict(state[STORE_KEY_DRIFT_STATE])
    assert drift.version == 1 and drift.fast_loss_streak == 0
    bias = BiasState.from_dict(state[STORE_KEY_BIAS_STATE])
    assert bias.cells["clear|midday"].n == 0
    shade = ShademapState.from_dict(state[STORE_KEY_SHADEMAP_STATE])
    assert shade.channels["M4"]["1:1:0"].n == 0


# ===========================================================================
# Hourly-actuals ring + site-signature bootstrap guard
# ===========================================================================


def test_hourly_actuals_roundtrip_and_ring():
    store = _store()
    store.record_hourly_actuals(
        "2026-07-06", {"M1": {"2026-07-06T10:00:00+00:00": 120.0}}
    )
    got = store.get_hourly_actuals("2026-07-06")
    assert got["M1"]["2026-07-06T10:00:00+00:00"] == pytest.approx(120.0)
    assert store.get_hourly_actuals("2020-01-01") is None


def test_schema_version_and_hourly_actuals_dates_accessors():
    """Diagnostic read accessors (SPEC-2): on-disk schema + hourly-actuals days."""
    store = _store()
    # A fresh store reports the current schema.
    assert store.schema_version() == STORAGE_DATA_VERSION_V3
    assert store.hourly_actuals_dates() == []
    store.record_hourly_actuals(
        "2026-07-06", {"M1": {"2026-07-06T10:00:00+00:00": 120.0}}
    )
    store.record_hourly_actuals(
        "2026-07-05", {"M1": {"2026-07-05T10:00:00+00:00": 90.0}}
    )
    # Sorted ascending, exactly like issued_dates() / actuals_dates().
    assert store.hourly_actuals_dates() == ["2026-07-05", "2026-07-06"]


def test_bootstrap_rejects_wrong_site_signature():
    from custom_components.balcony_solar_forecast.const import (
        BOOTSTRAP_KEY_SITE_SIGNATURE,
    )

    payload = _bootstrap()
    payload[BOOTSTRAP_KEY_SITE_SIGNATURE] = "deadbeefdeadbeef"
    with pytest.raises(ValueError):
        ingest_bootstrap(
            ShademapState(), BiasState(), payload,
            expected_signature="0000000000000000",
        )
    # Matching signature is accepted.
    payload[BOOTSTRAP_KEY_SITE_SIGNATURE] = "0000000000000000"
    ingest_bootstrap(
        ShademapState(), BiasState(), payload,
        expected_signature="0000000000000000",
    )
    # A payload with NO signature is accepted (older backfill files).
    payload.pop(BOOTSTRAP_KEY_SITE_SIGNATURE, None)
    ingest_bootstrap(
        ShademapState(), BiasState(), payload,
        expected_signature="0000000000000000",
    )


# ---------------------------------------------------------------------------
# Trained-day marker + v3 scoreboard ring through the REAL store
# ---------------------------------------------------------------------------


def test_mark_day_trained_idempotent_sorted_and_trimmed():
    store = _store()
    store.mark_day_trained("2026-07-06")
    store.mark_day_trained("2026-07-04")
    store.mark_day_trained("2026-07-06")  # duplicate: no second entry
    store.mark_day_trained("2026-07-05")
    assert store.is_day_trained("2026-07-06") is True
    assert store.is_day_trained("2026-07-03") is False

    from custom_components.balcony_solar_forecast.const import (
        STORE_KEY_TRAINED_DAYS,
        TRAINED_DAYS_RING,
    )

    days = store._data[STORE_KEY_TRAINED_DAYS]
    assert days == sorted(days)
    assert days.count("2026-07-06") == 1
    # The ring trims to TRAINED_DAYS_RING, keeping the NEWEST dates.
    for i in range(TRAINED_DAYS_RING + 5):
        store.mark_day_trained(f"2026-08-{i % 28 + 1:02d}")
    days = store._data[STORE_KEY_TRAINED_DAYS]
    assert len(days) <= TRAINED_DAYS_RING


def test_mark_day_trained_recovers_from_corrupt_blob():
    from custom_components.balcony_solar_forecast.const import (
        STORE_KEY_TRAINED_DAYS,
    )

    store = _store()
    store._data[STORE_KEY_TRAINED_DAYS] = "not-a-list"  # corrupt blob
    store.mark_day_trained("2026-07-06")
    assert store.is_day_trained("2026-07-06") is True
    assert store._data[STORE_KEY_TRAINED_DAYS] == ["2026-07-06"]


def test_scoreboard_state_round_trip_through_real_store():
    from custom_components.balcony_solar_forecast.core.scoreboard import (
        score_day,
    )
    from custom_components.balcony_solar_forecast.core.types import (
        ScoreboardState,
    )

    store = _store()
    assert store.get_scoreboard_state().days == {}
    ds = score_day(
        iso_date="2026-07-06",
        weather_class="clear",
        measured_kwh=9.0,
        engine_kwh=10.0,
        engine_hourly_mae=None,
    )
    store.set_scoreboard_state(ScoreboardState(days={"2026-07-06": ds}))
    back = store.get_scoreboard_state()
    assert back.days["2026-07-06"].engine_kwh == pytest.approx(10.0)
    assert back.days["2026-07-06"].measured_kwh == pytest.approx(9.0)


# ===========================================================================
# Curve-audit section (wh-period-ac order, point 3): additive, no schema bump
# ===========================================================================


_NEUTRAL_CURVE_AUDIT = {
    "day": None,
    "revisions_today": {"d0": 0, "d1": 0, "d2": 0},
    "revisions_yesterday": {"d0": 0, "d1": 0, "d2": 0},
    "last_revision": None,
}


def test_curve_audit_neutral_when_absent_and_byte_faithful():
    """A store predating the curve-audit key loads the neutral section; every
    other section stays byte-faithful (the additive v3 contract, same as
    learning_health / inverter_cal_state)."""
    blob = {
        _SCHEMA_KEY: STORAGE_DATA_VERSION_V3,
        STORE_KEY_ISSUED_LOG: {"2026-07-06": {"status": "fresh"}},
    }
    state = validate_state(blob)
    assert state[STORE_KEY_CURVE_AUDIT] == _NEUTRAL_CURVE_AUDIT
    assert state[STORE_KEY_ISSUED_LOG] == {"2026-07-06": {"status": "fresh"}}


def test_curve_audit_roundtrip_through_real_store():
    store = _store()
    assert store.get_curve_audit() == _NEUTRAL_CURVE_AUDIT
    audit = {
        "day": "2026-08-07",
        "revisions_today": {"d0": 1, "d1": 2, "d2": 0},
        "revisions_yesterday": {"d0": 0, "d1": 3, "d2": 1},
        "last_revision": {
            "at": "2026-08-07T13:46:00+00:00",
            "date": "2026-08-08",
            "day_offset": 1,
            "old_kwh": 11.503,
            "new_kwh": 10.9,
            "payload_refreshed": True,
        },
    }
    store.set_curve_audit(audit)
    assert store.get_curve_audit() == audit


def test_curve_audit_corrupt_loads_neutral_and_clamped():
    """Garbage in the curve-audit section degrades to neutral / clamped values,
    never raising (SPEC §16.4) — negative counts, junk types, stray keys."""
    store = _store()
    store.set_curve_audit("not-a-dict")
    assert store.get_curve_audit() == _NEUTRAL_CURVE_AUDIT
    store.set_curve_audit(
        {
            "day": 123,
            "revisions_today": {"d0": -4, "d1": "x"},
            "revisions_yesterday": "junk",
            "last_revision": {"day_offset": "one", "payload_refreshed": "yes"},
        }
    )
    got = store.get_curve_audit()
    assert got["day"] is None
    assert got["revisions_today"] == {"d0": 0, "d1": 0, "d2": 0}
    assert got["revisions_yesterday"] == {"d0": 0, "d1": 0, "d2": 0}
    # A malformed last_revision keeps only its well-formed fields.
    assert got["last_revision"]["payload_refreshed"] is False


@pytest.mark.parametrize(('section', 'value'), [
    (BOOTSTRAP_KEY_BIAS, None),
    (BOOTSTRAP_KEY_BIAS, {}),
    (BOOTSTRAP_KEY_BIAS, {'cells': {'clear|morning': []}}),
    (BOOTSTRAP_KEY_SHADEMAP, {'channels': {'M4': []}}),
    (BOOTSTRAP_KEY_SHADEMAP, {'channels': {'M4': {'1:1:0': []}}}),
    (BOOTSTRAP_KEY_QUANTILE, {'bins': []}),
    (BOOTSTRAP_KEY_QUANTILE, {'bins': {'clear|morning': [['2026-06-01', 'bad']]}}),
])
def test_malformed_nested_bootstrap_never_mutates_learners_or_snapshots(section, value):
    store = _store()
    store.set_bias_state(BiasState(cells={'clear|morning': BiasCell(n=25)}))
    store.set_shademap_state(ShademapState(channels={'M1': {'1:1:0': ShademapBin(0.7, 30)}}))
    store.set_quantile_state(QuantileState(bins={'clear|morning': [['2026-06-01', 1.05]]}))
    before = (
        store.get_bias_state(), store.get_shademap_state(), store.get_quantile_state(),
        store.get_snapshots(),
    )
    payload = _bootstrap()
    payload[section] = value
    with pytest.raises(ValueError):
        store.import_bootstrap(payload)
    assert before == (
        store.get_bias_state(), store.get_shademap_state(), store.get_quantile_state(),
        store.get_snapshots(),
    )


def test_schema_only_bootstrap_never_replaces_learners():
    store = _store()
    store.set_bias_state(BiasState(cells={'clear|morning': BiasCell(n=25)}))
    with pytest.raises(ValueError):
        store.import_bootstrap({BOOTSTRAP_KEY_SCHEMA: BOOTSTRAP_SCHEMA_VERSION})
    assert store.get_bias_state().cells['clear|morning'].n == 25
    assert store.get_snapshots() == []


@pytest.mark.parametrize('weather_source', [None, 'analysis_fallback'])
def test_unverified_bootstrap_only_replaces_geometry_by_default(weather_source):
    store = _store()
    store.set_bias_state(BiasState(cells={'clear|morning': BiasCell(n=25)}))
    store.set_quantile_state(QuantileState(bins={'clear|morning': [['2026-06-01', 1.05]]}))
    payload = _bootstrap(
        shademap_bins={'1:1:0': {'tau': 0.5, 'n': 4}},
        bias_cells={'fog|midday': {'theta': 0.9, 'covariance': 2.0, 'n': 4}},
    )
    payload[BOOTSTRAP_KEY_QUANTILE] = {'bins': {'fog|midday': [['2026-06-03', 1.2]]}}
    if weather_source is not None:
        payload['weather_provenance'] = {'weather_source': weather_source}
    store.import_bootstrap(payload)
    assert store.get_bias_state().cells['clear|morning'].n == 25
    assert store.get_quantile_state().bins == {'clear|morning': [['2026-06-01', 1.05]]}
    assert store.get_shademap_state().channels['M4']['1:1:0'].tau == 0.5


@pytest.mark.parametrize('contradiction', [
    'analysis_range', 'mixed_range_without_issued_hours', 'analysis_on_issued_day',
    'empty_bias', 'empty_shademap_channel', 'undated_quantile', 'different_quantile_day',
    'absent_quantile',
])
def test_contradictory_bootstrap_evidence_is_rejected_atomically(contradiction):
    store = _store()
    store.set_bias_state(BiasState(cells={'clear|morning': BiasCell(n=25)}))
    store.set_shademap_state(ShademapState(channels={'M1': {'1:1:0': ShademapBin(0.7, 30)}}))
    store.set_quantile_state(QuantileState(bins={'clear|morning': [['2026-06-01', 1.05]]}))
    before = (
        store.get_bias_state(), store.get_shademap_state(), store.get_quantile_state(),
        store.get_snapshots(), store.get_bootstrap_provenance(),
    )
    day = '2026-06-10'
    signature = 'a' * 16
    payload = _bootstrap(
        shademap_bins={'1:1:0': {'tau': 0.5, 'n': 1}},
        bias_cells={'fog|midday': {'theta': 0.9, 'covariance': 2.0, 'n': 1}},
    )
    payload['site_signature'] = signature
    payload['training_provenance'] = {
        learner: {day: ['as_issued']} for learner in ('shademap', 'bias', 'quantile')
    }
    payload[BOOTSTRAP_KEY_QUANTILE] = {'bins': {'fog|midday': [[day, 1.2]]}}
    if contradiction == 'analysis_range':
        payload['weather_provenance'] = {
            'weather_source': 'analysis_fallback',
            'hours_by_weather_source': {'analysis_fallback': 24},
        }
    elif contradiction == 'mixed_range_without_issued_hours':
        payload['weather_provenance'] = {
            'weather_source': 'mixed',
            'hours_by_weather_source': {'analysis_fallback': 24, 'as_issued': 0},
        }
    elif contradiction == 'analysis_on_issued_day':
        payload['training_provenance']['shademap'][day] = ['analysis_fallback']
    elif contradiction == 'empty_bias':
        payload[BOOTSTRAP_KEY_BIAS]['cells'] = {}
    elif contradiction == 'empty_shademap_channel':
        payload[BOOTSTRAP_KEY_SHADEMAP]['channels'] = {'M4': {}}
    elif contradiction == 'undated_quantile':
        payload[BOOTSTRAP_KEY_QUANTILE]['bins']['fog|midday'] = [1.2]
    elif contradiction == 'different_quantile_day':
        payload[BOOTSTRAP_KEY_QUANTILE]['bins']['fog|midday'] = [['2026-06-11', 1.2]]
    else:
        payload.pop(BOOTSTRAP_KEY_QUANTILE)

    with pytest.raises(ValueError):
        store.import_bootstrap(payload, expected_signature=signature, allow_unverified_training=True)
    assert before == (
        store.get_bias_state(), store.get_shademap_state(), store.get_quantile_state(),
        store.get_snapshots(), store.get_bootstrap_provenance(),
    )


def test_mixed_weather_import_preserves_distinct_verified_and_analysis_days():
    store = _store()
    signature = 'a' * 16
    day = '2026-06-10'
    payload = _bootstrap(
        shademap_bins={'1:1:0': {'tau': 0.5, 'n': 1}},
        bias_cells={'fog|midday': {'theta': 0.9, 'covariance': 2.0, 'n': 1}},
    )
    payload['site_signature'] = signature
    payload['weather_provenance'] = {
        'weather_source': 'mixed',
        'hours_by_weather_source': {'analysis_fallback': 24, 'as_issued': 24},
    }
    payload['training_provenance'] = {
        'shademap': {'2026-06-09': ['analysis_fallback'], day: ['as_issued']},
        'bias': {day: ['as_issued']},
        'quantile': {day: ['as_issued']},
    }
    payload[BOOTSTRAP_KEY_QUANTILE] = {'bins': {'fog|midday': [[day, 1.2]]}}
    assert set(store.import_bootstrap(payload, expected_signature=signature)) == {
        'bias', 'shademap', 'quantile',
    }
    assert store.get_bootstrap_provenance()['shademap']['days']['2026-06-09'] == [
        'analysis_fallback',
    ]


def test_review_physics_c_bootstrap_opaque_evidence_round_trips():
    days = ["2026-06-02", "2026-06-03", "2026-06-04"]
    payload = _bootstrap({"1:1:0": {"tau": 0.7, "n": 100, "opaque_evidence": days}})
    shade, _ = ingest_bootstrap(ShademapState(), BiasState(), payload)
    assert shade.to_dict()["channels"]["M4"]["1:1:0"]["opaque_evidence"] == days


@pytest.mark.parametrize("days,n", [
    ([], 3),
    (["2026-06-02", "2026-06-02"], 3),
    (["20260602"], 3),
    (["2026-02-31"], 3),
    (["2026-06-02"], 0),
])
def test_review_physics_c_bootstrap_malformed_opaque_evidence_is_rejected(days, n):
    payload = _bootstrap({"1:1:0": {"tau": 0.7, "n": n, "opaque_evidence": days}})
    with pytest.raises(ValueError, match="opaque_evidence"):
        ingest_bootstrap(ShademapState(), BiasState(), payload)


@pytest.mark.parametrize("damage", [
    "sample_count", "bool_version", "text_theta", "missing_covariance",
    "quantile_date", "quantile_value", "quantile_ring", "empty_learner_key",
    "unrecognised_weather", "impossible_date", "empty_sources", "oversized_history",
])
def test_legacy_consent_does_not_bypass_integrity_checks(damage):
    from datetime import date, timedelta

    from custom_components.balcony_solar_forecast.const import BOOTSTRAP_MAX_RANGE_DAYS

    store = _store()
    store.import_bootstrap(_bootstrap(shademap_bins={"1:1:0": {"tau": .6, "n": 7}}))
    before = (store.get_shademap_state(), store.get_snapshots(), store.get_bootstrap_provenance())
    cell = {"theta": .8, "covariance": 1.2, "n": 8}
    payload = _bootstrap(bias_cells={"clear|midday": cell})
    if damage == "sample_count":
        cell["n"] = True
    elif damage == "bool_version":
        payload[BOOTSTRAP_KEY_SHADEMAP]["version"] = True
    elif damage == "text_theta":
        cell["theta"] = "0.8"
    elif damage == "missing_covariance":
        del cell["covariance"]
    elif damage.startswith("quantile_"):
        broken = {"quantile_date": [["2025-02-29", .8]], "quantile_value": [["2026-01-02", False]],
                  "quantile_ring": {"2026-01-02": .8}}
        payload[BOOTSTRAP_KEY_QUANTILE] = {"bins": {"clear|midday": broken[damage]}}
    elif damage == "empty_learner_key":
        payload[BOOTSTRAP_KEY_BIAS]["cells"] = {"": cell}
    else:
        days = {
            "unrecognised_weather": {"2026-06-01": ["not_a_provider"]},
            "impossible_date": {"2026-06-31": ["as_issued"]},
            "empty_sources": {"2026-06-01": []},
        }.get(damage)
        if days is None:
            days = {(date(2019, 1, 1) + timedelta(days=i)).isoformat(): ["as_issued"]
                    for i in range(BOOTSTRAP_MAX_RANGE_DAYS + 1)}
        payload["training_provenance"] = {"shademap": {}, "bias": days, "quantile": {}}
    with pytest.raises(ValueError):
        store.import_bootstrap(payload, allow_unverified_training=True)
    assert before == (store.get_shademap_state(), store.get_snapshots(), store.get_bootstrap_provenance())
    assert not store.get_bias_state().cells and not store.get_quantile_state().bins


async def test_bad_local_origin_does_not_discard_valid_sibling_or_bias_on_restart():
    cell = {"theta": .8, "covariance": 1.2, "n": 8}
    good = {"status": "geometry", "days": {"2026-04-04": ["analysis_fallback"]}}
    saved = {
        "schema_version": STORAGE_DATA_VERSION_V3,
        STORE_KEY_BIAS_STATE: {"cells": {"clear|midday": cell}},
        "bootstrap_provenance": {
            "bias": {"status": "verified", "days": {"2026-04-31": ["as_issued"]}},
            "shademap": good,
            "quantile": {"status": "typo", "days": {}},
        },
    }
    store = _store(saved)
    await store.async_load()
    assert store.get_bootstrap_provenance() == {"shademap": good}
    assert store.get_bias_state().cells["clear|midday"].theta == .8
