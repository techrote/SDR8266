# SDR-RENAISSANCE-SYNTHESIS-001 — what the laboratory now supports

**Research / Draft-HOLD · 1 December 2026 · cloud analysis of retained evidence only.**  
No physical radio operation, transmission, new board measurement, mainline merge or RF calibration occurred in this mission. Historical PASS, FAIL and INCONCLUSIVE outcomes remain unchanged.

## Contents

1. **Verdict** — Controlled finite acquisition plus host inference is useful, with distinct observables on each platform.
2. **Corpus and empirical accounting** — Six frozen branches, historical surfaces and explicit limits on independent replay.
3. **ESP8266 observability models** — Separate complex first moments, E4 and finite opaque code records.
4. **PLL, channel response and clocks** — Relative displacement is real; bandwidth, absolute frequency and phase remain unidentified.
5. **Physical link and low-IF reconstruction** — A new receiver separates known-message detection from acquisition and constrains the synthetic mismatch.
6. **S3 memory, acquisition and DMA** — Capacity and internal-memory relief are demonstrated; cache costs and completion failures limit extrapolation.
7. **Queues and finite capture** — Conservation reveals service drift, and independent counting corrects the 16 KiB excursion claim.
8. **Cross-platform synthesis** — Compare matched compute kernels and acquisition products without inventing an RF ranking.
9. **Receiver and heterogeneous architectures** — Match algorithms to surviving information and keep speculative reconstruction conditional.
10. **Next physical experiments** — Three ranked discrimination protocols, plus a cheap radio-disabled DMA extension.
11. **Calibration and directions to deprioritize** — Define what independent instruments must add and which assumptions have failed.
12. **Software investigations and reproducibility** — Executable analyses, receipts, tests, remaining gaps and handoff.

## 1. Verdict

### What we now know

**OBSERVED / independently DERIVED:** ESP8266 exposes more than one useful but non-equivalent observation. E4 has recovered particular slow ASK frames in several retained configurations; other sessions fail. IQ_EST complex magnitude has not replicated those message results. The latest RAW32 campaign contains a strong source-state association in a lower-word code norm on two receivers, despite failing its original upper-bit prefill hypothesis. These findings justify carefully scoped estimator-domain sensing. They do not establish a conventional calibrated I/Q receiver. [ESP8266 reconstruction](sdr-renaissance-esp8266.md); [DSP reconstruction](sdr-renaissance-dsp.md).

**OBSERVED / independently DERIVED:** S3 has a working finite, indexed, CRC-protected capture/export path. PSRAM enabled telemetry and storage while protecting scarce internal working memory. Ten later hybrid-queue runs had no drops; six of ten internal-only runs lost nine whole frames. The later queues nevertheless accumulated backlog. A larger queue provided capacity during those runs, without demonstrating sustained rate balance. [S3 reconstruction](sdr-renaissance-s3.md).

### What we probably know

**MODEL:** ESP8266 observations are best represented as a windowed complex statistic plus a separate energy-like statistic, both potentially dependent on PHY/gain state. Predictable phasor cancellation and substantial unobserved state can coexist. Neither a purely linear narrowband model nor an exclusively synchronization-statistic model explains every retained result without additional assumptions.

**MODEL:** S3 benefits from an explicitly managed memory hierarchy: acquisition and latency-sensitive state in internal memory, CPU-managed PSRAM for queue/storage capacity, then USB/host export. The measured CPU copy path is already much faster than host delivery; qualifying a more fragile DMA copy path is not the immediate prerequisite for better RF science.

### What we do not know

IQ_EST/E4 transfer functions, absolute RF bandwidth, calibrated sensitivity, image response, gain linearity, estimator latency and a reliable coherent interval remain unidentified. The cause of channel-5 response, E4 session dependence and low-IF high-band structure is unresolved. S3 sample continuity does not calibrate its analog response. The later queue-service deficit and missing DMA completion callbacks have narrowed but unresolved causes.

### What appears wrong

- **REFUTED as sufficient explanations:** unequal record length alone or a final multiplicative CFO alone explains the low-IF magnitude-spectrum mismatch.
- **REFUTED as general rules:** 16 KiB is inherently insufficient for this S3 profile; warm PSRAM record stores imply SRAM-like sequential performance; a first successful DMA spool qualifies repeated operation.
- **DERIVED correction:** seven, not eight, hybrid runs exceeded 16 KiB = 16,384 bytes.
- **UNSUPPORTED promotion:** a near-DC best-fit tone is a resolved RF frequency; expected-payload-selected CRC recovery establishes payload-blind acquisition; zero loss in 4.5 seconds establishes continuous streaming.

### What appears promising and unpromising

Promising: finite RAW32 source-state detection, E4 envelope receivers with constrained timing, controlled estimator-window/PLL discrimination, S3 finite spooling, sample-indexed host DSP and paired cross-silicon observations with a valid time reference.

Low expected value: repeatedly enlarging the same blind decoder search, treating all complex-looking streams as raw I/Q, increasing queue capacity without measuring service, integrating per-frame DMA before explaining missing completions, or deriving new RF coverage from crystal-frequency ratios alone.

The long-range system is **S3 acquisition/storage/USB plus host inference, with ESP8266 retained as a distinct experimental RF observable**. A second processor cannot reconstruct information that the first receiver never measured.

## 2. Corpus and empirical accounting

The [source snapshot](../evidence/derived/sdr-renaissance-001/source-snapshot.json) freezes all six intake branch heads, six original PRs and fourteen issues. The research branch is based on the S3 spool branch. The newest ESP8266 branch is a separate scientific input: it and the S3 base contain respectively 30 and 10 commits after common ancestor b6ec0780edb52827cd011a4df909d61279054da1. Their firmware was not merged.

| Frozen input | Commit | Tracked files | Distinct role |
|---|---|---:|---|
| campaign/initial-implementation | ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0 | 7,752 | Latest ESP8266 rawburst, geometry and completed RAW32 prefill screen |
| campaign/s3-psram | b084fa202c9b4eb78e685ced9aa7dde5862e4213 | 7,196 | PSRAM allocation and earlier low-backlog IQTEL2 |
| campaign/s3-spool-preparation | c3bc9bcd3965abac5e473c1eeee44645ece54b03 | 7,527 | Finite spool, hybrid queues, copy/DMA follow-ups |
| main | 68e1828040d6ef8cc1f1a9f97846ff01b981a980 | 3,085 | Foundation closure and earlier RX/TX/DSP/link record |
| mission/bytebang-tv-001 | 11ac0b9acb970e007fe509bbe5299e4f4d5d3c8c | 78 | Waveform/audio/video models and target builds |
| research/c2-dual-xtal-rx-001 | b1725e4bf328a440b2637cf69948eee2343ad0c0 | 3,086 | C2 dual-reference plan, physical NOT-RUN |

