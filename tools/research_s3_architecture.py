#!/usr/bin/env python3
"""Hardware-free re-analysis of retained S3 IQS/IQTEL, queue and copy evidence."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import struct
import subprocess
import sys
import zlib

SOURCE_COMMIT = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
IQS_HEADER = struct.Struct("<4sIQHBBHBB")
NOMINAL_FRAMED_RATE = 125000 * (2 + 28 / 512)
PINNED_ROOT = None
PINNED_TREE = None
SOURCE_INPUTS = {}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest().upper()


def distribution(values):
    values = list(values)
    require(values, "empty distribution")
    return {"min": min(values), "median": statistics.median(values), "max": max(values)}


def pin_source_tree(root):
    """Require the actual immutable input tree, including imported parser source."""
    global PINNED_ROOT, PINNED_TREE, SOURCE_INPUTS
    result = subprocess.run(["git","ls-tree","-r","-z",SOURCE_COMMIT],cwd=root,
                            check=True,capture_output=True)
    tree = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        metadata,path = record.split(b"\t",1)
        mode,kind,digest = metadata.decode("ascii").split()
        if kind == "blob":
            tree[path.decode("utf-8")] = digest
    require(tree, "pinned source tree unavailable; fetch repository history")
    PINNED_ROOT, PINNED_TREE, SOURCE_INPUTS = root.resolve(), tree, {}


def read_input(path):
    raw = path.read_bytes()
    if PINNED_TREE is not None:
        relative = path.resolve().relative_to(PINNED_ROOT).as_posix()
        expected = PINNED_TREE.get(relative)
        actual = hashlib.sha1(b"blob "+str(len(raw)).encode("ascii")+b"\0"+raw).hexdigest()
        require(expected is not None and actual == expected,
                f"input differs from pinned {SOURCE_COMMIT}: {relative}")
        SOURCE_INPUTS[relative] = actual
    return raw


def load_json(path):
    return json.loads(read_input(path).decode("utf-8-sig"))


def module_from_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    exec(compile(read_input(path),str(path),'exec'),mod.__dict__)
    return mod


def parse_iqs(raw):
    """Independent frame CRC, sequence and sample-index accounting."""
    frames, offset, seq_gaps, index_gaps = [], 0, 0, 0
    while offset < len(raw):
        require(len(raw) - offset >= IQS_HEADER.size + 4, "truncated IQS header")
        magic, sequence, index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack_from(raw, offset)
        require(magic == b"IQS1" and 0 < count <= 512 and bits in (4, 8, 16),
                "invalid IQS identity/count/bits")
        end = offset + IQS_HEADER.size + count * bits // 4
        require(end + 4 <= len(raw), "truncated IQS payload")
        require(zlib.crc32(raw[offset:end]) & 0xFFFFFFFF == struct.unpack_from("<I", raw, end)[0],
                "IQS CRC mismatch")
        if frames:
            seq_gaps += sequence != frames[-1]["sequence"] + 1
            index_gaps += index != frames[-1]["sample_index"] + frames[-1]["samples"]
        frames.append(dict(sequence=sequence, sample_index=index, samples=count, bits=bits,
                           flags=flags, decimation=decimation, gain=gain, shift=shift,
                           framed_bytes=end + 4 - offset))
        offset = end + 4
    require(frames, "empty IQS capture")
    return dict(frames=frames, frame_count=len(frames),
                sample_count=sum(f["samples"] for f in frames),
                sequence_gap_events=seq_gaps, sample_index_gap_events=index_gaps,
                last_sample_index_exclusive=frames[-1]["sample_index"] + frames[-1]["samples"],
                nonzero_flag_frames=sum(f["flags"] != 0 for f in frames))


def queue_accounting(header, events, end_index, capacity):
    """Byte conservation between device event boundaries; no USB timing inference.

    Input events use timestamp_us, sample_index, queue_after, enqueued.
    Rejected complete frames remain in the source-event timeline. Last frame
    length is source-bound to independently parsed IQS, not a nominal duration.
    The fixed fit uses timestamps >= 1 s; slope is descriptive, not independent-
    frame inference, and no confidence interval or p value is manufactured.
    """
    require(events and events[-1]["enqueued"], "final rejection needs separate frame-length evidence")
    sizes = []
    for i, e in enumerate(events):
        stop = events[i+1]["sample_index"] if i+1 < len(events) else end_index
        count = stop-e["sample_index"]
        require(0 < count <= 512, "invalid offered sample extent")
        sizes.append(28+2*count)
    previous = drained = admitted = 0
    removals, drops = [], []
    for i, (e, size) in enumerate(zip(events, sizes)):
        addition = size if e["enqueued"] else 0
        removal = previous+addition-e["queue_after"]
        require(removal >= 0, "negative reconstructed service")
        admitted += addition
        drained += removal
        removals.append(removal)
        previous = e["queue_after"]
        if not e["enqueued"]:
            free = capacity-previous
            drops.append(dict(event=i, timestamp_us=e["timestamp_us"], frame_bytes=size,
                              queued_bytes=previous, free_bytes=free, atomic_shortfall_bytes=size-free))
    require(admitted == header["accepted_bytes"]+header["queue_remaining_bytes"],
            "admission/drain byte mismatch")
    fit = [e for e in events if e["timestamp_us"] >= 1000000]
    require(len(fit) >= 2, "capture too short for fixed slope fit")
    x, y = [e["timestamp_us"]/1e6 for e in fit], [e["queue_after"] for e in fit]
    mx, my = statistics.mean(x), statistics.mean(y)
    denominator = sum((v-mx)**2 for v in x)
    require(denominator > 0, "zero event-time span")
    slope = sum((t-mx)*(q-my) for t,q in zip(x,y))/denominator
    span = events[-1]["timestamp_us"]/1e6
    return dict(offered_frame_bytes=sum(sizes), enqueued_frame_bytes=admitted,
                removed_before_last_event_bytes=drained, queue_after_last_event_bytes=previous,
                offered_bytes_per_device_capture_second=sum(sizes)/(header["capture_elapsed_us"]/1e6),
                removed_bytes_per_device_second_to_last_event=drained/span, last_event_s=span,
                occupancy_slope_after_first_second_bytes_per_second=slope,
                drop_admission=drops,
                all_drops_explained_by_atomic_capacity=all(d["atomic_shortfall_bytes"]>0 for d in drops),
                effective_frame_capacity=capacity//1052,
                capacity_in_nominal_source_ms=capacity/NOMINAL_FRAMED_RATE*1000,
                headroom_at_peak_in_nominal_source_ms=(capacity-header["queue_high_water_bytes"])/NOMINAL_FRAMED_RATE*1000,
                largest_between_event_removal_bytes=max(removals), max_offered_frame_bytes=max(sizes))


def run_specs():
    runs = [dict(group="early_iqtel2", directory=f"s3-psram-probe-20261130/quad-iqtel2-run{i}",
                 capacity=16384) for i in range(1,4)]
    internal = ["pilot-txq16384-r5-run01","pilot-txq16384-r5-replicate01",
                "pilot-txq16384-r5-replicate02"]+[f"trial-txq16384-r5-{i:02d}" for i in range(4,11)]
    hybrid = ["pilot-txq32768-hybrid-r6-run01","pilot-txq32768-hybrid-r6-replicate02",
              "pilot-txq32768-hybrid-r6-replicate03"]+[f"trial-txq32768-hybrid-r6-{i:02d}" for i in range(4,11)]
    for group, names, capacity in (("internal_16k",internal,16384),("hybrid_32k",hybrid,32768)):
        runs.extend(dict(group=group,directory="s3-txq-sweep-20261130/"+name,capacity=capacity) for name in names)
    for i in range(1,9):
        profile = "r6" if i in (1,4,5,8) else "r8"
        suffix = "off" if profile=="r6" else "on"
        runs.append(dict(group="timing_"+profile,
            directory=f"s3-txq-timing-r8-20261130/{i:02d}-hybrid-{profile}-timing-{suffix}",capacity=32768))
    return runs


def checked_bytes(directory, entry, path_key="artifact", bytes_key="artifact_bytes", sha_key="artifact_sha256"):
    path = directory/entry[path_key]
    if path.is_file():
        raw = read_input(path)
    else:
        path = path.with_name(path.name+".gz")
        require(path.is_file(), f"missing artifact: {path}")
        raw = gzip.decompress(read_input(path))
    require(len(raw)==entry[bytes_key] and sha256(raw)==entry[sha_key].upper(), f"identity mismatch: {path}")
    if entry.get("compression")=="gzip":
        decoded=gzip.decompress(raw)
        require(len(decoded)==entry["uncompressed_bytes"] and sha256(decoded)==entry["uncompressed_sha256"].upper(),
                "lossless gzip identity mismatch")
    return raw


def analyze_stream(root, spec, telemetry_module):
    directory=root/"evidence/physical/auxiliary"/spec["directory"]
    receipt_path=directory/"com27-iqs-telemetry-experiment.json"
    receipt=load_json(receipt_path)
    stream=receipt["iqs_stream"]
    require((stream["component_bits"],stream["output_rate_hz"],stream["decimation"])==(8,125000,128),
            "profile differs from fixed queue analysis")
    iqraw=checked_bytes(directory,stream)
    telraw=checked_bytes(directory,stream["transport_telemetry"])
    checked_bytes(directory,stream["telemetry_host_read_trace"])
    iq=parse_iqs(iqraw)
    tel=telemetry_module.parse_block(telraw,queue_capacity_bytes=spec["capacity"])
    require(tel.complete,"incomplete/overflowed telemetry")
    require((iq["frame_count"],iq["sample_count"],iq["sample_index_gap_events"],iq["sequence_gap_events"])==
            (stream["frames_received"],stream["samples_received"],stream["sample_index_gap_events"],stream["sequence_gap_events"]),
            "IQS summary not reproduced")
    events=[dict(timestamp_us=e["enqueue_us_from_start"],sample_index=e["sample_index"],
                 queue_after=e["queue_bytes_after"],enqueued=e["enqueued"]) for e in tel.events]
    accepted=[e for e in events if e["enqueued"]]
    require(len(accepted)==len(iq["frames"]) and
            all(e["sample_index"]==f["sample_index"] for e,f in zip(accepted,iq["frames"])),
            "IQS/telemetry correspondence failed")
    require(tel.header["frames_dropped"]==stream["device_report"]["drops"],"drop counter mismatch")
    return {**spec,"receipt_sha256":sha256(receipt_path.read_bytes()),"iqs_sha256":sha256(iqraw),
            "iqtel_sha256":sha256(telraw),"raw_replay":"PASS","header":tel.header,
            "queue":queue_accounting(tel.header,events,iq["last_sample_index_exclusive"],spec["capacity"]),
            "iqs":{k:v for k,v in iq.items() if k!="frames"},
            "host_framed_goodput_bytes_per_second":len(iqraw)/stream["host_stream_wall_seconds"]}


def analyze_spool(root,name):
    directory=root/"evidence/physical/auxiliary/s3-spool-20261130"/name
    receipt=load_json(directory/"receipt.json")
    raw=checked_bytes(directory,receipt["spool_file"],"name","bytes","sha256")
    iqraw=checked_bytes(directory,receipt["iqs_file"],"name","bytes","sha256")
    require(len(raw)>=140,"short spool envelope")
    h=struct.unpack_from("<4sHH16sIIQIIIQIIIHBBBBHII",raw)
    f=struct.unpack_from("<4sHH16sIIQIII",raw,len(raw)-52)
    require(h[:3]==(b"SPH1",1,88) and f[:3]==(b"SPF1",1,52),"spool identity")
    require(zlib.crc32(raw[:84])&0xFFFFFFFF==h[-1] and
            zlib.crc32(raw[-52:-4])&0xFFFFFFFF==f[-1],"spool header/footer CRC")
    require(raw[88:-52]==iqraw and len(iqraw)==h[7]==f[7],"spool stream identity")
    require(zlib.crc32(iqraw)&0xFFFFFFFF==h[-2]==f[-2],"spool stream CRC")
    require(h[3]==f[3] and h[4]==63 and h[-3]==7 and f[4]==1 and h[8]==h[9]==0,"spool status/guards")
    iq=parse_iqs(iqraw)
    require(iq["frame_count"]==h[5]==f[5] and iq["sample_count"]==h[6]==f[6],"spool counts")
    require(iq["sequence_gap_events"]==iq["sample_index_gap_events"]==0,"spool gaps")
    return dict(directory=str(directory.relative_to(root)),raw_replay="PASS",
                spool_sha256=sha256(raw),iqs_sha256=sha256(iqraw),
                frame_count=iq["frame_count"],sample_count=iq["sample_count"],
                device_duration_us=h[10],export_host_seconds=receipt["export_host_elapsed_s"],
                framed_bytes=len(iqraw),nominal_clock_measured=False)


def analyze_memory(root):
    auxiliary=root/"evidence/physical/auxiliary"
    records=[]
    for n in (1,2):
        path=auxiliary/f"s3-psram-probe-20261130/com27-memory-performance-{n}.json"
        d=load_json(path)
        hz=d["records"][0]["cpu_mhz"]*1e6
        for r in d["records"]:
            if r["type"]=="record_write":
                records.append(dict(session=n,memory=r["memory"],cache=r["cache"],
                                    cycles_per_record=r["median_cycles"]/r["records"]))
            elif r["type"]=="stream_write":
                records.append(dict(session=n,memory=r["memory"],
                                    sequential_mib_per_s=r["bytes"]/1024**2*hz/r["median_cycles"]))
    d=load_json(auxiliary/"s3-psram-copybench-20261130-cpu-batch/copy-benchmark.json")
    copy={}
    for kind in ("cpu_frame","dma_batch8"):
        trials=[t for t in d["trials"] if t["path"]==kind]
        require(len(trials)==12 and all(t["data_errors"]==0 and t["guards_ok"] and
                t["expected_crc32"]==t["actual_crc32"]=="76505282" for t in trials),"invalid copy trials")
        copy[kind]=dict(trials=len(trials),total_dma_operations=sum(t["dma_operations"] for t in trials),elapsed_us=distribution(t["elapsed_us"] for t in trials),
                       recomputed_bytes_per_second=distribution(t["bytes"]*1e6/t["elapsed_us"] for t in trials))
    copy["median_elapsed_speed_ratio"]=copy["cpu_frame"]["elapsed_us"]["median"]/copy["dma_batch8"]["elapsed_us"]["median"]
    copy["model_thirteenth_batched_spool_cumulative_dma_operations"]=13*137
    copy["operation_exposure_limit"]="The 12 passing batched spools total 1644 aggregate DMA operations, below the 1742-1756 callback range at retained isolated per-frame failures. Current source retains one batch handle across all trials; exact historical 0.2 source text is absent, so historical per-handle exposure additionally relies on the recorded design. Different burst/alignment modes prevent predicting an extended-run outcome."
    diagnostics=[]
    for tail in ("frame-repeat-v0.3","frame-permute-v0.4","frame-permute-v0.5","frame-reinstall-v0.6","frame-backlog2-v0.7"):
        path=auxiliary/f"s3-psram-copybench-20261130-{tail}/copy-benchmark.json"
        d=load_json(path)
        diagnostics.append(dict(path=str(path.relative_to(root)),sha256=sha256(path.read_bytes()),
                                result=d["result"],completed_spools=len(d["trials"]),
                                errors=[e for e in d["errors"] if isinstance(e,dict)]))
    return dict(claim_class="DERIVED_FROM_RETAINED_DEVICE_RECORDS",memory=records,copy=copy,
                dma_negative_results=diagnostics,
                limits="Original individual 31 memory-loop timings are not retained; reported medians cannot be independently reconstructed. Copy arithmetic is reproduced from 24 retained trial records. No memory operation was repeated.")



def analyze_fir(root):
    """Recompute S3 seven-trial medians; ESP8266 receipt retains medians only."""
    d=load_json(root/"evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json")
    reference=load_json(root/"evidence/physical/compute/board-a-fir-0.1.3.json")["measurement"]
    rows=[]
    for device in d["devices"]:
        b=device["dspbench"]
        require((b["repetitions"],b["samples"],b["taps"])==
                (reference["repetitions"],reference["samples"],reference["taps"]),"unmatched FIR workload")
        f,q=statistics.median(b["float_cycles"]),statistics.median(b["q15_cycles"])
        require(f==b["float_cycles_median"] and q==b["q15_cycles_median"],"FIR median mismatch")
        require(b["float_output_crc32"]==d["host_oracle"]["float_output_crc32"] and
                b["q15_output_crc32"]==d["host_oracle"]["q15_output_crc32"],"FIR output CRC mismatch")
        ratio=b["cpu_hz"]/(reference["cpu_mhz"]*1e6)
        rows.append(dict(port=device["port"],float_median_cycles=f,q15_median_cycles=q,
                         float_to_q15_cycle_ratio=f/q,
                         esp8266_to_s3_float_elapsed_ratio=reference["float_cycles_median"]/f*ratio,
                         esp8266_to_s3_q15_elapsed_ratio=reference["q15_cycles_median"]/q*ratio))
    return dict(rows=rows,limitations="S3 medians reconstructed from seven retained cycle intervals. ESP8266 median accepted from device summary, since individual intervals are absent in this receipt. Configured CPU clock normalization, not end-to-end modem or calibrated-clock benchmark.")


def analyze(root):
    pin_source_tree(root)
    telemetry=module_from_path("renaissance_s3_telemetry",root/"specimens/s3-rabbit-hole/tools/iqs_telemetry.py")
    runs=[analyze_stream(root,s,telemetry) for s in run_specs()]
    groups={}
    for name in sorted({r["group"] for r in runs}):
        a=[r for r in runs if r["group"]==name]
        groups[name]=dict(runs=len(a),frames=sum(r["iqs"]["frame_count"] for r in a),
            complex_pairs=sum(r["iqs"]["sample_count"] for r in a),
            dropped_frames=sum(r["header"]["frames_dropped"] for r in a),
            zero_drop_runs=sum(r["header"]["frames_dropped"]==0 for r in a),
            spill_above_16k_runs=sum(r["header"]["queue_high_water_bytes"]>16384 for r in a),
            queue_high_water_bytes=distribution(r["header"]["queue_high_water_bytes"] for r in a),
            occupancy_slope_after_first_second_bytes_per_second=distribution(r["queue"]["occupancy_slope_after_first_second_bytes_per_second"] for r in a),
            removed_bytes_per_device_second_to_last_event=distribution(r["queue"]["removed_bytes_per_device_second_to_last_event"] for r in a),
            host_framed_goodput_bytes_per_second=distribution(r["host_framed_goodput_bytes_per_second"] for r in a))
        slope=groups[name]["occupancy_slope_after_first_second_bytes_per_second"]["median"]
        groups[name]["queue_slope_censored_by_frame_loss"]=groups[name]["dropped_frames"]>0
        if slope>100 and groups[name]["dropped_frames"]==0:
            groups[name]["model_extra_16k_runway_if_median_slope_persists_s"]=16384/slope
    return dict(schema="sdr-renaissance-s3-architecture/1",source_commit=SOURCE_COMMIT,
        claim_class="DERIVED",method="IQS/IQTEL CRC/hash replay and event-boundary byte conservation",
        groups=groups,runs=runs,
        spool=[analyze_spool(root,n) for n in ("first-S3-B","comparison-02-spool","comparison-03-spool","comparison-06-spool")],
        memory=analyze_memory(root),fir=analyze_fir(root),
        source_provenance=dict(pinned_git_tree=SOURCE_COMMIT,verified_inputs=dict(sorted(SOURCE_INPUTS.items()))),
        queue_model=dict(nominal_output_pairs_per_s=125000,full_frame_pairs=512,frame_overhead_bytes=28,
                         nominal_framed_rate_bytes_per_s=NOMINAL_FRAMED_RATE,
                         internal_16k_capacity_ms=16384/NOMINAL_FRAMED_RATE*1000,
                         hybrid_32k_capacity_ms=32768/NOMINAL_FRAMED_RATE*1000),
        limits=["No new physical execution or calibrated RF claim.",
                "Queue removal is between event boundaries, not USB packet timings.",
                "Device event clocks and configured sample rates are uncalibrated.",
                "Finite-trace slope/runway extrapolation does not establish indefinite drift.",
                "Early IQTEL2 baseline and later spool-capable profiles differ in firmware and time.",
                "Missing DMA application completion does not identify raw hardware completion/error state."])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo-root",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    content=json.dumps(analyze(args.repo_root),indent=2,sort_keys=True,allow_nan=False)+"\n"
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open("x",encoding="utf-8") as output:
            output.write(content)
    else:
        print(content,end="")


if __name__=="__main__":
    main()
