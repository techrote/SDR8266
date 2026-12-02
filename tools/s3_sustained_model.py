"""Offline deterministic accounting for synthetic blocks; not measured USB/RF."""
import argparse
import json
from collections import deque
from dataclasses import dataclass, asdict

RATE = 125_000
PAIRS = 512
PERIOD_US = 4096
RAW_FRAME = 1052
MODES = {"raw": 1052, "batch": 1052, "decim2": 540, "decim4": 284,
         "spectral128": 0, "spectral512": 0, "stats": 0, "trigger": 0, "hybrid": 0, "hybrid512": 0}

def export_bytes(mode, ordinal):
    if mode in ("raw", "batch", "decim2", "decim4"):
        return MODES[mode]
    if mode.startswith("spectral"):
        # One 8-bit log-power row per four input blocks; 28-byte hypothetical header.
        return (128 if mode == "spectral128" else 512) + 28 if ordinal % 4 == 0 else 0
    if mode in ("hybrid","hybrid512"):
        return ((156 if mode=="hybrid" else 540) if ordinal % 4 == 0 else 0) + (64 if ordinal % 16 == 0 else 0) + (542 if ordinal == 32 else 0)
    if mode == "stats":
        return 64 if ordinal % 16 == 0 else 0
    # One bounded 257-pair event in synthetic 256-block session.
    return 542 if ordinal == 32 else 0

@dataclass
class Result:
    mode: str
    offered: int = 0
    acquisition_drop: int = 0
    processed: int = 0
    processing_pending: int = 0
    processing_high: int = 0
    export_offered: int = 0
    export_rejected: int = 0
    export_drop_records: int = 0
    sent: int = 0
    pending: int = 0
    high: int = 0
    copy_payload_bytes: int = 0
    duration_us: int = 0
    allocation_refused: bool = False

    def check(self):
        assert self.offered == self.acquisition_drop + self.processed + self.processing_pending
        assert self.export_offered == self.export_rejected + self.sent + self.pending

def simulate(mode="raw", blocks=2442, service_bps=253_009, queue_bytes=32768,
             slots=2, process_us=200, stalls=(), delayed=(), allocation_ok=True, trace=None):
    if mode not in MODES or not 0 <= blocks <= 1_000_000 or min(service_bps, queue_bytes, process_us) < 0 or not 1 <= slots <= 8:
        raise ValueError("invalid model profile")
    if any(not 0 <= a < b for a,b in stalls) or any(not 0 <= i < blocks or d < 0 for i,d in delayed):
        raise ValueError("invalid impairment")
    r = Result(mode)
    if not allocation_ok:
        r.allocation_refused = True
        return r
    delay_map = dict(delayed)
    jobs = deque()
    last_due = 0
    service_credit = 0
    for i in range(blocks):
        now = i * PERIOD_US
        if i:
            # Service only the queue previously present; unused capacity cannot be banked.
            active_us = PERIOD_US
            # Merge intersections to avoid double-subtracting overlapping stalls.
            intervals = sorted((max(a, now-PERIOD_US),min(b, now)) for a,b in stalls if a < now and b > now-PERIOD_US)
            end = now-PERIOD_US
            for a,b in intervals:
                active_us -= max(0, b-max(a,end))
                end = max(end,b)
            service_credit += active_us * service_bps
            whole, service_credit = divmod(service_credit,1_000_000)
            sent = min(r.pending,whole)
            r.sent += sent
            r.pending -= sent
            if not r.pending:
                service_credit = 0
        while jobs and jobs[0][0] <= now:
            _, ordinal = jobs.popleft()
            r.processed += 1
            size = export_bytes(mode,ordinal)
            r.export_offered += size
            if size > queue_bytes-r.pending:
                r.export_rejected += size
                r.export_drop_records += 1
            else:
                r.pending += size
                r.high = max(r.high,r.pending)
        r.offered += 1
        if len(jobs) >= slots:
            r.acquisition_drop += 1
        else:
            due = max(now,last_due)+process_us+delay_map.get(i,0)
            jobs.append((due,i+1))
            last_due = due
            r.copy_payload_bytes += 2*PAIRS
        r.processing_high = max(r.processing_high,len(jobs))
        if trace is not None and (i % max(1, blocks//512)==0 or i==blocks-1):
            trace.append({"time_us":now,"processing_blocks":len(jobs),"export_bytes":r.pending,"dropped_blocks":r.acquisition_drop,"rejected_bytes":r.export_rejected})
    r.processing_pending = len(jobs)
    r.duration_us = blocks*PERIOD_US
    r.check()
    return r

def report():
    nominal = RATE * RAW_FRAME / PAIRS
    return {"classification":"MODEL_NOT_PHYSICAL", "nominal_raw_framed_Bps":nominal,
            "extra_16KiB_runway_s_at_retained_slope":16384/3493.84,
            "modes":[asdict(simulate(mode=m)) for m in MODES],
            "stall_scenarios":[asdict(simulate(blocks=1000,stalls=((1_000_000,1_300_000),),slots=s)) for s in (2,8)],
            "processing_scenarios":[asdict(simulate(blocks=1000,process_us=5000,slots=s,delayed=((10,20000),))) for s in (2,8)]}

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output")
    args=parser.parse_args()
    result=json.dumps(report(),indent=2)
    if args.output:
        with open(args.output,"x",encoding="utf-8") as f:f.write(result+"\n")
    else: print(result)
