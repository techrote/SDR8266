"""Local resident-SDR workbench. Uses the compiled C engine; never opens a radio."""
from __future__ import annotations
import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import struct
import subprocess
import tempfile
import threading
import webbrowser
import zlib
try:
    from .s3_resident_decode import decode, json_safe, MAX_FILE_BYTES
    from .s3_resident_signals import generate, SIGNALS, TRAIN_SEED, MAX_PAIRS
except ImportError:
    from s3_resident_decode import decode, json_safe, MAX_FILE_BYTES
    from s3_resident_signals import generate, SIGNALS, TRAIN_SEED, MAX_PAIRS

ROOT=Path(__file__).resolve().parents[1]
PROFILES=("raw-reference","spectral-fast","spectral-hires","channel","multichannel","event","hybrid","diagnostic")
MAX_REQUEST=48*1024*1024
MAX_IQS_PAIRS=4000000
MAX_IQS_FRAMES=65536
ARCHIVED_EXAMPLES=ROOT/"specimens"/"s3-resident-instrument"/"fixtures"/"archived"

class WorkbenchError(ValueError):
    pass

def checked_json(text):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise WorkbenchError("Duplicate JSON key: "+key)
            result[key]=value
        return result
    def constant(value):raise WorkbenchError("Nonfinite JSON constant: "+value)
    try:value=json.loads(text,object_pairs_hook=pairs,parse_constant=constant)
    except (ValueError,RecursionError) as exc:raise WorkbenchError("Invalid bounded JSON: "+str(exc)) from exc
    pending=[(value,0)];nodes=0
    while pending:
        item,depth=pending.pop();nodes+=1
        if depth>32 or nodes>100000:raise WorkbenchError("JSON structure exceeds finite bounds")
        if isinstance(item,float) and not math.isfinite(item):raise WorkbenchError("Nonfinite JSON number")
        if isinstance(item,dict):pending.extend((v,depth+1) for v in item.values())
        elif isinstance(item,list):pending.extend((v,depth+1) for v in item)
    return value

def example_path(directory,name,suffix):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",name) or not name.endswith(suffix):
        raise WorkbenchError("Invalid bundled example basename")
    path=(directory/name).resolve()
    if path.parent!=directory.resolve():raise WorkbenchError("Bundled example escapes its archive directory")
    return path

