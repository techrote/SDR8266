# S3 finite PSRAM I/Q spool

**Experiment:** `S3-PSRAM-SPOOL-001`
**State:** finite spool implementation and first physical gate PASS; balanced live-versus-spool comparison complete with reliability disposition INCONCLUSIVE. S3-B has been restored to the qualified baseline and verified radio-off.

This specimen tests whether the ESP32-S3 can retain a bounded complex-I/Q capture in quad PSRAM, stop the receiver, and export the data afterward. It uses receive-only firmware at 2.412 GHz with no external transmitter. The captured ambient codes are not calibrated RF measurements.

## Implementation and exact images

The standalone candidate was built from ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` (ESP-IDF 5.5.5, pinned esptool 4.12.0). Configuration is quad PSRAM at 40 MHz, 4 MiB DIO flash, and the app-only offset is `0x10000`.

- Candidate app: [esp-sdr-iqs-spool-quad-psram-0.1.0.bin](artifacts/esp-sdr-iqs-spool-quad-psram-0.1.0.bin), 675,936 bytes, SHA-256 `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`.
- Reproducible build receipt: [psram-spool-build-receipt.json](artifacts/psram-spool-build-receipt.json). It includes the exact PSRAM layout and linker margins: IRAM 96,256 bytes, data 78,720 bytes and BSS 11,952 bytes. All original RF-ring linker guards passed.
- Physical-run receipt: [psram-spool-build-receipt-as-flashed-20261130.json](artifacts/psram-spool-build-receipt-as-flashed-20261130.json). A deterministic rebuild reproduced the flashed image SHA exactly. Its provenance note explains the receipt reconstruction.
- Exact patch used for the physical image: [safe-rx-quad-psram-spool-as-flashed-20261130.patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-as-flashed-20261130.patch), SHA-256 `4EE165B260046FCA251F4D6B5C7471F44AE47CF5EEA9F2DF835811C4EF443E72`.
- Current build patch: [safe-rx-quad-psram-spool-adaptation.patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch), SHA-256 `506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE`. Its only additional firmware-source change is a fixed build-timestamp override, allowing the build to reproduce the physical image byte-for-byte.

The firmware reserves a 1,262,400-byte whole-frame IQS1 store, 32-byte guards, and the 14,536-byte IQTEL2 block in PSRAM. The 16 KiB USB queue and DSP working memory remain internal. Admission requires a full-block memory test and at least 256 KiB free PSRAM. Export is one-shot and requires successful receiver teardown, verified radio-off state, whole-stream CRC, frame CRCs, contiguous sequence/index, and valid guards.

## Physical results — 2026-11-30

Board selection used each S3's private enrolled USB identity before operations. Only S3-B was flashed for this experiment; S3-A remained the qualified baseline control. S3-B's candidate installation and final baseline restoration both have app-only ROM identity, flash-size, write-verify and running-application receipts in `evidence/physical/auxiliary/s3-spool-20261130/`.

The first spool gate captured 1,099 frames / 562,616 complex pairs over 4,500,940 µs. The 1,262,464-byte guarded allocation passed; free PSRAM was 2,070,968 bytes before allocation and 793,012 bytes afterward, with a 2,064,384-byte largest block before allocation. There were zero frame drops and overflows. All three guard checks, IQS1 frame CRCs, whole-stream CRC, post-capture radio-off, deferred export, discard and final radio-off checks passed. See [first capture receipt](../../evidence/physical/auxiliary/s3-spool-20261130/first-S3-B/receipt.json).

The frozen order was stream–spool, spool–stream, stream–spool. The analyzer rechecked artifact SHA-256 values and decoded all three spool envelopes and underlying IQS1 streams. Detailed data and per-run receipts are in [comparison-summary.json](../../evidence/physical/auxiliary/s3-spool-20261130/comparison-summary.json).

| Mode | Runs passing | Zero-drop runs | Observation |
|---|---:|---:|---|
| Live IQS/IQTEL2 stream | 2/3 | 2/3 | One run dropped two frames; its queue high-water reached 16,384/16,384 bytes. The other runs reached 15,900 and 14,716 bytes. No frame CRC errors were observed. |
| PSRAM spool then export | 3/3 | 3/3 | 1,099 frames each, 562,614–562,618 pairs, zero drops/overflows, all CRCs and guards passed. |

Spool exports took 4.594 seconds for about 1.156 MB, roughly 251.7 kB/s after RX had stopped. Device capture duration was 4.500923–4.500951 seconds. Live framed goodput was about 252 kB/s during capture. These are finite USB delivery measurements, not calibrated continuous RF bandwidth or sample-clock measurements.

**Comparison disposition: INCONCLUSIVE for a reliability improvement.** The spool path worked in all three runs and the single live failure coincided with a full USB queue, but three ambient captures per mode are too few to qualify a reliability difference, and the RF inputs were not identical. The observed dropped-frame mechanism is actionable; it is not proof that spool generally improves RF capture quality.

S3-B was restored app-only to the qualified quad-PSRAM IQTEL2 baseline, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, with radio off and spool capabilities absent. See [final restore receipt](../../evidence/physical/auxiliary/s3-spool-20261130/restore-S3-B-baseline-after-comparison.json). No TX or external source transmission occurred.

Final enrolled, read-only SAFEINFO/VERSION/CAPS checks passed for [S3-A](../../evidence/physical/auxiliary/s3-spool-20261130/final-preflight-S3-A/preparation.json) and [S3-B](../../evidence/physical/auxiliary/s3-spool-20261130/final-preflight-S3-B/preparation.json).

## Reproduction

From the repository root, rebuild the candidate (no hardware is touched):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-spool/build-spool.ps1
```

