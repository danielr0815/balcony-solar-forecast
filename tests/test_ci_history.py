"""Contract tests for the advisory Validate history report (REQ-QUA-0050)."""

import json
import subprocess
from collections import Counter
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import ci_history


def run(run_id, *, day=1, **changes):
    return {
        "id": run_id, "run_number": run_id, "run_attempt": 1,
        "event": "pull_request", "status": "completed", "conclusion": "success",
        "path": ".github/workflows/validate.yml",
        "created_at": f"2026-12-{day:02d}T12:00:00Z",
        "run_started_at": f"2026-12-{day:02d}T12:00:05Z",
        "updated_at": f"2026-12-{day:02d}T15:00:00Z",
        **changes,
    }


def jobs(record, *, minutes=2, profile="smoke", added=None):
    date = record["created_at"][:10]
    scopes = [
        {"name": f"Container profile ({scope})", "status": "completed",
         "conclusion": "success" if scope == profile else "skipped"}
        for scope in ("full", "smoke")
    ]
    selectors = [
        ("Devcontainer", "success", f"{date}T12:0{minutes}:05Z", scopes),
        ("Tests (pytest)", "success", f"{date}T12:01:{minutes:02d}Z", []),
        ("Independent pvlib reference reproduction", "skipped", f"{date}T12:05:00Z", []),
    ]
    if added:
        selectors.append((added, "success", f"{date}T12:01:00Z", []))
    entries = [
        {"id": 100 + i, "run_id": record["id"], "run_attempt": record["run_attempt"],
         "name": name, "status": "completed", "conclusion": conclusion, "steps": steps,
         "started_at": f"{date}T12:00:10Z", "completed_at": ending}
        for i, (name, conclusion, ending, steps) in enumerate(selectors)
    ]
    return {"jobs": entries, "total_count": len(entries)}


class HistoryApi:
    def __init__(self, current, candidates=(), observations=None):
        self.current = current
        self.candidates = list(candidates)
        self.observations = {row["id"]: jobs(row) for row in [current, *candidates]}
        self.observations.update(observations or {})
        self.calls = []

    def __call__(self, request):
        path = urlsplit(request)
        self.calls.append(path)
        fields = path.path.split("/")
        if fields[-1] == "jobs":
            return self.observations[int(fields[-4])]
        if fields[-1] == "runs":
            assert fields[-2] == "validate.yml"
            assert parse_qs(path.query) == {
                "event": [self.current["event"]], "status": ["success"],
                "exclude_pull_requests": ["true"], "per_page": ["24"],
                "created": [f"<={self.current['created_at']}"],
            }
            return {"total_count": len(self.candidates), "workflow_runs": self.candidates}
        assert fields[-2:] == ["attempts", str(self.current["run_attempt"])]
        return self.current

    def report(self):
        return ci_history.build_report(self, "owner/repo", self.current["id"], self.current["run_attempt"])


