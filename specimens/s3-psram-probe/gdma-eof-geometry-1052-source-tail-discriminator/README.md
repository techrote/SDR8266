# GDMA source-tail discriminator v0.1.0

This standalone ESP32-S3 specimen changes only the 64-byte source-backing region immediately after the declared 1,052-byte TX payload. The test tail is a repeating `D0..EF` byte pattern at source offsets 1052–1115; the TX descriptor remains exactly 1,052 bytes. The candidate records the full 4 KiB source backing with every case so the host can verify the tail actually present during each transfer.

It keeps the preceding boundary matrix unchanged: burst 32, shared segment-2 destination offset 64, first cuts 29/30/31/32/33/34, separate/shared allocations, PSRAM/SRAM destinations, and single-descriptor controls. This makes the adjacent source memory the only changed test variable. Firmware startup and all commands remain radio-off; no Wi-Fi/PHY or RF API is initialized.

The paired campaign uses three repeats per condition on S3-A/COM16 and S3-B/COM27 (156 trials). The app-only runner performs read-only preflight, verifies the candidate capability after writing, captures raw descriptor/gap/source bytes, restores the IQTEL2 radio-off baseline, and verifies final preflight. Preserve all incomplete attempts and keep one-board commissioning runs separate.

## Build

Build against the pinned ESP-IDF 5.5.5 worktree and GDMA patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-tail-discriminator\build.ps1
```

The build emits `s3-gdma-eof-geometry-1052-source-tail-discriminator-0.1.0.bin` and a hash-linked build receipt under `specimens/s3-psram-probe/artifacts/`. The build receipt records tail offset, length, base byte, and period.

## Physical capture

An optional S3-A commissioning smoke can be run with one repetition. Keep it in a distinct attempt directory; the paired summarizer requires the complete two-board, three-repeat matrix:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-tail-discriminator\run_physical_campaign.ps1 -Boards @('S3-A') -Repetitions 1 -AttemptName physical-attempt00
```

Run the paired campaign only after the smoke restores and final-preflights successfully:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-tail-discriminator\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3
```

Captures and per-board flash, restore, and preflight receipts are written under `evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/`.

## Receipt-checked analysis

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-tail-discriminator\summarize_source_tail_discriminator.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204\physical-attempt01 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204\physical-attempt01\derived-comparison-v4
```

The comparison reanalyzes each preserved raw UART record and checks exact source backing, source-tail pattern, board identity, firmware/build hashes, matrix, restore receipts, and final radio-off preflight. It separates a candidate source-offset association from full segment completion; an offset match alone is not a PASS and does not identify a hardware mechanism. The v4 summary reports the source-tail positions explicitly and supersedes the retained initial derived-comparison, derived-comparison-v2, and derived-comparison-v3 summaries.

## Preregistered question

In the previous microcut capture, cuts 33/34 returned 988 payload bytes from source offset 64, then four zero bytes and untouched `0xA5` destination bytes. The captured source backing at indices 1052–1055 held `7A FD 80 03`. This experiment changes those adjacent backing bytes to `D0 D1 D2 D3` (and continues the 32-byte pattern through index 1115) while keeping the declared TX length at 1,052 bytes.

If the four returned bytes track the new source pattern, the adjacent backing bytes participated in the observed copy. If they remain zero or `0xA5`, the data does not support that explanation; compare full target/source/destination records before inferring a different mechanism. The experiment is finite memory-to-memory evidence only and does not qualify RF reception, continuous acquisition, streaming, or general PSRAM DMA behavior.

## Paired physical result — 2026-12-04

The S3-A/COM16 one-repeat commissioning smoke completed all 26 conditions in physical-attempt00. The paired S3-A/COM16 and S3-B/COM27 campaign then completed the preregistered 26-condition, three-repeat matrix: 156 trials, 60 PASS and 96 target FAIL. Both boards passed identity preflight, candidate capability verification, app-only restoration to the IQTEL2 baseline, and final radio-off preflight. The exact candidate is 245,520 bytes, SHA-256 754226840D39ED9652397BD50547BDECCC87A61F252032E16B30A7378E94A6DE; the build-receipt SHA-256 is 00215D0F00B866D0D6443E8DE98D689EBE29CC52241E45B80395DF49338F4FF8.

The receipt-validated v4 comparison is at ../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/physical-attempt01/derived-comparison-v4/derived-comparison.md. It reanalyzed all paired raw records. All 78 cross-board dispositions matched; all 60 byte-bearing cross-board raw segment hashes matched. In the 60 PSRAM split trials where the inferred source-offset candidate would extend into the marked source-tail region, 804 candidate-tail positions were inspected. None matched the D0..EF pattern. The observed bytes were zero-filled values for cuts 29–31 and zeros followed by untouched 0xA5 destination sentinels for cuts 33–34.

The TX descriptor remained exactly 1,052 bytes, so source offsets 1052 onward were outside its declared transfer. The experiment shows no visible read beyond that TX extent. It does not test whether explicitly adding the missing continuation to the TX stream would fill the candidate source-offset shortfall, and it does not identify a GDMA, cache, or PSRAM mechanism. The attempt-dispositions record at ../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/attempt-dispositions.md preserves the smoke, paired run, and superseded preliminary summaries.

The build, commissioning command, paired command, and v3 analysis command above reproduce the run. Focused source-tail tests pass 6/6. No RF, Wi-Fi/PHY, or streaming path ran.
