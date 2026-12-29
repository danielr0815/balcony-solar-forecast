"""Owned data contracts for the pure forecast core.

This module imports NOTHING from Home Assistant. Everything here is a plain,
frozen dataclass over plain Python data so the physics core is testable with
bare pytest (SPEC §2). ``frozen`` protects attributes, not nested containers.
A producer owns its mappings/lists; consumers treat them as read-only. State
updates copy every container they change. Persisted/rollback snapshots cross
an ownership boundary through ``to_dict``/``from_dict`` and own their copies.

Conventions (all internal):
  - Azimuth 0 = North, clockwise (90 = East, 180 = South).
  - Tilt: degrees from horizontal (90 = vertical).
  - Time: timezone-aware UTC datetimes; 15-min slots; slot values are
    interval means (Open-Meteo backward-averaged); sun position uses the
    slot midpoint.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from math import isfinite

from ..const import (
    ALBEDO_DEFAULT,
    CONF_AC_ACTUAL_ENTITY,
    CONF_AC_ACTUAL_INVERT,
    CONF_ACTUAL_ENTITY,
    CONF_AZIMUTH,
    CONF_EFFICIENCY,
    CONF_GROUP_AC_LIMIT,
    CONF_GROUP_INVERTER_EFFICIENCY,
    CONF_GROUP_NAME,
    CONF_GROUP_PLANES,
    CONF_GROUPS,
    CONF_HORIZON,
    CONF_HZ_AZIMUTH,
    CONF_HZ_DIFFUSE_TAU,
    CONF_HZ_ELEVATION,
    CONF_HZ_SEASONAL,
    CONF_HZ_TAU,
    CONF_HZ_TAU_BARE,
    CONF_HZ_TAU_LEAFED,
    CONF_HZ_TAU_POINTS,
    CONF_HZ_TAU_POINTS_BARE,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PLANE_DISPLAY_NAME,
    CONF_PLANE_NAME,
    CONF_PLANES,
    CONF_ROSS_COEFF,
    CONF_SHADE_GROUP,
    CONF_SITE_ALBEDO,
    CONF_SITE_BEAM_GAIN,
    CONF_TILT,
    CONF_WP,
    DAY_AHEAD_BIAS_MAX,
    DAY_AHEAD_BIAS_MIN,
    DAY_AHEAD_BIAS_NEUTRAL,
    DEFAULT_DAY_AHEAD_BIAS_ENABLED,
    DEFAULT_EFFICIENCY,
    DEFAULT_FAST_LEARNER_ENABLED,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_SLOW_LEARNER_ENABLED,
    DROPOUT_REASON_DEAD_CHANNEL,
    DROPOUT_REASON_FROZEN_CHANNEL,
    DROPOUT_REASON_IMPLAUSIBLE_CHANNEL,
    DROPOUT_REASON_LOW_COVERAGE,
    INVERTER_EFFICIENCY_MAX,
    INVERTER_EFFICIENCY_MIN,
    RLS_INIT_COVARIANCE,
    SHADEMAP_OPAQUE_MIN_EVIDENCE_DAYS,
    SHADEMAP_TAU_MAX,
    SHADEMAP_TAU_MIN,
    SITE_ALBEDO_MAX,
    SITE_ALBEDO_MIN,
    SITE_BEAM_GAIN_MAX,
    SITE_BEAM_GAIN_MIN,
    SLOT_SECONDS,
)
from .archive_types import IssuedSnapshot as IssuedSnapshot
from .archive_types import PlaneHourlyModeled as PlaneHourlyModeled

_LOGGER = logging.getLogger(__name__)

__all__ = [
    "HorizonRow",
    "PlaneConfig",
    "InverterGroup",
    "SiteConfig",
    "WeatherSlot",
    "WeatherSeries",
    "PlaneResult",
    "ForecastResult",
    # learning contract (v0.2.0 + v0.3.0)
    "LearnerConfig",
    "PlaneSlotBreakdown",
    "BiasCell",
    "BiasState",
    "ShademapBin",
    "ShademapState",
    "InverterCalState",
    "DriftState",
    "LearnerSnapshot",
    "IssuedSnapshot",
    "PlaneHourlyModeled",
    # v0.4 contract: scoreboard + quantiles
    "DayScore",
    "ScoreboardState",
    "QuantileBands",
    "QuantileState",
]


@dataclass(frozen=True, slots=True)
class HorizonRow:
    """One breakpoint of a plane's horizon profile.

    ``elevation_deg`` is the horizon-line elevation at ``azimuth_deg``
    (0=N clockwise). Values between rows are linearly interpolated. ``tau``
    is the beam transmittance (0 = opaque, 1 = clear) applied to
    beam+circumsolar when the sun sits below this line.

    When ``seasonal`` is True the effective tau ramps between ``tau_bare``
    (winter/leafless) and ``tau_leafed`` (summer) via a cosine foliage ramp
    (SPEC §5.1); ``tau`` then holds the leafed value as a static fallback.

    ``tau_points`` (optional, v0.22) is an inline elevation profile
    ``((el, tau), ...)`` that makes the transmittance a piecewise-linear
    function of the SUN elevation *below* the ``elevation_deg`` edge (above the
    edge tau is 1 / the learned blend, unchanged). It is the leafed profile;
    ``tau_points_bare`` (same el raster) optionally supplies the bare-winter
    profile for a ``seasonal`` row (foliage blend per knot). A row without
    ``tau_points`` keeps the scalar ``tau`` semantics exactly (backward
    compatible). Both are tuples of tuples so the frozen row stays hashable and
    the ``horizon.py`` ``lru_cache`` memos keep working.

    ``diffuse_tau`` (optional, v0.22 D2) overrides the beam tau for the
    DIFFUSE sky-view integral ONLY: it is the effective radiance of the blocked
    sector relative to the open sky (a bright wall reflects ~0.5), so a walled
    row can lift the isotropic diffuse floor while its beam stays fully opaque.
    It is NOT a transmission (SPEC §5.1). Default None == the diffuse keeps using
    the beam ``tau`` / ``tau_points`` (pre-0.22 behaviour); the beam path is
    byte-untouched regardless. Independent of ``tau``/``tau_points`` (a
    semi-transparent tree row MAY carry it too).
    """

    azimuth_deg: float
    elevation_deg: float
    tau: float
    seasonal: bool = False
    tau_leafed: float | None = None
    tau_bare: float | None = None
    tau_points: tuple[tuple[float, float], ...] | None = None
    tau_points_bare: tuple[tuple[float, float], ...] | None = None
    diffuse_tau: float | None = None

    @staticmethod
    def _points_from(raw: object) -> tuple[tuple[float, float], ...] | None:
        """Parse a raw ``[[el, tau], ...]`` list into a tuple of float pairs.

        Returns None when the field is absent (``raw is None``) so an old config
        round-trips without the key. A present list is coerced pair-by-pair;
        malformed entries raise (caught at the validation boundary as
        ``site_malformed``), an empty list becomes an empty tuple (rejected by
        the range validator, which requires 1..12 pairs).
        """
        if raw is None:
            return None
        return tuple((float(p[0]), float(p[1])) for p in raw)

    @classmethod
    def from_dict(cls, d: dict) -> HorizonRow:
        return cls(
            azimuth_deg=float(d[CONF_HZ_AZIMUTH]),
            elevation_deg=float(d[CONF_HZ_ELEVATION]),
            tau=float(d[CONF_HZ_TAU]),
            seasonal=bool(d.get(CONF_HZ_SEASONAL, False)),
            tau_leafed=(
                None if d.get(CONF_HZ_TAU_LEAFED) is None
                else float(d[CONF_HZ_TAU_LEAFED])
            ),
            tau_bare=(
                None if d.get(CONF_HZ_TAU_BARE) is None
                else float(d[CONF_HZ_TAU_BARE])
            ),
            tau_points=cls._points_from(d.get(CONF_HZ_TAU_POINTS)),
            tau_points_bare=cls._points_from(d.get(CONF_HZ_TAU_POINTS_BARE)),
            diffuse_tau=(
                None if d.get(CONF_HZ_DIFFUSE_TAU) is None
                else float(d[CONF_HZ_DIFFUSE_TAU])
            ),
        )

    def to_dict(self) -> dict:
        d: dict = {
            CONF_HZ_AZIMUTH: self.azimuth_deg,
            CONF_HZ_ELEVATION: self.elevation_deg,
            CONF_HZ_TAU: self.tau,
        }
        if self.seasonal:
            d[CONF_HZ_SEASONAL] = True
            if self.tau_leafed is not None:
                d[CONF_HZ_TAU_LEAFED] = self.tau_leafed
            if self.tau_bare is not None:
                d[CONF_HZ_TAU_BARE] = self.tau_bare
        # Only-when-set serialisation (mirrors seasonal / shade_group / ross):
        # a row without an elevation profile round-trips to the exact pre-0.22
        # dict — no new key — so old configs stay byte-identical.
        if self.tau_points:
            d[CONF_HZ_TAU_POINTS] = [[el, t] for el, t in self.tau_points]
        if self.tau_points_bare:
            d[CONF_HZ_TAU_POINTS_BARE] = [[el, t] for el, t in self.tau_points_bare]
        # Only-when-set (v0.22 D2): a row without a diffuse override round-trips
        # to the exact dict it came from — no new key — so old configs stay
        # byte-identical.
        if self.diffuse_tau is not None:
            d[CONF_HZ_DIFFUSE_TAU] = self.diffuse_tau
        return d


@dataclass(frozen=True, slots=True)
class PlaneConfig:
    """A single module plane (one MPPT / measurement channel).

    ``horizon`` is kept sorted by ascending azimuth (validated at the config
    boundary). ``actual_entity`` is the HA entity id of the measured DC power
    for this plane; it is opaque to the pure core (used only by the logger).

    ``shade_group`` (optional) pools the SLOW learner: planes sharing the same
    non-empty ``shade_group`` learn ONE shademap channel instead of one per
    plane. The obstruction geometry (a building edge, a tree line) is a property
    of the SITE, not of one module — all planes on the same balcony see the same
    sky occlusion; only the IMPACT differs by orientation, which the engine
    already handles per plane via the beam share (SPEC §9.2). Default None ==
    per-plane channel (backward compatible). :attr:`shade_channel` is THE single
    definition of the plane→channel mapping.

    ``ross_coeff`` (optional) overrides the default Ross cell-temperature
    coefficient (const ``ROSS_COEFF``) for this plane. Mounting geometry sets it
    — a free-standing, well-ventilated module runs cooler (~0.02) than a
    facade-parallel one with poor back-ventilation (~0.056). Default None ==
    use the global default (backward compatible).
    """

    name: str
    azimuth_deg: float  # 0=N clockwise
    tilt_deg: float  # from horizontal, 90 = vertical
    wp: float  # STC peak power, watts
    efficiency: float = DEFAULT_EFFICIENCY
    horizon: tuple[HorizonRow, ...] = ()
    actual_entity: str | None = None
    shade_group: str | None = None
    ross_coeff: float | None = None
    display_name: str | None = None

    @property
    def label(self) -> str:
        """Editable presentation, independent of the persisted ``name`` identity."""
        return self.display_name or self.name

    @property
    def shade_channel(self) -> str:
        """The shademap channel this plane trains / reads (SPEC §9.2).

        ``shade_group`` when set, else the plane name — so grouped planes pool
        their shade learning into one channel while a plain plane keeps its own
        per-plane channel (backward compatible). This is THE single definition
        of the mapping; the glue (coordinator / nightly trainer / backfill) all
        route through it.
        """
        return self.shade_group or self.name

    @classmethod
    def from_dict(cls, d: dict) -> PlaneConfig:
        horizon = tuple(
            HorizonRow.from_dict(r) for r in d.get(CONF_HORIZON, [])
        )
        # An empty / whitespace-only group means "no group" (backward compatible
        # with a blank object-editor field): normalise it to None.
        raw_group = d.get(CONF_SHADE_GROUP)
        shade_group = raw_group.strip() or None if isinstance(raw_group, str) else None
        return cls(
            name=str(d[CONF_PLANE_NAME]),
            display_name=(d[CONF_PLANE_DISPLAY_NAME].strip()
                          if isinstance(d.get(CONF_PLANE_DISPLAY_NAME), str) else None),
            azimuth_deg=float(d[CONF_AZIMUTH]),
            tilt_deg=float(d[CONF_TILT]),
            wp=float(d[CONF_WP]),
            efficiency=float(d.get(CONF_EFFICIENCY, DEFAULT_EFFICIENCY)),
            horizon=horizon,
            actual_entity=d.get(CONF_ACTUAL_ENTITY),
            shade_group=shade_group,
            ross_coeff=(
                None if d.get(CONF_ROSS_COEFF) is None
                else float(d[CONF_ROSS_COEFF])
            ),
        )

    def to_dict(self) -> dict:
        d: dict = {
            CONF_PLANE_NAME: self.name,
            CONF_AZIMUTH: self.azimuth_deg,
            CONF_TILT: self.tilt_deg,
            CONF_WP: self.wp,
            CONF_EFFICIENCY: self.efficiency,
            CONF_HORIZON: [r.to_dict() for r in self.horizon],
            CONF_ACTUAL_ENTITY: self.actual_entity,
        }
        # Write the group only when set, so an ungrouped plane round-trips to the
        # exact v0.10 dict (no new key) — backward compatible.
        if self.shade_group:
            d[CONF_SHADE_GROUP] = self.shade_group
        # Same for the Ross override: only emit the key when the operator set it,
        # so a default plane round-trips without the new field.
        if self.ross_coeff is not None:
            d[CONF_ROSS_COEFF] = self.ross_coeff
        if self.display_name is not None:
            d[CONF_PLANE_DISPLAY_NAME] = self.display_name
        return d


@dataclass(frozen=True, slots=True)
class InverterGroup:
    """One inverter with a shared AC clamp over its member planes (ports).

    ``inverter_efficiency`` (optional) is this group's DC->AC micro-inverter
    conversion efficiency eta_inv, used by ``electrical.clamp_groups_ac`` to
    derive the served AC power (AC = min(eta_inv * sum(DC), ac_limit_w)) and the
    corrected DC clip point (ac_limit_w / eta_inv, where the ports really clip —
    the micro-inverter clips AC and back-drives the MPP). Default
    ``DEFAULT_INVERTER_EFFICIENCY`` (HMS-800W-2T class); loaded values are
    clamped to [INVERTER_EFFICIENCY_MIN, INVERTER_EFFICIENCY_MAX]. Distinct from
    the DC-side ``PlaneConfig.efficiency``.
    """

    name: str
    plane_names: tuple[str, ...]
    ac_limit_w: float
    inverter_efficiency: float = DEFAULT_INVERTER_EFFICIENCY
    # Optional positive inverter output. Diagnostic only, never a site meter.
    ac_actual_entity: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> InverterGroup:
        sensor = d.get(CONF_AC_ACTUAL_ENTITY)
        return cls(
            name=str(d[CONF_GROUP_NAME]),
            plane_names=tuple(str(p) for p in d.get(CONF_GROUP_PLANES, [])),
            ac_limit_w=float(d[CONF_GROUP_AC_LIMIT]),
            ac_actual_entity=(sensor.strip().lower() or None) if isinstance(sensor, str) else None,
            inverter_efficiency=_clamp(
                _safe_float(
                    d.get(CONF_GROUP_INVERTER_EFFICIENCY, DEFAULT_INVERTER_EFFICIENCY),
                    DEFAULT_INVERTER_EFFICIENCY,
                ),
                INVERTER_EFFICIENCY_MIN,
                INVERTER_EFFICIENCY_MAX,
            ),
        )

    def to_dict(self) -> dict:
        d: dict = {
            CONF_GROUP_NAME: self.name,
            CONF_GROUP_PLANES: list(self.plane_names),
            CONF_GROUP_AC_LIMIT: self.ac_limit_w,
        }
        # Write the efficiency only when the operator overrode the default, so a
        # default group round-trips to the exact pre-AC dict (no new key) —
        # backward compatible, mirroring the shade_group / ross_coeff convention.
        if self.inverter_efficiency != DEFAULT_INVERTER_EFFICIENCY:
            d[CONF_GROUP_INVERTER_EFFICIENCY] = self.inverter_efficiency
        if self.ac_actual_entity:
            d[CONF_AC_ACTUAL_ENTITY] = self.ac_actual_entity
        return d


@dataclass(frozen=True, slots=True)
class SiteConfig:
    """Full editable site: location + planes + inverter groups.

    Round-trips through ``from_dict``/``to_dict`` for the config-flow object
    selector. ``actual_entity`` lives on each plane (see PlaneConfig).

    ``ac_actual_entity`` (optional) is the HA entity id of the TOTAL AC meter
    behind all inverters. Only this aggregate meter can calibrate the site.
    An inverter's optional sensor is reserved for measurement diagnostics.

    ``ac_actual_invert`` (optional) negates that meter's reading at the read
    boundary — the operator's meter can report the fed-in balcony-solar AC as a
    NEGATED value; default False.

    ``albedo`` (optional, v0.20) is the site's ground albedo for the
    reflected-diffuse term; None == use ALBEDO_DEFAULT. Clamped to
    [SITE_ALBEDO_MIN, SITE_ALBEDO_MAX] on load; snow days still override with
    ALBEDO_SNOW (the engine's snow gate runs on top of this base value).

    ``bifacial_beam_gain`` (optional, forensik T6) is a multiplicative factor on
    the beam+circumsolar POA (the DIRECT share only); None == use
    BEAM_GAIN_DEFAULT (1.0, identity => no behaviour change for existing users).
    Clamped to [SITE_BEAM_GAIN_MIN, SITE_BEAM_GAIN_MAX] on load. It lifts the
    honestly under-modeled direct beam on clear mornings into the RAW physics
    (the reference site validated ~1.23), so the learned transmittance and
    day-ahead-bias cells — both bounded by their configured limits —
    stop absorbing the deficit.
    """

    latitude: float
    longitude: float
    planes: tuple[PlaneConfig, ...]
    groups: tuple[InverterGroup, ...]
    ac_actual_entity: str | None = None
    ac_actual_invert: bool = False
    albedo: float | None = None
    bifacial_beam_gain: float | None = None

    @classmethod
    def from_dict(cls, d: dict) -> SiteConfig:
        # Empty / whitespace-only entity id means "not configured" — normalise to
        # None (mirrors PlaneConfig.shade_group's blank-field handling).
        raw_ac = d.get(CONF_AC_ACTUAL_ENTITY)
        ac_actual_entity = (
            raw_ac.strip() or None if isinstance(raw_ac, str) else None
        )
        # Optional site albedo: non-numeric / absent -> None (ALBEDO_DEFAULT
        # applies); a numeric value is clamped into the physical band so a
        # hand-edited JSON can never push the diffuse floor to absurd values.
        raw_albedo = d.get(CONF_SITE_ALBEDO)
        albedo: float | None
        try:
            albedo = float(raw_albedo) if raw_albedo is not None else None
        except (TypeError, ValueError):
            albedo = None
        if albedo is not None:
            albedo = max(SITE_ALBEDO_MIN, min(SITE_ALBEDO_MAX, albedo))
        # Optional beam gain (forensik T6): same only-when-set + clamp convention
        # as the albedo above; a hand-edited JSON can never push the direct share
        # outside the physical band [SITE_BEAM_GAIN_MIN, SITE_BEAM_GAIN_MAX].
        raw_beam_gain = d.get(CONF_SITE_BEAM_GAIN)
        beam_gain: float | None
        try:
            beam_gain = (
                float(raw_beam_gain) if raw_beam_gain is not None else None
            )
        except (TypeError, ValueError):
            beam_gain = None
        if beam_gain is not None:
            beam_gain = max(
                SITE_BEAM_GAIN_MIN, min(SITE_BEAM_GAIN_MAX, beam_gain)
            )
        return cls(
            latitude=float(d[CONF_LATITUDE]),
            longitude=float(d[CONF_LONGITUDE]),
            planes=tuple(
                PlaneConfig.from_dict(p) for p in d.get(CONF_PLANES, [])
            ),
            groups=tuple(
                InverterGroup.from_dict(g) for g in d.get(CONF_GROUPS, [])
            ),
            ac_actual_entity=ac_actual_entity,
            ac_actual_invert=bool(d.get(CONF_AC_ACTUAL_INVERT, False)),
            albedo=albedo,
            bifacial_beam_gain=beam_gain,
        )

    def to_dict(self) -> dict:
        d: dict = {
            CONF_LATITUDE: self.latitude,
            CONF_LONGITUDE: self.longitude,
            CONF_PLANES: [p.to_dict() for p in self.planes],
            CONF_GROUPS: [g.to_dict() for g in self.groups],
        }
        # Write the meter only when set, so a site without it round-trips to the
        # exact pre-AC dict (no new key) — mirrors PlaneConfig.shade_group.
        if self.ac_actual_entity:
            d[CONF_AC_ACTUAL_ENTITY] = self.ac_actual_entity
        # Write the invert flag only when True, so a default site round-trips
        # without the new key (same only-when-set convention).
        if self.ac_actual_invert:
            d[CONF_AC_ACTUAL_INVERT] = self.ac_actual_invert
        # Same only-when-set convention for the optional site albedo (v0.20).
        if self.albedo is not None:
            d[CONF_SITE_ALBEDO] = self.albedo
        # Same only-when-set convention for the optional beam gain (forensik T6).
        if self.bifacial_beam_gain is not None:
            d[CONF_SITE_BEAM_GAIN] = self.bifacial_beam_gain
        return d

    def plane_by_name(self, name: str) -> PlaneConfig | None:
        """Return the plane with ``name`` or None."""
        for p in self.planes:
            if p.name == name:
                return p
        return None


@dataclass(frozen=True, slots=True)
class WeatherSlot:
    """One 15-min weather sample; irradiance values are interval means.

    Hourly fields (clouds, visibility, snow) are carried forward from the
    hourly Open-Meteo arrays onto each 15-min slot by the fetcher.
    """

    start: datetime  # slot start, tz-aware UTC (value = mean over [start, start+15min))
    ghi: float  # global horizontal irradiance, W/m^2
    dni: float  # direct normal irradiance, W/m^2
    dhi: float  # diffuse horizontal irradiance, W/m^2
    temp_c: float | None  # 2 m air temperature, deg C; None == unknown (slot unusable)
    cloud_low: float = 0.0  # %
    cloud_mid: float = 0.0  # %
    cloud_high: float = 0.0  # %
    # None == UNKNOWN (provider hole), never a fog reading: 0.0 is a REAL
    # measured 0 m visibility (dense fog). The fetcher must not fabricate the
    # old 0.0 sentinel — classify_cloud reads it as fog (SPEC §8).
    visibility_m: float | None = None  # m
    snowfall_cm: float = 0.0  # cm (hourly)
    snow_depth_m: float = 0.0  # m
    # A numeric zero may be a real observation of darkness. Preserve provider
    # gaps separately from the dense numeric series used by readers of a slot.
    radiation_complete: bool = True
    # The ensemble denominator needs GHI even when other inputs are missing.
    ghi_present: bool = True

    @property
    def usable(self) -> bool:
        """Whether this slot has the complete radiation and temperature inputs."""
        return self.radiation_complete and all(
            value is not None and isfinite(value)
            for value in (self.ghi, self.dni, self.dhi, self.temp_c)
        )

    @property
    def midpoint(self) -> datetime:
        """Slot midpoint (used for sun position)."""
        from datetime import timedelta

        return self.start + timedelta(seconds=SLOT_SECONDS / 2.0)


@dataclass(frozen=True, slots=True)
class WeatherSeries:
    """Ordered 15-min weather slots for the whole forecast window."""

    slots: tuple[WeatherSlot, ...]

    def __len__(self) -> int:
        return len(self.slots)

    def __iter__(self):
        return iter(self.slots)


@dataclass(frozen=True, slots=True)
class PlaneResult:
    """Per-plane forecast: aligned 15-min instantaneous DC power (W).

    ``watts`` is the CORRECTED (learner-applied) per-plane clamped power, kept
    as the primary field so every existing caller (coordinator plane_watts,
    tests) is unchanged. The additive fields below carry the raw physics
    breakdown the SLOW learner (shademap) needs to train the beam-referenced
    transmittance ``T = (P_measured - P_diffuse_modeled) / P_beam_modeled``
    (SPEC §9.1) and the attribution diagnostics (raw vs corrected, SPEC §16.2).
    All additive fields default to empty so v0.1 constructions still work.

      - ``raw_watts``: pure-physics per-plane clamped power (learner OFF).
      - ``slow_watts``: shademap-only per-plane clamped power, before the
        day-ahead and Intraday factors. This is the exact reference curve for
        the fast learners and partial-metering attribution.
      - ``beam_watts`` / ``diffuse_watts``: modeled DC power attributable to
        the beam+circumsolar vs. the diffuse+ground POA components, pre-clamp
        (the shademap references beam only; diffuse is the shade floor).
      - ``kc``: per-slot clear-sky index at the sun position (learner gate).

    All aligned to the ForecastResult ``slot_starts``.
    """

    name: str
    watts: tuple[float, ...]  # CORRECTED per-plane clamped power, aligned to starts
    raw_watts: tuple[float, ...] = ()      # pure-physics per-plane clamped power
    slow_watts: tuple[float, ...] = ()     # shademap-only, before slot factor
    beam_watts: tuple[float, ...] = ()     # modeled DC from beam+circumsolar POA
    diffuse_watts: tuple[float, ...] = ()  # modeled DC from diffuse+ground POA
    kc: tuple[float, ...] = ()             # clear-sky index per slot (gate)
    # --- SLOW-learner training reference (SPEC §9.1, FIX-3) ---
    # The shademap trains T = (P_measured - P_diffuse) / P_beam where the beam
    # reference must be the UNGATED, unclamped, un-factored beam+circumsolar DC
    # (raw physics with static tau := 1). Sourcing the trainer from the gated /
    # clamped / slot-factored ``beam_watts`` above would make T self-referential
    # (learned T ≈ true_t / applied_tau, whose fixed point is sqrt(true_t)) and
    # leave a wall bin (static tau 0) with ~0 modeled beam, untrainable. These
    # two series mirror scripts/backfill.reconstruct_plane_hour exactly.
    beam_ref_watts: tuple[float, ...] = ()     # UNGATED beam+circumsolar DC (pre-clamp, no slot factor)
    diffuse_ref_watts: tuple[float, ...] = ()  # raw diffuse+ground DC floor (same reference frame)


@dataclass(frozen=True, slots=True)
class ForecastResult:
    """Engine output: aligned 15-min power plus hourly energy roll-ups.

    ``slot_starts`` are the tz-aware UTC 15-min slot starts every power list
    is aligned to. ``total_watts`` is the DC site total (the AC-clamped DC
    curve that remains the learning / scoreboard truth). Hourly Wh dicts are
    keyed by ISO-8601 UTC hour start (for the energy sensors and the
    ``async_get_solar_forecast`` hook).

    AC curve: ``ac_watts`` / ``ac_hourly_wh`` / ``ac_daily_kwh`` convert the
    actually served postclip plane DC through each inverter group's efficiency
    and AC clamp
    (``electrical.clamp_groups_ac``) — the physically-correct AC the site
    delivers. The DC fields above are UNCHANGED by this phase and remain the
    self-learning / scoreboard / kill-gate truth. All AC fields default empty
    so every existing constructor stays valid.
    """

    slot_starts: tuple[datetime, ...]
    total_watts: tuple[float, ...]
    plane_results: tuple[PlaneResult, ...]
    hourly_wh: Mapping[str, float]  # {iso_utc_hour: Wh} site total
    daily_kwh: Mapping[str, float] = field(default_factory=dict)  # {iso_date: kWh}
    # --- AC-side served curve (Phase 1, SPEC AC-side forecast) ---
    # Corrected unclamped plane DC run through each group's eta_inv + AC clamp
    # (electrical.clamp_groups_ac). Additive: default empty so a DC-only build
    # (and every direct constructor / cached result) round-trips unchanged. The
    # DC ``total_watts`` / ``hourly_wh`` / ``daily_kwh`` above stay the learner
    # truth; these are the physical AC the inverters put out.
    ac_watts: tuple[float, ...] = ()  # per-slot site AC total, aligned to slot_starts
    ac_hourly_wh: Mapping[str, float] = field(default_factory=dict)  # {iso_utc_hour: Wh}
    ac_daily_kwh: Mapping[str, float] = field(default_factory=dict)  # {iso_date: kWh}
    # --- Dual-curve attribution (v0.2.0 + v0.3.0, SPEC §9/§16.2) ---
    # ``total_watts`` / ``hourly_wh`` / ``daily_kwh`` above are the CORRECTED
    # (served) curve. The additive fields below carry the pure-physics RAW
    # curve so the coordinator can snapshot BOTH nightly, expose raw-vs-
    # corrected MAE in diagnostics, and the drift monitor can compare the
    # served curve against physics. All default empty so a v0.1 engine build
    # (raw == corrected, learners off) round-trips unchanged.
    raw_total_watts: tuple[float, ...] = ()          # pure-physics site total
    raw_hourly_wh: Mapping[str, float] = field(default_factory=dict)  # {iso_hour: Wh}
    raw_daily_kwh: Mapping[str, float] = field(default_factory=dict)  # {iso_date: kWh}
    # PRE-re-clamp corrected site total per slot: ``sum(cor_clamped * factor)``
    # BEFORE the second AC clamp, aligned to ``slot_starts``. The served
    # ``total_watts`` is this same series AFTER the second clamp, so a slot where
    # ``corrected_unclamped_watts[i] - total_watts[i] > 0`` is one where the
    # re-clamp bit (the up-corrected curve hit the inverter ceiling). The
    # coordinator's ``energy_today_kwh`` day-ahead strip needs this to tell a
    # clamped slot (where dividing the intraday factor back out would understate
    # the headline — the factor never reached the served value) from an
    # unclamped one. Empty () on a v0.1 / older cached result => strip falls back
    # to divide-always (SPEC §14.1).
    corrected_unclamped_watts: tuple[float, ...] = ()
    # Physical AC-clamp ceiling per slot, aligned to ``slot_starts``: the group
    # DC limits + the ungrouped (ceiling-free) planes' corrected DC watts. The
    # day-ahead headline strip (SPEC §14.1) caps a re-clamped slot's SCALAR-FREE
    # value at this ceiling (``min(corrected_unclamped/factor, ceiling)``) instead
    # of keeping the served, scalar-inflated ceiling — dividing the factor out on
    # a clamped slot understated the headline, keeping the served ceiling ballooned
    # it under a large intraday scalar (IRC-4/FOR-7). Empty () on a v0.1 / older
    # cached result => the strip keeps the served value (legacy divide-always).
    slot_ceilings: tuple[float, ...] = ()
    # Which learner layer(s) shaped ``total_watts`` this cycle
    # (const.CORRECTION_SOURCE_*). Empty string == not yet set by the engine.
    correction_source: str = ""
    # --- Quantile bands (v0.4, SPEC §11.2) ---
    # Plane-agnostic TOTAL site power band curves, aligned to ``slot_starts``,
    # in the SAME 15-min instantaneous-watts frame as ``total_watts``. The
    # engine fills these only when a QuantileState is injected via hooks;
    # otherwise they stay empty and every consumer treats "no band" as
    # band == corrected (P50 == corrected, no fabricated spread). ``p50_watts``
    # is the empirical-median-multiplied curve, which need NOT equal
    # ``total_watts`` (a bin's P50 multiplier can differ from 1.0); consumers
    # that want the raw served curve keep using ``total_watts``.
    p10_watts: tuple[float, ...] = ()
    p50_watts: tuple[float, ...] = ()
    p90_watts: tuple[float, ...] = ()
    # Hourly Wh roll-ups of the three band curves (keyed by ISO-8601 UTC hour),
    # mirroring ``hourly_wh`` for the corrected curve. Empty when no bands.
    p10_hourly_wh: Mapping[str, float] = field(default_factory=dict)
    p50_hourly_wh: Mapping[str, float] = field(default_factory=dict)
    p90_hourly_wh: Mapping[str, float] = field(default_factory=dict)
    # --- AC-side day-ahead + band analogues (Phase 2, SPEC AC-side forecast) ---
    # PRE-AC-clamp AC total per slot: Sum_planes eta(group) * (cor_unclamped * factor)
    # BEFORE the inverter AC clamp bites, aligned to ``slot_starts`` — the AC
    # analogue of ``corrected_unclamped_watts``. The served ``ac_watts`` is this
    # same series AFTER the per-group AC clamp, so a slot where
    # ``ac_corrected_unclamped_watts[i] - ac_watts[i] > 0`` is one where the AC
    # clamp bit; the coordinator's AC day-ahead strip reads it to tell a clamped
    # slot (ceiling kept) from an unclamped one (factor divided out). Empty () on a
    # v0.1 / older cached result => strip falls back to divide-always (SPEC §14.1).
    ac_corrected_unclamped_watts: tuple[float, ...] = ()
    # AC analogue of ``slot_ceilings``: the group AC limits + the ungrouped
    # planes' served AC watts per slot. Feeds the AC day-ahead headline strip.
    ac_slot_ceilings: tuple[float, ...] = ()
    # Per-slot AC P10 band watts (``min(ac_watts * bf10, ac_ceiling)``), aligned
    # to ``slot_starts`` — the per-slot source the DAILY P10 headline strips the
    # intraday scalar out of (FOR-7): a spike must not lift the whole band, so the
    # daily P10 aggregate divides the transient factor back out on each slot while
    # the served band curve keeps it. Empty when no bands were issued this cycle.
    ac_p10_watts: tuple[float, ...] = ()
    # Per-slot AC P90 band watts — the P90 sibling of ``ac_p10_watts`` (same
    # per-slot ceiling cap). Backs the served 15-min ``wh_period_ac_p90`` curve
    # attribute (SPEC §14.4). The central point forecast is ac_watts; this
    # contract carries no empirical AC median.
    # Empty when no bands were issued this cycle.
    ac_p90_watts: tuple[float, ...] = ()
    # Hourly Wh roll-ups of the AC P10 / P90 band curves (keyed by ISO-8601 UTC
    # hour, the SAME keys as ``ac_hourly_wh``). The AC analogue of
    # ``p10_hourly_wh`` / ``p90_hourly_wh``: per slot ac_band_watts =
    # min(ac_watts * band_factor, ac_ceiling), ac_ceiling = sum of group AC limits
    # (+ any ungrouped-plane AC). Filled only when the DC bands are present
    # (band_by_slot active); empty otherwise. The central point forecast is not
    # necessarily the empirical median and may lie outside the P10/P90 interval.
    ac_p10_hourly_wh: Mapping[str, float] = field(default_factory=dict)
    ac_p90_hourly_wh: Mapping[str, float] = field(default_factory=dict)
    # The corrected curves with only shademap and day-ahead bias. Apply group
    # limits before summing, since a site-wide ceiling cannot reverse clipping.
    dayahead_watts: tuple[float, ...] = ()
    ac_dayahead_watts: tuple[float, ...] = ()
    # Gap positions stay aligned in the served curves but cannot supply labels.
    invalid_weather_slots: frozenset[datetime] = frozenset()
    night_zero_slots: frozenset[datetime] = frozenset()

def default_albedo() -> float:
    """Convenience re-export of the default ground albedo."""
    return ALBEDO_DEFAULT


# ===========================================================================
# LEARNING CONTRACT dataclasses (v0.2.0 + v0.3.0 — SPEC §9/§11/§16.2)
# ---------------------------------------------------------------------------
# All frozen, plain-JSON (de)serialisable, HA-free. Owners (bias / shademap /
# engine / store / coordinator) share ONLY these types + the const tunables.
# Every load path is validate-and-clamp: a corrupt blob yields a neutral
# state (factors 1.0 / empty bins), NEVER a raised exception (SPEC §16.4 "Store
# validate-and-clamp beim Laden — korrupt => Faktoren 1,0, nie Setup-Crash").
# ===========================================================================


def _clamp(v: float, lo: float, hi: float) -> float:
    """Clamp ``v`` into [lo, hi]; NaN/inf-safe (returns lo on non-finite)."""
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return lo
    if f != f or f in (float("inf"), float("-inf")):  # NaN / inf guard
        return lo
    return lo if f < lo else hi if f > hi else f


def _safe_int(v: object, default: int = 0, *, minimum: int | None = None) -> int:
    """Coerce ``v`` to an int, returning ``default`` on any garbage.

    The validate-and-clamp contract (SPEC §16.4) forbids a raised exception on
    load: a corrupt blob with a string / NaN / None where an int belongs must
    degrade to the default, NEVER propagate a ValueError up through
    ``store.validate_state`` into setup. ``minimum`` (when given) floors the
    result so a negative count can never leak in.
    """
    try:
        i = int(v)
    except (TypeError, ValueError, OverflowError):
        i = default
    if i != i:  # pragma: no cover - int() never returns NaN, defensive only
        i = default
    if minimum is not None and i < minimum:
        return minimum
    return i


def _safe_float(v: object, default: float = 0.0, *, minimum: float | None = None) -> float:
    """Coerce ``v`` to a finite float, returning ``default`` on any garbage.

    Same validate-and-clamp guarantee as :func:`_safe_int` for the covariance /
    MAE scalars that would otherwise call bare ``float()`` on a string / NaN and
    crash setup.
    """
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return default
    if f != f or f in (float("inf"), float("-inf")):
        return default
    if minimum is not None and f < minimum:
        return minimum
    return f


def _finite_json_float(value: object) -> float | None:
    """Accept finite JSON numbers, including integers representable as a float."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    number = _safe_float(value, default=float("nan"))
    return number if isfinite(number) else None


def _version_guard(name: str, d: dict, current: int) -> bool:
    """True when the blob's section ``version`` equals the CURRENT one.

    SPEC §16.1 (the Docstrings of BiasState / ShademapState / ScoreboardState
    promised this before it was enforced): an unknown / FUTURE section version
    is DISCARDED with a warning rather than guessed at — a restructured v2
    layout read by v1 code would silently mis-train every cell. A missing
    version defaults to the current one (legacy blobs predate the field).
    """
    version = _safe_int(d.get("version", current), current)
    if version != current:
        _LOGGER.warning(
            "%s: unknown section version %r (current: %d) — state discarded",
            name, d.get("version"), current,
        )
        return False
    return True


def _quantile_entries_to_pairs(entries: object) -> list:
    """Normalise a QuantileState bin's entries to ``[iso_date, relerr]`` pairs.

    Tolerant, no-clamp companion to ``QuantileState.from_dict``: a bare number
    (legacy un-dated sample) becomes ``["", number]``, a well-formed pair is
    copied through (a non-str date coerced to ``""``), and anything else is
    dropped. Used by ``to_dict`` so a directly-constructed state carrying bare
    floats still serialises to the canonical pair shape. Values are NOT re-clamped
    here (that is the load-time contract); this only fixes the container shape.
    """
    out: list = []
    if not isinstance(entries, (list, tuple)):
        return out
    for x in entries:
        if isinstance(x, (list, tuple)):
            if len(x) != 2 or not isinstance(x[1], (int, float)):
                continue
            iso = x[0] if isinstance(x[0], str) else ""
            out.append([iso, x[1]])
        elif isinstance(x, (int, float)):
            out.append(["", x])
    return out


@dataclass(frozen=True, slots=True)
class LearnerConfig:
    """Resolved per-entry learner enable flags (options-flow kill switches).

    Built by the coordinator from ``{**entry.data, **entry.options}`` and
    handed to the engine so learner application is a pure function of config +
    persisted state. Defaults come from const (both learners ON — operator
    decision 2026-07-06). ``fast_enabled`` gates the intraday scalar;
    ``day_ahead_enabled`` gates the nightly RLS bias; ``slow_enabled`` gates
    the shademap. A drift-auto-disabled or collapse-frozen layer is expressed
    at RUNTIME (DriftState / collapse detector), NOT here — this is the
    user-facing switch only.
    """

    fast_enabled: bool = DEFAULT_FAST_LEARNER_ENABLED
    slow_enabled: bool = DEFAULT_SLOW_LEARNER_ENABLED
    day_ahead_enabled: bool = DEFAULT_DAY_AHEAD_BIAS_ENABLED
    limit_day_ahead_updates: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> LearnerConfig:
        from ..const import (
            CONF_DAY_AHEAD_BIAS_ENABLED,
            CONF_FAST_LEARNER_ENABLED,
            CONF_LIMIT_DAY_AHEAD_UPDATES,
            CONF_SLOW_LEARNER_ENABLED,
        )
        if not isinstance(d, dict):
            return cls()
        return cls(
            fast_enabled=bool(
                d.get(CONF_FAST_LEARNER_ENABLED, DEFAULT_FAST_LEARNER_ENABLED)
            ),
            slow_enabled=bool(
                d.get(CONF_SLOW_LEARNER_ENABLED, DEFAULT_SLOW_LEARNER_ENABLED)
            ),
            limit_day_ahead_updates=d.get(CONF_LIMIT_DAY_AHEAD_UPDATES) is True,
            day_ahead_enabled=bool(
                d.get(CONF_DAY_AHEAD_BIAS_ENABLED, DEFAULT_DAY_AHEAD_BIAS_ENABLED)
            ),
        )

    def to_dict(self) -> dict:
        from ..const import (
            CONF_DAY_AHEAD_BIAS_ENABLED,
            CONF_FAST_LEARNER_ENABLED,
            CONF_LIMIT_DAY_AHEAD_UPDATES,
            CONF_SLOW_LEARNER_ENABLED,
        )
        return {
            CONF_FAST_LEARNER_ENABLED: self.fast_enabled,
            CONF_SLOW_LEARNER_ENABLED: self.slow_enabled,
            CONF_DAY_AHEAD_BIAS_ENABLED: self.day_ahead_enabled,
            # Keep the original series identity for existing installations.
            **({CONF_LIMIT_DAY_AHEAD_UPDATES: True} if self.limit_day_ahead_updates else {}),
        }


@dataclass(frozen=True, slots=True)
class PlaneSlotBreakdown:
    """One plane's modeled irradiance breakdown for one 15-min slot.

    The engine emits this per plane per slot so the SLOW learner can train the
    beam-referenced transmittance and the intraday learner can normalise in
    k_c space (SPEC §9.4). ``beam_dc_w`` / ``diffuse_dc_w`` are the modeled DC
    power split (pre-AC-clamp) attributable to beam+circumsolar vs.
    diffuse+ground POA; their sum is the plane's unclamped DC power.
    ``sun_az`` / ``sun_el`` are the slot-midpoint sun position (0=N internal);
    ``kc`` is the clear-sky index; ``beam_share`` is the modeled beam POA as a
    fraction of the plane Wp (the >5% quasi-clear gate).
    """

    beam_dc_w: float
    diffuse_dc_w: float
    sun_az: float
    sun_el: float
    kc: float
    beam_share: float


# ---------------------------------------------------------------------------
# DAY-AHEAD learner: RLS bias (the FAST/Intraday scalar is NEVER persisted, so it
# has no dataclass here — it lives transiently in the coordinator/engine and
# re-inits to 1.0 on restart, SPEC §9.4).
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BiasCell:
    """One recursive-least-squares scalar-bias cell (SPEC §9.5 day-ahead).

    A single-parameter RLS estimator of the multiplicative bias for one
    (cloud class x day part) cell: ``theta`` is the current estimate (applied,
    clamped to [DAY_AHEAD_BIAS_MIN, MAX]); ``covariance`` is the scalar RLS P;
    ``n`` counts trained days (cells with n < RLS_MIN_SAMPLES apply neutral).
    """

    theta: float = DAY_AHEAD_BIAS_NEUTRAL
    covariance: float = RLS_INIT_COVARIANCE
    n: int = 0

    def clamped_theta(self) -> float:
        """The applied bias: theta clamped into the day-ahead band."""
        return _clamp(self.theta, DAY_AHEAD_BIAS_MIN, DAY_AHEAD_BIAS_MAX)

    @classmethod
    def from_dict(cls, d: dict) -> BiasCell:
        if not isinstance(d, dict):
            return cls()
        return cls(
            theta=_clamp(
                d.get("theta", DAY_AHEAD_BIAS_NEUTRAL),
                DAY_AHEAD_BIAS_MIN,
                DAY_AHEAD_BIAS_MAX,
            ),
            covariance=_safe_float(
                d.get("covariance", RLS_INIT_COVARIANCE), RLS_INIT_COVARIANCE,
                minimum=0.0,
            ),
            n=_safe_int(d.get("n", 0), 0, minimum=0),
        )

    def to_dict(self) -> dict:
        return {"theta": self.theta, "covariance": self.covariance, "n": self.n}


@dataclass(frozen=True, slots=True)
class BiasState:
    """Day-ahead RLS bias: {cell_key: BiasCell}, cell_key = "class|part".

    Cell key format is exactly ``f"{cloud_class}|{day_part}"`` using the const
    CLOUD_CLASS_* / DAY_PART_* string values (e.g. "fog|morning"). Missing
    cells apply neutral. ``version`` guards forward-compat; unknown versions on
    load are discarded to an empty state.
    """

    cells: dict[str, BiasCell] = field(default_factory=dict)
    version: int = 1

    @staticmethod
    def cell_key(cloud_class: str, day_part: str) -> str:
        return f"{cloud_class}|{day_part}"

    def get_bias(self, cloud_class: str, day_part: str) -> float:
        """Applied (clamped) bias for a cell, neutral if untrained/missing."""
        from ..const import DAY_AHEAD_BIAS_NEUTRAL, RLS_MIN_SAMPLES
        cell = self.cells.get(self.cell_key(cloud_class, day_part))
        if cell is None or cell.n < RLS_MIN_SAMPLES:
            return DAY_AHEAD_BIAS_NEUTRAL
        return cell.clamped_theta()

    @classmethod
    def from_dict(cls, d: dict) -> BiasState:
        if not isinstance(d, dict):
            return cls()
        if not _version_guard("BiasState", d, 1):
            return cls()
        cells_raw = d.get("cells", {})
        cells: dict[str, BiasCell] = {}
        if isinstance(cells_raw, dict):
            for k, v in cells_raw.items():
                if isinstance(k, str):
                    cells[k] = BiasCell.from_dict(v)
        return cls(cells=cells, version=_safe_int(d.get("version", 1), 1))

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "cells": {k: c.to_dict() for k, c in self.cells.items()},
        }


