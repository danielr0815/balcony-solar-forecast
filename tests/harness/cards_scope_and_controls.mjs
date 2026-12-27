import assert from "node:assert/strict";
import { elements, installDOM, settle } from "./card_dom.mjs";

const classes = installDOM();
await import(new URL("../../custom_components/balcony_solar_forecast/frontend/power_history_card.js", import.meta.url));
await import(new URL("../../custom_components/balcony_solar_forecast/frontend/shade_profile_card.js", import.meta.url));
const Power = classes.get("balcony-power-history-card");
const Shade = classes.get("balcony-shade-profile-card");
const get = (card, id) => elements(card.shadowRoot, (el) => el.id === id)[0];
const find = (card, predicate) => elements(card.shadowRoot, predicate)[0];
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
};

async function power() {
  const card = new Power();
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
  const hour = new Date();
  hour.setUTCMinutes(0, 0, 0);
  const slot = (quarter) => new Date(hour.valueOf() + quarter * 900000).toISOString();
  const day = hour.toISOString().slice(0, 10);
  let mode = "loading";
  const waiting = deferred();
  const delayedHistory = deferred();
  const delayedToday = deferred();
  let holdArchive = false;
  const oldHass = {
    connection: {}, user: { id: "reader" }, config: { time_zone: "UTC" },
    states: {
      "sensor.total": { state: "100", attributes: {
        sources: ["sensor.visible", "sensor.private"], source_names: ["Visible", "Private"],
      } },
      "sensor.visible": { state: "100" },
      "sensor.forecast": { state: "1", last_updated: slot(0), attributes: {
        wh_period: Object.fromEntries([0, 1, 2, 3].map((q) => [slot(q), 60])),
      } },
    },
    callWS: async (message) => {
      if (message.type === "config/entity_registry/list") return [];
      if (message.type === "call_service") {
        assert.equal(message.service, "get_issued_forecast");
        assert.deepEqual(message.service_data, { entry_id: "site", date: day });
        if (holdArchive) return delayedToday.promise;
        return { response: { result: { available: true, date: day, issued_at: slot(0),
          hourly_wh: { [slot(0)]: 120 } } } };
      }
      assert.equal(message.type, "balcony_solar_forecast/measurement_history");
      if (mode === "loading") return waiting.promise;
      if (mode === "refreshing") return delayedHistory.promise;
      if (["error", "denied", "recorder"].includes(mode)) throw Object.assign(new Error("Private"), {
        code: { denied: "unauthorized", recorder: "recorder_unavailable" }[mode],
      });
      return {
        ...(mode === "legacy" ? {} : { site_comparable: mode === "full" }),
        sources: ["sensor.visible"], source_names: ["Visible"], source_limits_w: [500],
        statistics: { "sensor.visible": [{ start: +hour, mean: 100 }] },
        ...(mode === "partial" ? { rejected_sources: {
          "sensor.visible": "not_power", "sensor.private": "not_power",
        } } : {}),
      };
    },
  };
  card.hass = oldHass;
  try {
    assert.match(card.shadowRoot.textContent, /Loading measurement history/, "loading must not imply missing setup");
    mode = "partial";
    waiting.resolve(await oldHass.callWS({ type: "balcony_solar_forecast/measurement_history" }));
    await settle();
    assert.match(card.shadowRoot.textContent, /Measurement covers part of the site/);
    assert.match(card.shadowRoot.textContent, /Measured modules/);
    assert.match(card.shadowRoot.textContent, /Visible · Statistic is not a power measurement/);
    assert.doesNotMatch(card.shadowRoot.textContent, /Private/, "backend source list is the only source of names");
    assert.equal(find(card, (el) => el.tagName === "path"), undefined, "partial scope removes forecast overlay");

    mode = "full";
    await card._fetch();
    assert.ok(find(card, (el) => el.tagName === "path"), "verified complete scope enables forecast overlay");
    const plot = find(card, (el) => el.tagName === "svg");
    card.hass = { ...oldHass, states: structuredClone(oldHass.states) };
    assert.equal(find(card, (el) => el.tagName === "svg"), plot, "cloned unchanged forecast keeps the rendered card");
    const table = find(card, (el) => el.tagName === "details");
    table.open = true;
    table.dispatch("toggle");
    assert.match(table.textContent, /240 Wh/);
    get(card, "power-forecast-issued").dispatch("click");
    await settle();
    assert.match(card.shadowRoot.textContent, /DC forecast \(archived issue\)/);
    assert.match(card.shadowRoot.textContent, /120 Wh/);
    assert.equal(find(card, (el) => el.tagName === "details").open, true);
    assert.ok(find(card, (el) => el.className === "provenance").textContent.includes(
      hour.toLocaleString("en", { timeZone: "UTC" })));
    get(card, "power-forecast-live").dispatch("click");
    assert.match(card.shadowRoot.textContent, /240 Wh/);

    mode = "refreshing";
    const refresh = card._fetch();
    holdArchive = true;
    get(card, "power-forecast-issued").dispatch("click");
    await settle();
    mode = "partial";
    delayedHistory.resolve(await oldHass.callWS({ type: "balcony_solar_forecast/measurement_history" }));
    await refresh;
    assert.match(card.shadowRoot.textContent, /Measurement covers part of the site/);
    delayedToday.resolve({ response: { result: { available: true, date: day,
      hourly_wh: { [slot(0)]: 120 } } } });
    await settle();
    assert.equal(card._dayForecast, null, "an older live archive response cannot attach to the latest partial scope");
    assert.equal(find(card, (el) => el.tagName === "path"), undefined);

    mode = "legacy";
    await card._fetch();
    assert.match(card.shadowRoot.textContent, /Site coverage could not be verified/);
    assert.equal(find(card, (el) => el.tagName === "path"), undefined, "legacy partial sensors cannot establish site scope");

    mode = "error";
    await card._fetch();
    assert.deepEqual(card._dayBars, {}, "technical failure clears measurements");
    assert.match(card.shadowRoot.textContent, /Last successful update/);
    assert.doesNotMatch(card.shadowRoot.textContent, /Visible|Private/);
    mode = "recorder";
    await card._fetch();
    assert.match(card.shadowRoot.textContent, /Recorder is not running/);
    mode = "denied";
    await card._fetch();
    assert.match(card.shadowRoot.textContent, /Measurement history access is unavailable/);
    assert.doesNotMatch(card.shadowRoot.textContent, /Last successful update/);
    mode = "partial";
    await card._fetch();
    mode = "error";
    card.hass = { ...oldHass, user: { id: "other-account" } };
    await settle();
    assert.doesNotMatch(card.shadowRoot.textContent, /Last successful update|Visible|Private/);
  } finally {
    card.disconnectedCallback();
  }
}

