"""Restricted services use the Home Assistant admin contract, including dry runs."""
from unittest.mock import AsyncMock

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_READ_ONLY, GROUP_ID_USER
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized

from custom_components.balcony_solar_forecast import _bootstrap, _services
from tests.integration.helpers import DOMAIN


@pytest.mark.parametrize(('action', 'module', 'handler', 'data', 'response_only'), [
    ('import_bootstrap', _services, '_handle_import_bootstrap', {'path': 'training.json'}, False),
    ('run_bootstrap', _bootstrap, 'async_run_bootstrap', {'dry_run': True}, True),
    ('rollback_learners', _services, '_handle_rollback_learners', {}, False),
    ('reset_day_ahead_bias', _services, '_handle_reset_day_ahead_bias', {}, False),
    ('install_dashboard', _services, '_handle_install_dashboard', {}, False),
    ('review_dc_day', _services, '_handle_review_dc_day', {'date': '2026-12-10'}, True),
    ('review_ac_day', _services, '_handle_review_ac_day', {'date': '2026-12-10'}, True),
    ('review_forecast_leads', _services, '_handle_review_forecast_leads', {'date': '2026-12-10'}, True),
], ids=["import", "run", "rollback", "reset", "dashboard", "review", "ac", "leads"])
async def test_learner_action_validates_admin_before_handler(
    real_hass, monkeypatch, action, module, handler, data, response_only,
):
    hass = real_hass
    worker = AsyncMock(return_value={'test_response': True})
    monkeypatch.setattr(module, handler, worker)
    _services.async_register_services(hass)
    for group in (GROUP_ID_READ_ONLY, GROUP_ID_USER):
        restricted = await hass.auth.async_create_system_user(group, group_ids=[group])
        denied = False
        try:
            await hass.services.async_call(DOMAIN, action, data, blocking=True,
                                           return_response=True, context=Context(user_id=restricted.id))
        except Unauthorized:
            denied = True
        assert denied, f"{action} allowed a member of {group}"
        worker.assert_not_awaited()

    admin = await hass.auth.async_create_system_user('Administrator', group_ids=[GROUP_ID_ADMIN])

    for context in (Context(user_id=admin.id), Context()):
        response = await hass.services.async_call(DOMAIN, action, data, blocking=True,
                                                  return_response=True, context=context)
        assert response == {'test_response': True}
    assert worker.await_count == 2

    if response_only:
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(DOMAIN, action, data, blocking=True)
        assert err.value.translation_key == "service_lacks_response_request"
    else:
        await hass.services.async_call(DOMAIN, action, data, blocking=True)
        assert worker.await_count == 3
