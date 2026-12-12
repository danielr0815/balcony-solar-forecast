"""Offline sensitivity of DC forecasts to sub-slot shadow transitions.

The normal engine still evaluates irradiance, IAM and diffuse sky at the
quarter-hour midpoint. Only beam and circumsolar transmittance are integrated.
The existing learner hook applies this alternative before Ross and group limits.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from math import isfinite
from statistics import fmean

from .replay_benchmark import number

# Module, azimuth, elevation, static beam transmittance -> candidate value.
BeamRule = Callable[[str, float, float, float], float]


def sampled_forecast(engine, site, weather, *, tz, samples: int, rule: BeamRule | None = None):
    """Return a ForecastResult with baseline raw_watts and candidate watts.

    Use the typed site and weather from the same validation kernel as engine.
    Times must be ordered UTC quarters. Missing quarters are not interpolated.
    The hook has no timestamp, so index by its exact solar coordinates and
    day of year, never by invocation order (the engine skips dark slots).
    """
    if type(samples) is not int or samples not in (1, 3, 5):
        raise ValueError('Use one, three or five midpoint samples')
    def position(at):
        az, el = engine.solpos.sun_position(at, site.latitude, site.longitude)
        return az, el, at.timetuple().tm_yday

    positions = {}
    previous: datetime | None = None
    for slot in weather.slots:
        start = slot.start
        if (start.utcoffset() != timedelta(0) or start.minute % 15 or start.second
                or start.microsecond or previous is not None and start <= previous):
            raise ValueError('Expected unique ordered UTC quarters')
        if (not slot.radiation_complete or any(number(v) is None for v in (slot.ghi, slot.dhi, slot.dni))
                or isinstance(slot.temp_c, bool) or not isinstance(slot.temp_c, (int, float))
                or not isfinite(slot.temp_c)):
            raise ValueError('Unusable weather slot')
        previous = start

        key = position(slot.midpoint)
        if key in positions:
            raise ValueError('Ambiguous solar position')
        positions[key] = tuple(
            position(start + timedelta(seconds=(i + 0.5) * 900 / samples))
            for i in range(samples)
        )
    if not positions:
        raise ValueError('No weather slots')
    planes = {p.name: p for p in site.planes}

    def beam(name, az, el, doy, prior):
        if samples == 1 and rule is None:
            return prior
        values = []
        for a, e, day in positions[az, el, doy]:
            tau = engine.plane_physics.static_beam_tau(planes[name], a, e, day)
            if rule is not None:
                tau = rule(name, a, e, tau)
                if number(tau) is None or tau > 1:
                    raise ValueError('Expected a finite transmittance in [0, 1]')
            values.append(tau)
        return fmean(values)

    return engine.compute_forecast(
        site, weather, weather.slots[0].start, tz=tz, hooks=engine.LearnerHooks(beam_tau=beam)
    )
