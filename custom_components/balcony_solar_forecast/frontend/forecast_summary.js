/** Lightweight readouts for the generated dashboard. HA filters hass.states
 * per user. Do not fetch these values via server-side markdown templates. */
const dependency = (name) => new URL(`./${name}${new URL(import.meta.url).search}`, import.meta.url);
const { ensureRegistry, resolveEntities, stopRegistry } = await import(dependency("card_data.js"));
const { SiteCalendar, toDate } = await import(dependency("site_calendar.js"));

const fields = {
  projection: [["projection_sensor", "day_projection_ac", /_day_projection_ac$/]],
  score: [["score_sensor", "daily_kwh_mae", /_daily_kwh_mae$/]],
  health: [["ac_sensor", "measured_ac_power", /_measured_ac_power$/],
           ["dc_sensor", "measured_dc_power_total", /_measured_dc_power_total$/]],
};
const projectionReasons = {
  not_configured: ["Es ist kein AC-Leistungssensor eingerichtet.", "No AC power sensor is configured."],
  measurement_bindings: ["Die AC-Messquelle ist mehrfach zugeordnet.", "The AC measurement source is shared."],
  weather_not_fresh: ["Die Wetterdaten sind nicht aktuell.", "Current weather data is unavailable."],
  invalid_time_zone: ["Die Zeitzone ist ungültig.", "The configured time zone is invalid."],
  no_closed_interval: ["Heute ist noch kein Messintervall abgeschlossen.", "No measurement interval has closed today."],
  source_changed: ["Die AC-Messquelle hat sich geändert.", "The AC measurement source changed."],
  no_samples: ["Für heute fehlen verwertbare AC-Messwerte.", "No usable AC measurements have arrived today."],
  internal_gap: ["In der heutigen AC-Messreihe fehlt ein Intervall.", "There is a gap in today's AC measurements."],
  stale_measurements: ["Die jüngste AC-Messung ist zu alt.", "The latest AC measurement is too old."],
  recorder_timeout: ["Die Messdatenbank hat nicht rechtzeitig geantwortet.", "The recorder did not respond in time."],
  recorder_error: ["Die Messdaten konnten nicht gelesen werden.", "The measurements could not be read."],
  projection_error: ["Der Tagesendstand konnte nicht berechnet werden.", "The end-of-day estimate could not be calculated."],
  projection_unavailable: ["Es liegt kein aktueller Tagesendstand vor.", "No current end-of-day estimate is available."],
};
const scoreReasons = {
  disabled: ["Die Bewertung ist ausgeschaltet.", "Forecast evaluation is disabled."],
  missing_issue: ["Es fehlt eine gespeicherte Nachtprognose.", "No saved night forecast is available."],
  missing_issue_time: ["Der Ausgabezeitpunkt fehlt.", "The issue time is missing."],
  invalid_issue_time: ["Der Ausgabezeitpunkt ist ungültig.", "The issue time is invalid."],
  missing_weather_evidence: ["Die Wetterdaten zur Ausgabe fehlen.", "Weather data at issue time is missing."],
  late_issue: ["Die Prognose wurde zu spät ausgegeben.", "The forecast was issued too late."],
  unverified_issue_timing: ["Der Ausgabezeitpunkt ist nicht bestätigt.", "The forecast issue time is unverified."],
  missing_actuals: ["Es fehlen Messdaten.", "Measurements are missing."],
  actuals_read_failed: ["Die Messdaten konnten nicht gelesen werden.", "The measurements could not be read."],
  dead_channel: ["Ein Modul liefert keine Messdaten.", "A module produced no measurements."],
  frozen_channel: ["Ein Modul liefert über Stunden denselben Messwert.", "A module reported a fixed reading for hours."],
  implausible_channel: ["Ein Modul liefert unplausible Messwerte.", "A module produced implausible readings."],
  low_coverage: ["Die Messungen decken zu wenig Tageslicht ab.", "Measurements cover too little of the daylight period."],
  meter_binding_changed: ["Eine Messquelle wurde geändert.", "A measurement source changed."],
  unknown_meter_binding: ["Die frühere Messquelle ist unbekannt.", "The previous measurement source is unknown."],
  invalid_forecast_curve: ["Die Prognosekurve ist ungültig.", "The forecast curve is invalid."],
  missing_forecast_curve: ["Die Prognosekurve fehlt.", "The forecast curve is missing."],
  production_collapse: ["Der gemessene Ertrag ist ungewöhnlich niedrig.", "The measured energy is unusually low."],
  daylight_weather_gap: ["Wetterdaten für Tageslichtstunden fehlen.", "Daylight weather data is missing."],
  incomplete_hourly_evidence: ["Stundenwerte fehlen.", "Hourly values are missing."],
  missing_actual_local_day_edges: ["Messwerte an den Tagesgrenzen fehlen.", "Measurements are missing at the day boundaries."],
  missing_forecast_local_day_energy: ["Die Prognose für den ganzen Tag fehlt.", "The forecast for the full day is missing."],
  invalid_day_energy: ["Der Tagesertrag ist ungültig.", "The daily energy is invalid."],
  outside_window: ["Der Tag liegt außerhalb des Bewertungszeitraums.", "The day falls outside the evaluation window."],
  scoring_error: ["Die Bewertung ist fehlgeschlagen.", "Forecast evaluation failed."],
};

