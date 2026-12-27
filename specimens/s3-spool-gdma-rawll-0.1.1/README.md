# S3 GDMA raw low-level descriptor specimen 0.1.1

This isolated ESP32-S3 app tests repeated internal-to-PSRAM AHB-GDMA transfers while the CPU masks interrupts. It exercises direct low-level descriptor rearm, raw MMIO start/status/stop, and bounded polling. The existing `s3-spool-gdma-poll` specimen remains unchanged.

Version 0.1.1 adds a one-tick task delay between completed benchmark rows. This gives the CPU0 idle task an opportunity to service the task watchdog; the delay is outside the measured copy and interrupt-masked windows. Its analyzer also reports IDF task-watchdog trigger lines instead of silently ignoring them. The copied 0.1.0 image and receipt are retained in `artifacts/` as the exact paired predecessor specimen.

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

`run_physical.py` reuses the enrolled S3 identity map, radio-off preflight, app-only installation at `0x10000`, and baseline restoration workflow from the existing GDMA specimen. It is an operator-invoked runner; firmware never starts a campaign at boot. It writes to a separate v0.1.1 evidence root and private log prefix, preserving the completed v0.1.0 attempts. Both boards have now passed a bounded campaign and baseline restoration. The immutable build receipt retains `physical_execution: NOT-RUN` as build metadata; the per-board physical receipts are authoritative for the runs. The README was updated after image creation, so its current hash differs from the as-flashed receipt's documentation hash; the candidate-build receipt copied into each attempt preserves the exact as-flashed source manifest. No firmware source, build configuration, or host runner changed after the candidate was built.

## Evidence limits

- A passing build proves target compilation and static layout assertions only.
- The physical passes below prove only this synthetic GDMA path on the identified boards under local interrupt masking.
- They do not prove receiver-spool integration, radio timing preservation, I/Q acquisition quality, or increased end-to-end SDR throughput. Those require a distinct asynchronous receiver experiment.

## Paired physical result — 2026-12-05

The 195,824-byte v0.1.1 image SHA-256 is `5F1B7963E3E000E5F8190B29489156295A897D235CFD5CF9FA87A11C9AA8841E`. It built with ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`; the source-manifest SHA-256 at build time is `A2F6C9206ABE6BD5EC1956DD74ACD894E5BE7167E5B6D92D5F827E4F946D26E4`.

S3-A/COM16 and S3-B/COM27 each passed baseline preflight, ROM identity and 4 MiB flash checks, app-only install, explicit 12-trial/24-row campaign, baseline restore, and final radio-off preflight. Both campaigns moved the same 1,156,004-byte synthetic workload. All 137 transfers per GDMA trial reported RX/TX DONE and EOF, zero DMA errors and descriptor-empty events, idle channels, CPU-owned descriptors, terminal EOF addresses, valid CRC/data, and intact guards.

The repeated v0.1.0 runs had three CPU0 `IDLE0` task-watchdog trigger events on each board. Version 0.1.1 yields for one RTOS tick between path rows and its analyzer explicitly counts watchdog events. Both v0.1.1 transcripts contain zero watchdog triggers. The yield did not change measured medians: CPU per-frame copy 7,804,984 B/s and raw-LL burst-32 GDMA 13,935,986 B/s (1.785524× including cache sync) on both boards. Raw-LL copy-only medians were 14,295,523.5 B/s (S3-A) and 14,295,519 B/s (S3-B). Median of each trial's longest masked transfer was 135,555 / 135,552 cycles, about 0.565 ms at 240 MHz.

The receipt-checked [paired comparison](../../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/pair-comparison01/comparison.md) records all four physical receipts and transcript hashes. Per-board records are in [S3-A](../../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/S3-A/physical-attempt01/) and [S3-B](../../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/S3-B/physical-attempt01/). These are radio-off synthetic internal-to-PSRAM copy results, not receiver or IQ-spool throughput.

