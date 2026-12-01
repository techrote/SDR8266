# SDR Renaissance: estimator-domain DSP and receiver acquisition

**Disposition:** Research / Draft-HOLD. **Claim class:** DERIVED from retained owned-source captures, with explicit MODEL and HYPOTHESIS interpretations. No hardware access or RF operation occurred in this analysis.

## Contents

1. **Question and source boundary** — Separate fixed-message evidence from a receiver that acquires a message without seeing its tail.
2. **Independent receiver prototype** — A single header-only timing lock followed by one blind tail and CRC decision.
3. **Results and negative controls** — Reanalyse 42 E4 records across successful and unsuccessful sessions.
4. **Low-IF model discrepancy** — Independently reproduce spectra and test equal-window robustness.
5. **Mechanism constraints** — Explain what the mismatch excludes and what it cannot identify.
6. **Research handoff** — Prioritise the next offline and physical discrimination work.

## 1. Question and source boundary

The mission brief's failed-link account is historically incomplete. The retained corpus contains a fixed-profile E4 result of 22/24 active exact frames with 0/24 baseline exact frames, a later 0/9 active session, and a randomized 9/9 active matrix with 0/9 matched baselines. The latter follows the failure by less than an hour. These results concern the scalar E4 statistic; CF32 magnitude did not decode these same frames. They neither establish a general complex receiver nor refute the scalar path.

This study pins its sample bytes and original receipts to **c3bc9bcd3965abac5e473c1eeee44645ece54b03**. It deliberately uses a small, named, hypothesis-driven subset: all 18 records in the randomized 22:10 matrix, all 18 records in three evening failure configurations, six records in the earlier exact-configuration repeat, and the synthetic plus eight physical low-IF CF32 records used in the original spectrum comparison. The manifest names every sample, sample cadence, expected count, SHA-256, receipt and metadata identity. This is a retrospective analysis; previous summary outcomes were known when choosing the dataset. It is not a prospective blind trial.

Key original records:

- [Randomized matrix and original profile-aware result](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json).
- [Evening non-reproduction and earlier reference](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json).
- [Original low-IF spectrum comparison](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json).
- [Existing fixed-profile decoder](../python/sdr8266/ask.py).
- [Pinned input manifest](../evidence/derived/sdr-renaissance-001/dsp-inputs.json).

## 2. Independent receiver prototype

The existing decoder examines a bounded family of timings, uses the known preamble/sync to set a threshold, evaluates tail CRCs, and preferentially selects a candidate matching the requested immutable profile. That is a valid **known-message detection** procedure when its search and negative controls are reported. Its success count is not the same question as “can a receiver choose its timing before learning whether the unknown tail matches?”

The new [JavaScript prototype](../tools/research_estimator_dsp.mjs) asks the latter question:

1. Integrate the central 60% of each symbol, treating the discrete envelope as piecewise constant.
2. Search every integer start supporting a full 40-bit frame and 61 period factors from 0.97 to 1.03 times the nominal 30 ms period.
3. Select exactly one timing using Pearson correlation of only the first 16 known bits, 0x55 0xD3. Ties prefer the period nearer nominal, then the first start encountered.
4. Estimate positive mark/space levels from those same 16 bits. Accept the header only at correlation at least 0.65 and at most one header-bit error.
5. Decode the remaining 24 bits once and check CRC-8 once, using the known sync byte. The expected sequence/payload never enters candidate selection. A failed tail never triggers another timing choice.

The fixed analytical family and constants were written before executing this prototype on the retained samples. They were not preregistered before physical acquisition. No parameter tuning followed these primary results. The detector still searches many correlated candidate windows: a large header correlation alone is not a calibrated detection probability, and the 0.65 cutoff is an explicit prototype choice, not an empirically qualified sensitivity setting.

A synthetic test with a valid sequence/payload absent from the three firmware profiles protects the separation between tail decoding and known-profile matching. Tests also preserve the timing lock when only the CRC tail is corrupted, then require rejection.

## 3. Results and negative controls

**DERIVED:** All 42 raw E4 SHA-256 checks pass. The single-lock outcomes are:

| Session | Original expected-profile search | New header-only lock, exact tail + CRC | New matched baseline CRC |
|---|---:|---:|---:|
| Earlier fixed RX 0.1.10 / TX 0.1.16, 04:21 | 3/3 active | 1/3 active | 0/3 |
| Evening RX 0.1.16 mode 1 / TX 0.1.19 | 0/3 | 0/3 | 0/3 |
| Evening RX 0.1.10 / TX 0.1.19 | 0/3 | 0/3 | 0/3 |
| Evening RX 0.1.10 / TX 0.1.16 | 0/3 | 0/3 | 0/3 |
| Randomized three-profile matrix, 22:10 | 9/9 | 6/9 | 0/9 |

The original counts remain unchanged. The new counts describe a different receiver and a stricter acquisition policy; they are not a correction of historical physical evidence.

