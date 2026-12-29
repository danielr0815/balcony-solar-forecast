"""Small pytest plugin and CLI for per-case timing without test payloads."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from scripts.test_selection import FEATURES, GEOMETRY, ROOT, node_id

REPORTS = Path(os.environ.get("BSF_TEST_REPORTS_DIR", ROOT / ".codex-artifacts/test-runs"))


PARALLEL_PROFILES = {"portable", "pr", "ci-portable", "ci-min"}
PYTEST_ENV = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD")


def worker_count(profile):
    """Bound the HA import cost. A single worker means ordinary serial pytest."""
    if profile not in PARALLEL_PROFILES:
        return 1
    value = os.environ.get("BSF_TEST_WORKERS", "auto")
    if value == "auto":
        return min(4, os.process_cpu_count() or 1)
    if value not in tuple("12345678"):
        raise ValueError("BSF_TEST_WORKERS muss auto oder eine Zahl von 1 bis 8 sein.")
    return int(value)


@contextmanager
def fixed_selection():
    """Only explicit selectors and repository options belong in the evidence."""
    previous = {key: os.environ.pop(key) for key in PYTEST_ENV if key in os.environ}
    try:
        yield
    finally:
        os.environ.update(previous)


def _catalog():
    result = {}
    with (ROOT / "docs/traceability/bindings.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            name = row["test"]
            if ".py::" in name and name.startswith("tests/"):
                result[node_id(name)] = (row["id"], row["requirements"].split())
    return result


class Timing:
    def __init__(self, *, seed=None, local_contract_index=False):
        self.seed = seed
        self.local_contract_index = local_contract_index
        self.cases = {}
        self.collection = 0.0
        self.selected = set()
        self.collection_skips = 0
        self.expected_skips = set()
        self.issues = set()
        self.workers = 1

    def pytest_configure(self, config):
        config.option.bsf_local_contract_index = self.local_contract_index

    def pytest_sessionstart(self, session):
        self.collecting = time.perf_counter()

    def pytest_collectreport(self, report):
        if report.skipped:
            self.collection_skips += 1

    def pytest_collection_modifyitems(self, items):
        if self.seed is not None:
            random.Random(self.seed).shuffle(items)

    def pytest_collection_finish(self, session):
        if self.workers > 1:
            # The xdist controller has no local items. Wait for the worker lists.
            return
        self.collection = time.perf_counter() - self.collecting
        self.selected = {item.nodeid for item in session.items}
        if len(self.selected) != len(session.items):
            self.issues.add("duplicate_collection")

    def pytest_runtest_logreport(self, report):
        case = self.cases.setdefault(report.nodeid, {"status": "incomplete"})
        if report.when in case:
            self.issues.add("duplicate_phase")
        case[report.when] = report.duration
        if report.failed:
            case["status"] = "failed"
        elif report.skipped and case["status"] != "failed":
            case["status"] = "skipped"
            if (report.when == "call"
                    and report.nodeid.startswith("tests/core/test_golden.py::test_haydavies_poa_matches_pvlib[")
                    and "equality not asserted (Rb-cap deviation)" in str(report.longrepr)):
                self.expected_skips.add(report.nodeid)
        elif report.when == "call" and case["status"] == "incomplete":
            case["status"] = "passed"

    def validate(self):
        if self.selected != self.cases.keys():
            self.issues.add("inconsistent_selection")
        if any(not {"setup", "call", "teardown"}.issubset(case) for case in self.cases.values()):
            self.issues.add("incomplete_phases")

    def summary(self, profile, code, wall, *, public=False):
        self.validate()
        catalog = _catalog()
        cases = []
        selected = set()
        totals = Counter()
        for node in sorted(self.selected | self.cases.keys()):
            definition, _, param = node.partition("[")
            test, rules = catalog.get(definition, (None, []))
            if test:
                selected.add(test)
            entry = self.cases.get(node, {"status": "incomplete"})
            elapsed = sum(entry.get(key, 0) for key in ("setup", "call", "teardown"))
            totals[test or definition] += elapsed
            # No fixture content, parameter values or working-tree paths in CI.
            case = dict(entry, seconds=elapsed, test=test, requirements=rules,
                        features=[f for f, keys in FEATURES.items() if set(keys.split()).intersection(rules)])
            if not public:
                case["node"] = node
            if param:
                case["parameter"] = hashlib.sha256(param.encode()).hexdigest()[:12]
            cases.append(case)
        counts = Counter(case["status"] for case in cases)
        unexpected = counts["skipped"] - len(self.expected_skips)
        selection = hashlib.sha256("\0".join(sorted(self.selected)).encode()).hexdigest()
        return {
            "workers": self.workers, "issues": sorted(self.issues),
            "selection_sha256": selection, "unexpected_skips": unexpected,
            "profile": profile, "exit_code": int(code), "wall_seconds": wall,
            "collection_seconds": self.collection, "collection_skips": self.collection_skips,
            "counts": counts, "cases": cases, "selected": sorted(selected),
            "not_selected": sorted({key for key, _ in catalog.values()} - selected),
            "definition_seconds": {k: v for k, v in totals.items() if not public or k in selected},
            "slowest": sorted(cases, key=lambda case: case["seconds"], reverse=True)[:12],
            "success": (code == 0 and bool(counts["passed"]) and not counts["incomplete"]
                        and not counts["failed"] and not unexpected and not self.collection_skips and not self.issues),
        }


def _merged_coverage_contexts():
    """Read the combined database only after pytest-cov has finished."""
    from coverage import Coverage
    from coverage.exceptions import CoverageException

    try:
        merged = Coverage()
        merged.load()
        # The controller can contribute its own imports without a worker ID.
        return merged.get_data().measured_contexts() - {""}
    except (OSError, CoverageException):
        return set()


class ParallelTiming(Timing):
    """Controller-only hooks. xdist workers collect the suite independently."""

    def __init__(self, workers, *, coverage):
        super().__init__()
        self.workers = workers
        self.coverage = coverage
        self.collected = set()
        self.finished = set()
        self.contexts = set()
        self.order = None

    def pytest_xdist_node_collection_finished(self, node, ids):
        worker = node.gateway.id
        if worker in self.collected:
            self.issues.add("duplicate_worker")
        self.collected.add(worker)
        if self.coverage:
            self.contexts.add(node.workerinput["testrunuid"] + worker)
        self.collection = time.perf_counter() - self.collecting
        if self.order is None:
            self.order = tuple(ids)
            self.selected = set(ids)
            if len(ids) != len(self.selected):
                self.issues.add("duplicate_collection")
        elif tuple(ids) != self.order:
            self.issues.add("inconsistent_collection")

    def pytest_testnodedown(self, node, error):
        worker = node.gateway.id
        output = getattr(node, "workeroutput", None) or {}
        if worker in self.finished or error is not None or output.get("exitstatus") != 0:
            self.issues.add("worker_failure")
        self.finished.add(worker)
        # pytest-cov can warn about a missing worker and still produce a
        # report. The aggregate must not pass the gate with partial evidence.
        if self.coverage and output.get("cov_worker_node_id") != worker:
            self.issues.add("missing_coverage")

    def validate(self):
        super().validate()
        if len(self.collected) != self.workers or self.finished != self.collected:
            self.issues.add("missing_worker")
        # A saved shard can disappear or be rejected between the worker's
        # acknowledgement and the merge, even when the total still exceeds 95%.
        if self.contexts and self.contexts != _merged_coverage_contexts():
            self.issues.add("inconsistent_coverage")


def write_report(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Independent worktrees may not share timings, and interrupted runs must
    # never leave a partly written baseline for the next comparison.
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def run(profile, args, *, started=None, seed=None, output=None):
    """Run once, with the same pytest options as the normal project suites."""
    started = time.perf_counter() if started is None else started
    import pytest

    try:
        workers = worker_count(profile)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if workers > 1:
        coverage = any(arg == "--cov" or arg.startswith("--cov=") for arg in args)
        timer = ParallelTiming(workers, coverage=coverage)
        args = [*args, "-n", str(workers), "--dist=worksteal", "--max-worker-restart=0"]
    else:
        local_contract = profile == "contract" and not os.environ.get("CI")
        timer = Timing(seed=seed, local_contract_index=local_contract)
        if local_contract:
            # The three contract modules need no coverage or distributed plugins.
            args = ["--disable-plugin-autoload", "-p", "pytest_asyncio.plugin", *args]
    with fixed_selection():
        code = int(pytest.main(args, plugins=[timer]))
    elapsed = time.perf_counter() - started
    path = output or REPORTS / (profile + ".json")
    try:
        data = timer.summary(profile, code, elapsed, public=bool(os.environ.get("CI")))
    except (OSError, KeyError, ValueError, csv.Error):
        print("Fehler im Testregister. make test-contract erforderlich.", file=sys.stderr)
        return code or 2
    if data["issues"]:
        print("Unvollständige Prüfnachweise", ", ".join(data["issues"]), file=sys.stderr)
    if data["unexpected_skips"] or data["collection_skips"]:
        print("Eingeschränkte Prüfung: Voraussetzungen oder Testfälle fehlen.", file=sys.stderr)
    if not data["success"]:
        code = code or 2
        data["exit_code"] = code
    if path.is_file():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            if (previous.get("success") and previous.get("workers") == workers
                    and previous.get("selection_sha256") == data["selection_sha256"]):
                data["delta_seconds"] = elapsed - previous["wall_seconds"]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
    write_report(path, data)
    print(f"{profile} · {elapsed:.2f} s · {workers} × pytest · {path.name}")
    return code


def main(profile, args):
    """Keep local campaigns in the portable total, outside its worker pool."""
    split = profile == "portable" and "tests" in args and (ROOT / GEOMETRY).is_file()
    if split:
        args = [*args, "--ignore=" + GEOMETRY]
    code = run(profile, args, seed=29122026 if profile == "shuffled" else None)
    if split:
        geometry = subprocess.run([
            sys.executable, "-m", "scripts.test_timing", "geometry", "pytest",
            "-p", "no:homeassistant", GEOMETRY,
        ], cwd=ROOT, check=False)
        return code or geometry.returncode
    return code


if __name__ == "__main__":
    # Keep pytest arguments intact and visible in the workflow.
    if len(sys.argv) < 4 or sys.argv[2] != "pytest":
        sys.exit("Usage: python -m scripts.test_timing PROFILE pytest ARGS...")
    sys.exit(main(sys.argv[1], sys.argv[3:]))
