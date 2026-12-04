#!/usr/bin/env python3
"""Source-pinned ESP8266 raw-record accounting and an exploratory energy detector.

No serial/device/network access. All source bytes are read with git show from
immutable revisions. The detector is retrospective, not a physical link claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import subprocess
import zlib

import numpy as np

BASE_REF = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
LATEST_REF = "ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0"
PLL_REF = "5d02da6c50889f3b7b7aa23c9603528d5865594e"
PREFILL_DIR = "evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02"
PREFILL_RUN = PREFILL_DIR + "/run-order.json"
PLL_MANIFEST = "evidence/physical/tx/pll-offset-foundation-archive.json"
PLL_SUMMARY = "evidence/physical/tx/pll-offset-rx-tx-screen-20261128.json"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def safe_path(path):
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or "\\" in path or ":" in path:
        raise ValueError("source path must be relative and unambiguous")
    return p.as_posix()


class Source:
    def __init__(self, repo, ref):
        self.repo, self.ref, self.used = Path(repo), ref, {}

    def read(self, path, expected=None):
        path = safe_path(path)
        raw = subprocess.check_output(
            ["git", "-C", str(self.repo), "show", self.ref + ":" + path])
        digest = sha256(raw)
        if expected is not None and digest.lower() != expected.lower():
            raise ValueError("source SHA-256 mismatch: " + path)
        self.used[path] = {"sha256": digest, "bytes": len(raw)}
        return raw

    def json(self, path, expected=None):
        return json.loads(self.read(path, expected))

    def manifest(self):
        return {"revision": self.ref, "files": dict(sorted(self.used.items()))}


def decode_raw32(raw, count):
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ValueError("sample count must be a positive integer")
    if len(raw) != 4 * count:
        raise ValueError("RAW32 byte/sample mismatch")
    words = np.frombuffer(raw, dtype="<u4")
    a = (words & 1023).astype(np.int32)
    b = ((words >> 10) & 1023).astype(np.int32)
    a = np.where(a < 512, a, a - 1024)
    b = np.where(b < 512, b, b - 1024)
    z = (a.astype(np.float64) - 1j * b.astype(np.float64)) / 512
    upper, counts = np.unique(words >> 20, return_counts=True)
    return z, {str(int(k)): int(v) for k, v in zip(upper, counts)}


def rms(z):
    z = np.asarray(z, dtype=np.complex128)
    if z.ndim != 1 or not len(z) or not np.all(np.isfinite(z)):
        raise ValueError("finite nonempty complex vector required")
    return float(np.sqrt(np.mean(z.real ** 2 + z.imag ** 2)))


def centered_metrics(z):
    c = z - np.mean(z)
    left, right = c[:-1], c[1:]
    lag = np.vdot(left, right)
    scale = math.sqrt(float(np.vdot(left, left).real * np.vdot(right, right).real))
    return {
        "centered_rms": rms(c),
        "lag1_coherence": min(1.0, abs(complex(lag)) / scale) if scale else None,
        "slope_cycles_per_sample": float(np.angle(lag) / (2 * np.pi)) if abs(lag) else None,
        "phase_status": "DEFINED_CODE_STATISTIC" if scale and abs(lag) else "UNDEFINED",
        "phase_scope": "Mean-centered code-domain lag angle; not a tone/CFO estimate.",
    }


def geometric_threshold(records):
    off = [float(r["rms"]) for r in records if r["state"] == "source-off"]
    on = [float(r["rms"]) for r in records if r["state"] == "bounded-active"]
    if not off or not on or any(not math.isfinite(x) or x <= 0 for x in off + on):
        raise ValueError("both classes must contain finite positive training RMS")
    maximum_off, minimum_on = max(off), min(on)
    if maximum_off >= minimum_on:
        raise ValueError("training classes overlap; no separating threshold")
    return math.sqrt(maximum_off * minimum_on)


def classifier_score(train, test):
    threshold = geometric_threshold(train)
    return {"threshold": threshold, "correct": sum(
        (r["rms"] > threshold) == (r["state"] == "bounded-active") for r in test),
        "test_count": len(test)}


def validate_binding(expected, row, receipt):
    for k in ("sequence", "block", "pair_id", "pair_order", "prefill",
              "receiver_alias", "source_mode"):
        if row.get(k) != expected.get(k):
            raise ValueError("run row does not match frozen schedule: " + k)
    # Schedule sequence is global; firmware capture_sequence is scoped to the
    # individual acquisition session (all retained 0.1.8 rows report 1).
    # Bind both independently rather than equating their namespaces.
    sequence = row.get("capture_sequence")
    if (not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 1
            or sequence != receipt.get("capture_sequence")
            or sequence != receipt.get("prefill_readback", {}).get("firmware_capture_sequence")):
        raise ValueError("firmware capture sequence binding differs")
    on = row["source_mode"] == "bounded-active"
    if row["source_mode"] not in {"bounded-active", "source-off"}:
        raise ValueError("unknown source condition")
    if receipt.get("source_rf_stimulus_commanded_by_capture_host") is not on:
        raise ValueError("sidecar source condition differs")
    if receipt.get("source_off_control") is not (not on):
        raise ValueError("sidecar source-off condition differs")
    for k in ("raw32_prefill_requested", "raw32_prefill_echoed"):
        if receipt.get(k) != row["prefill"]:
            raise ValueError("prefill condition differs")
    if (receipt.get("capture_port_usb_identity_sha256") != row["receiver_usb_identity_sha256"]
            or receipt.get("capture_port") != row["receiver_port_at_preflight"]):
        raise ValueError("receiver identity/port binding differs")
    if receipt.get("result") != "PASS" or receipt.get("radio_state_after_capture") != "off":
        raise ValueError("capture was not a passing stopped acquisition")
    if receipt.get("device", {}).get("version") != "0.1.8":
        raise ValueError("unexpected receiver version")
    if receipt.get("sample_count") != 2048 or receipt.get("received_sample_count") != 2048:
        raise ValueError("capture count differs from declared experiment")
    if receipt.get("encoding") != "raw32-le-u32":
        raise ValueError("unexpected RAW32 encoding")
    checks = receipt.get("capture_end_checks", {})
    if checks != {"changed": 2048, "guard": 0, "outside": 0, "radio_off": 1}:
        raise ValueError("capture guard/count checks failed")
    pre = receipt.get("prefill_readback", {})
    if (pre.get("result") != "PASS" or pre.get("words_reported") != 2048
            or pre.get("mismatches_reported") != 0
            or pre.get("crc32_host_expected") != pre.get("crc32_reported")):
        raise ValueError("pre-arm pattern readback failed")
    if on:
        ctl = receipt.get("source_control") or {}
        gate = ctl.get("capture_gate_check") or {}
        if (gate.get("tx_active_readback") is not True
                or gate.get("tone_gate_register_readback") is not True
                or ctl.get("finish", {}).get("shutdown_checks_passed") is not True):
            raise ValueError("active source readback/stop checks failed")
    for key in ("source_status_before", "source_status_after"):
        if row.get(key, {}).get("radio_off_verified") is not True:
            raise ValueError("source off-control status not verified")


def analyze_prefill(source):
    run = source.json(PREFILL_RUN)
    plan = source.json(run["preregistration_file"], run["preregistration_sha256"])
    schedule = plan["schedule"]
    captures = run["captures"]
    if len(schedule) != 32 or len(captures) != 32 or run["expected_schedule"] != schedule:
        raise ValueError("32-row frozen schedule mismatch")
    if [r["sequence"] for r in schedule] != list(range(1, 33)):
        raise ValueError("noncontiguous schedule")
    if run["completed_sequence_count"] != 32 or not run["all_devices_radio_off_verified"]:
        raise ValueError("incomplete acquisition")
    rows = []
    for expected, row in zip(schedule, captures):
        receipt_path = PREFILL_DIR + "/" + safe_path(row["capture_receipt_file"])
        receipt = source.json(receipt_path, row["capture_receipt_sha256"])
        validate_binding(expected, row, receipt)
        payload_path = PREFILL_DIR + "/" + safe_path(row["payload_file"])
        raw = source.read(payload_path, row["payload_sha256"])
        if sha256(raw).lower() != receipt["payload_sha256"].lower():
            raise ValueError("sidecar payload SHA differs")
        if len(raw) != receipt["payload_bytes"]:
            raise ValueError("sidecar payload length differs")
        crc = format(zlib.crc32(raw) & 0xffffffff, "08X")
        if crc != receipt["payload_crc32_actual"] or crc != receipt["payload_crc32_expected"]:
            raise ValueError("RAW32 CRC mismatch")
        z, upper = decode_raw32(raw, row["sample_count"])
        rows.append({
            "sequence": row["sequence"], "board": row["receiver_alias"],
            "block": row["block"], "prefill": row["prefill"], "pair": row["pair_id"],
            "state": row["source_mode"], "path": payload_path, "sha256": sha256(raw),
            "sample_count": len(z), "upper12_histogram": upper,
            "rms": rms(z), **centered_metrics(z),
        })
    pairs = []
    for pair in sorted({r["pair"] for r in rows}):
        rr = [r for r in rows if r["pair"] == pair]
        if len(rr) != 2 or {r["state"] for r in rr} != {"source-off", "bounded-active"}:
            raise ValueError("unpaired source labels")
        on = next(r for r in rr if r["state"] == "bounded-active")
        off = next(r for r in rr if r["state"] == "source-off")
        if off["rms"] <= 0 or off["centered_rms"] <= 0:
            raise ValueError("zero denominator in paired response")
        pairs.append({"pair": pair, "board": on["board"], "block": on["block"],
            "raw_rms_ratio": on["rms"] / off["rms"],
            "centered_rms_ratio": on["centered_rms"] / off["centered_rms"]})
    groups = {}
    for board in ("A", "C", "all"):
        rr = [r for r in rows if board == "all" or r["board"] == board]
        pp = [p for p in pairs if board == "all" or p["board"] == board]
        on = [r for r in rr if r["state"] == "bounded-active"]
        off = [r for r in rr if r["state"] == "source-off"]
        groups[board] = {
            "pair_count": len(pp),
            "active_higher_raw_count": sum(p["raw_rms_ratio"] > 1 for p in pp),
            "active_higher_centered_count": sum(p["centered_rms_ratio"] > 1 for p in pp),
            "raw_ratio_median": float(np.median([p["raw_rms_ratio"] for p in pp])),
            "raw_ratio_min": min(p["raw_rms_ratio"] for p in pp),
            "raw_ratio_max": max(p["raw_rms_ratio"] for p in pp),
            "centered_ratio_median": float(np.median([p["centered_rms_ratio"] for p in pp])),
            "centered_ratio_min": min(p["centered_rms_ratio"] for p in pp),
            "centered_ratio_max": max(p["centered_rms_ratio"] for p in pp),
            "minimum_active_rms": min(r["rms"] for r in on),
            "maximum_off_rms": max(r["rms"] for r in off),
            "minimum_active_over_maximum_off": min(r["rms"] for r in on) / max(r["rms"] for r in off),
        }
    folds = []
    for board in ("A", "C"):
        for block in range(1, 5):
            train = [r for r in rows if r["board"] == board and r["block"] != block]
            test = [r for r in rows if r["board"] == board and r["block"] == block]
            folds.append({"board": board, "held_out_block": block,
                          **classifier_score(train, test)})
    transfers = []
    for board in ("A", "C"):
        transfers.append({"training_board": board, "testing_board": "C" if board == "A" else "A",
            **classifier_score([r for r in rows if r["board"] == board],
                               [r for r in rows if r["board"] != board])})
    return {
        "claim_class": "DERIVED-POSTHOC",
        "scope": "Same-campaign retrospective code-domain classification; no prospective validation.",
        "capture_count": len(rows), "rows": rows, "pairs": pairs, "groups": groups,
        "leave_one_block_out": folds, "cross_board_threshold": transfers,
        "prospective_candidate": {
            "metric": "sqrt(mean((signed10_A/512)^2+(signed10_B/512)^2))",
            "threshold": 0.16,
            "decision": "source-associated candidate when metric > threshold",
            "selection": "Chosen after this dataset; freeze before a new independent acquisition.",
            "requirement": "Reject invalid count/CRC/hash/source-condition records before scoring.",
            "not_established": "sensitivity, RF amplitude, arbitrary traffic detection, symbol or payload decoding",
        },
    }


def circular_delta(a, b):
    return (b - a + 0.5) % 1.0 - 0.5


def analyze_pll(base_source, historical_source):
    manifest = base_source.json(PLL_MANIFEST)
    published = base_source.json(PLL_SUMMARY)
    if manifest["source_commit"] != historical_source.ref:
        raise ValueError("historical PLL source revision mismatch")
    rows = []
    for label, comparison_path in manifest["comparison_files"].items():
        comparison = historical_source.json(comparison_path)
        for role in ("active", "baseline"):
            for receipt_path in comparison[role + "_captures"]:
                path = receipt_path.removesuffix(".capture.json") + ".cf32"
                raw = historical_source.read(path)
                blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
                if blob != manifest["git_blob_sha1"][path]:
                    raise ValueError("historical CF32 Git blob mismatch")
                metadata = historical_source.json(path + ".json")
                z = np.frombuffer(raw, dtype="<c8")
                if len(raw) % 8 or len(z) != metadata["sample_count"] or not np.all(np.isfinite(z)):
                    raise ValueError("invalid CF32 record")
                spectrum = np.abs(np.fft.fft(z.astype(np.complex128) * np.hanning(len(z)))) ** 2
                peak = float(np.fft.fftfreq(len(z))[int(np.argmax(spectrum))])
                rows.append({"label": label, "role": role, "path": path,
                    "sha256": sha256(raw), "sample_count": len(z), "rms": rms(z),
                    "peak_cycles_per_sample": peak, "sample_rate_hz": metadata["sample_rate_hz"],
                    "interval_jitter_rms_fraction": metadata.get("interval_jitter_rms_fraction")})
    center = float(np.median([r["peak_cycles_per_sample"] for r in rows
                             if r["label"] == "center" and r["role"] == "active"]))
    groups = {}
    for label in manifest["comparison_files"]:
        on = [r for r in rows if r["label"] == label and r["role"] == "active"]
        off = [r for r in rows if r["label"] == label and r["role"] == "baseline"]
        shifts = [circular_delta(center, r["peak_cycles_per_sample"]) * r["sample_rate_hz"] for r in on]
        median_shift = float(np.median(shifts))
        previous = published["groups"][label]["median_measured_circular_frequency_shift_hz"]
        groups[label] = {"relative_shifts_hz": shifts,
            "median_shift_hz": median_shift, "published_shift_hz": previous,
            "difference_from_published_hz": median_shift - previous,
            "minimum_active_over_maximum_off_rms": min(r["rms"] for r in on) / max(r["rms"] for r in off)}
    tx = (groups["tx_plus4"]["median_shift_hz"] - groups["tx_minus4"]["median_shift_hz"]) / 8
    rx = (groups["rx_plus4"]["median_shift_hz"] - groups["rx_minus4"]["median_shift_hz"]) / 8
    return {"claim_class": "DERIVED_FROM_RETAINED_CAPTURE",
        "rows": rows, "groups": groups, "tx_endpoint_slope_hz_per_unit": tx,
        "rx_endpoint_slope_hz_per_unit": rx,
        "fractional_absolute_slope_difference": abs(tx + rx) / ((abs(tx) + abs(rx)) / 2),
        "limits": ["Hz uses timestamp-derived estimator output cadence, not calibrated RF.",
                   "Only -4,0,+4 on one axis at a time; no full-range linearity or factorial interaction test.",
                   "Order, jitter and drift can confound unequal endpoint slopes; no causal hardware asymmetry claim."]}




def verify_channel_comparison_bytes(path, raw, expected):
    """Explain this historical JSON digest discrepancy without relaxing raw checks.

    The 2026-11-28 channel manifests hash CRLF serializations, while the Git
    objects already contain LF. Accept only exact bytes or an exact SHA-256
    match after LF->CRLF reconstruction of an LF-only comparison JSON.
    No semantic canonicalization, whitespace trimming or binary fallback.
    """
    path = safe_path(path)
    if (not path.startswith("evidence/physical/tx/board-a-rx014-board-b-toneburst-")
            or not path.endswith(".comparison.json")):
        raise ValueError("newline audit is restricted to channel comparison JSON")
    if (not isinstance(expected, str) or len(expected) != 64
            or any(c not in "0123456789abcdefABCDEF" for c in expected)):
        raise ValueError("comparison SHA-256 must be 64 hexadecimal digits")
    expected = expected.lower()
    actual = sha256(raw)
    audit = {"path": path, "recorded_sha256": expected,
             "retained_sha256": actual, "retained_bytes": len(raw),
             "lf_count": raw.count(b"\n"), "cr_count": raw.count(b"\r")}
    if actual == expected:
        audit["status"] = "EXACT_BYTES"
        return audit
    if b"\r" not in raw and b"\n" in raw:
        reconstructed = raw.replace(b"\n", b"\r\n")
        reconstructed_sha = sha256(reconstructed)
        if reconstructed_sha == expected:
            audit.update(status="RECORDED_SHA_MATCHES_CRLF_RECONSTRUCTION",
                         reconstruction="LF_TO_CRLF",
                         reconstructed_sha256=reconstructed_sha,
                         reconstructed_bytes=len(reconstructed))
            return audit
    raise ValueError("unexplained channel comparison SHA-256 mismatch: " + path)


def analyze_channels(source):
    """Recompute the 52-record sweep and 24-record focused repeat separately."""
    names = [
        "board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json",
        "board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json",
        "board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json",
    ]
    output, comparison_audits = {}, {}
    for index, name in enumerate(names):
        summary = source.json("evidence/physical/tx/" + name)
        campaign = "sweep" if index == 0 else "focused"
        bucket = output.setdefault(campaign, {"rows": [], "groups": {}})
        seen = {r["path"] for r in bucket["rows"]}
        for entry in summary["comparison_receipts"]:
            comparison_path = entry["comparison_file"]
            comparison_raw = source.read(comparison_path)
            audit = verify_channel_comparison_bytes(
                comparison_path, comparison_raw, entry["comparison_sha256"])
            if (comparison_path in comparison_audits
                    and comparison_audits[comparison_path] != audit):
                raise ValueError("conflicting channel comparison digest bindings")
            comparison_audits[comparison_path] = audit
            comparison = json.loads(comparison_raw)
            channel = int(comparison["receiver_channel"])
            expected_raw = {c["complex_file"]: c["complex_sha256"]
                            for c in entry.get("captures", [])}
            for role in ("active", "baseline"):
                for ref in comparison[role + "_captures"]:
                    path = ref.removesuffix(".capture.json") + ".cf32"
                    if path in seen:
                        continue
                    if campaign == "sweep" and path not in expected_raw:
                        raise ValueError("channel sweep raw hash binding is missing")
                    raw = source.read(path, expected_raw.get(path))
                    z = np.frombuffer(raw, dtype="<c8")
                    if len(raw) % 8 or len(z) != comparison["receiver_sample_count"]:
                        raise ValueError("channel CF32 count mismatch")
                    bucket["rows"].append({"path": path, "sha256": sha256(raw),
                        "channel": channel, "role": role, "rms": rms(z),
                        "raw_hash_binding": "RECORDED_EXACT" if path in expected_raw else "PINNED_REVISION_ONLY",
                        "order": "forward" if "-forward-" in path else
                                 "reverse" if "-reverse-" in path else None})
                    seen.add(path)
        for channel in sorted({r["channel"] for r in bucket["rows"]}):
            rows = [r for r in bucket["rows"] if r["channel"] == channel]
            on = [r for r in rows if r["role"] == "active"]
            off = [r for r in rows if r["role"] == "baseline"]
            result = {"capture_count": len(rows),
                "minimum_active_over_maximum_off": min(r["rms"] for r in on) / max(r["rms"] for r in off)}
            if campaign == "focused":
                for label, group in (("active", on), ("off", off)):
                    forward = [r["rms"] for r in group if r["order"] == "forward"]
                    reverse = [r["rms"] for r in group if r["order"] == "reverse"]
                    result[label + "_reverse_over_forward_median"] = float(np.median(reverse) / np.median(forward))
            bucket["groups"][str(channel)] = result
    if len(output["sweep"]["rows"]) != 52 or len(output["focused"]["rows"]) != 24:
        raise ValueError("channel campaign record accounting differs")
    return {"claim_class": "DERIVED-DESCRIPTIVE", "campaigns": output,
        "comparison_receipt_hash_audit": [comparison_audits[p] for p in sorted(comparison_audits)],
        "raw_validation": "Sweep CF32 hashes remain exact; focused CF32 has no original per-file hashes in these summaries and is pinned by Git revision plus derived SHA-256.",
        "selectivity": "INCONCLUSIVE",
        "limits": "Sequence-code response ratios and order effects; no calibrated filter rejection or RF mechanism."}


def coherent_average_response(frequency_hz, window_cadence_hz, windows):
    if not isinstance(windows, int) or isinstance(windows, bool) or windows < 1:
        raise ValueError("positive integer window count required")
    if not math.isfinite(window_cadence_hz) or window_cadence_hz <= 0:
        raise ValueError("positive finite cadence required")
    if not math.isfinite(frequency_hz):
        raise ValueError("finite frequency required")
    n = np.arange(windows)
    return float(abs(np.mean(np.exp(2j * np.pi * frequency_hz * n / window_cadence_hz))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--latest-repository", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    base = Source(args.repository, BASE_REF)
    old = Source(args.repository, PLL_REF)
    latest = Source(args.latest_repository or args.repository, LATEST_REF)
    result = {"schema": "sdr-renaissance-esp8266-v1",
        "result": "COMPUTED", "physical_operations": "NOT-RUN",
        "pll": analyze_pll(base, old), "raw32_prefill": analyze_prefill(latest),
        "channel_response": analyze_channels(base)}
    result["sources"] = {"base": base.manifest(), "historical_pll": old.manifest(),
                         "latest_esp8266": latest.manifest()}
    result["model"] = {
        "class": "MODEL, not fitted hardware transfer function",
        "description": "Regularly spaced coherent average of D windowed first moments.",
        "formula": "abs(mean(exp(2j*pi*f*m/Fw), m=0..D-1))",
        "examples": [{"output_cadence_hz": 1113.0, "D": 16, "assumed_carrier_hz": f,
            "coherent_amplitude_factor": coherent_average_response(f, 1113 * 16, 16)}
            for f in (0.0, 1113.0, 4000.0, 8500.0)],
        "limits": "Per-window cadence, gaps, internal conversion clock and E4 physical semantics unmeasured.",
    }
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
