# IDF split/stash versus same-base raw PSRAM tail control

Radio-off ESP32-S3 AHB-GDMA memory-to-memory specimen. Firmware profile `s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3` compares the pinned ESP-IDF cache-aligned RX split/merge helper with a raw all-PSRAM `[1024,28]` descriptor chain. Both use the same persistent 1,088-byte PSRAM allocation for the 1,024-byte body. The helper writes its 28-byte tail to an internal-SRAM stash; the raw control writes those bytes at PSRAM base + 1,024. This holds descriptor order and the PSRAM body base constant while changing where the tail lands.

The firmware does not initialize Wi-Fi/PHY and has no RF path. Campaigns write only the application at `0x10000`, restore the enrolled IQTEL2 application in `finally`, and require a passing radio-off final preflight. No RF receive or transmission was used.

## Build and reproduce

From the repository root, build with the pinned ESP-IDF v5.5.5 tree and GDMA v3.20 patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split-tail-control\build.ps1
python -m unittest -v tests.test_s3_gdma_idf_cache_split_tail_control tests.test_s3_gdma_idf_cache_split tests.test_s3_gdma_eof_probe_enrollment
```

For a fresh physical run on the enrolled pair:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split-tail-control\run_physical_campaign.ps1 -AttemptName physical-attemptNN
```

The runner rejects an existing attempt directory, preflights every selected board before its first write, verifies candidate identity and radio-off state, and restores each selected board even if capture fails. A one-board commissioning run can pass `-Boards @('S3-A') -Repetitions 1`; the preserved `physical-attempt01` used this form. The complete paired result is `physical-attempt02`, with three repeats on each board.

Reanalyze the paired receipts and preserved raw bytes into a new output directory:

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-idf-cache-split-tail-control\summarize_idf_cache_split.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204\physical-attempt02 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204\physical-attempt02\derived-comparison-v2
```

The summarizer independently checks every run against raw records, the build and image identities, candidate and restore receipts, radio-off preflights, exact matrix membership, cross-board hashes, and helper/raw shared-buffer addresses. Do not overwrite an existing derivation; choose another output directory for subsequent analyses.

## Tested matrix

Each board ran three repeats at configured 16-, 32-, and 64-byte bursts. Each burst used these seven conditions:

| Geometry | Destination | RX descriptor lengths | Purpose |
|---|---|---:|---|
| `idf-cache-split` | 1,024-byte PSRAM body + internal stash | `[1024, 28]` | IDF split and merge helper |
| `raw-psram-1024-28` | One aligned PSRAM allocation, tail at +1,024 | `[1024, 28]` | Same-base all-PSRAM control |
| `g28-1024` | PSRAM | `[28, 1024]` | Previously failing partial-first geometry |
| `g1052` | PSRAM | `[1052]` | Single-descriptor control |
| `g1024-28` | Internal SRAM | `[1024, 28]` | SRAM descriptor-order control |
| `g28-1024` | Internal SRAM | `[28, 1024]` | SRAM descriptor-order control |
| `g1052` | Internal SRAM | `[1052]` | Single-descriptor SRAM control |

The deterministic source is a captured 4 KiB internal-SRAM region containing a 1,052-byte payload. The host checks target and firmware identity, radio-off state, destination memory classes, descriptor lengths, buffer bases and spans, raw segment bytes, exact source matches, and the post-merge logical PSRAM payload for the IDF-helper arm.

## Physical result

The receipt-validated S3-A/COM16 and S3-B/COM27 pair completed **126 trials: 108 PASS and 18 target-reported FAIL**. Every cross-board condition/repeat pair matched in disposition and raw segment hashes (63/63). The 18 failures were all three repeats of PSRAM `[28,1024]` at each configured burst on both boards. Every SRAM condition and the PSRAM single-descriptor control passed.

Both the IDF helper and raw all-PSRAM `[1024,28]` passed all 18 trials each. Within each board/burst/repeat, those two arms used the same persistent PSRAM body base; all 18 paired base checks passed. Their two captured segment hashes were identical in all 18 pairs. Therefore, for this payload, firmware, board pair, and burst range, the 28-byte tail did not require the IDF helper's internal-SRAM stash to achieve exact readback. This does not establish why the partial-first `[28,1024]` PSRAM geometry fails or identify a GDMA/cache/PSRAM mechanism.

The original v0.1.2 raw `[28,1024]` evidence associated the second segment with source offset 32 at bursts 16/32 and offset 64 at burst 64. The v0.1.3 outcome is consistent with the broader cut/burst results: a 28-byte nonterminal first segment is the failing position in this matrix while a 28-byte terminal segment after the 1,024-byte body passes. It is a measured positional association, not causal proof.

## Image and evidence

- Candidate app image: 243,008 bytes, SHA-256 `26CAD20B0410FD9C0E460563A1BF1B42729772F13BF9F04CC2134C5151874FFA`.
- [Build receipt](../artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3.build.json), SHA-256 `CAB3E98234CE6B54B43449F6262B059F1E15E82F313311C1D3C7482E47E966E1`.
- [Size report](../artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3.size.txt): 16,384/16,384 IRAM bytes used; no IRAM headroom remains.
- [Receipt-checked paired comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/derived-comparison-v2/derived-comparison.md), SHA-256 `80848A88A767815526F1C6F9177BEFD8863C7131F5FDFBD4CF2EFEB49E050C1D`.
- [Machine comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/derived-comparison-v2/derived-comparison.json).
- [S3-A capture](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/S3-A/capture-S3-A.json) and [S3-B capture](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/S3-B/capture-S3-B.json), each with 63 raw-data trials.
- [Commissioning attempt01](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt01/) is preserved separately; it contains one S3-A repeat and is excluded from the paired summary.

The paired summary validates that both boards restored app-only to the enrolled IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran. The image consumes all 16 KiB of IRAM; keep future interrupt-resident instrumentation out of this specimen unless the memory profile is changed and requalified.

## Continuation

The same-base tail question is resolved for the tested case: stash and raw PSRAM tails produce identical bytes and outcomes. A useful next discriminator is to hold the known failing `[28,1024]` sequence constant while moving the second RX destination from a separately allocated PSRAM buffer into the first buffer's aligned backing allocation, at the next burst-compatible offset. Capture and verify the inter-segment gap and cache-sync the full allocation. Matching the prior failure would narrow the result away from separate allocations; a changed outcome would identify destination layout as a factor worth pursuing. Keep the radio off and the campaign app-only.