# ---------------------------------------------------------------------------
# SLOW learner: shademap
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ShademapBin:
    """One EMA cell of beam-referenced transmittance (SPEC §9.1 slow learner).

    ``tau`` is the learned transmittance (clamped [SHADEMAP_TAU_MIN, MAX]);
    ``n`` is the effective sample count driving the cold-start shrinkage
    ``w = n / (n + SHADEMAP_SHRINKAGE_K)`` toward the static horizon prior.
    Backfilled bins have ``n`` capped at BOOTSTRAP_MAX_BIN_N so live data
    overrides quickly (SPEC §12.5).
    """

    tau: float
    n: int = 0
    opaque_evidence: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, d: dict) -> ShademapBin:
        if not isinstance(d, dict):
            return cls(tau=SHADEMAP_TAU_MAX, n=0)
        n = _safe_int(d.get("n", 0), 0, minimum=0)
        return cls(
            tau=_clamp(d.get("tau", SHADEMAP_TAU_MAX), SHADEMAP_TAU_MIN, SHADEMAP_TAU_MAX),
            n=n,
            opaque_evidence=cls.valid_opaque_evidence(d.get("opaque_evidence"), n),
        )

    @staticmethod
    def valid_opaque_evidence(raw: object, n: int) -> tuple[str, ...]:
        """Accept only a bounded set of canonical, distinct ISO calendar days."""
        if not isinstance(raw, list) or not 1 <= len(raw) <= min(n, SHADEMAP_OPAQUE_MIN_EVIDENCE_DAYS):
            return ()
        if not all(isinstance(day, str) for day in raw):
            return ()
        if len(set(raw)) != len(raw):
            return ()
        try:
            if all(date.fromisoformat(day).isoformat() == day for day in raw):
                return tuple(sorted(raw))
        except ValueError:
            pass
        return ()

    def to_dict(self) -> dict:
        saved: dict = {"tau": self.tau, "n": self.n}
        if self.opaque_evidence:
            saved["opaque_evidence"] = list(self.opaque_evidence)
        return saved