The executable [Git-tree accounting](../tools/research_corpus_accounting.mjs) inventories **2,857 distinct physical raw-or-trace blobs, 120,405,548 stored bytes and 2,930 paths** across the complete non-truncated trees. No shared raw/trace path has conflicting content among those snapshots. The classification includes stored binary and compressed traces; these are neither trial counts nor a claim that every byte was numerically replayed. [Accounting receipt](../evidence/derived/sdr-renaissance-001/corpus-accounting.json).

Intake covered README, roadmap, evidence contract, foundation/implementation handovers, comparative dossier, RX/TX/compute/link reports, firmware and analysis tools, original PRs #9/#11/#16/#18/#19/#20, issues #1–#8/#10/#12–#15/#17 and relevant discussion histories. Superseded “next” or NOT-RUN prose is interpreted in chronology. Later receipts can advance the state without making the earlier failure disappear.

### Independent replay versus reviewed evidence

| Family | New independent work | Scope limitation |
|---|---|---|
| Historical ESP8266 PLL | 30 CF32 files: hashes, samples, FFT peaks, circular displacement, ratios | Five settings with three active/off pairs each; not dense ±12-unit linearity qualification |
| Channel response | 52 sweep + 24 focused CF32 files; active/off RMS ratios | Relative estimator response; time/gain/coupling confounded |
| Latest RAW32 | 32 raw files and sidecar bindings; norms, lag statistics, held-out-block and cross-board thresholds | Feature chosen after seeing this campaign |
| E4 receiver | 42 raw records across three session groups; one header-only lock and controls | Retrospective fixed-profile corpus, no unseen physical payload campaign |
| Low-IF spectra | Eight physical CF32 files plus one synthetic file; full-record and equal-window analysis | No retained high-rate pre-CIC sample trace |
| S3 transport/storage | 31 IQTEL blocks, corresponding full IQS/gzip traces and four finite spools in hosted Python replay | No analog calibration; imported external archive not silently counted as local replay |
| Memory/compute | Queue conservation, copy and S3 FIR medians, source/receipt checks | Some historical memory and ESP8266 FIR records retain medians rather than individual trials |

**New provenance finding:** all 32 distinct historical channel-comparison JSONs have recorded CRLF hashes but retained LF bytes. Exact LF-to-CRLF reconstruction matches all 32 recorded digests. The representative A-ch01 comparison already has the same LF Git blob at introduction, before the later evidence-preservation rule. The verifier records both hashes and this discrepancy, and rejects substantive/mixed-newline changes. Binary checks remain exact. All 52 sweep CF32 hashes match original records; the focused summaries lack per-file raw hashes, so those 24 CF32 files are explicitly bound to the pinned Git revision plus newly calculated hashes. [Detailed audit](sdr-renaissance-esp8266.md).

The additional RP2040/ESP8285N08 specimen has ROM identity/bridge/recovery evidence, not hybrid SDR throughput evidence. The separate BYTEBANG branch retains 90 modeled waveform cases, target compilation and host tests; physical waveform qualification remains NOT-RUN. C2 remains a proposed experiment.

Evidence labels follow the mission hierarchy: OBSERVED is retained direct physical or computational output; DERIVED is a reproducible calculation; MODEL is an explicit conditional mapping; HYPOTHESIS needs discrimination; SPECULATION is weakly constrained; REFUTED names the exact contradicted proposition; INCONCLUSIVE preserves unresolved alternatives. These complement the repository's PHYSICAL/NATIVE-EXECUTED/TARGET-BUILD classes and original gates.

## 3. ESP8266 observability models

### Three interfaces, three meanings

The IQ_EST firmware forms signed complex window means and applies additional aggregation/decimation. E4 is a separately retained register statistic. Rawburst/CAP20/RAW32 returns finite native code records through another interface. Calling all three “I/Q” hides the main scientific question.

A minimal **MODEL W** is

\[
z_k=\frac{1}{M}\sum_{n\in W_k} a_n e^{j\phi_n}+\eta_k,\qquad
e_k\approx\frac{1}{M}\sum_{n\in W_k}|a_n|^2+\nu_k.
\]

The first equation represents windowed complex information; the second is an illustrative energy moment, not an identified E4 equation. A unit phasor completing an integer number of cycles inside a window has almost zero complex mean but unit mean energy. The new [analytical model](../tools/research_observability_models.mjs) reproduces that counterexample. It explains how an envelope may survive in one statistic while disappearing from another without requiring that the source failed.

A competing **MODEL S** treats the values primarily as outputs of internal estimation/synchronization machinery. A mixed **MODEL M** adds hidden gain, filter or synchronization state to W. Current evidence favors keeping W and M alive together.

| Model | Supporting observations | Tension or missing evidence | Small discriminating intervention |
|---|---|---|---|
| W: windowed complex projection plus energy-like statistic | Firmware averaging; E4/complex divergence; relative PLL movement | Session dependence and high-band structure are not predicted by the simplest stationary version | Change window length and decimation independently under fixed gain/source; test predicted movement of cancellation nulls |
| S: predominantly internal PHY statistic | Gain/state dependence; unconventional output and poor simple low-IF match | Some signal-dependent spectral displacement and structured E4 frames remain | Repeat constant-tone/amplitude steps across controlled state resets and source-off controls |
| M: useful projection mixed with internal state | Accommodates relative frequency structure and session variability | Flexible enough to become unfalsifiable unless state variables are declared | Small gain/window/reset factorial; evaluate entire withheld sessions |
| R: uniformly sampled, calibrated arbitrary-modulation I/Q | Complex representation alone | Variable cadence, windowing, unequal E4/CF32 information and missing calibration | Unsupported as a blanket interpretation; qualify each needed property separately |

