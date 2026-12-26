"""Coordinator glue tests for the ensemble-weather bands (v0.16, SPEC §11.3).

Import is via ``custom_components.balcony_solar_forecast`` (the real HA-importing
package), so Home Assistant is required; skipped on the plain-core path. The
coordinator is built via ``__new__`` with only the attributes the ensemble glue
touches (mirrors tests/test_coordinator_learning.py). Covers:

  * OFF (or factors-None) => band_by_slot is bit-identical to the learned-only
    build, band_source "learned";
  * cold-start win: an empty ring + ensemble factors yields the ensemble band on
    covered hours (all four 15-min slots of an hour share it), learned neutral
    elsewhere, band_source "ensemble";
  * envelope: bands widen ONLY where the ensemble is wider; a slot beyond the
    ensemble horizon keeps the learned band; band_source "envelope";
  * fetch-failure resilience (exception => no ensemble state, no raise);
  * staleness scheduling (no refetch within the interval; refetch when stale);
  * _det_ghi_by_hour aggregation + full fetch->parse->factor pipeline.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("homeassistant")

from custom_components.balcony_solar_forecast import (
    coordinator as coord_mod,  # noqa: E402
)
from custom_components.balcony_solar_forecast.const import (  # noqa: E402
    BAND_SOURCE_ENSEMBLE,
    BAND_SOURCE_ENVELOPE,
    BAND_SOURCE_LEARNED,
    ENSEMBLE_FETCH_INTERVAL_S,
    INTRADAY_NEUTRAL,
)
from custom_components.balcony_solar_forecast.coordinator import (  # noqa: E402
    BalconySolarCoordinator,
)
from custom_components.balcony_solar_forecast.core.types import (  # noqa: E402
    BiasState,
    DriftState,
    InverterGroup,
    LearnerConfig,
    PlaneConfig,
    QuantileBands,
    QuantileState,
    ShademapState,
    SiteConfig,
    WeatherSeries,
    WeatherSlot,
)
from custom_components.balcony_solar_forecast.fetcher import FetchError  # noqa: E402


class _FakeConfig:
    time_zone = "UTC"


from tests.helpers.coordinator import (  # noqa: E402
    _make_coordinator as _make_live_coordinator,
)


class _FakeHass:
    def __init__(self) -> None:
        self.config = _FakeConfig()


class _Entry:
    entry_id = "e1"
    data: dict = {}
    options: dict = {}


class _FakeFetcher:
    def __init__(self, payload=None, exc=None) -> None:
        self.payload = payload
        self.exc = exc
        self.calls = 0

    async def async_fetch_ensemble_raw(self, lat, lon):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.payload


def _site() -> SiteConfig:
    return SiteConfig(
        latitude=48.5,
        longitude=12.2,
        planes=(
            PlaneConfig(name="M1", azimuth_deg=115.0, tilt_deg=70.0, wp=370.0),
        ),
        groups=(),
    )


def _make_coordinator(
    *, ensemble_enabled=True, quantile_bins=None, fetcher=None
) -> BalconySolarCoordinator:
    c = BalconySolarCoordinator.__new__(BalconySolarCoordinator)
    c.hass = _FakeHass()
    c._site = _site()
    c.entry = _Entry()
    c._learner_config = LearnerConfig(
        fast_enabled=False, slow_enabled=False, day_ahead_enabled=False
    )
    c._bias_state = BiasState()
    c._shademap_state = ShademapState()
    c._drift_state = DriftState()
    c._intraday_scalar = INTRADAY_NEUTRAL
    c._quantiles_enabled = True
    c._quantile_state = QuantileState(bins=quantile_bins or {})
    # Ensemble state (normally set in __init__).
    c._ensemble_enabled = ensemble_enabled
    c._ensemble_raw = None
    c._ensemble_fetched_at = None
    c._ensemble_cache = None
    c._ensemble_factors = None
    c._fetcher = fetcher
    return c


def _slot(start: datetime, ghi: float = 500.0) -> WeatherSlot:
    return WeatherSlot(start=start, ghi=ghi, dni=0.0, dhi=0.0, temp_c=15.0)


def _weather(starts, ghi=500.0) -> WeatherSeries:
    return WeatherSeries(slots=tuple(_slot(s, ghi) for s in starts))


def _hourkey(dt: datetime) -> str:
    return dt.replace(minute=0, second=0, microsecond=0).isoformat()


def _ens_raw(stamp: str, base: float, members: list[float]) -> dict:
    hourly = {"time": [stamp], "shortwave_radiation": [base]}
    for i, v in enumerate(members, start=1):
        hourly[f"shortwave_radiation_member{i:02d}"] = [v]
    return {"hourly": hourly}


_NOW = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# OFF path is bit-identical to the learned-only build
# ---------------------------------------------------------------------------


def test_off_path_bit_identical_to_learned(monkeypatch):
    """Feature flag OFF (and factors-None) => band_by_slot equals learned-only."""
    learned = QuantileBands(p10=0.85, p50=1.0, p90=1.15, n=40)
    monkeypatch.setattr(
        coord_mod.quantiles_mod, "bands_for_bin",
        lambda *a, **k: learned,
    )
    starts = [_NOW + timedelta(minutes=15 * i) for i in range(4)]
    weather = _weather(starts)

    # OFF, but with factors present that WOULD have widened had the flag been on.
    off = _make_coordinator(ensemble_enabled=False, quantile_bins={"x": [["", 1.0]]})
    off._ensemble_factors = {_hourkey(_NOW): (0.5, 1.5)}
    hooks_off = off._build_learner_hooks(weather, _NOW).hooks

    # ON but no factors available => same code path, must match OFF exactly.
    none = _make_coordinator(ensemble_enabled=True, quantile_bins={"x": [["", 1.0]]})
    none._ensemble_factors = None
    hooks_none = none._build_learner_hooks(weather, _NOW).hooks

    assert hooks_off.band_by_slot == hooks_none.band_by_slot
    # And every slot carries the pure learned band (the ensemble was ignored).
    for start in starts:
        assert hooks_off.band_by_slot[start] == learned


# ---------------------------------------------------------------------------
# Cold-start win: empty ring + ensemble => ensemble band on covered hours
# ---------------------------------------------------------------------------


async def test_cold_start_ensemble_win_and_15min_mapping():
    c = _make_coordinator(ensemble_enabled=True, quantile_bins={})  # empty ring
    # Four 15-min slots share hour 12:00 (covered); two share hour 13:00 (not).
    covered = [_NOW + timedelta(minutes=15 * i) for i in range(4)]
    uncovered = [
        _NOW + timedelta(hours=1),
        _NOW + timedelta(hours=1, minutes=15),
    ]
    weather = _weather(covered + uncovered)
    c._ensemble_factors = {_hourkey(_NOW): (0.8, 1.3)}

    hooks = c._build_learner_hooks(weather, _NOW).hooks
    band = hooks.band_by_slot

    # All four covered slots share the SAME cold-start ensemble band.
    for start in covered:
        assert (band[start].p10, band[start].p50, band[start].p90) == (0.8, 1.0, 1.3)
    # Uncovered slots stay on the neutral learned band -> omitted from the dict.
    for start in uncovered:
        assert start not in band
    # Learned collapsed everywhere today, ensemble supplied the spread.
    data = await _publish_bands(weather, c._ensemble_factors)
    assert data["band_source"] == BAND_SOURCE_ENSEMBLE
    # Per-day provenance (SCT-4): 4 covered slots -> ensemble, 2 uncovered ->
    # neutral (no band), all on _NOW's local day.
    day = _NOW.date().isoformat()
    assert data["band_source_by_day"][day] == {
        "bin": 0, "envelope": 0, "ensemble": 4, "neutral": 2,
    }


# ---------------------------------------------------------------------------
# Envelope: widen only where the ensemble is wider
# ---------------------------------------------------------------------------


async def test_envelope_widens_only_where_wider(monkeypatch):
    learned = QuantileBands(p10=0.9, p50=1.0, p90=1.1, n=40)
    monkeypatch.setattr(
        coord_mod.quantiles_mod, "bands_for_bin",
        lambda *a, **k: learned,
    )
    c = _make_coordinator(ensemble_enabled=True, quantile_bins={"x": [["", 1.0]]})
    wide = _NOW                       # ensemble wider -> widens
    narrow = _NOW + timedelta(hours=1)  # ensemble tighter -> learned kept
    absent = _NOW + timedelta(hours=2)  # beyond ensemble horizon -> learned kept
    weather = _weather([wide, narrow, absent])
    c._ensemble_factors = {
        _hourkey(wide): (0.7, 1.3),
        _hourkey(narrow): (0.95, 1.05),
    }

    band = c._build_learner_hooks(weather, _NOW).hooks.band_by_slot

    assert (band[wide].p10, band[wide].p50, band[wide].p90) == (0.7, 1.0, 1.3)
    assert (band[narrow].p10, band[narrow].p90) == (0.9, 1.1)  # never narrows
    assert (band[absent].p10, band[absent].p90) == (0.9, 1.1)  # learned unchanged
    data = await _publish_bands(weather, c._ensemble_factors, train=True)
    assert data["band_source"] == BAND_SOURCE_ENVELOPE
    # Per-day provenance (SCT-4): one ensemble-covered slot widened (envelope).
    # The narrower and beyond-horizon slots kept the trained-bin spread (bin).
    day = _NOW.date().isoformat()
    assert data["band_source_by_day"][day] == {
        "bin": 2, "envelope": 1, "ensemble": 0, "neutral": 0,
    }


# ---------------------------------------------------------------------------
# Fetch-failure resilience
# ---------------------------------------------------------------------------


async def test_fetch_failure_leaves_no_ensemble_state():
    fetcher = _FakeFetcher(exc=FetchError("boom", retryable=True))
    c = _make_coordinator(ensemble_enabled=True, fetcher=fetcher)
    c._ensemble_factors = {"stale": (0.5, 1.5)}  # will be dropped
    weather = _weather([_NOW])

    # Must not raise; the ladder is untouched.
    await c._async_update_ensemble(_NOW, weather)

    assert fetcher.calls == 1
    assert c._ensemble_factors is None
    assert c._ensemble_fetched_at is None  # not advanced on failure
    assert c._ensemble_raw is None


# ---------------------------------------------------------------------------
# Staleness scheduling + full fetch->parse->factor pipeline
# ---------------------------------------------------------------------------


def test_due_for_ensemble_fetch_interval():
    c = _make_coordinator(ensemble_enabled=True)
    assert c._due_for_ensemble_fetch(_NOW) is True  # never fetched
    c._ensemble_fetched_at = _NOW - timedelta(seconds=ENSEMBLE_FETCH_INTERVAL_S - 60)
    assert c._due_for_ensemble_fetch(_NOW) is False  # within interval
    c._ensemble_fetched_at = _NOW - timedelta(seconds=ENSEMBLE_FETCH_INTERVAL_S + 60)
    assert c._due_for_ensemble_fetch(_NOW) is True  # stale


async def test_no_refetch_within_interval_but_recomputes_from_cache():
    fetcher = _FakeFetcher(payload=None)  # would be used only if a fetch fired
    c = _make_coordinator(ensemble_enabled=True, fetcher=fetcher)
    # A fresh (not-due) cached raw payload covering hour 12:00 (stamp 13:00).
    c._ensemble_raw = _ens_raw(
        "2026-07-01T13:00", 500.0, [400.0 + 20.0 * i for i in range(11)]
    )
    c._ensemble_fetched_at = _NOW  # not due
    weather = _weather([_NOW + timedelta(minutes=15 * i) for i in range(4)])

    await c._async_update_ensemble(_NOW, weather)

    assert fetcher.calls == 0  # NOT refetched within the interval
    # Factors recomputed from the cached payload for the covered hour.
    assert _hourkey(_NOW) in c._ensemble_factors
    f10, f90 = c._ensemble_factors[_hourkey(_NOW)]
    assert f10 <= 1.0 <= f90


async def test_stale_triggers_refetch_and_computes_factors():
    payload = _ens_raw(
        "2026-07-01T13:00", 500.0, [400.0 + 20.0 * i for i in range(11)]
    )
    fetcher = _FakeFetcher(payload=payload)
    c = _make_coordinator(ensemble_enabled=True, fetcher=fetcher)
    c._ensemble_fetched_at = None  # due
    weather = _weather([_NOW + timedelta(minutes=15 * i) for i in range(4)])

    await c._async_update_ensemble(_NOW, weather)

    assert fetcher.calls == 1
    assert c._ensemble_raw is payload
    assert c._ensemble_fetched_at == _NOW
    assert _hourkey(_NOW) in c._ensemble_factors


def test_det_ghi_by_hour_aggregates_slot_means():
    c = _make_coordinator(ensemble_enabled=True)
    # Mean of the complete hour, followed by a truncated hour.
    weather = WeatherSeries(
        slots=tuple(
            _slot(_NOW + timedelta(minutes=15 * i), ghi)
            for i, ghi in enumerate((400.0, 600.0, 500.0, 500.0, 300.0))
        )
    )
    assert c._det_ghi_by_hour(weather) == {_hourkey(_NOW): pytest.approx(500.0)}


def test_ensemble_state_summary_shape():
    c = _make_coordinator(ensemble_enabled=True)
    c._ensemble_cache = (object(), {"h1": [1.0] * 12, "h2": [1.0] * 12})
    c._ensemble_factors = {"h1": (0.9, 1.1)}
    c._ensemble_fetched_at = _NOW
    summary = c.ensemble_state_summary()
    assert summary["enabled"] is True
    assert summary["member_count"] == 12
    assert summary["hours_covered"] == 1
    assert summary["payload_age_seconds"] is not None


async def _publish_bands(weather, ensemble, *, train=False, limit_w=1000):
    coord = _make_live_coordinator()
    coord._ensemble_enabled = True
    coord._ensemble_factors = ensemble
    if train:
        coord._quantile_state = QuantileState(bins={"x": [["", 1.0]]})
    coord._site = replace(coord._site, groups=(
        InverterGroup("one", ("M1", "M2"), limit_w, 0.9),
    ))
    weather = WeatherSeries(tuple(replace(slot, dhi=slot.ghi) for slot in weather.slots))
    generation = await coord._compute(weather, _NOW)
    result = generation.result
    coord._generation = generation
    return coord._build_data(result, result.hourly_wh, _NOW, "fresh", timedelta(), generation=generation)


@pytest.mark.parametrize(("learned", "ensemble", "source", "category", "evidence", "limits"), [
    (QuantileBands(0.9, 1, 1.1, 40), (0.95, 1.05), BAND_SOURCE_LEARNED, "bin", "trained", (0.9, 1.1)),
    (QuantileBands(0.9, 1, 1.1, 40), (0.95, 1.2), BAND_SOURCE_ENVELOPE, "envelope", "mixed", (0.9, 1.2)),
    (QuantileBands(1, 1, 1, 40), (1, 1), BAND_SOURCE_LEARNED, "neutral", "trained", None),
    (QuantileBands(1, 1, 1, 40), (0.8, 1), BAND_SOURCE_ENSEMBLE, "ensemble", "mixed", (0.8, 1)),
])
async def test_ensemble_attribution_matches_changed_edges(
    monkeypatch, learned, ensemble, source, category, evidence, limits,
):
    monkeypatch.setattr(coord_mod.quantiles_mod, "bands_for_bin", lambda *a, **k: learned)
    coord = _make_coordinator(ensemble_enabled=True, quantile_bins={"x": [["", 1.0]]})
    coord._ensemble_factors = {_hourkey(_NOW): ensemble}

    hooks = coord._build_learner_hooks(_weather([_NOW]), _NOW).hooks

    data = await _publish_bands(_weather([_NOW]), coord._ensemble_factors, train=True)
    assert data["band_source"] == source
    counts = data["band_source_by_day"][_NOW.date().isoformat()]
    assert counts[category] == 1
    assert sum(counts.values()) == 1
    if limits is None:
        assert hooks.band_by_slot is None
    else:
        band = hooks.band_by_slot[_NOW]
        assert (band.p10, band.p90) == limits
        assert data["band_evidence_by_slot"][_NOW.isoformat()] == evidence


@pytest.mark.parametrize(("limit_w", "ghi"), [(1000, 0), (15, 800)])
async def test_ensemble_does_not_contribute_where_dc_band_is_unchanged(limit_w, ghi):
    weather = _weather([_NOW], ghi=ghi)
    control = await _publish_bands(weather, None, limit_w=limit_w)
    with_ensemble = await _publish_bands(weather, {_hourkey(_NOW): (1.0, 1.3)}, limit_w=limit_w)

    slot = _NOW.isoformat()
    assert with_ensemble["quantile_curves"]["p90"][slot] == control["wh_period"][slot]
    assert with_ensemble["band_source"] == BAND_SOURCE_LEARNED
    assert with_ensemble["band_evidence_by_slot"][slot] == "neutral"
    assert with_ensemble["band_source_by_day"][_NOW.date().isoformat()] == {
        "bin": 0, "envelope": 0, "ensemble": 0, "neutral": 1,
    }


@pytest.mark.parametrize("ac_limit", [100, 200])
async def test_ac_band_sensor_attributes_own_clipped_band(monkeypatch, ac_limit):
    from custom_components.balcony_solar_forecast import sensor as sensor_mod

    coord = _make_live_coordinator()
    coord._site = replace(coord._site, planes=(
        PlaneConfig(name="M1", azimuth_deg=180, tilt_deg=45, wp=150),
    ), groups=(InverterGroup("one", ("M1",), ac_limit, 0.8),))
    monkeypatch.setattr(coord_mod.solpos, "sun_position", lambda *args: (180.0, 45.0))
    monkeypatch.setattr(coord, "_trusted_inverter_eta", lambda: 0.98)
    monkeypatch.setattr(sensor_mod.dt_util, "now", lambda: _NOW)
    midnight = _NOW.replace(hour=0)
    starts = [midnight + timedelta(minutes=15 * i) for i in range(96)]
    weather = WeatherSeries(tuple(
        WeatherSlot(start, 550, 750, 50, 25) if start == _NOW else WeatherSlot(start, 0, 0, 0, 25)
        for start in starts
    ))
    coord._ensemble_enabled = True
    coord._ensemble_factors = {_hourkey(_NOW): (1.0, 1.1)}
    generation = await coord._compute(weather, _NOW)
    result = generation.result
    coord._generation = generation
    coord.data = coord._build_data(result, result.hourly_wh, _NOW, "fresh", timedelta(), generation=generation)
    coord.last_update_success = True
    band = sensor_mod.EnergyBandSensor.__new__(sensor_mod.EnergyBandSensor)
    band.coordinator = coord
    band._band = "p90"

    slot = _NOW.isoformat()
    assert coord.data["quantile_curves"]["p90"][slot] > coord.data["wh_period"][slot]
    assert coord.data["band_source"] == BAND_SOURCE_ENSEMBLE
    ac_high = coord.data["wh_period_ac_p90"][slot]
    ac_point = coord.data["wh_period_ac"][slot]
    changed = ac_limit == 200
    if changed:
        assert ac_high > ac_point
    else:
        assert ac_high == ac_point == 25.0
    assert band.native_value == round(ac_high / 1000, 3)
    assert band.extra_state_attributes["band_source"] == (
        BAND_SOURCE_ENSEMBLE if changed else BAND_SOURCE_LEARNED
    )
    assert band.extra_state_attributes["band_source_by_day"][_NOW.date().isoformat()] == {
        "bin": 0, "envelope": 0, "ensemble": int(changed), "neutral": 96 - int(changed),
    }
