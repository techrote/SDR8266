"""Local resident-SDR workbench. Uses the compiled C engine; never opens a radio."""
from __future__ import annotations
import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import secrets
import struct
import subprocess
import tempfile
import threading
import webbrowser
try:
    from .s3_resident_decode import decode, MAX_FILE_BYTES
    from .s3_resident_signals import generate, SIGNALS, TRAIN_SEED, MAX_PAIRS
except ImportError:
    from s3_resident_decode import decode, MAX_FILE_BYTES
    from s3_resident_signals import generate, SIGNALS, TRAIN_SEED, MAX_PAIRS

ROOT=Path(__file__).resolve().parents[1]
PROFILES=("raw-reference","spectral-fast","spectral-hires","channel","multichannel","event","hybrid","diagnostic")
MAX_REQUEST=48*1024*1024

class WorkbenchError(ValueError):
    pass

def integer(settings,name,default,low,high):
    value=settings.get(name,default)
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or int(value)!=value or not low<=value<=high:
        raise WorkbenchError(name+" is outside its supported integer range")
    return int(value)

def real(settings,name,default,low,high):
    value=settings.get(name,default)
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:
        raise WorkbenchError(name+" is outside its supported range")
    return float(value)

def engine_path(explicit=None):
    choices=[explicit,os.environ.get("SRI_HOST"),ROOT/"native"/"sri_host.exe",ROOT/"native"/"sri_host",
             ROOT/"build"/"sri-native"/"sri_host.exe",ROOT/"build"/"sri-native"/"sri_host",
             ROOT/"build"/"sri_host.exe",ROOT/"build"/"sri_host",ROOT/"sri_host.exe",ROOT/"sri_host"]
    for choice in choices:
        if choice and Path(choice).is_file():return Path(choice).resolve()
    return None

def decode_upload(request,limit):
    encoded=request.get("data_b64","")
    if not isinstance(encoded,str) or len(encoded)>4*((limit+2)//3):
        raise WorkbenchError("Uploaded file exceeds the finite import limit")
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError) as exc:raise WorkbenchError("Invalid base64 file") from exc
    if not raw or len(raw)>limit:raise WorkbenchError("Empty or oversized input")
    return raw

def validated_settings(settings):
    if not isinstance(settings,dict):raise WorkbenchError("Settings must be an object")
    profile=settings.get("profile","hybrid")
    if profile not in PROFILES:raise WorkbenchError("Unknown profile")
    fft=integer(settings,"fft",512,64,2048)
    if fft&(fft-1):raise WorkbenchError("FFT must be a power of two")
    rate=integer(settings,"rate",125000,1000,1000000)
    factor=integer(settings,"factor",8,2,64)
    if factor not in (2,4,8,16,32,64):raise WorkbenchError("Unsupported decimation factor")
    channel_format=settings.get("channel_format","iq16")
    if channel_format not in ("iq16","f32"):raise WorkbenchError("Unknown channel format")
    centers=settings.get("centers_hz",[rate*.113])
    if not isinstance(centers,list) or not 1<=len(centers)<=4:raise WorkbenchError("One to four channel centers required")
    centers=[real({"center":x},"center",0,-rate*.49,rate*.49) for x in centers]
    return {"profile":profile,"fft":fft,"rate":rate,
        "hop":integer(settings,"hop",fft,1,fft),"average":integer(settings,"average",4,1,1024),
        "factor":factor,"centers_hz":centers,"channel_format":channel_format,
        "pre":integer(settings,"pre",256,0,16384),"post":integer(settings,"post",512,0,16384),
        "trigger_ratio":real(settings,"trigger_ratio",8,1.001,10000),
        "trigger_floor":real(settings,"trigger_floor",64,.001,32768),
        "trigger_window":integer(settings,"trigger_window",32,1,4096),
        "attack":integer(settings,"attack",2,1,4096),
        "holdoff":integer(settings,"holdoff",256,0,1000000),
        "block":integer(settings,"block",256,1,512),
        "export_budget":integer(settings,"export_budget",4096,0,1048576),
        "stall_every":integer(settings,"stall_every",0,0,1000000),
        "stall_blocks":integer(settings,"stall_blocks",0,0,1000000)}

