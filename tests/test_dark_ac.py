"""Non-solar power on a shared AC path must not become solar evidence."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.balcony_solar_forecast import _day_projection
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _five_minute_rows, _patch_day_statistics

_START = datetime(2026, 12, 28, tzinfo=UTC)


@pytest.mark.parametrize("invert", [True, False])
@pytest.mark.parametrize(("offset", "reject"), [(15, True), (30, True), (14.99, False), (-30, False)])
async def test_dark_ac_blocks_projection_and_calibration(monkeypatch, invert, offset, reject):
    coord = _make_coordinator()
    coord._site = SimpleNamespace(
        ac_actual_entity="sensor.net", ac_actual_invert=invert, latitude=51.0, longitude=10.0,
    )
    coord.hass.config.time_zone = "UTC"
    rows = _five_minute_rows(_START, 0)
    # Activity after issue, so a pre-issue check cannot detect it.
    rows += _five_minute_rows(_START + timedelta(hours=4), -offset if invert else offset)
    _patch_day_statistics(monkeypatch, lambda *_: {"sensor.net": rows})
    night = await coord._async_read_ac_actuals(_START.date())
    assert bool(night) is not reject
    if night:
        assert night[(_START + timedelta(hours=4)).isoformat()] == pytest.approx(offset)

    rows.extend(row for hour in range(1, 4)
                for row in _five_minute_rows(_START + timedelta(hours=hour), 0))
    reason = {}
    prefix = await _day_projection.prefix(coord, _START + timedelta(hours=5), "fresh", diagnostic=reason)
    assert (prefix is None) == reject
    if reject:
        assert reason["status"] == "unexpected_dark_ac"
        # An unrelated gap does not hide a proven non-solar signal.
        rows.pop(0)
        reason.clear()
        assert await _day_projection.prefix(coord, _START + timedelta(hours=5), "fresh", diagnostic=reason) is None
        assert reason["status"] == "unexpected_dark_ac"
    else:
        assert prefix[-1] == pytest.approx(offset)


@pytest.mark.parametrize(("minutes", "watts", "expected"), [
    ([55, 60, 65], 15, True),
    ([55, 60], 100, False),
    ([50, 55, 65], 30, False),
    ([710, 715, 720], 100, False),
    ([55, 60, 65, 65], 30, False),
])
def test_dark_ac_requires_adjacent_closed_unique_bins(minutes, watts, expected):
    from custom_components.balcony_solar_forecast import _actuals

    site = SimpleNamespace(latitude=51.0, longitude=10.0, ac_actual_invert=False)
    rows = [_five_minute_rows(_START + timedelta(minutes=m), watts)[0] for m in minutes]
    bins = _actuals._five_minute_buckets(rows[::-1], signed=True)
    assert _actuals.unexpected_dark_ac(bins, site, _START, _START + timedelta(days=1)) is expected
    assert not _actuals.unexpected_dark_ac(bins, site, _START, _START + timedelta(minutes=69))


async def test_local_midnight_before_first_whole_utc_hour(monkeypatch):
    from zoneinfo import ZoneInfo

    from custom_components.balcony_solar_forecast import _actuals

    tz = ZoneInfo("Asia/Kolkata")
    site = SimpleNamespace(latitude=22.6, longitude=88.4, ac_actual_invert=False)
    start = _START.replace(tzinfo=tz).astimezone(UTC)
    rows = _five_minute_rows(_START + timedelta(hours=6), 300)

    def query(_hass, begin, end, *_):
        return {"sensor.net": [r for r in rows if begin.timestamp() <= r["start"] < end.timestamp()]}

    _patch_day_statistics(monkeypatch, query)
    async def read():
        return await _actuals.async_read_ac_actuals(None, "sensor.net", _START.date(), tz, site=site)

    rows.extend(_five_minute_rows(start - timedelta(minutes=30), 0))
    assert list((await read()).values()) == [300]
    rows[19:22] = _five_minute_rows(start + timedelta(minutes=5), 30)[:3]
    assert await read() == {}
