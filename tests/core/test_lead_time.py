"""Known-energy examples for passive forecast evaluation."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from balcony_solar_forecast.core import lead_time as leads


def test_cutoff_obeys_real_utc_in_both_autumn_hours():
    tz = ZoneInfo("Europe/Berlin")
    t = datetime(2026, 10, 25, 2, 15, tzinfo=tz)
    assert leads.cutoff(t) == datetime(2026, 10, 25, 0, 15, tzinfo=UTC)
    assert leads.cutoff(t.replace(fold=1)) == datetime(2026, 10, 25, 1, 15, tzinfo=UTC)
    assert leads.cutoff(t + timedelta(microseconds=1)).minute == 30


@pytest.mark.parametrize(("day", "slots"), [(date(2026, 3, 29), 92), (date(2026, 10, 25), 100)])
def test_daylight_plan_uses_real_local_midnights(monkeypatch, day, slots):
    monkeypatch.setattr(leads, "sun_position", lambda *args: (90, 12))
    plan = leads.planned_starts(day, ZoneInfo("Europe/Berlin"), 0, 0)
    assert len(set(plan)) == slots
    assert all(datetime.fromisoformat(k).astimezone(ZoneInfo("Europe/Berlin")).date() == day for k in plan)
    monkeypatch.setattr(leads, "sun_position", lambda *args: (90, 0))
    assert leads.planned_starts(day, UTC, 0, 0) == []


def test_interval_requires_every_port_and_every_five_minute_sample():
    h = datetime(2026, 7, 1, 10, tzinfo=UTC)
    stamp = h.isoformat()
    limits = {"a": 300, "b": 300}
    bins = {name: {h: {m: (w, w) for m in (0, 5, 10)}} for name, w in (("a", 0), ("b", 120))}
    assert leads.observed_energy([stamp], limits, bins) == {stamp: 30}
    assert leads.observed_energy([stamp], limits, {"b": bins["b"]}) == {}
    bins["a"][h][5] = None
    assert leads.observed_energy([stamp], limits, bins) == {}
    bins["a"][h][5] = (1, 301)
    assert leads.observed_energy([stamp], limits, bins) == {}


def test_paired_skill_uses_the_intersection_and_keeps_real_zero():
    def point(start, value):
        return {"start": start, "regime": "low_cloud", "raw_wh": 120,
                "day_ahead_wh": 100, "served_wh": value}
    issues = {str(n): {"targets": {str(n): point("a", 70)}} for n in leads.LEADS}
    issues["extra"] = {"targets": {"15": point("b", 20)}}
    data = {"planned": ["a", "b", "c"], "actual_wh": {"a": 80, "b": 0}, "issues": issues}
    report = leads.summarize([data])
    assert (report["planned"], report["measured"]) == (3, 2)
    near = report["leads"]["15"]
    assert near["coverage_pct"] == 66.67
    assert near["served_wh"] == {"mae_wh": 15, "bias_wh": 5, "wape_pct": 37.5}
    assert near["common_targets"]["served_wh"]["mae_wh"] == 10
    assert near["common_targets"]["day_ahead_wh"]["mae_wh"] == 20
    assert near["by_forecast_regime"]["low_cloud"]["raw_wh"]["bias_wh"] == 80
    assert report["leads"]["1440"]["matched"] == 1
    data["actual_wh"] = {"b": 0}
    only_zero = leads.summarize([data])["leads"]
    assert only_zero["15"]["served_wh"]["wape_pct"] is None
    assert only_zero["60"]["served_wh"]["mae_wh"] is None
