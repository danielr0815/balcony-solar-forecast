"""Tests for the learner services (import_bootstrap / dump_shademap, SPEC §9.1/§12.5).

The pure polar-table builder is exercised directly (bin-centre math, malformed
input tolerance, deterministic ordering). The two service handlers are driven
against fake hass/coordinator doubles: payload/path resolution + single-entry
targeting for import_bootstrap, and the per-entry polar dump for dump_shademap.

Needs Home Assistant (the service handlers import ServiceValidationError etc.);
skipped on the plain-core path.
"""

from __future__ import annotations

import json
from datetime import date
from unittest.mock import AsyncMock, Mock

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("voluptuous")

from balcony_solar_forecast import _services as svc  # noqa: E402
from balcony_solar_forecast.const import (  # noqa: E402
    DOMAIN,
    SHADEMAP_AZ_BIN_DEG,
    SHADEMAP_EL_BIN_DEG,
)
from homeassistant.core import Context  # noqa: E402
from homeassistant.exceptions import ServiceValidationError  # noqa: E402

# --------------------------------------------------------------------------
# Pure polar-table builder.
# --------------------------------------------------------------------------


def test_build_polar_table_bin_centres_and_sorting():
    state = {
        "version": 1,
        "channels": {
            "M4": {
                # az_idx 41 -> centre (41+0.5)*5 = 207.5 ; el_idx 16 -> 41.25
                "41:16:1": {"tau": 0.42, "n": 7},
                # az_idx 20 -> 102.5 ; el_idx 4 -> 11.25 ; half 0
                "20:4:0": {"tau": 1.05, "n": 3},
            }
        },
    }
    table = svc.build_polar_table(state)
    rows = table["channels"]["M4"]["bins"]
    assert len(rows) == 2
    # Sorted by (half, sun_az, sun_el): half 0 row first.
    assert rows[0]["half"] == 0
    assert rows[0]["sun_az"] == pytest.approx(20.5 * SHADEMAP_AZ_BIN_DEG)
    assert rows[0]["sun_el"] == pytest.approx(4.5 * SHADEMAP_EL_BIN_DEG)
    assert rows[0]["tau"] == pytest.approx(1.05)
    assert rows[0]["n"] == 3
    assert rows[1]["half"] == 1
    assert rows[1]["sun_az"] == pytest.approx(41.5 * SHADEMAP_AZ_BIN_DEG)


def test_build_polar_table_skips_malformed():
    state = {
        "channels": {
            "M1": {
                "bad-key": {"tau": 0.5, "n": 1},       # not 3 parts
                "1:2:9": {"tau": 0.5, "n": 1},         # half out of range
                "1:x:0": {"tau": 0.5, "n": 1},         # non-int index
                "3:4:0": {"n": 1},                      # no tau
                "5:6:1": {"tau": 0.7, "n": 2},         # the only good row
            },
            "not-a-dict": "junk",
        }
    }
    table = svc.build_polar_table(state)
    rows = table["channels"]["M1"]["bins"]
    assert len(rows) == 1
    assert rows[0]["tau"] == pytest.approx(0.7)
    assert "not-a-dict" not in table["channels"]


def test_build_polar_table_accepts_shademap_state_object():
    from balcony_solar_forecast.core.types import ShademapBin, ShademapState

    state = ShademapState(
        channels={"M8": {"10:5:1": ShademapBin(tau=0.3, n=12)}}
    )
    table = svc.build_polar_table(state)
    rows = table["channels"]["M8"]["bins"]
    assert rows[0]["tau"] == pytest.approx(0.3)
    assert rows[0]["n"] == 12


def test_build_polar_table_empty_and_garbage():
    assert svc.build_polar_table({}) == {"channels": {}}
    assert svc.build_polar_table(None) == {"channels": {}}
    assert svc.build_polar_table("nope") == {"channels": {}}


def test_parse_bin_key_and_tau_n():
    assert svc._parse_bin_key("41:16:1") == (41, 16, 1)
    assert svc._parse_bin_key("41:16:2") is None
    assert svc._parse_bin_key("a:b:c") is None
    assert svc._parse_bin_key(123) is None
    tau, n = svc._tau_n_of({"tau": 0.5, "n": 4})
    assert tau == pytest.approx(0.5)
    assert n == 4
    assert svc._tau_n_of({"n": 4}) == (None, 0)


# --------------------------------------------------------------------------
# Fakes for the service handlers.
# --------------------------------------------------------------------------


class _FakeConfig:
    def __init__(self, allowed=True):
        self._allowed = allowed

    def is_allowed_path(self, path):
        return self._allowed


class _FakeHass:
    def __init__(self, store, *, allowed=True):
        self.data = {DOMAIN: store}
        self.config = _FakeConfig(allowed)

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class _FakeCoordinator:
    def __init__(self, *, shademap=None, import_result=None):
        self._shademap = shademap
        self._import_result = import_result
        self.imported = None

    async def async_import_bootstrap(self, data):
        self.imported = data
        return self._import_result if self._import_result is not None else {}

    def get_shademap_state(self):
        return self._shademap


class _LegacyCoordinator:
    """A coordinator predating the learner build (no import method)."""


class _Call:
    def __init__(self, data):
        self.data = data
        self.context = Context()


# --------------------------------------------------------------------------
# import_bootstrap: payload/path resolution and single-entry targeting.
# --------------------------------------------------------------------------


