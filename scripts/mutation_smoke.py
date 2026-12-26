#!/usr/bin/env python3
"""Check that targeted tests reject semantic mutations in a temporary copy."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = Path("custom_components/balcony_solar_forecast")


class Mutation(NamedTuple):
    name: str
    file: str
    before: str
    after: str
    test: str


CASES = (
    Mutation(
        "group-clamp", "core/electrical.py",
        "if total <= limit or total <= 0.0:",
        "if total > limit or total <= 0.0:",
        "tests/core/test_electrical.py::test_clamp_two_430w_modules_cannot_exceed_800",
    ),
    Mutation(
        "stale-label", "_glue_util.py",
        "if age > LABEL_FROZEN_STALE_SECONDS:",
        "if age < 0:",
        "tests/test_coordinator_learning.py::test_usable_power_rejects_frozen_stale_sensor",
    ),
    Mutation(
        "catchup-gap", "_nightly.py",
        "return [latest - timedelta(days=offset)\n"
        "            for offset in reversed(range(NIGHTLY_CATCHUP_MAX_DAYS))]",
        "return [latest]",
        "tests/test_review_orchestration.py::test_nightly_retries_older_gap_after_newer_actuals_were_recorded",
    ),
    Mutation(
        "recorder-dimension", "_actuals.py",
        '        elif (entry[1].get("unit_class") not in (None, PowerConverter.UNIT_CLASS)\n'
        '              or entry[1].get("unit_of_measurement") not in PowerConverter.VALID_UNITS):\n'
        '            reason = "not_power"\n',
        "",
        "tests/test_mutation_contracts.py::test_recorder_power_query_excludes_foreign_dimensions",
    ),
    Mutation(
        "import-schema", "store.py",
        "if type(schema) is not int or schema != BOOTSTRAP_SCHEMA_VERSION:",
        "if type(schema) is not int:",
        "tests/test_store_v2.py::test_bootstrap_rejects_wrong_schema",
    ),
    Mutation(
        "issue-time-grid", "_scoreboard_glue.py",
        "return start <= first < edge_end and not (first - start) % timedelta(minutes=SLOT_MINUTES)",
        "return start <= first < edge_end",
        "tests/test_review_issue_history.py::test_issued_leading_edge_requires_evidence_before_first_score[off_grid]",
    ),
    Mutation(
        "learner-admin", "_services.py",
        "async_register_admin_service(\n            hass,\n            DOMAIN,\n            SERVICE_ROLLBACK_LEARNERS,",
        "hass.services.async_register(\n            DOMAIN,\n            SERVICE_ROLLBACK_LEARNERS,",
        "tests/test_review_ha_persistence.py::test_dashboard_service_registers_through_ha_admin_helper",
    ),
)


def mutate(source: str, case: Mutation) -> str:
    if source.count(case.before) != 1:
        raise ValueError(f"{case.name}: expected a single mutation site in {case.file}")
    result = source.replace(case.before, case.after, 1)
    compile(result, case.file, "exec")
    return result


def run_tests(root: Path, targets: list[str], report: Path) -> subprocess.CompletedProcess[str]:
    report.unlink(missing_ok=True)
    return subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:homeassistant",
         *targets, "--junitxml", str(report)], cwd=root, text=True, capture_output=True,
        timeout=120,
    )


def test_results(report: Path) -> list[ET.Element]:
    try:
        return ET.parse(report).findall(".//testcase")
    except (OSError, ET.ParseError):
        return []


def semantic_failure(results: list[ET.Element]) -> bool:
    if len(results) != 1:
        return False
    case, = results
    failure = case.find("failure")
    return failure is not None and case.find("error") is None and (
        "AssertionError" in (failure.text or "")
        or failure.get("message", "").startswith(("assert ", "Failed: DID NOT RAISE "))
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="bsf-mutations-") as tmp:
        root = Path(tmp)
        for name in ("custom_components", "tests", "scripts"):
            shutil.copytree(ROOT / name, root / name,
                            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        shutil.copy2(ROOT / "pyproject.toml", root / "pyproject.toml")
        report = root / "result.xml"
        baseline = run_tests(root, [case.test for case in CASES], report)
        results = test_results(report)
        outcome_tags = {"failure", "error", "skipped"}
        failed = any(child.tag in outcome_tags for case in results for child in case)
        if baseline.returncode or len(results) != len(CASES) or failed:
            print("Mutation baseline failed:\n" + baseline.stdout + baseline.stderr)
            return 1
        for case in CASES:
            path = root / COMPONENT / case.file
            original = path.read_text(encoding="utf-8")
            path.write_text(mutate(original, case), encoding="utf-8")
            try:
                result = run_tests(root, [case.test], report)
            finally:
                path.write_text(original, encoding="utf-8")
            if result.returncode != 1 or not semantic_failure(test_results(report)):
                print(f"Mutation {case.name} survived or failed non-semantically:\n"
                      + result.stdout + result.stderr)
                return 1
            print(f"Killed {case.name}: {case.test}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
