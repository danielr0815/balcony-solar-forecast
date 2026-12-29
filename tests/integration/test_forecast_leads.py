"""Passive lead evidence across HA publication, SQLite, admin action and checkpoint."""
from datetime import UTC, datetime, time, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.integration.helpers import DOMAIN, start_advanced, user_data


async def test_passive_evidence_survives_real_checkpoint_and_restart(recorder_hass, monkeypatch):
    hass = recorder_hass
    flow = await start_advanced(hass)
    created = await hass.config_entries.flow.async_configure(flow["flow_id"], user_data())
    await hass.async_block_till_done()
    entry = created["result"]
    coord = hass.data[DOMAIN][entry.entry_id]
    # The fixture's weather starts on the preceding UTC date. Midday in
    # Berlin remains a valid solar target even on the shortest winter day.
    day = datetime.now(UTC).date() - timedelta(days=1)
    issue = datetime.combine(day, time(10), UTC)
    target = issue + timedelta(minutes=15)
    coord._last_attempt_at = coord._last_fetched_at = None
    with monkeypatch.context() as mp:
        mp.setattr(dt_util, "utcnow", lambda: issue)
        coord.data = await coord._async_update_data()

    recorder = get_instance(hass)
    recorder.async_import_statistics(
        {"statistic_id": "sensor.module_dc", "source": "recorder", "name": "sensor.module_dc",
         "unit_of_measurement": "kW", "unit_class": "power",
         "mean_type": StatisticMeanType.ARITHMETIC, "has_sum": False},
        [{"start": target + timedelta(minutes=m), "min": .2, "mean": .2, "max": .2} for m in (0, 5, 10)],
        StatisticsShortTerm,
    )
    await recorder.async_block_till_done()
    monkeypatch.setattr(coord, "_catchup_days", lambda *_: [day])
    await coord._async_nightly_job()
    assert coord._store.get_issued(day.isoformat()) is None
    response = await hass.services.async_call(
        DOMAIN, "review_forecast_leads", {"date": day.isoformat(), "entry_id": entry.entry_id},
        blocking=True, return_response=True,
    )
    result = response["result"]
    assert result["evidence"]["actual_wh"] == {target.isoformat(): 50}
    assert result["summary"]["leads"]["15"]["matched"] == 1
    await coord._store.async_checkpoint()
    restored = ForecastStore(hass, entry.entry_id)
    await restored.async_load()
    assert restored.lead_day(day.isoformat()) == result["evidence"]
    assert not restored.get_bias_state().cells
    await restored.async_close()
