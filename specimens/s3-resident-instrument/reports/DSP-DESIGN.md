# Resident DSP candidate design and qualification

Disposition: experimental / Draft / HOLD. No target execution or RF performance is asserted by this report.

## Implemented workloads

The spectrum consumes contiguous signed IQ8 and retains a bounded ring. Configuration selects 64, 128, 256, 512, 1024 or 2048 complex samples; any hop from 1 through N; and 1 through 1024 windows per arithmetic mean. A periodic Hann or rectangular window is generated once. The portable radix-2 FFT also generates its twiddles once. An external ESP-DSP backend receives one aligned, windowed complex array and replaces the portable FFT, so production does not compute both backends.

Each reported power is squared coherent complex amplitude after IQ8 division by 128. Bins remain unshifted. These values are not PSD or calibrated RF power. Periodic Hann ENBW is 1.5 bins; rectangular ENBW is 1 bin. Summing coherent-normalized powers does not by itself produce calibrated RF energy. Compact U8 uses the predecessor's -100 through +4 dB interval.

The channel kernel translates frequency once using a 32-bit phase accumulator and float oscillator recurrence reanchored every 512 inputs. Its tuning resolution is sample_rate/2^32 Hz. Absolute input indices anchor phase; partitions do not reset it. FIR work occurs only at emitted decimated samples. Float and Q15 paths are separate. Q15 mixer/FIR state uses int32 headroom and int64 accumulation; conversion to bounded IQ16 is explicit and counts clipped components. Optional envelope and adjacent-sample FM discrimination operate on final selected-channel outputs.

The multistage kernel translates only in the first stage. Subsequent FIR stages preserve float or Q15 headroom and do not requantize to IQ8. Delay and output stride are expressed in original input samples. Per-input decimation uses bounded unsigned phase counters, avoiding runtime 64-bit modulus on LX7.

## Selected and retained filter alternatives

The independent response oracle evaluates the entire original Nyquist interval, including images introduced by every decimation stage. These are mathematical responses of the designed FIRs; native tests separately compare actual streamed C outputs with independent whole-record double convolution.

| Candidate | Taps | Complex FIR MACs per original input | F32 workspace bytes | Original-sample group delay | Worst stop response |
|---|---|---:|---:|---:|---:|
| Single 4 | 65 | 16.25 | 800 | 32 | -46.32 dB |
| Single 8 | 129 | 16.125 | 1568 | 64 | -47.06 dB |
| Single 16, retained weak alternative | 129 | 8.0625 | 1568 | 64 | -17.53 dB |
| 4 × 4 | 33, 65 | 12.3125 | 1216 | 144 | -46.31 dB |
| 4 × 8 | 33, 129 | 12.28125 | 1984 | 272 | -47.06 dB |
| 4 × 4 × 4 | 33, 33, 65 | 11.328125 | 1632 | 592 | -46.31 dB |

The default cutoff is 0.4/D cycles per stage-input sample. Pass response at 0.2/total_D is within 0.005 dB for the selected multistage alternatives. MAC counts exclude NCO, state movement, output conversion and demodulation and must not be turned into target timing estimates. Smaller single-stage tap budgets at high decimation ratios lose alias rejection; extra buffering does not repair that loss.

## Numerical evidence

