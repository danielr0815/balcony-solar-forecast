"""Verify what would, and would not, substantiate a Hoymiles sleep diagnosis."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("homeassistant")

from homeassistant.core import State
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _dc_edges

DAY = date(2026, 3, 20)
MIDNIGHT = datetime(2026, 3, 20, tzinfo=UTC)
WAKE = MIDNIGHT.replace(hour=6, minute=12)
OFF = MIDNIGHT.replace(hour=18, minute=12)
PREVIOUS = MIDNIGHT - timedelta(hours=6)
FOLLOWING = WAKE + timedelta(days=1)
POWER = {"unit_of_measurement": "W", "device_class": "power"}
ENERGY = {"unit_of_measurement": "Wh", "device_class": "energy", "state_class": "total_increasing"}


def _state(entity, at, value, attrs=None):
    return State(entity, str(value), attrs, last_updated=at)


@pytest.fixture
def scenario(monkeypatch):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import history

    entries = {}
    states = {}
    stats = {}
    planes = []
    queries = []
    jobs = []
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    monkeypatch.setattr(dt_util, "utcnow", lambda: FOLLOWING + timedelta(hours=1))

    for port, module in enumerate(("left", "right")):
        power, error, daily, total = (
            f"sensor.{module}_{suffix}" for suffix in ("watts", "faults", "today", "lifetime")
        )
        for (sensor, field, unit, device_class) in (
            (power, "power", "W", "power"),
            (error, "error_code", None, None),
            (daily, "energy_daily", "Wh", "energy"),
            (total, "energy_total", "Wh", "energy"),
        ):
            entries[sensor] = SimpleNamespace(
                entity_id=sensor, unique_id=f"hoymiles_this_entry_pv_data[{port}].{field}",
                platform="hoymiles_wifi", device_id="inverter-A", config_entry_id="config",
                id=sensor, disabled=False, unit_of_measurement=unit, original_device_class=device_class,
                capabilities={"state_class": "total_increasing"},
                created_at=PREVIOUS - timedelta(days=1), modified_at=PREVIOUS - timedelta(days=1),
            )
        skew = timedelta(milliseconds=10 * port)
        wake = WAKE + skew
        off = OFF + skew
        states[power] = [
            _state(power, PREVIOUS, "unavailable"),
            _state(power, wake, 0.4, POWER),
            _state(power, MIDNIGHT.replace(hour=12), 10, POWER),
            _state(power, off - timedelta(minutes=1), 0.2, POWER),
            _state(power, off, "unavailable"),
        ]
        states[error] = [
            _state(error, PREVIOUS, "unavailable"),
            _state(error, wake, 0),
            _state(error, off, "unavailable"),
        ]
        states[daily] = [
            _state(daily, wake, 0, ENERGY),
            _state(daily, MIDNIGHT.replace(hour=12), 90, ENERGY),
            _state(daily, off, "unavailable"),
            _state(daily, FOLLOWING, 0, ENERGY),
        ]
        states[total] = [
            _state(total, PREVIOUS - timedelta(minutes=10), 1000, ENERGY),
            _state(total, wake, 1000, ENERGY),
            _state(total, MIDNIGHT.replace(hour=12), 1090, ENERGY),
            _state(total, off, "unavailable"),
            _state(total, FOLLOWING, 1090, ENERGY),
        ]
        first_bucket = MIDNIGHT.replace(hour=6, minute=10)
        last_bucket = MIDNIGHT.replace(hour=18, minute=10)
        stats[module] = [
            {"start": first_bucket + timedelta(minutes=5 * n), "min": 10, "mean": 10, "max": 10}
            for n in range(145)
        ]
        stats[module][0] = {"start": first_bucket, "min": 0.4, "mean": 0.4, "max": 0.4}
        stats[module][-1] = {"start": last_bucket, "min": 0.2, "mean": 0.2, "max": 0.2}
        planes.append(SimpleNamespace(name=module, actual_entity=power, wp=400))

    registry = SimpleNamespace(
        async_get=entries.get,
        async_get_entity_id=lambda domain, platform, unique: next(
            (entry.entity_id for entry in entries.values() if entry.unique_id == unique), None
        ),
    )
    hass = SimpleNamespace(data={_dc_edges.er.DATA_REGISTRY: registry})
    coord = SimpleNamespace(hass=hass, _site=SimpleNamespace(latitude=0, longitude=0, planes=planes))

    def query(hass, before, after, **options):
        queries.append((before, after, options))
        return {entity: states[entity] for entity in options["entity_ids"]}

    async def executor_job(job):
        jobs.append(job)
        return job()

    monkeypatch.setattr(_dc_edges.er, "async_get", lambda hass: registry)
    monkeypatch.setattr(recorder, "get_instance", lambda hass: SimpleNamespace(async_add_executor_job=executor_job))
    monkeypatch.setattr(history, "get_significant_states", query)
    return SimpleNamespace(coord=coord, entries=entries, stats=stats, states=states, queries=queries, jobs=jobs)


@pytest.mark.asyncio
async def test_registry_pair_has_one_batched_read_and_preserves_partial_dc(scenario):
    before = list(scenario.stats["left"])
    result = await _dc_edges.async_edge_evidence(scenario.coord, DAY, scenario.stats)

    assert len(scenario.jobs) == 1
    assert scenario.queries == [(MIDNIGHT - timedelta(days=1), FOLLOWING + timedelta(hours=1), {
        "entity_ids": sorted(scenario.entries),
        "include_start_time_state": False,
        "significant_changes_only": False,
    })]
    assert set(result) == {"left", "right"}
    for record, skew in zip(result.values(), (timedelta(0), timedelta(milliseconds=10)), strict=True):
        assert record == {
            "status": "sleep_consistent", "start_status": "sleep_consistent",
            "end_status": "sleep_consistent", "counter_wh": 90,
            "counter_basis": "hoymiles_firmware_ac_estimate",
            "first_power_at": (WAKE + skew).isoformat(),
            "last_power_at": (OFF + skew - timedelta(minutes=1)).isoformat(),
            "unavailable_at": (OFF + skew).isoformat(),
        }
    assert scenario.stats["left"] == before


@pytest.mark.asyncio
@pytest.mark.parametrize(("damage", "overall", "start_status", "end_status"), [
    ("asymmetric", "edges_unverified", "asymmetric_port_transition", "sleep_consistent"),
    ("early_off", "edges_unverified", "sleep_consistent", "outside_twilight"),
    ("high_wake", "edges_unverified", "edge_power_high", "sleep_consistent"),
    ("unknown_night", "edges_unverified", "wake_transition_missing", "sleep_consistent"),
    ("fault", "error_code_unverified", "sleep_consistent", "sleep_consistent"),
    ("missing_fault", "error_code_unverified", "sleep_consistent", "sleep_consistent"),
    ("missing_following_total", "counter_unverified", "sleep_consistent", "sleep_consistent"),
    ("missing_internal_bucket", "internal_statistics_gap", "internal_statistics_gap", "internal_statistics_gap"),
    ("duplicate_bucket", "internal_statistics_gap", "internal_statistics_gap", "internal_statistics_gap"),
    ("internal_outage", "internal_power_outage", "internal_power_outage", "internal_power_outage"),
    ("wrong_device", "unsupported_port_pair", "unsupported_port_pair", "unsupported_port_pair"),
    ("changed_registry", "unsupported_port_pair", "unsupported_port_pair", "unsupported_port_pair"),
])
async def test_incomplete_or_conflicting_proof_keeps_pair_unknown(scenario, damage, overall, start_status, end_status):
    states = scenario.states
    if damage == "asymmetric":
        states["sensor.left_watts"][1].last_updated += timedelta(seconds=3)
    elif damage == "early_off":
        off = MIDNIGHT.replace(hour=17, minute=42)
        for side in ("left", "right"):
            power = states[f"sensor.{side}_watts"]
            power[-2].last_updated = off - timedelta(minutes=1)
            power[-1].last_updated = off
            scenario.stats[side] = scenario.stats[side][:-6]
            scenario.stats[side][-1].update(min=0.2, mean=0.2, max=0.2)
            states[f"sensor.{side}_faults"][-1].last_updated = off
    elif damage == "high_wake":
        states["sensor.left_watts"][1].state = "5"
        scenario.stats["left"][0].update(min=5, mean=5, max=5)
    elif damage == "unknown_night":
        states["sensor.left_watts"].pop(0)
    elif damage == "fault":
        states["sensor.left_faults"].insert(2, _state("sensor.left_faults", MIDNIGHT.replace(hour=12), 2))
    elif damage == "missing_fault":
        states["sensor.left_faults"].pop(1)
    elif damage == "missing_following_total":
        states["sensor.left_lifetime"].pop()
    elif damage == "missing_internal_bucket":
        scenario.stats["left"].pop(30)
    elif damage == "duplicate_bucket":
        scenario.stats["left"].append(scenario.stats["left"][30])
    elif damage == "internal_outage":
        power = "sensor.left_watts"
        states[power].insert(2, _state(power, MIDNIGHT.replace(hour=9), "unavailable"))
    elif damage == "wrong_device":
        scenario.entries["sensor.left_faults"].device_id = "other inverter"
    elif damage == "changed_registry":
        scenario.entries["sensor.left_watts"].modified_at = WAKE

    results = await _dc_edges.async_edge_evidence(scenario.coord, DAY, scenario.stats)

    for result in results.values():
        assert (result["status"], result["start_status"], result["end_status"]) == (overall, start_status, end_status)
    if damage == "missing_following_total":
        assert "counter_wh" not in results["left"]
        assert results["right"]["counter_wh"] == 90
    if damage == "internal_outage":
        assert results["left"]["internal_transitions"] == [
            {"at": MIDNIGHT.replace(hour=hour).isoformat(), "available": available}
            for hour, available in ((9, False), (12, True))
        ]
        assert "internal_transitions" not in results["right"]
    if damage in {"wrong_device", "changed_registry"}:
        assert not scenario.queries


@pytest.mark.asyncio
@pytest.mark.parametrize("with_counter_gap", [False, True])
async def test_brief_joint_wake_interruption_needs_the_same_verified_zero_counter_gap(scenario, with_counter_gap):
    down = WAKE + timedelta(seconds=30)
    up = down + timedelta(seconds=35)
    for side in ("left", "right"):
        for suffix, value, attrs in (("watts", 0.4, POWER), ("faults", 0, None),
                                     ("today", 0, ENERGY), ("lifetime", 1000, ENERGY)):
            if not with_counter_gap and suffix in ("today", "lifetime"):
                continue
            entity = f"sensor.{side}_{suffix}"
            rows = scenario.states[entity]
            index = next(i for i, row in enumerate(rows) if row.last_updated >= WAKE) + 1
            rows[index:index] = [_state(entity, down, "unavailable"), _state(entity, up, value, attrs)]

    result = await _dc_edges.async_edge_evidence(scenario.coord, DAY, scenario.stats)

    expected = "sleep_consistent" if with_counter_gap else "wake_gap_unverified"
    assert {module: evidence["status"] for module, evidence in result.items()} == {"left": expected, "right": expected}
