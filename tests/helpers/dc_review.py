"""DC review site with a stored forecast and controlled Recorder coverage."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _dc_review
from custom_components.balcony_solar_forecast.core.types import (
    IssuedSnapshot,
    PlaneHourlyModeled,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics
from tests.helpers.store import FakeStore

DAY = date(2025, 12, 21)


ISO = DAY.isoformat()


START = datetime(2025, 12, 21, tzinfo=UTC)


def _row(i):
    # Vary the readings to make every full module hour an exact 100 Wh
    # or 110 Wh without creating a frozen channel.
    value = 100 + 10 * (i // 12 % 2)
    return dict(start=(START + timedelta(minutes=i*5)).timestamp(), min=value, mean=value, max=value)


@pytest.fixture
def dc_review_site(monkeypatch):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    c = _make_coordinator()
    c._store = ForecastStore(None, "e1", store=FakeStore())
    c._site = replace(c._site, latitude=50.0, longitude=0.0)
    curve = {(START + timedelta(hours=h)).isoformat(): 210.0 if 8 <= h <= 16 else 0.0 for h in range(24)}
    raw = IssuedSnapshot(
        issued_at=START.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(curve), weather_day_complete=True, issue_time_zone="UTC",
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    ).to_dict()
    raw["dc_source"] = _dc_review._binding(c)
    c._store.record_issued(ISO, raw)
    # The inverters start at 08:30 and stop at 16:15 UTC. Seven complete hours.
    c.samples = {k: [_row(i) for i in range(102, 195)] for k in ("sensor.m1", "sensor.m2")}
    _patch_day_statistics(monkeypatch, lambda *_: c.samples)
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [DAY])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    c.data = {}
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    return c
