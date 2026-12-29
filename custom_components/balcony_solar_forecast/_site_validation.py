"""HA-free validation of editable site objects (SPEC §7)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from sys import float_info
from typing import Any

from ._meter_bindings import meter_id
from .const import (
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
    HZ_DIFFUSE_TAU_MAX,
    INVERTER_EFFICIENCY_MAX,
    INVERTER_EFFICIENCY_MIN,
    SITE_ALBEDO_MAX,
    SITE_ALBEDO_MIN,
    SITE_BEAM_GAIN_MAX,
    SITE_BEAM_GAIN_MIN,
    SITE_MAX_HORIZON_POINTS,
    SITE_MAX_PLANES,
    SITE_MAX_SHADE_GROUPS,
)
from .core.types import SiteConfig

# Local sanity bound, not a physical hard limit for string inverters.
AC_LIMIT_MAX_W = 100000.0

_SITE_FIELDS = {
    CONF_LATITUDE, CONF_LONGITUDE, CONF_PLANES, CONF_GROUPS,
    CONF_AC_ACTUAL_ENTITY, CONF_AC_ACTUAL_INVERT, CONF_SITE_ALBEDO, CONF_SITE_BEAM_GAIN,
}
_PLANE_FIELDS = {
    CONF_PLANE_NAME, CONF_PLANE_DISPLAY_NAME, CONF_AZIMUTH, CONF_TILT, CONF_WP,
    CONF_EFFICIENCY, CONF_HORIZON, CONF_ACTUAL_ENTITY, CONF_SHADE_GROUP, CONF_ROSS_COEFF,
}
_HORIZON_FIELDS = {
    CONF_HZ_AZIMUTH, CONF_HZ_ELEVATION, CONF_HZ_TAU, CONF_HZ_SEASONAL,
    CONF_HZ_TAU_LEAFED, CONF_HZ_TAU_BARE, CONF_HZ_TAU_POINTS, CONF_HZ_TAU_POINTS_BARE,
    CONF_HZ_DIFFUSE_TAU,
}
_GROUP_FIELDS = {
    CONF_GROUP_NAME, CONF_GROUP_PLANES, CONF_GROUP_AC_LIMIT, CONF_GROUP_INVERTER_EFFICIENCY,
    CONF_AC_ACTUAL_ENTITY,
}
# HA object IDs start and end with a letter or digit. The sensor domain is
# fixed here because both roles refer to a single HA power sensor.
_SENSOR_ID = re.compile(r"sensor\.(?!_)[\da-z_]+(?<!_)")


class SiteValidationError(Exception):
    """Report a translation key and the offending field in the editor."""

    def __init__(self, code: str, path: str = "site") -> None:
        super().__init__(code)
        self.code = code
        self.path = path


def _object(raw: Any, fields: set[str], path: str, code: str = "site_malformed") -> dict:
    if not isinstance(raw, dict):
        raise SiteValidationError(code, path)
    for key in raw:
        if key not in fields:
            address = f"{path}.{key}" if isinstance(key, str) and key.isidentifier() else f"{path}[{ascii(key)}]"
            raise SiteValidationError("site_unknown_key", address)
    return raw


def _list(raw: Any, path: str, code: str = "site_malformed") -> list:
    if not isinstance(raw, list):
        raise SiteValidationError(code, path)
    return raw


def _name(raw: Any, path: str, code: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SiteValidationError(code, path)
    return raw


def _number(raw: Any, low: float, high: float, path: str, code: str) -> float:
    # bool is an int subclass. Bound ints before float conversion so even a
    # very large pasted integer produces a field error.
    if type(raw) not in (int, float) or not low <= raw <= high:
        raise SiteValidationError(code, path)
    return float(raw)


def _optional_number(raw: Any, low: float, high: float, path: str, code: str) -> None:
    if raw is not None:
        _number(raw, low, high, path, code)


def _boolean(raw: Any, path: str) -> bool:
    if not isinstance(raw, bool):
        raise SiteValidationError("site_malformed", path)
    return raw


def _sensor(raw: Any, path: str, *, allow_blank: bool = False) -> str | None:
    if raw is None or (allow_blank and isinstance(raw, str) and not raw.strip()):
        return None
    entity = meter_id(raw)
    if entity is None or not _SENSOR_ID.fullmatch(entity):
        raise SiteValidationError("invalid_sensor_id", path)
    return entity


def validate_site(raw: Any) -> SiteConfig:
    """Check editor inputs before the tolerant stored-entry loader sees them."""
    site = _object(raw, _SITE_FIELDS, "site", "site_not_object")
    _number(site.get(CONF_LATITUDE), -90, 90, "site.latitude", "site_malformed")
    _number(site.get(CONF_LONGITUDE), -180, 180, "site.longitude", "site_malformed")
    ac = _sensor(site.get(CONF_AC_ACTUAL_ENTITY), "site.ac_actual_entity", allow_blank=True)
    _boolean(site.get(CONF_AC_ACTUAL_INVERT, False), "site.ac_actual_invert")
    _optional_number(site.get(CONF_SITE_ALBEDO), SITE_ALBEDO_MIN, SITE_ALBEDO_MAX, "site.albedo", "bad_albedo")
    _optional_number(site.get(CONF_SITE_BEAM_GAIN), SITE_BEAM_GAIN_MIN, SITE_BEAM_GAIN_MAX,
                     "site.bifacial_beam_gain", "bad_beam_gain")

    planes = _list(site.get(CONF_PLANES, []), "site.planes")
    if not planes:
        raise SiteValidationError("no_planes", "site.planes")

    # The pooled-shading cap has precedence when both limits are exceeded.
    shade_groups = set()
    for i, raw_plane in enumerate(planes):
        path = f"site.planes[{i}]"
        plane = _object(raw_plane, _PLANE_FIELDS, path)
        shade_group = plane.get(CONF_SHADE_GROUP)
        if shade_group is not None:
            shade_groups.add(_name(shade_group, f"{path}.shade_group", "shade_group_empty").strip())
        if len(shade_groups) > SITE_MAX_SHADE_GROUPS:
            raise SiteValidationError("too_many_shade_groups", f"{path}.shade_group")
    if len(planes) > SITE_MAX_PLANES:
        raise SiteValidationError("too_many_planes", "site.planes")

    plane_names: dict[str, str | None] = {}
    actual_sources: set[str] = set()
    labels: set[str] = set()
    for i, plane in enumerate(planes):
        path = f"site.planes[{i}]"
        name = _name(plane.get(CONF_PLANE_NAME), f"{path}.name", "plane_no_name")
        if name in plane_names:
            raise SiteValidationError("plane_dup_name", f"{path}.name")
        group = plane.get(CONF_SHADE_GROUP)
        plane_names[name] = group.strip() if group is not None else None
        field = CONF_PLANE_DISPLAY_NAME if CONF_PLANE_DISPLAY_NAME in plane else CONF_PLANE_NAME
        label = plane[field]
        if not isinstance(label, str) or any(unicodedata.category(c) == "Cc" for c in label):
            raise SiteValidationError("bad_display_name", f"{path}.{field}")
        # Bare IDs are shown verbatim in the HA select, including surrounding spaces.
        if field == CONF_PLANE_DISPLAY_NAME:
            label = label.strip()
        if not label or len(label) > 100:
            raise SiteValidationError("bad_display_name", f"{path}.{field}")
        if label in labels:
            raise SiteValidationError("duplicate_display_name", f"{path}.{field}")
        labels.add(label)
        entity_path = f"{path}.actual_entity"
        entity = _sensor(plane.get(CONF_ACTUAL_ENTITY), entity_path)
        if entity is not None:
            if entity in actual_sources:
                raise SiteValidationError("duplicate_actual_entity", entity_path)
            actual_sources.add(entity)

        _number(plane.get(CONF_AZIMUTH), 0, 360, f"{path}.azimuth_deg", "bad_azimuth")
        _number(plane.get(CONF_TILT), 0, 90, f"{path}.tilt_deg", "bad_tilt")
        wp = _number(plane.get(CONF_WP), 0, float_info.max, f"{path}.wp", "bad_wp")
        if wp == 0:
            raise SiteValidationError("bad_wp", f"{path}.wp")
        if CONF_EFFICIENCY in plane:
            _number(plane[CONF_EFFICIENCY], 0, 1, f"{path}.efficiency", "bad_efficiency")
        # Ross/Skoplaki literature spans ~0.02–0.056; this wider band permits
        # tuning for different mountings while rejecting invalid coefficients.
        _optional_number(plane.get(CONF_ROSS_COEFF), .005, .12, f"{path}.ross_coeff", "bad_ross_coeff")
        _validate_horizon(plane.get(CONF_HORIZON, []), f"{path}.horizon")

    if ac in actual_sources:
        raise SiteValidationError("measurement_role_collision", "site.ac_actual_entity")
    if ac:
        actual_sources.add(ac)
    _validate_groups(site.get(CONF_GROUPS, []), plane_names, actual_sources)
    # A group named after one of its members is allowed. A non-member
    # would otherwise use the same channel for its own shading (SPEC §9.2).
    for i, group in enumerate(plane_names.values()):
        if group in plane_names and plane_names[group] != group:
            raise SiteValidationError("shade_group_collision", f"site.planes[{i}].shade_group")

    parsed = SiteConfig.from_dict(site)
    # Canonicalize meter IDs and stable-sort duplicate horizon breakpoints so
    # interpolation always sees ordered azimuth and preserves their order.
    return replace(parsed, ac_actual_entity=ac, planes=tuple(
        replace(p, actual_entity=meter_id(p.actual_entity), horizon=tuple(sorted(p.horizon, key=lambda row: row.azimuth_deg)))
        for p in parsed.planes
    ))


def _validate_horizon(raw: Any, path: str) -> None:
    horizon = _list(raw, path)
    if len(horizon) > SITE_MAX_HORIZON_POINTS:
        raise SiteValidationError("too_many_horizon_points", path)
    for i, raw_row in enumerate(horizon):
        row_path = f"{path}[{i}]"
        row = _object(raw_row, _HORIZON_FIELDS, row_path)
        _number(row.get(CONF_HZ_AZIMUTH), 0, 360, f"{row_path}.azimuth_deg", "bad_horizon_azimuth")
        edge = _number(row.get(CONF_HZ_ELEVATION), 0, 90, f"{row_path}.elevation_deg", "bad_horizon_elevation")
        _number(row.get(CONF_HZ_TAU), 0, 1, f"{row_path}.tau", "bad_tau")
        seasonal = _boolean(row.get(CONF_HZ_SEASONAL, False), f"{row_path}.seasonal")
        for key in (CONF_HZ_TAU_LEAFED, CONF_HZ_TAU_BARE):
            tau = row.get(key)
            if seasonal and tau is None:
                raise SiteValidationError("seasonal_missing_tau", f"{row_path}.{key}")
            _optional_number(tau, 0, 1, f"{row_path}.{key}", "bad_tau")
        # More than 0.8 would make a blocked sector nearly disappear from
        # the diffuse integral even though it still blocks the direct beam.
        _optional_number(row.get(CONF_HZ_DIFFUSE_TAU), 0, HZ_DIFFUSE_TAU_MAX,
                         f"{row_path}.diffuse_tau", "bad_diffuse_tau")
        profile = row.get(CONF_HZ_TAU_POINTS)
        leafed = _validate_tau_points(profile, edge, f"{row_path}.tau_points") if profile is not None else []
        bare_profile = row.get(CONF_HZ_TAU_POINTS_BARE)
        if bare_profile is not None:
            bare_path = f"{row_path}.tau_points_bare"
            bare = _list(bare_profile, bare_path, "bad_tau_points")
            if not seasonal or not leafed or len(bare) != len(leafed):
                raise SiteValidationError("seasonal_points_mismatch", bare_path)
            for k, point in enumerate(bare):
                el = _validate_tau_point(point, edge, f"{bare_path}[{k}]", "seasonal_points_mismatch")
                if abs(el - leafed[k]) > 1e-9:
                    raise SiteValidationError("seasonal_points_mismatch", f"{bare_path}[{k}][0]")


def _validate_tau_point(
    raw: Any, edge: float, path: str, elevation_code: str = "tau_points_above_edge",
) -> float:
    point = _list(raw, path, "bad_tau_points")
    if len(point) != 2:
        raise SiteValidationError("bad_tau_points", path)
    elevation = _number(point[0], 0, edge, f"{path}[0]", elevation_code)
    _number(point[1], 0, 1, f"{path}[1]", "bad_tau")
    return elevation


def _validate_tau_points(raw: Any, edge: float, path: str) -> list[float]:
    points = _list(raw, path, "bad_tau_points")
    if not 1 <= len(points) <= 12:
        raise SiteValidationError("bad_tau_points", path)
    elevations: list[float] = []
    for i, point in enumerate(points):
        el = _validate_tau_point(point, edge, f"{path}[{i}]")
        if elevations and el <= elevations[-1]:
            raise SiteValidationError("bad_tau_points", f"{path}[{i}][0]")
        elevations.append(el)
    return elevations


def _validate_groups(raw: Any, plane_names: dict[str, str | None], actual_sources: set[str]) -> None:
    groups = _list(raw, "site.groups")
    group_names: set[str] = set()
    grouped_planes: set[str] = set()
    for i, raw_group in enumerate(groups):
        path = f"site.groups[{i}]"
        group = _object(raw_group, _GROUP_FIELDS, path)
        name = _name(group.get(CONF_GROUP_NAME), f"{path}.name", "group_no_name")
        if name in group_names:
            raise SiteValidationError("group_dup_name", f"{path}.name")
        group_names.add(name)
        source_path = f"{path}.ac_actual_entity"
        source = _sensor(group.get(CONF_AC_ACTUAL_ENTITY), source_path, allow_blank=True)
        if source is not None:
            if source in actual_sources:
                raise SiteValidationError("measurement_role_collision", source_path)
            actual_sources.add(source)
        members = _list(group.get(CONF_GROUP_PLANES, []), f"{path}.plane_names")
        if not members:
            raise SiteValidationError("group_no_planes", f"{path}.plane_names")
        for j, member in enumerate(members):
            member_path = f"{path}.plane_names[{j}]"
            if not isinstance(member, str) or member not in plane_names:
                raise SiteValidationError("group_unknown_plane", member_path)
            if member in grouped_planes:
                # A DC port can contribute to one inverter clamp only.
                raise SiteValidationError("group_duplicate_plane", member_path)
            grouped_planes.add(member)
        limit = _number(group.get(CONF_GROUP_AC_LIMIT), 0, AC_LIMIT_MAX_W, f"{path}.ac_limit_w", "bad_ac_limit")
        if limit == 0:
            raise SiteValidationError("bad_ac_limit", f"{path}.ac_limit_w")
        if CONF_GROUP_INVERTER_EFFICIENCY in group:
            _number(group[CONF_GROUP_INVERTER_EFFICIENCY], INVERTER_EFFICIENCY_MIN, INVERTER_EFFICIENCY_MAX,
                    f"{path}.inverter_efficiency", "bad_inverter_efficiency")
