"""Versioned persistent store for Balcony Solar Forecast.

Owner: store. One HA ``Store`` per config entry holds (SPEC §16):

  * the last-good Open-Meteo payload + its fetch timestamp (survives a
    restart so the degradation ladder starts from a warm cache);
  * a forecast-as-issued ring — one snapshot per calendar day. v1 entries
    carried only ``hourly_wh`` / ``daily_kwh`` / ``status``; v2 (this schema)
    stores BOTH the raw-physics and the corrected hourly curves plus the
    per-plane modeled beam/diffuse/ghi/kc components the SLOW learner needs
    to train from hourly long-term statistics (SPEC §16.2, operator decision
    2026-07-06);
  * a daily actuals ring — measured DC energy per module per day (read from
    recorder statistics by the nightly job);
  * the LEARNER state (schema v2, additive): the day-ahead RLS ``BiasState``
    (the intraday scalar is NEVER persisted — SPEC §9.4), the ``ShademapState``,
    the ``DriftState`` (rolling MAE + loss streaks + auto-disable flags) and a
    small ring of ``LearnerSnapshot`` rollback points.

**Migration.** The inner schema bumps v1 -> v2 -> v3; the outer HA ``Store``
envelope (``STORAGE_VERSION``) stays 1. A live v1 install MUST survive an upgrade
losslessly: the three v1 rings are carried through untouched and the four learner
sections are injected at their neutral defaults (empty bias / shademap / drift,
no snapshots). This is additive — nothing is dropped.

v2 -> v3 is ADDITIVE (SPEC §16.1, v0.4). Every v2 key is carried through
BYTE-FAITHFUL and three new v3 sections are default-injected empty:
  * STORE_KEY_QUANTILE_STATE   -> QuantileState().to_dict()  (empty relerr ring)
  * STORE_KEY_SCOREBOARD_STATE -> ScoreboardState().to_dict() (empty day ring)
  * STORE_KEY_COMPARISON_RING  -> {}  ({iso_date: {comparison_name: daily_kwh}})

CRITICAL INVARIANT (SPEC §16.1): a live install has a POPULATED v2 store on
disk —
shademap 7 channels / 851 bins, day-ahead 12 cells, drift + rollback +
trained_days. A v2 -> v3 migration that drops or RESETS any of that learner
state is a CRITICAL failure. The migration is inner-schema only (the
STORAGE_VERSION envelope stays pinned at 1); it MUST default-inject the three new
sections and keep EVERYTHING else byte-faithful.

The EXACT v3 inner-schema layout (superset of v2 — every key below is required
in a well-formed v3 state; the first block is v1, the second v2, the third the
v0.4 additions):

    {
      "schema_version": 3,                       # _SCHEMA_KEY == STORAGE_DATA_VERSION_V3
      # --- v1 rings (carried through EVERY migration untouched) ---
      "last_payload":        {"fetched_at": iso, "payload": {...}, "request_key"?: {...}} | None,
      "forecast_issued_log": {iso_date: snapshot(v1|v2 dict)},      # 90-day ring
      "daily_actuals_log":   {iso_date: {module: wh}},              # 90-day ring
      # --- v2 learner sections (carried through v2->v3 BYTE-FAITHFUL) ---
      "hourly_actuals_log":  {iso_date: {channel: {iso_hour: wh}}}, # short ring
      "bias_state":          BiasState.to_dict(),                   # day-ahead RLS
      "shademap_state":      ShademapState.to_dict(),               # 7 ch / 851 bins live
      "drift_state":         DriftState.to_dict(),                  # MAE + streaks + flags
      "learner_snapshots":   [LearnerSnapshot.to_dict(), ...],      # rollback ring
      "trained_days":        [iso_date, ...],                       # idempotence markers
      # --- v3 additions (default-injected empty on v2->v3 migration) ---
      "quantile_state":      QuantileState.to_dict(),               # {bin_key: [relerr,...]}
      "scoreboard_state":    ScoreboardState.to_dict(),             # {iso_date: DayScore}
      "comparison_ring":     {iso_date: {comparison_name: daily_kwh}},
      # --- AC-side Phase 3 (added ADDITIVELY within v3; no version bump) ---
      "inverter_cal_state":  InverterCalState.to_dict(),            # learned eta_inv (neutral when absent)
      # --- learning health (0.23.1, ADDITIVE within v3; no version bump) ---
      "learning_health":     {"discard_streak": int, ...},          # nightly whole-day-discard streak
    }

**Load is validate-and-clamp** (SPEC §16.4 "Store validate-and-clamp beim
Laden"): a corrupt / wrong-shaped / unknown-version blob NEVER crashes setup.
Every learner section round-trips through its ``from_dict`` (which itself
clamps every factor into its legal band and yields a neutral state on
garbage), so a corrupt learner blob degrades to neutral factors (1.0 / empty
bins), logging a warning rather than raising.

**Routine writes** share a six-hour cadence via ``async_delay_save``.
Nightly checkpoints, learner actions, unload and HA stop can flush separately.

All state here is plain JSON-serialisable dicts; the learner dataclasses live
in ``core/types.py`` and are (de)serialised only at the section boundaries.
The pure state logic (validate / migrate / trim / ingest / clamp) is exposed
as module-level functions so it is testable without a running ``hass``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.json import json_bytes
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from homeassistant.util.json import SerializationError

from .const import (
    BOOTSTRAP_KEY_BIAS,
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SCHEMA,
    BOOTSTRAP_KEY_SHADEMAP,
    BOOTSTRAP_KEY_SITE_SIGNATURE,
    BOOTSTRAP_MAX_BIN_N,
    BOOTSTRAP_MAX_RANGE_DAYS,
    BOOTSTRAP_SCHEMA_VERSION,
    CLASSIFIER_VERSION,
    DAY_AHEAD_BIAS_RESEED_N,
    DROPOUT_REASONS,
    HOURLY_ACTUALS_RING_DAYS,
    LEARNER_SNAPSHOT_RING,
    STORAGE_DATA_VERSION,
    STORAGE_DATA_VERSION_V2,
    STORAGE_DATA_VERSION_V3,
    STORAGE_MIN_SAVE_INTERVAL_SECONDS,
    STORAGE_SAVE_DELAY_SECONDS,
    STORAGE_VERSION,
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
from .core.bootstrap_build import (
    BOOTSTRAP_LEARNERS,
    BOOTSTRAP_TRAINING_PROVENANCE,
    BOOTSTRAP_WEATHER_SOURCES,
)
from .core.types import (
    BiasState,
    DriftState,
    InverterCalState,
    LearnerSnapshot,
    QuantileState,
    ScoreboardState,
    ShademapBin,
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

_LOGGER = logging.getLogger(__name__)

# Ring sizes (SPEC §16.2: 90-day error buffer + as-issued log).
_ISSUED_RING_DAYS = 90
_ACTUALS_RING_DAYS = 90

_SCHEMA_KEY = "schema_version"

# The current inner schema this build writes. The const contract pins v3 as the
# scoreboard/quantile-bearing schema; v2 (learner-bearing) and the legacy v1
# value are retained only for the migration branches below.
_CURRENT_SCHEMA = STORAGE_DATA_VERSION_V3
_SCHEMA_V2 = STORAGE_DATA_VERSION_V2  # == 2 (learner sections)
_LEGACY_SCHEMA = STORAGE_DATA_VERSION  # == 1


# ===========================================================================
# Pure state helpers (no HA; unit-testable without a running hass)
# ===========================================================================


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
    """Keep string-keyed actuals entries whose value is a dict."""
    if not isinstance(raw, dict):
        return {}
    return _trim_ring(
        {
            k: v
            for k, v in raw.items()
            if isinstance(k, str) and isinstance(v, dict)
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


def validate_state(raw: Any) -> dict[str, Any]:
    """Coerce a loaded blob into a well-formed CURRENT-schema (v3) state.

    Never raises (SPEC §16.4). Handles:
      * non-dict / missing-schema blobs -> empty neutral state;
      * a v1 blob -> migrated v1->v2->v3 (rings kept, learner + scoreboard/
        quantile sections injected at neutral defaults);
      * a v2 blob -> migrated v2->v3 ADDITIVELY: EVERY v2 key (rings + all four
        learner sections + hourly actuals + trained_days) carried through
        byte-faithful, the three v3 sections default-injected empty (SPEC §16.1
        CRITICAL: never drop/reset live learner state);
      * a v3 blob -> validated + clamped in place;
      * an unknown (future) schema -> discarded to empty (warned).

    Every learner / scoreboard / quantile section is passed through its dataclass
    ``from_dict`` so a corrupt section yields neutral factors (1.0 / empty bins /
    empty ring) — never a setup crash.
    """
    if not isinstance(raw, dict):
        return _empty_state()

    version = raw.get(_SCHEMA_KEY)

    if version == _LEGACY_SCHEMA:
        # v1 -> v2 (learner sections) -> v3 (scoreboard/quantile sections).
        return _migrate_v2_to_v3(_migrate_v1_to_v2(raw))

    if version == _SCHEMA_V2:
        return _migrate_v2_to_v3(raw)

    if version == _CURRENT_SCHEMA:
        return _validate_v3(raw)

    # Unknown / missing / future schema: discard but never crash setup.
    if version is not None:
        _LOGGER.warning(
            "Discarding forecast store: schema %s not in {%s, %s, %s}; "
            "starting from an empty, well-formed state",
            version,
            _LEGACY_SCHEMA,
            _SCHEMA_V2,
            _CURRENT_SCHEMA,
        )
    return _empty_state()


def _migrate_v1_to_v2(raw: dict[str, Any]) -> dict[str, Any]:
    """Lossless additive migration of a v1 blob to the v2 schema.

    The three v1 rings (last payload, issued log, actuals log) are preserved
    exactly; the four learner sections are injected at their neutral defaults.
    A live v1 install therefore keeps every byte of its warm cache and history
    across the upgrade (SPEC §16.1).
    """
    _LOGGER.info(
        "Migrating forecast store schema %s -> %s (additive; learner state "
        "injected at neutral defaults)",
        _LEGACY_SCHEMA,
        _SCHEMA_V2,
    )
    state = _empty_state()
    state[STORE_KEY_LAST_PAYLOAD] = _coerce_last_payload(
        raw.get(STORE_KEY_LAST_PAYLOAD)
    )
    state[STORE_KEY_ISSUED_LOG] = _coerce_issued_ring(raw.get(STORE_KEY_ISSUED_LOG))
    state[STORE_KEY_ACTUALS_LOG] = _coerce_actuals_ring(
        raw.get(STORE_KEY_ACTUALS_LOG)
    )
    # v1 had no hourly-actuals ring; a freshly-migrated install starts empty.
    state[STORE_KEY_HOURLY_ACTUALS] = {}
    # Learner + v3 sections stay at the neutral defaults already set by
    # _empty_state(): a freshly-migrated v1 install has learned nothing yet.
    # (The schema key is re-stamped to _CURRENT_SCHEMA by the following
    # _migrate_v2_to_v3 pass in validate_state.)
    return state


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
    state[STORE_KEY_ACTUALS_LOG] = _coerce_actuals_ring(
        raw.get(STORE_KEY_ACTUALS_LOG)
    )
    state[STORE_KEY_HOURLY_ACTUALS] = _coerce_hourly_actuals(
        raw.get(STORE_KEY_HOURLY_ACTUALS)
    )
    verified = raw.get(_VERIFIED_ACTUALS)
    if isinstance(verified, list):
        dates = sorted(
            {day for day in verified if isinstance(day, str)
             and day in state[STORE_KEY_ACTUALS_LOG] and day in state[STORE_KEY_HOURLY_ACTUALS]}
        )
        if dates:
            state[_VERIFIED_ACTUALS] = dates
            local_edges = raw.get(_VERIFIED_LOCAL_EDGES)
            if isinstance(local_edges, list):
                state[_VERIFIED_LOCAL_EDGES] = sorted({day for day in local_edges if isinstance(day, str) and day in dates})
            context = raw.get(_ACTUALS_CONTEXT)
            if isinstance(context, dict):
                retained = {}
                for day in dates:
                    evidence = context.get(day)
                    if not isinstance(evidence, dict):
                        continue
                    bindings = evidence.get("bindings")
                    first = evidence.get("first_edge_production")
                    entry: dict[str, object] = {}
                    if evidence.get("review_unverified") is True:
                        entry["review_unverified"] = True
                    if evidence.get("power_verified") is True:
                        entry["power_verified"] = True
                    if (isinstance(bindings, dict) and bindings.keys() == state[STORE_KEY_ACTUALS_LOG][day].keys()
                            and all(isinstance(value, str) and value for value in bindings.values())):
                        entry["bindings"] = dict(bindings)
                    if isinstance(first, str):
                        entry["first_edge_production"] = first
                    clipped = _retain_shademap_clip_hours(
                        evidence.get("shademap_clip_hours"), state[STORE_KEY_HOURLY_ACTUALS][day],
                    )
                    if clipped:
                        entry["shademap_clip_hours"] = clipped
                    if entry:
                        retained[day] = entry
                if retained:
                    state[_ACTUALS_CONTEXT] = retained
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
    # Learning health (0.23.1): same additive contract — a store predating the
    # key reads back the neutral section, a populated one round-trips unchanged.
    state[STORE_KEY_LEARNING_HEALTH] = _coerce_learning_health(
        raw.get(STORE_KEY_LEARNING_HEALTH)
    )
    # Curve audit (SPEC §14.4): ditto — neutral when absent, round-trips clean.
    state[STORE_KEY_CURVE_AUDIT] = _coerce_curve_audit(
        raw.get(STORE_KEY_CURVE_AUDIT)
    )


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


def _migrate_v2_to_v3(raw: dict[str, Any]) -> dict[str, Any]:
    """ADDITIVE v2 -> v3 migration (SPEC §16.1 CRITICAL — never reset learners).

    EVERY v2 key (the three v1 rings + hourly actuals + all four learner
    sections + trained_days) is carried through BYTE-FAITHFUL via
    :func:`_validate_learner_sections` (the clamping round-trip is the identity
    on clean data — the live 851-bin shademap / 12-cell bias / drift / rollback /
    trained_days survive intact). The three v3 sections are default-injected
    empty. Re-stamps the schema key to v3. Never raises.
    """
    _LOGGER.info(
        "Migrating forecast store schema %s -> %s (additive; scoreboard + "
        "quantile sections injected empty; all learner state preserved)",
        _SCHEMA_V2,
        _CURRENT_SCHEMA,
    )
    state = _empty_state()  # already carries empty v3 sections
    _validate_learner_sections(raw, state)
    # v3 sections stay at the empty defaults from _empty_state() (a v2 install
    # has no scoreboard / quantile history yet).
    return state


def _validate_v3(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate + clamp a v3 blob into a well-formed state (never raises)."""
    state = _empty_state()
    _validate_learner_sections(raw, state)
    state[STORE_KEY_QUANTILE_STATE] = QuantileState.from_dict(
        raw.get(STORE_KEY_QUANTILE_STATE, {})
    ).to_dict()
    state[STORE_KEY_SCOREBOARD_STATE] = ScoreboardState.from_dict(
        raw.get(STORE_KEY_SCOREBOARD_STATE, {})
    ).to_dict()
    state[STORE_KEY_COMPARISON_RING] = _coerce_comparison_ring(
        raw.get(STORE_KEY_COMPARISON_RING)
    )
    return state


