"""Run the complete local pre-PR checks and retain evidence for this invocation."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import TextIO

from scripts.test_benchmark import PYTEST_SELECTION_ENV, checkout_fingerprint
from scripts.test_selection import GEOMETRY, ROOT
from scripts.test_timing import write_report


@dataclass(frozen=True)
class Check:
    name: str
    args: tuple[str, ...] = ()
    blocked: str | None = None


def build_checks(
    root: Path, artifacts: Path, *, has_node: bool, linux: bool, has_ha: bool,
) -> list[Check]:
    def pytest(name: str, *args: str) -> Check:
        return Check(name, (
            "-m", "scripts.test_timing", name, "pytest", "-p", "no:homeassistant",
            "-o", f"cache_dir={artifacts / name / 'pytest-cache'}", *args,
        ))

    has_geometry = (root / GEOMETRY).is_file()
    ignore = ("--ignore=" + GEOMETRY,) if has_geometry else ()
    checks = [
        pytest(
            "pr", "tests", "--ignore=tests/integration", *ignore,
            "--cov=custom_components/balcony_solar_forecast", "--cov-branch",
            "--cov-report=term-missing", f"--cov-report=json:{artifacts / 'coverage.json'}",
        ),
    ]
    if has_geometry:
        checks.append(pytest("pr-geometry", GEOMETRY))
    if linux and has_ha:
        checks.append(pytest("pr-ha", "--confcutdir=tests/integration", "tests/integration"))
    else:
        checks.append(Check("pr-ha", blocked="HA-Lifecycle benötigt Linux und Home Assistant."))
    if not has_node:
        checks.append(Check("node", blocked="Node fehlt für die Kartenprüfungen."))
    checks.extend((
        Check("ruff", ("-m", "ruff", "check", ".", "--cache-dir", str(artifacts / "ruff-cache"))),
        Check("mypy", ("-m", "mypy")),
        Check("mypy-baseline", ("-m", "scripts.check_mypy_baseline")),
        Check("core-imports", ("-m", "scripts.check_core_imports")),
    ))
    return checks


def run_check(check: Check, root: Path, artifacts: Path) -> dict:
    started = time.perf_counter()
    log = artifacts / f"{check.name}.log"
    code = None
    status = "blocked"
    with log.open("w", encoding="utf-8") as stream:
        if check.blocked:
            print(check.blocked, file=stream)
        else:
            command = [sys.executable, *check.args]
            print(subprocess.list2cmdline(command), file=stream, flush=True)
            # Keep the suite and plugin selection from the project and command.
            env = {key: value for key, value in os.environ.items() if key not in PYTEST_SELECTION_ENV}
            env.update(
                BSF_TEST_REPORTS_DIR=str(artifacts),
                COVERAGE_FILE=str(artifacts / f"{check.name}.coverage"),
                # Each run starts fresh. Avoid writing large HA type caches
                # that neither this run nor a later one would reuse.
                MYPY_CACHE_DIR=os.devnull,
                PYTHONIOENCODING="utf-8",
            )
            try:
                code = subprocess.run(
                    command, cwd=root, env=env, stdout=stream, stderr=subprocess.STDOUT,
                    check=False,
                ).returncode
            except OSError as error:
                print(error, file=stream)
            status = "passed" if code == 0 else "failed"
    result = {
        "status": status, "exit_code": code, "wall_seconds": time.perf_counter() - started,
        "log": log.name,
    }
    timing = artifacts / f"{check.name}.json"
    if timing.is_file():
        result["timing"] = timing.name
    return result


def run_checks(root: Path, artifacts: Path, checks: list[Check]) -> dict:
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {check.name: pool.submit(run_check, check, root, artifacts) for check in checks}
        results = {name: future.result() for name, future in futures.items()}

    # The statement gate can only consume the portable suite's new branch
    # coverage report in this run's private output directory.
    gate = Check(
        "statement-coverage", ("-m", "scripts.check_statement_coverage", str(artifacts / "coverage.json")),
        blocked="Die portable Suite ist nicht erfolgreich." if results["pr"]["status"] != "passed" else None,
    )
    results[gate.name] = run_check(gate, root, artifacts)
    return results


def capture_checkout(root: Path, log: TextIO, label: str) -> tuple[str | None, float]:
    started = time.perf_counter()
    fingerprint = None
    try:
        fingerprint = checkout_fingerprint(root)
        print(f"{label}: {fingerprint}", file=log)
    except (OSError, subprocess.SubprocessError) as err:
        print(f"{label}: Prüfstand konnte nicht erfasst werden: {err}", file=log)
    return fingerprint, time.perf_counter() - started


def run_profile(root: Path, artifacts: Path, checks: list[Check]) -> dict:
    started = time.perf_counter()
    log = artifacts / "checkout.log"
    with log.open("w", encoding="utf-8") as stream:
        before, elapsed_before = capture_checkout(root, stream, "Vor den Prüfungen")
        results = run_checks(root, artifacts, checks) if before is not None else {}
        after, elapsed_after = (
            capture_checkout(root, stream, "Nach den Prüfungen") if before is not None else (None, 0.0)
        )
        unchanged = before is not None and before == after
        if after is not None and not unchanged:
            print("Der Prüfstand hat sich während der Prüfungen geändert.", file=stream)
    results["checkout"] = {
        "status": "passed" if unchanged else "failed",
        "before": before,
        "after": after,
        "wall_seconds": elapsed_before + elapsed_after,
        "log": log.name,
    }
    summary = {
        "profile": "pr", "wall_seconds": time.perf_counter() - started,
        "success": all(result["status"] == "passed" for result in results.values()),
        "checks": results,
    }
    write_report(artifacts / "summary.json", summary)
    return summary


def main() -> int:
    base = ROOT / ".codex-artifacts/test-runs"
    base.mkdir(parents=True, exist_ok=True)
    artifacts = Path(tempfile.mkdtemp(prefix="pr-", dir=base))
    checks = build_checks(
        ROOT, artifacts, has_node=shutil.which("node") is not None, linux=platform.system() == "Linux",
        has_ha=find_spec("homeassistant") is not None,
    )
    summary = run_profile(ROOT, artifacts, checks)
    for name, result in summary["checks"].items():
        print(f"{name} · {result['status']} · {result['wall_seconds']:.2f} s")
    print(f"Prüfprotokolle · {artifacts / 'summary.json'}")
    return 0 if summary["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
