"""Analytic physics stand-ins and input data for the engine tests."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast.core import engine
from balcony_solar_forecast.core.types import (
    InverterGroup,
    PlaneConfig,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)

_TEST_DATE = datetime(2024, 6, 21, 0, 0, tzinfo=UTC)  # summer solstice-ish


_NOON_INDEX = 48


_MAX_ELEV = 62.0


def _slot_index(dt: datetime) -> int:
    delta = dt - _TEST_DATE
    return int(delta.total_seconds() // 900)


def fake_sun_position(dt_utc, lat, lon):
    """Azimuth sweeps E->S->W; elevation is a noon sine bump."""
    idx = _slot_index(dt_utc)
    day_span = 24
    frac = (idx - _NOON_INDEX) / day_span
    if abs(frac) >= 1.0:
        return (90.0 if frac < 0 else 270.0, -5.0)
    elev = _MAX_ELEV * math.cos(frac * (math.pi / 2.0))
    az = 180.0 + frac * 135.0
    return (az % 360.0, elev)


def _ang_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def fake_hay_davies_poa(ghi, dni, dhi, sun_az, sun_el, plane_az, plane_tilt, albedo, doy=None):
    """Directional POA stand-in with a clearly separable beam vs. diffuse.

    ``beam`` scales with how squarely the plane faces the sun and dies beyond
    90 deg off-azimuth; ``circumsolar`` is a small share of the beam;
    ``isotropic`` and ``ground`` are strictly diffuse (independent of the beam
    geometry), so the shademap-kills-beam-not-diffuse assertion has a nonzero
    diffuse floor to survive.
    """
    if sun_el <= 0.0:
        return {"beam": 0.0, "circumsolar": 0.0, "isotropic": 0.4 * dhi,
                "ground": albedo * ghi * 0.05}
    off = _ang_diff(sun_az, plane_az)
    facing = max(0.0, math.cos(math.radians(off)))
    elev_weight = 0.3 + 0.7 * max(0.0, math.sin(math.radians(sun_el)))
    beam = dni * facing * elev_weight
    circ = 0.0 if sun_el < 3.0 else 0.10 * beam
    iso = 0.4 * dhi
    ground = albedo * ghi * (1.0 - math.cos(math.radians(plane_tilt))) / 2.0
    return {"beam": beam, "circumsolar": circ, "isotropic": iso, "ground": ground}


def make_fake_horizon(wall_planes, wall_az, wall_from_el=90.0):
    def fake_interp_elevation(plane, sun_az):
        if plane.name in wall_planes and sun_az >= wall_az:
            return wall_from_el
        return 0.0

    def fake_transmittance_at(plane, sun_az, doy, sun_el=None):
        if plane.name in wall_planes and sun_az >= wall_az:
            return 0.0
        return 1.0

    def fake_sky_view_factor(plane, doy=None):
        return 0.7 if plane.name in wall_planes else 0.9

    return fake_interp_elevation, fake_transmittance_at, fake_sky_view_factor


@pytest.fixture
def patched_physics(monkeypatch):
    """Open horizon everywhere (no static wall) so learner effects are isolated."""
    monkeypatch.setattr(engine.solpos, "sun_position", fake_sun_position)
    monkeypatch.setattr(engine.transpose, "hay_davies_poa", fake_hay_davies_poa)
    interp, tau, svf = make_fake_horizon(set(), wall_az=9999.0)
    monkeypatch.setattr(engine.horizon, "interp_elevation", interp)
    monkeypatch.setattr(engine.horizon, "transmittance_at", tau)
    monkeypatch.setattr(engine.horizon, "sky_view_factor", svf)
    return monkeypatch


def _clear_sky_series(n=96, temp=20.0):
    slots = []
    for i in range(n):
        frac = (i - _NOON_INDEX) / 24.0
        if abs(frac) >= 1.0:
            ghi = dni = dhi = 0.0
        else:
            bump = math.cos(frac * (math.pi / 2.0))
            ghi = 900.0 * bump
            dni = 800.0 * bump
            dhi = 120.0 * bump
        start = _TEST_DATE + timedelta(minutes=15 * i)
        slots.append(WeatherSlot(start=start, ghi=ghi, dni=dni, dhi=dhi, temp_c=temp))
    return WeatherSeries(slots=tuple(slots))


def _two_plane_site():
    n_plane = PlaneConfig(name="N", azimuth_deg=25.0, tilt_deg=70.0, wp=430.0)
    s_plane = PlaneConfig(name="S", azimuth_deg=205.0, tilt_deg=70.0, wp=430.0)
    group = InverterGroup(name="WR", plane_names=("N", "S"), ac_limit_w=800.0)
    return SiteConfig(
        latitude=48.5, longitude=12.2, planes=(n_plane, s_plane), groups=(group,)
    )


def _assert_result_bit_equal(a, b) -> None:
    # Both runs use the CURRENT engine/result schema; only the plane-physics
    # primitives are replaced by the frozen reference. Dataclass equality
    # recursively includes every field, so AC/slow/diagnostic additions cannot
    # silently fall outside this whole-result equivalence proof.
    assert a == b
