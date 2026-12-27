#!/usr/bin/env python3
"""Validate the v4.7 S3-B reset-order pair and compare it with v4.6."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
RUN_ROOT = AUX / "s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02"
PROFILE = (
    "s3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift32-control"
)
IMAGE_SHA256 = "24AF17596ED5B75847132367C13E49720F6DC3DCFE8568AB364589AF74003E6F"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
EXPECTED_TIMEOUT = {
    "trial": 1,
    "operation_index": 2410,
    "destination_slot": 215,
    "src_offset": 21040,
    "dst_offset": 233060,
    "dst_address": "0x3C0696DC",
    "dst_phase_mod32": 28,
    "bytes": 1052,
    "application_callbacks": 3510,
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


def validate_arm(order: str) -> dict:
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
        raise FileNotFoundError(f"v4.7 {order} arm is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (sha256(files["firmware"]) != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != IDF_COMMIT or
            build.get("target") != "esp32s3" or build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"v4.7 {order}: image or pinned build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3511" or
            run.get("expected_boundary_timeout") is not True or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or run.get("errors") != [] or
            run.get("dual_reset_order") != order or
            run.get("selected_reset_channel") != order.split("-")[0] or
            run.get("firmware_info", {}).get("profile") != PROFILE or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 3 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes") != 32 or
            run.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.7 {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 3 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            setup.get("post_canary_destination_base_shift_bytes") != 32 or
            setup.get("destination_base_shift_scope") != "mapped_trial_1_only"):
        raise ValueError(f"v4.7 {order}: setup does not match the registered configuration")

    channels = order.split("-")
    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"v4.7 {order}: expected two guarded reset records")
    for step, (record, channel) in enumerate(zip(resets, channels), 1):
        if (record.get("result") != "PASS" or record.get("reset_sequence_step") != step or
                record.get("reset_sequence_order") != order or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != (1 if channel == "RX" else 2) or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("dma_may_be_active_before") is not False or
                record.get("dma_may_be_active_after") is not False or
                record.get("radio_initialized") is not False):
            raise ValueError(f"v4.7 {order}: guarded reset {step} failed")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or canaries[0].get("actual_crc32") != "F45CB9A4" or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("selected_reset_channel") != channels[1] or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"v4.7 {order}: internal-memory canary did not pass")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    if len(snapshots) != 4:
        raise ValueError(f"v4.7 {order}: expected four guarded reset hardware snapshots")
    for snapshot, stage in zip(snapshots, ("before_step1", "after_step1", "before_step2", "after_step2")):
        if (snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or snapshot.get("rx_link_parked") != 1 or
                snapshot.get("tx_link_parked") != 1 or snapshot.get("radio_initialized") is not False):
            raise ValueError(f"v4.7 {order}: reset guard snapshot {stage} failed")

    boundaries = run.get("boundary_snapshots", [])
    if len(boundaries) != 2:
        raise ValueError(f"v4.7 {order}: expected two planned boundary snapshots")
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
            raise ValueError(f"v4.7 {order}: boundary snapshot at attempt {attempt} failed")

    if run.get("device_event_order") != [
        "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
        "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3511",
    ]:
        raise ValueError(f"v4.7 {order}: device event order mismatch")

    baseline = run.get("trials", [{}])[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("expected_crc32") != "76505282" or
            baseline.get("actual_crc32") != "76505282" or baseline.get("data_errors") != 0 or
            baseline.get("guards_ok") is not True):
        raise ValueError(f"v4.7 {order}: common baseline copy failed")

    timeout = run.get("expected_boundary_timeout_record", {})
    if any(timeout.get(key) != value for key, value in EXPECTED_TIMEOUT.items()):
        raise ValueError(f"v4.7 {order}: timeout differs from the preregistered slot-following signature")
    gdma = timeout.get("gdma_snapshot", {})
    if (gdma.get("rx_start_attempt_count") != 3511 or gdma.get("tx_start_attempt_count") != 3511 or
            gdma.get("rx_normal_eof_count") != 3510 or gdma.get("tx_eof_count") != 3510 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"v4.7 {order}: timeout GDMA snapshot mismatch")
    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in EXPECTED_TIMEOUT.items()):
        raise ValueError(f"v4.7 {order}: raw UART timeout differs from the preregistered signature")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, BASELINE_SHA256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("chip") != "ESP32-S3" or
                receipt.get("flash_bytes") != 4194304 or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or receipt.get("backup_performed") is not False):
            raise ValueError(f"v4.7 {order}: install or baseline restore receipt failed")

    return {
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "expected_timeout_signature_matched": True,
        "mapped_copy_integrity": "INCONCLUSIVE",
        "timeout": {
            "global_start_attempt": 3511,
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
    import compare_v460_destination_rotate2 as v460

    v460_arms = [v460.validate_arm("TX-RX"), v460.validate_arm("RX-TX")]
    arms = [validate_arm("TX-RX"), validate_arm("RX-TX")]
    if arms[0]["timeout"] != arms[1]["timeout"]:
        raise ValueError("v4.7 timeout differs between reset orders")

    prior = v460_arms[0]["timeout"]
    current = arms[0]["timeout"]
    if (current["destination_slot"] != prior["destination_slot"] or
            current["destination_offset_bytes"] != prior["destination_offset_bytes"] or
            current["destination_address"] != prior["destination_address"] or
            current["destination_phase_mod32"] != prior["destination_phase_mod32"] or
            current["trial_operation_index"] != prior["trial_operation_index"] - 1 or
            current["source_offset_bytes"] != prior["source_offset_bytes"] - 1052):
        raise ValueError("v4.7 differs from the preregistered slot-following contrast against v4.6")

    tool = Path(__file__).resolve()
    v460_tool = Path(v460.__file__).resolve()
    receipt = {
        "schema": "s3-psram-v470-rotate3-base-shift32-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF activity",
        "question": "With the v4.6 +32-byte destination base shift held constant, does changing post-canary rotation from two to three slots keep the timeout tied to the same destination address/slot or to operation/source age?",
        "finding": (
            "Both v4.7 reset orders timed out at destination slot 215 and the same destination address, offset, and modulo-32 phase as v4.6, "
            "but one mapped operation and one 1,052-byte source payload earlier. This matches the preregistered slot-following signature "
            "and rejects the tested fixed operation/source-age signature for this profile. The mapped copy did not complete, so integrity "
            "is INCONCLUSIVE and the GDMA/PSRAM mechanism remains unestablished. Slot, source payload, destination phase, and absolute "
            "destination address are not all independently varied by this pair."
        ),
        "configuration": {
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 32,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
        },
        "preregistered_discriminator": {
            "slot_following": {
                "operation_index": 2410,
                "global_start_attempt": 3511,
                "destination_slot": 215,
                "source_offset_bytes": 21040,
                "destination_offset_bytes": 233060,
                "destination_address": "0x3C0696DC",
                "destination_phase_mod32": 28,
                "application_callbacks": 3510,
            },
            "operation_source_age_following": {
                "operation_index": 2411,
                "global_start_attempt": 3512,
                "destination_slot": 216,
                "source_offset_bytes": 22092,
                "destination_offset_bytes": 234144,
                "destination_address": "0x3C069B18",
                "destination_phase_mod32": 24,
                "application_callbacks": 3511,
            },
            "observed": "slot_following",
        },
        "v46_comparison": {
            "same_destination_slot_address_offset_and_phase": True,
            "v47_operation_delta": -1,
            "v47_source_offset_delta_bytes": -1052,
            "validated_v46_arms": v460_arms,
        },
        "same_v47_timeout_signature_across_reset_orders": True,
        "interpretation_limit": (
            "The timeout follows the same logical destination slot and absolute address in the observed rotation pair, while source payload and "
            "operation age change. Since address and phase remain tied together here, this does not distinguish an address-specific failure "
            "from a destination phase/alignment interaction, nor from other state correlated with that slot."
        ),
        "comparison_tool": {
            "path": tool.relative_to(ROOT).as_posix(),
            "sha256": sha256(tool),
            "v460_tool_path": v460_tool.relative_to(ROOT).as_posix(),
            "v460_tool_sha256": sha256(v460_tool),
        },
        "arms": arms,
    }
    output = RUN_ROOT / "rotation-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": output.relative_to(ROOT).as_posix(), "result": receipt["result"],
                      "observed": receipt["preregistered_discriminator"]["observed"],
                      "reset_orders": [arm["reset_order"] for arm in arms]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
