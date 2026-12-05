#!/usr/bin/env python3
"""Validate and freeze the R5-preserving IQEST source-association follow-on."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = Path("research/iqest-source-association-002/plan.json")
METHOD_PATH = Path("research/iqest-source-association-002/METHOD.md")
FREEZE_PATH = Path("research/iqest-source-association-002/plan-freeze.json")
VALIDATOR_PATH = Path("tools/freeze_iqest_source_association_002.py")
TEST_PATH = Path("tests/test_iqest_source_association_002_freeze.py")
GITATTRIBUTES_PATH = Path(".gitattributes")
HOST_READER_TEST_PATH = Path("tests/test_rxwire.py")
READER_SMOKE_DIR = Path("research/iqest-source-association-002/reader-smoke-001")
READER_SMOKE_METHOD_PATH = READER_SMOKE_DIR / "METHOD.md"
READER_SMOKE_PLAN_PATH = READER_SMOKE_DIR / "plan.json"
READER_SMOKE_RUNNER_PATH = Path("tools/qualify_iqest_reader_smoke_002.py")
READER_SMOKE_FINALIZER_PATH = Path("tools/finalize_iqest_reader_smoke_002.py")
READER_SMOKE_TEST_PATH = Path("tests/test_iqest_reader_smoke_002.py")
READER_SMOKE_BASELINE_WRAPPER_PATH = Path("tools/e4_board_c_v2_identity.py")
READER_SMOKE_BASELINE_SOURCE_PATH = Path("python/sdr8266/e4_board_c_v2_identity.py")
READER_SMOKE_BASELINE_TEST_PATH = Path("tests/test_e4_board_c_v2_identity.py")
READER_SMOKE_BASELINE_HELPER_SOURCE_PATHS = (
    Path("python/sdr8266/rawburst_capture.py"),
    Path("python/sdr8266/txcontrol.py"),
)
READER_SMOKE_BASELINE_HELPER_TEST_PATHS = (
    Path("tests/test_rawburst_capture.py"),
    Path("tests/test_txcontrol.py"),
)
FINALIZER_PATH = Path("python/sdr8266/iqest_source_association_002_finalizer.py")
GATE_HOOK_PATH = Path("python/sdr8266/iqest_source_association_002_gate.py")
FINALIZER_WRAPPER_PATH = Path("tools/finalize_iqest_source_association_002.py")
GATE_RECEIPT_TOOL_PATH = Path("tools/record_iqest_source_association_002_gate.py")
FINALIZER_TEST_PATH = Path("tests/test_iqest_source_association_002_finalizer.py")
FINALIZER_DEPENDENCIES = (
    Path("python/sdr8266/iqest_source_association.py"),
    Path("python/sdr8266/iqest_raw_replay.py"),
    Path("python/sdr8266/iqest_register_model.py"),
    Path("python/sdr8266/protocol.py"),
    Path("python/sdr8266/rxwire.py"),
    Path("python/sdr8266/txcontrol.py"),
    Path("python/sdr8266/rawburst_capture.py"),
    GATE_HOOK_PATH,
    Path("python/sdr8266/e4_board_c_v2_identity.py"),
    Path("tools/finalize_iqest_command_accept_timing.py"),
    Path("tools/restore_iqest_raw_candidate_v2.py"),
    Path("tools/qualify_iqest_reader_smoke_002.py"),
    Path("tools/flash_iqest_source_association_tx.py"),
    GATE_RECEIPT_TOOL_PATH,
    Path("evidence/build/tx-fixed-2412-0.1.19.json"),
    Path("dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin"),
    Path("evidence/build/tx-fixed-2412-0.1.18.json"),
    Path("dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin"),
    Path("evidence/build/rx-rawburst-460800-0.1.5.json"),
    Path("dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"),
    Path("specimens/tx/platformio.ini"),
    Path("specimens/tx/src/main.cpp"),
    Path("tests/test_iqest_source_association.py"),
    Path("tests/test_iqest_raw_replay.py"),
    Path("tests/test_rxwire.py"),
    Path("tests/test_protocol.py"),
    Path("tests/test_txcontrol.py"),
    Path("tests/test_rawburst_capture.py"),
    Path("tests/test_iqest_source_association_002_gate.py"),
    Path("tests/test_finalize_iqest_command_accept_timing.py"),
    Path("tests/test_restore_iqest_raw_candidate_v2.py"),
    Path("tests/test_iqest_source_association_orchestration.py"),
)
PARENT_PLAN_PATH = Path("research/iqest-source-association-001/plan.json")
PARENT_PLAN_SHA256 = "D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD"
PLAN_SHA256 = "8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA"
BASE_COMMIT = "6618d588e293380a944c63b802f091c2cbad3718"
BUILD_RECEIPT_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json"
)
BUILD_RECEIPT_SHA256 = "A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209"
BUILD_SOURCE_COMMIT = "ef84a74464d05ea9bed91eb7ca5c58a35484ef0f"
MAP_RECEIPT_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-7942c75-map.json"
)
MAP_RECEIPT_SHA256 = "0872B5BDB4A04B247D87D5EBE0FF60E07CDAC63EEA0C676252E5660E8C93EE45"
ORIGINAL_BUILD_RECEIPT_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json"
)
ORIGINAL_BUILD_RECEIPT_SHA256 = "A9CF56C63C0BF47DB9006D15FC8D4AF68D058F278804AECD0D9229498A2390C6"
ORIGINAL_BUILD_SOURCE_COMMIT = "241c1c5981e11c319f1b54b01a83e5ef27b48e56"
HOST_READER_SOURCE_PATH = Path("python/sdr8266/rxwire.py")
HOST_READER_SOURCE_PATH_POSIX = HOST_READER_SOURCE_PATH.as_posix()
HOST_READER_SOURCE_SHA256 = "66311D19C5D618176C3E5969AC646738AC74791ECC54FF19CE07A9FC75FA8D06"
HOST_READER_TEST_COMMIT = "08d5d4d7791ee9e41183231bf294f49d46fcc78a"
HOST_READER_TEST_SHA256 = "8B2FC2B3D951D7239BDBF48C30B16B6EEB96331FE2D4F321992190DAAA2B6797"
IMAGE_SHA256 = "F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55"
BUILD_SOURCE_PATHS = {
    "python/sdr8266/iqest_raw_replay.py",
    "python/sdr8266/iqest_register_model.py",
    "python/sdr8266/rxwire.py",
    "research/iqest-command-accept-timing-001/PLAN.json",
    "specimens/rx/platformio.ini",
    "specimens/rx/src/rawreg_main.cpp",
    "tools/capture_iqest_raw_registers.py",
    "tools/closeout_iqest_command_accept_timing.py",
    "tools/finalize_iqest_command_accept_timing.py",
    "tools/flash_iqest_raw_candidate.py",
    "tools/preflight_iqest_source_association.py",
    "tools/qualify_iqest_command_accept_timing.py",
    "tools/qualify_iqest_raw_register_build.py",
    "tools/qualify_iqest_raw_register_map.py",
    "tools/replay_iqest_raw_register_capture.py",
    "tools/restore_iqest_raw_candidate.py",
    "tools/restore_iqest_raw_candidate_v2.py",
}
BUILD_REFRESH_SOURCE_DELTAS = {HOST_READER_SOURCE_PATH_POSIX}
POSTBUILD_OPERATIONAL_SOURCE_PATHS = {
    "tools/flash_iqest_raw_candidate.py",
    "tools/preflight_iqest_source_association.py",
    "tools/restore_iqest_raw_candidate_v2.py",
}
POSTBUILD_OPERATIONAL_TEST_PATHS = {
    "tests/test_iqest_source_association_tools.py",
    "tests/test_flash_iqest_raw_candidate.py",
    "tests/test_restore_iqest_raw_candidate_v2.py",
    "tests/test_rawburst_capture.py",
    "tests/test_serialbench.py",
    "tests/test_txcontrol.py",
}
POSTBUILD_OPERATIONAL_DEPENDENCY_PATHS = {
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
}
POSTBUILD_OPERATIONAL_SOURCE_COMMIT = (
    "2d54015fc6ccc850e33901b13e6462931e4efece"
)
BUILD_ALLOWED_SOURCE_DELTAS = (
    BUILD_REFRESH_SOURCE_DELTAS | POSTBUILD_OPERATIONAL_SOURCE_PATHS
)
FIRMWARE_BUILD_INPUTS = {
    "specimens/rx/platformio.ini",
    "specimens/rx/src/rawreg_main.cpp",
}

TIMING_CONTRACT: dict[str, Any] = {
    "host_clock": "time.perf_counter_ns; monotonic host API/read observations only",
    "host_endpoints": {
        "tx_start_ack_ns": "complete TX START acknowledgement received",
        "gate_query_start_ns": "immediately before TX GATE? write",
        "gate_query_response_ns": "complete TX GATE? response received",
        "capture_write_start_ns": "immediately before RX RAWREG write",
        "capture_write_complete_ns": "after the serial write API returns",
        "rx_accept_line_complete_ns": "complete RX_ACCEPT_RAWREG line received",
        "rx_begin_first_byte_host_ns": "host first observes buffered bytes for RX_BEGIN_RAWREG",
        "rx_begin_line_complete_ns": "complete post-acquisition RX_BEGIN_RAWREG line received",
        "capture_return_ns": "capture command, framed data and terminator fully received",
        "natural_stop_response_ns": "observational post-capture TX status read only",
    },
    "host_limits_ns": {
        "gate_query_rtt_max": 100_000_000,
        "gate_response_to_capture_write_start_max": 100_000_000,
        "capture_write_start_to_accept_line_complete_max": 200_000_000,
        "capture_write_complete_to_begin_header_complete_max": 200_000_000,
        "tx_start_ack_to_capture_return_max": 2_000_000_000,
    },
    "receiver_ccount": {
        "counter_bits": 32,
        "nominal_cpu_mhz": 160,
        "accept_to_first_iq_cycles_min_exclusive": 0,
        "accept_to_first_iq_cycles_max_inclusive": 1_600_000,
        "valid_adjacent_iq_intervals": 63,
        "interval_cycles_min_exclusive": 0,
        "interval_cycles_max_exclusive": 2_147_483_648,
        "capture_span_cycles_max_inclusive": 16_000_000,
        "derived_seconds_are_cpu_local_application_timing": True,
    },
    "interpretation": {
        "accept_ack": "RX_ACCEPT_RAWREG is an early firmware command-accept receipt. Its host timestamp includes serial/API/read latency; it is not a wire timestamp, RF event, or shared source/receiver clock.",
        "begin_header": "RX_BEGIN_RAWREG follows finite acquisition and receiver shutdown. Its host receipt is a completion/transfer observation, not a substitute for the early accept endpoint or an RF aperture timestamp.",
        "ccount": "The accept and IQ CCOUNT values are receiver-local modulo-32 CPU-cycle measurements. They do not synchronize Board B to Board C or calibrate RF/sample timing.",
        "combined_claim": "Keep host source-command/capture-command schedule checks and receiver-local CCOUNT checks as independent gates; do not add their converted durations to claim a shared clock.",
    },
    "r5_endpoint_comparison": {
        "original_r5_endpoint": "CAPTURE write completion to complete RX_BEGIN_RAWREG receipt after acquisition",
        "original_r5_limit_ns": 200_000_000,
        "original_r5_gate_status_in_002": "RETAINED AS A BINDING GATE WITH THE SAME ENDPOINT AND LIMIT",
        "additional_002_endpoint": "CAPTURE write start to complete RX_ACCEPT_RAWREG line receipt before acquisition",
        "additional_002_limit_ns": 200_000_000,
        "equivalence_claim_for_accept_endpoint": False,
    },
    "source_basis": [
        {
            "path": "specimens/rx/src/rawreg_main.cpp",
            "source_sequence": "RX RAWREG handler obtains ESP.getCycleCount(), prints RX_ACCEPT_RAWREG, calls Serial.flush(), then invokes capture().",
            "consequence": "The ACK is a command-accept event before acquisition; it cannot stand in for the R5 post-acquisition RX_BEGIN endpoint.",
        },
        {
            "path": "specimens/rx/src/rawreg_main.cpp",
            "source_sequence": "Raw-register capture emits RX_BEGIN_RAWREG after finite acquisition and radio shutdown, before framed payload transfer.",
            "consequence": "RX_BEGIN remains a distinct post-acquisition completion event and is separately bounded/reported in .002.",
        },
    ],
    "r5_capture_return_comparison": {
        "original_r5_endpoint": "TX START acknowledgement to complete capture return",
        "original_r5_limit_ns": 2_000_000_000,
        "new_002_limit_ns": 2_000_000_000,
        "original_r5_gate_status_in_002": "RETAINED AS A BINDING GATE WITH THE SAME ENDPOINT AND LIMIT",
        "source_off_qualification_result": "PASS; 12/12 captures plus restoration; no controlled TX commanded",
        "source_off_qualification_session_path": "evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/session.json",
        "source_off_qualification_session_sha256": "285EA572DA0007D8C939AC730FC979661C8699C1E2864238CC4B4C47CFAA4D27",
        "source_off_qualification_finalization_path": "evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/finalization.json",
        "source_off_qualification_finalization_sha256": "A02E18893060B9D9FE4220168A41A291C4F605DF31FB177F0C0C03C7989E23B2",
        "source_off_write_to_accept_line_min_ns": 169_497_100,
        "source_off_write_to_accept_line_median_ns": 169_832_200,
        "source_off_write_to_accept_line_max_ns": 170_545_800,
        "source_off_first_session_path": "evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/session.json",
        "source_off_first_session_sha256": "73D3203CDB94788124D10E50D4663751CFC22F36966D8140E610D32E23C40A68",
        "source_off_first_session_result": "INCONCLUSIVE; row 1 lacked a complete RX_ACCEPT_RAWREG line; post-hoc replay does not upgrade the session",
        "diagnostic_capture_path": "evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/capture-01.capture.json",
        "diagnostic_capture_sha256": "E61381D8AF54AF4FE6A5FF423DE96317BEEFA8E4EB18FC3F1C0C742B20D4A0A9",
        "observed_accept_line_complete_to_header_complete_ns": 3_196_989_100,
        "observed_accept_line_complete_to_header_first_byte_ns": 10_043_900,
        "observed_receiver_ccount_span_ns": 54_605_525,
        "payload_bytes": 12_864,
        "uart_minimum_baud": 115_200,
        "uart_8n1_bits_per_byte": 10,
        "payload_wire_floor_ns": 1_116_666_667,
        "interpretation": "The 3.197 s host line-completion observation is consistent with per-byte read(1) overhead; first RX_BEGIN byte was observed 10.044 ms after complete RX_ACCEPT line and receiver CCOUNT span was 54.606 ms. Keep R5's 2 s return gate and use the qualified host buffered read path; do not infer a 3.197 s acquisition.",
    },
    "host_line_reader": {
        "path": "python/sdr8266/rxwire.py",
        "implementation_requirement": "Use the reusable bounded buffered line reader from the qualified follow-on source. Timestamp host observation of the first buffered byte and completion of the newline-containing read; preserve bytes read beyond newline for subsequent framed payload reads; avoid a serial.read(1) call for each line byte.",
        "timing_basis": "Host buffer-observation timestamps, not UART wire times.",
    },
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


@lru_cache(maxsize=512)
def _git_text_attribute(repo_root: str, relative_name: str) -> str:
    relative = Path(relative_name)
    attribute = _git_text(
        Path(repo_root), "check-attr", "--cached", "text", "--", relative_name,
    )
    prefix = f"{relative.as_posix()}: text: "
    if not attribute.startswith(prefix):
        raise ValueError(f"could not determine Git text attribute for {relative_name}")
    return attribute[len(prefix):]


def _workspace_input_bytes(repo: Path, relative: Path) -> bytes:
    """Read a checkout input with Git's text/binary EOL policy applied."""
    raw = (repo / relative).read_bytes()
    text_mode = _git_text_attribute(str(repo.resolve()), relative.as_posix())
    if text_mode not in {"unset", "unspecified"}:
        raw = raw.replace(b"\r\n", b"\n")
    return raw


