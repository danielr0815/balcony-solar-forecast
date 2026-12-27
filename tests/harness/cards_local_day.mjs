import assert from "node:assert/strict";
import test from "node:test";
import { installDOM, settle } from "./card_dom.mjs";

const classes = installDOM();
await import("../../custom_components/balcony_solar_forecast/frontend/power_history_card.js");
await import("../../custom_components/balcony_solar_forecast/frontend/shade_profile_card.js");
const NativeDate = Date;
let now = "2026-03-16T12:00:00Z";
globalThis.Date = class extends NativeDate {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return NativeDate.parse(now); }
};

test("§14.1 AC projection preserves the HA display unit", () => {
  const card = new (classes.get("balcony-forecast-summary-card"))();
  card.setConfig({ display: "projection", projection_sensor: "sensor.projected" });
  for (const [state, unit] of [["1500", "Wh"], ["1.5", "kWh"], ["unknown", "Wh"]]) {
    const attributes = { date: "2026-03-16", unit_of_measurement: unit, measured_wh: 500, remaining_wh: 1000 };
    card.hass = { config: { time_zone: "UTC" }, states: { "sensor.projected": { state, attributes } } };
    const text = card.shadowRoot.querySelector("section").textContent;
    if (state === "unknown") assert.doesNotMatch(text, /Wh/);
    else assert.match(text, new RegExp(state + " " + unit + ".*500 Wh.*1000 Wh"));
  }
});

function power(zone, start, count) {
  const card = new (classes.get("balcony-power-history-card"))();
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
  const wh_period = Object.fromEntries(Array.from({ length: count }, (_, i) => {
    const ms = Date.parse(start) + i * 900000;
    return [new Date(ms).toISOString(), ms >= Date.parse("2026-03-16T10:00Z") && ms < Date.parse("2026-03-16T11:00Z") ? 50 : 0];
  }));
  card._hass = { config: { time_zone: zone }, states: {
    "sensor.total": { state: "200" }, "sensor.forecast": { state: "0.2", attributes: { wh_period } },
  }, callWS: async msg => msg.type.endsWith("/measurement_history")
    ? { site_comparable: true, sources: ["panel"], statistics: {} }
    : { response: { result: { available: true, hourly_wh: { "2026-03-16T10:00Z": 200 } } } } };
  return card;
}

for (const [zone, start, label] of [
  ["Asia/Kolkata", "2026-03-15T18:30Z", "15:30"],
  ["Asia/Kathmandu", "2026-03-15T18:15Z", "15:45"],
]) test("§18.4 identical UTC hours in " + zone, async () => {
  const card = power(zone, start, 96);
  const rows = { panel: [{ start: Date.parse("2026-03-16T10:00Z"), mean: 200 },
    { start: Date.parse("2026-03-16T18:00Z"), mean: 100 }] };
  card._ingestDay(rows, ["panel"]);
  card._recomputeForecast(card._hass.states["sensor.forecast"]);
  const i = card._dayBars.panel.indexOf(200);
  assert.equal(card._dayForecast[i], 200);
  assert.ok(card._calendar().hourLabel(card._dayHours()[i]).startsWith(label));
  await card._fetchIssued(card._hass, "2026-03-16", card._fetchSeq);
  assert.equal(card._dayForecast[i], 200);
  const days = Array.from({ length: 7 }, (_, j) => card._dayAt(j - 6));
  card._ingestWeek(rows, ["panel"], days);
  assert.equal(card._weekBars.panel[6], 200, "exclude hour crossing midnight");
  await card._fetchWeekForecast(card._hass, days, card._fetchSeq);
  assert.equal(card._weekForecast[6], null, "no full-day comparison against cropped bars");
});

test("§18.4 week refresh before the midnight sensor push", async () => {
  const card = power("Europe/Berlin", "2026-03-15T23:00Z", 96);
  card._view = "week";
  await card._fetch();
  assert.equal(card._weekForecast[6], 200);
  now = "2026-03-16T23:01Z";
  await card._fetch();
  assert.equal(card._weekForecast[6], null);
});

test("§18.4 DST day coverage requires every quarter, including zero", () => {
  for (const [zone, instant, start, count, hours] of [
    ["Europe/Berlin", "2026-03-29T10:00Z", "2026-03-28T23:00Z", 92, 23],
    ["Europe/Berlin", "2026-10-25T10:00Z", "2026-10-24T22:00Z", 100, 25],
    ["Australia/Lord_Howe", "2026-04-05T10:00Z", "2026-04-04T13:00Z", 98, 24],
  ]) {
    now = instant;
    const card = power(zone, start, count);
    assert.equal(card._dayHours().length, hours);
    assert.equal(card._liveForecastTotal(card._hass), 0);
    delete card._hass.states["sensor.forecast"].attributes.wh_period[new Date(start).toISOString()];
    assert.equal(card._liveForecastTotal(card._hass), null);
  }
});

