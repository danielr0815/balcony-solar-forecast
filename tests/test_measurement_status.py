"""Fresh weather, stale scores and Recorder availability are independent."""
from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import _day_projection, diagnostics
from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD
from custom_components.balcony_solar_forecast.core.types import DayScore
from custom_components.balcony_solar_forecast.sensor import (
    DayProjectionSensor,
    EngineDailyKwhMaeSensor,
    EngineHourlyMaeSensor,
)
from tests.helpers.ac_meter import configured_ac_meter as site
from tests.helpers.coordinator import _make_coordinator


def test_dc_score_dates_are_independent(monkeypatch):
    coord = _make_coordinator()
    monkeypatch.setattr(dt_util, "now", lambda: datetime(2026, 12, 26, tzinfo=UTC))
    assert coord._scoreboard_summary()["dc_freshness"]["daily"]["stale"] is None
    for iso, hourly in [("2026-12-10", 0.0), ("2026-12-25", None)]:
        coord._scoreboard_state.days[iso] = DayScore(iso, "fog", 1, 1, 0, hourly)
    coord.data = {DATA_KEY_SCOREBOARD: coord._scoreboard_summary()}
    daily = EngineDailyKwhMaeSensor(coord).extra_state_attributes
    hourly = EngineHourlyMaeSensor(coord).extra_state_attributes
    assert daily["days_behind"] == 0 and daily["stale"] is False
    assert hourly == {"latest": "2026-12-10", "days_behind": 15, "stale": True}
    assert diagnostics._scoreboard_summary(coord, coord.data)["dc_freshness"]["hourly"] == hourly


@pytest.mark.parametrize(("failure", "reason"), [
    (TimeoutError, "recorder_timeout"), (ValueError, "recorder_error"),
    (None, "no_samples"), ("gap", "internal_gap"), ("old", "stale_measurements"),
])
async def test_projection_reports_reason_without_error_text(monkeypatch, failure, reason):
    coord = site()
    start = datetime(2026, 12, 26, tzinfo=UTC)

    async def read(*args):
        if failure in (TimeoutError, ValueError):
            raise failure("private details")
        if not failure:
            return {}
        return {start: {5 if failure == "gap" else 0: (1, 1, 1)}}

    monkeypatch.setattr(_day_projection, "_read", read)
    diagnostic = {}
    assert await _day_projection.prefix(coord, start + timedelta(minutes=25), "fresh",
                                        diagnostic=diagnostic) is None
    coord.data = {"day_projection_status": diagnostic["status"]}
    sensor = DayProjectionSensor(coord, "day_projection_ac")
    assert sensor.native_value is None
    assert sensor.extra_state_attributes == {"status": reason}


def test_dc_freshness_ignores_invalid_dates_and_scores_outside_current_window(monkeypatch):
    coord = _make_coordinator()
    monkeypatch.setattr(dt_util, "now", lambda: datetime(2026, 12, 26, tzinfo=UTC))
    coord._scoreboard_window_days = 1
    for iso, hourly in [("2026-12-10", 2), ("2026-12-25", None), ("broken", 3)]:
        coord._scoreboard_state.days[iso] = DayScore(iso, "fog", 1, 1, 0, hourly)
    summary = coord._scoreboard_summary()
    assert summary["dc_freshness"]["daily"]["latest"] == "2026-12-25"
    assert summary["dc_freshness"]["hourly"] == {"latest": None, "days_behind": None, "stale": None}
    assert summary["engine_hourly_mae"] is None
    assert summary["scored_days"] == 1
    assert len(coord._scoreboard_state.days) == 3
