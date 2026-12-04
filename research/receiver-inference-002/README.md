# RECEIVER-INFERENCE-002 — offline observation laboratory

**Draft/HOLD.** The frozen 36-row E4 prospective holdout is complete: integrity and source-state gates PASS, exact expected frame plus CRC appears in 9/18 active captures and 0/18 off controls, and the preregistered profile-shape gate passes in this one session. Board A/B original firmware images were restored and read back, Board C remained unflashed, and all three radios were verified off. This is sample-domain, single-session evidence, not calibrated RF power or sample rate, generic I/Q demodulation, or cross-session replication. The complete evidence and the next replication path are linked below; PR #22 remains Draft/HOLD.

## Run
Node 22+ (no dependencies):
```
node research/receiver-inference-002/replay.mjs dist/receiver-inference/synthetic.json
node research/receiver-inference-002/replay.mjs dist/receiver-inference/archive.json /path/to/synthesis-checkout /path/to/esp8266-checkout
node research/receiver-inference-002/e4_state_response_replay.mjs dist/e4-state-response.json /path/to/synthesis-checkout --verify research/receiver-inference-002/e4-state-response-receipt.json
python tests/e4_state_response_oracle.py /path/to/synthesis-checkout . research/receiver-inference-002/e4-state-response-receipt.json
node research/receiver-inference-002/e4_randomization_replay.mjs dist/e4-profile-label-randomization.json /path/to/synthesis-checkout --verify research/receiver-inference-002/e4-profile-label-randomization-receipt.json
python research/receiver-inference-002/e4_randomization_oracle.py /path/to/synthesis-checkout research/receiver-inference-002/e4-profile-label-randomization-receipt.json
```
The second command requires the synthesis donor at c3bc9bcd3965abac5e473c1eeee44645ece54b03 and the ESP8266 archive donor at ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0 (read-only). SHA-256 and sample count are checked against the manifest for each input, fail closed. Historical labels are used for scoring only, not feature computation. The manifest contains 32 RAW32, 42 E4, 8 physical CF32 and one synthetic CF32 input. Original captures are not copied or modified. Synthesis data also exists at the parent of this branch.

Open [workbench.html](workbench.html) locally in a browser (no server or install). Select a scalar JSON array or JSON object with x,t,idx; alternatively load RAW32, E4U32 or CF32 little-endian files. Select a matched control file; compare raw, FIR, IIR or box-decimated paths. Local file hashing is reported when WebCrypto is available. Export a receipt. The interface is self-contained; generated script must match core.mjs. No native GUI integration in this increment: portable offline browser UI chosen to avoid additional host dependencies.

## Experimental interpretation
- RAW32: two signed ten-bit code coordinates, normalized code norm. Distinguish this from calibrated RF power and from the original centered vector norm. Retain failed upper-bit prefill hypothesis.
- E4: unsigned statistic only. No assumption of I/Q, no inference from fixed message labels. Preserve 9/9 known profile, 6/9 header-only, 8/9 fixed-period historical result and 0/9 evening failures. No new payload recovery.
- CF32: magnitude projection, not a coherent receiver. Synthetic/physical discrepancy and direct low-IF INCONCLUSIVE remain.
- Timestamp reconstruction: local median, global OLS, long-baseline median estimators, residual MAD, nearest/linear interpolation and index-gap count. Synthetic timestamps known; physical cadence is not inferred from stored scalar indices.
- FIR reference vs running box mean, IIR, Q15 FIR (wide integer accumulator), box multirate, FFT vs direct DFT, correlation, robust statistics and descriptive change-point. FFT window is first power-of-two block up to 256, symmetric Hann and mean removal. Report cycles per index. Box downsampling is not a general anti-aliasing guarantee; no calibrated confidence probabilities.
- Synthetic partitions by seed: 24 development, 48 calibration, 96 held out from thresholds; separate 48 timing cases and 192 distribution-shift cases. Prior donor results were known; no claim of independent prospective physical validation. Stress controls disclose failures; do not retune from held-out scores.
- Proposed next evidence: independently timed, labelled owned laboratory observations, predeclared matched controls, multiple independent sessions, raw timestamps and sample indices, unchanged gain/state metadata. Distinguish sensor/statistic stability before claiming information recovery. This offline laboratory makes no physical claim; the current owned ESP8266 continuation carries device identity, acquisition and restoration work.
- S3/BYTEBANG interfaces: read-only scalar sequence plus explicit observation identity, sample index, optional timestamps, units/scale and provenance. Do not infer a shared clock or analog response from transport delivery. Source references: PR #20, #11 and the frozen synthesis source snapshot.
- Limitations: finite retrospective archive; no physical holdout; no calibrated posterior probabilities or fresh payload recovery; reference versus optimized JavaScript, not firmware performance. Native Windows/Linux qualification status is tracked by Actions, not inferred from the donor's previous CI.