async function historyScope(view) {
  const card = new Power();
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total" });
  card._view = view;
  card._selectedDate = "2026-09-26";
  let scope = "initial";
  let archiveCalls = 0;
  let delayArchive = false;
  const delayed = deferred();
  const hass = {
    connection: {}, user: { id: "reader" }, config: { time_zone: "UTC" },
    states: { "sensor.total": { state: "100" } },
    callWS: async (message) => {
      if (message.type === "config/entity_registry/list") return [];
      if (message.type === "call_service") {
        assert.equal(message.service, "get_issued_forecast");
        archiveCalls++;
        if (delayArchive) return delayed.promise;
        // Leave one weekly date retryable, while the other dates provide an initial overlay.
        if (view === "week" && message.service_data.date === "2026-09-26") throw new Error("offline");
        return { response: { result: { available: true, daily_coverage: "complete", daily_wh: 300,
          hourly_wh: { "2026-09-26T23:00:00Z": 300 } } } };
      }
      assert.equal(message.type, "balcony_solar_forecast/measurement_history");
      const display = {
        initial: [["sensor.a", "SecretPanel"], ["sensor.b", "Visible"]],
        replaced: [["sensor.c", "ReplacementPanel"], ["sensor.b", "Visible"]],
        partial: [["sensor.b", "Visible"]],
        empty: [],
      }[scope];
      return {
        site_comparable: display.length === 2,
        sources: display.map(([id]) => id),
        source_names: display.map(([, name]) => name),
        statistics: Object.fromEntries(display.map(([id]) => [id, [
          { start: Date.parse(message.end_time) - 3600000, mean: 100 },
        ]])),
      };
    },
  };
  card.hass = hass;
  try {
    await settle();
    const table = get(card, "chart-data");
    table.open = true;
    table.dispatch("toggle");
    assert.match(card.shadowRoot.textContent, /SecretPanel/);
    const overlay = view === "day" ? (el) => el.tagName === "path"
      : (el) => el.tagName === "line" && el.getAttribute("stroke-dasharray") === "5 4";
    assert.ok(find(card, overlay), "the first complete observation has an archive overlay");
    delayArchive = true;
    scope = "replaced";
    const replaced = card._fetch();
    await settle();
    assert.doesNotMatch(card.shadowRoot.textContent, /SecretPanel/, "same-size source changes replace old data before the archive resolves");
    assert.match(card.shadowRoot.textContent, /ReplacementPanel/);
    assert.equal(get(card, "chart-data").open, true);
    const priorCalls = archiveCalls;

    scope = "partial";
    const partial = card._fetch();
    await settle();
    assert.match(card.shadowRoot.textContent, /Measurement covers part of the site/);
    assert.doesNotMatch(card.shadowRoot.textContent, /SecretPanel|ReplacementPanel/);
    assert.equal(find(card, overlay), undefined, "partial measurement cannot display a site forecast");
    assert.equal(archiveCalls, priorCalls, "the current partial scope does not fetch another archive");

    scope = "empty";
    const empty = card._fetch();
    await settle();
    assert.match(card.shadowRoot.textContent, /No measurement sources/);
    assert.doesNotMatch(card.shadowRoot.textContent, /SecretPanel|ReplacementPanel|Visible/);
    assert.equal(archiveCalls, priorCalls);
    delayed.resolve({ response: { result: { available: true, daily_coverage: "complete", daily_wh: 300,
      hourly_wh: { "2026-09-26T23:00:00Z": 300 } } } });
    await Promise.all([replaced, partial, empty]);
    assert.match(card.shadowRoot.textContent, /No measurement sources/);
    assert.doesNotMatch(card.shadowRoot.textContent, /SecretPanel|ReplacementPanel|Visible/);
    assert.equal(find(card, overlay), undefined, "the late archive cannot resurrect old display data");
  } finally {
    card.disconnectedCallback();
  }
}

