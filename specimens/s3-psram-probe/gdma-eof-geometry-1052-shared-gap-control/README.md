# GDMA EOF Geometry 1052 Shared-Gap Control v0.1.4

This radio-off ESP32-S3 specimen tests whether the earlier failing PSRAM descriptor order [28,1024] changes when both RX segments occupy one aligned allocation. The second descriptor starts at the next configured burst boundary after byte 28. The unused interval is filled with a sentinel, captured after DMA, and independently checked by the host.

For burst sizes 16, 32, and 64 bytes, the second descriptor starts at offsets 32, 32, and 64; the corresponding gaps are 4, 4, and 36 bytes. Each shared geometry uses one 1,088-byte backing region in PSRAM or internal SRAM. Firmware initializes and cache-synchronizes that region once per transfer.

## Matrix

There are nine conditions per burst, 27 conditions total:

- Pinned ESP-IDF cache-split helper and raw all-PSRAM [1024,28] same-base control.
- Separate-allocation and shared-gap [28,1024] controls in PSRAM.
- [1052] single-descriptor PSRAM control.
- [1024,28], separate [28,1024], shared-gap [28,1024], and [1052] controls in internal SRAM.

Each board runs three repetitions. This produces 81 trials per board and 162 paired trials total. All captures retain raw UART records, exact segment bytes, gap bytes, source-region evidence, firmware identity, and recovery receipts.

## Build and software validation

From the repository root:

    .\specimens\s3-psram-probe\gdma-eof-geometry-1052-shared-gap-control\build.ps1

    python -m unittest tests.test_s3_gdma_shared_gap_control tests.test_s3_gdma_eof_probe_enrollment

The build is pinned to the repository's ESP-IDF v5.5.5 GDMA worktree and its recorded instrumentation patch. It creates an app-only image and a build receipt under specimens/s3-psram-probe/artifacts.

## Physical campaign

After the build and host validation pass, the runner performs read-only preflight on each selected board, flashes only the app partition, verifies the candidate identity and radio-off status, executes the matrix, and restores the enrolled IQTEL2 baseline during cleanup. It records output under a new attempt directory and refuses to overwrite prior evidence.

    .\specimens\s3-psram-probe\gdma-eof-geometry-1052-shared-gap-control\run_physical_campaign.ps1 -AttemptName physical-attempt03

The default is S3-A/COM16 and S3-B/COM27 with three repetitions. The runner accepts a one-board commissioning run with -Boards @('S3-A') -Repetitions 1; use a distinct attempt name for every run.

After a complete pair:

    python specimens/s3-psram-probe/gdma-eof-geometry-1052-shared-gap-control/summarize_idf_cache_split.py --attempt evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02 --output-dir evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v4

The summarizer independently reanalyzes raw UART records, checks image and restoration identities, validates the exact matrix, measures shared-versus-separate outcomes and segment hashes, and reports canary integrity. Use a new output directory for any repeated derivation.

## Evidence interpretation

A changed result between separate and shared allocation would establish layout sensitivity for these exact buffer lengths, burst settings, pinned IDF build, and enrolled boards. It would not identify a cache, GDMA, PSRAM, or silicon mechanism. Matching segment bytes and canary state are distinct observations. A changed canary is a target failure; a missing or malformed gap record makes the trial inconclusive.

The experiment performs only finite memory-to-memory copies with the radio disabled. It does not test Wi-Fi/PHY, RF reception, RF transmission, continuous acquisition, streaming, or arbitrary PSRAM DMA use.

## Current disposition

The paired physical attempt02 completed all 162 matrix trials (81 on each board): 126 PASS and 36 target FAIL. Every cross-board condition/repeat pair matched in disposition and raw segment hashes (81/81). The separate-allocation and shared-gap `[28,1024]` arms had matching outcomes and raw segment hashes in all 36 board/domain/burst/repeat comparisons, so moving the second segment into the same allocation did not rescue the tested PSRAM geometry.

All PSRAM shared-gap trials failed and changed the inter-segment canary (18/18); all shared-gap SRAM controls passed and preserved it (18/18). In every PSRAM shared-gap trial, the captured gap equaled `payload[28:offset]` and segment 2 equaled `payload[offset:1052]` followed by zero padding to 1,024 bytes. The second segment offset was 32 for bursts 16/32 and 64 for burst 64. This repeated byte pattern is associated with the tested alignment, but does not identify a GDMA, cache, PSRAM, or silicon cause.

Attempt01 remains preserved as a firmware command-table mismatch; it performed no matrix and restored both boards. Attempt02's S3-A stored result also remains unchanged even though its analyzer incorrectly required shared-SRAM segment 2 to have phase zero. Offline reanalysis corrected 12 S3-A rows from the preserved raw records; it did not rewrite any capture or receipt. The corrected analyzer explicitly verifies the PSRAM payload/gap byte pattern.

The [attempt02 derived comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v3/derived-comparison.md) has SHA-256 `3A9F5B13B88C45494477F0DA56C50BB4C3159A978D4B8362C8EAF190B421C241`; its JSON SHA-256 is `8B3EFBC64B1DFF76DF33B45C2E4F6D2B0F9140A0DC932DB9D2561385772D124D`. The receipt-checked summarizer SHA-256 is `9926649A0C7A967B9C138E9FFBE4ACE1566D2E32D1BE2B66618F14F14F0FFA78`, and its capture analyzer SHA-256 is `490CAC6F602C62AD7A92625AF6DEB3B8C89FCB090ADE6AC95DFDDF8181989AFD`.

The 245,008-byte app-only firmware image SHA-256 is `13B76E1A32C6B121B3EF0D88671828155EE7D22301AD77A6D86A983A30CBA785`; its build receipt SHA-256 is `0CEB6DDCBEA7B2020812FE69DAA974587A9AF96E61FA89F5361533AA7AF358FF`. Both boards restored app-only to the enrolled IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran. Focused host and enrollment validation passed 26/26.

**Completed below:** the [fixed-extent destination-offset sweep](../gdma-eof-geometry-1052-destination-offset-sweep/README.md) used burst 32 and offsets 32/64/96 with one constant 1,152-byte backing allocation. It found the same PSRAM byte signature at every offset on both boards.

**Next:** hold the second destination pointer at offset 64 while varying configured burst 16/32/64. This keeps the destination pointer burst-aligned in every condition and separates destination offset from burst size.
