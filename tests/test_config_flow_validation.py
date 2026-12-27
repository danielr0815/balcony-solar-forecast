"""Plain-pytest tests for the config-flow site validation (HA-free).

These test ``_site_validation.validate_site`` directly — it imports only the
pure core + const, so no Home Assistant install is needed. They also assert
that every error code the validator can raise has a matching translation key
in both ``de.json`` and ``en.json`` (the operator-facing surface).
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
from balcony_solar_forecast._site_validation import (
    SiteValidationError,
    validate_site,
)
from balcony_solar_forecast.const import (
    CONF_AC_ACTUAL_ENTITY,
    CONF_AZIMUTH,
    CONF_EFFICIENCY,
    CONF_GROUP_AC_LIMIT,
    CONF_GROUP_INVERTER_EFFICIENCY,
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
    CONF_PLANE_NAME,
    CONF_PLANES,
    CONF_ROSS_COEFF,
    CONF_SHADE_GROUP,
    CONF_TILT,
    CONF_WP,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_SITE,
    INVERTER_EFFICIENCY_MAX,
    INVERTER_EFFICIENCY_MIN,
)

_COMPONENT_DIR = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "balcony_solar_forecast"
)


def _site() -> dict:
    """A deep copy of the shipped operator site (a known-good baseline)."""
    return copy.deepcopy(DEFAULT_SITE)


# --------------------------------------------------------------------------
# Happy path: the shipped default site must validate and round-trip cleanly.
# --------------------------------------------------------------------------


def test_default_site_valid() -> None:
    site = validate_site(_site())
    assert len(site.planes) == 8
    assert len(site.groups) == 4
    # Round-trips losslessly (config-flow object selector contract).
    assert site.to_dict() == validate_site(site.to_dict()).to_dict()


def test_default_site_returns_parsed_siteconfig() -> None:
    site = validate_site(_site())
    m4 = site.plane_by_name("M4")
    assert m4 is not None
    # M4 carries the seasonal tree rows (SPEC §7.8) — foliage encoded.
    assert any(r.seasonal for r in m4.horizon)


# --------------------------------------------------------------------------
# Structural errors.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [None, [], "site", 42, 3.14])
def test_non_object_rejected(bad) -> None:
    with pytest.raises(SiteValidationError) as exc:
        validate_site(bad)
    assert exc.value.code == "site_not_object"


def test_missing_lat_lon_malformed() -> None:
    site = _site()
    del site["latitude"]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "site_malformed"


def test_no_planes_rejected() -> None:
    site = _site()
    site[CONF_PLANES] = []
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "no_planes"


# --------------------------------------------------------------------------
# Plane field range checks — the classic silent-error traps.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("azimuth", [-1.0, 360.1, 400.0, -155.0])
def test_azimuth_out_of_range(azimuth) -> None:
    """Guards the 25-deg-plane sign-error trap (SPEC §20.1).

    An operator who accidentally enters the Open-Meteo 0=S signed value
    (e.g. -155 for the 25-deg plane) instead of the internal 0=N value must
    be rejected here, not silently mis-modelled.
    """
    site = _site()
    site[CONF_PLANES][0][CONF_AZIMUTH] = azimuth
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_azimuth"


@pytest.mark.parametrize("azimuth", [0.0, 25.0, 115.0, 205.0, 360.0])
def test_azimuth_in_range_ok(azimuth) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_AZIMUTH] = azimuth
    assert validate_site(site) is not None


@pytest.mark.parametrize("tilt", [-0.1, 90.1, 120.0])
def test_tilt_out_of_range(tilt) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_TILT] = tilt
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tilt"


@pytest.mark.parametrize("wp", [0.0, -100.0])
def test_wp_must_be_positive(wp) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_WP] = wp
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_wp"


@pytest.mark.parametrize("eff", [-0.1, 1.5])
def test_efficiency_out_of_range(eff) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_EFFICIENCY] = eff
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_efficiency"


@pytest.mark.parametrize("rc", [0.0, 0.004, 0.13, 1.0, -0.02, float("nan"), float("inf")])
def test_ross_coeff_out_of_range(rc) -> None:
    # The per-plane Ross override must land in the generous physical band
    # [0.005, 0.12] and be finite; anything else is a fat-finger (audit #29).
    site = _site()
    site[CONF_PLANES][0][CONF_ROSS_COEFF] = rc
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_ross_coeff"


@pytest.mark.parametrize("rc", [0.005, 0.02, 0.0342, 0.056, 0.12])
def test_ross_coeff_in_band_ok(rc) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_ROSS_COEFF] = rc
    result = validate_site(site)
    assert result.planes[0].ross_coeff == pytest.approx(rc)


def test_ross_coeff_absent_is_none_and_round_trips() -> None:
    # Ungrouped default plane carries no override and does not emit the key.
    result = validate_site(_site())
    assert all(p.ross_coeff is None for p in result.planes)
    assert CONF_ROSS_COEFF not in result.planes[0].to_dict()


# --------------------------------------------------------------------------
# AC-side additive config: per-group inverter efficiency + site AC meter.
# --------------------------------------------------------------------------


def test_group_inverter_efficiency_default_absent_and_round_trips() -> None:
    # A shipped default group carries the default eta and does NOT emit the key,
    # so it round-trips to the exact pre-AC dict (backward compatible).
    result = validate_site(_site())
    assert all(
        g.inverter_efficiency == DEFAULT_INVERTER_EFFICIENCY
        for g in result.groups
    )
    assert CONF_GROUP_INVERTER_EFFICIENCY not in result.groups[0].to_dict()


def test_group_inverter_efficiency_override_round_trips() -> None:
    site = _site()
    site[CONF_GROUPS][0][CONF_GROUP_INVERTER_EFFICIENCY] = 0.94
    result = validate_site(site)
    assert result.groups[0].inverter_efficiency == pytest.approx(0.94)
    # to_dict emits the override, and the whole site round-trips losslessly.
    d = result.groups[0].to_dict()
    assert d[CONF_GROUP_INVERTER_EFFICIENCY] == pytest.approx(0.94)
    assert result.to_dict() == validate_site(result.to_dict()).to_dict()


@pytest.mark.parametrize(
    "raw,expected",
    [
        (2.0, INVERTER_EFFICIENCY_MAX),   # above ceiling -> clamped down
        (0.1, INVERTER_EFFICIENCY_MIN),   # below floor -> clamped up
        ("bad", DEFAULT_INVERTER_EFFICIENCY),  # garbage -> default
    ],
)
def test_group_inverter_efficiency_clamped_on_load(raw, expected) -> None:
    from balcony_solar_forecast.core.types import SiteConfig

    site = _site()
    site[CONF_GROUPS][0][CONF_GROUP_INVERTER_EFFICIENCY] = raw
    result = SiteConfig.from_dict(site)
    assert result.groups[0].inverter_efficiency == pytest.approx(expected)

    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_inverter_efficiency"
    assert exc.value.path == "site.groups[0].inverter_efficiency"


def test_ac_actual_entity_absent_is_none_and_round_trips() -> None:
    result = validate_site(_site())
    assert result.ac_actual_entity is None
    assert CONF_AC_ACTUAL_ENTITY not in result.to_dict()


def test_ac_actual_entity_set_round_trips() -> None:
    site = _site()
    site[CONF_AC_ACTUAL_ENTITY] = "sensor.total_ac_power"
    result = validate_site(site)
    assert result.ac_actual_entity == "sensor.total_ac_power"
    assert result.to_dict()[CONF_AC_ACTUAL_ENTITY] == "sensor.total_ac_power"
    assert result.to_dict() == validate_site(result.to_dict()).to_dict()


def test_ac_actual_entity_blank_normalised_to_none() -> None:
    site = _site()
    site[CONF_AC_ACTUAL_ENTITY] = "   "
    result = validate_site(site)
    assert result.ac_actual_entity is None


def test_plane_no_name() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_PLANE_NAME] = ""
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "plane_no_name"


def test_plane_dup_name() -> None:
    site = _site()
    site[CONF_PLANES][1][CONF_PLANE_NAME] = site[CONF_PLANES][0][CONF_PLANE_NAME]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "plane_dup_name"


# --------------------------------------------------------------------------
# Horizon-row checks: order, elevation, tau, seasonal completeness.
# --------------------------------------------------------------------------


def test_horizon_unsorted_is_normalised_not_rejected() -> None:
    """An out-of-order horizon table is stable-sorted, not rejected.

    Downstream interpolation needs ascending azimuth; the flow persists the
    canonical (sorted) form so a merely mis-ordered operator entry still
    works. This also covers the shipped M4/M8 default whose seasonal tree
    rows (135/175) follow the far-field 150 breakpoint in source order.
    """
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = list(
        reversed(site[CONF_PLANES][0][CONF_HORIZON])
    )
    result = validate_site(site)
    azimuths = [r.azimuth_deg for r in result.planes[0].horizon]
    assert azimuths == sorted(azimuths)


def test_default_south_horizon_normalised_ascending() -> None:
    """The shipped M4/M8 south horizons come out ascending after validation."""
    result = validate_site(_site())
    for name in ("M4", "M8"):
        plane = result.plane_by_name(name)
        az = [r.azimuth_deg for r in plane.horizon]
        assert az == sorted(az), f"{name} horizon not sorted: {az}"


def test_horizon_sorted_ok() -> None:
    # Default site horizons validate and normalise cleanly.
    assert validate_site(_site()) is not None


@pytest.mark.parametrize("tau", [-0.01, 1.01, 2.0])
def test_horizon_tau_out_of_range(tau) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON][0][CONF_HZ_TAU] = tau
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau"


@pytest.mark.parametrize("elev", [-1.0, 91.0])
def test_horizon_elevation_out_of_range(elev) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON][0][CONF_HZ_ELEVATION] = elev
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_horizon_elevation"


@pytest.mark.parametrize("az", [-1.0, 361.0])
def test_horizon_azimuth_out_of_range(az) -> None:
    site = _site()
    # Single-row horizon so the bad azimuth is what trips (not order).
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {CONF_HZ_AZIMUTH: az, CONF_HZ_ELEVATION: 10.0, CONF_HZ_TAU: 0.0}
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_horizon_azimuth"


def test_seasonal_row_needs_both_taus() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {
            CONF_HZ_AZIMUTH: 140.0,
            CONF_HZ_ELEVATION: 40.0,
            CONF_HZ_TAU: 0.45,
            CONF_HZ_SEASONAL: True,
            CONF_HZ_TAU_LEAFED: 0.45,
            # tau_bare missing
        }
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "seasonal_missing_tau"


def test_seasonal_row_out_of_range_tau() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {
            CONF_HZ_AZIMUTH: 140.0,
            CONF_HZ_ELEVATION: 40.0,
            CONF_HZ_TAU: 0.45,
            CONF_HZ_SEASONAL: True,
            CONF_HZ_TAU_LEAFED: 0.45,
            CONF_HZ_TAU_BARE: 1.9,
        }
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau"


# --------------------------------------------------------------------------
# tau_points inline elevation profile (ADR §2.5, v0.22)
# --------------------------------------------------------------------------


def _profile_row(**overrides) -> dict:
    row = {
        CONF_HZ_AZIMUTH: 80.0,
        CONF_HZ_ELEVATION: 10.0,
        CONF_HZ_TAU: 0.0,
        CONF_HZ_TAU_POINTS: [[4.5, 0.0], [6.5, 0.45], [9.5, 1.0]],
    }
    row.update(overrides)
    return row


def test_tau_points_valid_profile_accepted() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [_profile_row()]
    assert validate_site(site).planes[0].horizon[0].tau_points == ((4.5, 0), (6.5, .45), (9.5, 1))


def test_tau_points_empty_list_rejected() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [_profile_row(**{CONF_HZ_TAU_POINTS: []})]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau_points"


def test_tau_points_too_many_pairs_rejected() -> None:
    site = _site()
    pts = [[float(i) * 0.5, 0.5] for i in range(13)]  # 13 pairs, strictly ascending
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_ELEVATION: 20.0, CONF_HZ_TAU_POINTS: pts})
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau_points"


def test_tau_points_not_ascending_rejected() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_TAU_POINTS: [[4.5, 0.0], [4.5, 0.3], [9.5, 1.0]]})
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau_points"


def test_tau_points_above_edge_rejected() -> None:
    site = _site()
    # Last knot 11.0 sits above the row's elevation_deg edge of 10.0.
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_TAU_POINTS: [[4.5, 0.0], [11.0, 1.0]]})
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "tau_points_above_edge"


def test_tau_points_negative_elevation_rejected() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_TAU_POINTS: [[-1.0, 0.0], [9.5, 1.0]]})
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "tau_points_above_edge"


@pytest.mark.parametrize("tau", [-0.01, 1.5])
def test_tau_points_tau_out_of_range_rejected(tau) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_TAU_POINTS: [[4.5, tau], [9.5, 1.0]]})
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_tau"


def test_tau_points_non_monotone_allowed() -> None:
    # A canopy gap: tau dips at a higher knot. The validator must NOT enforce
    # monotonicity (ADR §2.5 rule 5).
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(**{CONF_HZ_TAU_POINTS: [[4.5, 0.2], [6.5, 0.5], [8.0, 0.41], [9.5, 1.0]]})
    ]
    assert validate_site(site).planes[0].horizon[0].tau_points == ((4.5, .2), (6.5, .5), (8, .41), (9.5, 1))


def test_tau_points_bare_valid_seasonal_accepted() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(
            **{
                CONF_HZ_SEASONAL: True,
                CONF_HZ_TAU_LEAFED: 0.0,
                CONF_HZ_TAU_BARE: 0.5,
                CONF_HZ_TAU_POINTS: [[4.5, 0.0], [6.5, 0.45], [9.5, 1.0]],
                CONF_HZ_TAU_POINTS_BARE: [[4.5, 0.2], [6.5, 0.7], [9.5, 1.0]],
            }
        )
    ]
    row = validate_site(site).planes[0].horizon[0]
    assert row.seasonal
    assert row.tau_points_bare == ((4.5, .2), (6.5, .7), (9.5, 1))
    assert row.tau_points == ((4.5, 0), (6.5, .45), (9.5, 1))


def test_tau_points_bare_raster_mismatch_rejected() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        _profile_row(
            **{
                CONF_HZ_SEASONAL: True,
                CONF_HZ_TAU_LEAFED: 0.0,
                CONF_HZ_TAU_BARE: 0.5,
                CONF_HZ_TAU_POINTS: [[4.5, 0.0], [6.5, 0.45], [9.5, 1.0]],
                # different el at the middle knot -> raster mismatch
                CONF_HZ_TAU_POINTS_BARE: [[4.5, 0.2], [7.0, 0.7], [9.5, 1.0]],
            }
        )
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "seasonal_points_mismatch"


def test_tau_points_bare_without_leafed_points_rejected() -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {
            CONF_HZ_AZIMUTH: 80.0,
            CONF_HZ_ELEVATION: 10.0,
            CONF_HZ_TAU: 0.45,
            CONF_HZ_SEASONAL: True,
            CONF_HZ_TAU_LEAFED: 0.45,
            CONF_HZ_TAU_BARE: 0.8,
            # bare profile but NO leafed tau_points to blend against
            CONF_HZ_TAU_POINTS_BARE: [[4.5, 0.2], [9.5, 1.0]],
        }
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "seasonal_points_mismatch"


def test_diffuse_tau_valid_wall_accepted() -> None:
    # A bright-wall row: opaque beam (tau 0) + diffuse override 0.5 (ADR §3.5).
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {CONF_HZ_AZIMUTH: 195.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0,
         CONF_HZ_DIFFUSE_TAU: 0.5},
        {CONF_HZ_AZIMUTH: 360.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0,
         CONF_HZ_DIFFUSE_TAU: 0.5},
    ]
    assert validate_site(site) is not None


@pytest.mark.parametrize("val", [0.0, 0.8])
def test_diffuse_tau_boundaries_accepted(val) -> None:
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {CONF_HZ_AZIMUTH: 195.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0,
         CONF_HZ_DIFFUSE_TAU: val},
        {CONF_HZ_AZIMUTH: 360.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0},
    ]
    assert validate_site(site) is not None


@pytest.mark.parametrize("val", [-0.01, 0.81, 1.0])
def test_diffuse_tau_out_of_range_rejected(val) -> None:
    # ADR §3.7: the 0.8 cap is a guard-rail; >0.8 (and <0) is rejected.
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {CONF_HZ_AZIMUTH: 195.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0,
         CONF_HZ_DIFFUSE_TAU: val},
        {CONF_HZ_AZIMUTH: 360.0, CONF_HZ_ELEVATION: 90.0, CONF_HZ_TAU: 0.0},
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_diffuse_tau"


def test_diffuse_tau_valid_on_semi_transparent_tree_row() -> None:
    # ADR §3.7 rule 2: diffuse_tau is valid independently of tau / tau_points.
    site = _site()
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {CONF_HZ_AZIMUTH: 60.0, CONF_HZ_ELEVATION: 10.0, CONF_HZ_TAU: 0.0,
         CONF_HZ_TAU_POINTS: [[4.5, 0.0], [9.5, 1.0]], CONF_HZ_DIFFUSE_TAU: 0.5},
        {CONF_HZ_AZIMUTH: 100.0, CONF_HZ_ELEVATION: 10.0, CONF_HZ_TAU: 0.0},
    ]
    assert validate_site(site) is not None


def test_diffuse_tau_round_trip_stable() -> None:
    from balcony_solar_forecast.core.types import HorizonRow

    row = HorizonRow(195.0, 90.0, 0.0, diffuse_tau=0.5)
    again = HorizonRow.from_dict(row.to_dict())
    assert again.diffuse_tau == row.diffuse_tau
    assert again.to_dict() == row.to_dict()
    # Only-when-set: a row without the override emits no key (byte-identical).
    plain = HorizonRow(195.0, 90.0, 0.0)
    assert CONF_HZ_DIFFUSE_TAU not in plain.to_dict()


def test_tau_points_round_trip_stable() -> None:
    from balcony_solar_forecast.core.types import HorizonRow

    row = HorizonRow(
        80.0, 10.0, 0.0,
        tau_points=((4.5, 0.0), (6.5, 0.45), (9.5, 1.0)),
    )
    again = HorizonRow.from_dict(row.to_dict())
    assert again.tau_points == row.tau_points
    assert again.to_dict() == row.to_dict()


# --------------------------------------------------------------------------
# Inverter-group checks.
# --------------------------------------------------------------------------


def test_group_unknown_plane() -> None:
    site = _site()
    site[CONF_GROUPS][0][CONF_GROUP_PLANES] = ["DoesNotExist"]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "group_unknown_plane"


def test_group_no_planes() -> None:
    site = _site()
    site[CONF_GROUPS][0][CONF_GROUP_PLANES] = []
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "group_no_planes"


@pytest.mark.parametrize("across_groups", [False, True])
def test_group_plane_may_appear_only_once(across_groups: bool) -> None:
    """A DC port cannot be double-counted under one or two clip ceilings."""
    site = _site()
    first = site[CONF_GROUPS][0][CONF_GROUP_PLANES][0]
    if across_groups:
        site[CONF_GROUPS][1][CONF_GROUP_PLANES].append(first)
    else:
        site[CONF_GROUPS][0][CONF_GROUP_PLANES].append(first)

    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)

    assert exc.value.code == "group_duplicate_plane"


@pytest.mark.parametrize("limit", [0.0, -1.0])
def test_group_bad_ac_limit(limit) -> None:
    site = _site()
    site[CONF_GROUPS][0][CONF_GROUP_AC_LIMIT] = limit
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "bad_ac_limit"


def test_group_dup_name() -> None:
    site = _site()
    site[CONF_GROUPS][1]["name"] = site[CONF_GROUPS][0]["name"]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "group_dup_name"


def test_site_with_no_groups_ok() -> None:
    """Groups are optional at validation time (empty AC-clamp set allowed)."""
    site = _site()
    site[CONF_GROUPS] = []
    assert validate_site(site).groups == ()


# --------------------------------------------------------------------------
# Shade groups (SPEC §9.2): shared shademap channel + aliasing guard.
# --------------------------------------------------------------------------


def test_shade_group_shared_by_two_planes_ok() -> None:
    """Two planes may share a group named neither of them (a site channel)."""
    site = _site()
    site[CONF_PLANES][0][CONF_SHADE_GROUP] = "south"
    site[CONF_PLANES][3][CONF_SHADE_GROUP] = "south"
    result = validate_site(site)
    assert result.plane_by_name("M1").shade_channel == "south"
    assert result.plane_by_name("M4").shade_channel == "south"


def test_shade_group_named_after_own_member_ok() -> None:
    """A group named after a plane that itself carries the group is allowed."""
    site = _site()
    # M1 and M2 both share M2's shading -> group "M2", member M2 carries it.
    site[CONF_PLANES][0][CONF_SHADE_GROUP] = "M2"
    site[CONF_PLANES][1][CONF_SHADE_GROUP] = "M2"
    result = validate_site(site)
    assert result.plane_by_name("M1").shade_channel == "M2"
    assert result.plane_by_name("M2").shade_channel == "M2"


def test_shade_group_collides_with_non_member_plane_name() -> None:
    """A group equal to a plane name the plane does not itself carry -> error."""
    site = _site()
    # M1 groups under "M2" but M2 does NOT carry group "M2": M2's own channel
    # would silently alias into the pool.
    site[CONF_PLANES][0][CONF_SHADE_GROUP] = "M2"
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "shade_group_collision"


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_shade_group_empty_rejected(blank) -> None:
    """An explicit blank / whitespace shade_group is a fat-finger, not None."""
    site = _site()
    site[CONF_PLANES][0][CONF_SHADE_GROUP] = blank
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "shade_group_empty"


def test_shade_group_absent_is_backward_compatible() -> None:
    """No shade_group anywhere -> every plane keeps its own channel."""
    result = validate_site(_site())
    for plane in result.planes:
        assert plane.shade_group is None
        assert plane.shade_channel == plane.name


# --------------------------------------------------------------------------
# Cardinality limits (SPEC §7.2-§7.4): a pasted/crafted site object must not
# allocate unbounded planes, shademap channels or horizon rows.
# --------------------------------------------------------------------------


def test_too_many_planes_rejected() -> None:
    site = _site()
    # 9 planes > SITE_MAX_PLANES (8), no shade groups -> the plane cap fires.
    site[CONF_PLANES] = site[CONF_PLANES] + [
        {**copy.deepcopy(site[CONF_PLANES][0]), CONF_PLANE_NAME: "M9"}
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "too_many_planes"


def test_max_planes_exactly_at_limit_ok() -> None:
    # The shipped reference site already sits exactly at the cap (8 planes).
    assert len(validate_site(_site()).planes) == 8


def test_too_many_shade_groups_rejected() -> None:
    # 9 distinct shade groups > SITE_MAX_SHADE_GROUPS (8). With the plane cap
    # at 8 this shape necessarily also has too many planes; the pooled-channel
    # limit is checked FIRST (each group is a whole shademap channel of bins).
    site = _site()
    site[CONF_PLANES] = site[CONF_PLANES] + [
        {**copy.deepcopy(site[CONF_PLANES][0]), CONF_PLANE_NAME: "M9"}
    ]
    for idx, plane in enumerate(site[CONF_PLANES]):
        plane[CONF_SHADE_GROUP] = f"G{idx}"
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "too_many_shade_groups"


def test_shade_groups_at_limit_ok() -> None:
    site = _site()
    for idx, plane in enumerate(site[CONF_PLANES]):
        plane[CONF_SHADE_GROUP] = f"G{idx}"  # 8 distinct groups == the cap
    assert [p.shade_group for p in validate_site(site).planes] == [f"G{i}" for i in range(8)]


def test_too_many_horizon_points_rejected() -> None:
    site = _site()
    row = site[CONF_PLANES][0][CONF_HORIZON][0]
    # 65 rows > SITE_MAX_HORIZON_POINTS (64), all individually valid.
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {**row, CONF_HZ_AZIMUTH: float(i)} for i in range(65)
    ]
    with pytest.raises(SiteValidationError) as exc:
        validate_site(site)
    assert exc.value.code == "too_many_horizon_points"


def test_horizon_points_at_limit_ok() -> None:
    site = _site()
    row = site[CONF_PLANES][0][CONF_HORIZON][0]
    site[CONF_PLANES][0][CONF_HORIZON] = [
        {**row, CONF_HZ_AZIMUTH: float(i)} for i in range(64)
    ]
    assert validate_site(site) is not None


# --------------------------------------------------------------------------
# Translation coverage: every raisable code must exist in both locales.
# --------------------------------------------------------------------------

_ALL_ERROR_CODES = {
    "site_not_object",
    "site_malformed",
    "site_unknown_key",
    "invalid_sensor_id",
    "bad_albedo",
    "bad_beam_gain",
    "bad_inverter_efficiency",
    "no_planes",
    "plane_no_name",
    "plane_dup_name",
    "bad_azimuth",
    "bad_tilt",
    "bad_wp",
    "bad_efficiency",
    "bad_ross_coeff",
    "bad_horizon_azimuth",
    "bad_horizon_elevation",
    "bad_tau",
    "seasonal_missing_tau",
    "bad_tau_points",
    "tau_points_above_edge",
    "seasonal_points_mismatch",
    "bad_diffuse_tau",
    "group_no_name",
    "group_dup_name",
    "group_no_planes",
    "group_unknown_plane",
    "group_duplicate_plane",
    "bad_ac_limit",
    "shade_group_empty",
    "shade_group_collision",
    "too_many_planes",
    "too_many_shade_groups",
    "too_many_horizon_points",
}


@pytest.mark.parametrize("locale", ["de", "en"])
def test_translation_covers_all_error_codes(locale) -> None:
    path = _COMPONENT_DIR / "translations" / f"{locale}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    config_errors = set(data["config"]["error"])
    options_errors = set(data["options"]["error"])
    # Config-step codes include name_required; the options step never raises it.
    missing_config = _ALL_ERROR_CODES - config_errors
    assert not missing_config, f"{locale} config missing: {missing_config}"
    # Options errors are the site codes only (no name_required).
    missing_options = (_ALL_ERROR_CODES - {"site_not_object"}) - options_errors
    # site_not_object is still raisable in options too, so require it there.
    assert "site_not_object" in options_errors
    assert not missing_options, f"{locale} options missing: {missing_options}"


@pytest.mark.parametrize("locale", ["de", "en"])
def test_translation_has_user_reconfigure_and_init_steps(locale) -> None:
    path = _COMPONENT_DIR / "translations" / f"{locale}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "user" in data["config"]["step"]
    # Structural setup now edits into entry.data via the reconfigure flow.
    assert "reconfigure" in data["config"]["step"]
    assert "init" in data["options"]["step"]
    # The structural fields carry a label in the user AND the reconfigure step;
    # the name is set once in the user step and immutable thereafter.
    for field in ("latitude", "longitude", "site"):
        assert field in data["config"]["step"]["user"]["data"]
        assert field in data["config"]["step"]["reconfigure"]["data"]
    assert "name" in data["config"]["step"]["user"]["data"]
    assert "name" not in data["config"]["step"]["reconfigure"]["data"]
    # The slim options step labels only the runtime tunables — no structural
    # fields (they moved to reconfigure so options can't shadow entry.data).
    init_data = data["options"]["step"]["init"]["data"]
    for tunable in (
        "fast_learner_enabled",
        "slow_learner_enabled",
        "day_ahead_bias_enabled",
        "quantiles_enabled",
        "ensemble_enabled",
    ):
        assert tunable in init_data
    for structural in (
        "latitude",
        "longitude",
        "site",
        "fetch_interval_seconds",
        "recompute_interval_seconds",
    ):
        assert structural not in init_data


def test_de_and_en_have_same_error_keys() -> None:
    de = json.loads((_COMPONENT_DIR / "translations" / "de.json").read_text("utf-8"))
    en = json.loads((_COMPONENT_DIR / "translations" / "en.json").read_text("utf-8"))
    assert set(de["config"]["error"]) == set(en["config"]["error"])
    assert set(de["options"]["error"]) == set(en["options"]["error"])


# --------------------------------------------------------------------------
# Entity + service name coverage: every translation_key set on an entity and
# the get_forecast service must resolve to a name in both locales, otherwise
# the seven entities collapse onto the bare device name and become
# indistinguishable in battery_manager's entity picker (SPEC §14).
# --------------------------------------------------------------------------

# translation_key -> platform, mirroring sensor.py / binary_sensor.py.
_ENTITY_TRANSLATION_KEYS = {
    "sensor": {
        "energy_production_today",
        "energy_production_tomorrow",
        "energy_production_d2",
        "power_production_now",
        "last_fetch_age_min",
        "source_status",
    },
    "binary_sensor": {"degraded"},
}

_SOURCE_STATUS_STATES = {"fresh", "cached", "physics_fallback", "unavailable"}


@pytest.mark.parametrize("locale", ["de", "en"])
def test_translation_covers_all_entity_names(locale) -> None:
    path = _COMPONENT_DIR / "translations" / f"{locale}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    entity = data.get("entity", {})
    for platform, keys in _ENTITY_TRANSLATION_KEYS.items():
        section = entity.get(platform, {})
        for key in keys:
            assert key in section, f"{locale}: entity.{platform}.{key} missing"
            assert section[key].get("name"), (
                f"{locale}: entity.{platform}.{key}.name empty"
            )
    # The source_status ENUM sensor needs a state map for each ladder rung.
    states = entity["sensor"]["source_status"].get("state", {})
    assert set(states) >= _SOURCE_STATUS_STATES, (
        f"{locale}: source_status states missing {_SOURCE_STATUS_STATES - set(states)}"
    )


@pytest.mark.parametrize("locale", ["de", "en"])
def test_translation_has_get_forecast_service(locale) -> None:
    path = _COMPONENT_DIR / "translations" / f"{locale}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    svc = data.get("services", {}).get("get_forecast", {})
    assert svc.get("name"), f"{locale}: get_forecast service name missing"
    assert svc.get("description"), f"{locale}: get_forecast service description missing"
    assert "entry_id" in svc.get("fields", {}), f"{locale}: entry_id field missing"


def test_de_and_en_entity_and_service_keys_match() -> None:
    de = json.loads((_COMPONENT_DIR / "translations" / "de.json").read_text("utf-8"))
    en = json.loads((_COMPONENT_DIR / "translations" / "en.json").read_text("utf-8"))
    assert set(de["entity"]["sensor"]) == set(en["entity"]["sensor"])
    assert set(de["entity"]["binary_sensor"]) == set(en["entity"]["binary_sensor"])
    assert set(de["services"]) == set(en["services"])


def _translation_key_paths(obj, prefix: str = "") -> set[str]:
    """All dotted KEY paths in a nested translation dict (keys only, no values).

    Recurses into dicts; a non-dict value (a translated string) is a leaf, so the
    comparison is purely structural — the German and English *values* differ by
    design, only their key trees must match.
    """
    paths: set[str] = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else key
            paths.add(path)
            paths |= _translation_key_paths(value, path)
    return paths


def test_de_and_en_full_key_structure_matches() -> None:
    """Complete recursive key-tree equality between en.json and de.json.

    Supplements the section-scoped parity checks above with ONE comparison over
    the entire nested structure, so every section is covered — including
    ``entity.select`` / ``entity.date``, ``issues``, per-service ``fields`` and
    the ``config`` / ``options`` step ``data`` labels. A key added to one locale
    but not the other (an untranslated surface) fails here.
    """
    de = json.loads((_COMPONENT_DIR / "translations" / "de.json").read_text("utf-8"))
    en = json.loads((_COMPONENT_DIR / "translations" / "en.json").read_text("utf-8"))
    de_paths = _translation_key_paths(de)
    en_paths = _translation_key_paths(en)
    only_de = de_paths - en_paths
    only_en = en_paths - de_paths
    assert not only_de, f"keys only in de.json: {sorted(only_de)}"
    assert not only_en, f"keys only in en.json: {sorted(only_en)}"


# --------------------------------------------------------------------------
# icons.json (quality-scale): entity icons belong in the central icons file,
# keyed by translation_key, not hardcoded as _attr_icon. Every migrated entity
# icon key must resolve to a translated entity name, every icon (entity + the
# five services) must be an mdi glyph, and the platform modules must no longer
# hardcode an icon that now lives in icons.json.
# --------------------------------------------------------------------------

_PLATFORM_MODULES = ("sensor.py", "binary_sensor.py", "select.py", "date.py")

# No platform module hardcodes an icon anymore: every entity icon lives in
# icons.json (the one former exception — the dynamic per-comparison MAE sensor,
# which had no stable translation_key — is gone with the external comparisons).
_ALLOWED_SOURCE_ICONS: set[str] = set()


def _load_icons() -> dict:
    return json.loads((_COMPONENT_DIR / "icons.json").read_text("utf-8"))


def test_icons_json_entity_keys_have_translations_and_are_mdi() -> None:
    en = json.loads((_COMPONENT_DIR / "translations" / "en.json").read_text("utf-8"))
    en_entity = en["entity"]
    for platform, keys in _load_icons()["entity"].items():
        section = en_entity.get(platform, {})
        for key, spec in keys.items():
            assert key in section, (
                f"icons.json entity.{platform}.{key} has no en.json entity name"
            )
            assert spec["default"].startswith("mdi:"), (
                f"icons.json entity.{platform}.{key} icon is not an mdi glyph"
            )


def test_icons_json_service_icons_are_declared_and_mdi() -> None:
    en = json.loads((_COMPONENT_DIR / "translations" / "en.json").read_text("utf-8"))
    for service, icon in _load_icons().get("services", {}).items():
        assert service in en["services"], (
            f"icons.json services.{service} is not a declared service"
        )
        assert icon.startswith("mdi:"), (
            f"icons.json services.{service} icon is not an mdi glyph"
        )


def test_platform_modules_do_not_hardcode_migrated_icons() -> None:
    migrated = {
        spec["default"]
        for keys in _load_icons()["entity"].values()
        for spec in keys.values()
    }
    pattern = re.compile(r'_attr_icon\s*=\s*"([^"]+)"')
    for module in _PLATFORM_MODULES:
        src = (_COMPONENT_DIR / module).read_text(encoding="utf-8")
        found = set(pattern.findall(src))
        # No icon that now lives in icons.json may still be hardcoded on a class.
        assert not (found & migrated), (
            f"{module} still hardcodes migrated icon(s): {found & migrated}"
        )
        # No _attr_icon may be left anywhere (every icon lives in icons.json).
        assert found <= _ALLOWED_SOURCE_ICONS, (
            f"{module} hardcodes unexpected _attr_icon(s): "
            f"{found - _ALLOWED_SOURCE_ICONS}"
        )
