"""Offline sampling must isolate beam geometry from weather and AC effects."""
from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast.core import engine
from balcony_solar_forecast.core.types import (
    HorizonRow,
    InverterGroup,
    PlaneConfig,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)

from scripts.validation.shadow_sampling import sampled_forecast

NOON = datetime(2026, 3, 21, 12, tzinfo=UTC)
SUN = WeatherSlot(NOON, 650, 800, 70, 10)
PLANE = PlaneConfig('P', 180, 45, 400)
SITE = SiteConfig(45, 0, (PLANE,), ())


def run(*slots, site=SITE, samples=3, rule=None):
    return sampled_forecast(engine, site, WeatherSeries(slots), samples=samples, rule=rule, tz=UTC)


def test_midpoint_identity_and_discontinuous_input():
    night = WeatherSlot(NOON.replace(hour=1), 0, 0, 0, -2)
    result = run(night, SUN, samples=1)
    assert result.slot_starts == (night.start, NOON)
    plane, = result.plane_results
    assert plane.watts == plane.raw_watts
    assert plane.watts[0] == 0 < plane.watts[1]


@pytest.mark.parametrize(('count', 'fraction'), [(1, 0), (3, 1/3), (5, 2/5)])
def test_edge_integrates_transmittance_before_temperature_conversion(count, fraction):
    # The sun crosses this wall right at the middle sample. West is blocked.
    az = engine.solpos.sun_position(SUN.midpoint, 45, 0)[0]
    def wall(name, a, e, prior):
        return float(a < az)
    trial = run(SUN, samples=count, rule=wall).plane_results[0]
    reference = run(SUN, samples=1, rule=lambda *args: fraction).plane_results[0]
    assert trial.watts == pytest.approx(reference.watts)
    assert 0 < trial.watts[0] < trial.raw_watts[0]


def test_static_shadow_and_shared_inverter_are_preserved():
    plane = PlaneConfig('Q', 180, 45, 400, horizon=(HorizonRow(0, 90, 0.0),))
    site = SiteConfig(45, 0, (PLANE, plane), (InverterGroup('I', ('P', 'Q'), 100, 1.0),))
    p, q = run(SUN, site=site, samples=5).plane_results
    assert 0 < q.watts[0] < p.watts[0]
    assert p.watts[0]+q.watts[0] == pytest.approx(100)
    assert p.raw_watts == pytest.approx(p.watts)
    assert q.raw_watts == pytest.approx(q.watts)


@pytest.mark.parametrize('bad', [-0.1, 1.01, float('nan'), float('inf'), True])
def test_bad_candidate_cannot_be_scored(bad):
    with pytest.raises(ValueError):
        run(SUN, rule=lambda *args: bad)


@pytest.mark.parametrize('slots', [(), (SUN, SUN), (WeatherSlot(NOON, 0, 0, 0, True),),
                                   (WeatherSlot(NOON, 0, 0, float('nan'), 0),),
                                   (WeatherSlot(NOON, 10, 5, 5, 0, radiation_complete=False),), (WeatherSlot(NOON, 100, -1, 20, 2),),
                                   (WeatherSlot(NOON+timedelta(minutes=1), 10, 5, 8, 1),)])
def test_reject_incomplete_or_ambiguous_evidence(slots):
    with pytest.raises(ValueError):
        run(*slots)


def test_real_horizon_step_is_sampled_without_custom_rule():
    az = engine.solpos.sun_position(SUN.midpoint, 45, 0)[0]
    plane = PlaneConfig('P', 180, 45, 400, horizon=(
        HorizonRow(0, 0, 1), HorizonRow(az-0.01, 0, 1),
        HorizonRow(az, 90, 0), HorizonRow(359, 90, 0),
    ))
    site = SiteConfig(45, 0, (plane,), ())
    baseline = run(SUN, site=site, samples=1).plane_results[0]
    sampled = run(SUN, site=site, samples=3).plane_results[0]
    assert sampled.raw_watts == baseline.raw_watts
    assert sampled.watts[0] > baseline.watts[0]
    assert sampled.watts == pytest.approx(run(SUN, site=site, samples=1, rule=lambda *args: 1/3).plane_results[0].watts)


def test_candidate_endpoints_are_valid_and_only_direct_light_is_removed():
    blocked, clear = [run(SUN, rule=lambda *args, tau=tau: tau).plane_results[0] for tau in (0, 1)]
    assert 0 < blocked.watts[0] < clear.watts[0]
    assert clear.watts == blocked.raw_watts == clear.raw_watts
