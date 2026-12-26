"""HA persists the pre-classifier backup through migration and a second reload."""

from homeassistant.helpers.storage import Store

from custom_components.balcony_solar_forecast.const import STORAGE_VERSION
from custom_components.balcony_solar_forecast.core.config_fingerprint import (
    site_fingerprint,
)
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    DriftState,
    QuantileState,
)
from tests.integration.helpers import DOMAIN, start_advanced, user_data


async def test_prior_classifier_backup_survives_two_real_ha_setups(real_hass):
    hass = real_hass
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(flow["flow_id"], user_data())
    entry = created["result"]
    await hass.async_block_till_done()
    original = hass.data[DOMAIN][entry.entry_id]
    old = site_fingerprint(original._site, classifier_version=2)
    assert await hass.config_entries.async_unload(entry.entry_id)
    disk = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    data = await disk.async_load()
    key = "clear|midday"
    data.pop("classifier_version", None)
    data["config_fingerprint"] = old
    data["bias_state"] = BiasState(cells={key: BiasCell(.91, .001, 150)}).to_dict()
    data["quantile_state"] = QuantileState(bins={key: [["2026-03-04", .81]]}).to_dict()
    data["drift_state"] = DriftState(day_ahead_loss_streak=3).to_dict()
    await disk.async_save(data)

    for _ in range(2):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        current = hass.data[DOMAIN][entry.entry_id]
        assert current.store_stats()["classifier_backup_at"]
        assert current._bias_state.cells[key].theta == .91
        assert not current._quantile_state.bins
        assert await hass.config_entries.async_unload(entry.entry_id)
        state = await disk.async_load()
        assert state["classifier_version"] == 3
        assert state["classifier_backup"]["config_fingerprint"] == old
        for section in ("bias_state", "quantile_state", "drift_state"):
            assert state["classifier_backup"][section] == data[section]
