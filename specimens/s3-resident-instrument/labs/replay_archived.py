#!/usr/bin/env python3
"""Replay exact retained physical IQS populations through the native C graph.

This is REPLAY_OF_ARCHIVED_PHYSICAL_INPUT, never new RF or target execution.
The independent Python parser validates original framing and raw/event bytes.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import csv
import hashlib
import functools
import math
import json
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import zlib

SOURCE = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
PREFIX = "evidence/physical/auxiliary/s3-txq-sweep-20261130/"
PROFILES = ("raw-reference", "spectral-fast", "spectral-hires", "channel", "multichannel", "event", "hybrid", "diagnostic")
RETAIN = {"pilot-txq32768-hybrid-r6-run01", "pilot-txq16384-r5-run01"}


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def git_bytes(repo: Path, path: str) -> tuple[bytes, dict]:
    data = subprocess.check_output(["git", "-C", str(repo), "show", SOURCE + ":" + path])
    blob = subprocess.check_output(["git", "-C", str(repo), "rev-parse", SOURCE + ":" + path], text=True).strip()
    return data, {"source_commit": SOURCE, "path": path, "git_blob": blob, "bytes": len(data), "sha256": sha(data)}


class Original:
    def __init__(self, data: bytes, epoch: int):
        self.data = data
        self.frames: list[dict] = []
        self.payloads: list[bytes] = []
        self.starts: list[int] = []
        self.segments: dict[int, tuple[int, int]] = {}
        self.samples = self.missing_samples = self.sample_gaps = self.sequence_gaps = self.missing_records = 0
        self.raw_drop_flags = self.gain_changes = 0
        offset = 0
        previous = None
        while offset < len(data):
            need(len(data) - offset >= 28, "Truncated original IQS header")
            magic, seq, first, count, bits, flags, dec, gain, shift = struct.unpack_from("<4sIQHBBHBB", data, offset)
            need(magic == b"IQS1" and bits == 8 and 0 < count <= 512 and flags & ~3 == 0,
                 "Unsupported original IQS header")
            need(dec == 128 and shift == 7, "Archived campaign configuration differs")
            size = 28 + 2 * count
            need(size <= len(data) - offset, "Truncated original IQS payload")
            need(zlib.crc32(data[offset:offset + size - 4]) == struct.unpack_from("<I", data, offset + size - 4)[0],
                 "Original IQS CRC failure")
            gap = bool(flags & 1)
            if previous is not None:
                delta = (seq - previous["sequence"]) & 0xffffffff
                end = int(previous["first_index"]) + previous["count"]
                need(0 < delta < 0x80000000 and first >= end, "Original IQS reordering")
                gap |= delta != 1 or first != end
                if first != end:
                    self.sample_gaps += 1
                    self.missing_samples += first - end
                if delta != 1:
                    self.sequence_gaps += 1
                    self.missing_records += delta - 1
                self.gain_changes += gain != previous["gain"]
                if gap:
                    epoch += 1
            descriptor = {"sequence": seq, "first_index": str(first), "count": count,
                          "decimation": dec, "bits": bits, "flags": flags,
                          "gain": gain, "shift": shift, "mapped_epoch": epoch}
            self.frames.append(descriptor)
            self.starts.append(first)
            self.payloads.append(data[offset + 24:offset + size - 4])
            self.samples += count
            self.raw_drop_flags += bool(flags & 2)
            segment_start = self.segments.get(epoch, (first, first))[0]
            self.segments[epoch] = (segment_start, first + count)
            previous = descriptor
            offset += size
        need(bool(self.frames), "Empty original IQS population")

    def span(self, first: int, count: int, epoch: int, stride: int = 1) -> None:
        need(epoch in self.segments and count > 0 and stride > 0, "Unknown output segment or dimensions")
        low, high = self.segments[epoch]
        need(low <= first and first + (count - 1) * stride < high, "Output crosses an original discontinuity or source bound")

    def original_bytes(self, first: int, count: int, epoch: int) -> bytes:
        self.span(first, count, epoch)
        result = bytearray()
        while count:
            frame = bisect.bisect_right(self.starts, first) - 1
            need(frame >= 0 and self.frames[frame]["mapped_epoch"] == epoch, "Wrong original source epoch")
            relative = first - self.starts[frame]
            available = self.frames[frame]["count"] - relative
            need(available > 0, "Requested a missing original sample")
            n = min(count, available)
            result += self.payloads[frame][relative * 2:(relative + n) * 2]
            first += n
            count -= n
        return bytes(result)


def validate_records(data: bytes, original: Original, generation: int, profile: str) -> dict:
    offset = 0
    kinds: collections.Counter = collections.Counter()
    next_sequence: dict[int, int] = {}
    lane_bytes = [0, 0, 0]
    lane_records = [0, 0, 0]
    raw_ranges = []
    event_chunks: dict[tuple, list[tuple]] = collections.defaultdict(list)
    configs = []
    channel_counts: collections.Counter = collections.Counter()
    raw_pairs = event_pairs = 0
    config_id = None
    while offset < len(data):
        need(len(data) - offset >= 64, "Truncated SRI header")
        h = data[offset:offset + 64]
        need(h[:4] == b"SRI2" and h[4] == 1 and struct.unpack_from("<H", h, 8)[0] == 64, "Unexpected SRI framing")
        kind, flags, encoding = h[5], struct.unpack_from("<H", h, 6)[0], struct.unpack_from("<H", h, 10)[0]
        length, sequence, gen, epoch, cfg = struct.unpack_from("<5I", h, 12)
        first, timestamp = struct.unpack_from("<2Q", h, 32)
        rate, stride, count, crc = struct.unpack_from("<4I", h, 48)
        need(1 <= kind <= 8 and length <= 4096 and offset + 64 + length <= len(data), "Invalid SRI dimensions")
        payload = data[offset + 64:offset + 64 + length]
        need(zlib.crc32(payload, zlib.crc32(h[:60])) == crc, "SRI record CRC failure")
        need(flags & 28 == 8 and gen == generation and rate == 125000 and timestamp == 0,
             "Source label, generation, nominal rate or unknown timestamp changed")
        if config_id is None:
            config_id = cfg
        need(cfg == config_id, "Processing configuration changed inside a case")
        lane = 0 if kind in (4, 6) else 2 if kind in (1, 3) else 1
        need(sequence == next_sequence.get(lane, 0), "Unexpected output sequence loss/reorder")
        next_sequence[lane] = (sequence + 1) & 0xffffffff
        lane_bytes[lane] += 64 + length
        lane_records[lane] += 1
        kinds[kind] += 1
        if kind == 1:
            need(encoding == 1 and stride == 1 and length == count * 2, "Invalid raw encoding")
            need(payload == original.original_bytes(first, count, epoch), "Original raw bytes changed")
            raw_ranges.append((first, count, epoch))
            raw_pairs += count
        elif kind == 4:
            need(encoding == 5 and stride == 1 and length == 28 + count * 2, "Invalid event encoding")
            event_id, trigger, total, chunk_offset, event_flags = struct.unpack_from("<QQIII", payload)
            need(event_id > 0 and chunk_offset + count <= total and first >= chunk_offset, "Invalid event offset")
            need(payload[28:] == original.original_bytes(first, count, epoch), "Original event bytes changed")
            original.span(trigger, 1, epoch)
            key = (epoch, event_id, first - chunk_offset, trigger, total, event_flags)
            event_chunks[key].append((chunk_offset, count))
            event_pairs += count
        elif kind == 3:
            need(encoding == 7 and length == 20 + count * 4, "Expected compact channel IQ16")
            channel_id, delay, center, output_rate, channel_flags = struct.unpack_from("<IIffI", payload)
            need(abs(output_rate - rate / stride) < 1e-4 and abs(center) < rate / 2,
                 "Channel interpretation differs from declared rate/stride")
            original.span(first, count, epoch, stride)
            channel_counts[channel_id] += count
        elif kind == 2:
            need(encoding == 2 and length == count and count in (64, 128, 256, 512, 1024, 2048), "Spectrum dimensions")
            original.span(first, 1, epoch)
        else:
            need(encoding == 4, "Expected JSON metadata")
            value = json.loads(payload)
            if kind == 7:
                need(value["profile"] == profile and value["config_id"] == cfg and value["acquisition_config_id"] == 0,
                     "Lost original unknown configuration convention")
                configs.append(value)
        offset += 64 + length
    need(bool(configs), "Missing processing configuration")
    if profile == "raw-reference":
        expected = [(int(f["first_index"]), f["count"], f["mapped_epoch"]) for f in original.frames]
        need(raw_ranges == expected, "Raw coverage does not match all original frames")
    for key, chunks in event_chunks.items():
        expected = 0
        for start, count in sorted(chunks):
            need(start == expected, "Missing/overlapping event export chunk")
            expected += count
        need(expected == key[4], "Incomplete delivered event record set")
        original.span(key[2], key[4], key[0])
    return {"records_by_kind": dict(kinds), "lane_bytes": lane_bytes, "lane_records": lane_records,
            "raw_pairs_verified": raw_pairs, "event_pairs_verified": event_pairs,
            "events_with_complete_export": len(event_chunks), "channel_samples": dict(channel_counts),
            "processing_config_id": config_id, "configuration": configs[0],
            "original_raw_event_bytes_exact": True, "all_crc_valid": True,
            "output_sequences_contiguous": True, "all_source_timestamps_unknown_zero": True}



@functools.lru_cache(maxsize=4)
def dft_coefficients(size: int) -> tuple[tuple[complex, ...], ...]:
    # Independent O(N^2) direct transform; no production FFT or NumPy reuse.
    return tuple(tuple(complex(math.cos(-2 * math.pi * k * j / size),
                               math.sin(-2 * math.pi * k * j / size))
                       for j in range(size)) for k in range(size))


def direct_dft_observations(data: bytes, original: Original, config: dict) -> dict:
    size, hop, averages = config["fft"], config["hop"], config["averages"]
    window = [1.0 if config["window"] == "rect" else 0.5 - 0.5 * math.cos(2 * math.pi * j / size)
              for j in range(size)]
    normalization = sum(window) ** 2
    matrix = dft_coefficients(size)
    seen = set()
    results = []
    offset = 0
    while offset < len(data):
        header = data[offset:offset + 64]
        length = struct.unpack_from("<I", header, 12)[0]
        epoch = struct.unpack_from("<I", header, 24)[0]
        if header[5] == 2 and epoch not in seen:
            seen.add(epoch)
            first = struct.unpack_from("<Q", header, 32)[0]
            powers = [0.0] * size
            for observation in range(averages):
                pairs = struct.iter_unpack("bb", original.original_bytes(first + observation * hop, size, epoch))
                values = [complex(i, q) * window[j] / 128 for j, (i, q) in enumerate(pairs)]
                for bin_number, coefficients in enumerate(matrix):
                    result = sum(value * coefficient for value, coefficient in zip(values, coefficients))
                    powers[bin_number] += (result.real ** 2 + result.imag ** 2) / normalization / averages
            codes = [0 if power <= 0 else max(0, min(255, math.floor((10 * math.log10(power) + 100) * 255 / 104 + 0.5)))
                     for power in powers]
            actual = data[offset + 64:offset + 64 + length]
            need(len(actual) == size, "DFT bin count changed")
            delta = [abs(a - b) for a, b in zip(actual, codes)]
            maximum = max(delta)
            need(maximum <= 1, "Archived full-bin direct DFT exceeds one compressed-code tolerance")
            results.append({"epoch": epoch, "first_index": str(first), "fft": size, "hop": hop,
                "averages": averages, "bin_comparisons": size, "max_abs_log_code_delta": maximum,
                "exact_code_matches": delta.count(0), "direct_dft_code_sha256": sha(bytes(codes)),
                "observed_code_sha256": sha(actual)})
        offset += 64 + length
    return {"method": "independent_float64_complex_direct_DFT_then_declared_Welch_average_and_log_compression",
            "selection": "first_exported_observation_per_contiguous_epoch_of_two_retained_population_files",
            "rows": results, "bin_comparisons": sum(x["bin_comparisons"] for x in results),
            "max_abs_log_code_delta": max((x["max_abs_log_code_delta"] for x in results), default=0),
            "tolerance_codes": 1, "absolute_RF_calibration": "NOT_CLAIMED"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--expected-source", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=PROFILES)
    parser.add_argument("--run", action="append", help="Restrict to explicit retained run ID; default all twenty")
    parser.add_argument("--direct-dft", action="store_true", help="Check first spectrum row in each selected archived epoch with independent direct DFT")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    engine = args.output / ("sri_host.exe" if args.engine.suffix == ".exe" else "sri_host")
    shutil.copyfile(args.engine, engine)
    engine.chmod(engine.stat().st_mode | 0o111)
    engine = engine.resolve()
    raw, summary_source = git_bytes(args.repo, PREFIX + "comparison-summary-gzip-verified.json")
    source_summary = json.loads(raw)
    selected = [(p, r) for p in source_summary["profiles"] for r in p["runs"]
                if not args.run or r["run_id"] in args.run]
    need(bool(selected), "No retained runs selected")
    cases = []
    sources = []
    progress = args.output / "PROGRESS.json"

    def checkpoint(state: str, **extra: object) -> None:
        progress.write_text(json.dumps({"schema": "sri-archive-replay-progress/1", "state": state,
            "expected_cases": len(selected) * len(args.profiles), "completed_cases": len(cases),
            "source_commit": args.expected_source, **extra}, indent=2) + "\n", encoding="utf-8")

    checkpoint("RUNNING")
    for run_number, (cohort, historical) in enumerate(selected):
        run_id = historical["run_id"]
        directory = args.output / run_id
        directory.mkdir()
        data, source = git_bytes(args.repo, PREFIX + run_id + "/" + historical["artifacts"]["iqs"]["file"])
        need(source["sha256"].upper() == historical["artifacts"]["iqs"]["sha256"], "Original archive identity mismatch")
        original = Original(data, 41)
        need(original.samples == historical["samples_received"] and len(original.frames) == historical["frames_received"],
             "Original archive count mismatch")
        source.update({"run": run_id, "cohort": cohort["profile_id"], "samples": original.samples,
            "frame_count": len(original.frames), "nominal_rate_hz": 125000,
            "mapped_segments": len(original.segments), "missing_samples": original.missing_samples,
            "sample_gap_events": original.sample_gaps, "raw_drop_flag_frames": original.raw_drop_flags,
            "frame_provenance_sha256": sha(canonical(original.frames)),
            "original_firmware_image_sha256": historical["firmware_image_sha256"].lower()})
        sources.append(source)
        input_path = directory / "original.iqs"
        input_path.write_bytes(data)
        (directory / "input-provenance.json").write_text(json.dumps(source, indent=2) + "\n")
        for profile in args.profiles:
            record_path = directory / (profile + ".sri")
            report_path = directory / (profile + ".json")
            generation = 1001 + run_number
            command = [str(engine), "--profile", profile, "--input-iqs", str(input_path.resolve()),
                "--rate", "125000", "--epoch", "41", "--generation", str(generation),
                "--source-config-id", "0", "--export-budget", "65536",
                "--output", str(record_path.resolve()), "--report", str(report_path.resolve())]
            try:
                process = subprocess.run(command, capture_output=True, text=True, timeout=60)
                need(process.returncode == 0, "Native replay failed: " + process.stderr + process.stdout)
                report_data = report_path.read_bytes()
                native = json.loads(report_data)
                need(native["source_commit"] == args.expected_source and native["source_dirty"] is False,
                     "Native source identity mismatch")
                need(native["status"] == "PASS" and native["source_kind"] == "ARCHIVED_IQS_REPLAY"
                     and native["physical_execution"] == "NOT_RUN", "Replay evidence classification changed")
                need(native["input_samples"] == original.samples and native["iqs_source"]["frames"] == original.frames,
                     "Native original frame identity/provenance mismatch")
                iq = native["iqs_source"]
                for name in ("sample_gaps", "missing_samples", "sequence_gaps", "missing_records", "raw_drop_flags", "gain_changes"):
                    need(iq[name] == getattr(original, name), "Native IQS accounting differs: " + name)
                records = record_path.read_bytes()
                verified = validate_records(records, original, generation, profile)
                if args.direct_dft and run_id in RETAIN and verified["records_by_kind"].get(2, 0):
                    verified["direct_dft"] = direct_dft_observations(records, original, verified["configuration"])
                need(native["transport"]["accounting_valid"] and native["transport"]["delivered_bytes"] == len(records),
                     "Native export accounting mismatch")
                for lane in native["transport"]["lanes"]:
                    i = lane["lane"]
                    need(lane["refused_records"] == 0 and lane["pending_bytes"] == 0,
                         "Unexpected export refusal with ample offline service")
                    need(lane["delivered_records"] == verified["lane_records"][i]
                         and lane["delivered_bytes"] == verified["lane_bytes"][i], "Host record count differs from native export")
                case = {"run": run_id, "cohort": cohort["profile_id"], "profile": profile,
                    "generation": generation, "input_samples": original.samples, "input_iqs_sha256": source["sha256"],
                    "input_iqs_bytes": len(data), "input_raw_payload_bytes": original.samples * 2,
                    "output_sri_bytes": len(records), "output_sri_sha256": sha(records),
                    "raw_payload_to_output_ratio": original.samples * 2 / len(records),
                    "output_bytes_per_nominal_input_second": len(records) * 125000 / original.samples,
                    "native_report_sha256": sha(report_data), "native_processing_us": native["processing_us"],
                    "native_source_read_us": native["source_us"], "native_iqs_parser_us": iq["parser_us"],
                    "native_wall_us": native["wall_us"], "graph": native["graph"],
                    "native_memory": native["memory"], "record_validation": verified,
                    "retained_full_outputs": run_id in RETAIN, "status": "PASS", "command": command}
                cases.append(case)
                with (args.output / "cases.jsonl").open("a", encoding="utf-8") as output:
                    output.write(json.dumps(case, separators=(",", ":")) + "\n")
                if run_id not in RETAIN:
                    record_path.unlink()
                    report_path.unlink()
                checkpoint("RUNNING", last_completed={"run": run_id, "profile": profile})
                print(f"{len(cases)}/{len(selected)*len(args.profiles)} {run_id} {profile}: "
                      f"{len(records)} bytes, {verified['events_with_complete_export']} retained events; original identities PASS", flush=True)
            except Exception as exc:
                checkpoint("FAILED", failed_case={"run": run_id, "profile": profile}, error=str(exc))
                raise
        if run_id not in RETAIN:
            input_path.unlink()
    grouped = {}
    for profile in args.profiles:
        rows = [x for x in cases if x["profile"] == profile]
        grouped[profile] = {"cases": len(rows), "input_samples": sum(x["input_samples"] for x in rows),
            "output_bytes": sum(x["output_sri_bytes"] for x in rows),
            "raw_payload_to_output_ratio": sum(x["input_raw_payload_bytes"] for x in rows) / sum(x["output_sri_bytes"] for x in rows),
            "raw_pairs_verified": sum(x["record_validation"]["raw_pairs_verified"] for x in rows),
            "event_pairs_verified": sum(x["record_validation"]["event_pairs_verified"] for x in rows),
            "events_with_complete_export": sum(x["record_validation"]["events_with_complete_export"] for x in rows),
            "median_case_processing_ms": statistics.median(x["native_processing_us"]["total"] / 1000 for x in rows)}
    manifest = {"schema": "sri-archived-physical-replay/1", "evidence": "REPLAY_OF_ARCHIVED_PHYSICAL_INPUT",
        "engine_source_commit": args.expected_source, "engine_sha256": sha(engine.read_bytes()),
        "laboratory_sha256": sha(Path(__file__).read_bytes()), "input_summary_source": summary_source,
        "inputs": sources, "cases": len(cases), "profiles": grouped,
        "case_records_sha256": sha((args.output / "cases.jsonl").read_bytes()),
        "original_unique_samples": sum(x["samples"] for x in sources),
        "independent_direct_dft": {"bin_comparisons": sum(x["record_validation"].get("direct_dft", {}).get("bin_comparisons", 0) for x in cases),
            "max_abs_log_code_delta": max((x["record_validation"].get("direct_dft", {}).get("max_abs_log_code_delta", 0) for x in cases), default=0),
            "enabled": args.direct_dft, "tolerance_codes": 1},
        "interpretation": ["Processing executes native production C on a host; no target or RF operation occurs.",
            "125000 pairs/s is the retained nominal capture request, not a calibrated clock measurement.",
            "Raw/event bytes and all original IQS frame metadata are independently checked; sample gaps are retained as mapped epochs.",
            "Traffic reductions are profile- and population-specific; event detection on unlabeled historical RF has no false-positive/missed-event ground truth.",
            "Host service budget is ample by design; this replay campaign is not a USB capacity or sustained target throughput claim.",
            "SPECTRUM/CHANNEL outputs are derived observations, never replacements for original acquisition samples."],
        "target_execution": "NOT_RUN", "new_physical_acquisition": "NOT_RUN"}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    with (args.output / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        keys = ("run", "cohort", "profile", "input_samples", "output_sri_bytes", "raw_payload_to_output_ratio")
        writer = csv.DictWriter(stream, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: row[k] for k in keys} for row in cases)
    checkpoint("COMPLETE")
    print(json.dumps({"status": "PASS", "cases": len(cases), "source_commit": args.expected_source,
                      "evidence": manifest["evidence"]}), flush=True)


if __name__ == "__main__":
    main()