In the randomized matrix, active header correlations range **0.893445–0.999813**, versus **0.631661–0.777274** in the nine paired controls. All active timing locks place the frame start at E4 samples **170–173**. This is substantial structured-message evidence in the E4 observable even when a tail does not survive the single chosen clock.

The three randomized-matrix misses are precisely:

| Trial | Selected period factor | Decoded tail | Expected tail | Incorrect bit positions, zero-based over 40 bits |
|---|---:|---|---|---|
| Block 1, profile 2 | 1.014 | 039644 | 039646 | 38 |
| Block 2, profile 0 | 0.978 | 0180f0 | 01a5f5 | 26, 29, 31, 37, 39 |
| Block 3, profile 2 | 1.011 | 039644 | 039646 | 38 |

**HYPOTHESIS:** A short, high-correlation header can leave enough timing ambiguity for later bit decisions to fail. Clock/timing refinement using transitions, an independent training field, or a longer prefix is worth studying. These results do not establish that clock error causes every miss: the aperture/threshold differs from the existing triangular smoother and payload-based candidate selection, so this is an architecture comparison, not an isolated causal ablation.

The evening failure session is more severe: active best-header correlations overlap the controls, and all nine active tails fail. This corroborates that simply changing a decoder cannot be assumed to recover the earlier physical success. It does not identify whether placement, ambient RF, source coupling, gain state, or another session variable caused the change.

Across all 21 matched baseline records, the new receiver has **0/21 accepted CRC-valid tails**. This is a finite result, not a certified false-alarm rate. Related timings and captures are not independent Bernoulli samples. A much larger null-only campaign and an unknown-payload physical campaign remain necessary for a general link claim.

### Post-hoc fixed-clock ablation

The late-bit errors motivated exactly one follow-up: keep the symbol period fixed at the reported E4 cadence times 30 ms, while retaining the same header-start search, aperture, threshold and one-tail decision. The original algorithm, version and primary receipt remain unchanged. The [separate ablation](../tools/research_estimator_clock_ablation.mjs) and [receipt](../evidence/derived/sdr-renaissance-001/dsp-clock-ablation.json) record the comparison.

**DERIVED-POSTHOC:** Fixed-period acquisition gives **8/9** exact randomized-matrix tails and **2/3** earlier tails, versus 6/9 and 1/3 with a period fitted from the 16-bit header. The evening session remains **0/9** and controls remain **0/21**. This supports investigating how much timing freedom a short header can justify. It does not establish the fixed period as a general optimum or isolate a physical clock mechanism.

The remaining randomized-matrix miss is block 2/profile 0: tail 01a5f4 rather than 01a5f5, a last-bit error. The earliest successful session also retains a last-bit miss. A longer training field or transition-directed timing loop should be tested before treating these as source faults.

**MODEL:** Fifteen explicitly defined smoothed/noisy synthetic envelopes test a real tradeoff. The declared true period factors are 0.98, 0.99, 1, 1.01 and 1.02 across all three profiles. At the two 2% extremes, the fixed-period policy decodes **0/6**, while header period search decodes **6/6**. At nominal and the two 1% cases, fixed-period decodes **9/9**, while search decodes **8/9**; one searched-clock model miss is retained. Across the 15 fixtures, search is 14/15 and fixed-period 9/15. These are illustrative models, not a distribution fitted to physical clocks. Four additional tests protect the exact fixture denominators and preserve both the advantage and the failure.

A useful next architecture is therefore a modest timing prior with transition-based correction, not a rule that every capture should use either a completely fixed period or an unconstrained best header fit. Freeze that design on synthetic/training data before evaluating another entire physical session.

## 4. Low-IF model discrepancy

**DERIVED:** Nine CF32 SHA-256 checks pass. A separate dependency-free FFT/DFT implementation reproduces the original full-record symmetric-Hann calculations. Each stream is mean removed; magnitude and complex spectra are separate. Fractions include all bins in their denominator. Frequencies refer only to the reported estimator-output cadence.

| Magnitude AC energy fraction | Synthetic reference | Physical active median (4 captures) | Source-off median (4 captures) |
|---|---:|---:|---:|
| At or below one nominal symbol rate, 33.3333 Hz | 92.2748% | 10.8749% | 13.6304% |
| Above four symbol rates, 133.3333 Hz | 1.1704% | 64.6433% | 57.7098% |

The synthetic file has 1,464 complex samples; each physical file has 4,096. A whole-record comparison could conflate observation duration, source duty factor and nonstationarity. The new robustness analysis therefore also applies the same calculation to every complete nonoverlapping **1,024-sample** window, without choosing favourable active intervals.

| 1,024-sample magnitude windows | Low-band fraction | High-band fraction |
|---|---:|---:|
| Synthetic first complete window | 91.8560% | 1.2393% |
| Active physical windows (16) | 2.5062–21.2530% | 41.9546–87.3279% |
| Source-off physical windows (16) | 6.1722–16.8073% | 45.4885–74.5574% |

