"""Inspect a saved mixed SRI2/target-console log without opening hardware.

The original bytes are retained. Console JSON is parsed only outside plausible
binary frame ranges; malformed, duplicate-key, nonfinite and incomplete lines
remain explicit. Imported self-reported telemetry does not authenticate a board.
"""
from __future__ import annotations
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import hashlib
import html
import io
import json
import math
from pathlib import Path
import re
try:
    from .s3_resident_decode import decode, MAX_FILE_BYTES
except ImportError:
    from s3_resident_decode import decode, MAX_FILE_BYTES

MAX_LINE_BYTES=65536
MAX_TELEMETRY_RECORDS=10000
MAX_RECEIPT_BYTES=2*1024*1024
PREFIXES=(b"SRI_BENCH ",b"SRI_TARGET ",b"SRI_REPLAY_BEGIN ",b"SRI_REPLAY_END ",b"SRIRESULT ")
IDENTITY_FIELDS=("source_commit","source_dirty","profile","memory","source_generator","power_backend","generation","rate_workload_hz")
COUNTER_FIELDS=("generated_samples","processed_samples","discarded_samples","queue_refused_blocks",
    "queue_high_water_blocks","acquisition_pending_blocks","graph_state_bytes","hot_workspace_bytes",
    "cold_retention_bytes","task_internal_bytes","task_psram_bytes","psram_physical_bytes",
    "initial_internal_free","admitted_internal_free","min_internal_free_since_boot",
    "min_psram_free_since_boot","esp_dsp_init_internal_delta_bytes","finish_calls","finish_us",
    "source_calls","generated_blocks","source_callback_failures","source_invalid_replies","source_rejected_blocks","source_rejected_samples",
    "acquisition_offered_samples","acquisition_published_samples","acquisition_dropped_samples",
    "acquisition_consumed_samples","acquisition_pending_samples","process_failures","export_invalid_records")

class TargetReportError(ValueError):
    pass

def digest(data):
    return hashlib.sha256(data).hexdigest()

def exact_json(value):
    if isinstance(value,dict):return {key:exact_json(item) for key,item in value.items()}
    if isinstance(value,list):return [exact_json(item) for item in value]
    if isinstance(value,int) and not isinstance(value,bool) and abs(value)>9007199254740991:return str(value)
    return value

def _object(pairs):
    value={}
    for key,item in pairs:
        if key in value:raise TargetReportError("duplicate JSON key: "+key)
        value[key]=item
    return value

def strict_json(raw):
    def constant(value):raise TargetReportError("nonfinite JSON constant: "+value)
    try:
        value=json.loads(raw.decode("utf-8"),object_pairs_hook=_object,parse_constant=constant)
    except (UnicodeDecodeError,json.JSONDecodeError,RecursionError) as exc:
        raise TargetReportError(str(exc)) from exc
    stack=[(value,0)]
    while stack:
        item,depth=stack.pop()
        if depth>32:raise TargetReportError("JSON nesting exceeds32")
        if isinstance(item,float) and not math.isfinite(item):raise TargetReportError("nonfinite numeric JSON value")
        if isinstance(item,dict):stack.extend((v,depth+1) for v in item.values())
        elif isinstance(item,list):stack.extend((v,depth+1) for v in item)
    if not isinstance(value,dict):raise TargetReportError("telemetry JSON must be an object")
    return value

def outside_ranges(length,ranges):
    cursor=0
    for first,last in ranges:
        if cursor<first:yield cursor,first
        cursor=max(cursor,last)
    if cursor<length:yield cursor,length

def replay_begin(raw):
    """Parse the bounded key/value envelope emitted by prepare_receiver.py."""
    try:tokens=raw.decode("ascii").split()
    except UnicodeDecodeError as exc:raise TargetReportError("replay-begin envelope is not ASCII") from exc
    result={}
    for token in tokens:
        if "=" not in token:raise TargetReportError("replay-begin token is not key=value")
        key,value=token.split("=",1)
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,63}",key) or not value or len(value)>256:
            raise TargetReportError("invalid replay-begin key or value")
        if key in result:raise TargetReportError("duplicate replay-begin key: "+key)
        result[key]=value
    required=("id","profile","generation","source_config_id","original_iqs_bytes","radio_off")
    if any(key not in result for key in required):raise TargetReportError("incomplete replay-begin envelope")
    if not re.fullmatch(r"[0-9a-fA-F]{32}",result["id"]):raise TargetReportError("capture id must contain 32 hexadecimal digits")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}",result["profile"]):raise TargetReportError("invalid replay profile label")
    for key in ("generation","source_config_id","original_iqs_bytes","radio_off"):
        text=result[key]
        if not re.fullmatch(r"0|[1-9][0-9]{0,9}",text) or int(text)>0xffffffff:
            raise TargetReportError("replay-begin integer outside uint32: "+key)
        result[key]=int(text)
    if not result["generation"] or result["radio_off"] not in (0,1):raise TargetReportError("invalid replay lifecycle or radio-off claim")
    result["capture_id"]=result["id"]
    return result

