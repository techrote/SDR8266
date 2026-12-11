#!/usr/bin/env python3
"""Build/run the real graph/exporter in a declared logical-time link model.

Standalone C11 lab; supports GCC/Clang and MSVC. No hardware or receiver access.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc",default="cl"if os.name=="nt"else"cc")
    ap.add_argument("--seconds",type=int,default=30);ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--plot",action="store_true");ap.add_argument("--sanitize",action="store_true")
    a=ap.parse_args()
    if not 1<=a.seconds<=120:raise SystemExit("seconds must be 1..120")
    specimen=Path(__file__).resolve().parents[1];repo=specimen.parents[1]
    a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=True)
    sources=[specimen/"labs/sri_transport_lab.c"]+sorted(p for p in (specimen/"common").glob("*.c") if not p.name.endswith("_esp.c"))
    commit=git(repo,"rev-parse","HEAD");tree=git(repo,"rev-parse","HEAD^{tree}")
    relevant=[str(p.relative_to(repo))for p in sources]+[str(p.relative_to(repo))for p in (specimen/"common").glob("*.h")]
    dirty=bool(git(repo,"status","--porcelain","--untracked-files=all","--",*relevant))
    compiler=Path(a.cc).stem.lower();msvc=compiler in("cl","clang-cl")
    exe=a.output/("sri-transport-lab.exe"if os.name=="nt"else"sri-transport-lab")
    if msvc:
        if a.sanitize:raise SystemExit("Use Clang/GCC sanitizer campaign separately")
        command=[a.cc,"/nologo","/std:c11","/O2","/W4","/D_CRT_SECURE_NO_WARNINGS",f'/DSRI_SOURCE_COMMIT="{commit}"',
            f"/DSRI_SOURCE_DIRTY={int(dirty)}","/Fe:"+str(exe),*map(str,sources)]
    else:
        command=[a.cc,"-std=c11","-O2","-g","-Wall","-Wextra","-Werror",f'-DSRI_SOURCE_COMMIT="{commit}"',
            f"-DSRI_SOURCE_DIRTY={int(dirty)}",*map(str,sources),"-lm","-o",str(exe)]
        if a.sanitize:command[1:1]=["-fsanitize=address,undefined","-fno-omit-frame-pointer","-fno-pie","-no-pie"]
    subprocess.run(command,check=True,cwd=a.output)
    with (a.output/"sweep.jsonl").open("w")as out:subprocess.run([str(exe),str(a.seconds)],stdout=out,check=True)
    rows=[json.loads(line)for line in (a.output/"sweep.jsonl").read_text().splitlines()]
    assert len(rows)==47 and all(r["complete_drain"]and r["accounting_valid"]for r in rows)
    fields=[k for k in rows[0]if k!="lanes"]
    with (a.output/"sweep.csv").open("w",newline="")as out:
        writer=csv.DictWriter(out,fieldnames=fields);writer.writeheader()
        writer.writerows({k:v for k,v in r.items()if k!="lanes"}for r in rows)
    source_files=sources+sorted((specimen/"common").glob("*.h"))+[Path(__file__).resolve()]
    manifest=dict(schema="sri-production-export-logical-model/1",evidence="NATIVE_PRODUCTION_CODE_LOGICAL_TIME_MODEL",
        mission_commit=commit,mission_tree=tree,source_dirty=dirty,
        source_sha256={str(p.relative_to(repo)):sha(p)for p in source_files},compile_command=command,
        executable_sha256=sha(exe),result_sha256=sha(a.output/"sweep.jsonl"),seconds=a.seconds,cases=len(rows),
        assumptions=["DSP and acquisition processing have zero modeled duration; no target throughput or schedulability follows.",
            "Constant 252000 framed bytes/s service is an assumed finite-campaign anchor, not a proven sustained USB law.",
            "Each source block arrives as a batch. Service occurs over that block's nominal interval; unused capacity is discarded.",
            "Callback fragments are at most 64 bytes. This validates fragmentation and accounting, not USB hardware timing.",
            "Event delivery latency is measured at the end of the service quantum; resolution is one input block.",
            "Capacity comparisons do not model PSRAM/cache access costs or physical memory availability.",
            "Stall intervals when enabled are 2.000..2.250 s and 15.000..16.000 s.",
            "Generated IQ8 has a continuous Fs/16 tone and a 20 ms amplitude burst once per nominal second; source identities are preserved."],
        target_execution="NOT_RUN",physical_claim="none")
    (a.output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    baseline=rows[:35];at125=[r for r in baseline if r["sample_rate_hz"]==125000]
    stress=[r for r in rows if r["profile"]=="hybrid-with-background-raw"and r["stalls"]]
    lines=["# Resident export capacity model","",
        "**Evidence: native production graph/export code in logical time. Target execution: NOT_RUN.**","",
        f"All 47 cases ran for {a.seconds} nominal seconds, preserving raw/event IQ8 bytes, validating delivered frame CRCs and per-lane sequences, and satisfying exact export conservation with a complete finite drain.","",
        "## Scope and assumptions","",
        "Processing and acquisition have zero modeled duration. The link supplies 252,000 framed bytes/s; unused idle capacity is discarded. This isolates wire-volume and queue-capacity effects. It does not establish ESP32-S3 throughput, real deadlines, physical memory peaks, PSRAM contention or sustainable USB service. The assumed service level is anchored to the retained finite campaign, whose throughput definitions and framing differ.","",
        "The main matrix uses 32, 64, 125, 250 and 500 thousand generated complex pairs/s, seven actual graphs,256-pair input blocks, an 8 KiB event lane, 8 KiB summary lane and 32 KiB raw/channel lane. The additional 125k cases compare 16/32 KiB raw lanes,256/512-pair raw blocks, finite host stalls, and HYBRID plus deliberately saturating background raw export.","",
        "## Measured wire volume at the 125k workload","",
        "These are actual record sizes/counts from the native experiment. The ratio compares 250,000 B/s of raw IQ8 payload with each profile's offered framed output, including metadata/statistics. The raw row's refused records are losses, not a compression benefit.","",
        "| Profile | Offered framed B/s | Raw payload/output ratio | Refused record attempts | Delivered raw events |",
        "| --- | ---: | ---: | ---: | ---: |"]
    for r in at125:
        offered=r["offered_framed_bytes_including_retries"]
        lines.append(f'|{r["profile"]}|{offered/a.seconds:,.1f}|{r["raw_reference_payload_bytes"]/offered:.2f}x|{r["refused_record_attempts"]:,}|{r["event_deliveries"]}|')
    lines += ["","The event workload deliberately retains configured windows, not the complete continuously sampled stream or every sample of each 20 ms burst. At 125k, the default 256-pair prehistory and 767-pair post-trigger window plus trigger sample retain 1024 pairs, approximately 8.192 ms per detected event. Its large reduction is workload/configuration dependent; it is not a general detection guarantee.","",
        "## Host-stall and priority behavior","",
        "The stress schedule stops service for 250 ms at 2 s and 1 s at 15 s. Raw records cannot consume the event or summary reserves. A current partially written frame completes before priority changes; no frames are interleaved.","",
        "| Raw lane | Background raw pairs refused | Summary records refused | Event records refused | Complete raw events | Event delivery p95 / maximum |",
        "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in stress:
        lanes={v["lane"]:v for v in r["lanes"]}
        lines.append(f'|{r["raw_lane_bytes"]//1024}KiB|{r["background_raw_refused_samples"]:,}|{lanes[1]["refused_records"]}|{lanes[0]["refused_records"]}|{r["event_deliveries"]}|{r["logical_event_latency_p95_us"]/1000:.3f}/{r["logical_event_latency_max_us"]/1000:.3f}ms|')
    lines += ["","The long interruption exposes the tradeoff clearly: summaries can be lost while the reserved event lane retains all configured captures in this population. Tail delay still grows during the stall. A larger raw lane delays/refuses fewer raw records, but it cannot repair a persistent offered-rate deficit. Original source indices and all refusal counters remain available.","",
        "## Reproduction and artifacts","",
        "Run `python specimens/s3-resident-instrument/labs/run_transport_lab.py --output <directory> --seconds30 --plot` (use `--seconds 30` with a separating space). MSVC is selected on Windows; GCC/Clang are supported through `--cc`. `--sanitize` enables the Linux sanitizer campaign. Python plotting is optional and uses matplotlib.","",
        "`sweep.jsonl` retains every lane's occupancy histogram, high-water mark and offer/refusal counts; `sweep.csv` contains the scalar comparison; `manifest.json` binds the executable, source files, actual command and result hashes. The companion archived acquisition audit reads exact retained IQS/IQTEL2/host-trace blobs independently. No board or historical COM port is opened by either laboratory.",""]
    # Keep readable spacing in generated prose independently of compact source.
    text="\n".join(lines).replace("All 47","All 47").replace("for30","for 30").replace("for3 ","for 3 ")
    text=text.replace("--seconds30","--seconds 30").replace(" (use `--seconds 30` with a separating space)","")
    (a.output/"REPORT.md").write_text(text)
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig,axes=plt.subplots(1,2,figsize=(13,4.8))
        labels=[r["profile"].replace("-","\n")for r in at125]
        values=[r["offered_framed_bytes_including_retries"]/a.seconds/1000 for r in at125]
        bars=axes[0].bar(labels,values,color=["#9f3344"]+["#347e9c"]*6)
        axes[0].set_yscale("log");axes[0].axhline(252,color="#a3452a",ls="--",lw=1,label="assumed link 252 kB/s")
        axes[0].set(ylabel="Offered framed output (decimal kB/s)",title="125k complex pairs/s workload")
        for bar,value in zip(bars,values):axes[0].text(bar.get_x()+bar.get_width()/2,value*1.09,f"{value:.1f}",ha="center",fontsize=8)
        axes[0].legend(fontsize=8);axes[0].grid(axis="y",alpha=.2)
        for i,r in enumerate(stress):
            lanes={v["lane"]:v for v in r["lanes"]}
            x=[j+(i-.5)*.32 for j in range(3)]
            vals=[lanes[j]["refused_records"]for j in range(3)]
            axes[1].bar(x,vals,width=.30,label=f'{r["raw_lane_bytes"]//1024}KiB raw lane')
            for xx,v in zip(x,vals):axes[1].text(xx,max(1,v)*1.12,str(v),ha="center",fontsize=8)
        axes[1].set_yscale("symlog",linthresh=10);axes[1].set_xticks([0,1,2],["Event","Summary","Raw"])
        axes[1].set(ylabel="Refused record attempts",title="HYBRID plus saturated raw, with host stalls")
        axes[1].legend();axes[1].grid(axis="y",alpha=.2)
        fig.suptitle("Production graph and bounded exporter; logical service only, zero modeled DSP time")
        fig.tight_layout();fig.savefig(a.output/"transport-comparison.svg");plt.close(fig)
    print(json.dumps(dict(cases=len(rows),seconds=a.seconds,manifest=str(a.output/"manifest.json"),target_execution="NOT_RUN")))
if __name__=="__main__":main()
