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
    ? [] : { site_comparable: siteComparable, sources: modules, statistics,
      hourly_energy: Object.fromEntries(modules.map(id => [id,
        statistics[id].map(({ start, mean }) => ({ start, wh: mean, samples: 12 }))])) } };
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

test("nine reported hours include only seven complete hours in both DC views", async () => {
  now = "2026-12-28T17:10:00Z";
  try {
    const card = power();
    // Synthetic example. Eight modules produce 840 Wh in seven full hours,
    // plus 24.43 Wh from two edge intervals. The old hourly means give 869.81.
    const rows = Array.from({ length: 9 }, (_, i) => ({
      start: +hour(8 + i), mean: i === 0 ? 1 : i === 8 ? 2.72625 : 15,
    }));
    const fine = rows.map(({ start }, i) => ({
      start, wh: i === 0 ? .5 : i === 8 ? 2.55375 : 15, samples: i === 0 || i === 8 ? 1 : 12,
    }));
    card._hass.callWS = async ({ type }) => type.endsWith("/measurement_history") ? {
      site_comparable: true, sources: modules, statistics: Object.fromEntries(modules.map(id => [id, rows])),
      hourly_energy: Object.fromEntries(modules.map(id => [id, fine])),
    } : { response: { result: { available: false } } };
    await card._fetch();
    const day = modules.flatMap(id => card._dayBars[id]);
    assert.equal(day.reduce((s, v) => s + v, 0).toFixed(2), "864.43", "integrate only closed five-minute intervals");
    assert.match(card.shadowRoot.textContent, /9 reported.*7 complete/i);
    assert.match(card.shadowRoot.textContent, /panel1 7\/9/);
    const table = card.shadowRoot.getElementById("chart-data");
    table.open = true;
    table.populateRows();
    assert.match(table.textContent, /0\.5 Wh \*/);
    assert.match(table.textContent, /4 Wh \*/);
    card._view = "week";
    await card._fetch();
    assert.equal(modules.reduce((s, id) => s + card._weekBars[id][6], 0).toFixed(2), "864.43");
    assert.equal(card._weekCoverage.panel1[6], 7);
    const weekly = card.shadowRoot.getElementById("chart-data");
    weekly.open = true;
    weekly.populateRows();
    assert.match(weekly.textContent, /864\.43 Wh \*/);
  } finally {
    now = "2026-12-28T15:15:00Z";
  }
});

test("old hourly means provide an estimate with unknown five-minute coverage", async () => {
  const card = power();
  const reply = await card._hass.callWS({ type: "balcony_solar_forecast/measurement_history" });
  delete reply.hourly_energy;
  card._hass.callWS = async () => reply;
  await card._fetch();
  assert.match(card.shadowRoot.textContent, /hourly estimates.*coverage unknown/i);
  assert.doesNotMatch(card.shadowRoot.textContent, /8 of 8 displayed modules|check the module sensors/i);
  assert.equal(card._dayBars.panel1[11], 0);
  const table = card.shadowRoot.getElementById("chart-data");
  table.open = true;
  table.populateRows();
  assert.match(table.textContent, /≈ 20 Wh/);
  card._view = "week";
  await card._fetch();
  assert.equal(card._weekCoverage.panel1[6], 0);
  assert.match(card.shadowRoot.textContent, /hourly estimates.*coverage unknown/i);
});

test("DST days retain all measured hours and use the same energy for the weekly bar", async () => {
  for (const [day, start, count] of [
    ["2026-03-29", "2026-03-28T23:00Z", 23], ["2026-10-25", "2026-10-24T22:00Z", 25],
  ]) {
    const card = power({ timeZone: "Europe/Berlin" });
    card._selectedDate = day;
    const rows = Array.from({ length: count }, (_, i) =>
      ({ start: Date.parse(start) + i * 3600000, wh: 10, samples: 12 }));
    card._hass.callWS = async () => ({ site_comparable: false, sources: ["panel"],
      statistics: {}, hourly_energy: { panel: rows } });
    await card._fetch();
    assert.deepEqual(card._dayBars.panel, Array(count).fill(10));
    assert.match(card.shadowRoot.textContent, new RegExp(count + " reported hours, " + count + " complete"));
    card._view = "week";
    await card._fetch();
    assert.equal(card._weekBars.panel[6], count * 10);
    assert.equal(card._weekCoverage.panel[6], count);
    assert.equal(card._partialDay("panel", 6, card._dayAt()), false);
  }
});

