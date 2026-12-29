# Observability dashboard

A Lovelace dashboard for Balcony Solar Forecast. The recommended installer
uses built-in cards and the two cards bundled with this integration, without a
separate HACS frontend installation. The manual YAML uses only built-in cards. It surfaces the v0.4 skill scoreboard, the
P10/P50/P90 uncertainty band, the learner/drift/degradation status, and a
best-effort shademap view (SPEC §15/§18.1).

The dashboard file is [`dashboards/balcony_solar_forecast.yaml`](../dashboards/balcony_solar_forecast.yaml).

---

## 1. Install

### 1a. One-click: the `install_dashboard` action (recommended)

The integration can build the whole dashboard for you, wired to **your**
install's real entity ids — no copy-paste, no hand-editing object-ids. You only
create the (empty) dashboard shell once:

1. In Home Assistant go to **Settings → Dashboards → ＋ Add dashboard → New
   dashboard from scratch**. Give it a title (e.g. *Balcony Solar*), an icon
   (`mdi:solar-power`), and — important — set the **URL** to `balcony-solar`
   (the URL field must contain a hyphen). **Create**, then leave it empty.
2. Go to **Developer Tools → Actions**, pick
   `balcony_solar_forecast.install_dashboard`, and **Perform action**. That's
   it — open the dashboard and it is fully populated.

**Re-run it any time** (e.g. after an integration update) to refresh the layout:
the action stamps a `bsf_managed` marker on the config it writes, so a re-run
overwrites its own previous output silently. It **will not** clobber a dashboard
you authored yourself — if the target already has content without that marker it
refuses unless you pass `overwrite: true`.

Optional fields:

- **dashboard** — the target dashboard's URL path (default `balcony-solar`); set
  it if you created the shell under a different URL.
- **entry_id** — only needed if you run multiple sites; omit for a single one.
- **overwrite** — set `true` to replace a hand-authored (non-managed) dashboard.

The response reports the target `dashboard`, the number of `views` and `cards`
written, and `missing_entities` — the keys of any entities not present yet (e.g.
sensors your site does not have), whose cards/rows were omitted so a
partial install still renders. The generated dashboard already embeds the
bundled shade-profile card (§4b) — no extra step.

> Needs storage-mode Lovelace (the default). A YAML-mode dashboard cannot be
> written by the action; use the manual copy-paste below instead.

### 1b. Manual alternative: raw-configuration copy-paste

If you prefer to paste the YAML yourself (or run YAML-mode Lovelace):

1. In Home Assistant go to **Settings → Dashboards**.
2. Click **＋ Add dashboard → New dashboard from scratch**. Give it a title
   (e.g. *Balcony Solar*) and an icon (`mdi:solar-power`), then **Create**.
3. Open the new dashboard, click the **pencil / Edit dashboard**, accept the
   "take control" prompt if shown.
4. Open the **three-dot menu (top right) → Raw configuration editor**.
5. **Delete** the placeholder content and **paste the entire contents** of
   [`dashboards/balcony_solar_forecast.yaml`](../dashboards/balcony_solar_forecast.yaml).
6. Click **Save**, then **✕ / Done**.

> The YAML defines a single `views:` entry. If you prefer to add it as one view
> inside an existing dashboard, paste only the item under `views:` into that
> dashboard's `views:` list instead of the whole file.

#### Entity-id assumptions (manual paste only)

The pasted YAML references the reference install's entity ids (device **Balcony
Solar Forecast**), e.g.:

| Purpose | Entity id |
|---|---|
| Forecast today kWh | `sensor.balcony_solar_forecast_energy_production_today` |
| Forecast daily-kWh MAE | `sensor.balcony_solar_forecast_daily_kwh_mae` |
| Forecast hourly MAE | `sensor.balcony_solar_forecast_hourly_mae` |
| Today P10 / P90 | `sensor.balcony_solar_forecast_energy_production_today_p10` / `_p90` |
| Measured site power (DC total) | `sensor.balcony_solar_forecast_measured_dc_power_total` |
| Measured site power (AC meter) | `sensor.balcony_solar_forecast_measured_ac_power` (only when a total-AC meter is configured) |
| DC model diagnostics | `sensor.balcony_solar_forecast_power_production_now_dc` / `sensor.balcony_solar_forecast_energy_production_today_dc` |
| Measured module power | `sensor.inverter_port_{1,2}_dc_power[_2.._4]` |

