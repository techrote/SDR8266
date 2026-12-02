"""Offline reference workbench; no hardware, sockets, serial ports or RF access."""
import argparse
import cmath
import hashlib
import html
import json
import math
from pathlib import Path
import random
import struct
import time
try:
    from .s3_sustained_model import simulate
except ImportError:
    from s3_sustained_model import simulate

MODES=("raw","spectral","multirate","triggered","hybrid")
SIGNALS=("impulse","constant","tone","offbin","multitone","noise","negative","extreme","event")
MAX_PAIRS=262144
NOMINAL=125000
def generated(signal,count,n):
    if signal not in SIGNALS or not 1<=count<=MAX_PAIRS:raise ValueError("invalid generated fixture")
    rng=random.Random(13971)
    out=bytearray()
    for j in range(count):
        a=2*math.pi*j/n
        z=0j
        if signal=="impulse":z=complex(127,-128) if j%n==n//3 else 0j
        elif signal=="constant":z=complex(37,-61)
        elif signal=="tone":z=82*cmath.exp(17j*a)
        elif signal=="offbin":z=90*cmath.exp(17.375j*a)
        elif signal=="multitone":z=45*cmath.exp(7j*a)+35*cmath.exp(29j*a)
        elif signal=="noise":z=complex(rng.randint(-128,127),rng.randint(-128,127))
        elif signal=="negative":z=72*cmath.exp(-11j*a)
        elif signal=="extreme":z=complex(-128 if j%2 else 127,-128 if j%4<2 else 127)
        elif signal=="event":z=80*cmath.exp(17j*a) if count//3<=j<count//3+200 else 0j
        out.extend(struct.pack("bb",round(z.real),round(z.imag)))
    return bytes(out)

