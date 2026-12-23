# ESP32-S3 ESP-SDR receive-only rabbit-hole specimen

This specimen adapts ESPARGOS/esp-sdr commit
`3ab3b65bb62f2d9427ee33c2c3b627427e729294` for a bounded, operator-triggered
receive experiment on COM16 and COM27. The upstream project is GPL-3.0-or-later;
its license and the pinned ESP-DSP Apache-2.0 license are retained in
`licenses/`. The source changes are isolated in
`patches/safe-rx-adaptation.patch`; this is a local research specimen, not a
general ESP-SDR release.

## Safety surface

The adaptation removes Wi-Fi/NVS/PHY startup from `app_main()`. `SAFEINFO?`,
`CAPS`, `VERSION?`, and stored `FREQ <MHz>` are radio-off commands. Receive
operations must use one of these explicit forms:

```text
RX CAP <samples> <rate>
RX CAP16 <samples> <rate>
RX CAP20 <samples> <rate>
RX SPEC <milliseconds> <stride> <units-per-frame> <mean|max> [rate] [nfft] [stats]
RX IQS <milliseconds> <decimation> <bits> <rate> [shift] [mode]
RX RINGCAP <units> <rate>
```

Finite raw captures are limited to 16,380 samples. SPEC and IQS sessions require
1–5,000 ms; IQS does not accept an unbounded zero duration. Each accepted `RX`
command initializes a NULL-mode Wi-Fi receiver, performs the one requested
operation, disables the test-tone generator/TX power, stops and deinitializes
Wi-Fi, then replies `RXIDLE`. Any uncertain Wi-Fi teardown calls `esp_restart()`;
the restart path does not initialize radio. The parser exposes no TX command and
no GPIO command. The upstream recalibration code preserves the S3 IQ-valid flag
and suppresses its TX-tone IQ-calibration branch.

The only physical S3 activity in this experiment is receive initialization and
bounded capture. No S3 custom RF transmission is used. Raw captures are
uncalibrated native receiver codes, not calibrated field strength.

## Build

The upstream S3 profile pins ESP-IDF commit
`25fe69f946311abdaf9ad56591f25fedbc20ac98`. The physical specimen used the
locally installed ESP-IDF 5.5.5 commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f` to check compatibility with the
existing WiDAC images. This is an explicit toolchain deviation from the
upstream profile and must accompany any result. ESP-DSP is pinned to
`a53a0756833c045311ea1d79a2badf495cdfde4c`.

```powershell
git clone https://github.com/ESPARGOS/esp-sdr.git C:\work\esp-sdr
git -C C:\work\esp-sdr checkout 3ab3b65bb62f2d9427ee33c2c3b627427e729294
git -C C:\work\esp-sdr submodule update --init --recursive
git -C C:\work\esp-sdr apply C:\work\SDR8266\specimens\s3-rabbit-hole\patches\safe-rx-adaptation.patch
& C:\work\SDR8266\specimens\s3-rabbit-hole\build.ps1 `
  -FirmwareRoot C:\work\esp-sdr `
  -IdfRoot C:\Users\_\.codex\esp-idf-v5.5.5 `
  -IdfToolsRoot C:\Users\_\.codex\idf-tools-v5.5.5 `
  -BuildDirectory C:\cyd-diviner\s3-rabbit-hole-build
```

The script checks all three revisions and that the complete modified source
diff matches the checked-in patch, builds for `esp32s3` with diagnostic probes
disabled, records an artifact receipt and does not open serial ports or flash
devices. The app is linked for the existing factory application offset
`0x10000`; physical installation must write only this application image and
must restore the recorded WiDAC image afterward. The exact owner-held app image
used for restoration was 584,560 bytes with SHA-256
`9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`. Its
local copy is excluded from Git as a board recovery artifact; verify that hash
before an app-only restore. No full-flash dump is part of this specimen.

## Reproduce the host measurements

Install Python `pyserial` 3.5 or newer. For an already-identified board running
the safe receive specimen, use the finite/spectrum/stream suite or the focused
continuity point:

```powershell
python specimens\s3-rabbit-hole\tools\run_rx_experiment.py `
  --port COM16 `
  --output-dir evidence\physical\auxiliary\s3-rabbit-hole-20261130\new-run `
  --duration-ms 1000 --stress-ms 500

python specimens\s3-rabbit-hole\tools\run_rx_experiment.py `
  --port COM16 `
  --output-dir evidence\physical\auxiliary\s3-rabbit-hole-20261130\new-run `
  --duration-ms 1500 --baudrate 2000000 --iqs-only --iqs-decimation 128 --iqs-bits 8