const available = (entity) => entity && !["unknown", "unavailable", ""].includes(entity.state);
const wh = (value) => Number.isFinite(value) ? value + " Wh" : "—";

function describe(display, get, language, zone) {
  const de = language?.startsWith("de");
  const tr = (pair) => pair?.[de ? 0 : 1];
  const absent = [[de ? "Keine aktuellen Daten verfügbar." : "No current data available."]];
  if (display === "projection") {
    const sensor = get("projection_sensor");
    if (!sensor) return absent;
    const a = sensor.attributes;
    if (!available(sensor) || a.date !== new SiteCalendar(zone).key() || !Number.isFinite(Number(sensor.state))) {
      return [[tr(projectionReasons[a.status]) || tr(projectionReasons.projection_unavailable)]];
    }
    const clock = (value) => toDate(value)?.toLocaleTimeString(language, {
      timeZone: zone, hour: "2-digit", minute: "2-digit",
    }) ?? "—";
    return [
      [de ? "Erwartet" : "Expected", sensor.state + " " + (a.unit_of_measurement || "kWh")],
      [de ? "Gemessen" : "Measured", wh(a.measured_wh)],
      [de ? "Geschätzte Lücke" : "Estimated gap", wh(a.estimated_gap_wh)],
      [de ? "Noch erwartet" : "Remaining", wh(a.remaining_wh)],
      [de ? "Messung bis" : "Measured until", clock(a.measured_until)],
      [de ? "Berechnet um" : "Calculated at", clock(a.as_of)],
    ];
  }
  if (display === "score") {
    const a = get("score_sensor")?.attributes;
    if (!a) return absent;
    const rows = [[de ? "Zuletzt bewertet" : "Last scored", a.newest_scored_date || "—"]];
    const check = a.last_checked_day;
    const dc = a.dc_observed_hours;
    if (dc?.expected > 0) {
      rows.push([de ? "Belegte DC-Stunden" : "Verified DC hours", dc.n + " / " + dc.expected]);
      if (dc.mae_wh != null) rows.push([de ? "Mittlerer absoluter Fehler" : "Mean absolute error", wh(dc.mae_wh)]);
      if (Number.isFinite(dc.nrmse_pct) && dc.nrmse_pct >= 0 &&
          Number.isInteger(dc.nrmse_n) && dc.nrmse_n > 0 && dc.nrmse_n <= dc.n) {
        rows.push([`DC nRMSE (${dc.nrmse_n} h)`, dc.nrmse_pct.toLocaleString(language) + " %"]);
      }
    }
    const quality = check?.date && dc?.latest === check.date ? dc.latest_quality : null;
    if (quality === "sleep_consistent") {
      rows.push([de ? "Randlücken passen zur Wechselrichter-Ruhezeit. Prüfe nur Ausfälle während der Produktion."
                    : "Edge gaps match inverter sleep. Check only for outages during production."]);
    } else if (["internal_gap", "low_coverage", "unverified_edges"].includes(quality) ||
               ["incomplete_hourly_evidence", "low_coverage"].includes(check?.reason)) {
      rows.push([de ? "Prüfe mit review_dc_day, welchen Modulen vollständige Stunden im Recorder fehlen."
                    : "Use review_dc_day to see which modules lack complete hours in Recorder."]);
    } else if (["dead_channel", "missing_actuals"].includes(check?.reason)) {
      rows.push([de ? "Prüfe, ob der Recorder für diesen Tag DC-Leistung in W oder kW erfasst hat."
                    : "Check whether Recorder logged DC power in W or kW for this day."]);
    }
    if (check?.date) rows.push([de ? "Letzte Prüfung" : "Last check", check.date]);
    if (check?.reason) rows.push([tr(scoreReasons[check.reason]) || (de ? "Tag nicht gewertet." : "Day not scored.")]);
    return rows;
  }
  const rows = [];
  const dc = get("dc_sensor")?.attributes;
  if (Number.isInteger(dc?.channels_total)) {
    rows.push([de ? "Meldende DC-Module" : "Reporting DC modules", (dc.channels_reporting ?? "—") + " / " + dc.channels_total]);
    if (dc.channels_rejected) rows.push([de ? "Unplausible Messungen" : "Implausible readings", dc.channels_rejected]);
  }
  const ac = get("ac_sensor");
  if (ac) {
    const stamp = toDate(ac.last_updated);
    rows.push([de ? "Letzte AC-Aktualisierung" : "Last AC update", available(ac) && stamp
      ? Math.max(0, Math.floor((Date.now() - stamp.getTime()) / 60000)) + " min" : "—"]);
  }
  return rows.length ? rows : absent;
}