def parse_console(data,binary_ranges):
    records=[];errors=[];counts=Counter()
    def error(offset,code,message,raw):
        counts[code]+=1
        if len(errors)<256:errors.append({"offset":offset,"code":code,"message":message,"bytes":len(raw),
            "sha256":digest(raw),"preview":raw[:240].decode("utf-8",errors="replace")})
    for first,last in outside_ranges(len(data),binary_ranges):
        cursor=first
        while cursor<last:
            newline=data.find(b"\n",cursor,last)
            complete=newline>=0
            end=newline+1 if complete else last
            raw=data[cursor:end];line=raw.rstrip(b"\r\n").lstrip(b" \t")
            prefix=next((p for p in PREFIXES if line.startswith(p)),None)
            if prefix:
                if not complete:error(cursor,"truncated_json_lines","recognized telemetry has no complete newline before a binary boundary or end of file",raw)
                elif len(raw)>MAX_LINE_BYTES:error(cursor,"oversized_json_lines","telemetry line exceeds64KiB",raw)
                elif len(records)>=MAX_TELEMETRY_RECORDS:error(cursor,"telemetry_record_limit","finite10000-record limit reached",raw)
                else:
                    try:value=replay_begin(line[len(prefix):]) if prefix==b"SRI_REPLAY_BEGIN " else strict_json(line[len(prefix):])
                    except (TargetReportError,ValueError,OverflowError) as exc:error(cursor,"malformed_json_lines",str(exc),raw)
                    else:
                        records.append({"offset":cursor,"end_offset":end,"prefix":prefix.decode().strip(),
                            "line_sha256":digest(raw),"value":value})
                        counts["accepted_key_value_lines" if prefix==b"SRI_REPLAY_BEGIN " else "accepted_json_lines"]+=1
            else:
                counts["other_console_bytes"]+=len(raw)
                if raw.strip():counts["other_console_lines"]+=1
            cursor=end
    counts["excluded_binary_bytes"]=sum(last-first for first,last in binary_ranges)
    return records,errors,dict(counts)

def category(prefix,value):
    if prefix=="SRI_REPLAY_BEGIN":return "RECEIVER_REPLAY_BEGIN"
    if prefix=="SRI_REPLAY_END":return "RECEIVER_REPLAY_END"
    if prefix=="SRIRESULT":return "RECEIVER_MOMENTS"
    status=str(value.get("status","UNREPORTED"))
    if "REFUSED" in status:return "REFUSAL"
    if prefix=="SRI_BENCH":
        if value.get("kind")=="timing":return "KERNEL_TIMING"
        if "numerical" in str(value.get("kind","")):return "NUMERICAL"
        return "BENCHMARK_STATUS"
    if value.get("schema") in ("sri-target-service/1","sri-target-service/2"):return "SERVICE"
    return "LIFECYCLE"

def unsigned(value):
    return isinstance(value,int) and not isinstance(value,bool) and 0<=value<=0xffffffffffffffff

def unsigned_or_decimal(value):
    if unsigned(value):return value
    if isinstance(value,str) and re.fullmatch(r"0|[1-9][0-9]{0,19}",value):
        number=int(value)
        if number<=0xffffffffffffffff:return number
    return None

