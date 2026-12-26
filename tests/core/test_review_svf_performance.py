"""Preserve seasonal/profile quadrature and avoid redundant sky-view work."""

import math
from bisect import bisect_right
from dataclasses import replace

import pytest
from balcony_solar_forecast.core import horizon
from balcony_solar_forecast.core.types import HorizonRow, PlaneConfig


def _profile_plane():
    return PlaneConfig(
        name="Profile", azimuth_deg=330, tilt_deg=74, wp=100,
        horizon=(
            HorizonRow(73, 24, 0.25, tau_points=((0, 0.1), (13, 0.4), (24, 0.7))),
            HorizonRow(198, 73, 0.15, diffuse_tau=0.3),
            HorizonRow(311, 42, 0.15, tau_points=((0, 0.1), (17, 0.33), (42, 0.4))),
            HorizonRow(0.5, 39, 0.3, tau_points=((0, 0.15), (22, 0.5), (39, 0.45))),
        ),
    )


def test_static_profile_reuses_quadrature_across_dates():
    plane = _profile_plane()
    first = horizon.sky_view_factor(plane, doy=51)
    before = horizon._sky_view_factor_cached.cache_info()
    assert horizon.sky_view_factor(plane, doy=321) == first
    after = horizon._sky_view_factor_cached.cache_info()
    assert after.misses == before.misses


def test_profile_brackets_columns_once_instead_of_each_elevation_band(monkeypatch):
    plane = _profile_plane()
    horizon._sky_view_factor_cached.cache_clear()
    wraps = 0
    wrap = horizon._wrap360

    def counted_wrap(azimuth):
        nonlocal wraps
        wraps += 1
        return wrap(azimuth)

    monkeypatch.setattr(horizon, "_wrap360", counted_wrap)
    value = horizon.sky_view_factor(plane, doy=51)
    assert 0.0 < value < 1.0
    # A full row scan per column plus initial sorting fits this bound even in
    # the longest wrap-free segment. Repeating the scan per band does not.
    assert wraps <= 4 + 360 * 9


def _numeric_svf(plane, doy):
    """Independent projected solid-angle sum over a fine elevation raster."""
    rows = sorted(plane.horizon, key=lambda row: row.azimuth_deg)
    angles = [row.azimuth_deg for row in rows] + [rows[0].azimuth_deg + 360.0]
    rows.append(rows[0])
    beta, facing = map(math.radians, (plane.tilt_deg, plane.azimuth_deg))
    numerator = denominator = 0.0

    def tau(row, elevation):
        if row.diffuse_tau is not None:
            return row.diffuse_tau
        leafed = row.tau_points or ((0.0, row.tau if row.tau_leafed is None else row.tau_leafed),)
        bare = row.tau_points_bare or ((0.0, row.tau if row.tau_bare is None else row.tau_bare),)

        def sample(points):
            for (lo, left), (hi, right) in zip(points, points[1:], strict=False):
                if elevation <= hi:
                    f = max(0.0, (elevation - lo) / (hi - lo))
                    return (1.0 - f) * left + f * right
            return points[-1][1]

        if not row.seasonal or doy is None:
            return row.tau if row.tau_points is None else sample(leafed)
        fraction = horizon.foliage_fraction(doy)
        return (1.0 - fraction) * sample(bare) + fraction * sample(leafed)

    for index in range(360):
        az = index + 0.5
        if az < angles[0]:
            az += 360.0
        idx = bisect_right(angles, az) - 1
        left, right = rows[idx:idx + 2]
        f = (az - angles[idx]) / (angles[idx + 1] - angles[idx])
        edge = (1.0 - f) * left.elevation_deg + f * right.elevation_deg
        for lo, hi, below in ((0.0, edge, True), (edge, 90.0, False)):
            bins = max(1, math.ceil((hi - lo) * 5))
            width = (hi - lo) / bins
            for j in range(bins):
                elevation = lo + (j + 0.5) * width
                rad = math.radians(elevation)
                projected = (math.sin(beta) * math.cos(rad) * math.cos(math.radians(az) - facing)
                             + math.cos(beta) * math.sin(rad))
                weight = max(projected, 0.0) * math.cos(rad) * width
                denominator += weight
                if below:
                    weight *= (1.0 - f) * tau(left, elevation) + f * tau(right, elevation)
                numerator += weight
    return numerator / denominator


def test_seasonal_plateaus_share_quadrature_without_merging_winter_and_summer():
    plane = replace(_profile_plane(), horizon=(
        HorizonRow(0, 30, 0.25, seasonal=True, tau_bare=0.8), *_profile_plane().horizon,
    ))
    horizon._sky_view_factor_cached.cache_clear()
    winter = horizon.sky_view_factor(plane, 1)
    summer = horizon.sky_view_factor(plane, 180)
    assert horizon.sky_view_factor(plane, 355) is winter
    assert horizon.sky_view_factor(plane, 181) is summer
    assert winter > summer
    assert horizon._sky_view_factor_cached.cache_info().misses == 2


@pytest.mark.parametrize("doy", [None, 1, 100, 110, 200, 315, 366])
def test_profile_quadrature_matches_independent_reference_at_wrap_and_seasonal_ramps(doy):
    plane = _profile_plane()
    seasonal = HorizonRow(
        198, 73, 0.15, seasonal=True, tau_bare=0.65,
        tau_points=((0, 0.13), (29, 0.05), (73, 0.2)),
        tau_points_bare=((0, 0.66), (29, 0.24), (73, 0.72)),
    )
    plane = replace(plane, horizon=(plane.horizon[0], seasonal, *plane.horizon[2:]))
    # Frozen outputs from the parent quadrature for this synthetic geometry.
    expected = {
        None: 0.5302496987204313,
        1: 0.5540091779705972,
        100: 0.5452041412113448,
        110: 0.5390547354796835,
        200: 0.5302496987204313,
        315: 0.5421294383455141,
        366: 0.5540091779705972,
    }
    svf = horizon.sky_view_factor(plane, doy)
    assert svf == pytest.approx(_numeric_svf(plane, doy), rel=0, abs=2e-6)
    # The former midpoint band rule agreed to 0.02 percentage points but
    # introduced elevation error even where an unrelated row supplied a cut.
    assert svf == pytest.approx(expected[doy], rel=0, abs=2e-4)


def test_maximal_profile_agrees_with_independent_projection_and_uses_local_bands(monkeypatch):
    plane = replace(_profile_plane(), tilt_deg=30, horizon=tuple(
        HorizonRow(i * 5.625, 89.99, 0.5, seasonal=True, tau_bare=0.7,
                   tau_points=tuple((j * 7.55 + i * 0.1, 0.3 + j * 0.03) for j in range(12)))
        for i in range(64)
    ))
    count = 0
    inner = horizon._inner_elevation_integral

    def counted(*args, **kwargs):
        nonlocal count
        count += 1
        return inner(*args, **kwargs)

    monkeypatch.setattr(horizon, "_inner_elevation_integral", counted)
    svf = horizon.sky_view_factor(plane, 180)
    assert svf == pytest.approx(_numeric_svf(plane, 180), abs=2e-6)
    # Cold quadrature may evaluate the open column, edge and at most both
    # profiles' 12 knots per azimuth; unrelated knots cannot add work.
    assert count <= 360 * (2 + 2 * 12)
