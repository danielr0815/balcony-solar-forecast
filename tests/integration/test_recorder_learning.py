"""Actual recorder unit conversion, DST bounds, nightly persistence and reload."""
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.components.recorder.models import StatisticMeanType

from tests.integration.helpers import DOMAIN, start_advanced, user_data


@pytest.mark.parametrize('has_gap', [False, True])
@pytest.mark.parametrize('day, hours', [(date(2025, 3, 30), 23), (date(2025, 10, 26), 25)])
async def test_recorder_kw_local_day_nightly_store_reload(recorder_hass, day, hours, has_gap):
    from custom_components.balcony_solar_forecast.core.types import IssuedSnapshot

    hass = recorder_hass
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(flow['flow_id'], user_data())
    await hass.async_block_till_done()
    entry = created['result']
    coord = hass.data[DOMAIN][entry.entry_id]
    tz = ZoneInfo('Europe/Berlin')
    start = datetime.combine(day, datetime.min.time(), tzinfo=tz).astimezone(UTC)
    expected = {(start + timedelta(hours=i)).isoformat(): 100 + i for i in range(hours)}
    records = [
        {'start': start + timedelta(hours=i, minutes=5 * slot), 'mean': .1 + .001 * i,
         'min': .1 + .001 * i, 'max': .1 + .001 * i}
        for i in range(hours)
        # Thin hours have one plausible mean instead of twelve.
        for slot in range(1 if has_gap and 8 <= i < 14 else 12)
    ]
    recorder = get_instance(hass)
    recorder.async_import_statistics(
        {'statistic_id': 'sensor.module_dc', 'source': 'recorder',
         'name': 'Synthetic DC', 'unit_of_measurement': 'kW',
         'unit_class': 'power', 'mean_type': StatisticMeanType.ARITHMETIC, 'has_sum': False},
        records, StatisticsShortTerm,
    )
    await recorder.async_block_till_done()
    daily, hourly = await coord._async_read_actuals(day)
    if has_gap:
        assert daily == hourly == {}
        before = coord._bias_state.to_dict()
        await coord._train_and_guard(day)
        assert coord._bias_state.to_dict() == before
        return
    assert hourly['M1'] == pytest.approx(expected)
    assert daily['M1'] == sum(expected.values())
    iso = day.isoformat()
    forecast = {stamp: value*1.2 for stamp, value in expected.items()}
    coord._store.record_issued(iso, IssuedSnapshot(
        issued_at=start.isoformat(), status='fresh', corrected_hourly_wh=forecast,
        raw_hourly_wh=forecast, cloud_class_by_hour={stamp: 'clear' for stamp in forecast},
        complete_weather_hours=tuple(forecast)).to_dict())
    await coord._async_nightly_job(start + timedelta(hours=hours + 2))
    learned = coord._store.get_bias_state().to_dict()
    assert coord._store.get_scoreboard_state().days[iso].measured_kwh == pytest.approx(sum(expected.values())/1000)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    restored = hass.data[DOMAIN][entry.entry_id]
    assert restored._store.has_verified_actuals(iso)
    assert restored._store.get_actuals(iso) == daily
    assert restored._store.get_hourly_actuals(iso) == hourly
    assert restored._store.get_bias_state().to_dict() == learned


@pytest.mark.parametrize("foreign_source", [None, "dc", "ac"], ids=["power", "foreign-dc", "foreign-ac"])
async def test_nightly_uses_only_power_for_dc_labels_and_inverter_calibration(recorder_hass, foreign_source):
    from custom_components.balcony_solar_forecast.core.types import IssuedSnapshot

    hass = recorder_hass
    ac_entity = "sensor.site_ac"
    hass.states.async_set(ac_entity, "190", {"unit_of_measurement": "W", "device_class": "power"})
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**user_data(), "ac_actual_entity": ac_entity},
    )
    await hass.async_block_till_done()
    coord = hass.data[DOMAIN][created["result"].entry_id]
    assert coord._site.ac_actual_entity == ac_entity

    day = date(2026, 6, 24)
    iso = day.isoformat()
    start = datetime.combine(day, datetime.min.time(), ZoneInfo("Europe/Berlin")).astimezone(UTC)
    recorder = get_instance(hass)
    for role, entity, ratio in (("dc", "sensor.module_dc", 1.0), ("ac", ac_entity, 0.95)):
        unit_class, unit, scale = (
            ("electric_current", "A", 1) if role == foreign_source else ("power", "kW", 0.001)
        )
        # The amperage would look plausible at both the DC and AC/DC gates
        # if the Recorder numbers were mistaken for watts.
        records = []
        for hour in range(24):
            dc_w = 200 + 2 * (hour - 12) if 6 <= hour < 18 else 0
            value = dc_w * ratio * scale
            records.extend(
                {"start": start + timedelta(hours=hour, minutes=5 * slot),
                 "min": value, "mean": value, "max": value}
                for slot in range(12)
            )
        recorder.async_import_statistics(
            {"statistic_id": entity, "source": "recorder", "name": entity,
             "unit_of_measurement": unit, "unit_class": unit_class,
             "mean_type": StatisticMeanType.ARITHMETIC, "has_sum": False},
            records, StatisticsShortTerm,
        )
    await recorder.async_block_till_done()

    forecast = {(start + timedelta(hours=hour)).isoformat(): 220.0 if 6 <= hour < 18 else 0.0
                for hour in range(24)}
    coord._store.record_issued(iso, IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", raw_hourly_wh=forecast,
        corrected_hourly_wh=forecast, cloud_class_by_hour=dict.fromkeys(forecast, "clear"),
        complete_weather_hours=tuple(forecast),
    ).to_dict())
    await coord._async_nightly_job(start + timedelta(hours=26))
    store = coord._store
    scores = store.get_scoreboard_state().days
    if foreign_source == "dc":
        assert not store.has_verified_actuals(iso)
        assert not store.is_day_trained(iso)
        assert iso not in scores
    else:
        assert store.has_verified_power(iso)
        assert store.get_actuals(iso) == {"M1": pytest.approx(2388.0)}
        assert scores[iso].measured_kwh == pytest.approx(2.388)

    calibration = store.get_inverter_cal_state()
    if foreign_source is None:
        assert store.is_inverter_day_trained(iso)
        assert calibration.n == 12
        assert calibration.eta == pytest.approx(0.95)
    else:
        assert not store.is_inverter_day_trained(iso)
        assert calibration.n == 0
