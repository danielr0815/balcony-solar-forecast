"""Read-only energy balances on common Recorder intervals (ADR-0036)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import fsum, isfinite
from typing import Any

from ..const import (
    INVERTER_CAL_CLIP_HEADROOM_FRAC,
    INVERTER_CAL_MAX,
    INVERTER_CAL_MIN,
)
from . import electrical, inverter_cal
from .provenance import digest
from .solpos import sun_position
from .types import SiteConfig

_STEP = timedelta(minutes=5)


def inverter_binding(entry_id: str, site: SiteConfig) -> str:
    """A changed assignment invalidates a diagnostic balance, never a learner."""
    # Removing a previously ungrouped module must never turn a partial
    # inverter set into a complete historical match for the site meter.
    return digest((
        entry_id, sorted(p.name for p in site.planes),
        sorted((g.name, sorted(g.plane_names), g.ac_actual_entity or "") for g in site.groups),
    ))


@dataclass(frozen=True)
class Track:
    """Only accepted UTC five-minute means and complete UTC hour totals."""

    watts: dict[datetime, float]
    hours: dict[str, float]
    invalid: set[datetime]
    problem: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "status": self.problem or "measured", "intervals": len(self.watts),
            "invalid_intervals": len(self.invalid), "complete_hours": len(self.hours),
            "first": min(self.watts).isoformat() if self.watts else None,
            "last": max(self.watts).isoformat() if self.watts else None,
        }


def daylight_bins(site: SiteConfig, start: datetime, end: datetime) -> list[datetime]:
    """The diagnostic ratios omit deep darkness, the signed AC day does not."""
    starts = (start + i * _STEP for i in range((end - start) // _STEP))
    return [at for at in starts if sun_position(at + _STEP / 2, site.latitude, site.longitude)[1] > -7]


def _ratio(ac_wh: float, dc_wh: float) -> float | None:
    if dc_wh <= 0:
        return None
    ratio = ac_wh / dc_wh
    return round(ratio, 6) if isfinite(ratio) else None


def balance(
    daylight: list[datetime], *, inverters: list[Track],
    ports: list[Track], meter: Track | None = None,
) -> dict[str, Any]:
    """Compare every operand on the very same set of complete intervals.

    Group ratios can be inspected with only the group's own ports. A site
    balance requires all groups. No absent port or interval ever becomes zero.
    """
    tracks = [*inverters, *ports, *([meter] if meter else [])]
    report: dict[str, Any] = {"expected_intervals": len(daylight), "paired_intervals": 0}
    problems = sorted({t.problem for t in tracks if t.problem})
    if problems:
        return {**report, "status": "unavailable", "reasons": problems}
    if not inverters:
        return {**report, "status": "missing_inverter"}
    if any(not t.watts for t in tracks):
        return {**report, "status": "no_common_intervals"}
    first = max(min(t.watts) for t in tracks)
    last = min(max(t.watts) for t in tracks)
    paired = []
    excluded: Counter[str] = Counter()
    for at in daylight:
        if any(at in t.invalid for t in tracks):
            excluded["invalid_interval"] += 1
        elif at < first or at > last:
            excluded["unobserved_edge"] += 1
        elif any(at not in t.watts for t in tracks):
            excluded["internal_gap"] += 1
        else:
            paired.append(at)
    report["excluded"] = dict(excluded)
    report["paired_intervals"] = len(paired)
    if not paired:
        return {**report, "status": "no_common_intervals"}

    def wh(channels: list[Track]) -> float:
        return fsum(channel.watts[at] / 12 for channel in channels for at in paired)

    # A finite, corrupted Recorder row can still overflow when integrated.
    # Reject only the affected balance and keep the independent site check.
    try:
        ac = wh(inverters)
        dc = wh(ports)
        site_ac = wh([meter]) if meter else None
    except OverflowError:
        return {**report, "status": "invalid_energy_total"}
    if site_ac is not None and not isfinite(site_ac - ac):
        return {**report, "status": "invalid_energy_total"}
    report.update(
        status="partial" if excluded else "complete",
        first=paired[0].isoformat(), last=paired[-1].isoformat(), inverter_ac_wh=round(ac, 4),
    )
    if ports:
        report.update(dc_wh=round(dc, 4), inverter_ac_per_dc=_ratio(ac, dc))
    if site_ac is not None:
        report.update(site_ac_wh=round(site_ac, 4), site_minus_inverter_wh=round(site_ac - ac, 4))
        if ports:
            report["site_ac_per_dc"] = _ratio(site_ac, dc)
    return report


def calibration_screen(
    site: SiteConfig, keys: list[str], meter: Track, ports: dict[str, Track],
) -> dict[str, Any]:
    """Show hourly η gates on today's evidence, without asserting a past fold."""
    reasons: Counter[str] = Counter()
    ratios: dict[str, float] = {}
    for hour in keys:
        if hour not in meter.hours:
            reasons["missing_ac_hour"] += 1
            continue
        if any(hour not in port.hours for port in ports.values()):
            reasons["missing_dc_hour"] += 1
            continue
        dc = {name: port.hours[hour] for name, port in ports.items()}
        headroom = all(
            electrical._clamp_eta(group.inverter_efficiency) * sum(dc[name] for name in group.plane_names)
            < group.ac_limit_w * INVERTER_CAL_CLIP_HEADROOM_FRAC for group in site.groups
        )
        ratio = inverter_cal.eligible_ratio(meter.hours[hour], sum(dc.values()), clip_headroom_ok=headroom)
        if ratio is None:
            reasons["low_dc_load" if headroom else "near_clipping"] += 1
        else:
            ratios[hour] = round(ratio, 6)
            if not INVERTER_CAL_MIN <= ratio <= INVERTER_CAL_MAX:
                reasons["out_of_band"] += 1
    accepted = len(keys) - sum(reasons.values())
    return {
        "status": "eligible_pairs" if accepted else "no_eligible_pairs",
        "expected_hours": len(keys), "eligible_hours": accepted,
        "excluded": dict(reasons), "ratios": ratios,
    }
