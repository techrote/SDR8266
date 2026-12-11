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
import sys
import tempfile
import threading
import time

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--browser",choices=("chromium","firefox"),default="chromium")
    a=p.parse_args(argv);a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"browser-start.json").write_text(json.dumps({"status":"STARTED","browser":a.browser,"hardware_executed":False})+"\n",encoding="utf-8")
    from playwright.sync_api import sync_playwright, expect
    root=Path(__file__).resolve().parents[1]
    process=subprocess.Popen([sys.executable,str(root/"tools"/"s3_resident_workbench.py"),
        "--engine",str(a.engine.resolve()),"--no-browser"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        text=True,encoding="utf-8")
    lines=queue.Queue()
    def drain():
        for line in process.stdout:lines.put(line.rstrip())
    threading.Thread(target=drain,daemon=True).start()
    observed=[];errors=[];requests=[];steps=[]
    try:
        deadline=time.monotonic()+30;address=None
        while time.monotonic()<deadline and address is None:
            try:line=lines.get(timeout=.5)
            except queue.Empty:
                if process.poll() is not None:raise RuntimeError("server stopped before ready: "+process.stderr.read())
                continue
            observed.append(line)
            if line.startswith("Resident SDR workbench: "):address=line.split(": ",1)[1]
        if not address:raise RuntimeError("server startup deadline")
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
                page.screenshot(path=str(a.output/"01-hybrid-generated.png"),full_page=True)
                steps.append("default generated hybrid C processing, spectrum, waterfall and retained events")
                page.locator("[data-tab=events]").click()
                assert page.locator(".event-row").count()>=1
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
                page.locator("#signal").select_option("chirp")
                page.locator("#fft").select_option("1024")
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=90000)
                assert page.locator("#runStatus").inner_text().startswith("Experiment complete.")
                assert "FFT 1024" in page.locator("#spectrumDetail").inner_text()
                assert page.locator("#clearComparison").is_enabled()
                steps.append("FFT and signal controls recompute production records; comparison remains")
                box=page.locator("#spectrum").bounding_box()
                page.mouse.move(box["x"]+box["width"]*.55,box["y"]+box["height"]*.4)
                page.mouse.down()
                page.mouse.move(box["x"]+box["width"]*.65,box["y"]+box["height"]*.4)
                page.mouse.up()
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
                page.screenshot(path=str(a.output/"03-record-replay-diagnostics.png"),full_page=True)
                steps.append("exported binary records reimport through same strict decoder")
                page.set_viewport_size({"width":720,"height":960})
                page.screenshot(path=str(a.output/"04-narrow-layout.png"),full_page=True)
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
            "platform":platform.platform(),"python":sys.version,"engine_sha256":hashlib.sha256(a.engine.read_bytes()).hexdigest(),
            "steps":steps,"page_errors":errors,"server_startup":observed,"request_count":len(requests),
            "hardware_executed":False,"source_files":{},"screenshots":{}}
        for name in ("index.html","app.js","style.css"):
            report["source_files"][name]=hashlib.sha256((root/"web"/"s3-resident"/name).read_bytes()).hexdigest()
        for image in a.output.glob("*.png"):
            report["screenshots"][image.name]=hashlib.sha256(image.read_bytes()).hexdigest()
        (a.output/"browser-smoke.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(report,indent=2))
    finally:
        process.terminate()
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
