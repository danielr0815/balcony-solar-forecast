import assert from "node:assert/strict";
import test from "node:test";
import { elements, installDOM } from "./card_dom.mjs";

const classes = installDOM();
await import("../../custom_components/balcony_solar_forecast/frontend/power_history_card.js");

const NativeDate = Date;
let now = "2026-12-28T15:15:00Z";
globalThis.Date = class extends NativeDate {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return NativeDate.parse(now); }
};

const hour = (h) => new Date(Date.UTC(2026, 11, 28, h));
const modules = Array.from({ length: 8 }, (_, i) => `panel${i + 1}`);
const forecastChange = "2026-12-28T15:10:00Z";
const calculation = "2026-12-28T15:02:00Z";

function power({ readings = true, missingHour, siteComparable = true, forecastState = "0.5",
  computedAt = calculation, timeZone = "UTC" } = {}) {
  const card = new (classes.get("balcony-power-history-card"))();
  card.setConfig({ entry_id: "site", total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
  const wh_period = Object.fromEntries(Array.from({ length: 96 }, (_, i) => {
    const h = Math.floor(i / 4);
    // The zero-forecast hour in the middle must still count toward coverage.
    return [new Date(hour(0).getTime() + i * 900000).toISOString(),
      h >= 8 && h <= 15 && h !== 11 ? 10 : 0];
  }));
  const statistics = Object.fromEntries(modules.map((id, i) => [id, readings
    ? Array.from({ length: 7 }, (_, j) => ({ start: +hour(8 + j), mean: j === 3 ? 0 : 20 }))
      .filter((row) => i !== 0 || row.start !== +hour(missingHour)) : []]));
  card.hass = { connection: {}, language: "en", config: { time_zone: timeZone }, states: {
    "sensor.total": { state: "200" },
    "sensor.forecast": { state: forecastState, last_updated: forecastChange,
      attributes: { wh_period, computed_at: computedAt } },
  }, callWS: async ({ type }) => type === "config/entity_registry/list"
    ? [] : { site_comparable: siteComparable, sources: modules, statistics } };
  return card;
}

test("day coverage excludes nighttime and the open hour but counts a reported zero", async () => {
  const card = power();
  await card._fetch();
  const text = card.shadowRoot.textContent;
  assert.doesNotMatch(text, /check the module sensors/i, "all seven closed producing hours were reported");
  assert.match(text, /8 of 8 displayed modules.*production window \(7 h\)/);
  assert.match(text, /current hour in the production window/i);
});

test("one missing interior hour is still a gap even at a forecast zero", async () => {
  const card = power({ missingHour: 11 });
  await card._fetch();
  assert.match(card.shadowRoot.textContent, /panel1 6\/7/);
  assert.match(card.shadowRoot.textContent, /7 of 8 displayed modules/);
});

test("a complete loss of measurements during expected production remains a warning", async () => {
  const card = power({ readings: false });
  await card._fetch();
  assert.match(card.shadowRoot.textContent, /0 of 8 displayed modules.*production window \(7 h\)/);
  assert.match(card.shadowRoot.textContent, /check the module sensors/i);
});

test("a selected historical day can use measurements even without an archived forecast", async () => {
  now = "2026-12-29T04:15:00Z";
  try {
    const card = power({ siteComparable: false, missingHour: 11 });
    card._selectedDate = "2026-12-28";
    await card._fetch();
    assert.match(card.shadowRoot.textContent, /panel1 6\/7/);
    assert.doesNotMatch(card.shadowRoot.textContent, /current hour in the production window/i);
  } finally {
    now = "2026-12-28T15:15:00Z";
  }
});

test("unavailable curves cannot establish a production window", async () => {
  const card = power({ readings: false, forecastState: "unavailable" });
  await card._fetch();
  assert.match(card.shadowRoot.textContent, /production window could not be established/i);
  assert.doesNotMatch(card.shadowRoot.textContent, /check the module sensors/i);
});

test("valid hours on an unknown day stay visible without an inferred recorder outage", async () => {
  const card = power({ readings: false, forecastState: "unknown" });
  await card._fetch();
  assert.ok(elements(card.shadowRoot, (el) => el.tagName === "path").length, "keep the supported live line");
  assert.match(card.shadowRoot.textContent, /production window could not be established/i);
  assert.doesNotMatch(card.shadowRoot.textContent, /check the module sensors/i);

  const measured = power({ missingHour: 11, forecastState: "unknown" });
  await measured._fetch();
  assert.match(measured.shadowRoot.textContent, /panel1 6\/7/, "measured production still exposes interior gaps");
});

test("the live caption uses the site timezone and requires a timestamp with an offset", async () => {
  const timeZone = "Europe/Berlin";
  const card = power({ timeZone });
  await card._fetch();
  const timestampLabel = (iso) => new Date(iso).toLocaleString("en", { timeZone });
  const caption = () => elements(card.shadowRoot, (el) => el.className === "provenance")[0].textContent;
  assert.equal(caption(), `DC forecast (live) · ${timestampLabel(calculation)}`);
  const updated = "2026-12-28T15:11:00.716001+00:00";
  const hass = card._hass;
  const forecast = hass.states["sensor.forecast"];
  const pushStamp = (computed_at) => {
    card.hass = { ...hass, states: { ...hass.states, "sensor.forecast": {
      ...forecast, attributes: { wh_period: forecast.attributes.wh_period, computed_at },
    } } };
  };
  pushStamp(updated);
  assert.equal(caption(), `DC forecast (live) · ${timestampLabel(updated)}`);
  for (const stamp of [undefined, "2026-12-28T15:11:00", "2026", "invalid"]) {
    pushStamp(stamp);
    assert.equal(caption(), "DC forecast (live)");
  }
});
