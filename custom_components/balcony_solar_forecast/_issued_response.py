"""Read-only local-day projection of an archived forecast (SPEC §18.4)."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _is_on_local_day, _round3
from .core.bias import regime_matches
from .core.types import IssuedSnapshot


def _legacy_covered_day_wh(day: date, corrected: dict[str, float]) -> float | None:
    """Sum already coverage-filtered UTC hours that tile the exact local day."""
    start = dt_util.as_utc(dt_util.start_of_local_day(datetime.combine(day, datetime.min.time())))
    stop = dt_util.as_utc(dt_util.start_of_local_day(
        datetime.combine(day + timedelta(days=1), datetime.min.time()),
    ))
    one_hour = timedelta(hours=1)
    window = stop - start
    # Even a positively covered UTC hour cannot prove the energy of the part
    # on one side of a fractional local midnight.
    if (window <= timedelta(0) or window % one_hour
            or start.minute or start.second or start.microsecond):
        return None
    covered: dict[datetime, float] = {}
    for stamp, value in corrected.items():
        parsed = dt_util.parse_datetime(stamp)
        if parsed is not None and value >= 0:
            covered[dt_util.as_utc(parsed)] = value
    expected = [start + i * one_hour for i in range(window // one_hour)]
    if not all(hour in covered for hour in expected):
        return None
    total = sum(covered[hour] for hour in expected)
    return total if math.isfinite(total) else None


def _daily_dc_wh(
    day: date, snap: IssuedSnapshot, corrected: dict[str, float],
) -> tuple[float | None, str]:
    """Prefer proven slot coverage, falling back only to a fully covered legacy day."""
    iso = day.isoformat()
    daily_kwh = snap.corrected_daily_kwh.get(iso)
    if snap.weather_day_complete is True and daily_kwh is not None and daily_kwh >= 0:
        daily_wh = _round3(daily_kwh * 1000.0)
        daily_coverage = "complete"
    else:
        daily_wh = None
        daily_coverage = (
            "incomplete" if snap.weather_day_complete is False or (
                snap.weather_day_complete is None
                and any(_is_on_local_day(hour, iso) for hour in snap.invalid_weather_hours)
            ) else "unknown"
        )
        if (daily_coverage == "unknown" and snap.weather_day_complete is None
                and snap.complete_weather_hours is not None):
            legacy_total = _legacy_covered_day_wh(day, corrected)
            if legacy_total is not None:
                daily_wh = _round3(legacy_total)
                daily_coverage = "complete"
    return daily_wh, daily_coverage


@dataclass(frozen=True)
class _IssuedHours:
    """Apply the same local-day and weather filter to every archived series."""

    snap: IssuedSnapshot
    iso: str

    def usable(self, hour: str) -> bool:
        return _is_on_local_day(hour, self.iso) and self.snap.weather_hour_usable(hour)

    def covered_curve(self, curve: dict[str, float]) -> dict[str, float]:
        return {hour: wh for hour, wh in curve.items() if self.usable(hour)}

    def ac_curve(
        self, current_eta: Callable[[], float | None], corrected: dict[str, float],
    ) -> tuple[dict[str, float], float | None, str]:
        snap = self.snap
        # DC->AC efficiency: the eta frozen INTO the snapshot at issue time (no
        # hindsight). A legacy snapshot lacks it — fall back to the CURRENT learned
        # eta and flag the substitution so a reader never mistakes it for the issued
        # value (IRC-5/SCT-4).
        stored_ac = snap.corrected_ac_hourly_wh
        if snap.eta is not None:
            eta = snap.eta
            eta_source = "snapshot"
        elif stored_ac is not None:
            # A multi-inverter snapshot can have exact AC without a common eta.
            eta = None
            eta_source = "unavailable"
        else:
            eta = current_eta()
            eta_source = "current"
        if stored_ac is not None:
            ac = self.covered_curve(stored_ac)
        else:
            ac = {key: value * eta for key, value in corrected.items()} if eta is not None else {}
        return ac, eta, eta_source

    def plane_curves(self) -> dict[str, dict[str, dict[str, float | None]]]:
        planes = {}
        for name, plane in self.snap.per_plane.items():
            curves = {}
            for key in ("raw_wh", "slow_wh", "corrected_wh"):
                curve = self.covered_curve(getattr(plane, key))
                if curve:
                    curves[key] = {hour: _round3(value) for hour, value in curve.items()}
            if curves:
                planes[name] = curves
        return planes


def issued_forecast_response(
    day: date, stored: dict[str, Any] | None, oldest: str | None,
    *, zone_matches: bool, current_eta: Callable[[], float | None],
    include_history: bool, include_planes: bool,
) -> dict[str, Any]:
    """Render the stored issue without recomputing it from current learning."""
    iso = day.isoformat()
    if not zone_matches:
        # Never combine a clipped curve with totals for another local day.
        return {"result": {
            "date": iso, "available": False, "oldest_available": oldest,
            "reason": "time_zone_changed",
        }}
    if stored is None:
        # Missing day: not an error — the card draws no forecast line.
        return {
            "result": {
                "date": iso,
                "available": False,
                "oldest_available": oldest,
            }
        }

    snap = IssuedSnapshot.from_dict(stored)
    legacy = snap.version == 1
    hours = _IssuedHours(snap, iso)
    corrected = hours.covered_curve(
        snap.legacy_hourly_wh if legacy else snap.corrected_hourly_wh or snap.raw_hourly_wh,
    )
    raw = hours.covered_curve(snap.raw_hourly_wh) if not legacy else {}
    daily_wh, daily_coverage = _daily_dc_wh(day, snap, corrected)
    ac, eta, eta_source = hours.ac_curve(current_eta, corrected)
    # Applied day-ahead factor per hour (corrected / raw), i.e. the shademap ∘
    # day-ahead correction the served curve carried over the pure physics
    # (SCT-4). Omitted for an hour whose raw is ~0 (undefined ratio).
    applied_factor = {
        k: round(corrected[k] / raw[k], 4)
        for k in corrected
        if k in raw and raw[k] > 0.0
    }
    extras = _optional_fields(
        stored, day, hours, include_history=include_history, include_planes=include_planes,
    )
    return {
        "result": {
            "date": iso,
            "available": True,
            "curve_source": "legacy" if legacy else "snapshot",
            "issued_at": snap.issued_at,
            "oldest_available": oldest,
            "hourly_wh": {k: _round3(v) for k, v in corrected.items()},
            "raw_hourly_wh": {k: _round3(v) for k, v in raw.items()},
            "hourly_wh_ac": {key: _round3(value) for key, value in ac.items()},
            "daily_wh": daily_wh,
            "daily_coverage": daily_coverage,
            "ac_source": "snapshot" if snap.corrected_ac_hourly_wh is not None else "reconstructed",
            "computed_at": snap.computed_at,
            "archived_at": snap.archived_at,
            "provenance": snap.provenance,
            "bands": snap.bands,
            "band_aggregation": "marginal_slot_curves" if snap.bands is not None else None,
            "eta": round(eta, 4) if eta is not None else None,
            "eta_source": eta_source,
            "cloud_class_by_hour": {
                hour: cloud for hour, cloud in snap.cloud_class_by_hour.items() if hours.usable(hour)
            },
            "applied_factor_by_hour": applied_factor,
            **extras,
        }
    }


def _optional_fields(
    stored: dict[str, Any], day: date, hours: _IssuedHours,
    *, include_history: bool, include_planes: bool,
) -> dict[str, Any]:
    """Legacy snapshots can expose empty planes, but never a history or trial."""
    legacy = hours.snap.version == 1
    history = []
    if include_history and not legacy:
        from . import _forecast_history

        history = _forecast_history.public(stored, day)
    regimes = {}
    archived = stored.get("forecast_regime_by_hour")
    if not legacy and isinstance(archived, dict):
        regimes = {
            hour: archived[hour] for hour, cloud in hours.snap.cloud_class_by_hour.items()
            if hours.usable(hour) and (
                regime_matches(cloud, archived.get(hour))
                or (archived.get(hour) == "changing" and hour in hours.snap.cell_transition_hours)
            )
        }
    planes = {}
    trial = None
    if include_planes and not legacy:
        if "shadow_trial" in stored:
            from ._shadow_trial import public_day

            trial = public_day(stored, day)
        planes = hours.plane_curves()

    return {
        **({"forecast_regime_by_hour": regimes} if regimes else {}),
        **({"intraday_history": history} if history else {}),
        **({"per_plane": planes} if include_planes else {}),
        **({"shadow_trial": trial} if trial is not None else {}),
    }