```

The first command executes CAP20, SPEC, 8-bit/250 ksample/s, 16-bit/125
ksample/s, and a bounded 16-bit/250 ksample/s stress case. The second measures
the gap-free 8-bit/125 ksample/s operating point. Both verify CRCs, sequence
numbers, sample indices, gap/drop flags and radio-off status after each session.
Do not treat native numeric samples or this transport rate as calibrated RF
level or sensitivity measurements.

The upstream IQS documentation reports 250 kcomplex/s for 4/8-bit samples and
125 kcomplex/s for 16-bit samples over native USB Serial/JTAG. The independent
COM16/COM27 receive and transport results, including the lower gap-free 8-bit
rate, are in `research/esp32s3-sdr-rabbit-holes-20261130.md` and
`evidence/physical/auxiliary/s3-rabbit-hole-20261130/`.

## Optional IQS transport telemetry profile

The separate `S3_IQS_TELEMETRY` build option adds a fixed `RX IQSTEL` command
to this safe receive-only specimen. It is disabled in the ordinary safe-RX
image and is advertised in `CAPS` only by the diagnostic image. The telemetry
profile accepts no parameters: it runs the established 16 MS/s internal ring,
decimation 128, 8-bit I/Q output, 125 kcomplex-samples/s, for 4.5 seconds.
There is no TX or GPIO command.

The original 19,336-byte event block was allocated from internal 8-bit-capable
SRAM before `rx_radio_start()`. Its 1,200-record limit covers the observed
1,099 frame events in the fixed 4.5-second profile with roughly 9% headroom.
Ordinary safe-RX builds keep their original configuration. The revised IQTEL2
candidate uses 12-byte records and a 14,536-byte block; the host reconstructs
frame sequence from the count of prior successful enqueues. During IQS, the
firmware records each frame enqueue attempt's device-relative microsecond time,
sample index, queue occupancy and success/drop result. Core-0
telemetry records nonempty pump calls, accepted writes/bytes, zero-write runs,
queue high-water, FIFO-not-writable checks, and logarithmic cycle-interval
histograms. It does not log or send diagnostic data while IQS is active. After
the IQS terminal report and bounded queue drain, the firmware shuts the radio
down, then sends an `IQTEL2` block with a payload CRC, followed by `RXIDLE`.
Missing telemetry, record overflow, a bad CRC or an incomplete drain invalidates
the telemetry result. The reader also logs each host serial read's size,
monotonic interval and driver `in_waiting` values; those are host-observation
timestamps, not RF sample timestamps.

Build the separate image with the pinned ESP-IDF 5.5.5 toolchain:

```powershell
& C:\cyd-diviner\SDR8266\specimens\s3-rabbit-hole\build.ps1 `
  -FirmwareRoot C:\cyd-diviner\SDR8266\specimens\s3-rabbit-hole\firmware `
  -IdfRoot C:\Users\_\.codex\esp-idf-v5.5.5 `
  -IdfToolsRoot C:\Users\_\.codex\idf-tools-v5.5.5 `
  -BuildDirectory C:\cyd-diviner\s3-iqs-telemetry-build `
  -EnableIqsTelemetry
```

The firmware build script verifies the pinned ESP-SDR and ESP-DSP revisions,
the ESP-IDF commit and the complete local source patch before building. It
keeps the ordinary safe-RX artifact and receipt separate. To execute a
physical telemetry run, first install that diagnostic application through the
documented app-only workflow, then run:

```powershell
python specimens\s3-rabbit-hole\tools\run_rx_experiment.py `
  --port COM27 `
  --output-dir evidence\physical\auxiliary\s3-iqs-telemetry\run-001 `
  --iqs-telemetry `
  --firmware-sha256 <64-hex-app-image-sha256>
```

