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

## Next experiment

The next useful experiment is a 16 KiB versus 32 KiB internal live-queue capacity sweep at the existing 125 kcomplex-pair/s, 4.5-second profile. The [R&D review](../../research/S3-SPOOL-FOLLOWUP.md) ties the one observed live-stream failure to two frame pushes with less than one frame of room left, while explaining why a larger buffer may only absorb a finite rate mismatch. Keep S3-A on baseline, require an internal-heap reserve before RX, predeclare repeated alternating runs, and restore S3-B afterward. The six-run pilot is motivation, not part of the new trial count.

Keep USB pump-cadence changes and the 250 kcomplex-pair/s spool as later experiments. Do not move the live queue to PSRAM or infer continuous throughput from finite captures.
