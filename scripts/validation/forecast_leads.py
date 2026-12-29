"""Audit up to 365 closed days of private review_forecast_leads exports, offline.

Each forecast competes on the same UTC quarters as the alternatives. This is
descriptive evidence, not a release decision or a simulation of retraining.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

from .experiment_candidates import persistence_candidate
from .model_contract_impact import kernel
from .replay_benchmark import metrics


@cache
def _modules():
    types, *_ = kernel(Path(__file__).resolve().parents[2])
    return (importlib.import_module(types.__package__ + ".lead_archive"),
            importlib.import_module(types.__package__ + ".lead_time"))


def _pairs(days):
    """For the short horizon compare on one common, causal panel cohort."""
    pairs = defaultdict(lambda: defaultdict(list))
    for day in days:
        for issue in day["issues"].values():
            features = issue["features"]
            if not features or features["sum_ratio"] is None:
                continue
            issued = datetime.fromisoformat(issue["issued_at"])
            for lead, point in issue["targets"].items():
                actual = day["actual_wh"].get(point["start"])
                if actual is None or int(lead) >= 120:
                    continue
                minutes = (datetime.fromisoformat(point["start"]) - issued).total_seconds() / 60
                result = pairs[lead]
                result["served"].append((point["served_wh"], actual))
                for name in ("sum", "panel", "panel_weather"):
                    value = persistence_candidate(
                        slow_theta_wh=point["day_ahead_wh"],
                        ratio=features["sum_ratio" if name == "sum" else "panel_ratio"],
                        horizon_minutes=minutes,
                        feature_end=datetime.fromisoformat(features["feature_end"]),
                        feature_available_at=datetime.fromisoformat(features["feature_available_at"]),
                        issued_at=issued, weather_class=point["cloud"] if name == "panel_weather" else None,
                    )
                    result[name].append((value, actual))
    return {lead: {name: metrics(rows) for name, rows in variants.items()}
            for lead, variants in pairs.items()}


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate evidence field")
    return result


def audit(folder: Path, start: date, end: date) -> dict:
    """Group by immutable version/configuration/meter identities before aggregation."""
    span = (end - start).days + 1
    if not 1 <= span <= 365:
        raise ValueError("Choose between 1 and 365 consecutive local days")
    now = datetime.now(UTC)
    # Even absent files cannot describe a day still open everywhere.
    if end >= (now + timedelta(hours=14)).date():
        raise ValueError("Expected a closed period")
    archive, leads = _modules()
    grouped = defaultdict(dict)
    missing = []
    hashes = {}
    for offset in range(span):
        iso = (start + timedelta(days=offset)).isoformat()
        file = folder / (iso + ".json")
        if not file.exists():
            missing.append(iso)
            continue
        data = file.read_bytes()
        hashes[iso] = hashlib.sha256(data).hexdigest()
        response = json.loads(data, object_pairs_hook=_unique)
        item = response.get("result", response) if isinstance(response, dict) else None
        if not isinstance(item, dict) or item.get("date") != iso:
            raise ValueError(f"Incorrect target date in {iso}")
        if item.get("status") == "missing_capture" and "evidence" not in item:
            missing.append(iso)
            continue
        envelope = {"value": item.get("evidence"), "checksum": item.get("checksum")}
        if (type(item.get("schema_version")) is not int or item["schema_version"] != 1
                or not archive.restore({iso: envelope})):
            raise ValueError(f"Invalid evidence for {iso}")
        day = envelope["value"]
        if end >= now.astimezone(ZoneInfo(day["identity"]["zone"])).date():
            raise ValueError(f"Open period in the time zone of {iso}")
        if day["status"] != item.get("status"):
            raise ValueError(f"Conflicting status for {iso}")
        grouped[tuple(sorted(day["identity"].items()))][iso] = day
    return {
        "start": start.isoformat(), "end": end.isoformat(), "planned_days": span,
        "missing_days": missing, "input_sha256": hashes, "assessment": "descriptive_only",
        "series": [{
            "identity": dict(identity), "days": {k: v["status"] for k, v in group.items()},
            "summary": leads.summarize(group.values()), "persistence": _pairs(group.values()),
        } for identity, group in grouped.items()],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.start, args.end), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