This command uses COM27 and hardware when explicitly run; no physical run is
part of building or testing the parser. It writes the raw IQS stream, raw
`IQTEL2` block, host read trace and a hash-linked JSON receipt. On a telemetry
failure it also records the device report, returned marker bytes, teardown
acknowledgment, idle state and read trace before exiting. The counters
can distinguish irregular enqueue timing or queue growth from regular
peripheral FIFO acceptance followed by host read batching. They cannot separate
USB endpoint, Windows buffering and Python scheduling without additional host
USB tracing, and they do not establish RF sample-clock accuracy, calibrated
frequency, sensitivity or absolute capture-to-host latency.

The first physical telemetry-enabled image allocated a 24,712-byte block in
internal SRAM and failed at `esp_wifi_init` with `ESP_ERR_NO_MEM` before IQS
started. The telemetry-disabled 8-bit/125 ksample/s baseline then captured
562,593 contiguous complex pairs for 4.5 seconds on COM27, confirming that the
receiver profile itself still ran. The earlier IQTEL1 candidate trims only telemetry
capacity from 1,536 to 1,200 records, saving 5,376 internal bytes while keeping
the capture settings, record contents and internal IQ queue unchanged. Host
parsing rejects blocks that exceed the same 1,200-record bound. This is a
description of the earlier IQTEL1 build-level memory reduction. Its 2026-11-30
COM27 retest did pass radio
initialization, but returned before any IQS frame and did not produce a valid
telemetry block. The retained host trace and empty I/Q file do not preserve the
device's parsed IQSEND status detail; `IQTELERR` is consistent with the source
fallback and bytes read, while the exact early setup failure remains unknown.
COM27 was restored app-only to the known WiDAC image and radio-off status was
reverified. The IQTEL2 candidate removes the redundant per-record sequence
field to recover another 4,800 internal bytes while keeping 1,200 records; it
reduces the block to 14,536 bytes. It built with the pinned ESP-IDF 5.5.5
compatibility toolchain as a 663,968-byte app image, SHA-256
`4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`; see
the [build receipt](artifacts/iqs-telemetry-v2-build-receipt.json) and
[image](artifacts/esp-sdr-s3-iqs-telemetry-v2-0.1.0.bin). This v2 image has
been physically run on COM27. Radio initialization passed, then the IQS
command returned status 1 / detail 4 (`RING_FAIL_ARG` / failed `fir_setup`),
with zero elapsed capture time, frames or samples. The runner captured the
exact `IQTELERR\n` response and confirmed `RXIDLE` plus radio-off SAFEINFO.
COM27 was restored app-only to the known WiDAC image and reverified radio-off.
See the [attempt receipt](../../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json).
This confirms the telemetry buffer reduction solved the earlier init failure
but still leaves insufficient internal memory for IQS FIR setup. A dynamic
PSRAM allocation is the next *unbuilt* alternative. In the pinned IDF, an
explicit `MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT` allocation should keep this
14,536-byte telemetry block out of internal SRAM while leaving the FIR and IQS
buffers internal. The handler already allocates telemetry before radio start
and returns an error if that allocation fails. This is a proposed path, not a
measured outcome.

An alternative attempt enabled octal PSRAM and placed the full event buffer
there. The app did not link: the ESP-IDF configuration moved `_bss_end` to
`0x3fcb1360`, past the receiver's fixed RF-ring start at `0x3fcb0000` by
`0x1360`, failing the linker guard. Dynamic allocation may avoid placing the
telemetry array in static BSS, but the new link map must still pass all three
S3 layout guards. The supplied module has only package-reported 2 MiB PSRAM;
its working bus mode and usable capacity have not been independently
established. The failed candidate selected octal mode, so do not reuse that
setting by assumption. First build a small startup probe for PSRAM detection,
capability-heap availability and full-block write/read/CRC. Keep external BSS
placement disabled, use no internal fallback or DMA capability, test a forced
allocation failure before RX start, and audit the capture hot path: ESP-IDF
documents that PSRAM accesses fault while flash cache is disabled. No dynamic
PSRAM firmware had been built or flashed at that earlier handover point.

