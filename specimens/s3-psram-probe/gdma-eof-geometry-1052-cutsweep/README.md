# 1,052-byte GDMA descriptor-cut sweep

This standalone ESP-IDF specimen tests whether the observed PSRAM byte pattern follows a descriptor boundary at the configured 32-byte burst size. It uses one 1,052-byte source in internal SRAM, terminal EOF, descriptor-level raw-byte readback, and no Wi-Fi/PHY or RF path.

## Build and run

The pinned ESP-IDF/GDMA build is:

```powershell
./specimens/s3-psram-probe/gdma-eof-geometry-1052-cutsweep/build.ps1
```

The build produces profile `s3-gdma-eof-geometry-1052-cutsweep-0.3.0`, an app-only image at offset `0x10000`, and a build receipt that binds the image, IDF/GDMA source identities, PSRAM configuration, and tested matrix.

The paired physical runner selects only the enrolled S3-A/COM16 and S3-B/COM27 identities. It preflights both boards, writes the candidate app only, captures three repeats per condition, restores each board to the IQTEL2 radio-off baseline in a `finally` path, then final-preflights the baseline:

```powershell
./specimens/s3-psram-probe/gdma-eof-geometry-1052-cutsweep/run_physical_campaign.ps1 -Boards @('S3-A','S3-B') -Repetitions 3
```

The receipt-checking comparison refuses to overwrite an existing output directory:

```powershell
python ./specimens/s3-psram-probe/gdma-eof-geometry-1052-cutsweep/summarize_gdma_geometry_1052.py --output-dir ./evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison
```

## Matrix and result

The nine descriptor partitions are `[1052]`, `[4,1048]`, `[28,1024]`, `[31,1021]`, `[32,1020]`, `[33,1019]`, `[36,1016]`, `[64,988]`, and `[65,987]`. Each ran to SRAM and PSRAM destinations on both boards, three times: 108 finite copies.

The 2026-12-04 campaign passed 66/108 and failed 42/108. SRAM passed 48/54; all six `[31,1021]` SRAM runs timed out before RX_DONE or EOF, left RX non-idle, and emitted no raw descriptor data. PSRAM passed the single-descriptor control and cuts `[32,1020]` and `[64,988]` (18/54). Its other six two-descriptor cuts failed all 36 repeats.

Failed PSRAM descriptor bytes associate with source-buffer offsets 32, 64, or 96, according to the next 32-byte boundary after the first cut. Ninety-six corresponding raw segment hashes match between the two boards. The evidence is consistent with a 32-byte boundary relation for this burst setting, but does not identify the DMA, cache, or PSRAM mechanism.

The candidate image is 238,896 bytes, SHA-256 `CA8BA505438066864399BB308B6C13CA0D923183CDC1A7DB10DBE453CF0F92ED`. Both boards restored to IQTEL2 radio-off SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight.

See the [receipt-checked comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md), [build receipt](../artifacts/s3-gdma-eof-geometry-1052-cutsweep-0.3.0.build.json), [evidence catalogue](../../../docs/EVIDENCE.md), and [next burst-size discriminator](../../../docs/ROADMAP.md).
