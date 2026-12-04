# E4 residual timing, aperture and raw-window phase grid

**Status:** FROZEN SYNTHETIC METHOD · source-bound digital cadence model only;
no physical operation, hardware, serial, capture, seed draw, flash, or RF.

## Question

Under the pinned ESP8266 receiver's D=16 register averaging and phase-zero
stride-four E4 storage, how does the fixed header-fitted tail-order score vary
when a generated symbol transition is positioned at four fixed phases relative
to the selected 16-read window, and when the analysis uses central 40%, 60% or
80% symbol apertures? The paired CF32-like comparator follows the same
synthetic I/Q-average-then-log-power ordering.

This tests a digital observation and analysis model. It does not determine the
physical meaning of register `0x600005E4`, identify RF response, calibrate a
sample clock, or estimate physical sensitivity.

## Source mapping and phase definition

The pinned source at `32cffdfc6fc8f6b584fb8d4da0b845b380837404` averages each
group of 16 register reads and retains IQ_EST output indices divisible by four.
Retained E4 index `n` therefore averages raw ticks `[64n, 64n+16)`; the
following 48 raw ticks are not included in that value, but the modeled filtered
state advances through them. The retained source phase is fixed at zero.

The grid keeps those acquisition windows fixed and offsets the generated
signal's frame start by `[0, 16, 32, 48]` raw ticks. These are four prespecified
positions across one 64-tick E4 stride, not measured or calibrated times. The
phase assignment is `(seed - partition_start) modulo 4`. Calibration seeds
20,000–20,143 give 36 seeds per phase; holdout seeds 30,000–30,287 give 72 per
phase. Each trace and its noise realization are deterministically reconstructed
from the same per-trial seeds across all three analysis apertures, preserving
paired comparisons.

The selected 16 raw ticks have a digital arithmetic centroid at `64n+7.5`, or
`n+0.1171875` retained-sample units. The analysis treats each stored output as
a zero-order-hold bin `[n,n+1)`. That is an explicit analysis approximation;
this grid does not declare the hardware output timestamp or infer RF time.

## Fixed model and analysis

- Keep the existing six source families, three fixed symbol profiles, 0.25
  retained-noise ratio, D=16 integer mean and phase-zero stride-four storage.
- Keep the existing generated start jitter `{-1,0,+1}` retained samples
  (equivalent to `{-64,0,+64}` raw ticks) and period mismatch `{-2%,0,+2%}`.
  Both are balanced against the four raw-window phase labels by the 36-seed
  repeating schedule.
- Fix analysis start at 128 and period at 16 retained samples. Do not fit or
  search timing, and do not choose a phase or aperture from holdout values.
- Score central apertures `{0.4,0.6,0.8}` for all 40 symbols, fit only from
  the registered header symbols, and keep the existing fixed 24-symbol tail
  order score. The 60%/zero-phase cell is the prespecified primary comparison;
  every other cell is reported as a fixed sensitivity condition.
- Keep the E4 and CF32-like score streams paired by seed, profile, model,
  aperture and phase. CF32-like values average synthetic I/Q estimator codes
  first, then calculate float32 `log1p(re^2+im^2)`.

For each domain × aperture × raw-window-phase cell, calibrate its own
nearest-rank 95th-percentile threshold from both payload-independent null
models, all three profiles and that phase's 36 calibration seeds: 216 scores
per cell, 108 from each null model. Use only the distinct holdout partition;
there are 72 holdout seeds per phase. The 24 threshold cells are fixed before
generation, and none may replace the registered primary after inspecting
holdout values.

The report must contain all 5,184 calibration scores, 24 thresholds, 31,104
hash-bound holdout rows and 144 model/domain/aperture/phase summaries. Each
summary has 216 holdout scores split over six fixed blocks of 36 scores. Every
threshold, row count, block count, phase allocation and JSONL hash is checked
by an independent Python implementation.

## Controls and completion gates

- Constant input, selected versus omitted impulses, 1,024-output boundary
  count, direct ASK and payload-independent tail controls continue to pass.
- A 64-tick integer ramp gives phase-zero through phase-three integer means
  `[7,23,39,55]`; this proves the cadence helper's phase selection only.
- The fixed phase labels are assigned exactly 36/72 times in the calibration
  and holdout partitions. The raw-window phase offset changes generated
  transition alignment while the acquisition windows remain fixed.
- Both Node and Python enforce all exact calibration/holdout/summary counts,
  separately calibrated cell thresholds, block denominators and frozen input
  hashes. Numeric replay compares every reported field and sidecar row.
- No synthetic rate, score or threshold is a physical pass/fail gate. A
  changed generated-case fraction describes only these registered synthetic
  assumptions; it cannot identify an E4 quantity or a physical receiver
  mechanism.

## Reproduction

```powershell
node research/receiver-inference-002/e4_register_decimation.mjs timing-aperture-self-test
node research/receiver-inference-002/e4_register_decimation.mjs timing-aperture-run dist/e4-timing-aperture-phase.json
python research/receiver-inference-002/e4_register_decimation_oracle.py --timing-aperture-grid --node-report dist/e4-timing-aperture-phase.json
python -m unittest tests.test_e4_register_decimation -v
```

The independent freeze binds this method, generator, oracle, tests, receiver
source, the base D=16/stride-four freeze and result, and their prior synthetic
identifiability references.
