# GDMA EOF geometry 1052 tail prefill controls

This radio-off specimen separates the observed post-marker bytes into three matched arms on one 1,152-byte PSRAM destination:

- `DMA`: TX extensions 4 and 5, each crossed with full-allocation prefill `0xA5` and `0x5A`.
- `NO_DMA`: prefill and the same cache synchronization/readback path, with no transfer.
- `CPU_ZERO`: prefill, an explicit CPU write of zeros only to `[1057,1083)`, and the same synchronization/readback path.

RX is fixed at 1,052 bytes with cuts 33/1,019. The second descriptor starts at destination offset 64, burst is 32, and all output includes the full allocation plus the shared gap. Every candidate image is app-only and contains no Wi-Fi/PHY initialization or RF path.

## Result — paired S3-A / S3-B, 2026-12-05

Both enrolled ESP32-S3 boards (4 MiB flash, 2 MiB PSRAM) completed 24 rows each: eight conditions × three repeats. The 24 DMA rows per pair of boards remained target `FAIL` (12 per board). All 12 no-DMA control rows passed (six per board), preserving the selected canary over the full allocation. All 12 CPU-zero rows passed (six per board), with zeros only at `[1057,1083)`. In DMA, the extension-4 suffix followed the selected prefill; extension 5 showed the same 26 zero bytes under both prefills. All 24 cross-board condition/repetition pairs matched in full-allocation SHA-256 and analyzed outcome.

The initial capture receipts remain unchanged and say `INCONCLUSIVE`: the first analyzer incorrectly required the `gap` record to contain a scalar prefill field, although its schema carries the gap bytes directly. The data was correct. The initial DMA summary also failed to calculate full-allocation hashes from the raw hex record. The offline reanalysis fixes both host-analysis issues and points back to each original capture hash. It performs no device access. Raw captures, the build receipt as flashed, restored app receipts, and reanalysis are retained under [physical-attempt01](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/).

The comparison result `PASS` means the complete matrices were analyzed and the 24 board pairs matched; it does not turn the DMA target failures into transfer success. This finite memory-to-memory test does not identify whether the DMA zero suffix was actively written or became CPU-visible through cache/memory behavior.

## Reproduce

Build with the pinned IDF v5.5.5 worktree and tool environment configured in `build.ps1`:

```powershell
& .uild.ps1
```

Run the paired app-only campaign only on the enrolled S3 pair; it performs both baseline preflights before candidate writes and restores the baseline after each candidate run:

```powershell
& .un_physical_campaign.ps1 -Boards @('S3-A','S3-B') -Repetitions 3 -AttemptName 'physical-attemptNN'
```

Reanalyze retained captures without touching hardware:

```powershell
py -3.12 .eanalyze_prefill_controls.py `
  --board-a ..\..\..\evidence\physicaluxiliary\s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205\physical-attemptNN\S3-A\capture-S3-A.json `
  --board-b ..\..\..\evidence\physicaluxiliary\s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205\physical-attemptNN\S3-B\capture-S3-B.json `
  --output-dir ..\..\..\evidence\physicaluxiliary\s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205\physical-attemptNNeanalysis
```

Focused host checks:

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
py -3.12 -m pytest -q ..\..\..	ests	est_s3_gdma_tail_prefill_controls.py
```

See the [specimen notes](../README.md), [roadmap entry](../../../docs/ROADMAP.md), and [evidence ledger](../../../docs/EVIDENCE.md) for interpretation and artifact identities.
