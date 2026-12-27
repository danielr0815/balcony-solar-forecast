"""Contract boundaries for beam shading and inverter calibration."""

from math import inf, nextafter

import pytest
from balcony_solar_forecast.core.inverter_cal import update
from balcony_solar_forecast.core.plane_physics import static_beam_tau
from balcony_solar_forecast.core.types import HorizonRow, InverterCalState, PlaneConfig


def test_north_wrapped_horizon_keeps_exact_edge_shaded():
    """At the interpolated edge the beam still sees the transmissive obstruction."""
    plane = PlaneConfig(
        "porch", 0.0, 60.0, 400.0,
        horizon=(HorizonRow(10.0, 40.0, 0.6), HorizonRow(350.0, 20.0, 0.2)),
    )

    # Due north the bracket is exactly halfway between the listed rows.
    assert static_beam_tau(plane, 0.0, nextafter(30.0, -inf), 180) == pytest.approx(0.4)
    assert static_beam_tau(plane, 0.0, 30.0, 180) == pytest.approx(0.4)
    assert static_beam_tau(plane, 0.0, nextafter(30.0, inf), 180) == 1.0


@pytest.mark.parametrize(("edge", "outside"), [
    (0.90, nextafter(0.90, -inf)),
    (0.99, nextafter(0.99, inf)),
])
def test_eta_band_keeps_exact_endpoints_and_excludes_adjacent_values(edge, outside):
    """The documented plausibility interval includes both of its endpoints."""
    neutral = InverterCalState()
    assert update(neutral, [outside]) is neutral

    observed = update(neutral, [outside, edge])
    assert observed.n == 1
    assert observed.eta == edge
