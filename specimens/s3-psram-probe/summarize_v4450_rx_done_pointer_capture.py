#!/usr/bin/env python3
"""Compare v4.45.0 raw RX_DONE pointer samples across the restored A/B cells."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.json"
OUTPUT_JSON = PLAN.with_name("s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.json")
OUTPUT_MD = OUTPUT_JSON.with_suffix(".md")
LOW18_MASK = 0x3FFFF


def parse_hex(value: str) -> int:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ValueError(f"expected 0x-prefixed hexadecimal string: {value!r}")
    parsed = int(value[2:], 16)
    if not 0 <= parsed <= 0xFFFFFFFF:
        raise ValueError(f"hex value exceeds uint32: {value!r}")
    return parsed


def hex32(value: int) -> str:
    return f"0x{value:08X}"


def _load_prefix(cell: dict[str, Any]) -> dict[str, Any]:
    path = ROOT / cell["prefix_receipt"]
    return json.loads(path.read_text(encoding="utf-8-sig"))


def analyze(plan: dict[str, Any]) -> dict[str, Any]:
    if plan.get("physical_status") != "CAPTURE_COMPLETE":
        raise ValueError("v4.45.0 plan is not marked CAPTURE_COMPLETE")
    cells = plan.get("physical_capture_cells")
    if not isinstance(cells, list) or len(cells) != 8:
        raise ValueError("expected all eight preregistered capture cells")

    loaded: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    by_board_repeat: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for cell in cells:
        if cell.get("restore_verified") is not True:
            raise ValueError(f"cell is not restored: {cell.get('board')}/{cell.get('cell')}")
        prefix = _load_prefix(cell)
        if prefix.get("image_sha256", "").upper() != plan.get("candidate_image_sha256", "").upper():
            raise ValueError(f"candidate image mismatch in {cell.get('prefix_receipt')}")
        if prefix.get("configuration", {}).get("rx_done_observer") != "enabled":
            raise ValueError(f"RX_DONE observer was not enabled in {cell.get('cell')}")
        state = cell["pointer_capture_state"]
        if prefix.get("configuration", {}).get("rx_done_pointer_capture") != state:
            raise ValueError(f"pointer state mismatch in {cell.get('cell')}")
        if prefix.get("device_completion_result") != "DMA_COMPLETION_TIMEOUT_IN_PREFIX":
            raise ValueError(f"unexpected completion outcome in {cell.get('cell')}")
        if prefix.get("copy_integrity_result") != "INCONCLUSIVE":
            raise ValueError(f"unexpected integrity outcome in {cell.get('cell')}")
        reset = prefix.get("post_result_strict_idle_reset")
        if (not isinstance(reset, dict) or reset.get("api_result") != 259 or
                reset.get("reset_api_issued") is not False or reset.get("radio_initialized") is not False):
            raise ValueError(f"strict-idle reset gate did not refuse the active timeout in {cell.get('cell')}")
        summary = prefix["device_error"]["gdma_snapshot"]
        pointer = summary["rx_done_pointer_capture"]
        if pointer != cell["rx_done_pointer_capture"]:
            raise ValueError(f"timeout and post-result pointer ledgers differ in {cell.get('cell')}")
        observer = summary["rx_done_observer"]
        if observer != cell["rx_done_observer"]:
            raise ValueError(f"timeout and post-result observer ledgers differ in {cell.get('cell')}")
        if (summary.get("rx_start_attempt_count") != 1752 or
                summary.get("rx_normal_eof_count") != 1751 or
                summary.get("rx_abnormal_eof_count") != 0):
            raise ValueError(f"attempt-1752 EOF counters differ in {cell.get('cell')}")
        key = (cell["board"], int(cell["repeat"]))
        states = by_board_repeat.setdefault(key, {})
        if state in states:
            raise ValueError(f"duplicate {state} cell for board/repeat {key}")
        states[state] = cell
        loaded.append((cell, prefix, summary))

    if any(set(states) != {"disabled", "enabled"} for states in by_board_repeat.values()) or len(by_board_repeat) != 4:
        raise ValueError("each board/repeat pair must contain one enabled and one disabled cell")

    enabled_records: dict[str, list[dict[str, Any]]] = {"attempt1": [], "attempt1752": []}
    active_descriptor_lists: list[list[str]] = []
    cell_summaries = []
    for cell, prefix, snapshot in loaded:
        capture = snapshot["rx_done_pointer_capture"]
        reset = prefix["post_result_strict_idle_reset"]
        active_addresses = [
            descriptor["descriptor_address"]
            for descriptor in snapshot["active_descriptor_snapshot"]["rx"]["read_pass"][0]
        ]
        active_descriptor_lists.append(active_addresses)
        if cell["pointer_capture_state"] == "disabled":
            if any(capture[name]["record_count"] != 0 for name in enabled_records):
                raise ValueError(f"disabled cell recorded pointer samples: {cell['cell']}")
        else:
            for attempt_name in enabled_records:
                enabled_records[attempt_name].append(capture[attempt_name]["records"])
        cell_summaries.append({
            "board": cell["board"],
            "cell": cell["cell"],
            "pointer_capture_state": cell["pointer_capture_state"],
            "repeat": int(cell["repeat"]),
            "result": prefix["result"],
            "device_completion_result": prefix["device_completion_result"],
            "copy_integrity_result": prefix["copy_integrity_result"],
            "rx_done_callback_count": snapshot["rx_done_observer"]["event_count"],
            "attempt1752_rx_done_callback_count": snapshot["rx_done_observer"]["attempt_1752_event_count"],
            "rx_start_attempt_count": snapshot["rx_start_attempt_count"],
            "rx_normal_eof_count": snapshot["rx_normal_eof_count"],
            "strict_idle_reset_api_result": reset["api_result"],
            "strict_idle_reset_api_issued": reset["reset_api_issued"],
            "active_rx_descriptor_addresses": active_addresses,
            "attempt1_pointer_record_count": capture["attempt1"]["record_count"],
            "attempt1752_pointer_record_count": capture["attempt1752"]["record_count"],
            "restore_verified": cell["restore_verified"],
            "prefix_receipt": cell["prefix_receipt"],
            "session_summary": cell["summary"],
        })

    if len(enabled_records["attempt1"]) != 4 or len(enabled_records["attempt1752"]) != 4:
        raise ValueError("expected four enabled ledgers for each sampled attempt")
    if any(addresses != active_descriptor_lists[0] for addresses in active_descriptor_lists[1:]):
        raise ValueError("active RX descriptor addresses differ across the eight cells")

    def same_record_set(groups: list[list[dict[str, Any]]], label: str) -> list[dict[str, Any]]:
        reference = groups[0]
        if any(group != reference for group in groups[1:]):
            raise ValueError(f"raw {label} pointer records differ across enabled cells")
        return reference

    attempt1 = same_record_set(enabled_records["attempt1"], "attempt-1")
    attempt1752 = same_record_set(enabled_records["attempt1752"], "attempt-1752")
    if len(attempt1) != 2 or len(attempt1752) != 1:
        raise ValueError("expected two attempt-1 callbacks and one attempt-1752 callback per enabled cell")

    # Preserve raw words and report direct equalities only. This deliberately
    # does not assign a descriptor-ownership interpretation to any register.
    attempt1_relations = []
    for index, record in enumerate(attempt1):
        state = parse_hex(record["in_state_raw"])
        eof = parse_hex(record["event_rx_eof_desc_addr"])
        suc_eof = parse_hex(record["in_suc_eof_desc_addr_raw"])
        bf0 = parse_hex(record["in_dscr_bf0_raw"])
        bf1 = parse_hex(record["in_dscr_bf1_raw"])
        attempt1_relations.append({
            "callback_index": index,
            "raw_intr_status": record["raw_intr_status"],
            "masked_intr_status": record["masked_intr_status"],
            "event_rx_eof_desc_addr": record["event_rx_eof_desc_addr"],
            "in_state_raw": record["in_state_raw"],
            "in_state_low18": hex32(state & LOW18_MASK),
            "in_suc_eof_desc_addr_raw": record["in_suc_eof_desc_addr_raw"],
            "in_dscr_raw": record["in_dscr_raw"],
            "in_dscr_bf0_raw": record["in_dscr_bf0_raw"],
            "in_dscr_bf1_raw": record["in_dscr_bf1_raw"],
            "in_state_low18_equals_bf0_low18": (state & LOW18_MASK) == (bf0 & LOW18_MASK),
            "event_eof_equals_suc_eof": eof == suc_eof,
            "event_eof_equals_bf0": eof == bf0,
            "bf1_raw": hex32(bf1),
        })

    timeout_record = attempt1752[0]
    timeout_state = parse_hex(timeout_record["in_state_raw"])
    timeout_bf0 = parse_hex(timeout_record["in_dscr_bf0_raw"])
    timeout_bf1 = parse_hex(timeout_record["in_dscr_bf1_raw"])
    timeout_suc_eof = parse_hex(timeout_record["in_suc_eof_desc_addr_raw"])
    timeout_event_eof = parse_hex(timeout_record["event_rx_eof_desc_addr"])
    timeout_prefix = next(
        prefix for cell, prefix, _ in loaded
        if cell["pointer_capture_state"] == "enabled"
    )
    timeout_snapshot = timeout_prefix["device_error"]["gdma_snapshot"]
    active_rx_descriptors = [
        descriptor["descriptor_address"]
        for descriptor in timeout_snapshot["active_descriptor_snapshot"]["rx"]["read_pass"][0]
    ]
    active_rx_values = [parse_hex(value) for value in active_rx_descriptors]
    if active_rx_values[2] != timeout_bf0 or active_rx_values[1] != timeout_bf1:
        raise ValueError("attempt-1752 BF0/BF1 values do not match active RX descriptor entries 2/1")
    last_success = parse_hex(timeout_snapshot["last_rx_eof_desc_addr"])
    live_success = parse_hex(timeout_snapshot["rx_live_success_eof_desc_addr"])

    all_counts_equal = all(
        item["rx_done_callback_count"] == 3285 and
        item["attempt1752_rx_done_callback_count"] == 1 and
        item["rx_start_attempt_count"] == 1752 and
        item["rx_normal_eof_count"] == 1751
        for item in cell_summaries
    )
    same_outcome = all(item["device_completion_result"] == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" for item in cell_summaries)
    return {
        "schema": "sdr8266.s3-v4450-rx-done-pointer-capture-ab-comparison.v1",
        "candidate_profile": plan["candidate_profile"],
        "candidate_image_sha256": plan["candidate_image_sha256"],
        "source_plan": PLAN.relative_to(ROOT).as_posix(),
        "physical_status": plan["physical_status"],
        "capture_cell_count": len(cell_summaries),
        "setup_calibration": plan["physical_target_calibration"],
        "cells": cell_summaries,
        "ab_effect": {
            "observer_enabled_in_both_arms": True,
            "only_toggled_factor": "bounded pointer-register sampling",
            "all_cells_have_same_callback_counts": all_counts_equal,
            "all_cells_have_same_timeout_outcome": same_outcome,
            "active_rx_descriptor_addresses_identical_across_cells": True,
            "active_rx_descriptor_addresses": active_descriptor_lists[0],
            "per_cell_completion": {"device": "DMA_COMPLETION_TIMEOUT_IN_PREFIX", "copy_integrity": "INCONCLUSIVE"},
            "interpretation": (
                "No outcome or callback-count difference was detected between pointer sampling disabled and enabled "
                "in these eight cells. All eight runs timed out at the same prefix boundary, so this does not qualify "
                "successful DMA completion or rule out smaller timing perturbations."
            ),
        },
        "raw_register_relations": {
            "attempt1": {
                "enabled_cells": 4,
                "records_per_cell": len(attempt1),
                "records_identical_across_boards_and_repeats": True,
                "records": attempt1_relations,
            },
            "attempt1752": {
                "enabled_cells": 4,
                "records_per_cell": len(attempt1752),
                "records_identical_across_boards_and_repeats": True,
                "record": {
                    "raw_intr_status": timeout_record["raw_intr_status"],
                    "masked_intr_status": timeout_record["masked_intr_status"],
                    "event_rx_eof_desc_addr": timeout_record["event_rx_eof_desc_addr"],
                    "in_state_raw": timeout_record["in_state_raw"],
                    "in_state_low18": hex32(timeout_state & LOW18_MASK),
                    "in_suc_eof_desc_addr_raw": timeout_record["in_suc_eof_desc_addr_raw"],
                    "in_dscr_raw": timeout_record["in_dscr_raw"],
                    "in_dscr_bf0_raw": timeout_record["in_dscr_bf0_raw"],
                    "in_dscr_bf1_raw": timeout_record["in_dscr_bf1_raw"],
                    "last_rx_eof_desc_addr": timeout_snapshot["last_rx_eof_desc_addr"],
                    "rx_live_success_eof_desc_addr": timeout_snapshot["rx_live_success_eof_desc_addr"],
                    "active_rx_descriptor_addresses": active_rx_descriptors,
                    "in_state_low18_equals_bf0_low18": (timeout_state & LOW18_MASK) == (timeout_bf0 & LOW18_MASK),
                    "bf0_equals_active_descriptor_entry_2": timeout_bf0 == active_rx_values[2],
                    "bf1_equals_active_descriptor_entry_1": timeout_bf1 == active_rx_values[1],
                    "success_eof_register_matches_last_success_log": timeout_suc_eof == last_success,
                    "success_eof_register_matches_live_success_eof": timeout_suc_eof == live_success,
                    "success_eof_register_in_current_active_list": timeout_suc_eof in active_rx_values,
                    "event_eof_address_is_zero": timeout_event_eof == 0,
                },
            },
        },
        "meaning_limit": (
            "At the successful attempt-1 EOF event, the sampled register/address pattern is consistent with the TRM's "
            "special final-descriptor description and conflicts with a literal reading of pinned ESP-IDF comments. This "
            "is empirical support for that terminal-event mapping, not a complete reconciliation of intermediate states. "
            "At attempt 1752, equality with active-list addresses or the last-success EOF log does not prove descriptor "
            "ownership, prefetch state, or the cause of the stalled DMA. Keep both event contexts distinct."
        ),
        "first_setup_attempt": {
            "result": "PREFLIGHT_BLOCKED_NO_WRITE",
            "cause": "The v4.45 candidate capability mode had not yet been registered in flash_s3_app.py.",
            "candidate_flash_attempted": False,
            "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-setup-only-attempt01-S3-A/head-pointer-disabled-r1/session-summary.json",
        },
    }


def render_markdown(report: dict[str, Any]) -> str:
    state_counts: dict[str, dict[str, int]] = {}
    for cell in report["cells"]:
        state = cell["pointer_capture_state"]
        row = state_counts.setdefault(state, {"cells": 0, "attempt1_records": 0, "attempt1752_records": 0})
        row["cells"] += 1
        row["attempt1_records"] += cell["attempt1_pointer_record_count"]
        row["attempt1752_records"] += cell["attempt1752_pointer_record_count"]
    rel = report["raw_register_relations"]
    attempt1 = rel["attempt1"]["records"]
    attempt1752 = rel["attempt1752"]["record"]
    rows = [
        "# v4.45.0 RX_DONE Pointer-Capture A/B Results",
        "",
        f"- Physical status: `{report['physical_status']}`; {report['capture_cell_count']} cells.",
        f"- Image SHA-256: `{report['candidate_image_sha256']}`.",
        "- Radio scope: radio disabled; internal-memory-to-quad-PSRAM GDMA only; no RF receive or transmission.",
        "- Setup-only image validation passed on S3-A and S3-B. Every capture cell restored the enrolled radio-off image.",
        "- The strict-idle reset guard returned 259 (`ESP_ERR_INVALID_STATE`) in every active timeout and issued no reset.",
        "- The full active RX descriptor address list was identical in all eight cells.",
        "- Initial setup attempt 01 was blocked before write because the v4.45 capability mode was missing from the flash tool registry; this was corrected and recorded.",
        "",
        "## A/B outcomes",
        "",
        "| Pointer sampling | Cells | Attempt-1 records | Attempt-1752 records | RX_DONE callbacks per cell | Device outcome | Integrity |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for state in ("disabled", "enabled"):
        counts = state_counts[state]
        rows.append(
            f"| {state} | {counts['cells']} | {counts['attempt1_records']} | {counts['attempt1752_records']} | 3,285 | DMA completion timeout at the 1,752nd start | INCONCLUSIVE |"
        )
    rows += [
        "",
        report["ab_effect"]["interpretation"],
        "",
        "## Event-time register observations",
        "",
        "### Attempt 1",
        "",
        f"- Callback 0: raw/masked status `{attempt1[0]['raw_intr_status']}/{attempt1[0]['masked_intr_status']}`, event EOF `{attempt1[0]['event_rx_eof_desc_addr']}`, IN_STATE `{attempt1[0]['in_state_raw']}` (low 18 bits `{attempt1[0]['in_state_low18']}`), IN_SUC_EOF `{attempt1[0]['in_suc_eof_desc_addr_raw']}`, BF0/BF1 `{attempt1[0]['in_dscr_bf0_raw']}/{attempt1[0]['in_dscr_bf1_raw']}`.",
        f"- Callback 1: raw/masked status `{attempt1[1]['raw_intr_status']}/{attempt1[1]['masked_intr_status']}`, event EOF `{attempt1[1]['event_rx_eof_desc_addr']}`, IN_STATE `{attempt1[1]['in_state_raw']}` (low 18 bits `{attempt1[1]['in_state_low18']}`), IN_SUC_EOF `{attempt1[1]['in_suc_eof_desc_addr_raw']}`, BF0/BF1 `{attempt1[1]['in_dscr_bf0_raw']}/{attempt1[1]['in_dscr_bf1_raw']}`.",
        "- Both records were identical across the four enabled cells. The second event EOF address, IN_SUC_EOF and BF0 all equal `0x3FCECA80`; the first event EOF and IN_SUC_EOF fields are zero.",
        "",
        "### Attempt 1752",
        "",
        f"- One RX_DONE callback was recorded after 1,752 starts and 1,751 normal EOF callbacks; abnormal EOF count was zero.",
        f"- Raw/masked status `{attempt1752['raw_intr_status']}/{attempt1752['masked_intr_status']}`; callback event EOF `{attempt1752['event_rx_eof_desc_addr']}`; IN_STATE `{attempt1752['in_state_raw']}` (low 18 bits `{attempt1752['in_state_low18']}`); IN_SUC_EOF `{attempt1752['in_suc_eof_desc_addr_raw']}`; IN_DSCR `{attempt1752['in_dscr_raw']}`; BF0/BF1 `{attempt1752['in_dscr_bf0_raw']}/{attempt1752['in_dscr_bf1_raw']}`.",
        f"- At the timeout snapshot, the active RX descriptor list was `{', '.join(attempt1752['active_rx_descriptor_addresses'])}`. BF0 and BF1 equal active-list entries 2 and 1, respectively; IN_STATE low 18 bits equal BF0 low 18 bits.",
        f"- IN_SUC_EOF `{attempt1752['in_suc_eof_desc_addr_raw']}` also equals the recorded last-success and live-success EOF address `{attempt1752['last_rx_eof_desc_addr']}` and is absent from the current active descriptor list; the callback event EOF address is zero.",
        "- The successful attempt-1 pattern is consistent with the TRM's special final-descriptor case: the event EOF address, IN_SUC_EOF, IN_STATE low 18 bits, and BF0 agree, while IN_DSCR is zero and BF1 is the preceding address. This is empirical support for the TRM mapping at that terminal event, not a complete reconciliation of intermediate states.",
        "- The attempt-1752 register relation is a separate timeout observation. It does not establish which descriptor was owned or prefetched, or what caused the timeout.",
        "",
        "## Qualification boundary",
        "",
        report["meaning_limit"],
        "",
        "Both A/B states reproduced the same 3,285 RX_DONE callbacks, one callback tagged to attempt 1,752, 1,751 normal RX EOF callbacks, and a timeout at attempt 1,752. The four enabled cells produced byte-identical sampled register records across S3-A/S3-B and repeats. No successful DMA-completion claim follows from this experiment.",
        "",
        "## Evidence",
        "",
        f"- Preregistered plan and cell receipts: `{report['source_plan']}`",
        "- Candidate image SHA-256: `49653F14799AAEEED20C8CBC8F325CF4A0D769C50E87F55C53AFA6151F2FAEC0`.",
        "- Failed no-write setup attempt: `evidence/physical/auxiliary/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-setup-only-attempt01-S3-A/head-pointer-disabled-r1/session-summary.json`.",
        "",
    ]
    return "\n".join(rows)


if __name__ == "__main__":
    plan = json.loads(PLAN.read_text(encoding="utf-8-sig"))
    result = analyze(plan)
    OUTPUT_JSON.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    OUTPUT_MD.write_text(render_markdown(result), encoding="utf-8")
    print(json.dumps({
        "physical_status": result["physical_status"],
        "capture_cells": result["capture_cell_count"],
        "all_counts_equal": result["ab_effect"]["all_cells_have_same_callback_counts"],
        "all_raw_records_repeatable": (
            result["raw_register_relations"]["attempt1"]["records_identical_across_boards_and_repeats"] and
            result["raw_register_relations"]["attempt1752"]["records_identical_across_boards_and_repeats"]
        ),
        "comparison": OUTPUT_JSON.as_posix(),
    }, indent=2))
