# GDMA burst-size and descriptor-cut sweep

This radio-off ESP32-S3 specimen varies the configured AHB-GDMA data burst while holding the TX payload at 1,052 bytes, placing EOF on the terminal RX descriptor, and capturing every RX descriptor's raw bytes. It tests internal-SRAM and PSRAM destinations on both enrolled S3 boards.

## Reproduction

From the repository root:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-burst-sweep\build.ps1
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-burst-sweep\run_physical_campaign.ps1
```

The build pins ESP-IDF v5.5.5 base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`. The image is app-only at `0x10000`. The runner verifies both enrolled boards in the IQTEL2 radio-off state before candidate writes, flashes only the application, and restores plus preflights the baseline after each board.

## Physical matrix and result

The matrix has seven 1,052-byte partitions, three configured burst sizes (16, 32, 64 bytes), two memory domains, three repeats, and two boards. It completed 252 transfers. All 126 internal-SRAM transfers passed. On each board, PSRAM passed 15/21 cells at burst 16, 9/21 at burst 32, and 6/21 at burst 64. Therefore the full matrix result is **FAIL** for copy integrity, while all scheduled trials completed and returned raw descriptor data.

| First RX descriptor length | 16-byte burst | 32-byte burst | 64-byte burst |
|---:|:---:|:---:|:---:|
| 16 | PASS | FAIL | FAIL |
| 28 | FAIL | FAIL | FAIL |
| 32 | PASS | PASS | FAIL |
| 33 | FAIL | FAIL | FAIL |
| 48 | PASS | FAIL | FAIL |
| 64 | PASS | PASS | PASS |
| Single descriptor `[1052]` | PASS | PASS | PASS |

Each status above was observed in all three repeats on both boards. The SRAM comparison passed for every row and burst.

For each failed PSRAM split, the second descriptor begins with bytes matching the statically initialized source backing buffer at the next configured burst boundary after the first descriptor: `ceil(first_length / burst) * burst`. Examples include offset 32 after a 28-byte cut at burst 16 or 32, offset 48 after a 33-byte cut at burst 16, and offset 64 after cuts 33 or 48 at burst 32. Some bodies contain untouched sentinel tails: the 33-byte cut retains 11 sentinel bytes at burst 16 and 27 at burst 32. This is an observed byte association for these finite copies. It does not prove address rounding, cache behavior, or a particular GDMA/PSRAM mechanism.

All 234 corresponding raw segment hashes match between S3-A/COM16 and S3-B/COM27. Both boards restored app-only to IQTEL2 image SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. Radio initialization, RF receive, and transmission were absent.

## Artifacts

- App image, 238,912 bytes: SHA-256 `707AA5761D1559EF4ABA2DA84F0FA8F8ADA626B90160F4EBB89A2EC3E61D58BC`.
- Build receipt: [JSON](../artifacts/s3-gdma-eof-geometry-1052-burst-sweep-0.4.0.build.json), SHA-256 `C0261697E63F4D9DEA7762870C85D3FEC230ADCAE8960917BD6F3955F8BF3CD9`.
- Physical comparison: [Markdown](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.md), SHA-256 `7297B7E8D62DFD5C7399427B498C51B6A39ED358BA7C294CE4C0F73E777A8D27`.
- Machine comparison: [JSON](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.json), SHA-256 `2E3E8BE71EB7D3DD1C9F0659D64B854B3E2680CB507F6942D45281B83975F455`.
- Captures: [S3-A](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/S3-A/capture-S3-A.json), SHA-256 `FDCB64434484C3F88EC17E064A1D1422B5B321893A75D7F3A580B71A21EB9CD6`; [S3-B](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/S3-B/capture-S3-B.json), SHA-256 `0755D5EA068016E65E91EA7FF24E97F207370B370DDB32F4E151AB8260D0867C`.

The image uses 238,912 bytes of the 1 MiB application partition. The build reports 16,384/16,384 IRAM bytes used, so future ISR-resident additions require a separate size check. The focused capture, summarizer, prior-cut regression, and enrollment tests passed 35/35.

## Follow-up: destination-phase sweep

The paired radio-off [phase-sweep specimen](../gdma-eof-geometry-1052-phase-sweep/) varied the legal PSRAM destination phases with SRAM controls and raw per-descriptor readback. Failures followed cut/burst combinations; phase changes did not alter PASS/FAIL results or raw-segment hashes for any multi-phase condition. The [receipt-checked comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.md) records the 420-trial result. The next discriminator varies the internal-SRAM source-buffer address phase while holding the destination at phase zero.
