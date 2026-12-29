"""The local pre-PR plan checks the complete suite and retains same-run evidence."""

import json
import os
import sys

import pytest

from scripts.check_pr import Check, build_checks, run_check, run_profile
from scripts.test_selection import GEOMETRY


@pytest.mark.parametrize("with_geometry", [False, True])
def test_pr_plan_runs_portable_and_lifecycle_with_separate_caches(tmp_path, with_geometry):
    if with_geometry:
        geometry = tmp_path / GEOMETRY
        geometry.parent.mkdir()
        geometry.touch()
    artifacts = tmp_path / "run"
    checks = {check.name: check for check in build_checks(
        tmp_path, artifacts, has_node=True, linux=True, has_ha=True,
    )}
    portable = checks["pr"].args
    assert "tests" in portable
    assert "--ignore=tests/integration" in portable
    assert "--cov-branch" in portable
    assert f"--cov-report=json:{artifacts / 'coverage.json'}" in portable
    assert (f"--ignore={GEOMETRY}" in portable) is with_geometry
    assert ("pr-geometry" in checks) is with_geometry
    assert checks["pr-ha"].args[-2:] == ("--confcutdir=tests/integration", "tests/integration")
    assert {"ruff", "mypy", "mypy-baseline", "core-imports"} <= checks.keys()

    profiles = ["pr", "pr-ha"] + (["pr-geometry"] if with_geometry else [])
    if with_geometry:
        assert checks["pr-geometry"].args[-1] == GEOMETRY
    for name in profiles:
        args = checks[name].args
        assert args[:6] == ("-m", "scripts.test_timing", name, "pytest", "-p", "no:homeassistant")
        assert f"cache_dir={artifacts / name / 'pytest-cache'}" in args


@pytest.mark.parametrize(("linux", "has_ha"), [(False, True), (True, False)])
def test_pr_plan_blocks_missing_node_and_unsupported_ha(tmp_path, linux, has_ha):
    checks = {check.name: check for check in build_checks(
        tmp_path, tmp_path / "run", has_node=False, linux=linux, has_ha=has_ha,
    )}
    assert checks["node"].blocked and not checks["node"].args
    assert checks["pr-ha"].blocked and not checks["pr-ha"].args
    assert not checks["pr"].blocked


@pytest.mark.parametrize(("portable_code", "lines_covered", "expected_gate"), [
    (1, 100, "blocked"),
    (0, 94, "failed"),
    (0, 95, "passed"),
])
def test_pr_statement_gate_consumes_only_this_successful_suite(
    tmp_path, monkeypatch, portable_code, lines_covered, expected_gate,
):
    from scripts import check_pr

    seen = []
    actual_run = check_pr.run_check
    root = check_pr.ROOT
    old_folder = tmp_path / "previous"
    old_folder.mkdir()
    (old_folder / "coverage.json").write_text(
        '{"totals": {"covered_lines": 100, "num_statements": 100}}', encoding="utf-8",
    )
    run_folder = tmp_path / "current"
    run_folder.mkdir()
    (run_folder / "coverage.json").write_text(
        json.dumps({"totals": {"covered_lines": lines_covered, "num_statements": 100}}), encoding="utf-8",
    )

    def run(check, current_root, artifacts):
        seen.append((check.name, artifacts))
        if check.name == "pr":
            return {"status": "passed" if portable_code == 0 else "failed", "exit_code": portable_code}
        return actual_run(check, current_root, artifacts)

    monkeypatch.setattr(check_pr, "run_check", run)
    monkeypatch.setattr(check_pr, "checkout_fingerprint", lambda workspace: "stable")
    report = run_profile(root, run_folder, [Check("pr")])
    assert seen == [("pr", run_folder), ("statement-coverage", run_folder)]
    assert report["checks"]["statement-coverage"]["status"] == expected_gate
    assert report["success"] is (expected_gate == "passed")
    assert json.loads((run_folder / "summary.json").read_text(encoding="utf-8")) == report
    assert (run_folder / "statement-coverage.log").is_file()


def test_pr_check_records_full_process_output_and_failed_exit(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k never_run")
    monkeypatch.setenv("PYTEST_PLUGINS", "unwanted_plugin")
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    check = Check(
        "pr", ("-c", "import os, sys; print(os.environ['BSF_TEST_REPORTS_DIR']); "
              "print([os.environ.get(name) for name in "
              "('PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD')]); "
              "print(os.environ['MYPY_CACHE_DIR']); print('stderr', file=sys.stderr); sys.exit(7)"),
    )
    result = run_check(check, tmp_path, tmp_path)
    assert result["status"] == "failed"
    assert result["exit_code"] == 7
    log = (tmp_path / result["log"]).read_text(encoding="utf-8")
    assert f"{sys.executable}" in log
    assert f"\n{tmp_path}\n[None, None, None]\n{os.devnull}\n" in log
    assert "\nstderr\n" in log


def test_pr_rejects_local_contract_changes_even_when_every_gate_passes(tmp_path, monkeypatch):
    from scripts import check_pr, test_benchmark

    def fake_git(root, *args):
        assert root == tmp_path
        return {
            ("rev-parse", "HEAD"): b"head\n",
            ("ls-files", "--stage", "-z"): b"",
            ("ls-files", "--cached", "--others", "--exclude-standard", "-z"): b"",
        }[args]

    local = tmp_path / ".codex-artifacts" / "traceability-local.csv"
    local.parent.mkdir()
    local.write_text("before\n", encoding="utf-8")
    artifacts = local.parent / "session"
    artifacts.mkdir()

    def run(check, current_root, artifacts):
        assert current_root == tmp_path
        if check.name == "pr":
            local.write_text("after\n", encoding="utf-8")
        return {"status": "passed", "exit_code": 0}

    monkeypatch.setattr(test_benchmark, "_git", fake_git)
    monkeypatch.setattr(check_pr, "run_check", run)
    report = run_profile(tmp_path, artifacts, [Check("pr")])
    assert not report["success"]
    assert report["checks"]["pr"]["status"] == report["checks"]["statement-coverage"]["status"] == "passed"
    checkout = report["checks"]["checkout"]
    assert checkout["status"] == "failed"
    assert checkout["before"] != checkout["after"]
    assert "während der Prüfungen geändert" in (artifacts / checkout["log"]).read_text(encoding="utf-8")


@pytest.mark.parametrize("fails_before", [True, False])
def test_pr_fingerprint_error_blocks_the_evidence(tmp_path, monkeypatch, fails_before):
    from scripts import check_pr

    calls = iter((None, None) if fails_before else ("proven-start", None))
    checks = []

    def fingerprint(root):
        if (result := next(calls)) is None:
            raise OSError("fingerprint unavailable")
        return result

    def run(check, root, artifacts):
        checks.append(check.name)
        return {"status": "passed", "exit_code": 0}

    monkeypatch.setattr(check_pr, "checkout_fingerprint", fingerprint)
    monkeypatch.setattr(check_pr, "run_check", run)
    report = run_profile(tmp_path, tmp_path, [Check("pr")])
    assert not report["success"]
    assert checks == ([] if fails_before else ["pr", "statement-coverage"])
    checkout = report["checks"]["checkout"]
    assert checkout["status"] == "failed"
    assert checkout["after"] is None
    assert "fingerprint unavailable" in (tmp_path / checkout["log"]).read_text(encoding="utf-8")
