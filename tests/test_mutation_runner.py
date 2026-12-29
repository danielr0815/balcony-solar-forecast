"""The mutation gate must reject false positives and isolate concurrent probes."""

import json
import subprocess
from threading import Barrier
from xml.etree import ElementTree as ET

import pytest

from scripts import mutation_smoke as runner


def test_selection_combines_named_cases_and_groups():
    selected = runner.select_cases(["group-clamp", "group-clamp"], ["fetcher"])
    assert [case.name for case in selected] == [
        "group-clamp", "zero-temperature", "hourly-grid-gap", "premature-retry-stop",
    ]
    assert all(case.file.startswith("core/") for case in runner.select_cases([], ["core"]))
    assert all("/" not in case.file for case in runner.select_cases([], ["ha"]))


@pytest.mark.parametrize("selection", [
    ["--case", "unknown"], ["--case", ""], ["--group", "missing"], ["--jobs", "0"], ["--jobs", "9"],
])
def test_cli_rejects_invalid_selection_and_reports_failure(tmp_path, selection):
    report = tmp_path / "report.json"
    assert runner.main([*selection, "--report", str(report)]) == 1
    summary = json.loads(report.read_text())
    assert summary["success"] is False
    assert summary["cases"] == []


def test_baseline_requires_exact_passing_nodes():
    target = "tests/core/test_limits.py::TestLimits::test_pair[value]"
    result = ET.Element("testcase", classname="tests.core.test_limits.TestLimits", name="test_pair[other]")
    assert not runner.baseline_passed([result], [target])
    result.set("name", "test_pair[value]")
    assert runner.baseline_passed([result], [target])
    assert not runner.baseline_passed([result, result], [target])
    ET.SubElement(result, "skipped")
    assert not runner.baseline_passed([result], [target])


def test_parallel_cases_isolate_sources_and_report_each_result(tmp_path, monkeypatch):
    baseline_source = "limit = 10\nthreshold = 20\n"
    file = runner.COMPONENT / "core/limits.py"
    (tmp_path / file).parent.mkdir(parents=True)
    (tmp_path / file).write_text(baseline_source)
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "pyproject.toml").touch()
    cases = (
        runner.Mutation("limit", "core/limits.py", "limit = 10", "limit = 11", "tests/test_limits.py::test_limit"),
        runner.Mutation("threshold", "core/limits.py", "threshold = 20", "threshold = 21",
                        "tests/test_limits.py::test_threshold[edge]"),
    )
    together = Barrier(2, timeout=5)

    def fake_pytest(root, targets, report):
        source = (root / file).read_text()
        suite = ET.Element("testsuite")
        for target in targets:
            name = target.split("::")[-1]
            row = ET.SubElement(suite, "testcase", classname="tests.test_limits", name=name)
            if source == baseline_source:
                continue
            together.wait()
            if target == cases[0].test:
                assert source == "limit = 11\nthreshold = 20\n"
            else:
                assert source == "limit = 10\nthreshold = 21\n"
                row.set("name", "test_threshold[different_edge]")
            failure = ET.SubElement(row, "failure", message="assert False")
            failure.text = f"tests/test_limits.py:3: in {name.partition('[')[0]}\nE   assert False"
        ET.ElementTree(suite).write(report)
        return subprocess.CompletedProcess([], int(source != baseline_source), "", "")

    report = tmp_path / "summary.json"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "CASES", cases)
    monkeypatch.setattr(runner, "run_tests", fake_pytest)
    assert runner.main(["--jobs", "2", "--report", str(report)]) == 1
    assert (tmp_path / file).read_text() == baseline_source
    summary = json.loads(report.read_text())
    assert set(summary) == {"success", "duration_seconds", "cases"}
    assert summary["success"] is False
    assert [(case["name"], case["success"]) for case in summary["cases"]] == [("limit", True), ("threshold", False)]
    assert all(set(case) == {"name", "success", "duration_seconds"} for case in summary["cases"])
    assert all(case["duration_seconds"] > 0 for case in summary["cases"])
