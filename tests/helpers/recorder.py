"""Portable Recorder fixtures for metadata and interval power statistics."""
from datetime import timedelta


def power_metadata(_hass, *, statistic_ids):
    from homeassistant.components.recorder.models import StatisticMeanType

    return {
        entity: (index, {"mean_type": StatisticMeanType.ARITHMETIC,
                         "unit_class": "power", "unit_of_measurement": "W"})
        for index, entity in enumerate(sorted(statistic_ids))
    }


def _patch_day_statistics(monkeypatch, read):
    from homeassistant.components import recorder
    from homeassistant.components.recorder import statistics

    class Recorder:
        async def async_add_executor_job(self, target):
            return target()

    monkeypatch.setattr(recorder, "get_instance", lambda _: Recorder())
    monkeypatch.setattr(statistics, "get_metadata", power_metadata)
    monkeypatch.setattr(statistics, "statistics_during_period", read)


def _five_minute_rows(start, watts):
    return [
        {"start": (start + timedelta(minutes=index * 5)).timestamp(),
         "min": watts - 5, "mean": watts, "max": watts + 5}
        for index in range(12)
    ]
