#!/usr/bin/env python3
"""Derive RX cache-line split geometry for retained v4.20/v4.21 op-652 cells."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
V420_PATH = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation/v420-matrix-summary.json"
V421_PATH = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v421-phase-preserving-rotation-summary.json"
V421_BUILD_PATH = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v4.21.0-S3-B-shift84-stride1084-pre0-RX-TX/build-receipt.json"
OUTPUT_DIR = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02"
CACHE_LINE_BYTES = 32
TRANSFER_BYTES = 1052


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object at {path}")
    return value


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _split(address: int, length: int) -> dict[str, int]:
    head = address % CACHE_LINE_BYTES
    head = (CACHE_LINE_BYTES - head) % CACHE_LINE_BYTES
    tail = (address + length) % CACHE_LINE_BYTES
    small = head >= length or tail >= length
    if small:
        return {"head_bytes": length, "body_bytes": 0, "tail_bytes": 0, "small_buffer_special_case": 1}
    return {
        "head_bytes": head,
        "body_bytes": length - head - tail,
        "tail_bytes": tail,
        "small_buffer_special_case": 0,
    }


def _case(summary: dict[str, Any], cell: dict[str, Any], generation: str) -> dict[str, Any]:
    if generation == "v4.21":
        operation = cell["planned_operation_652"]
        setup = cell
    else:
        operation = next(item for item in cell["target_phase_window"] if item["operation"] == 652)
        setup = cell["setup"]
    address = int(operation["destination_address"], 16)
    if int(operation["destination_phase_mod32"]) != address % 32:
        raise ValueError(f"{cell['cell']}: address phase and planned phase differ")
    geometry = _split(address, TRANSFER_BYTES)
    if geometry["head_bytes"] + geometry["body_bytes"] + geometry["tail_bytes"] != TRANSFER_BYTES:
        raise ValueError(f"{cell['cell']}: derived split does not preserve transfer length")
    return {
        "generation": generation,
        "cell": cell["cell"],
        "shift_bytes": int(cell["tuple"]["shift_bytes"]),
        "stride_bytes": int(cell["tuple"]["stride_bytes"]),
        "pre_boundary_rotation": int(cell["tuple"]["pre_boundary_rotation"]),
        "operation": 652,
        "destination_address": operation["destination_address"],
        "destination_phase_mod32": int(operation["destination_phase_mod32"]),
        "destination_slot": int(operation["slot"]),
        "transfer_bytes": TRANSFER_BYTES,
        "disposition": cell["disposition"],
        "rx_cache_split": geometry,
    }


def collect() -> dict[str, Any]:
    v420, v421, build = _read(V420_PATH), _read(V421_PATH), _read(V421_BUILD_PATH)
    if build.get("sdkconfig_sha256") != "9CE0290E457A97D9A53CC4D79F4174EB3FD7E52EF05A7E4CA122E17C341FA086":
        raise ValueError("v4.21 build receipt sdkconfig identity changed")
    cases = [_case(v420, cell, "v4.20") for cell in v420.get("cells", [])]
    cases.extend(_case(v421, cell, "v4.21") for cell in v421.get("cells", []))
    same_geometry = [item for item in cases if item["rx_cache_split"]["head_bytes"] == 4]
    pass_same_geometry = [item for item in same_geometry if item["disposition"] == "PASS"]
    inconclusive_same_geometry = [item for item in same_geometry if item["disposition"] == "INCONCLUSIVE"]
    if not pass_same_geometry or not inconclusive_same_geometry:
        raise ValueError("retained matrix lacks both PASS and INCONCLUSIVE cases with the same cache split")
    return {
        "schema": "sdr8266.s3-v420-v421-rx-cache-split-geometry.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "scope": "offline derivation from the pinned ESP-IDF RX cache-alignment split algorithm and retained v4.20/v4.21 receipts",
        "model_inputs": {
            "data_cache_line_bytes": CACHE_LINE_BYTES,
            "data_cache_line_configuration": "CONFIG_ESP32S3_DATA_CACHE_LINE_32B=y; CONFIG_ESP32S3_DATA_CACHE_LINE_SIZE=32",
            "data_cache_line_config_sha256": build["sdkconfig_sha256"],
            "idf_commit": build["idf_commit"],
            "gdma_instrumentation_patch_sha256": build["gdma_instrumentation_patch_sha256"],
            "async_memcpy_gdma_source_sha256": build["gdma_instrumentation_source_sha256"]["components/esp_hw_support/dma/async_memcpy_gdma.c"],
            "transfer_bytes": TRANSFER_BYTES,
            "split_source": "components/esp_hw_support/dma/esp_dma_utils.c::esp_dma_split_rx_buffer_to_cache_aligned",
            "mount_source": "components/esp_hw_support/dma/async_memcpy_gdma.c::mcp_gdma_memcpy",
            "maximum_buffer_bytes_per_descriptor": 4095,
            "peripheral_tx_descriptors_for_1052_byte_internal_source": 1,
            "rx_mount_buffer_configurations": 3,
        },
        "cases": cases,
        "interpretation": [
            "Phase 28 produces a 4-byte head, 1,024-byte aligned body, and 24-byte tail; phase 31 produces a 1-byte head, 1,024-byte body, and 27-byte tail for a 1,052-byte receive destination with 32-byte cache lines.",
            "The same phase-28 split geometry appears in both PASS and INCONCLUSIVE retained cells, including the v4.20 +84/1085 and +87/1085 PASS cells and the +84/1084 timeouts. Therefore the head/body/tail lengths alone do not explain the outcome.",
            "The v4.21 rotation-0 and rotation-8 +84 timeouts retain the same phase-28 split lengths while moving the destination address by 8,672 bytes. This is consistent with the phase-preserving discriminator but does not identify which address, descriptor, timing, or controller interaction matters.",
            "This is a source-based geometric derivation, not a readout of mounted descriptor contents from the physical board. The profile's debug ABI does not log actual per-transaction split pointers or descriptor words.",
        ],
        "next_step": "Instrument software-owned split-buffer pointers/lengths and descriptor-list heads for selected operation indices before submission, then emit them after the run. Preserve live register/descriptor timing and avoid reading descriptor memory. First compare exact mounted geometry on a phase-28 timeout and phase-28 completed control; only then select another physical address or phase arm.",
        "evidence": {
            "v420_summary": _relative(V420_PATH),
            "v421_summary": _relative(V421_PATH),
            "v421_build_receipt": _relative(V421_BUILD_PATH),
        },
    }


def render(report: dict[str, Any]) -> str:
    lines = [
        "# v4.20/v4.21 RX cache-split geometry comparison",
        "",
        f"Generated {report['created_utc']} from the pinned ESP-IDF buffer-splitting code and retained physical receipts. No board was accessed.",
        "",
        f"- Model: {report['model_inputs']['data_cache_line_bytes']}-byte D-cache lines; {report['model_inputs']['transfer_bytes']}-byte destination transfer.",
        f"- v4.21 build sdkconfig SHA-256: `{report['model_inputs']['data_cache_line_config_sha256']}`.",
        f"- IDF `{report['model_inputs']['idf_commit']}`; selective-reset patch SHA-256 `{report['model_inputs']['gdma_instrumentation_patch_sha256']}`; instrumented async-memcpy source SHA-256 `{report['model_inputs']['async_memcpy_gdma_source_sha256']}`.",
        "- The IDF helper splits RX writes into a cache-aligned head/body/tail; this table derives lengths from each measured destination address.",
        "",
        "| Profile | Tuple | Op 652 destination | Phase | Derived RX segments H/B/T | Outcome |",
        "|---|---|---|---:|---:|---|",
    ]
    for case in report["cases"]:
        selected = case["rx_cache_split"]
        lines.append(
            f"| {case['generation']} | +{case['shift_bytes']} / {case['stride_bytes']} / r{case['pre_boundary_rotation']} | "
            f"`{case['destination_address']}` | {case['destination_phase_mod32']} | "
            f"{selected['head_bytes']}/{selected['body_bytes']}/{selected['tail_bytes']} B | **{case['disposition']}** |"
        )
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {item}" for item in report["interpretation"])
    lines.extend(["", "## Next step", "", report["next_step"], "", "## Source and receipt records", ""])
    lines.extend([
        f"- v4.20 physical summary: [{Path(report['evidence']['v420_summary']).name}](../../s3-psram-copybench-v420-stride-rotation/{Path(report['evidence']['v420_summary']).name})",
        f"- v4.21 physical summary: [{Path(report['evidence']['v421_summary']).name}](v421-phase-preserving-rotation-summary.md)",
        f"- v4.21 build receipt: [{Path(report['evidence']['v421_build_receipt']).name}](v4.21.0-S3-B-shift84-stride1084-pre0-RX-TX/build-receipt.json)",
        "- Source basis: pinned IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, patched v3.6 tree. The profile uses a 1,052-byte transfer and reports no RF activity.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    report = collect()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / "v420-v421-rx-cache-split-geometry.json"
    markdown_path = OUTPUT_DIR / "v420-v421-rx-cache-split-geometry.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render(report), encoding="utf-8")
    print(json.dumps({"json": _relative(json_path), "markdown": _relative(markdown_path), "cases": len(report["cases"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
