"""Recover local forecast state section by section, preserving the stored key order."""

from __future__ import annotations

from typing import Any

from ._glue_util import _effective_issue_time, daily_dc_wh
from ._store_provenance import _coerce_bootstrap_provenance
from .const import (
    CLASSIFIER_VERSION,
    DROPOUT_REASONS,
    HOURLY_ACTUALS_RING_DAYS,
    LEARNER_SNAPSHOT_RING,
    STORAGE_DATA_VERSION_V3,
    STORE_KEY_ACTUALS_LOG,
    STORE_KEY_BIAS_STATE,
    STORE_KEY_COMPARISON_RING,
    STORE_KEY_CONFIG_FINGERPRINT,
    STORE_KEY_CURVE_AUDIT,
    STORE_KEY_DRIFT_STATE,
    STORE_KEY_HOURLY_ACTUALS,
    STORE_KEY_INVERTER_CAL_STATE,
    STORE_KEY_ISSUED_LOG,
    STORE_KEY_LAST_PAYLOAD,
    STORE_KEY_LEARNER_SNAPSHOTS,
    STORE_KEY_LEARNING_HEALTH,
    STORE_KEY_QUANTILE_STATE,
    STORE_KEY_SCOREBOARD_STATE,
    STORE_KEY_SHADEMAP_STATE,
    STORE_KEY_TRAINED_DAYS,
    TRAINED_DAYS_RING,
)
from .core.types import (
    BiasState,
    DriftState,
    InverterCalState,
    IssuedSnapshot,
    LearnerSnapshot,
    QuantileState,
    ScoreboardState,
    ShademapState,
    _finite_json_float,
    _safe_int,
)

_BOOTSTRAP_PROVENANCE = "bootstrap_provenance"
_LAST_ROUTINE_WRITE = "last_routine_write"
_INVERTER_TRAINED_DAYS = "inverter_cal_trained_days"
_UNVERIFIED_INVERTER_CAL = "inverter_cal_unverified_legacy"
_VERIFIED_ACTUALS = "verified_five_minute_actuals"
_VERIFIED_LOCAL_EDGES = "verified_local_day_edges"
_ACTUALS_CONTEXT = "verified_actuals_context"
_DC_REVIEW_LATE = "dc_review_late"
_DC_REVIEWS = "dc_reviews"
_LATE_ISSUED = "confirmed_late_issued"
_CONFIG_FINGERPRINT_CHANGED = "config_fingerprint_changed"
_CLASSIFIER = "classifier_version"
_CLASSIFIER_BACKUP = "classifier_backup"
# Separate from the rolling undo list. The former learner state must not
# age out or re-enter the active classifier through an ordinary rollback.
_CLASSIFIER_SECTIONS = (
    STORE_KEY_CONFIG_FINGERPRINT, STORE_KEY_BIAS_STATE, STORE_KEY_SHADEMAP_STATE,
    STORE_KEY_QUANTILE_STATE, STORE_KEY_DRIFT_STATE, STORE_KEY_LEARNER_SNAPSHOTS,
    STORE_KEY_TRAINED_DAYS, STORE_KEY_INVERTER_CAL_STATE, _INVERTER_TRAINED_DAYS,
    _BOOTSTRAP_PROVENANCE,
)

# Ring sizes (SPEC §16.2: 90-day error buffer + as-issued log).
_ISSUED_RING_DAYS = 90
_ACTUALS_RING_DAYS = 90

_SCHEMA_KEY = "schema_version"

# The current inner schema this build writes. The const contract pins v3 as the
# scoreboard/quantile-bearing schema; v2 (learner-bearing) and the legacy v1
# value are handled separately in _store_migration.
_CURRENT_SCHEMA = STORAGE_DATA_VERSION_V3


