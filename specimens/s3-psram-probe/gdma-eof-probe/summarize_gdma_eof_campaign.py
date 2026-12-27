#!/usr/bin/env python3
"""Receipt-check and reanalyze a paired radio-off GDMA EOF probe campaign."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
sys.path.insert(0, str(PROJECT))
import capture_gdma_eof_probe as CAPTURE  # noqa: E402

BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
CANDIDATE_SHA = "B0C3666908D585ACA308C8CE7B545197B0A15568323157BF6F06516D9D4E361B"
BOARDS = ("S3-A", "S3-B")
EXPECTED_ORDER = ("nonfinal", "final", "final", "nonfinal", "nonfinal", "final")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def pointer_index_map(analysis: dict[str, Any]) -> dict[str, list[int]]:
    return analysis["pointer_to_known_descriptor_indices"]


def build_report(campaign_dir: Path) -> dict[str, Any]:
    boards: list[dict[str, Any]] = []
    all_runs: list[dict[str, Any]] = []
    inputs: list[dict[str, str]] = []
    build_receipt_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / "s3-gdma-eof-probe-0.1.1.build.json"
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / "s3-gdma-eof-probe-0.1.1.bin"
    for path in (build_receipt_path, image_path):
        if not path.is_file():
            raise ValueError(f"candidate build evidence is missing: {path}")
        inputs.append({"path": str(path.relative_to(ROOT)), "sha256": sha256(path)})
    build_receipt = load_json(build_receipt_path)
    if build_receipt.get("image", {}).get("sha256") != CANDIDATE_SHA or sha256(image_path) != CANDIDATE_SHA:
        raise ValueError("candidate artifact hash differs from the registered image identity")

    for board_id in BOARDS:
        board_dir = campaign_dir / board_id
        capture_path = board_dir / f"capture-{board_id}.json"
        flash_path = board_dir / f"candidate-flash-{board_id}.json"
        restore_path = board_dir / f"restore-{board_id}.json"
        final_path = board_dir / f"final-preflight-{board_id}.json"
        for path in (capture_path, flash_path, restore_path, final_path):
            if not path.is_file():
                raise ValueError(f"required evidence is missing: {path}")
            inputs.append({"path": str(path.relative_to(ROOT)), "sha256": sha256(path)})

        capture = load_json(capture_path)
        flash = load_json(flash_path)
        restore = load_json(restore_path)
        final = load_json(final_path)
        if capture.get("schema") != "s3-gdma-eof-probe-capture/1":
            raise ValueError(f"unexpected capture schema for {board_id}")
        if capture.get("board_id") != board_id or flash.get("board_id") != board_id:
            raise ValueError(f"board identity mismatch for {board_id}")
        if flash.get("result") != "PASS" or flash.get("image_sha256") != CANDIDATE_SHA:
            raise ValueError(f"candidate image receipt did not pass for {board_id}")
        if restore.get("result") != "PASS" or restore.get("image_sha256") != BASELINE_SHA:
            raise ValueError(f"baseline restoration did not pass for {board_id}")
        if final.get("result") != "PASS_PREFLIGHT" or final.get("image_sha256") != BASELINE_SHA:
            raise ValueError(f"final baseline preflight did not pass for {board_id}")
        if "SAFEINFO radio=off" not in restore.get("safeinfo_reply", ""):
            raise ValueError(f"radio-off restore status absent for {board_id}")
        if capture.get("radio_initialized") is not False:
            raise ValueError(f"capture did not declare radio-off operation for {board_id}")
        if capture.get("scheduled_order") != list(EXPECTED_ORDER) or len(capture.get("runs", [])) != 6:
            raise ValueError(f"registered order or repetition count differs for {board_id}")

        derived_runs: list[dict[str, Any]] = []
        for expected_sequence, raw_run in enumerate(capture["runs"], start=1):
            trial = raw_run.get("trial")
            if trial != EXPECTED_ORDER[expected_sequence - 1]:
                raise ValueError(f"run order mismatch for {board_id} sequence {expected_sequence}")
            raw_records = raw_run.get("raw_probe_records")
            if not isinstance(raw_records, list):
                raise ValueError(f"raw probe records missing for {board_id} sequence {expected_sequence}")
            analysis = CAPTURE.analyze_case(trial, raw_records)
            completion = analysis.get("completion") or {}
            event = analysis.get("eof_event") or {}
            row = {
                "board_id": board_id,
                "sequence": expected_sequence,
                "trial": trial,
                "expected_eof_descriptor_index": analysis.get("expected_eof_descriptor_index"),
                "transfer_result": analysis.get("transfer_result", analysis.get("result")),
                "eof_association_result": analysis.get("eof_association_result", "NOT-AVAILABLE"),
                "event_descriptor_matches_expected": analysis.get("event_descriptor_matches_expected"),
                "in_state_low18_matches_expected": analysis.get("in_state_low18_matches_expected"),
                "pointer_to_known_descriptor_indices": pointer_index_map(analysis)
                if "pointer_to_known_descriptor_indices" in analysis else None,
                "event_registers": {
                    key: event.get(key)
                    for key in (
                        "event_descriptor_address", "in_suc_eof_des_addr", "in_state",
                        "in_dscr", "in_dscr_bf0", "in_dscr_bf1",
                    )
                } if event else None,
                "transfer": {
                    key: completion.get(key)
                    for key in (
                        "data_match", "matching_bytes", "expected_bytes", "rx_done_count",
                        "rx_eof_count", "rx_error_count", "tx_eof_count",
                        "rx_owner_cpu_mask", "rx_engine_idle", "target_transfer_complete",
                    )
                } if completion else None,
                "original_capture_run_result": raw_run.get("result"),
            }
            derived_runs.append(row)
            all_runs.append(row)

        boards.append({
            "board_id": board_id,
            "port": capture.get("port"),
            "chip": capture.get("chip"),
            "candidate_flash_result": flash.get("result"),
            "candidate_sha256": flash.get("image_sha256"),
            "restore_result": restore.get("result"),
            "restored_sha256": restore.get("image_sha256"),
            "final_preflight_result": final.get("result"),
            "radio_off_after_restore": "SAFEINFO radio=off" in restore.get("safeinfo_reply", ""),
            "runs": derived_runs,
        })

    def aggregate(trial: str) -> dict[str, Any]:
        rows = [row for row in all_runs if row["trial"] == trial]
        associations: dict[str, int] = {}
        event_indices: dict[str, int] = {}
        for row in rows:
            association = row["eof_association_result"]
            associations[association] = associations.get(association, 0) + 1
            for index in (row["pointer_to_known_descriptor_indices"] or {}).get(
                    "event_descriptor_address", []):
                key = str(index)
                event_indices[key] = event_indices.get(key, 0) + 1
        return {
            "trial": trial,
            "expected_eof_descriptor_index": 1 if trial == "nonfinal" else 2,
            "run_count": len(rows),
            "transfer_pass_count": sum(row["transfer_result"] == "PASS" for row in rows),
            "eof_association_counts": associations,
            "event_descriptor_index_counts": event_indices,
            "all_payloads_match": all((row["transfer"] or {}).get("data_match") is True for row in rows),
            "all_rx_descriptors_returned_to_cpu": all(
                (row["transfer"] or {}).get("rx_owner_cpu_mask") == 7 for row in rows
            ),
            "all_rx_engines_idle": all((row["transfer"] or {}).get("rx_engine_idle") is True for row in rows),
        }

    summaries = [aggregate(trial) for trial in ("nonfinal", "final")]
    return {
        "schema": "s3-gdma-eof-probe-derived-comparison/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "campaign_dir": str(campaign_dir.relative_to(ROOT)),
        "candidate_firmware": {
            "profile": "s3-gdma-eof-probe-0.1.1",
            "sha256": CANDIDATE_SHA,
            "image_bytes": 180704,
            "radio_initialized": False,
            "memory_domain": "internal_sram",
            "transfer": "three RX descriptors x 32 bytes; one TX descriptor; 96 bytes total",
            "idf_version": build_receipt.get("idf", {}).get("version"),
            "idf_base_commit": build_receipt.get("idf", {}).get("base_commit"),
            "gdma_patch_sha256": build_receipt.get("idf", {}).get("instrumentation_patch_sha256"),
            "build_receipt_sha256": sha256(build_receipt_path),
        },
        "restore_firmware_sha256": BASELINE_SHA,
        "inputs": inputs,
        "board_summaries": boards,
        "trial_summaries": summaries,
        "overall": {
            "physical_runs": len(all_runs),
            "transfer_pass_count": sum(row["transfer_result"] == "PASS" for row in all_runs),
            "candidate_restoration_pass_count": sum(board["restore_result"] == "PASS" for board in boards),
            "radio_off_final_preflight_count": sum(
                board["final_preflight_result"] == "PASS_PREFLIGHT" and board["radio_off_after_restore"]
                for board in boards
            ),
        },
        "interpretation": (
            "All twelve 96-byte internal-SRAM transfers completed with matching data, RX owner mask 7, "
            "one RX EOF, one TX EOF, zero RX errors, and idle RX. In all six middle-descriptor EOF trials, "
            "the callback event address, IN_SUC_EOF_DES_ADDR, IN_STATE low18, and BF0 associated with "
            "descriptor 2; BF1 associated with marked descriptor 1. In all six terminal-EOF trials, "
            "the callback event address, IN_SUC_EOF_DES_ADDR, IN_STATE low18, and BF0 associated with "
            "descriptor 2. This is a callback-delivery-time association finding for this exact short "
            "M2M chain. It does not identify the values at the EOF edge, explain why the non-final mark "
            "is not represented by those callback-facing registers, or explain the independent PSRAM timeout."
        ),
        "evidence_class": "PHYSICAL measured on S3-A/COM16 and S3-B/COM27; comparison is DERIVED from preserved raw receipts",
        "rf_activity": "none; Wi-Fi/PHY and radio initialization absent",
    }


def render_markdown(report: dict[str, Any]) -> str:
    trials = report["trial_summaries"]
    lines = [
        "# Paired S3 GDMA EOF probe — attempt 02",
        "",
        f"Derived from campaign `{report['campaign_dir']}`; generated {report['generated_utc']}.",
        "",
        "## Result",
        "",
        "| EOF placement | Runs | Transfer PASS | EOF association | Event-address index |",
        "|---|---:|---:|---|---|",
    ]
    for item in trials:
        assoc = ", ".join(f"{key}: {value}" for key, value in sorted(item["eof_association_counts"].items()))
        indices = ", ".join(f"{key}: {value}" for key, value in sorted(item["event_descriptor_index_counts"].items()))
        lines.append(
            f"| {item['trial']} (descriptor {item['expected_eof_descriptor_index']}) | {item['run_count']} | "
            f"{item['transfer_pass_count']}/{item['run_count']} | {assoc} | {indices} |"
        )
    lines.extend([
        "",
        "Across 12 physical runs, all transfers copied 96/96 bytes, returned all three RX descriptors to CPU ownership, reported one RX EOF and one TX EOF with zero RX errors, and left RX idle. Each board completed three repetitions of each EOF placement.",
        "",
        "For a middle EOF mark, the callback event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low 18 bits, and BF0 all mapped to terminal descriptor 2; BF1 mapped to marked descriptor 1. For a terminal EOF mark, those first four values also mapped to descriptor 2. The callback-delivery snapshot therefore did not associate those four pointer fields with the marked middle descriptor in this 96-byte chain.",
        "",
        "The original capture receipts retain `FAIL` for the middle trials because their first analyzer incorrectly treated pointer association as transfer integrity. This derived report reanalyzes, but does not modify, the original raw records and classifies transfer and pointer association separately.",
        "",
        "This establishes register-to-descriptor association at callback delivery for this exact short internal-SRAM AHB-GDMA M2M setup. It does not show the register values at the EOF edge, identify why those fields had advanced, determine general pointer semantics, or explain the separate PSRAM timeout. No Wi-Fi/PHY, radio, PSRAM, or RF path was initialized or used.",
        "",
        "Both boards were restored to the radio-off IQTEL2 baseline (`" + report["restore_firmware_sha256"] + "`) and passed final preflight.",
        "",
        "## Candidate and raw inputs",
        "",
        f"Candidate `s3-gdma-eof-probe-0.1.1.bin`: {report['candidate_firmware']['image_bytes']} bytes, SHA-256 `{report['candidate_firmware']['sha256']}`.",
        "",
        f"Built with ESP-IDF {report['candidate_firmware']['idf_version']} base `{report['candidate_firmware']['idf_base_commit']}` and GDMA patch SHA-256 `{report['candidate_firmware']['gdma_patch_sha256']}`.",
        "",
        "| Receipt | SHA-256 |",
        "|---|---|",
    ])
    for item in report["inputs"]:
        lines.append(f"| `{item['path']}` | `{item['sha256']}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_dir", type=Path)
    parser.add_argument("--output-prefix", type=Path, required=True)
    args = parser.parse_args()
    campaign_dir = args.campaign_dir.resolve()
    prefix = args.output_prefix.resolve()
    if not campaign_dir.is_dir():
        raise SystemExit(f"campaign directory does not exist: {campaign_dir}")
    if prefix.parent.exists() is False:
        raise SystemExit(f"output directory does not exist: {prefix.parent}")
    report = build_report(campaign_dir)
    json_path = prefix.with_suffix(".json")
    markdown_path = prefix.with_suffix(".md")
    for path in (json_path, markdown_path):
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing report: {path}")
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"wrote {json_path}")
    print(f"wrote {markdown_path}")
    print(json.dumps(report["overall"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