def _workspace_input_sha256(repo: Path, relative: Path) -> str:
    """Hash a checkout input using its Git text/binary attribute for EOL stability."""
    return _sha256(_workspace_input_bytes(repo, relative))


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _git(repo: Path, *args: str) -> bytes:
    import subprocess

    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def _git_text(repo: Path, *args: str) -> str:
    return _git(repo, *args).decode("utf-8").strip()


def _is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    import subprocess

    result = subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant],
                            cwd=repo, capture_output=True, check=False)
    if result.returncode not in (0, 1):
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.returncode == 0


def _git_blob(repo: Path, revision: str, path: str) -> bytes:
    if not path or path.startswith("/") or ".." in Path(path).parts:
        raise ValueError(f"unsafe Git source path: {path!r}")
    return _git(repo, "show", f"{revision}:{path}")


def _validate_source_hash_refresh_delta(original: dict[str, Any],
                                        refreshed: dict[str, Any]) -> list[str]:
    old_hashes = original.get("source_sha256")
    new_hashes = refreshed.get("source_sha256")
    if (not isinstance(old_hashes, dict) or not isinstance(new_hashes, dict)
            or set(old_hashes) != BUILD_SOURCE_PATHS
            or set(new_hashes) != BUILD_SOURCE_PATHS):
        raise ValueError("original/refreshed build source inventory differs from the pinned set")
    changed = sorted(path for path in BUILD_SOURCE_PATHS
                     if old_hashes[path] != new_hashes[path])
    if changed != sorted(BUILD_REFRESH_SOURCE_DELTAS):
        raise ValueError(
            "reader-enabled build refresh must change only the declared host-reader source hash"
        )
    old_image = original.get("image")
    new_image = refreshed.get("image")
    if (not isinstance(old_image, dict) or not isinstance(new_image, dict)
            or old_image.get("sha256", "").upper() != IMAGE_SHA256
            or new_image.get("sha256", "").upper() != IMAGE_SHA256
            or old_image.get("bytes") != 294304
            or new_image.get("bytes") != 294304):
        raise ValueError("reader-enabled build refresh changed the pinned image identity")
    return changed


