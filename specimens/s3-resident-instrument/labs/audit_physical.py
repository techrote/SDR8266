#!/usr/bin/env python3
"""Independently re-decode the retained twenty-run S3 queue campaign.

Reads exact Git objects, raw IQS frames, device IQTEL2 and compressed host reads.
No device access. This is archived-data reanalysis, not new hardware evidence.
"""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import struct
import subprocess
import zlib

SOURCE="c3bc9bcd3965abac5e473c1eeee44645ece54b03"
PREFIX="evidence/physical/auxiliary/s3-txq-sweep-20261130/"

def read_git(repo,path):
    data=subprocess.check_output(["git","-C",str(repo),"show",SOURCE+":"+path])
    blob=subprocess.check_output(["git","-C",str(repo),"rev-parse",SOURCE+":"+path],text=True).strip()
    return data,dict(path=path,git_blob=blob,bytes=len(data),sha256=hashlib.sha256(data).hexdigest())

def iqstream(data):
    at=0;frames=[];samples=0;missing=0;gaps=0;previous_end=None;previous_seq=None
    for_count=collections.Counter()
    while at<len(data):
        if len(data)-at<28:raise ValueError("Truncated IQS frame")
        magic,seq,first,count,bits,flags,dec,gain,shift=struct.unpack_from("<4sIQHBBHBB",data,at)
        assert magic==b"IQS1" and bits==8 and 0<count<=512 and dec==128 and shift==7 and flags&~3==0
        n=28+2*count
        assert n<=len(data)-at and zlib.crc32(data[at:at+n-4])==struct.unpack_from("<I",data,at+n-4)[0]
        if previous_seq is not None:assert seq==(previous_seq+1)&0xffffffff
        if previous_end is not None:
            assert first>=previous_end
            if first!=previous_end:gaps+=1;missing+=first-previous_end
        frames.append(dict(first_index=first,count=count,sequence=seq,flags=flags,gain=gain))
        if flags&1:for_count["acquisition_gap_flag_frames"]+=1
        if flags&2:for_count["raw_drop_flag_frames"]+=1
        previous_end=first+count;previous_seq=seq;samples+=count;at+=n
    return frames,dict(frames=len(frames),samples=samples,sample_gap_events=gaps,missing_samples=missing,
        first_index=frames[0]["first_index"],end_index=previous_end,crc_errors=0,sequence_gap_events=0,
        acquisition_gap_flag_frames=for_count["acquisition_gap_flag_frames"],raw_drop_flag_frames=for_count["raw_drop_flag_frames"],
        gain_codes=sorted({f["gain"] for f in frames}))

def telemetry(data):
    assert data[:6]==b"IQTEL2" and data[6]==2 and data[7]==136
    record_bytes,flags=struct.unpack_from("<HH",data,8)
    count,payload_bytes,crc,capture_us,total_us,enqueued,dropped=struct.unpack_from("<7I",data,12)
    high=struct.unpack_from("<H",data,40)[0]
    pump_calls,accepted_calls,accepted_bytes,zero_writes,max_zero,fifo=struct.unpack_from("<6I",data,44)
    remaining=struct.unpack_from("<H",data,68)[0]
    assert record_bytes==12 and payload_bytes==count*12 and len(data)==136+payload_bytes
    assert zlib.crc32(data[136:])==crc and flags==1 and remaining==0
    records=[struct.unpack_from("<IIHBB",data,136+i*12) for i in range(count)]
    assert all(r[4]==0 and r[3] in (0,1) for r in records)
    assert all(a[0]<=b[0] and a[1]<b[1] for a,b in zip(records,records[1:]))
    assert sum(r[3] for r in records)==enqueued and count-enqueued==dropped
    assert max(r[2] for r in records)==high
    late=[r for r in records if 3000000<=r[0]<=4400000]
    mx=statistics.mean(r[0]/1e6 for r in late);my=statistics.mean(r[2] for r in late)
    slope=sum((r[0]/1e6-mx)*(r[2]-my)for r in late)/sum((r[0]/1e6-mx)**2 for r in late)
    return records,dict(record_count=count,frames_enqueued=enqueued,frames_dropped=dropped,
        high_water_bytes=high,capture_us=capture_us,total_us=total_us,crc_valid=True,flags=flags,
        driver_accepted_bytes=accepted_bytes,driver_accepted_calls=accepted_calls,pump_calls=pump_calls,
        zero_write_attempts=zero_writes,max_consecutive_zero_writes=max_zero,fifo_not_writable=fifo,
        queue_remaining_bytes=remaining,late_3_to_4p4s_ols_bytes_per_second=slope)

def host_reads(data,iqs_bytes):
    reads=json.loads(data)
    assert all(r["ordinal"]==i and r["end_ns"]>=r["start_ns"] and r["returned_bytes"]>=0 for i,r in enumerate(reads))
    assert all(a["end_ns"]<=b["start_ns"] for a,b in zip(reads,reads[1:]))
    first=next(r for r in reads if r["phase"]=="iqs-frame-prefix-or-terminal")
    final=[r for r in reads if r["phase"]=="iqs-frame-crc"][-1]
    span=final["end_ns"]-first["start_ns"]
    selected=[r for r in reads if first["ordinal"]<=r["ordinal"]<=final["ordinal"]]
    assert sum(r["returned_bytes"]for r in selected)==iqs_bytes
    return dict(reads=len(reads),iqs_read_span_ns=span,iqs_read_span_framed_bps=iqs_bytes*1e9/span,
        span_definition="first IQS prefix read start through final IQS CRC read end",
        phase_counts=dict(collections.Counter(r["phase"]for r in reads)))