def command_for(engine,input_path,output_path,report_path,settings,generated):
    args=[str(engine),"--input",str(input_path),"--output",str(output_path),"--report",str(report_path)]
    flags={"profile":"--profile","rate":"--rate","fft":"--fft","hop":"--hop","average":"--average",
        "factor":"--factor","pre":"--pre","post":"--post","trigger_ratio":"--trigger-ratio",
        "trigger_floor":"--trigger-floor","trigger_window":"--trigger-window","attack":"--attack",
        "holdoff":"--holdoff","block":"--block","channel_format":"--channel-format",
        "export_budget":"--export-budget","stall_every":"--stall-every","stall_blocks":"--stall-blocks"}
    for name,flag in flags.items():args.extend((flag,str(settings[name])))
    for center in settings["centers_hz"]:args.extend(("--center-hz",str(center)))
    if generated:args.append("--generated-input")
    return args

def execute(request,engine):
    if not isinstance(request,dict):raise WorkbenchError("Request must be an object")
    source=request.get("source","generated")
    if source=="records":
        data=decode_upload(request,MAX_FILE_BYTES)
        result=decode(data)
        if not result["diagnostics"].get("valid_frames"):raise WorkbenchError("No complete CRC-valid SRI2 records were found")
        return {"classification":"SAVED_RECORD_REPLAY","source":{"classification":"IMPORTED_SRI_RECORDS",
            "filename":str(request.get("filename","saved-records.sri"))[:256],"sha256":hashlib.sha256(data).hexdigest(),
            "note":"Header source flags are preserved; this import does not authenticate physical provenance."},
            "decoded":result,"recording_b64":base64.b64encode(data).decode("ascii"),"engine_report":None}
    settings=validated_settings(request.get("settings",{}))
    if source=="generated":
        generator=request.get("generator",{})
        if not isinstance(generator,dict):raise WorkbenchError("Generator settings must be an object")
        signal=generator.get("signal","bursts")
        if signal not in SIGNALS:raise WorkbenchError("Unknown generated signal")
        count=integer(generator,"pairs",65536,64,MAX_PAIRS)
        seed=integer(generator,"seed",TRAIN_SEED,0,4294967295)
        frequency=real(generator,"frequency_hz",settings["rate"]*.113,-settings["rate"]*.49,settings["rate"]*.49)
        amplitude=real(generator,"amplitude",70,0,256)
        noise=real(generator,"noise",2,0,64)
        data,identity=generate(signal,count,settings["rate"],seed,frequency,amplitude,noise)
    elif source=="iq8":
        if request.get("authorized") is not True:raise WorkbenchError("Confirm this IQ8 recording is authorized before importing")
        data=decode_upload(request,MAX_PAIRS*2)
        if len(data)%2 or len(data)<128:raise WorkbenchError("IQ8 requires at least64 complete signed I/Q pairs")
        identity={"classification":"AUTHORIZED_IQ8_REPLAY","filename":str(request.get("filename","input.iq8"))[:256],
            "pairs":len(data)//2,"sample_rate_hz":settings["rate"],"input_sha256":hashlib.sha256(data).hexdigest(),
            "truth_intervals":[],"note":"The rate is the supplied replay label. No hardware is accessed."}
    else:raise WorkbenchError("Unknown source")
    if not engine:
        raise WorkbenchError("The native sri_host engine is missing. Extract the complete evaluator archive, or set SRI_HOST to the built executable. Saved SRI records can still be inspected.")
    with tempfile.TemporaryDirectory(prefix="sri-workbench-") as temporary:
        directory=Path(temporary);input_path=directory/"input.iq8";output_path=directory/"output.sri";report_path=directory/"report.json"
        input_path.write_bytes(data)
        command=command_for(engine,input_path,output_path,report_path,settings,source=="generated")
        try:
            completed=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60,check=False)
        except subprocess.TimeoutExpired as exc:raise WorkbenchError("Finite native processing exceeded the60second bound") from exc
        if completed.returncode:
            detail=(completed.stderr or completed.stdout).strip()[-3000:]
            raise WorkbenchError("Native processing refused this configuration (exit "+str(completed.returncode)+"): "+detail)
        if not output_path.is_file() or output_path.stat().st_size>MAX_FILE_BYTES:
            raise WorkbenchError("Native output is absent or exceeds the finite record limit")
        recording=output_path.read_bytes();decoded=decode(recording)
        report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    return {"classification":"HOST_NATIVE_GENERATED_INPUT" if source=="generated" else "HOST_NATIVE_REPLAY",
        "source":identity,"settings":settings,"decoded":decoded,"engine_report":report,
        "input_iq8_b64":base64.b64encode(data).decode("ascii"),
        "recording_b64":base64.b64encode(recording).decode("ascii"),
        "note":"Native desktop execution measures host costs. ESP32-S3 runtime, memory peaks and RF behavior require separate local qualification."}

