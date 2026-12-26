"""The real import action validates and persists a learner replacement atomically."""
import json
from pathlib import Path

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError

from tests.integration.helpers import DOMAIN, start_advanced, user_data


async def test_import_action_validates_previews_and_retries_atomic_checkpoint(real_hass, monkeypatch):
    hass = real_hass
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(flow["flow_id"], user_data())
    await hass.async_block_till_done()
    entry = created["result"]
    coord = hass.data[DOMAIN][entry.entry_id]
    store = coord._store
    # Ensure a real checkpoint exists even when the initial refresh has no pending writes.
    store.mark_day_trained("2026-06-01")
    await store.async_checkpoint()
    path = Path(store._store.path)

    def persisted_learners():
        saved = json.loads(path.read_text(encoding="utf-8"))["data"]
        return saved["bias_state"], saved["shademap_state"], saved["learner_snapshots"]

    before = persisted_learners()
    admin = await hass.auth.async_create_system_user("Import administrator", group_ids=[GROUP_ID_ADMIN])

    async def call_import(payload, *, dry_run=False):
        response = await hass.services.async_call(
            DOMAIN, "import_bootstrap",
            {"payload": payload, "entry_id": entry.entry_id,
             "allow_unverified_training": True, "dry_run": dry_run},
            blocking=True, return_response=True, context=Context(user_id=admin.id),
        )
        return response["result"]

    payload = {
        "schema_version": 1,
        "bias_state": {"cells": {"clear|midday": {"theta": 0.9, "covariance": 1.0, "n": 5}}},
        "shademap_state": {"channels": {}},
    }
    for dry_run in (True, False):
        with pytest.raises(ServiceValidationError, match="unsupported bootstrap schema 999"):
            await call_import({**payload, "schema_version": 999}, dry_run=dry_run)

    preview = await call_import(payload, dry_run=True)
    assert preview["target"] == {"entry_id": entry.entry_id, "title": entry.title}
    assert preview["applied"] is False
    assert preview["sections"]["bias"] == {"action": "replace", "before": {"cells": 0}, "after": {"cells": 1}}
    assert not coord._bias_state.cells and not store.get_snapshots()
    assert persisted_learners() == before

    write_prepared = Store._write_prepared_data

    def fail_import_checkpoint(storage, mode, json_data):
        if storage.key == store._store.key:
            raise WriteError("injected learner checkpoint failure")
        write_prepared(storage, mode, json_data)

    with monkeypatch.context() as fault:
        fault.setattr(Store, "_write_prepared_data", fail_import_checkpoint)
        with pytest.raises(HomeAssistantError, match="checkpoint"):
            await call_import(payload)
    assert not coord._bias_state.cells and not store.get_snapshots()
    assert persisted_learners() == before

    applied = await call_import(payload)
    assert applied["applied"] is True
    assert coord._bias_state.cells["clear|midday"].theta == pytest.approx(0.9)
    bias, _, snapshots = persisted_learners()
    assert bias["cells"]["clear|midday"]["theta"] == pytest.approx(0.9)
    assert len(snapshots) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    restored = hass.data[DOMAIN][entry.entry_id]
    assert restored._bias_state.cells["clear|midday"].theta == pytest.approx(0.9)
    assert len(restored._store.get_snapshots()) == 1
