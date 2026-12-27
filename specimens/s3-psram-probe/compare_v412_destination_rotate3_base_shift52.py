#!/usr/bin/env python3
"""Validate the v4.12 radio-off pair and compare it with v4.11."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PAIR_ROOT = ROOT / (
    "evidence/physical/auxiliary/"
    "s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2"
)
PROFILE = (
    "s3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift52-control"
)
IMAGE_SHA256 = "506C09F8CA604807E6F0A05BF4CDF8F74E1AF06A09A04EDCD3C60550C0C0D2DF"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
OBSERVED_TIMEOUT = {
    "type": "error",
    "stage": "dma_completion_timeout",
    "trial": 1,
    "path": "dma_frame_phasecycle_gap_destination",
    "operation_index": 652,
    "destination_slot": 652,
    "src_offset": 12624,
    "dst_offset": 706768,
    "dst_address": "0x3C0DD15C",
    "dst_phase_mod32": 28,
    "bytes": 1052,
    "application_callbacks": 1751,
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
        raise FileNotFoundError(f"v4.12 {order} arm is missing: {', '.join(missing)}")
    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation") is not True or
            build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation") is not False or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.12 {order}: image or pinned build identity mismatch")
    if (run.get("board_id") != board or run.get("port") != port or
            run.get("mode") != "phasecycle-gap32-source1-rotate8-1084" or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753" or
            run.get("expected_boundary_timeout") is not True or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 52 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.12 {order}: run identity, configuration, disposition, or radio state mismatch")
    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 52 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only" or
            setup.get("radio_initialized") is not False):
        raise ValueError(f"v4.12 {order}: setup does not match the registered configuration")
    summary = run.get("summary", {})
    if (run.get("boundary_reset_records") != [] or
            run.get("boundary_reset_hw_snapshots") != [] or
            run.get("boundary_snapshots") != [] or
            run.get("boundary_internal_canaries") != [] or
            run.get("dma_channel_resets") != [] or
            run.get("device_event_order") != ["trial:0", "boundary_dual_reset_timeout:1753"] or
            run.get("boundary_reset_timeout_attempt") != 1753 or
            summary.get("reset_events") != 0 or summary.get("reset_api_calls") != 0 or
            summary.get("global_boundary_attempts_observed") != [] or
            summary.get("post_reset_internal_canary") != "NOT-RUN" or
            summary.get("completed_mapped_operations_before_timeout") != 652 or
            summary.get("timeout_signature_validated") is not True or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"v4.12 {order}: pre-reset timeout disposition or event order mismatch")
    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.12 {order}: common baseline copy failed")
    timeout = run.get("expected_boundary_timeout_record")
    if not isinstance(timeout, dict) or any(timeout.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.12 {order}: JSON timeout differs from the observed raw event")
    gdma = timeout.get("gdma_snapshot", {})
    if (gdma.get("rx_start_attempt_count") != 1752 or gdma.get("tx_start_attempt_count") != 1752 or
            gdma.get("rx_normal_eof_count") != 1751 or gdma.get("tx_eof_count") != 1751 or
            gdma.get("rx_descriptor_error_count") != 0 or gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"v4.12 {order}: GDMA state or error counters differ")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.12 {order}: raw UART timeout differs from the observed signature")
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
            raise ValueError(f"v4.12 {order}: install or baseline restore receipt failed")
    return {
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "observed_signature_was_preregistered": True,
        "mapped_copy_integrity": "INCONCLUSIVE",
        "timeout": {
            "global_start_attempt": 1753,
            "trial_operation_index": 652,
            "destination_slot": 652,
            "source_offset_bytes": 12624,
            "destination_offset_bytes": 706768,
            "destination_address": "0x3C0DD15C",
            "destination_phase_mod32": 28,
            "callbacks_and_rx_tx_eof_count": 1751,
            "rx_tx_start_count": 1752,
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


def validate_rejected_host_attempt() -> dict:
    directory = ROOT / (
        "evidence/physical/auxiliary/"
        "s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52/"
        "dual-reset-order-TX-RX"
    )
    run = read_json(directory / "copy-benchmark.json")
    flashed = read_json(directory / "flash-copybench-S3-B.json")
    restored = read_json(directory / "restore-S3-B-baseline.json")
    detail = "; ".join(run.get("errors", []))
    if (run.get("result") != "FAIL" or run.get("trials") != [] or
            run.get("device_event_order") != [] or run.get("boundary_reset_records") != [] or
            "must match a registered 32-, 36-, 40-, 44-, or 48-byte profile" not in detail or
            flashed.get("result") != "PASS" or flashed.get("image_sha256") != IMAGE_SHA256 or
            restored.get("result") != "PASS" or restored.get("image_sha256") != BASELINE_SHA256 or
            restored.get("post_flash_status_verified") is not True or
            restored.get("safeinfo_reply") != SAFEINFO):
        raise ValueError("initial v4.12 host-validation rejection or baseline restore evidence is incomplete")
    return {
        "result": "FAIL_NO_TRIALS_BASELINE_RESTORED",
        "cause": "host validation omitted the newly registered +52-byte configuration",
        "candidate_flash": "PASS",
        "trial_count": 0,
        "reset_count": 0,
        "baseline_restore": "PASS_RADIO_OFF",
        "directory": directory.relative_to(ROOT).as_posix(),
    }


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import compare_v411_destination_rotate3_base_shift48 as v411

    previous = [v411.validate_arm("TX-RX"), v411.validate_arm("RX-TX")]
    arms = [validate_arm("TX-RX"), validate_arm("RX-TX")]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.12 observed timeout differs between reset orders")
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
        "global_start_attempt": 1,
        "trial_operation_index": 1,
        "destination_slot": 1,
        "source_offset_bytes": 1052,
        "destination_offset_bytes": 1084,
        "destination_address_bytes": 1088,
        "phase_mod32": 0,
        "callbacks": 1,
    }
    if deltas != expected_deltas:
        raise ValueError("v4.11-to-v4.12 timeout contrast differs from the paired physical receipts")
    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v412-rotate3-base-shift52-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 52,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "finding": (
            "Both v4.12 reset orders passed the 1,099-copy baseline and produced the same preregistered pre-reset "
            "timeout at global attempt 1,753 / operation 652 / destination slot 652 / source offset 12,624 / "
            "destination offset 706,768 / address 0x3C0DD15C / phase 28. No reset or canary ran. Relative to "
            "v4.11's +48-byte result, the +52-byte shift moved the timeout forward by one operation while the "
            "destination phase remained 28. This is a repeatable association, not causal attribution; copy integrity "
            "remains INCONCLUSIVE."
        ),
        "v4_11_to_v4_12_contrast": {"v4_11": prior, "v4_12": current, "deltas": deltas},
        "initial_host_validation_attempt": validate_rejected_host_attempt(),
        "interpretation_limit": (
            "The repeated +44/+48/+52 observations show the same phase at increasing operation indices as the mapped "
            "destination base shift advances in four-byte steps. The operation, source payload, destination offset, "
            "and absolute address also change; phase and address are not isolated as causes. Neither reset order was "
            "exercised because each stall occurred before the boundary."
        ),
        "next_preregistered_discriminator": {
            "proposal": "advance only the mapped-trial-1 destination base shift from +52 to +56 bytes",
            "predicted_if_the_same_phase_tracks": {
                "global_start_attempt": 1754,
                "trial_operation_index": 653,
                "destination_slot": 653,
                "source_offset_bytes": 13676,
                "destination_offset_bytes": 707852,
                "destination_address": "0x3C0DD59C",
                "destination_phase_mod32": 28,
            },
            "interpretation": (
                "One more operation of forward movement at the same phase would extend the measured +44/+48/+52 "
                "sequence; a different outcome remains an observation, not evidence for a GDMA or PSRAM mechanism."
            ),
            "evidence_scope": "prediction only; radio disabled; both reset orders are configured, but pre-reset stalls do not exercise either order",
        },
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
        "v4_11_arms_revalidated": previous,
        "arms": arms,
    }
    output = PAIR_ROOT / "dual-reset-order-RX-TX" / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": output.relative_to(ROOT).as_posix(), "result": receipt["result"],
                      "orders": [arm["reset_order"] for arm in arms],
                      "attempt": current["global_start_attempt"],
                      "operation": current["trial_operation_index"],
                      "phase": current["destination_phase_mod32"], "deltas": deltas}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
