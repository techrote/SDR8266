# E4 holdout one-symbol-history replay — frozen offline method

**Status:** RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY. This applies the
existing one-symbol-history model unchanged to the already observed 36-row
Board A holdout. The holdout's frame-recovery and profile-shape results are
known, so this is not confirmatory and has no new p-value or gate.

## Question

Does the weak predecessor/successor prediction pattern from the earlier
randomized-matrix E4 corpus recur in a separate 36-capture session, when the
same header-only receiver fit and the same scalar model are used without
retuning?

This is an out-of-cohort sample-index comparison. It cannot distinguish
estimator memory from residual timing, aperture phase, receiver state, or RF
response, and it cannot establish a calibrated sample clock or E4 register
semantics.

## Frozen inputs and fit

- Use all 36 records from the hash-pinned prospective holdout: the final
  physical manifest and its hash-pinned source-state-reference adapter produce
  the exact adapted manifest used by the original Node replay. Pin both
  manifests, the adapter and the replay's imported source files. Recompute the
  existing replay and require structured JSON equality with its pinned baseline
  receipt. Stop if any row or fit is missing, changed, duplicated, or
  incomplete.
- Re-read each E4 file as exactly 1,024 little-endian unsigned 32-bit words
  and verify its SHA-256 against the original manifest and capture sidecar.
- Reuse the exact `start_sample` and `period_samples` from the pinned
  uniform-index prospective replay. Do not refit or adjust timing for this
  model. Recompute the same 40 central-60%-aperture means in unsigned raw E4
  units.
- Freeze the profile-to-frame map from active rows in the pinned schedule.
  Active rows must match their scheduled frame. A source-off row has no
  expected transmitted frame; score it using its matched active row's assigned
  frame solely as a placebo label, and retain that assignment in the report.
- Use the frame associated with each scheduled profile, MSB first. The static
  model is `M0: y[k] = a + g*b[k]`; the predecessor model is
  `M1p: y[k] = a + g*b[k] + h*b[k-1]`; the successor model is
  `M1s: y[k] = a + g*b[k] + h*b[k+1]`.
- Fit only header indices `k=1..14`. Score the predecessor once on tail indices
  `k=16..39`; score the successor once on `k=16..38`, because the final next
  bit is unspecified. No tail, CRC, source-role, expected-recovery, or profile
  score may affect fit selection.
- For each model report
  `G = 1 - SSE(M1)/SSE(M0)`, undefined when the matching M0 tail SSE is
  non-finite or at/below `1e-18` raw-units-squared.

## Comparisons and stopping

Report all 36 records and 18 active/off pairs. Summarize active, matched-off,
and active-minus-off gains overall, by profile, by block, and by profile/block.
Include mean, median, positive-count, and pairwise active-greater-than-off
counts. Place the earlier nine-pair randomized-matrix result beside the new
cohort as historical context; do not pool the cohorts or calculate a
significance test, confidence interval, or pass/fail gate.

The replay stops after the 18 pairs. Any positive gain is a predictive
association among these fitted scalar apertures. It does not identify a
physical memory mechanism. The off captures receive the same profile bits as
their matched active rows, solely as a placebo prediction; their best-header
fits can be selection-biased and are not a calibrated null distribution.
Source-off rows are never described as having an expected transmitted frame.

## Reproduction

```powershell
node research/receiver-inference-002/e4_holdout_symbol_history.mjs self-test
node research/receiver-inference-002/e4_holdout_symbol_history.mjs run research/receiver-inference-002/e4-holdout-symbol-history-result.json
python research/receiver-inference-002/e4_holdout_symbol_history_oracle.py --node-report research/receiver-inference-002/e4-holdout-symbol-history-result.json
python -m unittest tests.test_e4_holdout_symbol_history -v
```

All operations are offline file reads and numerical calculations. No serial
port, board, transmitter, or hardware state is accessed.
