"""Counterexamples for stable identifiers and generated contract views."""

import json

import pytest

from scripts import trace_ids


def test_duplicate_identity_is_rejected():
    with pytest.raises(ValueError, match="Doppelte ID"):
        trace_ids.insert({"UC-0001": {}}, "UC-0001", {})


@pytest.mark.parametrize("value", ["", "TEST-00002", "TEST-00001 TEST-00001"])
def test_reference_must_exist_once(value):
    with pytest.raises(ValueError, match="Verknüpfung"):
        trace_ids.references(value, {"TEST-00001": {}}, "Muttertest")


def test_retired_identity_cannot_be_reused(tmp_path):
    (tmp_path / "ids.txt").write_text("UC-0001 ersetzt durch UC-0002\nUC-0002\n", encoding="utf-8")
    trace_ids.check_ledger(tmp_path, {"UC-0002"})
    with pytest.raises(ValueError, match="Register"):
        trace_ids.check_ledger(tmp_path, {"UC-0001", "UC-0002"})
    with pytest.raises(ValueError, match="Nicht registriert"):
        trace_ids.check_ledger(tmp_path, {"UC-0002", "UC-0003"})


def test_stale_output_is_rejected_without_writing(tmp_path):
    target = tmp_path / "contract.md"
    trace_ids.sync(target, "old", True)
    with pytest.raises(ValueError, match="Veraltet"):
        trace_ids.sync(target, "new", False)
    assert target.read_text(encoding="utf-8") == "old"


def test_html_and_json_render_source_as_data(tmp_path):
    graph = {"requirements": {}, "tests": {}, "cases": {"UC-0001": "</script>"}}
    trace_ids.export_graph(tmp_path, graph)
    assert json.loads((tmp_path / "graph.json").read_text(encoding="utf-8")) == graph
    assert (tmp_path / "index.html").read_text(encoding="utf-8").count("</script>") == 1


@pytest.mark.parametrize(("change", "replacement", "error"), [
    ("REQ-SYS-0001", "REQ-CFG-0001", "Bezug"),
    ("UC-0001", "UC-0002", "Bezug"),
    ("**Abnahme**", "Fehlt", "Regelformat"),
    ('id="req-sys-0001"', 'id="wrong"', "Sprungziel"),
])
def test_catalog_rejects_broken_contracts(tmp_path, change, replacement, error):
    (tmp_path / "USE-CASES.md").write_text("## UC-0001 · Setup\nFlow\n", encoding="utf-8")
    rule = ('# SYS · System\n\n<a id="req-sys-0001"></a>\n### REQ-SYS-0001 · Setup\n\n'
            'Rule\n\n**Abnahme** Expected\n\n**Bezug** §1 · UC-0001\n')
    path = tmp_path / "SYS.md"
    path.write_text(rule, encoding="utf-8")
    trace_ids.read_catalog(tmp_path, {"1": {}})
    path.write_text(rule.replace(change, replacement), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        trace_ids.read_catalog(tmp_path, {"1": {}})


@pytest.mark.parametrize(("test", "anchor", "message"), [
    ("tests/example.py::test_typo", "1", "Ohne Zuordnung"),
    ("tests/example.py::test_real", "2", "Zuordnung ungültig"),
])
def test_bad_input_preserves_all_existing_views(tmp_path, monkeypatch, test, anchor, message):
    """REQ-QUA-0025 · a rejected generation must leave the previous version intact."""
    from scripts import check_traceability as trace

    folder = tmp_path / "docs" / "requirements"
    index = tmp_path / "docs" / "traceability"
    (folder / "details").mkdir(parents=True)
    index.mkdir()
    files = {
        folder / "USE-CASES.md": "## UC-0001 · Setup\nFlow\n",
        folder / "SYS.md": ('# SYS · System\n\n<a id="req-sys-0001"></a>\n### REQ-SYS-0001 · Setup\n\n'
                            'Rule\n\n**Abnahme** Expected\n\n**Bezug** §1 · UC-0001\n'),
        folder / "details" / "01.md": "## §1 Contract\n",
        folder / "ids.txt": "UC-0001\nREQ-SYS-0001\nREQ-SYS-0002\nTEST-00001\n",
        index / "sections.json": '{"1":{"id":"REQ-SYS-0002","case":"UC-0001","requirement":"Rule","symbols":["model.py"],"adrs":[]}}',
        index / "symbols.csv": "symbol,requirements\nmodel.py,REQ-SYS-0001\n",
        index / "bindings.csv": f"id,test,requirements,related,anchors\nTEST-00001,{test},REQ-SYS-0001,,{anchor}\n",
        tmp_path / "model.py": "",
    }
    views = {folder / "README.md": "old index", index / "tests.csv": "old tests",
             folder.parent / "SPEC.md": trace_ids.MARKER + "\nold contract"}
    for path, content in (files | views).items():
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(trace, "inventory", lambda root: ["tests/example.py::test_real"])
    with pytest.raises(ValueError, match=message):
        trace.check(tmp_path, write=True)
    assert {p: p.read_text(encoding="utf-8") for p in views} == views


def test_section_alone_cannot_cover_a_test_or_link_mutation(tmp_path):
    """The same section can contain electrically unrelated behaviours."""
    folder = tmp_path / "docs" / "traceability"
    folder.mkdir(parents=True)
    path = folder / "bindings.csv"
    header = "id,test,requirements,related,anchors\n"
    rules = {"REQ-ELE-0001": {"scope": True}, "REQ-ELE-0002": {}, "REQ-ELE-0003": {}}
    target = "TEST-00001,tests/test_clamp.py::TestLimits.test_pair,REQ-ELE-0001 REQ-ELE-0002,,\n"
    mutation = "TEST-00002,scripts/mutation_smoke.py::group-clamp,REQ-ELE-0001 REQ-ELE-0003,TEST-00001,\n"
    path.write_text(header + target.replace(" REQ-ELE-0002", ""), encoding="utf-8")
    with pytest.raises(ValueError, match="Einzelregel.*TEST-00001"):
        trace_ids.read_links(tmp_path, {}, {}, rules)
    path.write_text(header + target + mutation, encoding="utf-8")
    with pytest.raises(ValueError, match="Mutation und Regression"):
        trace_ids.read_links(tmp_path, {}, {}, rules)
    path.write_text(header + target + mutation.replace("REQ-ELE-0003", "REQ-ELE-0002"), encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    runner = tmp_path / "scripts/mutation_smoke.py"
    case = 'CASES = (Mutation("group-clamp", "file", "a", "b", "tests/test_clamp.py::TestLimits::test_pair[2]"),)'
    runner.write_text(case.replace("test_pair", "test_other"), encoding="utf-8")
    with pytest.raises(ValueError, match="Falsches Mutationsziel TEST-00002"):
        trace_ids.read_links(tmp_path, {}, {}, rules)
    runner.write_text(case, encoding="utf-8")
    _, tests = trace_ids.read_links(tmp_path, {}, {}, rules)
    assert tests["TEST-00002"]["related"] == ["TEST-00001"]


def test_unlinked_automated_requirement_is_reported_by_id():
    rules = {
        "REQ-QUA-0004": {"tests": []},
        "REQ-ELE-0001": {"tests": [], "scope": True},
        "REQ-ELE-0002": {"tests": []},
    }
    with pytest.raises(ValueError, match="Testbezug fehlt für REQ-ELE-0002"):
        trace_ids.check_evidence(rules)
    rules["REQ-ELE-0002"]["tests"].append("TEST-00001")
    trace_ids.check_evidence(rules)
    assert "PR" in rules["REQ-QUA-0004"]["manual"]
