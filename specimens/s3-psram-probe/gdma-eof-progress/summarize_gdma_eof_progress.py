#!/usr/bin/env python3
"""Receipt-check and summarize the paired GDMA RX_DONE pointer-progress run."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE_SHA256 = "F08476B77CB8AA4FA13907CBA6E3A83AFF469F7366EA51743624FF52493FF459"
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
POINTER_FIELDS = (
    "in_state_low18",
    "in_suc_eof_des_addr",
    "in_dscr",
    "in_dscr_bf0",
    "in_dscr_bf1",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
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


def observation_signature(run: dict[str, Any]) -> list[tuple[Any, ...]]:
    result = []
    for observation in run["rx_done_pointer_observations"]:
        result.append((
            observation["ordinal"],
            observation["raw_intr_status"],
            observation["masked_intr_status"],
            tuple((field, tuple(observation["pointer_to_known_descriptor_indices"][field]))
                  for field in POINTER_FIELDS),
        ))
    return result


def summarize_group(runs: list[dict[str, Any]], board: str,
                    trial: str, observer_mode: str) -> dict[str, Any]:
    require(len(runs) == 3, f"{board}/{trial}/{observer_mode}: expected 3 repeats")
    require(all(run.get("result") == "PASS" and run.get("transfer_result") == "PASS"
                for run in runs), f"{board}/{trial}/{observer_mode}: run failed")
    completions = [run["completion"] for run in runs]
    require(all(item.get("data_match") is True
                and item.get("matching_bytes") == 49152
                and item.get("expected_bytes") == 49152
                and item.get("rx_done_count") == 16
                and item.get("rx_eof_count") == 1
                and item.get("rx_error_count") == 0
                and item.get("tx_eof_count") == 1
                and item.get("rx_owner_cpu_mask") == 0xFFFF
                and item.get("rx_engine_idle") is True
                and item.get("target_transfer_complete") is True
                and item.get("await_timeout") is False
                for item in completions), f"{board}/{trial}/{observer_mode}: completion check failed")
    expected_snapshots = 16 if observer_mode == "observe" else 0
    require(all(item.get("rx_done_snapshot_count") == expected_snapshots
                and item.get("rx_done_snapshot_overflow") == 0
                for item in completions), f"{board}/{trial}/{observer_mode}: snapshot accounting failed")

    if observer_mode == "observe":
        signatures = [observation_signature(run) for run in runs]
        require(all(signature == signatures[0] for signature in signatures[1:]),
                f"{board}/{trial}: observer pointer sequence changed across repeats")
        require([row[0] for row in signatures[0]] == list(range(1, 17)),
                f"{board}/{trial}: observer ordinal sequence is incomplete")
        observations = runs[0]["rx_done_pointer_observations"]
        require(all(observations[index].get("raw_intr_status") == "0x00000001"
                    and observations[index].get("masked_intr_status") == "0x00000001"
                    for index in (*range(4), *range(5, 15)))
                and observations[4].get("raw_intr_status") == "0x00000021"
                and observations[4].get("masked_intr_status") == "0x00000001"
                and observations[15].get("raw_intr_status") == "0x00000003"
                and observations[15].get("masked_intr_status") == "0x00000003",
                f"{board}/{trial}: RX_DONE status sequence changed")
        pointer_progression = [
            {
                "callback_ordinal": observation["ordinal"],
                "raw_intr_status": observation["raw_intr_status"],
                "masked_intr_status": observation["masked_intr_status"],
                "pointer_to_known_descriptor_indices": observation[
                    "pointer_to_known_descriptor_indices"
                ],
            }
            for observation in observations
        ]
    else:
        require(all(not run.get("rx_done_pointer_observations") for run in runs),
                f"{board}/{trial}: count-only control unexpectedly sampled pointers")
        pointer_progression = []

    return {
        "board_id": board,
        "trial": trial,
        "observer_mode": observer_mode,
        "repeats": len(runs),
        "transfer_integrity": "PASS 3/3",
        "bytes_matched_per_run": 49152,
        "rx_done_callbacks_per_run": 16,
        "pointer_snapshots_per_run": expected_snapshots,
        "rx_eof_per_run": 1,
        "tx_eof_per_run": 1,
        "rx_errors_per_run": 0,
        "owner_mask_per_run": "0xFFFF",
        "rx_idle_per_run": True,
        "pointer_progression": pointer_progression,
    }


def validate_board(attempt: Path, repo_root: Path, board: str,
                   image_sha: str) -> dict[str, Any]:
    board_dir = attempt / board
    preflight_path = attempt / f"preflight-{board}.json"
    candidate_path = board_dir / f"candidate-flash-{board}.json"
    capture_path = board_dir / f"capture-{board}.json"
    restore_path = board_dir / f"restore-{board}.json"
    final_path = board_dir / f"final-preflight-{board}.json"
    preflight = load_json(preflight_path)
    candidate = load_json(candidate_path)
    capture = load_json(capture_path)
    restore = load_json(restore_path)
    final = load_json(final_path)

    for receipt, path in ((preflight, preflight_path), (candidate, candidate_path),
                          (capture, capture_path), (restore, restore_path),
                          (final, final_path)):
        require(receipt.get("board_id") == board, f"wrong specimen in {path}")
        require(receipt.get("port") == BOARD_PORTS[board], f"wrong port in {path}")
        require(receipt.get("chip") == "ESP32-S3", f"wrong chip in {path}")

    require(preflight.get("result") == "PASS_PREFLIGHT"
            and preflight.get("pre_flash_status_verified") is True
            and preflight.get("image_sha256") == BASELINE_SHA256,
            f"baseline preflight failed: {preflight_path}")
    require(candidate.get("result") == "PASS"
            and candidate.get("image_sha256") == image_sha
            and candidate.get("app_offset") == "0x10000"
            and candidate.get("bootloader_partition_nvs_otp_writes") is False
            and candidate.get("pre_flash_status_verified") is True
            and candidate.get("rom_identity_verified") is True
            and candidate.get("app_write_verified") is True
            and candidate.get("post_flash_status_verified") is True,
            f"candidate flash receipt failed: {candidate_path}")
    require(capture.get("schema") == "s3-gdma-eof-progress-capture/1"
            and capture.get("result") == "PASS"
            and capture.get("firmware_version_reply") ==
                'VERSION {"revision":"s3-gdma-eof-progress-0.1.0","profile":"esp32s3"}'
            and capture.get("firmware_caps_reply") == "CAPS SAFEINFO GDMA_EOF_PROGRESS_V1"
            and capture.get("radio_initialized") is False
            and capture.get("memory_domain") == "internal_sram"
            and capture.get("rx_descriptor_count") == 16
            and capture.get("rx_descriptor_bytes") == 3072
            and capture.get("transfer_bytes") == 49152,
            f"capture identity or scope invalid: {capture_path}")
    runs = capture.get("runs")
    require(isinstance(runs, list) and len(runs) == 12,
            f"expected 12 physical runs: {capture_path}")
    groups = {}
    for trial in ("nonfinal", "final"):
        for observer_mode in ("count", "observe"):
            selected = [run for run in runs
                        if run.get("trial") == trial
                        and run.get("observer_mode") == observer_mode]
            groups[(trial, observer_mode)] = summarize_group(
                selected, board, trial, observer_mode
            )

    require(restore.get("result") == "PASS"
            and restore.get("image_sha256") == BASELINE_SHA256
            and restore.get("app_offset") == "0x10000"
            and restore.get("bootloader_partition_nvs_otp_writes") is False
            and restore.get("rom_identity_verified") is True
            and restore.get("app_write_verified") is True
            and restore.get("post_flash_status_verified") is True
            and "radio=off" in restore.get("safeinfo_reply", ""),
            f"radio-off baseline restoration failed: {restore_path}")
    require(final.get("result") == "PASS_PREFLIGHT"
            and final.get("pre_flash_status_verified") is True
            and final.get("image_sha256") == BASELINE_SHA256,
            f"final radio-off baseline preflight failed: {final_path}")

    return {
        "board_id": board,
        "port": BOARD_PORTS[board],
        "preflight": "PASS",
        "candidate_app_only_flash": "PASS",
        "capture": "PASS 12/12",
        "groups": [groups[(trial, mode)] for trial in ("nonfinal", "final")
                   for mode in ("count", "observe")],
        "restoration": "PASS",
        "restored_application_sha256": BASELINE_SHA256,
        "radio_off_after_restore": True,
        "final_preflight": "PASS",
        "receipts": [file_record(repo_root, path) for path in
                     (preflight_path, candidate_path, capture_path, restore_path, final_path)],
    }


def build_comparison(repo_root: Path = REPO_ROOT,
                     attempt: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    attempt = (attempt or (repo_root / "evidence/physical/auxiliary/"
                           "s3-gdma-eof-progress-20261204/physical-attempt01")).resolve()
    artifact_dir = repo_root / "specimens/s3-psram-probe/artifacts"
    image_path = artifact_dir / "s3-gdma-eof-progress-0.1.0.bin"
    build_path = artifact_dir / "s3-gdma-eof-progress-0.1.0.build.json"
    size_path = artifact_dir / "s3-gdma-eof-progress-0.1.0.size.txt"
    build = load_json(build_path)
    image_sha = sha256(image_path)
    require(image_sha == IMAGE_SHA256, "candidate image hash changed")
    require(build.get("schema") == "s3-gdma-eof-progress-build/1"
            and build.get("profile") == "s3-gdma-eof-progress-0.1.0"
            and build.get("image", {}).get("sha256") == image_sha
            and build.get("image", {}).get("application_only") is True
            and build.get("image", {}).get("flash_offset") == "0x10000"
            and build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("psram_or_rf_path_in_source") is False,
            "build receipt does not match the radio-off/internal-SRAM specimen")

    boards = [validate_board(attempt, repo_root, board, image_sha) for board in BOARD_PORTS]
    progress_signatures = []
    for board in boards:
        for group in board["groups"]:
            if group["observer_mode"] == "observe":
                progress_signatures.append(group["pointer_progression"])
    require(all(signature == progress_signatures[0] for signature in progress_signatures[1:]),
            "per-callback pointer progression differs between boards, EOF placement, or repeats")

    return {
        "schema": "s3-gdma-eof-progress-comparison/1",
        "result": "PASS_TRANSFER_RESTORATION_AND_REPRODUCIBLE_CALLBACK_PROGRESS; TIMING_EFFECT_UNBOUNDED",
        "created_utc": "2026-12-04",
        "firmware": {
            "profile": build["profile"],
            "image": file_record(repo_root, image_path),
            "build_receipt": file_record(repo_root, build_path),
            "size_report": file_record(repo_root, size_path),
            "idf_version": build["idf"]["version"],
            "idf_base_commit": build["idf"]["base_commit"],
            "gdma_patch_sha256": build["idf"]["instrumentation_patch_sha256"],
            "radio_initialization_in_source": False,
            "psram_or_rf_path_in_source": False,
        },
        "campaign": {
            "input_directory": attempt.resolve().relative_to(repo_root).as_posix(),
            "board_count": 2,
            "physical_runs": 24,
            "runs_per_board": 12,
            "runs_per_board_trial_mode": 3,
            "rx_descriptor_count": 16,
            "rx_descriptor_bytes": 3072,
            "bytes_per_run": 49152,
            "radio_initialized": False,
            "memory_domain": "internal_sram",
            "boards": boards,
            "callback_progression_identical_across_boards_trials_and_repeats": True,
        },
        "aggregate": {
            "transfer_integrity_pass": 24,
            "observed_runs": 12,
            "observer_control_runs": 12,
            "rx_done_callbacks_per_run": 16,
            "observed_snapshots_per_observer_run": 16,
            "snapshot_overflows": 0,
            "rx_eof_per_run": 1,
            "tx_eof_per_run": 1,
            "rx_errors": 0,
            "restorations_pass": 2,
            "final_radio_off_preflights_pass": 2,
        },
        "interpretation": (
            "The callback-order pointer sequence was reproducible across both boards, both EOF "
            "placements, and all repeats. In the 16-snapshot observer runs, IN_STATE low18 and "
            "BF0 mapped to descriptors 2 through 15 at ordinals 1 through 14, then remained "
            "at descriptor 15 for ordinals 15 and 16. BF1 mapped to descriptors 1 through 14 "
            "then remained at 14; IN_DSCR mapped to 3 through 15 then stopped mapping to a known "
            "descriptor; SUC_EOF was zero for ordinals 1 through 15 and mapped to descriptor 15 "
            "at ordinal 16. These are callback-time associations for this internal-SRAM probe; "
            "ordinal is callback order, not a descriptor identity. All 24 transfers passed the "
            "49,152-byte data, ownership, EOF, error, and idle checks. Observer-on and observer-off "
            "runs had the same pass outcome and callback totals, but the experiment has no timing "
            "measurement and cannot bound smaller instrumentation latency effects. It neither "
            "samples the hardware edge atomically nor explains the separate PSRAM timeout."
        ),
        "limitations": [
            "Radio-off AHB-GDMA memory-to-memory only; buffers and descriptors were internal SRAM.",
            "Callback ordinal is not asserted to be a descriptor identity.",
            "MMIO reads happen after RX_DONE dispatch begins and are not atomic hardware-edge samples.",
            "Observer control compares outcome and event counts, not execution time or timing jitter.",
            "No PSRAM, Wi-Fi/PHY, RF receive, RF transmit, or USB streaming path was exercised.",
            "The result does not explain the independent mapped-PSRAM RX timeout.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Paired GDMA RX_DONE pointer progression — 2026-12-04",
        "",
        f"**Disposition:** `{report['result']}`.",
        "",
        "This radio-off probe ran a 16 × 3,072-byte internal-SRAM AHB-GDMA chain with "
        "pointer reads enabled and disabled in the `on_recv_done` callback. Each board ran "
        "three repeats of non-final and final EOF placement under each observer mode.",
        "",
        "| Board | Non-final count | Non-final observe | Final count | Final observe | Restore |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for board in report["campaign"]["boards"]:
        groups = {(item["trial"], item["observer_mode"]): item for item in board["groups"]}
        cells = [groups[(trial, mode)] for trial, mode in
                 (("nonfinal", "count"), ("nonfinal", "observe"),
                  ("final", "count"), ("final", "observe"))]
        lines.append(
            f"| {board['board_id']} / {board['port']} | "
            + " | ".join(
                f"{item['transfer_integrity']}; {item['rx_done_callbacks_per_run']} callbacks; "
                f"{item['pointer_snapshots_per_run']} snapshots"
                for item in cells
            )
            + f" | PASS; radio off |"
        )

    reference = next(group["pointer_progression"]
                     for board in report["campaign"]["boards"]
                     for group in board["groups"] if group["observer_mode"] == "observe")
    lines.extend([
        "",
        "All 24 copies matched 49,152/49,152 bytes, returned all 16 RX descriptors to CPU "
        "ownership (`0xFFFF`), reported 16 RX_DONE, one RX EOF, one TX EOF, zero RX errors, "
        "and RX idle. Observer-on runs captured exactly 16 snapshots with no overflow; count "
        "controls captured zero snapshots while retaining the same 16-callback total. The "
        "pass outcomes and event counts were identical, but no elapsed-time measurement was "
        "collected, so this does not bound smaller timing effects from register sampling.",
        "",
        "The common callback-order pointer sequence was:",
        "",
        "| Callback ordinal | Raw / masked status | IN_STATE low18 | SUC_EOF | IN_DSCR | BF0 | BF1 |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ])
    for row in reference:
        pointers = row["pointer_to_known_descriptor_indices"]
        def formatted(field: str) -> str:
            values = pointers[field]
            return ",".join(str(value) for value in values) if values else "—"
        lines.append(
            f"| {row['callback_ordinal']} | {row['raw_intr_status']} / "
            f"{row['masked_intr_status']} | {formatted('in_state_low18')} | "
            f"{formatted('in_suc_eof_des_addr')} | {formatted('in_dscr')} | "
            f"{formatted('in_dscr_bf0')} | {formatted('in_dscr_bf1')} |"
        )
    lines.extend([
        "",
        "Descriptor indices above are address matches in this captured descriptor inventory. "
        "The callback ordinal records delivery order only; it is not labeled as a descriptor "
        "identity. Reads occur after callback dispatch starts, not atomically at a hardware "
        "edge. This internal-SRAM result does not sample PSRAM traffic or explain the separate "
        "mapped-PSRAM timeout.",
        "",
        f"Candidate SHA-256: `{report['firmware']['image']['sha256']}`. Both S3-A/COM16 and "
        f"S3-B/COM27 passed app-only restoration to radio-off IQTEL2 `{BASELINE_SHA256}` and "
        "final preflight.",
        "",
        "## Receipt and artifact hashes",
        "",
    ])
    for key in ("image", "build_receipt", "size_report"):
        item = report["firmware"][key]
        lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    for board in report["campaign"]["boards"]:
        for item in board["receipts"]:
            lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path)
    parser.add_argument("--output-directory", type=Path)
    args = parser.parse_args()
    report = build_comparison(attempt=args.attempt)
    output_dir = args.output_directory or (args.attempt or (
        REPO_ROOT / "evidence/physical/auxiliary/"
        "s3-gdma-eof-progress-20261204/physical-attempt01"
    ))
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "derived-comparison.json"
    markdown_path = output_dir / "derived-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "json": json_path.as_posix(),
        "json_sha256": sha256(json_path),
        "markdown": markdown_path.as_posix(),
        "markdown_sha256": sha256(markdown_path),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
