# ESP8266 and ESP32-S3 receiver comparison

**Issue:** #8
**Disposition:** PARTIAL — source-scoped physical receiver evidence is indexed and replayable. A matched receiver, workload and transport comparison is NOT-RUN.

## Summary

The ESP8266 candidate produces about 9.44 k IQ_EST window results per second on both supplied boards. Each result is a signed estimator statistic over a 4,096-conversion window at `k=12`; it is not an instantaneous ADC sample. A 1,024-result finite block was framed and delivered without gaps on both boards.

The separate ESP32-S3 receiver capture from the owner's [cyd-diviner Draft/HOLD PR #7](https://github.com/techrote/cyd-diviner/pull/7) produced approximately 125 k signed 8-bit complex values per second at a configured 16 MS/s input rate and decimation 128. Three two-second captures contained 250,126–250,128 indexed samples each, 489 valid IQ transport frames, and no IQ frame errors, gaps or receiver queue drops. These are decimated IQ samples, not ESP8266 estimator windows.

The observed output-rate ratio is not a platform benchmark. The two projects used different RF paths, sample definitions, quantization, transport, source stimulus, channel, gain, board, and acquisition firmware. The data supports a useful distinction: the ESP8266 prototype is a finite narrowband estimator instrument, while the S3 capture is a higher-rate decimated IQ stream. It does not establish calibrated bandwidth, sensitivity, noise figure, or RF performance for either device.

## ESP8266 and ESP32-S3 computational baseline

Foundation diagnostic 0.1.3 ran the same radio-disabled scalar FIR benchmark on ESP8266 Board A and Board B. Their median float/Q15 cycle counts were 5,849,224/472,566 and 5,849,222/472,566 for the 2,048-output batch (12.378× fewer cycles in Q15), with a 0.354 LSB RMS and 0.963 LSB peak output difference. A standalone ESP-IDF 5.5.5 specimen then ran the same 17-tap, 256-output float/Q15 kernel on S3 COM16/COM27. Host-oracle CRCs matched on both; Q15 error was 0.354208 RMS / 0.962891 peak LSB. Median cycles were 441,409/353,974 on COM16 and 441,461/355,248 on COM27. For this exact batch, CCOUNT-cycle-derived time was about 39.8× lower for S3 float and 4.0× lower for S3 Q15 than ESP8266 Board A; Q15 was 1.25× faster than float on S3 versus 12.38× on ESP8266. This is a matched kernel-cost comparison, not a general modem benchmark. ESP8266 and S3 whole-runtime heap measurements use different runtimes/accounting and do not establish comparable available memory. See the [ESP8266 method and receipts](COMPUTE-PHYSICAL-TEST.md), [S3 source/runbook](../specimens/s3-dspbench/README.md), [S3 physical receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), and [restore verification](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json).

## Retained evidence

| Measurement | ESP8266 | ESP32-S3 reference capture |
|---|---|---|
| Sample meaning | Signed IQ_EST window statistic; `k=12` averages over 4,096 internal conversions | Decimated signed 8-bit I and negative-Q components |
| Observed/configured output rate | 9,439.528 estimator results/s on each board | 124,999.4 complex samples/s measured from sample indices and terminal elapsed time; configured 16 MS/s ÷ 128 = 125,000/s |
| Finite capture | 1,024/1,024 results each; 16/16 framed records; zero CRC errors, gaps or estimated drops | 250,126–250,128 samples each; 489 IQ transport frames; zero CRC errors, sample gaps or target drops |
| Capture duration | 0.108419 s of estimator acquisition | Approximately 2.001 s per capture |
| Host transfer | ESP8266 CH340 UART, 92.13 kbit/s framed goodput over about 0.739 s | 500,252–500,256 IQ payload bytes over about 2.001 s; different S3 transport and framing |
| Stimulus | Role-swapped owned channel-13 standard Wi-Fi beacon; no packet payload decoded | Separate classic-ESP32 carrier-keying experiment, with host-side batch reconstruction |
| Evidence | [A/B RX report](RX-PHYSICAL-TEST.md), [ESP8266 capture receipts](../evidence/physical/rx) | [Pinned PR dataset summary](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/evidence/SDR-PROOF.md), [S3 capture protocol](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/tools/perf/SDR.md) |