test("bad or missing fine data cannot silently turn into hourly estimates", async () => {
  const card = power();
  const fine = [
    { start: +hour(8), wh: 11, samples: 1 }, // over 120 W for the reported five minutes
    { start: +hour(9), wh: 1, samples: 12 }, { start: +hour(9), wh: null, samples: 12 },
    { start: +hour(10), wh: 0, samples: 0 }, { start: +hour(11), wh: 0, samples: true },
    { start: +hour(12), wh: 0, samples: 1 }, { start: +hour(13), wh: 10, samples: null },
  ];
  card._hass.callWS = async () => ({ site_comparable: true, sources: ["panel"], source_limits_w: [120],
    statistics: { panel: [{ start: +hour(14), mean: 120 }] }, hourly_energy: { panel: fine } });
  await card._fetch();
  assert.deepEqual(card._dayBars.panel.slice(8, 15), [null, null, null, null, 0, 10, null]);
  const plot = card.shadowRoot.querySelector("svg");
  for (let i = 0; i < 12; i++) plot.dispatch("keydown", { key: "ArrowRight" });
  assert.match(card._plotReadout.textContent, /panel 0 Wh \*.*Total 0 Wh \*/);
  plot.dispatch("keydown", { key: "ArrowRight" });
  assert.match(card._plotReadout.textContent, /panel ≈ 10 Wh.*Total ≈ 10 Wh/);
});

test("late replies cannot turn an open hour into a DC estimate in either view", async () => {
  const values = [];
  try {
    for (const legacy of [true, false]) for (const view of ["day", "week"]) {
      now = "2026-12-28T15:15:00Z";
      const card = power();
      card._view = view;
      const rows = [{ start: +hour(14), mean: 20 }, { start: +hour(15), mean: 120 }];
      card._hass.callWS = async ({ end_time }) => {
        assert.equal(end_time, "2026-12-28T15:15:00.000Z");
        now = "2026-12-28T16:01:00Z";
        return { site_comparable: false, sources: ["panel"], statistics: { panel: rows },
          ...(legacy ? {} : { hourly_energy: { panel: rows.map(({ start, mean }) =>
            ({ start, wh: mean, samples: null })) } }) };
      };
      await card._fetch();
      values.push(view === "day" ? card._dayBars.panel.slice(14, 16) : card._weekBars.panel[6]);
    }
    assert.deepEqual(values, [[20, null], 20, [20, null], 20]);
  } finally {
    now = "2026-12-28T15:15:00Z";
  }
});

test("reported five-minute counts cannot exceed elapsed intervals at the request cutoff", async () => {
  try {
    for (const view of ["day", "week"]) {
      now = "2026-12-28T15:15:00Z";
      const card = power();
      card._view = view;
      const data = {
        valid: [{ start: +hour(15), samples: 3, wh: 30 }],
        tooMany: [{ start: +hour(15), samples: 4, wh: 40 }],
        full: [{ start: +hour(15), samples: 12, wh: 120 }],
        future: [{ start: +hour(16), samples: 1, wh: 10 }],
      };
      const sources = Object.keys(data);
      card._hass.callWS = async () => {
        now = "2026-12-28T16:30:00Z";
        return { sources, site_comparable: false, statistics: {}, hourly_energy: data };
      };
      const read = () => sources.map(id => view === "day"
        ? card._dayBars[id][id === "future" ? 16 : 15] : card._weekBars[id][6]);
      await card._fetch();
      assert.deepEqual(read(), [30, null, null, null]);
      if (view === "day") assert.match(card.shadowRoot.textContent, /no closed hours in the production window/i);
      now = "2026-12-28T15:14:59.999Z";
      await card._fetch();
      assert.deepEqual(read(), [null, null, null, null]);
      now = "2026-12-28T16:00:00Z";
      await card._fetch();
      assert.deepEqual(read(), [30, 40, 120, null]);
    }
  } finally {
    now = "2026-12-28T15:15:00Z";
  }
});