If your entity ids differ (multiple installs, renamed entities), fix the
`entity:` lines in the raw editor after pasting — or just use the one-click
action above, which resolves them for you. Any entity that does not exist yet
simply renders as *unknown* — the dashboard never errors on a missing one.

The scoreboard sensors (`daily_kwh_mae`, `hourly_mae`) only produce a value
after v0.4 is installed **and** at least one nightly scoreboard run has
completed. Until then they read *unknown*, which the cards render gracefully.

---

## 2. Configure the total-AC meter (optional, enables AC-vs-AC)

The main power/energy sensors report **AC** (behind the inverters) since Phase 2.
If you have a single meter for the whole site's AC output, point the integration
at it so the dashboard's *Forecast vs. measured* card becomes an honest
**AC-vs-AC** comparison and the DC→AC inverter efficiency η is calibrated against
real data (never load-bearing — the DC model and scoreboard are untouched).

1. **Settings → Devices & Services → Balcony Solar Forecast → three-dot menu →
   Reconfigure** (the AC meter is *structural* site config, so it lives in
   Reconfigure, not *Configure*).
2. Set **Total-AC meter (behind the inverters)** to your whole-site AC power
   sensor. Enable **Invert the AC meter sign** if your meter reports the fed-in
   balcony-solar power as a negative value.

That creates `sensor.balcony_solar_forecast_measured_ac_power` (only exists once a
meter is configured) and, once ~20 eligible hours have been folded, the learned η
appears in the `inverter_efficiency_learned` attribute of
`sensor.balcony_solar_forecast_power_production_now`. The one-click
`install_dashboard` action then wires the AC-vs-AC card automatically; in the
copy-paste YAML, replace the DC card with the commented AC card directly below
it. That switches both the forecast and measured entities to AC.

---

## 3. What the dashboard shows

This section describes the **generated** dashboard from the `install_dashboard`
action (§1a), which embeds the bundled custom cards. The copy-paste YAML (§1b)
deliberately stays **built-in cards only** — a per-module `history-graph` in
place of the power-history card and no custom cards — so it renders on a bare HA
without the bundled frontend resources.

Start on **Today** for the projected AC total. Check the measured share and
estimated gaps before using the remaining energy. **History** compares
production with the forecast, **Modules** shows shading and module detail,
and **Diagnostics** helps explain missing inputs and learning progress.
The power history resource also loads `custom:balcony-forecast-summary-card`.
It reads only the states visible to the signed-in user and shows the projection,
meter health or latest evaluation. Shared configuration contains no dynamic
server-side templates for these readings.
Your personal views stay as they are until you explicitly run the installer
against a dashboard. Use an empty target to keep them separate.

- **Skill scoreboard** (entities) — engine daily-kWh MAE and engine hourly MAE
  over the rolling window.
- **Forecast vs. measured (AC / DC power)** (history-graph) pairs the forecast
  and measurement on one W scale. With a total-AC meter the card uses
  `power_production_now` and `measured_ac_power`. The DC pair uses
  `power_production_now_dc` and `measured_dc_power_total`, the live sum of the
  configured per-module sensors. The generated
  DC comparison requires a meter on every panel. If
  neither pair is available, the graph can show a single AC or DC forecast.
- **DC model & inverter calibration (diagnostic)** (entities) — the model-internal
  **DC** forecast (`power_production_now_dc`, `energy_production_today_dc`), kept
  visible now that the main sensors report AC (the DC curve remains the
  learner/scoreboard ground truth). The AC-meter-calibrated inverter efficiency η
  rides as the `inverter_efficiency_learned` attribute of `power_production_now`,
  surfaced here as an attribute row (learned η, folded-sample count, applied
  value). Gated on the two DC diagnostic sensors existing.