def archived_examples(directory=None):
    """Inventory immutable packaged originals; no arbitrary file paths or RF."""
    directory=Path(directory or ARCHIVED_EXAMPLES)
    index=directory/"index.json"
    if not index.is_file():return {"examples":[],"errors":[],"status":"NOT_PACKAGED"}
    result={"examples":[],"errors":[],"status":"AVAILABLE"};ids=set()
    try:
        if index.stat().st_size>65536:raise WorkbenchError("Bundled example index exceeds 64 KiB")
        entries=checked_json(index.read_text(encoding="utf-8"))
        if not isinstance(entries,list) or len(entries)>16:raise WorkbenchError("Expected up to sixteen bundled example entries")
    except (OSError,UnicodeError,WorkbenchError) as exc:
        return {"examples":[],"errors":[str(exc)],"status":"INVALID_INDEX"}
    for ordinal,entry in enumerate(entries):
        try:
            if not isinstance(entry,dict):raise WorkbenchError("Example entry must be an object")
            identity=entry.get("id")
            if not isinstance(identity,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}",identity) or identity in ids:
                raise WorkbenchError("Invalid or duplicate example ID")
            ids.add(identity)
            label=entry.get("label")
            if not isinstance(label,str) or not 1<=len(label)<=256:raise WorkbenchError("Invalid example label")
            sample=example_path(directory,entry.get("file"),".iqs")
            manifest_path=example_path(directory,entry.get("manifest"),".json")
            if not 0<sample.stat().st_size<=MAX_FILE_BYTES or not 0<manifest_path.stat().st_size<=16384:
                raise WorkbenchError("Example or provenance exceeds its finite size bound")
            manifest=checked_json(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(manifest,dict):raise WorkbenchError("Example provenance must be an object")
            expected=manifest.get("input_sha256")
            if not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise WorkbenchError("Example provenance requires its original SHA-256")
            data=sample.read_bytes()
            if hashlib.sha256(data).hexdigest()!=expected:raise WorkbenchError("Original example SHA-256 differs from its provenance")
            if manifest.get("id",identity)!=identity or manifest.get("input_file",sample.name)!=sample.name:
                raise WorkbenchError("Example index and original-file provenance disagree")
            if "git_blob" in manifest:
                git_blob=hashlib.sha1(b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()
                if manifest["git_blob"]!=git_blob:raise WorkbenchError("Original example Git blob differs from its provenance")
            rate=integer(manifest,"sample_rate_hz",125000,1000,1000000)
            result["examples"].append({"id":identity,"label":label,"file":sample.name,"manifest_file":manifest_path.name,
                "bytes":len(data),"input_sha256":expected,"sample_rate_hz":rate,"provenance":manifest,
                "manifest_sha256":hashlib.sha256(manifest_path.read_bytes()).hexdigest()})
        except (OSError,UnicodeError,WorkbenchError) as exc:result["errors"].append("Example "+str(ordinal+1)+": "+str(exc))
    if not result["examples"]:result["status"]="UNAVAILABLE"
    elif result["errors"]:result["status"]="PARTIALLY_AVAILABLE"
    return result

def load_example(identity,directory=None):
    directory=Path(directory or ARCHIVED_EXAMPLES)
    if not isinstance(identity,str):raise WorkbenchError("Choose a bundled archive example")
    catalog=archived_examples(directory)
    selected=next((item for item in catalog["examples"] if item["id"]==identity),None)
    if selected is None:raise WorkbenchError("Bundled archive example is absent or failed provenance checks")
    data=example_path(directory,selected["file"],".iqs").read_bytes()
    if hashlib.sha256(data).hexdigest()!=selected["input_sha256"]:raise WorkbenchError("Example changed after its provenance check")
    return selected,data

def integer(settings,name,default,low,high):
    value=settings.get(name,default)
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not low<=value<=high or not math.isfinite(value) or int(value)!=value:
        raise WorkbenchError(name+" is outside its supported integer range")
    return int(value)

def real(settings,name,default,low,high):
    value=settings.get(name,default)
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not low<=value<=high or not math.isfinite(value):
        raise WorkbenchError(name+" is outside its supported range")
    return float(value)

def engine_path(explicit=None):
    choices=[explicit,os.environ.get("SRI_HOST"),ROOT/"native"/"sri_host.exe",ROOT/"native"/"sri_host",
             ROOT/"build"/"sri-native"/"sri_host.exe",ROOT/"build"/"sri-native"/"sri_host",
             ROOT/"build"/"sri_host.exe",ROOT/"build"/"sri_host",ROOT/"sri_host.exe",ROOT/"sri_host"]
    for choice in choices:
        if choice and Path(choice).is_file():return Path(choice).resolve()
    return None

def decode_upload(request,limit):
    encoded=request.get("data_b64","")
    if not isinstance(encoded,str) or len(encoded)>4*((limit+2)//3):
        raise WorkbenchError("Uploaded file exceeds the finite import limit")
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError) as exc:raise WorkbenchError("Invalid base64 file") from exc
    if not raw or len(raw)>limit:raise WorkbenchError("Empty or oversized input")
    return raw

def decimal_index(value):
    if isinstance(value,int) and not isinstance(value,bool):
        value=str(value)
    if not isinstance(value,str) or not value or len(value)>20 or any(c not in "0123456789" for c in value):
        raise WorkbenchError("first_index must be an unsigned decimal integer string")
    number=int(value)
    if number>0xffffffffffffffff:raise WorkbenchError("first_index exceeds uint64")
    return str(number)

def validated_settings(settings):
    if not isinstance(settings,dict):raise WorkbenchError("Settings must be an object")
    profile=settings.get("profile","hybrid")
    if profile not in PROFILES:raise WorkbenchError("Unknown profile")
    fft=integer(settings,"fft",512,64,2048)
    if fft&(fft-1):raise WorkbenchError("FFT must be a power of two")
    rate=integer(settings,"rate",125000,1000,1000000)
    factor=integer(settings,"factor",8,2,64)
    if factor not in (2,4,8,16,32,64):raise WorkbenchError("Unsupported decimation factor")
    stages=settings.get("stages",[])
    if not isinstance(stages,list) or len(stages)>3 or any(isinstance(x,bool) or x not in (2,4,8) for x in stages):
        raise WorkbenchError("Stages must be up to three factors selected from2,4,8")
    if stages:
        factor=math.prod(stages)
        if factor>64:raise WorkbenchError("Combined decimation exceeds64")
    channel_format=settings.get("channel_format","iq16")
    if channel_format not in ("iq16","f32"):raise WorkbenchError("Unknown channel format")
    channel_backend=settings.get("channel_backend","float")
    if channel_backend not in ("float","q15","float-symmetric","q15-symmetric"):raise WorkbenchError("Unknown channel backend")
    window=settings.get("window","hann")
    if window not in ("hann","rect"):raise WorkbenchError("Unknown spectral window")
    power_backend=settings.get("power_backend","log10")
    if power_backend not in ("log10","threshold"):raise WorkbenchError("Unknown compact spectrum encoding backend")
    retrigger=settings.get("retrigger","extend")
    if retrigger not in ("extend","ignore"):raise WorkbenchError("Unknown retrigger policy")
    defaults=[rate*.113,-rate*.16,rate*.24] if profile=="multichannel" else [rate*.113]
    centers=settings.get("centers_hz",defaults)
    if not isinstance(centers,list) or not 1<=len(centers)<=4:raise WorkbenchError("One to four channel centers required")
    if profile=="multichannel" and len(centers)<2:raise WorkbenchError("MULTICHANNEL requires at least two selected centers")
    centers=[real({"center":x},"center",0,-rate*.49,rate*.49) for x in centers]
    result={"profile":profile,"fft":fft,"rate":rate,"window":window,"power_backend":power_backend,
        "band_low_hz":real(settings,"band_low_hz",-rate/2,-rate/2,rate/2),
        "band_high_hz":real(settings,"band_high_hz",rate/2,-rate/2,rate/2),
        "occupied_fraction":real(settings,"occupied_fraction",.99,.01,1),
        "stats_every_samples":integer(settings,"stats_every_samples",rate,1,4000000),
        "hop":integer(settings,"hop",fft,1,fft),"average":integer(settings,"average",4,1,1024),
        "factor":factor,"stages":stages,"taps":integer(settings,"taps",129,3,129),
        "channel_cutoff":real(settings,"channel_cutoff",0,0,.499/factor),
        "centers_hz":centers,"channel_format":channel_format,"channel_backend":channel_backend,
        "pre":integer(settings,"pre",256,0,16384),"post":integer(settings,"post",512,0,16384),
        "capture_capacity":integer(settings,"capture_capacity",2048,1,65536),
        "capture_slots":integer(settings,"capture_slots",2,1,4),
        "trigger_ratio":real(settings,"trigger_ratio",8,1.001,10000),
        "trigger_floor":real(settings,"trigger_floor",64,.001,32768),
        "trigger_window":integer(settings,"trigger_window",32,1,4096),
        "warmup_windows":integer(settings,"warmup_windows",8,1,64),
        "attack":integer(settings,"attack",2,1,4096),
        "release_windows":integer(settings,"release_windows",2,1,4096),
        "release_ratio":real(settings,"release_ratio",2,1,9999),
        "noise_alpha":real(settings,"noise_alpha",.0625,.000001,1),
        "retrigger":retrigger,"spectral_ratio":real(settings,"spectral_ratio",16,1.001,10000),
        "peak_persistence":integer(settings,"peak_persistence",3,1,65535),
        "holdoff":integer(settings,"holdoff",256,0,1000000),
        "first_index":decimal_index(settings.get("first_index","0")),
        "epoch":integer(settings,"epoch",1,0,4294967295),
        "generation":integer(settings,"generation",1,1,4294967295),
        "source_config_id":integer(settings,"source_config_id",0,0,4294967295),
        "gap_at":integer(settings,"gap_at",0,0,MAX_PAIRS),
        "gap_size":integer(settings,"gap_size",0,0,4000000),
        "block":integer(settings,"block",256,1,512),
        "export_budget":integer(settings,"export_budget",4096,0,1048576),
        "stall_every":integer(settings,"stall_every",0,0,1000000),
        "stall_blocks":integer(settings,"stall_blocks",0,0,1000000)}
    if not result["taps"]%2:raise WorkbenchError("FIR taps must be odd")
    if result["band_low_hz"]>=result["band_high_hz"]:raise WorkbenchError("Measurement band must have positive width")
    if result["release_ratio"]>=result["trigger_ratio"]:raise WorkbenchError("Release ratio must be lower than trigger ratio")
    if result["pre"]+result["post"]+1>result["capture_capacity"]:
        raise WorkbenchError("Capture capacity must cover pre-trigger, trigger and post-trigger samples")
    if bool(result["gap_at"])!=bool(result["gap_size"]):raise WorkbenchError("Set both gap location and gap size, or both zero")
    return result

def command_for(engine,input_path,output_path,report_path,settings,generated,iqs=False):
    args=[str(engine),"--input-iqs" if iqs else "--input",str(input_path),"--output",str(output_path),"--report",str(report_path)]
    flags={"profile":"--profile","rate":"--rate","fft":"--fft","hop":"--hop","average":"--average","window":"--window","power_backend":"--power-backend",
        "band_low_hz":"--band-low-hz","band_high_hz":"--band-high-hz",
        "occupied_fraction":"--occupied-fraction","stats_every_samples":"--stats-every",
        "factor":"--factor","taps":"--taps","channel_cutoff":"--channel-cutoff","channel_backend":"--channel-backend",
        "pre":"--pre","post":"--post","capture_capacity":"--capture-capacity","capture_slots":"--capture-slots",
        "trigger_ratio":"--trigger-ratio","trigger_floor":"--trigger-floor","trigger_window":"--trigger-window",
        "warmup_windows":"--warmup-windows","attack":"--attack","release_windows":"--release-windows",
        "release_ratio":"--release-ratio","noise_alpha":"--noise-alpha","retrigger":"--retrigger",
        "spectral_ratio":"--spectral-ratio","peak_persistence":"--peak-persistence",
        "holdoff":"--holdoff","block":"--block","channel_format":"--channel-format",
        "first_index":"--first-index","epoch":"--epoch","generation":"--generation","source_config_id":"--source-config-id",
        "gap_at":"--gap-at","gap_size":"--gap-size",
        "export_budget":"--export-budget","stall_every":"--stall-every","stall_blocks":"--stall-blocks"}
    for name,flag in flags.items():args.extend((flag,str(settings[name])))
    if settings["stages"]:args.extend(("--stages",",".join(str(x) for x in settings["stages"])))
    for center in settings["centers_hz"]:args.extend(("--center-hz",str(center)))
    if generated:args.append("--generated-input")
    return args

def attach_identity(identity,data,settings,manifest=None,generated=False):
    count=len(data)//2;origin=int(settings["first_index"]);gap_at=settings["gap_at"];gap_size=settings["gap_size"]
    if gap_at>=count or origin+count+gap_size>0xffffffffffffffff:
        raise WorkbenchError("Sample span or injected gap is outside its finite uint64 range")
    if gap_at and settings["epoch"]==4294967295:raise WorkbenchError("Injected gap would overflow the epoch")
    if manifest is not None:
        if not isinstance(manifest,dict) or len(json.dumps(manifest))>16384:
            raise WorkbenchError("Provenance manifest must be a bounded JSON object")
        digest=manifest.get("input_sha256")
        if digest!=hashlib.sha256(data).hexdigest():raise WorkbenchError("Provenance manifest SHA-256 does not match these original bytes")
        checks={"first_index":settings["first_index"],"epoch":settings["epoch"],
                "generation":settings["generation"],"sample_rate_hz":settings["rate"],"source_config_id":settings["source_config_id"]}
        for key,value in checks.items():
            if key in manifest and str(manifest[key])!=str(value):
                raise WorkbenchError("Provenance manifest disagrees with selected "+key)
        identity["provided_manifest"]={k:manifest[k] for k in
            ("input_sha256","first_index","epoch","generation","sample_rate_hz","original_source","source_config_id","recording_id","notes")
            if k in manifest}
    identity["first_index"]=settings["first_index"];identity["epoch"]=settings["epoch"]
    identity["generation"]=settings["generation"];identity["source_config_id"]=settings["source_config_id"]
    identity["index_semantics"]="GENERATED_SAMPLE_IDENTITY" if generated else (
        "SHA256_MATCHED_SUPPLIED_ORIGIN" if manifest else
        "SUPPLIED_ORIGIN_UNAUTHENTICATED" if origin else "FILE_RELATIVE_IQ8_ORIGIN")
    identity["timestamp_semantics"]="nominal generated workload timing" if generated else "no observed acquisition timestamp supplied"
    segments=[]
    first_count=gap_at or count
    segments.append({"file_first":0,"count":first_count,"first_index":str(origin),"epoch":settings["epoch"]})
    if gap_at:segments.append({"file_first":gap_at,"count":count-gap_at,
        "first_index":str(origin+gap_at+gap_size),"epoch":settings["epoch"]+1})
    identity["segments"]=segments
    original_truth=identity.get("truth_intervals",[])
    identity["file_truth_intervals"]=original_truth
    mapped=[]
    for interval in original_truth:
        for segment in segments:
            a=max(int(interval["first"]),segment["file_first"])
            b=min(int(interval["end_exclusive"]),segment["file_first"]+segment["count"])
            if b>a:mapped.append({**interval,"first":str(int(segment["first_index"])+a-segment["file_first"]),
                "end_exclusive":str(int(segment["first_index"])+b-segment["file_first"]),"epoch":segment["epoch"]})
    identity["truth_intervals"]=mapped
    return identity

def iqs_identity(data,settings,report,filename,manifest=None):
    """Cross-check native accepted frames against immutable uploaded IQS1 bytes.

    Native C remains the processing reader. This independent structural check
    supplies byte offsets for raw inspection, never a flattened replacement input.
    """
    if not isinstance(report,dict) or report.get("source_kind")!="ARCHIVED_IQS_REPLAY":
        raise WorkbenchError("Native report does not identify strict IQS replay")
    native=report.get("iqs_source",{});accepted=native.get("frames")
    if not isinstance(accepted,list) or not 1<=len(accepted)<=MAX_IQS_FRAMES:
        raise WorkbenchError("Native IQS frame provenance is absent or exceeds its bound")
    frames=[];offset=0;total=0;previous=None;epoch=settings["epoch"]
    header=struct.Struct("<4sIQHBBHBB")
    for expected in accepted:
        if len(data)-offset<header.size:raise WorkbenchError("IQS provenance reaches a truncated header")
        magic,sequence,first,count,bits,flags,decimation,gain,shift=header.unpack_from(data,offset)
        if magic!=b"IQS1" or bits!=8 or not 1<=count<=512 or flags&~3 or shift>24 or decimation not in (64,128,256,512,1024) or first+count>0xffffffffffffffff:
            raise WorkbenchError("IQS raw-inspection header is invalid")
        end=offset+24+2*count+4
        if end>len(data) or zlib.crc32(data[offset:end-4])&0xffffffff!=struct.unpack_from("<I",data,end-4)[0]:
            raise WorkbenchError("IQS raw-inspection CRC or payload is invalid")
        if previous:
            delta=(sequence-previous["sequence"])&0xffffffff
            if not 1<=delta<=0x7fffffff or first<previous["first"]+previous["count"]:
                raise WorkbenchError("IQS frames overlap or are reordered")
            if decimation!=previous["decimation"] or shift!=previous["shift"]:
                raise WorkbenchError("IQS acquisition configuration changes inside this recording")
            if delta!=1 or first!=previous["first"]+previous["count"] or flags&1:epoch+=1
        if epoch>0xffffffff:raise WorkbenchError("IQS mapped epoch overflows uint32")
        metadata={"sequence":sequence,"first_index":str(first),"count":count,"bits":bits,"flags":flags,
            "decimation":decimation,"gain":gain,"shift":shift,"mapped_epoch":epoch}
        if not isinstance(expected,dict) or any(expected.get(key)!=value for key,value in metadata.items()):
            raise WorkbenchError("Native IQS provenance disagrees with the original uploaded frame")
        frames.append({**metadata,"epoch":epoch,"generation":settings["generation"],"payload_offset":offset+24})
        previous={"sequence":sequence,"first":first,"count":count,"decimation":decimation,"shift":shift}
        total+=count;offset=end
        if total>MAX_IQS_PAIRS:raise WorkbenchError("IQS sample count exceeds the finite replay bound")
    if offset!=len(data) or report.get("input_samples")!=total or native.get("crc32")!=zlib.crc32(data)&0xffffffff:
        raise WorkbenchError("Native IQS report does not cover the complete original file")
    digest=hashlib.sha256(data).hexdigest()
    identity={"classification":"AUTHORIZED_IQS_REPLAY","filename":str(filename)[:256],
        "pairs":total,"sample_rate_hz":settings["rate"],"input_sha256":digest,"original_file_bytes":len(data),
        "first_index":frames[0]["first_index"],"generation":settings["generation"],"epoch":settings["epoch"],
        "source_config_id":settings["source_config_id"],"index_semantics":"ORIGINAL_IQS1_FRAME_IDENTITIES",
        "timestamp_semantics":"IQS1 has no acquisition timestamp; native replay uses unknown-zero",
        "frames":frames,"truth_intervals":[],"note":"Authorized archived IQS1 replay through the production C reader. Original indices, flags, gain and frame identities are preserved; source provenance remains supplied, not authenticated."}
    span=int(frames[-1]["first_index"])+frames[-1]["count"]-int(frames[0]["first_index"])
    identity["index_span_pairs"]=str(span);identity["missing_index_pairs"]=str(span-total)
    if manifest is not None:
        if not isinstance(manifest,dict) or len(json.dumps(manifest))>16384 or manifest.get("input_sha256")!=digest:
            raise WorkbenchError("IQS provenance must be bounded JSON matching the original file SHA-256")
        identity["provided_manifest"]=checked_json(json.dumps(manifest,allow_nan=False))
    return identity

def execute(request,engine,examples_dir=None):
    if not isinstance(request,dict):raise WorkbenchError("Request must be an object")
    source=request.get("source","generated")
    example=None;example_data=None
    if source=="example":
        example,example_data=load_example(request.get("example_id"),examples_dir)
        # Bundled originals are selected explicitly by the local operator;
        # only validated entries from the packaged index use this route.
        request={**request,"source":"iqs","authorized":True,"filename":example["file"],"provenance":example["provenance"]}
        source="iqs"
    if source=="records":
        data=decode_upload(request,MAX_FILE_BYTES)
        result=decode(data)
        if not result["diagnostics"].get("valid_frames"):raise WorkbenchError("No complete CRC-valid SRI2 records were found")
        return {"classification":"SAVED_RECORD_REPLAY","source":{"classification":"IMPORTED_SRI_RECORDS",
            "filename":str(request.get("filename","saved-records.sri"))[:256],"sha256":hashlib.sha256(data).hexdigest(),
            "note":"Header source flags are preserved; this import does not authenticate physical provenance."},
            "decoded":result,"recording_b64":base64.b64encode(data).decode("ascii"),"engine_report":None}
    settings=validated_settings(request.get("settings",{}))
    if source=="generated":
        generator=request.get("generator",{})
        if not isinstance(generator,dict):raise WorkbenchError("Generator settings must be an object")
        signal=generator.get("signal","bursts")
        if signal not in SIGNALS:raise WorkbenchError("Unknown generated signal")
        count=integer(generator,"pairs",65536,64,MAX_PAIRS)
        seed=integer(generator,"seed",TRAIN_SEED,0,4294967295)
        frequency=real(generator,"frequency_hz",settings["rate"]*.113,-settings["rate"]*.49,settings["rate"]*.49)
        amplitude=real(generator,"amplitude",70,0,256)
        noise=real(generator,"noise",2,0,64)
        data,identity=generate(signal,count,settings["rate"],seed,frequency,amplitude,noise)
    elif source=="iqs":
        if request.get("authorized") is not True:raise WorkbenchError("Confirm this archived IQS recording is authorized before importing")
        if settings["first_index"]!="0" or settings["gap_at"] or settings["gap_size"]:
            raise WorkbenchError("IQS preserves recorded origins and gaps; leave the override origin and injected gap controls at zero")
        data=example_data if example_data is not None else decode_upload(request,MAX_FILE_BYTES)
        identity=None
    elif source=="iq8":
        if request.get("authorized") is not True:raise WorkbenchError("Confirm this IQ8 recording is authorized before importing")
        data=decode_upload(request,MAX_PAIRS*2)
        if len(data)%2 or len(data)<128:raise WorkbenchError("IQ8 requires at least64 complete signed I/Q pairs")
        identity={"classification":"AUTHORIZED_IQ8_REPLAY","filename":str(request.get("filename","input.iq8"))[:256],
            "pairs":len(data)//2,"sample_rate_hz":settings["rate"],"input_sha256":hashlib.sha256(data).hexdigest(),
            "truth_intervals":[],"note":"The rate is the supplied replay label. No hardware is accessed."}
    else:raise WorkbenchError("Unknown source")
    if source!="iqs":identity=attach_identity(identity,data,settings,request.get("provenance"),source=="generated")
    if source!="generated" and settings["gap_at"]:
        raise WorkbenchError("Synthetic gap injection is available only for generated inputs; recorded gaps belong in SRI records")
    if not engine:
        raise WorkbenchError("The native sri_host engine is missing. Extract the complete evaluator archive, or set SRI_HOST to the built executable. Saved SRI records can still be inspected.")
    with tempfile.TemporaryDirectory(prefix="sri-workbench-") as temporary:
        directory=Path(temporary);input_path=directory/("input.iqs" if source=="iqs" else "input.iq8");output_path=directory/"output.sri";report_path=directory/"report.json"
        input_path.write_bytes(data)
        command=command_for(engine,input_path,output_path,report_path,settings,source=="generated",source=="iqs")
        try:
            completed=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60,check=False)
        except subprocess.TimeoutExpired as exc:raise WorkbenchError("Finite native processing exceeded the60second bound") from exc
        if completed.returncode:
            detail=(completed.stderr or completed.stdout).strip()[-3000:]
            raise WorkbenchError("Native processing refused this configuration (exit "+str(completed.returncode)+"): "+detail)
        if not output_path.is_file() or output_path.stat().st_size>MAX_FILE_BYTES:
            raise WorkbenchError("Native output is absent or exceeds the finite record limit")
        recording=output_path.read_bytes();decoded=decode(recording)
        report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    if source=="iqs":identity=iqs_identity(data,settings,report,request.get("filename","input.iqs"),request.get("provenance"))
    if example:
        identity["example_id"]=example["id"];identity["example_label"]=example["label"]
        identity["provided_manifest_sha256"]=example["manifest_sha256"]
        identity["nominal_recorded_rate_hz"]=example["sample_rate_hz"]
        identity["processing_rate_overridden"]=settings["rate"]!=example["sample_rate_hz"]
        identity["note"]="Preserved repository campaign replay. Original IQS1 bytes match the bundled SHA-256 provenance. This is current host processing of an archived sample; no new physical acquisition or target timing is established."
        if identity["processing_rate_overridden"]:identity["note"]+=" Processing uses a user-selected rate label different from the archive's nominal recorded request."
    return {"classification":"HOST_NATIVE_GENERATED_INPUT" if source=="generated" else "HOST_NATIVE_IQS_REPLAY" if source=="iqs" else "HOST_NATIVE_REPLAY",
        "source":identity,"settings":settings,"decoded":decoded,"engine_report":report,
        "input_iq8_b64":base64.b64encode(data).decode("ascii") if source!="iqs" else None,
        "input_iqs_b64":base64.b64encode(data).decode("ascii") if source=="iqs" else None,
        "recording_b64":base64.b64encode(recording).decode("ascii"),
        "note":"Native desktop execution measures host costs. ESP32-S3 runtime, memory peaks and RF behavior require separate local qualification."}

def make_server(engine=None,port=0,assets=None,examples_dir=None):
    assets=Path(assets or ROOT/"web"/"s3-resident")
    session=secrets.token_urlsafe(24)
    gate=threading.BoundedSemaphore(1)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass
        def send(self,status,body,content_type="application/json; charset=utf-8"):
            if not isinstance(body,bytes):body=body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(body)
        def json(self,status,value):self.send(status,json.dumps(json_safe(value),allow_nan=False))
        def do_GET(self):
            if self.path=="/api/info":
                self.json(200,{"schema":"sri-workbench/v1","session":session,"engine_available":engine is not None,
                    "profiles":PROFILES,"signals":SIGNALS,"maximum_pairs":MAX_PAIRS,"radio_access":False,
                    "archived_examples":archived_examples(examples_dir)})
                return
            resources={"/":("index.html","text/html; charset=utf-8"),"/index.html":("index.html","text/html; charset=utf-8"),
                       "/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if self.path not in resources:self.json(404,{"error":"Unknown local resource"});return
            name,mime=resources[self.path];path=assets/name
            if not path.is_file():self.json(503,{"error":"Workbench assets are missing from the archive"});return
            self.send(200,path.read_bytes(),mime)
        def do_POST(self):
            if self.path!="/api/run":self.json(404,{"error":"Unknown action"});return
            expected="http://127.0.0.1:"+str(self.server.server_port)
            if self.headers.get("Origin") not in (None,expected) or self.headers.get("X-SRI-Session")!=session:
                self.json(403,{"error":"Use the local workbench page for this session"});return
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":
                self.json(415,{"error":"JSON request required"});return
            try:length=int(self.headers.get("Content-Length","-1"))
            except ValueError:length=-1
            if not 0<length<=MAX_REQUEST:self.json(413,{"error":"Request size outside finite bounds"});return
            if not gate.acquire(blocking=False):self.json(409,{"error":"A finite experiment is already running"});return
            try:
                request=checked_json(self.rfile.read(length).decode("utf-8"))
                self.json(200,execute(request,engine,examples_dir))
            except (WorkbenchError,ValueError,OSError,UnicodeDecodeError) as exc:
                self.json(400,{"error":str(exc)})
            finally:gate.release()
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path);parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args(argv)
    if not 0<=args.port<=65535:parser.error("port must be0..65535")
    engine=engine_path(args.engine);server=make_server(engine,args.port)
    address="http://127.0.0.1:"+str(server.server_port)+"/"
    print("Resident SDR workbench: "+address,flush=True)
    print("Offline generated/replay only. Native engine "+("available." if engine else "missing; saved-record inspection remains available."),flush=True)
    if not args.no_browser:webbrowser.open(address)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