## Quad-PSRAM implementation and qualification — 2026-11-30 follow-up

The later [quad-PSRAM investigation](../../research/s3-psram-continuation-20261130.md)
establishes working 2 MiB quad PSRAM at 40 MHz on COM27 and provides a separate
qualified IQTEL2 candidate. It puts the 14,536-byte telemetry block in PSRAM
without fallback; the 16 KiB USB queue stays internal but is allocated at
runtime before radio startup to clear the fixed static-layout guard. IQS/FIR
DMA memory stays internal. All original ring guards remain enforced. Three
4.5-second captures and independent replay passed 3,297 frames / 1,687,813
complex samples with zero observed CRC/gap/drop counts. COM27 is restored to
WiDAC with radio initialization disabled. This finite COM27 result does not
qualify COM16, calibrated RF, longer capture or 80 MHz PSRAM.

Prepare a separate ESP-SDR checkout at
`3ab3b65bb62f2d9427ee33c2c3b627427e729294`, apply
`patches/safe-rx-quad-psram-adaptation.patch` and initialize its pinned ESP-DSP
submodule. The patch uses LF line endings. Then build without opening a port:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-rabbit-hole/build-psram.ps1 -FirmwareRoot <patched-checkout>
```

The [build receipt](artifacts/iqtel2-quad-psram-build-receipt.json) identifies
the measured 671,296-byte image SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.
After independent identity checking and verified app-only installation at
`0x10000`, the bounded receive command is:

```powershell
python specimens/s3-rabbit-hole/tools/run_rx_experiment.py --port COM27 --iqs-telemetry --firmware-sha256 E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA --source-patch specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-adaptation.patch --output-dir new-quad-telemetry-run
```

Restore and verify the known WiDAC image after the experiment. The earlier
internal-memory image and V4-pinned source image remain separately retained.
See the [offline replay](../s3-psram-probe/analyze_qualification.py) and
[qualification receipt](../../evidence/physical/auxiliary/s3-psram-probe-20261130/qualification.json)
for reproducible physical evidence and the journal for memory benchmark scope.

## IQS 4-bit transport and capture — 2026-12-05

The host runner rejects a nonzero first IQS sample index. The bounded receiver
profile now has a measured 4-bit / 250 kcomplex-pair/s result on enrolled
S3-A / COM16. The 16 MHz / 64 rate is the configured decimator rate, not an
independently calibrated sample clock. The running firmware reported ESP-SDR
`3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty`; the application image
SHA-256 was not read. The previously recorded
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` is a
separate IQTEL2 quad-PSRAM image and does not identify this running receiver.

The enrolled [radio-off preflight](../../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/preflight/s3-a-preflight.json)
passed before the 3-second source-off capture. The [capture receipt](../../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/com16-iqs-baud2000000-experiment.json)
records 733 valid frames and 750,206 pairs with zero CRC errors, sequence or
sample-index gaps, gap flags or drops. Both before/after `SAFEINFO` checks
reported radio off. The host delivered 750,206 payload bytes in 3.0448 s
(246,386 B/s) and 770,730 framed bytes (253,127 B/s). The raw [IQS1 capture](../../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/com16-iqs-4b_250ksps_baud2000000.iqs)
has SHA-256 `87E8411867E6E7884B01A04C51AC92A5C575A59C5DDB7D6C6A922293443AE631`;
the offline [analysis](../../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/analysis/raw-iqs-analysis.md)
validates frame lengths, CRCs, profile and sample continuity.

Two additional source-off captures bracketed the repeated source-on pilot.
They each passed with 733 frames, zero loss, and about 246 kB/s payload goodput.
Their complex AC RMS values were 0.1763 and 0.1092 LSB; the first capture was
0.1648 LSB. These low amplitudes occupy only two or three 4-bit component codes
and are quantization-limited ambient records. They do not establish sensitivity
or a noise floor.

Repeat a source-off capture without flashing firmware:

