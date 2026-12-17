"""Frozen forecast-as-issued contract, independent of HA entity lifecycle.

The legacy types module reexports this class. Numeric version validation is imported only while loading, keeping direct
archive imports free of initialization cycles.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..const import CLOUD_CLASS_CLEAR


@dataclass(frozen=True, slots=True)
class PlaneHourlyModeled:
    """Per-plane per-hour modeled curves stored in the issued snapshot v2.

    Enables training the shademap from HOURLY long-term statistics (the
    backfill and the nightly LTS path both work at hourly resolution, SPEC §12.4).
    Each dict is keyed by ISO-8601 UTC hour start.
      - ``beam_wh`` / ``diffuse_wh``: modeled DC energy split for the plane;
      - ``raw_wh`` / ``slow_wh`` / ``corrected_wh``: exact issued per-plane
        curves for attribution against a partially metered site;
      - ``ghi_wh`` proxy and ``kc``: the mean clear-sky index that hour, so the
        quasi-clear gate can be reconstructed offline.
    """

    beam_wh: dict[str, float] = field(default_factory=dict)
    diffuse_wh: dict[str, float] = field(default_factory=dict)
    ghi: dict[str, float] = field(default_factory=dict)
    kc: dict[str, float] = field(default_factory=dict)
    raw_wh: dict[str, float] = field(default_factory=dict)
    slow_wh: dict[str, float] = field(default_factory=dict)
    corrected_wh: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: object) -> PlaneHourlyModeled:
        if not isinstance(d, dict):
            return cls()

        from .types import _finite_json_float

        def _fd(key: str) -> dict[str, float]:
            v = d.get(key, {})
            if not isinstance(v, dict):
                return {}
            return {k: number for k, x in v.items()
                    if isinstance(k, str) and (number := _finite_json_float(x)) is not None}

        return cls(
            beam_wh=_fd("beam_wh"),
            diffuse_wh=_fd("diffuse_wh"),
            ghi=_fd("ghi"),
            kc=_fd("kc"),
            raw_wh=_fd("raw_wh"),
            slow_wh=_fd("slow_wh"),
            corrected_wh=_fd("corrected_wh"),
        )

    def to_dict(self) -> dict:
        # Store trim: omit EMPTY curves entirely. ``from_dict`` treats a missing
        # key as {}, so this is round-trip safe — and it stops serializing the
        # vestigial ``ghi`` dict (never populated by the coordinator) into every
        # plane of every snapshot of the 90-day issued ring.
        out: dict = {}
        for key, curve in (
            ("beam_wh", self.beam_wh),
            ("diffuse_wh", self.diffuse_wh),
            ("ghi", self.ghi),
            ("kc", self.kc),
            ("raw_wh", self.raw_wh),
            ("slow_wh", self.slow_wh),
            ("corrected_wh", self.corrected_wh),
        ):
            if curve:
                out[key] = dict(curve)
        return out



@dataclass(frozen=True, slots=True)
class IssuedSnapshot:
    """The v2 forecast-as-issued snapshot (one per calendar day, SPEC §16.2).

    Stores BOTH site-hourly curves plus the per-plane modeled
    beam/diffuse/ghi/kc and exact RAW/SLOW/CORRECTED curves needed by the
    shademap trainer and partial-metering evaluators. Round-trips through the issued ring in the
    store. ``version`` == 2 distinguishes it from the v1 issued dict (which had
    only ``hourly_wh`` / ``daily_kwh`` / ``status``); the store carries v1
    entries forward untouched and writes v2 going forward.

    ``slow_only_hourly_wh`` (audit #13b) is the hourly Wh curve with ONLY the
    SLOW layer (shademap beam_tau) applied — no day-ahead factor — so the drift
    monitor can decompose ``corrected = slow ∘ day-ahead`` and attribute a losing day
    to the guilty layer. It is written only when the slow layer was active (else
    it equals raw and is omitted); an empty value means the monitor falls back
    to day-ahead-vs-raw only; it does not invent a slow-layer verdict.
    """

    issued_at: str  # iso utc
    status: str
    raw_hourly_wh: dict[str, float] = field(default_factory=dict)
    corrected_hourly_wh: dict[str, float] = field(default_factory=dict)
    raw_daily_kwh: dict[str, float] = field(default_factory=dict)
    corrected_daily_kwh: dict[str, float] = field(default_factory=dict)
    per_plane: dict[str, PlaneHourlyModeled] = field(default_factory=dict)
    # Forecast cloud class per ISO-UTC hour (SPEC §8 day-ahead conditioning): so
    # the nightly RLS trainer can key the (cloud class x day part) cell on the
    # ACTUAL forecast weather, not a fixed "clear" label. Empty on legacy/v0.1.
    cloud_class_by_hour: dict[str, str] = field(default_factory=dict)
    # Slow-only (shademap ∘ physics, NO day-ahead factor) hourly Wh curve for the
    # drift monitor's per-layer attribution (audit #13b). Empty on legacy/v0.1 or
    # a slow-inactive day (slow-only == raw); the monitor then uses the legacy
    # shared signal.
    slow_only_hourly_wh: dict[str, float] = field(default_factory=dict)
    # Site inverter DC->AC efficiency in effect AT ISSUE TIME (IRC-5/SCT-4): lets
    # a reader convert the stored DC curves to AC without hindsight. ``None`` on
    # legacy/v0.1 snapshots (written before v0.20.7); the reader then falls back
    # to the CURRENT learned eta and flags the substitution.
    eta: float | None = None
    version: int = 2
    # Exact engine AC curve; None distinguishes unknown legacy from zero.
    corrected_ac_hourly_wh: dict[str, float] | None = None
    computed_at: str | None = None
    archived_at: str | None = None
    provenance: dict[str, str] | None = None
    bands: dict[str, dict[str, float]] | None = None
    invalid_weather_hours: tuple[str, ...] = ()
    # None denotes a legacy archive without affirmative slot coverage.
    complete_weather_hours: tuple[str, ...] | None = None
    # Full local calendar day proven on the quarter-hour axis. UTC hour coverage
    # cannot establish this when a local day starts inside a UTC hour.
    weather_day_complete: bool | None = None
    per_plane_daily_wh: dict[str, dict[str, float]] | None = None
    first_local_edge_production: str | None = None
    leading_edge_forecast_known: bool | None = None
    # The v1 archive carried one display curve without a separate RAW basis.
    legacy_hourly_wh: dict[str, float] = field(default_factory=dict)
    # New snapshots retain the published weather's disqualifying evidence.
    cell_transition_hours: tuple[str, ...] = ()
    snow_hours: tuple[str, ...] = ()
    # Private hash of the AC meter identity, polarity and time zone at publication.
    ac_meter_source: str | None = None
    # Intraday revisions must cover the same local day as the original issue.
    issue_time_zone: str | None = None

    def weather_hour_usable(self, hour: str) -> bool:
        return (
            hour not in self.invalid_weather_hours
            and (self.complete_weather_hours is None or hour in self.complete_weather_hours)
        )

    def training_cloud_class(self, hour: str) -> str | None:
        if hour in self.cell_transition_hours:
            return None
        return self.cloud_class_by_hour.get(hour, CLOUD_CLASS_CLEAR)

    @classmethod
    def from_dict(cls, d: object) -> IssuedSnapshot:
        if not isinstance(d, dict):
            return cls(issued_at="", status="")

        from .provenance import bounded_provenance
        from .types import _finite_json_float, _safe_int

        version = _safe_int(d.get("version", 1 if "hourly_wh" in d else 2), 2)

        def _fd(key: str) -> dict[str, float]:
            v = d.get(key, {})
            if not isinstance(v, dict):
                return {}
            return {k: number for k, x in v.items()
                    if isinstance(k, str)
                    and (number := _finite_json_float(x)) is not None and number >= 0}

        per_plane_raw = d.get("per_plane", {})
        per_plane: dict[str, PlaneHourlyModeled] = {}
        if isinstance(per_plane_raw, dict):
            for k, v in per_plane_raw.items():
                if isinstance(k, str):
                    per_plane[k] = PlaneHourlyModeled.from_dict(v)

        cloud_raw = d.get("cloud_class_by_hour", {})
        cloud_class_by_hour: dict[str, str] = {}
        if isinstance(cloud_raw, dict):
            cloud_class_by_hour = {
                k: str(v) for k, v in cloud_raw.items()
                if isinstance(k, str) and isinstance(v, str)
            }

        eta = _finite_json_float(d.get("eta"))

        bands_raw = d.get("bands")
        bands: dict[str, dict[str, float]] | None = None
        if isinstance(bands_raw, dict):
            allowed = {"dc_p10_slot_wh", "dc_p50_slot_wh", "dc_p90_slot_wh",
                       "ac_p10_slot_wh", "ac_p90_slot_wh"}
            bands = {key: {stamp: number for stamp, v in curve.items()
                          if isinstance(stamp, str)
                          and (number := _finite_json_float(v)) is not None and number >= 0}
                     for key, curve in bands_raw.items() if key in allowed and isinstance(curve, dict)}
        invalid = d.get("invalid_weather_hours")
        transition = d.get("cell_transition_hours")
        snow = d.get("snow_hours")
        complete = d.get("complete_weather_hours")
        complete_day = d.get("weather_day_complete")
        daily_planes = d.get("per_plane_daily_wh")
        return cls(
            issued_at=str(d.get("issued_at", "")),
            status=str(d.get("status", "")),
            raw_hourly_wh=_fd("raw_hourly_wh"),
            corrected_hourly_wh=_fd("corrected_hourly_wh"),
            raw_daily_kwh=_fd("raw_daily_kwh"),
            corrected_daily_kwh=_fd("corrected_daily_kwh"),
            per_plane=per_plane,
            cloud_class_by_hour=cloud_class_by_hour,
            slow_only_hourly_wh=_fd("slow_only_hourly_wh"),
            eta=eta,
            version=version,
            legacy_hourly_wh=_fd("hourly_wh") if version == 1 else {},
            corrected_ac_hourly_wh=(
                _fd("corrected_ac_hourly_wh")
                if isinstance(d.get("corrected_ac_hourly_wh"), dict) else None
            ),
            computed_at=d.get("computed_at") if isinstance(d.get("computed_at"), str) else None,
            ac_meter_source=d.get("ac_meter_source") if isinstance(d.get("ac_meter_source"), str) else None,
            issue_time_zone=d.get("issue_time_zone") if isinstance(d.get("issue_time_zone"), str) else None,
            archived_at=d.get("archived_at") if isinstance(d.get("archived_at"), str) else None,
            provenance=bounded_provenance(d.get("provenance")),
            bands=bands,
            invalid_weather_hours=tuple(h for h in invalid if isinstance(h, str))
            if isinstance(invalid, (tuple, list)) else (),
            cell_transition_hours=tuple(h for h in transition if isinstance(h, str))
            if isinstance(transition, (tuple, list)) else (),
            snow_hours=tuple(h for h in snow if isinstance(h, str))
            if isinstance(snow, (tuple, list)) else (),
            complete_weather_hours=(
                tuple(h for h in complete if isinstance(h, str))
                if isinstance(complete, (tuple, list)) else
                () if "complete_weather_hours" in d else None
            ),
            weather_day_complete=complete_day if isinstance(complete_day, bool) else None,
            first_local_edge_production=(
                d["first_local_edge_production"] if isinstance(d.get("first_local_edge_production"), str) else None
            ),
            leading_edge_forecast_known=(
                d["leading_edge_forecast_known"] if isinstance(d.get("leading_edge_forecast_known"), bool) else None
            ),
            per_plane_daily_wh=(
                {name: {
                    layer: value for layer in ("raw", "slow", "corrected")
                    if (value := _finite_json_float(curves.get(layer))) is not None and value >= 0
                } for name, curves in daily_planes.items()
                  if isinstance(name, str) and isinstance(curves, dict)}
                if isinstance(daily_planes, dict) else None
            ),
        )

    def to_dict(self) -> dict:
        out: dict = {
            "version": self.version,
            "issued_at": self.issued_at,
            "status": self.status,
            "raw_hourly_wh": dict(self.raw_hourly_wh),
            "corrected_hourly_wh": dict(self.corrected_hourly_wh),
            "raw_daily_kwh": dict(self.raw_daily_kwh),
            "corrected_daily_kwh": dict(self.corrected_daily_kwh),
            "per_plane": {k: v.to_dict() for k, v in self.per_plane.items()},
            "cloud_class_by_hour": dict(self.cloud_class_by_hour),
        }
        # Store trim: write the slow-only curve ONLY when non-empty (slow layer
        # was active). Empty == slow-only == raw, and ``from_dict`` reads a
        # missing key as {}, so omitting it keeps the round-trip exact while
        # avoiding a second full copy of the raw curve in every snapshot of the
        # 90-day issued ring.
        if self.slow_only_hourly_wh:
            out["slow_only_hourly_wh"] = dict(self.slow_only_hourly_wh)
        # Written only when known (a legacy/omitted eta round-trips as None, which
        # the reader replaces with the current learned eta).
        if self.eta is not None:
            out["eta"] = self.eta
        if self.ac_meter_source is not None:
            out["ac_meter_source"] = self.ac_meter_source
        if self.corrected_ac_hourly_wh is not None:
            out["corrected_ac_hourly_wh"] = dict(self.corrected_ac_hourly_wh)
        if self.computed_at is not None:
            out["computed_at"] = self.computed_at
        if self.issue_time_zone is not None:
            out["issue_time_zone"] = self.issue_time_zone
        if self.archived_at is not None:
            out["archived_at"] = self.archived_at
        if self.provenance is not None:
            out["provenance"] = dict(self.provenance)
        if self.bands is not None:
            out["bands"] = {key: dict(curve) for key, curve in self.bands.items()}
        if self.invalid_weather_hours:
            out["invalid_weather_hours"] = list(self.invalid_weather_hours)
        if self.cell_transition_hours:
            out["cell_transition_hours"] = list(self.cell_transition_hours)
        if self.snow_hours:
            out["snow_hours"] = list(self.snow_hours)
        if self.complete_weather_hours is not None:
            out["complete_weather_hours"] = list(self.complete_weather_hours)
        if self.weather_day_complete is not None:
            out["weather_day_complete"] = self.weather_day_complete
        if self.first_local_edge_production is not None:
            out["first_local_edge_production"] = self.first_local_edge_production
        if self.leading_edge_forecast_known is not None:
            out["leading_edge_forecast_known"] = self.leading_edge_forecast_known
        if self.per_plane_daily_wh is not None:
            out["per_plane_daily_wh"] = {name: dict(curves) for name, curves in self.per_plane_daily_wh.items()}
        if self.legacy_hourly_wh:
            out["hourly_wh"] = dict(self.legacy_hourly_wh)
        return out
