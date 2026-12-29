"""The runtime evidence excludes failed or unstable measurements."""

import json
import subprocess

import pytest

from scripts import test_benchmark as benchmark


@pytest.fixture
def reports(tmp_path, monkeypatch):
    root = tmp_path / "benchmark"
    monkeypatch.setattr(benchmark, "REPORTS", root)
    monkeypatch.setattr(benchmark, "environment", lambda: {
        "pytest": "9", "platform": "linux", "node": None, "homeassistant": None,
    })
    monkeypatch.setattr(benchmark, "checkout_fingerprint", lambda: "stable-checkout")
    monkeypatch.setattr(benchmark, "before_attempt", lambda: {"pytest_cache_present": True})
    return root


def _processes(monkeypatch, measurements, *, environments=None):
    entries = iter(measurements)
    clock = 0.0
    commands = []

    def fake_run(command, *, cwd, env, stdout, stderr, check):
        nonlocal clock
        commands.append(command[2:])
        if environments is not None:
            environments.append(env)
        assert cwd == benchmark.ROOT
        assert stderr == subprocess.STDOUT and check is False
        assert env["BSF_TEST_REPORTS_DIR"].endswith(stdout.name.removesuffix(".log"))
        seconds, code = next(entries)
        clock += seconds
        print(f"test process finished with {code}", file=stdout)
        return subprocess.CompletedProcess(command, code)

    monkeypatch.setattr(benchmark.subprocess, "run", fake_run)
    monkeypatch.setattr(benchmark.time, "perf_counter", lambda: clock)
    return commands


def _report(directory):
    path, = directory.glob("*/summary.json")
    return path, json.loads(path.read_text(encoding="utf-8"))


def test_benchmark_records_five_runs_and_compares_baselines(reports, monkeypatch, capsys):
    commands = _processes(monkeypatch, [(seconds, 0) for seconds in (3, 5, 1, 4, 2)])
    assert benchmark.main(["--only", "smoke"]) == 0
    path, first = _report(reports)
    profile = first["profiles"]["smoke"]
    assert profile["median_seconds"] == 3.0
    assert profile["target_exceeded"] is True
    assert profile["baseline"] is None
    assert [attempt["seconds"] for attempt in profile["attempts"]] == [3, 5, 1, 4, 2]
    assert commands == [list(benchmark.PYTEST + benchmark.SMOKE)] * 5
    assert "überschreitet das Zeitziel" in capsys.readouterr().err
    for attempt in profile["attempts"]:
        assert attempt["status"] == "passed"
        assert attempt["before_run"] == {"pytest_cache_present": True}
        assert (path.parent / attempt["log"]).read_text() == "test process finished with 0\n"

    _processes(monkeypatch, [(1, 0)] * 5)
    assert benchmark.main(["--only", "smoke", "--baseline", str(path)]) == 0
    second_path, = set(reports.glob("*/summary.json")) - {path}
    second = json.loads(second_path.read_text(encoding="utf-8"))
    assert second["profiles"]["smoke"]["baseline"] == {
        "started_at": first["started_at"], "median_seconds": 3.0, "delta_seconds": -2.0, "same_checkout": True,
    }


def test_benchmark_failure_excludes_median_but_keeps_logs(reports, monkeypatch):
    _processes(monkeypatch, [(1, 0), (2, 1)])
    assert benchmark.main(["--only", "contract", "--runs", "2"]) == 1
    path, data = _report(reports)
    profile = data["profiles"]["contract"]
    assert data["success"] is False
    assert profile["median_seconds"] is None
    assert [row["seconds"] for row in profile["attempts"]] == [1, None]
    failed = profile["attempts"][1]
    assert failed["exit_code"] == 1
    assert failed["status"] == "failed"
    assert (path.parent / failed["log"]).read_text() == "test process finished with 1\n"


def test_benchmark_invalidates_checkout_change(reports, monkeypatch):
    revisions = iter(("before", "after"))
    monkeypatch.setattr(benchmark, "checkout_fingerprint", lambda: next(revisions))
    _processes(monkeypatch, [(1, 0)])
    assert benchmark.main(["--only", "smoke", "--only", "contract"]) == 1
    _, data = _report(reports)
    assert data["unchanged_checkout"] is False
    assert set(data["profiles"]) == {"smoke"}
    attempt, = data["profiles"]["smoke"]["attempts"]
    assert attempt["status"] == "checkout_changed"
    assert attempt["seconds"] is None


