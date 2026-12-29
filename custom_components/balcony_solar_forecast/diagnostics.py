"""Diagnostics for the Balcony Solar Forecast integration.

Dumps the config entry, the current degradation state (source status +
payload age + issued time), a compact forecast summary and — for the two
learning layers (v0.2.0 + v0.3.0, SPEC §9) — a compact learner-state summary
(status per layer, current intraday scalar, rolling drift MAE, and per-channel
shademap bin counts) for bug reports.

Learning VISIBILITY (0.23.1) rides the two existing accessors rather than a
third code path: ``store_stats()['learning_health']`` carries the nightly
whole-day-discard streak, its cause, the channels responsible and the last day
actually accepted, while ``learner_state_summary()['actual_channels']`` says
whether the configured measurement entities exist at all. Together they answer
"why has this install learned nothing?" from a diagnostics download alone — no
log access required (SPEC §14.6).

Coordinates are redacted (both the top-level entry lat/lon and the per-site
copy). The learner summary is coordinate-free by construction — sun-azimuth /
elevation bin indices are geometry, not the operator's location — but we still
route it through the same redactor as defence in depth. Everything else is
site geometry the operator wants visible.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from ._forecast_access import current_forecast
from .const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_SITE,
    DATA_KEY_CORRECTION_SOURCE,
    DATA_KEY_DRIFT_MAE,
    DATA_KEY_INTRADAY_SCALAR,
    DATA_KEY_LEARNER_STATUS,
    DATA_KEY_SCOREBOARD,
    DOMAIN,
)

# Redact anything that pins the operator's location.
TO_REDACT = {CONF_LATITUDE, CONF_LONGITUDE, "latitude", "longitude"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (coordinates redacted)."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)

    entry_dump = {
        "title": entry.title,
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
    }
    # The site object nests its own latitude/longitude keys; redact those too.
    for bucket in ("data", "options"):
        site = entry_dump[bucket].get(CONF_SITE)
        if isinstance(site, dict):
            entry_dump[bucket][CONF_SITE] = async_redact_data(site, TO_REDACT)

    diagnostics: dict[str, Any] = {"entry": entry_dump}

    if coordinator is None:
        diagnostics["state"] = {"available": False, "reason": "coordinator_missing"}
        return diagnostics

    data: dict[str, Any] = current_forecast(coordinator)
    provenance = getattr(coordinator, "forecast_provenance", {})
    age_s = provenance.get("weather_age_seconds", data.get("weather_age_seconds"))
    fetch_age_s = getattr(coordinator, "weather_age_seconds_live", age_s)
    diagnostics["state"] = {
        "last_update_success": bool(
            getattr(coordinator, "last_update_success", False)
        ),
        "source_status": provenance.get("source_status", data.get("status")),
        "degraded": provenance.get("degraded", data.get("degraded")),
        "weather_age_seconds": age_s,
        "last_fetch_age_min": (
            None if fetch_age_s is None else round(float(fetch_age_s) / 60.0, 1)
        ),
        "last_error": provenance.get("last_error", data.get("last_error")),
        "computed_at": data.get("computed_at"),
    }
    observer = getattr(coordinator, "_panel_weather", None)
    diagnostics["panel_weather"] = (observer.summary() if observer is not None
                                    else {"state": "unknown", "reason": "not_started"})
    diagnostics["forecast"] = _forecast_summary(data)
    diagnostics["store"] = _store_stats(coordinator)
    bootstrap_provenance = getattr(coordinator, "bootstrap_provenance", None)
    if callable(bootstrap_provenance):
        diagnostics["bootstrap_provenance"] = bootstrap_provenance()
    diagnostics["learners"] = async_redact_data(
        _learner_summary(coordinator, data), TO_REDACT
    )
    # v0.4 skill scoreboard (per-weather-stratum breakdown + gate verdict) and
    # quantile bin counts — coordinate-free by construction, still routed
    # through the redactor as defence in depth (SPEC §15/§11).
    # A failed weather fetch makes forecast data unavailable, but the
    # coordinator can still publish an independent nightly scoreboard verdict.
    scoreboard_data = getattr(coordinator, "data", None) or {}
    diagnostics["scoreboard"] = async_redact_data(
        _scoreboard_summary(coordinator, scoreboard_data), TO_REDACT
    )
    from . import _dc_review, _lead_time

    if hasattr(getattr(coordinator, "_store", None), "lead_day"):
        diagnostics["forecast_leads"] = _lead_time.diagnostics(coordinator)
    if days := _dc_review.recent(coordinator):
        diagnostics["dc_reviews"] = days
    if exclusions := _dc_review.exclusions(coordinator):
        diagnostics["dc_review_exclusions"] = exclusions
    diagnostics["day_projection_status"] = data.get("day_projection_status")
    if reporting := getattr(coordinator, "dc_reporting", None):
        diagnostics["dc_reporting"] = dict(reporting)
    diagnostics["counter_checks"] = dict(getattr(coordinator, "_counter_checks", {}))
    from ._shadow_trial import daily_summary, summary

    if counters := daily_summary(coordinator):
        diagnostics["inverter_counter_comparison"] = counters

    if trial := summary(coordinator):
        diagnostics["shadow_trial"] = trial
    diagnostics["quantiles"] = async_redact_data(
        _quantile_summary(coordinator), TO_REDACT
    )
    if isinstance(readiness := data.get("quantile_readiness"), dict):
        diagnostics["quantile_readiness"] = async_redact_data(readiness, TO_REDACT)
    # v0.16 ensemble-weather bands: enable flag, cached-payload age, member count
    # and hours covered. Coordinate-free (spread factors are per-hour ratios);
    # still routed through the redactor as defence in depth (SPEC §11.3).
    diagnostics["ensemble"] = async_redact_data(
        _ensemble_summary(coordinator), TO_REDACT
    )
    return diagnostics


def _forecast_summary(data: dict[str, Any]) -> dict[str, Any] | None:
    """Compact, coordinate-free summary of the last forecast.

    ``daily_kwh_dc`` is the DC (model-internal, learner/scoreboard-truth) local-
    day roll-up; ``daily_kwh_ac`` is the served AC sibling. The two were
    conflated as a single ``daily_kwh`` before v0.20.7 (SPEC-4), which read ~8 %
    high vs. the operator-facing AC energy — the split names which is which.
    """
    if not data:
        return None
    starts = data.get("slot_starts") or []
    return {
        "slot_count": len(starts),
        "first_slot": starts[0] if starts else None,
        "last_slot": starts[-1] if starts else None,
        "plane_names": list((data.get("plane_watts") or {}).keys()),
        "daily_kwh_dc": dict(data.get("daily_kwh") or {}),
        "daily_kwh_ac": dict(data.get("daily_kwh_ac") or {}),
        "hourly_count": len(data.get("hourly_wh") or {}),
    }


def _learner_summary(coordinator: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Compact, coordinate-free learner-state summary (SPEC §14.6).

    Live fields come straight from the coordinator's ``self.data`` (status per
    layer, current intraday scalar, rolling drift MAE, correction source). The
    persisted-state counts (day-ahead bias cells, per-channel shademap bin
    counts) come from an optional ``learner_state_summary()`` accessor the
    coordinator/store exposes; we never crash diagnostics if it is absent or
    raises (contract still stabilising — mirrors ``_store_stats``).
    """
    summary: dict[str, Any] = {
        "status": data.get(DATA_KEY_LEARNER_STATUS),
        "intraday_scalar": data.get(DATA_KEY_INTRADAY_SCALAR),
        "drift_mae": data.get(DATA_KEY_DRIFT_MAE),
        "correction_source": data.get(DATA_KEY_CORRECTION_SOURCE),
    }
    getter = getattr(coordinator, "learner_state_summary", None)
    if callable(getter):
        try:
            state = getter()
        except Exception as err:  # noqa: BLE001 -- diagnostics must not raise
            summary["state"] = {"error": repr(err)}
        else:
            if isinstance(state, dict):
                summary["state"] = state
            else:
                summary["state"] = {"available": False}
    else:
        summary["state"] = {"available": False}
    return summary


