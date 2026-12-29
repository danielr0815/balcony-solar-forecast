"""Small counterexamples for timing, privacy and exit-status evidence."""
import json
from types import SimpleNamespace

import pytest

from scripts import test_timing as timing


def _example(monkeypatch):
    report = timing.Timing()
    key = "tests/test_example.py::TestA::test_read"
    monkeypatch.setattr(timing, "_catalog", lambda: {
        key: ("TEST-00001", ["REQ-LRN-0119"]), key + "_other": ("TEST-00002", []),
    })
    for name in ("personal-value", "other"):
        node = f"{key}[{name}]"
        report.selected.add(node)
        for stage, duration in (("setup", .1), ("call", .2), ("teardown", .3)):
            report.pytest_runtest_logreport(SimpleNamespace(
                nodeid=node, when=stage, duration=duration, failed=False, skipped=False,
            ))
    return report


def test_report_preserves_phases_and_hides_public_parameter_values(monkeypatch):
    timer = _example(monkeypatch)
    data = timer.summary("unit", 0, 3.2, public=True)
    assert data["definition_seconds"]["TEST-00001"] == pytest.approx(1.2)
    assert data["selected"] == ["TEST-00001"] and data["not_selected"] == ["TEST-00002"]
    assert len({c["parameter"] for c in data["cases"]}) == 2
    assert data["cases"][0]["features"] == ["intraday"]
    assert data["cases"][0]["teardown"] == .3
    assert "personal-value" not in json.dumps(data)
    assert "test_example" not in json.dumps(data)
    assert "personal-value" in json.dumps(timer.summary("unit", 0, 3.2))


@pytest.mark.parametrize("stage", ["setup", "call", "teardown"])
def test_failed_phase_or_empty_run_cannot_give_positive_evidence(monkeypatch, stage):
    timer = _example(monkeypatch)
    timer.pytest_runtest_logreport(SimpleNamespace(
        nodeid=next(iter(timer.selected)), when=stage, duration=.1, failed=True, skipped=False,
    ))
    assert not timer.summary("unit", 0, 1)["success"]
    assert not timing.Timing().summary("unit", 0, 1)["success"]


def test_skips_and_unexecuted_cases_remain_distinct(monkeypatch):
    timer = _example(monkeypatch)
    timer.selected.add("tests/test_missing.py::test_not_started")
    timer.pytest_runtest_logreport(SimpleNamespace(
        nodeid=next(iter(timer.cases)), when="setup", duration=0, failed=False, skipped=True,
    ))
    data = timer.summary("impact", 1, 4)
    assert data["counts"] == {"incomplete": 1, "skipped": 1, "passed": 1}
    assert not data["success"]


def test_shuffled_profile_is_reproducible_without_losing_cases():
    first = list(range(20))
    second = first.copy()
    timing.Timing(seed=42).pytest_collection_modifyitems(first)
    timing.Timing(seed=42).pytest_collection_modifyitems(second)
    assert first == second and first != sorted(first)
    assert set(first) == set(range(20))


def test_unexpected_skips_never_prove_ci_or_local_success(monkeypatch):
    timer = _example(monkeypatch)
    node = "tests/core/test_golden.py::test_haydavies_poa_matches_pvlib[night]"
    timer.selected.add(node)
    for when in ("setup", "call", "teardown"):
        timer.pytest_runtest_logreport(SimpleNamespace(
            nodeid=node, when=when, duration=0, failed=False, skipped=when == "call",
            longrepr="Skipped: equality not asserted (Rb-cap deviation)",
        ))
    assert timer.summary("ci-portable", 0, 1)["success"]
    timer.pytest_runtest_logreport(SimpleNamespace(
        nodeid=node + "-new", when="call", duration=0, failed=False, skipped=True, longrepr="unavailable",
    ))
    assert not timer.summary("ci-portable", 0, 1)["success"]
    timer = _example(monkeypatch)
    timer.pytest_collectreport(SimpleNamespace(skipped=True))
    assert not timer.summary("shuffled", 0, 1)["success"]


def test_parameters_are_part_of_the_comparison_key(monkeypatch):
    timer = _example(monkeypatch)
    first, second = sorted(timer.selected)
    timer.selected = {first}
    original = timer.summary("change", 0, 1)
    timer.selected = {second}
    assert timer.summary("change", 0, 1)["selection_sha256"] != original["selection_sha256"]


