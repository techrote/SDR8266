# ESP8266 RF-path reconstruction and retained-capture audit

**Mission:** SDR-RENAISSANCE-SYNTHESIS-001  
**Disposition:** Research / Draft-HOLD  
**Date:** 2026-12-01  
**Execution:** Cloud analysis only; no device or RF operation.

## Contents

1. **Verdict and source boundary** — Three receive observables and newer branch evidence change the architectural conclusion.
2. **Independent calculations** — Historical PLL displacement and the newest RAW32 source-state contrast are recalculated from bytes.
3. **IQ_EST and E4 models** — Windowed complex means, a separate scalar statistic, and competing stateful explanations.
4. **PLL, channel response and timing** — Useful relative controls remain distinct from calibrated RF measurements.
5. **Negative-result archaeology** — Failed decodes and non-reproduced successes constrain future receiver designs.
6. **Rawburst and RAW32 evolution** — Earlier weak attribution and the later strong code response remain separate observations.
7. **Prototype and experiments** — A finite energy detector receives retrospective evaluation and a prospective test proposal.
8. **Reproduction and handoff** — Exact source revisions, tests and remaining measurement gaps.

## 1. Verdict and source boundary

**OBSERVED:** At least three materially different ESP8266 observation paths exist: IQ_EST complex window means; a separately recorded E4 scalar register; and finite rawburst memory snapshots transported as CAP20 or RAW32. The direct low-IF firmware is another processing route built on short IQ_EST windows, not the rawburst path.

**DERIVED:** The latest RAW32 campaign contains a substantially stronger commanded-source-state-associated numerical response than the early rawburst RMS trials. All 16 paired active/off records have greater active code-norm RMS, and the effect survives mean removal. A simple energy threshold separates all active/off records across two receivers in that campaign. This supports finite scalar observation as a serious next target; it does not yet qualify a communication receiver.

The scientific record is spread across divergent branches. The synthesis base is `c3bc9bcd3965abac5e473c1eeee44645ece54b03`; ESP8266 continuation `ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0` contains newer matched-receiver, sub-cycle-model, RAW32 and prefill evidence. The latter is a pinned input, not a firmware merge into the S3 stack. Historical PLL replay additionally pins `5d02da6c50889f3b7b7aa23c9603528d5865594e`, following the retained Git-blob archive manifest.

Early rawburst source-correlation trials did not establish a useful scalar response; later 0.1.8 records do show a large exploratory response. Neither erases the other. The useful question is which receiver state, firmware path, timing, offset and board conditions account for the change.

