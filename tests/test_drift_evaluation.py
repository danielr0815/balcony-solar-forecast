"""Drift decisions use full DC precision even when display errors coincide."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant")

from custom_components.balcony_solar_forecast.core.types import (  # noqa: E402
    IssuedSnapshot,
)
from tests.helpers.coordinator import _make_coordinator  # noqa: E402


@pytest.mark.parametrize(("corrected", "expected_streak"), [(1050.0, 0), (1050.001, 1)])
def test_drift_uses_unrounded_absolute_floor(corrected, expected_streak):
    """Both round to 50 Wh, but only the second strictly exceeds the floor."""
    coord = _make_coordinator()
    iso = "2026-05-01"
    hour = iso + "T11:00:00+00:00"
    issued = IssuedSnapshot(
        issued_at=iso + "T00:00:00+00:00", status="fresh",
        raw_hourly_wh={hour: 1000.0}, slow_only_hourly_wh={hour: 1000.0},
        corrected_hourly_wh={hour: corrected},
    ).to_dict()
    coord._update_drift(iso, issued, {"M1": 1000.0})

    assert coord._drift_state.daily_mae[iso]["corrected"] == 50.0
    assert coord._drift_state.day_ahead_loss_streak == expected_streak
    assert coord._drift_state.slow_loss_streak == 0
