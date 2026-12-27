# GDMA fixed destination offset / burst sweep v0.1.0

This radio-off ESP32-S3 specimen tests a 1,052-byte internal SRAM source sent through a terminal EOF descriptor chain with lengths `[28, 1024]`. It holds the second destination pointer at offset 64 inside one 1,152-byte allocation while varying configured GDMA burst size across 16, 32, and 64 bytes. Separate-allocation descriptor-chain and single-descriptor controls run in both PSRAM and internal SRAM.

The design follows the prior destination-offset experiment, which held burst size at 32 and changed the shared destination offset. This experiment fixes the destination address at 64, an aligned offset for every tested burst, to test whether the observed PSRAM byte association follows burst size. The matrix has 18 conditions: two memory domains × three burst sizes × three destination geometries, with three repetitions per condition on each enrolled S3 board.

## Build and run

Build with the pinned ESP-IDF worktree and GDMA patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-burst-sweep\build.ps1
```

Run the app-only physical experiment. The runner preflights both enrolled identities, flashes only the application image, keeps Wi-Fi and RF disabled, restores the established radio-off baseline on each board, and verifies restoration:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-burst-sweep\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3
```

Summarize the paired captures:

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-burst-sweep\summarize_fixed_offset_burst_sweep.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204\physical-attempt01 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204\physical-attempt01\derived-comparison
```

## Physical attempt 01 — 2026-12-04

The 245,104-byte app image SHA-256 is `C1F86A8F4BCBA4236A84A8C61F485DDBE34172A87B7D5B7E48113946FA235265`; its pinned ESP-IDF 5.5.5 build receipt SHA-256 is `53703E90FC15FBC43634C74CAC12C5C7F99B948250BF94BC8FA3DBF2C27E0682`. The image uses the full 16 KiB IRAM region. Focused experiment/enrollment checks passed 24/24, Python compilation and PowerShell AST parsing passed, and the target build completed.

S3-A/COM16 and S3-B/COM27 each completed all 54 trials. The combined result was 72 PASS and 36 target FAIL. All 54 cross-board condition/repetition pairs matched in disposition and raw segment hashes. Separate-allocation and shared-allocation descriptor chains matched in result and raw segment hashes for all 36 within-board paired comparisons. All 54 SRAM trials passed. In PSRAM, all 18 single-descriptor controls passed; the separate and shared `[28,1024]` conditions failed in every repetition at every burst.

At the fixed destination offset of 64, the shared PSRAM byte pattern tracked configured burst size: for burst 16 and 32, the gap prefix held `payload[28:32]`, segment 2 matched `payload[32:1052]` followed by four zero bytes, and the rest of the gap stayed canary. For burst 64, the whole 36-byte gap held `payload[28:64]`, while segment 2 matched `payload[64:1052]` followed by 36 zero bytes. All shared SRAM controls preserved the full gap canary. This supports a configured-burst association for the observed byte transition under this tested setup; it does not identify which DMA, cache, or PSRAM stage causes it.

The [receipt-checked comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) has SHA-256 `51D8DFA2160B0185302B2AFB940A3EA538F963D332F2C1BAAFAC47F9BF07869D`; the [machine comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `F6389AB2C1D508CB3E88D061B753D86521AD040F56CC91A1FFDE4954594383F1`. Raw UART records, per-board candidate/restore receipts, and final preflights are retained under the same attempt directory. Both boards were restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, transmission, or streaming path ran.

The fixed-offset burst sweep separates the burst association from destination address. A useful next discriminator is to hold burst and destination fixed while changing the first RX descriptor length around a burst boundary, with the same full-allocation capture and SRAM controls. This would test whether the observed payload transition follows cut geometry when neither burst nor destination pointer changes.

## Interpretation boundary

The experiment measures finite internal-SRAM-to-memory GDMA copies under a pinned ESP-IDF build. It can reveal whether the recorded byte pattern tracks configured burst size while the second destination address remains fixed. It cannot by itself identify the internal hardware mechanism or qualify RF acquisition, continuous streaming, audio, or transmission.

Keep raw per-board captures and receipts. Report a condition as incomplete if framing, DMA accounting, restoration, or host analysis fails. Preserve the baseline image hash and do not add Wi-Fi/PHY initialization to this radio-off specimen.
