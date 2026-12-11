"""Analytically defined, deterministic offline IQ8 populations; no RF access."""
from __future__ import annotations
import hashlib
import math
import struct

SIGNALS=("bursts","tone","multitone","chirp","am","fm","bandnoise","weak-adjacent","intermittent","clipping","offset","quantised")
MAX_PAIRS=262144
TRAIN_SEED=0x05183002
HOLDOUT_SEED=0xC0FFEE12

class XorShift32:
    def __init__(self,seed):self.state=(int(seed)&0xffffffff) or 1
    def uniform(self):
        x=self.state;x^=(x<<13)&0xffffffff;x^=x>>17;x^=(x<<5)&0xffffffff
        self.state=x&0xffffffff
        return self.state/4294967296
    def noise(self):
        # Bounded sum of independent uniforms; no dependence on random module.
        return sum(self.uniform() for _ in range(6))-3

def quantise(value,step=1):
    # Round half away from zero, then clip. The signed original byte is retained.
    rounded=math.floor(abs(value)/step+0.5)*step
    if value<0:rounded=-rounded
    return max(-128,min(127,int(rounded)))

def generate(signal="bursts",count=65536,rate=125000,seed=TRAIN_SEED,
             frequency_hz=None,amplitude=70.0,noise=2.0,offset_hz=0.0,event_offset=0):
    if signal not in SIGNALS or not 64<=count<=MAX_PAIRS or not 1000<=rate<=1000000:
        raise ValueError("invalid bounded signal configuration")
    for value in (amplitude,noise,offset_hz):
        if not math.isfinite(value):raise ValueError("nonfinite signal setting")
    if not 0<=amplitude<=256 or not 0<=noise<=64:raise ValueError("amplitude/noise bound")
    frequency_hz=rate*0.113 if frequency_hz is None else float(frequency_hz)
    if not math.isfinite(frequency_hz) or abs(frequency_hz+offset_hz)>=rate/2:raise ValueError("tone frequency outside Nyquist interval")
    if isinstance(event_offset,bool) or not isinstance(event_offset,int) or abs(event_offset)>count//16:raise ValueError("event offset bound")
    rng=XorShift32(seed);out=bytearray();clipped=0;intervals=[]
    if signal in ("bursts","weak-adjacent"):
        width=max(96,count//16)
        intervals=[(count//4,count//4+width),(count*5//8,count*5//8+width)]
    elif signal=="intermittent":
        width=max(48,count//64)
        intervals=[(i,min(count,i+width)) for i in range(count//8,count-count//16,count//7)]
    intervals=[(a+event_offset,b+event_offset) for a,b in intervals]
    band_i=[0.0]*7;band_q=[0.0]*7;weights=(1,2,3,4,3,2,1)
    for j in range(count):
        t=j/rate;phase=2*math.pi*(frequency_hz+offset_hz)*t
        ni=rng.noise()*noise;nq=rng.noise()*noise
        re,im=ni,nq
        active=any(start<=j<end for start,end in intervals)
        if signal in ("bursts","intermittent"):
            a=amplitude if active else 0
            re+=a*math.cos(phase);im+=a*math.sin(phase)
        elif signal=="tone":
            re+=amplitude*math.cos(phase);im+=amplitude*math.sin(phase)
        elif signal=="multitone":
            for f,a in ((frequency_hz,amplitude*.65),(-.231*rate,amplitude*.45),(.0317*rate,amplitude*.16)):
                re+=a*math.cos(2*math.pi*f*t);im+=a*math.sin(2*math.pi*f*t)
        elif signal=="chirp":
            # Linear instantaneous frequency from -.35fs to +.35fs over record.
            p=2*math.pi*(-.35*j+.35*j*j/count)
            re+=amplitude*math.cos(p);im+=amplitude*math.sin(p)
        elif signal=="am":
            a=amplitude*(.55+.45*math.cos(2*math.pi*(rate/512)*t))
            re+=a*math.cos(phase);im+=a*math.sin(phase)
        elif signal=="fm":
            # d phase/dt gives fc + 0.02fs*cos(2*pi*fs/768*t).
            p=phase+15.36*math.sin(2*math.pi*(rate/768)*t)
            re+=amplitude*math.cos(p);im+=amplitude*math.sin(p)
        elif signal=="bandnoise":
            band_i[j%7]=rng.noise()*amplitude;band_q[j%7]=rng.noise()*amplitude
            re+=sum(weights[k]*band_i[(j-k)%7] for k in range(7))/16
            im+=sum(weights[k]*band_q[(j-k)%7] for k in range(7))/16
        elif signal=="weak-adjacent":
            # Continuous strong neighbour; intermittent weak nearby tone.
            re+=amplitude*math.cos(phase);im+=amplitude*math.sin(phase)
            if active:
                p=phase+2*math.pi*(rate/96)*t
                re+=amplitude*.08*math.cos(p);im+=amplitude*.08*math.sin(p)
        elif signal=="clipping":
            re+=amplitude*2.4*math.cos(phase);im+=amplitude*2.4*math.sin(phase)
        elif signal=="offset":
            # Smooth varying CFO, continuously integrated phase.
            p=phase+12.0*math.sin(2*math.pi*j/count)
            re+=amplitude*math.cos(p);im+=amplitude*math.sin(p)
        elif signal=="quantised":
            re+=amplitude*.1*math.cos(phase);im+=amplitude*.1*math.sin(phase)
        clipped+=int(re<-128 or re>127 or im<-128 or im>127)
        step=8 if signal=="quantised" else 1
        out.extend(struct.pack("bb",quantise(re,step),quantise(im,step)))
    data=bytes(out)
    return data,{"classification":"GENERATED_ANALYTIC_IQ8","generator":"sri-signal-lab/v1",
        "signal":signal,"pairs":count,"sample_rate_hz":rate,"seed":int(seed)&0xffffffff,
        "frequency_hz":frequency_hz,"offset_hz":offset_hz,"event_offset_samples":event_offset,"amplitude_code":amplitude,"noise_scale_code":noise,
        "clipped_pairs":clipped,"input_sha256":hashlib.sha256(data).hexdigest(),
        "truth_intervals":[{"first":str(a),"end_exclusive":str(b),"class":"added_tone"} for a,b in intervals],
        "sample_format":"signed interleaved IQ8","rf_calibrated":False,
        "note":"Truth labels describe generated components. Weak-adjacent may defeat whole-band energy detection."}
