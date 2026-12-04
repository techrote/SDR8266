# E4 one-symbol-history model comparison

**Status:** RETROSPECTIVE_DESCRIPTIVE_ONLY. This one offline replay uses the
existing randomized-matrix E4 corpus and its already frozen header-only fits.
The model and metrics are fixed in this document and the source before replay.
The corpus had prior descriptive analyses; this is a new, post-hoc model
comparison, not a confirmatory test.

The method, Node implementation and independent Python replay source identities
are recorded in `e4-symbol-history-freeze.json` before the corpus analysis. The
freeze does not contain analysis results.

## Question

After fitting only the known header, does adding one neighboring transmitted
symbol improve prediction of held-out E4 aperture levels in the known payload
over a static current-symbol model, and does that improvement differ between
active and matched source-off captures?

This compares three small scalar observation models. A predecessor term can
represent one-symbol memory or an earlier observation phase. A successor term
can represent a late aperture/timing phase or a noncausal description of
smoothed output. Either term is only a predictive association. The comparison
cannot identify its physical mechanism.

## Frozen data and alignment

- Read the 18 E4 captures in the `randomized_matrix` group: three blocks ×
  three profiles × active/source-off. Verify each raw digest, sample count,
  archive row, DSP input row, capture sidecar digest, source role and
  profile/frame identity against the pinned archive, DSP manifest and
  `e4-repeat-shape-receipt.json`.
- Reuse the receipt's `start_sample` and `period_samples` from its fixed
  receiver fit. Do not rerun or adjust the fit for this model comparison.
- Recompute 40 central-60%-aperture sample means from raw E4 values. Use those
  means in unsigned raw register units. Do not rescale from a capture's fitted
  mark/space span; the fitted intercept and slope make the model comparison
  invariant to a positive affine change of units.
- Decode each fixed profile frame MSB first. Models are trained only on header
  observations at symbol indices `k=1..14`, the same 14 rows for every model.
  Neighbor bits at both ends of the header are therefore known; no payload bit
  enters training.

## Models and held-out scoring

For observed scalar aperture `y[k]` and known bit `b[k]`, fit ordinary least
squares with an intercept:

| Model | Prediction | Header training rows |
| --- | --- | --- |
| M0 static | `a + g*b[k]` | `k=1..14` |
| M1 predecessor | `a + g*b[k] + h*b[k-1]` | `k=1..14` |
| M1 successor | `a + g*b[k] + h*b[k+1]` | `k=1..14` |

Score each model once on the planned frame's tail, without refitting. For M0
and predecessor, use indices `k=16..39` (24 symbols). For M0 and successor,
use `k=16..38` (23 symbols), because the next bit after the final tail symbol
is not specified. The successor comparison has its own M0 tail-SSE denominator
over these same 23 symbols. No expected payload, CRC, source label or model
selection affects training or the stored header fit.

For each direction report held-out sum of squared error (SSE), coefficients,
and relative SSE reduction
`G = 1 - SSE(M1) / SSE(M0)`. If the corresponding M0 SSE is non-finite or at
or below the `1e-18` raw-units-squared round-off floor, `G` is undefined.
Report every row, paired active-minus-off `G`, and
descriptive overall, profile, block, and profile-by-block summaries. Compute
no p-values, confidence intervals or PASS/FAIL gate.

## Controls and interpretation

Synthetic arithmetic controls cover a static-only stream, a stream with a
known one-symbol predecessor carryover, and a stream with a known successor
term. These check regression and evaluation indexing; they do not model the
ESP8266 receiver or RF channel.

The Node implementation solves its small normal equations directly. The
independent Python replay uses the pinned NumPy `lstsq` SVD path, then
re-decodes the raw E4 words and recomputes the apertures and held-out SSEs.
The oracle requires the repository-pinned `numpy==2.5.5` runtime.

Matched source-off fits use the historical best-header search from the base
receipt. That selection can make the off header region unusually structured;
the off estimates are a descriptive placebo, not an unbiased null model.

The E4 samples are unsigned means of a derived statistic. Reported sample
cadence is derived rather than an independently calibrated RF sample clock.
Any apparent predecessor/successor gain is therefore in sample-index space and
is confounded among estimator memory, aperture phase/timing, receiver state,
and other observation mechanisms. The result does not calibrate RF amplitude,
establish coherent complex I/Q, identify a receiver transfer function, or
generalize beyond this one historical capture series. No hardware, serial port,
capture, seed or transmitter is used.
