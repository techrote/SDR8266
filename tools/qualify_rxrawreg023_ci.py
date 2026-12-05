#!/usr/bin/env python3
"""Create or recheck exact-head GitHub Actions evidence for the RX .2.3 one-shot."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OWNER = "techrote"
REPOSITORY = "SDR8266"
PULL_REQUEST = 32
BRANCH = "research/iqest-command-accept-timing-001"
BASE_BRANCH = "research/rawreg-source-association-001"
SCHEMA = "sdr8266-rxrawreg-023-ci-qualification-v1"
REQUIRED = (
    ("SDR8266 qualification", "push", None),
    ("SDR8266 qualification", "pull_request", PULL_REQUEST),
    ("Receiver inference offline laboratory", "pull_request", PULL_REQUEST),
)
REQUIRED_JOBS = {
    "SDR8266 qualification": ("firmware", "host-windows"),
    "Receiver inference offline laboratory": (
        "offline (ubuntu-24.04)", "offline (windows-latest)"
    ),
}
API = f"https://api.github.com/repos/{OWNER}/{REPOSITORY}"


def _github_json(url: str, opener: Callable[..., Any] = urlopen) -> dict[str, Any]:
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "SDR8266-rxrawreg023-qualification",
    })
    with opener(request, timeout=15) as response:
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("GitHub API response was not a JSON object")
    return value


def _head_commit() -> tuple[str, str]:
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                   text=True).strip().lower()
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT,
                                     text=True).strip()
    if len(head) != 40 or any(c not in "0123456789abcdef" for c in head):
        raise ValueError("current Git HEAD is not a full commit SHA")
    if branch != BRANCH:
        raise ValueError(f"expected branch {BRANCH}, found {branch or 'detached HEAD'}")
    return head, branch


def _pr_metadata(head_sha: str, opener: Callable[..., Any]) -> None:
    pr = _github_json(f"{API}/pulls/{PULL_REQUEST}", opener)
    head = pr.get("head")
    base = pr.get("base")
    if (pr.get("state") != "open" or pr.get("draft") is not True
            or not isinstance(head, dict) or not isinstance(base, dict)
            or head.get("sha", "").lower() != head_sha
            or head.get("ref") != BRANCH or base.get("ref") != BASE_BRANCH):
        raise ValueError("PR #32 is not open Draft/HOLD at the exact expected head and base")


def _latest_run(runs: list[dict[str, Any]], head_sha: str, branch: str,
                workflow: str, event: str, pull_request: int | None,
                opener: Callable[..., Any]
                ) -> dict[str, Any]:
    candidates = []
    for run in runs:
        if (run.get("name") != workflow or run.get("event") != event
                or run.get("head_sha", "").lower() != head_sha
                or run.get("head_branch") != branch):
            continue
        linked_prs = run.get("pull_requests")
        if pull_request is not None:
            if not isinstance(linked_prs, list) or not any(
                isinstance(item, dict) and item.get("number") == pull_request
                for item in linked_prs
            ):
                continue
        candidates.append(run)
    if not candidates:
        raise ValueError(f"no exact-head run found for {workflow!r} event={event}")
    candidates.sort(key=lambda run: (
        str(run.get("created_at", "")),
        int(run.get("run_attempt", 0) or 0),
        int(run.get("id", 0) or 0),
    ))
    latest = candidates[-1]
    run_id = latest.get("id")
    if (isinstance(run_id, bool) or not isinstance(run_id, int) or run_id <= 0
            or latest.get("status") != "completed"
            or latest.get("conclusion") != "success"):
        raise ValueError(
            f"latest exact-head run failed or is incomplete for {workflow!r} event={event}"
        )
    expected_jobs = REQUIRED_JOBS.get(workflow)
    if expected_jobs is None:
        raise ValueError(f"no required job set is defined for {workflow!r}")
    jobs_query = urlencode({"per_page": 100, "filter": "latest"})
    jobs_response = _github_json(
        f"{API}/actions/runs/{run_id}/jobs?{jobs_query}", opener
    )
    jobs = jobs_response.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError(f"GitHub Actions response omitted jobs for {workflow!r}")
    jobs_by_name: dict[str, list[dict[str, Any]]] = {}
    for job in jobs:
        if isinstance(job, dict) and isinstance(job.get("name"), str):
            jobs_by_name.setdefault(job["name"], []).append(job)
    if set(jobs_by_name) != set(expected_jobs):
        raise ValueError(
            f"required job set differs for {workflow!r}: "
            f"expected {sorted(expected_jobs)}, found {sorted(jobs_by_name)}"
        )
    job_receipts: list[dict[str, Any]] = []
    job_completion_times: list[datetime] = []
    for job_name in expected_jobs:
        matches = jobs_by_name[job_name]
        if len(matches) != 1:
            raise ValueError(f"required workflow job {job_name!r} is duplicated")
        job = matches[0]
        job_id = job.get("id")
        if (isinstance(job_id, bool) or not isinstance(job_id, int) or job_id <= 0
                or job.get("status") != "completed"
                or job.get("conclusion") != "success"):
            raise ValueError(f"required workflow job {job_name!r} failed or is incomplete")
        completed_at = job.get("completed_at")
        try:
            if not isinstance(completed_at, str):
                raise ValueError("timestamp is not a string")
            completed = datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                f"required workflow job {job_name!r} lacks a valid completion timestamp"
            ) from exc
        if completed.tzinfo is None:
            raise ValueError(
                f"required workflow job {job_name!r} completion timestamp lacks a timezone"
            )
        completed_utc = completed.astimezone(timezone.utc).isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z")
        job_completion_times.append(completed.astimezone(timezone.utc))
        job_receipts.append({
            "job_id": job_id,
            "name": job_name,
            "conclusion": "success",
            "completed_at_utc": completed_utc,
        })
    latest_required_job_completion = max(job_completion_times)
    return {
        "workflow": workflow,
        "event": event,
        "run_id": run_id,
        "conclusion": "success",
        "head_sha": head_sha,
        "head_branch": branch,
        "pull_request": pull_request,
        "required_jobs": job_receipts,
        "completion_basis": "latest_required_job_completed_at",
        "completed_at_utc": latest_required_job_completion.isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z"),
    }


def inspect_live_ci(head_sha: str, *, opener: Callable[..., Any] = urlopen
                    ) -> dict[str, Any]:
    head_sha = head_sha.lower()
    if len(head_sha) != 40 or any(c not in "0123456789abcdef" for c in head_sha):
        raise ValueError("head SHA must be a full 40-digit Git commit id")
    _pr_metadata(head_sha, opener)
    query = urlencode({"head_sha": head_sha, "per_page": 100})
    response = _github_json(f"{API}/actions/runs?{query}", opener)
    runs = response.get("workflow_runs")
    if not isinstance(runs, list):
        raise ValueError("GitHub Actions response omitted workflow_runs")
    selected = [
        _latest_run(runs, head_sha, BRANCH, workflow, event, pull_request, opener)
        for workflow, event, pull_request in REQUIRED
    ]
    return {
        "schema": SCHEMA,
        "result": "PASS",
        "head_sha": head_sha,
        "head_branch": BRANCH,
        "pull_request": PULL_REQUEST,
        "runs": selected,
    }


def verify_receipt(receipt_path: Path, *, head_sha: str | None = None,
                   opener: Callable[..., Any] = urlopen) -> dict[str, Any]:
    receipt_path = receipt_path.resolve()
    if not receipt_path.is_file():
        raise ValueError("CI qualification receipt does not exist")
    saved = json.loads(receipt_path.read_text(encoding="utf-8"))
    if not isinstance(saved, dict) or saved.get("schema") != SCHEMA:
        raise ValueError("CI qualification receipt has the wrong schema")
    if head_sha is None:
        head_sha, branch = _head_commit()
        if saved.get("head_branch") != branch:
            raise ValueError("CI receipt branch differs from the current branch")
    live = inspect_live_ci(head_sha, opener=opener)
    if saved != live:
        raise ValueError("saved CI receipt differs from current exact-head GitHub Actions state")
    return live


def write_receipt(output_path: Path, *, opener: Callable[..., Any] = urlopen
                  ) -> dict[str, Any]:
    head, _ = _head_commit()
    receipt = inspect_live_ci(head, opener=opener)
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--write", type=Path, metavar="RECEIPT",
                       help="fetch live exact-head runs and write a new JSON receipt")
    modes.add_argument("--verify", type=Path, metavar="RECEIPT",
                       help="re-fetch GitHub state and compare with the saved receipt")
    args = parser.parse_args()
    try:
        receipt = (write_receipt(args.write) if args.write
                   else verify_receipt(args.verify))
    except (OSError, ValueError, KeyError, TypeError, HTTPError, URLError,
            subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
