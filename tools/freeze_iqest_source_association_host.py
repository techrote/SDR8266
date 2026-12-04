#!/usr/bin/env python3
"""Freeze and verify the exact R5 host, firmware, plan, and test sources."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-iqest-source-association-host-freeze-v1"
CLAIM_CLASS = "SOURCE-PROVENANCE-FREEZE"
PLAN_PATH = "research/iqest-source-association-001/plan.json"
PLAN_SHA256 = "D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD"
FREEZE_PATH = "research/iqest-source-association-001/host-source-freeze.json"
SCOPE_PREFIXES = (
    "python/sdr8266/",
    "tools/",
    "specimens/rx/",
    "specimens/tx/",
)
EXACT_PATHS = (
    ".gitattributes",
    "AGENTS.md",
    ".github/workflows/receiver-inference.yml",
    "requirements.txt",
    "requirements-build.txt",
    "research/iqest-source-association-001/METHOD.md",
    PLAN_PATH,
    "dist/rxrawreg/rx-iqest-raw-register-0.2.1-160mhz-timing.bin",
    "dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin",
    "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
    "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
    "evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json",
    "evidence/build/rx-iqest-raw-register-0.2.1-160mhz-map.json",
    "evidence/build/tx-fixed-2412-0.1.19.json",
    "evidence/build/tx-fixed-2412-0.1.18.json",
    "evidence/build/rx-rawburst-460800-0.1.5.json",
    "evidence/build/pinned-firmware-provenance.json",
    "tools/pinned_firmware_provenance_candidates.json",
)
TEST_NAMES = {
    "test_iqest_source_association_orchestration.py",
    "test_iqest_source_association_tools.py",
    "test_iqest_source_association.py",
    "test_iqest_source_association_host_freeze.py",
    "test_rxwire.py",
    "test_iqest_raw_candidate_rom_recovery.py",
    "test_flash_iqest_raw_candidate.py",
    "test_restore_iqest_raw_candidate.py",
    "test_capture_iqest_raw_registers.py",
    "test_replay_iqest_raw_register_capture.py",
}
SCOPE_DESCRIPTION = (
    "Exact committed and Windows working-tree bytes for the R5 runner, offline analysis, "
    "dependencies, tests, firmware sources/configuration, candidate images with source-bound "
    "receipts, exact TX 0.1.18 and rawburst 0.1.5 restoration images with legacy receipts, "
    "and method. The restoration receipts are not source-bound. This is source provenance "
    "only; it does not establish target execution or RF behavior."
)
RX_IMAGE_SHA256 = "6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624"
TX_IMAGE_SHA256 = "D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101"
RX_BUILD_RECEIPT = "evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json"
TX_BUILD_RECEIPT = "evidence/build/tx-fixed-2412-0.1.19.json"
RX_MAP_RECEIPT = "evidence/build/rx-iqest-raw-register-0.2.1-160mhz-map.json"
PINNED_PROVENANCE = "evidence/build/pinned-firmware-provenance.json"
PINNED_CANDIDATES = "tools/pinned_firmware_provenance_candidates.json"
PINNED_PROVENANCE_SHA256 = "53E5DD2A98C4B9874AFA977D05A770771E3CBB09295EA4ED4D45D9C36F08CC17"
PINNED_CANDIDATES_SHA256 = "D49DC23C0782F3604963EE5876B138E33ACA5BF276727535F9E02D8F3CF16E5D"
RESTORATION_IMAGES = (
    {
        "role": "Board B TX restoration",
        "firmware_id": "tx-fixed-2412-0.1.18",
        "artifact_path": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "artifact_sha256": "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C",
        "bytes": 289728,
        "receipt_path": "evidence/build/tx-fixed-2412-0.1.18.json",
        "receipt_sha256": "0BB27A138082DC381950167B8D4E6A4E800F238F7C17B79056F38FC13497AAD0",
        "specimen": "tx-fixed-2412-0.1.18",
        "settings": {
            "board_profile": "esp12e",
            "cpu_hz": "80000000L",
            "flash_hz": "40000000L",
            "flash_mode": "dout",
            "framework": "framework-arduinoespressif8266 @ 3.30102.0",
            "platform": "espressif8266@4.2.1",
        },
    },
    {
        "role": "Board C RX restoration",
        "firmware_id": "rx-rawburst-460800-0.1.5",
        "artifact_path": "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "artifact_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
        "bytes": 284288,
        "receipt_path": "evidence/build/rx-rawburst-460800-0.1.5.json",
        "receipt_sha256": "2FFEAC0E323FCBF1115B799DAF853CFC264245F0827F2A09061ED0BD8D6492D4",
        "specimen": "rx-rawburst-460800-0.1.5",
        "settings": {
            "board_profile": "esp12e",
            "cpu_hz": "160000000L",
            "flash_hz": "40000000L",
            "flash_mode": "dout",
            "framework": "framework-arduinoespressif8266 @ 3.30102.0",
            "platform": "espressif8266@4.2.1",
        },
    },
)
RX_REQUIRED_SOURCES = {
    "python/sdr8266/iqest_raw_replay.py",
    "python/sdr8266/iqest_register_model.py",
    "python/sdr8266/rxwire.py",
    "specimens/rx/platformio.ini",
    "specimens/rx/src/rawreg_main.cpp",
    "tools/capture_iqest_raw_registers.py",
    "tools/flash_iqest_raw_candidate.py",
    "tools/qualify_iqest_raw_register_build.py",
    "tools/qualify_iqest_raw_register_map.py",
    "tools/replay_iqest_raw_register_capture.py",
    "tools/restore_iqest_raw_candidate.py",
}
TX_SETTINGS = {
    "platform": "espressif8266@4.2.1",
    "framework": "framework-arduinoespressif8266 @ 3.30102.0",
    "board_profile": "esp12e",
    "cpu_hz": "80000000L",
    "flash_hz": "40000000L",
    "flash_mode": "dout",
}
TX_REQUIREMENTS = {"requirements.txt", "requirements-build.txt"}


def _git(repo: Path, *args: str, binary: bool = False) -> str | bytes:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout if binary else result.stdout.decode("utf-8").strip()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _check_source_worktree(repo: Path, *, allow_physical_evidence: bool = False) -> list[str]:
    status = str(_git(repo, "status", "--porcelain=v1", "--untracked-files=all"))
    allowed: list[str] = []
    for line in status.splitlines():
        if (allow_physical_evidence and line.startswith("?? ")
                and line[3:].replace("\\", "/").startswith((
                    "evidence/physical/iqest-source-association-001/",
                    "evidence/physical/receiver-inference-002/",
                ))):
            allowed.append(line[3:])
            continue
        raise ValueError("source freeze requires unchanged tracked sources and no untracked files outside physical evidence")
    return allowed


def _all_paths(repo: Path, revision: str) -> list[str]:
    raw = _git(repo, "ls-tree", "-r", "--name-only", "-z", revision, binary=True)
    assert isinstance(raw, bytes)
    return [item.decode("utf-8") for item in raw.split(b"\0") if item]


def _scope_paths(repo: Path, revision: str) -> list[str]:
    paths = _all_paths(repo, revision)
    selected = {
        path for path in paths
        if path in EXACT_PATHS
        or path.startswith(SCOPE_PREFIXES)
        or (path.startswith("tests/") and Path(path).name in TEST_NAMES)
    }
    missing = sorted(set(EXACT_PATHS) - set(paths))
    if missing:
        raise ValueError("source freeze inputs are not tracked: " + ", ".join(missing))
    return sorted(selected)


def _blob(repo: Path, revision: str, path: str) -> tuple[str, bytes]:
    blob_id = str(_git(repo, "rev-parse", f"{revision}:{path}"))
    data = _git(repo, "show", f"{revision}:{path}", binary=True)
    assert isinstance(data, bytes)
    return blob_id, data


def _is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    result = subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant],
                            cwd=repo, capture_output=True, check=False)
    if result.returncode not in {0, 1}:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git merge-base failed: {detail}")
    return result.returncode == 0


def _json_blob(repo: Path, revision: str, path: str) -> dict[str, Any]:
    _blob_id, data = _blob(repo, revision, path)
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError(f"{path} is not a JSON object")
    return value


def _check_build_sources(repo: Path, revision: str, receipt_path: str,
                         expected_image_sha: str, *, receiver: bool) -> None:
    receipt = _json_blob(repo, revision, receipt_path)
    if receipt.get("result") != "PASS":
        raise ValueError(f"{receipt_path} is not a passing build receipt")
    build_commit = receipt.get("source_commit_at_build" if receiver else "source_commit")
    source_hashes = receipt.get("source_sha256" if receiver else "source_input_sha256")
    if (not isinstance(build_commit, str) or not isinstance(source_hashes, dict)
            or not source_hashes):
        label = "RX" if receiver else "TX"
        raise ValueError(f"{label} build receipt lacks committed source provenance")
    if not _is_ancestor(repo, build_commit, revision):
        raise ValueError(f"{receipt_path} source commit is not an ancestor of the frozen source")
    if receiver:
        required_sources = RX_REQUIRED_SOURCES
        if set(source_hashes) != required_sources:
            missing = sorted(required_sources - set(source_hashes))
            extra = sorted(set(source_hashes) - required_sources)
            raise ValueError(
                "RX build receipt source inventory differs from the frozen candidate inputs: "
                f"missing={missing}, extra={extra}"
            )
        current_rx_candidate_sources = {
            path for path in _all_paths(repo, revision)
            if path == "specimens/rx/platformio.ini"
            or path.startswith("specimens/rx/src/")
            or path.startswith("specimens/rx/lib/")
            or path.startswith("specimens/rx/include/")
        }
        expected_rx_candidate_sources = {
            "specimens/rx/platformio.ini",
            "specimens/rx/src/main.cpp",
            "specimens/rx/src/rawreg_main.cpp",
        }
        if current_rx_candidate_sources != expected_rx_candidate_sources:
            raise ValueError(
                "RX candidate build inputs changed after the pinned receipt: "
                + ", ".join(sorted(current_rx_candidate_sources ^ expected_rx_candidate_sources))
            )
        if (receipt.get("schema") != "sdr8266-iqest-raw-register-build-v1"
                or receipt.get("environment") != "rxrawreg160timing"
                or receipt.get("firmware_version") != "0.2.1-rawreg"
                or receipt.get("cpu_mhz") != 160
                or receipt.get("serial_baud") != 115200):
            raise ValueError("RX build receipt does not bind the frozen 0.2.1/160 MHz/115200 profile")
    else:
        def tx_build_inputs(at_revision: str) -> set[str]:
            tracked = set(_all_paths(repo, at_revision))
            return {
                path for path in tracked
                if path.startswith("specimens/tx/") or path in TX_REQUIREMENTS
            } | {"specimens/tx/platformio.ini", "specimens/tx/src/main.cpp"}
        build_commit_sources = tx_build_inputs(build_commit)
        current_sources = tx_build_inputs(revision)
        required_sources = build_commit_sources
        if current_sources != build_commit_sources:
            raise ValueError(
                "TX firmware source inventory changed after its build receipt: "
                + ", ".join(sorted(current_sources ^ build_commit_sources))
            )
        if set(source_hashes) != required_sources:
            missing = sorted(required_sources - set(source_hashes))
            extra = sorted(set(source_hashes) - required_sources)
            raise ValueError(
                "TX build receipt source inventory differs from tracked build inputs: "
                f"missing={missing}, extra={extra}"
            )
        if (receipt.get("specimen") != "tx-fixed-2412-0.1.19"
                or receipt.get("build_command") != ["pio", "run", "-e", "fixed2412"]
                or receipt.get("working_tree_clean") is not True
                or receipt.get("settings") != TX_SETTINGS
                or receipt.get("xtensa_toolchain_pin") != "toolchain-xtensa@2.100300.220621"):
            raise ValueError("TX build receipt does not bind the pinned fixed2412/0.1.19 build profile")
        if str(_git(repo, "rev-parse", f"{build_commit}^{{tree}}")) != receipt.get("source_tree"):
            raise ValueError("TX build receipt source tree ID does not match its source commit")
    missing_sources = sorted(required_sources - set(source_hashes))
    if missing_sources:
        raise ValueError(
            f"{receipt_path} omits required source inputs: " + ", ".join(missing_sources)
        )
    for path, expected_sha in source_hashes.items():
        if not isinstance(path, str) or not isinstance(expected_sha, str):
            raise ValueError(f"{receipt_path} contains an invalid source hash entry")
        _build_blob, build_bytes = _blob(repo, build_commit, path)
        _frozen_blob, frozen_bytes = _blob(repo, revision, path)
        if _sha256(build_bytes) != expected_sha.upper() or build_bytes != frozen_bytes:
            raise ValueError(f"{receipt_path} source input differs from the frozen checkout: {path}")

    if receiver:
        image = receipt.get("image")
        map_ref = receipt.get("memory_map_receipt")
        if not isinstance(image, dict) or image.get("sha256", "").upper() != expected_image_sha:
            raise ValueError("RX build receipt does not bind the pinned 0.2.1 candidate image")
        if (image.get("path") != EXACT_PATHS[7]
                or image.get("bytes") != 294128):
            raise ValueError("RX build receipt names an unexpected candidate image path")
        if not isinstance(map_ref, dict) or map_ref.get("path") != RX_MAP_RECEIPT:
            raise ValueError("RX build receipt does not bind its linked-memory map receipt")
        map_receipt = _json_blob(repo, revision, RX_MAP_RECEIPT)
        _map_blob, map_bytes = _blob(repo, revision, RX_MAP_RECEIPT)
        if (_sha256(map_bytes) != map_ref.get("sha256", "").upper()
                or map_receipt.get("result") != "PASS"):
            raise ValueError("RX linked-memory map receipt hash or result does not pass")
    else:
        if receipt.get("sha256", "").upper() != expected_image_sha:
            raise ValueError("TX build receipt does not bind the pinned 0.1.19 candidate image")
        if (receipt.get("firmware_file") != Path(EXACT_PATHS[8]).name
                or receipt.get("bytes") != 289824):
            raise ValueError("TX build receipt names an unexpected candidate image")


def _validate_restoration_artifacts(repo: Path, revision: str) -> list[dict[str, Any]]:
    """Bind both restoration images to their exact historically qualified receipts."""
    provenance_bytes = _blob(repo, revision, PINNED_PROVENANCE)[1]
    candidates_bytes = _blob(repo, revision, PINNED_CANDIDATES)[1]
    if _sha256(provenance_bytes) != PINNED_PROVENANCE_SHA256:
        raise ValueError("pinned firmware rebuild provenance report bytes changed")
    if _sha256(candidates_bytes) != PINNED_CANDIDATES_SHA256:
        raise ValueError("pinned firmware candidate manifest bytes changed")
    provenance = json.loads(provenance_bytes)
    candidates = json.loads(candidates_bytes)
    if (provenance.get("schema") != "sdr8266-pinned-firmware-source-image-rebuild-v1"
            or provenance.get("status") != "PASS"
            or provenance.get("claim_class") != "HISTORICAL_CLEAN_REBUILD_IMAGE_PARITY"
            or provenance.get("physical_execution") != "NOT_RUN"
            or provenance.get("hardware_accessed") is not False
            or provenance.get("serial_ports_opened") is not False
            or provenance.get("radio_emission") is not False):
        raise ValueError("pinned firmware provenance report has unexpected claims")
    if (candidates.get("schema") != "sdr8266-pinned-firmware-provenance-candidates-v1"
            or candidates.get("target_toolchain", {}).get("xtensa")
            != "toolchain-xtensa@2.100300.220621"):
        raise ValueError("pinned firmware candidate manifest identity is invalid")
    candidate_rows = {row.get("firmware_id"): row for row in candidates.get("rows", [])
                      if isinstance(row, dict)}
    provenance_rows = {row.get("firmware_id"): row for row in provenance.get("rows", [])
                       if isinstance(row, dict)}
    frozen = []
    for expected in RESTORATION_IMAGES:
        image_bytes = _blob(repo, revision, expected["artifact_path"])[1]
        receipt_bytes = _blob(repo, revision, expected["receipt_path"])[1]
        if (len(image_bytes) != expected["bytes"]
                or _sha256(image_bytes) != expected["artifact_sha256"]):
            raise ValueError(f"{expected['role']} bytes do not match the pinned restoration image")
        if _sha256(receipt_bytes) != expected["receipt_sha256"]:
            raise ValueError(f"{expected['role']} build receipt bytes changed")
        receipt = json.loads(receipt_bytes)
        if (receipt.get("claim_class") != "TARGET-BUILD"
                or receipt.get("result") != "PASS"
                or receipt.get("specimen") != expected["specimen"]
                or receipt.get("firmware_file") != Path(expected["artifact_path"]).name
                or receipt.get("sha256", "").upper() != expected["artifact_sha256"]
                or receipt.get("bytes") != expected["bytes"]
                or receipt.get("settings") != expected["settings"]
                or receipt.get("image_header_and_checksum") != "PASS"
                or receipt.get("platformio_core") != "6.2.0"
                or receipt.get("xtensa_toolchain_pin") != "toolchain-xtensa@2.100300.220621"):
            raise ValueError(f"{expected['role']} build receipt does not match the pinned artifact")
        candidate = candidate_rows.get(expected["firmware_id"])
        report = provenance_rows.get(expected["firmware_id"])
        for row, label in ((candidate, "candidate manifest"), (report, "rebuild report")):
            if (not isinstance(row, dict)
                    or row.get("artifact_path") != expected["artifact_path"]
                    or row.get("artifact_sha256", row.get("expected_artifact_sha256", "")).upper()
                    != expected["artifact_sha256"]
                    or row.get("build_receipt_path") != expected["receipt_path"]
                    or row.get("build_receipt_sha256", "").upper() != expected["receipt_sha256"]):
                raise ValueError(f"{expected['role']} is not bound by the pinned {label}")
        if (report.get("image_parity") != "PASS"
                or report.get("rebuilt_artifact_sha256", "").upper() != expected["artifact_sha256"]
                or report.get("image_header_and_checksum") != "PASS"):
            raise ValueError(f"{expected['role']} lacks a passing clean-rebuild image-parity result")
        frozen.append({
            "role": expected["role"],
            "firmware_id": expected["firmware_id"],
            "artifact_path": expected["artifact_path"],
            "artifact_sha256": expected["artifact_sha256"],
            "artifact_bytes": expected["bytes"],
            "build_receipt_path": expected["receipt_path"],
            "build_receipt_sha256": expected["receipt_sha256"],
            "build_settings": expected["settings"],
            "platformio_core": receipt["platformio_core"],
            "standalone_esptool": receipt["standalone_esptool"],
            "xtensa_toolchain_pin": receipt["xtensa_toolchain_pin"],
            "source_provenance": "NOT_RECORDED_IN_LEGACY_BUILD_RECEIPT",
            "historical_rebuild_parity": "PASS",
            "physical_execution": "NOT_RUN",
        })
    return frozen


def _validate_plan_and_builds(repo: Path, revision: str) -> list[dict[str, Any]]:
    _plan_blob, plan_bytes = _blob(repo, revision, PLAN_PATH)
    if _sha256(plan_bytes) != PLAN_SHA256:
        raise ValueError("frozen R5 plan bytes do not match the preregistered SHA-256")
    for path, expected in ((EXACT_PATHS[7], RX_IMAGE_SHA256),
                           (EXACT_PATHS[8], TX_IMAGE_SHA256)):
        _image_blob, image_bytes = _blob(repo, revision, path)
        if _sha256(image_bytes) != expected:
            raise ValueError(f"pinned firmware image hash mismatch: {path}")
    _check_build_sources(repo, revision, RX_BUILD_RECEIPT, RX_IMAGE_SHA256, receiver=True)
    _check_build_sources(repo, revision, TX_BUILD_RECEIPT, TX_IMAGE_SHA256, receiver=False)
    return _validate_restoration_artifacts(repo, revision)


def create_freeze(repo: Path = ROOT, output: Path | None = None) -> dict[str, Any]:
    """Create a source freeze from a clean checkout; caller commits its output."""
    repo = repo.resolve()
    _check_source_worktree(repo)
    commit = str(_git(repo, "rev-parse", "HEAD"))
    tree = str(_git(repo, "rev-parse", "HEAD^{tree}"))
    restoration_artifacts = _validate_plan_and_builds(repo, commit)
    records = []
    for path in _scope_paths(repo, commit):
        blob_id, blob = _blob(repo, commit, path)
        working_path = repo / Path(path)
        if not working_path.is_file():
            raise ValueError(f"frozen source is missing from the working tree: {path}")
        working_bytes = working_path.read_bytes()
        records.append({
            "path": path,
            "git_blob": blob_id,
            "git_blob_sha256": _sha256(blob),
            "git_blob_bytes": len(blob),
            "working_tree_sha256": _sha256(working_bytes),
            "working_tree_bytes": len(working_bytes),
        })
    receipt = {
        "schema": SCHEMA,
        "result": "PASS",
        "claim_class": CLAIM_CLASS,
        "source_commit": commit,
        "source_tree": tree,
        "source_worktree_clean": True,
        "plan_file": PLAN_PATH,
        "plan_sha256": PLAN_SHA256,
        "rx_build_receipt_file": RX_BUILD_RECEIPT,
        "tx_build_receipt_file": TX_BUILD_RECEIPT,
        "restoration_artifacts": restoration_artifacts,
        "scope_prefixes": list(SCOPE_PREFIXES),
        "source_file_count": len(records),
        "files": records,
        "scope": SCOPE_DESCRIPTION,
    }
    destination = output or (repo / FREEZE_PATH)
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing source freeze {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def verify_freeze(repo: Path, freeze_path: Path,
                  qualified_head: str | None = None) -> dict[str, Any]:
    """Verify a committed freeze with unchanged sources and only evidence outputs untracked."""
    repo = repo.resolve()
    freeze_path = freeze_path.resolve()
    if not freeze_path.is_file():
        raise FileNotFoundError(freeze_path)
    if freeze_path != (repo / Path(FREEZE_PATH)).resolve():
        raise ValueError(f"source-freeze receipt must be the tracked {FREEZE_PATH}")
    allowed_untracked_evidence = _check_source_worktree(repo, allow_physical_evidence=True)
    receipt_bytes = freeze_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    if not isinstance(receipt, dict) or receipt.get("schema") != SCHEMA or receipt.get("result") != "PASS":
        raise ValueError("source-freeze receipt schema/result is invalid")
    fixed_metadata = {
        "claim_class": CLAIM_CLASS,
        "source_worktree_clean": True,
        "plan_file": PLAN_PATH,
        "plan_sha256": PLAN_SHA256,
        "rx_build_receipt_file": RX_BUILD_RECEIPT,
        "tx_build_receipt_file": TX_BUILD_RECEIPT,
        "scope_prefixes": list(SCOPE_PREFIXES),
        "scope": SCOPE_DESCRIPTION,
    }
    for field, expected in fixed_metadata.items():
        if receipt.get(field) != expected:
            raise ValueError(f"source-freeze fixed metadata is invalid: {field}")
    head = str(_git(repo, "rev-parse", "HEAD"))
    tree = str(_git(repo, "rev-parse", "HEAD^{tree}"))
    if qualified_head is not None:
        if (len(qualified_head) != len(head)
                or any(char not in "0123456789abcdefABCDEF" for char in qualified_head)
                or head.lower() != qualified_head.lower()):
            raise ValueError("current checkout HEAD does not equal the operator-supplied full qualification head")
    freeze_blob, committed_freeze = _blob(repo, head, FREEZE_PATH)
    if committed_freeze != receipt_bytes:
        raise ValueError("source-freeze receipt bytes do not match the tracked committed copy")
    source_commit = receipt.get("source_commit")
    if not isinstance(source_commit, str) or not _is_ancestor(repo, source_commit, head):
        raise ValueError("current checkout is not a descendant of the source-freeze commit")
    if str(_git(repo, "rev-parse", f"{source_commit}^{{tree}}")) != receipt.get("source_tree"):
        raise ValueError("source-freeze source tree ID does not match Git")
    if receipt.get("plan_file") != PLAN_PATH or receipt.get("plan_sha256") != PLAN_SHA256:
        raise ValueError("source-freeze plan identity is invalid")
    restoration_artifacts = _validate_plan_and_builds(repo, head)
    if receipt.get("restoration_artifacts") != restoration_artifacts:
        raise ValueError("source-freeze restoration artifact summary does not match pinned artifacts")

    records = receipt.get("files")
    if not isinstance(records, list) or receipt.get("source_file_count") != len(records):
        raise ValueError("source-freeze file inventory is invalid")
    record_paths = [item.get("path") for item in records if isinstance(item, dict)]
    if len(record_paths) != len(records) or record_paths != sorted(set(record_paths)):
        raise ValueError("source-freeze file list is malformed or not canonical")
    if record_paths != _scope_paths(repo, source_commit):
        raise ValueError("source-freeze file inventory does not cover the declared source scope")
    if record_paths != _scope_paths(repo, head):
        raise ValueError("current source scope contains files absent from the freeze")
    for record in records:
        path = record["path"]
        blob_id, blob = _blob(repo, head, path)
        working_path = repo / Path(path)
        if not working_path.is_file():
            raise ValueError(f"frozen source is missing from the working tree: {path}")
        working_bytes = working_path.read_bytes()
        if (blob_id != record.get("git_blob")
                or _sha256(blob) != record.get("git_blob_sha256")
                or len(blob) != record.get("git_blob_bytes")
                or _sha256(working_bytes) != record.get("working_tree_sha256")
                or len(working_bytes) != record.get("working_tree_bytes")):
            raise ValueError(f"source differs from the committed freeze: {path}")
    return {
        "result": "PASS",
        "schema": SCHEMA,
        "freeze_sha256": _sha256(receipt_bytes),
        "source_commit": source_commit,
        "source_tree": receipt.get("source_tree"),
        "current_commit": head,
        "current_tree": tree,
        "qualified_head_sha": qualified_head,
        "qualified_head_verified": qualified_head is None or head.lower() == qualified_head.lower(),
        "source_file_count": len(records),
        "plan_sha256": PLAN_SHA256,
        "working_tree_clean": not allowed_untracked_evidence,
        "source_worktree_clean": True,
        "allowed_untracked_evidence_count": len(allowed_untracked_evidence),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--create", action="store_true",
                       help="create the tracked freeze receipt from a clean source checkout")
    group.add_argument("--verify", type=Path,
                       help="verify a committed freeze against the current source-clean checkout")
    parser.add_argument("--output", type=Path,
                        help=f"receipt path for --create (default: {FREEZE_PATH})")
    parser.add_argument("--qualified-head",
                        help="operator-supplied full SHA after required hosted workflows pass; checked against local HEAD")
    args = parser.parse_args()
    try:
        if args.create:
            if args.qualified_head:
                parser.error("--qualified-head applies only with --verify")
            receipt = create_freeze(ROOT, args.output)
        else:
            if not args.qualified_head:
                parser.error("--verify requires --qualified-head from the passing hosted run")
            receipt = verify_freeze(ROOT, args.verify, args.qualified_head)
    except Exception as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
