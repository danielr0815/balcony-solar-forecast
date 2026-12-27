"""In-process learner re-bootstrap — the ``run_bootstrap`` action (SPEC §12.2).

Owner: glue (bootstrap IO). The dev-machine CLI (``scripts/backfill.py``) rebuilds
the three learner states from ~2 years of history, but it needs a long-lived
token, the operator's exported ``site.json`` and a desktop Python. This module
runs the SAME reconstruction IN-PROCESS from the developer tools:

  * Weather: the shared HA-free Open-Meteo Previous-Runs fetch
    (``core.openmeteo_backfill``), driven with the integration's own aiohttp
    session (``aiohttp_client.async_get_clientsession``) — no token, chunked so a
    multi-year request cannot trip a provider limit.
  * Actuals: an IN-PROCESS recorder ``statistics_during_period`` read (in the
    recorder executor) over the planes' configured ``actual_entity`` — NOT the
    WebSocket API, so numeric row ``start`` values are epoch SECONDS; the reduce
    reuses ``_actuals._stat_row_hour_key`` whose magnitude test survives the
    historical seconds-vs-milliseconds bug (SPEC §9.7, regression-guarded).
  * Config: taken straight from the live coordinator (``coordinator._site``) — no
    ``site.json``, which is the whole point of the in-app path.

The pure reconstruction / bootstrap MATH is the SAME ``core.bootstrap_build``
the CLI uses (byte-identical bootstrap dict), run in the executor because it is a
multi-minute CPU job (~90 s desktop / 2-5 min in the HA container for 320 days).

Safety: ``dry_run`` defaults TRUE — the first call only fetches, reconstructs and
returns the validated replacement plan WITHOUT touching the store. Both modes
use ``coordinator.async_import_bootstrap``; an explicit ``dry_run: false`` saves
the replacement together with its rollback snapshot and refreshes the forecast.
A per-coordinator lock serialises the run
against the nightly training job and rejects a second concurrent ``run_bootstrap``
with a clear ServiceValidationError.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, date, datetime, timedelta

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import aiohttp_client
from homeassistant.util import dt as dt_util

from ._actuals import _stat_row_hour_key, power_statistics
from ._meter_bindings import conflicting_meters, dc_bindings
from .const import (
    BOOTSTRAP_DEFAULT_MAX_DAYS,
    BOOTSTRAP_KEY_BIAS,
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SHADEMAP,
    BOOTSTRAP_MAX_RANGE_DAYS,
    BOOTSTRAP_WEATHER_CHUNK_DAYS,
    DOMAIN,
)
from .core import horizon
from .core.bootstrap_build import (
    BOOTSTRAP_TRAINING_PROVENANCE,
    accumulate_days,
    add_recorder_hour,
    build_bootstrap_json,
)
from .core.openmeteo_backfill import fetch_weather_range

_LOGGER = logging.getLogger(__name__)

# Field names on the service call.
ATTR_ENTRY_ID = "entry_id"
ATTR_START_DATE = "start_date"
ATTR_END_DATE = "end_date"
ATTR_DRY_RUN = "dry_run"

# Emit an INFO progress line every this-many reconstructed days.
_PROGRESS_EVERY_DAYS = 50


async def async_run_bootstrap(
    hass: HomeAssistant, call: ServiceCall
) -> ServiceResponse:
    """Handle ``balcony_solar_forecast.run_bootstrap`` (SupportsResponse.ONLY)."""
    # Lazy import to avoid an import cycle at package load (_services imports us).
    from ._services import _bootstrap_target, _resolve_single_coordinator

    entry_id = call.data.get(ATTR_ENTRY_ID)
    coordinator = _resolve_single_coordinator(hass, entry_id)
    if entry_id is None:
        entry_id = next(iter(hass.data[DOMAIN]))
    importer = getattr(coordinator, "async_import_bootstrap", None)
    if not callable(importer):
        raise ServiceValidationError(
            "This installation does not support bootstrap import."
        )

    dry_run = bool(call.data.get(ATTR_DRY_RUN, True))

    async with coordinator._operations.work(mutate=True, reject_busy=True):
        start, end = _resolve_range(
            call.data.get(ATTR_START_DATE), call.data.get(ATTR_END_DATE)
        )
        summary = await _run_locked(hass, coordinator, importer, start, end, dry_run)
        summary["target"] = _bootstrap_target(coordinator, entry_id)
        return summary


def _check_zone(hass, zone):
    if (hass.config.time_zone, dt_util.DEFAULT_TIME_ZONE) != zone:
        raise ServiceValidationError("Home Assistant time zone changed during bootstrap. Please retry.")


async def _run_locked(
    hass: HomeAssistant,
    coordinator,
    importer,
    start: date,
    end: date,
    dry_run: bool,
) -> ServiceResponse:
    t0 = time.monotonic()
    site = coordinator._site
    if not any(getattr(p, "actual_entity", None) for p in site.planes):
        raise ServiceValidationError(
            "No plane has an 'actual_entity' configured; there is no measured "
            "history to re-bootstrap from."
        )
    zone = hass.config.time_zone, dt_util.DEFAULT_TIME_ZONE
    tz = dt_util.get_time_zone(zone[0]) or UTC

    _LOGGER.info(
        "run_bootstrap: fetching Open-Meteo weather %s..%s (dry_run=%s)",
        start, end, dry_run,
    )
    weather, as_issued = await _fetch_weather(hass, site, start, end)
    _check_zone(hass, zone)
    if not weather:
        raise ServiceValidationError(
            f"Open-Meteo returned no usable weather for {start}..{end}; the range "
            "may predate the Previous-Runs archive (since 01/2024)."
        )

    _LOGGER.info(
        "run_bootstrap: reading measured history from the recorder %s..%s", start, end
    )
    hourly_max_w: dict[str, dict[str, float]] = {}
    hourly_actuals = await _read_hourly_actuals(hass, site, start, end, max_w_out=hourly_max_w)
    _check_zone(hass, zone)
    if not hourly_actuals:
        raise ServiceValidationError(
            f"No measured module energy in the recorder for {start}..{end}; check "
            "that long-term statistics exist for the planes' actual_entity ids."
        )

    svf_by_plane = {p.name: horizon.sky_view_factor(p) for p in site.planes}

    acc = await hass.async_add_executor_job(
        _build_accumulator, site, weather, hourly_actuals, svf_by_plane, tz, hourly_max_w
    )
    _check_zone(hass, zone)
    if acc.days_used == 0:
        raise ServiceValidationError(
            "No usable days in the range (every day lacked measured actuals or "
            "failed the label gates); the bootstrap would be empty."
        )

    bootstrap = build_bootstrap_json(acc, site)
    summary = _summary(acc, bootstrap, start, end, as_issued)

    if not dry_run:
        _LOGGER.info(
            "run_bootstrap: importing the rebuilt bootstrap (%d bias cells, "
            "%d shademap bins, %d quantile bins)",
            summary["bias_cells"],
            summary["shademap_bins"],
            summary["quantile_bins"],
        )
    try:
        result = await importer(bootstrap, dry_run=True) if dry_run else await importer(bootstrap)
    except ValueError as err:
        raise ServiceValidationError(f"Bootstrap rejected on import: {err}") from err
    summary["imported"] = not dry_run
    if isinstance(result, dict) and "replaced_learners" in result:
        summary["import_plan"] = result
        if not dry_run:
            summary["replaced_learners"] = result["replaced_learners"]
            summary["bootstrap_provenance"] = result["bootstrap_provenance"]
            summary["imported"] = bool(result["replaced_learners"])
    summary["duration_s"] = round(time.monotonic() - t0, 1)
    if dry_run:
        summary["hint"] = (
            "Dry run: nothing imported. Re-run with dry_run: false to apply this "
            "bootstrap to the live learners."
        )
    _LOGGER.info(
        "run_bootstrap done: %d/%d days used, imported=%s, %.1fs",
        acc.days_used, acc.days_used + acc.days_skipped, summary["imported"],
        summary["duration_s"],
    )
    return summary


def _resolve_range(
    raw_start: str | None, raw_end: str | None
) -> tuple[date, date]:
    """Resolve the [start, end] LOCAL date range with sane defaults.

    Default end is yesterday (local); default start is today - N days (a cap —
    days without actuals are skipped, so an over-wide start self-corrects).
    An explicit FUTURE end_date is clamped to yesterday (it can carry no
    actuals — erroring would punish a fat-finger, SPEC §12.2); an explicit
    span wider than BOOTSTRAP_MAX_RANGE_DAYS is REJECTED, because unlike the
    capped default it would not self-correct cheaply (one service call would
    fetch + reconstruct for hours). Raises ServiceValidationError on
    unparseable dates or an inverted range.
    """
    today = dt_util.now().date()
    yesterday = today - timedelta(days=1)
    if raw_end is None:
        end = yesterday
    else:
        end = min(_parse_date(raw_end, "end_date"), yesterday)
    if raw_start is None:
        start = today - timedelta(days=BOOTSTRAP_DEFAULT_MAX_DAYS)
    else:
        start = _parse_date(raw_start, "start_date")
    if end < start:
        raise ServiceValidationError(
            f"end_date ({end.isoformat()}) is before start_date "
            f"({start.isoformat()})."
        )
    if (end - start).days + 1 > BOOTSTRAP_MAX_RANGE_DAYS:
        raise ServiceValidationError(
            f"Date range {start.isoformat()}..{end.isoformat()} spans "
            f"{(end - start).days + 1} days; the maximum is "
            f"BOOTSTRAP_MAX_RANGE_DAYS ({BOOTSTRAP_MAX_RANGE_DAYS}). Narrow "
            "the range or run consecutive bootstraps."
        )
    return start, end


def _parse_date(raw: str, field: str) -> date:
    try:
        return date.fromisoformat(str(raw))
    except (ValueError, TypeError) as err:
        raise ServiceValidationError(
            f"Invalid {field} '{raw}'; expected ISO format YYYY-MM-DD."
        ) from err


async def _fetch_weather(
    hass: HomeAssistant, site, start: date, end: date
) -> tuple[list, bool]:
    """Fetch hourly as-issued weather over [start, end], chunked (SPEC §12.2).

    Splits the range into consecutive windows and calls the shared HA-free
    Previous-Runs fetch per window (each degrades to the Historical Forecast API
    on its own), concatenating the records. ``as_issued`` is True only if EVERY
    window returned as-issued forecast data. A provider failure that even the
    per-window degrade cannot recover raises, mapped to a ServiceValidationError
    by the caller.
    """
    session = aiohttp_client.async_get_clientsession(hass)
    zone = hass.config.time_zone, dt_util.DEFAULT_TIME_ZONE
    tz = dt_util.get_time_zone(zone[0]) or UTC
    records: list = []
    all_as_issued = True
    for win_start, win_end in _date_windows(start, end, BOOTSTRAP_WEATHER_CHUNK_DAYS):
        try:
            chunk, chunk_issued = await fetch_weather_range(
                session,
                latitude=site.latitude,
                longitude=site.longitude,
                start=win_start,
                end=win_end,
                tz=tz,
            )
        except Exception:  # noqa: BLE001 - never expose location or provider content
            break
        _check_zone(hass, zone)
        records.extend(chunk)
        all_as_issued = all_as_issued and chunk_issued
    else:
        return records, all_as_issued
    raise ServiceValidationError("Open-Meteo weather fetch failed")


def _date_windows(
    start: date, end: date, window_days: int
) -> list[tuple[date, date]]:
    """Split the inclusive [start, end] date span into <= window_days chunks."""
    windows: list[tuple[date, date]] = []
    cur = start
    step = timedelta(days=window_days - 1)
    while cur <= end:
        win_end = min(cur + step, end)
        windows.append((cur, win_end))
        cur = win_end + timedelta(days=1)
    return windows


async def _read_hourly_actuals(
    hass: HomeAssistant, site, start: date, end: date,
    *, max_w_out: dict[str, dict[str, float]] | None = None,
) -> dict[str, dict[str, float]]:
    """Per-module hourly measured DC energy over [start, end] (recorder, executor).

    In-process ``statistics_during_period`` at hourly period over the planes'
    ``actual_entity`` ids, reduced to ``{module_name: {iso_utc_hour: wh}}`` — the
    exact shape ``accumulate_days`` consumes. The reduce keys hours via
    ``_stat_row_hour_key`` (epoch SECONDS from the in-process API; the magnitude
    test survives the seconds-vs-ms bug). Raises ServiceValidationError when the
    recorder is not set up. When requested, ``max_w_out`` receives an independent
    module/hour map of plausible recorder peaks for geometric training.
    """
    if conflicts := conflicting_meters(site):
        raise ServiceValidationError(
            "Resolve conflicting measurement bindings before reading history: "
            + ", ".join(sorted(conflicts))
        )
    entity_by_module = dc_bindings(site)
    stat_ids = set(entity_by_module.values())
    # Use the same local midnights as the weather windows and accumulator.
    tz = dt_util.get_time_zone(hass.config.time_zone) or UTC
    start_dt = datetime(start.year, start.month, start.day, tzinfo=tz)
    nxt = end + timedelta(days=1)
    end_dt = datetime(nxt.year, nxt.month, nxt.day, tzinfo=tz)

    try:
        from homeassistant.components.recorder import get_instance
    except ImportError as err:  # pragma: no cover - recorder always present in HA
        raise ServiceValidationError(
            "The recorder integration is not available; cannot read history."
        ) from err

    try:
        instance = get_instance(hass)
    except (KeyError, RuntimeError, AttributeError) as err:
        raise ServiceValidationError(
            "The recorder integration is not set up; cannot read measured "
            "history for the re-bootstrap."
        ) from err

    def _read() -> dict[str, dict[str, float]]:
        rejected: dict[str, str] = {}
        stats = power_statistics(
            hass, start_dt, end_dt, stat_ids, period="hour", fields={"mean", "max"},
            signed=False, retain_invalid=True, rejected_out=rejected,
        )
        if rejected:
            reasons = ", ".join(f"{entity} ({reason})" for entity, reason in rejected.items())
            raise ServiceValidationError(f"Unusable Recorder power statistics: {reasons}")
        return _reduce_stats(stats, entity_by_module, max_w_out=max_w_out)

    return await instance.async_add_executor_job(_read)


def _reduce_stats(
    stats: dict[str, list[dict]],
    entity_by_module: dict[str, str],
    *, max_w_out: dict[str, dict[str, float]] | None = None,
) -> dict[str, dict[str, float]]:
    """Fold recorder hourly ``mean`` rows into ``{module: {iso_hour: wh}}`` (pure).

    A mean power (W) over one hour integrates to Wh. Missing means and rows
    with an unparseable ``start`` are skipped. A present but invalid mean leaves
    a NaN marker for the core to reject the whole day. Kept separate so a test can exercise the
    seconds-epoch reduce without a recorder.
    """
    out: dict[str, dict[str, float]] = {}
    for module, entity_id in entity_by_module.items():
        rows = stats.get(entity_id)
        if not rows:
            continue
        bucket: dict[str, float] = {}
        peaks: dict[str, float] | None = {} if max_w_out is not None else None
        for row in rows:
            if not isinstance(row, dict):
                continue
            add_recorder_hour(bucket, peaks, _stat_row_hour_key(row.get("start")), row)
        if max_w_out is not None and peaks:
            max_w_out[module] = peaks
        if bucket:
            out[module] = bucket
    return out


def _build_accumulator(site, weather, hourly_actuals, svf_by_plane, tz, hourly_max_w=None):
    """Run the pure reconstruction in the executor with periodic progress logs."""

    def _progress(done: int, total: int) -> None:
        if done % _PROGRESS_EVERY_DAYS == 0 or done == total:
            _LOGGER.info("run_bootstrap: reconstructed %d/%d days", done, total)

    return accumulate_days(
        site,
        weather,
        hourly_actuals,
        svf_by_plane=svf_by_plane,
        tz=tz,
        progress_cb=_progress,
        require_complete_day=True,
        hourly_max_w=hourly_max_w,
    )


def _summary(
    acc,
    bootstrap: dict,
    start: date,
    end: date,
    as_issued: bool,
) -> dict:
    """Build the always-returned re-bootstrap summary from the accumulator + JSON."""
    bias = bootstrap.get(BOOTSTRAP_KEY_BIAS, {}).get("cells", {})
    channels = bootstrap.get(BOOTSTRAP_KEY_SHADEMAP, {}).get("channels", {})
    quant = bootstrap.get(BOOTSTRAP_KEY_QUANTILE, {}).get("bins", {})
    return {
        "days_used": acc.days_used,
        "days_skipped": acc.days_skipped,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "weather_source": "as_issued" if as_issued else "analysis_fallback",
        **bootstrap.get("weather_provenance", {}),
        BOOTSTRAP_TRAINING_PROVENANCE: bootstrap[BOOTSTRAP_TRAINING_PROVENANCE],
        "bias_cells": len(bias),
        "shademap_channels": len(channels),
        "shademap_bins": sum(len(b) for b in channels.values()),
        "shademap_samples": acc.shade_samples,
        "quantile_bins": len(quant),
        "quantile_samples": acc.quantile_samples,
    }
