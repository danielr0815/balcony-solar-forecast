"""Structural editor validation and draft retention through HA's flow manager."""

from copy import deepcopy

import pytest
from homeassistant.data_entry_flow import FlowResultType

from tests.integration.helpers import DOMAIN


def _defaults(form):
    return {key.schema: key.default() for key in form["data_schema"].schema if callable(key.default)}


async def _advanced(hass):
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(menu["flow_id"], {"next_step_id": "advanced"})


_PLANE = {"name": "Roof", "azimuth_deg": 180, "tilt_deg": 30, "wp": 400}
_HORIZON_ROW = {"azimuth_deg": 180, "elevation_deg": 20, "tau": 0.1}


@pytest.mark.parametrize(("site_changes", "path", "code"), [
    ({"planes": [None]}, "site.planes[0]", "site_malformed"),
    ({"planes": [{**_PLANE, "wp": True}]}, "site.planes[0].wp", "bad_wp"),
    ({"planes": [{**_PLANE, "name": " "}]}, "site.planes[0].name", "plane_no_name"),
    ({"planes": [{**_PLANE, "actual_entity": []}]}, "site.planes[0].actual_entity", "invalid_sensor_id"),
    ({"planes": [{**_PLANE, "actual_entity": "switch.power"}]}, "site.planes[0].actual_entity", "invalid_sensor_id"),
    ({"planes": [{**_PLANE, "horizon": [{**_HORIZON_ROW, "tau_points": [[5, 0.4, 0.9]]}]}]},
     "site.planes[0].horizon[0].tau_points[0]", "bad_tau_points"),
    ({"groups": [{"name": "Inverter", "plane_names": "A", "ac_limit_w": 800}]},
     "site.groups[0].plane_names", "site_malformed"),
    ({"plane_typo": []}, "site.plane_typo", "site_unknown_key"),
])
async def test_real_advanced_rejects_malformed_site_and_keeps_draft(real_hass, site_changes, path, code):
    form = await _advanced(real_hass)
    draft = _defaults(form)
    draft["name"] = "Validation example"
    draft["site"] = {**draft["site"], "groups": [], **site_changes}
    result = await real_hass.config_entries.flow.async_configure(form["flow_id"], draft)

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"site": code}
    assert result["description_placeholders"]["validation_path"] == path
    assert _defaults(result)["site"] == draft["site"]
    assert not real_hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("with_form_error", [False, True])
async def test_real_reconfigure_keeps_optional_fields_cleared(real_hass, with_form_error):
    hass = real_hass
    form = await _advanced(hass)
    draft = _defaults(form)
    draft.update(name="Draft example", ac_actual_entity="sensor.old_meter", ac_actual_invert=True,
                 albedo=.31, bifacial_beam_gain=1.2)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], draft)
    assert result["type"] == FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()

    # The old source has changed dimension. It would block the save if the
    # measurement check still read it from the submitted object.
    hass.states.async_set("sensor.old_meter", "5", {"unit_of_measurement": "kWh"})
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id},
    )
    draft = _defaults(form)
    fields = ("ac_actual_entity", "ac_actual_invert", "albedo", "bifacial_beam_gain")
    for key in fields:
        draft.pop(key, None)
    draft["site"] = deepcopy(dict(entry.data["site"]))
    if with_form_error:
        draft["site"]["planes"][0]["wp"] = -1
        result = await hass.config_entries.flow.async_configure(form["flow_id"], draft)
        assert result["errors"] == {"site": "bad_wp"}
        for field in ("ac_actual_entity", "albedo", "bifacial_beam_gain"):
            key = next(key for key in result["data_schema"].schema if key.schema == field)
            assert key.description["suggested_value"] is None
        draft = _defaults(result)
        assert not draft.get("ac_actual_invert")
        assert all(field not in draft["site"] for field in fields)
        draft["site"]["planes"][0]["wp"] = 425

    preview = await hass.config_entries.flow.async_configure(form["flow_id"], draft)
    assert preview["step_id"] == "confirm_changes"
    await hass.config_entries.flow.async_configure(form["flow_id"], {})
    await hass.async_block_till_done()
    assert all(field not in entry.data["site"] for field in fields)
    if with_form_error:
        assert entry.data["site"]["planes"][0]["wp"] == 425

    # A runtime options save must not restore the old structural settings.
    options = await hass.config_entries.options.async_init(entry.entry_id)
    update = {**_defaults(options), "quantiles_enabled": False}
    await hass.config_entries.options.async_configure(options["flow_id"], update)
    await hass.async_block_till_done()
    assert entry.options["quantiles_enabled"] is False
    assert all(field not in entry.data["site"] for field in fields)
