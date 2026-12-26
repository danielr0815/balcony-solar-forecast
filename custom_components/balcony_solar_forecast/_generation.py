"""Inputs, diagnostics and references held together for one engine pass."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, tzinfo
from types import MappingProxyType
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _iso
from .const import (
    BAND_SLOT_BIN,
    BAND_SLOT_ENSEMBLE,
    BAND_SLOT_ENVELOPE,
    BAND_SLOT_NEUTRAL,
    BAND_SOURCE_ENSEMBLE,
    BAND_SOURCE_ENVELOPE,
    BAND_SOURCE_LEARNED,
    DATA_KEY_BAND_SOURCE,
    DATA_KEY_BAND_SOURCE_AC,
    DATA_KEY_BAND_SOURCE_BY_DAY,
    DATA_KEY_BAND_SOURCE_BY_DAY_AC,
    SLOT_HOURS,
)
from .core import (
    ForecastResult,
    LearnerHooks,
    QuantileBands,
    ShademapState,
    SiteConfig,
    WeatherSeries,
)
from .core.quantile_readiness import positive_slot_readiness


@dataclass(frozen=True, slots=True)
class BoundHooks:
    hooks: LearnerHooks
    day_factor: Mapping[datetime, float]
    learned_bands: Mapping[datetime, QuantileBands]


@dataclass(frozen=True, slots=True)
class ForecastGeneration:
    site: SiteConfig
    weather: WeatherSeries
    now: datetime
    time_zone: str
    local_tz: tzinfo | None
    tz: tzinfo | None
    hooks: LearnerHooks
    result: ForecastResult
    day_factor: Mapping[datetime, float]
    shademap: ShademapState | None
    provenance: Mapping[str, str]
    diagnostics: Mapping[str, Any]
    inverter_eta: tuple[float | None, str]
    dc_bindings: str
    bands: Mapping[str, Any]
    fetched_at: datetime | None
    last_error: str | None
    ac_meter_source: str | None


def time_zone_state(coord: Any, at: datetime) -> tuple[str, tzinfo | None]:
    """Bind the configured name and the timezone used by HA's local helpers."""
    return coord.hass.config.time_zone, dt_util.as_local(at).tzinfo


def has_current_time_zone(coord: Any, generation: ForecastGeneration) -> bool:
    return time_zone_state(coord, generation.now) == (generation.time_zone, generation.local_tz)


def generation_for(coord: Any, result: ForecastResult | None) -> ForecastGeneration | None:
    generation = getattr(coord, "_generation", None)
    if generation is not None and generation.result is result:
        return generation
    return None


def freeze_metadata(metadata: Mapping[str, Any]) -> Mapping[str, Any]:
    """Own the dictionaries held by a generation, including nested metadata."""
    return MappingProxyType({
        key: freeze_metadata(value) if isinstance(value, Mapping) else value
        for key, value in metadata.items()
    })


