"""Pure builder for the generated observability Lovelace dashboard (SPEC §18.2).

The ``install_dashboard`` service (see :mod:`._services`) writes a full Lovelace
config into a UI-created (empty) dashboard, wiring every card to the INSTALL's
REAL entity ids instead of the reference install's hardcoded object_ids. This
module holds the two PURE, Home-Assistant-free functions that do the shaping so
they unit-test bare (the service glue that resolves the entity registry / the
lovelace collection lives in ``_services.py``):

  * :func:`collect_entity_map` — turn a config entry's registry entries into a
    ``{key: entity_id}`` map (``key`` = the unique_id suffix, i.e. the stable
    ``f"{entry_id}_{key}"`` contract every entity uses — NOT the name-derived
    object_id, which diverges, e.g. ``learner_status_fast`` →
    ``sensor.…_fast_learner_status``).
  * :func:`build_dashboard_config` — generate the operator views wired to the
    installation's real ids, omitting unavailable bindings and using the
    bundled power-history and shade-profile cards.

Both functions stay import-light: only :mod:`.const` (itself HA-free) is
imported, including the shared sensor keys.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .const import (
    BINARY_SENSOR_DEGRADED,
    DATE_SHADE_PROFILE_DATE,
    SELECT_SHADE_PROFILE_MODULE,
    SENSOR_DAY_PROJECTION,
    SENSOR_DRIFT_BIAS_CORRECTED,
    SENSOR_DRIFT_MAE_CORRECTED,
    SENSOR_ENERGY_TODAY,
    SENSOR_ENERGY_TODAY_DC,
    SENSOR_ENERGY_TODAY_P10,
    SENSOR_ENERGY_TODAY_P90,
    SENSOR_FORECAST_DAILY_KWH_MAE,
    SENSOR_FORECAST_HOURLY_MAE,
    SENSOR_INTRADAY_SCALAR,
    SENSOR_LAST_FETCH_AGE,
    SENSOR_LEARNER_STATUS_DAY_AHEAD,
    SENSOR_LEARNER_STATUS_FAST,
    SENSOR_LEARNER_STATUS_SLOW,
    SENSOR_MEASURED_AC_POWER,
    SENSOR_MEASURED_DC_TOTAL,
    SENSOR_POWER_NOW,
    SENSOR_POWER_NOW_DC,
    SENSOR_SHADE_PROFILE,
    SENSOR_SOURCE_STATUS,
)

# The marker key stamped at the top of every config this service writes. Its
# PRESENCE is the idempotent-refresh / safe-overwrite signal (the safety gate
# refuses to clobber a non-empty dashboard that LACKS it); its VALUE is the
# integration version that generated the config.
MANAGED_MARKER = "bsf_managed"

# The bundled shade-profile card (served + auto-registered by _frontend.py). It
# REPLACES the opt-in HACS apexcharts snippet in the generated dashboard.
_SHADE_PROFILE_CARD = "custom:balcony-shade-profile-card"
# The bundled power-history card (served + auto-registered by _frontend.py). It
# REPLACES the messy per-module "Measured DC power" history-graph with stacked
# hourly production bars per module + a dashed forecast line.
_POWER_HISTORY_CARD = "custom:balcony-power-history-card"
_SUMMARY_CARD = "custom:balcony-forecast-summary-card"
_SUMMARY_INPUTS = ("projection_sensor", "score_sensor", "dc_sensor", "ac_sensor")
_NO_MODULE_TOTAL = "Module history requires an available DC total sensor."

# Every INTEGRATION-OWNED entity key the dashboard can reference (the measured-
# power ids are dynamic and handled separately). A key absent from the
# entity_map is reported in the response's ``missing_entities`` and its card/row
# is omitted.
DASHBOARD_ENTITY_KEYS: tuple[str, ...] = (
    SENSOR_FORECAST_DAILY_KWH_MAE,
    SENSOR_FORECAST_HOURLY_MAE,
    SENSOR_ENERGY_TODAY,
    SENSOR_DAY_PROJECTION,
    SENSOR_POWER_NOW,
    SENSOR_MEASURED_DC_TOTAL,
    SENSOR_MEASURED_AC_POWER,
    SENSOR_POWER_NOW_DC,
    SENSOR_ENERGY_TODAY_DC,
    SENSOR_ENERGY_TODAY_P10,
    SENSOR_ENERGY_TODAY_P90,
    SENSOR_SOURCE_STATUS,
    BINARY_SENSOR_DEGRADED,
    SENSOR_LAST_FETCH_AGE,
    SENSOR_LEARNER_STATUS_FAST,
    SENSOR_LEARNER_STATUS_SLOW,
    SENSOR_LEARNER_STATUS_DAY_AHEAD,
    SENSOR_INTRADAY_SCALAR,
    SENSOR_DRIFT_MAE_CORRECTED,
    SENSOR_DRIFT_BIAS_CORRECTED,
    SENSOR_SHADE_PROFILE,
    SELECT_SHADE_PROFILE_MODULE,
    DATE_SHADE_PROFILE_DATE,
)


# ---------------------------------------------------------------------------
# Entity-map collection (pure).
# ---------------------------------------------------------------------------


def collect_entity_map(
    registry_entries: Iterable[Any], entry_id: str, *, ac_configured: bool = True, dc_configured: bool = True
) -> dict[str, str]:
    """Build ``{key: entity_id}`` for one config entry's registry entries.

    ``key`` is the unique_id with the ``f"{entry_id}_"`` prefix stripped — the
    stable contract every entity sets (``BalconyForecastEntity.__init__``), which
    is what :func:`build_dashboard_config` looks entities up by. Entries whose
    unique_id does not carry the prefix (foreign entry), or that are disabled,
    are skipped; a disabled entity has no live entity to bind a card to.
    """
    prefix = f"{entry_id}_"
    out: dict[str, str] = {}
    for entry in registry_entries:
        uid = getattr(entry, "unique_id", None)
        if not isinstance(uid, str) or not uid.startswith(prefix):
            continue
        if getattr(entry, "disabled_by", None) is not None:
            continue
        entity_id = getattr(entry, "entity_id", None)
        if not isinstance(entity_id, str) or not entity_id:
            continue
        out[uid[len(prefix):]] = entity_id
    # HA restores old registry entries after a meter is removed. An offline
    # configured meter must still be wired, so never filter by current state.
    if not ac_configured:
        out.pop(SENSOR_MEASURED_AC_POWER, None)
        out.pop(SENSOR_DAY_PROJECTION, None)
    if not dc_configured:
        out.pop(SENSOR_MEASURED_DC_TOTAL, None)
    return out


def missing_entity_keys(entity_map: dict[str, str]) -> list[str]:
    """The dashboard entity keys absent from ``entity_map`` (sorted, for the
    service response's ``missing_entities``)."""
    return sorted(k for k in DASHBOARD_ENTITY_KEYS if k not in entity_map)


# ---------------------------------------------------------------------------
# Config-shape helpers (pure).
# ---------------------------------------------------------------------------


def config_is_empty(config: Any) -> bool:
    """Recognize plain empty Lovelace layouts before replacing foreign config."""
    if not isinstance(config, dict) or config.keys() - {"title", "views"}:
        return False
    views = config.get("views", [])
    if not isinstance(views, list):
        return False
    return all(
        isinstance(view, dict)
        and not view.keys() - {"title", "path", "type", "cards", "sections", "badges"}
        and view.get("type", "masonry") in ("masonry", "sections", "panel", "sidebar")
        and all(view.get(key, []) == [] for key in ("cards", "sections", "badges"))
        for view in views
    )


def is_managed(config: Any) -> bool:
    """True if ``config`` carries our :data:`MANAGED_MARKER` (we wrote it)."""
    return isinstance(config, dict) and MANAGED_MARKER in config


# ---------------------------------------------------------------------------
# The builder (pure).
# ---------------------------------------------------------------------------


def build_dashboard_config(
    *,
    entity_map: dict[str, str],
    measured_entities: list[tuple[str, str]],
    version: str,
    entry_id: str | None = None,
    language: str = "en",
    dc_full_site: bool = True,
) -> dict[str, Any]:
    """Assemble four Lovelace views in the configured Home Assistant language.

    ``entity_map`` maps entity KEY (unique_id suffix) → real entity_id;
    ``measured_entities`` is ``[(plane_name, entity_id), ...]`` for the planes'
    measured DC-power sensors. Only the presence of bindings is relevant;
    individual names and IDs are never published in the generated config.
    ``version`` stamps the :data:`MANAGED_MARKER`.

    A card referencing an entity missing from ``entity_map`` is omitted; an
    entities-card drops just that row.
    """
    german = language.lower().replace("_", "-").split("-", 1)[0] == "de"
    labels = _GERMAN if german else {}
    today: list[dict[str, Any]] = []
    history: list[dict[str, Any]] = []
    modules: list[dict[str, Any]] = []
    diagnosis: list[dict[str, Any]] = []

    _add_today(today, entity_map, german=german)
    _add_forecast_band(today, entity_map)
    _add_forecast_history(history, entity_map, dc_full_site=dc_full_site)
    _add_measured_power(history, entity_map, measured_entities)
    if SENSOR_MEASURED_DC_TOTAL in entity_map:
        history.append({"type": "markdown", "content": _HISTORY_NOTE})
    _add_measurement_health(modules, entity_map)
    _add_shade_profile_card(modules, entity_map)
    _add_shademap_markdown(modules)
    _add_learners(diagnosis, entity_map)
    _add_measurement_health(diagnosis, entity_map)
    _add_scoreboard(diagnosis, entity_map)
    _add_dc_diagnostics(diagnosis, entity_map)
    _add_drift_trend(diagnosis, entity_map)

    views = []
    for path, title, icon, cards in (
        ("forecast", "Today", "mdi:solar-power", today),
        ("history", "History", "mdi:chart-line", history),
        ("modules", "Modules", "mdi:solar-panel", modules),
        ("diagnostics", "Diagnostics", "mdi:stethoscope", diagnosis),
    ):
        for card in cards:
            if entry_id is not None and card["type"] in (_SHADE_PROFILE_CARD, _POWER_HISTORY_CARD, _SUMMARY_CARD):
                card["entry_id"] = entry_id
                # Keep the configured roles when discarding transient entity IDs.
                # Otherwise registry discovery revives meters removed from the site.
                if card.get("display") == "health":
                    card["measurement_roles"] = [field for field in ("ac_sensor", "dc_sensor") if field in card]
                # Resolve stable unique IDs instead of saving renameable entity IDs.
                for field in ("sensor", "module_select", "date_entity", "total_sensor", "forecast_sensor",
                              *_SUMMARY_INPUTS):
                    card.pop(field, None)
            title_key = card.get("title", "")
            if title_key in labels:
                card["title"] = labels[title_key]
            if card.get("content", "") in labels:
                card["content"] = labels[card["content"]]
            for row in card.get("entities", ()):
                for field in ("name", "label"):
                    if row.get(field) in labels:
                        row[field] = labels[row[field]]
        views.append({"title": labels.get(title, title), "path": path, "icon": icon, "cards": cards})

    return {MANAGED_MARKER: version, "title": "Balcony Solar Forecast", "views": views}


# ---------------------------------------------------------------------------
# Per-card builders.
# ---------------------------------------------------------------------------


def _row(entity_map: dict[str, str], key: str, name: str) -> dict[str, Any] | None:
    """An entities-card row for ``key``, or None if that entity is absent."""
    entity_id = entity_map.get(key)
    if entity_id is None:
        return None
    return {"entity": entity_id, "name": name}


def _has_entity_row(rows: list[dict[str, Any]]) -> bool:
    return any("entity" in row for row in rows)


def _add_today(cards, entity_map, *, german: bool) -> None:
    rows = [row for key, name in (
        (SENSOR_MEASURED_AC_POWER, "Measured power now (AC)"),
        (SENSOR_POWER_NOW, "Forecast power now (AC)"),
        (SENSOR_ENERGY_TODAY, "Forecast for the full day (AC)"),
    ) if (row := _row(entity_map, key, name)) is not None]
    if rows:
        cards.append({"type": "entities", "title": "AC power and energy", "show_header_toggle": False,
                      "entities": rows})

    projection = entity_map.get(SENSOR_DAY_PROJECTION)
    if projection is None:
        if rows:
            if SENSOR_MEASURED_AC_POWER in entity_map:
                content = ("Der Tagesendstand mit Messung ist derzeit nicht verfügbar." if german else
                           "The end-of-day estimate with measurements is currently unavailable.")
            else:
                content = ("Für einen Tagesendstand mit Messung fehlen AC-Messwerte." if german else
                           "An end-of-day estimate with measurements requires AC readings.")
            cards.append({"type": "markdown", "title": "Expected end-of-day energy (AC)", "content": content})
        return

    cards.append({
        "type": _SUMMARY_CARD, "title": "Expected end-of-day energy (AC)",
        "display": "projection", "projection_sensor": projection,
    })


def _add_measurement_health(cards: list[dict[str, Any]], entity_map: dict[str, str]) -> None:
    sources = {
        field: entity_map[key] for field, key in (
            ("dc_sensor", SENSOR_MEASURED_DC_TOTAL),
            ("ac_sensor", SENSOR_MEASURED_AC_POWER),
        ) if key in entity_map
    }
    if sources:
        cards.append({
            "type": _SUMMARY_CARD, "title": "Measurement availability",
            "display": "health", **sources,
        })


def _add_scoreboard(
    cards: list[dict[str, Any]],
    entity_map: dict[str, str],
) -> None:
    """Skill scoreboard (SPEC §15.2/§15.1): the engine's forecast MAE metrics."""
    rows: list[dict[str, Any]] = []
    for key, name in (
        (SENSOR_FORECAST_DAILY_KWH_MAE, "Forecast daily-kWh MAE"),
        (SENSOR_FORECAST_HOURLY_MAE, "Forecast hourly MAE"),
    ):
        row = _row(entity_map, key, name)
        if row is not None:
            rows.append(row)
    if _has_entity_row(rows):
        cards.append(
            {
                "type": "entities",
                "title": "Skill scoreboard",
                "show_header_toggle": False,
                "entities": rows,
            }
        )
    if daily := entity_map.get(SENSOR_FORECAST_DAILY_KWH_MAE):
        cards.append({
            "type": _SUMMARY_CARD, "title": "Last forecast evaluation (DC)",
            "display": "score", "score_sensor": daily,
        })

def _add_forecast_history(
    cards: list[dict[str, Any]], entity_map: dict[str, str], *, dc_full_site: bool,
) -> None:
    """Pair forecast and measured power on the same basis (SPEC §18.1)."""
    forecast_ac = _row(entity_map, SENSOR_POWER_NOW, "Forecast")
    measured_ac = _row(entity_map, SENSOR_MEASURED_AC_POWER, "Measured")
    forecast_dc = _row(entity_map, SENSOR_POWER_NOW_DC, "Forecast")
    measured_dc = _row(entity_map, SENSOR_MEASURED_DC_TOTAL, "Measured (metered modules)")
    if forecast_ac is not None and measured_ac is not None:
        title, rows = "Forecast vs. measured (AC power)", [forecast_ac, measured_ac]
    elif forecast_dc is not None and measured_dc is not None and dc_full_site:
        title, rows = "Forecast vs. measured (DC power)", [forecast_dc, measured_dc]
    elif forecast_ac is not None:
        title, rows = "Forecast (AC power)", [forecast_ac]
    elif forecast_dc is not None:
        title, rows = "Forecast (DC power)", [forecast_dc]
    else:
        return
    cards.append(
        {
            "type": "history-graph",
            "title": title,
            "hours_to_show": 72,
            "entities": rows,
        }
    )


def _add_dc_diagnostics(
    cards: list[dict[str, Any]], entity_map: dict[str, str]
) -> None:
    """Model-internal DC view + the AC-meter-calibrated inverter η (Phase 4).

    A lean diagnostic ``entities`` card so the operator can still see the DC
    model — now that the main power/energy sensors report AC — alongside the
    learned DC→AC efficiency. The DC curve remains the self-learning / scoreboard
    truth (SPEC §6.5); these two rows read the unchanged DC data keys. The learned
    site η (``inverter_efficiency_learned``) rides as an attribute of the AC
    ``power_production_now`` sensor (it has no scalar entity of its own), so it is
    surfaced here via an ``attribute`` entities-row — a built-in row type, not a
    custom card. Gated on the two DC diagnostic sensors existing; the η row is
    added only when the AC power sensor is present.
    """
    rows: list[dict[str, Any]] = []
    for key, name in (
        (SENSOR_POWER_NOW_DC, "Forecast power now (DC model)"),
        (SENSOR_ENERGY_TODAY_DC, "Forecast energy today (DC model)"),
    ):
        row = _row(entity_map, key, name)
        if row is not None:
            rows.append(row)
    if not rows:
        return
    ac_power = entity_map.get(SENSOR_POWER_NOW)
    if ac_power is not None:
        rows.append(
            {
                "type": "attribute",
                "entity": ac_power,
                "attribute": "inverter_efficiency_learned",
                "name": "Learned inverter η (AC-meter calibrated)",
            }
        )
    cards.append(
        {
            "type": "entities",
            "title": "DC model & inverter calibration (diagnostic)",
            "show_header_toggle": False,
            "entities": rows,
        }
    )


def _add_measured_power(
    cards: list[dict[str, Any]],
    entity_map: dict[str, str],
    measured_entities: list[tuple[str, str]],
) -> None:
    """Measured production per module (ground truth) — the bundled power card.

    When the measured-total sensor exists (at least one plane has an
    ``actual_entity``), use the bundled ``balcony-power-history-card``: stacked
    hourly production bars per module (M1…M8) + a dashed forecast line, reading
    the module list + hourly LTS itself. It REPLACES the messy 8-line
    per-module history-graph.

    A missing total can be acknowledged without embedding private bindings in
    the shared Lovelace configuration.
    """
    total = entity_map.get(SENSOR_MEASURED_DC_TOTAL)
    if total is not None:
        card: dict[str, Any] = {
            "type": _POWER_HISTORY_CARD,
            "total_sensor": total,
            # Title spells out the SHARED DC basis: the stacked bars are the
            # measured per-module DC production AND the dashed line is the DC
            # forecast (wh_period is the DC model curve; the issued ring's
            # hourly_wh is explicitly DC — SPEC §18.4). Claiming "AC" for the
            # line here made the overlay read as a mixed-unit comparison.
            "title": "Production per module (measured DC · forecast DC)",
        }
        forecast = entity_map.get(SENSOR_ENERGY_TODAY)
        if forecast is not None:
            card["forecast_sensor"] = forecast
        cards.append(card)
        return

    if measured_entities:
        cards.append({"type": "markdown", "content": _NO_MODULE_TOTAL})


def _add_forecast_band(
    cards: list[dict[str, Any]], entity_map: dict[str, str]
) -> None:
    """Today's P10 / P50 / P90 band (SPEC §11/§11.2)."""
    rows: list[dict[str, Any]] = []
    for key, name in (
        (SENSOR_ENERGY_TODAY_P10, "P10 (conservative)"),
        (SENSOR_ENERGY_TODAY, "Point forecast (planning)"),
        (SENSOR_ENERGY_TODAY_P90, "P90 (optimistic)"),
    ):
        row = _row(entity_map, key, name)
        if row is not None:
            rows.append(row)
    if rows:
        cards.append(
            {
                "type": "entities",
                "title": "Today's forecast band (P10 / P50 / P90)",
                "show_header_toggle": False,
                "entities": rows,
            }
        )


def _add_learners(
    cards: list[dict[str, Any]], entity_map: dict[str, str]
) -> None:
    """Learner status + drift MAE + degradation source (SPEC §9/§13)."""
    head: list[dict[str, Any]] = []
    for key, name in (
        (SENSOR_SOURCE_STATUS, "Source status (degradation ladder)"),
        (BINARY_SENSOR_DEGRADED, "Degraded"),
        (SENSOR_LAST_FETCH_AGE, "Weather image age"),
    ):
        row = _row(entity_map, key, name)
        if row is not None:
            head.append(row)
    learners: list[dict[str, Any]] = []
    for key, name in (
        (SENSOR_LEARNER_STATUS_FAST, "Fast (intraday) learner"),
        (SENSOR_LEARNER_STATUS_SLOW, "Shademap (slow) learner"),
        (SENSOR_LEARNER_STATUS_DAY_AHEAD, "Day-ahead bias"),
        (SENSOR_INTRADAY_SCALAR, "Intraday scalar (applied)"),
        (SENSOR_DRIFT_MAE_CORRECTED, "Drift MAE (hourly error magnitude, 7d)"),
        (SENSOR_DRIFT_BIAS_CORRECTED, "Corrected daily bias (+ over / − under, 7d)"),
    ):
        row = _row(entity_map, key, name)
        if row is not None:
            learners.append(row)
    rows = list(head)
    if learners:
        rows.append({"type": "section", "label": "Learners"})
        rows.extend(learners)
    if _has_entity_row(rows):
        cards.append(
            {
                "type": "entities",
                "title": "Learners, drift & degradation",
                "show_header_toggle": False,
                "entities": rows,
            }
        )


def _add_drift_trend(
    cards: list[dict[str, Any]], entity_map: dict[str, str]
) -> None:
    """Rolling corrected MAE + signed bias trend (SPEC §9.8)."""
    entities: list[dict[str, str]] = []
    mae_id = entity_map.get(SENSOR_DRIFT_MAE_CORRECTED)
    if mae_id is not None:
        entities.append({"entity": mae_id, "name": "Hourly MAE · magnitude (Wh)"})
    bias_id = entity_map.get(SENSOR_DRIFT_BIAS_CORRECTED)
    if bias_id is not None:
        entities.append(
            {"entity": bias_id, "name": "Daily bias · +over / −under (Wh)"}
        )
    if not entities:
        return
    cards.append(
        {
            "type": "history-graph",
            "title": "Correction error: magnitude & direction (7d)",
            "hours_to_show": 168,
            "entities": entities,
        }
    )


def _add_shademap_markdown(cards: list[dict[str, Any]]) -> None:
    """Shademap documentation markdown — how to pull the dump_shademap table."""
    cards.append(
        {
            "type": "markdown",
            "title": "Shademap (learned shade transmittance)",
            "content": _SHADEMAP_MARKDOWN,
        }
    )


def _add_shade_profile_card(
    cards: list[dict[str, Any]], entity_map: dict[str, str]
) -> None:
    """The bundled shade-profile diagram card (SPEC §18.3) — replaces the opt-in
    HACS apexcharts snippet, wired to the three real entity ids."""
    sensor = entity_map.get(SENSOR_SHADE_PROFILE)
    module_select = entity_map.get(SELECT_SHADE_PROFILE_MODULE)
    date_entity = entity_map.get(DATE_SHADE_PROFILE_DATE)
    if sensor is None or module_select is None or date_entity is None:
        return
    cards.append(
        {
            "type": _SHADE_PROFILE_CARD,
            "sensor": sensor,
            "module_select": module_select,
            "date_entity": date_entity,
            "title": "Shade profile diagram",
        }
    )


# ---------------------------------------------------------------------------
# Static card content (mirrors the shipped YAML 1:1).
# ---------------------------------------------------------------------------

_SHADEMAP_MARKDOWN = (
    "The learned shade map shows how much direct sunlight reaches each module. "
    "Open **Developer Tools → Actions** and run `balcony_solar_forecast.dump_shademap` "
    "to see the underlying values."
)

_HISTORY_NOTE = (
    "The power graph shows recent readings and forecasts. "
    "The module energy chart uses DC and labels the forecast version. "
    "For an earlier day it shows the night forecast saved for that date."
)

_GERMAN = {
    "Today": "Heute",
    "History": "Verlauf",
    "Modules": "Module",
    "Diagnostics": "Diagnose",
    "AC power and energy": "AC-Leistung und -Ertrag",
    "Measured power now (AC)": "Aktuelle Messleistung (AC)",
    "Forecast power now (AC)": "Aktuelle Prognoseleistung (AC)",
    "Forecast for the full day (AC)": "Prognose für den ganzen Tag (AC)",
    "Expected end-of-day energy (AC)": "Erwarteter Tagesertrag (AC)",
    "Measurement availability": "Verfügbarkeit der Messungen",
    "Last forecast evaluation (DC)": "Letzte Prognosebewertung (DC)",
    "Skill scoreboard": "Prognosefehler (DC)",
    "Forecast daily-kWh MAE": "Mittlere absolute Abweichung pro Tag",
    "Forecast hourly MAE": "Mittlere absolute Abweichung pro Tageslichtstunde",
    "Forecast": "Prognose",
    "Measured": "Messung",
    "Measured (metered modules)": "Messung (erfasste Module)",
    "Forecast vs. measured (AC power)": "Prognose und Messung (AC-Leistung)",
    "Forecast vs. measured (DC power)": "Prognose und Messung (DC-Leistung)",
    "Forecast (AC power)": "Prognose (AC-Leistung)",
    "Forecast (DC power)": "Prognose (DC-Leistung)",
    "Forecast power now (DC model)": "Aktuelle DC-Prognoseleistung",
    "Forecast energy today (DC model)": "DC-Tagesprognose",
    "Learned inverter η (AC-meter calibrated)": "Aus AC-Messung gelernter Wirkungsgrad",
    "DC model & inverter calibration (diagnostic)": "DC-Modell und Wechselrichterkalibrierung",
    "Production per module (measured DC · forecast DC)": "Modulertrag (DC-Messung und -Prognose)",
    _NO_MODULE_TOTAL: "Der Modulverlauf setzt einen verfügbaren DC-Summensensor voraus.",
    "P10 (conservative)": "P10 · niedriger Ertrag",
    "Point forecast (planning)": "Prognose für die Planung",
    "P90 (optimistic)": "P90 · hoher Ertrag",
    "Today's forecast band (P10 / P50 / P90)": "Heutige Prognosespanne (AC)",
    "Source status (degradation ladder)": "Wetterquelle",
    "Degraded": "Prognose im Ersatzbetrieb",
    "Weather image age": "Alter der Wetterdaten",
    "Fast (intraday) learner": "Korrektur im Tagesverlauf",
    "Shademap (slow) learner": "Gelernte Verschattung",
    "Day-ahead bias": "Gelernte Korrektur für den Folgetag",
    "Intraday scalar (applied)": "Angewandter Korrekturfaktor",
    "Drift MAE (hourly error magnitude, 7d)": "Absoluter Stundenfehler (7 Tage)",
    "Corrected daily bias (+ over / − under, 7d)": "Tagesfehler (+ zu hoch / − zu niedrig, 7 Tage)",
    "Learners": "Lernstatus",
    "Learners, drift & degradation": "Wetterquelle und Lernstatus",
    "Hourly MAE · magnitude (Wh)": "Absoluter Stundenfehler (Wh)",
    "Daily bias · +over / −under (Wh)": "Tagesfehler · + zu hoch / − zu niedrig (Wh)",
    "Correction error: magnitude & direction (7d)": "Prognosefehler im Verlauf (7 Tage)",
    "Shademap (learned shade transmittance)": "Gelernte Verschattung",
    "Shade profile diagram": "Verschattungsverlauf",
    _HISTORY_NOTE: (
        "Der Leistungsverlauf zeigt kürzlich erfasste Messwerte und Prognosen. "
        "Das Ertragsdiagramm verwendet DC und benennt den Prognosestand. "
        "Für frühere Tage zeigt es die jeweils gespeicherte Nachtprognose."
    ),
    _SHADEMAP_MARKDOWN: (
        "Die gelernte Schattenkarte zeigt pro Modul, wie viel direktes Sonnenlicht ankommt. "
        "Rufe sie in den **Entwicklerwerkzeugen → Aktionen** mit "
        "`balcony_solar_forecast.dump_shademap` ab."
    ),
}