function shade(correction = 1.05) {
  const card = new (classes.get("balcony-shade-profile-card"))();
  card.setConfig({ entry_id: "site", sensor: "sensor.shade" });
  const profile = { module: "A", date: "2026-03-16", time: ["08:00", "09:00", "10:00", "11:00"],
    azimuth: [90, 110, 130, 150], sun_elevation: [10, 20, 30, 40], sample_n: [30, 30, 30, 30],
    transmittance: [0, .5, 1, correction], transmittance_individual: [correction, 1, .5, 0] };
  const requests = [];
  const update = attributes => {
    card.hass = { connection, language: "de", states: { "sensor.shade": { state: "25", attributes } },
      callWS: async msg => msg.type === "config/entity_registry/list" ? [] :
        new Promise(resolve => requests.push(data => resolve({ response: { result: { ...data, date: msg.service_data.date } } }))) };
  };
  const connection = {};
  update(profile);
  card._onCompareChange(card._hass, card._lastSensor, "2026-04-04");
  return { card, requests, profile, update };
}

test("§18.3 stale comparison cannot replace a newer learning state", async () => {
  const { card, profile, update, requests } = shade();
  requests[0](profile);
  await settle();
  update({ ...profile, sample_n: [31, 31, 31, 31] });
  assert.equal(card._compareData, null);
  const prior = { ...profile, sample_n: [0, 0, 0, 0], transmittance: [1, 1, 1, 1] };
  update(prior);
  assert.equal(requests.length, 3);
  requests[2](prior);
  await settle();
  requests[1](profile);
  await settle();
  assert.deepEqual(card._compareData.sample_n, prior.sample_n);
});

test("§18.3 model correction in primary, individual and comparison readouts", async () => {
  for (const [tau, percent] of [[1.05, 5], [1.2, 20]]) {
    const expected = `Modellkorrektur +${percent} % (τ ${tau})`;
    const { card, profile, requests } = shade(tau);
    requests[0](profile);
    await settle();
    for (const view of ["group", "single"]) {
      card._view = view;
      card._rerender();
      const table = card.shadowRoot.querySelector("details");
      table.open = true;
      table.populateRows();
      assert.equal(table.textContent.split(expected).length - 1, 2);
      for (const value of ["100%", "50%", "0%"]) assert.ok(table.textContent.includes(value));
      const svg = card.shadowRoot.querySelector("svg");
      for (let i = 0; i < 3; i++) svg.dispatch("keydown", { key: view === "group" ? "ArrowRight" : "ArrowLeft" });
      assert.equal(card._readoutEl.textContent.split(expected).length - 1, 2);
    }
  }
});

test("§15.2 DC score distinguishes sleep, missing data and measured zero", () => {
  const card = new (classes.get("balcony-forecast-summary-card"))();
  card.setConfig({ display: "score", score_sensor: "sensor.score" });
  const date = "2026-03-15";
  function display(language, quality, values = {}, checked = date) {
    const attributes = {
      last_checked_day: { date: checked, reason: "incomplete_hourly_evidence" },
      dc_observed_hours: { latest: date, latest_quality: quality, n: 7, expected: 9, ...values },
    };
    card.hass = { language, config: { time_zone: "UTC" }, states: { "sensor.score": { state: "unknown", attributes } } };
    return card.shadowRoot.querySelector("section").textContent;
  }
  const sleep = display("de", "sleep_consistent", { nrmse_pct: 0, nrmse_n: 7 });
  assert.match(sleep, /nRMSE.*7 h.*0 %/);
  assert.match(sleep, /Ruhezeit/);
  assert.doesNotMatch(sleep, /Recorder/);
  assert.match(display("en", "sleep_consistent"), /inverter sleep/);
  assert.match(display("de", "internal_gap"), /Recorder/);
  assert.match(display("en", "unverified_edges"), /Recorder/);
  assert.doesNotMatch(display("en", "sleep_consistent", {}, "2026-03-16"), /inverter sleep/);
  for (const bad of [null, true, -1, Infinity, "0"]) {
    assert.doesNotMatch(display("en", "internal_gap", { nrmse_pct: bad, nrmse_n: 6 }), /nRMSE/);
  }
  assert.doesNotMatch(display("en", "internal_gap", { nrmse_pct: 2, nrmse_n: 0 }), /nRMSE/);
});
