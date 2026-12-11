"""Finite generated detection holdout and export-comparison laboratory.
Uses the real resident C executable. No hardware/target throughput claims.
The detector configuration is fixed before both development and holdout runs.
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
from pathlib import Path
import statistics
import subprocess
import sys
try:
    from .s3_resident_decode import decode
    from .s3_resident_signals import generate, TRAIN_SEED, HOLDOUT_SEED
except ImportError:
    from s3_resident_decode import decode
    from s3_resident_signals import generate, TRAIN_SEED, HOLDOUT_SEED

DETECTOR={"window":32,"warmup_windows":8,"attack":2,"ratio":8.0,"floor":64.0,
          "pre":256,"post":512,"holdoff":256,"release_windows":2,"release_ratio":2.0,
          "noise_alpha":.0625,"capture_capacity":2048,"capture_slots":2,"retrigger":"extend"}
RECIPES=(
 ("quiet-noise","bursts",0.0,4.0),
 ("clear-bursts","bursts",70.0,2.0),
 ("moderate-bursts","bursts",20.0,4.0),
 ("weak-bursts","bursts",6.0,4.0),
 ("very-weak-bursts","bursts",2.0,4.0),
 ("intermittent","intermittent",24.0,3.0),
 ("strong-neighbor","weak-adjacent",70.0,2.0),
 ("high-noise","bursts",0.0,16.0),
)

def quantiles(values):
    if not values:return {"count":0,"median":None,"p95":None,"max":None}
    ordered=sorted(values)
    return {"count":len(values),"median":statistics.median(values),
            "p95":ordered[max(0,(95*len(ordered)+99)//100-1)],"max":ordered[-1]}

def score(events,truth,rate):
    truth=[(int(t["first"]),int(t["end_exclusive"])) for t in truth]
    assigned=set();latencies=[];false_positives=0;duplicates=0
    for event in events:
        trigger=int(event["trigger_index"])
        match=next((i for i,(first,end) in enumerate(truth) if first<=trigger<end),None)
        if match is None:false_positives+=1
        elif match in assigned:duplicates+=1
        else:assigned.add(match);latencies.append(trigger-truth[match][0])
    return {"truth_events":len(truth),"detected_truth_events":len(assigned),
        "missed_events":len(truth)-len(assigned),"false_positive_events":false_positives,
        "duplicate_detections":duplicates,"latency_samples":latencies,
        "latency_samples_distribution":quantiles(latencies),
        "latency_ms_distribution":quantiles([x*1000/rate for x in latencies]),
        "complete_deliveries":sum(bool(e["complete"]) for e in events),
        "incomplete_deliveries":sum(not e["complete"] for e in events)}

def process(engine,input_path,folder,profile,rate,block=256,detector=None):
    detector={**DETECTOR,**(detector or {})}
    folder.mkdir(parents=True,exist_ok=True)
    output=folder/"records.sri";receipt=folder/"native.json"
    command=[str(engine),"--profile",profile,"--input",str(input_path),"--generated-input",
        "--output",str(output),"--report",str(receipt),"--rate",str(rate),"--block",str(block),
        "--trigger-window",str(detector["window"]),"--attack",str(detector["attack"]),
        "--trigger-ratio",str(detector["ratio"]),"--trigger-floor",str(detector["floor"]),
        "--pre",str(detector["pre"]),"--post",str(detector["post"]),"--holdoff",str(detector["holdoff"]),
        "--warmup-windows",str(detector["warmup_windows"]),"--release-windows",str(detector["release_windows"]),
        "--release-ratio",str(detector["release_ratio"]),"--noise-alpha",str(detector["noise_alpha"]),
        "--capture-capacity",str(detector["capture_capacity"]),"--capture-slots",str(detector["capture_slots"]),
        "--retrigger",detector["retrigger"],
        "--fft","128","--hop","128","--average","16","--export-budget","65536"]
    result=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60,check=False)
    (folder/"console.txt").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    if result.returncode:raise RuntimeError("native workload failed: "+result.stderr)
    native=json.loads(receipt.read_text(encoding="utf-8"))
    decoded=decode(output.read_bytes(),max_rows=32,max_samples=1024)
    if decoded["errors"]:raise RuntimeError("record decoder rejected native output: "+str(decoded["errors"]))
    slim={k:v for k,v in decoded.items() if k not in ("raw_preview","raw_windows","spectra","channels","events")}
    slim["events"]=[{k:v for k,v in e.items() if k not in ("preview","iq8_b64")} for e in decoded["events"]]
    (folder/"decoded.json").write_text(json.dumps(slim,indent=2)+"\n",encoding="utf-8")
    return native,decoded,command

def html_report(report):
    rows=[]
    for case in report["cases"]:
        metric=case["detection"]
        rows.append("<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in (
            case["population"],case["name"],metric["detected_truth_events"],metric["truth_events"],
            metric["missed_events"],metric["false_positive_events"],
            metric["latency_samples_distribution"]["median"],round(case["raw_to_framed_ratio"],2)))+"</tr>")
    bars=[];comparisons=report["export_comparison"];maximum=max(c["framed_bytes"] for c in comparisons)
    for i,c in enumerate(comparisons):
        width=650*c["framed_bytes"]/maximum;y=24+i*44
        bars.append(f'<text x="12" y="{y+15}" fill="#bfcede" font-size="13">{html.escape(c["profile"])}</text><rect x="170" y="{y}" width="{width:.2f}" height="24" fill="#57dfd0"/><text x="{180+width:.2f}" y="{y+16}" fill="#bfcede" font-size="12">{c["framed_bytes"]:,} B</text>')
    return """<!doctype html><meta charset="utf-8"><title>Resident detection holdout</title>