```powershell
python specimens/s3-rabbit-hole/tools/run_rx_experiment.py `
  --board-id S3-A --identity-map <private enrolled identity-map JSON path> `
  --output-dir evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/repeat03 `
  --duration-ms 3000 --baudrate 2000000 `
  --iqs-only --iqs-decimation 64 --iqs-bits 4
```

### Enrolled radio-off preflight — 2026-12-05

The new `--preflight-only` path resolved S3-A to COM16 and S3-B to COM27 from
the private enrollment map, then queried only `SAFEINFO?`, `VERSION?`, and
`CAPS`. Both returned radio off, Wi-Fi uninitialized/stopped, RX not ready,
and TX not exposed; both report ESP-SDR revision
`3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty` and the same receive-only
capabilities. It did not tune, start RX, or transmit. The application image
hash was not read from either target. See the [S3-A receipt](../../evidence/physical/auxiliary/s3-read-only-preflight-20261205/s3-a-preflight.json)
and [S3-B receipt](../../evidence/physical/auxiliary/s3-read-only-preflight-20261205/s3-b-preflight.json).
The later source-off 4-bit capture on S3-A passed and returned to radio-off.
The exact application image hash remains unknown because the preflight reads
live firmware identity, not target flash contents.

## Controlled COM12 source pilot — 2026-12-05

The source-only preflight on COM12 reports ESP8266EX / `sdr8266-tx-fixed-2412`
0.1.18, 80 MHz, 4 MiB, radio off, and `TG 0 0 0 0`. Its live firmware identity
does not attest the installed image hash. The COM21 and COM24 TX status-only
probes did not receive a TX `INFO` response; neither sent ARM or START. Their
receipts are retained under
[`s3-4bit-source-preflight-20261205`](../../evidence/physical/auxiliary/s3-4bit-source-preflight-20261205/).

The existing cross-family controller now accepts an explicit `--source-port`
and allows the known optional `RX_IQS_TEL` capability while still requiring the
full safe receive command set. The first run stopped before opening COM12
because that optional capability was rejected; the [attempt01 receipt](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt01/run-receipt.json)
records no source start. Attempt02 ran five counter-ordered 30 ms
`RAWBURST_WINDOW` pulses from COM12 during one S3-A/COM16 4.5-second IQS capture
at 8-bit / 125 kcomplex-pairs/s. All five starts passed active-gate readback,
automatic `rawburst-window-complete` stop, operator stop, and final gate-off
checks.

The source safety gate **PASSed** 5/5 pulses and the independent source postflight
reported radio off. The IQS continuity gate **FAILed**: 1,098 CRC-valid frames
contained 562,097 complex pairs, with zero sequence gaps and one known 512-pair
sample-index gap flagged in the final frame. The firmware reported one drop and
4,500,877 µs elapsed. From IQS configuration receipt to the last host frame
completion (4.5785 s), framed host goodput was 252,251 B/s and payload goodput
245,536 B/s. The gap-aware [raw-IQS analysis](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/raw-iqs-analysis/raw-iqs-analysis.md)
records 4.5914 LSB complex AC RMS for received samples and omits PSD because of
the discontinuity. This does not attribute sample magnitude to the source or
measure RF power, carrier accuracy, spectrum, sensitivity, or compliance.

The [physical receipt](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/run-receipt.json)
and [raw IQS1 stream](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/com16-iqs.iqs)
are retained; both COM12 and S3-A then passed independent read-only radio-off
postflights. Attempt02 remains a continuity failure and is not superseded by
later settings.

The controller now accepts `--iqs-decimation` and `--iqs-bits`; its S3 reader
continues consuming frames in a separate thread while the source controller
executes the bounded schedule. Attempts03 and 04 used 4-bit / 250 kcomplex-pair/s
for 4.5 seconds, with five explicit 30 ms `RAWBURST_WINDOW` pulses per run at
channel 1 / 2412 MHz. Both passed receiver integrity with 1,099 frames,
1,125,215 / 1,125,220 pairs, and zero CRC errors, sequence or index gaps,
flags, or device drops. All five pulses in each attempt passed active-gate
readback, automatic stop, operator stop and final `TG 0 0 0 0` checks. The final
S3 and source status both reported radio off. Host payload goodput was 246,672 /
246,650 B/s over 4.5616 / 4.5620 seconds; framed goodput was 253,418 / 253,395
B/s.

