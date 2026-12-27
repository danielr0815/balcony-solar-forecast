"""Contract checks and counterexamples for the SPEC index."""

import csv
import json

import pytest

from scripts import check_traceability as trace

ADR = "/".join(("docs", "adr", "ADR-0001-example.md"))
SECTIONS = "/".join(("docs", "traceability", "sections.json"))
TESTS = "/".join(("docs", "traceability", "tests.csv"))


def test_repository_traceability():
    trace.check(trace.ROOT)


@pytest.fixture
def project(tmp_path):
    files = {
        "docs/SPEC.md": "## §1 Contract\n",
        ADR: "# ADR-0001: Decision\nStatus: Accepted\n",
        SECTIONS: json.dumps({"1": {
            "requirement": "Example", "symbols": ["model.py::Site.total", "card.js::Card.show"],
            "adrs": ["0001"],
        }}),
        TESTS: (
            "test,sections,anchors\n"
            "tests/integration/test_example.py::TestSite.test_total,1,1\n"
            "scripts/validation/browser_cards.mjs::checkLayout,1,\n"
            "tests/harness/example.mjs::local time,1,\n"
            "scripts/mutation_smoke.py::wrong-unit,1,\n"
            "scripts/tests/example.ps1,1,\n"
        ),
        "model.py": "class Site:\n    def total(self): pass\n",
        "card.js": "class Card {\n  show() {}\n}\n",
        "tests/integration/test_example.py": (
            "class TestSite:\n    @pytest.mark.parametrize('day', [1, 2])\n"
            "    async def test_total(self, day): pass\n"
        ),
        "scripts/validation/browser_cards.mjs": "async function checkLayout() {}",
        "tests/harness/example.mjs": 'test("local time", () => {});',
        "scripts/mutation_smoke.py": 'CASES = (Mutation("wrong-unit", "file", "a", "b", "tests/integration/test_example.py::TestSite::test_total"),)',
        "scripts/tests/example.ps1": "exit 0",
    }
    for file, text in files.items():
        path = tmp_path / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_export_resolves_class_parameters_once_and_preserves_adr_status(project):
    trace.export(project, *trace.check(project))
    with (project / "matrix.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert ["1", "ADR", ADR, "Accepted"] in rows
    assert ["1", "source", "card.js::Card.show", ""] in rows
    assert [r for r in rows if r[1] == "anchor"] == [
        ["1", "anchor", "tests/integration/test_example.py::TestSite.test_total", ""]
    ]


@pytest.mark.parametrize(("file", "before", "after", "error"), [
    ("docs/SPEC.md", "§1", "§2", "SPEC-Abschnitte"),
    ("docs/SPEC.md", "Contract", "Contract\n## §1 Duplicate", "doppelt"),
    (SECTIONS, "0001", "0002", "ADR fehlt"),
    (ADR, "Status:", "Note:", "Status"),
    ("model.py", "Site", "Other", "Symbol fehlt"),
    ("card.js", "Card", "Other", "Symbol fehlt"),
    ("tests/integration/test_example.py", "test_total", "test_renamed", "Verwaist"),
    ("tests/integration/test_example.py", "pass", "pass\ndef test_new(): pass", "test_new"),
    ("tests/harness/example.mjs", "local time", "new case", "new case"),
    ("tests/harness/example.mjs", 'test("local time"', 'for (const day of days) test(`new ${day}`', "new "),
    ("scripts/validation/browser_cards.mjs", "checkLayout", "checkNew", "checkNew"),
    ("scripts/mutation_smoke.py", "wrong-unit", "wrong-day", "wrong-day"),
    (TESTS, "test_total,1,1", "test_total,1,", "Testanker fehlen"),
    (TESTS, "example.ps1,1,", "example.ps1,2,", "Zuordnung ungültig"),
    (TESTS, "example.ps1,1,", "example.ps1,1,2", "Zuordnung ungültig"),
    (TESTS, "example.ps1,1,", "example.ps1,1,\nscripts/tests/example.ps1,1,", "doppelt"),
])
def test_broken_contract_is_rejected(project, file, before, after, error):
    path = project / file
    path.write_text(path.read_text(encoding="utf-8").replace(before, after), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        trace.check(project)


def test_local_supplement_cannot_hide_missing_ci_entries(project, monkeypatch):
    (project / "scripts/tests/extra.ps1").touch()
    local = project / ".codex-artifacts/traceability-local.csv"
    local.parent.mkdir()
    local.write_text("test,sections,anchors\nscripts/tests/extra.ps1,1,\n", encoding="utf-8")
    monkeypatch.delenv("CI", raising=False)
    trace.check(project)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(ValueError, match="extra.ps1"):
        trace.check(project)


@pytest.mark.parametrize("heading", ["Implementierungsstand am 27.12.2026", "Entscheidung"])
def test_current_adr_requires_each_section_backlink(project, heading):
    # The ADR is already indexed under §1. A second explicit reference needs its own link.
    spec = project / "docs/SPEC.md"
    spec.write_text("## §1 Contract\n## §2 Other\n", encoding="utf-8")
    index = json.loads((project / SECTIONS).read_text(encoding="utf-8"))
    index["2"] = dict(index["1"], adrs=[])
    (project / SECTIONS).write_text(json.dumps(index), encoding="utf-8")
    tests = project / TESTS
    tests.write_text(tests.read_text(encoding="utf-8").replace("test_total,1,1", "test_total,1 2,1 2"),
                     encoding="utf-8")
    path = project / ADR
    prefix = path.read_text(encoding="utf-8") + f"\n## {heading}\n"
    path.write_text(prefix + "§1\n## Historie\n§2\n", encoding="utf-8")
    trace.check(project)
    path.write_text(prefix + "§1 und §2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ADR-0001.*§2"):
        trace.check(project)