def _bootstrap_mapping(raw: Any, label: str) -> dict:
    if not isinstance(raw, dict) or any(not isinstance(key, str) or not key for key in raw):
        raise ValueError(f"{label} must be an object with nonempty string keys")
    return raw


def _bootstrap_section(payload: dict, section: str, member: str) -> dict:
    raw = _bootstrap_mapping(payload.get(section), section)
    version = raw.get("version", 1)
    if type(version) is not int or version != 1:
        raise ValueError(f"unsupported {section} version {version!r}")
    return _bootstrap_mapping(raw.get(member), f"{section}.{member}")


def _require_bootstrap_sample(raw: Any, label: str, *fields: str) -> None:
    sample = _bootstrap_mapping(raw, label)
    if type(sample.get("n")) is not int or any(
        _finite_json_float(sample.get(field)) is None for field in fields
    ):
        raise ValueError(f"{label} must contain numeric values for n, {', '.join(fields)}")


def _bootstrap_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _bootstrap_training_days(raw: Any) -> dict[str, list[str]]:
    days = _bootstrap_mapping(raw, "bootstrap training days")
    if len(days) > BOOTSTRAP_MAX_RANGE_DAYS:
        raise ValueError("too many bootstrap training days")
    if any(
        not _bootstrap_date(day)
        or not isinstance(sources, list)
        or not 1 <= len(sources) <= len(BOOTSTRAP_WEATHER_SOURCES)
        or any(not isinstance(source, str) or source not in BOOTSTRAP_WEATHER_SOURCES
               for source in sources)
        for day, sources in days.items()
    ):
        raise ValueError("invalid bootstrap training date or weather source")
    return {day: sorted(set(sources)) for day, sources in days.items()}