def _empty_learning_health() -> dict[str, Any]:
    """Neutral learning-health section (0.23.1): nothing discarded or accepted.

    Deliberately NOT a ``core/types`` dataclass: it is bookkeeping about the
    nightly IO, not a learner state, it never rides the rollback ring and it
    never feeds the physics — a plain validated dict keeps the additive
    v3 extension to one coercer and one getter/setter pair.
    """
    return {
        "discard_streak": 0,
        "last_discard_reason": None,
        "last_discard_modules": [],
        "last_discard_day": None,
        "last_accepted_day": None,
        # η plausibility watchdog (SPEC §10): consecutive days whose nightly
        # MEDIAN raw AC/DC ratio sat outside the plausible inverter band, plus
        # the last evidence. Same persisted-streak contract as the discard
        # streak; added additively (old stores default to neutral).
        "eta_oob_streak": 0,
        "eta_oob_last_day": None,
        "eta_oob_last_median": None,
        "eta_last_checked_day": None,
    }


def _coerce_learning_health(raw: Any) -> dict[str, Any]:
    """Validate-and-clamp the learning-health section (never raises).

    A store written before 0.23.1 has no such key, so ``raw`` is ``None`` and
    the neutral section is injected — every other section stays byte-faithful
    (the same additive contract as ``inverter_cal_state`` /
    ``config_fingerprint``). A corrupt section degrades to neutral rather than
    crashing setup (SPEC §16.4).
    """
    out = _empty_learning_health()
    if not isinstance(raw, dict):
        return out
    out["discard_streak"] = max(0, _safe_int(raw.get("discard_streak"), 0))
    reason = raw.get("last_discard_reason")
    out["last_discard_reason"] = reason if reason in DROPOUT_REASONS else None
    modules = raw.get("last_discard_modules")
    if isinstance(modules, list):
        out["last_discard_modules"] = [m for m in modules if isinstance(m, str)]
    for key in ("last_discard_day", "last_accepted_day", "eta_last_checked_day"):
        value = raw.get(key)
        out[key] = value if isinstance(value, str) else None
    out["eta_oob_streak"] = max(0, _safe_int(raw.get("eta_oob_streak"), 0))
    last_day = raw.get("eta_oob_last_day")
    out["eta_oob_last_day"] = last_day if isinstance(last_day, str) else None
    out["eta_oob_last_median"] = _finite_json_float(raw.get("eta_oob_last_median"))
    for key in ("eta_source", "eta_source_changed_day"):
        value = raw.get(key)
        if isinstance(value, str) and value:
            out[key] = value
    return out


def _empty_curve_audit() -> dict[str, Any]:
    """Neutral curve-audit section (SPEC §14.4): nothing revised, no day seen.

    Same plain-validated-dict rationale as ``_empty_learning_health``: this is
    publication bookkeeping, not a learner state — it never feeds the physics.
    """
    return {
        "day": None,
        "revisions_today": {"d0": 0, "d1": 0, "d2": 0},
        "revisions_yesterday": {"d0": 0, "d1": 0, "d2": 0},
        "last_revision": None,
    }


def _coerce_revision_counts(raw: Any) -> dict[str, int]:
    """Validate the {d0,d1,d2} revision counters (never raises)."""
    out = {"d0": 0, "d1": 0, "d2": 0}
    if isinstance(raw, dict):
        for key in out:
            out[key] = max(0, _safe_int(raw.get(key), 0))
    return out


def _coerce_last_revision(raw: Any) -> dict[str, Any] | None:
    """Validate the last-revision provenance record (never raises)."""
    if not isinstance(raw, dict):
        return None

    at = raw.get("at")
    date = raw.get("date")
    offset = raw.get("day_offset")
    return {
        "at": at if isinstance(at, str) else None,
        "date": date if isinstance(date, str) else None,
        "day_offset": (
            offset
            if isinstance(offset, int) and not isinstance(offset, bool)
            and offset in (0, 1, 2)
            else None
        ),
        "old_kwh": _finite_json_float(raw.get("old_kwh")),
        "new_kwh": _finite_json_float(raw.get("new_kwh")),
        # Strict bool: a truthy junk string must not masquerade as provenance.
        "payload_refreshed": (
            raw.get("payload_refreshed")
            if isinstance(raw.get("payload_refreshed"), bool)
            else False
        ),
    }


