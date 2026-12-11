"""Reproducible workload, resolution and framed-traffic comparisons.

Runs the shared production C host graph. Reported processing costs belong to
the host, never to the ESP32-S3. All service pressure is a declared finite model.
"""
import argparse
import hashlib
import html
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from s3_resident_signals import generate
from s3_resident_decode import decode

PROFILES = ("raw-reference", "spectral-fast", "spectral-hires", "channel",
            "multichannel", "event", "hybrid", "diagnostic")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=65536)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if not 32768 <= args.pairs <= 262144 or not 1 <= args.repeats <= 5:
        parser.error("finite laboratory bounds exceeded")
    out = args.output.resolve()
    if out.exists() and any(out.iterdir()):
        parser.error("refuse to overwrite an existing laboratory")
    out.mkdir(parents=True, exist_ok=True)
    (out / "fixtures").mkdir()
    (out / "runs").mkdir()
    engine = args.engine.resolve()
    fixtures, cases = {}, []
    for rate in (32000, 64000, 125000, 250000, 500000):
        data, identity = generate("bursts", args.pairs, rate, 0x82660002, rate * .113, 70, 2)
        path = out / "fixtures" / (str(rate) + ".iq8")
        path.write_bytes(data)
        path.with_suffix(".json").write_text(json.dumps(identity, indent=2) + "\n")
        fixtures[rate] = path

    def run(group, label, rate, profile, extra=()):
        key = "case-" + str(len(cases)).zfill(3)
        trials = []
        for repeat in range(args.repeats):
            destination = out / "runs" / (key + "-" + str(repeat) + ".sri")
            report_path = destination.with_suffix(".json")
            command = [str(engine), "--input", str(fixtures[rate]), "--generated-input",
                "--rate", str(rate), "--profile", profile, "--output", str(destination),
                "--report", str(report_path), "--export-budget", "65536"]
            if profile in ("channel", "multichannel"):
                centers = [rate * .113] if profile == "channel" else [rate * .113, -.231 * rate, .0317 * rate]
                for center in centers:
                    command += ["--center-hz", str(center)]
            command += list(extra)
            completed = subprocess.run(command, capture_output=True, text=True, timeout=90)
            if completed.returncode:
                raise RuntimeError(label + ": " + completed.stderr + completed.stdout)
            report = json.loads(report_path.read_text())
            if report["status"] != "PASS":
                raise RuntimeError("host accounting failed: " + label)
            decoded = decode(destination.read_bytes())
            if decoded["errors"]:
                raise RuntimeError("invalid production records: " + str(decoded["errors"]))
            config = decoded["configs"][-1]["value"] if decoded.get("configs") else {}
            trials.append({"repeat": repeat, "report": str(report_path.relative_to(out)),
                "records": str(destination.relative_to(out)), "records_sha256": sha(destination),
                "framed_bytes": destination.stat().st_size, "host_processing_us": report["processing_us"],
                "graph": report["graph"], "memory": report["memory"],
                "transport": report["transport"], "source_commit": report["source_commit"], "source_dirty": report.get("source_dirty", True),
                "config": config})
        costs = [trial["host_processing_us"]["total"] for trial in trials]
        sizes = {trial["framed_bytes"] for trial in trials}
        if len(sizes) != 1:
            raise RuntimeError("nondeterministic framed byte count: " + label)
        case = {"key": key, "group": group, "label": label, "profile": profile,
            "nominal_workload_rate": rate, "input_pairs": args.pairs,
            "input_sha256": sha(fixtures[rate]), "options": list(extra), "trials": trials,
            "host_processing_total_us_median": statistics.median(costs),
            "host_processing_total_us_min": min(costs), "host_processing_total_us_max": max(costs),
            "host_processing_Mpairs_per_second": args.pairs / statistics.median(costs),
            "framed_bytes": sizes.pop(), "raw_input_payload_bytes": args.pairs * 2,
            "raw_payload_over_framed_ratio": args.pairs * 2 / trials[0]["framed_bytes"],
            "hardware_throughput": "NOT_MEASURED"}
        cases.append(case)
        return case

    for rate in fixtures:
        for profile in PROFILES:
            run("profile-rate", profile + " at " + str(rate), rate, profile)
    for n in (64, 128, 256, 512, 1024, 2048):
        for hop, average in ((n, 1), (n, 16), (n // 2, 16), (n // 4, 16)):
            case = run("spectral-resolution", "FFT %d hop %d average %d" % (n, hop, average),
                125000, "spectral-fast", ("--fft", str(n), "--hop", str(hop), "--average", str(average)))
            case.update({"bin_spacing_hz": 125000 / n, "hann_enbw_hz": 1.5 * 125000 / n,
                "nominal_observation_cadence_hz": 125000 / hop / average})
    for n in (64, 128, 256, 512, 1024, 2048):
        alternatives=[]
        for backend in ("log10", "threshold"):
            alternatives.append(run("power-compression", "FFT %d average16 %s" % (n,backend),
                125000,"spectral-fast",("--fft",str(n),"--hop",str(n),"--average","16",
                                        "--power-backend",backend)))
        observed=[]
        for candidate in alternatives:
            recording=out/candidate["trials"][0]["records"]
            decoded=decode(recording.read_bytes(),max_rows=2048)
            if decoded["diagnostics"].get("omitted_spectral_rows",0):
                raise RuntimeError("compression comparison must retain all rows")
            observed.append(decoded["spectra"])
        if len(observed[0])!=len(observed[1]):raise RuntimeError("compression row count changed")
        maximum=compared=0
        fields=("first_index","timestamp_us","generation","epoch","sample_rate_hz","stride","sample_count","source")
        for reference,candidate in zip(*observed):
            if any(reference[k]!=candidate[k] for k in fields):raise RuntimeError("compression source span changed")
            if len(reference["codes"])!=len(candidate["codes"]):raise RuntimeError("compression bin count changed")
            for a,b in zip(reference["codes"],candidate["codes"]):maximum=max(maximum,abs(a-b));compared+=1
        if maximum>1:raise RuntimeError("compression exceeds independent one-code comparison contract")
        if alternatives[0]["trials"][0]["config"]["config_id"]==alternatives[1]["trials"][0]["config"]["config_id"]:
            raise RuntimeError("compression backend absent from configuration identity")
        witness={"rows":len(observed[0]),"bins":compared,"maximum_delta_codes":maximum,"source_spans_identical":True}
        for candidate in alternatives:candidate["compression_comparison"]=witness
    for label, options in (
        ("single-D8", ("--factor", "8", "--taps", "129")),
        ("single-D16-retained-limited-rejection", ("--factor", "16", "--taps", "129")),
        ("cascade-D16", ("--stages", "4,4", "--taps", "65")),
        ("cascade-D32", ("--stages", "4,8", "--taps", "129")),
        ("cascade-D64", ("--stages", "4,4,4", "--taps", "65"))):
        for backend in ("float", "q15", "float-symmetric", "q15-symmetric"):
            run("channel-alternative", label + " " + backend, 125000, "channel",
                options + ("--channel-backend", backend))
    for profile in ("raw-reference", "event", "hybrid"):
        for budget in (0, 128, 512):
            options = ("--export-budget", str(budget), "--stall-every", "32", "--stall-blocks", "8")
            if profile != "raw-reference":
                options += ("--pre", "4096", "--post", "8192", "--capture-capacity", "12289")
            run("modeled-backpressure", profile + " budget " + str(budget), 125000, profile, options)
    raw_sizes = {x["nominal_workload_rate"]: x["framed_bytes"] for x in cases
                 if x["group"] == "profile-rate" and x["profile"] == "raw-reference"}
    for case in cases:
        case["same_input_raw_framed_over_framed_ratio"] = raw_sizes[case["nominal_workload_rate"]] / case["framed_bytes"]
    report = {"schema": "sri-comparative-host-lab/1", "classification": "HOST_EXECUTION",
        "platform": platform.platform(), "python": sys.version, "engine_sha256": sha(engine),
        "source_dirty": any(t.get("source_dirty", True) for c in cases for t in c["trials"]),
        "source_commits": sorted({trial["source_commit"] for c in cases for trial in c["trials"]}),
        "repetitions_per_case": args.repeats, "case_count": len(cases), "cases": cases,
        "timing_scope": "production graph feed including CRC/queue enqueue; excludes source generation and file drain",
        "pressure_scope": "finite modeled service budgets; full tail drain is separately allowed",
        "rate_scope": "processing workload labels, not newly demonstrated RF rates",
        "hardware_execution": "NOT_RUN", "candidate_rule": "desktop costs cannot select an S3 throughput winner"}
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    rows = []
    for c in cases:
        g = c["trials"][0]["graph"]
        rows.append("<tr><td>" + html.escape(c["group"] + ": " + c["label"]) + "</td>" +
            "<td>%.3f</td><td>%.3f</td><td>%d</td><td>%.2f</td><td>%d</td><td>%d</td></tr>" %
            (c["host_processing_total_us_median"] / 1000, c["host_processing_Mpairs_per_second"],
             c["framed_bytes"], c["same_input_raw_framed_over_framed_ratio"],
             g["raw_refused_samples"], g["missed_events_no_slot"]))
    (out / "report.html").write_text("<!doctype html><meta charset=utf-8><title>Resident SDR comparative host lab</title>"
        "<style>body{font:15px system-ui;max-width:1400px;margin:2rem auto;color:#182333}table{border-collapse:collapse;width:100%}"
        "td,th{padding:.5rem;border:1px solid #ccd4de}th{background:#e9eff5}td:not(:first-child){text-align:right}</style>"
        "<h1>Resident SDR comparative host laboratory</h1><p>Generated inputs. Native host execution; target speed, "
        "concurrent memory costs and RF operation remain unmeasured. Raw comparisons include actual frame overhead. "
        "Refusals and incomplete observations remain in the JSON receipts.</p><p>" + html.escape(platform.platform()) + "</p>"
        "<table><tr><th>Case</th><th>Host median ms</th><th>Host Mpairs/s</th><th>Framed bytes</th>"
        "<th>vs framed raw</th><th>Raw pairs refused</th><th>Events missed: no slot</th></tr>" + "".join(rows) + "</table>")
    print(json.dumps({"status": "PASS", "classification": "HOST_EXECUTION", "cases": len(cases),
        "source_commits": report["source_commits"], "target_throughput": "NOT_MEASURED"}))

if __name__ == "__main__":
    main()