def service_accounting(value):
    names=("generated_samples","processed_samples","discarded_samples","source_rejected_samples",
        "acquisition_offered_samples","acquisition_published_samples","acquisition_dropped_samples",
        "acquisition_consumed_samples","acquisition_pending_samples")
    missing=[key for key in names if not unsigned(value.get(key))]
    result={"status":"UNPROVABLE","consistent":None,"missing_or_noninteger_fields":missing,"checks":[],
        "scope":"Whole-block outcome arithmetic on an explicitly completed, cleanup-safe saved snapshot. Discarded samples belong to blocks not fully completed by the graph; earlier processing stages may already have emitted partial outputs. This does not authenticate hardware execution."}
    if value.get("schema")!="sri-target-service/2":
        result["reason"]="Legacy or unknown service schema does not declare the complete disjoint sample accounting contract";return result
    if value.get("completed") is not True or value.get("cleanup_safe") is not True or value.get("status") in ("STUCK_HELD","STUCK_CONTEXT_RETAINED_UNTIL_RESET"):
        result["reason"]="No explicit completed and cleanup-safe quiescent snapshot";return result
    if missing:
        result["reason"]="Legacy or incomplete sample counters; refused block counts cannot determine lost sample counts";return result
    checks=(
        ("generated = processed + discarded + dropped + rejected + pending",value["generated_samples"],value["processed_samples"]+value["discarded_samples"]+value["acquisition_dropped_samples"]+value["source_rejected_samples"]+value["acquisition_pending_samples"]),
        ("generated = offered + rejected",value["generated_samples"],value["acquisition_offered_samples"]+value["source_rejected_samples"]),
        ("offered = published + dropped",value["acquisition_offered_samples"],value["acquisition_published_samples"]+value["acquisition_dropped_samples"]),
        ("published = consumed + pending",value["acquisition_published_samples"],value["acquisition_consumed_samples"]+value["acquisition_pending_samples"]),
        ("consumed = processed + discarded",value["acquisition_consumed_samples"],value["processed_samples"]+value["discarded_samples"]),
    )
    result["checks"]=[{"equation":equation,"left":left,"right":right,"consistent":left==right} for equation,left,right in checks]
    call_fields=("source_calls","generated_blocks","source_callback_failures","source_invalid_replies")
    if all(unsigned(value.get(key)) for key in call_fields):
        left=value["source_calls"];right=value["generated_blocks"]+value["source_callback_failures"]+value["source_invalid_replies"]
        result["checks"].append({"equation":"source calls = generated blocks + callback failures + invalid replies","left":left,"right":right,"consistent":left==right})
    result["consistent"]=all(check["consistent"] for check in result["checks"])
    result["status"]="CONSISTENT" if result["consistent"] else "INCONSISTENT"
    return result

def observation(record,context):
    value=record["value"];identity={};basis={}
    for key in IDENTITY_FIELDS:
        if key in value:identity[key]=value[key];basis[key]="record"
        elif key in context:identity[key]=context[key];basis[key]=context.get("identity_basis","application_start")
        else:identity[key]=None;basis[key]="unreported"
    prefix=record["prefix"]
    status=value.get("status",value.get("state","UNREPORTED"))
    if prefix=="SRI_REPLAY_BEGIN":status="BEGIN_REPORTED"
    elif prefix=="SRI_REPLAY_END":status="COMPLETE_REPORTED" if value.get("complete") is True else "INCOMPLETE_REPORTED" if value.get("complete") is False else "COMPLETION_UNREPORTED"
    result={"offset":record["offset"],"prefix":prefix,"category":category(prefix,value),
        "reported_status":str(status),"kind":value.get("kind"),"kernel":value.get("kernel"),
        "identity":identity,"identity_basis":basis,"reported_source":value.get("source",context.get("source")),
        "record_sha256":record["line_sha256"],"reported_counters":{key:value[key] for key in COUNTER_FIELDS if key in value},
        "reported_value":exact_json(value)}
    result["application_index"]=context.get("application_index",0)
    if result["category"]=="SERVICE":
        result["sample_conservation"]=service_accounting(value)
        result["sample_accounting_consistent"]=result["sample_conservation"]["consistent"]
        result["sample_accounting_status"]=result["sample_conservation"]["status"]
        result["reported_accounting_valid"]=value.get("accounting_valid")
        result["reported_cleanup_safe"]=value.get("cleanup_safe")
        result["reported_finish_complete"]=value.get("finish_complete")
        if unsigned(value.get("wall_us")) and value["wall_us"] and unsigned(value.get("processed_samples")):
            result["reported_wall_completion_rate_pairs_s"]=value["processed_samples"]*1e6/value["wall_us"]
        timing=value.get("processing")
        if isinstance(timing,dict):result["reported_processing_histogram"]=exact_json(timing)
        result["latency_semantics"]="Reported service quantiles are histogram upper bounds, not exact sample quantiles."
    elif result["category"]=="KERNEL_TIMING":
        result["reported_timing"]={key:value[key] for key in ("fft_size","channels","decimation","repetitions","workspace_bytes",
            "sum_us","p50_us","p95_us","p99_us","max_us","p50_cycles","p95_cycles","max_cycles",
            "cycle_valid_repetitions","cycle_core_migrations","cycle_long_delays","warmup_repetitions") if key in value}
        result["latency_semantics"]="Reported finite repetition quantiles; timer/cycle scope is the named kernel."
    elif result["category"]=="RECEIVER_MOMENTS":
        result["reported_accounting_valid"]=value.get("accounting_valid")
        if value.get("schema")=="sri-rx-moments/1" and result["reported_status"]=="UNREPORTED":result["reported_status"]="MOMENTS_REPORTED"
        for key in ("offered_samples","processed_samples","refused_samples","source_missing_samples","resident_missing_samples",
                    "raw_drop_flag_frames","sum_i","sum_q","sum_power_codes","peak_power_codes","clipped_components",
                    "capture_status","capture_us","allocated_internal_bytes","offer_max_cycles","service_max_cycles"):
            if key in value:result["reported_counters"][key]=value[key]
        result["units_note"]="Cached moments in uncalibrated signed IQ8 code units. A physical source label is a retained claim, not authentication."
    return result

