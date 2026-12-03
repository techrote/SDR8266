# TX021 fixed-window q replay — 2026-12-02

## Question and method

This host-only study asks how signed-10 code-domain q varies inside the
completed 2,048-word TX021 captures when read in fixed, contiguous,
non-overlapping windows of 32, 64, 128 and 256 words. It is a descriptive
replay of the existing 18-capture Board C source-off / ARM-only / bounded-active
session, not a new capture or a sample-time analysis.

The tool first invokes the retained TX021 integrity verifier for the frozen
schedule, run order, raw payloads, sidecars, source-state receipts and
restoration. It then decodes signed 10-bit A and B codes directly from
little-endian RAW32 words and computes
`q = sqrt(mean(A^2 + B^2)) / 512` in each fixed window. The upper word bits
are ignored. Every window replay agrees with the prior TX021 microblock oracle
within `1e-15` (maximum absolute difference `0.0`); a separate byte-indexed
test oracle checks the direct calculation and all boundaries.

The [derived receipt](../evidence/derived/tx021-fixed-window-study-20261202.json)
binds the plan, run order, original analysis, every payload/sidecar, and five
source files. Its SHA-256 is
`465CA2D3FFDADFB518EF5593166CF6EAF7167E4031B83A6F3279972A8EB01851`.

## Results

For each size, the table shows the median across six capture-level window
medians, with the observed minimum and maximum of those six capture medians.
Block contrasts compare the bounded-active capture median with the matched
source-off or ARM-only capture median for each of six blocks.

| Window words | Source-off median [range] | ARM-only median [range] | Bounded-active median [range] | Active−off / active−ARM block median | Positive blocks |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 0.007695 [0.006832, 0.008082] | 0.006911 [0.006371, 0.008621] | 0.622176 [0.527977, 0.707107] | 0.614551 / 0.614823 | 6/6 each |
| 64 | 0.007776 [0.006866, 0.008317] | 0.006915 [0.006312, 0.008520] | 0.622925 [0.527513, 0.707107] | 0.615368 / 0.615599 | 6/6 each |
| 128 | 0.007736 [0.006772, 0.008341] | 0.006945 [0.006237, 0.008628] | 0.627707 [0.527286, 0.706340] | 0.620171 / 0.620412 | 6/6 each |
| 256 | 0.007693 [0.006776, 0.008742] | 0.006969 [0.006174, 0.008581] | 0.628356 [0.528000, 0.698706] | 0.620830 / 0.620997 | 6/6 each |

At all four sizes, active capture-median and nested-window envelopes are
separate from both controls. At 64 words, the lowest active nested-window q is
`0.498415`; the largest nested-window q in either control is `0.010994`.
These window counts are descriptive and are not additional independent
replicates. The six scheduled captures per condition are the independent unit
for this comparison.

## Interpretation and next experiment

This result supports 64-word rows as a practical preregistration candidate:
they match the smoke-tested BANK32 row width and the existing 31×64 SRAM layout
candidate. The data do not show that 64 words is optimal; all four sizes
separate the three conditions strongly.

The bounded-active TX021 stimulus was a 30 ms source window, not the fixed
31-chip ASK pilot. The analysis does not apply `q=0.16` to subwindows, infer a
sample rate or RF time, identify row-to-symbol alignment, recover chips, or
measure RF amplitude. ARM-only means the PHY was prepared with its gate off and
does not establish independently measured RF zero. This remains a
single-session Board C descriptive result, not a receiver-transfer or
long-code-recovery claim.

Next, use the existing 31-chip transmitter and a 32-row × 64-word BANK32
snapshot to preregister a bounded, receiver-separated source-off / ARM-only /
bounded-active confirmation. Keep acquisition integrity and source lifecycle
as separate gates from interpretation. The pilot carries no CRC, so the
interpretation gate must use a prequalified matched-code threshold and the
same fixed alignment on controls; q contrast alone is insufficient.
The [snapshot-bank design note](rawburst-snapshot-bank-design-20261201.md)
contains earlier constraints to reconcile before freezing that plan.

## Reproduction

From the repository root, write a fresh receipt path (the analyzer refuses to
overwrite existing output):

```powershell
.\.venv\Scripts\python.exe tools\analyze_tx021_fixed_window_study.py `
  --output evidence\derived\tx021-fixed-window-study-replay.json
```

The focused tests are in
[`test_tx021_fixed_window_study.py`](../tests/test_tx021_fixed_window_study.py).
