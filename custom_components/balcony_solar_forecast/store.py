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
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from homeassistant.util.json import SerializationError

from ._glue_util import daily_dc_wh
from ._store_bootstrap import BootstrapPlan as BootstrapPlan
from ._store_bootstrap import _cap_shademap_credit as _cap_shademap_credit
from ._store_bootstrap import (
    _learner_counts,
    _legacy_forecast_origin_unknown,
    _validate_bootstrap_training,
)
from ._store_bootstrap import ingest_bootstrap as ingest_bootstrap
from ._store_migration import _migrate_v2_to_v3 as _migrate_v2_to_v3
from ._store_migration import validate_state as validate_state
from ._store_provenance import (
    _bootstrap_date,
    _bootstrap_mapping,
    _bootstrap_training_days,
    _coerce_bootstrap_provenance,
)
from ._store_state import (
    _ACTUALS_CONTEXT,
    _ACTUALS_RING_DAYS,
    _BOOTSTRAP_PROVENANCE,
    _CLASSIFIER,
    _CLASSIFIER_BACKUP,
    _CLASSIFIER_SECTIONS,
    _CONFIG_FINGERPRINT_CHANGED,
    _CURRENT_SCHEMA,
    _DC_REVIEW_LATE,
    _DC_REVIEWS,
    _INVERTER_TRAINED_DAYS,
    _ISSUED_RING_DAYS,
    _LAST_ROUTINE_WRITE,
    _LATE_ISSUED,
    _SCHEMA_KEY,
    _UNVERIFIED_INVERTER_CAL,
    _VERIFIED_ACTUALS,
    _VERIFIED_LOCAL_EDGES,
    _coerce_curve_audit,
    _coerce_learning_health,
    _empty_state,
    _merge_shademap_clip_hours,
    _retain_shademap_clip_hours,
    _trim_ring,
)
from ._store_state import _empty_curve_audit as _empty_curve_audit
from ._store_state import _empty_learning_health as _empty_learning_health
from ._store_state import _validate_v3 as _validate_v3
from .const import (
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SITE_SIGNATURE,
    CLASSIFIER_VERSION,
    DAY_AHEAD_BIAS_RESEED_N,
    HOURLY_ACTUALS_RING_DAYS,
    LEARNER_SNAPSHOT_RING,
    STORAGE_MIN_SAVE_INTERVAL_SECONDS,
    STORAGE_SAVE_DELAY_SECONDS,
    STORAGE_VERSION,
    STORE_KEY_ACTUALS_LOG,
    STORE_KEY_BIAS_STATE,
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
)
from .core.types import (
    BiasState,
    DriftState,
    InverterCalState,
    LearnerSnapshot,
    QuantileState,
    ScoreboardState,
    ShademapState,
    _safe_int,
)

# ===========================================================================
# HA-wired store
# ===========================================================================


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
        from .core import lead_archive

        # A full passive study can span thousands of timestamped publications.
        if isinstance(self._store, _ForecastStorage) and isinstance(raw, dict) and lead_archive.KEY in raw:
            self._data = await self._store.hass.async_add_executor_job(validate_state, raw)
        else:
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

    def lead_day(self, iso_date: str) -> dict[str, Any] | None:
        """Internal immutable-by-convention value. Public projections detach it."""
        from .core.lead_archive import KEY

        return self._data.get(KEY, {}).get(iso_date, {}).get("value")

    def set_lead_day(self, iso_date: str, value: dict[str, Any]) -> None:
        """Copy-on-write keeps issued inputs separate from later observations."""
        from .core.lead_archive import KEY
        from .core.lead_time import RETAIN_DAYS
        from .core.provenance import digest

        ring = dict(self._data.get(KEY, {}))
        ring[iso_date] = {"value": value, "checksum": digest(value)}
        self._data[KEY] = _trim_ring(ring, RETAIN_DAYS)
        self._schedule_save()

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
        if daily_dc_wh(daily) is None:
            return False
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