const primaryDate = "2026-09-26";
const compareDate = "2026-09-25";
function profile(module = "M1", date = primaryDate) {
  const compare = date === compareDate;
  return { module, date, azimuth: [90, 180], sun_elevation: [20, 40], time: ["08:00", "12:00"],
    transmittance: [1, 0.9], transmittance_individual: compare ? [0.2, 0.7] : [0.3, 0.4],
    sample_n: [30, 40], sample_n_individual: compare ? [3, 5] : [1, 2],
    shaded_fraction: 0, shaded_fraction_individual: compare ? 0.5 : 1,
    horizon_azimuth: [90, 180], shade_horizon: [5, 6], shade_horizon_individual: [15, 16],
  };
}
function shade() {
  const card = new Shade();
  card.setConfig({ entry_id: "site", sensor: "sensor.profile", module_select: "select.module", date_entity: "date.profile" });
  const calls = [];
  const hass = {
    connection: {}, user: { id: "reader" },
    states: {
      "sensor.profile": { state: "0", attributes: profile() },
      "select.module": { state: "M1", attributes: { options: ["M1", "M2", "M3"] } },
      "date.profile": { state: primaryDate },
    },
    callService: (...args) => {
      const job = deferred();
      calls.push({ args, ...job });
      return job.promise;
    },
    callWS: async (msg) => {
      if (msg.type === "config/entity_registry/list") return [];
      assert.equal(msg.service, "get_shade_profile");
      return { response: { result: profile(msg.service_data.module, msg.service_data.date) } };
    },
  };
  card.hass = hass;
  const change = (id, value) => {
    const control = get(card, id);
    control.focus();
    control.value = value;
    control.dispatch("change");
  };
  const push = (states) => {
    hass.states = { ...hass.states, ...states };
    card.hass = hass;
  };
  return { card, calls, change, push };
}