def payload_metadata(metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Convert frozen internal metadata into the ordinary HA payload shape."""
    return {
        key: payload_metadata(value) if isinstance(value, Mapping) else value
        for key, value in metadata.items()
    }


def freeze_result(result: ForecastResult) -> ForecastResult:
    """The aligned tuples are already immutable. Seal the engine's rollups."""
    return replace(
        result,
        hourly_wh=MappingProxyType(dict(result.hourly_wh)),
        daily_kwh=MappingProxyType(dict(result.daily_kwh)),
        ac_hourly_wh=MappingProxyType(dict(result.ac_hourly_wh)),
        ac_daily_kwh=MappingProxyType(dict(result.ac_daily_kwh)),
        raw_hourly_wh=MappingProxyType(dict(result.raw_hourly_wh)),
        raw_daily_kwh=MappingProxyType(dict(result.raw_daily_kwh)),
        p10_hourly_wh=MappingProxyType(dict(result.p10_hourly_wh)),
        p50_hourly_wh=MappingProxyType(dict(result.p50_hourly_wh)),
        p90_hourly_wh=MappingProxyType(dict(result.p90_hourly_wh)),
        ac_p10_hourly_wh=MappingProxyType(dict(result.ac_p10_hourly_wh)),
        ac_p90_hourly_wh=MappingProxyType(dict(result.ac_p90_hourly_wh)),
    )


def band_metadata(
    result: ForecastResult, learned_bands: Mapping[datetime, QuantileBands],
    today: date, tz: tzinfo, enabled: bool, dated_days: int,
) -> Mapping[str, Any]:
    source, counts, evidence = published_band_attribution(result, learned_bands, today, tz)
    ac_source, ac_counts, _ = published_band_attribution(result, learned_bands, today, tz, ac=True)
    metadata: dict[str, Any] = {
        DATA_KEY_BAND_SOURCE: source,
        DATA_KEY_BAND_SOURCE_AC: ac_source,
        "quantile_readiness": {
            "enabled": enabled,
            "dated_days": dated_days,
            "by_day": positive_slot_readiness(
                ((start, watts, start in learned_bands and learned_bands[start].n > 0)
                 for start, watts in zip(result.slot_starts, result.total_watts, strict=True)),
                tz=tz,
            ),
        },
    }
    if counts:
        metadata[DATA_KEY_BAND_SOURCE_BY_DAY] = counts
    if ac_counts:
        metadata[DATA_KEY_BAND_SOURCE_BY_DAY_AC] = ac_counts
    if result.p10_watts:
        metadata["band_evidence_by_slot"] = {_iso(slot): label for slot, label in evidence.items()}
    return freeze_metadata(metadata)


def published_band_attribution(
    result: ForecastResult, learned_by_slot: Mapping[datetime, QuantileBands], today: date, tz: tzinfo,
    *, ac: bool = False,
) -> tuple[str, dict[str, dict[str, int]], dict[datetime, str]]:
    """Attribute changes to the published band on its own power basis."""
    point_curve, ceilings, low_curve, high_curve = (
        (result.ac_watts, result.ac_slot_ceilings, result.ac_p10_watts, result.ac_p90_watts)
        if ac else (result.total_watts, result.slot_ceilings, result.p10_watts, result.p90_watts)
    )
    counts: dict[str, dict[str, int]] = {}
    evidence = {}
    ensemble_today = learned_spread_today = False
    for i, (start, watts, ceiling) in enumerate(zip(result.slot_starts, point_curve, ceilings, strict=False)):
        learned = learned_by_slot.get(start)
        if learned is None or start in result.invalid_weather_slots:
            continue
        day = start.astimezone(tz).date()
        before_low = round(min(watts * learned.p10, ceiling) * SLOT_HOURS, 2)
        before_high = round(min(watts * learned.p90, ceiling) * SLOT_HOURS, 2)
        after_low = round(low_curve[i] * SLOT_HOURS, 2) if low_curve else before_low
        after_high = round(high_curve[i] * SLOT_HOURS, 2) if high_curve else before_high
        widened = after_low < before_low or after_high > before_high
        spread = before_low < before_high
        if widened:
            category = BAND_SLOT_ENVELOPE if spread else BAND_SLOT_ENSEMBLE
            evidence[start] = "mixed" if learned.n > 0 else "ensemble"
        else:
            point = round(watts * SLOT_HOURS, 2)
            category = BAND_SLOT_NEUTRAL if after_low == after_high == point else BAND_SLOT_BIN
            evidence[start] = "trained" if learned.n > 0 and watts > 0 else "neutral"
        day_counts = counts.setdefault(day.isoformat(), {
            BAND_SLOT_BIN: 0, BAND_SLOT_ENVELOPE: 0, BAND_SLOT_ENSEMBLE: 0, BAND_SLOT_NEUTRAL: 0,
        })
        day_counts[category] += 1
        if day == today:
            ensemble_today |= widened
            learned_spread_today |= spread
    source = BAND_SOURCE_LEARNED
    if ensemble_today:
        source = BAND_SOURCE_ENVELOPE if learned_spread_today else BAND_SOURCE_ENSEMBLE
    return source, counts, evidence
