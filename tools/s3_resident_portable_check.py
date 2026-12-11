"""Verify an extracted Windows package using its bundled runtime and launcher."""
import argparse, base64, hashlib, json, os, platform, socket, subprocess, sys, time
import urllib.request
from pathlib import Path

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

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
                need(report["status"] == "PASS", "native processing failed")
                need(result["decoded"]["diagnostics"]["valid_frames"] > 0, "no valid records")
                checks.append({"profile": profile, "records": result["decoded"]["diagnostics"]["valid_frames"],
                               "status": "PASS"})
                if profile == "hybrid":
                    replay = request({"source": "records", "filename": "saved.sri",
                                      "data_b64": result["recording_b64"]})
                    need(replay["decoded"]["file_sha256"] == result["decoded"]["file_sha256"], "record round trip")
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
        "profiles": checks, "record_round_trip": "PASS", "hardware_execution": "NOT_RUN"}
    a.output.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))

if __name__ == "__main__":
    main()
