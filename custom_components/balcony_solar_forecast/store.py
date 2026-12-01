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

**Writes** are bundled via ``async_delay_save`` (eMMC-friendly, ≤ a few
writes/day) with an explicit flush on unload / HA stop. The last-good payload
write is additionally time-gated (``PAYLOAD_MIN_SAVE_INTERVAL_SECONDS``) so
the 30-min fetch cadence cannot rewrite the multi-hundred-KB store ~48x/day.

All state here is plain JSON-serialisable dicts; the learner dataclasses live
in ``core/types.py`` and are (de)serialised only at the section boundaries.
The pure state logic (validate / migrate / trim / ingest / clamp) is exposed
as module-level functions so it is testable without a running ``hass``.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    BOOTSTRAP_KEY_BIAS,
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SCHEMA,
    BOOTSTRAP_KEY_SHADEMAP,
    BOOTSTRAP_KEY_SITE_SIGNATURE,
    BOOTSTRAP_MAX_BIN_N,
    BOOTSTRAP_SCHEMA_VERSION,
    DROPOUT_REASONS,
    HOURLY_ACTUALS_RING_DAYS,
    LEARNER_SNAPSHOT_RING,
    PAYLOAD_MIN_SAVE_INTERVAL_SECONDS,
    STORAGE_DATA_VERSION,
    STORAGE_DATA_VERSION_V2,
    STORAGE_DATA_VERSION_V3,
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
from .core.types import (
    BiasState,
    DriftState,
    InverterCalState,
    LearnerSnapshot,
    QuantileState,
    ScoreboardState,
    ShademapState,
    _finite_json_float,
    _safe_int,
)

_INVERTER_TRAINED_DAYS = "inverter_cal_trained_days"
_UNVERIFIED_INVERTER_CAL = "inverter_cal_unverified_legacy"
_VERIFIED_ACTUALS = "verified_five_minute_actuals"
_VERIFIED_LOCAL_EDGES = "verified_local_day_edges"
_ACTUALS_CONTEXT = "verified_actuals_context"
_LATE_ISSUED = "confirmed_late_issued"
_CONFIG_FINGERPRINT_CHANGED = "config_fingerprint_changed"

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
    snaps = [LearnerSnapshot.from_dict(e).to_dict() for e in raw]
    if len(snaps) > LEARNER_SNAPSHOT_RING:
        snaps = snaps[-LEARNER_SNAPSHOT_RING:]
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


def ingest_bootstrap(
    current_shademap: ShademapState,
    current_bias: BiasState,
    payload: Any,
    *,
    expected_signature: str | None = None,
) -> tuple[ShademapState, BiasState]:
    """Validate + clamp a backfill bootstrap payload into learner states.

    Returns the ``(shademap, bias)`` to persist. Raises ``ValueError`` ONLY on
    a schema mismatch / non-dict payload / site-signature mismatch (the import
    service surfaces that to the operator); every value inside a well-formed
    payload is clamped, never rejected. The backfilled shademap bins have their
    sample count ``n`` capped at ``BOOTSTRAP_MAX_BIN_N`` so live 15-min data
    overrides the hourly-smeared backfill quickly (SPEC §12.5).

    When ``expected_signature`` is given, the payload's
    ``BOOTSTRAP_KEY_SITE_SIGNATURE`` MUST match it (a bootstrap built for a
    different site — wrong coordinates / renamed planes — would replace the
    learner state with geometrically wrong bins, SPEC §12.5). A payload with no
    signature is accepted (older backfill files) but logged.

    Ingestion is a REPLACE of the learner state from the (trusted, offline-
    generated) bootstrap, not a merge: the backfill job produces a complete
    cold-start map, and merging partial bins with capped credit would be
    ambiguous. Callers snapshot the prior state first (rollback ring).
    """
    if not isinstance(payload, dict):
        raise ValueError("bootstrap payload is not an object")
    schema = payload.get(BOOTSTRAP_KEY_SCHEMA)
    if schema != BOOTSTRAP_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported bootstrap schema {schema!r} "
            f"(expected {BOOTSTRAP_SCHEMA_VERSION})"
        )
    if expected_signature is not None:
        got_sig = payload.get(BOOTSTRAP_KEY_SITE_SIGNATURE)
        if got_sig is None:
            _LOGGER.warning(
                "Bootstrap has no site signature; importing without the site "
                "sanity check"
            )
        elif got_sig != expected_signature:
            raise ValueError(
                f"bootstrap site signature {got_sig!r} does not match this "
                f"site ({expected_signature!r}); it was built for a different "
                "configuration"
            )

    # Shademap: validate/clamp via the dataclass, then cap every bin's n.
    shademap = ShademapState.from_dict(payload.get(BOOTSTRAP_KEY_SHADEMAP, {}))
    shademap = _cap_shademap_credit(shademap, BOOTSTRAP_MAX_BIN_N)

    # Day-ahead bias: validate/clamp via the dataclass (already band-clamped).
    bias = BiasState.from_dict(payload.get(BOOTSTRAP_KEY_BIAS, {}))

    return shademap, bias