def _coerce_bootstrap_provenance(raw: Any) -> dict:
    """Tolerate damaged local provenance without touching learner states."""
    if not isinstance(raw, dict):
        return {}
    clean = {}
    for learner in BOOTSTRAP_LEARNERS:
        entry = raw.get(learner)
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if status not in ("verified", "geometry", "unverified"):
            continue
        try:
            days = _bootstrap_training_days(entry.get("days"))
        except ValueError:
            continue
        clean[learner] = {"status": status, "days": days}
    return clean


def _legacy_forecast_origin_unknown(payload: dict) -> bool:
    """Previous exports report weather in aggregate, without proofs per day."""
    weather = payload.get("weather_provenance")
    if not isinstance(weather, dict):
        return True
    ineligible = BOOTSTRAP_WEATHER_SOURCES - {"as_issued", "unknown"}
    if weather.get("weather_source") in (*ineligible, "mixed"):
        return False
    counts = weather.get("hours_by_weather_source")
    return not isinstance(counts, dict) or not ineligible.intersection(counts)


def _validate_bootstrap_training(
    payload: dict,
    training: dict[str, dict[str, list[str]]],
    shade: ShademapState,
    bias: BiasState,
    quantile: QuantileState | None,
) -> None:
    """Reject inconsistent evidence without changing any learner or snapshot."""
    if training["shademap"] and not any(
        sample.n > 0 for bins in shade.channels.values() for sample in bins.values()
    ):
        raise ValueError("bootstrap shademap training days require learned bins")
    if training["bias"] and not any(cell.n > 0 for cell in bias.cells.values()):
        raise ValueError("bootstrap bias training days require learned cells")
    if training["quantile"]:
        quantile_days = {
            day for ring in quantile.bins.values() for day, _ in ring
        } if quantile is not None else set()
        if training["quantile"].keys() != quantile_days:
            raise ValueError("bootstrap quantile training days do not match the sample dates")

    issued_days = {
        day for learner in ("bias", "quantile")
        for day, sources in training[learner].items()
        if sources == ["as_issued"]
    }
    if any(
        training[learner][day] != ["as_issued"]
        for learner in BOOTSTRAP_LEARNERS
        for day in issued_days.intersection(training[learner])
    ):
        raise ValueError("bootstrap learners disagree on the weather for an as-issued day")

    weather = payload.get("weather_provenance")
    if not isinstance(weather, dict):
        return
    sources_claimed = {
        source for sources in training["shademap"].values() for source in sources
    }
    if issued_days:
        sources_claimed.add("as_issued")
    if not sources_claimed:
        return
    reported = weather.get("weather_source")
    if reported in (*BOOTSTRAP_WEATHER_SOURCES, "none") and sources_claimed != {reported}:
        raise ValueError("bootstrap training sources conflict with the range weather source")
    if "hours_by_weather_source" in weather:
        counts = _bootstrap_mapping(weather["hours_by_weather_source"], "bootstrap weather hour counts")
        if any((_finite_json_float(counts.get(source)) or 0) <= 0 for source in sources_claimed):
            raise ValueError("bootstrap training sources are missing from the range weather hours")


def ingest_bootstrap(
    current_shademap: ShademapState,
    current_bias: BiasState,
    payload: Any,
    *,
    expected_signature: str | None = None,
) -> tuple[ShademapState, BiasState]:
    """Strictly validate the import structure, then clamp its numeric values.

    Local store loading remains tolerant. The import needs explicit bias and
    shademap sections, and validates any optional quantile section before a
    caller can snapshot or replace anything (SPEC §12.5).
    """
    if not isinstance(payload, dict):
        raise ValueError("bootstrap payload is not an object")
    # Python's JSON reader accepts arbitrary integers and lone surrogates.
    # HA cannot persist them. Check the original file, including keys, before
    # either preview or apply can create a rollback point.
    try:
        json_bytes(payload)
    except (TypeError, ValueError):
        raise ValueError("bootstrap data cannot be serialized by Home Assistant") from None
    schema = payload.get(BOOTSTRAP_KEY_SCHEMA)
    if type(schema) is not int or schema != BOOTSTRAP_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported bootstrap schema {schema!r} "
            f"(expected {BOOTSTRAP_SCHEMA_VERSION})"
        )
    if BOOTSTRAP_KEY_SITE_SIGNATURE in payload:
        got_sig = payload[BOOTSTRAP_KEY_SITE_SIGNATURE]
        if not isinstance(got_sig, str) or not got_sig:
            raise ValueError("bootstrap site signature must be a nonempty string")
        if expected_signature is not None and got_sig != expected_signature:
            raise ValueError("bootstrap site signature does not match this site configuration")
    elif expected_signature is not None:
        _LOGGER.warning("Bootstrap has no site signature; site compatibility cannot be verified")

    cells = _bootstrap_section(payload, BOOTSTRAP_KEY_BIAS, "cells")
    for cell in cells.values():
        _require_bootstrap_sample(cell, "bias cell", "theta", "covariance")
    channels = _bootstrap_section(payload, BOOTSTRAP_KEY_SHADEMAP, "channels")
    for bins in channels.values():
        for sample in _bootstrap_mapping(bins, "shademap channel").values():
            _require_bootstrap_sample(sample, "shademap bin", "tau")
            if "opaque_evidence" in sample and not ShademapBin.valid_opaque_evidence(
                sample["opaque_evidence"], sample["n"],
            ):
                raise ValueError("shademap opaque_evidence must contain distinct ISO dates within the bin credit")
    if BOOTSTRAP_KEY_QUANTILE in payload:
        bins = _bootstrap_section(payload, BOOTSTRAP_KEY_QUANTILE, "bins")
        for ring in bins.values():
            if not isinstance(ring, list):
                raise ValueError("quantile bin must contain a list of samples")
            for sample in ring:
                if isinstance(sample, (list, tuple)):
                    if len(sample) != 2 or (sample[0] != "" and not _bootstrap_date(sample[0])):
                        raise ValueError("quantile sample must contain an ISO date and a number")
                    sample = sample[1]
                if _finite_json_float(sample) is None:
                    raise ValueError("quantile sample must contain a finite number")

    shade = ShademapState.from_dict(payload[BOOTSTRAP_KEY_SHADEMAP])
    bias = BiasState.from_dict(payload[BOOTSTRAP_KEY_BIAS])
    return _cap_shademap_credit(shade, BOOTSTRAP_MAX_BIN_N), bias


def _cap_shademap_credit(state: ShademapState, max_n: int) -> ShademapState:
    """Return a copy of ``state`` with every bin's ``n`` capped at ``max_n``.

    Uses the dataclass round-trip so tau stays clamped; only the sample count
    is reduced (never raised). A bin already below the cap is untouched.
    """

    capped: dict[str, dict[str, ShademapBin]] = {}
    for chan, bins in state.channels.items():
        capped[chan] = {
            bk: replace(b, n=min(int(b.n), int(max_n)), opaque_evidence=b.opaque_evidence[:max_n])
            for bk, b in bins.items()
        }
    return ShademapState(channels=capped, version=state.version)


# ===========================================================================
# HA-wired store
# ===========================================================================


@dataclass(frozen=True)
class BootstrapPlan:
    """Validated replacements and the same before/after view for preview and apply."""

    updates: dict[str, tuple[str, dict]]
    provenance: dict
    counts_before: dict[str, dict[str, int]]
    counts_after: dict[str, dict[str, int]]
    date_range: dict[str, str] | None

    def summary(self) -> dict[str, Any]:
        def flat(counts: dict[str, dict[str, int]]) -> dict[str, int]:
            return {
                f"{learner}_{name}": count
                for learner, section in counts.items() for name, count in section.items()
            }

        return {
            **flat(self.counts_after),
            "previous": flat(self.counts_before),
            "date_range": self.date_range,
            "sections": {
                learner: {
                    "action": "replace" if learner in self.updates else "preserve",
                    "before": self.counts_before[learner],
                    "after": self.counts_after[learner],
                }
                for learner in BOOTSTRAP_LEARNERS
            },
            "replaced_learners": list(self.updates),
            "bootstrap_provenance": _coerce_bootstrap_provenance(self.provenance),
        }


