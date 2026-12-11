"""Verify and package already-built S3 images; never open or operate hardware.

Inputs are extracted hosted target artifacts. Every declared payload is checked
against its source-bound receipt before a clean, reviewable archive is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SPEC=ROOT/"specimens/s3-resident-instrument"

def need(condition,message):
    if not condition:raise ValueError(message)

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def inside(root,name):
    need(not Path(name).is_absolute() and ".." not in Path(name).parts,"Nonrelative payload: "+name)
    original=root/name
    need(not original.is_symlink(),"Symbolic payload: "+name)
    path=original.resolve()
    need(root.resolve() in path.parents,"Receipt path escapes its image directory: "+name)
    need(path.is_file() and not path.is_symlink(),"Missing or symbolic payload: "+name)
    return path

def inspect(receipt_path,source,tree):
    root=receipt_path.parent
    receipt=json.loads(receipt_path.read_text(encoding="utf-8"))
    schema=receipt.get("schema")
    if schema=="sri-target-build/1":
        need(receipt["source_commit"]==source and receipt["source_tree"]==tree,"Ordinary source identity differs")
        need(receipt["idf_commit"]=="b774170ff46c393eeb5e495ea37936038d3f4f4f" and
             receipt["esp_dsp_commit"]=="a53a0756833c045311ea1d79a2badf495cdfde4c","Ordinary SDK/dependency differs")
        need(receipt["target_execution"]=="NOT_RUN" and receipt["ordinary_radio_initializers_absent"] is True,"Ordinary evidence scope")
        name=root.name;category="ordinary-radio-disabled";elf_name="s3_resident_instrument.elf";bin_name="s3_resident_instrument.bin"
        metadata={key:receipt[key] for key in ("profile","memory","backend","generator","power_backend")}
    elif schema=="sri-safe-rx-target-build/1":
        identity=receipt["source"]
        need(identity["mission_commit"]==source and identity["mission_tree"]==tree and identity["mission_dirty"] is False,"Receiver source identity differs")
        need(identity["esp_idf_commit"]=="b774170ff46c393eeb5e495ea37936038d3f4f4f" and
             identity["esp_dsp_commit"]=="a53a0756833c045311ea1d79a2badf495cdfde4c" and
             identity["esp_sdr_commit"]=="3ab3b65bb62f2d9427ee33c2c3b627427e729294","Receiver SDK/dependency differs")
        need(receipt["physical_execution"]=="NOT_RUN" and receipt["original_raw_export"]=="preserved","Receiver evidence scope")
        mode=("combined" if receipt["cooperative"] and receipt["poststop"] else
              "cooperative" if receipt["cooperative"] else "poststop" if receipt["poststop"] else "baseline")
        name=mode;category="gated-receiver-candidates";elf_name="esp_sdr.elf";bin_name="esp_sdr.bin"
        metadata={"cooperative":receipt["cooperative"],"poststop":receipt["poststop"],"memory":"verified-applicable-quad-psram"}
    else:raise ValueError("Unexpected target receipt schema: "+str(schema))
    for relative,expected in receipt["files"].items():
        path=inside(root,relative)
        need(path.stat().st_size==expected["bytes"] and digest(path)==expected["sha256"],"Payload identity mismatch: "+str(path))
    elf=inside(root,elf_name);data=elf.read_bytes()
    need(data[:6]==b"\x7fELF\x01\x01" and int.from_bytes(data[18:20],"little")==94,"Expected an actual ELF32 little-endian Xtensa image")
    image=inside(root,bin_name);need(image.read_bytes()[:1]==b"\xe9","ESP image header missing")
    flash=json.loads(inside(root,"flasher_args.json").read_text(encoding="utf-8"))
    need(flash.get("extra_esptool_args",{}).get("chip")=="esp32s3","Flasher metadata target mismatch")
    flash_files={}
    for offset,relative in flash["flash_files"].items():
        need(0<=int(offset,0)<1<<32,"Invalid image offset")
        payload=inside(root,relative)
        need(relative in receipt["files"],"Flash payload missing from build receipt")
        flash_files[offset]={"file":relative,"bytes":payload.stat().st_size,"sha256":digest(payload)}
    need(bin_name in [value["file"] for value in flash_files.values()],"Application missing from image map")
    return {"name":name,"category":category,"configuration":metadata,
        "source_commit":source,"source_tree":tree,"receipt_sha256":digest(receipt_path),
        "declared_payloads_verified":len(receipt["files"]),"elf_sha256":digest(elf),
        "application_sha256":digest(image),"sdkconfig_sha256":digest(inside(root,"sdkconfig")),
        "flash_files":flash_files,"classification":"VERIFIED_TARGET_BUILD_ONLY","physical_execution":"NOT_RUN"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",required=True);parser.add_argument("--tree",required=True)
    parser.add_argument("--ordinary",nargs="+",type=Path,required=True)
    parser.add_argument("--receiver",nargs="+",type=Path,required=True)
    parser.add_argument("--ordinary-count",type=int,default=16)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    need(re.fullmatch(r"[0-9a-f]{40}",args.source) and re.fullmatch(r"[0-9a-f]{40}",args.tree),"Exact source/tree required")
    actual_source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    actual_tree=subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip()
    dirty=bool(subprocess.check_output(["git","status","--porcelain","--untracked-files=normal"],cwd=ROOT,text=True).strip())
    need(actual_source==args.source and actual_tree==args.tree and not dirty,
         "Bundle documents and validator must come from the same clean source as the selected images")
    selected=[]
    for expected,roots in (("sri-target-build/1",args.ordinary),("sri-safe-rx-target-build/1",args.receiver)):
        for root in roots:
            need(root.is_dir(),"Missing extracted artifact: "+str(root))
            receipts=sorted(root.rglob("receipt.json"));need(receipts,"No target receipts in "+str(root))
            for path in receipts:
                value=json.loads(path.read_text(encoding="utf-8"))
                need(value.get("schema")==expected,"Mixed or unexpected receipt directory")
                selected.append((path,inspect(path,args.source,args.tree)))
    names=[(item["category"],item["name"]) for _,item in selected]
    need(len(names)==len(set(names)),"Duplicate image configurations")
    ordinary=[item for _,item in selected if item["category"]=="ordinary-radio-disabled"]
    receivers=[item for _,item in selected if item["category"]=="gated-receiver-candidates"]
    need(len(ordinary)==args.ordinary_count,"Ordinary target matrix incomplete")
    need({item["name"] for item in receivers}=={"baseline","cooperative","poststop","combined"},"Receiver gate matrix incomplete")
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    stage=output/"SDR8266-S3-Resident-002-Firmware"
    need(not stage.exists(),"Refuse stage overwrite");stage.mkdir()
    for receipt,item in selected:
        destination=stage/item["category"]/item["name"]
        shutil.copytree(receipt.parent,destination)
        item["directory"]=destination.relative_to(stage).as_posix()
    handoff=ROOT/"CODEX-HANDOVER.md"
    need(handoff.is_file(),"Missing handoff document");shutil.copyfile(handoff,stage/handoff.name)
    docs=stage/"specimens/s3-resident-instrument";docs.mkdir(parents=True)
    for name in ("CANDIDATE-SELECTION.md","README.md","WORKBENCH.md","RECOVERY-INDEX.json","DETECTOR-CANDIDATES.md"):
        source=SPEC/name;need(source.is_file(),"Missing handoff document: "+name)
        shutil.copyfile(source,docs/name)
    shutil.copytree(SPEC/"reports",docs/"reports")
    (docs/"receiver").mkdir()
    shutil.copyfile(SPEC/"receiver/README.md",docs/"receiver/README.md")
    guide="""# S3 Resident Instrument — target images

