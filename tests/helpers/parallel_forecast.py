"""A two-module site and issued generation for the parallel forecast tests."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _services
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core.types import (
    HorizonRow,
    PlaneConfig,
    WeatherSeries,
    WeatherSlot,
)
from tests.helpers.coordinator import _make_coordinator

NOW = datetime(2026, 11, 5, 1, 25, tzinfo=UTC)


DAY = NOW.date()


ISO = DAY.isoformat()


@pytest.fixture
def parallel_coordinator(monkeypatch):
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW)
    c = _make_coordinator()
    c.last_update_success = True
    def plane(name, tilt, tau):
        return PlaneConfig(name, 205, tilt, 430, actual_entity='sensor.'+name.lower(), horizon=(
            HorizonRow(182, 0, 1), HorizonRow(183, 40, tau), HorizonRow(194.99, 40, tau),
            HorizonRow(195, 90, 0), HorizonRow(360, 90, 0),
        ))
    c._site = replace(c._site, planes=(plane('M4', 60, .41), plane('M8', 65, .42)))
    c._store.issued_dates = lambda: sorted(c._store.issued)
    c.hass.data = {DOMAIN: {c.entry.entry_id: c}}
    c.entry.title = 'Test'
    return c


async def publish(c, now=NOW):
    slots = []
    for i in range(96):
        start = now.replace(hour=0, minute=0) + timedelta(minutes=15*i)
        sun = 6 <= start.hour < 17
        slots.append(WeatherSlot(start, 440 if sun else 0, 790 if sun else 0, 90 if sun else 0, 5))
    generation = await c._compute(WeatherSeries(tuple(slots)), now)
    result = generation.result
    c._generation = generation
    c.data = c._build_data(result, result.hourly_wh, now, 'fresh', timedelta(), generation=generation)
    c.data['issued_at'] = now.isoformat()


def service(c, include=True):
    call = SimpleNamespace(data={'date': ISO, 'entry_id': c.entry.entry_id, 'include_planes': include})
    return _services._handle_get_issued_forecast(c.hass, call)['result']
