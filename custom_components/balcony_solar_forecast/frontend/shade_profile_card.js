/**
 * Balcony Shade Profile card — sun path vs. learned shading (SPEC §18.3).
 *
 * OWNERSHIP: this file is SHIPPED AND SERVED BY THE INTEGRATION. The Python
 * side (`_frontend.py`) serves it as a static path under
 *   /balcony_solar_forecast/frontend/shade_profile_card.js
 * and, in storage-mode Lovelace, auto-registers it as a dashboard resource, so
 * the card shows up in the "Add card" picker with ZERO extra installs and ZERO
 * manual YAML. It replaces the opt-in HACS `apexcharts-card` snippet
 * (`dashboards/shade_profile_apexcharts.yaml`) and renders the SAME picture:
 *   - the sun path (elevation over azimuth) for a chosen date;
 *   - the currently-learned effective beam transmittance τ coloured per sample
 *     (τ≥0.85 free / green, 0.5≤τ<0.85 partial / amber, τ<0.5 shaded / red —
 *     EXACTLY the ApexCharts thresholds and colours, SHADE_PROFILE_TAU_*);
 *   - the learned shade horizon (filled) and the static config horizon (dashed).
 *
 * No external dependencies: plain `HTMLElement` + shadow DOM + programmatic SVG via
 * `document.createElementNS`. No lit, no CDN imports, no build step, no
 * minification. Cache-busting is handled entirely by the versioned resource URL
 * (`?v=<integration version>`), so this file carries no version string.
 *
 * It reads three integration-owned entities (device "Balcony Solar Forecast"),
 * auto-discovered from `hass.states` when not explicitly configured:
 *   - sensor.*_shade_profile         state = shaded fraction %, curve arrays as attributes
 *   - select.*_shade_profile_module  the module/plane picker
 *   - date.*_shade_profile_date      the date picker
 * The only state it writes is via the two control entities (select_option /
 * date.set_value) when the user changes the module or the date.
 */

// Propagate the resource cache-buster to every local dependency (SPEC §18.5).
const dependency = (name) => new URL(`./${name}${new URL(import.meta.url).search}`, import.meta.url);
const { connectionKey, ensureRegistry, stopRegistry, resolveEntities, callEntryService } = await import(dependency("card_data.js"));
const { preserveUiState, labelControl, pressed, describeChart, dataTable, observePlotWidth, stopPlotWidth, plotWidth, inspectChart, cardStatus, cardControlsCss, sameCardState, svg, GRID_COLOR, axisLabel, plotAxes } = await import(dependency("card_ui.js"));

const SELECTION_TIMEOUT_MS = 5000;
const SELECTION_FIELDS = {
  module: ["module_select", "select", "select_option", "option"],
  date: ["date_entity", "date", "set_value", "date"],
};

const CARD_TAG = "balcony-shade-profile-card";

// τ colour thresholds — kept byte-identical to the ApexCharts snippet and to
// SHADE_PROFILE_TAU_THRESHOLD (the τ<0.5 "shaded" cut the sensor's headline and
// the learned shade horizon also use).
const TAU_FREE_MIN = 0.85; // τ ≥ this  → free
const TAU_PARTIAL_MIN = 0.5; // τ in [0.5, 0.85) → partial; below → shaded
const COLOR_FREE = "#238655";
const COLOR_PARTIAL = "#b56712";
const COLOR_SHADED = "#c34b3f";
const COLOR_SUN = "color-mix(in srgb, #f1c40f 55%, var(--primary-text-color, CanvasText))"; // sun-path polyline (+ comparison overlay, dashed)
const COLOR_SHADE_FILL = "#7f8c8d"; // learned shade horizon fill
const COLOR_STATIC_HORIZON = "var(--secondary-text-color, CanvasText)"; // static config horizon (dashed)

// Confidence visualisation (SPEC §9.2): each sun-path dot's radius encodes the
// pooled shademap-bin evidence n behind that sample. n=0 (static prior only) →
// a small HOLLOW ring; n>0 → a filled dot whose radius ramps DOT_R_MIN..DOT_R_FULL
// and SATURATES at N_SAT samples (beyond which more evidence adds no size). The
// comparison overlay reuses the sizing but its rings are ALWAYS hollow.
const DOT_R_FULL = 3; // radius at/above N_SAT samples (the pre-confidence size)
const DOT_R_MIN = 1.65; // radius for n=0 / a single sample (~55% of DOT_R_FULL)
const N_SAT = 12; // evidence count at which the dot reaches full size

// Sensor attribute names (must match const.ATTR_SP_* on the Python side).
const A_AZIMUTH = "azimuth";
const A_SUN_ELEVATION = "sun_elevation";
const A_TRANSMITTANCE = "transmittance";
// The module's OWN-channel τ (read-time pooling, SPEC §9.2). Non-empty only when
// the plane is grouped; drives the "Single" view of the group/single toggle.
const A_TRANSMITTANCE_INDIVIDUAL = "transmittance_individual";
// Pooled shademap-bin evidence n per sun-path sample (SPEC §9.2). Drives the
// confidence dot sizing; a missing / short array falls back to fixed-size dots.
const A_SAMPLE_N = "sample_n";
const A_SAMPLE_N_INDIVIDUAL = "sample_n_individual";
const A_TIME = "time";
const A_HORIZON_AZIMUTH = "horizon_azimuth";
const A_SHADE_HORIZON = "shade_horizon";
const A_SHADE_HORIZON_INDIVIDUAL = "shade_horizon_individual";
const A_STATIC_HORIZON = "static_horizon";
// The plotted module + local date, echoed by the sensor's profile dict. Used to
// tag the comparison fetch (re-fetch on module change) + the legend line.
const A_MODULE = "module";
const A_DATE = "date";
// Year-stable x-axis bounds (widest daylight azimuth span of the whole year at
// the site, both solstices — computed Python-side). Fixing the axis to these
// keeps the sun path comparable across dates instead of rescaling per season.
const A_AXIS_AZ_MIN = "axis_azimuth_min";
const A_AXIS_AZ_MAX = "axis_azimuth_max";

// Entity auto-discovery, i18n-proof: the Python side sets every entity's
// unique_id to "{entry_id}_{key}" (sensor.py BalconyForecastEntity), and the
// key is LANGUAGE-STABLE — while the entity_id's object slug is generated from
// the TRANSLATED entity name, so a German install gets e.g.
// "sensor...._verschattungsprofil", which the English regex below can never
// match. Discovery therefore matches the entity registry's unique_id SUFFIX
// (platform-gated); the entity_id regex stays only as a fallback for a hass
// without registry access (and for the sync picker preview, which cannot await
// the websocket call).
const KEY_SENSOR = "shade_profile";
const KEY_SELECT = "shade_profile_module";
const KEY_DATE = "shade_profile_date";
const RE_SENSOR = /^sensor\..*shade_profile$/;
const RE_SELECT = /^select\..*shade_profile_module$/;
const RE_DATE = /^date\..*shade_profile_date$/;
const ENTITY_DEFINITIONS = [
  ["sensor", KEY_SENSOR, RE_SENSOR],
  ["module_select", KEY_SELECT, RE_SELECT],
  ["date_entity", KEY_DATE, RE_DATE],
];
const LEGACY_INSTALLER_TITLE = "Shade profile diagram";

