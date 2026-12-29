"""Small synthetic forecasts and label checks for the local regression profile."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from balcony_solar_forecast.core.bias import IntradaySample, compute_intraday_scalar
from balcony_solar_forecast.core.curves import EnergyTotals
from balcony_solar_forecast.core.engine import compute_forecast
from balcony_solar_forecast.core.learning_inputs import metered_modeled_hourly
from balcony_solar_forecast.core.measurement_quality import (
    dc_power,
    frozen_hourly,
    unexpected_dark_ac,
)
from balcony_solar_forecast.core.shademap import censored_actual_hours
from balcony_solar_forecast.core.time_axis import complete_utc_hours
from balcony_solar_forecast.core.types import (
    HorizonRow,
    InverterGroup,
    IssuedSnapshot,
    PlaneConfig,
    PlaneHourlyModeled,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)

_SUMMER = datetime(2026, 6, 21, 12, tzinfo=UTC)
_WINTER = datetime(2026, 12, 21, 12, tzinfo=UTC)
_QUARTER = timedelta(minutes=15)
_MODULE = PlaneConfig(name="M1", azimuth_deg=180, tilt_deg=30, wp=430, actual_entity="sensor.m1")
_SITE = SiteConfig(latitude=50, longitude=0, planes=(_MODULE,), groups=())


def test_summer_clipping_preserves_distinct_dc_and_ac_energy():
    # The clear noon irradiation on a 430 Wp module saturates a 180 W AC
    # inverter. Its 90% efficiency implies a 200 W DC operating point.
    group = InverterGroup("micro", ("M1",), ac_limit_w=180, inverter_efficiency=.9)
    site = replace(_SITE, groups=(group,))
    weather = WeatherSeries(tuple(WeatherSlot(_SUMMER + i * _QUARTER, 900, 850, 100, 25) for i in range(4)))
    result = compute_forecast(site, weather, _SUMMER)

    assert result.total_watts == pytest.approx((200,) * 4)
    assert result.ac_watts == pytest.approx((180,) * 4)
    assert result.hourly_wh == pytest.approx({_SUMMER.isoformat(): 200})
    assert result.ac_hourly_wh == pytest.approx({_SUMMER.isoformat(): 180})


def test_winter_low_sun_favors_the_steep_plane_at_noon():
    # At 50° N the winter-solstice noon sun is about 17° above the horizon.
    # A south-facing 70° facade sees the direct beam closer to normal
    # incidence than a horizontal panel with the same rating.
    flat = replace(_MODULE, tilt_deg=0)
    steep = replace(_MODULE, name="M2", tilt_deg=70)
    site = replace(_SITE, planes=(flat, steep))
    weather = WeatherSeries((WeatherSlot(_WINTER, 220, 650, 30, 0),))
    result = compute_forecast(site, weather, _WINTER)

    flat_result, steep_result = result.plane_results
    assert flat_result.beam_watts[0] > 0
    assert steep_result.beam_watts[0] > 2 * flat_result.beam_watts[0]


def test_winter_fog_produces_diffuse_power_at_twilight():
    # December morning around sunrise: a fog layer supplies diffuse light
    # without any direct radiation.
    dawn = _WINTER.replace(hour=7, minute=45)
    weather = WeatherSeries((WeatherSlot(dawn, 40, 0, 40, 2),))
    result = compute_forecast(_SITE, weather, dawn)

    (plane,) = result.plane_results
    assert plane.beam_watts == (0,)
    assert 5 < plane.diffuse_watts[0] < 30
    assert result.total_watts == plane.diffuse_watts
    assert not result.night_zero_slots


def test_passing_clouds_preserve_quarter_hour_power_swings():
    weather = WeatherSeries(tuple(
        WeatherSlot(_SUMMER + i * _QUARTER, ghi, dni, dhi, 16)
        for i, (ghi, dni, dhi) in enumerate(((750, 700, 100), (85, 0, 85), (750, 700, 100), (85, 0, 85)))
    ))
    result = compute_forecast(_SITE, weather, _SUMMER)

    clear_first, overcast_first, clear_second, overcast_second = result.total_watts
    assert min(clear_first, clear_second) > 4 * max(overcast_first, overcast_second) > 0
    assert result.hourly_wh == pytest.approx({
        _SUMMER.isoformat(): (clear_first + overcast_first + clear_second + overcast_second) / 4,
    })


def test_afternoon_wall_removes_direct_beam_and_preserves_diffuse_power():
    # A sector west of 235° blocks the afternoon ray, while leaving the
    # noon ray clear and some open sky for diffuse light.
    wall = (HorizonRow(235, 0, 1), HorizonRow(236, 90, 0), HorizonRow(320, 90, 0), HorizonRow(321, 0, 1))
    open_plane = replace(_MODULE, azimuth_deg=245, tilt_deg=45)
    wall_plane = replace(open_plane, name="wall", horizon=wall)
    site = replace(_SITE, planes=(open_plane, wall_plane))
    weather = WeatherSeries((
        WeatherSlot(_SUMMER, 800, 700, 100, 18),
        WeatherSlot(_SUMMER.replace(hour=16), 500, 700, 100, 18),
    ))
    result = compute_forecast(site, weather, _SUMMER)

    open_sky, behind_wall = result.plane_results
    assert behind_wall.beam_watts[0] > 0
    assert open_sky.beam_watts[1] > 0
    assert behind_wall.beam_watts[1] == 0
    assert 0 < behind_wall.diffuse_watts[1] < open_sky.diffuse_watts[1]


def test_inverter_sleep_keeps_night_zero_distinct_from_missing_input():
    night = _WINTER.replace(hour=0)
    weather = WeatherSeries((
        WeatherSlot(night, 0, 0, 0, 0),
        WeatherSlot(night + _QUARTER, 0, 0, 0, None),
    ))
    result = compute_forecast(_SITE, weather, night)

    assert result.total_watts == result.ac_watts == (0, 0)
    assert result.night_zero_slots == {night}
    assert result.invalid_weather_slots == {night + _QUARTER}
    assert dc_power("unavailable") is None
    assert dc_power("0") == 0
    sleep_hours = {(night + timedelta(hours=i)).isoformat(): 0.0 for i in range(8)}
    assert not frozen_hourly(sleep_hours)


def test_partial_channel_outage_censors_its_group_only_during_the_loss():
    first = _WINTER.isoformat()
    second = (_WINTER + timedelta(hours=1)).isoformat()
    group = InverterGroup("dual", ("M1", "M2"), ac_limit_w=650, inverter_efficiency=.9)
    measured = {"M1": {first: 100, second: 120}, "M2": {first: 90}, "M3": {first: 85, second: 90}}

    assert censored_actual_hours((group,), measured) == {"M1": {second}, "M2": {second}}


def test_nighttime_foreign_ac_requires_three_closed_dark_intervals():
    night = _WINTER.replace(hour=0)
    site = replace(_SITE, ac_actual_entity="sensor.net", ac_actual_invert=True)
    # Feed-in is negative on this meter. A source at night produces 18 W
    # across a UTC-hour boundary while the PV plane is dark.
    buckets = {night: {55: (-18.0, 0.0)}, night + timedelta(hours=1): {0: (-18.0, 0.0), 5: (-18.0, 0.0)}}
    assert unexpected_dark_ac(buckets, site, night, night + timedelta(minutes=70))
    assert not unexpected_dark_ac(buckets, site, night, night + timedelta(minutes=69))
    assert not unexpected_dark_ac(buckets, replace(site, ac_actual_invert=False), night, night + timedelta(hours=2))


def test_restart_needs_eight_distinct_intraday_quarters_before_correcting():
    # Every usable sample has a measured/model ratio of 0.75. Its weighted
    # average is therefore 0.75 under any positive weights once there is
    # sufficient independent coverage for a restarted scalar.
    samples = [IntradaySample(_SUMMER - i * _QUARTER, .6, .8, 80) for i in range(8)]

    assert compute_intraday_scalar([], now=_SUMMER) == 1
    assert compute_intraday_scalar(samples[:7] + [samples[0]], now=_SUMMER) == 1
    assert compute_intraday_scalar(samples, now=_SUMMER) == pytest.approx(.75)


@pytest.mark.parametrize(("day", "first_utc", "quarters", "energy_kwh"), [
    ("2026-03-29", datetime(2026, 3, 28, 23, tzinfo=UTC), 92, 23),
    ("2026-10-25", datetime(2026, 10, 24, 22, tzinfo=UTC), 100, 25),
], ids=("spring-forward", "fall-back"))
def test_dst_preserves_quarter_energy_and_distinct_utc_hours(day, first_utc, quarters, energy_kwh):
    totals = EnergyTotals(tz=ZoneInfo("Europe/Berlin"))
    starts = [first_utc + i * _QUARTER for i in range(quarters)]
    for start in starts:
        totals.add(start, 1000)

    assert totals.daily_kwh == {day: energy_kwh}
    assert len(complete_utc_hours(starts)) == len(totals.hourly_wh) == energy_kwh
    assert set(totals.hourly_wh.values()) == {1000}
    assert len(complete_utc_hours(starts[1:])) == energy_kwh - 1


def test_metered_model_reducer_selects_each_issued_layer_without_guessing_gaps():
    first = _SUMMER.isoformat()
    second = (_SUMMER + timedelta(hours=1)).isoformat()
    night = _SUMMER.replace(hour=0).isoformat()
    site = replace(_SITE, planes=(_MODULE, replace(_MODULE, name="M2", actual_entity=None)))
    snapshot = IssuedSnapshot(
        issued_at=night, status="fresh", complete_weather_hours=(night, first, second),
        per_plane={
            "M1": PlaneHourlyModeled(raw_wh={first: 100}, slow_wh={first: 70}, corrected_wh={first: 84}),
            "M2": PlaneHourlyModeled(
                raw_wh={first: 200, second: 200},
                slow_wh={first: 160, second: 160},
                corrected_wh={first: 192, second: 192},
            ),
        },
    )
    for layer, site_at_first, site_at_second, metered_at_first in (
        ("raw", 300, 240, 100), ("slow", 230, 190, 70), ("corrected", 276, 228, 84),
    ):
        total = {night: 0, first: site_at_first, second: site_at_second}
        assert metered_modeled_hourly(site, snapshot, total, layer=layer) == {night: 0, first: metered_at_first}