async def test_import_bootstrap_inline_dict_forwarded():
    coord = _FakeCoordinator(import_result={"bias_cells": 4})
    hass = _FakeHass({"e1": coord})
    payload = {"schema_version": 1, "bias_state": {}, "shademap_state": {}}
    resp = await svc._handle_import_bootstrap(hass, _Call({"payload": payload}))
    assert coord.imported == payload
    assert resp == {"result": {"bias_cells": 4, "target": {"entry_id": "e1"}}}


async def test_import_bootstrap_json_string_parsed():
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord})
    payload = {"schema_version": 1}
    resp = await svc._handle_import_bootstrap(
        hass, _Call({"payload": json.dumps(payload)})
    )
    assert coord.imported == payload
    assert resp == {"result": {"target": {"entry_id": "e1"}}}


async def test_import_bootstrap_from_path(tmp_path):
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord})
    f = tmp_path / "boot.json"
    payload = {"schema_version": 1, "shademap_state": {"channels": {}}}
    f.write_text(json.dumps(payload), encoding="utf-8")
    await svc._handle_import_bootstrap(hass, _Call({"path": str(f)}))
    assert coord.imported == payload


async def test_import_bootstrap_rejects_disallowed_path(tmp_path, monkeypatch):
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord}, allowed=False)
    f = tmp_path / "boot.json"
    f.write_text("{}", encoding="utf-8")
    read_text = Mock(wraps=svc._read_text)
    executor = AsyncMock(wraps=hass.async_add_executor_job)
    monkeypatch.setattr(svc, "_read_text", read_text)
    monkeypatch.setattr(hass, "async_add_executor_job", executor)

    with pytest.raises(ServiceValidationError, match="Path is not inside an allowed directory"):
        await svc._handle_import_bootstrap(hass, _Call({"path": str(f)}))
    executor.assert_not_called()
    read_text.assert_not_called()
    assert coord.imported is None


async def test_import_bootstrap_requires_exactly_one_source():
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord})
    # Neither.
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(hass, _Call({}))
    # Both.
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(
            hass, _Call({"payload": {}, "path": "/x"})
        )


async def test_import_bootstrap_bad_json_string():
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(
            hass, _Call({"payload": "{not json"})
        )


async def test_import_bootstrap_json_not_object():
    coord = _FakeCoordinator()
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(hass, _Call({"payload": "[1,2,3]"}))


async def test_import_bootstrap_multiple_entries_needs_id():
    coord1 = _FakeCoordinator()
    coord2 = _FakeCoordinator()
    hass = _FakeHass({"e1": coord1, "e2": coord2})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(hass, _Call({"payload": {}}))
    # With an explicit id it resolves.
    await svc._handle_import_bootstrap(
        hass, _Call({"payload": {"schema_version": 1}, "entry_id": "e2"})
    )
    assert coord2.imported == {"schema_version": 1}
    assert coord1.imported is None


async def test_import_bootstrap_unknown_entry():
    hass = _FakeHass({"e1": _FakeCoordinator()})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(
            hass, _Call({"payload": {}, "entry_id": "nope"})
        )


async def test_import_bootstrap_unsupported_coordinator():
    hass = _FakeHass({"e1": _LegacyCoordinator()})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(
            hass, _Call({"payload": {"schema_version": 1}})
        )


# --------------------------------------------------------------------------
# dump_shademap handler.
# --------------------------------------------------------------------------


def test_dump_shademap_all_entries():
    state = {"channels": {"M4": {"41:16:1": {"tau": 0.42, "n": 7}}}}
    coord = _FakeCoordinator(shademap=state)
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_dump_shademap(hass, _Call({}))
    assert set(resp) == {"entries"}
    rows = resp["entries"]["e1"]["channels"]["M4"]["bins"]
    assert rows[0]["tau"] == pytest.approx(0.42)


def test_dump_shademap_entry_filter():
    coordA = _FakeCoordinator(shademap={"channels": {}})
    coordB = _FakeCoordinator(shademap={"channels": {}})
    hass = _FakeHass({"A": coordA, "B": coordB})
    resp = svc._handle_dump_shademap(hass, _Call({"entry_id": "B"}))
    assert list(resp["entries"]) == ["B"]


def test_dump_shademap_unsupported_coordinator():
    class _Bare:
        pass

    hass = _FakeHass({"e1": _Bare()})
    resp = svc._handle_dump_shademap(hass, _Call({}))
    assert resp["entries"]["e1"] == {"channels": {}, "available": False}


def test_dump_shademap_getter_raises_is_caught():
    class _Boom:
        def get_shademap_state(self):
            raise RuntimeError("kaboom")

    hass = _FakeHass({"e1": _Boom()})
    resp = svc._handle_dump_shademap(hass, _Call({}))
    assert "error" in resp["entries"]["e1"]


# --------------------------------------------------------------------------
# reset_day_ahead_bias
# --------------------------------------------------------------------------


async def test_reset_day_ahead_bias_forwards_and_returns():
    class _Resettable:
        def __init__(self):
            self.called = False

        async def async_reset_day_ahead_bias(self):
            self.called = True
            return {"cleared_cells": 3}

    coord = _Resettable()
    hass = _FakeHass({"e1": coord})
    resp = await svc._handle_reset_day_ahead_bias(hass, _Call({}))
    assert coord.called is True
    assert resp == {"result": {"cleared_cells": 3}}


async def test_reset_day_ahead_bias_unsupported_coordinator():
    hass = _FakeHass({"e1": _LegacyCoordinator()})
    with pytest.raises(ServiceValidationError):
        await svc._handle_reset_day_ahead_bias(hass, _Call({}))


