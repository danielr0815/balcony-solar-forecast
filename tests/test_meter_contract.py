"""Sensor identity and reconstructed weather labels agree with physical metering."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.balcony_solar_forecast import _actuals, _nightly
from custom_components.balcony_solar_forecast._site_validation import (
    SiteValidationError,
    validate_site,
)
from custom_components.balcony_solar_forecast.const import STATUS_FRESH
from custom_components.balcony_solar_forecast.core.bias import compute_intraday_scalar
from custom_components.balcony_solar_forecast.core.types import (
    ForecastResult,
    PlaneResult,
)
from custom_components.balcony_solar_forecast.sensor import _measured_sources
from tests.helpers.coordinator import _make_coordinator, _set_test_result


@pytest.mark.parametrize("role", ["DC", "AC"])
def test_mixed_case_sources_are_rejected(role):
    site = _make_coordinator()._site.to_dict()
    site["planes"][0]["actual_entity"] = "Sensor.M1"
    if role == "DC":
        site["planes"][1]["actual_entity"] = "sensor.m1"
        code = "duplicate_actual_entity"
    else:
        site["ac_actual_entity"] = "sensor.m1"
        code = "measurement_role_collision"
    with pytest.raises(SiteValidationError, match=code):
        validate_site(site)


@pytest.mark.parametrize("role", ["DC", "AC"])
async def test_legacy_meter_collision_blocks_dc_learning(monkeypatch, role):
    coord = _make_coordinator()
    first, second = coord._site.planes
    if role == "DC":
        coord._site = replace(coord._site, planes=(first, replace(second, actual_entity="Sensor.M1")))
    else:
        coord._site = replace(coord._site, ac_actual_entity="Sensor.M1")
    now = datetime(2026, 7, 1, 12, tzinfo=UTC)
    coord.hass.states.set("sensor.m1", 100.0, last_updated=now)
    coord.hass.states.set("sensor.m2", 150.0, last_updated=now)
    assert coord._read_live_actuals(now) == ({} if role == "DC" else {"M2": 150.0})
    assert _measured_sources(coord) == ([] if role == "DC" else [("sensor.m2", "M2", second.wp)])
    repairs = {}
    monkeypatch.setattr(coord, "_raise_repair_issue", repairs.__setitem__)
    monkeypatch.setattr(coord, "_delete_repair_issue", lambda name: repairs.pop(name, None))
    health = coord.async_check_actual_channels()
    assert health.get("conflicting_entities") == ["sensor.m1"]
    assert repairs["measurement_bindings"]["entities"] == "sensor.m1"
    assert not _nightly.actuals_match_metering(coord, now.date().isoformat())
    assert await _actuals.async_read_actuals(coord, now.date()) == ({}, {})

    coord._site = replace(coord._site, planes=(first, second), ac_actual_entity=None)
    coord.async_check_actual_channels()
    assert "measurement_bindings" not in repairs


@pytest.mark.parametrize(("evidence", "expected"), [
    ("partial", 1.0), ("damped", 0.6), ("gaps", 1.0),
    ("duplicates", 1.0), ("aggregate_only", 1.0), ("missing_slow_curve", 1.0),
])
async def test_rearm_bundled_port_evidence(monkeypatch, evidence, expected):
    coord = _make_coordinator()
    now = datetime(2026, 7, 1, 13, tzinfo=UTC)
    slots = tuple(now - timedelta(minutes=15 * idx) for idx in reversed(range(17)))
    reference = (160.0,) * len(slots)
    raw = (400.0,) * len(slots)
    served = (50.0,) * len(slots)
    coord._day_factor = dict.fromkeys(slots, 1.25)
    _set_test_result(coord, ForecastResult(
        slot_starts=slots, total_watts=(100.0,) * len(slots), hourly_wh={},
        plane_results=tuple(
            PlaneResult(name=name, watts=served, raw_watts=raw,
                        slow_watts=reference if evidence != "missing_slow_curve" else ())
            for name in ("M1", "M2")
        ),
    ))
    rows = []
    watts = 200 if evidence == "partial" else 120
    for idx, slot in enumerate(slots):
        if evidence == "gaps" and idx not in (0, 15, 16):
            continue
        for minute in (0, 5, 10):
            rows.append({"start": (slot + timedelta(minutes=minute)).timestamp(),
                         "min": watts, "mean": watts, "max": watts})
        if evidence == "duplicates":
            rows.append(dict(rows[-1]))
    reads = []

    async def read(sources, until):
        reads.append((sources, until))
        if evidence == "aggregate_only":
            return {"sensor.total": rows}
        return {"sensor.m1": rows}

    # Provide names used by both revisions so the historical production orchestration
    # runs on the aggregate rows and exposes the phantom deficit.
    coord._measured_total_stat_id = lambda: "sensor.total"

    async def read_aggregate(_, until):
        reads.append(({"sensor.total"}, until))
        return [(datetime.fromtimestamp(row["start"], tz=UTC), row["mean"]) for row in rows]

    coord._async_read_measured_total_stats = read_aggregate
    monkeypatch.setattr(coord, "_async_read_intraday_port_stats", read, raising=False)
    await coord._async_rearm_intraday_ring(now, STATUS_FRESH, samples=coord._intraday_samples)
    assert compute_intraday_scalar(list(coord._intraday_samples), now=now) == pytest.approx(expected)
    assert reads == [({"sensor.m1", "sensor.m2"}, now)]
    if evidence in ("partial", "damped"):
        assert len(coord._intraday_samples) == 16
    elif evidence == "gaps":
        assert len(coord._intraday_samples) == 2
    else:
        assert not coord._intraday_samples
