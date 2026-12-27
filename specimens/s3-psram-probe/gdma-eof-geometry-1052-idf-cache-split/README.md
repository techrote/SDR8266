# ESP-IDF cache-aligned RX split and stash

Radio-off ESP32-S3 AHB-GDMA memory-to-memory specimen. It reconstructs the pinned ESP-IDF `esp_dma_split_rx_buffer_to_cache_aligned()` receive-buffer layout for a 1,052-byte payload: a 1,024-byte PSRAM body followed by a 28-byte DMA-capable internal-SRAM stash. The target captures both raw regions before calling `esp_dma_merge_aligned_rx_buffers()` and emits the merged logical PSRAM payload for independent host verification.

The candidate does not initialize Wi-Fi/PHY and contains no RF path. The campaign writes only the application partition at `0x10000`, restores the enrolled IQTEL2 application in `finally`, and requires a passing final baseline preflight.

## Build and reproduce

From the repository root, build with the pinned ESP-IDF v5.5.5 tree and GDMA v3.20 patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split\build.ps1
python -m unittest -v tests.test_s3_gdma_idf_cache_split tests.test_s3_gdma_eof_probe_enrollment
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split\run_physical_campaign.ps1 -AttemptName physical-attemptNN
```

The campaign runner refuses an existing attempt directory. It preflights both enrolled boards before candidate writes. For a focused one-board commissioning run, pass `-Boards @('S3-A') -Repetitions 1` and a fresh attempt name. The paired result in this journal uses the complete S3-A capture from `physical-attempt05` and the complete S3-B capture from `physical-attempt06`; those were separate, sequential flash/restore campaigns, not simultaneous acquisition.

To independently reanalyze the combined sequential captures:

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split\summarize_idf_cache_split.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-idf-cache-split-20261204\paired-sequential-attempt05-S3-A-attempt06-S3-B `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-idf-cache-split-20261204\paired-sequential-attempt05-S3-A-attempt06-S3-B\derived-comparison-sequential
```

## Tested matrix

Each board ran three repeats at configured 16-, 32-, and 64-byte bursts. Each burst included:

| Geometry | Destination | RX descriptor lengths | Purpose |
|---|---|---:|---|
| `idf-cache-split` | PSRAM body + internal stash | `[1024, 28]` | Pinned IDF split/merge helper |
| `g28-1024` | PSRAM | `[28, 1024]` | Known failing raw split control |
| `g1052` | PSRAM | `[1052]` | Single-descriptor PSRAM control |
| `g1024-28` | Internal SRAM | `[1024, 28]` | SRAM descriptor-order control |
| `g28-1024` | Internal SRAM | `[28, 1024]` | SRAM descriptor-order control |
| `g1052` | Internal SRAM | `[1052]` | Single-descriptor SRAM control |

The helper reported a 32-byte external cache line, head/body/tail lengths `0/1024/28`, a 2 MiB initialized PSRAM heap, and a 64-byte internal stash allocation. The host independently checks target identity, radio-off status, memory domains and descriptor lengths, raw body and stash bytes, the helper's merged output, deterministic source bytes, and every captured segment.

## Physical result

The complete sequential pair contains **108 validated trials: 90 PASS and 18 target-reported FAIL**. The 54 matched S3-A/S3-B condition/repeat pairs have identical raw-segment hashes and identical dispositions.

- All 18 IDF helper trials passed and reconstructed the same 1,052-byte payload, SHA-256 `9CB0C7D0C2C053E5F0B44650C6926DA0C2EAEAD49EBD777879AD39D1E5588738`.
- All 18 single-descriptor PSRAM trials passed.
- All 54 SRAM descriptor and single-descriptor trials passed.
- All 18 raw `[28,1024]` PSRAM trials failed with the same board-independent byte pattern.

In the raw PSRAM `[28,1024]` control, the first descriptor returned the expected 28 bytes. The second returned 1,024 bytes, but its content associated with source offset **32** for bursts 16/32 (1,020 matching source bytes followed by four zero-filled bytes) and source offset **64** for burst 64 (988 matching bytes followed by 36 zero-filled bytes). The association changes with the configured burst and the first descriptor boundary. This is an observed byte pattern consistent with burst-aligned discontinuity at the partial PSRAM boundary; it does not identify the GDMA, cache, PSRAM, or silicon mechanism.

The IDF helper's tested mixed-domain split avoids that raw control failure for this payload and configuration. This qualifies one finite buffer layout on the enrolled boards; it does not establish general PSRAM DMA behavior, sustained throughput, RF acquisition, or continuous capture. The current matrix does not include a raw all-PSRAM `[1024,28]` chain, so it does not isolate the value of the internal stash from descriptor ordering.

## Evidence and artifacts

- [Receipt-checked sequential comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.md), SHA-256 `54125C9D982915C495C15B8BE1F80DE693CE6A5808464393113F92BA939170D6`.
- [Machine comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.json).
- [Sequential-pair provenance manifest](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/provenance-manifest.json).
- [S3-A complete three-repeat campaign, plus preserved incomplete S3-B attempt](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/physical-attempt05/).
- [S3-B complete three-repeat campaign](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/physical-attempt06/).
- [Preserved commissioning and failed attempts](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/).
- [v0.1.2 app image](../artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2.bin), 242,704 bytes, SHA-256 `3D7156604C9B1B989A324B5E3E34693B02DC8C921FE10FAC83963D0E88840A14`.
- [v0.1.2 build receipt](../artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2.build.json), SHA-256 `D08E4D745EF2C6F70052B61785BCB8090723DFC7CF7E809E39C1A1D705230C63`.

The build uses all 16,384 bytes of the configured IRAM region. Do not add ISR-resident instrumentation without checking the image map and size report.

## Qualification and next experiment

The full three-repeat IDF helper / raw geometry campaign is **PASS for evidence completeness**: all trials are independently analyzable and both boards were app-only restored to the IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, with final preflight passing. The 18 target FAILs are expected raw-geometry control outcomes, not missing evidence. Earlier incomplete attempts remain preserved and are not included in the 108-trial derived comparison.

Focused host and enrollment tests passed **21/21**. Physical trials used no RF receive or transmission path.

**Completed in the sibling [tail-control specimen](../gdma-eof-geometry-1052-idf-cache-split-tail-control/README.md):** the raw all-PSRAM `[1024,28]` chain passed with identical segment hashes at the same persistent PSRAM body base. For this terminal-tail transfer, the helper's internal stash was not required.
