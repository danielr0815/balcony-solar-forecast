"""Plan the persisted learner transition without mutating HA or the store."""

from dataclasses import dataclass, replace

from ..const import (
    ISSUE_FAST_LEARNER_DISABLED,
    ISSUE_SLOW_LEARNER_DISABLED,
    LEARNER_LAYER_DAY_AHEAD,
)
from .drift import without_loss_evidence
from .types import DriftState, LearnerConfig


@dataclass(frozen=True, slots=True)
class LearnerTransition:
    drift: DriftState
    cleared_issues: tuple[str, ...]
    reseed_bias: bool
    reset_quantiles: bool
    persist_drift: bool


def plan_transition(config: LearnerConfig, drift: DriftState) -> LearnerTransition:
    """Only explicit OFF → ON clears a repair. Unknown legacy options seed memory."""
    issues: list[str] = []
    changed = False

    day_ahead_reenabled = (
        config.day_ahead_enabled
        and drift.day_ahead_option_seen is False
    )
    slow_reenabled = (
        config.slow_enabled and drift.slow_option_seen is False
    )
    slow_basis_changed = (
        drift.slow_option_seen is not None
        and drift.slow_option_seen != config.slow_enabled
    )
    day_ahead_basis_changed = (
        drift.day_ahead_option_seen is not None
        and drift.day_ahead_option_seen
        != config.day_ahead_enabled
    )
    fast_basis_changed = (
        drift.fast_option_seen is not None
        and drift.fast_option_seen != config.fast_enabled
    )
    if day_ahead_reenabled and (
        drift.day_ahead_disabled or drift.fast_disabled
    ):
        drift = replace(
            drift,
            day_ahead_disabled=False,
            day_ahead_loss_streak=0,
            fast_disabled=False,
            fast_loss_streak=0,
        )
        issues.append(ISSUE_FAST_LEARNER_DISABLED)
        changed = True
    if slow_reenabled and drift.slow_disabled:
        drift = replace(drift, slow_disabled=False, slow_loss_streak=0)
        issues.append(ISSUE_SLOW_LEARNER_DISABLED)
        changed = True

    if (
        drift.fast_option_seen != config.fast_enabled
        or drift.slow_option_seen != config.slow_enabled
        or drift.day_ahead_option_seen
        != config.day_ahead_enabled
    ):
        drift = replace(
            drift,
            fast_option_seen=config.fast_enabled,
            slow_option_seen=config.slow_enabled,
            day_ahead_option_seen=config.day_ahead_enabled,
        )
        changed = True

    if slow_basis_changed:
        # A new Slow basis invalidates both attribution legs: Slow is now a
        # different challenger and Day-ahead is evaluated on a different
        # reference curve. Never let an old six-day streak condemn the new
        # stack on its first sample.
        drift = replace(
            drift,
            slow_loss_streak=0,
            day_ahead_loss_streak=0,
            fast_loss_streak=0,
            loss_evidence={},
        )
        changed = True
    elif day_ahead_basis_changed:
        drift = replace(
            drift,
            day_ahead_loss_streak=0,
            fast_loss_streak=0,
            loss_evidence=without_loss_evidence(drift.loss_evidence, LEARNER_LAYER_DAY_AHEAD),
        )
        changed = True

    return LearnerTransition(
        drift=drift,
        cleared_issues=tuple(issues),
        reseed_bias=slow_basis_changed,
        reset_quantiles=slow_basis_changed or day_ahead_basis_changed or fast_basis_changed,
        persist_drift=changed,
    )