def _coerce_curve_audit(raw: Any) -> dict[str, Any]:
    """Validate-and-clamp the curve-audit section (never raises).

    Additive contract identical to ``_coerce_learning_health``: a store
    predating the key reads back neutral, a corrupt one degrades instead of
    crashing setup (SPEC §16.4).
    """
    out = _empty_curve_audit()
    if not isinstance(raw, dict):
        return out
    day = raw.get("day")
    out["day"] = day if isinstance(day, str) else None
    out["revisions_today"] = _coerce_revision_counts(raw.get("revisions_today"))
    out["revisions_yesterday"] = _coerce_revision_counts(
        raw.get("revisions_yesterday")
    )
    out["last_revision"] = _coerce_last_revision(raw.get("last_revision"))
    return out


def _empty_state() -> dict[str, Any]:
    """A well-formed, empty inner state at the CURRENT (v3) schema.

    v1 rings + v2 learner sections + v3 scoreboard/quantile sections, all at
    neutral defaults.
    """
    return {
        _SCHEMA_KEY: _CURRENT_SCHEMA,
        # --- v1 rings (carried through migration unchanged) ---
        STORE_KEY_LAST_PAYLOAD: None,  # {"fetched_at": iso, "payload": {...}}
        STORE_KEY_ISSUED_LOG: {},  # {iso_date: snapshot (v1 or v2 dict)}
        STORE_KEY_ACTUALS_LOG: {},  # {iso_date: {module: wh}}
        STORE_KEY_HOURLY_ACTUALS: {},  # {iso_date: {channel: {iso_hour: wh}}} (short ring)
        # --- v2 learner sections (neutral) ---
        STORE_KEY_BIAS_STATE: BiasState().to_dict(),
        STORE_KEY_SHADEMAP_STATE: ShademapState().to_dict(),
        STORE_KEY_DRIFT_STATE: DriftState().to_dict(),
        STORE_KEY_LEARNER_SNAPSHOTS: [],  # list[LearnerSnapshot dict], newest last
        STORE_KEY_TRAINED_DAYS: [],  # sorted list[iso_date] (training idempotence)
        # Inverter DC->AC efficiency site calibration (AC-side Phase 3). Added
        # ADDITIVELY within the v3 schema (no version bump): the shared load path
        # default-reads a store lacking this key to the neutral state, so every
        # existing v2/v3 store stays byte-faithful.
        _INVERTER_TRAINED_DAYS: [],
        STORE_KEY_INVERTER_CAL_STATE: InverterCalState().to_dict(),  # learned eta_inv
        # Config fingerprint the day-ahead bias cells were learned against (A4).
        # None on a fresh / pre-fingerprint store: the first reconcile just
        # records the live fingerprint (no re-seed) so an existing install is not
        # punished by the feature's introduction.
        STORE_KEY_CONFIG_FINGERPRINT: None,
        # Nightly whole-day-discard streak + its cause (0.23.1). Neutral on a
        # fresh / pre-feature store: nothing discarded, nothing accepted yet.
        STORE_KEY_LEARNING_HEALTH: _empty_learning_health(),
        # Headline-revision audit (SPEC §14.4): additive, neutral on a fresh /
        # pre-feature store — nothing published, nothing revised yet.
        STORE_KEY_CURVE_AUDIT: _empty_curve_audit(),
        # --- v3 scoreboard + quantile sections (neutral / empty) ---
        STORE_KEY_QUANTILE_STATE: QuantileState().to_dict(),  # {bin_key: [relerr,...]}
        STORE_KEY_SCOREBOARD_STATE: ScoreboardState().to_dict(),  # {iso_date: DayScore}
        STORE_KEY_COMPARISON_RING: {},  # {iso_date: {comparison_name: daily_kwh}}
    }


