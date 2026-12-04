# E4 and CF32 bit-order specificity assay

**Status:** RETROSPECTIVE_DESCRIPTIVE_ONLY · frozen before scoring · no new
physical operation, serial access, seed draw, or RF emission.

## Question

In the existing Board A holdout, does either observation contain a tail
sequence that follows the transmitted bit order beyond a per-capture scalar
level and the codeword's number of marks/spaces? Does this order-specificity
score differ between E4 and paired IQ_EST magnitude, and between previously
recovered and failed active rows?

This assay is designed to separate a scalar source-state contrast from an
order-dependent sample-domain relationship. It does not identify why the
relationship exists.

## Frozen source set and alignment

Use only the exact 36-row Board A/left, Board B/middle holdout captured on
2026-12-03. The source set contains 18 active and 18 matched-off captures in
18 pairs. The final manifest is SHA-256
`e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5`; its
records bind E4 bytes, E4 metadata, capture sidecars, bindings and source-state
receipts. Each sidecar binds its paired CF32 bytes and metadata. The plan,
replay adapter, invocation, baseline replay, existing one-symbol-history
freeze and result are pinned in `e4_order_specificity_freeze.json`.

For every row, use exactly `header_fit.start_sample` and
`header_fit.period_samples` from the hash-pinned existing one-symbol-history
result. Do not rerun the preamble search, change the fit, or select timing from
the tail. The pre-existing `baseline_exact_frame_and_crc` value is a fixed
stratification label only; it does not affect any fit or score.

For E4, read exactly 1,024 little-endian unsigned 32-bit words. Each stored
word is the acquisition's integer mean of 16 reads from `0x600005e4`; this is
the retained scalar E4 series, not 65,536 individually available raw reads.
For CF32,
construct `x[n] = log1p(re[4n]^2 + im[4n]^2)` from the paired 4,096-sample
little-endian complex stream, for `n=0..1023`. This applies the metadata's
fixed E4[n] ↔ CF32[4n] pairing and uses magnitude only; it discards complex
phase. Calculate the 40 symbol aperture means for each domain using a 60%
central-symbol box aperture and the frozen fractional start/period. Integrate
the piecewise-constant sample sequence exactly with linear boundary
interpolation, matching the existing aperture method.

The profile-to-frame map is fixed at:

| Profile | Frame hex |
|---:|---|
| 0 | `55d301a5f5` |
| 1 | `55d3023c0c` |
| 2 | `55d3039646` |

Frames are MSB first. On every row, fit the static header model
`y[k] = a + g*b[k]` by ordinary least squares to header symbols `k=1..14`
only. Fit `a` and `g` independently for E4 and CF32. Do not use tail values to
fit either coefficient. A source-off row uses its matched active row's frame
only as a placebo profile label; it has no expected transmitted frame.

## Fixed order-specificity score

For each row and observation domain, evaluate the 24 tail symbols `k=16..39`.
Let `b` be the tail bits from the assigned five-byte frame. For rotations
`r=0..23`, define the predicted tail bits as `b_r[i] = b[(i+r) mod 24]` and
compute `SSE_r = sum_i (y[16+i] - (a + g*b_r[i]))^2`, holding the header fit
fixed for every rotation. Rotation zero is the actual scheduled bit order;
the other 23 preserve the exact mark/space count and cyclic run structure.

Report two complementary normalized scores:

- `structure_vs_typical = (median(SSE_1..SSE_23) - SSE_0) / (24*g^2)`.
  Positive values mean the scheduled order predicts better than a typical
  count-preserving rotation. A one-symbol-shifted but still structured signal
  can also score positive here.
- `exact_order_advantage = (min(SSE_1..SSE_23) - SSE_0) / (24*g^2)`.
  Positive values mean the scheduled order predicts better than every
  nonzero rotation. This is stricter and distinguishes exact schedule
  alignment from a shifted code pattern.

Also report every `SSE_r`, the best rotation (minimum SSE, ties resolved to
the smallest rotation), zero-rotation rank, ties with zero, fitted `a/g`, and
the 24 tail means. Use a comparison tolerance of
`1e-12 * max(1, max(SSE_0..SSE_23))` only for rank/tie reporting. If `g` or a
score is non-finite, report that score as null and retain the row with an
explicit reason.

Summaries are fixed before analysis:

- For E4 and CF32 separately, report active, matched-off, and paired
  active-minus-off mean/median for both scores, positive-score counts,
  best-zero-rotation counts, and all 18 pair differences.
- Report active rows separately by the existing decoder outcome:
  9 expected-frame-plus-CRC recovered and 9 failed. This is descriptive
  stratification, not a new gate.
- Report profile and block values without pooling them into a p-value or
  significance claim. Do not fit a threshold to the results, select a
  rotation to decode, perform a randomization test, or draw a seed.

## Synthetic arithmetic controls

The deterministic self-checks use the fixed profile-0 tail and header-only
fit. They must show:

1. A header-coded fixture followed by a constant scalar-only tail gives equal
   SSE for all rotations and both scores zero within floating-point tolerance.
2. Correct ASK levels (`a + g*b` in the true tail order) produce a strictly
   best zero rotation and positive scores.
3. For the fixed profile-0 tail, a known one-symbol shift produces best
   rotation 1 and negative `exact_order_advantage`; the exact frozen fixture
   has `structure_vs_typical = 0` because zero rotation ties the median
   nonzero-rotation SSE even though rotation 1 fits exactly.
4. A fixed deterministic shuffled permutation of the same tail bits preserves
   the mark count, is not any cyclic rotation, and does not give zero rotation
   the lowest SSE. This is a synthetic fixture, not a seed draw or evidence.

These controls validate indexing and arithmetic only; they do not model the
ESP8266 RF or estimator path.

## Interpretation and limits

A positive active order advantage, especially among previously failed active
rows, is evidence that this fixed sample-domain feature retains information
about the known message order despite failed frame recovery. It would not
establish a payload-blind receiver, an unknown-payload link, calibrated RF
power, physical sample rate, a coherent interval, or an RF-side cause. A
positive E4 score with no CF32 magnitude score would describe different
observable outputs from the same receiver acquisition, not independent
hardware measurements.

A zero or negative score is inconclusive, not evidence that information is
absent. The fixed header alignment can miss residual drift or acquisition
state; the off rows use placebo labels; the rotations are dependent controls;
slow environmental or receiver-state variation can align with code order; the
CF32 feature omits phase; the recordings come from one receiver, one source
and one physical session; and the codebook contains only three fixed frames.
Absolute RF and sample-clock scales remain uncalibrated. The historical plan's
seed provenance limitation also precludes adding inferential claims here.

## Reproduction

From the repository root:

```powershell
node research/receiver-inference-002/e4_order_specificity.mjs self-test
node research/receiver-inference-002/e4_order_specificity.mjs run research/receiver-inference-002/e4_order_specificity_result.json
python research/receiver-inference-002/e4_order_specificity_oracle.py --node-report research/receiver-inference-002/e4_order_specificity_result.json
python -m unittest tests.test_e4_order_specificity -v
```

The runner verifies every frozen source and input hash before reading the
capture rows. It performs only local file reads and numerical computation.
