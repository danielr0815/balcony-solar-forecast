"""Shared issued-reference reduction and geometric training, without HA imports.

These functions are used by nightly production training and physical offline
replays. They consume frozen curves, never reconstruct a reference from a newer
learner state. Identity remains the plane's stable name (SPEC §9).
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, tzinfo

from ..const import (
    SHADEMAP_MAX_HOURLY_TAU_CHANGE,
    SLOT_HOURS,
    SLOT_MINUTES,
    SNOW_DEPTH_THRESHOLD_M,
)
from . import bias, clearsky, horizon, plane_physics, solpos
from . import shademap as shademap_mod
from .bias import DayAheadSample as DayAheadSample
from .time_axis import UTC_HOUR_SLOT_OFFSETS, complete_utc_hours
from .types import (
    ForecastResult,
    IssuedSnapshot,
    PlaneConfig,
    PlaneHourlyModeled,
    ShademapState,
    SiteConfig,
    WeatherSeries,
)

_LOGGER = logging.getLogger(__name__)


def _hour_key(start: datetime) -> str:
    return start.astimezone(UTC).replace(minute=0, second=0, microsecond=0).isoformat()


def _parse_hour(key: str) -> datetime | None:
    try:
        return datetime.fromisoformat(key)
    except (TypeError, ValueError):
        return None


def snow_blocks_geometry(depth_m: float | None) -> bool:
    """Snow cover can attenuate the panel without changing the horizon."""
    return depth_m is not None and depth_m > SNOW_DEPTH_THRESHOLD_M


def solar_hour_part(hour: datetime, longitude: float) -> str | None:
    """An hourly label cannot be split across two solar learning cells."""
    parts = {
        bias.day_part_for_solar(solpos.hours_from_solar_noon(hour + offset, longitude))
        for offset in UTC_HOUR_SLOT_OFFSETS
    }
    return parts.pop() if len(parts) == 1 else None


def hourly_learning_weather(
    site: SiteConfig, weather: WeatherSeries, result: ForecastResult | None, iso: str, tz: tzinfo,
) -> tuple[dict[str, str], tuple[str, ...], tuple[str, ...]]:
    """Preserve the three-value API used by offline learning replays."""
    classes, transitions, snow, _ = hourly_weather_evidence(site, weather, result, iso, tz)
    return classes, transitions, snow


def hourly_weather_evidence(
    site: SiteConfig, weather: WeatherSeries, result: ForecastResult | None, iso: str, tz: tzinfo,
) -> tuple[dict[str, str], tuple[str, ...], tuple[str, ...], dict[str, str]]:
    """One pass over the published slots for both training and diagnostics."""
    hours = complete_utc_hours(slot.start for slot in weather.slots if slot.usable)
    production = dict(zip(result.slot_starts, result.total_watts, strict=True)) if result else {}
    weights: dict[str, dict[str, float]] = {}
    regimes: dict[str, str] = {}
    transitions = {
        hour.isoformat() for hour in hours
        if hour.astimezone(tz).date().isoformat() == iso and solar_hour_part(hour, site.longitude) is None
    }
    snow: set[str] = set()
    for slot in weather.slots:
        start = slot.start.astimezone(UTC)
        hour = start.replace(minute=0, second=0, microsecond=0)
        if hour not in hours or hour.astimezone(tz).date().isoformat() != iso:
            continue
        cloud = bias.classify_forecast_slot(
            slot, latitude=site.latitude, longitude=site.longitude, month=start.astimezone(tz).month,
        )
        key = hour.isoformat()
        detail = bias.forecast_regime(slot, cloud, latitude=site.latitude, longitude=site.longitude)
        if regimes.setdefault(key, detail) != detail:
            regimes[key] = "changing"
            transitions.add(key)
        if snow_blocks_geometry(slot.snow_depth_m):
            snow.add(key)
        # Keep transition hours visible in the scoreboard. Equal-length
        # quarter-hours give the same class ranking in W as in Wh.
        by_class = weights.setdefault(key, {})
        by_class[cloud] = by_class.get(cloud, 0.0) + production.get(start, 0.0)
    classes = {h: max(w, key=w.__getitem__) for h, w in weights.items()}
    return classes, tuple(sorted(transitions)), tuple(sorted(snow)), regimes


def hour_crosses_horizon(
    plane: PlaneConfig, hour: datetime, latitude: float, longitude: float,
) -> bool:
    """A single solar bin cannot represent beam evidence across an edge."""
    if not plane.horizon:
        return False
    min_tau, max_tau = 1.0, 0.0
    occluded, visible = False, False
    # Check the serving slot midpoints and the training hour's bin position.
    sample_minutes = (minute + SLOT_MINUTES / 2 for minute in range(0, 60, SLOT_MINUTES))
    for minute in (*sample_minutes, 30):
        middle = hour + timedelta(minutes=minute)
        az, el = solpos.sun_position(middle, latitude, longitude)
        edge = horizon.interp_elevation(plane, az)
        visible |= el > edge
        tau = plane_physics.static_beam_tau(
            plane, az, el, middle.timetuple().tm_yday, horizon_elevation=edge,
        )
        occluded |= tau < 1.0
        min_tau, max_tau = min(min_tau, tau), max(max_tau, tau)
        if (occluded and visible) or max_tau - min_tau >= SHADEMAP_MAX_HOURLY_TAU_CHANGE:
            return True
    return False


def per_plane_modeled(
    site: SiteConfig, result: ForecastResult | None, iso: str, tz: tzinfo,
    *, covered_hours: set[str] | None = None,
) -> dict[str, PlaneHourlyModeled]:
    """Per-plane hourly modeled beam/diffuse/ghi/kc for the shademap trainer.

    Reconstructed from the last computed ForecastResult held on ``self`` via
    ``_last_result``, sliced to the snapshot's LOCAL day ``iso``. The beam /
    diffuse energy is sourced from the engine's UNGATED, unclamped,
    un-factored reference series (``beam_ref_watts`` / ``diffuse_ref_watts``,
    FIX-3): the shademap learns a beam-referenced T that REPLACES the static
    tau, so the reference must be the raw geometric beam — otherwise T
    self-references toward sqrt(true_t) and a wall bin (static tau 0) has ~0
    modeled beam and is untrainable. Engine builds without the reference
    export are simply not trained (no fallback to the gated series). When
    ``_last_result`` is absent (older cached build), returns an empty mapping
    (SPEC §12.1: attempt, not a blocker).
    """
    if result is None:
        return {}

    # An issued UTC-hour value always integrates all four slots. In zones
    # with fractional-hour offsets, the hour can straddle local midnight.
    slots: list[tuple[int, datetime, str]] = []
    for i, start in enumerate(result.slot_starts):
        start_utc = start.astimezone(UTC)
        key = _hour_key(start_utc)
        if covered_hours is not None:
            if key not in covered_hours:
                continue
        elif start_utc.astimezone(tz).date().isoformat() != iso:
            continue
        slots.append((i, start_utc, key))

    # Site-level hourly kc via THE shared reduction (clearsky.hourly_kc):
    # the clear-sky-energy-weighted mean over the hour's slots, the same
    # estimator the offline backfill applies to its hourly data. The
    # previous per-slot last-write-wins collapsed each hour to its FINAL
    # slot — the highest-elevation slot of a morning hour but the LOWEST of
    # an evening hour — so the quasi-clear gate was azimuth-asymmetric and
    # diverged from the backfill. The slot GHI is recovered by inverting
    # the engine's unclamped kc = ghi / haurwitz(midpoint elevation).
    kc_samples: dict[str, list[tuple[float, float]]] = {}
    site_kc = result.plane_results[0].kc if result.plane_results else ()
    for i, start_utc, hkey in slots:
        if i >= len(site_kc):
            break
        mid = start_utc + timedelta(minutes=SLOT_MINUTES / 2)
        _az, el = solpos.sun_position(
            mid, site.latitude, site.longitude
        )
        hw = clearsky.haurwitz_ghi(el)
        kc_samples.setdefault(hkey, []).append(
            (site_kc[i] * hw, el)
        )
    kc_by_hour = {h: clearsky.hourly_kc(s) for h, s in kc_samples.items()}

    out: dict[str, PlaneHourlyModeled] = {}
    for pr in result.plane_results:
        if not pr.beam_ref_watts and not pr.diffuse_ref_watts:
            continue  # engine without the reference export: do NOT train
        beam_wh: dict[str, float] = {}
        diffuse_wh: dict[str, float] = {}
        raw_wh: dict[str, float] = {}
        slow_wh: dict[str, float] = {}
        corrected_wh: dict[str, float] = {}
        raw_series = getattr(pr, "raw_watts", ())
        slow_series = getattr(pr, "slow_watts", ()) or raw_series
        corrected_series = getattr(pr, "watts", ())
        for i, _start, hkey in slots:
            if i < len(pr.beam_ref_watts):
                beam_wh[hkey] = beam_wh.get(hkey, 0.0) + pr.beam_ref_watts[i] * SLOT_HOURS
            if i < len(pr.diffuse_ref_watts):
                diffuse_wh[hkey] = diffuse_wh.get(hkey, 0.0) + pr.diffuse_ref_watts[i] * SLOT_HOURS
            if i < len(raw_series):
                raw_wh[hkey] = raw_wh.get(hkey, 0.0) + raw_series[i] * SLOT_HOURS
            if i < len(slow_series):
                slow_wh[hkey] = slow_wh.get(hkey, 0.0) + slow_series[i] * SLOT_HOURS
            if i < len(corrected_series):
                corrected_wh[hkey] = (
                    corrected_wh.get(hkey, 0.0) + corrected_series[i] * SLOT_HOURS
                )
        # Store trim: the issued ring keeps 90 days of these — drop NIGHT
        # hours (all-zero, nothing to train on: the trainer skips beam<=0
        # anyway) and round to 0.01 Wh / 6-decimal kc, far below trainer
        # noise, instead of 17-significant-digit floats.
        keep = {
            h
            for h in set(beam_wh) | set(diffuse_wh) | set(kc_by_hour)
            if beam_wh.get(h, 0.0) > 0.0
            or diffuse_wh.get(h, 0.0) > 0.0
            or kc_by_hour.get(h, 0.0) > 0.0
        }
        out[pr.name] = PlaneHourlyModeled(
            beam_wh={
                h: round(v, 2) for h, v in beam_wh.items() if h in keep
            },
            diffuse_wh={
                h: round(v, 2) for h, v in diffuse_wh.items() if h in keep
            },
            ghi={},
            kc={
                h: round(v, 6)
                for h, v in kc_by_hour.items()
                if h in keep
            },
            raw_wh={h: round(v, 2) for h, v in raw_wh.items() if h in keep},
            slow_wh={h: round(v, 2) for h, v in slow_wh.items() if h in keep},
            corrected_wh={
                h: round(v, 2) for h, v in corrected_wh.items() if h in keep
            },
        )
    return out


def issued_plane_names(snap: IssuedSnapshot) -> set[str]:
    """Names in the frozen forecast, including modules with only daily evidence."""
    return snap.per_plane.keys() | (snap.per_plane_daily_wh or {}).keys()


def metered_modeled_hourly(
    site: SiteConfig,
    snap: IssuedSnapshot,
    modeled_hourly: dict[str, float],
    *,
    layer: str = "raw",
) -> dict[str, float] | None:
    """Restrict a SITE-total modeled hourly curve to the METERED planes.

    Teilmengen-Regel (SPEC §9.5/§9.1, mirrors the live
    ``coordinator._rearm_samples_from_rows`` subset rule): learners compare
    against the measured side, which only ever sums planes with an
    ``actual_entity``. An unmetered plane inside the modeled total reads as a
    permanent production deficit — the RLS theta would learn the METERING
    SHARE instead of the forecast error. Snapshot v2 stores the exact RAW,
    SLOW-only and CORRECTED curve for each plane; ``layer`` selects the one
    matching the site curve. No beam-share approximation is allowed because
    group clipping and learned factors make that share layer-dependent.

    Returns None when there are no meters or the issued curves cannot isolate
    their modules. Archived module names can differ from today's configured
    site. A missing module hour in a positive site hour is not a zero label.
    """
    planes = site.planes
    metered = {p.name for p in planes if p.actual_entity}
    if not metered:
        return None
    archived = issued_plane_names(snap)
    if metered == archived or (
        not archived and snap.per_plane_daily_wh is None
        and snap.weather_day_complete is None and len(metered) == len(planes)
    ):
        # Older archives could have weather-hour coverage but no module or
        # local-day inventory. They retain the whole-site hourly comparison.
        # Today's full meter set can be a subset of the issued site.
        return dict(modeled_hourly)
    if not snap.per_plane or layer not in {"raw", "slow", "corrected"}:
        return None
    attr = f"{layer}_wh"
    exact: dict[str, dict[str, float]] = {}
    for name in metered:
        pm = snap.per_plane.get(name)
        curve = getattr(pm, attr, None) if pm is not None else None
        if not curve:
            # Legacy snapshot: exact subset attribution is impossible. Skip the
            # day instead of manufacturing a metering-share correction.
            return None
        exact[name] = curve
    out: dict[str, float] = {}
    for hkey, site_wh in modeled_hourly.items():
        if (
            (snap.complete_weather_hours is not None or snap.weather_day_complete is not None)
            and site_wh > 0
            and any(hkey not in curve for curve in exact.values())
        ):
            continue
        out[hkey] = sum(curve.get(hkey, 0.0) for curve in exact.values())
    return out


def day_ahead_samples(
    site: SiteConfig,
    raw_hourly: dict[str, float],
    actuals: dict,
    snap: IssuedSnapshot,
    site_measured_hourly: dict[str, float] | None,
    *, day_part: Callable[[str], str | None],
) -> list[DayAheadSample]:
    """Build (cloud class x day part) RLS training samples for one day.

    Modeled Wh per part comes from the issued SLOW-ONLY hourly curve (shademap ∘
    physics; ``raw_hourly`` here is that curve, raw only as a legacy fallback —
    see :func:`train_day_ahead`), RESTRICTED to the metered planes
    (:func:`metered_modeled_hourly`); the cloud class is the forecast cloud
    class of each hour (snap.cloud_class_by_hour,
    SPEC §8) so a fog/overcast day trains its own cell, not a fixed "clear"
    one. When TRUE per-hour measured site energy is available
    (``site_measured_hourly``) each (class, part) cell carries its OWN
    measured/modeled pair — a real independent per-part signal. Otherwise the
    day's measured total is apportioned by the modeled shape (coarse
    fallback, daily ring only).
    """
    # Teilmengen-Regel: modeled side restricted to the metered planes; None
    # means the comparison is impossible (no metered plane / legacy snapshot
    # on a partially metered site) -> the day is skipped, never poisoned.
    metered_hourly = metered_modeled_hourly(
        site, snap, raw_hourly, layer="slow"
    )
    if metered_hourly is None:
        return []
    raw_hourly = metered_hourly
    measured_total = sum(
        float(v) for v in actuals.values() if isinstance(v, (int, float))
    )
    modeled_total = sum(raw_hourly.values())
    if modeled_total <= 0.0 or measured_total <= 0.0:
        return []
    if site_measured_hourly is None and any(
        raw_hourly.get(hour, 0.0) > 0.0 for hour in snap.cell_transition_hours
    ):
        # A daily label cannot separate measured energy in the excluded hours.
        return []

    # Aggregate modeled (+ measured, when hourly) per (cloud class, day part)
    # cell keyed on the forecast cloud class of each hour.
    cell_modeled: dict[tuple[str, str], float] = {}
    cell_measured: dict[tuple[str, str], float] = {}
    for hkey, wh in raw_hourly.items():
        if (
            site_measured_hourly is not None
            and hkey not in site_measured_hourly
        ):
            # A recorder gap is absence of evidence, never a zero-production
            # label. Keep modeled and measured sides on the same hour set.
            continue
        part = day_part(hkey)
        if part is None:
            continue
        cc = snap.training_cloud_class(hkey)
        if cc is None:
            continue
        key = (cc, part)
        cell_modeled[key] = cell_modeled.get(key, 0.0) + float(wh)
        if site_measured_hourly is not None:
            cell_measured[key] = cell_measured.get(key, 0.0) + float(
                site_measured_hourly[hkey]
            )

    samples: list[DayAheadSample] = []
    for (cc, part), modeled_wh in cell_modeled.items():
        if modeled_wh <= 0.0:
            continue
        if site_measured_hourly is not None:
            measured_wh = cell_measured.get((cc, part), 0.0)
        else:
            # Daily-only fallback: apportion the measured total by modeled
            # share of this cell (coarse; only when hourly actuals absent).
            measured_wh = measured_total * (modeled_wh / modeled_total)
        samples.append(
            DayAheadSample(
                cloud_class=cc,
                day_part=part,
                measured_wh=measured_wh,
                modeled_wh=modeled_wh,
            )
        )
    return samples


def train_channel(
    site: SiteConfig,
    state: ShademapState,
    channel: str,
    modeled: PlaneHourlyModeled,
    measured_by_hour: dict[str, float],
    *,
    censored_hours: set[str] | None = None,
) -> tuple[ShademapState, bool]:
    """EMA-update one channel's bins from its quasi-clear hourly samples.

    The neighbour-stability leg of the gate is applied to the MEASURED/
    modeled ratio sequence (not the smooth forecast kc): a
    lone bright measured hour between shaded ones is a fluctuation and is
    rejected.
    """
    plane = site.plane_by_name(channel)
    if plane is None:
        return state, False
    if censored_hours is None:
        censored_hours = shademap_mod.censored_actual_hours(
            site.groups, {channel: measured_by_hour}
        ).get(channel, set())
    # Storage is ALWAYS per plane (SPEC §9.2): each plane's learning is stored under
    # its OWN measurement channel (the plane name) forever. Grouping is applied
    # only at READ time (coordinator._build_shade_pool_map + effective_tau_pooled),
    # so it stays fully reversible — a dissolved group instantly reads each plane's
    # own channel again, with no data lost.
    store_channel = channel
    changed = False
    hkeys = sorted(modeled.beam_wh)
    blocked = censored_hours | {
        hkey for hkey in hkeys
        if modeled.beam_wh[hkey] > 0.0 and hkey not in censored_hours
        and (hour := _parse_hour(hkey)) is not None
        and hour_crosses_horizon(plane, hour, site.latitude, site.longitude)
    }
    # Precompute the measured/modeled-gated ratio per hour for the neighbour-
    # stability test (measured-side, not forecast-side).
    ratio_by_hour: dict[str, float] = {}
    for hkey in hkeys:
        beam = modeled.beam_wh.get(hkey, 0.0)
        diff = modeled.diffuse_wh.get(hkey, 0.0)
        if hkey in blocked:
            continue
        meas = measured_by_hour.get(hkey)
        denom = beam + diff
        if meas is not None and denom > 0.0:
            ratio_by_hour[hkey] = float(meas) / denom
    for idx, hkey in enumerate(hkeys):
        beam_wh = modeled.beam_wh.get(hkey, 0.0)
        diffuse_wh = modeled.diffuse_wh.get(hkey, 0.0)
        measured_wh = measured_by_hour.get(hkey)
        if measured_wh is None or beam_wh <= 0.0 or hkey in blocked:
            continue
        beam_share = beam_wh / (plane.wp) if plane.wp else 0.0
        dt = _parse_hour(hkey)
        if dt is None:
            continue
        mid = dt + timedelta(minutes=30)
        sun_az, sun_el = solpos.sun_position(
            mid, site.latitude, site.longitude
        )
        # Neighbour-slot stability on the MEASURED/modeled ratio: the smooth
        # forecast k_c cannot see a real cloud fluctuation, so the gate keys
        # on this slot's ratio vs the previous slot's (shared with backfill).
        this_ratio = ratio_by_hour.get(hkey)
        neighbour_ratio = (
            ratio_by_hour.get(hkeys[idx - 1]) if idx > 0 else None
        )
        try:
            doy = mid.timetuple().tm_yday
            prior = plane_physics.static_beam_tau(plane, sun_az, sun_el, doy)
            measured_t = shademap_mod.geometry_transmittance(
                measured=float(measured_wh), diffuse=diffuse_wh, beam=beam_wh,
                static_prior=prior, kc=modeled.kc.get(hkey, 0.0),
                sun_el=sun_el, beam_share=beam_share,
                stability_ratio=this_ratio, neighbour_ratio=neighbour_ratio,
            )
            if measured_t is None:
                continue
            updated = shademap_mod.update_bin(
                state,
                channel=store_channel,
                sun_az=sun_az,
                sun_el=sun_el,
                doy=doy,
                measured_t=measured_t,
                opaque_day=mid.astimezone(UTC).date().isoformat() if prior == 0.0 else None,
            )
            changed |= state is not updated
            state = updated
        except NotImplementedError:
            return state, False
        except Exception:  # pragma: no cover - defensive
            _LOGGER.debug("shademap update failed for %s", channel, exc_info=True)
            continue
    return state, changed
