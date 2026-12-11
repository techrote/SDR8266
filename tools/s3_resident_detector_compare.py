"""Preregistered resident energy-detector comparison on fresh analytical IQ8.

Independent Python stdlib generator, fixed candidate definitions, development-only
selection, and a separate untouched holdout population. Actual C event retention
is scored; these are mathematical/host results, never RF sensitivity claims.
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import platform
import random
import statistics
try:
    from .s3_resident_detection_lab import DETECTOR, process, score, quantiles
except ImportError:
    from s3_resident_detection_lab import DETECTOR, process, score, quantiles

DEVELOPMENT_SEED=0x137A82D1
HOLDOUT_SEED=0xA94C170B
PRESETS={
    "conservative":dict(DETECTOR),
    "sensitive":{**DETECTOR,"ratio":2.5,"floor":8.0,"release_ratio":1.25,"noise_alpha":.03125},
    "rapid":{**DETECTOR,"window":8,"warmup_windows":32,"ratio":4.0,"floor":16.0,
        "release_ratio":1.5,"noise_alpha":.015625},
}
RECIPES={
    "quiet-low":(0,1,"quiet"),"quiet-high":(0,12,"quiet"),
    "clear-bursts":(70,2,"burst"),"moderate-bursts":(20,4,"burst"),
    "weak-bursts":(6,4,"burst"),"very-weak-bursts":(2,4,"burst"),
    "brief-bursts":(24,2,"brief"),"clipped-bursts":(180,4,"burst"),
    "strong-neighbor":(70,2,"neighbor"),"noise-floor-step":(0,1,"step"),
    "impulsive-noise":(0,2,"impulses"),
}
SELECTION_RULE="Minimize false-positive retained events; then maximize matched analytic tone intervals; then minimize median trigger latency; then fixed preset order."

def quantize(value):
    result=math.floor(abs(value)+.5)
    result=-result if value<0 else result
    return max(-128,min(127,result))

def fixture(name,pairs,seed,rate=125000):
    if name not in RECIPES or not 4096<=pairs<=262144 or not 1000<=rate<=1000000:
        raise ValueError("independent fixture bounds")
    amplitude,noise,kind=RECIPES[name];rng=random.Random(seed)
    offset=rng.randrange(32);width=24 if kind=="brief" else pairs//16
    intervals=[] if kind in ("quiet","step","impulses") else [(pairs//4+offset,pairs//4+offset+width),(pairs*5//8+offset,pairs*5//8+offset+width)]
    data=bytearray();clipped=0;impulses=0
    for index in range(pairs):
        scale=8 if kind=="step" and index>=pairs//2 else noise
        re=rng.gauss(0,scale);im=rng.gauss(0,scale)
        active=any(first<=index<last for first,last in intervals)
        phase=2*math.pi*.137*index
        if kind=="neighbor":
            re+=amplitude*math.cos(phase);im+=amplitude*math.sin(phase)
            if active:
                angle=phase+2*math.pi*index/96
                re+=amplitude*.08*math.cos(angle);im+=amplitude*.08*math.sin(angle)
        elif active:
            re+=amplitude*math.cos(phase);im+=amplitude*math.sin(phase)
        if kind=="impulses" and index>=1024 and rng.random()<.004:
            re+=127 if rng.randrange(2) else -128
            im+=127 if rng.randrange(2) else -128
            impulses+=1
        clipped+=int(re< -128 or re>127 or im< -128 or im>127)
        data.extend((quantize(re)&255,quantize(im)&255))
    data=bytes(data)
    return data,{"generator":"sri-independent-detector-population/1","classification":"GENERATED_ANALYTICAL_IQ8",
        "python":platform.python_version(),"rng":"Python random.Random Mersenne Twister; gauss Box-Muller transform",
        "seed":seed,"case":name,"pairs":pairs,"sample_rate_hz":rate,"tone_cycles_per_sample":.137,
        "amplitude_codes":amplitude,"noise_sigma_codes":noise,"event_phase_offset":offset,
        "clipped_pairs":clipped,"impulse_samples":impulses,"input_sha256":hashlib.sha256(data).hexdigest(),
        "truth_intervals":[{"first":str(first),"end_exclusive":str(last),"class":"added_tone"} for first,last in intervals],
        "truth_scope":"Added finite tone intervals. Noise-floor steps and impulsive noise are negative cases by this declared task definition.",
        "rf_calibrated":False}

def retention_coverage(events,truth):
    spans=sorted((int(event["first_index"]),int(event["first_index"])+event["total_pairs"]) for event in events if event["complete"])
    merged=[]
    for first,last in spans:
        if merged and first<=merged[-1][1]:merged[-1][1]=max(last,merged[-1][1])
        else:merged.append([first,last])
    intervals=[(int(item["first"]),int(item["end_exclusive"])) for item in truth]
    onset=sum(any(first<=a<last for first,last in merged) for a,b in intervals)
    complete=sum(any(first<=a and b<=last for first,last in merged) for a,b in intervals)
    retained=sum(max(0,min(b,last)-max(a,first)) for a,b in intervals for first,last in merged)
    outside_overlap=0
    for event in events:
        trigger=int(event["trigger_index"]);first=int(event["first_index"]);last=first+event["total_pairs"]
        if event["complete"] and not any(a<=trigger<b for a,b in intervals) and any(first<b and last>a for a,b in intervals):outside_overlap+=1
    return {"truth_onsets_retained":onset,"complete_truth_intervals_retained":complete,
        "truth_samples_retained":retained,"truth_samples":sum(b-a for a,b in intervals),
        "outside_truth_triggers_with_raw_overlap":outside_overlap,
        "scope":"Original retained bytes only. Temporal overlap does not prove the trigger cause; long bursts need not fit the configured post window."}

def aggregate(cases):
    result={key:sum(case["detection"][key] for case in cases) for key in
        ("truth_events","detected_truth_events","missed_events","false_positive_events","duplicate_detections")}
    for key in ("truth_onsets_retained","complete_truth_intervals_retained","truth_samples_retained","truth_samples","outside_truth_triggers_with_raw_overlap"):
        result[key]=sum(case["retention"][key] for case in cases)
    result["cases"]=len(cases)
    result["latency_samples"]=quantiles([latency for case in cases for latency in case["detection"]["latency_samples"]])
    result["input_seconds"]=sum(case["pairs"]/case["rate"] for case in cases)
    result["false_positive_events_per_input_second"]=result["false_positive_events"]/result["input_seconds"] if result["input_seconds"] else None
    result["source_dirty"]=any(case.get("source_dirty") is True for case in cases)
    return result

def choose_candidate(summaries):
    def rank(name):
        value=summaries[name]
        latency=value["latency_samples"]["median"]
        return (value["false_positive_events"],-value["detected_truth_events"],latency if latency is not None else math.inf,list(PRESETS).index(name))
    return min(summaries,key=rank)

def html_report(report):
    tables=[]
    for population,group in report["summary"].items():
        rows=[]
        for preset,metrics in group.items():
            values=(preset,metrics["cases"],metrics["detected_truth_events"],metrics["truth_events"],metrics["missed_events"],metrics["false_positive_events"],metrics["truth_onsets_retained"],metrics["outside_truth_triggers_with_raw_overlap"],metrics["latency_samples"]["median"],metrics["latency_samples"]["p95"])
            rows.append("<tr>"+"".join("<td>"+html.escape(str(value))+"</td>" for value in values)+"</tr>")
        tables.append("<h2>"+html.escape(population.title())+"</h2><table><tr><th>Preset</th><th>Cases</th><th>Matched</th><th>Truth</th><th>Missed</th><th>Outside-truth triggers</th><th>Truth onsets retained</th><th>Outside triggers with raw overlap</th><th>Median latency</th><th>p95 latency</th></tr>"+"".join(rows)+"</table>")
    detailed=[]
    for case in report["cases"]:
        d=case["detection"]
        detailed.append("<tr>"+"".join("<td>"+html.escape(str(value))+"</td>" for value in (case["population"],case["preset"],case["name"],case["replicate"],d["detected_truth_events"],d["truth_events"],d["false_positive_events"],d["latency_samples_distribution"]["median"]))+"</tr>")
    return """<!doctype html><meta charset="utf-8"><title>Resident detector comparison</title>