def receiver_replays(data,records,frame_ranges):
    """Retain separate receiver replay envelopes, never a generated service run."""
    sessions=[];errors=[];pending=None;starts=[first for first,last in frame_ranges]
    def finish(begin,end,reason=None,limit=None):
        first=begin["end_offset"] if begin else (end["offset"] if end else 0)
        last=end["offset"] if end else len(data) if limit is None else limit
        ranges=[[a,b] for a,b in frame_ranges[bisect_left(starts,first):bisect_left(starts,last)] if b<=last]
        framed=b"".join(data[a:b] for a,b in ranges)
        frame_count=0
        for a,b in ranges:
            cursor=a
            while cursor<b:
                cursor+=64+int.from_bytes(data[cursor+12:cursor+16],"little")
                frame_count+=1
        bvalue=begin["value"] if begin else {};evalue=end["value"] if end else {}
        capture=bvalue.get("capture_id",evalue.get("capture_id"))
        problems=[]
        if reason:problems.append(reason)
        if not begin:problems.append("MISSING_BEGIN")
        if not end:problems.append("MISSING_END")
        if begin and end and bvalue.get("capture_id")!=evalue.get("capture_id"):problems.append("CAPTURE_ID_MISMATCH")
        if begin and bvalue.get("radio_off")!=1:problems.append("RADIO_OFF_NOT_REPORTED")
        declared=evalue.get("complete")
        if end and declared is not True:problems.append("REPLAY_NOT_REPORTED_COMPLETE")
        for key in ("allocation_refused","transport_incomplete","deadline_exceeded","process_failed"):
            if evalue.get(key) is True:problems.append(key.upper())
        if end and evalue.get("input_status")!="OK":problems.append("INPUT_STATUS_NOT_OK_OR_UNREPORTED")
        driver=unsigned_or_decimal(evalue.get("driver_accepted_bytes"))
        if end and driver is None:problems.append("DRIVER_BYTE_COUNT_UNREPORTED_OR_INVALID")
        refused=unsigned_or_decimal(evalue.get("refused_records"))
        if refused:problems.append("EXPORT_REFUSALS_REPORTED")
        accepted=unsigned_or_decimal(evalue.get("accepted_records"))
        if end and accepted is None:problems.append("ACCEPTED_RECORD_COUNT_UNREPORTED_OR_INVALID")
        elif accepted is not None and accepted!=frame_count:problems.append("ACCEPTED_CAPTURE_RECORD_COUNT_MISMATCH")
        if driver is not None and driver!=len(framed):problems.append("DRIVER_CAPTURE_BYTE_MISMATCH")
        session={"replay_index":len(sessions)+1,"capture_id":capture,"profile":bvalue.get("profile"),
            "generation":bvalue.get("generation"),"source_config_id":bvalue.get("source_config_id"),
            "original_iqs_bytes_reported":bvalue.get("original_iqs_bytes"),"reported_radio_off":bvalue.get("radio_off"),
            "begin_offset":begin["offset"] if begin else None,"end_offset":end["end_offset"] if end else None,
            "envelope_status":"MATCHED_REPORTED_ENVELOPE" if not problems else "ADVERSE_OR_INCOMPLETE_ENVELOPE",
            "issues":problems,"reported_end":exact_json(evalue),"reported_complete":declared,
            "captured_crc_valid_bytes":len(framed),"captured_crc_valid_records":frame_count,"captured_crc_valid_sha256":digest(framed),"source_ranges":ranges,
            "recording_filename":"receiver-replay-%04d.sri"%(len(sessions)+1),
            "reported_driver_accepted_bytes":driver,"reported_accepted_records":accepted,"driver_minus_captured_bytes":driver-len(framed) if driver is not None else None,
            "scope":"Saved post-stop replay envelope and CRC-valid framed bytes. Original spool identity and radio state are reported claims; no physical execution is authenticated."}
        sessions.append(session)
        for problem in problems:errors.append({"replay_index":session["replay_index"],"code":problem,"capture_id":capture})
    for record in records:
        if record["prefix"]=="SRI_REPLAY_BEGIN":
            if pending:
                # Cut the incomplete earlier session before the new begin so
                # no later recording is silently attached to the earlier ID.
                finish(pending,None,"BEGIN_BEFORE_PREVIOUS_END",record["offset"])
            pending=record
        elif record["prefix"]=="SRI_REPLAY_END":
            finish(pending,record);pending=None
    if pending:finish(pending,None)
    return sessions,errors

