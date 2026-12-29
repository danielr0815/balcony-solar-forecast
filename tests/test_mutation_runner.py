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


def make_source(tmp_path, file, source):
    (tmp_path / file).parent.mkdir(parents=True)
    (tmp_path / file).write_text(source)
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "pyproject.toml").touch()


def test_duplicate_mutation_names_cannot_hide_a_survivor(tmp_path, monkeypatch, capsys):
    make_source(tmp_path, runner.COMPONENT / "core/limits.py", "limit = 10\nthreshold = 20\n")
    (tmp_path / "tests/test_limits.py").write_text(
        "from custom_components.balcony_solar_forecast.core.limits import limit\n"
        "\n"
        "def test_limit():\n"
        "    assert limit == 10\n",
    )
    cases = (
        runner.Mutation("duplicate", "core/limits.py", "threshold = 20", "threshold = 21", "tests/test_limits.py::test_limit"),
        runner.Mutation("duplicate", "core/limits.py", "limit = 10", "limit = 11", "tests/test_limits.py::test_limit"),
    )
    report = tmp_path / "report.json"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "CASES", cases)

    assert runner.main(["--report", str(report)]) == 1
    summary = json.loads(report.read_text())
    assert summary["success"] is False
    assert summary["cases"] == []
    assert "Duplicate mutation case name: duplicate" in capsys.readouterr().err
    with pytest.raises(ValueError, match="Duplicate mutation case name: duplicate"):
        runner.run_cases(cases, jobs=2)


def test_parallel_cases_isolate_sources_and_report_each_result(tmp_path, monkeypatch):
    baseline_source = "limit = 10\nthreshold = 20\nminimum = 30\nmaximum = 40\n"
    file = runner.COMPONENT / "core/limits.py"
    make_source(tmp_path, file, baseline_source)
    cases = (
        runner.Mutation("limit", "core/limits.py", "limit = 10", "limit = 11", "tests/test_limits.py::test_limit"),
        runner.Mutation("threshold", "core/limits.py", "threshold = 20", "threshold = 21",
                        "tests/test_limits.py::test_threshold[edge]"),
        runner.Mutation("minimum", "core/limits.py", "minimum = 30", "minimum = 31", "tests/test_limits.py::test_minimum"),
        runner.Mutation("maximum", "core/limits.py", "maximum = 40", "maximum = 41", "tests/test_limits.py::test_maximum"),
    )
    expected_sources = {
        cases[0].test: "limit = 11\nthreshold = 20\nminimum = 30\nmaximum = 40\n",
        cases[1].test: "limit = 10\nthreshold = 21\nminimum = 30\nmaximum = 40\n",
        cases[2].test: "limit = 10\nthreshold = 20\nminimum = 31\nmaximum = 40\n",
        cases[3].test: "limit = 10\nthreshold = 20\nminimum = 30\nmaximum = 41\n",
    }
    together = Barrier(4, timeout=5)

    def fake_pytest(root, targets, report):
        source = (root / file).read_text()
        suite = ET.Element("testsuite")
        for target in targets:
            name = target.split("::")[-1]
            row = ET.SubElement(suite, "testcase", classname="tests.test_limits", name=name)
            if source == baseline_source:
                continue
            together.wait()
            assert source == expected_sources[target]
            if target == cases[1].test:
                row.set("name", "test_threshold[different_edge]")
            failure = ET.SubElement(row, "failure", message="assert False")
            failure.text = f"tests/test_limits.py:3: in {name.partition('[')[0]}\nE   assert False"
        ET.ElementTree(suite).write(report)
        return subprocess.CompletedProcess([], int(source != baseline_source), "", "")

    report = tmp_path / "summary.json"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "CASES", cases)
    monkeypatch.setattr(runner, "run_tests", fake_pytest)
    assert runner.main(["--jobs", "4", "--report", str(report)]) == 1
    assert (tmp_path / file).read_text() == baseline_source
    summary = json.loads(report.read_text())
    assert set(summary) == {"success", "duration_seconds", "cases"}
    assert summary["success"] is False
    assert [(case["name"], case["success"]) for case in summary["cases"]] == [
        ("limit", True), ("threshold", False), ("minimum", True), ("maximum", True),
    ]
    assert all(set(case) == {"name", "success", "duration_seconds"} for case in summary["cases"])
    assert all(case["duration_seconds"] > 0 for case in summary["cases"])


def test_timings_prioritize_longest_without_reordering_baseline_or_report(tmp_path, monkeypatch, capsys):
    make_source(tmp_path, runner.COMPONENT / "core/limits.py", "value = 1\n")
    names = ["new-a", "short", "long-b", "invalid", "long-a", "new-b"]
    cases = tuple(runner.Mutation(name, "core/limits.py", "1", "2",
                                  f"tests/test_limits.py::test_{name.replace('-', '_')}") for name in names)
    timings = tmp_path / "prior.json"
    timings.write_text(json.dumps({"success": True, "cases": [
        {"name": name, "success": True, "duration_seconds": duration}
        for name, duration in [
            ("long-a", 4), ("long-b", 4), ("short", 1), ("invalid", "7"), ("new-b", 10**309), ("retired", 10),
        ]
    ]}))

    def fake_baseline(root, targets, report):
        assert targets == [case.test for case in cases]
        suite = ET.Element("testsuite")
        for target in targets:
            ET.SubElement(suite, "testcase", classname="tests.test_limits", name=target.split("::")[-1])
        ET.ElementTree(suite).write(report)
        return subprocess.CompletedProcess([], 0, "", "")

    scheduled = []

    def fake_case(snapshot, work, case):
        scheduled.append(case.name)
        return True, 1.0, case.name

    report = tmp_path / "report.json"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "CASES", cases)
    monkeypatch.setattr(runner, "run_tests", fake_baseline)
    monkeypatch.setattr(runner, "run_case", fake_case)

    assert runner.main(["--jobs", "1", "--timings", str(timings), "--report", str(report)]) == 0
    assert scheduled == ["long-b", "long-a", "short", "new-a", "invalid", "new-b"]
    assert [case["name"] for case in json.loads(report.read_text())["cases"]] == names
    assert capsys.readouterr().out.splitlines()[1:] == names


@pytest.mark.parametrize("content", [None, "{", "[]", '{"success": false, "cases": []}'])
def test_unavailable_timings_fall_back(tmp_path, capsys, content):
    path = tmp_path / "timings.json"
    if content is not None:
        path.write_text(content)
    assert runner.load_timings(path) == {}
    assert "Mutation timings unavailable" in capsys.readouterr().err
