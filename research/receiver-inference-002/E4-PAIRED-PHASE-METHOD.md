# E4 paired raw-window phase replay

**Status: FROZEN SYNTHETIC METHOD.** This analysis uses generated samples only.
It opens no hardware or serial port, captures no physical samples, and emits no
RF.

## Question

Does the raw-window phase trend in the completed timing/aperture grid remain
when each seed's signal model, residual timing, and underlying noise draws are
held constant across all four raw-window phase offsets?

The prior grid assigned a different seed to each phase. This assay reuses each
calibration seed and each holdout seed at phases 0, 16, 32, and 48 raw ticks.
That pairing removes seed-to-seed variation from each within-seed phase
contrast. It does not turn generated offsets into measured hardware timing.

## Fixed model and sources

- Preserve the pinned source-level D=16 integer mean and stride-four E4
  storage model: E4 index `n` averages raw ticks `[64n,64n+16)`. The three
  other phase offsets move the generated transition; they do not shift the
  modeled acquisition window.
- Preserve all six registered source families, three fixed frame profiles,
  both output domains (E4 and CF32-like log power), retained-noise ratio 0.25,
  ±1 retained-sample start jitter, and −2%, 0%, or +2% period jitter.
- Drifted synthetic controls use native `Math.cos` in Node and `math.cos` in
  the Python base oracle; the paired oracle does not replace the drift model.
  E4's integer quantization means cross-platform floating-point behavior still
  needs hosted Ubuntu/Windows replay. Fixed numeric comparison tolerances are
  for score parity only; counts, classifications, hashes and identities are
  exact. The direct-ASK primary model has no drift component.
- Use fixed central apertures 40%, 60%, and 80%. The 60% aperture is primary;
  40% and 80% are fixed diagnostics. Analysis timing remains start 128 and
  period 16 retained samples. No fit, search, or holdout selection is allowed.
- Calibration uses seeds 50,000–50,071 (72 seeds); holdout uses 60,000–60,107
  (108 seeds). Every seed occurs at all four phases. The ranges are distinct
  from the preceding assays. Each holdout seed maps to one of six consecutive
  18-seed blocks. Since each block contains two complete nine-seed timing
  cycles, every start/period jitter combination occurs twice per block.
- For each domain × aperture × phase threshold cell, use the nearest-rank
  95th percentile of the two payload-independent null models across all three
  profiles and the 72 calibration seeds: 432 scores per threshold cell. No
  holdout value can tune a threshold or setting.
- Reuse the exact standard-normal LCG draws for a given domain/profile/seed
  and active/off state at each phase. Record each draw-stream hash once in the
  report keyed by domain/profile/seed/state; each holdout row carries that
  common key plus the paired scores and phase coordinates. CF32-like
  signal-dependent scaling can change the realized noise amplitude; the
  underlying standardized draws remain paired.
- Use the Node generator's exact LCG mapping in both implementations:
  `state = (1664525 * state + 1013904223) mod 2^32`, then `uniform = state / 2^32`.
  The independent Python base oracle ordinarily uses centered uniforms
  `(state + 0.5) / 2^32`; the paired oracle overrides that one function locally
  so drift phases, shuffles, and noise draws match the frozen Node generator.

## Primary statistic and diagnostics

For each domain, the primary statistic is the holdout mean difference in
threshold exceedance fraction for `ask_direct`, 60% aperture, phase 48 minus
phase 0. The paired observations are the same 108 seeds × three profiles
(324 comparisons). Report the two phase rates, paired mean difference, the
paired exact-order-score difference distribution, and per-seed direction
counts. Sign summaries treat score values within `±1e-8` as numeric ties, in
line with the cross-runtime parity tolerance. Threshold exceedance remains the
exact registered `score > threshold` comparison. This is a deterministic
generated-case comparison. Compute no p-values or physical pass/fail gate.

Report every phase and aperture for all six models and both domains. Also
report the exact-order-score phase contrasts for offsets 16 and 32 versus 0,
the phase-48 minus phase-0 off-control contrast, and per-block summaries as
fixed diagnostics. For a given off row, the emitted sample vector is
phase-invariant; the independent oracle must verify equal off scores across
all four phases and validate each phase row against its shared per-seed
noise-stream identity.

E4 and CF32-like outputs share the same modeled IQ_EST loop. Their results are
separate derived-domain summaries, not independent physical observations.

## Completion and interpretation limits

The deterministic run must contain 10,368 calibration scores, 24 thresholds,
46,656 holdout rows, 144 phase/domain/model/aperture summaries, and six block
summaries per holdout summary. Each threshold has 432 calibration scores; each
holdout summary has 324 scores (54 per block). The Node implementation and
independent standard-library Python replay must reproduce the report and
hash-bound JSONL rows. Cross-runtime floating-point comparisons use a fixed
`1e-8 + 2e-9 * max(1, |expected|, |actual|)` tolerance, matching the
existing E4 order-specificity replay convention for JavaScript/Python score
comparison. Counts, classes, hashes, field sets, common-random identities,
and off-control equality remain exact.

This assay can show whether the prior generated phase trend survives matched
seeds and common standardized noise. It cannot establish the physical meaning
of E4, an RF response, calibrated sensitivity or power, a physical sample
clock, or frame recovery on hardware. No synthetic output is a measured error
rate or confidence statement.

## Reproduction

```powershell
node research/receiver-inference-002/e4_paired_phase.mjs self-test
node research/receiver-inference-002/e4_paired_phase.mjs freeze
node research/receiver-inference-002/e4_paired_phase.mjs run dist/e4-paired-phase.json
python research/receiver-inference-002/e4_paired_phase_oracle.py --node-report dist/e4-paired-phase.json
python -m unittest tests.test_e4_paired_phase
```

The `freeze` command writes the source-bound method/configuration receipt. The
`run` command refuses to run when any frozen source or configuration identity
has changed.
