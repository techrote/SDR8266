"""Build/run shared production C on Linux or Windows. No third-party Python packages."""
from pathlib import Path
import argparse, hashlib, json, os, platform, re, shutil, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
SPEC=ROOT/"specimens/s3-resident-instrument"
COMMON=SPEC/"common"
def build(output, sanitize=False, host=False):
    output=Path(output).resolve(); output.mkdir(parents=True,exist_ok=True)
    win=platform.system()=="Windows"
    compiler=shutil.which("cl" if win else os.environ.get("CC","cc"))
    if not compiler: raise SystemExit("A C11 compiler is required")
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}",head): raise RuntimeError("invalid source identity")
    dirty=bool(subprocess.check_output(["git","status","--porcelain","--untracked-files=normal"],cwd=ROOT,text=True).strip())
    identity=output/"source_identity.h"
    identity.write_text('#define SRI_SOURCE_COMMIT "'+head+'"\n#define SRI_SOURCE_DIRTY '+str(int(dirty))+'\n')
    units={
        "pipeline_test":(["sri_pipeline.c","sri_wire.c"],"test_pipeline.c"),
        "dsp_test":(["sri_dsp.c"],"test_dsp.c"),
        "power_compression_test":(["sri_dsp.c"],"test_power_compression.c"),
        "multistage_test":(["sri_dsp.c","sri_multistage.c"],"test_multistage.c"),
        "alias_holdout_test":(["sri_dsp.c","sri_multistage.c"],"test_alias_holdout.c"),
        "fir_symmetry_test":(["sri_dsp.c","sri_multistage.c"],"test_fir_symmetry.c"),
        "iqs_test":(["sri_iqs.c","sri_wire.c"],"test_iqs.c"),
        "cooperative_test":(["sri_cooperative.c"],"test_cooperative.c"),
        "cooperative_threads_test":(["sri_cooperative.c"],"test_cooperative_threads.c"),
        "signal_fast_test":(["sri_signal.c","sri_signal_fast.c"],"test_signal_fast.c"),
        "tasks_policy_test":(["sri_pipeline.c","sri_wire.c","../idf/sri_tasks.c"],"test_tasks_policy.c"),
        "tasks_threads_test":(["sri_pipeline.c","sri_wire.c","../idf/sri_tasks.c"],"test_tasks_threads.c"),
        "measurements_test":(["sri_dsp.c","sri_measurements.c"],"test_measurements.c"),
        "demod_test":(["sri_dsp.c","sri_multistage.c"],"test_demod.c"),
        "observer_test":(["sri_observer.c"],"observer_test.c"),
        "graph_test":(["sri_pipeline.c","sri_wire.c","sri_dsp.c","sri_multistage.c","sri_measurements.c","sri_observer.c","sri_graph.c"],"graph_test.c"),
    }
    units["sri_host"]=(["sri_pipeline.c","sri_wire.c","sri_iqs.c","sri_dsp.c","sri_multistage.c","sri_measurements.c","sri_observer.c","sri_graph.c","sri_signal.c"],"../host/sri_host.c")
    units["receiver_replay_test"]=(
        ["sri_iqs.c","sri_wire.c","sri_dsp.c","sri_multistage.c","sri_measurements.c","sri_observer.c","sri_graph.c","../receiver/sri_rx_replay.c"],
        "../receiver/test_replay.c")
    if sanitize:
        units["sri_host_checked"]=units["sri_host"]
    results=[]
    subprocess.run([sys.executable,str(SPEC/"tests/generate_power_thresholds.py"),"--check"],check=True,cwd=ROOT)
    for name,(sources,test) in units.items():
        if not (SPEC/"tests"/test).exists(): raise RuntimeError("Missing required source: "+test)
        executable=output/(name+(".exe" if win else ""))
        source_files=[str(COMMON/p) for p in sources]+[str(SPEC/"tests"/test)]
        includes=[COMMON]
        if name=="receiver_replay_test": includes.extend([SPEC/"receiver",SPEC/"receiver/shims"])
        if name=="tasks_policy_test": includes.append(SPEC/"tests/task-shims")
        if name=="tasks_threads_test": includes.append(SPEC/"tests/task-thread-shims")
        if win:
            command=[compiler,"/nologo","/std:c11","/O2","/MT","/W4","/WX","/D_CRT_SECURE_NO_WARNINGS",
                     *["/I"+str(p) for p in includes],"/FI"+str(identity),"/Fe:"+str(executable),*source_files]
        else:
            command=[compiler,"-std=c11","-O2","-Wall","-Wextra","-Werror",*[x for p in includes for x in ("-I",str(p))],
                     "-include",str(identity),*source_files,"-pthread","-lm","-o",str(executable)]
            if sanitize and name!="sri_host":
                command[1:1]=["-fsanitize=address,undefined","-fno-omit-frame-pointer","-fno-pie","-no-pie"]
        subprocess.run(command,check=True,cwd=output)
        executions=[["--help"]] if name.startswith("sri_host") else ([[],["16"]] if name=="tasks_threads_test" else [[]])
        for arguments in executions:
            p=subprocess.run([str(executable)]+arguments,text=True,capture_output=True,cwd=ROOT)
            print(p.stdout,end="")
            if p.returncode:
                print(p.stderr,end="",file=sys.stderr)
                p.check_returncode()
            suffix="-coarse16" if name=="tasks_threads_test" and arguments else ""
            results.append({"name":name+suffix,"stdout":p.stdout,"status":"PASS","runtime_arguments":arguments,
                "sanitizers":sanitize and name!="sri_host","compile_command":command})
    (output/"native-receipt.json").write_text(json.dumps({
        "classification":"HOST_EXECUTION","platform":platform.platform(),"source_dirty":dirty,
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        "compiler":compiler,"sanitizers":sanitize,"checks":results,
        "sources":{str(p.relative_to(ROOT)).replace("\\","/"):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(SPEC.rglob("*")) if p.is_file() and p.suffix in (".c",".h")},
        "builder_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},indent=2)+"\n")
    return results
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",default="build/sri-native")
    p.add_argument("--sanitize",action="store_true");args=p.parse_args()
    build(args.output,args.sanitize)
