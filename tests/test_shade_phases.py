"""A wall crossing can affect M4 and M8 at different times on the same day."""

from datetime import UTC, datetime, timedelta

import pytest

from scripts.validation.shade_phases import compare_shade_phases


def _trial():
    day = datetime(2026, 6, 21, tzinfo=UTC)
    bundle = {
        "schema_version": 1, "timezone": "Europe/Berlin", "basis": "DC",
        "models": ["published", "trial"], "development_end": "2026-06-19",
        "selection_end": "2026-06-20", "panels": {},
    }
    for module, shift in (("M4", 0), ("M8", 15)):
        plan, records = [], []
        for i, phase in enumerate(("onset", "transition", "blocked")):
            start = day + timedelta(hours=12, minutes=shift + i*15)
            end = start + timedelta(minutes=15)
            target = {"target_start": start.isoformat(), "target_end": end.isoformat()}
            plan.append({**target, "shade_phase": phase, "declared_at": (day-timedelta(days=1)).isoformat()})
            records.append({
                **target, "issued_at": day.isoformat(), "available_at": day.isoformat(),
                "actual_available_at": end.isoformat(), "actual_wh": 50-i*20,
                "forecasts": {"published": 40, "trial": 48-i*20+shift},
                "regime": {"forecast_weather": "clear", "shade_phase": "clear"},
            })
        bundle["panels"][module] = {"planned_targets": plan, "records": records}
    return bundle


def test_separate_predeclared_phases_and_weather_for_both_panels():
    report = compare_shade_phases(_trial())
    assert report["activation"] == "never_automatic"
    for name, bias in (("M4", -2), ("M8", 13)):
        panel = report["panels"][name]
        assert panel["complete_days"] == 1
        assert panel["phases"]["clear"] is None
        for phase, error in (("onset", -10), ("transition", 10), ("blocked", 30)):
            scores = panel["phases"][phase]
            assert scores["published"]["bias_wh"] == error
            assert scores["trial"]["bias_wh"] == bias
        assert panel["weather"]["clear"]["published"]["n"] == 3
        assert panel["screening"]["trial"]["status"] == "insufficient_days"


@pytest.mark.parametrize("reason", ["missing", "invalid_weather", "incomplete_trial"])
def test_one_missing_quarter_excludes_that_panels_day(reason):
    bundle = _trial()
    records = bundle["panels"]["M4"]["records"]
    if reason == "missing":
        records.pop(1)
    elif reason == "invalid_weather":
        records[1]["quality"] = "invalid_weather"
    else:
        records[1]["forecasts"]["trial"] = None
    panels = compare_shade_phases(bundle)["panels"]
    assert panels["M8"]["complete_days"] == 1
    assert panels["M4"]["complete_days"] == 0
    assert not any(panels["M4"]["phases"].values())


@pytest.mark.parametrize("bad", ["wrong_basis", "late", "unplanned", "invalid_phase", "duplicate"])
def test_rejects_relabelled_timelines(bad):
    bundle = _trial()
    plan = bundle["panels"]["M4"]["planned_targets"]
    if bad == "wrong_basis":
        bundle["basis"] = "AC"
    elif bad == "late":
        plan[0]["declared_at"] = "2026-06-21T11:59:00Z"
    elif bad == "unplanned":
        plan.pop()
    elif bad == "invalid_phase":
        plan[0]["shade_phase"] = "night"
    else:
        plan.append(plan[0])
    with pytest.raises(ValueError):
        compare_shade_phases(bundle)
