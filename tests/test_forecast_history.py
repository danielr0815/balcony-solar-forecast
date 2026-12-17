"""Intraday revisions remain bounded and separate from the frozen nightly values."""

from copy import deepcopy
from datetime import UTC, date, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast import _forecast_history as history
from custom_components.balcony_solar_forecast.core.provenance import digest
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.store import FakeStore

_DAY = date(2026, 12, 16)
_ISO = _DAY.isoformat()


def _setup(store=None):
    coord = _make_coordinator(store)
    coord.hass.config.time_zone = "Europe/Berlin"
    config = {"config_sha256": digest(coord._config_fingerprint())}
    archive = {
        "issued_at": "2026-12-15T23:15:00+00:00",
        "archived_at": "2026-12-16T00:31:00+00:00",
        "issue_time_zone": coord.hass.config.time_zone,
        "provenance": config.copy(),
        "corrected_daily_kwh": {_ISO: 1.8},
        "hourly_wh_ac": {"2026-12-16T13:00:00+00:00": 230.0},
    }
    data = {
        "status": "fresh",
        "issued_at": "2026-12-16T08:30:01+00:00",
        "computed_at": "2026-12-16T08:30:00+00:00",
        "provenance": config,
        "energy_today_kwh": 2.4,
        "energy_today_kwh_ac": 2.1,
        "power_now_w": 205.0,
        "power_now_w_ac": 199.0,
        "intraday_scalar": 1.15,
        "wh_period_ac": {"2026-12-16T08:30:00+00:00": 49.75},
        "daily_kwh_ac": {_ISO: 2.22},
    }
    coord._store.record_issued(_ISO, archive)
    return coord, archive, data


def test_history_records_displayed_revisions_without_modifying_night_forecast():
    coord, archive, data = _setup()
    night = deepcopy(archive)
    history.record(coord, data)
    # A repeat after a later refresh is not a forecast change.
    history.record(coord, {**data, "issued_at": "2026-12-16T08:31:01+00:00"})
    # A scalar/current-power change is visible even with the same headline.
    history.record(coord, {
        **data, "issued_at": "2026-12-16T08:45:01+00:00",
        "power_now_w_ac": 211.0, "intraday_scalar": 1.23,
    })
    # An out-of-order result can't replace the later archived state.
    history.record(coord, {**data, "issued_at": "2026-12-16T08:35:01+00:00", "energy_today_kwh": 9})
    stored = coord._store.get_issued(_ISO)
    assert stored is archive  # an in-flight shadow calculation still owns this issue
    assert {key: stored[key] for key in night} == night
    assert history.public(deepcopy(stored), _DAY) == [
        {
            "issued_at": "2026-12-16T08:30:01+00:00",
            "energy_today_kwh": 2.4, "energy_today_kwh_ac": 2.1,
            "power_now_w": 205.0, "power_now_w_ac": 199.0, "intraday_scalar": 1.15,
        },
        {
            "issued_at": "2026-12-16T08:45:01+00:00",
            "energy_today_kwh": 2.4, "energy_today_kwh_ac": 2.1,
            "power_now_w": 205.0, "power_now_w_ac": 211.0, "intraday_scalar": 1.23,
        },
    ]


@pytest.mark.parametrize("change", [
    "cached", "no_archive", "old_archive", "wrong_archive_config", "stale_config",
    "prearchive", "incomplete", "invalid_power", "invalid_factor", "crossed_midnight",
    "different_archive_zone", "missing_archive_zone",
])
def test_history_rejects_unproven_publications(change):
    coord, archive, data = _setup()
    if change == "cached":
        data["status"] = "cached"
    elif change == "no_archive":
        coord._store.issued.clear()
    elif change == "old_archive":
        archive.pop("archived_at")
    elif change == "wrong_archive_config":
        archive["provenance"] = {"config_sha256": "a" * 64}
    elif change == "stale_config":
        data["provenance"] = {"config_sha256": "b" * 64}
    elif change == "prearchive":
        data.update(issued_at=archive["archived_at"], computed_at=archive["issued_at"])
    elif change == "incomplete":
        data["energy_today_kwh"] = None
    elif change == "invalid_power":
        data["power_now_w"] = float("nan")
    elif change == "invalid_factor":
        data["intraday_scalar"] = True
    elif change == "crossed_midnight":
        data["computed_at"] = "2026-12-15T22:59:59+00:00"
    elif change == "different_archive_zone":
        coord.hass.config.time_zone = "UTC"
    elif change == "missing_archive_zone":
        archive.pop("issue_time_zone")
    history.record(coord, data)
    assert "intraday_history" not in archive
    assert history.public(archive, _DAY) == []


def test_history_retains_last_hundred_and_validates_reloaded_points():
    coord, archive, data = _setup()
    start = datetime(2026, 12, 16, 8, 30, 1, tzinfo=UTC)
    for i in range(105):
        issued_at = (start + timedelta(minutes=i)).isoformat()
        history.record(coord, {**data, "issued_at": issued_at, "power_now_w": i})
    stored = deepcopy(archive)
    rows = history.public(stored, _DAY)
    assert len(rows) == 100
    assert [row["power_now_w"] for row in rows] == list(range(5, 105))
    assert history.public(stored, _DAY - timedelta(days=1)) == []
    # Reloaded rows expose only published fields and reject corrupt entries.
    points = stored["intraday_history"]["points"]
    points[0]["power_now_w_ac"] = "invalid"
    points[1]["other"] = "internal"
    points[-1]["issued_at"] = "2026-12-16T23:00:00+00:00"  # tomorrow locally
    clean = history.public(stored, _DAY)
    assert [row["power_now_w"] for row in clean] == list(range(6, 104))
    assert "other" not in clean[0]
    stored["issue_time_zone"] = "UTC"
    assert history.public(stored, _DAY) == []
    stored["issue_time_zone"] = "Europe/Berlin"
    stored["intraday_history"]["time_zone"] = "/invalid"
    assert history.public(stored, _DAY) == []


async def test_history_rides_existing_store_saves_without_scheduling_its_own():
    backend = FakeStore()
    store = ForecastStore(None, "entry", store=backend)
    coord, _, data = _setup(store)
    assert backend.delay_saves == 1
    await store.async_flush()

    history.record(coord, data)
    history.record(coord, {**data, "issued_at": "2026-12-16T08:45:01+00:00", "power_now_w": 219})
    assert backend.delay_saves == 1
    await store.async_flush_pending()
    assert backend.immediate_saves == 1

    await store.async_flush()
    recovered = ForecastStore(None, "entry", store=FakeStore(deepcopy(backend.saved)))
    await recovered.async_load()
    assert [row["power_now_w"] for row in history.public(recovered.get_issued(_ISO), _DAY)] == [205, 219]