The latest RAW32 result provides a different observable. In 32 captures across receivers A/C, two complementary prefills and four blocks, acquisition integrity passed but all returned upper twelve bits were 0x003. The registered prefill-follow test **failed**. The independently recomputed lower-twenty-bit convention, split into two signed ten-bit coordinates, gives median active/off RMS ratio **82.6423×** over 16 matched pairs. Mean removal still gives **75.8511×**, all pairs positive. Minimum active RMS divided by maximum off RMS is **12.712×**. [Pinned original screen](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/research/rawburst018-prefill-screen-20261130.md); [derived receipt](../evidence/derived/sdr-renaissance-001/esp8266-v8-review.json).

A scalar detector classifies all 32 records in leave-one-block-out evaluation; training on either board classifies the other board's 16 records. This is **DERIVED-POSTHOC**, not prospective generalization. Both boards share the source and campaign. Strong active lag coherence describes code smoothness, not measured CFO. Freeze this feature and threshold before another independent session.

Older negatives remain constraints: rawburst ASK level/gating tests were inconsistent across windows and roles; a favorable offset fit did not generalize; some OOK paired signs were evenly split. New RAW32 firmware cannot retroactively turn those into successful links. Mode 0/1 comparisons both produced E4 5/5 and complex-magnitude 0/5 in their matched sets; sparse alternate moment-register observations were zero. Merely switching those modes or assuming undocumented second moments is not an established solution. Early AP-fixture results are a different source architecture from custom-tone experiments. [Negative-result archaeology](sdr-renaissance-esp8266.md#5-negative-result-archaeology); [original RX report](../docs/RX-PHYSICAL-TEST.md).

## 4. PLL, channel response and clocks

### Relative PLL control is useful, but its ruler is conditional

The historical five-setting CF32 screen independently reproduces opposite signs for RX and TX perturbations. Endpoint slopes are **+1,007.1994 estimator-Hz/requested TX unit** and **−1,033.8850 estimator-Hz/requested RX unit**, close to the nominal 976.5625 Hz/unit interpretation. Four-unit shifts are approximately +4,305.86/−3,965.22 Hz for RX −4/+4 and −3,946.07/+4,111.52 Hz for TX −4/+4. Circular differences respect Nyquist wrapping. [PLL reconstruction and exact inputs](sdr-renaissance-esp8266.md#historical-pll-screen).

**DERIVED:** this is repeatable relative baseband displacement at the retained settings. **INCONCLUSIVE:** absolute RF carrier movement, broad-range linearity, calibrated frequency error and exact RX/TX equivalence. The endpoint magnitude difference is about 2.615%, while retained output-interval jitter is about 7.1–8.1% RMS. A uniformly indexed FFT converted by average cadence does not support precision RF metrology. Center returns and source-off controls constrain gross instability; they do not supply a traceable frequency anchor. Later ±12-unit rawburst experiments use a different observation path and cannot be pooled as one linear calibration curve.

PLL stepping is promising for relative transfer mapping, symmetric RX/TX decomposition and a synchronous contrast detector. A “lock-in” receiver would compare a frozen statistic under repeated known offsets and sham offset commands; it first needs evidence that software/gain state does not explain the contrast. A swept estimator can combine stationary measurements, but cannot reconstruct an arbitrary changing waveform from sequential projections without additional assumptions.

### Channel 5 remains an anomaly with an unidentified cause

The original channel-1/channel-5 ratios reproduce as **27.5494× / 4.0810×**. Focused repetition gives channel 1 **14.8125×**, channel 5 **2.9248×**, channel 11 **1.2949×**. These are active/off estimator-RMS ratios, not calibrated rejection or RF power ratios. Reverse versus forward channel-11 active RMS differs by about **1.629×**, versus **1.077×** in controls, showing time/order confounding. Selectivity remains **INCONCLUSIVE**. [Replayed channel evidence](sdr-renaissance-esp8266.md#channel-response).

A reproducible frequency-dependent response could arise from front-end response, images, aliasing or internal channelization. Source amplitude changes, nonlinear statistics, AGC/reset history and ambient/session drift are also compatible. Current observations do not identify which. Randomized channel order, immediate on/off interleaving, return-to-channel-1 controls and a second independent source/reference receiver would discriminate better than a wider uncalibrated sweep.

### A near-DC tone fit can be a trend fit in disguise

The latest subcycle study compares tone-plus-DC and trend models on 24 CAP20 records. Many fits select the first nonzero frequency-grid point; median held-out tone/trend error ratio is about 1.00002. A favorable negative-offset subset is post hoc and does not rescue the whole model. [Pinned geometry analysis](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/docs/rawburst-code-geometry.md); [ESP8266 report](sdr-renaissance-esp8266.md).

For N=2,048 and r=1/512 cycles per record, columns 1 and exp(j2πrn/N) have normalized correlation 0.9999937251. Their **Gram-matrix condition number is 318,728.56**; the design-matrix condition number is 564.56. The nominal phase aperture is only 0.703125°. A DC offset and tiny phasor arc are nearly collinear. The selected frequency and repeated condition number partly encode the chosen search grid. They are not independent measurements or RF error bars. [Executable derivation and receipt](../evidence/derived/sdr-renaissance-001/observability-models.json).

### Absolute clock information is missing

For an ideal sampled tone, the observable is (f_source − f_LO)/F_s modulo one. Scaling source, LO and sample rate together by 40/26 preserves it; adding an integer F_s to the LO is an alias symmetry. These are mathematical non-identifiability examples, not predictions about analog response or a feasible C2 PLL setting. An independent source frequency or time reference breaks the common-scale ambiguity.

The C2 plan should begin with supported 26 MHz/40 MHz configurations and independently measured timing. Espressif's XTAL-5948 erratum affects some revision v1.0 and earlier chips with 40 MHz crystals; revision v1.1 fixes it. Chip revision belongs in the future receipt. Deliberately mismatched reference assumptions, 52 MHz and inferred new RF bands remain unqualified hypotheses. [Frozen C2 plan](https://github.com/techrote/SDR8266/tree/b1725e4bf328a440b2637cf69948eee2343ad0c0); [official erratum](https://docs.espressif.com/projects/esp-chip-errata/en/latest/esp32c2/03-errata-description/esp32c2/crystal-40mhz-not-work.html).

## 5. Physical link and low-IF reconstruction

### Fixed-message success and independent acquisition are different tests

The history is more informative than “no physical link”: E4 recovered 22/24 fixed-profile active frames with 0/24 matched off frames in early tests; a later evening set produced 0/9 active; a subsequent randomized matrix produced 9/9 active and 0/9 off. A smaller gain comparison gave 3/3 fixed-gain versus 0/3 AGC. Complex-magnitude decoding remained unsuccessful. Long-code/vector experiments and their null screens retain failures and false-hit concerns. These results constrain configuration and session dependence; they do not refute all OOK/ASK receivers. [Original TX/link report](../docs/TX-PHYSICAL-TEST.md); [DSP source inventory](sdr-renaissance-dsp.md#1-question-and-source-boundary).

The new receiver searches integer starts and 61 symbol-period factors over ±3%, integrates each symbol's central 60%, and chooses **one** timing from only the first 16 known header bits. It then emits the remaining 24 bits and checks CRC once. Expected payload/sequence cannot rescue a timing candidate. Tests protect that information separation, including a valid synthetic payload outside the three firmware profiles. [Implementation](../tools/research_estimator_dsp.mjs).

| Retained session | Original expected-profile search | New header-only period search | Separate fixed-period ablation |
|---|---:|---:|---:|
| Earlier exact-configuration repeat | 3/3 | 1/3 | 2/3 |
| Evening failure configurations | 0/9 | 0/9 | 0/9 |
| Randomized three-profile matrix | 9/9 | 6/9 | 8/9 |
| Matched off controls across these groups | 0/21 | 0/21 | 0/21 |

Original outcomes remain valid under their original known-message search. The new outcomes answer a stricter acquisition question. In the randomized matrix, active header correlations are 0.893–0.9998 and starts cluster at samples 170–173; control correlations are 0.632–0.777. Two period-search misses have only one late CRC-bit error. Short-header clock ambiguity is plausible, but threshold/aperture differences prevent assigning every miss to timing alone. [Exact trials and receipt](../evidence/derived/sdr-renaissance-001/dsp-analysis.json).

The fixed-period change was chosen **post hoc** after inspecting those errors and is preserved separately. Fifteen declared synthetic clock/noise fixtures expose its cost: at ±2% period error, fixed-period decoding is 0/6 versus 6/6 with period search; at nominal/±1%, it is 9/9 versus 8/9. This supports a timing prior plus transition-directed correction, not a universal fixed-clock recommendation. The persistent 0/9 evening failure suggests that timing alone will not explain all sessions. [Ablation receipt](../evidence/derived/sdr-renaissance-001/dsp-clock-ablation.json).

Three immutable transmitted profiles contain at most log2(3) ≈ 1.585 bits of message choice per frame. A recovered 40-bit known codeword is not 40 independent payload bits or a measured Shannon capacity. Unknown physical payloads remain unqualified.

### The low-IF model is inadequate at the input-observation level

RX 0.1.15 retained **0/2 fixed-gain and 0/2 AGC exact active-frame recoveries** at the tested low-IF configuration. Baseline mean/median subtraction did not produce CRC-valid CF32 frames. Analysis PASS in those receipts means that inputs and calculations passed, not that the physical link passed. [Fixed-gain receipt](../evidence/offline/lowif-d256-profile0-rx0115-scaledcic-analysis-20261129T1407Z.json); [AGC receipt](../evidence/offline/lowif-d256-profile0-rx0115-agc-analysis-20261129T1408Z.json).

The independent mean-removed Hann magnitude-spectrum calculation reproduces:

| AC magnitude energy | Synthetic model | Physical active median | Physical off median |
|---|---:|---:|---:|
| ≤ one nominal symbol rate | 92.2748% | 10.8749% | 13.6304% |
| > four symbol rates | 1.1704% | 64.6433% | 57.7098% |

Equal 1,024-sample windows preserve the discrepancy. Synthetic low/high fractions are 91.8560%/1.2393%; all 16 active windows have only 2.506–21.253% low-band and 41.955–87.328% high-band energy. All 16 off windows also have substantial high-band energy. These are nested windows, not 32 independent experiments. **Record length alone is insufficient.** [Equal-window analysis](sdr-renaissance-dsp.md#4-low-if-model-discrepancy).

A pure final multiplication by exp(jωn) leaves magnitude unchanged, so **that CFO-only model is insufficient**. CFO before filtering/nonlinear estimation, or a rotating component plus a downstream DC term, can change magnitude and remains possible. The modeled NCO/CIC arithmetic may be correct while its assumed physical input process is wrong.

Mean-removed complex lag-1 coherence is 0.9864 for the model, versus 0.0503–0.4733 for active captures. Lag-8 model coherence is 0.8135 versus 0.0014–0.0591 active. Noise, nonstationarity and phase resets can all lower coherence; these numbers do not identify a reset mechanism or a coherent RF interval. Source-off high-band energy prevents attributing all that structure to source modulation.

The retained synthetic BPSK estimates, 0.4 Hz → about 0.4011 Hz and 360 Hz → 359.9992 Hz, remain evidence for the offline algorithm on its fixtures. They do not measure physical oscillator stability. [Synthetic replay receipt](../evidence/offline/bpsk-fullframe-cfo-20261128T1325Z.replay.json); [synthetic campaign](../evidence/offline/link-campaign.json).

## 6. S3 memory, acquisition and DMA

S3 has several distinct products: imported ESP-SDR/Diviner captures, finite WiDAC native-word snapshots, local CAP20/SPEC observations, and FIR-decimated IQS with telemetry/spooling. A spectrum-window stream does not contain every raw sample; an imported result is not a local matched experiment. The strongest local claim is continuity and integrity of the named IQS profile, not calibrated RF fidelity. [Product inventory](sdr-renaissance-s3.md#1-verdict-and-evidence-boundary).

### What PSRAM bought

The failure sequence is decisive: a 24,712-byte internal telemetry allocation prevented Wi-Fi initialization; reducing it to 14,536 bytes allowed initialization but a later candidate still failed FIR setup. Moving telemetry into verified quad PSRAM enabled bounded IQTEL2 capture. A later 32 KiB all-internal queue failed its heap admission floor, while 16 KiB internal plus 16 KiB PSRAM worked. These are allocation/placement and reserve-management results.

| Retained memory workload | Internal | Quad PSRAM | Interpretation |
|---|---:|---:|---|
| Warm small-record store | 22.0067 cycles/record | 22.0067 | Cache-resident workload can hide external-memory cost |
| After deliberate cache churn | 22.0067 cycles/record | 194.9533 | PSRAM cost rises about 8.86× relative to warm |
| Sequential 64 KiB store | 83.226 MiB/s | 9.744 MiB/s | Large sequential traffic is a different workload |

The receipts retain medians, not all 31 original repetitions. Unit conversions can be reproduced; the historical median-selection arithmetic cannot be independently rerun. CPU stores also need not include final external dirty-line drain. Espressif documents cache-dependent PSRAM performance and internal DMA descriptor requirements, consistent with a tiered design but not a diagnosis of this experiment's failures. [Memory reconstruction](sdr-renaissance-s3.md#3-what-psram-actually-purchased); [official ESP-IDF documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/external-ram.html).

### DMA success did not cover the failure exposure

For a 1,156,004-byte spool, twelve CPU copies have median 148,159 μs; twelve eight-frame-batched DMA copies have median 91,013 μs, a **1.6279×** improvement. The 57.146 ms saving is only about 1.27% of a 4.5-second acquisition interval as a serial workload comparison. This is not a live-RF CPU profile.

Per-frame DMA repeatedly failed to deliver an application completion in the second spool. Destination permutations moved local failure indices; handle reinstall allowed repeats; backlog-two still failed with two objects each at 878 completions and no semaphore-give errors. Isolated/permuted failures cluster around 1,742–1,756 cumulative application callbacks. This weakens simple destination-slot and per-object-constant explanations. It does not prove a hardware defect or a universal count threshold. Raw hardware completion/error state was not retained. [DMA archaeology](sdr-renaissance-s3.md#5-dma-negative-result-archaeology).

**New DERIVED exposure constraint:** twelve successful batched spools contain only 12 × 137 = **1,644 aggregate DMA requests**, below that failure region. The retained current source uses one handle across trials; exact historical 0.2 source text is missing, so historical per-handle attribution also relies on its recorded design. A passing shorter exposure cannot refute a shared request-age issue. A new source-complete, radio-disabled sixteen-spool experiment would reach 2,192 requests and record raw events separately from callbacks. It need not fail at the old count: burst width, alignment, descriptors, bytes and elapsed time differ.

Keep CPU-managed append as the supported baseline. Treat batched DMA as a research candidate and per-frame asynchronous DMA as unqualified for live receiver integration.

## 7. Queues and finite capture

### Capacity is not service rate

A full IQS frame carries 512 complex pairs of two bytes each plus 28 framing/CRC bytes: **1,052 bytes**. At the configured 125,000 pairs/s, nominal framed production is **256,835.9375 B/s**. Telemetry gives occupancy after each attempted enqueue. If Q is occupancy and A is newly admitted bytes, removed bytes between events are D_i = Q_(i−1) + A_i − Q_i. This conservation calculation uses device event times and actual rejection flags. It does not locate USB transactions.

| Cohort | Runs | Loss | Median high-water | Median occupancy slope after first second |
|---|---:|---|---:|---:|
| Earlier PSRAM IQTEL2, 16 KiB internal queue | 3 | Zero | 1,292 B | −2.08 B/s |
| Later r5, 16 KiB internal | 10 | Nine frames in six runs | 16,354 B | +3,368.92 B/s |
| Later r6, 32 KiB hybrid | 10 | Zero | 17,096 B | +3,493.84 B/s |

The early three captures collectively retain **3,297 contiguous frames and 1,687,813 pairs**, with no observed CRC/index/sequence/device-drop failures and roughly **248.8 kB/s payload delivery**. Later hybrid captures absorb both short service variation and accumulating finite-run backlog. Their event-derived removed-byte rate is about 253,009 B/s, compared with 256,543 B/s early. Host goodput, device queue service and nominal production are distinct measurements. [Full reconstruction](sdr-renaissance-s3.md#2-queue-conservation-changes-the-interpretation).

The nine internal-queue rejections occur with 996–1,048 bytes free: a complete 1,052-byte frame does not fit. A queue can reject before hitting its exact capacity. Surviving-frame CRC cleanliness does not repair those erasures.

**DERIVED correction:** only **7/10** hybrid maxima exceed 16,384 bytes. The distinguishing run has 16,170 bytes. Eight exceed 16,000 bytes, so decimal/binary confusion could explain historical prose, but the original arithmetic is absent. All raw event/header maxima and original per-run receipts agree. This is capacity-excursion accounting, not the number of runs accessing PSRAM: a segmented ring may address PSRAM below 16 KiB occupancy. [Boundary audit](../evidence/derived/sdr-renaissance-001/s3-queue-boundary-audit.json).

**MODEL:** another 16 KiB buys about **4.69 seconds** if the zero-drop hybrid median drift persists. This conditional extrapolation is not a measured future failure time. The internal cohort's slope is censored by drops and is not used for that forecast. Early nearly flat occupancy refutes a universal “16 KiB cannot work” interpretation. A matched firmware/host crossover has higher information value than simply adding memory.

Timing instrumentation is itself a factor: the r6/r8 crossover changed pump behavior and slightly changed framed goodput while increasing median high-water. Its failed-write-to-next-accept timing includes time between pump calls; it is not a continuously measured hardware FIFO stall. Firmware, host and instrumentation contributions remain **INCONCLUSIVE**.

### Why finite capture is easier

The first finite spool independently verifies **1,099 frames, 562,616 complex pairs, 1,156,004 framed bytes and 4.500940 device seconds**, with zero drops/overflows. Three additional spools also pass framing/count/CRC checks. Export begins after acquisition teardown and takes about 4.6 seconds. The first capture/export pair therefore has roughly **49.5% acquisition duty cycle**, before arming overhead. [Finite evidence](sdr-renaissance-s3.md#4-finite-capture-and-sustained-acquisition).

Finite operation requires capacity for a known interval and subsequent reliable export. Continuous streaming additionally requires long-term service at least matching production, bounded service interruption or an explicit loss policy, and recovery accounting. The 4.5-second result does not establish those conditions.

Transfer-function measurements, source-on/off discrimination, modulation snippets, window/offset comparisons and many clock studies can use finite captures. Unscheduled long events, uninterrupted messages and long phase tracking need an appropriately continuous path or multiple coordinated spools with demonstrated boundary timing. A hypothetical 250 kpair/s finite record may fit in PSRAM arithmetically; retained lossy 250 kpair/s live experiments remain negative evidence, and the faster finite acquisition is NOT-RUN.

## 8. Cross-platform synthesis

| Dimension | ESP8266 retained paths | ESP32-S3 retained paths | Host / other represented work |
|---|---|---|---|
| Observable | IQ_EST complex window means; separate E4; finite rawburst/RAW32 codes | Native-word snapshots; spectrum windows; FIR-decimated signed-8-bit IQS | Known synthetic CF32, offline oracles; C2 plan only |
| Cadence | Strongly configuration-dependent; named E4 set about 278–279 values/s; low-IF CF32 about 975–980/s | Named IQS profile nominal 125 kpair/s; indices and counts retained | Configurable synthetic clock is known by construction |
| Fidelity | Source-dependent structure exists; phase/bandwidth/dynamic range unidentified | Better continuity/storage evidence; analog fidelity still uncalibrated | Synthetic fidelity cannot validate silicon semantics |
| Memory/transport | Constrained internal memory; tested USB–UART path | Internal reservation plus quad PSRAM; native USB | Large offline working sets and reproducible inference |
| DSP evidence | Fixed-point strongly benefits the measured FIR | Float is substantially cheaper for the same kernel; Q15 also improves | Can compare models and preserve failed candidates |
| Clock/reference | Requested PLL units and estimator timing; no absolute RF ruler | Device event/sample indices; no shared RF clock from USB arrivals | Independent timing/frequency anchor still required |

The matched 17-tap FIR workload is a legitimate narrow comparison: eight passes of 256 outputs, matching oracle CRCs. S3 medians at configured 240 MHz imply about **39.75× lower float elapsed time** and **3.99–4.01× lower Q15 elapsed time** than retained ESP8266 80 MHz medians. Q15/float tradeoffs therefore differ substantially. These are kernel measurements, not a receiver-wide speed ratio. [Compute receipts and calculations](sdr-renaissance-s3.md#6-rf-dsp-and-timestamp-comparison).

Other contrasts expose different bottlenecks. ESP8266 low-IF D=15 output cadence rose about 13.93 → 25.32 krecords/s when CPU settings changed 80 → 160 MHz, while normalized rawburst DONE timing stayed effectively constant. A matched UART increase from 115200 to 460800 improved request-to-payload time only about 569.45 → 233.00 ms, or 2.444×. Acquisition, processing, request overhead and transport must be measured separately. [Comparative dossier](../docs/COMPARATIVE-INVESTIGATION.md); [RX report](../docs/RX-PHYSICAL-TEST.md).

The cross-family V3 timing audit found **818 of 1,098 host inter-frame intervals shorter than the next nominal frame duration**. Assigning each frame's samples immediately before its host receipt creates overlapping acquisition intervals. One lag cannot repair variable overlap. A second S3 reproduced the timing issue. A preliminary large source contrast and later selected alignments remain diagnostic under an invalid original timing model, not confirmatory simultaneous-source evidence. [Timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json).

## 9. Receiver and heterogeneous architectures

### Which algorithms fit the information?

| Candidate | Current status | Information needed before stronger claims |
|---|---|---|
| Finite energy/source-state detector | Strong retrospective RAW32 separation; implementable scalar prototype | Independent sessions, shams, fixed feature/threshold, amplitude/coupling controls |
| Slow ASK / envelope correlation | E4 fixed-message recovery demonstrated under named settings | Payload-blind timing and unseen-message tests; state/gain robustness |
| OOK | Some tested configurations failed; family remains plausible | Reliable on/off observable and source/sample overlap |
| Noncoherent BFSK / spectral classifier | HYPOTHESIS | Two stable source states yielding reproducible held-out features; absolute Hz calibration is not necessary for classification |
| Differential PSK | Unsupported | Stable relative intersymbol phase and manageable CFO; absolute carrier phase is unnecessary |
| Coherent BPSK | Synthetic algorithm works; physical capability unestablished | Usable phase/time, carrier/timing acquisition and held-out physical payloads |
| AM envelope | Conditional on an energy-like path retaining envelope | Gain law, bandwidth, baseline and distortion qualification |
| FM / phase discriminator | Unsupported | Stable phase increments/cadence, or separately validated frequency-to-amplitude slope |
| Spread-code / lock-in detection | Conditional known-pattern sensing candidate | Null controls, frozen search complexity, timing/offset stationarity |
| Arbitrary wideband SDR | Not established by current ESP8266 evidence | Identified sampling, filtering, quadrature, dynamic range and timing |

No failure here proves these modulation families impossible on the silicon. A truly phase-invariant scalar energy model cannot distinguish equal-energy PSK symbols, but E4 semantics are insufficiently identified to declare that model a hardware theorem.

Storage widths do not establish ADC resolution. The ten-bit RAW32 convention is an interpretation; CF32 is a container. Output cadence does not establish RF bandwidth or anti-alias filtering. Nominal F_s/2 is a discrete-time representation limit, not a measured RF passband. CRC/sample-index continuity is not phase continuity.

### The useful system suggested by the corpus

Use S3 as the primary indexed acquisition, storage and USB device; keep ESP8266 as an independent estimator/code probe. Let the host do model comparison, timing searches, calibration fits and uncertainty accounting. Put bounded acquisition, fixed-cost filtering, conservative detection and loss counters on device once their observables are qualified.

The scalar RAW32 metric needs one pass and constant working storage: accumulate two squared coordinates per word, then compare with the squared threshold. The host E4 prototype instead builds a prefix integral and searches up to 61 clock factors across candidate starts with a 16-bit header score, approximately O(61 × N × 16) work and O(N) storage. Once its observable is stable, a streaming symbol integrator and constrained transition loop would be much smaller. Multi-model timing searches, FFT/PSD comparisons and null campaigns belong on the host until a measured latency requirement justifies moving them.

An ESP8266-to-S3 bridge could improve storage/transport but cannot fix missing complex information. Build it only when a frozen ESP8266 observable demonstrably needs more capture or processing capacity. Two independent receivers can support statistical voting, paired controls or state diagnosis without phase-coherent combination. Coherent arrays require a shared or estimated timing/frequency relation; host USB timestamps do not supply it.

**SPECULATION with explicit prerequisites:** swept-estimator reconstruction, compressive observation and receiver fingerprint inversion require a stationary source during the sweep, a repeatable measurement operator, sufficient independent projections and a held-out forward-model check. The current code prototypes demonstrate cancellation and non-identifiability, not invertibility. A paired S3/ESP8266 capture with an independent timing anchor is the most credible route toward measuring that operator.

## 10. Next physical experiments

These are **future protocols, NOT-RUN**. They do not authorize or imply hardware activity in this cloud mission. Rankings are qualitative judgments of expected discrimination, effort and risk, not computed information-theoretic bits. The first and third most directly change RF/receiver understanding; the second resolves the largest demonstrated system-architecture ambiguity. A small radio-disabled DMA extension is an additional engineering priority.

### Experiment 1 — Freeze and challenge the RAW32 detector

**Question:** Does the large lower-word response generalize, and is it associated with the intended source gate rather than apparatus state?

Use two independently restarted sessions, receivers A/C and four randomized blocks per receiver/session. Each block has source-on, source-radio-off and a valid source-initialized/gate-off sham: **48 records** total. Freeze the established receiver 0.1.8 image, 80 MHz, 115200 baud, 2,048 words, channel 1, zero requested RX/TX offset, fixed gain, one prefill 0x5AA, source settings and geometry.

Primary statistic is

\[
q=\sqrt{\frac{1}{2048}\sum_n[(A_n/512)^2+(B_n/512)^2]},
\]

with the declared signed-ten-bit lower-word interpretation. Freeze **q > 0.16** as source-associated and q ≤ 0.16 as negative. No mean removal, fitted normalization or per-session threshold adjustment enters this primary decision. Secondary centered metrics remain diagnostic.

**Preparation gate:** verify that the frozen source image actually supports a bounded, readback-verified sham with matched control behavior. Do not assume TX 0.1.18 implements later 0.1.19 telemetry. If a source change is necessary, qualify and freeze the same image for every condition first. Without a valid sham, execute only the separately declared 32-record on/off replication and leave gate-specific attribution INCONCLUSIVE.

Keep integrity, detector and attribution gates separate. All planned records must satisfy count/length/CRC/hash, schedule/identity, prefill/guard and stopped-state requirements. The strict detector screen passes only if all valid on/off records classify correctly in **each board/session cell**; any valid counterexample fails that operating-point criterion. Missing records make the complete evaluation incomplete and are never silently replaced. Sham-positive results weaken gate specificity even if on/off classification succeeds.

**Predictions:** on high/off and sham low across sessions supports a useful finite source-state sensor. On and sham high/off low implicates initialization, leakage or apparatus state. Receiver-specific failure prioritizes local gain/reference/geometry; both receivers shifting together prioritizes source/environment/state. None calibrates RF power or qualifies a link.

### Experiment 2 — Recover the S3 service-rate difference

**Question:** Is the early-versus-later backlog difference caused by the firmware package, shared host/session state, or their interaction?

On the same S3-B/host/port/cable/collector, compare the retained early 16 KiB IQTEL2 image against later 16 KiB r5. Use five balanced four-capture blocks: ABBA, BAAB, ABBA, BAAB, ABBA, **20 attempted captures**. Keep 4.5 seconds, nominal 125 kpair/s, eight-bit components, tuning/shift/mode, reset/admission and fixed settling procedure identical. Queue loss is an outcome; identity, corruption or teardown failure stops the campaign. No transmitted test source is needed.

Record raw IQS and every IQTEL event, offered/admitted/rejected/removed bytes, high-water, final occupancy, drain duration and heap admission. Analyze device-time slope after one second. In addition to occupancy slope, use **B(t) = Q(t) + cumulative rejected frame bytes** to describe loss-adjusted flow imbalance. This is an accounting quantity, not a counterfactual larger-queue simulation. Compare block summaries, not individual frames as independent replicates.

A prospective engineering discrimination rule is early median imbalance <500 B/s, later >2,000 B/s and expected direction in at least four of five blocks. These thresholds are chosen from the retained effect size, not calibrated statistical significance. Both images moving together favors host/session influence; inconsistent direction is INCONCLUSIVE. A firmware-specific difference motivates a small code-path bisect.

**Separate capacity-only follow-up:** retain one physical 32 KiB hybrid allocation and change only logical whole-frame admission between 16,384 and 32,768 bytes. Keep physical ring arithmetic, placement, telemetry and copy path identical. This separates capacity from allocation/layout, but logical 16 KiB in a hybrid ring is not an all-internal specimen. Do not pool the two experiments.

### Experiment 3 — Separate E4 timing from receiver state

**Question:** Do usable headers persist across sessions and initialization states, leaving timing as the main obstacle, or does the observable itself disappear?

Freeze the historical known-profile decoder, new header-period-search receiver and fixed-period ablation before acquisition. Use two new sessions, three immutable profiles, fresh-initialization versus warm-state strata, and three repeats per profile/state/session, each with a matched off record: **72 captures**. Randomize the declared schedule, retain the same source/receiver image and geometry, and hide profile labels from blind receiver decisions until output is committed. Apply the fresh/warm intervention independently to each active/off record, with frozen reset scope, initialization, settling and warm-conditioning history, including the first warm record. Pin decoder revisions/configurations separately from the historical corpus commit.

Primary results are per-session/state exact tail-plus-CRC and baseline false accepts. Report header separation separately. Never reselect timing after observing expected tail or CRC failure; never retune on the first new session and claim the second was the originally frozen test.

**Predictions:** stable headers with differing tail outcomes favor acquisition/timing work. Loss of header separation across states favors receiver/source-coupling investigation before a more complicated decoder. This tests a three-message codebook. A separately qualified longer training prefix with unseen payloads would be the subsequent general-link experiment.

### Cheap engineering extension — DMA lifetime exposure

Run a **radio-disabled**, source-complete candidate for exactly sixteen batched spools with one verified persistent handle/channel and sixteen CPU control copies that do not reset it. Each batch has 137 × 8,416-byte DMA requests plus a 3,012-byte CPU tail. Sixteen successful batches require **2,192 accepted requests/completions**; the thirteenth crosses 1,781, beyond the old 1,742–1,756 callback region.

Record handle generation, submissions, raw EOF/error events, callbacks, semaphore results, CRC/content/guards and cumulative requests/bytes/time. Preserve the existing five-second per-request timeout and a fixed whole-command ceiling; stop on error without automatic retry. Expected raw-event counts must follow the pinned descriptor contract.

Completion without callback favors a software-notification problem; error/start-state evidence favors a lower-level path; sixteen successes would weaken a simple request-count-only failure shared by batched and per-frame paths. Per-frame alignment, descriptor, timing and driver-state explanations would remain viable without identifying which one. Historical exact 0.2 source is missing, so this candidate must retain its full source and lifecycle counters. This extension does not qualify live-RX DMA.

The [machine-readable protocol](sdr-renaissance-next-experiments.json) records frozen choices and preparation gates. After these priorities, a controlled window/decimation × symmetric RX/TX-offset experiment has high value for distinguishing Models W and M. Dual-reference C2 changes should follow supported-clock baselines and independent timing, not precede them.

## 11. Calibration and directions to deprioritize

| Desired claim | Useful board-only precursor | Independent information required for calibration |
|---|---|---|
| Frequency / CFO | Repeat offsets, center returns, timestamp-aware sample fits | Known source frequency and independent sample-time/LO reference |
| Amplitude linearity | Fixed-gain paired source settings, saturation and hysteresis checks | Known input amplitude/attenuation and stable coupling |
| Sensitivity | Frozen detector plus extensive off controls | Calibrated input power, bandwidth, detection/false-alarm criterion |
| Selectivity / image rejection | Randomized channel/offset map with matched off controls | Known-frequency/amplitude source, attenuation and independent spectral verification |
| Noise floor / dynamic range | Code distributions, clipping and gain-state observations | Calibrated noise/input termination, noise bandwidth and linearity |
| Frequency response / latency | Window/decimation contrasts and timed source envelope | Known stimulus timing/frequency, shared origin and uncertainty |

Existing boards can establish repeatable relative behavior. They cannot create a calibrated watt, hertz or sensitivity benchmark from internal-unit ratios. A known generator, attenuator and independent spectrum analyzer/SDR each add different information; a reference SDR itself needs characterized clock/gain if it is to anchor absolute claims.

Deprioritize repeated post-hoc tone/ellipse fits near a grid boundary without conditioning and trend competitors; more CF32 decode searches without a better input model; APWR-to-dBm conversion without measurement; coherent multi-radio combining from USB arrival time; blanket PSRAM/DMA performance assertions; and unsupported crystal-ratio RF coverage claims. Keep useful negative results attached to these decisions.

S3 larger-memory experiments and ESP8266 scalar detectors remain worthwhile because they have specific supporting observations. Finite acquisition, declared operators and independent controls should precede a broad SDR framework.

## 12. Software investigations and reproducibility

### Next three software investigations

1. **Timing-prior E4 receiver:** implement transition-directed correction around a frozen cadence prior; compare known-message, header-only and transition-directed decisions with expected-tail information excluded. Select on declared synthetic/training data and evaluate entire withheld sessions. Preserve the ±2% synthetic failures of a fixed clock and null-only false accepts.
2. **Timestamp/operator reconstruction:** compare irregular-time fits, windowed-mean forward models and trend competitors using the retained timing limits. Treat unknown aperture and source/LO clock as parameters; report non-identifiability instead of forcing a unique frequency. Prepare the minimal pre-CIC/timestamp instrumentation needed to discriminate remaining models.
3. **Queue/DMA causal instrumentation:** add loss-adjusted conservation and matched logical-capacity simulation; retain complete candidate source and raw-event failure traces. Test accounting with synthetic pauses/drops and event-loss faults before the bounded future experiment. Keep CPU append as the receiver baseline.

### Reproducible products

The principal synthesis is supported by [ESP8266 RF archaeology](sdr-renaissance-esp8266.md), [DSP and acquisition](sdr-renaissance-dsp.md), [S3 architecture](sdr-renaissance-s3.md), the [derived evidence directory](../evidence/derived/sdr-renaissance-001/) and repository-native tools/tests. Original physical inputs are immutable. New output files use exclusive creation.

The cloud execution environment became unavailable after intake. Independent V8 analyses continued through source-bound GitHub data, and GitHub Actions supplied full Python/Node replay and target qualification. The [dedicated workflow](../.github/workflows/renaissance-analysis.yml) checks out the S3-based research tree with full history and a separate ESP8266 checkout pinned to ae9ae88. This preserves the branch separation.

Representative commands, from a complete research checkout with the pinned sibling ESP8266 checkout:

    node --test tests/test_research_corpus_accounting.mjs
    node tests/test_renaissance_dsp.mjs
    node tests/test_renaissance_dsp_clock_ablation.mjs
    node tests/test_research_observability_models.mjs
    python -m unittest discover -s tests -p 'test_research_*.py' -v
    node tools/research_corpus_accounting.mjs . dist/replay/corpus-accounting.json
    node tools/research_estimator_dsp.mjs --verify evidence/derived/sdr-renaissance-001/dsp-analysis.json --output dist/replay/dsp-analysis.json
    node tools/research_estimator_clock_ablation.mjs --verify evidence/derived/sdr-renaissance-001/dsp-clock-ablation.json
    node tools/research_observability_models.mjs dist/replay/observability-models.json
    python tools/research_esp8266_rf.py --latest-repository ../esp8266-corpus --output dist/replay/esp8266-analysis.json
    python tools/research_s3_architecture.py --output dist/replay/s3-architecture.json

The first hosted attempt found a new analyzer's invalid assumption that global schedule sequence equals per-capture firmware sequence; the repair preserves both distinct bindings and adds a regression. The expanded channel replay subsequently exposed the historical CRLF/LF provenance discrepancy described above; its narrow, explicitly reported reconstruction is separately tested. Analysis failures are not relabeled as physical capture failures. The final [execution record](../evidence/derived/sdr-renaissance-001/execution-validation.json) records actual tested commits, workflow outcomes, receipt identities and any subsequently discovered provenance limitations.

Hosted replay at 3891fb1ed911bbcdeb769b997cf69d3b2ae8b4e4 passed all six analysis products and 67 focused checks (32 Python tests plus 35 JavaScript checks). The repository qualification passed 576 Windows host tests, its offline/model qualifications and firmware builds. Fifty-one headline ESP8266/S3 values agree between independent V8 and Python calculations, with maximum absolute difference about 2.73e-12 in their respective units. The focused Python tests are included in the Windows suite; these counts must not be added as disjoint populations.

Tests protect numerical oracles, CRC/framing/count/sequence interpretation, source binding, zero-variance handling, queue conservation, threshold training separation, timing/tail separation, analytical model invariants and exclusive output behavior. Passing target builds remain TARGET-BUILD, never physical execution.

This work is delivered through [Draft PR #21](https://github.com/techrote/SDR8266/pull/21), with concise handoffs on the existing program/comparative and ESP8266/S3 research surfaces. It preserves a useful outcome even if every proposed physical experiment later fails: the failures now have explicit competing interpretations and acquisition models to test.
