"""The production power reader uses the real Recorder metadata and units API."""

from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.components.recorder.models import StatisticMeanType

from custom_components.balcony_solar_forecast._actuals import power_statistics


async def test_power_statistics_reads_signed_arithmetic_power_from_recorder(recorder_hass):
    recorder = get_instance(recorder_hass)
    start = datetime(2026, 12, 16, tzinfo=UTC)
    power = "sensor.signed_net_power"
    temperature = "sensor.room_temperature"
    for entity, unit_class, unit, values in (
        (power, "power", "kW", (-0.22, -0.20, -0.18)),
        (temperature, "temperature", "°C", (19, 20, 21)),
    ):
        low, mean, high = values
        recorder.async_import_statistics(
            {"statistic_id": entity, "source": "recorder", "name": None,
             "unit_class": unit_class, "unit_of_measurement": unit,
             "mean_type": StatisticMeanType.ARITHMETIC, "has_sum": False},
            [{"start": start, "min": low, "mean": mean, "max": high}], StatisticsShortTerm,
        )
    await recorder.async_block_till_done()

    rows = await recorder.async_add_executor_job(partial(
        power_statistics, recorder_hass, start, start + timedelta(minutes=5), {power, temperature},
    ))

    assert set(rows) == {power}
    row, = rows[power]
    assert row["start"] == start.timestamp()
    assert [row[key] for key in ("min", "mean", "max")] == pytest.approx([-220, -200, -180])
