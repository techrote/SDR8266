#!/usr/bin/env python3
"""Validate and summarize the two counterbalanced v4.0 S3-B canary pairs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "C9AE37E4384648C7770079AD2644114222FA660001C42545F8915F5231DD2BDA"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
CANARY_CRC32 = "F45CB9A4"
COPY_CRC32 = "76505282"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def load(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def arm_record(name: str, path: Path, *, selected: str, expected_result: str,
               revalidated: bool = False) -> dict:
    files = {
        "run": path / ("copy-benchmark-revalidated.json" if revalidated else "copy-benchmark.json"),
        "uart": path / "copy-benchmark.uart.jsonl",
        "firmware": path / "firmware.bin",
        "build": path / "build-receipt.json",
        "flash": path / "flash-copybench-S3-B.json",
        "restore": path / "restore-S3-B-baseline.json",
    }
    missing = [key for key, value in files.items() if not value.is_file()]
    if missing:
        raise FileNotFoundError(f"{name} is missing: {', '.join(missing)}")

    run = load(files["run"])
    build = load(files["build"])
    flash = load(files["flash"])
    restore = load(files["restore"])
    image_hash = sha256(files["firmware"])
    if image_hash != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256:
        raise ValueError(f"{name} does not use the pinned v4.0.0 image")
    if (build.get("radio_initialization") != "absent" or
            build.get("profile") != (
                "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-"
                "source1-rotate8-origin24-boundary-internal-canary-control")):
        raise ValueError(f"{name} build receipt is not the radio-off v4.0 profile")
    if (flash.get("result") != "PASS" or flash.get("board_id") != "S3-B" or
            flash.get("port") != "COM27" or flash.get("image_sha256") != IMAGE_SHA256 or
            flash.get("post_flash_status_verified") is not True or
            flash.get("safeinfo_reply") != SAFEINFO):
        raise ValueError(f"{name} candidate install did not verify on enrolled S3-B")
    if (restore.get("result") != "PASS" or restore.get("board_id") != "S3-B" or
            restore.get("port") != "COM27" or restore.get("image_sha256") != BASELINE_SHA256 or
            restore.get("post_flash_status_verified") is not True or
            restore.get("safeinfo_reply") != SAFEINFO):
        raise ValueError(f"{name} did not restore the radio-off IQTEL2 baseline")
    if run.get("selected_reset_channel") != selected or run.get("result") != expected_result:
        raise ValueError(f"{name} has an unexpected reset arm or disposition")

    canaries = run.get("boundary_internal_canaries", [])
    if revalidated:
        if run.get("post_reset_internal_canary") != "PASS":
            raise ValueError(f"{name} revalidated receipt lacks a passing canary")
        canary_summary = {
            "result": run["post_reset_internal_canary"],
            "crc32": run["post_reset_internal_canary_crc32"],
        }
        mapped_result = run.get("mapped_followup")
        mapped_attempt = run.get("mapped_timeout_global_start_attempt")
        mapped_operation = run.get("mapped_timeout_operation_index")
    else:
        if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
                canaries[0].get("bytes") != 1052 or
                canaries[0].get("actual_crc32") != CANARY_CRC32 or
                canaries[0].get("expected_crc32") != CANARY_CRC32 or
                canaries[0].get("data_errors") != 0 or
                canaries[0].get("radio_initialized") is not False):
            raise ValueError(f"{name} lacks the exact passing internal-memory canary")
        canary_summary = {
            "result": "PASS", "crc32": canaries[0]["actual_crc32"],
            "submit_cycles": canaries[0].get("submit_cycles"),
        }
        if selected == "RX":
            trials = run.get("trials", [])
            if (len(trials) != 2 or trials[1].get("result") != "PASS" or
                    trials[1].get("operations") != 1755 or
                    trials[1].get("actual_crc32") != COPY_CRC32 or
                    trials[1].get("expected_crc32") != COPY_CRC32 or
                    trials[1].get("data_errors") != 0 or
                    trials[1].get("guards_ok") is not True or
                    run.get("copy_integrity_result") != "PASS" or
                    run.get("experiment_outcome") != "BOUNDARY_SELECTIVE_RESET_EPOCH_COMPLETED"):
                raise ValueError(f"{name} lacks a verified 1,755-copy mapped epoch")
            mapped_result, mapped_attempt, mapped_operation = "PASS", None, None
        else:
            timeout = run.get("expected_boundary_timeout_record")
            if (not isinstance(timeout, dict) or timeout.get("operation_index") != 655 or
                    run.get("boundary_reset_timeout_attempt") != 1756 or
                    run.get("experiment_outcome") != "BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1756" or
                    run.get("copy_integrity_result") != "INCONCLUSIVE"):
                raise ValueError(f"{name} lacks the registered first mapped-copy timeout")
            mapped_result, mapped_attempt, mapped_operation = "TIMEOUT", 1756, 655

    if revalidated and (mapped_result != "TIMEOUT" or mapped_attempt != 1756 or mapped_operation != 655):
        raise ValueError(f"{name} revalidation does not describe the registered TX timeout")

    original_hash = sha256(path / "copy-benchmark.json")
    if revalidated:
        validation = run
        inputs = validation.get("input_sha256")
        expected_inputs = {
            "original_receipt": original_hash,
            "uart_log": sha256(files["uart"]),
            "firmware": image_hash,
            "build_receipt": sha256(files["build"]),
            "candidate_flash": sha256(files["flash"]),
            "baseline_restore": sha256(files["restore"]),
        }
        if inputs != expected_inputs:
            raise ValueError(f"{name} revalidation receipt no longer matches its preserved source evidence")

    return {
        "arm": selected,
        "result": expected_result,
        "post_reset_internal_canary": canary_summary,
        "mapped_followup": mapped_result,
        "mapped_timeout_global_start_attempt": mapped_attempt,
        "mapped_timeout_operation_index": mapped_operation,
        "baseline_copy_crc32": COPY_CRC32,
        "candidate_sha256": image_hash,
        "baseline_restore": "PASS_RADIO_OFF",
        "evidence": {
            "directory": path.relative_to(ROOT).as_posix(),
            "copy_benchmark_sha256": original_hash,
            "uart_jsonl_sha256": sha256(files["uart"]),
            "candidate_flash_sha256": sha256(files["flash"]),
            "baseline_restore_sha256": sha256(files["restore"]),
            "revalidated_receipt_sha256": sha256(files["run"]) if revalidated else None,
        },
    }


def build_summary() -> dict:
    first = [
        arm_record(
            "pair1-TX", AUX / (
                "s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-"
                "v4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
                "boundary-internal-canary-TX-control"),
            selected="TX", expected_result="INCONCLUSIVE", revalidated=True),
        arm_record(
            "pair1-RX", AUX / (
                "s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-"
                "v4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
                "boundary-internal-canary-RX-control"),
            selected="RX", expected_result="PASS"),
    ]
    pair2_root = AUX / "s3-psram-copybench-20261202-v4.0.0-counterbalanced-pair-2"
    second = [
        arm_record("pair2-RX", pair2_root / "boundary-selective-reset-RX",
                   selected="RX", expected_result="PASS"),
        arm_record("pair2-TX", pair2_root / "boundary-selective-reset-TX",
                   selected="TX", expected_result="INCONCLUSIVE"),
    ]
    return {
        "schema": "s3-psram-v4-counterbalanced-pair-summary/1",
        "comparison_disposition": "REPEATED_ARM_ASSOCIATION_ON_ONE_BOARD",
        "board_id": "S3-B",
        "port": "COM27",
        "candidate_image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_initialization": "absent",
        "rf_commands": [],
        "orders": [["TX", "RX"], ["RX", "TX"]],
        "pairs": [first, second],
        "interpretation": (
            "Both RX-selected-reset arms passed the same 1,755-operation mapped epoch; "
            "both TX-selected-reset arms passed the internal canary and timed out at "
            "mapped operation 655 / global attempt 1,756. Reversal of arm order repeats "
            "the direction-associated difference, reducing a pure order-effect explanation. "
            "This remains one S3-B specimen with two arms per selection and does not establish "
            "causality or generalize to other boards."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=AUX / "s3-psram-copybench-20261202-v4.0.0-paired-comparison.json")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite prior comparison evidence: {output}")
    summary = build_summary()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "comparison_disposition": summary["comparison_disposition"],
        "orders": summary["orders"],
        "RX": ["PASS", "PASS"],
        "TX": ["INCONCLUSIVE", "INCONCLUSIVE"],
        "output": output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
