#!/usr/bin/env python3
"""Read-only timing comparison for a completed Validate attempt (REQ-QUA-0050)."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median
from urllib.parse import urlencode

WORKFLOW = ".github/workflows/validate.yml"
EVENTS = {"pull_request", "push", "schedule", "workflow_dispatch"}
CONCLUSIONS = {
    "success", "failure", "cancelled", "skipped", "timed_out", "action_required",
    "neutral", "stale", "startup_failure",
}
PUBLIC_JOBS = {
    "Branch coverage (report only)",
    "Devcontainer",
    "Devcontainer (build + full suite)",
    "HACS Validation",
    "Hassfest Validation",
    "Independent pvlib reference reproduction",
    "Lint (ruff + mypy)",
    "Portable forecast core on Windows",
    "Real Home Assistant lifecycle",
    "SPEC reminder (advisory)",
    "Targeted semantic mutation checks",
    "Tests (pytest)",
    "Tests against declared minimum HA",
    "Windows bootstrap without target Python",
}
PROFILE_MARKERS = {
    "full": "Container profile (full)",
    "smoke": "Container profile (smoke)",
}
REFERENCE_COUNT = 5
SMOKE_PR_TARGET_SECONDS = 90
HISTORY_LIMIT = 24
JOB_LIMIT = 100
REQUEST_TIMEOUT = 7
TOTAL_TIMEOUT = 60


class ApiUnavailable(Exception):
    """The bounded GitHub Actions metadata read could not be completed."""


class InvalidMetadata(Exception):
    """Missing or inconsistent Actions metadata prevents use as evidence."""


def positive(value: object) -> bool:
    return type(value) is int and value > 0


def timestamp(value: object) -> datetime | None:
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    return None


def records(response: dict, key: str, limit: int, *, complete: bool) -> list[dict]:
    items = response.get(key)
    total = response.get("total_count")
    if (not isinstance(items, list) or type(total) is not int
            or len(items) > limit or total < len(items)
            or (complete and total != len(items))
            or any(not isinstance(item, dict) for item in items)):
        raise InvalidMetadata
    return items


def container_profile(job: dict) -> str | None:
    steps = job.get("steps")
    if not isinstance(steps, list):
        return None
    markers = {}
    for step in steps:
        if not isinstance(step, dict) or step.get("name") not in PROFILE_MARKERS.values():
            continue
        name = step["name"]
        if name in markers or step.get("status") != "completed":
            return None
        markers[name] = step.get("conclusion")
    for profile, name in PROFILE_MARKERS.items():
        other, = (value for value in PROFILE_MARKERS.values() if value != name)
        if markers.get(name) == "success" and markers.get(other) == "skipped":
            return profile
    return None


@dataclass(frozen=True)
class Job:
    name: str
    conclusion: str
    duration_seconds: int | None


@dataclass(frozen=True)
class RunTiming:
    profile: str | None
    jobs: tuple[Job, ...]
    elapsed_seconds: int | None
    end: datetime | None

    @property
    def job_structure(self) -> tuple[tuple[str, bool], ...]:
        return tuple(sorted((job.name, job.conclusion == "skipped") for job in self.jobs))

    @property
    def job_seconds_sum(self) -> int | None:
        durations = [job.duration_seconds for job in self.jobs if job.conclusion != "skipped"]
        if not self.jobs or None in durations:
            return None
        return sum(duration for duration in durations if duration is not None)


def collect_timing(response: dict, run: dict) -> RunTiming:
    """Observe a single attempt using only timestamps from its own job records."""
    started = timestamp(run.get("run_started_at"))
    end_times = []
    jobs = []
    job_ids = set()
    profile = None
    for raw in records(response, "jobs", JOB_LIMIT, complete=True):
        job_id = raw.get("id")
        name, outcome = raw.get("name"), raw.get("conclusion")
        if (not positive(job_id) or job_id in job_ids
                or raw.get("run_id") != run["id"] or raw.get("run_attempt") != run["run_attempt"]
                or not isinstance(name, str) or not name
                or raw.get("status") != "completed"
                or not isinstance(outcome, str) or outcome not in CONCLUSIONS):
            raise InvalidMetadata
        if outcome != "skipped":
            job_start = timestamp(raw.get("started_at"))
            job_end = timestamp(raw.get("completed_at"))
            if job_start is not None and job_end is not None and job_start <= job_end:
                duration = int((job_end - job_start).total_seconds())
                if started is not None and started <= job_start:
                    end_times.append(job_end)
            else:
                duration = None
        else:
            duration = None
        if name == "Devcontainer" and outcome != "skipped":
            profile = container_profile(raw)
        jobs.append(Job(name, outcome, duration))
        job_ids.add(job_id)
    if len({job.name for job in jobs}) != len(jobs):
        raise InvalidMetadata
    if started is not None and end_times and len(end_times) == sum(job.conclusion != "skipped" for job in jobs):
        end = max(end_times)
        return RunTiming(profile, tuple(jobs), int((end - started).total_seconds()), end)
    return RunTiming(profile, tuple(jobs), None, None)


def comparable(run: dict, timing: RunTiming) -> str | None:
    if run["conclusion"] != "success":
        return "unsuccessful_run"
    if run["run_attempt"] != 1:
        return "rerun"
    if timing.profile is None:
        return "unknown_profile"
    if timing.elapsed_seconds is None or any(
        job.conclusion not in {"success", "skipped"} for job in timing.jobs
    ):
        return "incomplete_timing"
    return None


def github_api() -> Callable[[str], dict]:
    """Start a wall-clock budget shared by the read-only, non-paginating calls."""
    deadline = time.monotonic() + TOTAL_TIMEOUT

    def request(endpoint: str) -> dict:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ApiUnavailable
        try:
            result = subprocess.run(
                ["gh", "api", "--method", "GET",
                 "-H", "Accept: application/vnd.github+json",
                 "-H", "X-GitHub-Api-Version: 2022-11-28", endpoint],
                capture_output=True, check=True, timeout=min(REQUEST_TIMEOUT, remaining),
            )
            payload = json.loads(result.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            # CLI diagnostics and the response can contain untrusted content.
            raise ApiUnavailable from None
        if not isinstance(payload, dict):
            raise ApiUnavailable
        return payload

    return request


def build_report(api: Callable[[str], dict], repo: str, run_id: int, attempt: int) -> dict:
    """Find the five latest distinct, comparable prior Validate runs if evidenced."""
    base = f"repos/{repo}/actions"
    report = {
        "schema_version": 1,
        "run_id": run_id,
        "run_attempt": attempt,
        "reference_target": REFERENCE_COUNT,
        "candidate_limit": HISTORY_LIMIT,
        "references": [],
    }

    def get_timing(run: dict) -> RunTiming:
        endpoint = f"{base}/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page={JOB_LIMIT}"
        return collect_timing(api(endpoint), run)

    try:
        run = api(f"{base}/runs/{run_id}/attempts/{attempt}")
        event, conclusion = run.get("event"), run.get("conclusion")
        if (run.get("id") != run_id or run.get("run_attempt") != attempt
                or run.get("path") != WORKFLOW or run.get("status") != "completed"
                or not positive(run.get("run_number"))
                or not isinstance(event, str) or event not in EVENTS
                or not isinstance(conclusion, str) or conclusion not in CONCLUSIONS):
            raise InvalidMetadata
        report.update(event=event, conclusion=conclusion)
        timing = get_timing(run)
        report.update(
            profile=timing.profile,
            elapsed_seconds=timing.elapsed_seconds if attempt == 1 else None,
            job_seconds_sum=timing.job_seconds_sum if attempt == 1 else None,
            jobs=[{"name": job.name, "conclusion": job.conclusion,
                   "duration_seconds": job.duration_seconds}
                  for job in sorted(timing.jobs, key=lambda job: job.name)
                  if job.name in PUBLIC_JOBS],
            additional_jobs=sum(job.name not in PUBLIC_JOBS for job in timing.jobs),
        )
        reason = comparable(run, timing)
        if reason is not None:
            return dict(report, status=reason)

        created = timestamp(run.get("created_at"))
        started = timestamp(run.get("run_started_at"))
        if created is None or started is None or started < created:
            raise InvalidMetadata
        query = urlencode({
            "event": event, "status": "success", "exclude_pull_requests": "true",
            "created": f"<={created.strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "per_page": HISTORY_LIMIT,
        })
        page = api(f"{base}/workflows/validate.yml/runs?{query}")
        candidates = records(page, "workflow_runs", HISTORY_LIMIT, complete=False)
        seen = {run_id}
        rejected = Counter()
        report.update(candidates_checked=0, excluded=rejected, bounded_history=page["total_count"] > len(candidates))
        samples = []
        if any(not positive(row.get("run_number")) for row in candidates):
            raise InvalidMetadata
        for candidate in sorted(candidates, key=lambda row: row["run_number"], reverse=True):
            candidate_id = candidate.get("id")
            report["candidates_checked"] += 1
            if (not positive(candidate_id) or candidate_id in seen
                    or candidate["run_number"] >= run["run_number"]
                    or candidate.get("path") != WORKFLOW or candidate.get("event") != event
                    or candidate.get("status") != "completed" or candidate.get("conclusion") != "success"):
                rejected["ineligible_run"] += 1
                continue
            seen.add(candidate_id)
            if candidate.get("run_attempt") != 1:
                rejected["rerun"] += 1
                continue
            try:
                observation = get_timing(candidate)
            except InvalidMetadata:
                rejected["incomplete_timing"] += 1
                continue
            reason = comparable(candidate, observation)
            if reason:
                rejected[reason] += 1
            elif observation.end > timing.end:
                rejected["finished_later"] += 1
            elif observation.profile != timing.profile or observation.job_structure != timing.job_structure:
                rejected["different_scope"] += 1
            else:
                samples.append(observation)
                report["references"].append({
                    "run_id": candidate_id,
                    "elapsed_seconds": observation.elapsed_seconds,
                    "job_seconds_sum": observation.job_seconds_sum,
                })
                if len(samples) == REFERENCE_COUNT:
                    break
        report["excluded"] = dict(rejected)
    except ApiUnavailable:
        return dict(report, status="api_unavailable")
    except InvalidMetadata:
        return dict(report, status="invalid_metadata")

    if len(samples) < REFERENCE_COUNT:
        return dict(report, status="insufficient_references")

    by_job = [{job.name: job.duration_seconds for job in sample.jobs} for sample in samples]
    return dict(
        report, status="compared",
        median_seconds=median(sample.elapsed_seconds for sample in samples),
        median_job_seconds_sum=median(sample.job_seconds_sum for sample in samples),
        job_medians_seconds={job.name: median(sample[job.name] for sample in by_job)
                             for job in timing.jobs
                             if job.name in PUBLIC_JOBS and job.duration_seconds is not None},
    )


STATUS_TEXT = {
    "compared": "Fünf vergleichbare erfolgreiche Referenzen.",
    "insufficient_references": "Zu wenige vergleichbare Referenzen für einen Median.",
    "unsuccessful_run": "Der aktuelle Lauf gehört wegen seines Ergebnisses nicht zum Erfolgsvergleich.",
    "rerun": "Ein Wiederholungsversuch kann nur einen Teil der Jobs enthalten.",
    "unknown_profile": "Die GitHub-Schrittdaten belegen kein eindeutiges Containerprofil.",
    "incomplete_timing": "Für einen Vergleich fehlen vollständige Jobzeiten oder erfolgreiche Jobabschlüsse.",
    "invalid_metadata": "Die GitHub-Metadaten sind unvollständig oder widersprüchlich.",
    "api_unavailable": "GitHub-Metadaten konnten innerhalb der API-Grenzen nicht vollständig gelesen werden.",
}
REJECTION_TEXT = {
    "unknown_profile": "Profil ungeklärt",
    "different_scope": "anderes Profil oder andere Jobstruktur",
    "ineligible_run": "kein eindeutiger früherer Erfolg desselben Events",
    "incomplete_timing": "unvollständige Messung",
    "rerun": "Wiederholungsversuch",
    "finished_later": "später beendet",
}


def render_summary(report: dict) -> str:
    """Render fixed labels, validated metadata, and measured numbers only."""
    lines = ["## Validate-Laufzeiten", "", STATUS_TEXT[report["status"]]]
    if "event" in report:
        lines.extend(["", f"Ereignis `{report['event']}` · Ergebnis `{report['conclusion']}` · "
                      f"Versuch {report['run_attempt']} · Containerprofil `{report.get('profile') or 'unbekannt'}`."])
    if "candidates_checked" in report:
        count = len(report["references"])
        lines.extend(["", f"{count}/{REFERENCE_COUNT} Referenzen aus "
                      f"{report['candidates_checked']} geprüften Kandidaten "
                      f"(Suchgrenze {HISTORY_LIMIT} pro Ereignis)."])
        exclusions = ", ".join(f"{n} × {REJECTION_TEXT[key]}" for key, n in report["excluded"].items())
        if exclusions:
            lines.append(f"Ausgeschieden sind {exclusions}.")
        if report["bounded_history"]:
            lines.append("Ältere Läufe außerhalb der Suchgrenze bleiben unberücksichtigt.")
    if "jobs" in report:
        def seconds(value: int | None, *, signed: bool = False) -> str:
            if value is None:
                return "—"
            return f"{value:+d} s" if signed and value else f"{value} s"

        def row(label: str, outcome: str, current: int | None, reference: int | None) -> str:
            difference = current - reference if current is not None and reference is not None else None
            return (f"| {label} | {outcome} | {seconds(current)} | {seconds(reference)} | "
                    f"{seconds(difference, signed=True)} |")

        medians = report.get("job_medians_seconds", {})
        lines.extend([
            "", "| Messung | Ergebnis | Aktuell | Referenzmedian | Aktuell minus Median |",
            "| --- | --- | ---: | ---: | ---: |",
            row("Workflow bis zum letzten ausgeführten Job", report["conclusion"],
                report["elapsed_seconds"], report.get("median_seconds")),
            row("Summe der Jobzeiten", report["conclusion"],
                report["job_seconds_sum"], report.get("median_job_seconds_sum")),
        ])
        lines.extend(row(job["name"], job["conclusion"], job["duration_seconds"], medians.get(job["name"]))
                     for job in report["jobs"])
        if report["additional_jobs"]:
            lines.extend(["", f"Die Vergleichsstruktur umfasst {report['additional_jobs']} weitere Jobs."])
        lines.extend([
            "", "Die Workflow-Zeit reicht vom GitHub-Laufstart bis zum Abschluss des letzten "
            "ausgeführten Jobs. Jobzeiten reichen vom jeweiligen Start bis zum Abschluss. "
            "Die Summe zählt parallele Jobs einzeln und lässt übersprungene Jobs aus. "
            "Abrechnungsdaten werden hier nicht ausgewertet. Ein Strich steht für einen "
            "übersprungenen Job oder einen fehlenden Messwert.",
            "", "Der Vergleich ist beratend. Runner, Cachezustand und Änderungen innerhalb "
            "eines Jobs können die Laufzeit beeinflussen.",
        ])
        if (report["event"] == "pull_request" and report["profile"] == "smoke"
                and report["conclusion"] == "success" and report["run_attempt"] == 1
                and report["elapsed_seconds"] is not None):
            lines.extend(["", f"Der unverbindliche Richtwert für normale Smoke-PRs beträgt "
                          f"{SMOKE_PR_TARGET_SECONDS} s Workflow-Zeit."])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--run-attempt", type=int, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", args.repo)
            or args.repo.split("/")[1] in {".", ".."}
            or args.run_id < 1 or args.run_attempt < 1):
        parser.error("Repository und positive Run-ID/Versuchsnummer erforderlich.")
    report = build_report(github_api(), args.repo, args.run_id, args.run_attempt)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with args.summary.open("a", encoding="utf-8") as summary:
        summary.write(render_summary(report))


if __name__ == "__main__":
    main()
