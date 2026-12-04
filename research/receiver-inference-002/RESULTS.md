# RECEIVER-INFERENCE-002 — measured results and qualification boundary

## Qualified workbench and replay
Source head `aedcbcdebfa8aa964e24fad8ab96f4ef13969ba8`. PR replay [46777435326](https://github.com/techrote/SDR8266/actions/runs/46777435326), both native Windows/Linux Node 22 jobs PASS. The PR workflow uses the GitHub merge-test SHA d4489f4dc79e027efdc9f31f5b8cd459d99f7b26. Windows artifact 15553259880, Linux 15554433137. Windows ZIP was downloaded, CRC checked, and SHA-256 matched the CI log (9d1edfbacad466494d38c6561e12a82cff9779fecd5bf2427503a0332d8a8bc2).

17/17 focused checks on each OS, 96/96 nominal synthetic held-out classifications for RMS and MAD. Median RMSE index-only 0.59709, timestamp nearest 0.25930, timestamp linear 0.20507 (48 synthetic cases). Median period absolute error in synthetic time units: OLS 0.00005652, robust long-baseline median 0.00008026, local median 0.00459014. The robust estimate is not universally superior.

Stress controls, 48 examples each:
| Case | RMS | MAD |
|---|---|---|
| Weak active | 48 false negatives | 48 false negatives |
| Biased null | 48 false positives | 48 correct nulls |
| Impulse null | 48 false positives | 48 correct nulls |
| High-noise active | 48 active classifications | 48 active classifications |

No abstentions occurred. The high-noise active test does not distinguish signal from interference because it has no matched high-noise null. No probability calibration or independent physical reliability claim. The abstention band fails to flag the tested distribution shifts.

## Physical archive retrospective analysis
83/83 recordings SHA-256 and sample counts verified on both OSes; 41 matched physical pairs and one synthetic CF32. The following numbers were extracted from the Windows artifact. Median active/off ratios, and pairs with active > off:
| Group | Pairs | RMS ratio | RMS higher | Scalar AC RMS ratio | MAD ratio |
|---|---:|---:|---:|---:|---:|
| RAW32 | 16 | 82.64227 | 16 | 25.97856 | 9.53203 |
| E4 randomized matrix | 9 | 2.59336 | 8 | 2.10397 | 59.08533 |
| E4 evening failure 0 | 3 | 2.81680 | 3 | 2.37950 | 53.09534 |
| E4 evening failure 1 | 3 | 4.08381 | 3 | 3.43056 | 146.19182 |
| E4 evening failure 2 | 3 | 3.04261 | 3 | 2.48397 | 88.73060 |
| E4 early fixed | 3 | 3.93086 | 3 | 3.24044 | 6.57997 |
| CF32 physical low-IF magnitude | 4 | 1.06711 | 4 | 1.39916 | 1.84697 |

RAW32 historic threshold 0.16 again 32/32 on the same records; MAD greater in only 9/16 pairs. E4 source-state contrast survives evening failure: 9/9 pairs have larger scalar RMS despite original 0/9 recovery. That supports separating scalar response from encoded-information recovery, not changing the historical outcome. The CF32 magnitude ratio is comparatively small; no phase/fidelity conclusion follows. Raw scalar AC RMS here is not the donor's vector-centered norm. Ratios are descriptive and sensitive to small denominators; no significance or sensitivity claim.

Node host microbenchmarks (ms/call, 3613 samples for 32-tap filter, 128 samples for spectrum, 100 calls):
| | Linux | Windows |
|---|---:|---:|
| Direct FIR | 0.23292 | 0.26096 |
| Running mean | 0.12535 | 0.11524 |
| FFT | 0.23322 | 0.19581 |
| Direct DFT | 0.60068 | 1.07113 |

## Native C comparison
Compile and run on Linux:
```
cc -std=c11 -Wall -Wextra -Werror -O3 -shared -fPIC native.c -o native.so
python native_oracle.py native.so native-linux.json
```
Independent Python arithmetic oracle: 43,950 output comparisons; exact Q30 integer sums for Q15 input, maximum box error 2.98e-8; four boundary checks. Local host 4096 samples, 1000 calls: running box 0.00892 ms, Q15 32-tap FIR 0.02710 ms. These are different host experiments and should not be interpreted as MCU speedups. Box kernel uses constant accumulator storage and caller buffers; FIR uses 64-bit accumulator, at most 256 taps. Windows native C and ESP-DSP/MCU cycle qualification not performed. Native C remains a portable candidate, not active firmware.

The browser file:// interaction smoke test was blocked by the container browser administrator policy. CI checked embedded-script identity and parsing but did not perform graphical interaction. Owner browser evaluation is therefore outstanding. Physical holdout, calibration of probability, genuinely new payload recovery and identified analog receiver model are also NOT-RUN. The new lab's findings are descriptive/synthetic.

## E4 affine-clock sensitivity — 2026-12-02

This offline, retrospective test asks whether a single clock model fitted from the known 16-bit header can recover evening E4 tails that the fixed-clock header-only receiver missed. The model and thresholds were frozen in [E4-AFFINE-METHOD.md](E4-AFFINE-METHOD.md) and committed before the 18-record corpus replay. The [receipt](e4-affine-receipt.json) verifies every E4 sample file and capture sidecar against pinned hashes/counts at synthesis revision `c3bc9bcd3965abac5e473c1eeee44645ece54b03`; the archive manifest and DSP input manifest are hash-linked in the receipt. No source recordings were copied or modified.

The affine receiver searches the same 61 nominal periods as the fixed baseline, crossed with 21 fixed drift values whose cumulative displacement at the 40-symbol frame boundary is bounded to ±0.5 symbol. It chooses start, period, drift, header level and threshold using only the known training bits, freezes those values, and decodes the 24-bit tail once. Matched off records receive the same search. The per-group results are:

| Evening group | Active headers accepted, fixed → affine | Active CRC-valid/exact tails, fixed → affine | Matched off CRC-valid, affine |
|---|---:|---:|---:|
| 0 | 0/3 → 1/3 | 0/3 → 0/3 | 0/3 |
| 1 | 1/3 → 1/3 | 0/3 → 0/3 | 0/3 |
| 2 | 0/3 → 0/3 | 0/3 → 0/3 | 0/3 |

Across all nine active/off pairs, the affine model produced **0/9 exact expected tails**, unchanged from the fixed-clock baseline, and **0/9 CRC-valid matched-off candidates**. The predeclared affine timing-rescue criterion therefore **FAILS**; the broader timing cause remains **INCONCLUSIVE**. The earlier 9/9 positive active/off raw RMS contrast remains a scalar-response result and is not upgraded to information recovery.

A post-run code review found that the receipt initially calculated “additional” recoveries as the net difference between aggregate fixed and affine counts. The replay now counts per-record rescues: an affine record must be an exact expected-frame match (accepted header and valid CRC) where its paired fixed-clock result is not. A synthetic self-check covers equal aggregate counts with one rescued record offset by one lost record. Replaying the pinned data leaves every decoded record unchanged and the decision remains FAIL at 0/9; the method grid and threshold were not changed.

The affine search raised median training correlation by 0.00503 on active records and 0.00606 on off records. It selected the ±0.5-symbol drift boundary in 5/9 active and 5/9 off records. These fit changes occur on both classes and do not identify physical clock drift; they are compatible with the added search flexibility. Keep the three groups separate: group 0 records RX 0.1.16 / IQ mode 1 / TX 0.1.19; group 1 RX 0.1.10 / IQ mode unreported / TX 0.1.19; group 2 RX 0.1.10 / IQ mode unreported / TX 0.1.16.

A pinned-source and sidecar audit resolved the apparent gain-state mismatch for these captures. On all 18 records, startup INFO reports `radio=off` and `rx_gain_state=agc`; the host code stores that initial INFO object before issuing `RX PREPARE`. The separate `receiver_preparation` field reports `sp8esa-rf0-vga0`, `readback_verified=true`, and RF/VGA codes 0/0 on all 18. At pinned ESP8266 source `ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0`, `RX PREPARE` applies the fixed profile and checks PBUS mode and RF/VGA register readbacks before acknowledging preparation; the host validates that acknowledgment before sending the capture command. Therefore the startup `agc` value does not describe the capture setting. This supports the programmed/read-back profile, not calibrated analog gain or a calibrated RF response.

These records contain the unsigned `0x600005E4` statistic, each stored value being the arithmetic mean of 16 raw reads. Its scale is uncalibrated, and the reported E4 cadence is derived rather than an independent RF sample clock. The negative timing result does not rule out other estimator/observation mechanisms or prove absence of information under another protocol. The analysis is retrospective, n=3 per group, descriptive only, with no significance test or physical operation. Synthetic/core checks pass 17/17 and affine-specific checks pass 10/10 locally; Windows/Linux Node 22 qualification is tracked by the PR workflow. An independent Python/NumPy replay of the frozen 61×21×start search reproduced every selected start, clock, tail, CRC, count and hash for all 18 records.

## E4 randomized-matrix repeat-shape diagnostic — 2026-12-03

The frozen [method](E4-REPEAT-SHAPE-METHOD.md) tests whether the 24 normalized payload-symbol aperture means repeat across blocks for each of three frame profiles. Each 1,024-value active and source-off capture received the same pinned, constant-within-frame header-only fit; the expected tail was not used for fitting. The analysis leaves out one full block, trains each profile template from the two remaining active blocks, and scores held-out active, matched-off and wrong-profile tails without payload alignment. The [source-pinned receipt](e4-repeat-shape-receipt.json) covers all 18 raw files and capture sidecars.

| Profile | Active vs own-template median | Matched-off vs own-template median | Wrong-profile maximum median | Active > off | Active > wrong max |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.908 | 0.067 | -0.154 | 3/3 | 3/3 |
| 1 | 0.858 | 0.308 | 0.618 | 3/3 | 3/3 |
| 2 | 0.990 | -0.090 | 0.477 | 3/3 | 2/3 |

Across the nine held-out folds, own-profile active correlation exceeded its matched-off correlation in **9/9** and the strongest wrong-profile correlation in **8/9**. All nine active records had accepted header fits; the same best-header search accepted **2/9** source-off fits. That off-control acceptance shows why this is a controlled correlation comparison, not a new header-decoder success rate.

The result supports repeatable, profile-associated temporal shape in this randomized-matrix corpus after header-derived offset/scale normalization. It extends the prior scalar RMS contrast but remains **DESCRIPTIVE_ONLY**: three folds per profile, a retrospective capture series, and best-header alignment on every capture, with no independent sample clock or calibrated RF scale. It neither decodes a fresh message nor identifies a receiver transfer function or physical timing. The independent standard-library Python oracle matched all 18 identities, nine fold scores and three profile medians with zero displayed difference locally (verification tolerances: 1e-7 for fit fields and 1e-10 for scores). Core, affine and repeated-shape self-checks pass 17/17, 10/10 and 9/9 locally. No physical operation occurred.

## E4 scalar one-pole response replay — 2026-12-03

The frozen [method](E4-STATE-RESPONSE-METHOD.md) compares one causal
first-order scalar low-pass model against the pinned fixed-clock receiver on
the same 18 evening captures. For each capture, the model searches only the
known `55 D3` header over the same 61 period candidates and integer starts,
crossed with 11 fixed response times from 0 to 0.5 symbol. Offset and positive
gain are fit from the header, then the selected timing/response parameters are
frozen before one deconvolution and one tail/CRC decision. The matched source-
off captures receive exactly the same search. The expected frame and source
role are used only after the lock.

| Evening group | Active header accepted, fixed → one-pole | Active exact frame, fixed → one-pole | New exact-frame rescues | Matched-off CRC-valid one-pole accepts |
|---|---:|---:|---:|---:|
| 0 | 0/3 → 0/3 | 0/3 → 0/3 | 0 | 0/3 |
| 1 | 1/3 → 1/3 | 0/3 → 0/3 | 0 | 0/3 |
| 2 | 0/3 → 1/3 | 0/3 → 0/3 | 0 | 0/3 |

Across all nine active pairs, the candidate produced **0/9 exact-frame
rescues** and **0/9 matched-off CRC-valid accepts**. The preregistered
sensitivity gate therefore **FAILS** because no active frame was recovered;
the zero off-control accepts preserve specificity for this corpus. This
weakens this particular one-pole response explanation, while leaving the
underlying observation mechanism INCONCLUSIVE. It does not identify a physical
time constant or a receiver transfer function, and it does not change the
earlier 0/9 fixed-clock or affine-clock outcomes.

The [receipt](e4-state-response-receipt.json) pins all 18 source files,
capture sidecars, archive/manifest hashes, and analysis sources. The independent
standard-library Python oracle reproduced every record and decision; a second
Node replay matched the stored receipt. Core, affine, one-pole synthetic, and
Node replay matched the stored receipt. The local check runner passes core
17/17, affine 10/10, one-pole synthetic 7/7, repeat-shape 9/9 and label-
allocation 9/9 checks; four focused Python oracle tests also pass. No physical
operation occurred.

## E4 randomized-matrix profile-label allocation audit — 2026-12-03

This separate, frozen [method](E4-RANDOMIZATION-METHOD.md) analyzes the 18
`randomized_matrix` records (three blocks × three profile cells × matched
active/off captures). It reuses each record's pinned header-only fit and
header-derived tail normalization, then enumerates all 216 within-block
permutations of the three profile labels while keeping every active/off pair
together. The statistic is the mean active own-profile-minus-best-wrong
correlation margin minus the corresponding matched-off mean. The method does
not use expected payloads, CRC, decoded bits or source role to choose fits or
labels.

| Measure | Observed result |
|---|---:|
| Active minus matched-off mean profile margin | 0.5786094466270262 |
| Active margins above zero | 8/9 |
| Matched-off margins above zero | 3/9 |
| Strictly lower allocations | 210/216 |
| Tied at observed maximum | 6/216 |
| Strictly greater allocations | 0/216 |
| Ascending rank interval | 211–216/216 |

This is **RETROSPECTIVE_EXPLORATORY**: the allocation statistic was selected
after the repeated-shape result was known. Its exact rank is descriptive, not a
p-value, confidence level, prospective randomization test or binary
PASS/FAIL gate. The Python oracle independently reconstructs the 18 source
identities, prior nine-fold replay, observed fold scores and all 216 allocation
statistics; the largest Node/Python statistic difference is zero. Node's
allocation self-test passes 9/9. The result is from the randomized-matrix
stratum and does not alter the separate evening one-pole sensitivity FAIL
(0/9 active exact-frame rescues, 0/9 matched-off CRC-valid accepts), nor the
fixed/affine 0/9 recovery results. No physical operation occurred.

## E4 prospective holdout method and executable replay — 2026-12-03

The frozen [method](E4-PROSPECTIVE-HOLDOUT-METHOD.md) was preregistered for a
new E4 session. It fixed Board A as receiver, Board B as source, Board C
idle/off, and the already recorded ceiling layout at 31 cm antenna-centre
spacing and 29 cm PCB edge gap. At the time the method was frozen, no device or
RF operation had occurred; the completed physical run is recorded below.

The [schedule](e4-prospective-holdout-plan.json) has six blocks, all six
permutations of the three existing frame profiles, 18 adjacent active/off
pairs, and 36 captures. For each profile, exactly three pairs are active-first
and three are off-first. Seed 20261203 is frozen. The primary profile-specific
test enumerates the 720 assignments of the six distinct profile orders to
blocks. A separate secondary source-state test enumerates 8,000 allowed
active-first/off-first allocations. Both tests are distinct from the
retrospective 216-allocation rank above.

The [reference-template artifact](e4-prospective-templates.json) pins all 18
old matrix raw, metadata and sidecar identities and uses only the nine
historical active records to form three 24-value templates. It excludes old
raw, metadata and sidecar hashes from prospective input. The independent
Python header-fit oracle recomputed the schedule and templates with maximum
template-value error 1.11e-16. Current artifact SHA-256 values are recorded in
the continuation receipt below.

The new [Node replay](e4_prospective_holdout.mjs) applies one unchanged,
header-only fit to every active and off row, then reports raw scalar E4,
expected-frame plus CRC recovery, and profile-template correlations
independently. It rejects schedule/input overlap, missing or repeated capture
identities, invalid source-state receipts, profile/firmware/settings mismatch,
missing or altered acquisition bindings, and failed restoration/off
declarations. The source INFO proves that a TX-clock disable was issued;
firmware has no clock readback, so the method does not claim direct clock-off
verification. A generic active-only pattern that matches all three profile
templates equally fails the primary profile-specificity gate.

Local verification:

- Node self-checks: core 17/17, affine 10/10, one-pole 7/7, repeat-shape 9/9,
  retrospective label audit 9/9, and prospective self-checks 22/22.
- Independent Python schedule/template oracle: PASS; 36 rows, 9 active
  template sources, all 18 old captures excluded.
- Synthetic future-manifest replay: 18/18 active frame-and-CRC recoveries and
  0/18 off-frame matches. The primary active mean profile margin is 0.60928
  (`p_active`=0.001389); the active-minus-off profile-margin statistic is
  0.65969 (`p_difference`=0.001389), using the same 720 assignments. Both
  conjunctive conditions pass in this software fixture. The secondary
  active/off statistic is 0.66465 (8,000 assignments, p=0.000125). A separate
  generic-active pattern passes only the secondary test and fails the primary
  gate (zero profile margin, p=1). These are software fixtures, not
  measurements of a physical receiver.
- Negative tests reject capture relabeling, unsafe TX status and a semantically
  invalid preflight. Windows cannot create the symlink used for the path escape
  test without extra privilege, so that test skips there; Linux CI exercises it.
- Provisioning-specific suite after independent audit fixes: 8/8 tests pass,
  including wrong-target-image rejection before recovery writes and failure
  receipt redaction. The focused controller/TX suite passes 63/63 tests.
- Full local repository suite after those fixes and the replay adapter/receipt:
  617 tests pass with one
  Windows symlink-privilege test skipped. `compileall`, the 74 Node numerical
  checks, the independent Python plan/template oracle, the CLI preparation
  dry-run, and `git diff --check` pass.
- Windows/Linux hosted CI for this new branch head: PENDING.

**Initial protocol-freeze checkpoint — physical E4 holdout NOT-RUN at that
time; superseded by the completed run below.** A fresh status-only identity and safe-off
preflight passed at `2026-12-03T05:49:42Z`: Board A on COM21 was ESP8266EX
RAWBURST 0.1.3 at 80 MHz/115200; Board B on COM12 was ESP8266EX TX 0.1.18 at
80 MHz/115200, radio/gate off with shutdown checks and TX-clock disable issued
(no clock readback); Board C on COM24 was ESP8266EX RAWBURST 0.1.5 at
160 MHz/460800. Each has 4 MiB flash and a passing radio-off receipt. COM28
was unmatched and unopened; COM16/COM27 were not opened. Sanitized receipts
are in
[`evidence/physical/receiver-inference-002/preflight-20261203T054941Z`](../../evidence/physical/receiver-inference-002/preflight-20261203T054941Z);
the redaction ledger documents removal of stable USB location fingerprints.
No firmware image was changed and no capture or custom TX occurred.

The E4 provisioning/restoration adapter now produces the exact plan-bound
preflight/install/postrun proof, verifies original and target app-image
readbacks, installs targets only on A/B, and leaves C unflashed. An independent
audit found two safeguards to add before use: runtime-loss recovery must verify
the currently installed target image hash before recovery writes, and exception
text must be sanitized against port or device identifier leakage. Both are
implemented. At this checkpoint, the 8-test provisioning suite and 63-test
focused controller/TX suite passed; the local repository suite had 610 tests
pass with one Windows-only symlink privilege skip. At
`2026-12-03T06:32Z`,
the latest read-only enumeration showed only COM16 and COM27, the excluded
ESP32-S3 endpoints; neither was opened. The earlier COM21/COM12/COM24 map is
historical, so a fresh positive A/B/C identity and radio-off check is required
after the ESP8266 endpoints return.

The confirmed geometry remains **31 cm antenna-centre spacing and 29 cm
board-edge gap**, with the antenna traces aligned, boards facing down, and the
steel rail about 20 cm below. The operator-reported nearby high-current cable
is a fixed unmeasured covariate. Historical templates and synthetic replay
remain software/historical evidence, not a new physical result.

## E4 prospective physical holdout — 2026-12-03

The frozen 36-row experiment completed once, with no retries or replacement
captures. Fresh sequential INFO probes at 07:32 UTC positively identified
Board A (left, COM21) as ESP8266EX rawburst 0.1.3 at 80 MHz/115200 baud, Board
B (middle, COM12) as ESP8266EX TX 0.1.18 at 80 MHz/115200 baud, and Board C
(right, COM24) as ESP8266EX rawburst 0.1.5 at 160 MHz/460800 baud. All reported
radio off before preparation. COM28 remained unmatched and unopened; COM16 and
COM27 remained out of scope and unopened.

The frozen run installed RX 0.1.10 on A and TX 0.1.16 on B after exact original
application readbacks; C was not flashed. The 36 captures comprise 18 active
and 18 matched-off rows over three profiles. Acquisition integrity and
hash-bound per-row source-state checks PASS. The exact expected frame plus CRC
was recovered in 9/18 active captures and 0/18 off captures. The primary
profile-shape gate PASSes narrowly: over 720 assignments, active-specificity
mean 0.0272164, one-sided p=0.0402778; active-minus-off mean 0.147737,
p=0.0472222. The secondary source-state association is mean 0.651626,
p=0.000125 over 8,000 assignments. The independent Python oracle agrees with
the Node replay: maximum fit/scalar error 1.49e-8 and maximum shape error
2.22e-16. These are separate inference gates; no source-state association is
used as proof of message recovery.

### Retrospective randomization-provenance qualification

The frozen plan uses a deterministic, date-like seed (`20261203`), and no
separate random-draw provenance receipt was found in the retained repository
evidence. The 720/8,000 assignment enumerations and recorded gate outcomes
remain reproducible, but the reported p-values are nominal and conditional on
the registered assignment model; they are not independently verified exact
design-based probabilities. Future physical inference requires a documented
host-CSPRNG draw before capture, or must describe the assignment enumeration
as a conditional/model-based fraction. The Board-C draft now requires that
provenance before design-based interpretation.

The physical geometry remained the user-confirmed **31 cm antenna-centre
spacing**, **29 cm PCB edge gap**, with all traces aligned and boards facing
down on the artexed gypsum ceiling. The steel rail was approximately 20 cm
below. The user-reported nearby parallel power cable supplied about 2 A; its
clearance, parallel length and current spectrum were not measured and remain
fixed covariates. This single session cannot isolate board identity from
left-side path effects.

### Post-hoc profile/block decomposition — descriptive only

The separate [decomposition artifact](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json)
is hash-bound to the frozen Node report and replay invocation. It adds no new
p-values and does not change the primary result.

| Profile | Active exact frames | Active own-minus-best-wrong margin, mean / median | Negative active margins |
|---:|---:|---:|---:|
| 0 | 3/6 | +0.312 / +0.852 | 2/6 |
| 1 | 1/6 | -0.321 / -0.326 | 6/6 |
| 2 | 5/6 | +0.090 / +0.114 | 3/6 |

Active exact-frame recoveries by block were 1, 1, 1, 1, 3, and 2; every
matched-off block remained 0/3. The full active-margin mean was +0.02722.
Leave-one-block-out means for omitted blocks 1–6 were +0.12543, +0.01363,
+0.00680, +0.10091, -0.03983, and -0.04363. Omitting block 5 or 6 changes
the sign of this post-hoc mean. The narrow primary shape PASS is therefore
block-sensitive in this one session. This decomposition is
**POST_HOC_DESCRIPTIVE_ONLY**: it cannot revise the frozen PASS, establish a
second session, or support pooling with other captures. Six focused tests
cover the report values, the profile/block grouping, and rejection of invalid
gates and labels.

Restoration PASS: Board A rawburst 0.1.3 and Board B TX 0.1.18 original app
images were restored and exactly read back; Board C stayed on its original
rawburst 0.1.5 image. The post-run receipt verifies all three radios off and
zero TX start commands during restoration. TX-clock disable was issued in
source INFO but has no firmware readback. No independent RF output measurement
was made; sample-rate/frequency scale, power, sensitivity and generic I/Q
interpretation remain uncalibrated or unsupported.

The original finalized manifest remains unchanged and is hash-bound at
`e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5`. Both
pinned readers expected duplicated phase/device-alias fields in each source
state reference although the physical manifest keeps those fields only inside
the hash-bound receipt. The hash-verifying compatibility adapter adds exactly
those two derived fields to a separate replay copy; it does not alter the
original manifest or source-state evidence. The Python oracle used that
adapted manifest, and the invocation receipt binds the original and adapted
manifest, plan/templates, adapter, Node analyzer, Python oracle and both
reports. Its PASS therefore covers the explicitly linked adapted input and
preserved original, not direct Python parsing of the untouched manifest.
The transient `capture-manifest.incomplete.json` contains an embedded startup
INFO transcript with an unnecessary per-chip identifier. The original remains
local and is excluded from Git. A byte-preserving redacted mirror and
[redaction ledger](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.source-redaction.json)
are published beside it; exactly one `chip_id` value is replaced and every
other byte is unchanged. The original SHA-256 remains in the final manifest as
a provenance reference and is linked to the redacted mirror by the ledger.
Replay consumes the finalized manifest's row-level raw, metadata,
capture-sidecar, binding and source-state files without opening the original
accumulator.

Evidence:

- [Original finalized 36-row manifest](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json)
- [Redacted source-accumulator mirror](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.incomplete.redacted.json) and [redaction ledger](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.source-redaction.json)
- [Derived replay manifest](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json)
- [Node replay report](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json)
- [Independent Python report](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-python-oracle.json)
- [Replay invocation receipt](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json)
- [Completed restoration and session receipt](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/restore/completed-session.json)
- [Post-run device state](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/restore/postrun-device-state.json)
- Host source SHA-256 used for the run: `tools/sdr8266.py`
  `5da92a974f0c0b959c2ff460cea8be7c927fdc2f26d1af2206764dfabfd57fd2`,
  `python/sdr8266/txcontrol.py`
  `565f3ecb03224ad4e1fba5f5debfa72c73503ed1e16f71e063f5da497f86ec15`,
  `python/sdr8266/e4_holdout_provision.py`
  `5c7ae4067142ae8d5ccd78dc081373359dba44b348874c52299cd133d29d3e45`,
  and `python/sdr8266/receipt_redaction.py`
  `86e7daedceddac929103f5db1f01beab0f023da21c7ca2cbc03ef676cd8c5101`.

Local qualification after implementation: 617 unittest cases pass, with one
Windows symlink-privilege skip; the 63 focused controller/TX tests, 8
provisioning tests, 7 adapter/receipt tests, 22 prospective Node checks and
independent numerical replay pass. Hosted Windows/Linux CI is the remaining
qualification for this branch head. The highest-value next physical check is a
separately preregistered Board C/right-side replication with Board B as source
and A idle. It tests reproducibility for the combined receiver-and-path
condition, not a pure board effect; first the frozen controller/provisioner
must gain an explicit versioned receiver/idle role path. Do not pool sessions
to rescue a failed C result or tune the threshold after seeing it.

## E4/CF32 aligned-energy association — exploratory post-hoc replay

The separate [method](E4-IQ-ALIGNED-ENERGY-METHOD.md) tests the metadata-pinned
sample relation `E4[n]` ↔ `CF32[4n]`, using exactly 1,024 aligned values per
capture and no lag or timing search. The Node [replay](e4_iq_energy_coupling_replay.mjs)
and independent standard-library Python [oracle](e4_iq_energy_coupling_oracle.py)
verify the frozen final manifest, plan, all 36 row bindings, E4/CF32 metadata,
raw-stream hashes and sample counts. Their outputs match identity, count,
schedule and hash fields exactly and numeric fields within `1e-12`.

| Summary | Value |
|---|---:|
| Active median per-capture correlation | 0.7136010792 |
| Off median per-capture correlation | -0.0894950151 |
| Mean paired Fisher-z difference (active minus off) | 0.9473198530 |
| Balanced assignment rank | 1/8,000 (observed assignment is sole value within tie tolerance at maximum) |

The receipt's nominal one-sided assignment fraction is `0.000125`. Because
this statistic was selected after the Board A outcomes were known, the result
is **EXPLORATORY_POSTHOC**, not confirmatory evidence. It indicates an aligned
association between two estimator outputs in this one commanded-source
session; it does not identify E4 register semantics, calibrated RF power,
coherence, or message recovery. The hash-bound
[receipt](e4-iq-energy-coupling-receipt.json) records all 36 values, 18 paired
differences, input identities, geometry, and implementation hashes. Receipt
SHA-256: `b130527deffef50132773187c043b2335ee9674bc6a1fbb4caaba0ea74012e7c`.

The Board-C/right-side draft now records this fixed calculation as a secondary
outcome before any Board-C captures exist. The Board-A number remains
discovery-only; it does not alter the primary shape gate or justify pooling.

## E4/CF32 fixed-lag specificity — retrospective descriptive diagnostic

The separate [method](E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md) and
[hash-bound receipt](e4-iq-energy-fixed-lag-diagnostic-receipt.json) test a
fixed set of CF32 output offsets, without selecting the best lag. They recheck
all 36 E4/CF32 raw-stream hashes and counts and report all captures, 18 matched
pairs, and profile/block/profile-by-block summaries. The no-wrap pair counts
are 1,024 at offsets 0–3; 1,023 at 4; 1,020 at 16; 1,008 at 64; and 960 at 256.
The checked-in Node receipt SHA-256 is
`0c14476d2a6ab5a80e8ae363f9e388924cb9f617e6568a73c4a24575446b17a8`.

| CF32 output offset δ | Pairs per capture | Active median r | Off median r | Mean paired Fisher-z difference |
|---:|---:|---:|---:|---:|
| 0 | 1,024 | 0.71360 | -0.08950 | 0.94732 |
| 1 | 1,024 | 0.71341 | -0.04127 | 0.87783 |
| 2 | 1,024 | 0.70722 | -0.00762 | 0.83386 |
| 3 | 1,024 | 0.69878 | 0.01137 | 0.80371 |
| 4 | 1,023 | 0.71239 | 0.02331 | 0.79560 |
| 16 | 1,020 | 0.70072 | 0.01270 | 0.78300 |
| 64 | 1,008 | 0.66190 | 0.03789 | 0.70809 |
| 256 | 960 | 0.54851 | -0.03463 | 0.58661 |

The active association persists at neighboring and distant fixed offsets,
rather than forming a unique zero-offset peak. This is compatible with a
shared slow ASK envelope or acquisition-state variation and does not isolate
direct estimator coupling. No p-values or confidence intervals are computed;
these offsets were selected after examining the Board A data. The result is
**RETROSPECTIVE_DESCRIPTIVE_ONLY** and cannot change a gate, establish E4
physical semantics, calibrated RF output, coherence, or message recovery.

The executable [Node diagnostic](e4_iq_energy_fixed_lag_diagnostic.mjs)
passes a synthetic shared-smooth-envelope control (near offsets remain high,
far offset lower) and an independent-innovation control (maximum absolute
correlation 0.0712 across the fixed offsets). These are arithmetic sanity
checks, not an RF model. The fixed offsets are now listed in the
non-gating Board C draft outcome before any future Board C captures; that
prospective use is a separate replication of an exploratory Board A pattern.
The separate [Python oracle](e4_iq_energy_fixed_lag_oracle.py) independently
re-decodes the raw streams, recomputes each fixed-offset correlation and paired
Fisher-z value, and matches 2,800 numeric fields across capture, pair, overall,
profile, block, and profile-by-block outputs. For the manifest, metadata, and
sidecar evidence semantics, it reuses the already frozen base Python oracle;
its statistics are independent, while the whole evidence-validation chain is
not wholly independent.

## E4/CF32 innovation-specificity — retrospective descriptive audit

This follow-up tests whether the aligned level association has a sharper
first-difference component at the exact E4-to-CF32 pairing. It rechecks all 36
captures and 18 scheduled pairs from the same Board-A holdout; it adds no new
physical data. Set `e[n] = log1p(E4[n])` and
`p[n] = log1p(I[4n]^2 + Q[4n]^2)`, then correlate their first differences at
fixed positive E4 lags `{0,1,4,16,64}` (CF32 offsets `{0,4,16,64,256}`). The
per-capture score is `S = atanh(r(0)) - median(atanh(r(1)), atanh(r(4)),
atanh(r(16)), atanh(r(64)))`. The pair statistic is active `S` minus off `S`.
No lag is selected and no p-values or confidence intervals are computed.

| Descriptive quantity | Active | Matched off |
|---|---:|---:|
| Zero-lag first-difference r, mean / median | -0.024 / 0.005 | -0.203 / -0.156 |
| Specificity score S, mean / median | -0.033 / 0.004 | -0.245 / -0.188 |

The mean paired active-minus-off score is `+0.212` (median `+0.153`), with
profile means `+0.427`, `+0.047`, and `+0.162` for profiles 0–2. Active `S`
is itself near zero; the positive pair contrast is mainly due to more negative
off-control scores. This does **not** show positive exact-lag fast co-variation
in active records. The initial level association remains compatible with a
shared slow envelope or receiver acquisition-state variation, but this audit
does not identify either cause. Differencing may remove a real smoothed
response and amplify measurement noise; E4 and CF32 share receiver acquisition
machinery.

The corpus result is **RETROSPECTIVE_EXPLORATORY** and cannot establish E4
register semantics, calibrated RF, generic I/Q interpretation, or message
recovery. The Node [analysis](e4_iq_innovation_specificity.mjs), independent
standard-library [Python replay](e4_iq_innovation_specificity_oracle.py), and
[receipt](e4-iq-innovation-specificity-receipt.json) hash-bind the plan,
schedule, manifest, row bindings, source-state receipts, metadata and all raw
E4/CF32 streams. The receipt SHA-256 is
`7989f56633c799d64c09168c164304825ee3864a577bf5b07f468ed81ce67e93`; Node
source SHA-256 is
`7d5a7bfc9247336f02cfa29b54c750771a989d92ada6a23dc06f10d260802585`, and the
Python oracle SHA-256 is
`5128a1fb9b3efc8706417a21285a15d0763e0bdd60854ef4e47b9f8c07cc4783`.

Deterministic controls cover a shared slow envelope with independent
innovations, aligned fast innovations, a four-sample delayed innovation, and
independent streams. The delayed control yields `r(4)=0.997913` and
`r(0)=0.027700`, protecting the registered positive-lag convention. Node and
Python outputs match; synthetic controls validate arithmetic only and do not
model the ESP8266 RF path.

## E4 randomized-matrix one-symbol-history model — 2026-12-03

The frozen [method](E4-SYMBOL-HISTORY-METHOD.md) compares a static current-bit
model (`M0`) with one-symbol predecessor and successor models. All three use
only known-header aperture means at `k=1..14`; the fixed held-out supports are
`k=16..39` for the predecessor and `k=16..38` for the successor, each against
an M0 baseline on the same support. The metric is relative SSE reduction
`G = 1 - SSE(M1)/SSE(M0)`. There are no p-values, confidence intervals or
decision gates. This is post-hoc model comparison on the existing 18-record
randomized-matrix cohort.

| Model | Active mean / median G | Matched-off mean / median G | Paired active-minus-off mean / median | Active G > off |
|---|---:|---:|---:|---:|
| Predecessor | `+0.00930 / +0.00181` | `-0.08201 / -0.03947` | `+0.09131 / +0.03963` | `5/9` |
| Successor | `-0.01798 / -0.00761` | `-0.16322 / -0.03961` | `+0.14525 / +0.03200` | `5/9` |

The predecessor active median improvement is only about `0.18%`; the successor
active median is negative. Both positive paired mean contrasts mostly reflect
more-negative source-off generalization. Only five of nine active rows exceed
their matched-off row for either model. The predecessor paired contrast is
block-sensitive: means are `+0.174`, `+0.230`, and `-0.129` in blocks 1–3,
and active G exceeds off in 0/3 rows in block 3. Profile-specific summaries
also change sign. The result is **INCONCLUSIVE** for a repeatable sample-domain
history effect. It does not isolate estimator memory from residual timing,
aperture phase, receiver state, or other observation mechanisms. Source-off
rows retain best-header-selection bias and serve only as a descriptive
placebo.

The [Node report](e4-symbol-history-result.json) covers all 18 records and nine
matched pairs; its SHA-256 is
`44cbc4c2d11f2ed5b434d37269251d84bde7dc3eea3287b5a2883859fb5e2604`. The
independent [Python oracle](../../tests/e4_symbol_history_oracle.py) uses
NumPy's `lstsq` SVD-backed solver, versus Node's normal-equation solver. It
reproduced 923 numeric fields; maximum relative difference was `1.50e-10`
(tolerance `2e-8` relative and `1e-6` absolute). The five focused unit tests
and six static/predecessor/successor synthetic checks pass. The [freeze
manifest](e4-symbol-history-freeze.json) SHA-256 is
`d42f777aa4ca8501380aa68ead9bc64e6d7c9157c21703c9c101c37b2b9a303f`; it was
committed before corpus replay in
[`60c6be2`](https://github.com/techrote/SDR8266/commit/60c6be23fa5dcb5536f8c5b2a9b34f602447c962).

Input identity: all 18 raw files and 18 capture sidecars passed SHA-256 and
length checks against the tracked lab manifests. A direct Git-tree check also
matched those exact content hashes in the declared synthesis revision
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`; the model replay used byte-identical
copies from lab commit `c4239af`. The archive and DSP-input manifests are
tracked in the lab repository, while the raw data and sidecars are tracked at
the synthesis revision. Thus acquisition/content integrity and source-byte
association **PASS** for this archive. The archive's active/off labels and
capture receipts remain historical metadata; this analysis does not
independently demonstrate RF causality or source output power.

This is sample-domain descriptive evidence only. E4 cadence is not an
independent calibrated RF sample clock; absolute sample rate, frequency scale,
RF amplitude, coherent I/Q meaning and transfer function remain
**NOT CALIBRATED**. No hardware, ports, seed, flash, capture or RF transmission
were used. Geometry remains 31 cm antenna-centre spacing and 29 cm PCB edge gap.

## E4 Board A holdout one-symbol-history replay — 2026-12-03

The unchanged static/predecessor/successor scalar model was applied once to the
already-known 36-row Board A physical holdout. This is
**RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY**, not an independent
confirmation. Each record reuses the exact existing header-only uniform-index
fit, recomputes the 40 central-60%-aperture means from its hash-verified raw E4
file, trains only at `k=1..14`, and scores the fixed predecessor/successor
tails once at `k=16..39` / `k=16..38`. The method adds no p-values, confidence
intervals, significance test or decision gate.

| Model | Active mean / median G; positive | Matched-off mean / median G; positive | Paired active-minus-off mean / median | Active G > off |
|---|---:|---:|---:|---:|
| Predecessor | `+0.00607 / +0.00057; 12/18` | `-0.13488 / -0.05286; 2/18` | `+0.14094 / +0.09161` | `16/18` |
| Successor | `-0.02115 / +0.00687; 9/18` | `-0.13741 / -0.07486; 2/18` | `+0.11625 / +0.07690` | `14/18` |

Active predecessor gain is small; active successor mean gain is negative.
Paired contrasts mostly reflect worse source-off tail prediction. An off row
uses its matched active row's frozen profile frame only as a placebo label;
its `expected_frame_hex` remains null. Best-header selection makes this an
inadequate calibrated null, and profile/block results vary. The outcome is
**INCONCLUSIVE** for active-specific history. It does not identify estimator
memory, RF response, residual timing, aperture phase or receiver state, and it
does not change the baseline 9/18 active and 0/18 off exact-frame/CRC counts.

Acquisition-integrity and source-state gates **PASS** after recomputing the
archived uniform-index replay from the exact invocation-pinned adapted manifest.
The original final manifest, adapter, adapter source, adapted manifest and
every imported replay source are hash-pinned. The independent NumPy oracle
matches 2,218 numeric fields; maximum relative difference is `6.58e-10`
(tolerance `2e-8` relative / `1e-6` absolute). The four focused tests pass,
including exact adapter regeneration, source-off labeling and independent
Node/NumPy replay.

Final artifacts: [method](E4-HOLDOUT-SYMBOL-HISTORY-METHOD.md),
[freeze](e4-holdout-symbol-history-freeze.json),
[Node result](e4-holdout-symbol-history-result.json),
[independent NumPy oracle](e4_holdout_symbol_history_oracle.py), and
[tests](../../tests/test_e4_holdout_symbol_history.py). The canonical-LF
result SHA-256 is
`db01833795fb828c1538e93b131fd128a54effc70407cc175052e493c3c91d48`.
The final row-level values match the preserved preliminary report exactly; its
integrated test had a test-only pair-ID lookup error (`KeyError: b01-p0-on`),
which is now corrected. No model/data choice changed. Two earlier validation
stops are also preserved in the freeze: the older operations field begins with
`NONE; no hardware, serial ports, capture, seed, or transmission used`, and the
baseline replay requires the adapted manifest (the original manifest alone
produced `source-state receipt is repeated or recorded at the wrong phase for
e4h-b01-p2-on`). Both were corrected before successful model replay.

The first exact-head hosted run then exposed two portability guards before the
new model rows ran: the Windows workbench check rejected an otherwise identical
embedded core solely because one checkout used CRLF, and the Ubuntu replay
reported `frozen input identities changed` for `core.mjs` and
`research_estimator_dsp.mjs`, whose hashes had been taken from CRLF working
copies. The workbench checker source has been restored unchanged, and Git is
instructed to preserve both that receipt-checked checker and its embedded
workbench as raw LF bytes. The imported holdout source closure is also pinned
to canonical LF and the final freeze records the LF hashes. The replay and
independent oracle were rerun; `summary`, `pairs`,
profile/block decompositions and all 36 row results are identical to the
preserved preliminary report. No model, evidence, or scientific decision
changed during this portability correction.

A clean Windows checkout also exposed two hash-bound inputs whose checkout
rules had been omitted: `e4-prospective-templates.json` and
`e4-symbol-history-result.json` were read as CRLF, while the freeze records the
canonical LF bytes. Both now have explicit LF attributes; the Node replay,
independent NumPy oracle and focused tests were rerun against that byte set.
A separate clean Windows worktree created with `core.autocrlf=true` now passes
all frozen identity checks and the embedded-workbench check; its replay
reproduces result SHA-256
`db01833795fb828c1538e93b131fd128a54effc70407cc175052e493c3c91d48`, and the
independent oracle again matches 2,218 numeric fields.

This batch used no hardware or serial ports. Fixture geometry remains the
user-confirmed 31 cm antenna-centre spacing and 29 cm PCB edge gap. The next
software-only implementation batch is to qualify the Board C/right
transaction/restoration/receipt path with synthetic devices and independent
replay; the pinned TX 0.1.16 versus current 0.1.18 identity must be resolved
before any future physical plan is executable.

## E4 synthetic observation-identifiability stress assay — 2026-12-03

The frozen [method](E4-OBSERVATION-IDENTIFIABILITY-METHOD.md) tests the current
header-only tail-order score against six synthetic observation families. Every
family shares a known header; the state-only model has a constant tail and a
large source-state level offset, while the other cases add smooth drift,
scheduled payload bits, a one-pole response, both, or a mark-count-preserving
permutation. The generators use fixed profiles, three noise levels, a fixed
synthetic LCG, start jitter of ±1 sample, and an uncorrected symbol-period
offset of ±2%. The analysis retains the registered 60% aperture, static header
fit on symbols 1–14, and 24 tail rotations.

The null threshold is the nearest-rank 95th percentile of the two
payload-independent models across 144 calibration records for each feature
domain/noise setting. It is applied unchanged to 288 held-out records in each
model/domain/noise condition. Six blocks are reported separately; no p-values
or physical error rates are calculated.

| Synthetic model | E4 0.10 | E4 0.25 | E4 0.50 | CF32 log-power 0.10 | CF32 log-power 0.25 | CF32 log-power 0.50 |
|---|---:|---:|---:|---:|---:|---:|
| State-only, constant tail | 4.5% | 5.2% | 5.6% | 7.3% | 7.6% | 8.7% |
| State plus smooth drift | 5.9% | 5.2% | 6.6% | 6.2% | 8.0% | 8.3% |
| Direct ASK | 36.1% | 36.1% | 39.6% | 38.9% | 39.6% | 44.1% |
| Filtered ASK | 62.2% | 61.8% | 60.4% | 61.5% | 61.8% | 61.5% |
| Filtered ASK plus drift | 49.7% | 50.0% | 49.3% | 49.7% | 50.0% | 49.3% |
| Wrong-order permutation | 4.9% | 4.5% | 5.6% | 6.2% | 7.6% | 9.4% |

Entries are held-out fractions whose exact-order score exceeds that feature
domain's synthetic null threshold at the indicated noise ratio. They are not
confidence levels or physical performance. At the medium setting, the E4
threshold is `-0.0063961846` and the CF32-log-power threshold is
`-0.0132423749`; both come from 144 calibration null scores. The state-only
median source-level RMS ratios are 3.257 (E4) and 2.224 (CF32 log-power),
while median exact-order scores are `-0.0335` and `-0.0527`. This synthetic
counterexample shows that a strong scalar level contrast can coexist with no
tail payload dependence. The low direct-ASK detection fractions also show
that this fixed order score is sensitive to the registered residual timing
mismatch; the filtered model's higher fraction does not identify a physical
filter.

**Interpretation:** the assay distinguishes the registered constant-tail
null from bit-following models only incompletely under the chosen synthetic
timing/noise envelope. Smooth drift and wrong-order controls mostly remain
below threshold, but that does not rule out other state processes. The result
cannot identify the physical cause of E4 contrast, analog response, receiver
state, or register semantics. The real E4 corpus was not read by this assay.

The generator for this first assay produces one value per scalar analysis
index. It does not simulate the pinned source's 16 raw reads per IQ_EST output
or the 1:4 E4/CF32 storage cadence. The follow-up assay below implements that
source-bound aggregation/cadence; neither analysis identifies the physical
meaning of `0x600005E4`.

Two cross-language parity checks caught median implementation defects before
the final result: 23 nonzero rotations require selecting their single middle
SSE value, not averaging adjacent values. The Node implementation and Python
oracle were corrected and the source freeze refreshed; the method, model
families, thresholds, noise and jitter were unchanged. The final
[freeze](e4-observation-identifiability-freeze.json) SHA-256 is
`e3b2c7fa849358a80c79d2666c59a820d5262b5089d755bf833f51a6db59db72`; the
[result](e4-observation-identifiability-result.json) SHA-256 is
`8d9f66351f3c1b2a9f4ed20eeb4f02a484cd0f0512a0f8f53f986c4c607a247e`. The
independent Python replay matches 1,488 numeric fields. The new assay and
existing order-specificity regression pass **6 focused tests**. No hardware,
ports, physical recordings, CSPRNG draw, firmware, capture, or RF was used.

The user-confirmed setup carried in historical metadata remains **31 cm
antenna-centre to antenna-centre and 29 cm PCB edge gap**. This offline branch
does not own physical acquisition or active firmware.

## E4 D=16 register averaging and stride-four observation replay — 2026-12-03

The new frozen [method](E4-REGISTER-DECIMATION-METHOD.md) emulates the pinned
receiver source's exact digital mapping while retaining the prior 1,024-point
stored E4 analysis axis. The source is pinned at commit
`32cffdfc6fc8f6b584fb8d4da0b845b380837404` and its file hash is part of the
freeze. For retained E4 index `n`, the input is `raw[64*n:64*n+16]`: 16
register reads are averaged with unsigned integer division, and the capture
loop stores only phase-zero IQ_EST output indices 0, 4, 8, … . The 48 raw
register reads between selected averaging groups are omitted from E4 but
advance the filtered synthetic state. Thus the 1,024 retained samples map to
65,536 synthetic raw ticks; the count ratio is not a calibrated time or sample
clock.

Six families and three fixed frame profiles use the prior sample-domain
schedule, header-only training at symbols 1–14, fixed 60% aperture, and exact
tail rotations. The D=16 output is scored at the original stored-sample
coordinates. CF32-like values average synthetic signed I/Q codes first,
truncate/saturate like the pinned digital path, then convert to float32 and
apply `log1p(re²+im²)`. To match the prior assay's output noise at 0.25 of
mark-space gain, the generated raw-read residual has standard deviation four
times that level, whose mean over 16 reads returns the same retained standard
deviation. This is an analytic Gaussian model, not measured noise.

| Synthetic model | E4 above null | CF32 log-power above null | Prior E4 | Prior CF32 log-power |
|---|---:|---:|---:|---:|
| State-only, constant tail | 4.5% | 6.9% | 5.2% | 7.6% |
| State plus smooth drift | 5.2% | 8.0% | 5.2% | 8.0% |
| Direct ASK | 36.1% | 40.3% | 36.1% | 39.6% |
| Filtered ASK | 63.5% | 63.5% | 61.8% | 61.8% |
| Filtered ASK plus drift | 50.0% | 50.3% | 50.0% | 50.0% |
| Wrong-order permutation | 4.5% | 7.6% | 4.5% | 7.6% |

The null thresholds are `-0.005370` for E4 and `-0.012403` for CF32 log-power,
each from 144 calibration scores. At the medium noise setting, state-only
median exact-order scores are `-0.0329` and `-0.0519`, with active/off RMS
ratios `3.257` and `2.223`, respectively. The state-only and wrong-order
fractions remain close to their thresholds while bit-following synthetic
families cross more often. The cadence-aware output therefore preserves the
earlier qualitative identifiability limit: scalar level contrast alone does
not require payload following. Small differences from the prior score table
are generated-model changes, not a physical performance shift.

The compact Node report retains 288 calibration scores and 12 domain/model
summaries; all 3,456 holdout rows are in the report's SHA-256-bound JSONL
sidecar. The independent standard-library Python oracle
recomputes and matches 39,377 numeric fields. Two focused tests pass, covering
constant-input preservation, phase-zero counts, selected/omitted impulse
controls, direct ASK and null/wrong-order controls, deterministic replay, full
holdout parity, and source identities. This assay used no hardware, serial
port, physical recording, CSPRNG seed draw, flash, capture, or RF. It does not
calibrate noise, timing, aperture, or register semantics; E4 and CF32 remain
outputs of the same physical IQ_EST loop.

Final artifacts: [freeze](e4-register-decimation-freeze.json), [Node
generator](e4_register_decimation.mjs), [Python oracle](e4_register_decimation_oracle.py),
[result](e4-register-decimation-result.json), [holdout rows](e4-register-decimation-result.holdout.jsonl), and
[tests](../../tests/test_e4_register_decimation.py). Freeze SHA-256 is
`7dbf3e19dd11a07ca1caf589021b6a52d0741be6aee7e7d7083f20ddd8b1df95`; result
SHA-256 is
`92db20409679170eb51409fa7a013db33082cef12052ed0d0eada81a45d06da6`; the
holdout JSONL SHA-256 is
`588fd4fbc4b8e2347ee65eaae2bc4eafbec66835b828198949be53ef7284d603`. That
planned grid is completed in the following dated result; no aperture is
selected using holdout scores.

## E4 residual timing, aperture and raw-window phase grid — 2026-12-04

The frozen [method](E4-TIMING-APERTURE-PHASE-METHOD.md) fixes source acquisition
at D=16, stride four and retained phase zero. It offsets the generated signal
start by 0, 16, 32 or 48 raw ticks within each 64-tick E4 stride, while keeping
the selected read window fixed. The existing generated start jitter of ±1
retained sample and period mismatch of ±2% remain, balanced across every phase
and jitter combination. The fixed analysis start/period are 128/16 retained
samples; there is no timing fit. Central 40%, 60% and 80% apertures are all
reported; 60% at phase 0 is the prespecified primary cell.

Each of the 24 domain × aperture × phase cells has a separate nearest-rank
95th-percentile threshold from 216 calibration scores (108 per null model).
The holdout contains 31,104 rows, 144 summaries and 216 scores per summary,
split into six fixed blocks of 36. Every start-jitter × period-jitter cell is
represented four times per phase in calibration and eight times per phase in
holdout. Node and independent Python replay agree on all **436,833 numeric
fields**.

At the fixed 60% aperture, generated direct-ASK threshold exceedance increases
across the four signal phases from 34.7% to 45.4% in E4 and 35.6% to 44.4% in
CF32 log-power. Filtered ASK remains between 63.9% and 66.7% in those cells.
The state-only control's holdout exceedance reaches 11.6% in one E4 cell and
10.6% in one CF32 cell; the maximum across all state-only cells is 11.6%.
Because phase is assigned to balanced seed strata rather than paired within
each seed, these are descriptive generated-case rates. The null variation
also means the threshold is not a calibrated physical false-positive rate.
This result supports only a synthetic observation-model sensitivity to the
chosen phase/aperture assumptions. It establishes no RF phase response,
physical error rate, sensitivity, register meaning, or calibrated time.

The report and hash-bound sidecar retain all calibration and holdout rows.
No board, serial port, firmware, capture, physical recording, seed draw or RF
was used. The receiver geometry remains **31 cm antenna-centre-to-centre and
29 cm PCB edge gap**.

Local validation for this increment: all four focused unittest regressions
pass in 800.262 seconds, including the Node replay and independent Python
oracle for both frozen data sets; both standalone Node self-tests pass; Python
compilation and full-base `git diff --check` pass. The holdout provisioner also
passes its 11-test focused suite after its whitespace-only EOF cleanup.
Exact-head hosted qualification and offline-laboratory workflows are pending.

### Cross-platform frozen-source correction — 2026-12-04

The first exact-head checks on `880be7c` passed Windows replay and both
firmware jobs, but the two Ubuntu offline jobs failed before replay with
`hash-bound source identities changed`. The freeze had hashed
`specimens/rx/src/main.cpp` from a Windows CRLF worktree, while the Linux
checkout supplied LF bytes. The source path is now explicitly pinned to LF in
`.gitattributes`; the canonical file SHA-256 is
`b72e5b663e9f7cae8bf6fbb7c5e3cd89d7d7d52e0057695378a31b919cc79215`.
Regenerated base/grid freezes and results pass their independent Python
oracles locally, with 39,377 and 436,833 numeric fields verified. The
11-test holdout-provisioning suite passes after the EOF cleanup. Both
holdout JSONL hashes are unchanged, and no model, threshold, or analysis
method changed. The full local unittest discovery was started but interrupted
during its long integration tests; a complete local-suite PASS is not claimed.
All corrected-head hosted checks remain pending.

Artifacts: [method](E4-TIMING-APERTURE-PHASE-METHOD.md),
[freeze](e4-timing-aperture-phase-freeze.json), [result](e4-timing-aperture-phase-result.json),
[holdout rows](e4-timing-aperture-phase-result.holdout.jsonl),
[generator](e4_register_decimation.mjs),
[independent oracle](e4_register_decimation_oracle.py), and
[tests](../../tests/test_e4_register_decimation.py). The previous base replay
is also re-frozen for the updated generator/oracle/test identities: freeze
SHA-256 `d1b210faf9a124b4aeb5158608a76c5e7b4f2455496f89888c21ffccaac9cc40`,
result SHA-256 `1ae1e4d9210d1a1bf21cee97772a1445d8b7a6befca5918438bd2188f44f3123`,
and holdout JSONL SHA-256
`588fd4fbc4b8e2347ee65eaae2bc4eafbec66835b828198949be53ef7284d603`.
The aperture-phase freeze SHA-256 is
`e2b741dbe233fee25d5825e7ad43e7013f96df2bc3bd61373232a2406d48b349`, result
SHA-256 `1a670d5a8c1831d3b8beed175cfb9496d7fcf39814b66df6202c73c1c166e2f4`,
and holdout JSONL SHA-256
`83dee356900356b1f385c090af6844e1886474d62e1fe824d77456445693f01b`.

The planned paired-phase follow-up is now complete in [Draft/HOLD PR #27](https://github.com/techrote/SDR8266/pull/27), exact head `da51a00dc3ff68b5121f7d1fa669edcd70a33927`. It uses shared synthetic seeds/noise across phases, retaining the 60% primary aperture and 40%/80% diagnostics. The independent replay matches 369,294 numeric fields and all 46,656 holdout rows. At 60%, phase 0→48 threshold exceedance rises 7.10 percentage points for E4 and 9.26 for CF32-like log-power, while raw-score means slightly decrease; this is a threshold/score interaction, not a physical RF phase response. Off scores are exactly invariant. Exact-head push qualification [47276180343](https://github.com/techrote/SDR8266/actions/runs/47276180343), PR qualification [47276187638](https://github.com/techrote/SDR8266/actions/runs/47276187638), and offline-lab replay [47276187635](https://github.com/techrote/SDR8266/actions/runs/47276187635) pass. PR #27 remains open Draft/HOLD and is not merged.

## Historical pre-capture implementation checkpoint - superseded by physical outcome

This is a historical pre-capture snapshot. Its run/pending statements below describe the state at that checkpoint and are superseded by the physical result and 11:44Z integration update later in this file.

The bounded physical candidate tests whether the E4 profile-shape result
repeats with Board C/right as receiver, Board B/middle as source, and Board
A/left idle. It changes board and station together and cannot isolate either
effect. The primary method, 60% aperture, fixed 40%/80% diagnostics, timing
candidate set, 720-assignment test, 36-row schedule, thresholds, frame, stop
limit, and exact session/restoration images are unchanged.

Commit `9a95de098c9a6413c1842bb690428f90c988f8ee` is published as Draft/HOLD
[PR #28](https://github.com/techrote/SDR8266/pull/28), targeting PR #21's
`091a2c5` checkpoint. The offline `e4_board_c_v2_session.py` builder snapshots the plan, capture
manifest, templates, seed and device-state receipts, prepare/restore terminals
and journals, and capture evidence files. It invokes finalization and the
independent replay against the same byte snapshot, then publishes an
overwrite-protected ZIP with input/output hashes only after both validations
pass. Independent review of the first 87-test prototype found a no-op CRLF
normalization, incomplete cross-platform coverage for reviewed source files,
and no check that current validator sources still matched the frozen seed
receipt. The implementation now normalizes CRLF to LF for registered text
sources, hashes firmware `.bin` inputs byte-for-byte, rejects any source
inventory drift before and after both validators and before ZIP publication,
and records the exact input snapshot, source manifest, and replay commands in
the archive. Replay requires a separately obtained matching checkout; the ZIP
is not a standalone executable validator bundle.

At the prior draft-plan hash `f7507c1649ff63490208ad624562e67d435f5253307d8218440f7db828183f05`,
the first full Board C v2 regression-family run exposed four stale
expected-plan-hash failures across two independent test oracles. Updating both
pins produced a 225-test pass. Final independent review then found source-link
checks missing from physical receipt replay, unchecked mutable archive
publication claims, and no ZIP extraction/replay test. Those gaps are now
closed: receipt and session replay cross-link the frozen draft/method/generator/
template and analysis hashes to the registered inventory; publishing replays
the evidence and verifies every receipt digest against exact archive-member
bytes; and the test suite extracts a ZIP and runs its documented replay
command. The plan's stale COM checklist was generalized to current endpoint
enumeration and positive identity. Its canonical hash is
`de18d57aea21a74fd33b07aac17b618c2032155552cb7b3f22ad0abb1cb0af01`, pinned
by both independent plan oracles.

The final local Board C v2 regression family passed **231 tests, 2 skipped, in
25.126 s**. Python compilation passed for 32 implementation/test files; plan
JSON parsing and `git diff --check` passed. The required source inventory now
includes the receiver-inference workflow that invokes this test module on
Windows and Ubuntu. The independent source re-review of the current inventory
and session method found no remaining source-level blocker. Exact-head push/PR
qualification and offline-laboratory workflows are running. No whole-
repository test-suite result is claimed.

The checked-in plan remains `DRAFT_NOT_EXECUTABLE`. No production CSPRNG seed,
executable plan, Board C v2 capture, flash, TX, or RF measurement was produced.
The latest read-only physical identity state is recorded in
[`device-state-refresh-20261204T055501Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T055501Z.json)
and the 06:13 Windows locator snapshot in
[`host-port-inventory-20261204061320Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204061320Z.json).
These are not operation-time preflight receipts; repeat WMI and identity/off-
excluded endpoints; port names are transient locators, and no S3 endpoint is
within scope.

Next action: await exact-head push/PR qualification and Windows/Ubuntu offline
laboratory results. Only after hosted qualification
and reviewed-source freeze may a production CSPRNG seed produce a new
executable plan. Repeat WMI discovery and positive ESP8266 identity/radio-off
checks immediately before any physical operation; the saved 05:55 identity and
06:13 port-locator receipts are historical and are not operation-time
preflight. Preserve Board A/left on rawburst 0.1.3, use the pinned TX 0.1.16
source image and IQ_EST 0.1.10 receiver image only if the frozen executable
plan admits them, then restore Board B to TX 0.1.18 and Board C to rawburst
0.1.5. Do not probe unmatched or excluded endpoints, and do not operate any
S3 endpoint.

## Board C/right E4 replication — acquisition complete, receipt replay blocked — 2026-12-04

The frozen Board C/right receiver, Board B/middle source, Board A/left idle
session completed once. The [capture manifest](../../evidence/physical/receiver-inference-002/board-c-v2-capture-20261204T1015Z/capture-manifest.incomplete.json)
records 36/36 retained rows, all 36 row artifact validations passing, no
capture failure, and receiver disarm `PASS`. The plan's active/off matched
profile schedule and bounded 2412 MHz frame/STOP protocol were used without
retries. This is an acquisition-integrity outcome only.

Preparation was `READY`; the exact original Board B/C images were restored
with terminal `RESTORED`; the fresh postrun snapshot passed for A/B/C and all
three radios were off. Board B's TX-clock readback remains unavailable. The
[machine diagnostic](../../evidence/physical/receiver-inference-002/session-builder/physical-replay-failure.json)
cross-links the plan, capture, prepare/restore journals and state receipts.

The independent physical receipt replay returned **FAIL** with
`radio_off_not_verified`, first at Board A's `restore_classify/verified` event
(restore-journal sequence 2). The same classification event for B and C also
omits `radio_state` and `radio_off_verified`. At the exact capture-time source,
the live image classifier did call INFO and check the runtime/off predicates,
but the restore caller recorded only image/profile/port. The successful later
restore preflight, final readbacks and postrun snapshot do not retroactively
complete those classification-time journal records.

Accordingly, capture integrity is **PASS**, physical receipt replay is
**FAIL**, session archive finalization is **BLOCKED**, and the preregistered
profile-shape inference is **NOT RUN**. No E4/RF interpretation or causal claim
about board identity, station, ceiling, rail, or the nearby current-carrying
cable is made. Preserve the original hash-chained journals and all raw rows
unchanged; do not synthesize missing fields or treat the later off snapshot as
a substitute.

The prospective source correction records the classifier's successful INFO/off
evidence on future restore classification events. Focused modules pass: live
adapter 24, capture 7, finalizer 24 and replay oracle 11. Coverage includes
all-board classification, complete fake restore journals through the pinned
validator, and Board B's ESTOP/recheck path. The full repository suite passed
895 tests with 3 skipped before these new regressions. The exact-head
baseline at `25af3f5` passed push qualification, PR qualification, and the
Windows/Ubuntu offline lab. The subsequent inventory/docs commit requires its
own exact-head checks. Because the correction changes the registered source
inventory, this session remains tied to the exact reviewed pre-fix checkout
and cannot be finalized with the modified source. A future physical question
requires a newly reviewed and qualified freeze; repeating this sweep would not
repair the current evidence gate.

The independent [capture-artifact audit](../../evidence/physical/receiver-inference-002/session-builder/capture-artifact-audit.json)
recomputed all 252 direct manifest references and 36 unique nested `.s26wire`
file hashes; all are valid, and all 36 row artifact validations pass. All
sidecars bind the same CF32 metadata file through `metadata_file` and
`complex_metadata_file`, but only the complex alias and manifest hash match its
final bytes; the generic metadata hash is stale in all 36 rows. No capture
sidecar was edited. The prospective writer now refreshes both aliases after
metadata enrichment; the finalizer and independent replay oracle both reject
stale alias hashes.


## Fresh device and passive PnP checkpoint - 2026-12-04 11:44Z

After exact-head baseline workflows passed at `25af3f5`, the INFO-only receipt
`evidence/physical/receiver-inference-002/device-state-refresh-20261204T114424Z.json`
reidentified A/COM21 as rawburst 0.1.3, B/COM12 as TX fixed 0.1.18, and C/COM24
as rawburst 0.1.5. All reported ESP8266EX / 4 MiB and radio off. Board B TX-clock
readback remains unavailable. The script sent only INFO/INFO? to the selected
three CH340s; no reset command, flash, capture, seed, TX, or RF measurement was
performed.

The new passive PnP CLI ran on Windows and recorded
`evidence/physical/receiver-inference-002/host-port-inventory-20261204T114442Z.json`:
six present Ports-class devices, four CH340 candidates, and two excluded S3-class
ports. The scan opened no serial endpoint and persisted no full PnP instance
identifier; COM28 remains unmatched. The inventory implementation, both new
receipts, and documentation follow-on need exact-head checks before PR closeout.

### Passive PnP inventory v3 privacy refinement — 2026-12-04 12:18Z

An independent review noted that a customized PnP friendly name could contain
unnecessary local text. The v3 parser now uses that field only to extract the
COM locator, then discards it. V3 receipts store the locator, standard PnP
status, VID/PID and broad classification; they distinguish unopened serial
endpoints from radio state, which was not observed, and report that no RF
command was sent. The new Windows snapshot
`evidence/physical/receiver-inference-002/host-port-inventory-20261204T121815Z.json`
has SHA-256 `858fa64f86b21b2df692eb0f1e8f946951e2a2acd6242724b115e796f36d2430`.
It again finds COM12/21/24/28 as CH340 candidates and COM16/27 as excluded
S3-class ports. The v2 receipt remains unchanged. Focused tests pass 9/9,
including a custom-name redaction control. Full local unittest discovery was
interrupted during the timing-aperture oracle and has no completion summary;
hosted exact-head checks are required for the complete qualification result.
