"""Git and contract counterexamples for the short local test profiles."""
import os
import shutil
import subprocess

import pytest

from scripts import test_impact as runner
from scripts import test_selection as selection
from scripts.mutation_smoke import CASES, mutate
from scripts.test_selection import COMPONENT, ROOT, SMOKE, changed_names, select


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=Regression", "-c", "user.email=local@example.invalid",
                    "-c", "commit.gpgsign=false", *args], cwd=root, capture_output=True, check=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # A caller such as a Git hook may point at a real index outside cwd.
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    git(tmp_path, "init", "-q", "--template=")
    folder = tmp_path / "docs" / "traceability"
    folder.mkdir(parents=True)
    for name in ("bindings.csv", "symbols.csv"):
        shutil.copyfile(ROOT / "docs" / "traceability" / name, folder / name)
    core = tmp_path / COMPONENT / "core"
    core.mkdir(parents=True)
    (core / "bias.py").write_text("def _low_light_scalar():\n    return 1\n")
    (core / "measurement_quality.py").write_text("def unexpected_dark_ac():\n    return False\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "test fixture")
    return tmp_path


def test_diff_combines_index_worktree_new_tests_and_base(repo):
    core = repo / COMPONENT / "core"
    (core / "bias.py").write_text("def _low_light_scalar():\n    return 2\n")
    git(repo, "add", ".")
    (core / "measurement_quality.py").write_text("def unexpected_dark_ac():\n    return True\n")
    (repo / "tests").mkdir()
    (repo / "tests/test_added.py").write_text("def test_new(): pass\n")
    plan = select(repo)
    assert not plan.limited
    assert "tests/test_added.py::test_new" in plan.portable
    assert {"REQ-LRN-0119", "REQ-EVA-0056"} <= plan.rules
    git(repo, "commit", "-qm", "feature")
    assert "REQ-LRN-0119" not in select(repo).rules
    assert "REQ-LRN-0119" in select(repo, base="HEAD~1").rules


def test_deleted_symbols_and_decorated_methods_use_both_diff_sides(repo):
    (repo / COMPONENT / "core/bias.py").unlink()
    assert "REQ-LRN-0119" in select(repo).rules
    before = "class C:\n  @first\n  async def old(self):\n    pass\n"
    assert changed_names(before, before.replace("old", "new")) == {"C.old", "C.new"}
    assert changed_names(before, before.replace("first", "second")) == {"C.old"}
    assert selection.node_id("tests/test_t.py::TestLimits.test_pair") == "tests/test_t.py::TestLimits::test_pair"


@pytest.mark.parametrize("problem", ["empty", "unknown", "bad-index", "bad-base", "syntax", "shared"])
def test_fallback_is_bounded_and_never_accepted_as_feature(repo, problem):
    if problem == "unknown":
        (repo / "new.json").write_text("{}")
    if problem == "bad-index":
        (repo / "docs/traceability/bindings.csv").write_text("bad\n")
    if problem == "syntax":
        (repo / COMPONENT / "core/bias.py").write_text("def")
    if problem == "shared":
        (repo / COMPONENT / "core/types.py").write_text("class SiteConfig: pass")
    plan = select(repo, base="missing" if problem == "bad-base" else None)
    assert plan.limited
    assert plan.portable == set(SMOKE)
    assert not plan.lifecycle


def test_manual_focus_is_visible_and_ha_has_own_process(repo):
    (repo / "unrelated.txt").touch()
    plan = select(repo, req="REQ-LRN-0119")
    assert plan.manual and plan.paths == {"unrelated.txt"}
    assert len(plan.portable) >= 9 and all(t.startswith("tests/core/") for t in plan.portable)
    full = select(repo, feature="cards", impact=True)
    assert "tests/integration/test_measurement_history.py" in full.lifecycle
    assert not any(t.startswith("tests/integration/") for t in full.portable)
    assert set(selection.CONTRACTS) <= full.portable
    assert not set(selection.CONTRACTS).intersection(plan.portable)


def test_preview_never_invokes_pytest(monkeypatch, capsys):
    monkeypatch.setattr(runner, "run", lambda *_a, **_kw: pytest.fail("ran tests during preview"))
    assert runner.main(["--req", "REQ-LRN-0119", "--explain"]) == 0
    assert "test_sustained_low_power_corrects_conservatively" in capsys.readouterr().out


def test_historical_regressions_and_card_scope(repo):
    assert "tests/core/test_winter_intraday.py::test_repeated_timestamps_cannot_supply_low_light_coverage" in (
        select(repo, feature="intraday").portable)
    for feature in ("intraday", "comparison"):
        quick = select(repo, feature=feature)
        assert not quick.limited and quick.deferred
        assert all(t.startswith("tests/core/") for t in quick.portable)
        assert any("test_measurement_regression" in t for t in quick.portable)
        assert "tests/integration/test_recorder_learning.py" in select(repo, feature=feature, impact=True).lifecycle
    dark = select(repo, req="REQ-EVA-0056")
    assert "tests/core/test_measurement_regression.py::test_night_guard_sign_threshold_and_closed_interval" in dark.portable
    assert all(t.startswith("tests/core/") for t in dark.portable)
    assert selection.CARD_TEST in select(repo, feature="cards").portable
    assert "tests/test_dark_ac.py::test_dark_ac_blocks_projection_and_calibration" in (
        select(repo, feature="dark-ac", impact=True).portable)


def test_every_mutation_selects_its_own_regression(monkeypatch):
    # The selector reads the ordinary register. Only the test knows the
    # mutation text and the expected regression, including its target class.
    assert len(CASES) >= 50
    index = selection.Index(ROOT)
    monkeypatch.setattr(selection, "Index", lambda root: index)
    for case in CASES:
        path = COMPONENT + case.file
        source = (ROOT / path).read_text(encoding="utf-8")
        pair = (source, mutate(source, case))
        monkeypatch.setattr(selection, "changes", lambda *_args, path=path: ("HEAD", {path}))
        monkeypatch.setattr(selection, "source_pair", lambda *_args, pair=pair: pair)
        plan = select()
        assert not plan.limited, (case.name, plan.limited)
        assert case.test.partition("[")[0] in plan.portable, case.name


def test_incomplete_run_cannot_silently_pass(monkeypatch, tmp_path, capsys):
    plan = selection.Plan()
    plan.fallback("Unbekannt")
    monkeypatch.setattr(runner, "select", lambda **kwargs: plan)
    monkeypatch.setattr(runner, "REPORTS", tmp_path)
    called = []
    monkeypatch.setattr(runner, "run", lambda profile, args, **kwargs: called.append(args) or 0)
    assert runner.main([]) == 2
    assert set(SMOKE) <= set(called[0])
    assert "make test-pr" in capsys.readouterr().out


def test_focus_separates_lifecycle_and_portable(monkeypatch):
    called = []
    monkeypatch.setattr(runner, "run", lambda profile, args, **kwargs: called.append(args) or 0)
    monkeypatch.setenv("TESTS", "tests/integration/test_example.py")
    assert runner.main(["--focus"]) == 0
    assert "--confcutdir=tests/integration" in called[0]
    for targets in ("tests/integration", "tests/./integration/example.py", "tests/core/../integration"):
        monkeypatch.setenv("TESTS", targets)
        assert runner.main(["--focus"]) == 0
        assert "--confcutdir=tests/integration" in called[-1]
    for targets in ("", "tests/integration/test_a.py tests/test_b.py", "tests/integration tests/core",
                    "tests/../scripts", "-k something"):
        monkeypatch.setenv("TESTS", targets)
        with pytest.raises(SystemExit):
            runner.main(["--focus"])


def test_staged_version_hidden_by_worktree_is_not_accepted(repo):
    path = repo / COMPONENT / "core/bias.py"
    original = path.read_text()
    path.write_text(original.replace("return 1", "return 2"))
    git(repo, "add", ".")
    for value in (1, 3):
        path.write_text(original.replace("return 1", f"return {value}"))
        plan = select(repo)
        assert "REQ-LRN-0119" in plan.rules
        assert any("Index" in reason for reason in plan.limited)
        assert set(SMOKE) <= plan.portable


def test_removed_symbol_resolves_against_old_register(repo):
    path = repo / COMPONENT / "core/bias.py"
    path.unlink()
    catalog = repo / "docs/traceability/symbols.csv"
    catalog.write_text("".join(line for line in catalog.read_text().splitlines(True)
                               if "bias.py::_low_light_scalar," not in line))
    assert "REQ-LRN-0119" in select(repo).rules


def test_cards_dispatch_real_js_regression_and_scope(repo):
    scope = select(repo, req="REQ-SEC-0008")
    assert {selection.CARD_TEST.replace("selection", scenario)
            for scenario in ("scope_day", "scope_week")} <= scope.portable
    assert selection.FRONTEND + "::test_cards_rollover_and_health_roles" in scope.portable
    assert selection.FRONTEND + "::test_power_card_runtime_harness" in select(repo, req="REQ-UI-0029").portable
    folder = repo / "tests/harness"
    folder.mkdir(parents=True)
    (folder / "cards_production_coverage.mjs").touch()
    assert selection.FRONTEND + "::test_cards_production_window_and_calculation_time" in select(repo).portable
    (folder / "cards_daily_revisions.mjs").touch()
    assert selection.FRONTEND + "::test_cards_daily_revisions" in select(repo).portable
    (folder / "unknown_harness.mjs").touch()
    assert select(repo).limited


def test_explain_cannot_start_focus_or_mutations(monkeypatch):
    monkeypatch.setenv("TESTS", "tests/core")
    monkeypatch.setattr(runner, "run", lambda *_a, **_kw: pytest.fail("ran tests"))
    for mode in ("--focus", "--mutations"):
        with pytest.raises(SystemExit):
            runner.main([mode, "--explain"])
