"""Contract evidence for historical disaggregation and quantile readiness."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast.core import bootstrap_build, quantiles
from custom_components.balcony_solar_forecast.core.types import PlaneConfig, SiteConfig


def test_contract_bootstrap_daily_totals_train_bias_without_shademap():
    # A horizontal unheated 500 Wp panel under 200 and 600 W/m² of diffuse
    # irradiance yields 100 and 300 Wh with unit system efficiency. The 300 Wh
    # meter total must therefore contribute 75 and 225 Wh to the two hours.
    noon = datetime(2026, 6, 21, 12, tzinfo=UTC)
    weather = [
        bootstrap_build.HourlyWeather(noon, 200.0, 0.0, 200.0, 25.0),
        bootstrap_build.HourlyWeather(noon + timedelta(hours=1), 600.0, 0.0, 600.0, 25.0),
    ]
    panel = PlaneConfig(
        'panel', 180.0, 0.0, 500.0, efficiency=1.0, ross_coeff=0.0,
        actual_entity='sensor.panel',
    )
    site = SiteConfig(0.0, 0.0, (panel,), ())
    acc = bootstrap_build.BootstrapAccumulator()

    assert bootstrap_build.process_day(acc, site, weather, {'panel': 300.0}, svf_by_plane={})

    assert acc.bias_samples > 0
    assert acc.shade == {}
    ratios = [ratio for ring in acc.quantile_state.bins.values() for _, ratio in ring]
    assert ratios == pytest.approx([0.75, 0.75])


def test_contract_quantile_legacy_days_round_up_at_day_cap(monkeypatch):
    monkeypatch.setattr(quantiles, 'QUANTILE_MAX_SAMPLES_PER_DAY_PER_BIN', 2)
    assert quantiles.ring_evidence([0.8, 1.0, 1.2]) == (3, 2)
    mixed = [['2026-06-20', 0.9], ['2026-06-20', 1.1], 0.8, 1.0, 1.2]
    assert quantiles.ring_evidence(mixed, as_of_date='2026-06-21') == (5, 3)


def test_contract_bootstrap_shademap_requires_hourly_measurements():
    # Keep weather and measured total fixed. Only the hourly series establishes
    # that the shape came from observations rather than the static model.
    noon = datetime(2026, 6, 21, 10, tzinfo=UTC)
    weather = [
        bootstrap_build.HourlyWeather(noon + timedelta(hours=i), 780.0, 820.0, 120.0, 24.0)
        for i in range(3)
    ]
    panel = PlaneConfig('panel', 180.0, 30.0, 500.0, actual_entity='sensor.panel')
    site = SiteConfig(51.0, 10.0, (panel,), ())
    measurements = {
        weather[0].start.isoformat(): 345.0,
        weather[1].start.isoformat(): 365.0,
        weather[2].start.isoformat(): 355.0,
    }
    daily = bootstrap_build.BootstrapAccumulator()
    hourly = bootstrap_build.BootstrapAccumulator()

    assert bootstrap_build.process_day(
        daily, site, weather, {'panel': 1065.0}, svf_by_plane={},
    )
    assert bootstrap_build.process_day_hourly(
        hourly, site, weather, {'panel': measurements}, svf_by_plane={},
    )

    assert daily.shade == {}
    assert hourly.shade_samples > 0
    assert set(hourly.shade) == {'panel'}
