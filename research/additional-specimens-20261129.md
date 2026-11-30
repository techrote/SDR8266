# Additional connected specimens — 2026-11-29

Exploratory inventory of three USB devices added on 2026-11-29. This is not a new qualification programme. Initial discovery was read-only. The owner confirmed COM12 is identical to the ESP8266 board type used in this campaign and COM16 and COM27 are identical to the S3 model/make used for WiDAC and the other recorded S3 work. On 2026-11-29 the owner explicitly authorized ROM-mode identification and firmware flashing on these boards without requiring flash backups. Each port has a single assigned operator. The total current campaign inventory is three ESP8266 boards, two ESP32-S3 boards, and one separate RP2040/ESP8285 hybrid.

## COM12 — reported ESP8266 candidate

Windows Plug-and-Play enumeration reports a WCH CH340 USB-to-UART bridge (VID:PID `1A86:7523`) at COM12. ROM identification confirmed ESP8266EX, a 26 MHz crystal and 4 MiB flash (JEDEC `C4:6016`). The pinned TX 0.1.16 fixed-source image (289,104 bytes; SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34`) was installed with the ESP-12E, 80 MHz CPU, 4 MiB DOUT/40 MHz profile and esptool hash verification passed. Postflight reports firmware 0.1.16, radio off, tone gate off, PBUS teardown and manual/Wi-Fi shutdown checks passed. The sanitized provisioning record is [here](../evidence/physical/auxiliary/esp8266-com12-tx0116-provisioning-20261129T223603Z.json). In the paired S3 experiment below, COM12 emitted one explicit fixed profile-0 ASK frame and returned a frame-complete radio-off record with all shutdown checks passing.

COM12 is available as the dedicated fixed-frame 2.4 GHz reference source and is radio-off after that one bounded run.

This is the historical 2026-11-29 state. A later read-only COM12 query on
2026-11-30 reports ESP8266EX rawburst 0.1.4 at 160 MHz, with radio off; the
installed flash image was not read or hash-verified. See the
[current identity receipt](../evidence/physical/auxiliary/esp8266-com12-20261130/identity-receipt.json)
and [current specimen note](auxiliary-esp8266-com12-20261130.md).

## COM16 — reported ESP32-S3 candidate

Windows enumeration reports Espressif USB Serial/JTAG CDC plus WinUSB JTAG (VID:PID `303A:1001`). The owner confirms this is the same S3 model/make as the WiDAC and previously recorded S3 boards. ROM identification confirmed ESP32-S3 QFN56 revision 0.2, 40 MHz crystal, 4 MiB embedded XMC flash and 2 MiB package-reported PSRAM capability. The ROM flash ID was `0x46:0x4016`; PSRAM capacity was not independently measured. The matching finite-receiver image was built from exact WiDAC source commit `b1b1337317b077f31752557f1318417774e07873` and installed; bootloader (20,848 bytes; SHA-256 `B12B573BE4147D061CFD366C79E82DCAC5B83D39A83B453EFC87E80489913724`), partition table (3,072 bytes; SHA-256 `64B0450EB90AB040CF6BA74F734A47DAD4A5B792DF61EB6633565EAAD7480A8C`) and app each passed esptool hash verification. The app is `s3_metal_snapshot.bin`, 584,560 bytes, SHA-256 `9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`, with source digest `95940fe8ab260e3d4820f4bbea0d1f66ba5c00e463c01994a80572e381e17bb1` and SDK SHA `b774170ff46c393eeb5e495ea37936038d3f4f4f`. The configured flash layout is 4 MiB DIO/80 MHz; PSRAM initialization is disabled. After an initial hard reset left it in ROM, a ROM-only watchdog reset returned the app. Read-only `metal info` verified the exact image and idle startup. The app then ran one `WiFi_NULL` finite snapshot session and was later verified back at idle startup; no direct-PHY test was run. The precise GPIO0 strap state remains unmeasured.

## COM27 — second ESP32-S3

The owner confirmed this is a second identical S3, connected in ROM boot mode. A separate ROM query positively identifies the same ESP32-S3 QFN56 revision 0.2, 40 MHz crystal, 4 MiB embedded flash and 2 MiB package-reported PSRAM capability. It received the exact COM16 bootloader/partition/app bundle with DIO/80 MHz/4 MiB arguments, and esptool verified all three region hashes. Read-only `metal info` verified the exact image and radio-uninitialized startup before use; it then ran the same one-snapshot baseline/active session and was verified back at idle startup afterward. Its provisioning record is [here](../evidence/physical/auxiliary/esp32s3-com27-widac-rx-provisioning-20261129T2248Z.json).

The inspected [WiDAC-ESP32S3-SDR source snapshot](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/b1b1337317b077f31752557f1318417774e07873) provides the finite snapshot implementation used on both boards. It returns bounded snapshots of up to 16,380 native words (I10, negative-Q10 and metadata); nominal 16/40/80 MS/s settings correspond to arithmetic horizons of approximately 1.024/0.410/0.205 ms. Data is exported as CRC-checked blocks over USB Serial/JTAG. The physical result below establishes a bounded capture/export path on COM16/COM27, not continuous streaming or calibrated bandwidth.

The two S3s provide a matched receiver pair for comparing one fixed ESP8266 source frame. Representation, capture path, host transport, firmware image and stimulus remain explicit; nominal internal rates are not host-delivered rates. Potential RP/DSP or USB-audio work remains exploratory.

## Counter-ordered COM12 to COM16/COM27 finite captures — 2026-11-29 22:59 and 23:11 UTC

Both S3s used the pinned `s3-metal-snapshot` image, `WiFi_NULL` RX initialization, requested tune 2412 MHz / 0 kHz / gain index 40, and one 16,380-word capture at the nominal 16 MS/s setting per baseline and active cohort. Each capture is 65,520 bytes with a nominal 1,023.75 µs horizon. Across the two sessions, all eight snapshots passed exact-length, CRC32, trailing-LF, tail-canary, register-restoration and zero-transfer-failure checks.

Each session used one explicit 1.2 s COM12 fixed ASK profile-0 frame (`55 d3 01 a5 f5`, nominal channel 1 / 2412 MHz); `TX_STOPPED` reported frame complete, all shutdown readbacks passed and maximum symbol lateness was 22 µs. The first order was baseline then active; the second reversed it. The active/baseline complex-code RMS ratios were 3.618× and 87.939× on COM16, and 1.845× and 75.568× on COM27. All four paired directions were positive across both orders. The source-off baseline RMS itself moved 8.76× on COM16 and 10.68× on COM27 between sessions, showing large session/ambient variation. ASK/APWR controls and native S3 codes are not calibrated RF units. These two single-snapshot pairs are **INCONCLUSIVE** for source attribution or ASK decoding; they do not establish calibrated signal level, frequency response, sensitivity, spectrum or continuous streaming.

After both sessions, DTR/RTS-low `metal info` queries confirmed each exact app at radio-uninitialized startup (`init_mode=none`, no initialization, RX not ready, Wi-Fi driver/NVS disabled, zero transfer failures and no continuous capture). The first esptool cleanup attempt returned code 1 but was followed by this passing status check. The second run's initial status probe collided with USB re-enumeration; the same COM ports reappeared and the later read-only probes passed. The hash-checking [counter-order analysis receipt](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json), [first session](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/) and [reversed-order session](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/) preserve the results and raw samples.

## Safe continuation

COM12 and both S3s are now verified back in radio-off/idle states. The two counter-ordered sessions consistently show larger uncalibrated native-code magnitudes in the source-enabled snapshots, but source attribution remains INCONCLUSIVE because each condition had one finite window per session and baseline levels varied greatly. Do not reallocate COM21, COM24, or the separately tracked RP2040/ESP8285 specimen. Further S3 work should use repeated randomized captures or a known attenuated stimulus, without making this an additional qualification programme.

## COM16/COM27 present-state and preservation check — 2026-11-29/30

Windows re-enumeration mapped COM16 and COM27 to Espressif USB Serial/JTAG CDC (`303A:1001`). Read-only ROM probes confirmed both are ESP32-S3 QFN56 revision 0.2, 40 MHz crystal, 4 MiB embedded XMC flash, and 2 MiB package-reported PSRAM. Both were in ROM download mode at the start of this check. Private full-flash reads of exactly 4 MiB were size- and SHA-256-verified outside the repository. On each, the bootloader, partition table, and app regions match the recorded `s3-metal-snapshot` image hashes above; the private dumps and full-flash digests are not published.

The documented ROM watchdog reset returned both devices to the existing app without a flash write. After USB re-enumeration, read-only `metal info` on both confirmed source commit `b1b1337317b077f31752557f1318417774e07873`, ESP-IDF 5.5.5, 240 MHz, `init_mode=none`, `initialization_attempted=false`, `initialized=false`, `direct_rx_enabled=false`, `wifi_driver_initialized=false`, `nvs_enabled=false`, `rx_ready=false`, zero transfer failures, and `continuous_capture=false`. esptool reported a Windows port-configuration exception after each watchdog reset, but the same COM ports reappeared and the subsequent app identity/status queries passed. No PHY initialization, receive capture, flash modification, or transmission was performed during this check.

The next useful cross-family experiment is a radio-disabled S3 replay of the ESP8266 foundation 17-tap float/Q15 FIR benchmark on both specimens, through native USB Serial/JTAG command/result I/O. It would compare target cycle counts, fixed scratch/heap use, and numerical error using the same deterministic 256-sample vector; no existing S3 benchmark currently closes this compute-comparison gap. A fresh physical RX comparison is not proposed until an owned RF stimulus is within the assigned hardware scope. The current S3s remain on the verified WiDAC snapshot image while that plan is reviewed.

## Radio-disabled S3 versus ESP8266 scalar FIR comparison — 2026-11-30

Built and ran `s3-dspbench` 0.1.0 on COM16 and COM27 over USB Serial/JTAG. The firmware contains only the deterministic 17-tap scalar float/Q15 FIR specimen and two bounded serial commands; startup and all measurements reported `init_mode=none`, Wi-Fi driver false, PHY initialization false and no RF initialization call. The main task was pinned to S3 core 0. No RF capture, PHY initialization or transmission occurred. The target used ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GCC 14.2.0, `-O2 -fno-fast-math -ffp-contract=off`, 240 MHz, 4 MiB DIO/80 MHz flash and disabled PSRAM. Its generated partition table SHA-256 exactly matches the existing WiDAC partition table. The linked image contains no Wi-Fi object files; one generic `esp_phy/phy_override.c` object is present for efuse/temperature-sensor symbols, with no PHY initialization symbol or call.

Both boards produced the host-oracle CRCs exactly: input `0221b2a1`, float output `5ceeb33a`, Q15 output `71b93792`; float-to-Q15 error was 0.354208 RMS and 0.962891 peak LSB. The matched batch is 8 passes × 256 outputs × 17 taps, with seven alternating raw cycle intervals per kernel:

| Target | Clock | Float median cycles | Q15 median cycles | Batch time from CCOUNT |
|---|---:|---:|---:|---|
| ESP8266 Board A | 80 MHz | 5,849,224 | 472,566 | 73.12 ms float; 5.91 ms Q15 |
| ESP8266 Board B | 80 MHz | 5,849,222 | 472,566 | 73.12 ms float; 5.91 ms Q15 |
| ESP32-S3 COM16 | 240 MHz | 441,409 | 353,974 | 1.839 ms float; 1.475 ms Q15 |
| ESP32-S3 COM27 | 240 MHz | 441,461 | 355,248 | 1.839 ms float; 1.480 ms Q15 |

For this kernel and exact batch, the S3 cycle-count-derived elapsed time is about 39.8× lower for float and 4.0× lower for Q15 than ESP8266 Board A. Q15 is only about 1.25× faster than float on S3, compared with 12.38× on ESP8266; the S3's FPU changes the preferred implementation for this workload. These are target CCOUNT measurements normalized by configured CPU clocks, not host-timed end-to-end throughput or a general modem/DSP benchmark. Toolchains, runtime and architectures differ. Scratch is identical at 2,112 bytes float and 1,056 bytes Q15. The S3 reported 375,232 bytes free internal 8-bit heap and a 319,488-byte largest block before and after each run; the ESP8266 foundation firmware reported 47,848 bytes free heap. Those whole-runtime heap figures are not directly comparable.

The command/response round trip was 42.8 ms on COM16 and 46.2 ms on COM27; it includes USB, scheduling and JSON transport and is not a streaming-rate measurement. All raw cycle arrays, target INFO, bounded responses and host-oracle values are in the [pair result receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json). The reproducible [build receipt](../evidence/build/s3-dspbench-0.1.0.json), [firmware image](../specimens/s3-dspbench/artifacts/s3-dspbench-0.1.0.bin), and [specimen runbook](../specimens/s3-dspbench/README.md) preserve the executable procedure.

After the comparison, both boards were restored using app-only writes at `0x10000` from the matching original app region in the private verified full-flash reads. `esptool 4.14.0 --verify` passed for both writes; neither bootloader nor partition table was written. Read-only `metal info` then verified the exact WiDAC source commit/digest, radio-uninitialized startup and zero transfer failures on both. See the [restore verification receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json). COM16 and COM27 are back on `s3-metal-snapshot`, idle and radio-off.

## Read-only ESP-SDR S3 source review — 2026-11-30

Inspected [ESPARGOS/esp-sdr](https://github.com/ESPARGOS/esp-sdr/tree/3ab3b65bb62f2d9427ee33c2c3b627427e729294) at exact commit `3ab3b65bb62f2d9427ee33c2c3b627427e729294` (GPL-3.0); its pinned `esp-dsp` submodule is `a53a0756833c045311ea1d79a2badf495cdfde4c`, and its S3 profile requests ESP-IDF commit `25fe69f946311abdaf9ad56591f25fedbc20ac98`. Relevant source is `main/targets/esp32s3/receiver.c`, `main/common/ring_capture.c`, and the upstream [`iq-stream.md`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/iq-stream.md) and [`spectrum.md`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/spectrum.md). This directly targets the COM16/COM27 chip family and native USB Serial/JTAG path.

The source exposes three different receive products that must not be conflated: bounded raw `CAP16`/`CAP20` snapshots; `SPEC`, which analyzes selected windows of a continuously running ring but does not deliver every I/Q sample; and S3-only `IQS`, which rotates three internal SRAM banks, uses the second core for two-stage FIR decimation, then sends indexed `IQS1` frames over native USB. `IQS` supports 16/40/80 MS/s internal settings, decimation 64–1024, 4/8/16-bit components and phase rotation at fs/4; output headers carry sequence/index, gap/drop flags, gain, shift and CRC. At 16 MS/s, its nominal 8-bit/decimation-64 output is 250 kcomplex-samples/s. Upstream documentation reports 60-second gap-free runs at 250 kS/s for 4/8-bit and 125 kS/s for 16-bit; it reports about 80% delivery at 16-bit/250 kS/s. These are upstream-reported measurements, not measurements on these S3 specimens.

The installed WiDAC `s3-metal-snapshot` image is a separate finite-snapshot path; its provenance explicitly says no continuous ring/FIR/FFT was imported. The ESP-SDR ring and `IQS` code therefore offer a concrete next S3 receive experiment, while the S3 result does not transfer to ESP8266 acquisition. A future adaptation should compare `IQS` with the already measured finite WiDAC snapshot and the ESP8266 raw-burst path using sample-index/gap/CRC and host-goodput evidence. Reuse of upstream implementation code also carries its GPL-3.0 license obligations.

Do not flash the reviewed upstream image unchanged: its `app_main()` unconditionally initializes NVS and Wi-Fi, selects NULL mode, starts the driver, enables promiscuous receive, tunes channel 1 and calls `prepare_rx()` before serving commands. That startup behavior differs from the currently installed WiDAC image's verified `init_mode=none` startup and violates the radio-off default needed for controlled admission. Any adaptation must restore an explicit safe-off startup and bounded operator-controlled receive before a physical run. The S3 profile also pins a different ESP-IDF revision than the current WiDAC snapshot build. This source review was read-only: no build, flash, RF initialization, capture or transmission was performed; both S3s remain restored and idle.

### S3 app-image provenance caveat

During the DSP-bench restoration review, the specialist's locally reviewed WiDAC app artifact was reported with SHA-256 prefix `0AAEB8…`, which differs from the exact app-region SHA-256 `9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D` verified on both boards. The relative path `sdr-metal-reviewed/rx/s3_metal_snapshot.bin` was not present at the repository root used for that check, and the full hash for the differing local artifact was not retained, so its contents cannot now be compared. The restore writes came from identical app regions in the private full-flash reads and passed esptool verification. The provenance evidence supports that restoration path; it does not establish that the unavailable local artifact was flashed or byte-identical to the board app.

## ESP8266 port re-enumeration — 2026-11-30 01:08–01:17 UTC

The first `Win32_SerialPort` query listed the Espressif USB Serial/JTAG ports
but omitted the three WCH CH340 ports. `Get-PnpDevice -Class Ports -PresentOnly`,
`pnputil /enum-devices /class Ports /connected`, and .NET
`SerialPort.GetPortNames()` showed COM12, COM21 and COM24 as connected CH340
devices. ROM-only esptool 4.14 `chip_id` and `flash_id` probes confirmed each
is an ESP8266EX with a 26 MHz crystal and 4 MiB flash; unique chip identifiers
are intentionally not published.

Status-only probes then reported COM21 / Board A on rawburst 0.1.3, 80 MHz,
map-safe and radio off; COM24 / Board B on fixed TX 0.1.18, channel 1 / APWR32 /
ASK63, radio and tone gate off; and COM12 on fixed TX 0.1.16, radio and Wi-Fi
off. COM21 and COM24 completed a second bounded cadence run with 25 source-stop
checks and passed final radio-off probes. No firmware was flashed during this
re-enumeration; the status of COM12 remained unchanged. The three ESP8266 ports
are therefore available to future research, but this same-pair repeat does
not provide an independent receiver-board replication.
