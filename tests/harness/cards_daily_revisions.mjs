/** REQ-UI-0033. Use the actual card, native disclosure and websocket boundary. */
import assert from "node:assert/strict";
import test from "node:test";
import { installDOM, settle } from "./card_dom.mjs";

const classes = installDOM();
await import("../../custom_components/balcony_solar_forecast/frontend/power_history_card.js");
const Power = classes.get("balcony-power-history-card");
const NativeDate = Date;
let now = "2026-10-25T18:00:00Z";
globalThis.Date = class extends NativeDate {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return NativeDate.parse(now); }
};
const day = "2026-10-25";
const data = [
  ["night", "2026-10-24T23:15:00Z", 2, 2.5, null, null, "unknown"],
  ["revision", "2026-10-25T00:15:00Z", 2.123, 2.623, 0.123, 0.123, "weather"],
  ["revision", "2026-10-25T01:15:00Z", 2.1, 2.623, -0.023, 0, "learner"],
  ["revision", "2026-10-25T06:00:00Z", 2.2, 2.7, 0.1, 0.077, "mixed"],
  ["revision", "2026-10-25T13:00:00Z", 2.25, 2.75, 0.05, 0.05, "unknown"],
].map(([kind, issued_at, energy_today_kwh_ac, energy_today_kwh, delta_ac_kwh, delta_dc_kwh, reason]) =>
  ({ kind, issued_at, energy_today_kwh_ac, energy_today_kwh, delta_ac_kwh, delta_dc_kwh, reason }));
const answer = rows => ({ response: { result: { available: true, date: day, daily_revisions: rows } } });
const disclosure = card => card.shadowRoot.getElementById("daily-revisions");

async function createCard(language = "de") {
  const card = new Power();
  card.clientWidth = 250;
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
  const control = { requests: [], scope: "complete", reply: () => answer(data) };
  const hass = {
    language, connection: {}, user: { id: "reader" }, config: { time_zone: "Europe/Berlin" },
    states: { "sensor.total": { state: "100" }, "sensor.forecast": { state: "2.75",
      attributes: { wh_period: { "2026-10-25T11:00:00Z": 50 } } } },
    callWS: async message => {
      if (message.type === "config/entity_registry/list") return [];
      if (message.type === "call_service") {
        assert.equal(message.service, "get_issued_forecast");
        if (!message.service_data.include_history) return { response: { result: { available: false } } };
        control.requests.push(message.service_data);
        return control.reply();
      }
      assert.equal(message.type, "balcony_solar_forecast/measurement_history");
      if (control.scope === "denied") throw { code: "unauthorized" };
      return { sources: ["panel"], source_names: ["M1"], site_comparable: control.scope === "complete",
        statistics: { panel: [{ start: Date.parse("2026-10-25T11:00:00Z"), mean: 100 }] } };
    },
  };
  card.hass = hass;
  await settle();
  return { card, control, hass };
}

async function expand(card) {
  const node = disclosure(card);
  const summary = node.querySelector("summary");
  summary.focus();
  // A native summary's keyboard activation toggles its parent in the browser.
  node.open = true;
  node.dispatch("toggle");
  await settle();
}

test("daily revisions load on demand, preserve keyboard focus and disambiguate both autumn hours", async () => {
  const { card, control, hass } = await createCard();
  assert.equal(control.requests.length, 0);
  assert.match(disclosure(card).textContent, /Änderungen der Tagesprognose/);
  const line = card._dayForecast;
  await expand(card);
  assert.deepEqual(control.requests, [{ entry_id: "site", date: day, include_history: true }]);
  assert.equal(card._dayForecast, line);
  const node = disclosure(card);
  assert.equal(node.open, true);
  assert.equal(card.shadowRoot.activeElement, node.querySelector("summary"));
  assert.match(node.textContent, /Änderung seit der Nachtprognose.*AC \+0,250 kWh.*DC \+0,250 kWh/);
  const entries = node.querySelectorAll("li").map(el => el.textContent);
  assert.equal(entries.length, 5);
  assert.match(entries[0], /01:15 GMT\+2 · Nachtprognose.*AC 2,000 kWh.*DC 2,500 kWh/);
  assert.match(entries[1], /02:15 GMT\+2 · Wetterdaten geändert.*AC 2,123 kWh \(\+0,123\)/);
  assert.match(entries[2], /02:15 GMT\+1 · Lernstand geändert.*AC 2,100 kWh \(-0,023\).*DC 2,623 kWh \(0,000\)/);
  assert.match(entries[3], /Wetterdaten und Lernstand geändert/);
  assert.match(entries[4], /Grund unbekannt/);
  card.hass = { ...hass, language: "en" };
  assert.match(disclosure(card).textContent, /Daily forecast changes.*Weather data changed.*Learner state changed.*Reason unknown/s);
  assert.equal(control.requests.length, 1, "language and plot redraws reuse the same authorized answer");
  assert.equal(card.shadowRoot.activeElement, disclosure(card).querySelector("summary"));
  assert.equal(node.querySelector("table"), null, "narrow cards use wrapping value pairs");
  control.reply = () => answer([{ ...data[0], kind: "initial" }]);
  await card._fetch();
  await settle();
  assert.match(disclosure(card).textContent, /No further changes.*First available forecast/);
  assert.doesNotMatch(disclosure(card).textContent, /nightly/i);
  card.disconnectedCallback();
});

test("incomplete or corrupt archives and lookup errors do not invent a comparison", async () => {
  const { card, control } = await createCard("en");
  control.reply = () => answer(undefined);
  await expand(card);
  assert.match(disclosure(card).textContent, /No daily forecast history/);
  for (const change of [{ energy_today_kwh: false }, { delta_dc_kwh: 9 }, { issued_at: "2026-10-25T23:00:00Z" }]) {
    control.reply = () => answer([data[0], { ...data[1], ...change }]);
    await card._fetch();
    await settle();
    assert.match(disclosure(card).textContent, /could not be verified/);
    assert.equal(disclosure(card).querySelectorAll("li").length, 0);
  }
  control.reply = () => { throw new Error("private diagnostic"); };
  await card._fetch();
  await settle();
  assert.match(disclosure(card).textContent, /Forecast lookup failed/);
  assert.doesNotMatch(card.shadowRoot.textContent, /private diagnostic/);
  card.disconnectedCallback();
});

for (const race of ["denied", "partial", "week", "midnight"]) {
  test(`late history response cannot restore daily values after ${race}`, async () => {
    const { card, control } = await createCard();
    let release;
    control.reply = () => new Promise(resolve => { release = resolve; });
    await expand(card);
    assert.match(disclosure(card).textContent, /werden geladen/);
    if (race === "week") card._setView("week");
    else if (race === "midnight") now = "2026-10-25T23:00:01Z";
    else {
      control.scope = race;
      await card._fetch();
    }
    release(answer(data));
    await settle();
    assert.doesNotMatch(card.shadowRoot.textContent, /AC 2,123 kWh|Wetterdaten geändert/);
    if (race === "midnight") {
      assert.equal(card._liveDayKey, "2026-10-26");
      now = "2026-10-25T18:00:00Z";
    } else assert.equal(disclosure(card), null);
    card.disconnectedCallback();
  });
}
