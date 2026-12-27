"""Cross-path regressions for historical learning, shade evidence and replay."""
import math
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast import _bootstrap
from custom_components.balcony_solar_forecast.core import (
    bootstrap_build as bootstrap,
)
from custom_components.balcony_solar_forecast.core import (
    openmeteo_backfill as provider,
)
from custom_components.balcony_solar_forecast.core import (
    shademap,
    shadeprofile,
    solpos,
)
from custom_components.balcony_solar_forecast.core.types import (
    HorizonRow,
    PlaneConfig,
    ShademapBin,
    ShademapState,
    SiteConfig,
)
from scripts import backfill
from scripts.validation.physical_learning_replay import replay_physical_days
from tests.helpers.physical_replay import data

DAY = datetime(2026, 7, 1, tzinfo=UTC)


@pytest.mark.parametrize("hour, trains", [(9, False), (11, True)])
def test_bootstrap_excludes_solar_transition_from_both_learners(hour, trains):
    # At 12.2 E the July 1 morning/midday boundary falls between 09:15 and 09:30 UTC.
    plane = PlaneConfig("A", 180, 30, 400, actual_entity="sensor.a")
    site = SiteConfig(51, 12.2, (plane,), ())
    weather = [bootstrap.HourlyWeather(
        DAY.replace(hour=h), *((650, 700, 110) if h == hour else (0, 0, 0)),
        22, visibility_m=14000, weather_source="as_issued",
    ) for h in range(24)]
    labels = {w.start.isoformat(): 80 if w.start.hour == hour else 0 for w in weather}
    acc = bootstrap.accumulate_days(site, weather, {"A": labels}, svf_by_plane={}, tz=UTC,
                                    require_complete_day=True)
    assert (bool(acc.bias), bool(acc.quantile_state.bins)) == (trains, trains)


@pytest.mark.parametrize("adapter", ["ha", "cli"])
@pytest.mark.parametrize("repeat", [137, 140])
def test_duplicate_recorder_rows_invalidate_only_same_utc_hour(adapter, repeat):
    # Both UTC hours are 02:00 in Berlin at the autumn clock change.
    start = datetime(2026, 10, 25, tzinfo=UTC)
    second = start + timedelta(hours=1)
    rows = [{"start": t.timestamp(), "mean": value, "max": 150}
            for t, value in [(start, 137), (second, 139), (start, repeat)]]
    peaks = {}
    if adapter == "ha":
        means = _bootstrap._reduce_stats({"s": rows}, {"s": "s"}, max_w_out=peaks)
    else:
        means = {"s": {}}
        backfill._parse_lts_result({"s": rows}, means, max_w_out=peaks)
    assert math.isnan(means["s"][start.isoformat()])
    assert means["s"][second.isoformat()] == 139
    assert peaks["s"] == {second.isoformat(): 150}


@pytest.mark.parametrize("value", [True, False])
def test_historical_boolean_is_neither_physics_nor_verified_context(value):
    suffix = "_previous_day1"
    hourly = {"time": ["2026-07-01T10:00", "2026-07-01T11:00"]}
    for name in (*provider._RADIATION_VARS, *provider._CONTEXT_VARS):
        hourly[name + suffix] = [0, 0]
    def parse():
        return provider.parse_hourly_payload({"hourly": hourly}, var_suffix=suffix)
    assert parse()[-1].weather_source == "as_issued"
    hourly["visibility" + suffix][0] = value
    row = parse()[-1]
    assert (row.weather_source, row.visibility_m) == ("day1_partial_context", None)
    hourly[provider._RADIATION_VARS[0] + suffix][1] = value
    assert len(parse()) == 1


@pytest.mark.parametrize("prior, own, pooled, individual", [
    (0, 0, 0, 0), (0, 1, 0, 0), (0, 3, 3, 3), (0.5, 1, 43, 1),
])
def test_profile_counts_only_evidence_allowed_by_prior(prior, own, pooled, individual):
    plane = PlaneConfig("A", 180, 30, 400, shade_group="G", horizon=(HorizonRow(0, 90, prior),))
    noon = DAY.replace(hour=12)
    key = shademap.shademap_bin_key(*solpos.sun_position(noon, 51, 12.2), noon.timetuple().tm_yday)
    channels = {"B": {key: ShademapBin(.8, 42)}}
    if own:
        channels["A"] = {key: ShademapBin(.7, own, tuple(f"2026-06-2{i}" for i in range(own)))}
    result = shadeprofile.compute_shade_profile(
        plane=plane, shademap=ShademapState(channels=channels), channel="A", pool=("A", "B"),
        latitude=51, longitude=12.2, day=DAY.date(), tz=UTC,
    )
    i = result["time"].index("12:00")
    assert (result["sample_n"][i], result["sample_n_individual"][i]) == (pooled, individual)


def test_replay_counts_group_member_once_and_distinct_legacy_channel_once():
    bundle = data(("2026-09-03",))
    site = bundle["site"]
    site["planes"].append(dict(site["planes"][0], name="Q", actual_entity="sensor.q"))
    hour = datetime(2026, 9, 3, 10, tzinfo=UTC)
    keys = [shademap.shademap_bin_key(
        *solpos.sun_position(hour + timedelta(minutes=i+7.5), 0, 0), hour.timetuple().tm_yday,
    ) for i in (0, 15, 30, 45)]
    channels = {name: {key: dict(n=20, tau=value) for key in keys}
                for name, value in [("P", .2), ("Q", .9), ("legacy", .1)]}
    bundle["initial_states"] = {}
    bundle["variants"] = {}
    for alias in ("G", "P", "legacy"):
        cfg = dict(site, planes=[dict(p, shade_group=alias) for p in site["planes"]])
        bundle["variants"][alias] = dict(preset="slow", site=cfg)
        bundle["initial_states"][alias] = dict(
            available_at="2026-09-01T00:00:00Z", shade=dict(channels=channels),
        )
    forecasts = replay_physical_days(bundle)["records"][0]["forecasts"]
    curves = {k: v["corrected_hourly_wh"] for k, v in forecasts.items()}
    assert curves["P"] == curves["G"]
    assert curves["legacy"][hour.isoformat()] < curves["G"][hour.isoformat()]