At source [5597839d](https://github.com/techrote/SDR8266/commit/5597839d66242c8cf0c49b3e99ea54f114002fcc), [native run 48686404791](https://github.com/techrote/SDR8266/actions/runs/48686404791) passed Linux ASan/UBSan and Windows MSVC:

- 33,408 independent full-bin DFT comparisons, worst absolute power error 7.77490152259e-08.
- 11,088 independent NCO/FIR output comparisons, worst float error 9.16339384e-06 and Q15 error 0.000415171989 in normalized component units.
- Fourteen exact partition comparisons and adversarial metadata, index-overflow, end-of-epoch, backend-failure and sink-refusal cases.

At source [a42709fa](https://github.com/techrote/SDR8266/commit/a42709faeb7990637c6a52f53e6f12506d80516a), [multistage run 48687216055](https://github.com/techrote/SDR8266/actions/runs/48687216055) passed both platforms:

- 5,058 independently convolved multistage outputs, worst float error 8.75004321e-06 and Q15 error 0.000158188077.
- Six exact partition comparisons, including initial indices near UINT64_MAX, explicit reset, generation mismatch and export refusal.

These counts are deterministic native test populations, not physical sample captures. Later source changes require their own exact-source CI receipts. Test code prints machine-readable results; the DSP-specific workflow preserves executable and JSON artifacts.

## Memory and backend identity

Portable spectrum workspace is 23*N bytes (1472 through 47,104 B). An external FFT backend omits the portable twiddle allocation, reducing that workspace to 19*N bytes (1216 through 38,912 B). These figures exclude the state object, caller queue, task stacks and ESP-DSP's own tables.

The pinned [ESP-DSP initialization source](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_fc32_ansi.c) uses a static S3 table for transforms up to 1024, dynamically allocates an aligned table above that, and allocates a bit-reversal RAM table. Initialization may allocate one resource before another fails. Our adapter rejects an already-initialized process-global table and releases resources from its own failed attempt. Initialization/deinitialization must occur with DSP tasks stopped.

The pinned [selection header](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/include/dsps_fft2r.h) selects AES3 under CONFIG_DSP_OPTIMIZED on the S3. The [actual AES3 assembly](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_fc32_aes3_.S) uses paired floating loads/stores and scalar mul.s/madd.s arithmetic. It is described as an S3-specific optimized FFT, not as a blanket SIMD floating-point kernel. An ELF symbol alone does not prove target runtime timing or numerical correctness.

## AM/FM interpretation experiment

The generated population combines a 200 Hz baseband offset, 300 Hz FM deviation at 25 Hz, and 25% AM at 50 Hz before IQ8 quantization. The test compares C results both with a double-precision filtered-IQ oracle and with the original analytic envelope/phase. Sweeping cutoff demonstrates the tradeoff: narrower filtering can reduce FM discriminator noise while also attenuating the amplitude envelope.

The test deliberately retains the narrowest filter's amplitude distortion. None of these generated results establish receiver waveform fidelity, RF sensitivity, or calibrated frequency accuracy.

## Native timing laboratory

bench_dsp.c runs finite per-block measurements at nominal workload labels 32/64/125/250/500 kcomplex/s, with percentile and maximum costs, actual produced payload counts and workspace requirements. Those rate labels do not pace or emulate physical acquisition. Every row is marked native-host-timing-not-S3. Compact-code and IQ16 output conversion occur inside measured callbacks. Raw-reference bytes are 2 per input complex IQ8 sample; channelized IQ16 bytes are 4 per emitted complex sample. Framing overhead is excluded and must be added by the integrated wire benchmark.

The predecessor-FFT-only comparison excludes compression and resident averaging, which is stated in its profile name. It is useful for diagnosing coefficient-generation cost but is not a matched complete-instrument benchmark. Target service feasibility, cross-core contention and SRAM/PSRAM peaks remain for the finite local target instrument.

## Selectable symmetric FIR evaluation

The direct F32 and Q15 enum values remain 0 and 1. Values 2 and 3 explicitly
select symmetric F32 and Q15 evaluation. The alternatives retain the same
history, filter warmup, sample indices, group delays and workspace sizes. They
pair mirrored history samples under identical coefficients, reducing a
129-coefficient complex FIR from 258 real multiplies to 130. Extra additions
and reverse ring traversal remain; operation counts are not target timing.

The production Q15 pair is widened before addition, so even extreme int32
history values cannot overflow a 32-bit addition. Float accumulation order
changes. At source
[`4f60b098`](https://github.com/techrote/SDR8266/commit/4f60b0985d8f44a646c2ce8205aa091b4a69e459),
[native run 48694834218](https://github.com/techrote/SDR8266/actions/runs/48694834218)
passed both hosted platforms. Independent tests expanded to 22,176 channel
and 10,116 multistage reference outputs. The additional matched-path gate
covered 24 generated production cases, 11,106 exactly matching Q15 components,
a maximum float component difference of 4.17232513428e-07, and all 129 ring
positions with extreme int32 input history. Direct evaluation remains the
default until measured S3 costs justify a change. A later cache moves FM's
radians-to-hertz scale into initialization; its motivation and original
compiled evidence are in [COMPILED-DSP-F926.md](COMPILED-DSP-F926.md).
The later [f34 compiled inspection](COMPILED-DSP-F34.md) confirms removal of
per-output double division, but finds no reduction in integer multiply
instruction count for the general wide Q15 symmetric pair. Algebraic
coefficient counts must not be confused with compiled instruction counts.

## Bin-resolved spectral measurements

`sri_measurements` consumes the spectrum's existing normalized power array;
it does not allocate memory or perform another transform. A region is a
contiguous selection in FFT-shifted order. The frequency selector includes
bin centers in `[low_hz, high_hz)`. Full-band selection is the default supported
geometry. Two float passes use compensated sums for raw band power, power
above an explicit scalar noise floor, centroid and variance. Peak frequency
is a bin center; centroid is an excess-power-weighted relative baseband
frequency, not a calibrated oscillator or receiver-frequency measurement.

Occupied intervals are **equal-tailed power intervals**, typically 90% or
99%. They are not shortest possible occupied intervals. Their reported
low/high frequencies are bin centers, and width includes both endpoint bins:
`(last_bin - first_bin + 1) * sample_rate / fft_size`. Thus a single-bin
population has one-bin width. A bin-centered Hann-windowed tone normally
spans three bins at these fractions; window broadening is part of the
observation. Noise-floor subtraction, FFT size, averaging and the selected
region all affect these measurements.

The measurement is linear in shifted frequency. A signal that wraps across
the Nyquist seam can have a misleading linear centroid and a full-span
interval. `spans_nyquist_seam` flags an interval touching both end bins;
callers should request separate regions instead of reporting a circular
center or bandwidth. Quiet bands return `signal_present=false`. Invalid
selected powers, invalid geometry and arithmetic overflow are refused with
a zeroed output.

The independent test compares float measurements with double-precision
distribution calculations, validates exact bin selection, and feeds actual
production FFT results from quantized analytic tones. The weak/strong
example uses amplitudes 6 and 100 codes: full-band centroid is dominated by
the stronger tone, while selecting the weak tone's region recovers its
local center. The tests retain the Nyquist-seam limitation explicitly.
Host benchmarks compare cached spectra with and without the measurement
callback; the finite target diagnostic also times the helper on the same
retained power arrays. Target results require local execution.

## Finite target numerical and demodulation gates

The target FFT comparison uses the same absolute power-error limit, 2e-6,
as the native independent DFT gate and prints that limit alongside observed
errors. Its all-bin portable/ESP-DSP comparison is supplemented by selected
independent double-DFT bins; production profiles still execute one FFT backend.

The diagnostic also exercises envelope and FM processing, which ordinary
IQ16 export intentionally skips. Eight additional finite cases use D16/D32
and all four FIR backends. A 512-sample periodic IQ8 tone at bin 41, mixed
with an NCO at bin 40, has an analytic offset of 244.140625 Hz at the nominal
125,000-sample/s workload. Repeating the exact quantized period preserves
continuity. Gates require more than 100 valid phase differences, finite
values, absolute mean frequency error below 1 Hz, RMS error below 5 Hz and
mean envelope error below 0.01 in normalized code units. These are acceptance
limits for this generated population; they are not receiver accuracy claims.

The matching native multistage test validates the fixture independently and
reports its measured errors. Target timing names explicitly include
`checked-sink`: the IQ16 conversion, witness checksum and numerical summary
callback are included in those intervals. This prevents interpreting the
checked demodulation interval as a pure FIR or pure discriminator cost.

## Optional bounded power compression

`SRI_POWER_LOG10` remains the default compact-display encoder. An explicitly
selected `SRI_POWER_THRESHOLDS` experiment replaces each `log10f` with eight
bounded integer comparisons against an immutable 1,020-byte table. It performs
no allocation and uses the existing output-code buffer. Selection is permitted
only before the first feed or after explicit reset, through
`sri_spectrum_set_power_backend`; reset preserves the selected compressor.
Instrument configuration identity must include the choice.

The kth transition is the least IEEE binary32 value greater than or equal to
`10 ** (((k - 0.5) * 104 / 255 - 100) / 10)`, for k=1..255. The independent
`tests/generate_power_thresholds.py --check` reconstructs each transition with
80-digit Decimal arithmetic and verifies upward rounding. Positive binary32
bit patterns have monotone integer order, allowing a fixed-depth search. The
table follows the ideal mathematical quantizer, not one machine's particular
float-log implementation.

The two encoders have identical -100..+4 dB display units and clipping range,
but byte equality is not promised at boundary-adjacent powers. The numerical
gate permits at most one code of difference against the original `log10f`
implementation, approximately 0.407843 dB in the displayed code scale. It also
compares against an independent double-log mathematical quantizer. NaN and
nonpositive input encode as zero; positive infinity encodes as 255. No FFT,
window, average, power value, sample index or spectral measurement is changed.

The native test uses 2,105,579 scalar comparisons: neighborhoods around every
transition, exceptional float values, random bit patterns and a monotone
positive-finite sweep. It additionally compares 246 streamed observations
and 45,120 bins with identical power arrays, metadata spans and partitioning.
The boundary-heavy population intentionally finds one-code differences; it
is not a probability estimate for ordinary spectral observations.

The finite target diagnostic has 8,426 scalar boundary/exceptional cases and
matched 33-repetition compression timings at every FFT size. Both encoders
consume the same generated two-tone power array; preparation, FFT and witness
checksums are outside the timed compression interval. Call order alternates
by repetition. The reported workspace is the N-byte output-code array; the
immutable table is separately identified. Native full-spectrum benchmarks
also compare both encoders, with and without band measurements. These remain
host timing; no lower S3 cost is inferred from the removal of logarithms.

## Production-coefficient response laboratory

`tools/s3_resident_filter_report.py` compiles a finite native C exporter that
calls the actual channel and multistage initializers. The independent Python
analysis receives their float and Q15 coefficients; it does not substitute a
separate filter design. Install the optional pinned requirements, then run:

```sh
python -m pip install -r specimens/s3-resident-instrument/filter-report-requirements.txt
python tools/s3_resident_filter_report.py --require-clean --output /tmp/sri-filter-report
```

On Windows, run the same Python commands from an MSVC Developer Command Prompt
and choose a Windows output path. The ordinary offline evaluator does not need
NumPy or Matplotlib. The laboratory also supports `--no-plots` and configurable
power-of-two response grids from 16,384 through 1,048,576 points.

The twelve candidates cover float and Q15 coefficients for direct D8/D16/D32
and cascades 4×4, 4×8 and 4×4×4. The direct D16 and D32 candidates remain in
the report as weaker alternatives. Stage responses are evaluated at the
correctly folded intermediate frequencies, independently compared with an
upsampled-stage composite impulse response and direct complex-polynomial
evaluation. Independent Hamming/sinc coefficient, Q15 quantization, group
delay and passband phase checks are mandatory before figures are produced.

The report contains a near-channel figure, a full-input-band figure, sampled
response CSV, candidate metrics, compiler provenance, source hashes and file
receipts. The passband evaluation region is |f| ≤ 0.2/D; the stop region is
0.5/D ≤ |f| ≤ 0.5, where f is in cycles per original input sample. Stop
metrics are maxima on the stated finite grid, not a continuous supremum proof.
Q15 curves describe coefficient quantization only; intermediate runtime
rounding, saturation, NCO error and actual acquisition remain separate tests.
State sizes are labeled native ABI sizes. Workspace requirements are actual
production initializer requirements, and algebraic MAC counts exclude NCO,
task/queue service and housekeeping. None is an S3 throughput measurement or
an RF rejection, sensitivity or calibration result.
