"""Fail-closed source, artifact, and hosted-CI gate for the RX 0.2.3 one-shot."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BRANCH = "research/iqest-command-accept-timing-001"
EXPERIMENT_ID = "RXRAWREG-023-RADIOOFF-LOCAL-001"
FREEZE_SCHEMA = "sdr8266-rxrawreg-023-one-shot-source-freeze-v1"
CI_SCHEMA = "sdr8266-rxrawreg-023-ci-qualification-v1"
PLAN_PATH = Path("research/iqest-command-accept-timing-001/rawreg-023-one-shot-plan.json")
SOURCE_AUDIT_PATH = Path("research/iqest-command-accept-timing-001/RADIOOFF-SOURCE-AUDIT.md")
FREEZE_PATH = Path("research/iqest-command-accept-timing-001/rawreg-023-one-shot-freeze.json")
CANDIDATE_BUILD_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json"
)
RESTORE_BUILD_PATH = Path("evidence/build/rx-rawburst-460800-0.1.5.json")
CANDIDATE_IMAGE_PATH = Path(
    "specimens/rx023/.pio/build/rxrawreg160diag460800/firmware.bin"
)
RESTORE_IMAGE_PATH = Path(
    "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"
)
REQUIRED_WORKFLOWS = (
    "SDR8266 qualification",
    "Receiver inference offline laboratory",
)
REQUIRED_RUNS = (
    {"workflow": "SDR8266 qualification", "event": "push", "pull_request": None},
    {"workflow": "SDR8266 qualification", "event": "pull_request", "pull_request": 32},
    {"workflow": "Receiver inference offline laboratory", "event": "pull_request",
     "pull_request": 32},
)
PULL_REQUEST = 32

# Direct host-path dependencies plus the implementation and regression tests for
# each path. Pinning both operational flash/restore helpers and their imports
# prevents a source freeze from silently blessing edited code in the worktree.
PINNED_SOURCE_PATHS = tuple(sorted({
    PLAN_PATH.as_posix(), SOURCE_AUDIT_PATH.as_posix(),
    CANDIDATE_BUILD_PATH.as_posix(), RESTORE_BUILD_PATH.as_posix(),
    "specimens/rx/platformio.ini",
    "specimens/rx/src/rawreg_main.cpp",
    "specimens/rx023/platformio.ini",
    "specimens/rx023/src/rawreg023_main.cpp",
    "tools/qualify_iqest_raw_register_023_build.py",
    "tools/qualify_iqest_raw_register_map.py",
    "tools/capture_iqest_raw_registers_023.py",
    "tools/replay_iqest_raw_register_capture_023.py",
    "tools/analyze_iqest_raw_register_023_one_shot.py",
    "tools/finalize_rxrawreg023_one_shot.py",
    "tools/qualify_rxrawreg023_ci.py",
    "tools/e4_board_c_v2_identity.py",
    "tools/prepare_iqest_raw_candidate_rom_identity.py",
    "tools/preflight_iqest_source_association.py",
    "tools/flash_iqest_raw_candidate.py",
    "tools/restore_iqest_raw_candidate_v2.py",
    "python/sdr8266/rxrawreg023.py",
    "python/sdr8266/rxrawreg023_analysis.py",
    "python/sdr8266/rxrawreg023_finalizer.py",
    "python/sdr8266/artifacts.py",
    "python/sdr8266/e4_board_c_v2_identity.py",
    "python/sdr8266/iqest_raw_replay.py",
    "python/sdr8266/protocol.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/formats.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/txcontrol.py",
    "requirements.txt",
    ".gitattributes",
    "tools/freeze_rxrawreg023_one_shot.py",
    "python/sdr8266/rxrawreg023_freeze.py",
    "tests/test_rxrawreg023.py",
    "tests/test_rxrawreg023_analysis.py",
    "tests/test_rxrawreg023_ci.py",
    "tests/test_rxrawreg023_finalizer.py",
    "tests/test_rxrawreg023_freeze.py",
    "tests/test_iqest_raw_candidate_rom_recovery.py",
    "tests/test_e4_board_c_v2_identity.py",
    "tests/test_iqest_source_association_tools.py",
    "tests/test_rxwire.py",
    "tests/test_flash_iqest_raw_candidate.py",
    "tests/test_restore_iqest_raw_candidate_v2.py",
    "tests/test_rawburst_capture.py",
    "tests/test_serialbench.py",
    "tests/test_txcontrol.py",
    ".github/workflows/qualification.yml",
    ".github/workflows/receiver-inference.yml",
}))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _git(repo: Path, *args: str, check: bool = True) -> bytes:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
    if check and result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def _git_text(repo: Path, *args: str, check: bool = True) -> str:
    return _git(repo, *args, check=check).decode("utf-8", errors="replace").strip()


def _safe_git_path(path: str) -> str:
    candidate = Path(path)
    if (not path or candidate.is_absolute() or ".." in candidate.parts
            or "\\" in path):
        raise ValueError(f"unsafe repository-relative path: {path!r}")
    return candidate.as_posix()


def _git_blob(repo: Path, revision: str, path: str) -> bytes:
    path = _safe_git_path(path)
    return _git(repo, "show", f"{revision}:{path}")


def _is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        cwd=repo, capture_output=True, check=False,
    )
    if result.returncode not in (0, 1):
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.returncode == 0


def _assert_expected_checkout(repo: Path, *, clean_tracked: bool = True) -> tuple[str, str]:
    branch = _git_text(repo, "symbolic-ref", "--short", "HEAD")
    if branch != BRANCH:
        raise ValueError(f"checkout branch must be {BRANCH}, got {branch!r}")
    head = _git_text(repo, "rev-parse", "HEAD")
    if len(head) != 40 or any(char not in "0123456789abcdef" for char in head.lower()):
        raise ValueError("checkout HEAD is not a full Git commit ID")
    if clean_tracked:
        # Untracked evidence directories are permitted; staged or unstaged tracked
        # changes are not. Those are common after capture and do not alter source.
        result = subprocess.run(
            ["git", "status", "--porcelain=v1", "--untracked-files=no"],
            cwd=repo, capture_output=True, check=False,
        )
        if result.returncode:
            raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
        if result.stdout.strip():
            raise ValueError("tracked checkout is dirty; commit source and tests before qualification")
    return branch, head


def _working_blob_matches(repo: Path, head: str, path: str) -> None:
    path = _safe_git_path(path)
    file_path = repo / Path(path)
    if not file_path.is_file():
        raise ValueError(f"pinned source file is missing from worktree: {path}")
    committed_oid = _git_text(repo, "rev-parse", f"{head}:{path}")
    worktree_oid = _git_text(repo, "hash-object", f"--path={path}", str(file_path))
    if worktree_oid != committed_oid:
        raise ValueError(f"pinned source differs from committed HEAD: {path}")


def _validate_plan(repo: Path, plan_bytes: bytes) -> dict[str, Any]:
    try:
        plan = json.loads(plan_bytes)
    except json.JSONDecodeError as exc:
        raise ValueError("one-shot plan is not valid JSON") from exc
    if not isinstance(plan, dict):
        raise ValueError("one-shot plan must be a JSON object")
    if (plan.get("schema") != "sdr8266-rxrawreg-023-one-shot-plan-v1"
            or plan.get("experiment_id") != EXPERIMENT_ID
            or plan.get("plan_revision") != 3
            or plan.get("status") != "FROZEN-PLAN"):
        raise ValueError("one-shot plan schema, identity, revision, or frozen status is unexpected")
    profile = plan.get("receiver_profile")
    if profile != {
        "firmware": "sdr8266-rx-iqest 0.2.3-rawreg",
        "cpu_mhz_setting": 160,
        "serial_baud": 460800,
        "channel": 1,
        "sample_count": 64,
        "window_k": 11,
        "decimation": 16,
        "pll_offset_units": 0,
        "gain_profile": "fixed-gain; verify exact RX_PREPARED and INFO receipt values",
        "capture_count": 1,
        "retry_count": 0,
        "custom_tx": False,
    }:
        raise ValueError("one-shot plan receiver profile differs from the authorized fixed profile")
    if (plan.get("hardware", {}).get("ports_are_locators_only") is not True
            or plan.get("hardware", {}).get("identity_must_be_refreshed_after_ci") is not True):
        raise ValueError("one-shot plan must require fresh identity after CI and treat ports as locators")
    hardware = plan["hardware"]
    if (hardware.get("board_a", {}).get("role") != "idle, radio off"
            or hardware.get("board_b", {}).get("role") != "fixed TX firmware, source off, gate off"
            or hardware.get("board_c", {}).get("role") != "sole receiver"
            or hardware.get("board_c", {}).get("candidate_image_sha256") !=
            "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88"):
        raise ValueError("one-shot plan roles or candidate image identity are not fixed")
    controls = plan.get("controls")
    if (not isinstance(controls, list)
            or "No Board B TX command is permitted during this experiment." not in controls
            or not any("geometry unchanged" in item.lower() or "positions" in item.lower()
                       for item in controls if isinstance(item, str))):
        raise ValueError("one-shot plan must keep the source off and the fixture fixed")
    gates = plan.get("separate_gates")
    if (not isinstance(gates, dict)
            or "200,000,000 ns" not in str(gates.get("host_accept_gate"))
            or "200,000,000 ns" not in str(gates.get("host_begin_gate"))
            or "25 ms" not in str(gates.get("acquisition_integrity"))
            or not str(gates.get("source_association", "")).startswith("NOT-TESTED")
            or not str(gates.get("calibrated_interpretation", "")).startswith("NOT-TESTED")):
        raise ValueError("one-shot plan must preserve the fixed host, integrity, and inference gates")
    analysis = plan.get("fixed_analysis")
    if (not isinstance(analysis, dict)
            or analysis.get("primary_ratio") !=
            "radio_off_call_cycles / last_iq_to_pre_header_cycles."
            or "strictly greater than 0.5" not in str(
                analysis.get("classification", {}).get("radio_off_majority"))
            or "at most 0.5" not in str(
                analysis.get("classification", {}).get("radio_off_not_majority"))):
        raise ValueError("one-shot plan fixed analysis or majority threshold differs")
    prerequisites = plan.get("execution_prerequisites")
    if not isinstance(prerequisites, list) or not any(
            "source freeze" in item.lower() for item in prerequisites if isinstance(item, str)):
        raise ValueError("one-shot plan does not require source-freeze verification")
    prerequisite_text = " ".join(
        item.lower() for item in prerequisites if isinstance(item, str)
    )
    for required_phrase in (
        "after the rom query, repeat the live a/b source-off check",
        "no more than 15 seconds old",
        "rom query is bounded to 10 seconds",
        "serial-capable capture api itself verifies",
        "finalizer accepts only the canonical capture and lock paths",
    ):
        if required_phrase not in prerequisite_text:
            raise ValueError("one-shot plan omits a required source-off, provenance, or fixed-path guard")
    if plan.get("restoration", {}).get("image_sha256") != (
            "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"):
        raise ValueError("one-shot plan restoration image identity is not the pinned rawburst .15 image")
    stop_rules = plan.get("stop_rules")
    if (not isinstance(stop_rules, list)
            or not any("do not retry" in item.lower() for item in stop_rules if isinstance(item, str))
            or not any("do not change thresholds" in item.lower()
                       for item in stop_rules if isinstance(item, str))):
        raise ValueError("one-shot plan must prohibit retries and post-observation plan changes")
    return plan


def _load_json(repo: Path, path: Path) -> tuple[dict[str, Any], bytes]:
    raw = (repo / path).read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"{path.as_posix()} must contain a JSON object")
    return value, raw


def _artifact(repo: Path, path_value: str, expected_sha: str, expected_bytes: int,
              label: str) -> dict[str, Any]:
    path = _safe_git_path(path_value)
    target = repo / Path(path)
    if not target.is_file():
        raise ValueError(f"{label} artifact does not exist: {path}")
    raw = target.read_bytes()
    digest = sha256(raw)
    if len(raw) != expected_bytes or digest != expected_sha.upper():
        raise ValueError(f"{label} artifact bytes/hash differ from the pinned receipt")
    return {"path": path, "bytes": len(raw), "sha256": digest}


def _validate_candidate_build(repo: Path, head: str) -> dict[str, Any]:
    receipt, receipt_raw = _load_json(repo, CANDIDATE_BUILD_PATH)
    if (receipt.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("firmware_version") != "0.2.3-rawreg"
            or receipt.get("environment") != "rxrawreg160diag460800"
            or receipt.get("cpu_mhz") != 160
            or receipt.get("serial_baud") != 460800
            or receipt.get("target_execution") != "NOT_RUN"
            or receipt.get("source_hash_method") !=
            "SHA-256 of committed Git blob bytes at source_commit_at_build"):
        raise ValueError("candidate build receipt is not the PASS, build-only pinned .2.3 profile")
    source_commit = receipt.get("source_commit_at_build")
    if not isinstance(source_commit, str) or not _is_ancestor(repo, source_commit, head):
        raise ValueError("candidate build source commit is not an ancestor of the frozen checkout")
    source_hashes = receipt.get("source_sha256")
    if not isinstance(source_hashes, dict) or not source_hashes:
        raise ValueError("candidate build receipt lacks committed-source hashes")
    for path, expected in source_hashes.items():
        if not isinstance(path, str) or not isinstance(expected, str):
            raise ValueError("candidate build source hash map is malformed")
        build_blob = _git_blob(repo, source_commit, path)
        current_blob = _git_blob(repo, head, path)
        if sha256(build_blob) != expected.upper() or build_blob != current_blob:
            raise ValueError(f"candidate build input changed since its exact build: {path}")
    image = receipt.get("image")
    if not isinstance(image, dict) or image.get("path") != CANDIDATE_IMAGE_PATH.as_posix():
        raise ValueError("candidate build receipt has the wrong image path")
    image_pin = _artifact(
        repo, image["path"], str(image.get("sha256", "")), image.get("bytes"),
        "candidate image",
    )
    if image_pin["sha256"] != "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88":
        raise ValueError("candidate image differs from the fixed .2.3 artifact")
    map_receipt = receipt.get("memory_map_receipt")
    if (not isinstance(map_receipt, dict) or map_receipt.get("result") != "PASS"
            or not isinstance(map_receipt.get("path"), str)):
        raise ValueError("candidate build receipt lacks a passing linked-map receipt")
    map_path = _safe_git_path(map_receipt["path"])
    map_file = repo / Path(map_path)
    if not map_file.is_file() or sha256(map_file.read_bytes()) != str(
            map_receipt.get("sha256", "")).upper():
        raise ValueError("candidate memory-map receipt file differs from build receipt")
    map_json = json.loads(map_file.read_bytes())
    if map_json.get("result") != "PASS":
        raise ValueError("candidate linked-memory map receipt is not PASS")
    elf = receipt.get("elf")
    if (not isinstance(elf, dict)
            or str(map_json.get("elf_sha256", "")).upper() != str(elf.get("sha256", "")).upper()):
        raise ValueError("candidate memory-map receipt does not bind the build ELF")
    return {
        "receipt": {"path": CANDIDATE_BUILD_PATH.as_posix(),
                    "sha256": sha256(receipt_raw)},
        "source_commit_at_build": source_commit,
        "image": image_pin,
        "memory_map_receipt": {"path": map_path,
                                "sha256": str(map_receipt["sha256"]).upper()},
    }


def _validate_restore_build(repo: Path) -> dict[str, Any]:
    receipt, raw = _load_json(repo, RESTORE_BUILD_PATH)
    expected_sha = "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"
    expected_bytes = 284_288
    if (receipt.get("result") != "PASS" or receipt.get("sha256") != expected_sha
            or receipt.get("bytes") != expected_bytes
            or receipt.get("specimen") != "rx-rawburst-460800-0.1.5"):
        raise ValueError("restoration build receipt is not the pinned rawburst 0.1.5 profile")
    image = _artifact(repo, RESTORE_IMAGE_PATH.as_posix(), expected_sha,
                      expected_bytes, "restoration image")
    return {"receipt": {"path": RESTORE_BUILD_PATH.as_posix(), "sha256": sha256(raw)},
            "image": image}


def _pin_sources(repo: Path, head: str) -> dict[str, str]:
    pins: dict[str, str] = {}
    for path in PINNED_SOURCE_PATHS:
        blob = _git_blob(repo, head, path)
        _working_blob_matches(repo, head, path)
        pins[path] = sha256(blob)
    return pins


def make_freeze(repo: Path = ROOT) -> dict[str, Any]:
    repo = repo.resolve()
    branch, head = _assert_expected_checkout(repo)
    plan_bytes = _git_blob(repo, head, PLAN_PATH.as_posix())
    plan = _validate_plan(repo, plan_bytes)
    sources = _pin_sources(repo, head)
    candidate = _validate_candidate_build(repo, head)
    restore = _validate_restore_build(repo)
    return {
        "schema": FREEZE_SCHEMA,
        "experiment_id": EXPERIMENT_ID,
        "status": "FROZEN-SOURCES; CI AND PHYSICAL EXECUTION NOT YET QUALIFIED",
        "branch": branch,
        "source_commit": head,
        "pull_request": PULL_REQUEST,
        "plan": {"path": PLAN_PATH.as_posix(), "sha256": sha256(plan_bytes),
                 "revision": plan["plan_revision"]},
        "candidate": candidate,
        "restoration": restore,
        "pinned_source_blobs_sha256": sources,
        "required_workflows": list(REQUIRED_WORKFLOWS),
        "required_runs": [dict(item) for item in REQUIRED_RUNS],
        "execution_authorization": {
            "required_ci_schema": CI_SCHEMA,
            "ci_receipt_must_bind_current_head": True,
            "fresh_post_ci_identity_preflight_required": True,
            "custom_tx": False,
            "capture_count": 1,
            "retry_count": 0,
            "no_threshold_or_plan_changes_after_observation": True,
        },
    }


def verify_freeze(repo: Path = ROOT, freeze_path: Path = FREEZE_PATH) -> dict[str, Any]:
    repo = repo.resolve()
    freeze_rel = _safe_git_path(freeze_path.as_posix())
    branch, head = _assert_expected_checkout(repo)
    raw = (repo / Path(freeze_rel)).read_bytes()
    freeze = json.loads(raw)
    if not isinstance(freeze, dict):
        raise ValueError("source freeze must be a JSON object")
    # The manifest must itself be a committed file; tracked-clean checkout below
    # ensures the file in use is exactly that committed copy.
    head_freeze = _git_blob(repo, head, freeze_rel)
    _working_blob_matches(repo, head, freeze_rel)
    if (freeze.get("schema") != FREEZE_SCHEMA
            or freeze.get("experiment_id") != EXPERIMENT_ID
            or freeze.get("branch") != branch
            or freeze.get("pull_request") != PULL_REQUEST):
        raise ValueError("source freeze identity does not match this experiment branch and PR")
    source_commit = freeze.get("source_commit")
    if (not isinstance(source_commit, str)
            or not _is_ancestor(repo, source_commit, head)):
        raise ValueError("frozen source commit is not an ancestor of current HEAD")
    plan = _git_blob(repo, head, PLAN_PATH.as_posix())
    _validate_plan(repo, plan)
    plan_pin = freeze.get("plan")
    if (not isinstance(plan_pin, dict) or plan_pin.get("path") != PLAN_PATH.as_posix()
            or plan_pin.get("sha256") != sha256(plan)):
        raise ValueError("current frozen plan does not match source-freeze hash")
    pins = freeze.get("pinned_source_blobs_sha256")
    if not isinstance(pins, dict) or set(pins) != set(PINNED_SOURCE_PATHS):
        raise ValueError("source freeze source/test inventory is incomplete or unexpected")
    for path, expected in pins.items():
        frozen_blob = _git_blob(repo, source_commit, path)
        current_blob = _git_blob(repo, head, path)
        if sha256(frozen_blob) != expected or frozen_blob != current_blob:
            raise ValueError(f"frozen source changed at HEAD: {path}")
        _working_blob_matches(repo, head, path)
    candidate = _validate_candidate_build(repo, head)
    restore = _validate_restore_build(repo)
    if freeze.get("candidate") != candidate or freeze.get("restoration") != restore:
        raise ValueError("candidate or restoration image/build receipt differs from the source freeze")
    if freeze.get("required_workflows") != list(REQUIRED_WORKFLOWS):
        raise ValueError("source freeze required workflow set differs from the reviewed set")
    if freeze.get("required_runs") != [dict(item) for item in REQUIRED_RUNS]:
        raise ValueError("source freeze required event/run matrix differs from reviewed qualification")
    return {
        "result": "PASS",
        "verification_result": "PASS",
        "experiment_id": EXPERIMENT_ID,
        "git_branch": branch,
        "git_head": head,
        "source_commit": source_commit,
        "source_freeze_path": freeze_rel,
        "source_freeze_sha256": sha256(head_freeze),
        "plan_sha256": plan_pin["sha256"],
        "candidate_image_sha256": candidate["image"]["sha256"],
        "restoration_image_sha256": restore["image"]["sha256"],
    }


def validate_ci_qualification(freeze: dict[str, Any], ci: dict[str, Any],
                              exact_head: str) -> dict[str, Any]:
    if (ci.get("schema") != CI_SCHEMA or ci.get("result") != "PASS"
            or ci.get("pull_request") != PULL_REQUEST
            or ci.get("head_sha") != exact_head
            or ci.get("head_branch") != BRANCH):
        raise ValueError("hosted CI receipt does not PASS for this exact PR #32 HEAD")
    required_runs = freeze.get("required_runs")
    runs = ci.get("runs")
    if (required_runs != [dict(item) for item in REQUIRED_RUNS]
            or not isinstance(runs, list)
            or len(runs) != len(REQUIRED_RUNS)):
        raise ValueError("source freeze or hosted CI receipt lacks the exact required run matrix")
    observed: dict[tuple[str, str], dict[str, Any]] = {}
    ids: set[int] = set()
    for item in runs:
        if not isinstance(item, dict):
            raise ValueError("hosted CI run entry must be an object")
        key = (item.get("workflow"), item.get("event"))
        if key in observed:
            raise ValueError("hosted CI receipt has duplicate workflow/event entries")
        observed[key] = item
    results: list[dict[str, Any]] = []
    for expected in REQUIRED_RUNS:
        key = (expected["workflow"], expected["event"])
        item = observed.get(key)
        run_id = item.get("run_id") if isinstance(item, dict) else None
        if (not isinstance(item, dict)
                or item.get("conclusion") != "success"
                or item.get("head_sha") != exact_head
                or item.get("head_branch") != BRANCH
                or item.get("pull_request") != expected["pull_request"]
                or isinstance(run_id, bool)
                or not isinstance(run_id, int) or run_id <= 0
                or run_id in ids):
            raise ValueError(
                "required hosted workflow run did not pass on exact HEAD/branch: "
                f"{expected['workflow']} ({expected['event']})"
            )
        completed_text = item.get("completed_at_utc")
        try:
            completed_at = datetime.fromisoformat(
                str(completed_text).replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError("hosted CI run lacks a valid completion timestamp") from exc
        if completed_at.tzinfo is None:
            raise ValueError("hosted CI completion timestamp lacks a timezone")
        ids.add(run_id)
        results.append({
            "workflow": expected["workflow"], "event": expected["event"],
            "pull_request": expected["pull_request"], "run_id": run_id,
            "conclusion": "success", "head_sha": exact_head,
            "head_branch": BRANCH,
            "completed_at_utc": completed_at.astimezone(timezone.utc).isoformat(
                timespec="microseconds"
            ).replace("+00:00", "Z"),
        })
    return {"result": "PASS", "head_sha": exact_head,
            "head_branch": BRANCH, "pull_request": PULL_REQUEST,
            "runs": results}


def verify_execution_prerequisites(freeze_path: str | Path,
                                   ci_receipt_path: str | Path,
                                   expected_head: str | None = None,
                                   repo: Path = ROOT) -> dict[str, Any]:
    """Verify committed sources and exact-head hosted CI before physical use.

    The returned mapping is safe to copy into a capture/flash receipt. It makes
    no serial calls and does not infer physical board identity or radio state.
    """
    repo = repo.resolve()
    verified = verify_freeze(repo, Path(freeze_path))
    if expected_head is not None and expected_head != verified["git_head"]:
        raise ValueError("current checkout HEAD differs from the explicitly expected commit")
    ci_file = Path(ci_receipt_path)
    if not ci_file.is_absolute():
        ci_file = repo / ci_file
    ci_raw = ci_file.resolve().read_bytes()
    ci = json.loads(ci_raw)
    if not isinstance(ci, dict):
        raise ValueError("hosted CI qualification receipt must be a JSON object")
    qualification = validate_ci_qualification(
        ci_freeze(repo, Path(freeze_path)), ci, verified["git_head"]
    )
    return {
        **verified,
        "hosted_ci": qualification,
        "hosted_ci_head_sha": qualification["head_sha"],
        "hosted_ci_run_ids": {
            f"{item['workflow']}:{item['event']}": item["run_id"]
            for item in qualification["runs"]
        },
        "hosted_ci_completed_at_utc_by_run": {
            str(item["run_id"]): item["completed_at_utc"]
            for item in qualification["runs"]
        },
        "hosted_ci_receipt_path": ci_file.name,
        "hosted_ci_receipt_sha256": sha256(ci_raw),
        "physical_execution_gate": "PASS",
    }


def verify_one_shot_execution(repo: Path = ROOT, freeze_path: Path = FREEZE_PATH,
                              ci_qualification_path: Path | None = None) -> dict[str, Any]:
    if ci_qualification_path is None:
        raise ValueError("physical execution requires an exact-head hosted CI qualification receipt")
    return verify_execution_prerequisites(freeze_path, ci_qualification_path, repo=repo)


def ci_freeze(repo: Path = ROOT, freeze_path: Path = FREEZE_PATH) -> dict[str, Any]:
    """Read an already-verified freeze after verifying its committed identity."""
    freeze_rel = _safe_git_path(freeze_path.as_posix())
    head = _git_text(repo.resolve(), "rev-parse", "HEAD")
    raw = _git_blob(repo.resolve(), head, freeze_rel)
    freeze = json.loads(raw)
    if not isinstance(freeze, dict) or freeze.get("schema") != FREEZE_SCHEMA:
        raise ValueError("source freeze is malformed")
    return freeze


def write_freeze(repo: Path = ROOT, *, refresh: bool = False,
                 freeze_path: Path = FREEZE_PATH) -> dict[str, Any]:
    repo = repo.resolve()
    destination = (repo / freeze_path).resolve()
    if destination.exists() and not refresh:
        raise FileExistsError(f"refusing to overwrite existing source freeze: {freeze_path}")
    if refresh and destination.exists():
        current = json.loads(destination.read_text(encoding="utf-8"))
        if (not isinstance(current, dict)
                or current.get("experiment_id") != EXPERIMENT_ID
                or current.get("plan", {}).get("sha256") != sha256(
                    (repo / PLAN_PATH).read_bytes())):
            raise ValueError("refusing refresh after plan identity or scientific hash changed")
    freeze = make_freeze(repo)
    destination.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(freeze, indent=2, sort_keys=True) + "\n").encode("utf-8")
    destination.write_bytes(raw)
    return {"result": "PASS", "created" if not refresh else "refreshed":
            freeze_path.as_posix(), "source_commit": freeze["source_commit"],
            "plan_sha256": freeze["plan"]["sha256"],
            "pinned_source_count": len(freeze["pinned_source_blobs_sha256"])}
