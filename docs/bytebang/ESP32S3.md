# ESP32-S3 BYTEBANG digital-peripheral candidates

The implementation is under `specimens/bytebang-tv-001/esp32s3/` and has three
independently compiled environments: `i2s`, `spi`, and `radio_disabled`.
All boot stopped, leave output pins high impedance until an admitted finite
START, and omit Wi-Fi/Bluetooth/PHY initialization. The native-radio image
rejects ARM and START unconditionally. No target execution, physical digital
waveform, analogue composite voltage or receiving television is qualified by
this source or its target builds.

## Build and board assumptions

The manifest pins PlatformIO `espressif32@6.10.0`, ESP-IDF package `3.50400.0`
(ESP-IDF 5.4.0), Xtensa compiler `14.2.0+20241119`, esptool `1.40501.0`, CMake
`3.16.4` and Ninja `1.7.1` (Linux x86-64 package). Firmware build commands
use Linux/WSL; the host CLI itself runs natively on Windows. The initial
`1.9.0` Ninja pin failed before compilation because that registry version
provides Windows/macOS packages but no Linux x86-64 archive. The corrected
Linux package was verified against the PlatformIO registry, rather than
assuming helper-package versions were available for every host OS. The declared target is ESP32-S3 with 4 MiB flash,
DIO at 40 MHz, 240 MHz CPU, no PSRAM dependency, and native USB Serial/JTAG.
The PlatformIO board is a compile profile, not identification of an attached
DevKitC or SuperMini. Check real chip/flash/USB configuration before flashing.

```sh
python -m pip install platformio==6.2.0
pio run -d specimens/bytebang-tv-001/esp32s3 -e i2s
pio run -d specimens/bytebang-tv-001/esp32s3 -e spi
pio run -d specimens/bytebang-tv-001/esp32s3 -e radio_disabled
```

GPIO19/20 are reserved for native USB. Data GPIO4, clock GPIO5 and I2S word-select
GPIO6 are compile defaults; no external wiring is required or authorized here.
Inspect the particular board schematic before physical use: branded SuperMini
boards need not share every peripheral/LED assignment. A USB-UART-only board
needs a separately reviewed console build rather than assuming this native USB
image uses its bridge. Firmware exposes no arbitrary pin-selection command.

## Two distinct streaming paths

| Backend | Implemented behavior | Evidence limit |
|---|---|---|
| I2S DMA | Two 32-bit stereo slots, MSB format without the Philips one-bit delay, 8 DMA descriptors; prefilled ring and task-based refill | Continuous-clock candidate; absence of discontinuities requires independent physical observation |
| SPI DMA | MSB-first packed bytes through finite 1,024-byte DMA transactions | Transaction boundaries introduce clock gaps; this is not a continuous PAL output claim |
| Native radio disabled | INFO/STATUS/software BENCH and unconditional RF start rejection | Build/command boundary only, no native-radio modulation implemented |

The portable core supplies PAL625, PAL312 and TAL waveform bits plus PLASMA,
GATE, KALEIDO and TESTCARD. The admitted bit-rate requests are 2, 4, 8 and
16 Mbit/s, subject to geometry validation and a 100,000-byte frame cap. Firmware
pre-renders two whole packed frames in internal DMA-capable RAM and swaps only
at source-frame boundaries. If rendering is slower than output, the previous
frame repeats and its repeat counter rises; the output scheduler does not stop
to wait for a newly rendered visual. This prioritizes stable scheduling over an
unproven animation rate. Each precomputed frame begins with a reset encoder
state, and repeats replay that packed frame. The portable core supports state
carry between lines, but this S3 buffering policy does not preserve sigma-delta
error/PDM phase across independently generated animation frames. This is a
monochrome candidate limitation, not a phase-continuous colour output claim.
Benchmarks report software generation cost including
cooperative yields and checksum work, not pure renderer cycles.

For I2S, requested sample rate is `bit_rate/64`; MCLK is requested at 256 times
that sample rate from PLL160M, thus four times BCLK. A 16 MHz BCLK request uses
250 k stereo samples/s and 64 MHz MCLK. The ESP-IDF fractional clock divider
chooses the clock; it has not been physically measured here. This is independent
of the ESP8266's high-rate modes. The hardware stream consumes native 32-bit
words MSB-first, so portable MSB-first bytes are converted to host-endian words
before queueing. SPI consumes the portable bytes directly.

SPI queries `spi_device_get_actual_freq` and reports driver-computed kHz. That
number excludes transaction gaps and is not measured continuous goodput. The
telemetry labels a physically observed bit rate null. No undocumented claim
that S3 I2S runs at ESP8266's nominal 80 Mbit/s is made.

## Stop, resource and recovery behavior

ARM accepts 1–30,000 ms and expires after five seconds. START consumes the arm
once and rejects stale/missing arms. Resource allocation and first-frame
rendering happen before output enable. Insufficient internal DMA memory fails
without starting output. Configuration changes are stopped-only and invalidate
an existing arm. BENCH also consumes any pending arm before parsing or execution. Invalid arms and malformed/overlong commands also disarm.
An overlong/nonprintable command requests stop. START acknowledges creation of
the finite worker, rather than successful peripheral initialization: inspect
STATUS for last_error, queue_overflows and completion counters. A zero SDK error
alone does not qualify waveform timing.

