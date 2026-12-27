#!/usr/bin/env python3
"""Validate the v4.9 S3-B reset-order pair and compare it with v4.8."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
RUN_ROOT = AUX / "s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04"
PROFILE = (
    "s3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift40-control"
)
IMAGE_SHA256 = "52984A4AEAB9EAE7E06B3E2A797C5D1674C79FBC7A6F107510B30F6A179D1D80"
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
    "operation_index": 2412,
    "destination_slot": 217,
    "src_offset": 23144,
    "dst_offset": 235228,
    "dst_address": "0x3C069F5C",
    "dst_phase_mod32": 28,
    "bytes": 1052,
    "application_callbacks": 3512,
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
    directory = RUN_ROOT / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"v4.9 {order} arm is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation") is not True or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.9 {order}: image or pinned build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("mode") != "phasecycle-gap32-source1-rotate8-1084" or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_3513" or
            run.get("expected_boundary_timeout") is not False or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 40 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.9 {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 40 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.9 {order}: setup does not match the registered configuration")

    channels = order.split("-")
    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"v4.9 {order}: expected two guarded reset records")
    for step, (record, channel) in enumerate(zip(resets, channels), 1):
        if (record.get("result") != "PASS" or record.get("reset_sequence_step") != step or
                record.get("reset_sequence_order") != order or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != (1 if channel == "RX" else 2) or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("dma_may_be_active_before") is not False or
                record.get("dma_may_be_active_after") is not False or
                record.get("radio_initialized") is not False):
            raise ValueError(f"v4.9 {order}: guarded reset {step} failed")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or canaries[0].get("actual_crc32") != "F45CB9A4" or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("selected_reset_channel") != channels[1] or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"v4.9 {order}: internal-memory canary did not pass")

    hw_snapshots = run.get("boundary_reset_hw_snapshots", [])
    if len(hw_snapshots) != 4:
        raise ValueError(f"v4.9 {order}: expected four guarded reset hardware snapshots")
    for snapshot, stage in zip(hw_snapshots, ("before_step1", "after_step1", "before_step2", "after_step2")):
        if (snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or snapshot.get("rx_link_parked") != 1 or
                snapshot.get("tx_link_parked") != 1 or snapshot.get("radio_initialized") is not False):
            raise ValueError(f"v4.9 {order}: reset guard snapshot {stage} failed")

    boundaries = run.get("boundary_snapshots", [])
    if len(boundaries) != 2:
        raise ValueError(f"v4.9 {order}: expected two planned boundary snapshots")
    for boundary, attempt, prior, operation in zip(boundaries, (1755, 2854), (1754, 2853), (655, 1753)):
        gdma = boundary.get("gdma_snapshot", {})
        if (boundary.get("current_start_attempt") != attempt or
                boundary.get("global_prior_completions") != prior or
                boundary.get("operation_index") != operation or
                boundary.get("reset_sequence_order") != order or
                boundary.get("radio_initialized") is not False or gdma.get("snapshot_error") != 0 or
                gdma.get("fsm_state") != 1 or gdma.get("rx_link_parked") != 1 or
                gdma.get("tx_link_parked") != 1 or gdma.get("rx_descriptor_error_count") != 0 or
                gdma.get("tx_descriptor_error_count") != 0):
            raise ValueError(f"v4.9 {order}: boundary snapshot at attempt {attempt} failed")

    expected_event_order = [
        "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
        "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3513",
    ]
    if run.get("device_event_order") != expected_event_order:
        raise ValueError(f"v4.9 {order}: device event order mismatch")

    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.9 {order}: common baseline copy failed")

    timeout = run.get("unexpected_boundary_timeout_record")
    if not isinstance(timeout, dict) or any(timeout.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.9 {order}: JSON timeout differs from the observed raw event")
    gdma = timeout.get("gdma_snapshot", {})
    if (run.get("boundary_reset_timeout_attempt") != 3513 or
            gdma.get("rx_start_attempt_count") != 3513 or gdma.get("tx_start_attempt_count") != 3513 or
            gdma.get("rx_normal_eof_count") != 3512 or gdma.get("tx_eof_count") != 3512 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or gdma.get("extmem_reject_status") != "0x0" or
            run.get("summary", {}).get("completed_mapped_operations_before_timeout") != 2412 or
            run.get("summary", {}).get("timeout_signature_validated") is not False or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"v4.9 {order}: timeout GDMA or evidence-scope mismatch")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.9 {order}: raw UART timeout differs from the observed signature")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, baseline_sha256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("chip") != "ESP32-S3" or
                receipt.get("flash_bytes") != 4194304 or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or receipt.get("backup_performed") is not False):
            raise ValueError(f"v4.9 {order}: install or baseline restore receipt failed")

    timeout_summary = {
        "global_start_attempt": 3513,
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
    import compare_v480_destination_rotate3_base_shift36 as v480
    import compare_v470_destination_rotate3 as v470

    previous = [v480.validate_arm("TX-RX", v470.BASELINE_SHA256),
                v480.validate_arm("RX-TX", v470.BASELINE_SHA256)]
    arms = [validate_arm("TX-RX", v470.BASELINE_SHA256),
            validate_arm("RX-TX", v470.BASELINE_SHA256)]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.9 observed timeout differs between reset orders")

    prior = previous[0]["timeout"]
    current = arms[0]["timeout"]
    deltas = {
        "operation": current["trial_operation_index"] - prior["trial_operation_index"],
        "destination_slot": current["destination_slot"] - prior["destination_slot"],
        "source_offset_bytes": current["source_offset_bytes"] - prior["source_offset_bytes"],
        "destination_offset_bytes": current["destination_offset_bytes"] - prior["destination_offset_bytes"],
        "destination_address_bytes": int(current["destination_address"], 16) -
                                     int(prior["destination_address"], 16),
        "phase_mod32": (current["destination_phase_mod32"] - prior["destination_phase_mod32"]) % 32,
    }
    if (deltas != {"operation": 17, "destination_slot": 17,
                   "source_offset_bytes": 17884, "destination_offset_bytes": 18428,
                   "destination_address_bytes": 18432, "phase_mod32": 0}):
        raise ValueError("v4.8 to v4.9 timeout contrast differs from the preregistered comparison")

    tool = Path(__file__).resolve()
    previous_tool = Path(v480.__file__).resolve()
    receipt = {
        "schema": "s3-psram-v490-rotate3-base-shift40-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "question": "After the v4.8 +36-byte arm, does advancing only the mapped-trial-1 destination base to +40 bytes change the timeout's mapped age or phase?",
        "finding": (
            "Both v4.9 reset orders passed the 1,099-copy baseline, both guarded resets, the internal-memory canary, "
            "and boundary snapshots, then reached the same unexpected timeout at global attempt 3,513 / trial operation "
            "2,412 / destination slot 217 / source offset 23,144 / destination offset 235,228 / address 0x3C069F5C / "
            "phase 28. Relative to v4.8, the timeout moved 17 operations and slots later, with source offset +17,884 "
            "bytes and destination offset +18,428 bytes, while preserving phase 28. This is a repeatable correlation "
            "across the paired reset orders and two base-shift profiles; the cause remains unestablished and mapped-copy "
            "integrity remains INCONCLUSIVE."
        ),
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 40,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "observed_v4_8_to_v4_9_contrast": {
            "v4_8": prior,
            "v4_9": current,
            "deltas": deltas,
            "same_timeout_across_reset_orders": True,
        },
        "interpretation_limit": (
            "The v4.8 and v4.9 stalls share modulo-32 destination phase 28 but differ in operation age, source payload, "
            "logical slot, absolute address, and allocation base. The pair does not isolate phase from all other state, "
            "establish a GDMA/PSRAM mechanism, or prove mapped-copy integrity."
        ),
        "next_preregistered_discriminator": {
            "proposal": "advance only the mapped-trial-1 destination base shift from +40 to +44 bytes",
            "fixed_operation_age": {
                "global_start_attempt": 3496,
                "trial_operation_index": 2395,
                "destination_slot": 200,
                "source_offset_bytes": 5260,
                "destination_offset_bytes": 216804,
                "destination_phase_mod32": 4,
            },
            "first_phase_28_candidate": {
                "global_start_attempt": 3498,
                "trial_operation_index": 2397,
                "destination_slot": 202,
                "source_offset_bytes": 7364,
                "destination_offset_bytes": 218968,
                "destination_phase_mod32": 28,
            },
            "evidence_scope": "predictions only; all other outcomes remain unexpected and INCONCLUSIVE",
        },
        "comparison_tool": {
            "path": tool.relative_to(ROOT).as_posix(),
            "sha256": sha256(tool),
            "v480_tool_path": previous_tool.relative_to(ROOT).as_posix(),
            "v480_tool_sha256": sha256(previous_tool),
        },
        "v480_arms_revalidated": previous,
        "arms": arms,
    }
    output = RUN_ROOT / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": output.relative_to(ROOT).as_posix(),
        "result": receipt["result"],
        "reset_orders": [arm["reset_order"] for arm in arms],
        "timeout_attempt": current["global_start_attempt"],
        "timeout_phase_mod32": current["destination_phase_mod32"],
        "operation_delta_from_v480": deltas["operation"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
