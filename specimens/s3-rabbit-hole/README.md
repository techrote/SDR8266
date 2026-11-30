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

The 24 KiB event buffer is allocated before `rx_radio_start()`. During IQS, the
firmware records each frame enqueue attempt's device-relative microsecond time,
sample index, sequence, queue occupancy and success/drop result. Core-0
telemetry records nonempty pump calls, accepted writes/bytes, zero-write runs,
queue high-water, FIFO-not-writable checks, and logarithmic cycle-interval
histograms. It does not log or send diagnostic data while IQS is active. After
the IQS terminal report and bounded queue drain, the firmware shuts the radio
down, then sends an `IQTEL1` block with a payload CRC, followed by `RXIDLE`.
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
`IQTEL1` block, host read trace and a hash-linked JSON receipt. The counters
can distinguish irregular enqueue timing or queue growth from regular
peripheral FIFO acceptance followed by host read batching. They cannot separate
USB endpoint, Windows buffering and Python scheduling without additional host
USB tracing, and they do not establish RF sample-clock accuracy, calibrated
frequency, sensitivity or absolute capture-to-host latency.