class ForecastSummary extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }
  setConfig(config) {
    if (!Object.hasOwn(fields, config.display)) throw new Error("Missing summary display");
    this._config = { ...config };
    // Hand-configured and older cards still discover both roles by default.
    this._definitions = config.display === "health" && Array.isArray(config.measurement_roles)
      ? fields.health.filter(([role]) => config.measurement_roles.includes(role))
      : fields[config.display];
    this._last = null;
    if (this._hass) this.hass = this._hass;
  }
  getCardSize() {
    return this._config?.display === "score" ? 6 : this._config?.display === "projection" ? 5 : 3;
  }
  connectedCallback() {
    if (this._hass) this.hass = this._hass;
    this._timer ??= setInterval(() => this._render(), 60000);
  }
  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
    stopRegistry(this);
    this._registryList = this._registryRequest = this._hass = this._last = null;
    this.shadowRoot.textContent = "";
  }
  _resolveIds(hass) {
    return resolveEntities(this._config, this._registryList, hass, this._definitions);
  }
  set hass(hass) {
    this._hass = hass;
    if (!this._config || !this.isConnected) return;
    ensureRegistry(this, hass);
    this._render();
  }
  _render() {
    const hass = this._hass;
    if (!hass || !this._config) return;
    const ids = this._resolveIds(hass);
    const rows = describe(this._config.display, key => ids[key] && hass.states[ids[key]],
      hass.language, hass.config?.time_zone);
    const signature = JSON.stringify(rows);
    if (signature === this._last) return;
    this._last = signature;
    const card = document.createElement("ha-card");
    card.header = this._config.title || "";
    const style = document.createElement("style");
    style.textContent = `
      :host{display:block;min-width:0}
      section{padding:0 16px 16px;color:var(--primary-text-color);overflow-wrap:anywhere}
      p{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin:0;padding:6px 0}
      p+p{border-top:1px solid var(--divider-color)}
      strong{font-variant-numeric:tabular-nums}
      p:first-child strong{font-size:1.16em}
    `;
    card.appendChild(style);
    const section = card.appendChild(document.createElement("section"));
    for (const [label, value] of rows) {
      const row = section.appendChild(document.createElement("p"));
      row.appendChild(document.createElement("span")).textContent = label;
      if (value != null) row.appendChild(document.createElement("strong")).textContent = value;
    }
    this.shadowRoot.textContent = "";
    this.shadowRoot.appendChild(card);
  }
}

if (!customElements.get("balcony-forecast-summary-card")) {
  customElements.define("balcony-forecast-summary-card", ForecastSummary);
}