<style>body{font:15px/1.5 system-ui;background:#0b1420;color:#dce8f5;max-width:1200px;margin:32px auto;padding:0 24px}table{border-collapse:collapse;width:100%}th,td{padding:8px;text-align:left;border-bottom:1px solid #2b3b50}th{color:#8fa8c2}pre{white-space:pre-wrap;background:#142137;padding:16px}</style>
<h1>Resident detector: fixed alternatives and fresh holdout</h1><p>Actual production C host execution on an independent analytical IQ8 generator. No RF sensitivity or ESP32-S3 throughput claim is made.</p>
<p>Development-selected candidate: <strong>"""+html.escape(report["selected_candidate"])+"</strong>. "+html.escape(SELECTION_RULE)+"</p>"+"".join(tables)+"""<p>Latency is measured in input samples from the declared tone onset to the first retained event trigger. The primary match requires the trigger itself inside an added-tone interval. Therefore late detections of24-sample pulses can count as both missed intervals and outside-truth triggers even though their raw pulse is retained. Separate onset/overlap metrics expose this distinction. Noise steps and impulse detections also count as outside-truth events for this task. The chosen operating point is specific to this population; firmware defaults are unchanged.</p>
<h2>All retained observations</h2><table><tr><th>Population</th><th>Preset</th><th>Case</th><th>Replicate</th><th>Matched</th><th>Truth</th><th>False</th><th>Median latency</th></tr>"""+"".join(detailed)+"</table><h2>Preregistered protocol</h2><pre>"+html.escape(json.dumps(report["protocol"],indent=2))+"</pre>"

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--replicates",type=int,default=4);parser.add_argument("--pairs",type=int,default=32768)
    parser.add_argument("--rate",type=int,default=125000)
    args=parser.parse_args(argv)
    if not 1<=args.replicates<=16:parser.error("replicates must be1..16")
    if not 4096<=args.pairs<=262144 or not 1000<=args.rate<=1000000:parser.error("finite fixture bounds")
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);engine=args.engine.resolve()
    protocol={"presets":PRESETS,"recipes":RECIPES,"development_seed":DEVELOPMENT_SEED,"holdout_seed":HOLDOUT_SEED,
        "replicates":args.replicates,"pairs":args.pairs,"rate":args.rate,"selection_rule":SELECTION_RULE,
        "holdout_used_for_selection":False,"firmware_defaults_changed":False,
        "score_scope":"Primary: trigger index must lie inside an analytic added-tone interval. Outside triggers count false for this strict temporal score, including late retained short pulses. Secondary: exact raw onset/interval coverage; no causal inference from overlap. Not all internal threshold edges are exported."}
    (out/"preregistered-protocol.json").write_text(json.dumps(protocol,indent=2)+"\n",encoding="utf-8")
    cases=[];selected=None
    for population,base in (("development",DEVELOPMENT_SEED),("holdout",HOLDOUT_SEED)):
        presets=list(PRESETS) if population=="development" else list(dict.fromkeys(("conservative",selected)))
        for replicate in range(args.replicates):
            for ordinal,name in enumerate(RECIPES):
                directory=out/population/(name+"-"+str(replicate));directory.mkdir(parents=True)
                seed=(base+replicate*7919+ordinal*1009)&0xffffffff
                data,identity=fixture(name,args.pairs,seed,args.rate)
                path=directory/"input.iq8";path.write_bytes(data)
                (directory/"input.json").write_text(json.dumps(identity,indent=2)+"\n",encoding="utf-8")
                for preset in presets:
                    block=(31,127,256,511)[replicate%4]
                    native,decoded,command=process(engine,path,directory/preset,"event",args.rate,block,PRESETS[preset])
                    metric=score(decoded["events"],identity["truth_intervals"],args.rate)
                    cases.append({"population":population,"preset":preset,"name":name,"replicate":replicate,
                        "pairs":args.pairs,"rate":args.rate,"block":block,"input_sha256":identity["input_sha256"],
                        "detection":metric,"retention":retention_coverage(decoded["events"],identity["truth_intervals"]),"graph":native["graph"],"host_processing_us":native["processing_us"],
                        "source_commit":native.get("source_commit"),"source_dirty":native.get("source_dirty"),
                        "framed_bytes":decoded["file_bytes"],"command":command})
        if population=="development":
            selected=choose_candidate({preset:aggregate([case for case in cases if case["population"]==population and case["preset"]==preset]) for preset in PRESETS})
            (out/"selection-before-holdout.json").write_text(json.dumps({"selected":selected,"rule":SELECTION_RULE,"holdout_started":False},indent=2)+"\n",encoding="utf-8")
    summary={population:{preset:aggregate([case for case in cases if case["population"]==population and case["preset"]==preset])
        for preset in dict.fromkeys(case["preset"] for case in cases if case["population"]==population)} for population in ("development","holdout")}
    report={"schema":"sri-detector-comparison/1","classification":"GENERATED_HOST_NATIVE_EXECUTION","hardware_executed":False,
        "engine_sha256":hashlib.sha256(engine.read_bytes()).hexdigest(),"protocol":protocol,"selected_candidate":selected,
        "status":"COMPLETED_WITH_ALL_MISSES_AND_FALSE_EVENTS_RETAINED","cases":cases,"summary":summary,
        "limitations":["The selection objective and case weighting are declared engineering choices, not population-wide optimality.",
            "Quiet-start noise estimation, strong-neighbor masking, capture holdoff and nonstationary noise remain limitations.",
            "Host execution does not establish ESP32-S3 throughput or physical receiver fidelity."]}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    (out/"report.html").write_text(html_report(report),encoding="utf-8")
    print(json.dumps({"selected_candidate":selected,"cases":len(cases),"summary":summary,"hardware_executed":False},indent=2))
if __name__=="__main__":main()