- **Production per module (measured DC · forecast DC)** (bundled card — no HACS
  install) — an energy-dashboard-style chart: one **stacked hourly production bar
  per module** (M1…M8, coloured segments — measured **DC**) with a **dashed
  forecast line** (also **DC**: today's live `wh_period` model curve, past days
  the frozen issued `hourly_wh` curve, §18.4 — the served 15-min **AC** curve is
  available separately as the `wh_period_ac` attribute family, §14.4, but this
  card deliberately compares DC against DC); the title and the line's
  provenance caption with the actual issue time when available spell the
  shared DC basis and the line's origin out so the overlay is never misread.
  Hovering (or touching) shows a crosshair with every module's Wh **and the
  total** for that hour (§4c). It replaces the old messy 8-line measured-power
  history-graph. If the measured total is absent, the generator shows setup guidance.
  It never writes private module names or individual meter IDs into the dashboard.
  > The generated dashboard has **no** per-module `statistics-graph`. The card
  > above already charts daily Wh from the same module power sensors and
  > shows the forecast alongside each stacked bar. The copy-paste YAML in §1b keeps a `statistics-graph`
  > ("Measured mean DC power per module"), because on that built-ins-only path
  > the bundled card does not exist and it is the only per-module view. There it
  > charts `mean`: the `actual_entity` sensors are power sensors (W,
  > `state_class: measurement`), for which the recorder keeps mean/min/max and
  > no sum, so charting `sum` yields an empty card.
- **Today's forecast band** (entities) — P10 / P50 / P90 for today (SPEC §11.2).
- **Learners, drift & degradation** (entities) — source status, degraded flag,
  weather-image age, each learner's status, the applied intraday scalar, and
  both the corrected hourly drift MAE (magnitude) and corrected daily-energy
  bias (direction; positive = overforecast, negative = underforecast).
- **Correction error: magnitude & direction** (history-graph) — rolling 7-day
  hourly MAE and signed daily bias; the different aggregation bases are named
  explicitly despite their shared Wh unit.
- **Shademap** (markdown) — how to pull the learned transmittance table via
  `dump_shademap` and eyeball it against your site's known obstructions; see
  below.

---

## 4. Shademap (learned shade transmittance)

The slow learner's per-channel polar map of beam transmittance τ over
(sun-azimuth × elevation × half-year) is **not** exposed as a sensor
attribute — it lives in the `dump_shademap` service response. The dashboard
therefore documents it rather than plotting it, and shows the shademap
**learner status** (active/frozen, bin count) in the *Learners* card.

To pull the full polar table:

1. **Developer Tools → Actions** (Services).
2. Action `balcony_solar_forecast.dump_shademap`, enable **Return response**,
   **Perform action**.
3. Each channel returns a list of bins `{az_deg, el_deg, tau, n}` (sun-azimuth
   0 = North internal). A richer polar/heatmap plot can be rendered offline
   from that JSON (e.g. a small script or a notebook), or fed to a custom card
   if you later install one.

Eyeball the learned τ against the known obstructions (SPEC §7.8):

- **East hill** — reduced τ at low elevation, sun-azimuth ~60–100° (morning),
  all channels.
- **Building wall** — τ → 0 above the edge for the **south** modules M4/M8 at
  sun-azimuth ~205–218° (early-afternoon beam collapse).
- **Trees** (seasonal) — reduced τ on M4 (strong, ~−15–17 % leafed) and M8
  (weak, ~−4 %) at sun-azimuth ~135–175°, elevation ~30–45°.

---

## 4b. Shade profile diagram (sun path vs. learned shading)

A per-date, per-module picture of the shading: the **sun path** for a chosen
date (elevation over azimuth) with the **currently-learned** beam transmittance
τ coloured along it, plus the learned and static **horizon lines**. It answers
"on *this* date, where along the sun's path is *this* module shaded, and how
much?" — the interactive companion to the `dump_shademap` polar table.

Three integration-owned entities drive it (device **Balcony Solar Forecast**):

| Entity | Purpose |
|---|---|
| `select.balcony_solar_forecast_shade_profile_module` | pick the module/plane |
| `date.balcony_solar_forecast_shade_profile_date` | pick the date to visualise |
| `sensor.balcony_solar_forecast_shade_profile` | state = shaded fraction of daylight (%); the curve arrays are its attributes |

