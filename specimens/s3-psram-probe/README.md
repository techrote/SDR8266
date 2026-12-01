# S3 quad PSRAM probe

This independently buildable ESP-IDF 5.5.5 diagnostic validates the memory
needed for the S3 IQTEL2 telemetry experiment. It contains no Wi-Fi/PHY
initialization, NVS or flash-write calls. The minimal build excludes Wi-Fi/PHY
components. Only COM27 was operated in this round; the ESP8266s and hybrid
belong to a separate chat.

## Physical result — COM27, 2026-11-30

**PASS:** quad PSRAM at 40 MHz initializes and reports 2,097,152 physical bytes.
The capability heap reports 2,097,152 total bytes and 2,095,116 free bytes at
the test point. This resolves the previous uncertainty about working bus mode.
The earlier receiver candidate had selected octal PSRAM.

The diagnostic allocates and frees 14,536-byte, 65,536-byte and 1,048,576-byte
blocks sequentially, using only `MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT`. Each
allocation is checked as external at both ends. Zero initialization and three
address-dependent patterns pass with zero errors and host-verified FNV-1a
checksums. The 1 MiB pattern exceeds cache capacity. The external heap recovers
to the same free-byte count after every release. Forced allocation failure
returns without any radio initialization. This injection tests the diagnostic
allocation helper, not the receiver command handler.

The app is 168,688 bytes; SHA-256
`ABEDD3868915FC071B6D61375D2AFB2EAB012F8FD2C505B6BFDD3A391CB9C4FE`.
The successful app-only install and WiDAC restoration were both verified at
`0x10000`. Post-restore `metal info` confirms initialization was not attempted,
radio/driver uninitialized and RX disabled. COM27 is currently restored to
WiDAC, not running this probe.

- [Physical records](../../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-result.json)
- [Write verification and restoration](../../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-session.json)
- [Build identity](artifacts/build-receipt.json)

This validates the reported capacity and tested allocations/patterns in one
session. It is not an exhaustive full-address-space memory test, performance
benchmark, continuous stability qualification or receiver telemetry result.

## Build and operate

Use the pinned ESP-IDF commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f` and installed IDF toolchain. From
the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/build.ps1
```

The script builds without opening a port. Confirm the board identity and the
restoration image before flashing. The tested installation writes only the
application, retaining bootloader, partitions and NVS:

```powershell
python -m esptool --chip esp32s3 --port COM27 --baud 460800 --after hard_reset write_flash --flash_mode dio --flash_size 4MB --flash_freq 80m --verify 0x10000 specimens/s3-psram-probe/artifacts/s3-psram-quad-probe-0.1.0.bin
python specimens/s3-psram-probe/run_probe.py --port COM27 --image specimens/s3-psram-probe/artifacts/s3-psram-quad-probe-0.1.0.bin --output evidence/physical/auxiliary/s3-psram-probe-20261130/new-result.json
```

The host opens with DTR/RTS low, checks firmware identity and independently
validates returned records. It preserves failed records and refuses to
overwrite a receipt. Restore the known WiDAC app afterward, then verify its
`metal info` state. The tested restoration SHA-256 is
`9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`;
the local restore image is outside this specimen's tracked distribution.

## Source basis

Espressif lists ESP32-S3FH4R2 as 4 MiB quad flash plus 2 MiB quad PSRAM in its
[hardware guide](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html).
The ROM's embedded memory report is consistent with that package. The actual
working quad mode and reported size above were established by target execution.
ESP-IDF documents [capability allocation and cache access restrictions](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html).
Before receiver use, keep DMA working buffers internal, retain fixed RF-ring
linker guards, and ensure telemetry writes cannot overlap cache-disabled work.

## Memory performance and receiver integration

The completed [S3 investigation](../../research/s3-psram-continuation-20261130.md)
records the receiver integration and two standalone memory benchmark sessions.
To build the benchmark app, add `-Performance` to `build.ps1`. It writes the
separate `s3-psram-quad-perf-0.1.0.bin` and performance build receipt. After
identity-checked app-only installation, run:

```powershell
python specimens/s3-psram-probe/run_performance.py --port COM27 --image specimens/s3-psram-probe/artifacts/s3-psram-quad-perf-0.1.0.bin --output new-memory-performance.json
```

The internal/PSRAM kernels use 31 repetitions, verify every stored value and
report cycles for warm and deliberately cache-churned 12-byte record stores
plus a sequential 64 KiB store loop. Read the journal's timing/cache limitations
before interpreting the rates. No radio is initialized by the benchmark.

Replay the retained qualification without opening a port:

```powershell
python specimens/s3-psram-probe/analyze_qualification.py evidence/physical/auxiliary/s3-psram-probe-20261130 --output new-qualification.json
```