def test_selects_five_latest_distinct_comparable_successes():
    current = run(30, day=2)
    rows = [run(i) for i in [3, 10, 11, 12, 14, 17, 18, 19, 20]]
    by_id = {row["id"]: row for row in rows}
    by_id[14]["conclusion"] = "failure"
    by_id[17]["run_attempt"] = 2
    by_id[20]["event"] = "push"
    api = HistoryApi(current, [*rows, by_id[19], current])
    for key, minutes in {19: 3, 18: 1, 12: 5, 11: 4, 10: 2, 3: 1}.items():
        api.observations[key] = jobs(by_id[key], minutes=minutes)
    api.observations[current["id"]] = jobs(current, minutes=2)
    api.observations[19]["jobs"][1]["completed_at"] = "2026-12-01T12:00:20Z"
    api.observations[current["id"]]["jobs"][1]["completed_at"] = "2026-12-02T12:01:03Z"

    result = api.report()

    assert result["status"] == "compared"
    assert result["profile"] == "smoke"
    assert [row["run_id"] for row in result["references"]] == [19, 18, 12, 11, 10]
    assert result["excluded"] == {"ineligible_run": 4, "rerun": 1}
    assert [row["elapsed_seconds"] for row in result["references"]] == [180, 60, 300, 240, 120]
    assert [row["job_seconds_sum"] for row in result["references"]] == [185, 106, 350, 289, 167]
    assert result["elapsed_seconds"] == 120
    assert result["job_seconds_sum"] == 168
    assert result["median_seconds"] == 180
    assert result["median_job_seconds_sum"] == 185
    assert result["job_medians_seconds"] == {"Devcontainer": 175, "Tests (pytest)": 52}
    assert Counter(path.path for path in api.calls)[
        "repos/owner/repo/actions/runs/19/attempts/1/jobs"
    ] == 1
    summary = ci_history.render_summary(result)
    assert "| Workflow bis zum letzten ausgeführten Job | success | 120 s | 180 s | -60 s |" in summary
    assert "| Summe der Jobzeiten | success | 168 s | 185 s | -17 s |" in summary
    assert "| Tests (pytest) | success | 53 s | 52 s | +1 s |" in summary
    assert "normale Smoke-PRs beträgt 90 s Workflow-Zeit" in summary


def test_reports_limited_evidence_and_excludes_changed_job_structure_and_profiles():
    current = run(30, day=2)
    rows = [run(i) for i in range(10, 16)]
    api = HistoryApi(current, rows)
    api.observations[10] = jobs(rows[0], profile="full")
    api.observations[11] = jobs(rows[1], profile=None)
    api.observations[12] = jobs(rows[2], added="Private name\n::warning::Text []()")
    api.observations[13]["jobs"][-1]["conclusion"] = "success"
    api.observations[14]["total_count"] += 1
    api.observations[15]["jobs"][0]["completed_at"] = "2026-12-03T12:02:05Z"

    result = api.report()

    assert result["status"] == "insufficient_references"
    assert result["excluded"] == {
        "different_scope": 3, "unknown_profile": 1, "incomplete_timing": 1, "finished_later": 1,
    }
    assert result["references"] == []
    assert "median_seconds" not in result
    assert "median_job_seconds_sum" not in result
    summary = ci_history.render_summary(result)
    assert "Zu wenige vergleichbare Referenzen" in summary
    assert "0/5" in summary


@pytest.mark.parametrize(("meta", "expected", "elapsed"), [
    ({"conclusion": "cancelled"}, "unsuccessful_run", 120),
    ({"conclusion": "failure"}, "unsuccessful_run", 120),
    ({"run_attempt": 2}, "rerun", None),
])
def test_unsuccessful_and_retried_runs_do_not_fetch_reference_history(meta, expected, elapsed):
    api = HistoryApi(run(10, **meta))

    result = api.report()

    assert result["status"] == expected
    assert result["elapsed_seconds"] == elapsed
    assert result["job_seconds_sum"] == (167 if elapsed is not None else None)
    assert result["references"] == []
    assert len(api.calls) == 2
    assert "Richtwert" not in ci_history.render_summary(result)


@pytest.mark.parametrize(("event", "profile", "expected"), [
    ("pull_request", "smoke", True),
    ("pull_request", "full", False),
    ("push", "smoke", False),
    ("schedule", "full", False),
])
def test_target_is_advisory_for_successful_smoke_prs_only(event, profile, expected):
    target = run(10, event=event)
    api = HistoryApi(target, observations={10: jobs(target, profile=profile)})

    report = api.report()

    assert report["status"] == "insufficient_references"
    assert ("90 s Workflow-Zeit" in ci_history.render_summary(report)) is expected