// Tiny i18n dict keyed off the two-letter `hass.language`; English fallback.
const I18N = {
  en: {
    table: "Values as a table", time: "Time",
    chartDescription: "Sun path and shade horizons. Detailed values follow in a table.",
    title: "Shade profile", module: "Module", shared: "Shared in Home Assistant",
    local: "This card only", selecting: "Waiting for Home Assistant: {value}",
    selectionError: "Home Assistant could not change this selection.",
    selectionTimeout: "Home Assistant did not confirm the change in time.",
    compareLoading: "Loading comparison…", compareScope: "Individual values are unavailable for the comparison date.",
    date: "Date",
    view: "View",
    viewGroup: "Group",
    viewSingle: "Single",
    shaded: "of sun positions shaded", correction: "Model correction",
    compare: "Compare",
    clearCompare: "Clear comparison",
    compareError: "Comparison date could not be loaded.",
    hoverVs: "vs",
    chooseSite: "Multiple sites found. Set entry_id in the card configuration to select a site.",
    noEntities:
      "No shade-profile entities found — is the Balcony Solar Forecast integration set up?",
    noSamples: "No daylight samples for this date.",
    hoverIdle: "Point or tap for details. With the chart focused, use ← and →.",
    hoverShading: "Shading",
    hoverElevation: "Elevation",
    hoverEdge: "Shade edge",
    now: "Now",
    compass: ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
  },
  de: {
    table: "Werte als Tabelle", time: "Zeit",
    chartDescription: "Sonnenbahn und Schattenhorizonte. Detailwerte stehen in der folgenden Tabelle.",
    title: "Verschattungsprofil", module: "Modul", shared: "Gemeinsam in Home Assistant",
    local: "Nur auf dieser Karte", selecting: "Warte auf Home Assistant: {value}",
    selectionError: "Home Assistant konnte die Auswahl nicht ändern.",
    selectionTimeout: "Home Assistant hat die Änderung nicht rechtzeitig bestätigt.",
    compareLoading: "Vergleich wird geladen…", compareScope: "Für das Vergleichsdatum fehlen Einzelwerte.",
    date: "Datum",
    view: "Ansicht",
    viewGroup: "Gruppe",
    viewSingle: "Einzeln",
    shaded: "der Sonnenpositionen verschattet", correction: "Modellkorrektur",
    compare: "Vergleich",
    clearCompare: "Vergleich löschen",
    compareError: "Vergleichsdatum konnte nicht geladen werden.",
    hoverVs: "vs",
    chooseSite: "Mehrere Anlagen gefunden. Wähle die Anlage mit entry_id in der Kartenkonfiguration aus.",
    noEntities:
      "Keine Verschattungsprofil-Entitäten gefunden — ist die Integration „Balcony Solar Forecast“ eingerichtet?",
    noSamples: "Keine Tageslicht-Datenpunkte für dieses Datum.",
    hoverIdle: "Zeigen oder tippen für Details. Im fokussierten Diagramm mit ← und → wechseln.",
    hoverShading: "Verschattung",
    hoverElevation: "Elevation",
    hoverEdge: "Schattenkante",
    now: "Jetzt",
    compass: ["N", "NO", "O", "SO", "S", "SW", "W", "NW"],
  },
};

/** τ → bucket colour (thresholds identical to the ApexCharts snippet). */
function tauColor(t) {
  if (t >= TAU_FREE_MIN) return COLOR_FREE;
  if (t >= TAU_PARTIAL_MIN) return COLOR_PARTIAL;
  return COLOR_SHADED;
}

/**
 * Evidence count n → dot radius (confidence viz). n=0 (or non-finite) → the
 * minimum radius (drawn hollow by the caller); n>0 ramps DOT_R_MIN..DOT_R_FULL,
 * saturating at N_SAT samples. The confidence sizing only kicks in when the
 * sensor supplies a parallel sample_n array; otherwise callers pass the fixed
 * DOT_R_FULL and never call this.
 */
function dotRadius(n) {
  const v = Number(n);
  if (!Number.isFinite(v) || v <= 0) return DOT_R_MIN;
  const frac = Math.min(1, v / N_SAT);
  return DOT_R_MIN + (DOT_R_FULL - DOT_R_MIN) * frac;
}

/** Local ISO timestamp → "HH:MM" (best-effort; tolerant of odd input). */
function hhmm(iso) {
  if (typeof iso !== "string") return "";
  const t = iso.indexOf("T");
  return t >= 0 ? iso.slice(t + 1, t + 6) : iso.slice(0, 5);
}

function isArray(x) {
  return Array.isArray(x);
}

function selectedModuleId(entity) {
  return entity?.attributes?.module_id ?? entity?.state;
}

function moduleLabel(entity, id) {
  return entity?.attributes?.module_labels?.[id] ?? (selectedModuleId(entity) === id ? entity?.state : id);
}

class BalconyShadeProfileCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rendered = false;
    // Active τ view for the group/single toggle: "group" = pooled (what the
    // forecast applies, the default) or "single" = this module's own channel.
    // Only meaningful when the sensor exposes a non-empty individual τ array.
    this._view = "group";
    // Last render inputs, so the toggle can force a re-render without a hass push.
    this._renderArgs = null;
    // Last-seen state objects (HA state objects are immutable, so identity
    // comparison detects a real change and gates re-render).
    this._lastSensor = undefined;
    this._confirmedProfile = null;
    this._lastSelect = undefined;
    this._lastDate = undefined;
    this._selection = {};
    this._selectionScope = null;
    // Card-LOCAL comparison date (SPEC §18.3): a second sun path overlaid from the
    // read-only get_shade_profile service, kept entirely in the card (it never
    // touches the shared date entity). `_compareDate` is the ISO string in the
    // input; `_compareData` the fetched profile dict; `_compareModule` the module
    // it was fetched for (re-fetched when the primary module changes); the flags
    // gate an in-flight fetch and surface a load error inline.
    this._compareDate = "";
    this._compareData = null;
    this._compareModule = null;
    this._compareError = false;
    this._compareLoading = false;
    this._compareSeq = 0;
    // Live "now" sun-position marker: the last plot's hover ctx (so a timer can
    // re-place the marker without a full re-render), a ~minute refresh interval
    // id (only while connected), and whether the pointer is currently over the
    // plot (the timer must not fight an active hover).
    this._lastCtx = null;
    this._nowTimer = null;
    this._hovering = false;
    // Entity-registry discovery state (i18n-proof unique_id match): the fetched
    // registry list plus the per-connection in-flight request guard.
    this._registryList = null;
    this._registryRequest = null;
    this._registryConnection = null;
  }

  // Refresh the live "now" marker roughly once a minute while the card is on
  // screen (the forecast sensor won't push a re-render for a fixed date, so the
  // marker would otherwise freeze at render time and never clear at sunset). No
  // work happens unless there is a plotted sun path; the interval is torn down
  // when the element leaves the DOM, so there is no leak.
  connectedCallback() {
    if (this._hass) this.hass = this._hass;
    observePlotWidth(this, () => this._rerender());
    this._stopNowTimer();
    this._nowTimer = setInterval(() => this._refreshNow(), 60000);
  }

  disconnectedCallback() {
    stopRegistry(this);
    stopPlotWidth(this);
    this._resetSelections();
    this._resetCompare();
    this._rendered = false;
    this._confirmedProfile = null;
    this._renderArgs = this._lastCtx = this._readoutEl = null;
    this.shadowRoot.textContent = "";
    this._stopNowTimer();
  }

  _stopNowTimer() {
    if (this._nowTimer) {
      clearInterval(this._nowTimer);
      this._nowTimer = null;
    }
  }

  // --- Lovelace card API --------------------------------------------------

  setConfig(config) {
    // All keys optional; auto-discovery fills the rest at render time.
    this._config = { ...config };
    this._resetSelections();
    this._resetCompare();
    this._confirmedProfile = null;
    this._rendered = false; // force a rebuild on the next hass push
    this._lastSensor = this._lastSelect = this._lastDate = undefined;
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

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (!this._config) return;
    // Start connection-scoped registry discovery; failed attempts may retry.
    this._ensureRegistry(hass);
    const ids = this._resolveIds(hass);
    const profile = hass.states[ids.sensor];
    const sel = hass.states[ids.module_select];
    const d = hass.states[ids.date_entity];
    const scope = [connectionKey(hass), hass.user?.id, ids.entry_id, ids.sensor, ids.module_select, ids.date_entity];
    const switched = this._selectionScope?.some((part, i) => part !== scope[i]);
    if ((this._lastSelect && !sel) || (this._lastDate && !d)) this._resetSelections();
    if (switched || (this._lastSensor && !profile)) {
      this._resetSelections();
      this._confirmedProfile = null;
      this._resetCompare();
    }
    this._selectionScope = scope;
    // HA can publish the profile and select/date states in separate pushes.
    // Wait for agreement before replacing a profile already on screen.
    const scopeMatches = (field, selected) => !selected || !profile?.attributes?.[field]
      || ["unknown", "unavailable"].includes(selected) || selected === profile.attributes[field];
    if (!profile || profile.state === "unavailable"
        || (scopeMatches(A_MODULE, selectedModuleId(sel)) && scopeMatches(A_DATE, d?.state))) {
      this._confirmedProfile = profile;
    }
    const s = this._confirmedProfile || profile;
    const selectionChanged = this._confirmSelections(s, sel, d);

    // The sensor exposes no map generation. A changed confirmed profile is
    // evidence that the comparison may use an obsolete learned correction.
    if (this._compareDate && !sameCardState(this._lastSensor, s)) {
      this._compareSeq += 1;
      this._compareModule = this._compareData = null;
      this._compareLoading = this._compareError = false;
    }
    const changed = !this._rendered || switched || selectionChanged || previous?.language !== hass.language
      || !sameCardState(this._lastSensor, s) || !sameCardState(this._lastSelect, sel)
      || !sameCardState(this._lastDate, d);
    this._lastSensor = s;
    this._lastSelect = sel;
    this._lastDate = d;
    if (!changed) return;
    this._render(hass, ids, s, sel, d);
    this._rendered = true;
  }

  _resetSelections() {
    for (const selection of Object.values(this._selection)) clearTimeout(selection.timer);
    this._selection = {};
    this._selectionScope = null;
  }

  _confirmSelections(s, sel, d) {
    let changed = false;
    for (const [field, selected] of [["module", selectedModuleId(sel)], ["date", d?.state]]) {
      const selection = this._selection[field];
      if (!selection?.pending || selection.sentValue !== selection.value || selected !== selection.id
          || s?.attributes?.[field] !== selection.id) continue;
      selection.pending = false;
      if (!selection.sending) clearTimeout(selection.timer);
      changed = true;
    }
    return changed;
  }

  _requestSelection(field, value, confirmed, id = value) {
    const selection = this._selection[field] ||= {};
    if (!value || (!selection.pending && !selection.sending && value === confirmed)) return;
    if (!selection.sending) clearTimeout(selection.timer);
    selection.pending = true;
    selection.value = value;
    selection.id = id;
    selection.error = null;
    this._sendSelection(field, selection);
    this._rerender();
  }

  _sendSelection(field, selection) {
    if (selection.sending || !selection.pending) return;
    const [entity, domain, service, key] = SELECTION_FIELDS[field];
    const hass = this._hass;
    const { [entity]: entityId } = this._renderArgs.ids;
    const value = selection.value;
    const request = {};
    selection.sending = request;
    selection.sentValue = value;
    const current = () => this._selection[field] === selection && selection.sending === request;
    const finish = (error) => {
      if (!current()) return;
      if (selection.pending && selection.value !== value) {
        clearTimeout(selection.timer);
        selection.sending = null;
        this._sendSelection(field, selection);
      } else if (!error && this._renderArgs
          && this._confirmSelections(this._renderArgs.s, this._renderArgs.sel, this._renderArgs.d)) {
        clearTimeout(selection.timer);
        selection.sending = null;
        this._rerender();
      } else if (error || !selection.pending) {
        clearTimeout(selection.timer);
        selection.sending = null;
        if (selection.pending) {
          selection.pending = false;
          selection.error = error;
          this._rerender();
        }
      } else {
        selection.sending = null;
      }
    };
    selection.timer = setTimeout(() => {
      if (current()) {
        finish("selectionTimeout");
      } else if (this._selection[field] === selection && selection.pending && selection.value === value) {
        selection.pending = false;
        selection.error = "selectionTimeout";
        this._rerender();
      }
    }, SELECTION_TIMEOUT_MS);
    try {
      Promise.resolve(hass.callService(domain, service, { entity_id: entityId, [key]: value }))
        .then(() => finish(null), () => finish("selectionError"));
    } catch (_error) {
      finish("selectionError");
    }
  }

  _selectionStatus(field, t, control) {
    const selection = this._selection[field];
    const text = selection?.pending ? t.selecting.replace("{value}", selection.value)
      : t[selection?.error] || t.shared;
    return cardStatus(control, text, selection?.error);
  }

  // --- helpers ------------------------------------------------------------

  _t() {
    const lang = ((this._hass && this._hass.language) || "en")
      .slice(0, 2)
      .toLowerCase();
    return I18N[lang] || I18N.en;
  }

  _resolveIds(hass) {
    return resolveEntities(this._config, this._registryList, hass, ENTITY_DEFINITIONS, LEGACY_INSTALLER_TITLE);
  }

  _ensureRegistry(hass) {
    return ensureRegistry(this, hass);
  }

  // --- rendering ----------------------------------------------------------

  /** Re-render from the last inputs (used by the group/single toggle). */
  _rerender() {
    const a = this._renderArgs;
    if (a) this._render(a.hass, a.ids, a.s, a.sel, a.d);
  }

  _render(hass, ids, s, sel, d) {
    return preserveUiState(this.shadowRoot, () => this._renderContent(hass, ids, s, sel, d));
  }

  _renderContent(hass, ids, s, sel, d) {
    // Remember the inputs so the toggle can force a re-render without a hass push.
    this._renderArgs = { hass, ids, s, sel, d };
    const t = this._t();
    const root = this.shadowRoot;
    root.textContent = "";
    // The prior plot's SVG is now detached; drop the stale ctx so the "now"
    // timer no-ops until _plot installs the new one (or leaves it null when
    // there is no sun path to annotate). Also clear the hover flag: the fresh
    // overlay has no active pointer yet, and a re-render mid-hover would
    // otherwise leave it stuck true and freeze the timer.
    this._lastCtx = null;
    this._hovering = false;
    root.appendChild(this._style());

    const card = document.createElement("ha-card");
    const name = moduleLabel(sel, s?.attributes?.[A_MODULE]);
    const identity = [name, s?.attributes?.[A_DATE]].filter(Boolean).join(" · ");
    card.setAttribute("header", identity ? `${this._config.title || t.title} · ${identity}` : this._config.title || t.title);
    root.appendChild(card);

    const body = document.createElement("div");
    body.className = "content";
    card.appendChild(body);

    // Core entity missing → setup hint, nothing else to draw.
    if (!s) {
      body.appendChild(this._message(ids.ambiguous ? t.chooseSite : t.noEntities));
      return;
    }

    this._maybeRefetchCompare(hass, s);
    const series = this._profileView(s.attributes, t);
    series.moduleLabel = name;
    const comparison = this._comparisonView(s, series);
    body.appendChild(this._controls(s, sel, d, t, series));
    // Legend line (── primary  - - compare) — only when a comparison is loaded
    // for the module now on screen.
    const legend = this._legend(series, comparison, t);
    if (legend) body.appendChild(legend);
    // Inline comparison-load error; the card keeps working regardless.
    const compareScope = this._activeCompare(s) && !comparison;
    if (this._compareError || this._compareLoading || compareScope) {
      const errLine = document.createElement("div");
      errLine.className = this._compareError ? "note compare-error" : "note";
      errLine.setAttribute("role", "status");
      errLine.textContent = this._compareError ? t.compareError : compareScope ? t.compareScope : t.compareLoading;
      body.appendChild(errLine);
    }
    // Fixed-height hover status line (idle hint when not hovering); lives in the
    // header area so the crosshair readout never shifts the layout. Kept on
    // `this` so the plot's hover handler can update it without a re-render.
    this._readoutEl = this._statusLine(t);
    body.appendChild(this._readoutEl);
    body.appendChild(this._plot(s, t, series, comparison));
    body.appendChild(this._table(t, series, comparison));
  }

  // --- comparison date (card-local overlay) -------------------------------

  /** The current comparison profile IF valid for the module now on screen. */
  _activeCompare(s) {
    const cmp = this._compareData;
    if (!cmp || !s) return null;
    const attrs = s.attributes || {};
    // Only overlay a comparison fetched for the module currently plotted (a
    // stale-module response is dropped; a re-fetch is already in flight).
    if (cmp[A_MODULE] && attrs[A_MODULE] && cmp[A_MODULE] !== attrs[A_MODULE]) {
      return null;
    }
    return isArray(cmp[A_AZIMUTH]) && cmp[A_AZIMUTH].length > 0 ? cmp : null;
  }

  /** Module currently plotted by the primary sensor (drives the compare fetch). */
  _currentModule(s) {
    return (s && s.attributes && s.attributes[A_MODULE]) || null;
  }

  _profileView(attrs = {}, t, single = this._view === "single") {
    const individual = attrs[A_TRANSMITTANCE_INDIVIDUAL];
    const grouped = Array.isArray(individual) && individual.length > 0
      && individual.length === attrs[A_AZIMUTH]?.length;
    const own = single && grouped;
    return {
      ...attrs, grouped, own,
      viewSuffix: grouped ? `(${own ? t.viewSingle : t.viewGroup})` : "",
      transmittance: own ? individual : attrs[A_TRANSMITTANCE],
      sample_n: own ? attrs[A_SAMPLE_N_INDIVIDUAL] : attrs[A_SAMPLE_N],
      shade_horizon: own ? attrs[A_SHADE_HORIZON_INDIVIDUAL] : attrs[A_SHADE_HORIZON],
      shaded_fraction: own ? attrs.shaded_fraction_individual : attrs.shaded_fraction,
    };
  }

  _comparisonView(s, series) {
    const comparison = this._activeCompare(s);
    if (!comparison) return null;
    const view = this._profileView(comparison, this._t(), series.own);
    return view.own === series.own ? view : null;
  }

  _legend(attrs, cmp, t) {
    if (!cmp) return null;
    const wrap = document.createElement("div");
    wrap.className = "legend";
    const mk = (dashed, dateStr) => {
      const item = document.createElement("span");
      item.className = "legend-item";
      const line = document.createElement("span");
      line.className = "legend-line";
      if (dashed) line.style.borderTopStyle = "dashed";
      line.setAttribute("aria-hidden", "true");
      const txt = document.createElement("span");
      txt.textContent = " " + (dateStr || "—");
      item.appendChild(line);
      item.appendChild(txt);
      return item;
    };
    const suffix = attrs.viewSuffix ? ` ${attrs.viewSuffix}` : "";
    wrap.appendChild(mk(false, `${attrs.moduleLabel || t.module} · ${attrs[A_DATE] || "—"}${suffix}`));
    wrap.appendChild(mk(true, cmp[A_DATE] || this._compareDate));
    return wrap;
  }

  /** Date-input change: empty clears; a value fetches for the current module. */
  _onCompareChange(hass, s, value) {
    if (!value) {
      this._clearCompare();
      return;
    }
    this._compareDate = value;
    this._compareError = false;
    this._compareData = null;
    this._compareModule = null;
    this._loadCompare(hass, this._currentModule(s));
    this._rerender();
  }

  _resetCompare() {
    this._compareSeq += 1;
    this._compareDate = "";
    this._compareData = null;
    this._compareModule = null;
    this._compareError = false;
    this._compareLoading = false;
  }

  /** The × button: drop the comparison entirely and re-render. */
  _clearCompare() {
    this._resetCompare();
    this._rerender();
  }

  /** (Re)fetch the comparison when it is set but stale for the shown module. */
  _maybeRefetchCompare(hass, s) {
    if (!this._compareDate) return;
    const module = this._currentModule(s);
    if (!module || (this._compareLoading && this._compareModule === module)) return;
    // Fresh data for this exact module → nothing to do.
    if (this._compareData && this._compareModule === module) return;
    // Don't hammer a module/date pair that just failed.
    if (this._compareError && this._compareModule === module) return;
    this._loadCompare(hass, module);
  }

  /** Fetch the comparison profile via the service, then re-render the overlay. */
  async _loadCompare(hass, module) {
    if (!hass || !module || !this._compareDate) return;
    this._compareLoading = true;
    this._compareError = false;
    this._compareData = null;
    this._compareModule = module;
    const iso = this._compareDate;
    const seq = ++this._compareSeq;
    try {
      const profile = await this._fetchCompare(hass, module, iso);
      if (seq !== this._compareSeq || iso !== this._compareDate) return; // date changed mid-flight
      this._compareData = profile?.[A_MODULE] === module && profile?.[A_DATE] === iso ? profile : null;
      this._compareModule = module;
      this._compareError = !this._compareData;
    } catch (_e) {
      if (seq !== this._compareSeq || iso !== this._compareDate) return;
      this._compareData = null;
      this._compareModule = module;
      this._compareError = true;
    } finally {
      if (seq === this._compareSeq) this._compareLoading = false;
    }
    if (this.isConnected) this._rerender();
  }

  /** Call the read-only get_shade_profile service and return the profile dict. */
  async _fetchCompare(hass, module, iso) {
    // The frontend `callService` wrapper's return-response argument order has
    // churned across HA releases, so use the stable low-level websocket
    // `call_service` command with `return_response: true`.
    const serviceData = { date: iso };
    if (module) serviceData.module = module;
    const profile = await callEntryService(this, hass, "get_shade_profile", serviceData);
    return profile && typeof profile === "object" ? profile : null;
  }

  /** Fixed-height status readout, starting on the idle hint. */
  _statusLine(t) {
    const div = document.createElement("div");
    div.className = "readout idle";
    div.setAttribute("role", "status");
    div.textContent = t.hoverIdle;
    return div;
  }

  _style() {
    const style = document.createElement("style");
    style.textContent = `
      ${cardControlsCss}
      .content { padding: 0 16px 16px; }
      .controls {
        display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
        padding: 4px 0 12px;
      }
      .field { display: flex; flex-direction: column; gap: 2px; max-width: 100%; min-width: 0; }
      .field label {
        font-size: 0.75rem; color: var(--secondary-text-color);
      }
      .controls select, .controls input[type="date"] {
        min-width: 0; max-width: 100%; box-sizing: border-box;
        font: inherit; color: var(--primary-text-color);
        background: var(--card-background-color, #fff);
        border: 1px solid var(--divider-color, #e0e0e0);
        border-radius: 6px; padding: 6px 8px; min-height: 44px;
      }
      .compare-row { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 6px; }
      .compare-clear {
        font: inherit; line-height: 1; cursor: pointer;
        color: var(--primary-text-color);
        background: var(--card-background-color, #fff);
        border: 1px solid var(--divider-color, #e0e0e0);
        border-radius: 6px; min-height: 44px; min-width: 44px; padding: 4px 10px;
      }
      .legend {
        display: flex; flex-wrap: wrap; gap: 16px; padding: 0 0 8px;
        color: var(--secondary-text-color); font-size: 0.875rem;
      }
      .legend-item { display: inline-flex; align-items: center; gap: 6px; min-width: 0; }
      .legend-line {
        flex: 0 0 24px; border-top: 2px solid ${COLOR_SUN};
      }
      .compare-error { color: var(--error-color, #c0392b); }
      .toggle {
        display: inline-flex; border: 1px solid var(--divider-color, #e0e0e0);
        border-radius: 6px; overflow: hidden; min-height: 44px;
      }
      .toggle-btn {
        font: inherit; color: var(--primary-text-color); cursor: pointer;
        background: var(--card-background-color, #fff); border: 0;
        padding: 6px 12px;
      }
      .toggle-btn + .toggle-btn { border-left: 1px solid var(--divider-color, #e0e0e0); }
      .badge {
        margin-left: auto; padding: 6px 12px; border-radius: 16px;
        background: var(--secondary-background-color, var(--card-background-color, Canvas));
        color: var(--primary-text-color); font-weight: 600; line-height: 1.4; max-width: 100%; box-sizing: border-box;
      }
      .plot { width: 100%; height: auto; display: block; }
      .readout {
        min-height: 1.4em; line-height: 1.4em;
        padding: 0 0 8px; color: var(--primary-text-color);
        font-size: 0.9rem; font-variant-numeric: tabular-nums;
        /* Wrap instead of ellipsis-clipping: the readout now carries the full
           live/hover line (time · az · shading · elevation · shade-edge, plus
           optional n / view / compare tags), which overflows one line on a
           narrow card. Wrapping keeps every value visible; the block grows a
           line rather than truncating. */
        overflow-wrap: anywhere;
      }
      .readout.idle { color: var(--secondary-text-color); font-style: italic; }
      /* Live "current sun position" readout — tinted to match the on-chart
         now-marker (both in the theme accent) so the passive live state reads
         distinctly from a hover readout. */
      .readout.now { color: var(--primary-color); }
      .msg {
        padding: 24px 8px; text-align: center;
        color: var(--secondary-text-color);
      }
      .note {
        margin-top: 8px; text-align: center;
        color: var(--secondary-text-color); font-size: 0.85rem;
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

  _controls(s, sel, d, t, series) {
    const wrap = document.createElement("div");
    wrap.className = "controls";

    // Module <select> from the select entity's options (current = its state).
    if (isArray(sel?.attributes?.options)) {
      const field = document.createElement("div");
      field.className = "field";
      const label = document.createElement("label");
      label.textContent = t.module;
      const select = document.createElement("select");
      const confirmed = series.moduleLabel ?? sel.state;
      const options = sel.attributes.options.includes(confirmed)
        ? sel.attributes.options : [confirmed, ...sel.attributes.options];
      for (const opt of options) {
        const o = document.createElement("option");
        o.value = opt;
        o.textContent = opt;
        if (opt === confirmed) o.selected = true;
        select.appendChild(o);
      }
      select.value = confirmed;
      select.addEventListener("change", (ev) => {
        const requested = ev.target.value;
        ev.target.value = confirmed;
        const id = Object.entries(sel.attributes.module_labels || {})
          .find(([, label]) => label === requested)?.[0] ?? requested;
        this._requestSelection("module", requested, confirmed, id);
      });
      labelControl(label, select, "shade-module");
      field.appendChild(label);
      field.appendChild(select);
      field.appendChild(this._selectionStatus("module", t, select));
      wrap.appendChild(field);
    }

    // Date <input type="date"> bound to the date entity's state.
    if (d) {
      const field = document.createElement("div");
      field.className = "field";
      const label = document.createElement("label");
      label.textContent = t.date;
      const input = document.createElement("input");
      input.type = "date";
      const date = series[A_DATE] ?? d.state;
      const confirmed = /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : "";
      input.value = confirmed;
      input.addEventListener("change", (ev) => {
        const requested = ev.target.value;
        ev.target.value = confirmed;
        this._requestSelection("date", requested, confirmed);
      });
      labelControl(label, input, "shade-date");
      field.appendChild(label);
      field.appendChild(input);
      field.appendChild(this._selectionStatus("date", t, input));
      wrap.appendChild(field);
    }

    // Card-LOCAL comparison date (SPEC §18.3): overlays a SECOND date's sun path
    // via the read-only get_shade_profile service. Empty by default; the × button
    // clears it. It NEVER writes the shared date entity — it stays inside the card.
    {
      const field = document.createElement("div");
      field.className = "field";
      const label = document.createElement("label");
      label.textContent = t.compare;
      const row = document.createElement("div");
      row.className = "compare-row";
      const input = document.createElement("input");
      input.type = "date";
      input.className = "compare-input";
      input.value = /^\d{4}-\d{2}-\d{2}$/.test(this._compareDate)
        ? this._compareDate
        : "";
      input.addEventListener("change", (ev) => {
        this._onCompareChange(this._hass, s, ev.target.value);
      });
      const clear = document.createElement("button");
      clear.type = "button";
      clear.className = "compare-clear";
      clear.textContent = "×";
      clear.title = t.clearCompare;
      clear.setAttribute("aria-label", t.clearCompare);
      clear.addEventListener("click", () => this._clearCompare());
      labelControl(label, input, "shade-compare");
      row.appendChild(input);
      row.appendChild(clear);
      field.appendChild(label);
      field.appendChild(row);
      field.appendChild(cardStatus(input, t.local));
      wrap.appendChild(field);
    }

    // Group/Single τ view toggle — only when the sensor exposes a non-empty
    // individual (own-channel) τ array, i.e. this module is grouped (SPEC §9.2).
    if (series.grouped) {
      const field = document.createElement("div");
      field.className = "field";
      const label = document.createElement("label");
      label.textContent = t.view;
      const group = document.createElement("div");
      group.className = "toggle";
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", t.view);
      for (const [key, text] of [
        ["group", t.viewGroup],
        ["single", t.viewSingle],
      ]) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.id = `shade-view-${key}`;
        btn.textContent = text;
        btn.className = "toggle-btn" + (this._view === key ? " active" : "");
        pressed(btn, this._view === key);
        btn.addEventListener("click", () => {
          if (this._view === key) return;
          this._view = key;
          this._rerender();
        });
        group.appendChild(btn);
      }
      field.appendChild(label);
      field.appendChild(group);
      wrap.appendChild(field);
    }

    // Shaded-fraction badge from the sensor state.
    const badge = document.createElement("div");
    badge.className = "badge";
    const fraction = series.shaded_fraction;
    const individualThreshold = Number.isFinite(series.tau_threshold) ? series.tau_threshold : TAU_PARTIAL_MIN;
    const val = Number.isFinite(fraction) ? fraction * 100
      : series.own ? series.transmittance.filter((tau) => tau < individualThreshold).length * 100 / series.transmittance.length
      : Number.parseFloat(s.state);
    badge.textContent = Number.isFinite(val)
      ? `${Math.round(val)}% ${t.shaded}`
      : "—";
    wrap.appendChild(badge);

    return wrap;
  }

  _table(t, primary, comparison) {
    const headings = (profile) => {
      const date = profile[A_DATE] || "—";
      return [t.time, "Az", t.hoverElevation, t.hoverShading, "n"]
        .map((label) => `${label} · ${date}${profile.viewSuffix ? ` ${profile.viewSuffix}` : ""}`);
    };
    const number = (value, units) => Number.isFinite(value) ? `${value.toFixed(1)}${units}` : "—";
    const cells = (profile, i) => {
      const tau = profile[A_TRANSMITTANCE]?.[i];
      return [profile[A_TIME]?.[i] ?? "—", number(profile[A_AZIMUTH]?.[i], "°"),
        number(profile[A_SUN_ELEVATION]?.[i], "°"),
        this._attenuation(t, tau, true), profile[A_SAMPLE_N]?.[i] ?? "—"];
    };
    const count = Math.max(primary[A_TIME]?.length || 0, comparison?.[A_TIME]?.length || 0);
    // Each date keeps its own time column and sample order.
    return dataTable(t.table, [...headings(primary), ...(comparison ? headings(comparison) : [])], () =>
      Array.from({ length: count }, (_, i) => [...cells(primary, i), ...(comparison ? cells(comparison, i) : [])]));
  }

  _plot(s, t, a = this._profileView(s.attributes, t), cmp = this._comparisonView(s, a)) {
    const sunAz = a[A_AZIMUTH];
    const sunEl = a[A_SUN_ELEVATION];
    const activeTau = a[A_TRANSMITTANCE];
    const sampleN = a[A_SAMPLE_N];
    const time = a[A_TIME];
    const horAz = a[A_HORIZON_AZIMUTH];
    const shadeH = a[A_SHADE_HORIZON];
    const staticH = a[A_STATIC_HORIZON];
    const viewSuffix = a.viewSuffix;

    // Sun-path samples require the four arrays to be present, non-empty and of
    // equal length; a mismatch is treated as "no samples" (axes + horizons may
    // still render). Horizon lines render on whatever grid is available.
    const nSun =
      isArray(sunAz) &&
      isArray(sunEl) &&
      isArray(activeTau) &&
      isArray(time) &&
      sunAz.length > 0 &&
      sunAz.length === sunEl.length &&
      sunAz.length === activeTau.length &&
      sunAz.length === time.length
        ? sunAz.length
        : 0;

    const nHor =
      isArray(horAz) && (isArray(shadeH) || isArray(staticH))
        ? Math.min(
            horAz.length,
            isArray(shadeH) ? shadeH.length : Infinity,
            isArray(staticH) ? staticH.length : Infinity,
          )
        : 0;

    // Card-local comparison overlay: a SECOND date's sun path, fetched via the
    // get_shade_profile service and kept in the card. Drawn only when loaded for
    // the module now on screen; its shade horizon is intentionally NOT drawn.
    const cAz = cmp ? cmp[A_AZIMUTH] : null;
    const cEl = cmp ? cmp[A_SUN_ELEVATION] : null;
    const cTau = cmp ? cmp[A_TRANSMITTANCE] : null;
    const cN = cmp ? cmp[A_SAMPLE_N] : null;
    const cDate = cmp ? cmp[A_DATE] || this._compareDate : null;
    const nCmp =
      cmp &&
      isArray(cAz) &&
      isArray(cEl) &&
      isArray(cTau) &&
      cAz.length > 0 &&
      cAz.length === cEl.length &&
      cAz.length === cTau.length
        ? cAz.length
        : 0;
    const hasCmpN = isArray(cN) && cN.length === nCmp && nCmp > 0;

    if (!nSun && !nHor && !nCmp) {
      return this._message(t.noSamples);
    }

    // Confidence viz drives the dot sizing only when the sensor supplies a
    // parallel sample_n array (SPEC §9.2); otherwise dots stay the fixed size.
    const hasSampleN = isArray(sampleN) && sampleN.length === nSun && nSun > 0;

    // --- domains ---------------------------------------------------------
    const azValues = [];
    for (let i = 0; i < nSun; i++) azValues.push(sunAz[i]);
    for (let i = 0; i < nHor; i++) azValues.push(horAz[i]);
    // Union the comparison path's azimuths so its curve fits the same axis.
    for (let i = 0; i < nCmp; i++) azValues.push(cAz[i]);
    let xMin = Math.min(...azValues);
    let xMax = Math.max(...azValues);
    // Year-stable x-axis: union the site's whole-year daylight azimuth span
    // (both solstices, from the sensor) with this date's data span, so the axis
    // does NOT rescale season to season and curves stay comparable across dates.
    // The union is defensive — the year sweep is coarser than the per-date
    // sampling, so a sample must never be able to fall outside the axis. When the
    // attributes are absent or degenerate (max <= min), fall back to the plain
    // per-date span.
    const axisMin = Number(a[A_AXIS_AZ_MIN]);
    const axisMax = Number(a[A_AXIS_AZ_MAX]);
    if (Number.isFinite(axisMin) && Number.isFinite(axisMax) && axisMax > axisMin) {
      xMin = Math.min(xMin, axisMin);
      xMax = Math.max(xMax, axisMax);
    }
    if (xMin === xMax) {
      xMin -= 1;
      xMax += 1;
    }
    const xPad = Math.max(2, (xMax - xMin) * 0.03);
    xMin -= xPad;
    xMax += xPad;

    const elValues = [0];
    for (let i = 0; i < nSun; i++) elValues.push(sunEl[i]);
    for (let i = 0; i < nHor; i++) {
      if (isArray(shadeH)) elValues.push(shadeH[i]);
      if (isArray(staticH)) elValues.push(staticH[i]);
    }
    // The comparison date (e.g. a summer day vs. a winter primary) can reach
    // higher elevations; union it so both paths stay fully on-screen.
    for (let i = 0; i < nCmp; i++) elValues.push(cEl[i]);
    const yMax = Math.max(...elValues) + 5;

    // --- layout ----------------------------------------------------------
    const W = plotWidth(this, 700);
    const H = Math.max(220, Math.min(380, Math.round(W * 0.55)));
    const m = { top: 12, right: 14, bottom: 40, left: 44 };
    const plotW = W - m.left - m.right;
    const plotH = H - m.top - m.bottom;
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const X = (az) =>
      m.left + ((az - xMin) / (xMax - xMin)) * plotW;
    const Y = (el) =>
      m.top + (1 - clamp(el, 0, yMax) / yMax) * plotH;

    const el = svg("svg", {
      class: "plot",
      viewBox: `0 0 ${W} ${H}`,
      preserveAspectRatio: "xMidYMid meet",
      role: "img",
    });

    describeChart(el, `${t.chartDescription} ${a.moduleLabel || a[A_MODULE] || ""} ${a[A_DATE] || ""} ${viewSuffix}`);

    // Grid + axes.
    el.appendChild(this._axes(X, Y, xMin, xMax, yMax, m, plotW, plotH, t));

    // (1) learned shade horizon — filled polygon down to y=0.
    if (nHor && isArray(shadeH)) {
      const pts = [`${X(horAz[0])},${Y(0)}`];
      for (let i = 0; i < nHor; i++) pts.push(`${X(horAz[i])},${Y(shadeH[i])}`);
      pts.push(`${X(horAz[nHor - 1])},${Y(0)}`);
      el.appendChild(
        svg("polygon", {
          points: pts.join(" "),
          fill: COLOR_SHADE_FILL,
          "fill-opacity": "0.15",
          stroke: "none",
        }),
      );
    }

    // (2) static config horizon — thin dashed line.
    if (nHor && isArray(staticH)) {
      const pts = [];
      for (let i = 0; i < nHor; i++) pts.push(`${X(horAz[i])},${Y(staticH[i])}`);
      el.appendChild(
        svg("polyline", {
          points: pts.join(" "),
          fill: "none",
          stroke: COLOR_STATIC_HORIZON,
          "stroke-width": "1.5",
          "stroke-dasharray": "4 3",
        }),
      );
    }

    // (3) sun path — polyline.
    if (nSun) {
      const pts = [];
      for (let i = 0; i < nSun; i++) pts.push(`${X(sunAz[i])},${Y(sunEl[i])}`);
      el.appendChild(
        svg("polyline", {
          points: pts.join(" "),
          fill: "none",
          stroke: COLOR_SUN,
          "stroke-width": "2",
          "stroke-linejoin": "round",
        }),
      );

      // (4) one dot per sample, coloured by the ACTIVE view's τ, SIZED by the
      // active view's evidence n, with a native hover tooltip. n=0
      // (static prior only) → a small HOLLOW ring stroked in the τ colour; n>0 →
      // a filled dot whose radius ramps with evidence to N_SAT. No sample_n array
      // → the fixed full-size filled dot (graceful fallback).
      for (let i = 0; i < nSun; i++) {
        const color = tauColor(activeTau[i]);
        const n = hasSampleN ? Number(sampleN[i]) || 0 : null;
        const filled = hasSampleN ? n > 0 : !a.own;
        const dot = svg("circle", {
          cx: X(sunAz[i]),
          cy: Y(sunEl[i]),
          r: hasSampleN ? dotRadius(n) : a.own ? DOT_R_MIN : DOT_R_FULL,
          fill: filled ? color : "transparent",
          stroke: filled ? null : color,
          "stroke-width": filled ? null : "1.2",
        });
        const title = svg("title");
        const nTxt = hasSampleN ? ` · n=${n}` : "";
        title.textContent = `${hhmm(time[i])} · el ${Number(sunEl[i]).toFixed(
          1,
        )}° · τ ${Number(activeTau[i]).toFixed(2)}${nTxt}`;
        dot.appendChild(title);
        el.appendChild(dot);
      }

      // (5) hover crosshair + status readout. A transparent overlay over the
      // plot area captures pointer moves; a dedicated group holds the crosshair
      // line + highlight ring, rebuilt per hover (never a full card re-render).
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

      // Context the single move handler reads; rebuilt each render so a hass
      // push simply swaps it (the old SVG + its listeners are discarded when the
      // shadow DOM is cleared on the next _render).
      const ctx = {
        svgEl: el,
        crosshair,
        readout: this._readoutEl,
        t,
        sunAz,
        sunEl,
        tau: activeTau,
        sampleN: hasSampleN ? sampleN : null,
        viewSuffix,
        time,
        date: a[A_DATE],
        n: nSun,
        // Horizon (obstruction) profile, for the hover readout's shade-edge:
        // at the hovered azimuth, the elevation below which the beam is blocked.
        horAz: nHor ? horAz : null,
        shadeH: nHor && isArray(shadeH) ? shadeH : null,
        staticH: nHor && isArray(staticH) ? staticH : null,
        nHor,
        // Comparison overlay (nearest-in-azimuth readout), null when unloaded.
        cmpAz: nCmp ? cAz : null,
        cmpTau: nCmp ? cTau : null,
        cmpDate: nCmp ? cDate : null,
        nCmp,
        X,
        Y,
        xMin,
        xMax,
        m,
        plotW,
        plotH,
        W,
      };

      // (5b) live "now" marker + readout are installed AFTER the comparison
      // overlay (see the post-(6) block) so the marker paints on top. Keep the
      // ctx so the minute timer can re-place the marker as real time passes: the
      // forecast sensor is time-of-day-invariant for a fixed date and pushes no
      // mid-day re-render, so without the timer the marker would freeze at the
      // render time and never clear at sunset.
      this._lastCtx = ctx;

      inspectChart(el, overlay, ctx.n, (event) => this._hoverMove(event, ctx),
        (index) => this._showSample(ctx, index), () => this._hoverLeave(ctx));

    }

    // (6) card-local comparison overlay: a DASHED sun path
    // + HOLLOW τ-coloured rings for the comparison date. Its shade
    // horizon is intentionally NOT drawn (keeps the plot readable); confidence
    // sizing applies but the rings are ALWAYS hollow. Decorative only —
    // pointer-events off so it never steals the primary crosshair's hover.
    if (nCmp) {
      const pts = [];
      for (let i = 0; i < nCmp; i++) pts.push(`${X(cAz[i])},${Y(cEl[i])}`);
      el.appendChild(
        svg("polyline", {
          points: pts.join(" "),
          fill: "none",
          stroke: COLOR_SUN,
          "stroke-width": "2",
          "stroke-linejoin": "round",
          "stroke-dasharray": "5 4",
          "pointer-events": "none",
        }),
      );
      for (let i = 0; i < nCmp; i++) {
        el.appendChild(
          svg("circle", {
            cx: X(cAz[i]),
            cy: Y(cEl[i]),
            r: hasCmpN ? dotRadius(cN[i]) : cmp.own ? DOT_R_MIN : DOT_R_FULL,
            fill: "none",
            stroke: tauColor(cTau[i]),
            "stroke-width": "1.2",
            "pointer-events": "none",
          }),
        );
      }
    }

    // (6b) install the live "now" marker LAST — after the comparison overlay —
    // so it paints on top; the timer and _hoverLeave re-append it the same way,
    // keeping the z-order stable. this._lastCtx is set (=ctx) only when a sun
    // path was drawn; it is null on the no-samples path below.
    if (this._lastCtx) this._applyNowState(this._lastCtx);

    // No sun-path samples but horizons drawn → annotate.
    if (!nSun) {
      const box = document.createElement("div");
      box.appendChild(el);
      const note = document.createElement("div");
      note.className = "note";
      note.textContent = t.noSamples;
      box.appendChild(note);
      return box;
    }
    return el;
  }

  // --- live "now" marker --------------------------------------------------

  /**
   * (Re)place the live "now" sun-position marker + readout on ``ctx`` from the
   * CURRENT time: remove any prior marker, and if the sun is up on the plotted
   * (today's) path, draw an accent halo + guide at the current sample and set
   * the tinted live readout; otherwise clear it and fall back to the idle hint.
   * Idempotent and driven off ctx alone, so both the initial render and the
   * minute timer call it. Callers must not invoke it mid-hover (it writes the
   * readout unconditionally); _refreshNow guards on ``_hovering``.
   */
  _applyNowState(ctx) {
    if (ctx.nowMarker && ctx.nowMarker.parentNode) {
      ctx.nowMarker.parentNode.removeChild(ctx.nowMarker);
    }
    ctx.nowMarker = null;
    ctx.nowText = null;
    const nowIdx = this._currentSunIndex(ctx.date, ctx.time, ctx.n);
    if (nowIdx >= 0) {
      const nx = ctx.X(ctx.sunAz[nowIdx]);
      const ny = ctx.Y(ctx.sunEl[nowIdx]);
      const g = svg("g", { class: "now-marker", "pointer-events": "none" });
      // Faint SOLID guide down the plot — distinct from the dashed hover line.
      g.appendChild(
        svg("line", {
          x1: nx,
          y1: ctx.m.top,
          x2: nx,
          y2: ctx.m.top + ctx.plotH,
          stroke: "var(--primary-color)",
          "stroke-width": "1.5",
          opacity: "0.45",
        }),
      );
      // Accent halo ring + filled centre at the live sun position.
      g.appendChild(
        svg("circle", {
          cx: nx,
          cy: ny,
          r: "8",
          fill: "none",
          stroke: "var(--primary-color)",
          "stroke-width": "2",
        }),
      );
      g.appendChild(
        svg("circle", { cx: nx, cy: ny, r: "3.5", fill: "var(--primary-color)" }),
      );
      ctx.svgEl.appendChild(g);
      ctx.nowMarker = g;
      ctx.nowText = `${ctx.t.now} · ${this._hoverText(ctx, nowIdx)}`;
    }
    // Reflect the resting state in the readout (the caller guarantees we are not
    // mid-hover): the live readout when the sun is up, else the idle hint.
    if (ctx.nowText) {
      ctx.readout.classList.remove("idle");
      ctx.readout.classList.add("now");
      ctx.readout.textContent = ctx.nowText;
    } else {
      ctx.readout.classList.add("idle");
      ctx.readout.classList.remove("now");
      ctx.readout.textContent = ctx.t.hoverIdle;
    }
  }

  /**
   * Minute-timer tick: re-place the live "now" marker on the current plot. No-op
   * when there is no plotted sun path, when the pointer is hovering (the
   * crosshair owns the readout), or when the stored ctx's SVG has been detached
   * by a re-render (the next render installs a fresh ctx).
   */
  _refreshNow() {
    const ctx = this._lastCtx;
    if (!ctx || this._hovering) return;
    if (!ctx.svgEl || !ctx.svgEl.isConnected) return;
    this._applyNowState(ctx);
  }

  // --- hover crosshair ----------------------------------------------------

  /**
   * Index of the sun-path sample nearest the CURRENT time — the live sun
   * position — or -1 when it should not be shown: the plotted date is not
   * today, or "now" is outside the daylight sweep (before the first / after the
   * last sample, i.e. the sun is down). Sample times are "HH:MM" in the site's
   * local timezone (shadeprofile emits ``local_dt``); "today"/"now" are resolved
   * in that SAME timezone via ``Intl`` (from ``hass.config.time_zone``), so a
   * browser in a different timezone than the HA server still lines up. Any
   * parsing failure yields -1 (the card falls back to the idle hint).
   */
  _currentSunIndex(dateStr, time, n) {
    if (!n || !isArray(time)) return -1;
    if (typeof dateStr !== "string") return -1;
    let ymd;
    let nowMin;
    try {
      const tz =
        this._hass && this._hass.config && this._hass.config.time_zone;
      const opts = {
        hour12: false,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      };
      if (tz) opts.timeZone = tz;
      const parts = new Intl.DateTimeFormat("en-GB", opts).formatToParts(
        new Date(),
      );
      const get = (type) => {
        const p = parts.find((x) => x.type === type);
        return p ? p.value : "";
      };
      ymd = `${get("year")}-${get("month")}-${get("day")}`;
      // Intl can emit "24" for midnight with hour12:false; normalise to "00".
      const hh = get("hour") === "24" ? "00" : get("hour");
      nowMin = Number(hh) * 60 + Number(get("minute"));
    } catch (e) {
      return -1;
    }
    if (ymd !== dateStr) return -1; // only annotate TODAY's path
    if (!Number.isFinite(nowMin)) return -1;
    const toMin = (s) => {
      if (typeof s !== "string") return NaN;
      const c = s.indexOf(":");
      if (c < 0) return NaN;
      return Number(s.slice(0, c)) * 60 + Number(s.slice(c + 1, c + 3));
    };
    const firstMin = toMin(time[0]);
    const lastMin = toMin(time[n - 1]);
    if (!Number.isFinite(firstMin) || !Number.isFinite(lastMin)) return -1;
    if (nowMin < firstMin || nowMin > lastMin) return -1; // sun is down
    let best = -1;
    let bestD = Infinity;
    for (let i = 0; i < n; i++) {
      const mnt = toMin(time[i]);
      if (!Number.isFinite(mnt)) continue;
      const d = Math.abs(mnt - nowMin);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    return best;
  }

  /** Pointer move over the plot → snap to the nearest sample, draw crosshair. */
  _hoverMove(ev, ctx) {
    const rect = ctx.svgEl.getBoundingClientRect();
    if (!rect.width) return;
    const clientX =
      ev.touches && ev.touches.length ? ev.touches[0].clientX : ev.clientX;
    if (typeof clientX !== "number") return;
    // Map the pointer's client-x into the fixed viewBox, then invert the
    // x-scale to an azimuth (the viewBox aspect is fixed, so no letterboxing).
    const vbx = ((clientX - rect.left) / rect.width) * ctx.W;
    const az =
      ctx.xMin + ((vbx - ctx.m.left) / ctx.plotW) * (ctx.xMax - ctx.xMin);
    // Nearest sun-path sample by azimuth (arrays ~150 long → a linear scan).
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < ctx.n; i++) {
      const dd = Math.abs(ctx.sunAz[i] - az);
      if (dd < bestD) {
        bestD = dd;
        best = i;
      }
    }
    this._showSample(ctx, best);
    return best;
  }

  _showSample(ctx, index) {
    // Active hover takes over: hide the live now-marker and its readout tint,
    // and flag hovering so the minute timer does not fight the crosshair.
    this._hovering = true;
    if (ctx.nowMarker) ctx.nowMarker.style.display = "none";
    this._drawCrosshair(ctx, index);
    ctx.readout.classList.remove("idle");
    ctx.readout.classList.remove("now");
    ctx.readout.textContent = this._hoverText(ctx, index);
  }

  /**
   * Pointer left the plot → drop the crosshair group and restore the resting
   * readout: the live "now" position (marker + tinted readout) when we have one,
   * else the idle hint.
   */
  _hoverLeave(ctx) {
    this._hovering = false;
    const g = ctx.crosshair;
    while (g.firstChild) g.removeChild(g.firstChild);
    // Recompute the resting state from the CURRENT time rather than restoring
    // the values cached at hover-start: a long hover can outlast the sample the
    // marker sat on, so rebuild a fresh marker + readout (and correctly fall
    // back to the idle hint if the sun has since set). Writing the readout here
    // is safe because hovering has just ended.
    this._applyNowState(ctx);
  }

  /** (Re)build the crosshair group for the snapped sample index ``i``. */
  _drawCrosshair(ctx, i) {
    const g = ctx.crosshair;
    while (g.firstChild) g.removeChild(g.firstChild);
    const x = ctx.X(ctx.sunAz[i]);
    const y = ctx.Y(ctx.sunEl[i]);
    // (a) vertical crosshair line across the whole plot height.
    g.appendChild(
      svg("line", {
        x1: x,
        y1: ctx.m.top,
        x2: x,
        y2: ctx.m.top + ctx.plotH,
        stroke: "var(--secondary-text-color)",
        "stroke-width": "1",
        opacity: "0.6",
        "stroke-dasharray": "4 3",
      }),
    );
    // (b) highlight ring around the snapped sample's dot.
    g.appendChild(
      svg("circle", {
        cx: x,
        cy: y,
        r: "6",
        fill: "none",
        stroke: "var(--primary-text-color)",
        "stroke-width": "2",
      }),
    );
  }

  /**
   * Linear-interpolated horizon elevation at azimuth ``az`` from the parallel
   * ``xs`` (azimuth) / ``ys`` (elevation) arrays — the shading-edge angle, i.e.
   * the elevation below which the obstruction blocks the beam. Assumes ``xs``
   * ascending (the sensor emits sorted horizon rows). Returns null when no
   * usable grid is present. Clamps to the endpoints outside the covered range.
   */
  _horizonEdgeAt(xs, ys, az) {
    if (!isArray(xs) || !isArray(ys) || xs.length < 1) return null;
    if (xs.length === 1) return Number(ys[0]);
    if (az <= Number(xs[0])) return Number(ys[0]);
    if (az >= Number(xs[xs.length - 1])) return Number(ys[xs.length - 1]);
    for (let k = 0; k < xs.length - 1; k++) {
      const a0 = Number(xs[k]);
      const a1 = Number(xs[k + 1]);
      if (a0 <= az && az <= a1) {
        const e0 = Number(ys[k]);
        const e1 = Number(ys[k + 1]);
        return a1 === a0 ? e0 : e0 + (e1 - e0) * ((az - a0) / (a1 - a0));
      }
    }
    return null;
  }

  _attenuation(t, tau, compact = false) {
    if (!Number.isFinite(tau)) return "—";
    if (tau > 1) return `${t.correction} +${Math.round((tau - 1) * 100)} % (τ ${tau})`;
    const percent = Math.round((1 - tau) * 100);
    return compact ? `${percent}%` : `${percent} % (τ ${tau.toFixed(2)})`;
  }

  /** Status readout string for the snapped sample (localized compass + τ). */
  _hoverText(ctx, i) {
    const t = ctx.t;
    const az = Number(ctx.sunAz[i]);
    const el = Number(ctx.sunEl[i]);
    const tau = Number(ctx.tau[i]);
    const sector = ((Math.round(az / 45) % 8) + 8) % 8;
    const compass = (t.compass && t.compass[sector]) || "";
    const label = tau > 1 ? "" : t.hoverShading + " ";
    // Confidence: the active view's evidence n behind this sample (SPEC §9.2).
    const nTag = ctx.sampleN ? ` · n=${Number(ctx.sampleN[i]) || 0}` : "";
    // Group/single view tag, only when a distinct individual view exists.
    const suffix = ctx.viewSuffix ? ` · ${ctx.viewSuffix}` : "";
    // Comparison: the comparison sample NEAREST in azimuth, when a compare date
    // is loaded — "· vs <date>: <shading>% (τ x.xx)".
    let cmpTag = "";
    if (ctx.nCmp && ctx.cmpAz) {
      let cb = 0;
      let cbD = Infinity;
      for (let k = 0; k < ctx.nCmp; k++) {
        const dd = Math.abs(Number(ctx.cmpAz[k]) - az);
        if (dd < cbD) {
          cbD = dd;
          cb = k;
        }
      }
      const ctau = Number(ctx.cmpTau[cb]);
      cmpTag = ` · ${t.hoverVs} ${ctx.cmpDate}: ${this._attenuation(t, ctau)}`;
    }
    // Shade-edge: the obstruction elevation at this azimuth (learned horizon,
    // falling back to the static configured one) — the angle below which the
    // beam is blocked. Appended as "· Schattenkante Y°" when a horizon grid is
    // present, so the operator reads OFF the chart at what elevation the shadow
    // would strike for the hovered sun azimuth.
    let edgeTag = "";
    if (ctx.horAz) {
      let edge = this._horizonEdgeAt(ctx.horAz, ctx.shadeH, az);
      if (edge == null || !isFinite(edge)) {
        edge = this._horizonEdgeAt(ctx.horAz, ctx.staticH, az);
      }
      if (edge != null && isFinite(edge)) {
        edgeTag = ` · ${t.hoverEdge} ${Math.round(edge)}°`;
      }
    }
    return (
      `${ctx.time[i]} · ${Math.round(az)}° ${compass} · ` +
      `${label}${this._attenuation(t, tau)} · ` +
      `${t.hoverElevation} ${Math.round(el)}°${edgeTag}${nTag}${suffix}${cmpTag}`
    );
  }

  _axes(X, Y, xMin, xMax, yMax, m, plotW, plotH, t) {
    const elevationTicks = Array.from({ length: Math.floor(yMax / 15) + 1 }, (_, i) => i * 15);
    const group = plotAxes(m, plotW, plotH, elevationTicks, Y, (degrees) => `${degrees}°`);
    const compass = { 0: t.compass[0], 90: t.compass[2], 180: t.compass[4], 270: t.compass[6], 360: t.compass[0] };
    const step = [15, 30, 45, 90, 180].find((candidate) =>
      candidate * plotW / (xMax - xMin) >= 38) || 360;
    const startX = Math.ceil(xMin / step) * step;
    const endX = Math.floor(xMax / step) * step;
    const ticks = startX <= endX ? [] : [Math.round((xMin + xMax) / 2)];
    for (let deg = startX; deg <= endX; deg += step) ticks.push(deg);
    const bottom = m.top + plotH;
    for (const deg of ticks) {
      const x = X(deg);
      group.appendChild(svg("line", { x1: x, y1: m.top, x2: x, y2: bottom, stroke: GRID_COLOR }));
      axisLabel(group, x, bottom + 14, `${deg}°`);
      if (compass[deg]) axisLabel(group, x, bottom + 30, compass[deg], "middle", "700");
    }
    return group;
  }

}

if (!customElements.get(CARD_TAG)) {
  customElements.define("balcony-shade-profile-card", BalconyShadeProfileCard);
}

// Advertise the card to the Lovelace "Add card" picker.
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Balcony Shade Profile",
    description:
      "Sun path vs. learned shading for a chosen module and date (Balcony Solar Forecast).",
    preview: true,
    documentationURL:
      "https://github.com/danielr0815/balcony-solar-forecast/blob/main/docs/DASHBOARD.md",
  });
}

// One load banner (no version string — the resource URL carries the version).
console.info(
  "%c Balcony Shade Profile Card ",
  "color:#fff;background:#f1c40f;font-weight:700;border-radius:4px;padding:2px 6px",
);