## Frozen E4 affine-clock sensitivity

The frozen method in [E4-AFFINE-METHOD.md](E4-AFFINE-METHOD.md) fits one affine within-frame clock from the known 16-bit `55 D3` header, then decodes the 24-bit tail once. It keeps the PR #21 fixed-clock header-only receiver as baseline and applies the same bounded search to each matched source-off capture. The three evening firmware/configuration groups remain separate. The [18-record source-pinned receipt](e4-affine-receipt.json) shows no new exact frame recovery in 9 active records and no CRC-valid off-control accept in 9 matched records. Full limits and interpretation are in [RESULTS.md](RESULTS.md#e4-affine-clock-sensitivity--2026-12-02). No physical operations were performed.

The active branch state and next offline action are tracked in [CONTINUATION.md](CONTINUATION.md).

## Frozen E4 randomized-matrix repeat shape

The held-out, source-pinned [comparison](E4-REPEAT-SHAPE-METHOD.md) finds that same-profile active payload-symbol shapes remain correlated after header-only alignment and header-derived offset/scale normalization: active scores exceed their matched-off controls in 9/9 folds and wrong-profile templates in 8/9. Each profile has only three folds, and two off controls pass the best-header acceptance rule; this is descriptive profile-associated shape evidence, not fresh message recovery, clock calibration or RF characterization. See the per-profile results and limits in [RESULTS.md](RESULTS.md#e4-randomized-matrix-repeat-shape-diagnostic--2026-12-03) and the [18-record verified receipt](e4-repeat-shape-receipt.json). The independent Python oracle and Windows/Linux workflow reproduce the calculation. No physical operation occurred.

## Frozen E4 scalar one-pole response replay

The separate [method](E4-STATE-RESPONSE-METHOD.md) tests one first-order scalar response model on the 18 existing evening captures, using only the known header to select timing and response time before one tail/CRC decode. It produces no new exact-frame recovery (0/9 rescues) and no matched-off CRC-valid accept (0/9). This retrospective gate **FAILS** for lack of active rescues and weakens this one-pole explanation for these records; it does not identify the physical observation mechanism. The [source-pinned receipt](e4-state-response-receipt.json), independent Python oracle, synthetic tests and Windows/Linux workflow preserve the result. No physical operations occurred.

## Retrospective E4 profile-label allocation audit

The separate [frozen method](E4-RANDOMIZATION-METHOD.md) exhaustively reallocates profile labels across the 18 randomized-matrix captures while keeping each active/off pair together. The observed active-minus-off profile-margin statistic is 0.5786094466270262; its ascending rank interval is 211–216 of 216, with six ties at the maximum. This calculation was selected after the shape result was known, so the rank is **RETROSPECTIVE_EXPLORATORY**, not a p-value or prospective confirmation. The [source-pinned receipt](e4-profile-label-randomization-receipt.json), Node replay and independent Python oracle reproduce it. It concerns a different capture group from the evening one-pole 0/9 FAIL result and changes none of the earlier recovery outcomes. No physical operations occurred.

## Frozen E4 prospective holdout protocol and replay

The new [method](E4-PROSPECTIVE-HOLDOUT-METHOD.md), [36-capture schedule](e4-prospective-holdout-plan.json), and [old-session reference templates](e4-prospective-templates.json) prepare a genuinely new session. Six blocks balance all three profiles and active/off order. The templates use only the nine earlier randomized-matrix active records; the exclusion ledger covers all 18 old captures. The schedule pins the template artifact hash and the fixed seed.

The replay verifies all planned rows, `.e4u32.json` metadata, hash-bound acquisition order, per-row source-state, receiver/source configuration, distinct capture identities, and semantic preflight/install/post-run restoration receipts before scoring. It reports exact-frame plus CRC, raw scalar E4, profile-shape specificity, and source-state association separately. The primary test enumerates 720 assignments of the six distinct profile orders to blocks and reports exact one-sided p-values for both the active-only margin and the active-minus-off margin. PASS requires both means to be positive and both p-values <= 0.05. This conjunctive gate was amended before any holdout capture after an off-only inversion counterexample exposed a false pass from testing only the difference statistic. The secondary active/off source-state test enumerates 8,000 within-pair order assignments. An independent Python oracle rebuilds the schedule and old templates, validates the new acquisition bindings, and reproduces all exact tests.


## Frozen E4 one-symbol-history model

The [method](E4-SYMBOL-HISTORY-METHOD.md) compares a static current-bit model
with fixed one-symbol predecessor and successor models on the 18-record
randomized matrix. The active median predecessor gain is only 0.18%; active
successor median gain is negative. Positive active/off paired means are mostly
due to more-negative source-off prediction, and only 5/9 pairs favor active
for either model. This is **INCONCLUSIVE** for repeatable sample-domain
history; it does not identify RF or estimator memory. See the full per-record
[receipt](e4-symbol-history-result.json), [independent NumPy oracle](../../tests/e4_symbol_history_oracle.py),
and [results](RESULTS.md#e4-randomized-matrix-one-symbol-history-model--2026-12-03).
All 18 raw files and 18 sidecars pass source hashes, including a Git-tree
check against the manifest-declared `c3bc…` source revision. The E4 sample-rate
scale remains uncalibrated; no hardware was operated.

For a local replay from the repository root, install the pinned Python
dependencies first, then run Node and the independent Python oracle:

```text
python -m pip install -r requirements.txt
node research/receiver-inference-002/e4_symbol_history_model.mjs run . dist/receiver-inference/e4-symbol-history.json
python tests/e4_symbol_history_oracle.py . . dist/receiver-inference/e4-symbol-history.json
```

The Node output path is exclusive-create. The normal replay workflow already
creates `dist/receiver-inference`; use a fresh output name for another run.

## Synthetic observation-identifiability stress assay

The frozen [method](E4-OBSERVATION-IDENTIFIABILITY-METHOD.md) asks what the
existing header-only tail-order score can distinguish under explicit synthetic
conditions. The six model families include a source-state-only level change
with a real header but constant tail, smooth state drift, direct and filtered
ASK, a mixed response, and a mark-count-preserving wrong-order tail. The
[machine result](e4-observation-identifiability-result.json) reports separate
E4-like scalar and synthetic CF32 log-power features at three noise levels.

At medium noise, state-only cases keep a median E4 RMS ratio of 3.257 while
their median exact-order score is -0.0335. The calibrated synthetic threshold
is exceeded in 5.2% of state-only E4 cases versus 36.1% for direct ASK,
61.8% for filtered ASK, and 50.0% for the mixed family. The synthetic CF32
log-power fractions are 7.6%, 39.6%, 61.8%, and 50.0%, respectively. The
deliberate ±2% uncorrected period mismatch limits the score even for the
bit-following models. These results measure the registered synthetic models
only; they do not estimate physical reception error, sensitivity, or E4
semantics.

The initial index-level assay did not simulate the complete digital E4
aggregation path. The source-bound follow-up below now models the pinned D=16
integer average and phase-zero stride-four storage. Both remain synthetic;
source review establishes the operations, not the physical quantity
represented by `0x600005E4`.

The final Node run and independent Python oracle match 1,488 numeric fields.
The focused assay and previous order-specificity regression pass six tests.
No hardware, serial ports, physical recordings, firmware, seed draw, or RF were
used. Reproduce with:

```powershell
node research/receiver-inference-002/e4_observation_identifiability.mjs self-test
node research/receiver-inference-002/e4_observation_identifiability.mjs run dist/e4-observation-identifiability.json
python research/receiver-inference-002/e4_observation_identifiability_oracle.py --node-report dist/e4-observation-identifiability.json
python -m unittest tests.test_e4_observation_identifiability tests.test_e4_order_specificity -v
```

## Source-bound E4 cadence emulation

The follow-up [method](E4-REGISTER-DECIMATION-METHOD.md) applies the pinned
D=16 integer mean and stride-four storage phase to the same synthetic model
families. For retained E4 index `n`, the selected group is the mean of raw
register reads `[64n, 64n+16)`; the 48 intervening reads advance filtered
synthetic state but are omitted from E4. The 1,024 retained outputs represent
65,536 model ticks, not calibrated time. CF32-like output averages synthetic
I/Q codes before `log1p(re²+im²)`.

The [frozen replay](e4-register-decimation-freeze.json) retains 3,456
per-record held-out scores in the hash-bound
[JSONL table](e4-register-decimation-result.holdout.jsonl), 288 calibration
scores and 12 summary rows. At
retained noise 0.25, the new E4 / CF32-log-power threshold-exceedance fractions
are 4.5% / 6.9% for state-only, 36.1% / 40.3% for direct ASK, 63.5% / 63.5%
for filtered ASK, and 50.0% / 50.3% for mixed ASK plus drift. The matched-noise
prior assay gives a similar qualitative pattern. These are synthetic
generated-case fractions only. The independent Python replay matches 39,377
numeric fields, and the two focused tests pass. No device, serial, physical
recording, seed draw, flash, or RF was used.

```powershell
node research/receiver-inference-002/e4_register_decimation.mjs self-test
node research/receiver-inference-002/e4_register_decimation.mjs run dist/e4-register-decimation.json
python research/receiver-inference-002/e4_register_decimation_oracle.py --node-report dist/e4-register-decimation.json
python -m unittest tests.test_e4_register_decimation -v
```

## Residual timing, aperture and raw-window phase grid

The frozen [grid method](E4-TIMING-APERTURE-PHASE-METHOD.md) keeps the D=16,
stride-four, phase-zero acquisition windows fixed. It balances generated
symbol starts across four positions `[0,16,32,48]` raw ticks within a 64-tick
stride, retains the existing ±1-retained-sample start and ±2% period jitter,
and scores fixed 40%, 60% and 80% apertures. Each of the 24 domain/aperture/
phase cells has its own threshold from 216 calibration scores; 31,104 distinct
held-out rows are retained. The 60%/zero-offset cell is the declared primary.

At 60%, generated direct-ASK threshold exceedance rises from 34.7%/35.6%
(E4/CF32-log-power) at raw phase 0 to 45.4%/44.4% at phase 48. Filtered ASK
stays between 63.9% and 66.7% in the same cells. State-only controls range up
to 11.6% across all held-out grid cells, so these rates do not establish a
calibrated false-positive rate, physical sensitivity, or phase response. The
phase groups are balanced across start/period jitter but not paired by seed;
comparisons are descriptive synthetic results only.

The independent standard-library Python implementation matched **436,833
numeric fields**. Reproduce the self-check, grid, oracle and focused suite with:

```powershell
node research/receiver-inference-002/e4_register_decimation.mjs timing-aperture-self-test
node research/receiver-inference-002/e4_register_decimation.mjs timing-aperture-run dist/e4-timing-aperture-phase.json
python research/receiver-inference-002/e4_register_decimation_oracle.py --timing-aperture-grid --node-report dist/e4-timing-aperture-phase.json
python -m unittest tests.test_e4_register_decimation -v
```
