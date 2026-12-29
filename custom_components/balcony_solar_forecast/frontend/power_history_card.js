/**
 * Balcony Power History card — stacked hourly production per module + forecast.
 *
 * OWNERSHIP: this file is SHIPPED AND SERVED BY THE INTEGRATION. The Python
 * side (`_frontend.py`) serves it as a static path under
 *   /balcony_solar_forecast/frontend/power_history_card.js
 * and, in storage-mode Lovelace, auto-registers it as a dashboard resource, so
 * the card shows up in the "Add card" picker with ZERO extra installs and ZERO
 * manual YAML. It is the energy-dashboard-style replacement for the messy
 * 8-line "Measured DC power per module" history-graph: one STACKED bar per local
 * hour (a coloured segment per module M1…M8) plus a dashed FORECAST line, with a
 * hover crosshair that lists every module's value AND the total for that hour.
 *
 * No external dependencies: plain `HTMLElement` + shadow DOM + programmatic SVG via
 * `document.createElementNS`. No lit, no CDN imports, no build step. Cache-
 * busting is handled entirely by the versioned resource URL (`?v=<version>`),
 * so this file carries no version string.
 *
 * DATA (all read live, never written):
 *   1. Module list      — authorized configured channels, bound to the measured total.
 *   2. Measured bars    — the entry-scoped WebSocket integrates closed
 *                         five-minute DC samples. Older hourly means are marked
 *                         as estimates. Permissions refresh every five minutes.
 *   3. Forecast line    — TODAY: the forecast sensor's `wh_period` attribute
 *                         (15-min Wh, ISO-UTC keys) aggregated to local hours in
 *                         the card. PAST day: the ISSUED day-ahead curve archived
 *                         in the store, fetched via the read-only
 *                         `get_issued_forecast` action (frozen ~01:30 stand, no
 *                         hindsight). WEEK view: one dashed forecast segment per
 *                         day — issued daily totals for past days (fetched
 *                         concurrently, cached per window), the live wh_period
 *                         sum for today, and an honest GAP where no snapshot is
 *                         archived.
 *
 * NAVIGATION (card-local state, never persisted): a header ◀ [label] ▶ steps the
 * selected day (or, in week mode, the 7-day window) and a Day|Week toggle switches
 * the view. Week mode groups the same hourly energy by local day. ▶ is
 * disabled once the window ends at today.
 *
 * It is self-contained and imports nothing from the sibling shade-profile card.
 */

// Propagate the resource cache-buster to every local dependency (SPEC §18.5).
const dependency = (name) => new URL(`./${name}${new URL(import.meta.url).search}`, import.meta.url);
await import(dependency("forecast_summary.js"));
const { connectionKey, ensureRegistry, stopRegistry, resolveEntities, callEntryService } = await import(dependency("card_data.js"));
const { preserveUiState, pressed, describeChart, dataTable, observePlotWidth, stopPlotWidth, plotWidth, inspectChart, cardControlsCss, sameCardState, svg, AXIS_COLOR, axisLabel, plotAxes } = await import(dependency("card_ui.js"));
const { SiteCalendar, toDate } = await import(dependency("site_calendar.js"));

const CARD_TAG = "balcony-power-history-card";

// Energy-dashboard-like distinct hues, assigned to modules in config order.
const PALETTE = [
  "#f1c40f",
  "#e67e22",
  "#e74c3c",
  "#9b59b6",
  "#3498db",
  "#1abc9c",
  "#2ecc71",
  "#95a5a6",
].map(color => `color-mix(in srgb, ${color} 60%, var(--primary-text-color, CanvasText))`);

// Measured-total sensor attribute names (must match the Python contract:
// sensor.MeasuredDcTotalSensor.extra_state_attributes).
const A_SOURCES = "sources";
const A_SOURCE_NAMES = "source_names";
const A_SOURCE_LIMITS = "source_limits_w";
// Forecast sensor attributes (15-min Wh keyed by ISO-UTC slot start, and the
// calculation timestamp supplied with the curve).
const A_WH_PERIOD = "wh_period";
const A_COMPUTED_AT = "computed_at";
const ISO_INSTANT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;

// Entity auto-discovery, i18n-proof: the Python side sets every entity's
// unique_id to "{entry_id}_{key}" (sensor.py BalconyForecastEntity), and the
// key is LANGUAGE-STABLE — while the entity_id's object slug is generated from
// the TRANSLATED entity name, so a German install gets e.g.
// "sensor...._gemessene_dc_leistung_gesamt", which the English regex below can
// never match. Discovery therefore matches the entity registry's unique_id
// SUFFIX (platform-gated); the entity_id regex stays only as a fallback for a
// hass without registry access (and for the sync picker preview, which cannot
// await the websocket call).
const KEY_TOTAL = "measured_dc_power_total";
const KEY_FORECAST = "energy_production_today";
const RE_TOTAL = /^sensor\..*measured_dc_power_total$/;
const RE_FORECAST = /^sensor\..*energy_production_today$/;
const ENTITY_DEFINITIONS = [
  ["total_sensor", KEY_TOTAL, RE_TOTAL],
  ["forecast_sensor", KEY_FORECAST, RE_FORECAST],
];
const LEGACY_INSTALLER_TITLE = "Production per module (measured DC · forecast DC)";

// Match the cadence of Recorder short-term statistics.
const REFETCH_MS = 5 * 60 * 1000;

