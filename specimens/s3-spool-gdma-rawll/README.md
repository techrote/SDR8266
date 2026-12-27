# S3 GDMA raw low-level descriptor specimen

This isolated ESP32-S3 app tests repeated internal-to-PSRAM AHB-GDMA transfers while the CPU masks interrupts. It exercises direct low-level descriptor rearm, raw MMIO start/status/stop, and bounded polling. The existing `s3-spool-gdma-poll` specimen remains unchanged.

The app does not initialize Wi-Fi or the undocumented PHY and never receives or transmits RF. Startup reports radio-off state and waits for an explicit `RUN`. Data are deterministic synthetic bytes shaped as 1,052-byte IQS frames; they are not captured I/Q.

## Pinned build

- ESP-IDF 5.5.5, commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`.
- ESP32-S3, 4 MiB flash, quad 40 MHz PSRAM, 240 MHz CPU.
- Build with `powershell -ExecutionPolicy Bypass -File .\specimens\s3-spool-gdma-rawll\build.ps1`.
- The app-only image and hash-bound receipt are written to `artifacts/`.

## What this isolates

The test preallocates channels, trigger, and link lists in normal task context. It calls `gdma_link_mount_buffers()` once before the masked campaign to establish each three-descriptor chain, then returns descriptor ownership to the CPU. For each transfer, the masked path uses IRAM-marked helpers to rewrite only the descriptor buffer, size, length, success-EOF, and owner fields; issue raw LL RX/TX descriptor-address and start writes; poll raw status; and check channel park/idle, EOF addresses, and CPU descriptor ownership. It does not call the GDMA driver `start`/`stop` functions or remount links during a masked transfer. The linked-list ABI is tied to the pinned ESP-IDF `gdma_link.c` layout and guarded by size and field-offset static assertions.

Each trial moves a 1,156,004-byte synthetic workload using 137 transfers of 8,416 bytes plus a CPU tail. Twelve counterbalanced trials compare the raw-LL path with per-frame CPU copies. The analyzer checks path order, transfer counts, RX/TX DONE and EOF, EOF address equal to the terminal descriptor, zero error counts, idle channels, CPU ownership, cache sync timing, CRC, every byte, and both guards. Each masked transfer has a 0.5 s hard poll timeout. On failure, the code issues raw LL stop and polls for both channels to park/idle for at most 10 ms, restores the prior interrupt level, then reports fatal and reboots.

## Physical handling

`run_physical.py` reuses the enrolled S3 identity map, radio-off preflight, app-only installation at `0x10000`, and baseline restoration workflow from the existing GDMA specimen. It is an operator-invoked runner; firmware never starts a campaign at boot. Do not run it until the build receipt and source checks pass. Physical execution is currently **NOT-RUN**; the app has not been flashed by this specimen task.

## Evidence limits

- A passing build proves target compilation and static layout assertions only.
- A future physical pass would prove only this synthetic GDMA path on the identified board under local interrupt masking.
- It would not prove receiver-spool integration, radio timing preservation, I/Q acquisition quality, or increased end-to-end SDR throughput. Those require a distinct asynchronous receiver experiment after this low-level rearm path is physically validated.