The builder pins the upstream commits, IDF/tool versions, fixed build timestamp, quad-PSRAM configuration, source patch and linker guards. It creates the app image and receipt in `specimens/s3-spool/artifacts/`.

The receive-only live run uses the private identity map to select S3-B and validates the exact local image and patch before opening the port:

```powershell
python specimens/s3-rabbit-hole/tools/run_rx_experiment.py `
  --board-id S3-B `
  --identity-map C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json `
  --output-dir evidence/physical/new-live-run `
  --iqs-telemetry --require-spool-profile `
  --candidate-receipt specimens/s3-spool/artifacts/psram-spool-build-receipt-as-flashed-20261130.json `
  --firmware-sha256 A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697 `
  --source-patch specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-as-flashed-20261130.patch
```

The spool capture runner also selects by enrolled identity, validates the candidate receipt, and writes to a new evidence directory:

```powershell
python specimens/s3-spool/tools/run_s3_spool.py `
  --board-id S3-B `
  --board-manifest evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json `
  --identity-map C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json `
  --candidate-receipt specimens/s3-spool/artifacts/psram-spool-build-receipt-as-flashed-20261130.json `
  --output-dir evidence/physical/new-spool-run
```

To restore S3-B, use `specimens/s3-spool/tools/flash_s3_app.py` with board ID `S3-B`, the enrolled private identity map, the qualified baseline image `specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin`, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, and `--capability-mode baseline`. This writes only the app at `0x10000`; the helper verifies ROM identity and 4 MiB flash before writing, then checks SAFEINFO, VERSION and CAPS afterward.

Recompute the completed six-run comparison from retained receipts and payloads:

```powershell
python specimens/s3-spool/analyze_comparison.py --output evidence/physical/new-comparison-summary.json
```

The analysis refuses to overwrite an existing summary and revalidates spool envelope/frame CRCs and artifact hashes.

## Live TX queue capacity sweep — 2026-11-30

The [gzip-verified summary](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/comparison-summary-gzip-verified.json) validates ten finite 4.5-second captures per profile on S3-B / COM27 at the same 125 kcomplex-pair/s, 8-bit-I/Q configuration. The [analysis tool](analyze_queue_sweep.py) verifies IQS/IQTEL2 counters, queue admission, radio-off receipts, raw artifact hashes and lossless host-trace decompression before summarizing results. The [compression manifest](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/host-trace-compression-manifest.json) records each host-read trace's original and gzip SHA-256 values.

| Queue profile | Zero-drop captures | Dropped frames | High-water | Framed host goodput |
|---|---:|---:|---:|---:|
| 16 KiB, internal only | 4/10 | 9 across 6 runs | 14,770–16,380 B | 251.9–252.6 kB/s |
| 32 KiB hybrid, 16 KiB internal + 16 KiB PSRAM | 10/10 | 0 | 13,816–20,016 B | 251.8–252.9 kB/s |

The hybrid queue stayed within its memory admission floor and several runs crossed the 16 KiB boundary, showing that the PSRAM segment provided overflow capacity. The all-internal 32 KiB r5 candidate did not reach sample acquisition: after Wi-Fi startup its internal free heap was 16,572 B, below the 20,480 B admission floor. The receiver stopped Wi-Fi, returned `RXIDLE`, and passed `SAFEINFO`; the [interpretation sidecar](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/pilot-txq32768-r5-run01/interpretation.json) clarifies that this was a post-Wi-Fi admission refusal with no IQ capture and no transmission.