@dataclass(frozen=True, slots=True)
class ShademapState:
    """Per-channel shademap: {channel: {bin_key: ShademapBin}}.

    ``channel`` is the plane / measurement-channel name (PlaneConfig.name).
    ``bin_key`` encodes the (sun-azimuth x sun-elevation x half-year) bin as a
    canonical string produced by :func:`shademap_bin_key` (owner: shademap):
    ``f"{az_idx}:{el_idx}:{half}"`` where az_idx = floor(sun_az /
    SHADEMAP_AZ_BIN_DEG), el_idx = floor(sun_el / SHADEMAP_EL_BIN_DEG) and
    half in {0,1} (0 = before summer solstice, 1 = after). The learned tau
    REPLACES the static horizon tau of the matched bin, blended by shrinkage
    against the static prior for that bin's centre azimuth (SPEC §9.1).
    """

    channels: dict[str, dict[str, ShademapBin]] = field(default_factory=dict)
    version: int = 1

    @classmethod
    def from_dict(cls, d: dict) -> ShademapState:
        if not isinstance(d, dict):
            return cls()
        if not _version_guard("ShademapState", d, 1):
            return cls()
        chans_raw = d.get("channels", {})
        channels: dict[str, dict[str, ShademapBin]] = {}
        if isinstance(chans_raw, dict):
            for chan, bins in chans_raw.items():
                if not isinstance(chan, str) or not isinstance(bins, dict):
                    continue
                channels[chan] = {
                    bk: ShademapBin.from_dict(bv)
                    for bk, bv in bins.items()
                    if isinstance(bk, str)
                }
        return cls(channels=channels, version=_safe_int(d.get("version", 1), 1))

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "channels": {
                chan: {bk: b.to_dict() for bk, b in bins.items()}
                for chan, bins in self.channels.items()
            },
        }


