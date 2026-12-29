/** Synthetic real-browser smoke: own Chromium, no HA connection or shared profile.
 * Prerequisite: scripts/playwright-mcp.sh install (or BSF_PLAYWRIGHT_MODULE).
 * Usage: node scripts/validation/browser_cards.mjs /tmp/bsf-card-browser
 */
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../", import.meta.url));
const require = createRequire(import.meta.url);
process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.join(root, ".ha-dev/playwright-browsers");
const { chromium } = require(process.env.BSF_PLAYWRIGHT_MODULE || path.join(root, ".ha-dev/playwright-runtime/node_modules/playwright"));
const output = path.resolve(process.argv[2] || "/tmp/bsf-card-browser");
await fs.mkdir(output, { recursive: true });
const frontend = path.join(root, "custom_components/balcony_solar_forecast/frontend");
const server = http.createServer(async (req, res) => {
  const name = new URL(req.url, "http://localhost").pathname;
  if (name === "/") { res.setHeader("content-type", "text/html"); res.end('<!doctype html><meta name="viewport" content="width=device-width"><style>body{margin:0;font:14px sans-serif}ha-card{display:block}button,input,select{font:inherit}</style>'); return; }
  const file = path.join(frontend, name);
  if (!file.startsWith(frontend+path.sep) || !name.endsWith(".js")) { res.writeHead(404).end(); return; }
  try { res.setHeader("content-type", "text/javascript"); res.end(await fs.readFile(file)); }
  catch { res.writeHead(404).end(); }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const contract = JSON.parse(await fs.readFile(path.join(root, "tests/fixtures/measurement_history.json"), "utf8"));
const historyCommand = "balcony_solar_forecast/measurement_history";
const pageErrors = [];
// Use Playwright's matching headless shell. CI can omit the full browser.
const browser = await chromium.launch({ headless: true });

async function mount(page, controlTimers = false) {
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const now = new Date("2025-10-26T14:10:00Z");
  if (controlTimers) await page.clock.install({ time: now });
  else await page.clock.setFixedTime(now);
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.evaluate(async ({ contract, historyCommand }) => {
    await import("/power_history_card.js");
    await import("/shade_profile_card.js");
    const day = "2025-10-26";
    const hour = new Date(contract.statistics[contract.sources[0]][0].start).toISOString();
    const profile = {
      module: "M1", date: day, time: ["09:00", "12:00", "15:00"], azimuth: [90, 180, 270],
      sun_elevation: [10, 40, 10], horizon_azimuth: [90, 180, 270], static_horizon: [5, 5, 5],
      transmittance: [.5, .8, 1], transmittance_individual: [.1, .2, .3],
      shade_horizon: [10, 20, 20], shade_horizon_individual: [20, 35, 40],
      sample_n: [12, 14, 16], sample_n_individual: [2, 4, 6], tau_threshold: .5,
      has_learned_data: true, has_learned_data_individual: true, learned_bins: 8, learned_bins_individual: 3,
      mean_transmittance: .767, mean_transmittance_individual: .2, shaded_fraction: 0, shaded_fraction_individual: 1,
    };
    const states = {
      "sensor.total": { state: "1000", attributes: { channels_total: 8, channels_reporting: 8 } },
      "sensor.forecast": { state: "1", attributes: { wh_period: Object.fromEntries(Array.from({ length: 28 }, (_, i) =>
        [new Date(Date.parse(hour) + (i - 12) * 900000).toISOString(), 250 - Math.abs(i - 12) * 12])), quantile_readiness: {
        enabled: true, weather_status: "fresh", dated_days: 3, by_day: { [day]: { positive_slots: 40, trained_slots: 10, state: "partial" } } } } },
      "sensor.profile": { state: "ready", attributes: profile },
      "select.module": { state: "M1", attributes: { options: ["M1", "M2", "M3"] } },
      "date.profile": { state: day, attributes: {} },
    };
    const roles = { day_projection_ac: "sensor.projected", daily_kwh_mae: "sensor.score", measured_ac_power: "sensor.ac",
      measured_dc_power_total: "sensor.total", energy_production_today: "sensor.forecast",
      shade_profile: "sensor.profile", shade_profile_module: "select.module", shade_profile_date: "date.profile" };
    // The first row is also verified against a real HA read-only WS connection.
    const history = structuredClone(contract);
    for (let i = 2; i <= 8; i++) {
      const id = "sensor.panel_" + i;
      history.sources.push(id);
      history.source_names.push("M" + i + " · Balkon Südwest mit langem Modulnamen");
      history.source_limits_w.push(contract.source_limits_w[0]);
      history.statistics[id] = contract.statistics[contract.sources[0]];
      history.hourly_energy[id] = contract.hourly_energy[contract.sources[0]];
    }
    const test = window.scenario = { mode: "ok", unexpected: [], calls: [], changes: [] };
    const unexpected = (message) => {
      test.unexpected.push(message);
      throw new Error("Unrecognised synthetic HA request " + JSON.stringify(message));
    };
    const hass = window.testHass = {
      language: "de", user: { id: "reader" }, config: { time_zone: "UTC" }, states,
      connection: { subscribeEvents: async () => () => {} },
      callService: async (domain, service, data) => {
        test.changes.push({ domain, service, data });
        if (test.mode === "denied") throw { code: "unauthorized" };
      },
      callWS: async (message) => {
        test.calls.push(message.type);
        if (message.type === "config/entity_registry/list") return Object.entries(roles).map(([key, entity_id]) =>
          ({ entity_id, config_entry_id: "synthetic", unique_id: "synthetic_"+key, platform: "balcony_solar_forecast" }));
        if (message.type === historyCommand && message.entry_id === "synthetic" && message.entity_id === "sensor.total"
            && Date.parse(message.start_time) < Date.parse(message.end_time)) {
          if (test.mode === "denied") throw { code: "unauthorized" };
          if (test.mode === "offline") throw { code: "recorder_unavailable" };
          if (test.mode === "partial") return { ...contract, site_comparable: false };
          return history;
        }
        if (message.type === "call_service" && message.domain === "balcony_solar_forecast" && message.return_response) {
          if (message.service === "get_issued_forecast") return { response: { result: {
            available: true, issued_at: "2025-10-26T02:17:00Z", hourly_wh: { [hour]: 890 },
          } } };
          if (message.service === "get_shade_profile") return { response: { result: {
            ...profile, date: message.service_data.date, transmittance: [.7, .8, .9], transmittance_individual: [.2, .3, .4],
          } } };
        }
        return unexpected(message);
      },
    };
    function add(tag, settings) {
      const card = document.createElement(tag);
      card.setConfig({ entry_id: "synthetic", ...settings });
      document.body.append(card);
      card.hass = hass;
    }
    add("balcony-power-history-card", { total_sensor: "sensor.total", forecast_sensor: "sensor.forecast" });
    add("balcony-shade-profile-card", { sensor: "sensor.profile", module_select: "select.module", date_entity: "date.profile" });
  }, { contract, historyCommand });
  await page.waitForFunction(() => window.scenario.unexpected.length ||
    [...document.querySelectorAll("balcony-power-history-card,balcony-shade-profile-card")].every(el => el.shadowRoot.querySelector("svg")));
  assert.deepEqual(await page.evaluate(() => window.scenario.unexpected), []);
}

async function settle(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(resolve)))));
}

