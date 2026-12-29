"""Solar noon isolates weather transitions from the day-part boundary."""
from datetime import UTC, datetime, timedelta

from balcony_solar_forecast.core import learning_inputs
from balcony_solar_forecast.core.types import SiteConfig, WeatherSeries, WeatherSlot


def test_fog_to_low_cloud_is_not_a_single_training_regime():
    start = datetime(2026, 12, 21, 11, tzinfo=UTC)
    series = WeatherSeries(tuple(
        WeatherSlot(start + timedelta(minutes=15*i), 15, 0, 15, 2,
                    cloud_low=95, visibility_m=200 if i == 0 else 5000)
        for i in range(4)
    ))
    classes, transitions, _ = learning_inputs.hourly_learning_weather(
        SiteConfig(48, 12, (), ()), series, None, "2026-12-21", UTC,
    )
    assert classes == {start.isoformat(): "fog"}
    assert transitions == (start.isoformat(),)


def test_breaks_in_low_cloud_block_training_even_without_a_visibility_forecast():
    start = datetime(2026, 12, 21, 11, tzinfo=UTC)
    for visibility in (None, 1000):
        for irradiance in ((20, 20, 20, 20), (20, 200, 200, 20), (200, 200, 200, 200)):
            series = WeatherSeries(tuple(
                WeatherSlot(start + timedelta(minutes=15*i), ghi, 0, ghi, 2,
                            cloud_low=95, visibility_m=visibility)
                for i, ghi in enumerate(irradiance)
            ))
            classes, transitions, _, regimes = learning_inputs.hourly_weather_evidence(
                SiteConfig(48, 12, (), ()), series, None, "2026-12-21", UTC,
            )
            key = start.isoformat()
            assert classes == {key: "fog"}
            if len(set(irradiance)) > 1:
                assert transitions == (key,) and regimes == {key: "changing"}
            else:
                regime = "low_cloud" if irradiance[0] == 20 else "low_cloud_breaks"
                assert regimes == {key: regime + ("_unknown_visibility" if visibility is None else "")}
                assert transitions == ()
