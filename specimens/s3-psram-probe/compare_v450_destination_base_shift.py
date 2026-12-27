#!/usr/bin/env python3
"""Hash-bind and compare the v4.5 +32-byte destination-base shift runs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
V441 = (
    AUX
    / "s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control-txrx"
    / "dual-reset-order-TX-RX"
)
V450_ROOT = AUX / "s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02"
ARMS = (
    ("v4.4.1 TX-RX control", V441, "v4.4.1", "TX-RX", 0, "0x3C0696BC"),
    (
        "v4.5.0 TX-RX +32-byte shift",
        V450_ROOT / "dual-reset-order-TX-RX",
        "v4.5.0",
        "TX-RX",
        32,
        "0x3C0696DC",
    ),
    (
        "v4.5.0 RX-TX +32-byte shift",
        AUX
        / "s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt03"
        / "dual-reset-order-RX-TX",
        "v4.5.0",
        "RX-TX",
        32,
        "0x3C0696DC",
    ),
)
PROFILE_SHA = {
    "v4.4.1": "B492AEF74E6EFFB18094B6C6F0AE4CE221E770F08CAA9C94ADACBE5F65E1C558",
    "v4.5.0": "20BE42D319EC02627293ADF826BBF5B3A58181B632B6C1DCCAF52ACAAEC44173",
}
PROFILE_NAME = {
    "v4.4.1": (
        "s3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-"
        "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
        "post-canary-destination-rotate1-control"
    ),
    "v4.5.0": (
        "s3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-"
        "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
        "post-canary-destination-base-shift32-control"
    ),
}
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def uart_timeout(path: Path) -> dict:
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        envelope = json.loads(raw)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if not isinstance(line, str) or not line.startswith("MCOPY "):
            continue
        event = json.loads(line[6:])
        if event.get("type") == "error" and event.get("stage") == "dma_completion_timeout":
            return event
    raise ValueError(f"no raw UART DMA timeout found in {path}")


def validate_arm(label: str, directory: Path, version: str, order: str,
                 shift: int, expected_address: str) -> dict:
    board = "S3-B"
    port = "COM27"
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
        raise FileNotFoundError(f"{label} is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    image_sha = PROFILE_SHA[version]
    if (sha256(files["firmware"]) != image_sha or build.get("sha256") != image_sha or
            build.get("profile") != PROFILE_NAME[version] or
            build.get("idf_commit") != IDF_COMMIT or build.get("target") != "esp32s3" or
            build.get("psram_mode") != "quad" or build.get("psram_clock_mhz") != 40 or
            build.get("radio_initialization") != "absent" or
            run.get("build_receipt_sha256") != sha256(files["build"])):
        raise ValueError(f"{label}: candidate image or pinned build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("dual_reset_order") != order or run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3513" or
            run.get("expected_boundary_timeout") is not True or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            run.get("errors") not in ([], None) or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("firmware_info", {}).get("profile") != PROFILE_NAME[version] or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            run.get("post_reset_destination_rotation") != 1 or
            run.get("destination_rotation_scope") != "post_canary_only" or
            run.get("post_canary_destination_base_shift_bytes", 0) != shift or
            (shift == 32 and run.get("destination_base_shift_scope") != "mapped_trial_1_only")):
        raise ValueError(f"{label}: run identity, configuration, disposition, or radio-off check failed")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854]):
        raise ValueError(f"{label}: setup does not match the registered 5,920-operation experiment")

    channels = order.split("-")
    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"{label}: expected two separately guarded reset records")
    for step, (record, channel) in enumerate(zip(resets, channels), 1):
        expected_mask = 1 if channel == "RX" else 2
        if (record.get("result") != "PASS" or record.get("reset_sequence_step") != step or
                record.get("reset_sequence_order") != order or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != expected_mask or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("dma_may_be_active_before") is not False or
                record.get("dma_may_be_active_after") is not False or
                record.get("radio_initialized") is not False):
            raise ValueError(f"{label}: reset {step} did not pass the guarded {channel} checks")

    canaries = run.get("boundary_internal_canaries", [])
    if isinstance(canaries, dict):
        canaries = [canaries]
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or
            canaries[0].get("actual_crc32") != "F45CB9A4" or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("selected_reset_channel") != channels[1] or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"{label}: internal-memory canary did not pass")

    reset_snapshots = run.get("boundary_reset_hw_snapshots", [])
    stages = ("before_step1", "after_step1", "before_step2", "after_step2")
    if len(reset_snapshots) != len(stages):
        raise ValueError(f"{label}: expected four parked-link reset snapshots")
    for snapshot, stage in zip(reset_snapshots, stages):
        if (snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or
                snapshot.get("rx_link_parked") != 1 or snapshot.get("tx_link_parked") != 1 or
                snapshot.get("radio_initialized") is not False):
            raise ValueError(f"{label}: reset hardware snapshot {stage} did not pass")

    boundaries = run.get("boundary_snapshots", [])
    if len(boundaries) != 2:
        raise ValueError(f"{label}: expected both planned boundary snapshots")
    for boundary, attempt, prior, operation in zip(
        boundaries, (1755, 2854), (1754, 2853), (655, 1753)
    ):
        gdma = boundary.get("gdma_snapshot", {})
        if (boundary.get("current_start_attempt") != attempt or
                boundary.get("global_prior_completions") != prior or
                boundary.get("operation_index") != operation or
                boundary.get("reset_sequence_order") != order or
                boundary.get("radio_initialized") is not False or
                gdma.get("snapshot_error") != 0 or gdma.get("fsm_state") != 1 or
                gdma.get("rx_link_parked") != 1 or gdma.get("tx_link_parked") != 1 or
                gdma.get("rx_descriptor_error_count") != 0 or
                gdma.get("tx_descriptor_error_count") != 0):
            raise ValueError(f"{label}: planned boundary snapshot at attempt {attempt} failed")

    if run.get("device_event_order") != [
        "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
        "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3513",
    ]:
        raise ValueError(f"{label}: device event order does not match the registered run")

    trial = run.get("trials", [{}])[0]
    if (trial.get("trial") != 0 or trial.get("result") != "PASS" or
            trial.get("operations") != 1099 or trial.get("expected_crc32") != "76505282" or
            trial.get("actual_crc32") != "76505282" or trial.get("data_errors") != 0 or
            trial.get("guards_ok") is not True):
        raise ValueError(f"{label}: baseline copy did not pass")

    timeout = run.get("expected_boundary_timeout_record", {})
    expected = {
        "trial": 1,
        "operation_index": 2412,
        "destination_slot": 215,
        "src_offset": 23144,
        "dst_offset": 233060,
        "dst_address": expected_address,
        "dst_phase_mod32": 28,
        "bytes": 1052,
        "application_callbacks": 3512,
    }
    if any(timeout.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{label}: mapped timeout signature differs from the registered result")
    gdma = timeout.get("gdma_snapshot", {})
    if (gdma.get("rx_start_attempt_count") != 3513 or
            gdma.get("tx_start_attempt_count") != 3513 or
            gdma.get("rx_normal_eof_count") != 3512 or gdma.get("tx_eof_count") != 3512 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or
            gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"{label}: timeout hardware snapshot differs from the recorded signature")

    raw = uart_timeout(files["uart"])
    if any(raw.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{label}: raw UART timeout does not match the run receipt")

    for receipt, expected_image in ((flashed, image_sha), (restored, BASELINE_SHA)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_image or
                receipt.get("safeinfo_reply") != SAFEINFO or
                receipt.get("backup_performed") is not False):
            raise ValueError(f"{label}: candidate install or baseline restore receipt failed")

    return {
        "label": label,
        "version": version,
        "board_id": board,
        "port": port,
        "reset_order": order,
        "destination_base_shift_bytes": shift,
        "baseline": {"result": "PASS", "operations": 1099, "crc32": "76505282"},
        "mapped_copy": "TIMEOUT",
        "result": "INCONCLUSIVE",
        "timeout": {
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
        },
        "restore": "PASS_RADIO_OFF",
        "firmware_sha256": image_sha,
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=V450_ROOT / "base-shift-comparison.json",
        help="comparison receipt output path",
    )
    args = parser.parse_args()

    records = [validate_arm(*arm) for arm in ARMS]
    control = records[0]["timeout"]
    shifted = records[1:]
    address_delta = int(shifted[0]["timeout"]["destination_address"], 16) - int(
        control["destination_address"], 16
    )
    if address_delta != 32:
        raise ValueError(f"expected measured +32-byte address delta, got {address_delta}")
    invariant_keys = (
        "trial_operation_index",
        "destination_slot",
        "source_offset_bytes",
        "destination_offset_bytes",
        "destination_phase_mod32",
    )
    if any(shifted_arm["timeout"][key] != control[key] for shifted_arm in shifted
           for key in invariant_keys):
        raise ValueError("v4.5 changed a mapped timeout invariant besides absolute destination address")
    if any(arm["timeout"] != shifted[0]["timeout"] for arm in shifted[1:]):
        raise ValueError("v4.5 timeout signature differs between reset orders")

    receipt = {
        "schema": "s3-psram-v450-base-shift-comparison/1",
        "result": "INCONCLUSIVE",
        "scope": "radio-disabled internal-source to quad-PSRAM memory-copy comparison; no RF capture or transmission",
        "question": "Does changing only the mapped-trial destination's absolute base by +32 bytes move or remove the repeated timeout?",
        "finding": (
            "The timeout persisted at the same trial operation, slot, relative destination offset, "
            "source offset, and phase modulo 32, while the absolute address moved by exactly +32 bytes. "
            "The shifted signature repeated in both reset orders on S3-B. This weakens the fixed-absolute-address "
            "explanation for this tested shift, but does not identify the underlying GDMA/PSRAM mechanism."
        ),
        "absolute_address_delta_bytes": address_delta,
        "same_mapped_signature_across_v450_reset_orders": True,
        "comparison_tool": {
            "path": Path(__file__).resolve().relative_to(ROOT).as_posix(),
            "sha256": sha256(Path(__file__).resolve()),
        },
        "arms": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "result": receipt["result"],
                      "address_delta_bytes": address_delta,
                      "reset_orders": [arm["reset_order"] for arm in shifted]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