# ---------------------------------------------------------------------------
# Inverter DC->AC efficiency site calibration (AC-side Phase 3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class InverterCalState:
    """Site-level learned inverter DC->AC efficiency eta_inv (AC-side Phase 3).

    A single scalar calibrated against the site's TOTAL-AC meter: ``eta`` is the
    EMA of the eligible per-hour measured-AC / modeled-DC ratios and ``n`` counts
    the folded (in-band) samples that drive BOTH the adaptive EMA warm-up and the
    INVERTER_CAL_MIN_SAMPLES trust gate. One scalar fits every group (the site
    has one whole-site AC meter + identical HMS-800W-2T inverters). Mirrors the
    other learner states (frozen, plain-JSON, validate-and-clamp on load): a
    missing / garbage blob yields the NEUTRAL state
    (``eta = DEFAULT_INVERTER_EFFICIENCY``, ``n = 0``), never a raised exception.
    The eligibility gates + band clamp live in ``core/inverter_cal.py``; this type
    also stores a source fingerprint for trust across reloads.
    """

    eta: float = DEFAULT_INVERTER_EFFICIENCY
    n: int = 0
    source: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> InverterCalState:
        if not isinstance(d, dict):
            return cls()
        return cls(
            eta=_safe_float(
                d.get("eta", DEFAULT_INVERTER_EFFICIENCY),
                DEFAULT_INVERTER_EFFICIENCY,
                minimum=0.0,
            ),
            n=_safe_int(d.get("n", 0), 0, minimum=0),
            source=d.get("source") if isinstance(d.get("source"), str) else None,
        )

    def to_dict(self) -> dict:
        out: dict[str, float | str] = {"eta": self.eta, "n": self.n}
        if self.source is not None:
            out["source"] = self.source
        return out


