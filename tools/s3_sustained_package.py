"""Assemble exact-head artifacts only after the eight target and both native jobs pass."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
PROFILES=("reference","timed","batch","spectrum128","spectrum512","decim","trigger","stats")
ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def require(condition,message):
    if not condition:raise ValueError(message)
def write_text(path,text):path.write_text(text,encoding="utf-8")
VERIFY=r'''import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent
manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
for name,expected in manifest["files"].items():
    p=root/name
    if not p.is_file() or p.stat().st_size!=expected["bytes"] or hashlib.sha256(p.read_bytes()).hexdigest()!=expected["sha256"]:
        raise SystemExit("Integrity failure: "+name)
print("PASS package self-consistency:",manifest["source_commit"],len(manifest["files"]),"files; not external signature")
'''
def package(incoming,output):
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    require(not output.exists(),"refuse overwrite")
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)/"stage";stage.mkdir()
        targets=stage/"targets";targets.mkdir()
        for profile in PROFILES:
            src=incoming/f"s3-synthetic-{profile}-{head}"
            rec=json.loads((src/"receipt.json").read_text(encoding="utf-8"))
            require(rec["source_commit"]==head and rec["profile"]==profile and rec["lab_mode"]==PROFILES.index(profile),"target identity mismatch")
            require(rec["classification"]=="TARGET_BUILD_ONLY" and rec["physical_execution"]=="NOT-RUN","qualification classification mismatch")
            require(rec["esp_dsp_header_dependency"]==profile.startswith("spectrum"),"DSP dependency mismatch")
            for name,record in rec["files"].items():
                f=src/name
                require(f.is_file() and f.stat().st_size==record["bytes"] and sha(f)==record["sha256"],f"target {profile} {name} digest mismatch")
            shutil.copytree(src,targets/profile)
        for system in ("ubuntu-24.04","windows-latest"):
            d=stage/"models";d.mkdir(exist_ok=True)
            shutil.copyfile(incoming/f"model-{system}-{head}"/"model.json",d/f"{system}.json")
        native=stage/"native";native.mkdir()
        for name in ("s3-test.exe","s3-spectrum-test.exe","s3-resident-test.exe"):
            shutil.copyfile(incoming/f"model-windows-latest-{head}"/name,native/name)
        for dirname in ("tools","tests"):(stage/dirname).mkdir()
        for f in sorted((ROOT/"tools").glob("s3_sustained_*.py")):shutil.copyfile(f,stage/"tools"/f.name)
        shutil.copyfile(ROOT/"tests/test_s3_sustained_pipeline.py",stage/"tests/test_s3_sustained_pipeline.py")
        write_text(stage/"tests/__init__.py","")
        shutil.copytree(ROOT/"specimens/s3-sustained-pipeline",stage/"specimens/s3-sustained-pipeline")
        (stage/"source").mkdir()
        shutil.copyfile(ROOT/".github/workflows/s3-sustained-pipeline.yml",stage/"source/s3-sustained-pipeline.yml")
        demos=stage/"demonstrations";demos.mkdir()
        for mode,signal,n in (("raw","tone",128),("spectral","multitone",128),("spectral","offbin",512),("multirate","multitone",128),("triggered","event",128),("hybrid","event",512)):
            subprocess.run([sys.executable,str(stage/"tools/s3_sustained_evaluator.py"),"--compute","--mode",mode,"--signal",signal,"--fft",str(n),"--output",str(demos/f"{mode}-{signal}-{n}")],check=True,cwd=stage)
        write_text(stage/"verify_package.py",VERIFY)
        write_text(stage/"START-WORKBENCH.cmd",'@echo off\ncd /d "%~dp0"\nwhere py >nul 2>&1\nif errorlevel 1 (\n  python tools\\s3_sustained_evaluator.py --workbench\n) else (\n  py -3 tools\\s3_sustained_evaluator.py --workbench\n)\npause\n')
        write_text(stage/"START-HERE.md",f"""# S3 Sustained DSP Evaluator 001 — Draft/HOLD

Exact source: `{head}`. Target images are **build-only** and not physically executed. No flashing or radio operation.

## Windows evaluation
1. Extract the ZIP to a new directory. Python 3.10+ with Tkinter is needed for interactive workbench; no third-party Python dependencies. Static demonstrations work in a browser without Python.
2. Run `python verify_package.py` for package self-consistency (not external attestation).
3. Open demonstrations/*/report.html or double-click START-WORKBENCH.cmd. Select generated data or a local authorized interleaved signed IQ8 recording. The workbench produces a new report directory, no serial or network input.
4. Run native/s3-test.exe, native/s3-spectrum-test.exe and native/s3-resident-test.exe for the portable C numerical and partition tests. The interactive workbench is a separate Python reference, not ESP-DSP execution.
5. Inspect targets/<profile>/receipt.json, size.txt, sdkconfig, map and compile commands. Images are inspection-only. Never treat a build as physical qualification.

## Evidence boundaries
- The host demos have full input retained; target reference and timed profiles provide bounded previews, not continuous export.
- Compact target rows are computed in resident memory; only the final row is printed. No measured USB/RF service rate.
- Hybrid is a portable native workload plus Python reference, not a ninth S3 target.
- Queue traces are model predictions at fixed nominal 125 kpair/s, separate from host compute times. No concurrency/DMA validation.
- Project source is under specimens, tools and tests. Upstream ESP-IDF and ESP-DSP notices are included in target receipts; exact revision identifiers and sources: https://github.com/espressif/esp-idf/tree/b774170ff46c393eeb5e495ea37936038d3f4f4f and https://github.com/espressif/esp-dsp/tree/a53a0756833c045311ea1d79a2badf495cdfde4c . Upstream source trees are not duplicated in this ZIP. No project-wide license file exists at this checkpoint; no additional licensing grant is asserted.
""")
        files={str(f.relative_to(stage)).replace("\\","/"):{"bytes":f.stat().st_size,"sha256":sha(f)} for f in sorted(stage.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}
        write_text(stage/"manifest.json",json.dumps({"classification":"DRAFT_HOLD_BUILD_ONLY_TARGETS","source_commit":head,"files":files},indent=2)+"\n")
        with zipfile.ZipFile(output,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name in sorted([*files,"manifest.json"]):z.write(stage/name,name)
        with zipfile.ZipFile(output) as z:
            require(z.testzip() is None,"corrupt archive")
            require(set(z.namelist())==set(files)|{"manifest.json"},"archive entry mismatch")
        print("PACKAGE",output,sha(output),output.stat().st_size,"bytes",len(files),"payload files")
if __name__=="__main__":
    package(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
