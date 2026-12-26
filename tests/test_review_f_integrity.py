"""One ambiguous DC binding cannot justify learning from a previous meter set."""

from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest

from custom_components.balcony_solar_forecast import _ac_score
from tests.helpers.coordinator import _make_coordinator


@pytest.mark.parametrize("ac_meter", ["sensor.ac", "SENSOR.M1", None])
async def test_conflicting_dc_inputs_preserve_only_independent_ac_catchup(monkeypatch, ac_meter):
    coord = _make_coordinator()
    one, two = coord._site.planes
    coord._site = replace(coord._site, planes=(one, replace(two, actual_entity="sensor.M1")),
                          ac_actual_entity=ac_meter)
    days = [date(2026, 3, 10), date(2026, 3, 11)]
    monkeypatch.setattr(coord, "_catchup_days", lambda _: days)
    monkeypatch.setattr(coord, "_snapshot_issued", AsyncMock())
    disabled = [AsyncMock() for _ in range(3)]
    for name, spy in zip(("_read_actuals_safe", "_train_and_guard", "_train_inverter_cal"), disabled, strict=True):
        monkeypatch.setattr(coord, name, spy)
    # A transient failure in the independent AC comparison cannot skip tomorrow.
    assess = AsyncMock(side_effect=[RuntimeError("recorder outage"), None])
    monkeypatch.setattr(_ac_score, "assess_ac_day", assess)
    await coord._async_nightly_job(datetime(2026, 3, 12, 12, tzinfo=UTC))
    for spy in disabled:
        spy.assert_not_awaited()
    assert [call.args[1] for call in assess.await_args_list] == (days if ac_meter == "sensor.ac" else [])