def test_runner_removes_inherited_overrides_and_restores_them(monkeypatch, tmp_path):
    import os

    def execute(args, plugins):
        assert not set(timing.PYTEST_ENV).intersection(os.environ)
        assert args == ["-p", "no:homeassistant"]
        return 0

    for key in timing.PYTEST_ENV:
        monkeypatch.setenv(key, "override")
    monkeypatch.setattr(pytest, "main", execute)
    assert timing.run("impact", ["-p", "no:homeassistant"], output=tmp_path / "run.json") == 2
    assert all(os.environ[key] == "override" for key in timing.PYTEST_ENV)


def _worker(name, *, measured=True):
    output = {"exitstatus": 0}
    if measured:
        output["cov_worker_node_id"] = name
    return SimpleNamespace(gateway=SimpleNamespace(id=name), workeroutput=output,
                           workerinput={"testrunuid": "current-"})


def _parallel(monkeypatch, *, coverage=True, second=None):
    monkeypatch.setattr(timing, "_merged_coverage_contexts", lambda: {"current-gw0", "current-gw1"})
    original = _example(monkeypatch)
    timer = timing.ParallelTiming(2, coverage=coverage)
    timer.pytest_sessionstart(None)
    workers = [_worker("gw0"), _worker("gw1")]
    nodes = sorted(original.selected)
    timer.pytest_xdist_node_collection_finished(workers[0], nodes)
    timer.pytest_xdist_node_collection_finished(workers[1], nodes if second is None else second)
    timer.cases = original.cases
    return timer, workers


@pytest.mark.parametrize("measured", [False, True])
def test_parallel_timings_match_serial_nodes_without_exposing_worker_inputs(monkeypatch, measured):
    timer, workers = _parallel(monkeypatch, coverage=measured)
    for worker in reversed(workers):
        if not measured:
            worker.workeroutput.pop("cov_worker_node_id")
        timer.pytest_testnodedown(worker, None)
    data = timer.summary("ci-portable", 0, 3, public=True)
    reference = _example(monkeypatch).summary("ci-portable", 0, 3, public=True)
    assert data["success"] and data["workers"] == 2 and not data["issues"]
    assert data["collection_seconds"] >= 0
    for key in ("cases", "counts", "selected", "selection_sha256", "definition_seconds"):
        assert data[key] == reference[key]
    assert "personal-value" not in json.dumps(data)


@pytest.mark.parametrize("fault", [
    "lost", "crash", "no-coverage", "foreign-coverage", "double-exit", "double-collection",
    "wrong-order", "duplicate-id", "lost-case", "unknown-case", "no-teardown", "double-call",
])
def test_incomplete_worker_or_phase_never_proves_coverage(monkeypatch, fault):
    nodes = sorted(_example(monkeypatch).selected)
    second = {"wrong-order": nodes[::-1], "duplicate-id": nodes + nodes[:1]}.get(fault)
    timer, (first, last) = _parallel(monkeypatch, second=second)
    timer.pytest_testnodedown(first, None)
    if fault == "double-collection":
        timer.pytest_xdist_node_collection_finished(first, nodes)
    if fault == "double-exit":
        timer.pytest_testnodedown(first, None)
    if fault == "no-coverage":
        del last.workeroutput["cov_worker_node_id"]
    if fault == "foreign-coverage":
        last.workeroutput["cov_worker_node_id"] = "gw0"
    if fault != "lost":
        timer.pytest_testnodedown(last, "error" if fault == "crash" else None)
    if fault == "lost-case":
        del timer.cases[nodes[0]]
    if fault == "unknown-case":
        timer.cases["unknown"] = dict(timer.cases[nodes[0]])
    if fault == "no-teardown":
        del timer.cases[nodes[0]]["teardown"]
    if fault == "double-call":
        timer.pytest_runtest_logreport(SimpleNamespace(
            nodeid=nodes[0], when="call", duration=.1, skipped=False, failed=False,
        ))
    data = timer.summary("pr", 0, 1)
    assert data["issues"] and not data["success"]


@pytest.mark.parametrize("measured", [set(), {"current-gw1"}, {"old-gw0", "current-gw1"},
                                      {"current-gw0", "current-gw1", "old-gw1"}])
