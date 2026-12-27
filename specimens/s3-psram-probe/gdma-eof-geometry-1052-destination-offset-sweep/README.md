# GDMA Destination Offset Sweep v0.2.1

This radio-off ESP32-S3 specimen tests a 1,052-byte internal-SRAM source copied through a terminal-EOF RX descriptor chain with lengths `[28,1024]`. At configured burst 32, it varies the second destination pointer among offsets 32, 64, and 96 within one shared allocation. The same ten-condition matrix includes separate-allocation and single-descriptor controls in PSRAM and internal SRAM.

Every shared condition initializes and synchronizes a **fixed 1,152-byte aligned backing allocation**. This holds the allocation extent constant across memory domain and destination offset. Capture records include raw bytes for each descriptor and the complete inter-segment gap. The firmware has no radio initialization or RF path.

## Build and host validation

From the repository root:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-destination-offset-sweep\build.ps1
python tests/test_s3_gdma_destination_offset_sweep.py
python tests/test_s3_gdma_eof_probe_enrollment.py
```

The pinned ESP-IDF v5.5.5 GDMA worktree and instrumentation patch are recorded in the build receipt. The v0.2.1 application image is 245,280 bytes, SHA-256 `F14BEA7BAC0C6F5659E750B667345CF5892C320A6DC06D28A973E00D41016D3C`; its build receipt SHA-256 is `EDB8625D765908AF34D54919DFDF6A6A9F34DC386D9102D4BD73836AE4C5858F`. The profile uses all 16 KiB of IRAM.

## Physical run and replayable analysis

The runner verifies enrolled S3-A/COM16 and S3-B/COM27 identities, performs app-only candidate installation, verifies the radio-off state, runs the matrix, restores the enrolled IQTEL2 application, and records final preflight. It refuses to overwrite an attempt directory.

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-destination-offset-sweep\run_physical_campaign.ps1 -AttemptName physical-attempt02 -Repetitions 3
python specimens/s3-psram-probe/gdma-eof-geometry-1052-destination-offset-sweep/summarize_destination_offset_sweep.py `
  --attempt evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02 `
  --output-dir evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4
```

The attempt02 raw capture receipts were produced by host analyzer 0.2.1. The receipt-checked offline v3 comparison reanalyzes the retained UART records with host analyzer 0.2.2, correcting a metadata-only expected-gap-length field; target outcomes, raw records, and raw bytes remain unchanged.

## Physical result — 2026-12-04

Both boards completed all 30 trials. The paired matrix has 36 PASS and 24 target FAIL outcomes. All 30 cross-board condition/repetition pairs matched in raw descriptor hashes and disposition. The separate-versus-shared comparisons matched in outcome and segment hashes for all 36 board/domain/offset/repetition pairs.

All 18 shared SRAM trials passed and left the entire gap canary intact. All 18 shared PSRAM trials failed, independent of second-segment destination offset. Each PSRAM trial showed the same byte signature: the first four gap bytes held source payload bytes `[28:32]`; the second descriptor held payload bytes `[32:1052]` (1,020 bytes) followed by four zero bytes. The rest of the 36- or 68-byte gap at offsets 64 and 96 remained canary. This exact signature appeared on both boards at all three offsets.

The result shows that changing the destination offset from 32 to 64 or 96 did not change the observed PSRAM source-byte association at burst 32. It is consistent with a 32-byte boundary at the transition after the 28-byte segment, but it does not identify where that four-byte advance occurs or establish an internal GDMA/cache/PSRAM mechanism. The experiment uses one configured burst, one payload, and finite memory-to-memory copies; it does not qualify RF acquisition or streaming.

The [receipt-checked comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.md) has SHA-256 `BE1C8B63EAEE1F8F509AE2D143C5FABCC66A48ADD306DF503F4620A86B5807A4`; its JSON SHA-256 is `43A2EB8A02C1F7677B59DD7DCB237E2C9B8C3F6D1641077375CDD50B954699C1`. Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran.

## Next discriminator

Keep the first segment at 28 bytes and hold the second destination pointer at offset 64, which is burst-aligned for configured bursts 16, 32, and 64. Vary only configured burst size, using the same fixed 1,152-byte backing extent and matched SRAM controls. This decouples destination offset from burst and tests whether the observed source signature follows the configured burst boundary.
