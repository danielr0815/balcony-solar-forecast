"""The M4/M8 trial produces paired, fully corrected hourly DC evidence."""

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from balcony_solar_forecast.core import shadow_trial, solpos
from balcony_solar_forecast.core.engine import LearnerHooks
from balcony_solar_forecast.core.types import (
    HorizonRow,
    InverterGroup,
    PlaneConfig,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)

DAY = date(2026, 12, 12)
NOON = datetime.combine(DAY, time(12), UTC)


def _plane(name, tilt, tau):
    return PlaneConfig(name, 205, tilt, 430, horizon=(
        HorizonRow(0, 0, 1),
        HorizonRow(190, 40, tau),
        HorizonRow(194.99, 40, tau),
        HorizonRow(195, 90, 0),
        HorizonRow(359, 90, 0),
    ))


M4 = _plane("M4", 60, 0.41)
M8 = _plane("M8", 65, 0.42)
SITE = SiteConfig(45, 0, (M4, M8), ())


def _weather(day=DAY, tz=UTC, *, sun=False):
    first = datetime.combine(day, time.min, tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time.min, tz).astimezone(UTC)
    step = timedelta(minutes=15)
    slots = []
    for i in range((end - first) // step):
        start = first + i * step
        radiation = (500, 700, 50) if sun and start == NOON else (0, 0, 0)
        slots.append(WeatherSlot(start, *radiation, 10))
    return WeatherSeries(tuple(slots))


def _trace_sun(monkeypatch, elevation):
    # One lit quarter crosses the transition. Timestamp-based positions in
    # the other quarters keep their dark slots distinct.
    azimuths = {90: 192.4, 270: 193.6, 450: 194.7, 630: 194.8, 810: 195.1}

    def sun_position(at, latitude, longitude):
        seconds = (at - NOON).total_seconds()
        if seconds in azimuths:
            return azimuths[seconds], elevation
        return 45 + seconds / 3600, -5

    monkeypatch.setattr(solpos, "sun_position", sun_position)


def test_five_priors_feed_midpoint_learner_and_keep_other_planes(monkeypatch):
    _trace_sun(monkeypatch, 25)
    companion = PlaneConfig("M6", 205, 45, 430)
    site = replace(SITE, planes=(*SITE.planes, companion))
    calls = {}
    factors = []

    def beam(name, az, el, doy, prior):
        calls[name] = (az, el, doy, prior)
        return prior * 0.8

    def slot_factor(start):
        factors.append(start)
        return 0.5

    weather = _weather(sun=True)
    hooks = LearnerHooks(beam_tau=beam, slot_factor=slot_factor)
    result = shadow_trial.calculate(site, weather, NOON, UTC, hooks, DAY)
    assert result is not None
    assert calls == {
        "M4": pytest.approx((194.7, 25, 346, 4 * 0.41 / 5)),
        "M8": pytest.approx((194.7, 25, 346, (0.42 + 0.21) / 5)),
        "M6": pytest.approx((194.7, 25, 346, 1.0)),
    }
    assert factors == [NOON]
    assert hooks.beam_tau is beam
    assert set(result) == {"M4", "M8"}
    for hours in result.values():
        assert len(hours) == 24
        assert hours[NOON.isoformat()] > 0
        assert all(wh == 0 for hour, wh in hours.items() if hour != NOON.isoformat())
    with_shade_only = shadow_trial.calculate(site, weather, NOON, UTC, replace(hooks, slot_factor=None), DAY)
    assert with_shade_only is not None
    for name in result:
        assert result[name][NOON.isoformat()] == pytest.approx(with_shade_only[name][NOON.isoformat()] / 2)


def test_m8_keeps_open_samples_above_partial_profile(monkeypatch):
    _trace_sun(monkeypatch, 60)
    priors = {}

    def beam(name, az, el, doy, prior):
        priors[name] = prior
        return prior

    result = shadow_trial.calculate(SITE, _weather(sun=True), NOON, UTC, LearnerHooks(beam_tau=beam), DAY)
    assert result is not None
    assert priors == pytest.approx({"M4": 0.8, "M8": 0.8})


def test_hour_uses_reclamped_dc_and_companions_keep_their_group_share(monkeypatch):
    _trace_sun(monkeypatch, 25)
    companion = PlaneConfig("M6", 205, 45, 430)
    group = InverterGroup("I", ("M4", "M8", "M6"), 60.0, 0.8)
    site = replace(SITE, planes=(*SITE.planes, companion), groups=(group,))
    hooks = LearnerHooks(slot_factor=lambda start: 2.0)
    weather = _weather(sun=True)
    with_companion = shadow_trial.calculate(site, weather, NOON, UTC, hooks, DAY)
    pair_group = replace(group, plane_names=("M4", "M8"))
    pair = shadow_trial.calculate(replace(SITE, groups=(pair_group,)), weather, NOON, UTC, hooks, DAY)
    assert with_companion is not None and pair is not None
    assert sum(hours[NOON.isoformat()] for hours in pair.values()) == pytest.approx(60 / 0.8 / 4)
    for name in pair:
        assert 0 < with_companion[name][NOON.isoformat()] < pair[name][NOON.isoformat()]


@pytest.mark.parametrize("planes", [
    (M4,),
    (M4, replace(M8, tilt_deg=60)),
    (M4, replace(M8, wp=440)),
    (M4, replace(M8, azimuth_deg=204)),
    (M4, replace(M8, horizon=())),
    (M4, replace(M8, horizon=(*M8.horizon[:3], HorizonRow(195, 90, 0.2), M8.horizon[-1]))),
    (M4, replace(M8, horizon=M8.horizon[:2] + M8.horizon[3:])),
    (M4, _plane("M8", 65, 0.50)),
])
def test_trial_requires_both_module_geometries_and_the_partial_to_wall_profile(planes):
    assert shadow_trial.matches_site(SITE)
    site = replace(SITE, planes=planes)
    assert not shadow_trial.matches_site(site)
    assert shadow_trial.calculate(site, _weather(), NOON, UTC, None, DAY) is None


@pytest.mark.parametrize("day, count", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)])
def test_dst_days_have_complete_unique_utc_hour_keys(day, count):
    tz = ZoneInfo("Europe/Berlin")
    weather = _weather(day, tz)
    result = shadow_trial.calculate(SITE, weather, NOON, tz, None, day)
    assert result is not None
    first, end = weather.slots[0].start, weather.slots[-1].start + timedelta(minutes=15)
    hours = [(first + timedelta(hours=i)).isoformat() for i in range(count)]
    assert first + timedelta(hours=count) == end
    assert result == {name: dict.fromkeys(hours, 0.0) for name in ("M4", "M8")}
    curves = shadow_trial.calculate_curves(SITE, weather, NOON, tz, None, day)
    assert curves is not None
    expected = {(first + timedelta(minutes=15 * i)).isoformat() for i in range(count * 4)}
    assert all(quarters.keys() == expected for quarters in curves.quarter_hourly_wh.values())


