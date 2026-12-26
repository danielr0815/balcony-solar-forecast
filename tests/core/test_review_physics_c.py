"""Regression contracts for hourly geometry evidence and physical DC references."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from balcony_solar_forecast.core import (
    bootstrap_build as boot,
)
from balcony_solar_forecast.core import (
    clearsky,
    engine,
    horizon,
    learning_inputs,
    shademap,
    solpos,
)
from balcony_solar_forecast.core.types import (
    HorizonRow,
    InverterGroup,
    PlaneConfig,
    PlaneHourlyModeled,
    ShademapState,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)

START = datetime(2026, 6, 15, 7, tzinfo=UTC)
LAT, LON = 48.5, 12.15
PANEL = PlaneConfig("panel", 180, 30, 400, actual_entity="sensor.panel")


def test_review_physics_c_tau_transition_below_edge():
    plane = replace(PANEL, horizon=(HorizonRow(0, 60, 0, tau_points=((36, 0), (37, 1))),))
    assert learning_inputs.hour_crosses_horizon(plane, START, LAT, LON)


def test_review_physics_c_clipped_collapse_reference():
    sibling = replace(PANEL, name="unmetered", actual_entity=None)
    site = SiteConfig(LAT, LON, (PANEL, sibling), (InverterGroup("clip", ("panel", "unmetered"), 18, 0.9),))
    hours = [boot.HourlyWeather(START + timedelta(hours=i), 450 + 25*i, 550 + 30*i, 110, 22)
             for i in range(8)]
    measured = {wx.start.isoformat(): 9.5 + 0.1*(i % 3) for i, wx in enumerate(hours)}
    acc = boot.accumulate_days(site, hours, {"panel": measured}, svf_by_plane={})
    assert acc.days_used == 1
    assert boot.accumulate_days(
        replace(site, groups=()), hours, {"panel": measured}, svf_by_plane={},
    ).days_used == 0


@pytest.mark.parametrize("dhi", [0.0, 0.01])
def test_review_physics_c_opaque_reference_live_and_bootstrap(dhi, monkeypatch):
    plane = replace(PANEL, tilt_deg=0, horizon=(HorizonRow(0, 90, 0),))
    monkeypatch.setattr(solpos, "sun_position", lambda *args: (180.0, 45.0))
    site = SiteConfig(LAT, LON, (plane,), ())
    ghi = clearsky.haurwitz_ghi(45.0)
    wx = boot.HourlyWeather(START, ghi, 800, dhi, 25)
    reconstructed = boot.reconstruct_plane_hour(plane, horizon.sky_view_factor(plane), wx,
                                                 latitude=LAT, longitude=LON)
    result = engine.compute_forecast(
        site, WeatherSeries((WeatherSlot(START, ghi, 800, dhi, 25),)), START,
    )
    live = result.plane_results[0]
    # At zero irradiance the Ross cell temperature is 25 °C and the
    # beam DC reference approaches Wp * efficiency * IAM-adjusted POA / 1000.
    expected = 0.4 * plane.efficiency * reconstructed.poa.beam_poa_ungated
    assert live.beam_ref_watts[0] == pytest.approx(expected, rel=1e-8)
    assert reconstructed.beam_wh == pytest.approx(live.beam_ref_watts[0], abs=1e-12)
    assert live.diffuse_ref_watts[0] == pytest.approx(reconstructed.diffuse_wh, abs=1e-12)
    if dhi == 0:
        assert reconstructed.gated_total_wh == 0.0


def test_review_physics_c_opaque_bin_requires_distinct_clear_days(monkeypatch):
    plane = replace(PANEL, tilt_deg=0, horizon=(HorizonRow(0, 90, 0),))
    site = SiteConfig(LAT, LON, (plane,), ())
    monkeypatch.setattr(solpos, "sun_position", lambda *args: (180.0, 45.0))

    def train(state, when, measured):
        key = when.isoformat()
        modeled = PlaneHourlyModeled(beam_wh={key: 100.0}, diffuse_wh={key: 1.0}, kc={key: 1.0})
        return learning_inputs.train_channel(site, state, plane.name, modeled, {key: measured})[0]

    def served(state):
        return shademap.effective_tau(state, channel=plane.name, sun_az=180.0,
                                      sun_el=45.0, doy=166, static_prior=0.0)

    opaque = ShademapState()
    zero, implausible = opaque, opaque
    for day in range(3):
        at = START + timedelta(days=day)
        zero = train(zero, at, 0.0)
        implausible = train(implausible, at, 150.0)
    assert served(zero) == served(implausible) == 0.0

    state = opaque
    for hour in range(3):
        state = train(state, START + timedelta(hours=hour), 71.0)
    assert served(state) == 0.0
    state = train(ShademapState.from_dict(state.to_dict()), START + timedelta(days=1), 71.0)
    assert served(state) == 0.0
    state = train(state, START + timedelta(days=2), 71.0)
    assert served(state) > 0.0


def test_review_physics_c_collapse_selects_metered_share_after_group_limit():
    panel = replace(PANEL, wp=5_000)
    sibling = replace(panel, name="unmetered", actual_entity=None)
    site = SiteConfig(LAT, LON, (panel, sibling),
                      (InverterGroup("clip", ("panel", "unmetered"), 900, 0.9),))
    hours = [boot.HourlyWeather(START + timedelta(hours=i), 700, 900, 110, 22)
             for i in range(8)]
    # The complete group can serve 1000 W DC of which this panel can serve
    # 500 W. The observations average 40 W (8%, versus 4% if only the
    # metered panel were included in the clamp).
    good = {wx.start.isoformat(): 39.5 + 0.1*(i % 3) for i, wx in enumerate(hours)}
    collapsed = {wx.start.isoformat(): 5.0 + 0.1*(i % 3) for i, wx in enumerate(hours)}
    assert boot.accumulate_days(site, hours, {"panel": good}, svf_by_plane={}).days_used == 1
    assert boot.accumulate_days(site, hours, {"panel": collapsed}, svf_by_plane={}).days_used == 0


def test_review_physics_c_bootstrap_opens_opaque_bin_only_from_repeated_evidence(monkeypatch):
    plane = replace(PANEL, tilt_deg=0, horizon=(HorizonRow(0, 90, 0),))
    site = SiteConfig(LAT, LON, (plane,), ())
    monkeypatch.setattr(solpos, "sun_position", lambda *args: (180.0, 45.0))
    hours = [
        boot.HourlyWeather(START + timedelta(days=i), clearsky.haurwitz_ghi(45.0), 800.0, 0.0, 25.0)
        for i in range(3)
    ]
    good = {wx.start.isoformat(): 120.0 for wx in hours}
    zero = {wx.start.isoformat(): 0.0 for wx in hours}
    acc = boot.accumulate_days(site, hours[:1], {"panel": good}, svf_by_plane={})
    assert acc.shade_samples == 1
    saved = boot.build_bootstrap_json(acc, site)
    state = ShademapState.from_dict(saved["shademap_state"])
    pooled = {"channels": ("sibling", plane.name), "sun_az": 180.0, "sun_el": 45.0,
              "doy": 166, "static_prior": 0.0}
    assert shademap.effective_tau_pooled(state, channel=plane.name, **pooled) == 0.0

    acc = boot.accumulate_days(site, hours, {"panel": good}, svf_by_plane={})
    assert acc.shade_samples == 3
    saved = boot.build_bootstrap_json(acc, site)
    state = ShademapState.from_dict(saved["shademap_state"])
    assert shademap.effective_tau_pooled(state, channel="sibling", **pooled) == 0.0
    assert shademap.effective_tau_pooled(state, channel=plane.name, **pooled) > 0.0
    assert boot.accumulate_days(site, hours, {"panel": zero}, svf_by_plane={}).shade_samples == 0


def test_review_physics_c_constant_half_shade_and_crossing_keep_distinct_rules():
    half_shade = replace(PANEL, horizon=(HorizonRow(0, 60, 0.5),))
    crossing = replace(PANEL, horizon=(HorizonRow(0, 37, 0.5),))
    assert not learning_inputs.hour_crosses_horizon(half_shade, START, LAT, LON)
    assert learning_inputs.hour_crosses_horizon(crossing, START, LAT, LON)
