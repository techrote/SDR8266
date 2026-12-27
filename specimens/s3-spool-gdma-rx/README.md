# ESP32-S3 finite IQS spool with GDMA to quad PSRAM

This receive-only specimen adds a raw-LL GDMA path to the pinned ESP-SDR S3
receiver. Core 1 stages complete IQS frames in internal DRAM; core 0 services
bounded descriptor chains into quad PSRAM. Reception starts only after an
explicit host command. No TX operation is exposed.

## Reproducible builds

All variants use ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP
`a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF
`b774170ff46c393eeb5e495ea37936038d3f4f4f`.

| Variant | Change | Image | Build | Physical disposition |
|---|---|---|---|---|
| `0.1.0` | Three staging slots; 64 KiB internal reserve | [682,544 B image](artifacts/esp-sdr-iqs-spool-gdma-quad-psram-250k2s-0.1.0.bin), SHA-256 `F85CA60F52C7B91B62DEBFD1C49C81111488D22846F7009C59A20489397569CE` | PASS | FAIL: GDMA admission required 65,536 B internal heap; measured 59,128 B |
| `0.1.1` | Two slots; 32 KiB internal reserve; staged diagnostics | [682,704 B image](artifacts/esp-sdr-iqs-spool-gdma-quad-psram-250k2s-0.1.1.bin), SHA-256 `DC65C8F5C45B393024FCD3B98B7C31ECF95749207F9E2DA8D5E6FE36C4AEA7E1` | PASS | FAIL: admission passed with 39,940 B free, then FIR setup failed before sample acquisition |
| `0.1.2` | One slot; partial-slot queue HWM; failed-admission cleanup | [682,816 B image](artifacts/esp-sdr-iqs-spool-gdma-quad-psram-250k2s-0.1.2.bin), SHA-256 `6417B4F19BF1330C3EFA3861E32307C6952D9A4FBF967CA8321431EDBDC54BA8` | PASS | FAIL: GDMA ran, but a 160-byte status buffer truncated the newline and fused `SPOOL PATH` with `CAPTURE_COMPLETE` |
| `0.1.3` | 256-byte status buffer; same one-slot queue | [682,800 B image](artifacts/esp-sdr-iqs-spool-gdma-quad-psram-250k2s-0.1.3.bin), SHA-256 `EA8865F2D0E3A99F45BBC72513EB3674803F5E66B5AFE2F195F524367EC68CED` | PASS | PASS on S3-A/COM16 and S3-B/COM27: CPU references, GDMA capture/export, analysis, baseline restores and final radio-off preflights |

Each `build*.ps1` recipe clones fresh pinned source, applies hash-pinned overlays,
checks the ESP-IDF configuration and linker/IRAM limits, verifies the IRAM
service has no direct calls, and writes a hash-bound build receipt. Rebuild with
`build.ps1`, `build-0.1.1.ps1`, `build-0.1.2.ps1`, or `build-0.1.3.ps1`.

The finite profile configures 2 seconds at 250,000 complex pairs/s (16 MHz input
divided by 64), with signed 8-bit interleaved I/Q. This rate is configured, not
an independently calibrated clock. The 8-frame GDMA batch is 8,416 bytes, with
one 8,448-byte internal staging slot in 0.1.2 and 0.1.3.

## Physical findings

The first attempt on enrolled S3-A/COM16 showed that three queue slots left too
little internal heap. Attempt02 reduced the queue to two slots and admitted
GDMA, but its 39,940 B remaining internal heap could not initialize the FIR;
`SPOOLRX` reported status 1/detail 4, zero ring units/pairs, and the firmware
stopped RX with `rx_off=1`. Its [receipt](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt02/physical-receipt.json)
preserves the negative result and verified app-only baseline restore.

Attempt03 used one slot and raised measured internal heap after GDMA setup to
48,388 B. The RX run produced 122 live GDMA batches, `queue_hwm=1`, zero DMA
failures, and a completion report for 500,083 complex samples. The host could
not parse the completion because `SPOOL PATH` exceeded the shared 160-byte line
buffer and lost its newline. No capture export was accepted; the baseline was
restored. This identified the framing defect and is retained as a failed
attempt, not promoted to a capture pass. See the [attempt receipt](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt03/physical-receipt.json)
and [serial transcript](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt03/capture/receipt.json).

Attempt04 with 0.1.3 passed the full chain. The CPU reference recorded 500,266
pairs in 2,001,070 µs across 978 frames. GDMA recorded 500,082 pairs in
2,000,333 µs across 977 frames, with zero overflow/drop, guards `7`, 122 live
batches, no DMA failures, queue HWM `1`, a 135,017-cycle maximum transfer, and
768 CPU-tail bytes. Admission reported 57,280 B internal heap before setup and
48,388 B after setup; 808,500 B PSRAM remained free after spool allocation.
Deferred export took 4.079 s. These are measurements of one finite source-off
run; they do not demonstrate calibrated RF response or continuous streaming.

The same 0.1.3 image independently passed on S3-B/COM27. Its CPU reference
recorded 500,270 pairs in 2,001,085 µs; its GDMA capture recorded 500,086
pairs in 2,000,348 µs, with 122 live batches, queue HWM `1`, zero DMA
failures, 135,011 maximum transfer cycles, and a 776-byte CPU tail. Compared
with S3-A, GDMA counts differed by 4 pairs and 15 µs; both board captures had
977 frames, zero drops/overflows, and guard flags `7`. Within each board's
single sequential CPU/GDMA pair, GDMA reported 184 fewer pairs and 737 µs less
duration. These are counter differences, not aligned sample comparisons or
evidence of a calibrated rate. Deferred export took 4.079 s on S3-A and 4.094 s
on S3-B; that is finite spool export, not live-IQ throughput.

The receipt-checked [two-board comparison](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md)
revalidates the physical receipts, exact image identity, CPU references,
captures, raw-sample analyses, baseline restores and final radio-off checks.
Both runs were source-off receive captures; no TX command or external source
was used.

## Two-round repeatability and export boundary

S3-A/COM16 attempt05 and S3-B/COM27 attempt02 repeated the full 0.1.3 CPU and
GDMA sequence with the same image. All four GDMA runs retained 977 frames, 122
live batches, queue HWM `1`, zero DMA failures, zero drops/overflows, and guard
flags `7`. Every run restored the app-only baseline and passed final radio-off
preflight.

| Board | CPU pairs, round 1 → 2 | GDMA pairs, round 1 → 2 | GDMA duration change | Other observed changes |
|---|---:|---:|---:|---|
| S3-A | 500,266 → 500,266 | 500,082 → 500,084 (+2) | +9 µs | DMA maximum unchanged at 135,017 cycles; CPU tail +4 B |
| S3-B | 500,270 → 500,267 (−3) | 500,086 → 500,083 (−3) | −10 µs | DMA maximum +3 cycles; CPU tail −6 B |

These are two-run counter spreads, not a reliability qualification or sample-
aligned comparisons. The receipt-checked [first pair](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md),
[repeat pair](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison02/comparison.md),
and [four-attempt report](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md)
revalidate the image, physical receipts, raw capture analyses and restores. The
repeat analysis is implemented in
[`analyze_250k2s_repeatability.py`](../s3-spool/analyze_250k2s_repeatability.py).

The export timer starts before `SPOOL EXPORT` and ends after the host reads the
IQS body. Across four runs, the 1,027,520–1,027,528 raw-IQ bytes arrived at
250,982–251,905 B/s; the 2-second capture therefore took about 2.04 seconds to
export after RX had stopped. At the configured 250,000 complex pairs/s and
signed 8-bit I/Q, raw payload requires 500,000 B/s. The tested deferred-export
path delivered about half that rate, so these results do not support 250k/8-bit
live streaming on this host path. A separate driver-ring specimen measured
about 255 kB/s on the same two boards; its timing boundaries differ and it is
not a continuous-IQ test. The 250k rate remains configured as 16 MHz / 64, not
independently calibrated.

The [physical attempt](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt04/physical-receipt.json),
[GDMA capture receipt](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt04/capture/receipt.json),
[offline analysis](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt04/sample-analysis/single-capture-analysis.md),
and [spectrum CSV](../../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt04/sample-analysis/spectrum.csv)
bind the result. The analyzer reports 1.941 LSB complex AC RMS and a strongest
non-DC bin at −122.070 Hz / −50.198 dBFS/bin. These are ambient signed-byte
statistics, not RF level or a calibrated receiver metric.

The baseline IQTEL2 image SHA-256 is
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. The
runner installed candidates app-only at `0x10000`, then restored that baseline
and passed final radio-off preflight on both COM16 and COM27. No TX command or
external source was used.

## Continuation

The next implementation should return to the pinned ESP-SDR continuous IQS
path and test a sample representation/rate that fits the observed host
transport, keeping ring handover, IQS frame/gap accounting, USB acceptance and
host decode as separate counters. The source-off spool results remain the
storage baseline; live-stream behavior and signal-specific receiver response
remain open.