# ---------------------------------------------------------------------------
# Guards: drift monitor state + rollback snapshots
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DriftState:
    """Rolling drift-monitor state per learner layer (SPEC §9.8).

    ``daily_mae`` holds recent per-day daylight-hour MAE triples keyed by ISO date:
    ``{iso_date: {"raw": mae, "corrected": mae, "baseline": mae}}`` (trimmed to
    DRIFT_WINDOW_DAYS), plus an optional ``"slow"`` key on days whose snapshot
    carried a slow-only curve (per-layer attribution, audit #13b). Audit fields
    include the absolute daily-energy errors, ``hourly_basis`` provenance and
    the signed ``corrected_daily_bias`` (forecast minus measured energy).
    ``day_ahead_loss_streak`` / ``slow_loss_streak`` count consecutive days each
    persisted layer lost — day-ahead on corrected-vs-slow-only, the slow
    (shademap) layer on slow-only-vs-physics; at DRIFT_LOSS_STREAK_DAYS the
    coordinator auto-disables that layer and raises a repair issue, setting
    ``day_ahead_disabled`` / ``slow_disabled``. Disabled layers stay off until the
    user re-enables via the options flow (which clears the flag).
    """

    daily_mae: dict[str, dict[str, float]] = field(default_factory=dict)
    fast_loss_streak: int = 0
    slow_loss_streak: int = 0
    fast_disabled: bool = False
    slow_disabled: bool = False
    # v2 names the persisted layer precisely. The legacy ``fast_*`` fields are
    # retained for store compatibility and migrated on read; Intraday is
    # transient and is not judged by an overnight snapshot where it is neutral.
    day_ahead_loss_streak: int = 0
    day_ahead_disabled: bool = False
    # Last-seen option value at the previous rebuild (the OFF->ON transition
    # detector's memory, SPEC §9.8). ``None`` == never recorded (legacy blob /
    # pre-upgrade): a rebuild with all-default options must NOT be treated as a
    # user re-enable, so a drift auto-disable survives a restart untouched.
    fast_option_seen: bool | None = None
    slow_option_seen: bool | None = None
    day_ahead_option_seen: bool | None = None
    # ISO local date the collapse detector froze the geometric learners for
    # (snow / total dropout). Persisted so a mid-day restart keeps the freeze.
    collapse_frozen_date: str | None = None
    version: int = 2
    # Per-date loss verdicts from eligible paired evidence. An absent leg is
    # unknown, which interrupts a streak; the legacy counters have no dates.
    loss_evidence: dict[str, dict[str, bool]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict) -> DriftState:
        if not isinstance(d, dict):
            return cls()
        mae_raw = d.get("daily_mae", {})
        daily_mae: dict[str, dict[str, float]] = {}
        if isinstance(mae_raw, dict):
            for k, v in mae_raw.items():
                if isinstance(k, str) and isinstance(v, dict):
                    daily_mae[k] = {
                        kk: _safe_float(vv)
                        for kk, vv in v.items()
                        if isinstance(kk, str) and isinstance(vv, (int, float))
                    }
        cf = d.get("collapse_frozen_date")
        legacy_fast_streak = _safe_int(
            d.get("fast_loss_streak", 0), 0, minimum=0
        )
        legacy_fast_disabled = bool(d.get("fast_disabled", False))
        legacy_fast_seen = (
            None
            if d.get("fast_option_seen") is None
            else bool(d.get("fast_option_seen"))
        )
        evidence_raw = d.get("loss_evidence")
        loss_evidence = {}
        if isinstance(evidence_raw, dict):
            for day, legs in evidence_raw.items():
                if isinstance(day, str) and isinstance(legs, dict):
                    loss_evidence[day] = {
                        layer: lost for layer, lost in legs.items()
                        if layer in ("day_ahead", "slow") and isinstance(lost, bool)
                    }
        return cls(
            daily_mae=daily_mae,
            loss_evidence=loss_evidence,
            fast_loss_streak=legacy_fast_streak,
            slow_loss_streak=_safe_int(d.get("slow_loss_streak", 0), 0, minimum=0),
            fast_disabled=legacy_fast_disabled,
            slow_disabled=bool(d.get("slow_disabled", False)),
            day_ahead_loss_streak=_safe_int(
                d.get("day_ahead_loss_streak", legacy_fast_streak),
                legacy_fast_streak,
                minimum=0,
            ),
            day_ahead_disabled=bool(
                d.get("day_ahead_disabled", legacy_fast_disabled)
            ),
            fast_option_seen=legacy_fast_seen,
            slow_option_seen=(
                None if d.get("slow_option_seen") is None
                else bool(d.get("slow_option_seen"))
            ),
            day_ahead_option_seen=(
                None
                if d.get("day_ahead_option_seen") is None
                else bool(d.get("day_ahead_option_seen"))
            ),
            collapse_frozen_date=(str(cf) if isinstance(cf, str) and cf else None),
            version=_safe_int(d.get("version", 1), 1),
        )

    def to_dict(self) -> dict:
        out = {
            "version": self.version,
            "daily_mae": {k: dict(v) for k, v in self.daily_mae.items()},
            "fast_loss_streak": self.fast_loss_streak,
            "slow_loss_streak": self.slow_loss_streak,
            "fast_disabled": self.fast_disabled,
            "slow_disabled": self.slow_disabled,
            "fast_option_seen": self.fast_option_seen,
            "slow_option_seen": self.slow_option_seen,
            "collapse_frozen_date": self.collapse_frozen_date,
        }
        # A read-only v1->v3 store migration promises byte-faithful learner
        # sections. Emit the precise v2 names only once state is actually
        # created or mutated under the new model; update/rebuild paths bump the
        # version before persisting.
        if self.version >= 2:
            out.update(
                day_ahead_loss_streak=self.day_ahead_loss_streak,
                day_ahead_disabled=self.day_ahead_disabled,
                day_ahead_option_seen=self.day_ahead_option_seen,
            )
        if self.loss_evidence:
            out["loss_evidence"] = {day: dict(legs) for day, legs in self.loss_evidence.items()}
        return out