@pytest.mark.parametrize("damage", ["missing", "both_success", "duplicate", "not_completed"])
def test_profile_requires_two_unique_terminal_markers(damage):
    target = run(10)
    payload = jobs(target)
    markers = payload["jobs"][0]["steps"]
    if damage == "missing":
        markers.pop(0)
    elif damage == "both_success":
        markers[0]["conclusion"] = "success"
    elif damage == "duplicate":
        markers.append(markers[1])
    else:
        markers[0]["status"] = "queued"

    result = HistoryApi(target, observations={10: payload}).report()

    assert result["status"] == "unknown_profile"
    assert result["elapsed_seconds"] == 120


def test_unknown_job_names_and_arbitrary_metadata_stay_out_of_outputs():
    target = run(10, display_title="secret-PR-name", head_branch="secret-branch")
    unknown = "secret-job|\n<script> ::error file=foo::foo"
    api = HistoryApi(target, observations={10: jobs(target, added=unknown)})

    result = api.report()

    assert result["additional_jobs"] == 1
    assert result["job_seconds_sum"] == 217
    outputs = [json.dumps(result), ci_history.render_summary(result)]
    for output in outputs:
        assert all(secret not in output for secret in ("secret-", "<script>", "::error"))


def test_incomplete_or_cross_attempt_current_jobs_cannot_supply_a_workflow_time():
    target = run(10)
    payload = jobs(target)
    payload["jobs"][0]["run_attempt"] = 2
    result = HistoryApi(target, observations={10: payload}).report()
    assert result["status"] == "invalid_metadata"
    assert "elapsed_seconds" not in result

    payload["jobs"][0].update(run_attempt=1, completed_at=None)
    result = HistoryApi(target, observations={10: payload}).report()
    assert result["status"] == "incomplete_timing"
    assert result["elapsed_seconds"] is None
    assert result["job_seconds_sum"] is None
    assert "| Summe der Jobzeiten | success | — | — | — |" in ci_history.render_summary(result)
    tests_job = next(job for job in result["jobs"] if job["name"] == "Tests (pytest)")
    assert tests_job["duration_seconds"] == 52


def test_api_budget_and_errors_never_leak_cli_diagnostics(monkeypatch):
    stamps = iter([100, 158, 160])
    monkeypatch.setattr(ci_history.time, "monotonic", lambda: next(stamps))
    calls = []

    def fail_with_remote_text(command, **kwargs):
        calls.append((command, kwargs))
        raise subprocess.CalledProcessError(1, command, stderr=b"private token or error text")

    monkeypatch.setattr(ci_history.subprocess, "run", fail_with_remote_text)
    api = ci_history.github_api()

    result = ci_history.build_report(api, "owner/repo", 10, 1)

    assert result["status"] == "api_unavailable"
    assert "private" not in ci_history.render_summary(result)
    with pytest.raises(ci_history.ApiUnavailable):
        api("another-endpoint")
    [(command, options)] = calls
    assert command[:4] == ["gh", "api", "--method", "GET"]
    assert options == {"capture_output": True, "check": True, "timeout": 2}


def test_cli_writes_json_and_appends_markdown_summary(monkeypatch, tmp_path):
    api = HistoryApi(run(10, event="schedule"))
    json_path, summary_path = tmp_path / "report.json", tmp_path / "summary.md"
    summary_path.write_text("# Existing\n", encoding="utf-8")
    monkeypatch.setattr(ci_history, "github_api", lambda: api)
    monkeypatch.setattr("sys.argv", [
        "ci_history.py", "--repo", "owner/repo", "--run-id", "10",
        "--run-attempt", "1", "--json", str(json_path), "--summary", str(summary_path),
    ])

    ci_history.main()

    report = json.loads(json_path.read_text(encoding="utf-8"))
    summary = summary_path.read_text(encoding="utf-8")
    assert report["status"] == "insufficient_references"
    assert report["event"] == "schedule"
    assert summary.startswith("# Existing\n## Validate-Laufzeiten\n")
    assert "| Devcontainer | success | 115 s | — | — |" in summary
