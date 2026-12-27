# S3 spool GDMA raw polling specimen

This isolated ESP32-S3 application checks whether repeated AHB-GDMA memory-to-memory transfers can finish when the calling CPU masks interrupts and polls the hardware's raw completion registers. It compares that path with per-frame CPU copies for a synthetic 1,156,004-byte spool-shaped workload.

The specimen does not initialize Wi-Fi or the PHY. It never performs RF receive or transmit. Startup prints `SAFEINFO` and waits for an explicit `RUN`. The payload is deterministic synthetic data, not captured I/Q. Results therefore characterize memory-copy mechanics and interrupt-free polling only.

## Pinned build

- Target: ESP32-S3, 4 MiB flash, quad 40 MHz PSRAM, 240 MHz CPU.
- ESP-IDF: 5.5.5, commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`.
- Build: `powershell -ExecutionPolicy Bypass -File .\build.ps1`.
- The build creates an app-only image at `artifacts/s3-spool-gdma-poll-0.1.0.bin` and a hash-bound receipt.

## Experiment

The workload uses 1,052-byte synthetic frame-sized blocks, batches eight frames into 8,416 bytes, and uses three 32-byte-aligned descriptors per transfer. It runs 137 repeated GDMA transfers plus a 3,012-byte CPU tail. The CPU comparison copies the same fixture to all 1,099 frame extents. Both paths mask the current CPU's interrupts during each measured copy window. GDMA windows are bounded per transfer; the per-transfer raw-status timeout is 0.5 seconds and the analyzer flags any measured masked interval at or above 750 ms. The GDMA path clears and polls raw RX/TX EOF and DONE status; no callback or GDMA interrupt service is installed. It also records terminal RX descriptor-empty status, descriptor ownership, channel idle state, CRC, byte checks, guards, cache-sync cost and timing.

GDMA rows report both copy-only goodput and end-to-end goodput. The end-to-end value includes the before/after PSRAM cache synchronization; the copy-only value separates that cache work so the timing boundary is visible.

From a serial terminal, issue `RUN` only after verifying the SAFEINFO line and expected profile. The command is bounded by a 0.5-second per-transfer polling timeout. A stuck or erroneous in-flight DMA path prints a fatal record and reboots to the radio-off command prompt.

## Evidence boundaries

- Build success proves only that this source compiles for the pinned configuration.
- Physical success proves repeated synthetic M2M transfers completed under local interrupt masking on the identified S3 specimen.
- It does not prove the RX capture hook can use GDMA safely, improve end-to-end IQ spool throughput, or preserve radio acquisition timing. Those require a separate receiver integration experiment after this isolated test passes.

## Paired physical result — 2026-12-05

The finalized radio-off image (`C1196940EBF47175559D2BB07C02C8502DDFF0B5D7B860115FC7379DD9D529A9`) passed on S3-A/COM16 and S3-B/COM27. Each board completed 12 counterbalanced CPU/GDMA pairs, with 24 path rows and 137 raw-poll transfers in each GDMA trial. All data, CRC, guard, descriptor-ownership, idle-channel, and raw EOF/DONE checks passed. The runner restored the app-only IQTEL2 baseline (`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`) and passed a final radio-off preflight on both boards.

End-to-end median goodput, including both PSRAM cache synchronization calls, was 13.645 MB/s on each S3 for raw-poll GDMA, versus 7.805 MB/s for per-frame CPU copies (1.748× on each board). The longest measured interrupt-masked interval was 0.743 ms for one GDMA transfer; the CPU control masked interrupts for up to 148.119 ms over its full copy workload. These are finite synthetic internal-to-PSRAM results and do not establish receiver or IQ-spool improvement.

S3-A `physical-attempt01` remains a runner FAIL with campaign `NOT-RUN`: the monitor connected after the one-time SAFEINFO line, and its `INFO?` response repeated only the ready record. Baseline restoration and final radio-off preflight passed. The handshake was corrected before S3-A `physical-attempt02` and S3-B `physical-attempt01`.

The [paired comparison](../../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.md) and [attempt ledger](../../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/attempt-dispositions.md) bind the as-run images, transcripts, per-board analyses, restores, and failed pre-RUN attempt. Reproduce the offline paired check with:

```powershell
python specimens/s3-spool-gdma-poll/compare_gdma_poll_pair.py `
  --s3-a-attempt evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/S3-A/physical-attempt02 `
  --s3-b-attempt evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/S3-B/physical-attempt01 `
  --output-dir evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03
```
