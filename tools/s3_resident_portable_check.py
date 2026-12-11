"""Verify an extracted Windows package using its bundled runtime and launcher."""
import argparse, base64, hashlib, json, os, platform, socket, subprocess, sys, time
import urllib.request
from pathlib import Path

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def check_archived_examples(request, root, info, source_commit):
    """Check original packaged archives through the already launched server."""
    directory = root / "specimens/s3-resident-instrument/fixtures/archived"
    catalog = info.get("archived_examples", {})
    need(catalog.get("status") == "AVAILABLE" and not catalog.get("errors"), "packaged archive catalog unavailable")
    examples = {entry["id"]: entry for entry in catalog["examples"]}
    expected = {
        "hybrid-zero-drop": ("fd59245e5141b8443781fae6c6515211067d4e197893b009d9be5b629ac89b27", 562634, 1099, 0, 0),
        "internal-with-gaps": ("976f3535f16553e1e3b690e8a6dfc1ae9f6c02f3edecd5093a186bf06aedce7a", 561594, 1097, 2, 1024),
    }
    checks = []
    for identity, (sha256, pairs, frame_count, gap_count, missing) in expected.items():
        need(identity in examples, "required original archive is missing: " + identity)
        entry = examples[identity]
        need(Path(entry["file"]).name == entry["file"], "archive basename escaped package")
        original = (directory / entry["file"]).read_bytes()
        need(hashlib.sha256(original).hexdigest() == sha256 == entry["input_sha256"], "archive SHA differs from retained original")
        provenance = entry["provenance"]
        need(provenance["source_commit"] == "c3bc9bcd3965abac5e473c1eeee44645ece54b03", "archive source checkpoint changed")
        need(hashlib.sha1(b"blob " + str(len(original)).encode("ascii") + b"\0" + original).hexdigest() == provenance["git_blob"], "archive Git blob mismatch")
        result = request({"source": "example", "example_id": identity,
            "settings": {"profile": "hybrid", "power_backend": "threshold", "rate": 125000,
                         "fft": 128, "hop": 128, "average": 16}})
        report = result["engine_report"]
        source = result["source"]
        decoded = result["decoded"]
        need(not decoded["errors"] and decoded["diagnostics"].get("valid_frames", 0) > 0, "archived processing emitted invalid or empty framed output")
        need(result["classification"] == "HOST_NATIVE_IQS_REPLAY", "archive was not labelled as host IQS replay")
        need(report["source_commit"] == source_commit and report["status"] == "PASS", "archive native source or status mismatch")
        need(report["source_kind"] == "ARCHIVED_IQS_REPLAY", "archive did not use the strict native IQS reader")
        need(source["example_id"] == identity and source["input_sha256"] == sha256, "archive result identity mismatch")
        need(source["pairs"] == pairs and report["input_samples"] == pairs, "archive retained-pair count changed")
        need(len(source["frames"]) == frame_count, "archive frame identities incomplete")
        need(result.get("input_iq8_b64") is None, "archive was flattened into a replacement IQ8 input")
        downloaded = base64.b64decode(result["input_iqs_b64"], validate=True)
        need(downloaded == original, "original archived-IQS download differs byte for byte")
        need(decoded["source_labels"] == ["REPLAY_RECORD"], "archived output incorrectly claims another acquisition source")
        native_iqs = report["iqs_source"]
        need(native_iqs["sample_gaps"] == gap_count and native_iqs["missing_samples"] == missing, "original archive gaps changed")
        need(source["missing_index_pairs"] == str(missing), "archive missing-index identity changed")
        need(decoded["diagnostics"].get("gap_frames", 0) == gap_count, "explicit processing gap records missing")
        configs = [item["value"] for item in decoded["configs"] if isinstance(item.get("value"), dict)]
        need(any(config.get("power_backend") == "threshold" for config in configs), "threshold backend absent from native CONFIG")
        gap_receipts = []
        if identity == "internal-with-gaps":
            for sequence, first, epoch in ((973, "498688", 2), (1052, "539648", 3)):
                frame = next((row for row in source["frames"] if row["sequence"] == sequence), None)
                need(frame and frame["first_index"] == first and frame["mapped_epoch"] == epoch, "original gap frame/index/epoch changed")
                gap_receipts.append({"sequence": sequence, "first_index": first, "mapped_epoch": epoch})
        replay = request({"source": "records", "filename": identity + ".sri", "data_b64": result["recording_b64"]})
        need(replay["classification"] == "SAVED_RECORD_REPLAY", "archive SRI export round trip was not replay")
        need(replay["decoded"]["file_sha256"] == decoded["file_sha256"], "archive processed-record round trip changed")
        checks.append({"id": identity, "status": "PASS", "classification": "PACKAGED_ARCHIVED_IQS_API_REPLAY",
            "source_commit": report["source_commit"], "source_dirty": report.get("source_dirty"),
            "input_sha256": sha256, "original_iqs_bytes": len(original), "input_pairs": pairs,
            "original_frames": frame_count, "gap_count": gap_count, "missing_pairs": missing,
            "gap_frame_identities": gap_receipts, "power_backend": "threshold", "original_download": "BYTE_IDENTICAL",
            "processed_record_sha256": decoded["file_sha256"], "processed_record_round_trip": "BYTE_IDENTITY_PRESERVED",
            "hardware_execution": "NOT_RUN"})
    return checks

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    root = a.root.resolve()
    manifest = json.loads((root / "MANIFEST.json").read_text())
    for name, receipt in manifest["files"].items():
        path = (root / name).resolve()
        need(root in path.parents, "manifest path escape")
        need(path.stat().st_size == receipt["bytes"], "size mismatch: " + name)
        need(hashlib.sha256(path.read_bytes()).hexdigest() == receipt["sha256"], "hash mismatch: " + name)
    need(Path(sys.executable).resolve() == (root / "runtime/python.exe").resolve(), "embedded runtime not active")
    need(sys.version.startswith(manifest["runtime_pin"]["version"]), "runtime version mismatch")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = "http://127.0.0.1:" + str(port)
    log_path = a.output.with_suffix(".launcher.log")
    with log_path.open("wb") as log:
        process = subprocess.Popen(["cmd.exe", "/d", "/c", "START-RESIDENT-SDR.cmd",
            "--no-browser", "--port", str(port)], cwd=root, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        checks = []
        try:
            info = None
            for _ in range(150):
                need(process.poll() is None, "launcher exited: " + log_path.read_text(errors="replace"))
                try:
                    with urllib.request.urlopen(address + "/api/info", timeout=1) as response:
                        info = json.load(response)
                    break
                except OSError:
                    time.sleep(.1)
            need(info and info["engine_available"], "packaged native engine unavailable")
            def request(body):
                req = urllib.request.Request(address + "/api/run", json.dumps(body).encode(),
                    {"Content-Type": "application/json", "X-SRI-Session": info["session"], "Origin": address})
                with urllib.request.urlopen(req, timeout=90) as response:
                    return json.load(response)
            for profile in ("raw-reference", "spectral-fast", "spectral-hires", "channel",
                            "multichannel", "event", "hybrid", "diagnostic"):
                result = request({"source": "generated", "settings": {"profile": profile},
                                  "generator": {"pairs": 32768, "signal": "bursts"}})
                report = result["engine_report"]
                need(report["source_commit"] == manifest["source_commit"], "native source mismatch")
                need(report.get("source_dirty") is False, "native package is not a clean source build")
                need(report["status"] == "PASS", "native processing failed")
                need(result["decoded"]["diagnostics"]["valid_frames"] > 0, "no valid records")
                checks.append({"profile": profile, "records": result["decoded"]["diagnostics"]["valid_frames"],
                               "status": "PASS"})
                if profile == "hybrid":
                    replay = request({"source": "records", "filename": "saved.sri",
                                      "data_b64": result["recording_b64"]})
                    need(replay["decoded"]["file_sha256"] == result["decoded"]["file_sha256"], "record round trip")
            archives = check_archived_examples(request, root, info, manifest["source_commit"])
            with urllib.request.urlopen(address + "/", timeout=5) as response:
                need(b"Resident SDR" in response.read(), "packaged UI missing")
        finally:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            process.wait(timeout=15)
    receipt = {"schema": "sri-windows-extraction/1", "status": "PASS",
        "source_commit": manifest["source_commit"], "source_tree": manifest["source_tree"],
        "platform": platform.platform(), "python": sys.version, "executable": str(Path(sys.executable)),
        "launcher_executed": True, "path_contains_spaces": " " in str(root), "checked_files": len(manifest["files"]),
        "profiles": checks, "record_round_trip": "PASS", "archived_examples": archives,
        "archive_original_downloads": "BYTE_IDENTICAL", "archive_threshold_config": "PASS", "hardware_execution": "NOT_RUN"}
    a.output.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))

if __name__ == "__main__":
    main()
