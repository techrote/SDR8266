"""Assemble and test a portable Windows evaluator from exact-head native output.

The official embedded runtime is pinned by a separately reviewed SHA-256.
No firmware operation or release promotion occurs here.
"""
import argparse
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specimens/s3-resident-instrument"

def need(condition, message):
    if not condition:
        raise RuntimeError(message)

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def git(ref="HEAD"):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=ROOT, text=True).strip()

def safe_extract(archive, destination):
    destination = Path(destination).resolve()
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            target = (destination / item.filename).resolve()
            need(target == destination or destination in target.parents, "unsafe archive path")
            need(((item.external_attr >> 16) & 0o170000) != 0o120000, "archive symlink refused")
        z.extractall(destination)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--native", type=Path, required=True)
    p.add_argument("--evidence", type=Path)
    p.add_argument("--comparative", type=Path)
    p.add_argument("--detectors", type=Path)
    p.add_argument("--transport", type=Path)
    p.add_argument("--integration", type=Path)
    p.add_argument("--archived", type=Path)
    p.add_argument("--filters", type=Path)
    p.add_argument("--output", type=Path, default=ROOT / "build/delivery")
    a = p.parse_args()
    head, tree = git(), git("HEAD^{tree}")
    need(re.fullmatch("[0-9a-f]{40}", head), "source commit")
    native = a.native.resolve()
    receipt = json.loads((native / "native-receipt.json").read_text())
    need(receipt["source_commit"] == head, "native source mismatch")
    need(receipt.get("source_dirty") is False, "native source must be a clean committed checkout")
    need("Windows" in receipt["platform"], "Windows executable required")
    need(all(x["status"] == "PASS" for x in receipt["checks"]), "native checks incomplete")
    executable = native / "sri_host.exe"
    need(executable.read_bytes()[:2] == b"MZ", "Windows PE missing")
    output = a.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stage = output / "SDR8266-S3-Resident-002"
    need(not stage.exists(), "refuse stage overwrite")
    stage.mkdir()
    for folder in ("tools", "web/s3-resident", "native", "reports", "fixtures", "specimens/s3-resident-instrument"):
        (stage / folder).mkdir(parents=True, exist_ok=True)
    shutil.copy2(executable, stage / "native/sri_host.exe")
    shutil.copy2(native / "native-receipt.json", stage / "native/native-receipt.json")
    for path in (ROOT / "tools").glob("s3_resident*.py"):
        shutil.copy2(path, stage / "tools" / path.name)
    for path in (ROOT / "web/s3-resident").iterdir():
        if path.is_file():
            shutil.copy2(path, stage / "web/s3-resident" / path.name)
    for path in SPEC.glob("*.md"):
        shutil.copy2(path, stage / "specimens/s3-resident-instrument" / path.name)
    if (SPEC / "reports").is_dir():
        shutil.copytree(SPEC / "reports",stage / "specimens/s3-resident-instrument/reports",dirs_exist_ok=True)
    if (SPEC / "fixtures/archived").is_dir():
        shutil.copytree(SPEC / "fixtures/archived",stage / "specimens/s3-resident-instrument/fixtures/archived",dirs_exist_ok=True)
    for name in ("START-RESIDENT-SDR.cmd", "CODEX-HANDOVER.md"):
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, stage / name)
    for path in ROOT.glob("LICENSE*"):
        if path.is_file():
            shutil.copy2(path, stage / path.name)
    if a.evidence and a.evidence.exists():
        shutil.copytree(a.evidence, stage / "reports/native-evidence", dirs_exist_ok=True)
    if a.comparative and a.comparative.exists():
        shutil.copytree(a.comparative, stage / "reports/comparative-lab", dirs_exist_ok=True)
    for source,name in ((a.detectors,"detector-candidates"),(a.transport,"transport-lab"),
                        (a.integration,"host-integration"),(a.archived,"archive-replay"),
                        (a.filters,"filter-lab")):
        if source:
            need(source.is_dir(),"missing evidence directory: "+str(source))
            shutil.copytree(source,stage/"reports"/name,dirs_exist_ok=True)
    pin = json.loads((SPEC / "WINDOWS-RUNTIME.json").read_text())
    need(pin["url"].startswith("https://www.python.org/ftp/python/"), "runtime source policy")
    runtime_zip = output / "python-runtime-pinned.zip"
    with urllib.request.urlopen(pin["url"], timeout=120) as response:
        data = response.read(24 * 1024 * 1024 + 1)
    need(len(data) <= 24 * 1024 * 1024, "runtime size bound")
    need(hashlib.sha256(data).hexdigest() == pin["sha256"], "runtime digest mismatch")
    runtime_zip.write_bytes(data)
    safe_extract(runtime_zip, stage / "runtime")
    need((stage / "runtime/LICENSE.txt").is_file(), "runtime license absent")
    pth = list((stage / "runtime").glob("python*._pth"))
    need(len(pth) == 1, "runtime path configuration")
    stdlib = next((stage / "runtime").glob("python[0-9]*.zip"))
    pth[0].write_text(stdlib.name + "\n.\n../tools\n..\n", encoding="utf-8")
    (stage / "runtime/UPSTREAM-PIN.json").write_text(json.dumps(pin, indent=2) + "\n")
    sys.path.insert(0, str(ROOT / "tools"))
    from s3_resident_signals import generate
    data, identity = generate("bursts", 65536, 125000, 8266, 12500, 70, 2)
    fixture = stage / "fixtures/generated-bursts.iq8"
    fixture.write_bytes(data)
    identity.update({"first_index": "0", "epoch": 1, "generation": 1,
                     "input_sha256": digest(fixture), "provenance": "GENERATED_ANALYTIC"})
    fixture.with_suffix(".json").write_text(json.dumps(identity, indent=2) + "\n")
    subprocess.run([str(stage / "native/sri_host.exe"), "--profile", "hybrid", "--input", str(fixture),
        "--generated-input", "--output", str(stage / "fixtures/generated-hybrid.sri"),
        "--report", str(stage / "fixtures/generated-hybrid-report.json")], check=True)
    (stage / "START-HERE.txt").write_text(
        "SDR8266 S3 Resident Instrument 002 - EXPERIMENTAL / DRAFT / HOLD\n\n"
        "Extract the whole folder. Double-click START-RESIDENT-SDR.cmd.\n"
        "The bundled Python runtime needs no installation or pip packages.\n"
        "Keep the console open. Ctrl+C stops the local server.\n\n"
        "The default offline demo runs the production C HYBRID graph on generated bursts.\n"
        "Use Source to replay authorized IQ8, original IQS or saved SRI records; use controls to compare\n"
        "spectra, channels, bounded events and modeled export pressure. See WORKBENCH.md\n"
        "under specimens/s3-resident-instrument for the guide and evidence boundaries.\n\n"
        "This archive does not access serial devices, flash hardware or activate a radio.\n"
        "Host timing is not an ESP32-S3 throughput measurement. Firmware/local handoff\n"
        "is a separate delivery. Source commit: " + head + "\n", encoding="utf-8")
    files = {str(f.relative_to(stage)).replace("\\", "/"): {"bytes": f.stat().st_size, "sha256": digest(f)}
             for f in sorted(stage.rglob("*")) if f.is_file()}
    manifest = {"schema": "sri-windows-evaluator/1", "source_commit": head, "source_tree": tree,
        "disposition": "EXPERIMENTAL_DRAFT_HOLD", "runtime_pin": pin, "files": files,
        "firmware_execution": "NOT_RUN", "rf_access": False, "built_on": platform.platform()}
    (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    archive = output / ("SDR8266-S3-Resident-002-Windows-" + head[:12] + ".zip")
    need(not archive.exists(), "refuse archive overwrite")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                z.write(path, str(path.relative_to(stage.parent)))
    clean = output / "clean extract with spaces"
    safe_extract(archive, clean)
    extracted = clean / stage.name
    subprocess.run([str(extracted / "runtime/python.exe"), "-I",
        str(extracted / "tools/s3_resident_portable_check.py"), "--root", str(extracted),
        "--output", str(output / "windows-extraction-receipt.json")], check=True)
    final = {"archive": archive.name, "bytes": archive.stat().st_size, "sha256": digest(archive),
        "source_commit": head, "source_tree": tree, "clean_extract_check": "PASS",
        "runtime_sha256": pin["sha256"], "classification": "WINDOWS_HOST_APPLICATION_ONLY"}
    (output / "WINDOWS-DELIVERY-RECEIPT.json").write_text(json.dumps(final, indent=2) + "\n")
    print(json.dumps(final))

if __name__ == "__main__":
    main()
