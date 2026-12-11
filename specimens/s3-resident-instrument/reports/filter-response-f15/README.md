# Filter selection from actual production coefficients

This retained laboratory is **native numerical evidence**, bound to clean source
[`f15f518a78e121d7b95cabfe90a76232ff0d1a7c`](https://github.com/techrote/SDR8266/tree/f15f518a78e121d7b95cabfe90a76232ff0d1a7c)
and tree `beb68c3b8f0f0d2698427bc43b4edc3cd1ee5e18`. It does not execute the ESP32-S3 or qualify RF
rejection, sensitivity, calibration, acquisition fidelity or sustained rates.
The source is the specialist DSP checkpoint; the cumulative instrument imports
these production kernels without duplicating their coefficient initializer.

Open [the self-contained report page](report.html) with the adjacent figures,
or inspect [the complete metric and receipt JSON](report.json). The numerical
exporter executable is intentionally retained in hosted CI artifacts rather
than this source-data directory. Its SHA-256, exact compiler command/version,
coefficient export hash and source hashes are in the receipt. The published
workflow for this source is [48706200052](https://github.com/techrote/SDR8266/actions/runs/48706200052).

## What the comparison supports

The 4×4 and 4×8 cascades offer materially stronger sampled rejection at the
new output Nyquist boundary than the retained 129-tap direct D16 and D32
alternatives. They preserve a narrow pass region with less than 0.01 dB ripple
in this finite coefficient calculation. The direct D16 and D32 alternatives
remain visible because their lower algebraic FIR count comes with weaker
rejection. A runtime choice still requires target timing and actual receiver
qualification.

| Float candidate | Total D | Stage taps | Delay at nominal Fs (ms) | Kernel workspace (B) | Pass ripple (dB) | Worst sampled stop (dB) | Complex FIR MAC/input |
|---|---:|---|---:|---:|---:|---:|---:|
| single-8 | 8 | 129 | 0.512 | 1568 | 0.00823 | -47.057 | 16.125 |
| single-16 | 16 | 129 | 0.512 | 1568 | 0.04493 | -17.526 | 8.0625 |
| single-32 | 32 | 129 | 0.512 | 1568 | 1.14518 | -10.614 | 4.03125 |
| cascade-4x4 | 16 | 33/65 | 1.152 | 1216 | 0.00874 | -46.310 | 12.3125 |
| cascade-4x8 | 32 | 33/129 | 2.176 | 1984 | 0.00869 | -47.061 | 12.2812 |
| cascade-4x4x4 | 64 | 33/33/65 | 4.736 | 1632 | 0.00889 | -46.311 | 11.3281 |

The nominal input rate is 125,000 complex samples/s. The pass evaluation
region is |f| ≤ 0.2/D; the sampled stop region is 0.5/D ≤ |f| ≤ 0.5, where f is
in cycles per original input sample. The default 131,072-point periodic grid
has 65,537 nonnegative frequencies, spaced approximately 0.953674 Hz at this
nominal rate. A reported maximum is a finite-grid maximum, not a proof of the
continuous-frequency supremum.

Q15 rows and curves use the actual integer coefficients divided by 32,768.
They model **coefficient quantization only**. Stage-output rounding, internal
integer headroom, saturation, NCO recurrence, sample partitioning and weak
signals beside stronger blockers are qualified separately by the streaming
C tests. In this grid the Q15 D8 and 4×8 cascades have approximately 0.55 dB
less attenuation at the Nyquist boundary than their float coefficient forms;
this is visible and retained, not averaged away.

The listed workspace is the production initializer's caller-storage request,
excluding state, queues, transport, task stacks and library allocations.
`native_state_bytes` in the machine-readable report describes this host ABI,
not the ESP32-S3 ABI. FIR MAC/input counts exclude NCO and all service costs;
the symmetric kernels are separate selectable implementations, and a smaller
coefficient count alone does not prove fewer S3 instructions or lower latency.

## Independent construction and checks

The finite native exporter calls `sri_channel_init` or `sri_multistage_init`
for twelve float/Q15 candidates. Python reads those coefficients and performs
four different checks:

- Independent double Hamming/sinc prototype: 1,556 coefficient comparisons,
  maximum absolute error 8.32975663445e-09.
- Independent half-away integer quantization and DC correction: 778 exact
  Q15 coefficient comparisons.
- Direct complex-polynomial evaluation at 2,458 deterministic holdout and
  boundary-adjacent points: maximum complex error
  6.12724502819e-15.
- Upsampled-stage composite impulse response versus the folded stage product:
  786,444 grid comparisons, maximum complex error
  5.97873396028e-16.

For stages with preceding decimation product P, the stage sees input
frequency P·f modulo one cycle/sample. Evaluating every stage at f without
this factor would hide alias images. The independently convolved composite
impulse uses each stage's coefficients upsampled by P, providing a separate
construction of the same linear response. Group delay and compensated phase
also agree; maximum pass-region phase error is
2.32216138501e-15 radians.

The plotted full band uses a smaller display subsample; metric maxima use
the full dense grid. `response-sampled.csv` contains 1,025 presentation rows,
not the entire 65,537-point measurement grid. Re-running the tool reconstructs
the full grid from `coefficients.json` and production sources.

## Figures and reproduction

![Near-channel coefficient response comparison](filter-near-channel.svg)

![Full input band with folded multistage images](filter-full-input-band.svg)

From a clean checkout of the pinned source, with a native C compiler:

```sh
python -m pip install -r specimens/s3-resident-instrument/filter-report-requirements.txt
python tools/s3_resident_filter_report.py --require-clean --output /tmp/sri-filter-report
```

On Windows use an MSVC Developer Command Prompt and a suitable Windows
output path. `--no-plots` skips Matplotlib output; the numerical checks still
run with NumPy. Native DSP tests and target diagnostics remain the authority
for streamed arithmetic and future device measurements. This figure laboratory
adds no firmware dependency or second production FFT.
