#!/usr/bin/env python3
"""Independently reconcile retained quad-PSRAM, telemetry and finite spool evidence.

This reads exact historical Git objects. It never opens hardware or repeats an
RF/target operation. Original failures and the finite single-board scope remain.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import struct
import zlib

from audit_physical import SOURCE, host_reads, iqstream, read_git, telemetry

PROBE = "evidence/physical/auxiliary/s3-psram-probe-20261130/"
SPOOL = "evidence/physical/auxiliary/s3-spool-20261130/"


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def source_json(repo: Path, path: str) -> tuple[dict, dict]:
    data, source = read_git(repo, path)
    return json.loads(data), source


def verify_artifact(repo: Path, path: str, expected: str) -> tuple[bytes, dict]:
    data, source = read_git(repo, path)
    need(source["sha256"].lower() == expected.lower(), "Original artifact SHA-256 mismatch: " + path)
    return data, source


def stream_run(repo: Path, directory: str) -> dict:
    original, receipt = source_json(repo, directory + "com27-iqs-telemetry-experiment.json")
    capture = original["iqs_stream"]
    sources = {"receipt": receipt}
    raw, sources["iqs"] = verify_artifact(repo, directory + capture["artifact"], capture["artifact_sha256"])
    frames, samples = iqstream(raw)
    declared = capture["transport_telemetry"]
    binary, sources["telemetry"] = verify_artifact(repo, directory + declared["artifact"], declared["artifact_sha256"])
    records, queue = telemetry(binary)
    need(samples["frames"] == capture["frames_received"] and samples["samples"] == capture["samples_received"],
         "IQS counts disagree with original receipt")
    need(samples["sample_gap_events"] == capture["sample_index_gap_events"] and
         samples["sequence_gap_events"] == capture["sequence_gap_events"], "IQS gap accounting differs")
    need([f["first_index"] for f in frames] == [r[1] for r in records if r[3]],
         "Device accepted frame identities do not match original IQS")
    for reported, actual in (("frames_enqueued", "frames_enqueued"), ("frames_dropped", "frames_dropped"),
                             ("queue_high_water_bytes", "high_water_bytes"), ("accepted_bytes", "driver_accepted_bytes"),
                             ("capture_elapsed_us", "capture_us")):
        need(declared[reported] == queue[actual], "IQTEL2 field differs: " + reported)
    need(queue["driver_accepted_bytes"] == len(raw), "Device accepted-byte total differs from retained IQS")
    trace = capture["telemetry_host_read_trace"]
    trace_name = trace.get("stored_as", trace["artifact"])
    trace_expected = trace.get("stored_sha256", trace["artifact_sha256"])
    encoded, sources["host_read_trace"] = verify_artifact(repo, directory + trace_name, trace_expected)
    decoded = gzip.decompress(encoded) if trace_name.endswith(".gz") else encoded
    if trace.get("uncompressed_sha256"):
        need(hashlib.sha256(decoded).hexdigest().upper() == trace["uncompressed_sha256"].upper(),
             "Uncompressed original host trace identity differs")
    reads = host_reads(decoded, len(raw))
    elapsed = capture["host_stream_wall_seconds"]
    payload_bps = samples["samples"] * 2 / elapsed
    need(abs(payload_bps - capture["host_payload_goodput_bytes_per_second"]) < 1e-6,
         "Original payload rate arithmetic differs")
    need(capture["idle_verification"]["result"] == "PASS" and
         "radio=off" in capture["idle_verification"]["reply"], "Original post-capture safe idle unavailable")
    return {"run": directory.rstrip("/").split("/")[-1], "original_result": capture["result"],
            "firmware_image_sha256": original["firmware_image_sha256"].lower(), "iqs": samples,
            "telemetry": queue, "host_read_span": reads,
            "original_capture_window_payload_bps": payload_bps,
            "original_capture_window_seconds": elapsed,
            "radio_off": "VERIFIED_IN_RETAINED_RECEIPT_NOT_REEXECUTED", "sources": sources}


def spool_run(repo: Path, run: str) -> dict:
    directory = SPOOL + run + "/"
    original, receipt = source_json(repo, directory + "receipt.json")
    sources = {"receipt": receipt}
    data, sources["iqs"] = verify_artifact(repo, directory + original["iqs_file"]["name"], original["iqs_file"]["sha256"])
    envelope, sources["envelope"] = verify_artifact(repo, directory + original["spool_file"]["name"], original["spool_file"]["sha256"])
    frames, samples = iqstream(data)
    need(len(envelope) == 88 + len(data) + 52 and envelope[88:-52] == data,
         "SPH1/SPF1 body does not exactly preserve the separately archived IQS")
    h = struct.unpack_from("<4sHH16sIIQIIIQIIIHBBBBHII", envelope)
    f = struct.unpack_from("<4sHH16sIIQIII", envelope, len(envelope) - 52)
    need(h[0:3] == (b"SPH1", 1, 88) and f[0:3] == (b"SPF1", 1, 52), "Spool framing version differs")
    need(zlib.crc32(envelope[:84]) == h[-1] and zlib.crc32(envelope[-52:-4]) == f[-1],
         "Spool header/footer CRC mismatch")
    need(h[3] == f[3] == bytes.fromhex(original["capture_id"]) and any(h[3]), "Spool capture identity differs")
    need(h[4] == 0x3f and h[8] == h[9] == 0 and h[19] == 7 and f[4] == 1,
         "Original complete/off/overflow/drop/guard flags differ")
    capture = original["capture"]
    need(h[5] == f[5] == len(frames) == capture["frames"] and
         h[6] == f[6] == samples["samples"] == capture["complex_samples"] and
         h[7] == f[7] == len(data) == capture["raw_iqs_bytes"], "Spool exact counts differ")
    need(h[10] == capture["duration_us"] and 0 < h[10] <= 5000000 and h[11] == 4500,
         "Spool finite capture timing differs")
    need(h[12:18] == (capture["center_mhz"], 16000000, 128, 8, 7, 6) and h[18] == 0,
         "Spool recorded acquisition configuration differs")
    need(h[20] == f[8] == zlib.crc32(data) == int(capture["stream_crc32"], 16), "Spool stream CRC differs")
    need(samples["sample_gap_events"] == 0 and samples["missing_samples"] == 0 and
         samples["acquisition_gap_flag_frames"] == samples["raw_drop_flag_frames"] == 0,
         "Finite spool original samples are discontinuous")
    for field in ("initial_safeinfo", "after_capture_safeinfo", "final_safeinfo"):
        need("radio=off wifi_initialized=0 wifi_started=0" in original[field], "Original radio-off receipt missing")
    need("overflow=0 dropped=0 guards=7 rx_off=1" in original["readiness_line"], "Original READY proof differs")
    return {"run": run, "capture_id": original["capture_id"], "original_result": original["result"],
            "firmware_image_sha256": original["candidate_sha256"].lower(), "iqs": samples,
            "device_capture_us": h[10], "nominal_sample_rate_hz": 125000,
            "capture_host_seconds": original["capture_host_elapsed_s"],
            "deferred_export_host_seconds": original["export_host_elapsed_s"],
            "deferred_envelope_bps": len(envelope) / original["export_host_elapsed_s"],
            "envelope_bytes": len(envelope), "whole_iqs_crc32": f"{h[20]:08x}",
            "envelope_iqs_bytes_exact": True, "header_footer_crc_valid": True,
            "radio_off": "VERIFIED_IN_RETAINED_RECEIPT_NOT_REEXECUTED", "sources": sources}


def main() -> None:
    if not __debug__:
        raise RuntimeError("Qualification parsers require Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    qualification, qualification_source = source_json(args.repo, PROBE + "qualification.json")
    memory, memory_source = source_json(args.repo, PROBE + "com27-memory-result.json")
    info = next(x for x in memory["records"] if x["type"] == "info")
    blocks = [x for x in memory["records"] if x["type"] == "block"]
    releases = [x for x in memory["records"] if x["type"] == "released"]
    refusal = [x for x in memory["records"] if x["type"] == "allocation"]
    need(memory["result"] == "PASS" and info["mode"] == "quad" and info["clock_mhz"] == 40 and
         info["physical_bytes"] == info["heap_total"] == 2 * 1024 * 1024 and info["initialized"],
         "Retained applicable PSRAM probe configuration differs")
    need(len(blocks) == 9 and {x["bytes"] for x in blocks} == {14536, 65536, 1048576} and
         all(x["external"] and not x["errors"] and not x["zero_errors"] for x in blocks),
         "Retained PSRAM pattern check differs")
    need(len(releases) == 3 and all(x["heap_free_before"] == x["heap_free_after"] for x in releases),
         "Retained PSRAM allocation release did not restore the recorded free count")
    need(len(refusal) == 1 and refusal[0]["injected"] and not refusal[0]["allocated"],
         "Retained PSRAM allocation refusal missing")
    need(all(not x.get("radio_initialized", False) for x in memory["records"]), "Memory probe unexpectedly initialized radio")
    memory_result = {"source": memory_source, "firmware_image_sha256": memory["image_sha256"].lower(),
                     "reported_info": info, "reported_pattern_blocks": blocks, "reported_releases": releases,
                     "injected_allocation_refusal": refusal[0],
                     "evidence_limit": "Source-authenticated retained physical result; memory patterns are not reexecuted by this audit."}
    performance = []
    for number in (1, 2):
        retained, source = source_json(args.repo, PROBE + f"com27-memory-performance-{number}.json")
        machine = next(x for x in retained["records"] if x["type"] == "info")
        need(retained["result"] == "PASS" and machine["cpu_mhz"] == 240 and machine["psram_mhz"] == 40 and
             machine["physical_bytes"] == 2097152 and not machine["radio_initialized"],
             "Retained memory-kernel configuration differs")
        kernels = []
        for row in retained["records"]:
            if row["type"] not in ("record_write", "stream_write"):
                continue
            need(row["repetitions"] == 31 and row["errors"] == 0 and
                 row["min_cycles"] <= row["median_cycles"] <= row["max_cycles"],
                 "Retained memory-kernel counters differ")
            derived = dict(row)
            derived["median_us_at_configured_cpu"] = row["median_cycles"] / machine["cpu_mhz"]
            if row["type"] == "record_write":
                derived["median_cycles_per_record"] = row["median_cycles"] / row["records"]
            else:
                derived["cached_store_loop_mib_per_second"] = row["bytes"] / (1 << 20) * 1000000 / derived["median_us_at_configured_cpu"]
            expected = retained["analysis"][len(kernels)]
            for name, value in derived.items():
                need((abs(value - expected[name]) < 1e-9 if isinstance(value, float) else value == expected[name]),
                     "Memory-kernel analysis arithmetic differs: " + name)
            need(expected == qualification["memory_runs"][number - 1]["kernels"][len(kernels)],
                 "Original memory qualification summary differs")
            kernels.append(derived)
        need(len(kernels) == 6, "Unexpected retained memory-kernel count")
        performance.append({"run": number, "source": source, "reported_machine": machine,
                            "firmware_image_sha256": retained["image_sha256"].lower(), "kernels": kernels,
                            "scope": retained["scope"]})
    probes = []
    for number in range(1, 4):
        row = stream_run(args.repo, PROBE + f"quad-iqtel2-run{number}/")
        q = qualification["receiver_runs"][number - 1]
        need(row["iqs"]["samples"] == q["samples"] and row["iqs"]["frames"] == q["frames"] and
             row["telemetry"]["capture_us"] == q["capture_elapsed_us"], "Original qualification summary differs")
        probes.append(row)
        print(f"quad-iqtel2-run{number}: original IQS, device records and host trace agree", flush=True)
    need(sum(r["iqs"]["samples"] for r in probes) == qualification["total_samples"] == 1687813,
         "Three-run foundation sample total differs")
    need(all(r["iqs"]["sample_gap_events"] == 0 and r["telemetry"]["frames_dropped"] == 0 for r in probes),
         "Foundational telemetry population contains a reported loss")
    spools = []
    for run in ("first-S3-B", "comparison-02-spool", "comparison-03-spool", "comparison-06-spool"):
        spools.append(spool_run(args.repo, run))
        print(f"{run}: exact IQS identity, envelope CRCs and original off/guard records agree", flush=True)
    need(spools[0]["iqs"]["samples"] == 562616, "First retained finite spool count differs")
    comparison, comparison_source = source_json(args.repo, SPOOL + "comparison-summary.json")
    streams = [stream_run(args.repo, SPOOL + run + "/")
               for run in ("comparison-01-stream", "comparison-04-stream", "comparison-05-stream")]
    need(sum(r["telemetry"]["frames_dropped"] == 0 for r in streams) == 2 and
         sum(r["telemetry"]["frames_dropped"] for r in streams) == 2 and
         comparison["comparison_result"] == "INCONCLUSIVE", "Original paired pilot adverse result differs")
    for row in streams + spools[1:]:
        declared = next(x for x in comparison["runs"] if x["run"] == row["run"])
        need(declared["frame_count"] == row["iqs"]["frames"] and declared["complex_samples"] == row["iqs"]["samples"],
             "Paired pilot summary counts differ")
    restorations = []
    for name in ("restore-S3-B-baseline.json", "restore-S3-B-baseline-after-comparison.json"):
        restored, source = source_json(args.repo, SPOOL + name)
        need(restored["result"] == "PASS" and restored["rom_identity_verified"] and
             restored["app_write_verified"] and restored["post_flash_status_verified"] and
             not restored["bootloader_partition_nvs_otp_writes"] and
             restored["image_sha256"].lower() == probes[0]["firmware_image_sha256"] and
             "radio=off wifi_initialized=0 wifi_started=0" in restored["safeinfo_reply"],
             "Retained restoration baseline identity or safe state differs")
        restorations.append({"source": source, "historical_result": restored["result"],
                             "restored_image_sha256_from_receipt": restored["image_sha256"].lower(),
                             "image_bytes_from_receipt": restored["image_bytes"],
                             "finished_utc": restored["finished_utc"],
                             "app_write_and_safe_state_verified_in_receipt": True,
                             "current_hardware_state": "NOT_INFERRED"})
    report = {"schema": "sri-archived-foundation-audit/1", "classification": "ARCHIVED_PHYSICAL_FOUNDATION_REANALYSIS",
              "source_commit": SOURCE, "laboratory_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "independent_parser_sha256": hashlib.sha256(Path(__file__).with_name("audit_physical.py").read_bytes()).hexdigest(),
              "qualification_source": qualification_source, "memory_probe": memory_result,
              "retained_memory_kernel_arithmetic": performance, "retained_restoration_receipts": restorations,
              "quad_telemetry": probes, "finite_spool": spools, "paired_stream_pilot": streams,
              "paired_pilot_source": comparison_source, "paired_pilot_original_disposition": comparison["comparison_result"],
              "summary": {"applicable_reported_physical_psram_bytes": info["physical_bytes"],
                  "quad_telemetry_samples": sum(r["iqs"]["samples"] for r in probes),
                  "quad_telemetry_frames": sum(r["iqs"]["frames"] for r in probes),
                  "quad_capture_window_payload_bps_median": statistics.median(r["original_capture_window_payload_bps"] for r in probes),
                  "first_spool_samples": spools[0]["iqs"]["samples"], "zero_gap_spools_audited": len(spools),
                  "paired_stream_zero_drop_runs": 2, "paired_stream_runs": 3, "paired_stream_dropped_frames": 2,
                  "all_original_iqs_frames": sum(r["iqs"]["frames"] for r in probes + spools + streams),
                  "all_original_iqs_samples": sum(r["iqs"]["samples"] for r in probes + spools + streams)},
              "interpretation": [
                  "These are distinct finite historical populations on the applicable S3-B specimen; they do not establish population reliability.",
                  "Payload and framed throughput use different byte counts and explicitly named timing spans.",
                  "Spool transfer is deferred until after capture/radio-off and is not sustained simultaneous RX/export throughput.",
                  "Paired pilot ambient RF was not identical; preserve its original INCONCLUSIVE disposition and the failed streaming run.",
                  "Header/footer/stream CRC validates transfer integrity; SHA-256 plus Git blob remains the data identity. CRC is not a unique capture identifier.",
                  "Existing receiver frequency fields are retained as recorded; the new candidate snapshots frequency at capture start separately.",
                  "No current port or board identity, RF calibration, physical execution or hardware activation is inferred."],
              "new_target_execution": "NOT_RUN", "new_physical_acquisition": "NOT_RUN"}
    (args.output / "foundation-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", **report["summary"]}), flush=True)


if __name__ == "__main__":
    main()