# --------------------------------------------------------------------------
# FIX-4: real-coordinator integration (import_bootstrap / dump_shademap must
# work against the ACTUAL BalconySolarCoordinator, not just the fake).
# --------------------------------------------------------------------------


class _FakeHAStore:
    """Minimal HA Store stand-in (pattern from tests/test_store_v2.py)."""

    def __init__(self, initial=None):
        self._initial = initial
        self.saved = None

    async def async_load(self):
        return self._initial

    def async_delay_save(self, data_func, delay):
        self.saved = data_func()

    async def async_save(self, data):
        self.saved = data


def _real_coordinator():
    """A real BalconySolarCoordinator over a real ForecastStore (fake HA Store).

    Built via __new__ with only the attributes the import/dump path touches.
    """
    from collections import deque

    from custom_components.balcony_solar_forecast.coordinator import (
        BalconySolarCoordinator,
    )
    from custom_components.balcony_solar_forecast.core.types import (
        BiasState,
        DriftState,
        LearnerConfig,
        PlaneConfig,
        QuantileState,
        ShademapState,
        SiteConfig,
    )
    from custom_components.balcony_solar_forecast.store import ForecastStore

    store = ForecastStore(None, "e1", store=_FakeHAStore())  # type: ignore[arg-type]

    c = BalconySolarCoordinator.__new__(BalconySolarCoordinator)
    from custom_components.balcony_solar_forecast._operations import LearnerOperations
    c._operations = LearnerOperations()
    c._store = store
    c._site = SiteConfig(
        latitude=48.5, longitude=12.2,
        planes=(PlaneConfig(name="M1", azimuth_deg=115.0, tilt_deg=70.0,
                            wp=370.0, actual_entity="sensor.m1"),),
        groups=(),
    )
    c._bias_state = BiasState()
    c._shademap_state = ShademapState()
    c._quantile_state = QuantileState()
    c._drift_state = DriftState()
    c._learner_config = LearnerConfig()
    c._learner_states_loaded = True
    c._intraday_samples = deque()

    # async_request_refresh is a no-op for the import path here.
    async def _noop_refresh():
        return None

    c.async_request_refresh = _noop_refresh  # type: ignore[method-assign]
    return c, store


def _valid_bootstrap(sig):
    from balcony_solar_forecast.const import (
        BOOTSTRAP_KEY_BIAS,
        BOOTSTRAP_KEY_SCHEMA,
        BOOTSTRAP_KEY_SHADEMAP,
        BOOTSTRAP_KEY_SITE_SIGNATURE,
        BOOTSTRAP_SCHEMA_VERSION,
    )

    return {
        BOOTSTRAP_KEY_SCHEMA: BOOTSTRAP_SCHEMA_VERSION,
        BOOTSTRAP_KEY_SITE_SIGNATURE: sig,
        BOOTSTRAP_KEY_SHADEMAP: {
            "version": 1,
            "channels": {"M1": {"10:15:1": {"tau": 0.3, "n": 999}}},
        },
        BOOTSTRAP_KEY_BIAS: {
            "version": 1,
            "cells": {"clear|midday": {"theta": 0.9, "covariance": 1.0, "n": 5}},
        },
    }


async def test_import_bootstrap_end_to_end():
    from balcony_solar_forecast.const import BOOTSTRAP_MAX_BIN_N

    coord, store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())
    call = _Call({"payload": payload})
    fake_hass = _FakeHass({"e1": coord})
    resp = await svc._handle_import_bootstrap(fake_hass, call)

    assert resp["result"]["shademap_bins"] == 1
    # Cap applied on the backfilled bin.
    bin_ = store.get_shademap_state().channels["M1"]["10:15:1"]
    assert bin_.n == BOOTSTRAP_MAX_BIN_N
    # In-memory state re-synced from the store (stale-memory regression).
    assert coord._shademap_state.channels["M1"]["10:15:1"].n == BOOTSTRAP_MAX_BIN_N
    # A rollback snapshot was pushed.
    assert len(store.get_snapshots()) == 1


async def test_import_bootstrap_schema_mismatch_is_validation_error():
    coord, store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())
    payload["schema_version"] = 999
    fake_hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(fake_hass, _Call({"payload": payload}))
    # Store + memory unchanged.
    assert store.get_shademap_state().channels == {}
    assert coord._shademap_state.channels == {}


async def test_import_bootstrap_wrong_site_is_validation_error():
    coord, store = _real_coordinator()
    payload = _valid_bootstrap("deadbeefdeadbeef")  # wrong signature
    fake_hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        await svc._handle_import_bootstrap(fake_hass, _Call({"payload": payload}))
    assert coord._shademap_state.channels == {}


async def test_dump_shademap_returns_imported_bins():
    coord, _store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())
    fake_hass = _FakeHass({"e1": coord})
    await svc._handle_import_bootstrap(fake_hass, _Call({"payload": payload}))
    resp = svc._handle_dump_shademap(fake_hass, _Call({}))
    bins = resp["entries"]["e1"]["channels"]["M1"]["bins"]
    assert bins and bins[0]["tau"] == pytest.approx(0.3)


# --------------------------------------------------------------------------
# suggest_shade_groups handler.
# --------------------------------------------------------------------------


def _shade_site(names, *, shade_groups=None):
    from balcony_solar_forecast.core.types import PlaneConfig, SiteConfig

    shade_groups = shade_groups or {}
    planes = tuple(
        PlaneConfig(
            name=n, azimuth_deg=115.0, tilt_deg=70.0, wp=370.0,
            shade_group=shade_groups.get(n),
        )
        for n in names
    )
    return SiteConfig(latitude=48.5, longitude=12.2, planes=planes, groups=())


