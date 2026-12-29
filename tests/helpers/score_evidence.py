"""Synthetic Recorder evidence and issued forecasts for score review."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast.core.types import (
    IssuedSnapshot,
    PlaneHourlyModeled,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.store import FakeStore


def _recorded_coordinator(monkeypatch, tz, *, latitude, longitude):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", tz)
    c = _make_coordinator()
    c._site = replace(c._site, latitude=latitude, longitude=longitude)
    c.hass.config.time_zone = tz.key
    c.data = None
    store = ForecastStore(None, "e1", store=FakeStore())
    c._store = store
    day = date(2026, 6, 21)
    monkeypatch.setattr(c, "_catchup_days", lambda _: [day])
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    return c, day, start


def _row(start, watts):
    return {"start": start.timestamp(), "min": watts, "mean": watts, "max": watts}


def _polar_day(monkeypatch, *, issue_minutes=0, include_last_hour=True):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("Asia/Kolkata"), latitude=78.2, longitude=15.6)
    base = start.replace(minute=0) + timedelta(hours=1)
    curve = {(base + timedelta(hours=i)).isoformat(): 220.0 for i in range(24 if include_last_hour else 23)}
    planes = {
        p.name: PlaneHourlyModeled(raw_wh=dict.fromkeys(curve, 110), corrected_wh=dict.fromkeys(curve, 110))
        for p in c._site.planes
    }
    snapshot = IssuedSnapshot(
        issued_at=(start + timedelta(minutes=issue_minutes)).isoformat(),
        status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        raw_daily_kwh={day.isoformat(): 5.28}, corrected_daily_kwh={day.isoformat(): 5.28},
        complete_weather_hours=tuple(curve), weather_day_complete=True, per_plane=planes,
        leading_edge_forecast_known=True,
        per_plane_daily_wh={p.name: {"raw": 2640, "corrected": 2640} for p in c._site.planes},
    )
    c._store.record_issued(day.isoformat(), snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 + (i // 12) % 8) for i in range(294)]
    return c, day, start, snapshot, rows


def _issued_after_midnight(monkeypatch):
    c, day, start = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=62, longitude=0)
    curve = {(start + timedelta(hours=h)).isoformat(): 200.0 if h == 12 else 0.0 for h in range(24)}
    snapshot = IssuedSnapshot(
        issued_at=(start + timedelta(hours=1, minutes=30)).isoformat(),
        status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(curve),
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    )
    c._store.record_issued(day.isoformat(), snapshot.to_dict())
    rows = [_row(start + timedelta(minutes=i * 5), 100 if i // 12 == 12 else 0) for i in range(288)]
    early = [_row(start + timedelta(minutes=i * 5), 2) if i < 12 else row for i, row in enumerate(rows)]
    return c, day, start, snapshot, rows, early


def make_ac_score_day(monkeypatch, day, hours, zone="Europe/Berlin"):
    tz = ZoneInfo(zone)
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", tz)
    coord = _make_coordinator()
    coord._site = replace(coord._site, ac_actual_entity="sensor.ac", ac_actual_invert=True)
    coord.hass.config.time_zone = zone
    coord.data = None
    monkeypatch.setattr(coord, "_catchup_days", lambda _: [day])
    start = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
    curve = {(start + timedelta(hours=i)).isoformat(): 150.0 if i == 12 else 0.0 for i in range(hours)}
    snap = IssuedSnapshot(
        issued_at=start.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        corrected_ac_hourly_wh=curve, complete_weather_hours=tuple(curve), weather_day_complete=True,
        ac_meter_source=coord._ac_comparison_source(),
    )
    coord._store.record_issued(day.isoformat(), snap.to_dict())
    return coord, start, snap