def _validate_build_receipt(repo: Path, receipt: dict[str, Any], head: str) -> dict[str, Any]:
    if (receipt.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or receipt.get("firmware_version") != "0.2.2-rawreg"
            or receipt.get("environment") != "rxrawreg160accept"
            or receipt.get("cpu_mhz") != 160
            or receipt.get("serial_baud") != 115200
            or receipt.get("result") != "PASS"
            or receipt.get("source_hash_method") != "SHA-256 of committed Git blob bytes at source_commit_at_build"
            or receipt.get("target_execution") != "NOT_RUN"):
        raise ValueError(".2.2 candidate build receipt profile/result is incomplete or unexpected")
    source_commit = receipt.get("source_commit_at_build")
    if source_commit != BUILD_SOURCE_COMMIT:
        raise ValueError(".2.2 build source commit differs from the pinned receipt")
    if not (_is_ancestor(repo, ORIGINAL_BUILD_SOURCE_COMMIT, BASE_COMMIT)
            and _is_ancestor(repo, BASE_COMMIT, source_commit)):
        raise ValueError(
            ".2.2 refreshed build must follow the implementation base and its exact source commit must exist"
        )
    image = receipt.get("image")
    if (not isinstance(image, dict) or image.get("sha256", "").upper() != IMAGE_SHA256
            or image.get("bytes") != 294304
            or image.get("path") != "specimens/rx/.pio/build/rxrawreg160accept/firmware.bin"):
        raise ValueError(".2.2 build receipt does not bind the expected 294304-byte candidate image")

    source_hashes = receipt.get("source_sha256")
    if not isinstance(source_hashes, dict) or set(source_hashes) != BUILD_SOURCE_PATHS:
        raise ValueError(".2.2 build receipt Git-blob source inventory is incomplete or unexpected")
    for path, expected in source_hashes.items():
        if not isinstance(path, str) or not isinstance(expected, str):
            raise ValueError(".2.2 build receipt has malformed source inventory entries")
        if _sha256(_git_blob(repo, source_commit, path)) != expected.upper():
            raise ValueError(f".2.2 build receipt source hash does not match its build commit: {path}")

    original_raw = (repo / ORIGINAL_BUILD_RECEIPT_PATH).read_bytes()
    if _sha256(original_raw) != ORIGINAL_BUILD_RECEIPT_SHA256:
        raise ValueError("immutable original .2.2 source-bound build receipt hash differs")
    original = json.loads(original_raw)
    if original.get("source_commit_at_build") != ORIGINAL_BUILD_SOURCE_COMMIT:
        raise ValueError("original .2.2 receipt does not identify the pinned 241c build commit")
    changed_source_paths = _validate_source_hash_refresh_delta(original, receipt)
    for path, expected in original["source_sha256"].items():
        if _sha256(_git_blob(repo, ORIGINAL_BUILD_SOURCE_COMMIT, path)) != expected.upper():
            raise ValueError(f"original .2.2 receipt source hash does not match its build commit: {path}")

    if not FIRMWARE_BUILD_INPUTS.issubset(source_hashes):
        raise ValueError(".2.2 build receipt omits a firmware source/configuration input")
    if not BUILD_REFRESH_SOURCE_DELTAS.issubset(source_hashes):
        raise ValueError(".2.2 build receipt omits the declared host-reader input")
    for path in source_hashes:
        build_bytes = _git_blob(repo, source_commit, path)
        head_bytes = _git_blob(repo, head, path)
        if build_bytes != head_bytes and path not in BUILD_ALLOWED_SOURCE_DELTAS:
            raise ValueError(
                f".2.2 refreshed source differs between build and checkout: {path}"
            )
    for path in FIRMWARE_BUILD_INPUTS:
        original_bytes = _git_blob(repo, ORIGINAL_BUILD_SOURCE_COMMIT, path)
        old_base_bytes = _git_blob(repo, BASE_COMMIT, path)
        build_bytes = _git_blob(repo, source_commit, path)
        head_bytes = _git_blob(repo, head, path)
        if not (original_bytes == old_base_bytes == build_bytes == head_bytes):
            raise ValueError(
                f".2.2 firmware source differs across original build/base/refresh/current checkout: {path}"
            )

    map_ref = receipt.get("memory_map_receipt")
    if (not isinstance(map_ref, dict) or map_ref.get("path") != MAP_RECEIPT_PATH.as_posix()
            or map_ref.get("sha256", "").upper() != MAP_RECEIPT_SHA256
            or map_ref.get("result") != "PASS"):
        raise ValueError(".2.2 build receipt does not bind its passing memory-map receipt")
    map_bytes = _git_blob(repo, source_commit, MAP_RECEIPT_PATH.as_posix())
    map_receipt = json.loads(map_bytes)
    elf = receipt.get("elf")
    if (_sha256(map_bytes) != MAP_RECEIPT_SHA256
            or map_receipt.get("result") != "PASS"
            or not isinstance(elf, dict)
            or map_receipt.get("elf_sha256", "").upper() != elf.get("sha256", "").upper()
            or map_receipt.get("raw_register_buffer_bytes") != 12288
            or map_receipt.get("raw_register_record_bytes") != 12):
        raise ValueError(".2.2 linked-memory map receipt does not match the build ELF and buffer")
    return {
        "receipt_path": BUILD_RECEIPT_PATH.as_posix(),
        "receipt_sha256": BUILD_RECEIPT_SHA256,
        "source_commit_at_build": source_commit,
        "source_tree_at_build": _git_text(repo, "rev-parse", f"{source_commit}^{{tree}}"),
        "image_sha256": IMAGE_SHA256,
        "image_bytes": 294304,
        "memory_map_receipt_path": MAP_RECEIPT_PATH.as_posix(),
        "memory_map_receipt_sha256": MAP_RECEIPT_SHA256,
        "refreshed_source_hash_delta": changed_source_paths,
        "previous_receipt_path": ORIGINAL_BUILD_RECEIPT_PATH.as_posix(),
        "previous_receipt_sha256": ORIGINAL_BUILD_RECEIPT_SHA256,
        "previous_source_commit_at_build": ORIGINAL_BUILD_SOURCE_COMMIT,
        "source_commit_is_execution_head_ancestor": _is_ancestor(repo, source_commit, head),
        "target_execution": "NOT_RUN",
    }