def receipt_comparison(receipt,observations,image_sha256=None,image_key="s3_resident_instrument.bin"):
    if receipt is None:return {"status":"NOT_SUPPLIED","hardware_image_authenticated":False}
    checks=[]
    for field in ("source_commit","profile","memory","source_generator","power_backend"):
        expected=receipt.get(field)
        observed=sorted({str(row["identity"][field]) for row in observations if row["identity"].get(field) is not None})
        if expected is not None:
            checks.append({"field":field,"expected":expected,"observed":observed,
                "status":"MATCH" if observed and all(x==str(expected) for x in observed) else "MISMATCH" if observed else "UNOBSERVED"})
    dirty=[row["identity"].get("source_dirty") for row in observations if row["identity"].get("source_dirty") is not None]
    if receipt.get("schema")=="sri-target-build/1" and dirty:
        checks.append({"field":"source_dirty","expected":False,"observed":sorted(set(str(x) for x in dirty)),
            "status":"MATCH" if all(x is False for x in dirty) else "MISMATCH"})
    image=receipt.get("files",{}).get(image_key,{})
    if image_sha256:
        expected=image.get("sha256") if isinstance(image,dict) else None
        checks.append({"field":"supplied_image_sha256","image_key":image_key,"expected":expected,"observed":[image_sha256],
            "status":"MATCH" if expected==image_sha256 else "MISMATCH" if expected else "UNDECLARED"})
    states={check["status"] for check in checks}
    return {"status":"MISMATCH" if "MISMATCH" in states else "MATCHED_REPORTED_FIELDS" if "MATCH" in states else "UNMATCHED",
        "checks":checks,"hardware_image_authenticated":False,
        "note":"A matching saved receipt/image binds supplied artifacts and self-reported fields. It does not verify which image ran on a physical device."}

