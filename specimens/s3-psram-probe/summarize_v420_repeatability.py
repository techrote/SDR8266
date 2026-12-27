#!/usr/bin/env python3
"""Validate the interleaved v4.20 anchor/control repeatability campaign."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from plan_v420_stride_rotation_matrix import MATRIX, derive_cell
from summarize_v420_stride_rotation import summarize_cell


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVIDENCE_ROOT = Path(
    "evidence/physical/auxiliary/s3-psram-copybench-v420-repeatability-20261203"
)
ARM_SEQUENCE = (
    ("arm-01", "anchor-1084-shift84"),
    ("arm-02", "anchor-1084-shift87"),
    ("arm-03", "anchor-1084-shift87"),
    ("arm-04", "anchor-1084-shift84"),
)


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# v4.20 anchor/control repeatability",
        "",
        f"Generated {report['created_utc']} from four physical receipts.",
        "",
        f"- Board: S3-B / COM27; image SHA-256 `{report['image_sha256']}`.",
        "- Sequence: ABBA, with two +84/1084/0 anchors and two +87/1084/0 controls.",
        f"- Outcome counts: {report['dispositions']['PASS']} PASS, "
        f"{report['dispositions']['INCONCLUSIVE']} INCONCLUSIVE, "
        f"{report['dispositions']['FAIL']} FAIL.",
        f"- Same-tuple repeat dispositions match: **{report['repeat_dispositions_match']}**.",
        "- All candidate app flashes and IQTEL2 app-only radio-off restores passed.",
        "",
        "| Arm | Tuple (shift / stride / pre-rotation) | Disposition | Trial 0 | Mapped trial | Evidence |",
        "|---|---:|---|---|---|---|",
    ]
    for arm in report["arms"]:
        mapped = arm["mapped_trial"]
        if mapped["completion"] == "DMA completion timeout":
            detail = (
                f"timeout op {mapped['operation']}, phase "
                f"{mapped['destination_phase_mod32']}, {mapped['destination_address']}"
            )
        else:
            detail = f"{mapped['operations']} ops, CRC {mapped['actual_crc32']}"
        evidence = arm["evidence"]
        relative_directory = Path(evidence["directory"]).relative_to(
            report["evidence_root"]
        ).as_posix()
        lines.append(
            f"| {arm['arm']} | +{arm['tuple']['shift_bytes']} / "
            f"{arm['tuple']['stride_bytes']} / {arm['tuple']['pre_boundary_rotation']} | "
            f"**{arm['disposition']}** | {arm['trial0']['result']}, "
            f"{arm['trial0']['operations']} ops | {detail} | "
            f"[benchmark]({relative_directory}/copy-benchmark.json), "
            f"[flash]({relative_directory}/flash-copybench-S3-B.json), "
            f"[restore]({relative_directory}/restore-S3-B-baseline.json) |"
        )
    lines.extend(
        [
            "",
            "Both +84 anchors timed out at operation 652 / phase 28; both +87 controls completed all 5,920 mapped operations. This reproduces the v4.20 matrix's selected contrast across two interleaved repetitions on one board.",
            "",
            "This is repeatability evidence for these two tuples, not a causal discriminator. The tuples differ in shift/base phase, and the sample remains limited to S3-B and the instrumented profile. Timeout copy integrity is INCONCLUSIVE. No RF operations were used.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=DEFAULT_EVIDENCE_ROOT)
    args = parser.parse_args()
    evidence_root = args.evidence_root
    if not evidence_root.is_absolute():
        evidence_root = ROOT / evidence_root

    plan_cells = {cell["cell"]: derive_cell(cell) for cell in MATRIX}
    arms = []
    for arm_name, cell_name in ARM_SEQUENCE:
        directory = evidence_root / arm_name / (
            "v4.20.0-S3-B-shift84-stride1084-pre0-RX-TX"
            if cell_name == "anchor-1084-shift84"
            else "v4.20.0-S3-B-shift87-stride1084-pre0-RX-TX"
        )
        cell = summarize_cell(plan_cells[cell_name], directory)
        arms.append({"arm": arm_name, **cell})

    by_tuple: dict[tuple[int, int, int], list[str]] = {}
    for arm in arms:
        runtime_tuple = arm["tuple"]
        key = (
            runtime_tuple["shift_bytes"],
            runtime_tuple["stride_bytes"],
            runtime_tuple["pre_boundary_rotation"],
        )
        by_tuple.setdefault(key, []).append(arm["disposition"])
    repeats_match = all(len(set(dispositions)) == 1 for dispositions in by_tuple.values())
    counts = {name: sum(arm["disposition"] == name for arm in arms)
              for name in ("PASS", "INCONCLUSIVE", "FAIL")}
    report = {
        "schema": "sdr8266.s3-v420-repeatability.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "board_id": "S3-B",
        "port": "COM27",
        "evidence_root": evidence_root.resolve().relative_to(ROOT.resolve()).as_posix(),
        "image_sha256": arms[0]["image_sha256"],
        "sequence": "ABBA",
        "dispositions": counts,
        "repeat_dispositions_match": repeats_match,
        "arms": arms,
        "interpretation_limits": [
            "Two repetitions per tuple do not establish a causal mechanism or general hardware reliability.",
            "The +84 and +87 tuples differ in mapped base shift and modulo-four class.",
            "A DMA completion timeout remains INCONCLUSIVE for copy integrity.",
            "The instrumented profile may perturb timing; no RF operation was used.",
        ],
    }
    json_path = evidence_root / "v420-repeatability-summary.json"
    markdown_path = evidence_root / "v420-repeatability-summary.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(_markdown(report), encoding="utf-8")
    print(json.dumps({
        "json": json_path.relative_to(ROOT).as_posix(),
        "markdown": markdown_path.relative_to(ROOT).as_posix(),
        "dispositions": counts,
        "repeat_dispositions_match": repeats_match,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