def validate_candidate_build(repo: Path = ROOT, receipt: dict[str, Any] | None = None) -> dict[str, Any]:
    path = repo / BUILD_RECEIPT_PATH
    raw = path.read_bytes()
    if _sha256(raw) != BUILD_RECEIPT_SHA256:
        raise ValueError("pinned .2.2 source-bound build receipt hash differs")
    actual = json.loads(raw) if receipt is None else receipt
    head = _git_text(repo, "rev-parse", "HEAD")
    return _validate_build_receipt(repo, actual, head)


def validate_postbuild_operational_sources(repo: Path, source_commit: str) -> None:
    """Require pinned post-build identity/flash/restore sources to match Git."""
    head = _git_text(repo, "rev-parse", "HEAD")
    if not _is_ancestor(repo, source_commit, head):
        raise ValueError("post-build operational source commit is not in the current history")
    paths = (POSTBUILD_OPERATIONAL_SOURCE_PATHS
             | POSTBUILD_OPERATIONAL_DEPENDENCY_PATHS
             | POSTBUILD_OPERATIONAL_TEST_PATHS)
    for path in sorted(paths):
        working = repo / path
        if not working.is_file():
            raise ValueError(f"post-build operational source is missing: {path}")
        working_oid = _git_text(repo, "hash-object", f"--path={path}", path)
        committed_oid = _git_text(repo, "rev-parse", f"{source_commit}:{path}")
        if working_oid != committed_oid:
            raise ValueError(
                f"post-build operational source is dirty against {source_commit}: {path}"
            )


def validate_timing_source(repo: Path = ROOT) -> str:
    source_path = repo / "specimens/rx/src/rawreg_main.cpp"
    source_bytes = source_path.read_bytes()
    head = _git_text(repo, "rev-parse", "HEAD")
    if source_bytes != _git_blob(repo, head, "specimens/rx/src/rawreg_main.cpp"):
        raise ValueError("timing source is dirty relative to the committed checkout")
    source = source_bytes.decode("utf-8")
    accept_count = "const uint32_t commandAcceptCcount = ESP.getCycleCount();"
    accept_line = 'Serial.printf("RX_ACCEPT_RAWREG ccount=%lu\\n",'
    accept_flush = "Serial.flush();"
    capture_call = "capture(static_cast<uint8_t>(channel)"
    accept_at = source.find(accept_count)
    ack_at = source.find(accept_line)
    flush_at = source.find(accept_flush, ack_at)
    capture_at = source.find(capture_call, flush_at)
    if min(accept_at, ack_at, flush_at, capture_at) < 0 or not accept_at < ack_at < flush_at < capture_at:
        raise ValueError("firmware no longer emits and flushes RX_ACCEPT before invoking capture")

    acquire_at = source.find("bool acquire(")
    capture_def_at = source.find("void capture(")
    acquire_call_at = source.find("if (!acquire(", capture_def_at)
    energy_complete_at = source.find("energyMean = static_cast<uint32_t>(energySum / energyCount);", acquire_at)
    radio_off_at = source.rfind("const bool off = radioOff();", acquire_at, capture_def_at)
    return_off_at = source.find("return off;", radio_off_at)
    begin_line_at = source.find('Serial.printf("RX_BEGIN_RAWREG frames=%u', capture_def_at)
    if (min(acquire_at, energy_complete_at, capture_def_at, acquire_call_at, radio_off_at,
            return_off_at, begin_line_at) < 0
            or not acquire_at < energy_complete_at < radio_off_at < return_off_at
            < capture_def_at < acquire_call_at < begin_line_at):
        raise ValueError("firmware no longer performs and shuts down acquisition before RX_BEGIN")
    return _sha256(source_bytes)


def validate_host_line_reader(repo: Path = ROOT) -> str:
    source_bytes = _git_blob(repo, BUILD_SOURCE_COMMIT, HOST_READER_SOURCE_PATH_POSIX)
    source = source_bytes.decode("utf-8")
    required = (
        "class _BufferedSerialReader",
        "def readline_with_host_timestamps(",
        "in_waiting",
    )
    if any(marker not in source for marker in required):
        raise ValueError("pinned buffered serial line reader is missing from its source commit")
    if not _is_ancestor(repo, BUILD_SOURCE_COMMIT, HOST_READER_TEST_COMMIT):
        raise ValueError("focused reader-interruption test commit must descend from its source implementation")
    if (_git_blob(repo, HOST_READER_TEST_COMMIT, HOST_READER_SOURCE_PATH_POSIX)
            != source_bytes):
        raise ValueError("focused reader-interruption tests were not committed against the pinned reader source")
    test_bytes = _git_blob(repo, HOST_READER_TEST_COMMIT, HOST_READER_TEST_PATH.as_posix())
    test_source = test_bytes.decode("utf-8")
    if any(token not in test_source for token in
           ("_BufferedSerialReader", "KeyboardInterrupt", ".partial.s26wire")):
        raise ValueError("pinned rxwire unit tests omit buffered-reader interruption/artifact coverage")
    if (_sha256(source_bytes) != HOST_READER_SOURCE_SHA256
            or _sha256(test_bytes) != HOST_READER_TEST_SHA256):
        raise ValueError("pinned buffered-reader source or test hash differs from the final source commit")
    return _sha256(source_bytes)