The two source-on offline spectra show a repeated candidate feature near
+110 kHz: +110,229 Hz / −21.153 dBFS/bin and +109,863 Hz / −20.997 dBFS/bin.
The three surrounding source-off captures had complex AC RMS 0.1648, 0.1763
and 0.1092 LSB, with strongest bins near ±122 Hz; source-on captures measured
0.9531 and 1.1211 LSB. The configured sample rate is uncalibrated, and the
source reports `measured_rf_power=false`.

The offline [event-window replay](../../evidence/offline/s3-source-event-alignment-20261205/event-alignment.md)
revalidates both raw IQS1 streams and assigns only complete 1,024-sample FFT
frames wholly inside each 30 ms source-on interval and paired gate-off control.
The event-specific TG-derived midpoint preceded the `TX_STARTING`
acknowledgement by 0.573–1.204 ms / 0.439–1.148 ms. The analyzer compares both
recorded onset markers across the signed hypothetical first-sample epoch sweep
from −5 to +10 ms. All 5/5 paired source-on window medians exceed their
gate-off median under both markers at all 16 offsets (320/320 paired
comparisons). At zero offset using `TX_STARTING` timing, source-on window median
target peaks range from 109,619 to 110,352 Hz and 10.96–20.31 LSB²/bin. The
zero-offset source-on windows contain 5–7 wholly-contained frames with
nonzero target-band peaks; the largest adjacent-control median is
0.0191 LSB²/bin. The paired gate-off median is 0.0000 LSB²/bin after mean
removal, not a calibrated noise floor. Host frame-completion receipts give
one-sided sample-zero epoch upper bounds of ≤14.94 ms / ≤10.51 ms on the
configured 250 kpair/s timebase; they do not measure the epoch or establish a
lower bound. Host frame-completion lag relative to nominal sample ends has
median 42.79 / 43.09 ms and
95th percentile 64.12 / 64.22 ms; these host delays do not calibrate the target
sample epoch.

This strengthens the observation to a repeated sample-indexed source-window
association, but the epoch sweep is a sensitivity analysis rather than clock
synchronization. The TG midpoint is inferred from a host query interval and
remaining-gate reply; its difference from `TX_STARTING` is not a bounded
uncertainty estimate. Both markers are analyzed, but true source onset and pulse
duration error remain unbounded. The result cannot
distinguish radiated RF from board-level, serial, shared-power, or host-mediated
coupling;
it does not establish absolute output power, carrier accuracy, RF bandwidth,
sensitivity, or compliance.

The read-only [target-epoch hook audit](../../research/s3-iqs-target-epoch-hook-audit-20261205.md)
traced the receiver path. It distinguishes the target's capture-enable request,
first materialized IQS output index, and later frame-enqueue timestamps. None
is a calibrated RF sample timestamp. A low-overhead, separately versioned
telemetry sidecar could record the first two software events without changing
IQS1 or startup order; it would still require justified host/target clock
correlation to reduce the source-event epoch uncertainty.

Reproduce the offline analysis from the retained pilot receipts and raw IQS1
streams:

```powershell
python specimens/s3-rabbit-hole/tools/analyze_pilot_event_alignment.py `
  --attempt-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03 `
  --attempt-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04 `
  --output-dir evidence/offline/s3-source-event-alignment-20261205 `
  --force
```

The first source-on run's [receipt](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/run-receipt.json),
[raw IQS1](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/com16-iqs.iqs)
and [analysis](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/raw-iqs-analysis/raw-iqs-analysis.md)
are preserved separately from the repeat's [receipt](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/run-receipt.json),
[raw IQS1](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/com16-iqs.iqs)
and [analysis](../../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/raw-iqs-analysis/raw-iqs-analysis.md).
The three source-off captures and analyses are under
[`s3-iqs-4b-sourceoff-20261205`](../../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/).

Reproduce the five-pulse 4-bit pilot only after the current source-only
preflight passes:

