"""HA can return non-power values unchanged even if watts were requested."""
from datetime import date
from types import SimpleNamespace

import pytest

from scripts import backfill


class _Socket:
    def __init__(self, unit, mean):
        self.frames = [{"type": "auth_required"}, {"type": "auth_ok"}]
        self.meta = {"statistic_id": "sensor.p", "statistics_unit_of_measurement": unit,
                     "mean_type": mean}
        self.reads = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def receive_json(self):
        return self.frames.pop(0)

    async def send_json(self, msg):
        if msg["type"] == "auth":
            return
        if msg["type"] == "recorder/get_statistics_metadata":
            assert msg["statistic_ids"] == ["sensor.p"]
            result = [self.meta]
        else:
            assert msg["units"] == {"power": "W"}
            self.reads += 1
            result = {"sensor.p": [{"start": "2026-03-01T10:00:00+00:00", "mean": 30}]}
        self.frames.append({"id": msg["id"], "type": "result", "success": True, "result": result})


@pytest.mark.parametrize(("unit", "mean", "usable"), [
    ("W", 1, True), ("kW", 1, True), ("°C", 1, False), ("A", 1, False),
    ("Wh", 1, False), ("W", 2, False), ("W", 0, False),
])
async def test_cli_power_requires_arithmetic_power(unit, mean, usable):
    ws = _Socket(unit, mean)
    data = await backfill.fetch_lts_hourly(
        SimpleNamespace(ws_connect=lambda *a, **kw: ws),
        ha_url="http://example.test", token="dummy", statistic_ids=["sensor.p"],
        start=date(2026, 3, 1), end=date(2026, 3, 1),
    )
    assert ws.reads == int(usable)
    assert list(data["sensor.p"].values()) == ([30] if usable else [])


def test_cli_normalizes_meter_ids_before_pairing():
    site = SimpleNamespace(planes=[SimpleNamespace(actual_entity="sensor.P", name="P")])
    assert backfill._entity_to_channel_actuals(site, {"sensor.p": {"t": 37}}) == {"P": {"t": 37}}


@pytest.mark.parametrize("role", ["DC", "AC"])
async def test_cli_rejects_repeated_sensor_before_network(monkeypatch, role):
    site = SimpleNamespace(planes=[SimpleNamespace(actual_entity="sensor.P", name="P")],
                           ac_actual_entity="sensor.p" if role == "AC" else None)
    if role == "DC":
        site.planes.append(SimpleNamespace(actual_entity="sensor.p", name="Q"))
    monkeypatch.setattr(backfill, "load_site", lambda _: site)
    monkeypatch.setattr(backfill.horizon, "sky_view_factor", lambda *_: 1.0)

    async def no_request(*args, **kwargs):
        pytest.fail("A physical sensor cannot be counted twice")

    monkeypatch.setattr(backfill, "fetch_weather_range", no_request)
    options = SimpleNamespace(site="site.json", use_default_site=False, start="2026-03-01", end="2026-03-01")
    assert await backfill.run_backfill(options) == 2