def host_execution_source_status(repo: Path = ROOT) -> dict[str, Any]:
    """Report whether the exact pinned reader and tests are in the current HEAD."""
    head = _git_text(repo, "rev-parse", "HEAD")
    source_hash = _sha256(_git_blob(repo, head, HOST_READER_SOURCE_PATH_POSIX))
    test_hash = _sha256(_git_blob(repo, head, HOST_READER_TEST_PATH.as_posix()))
    source_commit_is_ancestor = _is_ancestor(repo, BUILD_SOURCE_COMMIT, head)
    test_commit_is_ancestor = _is_ancestor(repo, HOST_READER_TEST_COMMIT, head)
    integrated = (source_commit_is_ancestor
                  and test_commit_is_ancestor
                  and source_hash == HOST_READER_SOURCE_SHA256
                  and test_hash == HOST_READER_TEST_SHA256)
    return {
        "status": "INTEGRATED" if integrated else "NOT-INTEGRATED",
        "execution_head": head,
        "required_source_commit": BUILD_SOURCE_COMMIT,
        "source_commit_is_ancestor": source_commit_is_ancestor,
        "source_path": HOST_READER_SOURCE_PATH_POSIX,
        "source_sha256_at_head": source_hash,
        "required_source_sha256": HOST_READER_SOURCE_SHA256,
        "test_path": HOST_READER_TEST_PATH.as_posix(),
        "required_test_commit": HOST_READER_TEST_COMMIT,
        "test_commit_is_ancestor": test_commit_is_ancestor,
        "test_sha256_at_head": test_hash,
        "required_test_sha256": HOST_READER_TEST_SHA256,
    }


def frozen_host_execution_source_status(repo: Path = ROOT) -> dict[str, Any]:
    """Return stable source integration facts, excluding the movable HEAD label."""
    status = host_execution_source_status(repo)
    status.pop("execution_head")
    return status


