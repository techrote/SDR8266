"""Strict, bounded decoder for SRI2 records. Never opens hardware or network."""
from __future__ import annotations
import base64
from collections import Counter, deque
import hashlib
import json
import math
import struct
import zlib

HEADER = struct.Struct("<4sBBHHHIIIIIQQIIII")
MAX_PAYLOAD = 4096
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_EVENT_PAIRS = 262144
MAX_EVENT_BYTES = 8 * 1024 * 1024
KINDS = {1:"raw",2:"spectrum",3:"channel",4:"event",5:"stats",6:"event_meta",7:"config",8:"gap"}
ENCODINGS = {1:"iq8",2:"db_u8",3:"cf32_le",4:"json_utf8",5:"event_iq8",6:"channel_f32",7:"channel_iq16",8:"channel_f32_valid"}
SOURCES = {4:"GENERATED_RECORD",8:"REPLAY_RECORD",16:"PHYSICAL_RECORD_FLAG"}
LANES = {1:"raw",2:"summary",3:"raw",4:"event",5:"summary",6:"event",7:"summary",8:"summary"}

def _pairs(data):
    return [list(p) for p in struct.iter_unpack("bb", data)]

def _safe_json(value):
    if isinstance(value, dict):
        return {str(k): _safe_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe_json(v) for v in value]
    if isinstance(value, int) and abs(value) > 9007199254740991:
        return str(value)
    if isinstance(value,float) and not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value

def json_safe(value):
    """Preserve integers beyond browser precision as decimal strings."""
    return _safe_json(value)

def _unique_object(pairs):
    value={}
    for key,item in pairs:
        if key in value:raise ValueError("duplicate JSON object key: "+key)
        value[key]=item
    return value

def _json_payload(payload):
    result=json.loads(payload.decode("utf-8"),object_pairs_hook=_unique_object,parse_constant=lambda s: (_ for _ in ()).throw(ValueError("non-finite JSON")))
    if not isinstance(result,(dict,list)):
        raise ValueError("JSON record must be an object or array")
    return _safe_json(result)

def _normalise_statistics(value):
    if not isinstance(value,dict):return value
    feature=value.get("spectral_features")
    if not isinstance(feature,dict) or "track_columns" not in feature:return value
    columns=feature["track_columns"];tracks=feature.get("tracks")
    names={"bin","consecutive","age","power","first_index","last_index","active"}
    if not isinstance(columns,list) or len(columns)!=7 or any(not isinstance(key,str) for key in columns) or set(columns)!=names or not isinstance(tracks,list) or len(tracks)>8:
        raise ValueError("spectral track column schema")
    decoded=[]
    for row in tracks:
        if not isinstance(row,list) or len(row)!=len(columns):raise ValueError("spectral track row length")
        decoded.append(dict(zip(columns,row)))
    feature["tracks"]=decoded
    feature["presentation_tracks"]="Named fields decoded from compact track_columns rows; original bytes remain in the SRI record."
    return value

