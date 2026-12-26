"""Operational bootstrap learns only from complete previous-day forecasts."""
from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast.core.bootstrap_build import (
    HourlyWeather,
    accumulate_days,
    build_bootstrap_json,
)
from balcony_solar_forecast.core.types import PlaneConfig, SiteConfig


def _days(sources):
    site = SiteConfig(0, 0, (PlaneConfig('P', 180, 0, 400, actual_entity='sensor.p'),), ())
    weather = []
    actual = {'P': {}}
    for day, source in enumerate(sources):
        for hour in range(24):
            start = datetime(2026, 3, 19, hour, tzinfo=UTC) + timedelta(days=day)
            # At the equator around the equinox, daylight hourly midpoints
            # lie between 06:30 and 17:30 UTC.
            irradiance = (140, 370, 580, 750, 880, 930, 940, 890, 765, 600, 395, 160)
            ghi = irradiance[hour - 6] if 6 <= hour < 18 else 0
            weather.append(HourlyWeather(start, ghi, 750 if ghi else 0, ghi * 0.15,
                                         20, weather_source=source))
            actual['P'][start.isoformat()] = ghi * 0.30
    return site, weather, actual


@pytest.mark.parametrize('source', (
    'analysis_fallback', 'day1_radiation_unverified_context', 'day1_partial_context',
))
def test_seven_unverified_days_train_geometry_only(source):
    site, weather, actual = _days([source] * 7)
    acc = accumulate_days(site, weather, actual, svf_by_plane={}, tz=UTC, require_complete_day=True)
    assert acc.days_used == 7 and acc.shade
    assert not acc.bias and not acc.quantile_state.bins


def test_only_fully_verified_daylight_counts_for_forecast_learners():
    site, weather, actual = _days(['as_issued', 'analysis_fallback', 'as_issued'])
    first_night, mixed_daylight = 2, 24 * 2 + 11
    for i in (first_night, mixed_daylight):
        from dataclasses import replace

        weather[i] = replace(weather[i], weather_source='day1_partial_context')
    acc = accumulate_days(site, weather, actual, svf_by_plane={}, tz=UTC, require_complete_day=True)
    assert acc.days_used == 3 and acc.shade
    assert max(cell.n for cell in acc.bias.values()) == 1
    assert {day for ring in acc.quantile_state.bins.values() for day, _ in ring} == {'2026-03-19'}
    provenance = build_bootstrap_json(acc, site)['training_provenance']
    assert provenance['bias'] == provenance['quantile'] == {'2026-03-19': ['as_issued']}
    assert provenance['shademap']['2026-03-20'] == ['analysis_fallback']


@pytest.mark.parametrize(('snow', 'missing', 'geometry_allowed'), [
    (0.0, (), True),
    (0.01, (), True),
    (0.0101, (), False),
    (0.0, ('snow_depth',), False),
])
def test_analysis_bootstrap_requires_snow_context_and_respects_depth_boundary(
    snow, missing, geometry_allowed,
):
    from dataclasses import replace

    site, weather, actual = _days(['analysis_fallback'])
    weather = [replace(wx, snow_depth_m=snow, missing_context=missing) for wx in weather]
    acc = accumulate_days(site, weather, actual, svf_by_plane={}, tz=UTC, require_complete_day=True)
    assert bool(acc.shade) is geometry_allowed
    assert not acc.bias and not acc.quantile_state.bins