// Tiny i18n dict keyed off the two-letter `hass.language`; English fallback.
const I18N = {
  en: {
    table: "Values as a table", time: "Time",
    revisions: "Daily forecast changes",
    revisionsLoading: "Loading forecast changes…",
    revisionsMissing: "No daily forecast history is available for this date.",
    revisionsInvalid: "The archived changes could not be verified.",
    revisionsSingle: "No further changes were recorded.",
    revisionsSinceNight: "Change since the nightly forecast",
    revisionsSinceFirst: "Change since the first available forecast",
    revisionsHelp: "Changes in brackets refer to the preceding entry. The labels show which inputs changed. Their individual effects are unknown.",
    revisionKind: { night: "Nightly forecast", initial: "First available forecast" },
    revisionReason: { weather: "Weather data changed", learner: "Learner state changed",
      mixed: "Weather data and learner state changed", unknown: "Reason unknown" },
    learningCold: "Too little evidence for a learned band",
    learningPartial: "Band partly learned", learningTrained: "Band learned",
    evidenceDays: "dated evidence days",
    learningCached: "Weather data cached", learningDegraded: "Weather source degraded",
    coverage: "{complete} of {total} displayed modules have complete data for the production window ({hours} h).",
    reported: "Across all displayed modules, {reported} reported hours, {verified} complete.",
    estimated: "≈ Hourly estimates from Recorder. Five-minute coverage unknown.",
    reportedEstimate: "{reported} reported hours across all displayed modules. Complete hours unknown.",
    partialHours: "* Partial DC energy. A full-hour forecast is not directly comparable.",
    coverageUnknown: "The production window could not be established from measurements or forecast.",
    coveragePending: "No closed hours in the production window yet.",
    coverageOpen: "The current hour in the production window is assessed once it closes.",
    rejectionReasons: {
      missing_statistics_metadata: "No statistics metadata yet",
      not_arithmetic_mean: "Hourly mean unavailable",
      not_power: "Statistic is not a power measurement",
    },
    coverageGap: "Complete hours by module", partialTotals: "* Partial DC sum. A full-day forecast is not directly comparable.",
    capturedTotal: "Measured modules",
    partialSite: "Measurement covers part of the site. Site forecast comparison is unavailable.",
    unknownSite: "Site coverage could not be verified. Site forecast comparison is unavailable.",
    noSources: "No measurement sources are available to this account.",
    recorderUnavailable: "Measurement history is unavailable because Recorder is not running.",
    denied: "Measurement history access is unavailable.",
    chartInstructions: "Point or tap for details. With the chart focused, use ← and →.",
    measuredChartDescription: "Measured DC energy per module. Detailed values follow in a table.",
    chartDescription: "Measured DC energy per module and DC forecast. Detailed values follow in a table.",
    statisticsError: "Statistics lookup failed.", lastSuccess: "Last successful update:",
    title: "Hourly production per module",
    total: "Total",
    forecast: "Forecast",
    chooseSite: "Multiple sites found. Set entry_id in the card configuration to select a site.",
    noEntities:
      "No measured-power sensor found — is the Balcony Solar Forecast integration set up?",
    partialEdges: "Only full UTC hours within the local day are shown. Days with partial hours at midnight have no weekly forecast marker.",
    gapHelp: "For missing hours, check the module sensors and their Recorder statistics in Home Assistant.",
    noStats: "No measurement statistics yet",
    noStatsRange: "No statistics for this range",
    // Provenance caption above the plot when a forecast line IS drawn. Bars
    // (measured per module) AND the dashed line (today: the live wh_period
    // model curve; past days: the issued ring's hourly_wh) are all DC — the
    // caption names the line's ORIGIN (SPEC §18.4), never a unit basis.
    forecastLive: "DC forecast (live)",
    forecastIssued: "DC forecast (archived issue)",
    forecastLegacy: "DC forecast (legacy archive)",
    // Under-plot notes when NO past-day line is drawn ({d} = the date).
    forecastError: "Forecast lookup failed",
    forecastMissing:
      "No archived forecast for {d} — the archive fills with each nightly run.",
    archiveSince: " (archive since {d})",
    loading: "Loading measurement history…",
    forecastMode: "DC forecast version", forecastModeLive: "Live forecast",
    forecastModeIssued: "Nightly forecast", forecastLoading: "Loading the archived DC forecast…",
    viewDay: "Day",
    viewWeek: "Week",
    today: "Today",
    yesterday: "Yesterday",
    prev: "Previous",
    next: "Next",
    weekdays: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
  },
  de: {
    table: "Werte als Tabelle", time: "Zeit",
    revisions: "Änderungen der Tagesprognose",
    revisionsLoading: "Prognoseänderungen werden geladen…",
    revisionsMissing: "Für diesen Tag ist kein Prognoseverlauf verfügbar.",
    revisionsInvalid: "Die gespeicherten Änderungen lassen sich nicht prüfen.",
    revisionsSingle: "Keine weiteren Änderungen gespeichert.",
    revisionsSinceNight: "Änderung seit der Nachtprognose",
    revisionsSinceFirst: "Änderung seit der ersten verfügbaren Prognose",
    revisionsHelp: "In Klammern steht die Änderung zum vorigen Wert. Die Hinweise nennen geänderte Eingaben. Ihr jeweiliger Einfluss ist unbekannt.",
    revisionKind: { night: "Nachtprognose", initial: "Erste verfügbare Prognose" },
    revisionReason: { weather: "Wetterdaten geändert", learner: "Lernstand geändert",
      mixed: "Wetterdaten und Lernstand geändert", unknown: "Grund unbekannt" },
    learningCold: "Noch zu wenig Evidenz für ein gelerntes Band",
    learningPartial: "Band teilweise gelernt", learningTrained: "Band gelernt",
    evidenceDays: "datierte Evidenztage",
    learningCached: "Wetterdaten aus dem Cache", learningDegraded: "Wetterquelle eingeschränkt",
    coverage: "{complete} von {total} angezeigten Modulen haben vollständige Daten im Produktionsfenster ({hours} h).",
    reported: "Stunden mit Werten aller angezeigten Module · {reported} gemeldet, {verified} vollständig.",
    estimated: "≈ Schätzung aus Recorder-Stundenmitteln. Die Abdeckung mit Fünfminutenwerten ist unbekannt.",
    reportedEstimate: "Alle angezeigten Module meldeten {reported} Stunden. Die Zahl vollständiger Stunden ist unbekannt.",
    partialHours: "* DC-Teilsumme. Die Prognose der vollen Stunde ist nur eingeschränkt vergleichbar.",
    coverageUnknown: "Aus Messung und Prognose lässt sich kein Produktionsfenster bestimmen.",
    coveragePending: "Im Produktionsfenster ist noch keine Stunde abgeschlossen.",
    coverageOpen: "Die laufende Stunde im Produktionsfenster wird nach ihrem Ende bewertet.",
    rejectionReasons: {
      missing_statistics_metadata: "Statistik-Metadaten fehlen",
      not_arithmetic_mean: "Stundenmittel fehlt",
      not_power: "Statistik enthält keine Leistungsmessung",
    },
    coverageGap: "Vollständige Stunden je Modul", partialTotals: "* DC-Teilsumme. Die Prognose des ganzen Tages ist nur eingeschränkt vergleichbar.",
    capturedTotal: "Erfasste Module",
    partialSite: "Die Messung erfasst einen Teil der Anlage. Ein Vergleich mit der Anlagenprognose ist nicht verfügbar.",
    unknownSite: "Die Messabdeckung der Anlage ist unbestätigt. Ein Vergleich mit der Anlagenprognose ist nicht verfügbar.",
    noSources: "Für dieses Konto sind keine Messquellen verfügbar.",
    recorderUnavailable: "Der Messverlauf ist nicht verfügbar, weil Recorder nicht läuft.",
    denied: "Der Zugriff auf den Messverlauf ist nicht verfügbar.",
    chartInstructions: "Zeigen oder tippen für Details. Im fokussierten Diagramm mit ← und → wechseln.",
    measuredChartDescription: "Gemessene DC-Energie je Modul. Detailwerte stehen in der folgenden Tabelle.",
    chartDescription: "Gemessene DC-Energie je Modul und DC-Prognose. Detailwerte stehen in der folgenden Tabelle.",
    statisticsError: "Statistik-Abruf fehlgeschlagen.", lastSuccess: "Letzte erfolgreiche Aktualisierung:",
    title: "Stündliche Produktion je Modul",
    total: "Gesamt",
    forecast: "Prognose",
    chooseSite: "Mehrere Anlagen gefunden. Wähle die Anlage mit entry_id in der Kartenkonfiguration aus.",
    noEntities:
      "Kein Messleistungs-Sensor gefunden — ist die Integration „Balcony Solar Forecast“ eingerichtet?",
    partialEdges: "Nur volle UTC-Stunden innerhalb des Ortstags sind dargestellt. Bei angeschnittenen Randstunden entfällt der Prognosewert in der Woche.",
    gapHelp: "Bei fehlenden Stunden die Modulsensoren und ihre Recorder-Statistiken in Home Assistant prüfen.",
    noStats: "Noch keine Messstatistik",
    noStatsRange: "Keine Statistikdaten für diesen Zeitraum",
    // Provenance caption above the plot when a forecast line IS drawn. Balken
    // (gemessen je Modul) UND gestrichelte Linie (heute: die live wh_period-
    // Modellkurve; Vergangenheit: hourly_wh aus dem Issued-Ring) sind alles
    // DC — die Beschriftung nennt die HERKUNFT der Linie (SPEC §18.4), keine
    // Einheiten-Basis.
    forecastLive: "DC-Prognose (aktuell)",
    forecastIssued: "DC-Prognose (archivierter Stand)",
    forecastLegacy: "DC-Prognose (älteres Archiv)",
    // Under-plot notes when NO past-day line is drawn ({d} = the date).
    forecastError: "Prognose-Abruf fehlgeschlagen",
    forecastMissing:
      "Keine archivierte Prognose für {d} — der Verlauf füllt sich mit jedem Nachtlauf.",
    archiveSince: " (Archiv seit {d})",
    loading: "Messverlauf wird geladen…",
    forecastMode: "Stand der DC-Prognose", forecastModeLive: "Aktuelle Prognose",
    forecastModeIssued: "Nachtprognose", forecastLoading: "Archivierte DC-Prognose wird geladen…",
    viewDay: "Tag",
    viewWeek: "Woche",
    today: "Heute",
    yesterday: "Gestern",
    prev: "Zurück",
    next: "Weiter",
    weekdays: ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"],
  },
};

