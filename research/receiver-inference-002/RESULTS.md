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
