# GDMA destination-phase and descriptor-cut sweep

Radio-off ESP32-S3 AHB-GDMA specimen. It copies 1,052 bytes from an internal-SRAM source to internal SRAM or PSRAM, terminates EOF on the last RX descriptor, and varies the RX destination's byte phase within a 64-byte cache line.

## Reproduce

From the repository root:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-phase-sweep\build.ps1
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-phase-sweep\run_physical_campaign.ps1
```

The pinned build uses ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA instrumentation patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, quad PSRAM at 40 MHz and a 240 MHz CPU. The image is application-only at `0x10000`. The runner performs read-only baseline preflight, flashes one enrolled S3 at a time, captures data over USB Serial/JTAG, and restores plus verifies the radio-off IQTEL2 app in `finally`.

## Matrix

The five 1,052-byte partitions are `[1052]`, `[28,1024]`, `[32,1020]`, `[33,1019]`, and `[48,1004]`. Each is tested with SRAM and PSRAM destinations, configured bursts 16/32/64, three repeats, and both boards. Destination phases are constrained by the measured PSRAM RX alignment for each burst:

| Configured burst | Tested destination phases | PSRAM RX alignment |
|---:|---|---:|
| 16 bytes | 0, 16, 32, 48 | 16 bytes |
| 32 bytes | 0, 32 | 32 bytes |
| 64 bytes | 0 | 64 bytes |

The candidate allocates 64-byte-aligned backing regions, offsets the DMA-visible pointer by the selected phase, and performs cache sync on the full aligned region. Firmware reports both allocation bases and effective destination addresses; the host verifies the requested modulo-64 phase and descriptor lengths before accepting each capture.

## Physical result

All 420 transfers returned data: **312 PASS, 108 target-reported FAIL, 0 inconclusive**. Each board completed 210 transfers with 156 PASS and 54 FAIL. All 105 SRAM transfers per board passed. PSRAM failures reproduced in all three repeats and followed the descriptor-cut/burst combinations below, independent of the legal destination phase:

| First RX descriptor | Burst 16 | Burst 32 | Burst 64 |
|---:|---|---|---|
| `[1052]` | PASS at 0/16/32/48 | PASS at 0/32 | PASS at 0 |
| `[28,1024]` | FAIL at 0/16/32/48 | FAIL at 0/32 | FAIL at 0 |
| `[32,1020]` | PASS at 0/16/32/48 | PASS at 0/32 | FAIL at 0 |
| `[33,1019]` | FAIL at 0/16/32/48 | FAIL at 0/32 | FAIL at 0 |
| `[48,1004]` | PASS at 0/16/32/48 | FAIL at 0/32 | FAIL at 0 |

On each board, all **108 of 108 multi-phase raw-segment groups** had identical hashes across legal phase choices, and all **60 of 60 multi-phase trial groups** retained the same PASS/FAIL result. The 54 burst-64 raw groups and 30 burst-64 trial groups have only one legal phase, so they do not provide a phase contrast. All 378 corresponding descriptor-segment hashes matched across S3-A/COM16 and S3-B/COM27. Raw failures retain the same source-buffer boundary associations found in the prior burst sweep. The result shows no destination-phase effect within the tested aligned phases; it does not identify a GDMA, cache, or PSRAM mechanism.

The 239,504-byte app image has SHA-256 `566BE26727E264803A40855D31B2B7AB50F46C8F1287A6D52F09AE5BD8D93678`. The [build receipt](../artifacts/s3-gdma-eof-geometry-1052-phase-sweep-0.5.0.build.json) is 4,238 bytes with SHA-256 `DC0202928500A26EE94CE6CE1D1FDBA4D08690C3648B9D575B56C51AFB6BA01D`; the size report records 239,389 total image bytes and 16,384/16,384 IRAM bytes used.

The [phase-invariance comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.md) SHA-256 is `32F69D9DF6EB8D5D41BCDE60C208B370A89F4B74FE427A4BF27DB9B918810803`; the [JSON receipt](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.json) SHA-256 is `06C1597E42607AC5204A6B74D57CECF89E5D5D698923FB9223C1C702475DDC73`.

Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. The test has no Wi-Fi/PHY, RF receive, or transmission path. Focused host validation passed **26/26** tests.

## Next discriminator

Keep the destination phase fixed at zero and vary the internal-SRAM source buffer's address phase while preserving payload bytes, cut, configured burst, and EOF placement. Capture the full source backing region in the receipt so any second-descriptor source-buffer association can be compared against both physical address phase and logical payload offset.