@dataclass(frozen=True, slots=True)
class LearnerSnapshot:
    """One rollback snapshot of the persisted learner state (SPEC §9.8).

    A date-stamped copy of BiasState + ShademapState + QuantileState taken by the
    nightly job (and the bootstrap import) BEFORE it applies that night's
    training, so a drifting/unwanted layer can be rolled back to a prior good
    state. The coordinator keeps the last DRIFT_ROLLBACK_SNAPSHOTS in a ring.

    The ``quantile`` field is ADDITIVE (SPEC §16.2): a legacy snapshot dict without
    it loads with an empty QuantileState, so pre-existing rollback rings and
    stored snapshots keep working, and ``rollback_learners`` restores the
    quantile ring in step with the other two learners.
    """

    taken_at: str  # iso utc
    bias: BiasState
    shademap: ShademapState
    quantile: QuantileState = field(default_factory=lambda: QuantileState())
    # Nightly evidence: no target on or after this local date had been
    # consumed when this pre-training snapshot was taken.
    training_before_day: str | None = None
    bootstrap_provenance: dict | None = None

    @classmethod
    def from_dict(cls, d: dict) -> LearnerSnapshot:
        if not isinstance(d, dict):
            return cls(taken_at="", bias=BiasState(), shademap=ShademapState())
        return cls(
            taken_at=str(d.get("taken_at", "")),
            bias=BiasState.from_dict(d.get("bias", {})),
            shademap=ShademapState.from_dict(d.get("shademap", {})),
            quantile=QuantileState.from_dict(d.get("quantile", {})),
            bootstrap_provenance=(
                d["bootstrap_provenance"] if isinstance(d.get("bootstrap_provenance"), dict) else None
            ),
            training_before_day=(
                d["training_before_day"] if isinstance(d.get("training_before_day"), str) else None
            ),
        )

    def to_dict(self) -> dict:
        out = {
            "taken_at": self.taken_at,
            "bias": self.bias.to_dict(),
            "shademap": self.shademap.to_dict(),
        }
        # Emit the quantile section ONLY when it carries data, so a legacy
        # snapshot (or a snapshot taken while the ring was empty) round-trips
        # BYTE-FAITHFUL through from_dict/to_dict — the v2->v3 store migration
        # requires the learner_snapshots ring to be carried through unchanged
        # (SPEC §16.2). A restored empty section is the pre-quantile behaviour.
        if self.quantile.bins:
            out["quantile"] = self.quantile.to_dict()
        if self.training_before_day is not None:
            out["training_before_day"] = self.training_before_day
        if self.bootstrap_provenance is not None:
            out["bootstrap_provenance"] = self.bootstrap_provenance
        return out