def build_report(data,*,filename="saved-target-log.bin",receipt=None,image_sha256=None,image_key="s3_resident_instrument.bin"):
    if not isinstance(data,bytes) or not data or len(data)>MAX_FILE_BYTES:raise TargetReportError("saved log must contain1byte..32MiB")
    decoded=decode(data,max_rows=32,max_samples=1024,include_ranges=True)
    binary=decoded["byte_ranges"]["binary_candidates"]
    records,errors,counts=parse_console(data,binary)
    observations=[];context={};groups={};application_index=0
    for record in records:
        value=record["value"]
        if record["prefix"]=="SRI_TARGET" and value.get("status")=="APPLICATION_START":
            context={key:value[key] for key in IDENTITY_FIELDS+("source",) if key in value}
            application_index+=1;context["application_index"]=application_index
        elif record["prefix"]=="SRI_REPLAY_BEGIN":
            application_index+=1
            context={"application_index":application_index,"profile":value.get("profile"),"generation":value.get("generation"),
                "source":"receiver_spool_replay_reported","identity_basis":"receiver_replay_begin"}
        effective=context
        if record["prefix"]=="SRIRESULT":effective={"application_index":application_index}
        if record["prefix"]=="SRI_REPLAY_END" and context.get("identity_basis")!="receiver_replay_begin":effective={"application_index":application_index}
        row=observation(record,effective);observations.append(row)
        if record["prefix"]=="SRI_REPLAY_END":context={"application_index":application_index}
        identity=row["identity"]
        key=(application_index,)+tuple(str(identity.get(field)) for field in IDENTITY_FIELDS)
        if key not in groups:groups[key]={"application_index":application_index,"identity":identity,"observations":0,"categories":Counter(),"reported_statuses":Counter(),"offsets":[]}
        group=groups[key];group["observations"]+=1;group["categories"][row["category"]]+=1;group["reported_statuses"][row["reported_status"]]+=1;group["offsets"].append(row["offset"])
    comparison=receipt_comparison(receipt,observations,image_sha256,image_key)
    ranges=decoded["byte_ranges"]["crc_valid_frames"]
    framed=b"".join(data[first:last] for first,last in ranges)
    replays,replay_errors=receiver_replays(data,records,ranges)
    driver_bytes=0;driver_reports=0
    for record in records:
        value=record["value"]
        if value.get("schema") in ("sri-target-service/1","sri-target-service/2") and isinstance(value.get("lanes"),list):
            lanes=value["lanes"]
            if all(isinstance(lane,dict) and unsigned(lane.get("driver_accepted_bytes")) for lane in lanes):
                driver_bytes+=sum(lane["driver_accepted_bytes"] for lane in lanes);driver_reports+=1
    faults={key:decoded["diagnostics"].get(key,0) for key in ("crc_errors","invalid_headers","invalid_records","invalid_payloads","truncated_headers","truncated_payloads","missing_export_records","reordered_or_duplicate_export")}
    faults={key:value for key,value in faults.items() if value}
    adverse=errors or faults or replay_errors or comparison["status"]=="MISMATCH" or any(
        "FAIL" in row["reported_status"] or "REFUSED" in row["reported_status"] or
        row["reported_status"] in ("ACCOUNTED_LOSS","EXPORT_INCOMPLETE","DEADLINE","STUCK_HELD","STUCK_CONTEXT_RETAINED_UNTIL_RESET") or
        row.get("sample_accounting_consistent") is False or row.get("reported_accounting_valid") is False or
        any(unsigned(row["reported_counters"].get(key)) and row["reported_counters"][key]>0 for key in ("discarded_samples","queue_refused_blocks","acquisition_dropped_samples","source_rejected_samples","source_callback_failures","source_invalid_replies","process_failures","export_invalid_records")) or row.get("reported_cleanup_safe") is False or
        row.get("reported_finish_complete") is False for row in observations)
    status="IMPORTED_WITH_ADVERSE_OBSERVATIONS" if adverse else "IMPORTED" if observations else "IMPORTED_FRAMED_RECORDS_ONLY" if framed else "NO_RECOGNIZED_TELEMETRY"
    report={"schema":"sri-saved-target-report/1","classification":"IMPORTED_SAVED_TARGET_TELEMETRY",
        "status":status,
        "source_log":{"filename":str(filename),"bytes":len(data),"sha256":digest(data)},
        "physical_hardware_execution":"NOT_AUTHENTICATED_BY_IMPORT","radio_activity":"NOT_ESTABLISHED_BY_IMPORT",
        "console_counts":counts,"console_errors":errors,"frame_faults":faults,
        "receiver_replays":replays,"receiver_replay_errors":replay_errors,
        "framed_output":{"bytes":len(framed),"sha256":digest(framed),"source_ranges":ranges},
        "observations":observations,"groups":[{**group,"categories":dict(group["categories"]),"reported_statuses":dict(group["reported_statuses"])} for group in groups.values()],
        "receipt_comparison":comparison,"record_diagnostics":decoded["diagnostics"],"record_errors":decoded["errors"],
        "record_source_flags":decoded["source_labels"],"configuration_records":decoded["configs"],"graph_statistics":decoded["stats"],
        "delivery_comparison":{"reported_driver_accepted_bytes":driver_bytes if driver_reports else None,"service_reports":driver_reports,
            "captured_crc_valid_frame_bytes":len(framed),"driver_minus_captured_bytes":driver_bytes-len(framed) if driver_reports else None,
            "scope":"Meaningful only when the saved log and service reports cover the same complete application interval. Driver enqueue is not host receipt."},
        "limitations":["No serial device, network transport, receiver, flashing or hardware activation is opened.",
            "Source flags and console statements are retained claims, not physical provenance authentication.",
            "Unknown source/profile/generation fields remain unknown; an optional build receipt is not used to invent them.",
            "Binary candidate payloads are excluded from console parsing even if their CRC fails or the payload is truncated.",
            "The raw log is the primary artifact; parsed views and CRC-valid frame extraction do not replace it."]}
    return exact_json(report),framed