async function selection() {
  const { card, calls, change, push } = shade();
  try {
    change("shade-module", "M2");
    assert.equal(get(card, "shade-module").value, "M1", "select shows the confirmed plotting scope while pending");
    assert.match(get(card, "shade-module-status").textContent, /Waiting.*M2/);
    assert.equal(card.shadowRoot.activeElement.id, "shade-module");
    change("shade-module", "M3");
    assert.equal(calls.length, 1, "same-field writes are serialized");
    calls[0].reject(new Error("denied old selection"));
    await settle();
    assert.equal(calls[1].args[2].option, "M3");
    assert.match(get(card, "shade-module-status").textContent, /Waiting.*M3/);
    calls[1].resolve();
    await settle();
    assert.match(get(card, "shade-module-status").textContent, /Waiting.*M3/, "fulfilled WS is not state confirmation");
    push({ "select.module": { state: "M3", attributes: { options: ["M1", "M2", "M3"] } } });
    assert.equal(get(card, "shade-module").value, "M1", "select push alone cannot move rendered profile");
    push({ "sensor.profile": { state: "0", attributes: profile("M3") } });
    assert.equal(get(card, "shade-module").value, "M3");
    assert.match(get(card, "shade-module-status").textContent, /Shared in Home Assistant/);
    assert.match(find(card, (el) => el.tagName === "ha-card").getAttribute("header"), /M3/);
    const plot = find(card, (el) => el.tagName === "svg");
    push({ "sensor.profile": { state: "0", attributes: profile("M3") } });
    assert.equal(find(card, (el) => el.tagName === "svg"), plot, "equal HA profile values keep the rendered card");

    change("shade-date", "2026-10-09");
    calls[2].resolve();
    push({ "sensor.profile": { state: "0", attributes: profile("M3", "2026-10-09") } });
    assert.equal(get(card, "shade-date").value, primaryDate, "profile push alone keeps the confirmed date and curve");
    assert.match(get(card, "shade-date-status").textContent, /Waiting/);
    assert.match(find(card, (el) => el.tagName === "ha-card").getAttribute("header"), /2026-09-26/);
    push({ "date.profile": { state: "2026-10-09" } });
    await settle();
    assert.equal(get(card, "shade-date").value, "2026-10-09");
    assert.match(find(card, (el) => el.tagName === "ha-card").getAttribute("header"), /2026-10-09/);

    change("shade-date", "2026-10-10");
    calls[3].reject(new Error("underlying private error"));
    await settle();
    assert.equal(get(card, "shade-date").value, "2026-10-09");
    assert.match(get(card, "shade-date-status").textContent, /could not change/);
    assert.doesNotMatch(card.shadowRoot.textContent, /private error/);

    // Accelerate only the selection deadline, including an unresolved call.
    const realTimer = globalThis.setTimeout;
    let expire;
    globalThis.setTimeout = (callback, ms, ...args) => {
      if (ms === 5000) { expire = callback; return 0; }
      return realTimer(callback, ms, ...args);
    };
    try { change("shade-date", "2026-10-11"); }
    finally { globalThis.setTimeout = realTimer; }
    assert.equal(typeof expire, "function");
    expire();
    assert.match(get(card, "shade-date-status").textContent, /did not confirm/);
    calls[4].resolve();
    await settle();
    assert.match(get(card, "shade-date-status").textContent, /did not confirm/);
    assert.equal(get(card, "shade-date").value, "2026-10-09");
  } finally {
    card.disconnectedCallback();
  }
}

