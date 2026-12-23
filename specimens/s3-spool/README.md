# S3 finite PSRAM I/Q spool

**Experiment:** `S3-PSRAM-SPOOL-001`
**State:** finite spool implementation and paired two-board replication PASS; the balanced live-versus-spool reliability comparison remains INCONCLUSIVE. S3-A and S3-B have both been restored to the qualified baseline and verified radio-off.

This specimen tests whether the ESP32-S3 can retain a bounded complex-I/Q capture in quad PSRAM, stop the receiver, and export the data afterward. It uses receive-only firmware at 2.412 GHz with no external transmitter. The captured ambient codes are not calibrated RF measurements.

## Implementation and exact images

The standalone candidate was built from ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` (ESP-IDF 5.5.5, pinned esptool 4.12.0). Configuration is quad PSRAM at 40 MHz, 4 MiB DIO flash, and the app-only offset is `0x10000`.

- Candidate app: [esp-sdr-iqs-spool-quad-psram-0.1.0.bin](artifacts/esp-sdr-iqs-spool-quad-psram-0.1.0.bin), 675,936 bytes, SHA-256 `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`.
- Reproducible build receipt: [psram-spool-build-receipt.json](artifacts/psram-spool-build-receipt.json). It includes the exact PSRAM layout and linker margins: IRAM 96,256 bytes, data 78,720 bytes and BSS 11,952 bytes. All original RF-ring linker guards passed.
- Physical-run receipt: [psram-spool-build-receipt-as-flashed-20261130.json](artifacts/psram-spool-build-receipt-as-flashed-20261130.json). A deterministic rebuild reproduced the flashed image SHA exactly. Its provenance note explains the receipt reconstruction.
- Exact patch used for the physical image: [safe-rx-quad-psram-spool-as-flashed-20261130.patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-as-flashed-20261130.patch), SHA-256 `4EE165B260046FCA251F4D6B5C7471F44AE47CF5EEA9F2DF835811C4EF443E72`.
- Current build patch: [safe-rx-quad-psram-spool-adaptation.patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch), SHA-256 `506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE`. Its only additional firmware-source change is a fixed build-timestamp override, allowing the build to reproduce the physical image byte-for-byte.

The firmware reserves a 1,262,400-byte whole-frame IQS1 store, 32-byte guards, and the 14,536-byte IQTEL2 block in PSRAM. The 16 KiB USB queue and DSP working memory remain internal. Admission requires a full-block memory test and at least 256 KiB free PSRAM. Export is one-shot and requires successful receiver teardown, verified radio-off state, whole-stream CRC, frame CRCs, contiguous sequence/index, and valid guards.

### Memory ownership and cache scope

The pinned spool implementation is CPU-owned end to end: the capture loop copies each completed I/Q frame into the PSRAM spool with `memcpy`, finalization and READY validation read it with CPU CRC calls, and deferred export copies data through the USB Serial/JTAG transmit FIFO. The IQS spool pointer is not submitted directly to GDMA, so this path does not need M2C cache invalidation; adding it could discard CPU-dirty cached bytes. The separate GDMA cache-residency specimen measures a different controlled memory-to-memory path and does not qualify or explain spool behavior. If future code gives a DMA engine ownership of a PSRAM sample buffer, add direction-correct, cache-line-aligned synchronization at that ownership boundary.

The S3 spool export is specifically the pinned ESP-SDR `burst_serial_try_send()` low-level FIFO path. In the ESP32-S3 implementation, each send checks FIFO writability, writes at most 64 bytes with `usb_serial_jtag_ll_write_txfifo()`, and flushes the FIFO; `spool_send_bounded()` asks for at most 4,096 bytes per iteration, yields when the FIFO accepts none, and applies one 15-second transfer deadline. This export handler does not call `usb_serial_jtag_write_bytes()` or perform a final `usb_serial_jtag_wait_tx_done()`. Therefore the measured finite export rate is host-observed goodput for this low-level FIFO loop and the fixed pyserial reader; it is not a driver-ring admission/drain measurement, a FIFO-only hardware ceiling, or evidence that live 250 kpair/s I/Q can be sustained. The separate driver-backed benchmark must retain distinct write-ring admission and final drain timings.

The active S3 I/Q source is a separate register-controlled dump ring in on-chip SRAM. `ring_capture_run()` selects among three 64 KiB banks at `0x3fcb0000`–`0x3fcdffff`, starts the dump block, polls its write index, then lets the CPU process completed ranges. These addresses are inside the ESP32-S3 Internal SRAM 1 map in the [Espressif TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=403). The S3 profile does not call the declared `adctrig()` function and does not use ESP-IDF GDMA or `esp_cache_msync()` for this capture path. See the [source ownership audit](../../research/S3-LIVE-IQ-MEMORY-OWNERSHIP.md).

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

## Paired physical replication — 2026-12-05

Both enrolled boards passed a radio-off IQTEL2 baseline preflight before any candidate write. The exact 675,936-byte quad-PSRAM app was installed at `0x10000`, run for one bounded 4.5-second receive-only capture at 2.412 GHz, exported after RX stopped, and then restored app-only to the baseline. COM16 was identified as S3-A and COM27 as S3-B; each reported ESP32-S3, 4 MiB flash and 2 MiB PSRAM. No external transmitter or TX path was used.

| Board | Frames | Complex pairs | Device duration | Drops / overflow | Deferred export | Apparent export rate |
|---|---:|---:|---:|---:|---:|---:|
| S3-A / COM16 | 1,099 | 562,617 | 4.500947 s | 0 / 0 | 1,156,146 B in 4.594 s | 251.7 kB/s |
| S3-B / COM27 | 1,099 | 562,616 | 4.500935 s | 0 / 0 | 1,156,144 B in 4.609 s | 250.8 kB/s |

Both records passed all three spool guards, IQS1 frame and stream CRC checks, deferred export verification, discard, and post-capture radio-off checks. The configured cadence is 16 MHz / 128 = 125,000 complex pairs/s; it is not a calibrated sample-clock result. Apparent export rate divides envelope bytes by host export time and includes protocol/host handling. It does not describe live streaming. The captures are separate ambient records, not a matched waveform or calibrated RF comparison.

The [reproducible comparison](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.md) and [machine receipt](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json) validate capture files and per-board flash, restoration and final-preflight receipts. The attempt includes both the [as-flashed receipt](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/candidate-build-as-flashed.json) and the exact [reproducible source build receipt](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/candidate-build-reproduction.json), which binds source patch SHA-256 `506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE` to the same image SHA. The [attempt ledger](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/attempt-dispositions.md) records the paired PASS. Both boards currently hold the radio-off IQTEL2 baseline `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.