def _trim_ring(ring: dict[str, Any], keep: int) -> dict[str, Any]:
    """Keep the ``keep`` most recent ISO-date-keyed entries (lexicographic
    order == chronological for ISO dates). Mutates and returns ``ring``."""
    if len(ring) <= keep:
        return ring
    for stale in sorted(ring)[:-keep]:
        ring.pop(stale, None)
    return ring


def _coerce_last_payload(last: Any) -> dict[str, Any] | None:
    """Return a well-formed last-good payload wrapper or None."""
    if (
        isinstance(last, dict)
        and isinstance(last.get("payload"), dict)
        and isinstance(last.get("fetched_at"), str)
    ):
        result = {"fetched_at": last["fetched_at"], "payload": last["payload"]}
        if isinstance(request_key := last.get("request_key"), dict):
            result["request_key"] = request_key
        return result
    return None


def _coerce_issued_ring(raw: Any) -> dict[str, Any]:
    """Keep string-keyed issued entries whose value is a dict (v1 or v2)."""
    if not isinstance(raw, dict):
        return {}
    return _trim_ring(
        {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)},
        _ISSUED_RING_DAYS,
    )


def _coerce_actuals_ring(raw: Any) -> dict[str, Any]:
    """Reject the entire DC day if even one channel would corrupt its total."""
    if not isinstance(raw, dict):
        return {}
    return _trim_ring(
        {
            k: v
            for k, v in raw.items()
            if isinstance(k, str) and isinstance(v, dict)
            and daily_dc_wh(v) is not None
        },
        _ACTUALS_RING_DAYS,
    )