The worker checks stop and the finite deadline between driver operations.
I2S writes wait at most 20 ms; SPI queue/result waits are bounded to 20 ms each.
The software deadline is therefore **not an exact physical output cutoff**;
stop latency includes an in-flight bounded operation and cleanup. If a SPI
completion times out, outputs are detached and the chip restarts into stopped
boot, preserving the requirement that a DMA descriptor not outlive its stack
storage. A physical watchdog/stop test remains NOT RUN.

I2S DMA buffers auto-clear after completion. The queue-overflow callback
increments a counter and requests fail-stop. This is a conservative scheduling
fault indicator; it cannot independently count every physical output underrun.
`underruns` is therefore null and telemetry names the limited detector. Driver
errors, repeated frames, submitted bytes and DMA completions are separate.
No callback or host counter is promoted into an independently observed waveform
measurement. STOP acknowledges a request; poll STATUS for the software STOPPED
state. Re-arm explicitly after any stop.

## Serial protocol

Commands are uppercase ASCII, at most 159 characters excluding LF. A single
CR is accepted immediately before LF for CRLF compatibility; embedded or repeated
CR, NUL, other control bytes and non-ASCII bytes are rejected. Replies are one-line JSON with protocol
`BYTEBANG/1`, `ok`, command and backend. The interface contains no RF commands.

```text
INFO
STATUS
CONFIG TAL PLASMA PDM 160 120 16000000
BENCH 625
ARM 1000
START
STATUS
STOP
```

Supported selections are `PAL625|PAL312|TAL`,
`PLASMA|GATE|KALEIDO|TESTCARD`, and `PWM|PDM|SIGMA_DELTA`.
BENCH permits 1–4,096 lines, uses no waveform peripheral, and reports elapsed
microseconds, generated bytes and FNV-1a checksum. INFO includes firmware,
SDK, board-family and USB assumptions; it deliberately omits private chip IDs.
STATUS distinguishes requested bitrate, optional driver-computed SPI clock,
physically observed bitrate null, software elapsed time, submitted bytes,
completed DMA blocks, render duration/repeats, internal free/minimum heap,
errors and radio-disabled state. CPU utilization, drops and physical underruns
remain null where no measurement exists.

A host that uploads this image must separately retain source commit, firmware
SHA-256 and exact build settings. INFO is a capability response, not proof that
a host-supplied hash matches installed flash.

## LCD_CAM and parallel alternatives

ESP32-S3 LCD_CAM offers parallel pixel streaming, potentially attractive for
parallel amplitude code words or a single selected bit-lane. The public RGB
LCD driver consumes a set of clock/control/data pins and frames data according
to panel timing. This mission does not call it a free serial one-bit substitute:
one-bit serialization, data-lane mapping, blanking and electrical reconstruction
need separate experiments. PSRAM-backed EDMA competes with CPU access, and
insufficient bandwidth can corrupt output. No LCD_CAM target specimen or
performance result is claimed here.

The current internal-RAM full-frame approach avoids mandatory PSRAM but limits
maximum rate/frame geometry. A successor can compare scanline/strip refill,
precomputed scene dictionaries, carefully verified low-level DMA ownership and
LCD_CAM lane packing. It should measure waveform continuity and CPU/DMA
contention before choosing the production streaming architecture.

## Primary references

Immutable source pins: ESP-IDF 5.4 tag resolves to
`67c1de1eebe095d554d281952fde63c16ee2dca0`; PlatformIO espressif32 v6.10.0
resolves to `4d72e44ebe60c2fde58496f9a72a0e0dd4861cf7`. The installed PIO
framework package remains separately identified by package version and build
receipt. These are different provenance identifiers.

- [PlatformIO v6.10.0 manifest](https://github.com/platformio/platform-espressif32/blob/4d72e44ebe60c2fde58496f9a72a0e0dd4861cf7/platform.json) identifies its SDK and compiler packages.
- [ESP-IDF 5.4 S3 I2S guide](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32s3/api-reference/peripherals/i2s.html) specifies slots, clocks, preload and DMA lifecycle.
- [Pinned I2S common API](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_driver_i2s/include/driver/i2s_common.h) defines callbacks and buffer auto-clear.
- [Pinned I2S standard API](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_driver_i2s/include/driver/i2s_std.h) defines MSB format and MCLK settings.
- [ESP-IDF 5.4 S3 SPI guide](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32s3/api-reference/peripherals/spi_master.html) separates transaction overhead from shift-clock duration.
- [Pinned SPI API](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_driver_spi/include/driver/spi_master.h) defines actual-clock query and bounded queue/result waits.
- [ESP-IDF 5.4 RGB LCD guide](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32s3/api-reference/peripherals/lcd/rgb_lcd.html) describes data pins, memory bandwidth and underrun behavior.

Physical evaluation must begin with identified board and current applicable
flash permission. USB-only operation cannot independently qualify the pin
waveform, composite electrical levels or an RF television receiver. Leave those
gates NOT RUN/BLOCKED until appropriate observation is available; never attach
an unconditioned GPIO to a 75-ohm television input.
