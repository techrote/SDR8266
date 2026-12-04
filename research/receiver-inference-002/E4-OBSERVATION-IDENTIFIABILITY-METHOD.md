# E4 observation-domain identifiability stress assay

**Status:** FROZEN SYNTHETIC METHOD · no physical operations, hardware access,
serial ports, CSPRNG draw, capture, flash, or RF.

## Question

Can the existing header-only E4/CF32-log-power tail-order score distinguish a
tail that follows the scheduled payload from an observation that has a strong
source-state level change but no payload-dependent tail? How do a smooth
shared state drift, a bounded one-pole response, and a mark-count-preserving
wrong order change the score under explicit synthetic noise and timing error?

This is an identifiability stress test for a frozen statistic. It is not a
model-selection claim about the physical ESP8266 or an estimate of its
transfer function.

## Frozen inputs and processing

The registered profile frames are `55d301a5f5`, `55d3023c0c`, and
`55d3039646`, MSB first. Each synthetic record contains 1,024 scalar samples.
The true frame start varies by `[-1, 0, +1]` samples and its period varies by
`[-2%, 0, +2%]`; the analysis deliberately keeps the nominal start 128 and
period 16. The frozen receiver uses the same 60% central-symbol aperture as
the earlier E4 order-specificity method, fits offset and mark-space gain on
header symbols 1–14, then evaluates tail symbols 16–39 once. It does no timing
search, tail fit, threshold tuning, or decode.

For each fitted record, preserve the existing two scores:

- `structure_vs_typical_rotation`: scheduled order versus median nonzero
  cyclic rotation.
- `exact_order_advantage`: scheduled order versus the best nonzero cyclic
  rotation.

The comparison uses all 24 cyclic rotations, which preserve the scheduled
tail's mark count. A deterministic shuffled permutation also preserves the
mark count and is checked not to equal a cyclic rotation.

## Synthetic observation families

Every active family includes the same known 16-bit header, a positive
source-state level offset, and independent observation noise. That makes
source-state scalar contrast available even when the tail carries no payload
information. Six model families are fixed:

1. `state_only`: header followed by a constant tail, with no tail-bit
   dependence.
2. `state_drift`: the same header and constant tail plus a smooth, bounded
   low-frequency drift shared by the two synthetic observation channels.
3. `ask_direct`: exact scheduled header and payload bits with no response
   filter.
4. `ask_filtered`: the exact scheduled bits passed through a causal
   first-order response with `tau = 0.20` symbols.
5. `mixed`: filtered scheduled bits plus the same bounded smooth state drift.
6. `permuted`: header followed by a deterministic shuffled tail with the same
   mark count, plus no bit-order fit to the scheduled tail.

The `e4` channel uses integer-valued synthetic scalar samples with baseline
1,000 off / 3,000 active and mark-space gain 1,000. The second channel creates
synthetic complex float32 samples, then applies the existing
`log1p(re² + im²)` feature at the same stride; its off / active log-power
baselines are 1.0 / 2.0 with mark-space gain 0.8. This second path is a
synthetic log-power feature only; it does not model ESP8266 complex-I/Q
semantics.

Noise levels are fixed at standard deviations 0.10, 0.25, and 0.50 times the
header mark-space gain. State drift is a fixed sum of three cosine components
with periods 512, 256, and 128 samples and amplitude 0.45 times mark-space
gain. A fixed 32-bit LCG and 12-uniform normal approximation generate all
noise and phases. These deterministic integers are synthetic inputs, not
physical randomization seeds.

## Calibration and held-out reporting

The null threshold is computed separately for each channel and noise level as
the nearest-rank 95th percentile of `state_only` and `state_drift` calibration
scores across all three profiles and 24 fixed calibration seeds (144 null
scores per threshold). The threshold is then frozen for 96 different
held-out seeds. Each held-out model/profile/noise/channel combination has 96
records, grouped into six reporting blocks of 16 seeds (48 rows per block
after the three profiles are included). Hold-out data never tune the
threshold. Quantiles use the nearest-rank rule `sorted[ceil(p*n)-1]`.

Report the mean, median, 5th and 95th nearest-rank quantiles, positive-score
count, best-zero-rotation count, and fraction above the synthetic null
threshold. Report each of the six hold-out blocks separately. Also report the
median active/off scalar RMS ratio. No p-values, confidence intervals,
physical sensitivity estimates, or inferential claims are computed.

## Predeclared interpretation

- If `state_only` shows a positive active/off scalar RMS ratio while its
  tail-order scores remain near zero, the assay demonstrates synthetically
  that scalar source-state contrast does not require payload following.
- Detection fractions quantify only how the frozen score behaves under these
  generated families and parameter bounds. They are not physical error rates.
- If `state_drift` crosses the threshold, the score is vulnerable to at least
  one registered smooth state-only process. If `ask_filtered` or `mixed` falls
  below threshold, the score misses at least one registered bit-following
  condition.
- No outcome identifies whether the physical signal is RF envelope, AGC,
  estimator state, coupling, or another cause. The next discriminating
  physical evidence must come from the separately owned acquisition campaign
  and an observation not derived from the same estimator loop; this method
  does not authorize or execute that acquisition.

## Reproduction

```powershell
node research/receiver-inference-002/e4_observation_identifiability.mjs self-test
node research/receiver-inference-002/e4_observation_identifiability.mjs run dist/e4-observation-identifiability.json
python research/receiver-inference-002/e4_observation_identifiability_oracle.py --node-report dist/e4-observation-identifiability.json
python -m unittest tests.test_e4_observation_identifiability -v
```

The committed freeze binds the method, the Node generator, the independent
Python oracle, its tests, and the prior order-specificity method and
implementation. The Node run verifies all of those SHA-256 identities before
generating the held-out result.