This separation survives equal sample counts and similar approximately 1.04 s window duration. Thus record length alone does not explain the discrepancy. The 32 physical windows are nested observations from eight captures, not 32 independent trials. The single model window is not a synthetic population.

Centered complex lag coherence is also very different. At lag 1 the model is **0.986386**; active physical captures span **0.050282–0.473302**, and source-off captures span **0.219512–0.261560**. At lag 8 the model is **0.813516**, whereas active physical captures span **0.001425–0.059092**. This metric removes each capture's complex mean; otherwise a large DC offset can misleadingly suggest coherence.

These are output-sequence descriptions. A low correlation can reflect noisy or nonstationary samples as well as phase discontinuity; it does not by itself locate a hardware defect or set a coherent RF observation interval.

## 5. Mechanism constraints

**REFUTED as a sufficient standalone explanation:** unequal record lengths. The contrast persists in equal-size windows.

**REFUTED within the simple multiplicative-CFO model:** “a constant residual CFO alone explains the magnitude spectrum mismatch.” If z[n] is multiplied by exp(j omega n), its magnitude is unchanged. A CFO acting before hidden filtering, nonlinear estimation, or time-varying acquisition can still change the observable and is a different model.

**MODEL inadequacy:** the deterministic synthetic chain assumes useful complex estimator samples with a chosen carrier, timing, noise and amplitude model, then faithfully emulates the digital DC tracker, NCO and CIC. Its successful decode proves interoperability of that modeled digital chain. It does not validate the assumption that physical IQ_EST input behaves like those synthetic complex samples. The physical spectra and their controls require an additional or different stochastic/measurement model.

**INCONCLUSIVE:** the physical cause. Source-off high-band energy rules out attributing all such energy to the owned modulation. Hidden estimator state, cadence variation, phase resets, AGC/filter behaviour and receiver noise remain competing explanations. The aggregate capture metadata does not expose the high-rate pre-CIC sequence needed to distinguish them.

The broader repository adds another necessary separation: later rawburst/CAP20 and RAW32 measurements are separate acquisition interfaces. The newer [code-geometry report at ae9ae88](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/docs/rawburst-code-geometry.md) describes highly anisotropic source-on code clouds; a near-DC arc or rank-deficient ellipse can have an unstable fitted phase slope. That is not evidence about IQ_EST phase continuity. A subcycle tone's frequency and linear/quadratic trend can become nearly indistinguishable over a short aperture. Frequency fitting must report design conditioning, trend competitors and held-out prediction, rather than an attractive fitted frequency alone.

## 6. Research handoff

The immediate software priority is a receiver acquisition study with **explicit information separation**. Compare, on retained records, known-message correlation, header-only acquisition, and transition-driven timing recovery. Keep the three receivers' success definitions separate. Choose algorithms using synthetic or training sessions, freeze them, then evaluate on entire held-out physical sessions; random splitting of windows from one capture would leak session conditions.

The most useful physical change is a repeated session with an independently logged, longer training prefix and subsequently varied payload that is hidden from the decoder until after it emits its bits. Interleave source-off controls and repeat an exact firmware/gain/placement condition after controlled state resets. Predicted outcome: an E4 energy path that preserves symbols should show stable prefix acquisition and above-chance unseen-tail recovery; persistent source-on/off header overlap points toward observability/session state before elaborate demodulation.

For low IF, retain a short bounded pre-CIC observation with per-sample cycle intervals alongside the derived output, or the closest independent observable feasible without changing the receiver state. Use one constant-tone and one timed amplitude stimulus, each interleaved with source off. Compare hypotheses in the estimator domain before assigning RF meanings.

Reproduction (Node.js 20 or newer, no added package dependencies):

```sh
node tests/test_renaissance_dsp.mjs
node tests/test_renaissance_dsp_clock_ablation.mjs
node tools/research_estimator_clock_ablation.mjs --verify evidence/derived/sdr-renaissance-001/dsp-clock-ablation.json
node tools/research_estimator_dsp.mjs --verify evidence/derived/sdr-renaissance-001/dsp-analysis.json
node tools/research_estimator_dsp.mjs --output /tmp/dsp-reanalysis.json
```

The script refuses to overwrite output, verifies raw input identities and counts, and on local replay also verifies original receipt/sidecar hashes and cadences. The primary analysis, separate clock ablation, 14 calculation/parser tests and four ablation tests were executed in the cloud JavaScript engine after the local execution environment became unavailable. Hosted Node replay independently verifies that the committed implementation reproduces the retained numerical receipt. Until such CI passes, the Node entrypoint is an unexecuted wrapper around the exercised scientific core; no physical qualification is implied.

Deliverables: [analysis receipt](../evidence/derived/sdr-renaissance-001/dsp-analysis.json), [test receipt](../evidence/derived/sdr-renaissance-001/dsp-tests.json), [input manifest](../evidence/derived/sdr-renaissance-001/dsp-inputs.json), [implementation](../tools/research_estimator_dsp.mjs), and [tests](../tests/test_renaissance_dsp.mjs).