def test_wall_phase_plan_uses_half_open_azimuth_bands_at_the_midpoints(monkeypatch):
    examples = [
        (169.99, 30, None),
        (170.0, 30, "before"),
        (189.99, 30, "before"),
        (190.0, 30, "partial"),
        (192.49, 30, "partial"),
        (192.5, 30, "wall_transition"),
        (194.99, 30, "wall_transition"),
        (195.0, 30, "full_shadow"),
        (209.99, 30, "full_shadow"),
        (210.0, 30, None),
        (190.0, 0, None),
    ]
    starts = [NOON + timedelta(minutes=15 * i) for i in range(len(examples))]
    at_midpoint = {start + timedelta(minutes=7, seconds=30): (az, el)
                   for start, (az, el, _) in zip(starts, examples, strict=True)}

    def sun_position(at, latitude, longitude):
        return at_midpoint.get(at, (10 + (at - NOON).total_seconds() / 3600, -5))

    monkeypatch.setattr(solpos, "sun_position", sun_position)
    curves = shadow_trial.calculate_curves(SITE, _weather(), NOON, UTC, None, DAY)
    assert curves is not None
    assert curves.phase_by_slot == {
        start.isoformat(): expected for start, (_, _, expected) in zip(starts, examples, strict=True)
        if expected is not None
    }


def test_day_with_split_utc_hours_is_rejected():
    tz = timezone(timedelta(hours=5, minutes=30))
    assert shadow_trial.calculate(SITE, _weather(DAY, tz), NOON, tz, None, DAY) is None


@pytest.mark.parametrize("changes", [
    {"temp_c": None},
    {"temp_c": True},
    {"ghi_present": False},
    {"radiation_complete": False},
    {"dni": -0.5},
    {"dhi": float("nan")},
    {"snow_depth_m": float("inf")},
    {"start": NOON.replace(tzinfo=None)},
    {"start": NOON.replace(second=1)},
    {"start": NOON.astimezone(timezone(timedelta(hours=1)))},
])
def test_any_invalid_quarter_suppresses_the_day_even_if_dark(changes):
    slots = _weather().slots
    invalid = WeatherSeries((*slots[:48], replace(slots[48], **changes), *slots[49:]))
    assert shadow_trial.calculate(SITE, invalid, NOON, UTC, None, DAY) is None


def test_missing_duplicate_and_unordered_quarters_are_rejected():
    slots = _weather().slots
    for bad in (slots[1:], slots[:-1], (*slots, slots[-1]), (slots[1], slots[0], *slots[2:])):
        assert shadow_trial.calculate(SITE, WeatherSeries(bad), NOON, UTC, None, DAY) is None
