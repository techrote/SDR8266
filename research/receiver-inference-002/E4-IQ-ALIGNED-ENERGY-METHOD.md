# E4 to CF32 aligned-energy association

## Status and purpose

The Board A calculation is **EXPLORATORY_POSTHOC**. This statistic was chosen
after the Board A holdout results were inspected, so its exact assignment rank
is descriptive discovery evidence, not a confirmatory p-value. The fixed
formula below is now recorded as a secondary outcome for a future Board C
session before that session's captures are observed. It does not replace or
change the separate frame-recovery, source-state, or profile-shape outcomes.

The question is whether two different ESP8266 estimator outputs covary at the
sample-index relation already declared by capture metadata: the E4 stream and
the IQ_EST complex-float stream. This tests aligned sample-domain association;
it does not infer the physical semantics of register `0x600005E4`.

The nearest retained source snapshot matching the captured RX firmware version
sets `kE4SampleStride=4`; in `acquire()`, each decimation-16 group produces one
IQ_EST output and a mean E4 value, with E4 saved at `index/4` when the IQ output
index is divisible by four. IQ and E4 frames use paired sequence numbers and
the same frame timestamp. This supports E4[n] ↔ CF32[4n] as matched decimated
estimator groups, not simultaneous raw ADC reads or independent RF samples.
The source snapshot is [commit eadfcbf](https://github.com/techrote/SDR8266/blob/eadfcbfe652a4939699e505fc0f00941d4509d1a/specimens/rx/src/main.cpp#L28-L363);
its `platformio.ini` sets version 0.1.10. The physical build receipt pins the
installed binary hash but does not record a source commit, so this is source
mechanism evidence rather than a cryptographic source-to-image binding.

## Frozen calculation

For each capture, pair the E4 value at index `n` with `CF32[4n]`. The stride of
four comes from the hash-bound E4 metadata (`iq_sample_stride=4` and
`iq_sample_indices="0, stride, 2*stride, ..."`). Use exactly 1,024 pairs from
the 1,024 E4 values and 4,096-value CF32 stream. Do not search lag, resample,
fit a clock, select windows, or choose features after seeing the result.

Compute the per-capture Pearson correlation

`r = corr(log1p(E4[n]), log1p(I[4n]^2 + Q[4n]^2))`.

For each of the 18 matched active/off pairs, compute
`atanh(r_active) - atanh(r_off)`. The overall statistic is the arithmetic
mean of those 18 paired differences. Also report every capture, pair, profile,
and block value without exclusions.

For the assignment replay, enumerate all 8,000 allowed
within-profile allocations: for each of three profiles, choose three of its
six matched pairs to be active-first. Reassign each pair's two observed capture
statistics according to each allowed orientation and recompute the mean paired
Fisher-z difference. Report the one-sided upper-tail rank and `rank / 8000`,
counting ties within `1e-12`. This assignment rank is exploratory for the
already-observed Board A data because the statistic was selected post hoc.
For a future Board C result to support exact design-based inference, use the
same pre-capture seed draw and executable schedule as the primary Board C
method; do not draw a separate seed for this secondary outcome. After the
method, analysis and toolchain are frozen and hosted-qualified, request exactly
four raw bytes per draw from the host OS CSPRNG and decode each as an unsigned
big-endian `uint32`. Record and reject every zero draw (XorShift32 cannot
advance from zero), accept the first nonzero value without modulo reduction,
and preserve all raw draws plus the accepted value, tool, UTC time,
host/runtime, method/analysis and generator hashes, template and schedule
hashes, and full plan-file hash in the pre-capture receipt. Replay verifies
hash links and the deterministic schedule but cannot prove the bytes came from
an OS CSPRNG. No Board C seed has been drawn. Without the complete provenance,
describe the enumeration as a conditional/model-based fraction rather than an
exact design-based p-value.

## Board A discovery result

The replay uses the frozen final manifest
`capture-manifest.final.json`, SHA-256
`e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5`, and the
E4 holdout plan, SHA-256
`b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`. All 36
rows, capture bindings, sidecars, raw E4 and CF32 streams, metadata, counts, and
hashes pass the replay checks.

- Active correlation median: `0.7136010792` (range `0.1909553287` to
  `0.8381501628`).
- Matched-off correlation median: `-0.0894950151` (range `-0.6527278915` to
  `0.0959411548`).
- Mean active-minus-off Fisher-z difference: `0.9473198530`.
- Balanced assignment rank: `1/8000`; the observed assignment is the sole
  value within tie tolerance at the maximum (`0.000125` nominal upper-tail
  fraction).

The records came from the confirmed geometry of **31 cm antenna-centre
spacing** and **29 cm PCB edge gap**. This result indicates a strong aligned
association between the two estimator outputs in this one commanded-source
session. It does not establish E4 as RF power, identify its register meaning,
measure RF output, demonstrate coherence, or recover messages.

## Reproducibility

- Node replay: [e4_iq_energy_coupling_replay.mjs](e4_iq_energy_coupling_replay.mjs)
- Independent standard-library Python replay:
  [e4_iq_energy_coupling_oracle.py](e4_iq_energy_coupling_oracle.py)
- Hash-bound result:
  [e4-iq-energy-coupling-receipt.json](e4-iq-energy-coupling-receipt.json)
- Cross-language and synthetic tests:
  [test_e4_iq_energy_coupling.py](../../tests/test_e4_iq_energy_coupling.py)

The two readers independently verify the manifest, schedule, capture identities,
metadata mappings and every raw-stream hash and count. Their identities,
counts, hashes and schedules must match exactly; numerical values are compared
within `1e-12`.