```powershell
python specimens/s3-rabbit-hole/tools/cross_family_iqs_tx_pilot.py `
  --preflight-source-only --source-port COM12 `
  --output-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt05-source-preflight

python specimens/s3-rabbit-hole/tools/cross_family_iqs_tx_pilot.py `
  --duration-ms 4500 --execute-authorized-pilot --source-port COM12 `
  --iqs-decimation 64 --iqs-bits 4 `
  --output-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt05
```

### IQTEL4 target-side sample epoch candidate

The r9 receive candidate adds an optional IQTEL4 extension while retaining the
existing IQS1 sample-frame format and the IQTEL2/IQTEL3 parser paths. With
`RX_IQS_TEL_EPOCH_V1`, the capture header records the target `t_start_us` and a
one-shot `iqs_index0_materialized_us`, sampled immediately after the first
output-index-zero IQS sample is materialized. The field is software event
timing, not an RF ADC aperture timestamp or a calibrated sample epoch. The
capture startup sequence is unchanged and no per-sample timer call is added.

The candidate source patch is
[`safe-rx-quad-psram-spool-txq-timing-r9.patch`](patches/safe-rx-quad-psram-spool-txq-timing-r9.patch).
The pinned target build was physically exercised once on S3-B / COM27 in a
bounded source-off 4.5 s receive capture. IQTEL4 parsed successfully and the
IQS1 stream had 1,099 frames / 562,629 pairs with no observed CRC, sequence,
sample-index, gap, or drop errors. The measured target software-event
difference was 785 µs; it does not calibrate sample epoch or identify an RF
aperture. S3-B was restored app-only to the qualified IQTEL2 baseline and both
S3 boards passed radio-off preflight. See the
[physical measurement](../../evidence/physical/auxiliary/s3-r9-epoch-20261205/measurement.md)
and [offline replay](../../evidence/offline/s3-r9-epoch-20261205/S3-B/raw-iqs-analysis.md).
The [counterbalanced two-board r8/r9 crossover](../../evidence/physical/auxiliary/s3-r8-r9-crossover-20261205/comparison.md)
measured the same 785 µs software-event difference on all three r9 captures
and no capture losses across the four matched runs. Its small sample does not
attribute the slight transport variation to the timer hook or qualify rare
failures.

### r10 target/host software-clock brackets

The r10 candidate adds a compile-gated `CLOCK? <sequence>` query for
`esp_timer_get_time()`. The host records causal send/receive timestamps around
each reply and takes 16 brackets before and after one bounded source-off RX
capture. [`clock_brackets.py`](tools/clock_brackets.py) solves the exact
feasible affine interval without assuming symmetric USB delay. IQS1 remains
unchanged and the queries occur outside the receive interval.

The pinned [r10 patch](patches/safe-rx-quad-psram-spool-txq-timing-r10.patch)
is built by [`build-queue-profile.ps1`](../s3-spool/build-queue-profile.ps1)
with r10, hybrid 32 KiB TX queue, timing telemetry, epoch telemetry, and
target-clock bracket enabled. Its image and receipt are
[here](../s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r10-0.1.0.bin)
and [here](../s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r10.json).
The physical [runner](run_target_clock_bracket.ps1) validates pinned inputs,
checks the enrolled board, app-only installs r10, runs a 4.5 s source-off
capture, and restores the IQTEL2 baseline in `finally`.

Physical attempt01 passed on S3-B/COM27 with 1,099 contiguous frames,
562,627 pairs, and no observed CRC, sequence, index, gap, drop, or configuration
errors. Sixteen clock brackets on each side yielded a 787 µs target software
event separation mapped to 786,863–787,055 ns on the host clock. The absolute
event intervals remain about 796 µs wide. This is not RF aperture or sample
rate calibration. Candidate, capture, restore, and final radio-off checks
passed; S3-A/COM16 also passed its read-only final baseline check. See the
[physical measurement](../../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/measurement.md),
[attempt receipt](../../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/physical-receipt.json),
and [research note](../../research/s3-target-host-clock-brackets-20261205.md).

Revalidate inputs without device access using:

```powershell
.\specimens\s3-rabbit-hole\run_target_clock_bracket.ps1 -BoardId S3-B -ValidateOnly
```
