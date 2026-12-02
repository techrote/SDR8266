"""Inspect saved synthetic S3LAB/S3ROW/S3DATA text on Windows; never opens a port."""
import argparse
import json
import math
from pathlib import Path
import struct

def parse(text):
    records={}
    for line in text.splitlines():
        for prefix in ("S3LAB","S3ROW","S3DATA"):
            if line.startswith(prefix+" "):
                if prefix in records:raise ValueError("duplicate record")
                records[prefix]=json.loads(line[len(prefix)+1:])
    lab=records["S3LAB"]
    if lab.get("status")!="PASS" or lab.get("source")!="synthetic":raise ValueError("specimen did not pass")
    if lab["offered_blocks"]!=lab["released_blocks"]+lab["dropped_blocks"]+lab["pending_blocks"]:raise ValueError("block conservation")
    if lab["dropped_blocks"] or lab["pending_blocks"]:raise ValueError("incomplete synthetic run")
    if "S3ROW" in records:
        row=records["S3ROW"]
        if len(row)!=lab["fft_n"] or len(row) not in (128,512) or any(not math.isfinite(x) or x<0 for x in row):raise ValueError("invalid spectrum")
        if max(range(len(row)),key=row.__getitem__)!=lab["peak_bin"]:raise ValueError("peak mismatch")
    elif lab["fft_n"]:raise ValueError("missing spectrum")
    if "S3DATA" in records:
        d=records["S3DATA"]
        raw=bytes.fromhex(d["iq8_hex"])
        if len(raw)!=2*d["pairs"] or not 0<d["pairs"]<=512 or d["stride"] not in (1,4) or d["first_input_index"]<0:raise ValueError("invalid preview")
        records["preview_pairs"]=[list(x) for x in struct.iter_unpack("bb",raw)]
    return records

def svg(row):
    db=[max(-100,10*math.log10(max(x,1e-10))) for x in row]
    lo,hi=-100,max(0,max(db))
    pts=" ".join(f"{20+760*i/(len(row)-1):.2f},{20+260*(hi-v)/(hi-lo):.2f}" for i,v in enumerate(db))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 320"><rect width="800" height="320" fill="#fff"/><polyline fill="none" stroke="#165d98" points="{pts}"/><text x="20" y="304" font-size="12">Synthetic FFT: unshifted bins; code-normalized dB, not calibrated RF power</text></svg>'

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("saved_log",type=Path)
    p.add_argument("--svg",type=Path)
    a=p.parse_args()
    r=parse(a.saved_log.read_text(encoding="utf-8"))
    if a.svg:
        with a.svg.open("x",encoding="utf-8") as f:f.write(svg(r["S3ROW"]))
    print(json.dumps(r,indent=2))
