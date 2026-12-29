"""Measure local test profiles in fresh processes and retain the evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import median
from typing import NamedTuple

from scripts.test_selection import CONTRACTS, ROOT, SMOKE
from scripts.test_timing import worker_count

REPORTS = ROOT / ".codex-artifacts/test-runs/benchmark"
PYTEST = ("pytest", "-p", "no:homeassistant")
SCHEMA_VERSION = 2
PYTEST_SELECTION_ENV = {"PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD"}
SELECTION_ENV = {
    "EXPLAIN", "REQ", "FEATURE", "BASE", "TESTS", "CASE", "GROUP", "JOBS", "CI", *PYTEST_SELECTION_ENV,
}
# The local contract check consumes this input even though Git ignores it.
LOCAL_TRACEABILITY = b".codex-artifacts/traceability-local.csv"


class Profile(NamedTuple):
    args: tuple[str, ...]
    target_seconds: float | None = None
    needs_node: bool = False
    needs_ha: bool = False


PROFILES = {
    "req-lrn-0119": Profile(("scripts.test_impact", "--req", "REQ-LRN-0119"), 2),
    "req-eva-0056": Profile(("scripts.test_impact", "--req", "REQ-EVA-0056"), 4),
    "cards": Profile(("scripts.test_impact", "--feature", "cards"), 2, needs_node=True),
    "forecast": Profile(("scripts.test_impact", "--feature", "forecast"), 2),
    "smoke": Profile((*PYTEST, *SMOKE), 2),
    "contract": Profile(("scripts.test_timing", "contract", *PYTEST, *CONTRACTS), 2),
    "portable": Profile(("scripts.test_timing", "portable", *PYTEST, "tests", "--ignore=tests/integration"),
                        65, needs_node=True),
    "ha": Profile(("scripts.test_timing", "ha", *PYTEST, "--confcutdir=tests/integration", "tests/integration"),
                  30, needs_ha=True),
    "test-pr": Profile(("scripts.check_pr",), 90, needs_node=True, needs_ha=True),
}
DEFAULT_PROFILES = ("req-lrn-0119", "req-eva-0056", "cards", "forecast", "smoke", "contract")


def _git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)


def checkout_fingerprint(root: Path | None = None) -> str:
    """Include the current commit, staged metadata and local verification inputs."""
    root = ROOT if root is None else root
    digest = hashlib.sha256(_git(root, "rev-parse", "HEAD"))
    digest.update(_git(root, "ls-files", "--stage", "-z"))
    paths = set(_git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0"))
    paths.discard(b"")
    paths.add(LOCAL_TRACEABILITY)
    for path in sorted(paths):
        source = root / os.fsdecode(path)
        digest.update(path + b"\0")
        if source.is_symlink():
            digest.update(b"link\0" + os.fsencode(os.readlink(source)) + b"\0")
        if source.is_file():
            executable = source.stat().st_mode & 0o111 != 0
            digest.update(b"file\0" + bytes([executable]))
            digest.update(hashlib.sha256(source.read_bytes()).digest())
        else:
            digest.update(b"missing\0")
    return digest.hexdigest()


def _package(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def environment() -> dict:
    try:
        node = subprocess.check_output(["node", "--version"], text=True, timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        node = None
    with (ROOT / "custom_components/balcony_solar_forecast/manifest.json").open(encoding="utf-8") as manifest:
        integration = json.load(manifest)["version"]
    return {
        "system": platform.platform(),
        "machine": platform.machine(),
        "platform": sys.platform,
        "cpu_count": os.cpu_count(),
        "test_workers": worker_count("portable"),
        "pytest_xdist": _package("pytest-xdist"),
        "pytest_cov": _package("pytest-cov"),
        "coverage": _package("coverage"),
        "python": platform.python_version(),
        "pytest": _package("pytest"),
        "pytest_asyncio": _package("pytest-asyncio"),
        "homeassistant": _package("homeassistant"),
        "node": node,
        "integration": integration,
    }


def before_attempt() -> dict:
    try:
        load = os.getloadavg()
    except (AttributeError, OSError):
        load = None
    return {
        "load_average_1_5_15": load,
        "pytest_cache_present": (ROOT / ".pytest_cache").is_dir(),
        "contract_index_present": (ROOT / ".codex-artifacts/test-runs/contract-index.json").is_file(),
        "os_page_cache": "uncontrolled (checkout read for fingerprinting)",
    }


def prerequisite(profile: Profile, env: dict) -> str | None:
    if not env["pytest"]:
        return "pytest fehlt"
    if profile.needs_node and not env["node"]:
        return "Node.js fehlt"
    if profile == PROFILES["portable"] and not env["homeassistant"]:
        return "Portable Gesamtprüfung benötigt Home Assistant"
    if profile.needs_ha and (not env["platform"].startswith("linux") or not env["homeassistant"]):
        return "HA-Lifecycle-Suite benötigt Linux und Home Assistant"
    return None


def measure(command: list[str], directory: Path, log: Path) -> tuple[int | None, float]:
    # Commands that emit their own timing reports must not overwrite those of
    # another series. Their test selection comes from the fixed command line.
    env = {key: value for key, value in os.environ.items() if key not in SELECTION_ENV}
    env["BSF_TEST_REPORTS_DIR"] = str(directory / log.stem)
    with log.open("w", encoding="utf-8") as output:
        started = time.perf_counter()
        try:
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=output,
                                    stderr=subprocess.STDOUT, check=False)
        except OSError as err:
            print(err, file=output)
            return None, time.perf_counter() - started
        return result.returncode, time.perf_counter() - started


def compare_baseline(previous: dict | None, current: dict, profile: str) -> dict | None:
    if previous is None or previous.get("environment") != current["environment"]:
        return None
    old = previous.get("profiles", {}).get(profile, {})
    new = current["profiles"][profile]
    if (not previous.get("unchanged_checkout") or old.get("command") != new["command"]
            or old.get("requested_runs") != new["requested_runs"]
            or old.get("median_seconds") is None or new["median_seconds"] is None):
        return None
    old_median = old["median_seconds"]
    return {
        "started_at": previous["started_at"],
        "median_seconds": old_median,
        "delta_seconds": new["median_seconds"] - old_median,
        "same_checkout": previous["checkout_sha256"] == current["checkout_sha256"],
    }


def _read_report(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unbekanntes Benchmark-Format in {path}")
    return data


def _baseline_reports(explicit: Path | None) -> list[dict]:
    if explicit is not None:
        return [_read_report(explicit)]
    previous = []
    for path in sorted(REPORTS.glob("*/summary.json"), reverse=True):
        try:
            previous.append(_read_report(path))
        except (OSError, ValueError):
            continue
    return previous


def run_profile(name: str, runs: int, data: dict, directory: Path) -> None:
    profile = PROFILES[name]
    command = [sys.executable, "-m", *profile.args]
    summary = data["profiles"][name] = {
        "command": command,
        "requested_runs": runs,
        "target_seconds": profile.target_seconds,
        "status": "incomplete",
        "median_seconds": None,
        "attempts": [],
    }
    if problem := prerequisite(profile, data["environment"]):
        summary.update(status="unavailable", unavailable=problem)
        print(f"{name} · {problem}", flush=True)
        return
    print(f"{name} · {runs} Läufe", flush=True)
    for index in range(1, runs + 1):
        log = directory / f"{name}-{index}.log"
        attempt = {"started_at": datetime.now(UTC).isoformat(), "log": log.name,
                   "before_run": before_attempt()}
        code, elapsed = measure(command, directory, log)
        summary["attempts"].append(attempt)
        attempt.update(exit_code=code, status="failed", seconds=None)
        if checkout_fingerprint() != data["checkout_sha256"]:
            data["unchanged_checkout"] = False
            summary["status"] = "checkout_changed"
            attempt["status"] = "checkout_changed"
            print("Prüfstand hat sich geändert. Messreihe beendet.", file=sys.stderr)
            return
        if code == 0:
            attempt.update(status="passed", seconds=elapsed)
        else:
            print(f"{name} · Lauf {index} fehlgeschlagen · {log.name}", file=sys.stderr, flush=True)

    times = [attempt["seconds"] for attempt in summary["attempts"] if attempt["seconds"] is not None]
    summary["status"] = "passed" if len(times) == runs else "failed"
    if len(times) == runs:
        elapsed = summary["median_seconds"] = median(times)
        print(f"{name} · Median {elapsed:.2f} s", flush=True)
        if profile.target_seconds is not None and elapsed > profile.target_seconds:
            summary["target_exceeded"] = True
            print(f"Hinweis: {name} überschreitet das Zeitziel von {profile.target_seconds:g} s.",
                  file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Auch portable, HA- und PR-Prüfungen messen")
    parser.add_argument("--only", action="append", choices=PROFILES, help="Nur dieses Profil messen (wiederholbar)")
    parser.add_argument("--runs", type=int, default=5, help="Läufe je Profil (Vorgabe: 5)")
    parser.add_argument("--baseline", type=Path, help="Vergleichsbericht (Vorgabe: jüngster passender Bericht)")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs muss mindestens 1 sein")
    profiles = tuple(dict.fromkeys(args.only)) if args.only else DEFAULT_PROFILES
    if args.full and not args.only:
        profiles = tuple(PROFILES)
    started = datetime.now(UTC)
    data = {"schema_version": SCHEMA_VERSION, "started_at": started.isoformat(),
            "unchanged_checkout": True, "profiles": {}}
    try:
        baselines = _baseline_reports(args.baseline)
        data["environment"] = environment()
        data["checkout_sha256"] = checkout_fingerprint()
        REPORTS.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix=started.strftime("%Y%m%dT%H%M%SZ-"), dir=REPORTS))
    except (OSError, subprocess.SubprocessError, ValueError) as err:
        print(f"Benchmark konnte nicht starten: {err}", file=sys.stderr)
        return 1
    try:
        for name in profiles:
            if not data["unchanged_checkout"]:
                break
            run_profile(name, args.runs, data, directory)
    except (OSError, subprocess.SubprocessError) as err:
        print(f"Benchmark abgebrochen: {err}", file=sys.stderr)
        data["unchanged_checkout"] = False
    for name, result in data["profiles"].items():
        if not data["unchanged_checkout"]:
            result["median_seconds"] = None
            if result["status"] == "passed":
                result["status"] = "invalidated"
        result["baseline"] = next((match for baseline in baselines
                                   if (match := compare_baseline(baseline, data, name)) is not None), None)
    data["success"] = data["unchanged_checkout"] and all(
        result["median_seconds"] is not None for result in data["profiles"].values()
    )
    report = directory / "summary.json"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)
    return 0 if data["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