Experimental / Draft / HOLD. These are actual compiled ESP32-S3 images with
individually verified ELF, BIN, SDK, source and dependency receipts. No image
was executed or flashed by this cloud campaign.

Start by reading [CODEX-HANDOVER.md](CODEX-HANDOVER.md) and the source-bound
[candidate selection](specimens/s3-resident-instrument/CANDIDATE-SELECTION.md).
The included scientific reports retain their own historical source identities.
Authenticate the present board, flash and
memory configuration, restoration baseline and local authorization before any
physical operation. Ordinary images are finite, generated and radio-disabled.
The separately contained receiver candidates retain their own approval and
admission boundary. Historical port names are evidence, not device selections.

Every image directory retains its original receipt.json, flasher_args.json,
bootloader, partition table and application image. Paths in flasher_args.json
are relative to that image directory. This archive contains no automatic flash
or device-discovery command. Memory allocation plans describe declared payloads
and actual compiled sizes; they do not prove runtime admission or memory peaks.

MANIFEST.json identifies every packaged file. DELIVERY-INDEX.json maps each
configuration to source/tree, ELF, application and SDK hashes. Keep all failure,
partial-output and restoration evidence during the finite local sequence.
"""
    (stage/"START-HERE.md").write_text(guide,encoding="utf-8")
    index={"schema":"sri-firmware-delivery/1","source_commit":args.source,"source_tree":args.tree,
        "ordinary_configurations":len(ordinary),"receiver_configurations":len(receivers),
        "images":[item for _,item in selected],"disposition":"EXPERIMENTAL_DRAFT_HOLD",
        "physical_execution":"NOT_RUN","automatic_hardware_operation":False}
    (stage/"DELIVERY-INDEX.json").write_text(json.dumps(index,indent=2)+"\n",encoding="utf-8")
    manifest={"schema":"sri-firmware-payload-manifest/1","source_commit":args.source,"source_tree":args.tree,
        "files":{path.relative_to(stage).as_posix():{"bytes":path.stat().st_size,"sha256":digest(path)}
                 for path in sorted(stage.rglob("*")) if path.is_file()}}
    (stage/"MANIFEST.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    archive=output/f"SDR8266-S3-Resident-002-Firmware-{args.source[:12]}.zip"
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=9) as target:
        for path in sorted(stage.rglob("*")):
            if path.is_file():target.write(path,path.relative_to(stage.parent).as_posix())
    with zipfile.ZipFile(archive) as target:
        for relative,expected in manifest["files"].items():
            data=target.read(stage.name+"/"+relative)
            need(len(data)==expected["bytes"] and hashlib.sha256(data).hexdigest()==expected["sha256"],"Archive verification failed")
    receipt={"schema":"sri-firmware-delivery-receipt/1","source_commit":args.source,"source_tree":args.tree,
        "archive":archive.name,"bytes":archive.stat().st_size,"sha256":digest(archive),
        "files_verified":len(manifest["files"]),"ordinary_configurations":len(ordinary),
        "receiver_configurations":len(receivers),"target_execution":"NOT_RUN"}
    (output/"FIRMWARE-DELIVERY-RECEIPT.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))

if __name__=="__main__":main()
