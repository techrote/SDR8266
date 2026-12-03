# E4/CF32 fixed-lag specificity diagnostic

## Status

This is a **RETROSPECTIVE_DESCRIPTIVE_ONLY** diagnostic on the previously
observed Board A session. It adds no p-values, assignment tests, confidence
intervals, or confirmatory claims. It does not modify the frozen exact-alignment
replay or its receipt.

## Fixed calculation

First run the existing hash-pinned E4/CF32 replay. It verifies the manifest,
plan, schedule, capture bindings, sidecars, metadata, raw hashes and counts.
This diagnostic re-reads and re-hashes every referenced E4 and CF32 raw stream
before computing its values.

For each capture and each fixed offset
`δ ∈ [0, 1, 2, 3, 4, 16, 64, 256]`, compute

`rδ = corr(log1p(E4[n]), log1p(I[4n+δ]^2 + Q[4n+δ]^2))`.

Use `n = 0..floor((4095−δ)/4)`, so the count is
`floor((4095−δ)/4)+1`. Samples that would exceed the CF32 array are omitted;
there is no wrap, lag search, resampling, per-capture offset selection, or
feature selection. Report every capture, every matched active/off pair, and
overall, by-profile, by-block, and profile-by-block descriptive summaries at
each offset. Group summaries include active/off median `r` and mean/median
matched-pair `atanh(r_active) − atanh(r_off)`. The profile groups contain six
matched pairs each, block groups contain three pairs each, and each
profile-by-block cell contains one matched pair. No p-values are computed.

## Synthetic controls

The executable `--self-test` generates two deterministic cases:

- A slowly varying common envelope with independent small innovations in E4
  and IQ power. Nearby fixed offsets should remain strongly associated while
  the far offset is lower.
- Independent E4 and IQ-power innovations. All fixed-offset correlations
  should remain small.

These controls test the diagnostic's expected patterns; they are not models of
the ESP8266 RF path or evidence about the physical session.

## Reproduction

From the repository root:

```powershell
node research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs --self-test
node research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs --output dist/receiver-inference/e4-iq-energy-fixed-lag-run-001.json
python research/receiver-inference-002/e4_iq_energy_fixed_lag_oracle.py --node-report dist/receiver-inference/e4-iq-energy-fixed-lag-run-001.json --output dist/receiver-inference/e4-iq-energy-fixed-lag-python-run-001.json
python -m unittest tests.test_e4_iq_energy_fixed_lag_diagnostic -v
```

The two `dist/` paths must be new; choose another run identifier if either
already exists. The checked-in receipt is deliberately protected from
overwriting. To write a separate Node result, for example:

```powershell
node research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs --output dist/receiver-inference/e4-iq-energy-fixed-lag-run-002.json
```

The diagnostic cannot establish E4 register semantics, calibrated RF power,
coherence, or message recovery. Any future use as a prospective secondary
outcome requires freezing this exact method and offset list before the next
session's data are observed.