The **date** always defaults to **today** (it is not remembered across
restarts, so the diagram re-opens on the current day), and the **module**
defaults to a **front-facing plane** (the orientation the most modules share,
e.g. the reference site's 115° module `M2`); a manual module pick is remembered.

The **module select** and the **date picker** appear on the built-in dashboard
(the *Shade profile* cards) together with the shaded-fraction state — no custom
card needed for those. The sensor's attributes carry the plottable arrays,
excluded from the recorder like the energy-curve dicts:

- `azimuth`, `sun_elevation`, `transmittance`, `time` — one entry per daylight
  sun-path sample (transmittance is the *effective* beam τ the forecast applies
  there: the static config horizon blended with the learned shademap);
- `sample_n` — one entry per sun-path sample: the pooled shademap-bin sample
  count (learned *evidence*) behind that sample's τ (`0` = static prior only);
- `horizon_azimuth`, `static_horizon`, `shade_horizon` — the config horizon and
  the learned shade horizon (elevation below which the beam is mostly blocked)
  on an azimuth grid over the day's daylight span.

### The chart (bundled card — no HACS install)

The diagram now ships **with the integration** as a self-contained custom card
— no HACS frontend install and no YAML snippet. If you installed the dashboard
via the one-click `install_dashboard` action (§1a), this card is **already
embedded** (wired to your three shade-profile entity ids) — nothing more to do.
To add it to another dashboard by hand: the integration serves the card's
JavaScript and, in storage-mode Lovelace, auto-registers it as a dashboard
resource, so it appears directly in the card picker:

1. Open your dashboard → **Edit dashboard** → **＋ Add card**.
2. Pick **"Balcony Shade Profile"** from the card list (type *shade* to filter),
   then add it. A live preview renders straight away.
3. Pick a module + date in the card's own header controls; the chart redraws.
   Reading it: the yellow line is the sun's elevation, the dots recolour green →
   amber → red as the learned τ falls (free → partial → shaded), the grey area
   is the learned shade horizon and the thin dashed grey line the static
   configured horizon. The x-axis is the sun azimuth (90° = East, 180° = South,
   270° = West).

The x-axis is now fixed to the site's whole-year daylight azimuth span (both
solstices), so the sun path stays comparable as you step through dates instead
of rescaling with the season, and hovering (or touching) the chart snaps a
crosshair to the nearest sun-path point and shows a readout line with its time,
azimuth + compass direction, shading % (τ) and elevation.

Two more comforts sit in the card header. **Confidence**: each sun-path dot is
now *sized* by how much the shademap has actually learned at that sun position —
a small hollow ring means "static prior only" (no learned evidence yet), a
filled dot grows with the pooled sample count and saturates once the bin is well
trained, so you can tell a confidently-learned shadow from an unlearned guess at
a glance (the hover readout adds `· n=<count>`). **Compare**: a card-local
"Compare" date picker overlays a *second* date's sun path as a dashed line with
hollow τ rings (its shade horizon is left off to keep the plot readable); a
legend line names both dates and the crosshair readout appends the comparison's
shading at the same azimuth (`· vs <date>: <shading>% (τ …)`). The comparison
lives entirely in the card — it never changes the shared date entity — and
follows the module you pick; the × button clears it. It is powered by a new
read-only action, `balcony_solar_forecast.get_shade_profile`, which returns the
diagram's curve arrays for any module/date without touching the live selection.

The card auto-discovers the three shade-profile entities above, so the default
YAML is simply `type: custom:balcony-shade-profile-card`. Optional
keys are `entry_id`, `sensor`, `module_select`, `date_entity`, `title` — set them only to pin
a specific device's entities (e.g. multiple installs). It changes no state
except through the module/date controls.

> **YAML-mode Lovelace only.** Auto-registration needs storage-mode Lovelace
> (the default). If your dashboards are configured in YAML, the integration logs
> the resource URL on start; add it once yourself:
>
> ```yaml
> lovelace:
>   resources:
>     - url: /balcony_solar_forecast/frontend/shade_profile_card.js?v=<version>
>       type: module
> ```
>
> The logged URL already carries the current integration version as the
> `?v=<version>` cache-buster (the integration stamps it automatically) — copy
> the line the log prints rather than a fixed version.

### Alternative: the ApexCharts card (HACS)

The same picture can also be drawn by the HACS `apexcharts-card` from an opt-in
snippet, if you prefer it over the bundled card:

1. Install **`apexcharts-card`** via HACS → Frontend.
2. Add a **Manual** card and paste
   [`dashboards/shade_profile_apexcharts.yaml`](../dashboards/shade_profile_apexcharts.yaml).
