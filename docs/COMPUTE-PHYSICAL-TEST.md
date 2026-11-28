# ESP8266 embedded DSP microbenchmark

**Mission:** SDR8266 Issues #2, #4 and #8
**Disposition:** PASS for a bounded on-target scalar FIR comparison on both boards. This is not a complete modem or receiver-throughput result.

## Specimen and method

Foundation diagnostic 0.1.3 adds an operator-invoked `DSPBENCH` command. The firmware's `INFO` response declares `radio=off`; the benchmark contains no RF receive or transmit calls. The pinned build is [foundation 0.1.3](../evidence/build/foundation-0.1.3.json), SHA-256 `FE3C556DEE81D6766D9990D0DFD127525D9F34F6CD8BCA1878A11213851C7B55`, built for ESP8266EX at 80 MHz with the existing PlatformIO 6.2.0 / ESP8266 platform 4.2.1 / Arduino core 3.1.2 toolchain. The image is 282,576 bytes; PlatformIO reports 32,624 / 81,920 static RAM bytes and 278,427 / 1,044,464 application flash bytes used.

The two kernels process the same deterministic 256-sample signed Q15 input with a 17-tap Hamming-windowed real low-pass FIR. Each timing observation runs eight 256-output blocks. Both kernels are warmed once, then their order alternates across seven trials. The reported min/median/max values are ESP8266 `CCOUNT` cycle deltas. Input preparation, output comparison, and serial reporting are outside the timed intervals.

The quantized kernel uses 32-bit accumulation and Q15 rounding. Its output is compared with the firmware's scalar `float` result; reported error is in Q15 least-significant bits. “Scratch bytes” counts each kernel's input and output arrays. Coefficients, cycle arrays, code, stack and the rest of the firmware image are not included in that number. Free heap is reported separately.

## Physical results

| Board | Float median cycles / output | Q15 median cycles / output | Float-to-Q15 cycle ratio | Error RMS / peak | Scratch bytes float / Q15 | Heap before / after |
|---|---:|---:|---:|---:|---:|---:|
| A | 2,856.07 | 230.75 | 12.378× | 0.354208 / 0.962891 LSB | 2,112 / 1,056 | 47,848 / 47,848 B |
| B | 2,856.07 | 230.75 | 12.378× | 0.354208 / 0.962891 LSB | 2,112 / 1,056 | 47,848 / 47,848 B |

Each row represents 2,048 output samples per measured batch (256 samples × 8 repetitions). Board A's median batch counts were 5,849,224 float cycles and 472,566 Q15 cycles; Board B's were 5,849,222 and 472,566. Across-trial ranges were 5,849,221–5,849,569 and 472,566–472,845 cycles on A; 5,849,221–5,849,568 and 472,566–472,847 cycles on B. At the configured 80 MHz clock, those batch medians correspond to about 73.1 ms and 5.91 ms respectively.

The observed output difference passed the firmware's limits of 2 LSB RMS and 4 LSB peak. Heap remained unchanged during the fixed-work run. Median counts differ by two cycles or less between boards; the trial ranges capture small scheduling/interruption variation.

Physical receipts:

- [Board A, firmware 0.1.3](../evidence/physical/compute/board-a-fir-0.1.3.json)
- [Board B, firmware 0.1.3](../evidence/physical/compute/board-b-fir-0.1.3.json)
- [Board A out-of-range trial rejection](../evidence/physical/compute/board-a-invalid-trials-0.1.3.json)
- [Board A restored to RX 0.1.1](../evidence/physical/compute/board-a-restored-rx-after-0.1.3.json)
- [Board B restored to TX 0.1.1](../evidence/physical/compute/board-b-restored-tx-after-0.1.3.json)

Both boards were identified as ESP8266EX with 4 MiB flash before measurement. The foundation firmware declared radio off, and no radio calls were used by the diagnostic; this is not an independent RF emission measurement. Before flashing, each original 4 MiB private flash backup passed size and SHA-256 verification against the private manifest. The temporary diagnostic image was written with esptool 4.14.0 and flash readback hash verification. Board A was restored from the preserved RX 0.1.1 image and Board B from the preserved TX 0.1.1 image; both post-restore status probes passed and report radio off.

## Scope and limitations

- This qualifies one scalar real FIR kernel at one target build configuration. It does not measure complex filtering, AGC, resampling, demodulation, end-to-end audio, interrupt load under live RF, or sustained receiver throughput.
- The float comparison is the same firmware's float kernel, not a separate host numerical oracle. Offline DSP tests remain independent host-side evidence.
- Scratch array bytes exclude coefficient storage, temporary stack and firmware code. The heap readings do not represent total RAM consumption.
- No ESP32 comparison was performed in this test. The result is now a matched A/B ESP8266 computation only; Issue #8's cross-family compute comparison remains NOT-RUN.
- The 80 MHz build and single data fixture do not support claims about all ESP8266 clocks, compiler flags or DSP algorithms.

## Reproduction

From the repository root, install the pinned host and build requirement files into the local virtual environment, then rebuild and record the image. Use an explicit current port after verifying the target identity:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m platformio run --project-dir specimens/foundation
.\.venv\Scripts\python.exe tools\firmware_receipts.py --specimen foundation
.\.venv\Scripts\python.exe tools\sdr8266.py compute-bench --board A --port COM21 --trials 7
.\.venv\Scripts\python.exe tools\sdr8266.py compute-bench --board B --port COM24 --trials 7
```

Use the current enumerated port rather than assuming COM21/COM24 remain stable. `compute-bench` refuses a non-CH340 candidate, identifies foundation 0.1.3, requires an ESP8266 identity and firmware radio-off declaration, bounds the trial count, validates the result line, and writes a sanitized JSON receipt. The target also rejects out-of-range raw trial values; the physical `DSPBENCH 260` probe returned `ERR DSPBENCH_TRIALS 3..15` without starting a measurement.
