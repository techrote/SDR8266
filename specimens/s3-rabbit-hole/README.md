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
