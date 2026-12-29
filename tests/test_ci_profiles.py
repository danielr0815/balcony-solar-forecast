"""Exercise the actual Validate scripts with local stand-ins for external tools."""

import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import ci_history, mutation_smoke

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = ROOT / ".devcontainer"


def workflow(name="validate"):
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((ROOT / ".github/workflows" / f"{name}.yml").read_text(encoding="utf-8"))


def step(job, name):
    item, = (item for item in job["steps"] if item.get("name") == name)
    return item


@pytest.fixture
def shell(tmp_path):
    if not shutil.which("bash") or os.name != "posix":
        pytest.skip("Linux container scripts require a POSIX shell")
    tools = tmp_path / "bin"
    tools.mkdir()

    def run(*args, **variables):
        env = dict(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}", HOME=str(tmp_path),
                   RUNNER_TEMP=str(tmp_path), **variables)
        return subprocess.run(["bash", "-eo", "pipefail", *args], env=env, cwd=tmp_path,
                              capture_output=True, text=True, timeout=10)

    def stub(command, body):
        path = tools / command
        path.write_text("#!/usr/bin/env bash\nset -eu\n" + body + "\n")
        path.chmod(0o755)

    return run, stub


def test_container_scope_defaults_to_full_on_unknown_diff(tmp_path, shell):
    run, stub = shell
    scope = step(workflow()["jobs"]["devcontainer"], "Select container test scope")["run"]
    output = tmp_path / "scope"
    stub("git", '[[ "$*" == *".devcontainer .github/workflows "* ]] || exit 2\n'
                '[[ "$HEAD_SHA" != broken ]] || exit 1\n'
                'if [[ "$HEAD_SHA" == modified ]]; then echo uv.lock; fi')
    for event, head, full in [
        ("pull_request", "ordinary", "false"), ("pull_request", "modified", "true"),
        ("pull_request", "broken", "true"), ("push", "ordinary", "true"),
        ("schedule", "ordinary", "true"), ("workflow_dispatch", "ordinary", "true"),
    ]:
        result = run("-c", scope, EVENT=event, BASE_SHA="base", HEAD_SHA=head, GITHUB_OUTPUT=str(output))
        assert result.returncode == 0, result.stderr
        assert output.read_text().splitlines()[-1] == f"full={full}"


@pytest.mark.parametrize(("smoke", "hit", "export", "index", "expected"), [
    ("true", "true", "false", True, "--cache-from"),
    ("true", "true", "false", False, None),
    ("true", "", "false", True, None),
    ("false", "true", "true", True, None),
    ("false", "", "true", False, "--cache-to"),
    ("false", "", "false", True, None),
])
def test_container_layer_reuse_only_on_smoke(tmp_path, shell, smoke, hit, export, index, expected):
    run, stub = shell
    if index:
        (tmp_path / "bsf-layers").mkdir()
        (tmp_path / "bsf-layers/index.json").write_text("{}")
    stub("devcontainer", 'printf "%s\\n" "$@"')
    result = run(CONTAINER / "ci-up.sh", SMOKE=smoke, CACHE_HIT=hit, EXPORT_LAYERS=export)
    assert result.returncode == 0, result.stderr
    args = result.stdout.splitlines()
    assert args.count("up") == 1 and "--frozen-lockfile" in args
    assert [a for a in args if a.startswith("--cache-")] == ([expected] if expected else [])


@pytest.mark.parametrize("links", [True, False])
def test_container_uv_sync_probes_filesystem_and_propagates_failure(tmp_path, shell, links):
    run, stub = shell
    stub("python", '[[ "$*" == "-m pip install uv" ]]')
    if not links:
        stub("ln", "exit 1")
    stub("uv", 'echo "$UV_CACHE_DIR|${UV_LINK_MODE:-auto}|$*"\nexit 42')
    result = run(CONTAINER / "setup.sh")
    assert result.returncode == 42
    cache = tmp_path / ".ha-dev/container-uv"
    mode = "hardlink" if links else "copy"
    assert f"{cache}|{mode}|sync --locked --group dev" in result.stdout
    assert not list(tmp_path.rglob("link.*"))


