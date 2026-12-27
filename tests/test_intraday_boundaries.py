"""Preserve the different boundaries of live and completed Intraday slots."""

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

from custom_components.balcony_solar_forecast import _actuals
from custom_components.balcony_solar_forecast.core.types import (
    ForecastResult,
    PlaneResult,
)
from tests.helpers.coordinator import _make_coordinator


def test_exactly_five_wh_is_a_live_sample_but_not_restored():
    """The live ring admits equality. The closed-slot filter is strict."""
    coord = _make_coordinator()
    start = datetime(2026, 6, 21, 11, tzinfo=UTC)
    end = start + timedelta(minutes=15)
    watts = (20.0, 20.0)
    result = ForecastResult(
        slot_starts=(start, end), total_watts=watts, hourly_wh={},
        plane_results=(PlaneResult(name="M1", watts=watts, slow_watts=watts),),
    )
    coord.hass.states.set("sensor.m1", 10, last_updated=start)
    rows = {"sensor.m1": [
        {"start": start + timedelta(minutes=m), "min": 10, "mean": 10, "max": 10}
        for m in (0, 5, 10)
    ]}

    sample = coord._build_intraday_sample(result, start)
    assert sample is not None and sample.modeled_wh == 5.0
    assert coord._rearm_samples_from_rows(result, rows, end) == []
    # Ensure no unrelated gate (sun, bins, meter) caused the rejection.
    coord._day_factor = {start: 1.01}
    restored, = coord._rearm_samples_from_rows(result, rows, end)
    assert restored.at == start and restored.modeled_wh == 5.05


async def test_recorder_window_rounds_only_the_end_and_uses_unsigned_dc(monkeypatch):
    """The trailing window starts at the exact tick, ending at a closed UTC slot."""
    from homeassistant.components import recorder

    coord = _make_coordinator()
    now = datetime(2026, 6, 21, 13, 29, 59, tzinfo=timezone(timedelta(hours=2)))
    calls = []

    def read(hass, start, end, entities, *, signed):
        calls.append((hass, start, end, entities, signed))
        return {"sensor.m1": []}

    async def execute(job):
        return job()

    instance = SimpleNamespace(async_add_executor_job=execute)
    monkeypatch.setattr(recorder, "get_instance", lambda hass: instance)
    monkeypatch.setattr(_actuals, "power_statistics", read)
    assert await coord._async_read_intraday_port_stats({"sensor.m1"}, now) == {"sensor.m1": []}
    assert calls == [(
        coord.hass, datetime(2026, 6, 21, 7, 29, 59, tzinfo=UTC),
        datetime(2026, 6, 21, 11, 15, tzinfo=UTC), {"sensor.m1"}, False,
    )]
    assert all(value.tzinfo is UTC for value in calls[0][1:3])