async function checkLayout(page, width, dark, zoom) {
  await page.setViewportSize({ width, height: 900 });
  await page.emulateMedia({ colorScheme: dark ? "dark" : "light" });
  await page.evaluate(({ dark, zoom }) => {
    const body = document.body;
    body.style.zoom = String(zoom);
    body.style.colorScheme = dark ? "dark" : "light";
    body.style.backgroundColor = dark ? "#17191d" : "#ffffff";
    body.style.color = dark ? "#f5f6f7" : "#222";
    for (const [name, value] of Object.entries({
      "card-background-color": body.style.backgroundColor, "primary-text-color": body.style.color,
      "secondary-text-color": dark ? "#c4cbd2" : "#485762", "divider-color": dark ? "#535861" : "#d3d9df",
      "primary-color": dark ? "#82c5fc" : "#00629e",
    })) body.style.setProperty("--" + name, value);
    window.testHass.language = dark ? "en" : "de";
    for (const el of body.children) if (el.shadowRoot) {
      el.hass = { ...window.testHass, states: structuredClone(window.testHass.states) };
    }
  }, { dark, zoom });
  await settle(page);
  const metrics = await page.evaluate(() => {
    // Resolve CSS variables and color-mix in the rendered theme, including
    // SVG opacity. Canvas normalizes CSS colors to sRGB for the WCAG ratio.
    const ctx = document.createElement("canvas").getContext("2d");
    const bg = getComputedStyle(document.body).backgroundColor;
    function luminance(color, opacity = 1) {
      ctx.globalAlpha = 1;
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, 1, 1);
      ctx.globalAlpha = opacity;
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      const [r, g, b] = Array.from(ctx.getImageData(0, 0, 1, 1).data, n => n / 255)
        .map(n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4);
      return .2126 * r + .7152 * g + .0722 * b;
    }
    const ratio = (a, b) => (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    const badge = getComputedStyle(document.querySelector("balcony-shade-profile-card").shadowRoot.querySelector(".badge"));
    const badgeContrast = ratio(luminance(badge.color), luminance(badge.backgroundColor));
    const charts = [...document.body.children].filter(el => el.shadowRoot).map(el => {
      const labels = [...el.shadowRoot.querySelectorAll("svg text")].filter(t => t.textContent && t.getBoundingClientRect().width);
      const sizes = labels.map(t => parseFloat(getComputedStyle(t).fontSize) * Math.hypot(t.getScreenCTM().a, t.getScreenCTM().b));
      const overlap = [];
      const boxes = labels.map(t => t.getBoundingClientRect());
      for (let i = 0; i < boxes.length; i++) for (let j = 0; j < i; j++) {
        const a = boxes[i], b = boxes[j];
        if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
            Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) overlap.push([labels[i].textContent, labels[j].textContent]);
      }
      const series = [...el.shadowRoot.querySelectorAll(".swatch, svg polyline, svg circle")];
      const contrast = series.map(node => {
        const s = getComputedStyle(node);
        const color = node.matches(".swatch") ? s.backgroundColor : s.stroke === "none" ? s.fill : s.stroke;
        return ratio(luminance(color, Number(s.opacity)), luminance(bg));
      });
      return { tag: el.localName, minContrast: Math.min(...contrast), count: labels.length, px: Math.min(...sizes), overlap };
    });
    return { charts, badgeContrast, overflow: document.documentElement.scrollWidth - innerWidth };
  });
  const stamp = { width, dark, zoom, ...metrics };
  console.log(JSON.stringify(stamp));
  if (zoom === 1 && (width === 375 || width === 1100)) {
    await page.screenshot({ path: path.join(output, `cards-${width}-${dark ? "dark" : "light"}.png`), fullPage: true });
  }
  assert.ok(metrics.overflow <= 1, "page overflows viewport");
  assert.ok(metrics.badgeContrast >= 4.5, "badge text contrast");
  for (const chart of metrics.charts) {
    assert.ok(Number.isFinite(chart.minContrast) && chart.minContrast >= 3, "series contrast on " + chart.tag);
    assert.ok(chart.count > 1 && chart.px >= 11.99, "legible tick labels required on " + chart.tag);
    assert.deepEqual(chart.overlap, [], "overlapping ticks on " + chart.tag);
  }
}