# ---------------------------------------------------------------------------
# Issued snapshot v2 (attribution) — SPEC §16.2, operator decision 2026-07-06
# ---------------------------------------------------------------------------






# ===========================================================================
# v0.4 CONTRACT dataclasses — SKILL SCOREBOARD + QUANTILES (SPEC §11/§15)
# ---------------------------------------------------------------------------
# All frozen, plain-JSON (de)serialisable, HA-free. Owners (quantiles /
# scoreboard / store / coordinator / sensor / diagnostics) share ONLY these
# types + the const tunables. Every load path is validate-and-clamp: a corrupt
# blob yields a neutral state (empty rings / neutral 1.0 bands), NEVER a raised
# exception (SPEC §16.4 validate-and-clamp-on-load, extended to v0.4 sections).
# ===========================================================================


@dataclass(frozen=True, slots=True)
class DayScore:
    """One scored day in the rolling scoreboard window (SPEC §15.2).

    All errors are ABSOLUTE daily-kWh deviations from the measured site energy
    for ``iso_date`` (the primary metric, SPEC §15.1). NO-LEAKAGE contract:
      * ``engine_kwh`` is the engine forecast AS ISSUED for this date (read from
        the issued ring's snapshot logged during that day) — NEVER recomputed
        with today's learned state;
      * ``measured_kwh`` is the sum of the per-module actuals in the actuals
        ring for this date.

    ``engine_daily_abs_err`` = |engine_kwh - measured_kwh|.
    ``engine_hourly_mae`` is the engine's mean absolute per-daylight-hour Wh
    error for the day (issued corrected hourly vs measured hourly), or None
    when hourly actuals were unavailable. ``weather_class`` is the day's
    DOMINANT class (const CLOUD_CLASS_*), used for stratification.
    """

    iso_date: str
    weather_class: str
    measured_kwh: float
    engine_kwh: float
    engine_daily_abs_err: float
    engine_hourly_mae: float | None = None

    @classmethod
    def from_dict(cls, d: dict) -> DayScore:
        # The mapping is explicit, so legacy store entries that still carry the
        # removed external-comparison fields (``comparison_kwh`` /
        # ``comparison_daily_abs_err``) load cleanly — those keys are simply
        # ignored (SPEC §16.1 store-migration invariant).
        if not isinstance(d, dict):
            return cls(
                iso_date="", weather_class="", measured_kwh=0.0,
                engine_kwh=0.0, engine_daily_abs_err=0.0,
            )

        hmae = d.get("engine_hourly_mae")
        return cls(
            iso_date=str(d.get("iso_date", "")),
            weather_class=str(d.get("weather_class", "")),
            measured_kwh=_safe_float(d.get("measured_kwh", 0.0), minimum=0.0),
            engine_kwh=_safe_float(d.get("engine_kwh", 0.0), minimum=0.0),
            engine_daily_abs_err=_safe_float(
                d.get("engine_daily_abs_err", 0.0), minimum=0.0
            ),
            engine_hourly_mae=(
                None if hmae is None else _safe_float(hmae, minimum=0.0)
            ),
        )

    def to_dict(self) -> dict:
        return {
            "iso_date": self.iso_date,
            "weather_class": self.weather_class,
            "measured_kwh": self.measured_kwh,
            "engine_kwh": self.engine_kwh,
            "engine_daily_abs_err": self.engine_daily_abs_err,
            "engine_hourly_mae": self.engine_hourly_mae,
        }


class ScoreboardExclusion(StrEnum):
    """Stable diagnostic reasons emitted by the nightly scoring gates."""

    DISABLED = "disabled"
    MISSING_ISSUE = "missing_issue"
    MISSING_ISSUE_TIME = "missing_issue_time"
    INVALID_ISSUE_TIME = "invalid_issue_time"
    MISSING_WEATHER_EVIDENCE = "missing_weather_evidence"
    LATE_ISSUE = "late_issue"
    UNVERIFIED_ISSUE_TIMING = "unverified_issue_timing"
    MISSING_ACTUALS = "missing_actuals"
    ACTUALS_READ_FAILED = "actuals_read_failed"
    DEAD_CHANNEL = DROPOUT_REASON_DEAD_CHANNEL
    FROZEN_CHANNEL = DROPOUT_REASON_FROZEN_CHANNEL
    IMPLAUSIBLE_CHANNEL = DROPOUT_REASON_IMPLAUSIBLE_CHANNEL
    LOW_COVERAGE = DROPOUT_REASON_LOW_COVERAGE
    METER_BINDING_CHANGED = "meter_binding_changed"
    UNKNOWN_METER_BINDING = "unknown_meter_binding"
    INVALID_FORECAST_CURVE = "invalid_forecast_curve"
    MISSING_FORECAST_CURVE = "missing_forecast_curve"
    PRODUCTION_COLLAPSE = "production_collapse"
    DAYLIGHT_WEATHER_GAP = "daylight_weather_gap"
    INCOMPLETE_HOURLY_EVIDENCE = "incomplete_hourly_evidence"
    MISSING_ACTUAL_LOCAL_DAY_EDGES = "missing_actual_local_day_edges"
    MISSING_FORECAST_LOCAL_DAY_ENERGY = "missing_forecast_local_day_energy"
    INVALID_DAY_ENERGY = "invalid_day_energy"
    OUTSIDE_WINDOW = "outside_window"
    SCORING_ERROR = "scoring_error"