CSV_FIELDS=("application_index","category","status","source_commit","source_dirty","profile","memory","source_generator","power_backend","rate_workload_hz","generation",
    "kernel","fft_size","channels","decimation","repetitions","p50_us","p95_us","p99_us","max_us",
    "processing_p50_upper_us","processing_p95_upper_us","processing_p99_upper_us","processing_max_us",
    "sample_accounting_status","generated_samples","processed_samples","discarded_samples","acquisition_dropped_samples","source_rejected_samples","acquisition_pending_samples","queue_refused_blocks","queue_high_water_blocks",
    "reported_wall_completion_rate_pairs_s","offset")

def csv_text(report):
    stream=io.StringIO(newline="");writer=csv.DictWriter(stream,fieldnames=CSV_FIELDS);writer.writeheader()
    for row in report["observations"]:
        value={"application_index":row["application_index"],"category":row["category"],"status":row["reported_status"],"kernel":row.get("kernel"),"offset":row["offset"],
            "sample_accounting_status":row.get("sample_accounting_status"),**row["identity"],**row["reported_counters"],**row.get("reported_timing",{})}
        for key,item in row.get("reported_processing_histogram",{}).items():value["processing_"+key]=item
        value["reported_wall_completion_rate_pairs_s"]=row.get("reported_wall_completion_rate_pairs_s")
        safe={key:value.get(key) for key in CSV_FIELDS}
        for key,item in safe.items():
            if isinstance(item,str) and item[:1] in ("=","+","-","@"):safe[key]="'"+item
        writer.writerow(safe)
    return stream.getvalue()

