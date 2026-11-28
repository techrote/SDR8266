"""Numerical comparisons with declared units and no hardware interpretation."""
from __future__ import annotations

import math
import numpy as np


def _db_ratio(numerator, denominator):
    if numerator <= 0 or denominator <= 0:
        return None
    return float(20*np.log10(numerator/denominator))


def signal_metrics(reference, reconstructed, sample_rate, fundamental_hz=None, band_hz=None) -> dict:
    """Compare aligned arrays; no implicit delay fitting or gain correction.

    In-band residual power includes distortion and excludes only the DC bin.
    Fundamental/THD use a simultaneous sine/cosine least-squares fit, avoiding
    the fiction that non-bin-centred FFT leakage is harmonic distortion.
    """
    a = np.asarray(reference, dtype=np.float64)
    b = np.asarray(reconstructed, dtype=np.float64)
    if a.ndim != 1 or a.shape != b.shape or not 8 <= a.size <= 8_000_000:
        raise ValueError("metrics require equal bounded vectors of at least eight samples")
    if not np.isfinite(a).all() or not np.isfinite(b).all() or not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("non-finite metric input or invalid sample rate")
    err = b-a
    rms_a = float(np.sqrt(np.mean(a*a)))
    rms_error = float(np.sqrt(np.mean(err*err)))
    result = {
        "samples":int(a.size),"sample_rate_hz":float(sample_rate),
        "alignment":"index-aligned; no delay or gain fitting",
        "reference_rms":rms_a,"reconstructed_rms":float(np.sqrt(np.mean(b*b))),
        "rms_error":rms_error,"peak_error":float(np.max(np.abs(err))),
        "dc_offset":float(np.mean(err)),"snr_db":_db_ratio(rms_a,rms_error),
        "exact_match":bool(np.array_equal(a,b)),
    }
    if band_hz is not None:
        if not math.isfinite(band_hz) or not 0 < band_hz <= sample_rate/2:
            raise ValueError("band_hz must lie in (0, Nyquist]")
        spectrum = np.fft.rfft(err)
        f = np.fft.rfftfreq(a.size, 1/sample_rate)
        weights = np.full(spectrum.size, 2.0)
        weights[0] = 1
        if a.size % 2 == 0:
            weights[-1] = 1
        mask = (f > 0) & (f <= band_hz)
        noise = float(np.sqrt(np.sum(weights[mask]*np.abs(spectrum[mask])**2)/a.size**2))
        result.update({"band_hz":float(band_hz),"in_band_residual_rms":noise,
                       "in_band_residual_includes":"noise + distortion; DC excluded"})
    if fundamental_hz is not None:
        if not math.isfinite(fundamental_hz) or not 0 < fundamental_hz < sample_rate/2:
            raise ValueError("fundamental_hz must lie below Nyquist")
        if a.size*fundamental_hz/sample_rate < 3:
            raise ValueError("at least three fundamental cycles required for distortion fit")
        # Fit a bounded, contiguous aperture. Subsampling without an explicit
        # antialias filter would turn high harmonics into misleading THD.
        fit_count = min(a.size,131072)
        if fit_count*fundamental_hz/sample_rate < 3:
            raise ValueError("bounded harmonic-fit aperture needs three cycles")
        t = np.arange(fit_count,dtype=np.float64)/sample_rate
        max_h = min(7, int(np.nextafter(sample_rate/2,0)/fundamental_hz))
        columns = [np.ones(t.size)]
        for h in range(1,max_h+1):
            columns.extend([np.sin(2*np.pi*fundamental_hz*h*t),np.cos(2*np.pi*fundamental_hz*h*t)])
        basis = np.column_stack(columns)
        ca = np.linalg.lstsq(basis,a[:fit_count],rcond=None)[0]
        cb = np.linalg.lstsq(basis,b[:fit_count],rcond=None)[0]
        aa, ab = float(np.hypot(ca[1],ca[2])), float(np.hypot(cb[1],cb[2]))
        phase = math.atan2(cb[2],cb[1])-math.atan2(ca[2],ca[1])
        phase = (phase+math.pi)%(2*math.pi)-math.pi
        harmonics = [float(np.hypot(cb[2*h-1],cb[2*h])) for h in range(2,max_h+1)]
        thd = float(np.sqrt(np.sum(np.square(harmonics)))/ab) if ab > 0 and harmonics else None
        result.update({"fundamental_hz":float(fundamental_hz),"fundamental_reference_amplitude":aa,
                       "fundamental_output_amplitude":ab,"gain":ab/aa if aa>0 else None,
                       "gain_db":_db_ratio(ab,aa),"phase_error_degrees":math.degrees(phase),
                       "harmonic_amplitudes":harmonics,"harmonic_orders":list(range(2,max_h+1)),"thd_ratio":thd,
                       "thd_db":None if thd is None or thd<=0 else float(20*np.log10(thd)),
                       "harmonic_fit_samples":int(fit_count),"harmonic_fit_sample_stride":1})
    return result


def image_metrics(reference, reconstructed) -> dict:
    a,b = np.asarray(reference,dtype=np.float64),np.asarray(reconstructed,dtype=np.float64)
    if a.shape != b.shape or a.ndim not in (2,3) or not 0 < a.size <= 320*240*3 or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("invalid aligned images")
    err = b-a
    rmse = float(np.sqrt(np.mean(err*err)))
    return {"rmse_lsb":rmse,"max_error_lsb":float(np.max(np.abs(err))),
            "mean_error_lsb":float(np.mean(err)),"psnr_db":_db_ratio(255,rmse),
            "exact_match":bool(np.array_equal(a,b)),"pixels":int(a.shape[0]*a.shape[1])}