def validate_reader_smoke_artifacts(repo: Path = ROOT) -> dict[str, Any]:
    plan_path = repo / READER_SMOKE_PLAN_PATH
    method_path = repo / READER_SMOKE_METHOD_PATH
    runner_path = repo / READER_SMOKE_RUNNER_PATH
    finalizer_path = repo / READER_SMOKE_FINALIZER_PATH
    tests_path = repo / READER_SMOKE_TEST_PATH
    baseline_wrapper_path = repo / READER_SMOKE_BASELINE_WRAPPER_PATH
    baseline_source_path = repo / READER_SMOKE_BASELINE_SOURCE_PATH
    baseline_test_path = repo / READER_SMOKE_BASELINE_TEST_PATH
    baseline_helper_source_paths = [repo / path for path in READER_SMOKE_BASELINE_HELPER_SOURCE_PATHS]
    baseline_helper_test_paths = [repo / path for path in READER_SMOKE_BASELINE_HELPER_TEST_PATHS]
    for path in (plan_path, method_path, runner_path, finalizer_path, tests_path,
                 baseline_wrapper_path, baseline_source_path, baseline_test_path,
                 *baseline_helper_source_paths, *baseline_helper_test_paths):
        if not path.is_file():
            raise ValueError(f"buffered-reader smoke artifact is missing: {path.relative_to(repo)}")
    plan = json.loads(plan_path.read_bytes())
    if (plan.get("schema") != "sdr8266-iqest-buffered-reader-smoke-plan-v1"
            or plan.get("experiment") != "IQEST-SOURCE-ASSOCIATION-002-READER-SMOKE-001"
            or plan.get("status") != "FROZEN-NOT-READY"
            or plan.get("capture", {}).get("count") != 1
            or plan.get("candidate", {}).get("build_receipt_path") != BUILD_RECEIPT_PATH.as_posix()
            or plan.get("candidate", {}).get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or plan.get("candidate", {}).get("source_commit_at_build") != BUILD_SOURCE_COMMIT
            or plan.get("candidate", {}).get("host_reader_source_sha256") != HOST_READER_SOURCE_SHA256
            or plan.get("candidate", {}).get("host_reader_test_source_commit") != HOST_READER_TEST_COMMIT
            or plan.get("candidate", {}).get("host_reader_test_sha256") != HOST_READER_TEST_SHA256
            or plan.get("candidate", {}).get("host_execution_source_status_at_plan_freeze")
            not in {"INTEGRATED", "NOT-INTEGRATED"}
            or plan.get("candidate", {}).get("image_sha256") != IMAGE_SHA256
            or plan.get("host_timing_gates", {}).get("rx_accept_endpoint", {}).get("limit_ns") != 200_000_000
            or plan.get("host_timing_gates", {}).get("r5_rx_begin_endpoint", {}).get("limit_ns") != 200_000_000
            or plan.get("host_timing_gates", {}).get("active_source_transfer_gate", {}).get("limit_ns") != 2_000_000_000
            or plan.get("host_timing_gates", {}).get("active_source_transfer_gate", {}).get("result_for_this_source_off_smoke")
            != "NOT-TESTED; no TX START is issued"
            or plan.get("execution_readiness", {}).get("status") != "NOT-READY"):
        raise ValueError("buffered-reader smoke plan changed its exact image, one-shot profile, gates, or readiness")
    method = method_path.read_text(encoding="utf-8")
    required_method_claims = (
        "exact `TG 0 0 0 0`", "read-only `TX GATE?` query", "Board C rawburst 0.1.5/off",
        "positive Board C ROM", "COM16, COM27", "ef84a744",
        "INTEGRATED", ".partial.s26wire",
        "NOT-TESTED", "five minutes",
    )
    if any(text not in method for text in required_method_claims):
        raise ValueError("buffered-reader smoke method omits a frozen source-off, exclusion, or restoration condition")
    tests = tests_path.read_text(encoding="utf-8")
    if any(token not in tests for token in ("COM16", "COM27", "COM28", "0.1.19", "KeyboardInterrupt")):
        raise ValueError("buffered-reader smoke tests omit required exclusion/profile/failure-path coverage")
    baseline_source = baseline_source_path.read_text(encoding="utf-8")
    baseline_tests = baseline_test_path.read_text(encoding="utf-8")
    if ("def _read_tx_gate(" not in baseline_source
            or 'ser.write(b"TX GATE?' not in baseline_source
            or "tx_gate_off_not_verified" not in baseline_tests):
        raise ValueError("preflash identity source or tests omit the bounded Board B gate-off query")
    helper_source_text = [path.read_text(encoding="utf-8") for path in baseline_helper_source_paths]
    if ("def _parse_info(" not in helper_source_text[0]
            or "def _validate_rawburst_info(" not in helper_source_text[0]
            or "def _safe_shutdown(" not in helper_source_text[1]
            or "def _holdout_tx_is_off(" not in helper_source_text[1]):
        raise ValueError("preflash identity helper sources omit their pinned parsing or TX-off predicates")
    return {
        "method": {"path": READER_SMOKE_METHOD_PATH.as_posix(),
                   "sha256": _workspace_input_sha256(repo, READER_SMOKE_METHOD_PATH)},
        "plan": {"path": READER_SMOKE_PLAN_PATH.as_posix(),
                 "sha256": _workspace_input_sha256(repo, READER_SMOKE_PLAN_PATH)},
        "runner": {"path": READER_SMOKE_RUNNER_PATH.as_posix(),
                   "sha256": _workspace_input_sha256(repo, READER_SMOKE_RUNNER_PATH)},
        "finalizer": {"path": READER_SMOKE_FINALIZER_PATH.as_posix(),
                      "sha256": _workspace_input_sha256(repo, READER_SMOKE_FINALIZER_PATH)},
        "tests": {"path": READER_SMOKE_TEST_PATH.as_posix(),
                  "sha256": _workspace_input_sha256(repo, READER_SMOKE_TEST_PATH)},
        "preflash_baseline_identity": {
            "wrapper": {
                "path": READER_SMOKE_BASELINE_WRAPPER_PATH.as_posix(),
                "sha256": _workspace_input_sha256(repo, READER_SMOKE_BASELINE_WRAPPER_PATH),
            },
            "implementation": {
                "path": READER_SMOKE_BASELINE_SOURCE_PATH.as_posix(),
                "sha256": _workspace_input_sha256(repo, READER_SMOKE_BASELINE_SOURCE_PATH),
            },
            "tests": {
                "path": READER_SMOKE_BASELINE_TEST_PATH.as_posix(),
                "sha256": _workspace_input_sha256(repo, READER_SMOKE_BASELINE_TEST_PATH),
            },
            "helper_sources": [
                {"path": relative.as_posix(),
                 "sha256": _workspace_input_sha256(repo, relative)}
                for relative, path in zip(
                    READER_SMOKE_BASELINE_HELPER_SOURCE_PATHS, baseline_helper_source_paths, strict=True
                )
            ],
            "helper_tests": [
                {"path": relative.as_posix(),
                 "sha256": _workspace_input_sha256(repo, relative)}
                for relative, path in zip(
                    READER_SMOKE_BASELINE_HELPER_TEST_PATHS, baseline_helper_test_paths, strict=True
                )
            ],
        },
        "physical_result": "NOT-RUN",
        "active_tx_start_to_capture_return": "NOT-TESTED; no TX START is issued",
    }


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def build_follow_on_plan(parent: dict[str, Any], repo: Path = ROOT) -> dict[str, Any]:
    """Create the only permitted adaptation of the exact R5 plan."""
    child = copy.deepcopy(parent)
    child["experiment"] = "IQEST-SOURCE-ASSOCIATION-002"
    child["schema"] = "sdr8266-iqest-source-association-plan-v2"
    child["plan_revision"] = 1
    for key in ("supersedes_preexecution_plan_sha256", "supersedes_revision_2_sha256",
                "supersedes_revision_4_sha256"):
        child.pop(key, None)
    child["r5_parent"] = {
        "experiment": "IQEST-SOURCE-ASSOCIATION-001",
        "plan_path": PARENT_PLAN_PATH.as_posix(),
        "plan_sha256": PARENT_PLAN_SHA256,
        "result": "INCONCLUSIVE; 5/72 captures completed; scientific score NOT-RUN",
        "supersedes_r5": False,
        "implementation_base_commit": BASE_COMMIT,
    }
    child["receiver_profile"]["candidate_firmware_version"] = "0.2.2-rawreg"
    child["receiver_profile"]["candidate_image_sha256"] = IMAGE_SHA256
    child["roles"]["Board C"] = (
        "right receiver; rxrawreg160accept 0.2.2-rawreg, 160 MHz, 115200 baud"
    )
    child["scope"] = (
        parent["scope"] + " This is a separately named follow-on; it does not "
        "replace or reinterpret R5's 5/72 INCONCLUSIVE result."
    )
    child["capture_protocol"]["active_capture_window"] = (
        "Record host time.perf_counter_ns endpoints for TX GATE? response, RX RAWREG "
        "write start/completion, complete RX_ACCEPT_RAWREG line receipt, first-byte host "
        "observation and complete RX_BEGIN_RAWREG header receipt, and capture return. "
        "Retain the exact R5 gate: RX-write-complete to complete post-acquisition "
        "RX_BEGIN_RAWREG line receipt <=200 ms. Add the independent write-start-to-complete-"
        "RX_ACCEPT_RAWREG receipt <=200 ms. RX_ACCEPT is a pre-acquisition command-accept "
        "event and never substitutes for the RX_BEGIN completion gate. Independently "
        "match the accept CCOUNT in RX_ACCEPT to the RX_BEGIN field; recompute modulo-32 "
        "accept-to-first-IQ cycles and all 63 saved-wire IQ CCOUNT intervals. Require "
        "accept-to-first-IQ <=10 ms and local CPU-derived span <=100 ms at reported "
        "160 MHz. These are separate host and receiver-local checks, not a shared RF clock."
    )
    child["capture_protocol"]["coverage_gate"] = (
        "For active rows, record monotonic host endpoints at TX START acknowledgement, "
        "GATE? query start/response, RX RAWREG write start/completion, RX_ACCEPT receipt, "
        "RX_BEGIN first-byte observation and complete-line receipt, capture return and "
        "natural-stop status read. Recompute query RTT <=100 ms, gate-response-to-write-start "
        "<=100 ms, write-start-to-accept receipt <=200 ms, the unchanged R5 write-complete-"
        "to-RX_BEGIN-complete limit <=200 ms, and START-ack-to-capture-return <=2 s. "
        "Preserve the existing >=600 ms conservative TX-frame remainder after "
        "the stale-symbol, query-RTT and 500 us update allowances. RX_BEGIN/capture-return "
        "are completion/transfer observations, not RF timing. Natural-stop read is "
        "observational only and is never compared with capture timing."
    )
    child["gates"]["acquisition_integrity"] = (
        "All 72 captures must pass firmware identity, receiver preparation, complete "
        "frame/count/CRC/sequence, raw-register transform replay, wire hash and shutdown "
        "checks; each must pass independent saved-wire replay bound to the final capture "
        "receipt. For the pinned 0.2.2 timing profile, independently parse the complete "
        "RX_ACCEPT_RAWREG line and RX_BEGIN_RAWREG header, require their accept CCOUNT "
        "values to match, and recompute the modulo-32 accept-to-first-IQ difference and "
        "all 63 adjacent IQ intervals from the hashed raw wire. Reject incomplete, "
        "inconsistent, zero or ambiguous/backward intervals; require the reported values, "
        "endpoints and 160 MHz CPU setting to match the capture and source-control receipts."
    )
    child["gates"]["source_state"] = (
        "All off/sham rows must prove Board B TX 0.1.19 safe-off and inactive/gate-off "
        "before and after. Active rows must prove exact arm/start/profile-0 active gate "
        "telemetry, >=600 ms conservative whole-frame remaining after one-symbol, full "
        "gate-query RTT and 500 us update allowances, <=100 ms gate-query RTT, <=100 ms "
        "gate-response-to-RX-write-start, <=200 ms RX-write-start-to-complete "
        "RX_ACCEPT_RAWREG receipt, unchanged R5 <=200 ms RX-write-complete-to-complete "
        "RX_BEGIN_RAWREG header, <=10 ms receiver-local accept-to-first-IQ CCOUNT delta, "
        "<=100 ms receiver-local saved-wire CCOUNT span, capture return <=2 s after TX "
        "START acknowledgement, complete 40-symbol natural stop, shutdown predicates, "
        "final safe-off INFO and inactive/gate-off telemetry. Host timing and receiver "
        "CCOUNT are separate clocks; no shared RF timing claim follows. Natural-stop read "
        "time is not timing evidence. No ESTOP-recovered active row qualifies."
    )
    child["timing_contract"] = copy.deepcopy(TIMING_CONTRACT)
    child["candidate_build"] = {
        "receipt_path": BUILD_RECEIPT_PATH.as_posix(),
        "receipt_sha256": BUILD_RECEIPT_SHA256,
        "source_commit_at_build": BUILD_SOURCE_COMMIT,
        "host_reader_source_sha256": HOST_READER_SOURCE_SHA256,
        "host_reader_test_source_commit": HOST_READER_TEST_COMMIT,
        "host_reader_test_sha256": HOST_READER_TEST_SHA256,
        "host_execution_source_status_at_plan_generation": host_execution_source_status(repo)["status"],
        "image_sha256": IMAGE_SHA256,
        "image_bytes": 294304,
        "memory_map_receipt_path": MAP_RECEIPT_PATH.as_posix(),
        "memory_map_receipt_sha256": MAP_RECEIPT_SHA256,
        "target_execution": "NOT_RUN",
        "source_inputs_must_match_implementation_base": [
            "specimens/rx/platformio.ini",
            "specimens/rx/src/rawreg_main.cpp",
        ],
    }
    child["execution_readiness"] = {
        "status": "NOT-READY",
        "reasons": [
            "The R5 executor/source-freeze is pinned to receiver 0.2.1 and cannot execute this 0.2.2 plan.",
            "The pinned 0.2.2 image has a source-bound build receipt with target_execution=NOT_RUN; a full R5-compatible active-source 0.2.2 executor/finalizer is still required before the 72-row protocol.",
            "The 2026-12-05 02:58Z source-off command-accept qualification passed 12/12 and restored the boards, but used the per-byte reader; run the integrated one-capture source-off qualification with the buffered reader.",
            "The final buffered reader and its interruption tests are source-pinned and integrated into this execution HEAD; exact-head hosted CI, refreshed candidate flash/readback, and the source-off physical smoke remain required.",
            "The dedicated one-capture buffered-reader runner/finalizer now defines that small qualification, but its exact-head tests/CI and physical capture/restoration remain NOT-RUN.",
            "Freeze and verify the executor, finalizer, exact firmware/source/image identities, and all capture/replay receipts against the exact execution head.",
            "The full START-ack-to-capture-return <=2 s gate requires a later active protocol row; source-off qualification does not exercise it.",
            "The focused local tests and required CI workflows must pass on that exact execution head before target access.",
            "This protocol freeze alone does not authorize, prepare, or perform a physical session.",
        ],
    }
    return child