Sources: [base RX record](https://github.com/techrote/SDR8266/blob/c3bc9bcd3965abac5e473c1eeee44645ece54b03/docs/RX-PHYSICAL-TEST.md), [latest RX record](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/docs/RX-PHYSICAL-TEST.md), [completed 0.1.8 batch](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/research/rawburst018-prefill-screen-20261130.md).

## 2. Independent calculations

### Historical PLL screen

**DERIVED:** Thirty retained CF32 files were decoded independently: three active and three matched baseline records at each of five settings. A symmetric Hann window and complex FFT locate the peak in cycles per output sample. Circular differences from the center group's median, multiplied by each record's timestamp-derived estimator cadence, reproduce the archived calculation. Raw files are bound to historical Git-blob identities and new SHA-256 receipts.

| Requested setting | Recomputed median circular shift | Minimum active / maximum off RMS |
|---|---:|---:|
| RX 0 / TX 0 | 0 Hz | 17.536892× |
| RX −4 / TX 0 | +4,305.863262 Hz | 22.691400× |
| RX +4 / TX 0 | −3,965.216805 Hz | 27.879618× |
| RX 0 / TX −4 | −3,946.072753 Hz | 22.537668× |
| RX 0 / TX +4 | +4,111.522466 Hz | 15.171512× |

These reproduce the archived values to floating-point precision. Endpoint slopes are +1,007.199402 estimator-Hz/requested TX unit and −1,033.885008 estimator-Hz/requested RX unit. Their absolute magnitudes differ by 2.615% relative to their mean. That difference is descriptive: settings were not a randomized simultaneous two-axis factorial, so time, cadence and oscillator drift can contribute.

Active metadata report about 7.1–8.1% RMS inter-output interval jitter. An FFT on an evenly indexed sequence followed by a single cadence conversion is a limited frequency model. A timestamp-aware tone fit is a valuable follow-up, with the original result preserved.

**INCONCLUSIVE:** Five settings do not establish full ±12-unit linearity, hardware readback, an absolute RF scale, or equal RX/TX synthesizer mechanics. They establish directionally consistent relative feature displacement in this specific estimator screen, including Nyquist wrapping. Source: [PLL archive and retained analysis](https://github.com/techrote/SDR8266/tree/c3bc9bcd3965abac5e473c1eeee44645ece54b03/evidence/physical/tx).

### Latest RAW32 campaign

**DERIVED:** All 32 payloads were independently decoded from actual bytes. Each contains 2,048 little-endian words. Bits 0–9 and 10–19 are interpreted as signed two's-complement codes using the repository's existing convention, divided by 512. This is a declared numerical interpretation, not proof of ADC format or RF amplitude.

The analysis binds payload and sidecar hashes, frozen schedule, receiver identity, source condition, selected prefill and sequence. Global schedule sequence and firmware capture sequence are distinct namespaces: schedule rows are 1–32, while each independent firmware acquisition reports sequence 1. The corrected validator binds each to its proper source. The reproducible Python version also recomputes payload CRC32.

| Receiver | Pairs | Active greater than off | Median RMS ratio | Range | Median mean-removed RMS ratio |
|---|---:|---:|---:|---:|---:|
| A | 8 | 8/8 | 118.765629× | 47.572350–155.205202× | 103.857663× |
| C | 8 | 8/8 | 75.902005× | 13.372376–84.604437× | 42.755648× |
| Both | 16 | 16/16 | 82.642267× | 13.372376–155.205202× | 75.851144× |

All 16 mean-removed ratios exceed one, range 5.825609–107.388780×. These reproduce the retained exploratory aggregate exactly. A new check finds the **smallest active RMS 0.586454589 exceeds the largest off RMS 0.046134080 by 12.711960×**, across both receivers and both prefills.

Every upper 12-bit field is `0x003`: 65,536 words across 32 captures. The registered pattern-follow cells scored zero despite verified pre-arm `0x5AA`/`0xA55` fills. The registered hypothesis remains **FAIL**. The lower-word response is separately **DERIVED-POSTHOC**.

Sources: [run order](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/run-order.json), [original lower-word analysis](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json), and this mission's `evidence/derived/sdr-renaissance-001/esp8266-v8-review.json`.

## 3. IQ_EST and E4 models

**OBSERVED:** The [RX source](https://github.com/techrote/SDR8266/blob/c3bc9bcd3965abac5e473c1eeee44645ece54b03/specimens/rx/src/main.cpp) requests estimator windows, reads signed I/Q sums, shifts by window length, averages complex means across decimation, saturates into signed16 fields, and records cycle counts. It separately averages unsigned E4 and retains one value per four output IQ records.

### Model W: first moment plus an energy-like statistic

**MODEL:** A hypothetical internal signal x(t)=a(t)exp(j2πft) has a complex window mean. Averaging D successive means can cancel a rotating carrier; averaging squared magnitude does not cancel for that reason. For regularly spaced windows the additional coherent response is abs(mean(exp(j2πfm/Fw),m=0..D−1)), with first zero Fw/D. The supplied test shows sixteen unit-magnitude phasors averaging to zero while RMS remains one.

**Predictions:** Decimation or carrier placement changes complex-mean observability; E4 can retain slow ASK while CF32 magnitude is weak; timing/frequency perturbations near a null can dominate the desired envelope.

**Support:** Explicit complex averaging in source and retained E4-positive/CF32-negative ASK comparisons. The spectral study found fast CF32 sequence variation alongside a slow E4 symbol pattern.

**Limits:** A linear average preserves an envelope away from nulls. Cancellation alone cannot explain every failed decoder. Aperture, per-window timing, gaps, clipping and gain transitions remain uncertain. E4's energy label is not proof of physical semantics.

### Model S: stateful PHY statistic

**HYPOTHESIS:** Useful signal information is mixed with calibration, AGC, synchronization or apparatus state. Identical nominal settings then differ across sessions; gain/mode changes need not follow one linear filter.

**Support:** E4 success disappears and later returns under matching nominal firmware/profile settings. Gain comparisons differ, as do rawburst phase gates by receiver assignment/common-mode setting.

**Discriminator:** Short paired controls, exactly one changed estimator setting, then an immediate repeat of the original condition. A stable reference receiver and controlled amplitude ladder distinguish cancellation from compression/state change.

### Model R: unrestricted conventional SDR

**REFUTED as a blanket interpretation:** The estimator stream cannot simply be treated as uniform, calibrated arbitrary-modulation I/Q. It averages windows, has variable cadence and diverging scalar/complex observability. This does not refute useful quadrature information in particular conditions.

Model W is an explicit source-supported mechanism; Model S remains an unresolved alternative or extension.

## 4. PLL, channel response and timing

Requested RX and TX offsets move historical estimator features in opposite
directions. This is useful as an experimental perturbation even without
absolute calibration: moving away from DC, comparing response, or making a
differential measurement. A swept estimator needs a stationary source, stable
aperture/gain and interleaved controls; otherwise it mixes response with drift.
Compressive reconstruction additionally requires an identified operator and
independent projections. Begin with response mapping or classification.

### Channel response

**DERIVED:** Independent decoding of all 52 CF32 files in the 13-channel screen
exactly reproduces every published conservative ratio. A separate 24-file
focused repeat reproduces the later channel 1/5/11 ratios.

| RX channel | 13-channel conservative active/off ratio | Focused repeat |
|---|---:|---:|
| 1 | 27.549382× | 14.812528× |
| 5 | 4.080554× | 2.924821× |
| 11 | 1.844903× | 1.294861× |

A new descriptive order comparison finds focused channel-11 median active RMS
1.629× higher in the reverse half, while off RMS changes 1.077×. Channel 1's
active median changes 0.997× and channel 5's 1.178×. With two active records per
half this is a warning about temporal variability, not an identified drift
mechanism.

Possible mechanisms include broad/image response, internal channelization,
gain-state changes, incidental source-state correlation, nonlinearity and
aliasing. A ratio of active/off ratios is not RF rejection unless gain,
bandwidth and the observable's amplitude law are known.

**Disposition:** Selectivity remains **INCONCLUSIVE**. A randomized short
subset with off interleaving, repeat-to-center checks and a simultaneous
reference is more discriminating than an undirected wide sweep.
Sources: [13-channel analysis](https://github.com/techrote/SDR8266/blob/c3bc9bcd3965abac5e473c1eeee44645ece54b03/evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json),
[focused analysis](https://github.com/techrote/SDR8266/blob/c3bc9bcd3965abac5e473c1eeee44645ece54b03/evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json).

### Timing and aperture

**OBSERVED:** Focused rawburst timing campaigns measure 2.00390625 CCOUNT
cycles/requested word at 80 MHz and 4.0078125 at 160 MHz on two units.
CPU-counter calibration gives essentially unchanged normalized time per
requested word.

**DERIVED:** This disfavors a simple CPU-loop-limited explanation of
large-record DONE cadence. It supports a repeatable finite hardware-path
timing relation, without proving one requested word equals an RF ADC sample.
Register writes and polling are inside the measured interval. The earlier
short-count plateau remains a failed timing model.

Absolute RF sample rate, carrier frequency and cross-board coherence remain
unmeasured. Reusing nominal 40 MS/s in replay cannot calibrate it.


### Receipt byte provenance

**OBSERVED / DERIVED:** The added channel replay exposed a historical byte-hash
mismatch in **all 32 unique comparison JSONs** (26 sweep, six focused; two
focused comparisons are referenced twice). The files at the pinned revision
are LF-only. In every case, inserting CR before each LF, with no other byte
change, exactly reconstructs the SHA-256 recorded in the original analysis
manifest. These are **explained original-byte mismatches**, not exact-byte
receipt validation.

For the first sweep comparison, retained SHA-256 is
`5fd212e8bb1565599be7c83abc1d6962a94f772c1721fad412b8634a977bfae7`
(4,844 bytes, 118 LF, zero CR). The recorded digest
`22ad7938f60c632796a85fd4d9a667ee97d0450ed18bf830f96fcc49afbde0a8`
matches its 4,962-byte CRLF reconstruction. Git blob
`8edb8c0791c84cba0e1e1c5c61235cd707abeb80` is identical at the file's
[introduction, 191fb905](https://github.com/techrote/SDR8266/commit/191fb9051606e564ffc11ec140b65178f27b951a)
and the pinned base. The [evidence no-text-conversion rule](https://github.com/techrote/SDR8266/blob/131dc4e27828d42bbc928e50aee66a4fb4452269/.gitattributes)
was added later in 131dc4e. Historical newline conversion is consistent with
these facts; the exact writer/tool was not established, and no later semantic
edit is needed to explain this example.

The replay records both hashes, lengths and reconstruction status for each
comparison, admits only an exact hash match or this exact LF-only-to-CRLF
proof, and rejects changed content, mixed newlines or other unexplained
mismatches. `Source.read` still requires exact binary digests. All **52 sweep
CF32 hashes** match their original per-file hashes unchanged. The focused
summaries do not provide per-file raw hashes: those **24 CF32 records** are
bound to the immutable Git revision and newly derived hashes, a distinct
provenance level. This finding changes provenance accounting, not the decoded
sample values or channel ratios. Original files and manifests remain intact.


## 5. Negative-result archaeology

| Retained result | Assumption constrained |
|---|---|
| Original OOK records lack full-frame recovery despite RMS contrast | State contrast is insufficient to establish symbol timing or payload reception. |
| RX 0.1.13 low-IF one-off positive precedes CIC arithmetic correction | A positive with invalid arithmetic is not physical qualification. |
| Corrected 0.1.15 fixed-gain and AGC both 0/2 | A correct digital loop does not establish its assumed physical input model. |
| Synthetic low-IF energy is low-band; physical active and off are predominantly higher-band | The ideal envelope/noise model omits important observation-path behavior. |
| E4 success, evening 0/3, later randomized 9/9 | Nominal firmware/profile settings do not yet define an across-session repeatable receiver state. |
| Rawburst repeated gate-window PLL scans FAIL/PASS/FAIL/FAIL/FAIL | One favorable phase fit does not qualify general tuning response. |
| Controlled rawburst ASK/off-control delta ratio 0.143 against a 3.0 gate | That short-record RMS test did not demonstrate registered ASK-level separation. |
| RAW32 upper-bit pattern-follow FAIL with constant 0x003 | Survival of the tested pre-arm upper-bit patterns is contradicted. |

These results constrain representations, timing assumptions and inference
rules; they do not imply absence of all source information. The latest RAW32
lower-word response motivates a new scalar-observation experiment without
retroactively validating failed ASK/phase gates.

Slow energy-coded observation and E4 ASK have better support than coherent
BPSK or arbitrary QAM. Noncoherent FSK or controlled stepping is plausible if
repeatable distinguishable projections are demonstrated. Coherent modulation
needs stronger phase, cadence and transfer-function evidence. Synthetic CFO
accuracy does not supply those physical prerequisites.

## 6. Rawburst and RAW32 evolution

The latest matched A/C campaign bridges earlier failures and the prefill
screen. With one rawburst 0.1.5 image, 56 active/sham captures passed transport.
C's active phase fit passed its registered gate with R²0.98923; A's did not,
R²0.92089 with flattening at several settings. Paired phase subtraction failed
on both: low-coherence sham phase is not a reliable numerical reference.

The later fixed-TX A-only screen passed a separate active-over-sham coherence
association gate in 12/12 pairs while near-DC spread remained inconclusive.
Integrity, source association, frequency estimation and model discrimination
therefore require separate gates.

The sub-cycle review found a useful tone model at one RX setting but little
held-out improvement over a trend near DC. Poor DC/tone conditioning limits
interpretation. A short coherent arc can look almost one-dimensional, while
mean removal changes the lag statistic. Coherence or ellipse geometry alone
is not calibrated quadrature fidelity. The new analysis returns null for
undefined zero-variance coherence/phase and labels defined lag angles as
code-domain statistics, not CFO estimates.

Sources: [matched receiver analysis](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/evidence/physical/esp8266-matched-rx-replication-20261130/run-001/analysis.json),
[sub-cycle method](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/docs/rawburst-subcycle-model.md).

The 0.1.8 lower-word effect is stronger evidence for a finite detector than a
fragile fitted phase slope. It survives mean removal and transfer of a simple
threshold between receivers. Both devices still share the same source and
campaign: 32 records are not 32 independent hardware populations, and 65,536
words are not independent experimental replicates.

Constant upper bits after complementary prefills constrain one stale-buffer
theory. They do not determine upper-bit meaning, prove that the lower-word
convention is the only valid interpretation, or establish a conventional
ADC stream.

## 7. Prototype and discriminating experiments

### Retrospective finite energy detector

The prototype uses q=sqrt(mean((A/512)^2+(B/512)^2)). Each training fold places
a threshold at the geometric midpoint between maximum off and minimum active
RMS. It refuses a separating threshold when training classes overlap. Test
records do not participate in fitting.

**DERIVED-POSTHOC:**

- Leave-one-block-out evaluation on each receiver classifies all 32 held-out records correctly.
- Training on A classifies C's 16 records correctly, and training on C classifies A's 16 correctly.
- Feature selection was post hoc; all folds share an already inspected campaign. This is not prospective physical qualification.
- Candidate threshold **0.16 dimensionless code-norm units** is recorded for a new frozen replication. It was selected after examining this dataset.

This is finite source-state classification. It does not estimate RF power,
decode symbols or reconstruct packets. It could be useful as a controlled
measurement instrument even if phase remains unsuitable for coherent
demodulation.

### Experiment 1: independent RAW32 response replication

**Question:** Does the lower-word response persist in a new session on both
receivers without retuning the detector?

**Design:** Retain current image, sample count, gain and one fixed prefill.
Use balanced randomized on/off pairs on A/C, preferably split across two
independent session starts. Freeze q, threshold0.16, strict record-integrity
and source-condition checks, and planned exclusions before acquisition.
Four pairs per board in each of two sessions gives16 paired trials/32 records.
Score all planned pairs; missing or invalid records are separate acquisition
failures, not silently discarded classifier mistakes.

**Predictions:** Persistent separation supports finite energy sensing.
Lost separation with intact acquisition redirects effort toward state/timing/
reference controls rather than a more elaborate decoder. Receiver-specific
failure challenges portability. Even a complete pass remains scoped to those
images, source and settings; attenuation, frequency and ambient robustness
are separate experiments.

### Experiment 2: coherent averaging versus stateful distortion

**Question:** Does predictable complex-mean cancellation explain the CF32/E4
difference?

**Design:** One stable owned source, fixed gain/channel, two estimator window
lengths and two decimation factors, short paired captures and return-to-center
controls. Use a modest set of offset requests around a reliably visible
feature. Retain output timestamps and, if practical without materially changing
timing, per-window/grouped timing. A reference receiver strengthens this test.

**Predictions:** Nulls moving with window/decimation support Model W. Failure
unrelated to those predicted nulls favors substantial stateful behavior or an
incorrect first-moment model. E4 should retain slow envelope information when
the complex mean cancels if its energy-like interpretation is approximately
right.

### Experiment 3: phase/timestamp/reference discrimination

**Question:** Are phase changes due to output timing, short-record bias or RF
reference drift?

**Design:** A stable known source, two separated offset placements, repeated
records and off controls, with independently observed frequency/time reference
where available. Compare a timestamp-aware estimator against the original
sample-index FFT and tone/trend models. Keep actual calibration separate from
relative requested-unit response.

**Predictions:** Agreement across independent time/frequency references
justifies stronger coherent-receiver work. Disagreement near DC suggests
conditioning/projection; disagreement everywhere suggests clock or observation
model errors.

### Deprioritize

Repeated searches through failed CF32 records with ever more flexible
known-payload detectors risk fitting the experiment. Repeating old rawburst
ASK-level RMS without a changed hypothesis has low value. More channels
without matched state/reference controls add ambiguous ratios. A single PLL
fit or synthetic CRC does not justify a general transceiver.

Bounded acquisition, raw evidence, explicit controls and host inference have
higher immediate value. If the prospective scalar detector survives,
implement that small detector first while retaining snapshots.

## 8. Reproduction and handoff

The CLI is `tools/research_esp8266_rf.py`; numerical/admission tests are
`tests/test_research_esp8266_rf.py`. It reads exact Git revisions, accepts a
separate checkout for the latest divergent source, and never opens serial
devices. Deterministic JSON includes source hashes, per-record metrics,
channel ratios, grouped contrasts and classifier folds.

```sh
python -m unittest tests.test_research_esp8266_rf
python tools/research_esp8266_rf.py --repository . \
  --latest-repository ../SDR8266-latest-esp8266 \
  --output evidence/derived/sdr-renaissance-001/esp8266-python-replay.json
```

The first checkout needs historical PLL and base Git objects; the second
needs ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0. Output refuses to overwrite
existing files. The independent V8 calculation decoded138 physical raw files:
30PLL,52channel sweep,24focused channel,32RAW32. For the RAW32 corpus,
32sidecar hashes and frozen condition bindings were also checked.
The retained V8 receipt is a compact cross-implementation reference; hosted
Python replay and its actual qualification result belong in the principal
synthesis/CI handoff. Tests must not be inferred to pass from this document.

The first hosted replay exposed a validator bug that equated global schedule
sequence with firmware capture sequence. The repair retains both bindings
and adds a real-schema regression: global row8 / firmware sequence1 is valid,
but a mismatched readback sequence is rejected. The defect concerned the
new analyzer, not the preserved original captures. A later replay exposed
the channel comparison CRLF/LF digest discrepancy documented in section 4;
the repair preserves that discrepancy explicitly and retains strict raw-byte
validation. Regression tests cover the actual first receipt, changed JSON,
mixed newline rejection and unchanged binary checksum enforcement.

Remaining unknowns include full IQ_EST/E4 semantics, aperture/conversion
cadence, phase continuity across records, gain compression, calibrated
frequency/amplitude, RF bandwidth, image response and cross-session
generality. No physical operation was performed by this mission.

Favor the observable with demonstrated information: E4 for narrowly tested
slow ASK, finite RAW32 energy for a frozen independent source-state
replication, and host DSP for model discrimination. Coherent wideband
architectures remain hypotheses until timing and transfer functions support them.
