"""Compact history of published intraday forecasts attached to a nightly issue."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from ._glue_util import _parse_aware_issue_stamp
from .const import (
    CLOUD_CLASSES,
    DATA_KEY_INTRADAY_SCALAR,
    DAY_AHEAD_BIAS_NEUTRAL,
    DAY_PART_SOLAR_BLEND_HALFWIDTH_H,
    DAY_PARTS,
    MIDDAY_SOLAR_HALFWIDTH_H,
    STATUS_FRESH,
)
from .core import solpos
from .core.bias import classify_forecast_slot, day_part_for_solar, regime_matches
from .core.measurement_quality import power_watts
from .core.plane_physics import static_beam_tau
from .core.provenance import bounded_provenance, digest

if TYPE_CHECKING:
    from ._generation import BoundHooks, ForecastGeneration
    from .core import BiasState, ForecastResult, SiteConfig, WeatherSeries

_KEY = "intraday_history"
# A quarter-hour cadence needs at most 100 records even on a 25-hour day.
_MAX_POINTS = 100
_HEADLINES = ("energy_today_kwh", "energy_today_kwh_ac")
_VALUE_KEYS = (
    *_HEADLINES, "power_now_w", "power_now_w_ac",
    DATA_KEY_INTRADAY_SCALAR,
)
_ORIGIN = "daily_origin"
_BIAS_KEYS = tuple((cloud, part) for cloud in CLOUD_CLASSES for part in DAY_PARTS)
_NIGHT = "night_headline"
_PANEL_WEATHER = "panel_weather"
_WEATHER_AGE = timedelta(seconds=90)
_WEATHER_VALUES = (
    "state", "reason", "forecast_class", "persistent_damping", "fog_likely", "forecast_generation",
)


def _stamp(value: object) -> datetime | None:
    return _parse_aware_issue_stamp(value) if isinstance(value, str) else None


def _archive_time(raw: dict[str, Any]) -> datetime | None:
    issued = _stamp(raw.get("issued_at"))
    archived = _stamp(raw.get("archived_at"))
    return max(issued, archived) if issued is not None and archived is not None else None


def _zone(value: object) -> tzinfo | None:
    if not isinstance(value, str):
        return None
    try:
        return dt_util.get_time_zone(value)
    except ValueError:
        return None


def _local_day(stamp: datetime, tz: tzinfo) -> date | None:
    try:
        return stamp.astimezone(tz).date()
    except (OverflowError, ValueError):
        return None


def _bias_parts(hours: float) -> tuple[str, ...]:
    """Include both anchors with positive weight in day_ahead_factor_solar."""
    for index, boundary in enumerate((-MIDDAY_SOLAR_HALFWIDTH_H, MIDDAY_SOLAR_HALFWIDTH_H)):
        if abs(hours - boundary) < DAY_PART_SOLAR_BLEND_HALFWIDTH_H:
            return DAY_PARTS[index:index + 2]
    return (day_part_for_solar(hours),)


def daily_origin(
    provenance: dict[str, str], weather: WeatherSeries, day: date, tz: tzinfo,
    site: SiteConfig, bound: BoundHooks, bias: BiasState | None, result: ForecastResult,
) -> tuple[str, ...]:
    """Compare day inputs, independently of the transient scalar and bands.

    Record both the value and the use of each trained coefficient. A weather
    change can select an existing cell without any change to its learned value.
    Comparing only the selected factors would misreport that as learning.
    """
    slots = []
    selected = set()
    shade = []
    beam_tau = bound.hooks.beam_tau
    for i, slot in enumerate(weather.slots):
        if slot.start.astimezone(tz).date() != day:
            continue
        slots.append(slot)
        if slot.start in bound.day_factor and result.dayahead_watts[i] > 0:
            cloud = classify_forecast_slot(
                slot, latitude=site.latitude, longitude=site.longitude, month=day.month,
            )
            hours = solpos.hours_from_solar_noon(slot.start, site.longitude)
            selected.update((cloud, part) for part in _bias_parts(hours))
        if beam_tau is None or not slot.usable:
            continue
        # Compare the pooled, shrunk corrections on the same solar path, even
        # when a DNI change alters the energy passing through those gates.
        az, el = solpos.sun_position(slot.midpoint, site.latitude, site.longitude)
        if el <= 0:
            continue
        doy = slot.midpoint.timetuple().tm_yday
        for plane in site.planes:
            prior = static_beam_tau(plane, az, el, doy)
            tau = beam_tau(plane.name, az, el, doy, prior)
            if tau != prior:
                shade.append((slot.start, plane.name, tau))
    cells = []
    for key in _BIAS_KEYS:
        theta = bias.get_bias(*key) if bias else DAY_AHEAD_BIAS_NEUTRAL
        # A fixed index identifies each cell. Empty is neutral, + means
        # selected, - keeps the comparison value for a possible class switch.
        use = "+" if key in selected else "-"
        cells.append("" if theta == DAY_AHEAD_BIAS_NEUTRAL else use + digest(theta))
    return (
        digest([provenance[key] for key in ("series_config_sha256", "model_contract", "integration_version")]),
        digest(slots),
        digest({"shade": shade, "eta": bound.hooks.inverter_efficiency}),
        *cells,
    )


def _attach_origin(point: dict[str, Any], data: dict[str, Any], generation: ForecastGeneration | None) -> None:
    if (generation is not None and generation.daily_origin is not None
            and generation.now == _stamp(data.get("computed_at"))
            and generation.provenance == data.get("provenance")):
        point[_ORIGIN] = list(generation.daily_origin)


def _night_row(raw: dict[str, Any], day: date, values: object) -> dict[str, Any] | None:
    # A publication made before the local day changed carried yesterday's
    # "today" headline even when its curve also covered the new day.
    tz = _zone(raw.get("issue_time_zone"))
    computed, issued, archived = (_stamp(raw.get(key)) for key in ("computed_at", "issued_at", "archived_at"))
    if (tz is None or raw.get("weather_day_complete") is not True or not isinstance(values, dict)
            or computed is None or issued is None or archived is None or not computed <= issued <= archived
            or _local_day(computed, tz) != day or _local_day(issued, tz) != day):
        return None
    row: dict[str, Any] = {"issued_at": issued.isoformat()}
    for key in _HEADLINES:
        value = values.get(key)
        if not isinstance(value, (int, float)) or (number := power_watts(value)) is None:
            return None
        row[key] = number
    return row


def freeze_headline(
    raw: dict[str, Any], data: dict[str, Any], generation: ForecastGeneration | None, day: date,
) -> None:
    """Freeze the published pair. Served curve sums can include the fast learner."""
    row = _night_row(raw, day, data)
    if row is not None:
        del row["issued_at"]  # already frozen in the outer issue
        _attach_origin(row, data, generation)
        raw[_NIGHT] = row


def _origin(point: dict[str, Any]) -> list[str] | None:
    value = point.get(_ORIGIN)
    if (isinstance(value, list) and len(value) == 3 + len(_BIAS_KEYS)
            and all(isinstance(item, str) and re.fullmatch(r"[a-f0-9]{64}", item) for item in value[:3])
            and all(isinstance(item, str) and (not item or re.fullmatch(r"[+-][a-f0-9]{64}", item))
                    for item in value[3:])):
        return list(value)
    return None


def _reason(before: Sequence[str] | None, after: Sequence[str] | None) -> str:
    if before is None or after is None or before[0] != after[0]:
        return "unknown"
    weather = before[1] != after[1]
    # Match like-for-like across the union of both issues' active keys.
    learner = before[2] != after[2] or any(
        (a.startswith("+") or b.startswith("+")) and a[1:] != b[1:]
        for a, b in zip(before[3:], after[3:], strict=True)
    )
    if weather:
        return "mixed" if learner else "weather"
    return "learner" if learner else "unknown"


def _daily_revisions(
    raw: dict[str, Any], day: date, points: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Only changes to displayed totals, compared with the preceding displayed pair."""
    night = _night_row(raw, day, raw.get(_NIGHT))
    rows = []
    previous_origin = None
    if night is not None:
        previous_origin = _origin(raw[_NIGHT])
        rows.append({**night, "kind": "night", "delta_ac_kwh": None, "delta_dc_kwh": None, "reason": "unknown"})
    for point in points:
        previous = rows[-1] if rows else None
        if previous is not None and all(point[key] == previous[key] for key in _HEADLINES):
            continue
        origin = _origin(point)
        rows.append({
            "kind": "revision" if previous is not None else "initial",
            "issued_at": point["issued_at"],
            **{key: point[key] for key in _HEADLINES},
            "delta_ac_kwh": round(point["energy_today_kwh_ac"] - previous["energy_today_kwh_ac"], 3)
            if previous is not None else None,
            "delta_dc_kwh": round(point["energy_today_kwh"] - previous["energy_today_kwh"], 3)
            if previous is not None else None,
            "reason": _reason(previous_origin, origin),
        })
        previous_origin = origin
    return rows


