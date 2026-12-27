"""Sensor identity and reconstructed weather labels agree with physical metering."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.core import CoreState
from homeassistant.helpers import issue_registry

from custom_components.balcony_solar_forecast import _actuals, _nightly
from custom_components.balcony_solar_forecast._site_validation import (
    SiteValidationError,
    validate_site,
)
from custom_components.balcony_solar_forecast.const import (
    DATA_KEY_CORRECTED_HOURLY_WH,
    STATUS_FRESH,
)
from custom_components.balcony_solar_forecast.core.bias import compute_intraday_scalar
from custom_components.balcony_solar_forecast.core.types import (
    BiasCell,
    BiasState,
    ForecastResult,
    PlaneResult,
    QuantileState,
    ShademapBin,
    ShademapState,
    WeatherSeries,
    WeatherSlot,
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
    bias = BiasState(cells={"clear|midday": BiasCell(theta=1.05, covariance=0.25, n=20)})
    shade = ShademapState(channels={"M1": {"1:1:0": ShademapBin(tau=0.75, n=9)}})
    quantile = QuantileState(bins={"clear|midday": [["2026-06-30", 0.9]]})
    coord._store.set_bias_state(bias)
    coord._store.set_shademap_state(shade)
    coord._store.set_quantile_state(quantile)
    coord._learner_states_loaded = False
    await coord.async_prime_from_store()
    coord.hass.states.set("sensor.m1", 100.0, last_updated=now)
    coord.hass.states.set("sensor.m2", 150.0, last_updated=now)
    assert coord._read_live_actuals(now) == ({} if role == "DC" else {"M2": 150.0})
    assert _measured_sources(coord) == ([] if role == "DC" else [("sensor.m2", "M2", second.wp)])
    repairs = {}
    monkeypatch.setattr(issue_registry, "async_create_issue",
                        lambda _hass, domain, key, **fields: repairs.update({(domain, key): fields}))
    monkeypatch.setattr(issue_registry, "async_delete_issue",
                        lambda _hass, domain, key: repairs.pop((domain, key), None))

    weather = WeatherSeries(tuple(WeatherSlot(
        now + timedelta(minutes=15 * idx), 900, 700, 200, 20,
    ) for idx in range(4)))
    generation = await coord._compute(weather, now)
    coord._generation = generation
    result = generation.result
    coord.data = coord._build_data(
        result, result.hourly_wh, now, STATUS_FRESH, timedelta(), generation=generation,
    )
    coord.hass.state = CoreState.running
    coord.async_schedule_channel_health_check()

    key = ("balcony_solar_forecast", "measurement_bindings_e1")
    assert coord._channel_health["conflicting_entities"] == ["sensor.m1"]
    assert repairs[key]["translation_placeholders"] == {"entities": "sensor.m1"}
    assert repairs[key]["is_persistent"] is True
    assert coord.data["status"] == STATUS_FRESH
    assert coord.data[DATA_KEY_CORRECTED_HOURLY_WH][now.isoformat()] > 0.0
    assert not _nightly.actuals_match_metering(coord, now.date().isoformat())
    assert await _actuals.async_read_actuals(coord, now.date()) == ({}, {})
    assert coord._store.get_bias_state() == coord._bias_state == bias
    assert coord._store.get_shademap_state() == coord._shademap_state == shade
    assert coord._store.get_quantile_state() == coord._quantile_state == quantile

    coord._site = replace(coord._site, planes=(first, second), ac_actual_entity=None)
    coord.async_check_actual_channels()
    assert key not in repairs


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
