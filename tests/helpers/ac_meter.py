"""Fakes for configured AC measurement and day projection."""

from types import SimpleNamespace


def configured_ac_meter(zone="UTC"):
    return SimpleNamespace(
        hass=SimpleNamespace(config=SimpleNamespace(time_zone=zone)),
        _site=SimpleNamespace(ac_actual_entity="sensor.net", ac_actual_invert=True, latitude=0.0, longitude=180.0),
        _ac_comparison_source=lambda: "configured", entry=SimpleNamespace(entry_id="x"),
    )
