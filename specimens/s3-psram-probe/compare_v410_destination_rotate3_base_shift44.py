#!/usr/bin/env python3
"""Validate the v4.10 radio-off pair and compare its timeout with v4.9."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
TXRX_ROOT = AUX / "s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt04-TX-RX"
RXTX_ROOT = AUX / "s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX"
PROFILE = (
    "s3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift44-control"
)
IMAGE_SHA256 = "92FD5466702D46DFBCA28FEE32511569FD308050836A9D7BE01A4C862C1717C7"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
OBSERVED_TIMEOUT = {
    "type": "error",
    "stage": "dma_completion_timeout",
    "trial": 1,
    "path": "dma_frame_phasecycle_gap_destination",
    "operation_index": 650,
    "destination_slot": 650,
    "src_offset": 10520,
    "dst_offset": 704600,
    "dst_address": "0x3C0DC8DC",
    "dst_phase_mod32": 28,
    "bytes": 1052,
    "application_callbacks": 1749,
    "semaphore_give_failures": 0,
    "callback_timeout_ms": 5000,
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
        if not isinstance(line, str) or not line.startswith("MCOPY "):
            continue
        event = json.loads(line[6:])
        if event.get("type") == "error" and event.get("stage") == "dma_completion_timeout":
            return event
    raise ValueError(f"no raw UART DMA timeout found in {path}")


def validate_arm(order: str, baseline_sha256: str) -> dict:
    board, port = "S3-B", "COM27"
    run_root = TXRX_ROOT if order == "TX-RX" else RXTX_ROOT
    directory = run_root / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"v4.10 {order} arm is missing: {', '.join(missing)}")
    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation") is not True or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.10 {order}: image or pinned build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("mode") != "phasecycle-gap32-source1-rotate8-1084" or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_1751" or
            run.get("expected_boundary_timeout") is not False or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 44 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.10 {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 44 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only" or
            setup.get("radio_initialized") is not False):
        raise ValueError(f"v4.10 {order}: setup does not match the registered configuration")

    if (run.get("boundary_reset_records") != [] or
            run.get("boundary_reset_hw_snapshots") != [] or
            run.get("boundary_snapshots") != [] or
            run.get("boundary_internal_canaries") != [] or
            run.get("device_event_order") != ["trial:0", "boundary_dual_reset_timeout:1751"] or
            run.get("boundary_reset_timeout_attempt") != 1751 or
            run.get("summary", {}).get("completed_mapped_operations_before_timeout") != 650 or
            run.get("summary", {}).get("timeout_signature_validated") is not False or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"v4.10 {order}: pre-reset timeout disposition or event order mismatch")

    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.10 {order}: common baseline copy failed")

    timeout = run.get("unexpected_boundary_timeout_record")
    if not isinstance(timeout, dict) or any(timeout.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.10 {order}: JSON timeout differs from the observed raw event")
    gdma = timeout.get("gdma_snapshot", {})
    if (gdma.get("rx_start_attempt_count") != 1750 or gdma.get("tx_start_attempt_count") != 1750 or
            gdma.get("rx_normal_eof_count") != 1749 or gdma.get("tx_eof_count") != 1749 or
            gdma.get("rx_descriptor_error_count") != 0 or gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"v4.10 {order}: GDMA state or error counters differ")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.10 {order}: raw UART timeout differs from the observed signature")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, baseline_sha256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("chip") != "ESP32-S3" or
                receipt.get("flash_bytes") != 4194304 or
                receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or
                receipt.get("backup_performed") is not False):
            raise ValueError(f"v4.10 {order}: install or baseline restore receipt failed")

    timeout_summary = {
        "global_start_attempt": 1751,
        "trial_operation_index": timeout["operation_index"],
        "destination_slot": timeout["destination_slot"],
        "source_offset_bytes": timeout["src_offset"],
        "destination_offset_bytes": timeout["dst_offset"],
        "destination_address": timeout["dst_address"],
        "destination_phase_mod32": timeout["dst_phase_mod32"],
        "callbacks_and_rx_tx_eof_count": timeout["application_callbacks"],
        "rx_tx_start_count": gdma["rx_start_attempt_count"],
        "descriptor_errors": 0,
        "external_memory_reject": False,
        "boundary_reset_reached": False,
    }
    return {
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "observed_signature_was_preregistered": False,
        "mapped_copy_integrity": "INCONCLUSIVE",
        "timeout": timeout_summary,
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
    import compare_v470_destination_rotate3 as v470
    import compare_v490_destination_rotate3_base_shift40 as v490

    v490_arms = [v490.validate_arm("TX-RX", v470.BASELINE_SHA256),
                 v490.validate_arm("RX-TX", v470.BASELINE_SHA256)]
    arms = [validate_arm("TX-RX", v470.BASELINE_SHA256),
            validate_arm("RX-TX", v470.BASELINE_SHA256)]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.10 observed timeout differs between reset orders")

    prior, current = v490_arms[0]["timeout"], arms[0]["timeout"]
    deltas = {
        "global_start_attempt": current["global_start_attempt"] - prior["global_start_attempt"],
        "trial_operation_index": current["trial_operation_index"] - prior["trial_operation_index"],
        "destination_slot": current["destination_slot"] - prior["destination_slot"],
        "source_offset_bytes": current["source_offset_bytes"] - prior["source_offset_bytes"],
        "destination_offset_bytes": current["destination_offset_bytes"] - prior["destination_offset_bytes"],
        "destination_address_bytes": int(current["destination_address"], 16) -
                                     int(prior["destination_address"], 16),
        "phase_mod32": (current["destination_phase_mod32"] - prior["destination_phase_mod32"]) % 32,
        "callbacks": current["callbacks_and_rx_tx_eof_count"] - prior["callbacks_and_rx_tx_eof_count"],
    }
    expected_deltas = {
        "global_start_attempt": -1762,
        "trial_operation_index": -1762,
        "destination_slot": 433,
        "source_offset_bytes": -12624,
        "destination_offset_bytes": 469372,
        "destination_address_bytes": 469376,
        "phase_mod32": 0,
        "callbacks": -1763,
    }
    if deltas != expected_deltas:
        raise ValueError("v4.9 to v4.10 physical timeout contrast differs from the paired receipts")

    tool = Path(__file__).resolve()
    previous_tool = Path(v490.__file__).resolve()
    receipt = {
        "schema": "s3-psram-v410-rotate3-base-shift44-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "question": "After v4.9's +40-byte mapped-trial base shift, does advancing that shift to +44 bytes preserve the timeout signature or change when it appears?",
        "finding": (
            "Both v4.10 reset-order runs passed the 1,099-copy baseline and then produced the same unexpected DMA "
            "completion timeout at global start 1,751 / trial operation 650 / destination slot 650 / source offset "
            "10,520 / destination offset 704,600 / address 0x3C0DC8DC / phase 28. The timeout occurred before the "
            "first planned reset at 1,755, so neither reset order was exercised. The preregistered +44 signatures at "
            "3,496 and 3,498 were not reached. Compared with v4.9's paired timeout at attempt 3,513, this profile's "
            "paired timeout appeared 1,762 starts earlier; the cause remains unestablished and copy integrity remains "
            "INCONCLUSIVE."
        ),
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 44,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "observed_v4_9_to_v4_10_contrast": {
            "v4_9": prior,
            "v4_10": current,
            "deltas": deltas,
            "same_timeout_across_v4_10_reset_orders": True,
            "reset_order_exercised_in_v4_10": False,
        },
        "interpretation_limit": (
            "The two v4.10 orders reproduce the same pre-reset timeout and radio-off restoration, but do not qualify "
            "either reset order because neither reached the first reset. A shared phase of 28 is a correlation only; "
            "the profiles differ in operation age, source payload, slot, absolute address, and base shift. The result "
            "does not identify a GDMA or PSRAM mechanism and does not establish mapped-copy integrity."
        ),
        "next_preregistered_discriminator": {
            "proposal": "advance only the mapped-trial-1 destination base shift from +44 to +48 bytes",
            "fixed_observed_state": {
                "global_start_attempt": 1751,
                "trial_operation_index": 650,
                "destination_slot": 650,
                "source_offset_bytes": 10520,
                "destination_offset_bytes": 704600,
            },
            "predicted_destination": {
                "address": "0x3C0DC8E0",
                "phase_mod32": 0,
            },
            "interpretation": (
                "A timeout at this same operation with phase 0 shows phase 28 is not necessary for this failure. "
                "If this operation completes, address and phase remain coupled; a later same-phase/different-address "
                "arm would be needed to distinguish those alternatives."
            ),
            "evidence_scope": "prediction only; any timeout remains INCONCLUSIVE and no mechanism is established",
        },
        "comparison_tool": {
            "path": tool.relative_to(ROOT).as_posix(),
            "sha256": sha256(tool),
            "v490_tool_path": previous_tool.relative_to(ROOT).as_posix(),
            "v490_tool_sha256": sha256(previous_tool),
        },
        "v4_9_arms_revalidated": v490_arms,
        "arms": arms,
    }
    output = RXTX_ROOT / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": output.relative_to(ROOT).as_posix(),
        "result": receipt["result"],
        "reset_orders": [arm["reset_order"] for arm in arms],
        "timeout_attempt": current["global_start_attempt"],
        "timeout_phase_mod32": current["destination_phase_mod32"],
        "delta_from_v490_attempt": deltas["global_start_attempt"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