def fft(x,window):
    n=len(x)
    w=[1.0 if window=="rect" else .5-.5*math.cos(2*math.pi*j/n) for j in range(n)]
    a=[z*v/128 for z,v in zip(x,w)]
    j=0
    for i in range(1,n):
        bit=n>>1
        while j&bit:j^=bit;bit>>=1
        j^=bit
        if i<j:a[i],a[j]=a[j],a[i]
    length=2
    while length<=n:
        for k in range(length//2):
            v=cmath.exp(-2j*math.pi*k/length)
            for i in range(k,n,length):
                j=i+length//2;t=v*a[j];a[j]=a[i]-t;a[i]+=t
        length*=2
    norm=sum(w)**2
    return [abs(z)**2/norm for z in a]

def direct(x,k,window):
    n=len(x)
    w=[1.0 if window=="rect" else .5-.5*math.cos(2*math.pi*j/n) for j in range(n)]
    return abs(sum(v*z*cmath.exp(-2j*math.pi*k*j/n)/128 for j,(v,z) in enumerate(zip(w,x))))**2/sum(w)**2

def decimate(samples,factor):
    taps=33; fc=.4/factor
    h=[]
    for k in range(taps):
        m=k-taps//2
        sinc=math.sin(2*math.pi*fc*m)/(math.pi*m) if m else 2*fc
        h.append(sinc*(.54-.46*math.cos(2*math.pi*k/(taps-1))))
    norm=sum(h);h=[v/norm for v in h]
    out=bytearray()
    for i in range(taps-1,len(samples),factor):
        z=sum(h[k]*samples[i-taps+1+k] for k in range(taps))
        out.extend(struct.pack("bb",max(-128,min(127,round(z.real))),max(-128,min(127,round(z.imag)))))
    return bytes(out)

def trigger(samples):
    armed=False
    for i,z in enumerate(samples):
        power=z.real*z.real+z.imag*z.imag
        if power<=100:armed=True
        if armed and power>=1000 and i>=128:
            return (i,samples[i-128:i+129]) if i+128<len(samples) else (None,[])
    return None,[]

def compute(data,mode="hybrid",n=128,window="hann",factor=4,average=4,band=(0,16),rate=NOMINAL,process_us=200,service_bps=253009):
    if (len(data)%2 or not 1<=len(data)//2<=MAX_PAIRS or mode not in MODES or n not in (128,512) or window not in ("hann","rect") or factor not in (2,4) or not 1<=average<=32 or not 0<=band[0]<band[1]<=n or not 1<=rate<=10_000_000 or min(process_us,service_bps)<0):
        raise ValueError("invalid input or workbench settings")
    samples=[complex(i,q) for i,q in struct.iter_unpack("bb",data)]
    start=time.perf_counter()
    energy=sum(int(z.real*z.real+z.imag*z.imag) for z in samples)
    avg=[0.0]*n;batch=[0.0]*n;rows=[];windows=0;error=0.0;batch_count=0
    decimated=b"";event=b"";event_index=None;compact_bytes=0
    if mode in ("spectral","hybrid"):
        for off in range(0,len(samples)-n+1,n):
            x=samples[off:off+n];power=fft(x,window)
            if windows==0:error=max(abs(v-direct(x,k,window)) for k,v in enumerate(power))
            windows+=1;batch_count+=1
            for k,v in enumerate(power):
                avg[k]+=(v-avg[k])/windows;batch[k]+=v
            if batch_count==average or off+n+n>len(samples):
                compact_bytes+=n
                rows.append([v/batch_count for v in batch])
                batch=[0.0]*n;batch_count=0
    if mode=="multirate":decimated=decimate(samples,factor)
    if mode in ("triggered","hybrid"):
        event_index,retained=trigger(samples)
        event=b"".join(struct.pack("bb",int(z.real),int(z.imag)) for z in retained)
    elapsed=time.perf_counter()-start
    trace=[]
    modelmode={"raw":"raw","spectral":"spectral"+str(n),"multirate":"decim"+str(factor),"triggered":"trigger","hybrid":"hybrid" if n==128 else "hybrid512"}[mode]
    # Model contract uses fixed 125 kpair/s and its own four-block cadence.
    modeled=simulate(modelmode,blocks=len(samples)//512,process_us=process_us,service_bps=service_bps,trace=trace)
    result={"classification":"OFFLINE_PYTHON_REFERENCE_AND_SEPARATE_MODEL","mode":mode,"sample_rate_label":rate,
            "input_pairs":len(samples),"input_bytes":len(data),"input_sha256":hashlib.sha256(data).hexdigest(),
            "fft_n":n,"window":window,"windows":windows,"pending_fft_pairs":len(samples)%n if mode in ("spectral","hybrid") else 0,
            "spectrogram_row_windows":average,"compact_payload_bytes":compact_bytes,"energy_code_squared":energy,
            "peak_bin":max(range(n),key=avg.__getitem__) if windows else None,
            "peak_frequency_hz":((max(range(n),key=avg.__getitem__)+n//2)%n-n//2)*rate/n if windows else None,
            "bin_spacing_hz":rate/n,"band_bins":list(band),"band_power":sum(avg[band[0]:band[1]]) if windows else None,
            "max_first_window_dft_error":error if windows else None,"decimated_pairs":len(decimated)//2,
            "decimated_first_input_index":32 if decimated else None,"decimated_stride":factor,"decimated_group_delay_input_pairs":16,
            "event_index":event_index,"event_pairs":len(event)//2,"raw_retained_bytes":len(data),
            "host_python_compute_seconds":elapsed,"model_nominal_pair_rate":NOMINAL,"model_unmodeled_tail_pairs":len(samples)%512,"model_process_us_assumption":process_us,
            "model_service_bps_assumption":service_bps,"model":vars(modeled),"model_trace":trace}
    return result,avg,rows,decimated,event

def svg_line(series,label,lo=None,hi=None):
    if not series:return "<p>No observations for this mode.</p>"
    lo=min(series) if lo is None else lo;hi=max(series) if hi is None else hi
    if hi==lo:hi=lo+1
    stride=max(1,len(series)//1024);v=series[::stride]
    pts=" ".join(f"{10+980*i/max(1,len(v)-1):.2f},{8+184*(hi-x)/(hi-lo):.2f}" for i,x in enumerate(v))
    return f'<svg viewBox="0 0 1000 200" role="img" aria-label="{html.escape(label)}"><rect width="1000" height="200" fill="#101b29"/><polyline points="{pts}" fill="none" stroke="#6bc9e7" stroke-width="1.4"/></svg>'
def db(x):return max(-100,10*math.log10(max(x,1e-10)))
def heat(rows,n):
    if not rows:return "<p>No spectral rows.</p>"
    # Limit presentation size without changing measured row counts.
    stride=max(1,(len(rows)+127)//128); shown=rows[::stride]
    cells=[]
    for i,row in enumerate(shown):
        for k,p in enumerate(row):
            v=max(0,min(1,(db(p)+100)/104))
            color=f"rgb({int(255*v)},{int(175*v*v)},{int(38+180*(1-v)*v)})"
            cells.append(f'<rect x="{k}" y="{i}" width="1" height="1" fill="{color}"/>')
    return f'<svg viewBox="0 0 {n} {len(shown)}" preserveAspectRatio="none" style="height:260px" role="img" aria-label="Spectrogram time down, unshifted frequency left to right">{"".join(cells)}</svg>'
def write_report(out,data,result,avg,rows,decimated,event):
    out.mkdir(parents=True,exist_ok=False)
    (out/"input.iq8").write_bytes(data)
    if decimated:(out/"decimated.iq8").write_bytes(decimated)
    if event:(out/"event.iq8").write_bytes(event)
    (out/"receipt.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    samples=list(struct.iter_unpack("bb",data[:2048]))
    comp=[i for i,q in struct.iter_unpack("bb",decimated[:2048])]
    plot=svg_line([db(v) for v in avg],"Unshifted average spectrum",-100,4) if result["windows"] else "<p>No spectrum in this mode.</p>"
    text=f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>S3 resident DSP report</title>
<style>body{{background:#0b1420;color:#dbe8f2;font:16px system-ui;margin:30px auto;max-width:1100px;padding:0 20px}}h1,h2{{color:#f1f6fb}}svg{{width:100%;max-height:280px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#101b29;padding:16px}}a{{color:#6bc9e7}}</style>
<h1>S3 resident DSP · offline computational report</h1><p>Python reference and separate queue model; no hardware execution. Input I/Q8 signed interleaved, no RF calibration.</p>
<p>Mode: {result["mode"]} · {result["input_pairs"]} pairs · FFT {result["fft_n"]} · {result["window"]}.</p>
<h2>Time domain · input I and Q</h2>{svg_line([i for i,q in samples],"Input I",-128,127)}{svg_line([q for i,q in samples],"Input Q",-128,127)}
<h2>Decimation · output I (first 1024 pairs)</h2>{svg_line(comp,"Decimated I",-128,127)}
<h2>Average coherent power · dB, unshifted bins</h2>{plot}
<h2>Spectrogram · time down; unshifted frequency left to right</h2>{heat(rows,result["fft_n"])}
<h2>Modeled export queue occupancy · bytes</h2>{svg_line([x["export_bytes"] for x in result["model_trace"]],"Model occupancy",0,32768)}
<h2>Processing and export receipt</h2><pre>{html.escape(json.dumps({k:v for k,v in result.items() if k!="model_trace"},indent=2))}</pre>
<p><a href="receipt.json">Full receipt</a> · <a href="input.iq8">Retained input</a></p></html>"""
    (out/"report.html").write_text(text,encoding="utf-8")
    return out/"report.html"

def run(args):
    if args.recording:
        if not args.authorized_recording:raise ValueError("confirm authorized local recording import")
        if args.recording.stat().st_size>2*MAX_PAIRS:raise ValueError("recording exceeds bounded offline limit")
        data=args.recording.read_bytes();source="AUTHORIZED_LOCAL_IQ8"
    else:
        data=generated(args.signal,args.pairs,args.fft);source="GENERATED"
    result,avg,rows,decimated,event=compute(data,args.mode,args.fft,args.window,args.factor,args.average,tuple(args.band),args.rate,args.process_us,args.service_bps)
    result["source"]=source
    return write_report(args.output,data,result,avg,rows,decimated,event)

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--signal",choices=SIGNALS,default="event");p.add_argument("--pairs",type=int,default=8192)
    p.add_argument("--recording",type=Path);p.add_argument("--authorized-recording",action="store_true")
    p.add_argument("--mode",choices=MODES,default="hybrid");p.add_argument("--fft",type=int,choices=(128,512),default=128)
    p.add_argument("--window",choices=("hann","rect"),default="hann");p.add_argument("--factor",type=int,choices=(2,4),default=4)
    p.add_argument("--average",type=int,default=4);p.add_argument("--band",type=int,nargs=2,default=(0,16))
    p.add_argument("--rate",type=int,default=NOMINAL);p.add_argument("--process-us",type=int,default=200)
    p.add_argument("--service-bps",type=int,default=253009);p.add_argument("--output",type=Path,required=True)
    return p
def main(argv=None):print(run(parser().parse_args(argv)))

def gui():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    import webbrowser
    root=tk.Tk();root.title("S3 Resident DSP — offline workbench")
    form=ttk.Frame(root,padding=18);form.grid()
    fields={}
    rows=(("Mode",MODES,"hybrid"),("Signal",SIGNALS,"event"),("FFT",("128","512"),"128"),
          ("Window",("hann","rect"),"hann"),("Decimation",("2","4"),"4"),("Average windows",None,"4"),
          ("Generated pairs",None,"8192"),("Band start bin",None,"0"),("Band end bin",None,"16"),
          ("Nominal rate label",None,str(NOMINAL)),("Modeled process us",None,"200"),("Modeled service B/s",None,"253009"))
    for i,(key,choices,default) in enumerate(rows):
        ttk.Label(form,text=key).grid(row=i,column=0,sticky="w",pady=3)
        v=tk.StringVar(value=default);fields[key]=v
        widget=ttk.Combobox(form,textvariable=v,values=choices,state="readonly") if choices else ttk.Entry(form,textvariable=v)
        widget.grid(row=i,column=1,sticky="ew")
    recording=tk.StringVar();authorized=tk.BooleanVar()
    def pick():
        filename=filedialog.askopenfilename(title="Authorized interleaved signed IQ8 file")
        if filename:recording.set(filename)
    ttk.Button(form,text="Select local IQ8 (optional)",command=pick).grid(row=12,column=0,columnspan=2,sticky="ew")
    ttk.Entry(form,textvariable=recording).grid(row=13,column=0,columnspan=2,sticky="ew")
    ttk.Checkbutton(form,text="I confirm this local recording is authorized",variable=authorized).grid(row=14,column=0,columnspan=2)
    def execute():
        parent=filedialog.askdirectory(title="Choose parent for new offline report")
        if not parent:return
        try:
            v={k:x.get() for k,x in fields.items()}
            out=Path(parent)/("S3-report-"+time.strftime("%Y%m%d-%H%M%S"))
            argv=["--mode",v["Mode"],"--signal",v["Signal"],"--fft",v["FFT"],"--window",v["Window"],"--factor",v["Decimation"],
                "--average",v["Average windows"],"--pairs",v["Generated pairs"],"--band",v["Band start bin"],v["Band end bin"],
                "--rate",v["Nominal rate label"],"--process-us",v["Modeled process us"],"--service-bps",v["Modeled service B/s"],"--output",str(out)]
            if recording.get():
                argv+=["--recording",recording.get()]
                if authorized.get():argv+=["--authorized-recording"]
            report=run(parser().parse_args(argv));webbrowser.open(report.resolve().as_uri())
            messagebox.showinfo("Report created",str(report))
        except (ValueError,OSError) as e:messagebox.showerror("Input or report error",str(e))
    ttk.Button(form,text="Compute and open offline report",command=execute).grid(row=15,column=0,columnspan=2,sticky="ew",pady=8)
    ttk.Label(form,text="No serial, radio or network access. Model assumptions are not measured throughput.").grid(row=16,column=0,columnspan=2)
    root.mainloop()
if __name__=="__main__":main()
