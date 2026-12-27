#!/usr/bin/env python3
"""Compare two independently receipt-checked finite 250k/2s S3 captures."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PROFILE = "250k-2s"
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_finite_capture as SINGLE  # noqa: E402


class PairAnalysisError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PairAnalysisError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise PairAnalysisError(f"not a JSON object: {path}")
    return value


def checked_run(attempt_dir: Path, board_id: str) -> dict[str, Any]:
    attempt_dir = attempt_dir.resolve()
    physical_path = attempt_dir / "physical-receipt.json"
    physical_bytes = physical_path.read_bytes()
    physical = read_json(physical_path)
    if (physical.get("schema") != "s3-spool-finite-physical-attempt/1"
            or physical.get("result") != "PASS"
            or physical.get("board_id") != board_id
            or physical.get("capture_profile") != PROFILE
            or physical.get("source_transmitter") != "NOT-RUN"
            or physical.get("radio_transmission") != "NOT-RUN; no TX commands issued"):
        raise PairAnalysisError(f"{board_id} physical attempt is not a passing source-off {PROFILE} capture")

    files = physical.get("evidence_files")
    if not isinstance(files, dict):
        raise PairAnalysisError(f"{board_id} attempt has no evidence file map")
    build_path = (attempt_dir / files.get("candidate_build", "")).resolve()
    if attempt_dir not in build_path.parents:
        raise PairAnalysisError(f"{board_id} build receipt path escapes its attempt directory")
    build_bytes = build_path.read_bytes()
    build = read_json(build_path)
    if sha256(build_bytes) != physical.get("candidate_build_receipt_sha256"):
        raise PairAnalysisError(f"{board_id} candidate build receipt hash mismatch")
    try:
        image_path = SINGLE.candidate_image_path(build)
    except SINGLE.CaptureAnalysisError as exc:
        raise PairAnalysisError(f"{board_id} candidate image path is invalid: {exc}") from exc
    image_bytes = image_path.read_bytes()
    candidate_sha = sha256(image_bytes)
    if (build.get("schema") != "s3-psram-spool-build/1"
            or build.get("capture_profile") != PROFILE
            or candidate_sha != physical.get("candidate_image_sha256")
            or candidate_sha != build.get("sha256")):
        raise PairAnalysisError(f"{board_id} candidate image/build identity mismatch")

    def evidence_file(name: str) -> Path:
        path = (attempt_dir / files.get(name, "")).resolve()
        if attempt_dir not in path.parents:
            raise PairAnalysisError(f"{board_id} {name} evidence path escapes its attempt directory")
        return path

    preflight = read_json(evidence_file("preflight"))
    install = read_json(evidence_file("candidate_install"))
    restore = read_json(evidence_file("restore"))
    final = read_json(evidence_file("final_preflight"))
    if (preflight.get("result") != "PASS_PREFLIGHT" or preflight.get("board_id") != board_id
            or preflight.get("pre_flash_capability_mode") != "baseline"
            or preflight.get("pre_flash_status_verified") is not True):
        raise PairAnalysisError(f"{board_id} initial baseline preflight failed")
    if (install.get("result") != "PASS" or install.get("board_id") != board_id
            or install.get("image_sha256") != candidate_sha
            or not is_app_offset(install.get("app_offset"))
            or install.get("app_write_verified") is not True
            or install.get("post_flash_status_verified") is not True
            or install.get("bootloader_partition_nvs_otp_writes") is not False):
        raise PairAnalysisError(f"{board_id} candidate app-only install did not pass")
    if (restore.get("result") != "PASS" or restore.get("board_id") != board_id
            or restore.get("image_sha256") != BASELINE_SHA
            or not is_app_offset(restore.get("app_offset"))
            or restore.get("app_write_verified") is not True):
        raise PairAnalysisError(f"{board_id} baseline app restore did not pass")
    if (final.get("result") != "PASS_PREFLIGHT" or final.get("board_id") != board_id
            or final.get("pre_flash_capability_mode") != "baseline"
            or final.get("pre_flash_status_verified") is not True):
        raise PairAnalysisError(f"{board_id} final baseline preflight did not pass")

    capture_path = (attempt_dir / "capture" / "receipt.json").resolve()
    capture = read_json(capture_path)
    if (capture.get("schema") != "s3-psram-spool-capture/1"
            or capture.get("result") != "PASS"
            or capture.get("board_id") != board_id
            or capture.get("capture_profile") != PROFILE
            or capture.get("candidate_sha256") != candidate_sha
            or capture.get("radio_state") != "verified off after capture and discard"
            or "radio=off" not in capture.get("initial_safeinfo", "")
            or "radio=off" not in capture.get("final_safeinfo", "")):
        raise PairAnalysisError(f"{board_id} capture receipt is not a passing safe-state capture")

    cpu_capture = read_json(evidence_file("cpu_reference"))
    if (cpu_capture.get("schema") != "s3-psram-spool-capture/1"
            or cpu_capture.get("result") != "PASS"
            or cpu_capture.get("board_id") != board_id
            or cpu_capture.get("capture_profile") != PROFILE
            or cpu_capture.get("candidate_sha256") != candidate_sha
            or cpu_capture.get("spool_path") != "cpu"
            or cpu_capture.get("radio_state") != "verified off after capture and discard"
            or "radio=off" not in cpu_capture.get("initial_safeinfo", "")
            or "radio=off" not in cpu_capture.get("final_safeinfo", "")):
        raise PairAnalysisError(f"{board_id} CPU reference is not a passing safe-state capture")

    analysis_path = attempt_dir / "sample-analysis" / "single-capture-analysis.json"
    analysis = read_json(analysis_path)
    if (analysis.get("attempt_receipt_sha256") != sha256(physical_bytes)
            or analysis.get("board_id") != board_id
            or analysis.get("capture_profile") != PROFILE
            or analysis.get("candidate_firmware_sha256") != candidate_sha):
        raise PairAnalysisError(f"{board_id} sample analysis is not bound to this attempt")
    recomputed_analysis = SINGLE.analyze(attempt_dir)
    if analysis != recomputed_analysis:
        raise PairAnalysisError(f"{board_id} stored sample analysis differs from fresh raw-capture reanalysis")

    metrics = capture.get("capture", {})
    cpu_metrics = cpu_capture.get("capture", {})
    analyzed = analysis.get("capture", {})
    if (metrics.get("complex_samples") != analyzed.get("complex_samples")
            or metrics.get("duration_us") != analyzed.get("duration_us")
            or metrics.get("frames") != analyzed.get("frames")
            or metrics.get("drop_count") != analyzed.get("drops")
            or metrics.get("overflow_count") != analyzed.get("overflows")
            or metrics.get("guard_flags") != analyzed.get("guard_flags")):
        raise PairAnalysisError(f"{board_id} capture and sample-analysis measurements disagree")

    if any(not isinstance(cpu_metrics.get(key), int) for key in (
            "complex_samples", "duration_us", "frames", "drop_count", "overflow_count", "guard_flags")):
        raise PairAnalysisError(f"{board_id} CPU reference metrics are incomplete")
    path_fields = dict(
        token.split("=", 1) for token in capture.get("spool_path_line", "").split()[2:] if "=" in token
    )
    if path_fields.get("mode") != "gdma":
        raise PairAnalysisError(f"{board_id} capture lacks GDMA path metrics")
    try:
        gdma_metrics = {key: int(path_fields[key]) for key in (
            "batches", "live_batches", "dma_max_cycles", "live_max_cycles", "dma_failures",
            "queue_hwm", "cpu_tail_bytes", "append_max_cycles")}
    except (KeyError, ValueError) as exc:
        raise PairAnalysisError(f"{board_id} GDMA path metrics are incomplete") from exc

    return {
        "board_id": board_id,
        "port": physical.get("port"),
        "capture_id": capture.get("capture_id"),
        "candidate_image_sha256": candidate_sha,
        "physical_receipt_sha256": sha256(physical_bytes),
        "capture_receipt_sha256": sha256(capture_path.read_bytes()),
        "sample_analysis_sha256": sha256(analysis_path.read_bytes()),
        "capture": {
            "center_mhz": metrics.get("center_mhz"),
            "configured_complex_sample_rate_hz": metrics.get("nominal_output_rate_hz"),
            "component_bits": metrics.get("component_bits"),
            "input_rate_hz": metrics.get("input_rate_hz"),
            "decimation": metrics.get("decimation"),
            "spool_path": capture.get("spool_path"),
            "complex_samples": metrics.get("complex_samples"),
            "duration_us": metrics.get("duration_us"),
            "frames": metrics.get("frames"),
            "iqs_bytes": metrics.get("raw_iqs_bytes"),
            "dropped_samples": metrics.get("drop_count"),
            "overflow_count": metrics.get("overflow_count"),
            "guard_flags": metrics.get("guard_flags"),
            "export_bytes": capture.get("export_bytes_including_envelope"),
            "capture_host_elapsed_s": capture.get("capture_host_elapsed_s"),
            "export_host_elapsed_s": capture.get("export_host_elapsed_s"),
            "gdma_path_metrics": gdma_metrics,
        },
        "cpu_reference": {
            "capture_id": cpu_capture.get("capture_id"),
            "capture": {
                "complex_samples": cpu_metrics.get("complex_samples"),
                "duration_us": cpu_metrics.get("duration_us"),
                "frames": cpu_metrics.get("frames"),
                "dropped_samples": cpu_metrics.get("drop_count"),
                "overflow_count": cpu_metrics.get("overflow_count"),
                "guard_flags": cpu_metrics.get("guard_flags"),
            },
            "capture_host_elapsed_s": cpu_capture.get("capture_host_elapsed_s"),
        },
        "digital_sample_statistics": {
            "complex_ac_rms_lsb": analysis["metrics"]["components"]["complex_rms_ac_lsb"],
            "rail_pair_count": analysis["metrics"]["components"]["rail_pair_count"],
            "strongest_non_dc_bin": analysis["metrics"]["spectrum"]["top_peaks"][0],
        },
        "restoration": {
            "app_sha256": BASELINE_SHA,
            "restore_receipt_result": restore["result"],
            "final_radio_off_preflight": final["result"],
        },
    }


def is_app_offset(value: Any) -> bool:
    return value in (65536, "0x10000", "0X10000")


def compare_records(board_a: dict[str, Any], board_b: dict[str, Any]) -> dict[str, Any]:
    if board_a.get("board_id") != "S3-A" or board_b.get("board_id") != "S3-B":
        raise PairAnalysisError("inputs must be ordered S3-A then S3-B")
    if board_a.get("candidate_image_sha256") != board_b.get("candidate_image_sha256"):
        raise PairAnalysisError("board captures used different candidate images")
    a, b = board_a["capture"], board_b["capture"]
    both_zero_loss = all(a.get(k) == 0 and b.get(k) == 0 for k in ("dropped_samples", "overflow_count"))
    cpu_to_gdma = []
    for board in (board_a, board_b):
        cpu = board.get("cpu_reference", {}).get("capture")
        gdma = board["capture"]
        if isinstance(cpu, dict):
            cpu_to_gdma.append({
                "board_id": board["board_id"],
                "sample_count_delta_gdma_minus_cpu": gdma["complex_samples"] - cpu["complex_samples"],
                "duration_us_delta_gdma_minus_cpu": gdma["duration_us"] - cpu["duration_us"],
                "frame_count_delta_gdma_minus_cpu": gdma["frames"] - cpu["frames"],
            })
    gdma_metrics = [board.get("capture", {}).get("gdma_path_metrics") for board in (board_a, board_b)]
    return {
        "schema": "s3-spool-250k2s-pair-comparison/1",
        "disposition": "PASS_BOTH_INDEPENDENT_FINITE_CAPTURES" if both_zero_loss else "PASS_WITH_REPORTED_LOSS",
        "capture_profile": PROFILE,
        "candidate_image_sha256": board_a["candidate_image_sha256"],
        "comparison_scope": "independent sequential board captures; not simultaneous or sample-index aligned",
        "source_transmitter": "NOT-RUN",
        "radio_transmission": "NOT-RUN; no TX commands issued",
        "measurements": {
            "sample_count_delta_b_minus_a": b["complex_samples"] - a["complex_samples"],
            "duration_us_delta_b_minus_a": b["duration_us"] - a["duration_us"],
            "frame_count_delta_b_minus_a": b["frames"] - a["frames"],
            "both_zero_drops_and_overflows": both_zero_loss,
            "both_guard_flags_passed": a["guard_flags"] == 7 and b["guard_flags"] == 7,
            "cpu_to_gdma_deltas": cpu_to_gdma,
            "both_gdma_dma_failure_free": all(
                isinstance(m, dict) and m.get("dma_failures") == 0 for m in gdma_metrics
            ),
            "both_gdma_queue_hwm_within_one_slot": all(
                isinstance(m, dict) and m.get("queue_hwm") == 1 for m in gdma_metrics
            ),
        },
        "boards": [board_a, board_b],
        "limitations": [
            "configured 250,000 complex pairs/s is 16 MHz input divided by 64 and is not independently calibrated",
            "source-off digital sample statistics are ambient observations, not calibrated RF measurements",
            "sample counts and timing are per-run counters and do not imply sample-edge synchronization",
            "two passing finite captures do not establish continuous acquisition or reliability",
        ],
    }


def markdown(result: dict[str, Any]) -> str:
    rows = []
    cpu_gdma_rows = []
    for board in result["boards"]:
        capture = board["capture"]
        stats = board["digital_sample_statistics"]
        peak = stats["strongest_non_dc_bin"]
        rows.append(
            f"| {board['board_id']} / {board['port']} | {capture['complex_samples']:,} | "
            f"{capture['duration_us']:,} | {capture['frames']:,} | {capture['dropped_samples']} / "
            f"{capture['overflow_count']} | {capture['iqs_bytes']:,} | {stats['complex_ac_rms_lsb']:.4f} | "
            f"{peak['frequency_hz']:.3f} Hz / {peak['power_dbfs_per_bin']:.3f} dBFS/bin |"
        )
        cpu = board.get("cpu_reference", {}).get("capture")
        gdma = capture.get("gdma_path_metrics", {})
        if isinstance(cpu, dict):
            cpu_gdma_rows.append(
                f"| {board['board_id']} | {cpu['complex_samples']:,} / {cpu['duration_us']:,} | "
                f"{capture['complex_samples']:,} / {capture['duration_us']:,} | "
                f"{capture['complex_samples'] - cpu['complex_samples']:+,} / "
                f"{capture['duration_us'] - cpu['duration_us']:+,} | "
                f"{gdma.get('batches')} / {gdma.get('live_batches')} | {gdma.get('dma_failures')} | "
                f"{gdma.get('queue_hwm')} | {gdma.get('cpu_tail_bytes')} |"
            )
    return "\n".join([
        "# S3 250k/2s independent board comparison", "",
        f"- Disposition: **{result['disposition']}**",
        f"- Candidate SHA-256: `{result['candidate_image_sha256']}`",
        f"- Scope: {result['comparison_scope']}",
        "- Source transmitter and RF transmission: NOT-RUN.", "",
        "| Board | Complex pairs | Duration (µs) | IQS1 frames | Drops / overflows | IQS1 bytes | Complex AC RMS (LSB) | Strongest non-DC bin |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
        *rows, "",
        "## CPU reference and GDMA path", "",
        "Each board has one bounded CPU reference and one separate finite GDMA capture. These runs are sequential and are not sample-index aligned.", "",
        "| Board | CPU pairs / duration (µs) | GDMA pairs / duration (µs) | GDMA−CPU pairs / duration (µs) | GDMA batches / live | DMA failures | Queue HWM | CPU tail bytes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *cpu_gdma_rows, "",
        f"- Both GDMA runs had zero DMA failures: {result['measurements']['both_gdma_dma_failure_free']}; both queue high-water marks were one slot: {result['measurements']['both_gdma_queue_hwm_within_one_slot']}.",
        "- Deferred export took " + " / ".join(f"{b['board_id']} {b['capture']['export_host_elapsed_s']:.3f} s" for b in result['boards']) + "; this is finite spool export, not live USB-IQ throughput.", "",
        f"- B−A differences: {result['measurements']['sample_count_delta_b_minus_a']} pairs, "
        f"{result['measurements']['duration_us_delta_b_minus_a']} µs, "
        f"{result['measurements']['frame_count_delta_b_minus_a']} frames.",
        "- Both three-guard checks passed: " + str(result['measurements']['both_guard_flags_passed']) + ".", "",
        "Digital RMS and spectral values describe separate uncontrolled ambient records. They do not establish receiver mismatch, RF level, calibrated sample rate, or synchronization.",
        "The 250,000 complex-pairs/s rate is configured as 16 MHz / 64. These finite spool captures do not establish continuous acquisition or sustained live-IQ throughput.", "",
        "## Receipt hashes", "",
        *[f"- {b['board_id']}: physical `{b['physical_receipt_sha256']}`, capture `{b['capture_receipt_sha256']}`, analysis `{b['sample_analysis_sha256']}`." for b in result['boards']], "",
    ])


def run(board_a_dir: Path, board_b_dir: Path, output_dir: Path) -> dict[str, Any]:
    result = compare_records(checked_run(board_a_dir, "S3-A"), checked_run(board_b_dir, "S3-B"))
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "comparison.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "comparison.md").write_text(markdown(result), encoding="utf-8")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a-attempt", type=Path, required=True)
    parser.add_argument("--s3-b-attempt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    try:
        result = run(args.s3_a_attempt, args.s3_b_attempt, args.output_dir)
        print(json.dumps(result, indent=2))
    except (PairAnalysisError, OSError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