async function interactions(page) {
  for (const tag of ["balcony-power-history-card", "balcony-shade-profile-card"]) {
    const card = page.locator(tag);
    const summary = card.locator("#chart-data summary").first();
    const plot = card.locator("svg.plot");
    await plot.focus();
    await page.keyboard.press("ArrowRight");
    assert.ok(await plot.evaluate(el => el.matches(":focus-visible") && parseFloat(getComputedStyle(el).outlineWidth) >= 2));
    await summary.focus();
    await page.keyboard.press("Enter");
    await card.locator("table").first().waitFor({ state: "visible" });
    if (tag === "balcony-power-history-card") {
      const row = card.locator("tbody tr").filter({ hasText: "12:00" });
      assert.match(await row.textContent(), /62[.,]5 Wh \*/);
      assert.match(await row.textContent(), /500 Wh \*/);
      assert.match(await card.locator(".coverage").textContent(), /1 gemeldet.*0 vollständig/);
    }
    const data = await card.evaluate((el) => {
      const root = el.shadowRoot;
      const observer = new MutationObserver(() => {});
      observer.observe(root, { subtree: true, childList: true });
      const start = performance.now();
      for (let i = 0; i < 10; i++) el.hass = { ...window.testHass, states: structuredClone(window.testHass.states) };
      return { ms: performance.now() - start, mutations: observer.takeRecords().length,
        focus: root.activeElement?.tagName, open: root.querySelector("#chart-data").open };
    });
    console.log("10 updates", tag, JSON.stringify(data));
    assert.equal(data.focus, "SUMMARY");
    assert.equal(data.open, true);
    await card.locator("#chart-data summary").first().tap();
    assert.equal(await card.locator("#chart-data").first().evaluate(el => el.open), false);
  }
  const shade = page.locator("balcony-shade-profile-card");
  const power = page.locator("balcony-power-history-card");
  await page.evaluate(() => { window.scenario.mode = "denied"; });
  await shade.locator("#shade-module").selectOption("M2");
  await shade.locator("#shade-date").fill("2025-10-24");
  await shade.locator("#shade-date").press("Tab");
  await settle(page);
  assert.equal(await shade.locator("#shade-module").inputValue(), "M1");
  assert.equal(await shade.locator("#shade-date").inputValue(), "2025-10-26");
  assert.ok(await page.evaluate(() => window.scenario.changes.length >= 2));
  for (const mode of ["denied", "offline", "partial", "ok"]) {
    await power.evaluate(async (card, mode) => { window.scenario.mode = mode; await card._fetch(); }, mode);
    const result = await power.evaluate(card => ({ modules: card._modules.length, forecast: !!card._displayForecast(),
      table: card.shadowRoot.querySelector("table")?.textContent ?? "" }));
    assert.equal(result.modules, mode === "ok" ? 8 : mode === "partial" ? 1 : 0);
    if (mode !== "ok") {
      assert.equal(result.forecast, false);
      assert.ok(!result.table.includes("Südwest"));
    }
  }
  await power.locator("#power-forecast-issued").tap();
  await power.locator(".provenance").filter({ hasText: "2:17" }).waitFor({ state: "visible" });
  await power.locator("#power-forecast-live").tap();
  await shade.locator("#shade-compare").fill("2025-10-21");
  await shade.locator("#shade-compare").press("Tab");
  await shade.locator("#chart-data summary").first().tap();
  await shade.locator("table").filter({ hasText: "2025-10-21" }).waitFor({ state: "visible" });
  assert.deepEqual(await page.evaluate(() => window.scenario.unexpected), []);
}

