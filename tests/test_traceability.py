"""Contract checks and counterexamples for the SPEC index."""

import csv
import json
import os

import pytest

from scripts import check_traceability as trace

ADR = "/".join(("docs", "adr", "ADR-0001-example.md"))
SECTIONS = "/".join(("docs", "traceability", "sections.json"))
TESTS = "/".join(("docs", "traceability", "tests.csv"))


def test_repository_traceability(pytestconfig):
    index = None
    if getattr(pytestconfig.option, "bsf_local_contract_index", False) is True and not os.environ.get("CI"):
        index = trace.ROOT / ".codex-artifacts/test-runs/contract-index.json"
    trace.check(trace.ROOT, index_path=index)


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


@pytest.mark.parametrize("use_index", [False, True])
def test_definition_inventory_observes_same_size_rewrites(project, monkeypatch, use_index):
    monkeypatch.delenv("CI", raising=False)
    index = project / "names.json" if use_index else None
    path = project / "tests/integration/test_example.py"
    source = path.read_text(encoding="utf-8")
    trace.check(project, index_path=index)
    before_index = index.read_bytes() if index is not None else None
    previous = path.stat()
    path.write_text(source.replace("test_total", "test_wrong"), encoding="utf-8")
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    with pytest.raises(ValueError, match="test_wrong"):
        trace.check(project, index_path=index)
    path.write_text(source.replace("async def", "async !!!"), encoding="utf-8")
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    with pytest.raises(SyntaxError, match="invalid syntax"):
        trace.check(project, index_path=index)
    if index is not None:
        assert index.read_bytes() == before_index
    path.write_text(source, encoding="utf-8")
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    trace.check(project, index_path=index)
    model = project / "model.py"
    previous = model.stat()
    model.write_text("class Site:\n    def other(self): pass\n", encoding="utf-8")
    os.utime(model, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    with pytest.raises(ValueError, match=r"Symbol fehlt: .*Site\.total"):
        trace.check(project, index_path=index)


def test_local_python_index_reuses_unchanged_names_in_each_mode(project, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    index = project / ".cache/names.json"
    model = (project / "model.py").read_text(encoding="utf-8")
    (project / "tests/copied_model.py").write_text(model, encoding="utf-8")
    test = (project / "tests/integration/test_example.py").read_text(encoding="utf-8")
    expected = trace.check(project)
    assert trace.check(project, index_path=index) == expected

    parse = trace.ast.parse
    parsed = []

    def observe(source, *args, **kwargs):
        if source in (model, test):
            parsed.append(source)
        return parse(source, *args, **kwargs)

    monkeypatch.setattr(trace.ast, "parse", observe)
    assert trace.check(project, index_path=index) == expected
    assert parsed == []
    assert trace.check(project) == expected
    assert parsed == [model, model, test]
    parsed.clear()
    monkeypatch.setenv("CI", "true")
    assert trace.check(project, index_path=index) == expected
    assert parsed == [model, model, test]


def test_local_python_index_rescans_added_and_deleted_files(project, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    index = project / "names.json"
    trace.check(project, index_path=index)
    before = index.read_bytes()
    initial = project / "tests/integration/test_example.py"
    added = initial.with_name("test_copy.py")
    added.write_bytes(initial.read_bytes())
    with pytest.raises(ValueError, match=r"Ohne Zuordnung: .*test_copy\.py::TestSite\.test_total"):
        trace.check(project, index_path=index)
    added.unlink()
    initial.unlink()
    with pytest.raises(ValueError, match=r"Verwaist: .*test_example\.py::TestSite\.test_total"):
        trace.check(project, index_path=index)
    assert index.read_bytes() == before


@pytest.mark.parametrize("damage", ["json", "names", "version"])
def test_local_python_index_rebuilds_invalid_entries(project, monkeypatch, damage):
    monkeypatch.delenv("CI", raising=False)
    index = project / "names.json"
    expected = trace.check(project, index_path=index)
    before = index.read_bytes()
    if damage == "json":
        index.write_bytes(before[:-1])
    else:
        data = json.loads(before)
        if damage == "version":
            data["version"][1] = "Different Python version"
        else:
            next(iter(data["entries"].values())).append("unknown")
        index.write_text(json.dumps(data), encoding="utf-8")
    assert trace.check(project, index_path=index) == expected
    assert index.read_bytes() == before


@pytest.mark.parametrize("kind", ["file", "parent"])
@pytest.mark.parametrize("mode", ["native", "simulated"])
def test_local_python_index_refuses_symlink_destination(project, monkeypatch, tmp_path_factory, kind, mode):
    monkeypatch.delenv("CI", raising=False)
    outside = tmp_path_factory.mktemp("index-external")
    target = outside / "names.json"
    target.write_bytes(b"keep this external file")
    link = project / "link"
    index = link if kind == "file" else link / target.name
    linked = False
    if mode == "native":
        try:
            link.symlink_to(target if kind == "file" else outside, target_is_directory=kind == "parent")
        except (OSError, NotImplementedError):
            # Some environments require extra privileges for native links.
            pass
        else:
            linked = True
    if not linked:
        resolve = type(index).resolve
        resolved_target = target.resolve()

        def redirected(path, *args, **kwargs):
            if path == index:
                return resolved_target
            return resolve(path, *args, **kwargs)

        monkeypatch.setattr(type(index), "resolve", redirected)
    assert trace.check(project, index_path=index) == trace.check(project)
    assert target.read_bytes() == b"keep this external file"
    if linked:
        assert link.is_symlink()
    else:
        assert not link.exists()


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
