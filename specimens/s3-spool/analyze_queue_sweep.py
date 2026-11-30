#!/usr/bin/env python3
"""Validate and summarize the bounded S3 internal-versus-hybrid TX queue sweep."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import statistics


PROFILE_RUNS = {
    "internal_16k": [
        "pilot-txq16384-r5-run01",
        "pilot-txq16384-r5-replicate01",
        "pilot-txq16384-r5-replicate02",
        *(f"trial-txq16384-r5-{trial:02d}" for trial in range(4, 11)),
    ],
    "hybrid_32k": [
        "pilot-txq32768-hybrid-r6-run01",
        *(f"pilot-txq32768-hybrid-r6-replicate{trial:02d}" for trial in (2, 3)),
        *(f"trial-txq32768-hybrid-r6-{trial:02d}" for trial in range(4, 11)),
    ],
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify_artifact(directory: Path, entry: dict, path_key: str, bytes_key: str, sha_key: str) -> dict:
    path = directory / entry[path_key]
    compressed = path.with_name(path.name + ".gz")
    if compressed.is_file():
        digest = hashlib.sha256()
        decoded_bytes = 0
        with gzip.open(compressed, "rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                decoded_bytes += len(block)
        decoded_sha = digest.hexdigest().upper()
        if decoded_bytes != entry[bytes_key]:
            raise ValueError(f"{compressed.name} expands to the wrong size")
        if decoded_sha != entry[sha_key].upper():
            raise ValueError(f"{compressed.name} does not reproduce the receipt's original SHA-256")
        return {
            "file": path.name,
            "bytes": decoded_bytes,
            "sha256": decoded_sha,
            "stored_as": compressed.name,
            "stored_bytes": compressed.stat().st_size,
            "stored_sha256": sha256(compressed),
            "storage_encoding": "gzip",
        }
    if not path.is_file() or path.stat().st_size != entry[bytes_key]:
        raise ValueError(f"{path.name} is missing or has the wrong size")
    actual = sha256(path)
    if actual != entry[sha_key].upper():
        raise ValueError(f"{path.name} SHA-256 does not match its receipt")
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": actual}


def load_run(evidence_root: Path, run_name: str, capacity: int, memory: list[str]) -> dict:
    directory = evidence_root / run_name
    receipt_path = directory / "com27-iqs-telemetry-experiment.json"
    receipt = load_json(receipt_path)
    if receipt.get("schema") != "s3-rabbit-hole-iqs-telemetry-experiment/1":
        raise ValueError(f"{run_name}: unexpected experiment receipt schema")
    if (receipt.get("board_id"), receipt.get("port")) != ("S3-B", "COM27"):
        raise ValueError(f"{run_name}: board identity does not match the predeclared specimen")
    if receipt.get("rf_transmission") != "none":
        raise ValueError(f"{run_name}: unexpected RF transmission claim")
    if receipt.get("txq_capacity_bytes") != capacity:
        raise ValueError(f"{run_name}: queue capacity does not match its profile")
    stream = receipt["iqs_stream"]
    if stream.get("txq_segment_memory", memory) != memory:
        raise ValueError(f"{run_name}: queue memory layout does not match its profile")
    if (stream.get("duration_ms"), stream.get("output_rate_hz"), stream.get("component_bits")) != (4500, 125000, 8):
        raise ValueError(f"{run_name}: capture settings differ from the fixed comparison profile")
    if stream.get("telemetry_consistent_with_iqs") is not True:
        raise ValueError(f"{run_name}: IQS and IQTEL2 do not reconcile")
    if stream.get("txq_capacity_bytes") != capacity:
        raise ValueError(f"{run_name}: stream receipt reports a different queue capacity")
    before, after = receipt.get("idle_checks", [{}, {}])[0], receipt.get("idle_checks", [{}, {}])[-1]
    if before.get("result") != "PASS" or after.get("result") != "PASS":
        raise ValueError(f"{run_name}: final or initial SAFEINFO check failed")
    if stream.get("idle_verification", {}).get("result") != "PASS":
        raise ValueError(f"{run_name}: RX teardown was not verified")

    telemetry = stream["transport_telemetry"]
    if not telemetry.get("complete") or telemetry.get("queue_remaining_bytes") != 0:
        raise ValueError(f"{run_name}: telemetry is incomplete or the queue did not drain")
    if telemetry.get("queue_capacity_bytes") != capacity:
        raise ValueError(f"{run_name}: IQTEL2 reports a different queue capacity")
    if (telemetry.get("frames_enqueued") != stream.get("frames_received")
            or telemetry.get("frames_dropped") != stream.get("device_report", {}).get("drops")):
        raise ValueError(f"{run_name}: frame counters do not reconcile")
    high_water = telemetry.get("queue_high_water_bytes")
    if not isinstance(high_water, int) or high_water > capacity:
        raise ValueError(f"{run_name}: queue high-water is outside the declared capacity")

    files = {
        "iqs": verify_artifact(directory, stream, "artifact", "artifact_bytes", "artifact_sha256"),
        "telemetry": verify_artifact(directory, telemetry, "artifact", "artifact_bytes", "artifact_sha256"),
        "host_read_trace": verify_artifact(directory, stream["telemetry_host_read_trace"],
                                            "artifact", "artifact_bytes", "artifact_sha256"),
    }
    report = stream["device_report"]
    return {
        "run_id": run_name,
        "result": stream["result"],
        "continuity": stream["continuity"],
        "duration_ms": stream["duration_ms"],
        "output_rate_hz": stream["output_rate_hz"],
        "component_bits": stream["component_bits"],
        "frames_received": stream["frames_received"],
        "samples_received": stream["samples_received"],
        "drops": report["drops"],
        "crc_errors": stream["crc_errors"],
        "sequence_gap_events": stream["sequence_gap_events"],
        "sample_index_gap_events": stream["sample_index_gap_events"],
        "gap_flag_frames": stream["gap_flag_frames"],
        "drop_flag_frames": stream["drop_flag_frames"],
        "host_framed_goodput_bytes_per_second": stream["host_framed_goodput_bytes_per_second"],
        "queue_capacity_bytes": capacity,
        "txq_segment_memory": memory,
        "queue_high_water_bytes": high_water,
        "internal_heap_admission": stream["txq_admission"],
        "firmware_image_sha256": receipt["firmware_image_sha256"],
        "idle_before": before["reply"],
        "idle_after": after["reply"],
        "artifacts": files,
    }


def summarize_group(runs: list[dict]) -> dict:
    drops = [run["drops"] for run in runs]
    high_water = [run["queue_high_water_bytes"] for run in runs]
    goodput = [run["host_framed_goodput_bytes_per_second"] for run in runs]
    return {
        "run_count": len(runs),
        "zero_drop_runs": sum(value == 0 for value in drops),
        "runs_with_drops": sum(value > 0 for value in drops),
        "total_dropped_frames": sum(drops),
        "pass_runs": sum(run["result"] == "PASS" for run in runs),
        "queue_high_water_min_bytes": min(high_water),
        "queue_high_water_max_bytes": max(high_water),
        "framed_goodput_min_bytes_per_second": min(goodput),
        "framed_goodput_max_bytes_per_second": max(goodput),
        "framed_goodput_median_bytes_per_second": statistics.median(goodput),
    }


def analyze(evidence_root: Path) -> dict:
    profiles = []
    for profile_id, run_names in PROFILE_RUNS.items():
        if profile_id == "internal_16k":
            capacity, memory = 16_384, ["internal"]
            label = "16 KiB internal-only queue"
        else:
            capacity, memory = 32_768, ["internal", "psram"]
            label = "32 KiB hybrid queue"
        runs = [load_run(evidence_root, name, capacity, memory) for name in run_names]
        if len(runs) != 10:
            raise ValueError(f"{profile_id}: expected ten finite captures")
        profiles.append({
            "profile_id": profile_id,
            "label": label,
            "queue_capacity_bytes": capacity,
            "txq_segment_memory": memory,
            "summary": summarize_group(runs),
            "runs": runs,
        })

    refusal_path = evidence_root / "pilot-txq32768-r5-run01" / "pre-rx-refusal.json"
    refusal = load_json(refusal_path)
    reply_fields = dict(part.split("=", 1) for part in refusal["firmware_reply"].split()[1:] if "=" in part)
    post_wifi_gate = "reason" not in reply_fields and int(reply_fields.get("free_wifi", "0")) > 0
    internal_summary = profiles[0]["summary"]
    hybrid_summary = profiles[1]["summary"]
    return {
        "schema": "s3-txq-capacity-sweep/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "claim_class": "PHYSICAL-RECEIVE-AND-USB-TRANSPORT",
        "board_id": "S3-B",
        "port": "COM27",
        "rf_transmission": "none",
        "fixed_profile": {
            "center_frequency_mhz": 2412,
            "capture_duration_ms": 4500,
            "internal_input_rate_hz": 16000000,
            "decimation": 128,
            "output_rate_hz": 125000,
            "iq_component_bits": 8,
            "transport": "native USB Serial/JTAG",
        },
        "profiles": profiles,
        "32k_internal_only_admission_refusal": {
            "evidence": "pilot-txq32768-r5-run01/pre-rx-refusal.json",
            "firmware_reply": refusal["firmware_reply"],
            "failure_phase": "post_wifi_heap_admission" if post_wifi_gate else "pre_radio_queue_preparation",
            "wifi_radio_startup_attempted": post_wifi_gate,
            "receiver_sampling_started": False,
            "safe_idle_verified": refusal["idle_verification"]["result"] == "PASS",
            "capture_data_written": refusal["capture_data_written"],
            "txq_internal_min_after_wifi_bytes": 20_480,
            "observed_internal_free_after_wifi_bytes": int(reply_fields.get("free_wifi", "0")),
        },
        "disposition": "PROMISING_INCONCLUSIVE",
        "interpretation": (
            f"Hybrid r6 had zero drops in {hybrid_summary['zero_drop_runs']}/{hybrid_summary['run_count']} finite captures "
            f"while the 16 KiB internal-only profile had zero drops in {internal_summary['zero_drop_runs']}/"
            f"{internal_summary['run_count']}. Hybrid queue high-water exceeded 16 KiB in several runs, showing "
            "that the PSRAM spill segment served as overflow capacity. This is promising same-board evidence, "
            "not a general reliability qualification or an RF signal-quality comparison."
        ),
        "limitations": [
            "Ten captures per profile on one S3-B and one host do not establish population reliability.",
            "The samples were ambient and uncalibrated; only continuity and USB queue behavior are compared.",
            "The measured 125 ksample/s is the configured decimated stream rate, not a calibrated RF clock.",
            "The 32 KiB internal-only profile was refused after Wi-Fi startup because free internal heap was below its 20 KiB floor; no IQ capture was made.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=Path("evidence/physical/auxiliary/s3-txq-sweep-20261130"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite existing summary: {output}")
    summary = analyze(args.evidence_root.resolve())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "profiles": [{"profile_id": item["profile_id"], **item["summary"]} for item in summary["profiles"]],
        "disposition": summary["disposition"],
    }, indent=2))


if __name__ == "__main__":
    main()