def _coerce_hourly_actuals(raw: Any) -> dict[str, Any]:
    """Keep well-formed hourly-actuals entries ``{date: {channel: {hour: wh}}}``.

    Trimmed to the short HOURLY_ACTUALS_RING_DAYS window (this ring is far
    heavier than the daily rings — per-hour, per-channel — so it must stay
    small, SPEC §16.3 eMMC budget).
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for day, channels in raw.items():
        if not isinstance(day, str) or not isinstance(channels, dict):
            continue
        chan_out: dict[str, dict[str, float]] = {}
        for chan, hours in channels.items():
            if not isinstance(chan, str) or not isinstance(hours, dict):
                continue
            hour_out = {
                hk: number
                for hk, wh in hours.items()
                if isinstance(hk, str) and (number := _finite_json_float(wh)) is not None
            }
            if hour_out:
                chan_out[chan] = hour_out
        if chan_out:
            out[day] = chan_out
    return _trim_ring(out, HOURLY_ACTUALS_RING_DAYS)


def _retain_shademap_clip_hours(
    raw: object, hourly: dict[str, dict[str, float]],
) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    out = {}
    for channel, hours in raw.items():
        if isinstance(channel, str) and channel in hourly and isinstance(hours, list):
            retained = sorted({h for h in hours if isinstance(h, str) and h in hourly[channel]})
            if retained:
                out[channel] = retained
    return out


def _merge_shademap_clip_hours(
    previous: dict[str, list[str]], new: dict[str, list[str]],
) -> dict[str, list[str]]:
    return {
        channel: sorted(set(previous.get(channel, ())) | set(new.get(channel, ())))
        for channel in previous.keys() | new.keys()
    }


def _coerce_snapshots(raw: Any) -> list[dict[str, Any]]:
    """Validate the rollback ring: a list of well-formed LearnerSnapshot dicts.

    Each element round-trips through ``LearnerSnapshot.from_dict`` (which
    clamps its nested bias/shademap), so a corrupt element degrades to a
    neutral snapshot rather than poisoning the ring. Trimmed to the ring size.
    """
    if not isinstance(raw, list):
        return []
    snaps = []
    for entry in raw[-LEARNER_SNAPSHOT_RING:]:
        snapshot = LearnerSnapshot.from_dict(entry).to_dict()
        if provenance := _coerce_bootstrap_provenance(snapshot.pop(_BOOTSTRAP_PROVENANCE, None)):
            snapshot[_BOOTSTRAP_PROVENANCE] = provenance
        snaps.append(snapshot)
    return snaps


def _validate_learner_sections(
    raw: dict[str, Any], state: dict[str, Any]
) -> None:
    """Copy the v1 rings + v2 learner sections from ``raw`` into ``state``.

    Shared by the v2->v3 migration and the v3 in-place validation: every section
    round-trips through its clamping dataclass so a corrupt section collapses to
    a neutral state instead of crashing (SPEC §16.4), and a WELL-FORMED section is
    preserved byte-faithful (the round-trip is the identity on clean data —
    exactly what the CRITICAL v2->v3 invariant requires for the live 851-bin
    shademap / 12-cell bias / drift / rollback / trained_days).
    """
    _validate_issued_history(raw, state)
    _validate_actuals(raw, state)
    _validate_learning_history(raw, state)
    _validate_inverter(raw, state)
    _validate_classifier(raw, state)
    # Learning health (0.23.1): same additive contract — a store predating the
    # key reads back the neutral section, a populated one round-trips unchanged.
    state[STORE_KEY_LEARNING_HEALTH] = _coerce_learning_health(
        raw.get(STORE_KEY_LEARNING_HEALTH)
    )
    # Curve audit (SPEC §14.4): ditto — neutral when absent, round-trips clean.
    state[STORE_KEY_CURVE_AUDIT] = _coerce_curve_audit(
        raw.get(STORE_KEY_CURVE_AUDIT)
    )


def _validate_issued_history(raw: dict[str, Any], state: dict[str, Any]) -> None:
    state[STORE_KEY_LAST_PAYLOAD] = _coerce_last_payload(
        raw.get(STORE_KEY_LAST_PAYLOAD)
    )
    state[STORE_KEY_ISSUED_LOG] = _coerce_issued_ring(raw.get(STORE_KEY_ISSUED_LOG))
    reviews = raw.get(_DC_REVIEWS)
    if isinstance(reviews, dict) and reviews:
        state[_DC_REVIEWS] = _trim_ring({
            day: row for day, row in reviews.items()
            if day in state[STORE_KEY_ISSUED_LOG] and isinstance(row, dict)
        }, HOURLY_ACTUALS_RING_DAYS)
    review_late = raw.get(_DC_REVIEW_LATE)
    if isinstance(review_late, dict) and review_late:
        state[_DC_REVIEW_LATE] = {
            day: stamp for day, stamp in review_late.items()
            if isinstance(stamp, str) and day in state[STORE_KEY_ISSUED_LOG]
            and state[STORE_KEY_ISSUED_LOG][day].get("issued_at") == stamp
        }
    late = raw.get(_LATE_ISSUED)
    if isinstance(late, dict):
        retained_late = {day: stamp for day, stamp in late.items()
                         if day in state[STORE_KEY_ISSUED_LOG] and isinstance(stamp, str)}
        if retained_late:
            state[_LATE_ISSUED] = retained_late


def _validate_actuals(raw: dict[str, Any], state: dict[str, Any]) -> None:
    state[STORE_KEY_ACTUALS_LOG] = _coerce_actuals_ring(
        raw.get(STORE_KEY_ACTUALS_LOG)
    )
    state[STORE_KEY_HOURLY_ACTUALS] = _coerce_hourly_actuals(
        raw.get(STORE_KEY_HOURLY_ACTUALS)
    )
    verified = raw.get(_VERIFIED_ACTUALS)
    if not isinstance(verified, list):
        return
    dates = sorted(
        {day for day in verified if isinstance(day, str)
         and day in state[STORE_KEY_ACTUALS_LOG] and day in state[STORE_KEY_HOURLY_ACTUALS]}
    )
    if not dates:
        return
    state[_VERIFIED_ACTUALS] = dates
    local_edges = raw.get(_VERIFIED_LOCAL_EDGES)
    if isinstance(local_edges, list):
        state[_VERIFIED_LOCAL_EDGES] = sorted({day for day in local_edges if isinstance(day, str) and day in dates})
    context = raw.get(_ACTUALS_CONTEXT)
    if not isinstance(context, dict):
        return
    retained = {}
    for day in dates:
        evidence = context.get(day)
        if not isinstance(evidence, dict):
            continue
        entry = _actuals_evidence(
            evidence, state[STORE_KEY_ACTUALS_LOG][day], state[STORE_KEY_HOURLY_ACTUALS][day],
        )
        if entry:
            retained[day] = entry
    if retained:
        state[_ACTUALS_CONTEXT] = retained


def _actuals_evidence(
    evidence: dict, daily: dict, hourly: dict,
) -> dict[str, object]:
    bindings = evidence.get("bindings")
    first = evidence.get("first_edge_production")
    entry: dict[str, object] = {}
    if evidence.get("review_unverified") is True:
        entry["review_unverified"] = True
    # A lost module can leave a perfectly numeric partial sum.
    # Preserve legacy days without bindings unless retained
    # hourly channels themselves prove the omission.
    if (evidence.get("power_verified") is True
            and hourly.keys() <= daily.keys()
            and (not isinstance(bindings, dict) or bindings.keys() <= daily.keys())):
        entry["power_verified"] = True
    if (isinstance(bindings, dict) and bindings.keys() == daily.keys()
            and all(isinstance(value, str) and value for value in bindings.values())):
        entry["bindings"] = dict(bindings)
    if isinstance(first, str):
        entry["first_edge_production"] = first
    clipped = _retain_shademap_clip_hours(
        evidence.get("shademap_clip_hours"), hourly,
    )
    if clipped:
        entry["shademap_clip_hours"] = clipped
    return entry


def _validate_learning_history(raw: dict[str, Any], state: dict[str, Any]) -> None:
    state[STORE_KEY_BIAS_STATE] = BiasState.from_dict(
        raw.get(STORE_KEY_BIAS_STATE, {})
    ).to_dict()
    state[STORE_KEY_SHADEMAP_STATE] = ShademapState.from_dict(
        raw.get(STORE_KEY_SHADEMAP_STATE, {})
    ).to_dict()
    state[STORE_KEY_DRIFT_STATE] = DriftState.from_dict(
        raw.get(STORE_KEY_DRIFT_STATE, {})
    ).to_dict()
    if provenance := _coerce_bootstrap_provenance(raw.get(_BOOTSTRAP_PROVENANCE)):
        state[_BOOTSTRAP_PROVENANCE] = provenance
    last_write = _finite_json_float(raw.get(_LAST_ROUTINE_WRITE))
    if last_write is not None and last_write > 0:
        state[_LAST_ROUTINE_WRITE] = last_write
    state[STORE_KEY_LEARNER_SNAPSHOTS] = _coerce_snapshots(
        raw.get(STORE_KEY_LEARNER_SNAPSHOTS)
    )
    trained = raw.get(STORE_KEY_TRAINED_DAYS)
    state[STORE_KEY_TRAINED_DAYS] = sorted(
        {d for d in trained if isinstance(d, str)}
    )[-TRAINED_DAYS_RING:] if isinstance(trained, list) else []


def _validate_inverter(raw: dict[str, Any], state: dict[str, Any]) -> None:
    state[_INVERTER_TRAINED_DAYS] = _coerce_inverter_dates(raw.get(_INVERTER_TRAINED_DAYS))
    unverified = raw.get(_UNVERIFIED_INVERTER_CAL)
    if isinstance(unverified, dict):
        legacy = InverterCalState.from_dict(unverified.get("state", {}))
        if legacy.source is None and legacy.n > 0:
            state[_UNVERIFIED_INVERTER_CAL] = {
                "state": legacy.to_dict(),
                "trained_dates": _coerce_inverter_dates(unverified.get("trained_dates")),
            }
    # Inverter-efficiency calibration (AC-side Phase 3), carried through the SAME
    # clamping round-trip: a store that PREDATES this key (any v2, or a v3 written
    # before Phase 3) has no entry, so ``from_dict({})`` yields the neutral state
    # and every OTHER section is untouched (byte-faithful). A populated key
    # round-trips identically on clean data.
    state[STORE_KEY_INVERTER_CAL_STATE] = InverterCalState.from_dict(
        raw.get(STORE_KEY_INVERTER_CAL_STATE, {})
    ).to_dict()


def _validate_classifier(raw: dict[str, Any], state: dict[str, Any]) -> None:
    # Config fingerprint (A4): a plain string or None, carried through faithfully
    # (a v2 store or a pre-fingerprint v3 store has no entry -> stays None, which
    # the coordinator treats as "first start, just record").
    raw_fp = raw.get(STORE_KEY_CONFIG_FINGERPRINT)
    state[STORE_KEY_CONFIG_FINGERPRINT] = raw_fp if isinstance(raw_fp, str) else None
    version = raw.get(_CLASSIFIER)
    if type(version) is int and 0 < version <= CLASSIFIER_VERSION:
        state[_CLASSIFIER] = version
    backup = raw.get(_CLASSIFIER_BACKUP)
    if isinstance(backup, dict) and isinstance(backup.get(STORE_KEY_BIAS_STATE), dict):
        # The backup is opaque historical evidence. Never convert or activate it.
        state[_CLASSIFIER_BACKUP] = {
            key: backup[key] for key in (*_CLASSIFIER_SECTIONS, _CLASSIFIER, "taken_at") if key in backup
        }
    if raw.get(_CONFIG_FINGERPRINT_CHANGED) is True:
        state[_CONFIG_FINGERPRINT_CHANGED] = True


def _coerce_inverter_dates(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return sorted({day for day in raw if isinstance(day, str)})[-TRAINED_DAYS_RING:]


def _coerce_comparison_ring(raw: Any) -> dict[str, Any]:
    """Validate the comparison ring: {iso_date: {comparison_name: daily_kwh}}.

    LEGACY LOAD TOLERANCE ONLY: the external-comparison machinery (and with it
    every writer of this ring) was removed after v0.24 — the key survives in
    the store schema so an existing v3 store keeps loading byte-faithful
    (SPEC §16.1), but nothing reads or writes it anymore.

    Keeps string-date-keyed entries whose value is a dict of
    {str name: finite number}; trimmed to the issued/actuals ring window so it
    stays bounded alongside the daily rings. Never raises.
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, float]] = {}
    for day, cmps in raw.items():
        if not isinstance(day, str) or not isinstance(cmps, dict):
            continue
        row = {
            name: number
            for name, value in cmps.items()
            if isinstance(name, str) and (number := _finite_json_float(value)) is not None
        }
        out[day] = row
    return _trim_ring(out, _ACTUALS_RING_DAYS)


