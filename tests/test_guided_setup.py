"""Guided setup validates generic sites before its first persistent write."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests.helpers.setup_flow import make_setup_flow


def panel(**changes):
    return {"name": "East", "azimuth_deg": 90, "tilt_deg": 70, "wp": 400, **changes}


def inverter(**changes):
    return {"name": "WR", "ac_limit_w": 800, "inverter_efficiency": .91, **changes}


def defaults(form):
    return {key.schema: key.default() for key in form["data_schema"].schema if callable(key.default)}


async def start(flow, **changes):
    return await flow.async_step_guided({"name": "Example", "latitude": 35, "longitude": 139, **changes})


async def test_guided_group_settings_entered_once_and_site_only_commits_after_review(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    assert (await flow.async_step_user())["menu_options"] == ["guided", "advanced"]
    first = await start(flow)
    assert {"ac_limit_w", "inverter_efficiency"}.isdisjoint(defaults(first))
    assert (await flow.async_step_guided_panel(panel(add_panel=True)))["step_id"] == "guided_group"
    second = await flow.async_step_guided_group(inverter())
    assert defaults(second)["group"] == "1"
    assert {"ac_limit_w", "inverter_efficiency"}.isdisjoint(defaults(second))
    assert "actual_entity" not in flow._guided_panel_defaults
    review = await flow.async_step_guided_panel(panel(name="West", azimuth_deg=270, group="1"))
    assert review["step_id"] == "guided_review"
    assert "91.0%" in review["description_placeholders"]["groups"]
    assert not writes
    result = await flow.async_step_guided_review({"action": "create"})
    assert result["type"] == "create_entry"
    assert len(writes) == 1
    site = writes[0]["data"]["site"]
    assert (site["latitude"], site["longitude"]) == (35, 139)
    assert [p["azimuth_deg"] for p in site["planes"]] == [90, 270]
    assert site["groups"] == [{
        "name": "WR", "plane_names": ["East", "West"], "ac_limit_w": 800,
        "inverter_efficiency": .91,
    }]
    assert "fetch_interval_seconds" in writes[0]["data"]


@pytest.mark.parametrize("unit", ["W", "kW", "kWh"])
async def test_sensor_metadata_is_checked_before_panel_acceptance(monkeypatch, unit):
    state = SimpleNamespace(attributes={"unit_of_measurement": unit})
    flow, writes = make_setup_flow(monkeypatch, {"sensor.port": state})
    await start(flow)
    result = await flow.async_step_guided_panel(panel(actual_entity="sensor.port"))
    if unit == "kWh":
        assert result["errors"]["base"] == "invalid_power_source"
        assert flow._setup_draft["site"]["planes"] == []
    else:
        assert result["step_id"] == "guided_group"
        review = await flow.async_step_guided_group(inverter())
        assert "sensor.port" in review["description_placeholders"]["panels"]
    assert not writes


async def test_invalid_module_sources_and_group_names_leave_draft_unchanged(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    assert (await start(flow, name=" "))["errors"] == {"name": "name_required"}
    await start(flow)
    await flow.async_step_guided_panel(panel(add_panel=True, actual_entity="sensor.port"))
    blank = await flow.async_step_guided_group(inverter(name=" "))
    assert blank["errors"] == {"name": "name_required"}
    await flow.async_step_guided_group(inverter())
    before = deepcopy(flow._setup_draft)
    duplicate = await flow.async_step_guided_panel(panel(name="West", actual_entity="sensor.port"))
    assert duplicate["errors"]["base"] == "duplicate_actual_entity"
    duplicate_module = await flow.async_step_guided_panel(panel(group="0"))
    assert duplicate_module["errors"]["base"] == "plane_dup_name"
    await flow.async_step_guided_panel(panel(name="West", group="0"))
    conflict = await flow.async_step_guided_group(inverter(ac_limit_w=600))
    assert conflict["errors"] == {"name": "guided_group_conflict"}
    assert flow._setup_draft == before
    assert not writes


async def test_review_advanced_editor_retains_setup_and_missing_drafts_restart(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    assert (await flow.async_step_guided_panel())["step_id"] == "guided"
    assert (await flow.async_step_guided_group())["step_id"] == "guided"
    assert (await flow.async_step_guided_review())["step_id"] == "guided"
    await start(flow)
    assert (await flow.async_step_guided_review())["step_id"] == "guided_panel"
    await flow.async_step_guided_panel(panel())
    await flow.async_step_guided_group(inverter())
    result = await flow.async_step_guided_review({"action": "advanced"})
    assert result["step_id"] == "user"
    assert defaults(result)["site"]["planes"][0]["name"] == "East"
    assert not writes


async def test_ac_meter_and_polarity_survive_panel_review(monkeypatch):
    state = SimpleNamespace(attributes={"unit_of_measurement": "kWh"})
    flow, writes = make_setup_flow(monkeypatch, {"sensor.energy": state})
    invalid = await start(flow, ac_actual_entity="sensor.energy")
    assert invalid["errors"] == {"ac_actual_entity": "invalid_power_source"}
    await start(flow, ac_actual_entity="sensor.ac", ac_actual_invert=True)
    conflict = await flow.async_step_guided_panel(panel(actual_entity="sensor.ac"))
    assert conflict["errors"] == {"base": "measurement_role_collision"}
    await flow.async_step_guided_panel(panel())
    review = await flow.async_step_guided_group(inverter())
    assert review["description_placeholders"]["ac_source"] == "sensor.ac"
    entry = await flow.async_step_guided_review({"action": "create"})
    assert entry["data"]["site"]["ac_actual_entity"] == "sensor.ac"
    assert entry["data"]["site"]["ac_actual_invert"] is True
    assert len(writes) == 1


async def test_edit_third_of_eight_modules_without_affecting_other_modules(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    form = await start(flow)
    assert "group_name" not in defaults(form), "group settings belong to a separate form"
    await flow.async_step_guided_panel(panel(name="M1", add_panel=True, actual_entity="sensor.p1"))
    await flow.async_step_guided_group(inverter(name="North", ac_limit_w=600))
    await flow.async_step_guided_panel(panel(name="M2", group="0", add_panel=True, actual_entity="sensor.p2"))
    await flow.async_step_guided_group(inverter(name="South"))
    for number in range(3, 9):
        review = await flow.async_step_guided_panel(
            panel(name=f"M{number}", group="1", add_panel=True, actual_entity=f"sensor.p{number}"),
        )
    assert review["step_id"] == "guided_review"
    assert "add_panel" not in review["data_schema"].schema["action"].config["options"]
    assert not writes

    original = deepcopy(flow._setup_draft["site"])
    assert (await flow.async_step_guided_review({"action": "edit_panel"}))["step_id"] == "guided_choose"
    invalid = await flow.async_step_guided_choose({"name": "Invalid"})
    assert invalid["errors"] == {"name": "guided_selection_required"}
    edit = await flow.async_step_guided_choose({"name": "M3"})
    source_field = next(key for key in edit["data_schema"].schema if key.schema == "actual_entity")
    assert source_field.description["suggested_value"] == "sensor.p3"
    assert defaults(edit)["name"] == "M3"
    assert defaults(edit)["group"] == "1"
    await flow.async_step_guided_panel(panel(name="M3", group="2", azimuth_deg=180, actual_entity="sensor.p3"))
    edited = flow._setup_draft["site"]
    assert edited["planes"][:2] + edited["planes"][3:] == original["planes"][:2] + original["planes"][3:]
    assert edited["planes"][2]["azimuth_deg"] == 180
    assert edited["groups"][1]["plane_names"] == ["M2", "M3"]
    assert edited["groups"][0]["plane_names"] == ["M1", "M4", "M5", "M6", "M7", "M8"]

    await flow.async_step_guided_review({"action": "edit_group"})
    group_form = await flow.async_step_guided_choose({"name": "South"})
    assert defaults(group_form)["ac_limit_w"] == 800
    await flow.async_step_guided_group(inverter(name="South", ac_limit_w=400, inverter_efficiency=.88))
    await flow.async_step_guided_review({"action": "remove_panel"})
    await flow.async_step_guided_choose({"name": "M8"})
    result = await flow.async_step_guided_review({"action": "create"})
    site = result["data"]["site"]
    assert [p["name"] for p in site["planes"]] == [f"M{i}" for i in range(1, 8)]
    assert site["groups"][1]["ac_limit_w"] == 400
    assert site["groups"][1]["inverter_efficiency"] == .88
    assert "M8" not in site["groups"][0]["plane_names"]
    assert len(writes) == 1


async def test_removing_last_module_keeps_location_and_restarts_module_entry(monkeypatch):
    flow, writes = make_setup_flow(monkeypatch)
    await start(flow)
    await flow.async_step_guided_panel(panel())
    await flow.async_step_guided_group(inverter())
    await flow.async_step_guided_review({"action": "remove_panel"})
    result = await flow.async_step_guided_choose({"name": "East"})
    assert result["step_id"] == "guided_panel"
    assert flow._setup_draft["site"]["groups"] == []
    assert flow._setup_draft["site"]["latitude"] == 35
    assert not writes
