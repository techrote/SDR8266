# ESP32-S3 hybrid queue timing comparison

Evidence: eight 4.5 s receive-only captures on S3-B/COM27. The queue was 16 KiB internal + 16 KiB PSRAM in both profiles; r6 used IQTEL2 without the added timing samples and r8 used IQTEL3 timing telemetry.

| Profile | Runs | Drops | Goodput median (B/s) | Queue high-water median (B) |
|---|---:|---:|---:|---:|
| r6 | 4 | 0 | 252236 | 16874 |
| r8 | 4 | 0 | 251995 | 18046 |

## Timing telemetry (r8)

- Sampled failed-attempt-to-next-accept interval: median of run maxima 5159.27 us; range of run maxima 4987.57–5275.81 us.
- Pump work: median mean 79.8 cycles per nonempty call; median per-call maximum 6432 cycles.
- Mean sampled pump work sum per run: 959714 us over each 4.5 s capture.
- Host binary `read()` calls averaged 265.7 B for r6 and 265.7 B for r8 (median call sizes 6 B and 6 B). These calls include frame prefixes, headers, payloads, CRCs and telemetry reads; they are not USB packet sizes.
- Adding timing telemetry changed median framed goodput by -0.095% and median nonempty pump calls by -13.96%; queue high-water median changed by +1172 bytes.
- The interval includes time between pump calls. Pump-work samples stop before timing histogram updates; instrumentation overhead is therefore not fully included in pump-work totals.

## Scope

All captures had zero frame drops, CRC errors and sequence/sample-index gaps; all final radio-off checks passed. This single-board, single-host finite-capture comparison does not establish calibrated RF quality, continuous-stream reliability or general performance across devices.

S3-B was restored to baseline `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and verified radio-off.