The S3 23 ksymbol/s digital-link result is a separate experiment: three finite runs recovered 15 of 16 source frames each, with zero errors in 3,840 compared payload bits per run. That conditional payload result does not count the missing frame as correct, and it is neither an ESP8266 result nor continuous audio playback. The owner's pinned report records this denominator and failure scope explicitly.

The S3 capture at the higher configured decimated rate of 250 k complex samples/s did **not** deliver a gap-free stream: its first calibration run had 255,009 valid samples, 245,248 missing indexed samples and 450 sample-gap events over about two seconds. This retained negative run is why an input sample-rate setting must not be reported as host-delivered throughput.

## Cross-project replay

`python tools/sdr8266.py import-s3-i8` imports a clean S3 indexed file into the workbench's CF32 format. It reads the paired integrity and erasure receipts, verifies the finite boundary, rates, frame integrity, sample count and zero-gap condition, converts signed 8-bit `I,-Q` into canonical `I,Q`, and records hashes of every source file. It rejects indexed files containing host-inserted gap placeholders, so those zeros cannot silently become apparent RF silence.

To replay the pinned clean first repetition after downloading and extracting the external physical capture archive:

```powershell
$captureRoot = 'C:\path\to\sdr-framed-23k-01'
python tools/sdr8266.py import-s3-i8 `
  --input "$captureRoot\s001_1\iq-indexed.i8" `
  --integrity "$captureRoot\s001_1\iq-integrity.json" `
  --erasures "$captureRoot\s001_1\iq-erasures.json" `
  --output "$env:TEMP\esp32s3-framed-23k-01.cf32"
python tools/sdr8266.py analyze "$env:TEMP\esp32s3-framed-23k-01.cf32" --fft-size 250126
python tools/sdr8266.py workbench
```

Use **Open IQ…** in the Windows workbench to load the converted file. The conversion from the external capture and full-record native analysis passed on the local copy. Its raw source hash, paired integrity/erasure hashes, converted CF32 hash and analysis hash are recorded in [the comparison receipt](../evidence/comparison/esp8266-vs-esp32s3-20261128.json). The source physical archive is deliberately not duplicated in this repository; its SHA-256 is recorded in that receipt. A downloaded copy should be checked against the recorded source hash before import.

The pinned external project also uses the GPL-3.0 ESPARGOS receiver backend for this S3 path. This repository imports only indexed numeric samples and metadata; it does not import or modify that firmware or its dependency.

## Open comparison gates

- **Same-stimulus receiver response:** NOT-RUN. The captures differ in source, RF path, band channel, gain, and receiver architecture; current relative levels cannot be compared.
- **Host transport:** measured separately, but not matched. ESP8266 uses CH340 UART; the S3 dataset uses its own host link and IQ framing.
- **Useful RF bandwidth and sensitivity:** NOT-RUN for a calibrated matched setup. Decimation arithmetic is not measured RF bandwidth.
- **ESP8266 compute replication:** PASS for the same 17-tap scalar FIR on both boards; see the on-target measurements above.
- **Cross-family scalar DSP cost:** PASS for the exact 17-tap FIR batch, with CRC-identical output and scoped CCOUNT cycle ratios reported above. General modem/DSP throughput is NOT-RUN. **Direct memory comparison:** NOT-RUN because the heap/runtime accounting differs across ESP8266 and ESP-IDF S3.
- **Audio:** separate source-recovery results exist for the S3 finite digital link and synthetic DSP tests exist for ESP8266; there is no matched audio stimulus or continuous on-device reconstruction.

The ESP-SDR finite capture, sparse spectrum, and decimated IQS paths have now been reproduced on COM16/COM27 using a local safe-off adaptation. The upstream startup remains unsuitable for blind installation: `app_main()` initializes NVS/Wi-Fi, enables promiscuous RX, tunes channel 1, and prepares reception. The local adaptation is a separate, pinned specimen with explicit radio-off startup and bounded operator admission; its build and physical results are recorded below. A matched cross-family source pilot has since completed, but source attribution is inconclusive because its preregistered host-time sample model was invalid. Remaining #8 work is a fresh sample-index-timed comparison, broader compute workloads, and directly comparable memory accounting. Any RF response remains relative until measured against a calibrated reference.

