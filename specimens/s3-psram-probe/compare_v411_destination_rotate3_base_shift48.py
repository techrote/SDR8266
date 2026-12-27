#!/usr/bin/env python3
"""Validate the v4.11 radio-off pair and compare its mapped timeout with v4.10."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PAIR_ROOT = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2"
PROFILE = (
    "s3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift48-control"
)
IMAGE_SHA256 = "BADEF614D34CB936538B1EB60E4DF897E143B2F468D3F25A2555EDA789D21827"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
OBSERVED_TIMEOUT = {
    "type": "error", "stage": "dma_completion_timeout", "trial": 1,
    "path": "dma_frame_phasecycle_gap_destination",
    "operation_index": 651, "destination_slot": 651,
    "src_offset": 11572, "dst_offset": 705684,
    "dst_address": "0x3C0DCD1C", "dst_phase_mod32": 28,
    "bytes": 1052, "application_callbacks": 1750,
    "semaphore_give_failures": 0, "callback_timeout_ms": 5000,
    "radio_initialized": False,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def uart_timeout(path: Path) -> dict:
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        envelope = json.loads(raw)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if isinstance(line, str) and line.startswith("MCOPY "):
            event = json.loads(line[6:])
            if event.get("type") == "error" and event.get("stage") == "dma_completion_timeout":
                return event
    raise ValueError(f"no raw UART DMA timeout found in {path}")


def validate_arm(order: str) -> dict:
    board, port = "S3-B", "COM27"
    directory = PAIR_ROOT / f"dual-reset-order-{order}"
    files = {
        "run": directory / "copy-benchmark.json",
        "uart": directory / "copy-benchmark.uart.jsonl",
        "firmware": directory / "firmware.bin",
        "build": directory / "build-receipt.json",
        "flash": directory / f"flash-copybench-{board}.json",
        "restore": directory / f"restore-{board}-baseline.json",
    }
    missing = [name for name, path in files.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"v4.11 {order} arm is missing: {', '.join(missing)}")
    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation") is not True or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation") is not False or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.11 {order}: image or pinned build identity mismatch")
    if (run.get("board_id") != board or run.get("port") != port or
            run.get("mode") != "phasecycle-gap32-source1-rotate8-1084" or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_1752" or
            run.get("expected_boundary_timeout") is not False or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 48 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.11 {order}: run identity, configuration, disposition, or radio state mismatch")
    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 48 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only" or
            setup.get("radio_initialized") is not False):
        raise ValueError(f"v4.11 {order}: setup does not match the registered configuration")
    summary = run.get("summary", {})
    if (run.get("boundary_reset_records") != [] or
            run.get("boundary_reset_hw_snapshots") != [] or
            run.get("boundary_snapshots") != [] or
            run.get("boundary_internal_canaries") != [] or
            run.get("dma_channel_resets") != [] or
            run.get("device_event_order") != ["trial:0", "boundary_dual_reset_timeout:1752"] or
            run.get("boundary_reset_timeout_attempt") != 1752 or
            summary.get("reset_events") != 0 or summary.get("reset_api_calls") != 0 or
            summary.get("global_boundary_attempts_observed") != [] or
            summary.get("post_reset_internal_canary") != "NOT-RUN" or
            summary.get("completed_mapped_operations_before_timeout") != 651 or
            summary.get("timeout_signature_validated") is not False or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"v4.11 {order}: pre-reset timeout disposition or event order mismatch")
    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.11 {order}: common baseline copy failed")
    timeout = run.get("unexpected_boundary_timeout_record")
    if not isinstance(timeout, dict) or any(timeout.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.11 {order}: JSON timeout differs from the observed raw event")
    gdma = timeout.get("gdma_snapshot", {})
    if (gdma.get("rx_start_attempt_count") != 1751 or gdma.get("tx_start_attempt_count") != 1751 or
            gdma.get("rx_normal_eof_count") != 1750 or gdma.get("tx_eof_count") != 1750 or
            gdma.get("rx_descriptor_error_count") != 0 or gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"v4.11 {order}: GDMA state or error counters differ")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.11 {order}: raw UART timeout differs from the observed signature")
    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, BASELINE_SHA256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("chip") != "ESP32-S3" or
                receipt.get("flash_bytes") != 4194304 or
                receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or
                receipt.get("backup_performed") is not False):
            raise ValueError(f"v4.11 {order}: install or baseline restore receipt failed")
    return {
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "observed_signature_was_preregistered": False,
        "mapped_copy_integrity": "INCONCLUSIVE",
        "timeout": {
            "global_start_attempt": 1752,
            "trial_operation_index": 651,
            "destination_slot": 651,
            "source_offset_bytes": 11572,
            "destination_offset_bytes": 705684,
            "destination_address": "0x3C0DCD1C",
            "destination_phase_mod32": 28,
            "callbacks_and_rx_tx_eof_count": 1750,
            "rx_tx_start_count": 1751,
            "descriptor_errors": 0,
            "external_memory_reject": False,
            "boundary_reset_reached": False,
        },
        "restore": "PASS_RADIO_OFF",
        "evidence": {
            "directory": directory.relative_to(ROOT).as_posix(),
            "copy_benchmark_sha256": sha256(files["run"]),
            "uart_jsonl_sha256": sha256(files["uart"]),
            "firmware_sha256": sha256(files["firmware"]),
            "build_receipt_sha256": sha256(files["build"]),
            "candidate_flash_receipt_sha256": sha256(files["flash"]),
            "baseline_restore_receipt_sha256": sha256(files["restore"]),
        },
    }


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import compare_v410_destination_rotate3_base_shift44 as v410
    import compare_v470_destination_rotate3 as v470

    previous = [v410.validate_arm("TX-RX", v470.BASELINE_SHA256),
                v410.validate_arm("RX-TX", v470.BASELINE_SHA256)]
    arms = [validate_arm("TX-RX"), validate_arm("RX-TX")]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.11 observed timeout differs between reset orders")
    prior, current = previous[0]["timeout"], arms[0]["timeout"]
    deltas = {
        "global_start_attempt": current["global_start_attempt"] - prior["global_start_attempt"],
        "trial_operation_index": current["trial_operation_index"] - prior["trial_operation_index"],
        "destination_slot": current["destination_slot"] - prior["destination_slot"],
        "source_offset_bytes": current["source_offset_bytes"] - prior["source_offset_bytes"],
        "destination_offset_bytes": current["destination_offset_bytes"] - prior["destination_offset_bytes"],
        "destination_address_bytes": int(current["destination_address"], 16) - int(prior["destination_address"], 16),
        "phase_mod32": (current["destination_phase_mod32"] - prior["destination_phase_mod32"]) % 32,
        "callbacks": current["callbacks_and_rx_tx_eof_count"] - prior["callbacks_and_rx_tx_eof_count"],
    }
    expected_deltas = {
        "global_start_attempt": 1, "trial_operation_index": 1, "destination_slot": 1,
        "source_offset_bytes": 1052, "destination_offset_bytes": 1084,
        "destination_address_bytes": 1088, "phase_mod32": 0, "callbacks": 1,
    }
    if deltas != expected_deltas:
        raise ValueError("v4.10-to-v4.11 timeout contrast differs from the paired physical receipts")
    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v411-rotate3-base-shift48-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 48,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "finding": (
            "Both v4.11 reset orders passed the 1,099-copy baseline and produced the same unexpected pre-reset timeout "
            "at global attempt 1,752 / operation 651 / destination slot 651 / source offset 11,572 / destination offset "
            "705,684 / address 0x3C0DCD1C / phase 28. No reset or canary ran. Compared with v4.10, the timeout moved "
            "forward exactly one operation after the +4-byte base shift, preserving phase 28; this is a repeatable "
            "correlation, not causal attribution. The preregistered v4.11 signature at operation 650/phase 0 did not occur."
        ),
        "v4_10_to_v4_11_contrast": {"v4_10": prior, "v4_11": current, "deltas": deltas},
        "interpretation_limit": (
            "The matching reset orders establish reproducibility and show that the observed timeout follows the same "
            "phase while operation age advances by one under a +4-byte shift. Absolute address, operation, and source "
            "payload also changed; neither the phase nor the address is isolated as the cause. Mapped-copy integrity "
            "remains INCONCLUSIVE."
        ),
        "next_preregistered_discriminator": {
            "proposal": "advance only the mapped-trial-1 destination base shift from +48 to +52 bytes",
            "predicted_if_the_same_phase_tracks": {
                "global_start_attempt": 1753,
                "trial_operation_index": 652,
                "destination_slot": 652,
                "source_offset_bytes": 12624,
                "destination_offset_bytes": 706768,
                "destination_address": "0x3C0DD15C",
                "destination_phase_mod32": 28,
            },
            "interpretation": (
                "If the stall advances by one operation again and remains at phase 28, the observed +44/+48/+52 sequence "
                "strengthens phase tracking relative to fixed operation age. Any other result remains an unexpected "
                "INCONCLUSIVE observation; no GDMA or PSRAM mechanism is inferred."
            ),
            "evidence_scope": "prediction only; radio disabled; both reset orders remain configured but pre-reset stalls do not exercise either order",
        },
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
        "v4_10_arms_revalidated": previous,
        "arms": arms,
    }
    output = PAIR_ROOT / "dual-reset-order-RX-TX" / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": output.relative_to(ROOT).as_posix(), "result": receipt["result"],
                      "orders": [arm["reset_order"] for arm in arms],
                      "attempt": current["global_start_attempt"], "operation": current["trial_operation_index"],
                      "phase": current["destination_phase_mod32"], "deltas": deltas}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