@dataclass(frozen=True, slots=True)
class ScoreboardCheck:
    """Gate result for the most recent target day checked by the scorer."""

    date: str
    reason: ScoreboardExclusion | None = None
    missing_hours: tuple[str, ...] | None = None

    @classmethod
    def from_dict(cls, data: object) -> ScoreboardCheck | None:
        if not isinstance(data, dict):
            return None
        iso = data.get("date")
        reason = data.get("reason")
        hours = data.get("missing_hours")
        if not isinstance(iso, str) or "reason" not in data:
            return None
        try:
            if date.fromisoformat(iso).isoformat() != iso:
                return None
            exclusion = ScoreboardExclusion(reason) if reason is not None else None
        except (TypeError, ValueError):
            return None
        if hours is None:
            return cls(iso, exclusion)
        if exclusion is None or not isinstance(hours, list):
            return None
        return cls(iso, exclusion, _scoreboard_hour_keys(hours) or None)

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "reason": self.reason.value if self.reason is not None else None,
            "missing_hours": list(self.missing_hours) if self.missing_hours is not None else None,
        }


def _scoreboard_hour_keys(hours: list) -> tuple[str, ...]:
    valid = set()
    for value in hours:
        try:
            stamp = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            continue
        if stamp.tzinfo is None:
            continue
        try:
            stamp = stamp.astimezone(UTC)
        except (OverflowError, ValueError):
            continue
        if not (stamp.minute or stamp.second or stamp.microsecond):
            valid.add(stamp.isoformat())
    return tuple(sorted(valid))


@dataclass(frozen=True, slots=True)
class AcDayScore:
    """Independent signed-meter total and the original AC forecast, both in Wh."""

    source: str
    measured_wh: float
    forecast_wh: float

    @classmethod
    def from_dict(cls, iso: str, data: object) -> AcDayScore | None:
        if not isinstance(data, dict) or not isinstance(iso, str):
            return None
        try:
            if date.fromisoformat(iso).isoformat() != iso:
                return None
        except ValueError:
            return None
        source = data.get("source")
        measured = _finite_json_float(data.get("measured_wh"))
        forecast = _finite_json_float(data.get("forecast_wh"))
        if (not isinstance(source, str) or len(source) != 64
                or any(c not in "0123456789abcdef" for c in source)
                or measured is None or measured < 0 or forecast is None or forecast < 0):
            return None
        return cls(source, measured, forecast)

    def to_dict(self) -> dict:
        return {"source": self.source, "measured_wh": self.measured_wh, "forecast_wh": self.forecast_wh}


@dataclass(frozen=True, slots=True)
class ScoreboardState:
    """Rolling window of scored days (SPEC §15.2).

    ``days`` maps ``{iso_date: DayScore}``; the store/scoreboard trims it to the
    configured window (SCOREBOARD_WINDOW_DAYS). Aggregates (engine daily-kWh MAE,
    engine hourly MAE and the per-weather-stratum breakdown) are DERIVED by
    ``core/scoreboard.py`` from ``days`` — they are NOT stored here (single
    source of truth is the day ring), so a window-length change re-aggregates
    cleanly. ``version`` guards forward-compat; unknown versions on load discard
    to an empty state.
    """

    days: dict[str, DayScore] = field(default_factory=dict)
    version: int = 1
    last_check: ScoreboardCheck | None = None
    ac_days: dict[str, AcDayScore] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict) -> ScoreboardState:
        if not isinstance(d, dict):
            return cls()
        if not _version_guard("ScoreboardState", d, 1):
            return cls()
        days_raw = d.get("days", {})
        days: dict[str, DayScore] = {}
        if isinstance(days_raw, dict):
            for k, v in days_raw.items():
                if isinstance(k, str):
                    days[k] = DayScore.from_dict(v)
        last_check = ScoreboardCheck.from_dict(d.get("last_check"))
        if last_check is not None and last_check.reason is None and last_check.date not in days:
            # A successful check must be backed by a scored day in the ring.
            last_check = None
        ac_raw = d.get("ac_days")
        ac_days = {
            iso: score for iso, row in ac_raw.items()
            if (score := AcDayScore.from_dict(iso, row)) is not None
        } if isinstance(ac_raw, dict) else {}
        return cls(days=days, version=_safe_int(d.get("version", 1), 1), last_check=last_check, ac_days=ac_days)

    def to_dict(self) -> dict:
        data = {
            "version": self.version,
            "days": {k: v.to_dict() for k, v in self.days.items()},
        }
        if self.ac_days:
            data["ac_days"] = {iso: score.to_dict() for iso, score in self.ac_days.items()}
        if self.last_check is not None:
            data["last_check"] = self.last_check.to_dict()
        return data


@dataclass(frozen=True, slots=True)
class QuantileBands:
    """Empirical P10/P50/P90 multipliers for one (weather class x day part) bin.

    Multiplicative factors applied to the corrected forecast Wh of an hour in
    this bin: ``p50`` is the empirical median relative error, ``p10`` / ``p90``
    the 10th / 90th percentiles (SPEC §11.1). ``n`` is the sample count backing the
    bin. COLD START (SPEC §11.1 "no fake spread"): a bin with n <
    QUANTILE_MIN_SAMPLES collapses to P50 (p10 == p50 == p90), and an empty bin
    is the neutral identity (1.0/1.0/1.0). Always p10 <= p50 <= p90 by
    construction (the producer sorts them). This is a DERIVED view emitted by
    ``core/quantiles.py`` from the persisted QuantileState ring; it is not itself
    persisted.
    """

    p10: float = 1.0
    p50: float = 1.0
    p90: float = 1.0
    n: int = 0

    @property
    def collapsed(self) -> bool:
        """True when the band carries no spread (cold start / empty bin)."""
        return self.p10 == self.p50 == self.p90

    @classmethod
    def neutral(cls) -> QuantileBands:
        """The identity band (P50 == 1.0, no spread)."""
        from ..const import QUANTILE_NEUTRAL_MULT as m

        return cls(p10=m, p50=m, p90=m, n=0)


@dataclass(frozen=True, slots=True)
class QuantileState:
    """90-day ring of hourly relative errors keyed by (weather class x day part).

    ``bins`` maps ``{bin_key: [[iso_date, relerr], ...]}`` where ``bin_key`` is
    exactly ``f"{cloud_class}|{day_part}"`` (the SAME cell key as BiasState —
    const CLOUD_CLASS_* / DAY_PART_* — so the scoreboard, day-ahead bias and
    quantiles all share one bin taxonomy). Each entry is a ``[iso_date, relerr]``
    pair: ``relerr`` = measured_wh / corrected_forecast_wh for one sampled
    daylight hour (clamped to [QUANTILE_REL_ERR_MIN, QUANTILE_REL_ERR_MAX]) and
    ``iso_date`` is the trained day's ISO date, so the ring can be DATE-WINDOWED
    to QUANTILE_RING_DAYS and the collapse gate can count distinct days, not just
    correlated hours (owner: quantiles / store). ``bands(bin_key)`` (in
    quantiles.py) computes the empirical QuantileBands with the cold-start
    collapse rule (SPEC §11.1).

    LEGACY tolerance: ``from_dict`` accepts a bare number per entry (a pre-fix,
    un-dated sample) and normalises it to ``["", relerr]`` (empty date == unknown
    age: never date-trimmed, and it feeds the day gate only via a per-day-cap
    lower bound). Malformed entries are dropped. ``to_dict`` always writes the
    pair form. Readers (quantiles.bands_for_bin / train_quantiles) additionally
    tolerate a bare number at read time, so a directly-constructed QuantileState
    (bare floats, e.g. in tests) keeps working without going through from_dict.

    Persisted in the store (STORE_KEY_QUANTILE_STATE). Validate-and-clamp on
    load: a corrupt blob yields empty bins (no bands -> band collapses to P50).
    """

    bins: dict[str, list] = field(default_factory=dict)
    version: int = 1

    @staticmethod
    def bin_key(cloud_class: str, day_part: str) -> str:
        """Canonical (weather class x day part) key — matches BiasState."""
        return f"{cloud_class}|{day_part}"

    @classmethod
    def from_dict(cls, d: dict) -> QuantileState:
        from ..const import QUANTILE_REL_ERR_MAX, QUANTILE_REL_ERR_MIN

        if not isinstance(d, dict):
            return cls()
        bins_raw = d.get("bins", {})
        bins: dict[str, list] = {}
        if isinstance(bins_raw, dict):
            for k, v in bins_raw.items():
                if not isinstance(k, str) or not isinstance(v, list):
                    continue
                entries: list = []
                for x in v:
                    if isinstance(x, (list, tuple)):
                        # Dated pair [iso_date, relerr]; a non-str date (or any
                        # 2-tuple whose first element isn't a date) is undated.
                        if len(x) != 2 or not isinstance(x[1], (int, float)):
                            continue
                        iso = x[0] if isinstance(x[0], str) else ""
                        entries.append(
                            [iso, _clamp(x[1], QUANTILE_REL_ERR_MIN, QUANTILE_REL_ERR_MAX)]
                        )
                    elif isinstance(x, (int, float)):
                        # LEGACY bare number -> undated pair.
                        entries.append(
                            ["", _clamp(x, QUANTILE_REL_ERR_MIN, QUANTILE_REL_ERR_MAX)]
                        )
                    # else: malformed entry -> dropped
                if entries:
                    bins[k] = entries
        return cls(bins=bins, version=_safe_int(d.get("version", 1), 1))

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "bins": {k: _quantile_entries_to_pairs(v) for k, v in self.bins.items()},
        }