def html_text(report):
    rows=[]
    for row in report["observations"]:
        identity=row["identity"];timing=row.get("reported_timing",{});service=row.get("reported_processing_histogram",{})
        latency=str(timing.get("p50_us","")) if timing else ("≤"+str(service["p50_upper_us"]) if "p50_upper_us" in service else "")
        cells=(row["application_index"],row["category"],row["reported_status"],identity.get("source_commit"),identity.get("profile"),identity.get("source_generator"),identity.get("power_backend"),identity.get("rate_workload_hz"),identity.get("generation"),row.get("kernel"),latency,row.get("sample_accounting_status"),row["reported_counters"].get("discarded_samples"),row["offset"])
        rows.append("<tr>"+"".join("<td>"+html.escape("unreported" if x is None else str(x))+"</td>" for x in cells)+"</tr>")
    summary={key:report[key] for key in ("status","source_log","physical_hardware_execution","console_counts","frame_faults","receipt_comparison","delivery_comparison")}
    replay_rows=[]
    for replay in report["receiver_replays"]:
        link='<a href="'+html.escape(replay["recording_filename"],quote=True)+'">'+html.escape(replay["recording_filename"])+"</a>"
        replay_rows.append("<tr><td>"+str(replay["replay_index"])+"</td><td>"+html.escape(str(replay["capture_id"]))+"</td><td>"+html.escape(str(replay["profile"]))+"</td><td>"+html.escape(replay["envelope_status"])+"</td><td>"+str(replay["captured_crc_valid_bytes"])+"</td><td>"+link+"</td></tr>")
    return """<!doctype html><meta charset="utf-8"><title>Saved resident target telemetry</title>
<style>body{font:15px/1.5 system-ui;background:#0b1420;color:#dce8f5;max-width:1350px;margin:32px auto;padding:0 24px}h1,h2{font-weight:600}table{border-collapse:collapse;width:100%}th,td{padding:8px;border-bottom:1px solid #2b3b50;text-align:left;overflow-wrap:anywhere}th{color:#8fa8c2}pre{white-space:pre-wrap;background:#142137;padding:18px}.table{overflow:auto}.note{color:#ffca74}</style>
<h1>Saved resident target telemetry</h1><p class="note">Imported statements and counters from a saved binary log. This report does not authenticate physical execution or activate hardware.</p>
<p>The original log, byte offsets and SHA-256 identity are retained. CRC-valid binary records use the common decoder; binary payloads are excluded from console interpretation.</p>
<h2>Import and artifact identity</h2><pre>"""+html.escape(json.dumps(summary,indent=2))+"""</pre>
<h2>Numerical, service and refusal observations</h2><p>Service latency cells prefixed by≤are histogram upper bounds. Kernel timing rows retain their finite repetition quantiles. A reported PASS does not become a physical qualification through import.</p>
<p>Discarded samples count blocks that the graph did not fully complete. Earlier stages may have produced partial outputs before a later failure. Arithmetic consistency does not erase faults, refusions or partial processing; the failed block is not assumed untouched or safe to retry.</p>
<div class="table"><table><thead><tr><th>Application</th><th>Category</th><th>Reported status</th><th>Source commit</th><th>Profile</th><th>Generator</th><th>Power encoding</th><th>Rate workload</th><th>Generation</th><th>Kernel</th><th>p50 µs</th><th>Sample accounting</th><th>Discarded</th><th>Byte offset</th></tr></thead><tbody>"""+"".join(rows)+"""</tbody></table></div>
<h2>Saved receiver replay sessions</h2><p>Load an extracted SRI file in the workbench's saved-record mode. These are retained receiver replay claims, separate from generated target service observations. Original-log.bin remains the complete primary artifact.</p>
<div class="table"><table><tr><th>Replay</th><th>Reported capture ID</th><th>Profile</th><th>Envelope</th><th>CRC-valid bytes</th><th>Recording</th></tr>"""+"".join(replay_rows)+"""</table></div>
<pre>"""+html.escape(json.dumps(report["receiver_replay_errors"],indent=2))+"""</pre>
<h2>Malformed or incomplete console telemetry</h2><pre>"""+html.escape(json.dumps(report["console_errors"],indent=2))+"""</pre>
<h2>Interpretation boundaries</h2><ul>"""+"".join("<li>"+html.escape(text)+"</li>" for text in report["limitations"])+"</ul>"

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log",type=Path);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--receipt",type=Path);parser.add_argument("--image",type=Path)
    parser.add_argument("--image-key",default="s3_resident_instrument.bin")
    args=parser.parse_args(argv)
    if not 0<args.log.stat().st_size<=MAX_FILE_BYTES:parser.error("saved log must contain1byte..32MiB")
    if args.output.exists():parser.error("output directory already exists; preserve earlier evidence")
    receipt_bytes=None;receipt=None;image_bytes=None
    if args.receipt:
        if args.receipt.stat().st_size>MAX_RECEIPT_BYTES:parser.error("receipt exceeds2MiB")
        receipt_bytes=args.receipt.read_bytes();receipt=strict_json(receipt_bytes)
    if args.image:
        if args.image.stat().st_size>MAX_FILE_BYTES:parser.error("supplied image exceeds32MiB")
        image_bytes=args.image.read_bytes()
    data=args.log.read_bytes()
    report,framed=build_report(data,filename=args.log.name,receipt=receipt,
        image_sha256=digest(image_bytes) if image_bytes is not None else None,image_key=args.image_key)
    args.output.mkdir(parents=True)
    (args.output/"original-log.bin").write_bytes(data)
    (args.output/"crc-valid-records.sri").write_bytes(framed)
    for replay in report["receiver_replays"]:
        (args.output/replay["recording_filename"]).write_bytes(b"".join(data[first:last] for first,last in replay["source_ranges"]))
    if receipt_bytes is not None:(args.output/"supplied-build-receipt.json").write_bytes(receipt_bytes)
    if image_bytes is not None:(args.output/"supplied-image.bin").write_bytes(image_bytes)
    (args.output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (args.output/"observations.csv").write_text(csv_text(report),encoding="utf-8",newline="")
    (args.output/"report.html").write_text(html_text(report),encoding="utf-8")
    manifest={path.name:{"bytes":path.stat().st_size,"sha256":digest(path.read_bytes())} for path in sorted(args.output.iterdir()) if path.is_file()}
    (args.output/"files.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":report["status"],"sha256":report["source_log"]["sha256"],"observations":len(report["observations"]),
        "console_errors":len(report["console_errors"]),"frame_faults":report["frame_faults"],"receipt":report["receipt_comparison"]["status"],"hardware_opened":False}))
if __name__=="__main__":main()