## Newly attached USB specimens — identity boundary

Three additional devices appeared on 2026-11-29. COM12 is the owner-confirmed ESP8266 board type: ROM identified ESP8266EX with 26 MHz crystal and 4 MiB flash, and TX 0.1.16 was hash-verified on flash. It emitted two explicit 1.2 s fixed profile-0 frames; both source-stop, tone-gate and shutdown readbacks passed. COM16 and COM27 are the two owner-confirmed matching S3 boards. ROM identified each as ESP32-S3 QFN56 rev 0.2, 40 MHz crystal, 4 MiB embedded flash and 2 MiB package-reported PSRAM capability. The exact WiDAC snapshot image is flashed on both boards, and all three region hashes passed on each. Two counter-ordered sessions produced eight valid finite snapshots and passed post-session idle checks. Active/baseline native-code RMS ratios were 3.618× and 87.939× on COM16, and 1.845× and 75.568× on COM27. Baseline RMS changed 8.76× and 10.68× across sessions, so source attribution remains INCONCLUSIVE despite four positive directions.

The [WiDAC finite snapshot probe](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/b1b1337317b077f31752557f1318417774e07873) produces bounded 16,380-word native-I/Q/metadata captures and CRC-checked USB Serial/JTAG export, not a continuous stream. Two COM12 frames were observed in two paired COM16/COM27 sessions with opposite baseline/active orders. Each snapshot was 65,520 bytes at the configured 16 MS/s setting; the arithmetic horizon is 1,023.75 µs. All four active/baseline native-code RMS ratios were positive, while source-off baselines varied by nearly one order of magnitude. This is a useful source-state lead but remains **INCONCLUSIVE** for RF attribution. See the [counter-order analysis](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json), [two raw sessions](../evidence/physical/auxiliary), and [additional specimen record](../research/additional-specimens-20261129.md).

## ESP32-S3 SDR prior art and radio-off DSP comparison — 2026-11-30

