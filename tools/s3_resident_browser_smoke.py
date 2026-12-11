"""Real browser smoke for the packaged resident SDR workbench (no hardware).
Requires Playwright only for development/CI; the shipped app has no pip deps.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import queue
import re
import subprocess
import struct
import sys
import tempfile
import threading
import time
import zlib
from urllib.parse import urlsplit
from urllib.request import urlopen

def generated_iqs_fixture():
    """Independent framed integer fixture; no physical acquisition is implied."""
    frames=[];origin=9007199254741999
    for ordinal in range(32):
        sequence=(0xfffffff8+ordinal)&0xffffffff
        first=origin+ordinal*512+(123 if ordinal>=16 else 0)
        flags=1 if ordinal==16 else 2 if ordinal==4 else 0
        header=struct.pack("<4sIQHBBHBB",b"IQS1",sequence,first,512,8,flags,512,31,4)
        payload=bytearray()
        for j in range(512):
            active=5<=ordinal<=7 or 21<=ordinal<=23
            i,q=((64,0),(0,64),(-64,0),(0,-64))[j%4] if active else (0,0)
            payload.extend((i&255,q&255))
        body=header+payload
        frames.append(body+struct.pack("<I",zlib.crc32(body)&0xffffffff))
    return b"".join(frames)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--engine",type=Path,help="Launch the source server with this native engine")
    source.add_argument("--server-url",help="Inspect an already running extracted-package server; it remains running")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--browser",choices=("chromium","firefox"),default="chromium")
    a=p.parse_args(argv);a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"browser-start.json").write_text(json.dumps({"status":"STARTED","browser":a.browser,"hardware_executed":False})+"\n",encoding="utf-8")
    from playwright.sync_api import sync_playwright, expect
    root=Path(__file__).resolve().parents[1]
    process=None
    lines=queue.Queue()
    observed=[];errors=[];requests=[];steps=[]
    address=a.server_url
    if address:
        parsed=urlsplit(address)
        if parsed.scheme!="http" or parsed.hostname!="127.0.0.1" or not parsed.port or parsed.path not in ("","/") or parsed.query or parsed.fragment or parsed.username:
            p.error("--server-url must be the local http://127.0.0.1:PORT/ workbench address")
        address=address.rstrip("/")+"/"
    else:
        process=subprocess.Popen([sys.executable,str(root/"tools"/"s3_resident_workbench.py"),
            "--engine",str(a.engine.resolve()),"--no-browser"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            text=True,encoding="utf-8")
        def drain():
            for line in process.stdout:lines.put(line.rstrip())
        threading.Thread(target=drain,daemon=True).start()
    try:
        deadline=time.monotonic()+30
        while time.monotonic()<deadline and address is None:
            try:line=lines.get(timeout=.5)
            except queue.Empty:
                if process.poll() is not None:raise RuntimeError("server stopped before ready: "+process.stderr.read())
                continue
            observed.append(line)
            if line.startswith("Resident SDR workbench: "):address=line.split(": ",1)[1]
        if not address:raise RuntimeError("server startup deadline")
        served_hashes={}
        for name,resource in (("index.html",""),("app.js","app.js"),("style.css","style.css")):
            with urlopen(address+resource,timeout=10) as response:
                served_hashes[name]=hashlib.sha256(response.read()).hexdigest()
        with sync_playwright() as pw:
            browser=getattr(pw,a.browser).launch()
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.on("request",lambda request:requests.append(request.url))
            try:
                page.goto(address)
                expect(page.locator("#runStatus")).to_have_text(re.compile(r"^Experiment complete\."),timeout=90000)
                assert page.locator("#sourceBadge").inner_text()=="GENERATED"
                assert "HYBRID" in page.locator("#experimentTitle").inner_text()
                assert int(page.locator("#metricEvents").inner_text())>=1
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"01-hybrid-generated.png"),full_page=True)
                steps.append("default generated hybrid C processing, spectrum, waterfall and retained events")
                page.locator("[data-tab=activity]").click()
                assert page.locator("#featureSnapshot option").count()>=4
                page.locator("#featureSnapshot").select_option("0")
                expect(page.locator("#activityDetail")).to_contain_text("Statistics 1 /")
                expect(page.locator("#activityDetail")).to_contain_text("averaged spectral rows")
                expect(page.locator("#activitySummary")).to_contain_text("Native occupied-bin fraction")
                expect(page.locator("#bandMeasurement")).to_contain_text("Band power")
                page.locator("#tab-activity").screenshot(path=str(a.output/"06-resident-activity.png"))
                steps.append("periodic native spectral occupancy, peak tracks and selected-band measurements are inspectable")
                page.locator("[data-tab=events]").click()
                assert page.locator(".event-row").count()>=1
                expect(page.locator(".event-row").first).to_contain_text("complete delivery")
                page.locator(".event-row").first.click()
                assert "Event" in page.locator("#sampleTitle").inner_text()
                assert "original retained input" in page.locator("#sampleTitle").inner_text()
                page.locator("[data-tab=events]").click()
                with page.expect_download() as download:
                    page.locator("#saveEvent").click()
                saved=download.value
                saved.save_as(str(a.output/"selected-event.iq8"))
                assert (a.output/"selected-event.iq8").stat().st_size>0
                steps.append("event selection opens original bytes and downloads raw event")
                page.locator("#freeze").click()
                expect(page.locator("#comparisonDetail")).to_contain_text("HOST NATIVE GENERATED INPUT")
                page.locator("#signal").select_option("chirp")
                page.locator("#fft").select_option("1024")
                page.locator("summary").filter(has_text="Filter architecture and arithmetic").click()
                page.locator("#powerBackend").select_option("threshold")
                page.locator("summary").filter(has_text="Input identity").click()
                page.locator("#firstIndex").fill("9007199254741999")
                page.locator("#epoch").fill("9")
                page.locator("#generation").fill("42")
                page.locator("#gapAt").fill("12000")
                page.locator("#gapSize").fill("1000")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                assert page.locator("#runStatus").inner_text().startswith("Experiment complete.")
                assert "FFT 1024" in page.locator("#spectrumDetail").inner_text()
                assert page.locator("#clearComparison").is_enabled()
                expect(page.locator("#featureSnapshot option").last).to_contain_text("E10")
                expect(page.locator("#waterfallDetail")).to_contain_text("1 acquisition/configuration boundaries")
                steps.append("FFT and signal controls recompute production records; comparison and waterfall epoch boundary remain")
                page.locator("[data-tab=samples]").click()
                assert page.locator("#inputSegment option").count()==2
                page.locator("#inputSegment").select_option("0")
                expect(page.locator("#sampleDetail")).to_contain_text("9007199254741999")
                page.locator("#inputSegment").select_option("1")
                expect(page.locator("#sampleDetail")).to_contain_text("9007199254754999")
                steps.append("uint64 sample origin and explicit generated discontinuity remain exact in separate raw windows")

                page.locator("#spectrum").scroll_into_view_if_needed()
                box=page.locator("#spectrum").bounding_box()
                page.mouse.move(box["x"]+box["width"]*.55,box["y"]+box["height"]*.4)
                page.mouse.down()
                page.mouse.move(box["x"]+box["width"]*.65,box["y"]+box["height"]*.4)
                page.mouse.up()
                page.locator("summary").filter(has_text="Native band measurements").click()
                page.locator("#measureSelection").click()
                expect(page.locator("#measurementFullBand")).not_to_be_checked()
                assert float(page.locator("#bandHigh").input_value())>float(page.locator("#bandLow").input_value())
                # Reveal selected-channel configuration through its actual summary.
                page.locator("summary").filter(has_text="Selected channels").click()
                page.locator("#useSelection").click()
                assert page.locator("#profile").input_value()=="channel"
                page.locator("#channelFormat").select_option("f32")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                assert page.locator("#runStatus").inner_text().startswith("Experiment complete.")
                page.locator("[data-tab=channels]").click()
                assert page.locator("#channelSelect option").count()>=1
                assert "output pairs" in page.locator("#channelStats").inner_text()
                page.locator("#channelView").select_option("envelope")
                page.locator("#channelView").select_option("fm")

                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"02-selected-channel.png"),full_page=True)
                steps.append("spectrum region configures real translated channel; rich records decoded")
                with page.expect_download() as download:
                    page.locator("#exportRecords").click()
                record_path=a.output/"roundtrip.sri";download.value.save_as(str(record_path))
                page.locator("#source").select_option("records")
                page.locator("#recording").set_input_files(str(record_path))
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                assert page.locator("#runStatus").inner_text().startswith("Experiment complete.")
                assert page.locator("#classification").inner_text()=="SAVED RECORD REPLAY"
                page.locator("[data-tab=resources]").click()
                page.locator("#tab-resources details summary").click()
                expect(page.locator("#reportText")).to_be_visible()
                expect(page.locator("#reportText")).to_contain_text('"diagnostics"')
                receipt_text=page.locator("#reportText").inner_text()
                receipt=json.loads(receipt_text)
                assert any(item["value"].get("power_backend")=="threshold" for item in receipt["configs"])
                steps.append("experimental threshold spectrum encoding is selected through the actual native CONFIG record")
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"03-record-replay-diagnostics.png"),full_page=True)
                steps.append("exported binary records reimport through same strict decoder")
                fixture_path=a.output/"synthetic-iqs-wire-fixture.iqs"
                fixture=generated_iqs_fixture();fixture_path.write_bytes(fixture)
                page.locator("#source").select_option("iqs")
                page.locator("#recording").set_input_files(str(fixture_path))
                page.locator("#authorized").check()
                page.locator("#profile").select_option("hybrid")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                expect(page.locator("#runStatus")).to_have_text(re.compile(r"^Experiment complete\."))
                expect(page.locator("#sourceBadge")).to_have_text("IQS1 REPLAY")
                page.locator("[data-tab=samples]").click()
                page.locator("[data-tab=events]").click()
                assert page.locator("#eventEpoch option").count()==2
                page.locator("#eventEpoch").select_option("42:10")
                page.locator("[data-tab=samples]").click()
                page.locator("#inputFrameNumber").fill("17")
                page.locator("#inputFrameNumber").press("Tab")
                expect(page.locator("#sampleDetail")).to_contain_text("9007199254750314")
                expect(page.locator("#sampleTitle")).to_contain_text("epoch 10")
                with page.expect_download() as download:
                    page.locator("#saveInput").click()
                restored=a.output/"roundtrip-original.iqs";download.value.save_as(str(restored))
                assert restored.read_bytes()==fixture
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"04-iqs-original-frame.png"),full_page=True)
                steps.append("generated IQS wire fixture replays through the native reader; original framed bytes and uint64 gap identities survive browser import/download")
                page.locator("#source").select_option("example")
                assert page.locator("#archivedExample option").count()>=2
                page.locator("#archivedExample").select_option("internal-with-gaps")
                expect(page.locator("#exampleDetail")).to_contain_text("2 recorded sample gaps")
                expect(page.locator("#exampleDetail")).to_contain_text("1024 missing pairs")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                expect(page.locator("#runStatus")).to_have_text(re.compile(r"^Experiment complete\."))
                expect(page.locator("#sourceBadge")).to_have_text("ARCHIVED IQS REPLAY")
                expect(page.locator("#metricDuration")).to_contain_text("1024 missing pairs")
                page.locator("[data-tab=samples]").click()
                page.locator("#inputFrameNumber").fill("974")
                page.locator("#inputFrameNumber").press("Tab")
                expect(page.locator("#sampleDetail")).to_contain_text("498688")
                expect(page.locator("#sampleTitle")).to_contain_text("epoch 2")
                expect(page.locator("#inputSegment")).to_have_value("973")
                assert page.locator("#inputSegment option").count()<=513
                with page.expect_download() as download:page.locator("#saveInput").click()
                archived=a.output/"roundtrip-archived-original.iqs";download.value.save_as(str(archived))
                assert hashlib.sha256(archived.read_bytes()).hexdigest()=="976f3535f16553e1e3b690e8a6dfc1ae9f6c02f3edecd5093a186bf06aedce7a"
                with page.expect_download() as download:page.locator("#saveReceipt").click()
                reference_path=a.output/"archived-with-generated-reference.json";download.value.save_as(str(reference_path))
                receipt=json.loads(reference_path.read_text())
                reference=receipt["frozen_spectrum_reference"]
                assert reference["schema"]=="sri-spectrum-reference/1"
                assert reference["classification"]=="HOST_NATIVE_GENERATED_INPUT"
                assert reference["source_receipt"]["signal"]=="bursts"
                assert reference["record_file_sha256"]!=receipt["record_sha256"]
                assert reference["native_config_receipt"]["record"]["source_byte_offset"]<=reference["metadata"]["source_byte_offset"]
                assert isinstance(reference["metadata"]["first_index"],str)
                expect(page.locator("#comparisonDetail")).to_contain_text(reference["record_file_sha256"])
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"07-archived-gap-replay.png"),full_page=True)
                steps.append("preserved physical-campaign IQS archive replays offline with two original gaps; frame974 and original-file SHA survive UI selection/download")
                steps.append("frozen spectrum keeps its generated source/configuration/record identity after archived replay and receipt export")
                page.locator("#source").select_option("generated")
                page.locator("#pairs").select_option("131072")
                band_summary=page.locator("summary").filter(has_text="Native band measurements")
                if band_summary.locator("..").get_attribute("open") is None:band_summary.click()
                page.locator("#statsEvery").fill("128")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                expect(page.locator("#runStatus")).to_have_text(re.compile(r"^Experiment complete\."))
                page.locator("[data-tab=activity]").click()
                assert page.locator("#featureSnapshot option").count()==256
                expect(page.locator("#activityDetail")).to_contain_text("Statistics 256 / 256")
                expect(page.locator("#activityDetail")).to_contain_text("131072 exclusive")
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"08-latest-statistics.png"),full_page=True)
                steps.append("long generated observation retains latest256 statistics through131072 pairs, with epoch captions refreshed on restart")
                page.set_viewport_size({"width":720,"height":960})
                page.locator("#source").scroll_into_view_if_needed()
                page.locator("#experimentTitle").scroll_into_view_if_needed()
                page.screenshot(path=str(a.output/"05-narrow-layout.png"),full_page=True)
                assert not errors,errors
                assert all(url.startswith(address.rstrip("/")) or url.startswith("data:") for url in requests),requests
                steps.append("no browser exceptions or external runtime requests")
            except Exception as exc:
                try:
                    page.screenshot(path=str(a.output/"failure.png"),full_page=True)
                    body_text=page.locator("body").inner_text()
                    (a.output/"failure-page.txt").write_text(body_text,encoding="utf-8")
                    print("BROWSER FAILURE BODY\n"+body_text[-8000:],flush=True)
                except Exception:
                    pass
                (a.output/"browser-failure.json").write_text(json.dumps({"status":"FAIL","error":str(exc),"steps":steps,"page_errors":errors,"requests":requests,"hardware_executed":False},indent=2)+"\n",encoding="utf-8")
                raise
            finally:
                browser.close()
        report={"classification":"ACTUAL_BROWSER_OFFLINE_NATIVE_ENGINE","status":"PASS","browser":a.browser,
            "platform":platform.platform(),"python":sys.version,"engine_sha256":hashlib.sha256(a.engine.read_bytes()).hexdigest() if a.engine else None,
            "external_server":bool(a.server_url),"engine_identity_note":"Executable hash recorded by this runner" if a.engine else "Native executable belongs to the external package server; consult its package and engine receipts",
            "steps":steps,"page_errors":errors,"server_startup":observed,"request_count":len(requests),
            "hardware_executed":False,"source_files":{},"screenshots":{}}
        for name in ("index.html","app.js","style.css"):
            report["source_files"][name]=served_hashes[name]
        for image in a.output.glob("*.png"):
            report["screenshots"][image.name]=hashlib.sha256(image.read_bytes()).hexdigest()
        (a.output/"browser-smoke.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(report,indent=2))
    finally:
        if process:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