def validate_plan(parent: dict[str, Any], child: dict[str, Any],
                  parent_bytes: bytes | None = None, repo: Path = ROOT) -> None:
    parent_sha = _sha256(parent_bytes if parent_bytes is not None else _json_bytes(parent))
    if parent_sha != PARENT_PLAN_SHA256:
        raise ValueError("R5 parent plan content is not the exact frozen revision 5 input")
    snapshot = child.get("candidate_build", {}).get(
        "host_execution_source_status_at_plan_generation"
    )
    if snapshot not in {"INTEGRATED", "NOT-INTEGRATED"}:
        raise ValueError(".002 plan has an invalid frozen host-execution status snapshot")
    expected = build_follow_on_plan(parent, repo)
    # This records the source state when the frozen plan was written. Keep it
    # independent from live status, which is reported in the current freeze.
    expected["candidate_build"]["host_execution_source_status_at_plan_generation"] = snapshot
    if child != expected:
        raise ValueError(".002 plan differs from the exact R5-preserving adaptation")
    if child["schedule"] != parent["schedule"] or sum(
        len(block["captures"]) for block in child["schedule"]
    ) != 72:
        raise ValueError("follow-on schedule must remain byte-equivalent to R5's 72 rows")
    if child["metric"] != parent["metric"]:
        raise ValueError("source-association metric/threshold must remain unchanged")
    if child["source_profile"] != parent["source_profile"]:
        raise ValueError("source firmware/profile must remain unchanged")
    if child["gates"]["scientific"] != parent["gates"]["scientific"]:
        raise ValueError("scientific completion gate must remain unchanged")


