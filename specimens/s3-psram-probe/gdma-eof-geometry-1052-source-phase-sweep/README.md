# GDMA source-phase and descriptor-cut sweep

Radio-off ESP32-S3 AHB-GDMA specimen. A single 1,052-byte internal-SRAM TX descriptor feeds a terminal-EOF RX list with one of five descriptor partitions. The RX destination phase is fixed at zero; the source payload is placed at selected offsets within a 64-byte-aligned, 4 KiB internal-SRAM backing region. RX destinations are tested in internal SRAM and PSRAM.

## Reproduce

From the repository root:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-phase-sweep\build.ps1
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-phase-sweep\run_physical_campaign.ps1
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-source-phase-sweep\summarize_source_phase_sweep.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-source-phase-sweep-20261204\physical-attempt01 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-source-phase-sweep-20261204\source-phase-comparison
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
pytest -q .\tests\test_s3_gdma_geometry_1052_source_phase_sweep.py .\tests\test_s3_gdma_eof_probe_enrollment.py
```

The build pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the v3.20 AHB-GDMA instrumentation patch (SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`). It uses quad PSRAM at 40 MHz and a 240 MHz CPU. The 240,064-byte app-only image is written at `0x10000`. The campaign runner identifies and preflights enrolled S3-A/COM16 and S3-B/COM27, captures one board at a time over USB Serial/JTAG, and restores/verifies the radio-off IQTEL2 app in `finally`.

## Matrix

The five 1,052-byte RX partitions are `[1052]`, `[28,1024]`, `[32,1020]`, `[33,1019]`, and `[48,1004]`. Each is tested against internal-SRAM and PSRAM destinations, three configured burst sizes, and three repeats on each board. The destination phase is always zero. Source phases are:

| Configured burst | TX source phases relative to 64-byte backing region |
|---:|---|
| 16 bytes | 0, 4, 8, 12 |
| 32 bytes | 0, 8, 16, 24 |
| 64 bytes | 0, 16, 32, 48 |

The firmware fills the source backing region with context bytes, writes the same logical payload at each selected phase, and points the single TX descriptor at `backing + phase`. It reports the complete source region, its base address, the effective TX pointer, the reported TX alignment, and the measured modulo-64 phase. The host independently verifies these values and checks raw bytes from every RX descriptor. This is 120 conditions × three repeats × two boards = 720 physical transfers.

## Physical result

The receipt-checked trial matrix is **504 PASS / 216 FAIL**: each board reported 252 PASS / 108 FAIL. All 360 internal-SRAM destination transfers passed. For PSRAM destinations, all outcomes repeated across the selected source phases and three repetitions:

| RX partition | Burst 16 | Burst 32 | Burst 64 |
|---|---|---|---|
| `[1052]` | PASS | PASS | PASS |
| `[28,1024]` | FAIL | FAIL | FAIL |
| `[32,1020]` | PASS | PASS | FAIL |
| `[33,1019]` | FAIL | FAIL | FAIL |
| `[48,1004]` | PASS | FAIL | FAIL |

Every cell above includes all four tested source phases and three repeats per board. Across the **180 matched phase families**, result and raw-segment hashes were invariant in all 180. Across the 360 matched condition/repeat pairs, raw segment hashes, source backing hashes, and PASS/FAIL results matched between S3-A and S3-B.

In each failing PSRAM split, the second RX segment’s bytes associate with a logical TX-payload offset at the next configured burst boundary after the first RX cut:

| RX partition | Burst | Associated logical payload offset |
|---|---:|---:|
| `[28,1024]` | 16 / 32 / 64 | 32 / 32 / 64 |
| `[32,1020]` | 64 | 64 |
| `[33,1019]` | 16 / 32 / 64 | 48 / 64 / 64 |
| `[48,1004]` | 32 / 64 | 64 / 64 |

The association stays at the same logical TX-payload offset as the physical source phase changes. The raw second segments match 988–1,020 bytes of their candidate source slices; the remainder is consistent with the zero-filled backing after the 1,052-byte payload. This is measured content association consistent with advancing to a burst-rounded RX descriptor boundary. It does not establish the GDMA, cache, PSRAM, or silicon mechanism. The TX side is a single descriptor throughout; only the RX descriptor geometry varies.

The [derived comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.md) has SHA-256 `DF308BE070B228D14E70801B9AFC049D4E73499FDAAD7690D677F3A042B5AE52`. Its machine-readable [JSON comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.json) has SHA-256 `F2B68C33E81BC0A63A40943A54CAABE7C0D74A762201B8A1C34558A054E5B781`. The raw capture receipt SHA-256 values are S3-A `B1C1F3C27F157A0485A46FDB5F3FF2DB6DFD502260B58F692AD33EC8748CBBD2` and S3-B `FA6BDB117B4DE45EBA1843016C63BBD5E65AA770727E65D032F994475B416CF4`.

The app image SHA-256 is `AE1DF29C3A7EFC4B587D6B6D5047D485BF0A051684F26FBBE143D273AC6629DB`; the 4,371-byte [build receipt](../artifacts/s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0.build.json) SHA-256 is `3B950F83FCF6A9C5B92C6249950CDCACE4CAEB7E16A5DEE1022AA5EBD0CFEDA4`. The linked summary validates all candidate, capture, restore, and final-preflight receipts. Both boards restored to the IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. The firmware did not initialize Wi-Fi/PHY or expose RF receive/transmit paths. Focused host/enrollment tests passed **21/21**.

## Next discriminator

Source address phase and destination address phase do not explain the PSRAM split behavior. The pinned ESP-IDF `esp_dma_split_rx_buffer_to_cache_aligned()` helper turns a cache-line-aligned 1,052-byte PSRAM destination into a 1,024-byte aligned PSRAM body followed by a 28-byte internal-SRAM stash tail (for 32- or 64-byte cache lines). Reproduce that helper's RX chain with direct AHB-GDMA and compare it with the failing `[28,1024]` PSRAM control, a single-descriptor PSRAM control, and SRAM controls at bursts 16/32/64. Record raw bytes from each physical destination before the helper merges the stash. This tests a documented alignment strategy and whether staging the partial terminal bytes recovers the full payload without asserting a mechanism.