3. Pick a module + date; the chart redraws. Reading it: the yellow line is the
   sun's elevation; the dots recolour green → amber → red as the learned τ falls
   (free → partial → shaded); the grey area is the learned shade horizon and the
   thin grey line the static configured horizon. The x-axis is the sun azimuth
   (90° = East, 180° = South, 270° = West).

The snippet reads only the three entity ids above; adjust them if your entity
ids differ. It changes no state.

---

## 4c. Power history (hourly production per module)

The messy 8-line *Measured DC power per module* history-graph is replaced by a
second bundled card, modelled on the Home Assistant **Energy dashboard** chart:
one **stacked production bar per complete UTC hour**, split into a coloured
segment per module (M1…M8, in config order), overlaid with a **dashed forecast
line** (today's forecast Wh per hour). Hovering (or touching) the chart snaps a
crosshair to the hovered hour column and shows a floating readout panel listing
each module's Wh for that hour, the **Total** (bold), and the **Forecast** Wh —
so you can read the exact per-module contribution and the site total at a glance.

It reads two integration-owned entities (device **Balcony Solar Forecast**),
auto-discovered from the entry-scoped entity registry when not configured:

| Entity | Purpose |
|---|---|
| `sensor.balcony_solar_forecast_measured_dc_power_total` | the entry for permission-checked module discovery and measurement history. The card shows only channels the signed-in user can read |
| `sensor.balcony_solar_forecast_energy_production_today` | the 15-min forecast `wh_period` attribute, aggregated to the same UTC hours for the dashed line |

Each closed five-minute interval contributes its mean DC power in watts
divided by twelve. The card counts an hour as complete only when all twelve
intervals are recorded for every displayed module. A measured zero counts.
A missing, repeated or implausible interval contributes no energy.
The production window excludes unreported night hours before and after the
period of measured or forecast production.

In the table and chart readout, `*` marks a partial sum. A full-period forecast
covers more time than a partial measurement. When only an hourly Recorder
mean remains, `≈` marks the estimate and any sum that includes it. Five-minute
coverage is unknown in that case. A dash means no usable value was available.

Labels show each interval’s start in site time, including minutes when needed.
For example, in Kolkata the 10:00–11:00 UTC bar starts at 15:30 local time.
If local midnight cuts through a UTC hour, neither day includes that hour.
The week view marks affected measurements as partial totals (`*`) and omits
the full-day forecast marker because the intervals would differ.
The `balcony_solar_forecast/measurement_history` command checks access
to both the total and the individual sensors. It refreshes on load and
every five minutes, even for past days and weeks. This refresh checks
access again without changing the saved forecast. If you see only part
of the site, the card omits the whole-site comparison. Missing
statistics can mean a new sensor has yet to record its first complete
five-minute interval. Check its power unit, statistics support and permissions.

**Day / week navigation.** A header `◀ [label] ▶` steps the selected day (label:
*Today* / *Yesterday* / the local date), and ▶ is disabled once you are back at
today. A **Day | Week** toggle switches to a **week view**: seven stacked
day-bars of daily production per module (summing the same hourly DC energy
as the day view), the window ending at the selected day and stepping by
seven days. The selection lives in the card only — it is never persisted.

**Reading an archived curve.** Today starts with the latest forecast.
Use the day view's forecast selector to check the original overnight issue
when the measurements cover the same site.
Earlier days show the original output from `get_issued_forecast` in the
90-day archive. The caption uses the actual issue time in the site timezone.
The nightly job is scheduled around 01:30. Neither the schedule nor the
card's refresh time tells you when the forecast was issued. A blank day
before the first capture is expected. For newer gaps, check the last
successful weather update and the nightly run in Diagnostics. A failed
lookup can be retried after reconnecting.

**Forecast in the week view.** A short **dashed segment** marks each
comparable day's forecast total. Past days require a complete **issued**
daily sum from the archive. Today requires a live `wh_period` value for
every quarter-hour of the current site day. Missing or incomplete forecasts
leave a gap. The
hover panel gains a **Forecast** row (the day's total, or "—" on a gap day). The
per-day lookups run concurrently. Refreshes can reuse confirmed snapshots
and missing days while the same week and authorized measurement sources
remain active. Navigating back to a week rechecks access and can trigger
fresh archive requests. Failed requests show an error note and retry on
the next refresh or visit.

If you installed the dashboard via the one-click `install_dashboard` action
(§1a), this card is **already embedded** (wired to your two entity ids). To add
it to another dashboard by hand, the integration serves the card's JavaScript
and (storage-mode Lovelace) auto-registers it, so it appears in the card picker:

1. Open your dashboard → **Edit dashboard** → **＋ Add card**.
2. Pick **"Balcony Power History"** from the card list (type *power* to filter),
   then add it. A live preview renders straight away.

The default YAML is simply `type: custom:balcony-power-history-card` (both
entities auto-discovered). Optional keys — `entry_id`, `total_sensor`, `forecast_sensor`,
`title`, and `hours_forecast` (set `false` to hide the dashed forecast line) —
set them only to pin a specific device's entities (e.g. multiple installs) or
tweak the look. It changes no state.

> **YAML-mode Lovelace only.** Auto-registration needs storage-mode Lovelace
> (the default). If your dashboards are configured in YAML, the integration logs
> the resource URL on start; add it once yourself:
>
> ```yaml
> lovelace:
>   resources:
>     - url: /balcony_solar_forecast/frontend/power_history_card.js?v=<version>
>       type: module
> ```
>
> The logged URL already carries the current integration version as the
> `?v=<version>` cache-buster (the integration stamps it automatically) — copy
> the line the log prints rather than a fixed version.

---

## 5. Notes

- Every card in the **manual YAML alternative** is a built-in Lovelace card (`markdown`, `entities`,
  `history-graph`, `statistics-graph`, `gauge`). No HACS frontend resources are
  required. A pure test
  ([`tests/core/test_dashboard_yaml.py`](../tests/core/test_dashboard_yaml.py))
  asserts the YAML parses, uses only built-in card types, and references the
  load-bearing entities.
- `history-graph` shows recorder history; `statistics-graph` shows long-term
  statistics (LTS). Modules must have `state_class` (they do — LTS since
  2024-07) for the statistics graph to have data.
- Changing the main module or date in the shade profile updates the shared
  Home Assistant selection for this installation. Other viewers see the change.
  The comparison selection stays local to the card. Neither selection controls loads.


## 6. Site selection, time and accessible values

For multiple sites, set `entry_id` or an explicit integration sensor from which
its entry can be inferred. All discovered controls and read-service requests
use that same entry. Ambiguous defaults show a setup hint. Generated dashboards
already pass the correct entry ID. Discovery survives state pushes and detached
cards; failed lookups can retry after reconnect.

The Power History calendar uses HA's configured timezone even if the browser
is abroad. Spring/autumn clock changes produce 23/25 distinct hourly buckets.
Repeated autumn hours carry their UTC offset in the hover and detail table.
On error, old measurements disappear. A technical failure can retain the
last successful time for the same access context. A change of user clears it. Navigating to another period clears previous bars.

Both cards offer **Values as a table** below the chart, using native keyboard-
accessible disclosure and table markup. Controls have associated labels and
selected toggle states are exposed to assistive technology.

Shared local modules own discovery/services, site calendar arithmetic and
accessible controls. Cards propagate their resource URL's version query to all
module imports. These files need no additional Lovelace resource entries.

### DC-Wertung bei schlafenden Wechselrichtern

Die Tagesansicht der Leistungskarte prüft die Stunden zwischen der ersten
und letzten positiven Messung oder vergleichbaren Prognose. Das normale
Abschalten der Wechselrichter in der Nacht erzeugt so keine Warnung.
Bei Lücken innerhalb dieses Fensters lohnt sich ein Blick auf die
aufgeführten Module. Die Uhrzeit der aktuellen Kurve bezeichnet die
Berechnung, bei der Nachtprognose die archivierte Ausgabe.

Meldet die Tagesprojektion `unexpected_dark_ac`, hat die Anlage im Dunkeln
mindestens 15 Minuten lang scheinbar Strom erzeugt. Prüfe Vorzeichen und
Messpunkt anhand der Wechselrichterwerte, insbesondere bei gleichzeitigem
Laden. Die Integration zeigt die gemessene Leistung weiter an und setzt
die Projektion für diesen Tag aus. Kein pauschaler Offset wird abgezogen.

Die Diagnosekarte zeigt die belegten DC-Stunden und ihren mittleren
absoluten Fehler auch dann, wenn die vollständige Tageswertung aussteht.
Die erste Zahl zählt Stunden mit vollständigen Messungen aller zugeordneten
Module. Die zweite Zahl nennt die erforderlichen Stunden der geprüften Tage.
Der Tages-MAE-Sensor enthält im Attribut `dc_observed_hours` auch den
Zeitraum der Auswertung. Der bisherige Tageswert bleibt streng.

Für einen einzelnen abgeschlossenen Tag können Administratoren unter
**Entwicklerwerkzeuge → Aktionen** eine lesende Nachprüfung aufrufen.

```yaml
action: balcony_solar_forecast.review_dc_day
data:
  date: "2026-12-25"
```

Bei mehreren Anlagen zusätzlich `entry_id` auswählen. Die Antwort unter
`result` enthält in `modules` die fehlenden UTC-Stunden und die Belege
der Randphasen. `sleep_consistent` bezeichnet einen zu den übrigen Messungen
passenden Schlafzustand. Die separate Schätzung `estimated_day_wh` kann erst
nach dem nächsten Aufwachen bestätigt werden. Bei `internal_gap` fehlen
Messintervalle innerhalb der Betriebszeit. Bei `unverified_edges` reichen
die Randbelege nicht aus. Dann die betroffenen Ports im Recorder prüfen.
Fehlen historische Belege, bleibt die Auswertung eingeschränkt.

Im Diagnosedownload dokumentiert `shadow_trial.wall_phases` die gemeinsamen
Viertelstunden von M4 und M8 vor, während und nach dem Übergang zur Hauswand.
Nur ab Einführung dieser Archivierung stehen die Werte zur Verfügung.

## Wie gut war die Prognose?

Für die Tagesansicht genügt die Power-History-Karte. Für die genauere
Prüfung stehen zwei nur lesende Adminaktionen zur Verfügung.

### Änderungen der Tagesprognose

Öffne in der Tagesansicht der Power-History-Karte **Änderungen der
Tagesprognose**. Dort siehst du die zuletzt gespeicherte Änderung gegenüber
der Nachtprognose sowie alle verfügbaren Zwischenstände. AC und DC stehen
getrennt in kWh. Die Zahl in Klammern gibt die Änderung seit dem jeweils
vorigen Eintrag an. Die Uhrzeit gilt für den Anlagenstandort.

Die Hinweise zeigen, ob sich Wetterdaten, Lernstand oder beide geändert
haben. Wählt das Wetter nur eine andere bereits gelernte Korrektur aus,
erscheint der Wetterhinweis. Wie viel jede Eingabe beigetragen hat, lässt sich daraus nicht
ablesen. Fehlen die Belege, erscheint „Grund unbekannt“. Bei älteren
Archiven kann der Verlauf erst mit der ersten gespeicherten Folgeausgabe
beginnen. Die Tagesprognose kann von der Summe der Viertelstunden abweichen,
weil die kurzfristige Korrektur nur in der Verlaufskurve steckt.

Für Automationen liefert `get_issued_forecast` mit `include_history: true`
die Liste `daily_revisions`, sofern Tageswerte vorliegen.

### Einen AC-Tag prüfen

In Home Assistant unter **Entwicklerwerkzeuge → Aktionen → AC-Tag prüfen** ein abgeschlossenes lokales Datum wählen. Die Aktion ist für Administratoren verfügbar. Bei mehreren Anlagen zusätzlich den Konfigurationseintrag angeben.

```yaml
action: balcony_solar_forecast.review_ac_day
data:
  date: "2026-09-08"
```

Unter `result.hourly` stehen die ursprünglich ausgegebene AC-Prognose und die erneut aus dem Recorder gelesene Anlagenmessung in Wh. Der Tagesfehler ist Prognose minus Messung. `stored_score` zeigt eine noch gespeicherte Wertung. Auch ohne archivierte Prognose können ein gespeicherter Score und ein Trainingsbeleg noch vorhanden sein. Eine Lücke oder abgelaufene Fünfminutenstatistiken können verhindern, dass sich diese Wertung heute erneut belegen lässt. `calibration` weist belegte Lernbeiträge und die heute prüfbaren AC/DC-Paare separat aus.

Optional im Einrichtungsassistenten pro Wechselrichter dessen AC-Ausgangsleistung angeben. Bei einer bestehenden Anlage im erweiterten Standortobjekt das Feld `ac_actual_entity` der jeweiligen Gruppe ergänzen. Geeignet ist ein eigener, bei Erzeugung positiver Leistungssensor in W oder kW. Den Anlagenzähler weiterhin separat angeben.

`inverters.paths.site_minus_inverter_wh` zeigt, wie viel mehr oder weniger der Anlagenzähler auf gemeinsamen Intervallen meldet als alle Wechselrichter zusammen. Der Wert −8 Wh bedeutet, dass der Anlagenzähler 8 Wh weniger erfasst hat. Unter `with_dc` lassen sich beide AC/DC-Verhältnisse auf denselben Intervallen vergleichen. Abweichungen können auch an der Messung oder Gerätefirmware liegen. Schlafende Geräte und Messlücken erzeugen keine künstlichen Nullwerte. Die Prüfung verändert weder Lernwerte noch Prognose.

### Prognosefehler nach Vorlauf vergleichen

Aktiviere das Scoreboard und ordne jedem Modul einen eigenen DC-Leistungssensor
zu. Im Diagnosedownload zeigt `forecast_leads` die letzten 14 abgeschlossenen
Tage. Vergleiche bei `leads` zunächst `common_targets`. Dort haben alle sechs
Vorläufe dieselben Viertelstunden vorhergesagt. Die Vorläufe sind Mindestwerte.
Bei 15 Minuten liegt die Ausgabe 15 bis knapp 30 Minuten vor Messbeginn.

- `raw_wh` ist die Rohprognose, `day_ahead_wh` die langsam korrigierte Prognose
  und `served_wh` die ausgegebene Prognose, jeweils in Wh pro Viertelstunde.
- `mae_wh` misst den mittleren absoluten Fehler. Positiver `bias_wh` bedeutet
  Überschätzung. `wape_pct` bezieht die absolute Abweichung auf den Ertrag.
- `matched` zählt Messpaare. `coverage_pct` bezieht sie auf die geplanten
  Tageslichtintervalle erfasster Tage. Prüfe deshalb auch die Tagesliste.
  Ein schlafender Wechselrichter liefert keine Nullmessung.

Für einen längeren Vergleich regelmäßig abgeschlossene Tage exportieren.
Der Puffer umfasst 45 Zieltage einschließlich schon angelegter Folgetage.
Beim Abschalten des Scoreboards pausiert die Erfassung. Die Aktion liest
vorhandene Daten und kann eine fehlende Prognose nicht nachträglich erzeugen.

```yaml
action: balcony_solar_forecast.review_forecast_leads
data:
  date: "2026-09-08"
```

Speichere die Antwort oder ihren `result`-Inhalt als `2026-09-08.json` in
einem privaten Verzeichnis je Anlage. Die Daten enthalten Zeitreihen und
können Rückschlüsse auf die Anlage zulassen. Keine Dateien veröffentlichen.
Starte im Projektverzeichnis beispielsweise

```sh
python -m scripts.validation.forecast_leads /pfad/zum/privaten/archiv --start 2025-09-09 --end 2026-09-08
```

Das Werkzeug prüft bis zu 365 Tage einschließlich beider Grenzen. Es weist
fehlende Tage aus und trennt Versionen, Modellverträge, Konfigurationen,
Messquellen und Zeitzonen. `persistence` vergleicht die bisherige Ausgabe mit
Varianten auf Basis der Gesamtabweichung, des robusten Panelverhältnisses
und des Panelverhältnisses mit Wetterklasse. Sein `wape` ist ein Anteil.
0,10 bedeutet 10 %. Die Varianten verwenden nur Eingaben, die damals vorlagen.

Bereits vorhandene Originalprognosen eignen sich auch vor Ablauf eines Jahres
für einen rückblickenden Vergleich. Ältere Stundenarchive ohne diese
Vorlaufdaten erlauben nur die dort belegten Zeitfenster. Eine Freigabe
erfordert eine unabhängige Testperiode und die [Kriterien aus §21](SPEC.md).
Keine der Prüfungen verändert das aktive Modell.
