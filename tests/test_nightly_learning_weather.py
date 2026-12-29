"""Regression cases for evidence that cannot label a full learning hour."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("homeassistant")

from custom_components.balcony_solar_forecast.core import clearsky, solpos  # noqa: E402
from custom_components.balcony_solar_forecast.core.types import (  # noqa: E402
    HorizonRow,
    IssuedSnapshot,
    WeatherSeries,
    WeatherSlot,
)
from tests.helpers.coordinator import _make_coordinator  # noqa: E402


async def _publish(coord, hour, *, snow_depth_m=0.0, cloud_transition=False, winter_ghi=None):
    slots = []
    for index in range(4):
        start = hour + timedelta(minutes=15 * index)
        if winter_ghi is not None:
            ghi = winter_ghi[index]
            slots.append(WeatherSlot(start, ghi, 0, ghi, 5, cloud_low=97, visibility_m=4000))
            continue
        mid = start + timedelta(minutes=7.5)
        _, elevation = solpos.sun_position(mid, coord._site.latitude, coord._site.longitude)
        ghi = clearsky.haurwitz_ghi(elevation)
        snow = snow_depth_m if index == 1 else 0.0
        if cloud_transition and index == 0:
            slots.append(WeatherSlot(start, ghi * 0.05, 0, ghi * 0.05, 20))
        else:
            slots.append(WeatherSlot(start, ghi, 700, ghi * 0.2, 20, snow_depth_m=snow))
    start_of_day = hour.replace(hour=0)
    test_slots = {slot.start: slot for slot in slots}
    starts = [start_of_day + timedelta(minutes=15 * index) for index in range(96)]
    weather = WeatherSeries(tuple(
        test_slots.get(start, WeatherSlot(start, 0, 0, 0, 20)) for start in starts
    ))
    now = hour.replace(hour=0)
    generation = await coord._compute(weather, now)
    result = generation.result
    coord._generation = generation
    coord.data = coord._build_data(result, result.hourly_wh, now, "fresh", timedelta(), generation=generation)
    coord.data["issued_at"] = now.isoformat()
    await coord._snapshot_issued(hour.date())
    iso, hkey = hour.date().isoformat(), hour.isoformat()
    raw = IssuedSnapshot.from_dict(coord._store.issued[iso])
    hourly = {name: {hkey: wh.raw_wh[hkey] * (0.9 if snow_depth_m else 1)}
              for name, wh in raw.per_plane.items()}
    coord._store.hourly_actuals[iso] = hourly
    actuals = {name: hours[hkey] for name, hours in hourly.items()}
    return iso, actuals


@pytest.mark.parametrize(("ghi", "regime", "trains"), [
    ((200, 200, 200, 200), "low_cloud_breaks", True),
    ((25, 200, 200, 25), "changing", False),
])
async def test_winter_breaks_gate_both_learners_with_constant_hourly_context(ghi, regime, trains):
    coord = _make_coordinator()
    hour = datetime(2026, 12, 16, 11, tzinfo=UTC)
    iso, actuals = await _publish(coord, hour, winter_ghi=ghi)
    raw = coord._store.issued[iso]
    key = hour.isoformat()
    assert raw["cloud_class_by_hour"][key] == "fog"
    assert raw["forecast_regime_by_hour"][key] == regime
    assert raw["raw_hourly_wh"][key] > 0
    coord._train_day_ahead(iso, raw, actuals)
    coord._train_quantiles_day(hour.date())
    assert bool(coord._bias_state.cells) is trains
    assert bool(coord._quantile_state.bins) is trains


async def test_horizon_crossing_cannot_train_a_fully_shaded_solar_bin():
    coord = _make_coordinator()
    # The first three quarter-hour midpoints and the hour midpoint are
    # below 5.2 degrees. Only the last quarter-hour has a direct beam.
    plane = replace(coord._site.planes[0], horizon=(HorizonRow(0, 5.2, 0),))
    coord._site = replace(coord._site, planes=(plane,))
    hour = datetime(2026, 12, 12, 7, tzinfo=UTC)
    iso, actuals = await _publish(coord, hour)
    coord._train_shademap(iso, coord._store.issued[iso], actuals)
    assert not coord._shademap_state.channels


async def test_snow_evidence_blocks_geometry_but_allows_weather_correction():
    coord = _make_coordinator()
    hour = datetime(2026, 7, 1, 11, tzinfo=UTC)
    iso, actuals = await _publish(coord, hour, snow_depth_m=0.05)

    coord._train_shademap(iso, coord._store.issued[iso], actuals)
    coord._train_day_ahead(iso, coord._store.issued[iso], actuals)
    coord._train_quantiles_day(hour.date())
    assert not coord._shademap_state.channels
    assert coord._bias_state.cells
    assert coord._quantile_state.bins


@pytest.mark.parametrize("layer", ["bias", "bias_daily", "quantiles"])
async def test_cloud_transition_does_not_label_an_hour_with_its_first_slot(layer):
    coord = _make_coordinator()
    hour = datetime(2026, 7, 1, 11, tzinfo=UTC)
    iso, actuals = await _publish(coord, hour, cloud_transition=True)

    if layer == "bias":
        coord._train_day_ahead(iso, coord._store.issued[iso], actuals)
        assert not coord._bias_state.cells
    elif layer == "bias_daily":
        coord._store.hourly_actuals.clear()
        # A second, homogeneous hour cannot receive a share of the inseparable
        # daily label when a transition hour also has positive forecast energy.
        following = (hour + timedelta(hours=1)).isoformat()
        coord._store.issued[iso]["raw_hourly_wh"][following] = 100
        coord._train_day_ahead(iso, coord._store.issued[iso], actuals)
        assert not coord._bias_state.cells
    else:
        coord._train_quantiles_day(hour.date())
        assert not coord._quantile_state.bins


async def test_solar_day_part_transition_has_no_single_quantile_label():
    coord = _make_coordinator()
    # In early July at 12.2° E the local solar morning ends during 09 UTC.
    hour = datetime(2026, 7, 1, 9, tzinfo=UTC)
    await _publish(coord, hour)
    coord._train_quantiles_day(hour.date())
    assert not coord._quantile_state.bins


async def test_cloud_transition_keeps_energy_dominant_class_for_diagnostics():
    coord = _make_coordinator()
    hour = datetime(2026, 7, 1, 11, tzinfo=UTC)
    iso, _ = await _publish(coord, hour, cloud_transition=True)
    raw = coord._store.issued[iso]
    assert raw['cloud_class_by_hour'].get(hour.isoformat()) == 'clear'
    snapshot = IssuedSnapshot.from_dict(raw)
    assert coord._dominant_weather_class(snapshot, iso) == 'clear'