class _ShadeCoordinator:
    """Fake coordinator exposing a site + a live shademap state."""

    def __init__(self, site, state):
        self._site = site
        self._state = state

    def get_shademap_state(self):
        return self._state


def _shade_state(channels):
    """{channel: {bin_key: (tau, n)}} -> ShademapState."""
    from balcony_solar_forecast.core.types import ShademapBin, ShademapState

    return ShademapState(channels={
        ch: {k: ShademapBin(tau=t, n=n) for k, (t, n) in bins.items()}
        for ch, bins in channels.items()
    })


def _uniform(tau, *, n=10, count=30):
    return {f"{i}:0:0": (tau, n) for i in range(count)}


def test_suggest_shade_groups_response_shape_and_defaults():
    from balcony_solar_forecast.const import (
        SHADE_SIM_MAX_MEAN_DIFF,
        SHADE_SIM_MIN_COMMON_BINS,
    )

    # A == B over 30 bins (share shade); C deviates by 0.4 -> different.
    state = _shade_state({
        "A": _uniform(0.3), "B": _uniform(0.3), "C": _uniform(0.7),
    })
    coord = _ShadeCoordinator(_shade_site(["A", "B", "C"]), state)
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_suggest_shade_groups(hass, _Call({}))
    result = resp["result"]
    # thresholds echo the const defaults when the fields are omitted.
    assert result["thresholds"] == {
        "max_diff": SHADE_SIM_MAX_MEAN_DIFF,
        "min_common_bins": SHADE_SIM_MIN_COMMON_BINS,
    }
    # current_groups reflects each plane's shade_channel (its own name here).
    assert result["current_groups"] == {"A": "A", "B": "B", "C": "C"}
    # The suggestion groups A with B and leaves C out.
    plane_sets = sorted(tuple(g["planes"]) for g in result["groups"])
    assert plane_sets == [("A", "B"), ("C",)]
    ab = next(g for g in result["groups"] if g["planes"] == ["A", "B"])
    assert ab["suggested_group"] == "A"
    # pairs carry the full similarity record.
    assert {"a", "b", "common_bins", "mean_abs_diff", "max_abs_diff", "verdict"} <= set(
        result["pairs"][0]
    )


def test_suggest_shade_groups_custom_thresholds_honoured():
    # A vs B differ by 0.1 over only 4 bins: below the default bar on both axes,
    # but a loosened max_diff + lowered min_common_bins should merge them.
    state = _shade_state({
        "A": _uniform(0.3, count=4), "B": _uniform(0.4, count=4),
    })
    coord = _ShadeCoordinator(_shade_site(["A", "B"]), state)
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_suggest_shade_groups(
        hass, _Call({"max_diff": 0.15, "min_common_bins": 4})
    )
    result = resp["result"]
    assert result["thresholds"] == {"max_diff": 0.15, "min_common_bins": 4}
    assert sorted(tuple(g["planes"]) for g in result["groups"]) == [("A", "B")]
    # Under the DEFAULT thresholds the same state does NOT group (diff 0.1 > 0.06
    # AND 4 bins < 30) — proving the custom values actually drove the merge.
    resp_default = svc._handle_suggest_shade_groups(hass, _Call({}))
    assert sorted(
        tuple(g["planes"]) for g in resp_default["result"]["groups"]
    ) == [("A",), ("B",)]


def test_suggest_shade_groups_current_groups_uses_shade_channel():
    state = _shade_state({})  # empty is fine; only current_groups is asserted
    site = _shade_site(["M1", "M2"], shade_groups={"M1": "south"})
    coord = _ShadeCoordinator(site, state)
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_suggest_shade_groups(hass, _Call({}))
    assert resp["result"]["current_groups"] == {"M1": "south", "M2": "M2"}


def test_suggest_shade_groups_no_planes_raises():
    from balcony_solar_forecast.core.types import ShademapState

    coord = _ShadeCoordinator(_shade_site([]), ShademapState())
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        svc._handle_suggest_shade_groups(hass, _Call({}))


def test_suggest_shade_groups_unsupported_coordinator_raises():
    class _Bare:
        _site = None

    hass = _FakeHass({"e1": _Bare()})
    with pytest.raises(ServiceValidationError):
        svc._handle_suggest_shade_groups(hass, _Call({}))


# --------------------------------------------------------------------------
# get_shade_profile handler (SPEC §17): read-only module/date profile for the
# card's comparison-date overlay. Defaults module/date to the coordinator's
# current selection; NEVER mutates that selection.
# --------------------------------------------------------------------------


class _ShadeProfileCoordinator:
    """Fake coordinator exposing the shade-profile diagram read surface."""

    def __init__(self, *, names, module, day, profile=None):
        self._names = list(names)
        # Stored privately so the test can prove the handler never writes them.
        self._module = module
        self._day = day
        self._profile = profile
        self.calls: list[tuple[str, date]] = []

    @property
    def shade_profile_module(self):
        return self._module

    @property
    def shade_profile_date(self):
        return self._day

    def shade_profile_plane_names(self):
        return list(self._names)

    def build_shade_profile_for(self, module, day):
        self.calls.append((module, day))
        if self._profile is not None:
            return self._profile
        return {
            "module": module,
            "date": day.isoformat(),
            "sample_count": 2,
            "sample_n": [0, 5],
            "transmittance": [1.0, 0.6],
        }


