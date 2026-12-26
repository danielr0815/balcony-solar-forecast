"""Validity depends on forecast time, even across a UTC day boundary."""

from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast._weather_cache import WeatherCache, prepare_candidate
from balcony_solar_forecast.fetcher import FetchError

from tests.helpers.weather import _om_payload

NOW = datetime(2026, 12, 26, tzinfo=UTC)


def test_missing_previous_utc_day_does_not_veto_recovery():
    payload = _om_payload(192, "2026-12-25T00:15")
    payload["minutely_15"]["shortwave_radiation"][:96] = [None] * 96
    candidate = prepare_candidate(payload, None, None, NOW)
    assert not candidate.retain_prior
    assert candidate.weather.slots[96].usable


@pytest.mark.parametrize("field", [
    "shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation", "temperature_2m",
])
def test_history_and_distant_tail_cannot_hide_missing_next_day(field):
    payload = _om_payload(193, "2026-12-25T00:15")
    payload["minutely_15"][field][96:192] = [None] * 96
    with pytest.raises(FetchError) as err:
        prepare_candidate(payload, None, None, NOW)
    assert err.value.retryable


def test_open_interval_and_zero_radiation_are_valid_until_exact_end():
    payload = _om_payload(1, "2026-12-26T00:00")
    for field in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
        payload["minutely_15"][field] = [0]
    assert prepare_candidate(payload, None, None, NOW - timedelta(seconds=1)).weather.slots[0].usable
    with pytest.raises(FetchError):
        prepare_candidate(payload, None, None, NOW)


async def test_restored_distant_tail_never_displaces_current_intervals():
    old = _om_payload(12, "2026-12-27T00:15")
    cache = WeatherCache()
    cache.restore({"payload": old, "fetched_at": (NOW - timedelta(hours=1)).isoformat()})
    current = _om_payload(4, "2026-12-26T00:15")
    saved = []

    async def fetch():
        return current

    await cache.async_refresh(NOW, fetch=fetch, persist=lambda p, t: saved.append((p, t)))
    assert saved == [(current, NOW.isoformat())]
    assert cache.payload is current


def test_long_tail_cannot_hide_a_near_term_gap_in_previous_cache():
    now = NOW + timedelta(minutes=14)
    previous = _om_payload(300, "2026-12-26T00:15")
    previous["minutely_15"]["shortwave_radiation"][1:101] = [None] * 100
    current = _om_payload(96, "2026-12-26T00:15")
    assert not prepare_candidate(current, previous, timedelta(hours=1), now).retain_prior

    # Once the near term is identical, the full horizon still decides.
    longer = _om_payload(300, "2026-12-26T00:15")
    assert prepare_candidate(current, longer, timedelta(hours=1), NOW).retain_prior


def test_near_term_tie_cannot_favour_a_slot_that_is_about_to_expire():
    now = NOW + timedelta(minutes=14)
    previous = _om_payload(300, "2026-12-26T00:15")
    previous["minutely_15"]["shortwave_radiation"][1:101] = [None] * 100
    current = _om_payload(1, "2026-12-26T00:30")
    assert not prepare_candidate(current, previous, timedelta(hours=1), now).retain_prior


@pytest.mark.parametrize("stamp", [
    "0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00", "2026-03-15T12:30:00+32:00",
    "invalid", None, 123,
])
def test_bad_cache_stamp_discards_only_weather_and_allows_refetch(stamp):
    payload = _om_payload(4, "2026-12-26T00:15")
    cache = WeatherCache()
    cache.restore({"payload": payload, "fetched_at": NOW.replace(tzinfo=None).isoformat()})
    assert cache.fetched_at == NOW and cache.weather() is not None
    cache.restore({"payload": payload, "fetched_at": stamp})
    assert cache.payload is None and cache.fetched_at is None
    assert cache.weather() is None and cache.due(NOW)
