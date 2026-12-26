"""Compute the parallel M4/M8 shadow candidate on a complete local day."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from math import isfinite
from statistics import fmean

from ..const import SLOT_HOURS, SLOT_SECONDS
from . import engine, plane_physics, solpos
from .curves import EnergyTotals
from .types import PlaneConfig, SiteConfig, WeatherSeries, WeatherSlot

_TARGETS = {"M4": (60.0, 0.41), "M8": (65.0, 0.42)}
_WALL_AZ = 195.0
_TAPER_START = 192.5
_TAPER_END = 194.7
_SLOT = timedelta(seconds=SLOT_SECONDS)
_SAMPLE_OFFSETS = tuple((index + 0.5) * _SLOT / 5 for index in range(5))
PHASES = ("before", "partial", "wall_transition", "full_shadow")
PHASE_WINDOW_AZ = (170.0, 210.0)


@dataclass(frozen=True)
class PartialShadow:
    start_az: float
    tau: float


def _partial_shadow(plane: PlaneConfig) -> PartialShadow | None:
    """Match the scalar partial-shadow plateau followed by the opaque wall."""
    tilt, tau = _TARGETS[plane.name]
    if (plane.wp, plane.azimuth_deg, plane.tilt_deg) != (430.0, 205.0, tilt):
        return None

    for lower, upper, wall in zip(plane.horizon, plane.horizon[1:], plane.horizon[2:], strict=False):
        if wall.azimuth_deg != _WALL_AZ:
            continue
        if not (
            0.0 <= lower.azimuth_deg <= _TAPER_START
            and _TAPER_END <= upper.azimuth_deg < _WALL_AZ
            and 0.0 < lower.elevation_deg == upper.elevation_deg < 90.0
            and abs(lower.tau - tau) < 0.005
            and lower.tau == upper.tau
            and wall.elevation_deg == 90.0
            and wall.tau == 0.0
            and all(not row.seasonal and row.tau_points is None for row in (lower, upper, wall))
        ):
            return None
        return PartialShadow(lower.azimuth_deg, upper.tau)
    return None


def _trial_planes(site: SiteConfig) -> dict[str, tuple[PlaneConfig, PartialShadow]] | None:
    planes = {}
    for name in _TARGETS:
        plane = site.plane_by_name(name)
        if plane is None or (partial := _partial_shadow(plane)) is None:
            return None
        planes[name] = (plane, partial)
    return planes


def matches_site(site: SiteConfig) -> bool:
    """Whether both modules have the geometry and priors for the trial."""
    return _trial_planes(site) is not None


def _finite(value: float | None) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _day_weather(weather: WeatherSeries, day: date, tz: tzinfo) -> WeatherSeries | None:
    first = datetime.combine(day, time.min, tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time.min, tz).astimezone(UTC)
    if (end <= first or first.replace(minute=0, second=0, microsecond=0) != first
            or end.replace(minute=0, second=0, microsecond=0) != end):
        return None

    expected = first
    slots: list[WeatherSlot] = []
    for slot in weather.slots:
        start = slot.start
        offset = start.utcoffset()
        if offset is None:
            return None
        if not first <= start < end:
            continue
        if (
            offset != timedelta(0)
            or start != expected
            or start.astimezone(tz).date() != day
            or not slot.radiation_complete
            or not slot.ghi_present
            or not _finite(slot.temp_c)
            or any(not _finite(value) or value < 0 for value in (slot.ghi, slot.dhi, slot.dni))
            or (slot.snow_depth_m is not None
                and (not _finite(slot.snow_depth_m) or slot.snow_depth_m < 0))
        ):
            return None
        # Use fixed-offset UTC arithmetic even if the source timezone has DST.
        slots.append(replace(slot, start=start.astimezone(UTC)))
        expected += _SLOT

    return WeatherSeries(tuple(slots)) if expected == end else None


def calculate(
    site: SiteConfig, weather: WeatherSeries, now: datetime, tz: tzinfo,
    hooks: engine.LearnerHooks | None, day: date,
) -> dict[str, dict[str, float]] | None:
    """Return candidate M4/M8 corrected DC Wh by UTC hour, including darkness."""
    curves = calculate_curves(site, weather, now, tz, hooks, day)
    return curves.hourly_wh if curves is not None else None


@dataclass(frozen=True)
class CandidateCurves:
    hourly_wh: dict[str, dict[str, float]]
    quarter_hourly_wh: dict[str, dict[str, float]]
    phase_by_slot: dict[str, str]


def calculate_curves(
    site: SiteConfig, weather: WeatherSeries, now: datetime, tz: tzinfo,
    hooks: engine.LearnerHooks | None, day: date,
) -> CandidateCurves | None:
    """Keep the original candidate aggregation and the UTC quarter-hour inputs."""
    planes = _trial_planes(site)
    if planes is None:
        return None
    day_weather = _day_weather(weather, day, tz)
    if day_weather is None:
        return None

    def position(at: datetime) -> tuple[float, float, int]:
        az, el = solpos.sun_position(at, site.latitude, site.longitude)
        return az, el, at.timetuple().tm_yday

    positions = {}
    phase_by_slot = {}
    partial_start = min(partial.start_az for _, partial in planes.values())
    for slot in day_weather.slots:
        midpoint = position(slot.midpoint)
        if midpoint in positions:
            return None
        positions[midpoint] = tuple(position(slot.start + offset) for offset in _SAMPLE_OFFSETS)
        az, el, doy = midpoint
        if el <= 0.0 or not PHASE_WINDOW_AZ[0] <= az < PHASE_WINDOW_AZ[1]:
            continue
        if az < partial_start:
            phase = "before"
        elif az < _TAPER_START:
            phase = "partial"
        elif az < _WALL_AZ:
            phase = "wall_transition"
        elif all(plane_physics.static_beam_tau(plane, az, el, doy) == 0.0 for plane, _ in planes.values()):
            phase = "full_shadow"
        else:
            continue
        phase_by_slot[slot.start.isoformat()] = phase

    frozen_hooks = hooks if hooks is not None else engine.LearnerHooks()

    def beam(name: str, az: float, el: float, doy: int, prior: float) -> float:
        if name in planes:
            plane, partial = planes[name]
            values = []
            for sample_az, sample_el, sample_doy in positions[az, el, doy]:
                tau = plane_physics.static_beam_tau(plane, sample_az, sample_el, sample_doy)
                if name == "M8" and _TAPER_START < sample_az < _WALL_AZ and tau < 1.0:
                    taper = max(0.0, _TAPER_END - sample_az) / (_TAPER_END - _TAPER_START)
                    tau = min(tau, partial.tau * taper)
                values.append(tau)
            prior = fmean(values)
        if frozen_hooks.beam_tau is not None:
            return frozen_hooks.beam_tau(name, az, el, doy, prior)
        return prior

    result = engine.compute_forecast(
        site, day_weather, now, tz, hooks=replace(frozen_hooks, beam_tau=beam),
    )
    hours, quarters = {}, {}
    for plane_result in result.plane_results:
        if plane_result.name in planes:
            energy = EnergyTotals()
            quarter_wh = {}
            for start, watts in zip(result.slot_starts, plane_result.watts, strict=True):
                if not isfinite(watts) or watts < 0.0:
                    return None
                energy.add(start, watts)
                quarter_wh[start.isoformat()] = watts * SLOT_HOURS
            hours[plane_result.name] = energy.hourly_wh
            quarters[plane_result.name] = quarter_wh
    return CandidateCurves(hours, quarters, phase_by_slot)
