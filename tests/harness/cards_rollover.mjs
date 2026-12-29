import assert from "node:assert/strict";
import test from "node:test";
import { installDOM, settle } from "./card_dom.mjs";

const classes = installDOM();
await import("../../custom_components/balcony_solar_forecast/frontend/power_history_card.js");
const NativeDate = Date;
let now;
globalThis.Date = class extends NativeDate {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return NativeDate.parse(now); }
};

for (const view of ["day", "week"]) for (const race of ["history", "issued", "render"]) {
  test(`§18.4 ${view} rollover while waiting for ${race}`, async () => {
    now = "2026-03-16T23:59:58Z";
    const card = new (classes.get("balcony-power-history-card"))();
    card.setConfig({ entry_id: "site", total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
    card._view = view;
    card._forecastMode = "issued";
    let release, blocked = false;
    const slot = Date.parse("2026-03-16T12:00Z");
    const calls = [];
    card._hass = { config: { time_zone: "UTC" }, states: { "sensor.total": { state: "150" } },
      callWS: async msg => {
        const history = msg.type.endsWith("/measurement_history");
        if (history) calls.push(msg.end_time);
        if (!blocked && (race === (history ? "history" : "issued") || (race === "render" && calls.length === 2))) {
          blocked = true;
          await new Promise(resolve => { release = resolve; });
        }
        if (history) return { site_comparable: true, sources: ["panel"],
          statistics: { panel: [{ start: slot, mean: 150 }] },
          hourly_energy: { panel: [{ start: slot, wh: 150, samples: 12 }] } };
        return { response: { result: { available: true, daily_wh: Number(msg.service_data.date.slice(-2)),
          daily_coverage: "complete", hourly_wh: { "2026-03-16T12:00Z": 160 } } } };
      } };
    const pending = card._fetch();
    await settle();
    now = "2026-03-17T00:00:02Z";
    if (race === "render") {
      if (view === "week") {
        // A previously closed table must keep the original column dates.
        const table = card.shadowRoot.getElementById("chart-data");
        table.open = true;
        table.populateRows();
        assert.match(table.textContent, /2026-03-16150 Wh/);
        assert.doesNotMatch(table.textContent, /2026-03-17150 Wh/);
      }
      card._render();
      await settle();
      assert.equal(card._weekBars.panel?.[6] ?? null, null);
      assert.equal(card._dayBars.panel?.[12] ?? null, null);
      assert.equal(card._weekForecast, null);
      assert.equal(card._dayForecast, null);
    }
    release();
    await pending;
    await settle();
    assert.equal(card._liveDayKey, "2026-03-17");
    assert.equal(calls.length, 2);
    if (view === "week") {
      assert.equal(card._weekBars.panel[5], 150);
      assert.equal(card._weekBars.panel[6], null);
      assert.deepEqual(card._weekForecast.slice(-2), [16, null]);
    } else {
      assert.equal(card._dayBars.panel[12], null);
      assert.equal(card._dayForecast[12], null);
    }
  });
}

for (const roles of [["dc_sensor"], ["ac_sensor"], ["dc_sensor", "ac_sensor"], undefined]) {
  test(`§18.2 removed measurement bindings stay removed after registry rename: ${roles}`, async () => {
    const card = new (classes.get("balcony-forecast-summary-card"))();
    card.setConfig({ display: "health", entry_id: "demo", measurement_roles: roles });
    let notify, prefix = "first";
    const hass = { connection: { subscribeEvents: async cb => { notify = cb; return () => {}; } },
      states: {}, callWS: async () => ["measured_ac_power", "measured_dc_power_total"].map((key, i) => ({
        entity_id: `sensor.${prefix}_${i}`, unique_id: "demo_" + key, config_entry_id: "demo", platform: "balcony_solar_forecast",
      })) };
    for (const name of ["first", "renamed"]) {
      prefix = name;
      hass.states = {
        [`sensor.${prefix}_0`]: { state: "unavailable", attributes: {} },
        [`sensor.${prefix}_1`]: { state: "120", attributes: { channels_reporting: 2, channels_total: 3 } },
      };
      if (notify) notify();
      card.hass = hass;
      await settle();
      const ids = card._resolveIds(hass);
      const text = card.shadowRoot.querySelector("section").textContent;
      const ac = !roles || roles.includes("ac_sensor"), dc = !roles || roles.includes("dc_sensor");
      assert.equal(ids.ac_sensor, ac ? `sensor.${prefix}_0` : undefined);
      assert.equal(ids.dc_sensor, dc ? `sensor.${prefix}_1` : undefined);
      assert.equal(text.includes("Last AC update"), ac);
      assert.equal(text.includes("Reporting DC modules"), dc);
    }
    card.disconnectedCallback();
  });
}

for (const view of ["day", "week"]) test(`§18.4 denial at midnight clears ${view} bindings immediately`, async () => {
  now = "2026-03-16T23:59:58Z";
  const card = new (classes.get("balcony-power-history-card"))();
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total" });
  card._view = view;
  let calls = 0, release;
  card._hass = { config: { time_zone: "UTC" }, states: { "sensor.total": { state: "150" } },
    callWS: async msg => {
      if (!msg.type.endsWith("/measurement_history")) return { response: { result: { available: false } } };
      calls++;
      if (calls === 2) {
        now = "2026-03-17T00:00:02Z";
        throw { code: "unauthorized" };
      }
      if (calls === 3) await new Promise(resolve => { release = resolve; });
      return { site_comparable: true, sources: ["sensor.private_panel"], source_names: ["PrivatePanel"],
        statistics: { "sensor.private_panel": [{ start: Date.parse(now.slice(0, 10) + "T00:00Z"), mean: 150 }] } };
    } };
  await card._fetch();
  assert.match(card.shadowRoot.textContent, /PrivatePanel/);
  const retry = card._fetch();
  await settle();
  assert.doesNotMatch(card.shadowRoot.textContent, /PrivatePanel|private_panel/);
  assert.match(card.shadowRoot.textContent, /Measurement history access is unavailable/);
  assert.deepEqual(card._modules, []);
  assert.equal(card.shadowRoot.getElementById("chart-data"), null);
  const next = release ? retry : card._fetch();
  await settle();
  release();
  await Promise.all([retry, next]);
  assert.match(card.shadowRoot.textContent, /PrivatePanel/);
});

for (const view of ["day", "week"]) for (const change of ["midnight", "navigate", "toggle", "refresh"]) {
  for (const first of ["denial", "approval"]) {
    test(`§18.4 ${view} clears old scope on ${change} with ${first} first`, async () => {
      now = "2026-03-16T23:59:58Z";
      const card = new (classes.get("balcony-power-history-card"))();
      card.setConfig({ entry_id: "site", total_sensor: "sensor.total" });
      card._view = view;
      const reply = name => ({ site_comparable: true, sources: ["sensor." + name], source_names: [name],
        statistics: { ["sensor." + name]: [{ start: Date.parse("2026-03-16T12:00Z"), mean: 150 }] } });
      let calls = 0, deny, approve;
      card._hass = { config: { time_zone: "UTC" }, states: { "sensor.total": { state: "150" } },
        callWS: async msg => {
          if (!msg.type.endsWith("/measurement_history")) return { response: { result: { available: false } } };
          if (++calls === 1) return reply("PrivatePanel");
          if (calls === 2) return new Promise((_, reject) => { deny = reject; });
          return new Promise(resolve => { approve = resolve; });
        } };
      await card._fetch();
      assert.match(card.shadowRoot.textContent, /PrivatePanel/);
      const old = card._fetch();
      if (change === "midnight") {
        now = "2026-03-17T00:00:02Z";
        card._render();
      } else if (change === "refresh") card._fetch();
      else if (change === "navigate") card._navigate(-1);
      else card._setView(view === "day" ? "week" : "day");
      const checkCleared = () => {
        assert.doesNotMatch(card.shadowRoot.textContent, /PrivatePanel/);
        assert.equal(card.shadowRoot.getElementById("chart-data"), null);
        assert.deepEqual(card._modules, []);
        assert.equal(card._siteComparable, null);
        assert.deepEqual(card._dayBars, {});
        assert.deepEqual(card._weekBars, {});
      };
      checkCleared();
      assert.equal(calls, 3);
      if (first === "approval") {
        approve(reply("CurrentPanel"));
        await settle();
        assert.match(card.shadowRoot.textContent, /CurrentPanel/);
      }
      deny({ code: "unauthorized" });
      await old;
      if (first === "denial") {
        checkCleared();
        approve(reply("CurrentPanel"));
        await settle();
      }
      assert.match(card.shadowRoot.textContent, /CurrentPanel/);
      assert.doesNotMatch(card.shadowRoot.textContent, /PrivatePanel/);
      assert.deepEqual(card._modules.map(m => m.id), ["sensor.CurrentPanel"]);
    });
  }
}
