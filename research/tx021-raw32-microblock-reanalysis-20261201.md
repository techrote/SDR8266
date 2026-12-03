# TX021 RAW32 microblock reanalysis — 2026-12-01

## Scope

This retrospective offline analysis rechecked the completed 18-capture TX021
Board C source-state run and computed the signed-10 code-domain `q` metric in
contiguous, non-overlapping windows of 32, 64, 128, and 256 samples. The fixed
window lengths were requested for descriptive sizing work; they were not
selected by optimizing the observed result.

The [derived machine receipt](../evidence/derived/raw32-microblocks-tx021-20261201.json)
contains every per-window `q`, the per-capture window summaries, the six
capture-level summaries for each condition and length, and the exact hashes of
the frozen plan, run-order, original final analysis, payloads, and sidecars.
Its SHA-256 is
`EBD9A5455F1FCE9B1332A32E629DEBB2DD65F67D545F558D08855395CA19C1E4`.

The analyzer checks the frozen plan hash against the run-order, each planned
schedule-row hash and destination, each RAW32 and sidecar hash, CRC, receiver
profile and integrity fields, sidecar row binding, and the final TX021 analysis
link to the same plan and run-order. It then reads the low-20-bit signed-10 A/B
codes, ignores opaque upper bits, and computes
`q = sqrt(mean((A/512)^2 + (B/512)^2))` in each window. No sample-rate-to-time
conversion is made.

## Descriptive result

For each window length and condition, the table reports the median across six
scheduled captures of that capture's median window `q`. The last column is the
median across captures of each capture's within-window-q population standard
deviation. A complete capture remains the unit of replication; its windows are
nested observations.

| Window (samples) | Source-off median | ARM-only median | Bounded-active median | Bounded-active median within-capture SD |
|---:|---:|---:|---:|---:|
| 32 | 0.007695 | 0.006911 | 0.622176 | 0.066139 |
| 64 | 0.007776 | 0.006915 | 0.622925 | 0.065892 |
| 128 | 0.007736 | 0.006945 | 0.627707 | 0.064992 |
| 256 | 0.007693 | 0.006969 | 0.628356 | 0.063573 |

Across the four requested lengths, the capture-level medians remain similar in
this corpus. The within-capture spread is somewhat larger at 32 samples and
declines gradually through 256 samples, consistent with increased averaging at
longer windows. These values are descriptive code-domain measurements for the
existing commanded source conditions. They do not classify windows using the
TX021 `q=0.16` rule, estimate a new threshold, establish source attribution for
individual windows, or recover a chip/symbol sequence. ARM-only remains a
PHY-prepared gate-off control, not a verified RF-off sham.

The result supports retaining a 64-sample partition as a candidate for a
compile-only geometry/memory study: its capture-level summaries resemble the
other tested lengths in this data. This analysis used all 32 contiguous
64-sample windows in each 2,048-word capture. It did not test a sparse subset,
choose which windows a bank should retain, or justify a physical sparse-bank
receiver. A 31×64 layout therefore remains an unqualified candidate.

## Source evidence and reproduction

- Frozen plan SHA-256: `C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604`.
- Completed run-order SHA-256: `4FB29BD023ACFB36E5851479C8B625C3763F676CBBBBF74CEB257788F9FED165`.
- Final float64 TX021 analysis SHA-256: `9DC910CF23EB03B3A12C2F38BCC468A510E97C1FC956DC156D3973746163914E`.
- The original float32 precision-failure analysis is preserved separately and
  was not used as the linked final analysis.

Reproduce the derived receipt from the repository root with:

```powershell
py tools/analyze_tx021_raw32_microblocks.py `
  --plan evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json `
  --run-order evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/run-order.json `
  --output evidence/derived/raw32-microblocks-tx021-20261201.json --force
```

Focused positive and negative tests are in
[`tests/test_tx021_microblocks.py`](../tests/test_tx021_microblocks.py). The
analysis did not access hardware or serial ports.