def test_benchmark_records_missing_prerequisites(reports, monkeypatch):
    commands = _processes(monkeypatch, [])
    assert benchmark.main(["--only", "cards", "--only", "ha"]) == 1
    _, data = _report(reports)
    assert commands == []
    missing = {"pytest": "9", "node": "v22", "homeassistant": None}
    assert "Home Assistant" in benchmark.prerequisite(benchmark.PROFILES["portable"], missing)
    assert data["profiles"]["cards"]["unavailable"] == "Node.js fehlt"
    assert "Home Assistant" in data["profiles"]["ha"]["unavailable"]
    assert all(profile["status"] == "unavailable" for profile in data["profiles"].values())
    assert all(not profile["attempts"] for profile in data["profiles"].values())


def test_benchmark_preserves_fixed_selection_despite_shell_overrides(reports, monkeypatch):
    overrides = {
        "EXPLAIN": "1", "REQ": "REQ-LRN-0001", "FEATURE": "cards", "BASE": "HEAD~3", "TESTS": "tests/other.py",
        "CASE": "unrelated", "GROUP": "all", "JOBS": "1", "CI": "1",
        "PYTEST_ADDOPTS": "--collect-only", "PYTEST_PLUGINS": "some_plugin", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    for key, value in overrides.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("BSF_TEST_REPORTS_DIR", "/external-reports")
    monkeypatch.setattr(benchmark, "environment", lambda: {
        "pytest": "9", "platform": "linux", "node": "v22", "homeassistant": "2026.3.0",
    })
    environments = []
    commands = _processes(monkeypatch, [(1, 0)] * 9, environments=environments)
    assert benchmark.main(["--full", "--runs", "1"]) == 0
    _, data = _report(reports)
    assert commands == [
        ["scripts.test_impact", "--req", "REQ-LRN-0119"],
        ["scripts.test_impact", "--req", "REQ-EVA-0056"],
        ["scripts.test_impact", "--feature", "cards"],
        ["scripts.test_impact", "--feature", "forecast"],
        ["pytest", "-p", "no:homeassistant", *benchmark.SMOKE],
        ["scripts.test_timing", "contract", "pytest", "-p", "no:homeassistant", *benchmark.CONTRACTS],
        ["scripts.test_timing", "portable", "pytest", "-p", "no:homeassistant", "tests", "--ignore=tests/integration"],
        ["scripts.test_timing", "ha", "pytest", "-p", "no:homeassistant", "--confcutdir=tests/integration",
         "tests/integration"],
        ["scripts.check_pr"],
    ]
    assert len(environments) == 9
    for env in environments:
        assert not overrides.keys() & env.keys()
        assert env["BSF_TEST_REPORTS_DIR"].startswith(str(reports))
    assert [data["profiles"][name]["target_seconds"] for name in ("portable", "ha", "test-pr")] == [65, 30, 90]


def test_benchmark_fingerprint_covers_local_contract_input_and_ignores_reports(tmp_path, monkeypatch):
    def fake_git(root, *args):
        assert root == tmp_path
        return {
            ("rev-parse", "HEAD"): b"head\n",
            ("ls-files", "--stage", "-z"): b"100644 object 0\tinput.py\0",
            ("ls-files", "--cached", "--others", "--exclude-standard", "-z"): b"input.py\0",
        }[args]

    monkeypatch.setattr(benchmark, "ROOT", tmp_path)
    monkeypatch.setattr(benchmark, "_git", fake_git)
    source = tmp_path / "input.py"
    source.write_text("answer = 42\n")
    initial = benchmark.checkout_fingerprint()
    artifacts = tmp_path / ".codex-artifacts"
    artifacts.mkdir()
    (artifacts / "report.json").write_text("{}")
    assert benchmark.checkout_fingerprint() == initial
    local = artifacts / "traceability-local.csv"
    local.write_text("source,requirement\n")
    with_local = benchmark.checkout_fingerprint()
    assert with_local != initial
    local.write_text("changed,requirement\n")
    assert benchmark.checkout_fingerprint() != with_local
    local.unlink()
    assert benchmark.checkout_fingerprint() == initial
    source.write_text("answer = 41\n")
    assert benchmark.checkout_fingerprint() != initial
