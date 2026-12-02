import hashlib, json, shlex, subprocess, sys
from pathlib import Path
profile, build, idf, dsp, out=sys.argv[1:]
b=Path(build); out=Path(out); out.mkdir(parents=True,exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(root):return subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
assert git(idf)=="b774170ff46c393eeb5e495ea37936038d3f4f4f"
assert git(dsp)=="a53a0756833c045311ea1d79a2badf495cdfde4c"
profiles=("reference","timed","batch","spectrum128","spectrum512","decim","trigger","stats")
if profile not in profiles:raise ValueError("unknown profile")
config=(b/"sdkconfig").read_text(encoding="utf-8")
if 'CONFIG_IDF_TARGET="esp32s3"' not in config or 'CONFIG_SPIRAM=y' not in config:
    raise ValueError("target/config mismatch")
commands=json.loads((b/"compile_commands.json").read_text(encoding="utf-8"))
app=[x for x in commands if x["file"].replace("\\","/").endswith("/s3-sustained-pipeline/main/app.c")]
if len(app)!=1:raise ValueError("missing or ambiguous app compiler command")
args=app[0].get("arguments") or shlex.split(app[0]["command"])
if f"-DLAB_MODE={profiles.index(profile)}" not in args or f'-DLAB_PROFILE="{profile}"' not in args:
    raise ValueError(f"profile compiler definitions mismatch: {profile}")
has_dsp=any("/esp-dsp/modules/fft/include" in arg.replace("\\","/") for arg in args)
if has_dsp != profile.startswith("spectrum"):raise ValueError("spectral include dependency mismatch")
records={}
for name in ("s3_pipeline_lab.bin","s3_pipeline_lab.elf","s3_pipeline_lab.map","sdkconfig","CMakeCache.txt","compile_commands.json","size.txt","bootloader/bootloader.bin","partition_table/partition-table.bin"):
    p=b/name; data=p.read_bytes(); (out/name).parent.mkdir(parents=True,exist_ok=True); (out/name).write_bytes(data)
    records[name]={"bytes":len(data),"sha256":sha(p)}
sources={str(p.relative_to(Path(__file__).parent)):sha(p) for p in sorted(Path(__file__).parent.rglob("*")) if p.is_file() and p.suffix in (".c",".h",".txt",".py",".defaults")}
for name,source in (("ESP-IDF",Path(idf)),("ESP-DSP",Path(dsp))):
    candidates=sorted(x for x in source.glob("LICENSE*") if x.is_file())
    if not candidates:raise ValueError(f"missing upstream licence: {name}")
    for license_file in candidates:
        target=out/"notices"/name/license_file.name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(license_file.read_bytes())
        records[str(target.relative_to(out))]={"bytes":target.stat().st_size,"sha256":sha(target)}
receipt={"schema":"s3-synthetic-pipeline-build/1","source_commit":git("."),"profile":profile,"lab_mode":profiles.index(profile),"esp_dsp_header_dependency":has_dsp,"idf":git(idf),"esp_dsp":git(dsp),"files":records,"sources":sources,"classification":"TARGET_BUILD_ONLY","physical_execution":"NOT-RUN"}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
