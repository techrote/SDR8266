#!/usr/bin/env python3
"""Validate the v4.8 S3-B reset-order pair and compare it with v4.7."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
RUN_ROOT = AUX / "s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02"
PROFILE = (
    "s3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift36-control"
)
IMAGE_SHA256 = "052E2092985F9D007BC1A1B6370055D3A93BF5CFC27DBCBD322FE85FC46136AA"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
OBSERVED_TIMEOUT = {
    "type": "error",
    "stage": "dma_completion_timeout",
    "trial": 1,
    "operation_index": 2395,
    "path": "dma_frame_phasecycle_gap_destination",
    "destination_slot": 200,
    "src_offset": 5260,
    "dst_offset": 216800,
    "dst_address": "0x3C06575C",
    "dst_phase_mod32": 28,
    "bytes": 1052,
    "application_callbacks": 3495,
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
        raise FileNotFoundError(f"v4.8 {order} arm is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.8 {order}: image or pinned build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("mode") != "phasecycle-gap32-source1-rotate8-1084" or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_3496" or
            run.get("expected_boundary_timeout") is not False or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 36 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.8 {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 36 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.8 {order}: setup does not match the registered configuration")

    channels = order.split("-")
    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"v4.8 {order}: expected two guarded reset records")
    for step, (record, channel) in enumerate(zip(resets, channels), 1):
        if (record.get("result") != "PASS" or record.get("reset_sequence_step") != step or
                record.get("reset_sequence_order") != order or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != (1 if channel == "RX" else 2) or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("dma_may_be_active_before") is not False or
                record.get("dma_may_be_active_after") is not False or
                record.get("radio_initialized") is not False):
            raise ValueError(f"v4.8 {order}: guarded reset {step} failed")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or canaries[0].get("actual_crc32") != "F45CB9A4" or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("selected_reset_channel") != channels[1] or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"v4.8 {order}: internal-memory canary did not pass")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    if len(snapshots) != 4:
        raise ValueError(f"v4.8 {order}: expected four guarded reset hardware snapshots")
    for snapshot, stage in zip(snapshots, ("before_step1", "after_step1", "before_step2", "after_step2")):
        if (snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or snapshot.get("rx_link_parked") != 1 or
                snapshot.get("tx_link_parked") != 1 or snapshot.get("radio_initialized") is not False):
            raise ValueError(f"v4.8 {order}: reset guard snapshot {stage} failed")

    boundaries = run.get("boundary_snapshots", [])
    if len(boundaries) != 2:
        raise ValueError(f"v4.8 {order}: expected two planned boundary snapshots")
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
            raise ValueError(f"v4.8 {order}: boundary snapshot at attempt {attempt} failed")

    expected_event_order = [
        "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
        "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3496",
    ]
    if run.get("device_event_order") != expected_event_order:
        raise ValueError(f"v4.8 {order}: device event order mismatch")

    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.8 {order}: common baseline copy failed")

    timeout = run.get("unexpected_boundary_timeout_record")
    if not isinstance(timeout, dict) or any(timeout.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.8 {order}: JSON timeout differs from the observed raw event")
    gdma = timeout.get("gdma_snapshot", {})
    if (run.get("boundary_reset_timeout_attempt") != 3496 or
            gdma.get("rx_start_attempt_count") != 3496 or gdma.get("tx_start_attempt_count") != 3496 or
            gdma.get("rx_normal_eof_count") != 3495 or gdma.get("tx_eof_count") != 3495 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or gdma.get("extmem_reject_status") != "0x0" or
            run.get("summary", {}).get("completed_mapped_operations_before_timeout") != 2395 or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"v4.8 {order}: timeout GDMA or evidence-scope mismatch")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in OBSERVED_TIMEOUT.items()):
        raise ValueError(f"v4.8 {order}: raw UART timeout differs from the observed signature")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, baseline_sha256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("chip") != "ESP32-S3" or
                receipt.get("flash_bytes") != 4194304 or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or receipt.get("backup_performed") is not False):
            raise ValueError(f"v4.8 {order}: install or baseline restore receipt failed")

    return {
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "observed_signature_was_preregistered": False,
        "mapped_copy_integrity": "INCONCLUSIVE",
        "timeout": {
            "global_start_attempt": 3496,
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
    import compare_v470_destination_rotate3 as v470

    previous = [v470.validate_arm("TX-RX"), v470.validate_arm("RX-TX")]
    arms = [validate_arm("TX-RX", v470.BASELINE_SHA256),
            validate_arm("RX-TX", v470.BASELINE_SHA256)]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.8 observed timeout differs between reset orders")

    prior = previous[0]["timeout"]
    current = arms[0]["timeout"]
    if (prior["destination_phase_mod32"] != current["destination_phase_mod32"] or
            current["destination_phase_mod32"] != 28 or
            current["trial_operation_index"] != prior["trial_operation_index"] - 15 or
            current["destination_slot"] != prior["destination_slot"] - 15 or
            current["source_offset_bytes"] != prior["source_offset_bytes"] - 15780 or
            current["destination_offset_bytes"] != prior["destination_offset_bytes"] - 16260 or
            int(current["destination_address"], 16) - int(prior["destination_address"], 16) != -16256):
        raise ValueError("v4.8 did not reproduce the observed cross-version phase/location contrast")

    tool = Path(__file__).resolve()
    v470_tool = Path(v470.__file__).resolve()
    receipt = {
        "schema": "s3-psram-v480-rotate3-base-shift36-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "question": "After the v4.7 +32-byte destination-base arm, what changes when mapped-trial-1 base shift advances to +36 bytes while the post-canary rotation and reset/canary sequence remain fixed?",
        "finding": (
            "Both v4.8 reset orders reproduced the same unexpected timeout at global attempt 3,496 / trial operation 2,395 / "
            "destination slot 200 / source offset 5,260 / destination offset 216,800 / address 0x3C06575C / phase 28. "
            "The 1,099-copy baseline, guarded dual resets, internal canary, and boundary snapshots passed. Relative to v4.7, "
            "the stall moved 15 operations and slots earlier and to a different address, while preserving modulo-32 phase 28. "
            "That is a measured correlation worth testing with another phase shift, but the timed-out mapped copy leaves integrity "
            "INCONCLUSIVE and no cause is established."
        ),
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 36,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "observed_v4_7_to_v4_8_contrast": {
            "v4_7": prior,
            "v4_8": current,
            "operation_delta": -15,
            "destination_slot_delta": -15,
            "source_offset_delta_bytes": -15780,
            "destination_offset_delta_bytes": -16260,
            "destination_address_delta_bytes": -16256,
            "phase_delta_mod32": 0,
            "same_timeout_across_reset_orders": True,
        },
        "interpretation_limit": (
            "The observed v4.7 and v4.8 timeouts share phase 28 but differ in operation, source payload, slot, and absolute address. "
            "This pair does not isolate phase from all other state, establish a GDMA/PSRAM mechanism, or prove mapped-copy integrity."
        ),
        "next_preregistered_discriminator": {
            "proposal": "advance only the mapped-trial-1 destination base shift from +36 to +40 bytes",
            "fixed_operation_source_age": {
                "global_start_attempt": 3496,
                "trial_operation_index": 2395,
                "destination_slot": 200,
                "source_offset_bytes": 5260,
                "destination_offset_bytes": 216800,
                "destination_phase_mod32": 0,
            },
            "phase_28_following": {
                "global_start_attempt": 3497,
                "trial_operation_index": 2396,
                "destination_slot": 201,
                "source_offset_bytes": 6312,
                "destination_offset_bytes": 217884,
                "destination_phase_mod32": 28,
            },
            "evidence_scope": "predictions only; either timeout remains INCONCLUSIVE and unexpected until its exact signature is measured and reviewed",
        },
        "comparison_tool": {
            "path": tool.relative_to(ROOT).as_posix(),
            "sha256": sha256(tool),
            "v470_tool_path": v470_tool.relative_to(ROOT).as_posix(),
            "v470_tool_sha256": sha256(v470_tool),
        },
        "v470_arms_revalidated": previous,
        "arms": arms,
    }
    output = RUN_ROOT / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": output.relative_to(ROOT).as_posix(),
                      "result": receipt["result"],
                      "observed_phase": current["destination_phase_mod32"],
                      "cross_version_operation_delta": receipt["observed_v4_7_to_v4_8_contrast"]["operation_delta"],
                      "reset_orders": [arm["reset_order"] for arm in arms]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