/** Missing and corrupt labels must never become measured zero through coercion. */
function energyValue(value) {
  if (typeof value !== "number" && typeof value !== "string") return null;
  if (typeof value === "string" && !value.trim()) return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

function isArray(x) {
  return Array.isArray(x);
}

/** A broken link invalidates the displayed deltas for the rest of the chain. */
function dailyRevisions(result, calendar, iso) {
  const rows = result?.daily_revisions;
  if (result?.date !== iso || typeof result.available !== "boolean") return null;
  if (!result.available || rows === undefined) return [];
  if (!isArray(rows) || rows.length > 101) return null;
  let previous;
  for (const row of rows) {
    if (!ISO_INSTANT.test(row?.issued_at) || calendar.key(row.issued_at) !== iso
        || (previous ? row.kind !== "revision" || Date.parse(row.issued_at) <= Date.parse(previous.issued_at)
          : !["night", "initial"].includes(row.kind))) return null;
    for (const [energy, delta] of [["energy_today_kwh_ac", "delta_ac_kwh"], ["energy_today_kwh", "delta_dc_kwh"]]) {
      if (!Number.isFinite(row[energy]) || row[energy] < 0) return null;
      if (previous ? !Number.isFinite(row[delta]) || Math.abs(row[energy] - previous[energy] - row[delta]) > 1e-6
        : row[delta] !== null) return null;
    }
    previous = row;
  }
  return rows;
}

/** "d.M.Y" of an ISO "YYYY-MM-DD" date key (falls back to the raw string). */
function shortDateYearISO(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
  if (!m) return iso || "";
  return `${Number(m[3])}.${Number(m[2])}.${m[1]}`;
}

/** A "nice" axis: rounded max + evenly spaced ticks (~4 intervals). */
function niceAxis(maxVal) {
  if (!(maxVal > 0)) return { max: 1, ticks: [0, 1] };
  const raw = maxVal / 4;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / pow;
  let step;
  if (n <= 1) step = 1;
  else if (n <= 2) step = 2;
  else if (n <= 2.5) step = 2.5;
  else if (n <= 5) step = 5;
  else step = 10;
  step *= pow;
  const niceMax = Math.ceil(maxVal / step) * step;
  const ticks = [];
  for (let t = 0; t <= niceMax + step / 2; t += step) ticks.push(t);
  return { max: niceMax, ticks };
}

/** Axis-tick label: kWh (>=1000 Wh) else Wh. */
function fmtTick(wh, unitKwh) {
  if (unitKwh) {
    const k = wh / 1000;
    return `${Number.isInteger(k) ? String(k) : k.toFixed(1)} kWh`;
  }
  return `${Math.round(wh)} Wh`;
}

/** Round only for display, after summing all module and interval contributions. */
function fmtVal(wh) {
  if (wh >= 1000) return `${(wh / 1000).toFixed(2)} kWh`;
  return `${Number(wh.toFixed(2))} Wh`;
}

function measuredValue(wh, partial, estimate) {
  if (wh == null) return "—";
  return (estimate ? "≈ " : "") + fmtVal(wh) + (partial ? " *" : "");
}

class BalconyPowerHistoryCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rendered = false;
    // History is pinned to an absolute site-local date (the last day in week
    // mode). A null date follows the live day as the site crosses midnight.
    this._view = "day"; // "day" | "week"
    this._selectedDate = null;
    this._forecastMode = "live";
    // Last-seen forecast state object + module signature — identity/equality gate
    // the re-render on a real change (the async stats fetch re-renders itself).
    this._lastForecast = undefined;
    // Derived render inputs.
    this._modules = []; // [{ id, name, color }]
    this._dayBars = {}; // stat_id -> number[23/24/25] hourly Wh (day mode)
    this._weekBars = {}; // stat_id -> number[7] daily Wh (week mode)
    this._dayForecast = null; // number[23/24/25] hourly Wh, or null (no line)
    this._weekForecast = null; // (number|null)[7] daily forecast Wh; null = gap
    // Issued totals {windowKey: {isoDate: wh|null}} are reusable while the
    // same window and authorized measurement sources remain active.
    this._weekForecastCache = {};
    // Forecast provenance for the day view: "live" (today's wh_period), "issued"
    // (a past day's archived curve), "missing" (a past day with no snapshot →
    // the dated under-plot note), "error" (the lookup itself failed), or "none"
    // (disabled / today without a curve / loading-neutral while navigating).
    this._forecastState = "none";
    this._forecastError = ""; // short message behind the "error" note
    this._oldestIssued = null; // oldest archived ISO date (service-reported)
    this._loadState = "loading"; // "loading" | "ok" | "empty" | "error"
    // Fetch bookkeeping.
    this._timer = null;
    this._siteComparable = null;
    this._accessIds = null;
    this._lastSuccess = null;
    this._weekForecastError = false;
    // localDayKey of the last kicked live fetch. Deliberately NOT named after
    // the `_fetchDay(...)` METHOD: assigning an instance property with a
    // method's name shadows that method, which turned the first fetch into a
    // TypeError and killed every statistics load in v0.15.0/v0.16.0.
    this._liveDayKey = undefined;
    this._fetchSeq = 0; // generation token — a stale async fetch is ignored
    // Entity-registry discovery state (i18n-proof unique_id match): the fetched
    // registry list plus the per-connection in-flight request guard.
    this._registryList = null;
    this._registryRequest = null;
    this._registryConnection = null;
  }

  // --- Lovelace card API --------------------------------------------------

  setConfig(config) {
    // All keys optional; auto-discovery fills the rest at render time.
    this._config = { ...config };
    this._rendered = false;
    this._lastForecast = undefined;
    this._clearMeasurementHistory();
    this._weekForecastCache = {};
  }

  getCardSize() {
    return 6;
  }

  /** Picker preview: return discovered ids so the preview renders live data.
   * Static and sync, so it can only use the entity_id regex fallback — the
   * registry (unique_id) discovery runs once the card itself is mounted. */
  static getStubConfig() {
    return {};
  }

  connectedCallback() {
    if (this._hass) this.hass = this._hass;
    observePlotWidth(this, () => this._render());
    if (!this._timer) {
      // Even a past view must refresh source permissions on a long-lived tab.
      this._timer = setInterval(() => this._fetch(), REFETCH_MS);
    }
    // A card added while hass is already present must fetch straight away.
    this._ensureFetch();
  }

  disconnectedCallback() {
    stopRegistry(this);
    stopPlotWidth(this);
    this._clearMeasurementHistory();
    if (this._timer) {
      clearInterval(this._timer);
      this._timer = null;
    }
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (!this._config) return;
    // Start connection-scoped registry discovery; failed attempts may retry.
    this._ensureRegistry(hass);
    const ids = this._resolveIds(hass);
    const accessIds = [ids.entry_id, ids.total_sensor, hass.config?.time_zone];
    const switched = connectionKey(previous) !== connectionKey(hass) || previous?.user?.id !== hass.user?.id
      || this._accessIds?.some((id, i) => id !== accessIds[i]);
    this._accessIds = accessIds;
    if (switched) {
      this._lastForecast = undefined;
      this._dayForecast = this._weekForecast = null;
      this._weekForecastCache = {};
    }
    if (switched || [ids.total_sensor, ...this._modules.map((module) => module.id)]
        .some((id) => previous?.states?.[id] && !hass.states[id])) {
      this._clearMeasurementHistory();
    }
    const forecast = hass.states[ids.forecast_sensor];
    const liveDay = this._view === "day" && this._isLive();
    let needRender = !this._rendered || previous?.language !== hass.language;
    this._ensureFetch();
    // In the live today view the dashed line tracks the forecast sensor's curve;
    // in a past/week view the forecast comes from the service fetch (or none), so
    // a forecast-sensor push must not touch it.
    if (liveDay && this._forecastMode === "live" && !sameCardState(this._lastForecast, forecast)) {
      this._recomputeForecast(forecast);
      needRender = true;
    }
    this._lastForecast = forecast;
    if (needRender) {
      this._render();
      this._rendered = true;
    }
  }

  // --- navigation (card-local) --------------------------------------------

  /** True while the selection addresses the live window (today / current week). */
  _isLive() {
    return this._selectedDate === null;
  }

  _dateAt(offset = 0) {
    const calendar = this._calendar();
    return calendar.shift(this._selectedDate ?? calendar.key(), offset);
  }

  _dayAt(offset = 0) {
    return this._calendar().start(this._dateAt(offset));
  }

  /** Days per navigation step: a week view moves the whole 7-day window. */
  _step() {
    return this._view === "week" ? 7 : 1;
  }

  /** ◀ / ▶ handler: move the selected site-local date and reload. */
  _navigate(dir) {
    const today = this._calendar().key();
    const next = this._dateAt(dir * this._step());
    const selection = next < today ? next : null;
    if (selection === this._selectedDate) return;
    this._selectedDate = selection;
    this._reload();
  }

  /** Day|Week toggle: switch view, reset to the current window, reload. */
  _setView(view) {
    if (view === this._view) return;
    this._view = view;
    this._selectedDate = null;
    this._reload();
  }

  /** A nav/toggle click refetches the new window and fully re-renders. */
  _reload() {
    this._clearMeasurementHistory();
    this._render();
    this._fetch();
  }

  _resetWindow() {
    this._dayBars = {};
    this._weekBars = {};
    this._weekCoverage = {};
    this._dayCoverage = {};
    this._estimates = {};
    this._historyCutoff = null;
    this._lastSuccess = null;
    this._weekForecastError = false;
    this._loadState = "loading";
    // Loading-neutral forecast state BEFORE the render: the previous selection's
    // line (or missing/error note) must not linger while the new window loads —
    // a stale line was read by the operator as "the forecast is not updating".
    this._dayForecast = null;
    this._weekForecast = null;
    this._forecastState = "none";
    this._forecastError = "";
    this._revisions = null;
  }

  // --- helpers ------------------------------------------------------------

  _t() {
    const lang = ((this._hass && this._hass.language) || "en")
      .slice(0, 2)
      .toLowerCase();
    return I18N[lang] || I18N.en;
  }

  _calendar() {
    const tz = this._hass?.config?.time_zone;
    if (!this._siteCalendar || this._calendarZone !== tz) {
      this._siteCalendar = new SiteCalendar(tz);
      this._calendarZone = tz;
    }
    return this._siteCalendar;
  }

  _dayHours() {
    const calendar = this._calendar();
    const start = this._dayAt();
    const key = `${calendar.timeZone}/${start.toISOString()}`;
    if (this._dayHoursKey !== key) {
      this._dayHoursKey = key;
      this._dayHoursCache = calendar.hours(start);
    }
    return this._dayHoursCache;
  }
  _hourIndex(value) { return this._calendar().hourIndex(value, this._dayAt()); }

  _resolveIds(hass) {
    return resolveEntities(this._config, this._registryList, hass, ENTITY_DEFINITIONS, LEGACY_INSTALLER_TITLE);
  }

  _ensureRegistry(hass) {
    return ensureRegistry(this, hass);
  }

  /** Module list [{id, name, color}] from entry bindings. */
  _rebuildModules(a) {
    const sources = isArray(a[A_SOURCES]) ? a[A_SOURCES] : [];
    const names = isArray(a[A_SOURCE_NAMES]) ? a[A_SOURCE_NAMES] : [];
    this._modules = sources.map((id, i) => ({
      id,
      name: (typeof names[i] === "string" && names[i]) || id,
      color: PALETTE[i % PALETTE.length],
    }));
  }

  /** Forecast sensor's 15-min `wh_period` → the live TODAY line (number[23/24/25]). */
  _recomputeForecast(forecast) {
    if (forecast?.state === "unavailable") {
      this._dayForecast = null;
      this._forecastState = "unavailable";
      return;
    }
    if (this._config.hours_forecast === false) {
      this._dayForecast = null;
      this._forecastState = "none";
      return;
    }
    const wh =
      forecast && forecast.attributes && forecast.attributes[A_WH_PERIOD];
    if (!wh || typeof wh !== "object") {
      // attr missing → bars only, no line, no error (it is today, still live).
      this._dayForecast = null;
      this._forecastState = "none";
      return;
    }
    const slots = new Map(Object.entries(wh).map(([iso, value]) => [Date.parse(iso), energyValue(value)]));
    const quarterMs = 15 * 60 * 1000;
    const arr = this._dayHours().map((hour) => {
      const start = hour.getTime();
      const quarters = [0, 1, 2, 3].map((i) => slots.get(start + i * quarterMs));
      return quarters.every(Number.isFinite) ? quarters.reduce((sum, value) => sum + value, 0) : null;
    });
    const any = arr.some(Number.isFinite);
    this._dayForecast = any ? arr : null;
    this._forecastState = any ? "live" : "none";
  }

  // --- statistics fetch ---------------------------------------------------

  /** Fetch on first hass, and — while live — once per new local day (day roll). */
  _ensureFetch() {
    if (!this._hass || !this.isConnected) return;
    const { total_sensor: entityId } = this._resolveIds(this._hass);
    if (!this._hass.states[entityId]) return;
    if (this._liveDayKey === undefined || this._needsRollover()) this._fetch();
  }

  // A timer, resize or async response can be the first event after midnight.
  // Never apply the old window to labels recomputed for the new site day.
  _needsRollover() {
    return this._isLive() && this._liveDayKey !== undefined && this._liveDayKey !== this._calendar().key();
  }

  _clearMeasurementHistory() {
    this._siteComparable = null;
    this._historyError = null;
    this._rejectedSources = {};
    this._fetchSeq += 1;
    this._liveDayKey = undefined;
    this._resetWindow();
    this._modules = [];
    this._sourceLimits = {};
    this._rendered = false;
  }

  /** Query authorized bindings and measured energy together. */
  async _readHistory(hass, start, end, seq) {
    const { total_sensor: entityId, entry_id: entryId } = this._resolveIds(hass);
    if (!entityId) return null;
    const current = () => seq === this._fetchSeq && connectionKey(this._hass) === connectionKey(hass)
      && this._hass?.user?.id === hass.user?.id
      && this._resolveIds(this._hass).total_sensor === entityId;
    // A reply crossing an hour boundary cannot prove any additional samples.
    // Keep coverage and bars tied to the same window, also after a rerender.
    const cutoff = Math.min(end.getTime(), Date.now());
    let reply;
    this._pendingHistory = seq;
    try {
      reply = await hass.callWS({
        type: "balcony_solar_forecast/measurement_history", entity_id: entityId,
        ...(entryId ? { entry_id: entryId } : {}),
        start_time: start.toISOString(), end_time: end.toISOString(),
      });
      if (!isArray(reply?.[A_SOURCES]) || !reply.statistics) throw new Error("Invalid measurement history");
    } catch (error) {
      if (current()) {
        // Even if midnight passed, clear the scope before any later retry.
        // No fresh authorization is available. Discard the previous scope's
        // bindings and values, including a view kept open through a rights change.
        const code = error?.code;
        const denied = ["unauthorized", "not_found", "forbidden"].includes(code);
        const lastSuccess = denied ? null : this._lastSuccess;
        this._clearMeasurementHistory();
        this._lastSuccess = lastSuccess;
        this._historyError = denied ? "denied" : code === "recorder_unavailable"
          ? "recorderUnavailable" : "statisticsError";
        this._liveDayKey = this._calendar().key();
        this._loadState = "error";
        this._render();
      }
      return null;
    } finally {
      if (this._pendingHistory === seq) this._pendingHistory = undefined;
    }
    if (!current()) return null;
    this._historyError = null;
    this._historyCutoff = cutoff;
    this._siteComparable = typeof reply.site_comparable === "boolean" ? reply.site_comparable : null;
    const sources = reply[A_SOURCES];
    if (this._modules.length !== sources.length || this._modules.some((module) => !sources.includes(module.id))) {
      this._weekForecastCache = {};
    }
    this._rebuildModules(reply);
    this._rejectedSources = reply.rejected_sources || {};
    this._sourceLimits = {};
    for (let i = 0; i < sources.length; i++) {
      const limit = Number(reply[A_SOURCE_LIMITS]?.[i]);
      if (Number.isFinite(limit) && limit > 0) this._sourceLimits[sources[i]] = limit;
    }
    return { statistics: reply.statistics, sources, energy: reply.hourly_energy };
  }

  /** Limit the energy to the duration actually observed. */
  _validEnergy(id, wh, samples) {
    if (!Number.isFinite(wh) || wh < 0) return false;
    if (samples !== null && !(Number.isInteger(samples) && samples > 0 && samples <= 12)) return false;
    const limit = this._sourceLimits?.[id];
    return !Number.isFinite(limit) || wh <= limit * (samples ?? 12) / 12;
  }

  /** Fetch the selected window (day or week) for the module sources, re-render. */
  async _fetch() {
    const hass = this._hass;
    if (!hass || typeof hass.callWS !== "function") return;
    if (!hass.states[this._resolveIds(hass).total_sensor]) return;
    // A redraw or timer can supersede a pending authorization check before
    // its denial arrives. Hide the previous scope until the new check passes.
    const clearScope = this._needsRollover() || this._pendingHistory === this._fetchSeq;
    if (clearScope) this._clearMeasurementHistory();
    if (this._isLive() || this._liveDayKey === undefined) this._liveDayKey = this._calendar().key();
    if (clearScope) this._render();
    const seq = ++this._fetchSeq; // any newer fetch/selection supersedes this one
    if (this._view === "week") await this._fetchWeek(hass, seq);
    else await this._fetchDay(hass, seq);
  }

  /** Day view: measured DC over [selected 00:00, next 00:00) → Wh, +line. */
  async _fetchDay(hass, seq) {
    const start = this._dayAt();
    const end = this._dayAt(1); // next LOCAL midnight (DST-exact)
    const now = new Date();
    // Today stops at "now" (matches the original live behaviour); a past day
    // spans the whole local day.
    const result = await this._readHistory(hass, start, this._isLive() ? now : end, seq);
    if (!result || seq !== this._fetchSeq) return;
    if (this._needsRollover()) return this._fetch();
    this._ingestDay(result.statistics, result.sources, result.energy);
    this._issuedRequest = null;
    // Forecast line: TODAY uses the live wh_period curve; a PAST day reads the
    // archived issued curve via the read-only service (awaited below).
    if (this._isLive() && this._forecastMode === "live") {
      const currentHass = this._hass;
      const ids = this._resolveIds(currentHass);
      this._recomputeForecast(currentHass.states[ids.forecast_sensor]);
      this._render();
      return;
    }
    this._dayForecast = null;
    const compare = this._siteComparable === true && this._config.hours_forecast !== false;
    this._forecastState = compare ? "loading" : "none";
    // Apply the fresh authorization before a separate forecast request can wait.
    this._render();
    if (!compare) return;
    await this._fetchIssued(hass, this._calendar().key(start), seq, this._isLive());
    if (seq !== this._fetchSeq) return;
    this._render();
  }

  /** Week view: measured DC over the 7-day window → per-source daily Wh. */
  async _fetchWeek(hass, seq) {
    // The window ENDS at the selected day; step back 6 days for its start. The
    // seven local-midnight day starts drive both the query and the bucketing.
    const days = [];
    for (let i = 0; i < 7; i++) days.push(this._dayAt(-6 + i));
    const start = days[0];
    const end = this._isLive() ? new Date() : this._dayAt(1);
    const result = await this._readHistory(hass, start, end, seq);
    if (!result || seq !== this._fetchSeq) return;
    if (this._needsRollover()) return this._fetch();
    this._ingestWeek(result.statistics, result.sources, days, result.energy);
    this._weekForecast = null;
    this._weekForecastError = false;
    // Bars render straight away; the per-day forecast overlay follows once the
    // (cached / concurrent) issued lookups land.
    this._render();
    if (this._siteComparable !== true || this._config.hours_forecast === false) return;
    await this._fetchWeekForecast(hass, days, seq);
    if (seq !== this._fetchSeq) return;
    this._render();
  }

  /**
   * Week forecast overlay: one daily forecast total (Wh) per window day.
   * Past days read the ISSUED archived curve — CONCURRENTLY, one
   * get_issued_forecast call per not-yet-cached day; TODAY inside the window
   * uses the LIVE wh_period sum from the forecast sensor (never the service).
   * A day with no archived snapshot stays null → the overlay keeps an honest
   * GAP there. Refreshes can reuse confirmed results for the active window
   * with unchanged access. Navigation rechecks sources and can refetch days.
   */
  async _fetchWeekForecast(hass, days, seq) {
    if (this._config.hours_forecast === false) {
      this._weekForecast = null;
      return;
    }
    const todayIso = this._calendar().key(new Date());
    const key = `${this._calendar().key(days[0])}_${this._calendar().key(days[6])}`;
    const cached = { ...this._weekForecastCache[key] };
    const lookups = [];
    let failed = false;
    for (const d of days) {
      const iso = this._calendar().key(d);
      if (this._calendar().hasPartialEdges(d) || iso === todayIso || iso in cached) continue;
      lookups.push(
        this._issuedTotal(hass, iso).then((result) => {
          if (result.status === "error") failed = true;
          else cached[iso] = result.value;
        }),
      );
    }
    if (lookups.length) await Promise.all(lookups);
    if (seq !== this._fetchSeq) return;
    if (this._needsRollover()) return this._fetch();
    this._weekForecastCache[key] = cached;
    this._weekForecastError = failed;
    const totals = new Array(7).fill(null);
    for (let i = 0; i < 7; i++) {
      const iso = this._calendar().key(days[i]);
      if (this._calendar().hasPartialEdges(days[i])) continue;
      if (iso === todayIso && iso === this._calendar().key()) {
        // Live value — recomputed on every (5-min) refresh, never cached.
        totals[i] = this._liveForecastTotal(this._hass);
      } else if (typeof cached[iso] === "number") {
        totals[i] = cached[iso];
      }
    }
    this._weekForecast = totals;
  }

  /** Only confirmed archive results are cached; a transport error is retryable. */
  async _issuedTotal(hass, iso) {
    try {
      const result = await callEntryService(this, hass, "get_issued_forecast", { date: iso });
      if (!result || typeof result !== "object") throw new Error("Invalid forecast response");
      if (result.available === false) return { status: "missing", value: null };
      // An older archive may have valid hourly values with unproven day
      // coverage. Only a verified local-day total belongs in the week view.
      const total = result.daily_coverage === "complete" ? energyValue(result.daily_wh) : null;
      return total === null ? { status: "missing", value: null } : { status: "available", value: total };
    } catch (_error) {
      return { status: "error" };
    }
  }

  /** Today's LIVE forecast total (Wh) from the sensor's wh_period, or null. */
  _liveForecastTotal(hass) {
    const ids = this._resolveIds(hass);
    const forecast = hass.states[ids.forecast_sensor];
    if (["unknown", "unavailable"].includes(forecast?.state)) return null;
    const wh =
      forecast && forecast.attributes && forecast.attributes[A_WH_PERIOD];
    if (!wh || typeof wh !== "object") return null;
    const calendar = this._calendar();
    const start = calendar.dayAt(0);
    const end = calendar.end(start);
    const slots = new Map(Object.entries(wh).map(([iso, value]) => [Date.parse(iso), energyValue(value)]));
    let total = 0;
    for (let ms = start.getTime(); ms < end; ms += 15 * 60 * 1000) {
      const value = slots.get(ms);
      if (!Number.isFinite(value)) return null;
      total += value;
    }
    return total;
  }

  /** Call the read-only get_issued_forecast action → the archived day line. */
  async _fetchIssued(hass, iso, seq, liveSelection = false) {
    if (this._config.hours_forecast === false) {
      this._dayForecast = null;
      this._forecastState = "none";
      return;
    }
    const request = {};
    this._issuedRequest = request;
    const current = () => seq === this._fetchSeq && this._issuedRequest === request
      && (!liveSelection || (this._isLive() && this._forecastMode === "issued"));
    let result;
    try {
      // The frontend `callService` wrapper's return-response argument order has
      // churned across HA releases, so use the stable low-level websocket
      // `call_service` command with `return_response: true` (as the shade card).
      result = await callEntryService(this, hass, "get_issued_forecast", { date: iso });
    } catch (err) {
      if (!current()) return;
      if (this._needsRollover()) return this._fetch();
      // The LOOKUP failed (websocket/service error) — NOT the same thing as
      // "no snapshot archived". Surface it as an explicit error note so the
      // operator never misreads a transport hiccup as a missing forecast.
      this._dayForecast = null;
      this._forecastState = "error";
      this._forecastError = typeof err?.message === "string" ? err.message : "";
      return;
    }
    if (!current()) return;
    if (this._needsRollover()) return this._fetch();
    if (!result || typeof result !== "object" || result.available === false) {
      // No snapshot archived for that day → no line, explicit dated note
      // (plus "archive since <date>" when the service reports its oldest day).
      this._dayForecast = null;
      this._forecastState = "missing";
      this._oldestIssued =
        result && typeof result.oldest_available === "string"
          ? result.oldest_available
          : null;
      return;
    }
    this._issuedAt = typeof result.issued_at === "string" ? result.issued_at : null;
    const wh = result.hourly_wh;
    const arr = new Array(this._dayHours().length).fill(null);
    if (wh && typeof wh === "object") {
      for (const key in wh) {
        const h = this._hourIndex(key);
        if (h < 0) continue;
        const v = energyValue(wh[key]);
        if (v === null) continue;
        arr[h] = (arr[h] ?? 0) + v;
      }
    }
    this._dayForecast = arr;
    this._forecastState = result.curve_source === "legacy" ? "legacy" : "issued";
  }

  /** A fine-data response is authoritative, even when it contains no usable
   * rows. Only an old server without hourly_energy requires client fallback. */
  _historyRows(id, statistics, energy) {
    const legacy = energy === undefined;
    const rows = (legacy ? statistics : energy)?.[id];
    const byHour = new Map();
    const cutoff = this._historyCutoff ?? Date.now();
    if (!isArray(rows) || this._rejectedSources?.[id]) return byHour;
    for (const row of rows) {
      const start = toDate(row?.start)?.getTime();
      if (!Number.isFinite(start) || start % 3600000) continue;
      const samples = legacy ? null : row.samples;
      const wh = energyValue(legacy ? row.mean : row.wh);
      // A repeated bucket is ambiguous, including a corrupt second reading.
      // Each counted interval needs five elapsed minutes. Both forms of
      // hourly estimate (samples === null) require the entire hour to close.
      if (byHour.has(start) || !this._validEnergy(id, wh, samples)
          || start + (samples ?? 12) * 5 * 60000 > cutoff) {
        byHour.set(start, null);
      } else {
        byHour.set(start, { wh, samples });
      }
    }
    return byHour;
  }

  _ingestDay(statistics, sources, energy) {
    const hours = this._dayHours();
    this._dayBars = {};
    this._dayCoverage = {};
    this._estimates = {};
    let any = false;
    for (const id of sources) {
      const rows = this._historyRows(id, statistics, energy);
      const values = hours.map(hour => rows.get(+hour));
      this._dayBars[id] = values.map(row => row?.wh ?? null);
      this._dayCoverage[id] = values.map(row => row?.samples);
      this._estimates[id] = values.map(row => row?.samples === null);
      any ||= values.some(Boolean);
    }
    this._loadState = any ? "ok" : "empty";
    this._lastSuccess = new Date();
  }

  _ingestWeek(statistics, sources, days, energy) {
    // Enumerate the site's real UTC hours so both folds of a DST day survive.
    const windows = days.map(day => this._calendar().hours(day));
    this._weekBars = {};
    this._weekCoverage = {};
    this._estimates = {};
    let any = false;
    for (const id of sources) {
      const rows = this._historyRows(id, statistics, energy);
      const values = windows.map(hours => hours.map(hour => rows.get(+hour)).filter(Boolean));
      this._weekBars[id] = values.map(day => day.length ? day.reduce((sum, row) => sum + row.wh, 0) : null);
      this._weekCoverage[id] = values.map(day => day.filter(row => row.samples === 12).length);
      this._estimates[id] = values.map(day => day.some(row => row.samples === null));
      any ||= values.some(day => day.length);
    }
    this._loadState = any ? "ok" : "empty";
    this._lastSuccess = new Date();
  }

  // --- rendering ----------------------------------------------------------

  _render() {
    if (this._needsRollover()) return this._fetch();
    return preserveUiState(this.shadowRoot, () => this._renderContent());
  }

  _renderContent() {
    const t = this._t();
    const root = this.shadowRoot;
    root.textContent = "";
    root.appendChild(this._style());

    const card = document.createElement("ha-card");
    card.setAttribute("header", this._config.title || t.title);
    root.appendChild(card);

    const body = document.createElement("div");
    body.className = "content";
    card.appendChild(body);

    // No total sensor at all → setup hint, nothing else to draw.
    const ids = this._resolveIds(this._hass || {});
    const hasTotal =
      this._hass && this._hass.states && this._hass.states[ids.total_sensor];
    if (!hasTotal) {
      body.appendChild(this._message(ids.ambiguous ? t.chooseSite : t.noEntities));
      return;
    }

    body.appendChild(this._header(t));
    if (this._view === "day" && this._isLive() && this._config.hours_forecast !== false
        && this._siteComparable === true) {
      body.appendChild(this._forecastControls(t));
    }
    if (!this._modules.length || this._loadState !== "ok") {
      const message = this._loadState === "loading" ? t.loading
        : this._loadState === "error" ? this._statisticsError(t)
        : !this._modules.length ? t.noSources
        : this._isLive() && this._view === "day" ? t.noStats : t.noStatsRange;
      const status = this._message(message);
      status.setAttribute("role", "status");
      body.appendChild(status);
      if (!this._modules.length) return;
    }
    if (this._siteComparable !== true) {
      body.appendChild(this._message(this._siteComparable === false ? t.partialSite : t.unknownSite));
    }
    const offsets = this._view === "week" ? [-6, -5, -4, -3, -2, -1, 0] : [0];
    if (offsets.some(i => this._calendar().hasPartialEdges(this._dayAt(i)))) {
      body.appendChild(this._message(t.partialEdges));
    }
    const readout = document.createElement("div");
    readout.className = "chart-readout";
    readout.setAttribute("role", "status");
    readout.textContent = t.chartInstructions;
    this._plotReadout = readout;
    if (this._view === "week") {
      body.appendChild(this._weekPlot(t));
      if (this._siteComparable === true && this._weekForecastError) {
        const note = this._message(t.forecastError);
        note.setAttribute("role", "status");
        body.appendChild(note);
      }
    } else {
      // Provenance caption ABOVE the plot whenever a line is drawn: live curve
      // vs the archived ~01:30 issued stand (the operator must never guess).
      const caption = this._provenanceCaption(t);
      if (caption) body.appendChild(caption);
      body.appendChild(this._dayPlot(t));
      // Under-plot note when a past day draws NO line: missing vs failed.
      const note = this._forecastNote(t);
      if (note) body.appendChild(note);
    }
    body.appendChild(readout);
    const readiness = this._learningNote(t);
    if (readiness) body.appendChild(readiness);
    body.appendChild(this._legend(t));
    const coverage = this._coverageNote(t);
    if (coverage) body.appendChild(coverage);
    body.appendChild(this._table(t));
    if (this._view === "day" && this._siteComparable === true && this._config.hours_forecast !== false) {
      body.appendChild(this._revisionDetails(t));
    }
  }

  /** Fetch the larger history only while its disclosure is open. The forecast
   * line keeps its own selection and can update independently of this request. */
  async _fetchRevisions() {
    const iso = this._dateAt();
    const state = { seq: this._fetchSeq, status: "loading" };
    this._revisions = state;
    try {
      const result = await callEntryService(this, this._hass, "get_issued_forecast", {
        date: iso, include_history: true,
      });
      state.rows = dailyRevisions(result, this._calendar(), iso);
      state.status = "ready";
    } catch (_error) {
      state.status = "error";
    }
    if (this._revisions !== state || state.seq !== this._fetchSeq || this._siteComparable !== true) return;
    if (this._needsRollover()) return this._fetch();
    this._render();
  }

  _revisionDetails(t) {
    const details = document.createElement("details");
    details.id = "daily-revisions";
    const summary = details.appendChild(document.createElement("summary"));
    summary.id = "daily-revisions-summary";
    summary.textContent = t.revisions;
    const status = details.appendChild(document.createElement("div"));
    status.setAttribute("role", "status");
    let populated = false;
    details.populateRows = () => {
      if (!details.open || populated || this.shadowRoot.getElementById(details.id) !== details) return;
      if (this._needsRollover()) return this._fetch();
      const state = this._revisions;
      if (state?.seq !== this._fetchSeq) {
        status.textContent = t.revisionsLoading;
        if (this._pendingHistory !== this._fetchSeq) this._fetchRevisions();
        return;
      }
      if (state.status === "loading") {
        status.textContent = t.revisionsLoading;
        return;
      }
      populated = true;
      if (!state.rows?.length) {
        status.textContent = state.status === "error" ? t.forecastError
          : state.rows === null ? t.revisionsInvalid : t.revisionsMissing;
        return;
      }
      const locale = t === I18N.de ? "de" : "en";
      const precision = { maximumFractionDigits: 3, minimumFractionDigits: 3 };
      const number = new Intl.NumberFormat(locale, precision);
      const signed = new Intl.NumberFormat(locale, { ...precision, signDisplay: "exceptZero" });
      if (state.rows.length > 1) {
        const first = state.rows[0], last = state.rows.at(-1);
        const label = first.kind === "night" ? t.revisionsSinceNight : t.revisionsSinceFirst;
        const change = key => signed.format(last[key] - first[key]);
        status.appendChild(document.createElement("strong")).textContent = label;
        const net = status.appendChild(document.createElement("div"));
        net.className = "revision-values";
        net.appendChild(document.createElement("span")).textContent = `AC ${change("energy_today_kwh_ac")} kWh`;
        net.appendChild(document.createElement("span")).textContent = `DC ${change("energy_today_kwh")} kWh`;
        status.appendChild(document.createElement("div")).textContent = t.revisionsHelp;
      } else {
        status.textContent = t.revisionsSingle;
      }
      const list = details.appendChild(document.createElement("ol"));
      for (const row of state.rows) {
        const item = list.appendChild(document.createElement("li"));
        const heading = item.appendChild(document.createElement("div"));
        const time = heading.appendChild(document.createElement("time"));
        time.dateTime = row.issued_at;
        time.textContent = this._calendar().hourLabel(new Date(row.issued_at));
        const explanation = row.kind === "revision"
          ? (Object.hasOwn(t.revisionReason, row.reason) ? t.revisionReason[row.reason] : t.revisionReason.unknown)
          : t.revisionKind[row.kind];
        heading.appendChild(document.createElement("span")).textContent = ` · ${explanation}`;
        const values = item.appendChild(document.createElement("div"));
        values.className = "revision-values";
        const add = (basis, energy, delta) => {
          values.appendChild(document.createElement("span")).textContent =
            `${basis} ${number.format(energy)} kWh` + (delta === null ? "" : ` (${signed.format(delta)})`);
        };
        add("AC", row.energy_today_kwh_ac, row.delta_ac_kwh);
        add("DC", row.energy_today_kwh, row.delta_dc_kwh);
      }
    };
    details.addEventListener("toggle", details.populateRows);
    return details;
  }

  _displayForecast(week = this._view === "week") {
    return this._siteComparable === true ? (week ? this._weekForecast : this._dayForecast) : null;
  }

  _productionHours() {
    const hours = this._dayHours();
    const sensor = this._hass?.states?.[this._resolveIds(this._hass).forecast_sensor];
    // Complete hours can still be plotted on an unknown day (SPEC §18.4).
    // That partial live curve cannot establish expected measurement coverage.
    const forecast = this._forecastState === "live" && sensor?.state === "unknown"
      ? null : this._displayForecast(false);
    const producing = hours.map((_, i) => forecast?.[i] > 0
      || this._modules.some((mod) => this._dayBars[mod.id]?.[i] > 0));
    const first = producing.indexOf(true);
    const last = producing.lastIndexOf(true);
    // Both ends need positive evidence. Count the entire intervening span so a
    // zero forecast or missing measurement cannot hide an internal outage.
    return first < 0 ? [] : hours.slice(first, last + 1).map((hour, offset) => ({
      i: first + offset,
      start: hour.getTime(),
    }));
  }

  _coverageNote(t) {
    const week = this._view === "week";
    if (this._loadState === "loading") return null;
    const producing = week ? [] : this._productionHours();
    const now = this._historyCutoff ?? Date.now();
    const closed = producing.filter(({ start }) => start + 3600000 <= now);
    const estimated = this._modules.some(mod => this._estimates?.[mod.id]?.some(Boolean));
    const reported = closed.filter(({ i }) => this._modules.every(mod => this._dayBars[mod.id]?.[i] != null));
    const verified = reported.filter(({ i }) => this._modules.every(mod => this._dayCoverage[mod.id][i] === 12));
    const gaps = [];
    let complete = 0;
    let missing = false;
    for (const mod of this._modules) {
      const covered = closed.filter(({ i }) => this._dayCoverage[mod.id][i] === 12).length;
      const unknown = closed.filter(({ i }) => this._estimates[mod.id][i]).length;
      const reason = t.rejectionReasons[this._rejectedSources?.[mod.id]];
      if (typeof reason === "string") {
        gaps.push(`${mod.name} · ${reason}`);
        missing = true;
      } else if (covered + unknown < closed.length) {
        gaps.push(`${mod.name} ${covered}/${closed.length}`);
        missing ||= closed.some(({ i }) => this._dayBars[mod.id][i] == null);
      } else if (covered === closed.length) {
        complete += 1;
      }
    }
    const summary = t.coverage.replace("{complete}", complete).replace("{total}", this._modules.length)
      .replace("{hours}", closed.length);
    const wrap = document.createElement("div");
    wrap.className = "coverage";
    if (estimated) wrap.appendChild(this._message(t.estimated));
    if (week) {
      wrap.appendChild(this._message(t.partialTotals));
    } else {
      if (closed.length) {
        const unknown = reported.some(({ i }) => this._modules.some(mod => this._estimates[mod.id][i]));
        const report = unknown && !verified.length ? t.reportedEstimate : t.reported;
        wrap.appendChild(this._message(report.replace("{reported}", reported.length)
          .replace("{verified}", verified.length)));
        if (!unknown || gaps.length) wrap.appendChild(this._message(summary));
      } else {
        wrap.appendChild(this._message(producing.length ? t.coveragePending : t.coverageUnknown));
      }
      if (this._modules.some(mod => this._dayCoverage[mod.id]?.some(n => n > 0 && n < 12))) {
        wrap.appendChild(this._message(t.partialHours));
      }
    }
    if (closed.length && producing.some(({ start }) => start <= now && now < start + 3600000)) {
      wrap.appendChild(this._message(t.coverageOpen));
    }
    if (missing) wrap.appendChild(this._message(t.gapHelp));
    if (gaps.length > 2) {
      const details = document.createElement("details");
      details.id = "power-coverage";
      const label = document.createElement("summary");
      label.textContent = t.coverageGap;
      details.appendChild(label);
      const list = document.createElement("ul");
      for (const gap of gaps) {
        const item = document.createElement("li");
        item.textContent = gap;
        list.appendChild(item);
      }
      details.appendChild(list);
      wrap.appendChild(details);
    } else if (gaps.length) {
      wrap.appendChild(this._message(`${t.coverageGap} · ${gaps.join(" · ")}`));
    }
    return wrap;
  }

  _learningNote(t) {
    if (!this._isLive() || this._view === "week") return null;
    const ids = this._resolveIds(this._hass || {});
    const sensor = this._hass?.states?.[ids.forecast_sensor];
    if (!sensor || ["unknown", "unavailable"].includes(sensor.state)) return null;
    const readiness = sensor.attributes?.quantile_readiness;
    if (!readiness?.enabled) return null;
    const key = this._dateAt();
    const day = readiness.by_day?.[key];
    if (!day) return null;
    const label = day.state === "trained" ? t.learningTrained : day.state === "partial" ? t.learningPartial : t.learningCold;
    const weather = readiness.weather_status === "fresh" ? "" :
      ` ${readiness.weather_status === "cached" ? t.learningCached : t.learningDegraded}.`;
    const note = this._message(`${label}: ${day.trained_slots}/${day.positive_slots}; ${readiness.dated_days} ${t.evidenceDays}.${weather}`);
    note.setAttribute("role", "status");
    return note;
  }

  _statisticsError(t) {
    return (t[this._historyError] || t.statisticsError) + (this._lastSuccess
      ? ` ${t.lastSuccess} ${this._lastSuccess.toLocaleString(this._hass?.language || "en", {
        timeZone: this._calendar().timeZone })}` : "");
  }

  _partialHour(id, index) {
    const samples = this._dayCoverage?.[id]?.[index];
    return samples > 0 && samples < 12;
  }

  _partialDay(id, index, date) {
    const calendar = this._calendar();
    return calendar.hasPartialEdges(date) || (this._weekCoverage?.[id]?.[index] || 0) < calendar.hours(date).length;
  }

  _table(t) {
    const week = this._view === "week";
    const bars = week ? this._weekBars : this._dayBars;
    const forecast = this._displayForecast(week);
    // Rows are populated lazily, potentially after local midnight. Freeze
    // their timestamps together with the values captured for this render.
    const dates = week ? Array.from({ length: 7 }, (_, i) => this._dayAt(-6 + i)) : this._dayHours();
    const rows = () => dates.map((date, i) => {
      const values = this._modules.map((m) => bars[m.id]?.[i] ?? null);
      const partial = this._modules.map(mod => week ? this._partialDay(mod.id, i, date) : this._partialHour(mod.id, i));
      const estimates = this._modules.map(mod => this._estimates?.[mod.id]?.[i]);
      const measured = values.some((v) => v == null) ? "—"
        : measuredValue(values.reduce((a, b) => a + b, 0), partial.some(Boolean), estimates.some(Boolean));
      return [week ? this._calendar().key(date) : this._calendar().hourLabel(date),
        ...values.map((v, module) => measuredValue(v, partial[module], estimates[module])),
        measured, ...(forecast ? [forecast[i] == null ? "—" : fmtVal(forecast[i])] : [])];
    });
    const sum = this._siteComparable === true ? t.total : t.capturedTotal;
    return dataTable(t.table, [t.time, ...this._modules.map((m) => m.name), sum, ...(forecast ? [t.forecast] : [])], rows);
  }

  /** Right-aligned caption above the day plot while a forecast line is drawn. */
  _provenanceCaption(t) {
    if (!this._displayForecast(false)) return null;
    let text = null;
    if (this._forecastState === "live") text = t.forecastLive;
    else if (this._forecastState === "issued") text = t.forecastIssued;
    else if (this._forecastState === "legacy") text = t.forecastLegacy;
    if (!text) return null;
    const div = document.createElement("div");
    div.className = "provenance";
    const ids = this._resolveIds(this._hass);
    const live = this._forecastState === "live";
    const timestamp = live
      ? this._hass?.states?.[ids.forecast_sensor]?.attributes?.[A_COMPUTED_AT] : this._issuedAt;
    if (typeof timestamp === "string" && (!live || ISO_INSTANT.test(timestamp))) {
      const stamp = new Date(timestamp);
      if (Number.isFinite(stamp.getTime())) text += ` · ${stamp.toLocaleString(this._hass?.language || "en", { timeZone: this._calendar().timeZone })}`;
    }
    div.textContent = text;
    return div;
  }

  /** The day view's under-plot forecast note (or null): missing vs error. */
  _forecastNote(t) {
    if ((this._isLive() && this._forecastMode === "live") || this._siteComparable !== true) return null;
    let text = null;
    if (this._forecastState === "loading") {
      text = t.forecastLoading;
    } else if (this._forecastState === "error") {
      text = t.forecastError;
    } else if (this._forecastState === "missing") {
      text = t.forecastMissing.replace(
        "{d}",
        this._calendar().shortDate(this._dayAt(), true),
      );
      if (this._oldestIssued) {
        text += t.archiveSince.replace(
          "{d}",
          shortDateYearISO(this._oldestIssued),
        );
      }
    }
    if (!text) return null;
    const div = document.createElement("div");
    div.className = "note";
    div.setAttribute("role", "status");
    div.textContent = text;
    return div;
  }

  /** Header row: ◀ [label] ▶ day/week nav on the left, Day|Week toggle right. */
  _header(t) {
    const wrap = document.createElement("div");
    wrap.className = "header";

    // Left: previous / label / next. ▶ is disabled once the window ends today.
    const nav = document.createElement("div");
    nav.className = "nav";
    const prev = document.createElement("button");
    prev.type = "button";
    prev.id = "power-prev";
    prev.className = "nav-btn";
    prev.textContent = "◀";
    prev.title = t.prev;
    prev.setAttribute("aria-label", t.prev);
    prev.addEventListener("click", () => this._navigate(-1));
    const label = document.createElement("span");
    label.className = "nav-label";
    label.textContent = this._navLabel(t);
    const next = document.createElement("button");
    next.type = "button";
    next.id = "power-next";
    next.className = "nav-btn";
    next.textContent = "▶";
    next.title = t.next;
    next.setAttribute("aria-label", t.next);
    next.disabled = this._isLive();
    next.addEventListener("click", () => this._navigate(1));
    nav.appendChild(prev);
    nav.appendChild(label);
    nav.appendChild(next);
    wrap.appendChild(nav);

    // Right: Day|Week two-option toggle (same visual style as the shade card's).
    const toggle = document.createElement("div");
    toggle.className = "toggle";
    toggle.setAttribute("role", "group");
    for (const [key, text] of [
      ["day", t.viewDay],
      ["week", t.viewWeek],
    ]) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = `power-view-${key}`;
      btn.textContent = text;
      btn.className = "toggle-btn" + (this._view === key ? " active" : "");
      pressed(btn, this._view === key);
      btn.addEventListener("click", () => this._setView(key));
      toggle.appendChild(btn);
    }
    wrap.appendChild(toggle);
    return wrap;
  }

  _forecastControls(t) {
    const group = document.createElement("div");
    group.className = "toggle forecast-controls";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", t.forecastMode);
    for (const [mode, label] of [["live", t.forecastModeLive], ["issued", t.forecastModeIssued]]) {
      const button = document.createElement("button");
      button.id = `power-forecast-${mode}`;
      button.type = "button";
      button.textContent = label;
      const active = this._forecastMode === mode;
      button.className = active ? "toggle-btn active" : "toggle-btn";
      pressed(button, active);
      button.addEventListener("click", () => this._setForecastMode(mode));
      group.appendChild(button);
    }
    return group;
  }

  async _setForecastMode(mode) {
    if (mode === this._forecastMode || !this._isLive() || this._view !== "day" || this._siteComparable !== true) return;
    this._forecastMode = mode;
    this._issuedRequest = null;
    if (this._needsRollover()) return this._fetch();
    const hass = this._hass;
    if (mode === "live") {
      this._recomputeForecast(hass.states[this._resolveIds(hass).forecast_sensor]);
      this._render();
      return;
    }
    this._dayForecast = null;
    this._forecastState = "loading";
    this._render();
    const seq = this._fetchSeq;
    await this._fetchIssued(hass, this._dateAt(), seq, true);
    if (seq === this._fetchSeq && this._forecastMode === mode) this._render();
  }

  /** The nav label: Today/Yesterday/date (day) or the 7-day window (week). */
  _navLabel(t) {
    if (this._view === "week") {
      const end = this._dayAt();
      const start = this._dayAt(-6);
      return `${this._calendar().shortDate(start)}–${this._calendar().shortDate(end, true)}`;
    }
    if (this._isLive()) return t.today;
    if (this._selectedDate === this._calendar().shift(this._calendar().key(), -1)) return t.yesterday;
    const lang = ((this._hass && this._hass.language) || "en").replace("_", "-");
    const d = this._dayAt();
    try {
      return d.toLocaleDateString(lang, { timeZone: this._calendar().timeZone });
    } catch (_e) {
      return this._calendar().key(d);
    }
  }

  _style() {
    const style = document.createElement("style");
    style.textContent = `
      ${cardControlsCss}
      .content { padding: 0 16px 16px; }
      .header {
        display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
        justify-content: space-between; padding: 4px 0 12px;
      }
      .nav { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 8px; }
      .nav-btn {
        font: inherit; line-height: 1; cursor: pointer;
        color: var(--primary-text-color);
        background: var(--card-background-color, #fff);
        border: 1px solid var(--divider-color, #e0e0e0);
        border-radius: 6px; min-height: 44px; min-width: 44px; padding: 4px 10px;
      }
      .nav-btn:disabled { opacity: 0.4; cursor: default; }
      .nav-label {
        min-width: 8.5em; text-align: center; font-weight: 600;
        color: var(--primary-text-color); font-variant-numeric: tabular-nums;
      }
      .toggle {
        display: inline-flex; border: 1px solid var(--divider-color, #e0e0e0);
        border-radius: 6px; overflow: hidden; min-height: 44px;
      }
      .toggle-btn {
        font: inherit; color: var(--primary-text-color); cursor: pointer;
        background: var(--card-background-color, #fff); border: 0;
        padding: 6px 12px;
      }
      .forecast-controls { margin-bottom: 6px; flex-wrap: wrap; }
      .toggle-btn + .toggle-btn { border-left: 1px solid var(--divider-color, #e0e0e0); }
      .plot { width: 100%; height: auto; display: block; }
      .chart-readout { padding-top: 6px; min-height: 1.4em; font-size: 0.9rem; }
      .coverage .msg { padding: 6px 0; }
      .coverage details { font-size: 0.9rem; }
      #daily-revisions { line-height: 1.45; }
      #daily-revisions summary { padding: 0 0.25rem; }
      #daily-revisions [role="status"] {
        margin-top: 0.5rem; font-size: 0.9rem; color: var(--secondary-text-color);
      }
      #daily-revisions [role="status"] .revision-values {
        color: var(--primary-text-color); font-weight: 600; margin-bottom: 0.5rem;
      }
      #daily-revisions ol { margin: 0.5rem 0 0; padding: 0; list-style: none; }
      #daily-revisions li { padding: 0.6rem 0; border-top: 1px solid var(--divider-color, #ccc); }
      #daily-revisions time { font-weight: 600; }
      .revision-values {
        display: flex; flex-wrap: wrap; gap: 0.15rem 1rem; margin-top: 0.2rem;
        font-variant-numeric: tabular-nums;
      }
      .provenance {
        text-align: right; padding: 0 2px 2px;
        color: var(--secondary-text-color); font-size: 0.75rem;
      }
      .note {
        margin-top: 8px; text-align: center;
        color: var(--secondary-text-color); font-size: 0.85rem;
      }
      .legend {
        display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
        gap: 8px 16px; padding: 12px 2px;
      }
      .legend .item {
        display: inline-flex; align-items: center; gap: 6px;
        min-width: 0; font-size: 0.875rem; line-height: 1.35; color: var(--primary-text-color);
      }
      .legend .swatch {
        width: 12px; height: 12px; border-radius: 3px; flex: 0 0 auto;
      }
      .msg {
        padding: 8px 2px; line-height: 1.4;
        color: var(--secondary-text-color);
      }
    `;
    return style;
  }

  _message(text) {
    const div = document.createElement("div");
    div.className = "msg";
    div.textContent = text;
    return div;
  }

  _legend(t) {
    const wrap = document.createElement("div");
    wrap.className = "legend";
    for (const mod of this._modules) {
      const item = document.createElement("span");
      item.className = "item";
      const sw = document.createElement("span");
      sw.className = "swatch";
      sw.style.background = mod.color;
      item.appendChild(sw);
      const label = document.createElement("span");
      label.textContent = mod.name;
      item.appendChild(label);
      wrap.appendChild(item);
    }
    return wrap;
  }

  _dayPlot(t) {
    const forecast = this._displayForecast(false);
    // --- domains ---------------------------------------------------------
    let dataMax = 0;
    for (let h = 0; h < this._dayHours().length; h++) {
      let stack = 0;
      for (const mod of this._modules) {
        const v = (this._dayBars[mod.id] && this._dayBars[mod.id][h]) || 0;
        if (v > 0) stack += v;
      }
      if (stack > dataMax) dataMax = stack;
      if (forecast && forecast[h] > dataMax) {
        dataMax = forecast[h];
      }
    }
    const axis = niceAxis(dataMax > 0 ? dataMax * 1.05 : 0);
    const yMax = axis.max;
    const unitKwh = yMax >= 1000;

    // --- layout (viewBox ~16:7) -----------------------------------------
    const W = plotWidth(this, 800);
    const H = Math.max(220, Math.min(350, Math.round(W * 0.44)));
    const m = { top: 14, right: 16, bottom: 30, left: 60 };
    const plotW = W - m.left - m.right;
    const plotH = H - m.top - m.bottom;
    const colW = plotW / this._dayHours().length;
    const X = (hourFloat) => m.left + (hourFloat / this._dayHours().length) * plotW;
    const Y = (wh) => m.top + (1 - wh / yMax) * plotH;

    const el = svg("svg", {
      class: "plot",
      viewBox: `0 0 ${W} ${H}`,
      preserveAspectRatio: "xMidYMid meet",
      role: "img",
    });

    describeChart(el, forecast ? t.chartDescription : t.measuredChartDescription);
    el.appendChild(this._axes(X, Y, axis, unitKwh, m, plotW, plotH));

    // --- stacked bars ----------------------------------------------------
    const barW = Math.max(1, colW - 3);
    for (let h = 0; h < this._dayHours().length; h++) {
      const bx = X(h) + (colW - barW) / 2;
      let acc = 0;
      for (const mod of this._modules) {
        const v = (this._dayBars[mod.id] && this._dayBars[mod.id][h]) || 0;
        if (v <= 0) continue;
        const yTop = Y(acc + v);
        const yBot = Y(acc);
        el.appendChild(
          svg("rect", {
            x: bx,
            y: yTop,
            width: barW,
            height: Math.max(0, yBot - yTop),
            fill: mod.color,
          }),
        );
        acc += v;
      }
    }

    // Missing intervals break the line; a real zero remains on the baseline.
    if (forecast) {
      const commands = [];
      let gap = true;
      for (let h = 0; h < this._dayHours().length; h++) {
        const value = forecast[h];
        if (value == null) { gap = true; continue; }
        const y = Y(value);
        commands.push(`${gap ? "M" : "L"}${X(h)},${y} L${X(h + 1)},${y}`);
        gap = false;
      }
      el.appendChild(svg("path", { d: commands.join(" "), fill: "none",
        stroke: "var(--primary-text-color)", "stroke-width": "2",
        "stroke-dasharray": "5 4", opacity: "0.7" }));
    }

    // --- crosshair and chart readout ------------------------
    const crosshair = svg("g", { class: "crosshair" });
    el.appendChild(crosshair);
    const overlay = svg("rect", {
      x: m.left,
      y: m.top,
      width: plotW,
      height: plotH,
      fill: "transparent",
      "pointer-events": "all",
    });
    el.appendChild(overlay);

    const ctx = {
      svgEl: el,
      crosshair,
      t,
      mode: "day",
      hours: this._dayHours(),
      cols: this._dayHours().length,
      modules: this._modules,
      bars: this._dayBars,
      partial: (id, index) => this._partialHour(id, index),
      forecast,
      totalLabel: this._siteComparable === true ? t.total : t.capturedTotal,
      readout: this._plotReadout,
      m,
      plotW,
      plotH,
      colW,
      W,
    };
    inspectChart(el, overlay, ctx.cols, (event) => this._hoverMove(event, ctx),
      (index) => this._drawHover(ctx, index), () => this._hoverLeave(ctx));

    return el;
  }

  /** Week view: 7 stacked day-bars + a dashed forecast segment per day. */
  _weekPlot(t) {
    const forecast = this._displayForecast(true);
    const COLS = 7;
    const days = [];
    for (let i = 0; i < COLS; i++) days.push(this._dayAt(-6 + i));

    // --- domain: max stacked daily total across the 7 days ---------------
    let dataMax = 0;
    for (let i = 0; i < COLS; i++) {
      let stack = 0;
      for (const mod of this._modules) {
        const v = (this._weekBars[mod.id] && this._weekBars[mod.id][i]) || 0;
        if (v > 0) stack += v;
      }
      if (stack > dataMax) dataMax = stack;
      const f = forecast && forecast[i];
      if (typeof f === "number" && f > dataMax) dataMax = f;
    }
    const axis = niceAxis(dataMax > 0 ? dataMax * 1.05 : 0);
    const yMax = axis.max;
    const unitKwh = yMax >= 1000;

    // --- layout (same viewBox as the day view) ---------------------------
    const W = plotWidth(this, 800);
    const H = Math.max(220, Math.min(350, Math.round(W * 0.44)));
    const m = { top: 14, right: 16, bottom: 40, left: 60 };
    const plotW = W - m.left - m.right;
    const plotH = H - m.top - m.bottom;
    const colW = plotW / COLS;
    const X = (i) => m.left + (i / COLS) * plotW;
    const Y = (wh) => m.top + (1 - wh / yMax) * plotH;

    const el = svg("svg", {
      class: "plot",
      viewBox: `0 0 ${W} ${H}`,
      preserveAspectRatio: "xMidYMid meet",
      role: "img",
    });

    describeChart(el, forecast ? t.chartDescription : t.measuredChartDescription);
    el.appendChild(this._weekAxes(Y, axis, unitKwh, m, plotW, plotH, days, t));

    // --- stacked day bars ------------------------------------------------
    const barW = Math.max(1, colW * 0.6);
    for (let i = 0; i < COLS; i++) {
      const bx = X(i) + (colW - barW) / 2;
      let acc = 0;
      for (const mod of this._modules) {
        const v = (this._weekBars[mod.id] && this._weekBars[mod.id][i]) || 0;
        if (v <= 0) continue;
        const yTop = Y(acc + v);
        const yBot = Y(acc);
        el.appendChild(
          svg("rect", {
            x: bx,
            y: yTop,
            width: barW,
            height: Math.max(0, yBot - yTop),
            fill: mod.color,
          }),
        );
        acc += v;
      }
    }

    // --- forecast: one dashed segment per day (issued past / live today) --
    if (forecast) {
      // A horizontal dash at the day's forecast-total height, centred over its
      // column (same width as the bar). A day without an archived snapshot has
      // NO segment — an honest gap, mirroring the day view's missing note.
      const segHalf = colW * 0.3;
      for (let i = 0; i < COLS; i++) {
        const v = forecast[i];
        if (typeof v !== "number") continue;
        const y = Y(v);
        const xc = X(i) + colW / 2;
        el.appendChild(
          svg("line", {
            x1: xc - segHalf,
            y1: y,
            x2: xc + segHalf,
            y2: y,
            stroke: "var(--primary-text-color)",
            "stroke-width": "2",
            "stroke-dasharray": "5 4",
            opacity: "0.7",
          }),
        );
      }
    }

    // --- crosshair and chart readout (per day) --------------
    const crosshair = svg("g", { class: "crosshair" });
    el.appendChild(crosshair);
    const overlay = svg("rect", {
      x: m.left,
      y: m.top,
      width: plotW,
      height: plotH,
      fill: "transparent",
      "pointer-events": "all",
    });
    el.appendChild(overlay);

    const ctx = {
      svgEl: el,
      crosshair,
      t,
      mode: "week",
      cols: COLS,
      days,
      modules: this._modules,
      bars: this._weekBars,
      partial: (id, index) => this._partialDay(id, index, days[index]),
      forecast,
      totalLabel: this._siteComparable === true ? t.total : t.capturedTotal,
      readout: this._plotReadout,
      m,
      plotW,
      plotH,
      colW,
      W,
    };
    inspectChart(el, overlay, ctx.cols, (event) => this._hoverMove(event, ctx),
      (index) => this._drawHover(ctx, index), () => this._hoverLeave(ctx));

    return el;
  }

  _weekAxes(Y, axis, unitKwh, m, plotW, plotH, days, t) {
    const group = plotAxes(m, plotW, plotH, axis.ticks, Y, (tick) => fmtTick(tick, unitKwh));
    const colW = plotW / days.length;
    const bottom = m.top + plotH;
    // On narrow layouts alternate date labels; the table still names every day.
    for (let i = 0; i < days.length; i += colW >= 34 ? 1 : 2) {
      const day = days[i];
      const x = m.left + (i + 0.5) * colW;
      axisLabel(group, x, bottom + 14, t.weekdays[this._calendar().weekday(day)]);
      axisLabel(group, x, bottom + 30, this._calendar().shortDate(day));
    }
    return group;
  }

  _axes(X, Y, axis, unitKwh, m, plotW, plotH) {
    const group = plotAxes(m, plotW, plotH, axis.ticks, Y, (tick) => fmtTick(tick, unitKwh));
    const hours = this._dayHours();
    const minSpacing = this._calendar().hasPartialEdges(this._dayAt()) ? 40 : 32;
    const step = [3, 6, 12].find(n => plotW / hours.length * n >= minSpacing) || 24;
    const bottom = m.top + plotH;
    for (let h = 0; h <= hours.length; h += step) {
      const x = X(h);
      if (h < hours.length) {
        const { hour, minute } = this._calendar().parts(hours[h]);
        axisLabel(group, X(h + 0.5), bottom + 14, minute === "00" ? hour : `${hour}:${minute}`);
      }
      group.appendChild(svg("line", { x1: x, y1: bottom, x2: x, y2: bottom + 4, stroke: AXIS_COLOR }));
    }
    return group;
  }

  // --- hover crosshair ----------------------------------------------------

  /** Pointer move over the plot → snap to the hovered column (hour or day). */
  _hoverMove(ev, ctx) {
    const rect = ctx.svgEl.getBoundingClientRect();
    if (!rect.width) return;
    const clientX =
      ev.touches && ev.touches.length ? ev.touches[0].clientX : ev.clientX;
    if (typeof clientX !== "number") return;
    const vbx = ((clientX - rect.left) / rect.width) * ctx.W;
    let i = Math.floor((vbx - ctx.m.left) / ctx.colW);
    if (i < 0) i = 0;
    if (i > ctx.cols - 1) i = ctx.cols - 1;
    this._drawHover(ctx, i);
    return i;
  }

  /** Pointer left the plot → drop the crosshair + panel. */
  _hoverLeave(ctx) {
    if (ctx.readout) ctx.readout.textContent = ctx.t.chartInstructions;
    const g = ctx.crosshair;
    while (g.firstChild) g.removeChild(g.firstChild);
  }

  /** Readout rows for column ``i``: title, per-module Wh, total, forecast. */
  _readoutRows(ctx, i) {
    const rows = [];
    if (ctx.mode === "week") {
      const d = ctx.days[i];
      const wd = (ctx.t.weekdays && ctx.t.weekdays[this._calendar().weekday(d)]) || "";
      rows.push({ kind: "title", text: `${wd} ${this._calendar().shortDate(d)}` });
    } else {
      rows.push({ kind: "title", text: this._calendar().hourLabel(ctx.hours[i]) });
    }
    let total = 0;
    let complete = true;
    let partial = false;
    let estimated = false;
    for (const mod of ctx.modules) {
      const v = ctx.bars[mod.id]?.[i] ?? null;
      const incomplete = ctx.partial?.(mod.id, i) || false;
      partial ||= incomplete;
      const estimate = this._estimates?.[mod.id]?.[i];
      estimated ||= estimate;
      if (v == null) complete = false;
      else total += v;
      rows.push({ kind: "mod", color: mod.color, name: mod.name, val: v, partial: incomplete, estimate });
    }
    rows.push({ kind: "total", name: ctx.totalLabel || ctx.t.total, val: complete ? total : null, partial, estimate: estimated });
    // Day view: the hourly line value. Week view: the day's forecast total —
    // null on a gap day (no archived snapshot), rendered as "—".
    if (ctx.forecast) {
      rows.push({ kind: "forecast", name: ctx.t.forecast, val: ctx.forecast[i] });
    }
    return rows;
  }

  /** (Re)build the crosshair column highlight and readout for column i. */
  _drawHover(ctx, i) {
    const g = ctx.crosshair;
    while (g.firstChild) g.removeChild(g.firstChild);
    const m = ctx.m;
    const xL = m.left + i * ctx.colW;
    const xc = xL + ctx.colW / 2;

    // (a) faint column highlight.
    g.appendChild(
      svg("rect", {
        x: xL,
        y: m.top,
        width: ctx.colW,
        height: ctx.plotH,
        fill: "var(--primary-text-color)",
        opacity: "0.06",
      }),
    );
    // (b) dashed vertical crosshair line at the column centre.
    g.appendChild(
      svg("line", {
        x1: xc,
        y1: m.top,
        x2: xc,
        y2: m.top + ctx.plotH,
        stroke: "var(--secondary-text-color)",
        "stroke-width": "1",
        opacity: "0.6",
        "stroke-dasharray": "4 3",
      }),
    );

    if (ctx.readout) {
      ctx.readout.textContent = this._readoutRows(ctx, i).map((row) =>
        row.kind === "title" ? row.text : `${row.name} ${measuredValue(row.val, row.partial, row.estimate)}`
      ).join(" · ");
    }

  }
}

if (!customElements.get(CARD_TAG)) {
  customElements.define("balcony-power-history-card", BalconyPowerHistoryCard);
}

// Advertise the card to the Lovelace "Add card" picker.
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Balcony Power History",
    description:
      "Stacked hourly/daily production per module + forecast line, with day and week navigation (Balcony Solar Forecast).",
    preview: true,
    documentationURL:
      "https://github.com/danielr0815/balcony-solar-forecast/blob/main/docs/DASHBOARD.md",
  });
}

// One load banner (no version string — the resource URL carries the version).
console.info(
  "%c Balcony Power History Card ",
  "color:#fff;background:#3498db;font-weight:700;border-radius:4px;padding:2px 6px",
);