def main():
    if not __debug__:raise RuntimeError("Qualification checks require Python without -O")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[3])
    ap.add_argument("--output",type=Path,required=True);ap.add_argument("--plot",action="store_true")
    a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    raw,summary_source=read_git(a.repo,PREFIX+"comparison-summary-gzip-verified.json")
    summary=json.loads(raw);runs=[];curves=[]
    for profile in summary["profiles"]:
        for original in profile["runs"]:
            directory=PREFIX+original["run_id"]+"/";art=original["artifacts"];sources={}
            iqdata,sources["iqs"]=read_git(a.repo,directory+art["iqs"]["file"])
            assert sources["iqs"]["sha256"].upper()==art["iqs"]["sha256"]
            frames,iq=iqstream(iqdata)
            teldata,sources["telemetry"]=read_git(a.repo,directory+art["telemetry"]["file"])
            assert sources["telemetry"]["sha256"].upper()==art["telemetry"]["sha256"]
            records,tel=telemetry(teldata)
            assert [f["first_index"]for f in frames]==[r[1]for r in records if r[3]]
            assert iq["frames"]==original["frames_received"] and iq["samples"]==original["samples_received"]
            assert iq["sample_gap_events"]==original["sample_index_gap_events"]
            assert tel["frames_dropped"]==original["drops"] and tel["high_water_bytes"]==original["queue_high_water_bytes"]
            compressed,sources["host_reads_gzip"]=read_git(a.repo,directory+art["host_read_trace"]["stored_as"])
            assert sources["host_reads_gzip"]["sha256"].upper()==art["host_read_trace"]["stored_sha256"]
            host=gzip.decompress(compressed)
            assert hashlib.sha256(host).hexdigest().upper()==art["host_read_trace"]["sha256"]
            trace=host_reads(host,len(iqdata))
            runs.append(dict(profile=profile["profile_id"],run=original["run_id"],iqs=iq,telemetry=tel,host=trace,
                originally_reported_host_framed_bps=original["host_framed_goodput_bytes_per_second"],sources=sources))
            curves.append((profile["profile_id"],original["run_id"],records))
        print(profile["profile_id"],"independent source/CRC/index/trace validation complete",flush=True)
    hybrid=[r for r in runs if r["profile"]=="hybrid_32k"]
    internal=[r for r in runs if r["profile"]=="internal_16k"]
    raw,refusal_source=read_git(a.repo,PREFIX+"pilot-txq32768-r5-run01/pre-rx-refusal.json")
    refusal=json.loads(raw)
    assert "free_wifi=16572"in refusal["firmware_reply"] and refusal["result"]=="FAIL"
    assert not refusal["capture_data_written"] and refusal["idle_verification"]["result"]=="PASS"
    result=dict(schema="sri-archived-acquisition-audit/1",evidence="ARCHIVED_PHYSICAL_REANALYSIS",
        source_commit=SOURCE,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        historical_board="one retained S3-B specimen; historical port is not a current device identity",
        summary_source=summary_source,runs=runs,
        counts=dict(internal_zero_drop=sum(r["telemetry"]["frames_dropped"]==0 for r in internal),
            hybrid_zero_drop=sum(r["telemetry"]["frames_dropped"]==0 for r in hybrid),
            hybrid_above_16KiB=sum(r["telemetry"]["high_water_bytes"]>16384 for r in hybrid),
            hybrid_above_16000_decimal=sum(r["telemetry"]["high_water_bytes"]>16000 for r in hybrid),
            total_iqs_frames=sum(r["iqs"]["frames"]for r in runs),
            total_iqs_samples=sum(r["iqs"]["samples"]for r in runs)),
        post_wifi_refusal=dict(source=refusal_source,free_bytes=16572,required_free_bytes=20480,
            capture_data_written=False,safe_idle_verified=True),
        interpretation=["Hybrid capacity improves finite burst tolerance; overlapping transport goodput does not establish greater sustained USB throughput.",
            "Seven of ten hybrid runs exceeded 16384 bytes; eight exceeded the different decimal threshold16000.",
            "Positive finite late-window queue slopes are not a calibrated long-run service law.",
            "No new RF acquisition, target execution, calibrated RF amplitude, waveform fidelity or population reliability is claimed."],
        host_metric_note="The independently recomputed read-span metric is explicitly defined and differs slightly from the retained broader capture-window metric; both are retained, not silently substituted.")
    (a.output/"physical-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig,axes=plt.subplots(1,2,figsize=(12,4),sharey=True)
        for axis,key,title in zip(axes,["internal_16k","hybrid_32k"],["16 KiB internal queue","32 KiB hybrid queue"]):
            for profile,run,records in curves:
                if profile==key:axis.plot([r[0]/1e6 for r in records],[r[2]/1024 for r in records],alpha=.65,lw=.8)
            axis.axhline(16,color="black",ls="--",lw=1,label="16 KiB capacity")
            axis.set(title=title,xlabel="Device enqueue time (s)",xlim=(0,4.6));axis.grid(alpha=.2)
        axes[0].set_ylabel("Queue bytes after offered frame (KiB)")
        axes[1].legend();fig.suptitle("Retained finite single-board campaign: independent CRC-checked IQTEL2 records")
        fig.tight_layout();fig.savefig(a.output/"physical-queue-curves.svg");plt.close(fig)
    print(json.dumps(result["counts"],sort_keys=True))
if __name__=="__main__":main()
