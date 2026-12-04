# E4 profile-label randomization audit — fixed retrospective method

**Claim class:** RETROSPECTIVE_EXPLORATORY. This calculation was selected after
the repeated-shape result was known. It is an exhaustive label-allocation
diagnostic over that archive, not a prospective confirmation or a calibrated
probability statement.

## Question

Does the normalized sample-index E4 shape track the assigned frame-profile
labels more strongly in source-active captures than in their matched source-off
controls, under the fixed leave-one-block-out template procedure?

## Inputs and preprocessing

Use exactly the 18 `randomized_matrix` E4 records (three blocks × three profile
cells × active/off pair). Validate the archive and DSP input manifest against
the hashes in the prior repeat-shape receipt; validate every E4 file and
capture sidecar against the input manifest hashes and sample counts. Require
each active/off pair to remain in the same profile-cell identity and block.
No raw file is changed.

Reuse one existing `preambleReceiver` fit per record with the frozen settings:
known 16-bit `55 D3` header only, 61 clock periods across ±3%, 60% aperture,
and the archived reported cadence as an uncalibrated alignment scale. Compare
fit outputs against the existing source-pinned repeat-shape receipt. Derive
the same 24 tail values from symbols 16–39 using only that record's header
threshold and signed mark-minus-space span. Header acceptance is not a filter.
No expected payload, CRC, decoded output, label-directed refit or tail search
is allowed.

## Statistic and allocation space

Define slots 0, 1 and 2 in each block from the frozen
`block_profile_order`; for example block 1's observed labels by slot are
`[1, 2, 0]`. For any allocation, assign labels 0, 1 and 2 bijectively to
those three slots. Keep each slot's active and matched-off records together.
For each held-out block and assigned label, build a template by pointwise
averaging the two active tails assigned that label in the other blocks.
Compute Pearson correlation between each held-out active or off tail and the
three templates. Define that record's profile margin as its assigned-label
correlation minus the larger correlation to the other two templates.

The single frozen statistic is the mean of the nine active-record margins
minus the mean of the nine matched-off margins. Enumerate all `6^3 = 216`
within-block allocations, including the observed identity assignment. Rebuild
all leave-one-block-out templates for every allocation. Report all nine
observed active/off margins, the observed statistic, all 216 statistics, its
exact rank and tie counts. Also report the off-control margins and summaries.

This enumeration is descriptive because the profile-shape result was already
examined before this statistic was selected. Do not call the rank a p-value,
confidence level or prospective randomization test. Do not add cutoffs or
binary PASS/FAIL decisions.

## Interpretation limits

Any association is limited to these nine active/off pairs, this header-fitted
and header-normalized sample-index statistic, and this retrospective profile
allocation analysis. It does not establish fresh payload recovery, RF-level
demodulation, coherent I/Q, calibrated timing, an identified receiver transfer
function, sensitivity, or generalization to another session. Physical
operations, serial access and radio emission are NOT-RUN.