def make_freeze(repo: Path = ROOT) -> dict[str, Any]:
    parent_bytes = _workspace_input_bytes(repo, PARENT_PLAN_PATH)
    parent = json.loads(parent_bytes)
    child = read_json(repo / PLAN_PATH)
    validate_plan(parent, child, parent_bytes, repo)
    build = validate_candidate_build(repo)
    timing_source_sha256 = validate_timing_source(repo)
    buffered_reader_sha256 = validate_host_line_reader(repo)
    reader_smoke = validate_reader_smoke_artifacts(repo)
    plan_bytes = _workspace_input_bytes(repo, PLAN_PATH)
    method_bytes = _workspace_input_bytes(repo, METHOD_PATH)
    finalizer_files = {
        "finalizer": {"path": FINALIZER_PATH.as_posix(),
                      "sha256": _workspace_input_sha256(repo, FINALIZER_PATH)},
        "wrapper": {"path": FINALIZER_WRAPPER_PATH.as_posix(),
                    "sha256": _workspace_input_sha256(repo, FINALIZER_WRAPPER_PATH)},
        "tests": {"path": FINALIZER_TEST_PATH.as_posix(),
                  "sha256": _workspace_input_sha256(repo, FINALIZER_TEST_PATH)},
        "dependencies": [
            {"path": path.as_posix(), "sha256": _workspace_input_sha256(repo, path)}
            for path in FINALIZER_DEPENDENCIES
        ],
    }
    receiver_flash_restore_sources = {
        "schema": "sdr8266-iqest-source-association-002-current-flash-restore-source-freeze-v1",
        "source_commit": POSTBUILD_OPERATIONAL_SOURCE_COMMIT,
        "sources": [
            {"path": path, "sha256": _sha256(_git_blob(
                repo, POSTBUILD_OPERATIONAL_SOURCE_COMMIT, path))}
            for path in sorted(POSTBUILD_OPERATIONAL_SOURCE_PATHS)
        ],
        "dependencies": [
            {"path": path, "sha256": _sha256(_git_blob(
                repo, POSTBUILD_OPERATIONAL_SOURCE_COMMIT, path))}
            for path in sorted(POSTBUILD_OPERATIONAL_DEPENDENCY_PATHS)
        ],
        "tests": [
            {"path": path, "sha256": _sha256(_git_blob(
                repo, POSTBUILD_OPERATIONAL_SOURCE_COMMIT, path))}
            for path in sorted(POSTBUILD_OPERATIONAL_TEST_PATHS)
        ],
        "status": "NOT-READY",
        "physical_execution_authorized_by_this_freeze": False,
        "build_receipt_note": (
            "The .2.2 image receipt remains the historical source-bound firmware-build record. "
            "Current shared identity, flash, restore sources and their imports/tests are pinned for offline review. "
            "The flash tool still rejects this post-build source drift, so this freeze does not qualify "
            "a physical .002 run."
        ),
    }
    validate_postbuild_operational_sources(repo, POSTBUILD_OPERATIONAL_SOURCE_COMMIT)
    return {
        "schema": "sdr8266-iqest-source-association-002-plan-freeze-v1",
        "result": "PASS",
        "freeze_class": "PROTOCOL-AND-SCIENTIFIC-INVARIANT-FREEZE",
        "experiment": "IQEST-SOURCE-ASSOCIATION-002",
        "parent_plan": {
            "path": PARENT_PLAN_PATH.as_posix(),
            "sha256": PARENT_PLAN_SHA256,
        },
        "plan": {"path": PLAN_PATH.as_posix(), "sha256": _sha256(plan_bytes)},
        "method": {"path": METHOD_PATH.as_posix(), "sha256": _sha256(method_bytes)},
        "validator": {
            "path": VALIDATOR_PATH.as_posix(),
            "sha256": _workspace_input_sha256(repo, VALIDATOR_PATH),
        },
        "tests": {
            "path": TEST_PATH.as_posix(),
            "sha256": _workspace_input_sha256(repo, TEST_PATH),
        },
        "git_attributes": {
            "path": GITATTRIBUTES_PATH.as_posix(),
            "sha256": _workspace_input_sha256(repo, GITATTRIBUTES_PATH),
        },
        "buffered_line_reader": {
            "path": HOST_READER_SOURCE_PATH.as_posix(),
            "sha256": buffered_reader_sha256,
            "test_path": HOST_READER_TEST_PATH.as_posix(),
            "test_sha256": HOST_READER_TEST_SHA256,
            "test_source_commit": HOST_READER_TEST_COMMIT,
            "source_commit": BUILD_SOURCE_COMMIT,
        },
        "host_execution_source_status_at_freeze": frozen_host_execution_source_status(repo),
        "reader_smoke": reader_smoke,
        "offline_finalizer": {
            "schema": "sdr8266-iqest-source-association-002-finalizer-freeze-v1",
            **finalizer_files,
            "session_contract": {
                "session_schema": "sdr8266-iqest-source-association-002-session-v1",
                "requires_exact_plan_sha256": True,
                "requires_source_freeze_sha256_matching_current_plan_freeze": True,
                "requires_exactly_72_ordered_rows": True,
                "score_requires_all_acquisition_source_restoration_and_final_off_gates": True,
                "partial_or_first_failure_sessions_are_preserved_without_scoring": True,
                "requires_fresh_session_bound_tx_gate_query_evidence_in_runtime_and_role_receipts": True,
                "requires_unique_phase_bound_tx_gate_query_evidence_in_candidate_and_restore_flash_receipts": True,
            },
            "scientific_gate": "10/12 positive active deltas and median active delta >= 3x max(median bracket drift, median absolute sham delta, 1 code^2)",
            "interpretation": "uncalibrated IQ_EST application-code power; no RF calibration or shared clock claim",
        },
        "receiver_candidate": {
            "firmware_version": "0.2.2-rawreg",
            "image_sha256": IMAGE_SHA256,
            "source_bound_build_receipt": build,
            "timing_source_path": "specimens/rx/src/rawreg_main.cpp",
            "timing_source_sha256": timing_source_sha256,
        },
        "receiver_flash_restore_sources": receiver_flash_restore_sources,
        "preserved_r5_fields": [
            "source_profile",
            "schedule_seed",
            "schedule (72 rows / 24 blocks)",
            "metric and pass threshold",
            "scientific gate",
            "off/sham/active control structure",
        ],
        "physical_execution": "NOT-READY; see plan.execution_readiness",
        "execution_readiness_update": {
            "schema": "sdr8266-iqest-source-association-002-execution-readiness-note-v1",
            "status": "NOT-READY",
            "evidence_status": "PROVISIONAL-PARENT-REPORTED; RECEIPTS PENDING INTEGRATION",
            "observed_utc": "2026-12-05T07:22:00Z",
            "reader_smoke_session": (
                "evidence/physical/iqest-source-association-002/reader-smoke-001/"
                "20261205T0720Z/session.json"
            ),
            "reader_smoke_analysis": (
                "evidence/physical/iqest-source-association-002/reader-smoke-001/"
                "20261205T0720Z/analysis.json"
            ),
            "reported_result": {
                "scope": "one source-off capture; no custom TX or retry",
                "acquisition_integrity": "PASS",
                "independent_replay": "PASS",
                "rx_accept_host_ms": 10.0744,
                "rx_accept_limit_ms": 200.0,
                "rx_accept_gate": "PASS",
                "rx_begin_host_ms": 221.7916,
                "rx_begin_limit_ms": 200.0,
                "rx_begin_gate": "FAIL",
                "restoration": "PASS",
                "final_all_board_radio_off": "PASS",
                "iqest_source_association_002_72_row_study": "NOT-RUN",
            },
            "scientific_plan_sha256": PLAN_SHA256,
            "scientific_schedule_metrics_and_gates_changed": False,
            "explicit_tx_gate_query_evidence_required_for_new_runs": [
                "tools/record_iqest_source_association_002_gate.py issues the actual Board B TX GATE? write and creates a session/phase-bound runtime or role receipt",
                "Board B .19 install receipt binds distinct preflash, prewrite, and postflash query evidence to the session ID",
                "Board B .18 restore receipt binds distinct preflash, prewrite, and postflash query evidence to the session ID",
                "offline finalization rejects missing evidence and evidence replayed from a different session or phase",
            ],
            "older_receipts_are_historical_and_do_not_qualify_new_runs": True,
            "future_runner_contract": {
                "runtime_or_role_receipt_command": (
                    "python tools/record_iqest_source_association_002_gate.py "
                    "--preflight <passing-receipt> --output <new-receipt> "
                    "--session-id <session-id> --phase runtime|candidate-role"
                ),
                "tx_flash_command_requires_same_session_id": True,
                "query_timestamps_are_host_observations_not_wire_or_rf_time": True,
            },
            "note": "Provisional informational execution readiness only; receipt files are expected from the parent integration batch.",
        },
    }


def verify_freeze(repo: Path = ROOT) -> dict[str, Any]:
    freeze = read_json(repo / FREEZE_PATH)
    expected = make_freeze(repo)
    if freeze != expected:
        raise ValueError("plan-freeze receipt does not match the current R5 and .002 documents")
    return freeze


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write-plan", action="store_true", help="create the .002 plan from exact R5")
    group.add_argument("--write-freeze", action="store_true", help="create the content-hash plan freeze")
    group.add_argument("--refresh-freeze", action="store_true",
                       help="refresh code/evidence pins while requiring the exact frozen .002 plan")
    group.add_argument("--verify", action="store_true", help="validate plan and committed freeze")
    args = parser.parse_args()
    if args.write_plan:
        destination = ROOT / PLAN_PATH
        if destination.exists():
            parser.error(f"refusing to overwrite {PLAN_PATH}")
        parent_bytes = _workspace_input_bytes(ROOT, PARENT_PLAN_PATH)
        parent = json.loads(parent_bytes)
        plan = build_follow_on_plan(parent, ROOT)
        validate_plan(parent, plan, parent_bytes)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(_json_bytes(plan))
        result = {"result": "PASS", "created": PLAN_PATH.as_posix(),
                  "plan_sha256": _sha256(destination.read_bytes())}
    elif args.write_freeze:
        destination = ROOT / FREEZE_PATH
        if destination.exists():
            parser.error(f"refusing to overwrite {FREEZE_PATH}")
        freeze = make_freeze(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(_json_bytes(freeze))
        result = {"result": "PASS", "created": FREEZE_PATH.as_posix(),
                  "plan_sha256": freeze["plan"]["sha256"]}
    elif args.refresh_freeze:
        destination = ROOT / FREEZE_PATH
        existing = read_json(destination)
        if existing.get("plan", {}).get("sha256") != PLAN_SHA256:
            parser.error("refusing to refresh a freeze receipt for a different plan SHA")
        freeze = make_freeze(ROOT)
        destination.write_bytes(_json_bytes(freeze))
        result = {"result": "PASS", "refreshed": FREEZE_PATH.as_posix(),
                  "plan_sha256": freeze["plan"]["sha256"],
                  "finalizer_sha256": freeze["offline_finalizer"]["finalizer"]["sha256"]}
    else:
        result = verify_freeze(ROOT)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
