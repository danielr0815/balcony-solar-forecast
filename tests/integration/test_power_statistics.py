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


@pytest.mark.parametrize(("unit_class", "unit", "mean_type", "scale", "accepted"), [
    ("power", "W", StatisticMeanType.ARITHMETIC, 1.0, True),
    ("power", "kW", StatisticMeanType.ARITHMETIC, 0.001, True),
    ("temperature", "°C", StatisticMeanType.ARITHMETIC, 1.0, False),
    ("electric_current", "A", StatisticMeanType.ARITHMETIC, 1.0, False),
    ("power", "W", StatisticMeanType.CIRCULAR, 1.0, False),
])
async def test_nightly_reads_require_arithmetic_power(
    recorder_hass, monkeypatch, unit_class, unit, mean_type, scale, accepted,
):
    from types import SimpleNamespace

    from custom_components.balcony_solar_forecast import _actuals
    from custom_components.balcony_solar_forecast.core.types import (
        PlaneConfig,
        SiteConfig,
    )

    hass = recorder_hass
    recorder = get_instance(hass)
    start = datetime(2026, 7, 1, 12, tzinfo=UTC)
    for entity, sign in (("sensor.test_dc", 1), ("sensor.test_ac", -1)):
        watts = sign * 100 * scale
        recorder.async_import_statistics(
            {"statistic_id": entity, "source": "recorder", "name": None,
             "unit_class": unit_class, "unit_of_measurement": unit,
             "mean_type": mean_type, "has_sum": False},
            [{"start": start + timedelta(minutes=5 * idx), "min": watts, "mean": watts, "max": watts}
             for idx in range(12)],
            StatisticsShortTerm,
        )
    await recorder.async_block_till_done()

    plane = PlaneConfig(name="P", azimuth_deg=180, tilt_deg=30, wp=400, actual_entity="sensor.test_dc")
    coord = SimpleNamespace(hass=hass, _site=SiteConfig(latitude=50, longitude=10, planes=(plane,), groups=()))
    monkeypatch.setattr(_actuals, "_daylight_hour_keys_in_local_day", lambda *_: {start.isoformat()})
    dc, _ = await _actuals.async_read_actuals(coord, start.date())
    ac = await _actuals.async_read_ac_actuals(hass, "sensor.test_ac", start.date(), UTC, invert=True)
    assert dc == ({"P": 100.0} if accepted else {})
    assert ac == ({start.isoformat(): pytest.approx(100.0)} if accepted else {})
