# Paired CAP20 tone-fit summary

`tools/analyze_rawburst_tonefit_batch.py` applies the descriptive single-tone
fit to every validated payload in a complete, paired rawburst run. It verifies
the run-order sequence, all 24 payload and capture-receipt hashes, the adjacent
source status receipt hashes, final source-safe-off summary, and the registered
analysis disposition before it writes a new report.

For the retained Board A RX-LO screen:

```powershell
python tools/analyze_rawburst_tonefit_batch.py `
  --run-order evidence\physical\esp8266-rx-offset-bracket-20261130\run-001\run-order.json `
  --output evidence\offline\my-tonefit-summary.json
```

The batch report is post-hoc and descriptive. It records each source-on and
source-off fit, the paired differences and per-block summaries. It does not
apply a detection threshold or change the parent experiment's disposition.
Strongest-frequency selection always returns a sinusoid, including for noise.
Pairs are kept together across their four schedule blocks; the 12 pairs are not
treated as 12 independent replicates.

## 2026-11-30 RX-LO screen

The [hash-linked report](../evidence/offline/rawburst-tonefit-rxlo-boundary-review-20261130.json)
found a higher single-tone explained fraction in all 12 paired source-on
records. The median explained fraction was 0.3546 source-on and 0.02175
source-off, with median paired difference 0.3334; each block was positive in
3/3 pairs. This is an additional sample-domain description under the recorded
source-on/source-off schedule. It is not a detection threshold, proof that a
fitted component is RF, or an independently calibrated receiver measurement.

The fitted frequency is edge-limited in 11/12 source-on records: its magnitude
is exactly the search minimum of `1/2048` cycles/sample, one cycle across a
2,048-sample record. The sign varies. Those are boundary solutions, not
estimates of the underlying tone frequency; the unconstrained best fit may lie
closer to DC, where this regression is ill-conditioned against its fitted
constant. None of the 12 source-off fits hit that boundary. Treat all reported
frequencies as record-relative model output. The supplied 40 MS/s value is not
a measured sample clock.

The registered RX-LO screen remains **INCONCLUSIVE**. Its source-association
gate passed, but source-off coherence was below the registered phase
subtraction floor, so the near-DC phase-slope comparison could not be resolved.
The tone-fit summary does not upgrade that result and does not establish
absolute frequency, received power, ambient RF absence, sensitivity, bandwidth,
or compliance.