def test_coverage_requires_current_worker_data_after_merge(monkeypatch, measured):
    timer, workers = _parallel(monkeypatch)
    for worker in workers:
        timer.pytest_testnodedown(worker, None)
    monkeypatch.setattr(timing, "_merged_coverage_contexts", lambda: measured)
    data = timer.summary("pr", 0, 1)
    assert data["issues"] == ["inconsistent_coverage"] and not data["success"]


def test_only_full_portable_profiles_start_bounded_workers(monkeypatch):
    monkeypatch.delenv("BSF_TEST_WORKERS", raising=False)
    for cpus, expected in ((None, 1), (2, 2), (64, 4)):
        monkeypatch.setattr(timing.os, "process_cpu_count", lambda cpus=cpus: cpus)
        assert timing.worker_count("portable") == expected
    for setting in ("1", "3", "8"):
        monkeypatch.setenv("BSF_TEST_WORKERS", setting)
        for profile in ("ci-portable", "ci-min", "portable", "pr"):
            assert timing.worker_count(profile) == int(setting)
        for profile in ("focus", "change", "impact", "pr-geometry", "pr-ha", "ci-ha", "contract"):
            assert timing.worker_count(profile) == 1
    for value in ("0", "9", "-1", "2.5", "all", ""):
        monkeypatch.setenv("BSF_TEST_WORKERS", value)
        with pytest.raises(ValueError, match="BSF_TEST_WORKERS"):
            timing.worker_count("pr")


def test_complete_profiles_enforce_parallel_evidence_or_explicit_serial(monkeypatch, tmp_path):
    calls = []

    def execute(args, plugins):
        timer, = plugins
        calls.append((args, timer))
        return 0  # No test reports. A pytest success alone must not unblock the PR.

    monkeypatch.setattr(pytest, "main", execute)
    for value in ("3", "1"):
        monkeypatch.setenv("BSF_TEST_WORKERS", value)
        output = tmp_path / f"timing-{value}.json"
        assert timing.run("pr", ["tests", "--cov=package", "--cov-branch"], output=output) == 2
        assert not json.loads(output.read_text())["success"]
    (parallel, controller), (serial, reference) = calls
    assert controller.workers == 3 and controller.coverage
    assert parallel[parallel.index("-n") + 1] == "3" and "--max-worker-restart=0" in parallel
    assert reference.workers == 1 and "-n" not in serial


def test_only_local_contract_profile_enables_definition_index(tmp_path, monkeypatch):
    options = []

    def execute(args, plugins):
        timer, = plugins
        config = SimpleNamespace(option=SimpleNamespace())
        timer.pytest_configure(config)
        options.append((config.option.bsf_local_contract_index, "--disable-plugin-autoload" in args))
        return 0

    monkeypatch.setattr(pytest, "main", execute)
    monkeypatch.setenv("BSF_TEST_WORKERS", "2")
    monkeypatch.delenv("CI", raising=False)
    for profile in ("contract", "impact", "pr", "ci-min", "ci-portable"):
        timing.run(profile, ["-p", "no:homeassistant"], output=tmp_path / f"{profile}.json")
    monkeypatch.setenv("CI", "true")
    timing.run("contract", ["-p", "no:homeassistant"], output=tmp_path / "ci.json")
    assert options == [(True, True)] + [(False, False)] * 5


@pytest.mark.parametrize("public,local", [(0, 0), (1, 0), (0, 1)])
def test_portable_keeps_local_geometry_separate_and_requires_both(tmp_path, monkeypatch, public, local):
    monkeypatch.setattr(timing, "ROOT", tmp_path)
    calls = []

    def run(profile, args, *, seed):
        calls.append((profile, args))
        return public

    def campaign(args, *, cwd, check):
        assert cwd == tmp_path
        calls.append((args[3], args[5:]))
        return SimpleNamespace(returncode=local)

    monkeypatch.setattr(timing, "run", run)
    monkeypatch.setattr(timing.subprocess, "run", campaign)
    assert timing.main("portable", ["tests"]) == public
    path = tmp_path / timing.GEOMETRY
    path.parent.mkdir()
    path.touch()
    assert timing.main("portable", ["tests"]) == (public or local)
    assert timing.main("pr", ["tests"]) == public
    assert calls == [
        ("portable", ["tests"]),
        ("portable", ["tests", "--ignore=" + timing.GEOMETRY]),
        ("geometry", ["-p", "no:homeassistant", timing.GEOMETRY]),
        ("pr", ["tests"]),
    ]