def test_get_shade_profile_defaults_to_current_selection():
    coord = _ShadeProfileCoordinator(
        names=["M1", "M2"], module="M2", day=date(2026, 6, 21)
    )
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_shade_profile(hass, _Call({}))
    # Built for the coordinator's CURRENT module + date (nothing supplied).
    assert coord.calls == [("M2", date(2026, 6, 21))]
    result = resp["result"]
    assert result["module"] == "M2"
    assert result["date"] == "2026-06-21"
    # The response carries the per-sample evidence array (confidence viz).
    assert result["sample_n"] == [0, 5]
    # Read-only: the live selection is untouched.
    assert coord.shade_profile_module == "M2"
    assert coord.shade_profile_date == date(2026, 6, 21)


def test_get_shade_profile_explicit_module_and_date():
    coord = _ShadeProfileCoordinator(
        names=["M1", "M2"], module="M2", day=date(2026, 6, 21)
    )
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_shade_profile(
        hass, _Call({"module": "M1", "date": "2026-12-21"})
    )
    assert coord.calls == [("M1", date(2026, 12, 21))]
    assert resp["result"]["module"] == "M1"
    # Explicit query still does not mutate the coordinator's selection.
    assert coord.shade_profile_module == "M2"
    assert coord.shade_profile_date == date(2026, 6, 21)


def test_get_shade_profile_bad_date_raises_and_builds_nothing():
    coord = _ShadeProfileCoordinator(
        names=["M1"], module="M1", day=date(2026, 6, 21)
    )
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        svc._handle_get_shade_profile(hass, _Call({"date": "31.12.2026"}))
    assert coord.calls == []


def test_get_shade_profile_bad_module_lists_valid_names():
    coord = _ShadeProfileCoordinator(
        names=["M1", "M2"], module="M1", day=date(2026, 6, 21)
    )
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError) as excinfo:
        svc._handle_get_shade_profile(hass, _Call({"module": "M9"}))
    msg = str(excinfo.value)
    assert "M1" in msg and "M2" in msg
    assert coord.calls == []


def test_get_shade_profile_unsupported_coordinator_raises():
    class _Bare:
        pass

    hass = _FakeHass({"e1": _Bare()})
    with pytest.raises(ServiceValidationError):
        svc._handle_get_shade_profile(hass, _Call({}))


# --------------------------------------------------------------------------
# get_issued_forecast handler (SPEC §18.4): read-only ISSUED day-ahead curve
# from the store's 90-day ring for the power-history card's past-day line.
# Found → curves sliced to the local day (same helper the nightly scorer uses);
# missing → available:false (NOT an error); bad date → ServiceValidationError.
# BOTH branches report oldest_available (first ascending ring key, else None).
# --------------------------------------------------------------------------


class _IssuedStore:
    """Minimal store stand-in exposing the issued ring's read accessors."""

    def __init__(self, ring):
        self._ring = dict(ring)  # {iso_date: snapshot dict}

    def get_issued(self, iso_date):
        return self._ring.get(iso_date)

    def issued_dates(self):
        # Ascending, exactly like ForecastStore.issued_dates() (sorted(...)).
        return sorted(self._ring)


class _IssuedCoordinator:
    """Fake coordinator carrying just the ``_store`` the handler reads."""

    def __init__(self, ring, *, eta=0.9):
        self._store = _IssuedStore(ring)
        self._eta = eta

    def _effective_inverter_eta(self):
        # Stand-in for the coordinator's CURRENT learned/default eta, used only as
        # the fallback for a legacy snapshot that stored no eta of its own.
        return self._eta


def _issued_snapshot():
    """A v2 IssuedSnapshot spanning two local days (curves need re-slicing)."""
    from balcony_solar_forecast.core.types import IssuedSnapshot

    return IssuedSnapshot(
        issued_at="2026-06-21T01:30:00+00:00",
        status="fresh",
        # Hours across 2026-06-20 and 2026-06-21 (UTC keys); the handler must
        # keep only the requested local day's hours.
        corrected_hourly_wh={
            "2026-06-20T10:00:00+00:00": 111.1111,
            "2026-06-21T09:00:00+00:00": 222.2222,
            "2026-06-21T10:00:00+00:00": 333.33339,
        },
        raw_hourly_wh={
            "2026-06-20T10:00:00+00:00": 100.0,
            "2026-06-21T09:00:00+00:00": 200.0,
            "2026-06-21T10:00:00+00:00": 300.0,
        },
    )


def test_get_issued_forecast_found_slices_to_local_day():
    from balcony_solar_forecast._glue_util import (
        _filter_hourly_to_local_day,
        _round3,
    )

    snap = _issued_snapshot()
    iso = "2026-06-21"
    coord = _IssuedCoordinator({iso: snap.to_dict()})
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_issued_forecast(hass, _Call({"date": iso}))
    result = resp["result"]
    assert result["available"] is True
    assert result["date"] == iso
    assert result["issued_at"] == snap.issued_at
    # The AVAILABLE branch also reports the ring's oldest archived date.
    assert result["oldest_available"] == iso
    # hourly_wh == corrected curve sliced to the local day by the SAME helper the
    # drift monitor uses, then rounded like the store (round to 3).
    expected = {
        k: _round3(v)
        for k, v in _filter_hourly_to_local_day(
            snap.corrected_hourly_wh, iso
        ).items()
    }
    assert result["hourly_wh"] == expected
    # The 2026-06-20 hour is dropped; only the requested day survives.
    assert set(result["hourly_wh"]) == {
        "2026-06-21T09:00:00+00:00",
        "2026-06-21T10:00:00+00:00",
    }
    expected_raw = {
        k: _round3(v)
        for k, v in _filter_hourly_to_local_day(snap.raw_hourly_wh, iso).items()
    }
    assert result["raw_hourly_wh"] == expected_raw
    # This legacy snapshot stored no eta, so the AC curve uses the coordinator's
    # CURRENT eta and flags the substitution (IRC-5/SCT-4).
    assert result["eta_source"] == "current"
    assert result["eta"] == 0.9
    assert result["hourly_wh_ac"] == {
        k: _round3(v * 0.9) for k, v in expected.items()
    }
    # applied_factor = corrected / raw per hour (the served correction).
    assert result["applied_factor_by_hour"] == {
        "2026-06-21T09:00:00+00:00": round(222.2222 / 200.0, 4),
        "2026-06-21T10:00:00+00:00": round(333.33339 / 300.0, 4),
    }


