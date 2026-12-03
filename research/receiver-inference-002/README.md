# RECEIVER-INFERENCE-002 — offline observation laboratory

**Draft/HOLD.** No hardware, radio, serial interface, firmware changes, third-party collection or merge. This increment is a descriptive computational laboratory, not a new decoder or calibrated SDR.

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
- Proposed next evidence: independently timed, labelled owned laboratory observations, predeclared matched controls, multiple independent sessions, raw timestamps and sample indices, unchanged gain/state metadata. Distinguish sensor/statistic stability before claiming information recovery. The preceding donor's planned physical campaign remains NOT-RUN by this mission. Luna retains physical ownership.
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