def _validate_v3(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate + clamp a v3 blob into a well-formed state (never raises)."""
    state = _empty_state()
    _validate_learner_sections(raw, state)
    state[STORE_KEY_QUANTILE_STATE] = QuantileState.from_dict(
        raw.get(STORE_KEY_QUANTILE_STATE, {})
    ).to_dict()
    from .core import lead_archive

    if leads := lead_archive.restore(raw.get(lead_archive.KEY)):
        state[lead_archive.KEY] = leads
    scores = ScoreboardState.from_dict(raw.get(STORE_KEY_SCOREBOARD_STATE, {}))
    # Older stores can carry a veto alongside a score from a paused ring.
    # Withdraw it while the archived version can still establish the match.
    for day, stamp in state.get(_LATE_ISSUED, {}).items():
        if day not in scores.days and day not in scores.ac_days:
            continue
        issue = IssuedSnapshot.from_dict(state[STORE_KEY_ISSUED_LOG][day])
        effective = _effective_issue_time(issue)
        if effective is not None and effective.isoformat() == stamp:
            scores.days.pop(day, None)
            scores.ac_days.pop(day, None)
    state[STORE_KEY_SCOREBOARD_STATE] = scores.to_dict()
    state[STORE_KEY_COMPARISON_RING] = _coerce_comparison_ring(
        raw.get(STORE_KEY_COMPARISON_RING)
    )
    return state