def test_get_issued_forecast_rounds_like_the_store():
    snap = _issued_snapshot()
    iso = "2026-06-21"
    coord = _IssuedCoordinator({iso: snap.to_dict()})
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_issued_forecast(hass, _Call({"date": iso}))
    # 333.33339 → rounded to 3 decimals.
    assert resp["result"]["hourly_wh"]["2026-06-21T10:00:00+00:00"] == 333.333


def test_get_issued_forecast_missing_day_is_available_false():
    coord = _IssuedCoordinator({})  # empty ring
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_issued_forecast(
        hass, _Call({"date": "2026-06-21"})
    )
    # Empty ring → oldest_available is None (nothing archived yet).
    assert resp == {
        "result": {
            "date": "2026-06-21",
            "available": False,
            "oldest_available": None,
        }
    }


def test_get_issued_forecast_missing_day_reports_oldest_available():
    # A miss on a NON-empty ring names the ring's oldest (first ascending) day,
    # so the card can render "archive since <date>" next to the missing note.
    snap = _issued_snapshot()
    coord = _IssuedCoordinator(
        {"2026-06-25": snap.to_dict(), "2026-06-20": snap.to_dict()}
    )
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_issued_forecast(
        hass, _Call({"date": "2026-06-18"})
    )
    result = resp["result"]
    assert result["available"] is False
    assert result["oldest_available"] == "2026-06-20"


def test_get_issued_forecast_bad_date_raises():
    coord = _IssuedCoordinator({})
    hass = _FakeHass({"e1": coord})
    with pytest.raises(ServiceValidationError):
        svc._handle_get_issued_forecast(hass, _Call({"date": "31.12.2026"}))


def test_get_issued_forecast_corrected_falls_back_to_raw():
    from balcony_solar_forecast.core.types import IssuedSnapshot

    iso = "2026-06-21"
    snap = IssuedSnapshot(
        issued_at="2026-06-21T01:30:00+00:00",
        status="fresh",
        corrected_hourly_wh={},  # slow layer inactive → no corrected curve
        raw_hourly_wh={"2026-06-21T10:00:00+00:00": 300.0},
    )
    coord = _IssuedCoordinator({iso: snap.to_dict()})
    hass = _FakeHass({"e1": coord})
    resp = svc._handle_get_issued_forecast(hass, _Call({"date": iso}))
    # hourly_wh falls back to the raw curve (exactly the nightly scorer's rule).
    assert resp["result"]["hourly_wh"] == {"2026-06-21T10:00:00+00:00": 300.0}
    assert resp["result"]["oldest_available"] == iso


def test_get_issued_forecast_uses_snapshot_eta_and_metadata():
    """A snapshot carrying its own eta + cloud classes serves them AS ISSUED."""
    from balcony_solar_forecast.core.types import IssuedSnapshot

    iso = "2026-06-21"
    snap = IssuedSnapshot(
        issued_at="2026-06-21T01:30:00+00:00",
        status="fresh",
        corrected_hourly_wh={"2026-06-21T10:00:00+00:00": 300.0},
        raw_hourly_wh={"2026-06-21T10:00:00+00:00": 250.0},
        cloud_class_by_hour={"2026-06-21T10:00:00+00:00": "clear"},
        eta=0.95,
    )
    # Coordinator's CURRENT eta differs (0.9); the snapshot's frozen eta must win.
    coord = _IssuedCoordinator({iso: snap.to_dict()}, eta=0.9)
    hass = _FakeHass({"e1": coord})
    result = svc._handle_get_issued_forecast(hass, _Call({"date": iso}))["result"]
    assert result["eta"] == 0.95
    assert result["eta_source"] == "snapshot"
    assert result["hourly_wh_ac"] == {"2026-06-21T10:00:00+00:00": round(300.0 * 0.95, 3)}
    assert result["cloud_class_by_hour"] == {"2026-06-21T10:00:00+00:00": "clear"}
    assert result["applied_factor_by_hour"] == {
        "2026-06-21T10:00:00+00:00": round(300.0 / 250.0, 4)
    }


def test_get_issued_forecast_applied_factor_omits_zero_raw_hours():
    """An hour whose raw physics is ~0 has an undefined ratio → omitted."""
    from balcony_solar_forecast.core.types import IssuedSnapshot

    iso = "2026-06-21"
    snap = IssuedSnapshot(
        issued_at="2026-06-21T01:30:00+00:00",
        status="fresh",
        corrected_hourly_wh={
            "2026-06-21T05:00:00+00:00": 12.0,
            "2026-06-21T10:00:00+00:00": 300.0,
        },
        raw_hourly_wh={
            "2026-06-21T05:00:00+00:00": 0.0,
            "2026-06-21T10:00:00+00:00": 250.0,
        },
        eta=0.95,
    )
    coord = _IssuedCoordinator({iso: snap.to_dict()})
    hass = _FakeHass({"e1": coord})
    result = svc._handle_get_issued_forecast(hass, _Call({"date": iso}))["result"]
    assert result["applied_factor_by_hour"] == {
        "2026-06-21T10:00:00+00:00": round(300.0 / 250.0, 4)
    }


