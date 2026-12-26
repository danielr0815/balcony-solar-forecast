"""Measure Store timer registrations and the resulting physical writes separately."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from homeassistant.util.json import SerializationError

from custom_components.balcony_solar_forecast import store as store_module
from custom_components.balcony_solar_forecast._operations import LearnerOperations
from custom_components.balcony_solar_forecast.store import ForecastStore


async def test_weather_audit_nightly_and_stop_share_one_routine_write_budget(tmp_path, monkeypatch):
    hass = HomeAssistant(str(tmp_path))

    async def inline_executor(func, *args):
        return func(*args)

    # Keep disk I/O real while making completion independent of executor
    # scheduling in this timer-driven test.
    monkeypatch.setattr(hass, "async_add_executor_job", inline_executor)
    entry_id = "write-budget"
    elapsed = 0.0
    monkeypatch.setattr(store_module, "time", SimpleNamespace(
        monotonic=lambda: elapsed, time=lambda: 1_800_000_000 + elapsed,
    ))
    store = ForecastStore(hass, entry_id)
    backend = store._store
    registrations = []
    deadlines = {}
    writes = []
    async_delay_save = Store.async_delay_save
    write_prepared = Store._write_prepared_data

    def track_registration(storage, data_func, delay):
        if storage.key == backend.key:
            registrations.append(elapsed)
            deadlines[storage] = elapsed + delay
        async_delay_save(storage, data_func, delay)

    def track_physical_write(storage, mode, json_data):
        write_prepared(storage, mode, json_data)
        if storage.key == backend.key:
            writes.append((elapsed, json.loads(json_data)["data"]))

    monkeypatch.setattr(Store, "async_delay_save", track_registration)
    monkeypatch.setattr(Store, "_write_prepared_data", track_physical_write)

    # Advance only this entry's timer. HA still consumes its data factory and
    # writes its real storage envelope.
    async def advance(seconds):
        nonlocal elapsed
        elapsed += seconds
        for storage, when in list(deadlines.items()):
            if when <= elapsed:
                del deadlines[storage]
                await storage._async_callback_delayed_write()

    for hour in range(24):
        store.set_last_payload({"hour": hour}, f"hour-{hour}")
        store.set_curve_audit({"day": "2026-07-01", "revisions_today": {"d0": hour}})
        await advance(301)
        if hour == 1:  # Nightly checkpoint and its separate urgent write.
            store.mark_day_trained("2026-06-30")
            before = len(writes)
            await store.async_flush_pending()
            assert len(writes) == before + 1
            assert store.is_day_trained("2026-06-30")
            nightly = writes.pop()
            assert nightly[1]["trained_days"] == ["2026-06-30"]
        if hour < 23:
            await advance(3299)

    assert len(writes) == 4
    routine_times = [at for at, _ in writes]
    assert all(later - earlier >= 21600 for earlier, later in zip(routine_times, routine_times[1:], strict=False))
    assert len(registrations) == 6  # four executions and two cancelled by urgent saves
    hass.set_state(CoreState.stopping)
    assert await store.async_flush() is False
    assert len(writes) == 4  # HA defers the stop checkpoint to final_write
    hass.set_state(CoreState.final_write)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert len(writes) == 5  # clean shutdown is urgent
    assert writes[-1][1]["last_payload"]["payload"] == {"hour": 23}
    assert writes[-1][1]["curve_audit"]["revisions_today"]["d0"] == 23

    # Reload restores the previous routine cadence after the urgent checkpoint.
    hass.set_state(CoreState.running)
    reloaded = ForecastStore(hass, entry_id)
    await reloaded.async_load()
    reloaded.set_last_payload({"hour": 24}, "hour-24")
    await advance(3599)
    assert len(writes) == 5
    await advance(2)
    assert len(writes) == 6
    assert writes[-1][1]["last_payload"]["payload"] == {"hour": 24}


@pytest.mark.parametrize("error_type", [WriteError, SerializationError])
async def test_failed_ha_checkpoint_is_reported_and_remains_pending(tmp_path, monkeypatch, error_type):
    hass = HomeAssistant(str(tmp_path))

    async def inline_executor(func, *args):
        return func(*args)

    monkeypatch.setattr(hass, "async_add_executor_job", inline_executor)
    store = ForecastStore(hass, "checkpoint-retry")
    disk = Path(store._store.path)
    store.mark_day_trained("2026-07-01")
    await store.async_flush()

    def fail(*_args):
        raise error_type("injected checkpoint failure")

    store.mark_day_trained("2026-07-02")
    with monkeypatch.context() as fault:
        fault.setattr(Store, "_write_prepared_data", fail)
        with pytest.raises(HomeAssistantError, match="checkpoint"):
            await store.async_flush()
    assert json.loads(disk.read_text())["data"]["trained_days"] == ["2026-07-01"]
    assert store._dirty and store._changed_since_checkpoint

    await store.async_flush_pending()
    assert json.loads(disk.read_text())["data"]["trained_days"] == ["2026-07-01", "2026-07-02"]
    assert not store._dirty and not store._changed_since_checkpoint


@pytest.mark.parametrize("at_shutdown", [False, True])
async def test_failed_background_write_can_be_retried(tmp_path, monkeypatch, at_shutdown):
    hass = HomeAssistant(str(tmp_path))

    async def inline_executor(func, *args):
        return func(*args)

    def fail(*_args):
        raise WriteError("injected background write failure")

    monkeypatch.setattr(hass, "async_add_executor_job", inline_executor)
    store = ForecastStore(hass, "background-retry")
    disk = Path(store._store.path)
    store.mark_day_trained("2026-07-01")
    with monkeypatch.context() as fault:
        fault.setattr(Store, "_write_prepared_data", fail)
        if at_shutdown:
            hass.set_state(CoreState.stopping)
            assert await store.async_flush() is False
            hass.set_state(CoreState.final_write)
            hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
            await hass.async_block_till_done()
        else:
            await store._store._async_callback_delayed_write()
    assert not disk.exists()
    assert store._dirty and store._changed_since_checkpoint
    hass.set_state(CoreState.running)

    await store.async_checkpoint()
    assert json.loads(disk.read_text())["data"]["trained_days"] == ["2026-07-01"]


def _biased_import(store):
    return store.plan_bootstrap({
        "schema_version": 1,
        "bias_state": {"cells": {"clear|midday": {"theta": 0.9, "covariance": 1.0, "n": 5}}},
        "shademap_state": {"channels": {}},
    }, allow_unverified_training=True)


@pytest.mark.parametrize("mode", ["stopping", "cancelled_while_stopping", "final_write"])
async def test_rejected_shutdown_import_never_reaches_final_write(tmp_path, monkeypatch, mode):
    hass = HomeAssistant(str(tmp_path))

    async def inline_executor(func, *args):
        return func(*args)

    monkeypatch.setattr(hass, "async_add_executor_job", inline_executor)
    store = ForecastStore(hass, "import-at-shutdown")
    store.set_last_payload({"weather": "old"}, "before-import")
    plan = _biased_import(store)
    if mode == "cancelled_while_stopping":
        task = asyncio.create_task(store.async_apply_bootstrap(plan))
        await asyncio.sleep(0)
        hass.set_state(CoreState.stopping)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        # A subsequent stop flush must still hold the old learner state.
        await store.async_flush()
    else:
        hass.set_state(CoreState.final_write if mode == "final_write" else CoreState.stopping)
        with pytest.raises(HomeAssistantError, match="checkpoint"):
            await store.async_apply_bootstrap(plan)

    assert not store.get_bias_state().cells and not store.get_snapshots()
    hass.set_state(CoreState.final_write)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    persisted = json.loads(Path(store._store.path).read_text())["data"]
    assert persisted["last_payload"]["payload"] == {"weather": "old"}
    assert persisted["bias_state"]["cells"] == {}
    assert persisted["learner_snapshots"] == []


@pytest.mark.parametrize("cancel_after_write_starts", [False, True])
async def test_waiting_import_keeps_old_learners_visible_until_confirmed(
    tmp_path, monkeypatch, cancel_after_write_starts,
):
    hass = HomeAssistant(str(tmp_path))
    entered, finish = asyncio.Event(), asyncio.Event()

    async def controlled_executor(func, *args):
        entered.set()
        await finish.wait()
        return func(*args)

    monkeypatch.setattr(hass, "async_add_executor_job", controlled_executor)
    store = ForecastStore(hass, "concurrent-import")
    store.set_last_payload({"weather": "old"}, "before-import")
    task = asyncio.create_task(store.async_apply_bootstrap(_biased_import(store)))
    try:
        await entered.wait()
        assert not store.get_bias_state().cells and not store.get_snapshots()
        store.set_last_payload({"weather": "new"}, "during-import")
        if cancel_after_write_starts:
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
    finally:
        finish.set()
        (outcome,) = await asyncio.gather(task, return_exceptions=True)

    if cancel_after_write_starts:
        assert isinstance(outcome, asyncio.CancelledError)
    else:
        assert outcome is None
    assert store.get_bias_state().cells["clear|midday"].theta == 0.9
    assert len(store.get_snapshots()) == 1
    assert store.get_last_payload()["payload"] == {"weather": "new"}
    await store._store._async_callback_delayed_write()
    persisted = json.loads(Path(store._store.path).read_text())["data"]
    assert persisted["last_payload"]["payload"] == {"weather": "new"}
    assert persisted["bias_state"]["cells"]["clear|midday"]["theta"] == 0.9


async def test_due_routine_write_cannot_persist_unconfirmed_import(tmp_path, monkeypatch):
    hass = HomeAssistant(str(tmp_path))
    entered, finish = asyncio.Event(), asyncio.Event()
    async_save = Store.async_save
    write_prepared = Store._write_prepared_data

    async def inline_executor(func, *args):
        return func(*args)

    async def wait_before_registering_checkpoint(storage, data):
        entered.set()
        await finish.wait()
        await async_save(storage, data)

    def fail_checkpoint(storage, mode, json_data):
        if finish.is_set():
            raise WriteError("injected checkpoint failure")
        write_prepared(storage, mode, json_data)

    monkeypatch.setattr(hass, "async_add_executor_job", inline_executor)
    monkeypatch.setattr(Store, "async_save", wait_before_registering_checkpoint)
    monkeypatch.setattr(Store, "_write_prepared_data", fail_checkpoint)
    store = ForecastStore(hass, "pending-routine-import")
    store.set_last_payload({"weather": "old"}, "before-import")
    task = asyncio.create_task(store.async_apply_bootstrap(_biased_import(store)))
    try:
        await entered.wait()
        await store._store._async_callback_delayed_write()
    finally:
        finish.set()
        with pytest.raises(HomeAssistantError, match="checkpoint"):
            await task

    persisted = json.loads(Path(store._store.path).read_text())["data"]
    assert persisted["last_payload"]["payload"] == {"weather": "old"}
    assert persisted["bias_state"]["cells"] == {}
    assert persisted["learner_snapshots"] == []


@pytest.mark.parametrize("write_fails", [False, True])
async def test_twice_cancelled_import_joins_executor_before_entry_close(
    tmp_path, monkeypatch, write_fails,
):
    hass = HomeAssistant(str(tmp_path))
    operations = LearnerOperations()
    entered, finish = asyncio.Event(), asyncio.Event()
    physical_writes = []
    executor_jobs = []
    write_prepared = Store._write_prepared_data

    def record_write(storage, mode, json_data):
        write_prepared(storage, mode, json_data)
        physical_writes.append(json.loads(json_data)["data"])

    async def controlled_executor(func, *args):
        if executor_jobs:
            return func(*args)

        async def running_disk_write():
            entered.set()
            await finish.wait()
            if write_fails:
                raise WriteError("injected first write failure")
            return func(*args)

        # A cancelled async waiter cannot interrupt an already running write.
        job = asyncio.create_task(running_disk_write())
        executor_jobs.append(job)
        return await asyncio.shield(job)

    monkeypatch.setattr(Store, "_write_prepared_data", record_write)
    monkeypatch.setattr(hass, "async_add_executor_job", controlled_executor)
    store = ForecastStore(hass, "repeated-cancel-import")
    store.set_last_payload({"weather": "old"}, "before-import")

    async def import_learners():
        async with operations.work(mutate=True):
            await store.async_apply_bootstrap(_biased_import(store))

    async def close_entry():
        await operations.close()
        await store.async_close()

    task = asyncio.create_task(import_learners())
    await entered.wait()
    store.set_last_payload({"weather": "new"}, "during-import")
    task.cancel()
    await asyncio.sleep(0)  # The caller is joining the in-flight write.
    closing = asyncio.create_task(close_entry())  # Cancels the caller again.
    try:
        await asyncio.sleep(0)
        assert task.cancelling() == 2
        assert not closing.done()
        assert not physical_writes
    finally:
        finish.set()
        outcome, close_outcome, *_ = await asyncio.gather(
            task, closing, *executor_jobs, return_exceptions=True,
        )

    assert close_outcome is None
    if write_fails:
        assert isinstance(outcome, HomeAssistantError)
        assert not store.get_bias_state().cells and not store.get_snapshots()
    else:
        assert isinstance(outcome, asyncio.CancelledError)
        assert store.get_bias_state().cells["clear|midday"].theta == 0.9
        assert len(store.get_snapshots()) == 1
    assert [
        (bool(data["bias_state"]["cells"]), data["last_payload"]["payload"]["weather"])
        for data in physical_writes
    ] == ([(False, "new")] if write_fails else [(True, "old"), (True, "new")])
    assert json.loads(Path(store._store.path).read_text())["data"] == physical_writes[-1]
