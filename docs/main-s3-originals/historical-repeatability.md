# S3 250k/2s finite-spool repeatability

- Disposition: **PASS_TWO_LOSS_FREE_RUNS_PER_BOARD**
- Candidate SHA-256: `EA8865F2D0E3A99F45BBC72513EB3674803F5E66B5AFE2F195F524367EC68CED`
- Scope: two sequential finite CPU/GDMA rounds per enrolled board; no sample-index alignment
- Source transmitter and RF transmission: NOT-RUN.

| Board | CPU pairs, run 1 → 2 (Δ) | GDMA pairs, run 1 → 2 (Δ) | GDMA duration µs, run 1 → 2 (Δ) | Live batches | DMA failures | Queue HWM |
|---|---:|---:|---:|---:|---:|---:|
| S3-A / COM16 | 500,266 → 500,266 (+0) | 500,082 → 500,084 (+2) | 2,000,333 → 2,000,342 (+9) | 122 / 122 | 0 / 0 | 1 / 1 |
| S3-B / COM27 | 500,270 → 500,267 (-3) | 500,086 → 500,083 (-3) | 2,000,348 → 2,000,338 (-10) | 122 / 122 | 0 / 0 | 1 / 1 |

| Board | CPU duration µs, run 1 → 2 (Δ) | GDMA frames | Max DMA cycles, run 1 → 2 | CPU tail bytes, run 1 → 2 | Export seconds, run 1 → 2 | IQS goodput B/s | Nominal raw payload share |
|---|---:|---:|---:|---:|---:|---:|---:|
| S3-A | 2,001,070 → 2,001,069 (-1) | 977 / 977 | 135,017 → 135,017 (+0) | 768 → 772 (+4) | 4.079 → 4.094 | 250,983–251,905 | 50.20–50.38% |
| S3-B | 2,001,085 → 2,001,073 (-12) | 977 / 977 | 135,011 → 135,014 (+3) | 776 → 770 (-6) | 4.094 → 4.094 | 250,982–250,984 | 50.20–50.20% |

All four bounded GDMA captures retained zero drops and overflows, guard flags `7`, 122 live batches, queue HWM `1`, and zero DMA failures. This is a two-repeat observation, not a statistical reliability result.
Raw IQS payload reached the host at approximately 251 kB/s across these finite exports, about 50% of the 500 kB/s uncompressed payload implied by 250,000 configured complex pairs/s and signed 8-bit I/Q. This suggests the current deferred-export transport cannot carry that nominal rate continuously; a live path was not tested.
The configured 250,000 complex-pairs/s rate is 16 MHz / 64. Capture counters do not calibrate the acquisition clock. Source-off digital sample values are not calibrated RF measurements, and deferred spool export is not continuous USB-IQ streaming.

## Input receipt hashes

- S3-A: `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt04` physical `79FE7ED6DD9A2FDFA891145C9BCB05055DF9F0BD70D946781A3C9DD88786CC26`, capture `8F4FC54D8759609E9B81332C8A8447C6D49F8624691CF28459AEA999B80CF155`, analysis `77570A53616288E754DDF0B20ADA9678A74C0BDEC13C2B1F06D8F174500FD95A`.
- S3-A: `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-A/physical-attempt05` physical `DD3351ACABB7AD2B28FFD25DCBDE4B5887F8B1AB30305E7EC85EC5B3360D45AB`, capture `4D117D9EFD16E931F7E58CC08C153E94E2C1250EDBD0252074CE56BBD5F884FC`, analysis `FD3A99FA405FE640E8EFAEF7962979BA55646993DFAEBE9917D73C677C387B79`.
- S3-B: `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-B/physical-attempt01` physical `CAF392745CC2D42DF99E7E32F642B491FF0DF7C1CB457E85A1E9726F843B29FB`, capture `3A241E1836E87CC4CC904FADC0131171441E9336BF8F4C71B304831718CAACCF`, analysis `91B648C4B254D8CC0A59DF87EA97ABEBF48259B2DE81641D22415D20C5D85316`.
- S3-B: `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/S3-B/physical-attempt02` physical `2DB0C6EB137F4B100A07A9F0FC58B030B87800D3F721FBE9F4D2B3242EF140AA`, capture `0CB05FC9B1090B0739DCDA71BB0423222681D33B7306110E61A6A675663F567C`, analysis `46D0A054F31199407438A69AA2664640FC979C63088DD5E3F9937676D591B2E6`.
