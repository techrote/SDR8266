# E4 D=16 register averaging and stride-four observation assay

**Status:** FROZEN SYNTHETIC METHOD · source-bound digital cadence model only;
no physical operations, hardware, serial, captures, seed draw, flash, or RF.

## Question

How does the pinned acquisition path's D=16 integer register mean followed by
phase-zero stride-four E4 storage change the existing header-fitted tail-order
score under the already registered observation families? Does the same
conclusion hold when the paired synthetic CF32 feature is formed by averaging
I and Q first and computing log power afterward?

This is a digital observation-chain stress assay. It does not identify the
physical meaning of register `0x600005E4`, the ESP8266's RF response, or an
absolute sample rate.

## Source-bound observation mapping

The repository receiver source pinned at
`32cffdfc6fc8f6b584fb8d4da0b845b380837404` loops over `decimation` reads,
stores `energyGroup / decimation`, and retains E4 when the IQ_EST output index
satisfies `index % 4 == 0`. For D=16 and E4 output index `n`, the modeled raw
register reads are therefore exactly:

```text
E4[n] = floor(sum(raw[64*n : 64*n + 16]) / 16)
```

Raw reads `[64*n + 16, 64*n + 64)` do not contribute to this E4 value. They
still advance the synthetic latent response before the next retained group.
The first retained group is phase zero. A 1,024-point stored record maps to
65,536 raw register-read ticks. The tick scale is a count mapping, not a time
or frequency calibration.

The 40-symbol frame schedule, nominal start 128, period 16, header fit, 60%
central-symbol aperture, fixed tail scores, model families, fixed seed lists,
and medium noise ratio 0.25 are inherited from the earlier synthetic assay.
Start jitter of -1/0/+1 retained sample maps to -64/0/+64 raw ticks. Period
jitter remains -2/0/+2% of the 1,024-tick nominal symbol period. The analysis
still treats retained output n as sample-domain coordinate n; it does not
apply a sub-sample centroid or aperture correction for the selected 16-read
window.

## Synthetic input and aggregation

For every selected read, evaluate the registered symbol input on the 65,536-
tick internal grid. The filtered families use a discrete first-order response
with one update per raw tick and the same 0.20-symbol time constant. State is
advanced through the 48 omitted ticks between each pair of selected averaging
windows. The `state_only`, `state_drift`, direct ASK, filtered ASK, mixed, and
mark-count-preserving shuffled-tail families and their profile codewords are
unchanged.

For E4, each selected raw register value is rounded to a nonnegative integer,
the 16 integers are summed, and integer division by 16 is applied before the
active/off residual noise is added. To keep the retained-sample noise equal to
the earlier assay's `sigma_over_mark_space=0.25`, independent raw-read noise
has standard deviation `4*sigma` and is averaged analytically. This is the
Gaussian mean variance for 16 independent reads; it does not measure hardware
noise.

For the second feature, synthetic real/imaginary estimator codes are rounded
to signed 16-bit integers per selected read, averaged with truncation toward
zero and saturation, and converted to float32. The existing `log1p(re²+im²)`
feature is then computed. Independent complex residual noise is analytically
averaged at the output stage; the raw-read component standard deviation is
`4*sigma`, so the retained standard deviation matches the earlier assay.
This models the digital ordering of I/Q averaging and log-power conversion;
it does not claim that physical CF32 values have RF I/Q semantics.

The null threshold is recomputed for each feature from the 95th nearest-rank
quantile of the two payload-independent calibration families, all three fixed
profiles, and 24 calibration seeds. The threshold is then evaluated on 96
separate holdout seeds. Six reporting blocks of 16 seeds are retained. No
holdout value tunes a threshold. The full per-record holdout and calibration
score rows are preserved to permit independent replay. Holdout records are a
hash-bound JSONL sidecar named in the compact result report.

## Predeclared interpretation

- A constant-input control must pass through the exact integer D=16 and
  phase-zero stride-four mapping unchanged.
- A unit impulse inside a selected 16-read group contributes exactly 1/16;
  an impulse in the 48 omitted reads contributes zero to E4.
- A zero-noise direct ASK control must retain a positive exact-order score;
  the payload-independent constant-tail control must not acquire a positive
  exact-order score beyond floating tolerance.
- Report the new cadence-model summaries beside the frozen earlier
  0.25-noise summaries. Changes quantify only the effect of these synthetic
  assumptions and score implementation.
- Detection fractions are generated-case fractions, not physical error rates,
  sensitivity, p-values, or calibrated confidence.
- No outcome identifies source envelope, AGC, estimator state, analog
  coupling, RF sample rate, or E4 register semantics.

## Reproduction

```powershell
node research/receiver-inference-002/e4_register_decimation.mjs self-test
node research/receiver-inference-002/e4_register_decimation.mjs run dist/e4-register-decimation.json
python research/receiver-inference-002/e4_register_decimation_oracle.py --node-report dist/e4-register-decimation.json
python -m unittest tests.test_e4_register_decimation -v
```

The freeze binds this method, Node generator, Python oracle, tests, the pinned
receiver source, and the earlier synthetic freeze/result used for comparison.
