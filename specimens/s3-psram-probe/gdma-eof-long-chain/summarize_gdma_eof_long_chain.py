#!/usr/bin/env python3
"""Validate and summarize the paired radio-off long-chain GDMA capture."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
TERMINAL_POINTERS = (
    "event_descriptor_address",
    "in_suc_eof_des_addr",
    "in_state_low18",
    "in_dscr_bf0",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def file_record(repo_root: Path, path: Path) -> dict[str, str]:
    return {
        "path": path.resolve().relative_to(repo_root.resolve()).as_posix(),
        "sha256": sha256(path),
    }


def validate_preflight(path: Path, board: str, repo_root: Path) -> dict[str, Any]:
    receipt = load_json(path)
    require(receipt.get("board_id") == board, f"wrong board in {path}")
    require(receipt.get("port") == BOARD_PORTS[board], f"wrong port in {path}")
    require(receipt.get("chip") == "ESP32-S3", f"wrong chip in {path}")
    require(receipt.get("result") == "PASS_PREFLIGHT", f"preflight failed: {path}")
    require(receipt.get("pre_flash_status_verified") is True,
            f"baseline status not verified: {path}")
    require(receipt.get("image_sha256") == BASELINE_SHA256,
            f"unexpected preflight application: {path}")
    return file_record(repo_root, path)


def validate_board(attempt: Path, board: str, repo_root: Path,
                   image_sha256: str) -> dict[str, Any]:
    board_dir = attempt / board
    candidate_path = board_dir / f"candidate-flash-{board}.json"
    capture_path = board_dir / f"capture-{board}.json"
    restore_path = board_dir / f"restore-{board}.json"
    final_path = board_dir / f"final-preflight-{board}.json"
    candidate = load_json(candidate_path)
    capture = load_json(capture_path)
    restore = load_json(restore_path)
    final = load_json(final_path)

    for receipt, path in ((candidate, candidate_path), (capture, capture_path),
                          (restore, restore_path), (final, final_path)):
        require(receipt.get("board_id") == board, f"wrong board in {path}")
        require(receipt.get("port") == BOARD_PORTS[board], f"wrong port in {path}")
        require(receipt.get("chip") == "ESP32-S3", f"wrong chip in {path}")

    require(candidate.get("result") == "PASS", f"candidate install failed: {candidate_path}")
    require(candidate.get("image_sha256") == image_sha256,
            f"candidate image mismatch: {candidate_path}")
    require(candidate.get("app_offset") == "0x10000"
            and candidate.get("bootloader_partition_nvs_otp_writes") is False,
            f"candidate flash was not app-only: {candidate_path}")
    require(candidate.get("rom_identity_verified") is True
            and candidate.get("app_write_verified") is True
            and candidate.get("post_flash_status_verified") is True,
            f"candidate identity/write verification failed: {candidate_path}")

    require(capture.get("result") == "PASS", f"capture failed: {capture_path}")
    require(capture.get("radio_initialized") is False
            and capture.get("memory_domain") == "internal_sram",
            f"capture did not remain radio-off/internal-SRAM: {capture_path}")
    require(capture.get("rx_descriptor_count") == 16
            and capture.get("rx_descriptor_bytes") == 3072
            and capture.get("transfer_bytes") == 49152
            and capture.get("repeat_count_per_case") == 3,
            f"unexpected chain geometry: {capture_path}")
    runs = capture.get("runs")
    require(isinstance(runs, list) and len(runs) == 6,
            f"expected six captured trials: {capture_path}")

    run_rows: list[dict[str, Any]] = []
    for run in runs:
        trial = run.get("trial")
        expected = 1 if trial == "nonfinal" else 15 if trial == "final" else None
        require(expected is not None, f"unknown trial in {capture_path}")
        require(run.get("transfer_result") == "PASS" and run.get("result") == "PASS",
                f"transfer integrity failed in {capture_path}, run {run.get('sequence')}")
        require(run.get("expected_eof_descriptor_index") == expected,
                f"unexpected marked EOF descriptor in {capture_path}")
        require(run.get("geometry_ok") is True and run.get("link_shape_ok") is True,
                f"descriptor geometry validation failed in {capture_path}")
        completion = run.get("completion", {})
        require(completion.get("data_match") is True
                and completion.get("matching_bytes") == 49152
                and completion.get("expected_bytes") == 49152
                and completion.get("rx_done_count") == 16
                and completion.get("rx_eof_count") == 1
                and completion.get("rx_error_count") == 0
                and completion.get("tx_eof_count") == 1
                and completion.get("rx_owner_cpu_mask") == 0xFFFF
                and completion.get("rx_engine_idle") is True
                and completion.get("target_transfer_complete") is True
                and completion.get("await_timeout") is False,
                f"completion integrity checks failed in {capture_path}, run {run.get('sequence')}")

        pointers = run.get("pointer_to_known_descriptor_indices", {})
        pointer_indices = {
            name: pointers.get(name) for name in (
                "event_descriptor_address", "in_suc_eof_des_addr",
                "in_state_low18", "in_dscr", "in_dscr_bf0", "in_dscr_bf1",
            )
        }
        require(all(pointer_indices[name] == [15] for name in TERMINAL_POINTERS),
                f"callback terminal pointer pattern changed in {capture_path}")
        require(pointer_indices["in_dscr"] == [] and pointer_indices["in_dscr_bf1"] == [14],
                f"callback current/previous pointer pattern changed in {capture_path}")
        run_rows.append({
            "sequence": run["sequence"],
            "trial": trial,
            "expected_marked_eof_descriptor_index": expected,
            "transfer_integrity": "PASS",
            "callback_pointer_descriptor_indices": pointer_indices,
            "expected_mark_association_at_callback": (
                "MATCH" if expected == 15 else "MISMATCH"
            ),
            "matching_bytes": completion["matching_bytes"],
            "rx_done_count": completion["rx_done_count"],
            "rx_eof_count": completion["rx_eof_count"],
            "rx_error_count": completion["rx_error_count"],
            "rx_owner_cpu_mask": completion["rx_owner_cpu_mask"],
            "rx_engine_idle": completion["rx_engine_idle"],
        })

    require(sum(row["trial"] == "nonfinal" for row in run_rows) == 3
            and sum(row["trial"] == "final" for row in run_rows) == 3,
            f"unbalanced EOF cases in {capture_path}")

    require(restore.get("result") == "PASS"
            and restore.get("image_sha256") == BASELINE_SHA256
            and restore.get("app_offset") == "0x10000"
            and restore.get("rom_identity_verified") is True
            and restore.get("app_write_verified") is True
            and restore.get("post_flash_status_verified") is True
            and "radio=off" in restore.get("safeinfo_reply", ""),
            f"baseline restoration not verified: {restore_path}")
    require(final.get("result") == "PASS_PREFLIGHT"
            and final.get("pre_flash_status_verified") is True
            and final.get("image_sha256") == BASELINE_SHA256,
            f"final baseline preflight failed: {final_path}")

    return {
        "board_id": board,
        "port": BOARD_PORTS[board],
        "candidate_flash": "PASS",
        "physical_capture": "PASS",
        "radio_initialized": False,
        "restore": "PASS",
        "restored_application_sha256": BASELINE_SHA256,
        "radio_off_after_restore": True,
        "runs": run_rows,
        "receipts": [file_record(repo_root, path) for path in
                     (candidate_path, capture_path, restore_path, final_path)],
    }


def build_comparison(repo_root: Path = REPO_ROOT, attempt: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    attempt = (attempt or (repo_root / "evidence/physical/auxiliary/"
                           "s3-gdma-eof-long-chain-20261204/physical-attempt02")).resolve()
    build_path = repo_root / "specimens/s3-psram-probe/artifacts/"
    build_path = build_path / "s3-gdma-eof-long-chain-0.1.0.build.json"
    image_path = build_path.parent / "s3-gdma-eof-long-chain-0.1.0.bin"
    size_path = build_path.parent / "s3-gdma-eof-long-chain-0.1.0.size.txt"
    build = load_json(build_path)
    image_sha = sha256(image_path)
    require(build.get("schema") == "s3-gdma-eof-long-chain-build/1",
            "unexpected build receipt schema")
    require(build.get("image", {}).get("sha256") == image_sha,
            "firmware artifact does not match build receipt")
    require(build.get("image", {}).get("application_only") is True
            and build.get("image", {}).get("flash_offset") == "0x10000"
            and build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("psram_or_rf_path_in_source") is False,
            "build receipt violates probe scope")

    preflight_records = []
    for board in BOARD_PORTS:
        preflight_path = attempt / f"preflight-{board}.json"
        preflight_records.append(validate_preflight(preflight_path, board, repo_root))

    board_results = [validate_board(attempt, board, repo_root, image_sha)
                     for board in BOARD_PORTS]
    signatures = [
        [(run["trial"], run["expected_marked_eof_descriptor_index"],
          run["callback_pointer_descriptor_indices"], run["transfer_integrity"])
         for run in board["runs"]]
        for board in board_results
    ]
    require(signatures[0] == signatures[1], "S3-A/S3-B run outcomes differ")

    attempt01 = repo_root / "evidence/physical/auxiliary/"
    attempt01 = attempt01 / "s3-gdma-eof-long-chain-20261204/physical-attempt01"
    not_run_records = []
    for board in BOARD_PORTS:
        board_dir = attempt01 / board
        path = board_dir / f"capture-{board}.json"
        candidate_path = board_dir / f"candidate-flash-{board}.json"
        restore_path = board_dir / f"restore-{board}.json"
        final_path = board_dir / f"final-preflight-{board}.json"
        receipt = load_json(path)
        candidate = load_json(candidate_path)
        restore = load_json(restore_path)
        final = load_json(final_path)
        require(receipt.get("result") == "NOT-RUN"
                and receipt.get("physical_trial_count") == 0
                and receipt.get("runs", [{}])[0].get("device_reply") == "ERR unsupported_command",
                f"attempt01 is not the documented pre-trial command rejection: {path}")
        require(candidate.get("result") == "PASS"
                and candidate.get("image_sha256") == image_sha
                and candidate.get("app_offset") == "0x10000"
                and candidate.get("bootloader_partition_nvs_otp_writes") is False,
                f"attempt01 candidate install receipt failed: {candidate_path}")
        require(restore.get("result") == "PASS"
                and restore.get("image_sha256") == BASELINE_SHA256
                and restore.get("post_flash_status_verified") is True
                and "radio=off" in restore.get("safeinfo_reply", ""),
                f"attempt01 baseline restoration failed: {restore_path}")
        require(final.get("result") == "PASS_PREFLIGHT"
                and final.get("pre_flash_status_verified") is True
                and final.get("image_sha256") == BASELINE_SHA256,
                f"attempt01 final baseline preflight failed: {final_path}")
        not_run_records.append({
            "board_id": board,
            "result": "NOT-RUN",
            "physical_trial_count": 0,
            "reason": receipt["runs"][0]["reason"],
            "receipts": [file_record(repo_root, receipt_path) for receipt_path in
                         (candidate_path, path, restore_path, final_path)],
        })

    return {
        "schema": "s3-gdma-eof-long-chain-comparison/1",
        "result": "PASS_TRANSFER_AND_RESTORATION; INCONCLUSIVE_EOF_EDGE_ASSOCIATION",
        "created_utc": "2026-12-04",
        "attempt01": {
            "disposition": "NOT-RUN",
            "reason": "The host command used RUN EARLY; the firmware rejected it before any GDMA transfer.",
            "boards": not_run_records,
        },
        "firmware": {
            "profile": build["profile"],
            "artifact": file_record(repo_root, image_path),
            "build_receipt": file_record(repo_root, build_path),
            "size_report": file_record(repo_root, size_path),
            "idf_version": build["idf"]["version"],
            "idf_base_commit": build["idf"]["base_commit"],
            "gdma_patch_sha256": build["idf"]["instrumentation_patch_sha256"],
            "radio_initialization_in_source": False,
            "psram_or_rf_path_in_source": False,
            "static_diram_bytes": build["build"]["size_report"]["diram"]["used_bytes"],
            "static_diram_remaining_bytes": build["build"]["size_report"]["diram"]["remaining_bytes"],
            "static_iram_bytes": build["build"]["size_report"]["iram"]["used_bytes"],
        },
        "campaign": {
            "input_directory": attempt.resolve().relative_to(repo_root).as_posix(),
            "rx_descriptor_count": 16,
            "rx_descriptor_bytes": 3072,
            "transfer_bytes": 49152,
            "radio_initialized": False,
            "memory_domain": "internal_sram",
            "preflight_receipts": preflight_records,
            "boards": board_results,
            "paired_run_signatures_identical": True,
        },
        "aggregate": {
            "physical_trials": 12,
            "transfer_integrity_pass": 12,
            "nonfinal_marked_trials": 6,
            "nonfinal_callback_terminal_pointer_mismatches": 6,
            "final_marked_trials": 6,
            "final_callback_terminal_pointer_matches": 6,
            "restorations_pass": 2,
            "final_radio_off_preflights_pass": 2,
        },
        "interpretation": (
            "For a non-final suc_eof mark at RX descriptor 1, the transfer completed all "
            "16 descriptors by the post-run integrity check, while the EOF callback captured "
            "the event address, suc_eof register, "
            "IN_STATE low18, and BF0 at terminal descriptor 15; BF1 mapped descriptor 14. "
            "The terminal-EOF controls showed the same callback pointer pattern. This demonstrates "
            "the pointer association at callback delivery, but the post-run completion check does "
            "not time full-chain completion relative to that callback. The capture does not "
            "determine the hardware pointer values at the EOF edge or generalize register semantics."
        ),
        "limitations": [
            "AHB-GDMA memory-to-memory only; all source, destination, and descriptors were internal SRAM.",
            "No PSRAM, Wi-Fi/PHY, RF receive, or RF transmit path was used.",
            "The callback ISR samples MMIO after dispatch begins; the sample is not atomic at the hardware EOF edge.",
            "The controlled long transfer may let the engine advance to the chain end before callback observation.",
            "This result does not explain the separate mapped-PSRAM timeout or qualify PSRAM bandwidth.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Paired long-chain GDMA EOF callback observation — 2026-12-04",
        "",
        f"**Disposition:** `{report['result']}`.",
        "",
        "The host-command mismatch in attempt01 was **NOT-RUN**: the target rejected `RUN EARLY` before starting a transfer. Attempt02 ran six trials on each enrolled S3.",
        "",
        "| Board | Port | Non-final mark at descriptor 1 | Terminal mark at descriptor 15 | Candidate / restore |",
        "|---|---|---|---|---|",
    ]
    for board in report["campaign"]["boards"]:
        nonfinal = [run for run in board["runs"] if run["trial"] == "nonfinal"]
        final = [run for run in board["runs"] if run["trial"] == "final"]
        lines.append(
            f"| {board['board_id']} | {board['port']} | "
            f"{sum(run['transfer_integrity'] == 'PASS' for run in nonfinal)}/3 transfer PASS; "
            f"{sum(run['expected_mark_association_at_callback'] == 'MISMATCH' for run in nonfinal)}/3 callback pointers at descriptor 15 | "
            f"{sum(run['transfer_integrity'] == 'PASS' for run in final)}/3 transfer PASS; "
            f"{sum(run['expected_mark_association_at_callback'] == 'MATCH' for run in final)}/3 callback pointers at descriptor 15 | "
            f"PASS / PASS, radio off |"
        )
    lines.extend([
        "",
        "Each run copied 49,152/49,152 patterned bytes through 16 × 3,072-byte internal-SRAM RX descriptors, returned owner mask `0xFFFF`, reported 16 RX_DONE, one RX EOF, one TX EOF, zero RX errors, and RX idle. The board run signatures matched exactly.",
        "",
        "The callback-time event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 mapped to terminal descriptor 15 in all 12 trials; BF1 mapped to descriptor 14. In the six non-final-mark trials, the configured EOF mark was descriptor 1. This is a mismatch at callback delivery, not a failed memory transfer.",
        "",
        "The ISR reads these registers after dispatch begins, not atomically at the hardware EOF edge. Full-chain content and descriptor completion are verified separately in the post-run result; that result does not time completion relative to the callback snapshot. The capture cannot decide whether the terminal mapping reflects rapid progress between interrupt assertion and observation or register-specific behavior. It does not establish general pointer semantics or explain the independent PSRAM timeout.",
        "",
        f"Candidate image SHA-256: `{report['firmware']['artifact']['sha256']}`. Build receipt: `{report['firmware']['build_receipt']['sha256']}`. Both boards passed app-only restoration to IQTEL2 `{BASELINE_SHA256}` and final radio-off preflight.",
        "",
        "## Inputs",
        "",
    ])
    inputs = report["firmware"]
    for label in ("artifact", "build_receipt", "size_report"):
        item = inputs[label]
        lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    for board in report["campaign"]["boards"]:
        for item in board["receipts"]:
            lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    for item in report["campaign"]["preflight_receipts"]:
        lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    for board in report["attempt01"]["boards"]:
        for item in board["receipts"]:
            lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}` (NOT-RUN attempt)")
    lines.extend(["", "No RF, Wi-Fi/PHY, or PSRAM path was used.", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, help="attempt02 evidence directory")
    parser.add_argument("--output-dir", type=Path, help="defaults to the attempt directory")
    args = parser.parse_args()
    report = build_comparison(REPO_ROOT, args.attempt)
    output_arg = args.output_dir or Path(report["campaign"]["input_directory"])
    output_dir = output_arg if output_arg.is_absolute() else REPO_ROOT / output_arg
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "derived-comparison.json"
    md_path = output_dir / "derived-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"PASS: wrote {json_path.relative_to(REPO_ROOT)}")
    print(f"PASS: wrote {md_path.relative_to(REPO_ROOT)}")
    print(f"JSON SHA-256: {sha256(json_path)}")
    print(f"Markdown SHA-256: {sha256(md_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
