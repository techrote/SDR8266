# E4 affine-clock sensitivity — frozen method

**Status:** RETROSPECTIVE_DESCRIPTIVE_ONLY. This is an offline sensitivity
analysis of already-labelled owned captures. It is not a prospective validation
or a calibrated timing measurement.

## Question

Can one bounded within-frame timing-drift model, selected only from the known
16-bit `55 D3` training header, recover any of the 24-bit tails that the
independent fixed-clock, header-only receiver missed in the three evening E4
groups, while the identical search avoids CRC-valid accepts in matched source-off
controls?

## Frozen receiver and search

- Baseline: PR #21 `preamble-only-1`, selected once by maximum Pearson
  correlation to the known 16 header bits; central 60% symbol apertures;
  61 constant periods from 0.97 through 1.03 times the record's reported E4
  cadence multiplied by 30 ms; integer frame starts; a training-only midpoint
  threshold; one 24-bit tail decode and one CRC check after the lock.
- Sensitivity model: retain the same 60% aperture, training score, header
  acceptance rule, threshold rule and one-lock/one-tail decision. Search the
  same 61 `P0` candidates, crossed with 21 affine drift values
  `q = -0.50, -0.45, ..., 0.45, 0.50` symbols. Symbol `k` has period
  `P(k) = P0 + k*dP`, where `dP = q*P0/780`; after 40 symbols the boundary
  displacement relative to constant `P0` is `780*dP = q*P0`, bounded to
  ±0.5 symbol. The centre of symbol `k` is
  `start + (k + 0.5)*P0 + (k*k/2)*dP`.
- Select only by training-header correlation. If scores tie within `1e-12`,
  prefer smaller `abs(q)`, then `P0` closer to nominal, then smaller `P0`, then
  earlier integer start, then smaller signed `q`. Estimate mark/space means and
  their midpoint threshold from the selected 16 header apertures only. Do not
  read the expected tail, CRC, source label or active/off role during search.
- Freeze the selected clock and threshold before decoding symbols 16–39 once.
  Score the resulting 24-bit tail, CRC and expected-frame match only after that
  decision. Apply the complete search unchanged to each matched source-off
  capture. Keep the three firmware/configuration strata separate.

## Endpoints and stopping rule

Primary endpoint: count active records with an exact expected 24-bit tail and a
header-accepted CRC-valid frame, separately for the fixed and affine receivers
within each of the three groups. Null endpoint: any header-accepted CRC-valid
frame in each matched source-off record. Report per-record training score,
header acceptance/errors, fitted `P0`/`q`, decoded tail and CRC; summarize each
three-pair group descriptively. Do not pool groups, calculate significance or
retune the grid after seeing results. Stop after this one frozen comparison.

An active-tail improvement with no matched-off CRC-valid candidate supports
timing sensitivity in this corpus; it does not prove timing was the physical
cause. No active-tail improvement, or an off-control CRC-valid candidate,
weakens the timing-rescue explanation. The E4 values are an uncalibrated
unsigned statistic (`0x600005E4`, mean of 16 reads per stored value). Their
reported cadence is derived and is not an independent RF sample clock. No
result identifies estimator state, RF power, coherent I/Q or a receiver
transfer function.

## Provenance

Read only the 18 evening `e4u32` records pinned by
`archive.json` to synthesis commit
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`, and their capture sidecars pinned
by `evidence/derived/sdr-renaissance-001/dsp-inputs.json`. Verify every data
and sidecar SHA-256, count, group, role, rate and expected frame before
analysis. Preserve the existing fixed-clock receipt and original decoder
outcomes unchanged. This is a same-corpus follow-up selected after those
outcomes were known.