def test_get_issued_forecast_unsupported_coordinator_raises():
    class _Bare:
        pass

    hass = _FakeHass({"e1": _Bare()})
    with pytest.raises(ServiceValidationError):
        svc._handle_get_issued_forecast(hass, _Call({"date": "2026-06-21"}))


def test_issued_history_is_opt_in_and_does_not_need_plane_curves():
    iso = "2026-06-21"
    point = {"issued_at": iso + "T11:00:00+00:00", "power_now_w": 320, "power_now_w_ac": 300,
             "energy_today_kwh": 2.0, "energy_today_kwh_ac": 1.8, "intraday_scalar": 1.1}
    raw = {**_issued_snapshot().to_dict(), "issue_time_zone": "UTC", "issued_at": iso + "T01:00:00+00:00",
           "archived_at": iso + "T01:30:00+00:00",
           "intraday_history": {"time_zone": "UTC", "points": [{**point, "private": "excluded"}]}}
    coord = _IssuedCoordinator({iso: raw})
    hass = coord.hass = _FakeHass({"e1": coord})
    hass.config.time_zone = "UTC"

    def result(**options):
        request = svc.GET_ISSUED_FORECAST_SCHEMA({"date": iso, **options})
        return svc._handle_get_issued_forecast(hass, _Call(request))["result"]
    assert "intraday_history" not in result()
    assert result(include_history=True)["intraday_history"] == [point]
    assert "per_plane" not in result(include_history=True)


async def test_bootstrap_rolls_back_per_learner_origins_and_preserved_forecast_state():
    coord, store = _real_coordinator()
    hass = _FakeHass({"e1": coord})
    original = _valid_bootstrap(coord._site_signature())
    original["training_provenance"] = {
        "shademap": {"2026-07-01": ["as_issued"]},
        "bias": {"2026-07-01": ["as_issued"]},
        "quantile": {"2026-07-01": ["as_issued"]},
    }
    original["quantile_state"] = {
        "bins": {"clear|midday": [["2026-07-01", 0.9]]},
    }
    first = await svc._handle_import_bootstrap(hass, _Call({"payload": original}))
    assert set(first["result"]["replaced_learners"]) == {"shademap", "bias", "quantile"}
    baseline = first["result"]["bootstrap_provenance"]
    assert baseline["quantile"] == {"status": "verified", "days": {"2026-07-01": ["as_issued"]}}

    shade_only = _valid_bootstrap(coord._site_signature())
    shade_only["training_provenance"] = {
        "shademap": {"2026-07-02": ["analysis_fallback"]},
        "bias": {},
        "quantile": {},
    }
    shade_only["weather_provenance"] = {"weather_source": "analysis_fallback"}
    shade_only["shademap_state"]["channels"]["M1"]["10:15:1"]["tau"] = 0.5
    shade_only["bias_state"]["cells"] = {}
    shade_only["quantile_state"] = {"bins": {}}
    response = await svc._handle_import_bootstrap(hass, _Call({"payload": shade_only}))
    assert response["result"]["replaced_learners"] == ["shademap"]
    assert store.get_quantile_state().bins == original["quantile_state"]["bins"]
    assert store.get_bias_state().cells["clear|midday"].theta == 0.9
    assert response["result"]["bootstrap_provenance"] == {
        **baseline, "shademap": {"status": "geometry", "days": {"2026-07-02": ["analysis_fallback"]}},
    }

    from custom_components.balcony_solar_forecast.store import validate_state

    persisted = validate_state(store._data)
    assert persisted["bootstrap_provenance"] == response["result"]["bootstrap_provenance"]
    store._data = persisted
    await svc._handle_rollback_learners(hass, _Call({}))
    assert coord.bootstrap_provenance() == baseline
    assert store.get_shademap_state().channels["M1"]["10:15:1"].tau == 0.3


async def test_bootstrap_legacy_override_cannot_turn_known_analysis_into_forecast_training():
    coord, store = _real_coordinator()
    hass = _FakeHass({"e1": coord})
    payload = _valid_bootstrap(coord._site_signature())
    payload["weather_provenance"] = {"weather_source": "analysis_fallback"}
    payload["quantile_state"] = {"bins": {"clear|midday": [["2026-07-01", 1.08]]}}
    call = _Call({"payload": payload, "allow_unverified_training": True})
    await svc._handle_import_bootstrap(hass, call)
    assert not store.get_bias_state().cells and not store.get_quantile_state().bins

    payload["weather_provenance"] = {"weather_source": "unknown"}
    await svc._handle_import_bootstrap(hass, call)
    assert store.get_bias_state().cells["clear|midday"].n == 5
    assert store.get_quantile_state().bins == payload["quantile_state"]["bins"]
    assert coord.bootstrap_provenance()["bias"] == {"status": "unverified", "days": {}}

    payload["site_signature"] = "deadbeefdeadbeef"
    with pytest.raises(ServiceValidationError, match="signature"):
        await svc._handle_import_bootstrap(hass, call)
    assert len(store.get_snapshots()) == 2