def _point(raw: object, not_before: datetime, day: date, tz: tzinfo) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    stamp = _stamp(raw.get("issued_at"))
    if stamp is None or stamp <= not_before or _local_day(stamp, tz) != day:
        return None
    point: dict[str, Any] = {"issued_at": stamp.isoformat()}
    for key in _VALUE_KEYS:
        value = raw.get(key)
        number = power_watts(value) if isinstance(value, (int, float)) else None
        if number is None or (key == DATA_KEY_INTRADAY_SCALAR and number == 0):
            return None
        point[key] = number
    return point


def _weather(
    raw: object, archived: datetime, issued: datetime, day: date, tz: tzinfo,
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    sampled = _stamp(raw.get("sampled_at"))
    captured = _stamp(raw.get("captured_at"))
    reference = _stamp(raw.get("reference_issued_at"))
    if (sampled is None or captured is None or reference is None
            or not reference <= sampled <= captured <= issued or sampled <= archived
            or issued - sampled > _WEATHER_AGE or _local_day(sampled, tz) != day):
        return None
    state, reason, forecast_class = (raw.get(key) for key in ("state", "reason", "forecast_class"))
    persistent, fog_likely = raw.get("persistent_damping"), raw.get("fog_likely")
    generation = raw.get("forecast_generation")
    if (state not in ("unknown", "warming_up", "steady", "common_change", "common_damping")
            or not isinstance(reason, str) or re.fullmatch(r"[a-z_]{1,64}", reason) is None
            or forecast_class not in ("unknown", "clear", "mixed", "overcast", "fog")
            or not isinstance(persistent, bool) or not isinstance(fog_likely, bool)
            or (persistent and state == "unknown")
            or (fog_likely and (not persistent or forecast_class != "fog"))
            or not isinstance(generation, str) or re.fullmatch(r"[1-9][0-9]{0,19}", generation) is None):
        return None
    regime = raw.get("forecast_regime")
    if "forecast_regime" in raw and (
        not regime_matches(forecast_class, regime) or (fog_likely and regime != "visibility_fog")
    ):
        return None
    return {
        **{key: raw[key] for key in _WEATHER_VALUES},
        **({"forecast_regime": regime} if regime is not None else {}),
        "sampled_at": sampled.isoformat(),
        "captured_at": captured.isoformat(),
        "reference_issued_at": reference.isoformat(),
    }


def _changed(point: dict[str, Any], previous: dict[str, Any]) -> bool:
    if any(point[key] != previous[key] for key in _VALUE_KEYS):
        return True
    weather = point.get(_PANEL_WEATHER, {})
    previous_weather = previous.get(_PANEL_WEATHER, {})
    return any(weather.get(key) != previous_weather.get(key) for key in (*_WEATHER_VALUES, "forecast_regime"))


def _points(raw: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Validate bounded chronological rows, retaining private comparison evidence."""
    history = raw.get(_KEY)
    if not isinstance(history, dict):
        return []
    points = history.get("points")
    zone = history.get("time_zone")
    if not isinstance(points, list) or zone != raw.get("issue_time_zone"):
        return []
    tz = _zone(zone)
    archived = _archive_time(raw)
    if tz is None or archived is None:
        return []
    last = archived
    clean = []
    for raw_point in points[-_MAX_POINTS:]:
        point = _point(raw_point, last, day, tz)
        if point is None:
            continue
        issued = datetime.fromisoformat(point["issued_at"])
        weather = _weather(raw_point.get(_PANEL_WEATHER), archived, issued, day, tz)
        if weather is not None:
            point[_PANEL_WEATHER] = weather
        if not clean or _changed(point, clean[-1]):
            if origin := _origin(raw_point):
                point[_ORIGIN] = origin
            clean.append(point)
            last = issued
    return clean


def public(raw: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Return the existing public short-history shape without private identities."""
    return [{key: value for key, value in point.items() if key != _ORIGIN} for point in _points(raw, day)]


def response_fields(raw: dict[str, Any], day: date) -> dict[str, Any]:
    """Return both optional histories from one validated read (REQ-API-0030)."""
    points = _points(raw, day)
    revisions = _daily_revisions(raw, day, points)
    for point in points:
        point.pop(_ORIGIN, None)
    return {
        **({_KEY: points} if points else {}),
        **({"daily_revisions": revisions} if revisions else {}),
    }


def record(coord, data: dict[str, Any]) -> None:
    """Attach the published values to an existing issue of the same configuration."""
    if data.get("status") != STATUS_FRESH:
        return
    issued = _stamp(data.get("issued_at"))
    computed = _stamp(data.get("computed_at"))
    zone = coord.hass.config.time_zone
    tz = _zone(zone)
    if tz is None or issued is None or computed is None or computed > issued:
        return
    day = _local_day(issued, tz)
    if day is None or _local_day(computed, tz) != day:
        return
    raw = coord._store.get_issued(day.isoformat())
    if not raw or raw.get("issue_time_zone") != zone:
        return
    previous_issue = _archive_time(raw)
    if previous_issue is None:
        return
    point = _point(data, previous_issue, day, tz)
    if point is None:
        return
    live_config = digest(coord._config_fingerprint())
    for provenance in (data.get("provenance"), raw.get("provenance")):
        if (bounded_provenance(provenance) or {}).get("config_sha256") != live_config:
            return
    history = raw.get(_KEY)
    if isinstance(history, dict) and history.get("time_zone") != zone:
        return
    observer = getattr(coord, "_panel_weather", None)
    if observer is not None:
        weather = _weather(observer.history_snapshot(), previous_issue, issued, day, tz)
        if weather is not None:
            point[_PANEL_WEATHER] = weather
    points = _points(raw, day)
    if points and (issued <= datetime.fromisoformat(points[-1]["issued_at"]) or not _changed(point, points[-1])):
        return
    _attach_origin(point, data, getattr(coord, "_generation", None))
    # Existing delayed saves and the final flush serialize this same issue
    # object. Intraday updates must not schedule their own writes (SPEC §16.3).
    # Also keep its identity for any shadow trial still in flight.
    raw[_KEY] = {"time_zone": zone, "points": [*points[-(_MAX_POINTS - 1):], point]}