def _cap_shademap_credit(state: ShademapState, max_n: int) -> ShademapState:
    """Return a copy of ``state`` with every bin's ``n`` capped at ``max_n``.

    Uses the dataclass round-trip so tau stays clamped; only the sample count
    is reduced (never raised). A bin already below the cap is untouched.
    """
    from dataclasses import replace

    from .core.types import ShademapBin

    capped: dict[str, dict[str, ShademapBin]] = {}
    for chan, bins in state.channels.items():
        capped[chan] = {
            bk: replace(b, n=min(int(b.n), int(max_n))) for bk, b in bins.items()
        }
    return ShademapState(channels=capped, version=state.version)


# ===========================================================================
# HA-wired store
# ===========================================================================


def _build_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Build the HA ``Store`` (seam: tests may inject a fake instead)."""
    return Store(
        hass,
        STORAGE_VERSION,
        f"balcony_solar_forecast.{entry_id}",
    )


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
            store if store is not None else _build_store(hass, entry_id)
        )
        self._data: dict[str, Any] = _empty_state()
        # Monotonic timestamp of the last time the last-good payload was
        # scheduled for disk write; None until the first payload persist.
        # Used to time-gate payload writes (eMMC-wear budget, SPEC §16.3).
        self._last_payload_save_at: float | None = None
        self._scheduled_since_flush = False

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
        # Persist a migration/repair so the on-disk schema advances. Only when
        # there WAS something on disk that differed from the current schema —
        # a first-ever empty load stays lazy (nothing to write yet).
        if raw is not None and prior_version != _CURRENT_SCHEMA:
            self._schedule_save()

    def _schedule_save(self) -> None:
        """Bundle a delayed write (eMMC-friendly)."""
        self._scheduled_since_flush = True
        self._store.async_delay_save(lambda: self._data, STORAGE_SAVE_DELAY_SECONDS)

    async def async_flush_pending(self) -> None:
        """Join a writer created by this setup attempt before a retry or removal."""
        if self._scheduled_since_flush:
            await self.async_flush()

    async def async_flush(self) -> None:
        """Write immediately, cancelling any pending delayed save.

        Called on unload / HA stop so a reload cannot beat the delayed write
        and read back a stale last-good cache (cf. battery_manager review).
        Resets the payload write-gate: the in-memory payload is now on disk.
        """
        # Clear before the await so a new writer scheduled during I/O stays visible.
        self._scheduled_since_flush = False
        try:
            await self._store.async_save(self._data)
        except BaseException:
            self._scheduled_since_flush = True
            raise
        self._last_payload_save_at = time.monotonic()

    async def async_remove(self) -> None:
        """Delete the persisted file (entry removal)."""
        await self._store.async_remove()

    # ------------------------------------------------------------------
    # Last-good payload
    # ------------------------------------------------------------------

    def set_last_payload(
        self, payload: dict[str, Any], fetched_at: str, *, request_key: dict | None = None,
    ) -> None:
        """Record the freshest good Open-Meteo payload and its fetch time.

        The in-memory copy is always updated (so the degradation ladder and a
        clean unload/HA-stop flush see the latest weather), but a disk write is
        *time-gated*: it is only scheduled at most every
        ``PAYLOAD_MIN_SAVE_INTERVAL_SECONDS`` (SPEC §16.3 eMMC-wear budget). The
        nightly job and the unload/HA-stop flush guarantee eventual persistence.
        """
        self._data[STORE_KEY_LAST_PAYLOAD] = {
            "fetched_at": fetched_at,
            "payload": payload,
        }
        if request_key is not None:
            self._data[STORE_KEY_LAST_PAYLOAD]["request_key"] = request_key
        now = time.monotonic()
        if (
            self._last_payload_save_at is not None
            and now - self._last_payload_save_at < PAYLOAD_MIN_SAVE_INTERVAL_SECONDS
        ):
            # Too soon since the last disk write: keep the fresh in-memory copy
            # but do not touch the disk (a later ring write, the nightly job, or
            # the unload flush will persist it).
            return
        self._last_payload_save_at = now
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

    def has_verified_local_day_edges(self, iso_date: str) -> bool:
        """Whether the two local midnight fragments carry adequate evidence."""
        return iso_date in self._data.get(_VERIFIED_LOCAL_EDGES, ()) and self.has_verified_actuals(iso_date)

    def actuals_bindings(self, iso_date: str) -> dict[str, str] | None:
        return self._data.get(_ACTUALS_CONTEXT, {}).get(iso_date, {}).get("bindings")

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
        old_first = self.first_actuals_edge_production(iso_date)
        old_clipped = self.actuals_shademap_clip_hours(iso_date)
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
            if (previous == hourly and daily == self.get_actuals(iso_date)
                    and previous_edges == local_day_edges_complete and previous_bindings == bindings
                    and first_edge_production == old_first and clipped == old_clipped):
                return False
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
        evidence: dict[str, object] = {}
        if bindings is not None:
            evidence["bindings"] = dict(bindings)
        if first_edge_production is not None:
            evidence["first_edge_production"] = first_edge_production
        if clipped:
            evidence["shademap_clip_hours"] = clipped
        if evidence:
            context[iso_date] = evidence
        if context:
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
        self._data[STORE_KEY_CURVE_AUDIT] = _coerce_curve_audit(audit)
        self._schedule_save()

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
        ring.append(snapshot.to_dict())
        if len(ring) > LEARNER_SNAPSHOT_RING:
            del ring[: len(ring) - LEARNER_SNAPSHOT_RING]
        self._schedule_save()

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

    def import_bootstrap(
        self, payload: Any, *, expected_signature: str | None = None
    ) -> None:
        """Validate + clamp a backfill bootstrap and REPLACE the learner state.

        Snapshots the prior (bias, shademap, quantile) into the rollback ring
        first, so an unwanted import can be rolled back, then swaps in the
        clamped, n-capped bootstrap. Raises ``ValueError`` on a schema mismatch /
        non-dict payload / site-signature mismatch (the import service surfaces it
        to the operator); all values inside a well-formed payload are clamped,
        never rejected (SPEC §12.5).

        The quantile ring is handled ADDITIVELY: a payload carrying
        ``BOOTSTRAP_KEY_QUANTILE`` (a v0.20.7+ seeding backfill) REPLACES the ring
        like the other two learners; a payload WITHOUT it (an older backfill file)
        leaves the live quantile ring untouched — never wipe learned bands.
        """
        from homeassistant.util import dt as dt_util

        shademap, bias = ingest_bootstrap(
            self.get_shademap_state(),
            self.get_bias_state(),
            payload,
            expected_signature=expected_signature,
        )
        # Quantile ring: additive + backward-compatible (payload already
        # validated as a dict by ingest_bootstrap above). Absent key -> keep the
        # live ring; present key -> validate/clamp via the dataclass and replace.
        if isinstance(payload, dict) and BOOTSTRAP_KEY_QUANTILE in payload:
            quantile = QuantileState.from_dict(
                payload.get(BOOTSTRAP_KEY_QUANTILE) or {}
            )
        else:
            quantile = self.get_quantile_state()
        # Rollback point BEFORE the swap (captures all three learner states).
        self.push_snapshot(
            LearnerSnapshot(
                taken_at=dt_util.utcnow().isoformat(),
                bias=self.get_bias_state(),
                shademap=self.get_shademap_state(),
                quantile=self.get_quantile_state(),
            )
        )
        self._data[STORE_KEY_BIAS_STATE] = bias.to_dict()
        self._data[STORE_KEY_SHADEMAP_STATE] = shademap.to_dict()
        self._data[STORE_KEY_QUANTILE_STATE] = quantile.to_dict()
        self._schedule_save()

    # ------------------------------------------------------------------
    # v3: quantile state (SPEC §11.1) — owner: quantiles/store
    # ------------------------------------------------------------------

    def get_quantile_state(self) -> QuantileState:
        """Return the persisted quantile ring (empty if absent/corrupt)."""
        return QuantileState.from_dict(self._data.get(STORE_KEY_QUANTILE_STATE, {}))

    def set_quantile_state(self, state: QuantileState) -> None:
        """Persist the quantile ring (schedules a bundled write)."""
        self._data[STORE_KEY_QUANTILE_STATE] = state.to_dict()
        self._schedule_save()

    # ------------------------------------------------------------------
    # v3: scoreboard state (SPEC §15.2) — owner: scoreboard/store
    # ------------------------------------------------------------------

    def get_scoreboard_state(self) -> ScoreboardState:
        """Return the persisted scoreboard day-ring (empty if absent/corrupt)."""
        return ScoreboardState.from_dict(
            self._data.get(STORE_KEY_SCOREBOARD_STATE, {})
        )

    def set_scoreboard_state(self, state: ScoreboardState) -> None:
        """Persist the scoreboard day-ring (schedules a bundled write)."""
        self._data[STORE_KEY_SCOREBOARD_STATE] = state.to_dict()
        self._schedule_save()