def _scoreboard_summary(coordinator: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Compact skill-scoreboard summary + per-stratum breakdown (SPEC §15.5).

    Reads the coordinator's ``DATA_KEY_SCOREBOARD`` summary (the shape
    ``core.scoreboard.scoreboard_summary`` emits): the engine daily-kWh / hourly
    MAE and the per-weather-stratum breakdown. Everything is read
    defensively — the scoreboard is optional / disable-able and the coordinator
    may not have populated it yet, so a missing summary yields
    ``{"available": False}`` rather than raising.
    """
    sb = data.get(DATA_KEY_SCOREBOARD)
    if not isinstance(sb, dict) or not sb:
        return {"available": False}
    return {
        "engine_daily_kwh_mae": sb.get("engine_daily_kwh_mae"),
        "engine_hourly_mae": sb.get("engine_hourly_mae"),
        "window_days": sb.get("window_days"),
        **{k: sb[k] for k in ("basis", "oldest_scored_date", "ac_daily", "dc_freshness", "dc_observed_hours",
                              "dc_operating_window") if k in sb},
        "scored_days": sb.get("scored_days"),
        "newest_scored_date": sb.get("newest_scored_date"),
        "last_checked_day": sb.get("last_checked_day"),
        # The per-weather-stratum breakdown (clear / mixed / overcast / fog).
        "strata": sb.get("strata"),
    }


def _quantile_summary(coordinator: Any) -> dict[str, Any]:
    """Per-bin quantile sample counts (SPEC §11.1).

    The quantile ring's per-bin sample counts come from an optional
    ``quantile_state_summary()`` accessor the coordinator/store exposes (mirrors
    ``learner_state_summary`` / ``store_stats``). We never crash diagnostics if
    it is absent or raises (contract still stabilising); the counts are
    geometry/weather bins, not the operator's location.
    """
    getter = getattr(coordinator, "quantile_state_summary", None)
    if not callable(getter):
        return {"available": False}
    try:
        state = getter()
    except Exception as err:  # noqa: BLE001 -- diagnostics must not raise
        return {"error": repr(err)}
    return state if isinstance(state, dict) else {"available": False}


def _ensemble_summary(coordinator: Any) -> dict[str, Any]:
    """Compact ensemble-weather diagnostics block (SPEC §11.3).

    Reads an optional ``ensemble_state_summary()`` accessor on the coordinator
    (mirrors ``quantile_state_summary`` / ``store_stats``): the enable flag, the
    cached payload's age in seconds, the representative member count, the hours
    currently carrying a usable spread and today's band source. Never crashes
    diagnostics if the accessor is absent or raises (contract still stabilising).
    """
    getter = getattr(coordinator, "ensemble_state_summary", None)
    if not callable(getter):
        return {"available": False}
    try:
        state = getter()
    except Exception as err:  # noqa: BLE001 -- diagnostics must not raise
        return {"error": repr(err)}
    return state if isinstance(state, dict) else {"available": False}


def _store_stats(coordinator: Any) -> dict[str, Any]:
    """Best-effort store statistics; tolerant of a coordinator without them.

    The glue's coordinator may expose ``store_stats()`` returning counts of
    the issued-forecast and daily-actuals logs. We never crash diagnostics if
    that method is absent (contract still stabilising).
    """
    getter = getattr(coordinator, "store_stats", None)
    if callable(getter):
        try:
            return dict(getter())
        except Exception as err:  # noqa: BLE001 -- diagnostics must not raise
            return {"error": repr(err)}
    return {"available": False}