The source-linked [ESP-SDR investigation](../research/esp32s3-sdr-prior-art-20261130.md) reviewed exact ESPARGOS/esp-sdr commit `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, whose S3 profile pins ESP-IDF commit `25fe69f946311abdaf9ad56591f25fedbc20ac98`. It distinguishes finite CAP16/CAP20 raw-IQ snapshots, continuous ring capture with selected spectrum windows, and indexed/CRC decimated `IQS1` I/Q over native USB. Those products cannot be conflated with CSI packet estimates or the external-FPGA GPIO export. The upstream project reports gap-free 250 kcomplex-samples/s for 4/8-bit IQS and 125 kcomplex-samples/s for 16-bit; these are upstream measurements, not COM16/COM27 results.

The raw upstream image is not admissible as-is: `app_main()` initializes NVS and Wi-Fi, enters NULL mode, enables promiscuous reception, tunes channel 1 and prepares RX at startup. A separate receive-only adaptation added explicit radio-off startup and bounded operator admission, then was built and exercised on COM16/COM27; both boards were restored to the WiDAC baseline. The source patch, local IDF compatibility deviation, image, and physical receipts are retained in the [S3 specimen](../specimens/s3-rabbit-hole/README.md) and [journal](../research/esp32s3-sdr-rabbit-holes-20261130.md).

The 2026-12-03 [continuous-IQ ownership follow-up](../research/widac-continuous-iq-ownership-20261203.md) keeps the local finite-snapshot sender distinct from upstream circular acquisition. A bounded single-owner sender, host gap accounting, and compile-only target objects now have software evidence in the separate WiDAC checkout. They do not establish continuous S3 acquisition or live USB reception: the exact upstream target application build is still blocked by a stalled pinned Wi-Fi binary submodule fetch, and COM16/COM27 were not accessed for this follow-up.

Separately, both restored S3 boards passed a radio-off FIR benchmark against the ESP8266 reference. The results establish a narrow workload comparison only; S3 float benefited more than Q15 from the target FPU, while whole-runtime memory figures remain incomparable. The [physical receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore checks](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [S3 benchmark specimen](../specimens/s3-dspbench/README.md), and [specimen journal](../research/additional-specimens-20261129.md) retain the method and exact output.

## Independent ESP8266 receiver-unit replication — 2026-11-30

The newly connected ESP8266 Board C / COM12 reproduced Board A's focused
rawburst 0.1.3 finite-capture counter slope with the same Board B / COM24
source. Each board's 25-capture randomized scan passed the same preregistered
gates and produced 2.00390625 CCOUNT cycles per requested word, R²=0.9999631,
and identical per-count medians. Board C's separate radio-off CCOUNT
calibration was 80.001892 MHz; Board A's was 80.001407 MHz, a 6.06 ppm
difference. This rules out a meaningful measured CPU-clock offset as an
explanation for the matching slopes. Since both receivers use the same
firmware and host path, the agreement is evidence for repeatability of the
finite capture-control cadence, not independent validation of the undocumented
RF acquisition clock or sample rate. The [Board C run](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json),
[clock calibration](../evidence/physical/rx/board-c-rawburst-ccount-calibration-20261130T0144Z.json),
and [restoration receipt](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json)
retain the evidence.

## Matched 80/160 MHz rawburst cadence — 2026-11-30

Board A and Board C were each tested with rawburst 0.1.4 at 160 MHz against
their own 0.1.3 80 MHz baselines. Both new 25-capture runs passed integrity,
radio-off, source-gate admission and TX stop checks. At 160 MHz the measured
slope doubled from 2.00390625 to 4.0078125 CCOUNT cycles per requested word;
independent radio-off CCOUNT calibrations yielded normalized 160/80 wall-time
ratios of 0.999990 on Board A and 1.000000 on Board C. Both meet the
preregistered [0.90, 1.10] wall-clock cadence gate. This is evidence for stable
finite requested-word-to-DONE timing across CPU settings on both units, not an
RF sample-rate measurement or a continuous-stream qualification.

The candidate [160 MHz image](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin)
is 284,256 bytes, SHA-256
`7A8016EDDB0E6FB816AB89FC4864B5596740545744EBCEBFDEE15F937FDAA3A1`. Board A
was restored to 0.1.3 and Board C retains 0.1.4; both report radio off. Board
B's TX 0.1.18 source also reports radio off and a zero gate after the runs.
See the detailed [physical RX record](RX-PHYSICAL-TEST.md#matched-80160-mhz-finite-done-cadence-experiment--2026-11-30),
[Board A comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
and [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json).

## ESP32-S3 receive and native USB transport — 2026-11-30

The [receive-only ESP-SDR adaptation](../specimens/s3-rabbit-hole/README.md)
was exercised on the two owner-confirmed S3 boards, COM16 and COM27, then both
were restored to the known WiDAC app with radio initialization disabled. COM16
completed a 4,096-pair nominal 16 MS/s finite snapshot and a 1.0005-second
continuous acquisition that emitted 52 sparse, gap-free spectrum frames while
abandoning 3,732 FFT windows. Those products do not represent continuous host
IQ delivery.

The indexed IQS stream was gap-free on both boards at 8-bit complex / 125
ksample/s for 1.5 seconds (187,595 and 187,594 pairs, respectively), with about
244 kB/s payload goodput and no sequence, CRC, index, or device-drop errors.
At 250 ksample/s, indexed gaps appeared; changing the virtual COM rate from
2 to 8 Mbaud did not improve the measured ~251 kB/s framed ceiling. No known
RF stimulus was available, so this characterizes acquisition and host delivery,
not receiver sensitivity or absolute RF levels. The second-core worker's live
use is code-inferred because the receipt exposes no worker-state flag.

The [research journal](../research/esp32s3-sdr-rabbit-holes-20261130.md) and
[physical evidence](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/)
record failed high-rate continuity and NVS/linker experiments as well as the
working safe-off adaptation. The receive adaptation includes no S3 TX command;
the later bounded ESP8266-source pilot used a separately reviewed COM24 source
and is assessed below.

## Cross-family source admission attempt — 2026-11-30

A preregistered COM16 receive / COM24 bounded-source attempt was **ABORTED
BEFORE TX**. The single source-off CAP20 passed count, CRC, and payload-length
checks (4,096 pairs, 10,240 bytes, 264 µs reported device capture time), but
host command-to-`RXACTIVE` latency was 59.9897 ms, exceeding the 20 ms
admission limit and the source's 30 ms pulse window. Therefore no source-on TX
or paired capture occurred: same-stimulus cross-family RF response is
**NOT-RUN**, and no sensitivity/frequency/level comparison follows. COM24
reported radio off with `TG 0 0 0 0`; COM16 passed app-only restoration to the
owner-held WiDAC image and reports radio uninitialized/off.

The [final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off trial](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
[raw 10,240-byte payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin),
and [result summary](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/result.md)
retain the measurements. Next investigate receiver initialization/admission
latency without RF. A future RF comparison needs a new preregistered schedule
that meets the same explicit overlap gate; do not loosen the threshold based
on this failed admission.

## Cross-family V3 source pilot and timing audit — 2026-11-30

A later, separately preregistered COM16/COM24 run passed its 4.5 s source-off
gate, the full mock schedule, and all source interlock/recovery checks. COM24
executed exactly five 30 ms bounded source windows. The concurrent COM16 IQS
capture had 1,099 frames and 562,591 complex pairs with zero integrity/drop
events. COM16 was restored to the owner WiDAC app; COM24 ended radio/gate off.

The formal result is **INCONCLUSIVE**: 818/1,098 COM16 host frame-completion
gaps are shorter than the nominal 4.096 ms sample span, causing the registered
per-frame host-time mapping to infer overlapping sample intervals. The same
burst pattern was independently reproduced by a source-off receive-only run
on COM27 (815/1,098 intervals). A shared lag cannot correct relative overlap.
Two sample-index origin sensitivities were computed after the run with
different anchor conventions; their small effect-size difference illustrates
why neither can substitute for a preregistered mapping. Both remain
non-confirmatory. See the [full V3 analysis](../research/cross-family-iqs-source-on-20261130.md),
[timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json),
and [COM27 timing replication](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md).

The [V4 preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json)
is now frozen (SHA-256
`DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`),
using one continuous sample-index axis and a fixed capture-origin grid. Its
source-off receipt and schema-v3 full-schedule mock rehearsal passed; the mock
receipt is SHA-256
`DFEA54B0D8D599A079C5E925BB2953E376624CD217CA780864D8395B39C0117E`.
Forty focused V4 tests pass. Active-disconnect deadline/reconnect/recovery is
source-backed but simulated in protocol mocks. V4 remains
NOT-EXECUTED/SOURCE-ON-GATED: the physical V4 run and its fixed run-lock
receipt are NOT-RUN. V3 remains INCONCLUSIVE and permits no retry.

An independent source audit found that IQS1 has a sample index but no
per-frame device timestamp; host completion time is recorded only after
pyserial receives each complete frame. The pinned S3 implementation's 16 KiB
whole-frame queue can buffer 15 standard frames (61.44 ms at 125 kpair/s), and
its pump's FIFO acceptance is not proof of Windows receipt. Existing data do
not isolate the bottleneck. A receive-only telemetry proposal and source
locations are recorded in the [S3 IQS host-timing audit](../research/s3-iqs-host-timing-path-20261130.md)
and the [bounded telemetry design](../research/s3-iqs-transport-telemetry-design-20261130.md).
An opt-in `RX IQSTEL` diagnostic build is now recorded in the
[S3 specimen](../specimens/s3-rabbit-hole/README.md): image SHA-256
`257EABD409540C3EEF2340121D897899517C1410A1E15BCF12157ED887434416`, with
13 parser/receipt tests passing. On COM27 this image failed before acquisition
with `esp_wifi_init` / `ESP_ERR_NO_MEM`; the telemetry-disabled candidate then
captured 562,593 complex pairs over 4.5 s with no framing/index gaps or device
drops. Added telemetry memory pressure is implicated but not yet localized.
Physical V4 was attempted but blocked before COM16 opened because that port was
absent; COM24 was never opened and no source START was written. The
probes-disabled candidate (662,000 bytes; SHA-256
`F0F7605CD1BD533C31F2A6E684C526DDDA891C60C31BF1EF26E6CD7CECE926C2`) is not
byte-identical to the frozen safe-RX image (661,968 bytes; first differing
offset 113); the 32-byte size difference does not establish that only 32
bytes differ. The original V4-pinned safe-RX image and receipt remain
unchanged.