def test_container_full_and_smoke_checks_do_not_mask_failures(shell):
    run, stub = shell
    stub("node", "exit 0")
    stub("make", 'echo "make $*"')
    stub("uv", 'echo "uv $*"\nexit 23')
    full = run(CONTAINER / "check.sh", "full")
    assert full.returncode == 23 and full.stdout.splitlines() == ["make test", "uv run --no-sync ruff check ."]
    smoke = run(CONTAINER / "check.sh", "smoke")
    assert smoke.returncode == 0 and "make test-fast" in smoke.stdout and "test_frontend_harness" in smoke.stdout
    assert run(CONTAINER / "check.sh", "typo").returncode != 0
    stub("devcontainer", "exit 17")
    assert run(CONTAINER / "ci-up.sh").returncode == 17


def test_container_layer_export_is_main_only_and_has_a_fresh_path():
    job = workflow()["jobs"]["devcontainer"]
    save = step(job, "Save layers only from a passing main build")
    build = step(job, "Build and start devcontainer")
    for condition in (save["if"], build["env"]["EXPORT_LAYERS"]):
        assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in condition
    assert job["steps"].index(save) > job["steps"].index(step(job, "Test in devcontainer"))
    assert step(job, "Checkout")["with"]["persist-credentials"] is False
    assert "steps.scope.outputs.full == 'false'" in build["env"]["SMOKE"]
    assert "hashFiles('.devcontainer/**')" in step(job, "Identify reusable image layers")["run"]


def test_validate_schedules_all_mutations_using_measured_durations():
    job = workflow()["jobs"]["mutations"]
    args = shlex.split(step(job, "Targeted semantic mutation checks")["run"])
    assert args[args.index("--jobs") + 1] == "4"
    assert not {"--case", "--group"}.intersection(args)
    timings = mutation_smoke.load_timings(ROOT / args[args.index("--timings") + 1])
    assert timings and set(timings).intersection(case.name for case in mutation_smoke.select_cases([], []))


def test_validate_uses_versioned_shell_and_fresh_type_baseline():
    jobs = workflow()["jobs"]
    browser = jobs["tests"]
    assert "env.PLAYWRIGHT_VERSION" in step(browser, "Restore Chromium headless shell")["with"]["key"]
    assert "playwright@$PLAYWRIGHT_VERSION" in step(browser, "Install pinned Playwright")["run"]
    assert "install --only-shell chromium" in step(browser, "Install Chromium headless shell")["run"]
    assert "browser_cards.mjs" in step(browser, "Exercise both cards in isolated Chromium")["run"]
    lint = jobs["lint"]
    cache = step(lint, "Reuse incremental mypy analysis")["with"]
    for field in ("key", "restore-keys"):
        assert all(tag in cache[field] for tag in ("runner.arch", "runner.os", ".python-version", "uv.lock", "pyproject.toml"))
    assert step(lint, "Type-error ratchet (including baseline modules)")["env"]["MYPY_CACHE_DIR"] == "/dev/null"


def test_history_reads_only_trusted_workflow_code_and_metadata():
    history = workflow("ci-history")
    assert history.get("on", history.get(True)) == {"workflow_run": {"workflows": ["Validate"], "types": ["completed"]}}
    assert history["permissions"] == {"contents": "read", "actions": "read"}
    checkout, compare, upload = history["jobs"]["compare"]["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"ref": "${{ github.sha }}", "persist-credentials": False}
    assert "python3 -I scripts/ci_history.py" in compare["run"]
    assert "${{" not in compare["run"] and upload["uses"].startswith("actions/upload-artifact@")
    container = workflow()["jobs"]["devcontainer"]
    for profile, marker in ci_history.PROFILE_MARKERS.items():
        assert step(container, marker)["if"] == f"steps.scope.outputs.full == '{str(profile == 'full').lower()}'"