def _learner_counts(
    shade: ShademapState, bias: BiasState, quantile: QuantileState,
) -> dict[str, dict[str, int]]:
    return {
        "bias": {"cells": len(bias.cells)},
        "shademap": {
            "channels": len(shade.channels),
            "bins": sum(len(bins) for bins in shade.channels.values()),
            "samples": sum(sample.n for bins in shade.channels.values() for sample in bins.values()),
        },
        "quantile": {
            "bins": len(quantile.bins),
            "samples": sum(len(ring) for ring in quantile.bins.values()),
        },
    }


class _CheckpointWriteError(HomeAssistantError):
    """A forecast store checkpoint could not be confirmed."""


@dataclass
class _CheckpointAttempt:
    data: dict[str, Any]
    deferred: bool
    written: bool = False
    error: SerializationError | WriteError | None = None


class _ForecastStorage(Store[dict[str, Any]]):
    """Keep HA's delayed/final writer and observe its actual write outcome."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, on_write_failure: Callable[[], None],
    ) -> None:
        super().__init__(
            hass, STORAGE_VERSION, f"balcony_solar_forecast.{entry_id}", atomic_writes=True,
        )
        self._on_write_failure = on_write_failure
        self._checkpoint: _CheckpointAttempt | None = None

    async def async_save_checked(self, data: dict[str, Any]) -> bool:
        """Return False when HA queues the write for its final-write event."""
        attempt = _CheckpointAttempt(dict(data), self.hass.state is CoreState.stopping)
        self._checkpoint = attempt
        try:
            await self.async_save(attempt.data)
            if attempt.error is not None or (not attempt.written and not attempt.deferred):
                raise _CheckpointWriteError("Could not write forecast store checkpoint.") from attempt.error
            return attempt.written
        finally:
            if self._checkpoint is attempt and not attempt.deferred:
                self._checkpoint = None

    async def _async_write_data(self, data: dict) -> None:
        # HA consumes this envelope under its write lock and logs these
        # errors one level up. Observe the outcome without changing that path.
        attempt = self._checkpoint
        if attempt is not None and data.get("data") is not attempt.data:
            attempt = None
        try:
            await super()._async_write_data(data)
        except (SerializationError, WriteError) as err:
            if attempt is not None:
                attempt.error = err
            self._on_write_failure()
            raise
        else:
            if attempt is not None:
                attempt.written = True
        finally:
            if attempt is not None and self._checkpoint is attempt:
                self._checkpoint = None


class ForecastStore:
    """Thin, validating wrapper around one HA ``Store`` (schema v2)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        *,
        store: Store[dict[str, Any]] | None = None,
    ) -> None:
        # ``store`` is an injection seam for tests (a fake exposing the four
        # async_* methods); production callers pass only (hass, entry_id).
        self._store: Store[dict[str, Any]] = (
            store if store is not None else _ForecastStorage(hass, entry_id, self._schedule_save)
        )
        self._data: dict[str, Any] = _empty_state()
        self._next_routine_write: float | None = None
        self._dirty = False
        self._changed_since_checkpoint = False
        self._delay_scheduled = False
        self._flush_lock = asyncio.Lock()
        self._closing = False

    # ------------------------------------------------------------------
    # Load / persist
    # ------------------------------------------------------------------

    async def async_load(self) -> None:
        """Load and validate; on any problem, reset to an empty state.

        If loading migrated a v1 blob (or clamped a corrupt v2 one), the
        upgraded/repaired state is scheduled back to disk so the next load is
        already at the current schema.
        """
        raw = await self._store.async_load()
        prior_version = raw.get(_SCHEMA_KEY) if isinstance(raw, dict) else None
        self._data = validate_state(raw)
        if stamp := self._data.get(_LAST_ROUTINE_WRITE):
            elapsed = max(0.0, time.time() - stamp)
            self._next_routine_write = time.monotonic() + max(
                0.0, STORAGE_MIN_SAVE_INTERVAL_SECONDS - elapsed,
            )
        # Persist a migration/repair so the on-disk schema advances. Only when
        # there WAS something on disk that differed from the current schema —
        # a first-ever empty load stays lazy (nothing to write yet).
        if raw is not None and prior_version != _CURRENT_SCHEMA:
            self._schedule_save()

    def _schedule_save(self) -> None:
        """Bundle all routine changes behind a single, fixed deadline."""
        self._dirty = True
        self._changed_since_checkpoint = True
        if self._closing or self._delay_scheduled or self._flush_lock.locked():
            return
        if isinstance(self._store, _ForecastStorage) and self._store.hass.state in (
            CoreState.stopping, CoreState.final_write,
        ):
            return  # Keep HA's queued final checkpoint intact.
        delay: float = STORAGE_SAVE_DELAY_SECONDS
        if self._next_routine_write is not None:
            delay = max(delay, self._next_routine_write - time.monotonic())
        self._delay_scheduled = True
        # HA moves the deadline on repeated registrations. Keep the existing
        # deadline and read all intervening changes when HA serializes the data.
        self._store.async_delay_save(self._routine_snapshot, delay)

    def _routine_snapshot(self) -> dict[str, Any]:
        """Charge the cadence when HA takes the data for a routine write."""
        self._delay_scheduled = False
        self._dirty = False
        self._data[_LAST_ROUTINE_WRITE] = time.time()
        self._next_routine_write = time.monotonic() + STORAGE_MIN_SAVE_INTERVAL_SECONDS
        return self._data

    async def async_close(self, *, failed_setup: bool = False) -> None:
        """A retired writer must never retry over a replacement entry."""
        self._closing = True
        if failed_setup:
            await self.async_flush_pending()
        else:
            await self.async_flush()

    async def async_flush_pending(self) -> None:
        """Join any writer started by this failed setup before a retry/removal."""
        if self._changed_since_checkpoint:
            await self.async_flush()

    async def async_checkpoint(self) -> None:
        """Checkpoint unwritten changes after the nightly sweep."""
        if self._dirty:
            await self.async_flush()

    async def async_flush(self, *, updates: dict[str, Any] | None = None) -> bool:
        """Checkpoint the store and publish optional updates after confirmation."""
        try:
            async with self._flush_lock:
                # Changes arriving while HA is waiting on I/O may queue
                # another routine save, but must not replace this checkpoint.
                self._dirty = False
                self._changed_since_checkpoint = False
                save = asyncio.create_task(self._async_save_confirmed(updates))
                try:
                    cancellation = None
                    while not save.done():
                        try:
                            await asyncio.shield(save)
                        except asyncio.CancelledError as err:
                            # Unload can cancel an already cancelled caller.
                            # Keep the executor joined before releasing the lock.
                            cancellation = err
                    written = save.result()
                    if cancellation is not None:
                        raise cancellation
                    return written
                finally:
                    self._delay_scheduled = False
        finally:
            if self._dirty:
                self._schedule_save()

    async def _async_save_confirmed(self, updates: dict[str, Any] | None) -> bool:
        """Write staged updates while the live store continues to serve the old state."""
        reject_updates = updates is not None and isinstance(self._store, _ForecastStorage) and (
            self._store.hass.state in (CoreState.stopping, CoreState.final_write)
        )
        # HA may queue an ordinary checkpoint for final_write. Never give that
        # queue an import whose caller cannot receive a confirmed result.
        data = {**self._data, **updates} if updates is not None and not reject_updates else self._data
        try:
            if isinstance(self._store, _ForecastStorage):
                written = await self._store.async_save_checked(data)
            else:
                await self._store.async_save(data)
                written = True
        except BaseException:
            self._schedule_save()
            raise
        if not written:
            self._schedule_save()
        if written and updates is not None and not reject_updates:
            # Commit inside the shielded task, even if the caller was cancelled
            # after HA started writing. Preserve concurrent changes to other keys.
            self._data.update(updates)
        return written and not reject_updates

    async def async_remove(self) -> None:
        """Delete the persisted file (entry removal)."""
        await self._store.async_remove()

    # ------------------------------------------------------------------
    # Last-good payload
    # ------------------------------------------------------------------

    def set_last_payload(
        self, payload: dict[str, Any], fetched_at: str, *, request_key: dict | None = None,
    ) -> None:
        """Record the freshest weather and bundle its persistence with other changes."""
        self._data[STORE_KEY_LAST_PAYLOAD] = {
            "fetched_at": fetched_at,
            "payload": payload,
        }
        if request_key is not None:
            self._data[STORE_KEY_LAST_PAYLOAD]["request_key"] = request_key
        self._schedule_save()

    def get_last_payload(self) -> dict[str, Any] | None:
        """Return the weather payload, its fetch time and optional request key."""
        return self._data.get(STORE_KEY_LAST_PAYLOAD)

    # ------------------------------------------------------------------
    # Forecast-as-issued ring (v1 or v2 snapshot dicts)
    # ------------------------------------------------------------------

    def record_issued(self, iso_date: str, snapshot: dict[str, Any]) -> None:
        """Store the forecast published on ``iso_date`` (idempotent per day).

        ``snapshot`` may be a v1 dict (``hourly_wh`` / ``daily_kwh`` / ``status``)
        or an ``IssuedSnapshot.to_dict()`` v2 dict (both curves + per-plane
        components). The ring stores whatever the coordinator hands it; v1 and
        v2 entries coexist (``version`` disambiguates on read).
        """
        ring = self._data[STORE_KEY_ISSUED_LOG]
        ring[iso_date] = snapshot
        _trim_ring(ring, _ISSUED_RING_DAYS)
        self._schedule_save()

    def get_issued(self, iso_date: str) -> dict[str, Any] | None:
        return self._data[STORE_KEY_ISSUED_LOG].get(iso_date)

    def confirmed_late_issued(self, iso_date: str) -> str | None:
        """Previously confirmed effective issue timestamp for this local date."""
        return self._data.get(_LATE_ISSUED, {}).get(iso_date)

    def record_late_issued(self, iso_date: str, issue_stamp: str) -> None:
        """Persist issue evidence independently of replaceable Recorder labels."""
        if not self.get_issued(iso_date) or self.confirmed_late_issued(iso_date) == issue_stamp:
            return
        saved = self._data.setdefault(_LATE_ISSUED, {})
        saved[iso_date] = issue_stamp
        _trim_ring(saved, _ISSUED_RING_DAYS)
        self._schedule_save()

    def issued_dates(self) -> list[str]:
        return sorted(self._data[STORE_KEY_ISSUED_LOG])

    # ------------------------------------------------------------------
    # Daily actuals ring
    # ------------------------------------------------------------------

    def record_actuals(self, iso_date: str, per_module_wh: dict[str, float]) -> None:
        """Store measured per-module DC energy for ``iso_date`` (idempotent)."""
        self._forget_actuals_verification(iso_date)
        ring = self._data[STORE_KEY_ACTUALS_LOG]
        ring[iso_date] = dict(per_module_wh)
        _trim_ring(ring, _ACTUALS_RING_DAYS)
        self._schedule_save()

    def get_actuals(self, iso_date: str) -> dict[str, float] | None:
        return self._data[STORE_KEY_ACTUALS_LOG].get(iso_date)

    def has_actuals(self, iso_date: str) -> bool:
        return iso_date in self._data[STORE_KEY_ACTUALS_LOG]

    def actuals_dates(self) -> list[str]:
        return sorted(self._data[STORE_KEY_ACTUALS_LOG])

    def schema_version(self) -> int:
        """The persisted on-disk schema version (for diagnostics, SPEC-2)."""
        return _safe_int(self._data.get(_SCHEMA_KEY), _CURRENT_SCHEMA)

    def hourly_actuals_dates(self) -> list[str]:
        """Sorted local-date keys of the per-channel hourly-actuals ring."""
        return sorted(self._data.get(STORE_KEY_HOURLY_ACTUALS, {}))

    # ------------------------------------------------------------------
    # Per-channel hourly actuals ring (short window; shademap trainer input)
    # ------------------------------------------------------------------

    def record_hourly_actuals(
        self, iso_date: str, per_channel: dict[str, dict[str, float]]
    ) -> None:
        """Store measured per-channel hourly Wh for ``iso_date`` (idempotent).

        ``per_channel`` maps ``{channel: {iso_hour: wh}}``. This ring is far
        heavier than the daily rings, so it is trimmed to the short
        HOURLY_ACTUALS_RING_DAYS window (SPEC §16.3 eMMC budget). The shademap
        trainer consumes it via :meth:`get_hourly_actuals`.
        """
        self._forget_actuals_verification(iso_date)
        ring = self._data.setdefault(STORE_KEY_HOURLY_ACTUALS, {})
        ring[iso_date] = {
            chan: dict(hours) for chan, hours in per_channel.items()
        }
        _trim_ring(ring, HOURLY_ACTUALS_RING_DAYS)
        self._schedule_save()

    def _forget_actuals_verification(self, iso_date: str) -> None:
        for key in (_VERIFIED_ACTUALS, _VERIFIED_LOCAL_EDGES):
            dates = self._data.get(key, [])
            if iso_date in dates:
                dates.remove(iso_date)
        self._data.get(_ACTUALS_CONTEXT, {}).pop(iso_date, None)

    def has_verified_actuals(self, iso_date: str) -> bool:
        """Whether the stored hourly labels came from twelve-slot evidence."""
        return (iso_date in self._data.get(_VERIFIED_ACTUALS, ())
                and bool(self.get_actuals(iso_date)) and bool(self.get_hourly_actuals(iso_date)))

    def has_verified_power(self, iso_date: str) -> bool:
        """Coverage alone in legacy files does not establish a power unit."""
        context = self._data.get(_ACTUALS_CONTEXT, {}).get(iso_date, {})
        return context.get("power_verified") is True and self.has_verified_actuals(iso_date)

    def has_verified_local_day_edges(self, iso_date: str) -> bool:
        """Whether the two local midnight fragments carry adequate evidence."""
        return iso_date in self._data.get(_VERIFIED_LOCAL_EDGES, ()) and self.has_verified_actuals(iso_date)

    def actuals_bindings(self, iso_date: str) -> dict[str, str] | None:
        return self._data.get(_ACTUALS_CONTEXT, {}).get(iso_date, {}).get("bindings")

    def legacy_review_bindings(self, iso: str) -> dict[str, str] | None:
        context = self._data.get(_ACTUALS_CONTEXT, {}).get(iso, {})
        if context.get("review_unverified") or not self.has_verified_actuals(iso):
            return None
        return self.actuals_bindings(iso)

    def first_actuals_edge_production(self, iso_date: str) -> str | None:
        return self._data.get(_ACTUALS_CONTEXT, {}).get(iso_date, {}).get("first_edge_production")

    def actuals_shademap_clip_hours(self, iso_date: str) -> dict[str, list[str]]:
        return self._data.get(_ACTUALS_CONTEXT, {}).get(iso_date, {}).get("shademap_clip_hours", {})

    def record_verified_actuals(
        self, iso_date: str, daily: dict[str, float], hourly: dict[str, dict[str, float]],
        *, local_day_edges_complete: bool = False, bindings: dict[str, str] | None = None,
        first_edge_production: str | None = None, replace_binding: bool = False,
        shademap_clip_hours: dict[str, list[str]] | None = None,
    ) -> bool:
        """Store fresh recorder evidence when it retains all verified targets."""
        if bindings is not None and (bindings.keys() != daily.keys() or bindings.keys() != hourly.keys()):
            return False
        previous = self.get_hourly_actuals(iso_date) if self.has_verified_actuals(iso_date) else None
        previous_edges = self.has_verified_local_day_edges(iso_date)
        previous_bindings = self.actuals_bindings(iso_date)
        trusted = self.has_verified_power(iso_date)
        old_first = self.first_actuals_edge_production(iso_date) if trusted else None
        old_clipped = self.actuals_shademap_clip_hours(iso_date) if trusted else {}
        clipped = _retain_shademap_clip_hours(shademap_clip_hours, hourly)
        if previous is not None and not replace_binding:
            if previous_bindings is not None and bindings is not None and previous_bindings != bindings:
                return False
            same_bindings = bindings == previous_bindings
            unbound_retry = bindings is None
            bindings = bindings if bindings is not None else previous_bindings
            first_edge_production = min(
                (slot for slot in (first_edge_production, old_first) if slot is not None), default=None,
            )
            if previous.keys() != hourly.keys() or any(
                not hours.keys() <= hourly[channel].keys() for channel, hours in previous.items()
            ) or (previous_edges and not local_day_edges_complete):
                # A temporary recorder outage or expiry cannot erase evidence
                # that earlier runs already proved. An independently valid
                # positive edge interval can still establish issue leakage.
                if not trusted:
                    return False
                extra_clipped = _retain_shademap_clip_hours(clipped, previous) if same_bindings else {}
                combined_clipped = _merge_shademap_clip_hours(old_clipped, extra_clipped)
                updated_context: dict[str, object] = {}
                if first_edge_production != old_first:
                    updated_context["first_edge_production"] = first_edge_production
                if combined_clipped != old_clipped:
                    updated_context["shademap_clip_hours"] = combined_clipped
                if updated_context:
                    self._data.setdefault(_ACTUALS_CONTEXT, {}).setdefault(iso_date, {}).update(updated_context)
                    self._schedule_save()
                return False
            # An absent peak in a later read does not erase existing evidence.
            if same_bindings:
                clipped = _merge_shademap_clip_hours(old_clipped, clipped)
            elif unbound_retry:
                clipped = old_clipped
            if (trusted and previous == hourly and daily == self.get_actuals(iso_date)
                    and previous_edges == local_day_edges_complete and previous_bindings == bindings
                    and first_edge_production == old_first and clipped == old_clipped):
                return False
        # A first read or rebind *after* upgrade cannot prove the binding
        # of an earlier untagged issue. Keep that veto across retries/restarts.
        issue = self.get_issued(iso_date)
        unverified = (issue is not None and "dc_source" not in issue and (
            replace_binding or not previous_bindings or self.legacy_review_bindings(iso_date) != bindings
        ))
        self.record_actuals(iso_date, daily)
        self.record_hourly_actuals(iso_date, hourly)
        retained = self._data[STORE_KEY_HOURLY_ACTUALS]
        dates = self._data.get(_VERIFIED_ACTUALS, [])
        self._data[_VERIFIED_ACTUALS] = sorted(
            {day for day in (*dates, iso_date) if day in retained and self.get_actuals(day)}
        )
        edges = self._data.get(_VERIFIED_LOCAL_EDGES, [])
        if local_day_edges_complete:
            edges = [*edges, iso_date]
        if edges:
            self._data[_VERIFIED_LOCAL_EDGES] = sorted(set(edges).intersection(self._data[_VERIFIED_ACTUALS]))
        context = self._data.get(_ACTUALS_CONTEXT, {})
        evidence: dict[str, object] = {"power_verified": True}
        if unverified:
            evidence["review_unverified"] = True
        if bindings is not None:
            evidence["bindings"] = dict(bindings)
        if first_edge_production is not None:
            evidence["first_edge_production"] = first_edge_production
        if clipped:
            evidence["shademap_clip_hours"] = clipped
        context[iso_date] = evidence
        self._data[_ACTUALS_CONTEXT] = {
            day: context[day] for day in self._data[_VERIFIED_ACTUALS] if day in context
        }
        self._schedule_save()
        return True

    def get_hourly_actuals(
        self, iso_date: str
    ) -> dict[str, dict[str, float]] | None:
        """Per-channel hourly measured Wh for a day, or None if absent."""
        return self._data.get(STORE_KEY_HOURLY_ACTUALS, {}).get(iso_date)

    # ------------------------------------------------------------------
    # Learner state: day-ahead bias (RLS)
    # ------------------------------------------------------------------

    def get_bias_state(self) -> BiasState:
        """Return the persisted day-ahead RLS bias (neutral if absent/corrupt).

        Always passes through ``from_dict`` so an in-memory blob that was never
        validated (e.g. a hand-set test fixture) is still clamped on read.
        """
        return BiasState.from_dict(self._data.get(STORE_KEY_BIAS_STATE, {}))

    def set_bias_state(self, state: BiasState) -> None:
        """Persist the day-ahead RLS bias (schedules a bundled write)."""
        self._data[STORE_KEY_BIAS_STATE] = state.to_dict()
        if not state.cells:
            self._data.get(_BOOTSTRAP_PROVENANCE, {}).pop("bias", None)
        self._schedule_save()

    # ------------------------------------------------------------------
    # Learner state: shademap
    # ------------------------------------------------------------------

    def get_shademap_state(self) -> ShademapState:
        """Return the persisted shademap (neutral/empty if absent/corrupt)."""
        return ShademapState.from_dict(self._data.get(STORE_KEY_SHADEMAP_STATE, {}))

    def set_shademap_state(self, state: ShademapState) -> None:
        """Persist the shademap (schedules a bundled write)."""
        self._data[STORE_KEY_SHADEMAP_STATE] = state.to_dict()
        if not state.channels:
            self._data.get(_BOOTSTRAP_PROVENANCE, {}).pop("shademap", None)
        self._schedule_save()

    # ------------------------------------------------------------------
    # Learner state: drift monitor
    # ------------------------------------------------------------------

    def get_drift_state(self) -> DriftState:
        """Return the persisted drift-monitor state (neutral if absent/corrupt)."""
        return DriftState.from_dict(self._data.get(STORE_KEY_DRIFT_STATE, {}))

    def set_drift_state(self, state: DriftState) -> None:
        """Persist the drift-monitor state (schedules a bundled write)."""
        self._data[STORE_KEY_DRIFT_STATE] = state.to_dict()
        self._schedule_save()

    # ------------------------------------------------------------------
    # Learner state: inverter DC->AC efficiency site calibration (Phase 3)
    # ------------------------------------------------------------------

    def inverter_trained_dates(self) -> tuple[str, ...]:
        """Dates that contributed to the single persisted calibration."""
        return tuple(self._data.get(_INVERTER_TRAINED_DAYS, ()))

    def is_inverter_day_trained(self, iso_date: str) -> bool:
        """Calibration has its own completion marker, independent of DC training."""
        return iso_date in self.inverter_trained_dates()

    def mark_inverter_day_trained(self, iso_date: str) -> None:
        days = set(self.inverter_trained_dates())
        days.add(iso_date)
        self._data[_INVERTER_TRAINED_DAYS] = sorted(days)[-TRAINED_DAYS_RING:]
        self._schedule_save()

    def record_inverter_training(self, iso_date: str, state: InverterCalState) -> None:
        """Persist a fold and date marker together, clearing old-source dates."""
        previous = self.get_inverter_cal_state()
        if previous.source != state.source:
            # Preserve one pre-source calibration when its origin could not be
            # established. New evidence starts independently at the new meter.
            if previous.source is None and previous.n > 0 and _UNVERIFIED_INVERTER_CAL not in self._data:
                self._data[_UNVERIFIED_INVERTER_CAL] = {
                    "state": previous.to_dict(),
                    "trained_dates": list(self.inverter_trained_dates()),
                }
            self._data[_INVERTER_TRAINED_DAYS] = []
        self._data[STORE_KEY_INVERTER_CAL_STATE] = state.to_dict()
        self.mark_inverter_day_trained(iso_date)

    def get_inverter_cal_state(self) -> InverterCalState:
        """Return the persisted inverter calibration (neutral if absent/corrupt).

        Always passes through ``from_dict`` so an in-memory blob that was never
        validated (a hand-set test fixture, or a v2/pre-Phase-3 store missing the
        key) still degrades to the neutral state on read.
        """
        return InverterCalState.from_dict(
            self._data.get(STORE_KEY_INVERTER_CAL_STATE, {})
        )

    def get_unverified_inverter_calibration(self) -> tuple[InverterCalState, tuple[str, ...]] | None:
        """Read retained legacy evidence independently from the active state."""
        unverified = self._data.get(_UNVERIFIED_INVERTER_CAL)
        if unverified is None:
            return None
        return InverterCalState.from_dict(unverified["state"]), tuple(unverified["trained_dates"])

    def set_inverter_cal_state(self, state: InverterCalState) -> None:
        """Persist the inverter calibration (schedules a bundled write)."""
        self._data[STORE_KEY_INVERTER_CAL_STATE] = state.to_dict()
        self._schedule_save()

    # ------------------------------------------------------------------
    # Config fingerprint the day-ahead bias was learned against (A4)
    # ------------------------------------------------------------------

    async def async_upgrade_classifier(self, fingerprint: str) -> bool:
        """Save the pre-midpoint learners before changing any active state."""
        from homeassistant.util import dt as dt_util

        from .core.bias import reseed_day_ahead_bias
        from .core.config_fingerprint import reset_drift_evidence

        if self._data.get(_CLASSIFIER) == CLASSIFIER_VERSION:
            return False
        previous = self.get_config_fingerprint()
        if previous == fingerprint or not (
            previous or self.get_bias_state().cells or self.get_quantile_state().bins
            or self.get_shademap_state().channels or self.get_snapshots()
            or self._data[STORE_KEY_ISSUED_LOG] or self._data[STORE_KEY_TRAINED_DAYS]
            or replace(self.get_drift_state(), version=2) != DriftState()
        ):
            # First setup. The normal configuration write persists this marker.
            self._data[_CLASSIFIER] = CLASSIFIER_VERSION
            return False

        # Always confirm a complete copy of the active pre-cutover model. A
        # stale or truncated backup cannot authorize resetting the live bands.
        backup = {
            **{key: deepcopy(self._data[key]) for key in _CLASSIFIER_SECTIONS if key in self._data},
            _CLASSIFIER: self._data.get(_CLASSIFIER),
            "taken_at": dt_util.utcnow().isoformat(),
        }
        if not await self.async_flush(updates={_CLASSIFIER_BACKUP: backup}):
            raise _CheckpointWriteError("Classifier backup interrupted by shutdown.")

        # A retry after the first checkpoint resumes here with the old model
        # still active. Reuse theta and the independent geometric map. Retain
        # issued curves, scores, measurements and per-date idempotence markers.
        reseeded = reseed_day_ahead_bias(self.get_bias_state(), n_cap=DAY_AHEAD_BIAS_RESEED_N)
        provenance = self.get_bootstrap_provenance()
        updates = {
            _CLASSIFIER: CLASSIFIER_VERSION,
            _CONFIG_FINGERPRINT_CHANGED: True,
            STORE_KEY_CONFIG_FINGERPRINT: fingerprint,
            STORE_KEY_BIAS_STATE: reseeded.to_dict(),
            STORE_KEY_QUANTILE_STATE: QuantileState().to_dict(),
            STORE_KEY_DRIFT_STATE: reset_drift_evidence(self.get_drift_state()).to_dict(),
            STORE_KEY_LEARNER_SNAPSHOTS: [],
            _BOOTSTRAP_PROVENANCE: {k: v for k, v in provenance.items() if k == "shademap"},
        }
        if not await self.async_flush(updates=updates):
            raise _CheckpointWriteError("Classifier migration interrupted by shutdown.")
        return True

    def classifier_backup_time(self) -> str | None:
        """Expose the recovery point without copying learner history to diagnostics."""
        backup = self._data.get(_CLASSIFIER_BACKUP)
        stamp = backup.get("taken_at") if isinstance(backup, dict) else None
        return stamp if isinstance(stamp, str) else None

    def get_config_fingerprint(self) -> str | None:
        """Return the stored config fingerprint, or None (fresh/pre-fingerprint)."""
        fp = self._data.get(STORE_KEY_CONFIG_FINGERPRINT)
        return fp if isinstance(fp, str) else None

    def has_changed_config_fingerprint(self) -> bool:
        """Whether reconciliation has observed a forecast configuration change."""
        return self._data.get(_CONFIG_FINGERPRINT_CHANGED) is True

    def set_config_fingerprint(self, fingerprint: str | None) -> None:
        """Persist the fingerprint and remember a change between known values."""
        previous = self.get_config_fingerprint()
        if previous is not None and isinstance(fingerprint, str) and previous != fingerprint:
            self._data[_CONFIG_FINGERPRINT_CHANGED] = True
        self._data[STORE_KEY_CONFIG_FINGERPRINT] = (
            fingerprint if isinstance(fingerprint, str) else None
        )
        self._schedule_save()

    # ------------------------------------------------------------------
    # Learning health: the nightly whole-day-discard streak (0.23.1)
    # ------------------------------------------------------------------

    def get_learning_health(self) -> dict[str, Any]:
        """Return a COPY of the learning-health section (validated/neutral).

        A copy so a caller cannot mutate persisted state without going through
        :meth:`set_learning_health` (which is what schedules the write).
        """
        return _coerce_learning_health(self._data.get(STORE_KEY_LEARNING_HEALTH))

    def set_learning_health(self, health: dict[str, Any]) -> None:
        """Persist the learning-health section (schedules a bundled write)."""
        self._data[STORE_KEY_LEARNING_HEALTH] = _coerce_learning_health(health)
        self._schedule_save()

    # ------------------------------------------------------------------
    # Curve audit: published-headline revision counters (SPEC §14.4)
    # ------------------------------------------------------------------

    def get_curve_audit(self) -> dict[str, Any]:
        """Return a COPY of the curve-audit section (validated/neutral)."""
        return _coerce_curve_audit(self._data.get(STORE_KEY_CURVE_AUDIT))

    def set_curve_audit(self, audit: dict[str, Any]) -> None:
        """Persist the curve-audit section (schedules a bundled write)."""
        snapshot = _coerce_curve_audit(audit)
        # Scheduling a delayed write may fail. Its callback reads the latest
        # state when it runs, so replace the section only after scheduling.
        was_scheduled = self._delay_scheduled
        try:
            self._schedule_save()
        except BaseException:
            self._delay_scheduled = was_scheduled
            raise
        self._data[STORE_KEY_CURVE_AUDIT] = snapshot

    # ------------------------------------------------------------------
    # Learner state: rollback snapshot ring
    # ------------------------------------------------------------------

    def push_snapshot(self, snapshot: LearnerSnapshot) -> None:
        """Append a rollback snapshot, trimming to ``LEARNER_SNAPSHOT_RING``.

        The nightly job pushes a snapshot of (bias, shademap) BEFORE it applies
        that night's training, so a drifting layer can be rolled back. Newest
        entry is last; the oldest is dropped when the ring overflows (SPEC §16.2).
        """
        ring: list[dict[str, Any]] = self._data[STORE_KEY_LEARNER_SNAPSHOTS]
        ring.append(self._snapshot_data(snapshot))
        if len(ring) > LEARNER_SNAPSHOT_RING:
            del ring[: len(ring) - LEARNER_SNAPSHOT_RING]
        self._schedule_save()

    def _snapshot_data(self, snapshot: LearnerSnapshot) -> dict[str, Any]:
        saved = snapshot.to_dict()
        if snapshot.bootstrap_provenance is None and (provenance := self.get_bootstrap_provenance()):
            saved[_BOOTSTRAP_PROVENANCE] = provenance
        return saved

    def get_snapshots(self) -> list[LearnerSnapshot]:
        """Return the rollback ring, oldest first (validated/clamped)."""
        return [
            LearnerSnapshot.from_dict(e)
            for e in self._data.get(STORE_KEY_LEARNER_SNAPSHOTS, [])
        ]

    def latest_snapshot(self) -> LearnerSnapshot | None:
        """Return the newest rollback snapshot, or None if the ring is empty."""
        ring = self._data.get(STORE_KEY_LEARNER_SNAPSHOTS, [])
        if not ring:
            return None
        return LearnerSnapshot.from_dict(ring[-1])

    # ------------------------------------------------------------------
    # Trained-day idempotence markers
    # ------------------------------------------------------------------

    def is_day_trained(self, iso_date: str) -> bool:
        """True when the nightly training/guard pass already consumed the day.

        The RLS update and the drift-streak counters are not internally
        idempotent, and the restart-time catch-up re-sweeps the last processed
        day — this persisted marker is what makes re-running a night a no-op
        (verify finding 2026-07-06).
        """
        days = self._data.get(STORE_KEY_TRAINED_DAYS, [])
        return isinstance(days, list) and iso_date in days

    def latest_trained_day(self) -> str | None:
        """Latest consumed target date, independent of processing order."""
        days = self._data.get(STORE_KEY_TRAINED_DAYS, [])
        return days[-1] if days else None

    def mark_day_trained(self, iso_date: str) -> None:
        """Record a completed training/guard pass for ``iso_date`` (trimmed)."""
        days = self._data.get(STORE_KEY_TRAINED_DAYS)
        if not isinstance(days, list):
            days = []
        if iso_date in days:
            return
        days.append(iso_date)
        days.sort()
        if len(days) > TRAINED_DAYS_RING:
            del days[: len(days) - TRAINED_DAYS_RING]
        self._data[STORE_KEY_TRAINED_DAYS] = days
        self._schedule_save()

    # ------------------------------------------------------------------
    # Bootstrap import (backfill JSON -> learner state)
    # ------------------------------------------------------------------

    def get_bootstrap_provenance(self) -> dict:
        """Return the retained bootstrap origins of the current learner sections."""
        return _coerce_bootstrap_provenance(self._data.get(_BOOTSTRAP_PROVENANCE))

    def restore_bootstrap_provenance(
        self, snapshot: LearnerSnapshot, *learners: str,
    ) -> None:
        provenance = self.get_bootstrap_provenance()
        restored = _coerce_bootstrap_provenance(snapshot.bootstrap_provenance)
        for learner in learners or BOOTSTRAP_LEARNERS:
            if learner in restored:
                provenance[learner] = restored[learner]
            else:
                provenance.pop(learner, None)
        self._data[_BOOTSTRAP_PROVENANCE] = provenance
        self._schedule_save()

    def import_bootstrap(
        self,
        payload: Any,
        *,
        expected_signature: str | None = None,
        allow_unverified_training: bool = False,
    ) -> list[str]:
        """Replace eligible learners and capture one pre-import rollback point."""
        plan = self.plan_bootstrap(
            payload,
            expected_signature=expected_signature,
            allow_unverified_training=allow_unverified_training,
        )
        self.apply_bootstrap(plan)
        return list(plan.updates)

    def plan_bootstrap(
        self,
        payload: Any,
        *,
        expected_signature: str | None = None,
        allow_unverified_training: bool = False,
    ) -> BootstrapPlan:
        """Validate and resolve what would be replaced, without touching the store."""
        current_shade = self.get_shademap_state()
        current_bias = self.get_bias_state()
        current_quantile = self.get_quantile_state()
        shade, bias = ingest_bootstrap(
            current_shade, current_bias, payload, expected_signature=expected_signature,
        )
        training: dict[str, dict[str, list[str]]] = {}
        if BOOTSTRAP_TRAINING_PROVENANCE in payload:
            raw = _bootstrap_mapping(payload[BOOTSTRAP_TRAINING_PROVENANCE], "training provenance")
            if set(raw) != set(BOOTSTRAP_LEARNERS):
                raise ValueError("training provenance must identify all three learners")
            training = {learner: _bootstrap_training_days(days) for learner, days in raw.items()}
        legacy_override = (
            not training and allow_unverified_training is True
            and _legacy_forecast_origin_unknown(payload)
        )
        has_site_signature = BOOTSTRAP_KEY_SITE_SIGNATURE in payload
        quantile = (
            QuantileState.from_dict(payload[BOOTSTRAP_KEY_QUANTILE])
            if BOOTSTRAP_KEY_QUANTILE in payload else None
        )
        if training:
            _validate_bootstrap_training(payload, training, shade, bias, quantile)

        updates: dict[str, tuple[str, dict]] = {}
        provenance = self.get_bootstrap_provenance()
        if not training or (shade.channels and training["shademap"]):
            updates["shademap"] = (STORE_KEY_SHADEMAP_STATE, shade.to_dict())
            provenance["shademap"] = {
                "status": "geometry" if training else "unverified",
                "days": training.get("shademap", {}),
            }
        for learner, state, key in (
            ("bias", bias, STORE_KEY_BIAS_STATE),
            ("quantile", quantile, STORE_KEY_QUANTILE_STATE),
        ):
            if state is None:
                continue
            days = training.get(learner, {})
            verified = has_site_signature and bool(days) and all(
                sources == ["as_issued"] for sources in days.values()
            )
            if verified or legacy_override:
                updates[learner] = (key, state.to_dict())
                provenance[learner] = {
                    "status": "verified" if verified else "unverified",
                    "days": days,
                }
        # Older files may not have training provenance. Dated quantile samples
        # then provide the only available evidence of the input's time span.
        dates = {day for days in training.values() for day in days}
        if quantile is not None:
            dates.update(day for ring in quantile.bins.values() for day, _ in ring if _bootstrap_date(day))
        return BootstrapPlan(
            updates=updates,
            provenance=provenance,
            counts_before=_learner_counts(current_shade, current_bias, current_quantile),
            counts_after=_learner_counts(
                shade if "shademap" in updates else current_shade,
                bias if "bias" in updates else current_bias,
                quantile if "quantile" in updates and quantile is not None else current_quantile,
            ),
            date_range={"start": min(dates), "end": max(dates)} if dates else None,
        )

    async def async_apply_bootstrap(self, plan: BootstrapPlan) -> None:
        """Commit the learner transaction only after its checkpoint was written."""
        if plan.updates and not await self.async_flush(updates=self._bootstrap_replacements(plan)):
            raise _CheckpointWriteError("Cannot confirm import checkpoint during shutdown.")

    def apply_bootstrap(self, plan: BootstrapPlan) -> None:
        """Apply a plan under the same learner lock in which it was built."""
        if plan.updates:
            self._data.update(self._bootstrap_replacements(plan))
            self._schedule_save()

    def _bootstrap_replacements(self, plan: BootstrapPlan) -> dict[str, Any]:
        """Build the learner and rollback updates without mutating live state."""
        from homeassistant.util import dt as dt_util

        snapshot = self._snapshot_data(
            LearnerSnapshot(
                taken_at=dt_util.utcnow().isoformat(),
                bias=self.get_bias_state(),
                shademap=self.get_shademap_state(),
                quantile=self.get_quantile_state(),
            )
        )
        return {
            **dict(plan.updates.values()),
            STORE_KEY_LEARNER_SNAPSHOTS: [
                *self._data[STORE_KEY_LEARNER_SNAPSHOTS], snapshot,
            ][-LEARNER_SNAPSHOT_RING:],
            _BOOTSTRAP_PROVENANCE: plan.provenance,
        }

    # ------------------------------------------------------------------
    # v3: quantile state (SPEC §11.1) — owner: quantiles/store
    # ------------------------------------------------------------------

    def get_quantile_state(self) -> QuantileState:
        """Return the persisted quantile ring (empty if absent/corrupt)."""
        return QuantileState.from_dict(self._data.get(STORE_KEY_QUANTILE_STATE, {}))

    def set_quantile_state(self, state: QuantileState) -> None:
        """Persist the quantile ring (schedules a bundled write)."""
        self._data[STORE_KEY_QUANTILE_STATE] = state.to_dict()
        if not state.bins:
            self._data.get(_BOOTSTRAP_PROVENANCE, {}).pop("quantile", None)
        self._schedule_save()

    # ------------------------------------------------------------------
    # v3: scoreboard state (SPEC §15.2) — owner: scoreboard/store
    # ------------------------------------------------------------------

    def dc_review_late(self, iso: str) -> str | None:
        return self._data.get(_DC_REVIEW_LATE, {}).get(iso)

    def record_dc_review_late(self, iso: str, issued_at: str) -> None:
        # Keep the veto as long as the original issue, independently of
        # shorter-lived hourly reviews and of the regular learner guards.
        if self.dc_review_late(iso) != issued_at:
            vetoes = self._data.setdefault(_DC_REVIEW_LATE, {})
            vetoes[iso] = issued_at
            _trim_ring(vetoes, _ISSUED_RING_DAYS)
            self._data.get(_DC_REVIEWS, {}).pop(iso, None)
            self._schedule_save()

    def dc_reviews(self) -> dict[str, dict]:
        return self._data.get(_DC_REVIEWS, {})

    def record_dc_review(self, iso: str, review: dict) -> None:
        ring = self._data.setdefault(_DC_REVIEWS, {})
        if ring.get(iso) != review:
            ring[iso] = review
            _trim_ring(ring, HOURLY_ACTUALS_RING_DAYS)
            self._schedule_save()

    def get_scoreboard_state(self) -> ScoreboardState:
        """Return the persisted scoreboard day-ring (empty if absent/corrupt)."""
        return ScoreboardState.from_dict(
            self._data.get(STORE_KEY_SCOREBOARD_STATE, {})
        )

    def set_scoreboard_state(self, state: ScoreboardState) -> None:
        """Persist the scoreboard day-ring (schedules a bundled write)."""
        self._data[STORE_KEY_SCOREBOARD_STATE] = state.to_dict()
        self._schedule_save()

