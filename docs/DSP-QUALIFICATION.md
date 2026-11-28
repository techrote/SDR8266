# Independent DSP impairment qualification

## Scope

This qualification runs on the host and uses synthetic data only. AM, NFM, USB, LSB and keyed CW sources are built from direct equations or exact complex tones, independently of the project fixture and modulator functions. The default case uses 24 kHz complex samples, one second per source and deterministic seed 8266.

The test passes independent audio references through the existing demodulators. It records waveform correlation, best-fit-gain SNR, filter delay, sideband ratio, and effects from known impairments. The SNR is measured after a fitted gain, so it does not validate absolute audio level.

## Reproduction

From the repository root, run:

    .\.venv\Scripts\python.exe tools/qualify_dsp_impairments.py
    .\.venv\Scripts\python.exe -m unittest tests.test_dsp_impairments -v

The command writes the machine-readable [qualification receipt](../evidence/dsp/impairment-qualification.json), five independent CF32 sources, five oracle WAV files and five recovered WAV files under research/fixtures/dsp-independent. Raw artifacts and sidecars are SHA-256 recorded in the receipt. The host workflow reruns the same qualification into its downloadable dist artifact.

## Inputs and impairments

The common original audio reference contains 600 Hz and 1,400 Hz tones. AM uses a 1.0 carrier and 0.7 modulation index. NFM instantaneous frequency deviation is 1,200 Hz times the reference audio. USB and LSB use exact complex tones with the phases needed to reproduce the real audio; CW uses a deterministic 100 ms keyed envelope and 700 Hz beat.

Each mode includes an ideal case, seeded 30 dB AWGN, a known +37 Hz carrier offset with the same known correction applied at demodulation, an independent symmetric 8-bit I/Q quantizer, component clipping at 0.65, a 3 rad phase discontinuity and a 64-sample zero-filled gap. The DC/IQ case injects a 0.08 + j0.05 offset plus 2.5% gain and 2 degree phase imbalance, then applies whole-record complex-mean subtraction. The I/Q imbalance is intentionally left uncorrected.

## Recovery gates

The recovery thresholds are correlation at least 0.98 and gain-fitted audio SNR at least 20 dB. All 23 gated cases passed. Their per-mode worst cases were:

| Mode | Gated cases | Minimum correlation | Minimum gain-fitted SNR |
|---|---:|---:|---:|
| AM | 4 | 0.999478 | 29.81 dB |
| NFM | 4 | 0.999748 | 32.97 dB |
| USB | 5 | 0.999912 | 37.54 dB |
| LSB | 5 | 0.999911 | 37.50 dB |
| CW | 5 | 0.999438 | 29.48 dB |

The DC-offset correction case is gated for USB, LSB and CW. It is measurement-only for zero-IF AM and NFM because whole-record mean subtraction removes part of their valid carrier energy along with an injected DC offset. For AM the resulting correlation is 0.00050 and SNR is −66.05 dB; for NFM correlation is 0.94213 and SNR is 8.98 dB. These observations show why generic mean subtraction is not a safe universal correction before demodulation when the wanted signal itself has a coherent DC component.

The exact analytic USB and LSB fixtures produce an opposite-sideband/desired ratio near −257.46 dBc in double-precision host computation. This is a mathematical oracle leakage floor, not physical image rejection.

## Measurement-only cases

Clipping, phase discontinuity and missing-sample results are recorded without a recovery threshold. The largest visible degradations include AM clipping (0.645 correlation, −1.47 dB SNR), USB/LSB after a 3 rad phase jump (about 0.044 correlation, −27.2 dB SNR), and NFM clipping (0.988 correlation, 16.20 dB SNR). Gap metrics exclude the gap and nearby causal-filter transient; they characterize retained audio away from the outage, not gap repair or concealment.

The report's overall PASS means only that the 23 specified recovery gates passed and that all measurement-only cases were classified and retained. It does not claim every impairment can be repaired.

## Qualification limits

No board, radio, RF stimulus, third-party signal or over-the-air transmission was used. The known CFO correction is not a blind carrier estimator. This report does not qualify physical receiver performance, RF amplitude, calibration, ESP8266 embedded demodulation, fixed-point DSP, continuous streaming or real-time audio latency. The separately retained [ESP8266 FIR cost comparison](COMPUTE-PHYSICAL-TEST.md) measures only a small embedded FIR kernel.