The [source ownership audit](../../research/S3-LIVE-IQ-MEMORY-OWNERSHIP.md) records the live ring address map and source hashes. Comparison SHA-256 values are recorded in `docs/EVIDENCE.md`; as-flashed candidate receipt SHA-256 is `8C152C358EE523713A316705D4D7E4AAC1961D1B01D02132E22E9BC690110512`, reproducible build receipt SHA-256 is `C45A81F81E014040B389FD0F00487C2C0492D64837461F1C189884AC614B3CE7`.

### Offline IQS1 sample analysis — 2026-12-05

The dependency-free [sample analyzer](analyze_iqs_samples.py) revalidates the paired comparison, both detailed capture receipts, both spool envelopes, the standalone IQS1 hashes, frame/stream CRCs, contiguous sample indexes, and verified radio-off/restoration receipts before decoding samples. The signed-byte interpretation is pinned to `iqs_put()` in the exact [ESP-SDR source revision](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L884-L903): 8-bit values are clamped to signed range and packed I first, Q second.

Both captures had zero samples at either signed rail. Each used 21 occupied I codes and 20 occupied Q codes. S3-A's complex AC RMS was 2.625 LSB with I/Q means −3.219/−0.887 LSB; S3-B's was 2.446 LSB with means +0.157/−1.550 LSB. These describe the separate ambient records and do not establish relative receiver noise or a board difference. With 2,048-point, 50%-overlapped Hann Welch analysis and per-window complex mean removal, the strongest non-DC bin was +61.035 Hz on each record (−47.02 and −48.37 dBFS/bin under the tool's digital normalization). This is near-DC sample content, not an identified RF signal. Digital code entropy is not ADC ENOB, and no RF power, sensitivity, or calibrated sample clock is inferred.

The [analysis report](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.md), machine-readable [JSON](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.json), and per-board spectrum CSVs retain the full result. Four synthetic tests passed for signed I/Q decoding, known-tone frequency and amplitude, clipping/code occupancy, and sample-index discontinuity rejection. Reproduce the report from the saved receipts without accessing hardware:

```powershell
python specimens/s3-spool/analyze_iqs_samples.py --force
```

The paired records remain independent ambient captures. A useful next receive experiment is to capture both S3s in an interleaved source-off/source-on sequence using one repeatable, bounded low-power ISM-band stimulus, then compare frequency location and relative digital response. Keep the source settings and radio-on interval in the physical receipt; this would still be a relative comparison until the stimulus is independently measured.

### General raw IQS1 decoder and synthetic tone — 2026-12-05

The raw-input path in [analyze_iqs_samples.py](analyze_iqs_samples.py) validates IQS1 framing, CRCs, profile consistency, sequence/sample continuity, reserved flags, and the 1,024-byte frame-payload bound. It decodes signed complex samples at 4, 8, or 16 bits/component and emits JSON, Markdown, and a spectrum CSV. `generate_iqs1_fixture.py` produces deterministic IQS1 complex tones at each supported width.

Retained 4-, 8-, and 16-bit fixtures each contain 4,096 complex samples, configured for 16 MHz / 64 = 250 kpair/s. All three analyzers recovered the expected 16,601.5625 Hz tone exactly. Their strongest bins were −2.838, −4.009, and −10.309 dBFS/bin respectively, relative to each signed component code range. The configured rate is not calibrated, and dBFS is not RF dBm.

Recreate the fixture and reports from the repository root:

```powershell
foreach ($bits in 4, 8, 16) {
  $fixture = "evidence/offline/s3-iqs1-$($bits)bit-tone-20261205.iqs"
  $analysis = "evidence/offline/s3-iqs1-$($bits)bit-tone-20261205-analysis"
  python specimens/s3-spool/generate_iqs1_fixture.py --output $fixture --bits $bits --sample-count 4096 --tone-bin 17 --fft-size 256 --input-rate-hz 16000000 --decimation 64 --force
  python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs $fixture --sample-rate-hz 250000 --fft-size 256 --output-dir $analysis --force
}
```

The fixture sizes, frame counts, and raw-file SHA-256 values are 4-bit: 4,208 B / 4 / `7B5B7EE09BACAC093FAC8B1D1411571C78FD9E4198160AD53DD3C6500CBAA5A8`; 8-bit: 8,416 B / 8 / `6DB7B92FA1A9FD83984AE4A12FD776E7A5A23D839A9F4B2A17C0D40541F186BF`; and 16-bit: 16,832 B / 16 / `7F1BD2DC61938FDCD8642A6189C0B692EA526C0DCA3E874EBBA6262426625DA7`.

The focused analyzer, capture-parser, and telemetry suites passed 54 tests. No board, USB port, or RF path was used.

#### Raw decoder replay of paired physical captures — 2026-12-05

The same raw-input path also analyzed the original finite 8-bit IQS1 exports from the [paired physical replication](../../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json). Both files passed IQS1 CRC, frame-sequence, profile, and sample-index checks: S3-A has 1,099 frames / 562,617 pairs and input SHA-256 `FE8313AB345D5FE6A39170E5AA491A5C18306E18518C3E0E1E2BE1D3BC93F246`; S3-B has 1,099 frames / 562,616 pairs and SHA-256 `C60A3B7DB62F54F269369E72542ACCB6FEE7450F3DB022D138ABE99DFBE5C233`. The decoded counts, I/Q means, and complex AC RMS match the existing paired sample-analysis receipt exactly. Both retain a strongest non-DC bin at +61.035 Hz (−47.02/−48.37 dBFS/bin); this is near-DC content in separate ambient records, not an identified RF signal or a board-noise comparison. The 125 kpair/s rate is configured as 16 MHz / 128, not calibrated.

The generic raw-path reports are [S3-A](../../evidence/offline/s3-paired-physical-raw-decode-20261205/S3-A/raw-iqs-analysis.md) and [S3-B](../../evidence/offline/s3-paired-physical-raw-decode-20261205/S3-B/raw-iqs-analysis.md). Reprocess the preserved physical captures without accessing hardware:

```powershell
python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/S3-A/capture/capture-373ce0e381ba297435ab5ccf93985561.iqs --sample-rate-hz 125000 --fft-size 2048 --output-dir evidence/offline/s3-paired-physical-raw-decode-20261205/S3-A --force
python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/S3-B/capture/capture-dc46d474c95ca82120cf35179f7b4abd.iqs --sample-rate-hz 125000 --fft-size 2048 --output-dir evidence/offline/s3-paired-physical-raw-decode-20261205/S3-B --force
```

#### Gap-aware diagnosis of earlier transport-loss captures — 2026-12-05

`--allow-loss` is an explicit diagnostic path for CRC-valid captures that contain IQS1 gap/drop flags or noncontiguous frame/sample indexes. It retains valid received samples and exact known sample-index loss, but omits the PSD so missing time intervals are not silently concatenated. The strict default still rejects loss-marked streams.

Applied to two earlier source-off COM16 records from the [physical experiment receipt](../../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json), the reports found no sequence-number gaps but confirmed substantial sample-index loss:

- 8-bit / configured 250,000 pairs/s: 256 frames, 131,072 received pairs, 219 sample-index gap events and drop-flag frames, with 118,784 missing pairs inferred from the sample indexes. [Loss report](../../evidence/offline/s3-iqs-loss-replay-20261205/COM16-8bit-250k/raw-iqs-analysis.md)
- 16-bit / configured 125,000 pairs/s: 257 frames, 65,670 received pairs, 222 sample-index gap events and drop-flag frames, with 59,392 missing pairs. [Loss report](../../evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-125k/raw-iqs-analysis.md)
- 16-bit / configured 250,000 pairs/s stress: 136 frames and 34,816 received pairs across an indexed span of 125,184, leaving 90,368 missing pairs; 116 drop-flag frames; host payload goodput was 243,056 B/s against 1,000,000 B/s nominal IQ payload demand. [Stress report](../../evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-250k-stress/raw-iqs-analysis.md)

The input hashes, frames, received counts, gap-event counts, and drop-flag counts match the original physical receipt. Each report is `INCONCLUSIVE` for continuous-time spectral analysis, while preserving sample-domain statistics. These link-limited runs support testing 4-bit at 250 kpair/s: its nominal payload is 250 kB/s, near the roughly 255.6 kB/s framed goodput previously measured for 8-bit at 125 kpair/s. Device terminal drop counters are retained separately because they are event counts, not missing sample-pair counts.

Reproduce without accessing hardware:

```powershell
python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-iqs-8b_250ksps.iqs --sample-rate-hz 250000 --fft-size 2048 --allow-loss --output-dir evidence/offline/s3-iqs-loss-replay-20261205/COM16-8bit-250k --force
python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-iqs-16b_125ksps.iqs --sample-rate-hz 125000 --fft-size 2048 --allow-loss --output-dir evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-125k --force
python specimens/s3-spool/analyze_iqs_samples.py --raw-iqs evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-iqs-16b_250ksps_stress.iqs --sample-rate-hz 250000 --fft-size 2048 --allow-loss --output-dir evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-250k-stress --force
```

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

## Queue-pump timing comparison — 2026-11-30

The [crossover runner](run_txq_timing_sweep.ps1) compared four r6 IQTEL2 captures without added cycle sampling and four r8 IQTEL3 timing captures on S3-B / COM27. All eight used the same 32 KiB hybrid queue (16 KiB internal + 16 KiB PSRAM), fixed 4.5 s receive-only profile and 2 Mbit/s USB Serial/JTAG host setting. The [analysis tool](analyze_txq_timing.py) rechecks each image/flash receipt, IQS and telemetry artifact hash, host-read trace hash, receive disposition and final baseline restore.

| Metric | r6 timing-off | r8 timing-on |
|---|---:|---:|
| Captures passing with zero drops / CRC errors / gaps | 4/4 | 4/4 |
| Median framed host goodput | 252,236 B/s | 251,995 B/s |
| Median queue high-water | 16,874 B | 18,046 B |
| Median nonempty pump calls | 3,355,730 | 2,887,122 |
| Host binary `read()` calls per run | 4,406 | 4,406 |
| Mean returned bytes per binary read call | 265.7 B | 265.7 B |
| Median binary read-call size | 6 B | 6 B |

These are pyserial binary read calls covering frame prefixes, headers, payloads, CRCs and telemetry; the observed call sizes do not represent USB packet sizes.

With timing enabled, median pump-call count fell 13.96%, median queue high-water rose 1,172 B, and median framed goodput changed by -0.095%. This is a measured instrumentation perturbation on one board/host; it is not a general overhead estimate. There were still no capture drops in the four r8 repetitions.

The r8 CPU clock report was 240 MHz. Median mean measured pump span was 79.8 cycles per nonempty call. The mean accumulated span was 959,714 us per run, but the end sample precedes the timing histogram/counter updates, so this is not total CPU usage or a complete measure of instrumentation overhead. The median of per-run maximum failed-attempt-to-next-accept intervals was 5.159 ms (range 4.988–5.276 ms). This interval starts at the sampled first failed FIFO attempt and ends at the next accepted write; it includes time between pump calls and must not be interpreted as continuous FIFO-full duration. About half of the completed intervals landed in the >64,000-cycle histogram bin.

The exact r8 image is [esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin](artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin), SHA-256 `2CDB4F93A133F8EB1922F704F8ADDE3957959526AB5DC3CAFDE19ADAEC1EED42`. Its [build receipt](artifacts/psram-spool-build-receipt-txq32768-hybrid-r8.json) binds source patch SHA-256 `8125380B2FA71BF031FAD3F100E04B21292DF1730087A45BA0432BC3664CED6C` and records 35% app-partition headroom with the existing static layout guards passing. The original r7 image is retained with SHA-256 `6D68EAC83092E8423A9871AB42EB00949D58CFA100E570C2A3A227A9C1CACC1D`; its host preflight correctly refused acquisition because its spool `CAPS` branch omitted the timing capability. That failed preflight started no RX command, and S3-B was restored and verified radio-off; see the [abort receipt](../../evidence/physical/auxiliary/s3-txq-timing-20261130/r7-preflight-abort.json).

The eight capture receipts, raw IQS and IQTEL blocks, losslessly gzip-compressed host-read traces and app-only flash receipts are in [the r8 physical evidence folder](../../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/). Each receipt preserves compressed and original byte counts and SHA-256 values; the analyzer checks both. Reconstruct a trace with `python -m gzip -d <trace>.json.gz`. Compression saved 10,171,994 bytes across these eight runs and the initial r7-aborted run. The reproducible [analysis JSON](../../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json) and [summary](../../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.md) preserve per-run metrics. S3-B finished on the known IQTEL2 baseline (SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`) with ROM identity, app write and radio-off startup verified. S3-A stayed on its baseline. No transmit command or external source was used.

**Disposition: PROMISING, limited to this finite single-board comparison.** Timing samples expose long gaps between failed FIFO attempts and later acceptance, while the nearly unchanged host goodput and the reduced retry count show that added sampling affects the pump loop. The result does not establish continuous stream reliability or calibrated RF timing/quality.

## Next R&D experiment — spool-shaped PSRAM copy crossover

The physical spool tests prove allocation, data integrity and guarded teardown;
they do not measure append-copy cost. Run a radio-disabled, deterministic
comparison on the qualified quad-PSRAM S3 profile:

1. CPU `memcpy` of 1,098 full 1,052-byte IQS frames plus the 908-byte final
   frame directly into PSRAM.
2. AHB GDMA `esp_async_memcpy` for each frame with data bursts disabled, waiting
   for each transfer before reusing its internal source buffer.
3. CPU-stage eight consecutive frames (8,416 bytes) into a 32-byte-aligned
   internal buffer, then AHB GDMA copy that group with 32-byte data bursts;
   CPU-copy the 3,012-byte tail.

An individual 1,052-byte frame is not 32-byte aligned in size (the next frame
starts 28 bytes farther around the alignment boundary). Eight frames total
8,416 bytes and are 32-byte aligned, which makes the batched burst path a
meaningful separate case. Use an internal-memory source, one 1,156,004-byte
PSRAM destination, 32-byte guards, deterministic bytes and full destination
CRC/content checks. Rotate the three path orders across twelve trials. Record
per-path elapsed time and throughput; per-copy median/p95/max latency; DMA
submission and completion separately; staging cost; pre/post internal and
PSRAM heap; driver installation cost; and integrity errors. Keep console I/O
outside timed regions and fail before timing if memory mode, placement,
alignment, allocations or guard setup is wrong.

This will measure a memory-copy workload, not RF capture timing or live receiver
improvement. ESP-IDF 5.5.5's [AHB-GDMA async-copy test](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/esp_hw_support/test_apps/dma/main/test_async_memcpy.c)
provides a matching pinned example; its [GDMA copy implementation](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/esp_hw_support/dma/async_memcpy_gdma.c)
and [PSRAM guidance](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html)
describe alignment, cache maintenance and limited external-memory DMA
bandwidth. Do not assume DMA will outperform CPU copies.

After the copy-path comparison, benchmark the driver-backed
`usb_serial_jtag_write_bytes()` path separately with RX stopped, a deterministic
payload, identical framing/host read policy, and one final `wait_tx_done()`.
Measure driver-ring admission separately from payload drain; keep this transport
test distinct from live-capture reliability.

## Shared-barrier source-off baseline — 2026-12-05

Because the intended ESP8266 TX source on COM12 was not connected, this run did not command a transmitter. Instead, the new [paired runner](run_concurrent_replication.ps1) preflighted both enrolled S3 radio-off baselines, installed the pinned spool app on COM16/S3-A and COM27/S3-B, and released one bounded 4.5 s source-off capture per board through a shared host barrier. It then restored both app partitions to the qualified IQTEL2 baseline and verified radio off.

Both captures passed with 1,099 frames, zero drops/overflows, guards `7`, and valid frame/stream CRCs. S3-A recorded 562,617 complex pairs over 4,500,945 µs; S3-B recorded 562,616 over 4,500,938 µs. Host command-send skew was 103.8 µs, `SPOOL CAPTURE_STARTED` receipt skew 104.5 µs, `RXIDLE` receipt skew 7,203.5 µs, and firmware-reported duration difference 7 µs. The acknowledgement-to-idle serial transaction intervals overlapped for 4,663.720 ms. Since firmware emits `SPOOL CAPTURE_STARTED` before `rx_radio_start()` and `RXIDLE` after shutdown, this overlap does not establish exact RF sample-edge alignment.

The [offline analysis](../../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/sample-analysis/sample-analysis.md) found complex AC RMS of 3.129 LSB on S3-A and 2.528 LSB on S3-B, with strongest non-DC bins at −61.035 Hz / −46.193 dBFS per bin and +61.035 Hz / −47.909 dBFS per bin. These are separate 8-bit digital records from a co-timed ambient baseline: sample clocks, phase, and waveform indexes are not aligned; no receiver mismatch, calibrated RF level, sensitivity, or identified RF signal is inferred. Concurrent deferred exports measured 427.7 and 483.7 kB/s apparent host rates for this one run, not live-IQ goodput or a qualified throughput limit.

The [pair receipt](../../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/pair-receipt.json), per-board captures, restore receipts, and comparison preserve the identity and timing evidence. The source-off records provide a time-matched baseline for a later bounded source-on experiment; they do not replace that test.

## Finite 250k/2s S3-B capture — 2026-12-05

The reproducible [profile build](build-spool-250k2s.ps1) pins ESP-SDR, ESP-DSP and ESP-IDF, applies the existing spool patch plus the 250k/2s profile overlay, and preserves the existing linker layout guards. Its [image](artifacts/esp-sdr-iqs-spool-quad-psram-250k2s-0.1.0.bin) is 675,952 bytes with SHA-256 `69A30EC12A6DDF069BE98D4A4395E43C2B31BD9E9361406359CC52EBD4F4AA69`; the [build receipt](artifacts/psram-spool-build-receipt-250k2s.json) records 16 MHz / 64 decimation, 250,000 configured complex pairs/s, 2,000 ms, a 1,262,400-byte spool and passing static memory guards. The [single-board runner](run_250k2s_capture.ps1) uses only enrolled S3-B/COM27, requires the radio-off baseline before app-only installation, captures and exports once, then restores the qualified IQTEL2 app and performs a final radio-off preflight.

Physical attempt02 passed on S3-B/COM27. It retained 500,273 signed 8-bit I/Q pairs in 2,001,097 µs, 978 IQS1 frames and 1,027,930 IQS1 bytes; frame/stream checks, all three guard flags, deferred export and discard passed with zero reported drops or overflows. Both boards admitted the full 1,262,400-byte spool with 793,012 bytes still free and a 262,144-byte minimum-free reserve. Each exported stream used about 81.4% of spool capacity, leaving about 234.5 kB. The 1,028,070-byte SPH1 transfer took 4.094 s (about 251 kB/s apparent host export rate for this finite transfer). At 250,000 complex pairs/s, signed 8-bit I/Q payload alone would require 500 kB/s, so this one deferred-export run showed about half that rate and did not demonstrate live-stream margin. The reported 250 kpair/s is configured as 16 MHz / 64; neither this count/timer result nor the host transfer is a calibrated clock or continuous-IQ throughput measurement.

The [physical receipt](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/physical-receipt.json), [raw capture](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/capture/), and [offline analysis](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/sample-analysis/single-capture-analysis.md) bind the run to the candidate, restore and final-preflight hashes. Analysis measured 3.051 LSB complex AC RMS, zero rail components, and a strongest non-DC bin at +122.070 Hz / −47.256 dBFS per bin. This was a source-off ambient capture; it identifies no RF signal and does not measure calibrated amplitude, sensitivity, ENOB or receiver mismatch. No TX command was issued. S3-B is restored to the radio-off IQTEL2 baseline, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.

Attempt02's physical capture and restoration passed, but the runner initially exited `1` in postprocessing because it called the analyzer without `--attempt-dir`. The retained capture was then reanalyzed successfully offline; the [postprocessing amendment](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/postprocessing-amendment.json) records both outcomes. The runner fix was exercised end-to-end on S3-A, which was then also restored to baseline.

Attempt01 is retained as FAIL because a wrapper receipt-type check stopped before capture. Its candidate write and baseline restore themselves passed, and a separate final preflight passed; [the amendment](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt01/receipt-amendment.json) links those receipts and explicitly records capture as NOT-RUN. The corrected runner accepts the flash tool's serialized `0x10000` app offset.

The exact profile has now passed on both enrolled boards in independent runs. The [comparison tool](analyze_250k2s_pair.py) revalidates each attempt's install/capture/restore chain and freshly reanalyzes the raw captures before deriving a paired summary. S3-A recorded 500,271 pairs / 2,001,092 µs and S3-B 500,273 / 2,001,097 µs; both yielded 978 frames, zero drops/overflows and guard flags `7`. The count difference is two pairs and duration difference is 5 µs, but the records are sequential and not sample-index aligned. The [comparison report](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/pair-comparison02/comparison.md) explicitly avoids inferring receiver mismatch from their ambient code statistics.

The [attempt ledger](../../evidence/physical/auxiliary/s3-spool-250k2s-20261205/attempt-dispositions.md) distinguishes the two corrected orchestration failures from the physical capture/restore gate results and records the current radio-off dispositions.

This confirms the larger finite deferred-export capture fits the current quad-PSRAM spool on both tested boards. It does not establish continuous acquisition or source-on response. Next, use the already authorized low-power 2.4 GHz source for counterbalanced source-off/source-on captures when COM12 is connected and positively identified; continuous acquisition and calibrated RF measurements remain separate open gates.

## IQTEL4 sample-epoch candidate

The additive r9 profile is pinned to the same ESP-SDR, ESP-DSP and ESP-IDF
revisions as r8, with the separate
[`r9 source patch`](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r9.patch).
It preserves IQS1 frames and adds optional IQTEL4 header telemetry for the
capture-enable `t_start_us` and one-shot software timestamp immediately after
IQS output index zero is materialized. It adds no per-sample timer call and
does not delay receive startup. This event is not an RF sample-aperture time;
physical RF interpretation still requires clock correlation and separate
characterization. The [r9 firmware](artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r9-0.1.0.bin)
is 678,784 bytes (SHA-256
`896711C5F90F0C91073AAD308D643B230174A40D3858DB66AA48D4FE057E266D`). Its
[build receipt](artifacts/psram-spool-build-receipt-txq32768-hybrid-r9.json)
uses schema `/4`, records the 14,636-byte maximum telemetry reservation, and
passes the existing static IRAM/data/BSS guards. The receipt distinguishes the
source-profile timestamp from the artifact build time and includes the link
map SHA-256. One bounded source-off physical receive capture on S3-B / COM27
then passed with 1,099 contiguous frames, 562,629 pairs and zero reported
CRC/gap/drop errors. IQTEL4 reported a 785 µs difference between capture-enable
and the software event that materializes IQS output index zero. This is not an
RF sample-aperture time. S3-B was restored to the qualified IQTEL2 baseline;
both boards passed radio-off preflight. See the [physical measurement and
artifact hashes](../../evidence/physical/auxiliary/s3-r9-epoch-20261205/measurement.md)
and [offline IQS1 replay](../../evidence/offline/s3-r9-epoch-20261205/S3-B/raw-iqs-analysis.md).
The [counterbalanced two-board r8/r9 crossover](../../evidence/physical/auxiliary/s3-r8-r9-crossover-20261205/comparison.md)
then found the same 785 µs software-event difference on all three r9 captures
and zero loss in all four matched captures. This small screen does not
attribute the minor throughput differences to the timer hook or qualify rare
failures.

Rebuild with the pinned toolchain using
`specimens/s3-spool/build-queue-profile.ps1 -TxQueueBytes 32768 -MemoryLayout hybrid -Revision r9 -TimingTelemetry -EpochTelemetry`.

## IQTEL4 target/host clock-correlation follow-up — 2026-12-05

The additive r10 profile adds an optional sequenced target-clock query and
records 16 host round-trip brackets immediately before and after a finite
source-off capture. It preserves IQS1 framing and adds no timer read per
sample. See the [r10 patch](../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r10.patch),
[host affine-bound solver](../s3-rabbit-hole/tools/clock_brackets.py),
[bounded install/capture/restore runner](../s3-rabbit-hole/run_target_clock_bracket.ps1),
[image](artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r10-0.1.0.bin),
and [build receipt](artifacts/psram-spool-build-receipt-txq32768-hybrid-r10.json).

One 4.5 s physical capture on S3-B/COM27 passed with 1,099 contiguous frames,
562,627 pairs, and zero reported CRC, sequence, sample-index, gap, drop, or
configuration errors. The measured 787 µs target software-event separation
maps to 786,863–787,055 ns on the host clock under the feasible affine model;
the absolute event intervals remain about 796 µs wide. No RF aperture, sample
rate calibration, filter delay, or source onset was measured. S3-B was
restored app-only to the IQTEL2 baseline and passed final radio-off preflight;
S3-A passed read-only final baseline preflight. The detailed
[measurement](../../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/measurement.md)
and [research note](../../research/s3-target-host-clock-brackets-20261205.md)
preserve results, limits, hashes, tests, and continuation instructions.