**Disposition: PROMISING, still inconclusive for general reliability.** The hybrid profile avoided drops in 10/10 captures while the internal-only profile dropped frames in 6/10 captures on this one board and host. This supports the PSRAM spill design for further use, but does not qualify reliability across boards, hosts, environments, or longer operation. The data are ambient uncalibrated codes, not an RF signal-quality comparison. The configured 125 kcomplex-pair/s output rate is not a calibrated RF clock measurement.

The exact hybrid image is [esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r6-0.1.0.bin](artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r6-0.1.0.bin), SHA-256 `27022C8CC87A9B8F18462639F94762FE3B66001CA0EE7CD120D61CB16FBDF256`. Its build receipt is [psram-spool-build-receipt-txq32768-hybrid-r6.json](artifacts/psram-spool-build-receipt-txq32768-hybrid-r6.json), with exact source patch [safe-rx-quad-psram-spool-txq-hybrid-r6.patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-hybrid-r6.patch). The r5 16 KiB comparison image remains [esp-sdr-iqs-spool-quad-psram-txq16384-r5-0.1.0.bin](artifacts/esp-sdr-iqs-spool-quad-psram-txq16384-r5-0.1.0.bin), SHA-256 `DB13D575B9EFCDFBF3C26731C5F5E77564C2D6198EECE43676200021014046BC`.

The hybrid artifact was reproduced byte-for-byte with a fresh output directory:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-spool/build-queue-profile.ps1 `
  -TxQueueBytes 32768 -MemoryLayout hybrid -Revision r6 `
  -BuildTimestamp '2026-11-30T15:42:02Z' `
  -BuildRoot 'C:/cyd-diviner/s3-psram-hybrid-queue-build' `
  -ArtifactOutputDirectory 'C:/cyd-diviner/s3-psram-hybrid-r6-rebuild-check'
```

The reproduced binary had the same SHA-256 as the flashed image and the linker guard margins in the receipt matched the original build.

S3-B was restored app-only at `0x10000` to the qualified IQTEL2 baseline, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. App write, identity, SAFEINFO/VERSION/CAPS, and final read-only preflight passed for both [S3-A](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/final-preflight-S3-A/preparation.json) and [S3-B](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/final-preflight-S3-B/preparation.json). See the [restore receipt](../../evidence/physical/auxiliary/s3-txq-sweep-20261130/restore-S3-B-qualified-baseline-after-10x10.json). No TX command or external transmitter was used.

The [trial runner](run_queue_sweep_trials.ps1) records the AB/BA extension order and stops on failed flash, capture, or safe-idle verification. Its `-PlanOnly` mode prints the order without opening a port. Host-read JSON traces are stored as deterministic lossless `.json.gz` files; the analyzer expands and checks them against the uncompressed SHA-256 values retained in each capture receipt. For example, `python -m gzip -d evidence/physical/auxiliary/s3-txq-sweep-20261130/trial-txq32768-hybrid-r6-04/com27-iqs-telemetry-host-reads.json.gz` restores one trace for inspection. Recompute the completed comparison with:

```powershell
python specimens/s3-spool/analyze_queue_sweep.py `
  --output evidence/physical/auxiliary/s3-txq-sweep-20261130/recomputed-summary.json
```

## Next experiment

Start with a measure-only hybrid-queue build on S3-B. Collect bounded histograms and maxima for consecutive USB FIFO-not-writable burst duration, pump interval/work time, queue occupancy and producer enqueue intervals; retain host read-batch sizes and the existing drop, gap, CRC, drain and radio-off checks. Compare telemetry-off and telemetry-on captures first so instrumentation overhead is visible. Do not timestamp each failed FIFO poll or add pacing/sleeps in this step. Keep S3-A on baseline and restore S3-B after physical runs. A later 16 KiB comparison can determine whether the timing evidence transfers to the control queue. The prior [R&D review](../../research/S3-SPOOL-FOLLOWUP.md) discusses finite rate mismatch and transport limits.

If timing shows host-read bursts or peripheral FIFO backpressure, investigate ESP-IDF's interrupt-driven USB Serial/JTAG VFS path as a separate transport implementation; its buffering and flush behavior make it more than a pump-cadence change. Keep the initial result scoped to finite capture.

Do not treat finite queue captures as proof of continuous RF bandwidth, calibrated sample timing, or signal quality.
