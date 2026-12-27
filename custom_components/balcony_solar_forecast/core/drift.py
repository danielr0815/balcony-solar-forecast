"""Daylight DC error and independent learner protection decisions (SPEC §9.8)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ..const import (
    DRIFT_LOSS_MARGIN,
    DRIFT_LOSS_MIN_ABS_WH,
    DRIFT_LOSS_STREAK_DAYS,
    DRIFT_WINDOW_DAYS,
    LEARNER_LAYER_DAY_AHEAD,
    LEARNER_LAYER_SLOW,
    NIGHTLY_CATCHUP_MAX_DAYS,
)
from .archive_types import IssuedSnapshot
from .types import DriftState


@dataclass(frozen=True)
class DriftErrors:
    """Unrounded DC Wh for attribution. Legacy snapshots use RAW as Slow."""

    raw: float
    corrected: float
    slow: float


def daylight_errors(
    snap: IssuedSnapshot, measured_hourly: dict[str, float],
    raw_hourly: dict[str, float], corrected_hourly: dict[str, float],
    slow_curve: dict[str, float],
) -> DriftErrors | None:
    """Use identical measured daylight hours for all three curves."""
    # Legacy snapshots count a missing forecast as zero. With explicit weather
    # coverage every curve must have the target hour.
    pairs = {
        hour: wh
        for hour, wh in measured_hourly.items()
        if snap.weather_hour_usable(hour)
        and (snap.complete_weather_hours is None or all(
            hour in curve for curve in (raw_hourly, slow_curve, corrected_hourly)
        ))
        and (
            wh > 0.0 or any(
                curve.get(hour, 0.0) > 0.0
                for curve in (raw_hourly, slow_curve, corrected_hourly)
            )
        )
    }
    if not pairs:
        return None

    def _mae(curve: dict[str, float]) -> float:
        return sum(abs(curve.get(h, 0.0) - wh) for h, wh in pairs.items()) / len(pairs)

    return DriftErrors(_mae(raw_hourly), _mae(corrected_hourly), _mae(slow_curve))


def loss_streak(evidence: dict[str, dict[str, bool]], layer: str) -> tuple[int, date | None]:
    """Return the latest streak and the start of the first qualifying run."""
    previous = None
    streak = 0
    first_loss = None
    for iso, legs in sorted(evidence.items()):
        try:
            day = date.fromisoformat(iso)
        except ValueError:
            continue
        if previous is None or (day - previous).days != 1:
            streak = 0
        streak = streak + 1 if legs.get(layer) else 0
        if first_loss is None and streak == DRIFT_LOSS_STREAK_DAYS:
            first_loss = day - timedelta(days=streak - 1)
        previous = day
    return streak, first_loss


def without_loss_evidence(evidence: dict[str, dict[str, bool]], layer: str) -> dict[str, dict[str, bool]]:
    """Keep a sibling layer's verdicts when one model basis changes."""
    return {
        day: {name: lost for name, lost in legs.items() if name != layer}
        for day, legs in evidence.items()
        if any(name != layer for name in legs)
    }


def _losing(challenger_mae: float, reference_mae: float) -> bool:
    """A materially worse challenger: beats the reference by both the
    relative margin AND the absolute Wh floor (SPEC §9.8)."""
    return (
        challenger_mae > reference_mae * (1.0 + DRIFT_LOSS_MARGIN)
        and (challenger_mae - reference_mae) > DRIFT_LOSS_MIN_ABS_WH
    )


@dataclass(frozen=True)
class DriftDecision:
    """Updated rings and streaks, with the first loss for each new rollback."""

    daily: dict[str, dict[str, float]]
    evidence: dict[str, dict[str, bool]]
    day_ahead_streak: int
    slow_streak: int
    day_ahead_start: date | None
    slow_start: date | None


def evaluate_day(
    state: DriftState, iso: str, entry: dict[str, float], errors: DriftErrors,
    *, whole_day: bool, has_slow: bool, day_ahead_on: bool, slow_on: bool,
) -> DriftDecision:
    """Keep display precision separate from the strict loss thresholds."""
    daily = dict(state.daily_mae)
    daily[iso] = entry
    # Trim to the window (ISO date order == chronological).
    for stale in sorted(daily)[:-DRIFT_WINDOW_DAYS]:
        daily.pop(stale, None)

    evidence = dict(state.loss_evidence)
    # Keep enough evidence to join a delayed day at the oldest edge of the
    # catch-up window with the preceding days. Display MAEs use a shorter ring.
    max_evidence = DRIFT_WINDOW_DAYS + NIGHTLY_CATCHUP_MAX_DAYS - 1
    verdict = {}
    if day_ahead_on and whole_day:
        verdict[LEARNER_LAYER_DAY_AHEAD] = _losing(errors.corrected, errors.slow)
    if slow_on and has_slow and whole_day:
        verdict[LEARNER_LAYER_SLOW] = _losing(errors.slow, errors.raw)
    evidence[iso] = verdict
    evidence = {day: evidence[day] for day in sorted(evidence)[-max_evidence:]}
    day_ahead_streak, day_ahead_start = loss_streak(evidence, LEARNER_LAYER_DAY_AHEAD)
    slow_streak, slow_start = loss_streak(evidence, LEARNER_LAYER_SLOW)

    if not day_ahead_on:
        day_ahead_start = None
    if not slow_on:
        slow_start = None
    if day_ahead_start is not None:
        day_ahead_streak = 0
        evidence = without_loss_evidence(evidence, LEARNER_LAYER_DAY_AHEAD)
    if slow_start is not None:
        # Removing Slow also changes the Day-ahead reference curve.
        evidence = {}
        day_ahead_streak = slow_streak = 0
    return DriftDecision(
        daily, evidence, day_ahead_streak, slow_streak, day_ahead_start, slow_start
    )
