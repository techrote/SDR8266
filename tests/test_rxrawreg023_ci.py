from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qualify_rxrawreg023_ci as ci


HEAD = "a" * 40
BRANCH = ci.BRANCH


def _run(run_id: int, workflow: str, event: str, *, created: str,
         conclusion: str = "success", linked_pr: int | None = None) -> dict:
    completed = datetime.fromisoformat(created.replace("Z", "+00:00")) + timedelta(seconds=30)
    return {
        "id": run_id,
        "name": workflow,
        "event": event,
        "status": "completed",
        "conclusion": conclusion,
        "head_sha": HEAD,
        "head_branch": BRANCH,
        "run_attempt": 1,
        "created_at": created,
        "updated_at": completed.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "pull_requests": ([{"number": linked_pr}] if linked_pr else []),
    }


def _api_payload(runs: list[dict], *, pr_sha: str = HEAD,
                 jobs_by_run: dict[int, list[dict]] | None = None) -> dict[str, dict]:
    payload = {
        f"/pulls/{ci.PULL_REQUEST}": {
            "state": "open",
            "draft": True,
            "head": {"sha": pr_sha, "ref": BRANCH},
            "base": {"ref": ci.BASE_BRANCH},
        },
        "/actions/runs?": {"workflow_runs": runs},
    }
    for run in runs:
        run_id = run["id"]
        jobs = (jobs_by_run or {}).get(run_id)
        if jobs is None:
            jobs = [
                {
                    "id": run_id * 10 + index,
                    "name": name,
                    "status": "completed",
                    "conclusion": "success",
                    "completed_at": run["updated_at"],
                }
                for index, name in enumerate(ci.REQUIRED_JOBS[run["name"]], start=1)
            ]
        payload[f"/actions/runs/{run_id}/jobs"] = {"jobs": jobs}
    return payload


class RxRawreg023CiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runs = [
            _run(101, "SDR8266 qualification", "push", created="2026-12-05T08:00:00Z"),
            _run(102, "SDR8266 qualification", "pull_request", created="2026-12-05T08:01:00Z", linked_pr=32),
            _run(103, "Receiver inference offline laboratory", "pull_request", created="2026-12-05T08:02:00Z", linked_pr=32),
        ]

    def _opener(self, payload: dict[str, dict]):
        def open_request(request, timeout=15):
            parsed = urlparse(request.full_url)
            path = parsed.path
            key = path.replace(f"/repos/{ci.OWNER}/{ci.REPOSITORY}", "")
            if key == "/actions/runs":
                key = "/actions/runs?"
            return io.BytesIO(json.dumps(payload[key]).encode("utf-8"))
        return open_request

    def test_exact_live_runs_create_expected_ci_receipt(self) -> None:
        receipt = ci.inspect_live_ci(HEAD, opener=self._opener(_api_payload(self.runs)))
        self.assertEqual(receipt["schema"], ci.SCHEMA)
        self.assertEqual(receipt["head_sha"], HEAD)
        self.assertEqual([item["run_id"] for item in receipt["runs"]], [101, 102, 103])
        self.assertEqual([item["event"] for item in receipt["runs"]],
                         ["push", "pull_request", "pull_request"])
        self.assertEqual(
            [[job["name"] for job in item["required_jobs"]] for item in receipt["runs"]],
            [list(ci.REQUIRED_JOBS[item["workflow"]]) for item in receipt["runs"]],
        )

    def test_ci_receipt_uses_fractional_required_job_completion_timestamp(self) -> None:
        payload = _api_payload(self.runs)
        payload["/actions/runs/101/jobs"]["jobs"][0]["completed_at"] = (
            "2026-12-05T08:00:30.900Z"
        )
        receipt = ci.inspect_live_ci(HEAD, opener=self._opener(payload))
        self.assertEqual(receipt["runs"][0]["completed_at_utc"],
                         "2026-12-05T08:00:30.900000Z")
        self.assertEqual(receipt["runs"][0]["completion_basis"],
                         "latest_required_job_completed_at")

    def test_missing_required_job_fails_closed(self) -> None:
        payload = _api_payload(self.runs)
        payload["/actions/runs/101/jobs"]["jobs"].pop()
        with self.assertRaisesRegex(ValueError, "required job set differs"):
            ci.inspect_live_ci(HEAD, opener=self._opener(payload))

    def test_failed_required_job_fails_closed(self) -> None:
        payload = _api_payload(self.runs)
        payload["/actions/runs/101/jobs"]["jobs"][0]["conclusion"] = "failure"
        with self.assertRaisesRegex(ValueError, "required workflow job.*failed or is incomplete"):
            ci.inspect_live_ci(HEAD, opener=self._opener(payload))

    def test_required_job_without_completion_timestamp_fails_closed(self) -> None:
        payload = _api_payload(self.runs)
        payload["/actions/runs/101/jobs"]["jobs"][0]["completed_at"] = None
        with self.assertRaisesRegex(ValueError, "lacks a valid completion timestamp"):
            ci.inspect_live_ci(HEAD, opener=self._opener(payload))

    def test_missing_offline_lab_run_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "no exact-head run"):
            ci.inspect_live_ci(HEAD, opener=self._opener(_api_payload(self.runs[:2])))

    def test_newer_failed_run_overrides_older_success(self) -> None:
        self.runs.append(_run(104, "SDR8266 qualification", "push",
                              created="2026-12-05T08:03:00Z", conclusion="failure"))
        with self.assertRaisesRegex(ValueError, "latest exact-head run failed"):
            ci.inspect_live_ci(HEAD, opener=self._opener(_api_payload(self.runs)))

    def test_remote_pr_must_still_point_at_exact_head(self) -> None:
        payload = _api_payload(self.runs, pr_sha="b" * 40)
        with self.assertRaisesRegex(ValueError, "PR #32 is not open"):
            ci.inspect_live_ci(HEAD, opener=self._opener(payload))

    def test_saved_receipt_is_rechecked_against_live_api(self) -> None:
        live = ci.inspect_live_ci(HEAD, opener=self._opener(_api_payload(self.runs)))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ci.json"
            path.write_text(json.dumps(live), encoding="utf-8")
            checked = ci.verify_receipt(path, head_sha=HEAD,
                                        opener=self._opener(_api_payload(self.runs)))
            self.assertEqual(checked, live)
            live["runs"][0]["run_id"] = 999
            path.write_text(json.dumps(live), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differs from current"):
                ci.verify_receipt(path, head_sha=HEAD,
                                  opener=self._opener(_api_payload(self.runs)))


if __name__ == "__main__":
    unittest.main()
