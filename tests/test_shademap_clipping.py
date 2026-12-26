"""Clipped DC observations cannot identify optical beam transmittance."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.balcony_solar_forecast import const
from custom_components.balcony_solar_forecast.core import (
    bias,
    bootstrap_build,
    learning_inputs,
    measurement_quality,
    quantiles,
    shademap,
    solpos,
)
from custom_components.balcony_solar_forecast.core.types import (
    BiasState,
    InverterGroup,
    IssuedSnapshot,
    PlaneConfig,
    PlaneHourlyModeled,
    QuantileState,
    ShademapState,
    SiteConfig,
)
from scripts.validation import physical_learning_replay as replay
from tests.helpers.coordinator import _make_coordinator

_START = datetime(2026, 6, 21, 11, tzinfo=UTC)
_DAY = _START.date().isoformat()
_HOUR = _START.isoformat()
_NEXT_HOUR = (_START + timedelta(hours=1)).isoformat()


def _plane(name: str) -> PlaneConfig:
    return PlaneConfig(name, 180, 30, 750, actual_entity=f"sensor.{name.lower()}")


def _nightly_or_replay(site, snapshot, measured, trainer):
    if trainer == "nightly":
        coord = _make_coordinator()
        coord._site = site
        coord._store.hourly_actuals[_DAY] = measured
        coord._train_shademap(_DAY, snapshot.to_dict(), None)
        return coord._shademap_state
    core = SimpleNamespace(
        bias=bias, const=const, learning_inputs=learning_inputs,
        solpos=solpos, quantiles=quantiles, measurement_quality=measurement_quality,
        shademap=shademap,
    )
    state = {"shade": ShademapState(), "bias": BiasState(), "quantile": QuantileState()}
    replay._train(core, site, snapshot, measured, state, (True, False, False), _DAY)
    return state["shade"]


@pytest.mark.parametrize("trainer", ["nightly", "replay"])
def test_group_clipping_and_missing_sibling_only_censor_affected_hours(trainer):
    """The clipped ratio must not darken its bin or reject the next good hour."""
    site = SiteConfig(51, 10, tuple(map(_plane, ("Single", "P1", "P2", "OK", "Free"))), (
        InverterGroup("Single", ("Single",), 252, 0.90),
        InverterGroup("Shared", ("P1", "P2"), 252, 0.90),
        InverterGroup("Independent", ("OK",), 540, 0.90),
    ))
    measured = {
        "Single": {_HOUR: 280, _NEXT_HOUR: 260},
        "P1": {_HOUR: 130, _NEXT_HOUR: 130},
        "P2": {_HOUR: 150},
        "OK": {_HOUR: 450, _NEXT_HOUR: 450},
        "Free": {_HOUR: 600, _NEXT_HOUR: 600},
    }
    refs = {
        "Single": (600, 210), "P1": (80, 80), "P2": (100, 100),
        "OK": (400, 400), "Free": (550, 550),
    }
    per_plane = {
        name: PlaneHourlyModeled(
            beam_wh=dict(zip((_HOUR, _NEXT_HOUR), beam, strict=True)),
            diffuse_wh={_HOUR: 50, _NEXT_HOUR: 50},
            kc={_HOUR: 1.0, _NEXT_HOUR: 1.0},
        )
        for name, beam in refs.items()
    }
    snapshot = IssuedSnapshot(
        "2026-06-20T12:00:00+00:00", "fresh",
        raw_hourly_wh={_HOUR: 1610, _NEXT_HOUR: 350}, per_plane=per_plane,
    )

    state = _nightly_or_replay(site, snapshot, measured, trainer)

    assert set(state.channels) == {"Single", "OK", "Free"}
    assert [(entry.tau, entry.n) for entry in state.channels["Single"].values()] == [(1.0, 1)]
    for name in ("OK", "Free"):
        assert [entry.tau for entry in state.channels[name].values()] == [1.0, 1.0]


def test_bootstrap_clamped_clear_reference_keeps_unaffected_module_trainable():
    """A 750 Wp panel served at 280 W cannot shade unrelated evidence."""
    site = SiteConfig(51, 10, (_plane("Single"), _plane("Free")), (
        InverterGroup("Single", ("Single",), 252, 0.90),
    ))
    weather = bootstrap_build.HourlyWeather(_START, 900, 920, 100, 15)
    # High irradiance puts the first plane at the known configured DC limit.
    # The second value is representative clear-sky production on the free port.
    labels = {"Single": {_HOUR: 280.0}, "Free": {_HOUR: 615.0}}
    acc = bootstrap_build.BootstrapAccumulator()

    bootstrap_build.process_day_hourly(acc, site, [weather], labels, svf_by_plane={}, tz=UTC)

    assert set(acc.shade) == {"Free"}
    (free_bin,) = acc.shade["Free"].values()
    assert free_bin[0] == pytest.approx(0.9, abs=0.005)
    assert free_bin[1] == 1


async def test_nightly_recorder_peaks_censor_short_clipping_and_survive_reload(monkeypatch):
    from dataclasses import replace
    from zoneinfo import ZoneInfo

    from custom_components.balcony_solar_forecast import _actuals
    from custom_components.balcony_solar_forecast.store import validate_state
    from tests.helpers.recorder import _patch_day_statistics
    from tests.test_review_score_evidence import _recorded_coordinator, _row

    coord, day, midnight = _recorded_coordinator(
        monkeypatch, ZoneInfo("UTC"), latitude=51, longitude=10,
    )
    coord._site = replace(coord._site, groups=(
        InverterGroup("Shared", ("M1", "M2"), 252, 0.90),
    ))
    monkeypatch.setattr(_actuals, "_daylight_hour_keys_in_local_day", lambda *_: {_HOUR, _NEXT_HOUR})
    rows = {}
    for sensor, base in (("sensor.m1", 90), ("sensor.m2", 100)):
        values = [_row(_START + timedelta(minutes=i * 5), base + (10 if i >= 12 else 0))
                  for i in range(24)]
        # 280 W is possible within one aligned five-minute window, despite
        # an hourly group mean of only 190 W. Maxima may be noncoincident.
        values[4]["max"] = 140
        rows[sensor] = values
    _patch_day_statistics(monkeypatch, lambda *_: rows)
    per_plane = {
        p.name: PlaneHourlyModeled(
            beam_wh={_HOUR: 100, _NEXT_HOUR: 110},
            diffuse_wh={_HOUR: 20, _NEXT_HOUR: 20},
            kc={_HOUR: 1.0, _NEXT_HOUR: 1.0},
        )
        for p in coord._site.planes
    }
    snapshot = IssuedSnapshot(
        "2026-06-20T12:00:00+00:00", "fresh",
        raw_hourly_wh={_HOUR: 190, _NEXT_HOUR: 210},
        per_plane=per_plane, complete_weather_hours=(_HOUR, _NEXT_HOUR),
        weather_day_complete=True,
    )
    coord._store.record_issued(_DAY, snapshot.to_dict())

    await coord._async_nightly_job(midnight + timedelta(days=1, hours=2))

    assert len(coord._shademap_state.channels["M1"]) == 1
    assert len(coord._shademap_state.channels["M2"]) == 1
    assert next(iter(coord._shademap_state.channels["M1"].values())).tau == pytest.approx(80/110)
    assert next(iter(coord._shademap_state.channels["M2"].values())).tau == pytest.approx(90/110)
    coord._store._data = validate_state(coord._store._data)
    assert coord._store.actuals_shademap_clip_hours(day.isoformat()) == {
        "M1": [_HOUR], "M2": [_HOUR],
    }
    assert coord._store.get_hourly_actuals(day.isoformat()) == {
        "M1": {_HOUR: 90, _NEXT_HOUR: 100}, "M2": {_HOUR: 100, _NEXT_HOUR: 110},
    }


@pytest.mark.parametrize("adapter", ["ha", "cli"])
def test_hourly_bootstrap_peak_evidence_only_censors_optical_training(adapter):
    from inspect import signature

    from custom_components.balcony_solar_forecast import _bootstrap
    from scripts import backfill

    site = SiteConfig(51, 10, (_plane("Single"), _plane("Free")), (
        InverterGroup("Single", ("Single",), 252, 0.90),
    ))
    weather = bootstrap_build.HourlyWeather(_START, 900, 920, 100, 15)

    def train(peak):
        row = {"start": _START.timestamp(), "mean": 210}
        if peak is not None:
            row["max"] = peak
        stats = {"sensor.single": [row], "sensor.free": [{"start": _START.timestamp(), "mean": 615}]}
        max_w = {}
        # Older adapters have no peak output. Run that implementation with the
        # same recorder rows so the parent failure measures its learned state.
        if adapter == "ha":
            reduce = _bootstrap._reduce_stats
            kwargs = {"max_w_out": max_w} if "max_w_out" in signature(reduce).parameters else {}
            actuals = reduce(stats, {"Single": "sensor.single", "Free": "sensor.free"}, **kwargs)
        else:
            reduce = backfill._parse_lts_result
            by_entity = {entity: {} for entity in stats}
            kwargs = {"max_w_out": max_w} if "max_w_out" in signature(reduce).parameters else {}
            reduce(stats, by_entity, **kwargs)
            actuals = backfill._entity_to_channel_actuals(site, by_entity)
            max_w = backfill._entity_to_channel_actuals(site, max_w)
        process = bootstrap_build.process_day_hourly
        kwargs = {"hourly_max_w": max_w} if "hourly_max_w" in signature(process).parameters else {}
        acc = bootstrap_build.BootstrapAccumulator()
        assert process(acc, site, [weather], actuals, svf_by_plane={}, tz=UTC, **kwargs)
        return acc

    mean_only = train(None)
    clipped = train(280)
    assert set(mean_only.shade) == {"Single", "Free"}
    assert clipped.shade == {"Free": mean_only.shade["Free"]}
    assert clipped.bias == mean_only.bias
    assert clipped.quantile_state == mean_only.quantile_state
    for damaged in (True, float("nan"), 209, 2500):
        assert train(damaged).shade == mean_only.shade


@pytest.mark.parametrize("partial", ["hours", "edges"])
def test_partial_retry_retains_matching_clip_evidence_without_replacing_labels(monkeypatch, partial):
    from zoneinfo import ZoneInfo

    from custom_components.balcony_solar_forecast.store import validate_state
    from tests.test_review_score_evidence import _recorded_coordinator

    c, day, _ = _recorded_coordinator(monkeypatch, ZoneInfo("UTC"), latitude=51, longitude=10)
    store = c._store
    iso = day.isoformat()
    bindings = {"M1": "sensor.m1", "M2": "sensor.m2"}
    daily = {"M1": 190, "M2": 210}
    accepted = {"M1": {_HOUR: 90, _NEXT_HOUR: 100}, "M2": {_HOUR: 100, _NEXT_HOUR: 110}}
    retry_hourly = accepted if partial == "edges" else {
        channel: {_HOUR: rows[_HOUR]} for channel, rows in accepted.items()
    }
    assert store.record_verified_actuals(iso, daily, accepted, bindings=bindings, local_day_edges_complete=True)
    clip = {"M1": [_HOUR], "M2": [_HOUR]}
    assert not store.record_verified_actuals(
        iso, {"M1": 90, "M2": 100}, retry_hourly,
        local_day_edges_complete=partial == "hours", bindings={"M1": "sensor.changed", "M2": "sensor.m2"},
        shademap_clip_hours=clip,
    )
    assert store.actuals_shademap_clip_hours(iso) == {}
    assert not store.record_verified_actuals(
        iso, {"M1": 90, "M2": 100}, retry_hourly,
        local_day_edges_complete=partial == "hours", bindings=bindings,
        shademap_clip_hours=clip,
    )
    store._data = validate_state(store._data)
    assert store.get_hourly_actuals(iso) == accepted
    assert store.get_actuals(iso) == daily
    assert store.has_verified_local_day_edges(iso)
    assert store.actuals_shademap_clip_hours(iso) == clip


async def test_bootstrap_readers_request_hourly_maxima_from_recorder(monkeypatch):
    from custom_components.balcony_solar_forecast import _bootstrap
    from scripts import backfill
    from tests.helpers.recorder import _patch_day_statistics

    coord = _make_coordinator()
    site = SiteConfig(51, 10, (_plane("Single"),), ())
    day = _START.date()
    stats = {"sensor.single": [{"start": _START.timestamp(), "mean": 210, "max": 280}]}
    requested = []

    def read(_hass, _start, _end, _entities, period, units, fields):
        requested.append((period, units, set(fields)))
        return stats

    _patch_day_statistics(monkeypatch, read)
    ha_peaks = {}
    actuals = await _bootstrap._read_hourly_actuals(coord.hass, site, day, day, max_w_out=ha_peaks)
    assert actuals == {"Single": {_HOUR: 210}}
    assert ha_peaks == {"Single": {_HOUR: 280}}

    class RecorderWebSocket:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def receive_json(self):
            return next(self.frames)

        async def send_json(self, msg):
            if msg["type"] == "recorder/statistics_during_period":
                requested.append((msg["period"], msg["units"], set(msg["types"])))

        frames = iter((
            {"type": "auth_required"},
            {"type": "auth_ok"},
            {"type": "result", "id": 1, "success": True, "result": [
                {"statistic_id": "sensor.single", "statistics_unit_of_measurement": "W", "mean_type": 1},
            ]},
            {"type": "result", "id": 2, "success": True, "result": stats},
        ))

    cli_peaks = {}
    actuals = await backfill.fetch_lts_hourly(
        SimpleNamespace(ws_connect=lambda *_args, **_kwargs: RecorderWebSocket()),
        ha_url="http://homeassistant.local", token="dummy", statistic_ids=["sensor.single"],
        start=day, end=day, max_w_out=cli_peaks,
    )
    assert actuals == {"sensor.single": {_HOUR: 210}}
    assert cli_peaks == {"sensor.single": {_HOUR: 280}}
    assert requested == [("hour", {"power": "W"}, {"mean", "max"})] * 2


def test_bootstrap_partial_group_maxima_include_sibling_means():
    site = SiteConfig(51, 10, tuple(map(_plane, ("A", "B", "Free"))), (
        InverterGroup("Shared", ("A", "B"), 252, 0.90),
    ))
    weather = bootstrap_build.HourlyWeather(_START, 900, 920, 100, 15)
    actuals = {"A": {_HOUR: 90}, "B": {_HOUR: 100}, "Free": {_HOUR: 615}}

    def train(maxima):
        acc = bootstrap_build.BootstrapAccumulator()
        assert bootstrap_build.process_day_hourly(
            acc, site, [weather], actuals, svf_by_plane={}, tz=UTC, hourly_max_w=maxima,
        )
        return acc

    mean_only = train({})
    partial_max = train({"A": {_HOUR: 240}})
    assert set(mean_only.shade) == {"A", "B", "Free"}
    assert partial_max.shade == {"Free": mean_only.shade["Free"]}
    assert partial_max.bias == mean_only.bias
    assert partial_max.quantile_state == mean_only.quantile_state