@pytest.mark.parametrize("entry_id", [None, "e1"])
async def test_import_file_stays_bound_to_original_instance_during_reload(tmp_path, entry_id):
    original = _FakeCoordinator()
    replacement = _FakeCoordinator()
    hass = _FakeHass({"e1": original})

    async def read_then_reload(func, path):
        contents = func(path)
        # Exercise replacement under the same ID as well as a changed sole site.
        hass.data[DOMAIN] = {entry_id or "e2": replacement}
        return contents

    hass.async_add_executor_job = read_then_reload
    path = tmp_path / "bootstrap.json"
    path.write_text('{"schema_version": 1}', encoding="utf-8")
    fields = {"path": str(path), **({"entry_id": entry_id} if entry_id else {})}
    with pytest.raises(ServiceValidationError, match="reload|unload|changed"):
        await svc._handle_import_bootstrap(hass, _Call(fields))
    assert original.imported is None
    assert replacement.imported is None


async def test_import_bootstrap_preview_matches_apply_and_preserves_omitted_quantiles():
    from copy import deepcopy

    coord, store = _real_coordinator()
    hass = _FakeHass({"e1": coord})
    existing = _valid_bootstrap(coord._site_signature())
    existing["quantile_state"] = {"bins": {"clear|midday": [["2026-07-01", 0.9]]}}
    await svc._handle_import_bootstrap(
        hass, _Call({"payload": existing, "allow_unverified_training": True}),
    )
    before = deepcopy(store._data)
    refreshes = []

    async def refresh():
        refreshes.append(True)

    coord.async_request_refresh = refresh
    payload = _valid_bootstrap(coord._site_signature())
    payload["training_provenance"] = {
        "shademap": {"2026-07-02": ["as_issued"], "2026-07-03": ["as_issued"]},
        "bias": {"2026-07-03": ["as_issued"]},
        "quantile": {},
    }
    payload["shademap_state"]["channels"]["M1"].update({
        "20:15:1": {"tau": 0.7, "n": 2},
    })
    preview = (await svc._handle_import_bootstrap(
        hass, _Call({"payload": payload, "dry_run": True}),
    ))["result"]
    assert store._data == before
    assert not refreshes
    assert preview["dry_run"] is True and preview["applied"] is False
    assert preview["target"]["entry_id"] == "e1"
    assert preview["date_range"] == {"start": "2026-07-02", "end": "2026-07-03"}
    assert {
        learner: section["action"] for learner, section in preview["sections"].items()
    } == {"bias": "replace", "shademap": "replace", "quantile": "preserve"}
    assert preview["sections"]["shademap"]["before"]["bins"] == 1
    assert preview["sections"]["shademap"]["after"]["bins"] == 2
    assert preview["sections"]["quantile"]["after"] == {"bins": 1, "samples": 1}

    for dry_run in (False, True):
        damaged = {**payload, "quantile_state": {"bins": {"clear|midday": ["bad"]}}}
        with pytest.raises(ServiceValidationError, match="finite number"):
            await svc._handle_import_bootstrap(
                hass, _Call({"payload": damaged, "dry_run": dry_run}),
            )
    assert store._data == before
    applied = (await svc._handle_import_bootstrap(hass, _Call({"payload": payload})))["result"]
    assert applied == {**preview, "dry_run": False, "applied": True}
    assert refreshes == [True]
    assert len(store.get_snapshots()) == 2
    await svc._handle_rollback_learners(hass, _Call({}))
    assert list(store.get_shademap_state().channels["M1"]) == ["10:15:1"]
    assert store.get_quantile_state().bins == existing["quantile_state"]["bins"]


@pytest.mark.parametrize("kind", ["oversized_count", "invalid_unicode"])
@pytest.mark.parametrize("preview", [True, False])
async def test_bootstrap_refuses_unpersistable_learners_before_snapshot(kind, preview):
    from copy import deepcopy

    coord, store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())
    if kind == "oversized_count":
        payload["bias_state"]["cells"]["clear|midday"]["n"] = 10**100
    else:
        channels = payload["shademap_state"]["channels"]
        channels["M1\ud800"] = channels.pop("M1")
    before = deepcopy(store._data)
    with pytest.raises(ValueError, match="persist|serializ"):
        await coord.async_import_bootstrap(payload, allow_unverified_training=True, dry_run=preview)
    assert store._data == before


async def test_failed_import_checkpoint_restores_learners_and_rollback_ring(monkeypatch):
    from copy import deepcopy

    coord, store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())
    await coord.async_import_bootstrap(payload, allow_unverified_training=True)
    before = deepcopy(store._data)
    payload["bias_state"]["cells"]["clear|midday"]["theta"] = 1.27

    async def disk_full(data):
        raise OSError("disk full")

    monkeypatch.setattr(store._store, "async_save", disk_full)
    monkeypatch.setattr(store._store, "async_delay_save", lambda *args: None)
    with pytest.raises(OSError):
        await coord.async_import_bootstrap(payload, allow_unverified_training=True)
    assert store._data == before
    assert coord._bias_state == store.get_bias_state()
    assert coord._shademap_state == store.get_shademap_state()


async def test_import_must_not_report_success_for_deferred_shutdown_write(monkeypatch):
    from homeassistant.exceptions import HomeAssistantError

    coord, store = _real_coordinator()
    payload = _valid_bootstrap(coord._site_signature())

    async def deferred(*, updates=None):
        return False

    monkeypatch.setattr(store, "async_flush", deferred)
    with pytest.raises(HomeAssistantError, match="checkpoint"):
        await coord.async_import_bootstrap(payload, allow_unverified_training=True)
    assert not store.get_snapshots()
    assert not coord._bias_state.cells
