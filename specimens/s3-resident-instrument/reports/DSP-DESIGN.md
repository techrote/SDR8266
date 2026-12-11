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