<style>body{font:15px/1.5 system-ui;background:#0b1420;color:#dce8f5;max-width:1200px;margin:36px auto;padding:0 24px}h1,h2{font-weight:600}table{border-collapse:collapse;width:100%}th,td{padding:8px;text-align:left;border-bottom:1px solid #2b3b50}th{color:#8fa8c2}pre{white-space:pre-wrap;background:#142137;padding:16px}svg{width:100%;background:#142137}</style>
<h1>Resident detector: fixed configuration, independent populations</h1>
<p>Actual host C execution on deterministic generated IQ8. This does not qualify ESP32-S3 timing, RF sensitivity or physical acquisition.</p>
<p>The same configuration is used for development and holdout. Weak adjacent signals and weak energy bursts intentionally expose limitations.</p>
<h2>Detection outcomes</h2><table><thead><tr><th>Population</th><th>Case</th><th>Detected</th><th>Truth</th><th>Missed</th><th>False positives</th><th>Median latency (samples)</th><th>IQ8/framed bytes</th></tr></thead><tbody>"""+"".join(rows)+"""</tbody></table>
<h2>Same retained input, different export workloads</h2><svg viewBox="0 0 1000 """+str(44*len(comparisons)+48)+"""">"""+"".join(bars)+"""</svg>
<p>Bars include complete record headers, configuration and final statistics. Rates and service budgets are workload inputs.</p>
<h2>Locked configuration</h2><pre>"""+html.escape(json.dumps(report["locked_detector"],indent=2))+"""</pre>
<h2>Evidence boundaries</h2><p>All tests are generated and host-executed. Event matches use independently declared analytic time intervals; no detector output is used to construct truth. Quiet-start floor estimation, energy-only blindness beside a strong continuous carrier, holdoff and retention bounds remain explicit.</p>"""

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--pairs",type=int,default=32768);parser.add_argument("--rate",type=int,default=125000)
    args=parser.parse_args(argv)
    engine=args.engine.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    cases=[]
    locked={"detector":DETECTOR,"recipes":RECIPES,"development_seed":TRAIN_SEED,"holdout_seed":HOLDOUT_SEED,
        "thresholds_selected_using_holdout":False,"truth_definition":"analytic added-tone intervals; zero-amplitude cases have no events"}
    (out/"preregistered-configuration.json").write_text(json.dumps(locked,indent=2)+"\n",encoding="utf-8")
    for population,seed in (("development",TRAIN_SEED),("holdout",HOLDOUT_SEED)):
        for ordinal,(name,signal,amplitude,noise) in enumerate(RECIPES):
            case_folder=out/(population+"-"+name);case_folder.mkdir()
            offset=0 if population=="development" else 17+ordinal*3
            data,identity=generate(signal,args.pairs,args.rate,seed+ordinal*101,
                amplitude=amplitude,noise=noise,event_offset=offset)
            if amplitude==0:identity["truth_intervals"]=[]
            input_path=case_folder/"input.iq8";input_path.write_bytes(data)
            (case_folder/"input.json").write_text(json.dumps(identity,indent=2)+"\n",encoding="utf-8")
            native,decoded,command=process(engine,input_path,case_folder/"event","event",args.rate)
            metric=score(decoded["events"],identity["truth_intervals"],args.rate)
            cases.append({"population":population,"name":name,"input_sha256":identity["input_sha256"],
                "input_bytes":len(data),"framed_bytes":decoded["file_bytes"],"raw_to_framed_ratio":len(data)/max(1,decoded["file_bytes"]),
                "detection":metric,"native_status":native.get("status"),"source_commit":native.get("source_commit"),"source_dirty":native.get("source_dirty"),
                "host_processing_us":native.get("processing_us"),"command":command})
    # Select a declared development fixture, not the best holdout result.
    representative=out/"development-clear-bursts"/"input.iq8";input_bytes=representative.stat().st_size
    comparison=[]
    for profile in ("raw-reference","spectral-fast","event","hybrid"):
        native,decoded,command=process(engine,representative,out/"comparison"/profile,profile,args.rate)
        comparison.append({"profile":profile,"input_sha256":hashlib.sha256(representative.read_bytes()).hexdigest(),
            "input_bytes":input_bytes,"framed_bytes":decoded["file_bytes"],
            "raw_to_framed_ratio":input_bytes/max(1,decoded["file_bytes"]),
            "host_processing_us":native["processing_us"],"graph":native["graph"],"command":command})
    aggregate={}
    for population in ("development","holdout"):
        group=[c for c in cases if c["population"]==population];latencies=[x for c in group for x in c["detection"]["latency_samples"]]
        aggregate[population]={key:sum(c["detection"][key] for c in group) for key in
            ("truth_events","detected_truth_events","missed_events","false_positive_events","duplicate_detections")}
        aggregate[population]["latency_samples"]=quantiles(latencies)
    report={"schema":"sri-detection-holdout/1","classification":"GENERATED_HOST_NATIVE_EXECUTION",
        "status":"COMPLETED_WITH_LIMITATIONS_RETAINED","hardware_executed":False,
        "engine_sha256":hashlib.sha256(engine.read_bytes()).hexdigest(),"locked_detector":locked,
        "sample_rate_hz":args.rate,"pairs_per_case":args.pairs,"cases":cases,"aggregate":aggregate,
        "export_comparison":comparison,
        "limitations":["Quiet input is required during noise-floor initialization.",
            "Whole-band energy detection can miss weak activity beside a strong continuous carrier.",
            "Reported host times do not establish target throughput.",
            "Sparse event retention intentionally does not preserve all original samples."]}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    (out/"report.html").write_text(html_report(report),encoding="utf-8")
    print(json.dumps({"status":report["status"],"cases":len(cases),"aggregate":aggregate,
        "export_comparison":[{k:v for k,v in c.items() if k in ("profile","framed_bytes","raw_to_framed_ratio")} for c in comparison]},indent=2))
if __name__=="__main__":main()