async function namedSelection() {
  const { card, calls, change, push } = shade();
  try {
    const labels = { M1: "West Roof", M2: "East Roof" };
    const selected = (id) => ({
      state: labels[id], attributes: { options: Object.values(labels), module_id: id, module_labels: labels },
    });
    push({ "select.module": selected("M1") });
    assert.equal(get(card, "shade-module").value, "West Roof", "HA select displays its confirmed label");
    assert.match(find(card, (el) => el.tagName === "ha-card").getAttribute("header"), /West Roof/);
    change("shade-module", "East Roof");
    assert.equal(calls[0].args[2].option, "East Roof", "HA select receives its configured option label");
    calls[0].resolve();
    push({ "select.module": selected("M2") });
    assert.equal(get(card, "shade-module").value, "West Roof");
    push({ "sensor.profile": { state: "0", attributes: profile("M2") } });
    assert.equal(get(card, "shade-module").value, "East Roof");
    assert.match(get(card, "shade-module-status").textContent, /Shared in Home Assistant/);
    const original = card._hass.callWS;
    card._hass.callWS = (message) => {
      if (message.type === "call_service") assert.equal(message.service_data.module, "M2");
      return original(message);
    };
    change("shade-compare", compareDate);
    await settle();
    assert.match(get(card, "chart-data").textContent, /2026-09-25/);
  } finally {
    card.disconnectedCallback();
  }
}

async function detachedComparison() {
  const { card, change } = shade();
  try {
    change("shade-compare", compareDate);
    await settle();
    assert.match(get(card, "chart-data").textContent, /2026-09-25/);
    const previous = card._hass;
    card.disconnectedCallback();
    card.hass = { ...previous, connection: {}, user: { id: "reader-b" },
      callWS: async (message) => {
        if (message.type === "config/entity_registry/list") return [];
        throw new Error("comparison denied");
      },
    };
    await settle();
    assert.doesNotMatch(get(card, "chart-data").textContent, /2026-09-25/, "new account cannot see the previous account's comparison");
    assert.equal(get(card, "shade-compare").value, "");
    assert.equal(card._compareData, null);
  } finally {
    card.disconnectedCallback();
  }
}

async function comparison() {
  const { card, change } = shade();
  try {
    change("shade-compare", compareDate);
    await settle();
    const before = find(card, (el) => el.tagName === "details");
    assert.match(before.textContent, /2026-09-25/, "comparison samples have their own dated columns");
    before.open = true;
    before.dispatch("toggle");
    const groupCells = elements(before, (el) => el.tagName === "td").map((el) => el.textContent);
    assert.deepEqual(groupCells.slice(0, 10), ["08:00", "90.0°", "20.0°", "0%", "30", "08:00", "90.0°", "20.0°", "0%", "30"]);
    const scroller = find(card, (el) => el.className === "table-scroll");
    scroller.scrollLeft = 100;
    get(card, "shade-view-single").dispatch("click");
    const table = find(card, (el) => el.tagName === "details");
    assert.equal(table.open, true);
    assert.equal(find(card, (el) => el.className === "table-scroll").scrollLeft, 100);
    const ownCells = elements(table, (el) => el.tagName === "td").map((el) => el.textContent);
    assert.deepEqual(ownCells.slice(0, 10), ["08:00", "90.0°", "20.0°", "70%", "1", "08:00", "90.0°", "20.0°", "80%", "3"]);
    assert.equal(find(card, (el) => el.className === "badge").textContent, "100% of sun positions shaded");
    const svg = find(card, (el) => el.tagName === "svg");
    const ringColors = elements(svg, (el) => el.tagName === "circle" && el.getAttribute("fill") === "none")
      .map((el) => el.getAttribute("stroke"));
    assert.deepEqual(ringColors, ["#c34b3f", "#b56712"]);
    svg.dispatch("keydown", { key: "ArrowRight" });
    assert.match(find(card, (el) => el.className.includes("readout")).textContent, /Shading 60 %.*Shade edge 16°.*n=2.*vs 2026-09-25: 30 %/);
    const overlay = find(card, (el) => el.listeners.pointerdown?.length);
    overlay.dispatch("pointerdown", { pointerType: "touch", clientX: 100 });
    overlay.dispatch("pointerleave", { pointerType: "touch" });
    assert.match(find(card, (el) => el.className.includes("readout")).textContent, /Shading 70 %/);
  } finally {
    card.disconnectedCallback();
  }
}

await { power, selection, named_selection: namedSelection, detached_comparison: detachedComparison,
  comparison, scope_day: () => historyScope("day"),
  scope_week: () => historyScope("week") }[process.argv[2]]();
