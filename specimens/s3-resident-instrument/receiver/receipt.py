#!/usr/bin/env python3
"""Preserve exact compile receipts and prove resident hot functions are in IRAM.
This is a link/layout qualification, never a physical execution receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def run(*args):return subprocess.check_output(args,text=True)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("build",type=Path);ap.add_argument("firmware",type=Path)
    ap.add_argument("preparation",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("--cooperative",action="store_true");ap.add_argument("--poststop",action="store_true");a=ap.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    elf=a.build/"esp_sdr.elf"
    table=run("xtensa-esp32s3-elf-objdump","-t",str(elf))
    (a.output/"symbols.txt").write_text(table)
    expected=["sri_coop_offer","sri_coop_service","sri_coop_pending","sri_rx_offer",
              "sri_rx_pending","sri_rx_budget_cycles","sri_rx_service"]
    placements={}
    if a.cooperative:
        for symbol in expected:
            rows=[x for x in table.splitlines() if x.split() and x.split()[-1]==symbol]
            if len(rows)!=1 or ".iram" not in rows[0]:
                raise RuntimeError(f"Hot function outside IRAM or missing: {symbol}: {rows}")
            placements[symbol]=rows[0]
        asm=run("xtensa-esp32s3-elf-objdump","-d",str(elf))
        hot={}
        for symbol in expected:
            m=re.search(r"^[0-9a-f]+ <"+symbol+r">:\n(.*?)(?=^[0-9a-f]+ <|\Z)",asm,re.M|re.S)
            if not m:raise RuntimeError("Missing disassembly: "+symbol)
            hot[symbol]=m.group(0)
            for target in re.findall(r"\bcall\d*\s+[0-9a-f]+\s+<([^>]+)>",m.group(1)):
                rows=[x for x in table.splitlines() if x.split() and x.split()[-1]==target]
                if not rows or ".iram" not in rows[0]:
                    raise RuntimeError(f"Hot call escapes IRAM: {symbol} -> {target}")
        (a.output/"resident-hot-disassembly.txt").write_text("\n".join(hot.values()))
    else:
        for symbol in expected:
            if any(x.split() and x.split()[-1]==symbol for x in table.splitlines()):
                raise RuntimeError("Default-OFF candidate retained active hook: "+symbol)
    replay_present=any(x.split() and x.split()[-1]=="sri_rx_replay_run" for x in table.splitlines())
    if replay_present!=a.poststop:raise RuntimeError("Post-stop compile gate disagrees with linked image")
    prep=json.loads(a.preparation.read_text())
    if prep.get("mission_dirty") is not False:
        raise RuntimeError("Receiver receipt requires clean committed mission source")
    idf=Path(os.environ["IDF_PATH"])
    for root,key in ((idf,"esp_idf_commit"),(a.firmware,"esp_sdr_commit"),
                     (a.firmware/"components/esp-dsp","esp_dsp_commit")):
        if run("git","-C",str(root),"rev-parse","HEAD").strip()!=prep[key]:
            raise RuntimeError("Actual dependency differs from recorded pin: "+key)
    config=(a.build/"sdkconfig").read_text()
    for setting in ('CONFIG_IDF_TARGET="esp32s3"','CONFIG_SPIRAM=y',
                    'CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_SPIRAM_SPEED_40M=y'):
        if setting not in config:raise RuntimeError("Missing required SDK setting: "+setting)
    cache=(a.build/"CMakeCache.txt").read_text()
    for key,value in (("SRI_RX_COOPERATIVE",a.cooperative),("SRI_RX_POSTSTOP",a.poststop)):
        if not re.search(r"^"+key+r":[^=]+="+("ON" if value else "OFF")+r"$",cache,re.M):
            raise RuntimeError("Compile gate mismatch: "+key)
    for rel,h in prep["linker_guard_sha256"].items():
        if digest(a.firmware/rel)!=h:raise RuntimeError("Guard changed: "+rel)
    selected=["esp_sdr.elf","esp_sdr.map","esp_sdr.bin","sdkconfig","project_description.json",
              "CMakeCache.txt","compile_commands.json",
              "flasher_args.json","bootloader/bootloader.bin","partition_table/partition-table.bin",
              "toolchain/cflags"]
    if (a.build/"toolchain/cxxflags").is_file():selected.append("toolchain/cxxflags")
    hashes={}
    for rel in selected:
        p=a.build/rel
        if not p.is_file():raise RuntimeError("Missing target receipt file: "+str(p))
        dst=a.output/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst)
        hashes[rel]={"bytes":p.stat().st_size,"sha256":digest(p)}
    shutil.copyfile(a.preparation,a.output/"preparation.json")
    (a.output/"compiler-version.txt").write_text(run("xtensa-esp32s3-elf-gcc","--version"))
    for rel,expected_hash in prep["files_sha256"].items():
        source=a.firmware/rel
        if digest(source)!=expected_hash:raise RuntimeError("Prepared source changed: "+rel)
        target=a.output/"prepared-source"/rel
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    for label,root in (("ESP-SDR",a.firmware),("ESP-DSP",a.firmware/"components/esp-dsp"),("ESP-IDF",idf)):
        licenses=[p for p in root.glob("LICENSE*") if p.is_file()]
        if not licenses:raise RuntimeError("Missing upstream notice: "+label)
        for source in licenses:
            target=a.output/"notices"/label/source.name
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    for file in sorted(a.output.rglob("*")):
        if file.is_file() and file.name!="receipt.json":
            hashes[file.relative_to(a.output).as_posix()]={"bytes":file.stat().st_size,"sha256":digest(file)}
    record=dict(schema="sri-safe-rx-target-build/1",evidence="TARGET_COMPILE_AND_LAYOUT",
        physical_execution="NOT_RUN",disposition="DRAFT_HOLD",cooperative=a.cooperative,poststop=a.poststop,
        original_raw_export="preserved",hot_symbol_placement=placements,files=hashes,source=prep)
    (a.output/"receipt.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps({"build":"PASS","physical_execution":"NOT_RUN","cooperative":a.cooperative,
        "elf_sha256":hashes["esp_sdr.elf"]["sha256"]}))
if __name__=="__main__":main()
