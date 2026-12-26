"""Data update coordinator for Balcony Solar Forecast.

Owner: glue (coordinator). Ties the pure physics core to Home Assistant:

  * fetch Open-Meteo every 30 min (persist last-good in the Store);
  * recompute the forecast every 15 min from the cached weather;
  * walk the degradation ladder — fresh → cached last-good (within an age
    limit) → pure-physics from the last valid weather image → unavailable
    (SPEC §13), each step visible via the ``status`` field;
  * per tick, read every configured ``actual_entity`` (guarded against
    unknown / unavailable / stale states) and feed the FAST learner's
    intraday clear-sky-index scalar (transient, re-init to 1.0 on restart,
    NEVER persisted — SPEC §9.4);
  * a nightly job (01:30 local, idempotent, date-keyed) that snapshots the
    forecast-as-issued (v2 dual-curve), reads yesterday's per-module actual
    energy from recorder long-term statistics (in the executor), trains the
    day-ahead RLS bias + the shademap under the label gates, runs the drift
    monitor (auto-disable + repair issue + rollback ring) and the collapse
    detector (SPEC §9.8).

``self.data`` is the single dict every platform reads (see the contract at
the bottom of ``_build_data``). ``None`` data means the coordinator has no
usable forecast yet; entities go ``unavailable`` honestly (SPEC §13).

Everything the learners touch is clamped, gated, disable-able and rollbackable;
degradation is never silent (SPEC §9 Schutzmechanismen).
"""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

# Extracted concern groups (HA-glue level). The coordinator keeps every public /
# tested method name as a thin delegate into these modules (code motion only —
# SPEC unchanged); they reach coordinator state back through the ``coord`` param.
from . import _actuals, _channel_health, _nightly, _scoreboard_glue
from ._actuals import (
    _actuals_from_stats,  # noqa: F401  re-exported for tests
    _is_frozen_channel,  # noqa: F401  re-exported for tests
    _stat_row_datetime,
)

# Pure helpers moved to _glue_util; imported for the coordinator's own use AND
# re-exported so the historical ``coordinator.<name>`` import path / monkeypatch
# surface the tests rely on keeps resolving (# noqa: F401 = re-export only).
from ._glue_util import (
    _UNUSABLE_STATES,  # noqa: F401
    _complete_local_days,
    _daily_kwh_from_hourly,  # noqa: F401
    _filter_hourly_to_local_day,  # noqa: F401
    _hour_key,  # noqa: F401
    _iso,
    _local_daily_kwh,
    _local_daily_kwh_ac,
    _power_at,  # noqa: F401
    _power_now,  # noqa: F401
    _power_now_ac,  # noqa: F401
    _raw_power_now,
    _replace_drift,
    _round3,
    _slot_index_at,
    _usable_power,
)
from ._nightly import _NIGHTLY_HOUR, _NIGHTLY_MINUTE
from ._operations import LearnerOperations, owned_operation
from ._weather_cache import WeatherCache, future_coverage
from .const import (
    BAND_SLOT_BIN,
    BAND_SLOT_ENSEMBLE,
    BAND_SLOT_ENVELOPE,
    BAND_SLOT_NEUTRAL,
    BAND_SOURCE_ENSEMBLE,
    BAND_SOURCE_ENVELOPE,
    BAND_SOURCE_LEARNED,
    CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC,
    CLASSIFIER_VERSION,
    CONF_ENSEMBLE_ENABLED,
    CONF_FETCH_INTERVAL,
    CONF_QUANTILES_ENABLED,
    CONF_RECOMPUTE_INTERVAL,
    CONF_SCOREBOARD_ENABLED,
    CONF_SCOREBOARD_WINDOW_DAYS,
    CONF_SITE,
    CORRECTION_SOURCE_ALL,
    CORRECTION_SOURCE_BOTH,
    CORRECTION_SOURCE_DAY_AHEAD,
    CORRECTION_SOURCE_DAY_AHEAD_INTRADAY,
    CORRECTION_SOURCE_INTRADAY,
    CORRECTION_SOURCE_NONE,
    CORRECTION_SOURCE_SHADEMAP,
    CORRECTION_SOURCE_SHADEMAP_DAY_AHEAD,
    DATA_KEY_BAND_SOURCE,
    DATA_KEY_BAND_SOURCE_BY_DAY,
    DATA_KEY_BIAS_CELLS,
    DATA_KEY_CORRECTED_HOURLY_WH,
    DATA_KEY_CORRECTION_SOURCE,
    DATA_KEY_CURVE_AUDIT,
    DATA_KEY_DRIFT_MAE,
    DATA_KEY_ENERGY_TODAY_AC_P10,
    DATA_KEY_INTRADAY_SCALAR,
    DATA_KEY_LEARNER_STATUS,
    DATA_KEY_QUANTILE_CURVES,
    DATA_KEY_QUANTILE_CURVES_AC,
    DATA_KEY_RAW_HOURLY_WH,
    DATA_KEY_SCOREBOARD,
    DAY_AHEAD_BIAS_NEUTRAL,
    DAY_AHEAD_BIAS_RESEED_N,
    DEFAULT_ENSEMBLE_ENABLED,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_QUANTILES_ENABLED,
    DEFAULT_SCOREBOARD_ENABLED,
    DEFAULT_SCOREBOARD_WINDOW_DAYS,
    DOMAIN,
    ENSEMBLE_FACTOR_MAX,
    ENSEMBLE_FACTOR_MIN,
    ENSEMBLE_FETCH_INTERVAL_S,
    ENSEMBLE_MIN_DET_GHI,
    ENSEMBLE_MIN_MEMBERS,
    FETCH_INTERVAL_SECONDS,
    FORECAST_DAYS,
    FORECAST_RESP_KEY_P10,
    FORECAST_RESP_KEY_P50,
    FORECAST_RESP_KEY_P90,
    HEADLINE_REVISION_THRESHOLD_KWH,
    INTRADAY_MAX_STEP_PER_TICK,
    INTRADAY_MIN_MODELED_WH,
    INTRADAY_MIN_SUN_ELEVATION_DEG,
    INTRADAY_NEUTRAL,
    INTRADAY_TRAILING_WINDOW_MINUTES,
    ISSUE_CONFIG_CHANGED_BIAS_RESEED,
    ISSUE_FAST_LEARNER_DISABLED,
    ISSUE_SLOW_LEARNER_DISABLED,
    LEARNER_LAYER_DAY_AHEAD,
    LEARNER_LAYER_FAST,
    LEARNER_LAYER_SLOW,
    LEARNER_STATUS_ACTIVE,
    LEARNER_STATUS_COLD_START,
    LEARNER_STATUS_DISABLED_BY_DRIFT,
    LEARNER_STATUS_FROZEN,
    LEARNER_STATUS_OFF,
    OPEN_METEO_URL,
    RECOMPUTE_INTERVAL_SECONDS,
    RLS_MIN_SAMPLES,
    SENSOR_MEASURED_DC_TOTAL,
    SLOT_HOURS,
    SLOT_MINUTES,
    STATUS_CACHED,
    STATUS_FRESH,
    STATUS_PHYSICS_FALLBACK,
    STATUS_UNAVAILABLE,
)
from .core import (
    BiasState,
    DriftState,
    ForecastResult,
    InverterCalState,
    IssuedSnapshot,
    LearnerConfig,
    LearnerHooks,
    PlaneHourlyModeled,
    QuantileBands,
    QuantileState,
    ScoreboardState,
    ShademapState,
    SiteConfig,
    WeatherSeries,
    clearsky,
    compute_forecast,
    electrical,
    solpos,
)
from .core import bias as bias_mod
from .core import bootstrap_build as bootstrap_build_mod
from .core import (
    ensembleband as ensembleband_mod,
)
from .core import (
    inverter_cal as inverter_cal_mod,
)
from .core import (
    quantiles as quantiles_mod,
)
from .core import (
    shademap as shademap_mod,
)
from .core import (
    shadeprofile as shadeprofile_mod,
)
from .core.intraday import censored_sample, reference_power
from .core.time_axis import UTC_HOUR_SLOT_OFFSETS, complete_utc_hours
from .fetcher import (
    FetchError,
    OpenMeteoFetcher,
    build_params,
    parse_ensemble,
)
from .store import ForecastStore, _empty_curve_audit

_LOGGER = logging.getLogger(__name__)

# The three published AC day-headline keys, indexed by day offset (today=0) —
# the values whose significant revisions the curve audit counts (SPEC §14.4).
_HEADLINE_KEYS_AC = (
    "energy_today_kwh_ac",
    "energy_tomorrow_kwh_ac",
    "energy_d2_kwh_ac",
)


# ---------------------------------------------------------------------------
# Duck-typed sample container handed to core/bias.py. The bias contract only
# requires attribute access (SPEC §9.5: "may realise it as a frozen dataclass");
# the coordinator builds these so the two owners share only the const tunables.
# (The nightly ``_DayAheadSample`` sibling lives in ``_nightly.py``.)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _IntradaySample:
    """One trailing-window observation for the intraday scalar (k_c space)."""

    at: datetime
    measured_kc: float
    modeled_kc: float
    modeled_wh: float


def _measured_power_rows(rows: Iterable[Mapping[str, Any]] | None) -> list[tuple[datetime, float]]:
    """Reduce one entity's short-term stat rows to ``[(utc_time, mean_w)]`` (pure).

    Used by the A7 intraday ring re-arm: ``start`` is disambiguated via
    ``_stat_row_datetime`` (epoch SECONDS from the in-process
    ``statistics_during_period`` API vs. MS from the WebSocket layer — the
    historical epoch bug, mirrored from ``_actuals``). Rows without a usable
    ``mean`` or an unparseable ``start`` are dropped. Never raises.
    """
    out: list[tuple[datetime, float]] = []
    for row in rows or ():
        mean = row.get("mean")
        if mean is None:
            continue
        ts = _stat_row_datetime(row.get("start"))
        if ts is None:
            continue
        out.append((ts, float(mean)))
    return out


class BalconySolarCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Fetch + physics + learners + degradation ladder for the balcony PV."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        *,
        fetcher: OpenMeteoFetcher,
        store: ForecastStore,
    ) -> None:
        cfg = {**entry.data, **entry.options}
        recompute_s = int(cfg.get(CONF_RECOMPUTE_INTERVAL, RECOMPUTE_INTERVAL_SECONDS))
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            # Bind the coordinator to its config entry explicitly (deprecated
            # implicit inference removed by HA 2025.11/12; the declared minimum
            # HA in hacs.json needs this for the first-refresh call).
            config_entry=entry,
            update_interval=timedelta(seconds=recompute_s),
        )
        self.entry = entry
        self._fetcher = fetcher
        self._store = store
        self._weather = WeatherCache(fetch_interval=timedelta(
            seconds=int(cfg.get(CONF_FETCH_INTERVAL, FETCH_INTERVAL_SECONDS))
        ))
        self._site = SiteConfig.from_dict(cfg[CONF_SITE])
        # Shade pooling is READ-TIME (SPEC §9.2): every plane's learning is stored
        # under its OWN channel forever; grouped planes are pooled only when the
        # forecast/diagram reads the map, so grouping stays fully reversible. The
        # pool membership is derived on demand from PlaneConfig.shade_channel +
        # the live ShademapState (see _build_shade_pool_map), never cached.

        # Resolved kill switches (options-flow). Rebuilt on every reload.
        self._learner_config = LearnerConfig.from_dict(cfg)

        # --- Skill scoreboard config (v0.4, SPEC §15) --------------------
        # Enable flag + rolling-window length, from the options flow (defaults
        # from const).
        self._scoreboard_enabled = bool(
            cfg.get(CONF_SCOREBOARD_ENABLED, DEFAULT_SCOREBOARD_ENABLED)
        )
        self._scoreboard_window_days = int(
            cfg.get(CONF_SCOREBOARD_WINDOW_DAYS, DEFAULT_SCOREBOARD_WINDOW_DAYS)
        )

        # --- Quantile bands (v0.4, SPEC §11) -----------------------------
        # Historical-simulation P10/P50/P90 bands, enable flag from the options
        # flow (default ON; kill switch is BooleanSelector).
        self._quantiles_enabled = bool(
            cfg.get(CONF_QUANTILES_ENABLED, DEFAULT_QUANTILES_ENABLED)
        )

        # --- Ensemble-weather uncertainty bands (v0.16, SPEC §11.3) ------------
        # Opt-in (default OFF). When ON, an ensemble spread is folded into the
        # learned bands by envelope-max; the ensemble is NEVER load-bearing and
        # is cached in memory only (not persisted). All state below is transient.
        self._ensemble_enabled = bool(
            cfg.get(CONF_ENSEMBLE_ENABLED, DEFAULT_ENSEMBLE_ENABLED)
        )
        # Last-good raw ensemble payload + its own fetch-scheduler anchor (the
        # ensemble runs on ENSEMBLE_FETCH_INTERVAL_S, independent of the main
        # fetch cadence). Both stay None until a first successful ensemble fetch.
        self._ensemble_raw: dict | None = None
        self._ensemble_fetched_at: datetime | None = None
        # Parsed ensemble cache keyed by payload OBJECT IDENTITY (mirrors
        # WeatherCache.weather): parsing is pure, so a stable payload is parsed once.
        self._ensemble_cache: tuple[dict, dict[str, list[float]]] | None = None
        # Per-hour (f10, f90) relative-spread factors, recomputed every cycle
        # against the CURRENT deterministic weather; None when unavailable.
        self._ensemble_factors: dict[str, tuple[float, float]] | None = None
        self._result_provenance: tuple[ForecastResult, dict[str, str]] | None = None
        self._result_reference_context: tuple[ForecastResult, dict[datetime, float], WeatherSeries] | None = None
        self._result_correction_context: tuple[ForecastResult, ShademapState | None, dict[str, Any]] | None = None
        # Which source shaped TODAY's band slots (const BAND_SOURCE_*), for the
        # P10/P90 sensors' ``band_source`` attribute. Recomputed per hooks build.
        self._band_source: str = BAND_SOURCE_LEARNED
        # Per-LOCAL-day band-provenance counts (SCT-4), recomputed per hooks build.
        self._band_source_by_day: dict[str, dict[str, int]] = {}
        # Curve audit (SPEC §14.4): the persisted revision counters (loaded
        # lazily from the store on first use) + the RAM-only per-date baseline
        # the next tick compares against. The baseline is deliberately NOT
        # persisted: after a restart the first tick re-seeds it, so a restart
        # can never fabricate a revision.
        self._curve_audit: dict[str, Any] | None = None
        self._curve_audit_baseline: dict[str, dict[int, float]] = {}

        self._unsub_nightly: Callable[[], None] | None = None

        # Serialises the nightly training job against the in-process
        # ``run_bootstrap`` action (SPEC §12.2): both mutate the persisted learner
        # state, so the nightly wrapper and the bootstrap handler acquire this
        # ONE lock. A second concurrent ``run_bootstrap`` sees ``locked()`` and
        # is rejected with a clear ServiceValidationError (see _bootstrap.py).
        self._operations = LearnerOperations()
        self._bootstrap_lock = self._operations.lock

        # --- FAST learner: transient intraday state (NEVER persisted) -------
        # Re-init to 1.0 on construction => on every HA restart / reload the
        # scalar starts neutral (SPEC §9.4).
        self._intraday_scalar: float = INTRADAY_NEUTRAL
        # Trailing ring of measured-vs-modeled samples (k_c space), one per
        # tick where a usable measurement + non-trivial modeled energy exist.
        self._intraday_samples: deque[_IntradaySample] = deque()
        # One-shot guard for the A7 ring re-arm: after a restart/reload the ring
        # is empty, so the scalar would stay neutral for the whole trailing
        # window (>=2 h correction blackout, SCT-2). We reconstruct the ring once
        # from recorder stats + the last forecast curve on the first tick that
        # has a curve to reference; the flag stops any refill after that (the
        # samples are re-derivable raw data, but re-armed exactly once).
        self._intraday_rearmed: bool = False
        # Correction source shaping the served curve this cycle.
        self._correction_source: str = CORRECTION_SOURCE_NONE

        # --- Persisted learner state (validate-and-clamp on load) -----------
        # Loaded lazily from the store on first refresh (store is async-loaded
        # before the coordinator is constructed in __init__.py setup).
        self._bias_state: BiasState = BiasState()
        self._shademap_state: ShademapState = ShademapState()
        self._drift_state: DriftState = DriftState()
        # Skill-scoreboard rolling window (validate-and-clamp on load).
        self._scoreboard_state: ScoreboardState = ScoreboardState()
        self._scoreboard_state_needs_save = False
        # Quantile relative-error ring (validate-and-clamp on load).
        self._quantile_state: QuantileState = QuantileState()
        # Inverter DC->AC efficiency site calibration (AC-side Phase 3): a single
        # learned eta_inv, validate-and-clamp on load. Neutral until the nightly
        # AC-meter calibration folds enough eligible hours (never load-bearing).
        self._inverter_cal_state: InverterCalState = InverterCalState()
        self._learner_states_loaded = False

        # --- Learning visibility (0.23.1, SPEC §10) --------------------------
        # Which label gate discarded the LAST actuals read (set by
        # _actuals.async_read_actuals; None == the day was accepted), and the
        # last measurement-channel presence check. Both transient: the durable
        # half lives in the store's learning-health section.
        self._last_actuals_dropout: dict[str, Any] | None = None
        self._channel_health: dict[str, Any] = {"available": False}

        # Collapse detector: the frozen local date is persisted in DriftState
        # (collapse_frozen_date) so a mid-day restart keeps the freeze; there is
        # no transient copy here (SPEC §9.8).

        # Last computed ForecastResult (for the nightly per-plane snapshot).
        self._last_result: ForecastResult | None = None

        # Per-slot day-ahead (RLS θ) factor of the LAST engine pass, keyed by the
        # slot.start datetimes ``_last_result`` is aligned to. Cached so the
        # intraday sampler can reference the θ-corrected modeled curve (the served
        # curve minus the intraday scalar), not pure raw — otherwise θ and the
        # intraday scalar would double-correct the same morning error (A2). Empty
        # when the day-ahead layer is inactive => the sampler falls back to raw,
        # matching the served curve (which then carries no θ either).
        self._day_factor: dict[datetime, float] = {}

        # --- Shade-profile diagram selection (SPEC §17) ---------------------
        # Which module/plane + local date the shade-profile sensor renders. The
        # select entity owns the persisted module (RestoreEntity) and pushes it
        # here; the date entity always defaults to today (not restored). None =>
        # the front plane / today. Transient here; recomputed on demand by
        # build_shade_profile (pure geometry, no weather), memoised below.
        self._shade_profile_module: str | None = None
        self._shade_profile_date: date | None = None
        # Memo of the last built profile: (cache_key, result). The profile is a
        # pure function of (module, date, slow-active, shademap object), so it is
        # rebuilt only when one of those changes — not on every 15-min tick.
        self._shade_profile_cache: tuple[tuple, dict[str, Any]] | None = None

    # Compatibility views for existing adapters/tests. WeatherCache is the
    # sole state owner; these properties never cache or lazily create state.
    @property
    def _fetch_interval(self) -> timedelta:
        return self._weather.fetch_interval

    @_fetch_interval.setter
    def _fetch_interval(self, value: timedelta) -> None:
        self._weather.fetch_interval = value

    @property
    def _last_fetched_at(self) -> datetime | None:
        return self._weather.fetched_at

    @_last_fetched_at.setter
    def _last_fetched_at(self, value: datetime | None) -> None:
        self._weather.fetched_at = value

    @property
    def _last_attempt_at(self) -> datetime | None:
        return self._weather.attempted_at

    @_last_attempt_at.setter
    def _last_attempt_at(self, value: datetime | None) -> None:
        self._weather.attempted_at = value

    @property
    def _last_fetch_ok(self) -> bool:
        return self._weather.fetch_ok

    @_last_fetch_ok.setter
    def _last_fetch_ok(self, value: bool) -> None:
        self._weather.fetch_ok = value

    @property
    def _last_error(self) -> str | None:
        return self._weather.last_error

    @_last_error.setter
    def _last_error(self, value: str | None) -> None:
        self._weather.last_error = value

    # ------------------------------------------------------------------
    # Live provenance (independent of the last update's success)
    # ------------------------------------------------------------------

    @property
    def weather_age_seconds_live(self) -> float | None:
        """Age of the last-good weather image right now, in seconds."""
        return self._weather.age_seconds(dt_util.utcnow())

    @property
    def forecast_provenance(self) -> dict[str, Any]:
        """Live availability and weather age, including failed refreshes."""
        available = self.last_update_success and bool(self.data)
        age = self.weather_age_seconds_live
        status = (self._status_for_age(timedelta(seconds=age))
                  if available and age is not None else STATUS_UNAVAILABLE)
        error = self._last_error
        if not self.last_update_success and error is None:
            exception = getattr(self, "last_exception", None)
            error = str(exception) if exception is not None else None
        return {
            "available": available, "source_status": status,
            "degraded": status != STATUS_FRESH,
            "weather_age_seconds": age, "last_error": error,
        }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def async_prime_from_store(self) -> None:
        """Adopt the last-good payload + persisted learner state (warm start).

        Learner state is validate-and-clamp: a corrupt/absent blob yields a
        neutral state (BiasState/ShademapState/DriftState empty), never an
        exception (SPEC §9.8). The intraday scalar is deliberately NOT loaded
        (transient, re-init 1.0).
        """
        self._load_learner_states()
        _channel_health.reconcile_eta_source(self, self._inverter_cal_source())
        # A user who re-enabled a drift-auto-disabled layer via the options flow
        # triggers a full reload; clearing the stale disable flag is gated on a
        # real OFF->ON option transition inside rebuild_learner_config (a plain
        # restart with the option untouched keeps the flag, SPEC §9.8).
        self.rebuild_learner_config()
        # A forecast-relevant config change (planes/albedo/AC limits) invalidates
        # the geometry the day-ahead bias cells were learned against: re-open them
        # for fast re-adaptation (A4/FOR-4). Runs on every setup AND options reload
        # (both re-enter this method); a first start just records the fingerprint.
        self._reconcile_config_fingerprint()
        _nightly.reconcile_drift_learning_basis(self)

        self._weather.restore(
            self._store.get_last_payload(), request_key=self._weather_request_key(),
        )
        if self._weather.fetched_at is not None:
            _LOGGER.debug(
                "Primed forecast from stored payload fetched at %s", self._weather.fetched_at,
            )

    def _load_learner_states(self) -> None:
        """Load BiasState / ShademapState / DriftState from the store (once).

        Each getter is expected to already validate-and-clamp; we additionally
        guard the whole load so a store without the v2 getters (older schema in
        flight) or any unexpected error can never crash setup (SPEC §16.4).
        """
        if self._learner_states_loaded:
            return
        try:
            self._bias_state = self._store.get_bias_state()
            self._shademap_state = self._store.get_shademap_state()
            self._drift_state = self._store.get_drift_state()
        except AttributeError:
            # Store schema v2 not present yet: stay on neutral in-memory state.
            _LOGGER.debug("Store has no learner-state getters; using neutral state")
        except Exception:  # pragma: no cover - defensive, never crash setup
            _LOGGER.warning("Could not load learner state; using neutral", exc_info=True)
        # v3 scoreboard ring (independently guarded: a v2 store has no getter).
        try:
            self._scoreboard_state = self._store.get_scoreboard_state()
        except AttributeError:
            _LOGGER.debug("Store has no scoreboard getter; using empty state")
        except Exception:  # pragma: no cover - defensive, never crash setup
            _LOGGER.warning(
                "Could not load scoreboard state; using empty", exc_info=True
            )
        # v3 quantile ring (independently guarded: a v2 store has no getter).
        try:
            self._quantile_state = self._store.get_quantile_state()
        except AttributeError:
            _LOGGER.debug("Store has no quantile getter; using empty state")
        except Exception:  # pragma: no cover - defensive, never crash setup
            _LOGGER.warning(
                "Could not load quantile state; using empty", exc_info=True
            )
        # Inverter-efficiency calibration (AC-side Phase 3, independently guarded:
        # a pre-Phase-3 store has no getter -> stay on the neutral in-memory state).
        try:
            self._inverter_cal_state = self._store.get_inverter_cal_state()
            self._bind_legacy_inverter_calibration()
        except AttributeError:
            _LOGGER.debug("Store has no inverter-cal getter; using neutral state")
        except Exception:  # pragma: no cover - defensive, never crash setup
            _LOGGER.warning(
                "Could not load inverter calibration; using neutral", exc_info=True
            )
        self._learner_states_loaded = True

    def rebuild_learner_config(self) -> None:
        """Re-resolve kill switches. A drift auto-disable is cleared ONLY when
        the user actually re-enables the layer (persisted option transition
        False -> True) — a restart/reload with the option untouched keeps the
        flag and the repair issue (SPEC §9.8: disabled until the user re-enables).

        UX: with the option still ON, the user clears an auto-disable by
        toggling the layer OFF and then ON again in the options flow (each toggle
        reloads the entry, driving the recorded transition).
        """
        cfg = {**self.entry.data, **self.entry.options}
        self._learner_config = LearnerConfig.from_dict(cfg)
        drift = self._drift_state
        changed = False

        day_ahead_reenabled = (
            self._learner_config.day_ahead_enabled
            and drift.day_ahead_option_seen is False
        )
        slow_reenabled = (
            self._learner_config.slow_enabled and drift.slow_option_seen is False
        )
        slow_basis_changed = (
            drift.slow_option_seen is not None
            and drift.slow_option_seen != self._learner_config.slow_enabled
        )
        day_ahead_basis_changed = (
            drift.day_ahead_option_seen is not None
            and drift.day_ahead_option_seen
            != self._learner_config.day_ahead_enabled
        )
        if day_ahead_reenabled and (
            drift.day_ahead_disabled or drift.fast_disabled
        ):
            drift = _replace_drift(
                drift,
                day_ahead_disabled=False,
                day_ahead_loss_streak=0,
                fast_disabled=False,
                fast_loss_streak=0,
            )
            self._delete_repair_issue(ISSUE_FAST_LEARNER_DISABLED)
            changed = True
        if slow_reenabled and drift.slow_disabled:
            drift = _replace_drift(drift, slow_disabled=False, slow_loss_streak=0)
            self._delete_repair_issue(ISSUE_SLOW_LEARNER_DISABLED)
            changed = True

        if (
            drift.fast_option_seen != self._learner_config.fast_enabled
            or drift.slow_option_seen != self._learner_config.slow_enabled
            or drift.day_ahead_option_seen
            != self._learner_config.day_ahead_enabled
        ):
            drift = _replace_drift(
                drift,
                fast_option_seen=self._learner_config.fast_enabled,
                slow_option_seen=self._learner_config.slow_enabled,
                day_ahead_option_seen=self._learner_config.day_ahead_enabled,
            )
            changed = True

        if slow_basis_changed:
            # A new Slow basis invalidates both attribution legs: Slow is now a
            # different challenger and Day-ahead is evaluated on a different
            # reference curve. Never let an old six-day streak condemn the new
            # stack on its first sample.
            drift = _replace_drift(
                drift,
                slow_loss_streak=0,
                day_ahead_loss_streak=0,
                fast_loss_streak=0,
                loss_evidence={},
            )
            changed = True
        elif day_ahead_basis_changed:
            drift = _replace_drift(
                drift,
                day_ahead_loss_streak=0,
                fast_loss_streak=0,
                loss_evidence=_nightly.without_loss_evidence(drift.loss_evidence, LEARNER_LAYER_DAY_AHEAD),
            )
            changed = True

        self._drift_state = drift
        if slow_basis_changed:
            # Slow-only is the feature curve theta is trained against. Preserve
            # its estimate but reopen RLS adaptation when that basis enters or
            # leaves the served stack.
            self._bias_state = bias_mod.reseed_day_ahead_bias(
                self._bias_state, n_cap=DAY_AHEAD_BIAS_RESEED_N
            )
            self._persist_bias_state()
        if slow_basis_changed or day_ahead_basis_changed:
            # Quantile residuals are defined against the corrected issued
            # curve; never mix rings from two different correction stacks.
            self._quantile_state = QuantileState()
            self._persist_quantile_state()
        if changed:
            self._drift_state = _replace_drift(self._drift_state, version=2)
            self._persist_drift_state()

    @owned_operation(mutate=True)
    async def async_import_bootstrap(self, data: dict) -> dict:
        """Ingest an offline backfill bootstrap (SPEC §12.5).

        Delegates schema validation, clamping, the site-signature check and the
        n-credit cap to ForecastStore.import_bootstrap (which also pushes a
        rollback snapshot), then re-syncs the in-memory learner state from the
        store — the one-shot _load_learner_states guard would otherwise serve
        the stale pre-import state until the next restart — and recomputes so the
        imported shademap shapes the very next served curve. Raises ValueError on
        a schema / site mismatch (the service layer maps it to
        ServiceValidationError).
        """
        self._store.import_bootstrap(
            data, expected_signature=self._site_signature()
        )  # may raise ValueError
        self._bias_state = self._store.get_bias_state()
        self._shademap_state = self._store.get_shademap_state()
        self._quantile_state = self._store.get_quantile_state()
        summary = {
            "bias_cells": len(self._bias_state.cells),
            "shademap_channels": len(self._shademap_state.channels),
            "shademap_bins": sum(
                len(b) for b in self._shademap_state.channels.values()
            ),
            "quantile_bins": len(self._quantile_state.bins),
        }
        await self.async_request_refresh()
        return summary

    def get_shademap_state(self) -> ShademapState:
        """Current in-memory shademap for the dump_shademap polar diagnostic."""
        self._load_learner_states()
        return self._shademap_state

    # ------------------------------------------------------------------
    # Shade groups: read-time pool membership (SPEC §9.2)
    # ------------------------------------------------------------------

    def _build_shade_pool_map(
        self, state: ShademapState
    ) -> dict[str, tuple[str, ...]]:
        """Build ``{plane.name: pool}`` for READ-TIME shade pooling (SPEC §9.2).

        Storage is always per plane (one channel per plane, keyed by name);
        pooling happens only here, at read time, so grouping stays reversible.
        For a plane ``p`` with group ``g = p.shade_channel`` the pool is:

          * the OWN channels of every plane sharing that group (their per-plane
            names — for an ungrouped plane that is just ``(p.name,)``), PLUS
          * the group channel ``g`` itself as a LEGACY evidence source, but ONLY
            when ``g`` is actually present in ``state`` AND ``g`` is not one of
            the member plane names. That branch catches a group channel produced
            by the earlier v0.12.0 merge migration: its already-pooled evidence
            must keep counting until it is diluted away by live per-plane data.

        Depends on the LIVE state (the legacy source is added only when the group
        channel exists), so it is rebuilt at read/bind time, never cached.

        Reversibility caveat: the per-plane learning (since v0.13) is always
        preserved when a group is dissolved, but a pre-v0.13 merged group channel
        ``g`` (named after the group, not any member) is then orphaned — no plane
        reads it once its members no longer share ``g`` — so its evidence becomes
        unreadable (recoverable via the ``rollback_learners`` service or by
        re-grouping the members under the same name).
        """
        planes = self._site.planes
        channels = getattr(state, "channels", None) or {}
        members: dict[str, list[str]] = {}
        for p in planes:
            members.setdefault(p.shade_channel, []).append(p.name)
        pool_map: dict[str, tuple[str, ...]] = {}
        for p in planes:
            g = p.shade_channel
            names = members[g]
            pool = list(names)
            # Legacy merged group channel: keep counting its evidence, but never
            # when g is already one of the member plane names (no double count).
            if g in channels and g not in names:
                pool.append(g)
            pool_map[p.name] = tuple(pool)
        return pool_map

    # ------------------------------------------------------------------
    # Shade-profile diagram (sun path vs learned shade) — SPEC §17
    # ------------------------------------------------------------------

    def shade_profile_plane_names(self) -> list[str]:
        """Module/plane names selectable for the shade-profile diagram."""
        return [p.name for p in self._site.planes]

    def shade_profile_labels(self) -> dict[str, str]:
        """Stable module IDs mapped to editable presentation labels."""
        return {p.name: p.label for p in self._site.planes}

    @property
    def shade_profile_module(self) -> str:
        """Selected shade-profile module.

        Falls back to the balcony's FRONT plane (the orientation the most planes
        share — the reference site's 115° modules M2/M3/…), not the first plane,
        so the diagram opens on a productive front module by default.
        """
        if self._shade_profile_module in self.shade_profile_plane_names():
            return self._shade_profile_module
        return shadeprofile_mod.default_module(self._site.planes)

    @property
    def shade_profile_date(self) -> date:
        """Selected shade-profile date (falls back to today, local calendar)."""
        return self._shade_profile_date or dt_util.as_local(dt_util.utcnow()).date()

    @callback
    def set_shade_profile_module(self, module: str) -> None:
        """Set the visualised module and refresh the diagram entities."""
        self._shade_profile_module = module
        self.async_update_listeners()

    @callback
    def set_shade_profile_date(self, day: date) -> None:
        """Set the visualised date and refresh the diagram entities."""
        self._shade_profile_date = day
        self.async_update_listeners()

    def _slow_active(self, *, frozen: bool) -> bool:
        return (
            self._learner_config.slow_enabled
            and not self._drift_state.slow_disabled
            and not frozen
            and any(self._shademap_state.channels.values())
        )

    def _day_ahead_active(self, *, frozen: bool) -> bool:
        return (
            self._learner_config.day_ahead_enabled
            and not self._drift_state.day_ahead_disabled
            and not self._drift_state.fast_disabled  # legacy v1 alias
            and not frozen
            and bool(self._bias_state.cells)
        )

    def _profile_shademap(self) -> ShademapState | None:
        """Learned shade state actually bound to the issued forecast."""
        if not getattr(self, "last_update_success", True) or (getattr(self, "data", None) or {}).get("status") in (
            STATUS_PHYSICS_FALLBACK, STATUS_UNAVAILABLE,
        ):
            return None
        context = getattr(self, "_result_correction_context", None)
        if context is not None and context[0] is self._last_result:
            return context[1]
        # A geometry preview can be requested before a forecast generation.
        return self._shademap_state if self._slow_active(frozen=self._slow_frozen()) else None

    def build_shade_profile(self) -> dict[str, Any]:
        """Sun-path + learned-shade profile for the current module/date selection.

        Pure geometry + shademap lookup (core/shadeprofile.py) over the selected
        plane's config for the selected local date; no weather, never raises.
        Returns an empty dict when no plane is configured or the selected module
        has vanished (renamed away).

        The learned shademap is blended in ONLY when the slow learner is active
        during the published forecast generation. The diagram uses static
        shading when the layer is off, frozen or the forecast is unavailable.
        The memo key includes the issued shademap object.
        """
        module = self.shade_profile_module
        plane = self._site.plane_by_name(module)
        if plane is None:
            return {}
        self._load_learner_states()
        shademap = self._profile_shademap()
        day = self.shade_profile_date
        key = (module, day.isoformat(), id(shademap))
        cache = self._shade_profile_cache
        if cache is not None and cache[0] == key:
            return cache[1]
        result = self._compute_shade_profile(module, plane, day, shademap)
        self._shade_profile_cache = (key, result)
        return result

    def build_shade_profile_for(self, module: str, day: date) -> dict[str, Any]:
        """Sun-path + learned-shade profile for an EXPLICIT module/date pair.

        The on-demand analysis path behind the ``get_shade_profile`` service (the
        card's comparison-date overlay): the SAME pure compute + read-time pool
        map as :meth:`build_shade_profile`, but for a module/date the operator
        asks for WITHOUT changing the coordinator's current selection. Computed
        UNCACHED — the primary diagram memo (:attr:`_shade_profile_cache`) is a
        single slot, so an ad-hoc comparison query must never evict the live
        selection's entry. Returns an empty dict when ``module`` is not a
        configured plane. Never raises.
        """
        plane = self._site.plane_by_name(module)
        if plane is None:
            return {}
        self._load_learner_states()
        return self._compute_shade_profile(module, plane, day, self._profile_shademap())

    def _compute_shade_profile(
        self, module: str, plane: Any, day: date, shademap: ShademapState | None
    ) -> dict[str, Any]:
        """Pure (unmemoised) shade-profile compute for one module/date/plane.

        Shared by :meth:`build_shade_profile` (memoised, current selection) and
        :meth:`build_shade_profile_for` (uncached, ad-hoc query) so the two can
        never diverge. The learned shademap is blended in only when the slow
        learner is active in the served generation. An empty state yields
        the static-only shading. Storage is per plane: the module's OWN channel is its name; the read POOL adds its
        group siblings (+ any legacy group channel), so the main curve is the
        pooled tau the forecast applies and the individual channel rides along as
        a comparison view (SPEC §9.2).
        """
        if shademap is None:
            shademap = ShademapState()
        pool = self._build_shade_pool_map(shademap).get(module, (module,))
        tz = dt_util.get_time_zone(self.hass.config.time_zone) or UTC
        profile = shadeprofile_mod.compute_shade_profile(
            plane=plane,
            shademap=shademap,
            channel=module,
            pool=pool,
            latitude=self._site.latitude,
            longitude=self._site.longitude,
            day=day,
            tz=tz,
        )
        profile["display_name"] = plane.label
        return profile

    def _site_signature(self) -> str:
        """Semantic bootstrap digest shared with the pure backfill core.

        A single implementation prevents the import and emitter from drifting.
        """
        return bootstrap_build_mod.site_signature(self._site)

    def _config_fingerprint(self) -> str:
        """Shared semantic identity; preserve the historical coordinator seam."""
        from .core.config_fingerprint import site_fingerprint

        return site_fingerprint(self._site, classifier_version=CLASSIFIER_VERSION)

    def _reconcile_config_fingerprint(self) -> None:
        """Re-seed the day-ahead bias when the forecast-relevant config changed.

        Compares the live :meth:`_config_fingerprint` against the one stored when
        the cells were last learned. A store without a fingerprint (fresh install
        or the first run after this feature landed) just records the current one —
        an existing install is NOT punished by the feature's introduction (the
        cells were legitimately learned against the current config). A DIFFERING
        fingerprint re-opens every cell for fast re-adaptation
        (:func:`bias.reseed_day_ahead_bias`, cap DAY_AHEAD_BIAS_RESEED_N),
        persists the new fingerprint, logs INFO and raises a repair issue so the
        operator can re-run the offline bootstrap or reset. Best-effort: a store
        lacking the fingerprint getter/setter (older schema in flight) is skipped.
        """
        getter = getattr(self._store, "get_config_fingerprint", None)
        setter = getattr(self._store, "set_config_fingerprint", None)
        if getter is None or setter is None:
            return
        try:
            stored = getter()
            current = self._config_fingerprint()
        except Exception:  # pragma: no cover - defensive, never crash setup
            _LOGGER.debug("Config fingerprint reconcile failed", exc_info=True)
            return
        if stored is None:
            # First start / pre-fingerprint store: record, never re-seed.
            setter(current)
            return
        if stored == current:
            return
        # Config changed: re-open the bias cells so learning re-accelerates.
        cells_before = len(self._bias_state.cells)
        self._bias_state = bias_mod.reseed_day_ahead_bias(
            self._bias_state, n_cap=DAY_AHEAD_BIAS_RESEED_N
        )
        self._persist_bias_state()
        # Quantile residuals are ratios against the old corrected feature
        # geometry. Serving them on the new basis would preserve a stale error
        # distribution precisely while theta is adapting to remove it.
        self._quantile_state = QuantileState()
        self._persist_quantile_state()
        # Drift diagnostics, loss verdicts and the collapse freeze all depend
        # on comparisons against the old forecast basis. Keep disable flags
        # because re-enabling a layer requires an explicit option transition.
        self._drift_state = _replace_drift(
            self._drift_state,
            daily_mae={},
            slow_loss_streak=0,
            day_ahead_loss_streak=0,
            fast_loss_streak=0,
            loss_evidence={},
            collapse_frozen_date=None,
            version=2,
        )
        self._persist_drift_state()
        setter(current)
        _LOGGER.info(
            "Forecast-relevant config changed (fingerprint %s -> %s); re-seeded "
            "%d day-ahead bias cell(s) (n capped at %d, covariance re-opened) so "
            "learning re-accelerates against the new geometry",
            stored,
            current,
            cells_before,
            DAY_AHEAD_BIAS_RESEED_N,
        )
        self._raise_repair_issue(ISSUE_CONFIG_CHANGED_BIAS_RESEED)

    @callback
    def async_start_nightly_job(self) -> None:
        """Schedule the idempotent 01:30-local snapshot / training job."""
        self._unsub_nightly = async_track_time_change(
            self.hass,
            self._async_nightly_job,
            hour=_NIGHTLY_HOUR,
            minute=_NIGHTLY_MINUTE,
            second=0,
        )

    @callback
    def async_start_panel_observer(self) -> None:
        from ._panel_weather import PanelWeatherObserver
        observer = getattr(self, "_panel_weather", None)
        if observer is None:
            observer = self._panel_weather = PanelWeatherObserver(self)
        observer.start()

    async def async_startup_catchup(self) -> None:
        """Run the nightly training/guard for any day missed while HA was down.

        If HA was offline at 01:30 (updates commonly run at night), that night's
        job never fired and the day is lost to training/drift/collapse. The
        nightly job's own catch-up sweep is date-keyed and idempotent, so running
        it once on startup safely backfills up to NIGHTLY_CATCHUP_MAX_DAYS of
        missed closed days (coordinator:704). Never fatal.
        """
        try:
            await self._async_nightly_job()
        except Exception:  # pragma: no cover - startup best-effort
            _LOGGER.warning("Startup catch-up sweep failed", exc_info=True)

    @callback
    def async_schedule_channel_health_check(self) -> None:
        """Check the measurement channels once HA is up (SPEC §10, 0.23.1).

        NOT hooked into :meth:`_reconcile_config_fingerprint`, deliberately, for
        two reasons. (1) Timing: the fingerprint reconcile runs inside
        ``async_prime_from_store`` — before the first refresh and, at a cold HA
        boot, typically before the inverter integration has registered its
        entities, so every restart would raise a false "channel missing" alarm.
        (2) Trigger: the fingerprint covers the FORECAST-relevant geometry, and
        ``actual_entity`` is deliberately not part of it (swapping a sensor id
        must not re-seed the bias cells) — so it fires on the wrong changes and
        misses the right one.

        Running it from entry setup covers both required moments instead: a
        config change reloads the entry (``_async_reload_entry``), so setup — and
        this check — runs again. While HA is still starting we defer to
        EVENT_HOMEASSISTANT_STARTED so the source integration has had its turn.

        The deferred unsub is dropped once the event has fired: HA's
        ``_OneTimeListener`` removes itself before invoking the callback
        (core.py) and nulls its own handle, so a SECOND call of the same unsub —
        which is exactly what a plain ``async_on_unload(async_listen_once(...))``
        does on the next unload/reload — hits ``EventBus._async_remove_listener``
        with a listener that is no longer in the list and logs
        "Unable to remove unknown job listener" as an ERROR with traceback. That
        would fire on the very path this tranche's repair card recommends
        (cold boot -> card -> reconfigure -> entry reload). Guarding the unsub
        keeps the unload path clean (an entry unloaded BEFORE HA finished
        starting still detaches the listener) without the bogus second removal.
        """
        if self.hass.state is CoreState.running:
            self.async_check_actual_channels()
            return

        fired = False

        @callback
        def _on_started(_event: Event) -> None:
            nonlocal fired
            fired = True
            self.async_check_actual_channels()

        unsub = self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STARTED, _on_started
        )

        @callback
        def _detach_if_pending() -> None:
            if not fired:
                unsub()

        self.entry.async_on_unload(_detach_if_pending)

    @callback
    def async_check_actual_channels(self) -> dict[str, Any]:
        """Verify every configured ``actual_entity`` exists; raise/clear issue."""
        return _channel_health.check_actual_channels(self)

    def _record_actuals_outcome(self, day: date, *, accepted: bool) -> None:
        """Fold one nightly actuals read into the persisted discard streak."""
        _channel_health.record_actuals_outcome(self, day, accepted=accepted)

    def learning_health_summary(self) -> dict[str, Any]:
        """Persisted discard-streak state for the diagnostics dump (SPEC §14.6)."""
        return _channel_health.learning_health_summary(self)

    @callback
    def async_shutdown_extra(self) -> None:
        """Cancel the nightly listener + drop the transient scalar (unload)."""
        if self._unsub_nightly is not None:
            self._unsub_nightly()
            self._unsub_nightly = None
        observer = getattr(self, "_panel_weather", None)
        if observer is not None:
            observer.stop()
        # Reset the transient FAST-learner state so a reload starts neutral
        # (the intraday scalar is never persisted, SPEC §9.4).
        self._intraday_scalar = INTRADAY_NEUTRAL
        self._intraday_samples.clear()

    async def async_stop(self, *, failed_setup: bool = False) -> None:
        """Join entry work before the final write; no task may outlive its store."""
        self.async_shutdown_extra()
        await self._operations.close()
        if failed_setup:
            await self._store.async_flush_pending()
        else:
            await self._store.async_flush()

    # ------------------------------------------------------------------
    # Update cycle (recompute every tick; fetch on the slower timer)
    # ------------------------------------------------------------------

    @owned_operation()
    async def _async_update_data(self) -> dict[str, Any] | None:
        now = dt_util.utcnow()
        self._load_learner_states()
        if self._due_for_fetch(now):
            await self._async_try_fetch(now)

        weather = self._cached_weather()
        if weather is None or self._last_fetched_at is None:
            raise UpdateFailed(
                self._last_error or "No forecast weather available yet"
            )

        age = now - self._last_fetched_at
        status = self._status_for_age(age)
        if status == STATUS_UNAVAILABLE:
            raise UpdateFailed(
                f"Weather image too old ({age}); no forecast issued"
            )
        if not future_coverage(weather, now):
            # A restored image may predate the component validity check, and
            # even a once-good truncated horizon can expire before its age limit.
            raise UpdateFailed(
                "Cached weather has no usable future intervals; no forecast issued"
            )

        # Ensemble-weather uncertainty (v0.16, SPEC §11.3): opt-in. Runs AFTER the
        # main fetch/weather is confirmed, in its OWN guard — any failure/absence
        # degrades to the learned bands and the main degradation ladder above is
        # NEVER touched by ensemble state. OFF => factors stay None so the hooks
        # path is bit-identical to the pre-v0.16 build. ``getattr`` keeps a bare
        # (__new__-built) coordinator working.
        physics_only = status == STATUS_PHYSICS_FALLBACK
        if not physics_only and getattr(self, "_ensemble_enabled", False):
            await self._async_update_ensemble(now, weather)
        else:
            self._ensemble_factors = None

        # A7/SCT-2: one-shot re-arm of the intraday sample ring after a
        # restart/reload so the scalar does not spend the whole trailing window
        # neutral. The modeled side is read off the PREVIOUS tick's forecast
        # curve, so this fires on the first tick that has one (the second update),
        # BEFORE the live sampler below adds the current slot. The one-shot is
        # only SPENT once a real attempt is possible (fast learner on, weather
        # FRESH/CACHED), so a restart landing in a stale-weather window defers the
        # re-arm to the first fresh tick instead of wasting it. Best-effort: no
        # recorder stats => degrade to the previous neutral behaviour.
        fast_on = self._learner_config.fast_enabled
        if (not getattr(self, "_intraday_rearmed", False)
                and self._last_result is not None
                and fast_on
                and status in (STATUS_FRESH, STATUS_CACHED)):
            self._intraday_rearmed = True
            try:
                await self._async_rearm_intraday_ring(now, status)
            except Exception:  # pragma: no cover - best-effort, never fatal
                _LOGGER.debug("Intraday ring re-arm failed", exc_info=True)

        # FAST learner: refresh the intraday scalar from live actuals BEFORE the
        # engine pass; the engine applies it via hooks.slot_factor so the 15-min,
        # hourly and daily curves stay mutually consistent. Never fatal.
        if not physics_only:
            try:
                self._update_intraday_scalar(now)
            except Exception:  # pragma: no cover - learner never breaks the ladder
                _LOGGER.warning("Intraday-scalar tick failed; serving previous", exc_info=True)

        from . import _day_projection

        diagnostic = {"status": "projection_unavailable"}
        prefix = await _day_projection.prefix(self, now, status, diagnostic=diagnostic)
        previous_context = {
            name: getattr(self, name, None)
            for name in ("_result_provenance", "_result_inverter_eta",
                         "_result_reference_context", "_result_capture_context",
                         "_result_correction_context", "_result_trial_context")
        }
        try:
            result = await self._compute(weather, now, physics_only=physics_only)
        except Exception as err:  # pragma: no cover - engine owns correctness
            _LOGGER.exception("Forecast engine failed")
            raise UpdateFailed(f"Forecast engine error: {err}") from err

        try:
            data = self._build_data(result, dict(result.hourly_wh), now, status, age, track_revisions=False)
            # Fetch, executor work and data assembly can straddle the end of
            # the last usable interval. Check against the same clock we publish.
            issued_at = dt_util.utcnow()
            if not future_coverage(weather, issued_at):
                raise UpdateFailed(
                    "Cached weather has no usable future intervals at publication; no forecast issued"
                )
            self._track_headline_revisions(data, now)
            data[DATA_KEY_CURVE_AUDIT] = self._curve_audit_summary(data, now, result)
        except Exception:
            # _compute binds the candidate context for data assembly. Restore
            # the last publication's references if this candidate is discarded.
            for name, context in previous_context.items():
                setattr(self, name, context)
            raise

        self._last_result = result
        self._correction_source = result.correction_source
        data[DATA_KEY_CORRECTION_SOURCE] = result.correction_source
        data["issued_at"] = _iso(issued_at)
        try:
            projection = _day_projection.project(self, data, prefix, issued_at)
            if projection is not None:
                data["day_projection_ac"] = projection
                diagnostic["status"] = "available"
        except Exception:
            diagnostic["status"] = "projection_error"
            _LOGGER.debug("AC day projection unavailable", exc_info=True)
        data["day_projection_status"] = diagnostic["status"]
        try:
            from . import _forecast_history

            _forecast_history.record(self, data)
        except Exception:
            _LOGGER.warning("Could not archive intraday revision", exc_info=True)
        return data

    async def _compute(
        self, weather, now: datetime, *, physics_only: bool = False,
    ) -> ForecastResult:
        """Run the engine with the learner hooks bound over the persisted state.

        The hook BINDING stays on the event loop (``_build_learner_hooks``
        reads/writes coordinator state); only the pure engine pass runs in the
        executor. That is race-free by construction: every hook closes over
        freshly built per-pass dicts (``day_factor``, ``band_by_slot``), floats
        captured by value, or the copy-on-write learner states —
        ``shademap.update_bin`` returns a NEW ``ShademapState`` and every writer
        rebinds ``self._shademap_state`` with one atomic attribute set, so the
        ``beam_tau`` closure's bind-time reference is an immutable snapshot no
        event-loop callback can mutate in place.
        """
        tz = dt_util.get_time_zone(self.hass.config.time_zone)
        hooks = self._build_learner_hooks(weather, now, physics_only=physics_only)
        shademap = self._shademap_state if hooks.beam_tau is not None else None
        correction_diagnostics = self._correction_diagnostics(physics_only=physics_only)
        site = self._site
        provenance = self._calculation_provenance(weather, physics_only=physics_only)
        inverter_eta = (
            (hooks.inverter_efficiency, "learned")
            if hooks.inverter_efficiency is not None else self._configured_inverter_eta()
        )
        day_factor = dict(self._day_factor)
        from .core.provenance import dc_bindings_digest

        dc_bindings = dc_bindings_digest(self.entry.entry_id, site)
        band_evidence = dict(getattr(self, "_band_evidence_by_slot", {}))

        def _run() -> ForecastResult:
            return compute_forecast(site, weather, now, tz=tz, hooks=hooks)

        result = await self.hass.async_add_executor_job(_run)
        # Bind identity before yielding to the executor. A later state/cache
        # change must not relabel this result with a different training history.
        self._result_provenance = (result, provenance)
        self._result_inverter_eta = (result, inverter_eta)
        # Keep the exact immutable input generation for the optional nightly
        # comparison. Never rebuild learner hooks from later state.
        self._result_trial_context = (result, site, weather, now, tz, hooks)
        self._result_reference_context = (result, day_factor, weather)
        self._result_capture_context = (result, dc_bindings, band_evidence)
        self._result_correction_context = (result, shademap, correction_diagnostics)
        return result

    def _calculation_provenance(
        self, weather: WeatherSeries | None, *, physics_only: bool = False,
    ) -> dict[str, str]:
        from .const import INTEGRATION_VERSION
        from .core.provenance import MODEL_CONTRACT, digest

        provenance = {
            "model_contract": MODEL_CONTRACT, "integration_version": INTEGRATION_VERSION,
            "basis": "DC", "config_sha256": digest(self._config_fingerprint()),
            "learner_sha256": digest({} if physics_only else {
                "bias": self._bias_state.to_dict(), "shade": self._shademap_state.to_dict(),
                "quantiles": self._quantile_state.to_dict(), "intraday": self._intraday_scalar,
                "eta": self._effective_inverter_eta(), "gates": self._learner_config.to_dict(),
                "drift": self._drift_state.to_dict(),
                "ensemble": getattr(self, "_ensemble_factors", None),
            }),
        }
        if weather is not None:
            provenance["weather_sha256"] = digest(weather)
        fetched = getattr(self, "_last_fetched_at", None)
        if fetched is not None:
            provenance["weather_fetched_at"] = _iso(fetched)
        return provenance

    def _build_learner_hooks(
        self, weather, now: datetime, *, physics_only: bool = False,
    ) -> LearnerHooks:
        """Bind shademap.effective_tau into beam_tau and compose the intraday
        decay + day-ahead RLS bias into one per-slot factor (engine contract,
        engine.py LearnerHooks docstring)."""
        frozen = physics_only or self._slow_frozen()
        slow_active = self._slow_active(frozen=frozen)
        day_ahead_active = self._day_ahead_active(frozen=frozen)
        fast_active = (
            not physics_only
            and self._learner_config.fast_enabled
            and self._intraday_scalar != INTRADAY_NEUTRAL
        )

        beam_tau = self._bind_beam_tau() if slow_active else None

        # Per-slot day-ahead factor, precomputed over the weather window so the
        # hook is a dict lookup (keyed by the identical slot.start datetimes the
        # engine iterates). Neutral cells (n < RLS_MIN_SAMPLES) are omitted.
        day_factor: dict[datetime, float] = {}
        if day_ahead_active:
            lon = self._site.longitude
            lat = self._site.latitude
            for slot in weather.slots:
                if not slot.usable:
                    continue
                local = dt_util.as_local(slot.start)
                # Clear-sky-index classification (A5): pass the slot GHI and the
                # sun elevation (at slot start, same convention as the
                # hours_from_solar_noon binning below) so classify_cloud keys the
                # class on realised irradiance, not the raw cloud layers.
                cc = bias_mod.classify_forecast_slot(
                    slot, latitude=lat, longitude=lon, month=local.month,
                )
                # Bin by APPARENT SOLAR time, not the wall clock (v0.19): the
                # day-part boundary tracks solar noon instead of a fixed local
                # hour like 10:00, so it does not drift with DST / the season.
                # Continuous across boundaries (no hard step): the learned
                # per-part cells are blended by solar time near each internal
                # boundary (bias.day_ahead_factor_solar), so the served
                # correction ramps smoothly instead of cliff-stepping.
                hfn = solpos.hours_from_solar_noon(slot.start, lon)
                f = bias_mod.day_ahead_factor_solar(
                    self._bias_state, cloud_class=cc, hours_from_noon=hfn,
                )
                if f != DAY_AHEAD_BIAS_NEUTRAL:
                    day_factor[slot.start] = f

        # Cache θ for the intraday sampler (A2): it references the θ-corrected
        # modeled curve so θ and the intraday scalar don't double-correct. Keyed
        # by the identical slot.start datetimes the resulting ForecastResult is
        # aligned to. _compute also binds a copy to that exact result before
        # publishing it: a minute observer may run while the executor yields.
        self._day_factor = day_factor

        # Per-slot quantile bands (SPEC §11.2): keyed by the identical
        # slot.start datetimes the engine iterates. Each slot's LEARNED band is
        # the empirical P10/P50/P90 of its (forecast cloud class x local day part)
        # bin; a starved / cold-start bin collapses to the neutral band (no fake
        # spread). When the ensemble is ON (v0.16, SPEC §11.3) each slot's learned
        # band is FUSED by envelope-max with today's ensemble spread for that
        # slot's hour — the wider band wins, never multiplied (no double count),
        # never narrowed. A slot whose FUSED band is still the neutral identity is
        # omitted so the engine passes it through unchanged. Gated on the quantiles
        # kill switch; ensemble factors are None when the ensemble is OFF, so this
        # path is bit-identical to the pre-v0.16 build in that case.
        # ``getattr`` defaults keep a bare (__new__-built) coordinator — and any
        # pre-v0.16 cached state — working: the ensemble attrs only exist after
        # __init__ / an ensemble update.
        self._band_source = BAND_SOURCE_LEARNED
        # Per-LOCAL-day band provenance counts (SCT-4): compact summary of how each
        # day's slots resolved (trained bin / envelope / ensemble / neutral), so a
        # consumer can see WHICH days actually carry a trained band without a
        # per-slot map hitting the Recorder.
        band_source_by_day: dict[str, dict[str, int]] = {}
        self._quantile_ready_slots: dict[datetime, bool] = {}
        self._band_evidence_by_slot: dict[datetime, str] = {}
        band_by_slot: dict[datetime, QuantileBands] | None = None
        ens_factors = (
            getattr(self, "_ensemble_factors", None)
            if getattr(self, "_ensemble_enabled", False)
            else None
        )
        have_bins = self._quantiles_enabled and bool(self._quantile_state.bins)
        if not physics_only and self._quantiles_enabled and (have_bins or ens_factors):
            bands: dict[datetime, QuantileBands] = {}
            today = dt_util.as_local(now).date()
            ens_today = False           # ensemble covered >= 1 of today's slots
            learned_spread_today = False  # learned band had spread on a today slot
            lon = self._site.longitude
            lat = self._site.latitude
            for slot in weather.slots:
                if not slot.usable:
                    continue
                local = dt_util.as_local(slot.start)
                if have_bins:
                    # Same clear-sky-index classification as the day-ahead loop
                    # (A5) so the quantile bins share the day-ahead cell taxonomy.
                    cc = bias_mod.classify_forecast_slot(
                        slot, latitude=lat, longitude=lon, month=local.month,
                    )
                    # Solar-time day part (v0.19), consistent with the day-ahead
                    # bias binning above: the quantile bins share the day_part
                    # key space, so both track solar noon rather than the clock.
                    dp = bias_mod.day_part_for_solar(
                        solpos.hours_from_solar_noon(slot.start, self._site.longitude)
                    )
                    learned = quantiles_mod.bands_for_bin(
                        self._quantile_state,
                        cloud_class=cc,
                        day_part=dp,
                        as_of_date=today.isoformat(),
                    )
                else:
                    learned = QuantileBands.neutral()
                # Cold gates return n=0; a trained constant ring can have a
                # collapsed spread and still contributes genuine evidence.
                self._quantile_ready_slots[slot.start] = learned.n > 0
                ens = None
                if ens_factors:
                    hkey = (
                        dt_util.as_utc(slot.start)
                        .replace(minute=0, second=0, microsecond=0)
                        .isoformat()
                    )
                    ens = ens_factors.get(hkey)
                b = ensembleband_mod.fuse_bands(learned, ens)
                # Omit a neutral (identity) band so the engine's `if band:` path
                # short-circuits an all-1.0 multiply.
                neutral_band = b.p10 == 1.0 and b.p50 == 1.0 and b.p90 == 1.0
                if learned.n > 0:
                    evidence = "trained" if b == learned else "mixed"
                else:
                    evidence = "neutral" if neutral_band else "ensemble"
                self._band_evidence_by_slot[slot.start] = evidence
                if not neutral_band:
                    bands[slot.start] = b
                # Per-slot provenance -> per-day counts (same taxonomy as the
                # today-level ``_band_source``): neutral (no band), envelope
                # (ensemble widened a learned spread), ensemble (spread came from
                # the ensemble alone) or bin (trained-bin spread, no ensemble).
                if neutral_band:
                    cat = BAND_SLOT_NEUTRAL
                elif ens is not None:
                    cat = (
                        BAND_SLOT_ENVELOPE
                        if not learned.collapsed
                        else BAND_SLOT_ENSEMBLE
                    )
                else:
                    cat = BAND_SLOT_BIN
                day_counts = band_source_by_day.setdefault(
                    local.date().isoformat(),
                    {BAND_SLOT_BIN: 0, BAND_SLOT_ENVELOPE: 0,
                     BAND_SLOT_ENSEMBLE: 0, BAND_SLOT_NEUTRAL: 0},
                )
                day_counts[cat] += 1
                # Band-source accounting over TODAY's slots only.
                if local.date() == today:
                    if ens is not None:
                        ens_today = True
                    if not learned.collapsed:
                        learned_spread_today = True
            band_by_slot = bands or None
            # ensemble contributed anywhere today -> envelope, unless the learned
            # band was collapsed on EVERY today slot (then the ensemble supplied
            # the whole spread: the cold-start "ensemble" win). No ensemble today
            # -> the default BAND_SOURCE_LEARNED set above stands.
            if ens_today:
                self._band_source = (
                    BAND_SOURCE_ENVELOPE
                    if learned_spread_today
                    else BAND_SOURCE_ENSEMBLE
                )
        self._band_source_by_day = band_source_by_day

        slot_factor = None
        scalar = self._intraday_scalar
        if fast_active or day_factor:
            def slot_factor(slot_start: datetime) -> float:
                f = day_factor.get(slot_start, 1.0)
                if fast_active:
                    age_min = (
                        dt_util.as_utc(slot_start) - now
                    ).total_seconds() / 60.0
                    if age_min > -15.0:  # in-progress or future slot only
                        f *= bias_mod.intraday_factor_at(max(0.0, age_min), scalar)
                return f

        source_by_layers = {
            (False, False, False): CORRECTION_SOURCE_NONE,
            (False, False, True): CORRECTION_SOURCE_INTRADAY,
            (False, True, False): CORRECTION_SOURCE_DAY_AHEAD,
            (False, True, True): CORRECTION_SOURCE_DAY_AHEAD_INTRADAY,
            (True, False, False): CORRECTION_SOURCE_SHADEMAP,
            (True, False, True): CORRECTION_SOURCE_BOTH,
            (True, True, False): CORRECTION_SOURCE_SHADEMAP_DAY_AHEAD,
            (True, True, True): CORRECTION_SOURCE_ALL,
        }
        source = source_by_layers[
            (beam_tau is not None, bool(day_factor), fast_active)
        ]
        # Site-level LEARNED inverter eta_inv (AC-side Phase 3): None until the
        # calibration is trusted (>= INVERTER_CAL_MIN_SAMPLES eligible hours), so
        # the engine falls back to the per-group config eta. Never load-bearing;
        # reshapes only the AC curve. ``getattr`` keeps a bare __new__-built
        # coordinator (tests) working with the neutral (untrusted) default.
        inverter_efficiency = None if physics_only else self._trusted_inverter_eta()
        return LearnerHooks(beam_tau=beam_tau, slot_factor=slot_factor,
                            correction_source=source, band_by_slot=band_by_slot,
                            dayahead_factor=lambda start: day_factor.get(start, 1.0),
                            inverter_efficiency=inverter_efficiency)

    def _bind_beam_tau(self):
        """Bind ``shademap.effective_tau_pooled`` over the current ShademapState
        into the engine's ``beam_tau`` hook.

        The engine calls the hook per PLANE (channel == plane name). Storage is
        per plane, so pooling happens HERE at read time (SPEC §9.2): each plane
        reads the n-weighted pool of its group siblings (+ any legacy group
        channel), so the north module reads the shading the south module proved.
        An ungrouped plane's pool is just its own channel — bit-identical to the
        pre-groups single-channel behaviour. The pool membership depends on the
        live state (the legacy source is only added when present), so it is built
        against ``shd`` at bind time.
        """
        shd = self._shademap_state
        pool_map = self._build_shade_pool_map(shd)

        def beam_tau(channel, sun_az, sun_el, doy, static_prior):
            pool = pool_map.get(channel, (channel,))
            return shademap_mod.effective_tau_pooled(
                shd, channels=pool, sun_az=sun_az, sun_el=sun_el,
                doy=doy, static_prior=static_prior,
            )

        return beam_tau

    def _due_for_fetch(self, now: datetime) -> bool:
        return self._weather.due(now)

    def _weather_request_key(self) -> dict:
        return {
            "url": getattr(getattr(self, "_fetcher", None), "_url", OPEN_METEO_URL),
            "params": build_params(self._site.latitude, self._site.longitude, FORECAST_DAYS),
        }

    async def _async_try_fetch(self, now: datetime) -> None:
        """Supply transport/storage ports; WeatherCache owns every transition."""
        latitude, longitude = self._site.latitude, self._site.longitude
        request_key = self._weather_request_key()
        await self._weather.async_refresh(
            now,
            fetch=lambda: self._fetcher.async_fetch_raw(latitude, longitude, FORECAST_DAYS),
            persist=lambda payload, fetched_at: self._store.set_last_payload(
                payload, fetched_at, request_key=request_key,
            ),
        )

    # ------------------------------------------------------------------
    # Ensemble-weather uncertainty (v0.16, SPEC §11.3) — NEVER load-bearing
    # ------------------------------------------------------------------

    async def _async_update_ensemble(self, now: datetime, weather) -> None:
        """Refresh the per-hour ensemble spread factors (v0.16, SPEC §11.3).

        Fetches a fresh ensemble payload only when the cached one is stale (its
        OWN ENSEMBLE_FETCH_INTERVAL_S cadence), parses it (identity-cached),
        derives the deterministic per-hour GHI from the CURRENT weather and
        recomputes the per-hour (f10, f90) factors. Wholly guarded: ANY failure —
        fetch error, malformed body, compute error — logs at debug, drops the
        factors and returns; the forecast then proceeds on the learned bands. The
        main degradation ladder is never touched here.
        """
        try:
            if self._due_for_ensemble_fetch(now):
                await self._async_try_fetch_ensemble(now)
            raw = self._ensemble_raw
            if raw is None:
                self._ensemble_factors = None
                return
            members_by_hour = self._parse_ensemble_cached(raw)
            det = self._det_ghi_by_hour(weather)
            self._ensemble_factors = ensembleband_mod.ensemble_band_factors(
                members_by_hour,
                det,
                min_members=ENSEMBLE_MIN_MEMBERS,
                min_det_ghi=ENSEMBLE_MIN_DET_GHI,
                f_min=ENSEMBLE_FACTOR_MIN,
                f_max=ENSEMBLE_FACTOR_MAX,
            )
        except Exception:  # pragma: no cover - ensemble never breaks the ladder
            _LOGGER.debug(
                "Ensemble update failed; serving learned bands", exc_info=True
            )
            self._ensemble_factors = None

    def _due_for_ensemble_fetch(self, now: datetime) -> bool:
        """True when the cached ensemble payload is stale (own slow cadence)."""
        if self._ensemble_fetched_at is None:
            return True
        return (
            now - self._ensemble_fetched_at
            >= timedelta(seconds=ENSEMBLE_FETCH_INTERVAL_S)
        )

    async def _async_try_fetch_ensemble(self, now: datetime) -> None:
        """Fetch one ensemble payload; on success cache it, on failure stay quiet.

        A fetch failure keeps the last-good raw payload (if any) so a transient
        outage still serves the previous ensemble spread; the fetch anchor is
        advanced only on success, so a failure retries next tick (mirrors the main
        fetch's not-ok retry). Never persists — the ensemble is in-memory only.
        """
        try:
            payload = await self._fetcher.async_fetch_ensemble_raw(
                self._site.latitude,
                self._site.longitude,
            )
        except FetchError as err:
            _LOGGER.debug("Ensemble fetch failed: %s", err)
            return
        self._ensemble_raw = payload
        self._ensemble_fetched_at = now

    def _parse_ensemble_cached(self, raw: dict) -> dict[str, list[float]]:
        """Parse the ensemble payload, reusing the parse while the body is stable.

        Keyed by payload OBJECT IDENTITY (mirrors ``_cached_weather``): a new
        ensemble fetch replaces the dict wholesale, so ``is`` misses and we
        re-parse; otherwise the parse is shared across the 15-min recompute ticks.
        """
        cache = self._ensemble_cache
        if cache is not None and cache[0] is raw:
            return cache[1]
        parsed = parse_ensemble(raw)
        self._ensemble_cache = (raw, parsed)
        return parsed

    def _det_ghi_by_hour(self, weather) -> dict[str, float]:
        """Deterministic per-hour mean GHI (W/m^2) from the current WeatherSeries.

        Aggregates the 15-min slot GHI to hour means keyed by the slot start
        floored to its UTC hour (ISO string) — the SAME key the ensemble parser
        emits for the interval START — so a member's GHI and the deterministic GHI
        line up per hour (all four 15-min slots of an hour share that hour's
        factors downstream). Cheap pure aggregation; never raises.
        """
        ghi = {
            dt_util.as_utc(slot.start): slot.ghi for slot in weather.slots
            if slot.ghi_present and math.isfinite(slot.ghi)
        }
        return {
            _iso(hour): sum(ghi[hour + offset] for offset in UTC_HOUR_SLOT_OFFSETS) / len(UTC_HOUR_SLOT_OFFSETS)
            for hour in complete_utc_hours(ghi)
        }

    def ensemble_state_summary(self) -> dict[str, Any]:
        """Compact ensemble diagnostics block (v0.16, SPEC §11.3).

        Coordinate-free: the enable flag, the cached payload's age in seconds, the
        representative member count and how many hours currently carry a usable
        spread. Never raises; used by diagnostics.py.
        """
        fetched_at = getattr(self, "_ensemble_fetched_at", None)
        age_s: float | None = None
        if fetched_at is not None:
            age_s = round((dt_util.utcnow() - fetched_at).total_seconds(), 1)
        member_count = 0
        cache = getattr(self, "_ensemble_cache", None)
        if cache is not None:
            counts = [len(m) for m in cache[1].values()]
            member_count = max(counts) if counts else 0
        return {
            "available": True,
            "enabled": bool(getattr(self, "_ensemble_enabled", False)),
            "payload_age_seconds": age_s,
            "member_count": member_count,
            "hours_covered": len(getattr(self, "_ensemble_factors", None) or {}),
            "band_source": getattr(self, "_band_source", BAND_SOURCE_LEARNED),
        }

    def _cached_weather(self) -> WeatherSeries | None:
        return self._weather.weather()

    def _status_for_age(self, age: timedelta) -> str:
        return self._weather.status_for_age(age)

    # ------------------------------------------------------------------
    # FAST learner: live actual reads + intraday clear-sky-index scalar
    # ------------------------------------------------------------------

    def _slow_frozen(self) -> bool:
        """True when the slow/day-ahead layers are frozen for today (collapse).

        The collapse detector freezes the CURRENT local day when YESTERDAY
        collapsed (snow that is still on the panels this morning). The freeze
        date is persisted in DriftState so a mid-day restart keeps it (SPEC §9.8).
        """
        today = dt_util.as_local(dt_util.utcnow()).date().isoformat()
        return self._drift_state.collapse_frozen_date == today

    def _update_intraday_scalar(self, now: datetime) -> None:
        """Refresh the transient intraday scalar against Slow-only × θ from
        the previous tick, excluding its own intraday correction. The freshly computed scalar is
        rate-limited against the served one (SPEC §9.4:
        INTRADAY_MAX_STEP_PER_TICK per tick); the reload start value is
        INTRADAY_NEUTRAL."""
        fast_on = self._learner_config.fast_enabled
        if not fast_on:
            self._intraday_scalar = INTRADAY_NEUTRAL
            return
        previous_result = self._last_result
        if previous_result is not None:
            sample = self._build_intraday_sample(previous_result, now)
            if sample is not None:
                self._intraday_samples.append(sample)
                self._trim_intraday_ring(now)
        try:
            new_scalar = bias_mod.compute_intraday_scalar(
                list(self._intraday_samples), now=now)
        except NotImplementedError:
            self._intraday_scalar = INTRADAY_NEUTRAL
        except Exception:  # pragma: no cover - defensive
            _LOGGER.debug("compute_intraday_scalar failed", exc_info=True)
            self._intraday_scalar = INTRADAY_NEUTRAL
        else:
            # Rate limit (SPEC §9.4): |new - prev| <= INTRADAY_MAX_STEP_PER_TICK
            # per 15-min recompute tick, so a full correction spreads over
            # ~1.5-2 h and one-tick jumps (live-observed 1.0 -> 0.38 in the
            # evening oscillation) become impossible. The reload start value
            # is INTRADAY_NEUTRAL, so the first tick moves at most one step.
            prev = self._intraday_scalar
            step = new_scalar - prev
            self._intraday_scalar = prev + max(
                -INTRADAY_MAX_STEP_PER_TICK, min(INTRADAY_MAX_STEP_PER_TICK, step))

    def _build_intraday_sample(
        self, result: ForecastResult, now: datetime
    ) -> _IntradaySample | None:
        """Measured-vs-modeled site energy for the current slot, in k_c space.

        Reads every plane's ``actual_entity`` (guarded), and — crucially —
        normalises the modeled side to the SAME subset of planes that produced a
        usable reading (partial channel dropout must not read as a production
        deficit: a DTU serving 4 of 8 ports would otherwise drive the ratio
        toward 0.5, SPEC §9.4 channel-dropout guard). Both sides are then
        normalised by the Haurwitz clear-sky reference so geometry/season cancel.
        Returns None when the sun is below INTRADAY_MIN_SUN_ELEVATION_DEG (the
        clear-sky reference is too coarse there and the ratio is dawn/dusk
        noise — the sample is never created, SPEC §9.4), when no channel is
        usable or when the modeled site energy for the usable subset is below
        INTRADAY_MIN_MODELED_WH.
        """
        if self._sun_elevation_deg(now) < INTRADAY_MIN_SUN_ELEVATION_DEG:
            return None
        measured = self._read_live_actuals(now)
        if not measured:
            return None
        measured_w, usable_planes = sum(measured.values()), set(measured)
        if self._intraday_sample_censored(result, now, measured_w, usable_planes, measured):
            return None

        modeled_w = self._modeled_power_for_planes(result, now, usable_planes)
        modeled_wh = modeled_w * SLOT_HOURS
        if modeled_wh < INTRADAY_MIN_MODELED_WH:
            return None
        measured_wh = measured_w * SLOT_HOURS

        cs_ref_wh = self._clear_sky_ref_wh(now)
        if cs_ref_wh <= 0.0:
            return None
        return _IntradaySample(
            at=now,
            measured_kc=measured_wh / cs_ref_wh,
            modeled_kc=modeled_wh / cs_ref_wh,
            modeled_wh=modeled_wh,
        )

    def _modeled_power_for_planes(
        self, result: ForecastResult, now: datetime, plane_names: set[str]
    ) -> float:
        """θ-referenced modeled site power at ``now`` restricted to the given
        plane names.

        The SLOW-only per-plane curve (``pr.slow_watts``) is scaled by the slot's
        nightly-frozen day-ahead θ factor (``_day_factor``), so the modeled side
        equals the SERVED curve minus the transient intraday scalar (A2, IRC-2).
        Sampling against pure raw let the learned shademap and Intraday correct
        the same shade loss twice; omitting θ let θ (1.36–1.49 on the observed
        site's mornings) and Intraday correct the same residual twice —
        served/actual reached ×1.9 at 07–09Z. Sampling slow-only × θ follows the
        exact served layer order. θ is site-level (one factor per
        slot, applied to every plane equally) and frozen within a day, so it
        cannot drift with the scalar it references — no circularity. The intraday
        factor itself is deliberately NOT folded in here.

        Scaling the modeled side to exactly the planes that reported a usable
        measurement keeps the intraday ratio a pure weather error even under a
        partial DTU dropout (SPEC §9.4). A legacy result without per-plane
        breakdown can only fall back to full-site RAW power (still θ-scaled;
        no exact Slow-only site series exists there). On current results, when θ
        is inactive (day-ahead layer off / starved cell), its factor is 1.0 and
        the modeled side remains Slow-only; when Slow is inactive too,
        Slow-only equals RAW.
        """
        reference = self._intraday_reference(result, now)
        if not reference:
            idx = _slot_index_at(result.slot_starts, now)
            theta = self._day_factor.get(result.slot_starts[idx], 1.0) if idx is not None else 1.0
            return _raw_power_now(result, now) * theta
        return sum(watts for name, watts in reference.items() if name in plane_names)

    def _intraday_reference(self, result: ForecastResult, now: datetime) -> dict[str, float]:
        idx = _slot_index_at(result.slot_starts, now)
        if idx is None:
            return {}
        captured = getattr(self, "_result_reference_context", None)
        factors = captured[1] if captured is not None and captured[0] is result else getattr(self, "_day_factor", {})
        theta = factors.get(result.slot_starts[idx], 1.0)
        return reference_power(result, idx, theta)

    def _intraday_sample_censored(self, result, now, measured_w, names, measured=None) -> bool:
        return censored_sample(
            self._intraday_reference(result, now), self._site.groups,
            measured_w, names, measured=measured,
        )

    def _sun_elevation_deg(self, at: datetime) -> float:
        """Sun elevation (deg) at the midpoint of the 15-min slot starting ``at``.

        Single source for the slot-midpoint convention: the elevation gate and
        the clear-sky reference must judge the SAME instant, or a slot could
        pass the gate with a reference computed at a different sun height.
        """
        midpoint = at + timedelta(minutes=SLOT_MINUTES / 2)
        _az, el = solpos.sun_position(midpoint, self._site.latitude, self._site.longitude)
        return el

    def _clear_sky_ref_wh(self, now: datetime) -> float:
        """Haurwitz clear-sky GHI energy proxy (Wh/m^2) for the current slot.

        Normalising measured and modeled site energy by the SAME clear-sky
        reference removes the geometry/season component from the intraday ratio
        (SPEC §9.4: condition in k_c space). Returns 0 when the sun is down.
        """
        ghi = clearsky.haurwitz_ghi(self._sun_elevation_deg(now))
        return ghi * SLOT_HOURS  # W/m^2 over a 15-min slot -> Wh/m^2

    def _read_live_actuals_total(
        self, now: datetime
    ) -> tuple[float, set[str]] | None:
        """Sum every configured plane's live measured DC power (guarded).

        Each plane's ``actual_entity`` is read from the state machine; a state
        that is unknown / unavailable / non-numeric / outside 0..2 x Wp, or one whose value is
        unchanged AND whose ``last_updated`` is older than
        LABEL_FROZEN_STALE_SECONDS (frozen sensor), is skipped. Returns
        ``(sum_over_usable_channels, {plane names that produced a reading})`` so
        the caller can scale the modeled side to the same subset (partial
        dropout guard, SPEC §9.4), or None when NO channel produced a usable
        reading (nothing to learn from this tick).
        """
        measured = self._read_live_actuals(now)
        return (sum(measured.values()), set(measured)) if measured else None

    def _read_live_actuals(self, now: datetime) -> dict[str, float]:
        """Keep channel identity until both dropout and saturation gates ran."""
        measured: dict[str, float] = {}
        for plane in self._site.planes:
            if not plane.actual_entity:
                continue
            value = _usable_power(
                self.hass.states.get(plane.actual_entity), now,
                max_w=CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC * plane.wp,
            )
            if value is not None:
                measured[plane.name] = value
        return measured

    def _trim_intraday_ring(self, now: datetime) -> None:
        """Drop samples older than the trailing window (bounded memory)."""
        cutoff = now - timedelta(minutes=INTRADAY_TRAILING_WINDOW_MINUTES)
        while self._intraday_samples and self._intraday_samples[0].at < cutoff:
            self._intraday_samples.popleft()

    # ------------------------------------------------------------------
    # FAST learner: one-shot ring re-arm after a restart/reload (A7/SCT-2)
    # ------------------------------------------------------------------

    async def _async_rearm_intraday_ring(
        self, now: datetime, status: str
    ) -> None:
        """Reconstruct the trailing intraday sample ring after a restart/reload.

        The scalar itself is never persisted (SPEC §9.4), but the raw samples it is
        derived from are re-derivable measurements: rebuild them from the
        recorder's 5-min statistics of the site-total measured DC power sensor
        (measured side) and the last forecast curve (θ-corrected modeled side —
        the SAME basis the live sampler uses: bias-corrected, WITHOUT the intraday
        scalar), so ``compute_intraday_scalar`` has >= INTRADAY_MIN_TRAILING_MINUTES
        of history immediately instead of sitting neutral for hours (A7/SCT-2).

        Guards (any miss => leave the ring empty, i.e. neutral, as before):
          * fast learner enabled and not drift-disabled;
          * the ring still empty (never double-fill a running ring);
          * the served weather image FRESH/CACHED (a physics-fallback or
            unavailable image would reconstruct against an untrustworthy curve);
          * the site-total sensor + its recorder stats resolve.
        The site-total sensor carries no per-plane breakdown, so the live path's
        guard against TRANSIENT channel dropout cannot apply here; the modeled
        side is instead restricted to the statically METERED planes (those with
        an ``actual_entity`` — exactly what the site-total sensor sums), a
        best-effort re-arm the organic live sampler then supersedes.
        """
        result = self._last_result
        if result is None:
            return
        if not self._learner_config.fast_enabled:
            return
        if self._intraday_samples:
            return
        if status not in (STATUS_FRESH, STATUS_CACHED):
            return
        entity_id = self._measured_total_stat_id()
        if entity_id is None:
            return
        rows = await self._async_read_measured_total_stats(entity_id, now)
        if not rows:
            return
        for sample in self._rearm_samples_from_rows(result, rows, now):
            self._intraday_samples.append(sample)
        self._trim_intraday_ring(now)

    def _measured_total_stat_id(self) -> str | None:
        """Entity/statistic id of the site-total measured DC power sensor.

        Resolved from the entity registry by the sensor's unique_id
        (``{entry_id}_measured_dc_power_total``); a MEASUREMENT sensor's statistic
        id equals its entity id. None when the sensor is not registered (e.g. no
        plane has an ``actual_entity`` configured, so the sensor is never built).
        """
        try:
            from homeassistant.helpers import entity_registry as er

            registry = er.async_get(self.hass)
            return registry.async_get_entity_id(
                "sensor", DOMAIN,
                f"{self.entry.entry_id}_{SENSOR_MEASURED_DC_TOTAL}",
            )
        except Exception:  # pragma: no cover - defensive
            return None

    async def _async_read_measured_total_stats(
        self, entity_id: str, now: datetime
    ) -> list[tuple[datetime, float]]:
        """5-min mean site-total DC power over the trailing window (executor).

        Returns ``[(utc_time, mean_watts)]`` from the recorder short-term
        statistics; ``start`` is disambiguated via ``_stat_row_datetime`` (the
        in-process API hands out epoch SECONDS — the historical epoch bug, mirrors
        _actuals). Any failure yields ``[]`` so the caller degrades to neutral.
        """
        start = now - timedelta(minutes=INTRADAY_TRAILING_WINDOW_MINUTES)
        try:
            from homeassistant.components.recorder import get_instance

            def _read() -> list[tuple[datetime, float]]:
                from homeassistant.components.recorder.statistics import (
                    statistics_during_period,
                )

                stats = statistics_during_period(
                    self.hass, start, now, {entity_id}, "5minute", {"power": "W"}, {"mean"},
                )
                return _measured_power_rows(stats.get(entity_id))

            return await get_instance(self.hass).async_add_executor_job(_read)
        except Exception:  # pragma: no cover - recorder may be unavailable
            _LOGGER.debug("Intraday re-arm stats read failed", exc_info=True)
            return []

    def _rearm_samples_from_rows(
        self,
        result: ForecastResult,
        rows: list[tuple[datetime, float]],
        now: datetime,
    ) -> list[_IntradaySample]:
        """Group 5-min site-total rows into engine 15-min slots and build one
        ``_IntradaySample`` per PAST slot (k_c space), mirroring the live sampler.

        The 5-min means of each slot are averaged into that slot's mean power; the
        modeled side is the θ-scaled power of the METERED planes (those with an
        ``actual_entity`` — the subset the site-total sensor sums; an unmetered
        plane would otherwise inflate the modeled side and halve the scalar),
        both normalised by the Haurwitz clear-sky reference so geometry/season
        cancel. The slot
        CONTAINING ``now`` is skipped so the reconstruction never collides with
        the live sample the caller adds for the current tick (no double-samples).
        Physically impossible 5-min total means are discarded before grouping.
        Slots below INTRADAY_MIN_SUN_ELEVATION_DEG, below
        INTRADAY_MIN_MODELED_WH or with no clear-sky reference (sun
        down) are dropped, exactly as :meth:`_build_intraday_sample` gates them.
        """
        metered_planes = {p.name for p in self._site.planes if p.actual_entity}
        measured_max_w = sum(
            CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC * p.wp
            for p in self._site.planes
            if p.actual_entity
        )
        now_idx = _slot_index_at(result.slot_starts, now)
        by_slot: dict[int, list[float]] = {}
        for ts, mean_w in rows:
            if not math.isfinite(mean_w) or mean_w < 0.0 or mean_w > measured_max_w:
                continue
            idx = _slot_index_at(result.slot_starts, ts)
            if idx is None or idx == now_idx:
                continue
            by_slot.setdefault(idx, []).append(mean_w)

        samples: list[_IntradaySample] = []
        for idx in sorted(by_slot):
            slot_start = dt_util.as_utc(result.slot_starts[idx])
            # Same sun-elevation gate as the live sampler (SPEC §9.4): sub-5-deg
            # slots are dawn/dusk noise and must not enter the ring here either.
            if self._sun_elevation_deg(slot_start) < INTRADAY_MIN_SUN_ELEVATION_DEG:
                continue
            means = by_slot[idx]
            measured_w = sum(means) / len(means)
            if self._intraday_sample_censored(result, slot_start, measured_w, metered_planes):
                continue

            modeled_w = self._modeled_power_for_planes(
                result, slot_start, metered_planes)
            modeled_wh = modeled_w * SLOT_HOURS
            if modeled_wh < INTRADAY_MIN_MODELED_WH:
                continue
            cs_ref_wh = self._clear_sky_ref_wh(slot_start)
            if cs_ref_wh <= 0.0:
                continue
            measured_wh = measured_w * SLOT_HOURS
            samples.append(_IntradaySample(
                at=slot_start,
                measured_kc=measured_wh / cs_ref_wh,
                modeled_kc=modeled_wh / cs_ref_wh,
                modeled_wh=modeled_wh,
            ))
        return samples

    # ------------------------------------------------------------------
    # Output assembly (the contract every platform reads)
    # ------------------------------------------------------------------

    def _dayahead_today_kwh(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's kWh with the transient intraday scalar divided back out.

        ``energy_today_kwh`` must be a STABLE day-ahead expectation, not a live
        nowcast. The intraday scalar is applied forward-only and decays to 1.0
        over ``INTRADAY_APPLY_HORIZON_MINUTES`` (see ``_build_learner_hooks``);
        folding it into a full-day SUM makes the displayed total balloon in the
        morning (the whole large day is still forward, so the scalar has maximum
        leverage) and settle back to the day-ahead floor by early afternoon (the
        big hours are now in the frozen past) — a spurious intraday hump of the
        headline even though the underlying forecast has not changed.

        The engine supplies a second curve with the shademap and day-ahead
        bias and applies physical clipping by inverter group before summing.
        The served watts and Wh curves retain their transient correction.
        """
        return self._dayahead_today_kwh_over(
            now, result.slot_starts, result.total_watts,
            result.corrected_unclamped_watts, result.slot_ceilings,
            result.dayahead_watts,
        )

    def _dayahead_today_kwh_ac(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's day-ahead kWh on the AC basis."""
        return self._dayahead_today_kwh_over(
            now, result.slot_starts, result.ac_watts,
            result.ac_corrected_unclamped_watts, result.ac_slot_ceilings,
            result.ac_dayahead_watts,
        )

    def _dayahead_slot_strips(
        self,
        now: datetime,
        slot_starts,
        watts_series,
        prereclamp,
        ceilings,
        dayahead_watts=(),
    ):
        """Yield ``(index, served_watts, dayahead_watts)`` per local-today slot.

        Prefer the engine's independently group-clipped day-ahead series.
        For results that lack it, retain the legacy aggregate estimator.
        """
        have_dayahead = len(dayahead_watts) == len(watts_series)
        have_prereclamp = len(prereclamp) == len(watts_series)
        have_ceilings = len(ceilings) == len(watts_series)
        local_today = dt_util.as_local(now).date()
        for i, (start, watts) in enumerate(
            zip(slot_starts, watts_series, strict=False)
        ):
            start_utc = dt_util.as_utc(start)
            if dt_util.as_local(start_utc).date() != local_today:
                continue
            if have_dayahead:
                yield i, watts, dayahead_watts[i]
                continue
            factor = self._intraday_factor_for_slot(start_utc, now)
            if have_prereclamp and prereclamp[i] - watts > 1e-6:
                # Re-clamp bit: recover the scalar-free served value from the
                # pre-re-clamp total and cap it at the physical ceiling. Without a
                # ceiling series (older result) keep the served ceiling unchanged.
                if have_ceilings:
                    scalar_free = min(prereclamp[i] / factor, ceilings[i])
                else:
                    scalar_free = watts
            else:
                scalar_free = watts / factor
            yield i, watts, scalar_free

    def _dayahead_today_kwh_over(
        self,
        now: datetime,
        slot_starts,
        watts_series,
        prereclamp,
        ceilings,
        dayahead_watts=(),
    ) -> float | None:
        """Shared scalar-stripping headline roll-up for one served curve.

        Sums today's local-day slots of the scalar-free per-slot values from
        :meth:`_dayahead_slot_strips`. Returns None when no slot falls on the
        local today.
        """
        total_wh = 0.0
        seen = False
        for _i, _served, scalar_free in self._dayahead_slot_strips(
            now, slot_starts, watts_series, prereclamp, ceilings,
            dayahead_watts,
        ):
            seen = True
            total_wh += scalar_free * SLOT_HOURS
        return round(total_wh / 1000.0, 3) if seen else None

    def _dayahead_today_kwh_ac_p10(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's AC P10 headline with the intraday scalar stripped ASYMMETRICALLY.

        Under a large intraday scalar the served band scales up as one, so a spike
        lifted the DAILY P10 above the end-of-day actual (FOR-7: p10 > Ist on 3/6
        days). The P90 daily sensor keeps the scalar (an up-correction may widen
        the optimistic tail); the P10 must not RISE from a high scalar. Per
        local-today slot the served P10 band watts (``result.ac_p10_watts``) are
        scaled by ``min(1, scalar_free/served)`` of the CENTRAL AC strip: a factor
        > 1 divides out (band drops toward its day-ahead value), a factor <= 1
        keeps the served (down-corrected) band. Returns None when no AC band was
        issued this cycle (``ac_p10_watts`` empty) or no slot is today.
        """
        p10w = result.ac_p10_watts
        if not p10w:
            return None
        total_wh = 0.0
        seen = False
        for i, served, scalar_free in self._dayahead_slot_strips(
            now, result.slot_starts, result.ac_watts,
            result.ac_corrected_unclamped_watts, result.ac_slot_ceilings,
            result.ac_dayahead_watts,
        ):
            if i >= len(p10w):
                continue
            seen = True
            ratio = scalar_free / served if served > 1e-9 else 1.0
            total_wh += p10w[i] * min(1.0, ratio) * SLOT_HOURS
        return round(total_wh / 1000.0, 3) if seen else None

    def _intraday_factor_for_slot(
        self, start_utc: datetime, now: datetime
    ) -> float:
        """The intraday factor the ``slot_factor`` closure applies at ``start_utc``.

        Reconstructed EXACTLY as ``_build_learner_hooks``' closure: the fast
        learner must be enabled (kill switch + not drift-disabled + a non-neutral
        scalar) and the slot in-progress or future (age > -15 min); otherwise the
        factor is 1.0. Shared by the DC and AC day-ahead strips so the factor math
        lives in ONE place (never duplicated); ``intraday_factor_at`` clamps the
        result >= INTRADAY_SCALAR_MIN so the caller's divide is always safe.
        """
        scalar = self._intraday_scalar
        fast_active = (
            self._learner_config.fast_enabled
            and scalar != INTRADAY_NEUTRAL
        )
        if not fast_active:
            return 1.0
        age_min = (start_utc - now).total_seconds() / 60.0
        if age_min > -15.0:  # matches the slot_factor gate
            return bias_mod.intraday_factor_at(max(0.0, age_min), scalar)
        return 1.0

    def _build_data(
        self,
        result: ForecastResult,
        corrected_hourly: dict[str, float],
        now: datetime,
        status: str,
        age: timedelta,
        *,
        track_revisions: bool = True,
    ) -> dict[str, Any]:
        """Shape the coordinator payload consumed by the platforms.

        v0.1 keys are unchanged (sensor / binary_sensor / energy / diagnostics
        read them). v0.2/v0.3 additive keys carry the raw-vs-corrected curves,
        the intraday scalar, the learner status and the rolling drift MAE (see
        const DATA_KEY_*).
        """
        local_now = dt_util.as_local(now)
        local_today = local_now.date()
        invalid = result.invalid_weather_slots
        hours = sorted(_iso(hour) for hour in complete_utc_hours(result.slot_starts, invalid))
        days = _complete_local_days(result.slot_starts, invalid, local_now.tzinfo or UTC)
        today_complete = local_today.isoformat() in days
        daily = {day: value for day, value in _local_daily_kwh(result).items() if day in days}
        daily_ac = {day: value for day, value in _local_daily_kwh_ac(result).items() if day in days}

        def slot_curve(values, scale: float, digits: int) -> dict[str, float]:
            return {
                _iso(start): round(value * scale, digits)
                for start, value in zip(result.slot_starts, values, strict=False)
                if start not in invalid
            }

        now_idx = _slot_index_at(result.slot_starts, now)

        def current_power(values) -> float | None:
            if now_idx is None or now_idx >= len(values) or result.slot_starts[now_idx] in invalid:
                return None
            return round(values[now_idx], 1)

        def complete_hourly(values: dict[str, float]) -> dict[str, float]:
            # Engine rollups omit all-dark hours. Four valid zero slots still
            # establish a known zero in a public hourly curve.
            return {hour: values.get(hour, 0.0) for hour in hours}

        corrected_complete = complete_hourly(corrected_hourly)
        raw_hourly = result.raw_hourly_wh or result.hourly_wh

        captured = getattr(self, "_result_provenance", None)
        provenance = (dict(captured[1]) if captured is not None and captured[0] is result else
                      self._calculation_provenance(self._cached_weather()))
        data: dict[str, Any] = {
            "status": status,
            "degraded": status != STATUS_FRESH,
            "weather_age_seconds": int(age.total_seconds()),
            "last_error": self._last_error,
            "power_now_w": current_power(result.total_watts),
            # Day-ahead (scalar-free) headline: stable across the day. The live
            # intraday nowcast stays in the watts/wh_period curve below, so on
            # the current day energy_today_kwh != sum(today's wh_period) by
            # design (they still match exactly for tomorrow/d2). See
            # _dayahead_today_kwh for why.
            "energy_today_kwh": self._dayahead_today_kwh(result, now) if today_complete else None,
            "energy_tomorrow_kwh": _round3(
                daily.get((local_today + timedelta(days=1)).isoformat())
            ),
            "energy_d2_kwh": _round3(
                daily.get((local_today + timedelta(days=2)).isoformat())
            ),
            "watts": slot_curve(result.total_watts, 1.0, 1),
            "wh_period": slot_curve(result.total_watts, SLOT_HOURS, 2),
            "hourly_wh": corrected_complete,
            "daily_kwh": dict(daily),
            "slot_starts": [_iso(s) for s in result.slot_starts],
            "plane_watts": {
                pr.name: [
                    None if start in invalid else round(watts, 1)
                    for start, watts in zip(result.slot_starts, pr.watts, strict=False)
                ]
                for pr in result.plane_results
            },
            "computed_at": _iso(now),
            "provenance": provenance,
        }
        # --- v0.2/v0.3 additive learner keys ---
        data[DATA_KEY_RAW_HOURLY_WH] = complete_hourly(raw_hourly)
        data["invalid_weather_slots"] = [_iso(slot) for slot in sorted(result.invalid_weather_slots)]
        data["night_zero_slots"] = [_iso(slot) for slot in sorted(result.night_zero_slots)]
        capture_context = getattr(self, "_result_capture_context", None)
        if capture_context is not None and capture_context[0] is result:
            data["forecast_dc_bindings_sha256"] = capture_context[1]
            if result.p10_watts:
                data["band_evidence_by_slot"] = {
                    _iso(slot): label for slot, label in capture_context[2].items()
                }
        data[DATA_KEY_CORRECTED_HOURLY_WH] = corrected_complete
        physics_only = status == STATUS_PHYSICS_FALLBACK
        data[DATA_KEY_CORRECTION_SOURCE] = result.correction_source if physics_only else self._correction_source
        # v0.16 ensemble bands: which source shaped today's band slots (learned /
        # ensemble / envelope). Always present; "learned" when the ensemble is off
        # or contributed nothing today. ``getattr`` default keeps a bare
        # coordinator (and _build_data called without a hooks pass) working.
        data[DATA_KEY_BAND_SOURCE] = getattr(
            self, "_band_source", BAND_SOURCE_LEARNED
        )
        # Per-local-day band-provenance counts (SCT-4). Compact by construction
        # (<= horizon days x 4 ints); only emitted when non-empty so a
        # quantiles-off cycle stays byte-identical to the pre-fix payload.
        band_by_day = getattr(self, "_band_source_by_day", None)
        if band_by_day:
            data[DATA_KEY_BAND_SOURCE_BY_DAY] = {
                d: dict(counts) for d, counts in band_by_day.items()
            }
        from .core.quantile_readiness import (
            dated_evidence_days,
            positive_slot_readiness,
        )

        ready = getattr(self, "_quantile_ready_slots", {})
        data["quantile_readiness"] = {
            "enabled": self._quantiles_enabled,
            "dated_days": dated_evidence_days(self._quantile_state, local_today),
            "weather_status": status,
            "by_day": positive_slot_readiness(
                ((start, watts, ready.get(start, False)) for start, watts in
                 zip(result.slot_starts, result.total_watts, strict=False)),
                tz=dt_util.get_time_zone(self.hass.config.time_zone) or UTC),
        }
        correction_context = getattr(self, "_result_correction_context", None)
        data.update(
            correction_context[2] if correction_context is not None and correction_context[0] is result
            else self._correction_diagnostics(physics_only=physics_only)
        )
        data[DATA_KEY_DRIFT_MAE] = self._latest_drift_mae()
        # --- v0.4 additive scoreboard keys (SPEC §15) ---
        # The rolling-window aggregate view, derived from the persisted
        # DayScore ring. Cheap pure assembly; never raises.
        data[DATA_KEY_SCOREBOARD] = self._scoreboard_summary()
        # --- v0.4 additive quantile band curves (SPEC §11.2) ---
        # {p10: {iso_slot: Wh}, p50: ..., p90: ...} 15-min band Wh curves, from
        # the engine's per-slot band watts (only present when quantile bands were
        # applied this cycle; absent/cold-start => omitted so the P10/P90 sensors
        # and the get_forecast blocks degrade gracefully to unknown).
        quantile_curves = self._quantile_curves(result)
        if quantile_curves:
            data[DATA_KEY_QUANTILE_CURVES] = quantile_curves
        # --- Phase 2 additive AC keys (SPEC AC-side forecast) ---------------
        # The served-AC siblings of the DC headline / curve / roll-up keys above.
        # The main power / energy / band sensors read THESE (AC is the
        # operator-facing standard); the DC keys stay for the new *_dc diagnostic
        # sensors + the learner/scoreboard truth. Each is its DC sibling recomputed
        # from the ac_* result fields; the DC keys above are byte-unchanged.
        data["power_now_w_ac"] = current_power(result.ac_watts)
        data["energy_today_kwh_ac"] = self._dayahead_today_kwh_ac(result, now) if today_complete else None
        data["energy_tomorrow_kwh_ac"] = _round3(
            daily_ac.get((local_today + timedelta(days=1)).isoformat())
        )
        data["energy_d2_kwh_ac"] = _round3(
            daily_ac.get((local_today + timedelta(days=2)).isoformat())
        )
        data["watts_ac"] = slot_curve(result.ac_watts, 1.0, 1)
        data["wh_period_ac"] = slot_curve(result.ac_watts, SLOT_HOURS, 2)
        # Served 15-min AC BAND curves (SPEC §14.4): the wh_period_p10/p90
        # siblings on the AC base, from the engine's per-slot AC band watts.
        # Only when bands were issued this cycle — omitted otherwise (quantiles
        # off / cold start), mirroring DATA_KEY_QUANTILE_CURVES above.
        if result.ac_p10_watts:
            data["wh_period_ac_p10"] = slot_curve(result.ac_p10_watts, SLOT_HOURS, 2)
        if result.ac_p90_watts:
            data["wh_period_ac_p90"] = slot_curve(result.ac_p90_watts, SLOT_HOURS, 2)
        data["hourly_wh_ac"] = complete_hourly(result.ac_hourly_wh) if result.ac_watts else {}
        data["daily_kwh_ac"] = dict(daily_ac)
        # Bind the diagnostic comparison to this publication, even if the
        # site meter changes before the nightly snapshot is written.
        data["ac_meter_source"] = self._ac_comparison_source()
        # AC band curves (Phase 2): {p10/p90: {iso_hour: Wh}} HOURLY, only present
        # when the engine issued AC bands this cycle (bands active); absent
        # otherwise so the AC band sensors degrade to unknown (no fake spread).
        quantile_curves_ac = self._quantile_curves_ac(result, hours)
        if quantile_curves_ac:
            data[DATA_KEY_QUANTILE_CURVES_AC] = quantile_curves_ac
        # Daily AC P10 headline with the intraday scalar stripped asymmetrically
        # (FOR-7): the served band curve above keeps the scalar, but the P10 day
        # aggregate must not balloon under a spike. None when no AC band issued.
        data[DATA_KEY_ENERGY_TODAY_AC_P10] = self._dayahead_today_kwh_ac_p10(
            result, now
        ) if today_complete else None
        # --- Curve audit (SPEC §14.4): significant revisions of the published
        # AC headlines, counted per target calendar date, plus the compact
        # recorded day-scalar block. Runs off the FINISHED payload: the
        # revision comparison reads only the three headline values.
        if track_revisions:
            self._track_headline_revisions(data, now)
            data[DATA_KEY_CURVE_AUDIT] = self._curve_audit_summary(data, now, result)
        return data

    def _quantile_curves(self, result: ForecastResult) -> dict[str, dict[str, float]]:
        """Build ``{p10/p50/p90: {iso_slot: Wh}}`` 15-min band curves from result.

        The engine populates ``p10_watts`` / ``p50_watts`` / ``p90_watts`` only
        when band_by_slot was applied (non-empty); each is aligned to
        ``result.slot_starts``. Convert instantaneous watts to per-slot Wh
        (w * SLOT_HOURS). Returns an empty dict when no bands were issued (quantiles
        off / cold start), so the caller omits DATA_KEY_QUANTILE_CURVES.
        """
        p10w = result.p10_watts
        p50w = result.p50_watts
        p90w = result.p90_watts
        if not p10w and not p50w and not p90w:
            return {}
        starts = result.slot_starts

        def _curve(watts) -> dict[str, float]:
            return {
                _iso(start): round(w * SLOT_HOURS, 2)
                for start, w in zip(starts, watts, strict=False)
                if start not in result.invalid_weather_slots
            }

        return {
            FORECAST_RESP_KEY_P10: _curve(p10w),
            FORECAST_RESP_KEY_P50: _curve(p50w),
            FORECAST_RESP_KEY_P90: _curve(p90w),
        }

    def _quantile_curves_ac(
        self, result: ForecastResult, hours: list[str],
    ) -> dict[str, dict[str, float]]:
        """Build ``{p10/p90: {iso_hour: Wh}}`` AC band curves from result.

        The engine populates ``ac_p10_hourly_wh`` / ``ac_p90_hourly_wh`` (HOURLY
        Wh, keyed by ISO-UTC hour, capped at the per-slot AC ceiling) only when
        AC bands were issued this cycle. ``ac_watts`` is the point forecast,
        not the empirical median; no separate AC-P50 curve is exposed.
        Returns an empty dict when no AC bands were issued (quantiles off / cold
        start), so the caller omits ``DATA_KEY_QUANTILE_CURVES_AC``.
        """
        p10 = result.ac_p10_hourly_wh
        p90 = result.ac_p90_hourly_wh
        if not result.ac_p10_watts and not result.ac_p90_watts:
            return {}
        return {
            FORECAST_RESP_KEY_P10: {hour: round(p10.get(hour, 0.0), 2) for hour in hours},
            FORECAST_RESP_KEY_P90: {hour: round(p90.get(hour, 0.0), 2) for hour in hours},
        }

    # ------------------------------------------------------------------
    # Curve audit (SPEC §14.4): revision counters + recorded day scalars
    # ------------------------------------------------------------------

    def _curve_audit_state(self) -> dict[str, Any]:
        """The persisted half of the curve audit, lazily loaded from the store.

        Falls back to the neutral section when the store lacks the accessor
        (a bare/__new__-built coordinator) or returns junk.
        """
        audit = getattr(self, "_curve_audit", None)
        if audit is None:
            getter = getattr(self._store, "get_curve_audit", None)
            loaded = getter() if callable(getter) else None
            audit = (
                dict(loaded)
                if isinstance(loaded, dict) and "revisions_today" in loaded
                else _empty_curve_audit()
            )
            self._curve_audit = audit
        return audit

    def _track_headline_revisions(
        self, data: dict[str, Any], now: datetime
    ) -> None:
        """Count significant (> 0.5 kWh) revisions of the published AC headlines.

        Compares the three ``energy_{today,tomorrow,d2}_kwh_ac`` values of this
        freshly built payload against the per-target-date baseline of the
        previous tick. Keying on the TARGET CALENDAR DATE (not the day offset)
        is what keeps the midnight rollover from masquerading as a revision:
        tomorrow's value becoming today's value for the same date compares
        equal and counts nothing.

        The counter rolls over lazily on the first tick of a new local day
        (today -> yesterday, restart-safe via the store); ``yesterday`` is
        zeroed when the stored day is not the actual previous day (a multi-day
        gap must not relabel a stale count as "yesterday"). Each revision
        records its provenance: ``payload_refreshed`` is True exactly when this
        tick's fetch REPLACED the weather payload (``_last_fetched_at is now``
        — the keep-richer branch deliberately does not advance it), separating
        real model revisions from learner/bucket noise.
        """
        local_today = dt_util.as_local(now).date()
        today_iso = local_today.isoformat()
        audit = self._curve_audit_state()
        baseline = getattr(self, "_curve_audit_baseline", None)
        if baseline is None:
            baseline = {}
            self._curve_audit_baseline = baseline
        changed = False
        if audit["day"] != today_iso:
            yesterday_iso = (local_today - timedelta(days=1)).isoformat()
            audit["revisions_yesterday"] = (
                audit["revisions_today"]
                if audit["day"] == yesterday_iso
                else {"d0": 0, "d1": 0, "d2": 0}
            )
            audit["revisions_today"] = {"d0": 0, "d1": 0, "d2": 0}
            audit["day"] = today_iso
            changed = True
        # Prune baselines that can never compare again (outside the window
        # yesterday..day-after-tomorrow).
        keep = {
            (local_today + timedelta(days=d)).isoformat() for d in range(-1, 3)
        }
        for date_iso in list(baseline):
            if date_iso not in keep:
                del baseline[date_iso]
        for offset, key in enumerate(_HEADLINE_KEYS_AC):
            new = data.get(key)
            if new is None:
                continue
            date_iso = (local_today + timedelta(days=offset)).isoformat()
            old = baseline.get(date_iso, {}).get(offset)
            if (
                old is not None
                and abs(float(new) - old) > HEADLINE_REVISION_THRESHOLD_KWH
            ):
                audit["revisions_today"][f"d{offset}"] += 1
                audit["last_revision"] = {
                    "at": _iso(now),
                    "date": date_iso,
                    "day_offset": offset,
                    "old_kwh": round(old, 3),
                    "new_kwh": round(float(new), 3),
                    "payload_refreshed": (
                        self._last_fetched_at is not None
                        and self._last_fetched_at == now
                    ),
                }
                changed = True
            baseline.setdefault(date_iso, {})[offset] = float(new)
        if changed:
            self._store.set_curve_audit(audit)

    def _curve_audit_summary(
        self, data: dict[str, Any], now: datetime, result: ForecastResult
    ) -> dict[str, Any]:
        """The compact, recorder-friendly audit block for ``self.data``.

        Per local day (d0..d2): the wh_period day sums on BOTH bases (the DC
        ``daily_kwh`` and served-AC ``daily_kwh_ac`` roll-ups are exactly the
        curve sums the bulky — and recorder-excluded — attributes carry) plus
        the published AC state, so a consumer can cross-check
        Σ(wh_period_ac) == state without history access. The eta fields carry
        the shared configured or learned scalar actually applied, if any.
        The implicit per-day eta stays directly visible as
        ac_wh / dc_wh. Revision counters come from ``_track_headline_revisions``.
        """
        local_today = dt_util.as_local(now).date()
        daily_dc = data.get("daily_kwh") or {}
        daily_ac = data.get("daily_kwh_ac") or {}
        days: list[dict[str, Any]] = []
        for offset, key in enumerate(_HEADLINE_KEYS_AC):
            date_iso = (local_today + timedelta(days=offset)).isoformat()
            dc = daily_dc.get(date_iso)
            ac = daily_ac.get(date_iso)
            state = data.get(key)
            if dc is None and ac is None and state is None:
                continue
            days.append(
                {
                    "date": date_iso,
                    "day_offset": offset,
                    "dc_wh": (
                        None if dc is None else round(float(dc) * 1000.0, 1)
                    ),
                    "ac_wh": (
                        None if ac is None else round(float(ac) * 1000.0, 1)
                    ),
                    "state_kwh": (
                        None if state is None else round(float(state), 3)
                    ),
                }
            )
        effective, source = self._forecast_inverter_eta(result)
        audit = self._curve_audit_state()
        last = audit.get("last_revision")
        return {
            "eta_effective": round(effective, 4) if effective is not None else None,
            "eta_source": source,
            "days": days,
            "revisions_today": dict(audit["revisions_today"]),
            "revisions_yesterday": dict(audit["revisions_yesterday"]),
            "last_revision": dict(last) if isinstance(last, dict) else None,
        }

    def _correction_diagnostics(self, *, physics_only: bool) -> dict[str, Any]:
        intraday_active = self._learner_config.fast_enabled and not physics_only
        return {
            DATA_KEY_INTRADAY_SCALAR: round(self._intraday_scalar, 4) if intraday_active else INTRADAY_NEUTRAL,
            DATA_KEY_LEARNER_STATUS: self._learner_status(physics_only=physics_only),
            DATA_KEY_BIAS_CELLS: self._bias_cells_summary(physics_only=physics_only),
        }

    def _learner_status(self, *, physics_only: bool = False) -> dict[str, Any]:
        """Per-layer learner status for the diagnostic entities (SPEC §14.7).

        Returns the three layer keys ``fast`` / ``slow`` / ``day_ahead`` mapped
        to the ENUM strings the LearnerStatusSensor / LearnerActiveSensor read
        (active / off / disabled_by_drift / frozen), computed from the kill
        switch + drift auto-disable + collapse freeze. The detailed boolean
        flags + loss streaks ride along under ``*_enabled`` / ``*_disabled`` /
        ``*_loss_streak`` keys for diagnostics and the coordinator tests.
        """
        frozen = physics_only or self._slow_frozen()
        cfg = self._learner_config
        drift = self._drift_state

        def _fast_status() -> str:
            if not cfg.fast_enabled:
                return LEARNER_STATUS_OFF
            if physics_only:
                return LEARNER_STATUS_FROZEN
            if (
                not self._intraday_samples
                and self._intraday_scalar == INTRADAY_NEUTRAL
            ):
                return LEARNER_STATUS_COLD_START
            return LEARNER_STATUS_ACTIVE

        def _slow_status() -> str:
            if not cfg.slow_enabled:
                return LEARNER_STATUS_OFF
            if drift.slow_disabled:
                return LEARNER_STATUS_DISABLED_BY_DRIFT
            if frozen:
                return LEARNER_STATUS_FROZEN
            if not any(self._shademap_state.channels.values()):
                return LEARNER_STATUS_COLD_START
            return LEARNER_STATUS_ACTIVE

        def _day_ahead_status() -> str:
            if not cfg.day_ahead_enabled:
                return LEARNER_STATUS_OFF
            if drift.day_ahead_disabled or drift.fast_disabled:
                return LEARNER_STATUS_DISABLED_BY_DRIFT
            if frozen:
                return LEARNER_STATUS_FROZEN
            # Enabled but NO learned cells (fresh install / after
            # reset_day_ahead_bias): the correction hook is gated on
            # ``bool(cells)`` and applies nothing — reporting "active" would
            # claim a correction that does not exist (v0.19.2 status honesty).
            if not any(
                cell.n >= RLS_MIN_SAMPLES
                for cell in self._bias_state.cells.values()
            ):
                return LEARNER_STATUS_COLD_START
            return LEARNER_STATUS_ACTIVE

        return {
            # Per-layer ENUM strings (the sensor/binary_sensor contract).
            LEARNER_LAYER_FAST: _fast_status(),
            LEARNER_LAYER_SLOW: _slow_status(),
            LEARNER_LAYER_DAY_AHEAD: _day_ahead_status(),
            # Detailed flags (diagnostics + coordinator tests).
            "fast_enabled": cfg.fast_enabled,
            "fast_disabled": False,
            "fast_active": _fast_status() == LEARNER_STATUS_ACTIVE,
            "slow_enabled": cfg.slow_enabled,
            "slow_disabled": drift.slow_disabled,
            "slow_frozen": frozen,
            "slow_active": (
                _slow_status() == LEARNER_STATUS_ACTIVE
            ),
            "day_ahead_enabled": cfg.day_ahead_enabled,
            "day_ahead_disabled": (
                drift.day_ahead_disabled or drift.fast_disabled
            ),
            "day_ahead_loss_streak": drift.day_ahead_loss_streak,
            # Legacy diagnostic keys retained for dashboard compatibility.
            "fast_loss_streak": drift.day_ahead_loss_streak,
            "slow_loss_streak": drift.slow_loss_streak,
        }

    def _latest_drift_mae(self) -> dict[str, float]:
        """Rolling-window MAE and signed bias exposed to diagnostics."""
        if not self._drift_state.daily_mae:
            return {}
        out: dict[str, float] = {}
        for key in ("raw", "corrected", "baseline", "slow"):
            values = [
                float(day[key])
                for day in self._drift_state.daily_mae.values()
                if key in day
            ]
            if values:
                out[key] = round(sum(values) / len(values), 2)
        bias_values = [
            float(day["corrected_daily_bias"])
            for day in self._drift_state.daily_mae.values()
            if "corrected_daily_bias" in day
        ]
        if bias_values:
            out["corrected_bias"] = round(
                sum(bias_values) / len(bias_values), 2
            )
        return out

    def _bias_cells_summary(self, *, physics_only: bool = False) -> dict[str, Any]:
        """Current day-ahead RLS bias cells, for the diagnostic sensor (v0.19).

        One entry per learned ``cloud_class|day_part`` cell:
          ``theta``   – the raw learned multiplier (clamped to the bias band),
          ``n``       – trained days,
          ``applied`` – the cell's enabled serving factor before solar-time
                        blending. Disabled, frozen and cold cells stay neutral.
          ``clamped`` – True when the clamped theta sits AT the day-ahead band
                        edge (``<= DAY_AHEAD_BIAS_MIN`` or ``>= DAY_AHEAD_BIAS_MAX``):
                        the RLS wants to correct further than the band allows, an
                        important diagnostic signal (e.g. clear|morning stuck at
                        the 1.5 ceiling since bootstrap — SCT-4).
        Ratios are dimensionless (theta scales energy AND average power
        identically), so a dashboard can render them directly or multiply a
        per-part average-power baseline by ``applied`` to show the correction in
        W. ``day_part`` is the SOLAR-time part (v0.19), not a clock hour.
        """
        from .const import DAY_AHEAD_BIAS_MAX, DAY_AHEAD_BIAS_MIN

        state = self._bias_state
        active = self._day_ahead_active(frozen=physics_only or self._slow_frozen())
        out: dict[str, dict[str, Any]] = {}
        for key, cell in sorted(state.cells.items()):
            cc, _, part = key.partition("|")
            theta = cell.clamped_theta()
            out[key] = {
                "cloud_class": cc,
                "day_part": part,
                "theta": round(theta, 4),
                "n": int(cell.n),
                "applied": round(state.get_bias(cc, part), 4) if active else DAY_AHEAD_BIAS_NEUTRAL,
                "clamped": (
                    theta <= DAY_AHEAD_BIAS_MIN or theta >= DAY_AHEAD_BIAS_MAX
                ),
            }
        return out

    # ------------------------------------------------------------------
    # Nightly job (idempotent, date-keyed) — SPEC §2/§9.7
    # ------------------------------------------------------------------

    @owned_operation(mutate=True)
    async def _async_nightly_job(self, now: datetime | None = None) -> None:
        """Snapshot today's issued forecast, log actuals, train + guard.

        Acquires the shared bootstrap lock so the nightly training never
        interleaves its learner-state writes with an in-process ``run_bootstrap``
        import (and vice-versa); it WAITS for a bootstrap in flight rather than
        skipping, so no night's training is lost (SPEC §12.2). Tests call
        ``_nightly.async_nightly_job`` directly and so bypass the lock.
        """
        await _nightly.async_nightly_job(self, now)
        data = getattr(self, "data", None)
        if data is not None:
            summary = self._scoreboard_summary()
            if data.get(DATA_KEY_SCOREBOARD) != summary:
                # Publish the new verdict even if the next weather refresh fails.
                self.data = {**data, DATA_KEY_SCOREBOARD: summary}
                self.async_update_listeners()

    def _catchup_days(self, latest: date) -> list[date]:
        """Closed local days to (re)process, oldest first, bounded/idempotent."""
        return _nightly.catchup_days(self, latest)

    async def _snapshot_issued(self, today: date) -> None:
        """Record today's issued forecast as a v2 dual-curve snapshot."""
        return await _nightly.snapshot_issued(self, today)

    def _cloud_class_by_hour(self, iso: str) -> dict[str, str]:
        """Per-ISO-hour forecast cloud class for ``iso`` (day-ahead RLS input)."""
        return _nightly.cloud_class_by_hour(self, iso)

    def _per_plane_modeled(
        self, iso: str, *, covered_hours: set[str] | None = None,
    ) -> dict[str, PlaneHourlyModeled]:
        """Per-plane hourly beam/diffuse/ghi/kc for the shademap trainer."""
        return _nightly.per_plane_modeled(self, iso, covered_hours=covered_hours)

    async def _read_actuals_safe(
        self, day: date
    ) -> tuple[dict[str, float], dict[str, dict[str, float]]] | None:
        try:
            return await self._async_read_actuals(day)
        except Exception:  # pragma: no cover - recorder is best-effort
            _LOGGER.warning("Could not read actuals for %s", day, exc_info=True)
            return None

    async def _train_and_guard(self, day: date) -> None:
        """Steps 3-6 of the nightly job for a closed calendar ``day``."""
        return await _nightly.train_and_guard(self, day)

    def _set_collapse_frozen_date(self, iso: str | None) -> None:
        """Persist the collapse-freeze date into DriftState (survives restart)."""
        return _nightly.set_collapse_frozen_date(self, iso)

    # ------------------------------------------------------------------
    # Skill scoreboard — SPEC §15
    # ------------------------------------------------------------------

    async def _score_scoreboard_day(self, day: date) -> None:
        """Score one closed local ``day`` into the rolling scoreboard window."""
        return await _scoreboard_glue.score_scoreboard_day(self, day)

    def _issued_after_cutoff(self, snap: IssuedSnapshot, day: date) -> bool:
        """True when the snapshot was issued after the day-ahead cutoff of ``day``."""
        return _scoreboard_glue.issued_after_cutoff(self, snap, day)

    def _dominant_weather_class(self, snap: IssuedSnapshot, iso: str) -> str:
        """Yesterday's DOMINANT cloud class from the issued snapshot (SPEC §8)."""
        return _scoreboard_glue.dominant_weather_class(self, snap, iso)

    def _persist_scoreboard_state(self) -> None:
        self._store.set_scoreboard_state(self._scoreboard_state)

    def _persist_quantile_state(self) -> None:
        self._store.set_quantile_state(self._quantile_state)

    def _persist_inverter_cal_state(self) -> None:
        self._store.set_inverter_cal_state(self._inverter_cal_state)

    async def _train_inverter_cal(self, day: date) -> None:
        """Calibrate the site inverter DC->AC efficiency for a closed ``day``."""
        return await _nightly.train_inverter_cal(self, day)

    def inverter_efficiency_learned(self) -> dict[str, Any] | None:
        """Lean diagnostic view of the learned site inverter eta_inv (Phase 3).

        Returns ``{"eta": <EMA>, "n": <folded samples>, "effective": <applied>}``
        where ``effective`` is None until the calibration is trusted (the config
        eta then stands). None when the state is unavailable (bare coordinator).

        ``raw`` (v0.20, when last night's calibration produced gated samples):
        the measured AC/DC ratio summary BEFORE the plausibility band —
        ``{date, median_ratio, n, in_band_n}``. A median far outside
        [INVERTER_CAL_MIN, INVERTER_CAL_MAX] with ``in_band_n == 0`` is the
        smoking gun for a mis-scaled DC (or mis-wired AC) sensor: the EMA
        rightly folds nothing, but the operator can SEE why.
        """
        cal = getattr(self, "_inverter_cal_state", None)
        if cal is None:
            return None
        source = self._inverter_cal_source()
        source_status = None
        if source is None or cal.source != source:
            if cal.n > 0 and source is not None:
                source_status = "unverified_legacy" if cal.source is None else "source_changed"
            cal = InverterCalState()
        eff = inverter_cal_mod.effective_eta(cal)
        out: dict[str, Any] = {
            "eta": round(float(cal.eta), 4),
            "n": int(cal.n),
            "effective": None if eff is None else round(eff, 4),
        }
        if source_status is not None:
            out["source_status"] = source_status
        getter = getattr(self._store, "get_unverified_inverter_calibration", None)
        legacy = getter() if getter is not None else None
        if legacy is not None:
            retained, dates = legacy
            out["unverified_legacy_saved"] = {
                "eta": round(retained.eta, 4), "n": retained.n, "trained_days": len(dates),
            }
        raw = getattr(self, "_inverter_cal_raw", None)
        if isinstance(raw, dict) and raw and getattr(self, "_inverter_cal_raw_source", None) == source:
            out["raw"] = dict(raw)
        return out

    def _effective_inverter_eta(self) -> float:
        """The site DC->AC efficiency scalar to convert a DC curve to AC now.

        Use the trusted learned or common configured eta. Legacy archives without
        a recorded AC curve can only estimate with the datasheet default when
        different efficiencies are in use.
        """
        eta = self._trusted_inverter_eta()
        if eta is not None:
            return eta
        configured, _ = self._configured_inverter_eta()
        return configured if configured is not None else DEFAULT_INVERTER_EFFICIENCY

    def _inverter_cal_source(self) -> str | None:
        """Private stable identity for the whole-site AC meter and its polarity."""
        from .core.provenance import digest

        entity = self._site.ac_actual_entity
        return digest((entity, self._site.ac_actual_invert)) if entity else None

    def _ac_comparison_source(self) -> str | None:
        """A daily total also depends on which local midnights delimit the day."""
        from .core.provenance import digest

        meter = self._inverter_cal_source()
        return digest((meter, self.hass.config.time_zone)) if meter else None

    def _bind_legacy_inverter_calibration(self) -> None:
        """Bind pre-source evidence only when the entry has never changed."""
        previous = self._inverter_cal_state
        source = self._inverter_cal_source()
        if previous.source is not None or previous.n <= 0 or source is None:
            return
        if not self._inverter_config_unchanged():
            return
        self._inverter_cal_state = replace(previous, source=source)
        self._persist_inverter_cal_state()

    def _inverter_config_unchanged(self) -> bool:
        """Whether HA timestamps establish an unchanged config-entry history."""
        created = getattr(self.entry, "created_at", None)
        modified = getattr(self.entry, "modified_at", None)
        # Legacy EMA predates the trained-day ring and may include earlier
        # meters. Epoch timestamps in older HA migrations prove no history.
        return (
            isinstance(created, datetime)
            and created.tzinfo is not None
            and created == modified
            and datetime(1970, 1, 1, tzinfo=UTC) < created <= dt_util.utcnow()
        )

    def _trusted_inverter_eta(self) -> float | None:
        source = self._inverter_cal_source()
        cal = getattr(self, "_inverter_cal_state", None)
        if source is None or cal is None or cal.source != source:
            return None
        return inverter_cal_mod.effective_eta(cal)

    def _configured_inverter_eta(self) -> tuple[float | None, str]:
        """Return a shared scalar only if the engine uses one eta on every plane."""
        by_plane = {
            name: electrical._clamp_eta(group.inverter_efficiency)
            for group in self._site.groups
            for name in group.plane_names
        }
        values = {
            by_plane.get(plane.name, DEFAULT_INVERTER_EFFICIENCY)
            for plane in self._site.planes
        }
        if len(values) > 1:
            return None, "mixed_config"
        return next(iter(values), DEFAULT_INVERTER_EFFICIENCY), "config"

    def _forecast_inverter_eta(self, result: ForecastResult | None) -> tuple[float | None, str]:
        captured = getattr(self, "_result_inverter_eta", None)
        if captured is not None and captured[0] is result:
            return captured[1]
        return self._configured_inverter_eta()

    def _train_quantiles_day(self, day: date) -> None:
        """Sample one closed ``day`` into the quantile relative-error ring."""
        return _nightly.train_quantiles_day(self, day)

    def _scoreboard_summary(self) -> dict[str, Any]:
        """The current scoreboard aggregate view for ``self.data`` / platforms."""
        return _scoreboard_glue.scoreboard_summary(self)

    def quantile_state_summary(self) -> dict[str, Any]:
        """Per-bin quantile sample counts for diagnostics (SPEC §11.1).

        Reports the enable flag plus, per (class x part) bin, the sample count
        ``n``, the ``days`` of evidence (distinct dated days + a lower bound on
        the un-dated legacy samples' span) and whether the bin is ``trained``.
        ``trained`` mirrors the SERVING gate exactly (QRC-4): a bin emits a real
        spread only with BOTH ``n >= QUANTILE_MIN_SAMPLES`` AND
        ``days >= QUANTILE_MIN_DAYS`` — the same ``ring_evidence`` the band reader
        uses, so a "trained" bin here is a bin that actually produces a band. Bins
        only — never the raw relative-error values or the operator's location.
        """
        from .const import QUANTILE_MIN_DAYS, QUANTILE_MIN_SAMPLES

        bins: dict[str, dict[str, Any]] = {}
        as_of = dt_util.as_local(dt_util.utcnow()).date()
        for key, ring in self._quantile_state.bins.items():
            n, days = quantiles_mod.ring_evidence(ring, as_of_date=as_of.isoformat())
            bins[key] = {
                "n": n,
                "days": days,
                "trained": (
                    n >= QUANTILE_MIN_SAMPLES and days >= QUANTILE_MIN_DAYS
                ),
            }
        from .core.quantile_readiness import dated_evidence_days

        return {
            "available": True,
            "enabled": self._quantiles_enabled,
            "dated_days": dated_evidence_days(self._quantile_state, as_of),
            "bins": bins,
        }

    def store_stats(self) -> dict[str, Any]:
        """Persistence fill-levels for diagnostics (SPEC-2).

        Reports the issued-ring day count, the daily- and hourly-actuals day
        counts, the rollback snapshot-ring fill (+ its capacity) and the on-disk
        schema version. Read defensively via the store's public accessors so a
        legacy store missing one degrades that field to ``None`` rather than the
        whole block to ``available: False`` (the pre-fix status lie).
        """
        from .const import LEARNER_SNAPSHOT_RING

        store = self._store

        def _count(name: str) -> int | None:
            getter = getattr(store, name, None)
            if not callable(getter):
                return None
            try:
                return len(getter())
            except Exception:  # noqa: BLE001 -- diagnostics must not raise
                return None

        schema_getter = getattr(store, "schema_version", None)
        schema = None
        if callable(schema_getter):
            try:
                schema = int(schema_getter())
            except Exception:  # noqa: BLE001 -- diagnostics must not raise
                schema = None
        audit_getter = getattr(store, "get_curve_audit", None)
        curve_audit = None
        if callable(audit_getter):
            try:
                curve_audit = audit_getter()
            except Exception:  # noqa: BLE001 -- diagnostics must not raise
                curve_audit = None
        return {
            "available": True,
            "issued_days": _count("issued_dates"),
            "actuals_days": _count("actuals_dates"),
            "hourly_actuals_days": _count("hourly_actuals_dates"),
            "snapshot_ring": _count("get_snapshots"),
            "snapshot_ring_capacity": LEARNER_SNAPSHOT_RING,
            "schema_version": schema,
            # Why the nightly is (not) learning: last whole-day-discard reason,
            # the channels that caused it, the streak length and the last day
            # actually accepted — remote diagnosis without log access (0.23.1).
            "learning_health": self.learning_health_summary(),
            # Published-headline revision counters (SPEC §14.4): the persisted
            # half of the curve audit (today/yesterday + last-revision
            # provenance), so a diagnostics dump shows the planner-facing
            # stability without recorder history.
            "curve_audit": curve_audit,
        }

    def learner_state_summary(self) -> dict[str, Any]:
        """Persisted learner-state fill-levels for diagnostics (SPEC-2).

        Coordinate-free by construction: the day-ahead bias CELL count, the
        quantile BIN count, and the shademap CHANNEL count with each channel's
        learned-bin count. Read off the coordinator's live in-memory states so it
        never raises (a bare/__new__-built coordinator degrades to zeros).
        """
        bias = getattr(self, "_bias_state", None)
        quant = getattr(self, "_quantile_state", None)
        shade = getattr(self, "_shademap_state", None)
        bias_cells = len(getattr(bias, "cells", {}) or {})
        quantile_bins = len(getattr(quant, "bins", {}) or {})
        channels = getattr(shade, "channels", {}) or {}
        shademap_bins = {
            chan: len(bins or {})
            for chan, bins in channels.items()
            if isinstance(chan, str)
        }
        return {
            "available": True,
            "bias_cells": bias_cells,
            "quantile_bins": quantile_bins,
            "shademap_channels": len(shademap_bins),
            "shademap_bins": shademap_bins,
            # Measurement-channel presence as of the last check (0.23.1): a
            # learner with zero cells reads very differently when its input
            # channels do not exist at all.
            "actual_channels": getattr(
                self, "_channel_health", {"available": False}
            ),
        }

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def _train_day_ahead(
        self, iso: str, issued: dict | None, actuals: dict | None
    ) -> None:
        """Train the day-ahead RLS bias from the issued (raw) vs actuals day."""
        return _nightly.train_day_ahead(self, iso, issued, actuals)

    def _site_measured_hourly(
        self, iso: str, hourly_actuals: dict[str, dict[str, float]] | None
    ) -> dict[str, float] | None:
        """Sum complete measured-channel intersections into site hours."""
        return _nightly.site_measured_hourly(self, iso, hourly_actuals)

    def _day_ahead_samples(
        self,
        raw_hourly: dict[str, float],
        actuals: dict,
        snap: IssuedSnapshot,
        site_measured_hourly: dict[str, float] | None,
    ) -> list[_nightly._DayAheadSample]:
        """Build (cloud class x day part) RLS training samples for one day."""
        return _nightly.day_ahead_samples(
            self, raw_hourly, actuals, snap, site_measured_hourly
        )

    def _day_part_for_hourkey(self, hkey: str) -> str | None:
        """Local day part for an ISO-UTC hour key (core/bias.day_part_for_hour)."""
        return _nightly.day_part_for_hourkey(self, hkey)

    def _train_shademap(
        self, iso: str, issued: dict | None, actuals: dict | None
    ) -> None:
        """Train the shademap from the issued per-plane hourly modeled vs LTS."""
        return _nightly.train_shademap(self, iso, issued, actuals)

    def _day_is_measured_clear(
        self,
        iso: str,
        snap: IssuedSnapshot,
        hourly_actuals: dict[str, dict[str, float]],
    ) -> bool:
        """Measured-side clearness gate for shademap training (SPEC §9.1)."""
        return _nightly.day_is_measured_clear(self, iso, snap, hourly_actuals)

    def _train_channel(
        self,
        state: ShademapState,
        channel: str,
        modeled: PlaneHourlyModeled,
        measured_by_hour: dict[str, float],
        *,
        censored_hours: set[str] | None = None,
    ) -> tuple[ShademapState, bool]:
        """EMA-update one channel's bins from its quasi-clear hourly samples."""
        return _nightly.train_channel(
            self, state, channel, modeled, measured_by_hour, censored_hours=censored_hours,
        )

    def _store_hourly_actuals(self, iso: str) -> dict[str, dict[str, float]] | None:
        """Per-plane hourly measured energy for a day from the store ring."""
        return _nightly.store_hourly_actuals(self, iso)

    # ------------------------------------------------------------------
    # Guards: collapse detector, drift monitor, rollback ring
    # ------------------------------------------------------------------

    def _is_collapse_day(
        self, iso: str, issued: dict | None, actuals: dict | None
    ) -> bool:
        """Total-dropout day: measured << forecast (snow / channel loss)."""
        return _nightly.is_collapse_day(self, iso, issued, actuals)

    def _update_drift(
        self, iso: str, issued: dict | None, actuals: dict | None
    ) -> None:
        """Rolling daylight-MAE drift monitor with auto-disable (SPEC §9.8)."""
        return _nightly.update_drift(self, iso, issued, actuals)

    def _restore_layer_snapshot(self, layer: str, first_loss: date) -> str | None:
        """Roll the auto-disabled layer back to its pre-streak state (SPEC §9.8)."""
        return _nightly.restore_layer_snapshot(self, layer, first_loss)

    @owned_operation(mutate=True)
    async def async_rollback_learners(
        self, snapshots_back: int = 1
    ) -> dict[str, Any]:
        """Restore the learner states from the rollback ring (service backend).

        Restores bias + shademap + quantile together (a legacy snapshot without a
        quantile section restores an empty ring). ``snapshots_back`` = 1 restores
        the newest snapshot, 2 the one before, capped at the ring length. Enable
        flags and drift state are untouched:
        re-enabling after an auto-disable stays an explicit operator action in
        the options flow (SPEC §9.8).
        """
        snaps = self._store.get_snapshots()
        if not snaps:
            raise ValueError("the rollback ring is empty")
        back = max(1, min(int(snapshots_back), len(snaps)))
        snap = snaps[len(snaps) - back]
        self._bias_state = snap.bias
        self._shademap_state = snap.shademap
        self._quantile_state = snap.quantile
        self._persist_bias_state()
        self._persist_shademap_state()
        self._persist_quantile_state()
        _LOGGER.info(
            "Learner states rolled back %d snapshot(s) to %s", back, snap.taken_at
        )
        await self.async_request_refresh()
        return {
            "restored_taken_at": snap.taken_at,
            "snapshots_back": back,
            "ring_size": len(snaps),
        }

    @owned_operation(mutate=True)
    async def async_reset_day_ahead_bias(self) -> dict[str, Any]:
        """Clear the day-ahead RLS bias state (service backend, v0.19).

        Drops ALL learned (cloud_class, day_part) cells so the day-ahead layer
        returns to neutral immediately and the served curve falls back to the
        pure-physics + shademap curve; the nightly RLS then re-learns each cell
        from scratch (cold-start neutral until RLS_MIN_SAMPLES days). Use after
        a binning change or when a mis-trained cell is distorting the forecast.
        Enable flags, the shademap, drift state and the rollback ring are all
        untouched (this is a targeted reset, not a rollback). Persists the empty
        state and triggers a recompute so the correction disappears at once.
        """
        cleared = len(self._bias_state.cells)
        self._bias_state = BiasState()
        self._persist_bias_state()
        _LOGGER.info(
            "Day-ahead bias state reset (%d cell(s) cleared); re-learns nightly",
            cleared,
        )
        await self.async_request_refresh()
        return {"cleared_cells": cleared}

    def _maybe_push_rollback_snapshot(self, iso: str) -> None:
        """Push a pre-training rollback snapshot into the ring (idempotent/day)."""
        return _nightly.maybe_push_rollback_snapshot(self, iso)

    def _issue_id_for(self, issue_id: str) -> str:
        """Per-entry issue id: suffix with the entry id so one entry's re-enable
        never clears another entry's warning (coordinator:1199)."""
        return f"{issue_id}_{self.entry.entry_id}"

    def _raise_repair_issue(
        self, issue_id: str, placeholders: dict[str, str] | None = None
    ) -> None:
        """Create a persistent HA repair issue for an auto-disabled layer.

        Persistent so it survives an HA restart while the disable flag does
        (SPEC §9.8: never silent degradation); the registry id is entry-scoped but
        the translation key stays the base id so the shared translation applies.
        ``placeholders`` fills the ``{name}`` slots of that translation — the
        learning-visibility issues (0.23.1) have to name the concrete channels
        and the concrete reason to be actionable.
        """
        try:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id_for(issue_id),
                is_fixable=False,
                is_persistent=True,
                severity=ir.IssueSeverity.WARNING,
                translation_key=issue_id,
                translation_placeholders=placeholders,
            )
        except Exception:  # pragma: no cover - repair registry best-effort
            _LOGGER.debug("Could not raise repair issue %s", issue_id, exc_info=True)

    def _delete_repair_issue(self, issue_id: str) -> None:
        """Clear a previously-raised (entry-scoped) repair issue (re-enabled)."""
        try:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id_for(issue_id))
        except Exception:  # pragma: no cover - repair registry best-effort
            _LOGGER.debug("Could not delete repair issue %s", issue_id, exc_info=True)

    # ------------------------------------------------------------------
    # Persistence helpers (guarded against a store without v2 setters)
    # ------------------------------------------------------------------

    def _persist_bias_state(self) -> None:
        self._store.set_bias_state(self._bias_state)

    def _persist_shademap_state(self) -> None:
        self._store.set_shademap_state(self._shademap_state)

    def _persist_drift_state(self) -> None:
        self._store.set_drift_state(self._drift_state)

    # ------------------------------------------------------------------
    # Recorder actuals (per-module daily energy) — SPEC §9.7
    # ------------------------------------------------------------------

    async def _async_read_daily_actuals(self, day: date) -> dict[str, float]:
        """Per-module measured DC energy for ``day`` (daily total; back-compat).

        Delegates to :meth:`_async_read_actuals` and returns only the daily
        totals. The nightly job uses the richer method to also persist the per-
        hour buckets the shademap trainer needs.
        """
        daily, _hourly = await self._async_read_actuals(day)
        return daily

    async def _async_read_actuals(
        self, day: date
    ) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
        """Per-module measured DC energy for ``day``: (daily totals, hourly)."""
        return await _actuals.async_read_actuals(self, day)

    async def _async_read_ac_actuals(self, day: date) -> dict[str, float]:
        """Whole-site AC hourly energy for ``day`` (sign-corrected at the read
        boundary). ``{}`` when no AC meter is configured."""
        site = self._site
        tz = dt_util.get_time_zone(self.hass.config.time_zone) or UTC
        return await _actuals.async_read_ac_actuals(
            self.hass,
            getattr(site, "ac_actual_entity", None),
            day,
            tz,
            invert=getattr(site, "ac_actual_invert", False),
        )
