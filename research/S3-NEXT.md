# Luna handover — S3 PSRAM spool

**Current step:** `S3-PSRAM-SPOOL-001` implementation and finite capture are complete. The live-stream/spool comparison and a ten-capture-per-profile queue-capacity sweep are complete. The queue result is **PROMISING, still inconclusive for general reliability**. S3-B was restored to the qualified baseline; both S3s are radio-off in normal application mode.

This entry point covers the ESP32-S3 pair only. The three ESP8266s and the RP2040/ESP8285 specimen belong to the other chat. Keep their ports closed. The S3 build and physical work are tracked on `campaign/s3-spool-preparation`, Draft/HOLD PR #20. The upstream source remains read-only.

## Current boards

| Board | Last verified port | Current app | State |
|---|---|---|---|
| S3-A | COM16 | qualified quad-PSRAM IQTEL2, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` | Baseline control; read-only status PASS in [final preflight](../evidence/physical/auxiliary/s3-spool-20261130/final-preflight-S3-A/preparation.json) |
| S3-B | COM27 | same qualified baseline image | App-only restore verified at 16:09:41Z; SAFEINFO radio-off; spool capability absent; final read-only status PASS in [queue sweep preflight](../evidence/physical/auxiliary/s3-txq-sweep-20261130/final-preflight-S3-B/preparation.json) |

Resolve the private USB identity map at `C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json` before opening a device. COM labels are locators only. Public deployment and capture receipts are under `evidence/physical/auxiliary/s3-spool-20261130/`; private identity values and esptool logs remain outside Git.

## Implementation and test state

The fixed profile is 4.5 s, 16 MHz internal input, decimation 128, nominal 125 kcomplex pairs/s, 8-bit I/Q, 40 MHz quad PSRAM. The 1,262,400-byte spool has 32-byte guards. The 14,536-byte telemetry block is separate. DSP/FIR/DMA and the 16 KiB live USB queue remain internal. The candidate app is 675,936 bytes, SHA-256 `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`.

The [spool specimen README](../specimens/s3-spool/README.md) contains the implementation, command grammar, build instructions, recovery instructions and receipts. The [current build receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt.json) records exact upstream/toolchain identities, fixed timestamp, image hash and linker margins. The [as-flashed receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt-as-flashed-20261130.json) and preserved [as-flashed patch](../specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-as-flashed-20261130.patch) identify the actual physical candidate. A deterministic rebuild reproduced its image hash byte-for-byte.

Focused preparation, envelope, telemetry and comparison tests: **54 PASS** under the pinned ESP-IDF Python 3.12 environment. The hybrid r6 target firmware rebuilt under the pinned IDF with linker guards intact. These tests and the build do not replace physical evidence; physical results are summarized below.

## Physical results

**First spool gate: PASS.** The first capture on S3-B retained 1,099 IQS1 frames / 562,616 complex pairs during 4,500,940 µs. A full guarded 1,262,464-byte PSRAM allocation passed pattern/write/read/CRC checks. Free PSRAM moved from 2,070,968 bytes to 793,012 bytes; the pre-allocation largest block was 2,064,384 bytes, leaving more than the required 256 KiB reserve. There were no drops or overflows. IQS1 framing, contiguous indexes, full-stream CRC, all guard checks, receiver teardown, post-capture export, discard and final radio-off checks passed. See [first capture receipt](../evidence/physical/auxiliary/s3-spool-20261130/first-S3-B/receipt.json).

**Matched live/spool pilot: INCONCLUSIVE for comparative reliability.** The predeclared order `stream–spool / spool–stream / stream–spool` ran on the same S3-B app image, with radio-off checks between sessions. Spool passed 3/3 runs with zero drops. Live streaming passed 2/3; one run had two dropped frames while queue high-water hit 16,384/16,384 bytes. The other live runs had zero drops at 15,900 and 14,716 bytes high-water. All spool artifacts were hash-checked and independently re-decoded by the analysis tool. See [comparison summary](../evidence/physical/auxiliary/s3-spool-20261130/comparison-summary.json) and individual run receipts in the same directory.

This is a useful observed live-queue failure mode and a working deferred-export path. It is not a reliability qualification: there were only three ambient-input runs per mode, and the RF samples were not identical. Export delivered about 1.156 MB in 4.594 s after RX had stopped (~251.7 kB/s). This does not establish continuous capture throughput, calibrated sample rate, RF sensitivity, bandwidth, amplitude or signal quality. No TX or external transmitter was used.

S3-B was restored to the qualified baseline app-only at `0x10000`, ROM identity and 4 MiB flash rechecked, application hash/write verified, then SAFEINFO/VERSION/CAPS checked. S3-A remains the baseline control. No bootloader, partition, NVS or OTP region was written.

**Queue-capacity sweep: PROMISING, not a reliability qualification.** Ten captures per profile ran on the same S3-B and host with the 4.5-second / 125 kcomplex-pair/s IQTEL2 profile. Internal-only 16 KiB passed continuity in 4/10 runs and dropped 9 frames across 6 runs; queue high-water was 14,770–16,380 bytes. The 32 KiB hybrid queue (16 KiB internal + 16 KiB PSRAM) passed 10/10 with zero drops, CRC errors, sequence gaps, sample-index gaps, or gap/drop flags. Hybrid queue high-water ranged 13,816–20,016 bytes, with several captures exercising the PSRAM spill segment. Framed goodput overlapped (internal 251.9–252.6 kB/s; hybrid 251.8–252.9 kB/s), so this result points to burst absorption rather than higher steady USB throughput. See the [gzip-verified comparison summary](../evidence/physical/auxiliary/s3-txq-sweep-20261130/comparison-summary-gzip-verified.json), [host-trace compression manifest](../evidence/physical/auxiliary/s3-txq-sweep-20261130/host-trace-compression-manifest.json), per-run receipts and raw IQS artifacts in the same directory.

The all-internal 32 KiB r5 candidate was rejected after Wi-Fi startup: internal free heap was 16,572 B against the 20,480 B minimum. Receiver sampling never began; the firmware returned RXIDLE and SAFEINFO verified radio-off. The [interpretation sidecar](../evidence/physical/auxiliary/s3-txq-sweep-20261130/pilot-txq32768-r5-run01/interpretation.json) records the post-Wi-Fi gate phase, omitted by the first host receipt. Both profile images were app-only flashed and identity/hash verified. After the final trial S3-B was restored to the baseline, with read-only preflights PASS on [S3-A](../evidence/physical/auxiliary/s3-txq-sweep-20261130/final-preflight-S3-A/preparation.json) and [S3-B](../evidence/physical/auxiliary/s3-txq-sweep-20261130/final-preflight-S3-B/preparation.json). No TX or external transmitter was used.

## Next useful experiment

The next step is a measure-only hybrid-queue diagnostic on S3-B. Record bounded maxima/histograms for consecutive USB FIFO-not-writable burst duration, pump interval/work time, queue occupancy and producer enqueue intervals; retain host read-batch sizes and drop/gap/CRC/drain/radio-off checks. Run telemetry-off and telemetry-on captures first to expose measurement overhead. Do not timestamp every failed poll or add pacing/sleeps yet. Keep S3-A on baseline and restore S3-B after physical runs. Use the 16 KiB profile as a later control if timing points to pump service or queue backpressure. A subsequent interrupt-driven USB Serial/JTAG VFS comparison is a separate transport implementation because buffering and flush behavior differ. The [follow-up R&D review](S3-SPOOL-FOLLOWUP.md) describes limits and the need to scope results to finite captures.

The separate 2-second/250 kcomplex-pair/s spool remains later work and needs its own bounded build, memory/guard/CRC checks, safe-stop checks, and physical capture. All radio work remains receive-only.

When rebuilding the hybrid candidate, use `specimens/s3-spool/build-queue-profile.ps1` with `-TxQueueBytes 32768 -MemoryLayout hybrid -Revision r6` and a new artifact output directory. Use `specimens/s3-spool/tools/flash_s3_app.py` for positively enrolled app-only deployment and restore. The receive runners and complete command lines are in the specimen README. Keep physical operation RX-only.

Leave PR #20 Draft/HOLD for owner review; do not merge automatically.