async function checkSelectionTimeout(browser) {
  // Use a fresh context so the layout matrix keeps native timers and a
  // fixed date regardless of runner load. The service resolves, but the
  // corresponding entity never confirms the selection. Exercise both edges
  // of the production timeout without five seconds of real waiting.
  const page = await browser.newPage({ timezoneId: "UTC" });
  page.setDefaultTimeout(5000);
  await mount(page, true);
  const shade = page.locator("balcony-shade-profile-card");
  await page.clock.pauseAt(new Date("2025-10-26T14:11:00Z"));
  await shade.locator("#shade-module").selectOption("M2");
  const status = shade.locator("#shade-module-status");
  await page.clock.runFor(4999);
  assert.match(await status.textContent(), /(?:Warte auf|Waiting for) Home Assistant: M2/);
  await page.clock.runFor(1);
  assert.match(await status.textContent(), /nicht rechtzeitig bestätigt|did not confirm/i);
  assert.equal(await shade.locator("#shade-module").inputValue(), "M1");
  assert.deepEqual(await page.evaluate(() => window.scenario.unexpected), []);
}

async function checkSummaryCards(page) {
  const values = await page.evaluate(async () => {
    const ids = { projection: "sensor.projected", score: "sensor.score", health: "sensor.ac" };
    const projection = { state: "2.4", attributes: {
      date: "2025-10-26", measured_wh: 300, estimated_gap_wh: 50, remaining_wh: 2050,
      measured_until: "2025-10-26T13:45:00Z", as_of: "2025-10-26T14:10:00Z",
    } };
    const states = {
      [ids.projection]: projection,
      [ids.score]: { state: "unknown", attributes: { newest_scored_date: "2025-10-24",
        last_checked_day: { date: "2025-10-25", reason: "low_coverage" },
        dc_observed_hours: { latest: "2025-10-25", n: 7, expected: 9, mae_wh: 4.25, latest_quality: "sleep_consistent" } } },
      [ids.health]: { state: "355", attributes: {}, last_updated: "2025-10-26T14:07:00Z" },
    };
    const result = {};
    for (const display of Object.keys(ids)) {
      const card = document.createElement("balcony-forecast-summary-card");
      card.setConfig({ entry_id: "synthetic", display });
      document.body.append(card);
      function render(next, language = "de") {
        card.hass = { ...window.testHass, language, states: next };
        return card.shadowRoot.querySelector("section")?.textContent ?? "";
      }
      render(states);
      await new Promise(resolve => requestAnimationFrame(resolve));
      result[display] = render(states);
      result[display + "English"] = render(states, "en");
      if (display === "projection") {
        result.stale = render({ [ids.projection]: { ...projection, attributes: { ...projection.attributes, date: "2025-10-25" } } });
        result.gap = render({ [ids.projection]: { state: "unknown", attributes: { status: "internal_gap" } } });
      }
      result[display + "Denied"] = render({});
      card.remove();
      if (card.shadowRoot.textContent) throw new Error("summary content retained after disconnect");
    }
    return result;
  });
  for (const part of ["2.4 kWh", "300 Wh", "50 Wh", "2050 Wh", "13:45", "14:10"]) assert.ok(values.projection.includes(part));
  assert.match(values.projectionEnglish, /Measured/);
  assert.match(values.health, /3 min/);
  assert.match(values.score, /2025-10-24.*2025-10-25.*Tageslicht/);
  assert.match(values.score, /7 \/ 9.*4\.25 Wh.*Ruhezeit/);
  assert.match(values.scoreEnglish, /Verified DC hours.*inverter sleep/);
  assert.match(values.gap, /fehlt ein Intervall/);
  assert.doesNotMatch(values.stale, /2\.4|300 Wh/);
  for (const key of ["projection", "health", "score"]) assert.match(values[key + "Denied"], /Keine aktuellen Daten/);
}

try {
  const page = await browser.newPage({ viewport: { width: 375, height: 900 }, hasTouch: true, timezoneId: "UTC" });
  page.setDefaultTimeout(5000);
  await mount(page);
  for (const zoom of [1, 2]) for (const width of [375, 320, 768, 1100]) {
    for (const dark of [false, true]) await checkLayout(page, width, dark, zoom);
  }
  await checkLayout(page, 375, false, 1);
  await interactions(page);
  await checkSummaryCards(page);
  await checkSelectionTimeout(browser);
  assert.deepEqual(pageErrors, []);
  console.log("PASS Chromium: WS, keyboard, touch, permission changes, timeout, 4 widths, 2 themes, 100/200% CSS zoom");
} finally {
  await browser.close();
  await new Promise(resolve => server.close(resolve));
}
