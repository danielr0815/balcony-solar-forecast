# Balcony Solar Forecast: quickstart

A Home Assistant custom integration for multi-orientation balcony PV. It
fetches irradiance from Open-Meteo and computes a local forecast, optionally
learning from individual DC power measurements. The installed release version
is shown by HACS; development changes listed as Unreleased are not installed yet.

## Install and configure

1. In HACS add `danielr0815/balcony-solar-forecast` as a custom integration
   repository, download the integration, then restart Home Assistant.
2. Add **Balcony Solar Forecast** in Settings → Devices & services.
3. Choose **Guided setup**, check the HA location and name the installation.
   Add panels one at a time, with their inverter group and optional DC sensors.
   The initial 400-Wp, 30°, south-facing/open-sky values are editable starting
   values. Panels sharing an inverter use the same group name and limits.
4. Enter each panel's rated watts, azimuth (north 0°, east 90°, south 180°,
   west 270°), tilt (horizontal 0°, vertical 90°), and inverter group/AC limit.
   Review the panels and groups before creating the entry. Select the advanced
   editor on the review screen to add known walls or other obstructions.
   Your entered panels remain intact. Open sky is only a starting assumption.
5. DC sensors are optional. Each panel needs a distinct **power** source in W
   or kW. Energy sensors in Wh/kWh and one shared source assigned to multiple
   panels are unsuitable. The forecast also works without measurement sensors.
   An optional total AC power meter supports inverter-efficiency calibration.

On the review screen you can correct one panel or remove it and keep
the others. Choose an existing inverter to share its AC limit and efficiency.
If the AC meter reports −350 W while generating 350 W, enable
sign inversion during setup (`ac_actual_invert`). Leave it off for +350 W.
Forecasts start after the first usable weather response. Allow at least
one completed hour for Recorder statistics and a nightly run for the first
archived forecast.

To install the dashboard, create an empty storage dashboard with the URL path
`balcony-solar`, then run `balcony_solar_forecast.install_dashboard` under
**Developer tools → Actions**. See [Dashboard §1a](DASHBOARD.md#1a-one-click-the-install_dashboard-action-recommended)
for other paths and multiple installations. Open **Today** for the expected AC yield, **History**
to check measurements, **Modules** to inspect shading and **Diagnostics**
to investigate missing readings.

Example site object (the flow applies your chosen location):

```yaml
latitude: 0.0
longitude: 0.0
planes:
  - name: Panel 1
    azimuth_deg: 180
    tilt_deg: 30
    wp: 400
    # actual_entity: sensor.your_panel_dc_power
    horizon: []
groups:
  - name: Inverter 1
    plane_names: [Panel 1]
    ac_limit_w: 800
```

Use your real location in the form; the zeros above are placeholders.

## Read the forecast

Main energy/power sensors are **AC**. Per-panel measurement and learning use
**DC**; compare like with like. Day-ahead total, produced energy and remaining
energy are different quantities. Missing/unavailable data must not be read as
zero. Learning needs closed days with complete usable statistics; missing,
frozen or implausible sources quarantine a training day.

A cold empirical band is not evidence of high confidence. Quantile evidence
needs multiple days and enough samples; the point forecast is not automatically
an empirical median. Observational panel/weather diagnostics report common
changes and ambiguity, never a measured cloud percentage. They do not change
the forecast or learning.

Synthetic dashboard previews: [mobile](images/cards-synthetic-mobile.png) and
[desktop](images/cards-synthetic-desktop.png). These show missing data and partial
learning deliberately; they contain no live installation data. Regenerate with
`scripts/validation/browser_cards.mjs`.

## Rename a panel without losing learning

In the advanced site editor, keep each plane's `name` and group `plane_names`
unchanged and set `display_name`, for example `name: M1` and
`display_name: South balcony`. Labels must be unique. The displayed name can
change while measurements, archives, shading and selection stay attached to M1.
Legacy configurations work unchanged and need no migration.

## Update, recovery and support

Install regular releases through HACS and restart/reload as instructed. Keep a
private copy of your site configuration before geometry changes. Diagnostics
redact location and are not a configuration backup. [Bootstrap](BACKFILL.md)
has a dry run; review it before importing. Existing learner rollback actions
restore recorded learner state, not installed software.

If an update fails, choose the previous release in HACS and restart. New optional
archive fields may not survive a downgrade; established learner data remains
backward compatible. Report reproducible failures using the issue form, with
release/HA version, minimal site shape and redacted diagnostics. Never attach
HA tokens, browser profiles, raw private location exports or login data.

Contributors: [CONTRIBUTING.md](../CONTRIBUTING.md),
[architecture and glossary](ARCHITECTURE.en.md), [SPEC](SPEC.md) (German contract).

Code is [MIT licensed](../LICENSE). Weather data is provided by
[Open-Meteo](https://open-meteo.com/); its data attribution and licence are
separate from the integration's code licence. Preserve provider attribution
when sharing datasets and include each dataset's own provenance/licence.

### Check a day with missing DC readings

The dashboard shows matched DC hours separately from the strict whole-day
score. In Developer Tools → Actions an administrator can run
`balcony_solar_forecast.review_dc_day` with a closed local `date` (YYYY-MM-DD)
and, for multiple sites, `entry_id`. This read-only report compares archived
forecasts with Recorder data. Check `modules` for missing UTC hours.
`sleep_consistent` requires matching inverter transitions and port counters
through the next wake-up. Its optional day estimate never trains the model.
The diagnostics download groups new M4/M8 quarter-hour comparisons by wall
phase and integration version under `shadow_trial.wall_phases`.

### Check revisions, AC meters and forecast lead times

Expand the revision history in the daily Power History view to see changes
in AC and DC energy and which inputs changed. Administrators can run
`review_ac_day` for a closed local date. An optional positive AC power
sensor per inverter group enables a comparison against the site meter.
With the scoreboard enabled, `review_forecast_leads` exports one closed
day of DC predictions and matched observations. Keep exports private and
save them regularly for longer studies. The local buffer holds up to 45
target dates including future dates. See the [German guide](DASHBOARD.md#wie-gut-war-die-prognose).
