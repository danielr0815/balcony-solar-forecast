"""Home-Assistant-free learner-bootstrap core (SPEC §12.4).

The math that turns ~2 years of history into a warm start for the two learning
layers (day-ahead RLS bias + geometric shademap) plus the quantile relerr ring.
This module is PURE: it imports nothing from ``homeassistant`` and does NO
network I/O — data beschaffung (Open-Meteo Previous-Runs + HA WebSocket LTS) is
ENTKOPPELT and lives in the callers:

  * ``scripts/backfill.py`` — the DEV-machine CLI wrapper (aiohttp fetch +
    long-lived token), and
  * the in-process ``balcony_solar_forecast.run_bootstrap`` HA action (recorder
    statistics, no token).

Both fetch their own ``HourlyWeather`` records + per-module hourly actuals and
hand them to :func:`accumulate_days` / :func:`build_bootstrap_json` here, so the
reconstruction / bootstrap MATH is defined once and both paths emit the SAME
bootstrap dict.

The reconstruction re-runs the repo's ``core/`` physics (the SAME the live
engine runs) at the hour midpoint, treating the resulting instantaneous DC power
as the hour's mean (hourly-mean semantics). This is deliberately coarse — the
sub-hour geometry the live 15-min path sees is lost — which is exactly why the
backfilled shademap bins get their ``n`` capped (SPEC §12.5): live data overrides
them quickly.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

from .. import const
from . import bias as bias_mod
from . import clearsky, electrical, horizon, plane_physics, solpos
from . import quantiles as quantiles_mod
from . import shademap as shademap_mod
from .daylight import daylight_hour_keys
from .learning_inputs import hour_crosses_horizon, snow_blocks_geometry
from .measurement_quality import (
    dc_power,
    frozen_hourly,
    frozen_nonzero,
    production_collapsed,
)
from .types import (
    BiasCell,
    BiasState,
    PlaneConfig,
    QuantileState,
    ShademapBin,
    ShademapState,
    SiteConfig,
)

_LOGGER = logging.getLogger(__name__)


# ===========================================================================
# Pure data structures for the reconstruction (HA-free, testable).
# ===========================================================================


BOOTSTRAP_TRAINING_PROVENANCE = "training_provenance"
BOOTSTRAP_LEARNERS = ("shademap", "bias", "quantile")
BOOTSTRAP_WEATHER_SOURCES = frozenset({
    "as_issued", "analysis_fallback", "day1_radiation_unverified_context",
    "day1_partial_context", "unknown",
})


def _weather_source(record: HourlyWeather) -> str:
    return record.weather_source if record.weather_source in BOOTSTRAP_WEATHER_SOURCES else "unknown"


@dataclass(frozen=True)
class HourlyWeather:
    """One reconstructed hourly weather record (as-issued or analysis).

    All irradiance in W/m^2 (hourly mean), temperature in deg C. ``start`` is
    the tz-aware UTC hour start. Context fields default to neutral so a partial
    provider payload still reconstructs the physics.
    """

    start: datetime
    ghi: float
    dni: float
    dhi: float
    temp_c: float
    cloud_low: float = 0.0
    cloud_mid: float = 0.0
    cloud_high: float = 0.0
    visibility_m: float | None = None  # None == unknown (never fog), NOT 0 m
    snow_depth_m: float = 0.0
    weather_source: str = ""
    missing_context: tuple[str, ...] = ()


def weather_provenance(records: list[HourlyWeather]) -> dict:
    """Summarize the origin of the weather actually supplied to reconstruction."""
    sources = Counter(record.weather_source or "unknown" for record in records)
    missing = Counter(field for record in records for field in record.missing_context)
    return {"weather_source": next(iter(sources)) if len(sources) == 1 else ("mixed" if sources else "none"),
            "hours_by_weather_source": dict(sources), "hours_missing_context": dict(missing)}


def add_recorder_mean(bucket: dict[str, float], hour: str | None, mean: object) -> None:
    """Keep a damaged reading visible to the whole-day quality gate."""
    if hour is None or mean is None:
        return
    value = dc_power(mean)
    # An internal NaN survives subsequent rows for this hour and is rejected
    # before any learner mutates. None above is an absent recorder statistic.
    bucket[hour] = math.nan if value is None else bucket.get(hour, 0.0) + value


def add_recorder_hour(
    mean_wh: dict[str, float], max_w: dict[str, float] | None,
    hour: str | None, row: dict,
) -> None:
    """Retain the original energy-label semantics and an independent peak."""
    mean = row.get("mean")
    if hour is None or mean is None:
        return
    duplicate = hour in mean_wh
    add_recorder_mean(mean_wh, hour, mean)
    if max_w is None:
        return
    if duplicate:
        # A sum of duplicate hourly mean rows has no corresponding maximum.
        max_w.pop(hour, None)
        return
    peak = dc_power(row.get("max"))
    if peak is not None and peak >= mean_wh[hour]:
        max_w[hour] = peak


@dataclass(frozen=True)
class PlaneHourReconstruction:
    """Per-plane modeled split for one hour (mirrors PlaneHourlyModeled cells).

    ``beam_wh`` is the **UNGATED** modeled DC energy (Wh) from beam+circumsolar
    POA — i.e. the beam that would arrive with a CLEAR horizon (static tau = 1).
    This is deliberate: the shademap learns a beam-referenced transmittance
    ``T = (P_measured − P_diffuse) / P_beam`` that **replaces** the static
    horizon tau of the bin (SPEC §9.1), so the reference beam must be the
    un-attenuated geometric beam — otherwise a shaded bin (static tau ~ 0)
    would have ~0 modeled beam, fail the beam-share gate, and never learn the
    very shade it exists to capture.

    ``diffuse_wh`` is the SVF-gated diffuse(iso)+ground DC energy — the real
    diffuse floor the panel sees (the diffuse is not what the shademap learns).

    ``gated_total_wh`` is the modeled DC energy WITH the static horizon beam
    gate applied (what the RAW engine issues); together with the ungated split
    it reconstructs the static prior. Day-ahead is trained against the
    walk-forward pre-day SLOW-only curve derived from that split. ``ghi`` is the horizontal GHI, ``kc`` the clear-sky
    index at the hour's sun position; sun az/el + ``beam_share`` (ungated) drive
    the quasi-clear gate + bin key.
    """

    beam_wh: float          # UNGATED beam+circumsolar DC (shademap reference)
    diffuse_wh: float       # SVF-gated diffuse+ground DC (the shade floor)
    gated_total_wh: float   # static-horizon-gated RAW total DC
    ghi: float
    kc: float
    sun_az: float
    sun_el: float
    beam_share: float       # ungated beam DC / Wp (>5% quasi-clear gate)
    # Retain POA, not only RAW-temperature DC labels: a learned tau changes
    # cell heating, so rendering the issued slow curve must recompute DC.
    poa: plane_physics.PlanePoaComponents


@dataclass
class BootstrapAccumulator:
    """Accumulates the two learner bootstraps across all processed days."""

    # Shademap: {channel: {bin_key: [running_tau, n]}}. EMA over quasi-clear
    # hourly samples; n is capped at emit time.
    shade: dict[str, dict[str, list]] = field(default_factory=dict)
    # Day-ahead RLS: {cell_key: BiasCell}. Trained by a scalar RLS step per
    # (day x cell) aggregated Wh pair.
    bias: dict[str, BiasCell] = field(default_factory=dict)
    # Quantile relerr ring (SPEC §12.6): accumulated ACROSS days via the LIVE
    # quantiles.train_quantiles, so the seeded rings are byte-identical to a
    # live-trained state (date-windowed, count-capped). ``last_iso_date`` is the
    # newest processed day, used to re-window the ring at emit time relative to
    # the last backfill day.
    quantile_state: QuantileState = field(default_factory=QuantileState)
    last_iso_date: str = ""
    processed_days: set[str] = field(default_factory=set)
    days_used: int = 0
    days_skipped: int = 0
    shade_samples: int = 0
    bias_samples: int = 0
    quantile_samples: int = 0
    weather_provenance: dict = field(default_factory=dict)
    training_provenance: dict[str, dict[str, list[str]]] = field(
        default_factory=lambda: {learner: {} for learner in BOOTSTRAP_LEARNERS}
    )


# ===========================================================================
# Reconstruction (pure) — per-plane hourly modeled curves via core/.
# ===========================================================================
#
# The live engine works on 15-min interval-mean slots; the backfill only has
# HOURLY weather. We evaluate the SAME physics (solpos -> hay_davies_poa ->
# horizon gate -> electrical.dc_power) at the hour MIDPOINT and treat the
# resulting instantaneous DC power as the hour's mean (hourly-mean semantics),
# so hour energy Wh == mean power W * 1 h. This is exactly the smearing the
# SPEC calls out as the reason to cap the backfilled bin n (SPEC §12.5): sub-hour
# geometry is lost, so a backfilled bin is worth less than a live 15-min one.


def _hour_midpoint(hour_start: datetime) -> datetime:
    return hour_start + timedelta(minutes=30)


def _slot_albedo(
    snow_depth_m: float, base_albedo: float | None = None
) -> float:
    """Snow-aware ground albedo (v0.20: honours the optional site albedo)."""
    if snow_depth_m is not None and snow_depth_m > const.SNOW_DEPTH_THRESHOLD_M:
        return const.ALBEDO_SNOW
    return base_albedo if base_albedo is not None else const.ALBEDO_DEFAULT


def reconstruct_plane_hour(
    plane: PlaneConfig,
    svf: float,
    wx: HourlyWeather,
    *,
    latitude: float,
    longitude: float,
    base_albedo: float | None = None,
    beam_gain: float = 1.0,
) -> PlaneHourReconstruction:
    """Reconstruct one plane's modeled hour split using the repo's core/.

    Uses ``plane_physics`` shared with the engine (horizon + SVF + snow albedo),
    but keeps the beam+circumsolar and diffuse+ground POA
    components SEPARATE so the shademap's beam-referenced transmittance can be
    trained. Returns the modeled DC energy split for the hour (Wh == mean W *
    1 h), plus the sun position, kc and beam_share needed for the gate + bin
    key. Non-daylight / behind-plane hours yield an all-zero record.
    """
    midpoint = _hour_midpoint(wx.start)
    sun_az, sun_el = solpos.sun_position(midpoint, latitude, longitude)
    doy = midpoint.timetuple().tm_yday
    albedo = _slot_albedo(wx.snow_depth_m, base_albedo)
    # THE shared hourly-kc reduction (clearsky.hourly_kc), same estimator the
    # live nightly trainer applies to its 15-min slots; at this hourly
    # resolution the single sample reduces exactly to clear_sky_index.
    kc = clearsky.hourly_kc(((wx.ghi, sun_el),))

    comps = plane_physics.poa_components(
        plane, svf, ghi=wx.ghi, dni=wx.dni, dhi=wx.dhi,
        sun_az=sun_az, sun_el=sun_el, albedo=albedo, doy=doy,
        beam_gain=beam_gain,
    )
    raw = plane_physics.gate_split(comps, comps.static_tau)
    gated_total_dc = electrical.dc_power(
        raw.beam_poa + raw.diffuse_poa, plane.wp, wx.temp_c, plane.efficiency,
        ross_coeff=plane.ross_coeff,
    )
    beam_dc_ungated, diffuse_dc = plane_physics.dc_shade_reference(
        raw, plane, wx.temp_c, gated_total_dc,
    )

    # beam_share uses the UNGATED beam so a fully-shaded bin still qualifies for
    # training (it is the shade we want to learn); fraction of the plane Wp.
    beam_share = (beam_dc_ungated / plane.wp) if plane.wp > 0.0 else 0.0

    return PlaneHourReconstruction(
        beam_wh=beam_dc_ungated,   # UNGATED; hourly-mean W == Wh over 1 h
        diffuse_wh=diffuse_dc,
        gated_total_wh=gated_total_dc,
        ghi=wx.ghi,
        kc=kc,
        sun_az=sun_az,
        sun_el=sun_el,
        beam_share=beam_share,
        poa=comps,
    )


# ===========================================================================
# Bootstrap math (pure) — mirrors the frozen learner contracts EXACTLY so the
# emitted JSON round-trips through store.import_bootstrap and the two learner
# modules. We re-implement the small closed-form updates here but keep them
# byte-for-byte consistent with the const tunables + the docstring'd semantics
# in core/bias.py and core/shademap.py.
# ===========================================================================


def _clamp(v: float, lo: float, hi: float) -> float:
    if v != v:  # NaN
        return lo
    return lo if v < lo else hi if v > hi else v


# The live shademap functions are now implemented, so the backfill imports them
# directly instead of keeping parallel copies (the old copies drifted: the
# in-house half_year_index put doy 355-366 in the WRONG half, aliasing sparse
# winter bins). Importing the single implementation guarantees byte-identical
# bin keys between the offline bootstrap and live training.
half_year_index = shademap_mod.half_year_index
shademap_bin_key = shademap_mod.shademap_bin_key
is_quasi_clear = shademap_mod.is_quasi_clear


def _shade_cell(values: list) -> ShademapBin:
    return ShademapBin(float(values[0]), int(values[1]), tuple(values[2]) if len(values) > 2 else ())


def _shade_update(
    acc: BootstrapAccumulator,
    channel: str,
    bin_key: str,
    measured_t: float,
    *,
    opaque_day: str | None = None,
) -> bool:
    """Accumulate the same EMA cells and opaque evidence as live training."""
    bins = acc.shade.setdefault(channel, {})
    values = bins.get(bin_key)
    old = _shade_cell(values) if values is not None else None
    updated = shademap_mod.update_bin_sample(old, measured_t, opaque_day=opaque_day)
    if updated is old:
        return False
    bins[bin_key] = [updated.tau, updated.n]
    if updated.opaque_evidence:
        bins[bin_key].append(updated.opaque_evidence)
    acc.shade_samples += 1
    return True


def _rls_step(cell: BiasCell, modeled: float, measured: float) -> BiasCell:
    """One single-parameter RLS step for the day-ahead bias (mirrors bias).

    Regresses measured on modeled to estimate the multiplicative bias theta:
        y = theta * x           (x = modeled Wh, y = measured Wh)
    Standard scalar RLS with forgetting factor lambda:
        k     = P*x / (lambda + x*P*x)
        theta = theta + k*(y - theta*x)
        P     = (P - k*x*P) / lambda
    theta clamped to [DAY_AHEAD_BIAS_MIN, MAX]; n incremented. Returns a NEW
    BiasCell (frozen).

    Guards mirror ``bias._rls_step``: non-finite inputs or a negative measured
    energy SKIP the step (cell returned unchanged, n NOT incremented) — before
    the guards a NaN sample poisoned theta (NaN -> clamped to the 0.5 floor)
    and still aged the cell.
    """
    # Reuse the live trainer instead of maintaining a nearly-identical RLS
    # implementation. This keeps every evidence gate (especially the minimum
    # modeled energy per day-section) identical between bootstrap and nightly.
    key = BiasState.cell_key(const.CLOUD_CLASS_CLEAR, const.DAY_PART_MIDDAY)
    state = BiasState(cells={key: cell})
    sample = bias_mod.DayAheadSample(
        cloud_class=const.CLOUD_CLASS_CLEAR,
        day_part=const.DAY_PART_MIDDAY,
        measured_wh=measured,
        modeled_wh=modeled,
    )
    trained = bias_mod.train_day_ahead_bias(state, (sample,))
    return trained.cells.get(key, cell)


# ===========================================================================
# Per-day processing (pure given weather + actuals) — the testable core.
# ===========================================================================


def process_day(
    acc: BootstrapAccumulator,
    site: SiteConfig,
    day_weather: list[HourlyWeather],
    day_actuals: dict[str, float],
    *,
    svf_by_plane: dict[str, float],
    tz: tzinfo | None = None,
) -> bool:
    """Fold one day's weather + measured per-module Wh into the accumulator.

    Trains BOTH bootstraps from this day:
      * SHADEMAP: for each plane/hour, reconstruct the modeled beam/diffuse
        split, gate quasi-clear, and — where the operator's measured HOURLY
        energy for that module is available — EMA-update the bin with the
        beam-referenced T = (P_measured - P_diffuse_modeled) / P_beam_modeled.
        (Hourly LTS gives one measured value per module per DAY here; see the
        note below on how per-hour attribution is done.)
      * DAY-AHEAD BIAS: aggregate modeled vs. measured SITE Wh per (cloud class
        x day part) and run one RLS step per populated cell.

    Returns True if the day contributed at least one sample, False if it was
    effectively empty (caller counts skips). Never raises on a partial day.

    Measured-energy model: the operator's LTS is hourly per module. For the
    shademap we need a PER-HOUR measured module energy; ``day_actuals`` here is
    the module's total-day Wh, so we distribute it across the day's daylight
    hours in proportion to each hour's MODELED total DC energy for that module
    (a shape-preserving disaggregation). This is deliberately coarse — exactly
    why backfilled bins get their n capped (SPEC §12.4). When the caller supplies
    true hourly actuals (see ``process_day_hourly``) that path is used instead.
    """
    return _process_day_impl(
        acc, site, day_weather,
        actuals_daily=day_actuals,
        actuals_hourly=None,
        svf_by_plane=svf_by_plane,
        tz=tz,
    )


def process_day_hourly(
    acc: BootstrapAccumulator,
    site: SiteConfig,
    day_weather: list[HourlyWeather],
    hourly_actuals: dict[str, dict[str, float]],
    *,
    svf_by_plane: dict[str, float],
    tz: tzinfo | None = None,
    hourly_max_w: dict[str, dict[str, float]] | None = None,
    forecast_day_verified: bool | None = None,
) -> bool:
    """Like :func:`process_day` but with TRUE hourly measured module energy.

    ``hourly_actuals`` maps ``{module_name: {iso_hour: measured_wh}}`` (the
    shape the WebSocket LTS reader produces). Preferred over the daily
    disaggregation whenever the recorder returns hourly buckets. ``tz`` (when
    given) converts hour starts to local before the day-part / cloud-class
    classification so the RLS cells match the live layer. Optional recorder
    maxima can censor geometric hours without altering their energy labels.
    """
    return _process_day_impl(
        acc, site, day_weather,
        actuals_daily=None,
        actuals_hourly=hourly_actuals,
        svf_by_plane=svf_by_plane,
        tz=tz,
        hourly_max_w=hourly_max_w,
        forecast_day_verified=forecast_day_verified,
    )


def _process_day_impl(
    acc: BootstrapAccumulator,
    site: SiteConfig,
    day_weather: list[HourlyWeather],
    *,
    actuals_daily: dict[str, float] | None,
    actuals_hourly: dict[str, dict[str, float]] | None,
    svf_by_plane: dict[str, float],
    tz: tzinfo | None = None,
    hourly_max_w: dict[str, dict[str, float]] | None = None,
    forecast_day_verified: bool | None = None,
) -> bool:
    if not day_weather:
        return False

    iso_date = day_weather[0].start.astimezone(tz or UTC).date().isoformat()
    if iso_date in acc.processed_days:
        return False

    lat = site.latitude
    lon = site.longitude
    planes = site.planes
    # Teilmengen-Regel (SPEC §9.1/§9.5/§11.1): every measured-vs-modeled
    # comparison below sums ONLY the METERED planes (with actual_entity) on
    # the modeled side — the measured side never contains anything else. An
    # unmetered plane in the modeled total would read as a permanent
    # production deficit: the RLS theta would learn the METERING SHARE instead
    # of the forecast error, and the measured-clear day gate would reject
    # clear days as overcast busts (mirrors the live
    # coordinator._rearm_samples_from_rows subset rule).
    metered = {p.name for p in planes if p.actual_entity}
    if not metered:
        # No measured side exists at all: the day carries no learnable signal.
        return False

    # Plausibility gate (SPEC §10, mirrors the live label gate in
    # _actuals._actuals_from_stats): a sustained hourly reading above
    # CHANNEL_PLAUSIBILITY_MAX_WP_FRAC x the module's Wp is physically
    # impossible, so the channel is mis-scaled (kW instead of W). Discard the
    # WHOLE day — the shademap would seed saturated tau and the RLS theta a
    # ~1000x deficit. Checked BEFORE the reconstruction loop: a poisoned day
    # is not worth a single modeled hour.
    offender = _implausible_actuals_module(planes, actuals_hourly)
    if offender is not None:
        _LOGGER.warning(
            "Backfill %s: channel %s reads above %.2f x its configured Wp in "
            "an hour — the sensor is likely mis-scaled (kW instead of W?); "
            "discarding the whole day for all learners (SPEC §10)",
            day_weather[0].start.date().isoformat(),
            offender,
            const.CHANNEL_PLAUSIBILITY_MAX_WP_FRAC,
        )
        return False

    # Reject a channel fault before ANY learner or evidence marker changes.
    # Frozen values formerly blocked only Shademap, poisoning bias and bands.
    if actuals_hourly is not None:
        for name in metered:
            values = actuals_hourly.get(name, {})
            if (not values or any(dc_power(value) is None for value in values.values())
                    or frozen_hourly(values)):
                return False
    elif (actuals_daily is not None
          and any(dc_power(actuals_daily.get(name)) is None for name in metered)):
        return False

    # --- 1) Reconstruct every plane's modeled split for every hour. ---
    # recon[plane][iso_hour] = PlaneHourReconstruction
    recon: dict[str, dict[str, PlaneHourReconstruction]] = {
        p.name: {} for p in planes
    }
    # Per-plane modeled GATED total DC Wh (the pure-physics forecast the engine
    # issues), for daily->hourly disaggregation and reconstruction of the static
    # prior. Day-ahead uses the frozen pre-day SLOW-only curve built below.
    modeled_total_by_plane: dict[str, dict[str, float]] = {
        p.name: {} for p in planes
    }
    # kc per hour (site-level, taken from the GHI which is shared) for the
    # neighbour-stability gate.
    kc_by_hour: dict[str, float] = {}
    # Sun elevation per hour (site-level, hour midpoint) for the k_c cloud
    # classification — the classifier needs it to key on the clear-sky index
    # (A5), matching the live path.
    el_by_hour: dict[str, float] = {}

    # SVF is now doy-dependent (the horizon is semi-transparent to the diffuse,
    # so a seasonal foliage row ramps it with the day). Recompute it per (plane,
    # doy) here — mirroring engine.compute_forecast — so the bootstrap's diffuse
    # floor matches the live engine's exactly (live/backfill parity). This
    # supersedes the static ``svf_by_plane`` (doy=None) the caller passes in.
    svf_doy_cache: dict[tuple[str, int], float] = {}

    def _svf_for(plane: PlaneConfig, doy: int) -> float:
        key = (plane.name, doy)
        svf = svf_doy_cache.get(key)
        if svf is None:
            svf = horizon.sky_view_factor(plane, doy=doy)
            svf_doy_cache[key] = svf
        return svf

    forecast_wh = 0.0
    for wx in day_weather:
        hkey = wx.start.isoformat()
        doy = _hour_midpoint(wx.start).timetuple().tm_yday
        raw_dc_by_plane: dict[str, float] = {}
        for plane in planes:
            r = reconstruct_plane_hour(
                plane, _svf_for(plane, doy), wx,
                latitude=lat, longitude=lon,
                base_albedo=getattr(site, "albedo", None),
                beam_gain=getattr(site, "bifacial_beam_gain", None) or 1.0,
            )
            recon[plane.name][hkey] = r
            raw_dc_by_plane[plane.name] = r.gated_total_wh
            modeled_total_by_plane[plane.name][hkey] = r.gated_total_wh
        # Unmetered siblings still consume group headroom. Restrict the sum
        # only after the complete groups have passed through the DC clip.
        forecast_wh += sum(
            dc for name, dc in electrical.clamp_groups(raw_dc_by_plane, site.groups).items()
            if name in metered
        )
        # kc is GHI/haurwitz at this hour's midpoint sun; reuse any plane's.
        any_r = recon[planes[0].name][hkey] if planes else None
        if any_r is not None:
            kc_by_hour[hkey] = any_r.kc
            el_by_hour[hkey] = any_r.sun_el

    if actuals_hourly is not None:
        daylight_keys = {key for key, elevation in el_by_hour.items() if elevation > 0}
        needed = math.ceil(len(daylight_keys) * const.DAY_ACTUALS_MIN_DAYLIGHT_COVERAGE)
        if any(len(set(actuals_hourly[name]) & daylight_keys) < needed for name in metered):
            return False

    measured_wh = (sum(sum(actuals_hourly[name].values()) for name in metered)
                   if actuals_hourly is not None else
                   sum((actuals_daily or {}).get(name, 0.0) for name in metered))
    if production_collapsed(forecast_wh, measured_wh):
        return False

    hours_sorted = sorted(kc_by_hour.keys())
    temperature_by_hour = {wx.start.isoformat(): wx.temp_c for wx in day_weather}

    # Freeze the state that would have issued this historical day. Bootstrap is
    # a walk-forward simulation: today's labels may update tomorrow's model,
    # but they must never change the curve against which today is scored. The
    # old path trained theta against static RAW and formed quantile residuals
    # with the just-updated theta, stacking the geometric loss twice and leaking
    # the target into its own forecast.
    pre_day_shademap = ShademapState(
        channels={
            channel: {
                key: _shade_cell(values)
                for key, values in bins.items()
            }
            for channel, bins in acc.shade.items()
        }
    )
    pre_day_bias = BiasState(cells=dict(acc.bias))

    members_by_channel: dict[str, list[str]] = {}
    for plane in planes:
        members_by_channel.setdefault(plane.shade_channel, []).append(plane.name)

    issued_slow_by_plane: dict[str, dict[str, float]] = {
        plane.name: {} for plane in planes
    }
    for hkey in hours_sorted:
        slow_unclamped: dict[str, float] = {}
        for plane in planes:
            r = recon[plane.name].get(hkey)
            if r is None:
                continue
            static_prior = r.poa.static_tau
            pool = list(members_by_channel.get(plane.shade_channel, [plane.name]))
            if (
                plane.shade_channel in pre_day_shademap.channels
                and plane.shade_channel not in pool
            ):
                pool.append(plane.shade_channel)
            tau = shademap_mod.effective_tau_pooled(
                pre_day_shademap,
                channels=tuple(pool),
                channel=plane.name,
                sun_az=r.sun_az,
                sun_el=r.sun_el,
                doy=_doy_of(hkey),
                static_prior=static_prior,
            )
            split = plane_physics.gate_split(r.poa, tau)
            beam_dc, diffuse_dc = plane_physics.dc_split(
                split, plane, temperature_by_hour[hkey],
            )
            slow_unclamped[plane.name] = beam_dc + diffuse_dc
        slow_clamped = electrical.clamp_groups(slow_unclamped, site.groups)
        for plane in planes:
            issued_slow_by_plane[plane.name][hkey] = slow_clamped.get(
                plane.name, 0.0
            )

    contributed = False

    # --- 2) SHADEMAP: per plane, per hour, gate quasi-clear + EMA-update. ---
    # ONLY train the geometric shademap from TRUE hourly actuals. The daily-total
    # disaggregation fabricates per-hour "measured" energy proportional to the
    # statically GATED modeled shape, so a bin's learned T would just re-derive
    # the (possibly wrong) static horizon prior — circular training on the
    # model's own output. The day-ahead bias below still uses the daily
    # disaggregation, where the daily ratio IS the real signal.
    #
    # Day-level hygiene gates (mirror the LIVE nightly trainer, SPEC §9.8): two
    # years of history certainly contain snow-cover and frozen-sensor days, and
    # without these gates a snow day passes every per-hour check (forecast-side
    # kc is clear, the measured/modeled ratio is uniformly near-zero so the
    # neighbour-stability leg HOLDS) and seeds tau~0 into every winter bin.
    #   * measured-clear day gate (mirrors coordinator._day_is_measured_clear):
    #     the day's TRUE measured site energy must reach
    #     SHADEMAP_MEASURED_CLEAR_MIN_FRAC of the gated modeled forecast, else
    #     the reality was overcast/collapsed and training would write weather
    #     (or snow occlusion) into the geometry;
    #   * per-hour snow gate: hours with snow depth above the albedo threshold
    #     never train (snow on the panels is weather, not geometry);
    snow_hours = {wx.start.isoformat() for wx in day_weather
                  if snow_blocks_geometry(wx.snow_depth_m)}
    if forecast_day_verified is not None:
        # A neutral default for absent snow context can reconstruct physics,
        # but cannot establish that the panel was free of snow.
        snow_hours.update(
            wx.start.isoformat() for wx in day_weather if "snow_depth" in wx.missing_context
        )
    weather_by_hour = {wx.start.isoformat(): wx for wx in day_weather}
    shade_sources: set[str] = set()
    shademap_day_ok = actuals_hourly is not None and all(
        bool(actuals_hourly.get(name)) for name in metered
    )
    peaks_by_plane: dict[str, dict[str, float]] = {}
    if site.groups and actuals_hourly and hourly_max_w:
        for plane in planes:
            limits = hourly_max_w.get(plane.name, {})
            plausible_max = const.CHANNEL_PLAUSIBILITY_MAX_WP_FRAC * plane.wp
            peaks_by_plane[plane.name] = {
                hour: peak for hour, mean in actuals_hourly.get(plane.name, {}).items()
                if (peak := dc_power(limits.get(hour))) is not None and mean <= peak <= plausible_max
            }
    censored_hours = shademap_mod.censored_actual_hours(
        site.groups, actuals_hourly or {}, hourly_max_w=peaks_by_plane,
    )
    shademap_day_ok = shademap_day_ok and shademap_mod.day_energy_supports_geometry(
        forecast_wh, measured_wh,
    )
    for plane in (planes if shademap_day_ok else ()):
        chan = plane.name
        # Storage is ALWAYS per plane (SPEC §9.2): the learned samples are stored
        # under the plane's OWN channel (its name), mirroring the live nightly
        # trainer. Grouping is applied only at READ time in the coordinator
        # (effective_tau_pooled), so the bootstrap stays group-agnostic and any
        # later grouping/dissolution is fully reversible.
        store_chan = chan
        measured_hourly = _resolve_hourly_measured(
            chan,
            actuals_daily=actuals_daily,
            actuals_hourly=actuals_hourly,
            modeled_hourly=modeled_total_by_plane[chan],
        )
        if not measured_hourly:
            continue  # channel dropout for this module today -> skip module
        if frozen_hourly(measured_hourly):
            continue  # stuck Hoymiles/DTU sensor: drop the module-day
        # Per-hour measured/modeled energy ratio for the neighbour-stability leg
        # (ratio-space, identical to the live nightly trainer); None where no
        # usable ratio exists. Gating on the measured ratio — not the smooth
        # forecast k_c — is what rejects a real cloud fluctuation.
        ratio_seq: list[float | None] = []
        blocked = censored_hours.get(chan, set()) | snow_hours
        blocked.update(
            hkey for hkey, r in recon[chan].items() if r.beam_wh > 0.0
            and hkey not in blocked and hour_crosses_horizon(plane, weather_by_hour[hkey].start, lat, lon)
        )
        for hkey in hours_sorted:
            rr = recon[chan].get(hkey)
            pm = measured_hourly.get(hkey)
            denom = (rr.beam_wh + rr.diffuse_wh) if rr is not None else 0.0
            ratio_seq.append(
                pm / denom if (pm is not None and denom > 0.0 and hkey not in blocked) else None
            )
        for idx, hkey in enumerate(hours_sorted):
            r = recon[chan].get(hkey)
            if r is None:
                continue
            p_meas = measured_hourly.get(hkey)
            if p_meas is None or hkey in blocked:
                continue
            if r.beam_wh <= 0.0:
                continue  # no modeled beam -> transmittance undefined
            neighbour_ratio = ratio_seq[idx - 1] if idx > 0 else None
            prior = r.poa.static_tau
            measured_t = shademap_mod.geometry_transmittance(
                measured=p_meas, diffuse=r.diffuse_wh, beam=r.beam_wh,
                static_prior=prior, kc=r.kc, sun_el=r.sun_el, beam_share=r.beam_share,
                stability_ratio=ratio_seq[idx], neighbour_ratio=neighbour_ratio,
            )
            if measured_t is None:
                continue
            wx = weather_by_hour[hkey]
            bin_key = shademap_bin_key(r.sun_az, r.sun_el, _doy_of(hkey))
            opaque_day = _hour_midpoint(wx.start).astimezone(UTC).date().isoformat() if prior == 0.0 else None
            if _shade_update(acc, store_chan, bin_key, measured_t, opaque_day=opaque_day):
                shade_sources.add(_weather_source(wx))
    if shade_sources:
        acc.training_provenance["shademap"][iso_date] = sorted(shade_sources)
        contributed = True

    if iso_date > acc.last_iso_date:
        acc.last_iso_date = iso_date
    if forecast_day_verified is False:
        if contributed:
            acc.processed_days.add(iso_date)
        return contributed
    forecast_sources = ["as_issued" if forecast_day_verified else "unknown"]

    # --- 3) DAY-AHEAD BIAS: aggregate site Wh per (cloud class x day part). ---
    # cell_key -> [modeled_wh, measured_wh]
    cell_agg: dict[str, list[float]] = {}
    # Site measured per hour = sum of modules' measured that hour (best-effort).
    site_measured_hourly = _site_measured_hourly(
        planes, actuals_daily=actuals_daily, actuals_hourly=actuals_hourly,
        modeled_total_by_plane=modeled_total_by_plane,
    )
    for wx in day_weather:
        hkey = wx.start.isoformat()
        if forecast_day_verified and el_by_hour.get(hkey, 0.0) <= 0.0:
            continue
        modeled_site = sum(
            issued_slow_by_plane[p.name].get(hkey, 0.0)
            for p in planes if p.name in metered
        )
        measured_site = site_measured_hourly.get(hkey)
        if measured_site is None:
            continue
        cloud_class = _classify_cloud(wx, tz, elevation_deg=el_by_hour.get(hkey))
        day_part = _day_part_for_slot(wx.start, lon)
        key = BiasState.cell_key(cloud_class, day_part)
        agg = cell_agg.setdefault(key, [0.0, 0.0])
        agg[0] += modeled_site
        agg[1] += measured_site

    for key, (modeled_wh, measured_wh) in cell_agg.items():
        if modeled_wh <= 0.0:
            continue
        cell = acc.bias.get(key, BiasCell())
        updated = _rls_step(cell, modeled_wh, measured_wh)
        if updated != cell:
            acc.bias[key] = updated
            acc.bias_samples += 1
            acc.training_provenance["bias"][iso_date] = forecast_sources
            contributed = True

    # --- 4) QUANTILE SEED (SPEC §12.6): per-hour relerr against the pre-day
    # theta-corrected SLOW-only forecast, mirroring the live path so the day-0
    # bands are not cold (only overcast bins were ever trained before A6). Per
    # hour: corrected = pre-day theta x pre-day slow-only modeled site,
    # relerr = measured_site / corrected. Fed through the
    # LIVE quantiles.train_quantiles so the seeded ring is byte-identical to a
    # live-trained one — same (cloud_class x day_part) taxonomy, same clamp
    # [QUANTILE_REL_ERR_MIN, MAX], same >QUANTILE_MIN_FORECAST_WH gate, same
    # date-window (QUANTILE_RING_DAYS) + count-cap. The per-day-per-bin cap
    # (QUANTILE_MAX_SAMPLES_PER_DAY_PER_BIN) is enforced by the common trainer,
    # for both live and historical samples, including repeated same-day calls.
    q_samples: list[quantiles_mod.QuantileSample] = []
    for wx in day_weather:
        hkey = wx.start.isoformat()
        if forecast_day_verified and el_by_hour.get(hkey, 0.0) <= 0.0:
            continue
        modeled_site = sum(
            issued_slow_by_plane[p.name].get(hkey, 0.0)
            for p in planes if p.name in metered
        )
        if modeled_site <= 0.0:
            continue
        measured_site = site_measured_hourly.get(hkey)
        if measured_site is None:
            continue
        cloud_class = _classify_cloud(wx, tz, elevation_deg=el_by_hour.get(hkey))
        day_part = _day_part_for_slot(wx.start, lon)
        # Use the exact serving function, including RLS_MIN_SAMPLES and the
        # solar-boundary blend. A raw cell theta with n<3 is learned state but
        # was NOT part of the issued curve and must not enter its residual.
        theta = bias_mod.day_ahead_factor_solar(
            pre_day_bias,
            cloud_class=cloud_class,
            hours_from_noon=solpos.hours_from_solar_noon(wx.start, lon),
        )
        corrected_planes = electrical.correct_groups(
            {p.name: issued_slow_by_plane[p.name].get(hkey, 0.0) for p in planes},
            site.groups, factor=theta,
        ).served
        corrected = sum(corrected_planes[name] for name in metered)
        if corrected <= const.QUANTILE_MIN_FORECAST_WH:
            continue  # below-threshold hour never enters the ring (live parity)
        q_samples.append(
            quantiles_mod.QuantileSample(
                cloud_class=cloud_class,
                day_part=day_part,
                measured_wh=measured_site,
                corrected_wh=corrected,
            )
        )
    if q_samples:
        previous_count = sum(
            sum(entry[0] == iso_date for entry in ring)
            for ring in acc.quantile_state.bins.values()
        )
        acc.quantile_state = quantiles_mod.train_quantiles(
            acc.quantile_state, q_samples, training_date=iso_date
        )
        current_count = sum(
            sum(entry[0] == iso_date for entry in ring)
            for ring in acc.quantile_state.bins.values()
        )
        added = current_count - previous_count
        acc.quantile_samples += added
        if added > 0:
            acc.training_provenance["quantile"][iso_date] = forecast_sources
            contributed = True

    if contributed:
        acc.processed_days.add(iso_date)
    return contributed


# ---------------------------------------------------------------------------
# Small pure helpers used by _process_day_impl.
# ---------------------------------------------------------------------------


def _doy_of(iso_hour: str) -> int:
    dt = datetime.fromisoformat(iso_hour)
    mid = dt + timedelta(minutes=30)
    return mid.timetuple().tm_yday


def _is_frozen_hourly(values: list[float]) -> bool:
    """True when hourly means show a frozen sensor (stuck non-zero value).

    Mirrors ``coordinator._is_frozen_channel`` (which lives in the HA glue and
    cannot be imported here): the SAME non-zero value held for
    ``LABEL_FROZEN_MIN_REPEATS`` or more consecutive hours. A run of identical
    zeros is legitimate night/shade and never trips the gate.
    """
    return frozen_nonzero(values)


def _implausible_actuals_module(
    planes: tuple[PlaneConfig, ...],
    actuals_hourly: dict[str, dict[str, float]] | None,
) -> str | None:
    """First module with a physically impossible hourly reading, else None.

    SPEC §10 (mirrors the live gate in ``_actuals._actuals_from_stats``): an
    hourly mean (W over its hour == Wh) above
    ``CHANNEL_PLAUSIBILITY_MAX_WP_FRAC`` x the module's configured Wp cannot
    occur sustained over a full hour — even cloud-edge enhancement peaks are
    sub-hourly — so the channel is mis-scaled (the classic kW-instead-of-W
    sensor). The DAILY-totals path carries no hourly values and is not gated
    here (a daily sum has no 1-h sustain semantics). Unknown/zero-Wp modules
    are skipped (no scale to judge against).
    """
    if not actuals_hourly:
        return None
    wp_by_name = {p.name: p.wp for p in planes}
    for module, hours in actuals_hourly.items():
        wp = wp_by_name.get(module)
        if wp is None or wp <= 0.0:
            continue
        limit = const.CHANNEL_PLAUSIBILITY_MAX_WP_FRAC * wp
        if any(dc_power(wh) is None or wh > limit for wh in hours.values()):
            return module
    return None


def _resolve_hourly_measured(
    channel: str,
    *,
    actuals_daily: dict[str, float] | None,
    actuals_hourly: dict[str, dict[str, float]] | None,
    modeled_hourly: dict[str, float],
) -> dict[str, float]:
    """Per-hour measured Wh for one module.

    True hourly actuals are used verbatim when present. Otherwise the module's
    daily total is disaggregated across daylight hours in proportion to the
    MODELED total DC energy that hour (shape-preserving; SPEC §12.4 coarse
    backfill). Returns {} when neither source has data for the module.
    """
    if actuals_hourly is not None:
        return dict(actuals_hourly.get(channel, {}))
    if actuals_daily is None:
        return {}
    total = actuals_daily.get(channel)
    if total is None or total <= 0.0:
        return {}
    modeled_sum = sum(v for v in modeled_hourly.values() if v > 0.0)
    if modeled_sum <= 0.0:
        return {}
    out: dict[str, float] = {}
    for hkey, mod in modeled_hourly.items():
        if mod > 0.0:
            out[hkey] = total * (mod / modeled_sum)
    return out


def _site_measured_hourly(
    planes,
    *,
    actuals_daily: dict[str, float] | None,
    actuals_hourly: dict[str, dict[str, float]] | None,
    modeled_total_by_plane: dict[str, dict[str, float]],
) -> dict[str, float]:
    """Sum measured energy on a complete, metered site-hour basis."""
    if actuals_hourly is not None:
        names = tuple(p.name for p in planes if p.actual_entity)
        if not names or any(not actuals_hourly.get(name) for name in names):
            return {}
        common_hours = set.intersection(
            *(set(actuals_hourly[name]) for name in names)
        )
        return {
            hkey: sum(actuals_hourly[name][hkey] for name in names)
            for hkey in common_hours
        }

    # Coarse daily input has no recorder-hour presence information. Resolve
    # each module through the documented modeled-shape disaggregation; an hour
    # absent for one plane means that plane's modeled contribution is zero, not
    # an observed recorder gap.
    site: dict[str, float] = {}
    have_any = False
    for plane in planes:
        measured = _resolve_hourly_measured(
            plane.name,
            actuals_daily=actuals_daily,
            actuals_hourly=actuals_hourly,
            modeled_hourly=modeled_total_by_plane[plane.name],
        )
        if measured:
            have_any = True
        for hkey, wh in measured.items():
            site[hkey] = site.get(hkey, 0.0) + wh
    return site if have_any else {}


def _local_hour(dt: datetime, tz: tzinfo | None) -> tuple[int, int]:
    """(local_hour, local_month) for a UTC hour start under ``tz`` (UTC if None).

    Converting to the site's local time before day-part / fog-month
    classification mirrors coordinator._day_part_for_hourkey: keying on the raw
    UTC hour shifts every cell 1-2 h and pollutes the RLS prior for the
    operator's morning-shade site.
    """
    local = dt if tz is None else dt.astimezone(tz)
    return local.hour, local.month


def _classify_cloud(
    wx: HourlyWeather,
    tz: tzinfo | None = None,
    *,
    elevation_deg: float | None = None,
) -> str:
    """Cloud class via the live bias.classify_cloud (SPEC §8, A5).

    Passes the hour's GHI and sun ``elevation_deg`` so the classifier keys on the
    CLEAR-SKY INDEX (k_c = GHI / Haurwitz(elevation)) — the SAME taxonomy the live
    coordinator/nightly path uses since A5 — instead of the random-overlap layer
    cover; without the elevation (twilight / not supplied) it falls back to the
    layer cover exactly as live does. The fog-month test uses the LOCAL month
    (``tz``) so a late-evening UTC hour does not fall into the wrong month near a
    boundary.

    Visibility sentinel contract (SPEC §8, Live = Backfill parity): ``None``
    (no reading) is passed through to ``bias.classify_cloud`` as "no fog
    evidence"; the legacy ``0.0`` sentinel STILL maps to unknown here because
    historical backfill data carries 0.0 for "no reading" — unlike the live
    path, where a 0.0 that survives the fetcher is a REAL dense-fog reading.
    """
    _hr, month = _local_hour(wx.start, tz)
    vis = wx.visibility_m
    return bias_mod.classify_cloud(
        cloud_low=wx.cloud_low,
        cloud_mid=wx.cloud_mid,
        cloud_high=wx.cloud_high,
        visibility_m=vis if (vis is not None and vis > 0.0) else float("inf"),
        month=month,
        ghi=wx.ghi,
        elevation_deg=elevation_deg,
    )


def _day_part_for_slot(dt: datetime, lon: float) -> str:
    """SOLAR day part for an hour-start datetime (v0.19, SPEC §8).

    Bins by APPARENT SOLAR time (``bias.day_part_for_solar`` over
    ``solpos.hours_from_solar_noon``), so the bootstrapped day-ahead bias cells
    match the LIVE coordinator's solar binning — a bootstrapped and a
    live-trained cell for the same ``(cloud_class, day_part)`` then mean the
    same thing (before v0.19 the backfill binned on the clock hour and the live
    path on solar time, a subtle seam near the boundaries). ``dt`` is the hour
    START (tz-aware UTC); ``lon`` the site longitude, degrees East.
    """
    return bias_mod.day_part_for_solar(solpos.hours_from_solar_noon(dt, lon))


# ===========================================================================
# Day orchestration (pure given the fetched inputs).
# ===========================================================================


def _group_by_day(
    records: list[HourlyWeather],
    tz: tzinfo | None = None,
) -> dict[str, list[HourlyWeather]]:
    """Bucket weather by the configured local day; hour identities stay UTC."""
    by_day: dict[str, list[HourlyWeather]] = {}
    for r in records:
        dkey = r.start.astimezone(tz or UTC).date().isoformat()
        by_day.setdefault(dkey, []).append(r)
    for day in by_day.values():
        day.sort(key=lambda w: w.start)
    return by_day


def _filter_actuals_for_day(
    hourly_actuals: dict[str, dict[str, float]],
    day: str,
    tz: tzinfo | None = None,
) -> dict[str, dict[str, float]]:
    """Slice UTC identities to one local calendar day (including DST folds)."""
    out: dict[str, dict[str, float]] = {}
    for module, hours in hourly_actuals.items():
        day_hours = {
            hk: wh for hk, wh in hours.items()
            if datetime.fromisoformat(hk).astimezone(tz or UTC).date().isoformat() == day
        }
        if day_hours:
            out[module] = day_hours
    return out


def accumulate_days(
    site: SiteConfig,
    weather: list[HourlyWeather],
    hourly_actuals: dict[str, dict[str, float]],
    *,
    svf_by_plane: dict[str, float],
    tz: tzinfo | None = None,
    progress_cb=None,
    require_complete_day: bool = False,
    hourly_max_w: dict[str, dict[str, float]] | None = None,
) -> BootstrapAccumulator:
    """Fold every processable local day into a fresh accumulator.

    Groups ``weather`` by calendar day, and for each day WITH measured actuals
    runs one :func:`process_day_hourly` step, tracking ``days_used`` /
    ``days_skipped``. Days without any measured module are skipped (counted).
    Pure given the fetched inputs — the network layer (Open-Meteo Previous-Runs
    + HA WebSocket / recorder LTS) lives in the callers. Returns the populated
    accumulator ready for :func:`build_bootstrap_json`.

    ``progress_cb`` (optional) is invoked as ``progress_cb(done, total)`` after
    each processed calendar day — the in-process ``run_bootstrap`` action uses it
    to emit periodic INFO logs across a multi-minute reconstruction (the reduce
    itself stays pure; the callback must not raise). ``None`` (the CLI) is a
    no-op.
    Production HA/CLI callers set ``require_complete_day``: every geometric
    daylight hour must have weather, and each channel must meet the full-day
    label coverage threshold. Bias and quantiles additionally need as-issued
    context and measured labels throughout daylight. The default preserves the smaller low-level
    reconstruction interface for explicit interval studies.
    """
    acc = BootstrapAccumulator()
    used_weather: list[HourlyWeather] = []
    by_day = _group_by_day(weather, tz)
    day_keys = sorted(by_day.keys())
    total = len(day_keys)
    for done, dkey in enumerate(day_keys, start=1):
        day_weather = by_day[dkey]
        day_actuals = _filter_actuals_for_day(hourly_actuals, dkey, tz)
        complete = True
        forecast_day_verified = None
        if require_complete_day:
            start = datetime.fromisoformat(dkey).replace(tzinfo=tz or UTC)
            end = start+timedelta(days=1)
            expected = daylight_hour_keys(site.latitude, site.longitude, start, end)
            available = {wx.start.isoformat() for wx in day_weather}
            as_issued = {
                wx.start.isoformat() for wx in day_weather
                if wx.weather_source == "as_issued" and not wx.missing_context
            }
            forecast_day_verified = bool(expected) and expected.issubset(as_issued) and all(
                expected.issubset(day_actuals.get(plane.name, {}))
                for plane in site.planes if plane.actual_entity
            )
            needed = math.ceil(len(expected)*const.DAY_ACTUALS_MIN_DAYLIGHT_COVERAGE)
            complete = len(available) == len(day_weather) and expected.issubset(available) and all(
                len(expected & set(day_actuals.get(plane.name, {}))) >= needed
                for plane in site.planes if plane.actual_entity
            )
        if not day_actuals or not complete:
            acc.days_skipped += 1
            _LOGGER.debug("Day %s: missing actuals or incomplete daylight input, skipped", dkey)
        else:
            used = process_day_hourly(
                acc, site, day_weather, day_actuals,
                svf_by_plane=svf_by_plane, tz=tz, hourly_max_w=hourly_max_w,
                forecast_day_verified=forecast_day_verified,
            )
            if used:
                used_weather.extend(day_weather)
                acc.days_used += 1
            else:
                acc.days_skipped += 1
        if progress_cb is not None:
            progress_cb(done, total)
    acc.weather_provenance = weather_provenance(used_weather)
    return acc


# ===========================================================================
# Bootstrap emission (pure) — cap n, build contract JSON.
# ===========================================================================


def build_bootstrap_json(
    acc: BootstrapAccumulator,
    site: SiteConfig,
    *,
    generated_at: datetime | None = None,
    max_bin_n: int = const.BOOTSTRAP_MAX_BIN_N,
) -> dict:
    """Assemble the contract bootstrap dict from the accumulator (pure).

    Caps every shademap bin's ``n`` at ``max_bin_n`` (SPEC §12.5: backfilled bins
    are hourly-smeared, so live data should override quickly) and clamps every
    factor. The result is exactly what ``store.import_bootstrap`` expects:
    top-level schema/version/site-signature + ``BiasState.to_dict()`` and
    ``ShademapState.to_dict()`` sub-objects.
    """
    gen = (generated_at or datetime.now(UTC)).astimezone(UTC)

    # Shademap: cap n, clamp tau, into ShademapState for a validated round-trip.
    shade_state = ShademapState(
        channels={
            chan: {
                bk: ShademapBin(
                    tau=_clamp(vals[0], const.SHADEMAP_TAU_MIN, const.SHADEMAP_TAU_MAX),
                    n=min(int(vals[1]), max_bin_n),
                    opaque_evidence=_shade_cell(vals).opaque_evidence[:max_bin_n],
                )
                for bk, vals in bins.items()
            }
            for chan, bins in acc.shade.items()
        }
    )
    bias_state = BiasState(cells=dict(acc.bias))

    # Quantile: re-window every ring to QUANTILE_RING_DAYS RELATIVE TO THE LAST
    # backfill day (a bin last touched early in a multi-year range must not keep
    # samples older than the window measured from the newest day) and enforce the
    # count-cap backstop — reusing the LIVE trim so the seeded ring is
    # byte-identical to a live-trained one (SPEC §12.6).
    cutoff = quantiles_mod._window_cutoff(acc.last_iso_date)
    quant_bins: dict[str, list] = {}
    for bk, ring in acc.quantile_state.bins.items():
        trimmed = quantiles_mod._trim_ring(list(ring), cutoff=cutoff)
        if trimmed:
            quant_bins[bk] = trimmed
    quantile_state = QuantileState(
        bins=quant_bins, version=acc.quantile_state.version
    )

    quantile_days = {day for ring in quant_bins.values() for day, _ in ring}
    provenance = {
        learner: {
            day: sources for day, sources in sorted(acc.training_provenance[learner].items())[
                -const.BOOTSTRAP_MAX_RANGE_DAYS:
            ]
            if learner != "quantile" or day in quantile_days
        }
        for learner in BOOTSTRAP_LEARNERS
    }
    return {
        BOOTSTRAP_TRAINING_PROVENANCE: provenance,
        const.BOOTSTRAP_KEY_SCHEMA: const.BOOTSTRAP_SCHEMA_VERSION,
        const.BOOTSTRAP_KEY_GENERATED_AT: gen.isoformat(),
        **({"weather_provenance": acc.weather_provenance} if acc.weather_provenance else {}),
        const.BOOTSTRAP_KEY_SITE_SIGNATURE: site_signature(site),
        const.BOOTSTRAP_KEY_BIAS: bias_state.to_dict(),
        const.BOOTSTRAP_KEY_SHADEMAP: shade_state.to_dict(),
        const.BOOTSTRAP_KEY_QUANTILE: quantile_state.to_dict(),
    }


def site_signature(site: SiteConfig) -> str:
    """Semantic site digest for bootstrap compatibility (SPEC §12.5).

    Correction state depends on geometry, horizons, electrical grouping and
    shade pooling, not merely coordinates and names. Hash the canonical site
    payload plus the classifier/schema versions so an import cannot silently
    attach a learned model to a different feature space.
    """
    shade_members: dict[str, list[str]] = {}
    for plane in site.planes:
        if plane.shade_group:
            shade_members.setdefault(plane.shade_group, []).append(plane.name)
    payload = {
        "location": [site.latitude, site.longitude],
        "planes": [
            {
                "name": plane.name,
                "azimuth": plane.azimuth_deg,
                "tilt": plane.tilt_deg,
                "wp": plane.wp,
                "efficiency": plane.efficiency,
                "ross_coeff": plane.ross_coeff,
                "horizon": [row.to_dict() for row in plane.horizon],
            }
            for plane in sorted(site.planes, key=lambda item: item.name)
        ],
        # Pool labels are operator-facing names; only which planes share
        # evidence changes the learned feature space. Singleton labels have no
        # pooling effect and are intentionally absent.
        "shade_pools": sorted(
            sorted(names) for names in shade_members.values() if len(names) > 1
        ),
        "groups": [
            {
                "planes": sorted(group.plane_names),
                "ac_limit": group.ac_limit_w,
                "inverter_efficiency": group.inverter_efficiency,
            }
            for group in sorted(
                site.groups,
                key=lambda item: (
                    tuple(sorted(item.plane_names)),
                    item.ac_limit_w,
                    item.inverter_efficiency,
                ),
            )
        ],
        "albedo": site.albedo,
        "bifacial_beam_gain": site.bifacial_beam_gain,
        "classifier_version": const.CLASSIFIER_VERSION,
        "bootstrap_schema": const.BOOTSTRAP_SCHEMA_VERSION,
    }
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


# ===========================================================================
# Site + timezone loading — reuse the shipped DEFAULT_SITE (reference site).
# ===========================================================================


def resolve_tz(name: str | None):
    """Resolve a zoneinfo name to a tzinfo, or None for UTC.

    Passing the site's local timezone lets the day-part / fog-month
    classification match the live layer's LOCAL-hour keying. An unknown name
    degrades to UTC with a warning rather than aborting the whole backfill.
    """
    if not name:
        return None
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception as err:  # noqa: BLE001 - degrade to UTC
        _LOGGER.warning("Unknown timezone %r (%s); keying day parts on UTC", name, err)
        return None


def load_site(site_json: Path | None) -> SiteConfig:
    """Load a SiteConfig from a JSON file, or the shipped DEFAULT_SITE.

    ``site_json`` is the site object as the config flow stores it (the
    ``SiteConfig.from_dict`` shape). ``None`` falls back to the shipped
    REFERENCE site ``const.DEFAULT_SITE`` — a structural example whose geometry
    is knowingly stale (see the comment at ``DEFAULT_SITE``), never a stand-in
    for a real install. Callers must make that fallback deliberate: the CLI
    gates it behind ``--use-default-site`` (``backfill.resolve_site_arg``) and
    the in-process ``run_bootstrap`` action never uses it at all
    (SPEC §12.2/§12.3/§7.8).
    """
    if site_json is None:
        return SiteConfig.from_dict(const.DEFAULT_SITE)
    data = json.loads(site_json.read_text(encoding="utf-8"))
    return SiteConfig.from_dict(data)
