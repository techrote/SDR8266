#!/usr/bin/env python3
"""Validate and summarize the paired v4.35 setup-only target calibration."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
PROFILE = (
    "s3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control"
)
IMAGE_SHA256 = "67E2C503CEC7E703130FAF057D2CDED338F375EE4425B4C15DF7FB7DA00D0016"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
REGISTERED_651 = "0x3c0ee0c0"
REGISTERED_652 = "0x3c0ee4fc"
EXPECTED_SPLIT_651 = [0, 1024, 28]
EXPECTED_SPLIT_652 = [4, 1024, 24]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def board_record(board_id: str) -> dict:
    base = EVIDENCE / f"s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-{board_id}" / "head-r1"
    runner_path = base / "fixed-target-prefix-run.json"
    uart_path = base / "fixed-target-prefix-run.uart.jsonl"
    session_path = base / "session-summary.json"
    flash_path = base / "candidate-flash.json"
    restore_path = base / "restore-baseline.json"
    for path in (runner_path, uart_path, session_path, flash_path, restore_path):
        if not path.is_file():
            raise ValueError(f"missing setup-only artifact for {board_id}: {path}")

    run = read_json(runner_path)
    session = read_json(session_path)
    flash = read_json(flash_path)
    restore = read_json(restore_path)
    target = run.get("live_target_validation")
    if not isinstance(target, dict):
        raise ValueError(f"{board_id} lacks live target validation")
    checks = {
        "runner_schema": run.get("schema") == "s3-psram-op651-runtime-history-tx-return-rx-fifo-1752/1",
        "profile": run.get("profile") == PROFILE,
        "candidate_image": run.get("image_sha256") == IMAGE_SHA256,
        "setup_only": run.get("setup_only_requested") is True,
        "setup_only_result": run.get("result") == "SETUP_ONLY_LAYOUT_VALIDATED",
        "pre_dma_reject": run.get("device_completion_result") == "PRE_DMA_SETUP_ONLY_REJECTED",
        "zero_dma_trials": run.get("trials") == [],
        "radio_off_before": isinstance(run.get("safeinfo_before"), str) and "radio=off" in run["safeinfo_before"],
        "radio_off_after": isinstance(run.get("safeinfo_after"), str) and "radio=off" in run["safeinfo_after"],
        "session_board": session.get("board_id") == board_id,
        "candidate_flash": session.get("candidate_flash_result") == "PASS" and flash.get("result") == "PASS",
        "restore": session.get("restore_result") == "PASS" and restore.get("result") == "PASS",
        "restore_radio_off": session.get("restore_radio_off_verified") is True,
        "baseline_image": session.get("restore_image_sha256", "").upper() == BASELINE_SHA256,
        "registered_target": target.get("registered_operation_651_address") == REGISTERED_651 and
                             target.get("registered_operation_652_address") == REGISTERED_652,
        "observed_target": target.get("observed_operation_651_address") == REGISTERED_651 and
                           target.get("observed_operation_652_address") == REGISTERED_652 and
                           target.get("operation_652_matches_registered_target") is True,
        "mapped_base_agreement": target.get("mapped_base_address") == run.get("setup", {}).get(
            "mapped_trial_1_destination_base_address"),
        "geometry": target.get("operation_651_rx_split") == EXPECTED_SPLIT_651 and
                    target.get("operation_652_rx_split") == EXPECTED_SPLIT_652 and
                    target.get("gap_before_operation_652_bytes") == 32,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"{board_id} setup-only calibration failed checks: {failed}")
    return {
        "board_id": board_id,
        "port": run.get("port"),
        "candidate_image_sha256": run["image_sha256"],
        "mapped_base_address": target["mapped_base_address"],
        "operation_651_address": target["observed_operation_651_address"],
        "operation_652_address": target["observed_operation_652_address"],
        "operation_651_rx_split": target["operation_651_rx_split"],
        "operation_652_rx_split": target["operation_652_rx_split"],
        "gap_before_operation_652_bytes": target["gap_before_operation_652_bytes"],
        "dma_trials": 0,
        "candidate_flash_result": flash["result"],
        "restore_result": restore["result"],
        "restore_radio_off_verified": session["restore_radio_off_verified"],
        "safeinfo_before": run["safeinfo_before"],
        "safeinfo_after": run["safeinfo_after"],
        "artifacts": {
            "runner_receipt": runner_path.relative_to(ROOT).as_posix(),
            "runner_receipt_sha256": sha256(runner_path),
            "uart_transcript": uart_path.relative_to(ROOT).as_posix(),
            "uart_transcript_sha256": sha256(uart_path),
            "session_summary": session_path.relative_to(ROOT).as_posix(),
            "session_summary_sha256": sha256(session_path),
            "candidate_flash_receipt": flash_path.relative_to(ROOT).as_posix(),
            "candidate_flash_receipt_sha256": sha256(flash_path),
            "restore_receipt": restore_path.relative_to(ROOT).as_posix(),
            "restore_receipt_sha256": sha256(restore_path),
        },
        "checks": checks,
    }


def build_receipt() -> dict:
    boards = [board_record("S3-A"), board_record("S3-B")]
    if boards[0]["mapped_base_address"] != boards[1]["mapped_base_address"]:
        raise ValueError("S3-A and S3-B setup-only mapped bases differ")
    if boards[0]["candidate_image_sha256"] != boards[1]["candidate_image_sha256"]:
        raise ValueError("paired setup-only runs used different candidate images")
    return {
        "schema": "sdr8266.s3-v435-target-calibration/1",
        "result": "SETUP_ONLY_TARGET_MATCH_CONFIRMED",
        "classification": "physical setup-only measurement; no GDMA prefix trial",
        "candidate_profile": PROFILE,
        "candidate_image_sha256": IMAGE_SHA256,
        "restore_image_sha256": BASELINE_SHA256,
        "radio_scope": "radio disabled; setup/layout inspection only; deliberate GO rejection; zero DMA trials",
        "target_validation": {
            "registered_operation_651_address": REGISTERED_651,
            "registered_operation_652_address": REGISTERED_652,
            "observed_mapped_base_on_both_boards": boards[0]["mapped_base_address"],
            "operation_651_rx_split": EXPECTED_SPLIT_651,
            "operation_652_rx_split": EXPECTED_SPLIT_652,
            "gap_before_operation_652_bytes": 32,
            "cross_board_geometry_match": True,
            "target_match": True,
            "dma_started": False,
        },
        "boards": boards,
        "interpretation": (
            "The inherited v4.34 operation-652 target is valid for the v4.35 image on both enrolled boards. "
            "This calibration establishes matching setup geometry only; it provides no DMA completion or integrity evidence."
        ),
    }


def render_markdown(receipt: dict) -> str:
    rows = []
    for board in receipt["boards"]:
        rows.append(
            f"| {board['board_id']} | {board['port']} | `{board['mapped_base_address']}` | "
            f"`{board['operation_651_address']}` | `{board['operation_652_address']}` | "
            f"{board['dma_trials']} | {board['restore_result']} / radio off |"
        )
    target = receipt["target_validation"]
    return f"""# v4.35 setup-only target calibration

Result: **{receipt['result']}**. Candidate image SHA-256: `{receipt['candidate_image_sha256']}`.

| Board | Port | Mapped base | Operation 651 | Operation 652 | DMA trials | Restore |
|---|---|---:|---:|---:|---:|---|
{chr(10).join(rows)}

Both boards reported operation-651 split `{target['operation_651_rx_split']}`, operation-652 split
`{target['operation_652_rx_split']}`, and a {target['gap_before_operation_652_bytes']}-byte gap. The host withheld
the valid GO command and deliberately rejected it after layout validation. No GDMA prefix trials ran.
Both candidate apps were restored to the enrolled IQTEL2 image and radio-off state was verified.

Interpretation: {receipt['interpretation']}
"""


def main() -> int:
    receipt = build_receipt()
    base = EVIDENCE / "s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-target-calibration"
    base.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(render_markdown(receipt), encoding="utf-8")
    print(base.with_suffix(".md"))
    print(json.dumps({"result": receipt["result"], "boards": len(receipt["boards"])}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