def make_server(engine=None,port=0,assets=None):
    assets=Path(assets or ROOT/"web"/"s3-resident")
    session=secrets.token_urlsafe(24)
    gate=threading.BoundedSemaphore(1)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass
        def send(self,status,body,content_type="application/json; charset=utf-8"):
            if not isinstance(body,bytes):body=body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(body)
        def json(self,status,value):self.send(status,json.dumps(value,allow_nan=False))
        def do_GET(self):
            if self.path=="/api/info":
                self.json(200,{"schema":"sri-workbench/v1","session":session,"engine_available":engine is not None,
                    "profiles":PROFILES,"signals":SIGNALS,"maximum_pairs":MAX_PAIRS,"radio_access":False})
                return
            resources={"/":("index.html","text/html; charset=utf-8"),"/index.html":("index.html","text/html; charset=utf-8"),
                       "/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if self.path not in resources:self.json(404,{"error":"Unknown local resource"});return
            name,mime=resources[self.path];path=assets/name
            if not path.is_file():self.json(503,{"error":"Workbench assets are missing from the archive"});return
            self.send(200,path.read_bytes(),mime)
        def do_POST(self):
            if self.path!="/api/run":self.json(404,{"error":"Unknown action"});return
            expected="http://127.0.0.1:"+str(self.server.server_port)
            if self.headers.get("Origin") not in (None,expected) or self.headers.get("X-SRI-Session")!=session:
                self.json(403,{"error":"Use the local workbench page for this session"});return
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":
                self.json(415,{"error":"JSON request required"});return
            try:length=int(self.headers.get("Content-Length","-1"))
            except ValueError:length=-1
            if not 0<length<=MAX_REQUEST:self.json(413,{"error":"Request size outside finite bounds"});return
            if not gate.acquire(blocking=False):self.json(409,{"error":"A finite experiment is already running"});return
            try:
                request=json.loads(self.rfile.read(length).decode("utf-8"))
                self.json(200,execute(request,engine))
            except (WorkbenchError,ValueError,OSError,UnicodeDecodeError) as exc:
                self.json(400,{"error":str(exc)})
            finally:gate.release()
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path);parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args(argv)
    if not 0<=args.port<=65535:parser.error("port must be0..65535")
    engine=engine_path(args.engine);server=make_server(engine,args.port)
    address="http://127.0.0.1:"+str(server.server_port)+"/"
    print("Resident SDR workbench: "+address,flush=True)
    print("Offline generated/replay only. Native engine "+("available." if engine else "missing; saved-record inspection remains available."),flush=True)
    if not args.no_browser:webbrowser.open(address)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
