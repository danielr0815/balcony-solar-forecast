"""Portable protection for the Recorder dimension check in the mutation smoke."""

from datetime import UTC, datetime, timedelta

from custom_components.balcony_solar_forecast._actuals import power_statistics


def test_recorder_power_query_excludes_foreign_dimensions(monkeypatch):
    from homeassistant.components.recorder import statistics
    from homeassistant.components.recorder.models import StatisticMeanType

    power, current, energy = "sensor.panel_power", "sensor.panel_current", "sensor.panel_energy"
    metadata = {
        entity: (index, {"unit_class": unit_class, "unit_of_measurement": unit,
                         "mean_type": StatisticMeanType.ARITHMETIC})
        for index, (entity, unit_class, unit) in enumerate((
            (power, "power", "W"), (current, "electric_current", "A"), (energy, None, "Wh"),
        ))
    }
    start = datetime(2026, 6, 24, 12, tzinfo=UTC)
    row = {"start": start.timestamp(), "mean": 150.0}
    queried = []

    def read(_hass, _start, _end, entities, _period, _units, _fields):
        queried.append(set(entities))
        # Recorder returns the foreign dimension as-is; plausible numbers alone
        # must not make these rows into power evidence.
        return {entity: [row] for entity in entities}

    monkeypatch.setattr(statistics, "get_metadata", lambda _hass, *, statistic_ids: {
        entity: metadata[entity] for entity in statistic_ids
    })
    monkeypatch.setattr(statistics, "statistics_during_period", read)

    rejected = {}
    actual = power_statistics(
        None, start, start + timedelta(minutes=5), set(metadata), fields={"mean"}, rejected_out=rejected,
    )
    assert actual == {power: [row]}
    assert queried == [{power}]
    assert rejected == {current: "not_power", energy: "not_power"}
