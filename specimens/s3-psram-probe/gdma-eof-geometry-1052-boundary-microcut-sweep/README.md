# GDMA 32-byte boundary microcut sweep v0.1.0

This radio-off ESP32-S3 specimen resolves the previously measured PSRAM transition at one-byte spacing. It fixes the configured GDMA burst at 32 bytes and fixes the shared second destination at offset 64 inside a 1,152-byte allocation. It sweeps first descriptor cuts at 29, 30, 31, 32, 33, and 34 bytes. For every cut, the matrix includes a separate-allocation chain, a shared-allocation chain in PSRAM and internal SRAM, plus a single-descriptor control in both memory domains.

The matrix has 26 conditions, three repetitions per condition on S3-A and S3-B (156 trials). Each shared allocation reports the entire inter-segment gap. Radio and RF initialization are absent. The app-only campaign preflights both enrolled devices before writing, installs the candidate, captures raw descriptor bytes, restores the IQTEL2 radio-off baseline, and verifies final preflight.

## Build

Build against the pinned ESP-IDF 5.5.5 worktree and GDMA patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-boundary-microcut-sweep\build.ps1
```

The build emits `s3-gdma-eof-geometry-1052-boundary-microcut-sweep-0.1.0.bin` and a hash-linked build receipt under `specimens/s3-psram-probe/artifacts/`.

## Physical capture

An optional S3-A commissioning smoke can be run with one repetition. Keep it in a separate attempt directory; the paired summarizer is for the two-board, three-repeat matrix:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-boundary-microcut-sweep\run_physical_campaign.ps1 -Boards @('S3-A') -Repetitions 1 -AttemptName physical-smoke
```

Run the paired campaign with the default two boards and three repetitions:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-boundary-microcut-sweep\run_physical_campaign.ps1 -AttemptName physical-attempt05 -Repetitions 3
```

The campaign writes raw UART records and per-board flash, restore, and preflight receipts under `evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/`.

## Receipt-checked analysis

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-boundary-microcut-sweep\summarize_fixed_offset_cut_sweep.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204\physical-attempt05 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204\physical-attempt05\derived-comparison
```

The derived comparison rechecks each raw capture using the independent analyzer and validates board identity, firmware hashes, the preregistered matrix, restoration receipts, and final radio-off preflight. It reports raw-byte associations against the deterministic source pattern; those associations do not establish the internal DMA/cache mechanism.

## Paired physical result — 2026-12-04

Attempt04 completed the two-board, three-repeat matrix: 156 trials, 60 PASS and 96 target FAIL. Candidate app-only image SHA-256 is `7BA99B95B2A06B46048F93C304AB0D2C68DB44239C7A014750CD518DE54A4A3D`; build-receipt SHA-256 is `6B6C0D79A0D9F692081FCCEC47701E23A407BBAA53204DB9B6445CBBAC1CA359`.

| Domain | First cut | Shared PASS/FAIL | Gap intact | Exact predicted byte pattern | Segment-2 source-offset candidate |
|---|---:|---:|---:|---:|---|
| PSRAM | 29 | 0/6 | 0/6 | 6/6 | 32 bytes, 6/6 |
| PSRAM | 30 | 0/6 | 0/6 | 6/6 | 32 bytes, 6/6 |
| PSRAM | 31 | 0/6 | 0/6 | 6/6 | 32 bytes, 6/6 |
| PSRAM | 32 | 6/0 | 6/6 | 6/6 | 32 bytes, 6/6 |
| PSRAM | 33 | 0/6 | 0/6 | 0/6 | 64 bytes, 6/6 |
| PSRAM | 34 | 0/6 | 0/6 | 0/6 | 64 bytes, 6/6 |
| SRAM | 29–31 | 0/18 | 0/18 | No segment bytes | Target TIMEOUT |
| SRAM | 32–34 | 18/0 | 18/18 | 18/18 | Sequential offsets 32/33/34 |

The paired outcomes matched in all 78 cross-board condition/repeat pairs. Of these, 60 pairs contained segment bytes and all 60 raw-hash lists matched; the other 18 were matching SRAM target-timeout pairs without segment bytes. Separate/shared outcomes matched in all 72 pairs; 54 byte-bearing pairs had matching raw hashes and 18 timeout pairs had no segment bytes. No asymmetric raw-data availability was found.

For PSRAM cuts 29–31, the shared gap and segment 2 matched the preregistered burst-32 boundary pattern at source offset 32. Cut 32 passed with an intact gap. At cuts 33 and 34, the gap exactly contained payload bytes `[cut:64]`; segment 2 associated with source offset 64 but did not complete the expected pattern. On both boards and all three repetitions, segment 2 contained 988 bytes matching the source payload from offset 64, then four zero bytes, then 27 (`cut 33`) or 26 (`cut 34`) untouched `0xA5` bytes. The captured source backing at indices 1052–1055 was `7A FD 80 03`, so the four returned zero bytes do not match that backing. This is a measured partial-transfer signature, not an identified hardware mechanism.

The receipt-checked [corrected comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.md) has SHA-256 `8E781CDF8A7C47C7D86D06FB4D38C4DBA42486E9073615FC4021A6119A24BCFF`; the [machine-readable comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.json) has SHA-256 `52725078CD32DE967EAEB20D32D9D2486AEAE2B3450815F85E65F127E4B5BA18`. The comparison schema was bumped to `/2` because raw-hash matches now exclude pairs with no bytes. Attempt history is in the [attempt-dispositions record](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/attempt-dispositions.md).

Both boards restored app-only to the IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No RF path ran. The independent microcut and flash-enrollment tests passed 6/6 and 23/23; Python compilation and the paired raw-record reanalysis passed.

**Next:** vary only the source-backing bytes immediately after index 1051 while keeping the transfer at 1,052 bytes and the RX geometries at cuts 32/33/34. This tests whether the repeated four-zero/sentinel tail changes with the bytes physically present beyond the declared TX transfer. Retain a source-backing dump, complete gap and RX readback, PSRAM/SRAM controls, three repeats, both boards, and app-only restoration. The result remains scoped to finite memory copies and does not qualify RF reception, continuous streaming, or arbitrary PSRAM DMA behavior.
