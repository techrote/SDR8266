import hashlib, json, subprocess, sys
from pathlib import Path
profile, build, idf, dsp, out=sys.argv[1:]
b=Path(build); out=Path(out); out.mkdir(parents=True,exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(root):return subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
assert git(idf)=="b774170ff46c393eeb5e495ea37936038d3f4f4f"
assert git(dsp)=="a53a0756833c045311ea1d79a2badf495cdfde4c"
records={}
for name in ("s3_pipeline_lab.bin","s3_pipeline_lab.elf","s3_pipeline_lab.map","sdkconfig","CMakeCache.txt","compile_commands.json"):
    p=b/name; data=p.read_bytes(); (out/name).write_bytes(data)
    records[name]={"bytes":len(data),"sha256":sha(p)}
sources={str(p.relative_to(Path(__file__).parent)):sha(p) for p in sorted(Path(__file__).parent.rglob("*")) if p.is_file() and p.suffix in (".c",".h",".txt",".py",".defaults")}
receipt={"schema":"s3-synthetic-pipeline-build/1","source_commit":git("."),"profile":profile,"idf":git(idf),"esp_dsp":git(dsp),"files":records,"sources":sources,"classification":"TARGET_BUILD_ONLY","physical_execution":"NOT-RUN"}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
