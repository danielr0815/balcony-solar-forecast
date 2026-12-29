"""One real admin call across HA config storage, SQLite and three power roles."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.components.recorder.models import StatisticMeanType

from custom_components.balcony_solar_forecast.core.ac_comparison import inverter_binding
from custom_components.balcony_solar_forecast.core.provenance import (
    dc_bindings_digest,
    digest,
)
from custom_components.balcony_solar_forecast.core.types import IssuedSnapshot
from tests.integration.helpers import DOMAIN, start_advanced, user_data


async def test_review_ac_day_uses_recorder_watts_and_keeps_stored_scores_untouched(recorder_hass):
    hass = recorder_hass
    data = user_data()
    data.update(ac_actual_entity="sensor.total_ac", ac_actual_invert=True)
    data["site"]["groups"][0]["ac_actual_entity"] = "sensor.inverter_ac"
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    await hass.async_block_till_done()
    entry = created["result"]
    coord = hass.data[DOMAIN][entry.entry_id]
    assert coord._site.groups[0].ac_actual_entity == "sensor.inverter_ac"
    start = datetime(2026, 6, 24, tzinfo=ZoneInfo("Europe/Berlin")).astimezone(UTC)
    iso = "2026-06-24"
    recorder = get_instance(hass)
    for entity, unit, value in (("sensor.total_ac", "kW", -.187),
                                ("sensor.inverter_ac", "W", 192), ("sensor.module_dc", "kW", .2)):
        rows = []
        for i in range(288):
            measured = value if i // 12 == 12 else 0
            rows.append({"start": start + timedelta(minutes=5 * i),
                         "min": measured, "mean": measured, "max": measured})
        recorder.async_import_statistics(
            {"statistic_id": entity, "source": "recorder", "name": entity,
             "unit_of_measurement": unit, "unit_class": "power",
             "mean_type": StatisticMeanType.ARITHMETIC, "has_sum": False},
            rows, StatisticsShortTerm,
        )
    await recorder.async_block_till_done()
    curve = {(start + timedelta(hours=h)).isoformat(): 195.0 if h == 12 else 0.0 for h in range(24)}
    issue = IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", issue_time_zone="Europe/Berlin",
        weather_day_complete=True, complete_weather_hours=tuple(curve), corrected_ac_hourly_wh=curve,
        ac_meter_source=coord._ac_comparison_source(), provenance={"config_sha256": digest(coord._config_fingerprint())},
    ).to_dict()
    issue["dc_source"] = dc_bindings_digest(entry.entry_id, coord._site)
    issue["inverter_ac_source"] = inverter_binding(entry.entry_id, coord._site)
    coord._store.record_issued(iso, issue)
    response = await hass.services.async_call(
        DOMAIN, "review_ac_day", {"date": iso, "entry_id": entry.entry_id}, blocking=True, return_response=True,
    )
    report = response["result"]
    assert report["status"] == "complete" and report["forecast_minus_measured_wh"] == 8
    pair = report["inverters"]["paths"]["with_dc"]
    assert pair["inverter_ac_wh"] == 192 and pair["site_minus_inverter_wh"] == -5
    assert pair["site_ac_per_dc"] == .935 and pair["inverter_ac_per_dc"] == .96
    assert report["calibration"]["pair_check"]["eligible_hours"] == 1
    assert not coord._store.is_inverter_day_trained(iso)
    assert iso not in coord._store.get_scoreboard_state().ac_days
