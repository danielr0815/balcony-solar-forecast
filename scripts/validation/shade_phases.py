"""Compare module forecasts against an independent, frozen shade timetable."""

from __future__ import annotations

from .replay_benchmark import compare, timestamp

_PHASES = ("clear", "onset", "transition", "blocked")


def compare_shade_phases(bundle: dict) -> dict:
    """Keep M4 and M8 separate even when their target times coincide.

    Each panel supplies the normal benchmark records and predeclared targets
    with phase labels. Splitting a measured hour after seeing its error or
    inferring the shade transition from one candidate would bias that test.
    """
    if bundle.get("basis") != "DC" or set(bundle.get("panels", {})) != {"M4", "M8"}:
        raise ValueError("Provide separate M4 and M8 DC curves")
    result = {"basis": "DC", "activation": "never_automatic", "panels": {}}
    common = {k: v for k, v in bundle.items() if k != "panels"}
    for module, data in bundle["panels"].items():
        plan = data["planned_targets"]
        phases = {}
        for target in plan:
            key = timestamp(target["target_start"]), timestamp(target["target_end"])
            phase = target["shade_phase"]
            if phase not in _PHASES or key in phases or timestamp(target["declared_at"]) > key[0]:
                raise ValueError("Invalid, duplicated or late shade phase")
            phases[key] = (phase, timestamp(target["declared_at"]))

        records = []
        for record in data["records"]:
            key = timestamp(record["target_start"]), timestamp(record["target_end"])
            if key not in phases:
                raise ValueError("Unplanned module interval")
            phase, declared = phases[key]
            if declared > timestamp(record["issued_at"]):
                raise ValueError("Declare the shade timetable before issue")
            regime = {**record.get("regime", {}), "module_group": module, "shade_phase": phase}
            records.append({**record, "regime": regime})

        report = compare({**common, "records": records, "planned_targets": plan})
        evidence = report["test_comparison_evidence"]
        scored = evidence["strata"].get("shade_phase", {})
        result["panels"][module] = {
            "planned_days": evidence["planned_local_days"],
            "complete_days": evidence["complete_local_days"],
            "phases": {phase: scored.get(phase) for phase in _PHASES},
            "screening": report["test_comparisons"],
            "weather": evidence["strata"].get("forecast_weather", {}),
        }
    return result