def decode(data:bytes, *, max_rows=256, max_samples=8192, include_ranges=False):
    if not isinstance(data,(bytes,bytearray)) or len(data)>MAX_FILE_BYTES:
        raise ValueError("SRI file exceeds 32 MiB bound")
    if not 1<=max_rows<=2048 or not 1<=max_samples<=262144:
        raise ValueError("presentation bounds")
    counters=Counter(); spectra=deque(maxlen=max_rows); channels={}
    raw_preview=[]; raw_windows=[]; configs=[]; stats=deque(maxlen=256); gaps=[]; event_meta=[]
    events={}; source_labels=set(); lane_next={}; event_bytes=0
    raw_next={}; sequence_issues=[]; errors=[]; offset=0
    frame_ranges=[];binary_ranges=[]
    def retain_range(destination,first,last):
        if not include_ranges:return
        if destination and first<=destination[-1][1]:destination[-1][1]=max(last,destination[-1][1])
        else:
            if len(destination)>=65536:raise ValueError("Too many fragmented binary ranges")
            destination.append([first,last])
    def problem(message, position):
        if len(errors)<64: errors.append({"offset":position,"message":message})
    while offset<len(data):
        start=data.find(b"SRI2",offset)
        if start<0:
            counters["trailing_unframed_bytes"]+=len(data)-offset
            break
        counters["skipped_unframed_bytes"]+=start-offset
        if len(data)-start<HEADER.size:
            if len(data)-start>=10 and data[start+4]==1 and struct.unpack_from("<H",data,start+8)[0]==64:
                retain_range(binary_ranges,start,len(data))
            counters["truncated_headers"]+=1;problem("incomplete header",start);break
        fields=HEADER.unpack_from(data,start)
        magic,version,kind,flags,hbytes,encoding,pbytes,sequence,generation,epoch,config_id,first,timestamp,rate,stride,count,crc=fields
        if version!=1 or hbytes!=64 or pbytes>MAX_PAYLOAD:
            counters["invalid_headers"]+=1;problem("unsupported header/version/length",start);offset=start+4;continue
        end=start+64+pbytes
        retain_range(binary_ranges,start,min(end,len(data)))
        if end>len(data):
            counters["truncated_payloads"]+=1;problem("incomplete record payload",start);break
        payload=data[start+64:end]
        calculated=zlib.crc32(payload,zlib.crc32(data[start:start+60]))&0xffffffff
        if calculated!=crc:
            counters["crc_errors"]+=1;problem("CRC mismatch",start);offset=start+4;continue
        offset=end
        retain_range(frame_ranges,start,end)
        if kind not in KINDS or encoding not in ENCODINGS or not rate or not generation:
            counters["invalid_records"]+=1;problem("unknown kind/encoding or zero rate/generation",start);continue
        source=flags&28
        if source not in SOURCES:
            counters["invalid_records"]+=1;problem("exactly one source flag required",start);continue
        source_labels.add(SOURCES[source]);counters["valid_frames"]+=1;counters[KINDS[kind]+"_frames"]+=1
        counters["framed_bytes"]+=end-start;counters["payload_bytes"]+=pbytes
        lane=LANES[kind];key=(generation,lane)
        if key in lane_next:
            expected=lane_next[key];delta=(sequence-expected)&0xffffffff
            if delta:
                classification="missing_export_records" if delta<0x80000000 else "reordered_or_duplicate_export"
                counters[classification]+=delta if delta<0x80000000 else 1
                if len(sequence_issues)<64:sequence_issues.append({"lane":lane,"generation":generation,"expected":expected,"observed":sequence,"classification":classification})
                if delta>=0x80000000:
                    # Decode reordered records; original sample/event identity is independent.
                    pass
                else:lane_next[key]=(sequence+1)&0xffffffff
            else:lane_next[key]=(sequence+1)&0xffffffff
        else:lane_next[key]=(sequence+1)&0xffffffff
        common={"first_index":str(first),"timestamp_us":str(timestamp),"generation":generation,"epoch":epoch,
                "config_id":config_id,"sample_rate_hz":rate,"stride":stride,"sample_count":count,
                "flags":flags,"sequence":sequence,"source":SOURCES[source],"source_byte_offset":start}
        try:
            if encoding==4:
                if kind not in (5,6,7,8):raise ValueError("JSON encoding on incompatible kind")
                value=_json_payload(payload)
                if kind==5:value=_normalise_statistics(value)
                item={"record":common,"value":value}
                destination={5:stats,6:event_meta,7:configs,8:gaps}[kind]
                if kind==5:
                    if len(stats)==256:
                        counters["omitted_json_records"]+=1;counters["omitted_stats_records"]+=1
                    stats.append(item)
                elif len(destination)<256:destination.append(item)
                else:
                    counters["omitted_json_records"]+=1
                    counters["omitted_"+KINDS[kind]+"_records"]+=1
                continue
            if kind==1 and encoding==1:
                if pbytes!=2*count or not count or stride!=1 or first+count-1>0xffffffffffffffff:raise ValueError("raw length/index span")
                continuity=(generation,epoch,config_id)
                expected=raw_next.get(continuity)
                if expected is not None and first!=expected:
                    counters["raw_index_discontinuities"]+=1
                    if len(gaps)<256:gaps.append({"record":common,"value":{"kind":"raw_index","expected":str(expected),"observed":str(first)}})
                raw_next[continuity]=first+count*stride
                available=max(0,max_samples-len(raw_preview))
                shown=_pairs(payload[:2*available])
                raw_preview.extend(shown)
                if shown and len(raw_windows)<64:raw_windows.append({**common,"pairs":shown})
                counters["raw_pairs"]+=count
            elif kind==2 and encoding==2:
                if pbytes!=count or count<64 or count>2048 or count&(count-1):raise ValueError("spectrum length")
                if len(spectra)==max_rows:counters["omitted_spectral_rows"]+=1
                spectra.append({**common,"codes":list(payload)})
            elif kind==3 and encoding in (3,6,7,8):
                if not count or not stride:raise ValueError("channel count/stride must be positive")
                valid_mask=None
                if encoding==3:
                    channel_id=0;delay=0;center=0.0;output_rate=rate/stride;channel_flags=0;prefix=0;item_size=8
                else:
                    if pbytes<20:raise ValueError("channel prefix")
                    channel_id,delay,center,output_rate,channel_flags=struct.unpack_from("<IIffI",payload)
                    prefix=28 if encoding==8 else 20;item_size=16 if encoding in (6,8) else 4
                    if not math.isfinite(center) or not math.isfinite(output_rate) or output_rate<=0:raise ValueError("channel metadata")
                    if encoding==8:
                        if pbytes<28 or count>64:raise ValueError("channel FM validity prefix or count")
                        valid_mask=struct.unpack_from("<Q",payload,20)[0]
                        if valid_mask>>count or channel_flags&~1 or bool(channel_flags&1)==bool(valid_mask&1):
                            raise ValueError("channel FM validity mask/count/first-output flag disagree")
                if not count or not stride or pbytes!=prefix+item_size*count or first+(count-1)*stride>0xffffffffffffffff:raise ValueError("channel length/index span")
                fmt={3:"<ff",6:"<ffff",7:"<hh",8:"<ffff"}[encoding]
                parsed=[]
                for values in struct.iter_unpack(fmt,payload[prefix:]):
                    if encoding==7:values=(values[0]/32768,values[1]/32768)
                    if any(not math.isfinite(v) for v in values):raise ValueError("nonfinite channel sample")
                    parsed.append(list(values))
                ckey=(generation,epoch,config_id,channel_id)
                if ckey not in channels:
                    channels[ckey]={"channel_id":channel_id,"generation":generation,"epoch":epoch,"config_id":config_id,
                        "first_index":str(first),"stride":stride,"center_hz":center,"output_rate_hz":output_rate,
                        "group_delay_input_samples":delay,"flags":channel_flags,"encoding":ENCODINGS[encoding],
                        "pairs":0,"samples":[],"input_indices":[],"fm_valid":[],"break_before":[],
                        "fm_validity_semantics":"PER_OUTPUT_VALIDITY_MASK" if encoding==8 else "LEGACY_FIRST_OUTPUT_FLAG" if encoding==6 else "NO_FM_RECORDS",
                        "discontinuities":0,"next_input_index":None}
                channel=channels[ckey]
                if channel["stride"]!=stride or channel["center_hz"]!=center or channel["encoding"]!=ENCODINGS[encoding] or channel["output_rate_hz"]!=output_rate or channel["group_delay_input_samples"]!=delay:
                    raise ValueError("channel configuration changed without identity change")
                broken=channel["next_input_index"] is not None and channel["next_input_index"]!=first
                if broken:
                    channel["discontinuities"]+=1;counters["channel_index_discontinuities"]+=1
                for j,values in enumerate(parsed):
                    if len(channel["samples"])<max_samples:
                        channel["samples"].append(values);channel["input_indices"].append(str(first+j*stride))
                        channel["break_before"].append(broken and j==0)
                        channel["fm_valid"].append(bool(valid_mask&(1<<j)) if encoding==8 else encoding==6 and not (j==0 and channel_flags&1))
                channel["next_input_index"]=first+count*stride
                channel["pairs"]+=count;counters["channel_pairs"]+=count
            elif kind==4 and encoding==5:
                if pbytes<28 or pbytes!=28+2*count or not count or stride!=1:raise ValueError("event chunk length")
                event_id,trigger,total,part,event_flags=struct.unpack_from("<QQIII",payload)
                if not event_id or not total or part>total or count>total-part or first<part:raise ValueError("event bounds")
                origin=first-part
                if origin+total-1>0xffffffffffffffff or not origin<=trigger<origin+total:raise ValueError("event trigger outside retained span")
                ekey=(generation,epoch,config_id,event_id)
                if ekey not in events:
                    if total>MAX_EVENT_PAIRS or event_bytes+total*2>MAX_EVENT_BYTES or len(events)>=256:
                        counters["event_storage_refusals"]+=1;continue
                    event_bytes+=2*total
                    events[ekey]={"event_id":str(event_id),"first_index":str(origin),"trigger_index":str(trigger),
                        "generation":generation,"epoch":epoch,"config_id":config_id,"sample_rate_hz":rate,
                        "timestamp_us":str(timestamp),
                        "timestamp_semantics":"Timestamp of the input block containing the trigger, repeated across chunks; wire v1 does not identify that block's first index.",
                        "source":SOURCES[source],"flags":event_flags,"total_pairs":total,"received_pairs":0,
                        "corrupt":False,"data":bytearray(total*2),"covered":bytearray(total),"chunks":0}
                event=events[ekey]
                if event["total_pairs"]!=total or event["first_index"]!=str(origin) or event["trigger_index"]!=str(trigger) or event["flags"]!=event_flags or event["sample_rate_hz"]!=rate or event["source"]!=SOURCES[source] or event["timestamp_us"]!=str(timestamp):
                    event["corrupt"]=True;raise ValueError("event identity metadata mismatch")
                chunk=payload[28:];event["chunks"]+=1
                for j in range(count):
                    target=part+j
                    if event["covered"][target]:
                        if event["data"][2*target:2*target+2]!=chunk[2*j:2*j+2]:
                            event["corrupt"]=True;raise ValueError("conflicting overlap in event chunks")
                        counters["duplicate_event_pairs"]+=1
                    else:
                        event["data"][2*target:2*target+2]=chunk[2*j:2*j+2]
                        event["covered"][target]=1;event["received_pairs"]+=1
                counters["event_chunk_pairs"]+=count
            else:
                raise ValueError("kind and encoding do not match schema")
        except (ValueError,UnicodeDecodeError,struct.error,OverflowError,RecursionError) as exc:
            counters["invalid_payloads"]+=1;problem(str(exc),start)
    for channel in channels.values():channel.pop("next_input_index")
    presented_events=[]
    for event in events.values():
        raw=bytes(event.pop("data"));covered=event.pop("covered")
        event["complete"]=event["received_pairs"]==event["total_pairs"] and not event["corrupt"]
        event["retention_truncated"]=bool(event["flags"]&0x700)
        event["short_prehistory"]=bool(event["flags"]&0x800)
        event["retention_reasons"]=[label for mask,label in ((0x100,"acquisition gap"),(0x200,"end of input"),(0x400,"capture capacity"),(0x800,"short pre-trigger history")) if event["flags"]&mask]
        missing=[];begin=None
        for i,seen in enumerate(covered):
            if not seen and begin is None:begin=i
            if seen and begin is not None:
                if len(missing)<64:missing.append([begin,i])
                begin=None
        if begin is not None and len(missing)<64:missing.append([begin,len(covered)])
        event["missing_ranges"]=missing
        event["sha256"]=hashlib.sha256(raw).hexdigest() if event["complete"] else None
        # Missing pairs remain explicit. The UI must not export padded data as raw.
        event["iq8_b64"]=base64.b64encode(raw).decode("ascii") if event["complete"] else None
        event["preview"]=_pairs(raw[:min(len(raw),max_samples*2)]) if event["complete"] else []
        presented_events.append(event)
    presented_events.sort(key=lambda e:(e["generation"],e["epoch"],int(e["event_id"])))
    result={"schema":"sri-view-1","wire_schema":"SRI2/v1","file_sha256":hashlib.sha256(data).hexdigest(),
            "file_bytes":len(data),"source_labels":sorted(source_labels),
            "spectra":list(spectra),"channels":list(channels.values()),"events":presented_events,
            "raw_preview":raw_preview,"raw_windows":raw_windows,"configs":configs,"stats":list(stats),"gaps":gaps,"event_meta":event_meta,
            "diagnostics":dict(counters),"sequence_issues":sequence_issues,"errors":errors,
            "presentation":{"max_rows":max_rows,"max_samples":max_samples,
                "statistics":"Latest 256 accepted statistics in byte arrival order; original generation, epoch and configuration remain attached.",
                "configuration_gap_event_metadata":"First 256 per kind; omitted preview records are counted separately. The original framed file remains unchanged.",
                "event_storage":"Decoder preview storage refusals do not establish target capture loss; inspect native graph counters and retained original frames.",
                "note":"Preview limits never change retained record counts. Export sequence gaps are not acquisition gaps."}}
    if include_ranges:
        result["byte_ranges"]={"crc_valid_frames":frame_ranges,"binary_candidates":binary_ranges,
            "semantics":"Half-open source byte ranges; candidates also exclude CRC-failed or truncated plausible frame payloads from console interpretation."}
    return result

def main(argv=None):
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args(argv)
    if a.recording.stat().st_size>MAX_FILE_BYTES:raise ValueError("SRI file exceeds bound")
    result=decode(a.recording.read_bytes());text=json.dumps(result,indent=2,allow_nan=False)+"\n"
    if a.output:a.output.write_text(text,encoding="utf-8")
    else:print(text,end="")
if __name__=="__main__":main()
