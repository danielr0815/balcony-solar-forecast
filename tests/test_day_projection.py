"""Measured and estimated AC cover disjoint pieces of the local calendar day."""
from collections import namedtuple
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from custom_components.balcony_solar_forecast import _actuals
from custom_components.balcony_solar_forecast import _day_projection as projection
from custom_components.balcony_solar_forecast.sensor import DayProjectionSensor
from tests.helpers.ac_meter import configured_ac_meter as site


def forecast(start, slots):
    curve = {(start + timedelta(minutes=15*i)).isoformat(): 25 for i in range(slots)}
    return {"wh_period_ac": curve, "energy_today_kwh_ac": slots*.025}


@pytest.mark.parametrize(("unit", "unit_class", "mean_type", "scale", "expected_wh"), [
    ("°C", "temperature", "ARITHMETIC", 1, None),
    (None, None, "ARITHMETIC", 1, None),
    ("W", "temperature", "ARITHMETIC", 1, None),
    ("W", "power", "NONE", 1, None),
    ("W", "power", "CIRCULAR", 1, None),
    ("W", "power", "ARITHMETIC", 1, 50.0),
    ("W", None, "ARITHMETIC", 1, 50.0),
    ("kW", "power", "ARITHMETIC", 0.001, 50.0),
])
async def test_recorder_power_metadata_and_unit_conversion(monkeypatch, unit, unit_class, mean_type, scale, expected_wh):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import statistics
    from homeassistant.components.recorder.models import StatisticMeanType

    start = datetime(2026, 12, 16, tzinfo=UTC)
    now = start + timedelta(minutes=16)
    coord = site()
    coord.hass.states = {}
    entity = coord._site.ac_actual_entity
    metadata = {
        "statistic_id": entity, "unit_of_measurement": unit, "unit_class": unit_class,
        "mean_type": StatisticMeanType[mean_type], "has_sum": False,
    }

    def get_many(_session, *, statistic_ids, statistic_type=None, statistic_source=None):
        assert statistic_ids == {entity}
        assert statistic_type is None and statistic_source is None
        return {entity: (1, metadata)}

    async def executor_job(job):
        return job()

    instance = SimpleNamespace(
        async_add_executor_job=executor_job, statistics_meta_manager=SimpleNamespace(get_many=get_many),
    )
    monkeypatch.setattr(recorder, "get_instance", lambda _: instance)
    monkeypatch.setattr(statistics, "get_instance", lambda _: instance)
    monkeypatch.setattr(statistics, "session_scope", lambda **_: nullcontext(None))

    # Stub the database rows. HA's real statistics conversion still applies
    # the caller's requested unit to every field of these signed samples.
    row = namedtuple("Row", "metadata_id start_ts min mean max")
    readings = [
        row(1, (start + timedelta(minutes=minute)).timestamp(), -220 * scale, -200 * scale, -180 * scale)
        for minute in (0, 5, 10)
    ]
    def execute_rows(*_args, **_kwargs):
        assert expected_wh is not None, "ineligible metadata must be filtered before querying rows"
        return readings

    # Current HA streams rows to its own converter. The floor materializes
    # them first. Keep both paths below the real statistics conversion.
    if hasattr(statistics, "execute_stmt_lambda_element_streamed"):
        def stream_rows(session, stmt, convert):
            return convert(iter(execute_rows(session, stmt)), row._fields)

        monkeypatch.setattr(statistics, "execute_stmt_lambda_element_streamed", stream_rows)
    else:
        monkeypatch.setattr(statistics, "execute_stmt_lambda_element", execute_rows)
    prefix = await projection.prefix(coord, now, "fresh")
    if expected_wh is None:
        assert prefix is None
        assert _actuals.power_statistics(coord.hass, start, now, {entity}) == {}
    else:
        assert prefix is not None
        assert prefix[-1] == pytest.approx(expected_wh)
        converted = _actuals.power_statistics(coord.hass, start, now, {entity})[entity][0]
        assert [converted[key] for key in ("min", "mean", "max")] == pytest.approx([-220, -200, -180])


@pytest.mark.parametrize(("day", "hours"), [("2026-03-29", 23), ("2026-10-25", 25), ("2026-12-16", 24)])
async def test_local_day_dst_and_partial_slot(monkeypatch, day, hours):
    coord = site("Europe/Berlin")
    start = datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("Europe/Berlin")).astimezone(UTC)
    now = start + timedelta(minutes=72)

    async def read(hass, entity, begin, end):
        assert begin == start and end == start + timedelta(minutes=70)
        return {start: {i: (-200, 0) for i in range(0, 60, 5)},
                start+timedelta(hours=1): {0: (-200, 0)}}

    monkeypatch.setattr(projection, "_read", read)
    prefix = await projection.prefix(coord, now, "fresh")
    data = forecast(start, hours*4)
    result = projection.project(coord, data, prefix, now)
    assert result["date"] == day
    assert result["measured_wh"] == 216.67
    assert result["estimated_gap_wh"] == 11.67
    assert result["remaining_wh"] == hours*100 - 120
    assert result["expected_kwh"] == round(hours*.1 + 65/600, 3)
    coord.data = {"day_projection_ac": result}
    sensor = DayProjectionSensor(coord, "day_projection_ac")
    assert sensor.native_value == result["expected_kwh"]
    assert sensor.extra_state_attributes["remaining_wh"] == result["remaining_wh"]
    assert "expected_kwh" not in sensor.extra_state_attributes
    coord.data = {}
    assert sensor.native_value is None
    data["wh_period_ac"].popitem()
    assert projection.project(coord, data, prefix, now) is None
    coord._ac_comparison_source = lambda: "changed"
    assert projection.project(coord, forecast(start, hours*4), prefix, now) is None


async def test_recorder_gaps_staleness_and_changes(monkeypatch):
    coord = site()
    start = datetime(2026, 12, 16, tzinfo=UTC)
    now = start + timedelta(minutes=26)
    bins = {start: {0: (-20, 0), 10: (-20, 0)}}

    async def read(*args):
        return bins

    monkeypatch.setattr(projection, "_read", read)
    assert await projection.prefix(coord, now, "fresh") is None
    bins[start][5] = None
    assert await projection.prefix(coord, now, "fresh") is None
    bins[start].clear()
    bins[start][0] = (-100, 0)
    assert await projection.prefix(coord, now, "fresh") is None
    assert await projection.prefix(coord, now, "cached") is None
    assert await projection.prefix(coord, start, "fresh") is None

    # A stale prefix must be diagnosed before even an overflowing sum is evaluated.
    coord._site.ac_actual_invert = False
    bins[start] = {minute: (-1.79e308, 0) for minute in range(0, 60, 5)}
    bins[start + timedelta(hours=1)] = {0: (-1.79e308, 0)}
    diagnostic = {}
    assert await projection.prefix(coord, start + timedelta(minutes=85), "fresh", diagnostic=diagnostic) is None
    assert diagnostic == {"status": "stale_measurements"}

    async def fail(*args):
        raise RuntimeError("Recorder unavailable")

    monkeypatch.setattr(projection, "_read", fail)
    assert await projection.prefix(coord, now, "fresh") is None
    assert projection.project(coord, {}, None, now) is None
