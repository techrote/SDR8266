"""Offline PAL chrominance primitives and deliberately nonstandard colour models.

PAL line specimens implement the nominal subcarrier, continuous rational phase,
line-alternating V and swinging burst. They do not implement or certify a full
eight-field burst-blanking sequence, analogue filtering or a receiver PLL.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .encoders import encode_levels, unpack_bits

PAL_SUBCARRIER_HZ = 4_433_618.75
PALETTES = ("grayscale", "phosphor", "ember", "ice")


def apply_palette(gray, name="phosphor") -> np.ndarray:
    a = np.asarray(gray)
    if a.dtype != np.uint8 or a.ndim != 2 or a.size > 320*240 or name not in PALETTES:
        raise ValueError("uint8 monochrome frame and known host palette required")
    q = a.astype(np.float64)/255
    if name == "grayscale":
        rgb = np.stack((q,q,q),axis=-1)
    elif name == "phosphor":
        rgb = np.stack((0.2*q*q,q,0.4*q*q),axis=-1)
    elif name == "ember":
        rgb = np.stack((np.minimum(q*1.8,1),q*q,q**4*0.65),axis=-1)
    else:
        rgb = np.stack((q*q*0.5,q**1.5,q),axis=-1)
    return np.rint(rgb*255).astype(np.uint8)


def pal_phase(sample_indices, sample_rate, start_sample=0) -> np.ndarray:
    """Exact rational cycle remainder, then floating radians; no per-line reset."""
    if isinstance(sample_rate,bool) or not isinstance(sample_rate,int) or not 10_000_000 <= sample_rate <= 160_000_000:
        raise ValueError("PAL chroma model clock must be integer 10..160 MHz")
    indices = np.asarray(sample_indices)
    if indices.ndim != 1 or indices.size > 8_000_000 or not np.issubdtype(indices.dtype,np.integer) or np.any(indices<0):
        raise ValueError("bounded nonnegative integer sample indices required")
    if isinstance(start_sample,bool) or not isinstance(start_sample,int) or not 0 <= start_sample <= 10**15:
        raise ValueError("invalid continuous phase origin")
    # fsc = 17,734,475/4 Hz. Reducing indices first prevents integer overflow.
    denominator = 4*sample_rate
    # Cast before modular arithmetic: NumPy2 refuses a large Python modulus
    # against narrow integer arrays, even when every index is small and valid.
    reduced = indices.astype(np.uint64)%np.uint64(denominator)
    residues = ((reduced+np.uint64(start_sample%denominator))%np.uint64(denominator))*np.uint64(17_734_475)%np.uint64(denominator)
    return residues.astype(np.float64)*(2*np.pi/denominator)


def pal_colour_framing() -> dict:
    return {"line_hz":15625,"field_hz":50,"frame_hz":25,"subcarrier_hz":PAL_SUBCARRIER_HZ,
            "subcarrier_cycles_per_line":1135/4+1/625,
            "subcarrier_cycles_per_frame":177344.75,
            "phase_advance_per_frame_degrees":270.0,"colour_fields_to_repeat":8,
            "repeat_seconds":0.16,"model_origin":"arbitrary rational phase, not certified field-I epoch",
            "full_burst_blanking_sequence":"NOT IMPLEMENTED in colour-line primitive"}


def colour_bars(width=8) -> np.ndarray:
    if not isinstance(width,int) or not 1 <= width <= 320:
        raise ValueError("width1..320 required")
    bars = np.array([[1,1,1],[1,1,0],[0,1,1],[0,1,0],[1,0,1],[1,0,0],[0,0,1],[0,0,0]],dtype=float)*0.75
    return np.rint(bars[np.arange(width)*8//width]*255).astype(np.uint8)


@dataclass
class ColourLine:
    packed: np.ndarray
    bit_count: int
    sample_rate: int
    source: np.ndarray
    levels: np.ndarray
    metadata: dict


def _line_parameters(sample_rate,line_index,frame_index,mode):
    if mode not in ("pal","tal-phase"):
        raise ValueError("unknown colour line mode")
    if isinstance(sample_rate,bool) or not isinstance(sample_rate,int) or not 10_000_000 <= sample_rate <= 160_000_000:
        raise ValueError("colour-line bit clock must be10..160MHz")
    if isinstance(line_index,bool) or isinstance(frame_index,bool) or not isinstance(line_index,int) or not 0 <= line_index < 625 or not isinstance(frame_index,int) or not 0 <= frame_index <= 1_000_000:
        raise ValueError("invalid frame/line origin")
    n = int(round(sample_rate*64e-6))
    if abs(n-sample_rate*64e-6)>1e-7:
        raise ValueError("colour line must contain an integer number of samples")
    start = (frame_index*625+line_index)*n
    if mode == "pal":
        phase = pal_phase(np.arange(n,dtype=np.int64),sample_rate,start)
        v_sign = 1 if (frame_index*625+line_index)%2==0 else -1
    else:
        phase = 2*np.pi*((np.arange(n)+start)%sample_rate)*1_000_000/sample_rate
        v_sign = 1
    return n,phase,v_sign


def generate_colour_line(rgb=None,sample_rate=80_000_000,line_index=23,frame_index=0,
                         encoder="sigma-delta",mode="pal",word_bits=8) -> ColourLine:
    n,phase,v_sign = _line_parameters(sample_rate,line_index,frame_index,mode)
    rgb = colour_bars() if rgb is None else np.asarray(rgb)
    if rgb.dtype != np.uint8 or rgb.ndim != 2 or rgb.shape[1]!=3 or not 1 <= rgb.shape[0] <= 320:
        raise ValueError("source must be uint8[width,3]")
    values = rgb.astype(float)/255
    y = values @ np.array([0.299,0.587,0.114])
    u = 0.493*(values[:,2]-y)
    v = 0.877*(values[:,0]-y)
    a,b = int(round(10.5e-6*sample_rate)),int(round(62.5e-6*sample_rate))
    columns = np.arange(b-a)*len(rgb)//(b-a)
    # Uniform scaling retains PAL sync:luma and burst:luma ratios and reserves
    # headroom for chrominance. Units remain normalized digital duty fraction.
    blank,luma_scale = 0.24,0.56
    output = np.full(n,blank)
    output[:int(round(4.7e-6*sample_rate))] = 0
    output[a:b] = blank+luma_scale*(y[columns]+u[columns]*np.sin(phase[a:b])+v_sign*v[columns]*np.cos(phase[a:b]))
    burst_start = int(round(5.6e-6*sample_rate))
    f = PAL_SUBCARRIER_HZ if mode=="pal" else 1_000_000
    burst_end = burst_start+int(round(10/f*sample_rate)) if mode=="pal" else int(round(9.5e-6*sample_rate))
    burst_end = min(burst_end,a)
    if mode=="pal":
        burst = 0.12*(-np.sin(phase[burst_start:burst_end])+v_sign*np.cos(phase[burst_start:burst_end]))/np.sqrt(2)
    else:
        burst = 0.12*np.cos(phase[burst_start:burst_end])
    output[burst_start:burst_end] += burst
    if np.any(output<0) or np.any(output>1):
        raise ValueError("colour waveform exceeds reserved digital headroom")
    packed = encode_levels(output,encoder,word_bits)
    return ColourLine(packed,n,sample_rate,rgb.copy(),output,{
        "schema":"bytebang.chroma-line/1","evidence_class":"MODELLED","mode":mode,"encoder":encoder,
        "line_index_zero_based":line_index,"frame_index":frame_index,"sample_rate":sample_rate,
        "bit_count":n,"subcarrier_hz":f,"blanking_level":blank,"luminance_scale":luma_scale,
        "burst_start_sample":burst_start,"burst_end_sample":burst_end,"v_sign":v_sign,
        "phase_origin_sample":(frame_index*625+line_index)*n,
        "pal_framing_relationship":pal_colour_framing() if mode=="pal" else None,
        "qualification_scope":"single digital chrominance line; full colour framing NOT IMPLEMENTED",
        "physical_chroma":"NOT RUN","receiver_colour":"NOT RUN"})


def decode_colour_line(packed,sample_rate,bit_count=None,width=8,line_index=23,frame_index=0,
                       mode="pal",return_diagnostics=False):
    """Fit burst phase then independent per-pixel DC/sine/cosine coefficients.

    This analytic decoder has known nominal carrier and line parity. It is an
    independent amplitude/phase oracle, not a demonstrated acquisition PLL.
    """
    n,nominal,v_sign = _line_parameters(sample_rate,line_index,frame_index,mode)
    bits = unpack_bits(packed,bit_count)
    if bits.size!=n or not isinstance(width,int) or not 1 <= width <= 320:
        raise ValueError("one full line and bounded pixel width required")
    start = int(round(5.6e-6*sample_rate))
    end = start+int(round(10/PAL_SUBCARRIER_HZ*sample_rate)) if mode=="pal" else int(round(9.5e-6*sample_rate))
    basis = np.column_stack((np.ones(end-start),np.sin(nominal[start:end]),np.cos(nominal[start:end])))
    coeff = np.linalg.lstsq(basis,bits[start:end].astype(float),rcond=None)[0]
    magnitude = float(np.hypot(coeff[1],coeff[2]))
    if magnitude<0.02:
        raise ValueError("colour burst not acquired")
    observed_angle = math.atan2(coeff[2],coeff[1])
    expected_angle = math.atan2(v_sign,-1) if mode=="pal" else math.pi/2
    offset = (observed_angle-expected_angle+math.pi)%(2*math.pi)-math.pi
    phase = nominal+offset
    a,b = int(round(10.5e-6*sample_rate)),int(round(62.5e-6*sample_rate))
    edges = a+np.floor(np.arange(width+1)*(b-a)/width).astype(int)
    values = np.empty((width,3))
    for x in range(width):
        lo,hi = edges[x],edges[x+1]
        if hi-lo < 8 or (hi-lo)*((PAL_SUBCARRIER_HZ if mode=="pal" else 1e6)/sample_rate)<1:
            raise ValueError("colour pixels must span at least one carrier cycle and eight bits")
        model = np.column_stack((np.ones(hi-lo),np.sin(phase[lo:hi]),np.cos(phase[lo:hi])))
        c = np.linalg.lstsq(model,bits[lo:hi].astype(float),rcond=None)[0]
        y = (c[0]-0.24)/0.56
        u,v = c[1]/0.56,c[2]/(0.56*v_sign)
        blue = y+u/0.493
        red = y+v/0.877
        green = (y-0.299*red-0.114*blue)/0.587
        values[x] = red,green,blue
    result = np.clip(np.rint(values*255),0,255).astype(np.uint8)
    diagnostics = {"burst_amplitude":magnitude,"phase_offset_degrees":math.degrees(offset),
                   "oracle":"known-frequency, known-parity least-squares burst and pixel fit",
                   "acquisition_pll":"NOT IMPLEMENTED","evidence_class":"MODELLED"}
    return (result,diagnostics) if return_diagnostics else result


def encode_phase_palette(indices,samples_per_symbol=64,sample_rate=20_000_000,subcarrier_hz=1_250_000):
    a = np.asarray(indices)
    if a.ndim!=1 or not 1 <= a.size <= 4096 or not np.issubdtype(a.dtype,np.integer) or np.any(a<0) or np.any(a>7):
        raise ValueError("one to4096 three-bit palette indices required")
    if isinstance(samples_per_symbol,bool) or not isinstance(samples_per_symbol,int) or not 16 <= samples_per_symbol <= 256 or not math.isfinite(sample_rate) or not 1 <= sample_rate <= 160_000_000 or not math.isfinite(subcarrier_hz) or not 0 < subcarrier_hz < sample_rate/2:
        raise ValueError("invalid phase-palette timing")
    if samples_per_symbol*subcarrier_hz/sample_rate<2:
        raise ValueError("at least two carrier cycles per palette symbol")
    t = np.arange(a.size*samples_per_symbol)
    return 0.5+0.3*np.cos(2*np.pi*subcarrier_hz*t/sample_rate+np.repeat(a,samples_per_symbol)*np.pi/4)


def decode_phase_palette(levels,samples_per_symbol=64,sample_rate=20_000_000,subcarrier_hz=1_250_000):
    a = np.asarray(levels,dtype=float)
    if isinstance(samples_per_symbol,bool) or not isinstance(samples_per_symbol,int) or not 16 <= samples_per_symbol <= 256 or not math.isfinite(sample_rate) or not 1 <= sample_rate <= 160_000_000 or not math.isfinite(subcarrier_hz) or not 0 < subcarrier_hz < sample_rate/2:
        raise ValueError("invalid phase-palette timing")
    if samples_per_symbol*subcarrier_hz/sample_rate<2:
        raise ValueError("at least two carrier cycles per palette symbol")
    if a.ndim!=1 or a.size%samples_per_symbol or not 0 < a.size <= 4096*256 or not np.isfinite(a).all():
        raise ValueError("invalid phase-palette samples")
    output = []
    for k in range(a.size//samples_per_symbol):
        idx = np.arange(k*samples_per_symbol,(k+1)*samples_per_symbol)
        phase = 2*np.pi*subcarrier_hz*idx/sample_rate
        model = np.column_stack((np.ones(samples_per_symbol),np.cos(phase),np.sin(phase)))
        c = np.linalg.lstsq(model,a[idx],rcond=None)[0]
        angle = math.atan2(-c[2],c[1])
        output.append(round(angle/(np.pi/4))%8)
    return np.array(output,dtype=np.uint8)


def encode_line_sequential(rgb):
    a = np.asarray(rgb)
    if a.dtype!=np.uint8 or a.ndim!=3 or a.shape[2]!=3 or a.shape[0]>240 or a.shape[1]>320 or not a.size:
        raise ValueError("bounded RGB raster required")
    return a.transpose(0,2,1).reshape(a.shape[0]*3,a.shape[1]).copy()


def decode_line_sequential(lines):
    a = np.asarray(lines)
    if a.dtype!=np.uint8 or a.ndim!=2 or a.shape[0]%3 or not a.size or a.shape[0]>720 or a.shape[1]>320:
        raise ValueError("complete R/G/B line triplets required")
    return a.reshape(a.shape[0]//3,3,a.shape[1]).transpose(0,2,1).copy()


def artifact_colour_model(pattern,sample_rate=20_000_000,subcarrier_hz=PAL_SUBCARRIER_HZ):
    """Predicted quadrature response of a high-frequency monochrome pattern.

    Returns a scalar chroma response; no claim that any physical television has
    this decoder or will display this hue. The input is not chroma-labelled.
    """
    a = np.asarray(pattern,dtype=float)
    if a.ndim!=1 or not 32 <= a.size <= 262144 or not np.isfinite(a).all() or not 0 < subcarrier_hz < sample_rate/2:
        raise ValueError("invalid artifact-colour model")
    t = np.arange(a.size)/sample_rate
    basis = np.column_stack((np.ones(a.size),np.sin(2*np.pi*subcarrier_hz*t),np.cos(2*np.pi*subcarrier_hz*t)))
    c = np.linalg.lstsq(basis,a,rcond=None)[0]
    return {"mean_luminance":float(c[0]),"predicted_u":float(c[1]),"predicted_v":float(c[2]),
            "predicted_chroma_amplitude":float(np.hypot(c[1],c[2])),
            "evidence_class":"MODELLED","physical_artifact_colour":"NOT RUN"}
