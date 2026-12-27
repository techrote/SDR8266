#!/usr/bin/env python3
"""Reconcile the v4.0 counterbalanced RX/TX reset pairs across both S3 boards."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "C9AE37E4384648C7770079AD2644114222FA660001C42545F8915F5231DD2BDA"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
COPY_CRC32 = "76505282"
CANARY_CRC32 = "F45CB9A4"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest().upper()


def read(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object in {path}")
    return value


def arm(board: str, port: str, relative: str, channel: str) -> dict:
    path = ROOT / relative
    files = {
        "run": path / "copy-benchmark.json",
        "uart": path / "copy-benchmark.uart.jsonl",
        "firmware": path / "firmware.bin",
        "build": path / "build-receipt.json",
        "flash": path / f"flash-copybench-{board}.json",
        "restore": path / f"restore-{board}-baseline.json",
    }
    if any(not item.is_file() for item in files.values()):
        raise FileNotFoundError(f"evidence files are incomplete for {relative}")

    run, build, flashed, restored = (read(files[key]) for key in ("run", "build", "flash", "restore"))
    image_sha = digest(files["firmware"])
    if (image_sha != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("radio_initialization") != "absent" or
            build.get("target") != "esp32s3" or
            build.get("profile") != (
                "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-"
                "source1-rotate8-origin24-boundary-internal-canary-control")):
        raise ValueError(f"{relative} does not identify the radio-off v4.0 candidate")

    for receipt, sha, role in ((flashed, IMAGE_SHA256, "candidate"),
                               (restored, BASELINE_SHA256, "baseline restore")):
        expected = sha
        if (receipt.get("schema") != "s3-app-only-flash/1" or
                receipt.get("result") != "PASS" or
                receipt.get("board_id") != board or receipt.get("port") != port or
                receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected or
                receipt.get("safeinfo_reply") != SAFEINFO):
            raise ValueError(f"{relative} {role} receipt did not verify the enrolled radio-off app")

    expected_run_result = "PASS" if channel == "RX" else "INCONCLUSIVE"
    if (run.get("result") != expected_run_result or
            run.get("selected_reset_channel") != channel or
            run.get("boundary_internal_canary_control_instrumentation") is not True or
            run.get("boundary_state_snapshot_control_instrumentation") is not True):
        raise ValueError(f"{relative} run disposition or selected reset channel is inconsistent")
    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or
            canaries[0].get("actual_crc32") != CANARY_CRC32 or
            canaries[0].get("expected_crc32") != CANARY_CRC32 or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("selected_reset_channel") != channel or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"{relative} lacks the passing post-reset internal canary")

    trials = run.get("trials", [])
    if (not trials or trials[0].get("result") != "PASS" or
            trials[0].get("operations") != 1099 or
            trials[0].get("actual_crc32") != COPY_CRC32 or
            trials[0].get("data_errors") != 0 or
            trials[0].get("guards_ok") is not True or
            trials[0].get("radio_initialized") is not False):
        raise ValueError(f"{relative} lacks the passing 1,099-copy radio-off baseline")

    if channel == "RX":
        if (len(trials) != 2 or trials[1].get("result") != "PASS" or
                trials[1].get("operations") != 1755 or
                trials[1].get("actual_crc32") != COPY_CRC32 or
                trials[1].get("data_errors") != 0 or
                trials[1].get("guards_ok") is not True or
                run.get("experiment_outcome") != "BOUNDARY_SELECTIVE_RESET_EPOCH_COMPLETED"):
            raise ValueError(f"{relative} lacks the complete 1,755-operation mapped epoch")
        mapped = {"result": "PASS", "operations": 1755, "crc32": COPY_CRC32}
    else:
        timeout = run.get("expected_boundary_timeout_record")
        if (not isinstance(timeout, dict) or timeout.get("operation_index") != 655 or
                run.get("boundary_reset_timeout_attempt") != 1756 or
                run.get("experiment_outcome") != "BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1756" or
                run.get("copy_integrity_result") != "INCONCLUSIVE"):
            raise ValueError(f"{relative} lacks the first post-canary mapped timeout")
        snapshot = timeout.get("gdma_snapshot", {})
        expected_counts = {
            "register_snapshot_start_attempt": 1755,
            "rx_start_attempt_count": 1756, "tx_start_attempt_count": 1756,
            "rx_normal_eof_count": 1755, "tx_eof_count": 1755,
            "rx_pending_raw_intr_status": 33, "rx_pending_masked_intr_status": 0,
            "tx_pending_raw_intr_status": 9, "tx_pending_masked_intr_status": 0,
            "fsm_state": 3, "rx_link_parked": 0, "tx_link_parked": 1,
        }
        if any(snapshot.get(key) != value for key, value in expected_counts.items()):
            raise ValueError(f"{relative} timeout GDMA counters/status differ from the registered TX stall")
        if snapshot.get("extmem_reject_raw") != "0x0" or snapshot.get("extmem_reject_status") != "0x0":
            raise ValueError(f"{relative} timeout records an EXTMEM_REJECT indication")
        mapped = {
            "result": "TIMEOUT", "global_start_attempt": 1756,
            "operation_index": 655, "completed_mapped_operations_after_reset": 0,
            "rx_raw_pending": "0x21", "tx_raw_pending": "0x09",
            "rx_link_parked": False, "tx_link_parked": True,
            "extmem_reject": "0x0",
        }

    return {
        "board_id": board,
        "port": port,
        "selected_reset_channel": channel,
        "result": expected_run_result,
        "internal_canary": {"result": "PASS", "bytes": 1052, "crc32": CANARY_CRC32},
        "mapped_epoch": mapped,
        "baseline_restore": "PASS_RADIO_OFF",
        "candidate_sha256": image_sha,
        "evidence": {
            "directory": relative,
            "copy_benchmark_sha256": digest(files["run"]),
            "uart_jsonl_sha256": digest(files["uart"]),
            "candidate_flash_sha256": digest(files["flash"]),
            "baseline_restore_sha256": digest(files["restore"]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=AUX / "s3-psram-copybench-20261202-v4.0.0-two-board-replication.json")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite prior comparison evidence: {output}")

    s3b_summary_path = AUX / "s3-psram-copybench-20261202-v4.0.0-paired-comparison.json"
    s3b_summary = read(s3b_summary_path)
    if (s3b_summary.get("comparison_disposition") != "REPEATED_ARM_ASSOCIATION_ON_ONE_BOARD" or
            s3b_summary.get("orders") != [["TX", "RX"], ["RX", "TX"]] or
            [[arm.get("arm") for arm in pair] for pair in s3b_summary.get("pairs", [])] !=
            [["TX", "RX"], ["RX", "TX"]]):
        raise ValueError("S3-B counterbalanced pair summary is missing or inconsistent")

    s3a_pair1 = [
        arm("S3-A", "COM16",
            "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-s3a-replication/boundary-selective-reset-RX",
            "RX"),
        arm("S3-A", "COM16",
            "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-s3a-replication/boundary-selective-reset-TX",
            "TX"),
    ]
    s3a_pair2 = [
        arm("S3-A", "COM16",
            "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-s3a-counterbalanced-pair-2/boundary-selective-reset-TX",
            "TX"),
        arm("S3-A", "COM16",
            "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-s3a-counterbalanced-pair-2/boundary-selective-reset-RX",
            "RX"),
    ]
    summary = {
        "schema": "s3-psram-v4-two-board-replication/1",
        "disposition": "REPLICATED_DIRECTION_ASSOCIATION_ACROSS_TWO_S3_SPECIMENS",
        "candidate_image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_initialization": "absent",
        "rf_commands": [],
        "board_pairs": {
            "S3-B_COM27": s3b_summary["pairs"],
            "S3-A_COM16": [s3a_pair1, s3a_pair2],
        },
        "arm_totals": {
            "RX_selected_reset": {"arms": 4, "mapped_epoch_pass": 4,
                                   "canary_pass": 4, "baseline_restore_pass_radio_off": 4},
            "TX_selected_reset": {"arms": 4, "mapped_timeout_at_attempt_1756": 4,
                                   "canary_pass": 4, "baseline_restore_pass_radio_off": 4},
        },
        "interpretation": (
            "Across two enrolled S3 specimens, two runs per reset selection per board, "
            "and both arm orders on each board, every RX-selected-reset arm completed "
            "the mapped epoch and every TX-selected-reset arm passed the internal canary "
            "then stalled on the first mapped operation. This is a replicated intervention "
            "association for this firmware, IDF patch, board configuration, and workload; "
            "it does not identify the specific GDMA/PSRAM mechanism or establish a general "
            "ESP32-S3 limitation. The raw timeout snapshots are read-only observations, "
            "not coherent hardware freezes."
        ),
        "s3b_pair_summary": {
            "path": s3b_summary_path.relative_to(ROOT).as_posix(),
            "sha256": digest(s3b_summary_path),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "disposition": summary["disposition"],
        "boards": ["S3-B/COM27", "S3-A/COM16"],
        "RX_selected_reset": "4/4 mapped PASS",
        "TX_selected_reset": "4/4 first mapped operation timeout after canary PASS",
        "output": output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
