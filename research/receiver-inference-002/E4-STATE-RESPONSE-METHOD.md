# E4 scalar one-pole response replay — frozen method

**Status:** RETROSPECTIVE_DESCRIPTIVE_ONLY. This is a same-corpus offline model
sensitivity analysis of the 18 already-labelled evening E4 records. It does
not add a physical operation or establish a calibrated RF/sample clock.

## Question

Can a single causal first-order scalar response model, selected from only the
known 16-bit `55 D3` header, recover any exact message frame missed by the
pinned fixed-clock receiver, while the same search produces no CRC-valid
accept in the matched source-off records? This is a sample-index model
comparison against the previously tested affine boundary-drift model. It is
not an identification of the physical mechanism.

## Frozen model and search

- Baseline is the pinned `preamble-only-1` receiver: 61 constant symbol
  periods over ±3% of each record's reported E4 cadence multiplied by 30 ms,
  every full-frame integer start, central 60% symbol apertures, one best
  header-correlation lock, header-derived threshold, one tail decode and one
  CRC check.
- Candidate response is a continuous-time first-order low-pass model with
  binary input levels 0/1 and response time
  `tau = {0, 0.05, ..., 0.50}` symbol durations. For a symbol with input `b`,
  previous end state `s`, and central aperture bounds `a=0.2` and `b1=0.8`,
  the normalized aperture prediction is
  `u + c*(s-u)`, where
  `c = tau/0.6 * (exp(-0.2/tau) - exp(-0.8/tau))`. The end-of-symbol state is
  `u + exp(-1/tau)*(s-u)`. At `tau=0`, the model is an ideal rectangular
  input. The state before symbol zero is set to the known first header bit,
  which is zero for `55 D3`.
- Cross all 11 response times with the baseline's same 61 period candidates
  and integer starts. For each candidate, predict the 16 header aperture
  values from `55 D3`; fit scalar offset and positive gain by least squares
  against measured header aperture means. Select by maximum positive Pearson
  correlation only. If scores tie within `1e-12`, prefer smaller `tau`, then
  period closer to nominal, then smaller period, then earlier integer start.
- Freeze the selected start, period, `tau`, offset and gain. Traverse the 40
  aperture means once. Normalize each mean using the header fit and invert the
  one-pole aperture equation:
  `input_hat = (mean_normalized - c*state_previous)/(1-c)`. Threshold at 0.5,
  update the state from the resulting bit, and decode the 24-bit tail once.
  Expected tail bytes and CRC are examined only after this decision.
- Apply exactly the same header-only search to each matched source-off record.
  Keep the three firmware/configuration groups separate. Require complete
  record and capture-sidecar SHA/count/configuration checks before scoring.

The binary stream model is deliberately narrow. It treats the measured scalar
aperture as the output of one first-order response to piecewise-constant binary
symbols. Offset/gain may vary per record. It does not fit a more general
impulse response, filter order, polarity, threshold, header, or tail.

## Endpoints and stop rule

Report the fixed-baseline and state-response active exact-frame counts and the
new per-record exact-frame rescues in each group. A rescue requires the
candidate to have an accepted header, exactly match the expected full frame,
pass CRC, and fail the same record's fixed-baseline exact-frame test. Also
report CRC-valid state-response accepts in the matched source-off records.

The overall sensitivity gate is PASS only if at least one new active exact
frame rescue occurs and there are zero matched-off CRC-valid accepts. No active
rescue weakens this one-pole explanation for this corpus. Any off-control
CRC-valid accept fails the specificity condition. Do not calculate
significance, pool the three groups, expand the parameter grid or retune from
these outcomes. Stop after this single frozen replay and its independent
oracle.

## Provenance and interpretation

Use only the 18 `e4u32` records and sidecars pinned by `archive.json` and the
decoder input manifest at synthesis revision
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`. Preserve the earlier fixed-clock,
affine-clock and randomized-matrix reports, including all 0/9 evening frame
recovery outcomes. This analysis is retrospective and selected after those
results were known.

A positive result would show that this one-pole response model can better
explain some archived scalar frames under the frozen search. It would not show
that the ESP8266 receiver has that analog transfer function, that sample timing
is physically miscalibrated, that a source is recovered prospectively, or that
E4 is complex I/Q. The E4 values are an uncalibrated unsigned statistic and
the reported cadence is not an independent RF sample clock. No RF output,
frequency accuracy or sensitivity is inferred. No device, serial port or radio
is accessed.
