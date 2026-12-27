"""Real HA wizard creates generic multi-orientation sites only after review."""
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

from tests.integration.helpers import DOMAIN


async def test_real_guided_setup_two_orientations_and_review(real_hass):
    hass = real_hass
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={'source': 'user'})
    assert flow['type'] == FlowResultType.MENU
    assert flow['menu_options'] == ['guided', 'advanced']
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {'next_step_id': 'guided'})
    assert flow['step_id'] == 'guided'
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {'name': 'Generic balcony', 'latitude': 35, 'longitude': 139})
    assert flow['step_id'] == 'guided_panel'
    east = {'name': 'East', 'azimuth_deg': 90, 'tilt_deg': 70, 'wp': 400, 'add_panel': True}
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], east)
    assert flow['step_id'] == 'guided_group'
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {
        'name': 'Common inverter', 'ac_limit_w': 600, 'inverter_efficiency': .96,
    })
    assert flow['step_id'] == 'guided_panel'
    assert not hass.config_entries.async_entries(DOMAIN)
    west = {**east, 'name': 'West', 'azimuth_deg': 270, 'group': '1', 'add_panel': False}
    review = await hass.config_entries.flow.async_configure(flow['flow_id'], west)
    assert review['step_id'] == 'guided_review'
    assert 'East' in review['description_placeholders']['panels']
    assert 'West' in review['description_placeholders']['groups']
    assert not hass.config_entries.async_entries(DOMAIN)
    choose = await hass.config_entries.flow.async_configure(review['flow_id'], {'action': 'edit_panel'})
    assert choose['step_id'] == 'guided_choose'
    edit = await hass.config_entries.flow.async_configure(choose['flow_id'], {'name': 'West'})
    assert edit['step_id'] == 'guided_panel'
    review = await hass.config_entries.flow.async_configure(edit['flow_id'], {
        **{key: value for key, value in west.items() if key != 'add_panel'},
        'tilt_deg': 55,
    })
    created = await hass.config_entries.flow.async_configure(review['flow_id'], {'action': 'create'})
    assert created['type'] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = created['result']
    assert entry.state is ConfigEntryState.LOADED
    site = entry.data['site']
    assert (site['latitude'], site['longitude']) == (35, 139)
    assert [p['azimuth_deg'] for p in site['planes']] == [90, 270]
    assert [p['tilt_deg'] for p in site['planes']] == [70, 55]
    assert all(not p.get('actual_entity') for p in site['planes'])
    assert site['groups'][0]['plane_names'] == ['East', 'West']
    assert len(site['groups']) == 1


async def test_guided_review_can_open_advanced_editor_without_losing_panels(real_hass):
    hass = real_hass
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={'source': 'user'})
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {'next_step_id': 'guided'})
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {'name': 'One panel', 'latitude': 52, 'longitude': 13})
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {
        'name': 'Panel A', 'azimuth_deg': 180, 'tilt_deg': 30, 'wp': 450,
        'add_panel': False})
    assert flow['step_id'] == 'guided_group'
    flow = await hass.config_entries.flow.async_configure(flow['flow_id'], {
        'name': 'Inverter A', 'ac_limit_w': 800, 'inverter_efficiency': .96,
    })
    advanced = await hass.config_entries.flow.async_configure(flow['flow_id'], {'action': 'advanced'})
    assert advanced['type'] == FlowResultType.FORM
    assert not hass.config_entries.async_entries(DOMAIN)
    values = {key.schema: key.default() for key in advanced['data_schema'].schema if callable(key.default)}
    assert values['site']['planes'][0]['name'] == 'Panel A'
    assert values['site']['planes'][0]['wp'] == 450


async def test_ui_duplicate_name_is_correctable(real_hass):
    from tests.integration.helpers import start_advanced, user_data

    manager = real_hass.config_entries.flow
    existing = await start_advanced(real_hass)
    await manager.async_configure(existing["flow_id"], user_data("Demo"))
    await real_hass.async_block_till_done()
    menu = await manager.async_init(DOMAIN, context={"source": "user"})
    flow_id = menu["flow_id"]
    await manager.async_configure(flow_id, {"next_step_id": "guided"})
    location = {"latitude": 52, "longitude": 13}
    conflict = await manager.async_configure(flow_id, {**location, "name": " dEMO "})
    assert conflict["errors"] == {"name": "already_configured"}
    assert conflict["step_id"] == "guided"
    corrected = await manager.async_configure(flow_id, {**location, "name": "Second"})
    assert corrected["step_id"] == "guided_panel"


async def test_ui_late_duplicate_keeps_draft(real_hass):
    from tests.integration.helpers import start_advanced, user_data

    manager = real_hass.config_entries.flow
    menu = await manager.async_init(DOMAIN, context={"source": "user"})
    flow_id = menu["flow_id"]
    await manager.async_configure(flow_id, {"next_step_id": "guided"})
    await manager.async_configure(flow_id, {"latitude": 52, "longitude": 13, "name": "Demo"})
    await manager.async_configure(flow_id, {
        "name": "East", "azimuth_deg": 90, "tilt_deg": 45, "wp": 430, "add_panel": False})
    await manager.async_configure(flow_id, {"name": "WR", "ac_limit_w": 600, "inverter_efficiency": .95})
    other = await start_advanced(real_hass)
    await manager.async_configure(other["flow_id"], user_data("dEMO"))
    await real_hass.async_block_till_done()
    conflict = await manager.async_configure(flow_id, {"action": "create"})
    assert conflict["type"] == FlowResultType.FORM
    assert conflict["errors"] == {"name": "already_configured"}
    values = {key.schema: key.default() for key in conflict["data_schema"].schema if callable(key.default)}
    created = await manager.async_configure(flow_id, {**values, "name": "Second"})
    await real_hass.async_block_till_done()
    assert created["result"].data["site"]["groups"][0]["plane_names"] == ["East"]
