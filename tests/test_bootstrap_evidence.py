"""Historical inputs keep their forecast lead, interval and measurement quality."""
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast import _bootstrap as ha
from custom_components.balcony_solar_forecast.core import bootstrap_build as core
from custom_components.balcony_solar_forecast.core import openmeteo_backfill as provider
from custom_components.balcony_solar_forecast.core.types import PlaneConfig, SiteConfig
from scripts import backfill as cli


def test_bootstrap_snow_and_visibility_use_issue_context_at_interval_start():
    hourly = {'time': ['2026-11-16T12:00', '2026-11-16T13:00', '2026-11-16T14:00']}
    for name in provider._RADIATION_VARS:
        hourly[name + '_previous_day1'] = [100, 120, 130]
    for name in provider._CONTEXT_VARS:
        hourly[name + '_previous_day1'] = [0, 2, 4]
        hourly[name] = [100, 101, 102]
    hourly['visibility_previous_day1'] = [20000, 300, 400]
    records = provider.parse_hourly_payload({'hourly': hourly}, var_suffix='_previous_day1')
    noon, one = records[-2:]
    assert (noon.start.hour, noon.ghi, noon.snow_depth_m, noon.visibility_m) == (12, 120, 0, 20000)
    assert (one.start.hour, one.ghi, one.snow_depth_m, one.visibility_m) == (13, 130, 2, 300)


@pytest.mark.parametrize('bad', [True, float('nan'), 'broken'])
@pytest.mark.parametrize('adapter', ['homeassistant', 'cli'])
def test_invalid_lts_row_quarantines_entire_day_but_zero_remains_measurable(bad, adapter):
    start = datetime(2026, 6, 21, 8, tzinfo=UTC)
    hours = [core.HourlyWeather(start + timedelta(hours=i), 750, 800, 100, 20) for i in range(8)]
    site = SiteConfig(52, 13, (PlaneConfig('A', 180, 30, 400, actual_entity='sensor.a'),), ())
    def used(value):
        rows = [{'start': h.start.timestamp(), 'mean': 160 + i*7} for i, h in enumerate(hours)]
        rows[1]['mean'] = value
        if adapter == 'homeassistant':
            actual = ha._reduce_stats({'sensor.a': rows}, {'A': 'sensor.a'})['A']
        else:
            buckets = {'sensor.a': {}}
            cli._parse_lts_result({'sensor.a': rows}, buckets)
            actual = buckets['sensor.a']
        return core.process_day_hourly(core.BootstrapAccumulator(), site, hours, {'A': actual},
                                       svf_by_plane={}, tz=UTC)
    assert used(0)
    assert not used(bad)


def test_export_provenance_only_counts_weather_from_contributing_days():
    start = datetime(2026, 6, 21, 8, tzinfo=UTC)
    site = SiteConfig(52, 13, (PlaneConfig('A', 180, 30, 400, actual_entity='sensor.a'),), ())
    weather = [core.HourlyWeather(start + timedelta(days=day, hours=hour), 750, 800, 100, 20,
                                  weather_source=source)
               for day, source in enumerate(('as_issued', 'analysis_fallback'))
               for hour in range(8)]
    for day, source in enumerate(('as_issued', 'analysis_fallback')):
        actuals = {'A': {wx.start.isoformat(): 160+i*7 for i, wx in enumerate(weather[8*day:8*day+8])}}
        acc = core.accumulate_days(site, weather, actuals, svf_by_plane={}, tz=UTC)
        assert acc.days_used == acc.days_skipped == 1
        provenance = core.build_bootstrap_json(acc, site)['weather_provenance']
        assert provenance['weather_source'] == source
        assert provenance['hours_by_weather_source'] == {source: 8}


@pytest.mark.parametrize("bad", [-1, float("nan"), True])
@pytest.mark.parametrize("order", ["standalone", "first", "last"])
async def test_bootstrap_recorder_preserves_bad_hour_for_whole_day_gate(monkeypatch, bad, order):
    from tests.helpers.coordinator import _make_coordinator
    from tests.helpers.recorder import _patch_day_statistics

    start = datetime(2026, 6, 21, 8, tzinfo=UTC)
    hours = [core.HourlyWeather(start + timedelta(hours=i), 750, 800, 100, 20) for i in range(8)]
    site = SiteConfig(52, 13, (PlaneConfig("A", 180, 30, 400, actual_entity="sensor.a"),), ())
    coord = _make_coordinator()
    # Full daylight evidence remains available even when the bad night label
    # disappears. A genuine missing night row is distinct from broken evidence.
    healthy = [{"start": hour.start.timestamp(), "mean": 160 + i * 7}
               for i, hour in enumerate(hours)]
    stamp = start.replace(hour=1).timestamp()
    current = []

    def read(*_):
        return {"sensor.a": [*current, *healthy]}

    _patch_day_statistics(monkeypatch, read)
    for value in (None, bad):
        row = {"start": stamp, "mean": value}
        known = {"start": stamp, "mean": 0.0}
        current = [row] if order == "standalone" else [row, known] if order == "first" else [known, row]
        ha_actuals = await ha._read_hourly_actuals(coord.hass, site, start.date(), start.date())
        cli_buckets = {"sensor.a": {}}
        cli._parse_lts_result({"sensor.a": read()["sensor.a"]}, cli_buckets)
        cli_actuals = {"A": cli_buckets["sensor.a"]}

        scores = [core.process_day_hourly(core.BootstrapAccumulator(), site, hours, actuals,
                                         svf_by_plane={}, tz=UTC)
                  for actuals in (ha_actuals, cli_actuals)]
        assert scores == [value is None] * 2
