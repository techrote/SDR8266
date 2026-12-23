# SDR8266 implementation roadmap

The original two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards; auxiliary specimens are recorded separately.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Board/backup identification; owner has authorized these two devices |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0; raw-burst image/map and bounded snapshots pass integrity gates; five TX 0.1.18 fixed-RX-LO scans have independent response-gate outcomes FAIL/PASS/FAIL/FAIL/FAIL (19:15–19:25), and the separate 20:07 cross-common-mode screen is scientifically INCONCLUSIVE; the TX 0.1.19 OOK scan passed bounded capture/recovery but remains INCONCLUSIVE for source correlation; the 48-capture ASK-level/OOK gate-off run also passed capture/recovery but did not meet its raw-code-energy association threshold (9/12 directional blocks; 0.143× control); calibration and continuous capture remain open |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows replay/spectrum/waterfall, tuning, audio demodulation/exports, plus bounded receiver-only finite capture | #4 for DSP; #3 for capture; continuous streaming is a later measured gate |
| M2 parallel | #5 TX | Offline feasibility, fail-closed controller, relative peer contrast and bounded 2.4 GHz ISM source tests; TX 0.1.18 one-shot gate and TX 0.1.19 fixed ASK/OOK windows physically exercised | Keep modeled, standard Wi-Fi, and custom-PHY emissions distinct; no calibrated RF or compliance claim from firmware readback or peer capture |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; #5 now has a bounded physical test but no calibrated RF qualification |
| M4 | #8 COMPARE | Replayed evidence, comparison with WiDAC/S3, curated specimens | Relevant ESP-SDR and DSP evidence is recorded; cross-family matched RF stimulus and direct memory comparisons remain open |

## Current follow-up — S3 IQS target-side timing hook — 2026-12-05

A read-only source trace located the capture-enable request immediately before
`DUMP_CTRL_RUN`, then the later first IQS output materialization at index zero.
Neither is a hardware sample aperture. Existing IQTEL2 records frame enqueue
times, and its reserved fields must remain zero; the separate r8 IQTEL3 patch
records queue timing. The optional IQTEL4 r9 sidecar now records `t_start_us`
and a one-shot `iqs_index0_materialized_us` software timestamp while
preserving IQS1 and startup order. Its pinned candidate built with the existing
static memory guards and passed one bounded source-off physical capture on
S3-B / COM27: 1,099 contiguous frames / 562,629 pairs, with a 785 µs
difference between the two target software events. S3-B was restored to the
qualified IQTEL2 baseline and both S3 boards passed final radio-off checks.
This is not an RF sample aperture or a calibrated epoch. A counterbalanced
two-board r8/r9 crossover then produced four loss-free captures and repeated
the same 785 µs r9 software-event difference on both boards. The two runs per
variant are too few to attribute small transport changes or qualify rare
failures. See the [source audit](../research/s3-iqs-target-epoch-hook-audit-20261205.md),
[physical receipt and limitations](../evidence/physical/auxiliary/s3-r9-epoch-20261205/measurement.md),
[crossover comparison](../evidence/physical/auxiliary/s3-r8-r9-crossover-20261205/comparison.md),
[r9 image/build receipt](../specimens/s3-spool/README.md#iqtel4-sample-epoch-candidate),
and [offline replay](../evidence/offline/s3-r9-epoch-20261205/S3-B/raw-iqs-analysis.md).
Next, record repeated host-send, target-reply, and host-receive times around a
capture to bound target/host clock offset; keep the RF sample aperture and
configured-rate/filter-delay limits explicitly unresolved.

## Initial implementation status — updated 2026-11-30

The 2026-11-29 receiver crossover did not reproduce an earlier E4-positive long-code result: RX 0.1.15/TX 0.1.16, RX 0.1.10/TX 0.1.16, and the exact historical RX 0.1.10/TX 0.1.14 pair were all INCONCLUSIVE under the same bounded `k=11` / +8 comparison. RX 0.1.16 was then built and tested at D=15 with six interleaved source-off/active low-IF pairs: transport was complete and cycle-derived cadence was 13.8–14.4k complex records/s, but no coded frame or calibrated characteristic was established. A matched RX 0.1.17 160 MHz screen then delivered 25.3k/s active cadence versus 13.9k/s at 80 MHz (1.82x), with complete transport but no low-IF frame decode. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc) and [D=15 physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc). At that earlier point both boards reported radio off: Board A RX 0.1.16, AGC restored, 5,952 free heap bytes; Board B TX 0.1.16, shutdown checks passing. Hosted qualification for commit 2949ae5 passed both workflows: [push run 46280570191](https://github.com/techrote/SDR8266/actions/runs/46280570191) and [PR run 46280574880](https://github.com/techrote/SDR8266/actions/runs/46280574880), covering Windows host tests/offline qualification and all four ESP8266 builds. The older positive remains historical evidence and is not upgraded to reproducible reception.

The later gate-window campaign used Board A / COM21 as the source (TX 0.1.18) and Board B / COM24 as the rawburst receiver (0.1.1). It added finite source-gate observation and five separate offset scans, including opposite-sideband and away-from-DC comparisons; see the dated continuation below for individual results and the overall disposition.

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: original A/B pair identified and privately backed up; diagnostic and deterministic serial gates pass; radio-disabled 80 MHz FIR benchmark executed on both. Auxiliary COM12 / Board C passed three source-off 2,048-word CAP20 checks at 115,200 baud on rawburst 0.1.4 (median 71.949 kbit/s end-to-end effective payload rate); a later rawburst 0.1.5 / 460800 trial passed three captures with controlled COM24 30 ms pulses (median 175.304 kbit/s). The 2.4365x historical ratio remains confounded. A matched rawburst 0.1.5 source-off comparison at both baud rates passed all six integrity/off-state checks; median effective payload rates were 71.929 and 175.797 kbit/s, a descriptive 2.444x end-to-end ratio rather than pure UART goodput. | [Initial handover](INITIAL-IMPLEMENTATION.md), [compute test](COMPUTE-PHYSICAL-TEST.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched source-off comparison](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md) |
| #3 RX | PASS for finite IQ_EST capture, paired E4 integrity, fixed-profile decoding through E4 under tested settings, and D=15 low-IF transport/cadence; neither low-IF screen decoded a frame. The independent rawburst path passes static SRAM and bounded CAP20 integrity/recovery. Matched rawburst 0.1.3/0.1.4 80/160 MHz finite DONE-cadence runs passed 25 captures on each of Boards A and C; normalized wall-time ratios were 0.999990 and 1.000000. This qualifies finite request-to-DONE cadence, not the RF sample clock or continuous capture. COM12 previously added three 2,048-word 0.1.4/115200 source-off checks and a separate 0.1.5/460800 three-capture run with controlled COM24 30 ms pulses. The subsequent matched rawburst 0.1.5 source-off comparison held CPU, channel, count and acquisition path fixed while varying UART baud; all six captures passed CRC/count/guard and receiver radio-off checks. Median end-to-end effective payload rates were 71.929 kbit/s at 115200 and 175.797 kbit/s at 460800 (2.444x). The timing includes target capture and host scheduling, not just UART transfer; CAP20 content was not analyzed in that source-off transport comparison. A separate 14-capture COM12/COM24 phase-slope screen passed its predeclared sample-domain gate (minimum coherence 0.99636; group-median slope R² 0.95485), but remains one independent pairing screen with uncalibrated PLL and sample-rate scales. Five separate TX 0.1.18 RX-LO scans completed all scheduled capture/recovery checks; response dispositions are FAIL/PASS/FAIL/FAIL/FAIL. A separate fixed-TX +6 / RX +12,0,−12 screen passed 36/36 capture/recovery checks but is INCONCLUSIVE for symmetric near-DC spread. The 20:07 cross-common-mode screen passed 60/60 acquisition/gate/recovery checks but is scientifically INCONCLUSIVE: one +18 far control failed the 11/12 sign screen; both +6 MADs were elevated while −6 was ambiguous, and +6 median code RMS was much lower. The TX 0.1.19 OOK scan passed 96/96 bounded capture/recovery checks but its preregistered source-correlation criterion was not met (6/12 positive pairs at each +6 setting; 10/12 required). A separate ASK32/ASK63 versus controlled OOK gate-off scan passed 48/48 capture/recovery checks but remained INCONCLUSIVE (9/12 directional blocks; 0.143× control energy variation). Absolute frequency, RF sample-rate calibration, sensitivity, general CF32 demodulation and continuous capture remain open | [RX physical report](RX-PHYSICAL-TEST.md), [matched 80/160 comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json), [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [COM12 460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched COM12 source-off analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [five-scan disposition](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json), [20:07 analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json), [raw-burst investigation](ESPBOOM8266-RAWIQ.md), [specimen](../specimens/rawburst/README.md) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates; scalar float/Q15 FIR cost and numeric equivalence measured on both ESP8266 boards | [DSP receipt](../evidence/dsp/offline-qualification.json), [on-target compute test](COMPUTE-PHYSICAL-TEST.md) |
| #5 TX | PASS for bounded TX 0.1.18 `RAWBURST_WINDOW` build/flash/control: one-shot 30 ms source window, 100 ms independent SDK deadline, live gate-query admission, explicit stop, radio-off and TX PLL-center restoration. All five source-scan schedules also passed their individual completion/recovery checks. TX 0.1.19 target build and Board A status identity pass; symbol/gate telemetry and header-triggered source stop are implemented; the 96-capture OOK run passed bounded stop/recovery checks but source correlation remains INCONCLUSIVE. The follow-up 48-capture ASK-level/OOK control run also passed recovery but found no qualified raw-energy association. This does not qualify absolute RF frequency or output; ASK/APWR codes and PLL settings remain uncalibrated. RF power, spectrum, EIRP and compliance are NOT-RUN | [TX physical report](TX-PHYSICAL-TEST.md), [TX 0.1.18 build](../evidence/build/tx-fixed-2412-0.1.18.json), [image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin), [19:15 scan](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-run.json), [19:17 scan](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json), [19:21 scan](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json), [19:23 scan](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json), [19:25 scan](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) |
| #6 LINK | PASS for deterministic BPSK generation/replay with explicit synthetic error accounting and for the fixed ASK profile/settings already decoded through E4. The new D=15 test establishes a repeatable relative peer contrast only; it yields no decoded digital frame. Arbitrary physical payloads, broader rates, link margin and continuous communication remain INCONCLUSIVE/NOT-RUN | [Campaign tool](../tools/qualify_link_campaign.py), [campaign receipt](../evidence/offline/link-campaign.json), [physical ASK report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [D=15 screen](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [CF32 fixtures and per-frame replay reports](../research/fixtures/link-campaign) |
| #7 WORKBENCH | PASS for recorded replay/DSP, receipt/hash-checked direct CAP20 replay, and finite receiver-only GUI capture; 10 UI-state tests and 337 hosted host tests pass. CAP20 sample-rate assumption and unknown continuity/gaps are explicit; hosted geometry/replay-state qualification passes at 960×700 and 900×580 (plots 944×484 and 884×364), while local qualification also passes at 1180×760. Continuous streaming and screenshot-level visual QA remain NOT-RUN | [Workbench](../tools/workbench.py), [CAP20 loader](../python/sdr8266/rawburst_replay.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json), [RX report](RX-PHYSICAL-TEST.md) |
| #8 COMPARE | PARTIAL: source-linked ESP-SDR receive adaptation was exercised on COM16/COM27. Both delivered gap-free 8-bit complex IQS at 125 ksample/s for 1.5 s (~244 kB/s payload); 250 ksample/s produced gaps and 2–8 Mbaud virtual-COM settings did not raise the framed ceiling. The first opt-in S3 `RX IQSTEL` profile (1,536 telemetry records) failed on COM27 at `esp_wifi_init` with `ESP_ERR_NO_MEM`. The 1,200-record build (SHA-256 `3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`) passed radio initialization but produced no IQS frames or valid telemetry block; its IQSEND status detail was not retained. COM27 was restored app-only to WiDAC and radio-off status reverified. The telemetry-disabled profile delivered 4.5 s of gap-free 8-bit IQS (562,593 pairs, 248.8 kB/s). The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the original V4-pinned safe image and receipt remain unchanged. V3 source attribution is INCONCLUSIVE with no retry. V4 is frozen with source-off and mock gates passing; its physical attempt was BLOCKED before either port opened because COM16 was absent, so there was no source START. Finite CAP20 and sparse-spectrum results are separately recorded. A matched COM12 rawburst 0.1.5 source-off test measured 2.444x median end-to-end payload-rate improvement from 115200 to 460800 baud; this is not pure UART goodput, and its captures were not interpreted; a separate COM12 phase-slope screen is recorded under #3. Two bounded COM12 TX 0.1.18 → S3-A 4-bit/250 kpair/s source-on pilots passed capture and gate integrity. An offline sample-index event-window replay finds all 5/5 source-on window medians above paired gate-off medians in both runs at each of 16 hypothetical first-sample epoch offsets from −5 to +10 ms and for both TX_STARTING and event-specific TG-midpoint onset markers (320/320 paired comparisons); this is a timing sensitivity result rather than an onset-uncertainty bound, and RF, board, serial, power, or host coupling are not distinguished ([event replay](../evidence/offline/s3-source-event-alignment-20261205/event-alignment.md)). The radio-off S3/ESP8266 FIR comparison matched the host oracle and gives workload-specific cycle ratios; calibrated RF, direct ESP8266/S3 memory comparison, and broad DSP/modem performance remain open | [ESP-SDR prior-art survey](../research/esp32s3-sdr-prior-art-20261130.md), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [S3 receive specimen](../specimens/s3-rabbit-hole/README.md), [S3 physical receipts](../evidence/physical/auxiliary/s3-rabbit-hole-20261130), [COM27 IQS results](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json), [COM27 telemetry failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json), [V4 gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json), [matched COM12 baud analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [COM27 1,200-record telemetry attempt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json), [COM27 IQTEL2 FIR failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json), [IQTEL2 build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json), [S3 FIR results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore checks](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [comparison dossier](COMPARATIVE-INVESTIGATION.md), [prior-art survey](PRIOR-ART.md), [ESP8266 compute report](COMPUTE-PHYSICAL-TEST.md), [reference register](REFERENCES.md) |

Issue #5 also has a bounded source-execution follow-up: COM24 / TX 0.1.18 completed three operator-started 30 ms channel-1 source pulses during the COM12 transport trial, with per-capture active-gate, TX-stop and radio-off readbacks passing. RF output and spectrum remain unmeasured; see the [dated TX record](TX-PHYSICAL-TEST.md#com24-bounded-source-pulses-during-com12-transport-trial--2026-11-30) and [source receipts](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

Hosted qualification for current integrated commit [`465379d`](https://github.com/techrote/SDR8266/commit/465379d) passed both `host-windows` and `firmware` jobs in [PR run 46343324681](https://github.com/techrote/SDR8266/actions/runs/46343324681). The firmware job built and qualified the rawburst 160 MHz image and SRAM map; this CI result does not substitute for the physical cadence measurements above. PR #16 remains open as Draft/HOLD.

## Rawburst timing update — 2026-11-30

The preregistered rawburst 0.1.2 full-range cadence scan passed all 24 capture
and shutdown-integrity checks but **FAILED** its relative timing gate (R²
0.967917; the 256- and 512-sample medians both measured 2,541 cycles). Board A
then ran rawburst 0.1.3. Its radio-off host-QPC CCOUNT calibration estimated
80.001407 MHz with R² 0.9999999990 and −7.19 ppm half-fit difference. A new
prospective 25-capture high-count scan on 0.1.3 **PASSED** the finite
1,024–2,048-word cadence gate: 2.00390625 CCOUNT cycles/requested CAP20 word,
R² 0.9999631, identical repeat values, and 0.263% maximum group-median
residual. This is finite capture/DONE scaling; the undocumented RF acquisition
clock and host-delivered sample rate remain unmeasured. Both boards passed
post-run radio-off checks. See the [physical RX report](RX-PHYSICAL-TEST.md#focused-high-count-cap20-cadence--2026-11-30),
[focused preregistration](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json),
[run](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-run.json),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-analysis.json),
and [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json).

## Same-board cadence replication — 2026-11-30 01:16 UTC

The focused rawburst 0.1.3 high-count cadence PASS repeated on Board A / COM21
with a new randomized schedule, using the same Board B / COM24 TX 0.1.18
source. All 25 captures and all 25 source-stop checks passed. The fit exactly
matched the first run (2.00390625 CCOUNT cycles/requested word, R²=0.9999631,
0.263% maximum group-median residual, block-slope CV=0); the minimum nominal
gate-budget margin through DONE was 21.664 ms. This is a same-pair temporal
replication, not a second receiver board. Absolute RF sample rate and exact
source overlap remain INCONCLUSIVE/conditional. See the [repeat analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json),
[preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json)
and [postflight identities](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

The local 2026-11-30 recheck passes the full 355-test host suite and Python
compileall. A fresh PlatformIO 6.2.0 build reproduced the installed rawburst
0.1.3 image byte-for-byte (284,304 bytes; SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`); image
checksum and linked SRAM layout both pass. Re-running the focused analyzer
hash-checked the original 52 artifacts and reproduced its PASS. Hosted
qualification for this branch update remains pending.

## Follow-on progression
The initial campaign identified and privately backed up both boards, qualified their diagnostic serial paths, and installed receive and bounded fixture firmware. RX 0.1.1 was first replicated on both boards using AP fixture 0.1.1; RX 0.1.3/AP fixture 0.1.4 then established longer finite captures on both receiver boards. RX 0.1.4 pairs each 64-result IQ frame with a 16-word E4 frame while preserving the IQ record format. Board A physically delivered 16/16 captures with 128/128 valid paired frames per capture at 9,380.863 IQ results/s and 2,345.216 E4 readings/s; 8/8 source stops were verified. The fixed custom-tone test has since been repeated with both RX specimens: minimum active/max-baseline IQ_EST ratios were 15.370× on Board A and 9.597× / 10.750× on Board B. This is repeatable relative peer response, while tone identity, calibrated sensitivity and E4 gate timing remain inconclusive. TX 0.1.1 also passed 2/2 firmware-observed active-gate ESTOP checks. No calibrated output, spectrum or compliance result exists. AP fixture 0.1.2's GUI session and timeout evidence remains recorded; fixture 0.1.4 adds verified opmode off-state observation and finite session budgets. Issue #8 remains a source-scoped comparison, not a matched architecture benchmark. Same-stimulus RF, compute/memory matching, calibrated output and continuous-audio comparison remain unqualified. Continue receiver characterization, DSP/link improvements and transmission research; preserve failed results and separate measurements from simulations.

Foundation diagnostic 0.1.3 adds an explicit radio-disabled float/Q15 FIR microbenchmark and rejects out-of-range trial counts on-device. Both ESP8266 boards independently measured the same 17-tap, 256-output kernel: median counts were 5,849,224 float / 472,566 Q15 cycles on A and 5,849,222 / 472,566 cycles on B (12.378× cycle ratio), with 0.354 LSB RMS and 0.963 LSB peak difference. See [the physical compute report](COMPUTE-PHYSICAL-TEST.md) and its paired receipts. The boards have been restored to RX IQ_EST 0.1.1 (A) and TX toneburst 0.1.1 (B), with radio-off status reports. This closes an initial embedded arithmetic cost gate; it is not a complete demodulator or ESP8266/ESP32 matched compute result.

## Experimental allocation
Allocation through 18:41 UTC was Board A / COM21 RX IQ_EST 0.1.16 and Board B / COM24 TX 0.1.16, both radio-off; those statuses and full-flash backup manifests are recorded in the linked historical receipts. The RX 0.1.16 D=15 screen delivered 512/1,024-sample low-IF blocks at about 13.8–14.4k records/s with valid transport and at least 7.70× relative active/source-off contrast, but no decoded frame. Earlier rawburst work included a center-RX nine-level fit failure, a fixed +12 pass on one board pairing and a role-reversed failure. Those scans remain separate historical outcomes. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc), [D=15 result](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [raw-burst results](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc), and earlier [RX-LO results](RX-PHYSICAL-TEST.md).

The later TX 0.1.18 window tests used Board A / COM21 as source and Board B / COM24 as rawburst 0.1.1 receiver; each bounded source schedule reported shutdown and PLL-center restoration, and each receiver capture returned radio-off. Four separate seven-offset scans and one six-offset scan completed all scheduled CAP20 and recovery checks. Their response gates are 19:15 **FAIL** (minimum coherence 0.998695; monotonic medians; R²=0.9490436), 19:17 **PASS** (0.9991074; monotonic medians; R²=0.9874818), 19:21 **FAIL** (0.9940574; group medians strictly monotonic increasing, but one TX +6 capture slope is sign-inconsistent at +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775), 19:23 opposite-sideband **FAIL** (minimum coherence 0.7800703, nonmonotonic medians, R²=0.3639067), and 19:25 away-from-DC **FAIL** (minimum coherence 0.9995202, one −9/−6 median inversion, R²=0.9266436). Do not pool scans. Because only one of five predeclared response gates passes, controlled-setting response as repeatable behavior is **INCONCLUSIVE**. The 30 ms window and live gate readback improve source-control evidence; they do not timestamp the internal raw-sample trigger. The 40 MS/s replay rate and requested PLL values are uncalibrated, so no absolute RF-frequency or output claim follows. The five exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) and [19:25](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) analysis receipts are retained separately. Both original full-flash backups remain private and manifest-verified.

## 2026-11-29 continuation — RX LO offset attribution

The rawburst 0.1.1 receiver-control build passed the pinned target build and linked SRAM-map gate. Its fixed-RX-LO scan completed 14/14 integrity-checked captures at Board A RX +12 and Board B TX −12..+6. The preregistered phase-slope gate passes narrowly (minimum coherence 0.99397, monotonic medians, R² 0.95366). This improves evidence that the finite raw-I/Q path responds to controlled requested source settings while avoiding the earlier near-DC region. Neither PLL request has physical readback, TX gate state is unknown at the instantaneous capture, and the replay rate remains assumed; no absolute RF or receiver performance limit is established. Board A was restored to RX 0.1.16 and Board B remains TX 0.1.16; both freshly report radio off. Next work should separate sample-clock / tone frequency calibration from short-record phase estimates, retain the new RX-offset specimen, and continue independent computational SDR, workbench, and comparative issues. Receipts and scope are in the [RX result](RX-PHYSICAL-TEST.md#rx-lo-offset-scan-result--2026-11-29-1820-1824-utc).

## 2026-11-29 continuation — TX 0.1.18 gate window and five-scan RX-LO result

The 0.1.17 admission probe failed closed before CAP20: gate-query RTT 4,461 µs left a conservative 2,239 µs at host reply versus the 2,500 µs minimum; receiver/source radio-off and PLL-center recovery checks passed. TX 0.1.18 was then built as a 289,728-byte image with SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`. It adds an explicitly started one-shot 30 ms rawburst source gate and separate 100 ms SDK deadline, plus the read-only gate query. A single 2,048-sample / 5,120-byte CAP20 transfer passed its integrity and shutdown checks; 4.025 ms query RTT left 23,307 µs conservative margin at reply and the host issued CAP20 0.0303 ms later. The measured 68.669 kbit/s includes target capture, framing and host scheduling. See [TX physical evidence](TX-PHYSICAL-TEST.md), [build receipt](../evidence/build/tx-fixed-2412-0.1.18.json), [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and exact [firmware image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

Three 14-capture RX-LO scans used source TX offsets −12, −9, −6, −3, 0, +3 and +6 twice each with rawburst RX offset +12. A fourth opposite-sideband scan requested RX −12 and TX −6..+12 twice each; a fifth away-from-DC scan returned to RX +12 and TX −12..+3. All 68 captures passed their individual transport and recovery checks, including gate admission and bounded source shutdown. Independent analyses give: 19:15 **FAIL** (minimum coherence 0.998695, monotonic medians, R²=0.9490436); 19:17 **PASS** (0.9991074, monotonic medians, R²=0.9874818); 19:21 **FAIL** (0.9940574, group medians strictly monotonic increasing, but one TX +6 capture is sign-inconsistent: +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775); 19:23 **FAIL** (0.7800703, nonmonotonic medians, R²=0.3639067); 19:25 **FAIL** (0.9995202, one −9/−6 median inversion, R²=0.9266436). The near-DC endpoints are candidate contributors to instability, not a verified cause: the away-from-DC scan also missed the full fit gate. The exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23 opposite-sideband](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json), and [19:25 away-from-DC](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) receipts remain separate. Do not pool the captures; repeatable controlled-setting response is **INCONCLUSIVE**. Earlier role-reversed failure remains independent evidence.

## 2026-11-29 continuation — fixed-TX receiver-offset spread comparison

The planned comparison fixed TX at requested +6 and ran 12 balanced RX setting blocks at +12, 0 and −12. All 36 2,048-sample CAP20 captures passed payload/hash/recovery checks; each TX schedule shut down and restored its center, and each receiver returned radio-off with the center-restore command state recorded. The RX firmware does not read back the physical PLL. The [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run receipt](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) keep this comparison separate from the prior five scans.

The near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control had phase-slope sign dominance 12/12 and MAD 1.8181e−5 cycles/sample. Relative −6 had MAD 0.4186× far, zero reversals and greater deviation in 2/12 blocks; relative +6 had MAD 21.618× far, four reversals and greater deviation in 11/12 blocks. Overall minimum coherence was 0.9041. The observed asymmetry does not support a symmetric near-DC effect. The rate and PLL requests remain uncalibrated; no absolute frequency, bandwidth, sensitivity or general receiver claim follows. Preserve separate DSP, workbench and comparison tasks; any later RF claim needs calibrated timing or independent measurement.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.

## Mirrored gain-order qualification — 2026-11-29

The latest physical screen reverses the previous AGC-first sequence on the two identified ESP8266 boards: fixed/AGC/AGC/fixed, profile 0, `k=11`, 16× E4 decimation. E4 recovered the exact frame in 2/2 fixed-gain captures and 0/2 AGC captures. Two AGC radio-off baselines and one AGC active capture contain partial candidates and remain INCONCLUSIVE; this strengthens the observation that fixed gain may help this detector, but does not isolate gain from ambient RF or qualify AGC generally. All eight captures and replays passed integrity, and all four TX schedules and final off-state checks passed. Details: [physical report](TX-PHYSICAL-TEST.md#mirrored-receiver-gain-order--2026-11-29-05160517-utc), [runner](../tools/run_ask_gain_mirrored_screen.ps1), [aggregate evidence](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json).

The paired CF32/E4 analyzer verifies capture and sidecar hashes, then applies the independent E4 timing estimate to CF32 and E4 symbol interiors. Output rates are about 1,115 CF32 samples/s and 279 E4 readings/s with 4:1 index pairing. The two E4-positive fixed-gain captures show strong E4 mark/space separation (in-sample d-prime 3.43 and 4.47), while CF32 magnitude remains weak/inconsistent and paired-off DC removal yields no CRC-valid frame. An exploratory complex-vector measurement passes its synthetic rotated-ASK positive control but gives only 55% and 62.5% in-sample accuracy on the two fixed physical captures; the fitted phases differ by 125.34°, and matched radio-off projections give 50%. The complete [analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json) and method are in the [RX report](RX-PHYSICAL-TEST.md#paired-cf32-and-e4-estimator-analysis--2026-11-29). No phase-aware decoder change is justified. Next: reconstruct the upstream IQ_EST producer and E4 calibration/register semantics against the pinned firmware, then decide whether a new RX experiment is justified by a specific, falsifiable mechanism.

## Latest hosted qualification — 2026-11-28

Commit `018648339a046d3e938a092a0f18d37220509be0` passed both hosted workflow jobs: Windows host/offline qualification and all four ESP8266 firmware builds with image validation. See [Actions run 46186631141](https://github.com/techrote/SDR8266/actions/runs/46186631141), the [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093). The two downloadable artifacts expire 2026-12-28; checked-in firmware images and exact hashes are retained under `dist/`.

## Offline framed-link continuation — 2026-11-28

Issue #6 now has a deterministic BPSK CF32 capture/replay implementation on commit [a0ce444](https://github.com/techrote/SDR8266/commit/a0ce444328cdf1e8f4de44483841ff3a42a8384a). It validates frame sync, sequence and CRC, applies bounded constant-CFO correction, and reports bit-error denominators separately from unavailable payload bits. The 99-byte synthetic fixture passes CRC and 792/792 bits; the preamble-in-payload fixture passes CRC and 48/48 bits at 360 Hz injected CFO. Timing recovery is integer-sample only. The preamble-only CFO estimate reported here was superseded by the CRC-valid full-frame refinement documented in the 13:30 UTC continuation. Repository virtual-environment qualification passes 108 tests and offline replay; both hosted jobs pass on [push run 46149004896](https://github.com/techrote/SDR8266/actions/runs/46149004896) and [PR run 46149010093](https://github.com/techrote/SDR8266/actions/runs/46149010093). This does not qualify physical framed communication: Issue #6's A/B data link remains NOT-RUN.

## Campaign status through 2026-11-28 10:52 UTC

The latest receiver screen ran RX 0.1.4 on Board A with the owned standard-Wi-Fi AP beacon on Board B. Four source-off/on pairs were interleaved at receiver channels 13 and 1. The accepted 16 captures contain 2,048 valid paired IQ/E4 frames (65,536 IQ results and 16,384 sparse E4 readings), with no CRC errors, sequence gaps, or unverified AP stops. Cadence measured 8,528 cycles/IQ result (9,380.863 IQ results/s) and 2,345.216 E4 readings/s. The reproducible 90–110 ms log-E4 autocorrelation screen found the active peak exceeded baseline in only 2/4 pairs per channel; response/selectivity remains INCONCLUSIVE. The earlier split-terminal-marker attempt remains retained as a failure/inconclusive record.

The latest fixed-profile TX 0.1.1 comparison passed all six captures and three source-stop checks, measuring 19.702× minimum active/max-baseline estimator RMS (25.890 dB relative) at channel 1 / 2412 MHz. This is a functional relative observation from a peer estimator, not a power/spectrum measurement. Active-gate ESTOP passed 2/2 firmware-reported checks. After the RX 0.1.4 screen, Board B was restored from the bounded AP fixture to TX 0.1.1; read-only probes report Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A receipt](../evidence/physical/rx/board-a-final-after-e4-rx014-20261128T1033Z.json), [Board B receipt](../evidence/physical/tx/board-b-final-after-ap-e4-tx011-20261128T1033Z.json).

An additional bounded 2412 MHz TX comparison then used Board A RX 0.1.4 so the new sparse E4 stream could be evaluated during the existing four-burst profile. All six captures and 3/3 firmware-observed source stops passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios ranged from 77.972× to 179.223×; 1 ms E4 windows produced one 65.0–66.9 ms segment per active capture and did not resolve the four 10 ms gates or gaps. This derived relative E4 trace is uncalibrated and leaves physical pulse timing INCONCLUSIVE. Final probes again confirm Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json).

Latest native verification: 79 host tests pass, Python compileall and `git diff --check` pass. Hosted Windows checks and all four ESP8266 firmware builds, image receipt validation and artifact upload passed on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854). TX 0.1.1 remains installed and radio-off. Keep Issues #3 and #5 open for improved controlled receiver response and independent RF measurement; Issue #6's physical framed data link remains NOT-RUN.

### Role-reversed RX/TX repeat — 11:11 UTC

After the Board A receiver test, the boards were deliberately role-reversed: Board A / COM21 TX 0.1.1 and Board B / COM24 RX 0.1.4. Two identical three-pair interleaved tests ran at 2412 MHz within the authorized low-power 2.4 GHz ISM scope. All 12 captures validated (4,096 IQ and 1,024 E4 results each), with zero CRC errors, gaps or estimated drops; source-stop/readback checks passed 6/6. Board B produced 9.597× and 10.750× minimum active/max-baseline IQ_EST RMS contrasts. The earlier Board A RX 0.1.4 comparison measured 15.370×. These results show relative peer-estimator response on both receivers but do not identify the signal independently, calibrate sensitivity or isolate gain/AGC.

The E4 envelope did not repeat: one of the first three active records split into four unequal segments while its peers did not; all three repeated records showed one 66.0–66.9 ms segment. Physical four-gate timing remains INCONCLUSIVE. Final probes confirm the original assignments restored, radio off on both: [Board A RX 0.1.4](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B TX 0.1.1](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). The two comparison and analysis receipts are linked from the [TX report](TX-PHYSICAL-TEST.md).

Controller role-reversal support passes 79 native tests; Python compileall, `git diff --check`, hosted Windows tests and all four ESP8266 firmware builds pass. Hosted run [46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854) qualified commit `27ce9db`. No ESP32 board or repository was used for these radio tests.

### Short-window receiver timing test — 11:26 UTC

To observe the full programmed pattern within the nominal TX timer interval, the host controller gained a configurable but bounded `--samples` argument; its original 4,096-result default remains unchanged. A 768-result pilot measured 22.954 ms. The 2,560-result follow-up measured 76.512 ms at 33,458.804 IQ_EST results/s. Three interleaved Board A RX 0.1.4 / Board B TX 0.1.1 pairs at 2412 MHz produced a 22.100× minimum active/max-baseline contrast. All six IQ/E4 captures passed integrity and source stops passed 3/3.

The one-millisecond E4 analysis still reports a single 65.992–66.948 ms above-baseline segment per active capture, not four distinct gates; burst timing remains INCONCLUSIVE. Final Board A RX and Board B TX probes again passed with radio off. The implementation and evidence are linked from the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval). The local suite passes 80 host tests; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted Windows and all four ESP8266 builds on [run 46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).


## Balanced channel and CFO continuation — 2026-11-28 13:30 UTC

A bounded 13-channel receiver screen used Board A / COM21 with RX IQ_EST 0.1.4 and Board B / COM24 with fixed toneburst 0.1.1 at channel 1 / 2412 MHz. Receiver order was 1,13,2,12,3,11,4,10,5,9,6,8,7 then its exact reverse. All 52 IQ/E4 captures passed integrity checks, all 26 source stops passed, and both boards passed final radio-off probes. The conservative relative IQ_EST ratio was 27.549× on source channel 1 and 4.081× on the strongest off-channel stratum, channel 5. This is PRELIMINARY_ON_CHANNEL_EXCESS; channel selectivity and bandwidth remain INCONCLUSIVE because channel response varied between passes and gain/AGC plus ambient RF were uncontrolled. The detailed table, receipts and runner are in the [TX physical report](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen).

Issue #6 synthetic CFO evidence was improved on commit 7183871: after CRC-valid decoding, the decoder refines the phase slope over the full frame. The 0.4 Hz synthetic fixture now estimates 0.401100349 Hz; the 360 Hz preamble-in-payload fixture estimates 359.999223 Hz. Both have valid CRC and zero compared-bit errors. This is host-generated CF32 evidence only; physical framed ESP8266 communication remains NOT-RUN. The current campaign commit 191fb90 passed the native suite (112 tests), offline qualification and both hosted CI workflows: [push run 46151377932](https://github.com/techrote/SDR8266/actions/runs/46151377932) and [PR run 46151382526](https://github.com/techrote/SDR8266/actions/runs/46151382526). PR #9 remains Draft/HOLD.

## Focused receiver-channel continuation — 2026-11-28 13:55 UTC

A balanced repeat on channels 1, 5 and 11 added four active/off pairs per channel against the fixed Board B 2412 MHz tone. Board A's conservative IQ_EST ratios were 14.813×, 2.925× and 1.295× respectively. Channel 5's excess repeated in all four pairs; channel 11 remained below the conservative 2× threshold. All 24 captures and 12 bounded source stops passed; post-test status reports both ESP8266 radios off. The analyzer outputs are [channel 1 vs 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) and [channel 1 vs 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json), with method and limitations in the [TX report](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11). These results strengthen a relative source-channel-excess observation; calibrated receiver selectivity remains INCONCLUSIVE. The [PowerShell runner](../tools/run_tx_focus_channel_screen.ps1) was checked in preflight-only mode.

## Current-session radio recheck — 2026-11-28 14:51–14:53 UTC

COM21 and COM24 returned as CH340 devices and were confirmed over their live protocols as the two ESP8266EX boards; COM23 remained untouched. Board A RX IQ_EST 0.1.4 and Board B fixed TX toneburst 0.1.1 passed preflight radio-off checks. One channel-1 pair measured 24.410× relative IQ_EST RMS contrast. A separate three-pair repeat measured 23.855×, 20.225× and 24.407×, with a conservative 20.225× minimum-active / maximum-baseline ratio. All six captures and all three bounded source stops passed; both boards again reported radio off. Raw evidence and limitations are in the [RX report](RX-PHYSICAL-TEST.md) and [TX report](TX-PHYSICAL-TEST.md). This strengthens only the fixed-configuration relative response result; calibration and selectivity gates remain open.
Offline analysis of the three active CF32 captures found strongest IQ_EST bins at 7.548–7.621 kHz, while the three baselines peaked at DC or −8.17 Hz. This is a source-correlated baseband feature, not an independently classified RF tone or calibrated frequency measurement.

## Independent DSP oracle and impairment qualification — 2026-11-28 15:06 UTC

The host DSP lane now generates its own analytic AM, NFM, USB, LSB and keyed-CW sources, then checks eight input scenarios per mode. All 23 applicable recovery gates passed correlation ≥0.98 and gain-fitted SNR ≥20 dB. The report retains clipping, 3 rad phase-jump and 64-sample gap cases as measurements, and scopes whole-record mean subtraction out of AM/NFM recovery because it removes wanted coherent carrier energy at zero IF. The [DSP report](DSP-QUALIFICATION.md), [machine receipt](../evidence/dsp/impairment-qualification.json), deterministic CF32/WAV outputs, [runner](../tools/qualify_dsp_impairments.py) and tests are checked in; CI now regenerates and uploads the outputs. No physical RF or board was used by this DSP qualification.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## RX/TX 0.1.8 qualification update — 2026-11-28

The full Windows host suite passes 139 tests, Python compileall passes, and diff checks pass. RX 0.1.8 and TX 0.1.8 rebuild with the pinned PlatformIO ESP8266 platform 4.2.1 and Arduino core 3.1.2. RAM use is 81.4% for RX and 37.3% for TX; flash use is 26.6% and 26.4%. The [build receipts](../evidence/build) include image SHA-256 identities.

The latest two-board identity check confirms ESP8266EX / 4 MiB devices on COM21 and COM24, with RX 0.1.8 on A, fixed TX 0.1.8 on B, and both radios off. Fixed-gain and OOK physical frame reception remain INCONCLUSIVE; the detailed limits and captures are in the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc). PR #9 remains Draft/HOLD.

## Fresh two-board radio qualification — 2026-11-28 21:42–21:59 UTC

COM21 and COM24 re-enumerated as the two target CH340 bridges. Protocol identity confirms Board A ESP8266EX / RX IQ_EST 0.1.9 and Board B ESP8266EX / fixed TX 0.1.12; both are 4 MiB / 80 MHz. A fresh three-pair 10101010 pilot confirmed all framing and stop checks but was reclassified **INCONCLUSIVE** under the tightened requirement that one measurement path pass every pair (E4 2/3; CF32 magnitude 1/3). The new phase-invariant complex-vector analysis is exploratory and has no qualified threshold.

A separate k=10, decimation-1 bounded-toneburst screen confirmed the ordinary RX capture path and measured 38.794× minimum active / maximum radio-off IQ_EST RMS contrast. The strongest active DFT bins were +8.54–8.69 kHz while baselines peaked at DC; the active cadence varied 24.745–24.791 kresults/s and baseline cadence 25.999–26.819 kresults/s, so this frequency is not a calibrated CFO. All 6 captures passed 128/128 transport frames; transmitter shutdown checks and post-test radio-off probes passed. Raw-linked results and limits are in the [TX physical report](TX-PHYSICAL-TEST.md#k10-decimation-1-complex-response-screen--2026-11-28-21512159-utc).

The receive-only firmware accepts decimation 1 through RX CAPTURE; only RX CAPTURE_DECIMATED limits values to 4 or 16. RX 0.1.10 fractional-PLL control has been physically exercised at −4, +4 and +8 units on the identified ESP8266 boards. The earlier TX 0.1.14 long-code experiment passed the E4 code detector in 2/5 `k=12` pairs; a separate `k=11` repeat passed 3/3 for the known code. The later fixed 40-bit ASK frame decoded through E4 in 3/3 pairs at `k=11`, 3/3 at `k=10` in the original board roles, and 3/3 after reversing roles; all nine radio-off baselines were negative. Complex-I/Q magnitude did not decode. This supports a repeatable relative E4 result for one fixed frame, while broader receiver performance and the digital link remain limited. The 500-trial synthetic E4 gate screens are not calibrated noise models. Board A RX and Board B TX are restored, identified ESP8266EX / 4 MiB devices with both radios off; current receipts and limitations are in the [implementation handover](INITIAL-IMPLEMENTATION.md#fixed-ask-frame-continuation--2026-11-29) and [TX report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). PR #9 stays merged; continuation PR #16 remains Draft/HOLD.

## RX second-order routine audit — 2026-11-29

The RX 0.1.11 raw-register manifests and offline replay receipts hash the exact committed sidecar bytes; all four replays pass integrity, with both active E4 decodes and both negative radio-off controls preserved. The 218-test host suite and compileall passed, and hosted run `46261066524` passed the Windows/offline host and all four ESP8266 firmware-build jobs. Static inspection of the exact default SDK archive places `ram_rxiq_get_mis` in PHY table slot 18; the SDK's `ram_rxiq_cover_mg_mp` calls that slot at object offsets `0x1ff0` / `0x1ff6`. A read-only 64 KiB ROM dump from Board A / COM21 matches the pinned `ESP8266EX` ROM map and shows the parallel `rom_rxiq_cover_mg_mp` helper loading and calling slot 18 at `0x40008c0f` / `0x40008c15`; both sites supply a two-byte output buffer. Board A returned to RX 0.1.11, radio off, AGC restored; Board B remains TX 0.1.16, radio off. This resolves two helper call sites but not their application reachability, argument meanings or a safe way to capture outputs. The raw MMIO zeros remain uninterpreted. See the [audit note](../research/ram-rxiq-get-mis-audit.md), [receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json) and [RX report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

## IQ_EST mode comparison continuation — 2026-11-29

RX 0.1.12 adds the upstream IQ_EST mode-1 setting and reports it in firmware identity/capture metadata. Five controlled profile-0 captures per mode were run on ESP8266 Board A against the owned ESP8266 Board B ASK source at channel 1 / 2412 MHz. E4 decoded 5/5 active frames under both modes; CF32 magnitude decoded 0/5 under either. Mode 1's post-hoc known-bit statistic was closer to separation on average, but remained near chance and did not become CRC-valid decoding. The paired [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) therefore classifies mode-1 benefit as **INCONCLUSIVE**, not as an SNR result. Board A was returned to RX 0.1.11. Continue with upstream IQ_EST producer/E4 call-path analysis before changing embedded DSP; retain RX 0.1.12 as an independently buildable test specimen.

## Direct low-IF reconstruction continuation — 2026-11-29

RX 0.1.13–0.1.15 added an experimental direct estimator/NCO/CIC capture path. RX 0.1.13's first 100 kHz / D=256 fixed-frame decode was later invalidated when review exposed CIC accumulator wrap. The corrected RX 0.1.15 bounded CIC passes the independent wide-integer arithmetic oracle, but physical reception remains **INCONCLUSIVE**: 0/2 exact decodes with fixed gain and 0/2 with AGC at 100 kHz / D=256; the matched 50 kHz and RX 0.1.14 runs also decoded 0/2. Delivered cadence at D=256 was about 983 complex estimator records/s. The separate legacy IQ_EST/E4 route passed a two-pair control. The full trial table, source schedules, artifacts and limitations are in the [RX report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29). Board A was restored to RX 0.1.11 and Board B remains TX 0.1.16; fresh probes confirm both ESP8266 radios off ([A](../evidence/physical/rx/board-a-post-rx0111-restore-20261129T141340Z.json), [B](../evidence/physical/tx/board-b-status-after-lowif-20261129T141340Z.json)).

The deterministic host model now decodes profile 0 through the bounded fixed-point/NCO/CIC path across cycle-counter wrap; its 40 kHz residual-IF negative control does not decode. A hash-verified spectral comparison finds 92.3% of model magnitude energy below one symbol rate, versus a 10.9% median in four active physical captures and 13.6% in paired radio-off captures. Above four symbol rates, the median fractions are 1.2% in the model, 64.6% active and 57.7% radio-off. Active low-band changes are not directionally consistent and the high-band metric is descriptive with four pairs only. See the [comparison receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json). Commit [e077f36](https://github.com/techrote/SDR8266/commit/e077f36216a28b396a6ffcd3f8b22750c714d734) passes both hosted jobs ([push 46274742373](https://github.com/techrote/SDR8266/actions/runs/46274742373), [PR 46274747362](https://github.com/techrote/SDR8266/actions/runs/46274747362)). This suggests that another physical trial should have independent timing and a prespecified low-band envelope discriminator; the current spectra do not explain the physical miss. Preserve the established E4 frame as a separate path and continue offline DSP, workbench and comparative issue work independently.

## SP8ESA IQLIF arithmetic reconstruction — 2026-11-29

The pinned SP8ESA receive loop was reimplemented as an independent host-only arithmetic specimen in [`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py). It models signed estimator-register conversion, the Q8 DC tracker, cycle-counter lookup-table NCO, second-order modulo-u32 CIC, normalization and int16 saturation. A direct wide-integer triangular-FIR oracle checks the CIC independently; synthetic ±4 kHz residual tones pass across cycle-counter wrap and the DC-only tail falls below three output counts. See the [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json) and [test module](../tests/test_sp8esa_iqlif_reference.py).

This is **DERIVED/SIMULATED**, not a physical receiver result. It does not reproduce the ROM estimator, analog front end, estimator noise, variable cadence or UART timing. RX 0.1.16 now accepts D=15; Board A produced 13.8–14.4k cycle-derived complex records/s over two finite screen lengths, with complete framing and at least 7.70× source-active/source-off RMS contrast. No low-IF coded frame decoded. The local matched 160 MHz image delivered 25.3k/s versus 13.9k/s at 80 MHz (1.82×), still below the upstream 36k/s report; the upstream implementation and measurement path differ. Next measure the IF/CIC response with a predeclared tone sweep, and independently inspect the finite raw-I/Q snapshot path before retrying coded reception. The [D=15 capture record](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) and [clock comparison](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) document the physical boundaries.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

A separate, preregistered five-condition scan completed 60/60 CAP20 capture/hash/recovery checks, with live gate admission, TX shutdown/offset-center restoration, and receiver radio-off checks passing. Every conservative gate-margin lower bound at host reply exceeded 2.5 ms (range 22.656–23.581 ms). Its analysis is scientifically **INCONCLUSIVE**: TX +12/RX −6 at relative +18 had 9/12 positive dominant signs against the 11/12 requirement. Both +6 groups had elevated matched-control MAD (49.50× and 13.01×), while the −6 group was ambiguous (1.11×, 6/12 block wins). The +6 groups' centered relative code RMS medians were about 0.026 versus about 0.22 for −6 and +18, consistent with weak-record instability as a possible confound. RX PLL has no hardware readback; requested units and 40 MS/s are uncalibrated. See the [RX report](RX-PHYSICAL-TEST.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc) and [EVIDENCE.md](EVIDENCE.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc).

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC

The post-hoc [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json) rechecks the same 60 payloads and is **DERIVED-DESCRIPTIVE**, not a new physical result. Multi-lag estimates show noisy near-zero +6 behavior but stable control medians from lag 8 onward; the 2,048-point FFT cannot resolve the nominal +6 setting, and the +6/−6 peak bins do not establish phase direction. A clean signed-10-bit synthetic tone at matched relative RMS remains stable, so low RMS alone is insufficient as an explanation. Continue with a preregistered balanced ASK/OOK pattern, interleaved TX-on/level-zero windows and a far-offset control, scored by fixed pattern correlation or an alternate estimator. Physical RF interpretation stays **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:33–20:40 UTC

The [preregistered plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) record 96/96 CAP20 payload captures and 48 paired observations. All framing/hash, source gate/symbol/ASK63, source-stop, receiver radio-off and requested center-restore checks passed: bounded finite acquisition/recovery is **PASS**. RX PLL center is not hardware-read back.

The corrected [analysis](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for source correlation. The preregistered paired centered-RMS metric required at least 10/12 positive deltas at both requested +6 conditions; each achieved 6/12. No +6 source response is established. Secondary DC/raw-power measures are mixed; the far +18 DC change was positive in 10/12, but is not evidence for a +6 response. Supplied 40 MS/s and requested offsets are uncalibrated. The 4,472-cycle trigger-to-DONE figure is CPU accounting (55.9 μs at 80 MHz), not acquisition time. Mean DATA-header-to-full-stop-callback completion was 259.206 ms, with 5–7 frame bits reported started; this is not an RF-off timestamp, and emission may continue while receiver shutdown proceeds. Subsequent host instrumentation separates STOP command-write, TX_STOPPED acknowledgement and callback completion for future captures; it does not change this run's records.

Board A's [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json) reports TX 0.1.19/radio off and shutdown checks passing. The build artifacts are indexed in the [RX report](RX-PHYSICAL-TEST.md#tx-0119-one-symbol-ook-source-correlation-scan--2026-11-29-2033-2040-utc); firmware identity is also recorded in the [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), [image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), and checksum manifests ([image](../dist/tx-0.1.19/SHA256SUMS.txt), [distribution](../dist/SHA256SUMS.txt)). This scan does not establish calibrated RF frequency/amplitude, receiver sensitivity or bandwidth, or continuous acquisition.

## ASK-level rawburst follow-up — 2026-11-29 20:57–21:07 UTC

The initial runner's receiver-only control path timed out on the receiver `INFO` response before CAP20, so its [run](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) is retained as **INCOMPLETE**. Its 24 ASK source captures passed; its 24 receiver-only controls produced no payload. The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) replaced that path with explicitly started OOK gate-off controls. All 48 captures passed payload/hash/source-state/stop/recovery checks, and the [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) remains **INCONCLUSIVE**: 9/12 ASK-level deltas had one sign, but median absolute delta was only 0.143× paired OOK gate-off variation. No ASK-level response is established by this raw-RMS metric.

The next issue #3 hardware direction should use an alternate validated receiver observable, such as the existing scalar E4 path, rather than repeating this metric. Continue independent issue #4 DSP and issue #7 replay/workbench work while that receiver path is assessed. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) confirms Board A TX 0.1.19 and Board B rawburst RX 0.1.1 are radio-off; PLL and sample-rate calibration remain outstanding.

## E4 fixed-frame repeatability check — 2026-11-29 21:17–21:26 UTC

Three current, bounded reversed-role comparisons (Board B TX → Board A RX) each completed all fixed TX frames and passed capture integrity and stop checks, but each produced 0/3 E4 CRC-valid decodes. The last used RX 0.1.10 / TX 0.1.16, matching the earlier 3/3 E4 session; current failure after earlier success establishes poor across-session repeatability, not a firmware regression or calibrated receiver failure. Current final firmware is Board A RX 0.1.10 and Board B TX 0.1.16; both radios are off. The [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json) preserves the preregistrations, runs, offline analyses, historical reference and final status.

Do not pool these sessions. Next, keep issue #3 scoped to diagnosing E4/rawburst repeatability with capture timing, board placement and environmental conditions recorded together; continue issue #4 host DSP and issue #7 replay/workbench tasks independently. Requested carrier/PLL values, ASK/APWR scale and estimator codes remain uncalibrated.

## Randomized three-profile E4 discriminator — 2026-11-29 22:10–22:18 UTC

The new [preregistered matrix](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) completed nine balanced low-power fixed-profile source schedules and 18 matched finite captures. All capture hashes/framing/replays and bounded TX shutdown checks passed. E4 decoded 9/9 active fixed frames (3/3 for each of three immutable profiles); all nine radio-off controls and all nine CF32 magnitude decodes were negative. The separate [replay analysis](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) verifies the result from retained data.

This is a PASS for the exact within-session E4 matrix, not a resolution of the preceding 0/3 same-firmware session; across-session repeatability remains **INCONCLUSIVE**. Issue #3 should now record placement, orientation and session timing alongside any repeat before diagnosing receiver firmware. Issue #6 has one bounded fixed-frame link matrix but no general payload or continuous-link qualification. Both ESP8266 radios were reidentified off at completion ([A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json), [B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json)).

## Independent receiver-board cadence replication — 2026-11-30 01:45 UTC

Board C / COM12 was identified as ESP8266EX / 4 MiB / 26 MHz crystal / CH340,
then flashed with verified rawburst 0.1.3. The prospective randomized 25-
capture experiment used Board B / COM24 as the same bounded low-power channel-1
source. All captures, integrity guards, 25 TX_STOPPED checks and receiver
radio-off checks passed. The preregistered slope was 2.00390625 CCOUNT cycles
per requested word (R²=0.9999631), exactly matching the two independent Board
A scans and their per-count medians.

A radio-off Board C CCOUNT calibration estimated 80.001892 MHz (101/101
samples, R²=0.9999999993, −12.76 ppm half-fit difference), 6.06 ppm above the
Board A calibration. This calibrates the CPU counter, not the RF sample clock.
The nominal source budget passed conditionally; direct gate state at the actual
capture instant and host/USB queue delay remain unavailable. Absolute RF
sample rate remains **INCONCLUSIVE**. COM12 was restored to verified TX 0.1.16;
fresh status probes confirm Boards A, B and C are radio-off. See the [RX
physical report](RX-PHYSICAL-TEST.md#independent-rawburst-receiver-board-replication--2026-11-30-0145-utc),
[analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
and [restoration receipt](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json).

## Matched rawburst 80/160 MHz cadence replication — 2026-11-30

The preregistered 160 MHz profile passed on Board C and Board A with all 25
captures and 25 bounded-source stop checks passing on each. The measured
cycles/requested-word slope doubled from 2.00390625 to 4.0078125, while
independently calibrated 160/80 wall-time ratios were 1.000000 and 0.999990.
The predeclared finite DONE wall-clock cadence gate passed on both units.
This does not identify the RF sample rate; continuous capture and calibrated
RF limits remain open. Board A was restored to rawburst 0.1.3 / 80 MHz, Board C
retains rawburst 0.1.4 / 160 MHz, and Board B's TX source reports radio and
gate off. The full evidence is in the [RX physical report](RX-PHYSICAL-TEST.md#matched-80160-mhz-finite-done-cadence-experiment--2026-11-30),
[Board A comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
and [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json).

## Auxiliary ESP32-S3 receive exploration — 2026-11-30

The two owner-confirmed S3 boards ran the pinned ESP-SDR receive path with
radio-off startup and bounded operator-triggered captures. Gap-free USB IQS
was measured at 8-bit complex / 125 ksample/s on both; 250 ksample/s produced
gaps and higher virtual-COM baud settings did not raise the ~251 kB/s framed
ceiling. CAP20 and sparse-spectrum modes are distinct products. Both boards
were restored to the known WiDAC application with radio uninitialized. See
the [comparative record](COMPARATIVE-INVESTIGATION.md#esp32-s3-receive-and-native-usb-transport--2026-11-30)
and [specimen journal](../research/esp32s3-sdr-rabbit-holes-20261130.md).

The first preregistered COM16/COM24 cross-family attempt was **ABORTED BEFORE
TX**: the source-off CAP20 passed integrity, but command-to-`RXACTIVE` took
59.9897 ms against the 20 ms admission gate and the 30 ms source window. No TX
started and no paired source-on trial was collected; same-stimulus RF response
remains **NOT-RUN**. COM24 ended radio/gate off and COM16 passed app-only
restoration to the radio-uninitialized WiDAC image. The next step is a no-RF
investigation of RX initialization/admission latency; keep the existing gate
and write a new preregistration before another source-on attempt. See the
[final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
and [raw payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin).

## Corrected specimen inventory and cross-family timing follow-up — 2026-11-30

The current inventory is **three ESP8266 boards (COM21, COM24, COM12), two
ESP32-S3 boards (COM16, COM27), and one separate RP2040/ESP8285N08 hybrid**.
COM27 is the second S3; the Pico hybrid is not an ESP32-S3. Port numbers are
current locators and are rechecked independently before hardware operations.

At the initial cross-family probe, Board C / COM12 was identified read-only
as ESP8266EX / 4 MiB with reported rawburst 0.1.4 at 160 MHz and radio off;
the installed flash bytes were not read/hash-verified at that time. The later
matched COM12 transport comparison installed rawburst 0.1.5 and finished at
460800 baud with radio off (see the dated comparison section below). A separate
archived Board A IQ_EST analysis added CCOUNT
cadence distribution detail without treating sparse outliers as RF sample
loss. The COM12 identity receipt and cadence analysis are indexed in
[EVIDENCE.md](EVIDENCE.md).

COM27 independently repeated COM16's bounded source-off 8-bit / 125 ksample/s
IQS stream. Framing, CRCs and sample indices were continuous, but 815/1,098
host frame-completion gaps were shorter than a nominal frame span. The COM16
source-off capture had the same pattern (818/1,098). Therefore host frame
completion is not a valid per-frame sample clock. V3's five-pair COM24 source
pilot completed all source-off, bounded-start, stop and radio/gate-off checks,
but its preregistered source-attribution analysis is **INCONCLUSIVE** because
the host-time model assigns overlapping sample intervals. Its preliminary
+19.34 dB arithmetic is retained only as invalid diagnostic data, and V3
permits no retry.

V4 now freezes a contiguous sample-index timeline and fixed first-frame
capture-origin grid without using V3 power values. The preregistration
SHA-256 is `DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`;
the 4.5 s source-off admission and schema-v3 mock rehearsal passed, and 40
focused V4 tests pass. Active-disconnect recovery is source-backed but
simulated. V4 remains NOT-EXECUTED/SOURCE-ON-GATED: physical COM16/COM24 source
execution and the fixed run-lock receipt are NOT-RUN. V3 remains
INCONCLUSIVE and permits no retry. See the [V3 audit and V4 research note](../research/cross-family-iqs-source-on-20261130.md),
[frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json),
and [mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).

The opt-in S3 `RX IQSTEL` diagnostic adds receive-only queue/pump timing and host read-trace diagnostics. The original 1,536-record profile failed during Wi-Fi initialization with `ESP_ERR_NO_MEM`; the 1,200-record profile passed radio initialization but produced no IQS frames or valid telemetry block on COM27. Its exact IQSEND result was not retained, and the host timing trace is insufficient to identify the setup failure. COM27 was restored app-only to WiDAC with radio-off state reverified. The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the telemetry-disabled 4.5-second 125 ksample/s capture remains the qualified physical baseline. Full hashes and scope are in [EVIDENCE.md](EVIDENCE.md).

The later S3 spool work added an app-only, radio-off startup, PSRAM-backed IQS
spool, and the hybrid 32 KiB live queue. A ten-capture capacity sweep recorded
zero drops in 10/10 hybrid runs and drops in 6/10 internal-only 16 KiB runs on
S3-B / one host. The follow-up r6/r8 timing crossover completed four captures
per profile with zero drops in both groups. Added timing instrumentation
reduced median nonempty pump calls by 13.96%, raised median queue high-water by
1,172 bytes and changed framed goodput by -0.095%. The measured first-failed-
attempt to next-accepted-write interval includes time between pump calls; it is
not continuous peripheral FIFO-full time. Details and receipts are in the
[specimen record](../specimens/s3-spool/README.md#queue-pump-timing-comparison--2026-11-30),
[timing analysis](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json)
and [comparative evidence](../research/S3-SPOOL-FOLLOWUP.md). S3-B finished on
the radio-off IQTEL2 baseline, and S3-A stayed on baseline. These finite
ambient-code captures do not qualify continuous rate, calibrated RF timing or
signal quality.

The radio-off spool-shaped PSRAM copy crossover completed on S3-B / COM27.
Twelve balanced CPU-versus-batched AHB-GDMA trials passed all content, CRC,
guard and radio-state checks. Median throughput was 7.802 MB/s for CPU frame
copies and 12.702 MB/s for eight-frame staging/GDMA (1.63x) within this
serialized 1,156,004-byte memory test. The unaligned per-frame DMA path passed
the first spool but repeatedly timed out on later same-handle spools. Factor-5
and factor-7 destination permutations changed the timeout locations and allowed
the former failing PSRAM slot to pass, weakening a fixed-address hypothesis.
The sampled internal heap stayed flat after an initial 184-byte allocation
change.

A v0.6 test passed two sequential per-frame copies with the no-burst DMA handle
uninstalled and reinstalled between spools. Rates were 6.625310 and 6.627703
MB/s, CRC32/guard/radio checks passed, and handle installation took 424 us.
This supports a handle-lifetime or transaction-state lead but does not prove
the cause: there was no unchanged-handle control in that run, and the public
API hides raw GDMA EOF/descriptor status. The pinned IDF implementation rebuilds
descriptor lists and cache-alignment stash per copy; its async wrapper only
reports RX EOF through a callback that discards the raw event flags.
The v0.7 four-spool backlog-2 run timed out at the same 1,756 cumulative
callbacks; each of the two rotating transaction objects had completed 878
copies. This weakens a per-object reuse threshold and favors shared-handle,
channel or global-age/phase effects, but raw completion status remains unknown.
S3-B ended on the qualified IQTEL2 baseline with radio off. Exact firmware,
measurements and limitations are in the [specimen record](../specimens/s3-psram-probe/README.md#spool-shaped-psram-copy-investigation),
[S3 follow-up note](../research/S3-SPOOL-FOLLOWUP.md#spool-shaped-psram-copy-crossover),
[v0.6 physical evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
and [v0.7 diagnostic evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/).

Add raw RX normal/abnormal EOF, RX descriptor-error, TX event,
`gdma_start` return and async-copy FSM transition accounting to a reproducible
pinned-driver diagnostic. Keep per-frame DMA out of the receiver until this
completion behavior is understood.

After the DMA completion mechanism is understood, test the ESP-IDF
driver-backed USB transmit ring as a separate
post-capture path; the current capture loop masks interrupts, so its ISR cannot
service the queued ring during live acquisition. A clean memory-copy result is
not evidence of receiver-loop timing or DMA integration suitability. The older
campaign handover remains a historical stop-point record:
[2026-11-30 handover](../research/continuation-handover-20261130.md).

## Matched COM12 rawburst 0.1.5 source-off transport comparison — 2026-11-30

COM12 / Board C was reidentified as ESP8266EX with 4 MiB flash, a 26 MHz
crystal and CH340 bridge. The same rawburst 0.1.5 / 160 MHz application was
installed at 115200 and 460800 baud in 8N1. Six 2,048-word channel-1 CAP20
captures followed the registered 115200→460800 / 460800→115200 /
115200→460800 sequence. No source port was opened and no RF stimulus was
commanded. All six CRC/count/guard checks and receiver radio-off teardown
checks passed.

Median request-to-payload completion was 569.4525 ms at 115200 baud and
232.9957 ms at 460800 baud. Median effective payload rates were 71.9287 and
175.7972 kbit/s, a 2.4440× end-to-end ratio. The rates include target capture,
framing and host scheduling; they are not pure UART goodput. CAP20 data was
not unpacked, 40 MHz remains supplied replay metadata, and ambient RF was not
characterized. COM12 finished on rawburst 0.1.5 / 460800 with radio off.

See the [hash-linked analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
and the [raw captures and sidecars](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/).

## S3 GDMA/PSRAM lifecycle follow-up — 2026-12-01

After v3.3 showed channel-pair recreation passes while GDMA group teardown is
held off, v3.4 passed the same 4×1,099-copy workload by resetting the same
RX/TX channels at each of the three idle barriers. It preserved channel
allocation, callbacks and async-memcpy context/pool. All 4,396 copies passed
content and guards with zero data, descriptor, start or EXTMEM-reject errors;
median short-run throughput was 6.126147 MB/s. This makes per-epoch channel
reset sufficient for this exact bounded workload. It does not show reset is
necessary, identify the minimum useful cadence, or qualify continuous SDR
capture/USB streaming. The TX pending raw status `0x9` persisted across resets,
but its masked status was zero and pinned S3 GDMA definitions identify the bits
as normal `TX_DONE`/`TX_TOTAL_EOF` events; no error counters advanced.

The first run stopped after its first successful reset because the host parser
mistook an intertrial `channel_reset` event for completion. The protocol parser
was fixed to require an explicit validated `done` record, and a second physical
run passed. Both attempt receipts and the successful IQTEL2/radio-off restores
are linked in the [v3.4 specimen record](../specimens/s3-psram-probe/README.md#v34-same-channel-reset-each-epoch-control--pass).
The [full receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/copy-benchmark.json)
and [firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin)
(SHA-256 `25BE65A0B3BFF9D6D5F1F31DA4B7B7D05C7A482E7CDF04871398018C07E015A7`)
retain exact evidence. This was radio-off memory-copy traffic only; no RF
commands were sent.

Pinned ESP-IDF 5.5.5 source review shows `gdma_connect()` resets the S3 channel
FSM/FIFO before restoring the peripheral route. Therefore v3.3 channel
recreation also included a reset; disconnect/reconnect would not be a
reset-free route-only control. A true route toggle without reset requires a
custom internal LL path and trigger-use bookkeeping, so it is deferred.

The completed v3.5 bracket passed three consecutive 1,754-operation epochs
after a 1,099-operation baseline/reset. Each epoch transferred 1,845,064 bytes;
CRC32 remained `76505282`, guards/content passed, and cumulative reset-barrier
callbacks were 1,099, 2,853, and 4,607 (6,361 final). Mean internal-copy
throughput across four trials was 6.143 MB/s. The 1,755 arm passed its baseline
then timed out at operation index 1,754 of the first mapped epoch, after 2,853
callbacks. Its snapshot had start attempts 2,854, normal EOFs 2,853, zero
abnormal EOF/descriptor/start failures, RX/TX raw pending status `0x21`/`0x09`
with masks zero, FSM 3, RX unparked/TX parked, and no EXTMEM_REJECT. This
matches the v2.9 stall, whose failing operation was index 655 after a preceding
1,099-operation epoch: both observations reach 1,754 completed submissions
since reset, then stall on the next one. This is a scoped boundary for this
radio-off mapping/backlog workload, not a general GDMA limit or an identified
root cause.

Register decoding maps RX raw `0x21` to `IN_DONE` + `INFIFO_FULL_WM` and TX
raw `0x09` to `OUT_DONE` + `OUT_TOTAL_EOF`; no FIFO overflow/underflow,
descriptor error/empty, RX success/error EOF, or TX EOF bits were latched.
RX was working/unparked and TX idle/parked; RX FIFO L2/L3 and all TX FIFO
levels reported full. This was not a coherent freeze, and zero EXTMEM_REJECT
readout does not exclude transient/cleared status or other memory/cache
faults.

Both v3.5 arms restored the same IQTEL2 app-only baseline with PASS and
radio-off verification; no RF commands were sent. The build image is 241,120
bytes, SHA-256 `EE3FE432D6D36EFA03141768EACDF627E00CFD5EA598A24266F586D1750365A1`;
its build receipt records IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`,
patch SHA-256 `8E72822C70B5F1FA10D36DFA38DB0D7E138C944188B825CFEA56FD4623F389BA`,
the submodule-check skip, and absent radio initialization. Detailed records
are linked from the [v3.5 specimen section](../specimens/s3-psram-probe/README.md#v35-same-channel-reset-interval-bracket--scoped-boundary-reproduced)
and [evidence report](EVIDENCE.md#s3-same-channel-gdma-reset-interval-bracket--2026-12-01).

An earlier v3.5 wrapper attempt was rejected by the app-flash admission CLI
before the candidate image was flashed; no copy trial ran, and the finally
path restored IQTEL2 with radio-off PASS. The exact [restore record](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-1754-backlog4-control/restore-S3-B-baseline.json)
is retained separately from the two completed arms. The host capability map
was corrected before v3.5 was admitted and run.

The v3.6 selective-reset arms and their order-reversed replication each passed
the radio-off 1,099-copy baseline on S3-B with CRC32 `76505282`, no content or
guard errors, and about 6.095 MB/s. RX-only reset passed the first boundary
and stalled at global attempt 2,854; TX-only reset stalled at attempt 1,755.
Both outcomes remained **INCONCLUSIVE** for mapped-copy integrity.

A second TX-first/RX-second pair repeated those outcomes on 2026-12-03. The
[receipt summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/order-reversed-repeat-summary.md)
validates both image hashes, baseline controls, selected-reset boundaries,
timeout snapshots, app-only restores, and radio-off SAFEINFO. This adds another
same-board repeat, not an independent specimen or reset-causality result.

The matched v3.7 no-reset arm has now been repeated twice on S3-B / COM27 using
one 215,136-byte image (SHA-256
`0D0BF5BDBCE35B4C82E5FC7CA7AF40DB03DACB48480E5B8DCAFE4853F4DFA914`). Both
1,099-copy baselines passed CRC and guards at 6,095,363 and 6,095,588 B/s. The
strict checkpoint reported zero reset API calls and idle counters before and
after. Both mapped epochs completed 655 transfers, then stalled at global start
attempt 1,755 / operation 655 with RX/TX pending raw status `0x21`/`0x09`, no
descriptor/start/abnormal-EOF errors, and FSM state 3. Both results are
**INCONCLUSIVE** for copy integrity; both runs restored the IQTEL2 baseline and
verified radio off. The first wrapper revision misclassified this valid
no-reset timeout and returned nonzero after restoration; its admission branch
was corrected, and the repeat completed through the wrapper with exit 0.

The replicated pattern is now: no-reset and TX-only reset stall at attempt
1,755, while RX-only reset crosses that boundary and stalls at 2,854. This
association is useful, but does not prove reset causality or independent
channel age: RX/TX still share the M2M trigger and the timeout snapshots are not
coherent freezes. The six valid receipts have now been compared: each idle
boundary reports the same counters and FSM, with RX pending raw/masked `0/0`
and TX `9/0`; their driver-level pre-start status shape also matches across
the observed pass and stall cases. See the [cross-arm analysis](../research/S3-SPOOL-FOLLOWUP.md#cross-arm-boundary-register-comparison--six-valid-outcomes).

The v3.8 first-boundary intervention is now complete on S3-B / COM27. The
214,160-byte image (SHA-256
`3A4B3F8986838300E81499DFDB8C870B903E72C2C2CB4B06A08C92F8401CA7A4`) uses
pinned IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 driver
patch (`2688AE1F1A43E353360C5148FFAD3BBCD5BC89F3037CEC259226D3096DB5B0F8`),
quad PSRAM at 40 MHz, and no radio initialization. In both run orders, the
1,099-copy baseline passed with CRC32 `76505282`, no data/guard errors, and
about 6.095 MB/s. At attempt 1,755, both selected-reset APIs returned PASS
under the strict software-idle/counter/error gate. RX-only reset completed the
1,755-operation mapped epoch twice (CRC32 `76505282`, zero errors, intact
guards); this is 1,755 operations total in trial 1, comprising 655 copies
before reset and 1,100 after. TX-only reset timed out submitting operation
655 after the same 655 pre-reset mapped completions. Its copy-integrity
disposition is **INCONCLUSIVE**.

Each arm restored the same app-only IQTEL2 image and verified radio off; no RF
commands were sent. Source inspection of pinned IDF v5.5.5 shows
`gdma_reset()` dispatches only to the selected direction's reset bit, which
resets that channel's FSM and FIFO pointer. This is a repeatable directional
association on one board, not proof of root cause, independent hardware-channel
age, or an SDR capture/USB limitation. See the [v3.8 receipts and scope](EVIDENCE.md#s3-v38-boundary-selective-reset--2026-12-02),
[research analysis](../research/S3-SPOOL-FOLLOWUP.md#v38-first-boundary-selective-reset--repeated-directional-result),
and [specimen record](../specimens/s3-psram-probe/README.md#v38-first-boundary-selective-reset--repeated-directional-result).

The v3.9 paired order-reversed run is complete on S3-B / COM27. Its 215,152-byte
radio-disabled image has SHA-256
`00C20F87FE2B2F1569D145A5D5AA2089EB89A481DAFD9FDEB17EF57CF58D3EBA` and uses
the pinned v3.6 GDMA patch, IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`,
and quad PSRAM at 40 MHz. The RX-only arm passed the first boundary and
completed 1,755 mapped operations with CRC32 `76505282`, zero data errors, and
intact guards. The reversed TX-only arm passed the reset API but timed out on
mapped operation 655 after 655 mapped completions; mapped-copy integrity is
**INCONCLUSIVE**. Both arms passed the 1,099-operation baseline and restored
app-only IQTEL2 with verified radio-off state.

The guarded reset required both link engines to report parked before and after.
In both RX and TX arms, the visible pre/post values were identical: RX/TX link
heads and prefetched addresses remained zero; both parked bits remained one;
RX/TX interrupt enables were `0xe`/`0x6`; FIFO status was `0xf00003a`/`0x780002a`;
RX/TX raw pending status was `0`/`9` with both masked values zero; EOF addresses
and EXTMEM_REJECT values did not change. These read-only observations are not a
coherent freeze and do not expose internal reset state. The directional split
therefore remains an **INCONCLUSIVE** same-board association, not a cause.
Harness preflight failures and the corrected command-path trace are retained in
the [research journal](../research/S3-SPOOL-FOLLOWUP.md#v39-boundary-reset-hardware-snapshots).

The v4.0 internal-memory canary and counterbalanced reset-selection experiment
is complete on both enrolled S3 boards. The [two-board evidence summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-two-board-replication.json)
records four RX-selected-reset mapped-epoch passes and four TX-selected-reset
first-mapped-operation timeouts, each following a passing internal canary, with
both arm orders on each board. All eight arms restored the app-only IQTEL2
baseline and verified radio off. See the [research analysis](../research/S3-SPOOL-FOLLOWUP.md#v40-internal-memory-canary--counterbalanced-two-board-result)
and [specimen implementation record](../specimens/s3-psram-probe/README.md#v40-boundary-internal-canary-control-replicated-on-both-s3-boards).

The **v4.1 no-reset + internal-canary** control is complete on S3-B / COM27 and
replicated on S3-A / COM16. Both runs passed the 1,099-copy baseline, strict
no-reset checkpoints, and 1,052-byte internal canary (CRC32 `F45CB9A4`) without
calling either reset API. Both then timed out on mapped operation 655 at
attempt 1,756 after 655 mapped completions; mapped integrity remains
**INCONCLUSIVE**. Both candidate app writes were identity-checked and both
app-only IQTEL2 restorations verified radio off. The [S3-B evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/copy-benchmark.json)
and [S3-A evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/copy-benchmark.json)
support the narrow result that the canary does not change this no-reset
workload's mapped timeout on either specimen. It does not identify a cause or
generalize to radio operation.
The [combined comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-two-board-comparison.json)
binds the per-board results to their artifact, UART, app-write, and restoration
hashes.

The **v4.2 ordered dual-reset control** is complete across S3-B / COM27 and
S3-A / COM16. Six radio-off arms covered RX→TX and TX→RX; all passed two
guarded resets, four parked-link snapshots, and the internal canary. Each
1,755-operation second trial included 655 copies before the reset boundary and
1,100 mapped copies after the canary; those resumed copies passed with CRC32
`76505282`, zero errors, and intact guards. Median second-trial rates were
2.5048 and 2.5050 MB/s by order (including the prefix, resets and canary); no
order-dependent difference was observed. All six candidate installs passed
identity checks and all six app-only IQTEL2 restorations verified `radio=off`.
See the [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-comparison.json),
[research analysis](../research/S3-SPOOL-FOLLOWUP.md#v42-ordered-dual-channel-reset-control--six-runs-on-both-s3-boards),
and [specimen record](../specimens/s3-psram-probe/README.md#v42-dual-reset-order-control--six-runs-across-both-s3-boards).

The v4.3.1 extended epoch is complete as an order-reversed pair on S3-B / COM27
and an RX→TX replication on S3-A / COM16. All three passed the 1,099-copy
baseline, guarded reset calls, parked-link snapshots, and internal canary; all
three then timed out at global attempt 3,514 on mapped operation 2,413, slot
215, relative destination offset 233,060, from source offset 24,196. At timeout
there were 3,513 application callbacks and RX/TX EOFs, driver FSM state RUN,
RX unparked, TX parked, and no descriptor error or external-memory reject. The
copy-integrity disposition is **INCONCLUSIVE**. The two-board repeat makes a
single-board anomaly less likely but does not establish a mechanism. See the
[three-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json),
[journal analysis](../research/S3-SPOOL-FOLLOWUP.md#v431-extended-epoch-dual-reset-order-pair--s3-b),
and [specimen record](../specimens/s3-psram-probe/README.md#v431-extended-epoch--same-stall-in-both-reset-orders).

The next v4.4.1 discriminator preserved the v4.3.1 mapping through the guarded
reset/canary boundary, then began one-slot destination rotation at mapped
operation 655. Both reset orders were run on S3-B / COM27, with TX→RX also
replicated on S3-A / COM16. All three passed their 1,099-copy baseline, guarded
resets, internal canary, and attempt-2,854 snapshot, then timed out at global
attempt 3,513 / operation 2,412 / destination slot 215. The source offset moved
from 24,196 to 23,144 bytes while destination offset 233,060, phase 28, and
address `0x3C0696BC` stayed fixed. No descriptor errors or EXTMEM rejects were
reported. This favors a destination-mapping association over one fixed source
offset or cumulative attempt count, but does not prove a cause; copy integrity
is **INCONCLUSIVE**. See the
[hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control/rotation-comparison.json).

The v4.5.0 +32-byte post-canary base shift was measured on S3-B / COM27 in
both reset orders. Each arm passed the baseline (CRC32 `76505282`), two guarded
resets, the 1,052-byte internal canary, and the attempt-2,854 boundary snapshot,
then timed out at global attempt 3,513 / mapped operation 2,412 / slot 215.
Relative destination offset 233,060, source offset 23,144, and phase 28 stayed
fixed; the absolute address moved from `0x3C0696BC` in v4.4.1 to
`0x3C0696DC`. Each timeout had 3,512 callbacks and RX/TX EOFs versus 3,513
starts, with no descriptor errors or EXTMEM reject. Candidate installs and
app-only IQTEL2 restores passed, and radio remained off. Integrity is
**INCONCLUSIVE**. This weakens a fixed-address explanation for the tested
+32-byte displacement, while leaving slot, source sequence, and operation age
entangled. See the [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02/base-shift-comparison.json)
and [research journal](../research/S3-SPOOL-FOLLOWUP.md#v450-post-canary-base-shift--both-reset-orders-on-s3-b).

The v4.7.0 three-slot rotation discriminator is complete on S3-B / COM27 in
both reset orders. See the [hash-bound v4.7.0 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02/rotation-comparison.json)
and [specimen record](../specimens/s3-psram-probe/README.md#v470-post-canary-three-slot-rotation--both-reset-orders-on-s3-b). Both arms
passed the 1,099-copy baseline (CRC32 `76505282`), guarded resets, internal
canary (CRC32 `F45CB9A4`), and boundary snapshots, then timed out at global
attempt 3,511 / mapped operation 2,410 / slot 215 / source offset 21,040 /
destination offset 233,060 / address `0x3C0696DC` / phase 28. This is one
operation and one 1,052-byte source payload earlier than v4.6.0 while holding
slot, absolute destination, and phase fixed. It matches the preregistered
slot-following signature in both reset orders; integrity remains
**INCONCLUSIVE** and the underlying mechanism is unknown. Candidate installation
and app-only IQTEL2 restoration passed; radio stayed off and no RF command was
issued. The earlier host-admission failure is preserved separately and is not
a measurement.

The v4.8.0 +36-byte base-shift discriminator is complete on S3-B / COM27 in
both reset orders. The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02/destination-base-shift-comparison.json)
validates both runs and revalidates v4.7.0. Both v4.8 arms passed the baseline,
guarded resets, internal canary, and boundary snapshots, then recorded the same
unexpected timeout at global attempt 3,496 / operation 2,395 / slot 200 / source
5,260 / destination offset 216,800 / address `0x3C06575C` / phase 28. The mapped
copy remains **INCONCLUSIVE**. Relative to v4.7, the timeout moved 15 operations
and slots earlier and to a different address but retained phase 28. This makes
phase a useful next hypothesis; it does not establish cause. Both app-only
IQTEL2 restores verified radio off; no RF command was issued.

Next retain rotation, operation/source mapping, reset/canary sequence, stride,
and epoch, and increase only the mapped-trial-1 base shift from +36 to +40 bytes.
At +40, the operation/source-age signature predicts operation 2,395 / slot 200 /
source 5,260 / destination offset 216,800 / address `0x3C065760` / phase 0. A
phase-28-following alternative predicts operation 2,396 / slot 201 / source
6,312 / destination offset 217,884 / address `0x3C065B9C` / phase 28. These are
alternatives registered in advance; any timeout remains **INCONCLUSIVE**. Keep radio
initialization absent, capture raw UART/GDMA evidence, and restore IQTEL2 after
each arm.
## Auxiliary S3 PSRAM research — 2026-12-02 update

This bounded-memory investigation is separate from the ESP8266 issue gates.
v4.9's +40-byte pair reached the same unexpected timeout in both reset orders
after the guarded reset/canary sequence. v4.10 changed only the mapped-trial-1
base shift to +44 and reproduced a timeout at global start 1,751 in both
configured orders, before the first reset. Both runs passed their common
1,099-copy baseline; copy integrity remains **INCONCLUSIVE**. The complete
hash-bound receipts and raw UART evidence are in the
[v4.9 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04/destination-base-shift-comparison.json)
and [v4.10 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX/destination-base-shift-comparison.json).
The second pair did not reach either reset, so its reset order is not a tested
factor. Radio initialization remained absent; every accepted app-only restore
verified radio off.

v4.11 (+48 bytes) and v4.12 (+52 bytes) both reproduced the same pre-reset
timeout in TX→RX and RX→TX configurations on S3-B / COM27. v4.12 passed its
1,099-copy baseline and timed out at attempt 1,753 / operation 652 / slot 652 /
source 12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. The
registered +52 signature matched in both orders; no reset or canary ran, so
copy integrity remains **INCONCLUSIVE** and reset order remains untested. The
[v4.12 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
also revalidates v4.11 and records the initial host-validator rejection and
verified baseline restoration.

The +44/+48/+52 series advances one operation for each +4-byte shift while
retaining phase 28. Operation, source payload, destination offset, and absolute
address change together, so the series is a repeatable association rather than
a causal finding. Next move only the mapped-trial-1 base shift from +52 to
+84 bytes, a +32-byte absolute-address displacement that preserves alignment
phase. If the same operation fails, predict attempt 1,753 / operation 652 /
slot 652 / source 12,624 / destination 706,768 / address `0x3C0DD17C` / phase
28. This holds the logical operation and phase fixed while moving the physical
destination address by 32 bytes; other outcomes remain **INCONCLUSIVE**. Keep
radio initialization absent and restore IQTEL2 after both orders.

## Auxiliary S3-B PSRAM copy discriminator — v4.14.0/+85 pair PASS; mechanism INCONCLUSIVE — 2026-12-02

The corrected v4.13.1 +84-byte arms on S3-B / COM27 passed the shared baseline
then timed out before either reset at operation 652 / address `0x3C0DD17C` /
phase 28. The v4.14.0 +85-byte arms passed that logical destination, reached
the two-reset boundary at operation 655, passed the internal-memory canary,
and completed the 5,920-operation mapped epoch in both TX→RX and RX→TX orders.
Each arm passed baseline CRC32 `76505282`, mapped CRC32 `1A4E76D8`, canary CRC32
`F45CB9A4`, callback/EOF consistency, guards and content checks, then restored
the app-only IQTEL2 baseline and verified radio off. The radio-disabled image
SHA-256 is
`7647C03239BB6447A08F004502C0E382DD1F57CB5573E5787B799C4D44570307`.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.14.0-final-host-fix/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
is **INCONCLUSIVE** for causality: it validates a notable +84 timeout / +85
completion contrast but the changed shift and firmware image are confounded.
No radio path or RF activity is implicated. The +86-byte follow-up below
preserved the reset/canary/epoch protocol and expanded replication to both S3
boards.

## Auxiliary S3 PSRAM copy discriminator — v4.15.0/+86 two-board replication PASS; mechanism INCONCLUSIVE — 2026-12-02

The radio-disabled v4.15.0/+86 image
(`0563267E9C7EF61BF17A3AEA3FC4DCA3CACA2A3DD1DAF5980388D448A262AE62`) passed
RX→TX and TX→RX reset orders on S3-B / COM27 and then replicated on S3-A /
COM16. All four runs passed the 1,099-copy baseline (CRC32 `76505282`), two
channel resets at operation 655, the internal-memory canary (CRC32
`F45CB9A4`), and the 5,920-operation mapped epoch (CRC32 `1A4E76D8`, 7,020
callbacks). All data and guard checks passed, and all app-only restores
verified the IQTEL2 baseline with radio off.

The [S3-B hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
and [two-board replication comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86-board-replication/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
revalidate firmware and build identity, both raw UART streams, board/port
identity, resets, snapshots, canary, and restore receipts. The +86 pair is
`PASS_BOTH_RESET_ORDERS` on each board. The +84/+85/+86 causal comparison
remains **INCONCLUSIVE**: +84 stopped before the reset boundary while +85 and
+86 completed, but each destination shift also changes the firmware build.
The same +86 image has now passed on two enrolled boards, but this does not
identify why the +84 configuration stalled or establish population-wide
reliability. The internal synthetic copy test sends no RF.

Next preserve the same experiment and advance only the mapped-trial-1
destination base by one byte to +87. Retain both reset orders, the 5,920-copy
epoch, raw UART, radio-uninitialized startup, hash-bound build/flash identity,
and app-only IQTEL2 restoration; report the setting as observational until
matched controls identify a mechanism.

## Auxiliary S3 PSRAM copy discriminator — v4.16.0/+87 four-arm replication PASS; mechanism INCONCLUSIVE — 2026-12-02

The radio-disabled v4.16.0/+87 image (`9F6738E7061DE200768504A220E2D748289DFBDBB79C0F83074041B026231D64`)
passed RX→TX and TX→RX reset orders on S3-B / COM27, then replicated in both
orders on S3-A / COM16. Every arm passed the 1,099-copy baseline (CRC32
`76505282`), the two guarded channel resets at operation 655, the internal
canary (CRC32 `F45CB9A4`), and the 5,920-operation mapped epoch (CRC32
`1A4E76D8`, 7,020 application callbacks). Copy integrity, guards, boundary
snapshots, GDMA counters, identity-bound candidate writes, and IQTEL2 app-only
restores passed. Every restore reported `SAFEINFO radio=off`; no RF command was
sent.

The [four-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-cross-board-pair-comparison.json)
is regenerated by the [offline verifier](../specimens/s3-psram-probe/compare_v4160_destination_rotate3_base_shift87.py).
It checks image/build hashes, board/order identities, UART streams, resets,
canary, diagnostics, and restore receipts. Two earlier host-side validation
defects stopped before any trial or reset; both candidate flashes were
followed by verified baseline restoration. Those integration attempts remain
separate from the four-arm result.

The +87 physical result is **PASS_BOTH_RESET_ORDERS_ON_BOTH_BOARDS**. The
+84/+85/+86/+87 causal comparison is **INCONCLUSIVE**: each shift changes the
compiled image and allocation slack together, so the successful +87 image
does not explain why the +84 image timed out. No RF path or radio behavior is
implicated; this remains a synthetic internal-memory-to-PSRAM copy experiment.

## Auxiliary S3 PSRAM copy discriminator — v4.17 runtime-offset matrix — 2026-12-02

The [radio-off v4.17 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.bin)
uses one binary, a fixed +87-byte allocation reserve, and an operator-selected
+84…+87 mapped-trial-1 destination shift. Its SHA-256 is
`236BB9E6FF05100D261371BD1B9FCA36E98D9F93E538DC7D2D2F4DE89D8AF134`; the
build receipt pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`
and radio initialization is absent.

The [eight-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-runtime-offset-cross-board-comparison.json)
is regenerated by
[`compare_v4170_runtime_destination_shift.py`](../specimens/s3-psram-probe/compare_v4170_runtime_destination_shift.py),
which checks image/build identity, board/port flash receipts, setup and runtime
offset acknowledgments, raw UART events, timeout signatures, mapped data,
reset/canary evidence, and app-only restores.

On S3-A / COM16 and S3-B / COM27, +84 reproduced the registered timeout at
attempt 1,753 / operation 652 / slot 652 / destination offset 706,768 / address
`0x3C0DD17C` / phase 28. Each first passed the 1,099-copy baseline; neither
reached the reset boundary. At +85, all four board × reset-order arms completed
both trials (1,099 and 5,920 operations), both ordered resets, and the internal
canary. S3-B also completed +86 and +87 in TX→RX order. All eight candidate
writes and IQTEL2 app-only restores passed identity checks; every post-run
SAFEINFO reported radio off. No RF command was sent.

Physical disposition is **+84_REGISTERED_TIMEOUT_REPRODUCED_ON_BOTH_BOARDS;
+85_PASS_BOTH_ORDERS_ON_BOTH_BOARDS; +86_AND_+87_PASS_ON_S3-B_TX-RX**. The
mechanism remains **INCONCLUSIVE**. Unlike the earlier static-image sequence,
v4.17 holds image and allocation size constant and directly associates the
selected one-byte offset change with the observed transition. However, an
offset changes both absolute address and modulo-32 phase; the +84/+85 result
does not distinguish those mechanisms. The +86/+87 arms have one observation
each.

The v4.18 equal-phase address discriminator has now been implemented and
physically run on S3-B in RX→TX order. Its current evidence and limitations are
recorded below; board replication and the opposite reset order remain next.

## Auxiliary S3 PSRAM copy discriminator — v4.18 equal-phase address pairs — 2026-12-02

The [radio-off v4.18 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.bin)
uses one runtime-selectable image and a fixed 1,191,345-byte destination
allocation containing +117 bytes of offset slack. It reports the effective
mapped-trial base address. The 251,296-byte image SHA-256 is
`B654D668869834DBA943E56B42815F7F196ED7FAB6D7C8E0355A08124195DC4C`; its
build-receipt SHA-256 is
`53AFB753E68871C5991973D636161DD4C0FF83570107D34E6E8686F4E96B5AF3`. The
receipt pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad
PSRAM at 40 MHz, and absent radio initialization.

The [16-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.18-runtime-phase-address-discriminator.json)
is regenerated by
[`compare_v418_phase_address_discriminator.py`](../specimens/s3-psram-probe/compare_v418_phase_address_discriminator.py).
It validates all four board-by-reset-order matrices, exact image/build identity,
enrolled board/port flash and restore receipts, fixed allocation and offset
acknowledgements, effective addresses, timeout signatures and DMA snapshots,
raw UART events, trial integrity, reset snapshots, canaries, and radio-off
restoration.

Across S3-A / COM16 and S3-B / COM27, in both RX→TX and TX→RX orders, offsets
+84 and +116 reached the same registered timeout at attempt 1,753 / operation
652 / destination offset 706,768. Their operation-652 target addresses were
`0x3C0DD17C` and `0x3C0DD19C`: 32 bytes apart and both phase 28. All eight arms
passed the 1,099-copy baseline (CRC32 `76505282`) before stalling, so mapped-copy
integrity is **INCONCLUSIVE** and none reached a reset boundary.

Offsets +85 and +117 passed the same baseline, both ordered resets, four valid
parked-state snapshots, the internal canary (CRC32 `F45CB9A4`), and the full
5,920-operation mapped epoch (CRC32 `1A4E76D8`, 7,020 callbacks) in all eight
remaining arms. Their operation-652 target addresses were `0x3C0DD17D` and
`0x3C0DD19D`, also 32 bytes apart and both phase 29. Trial contents, guards,
and GDMA callback diagnostics passed. At the eight timeout snapshots, RX/TX
EOFs were each 1,751 against 1,752 starts; descriptor errors and EXTMEM_REJECT
were zero, RX remained unparked, and TX was parked. This diagnostic signature
was identical across both boards and reset orders.

All 16 candidate writes and app-only IQTEL2 restores passed; every post-run
status reported radio off. No RF command was sent. The physical disposition is
**PHASE 28: +84/+116 REGISTERED TIMEOUT ON BOTH BOARDS AND ORDERS; PHASE 29:
+85/+117 TWO-TRIAL PASS ON BOTH BOARDS AND ORDERS**. This is an **INCONCLUSIVE**
causal attribution, with a strong modulo-32 address association across the
enrolled board/order matrix. Equal-phase outcomes repeat at addresses 32 bytes
apart, but other 32-byte-periodic address or bus effects remain possible. Four
implementation-retry receipts are preserved separately by the aggregate
report; each recovered and restored the baseline.

## Auxiliary S3 PSRAM copy discriminator — v4.19 full destination-phase sweep — 2026-12-02

The [radio-off v4.19 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.bin)
is 251,216 bytes, SHA-256
`28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787`. Its
build-receipt SHA-256 is
`A8A49378D5B62223C03A0A1B57D63D39D8D647F8248930E2448077D4C684A3C3`; the
receipt pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and absent radio initialization. Allocation stayed fixed at 1,191,345
bytes (+117 reserve); only the mapped-trial-1 destination shift changed.

The [phase-sweep runner](../specimens/s3-psram-probe/run_v419_phase_sweep.ps1)
uses identity-bound app-only candidate writes and baseline restores for every
arm. The [comparator](../specimens/s3-psram-probe/compare_v419_phase_sweep.py)
validates the split run manifests, duplicate-arm agreement, image/setup hashes,
effective phases, timeout records, and radio-off restores. Its
[validated JSON receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json)
and [human-readable table](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.md)
aggregate the three run segments. Two repeat arms (+88 and +92) agree with
their first observations; the 34-arm matrix has 25 PASS, 9 INCONCLUSIVE, 0
FAIL, and 34 verified restores to the IQTEL2 radio-off baseline.

All 32 effective destination-base phases were tested on S3-B / COM27 in RX→TX
order; +116/+117 repeat the +84/+85 phases 32 bytes later. Every one of the
nine stalled transfer records ended at an address with phase 28 and had zero
RX/TX descriptor errors and no EXTMEM_REJECT indication. The timeout offsets
and global attempts were: +84/1753, +88/1754, +92/1755, +96/3511, +100/3496,
+104/3513, +108/1751, +112/1752, and +116/1753. The other 25 offsets completed
the 1,099-copy baseline, both reset checkpoints, the internal canary, and the
5,920-operation mapped epoch. These are scoped to the instrumented, radio-off
memory-copy experiment; timeouts remain INCONCLUSIVE for copy integrity and
causal attribution remains NOT ESTABLISHED. A phase-28 address is associated
with every timeout. The later audit corrects the interpretation: the unshifted
1,099-operation baseline reaches phase 28 exactly 137 times in every arm, and
the mapped timeout arms completed 81–302 earlier phase-28 destination starts.
However, the passing mapped epochs do not visit phase 28 at all under this
1,084-byte stride. Therefore v4.19 shows that one phase-28 access alone is not
sufficient, but it confounds phase-28 visitation with four-byte alignment of
the mapped base and does not isolate the failure mechanism.

At +92, the summary reports two reset API calls and a passing canary while the
raw reset/snapshot/canary event arrays are empty. The comparator leaves that
arm INCONCLUSIVE and preserves both representations. The first v4.19 +84
protocol attempt did not receive `DSTSHIFT` and recorded no trials; it is
retained separately at
[the no-trial admission receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.19.0-runtime-phase-sweep-shift84-RX-TX/copy-benchmark.json).
The firmware command/version preprocessor branches were corrected and rebuilt
before admitting the 34 measured arms. No RF command was sent.

The reverse-order selected comparison is complete. The
[18-arm paired report](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.md)
is regenerated by
[`compare_v419_reset_order_pairs.py`](../specimens/s3-psram-probe/compare_v419_reset_order_pairs.py)
from the validated RX→TX full-sweep receipt and TX→RX per-arm manifests and
receipts. Nine paired offsets passed both mapped epochs and nine paired
offsets timed out as INCONCLUSIVE; every pair agrees in disposition, global
attempt, timeout address, and address phase. +84 and +116 are the only paired
timeouts validated by the registered signature. The other seven remain
unexpected INCONCLUSIVE events, including the +92 raw-event discrepancy in
the RX→TX aggregate. All 18 TX→RX candidate writes and app-only restores
passed, and radio-off was verified after every arm. No RF command was sent.
The selected outcomes therefore did not change with reset order on S3-B, but
this result does not establish order independence beyond the sampled phases or
identify the PSRAM/GDMA mechanism.

### v4.19 two-board/order replication and stride-alignment audit

The complete 34-offset RX→TX sweep was repeated on S3-A / COM16 with the same
image and +117-byte reserve. It produced 25 PASS, 9 INCONCLUSIVE timeouts,
0 FAIL, and 34 radio-off restorations. The exact per-offset signatures match
S3-B for all 34 shifts. S3-A's selected TX→RX run also reproduced S3-A's
RX→TX outcome at all 18 selected offsets. Across the two boards and both
orders, the selected 18×4 matrix has 72 arms; all four arms at each selected
shift match in outcome, timeout attempt, address, phase, reset/canary summary
and raw signature. All 72 restores verified radio off. Only +84 and +116
match the registered timeout signature in all four arms; other timeout arms
remain INCONCLUSIVE, including the +92 summary/raw event discrepancy.

The independent address-schedule audit is reproducible with
[`analyze_v419_stride_alignment.py`](../specimens/s3-psram-probe/analyze_v419_stride_alignment.py)
from the S3-A and S3-B comparison receipts. It confirms a 1,084-byte stride
(28 modulo 32, zero modulo 4), origin phase 24, and post-boundary slot rotation
3 beginning at mapped operation 655. On each board, all nine timeout bases
are aligned modulo 4, while the 25 passing bases have modulo-4 phases 1, 2,
or 3. The unshifted trial-0 baseline visits phase 28 137 times and passes;
each mapped timeout also follows 81–302 earlier successful phase-28 starts.
But no complete mapped PASS epoch visits phase 28. The audit therefore rules
out neither a modulo-32 interaction nor a base-alignment effect; the 1,084-byte
stride made these factors inseparable in the mapped PASS/timeout comparison.
The four-way matrix establishes replication within the selected schedule, not
a physical root cause.

**Next:** implement v4.20 as one radio-off image with fixed allocation and
runtime mapped-trial stride, pre-boundary slot rotation, and base shift. Size
the destination for the 1,085-byte maximum stride plus +117 shift slack; this
adds 1,098 bytes to the logical span, so guard checks must use the selected
stride's logical endpoint. Keep the trial-0 baseline and the post-boundary
rotation-3 schedule unchanged. Use
1,085-byte stride controls so the operation phase advances by 29 modulo 32,
and preregister paired target configurations at operation 652: phase 28 at
two different base modulo-4 classes, plus phase-31 controls that place phase
28 at operation 653. Include 1,084-byte v4.19-equivalent anchors in the same
image. Validate the actual slot/address schedule offline before building;
the current schedule is derived by
[`plan_v420_stride_rotation_matrix.py`](../specimens/s3-psram-probe/plan_v420_stride_rotation_matrix.py)
and recorded in the
[offline plan receipt](../evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md).
then run on one board first, restore the IQTEL2 radio-off image after every
arm, and replicate only the informative cells on the second board if the
result merits it. Treat every timeout as INCONCLUSIVE unless mapped-copy
integrity completes, and keep causal language scoped to the observed schedule.

**Execution recorded 2026-12-03:** the six-cell v4.20 matrix ran on S3-B /
COM27. The +84/1084/0 anchor was INCONCLUSIVE after a phase-28 DMA timeout at
operation 652. The +87/1084/0 anchor and all four 1085-byte cells passed the
full 5,920-operation mapped epoch, CRC, guards, and canary. All candidate
flashes and radio-off baseline restores passed. See the
[validated matrix summary](../evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation/v420-matrix-summary.md)
and its six linked raw receipts.

**Next discriminator:** repeat the timeout anchor interleaved with a passing
control, then preregister one-factor comparisons. The current matrix varies
stride, pre-boundary rotation, and absolute destination sequence together,
so it establishes that phase 28 is not sufficient by itself but does not
identify the timeout cause. Do not promote a timeout to a content-integrity
failure or pass without a completed mapped epoch.

**Repeatability follow-up completed:** four v4.20 arms ran in ABBA order on
S3-B. Both +84/1084/0 anchors repeated the operation-652 phase-28 timeout and
remain INCONCLUSIVE; both +87/1084/0 controls passed the full epoch. Every
candidate install and radio-off baseline restore passed. The
[receipt summary](../evidence/physical/auxiliary/s3-psram-copybench-v420-repeatability-20261203/v420-repeatability-summary.md)
checks these outcomes and links the raw runs.

**v4.21 phase-preserving rotation discriminator completed:** four cells held
the base shift and 1,084-byte stride fixed within each pair while rotating
pre-boundary destination slots by eight. Both +84 cells timed out at operation
652, phase 28; both +87 cells passed all 5,920 mapped operations. At either
shift, the 8,672-byte address movement preserved the phase history and did not
change the observed outcome. The v4.21 matrix is one execution per tuple, so
it does not estimate variability or establish a causal hardware mechanism.
The [validated summary](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v421-phase-preserving-rotation-summary.md)
and its generator validate raw UART, benchmark, build, firmware, flash, and
baseline-restoration evidence. Radio initialization was absent, all SAFEINFO
receipts showed radio off, and no RF commands were used. The +84 timeouts
occurred before the first scheduled reset, so those two runs executed none;
the +87 passing runs executed both RX-then-TX resets and the canary.

**Failure-path analysis:** five retained +84 operation-652 timeouts from v4.20
and v4.21 have field-for-field identical GDMA snapshots, including when
pre-boundary rotation moves the destination address by 8,672 bytes. All show
1,752 RX/TX start attempts but only 1,751 completion callbacks, state RUN,
zero descriptor errors and zero extmem-rejection status; RX remains unparked
while TX is parked at the post-timeout read. The
[offline comparison](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-timeout-snapshot-comparison.md)
labels these as endpoint observations, not the root cause.

**RX split-geometry analysis:** the pinned IDF helper and the v4.21 build's
32-byte D-cache configuration derive a 4/1,024/24-byte head/body/tail split at
phase 28 and a 1/1,024/27-byte split at phase 31 for each 1,052-byte transfer.
However, v4.20 +84/1085 and +87/1085 phase-28 cells passed with the same
4/1,024/24 geometry. Split lengths alone therefore do not explain the +84
1084 timeout. The
[offline geometry report](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-rx-cache-split-geometry.md)
records all ten v4.20/v4.21 operation-652 cells.

**Next:** add passive software-side records for the actual split-buffer
pointers/lengths and RX/TX link-list heads at selected start attempts, then
emit them after the run. Avoid additional MMIO reads or descriptor-memory
inspection on the time-critical path. Compare one phase-28 timeout against a
phase-28 completed control before selecting another physical arm. Keep the
candidate radio-off and restore the IQTEL2 application after each test.

**v4.22 transaction-geometry instrumentation completed:** one radio-off image
added a software-owned pre-start snapshot at global attempt 1,752, then ran
the +84/1084/0 timeout and +87/1084/0 pass cells on S3-B / COM27. The +84
snapshot records a 4/1,024/24-byte RX head/body/tail split and validates the
operation-652 timeout as **INCONCLUSIVE** for mapped-copy integrity. The +87
snapshot records 1/1,024/27 bytes and the full 5,920-operation epoch passes.
Both have one TX/RX node, four RX link items, successful mount results, and
radio-off restoration. This describes driver setup for each cell; it does not
identify a cause, especially because earlier phase-28 PASS cells share the
analytically derived split lengths. The detailed
[transaction-geometry journal](../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md),
exact artifact, and receipts are linked from [EVIDENCE.md](EVIDENCE.md).

**Cross-board repeat completed:** the exact +84 and +87 cells ran on S3-A / COM16
with the same verified image used on S3-B / COM27. Both boards produced the
operation-652 +84 timeout with captured 4/1,024/24-byte RX geometry and the
5,920-operation +87 PASS with 1/1,024/27-byte geometry. All four candidate
flashes and IQTEL2 app-only restores passed; SAFEINFO verified radio off after
each run. This establishes repeatability across the enrolled pair, not a cause.

**Same-image phase-28 follow-up completed:** v4.20.1 transaction instrumentation
on S3-B / COM27 measured the +84/1085/4 PASS and +84/1084/0 timeout with the
same 4/1,024/24-byte split, node/link counts, mount results, and phase at
attempt 1,752. The PASS completed 5,920 operations with CRC `1A4E76D8`; the
timeout at operation 652 remains **INCONCLUSIVE** for copy integrity. The
absolute destination addresses differ by 4,992 bytes, and stride, pre-rotation,
and phase history also differ. The timeout endpoint and transaction geometry
match the retained v4.21 +84 timeout, supporting repeatability but not
causation. See the [comparison receipt](../evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.md)
and [transaction-geometry journal](../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md).

**Source trace and predecessor lead completed:** the pinned path from the
application mapping through `mcp_gdma_memcpy()`, RX head/body/tail splitting,
link mounting, RX-then-TX start, RX EOF merge, and callback publication is
documented in the [transaction-geometry journal](../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md).
The same-image PASS and timeout physically measured identical operation-652
geometry. Reconstructing the acknowledged mapping projects different
operation-651 addresses and cache splits: the timeout predecessor is
`0x3C0DCD40` with 0/1,024/28 bytes; the PASS predecessor is `0x3C0DE0BF` with
1/1,024/27 bytes. These operation-651 values are source-derived, not captured
physical measurements. The [offline crossover plan](../evidence/offline/s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.md)
shifts that predecessor by one byte while preserving each physically measured
operation-652 target. The change also shifts the predecessor address and the
inter-write gap, so it tests a group of adjacent-operation effects rather than
isolating a cache or silicon mechanism.

**v4.23 milestone completed:** the preregistered operation-651 bias crossover
ran four cells on S3-B / COM27. Both 1084/rotation-0 bias settings timed out
at mapped operation 652 (**INCONCLUSIVE** copy integrity); both 1085/rotation-4
settings passed the CRC-checked 653-operation prefix. Candidate installation,
app-only IQTEL2 restoration, and radio-off verification passed for all cells.
The two outcomes replicated across predecessor biases, while the absolute
operation-652 address differed by 4,992 bytes at the same phase and RX split.
The result does not isolate stride, rotation, address sequence, or PSRAM/DMA
mechanism. See [EVIDENCE.md](EVIDENCE.md) and the
[operation-651 journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md).

**v4.24 milestone completed:** all four planned stride/rotation cells ran on
S3-B / COM27 at fixed operation-652 destination `0x3C0DE4FC`, phase 28, RX
split 4/1024/24. Both stride-1085 cells passed the CRC-checked 653-operation
prefix across rotations 0 and 4. Both stride-1084 cells timed out at operation
652 and remain **INCONCLUSIVE** for copy integrity. All installs, app-only
restores, and radio-off checks passed. The first allocation-capacity mismatch
was rejected before mapped DMA and restored safely. See the
[v4.24 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v424-op652-fixed-target-comparison.md),
[validator](../specimens/s3-psram-probe/summarize_v424_op652_fixed_target.py),
and [research journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md).

**v4.25 milestone completed:** the matched-predecessor matrix fixed operation
651 at `0x3C0DE0C0` / RX split 0/1024/28 and operation 652 at
`0x3C0DE4FC` / RX split 4/1024/24, with a 32-byte gap. On S3-B / COM27 both
stride-1084 cells timed out at op652 (**INCONCLUSIVE** copy integrity) and both
stride-1085 cells passed the CRC-checked 653-operation prefix, repeating at
pre-rotations 0/4. All four restores and radio-off checks passed. The initial
host-side mode rejection was before host GO and DMA and is classified as a
tooling event. See the [v4.25 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison.md),
[validator](../specimens/s3-psram-probe/summarize_v425_op651_matched_predecessor.py),
and [journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md).

The full four-cell disposition has now replicated on S3-A / COM16 using the
same image; the current baseline/radio-off state passed a read-only preflight
before flashing. See the [S3-A cell summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison-S3-A.md)
and [two-board comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-s3-pair-replication.md).
These are two-board replicates of the two distinct stride address schedules:
when op651 is fixed, pre-rotation 0/4 is absorbed by the base shift and does
not make another operation-index history.

**v4.26 completed:** the grouped and alternating local histories both passed
the bounded mapped prefix on S3-A / COM16 and S3-B / COM27. Every run held
operation 651 at `0x3C0DE0C0` / RX split 0/1024/28 and operation 652 at
`0x3C0DE4FC` / RX split 4/1024/24, with the same 32-byte gap. The schedules
differed only at mapped operation indices 622–634. All four runs checked 653
operations through index 652 with CRC `76C6B656`, zero data/guard/GDMA errors,
and verified radio-off IQTEL2 restores. See the [receipt-validated pair
comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v426-op651-local-history-order-comparison.md)
and [summary generator](../specimens/s3-psram-probe/summarize_v426_local_history_order.py).
The 14/19 μs timing differences are descriptive single-run deltas, not a
performance finding.

**v4.27 completed:** early (pitch steps 100–115) and late (620–635) placements
of the same eight 1,085-byte pitches passed the 653-operation prefix on S3-A /
COM16 and S3-B / COM27. All cells held operation 651 at `0x3C0DE0C0` / RX split
0/1024/28 and operation 652 at `0x3C0DE4FC` / RX split 4/1024/24, with a
32-byte gap. Every mapped CRC was `76C6B656`; data, canary, RX-start, and
descriptor error counts were zero. The radio-off baseline passed preflight and
was restored after every cell. The receipt-validated [four-cell
comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.md),
[summary generator](../specimens/s3-psram-probe/summarize_v427_history_window_relocation.py),
and [offline plan](../evidence/offline/s3-psram-copybench-20261203-v427-history-window-relocation-plan.md)
preserve the measurements. The exact radio-off candidate image is
[v4.27](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.27.0-op651-history-window-relocation-v3.7-control.bin),
SHA-256 `B4498E9727FC60DE9DE8BA63A7B35FE9699F80BB76826FFB62230363E08BC3F7`;
its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.27.0-op651-history-window-relocation-v3.7-control.json)
records the pinned ESP-IDF v5.5.5 GDMA v3.7 build.

Late-minus-early elapsed-time deltas were -265 μs on S3-A and -270 μs on
S3-B over approximately 426.8 ms. These are single-run, fixed-order
observations and do not establish a performance effect. The schedules have
the same cumulative eight-byte change but relocate the altered address history
across operations 109–635; neither schedule reaches the full 5,920-operation
epoch or its next boundary.

Two failed S3-B attempts are retained outside the passing comparison. The
first exposed a host verifier `observed_caps` initialization defect after a
verified app write; IQTEL2 restoration passed and no benchmark ran. The next
candidate passed verification but its five-second host-ack gate expired before
any DMA; restoration passed. The v4.27 host runner now sends the exact
setup-derived layout command while the device independently checks it against
its live addresses before DMA, then validates the reported layout before
accepting results. Both no-DMA failures remain linked from the comparison.

**v4.28 completed; physical disposition INCONCLUSIVE.** The 16-step pitch
window was moved to steps 0–15. Two runs on each board (S3-A / COM16 and S3-B /
COM27) passed the 1,099-operation deterministic baseline, then timed out at
mapped operation 652 at `0x3C0DE4FC` / phase 28. The timeout signature was
identical in all four runs: 1,751 callbacks, no semaphore-give failures, and a
5,000 ms callback timeout. No mapped-prefix CRC or canary result was produced.
Each app-only candidate flash and IQTEL2 radio-off restore passed. See the
[receipt-validated v4.28 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v428-op651-head-pitch-window-comparison.md),
[summary generator](../specimens/s3-psram-probe/summarize_v428_head_pitch_window.py),
[offline address plan](../evidence/offline/s3-psram-copybench-20261203-v428-head-pitch-window-plan.md),
and [v4.28 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin)
(SHA-256 `8E1500B09B9DEE6ADED95732B8F06CAED746571C96FDD5E983BA35E4D42793CB`).

The v4.28 head schedule changes the v4.27 early-window address history at
operations 9–115 and the late-window history at operations 9–635, while
preserving mapped base, operation-651/652 endpoints, splits, and allocation.
This repeated contrast is schedule-associated evidence only: v4.27 and v4.28
used different firmware profiles/images, so image/code layout remains a
confound. The mapped run did not produce an integrity result. The v4.28 host
runner also had a metadata-only flag defect (`history_window_relocation_control`
was true for head mode); the source now reports the separate head control
correctly, while the original receipts remain unchanged.

**v4.29 completed; overall physical disposition INCONCLUSIVE.** One exact
radio-off firmware image exposed head, early, and late histories at runtime.
Each history ran twice on both S3 boards in the preregistered counterbalanced
order. All twelve deterministic baselines passed with CRC 76505282, all
candidate app flashes and radio-off baseline restores passed, and all live
layouts and host acknowledgments matched the independent oracle. The four early
and four late cells passed the 653-copy prefix through operation 652 with CRC
76C6B656 and intact canaries. All four head cells timed out at operation 652
(0x3C0DE4FC, phase 28) after 1,751 callbacks and zero semaphore-give failures;
they have no mapped integrity result and remain INCONCLUSIVE. All four then
issued the firmware's fail-safe software restart while DMA might still own
buffers; radio-off SAFEINFO returned after restart and the wrapper restored the
baseline. See the
[receipt-validated twelve-cell comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-window-comparison.md),
[strict summarizer](../specimens/s3-psram-probe/summarize_v429_runtime_history_window.py),
[offline preregistration](../evidence/offline/s3-psram-copybench-20261203-v429-runtime-history-window-plan.md),
and [v4.29 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.29.0-op651-runtime-history-window-crossover-v3.7-control.bin)
(SHA-256 F3ABD7102EB3262D77D9CA9CE716D89B76B9D4DEE8ED050B3C1F7102498EAD09).

This same-image crossover strengthens the association between the selected
address history and operation-652 completion relative to the v4.27/v4.28
comparison, which used distinct firmware images. It does not prove that
history alone caused the timeout or identify a GDMA, PSRAM, cache, or silicon
mechanism. This remains bounded-prefix evidence; the full 5,920-operation
epoch and next boundary were not reached.

The [receipt-derived trace analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-trace-analysis.md)
confirms the four head runs ended with the driver still in MCP_FSM_RUN and the
operation-652 transaction still present; successful early/late snapshots were
MCP_FSM_IDLE after all starts completed. Head RX raw status was 0x21 (IN_DONE
and FIFO-full-watermark bits) with no descriptor error. The 259 mount-result
value in completed snapshots is the ESP_ERR_INVALID_STATE absence sentinel
because no current transaction remained; head's zero is the active
transaction's successful mount result. This does not identify why completion
stalled. All twelve runs also retained three invalid pre-start slots because
v3.7 captures attempts 1755, 1757, and 2854, beyond this prefix's final start
attempt 1752.

**v4.30 completed; overall physical disposition INCONCLUSIVE.** The exact
radio-off v4.30 image ran the preregistered six-cell head/early/late crossover
on each S3 board. All twelve baselines, candidate identity checks, and
radio-off IQTEL2 restores passed. Early and late each passed all four bounded
prefixes through operation 652; all four head cells timed out and remain
INCONCLUSIVE for mapped-copy integrity. The new immediate pre-start snapshot
at attempt 1752 was identical across all twelve cells, including driver FSM,
RX/TX interrupt state, FIFO state, descriptor pointers, parked flags, and
successful mount results. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-comparison.md)
links the exact image, build receipt, preregistration, and all raw receipts.

**v4.31 completed; overall physical disposition INCONCLUSIVE.** The exact
radio-off image added a read-only register snapshot immediately after both
`gdma_start()` calls returned for attempt 1752. All twelve counterbalanced
cells passed candidate verification and radio-off IQTEL2 restoration. Early
and late each passed all four bounded prefixes; all four head cells timed out
at operation 652 and remain INCONCLUSIVE for mapped-copy integrity. The
pre-start snapshot remained identical across all boards and histories.

The post-start snapshots exposed one repeatable history association. Both
start calls returned zero, and the sampled FSM, interrupt, TX FIFO, descriptor,
and parked fields matched. The RX `INFIFO_STATUS` differed: every head cell
reported 20 L1 FIFO bytes with full=0, while every early/late cell reported 24
bytes with full=1. The field decode follows the ESP32-S3 register definitions
in the pinned ESP-IDF v5.5.5 `gdma_reg.h`. This locates a state difference
after submission but does not show that FIFO occupancy caused the later
timeout. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry2-comparison.md)
links all twelve run, UART, flash, and restoration receipts.

The first v4.31 attempt is retained as `PREFLIGHT_BLOCKED_NO_WRITE`: the host
flash helper omitted the v4.31 choice from its CLI. It stopped before serial
or device access. The corrected retry added the mode and a regression test.

**v4.32 completed; overall physical disposition INCONCLUSIVE.** The exact
radio-off image added one read of RX `INFIFO_STATUS` after the RX
`gdma_start()` returned and before TX start, retaining the v4.30 pre-start and
v4.31 after-both snapshots. All twelve candidate checks, radio-off preflights,
and IQTEL2 restores passed. Early/late prefixes passed 8/8; all four head
cells timed out at operation 652 with no mapped CRC/canary and remain
INCONCLUSIVE for copy integrity. The pre-start and pre-TX RX FIFO values were
identical in all twelve cells: 0 bytes, empty. After both starts, head read 20
bytes/not-full and early/late 24 bytes/full. Thus the repeated state difference
appears between the pre-TX read and the post-start sample, but the evidence
does not prove that `gdma_start(TX)` caused it; asynchronous time elapses and
the extra register read may perturb timing. The
[receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-retry1-comparison.md)
links all twelve raw receipts. The first attempt remains preserved as
`PREFLIGHT_BLOCKED_NO_WRITE`: the helper rejected the v4.32 mode before serial
or device access; the corrected retry added the missing CLI choice and test.

**Next discriminator:** take one read of RX `INFIFO_STATUS` inside the TX
`gdma_start()` path immediately after the hardware start write and before the
TX channel critical section exits, retaining the existing pre-TX and
after-both reads. The pinned driver has only channel validation, a short
spinlock, the HAL start write, unlock, and return in this interval. This
instrumented capture can distinguish a state already visible just after the
TX start write from one that appears after the driver returns. Keep the same
runtime history, fixed target, and radio-off restoration; do not infer
causality from a sampled status register.

**v4.33 completed; mapped-copy result remains INCONCLUSIVE.** The two-board,
12-cell radio-off run passed candidate verification, preflight and IQTEL2
restoration in every cell. Early/late passed 8/8 bounded prefixes; all four
head cells timed out at operation 652 without a mapped CRC/canary result. The
new inside-TX-start RX FIFO read was 24 bytes/full in every history. The later
after-both read retained the existing split: head 20 bytes/not-full (4/4),
early/late 24 bytes/full (8/8). Thus the first observed separation lies after
the inside-lock read and before the after-both snapshot. The additional MMIO
read may perturb timing, so this brackets a state association but does not
establish cause. See the [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-comparison.md),
[image/build and source details](../specimens/s3-psram-probe/README.md#v433-attempt-1752-tx-start-rx-fifo-sample--2026-12-03).

**Next discriminator:** add a single RX FIFO status read immediately after
the TX channel critical section exits and before the instrumented start
function returns. Retain the inside-lock and after-both reads, using the same
counterbalanced two-board schedule and radio-off restore. This tests whether
the head-history difference is visible at unlock or only later; it cannot
identify causality by itself.


## S3 PSRAM v4.34 — post-unlock FIFO sample complete

The v4.34 radio-off build added an attempt-1752 RX FIFO read immediately after TX lock exit. Across twelve counterbalanced cells, stage 2 (inside TX start) and stage 3 (after unlock) were 24 bytes/full throughout. Stage 4, after both start calls returned, separated head history (20 bytes/not-full) from early/late (24 bytes/full). Early/late passed all eight bounded prefixes with CRC `76C6B656`; four head cells timed out at operation 652 and remain INCONCLUSIVE for mapped-copy integrity.

The first two setup-only attempts exposed a 65,536-byte live mapping shift on both boards. The host pre-DMA gate rejected the stale v4.33 target and automatic restoration passed. The v4.34 run then used the matched pair target `0x3c0ee4fc`, preserving the operation splits and 32-byte gap. All candidate flashes and radio-off restores passed; no RF operation occurred. Details and per-cell receipts are in the [v4.34 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison.md) and [specimen record](../specimens/s3-psram-probe/README.md#v434-attempt-1752-post-unlock-rx-fifo-sample--2026-12-03).

## S3 PSRAM v4.35 — caller-return FIFO sample complete

The v4.35 radio-off build added an attempt-1752 RX `INFIFO_STATUS` read immediately after the staged TX-start helper returned. Both boards matched the fixed target in setup-only checks: mapped base `0x3c041c24`, operation 651 `0x3c0ee0c0`, operation 652 `0x3c0ee4fc`, and the expected split/gap geometry. Across twelve cells, stages 2 and 3 remained 24 bytes/full. Stage 4 after helper return and stage 5 after both start calls separated head (20 bytes/not-full) from early/late (24 bytes/full). The first observed mode split is now bounded between stage 3 and stage 4.

Early/late passed all eight prefixes through operation 652 with CRC `76C6B656`; all four head cells timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped-copy integrity. All twelve candidate flashes and radio-off restores passed. No RF operation occurred. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-comparison.md) and [specimen record](../specimens/s3-psram-probe/README.md#v435-attempt-1752-caller-return-rx-fifo-sample--2026-12-03) retain all cell evidence.

## S3 PSRAM v4.36 — pre-return FIFO sample complete

The v4.36 radio-off build added a stage-4 RX `INFIFO_STATUS` read immediately before the staged TX-start helper returns; the caller-return and after-both samples are now stages 5 and 6. Setup-only calibration passed on S3-A and S3-B at mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, splits `[0,1024,28]` / `[4,1024,24]`, a 32-byte gap, and a 1,197,432-byte destination allocation.

Across twelve counterbalanced cells, the first history split was already visible at stage 3 after TX unlock: head was 20 bytes/not-full in all four cells, early/late 24 bytes/full in all eight. Stages 4–6 retained the same split, so the new sample did not narrow the interval. Compared with v4.35, all four head cells changed at stage 3 from 24/full to 20/not-full while stages 2, post-return, and after-both matched. Because v4.35 and v4.36 are different images, that is a cross-build observation, not proof that the added read caused the shift.

Eight early/late bounded prefixes passed with CRC `76C6B656`; all four head cells timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped-copy integrity. All twelve candidate flashes and radio-off baseline restores passed. No RF operation occurred. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v436-runtime-history-tx-pre-return-rx-fifo-1752-confirmed-target-comparison.md) and [specimen record](../specimens/s3-psram-probe/README.md#v436-attempt-1752-pre-return-rx-fifo-sample--2026-12-03) link the per-cell evidence.

**Next:** bisect the stage-2-to-stage-3 interval with one attempt-1752 RX FIFO read late in the TX start critical section, immediately before unlock. Retain the inside-start and post-unlock reads, same target and counterbalanced history schedule, radio-off preflight, and per-cell restore. Treat the extra MMIO read as a timing perturbation; head timeouts remain INCONCLUSIVE unless mapped integrity is verified.

## S3 PSRAM v4.37 — pre-unlock FIFO sample complete

The radio-off v4.37 image added one RX FIFO-status read immediately before TX lock exit. Setup-only calibration passed on S3-A/COM16 and S3-B/COM27 at mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, the same 0/1024/28 and 4/1024/24 splits, 32-byte gap, and 1,197,432-byte allocation.

Across twelve counterbalanced cells, stages 2 and 3 remained 24 bytes/full for head, early, and late histories. Stage 4 first separated head (20 bytes/not-full) from early/late (24 bytes/full). Eight early/late prefixes passed with CRC `76C6B656`; four head cells timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped-copy integrity. All candidate flashes and radio-off restores passed; no RF operation occurred. Existing stage signatures matched v4.36 under the documented stage correspondence. The extra MMIO read perturbs timing, so the result localizes an observation boundary without establishing a cause.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison.md), [specimen record](../specimens/s3-psram-probe/README.md#v437-attempt-1752-pre-unlock-rx-fifo-sample--2026-12-03), and [v3.15 patch manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.15-tx-pre-unlock-rx-fifo-1752-manifest.json) preserve the measurements. The v4.38 same-image observer A/B below completed that proposed follow-up.

## S3 PSRAM v4.38 — same-image pre-unlock observer A/B complete

The radio-off v4.38 image adds an idle-only `OP651TXPREUNLOCK` switch for the stage-3 RX FIFO read. Both boards passed fresh setup-only target calibration at mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, the registered split/gap geometry, 653 operations, and 1,197,432-byte allocation.

All 24 counterbalanced capture cells completed with candidate verification and IQTEL2 restoration. Sixteen early/late cells passed the mapped prefix with CRC `76C6B656`, zero data errors, and intact canaries. Eight head cells timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped-copy integrity. For all twelve matched observer-on/off pairs, stage 2 and stages 4–7 had identical raw FIFO values and sample indices, and the two arms had the same copy outcome. Enabled stage 3 saw 24 bytes/full in every capture; disabled stage 3 was not read.

The history split is visible at stage 4: head measured 20 bytes/not-full; early/late measured 24 bytes/full. The stage-3 observer did not change retained samples or outcome in this experiment. At the full stage-7 snapshot, the only head-versus-early/late field difference was RX `INFIFO_STATUS`; sampled interrupt, EOF, prefetch, FSM, parked, TX FIFO, and external-memory-rejection fields matched. The link-head values are software list bases rather than hardware descriptor cursors. This does not exclude timing effects between samples or identify why operation 652 times out. Radio initialization was absent; no RF operation occurred.

See the [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-confirmed-target-comparison.md), [strict summarizer and focused test](../specimens/s3-psram-probe/summarize_v438_tx_pre_unlock_observer_ab_1752.py), [plan](../evidence/offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan.md), and [v3.16 patch manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json). The attempt-level timeout receipts record 1,752 start attempts, only 1,751 RX and TX EOFs, and zero start/descriptor errors. The subsequent v4.39 run records descriptor state at attempt 1752; see the comparison below. Keep RF disabled and preserve head timeouts as INCONCLUSIVE until mapped integrity exists.

## S3 PSRAM v4.39 — attempt-1752 descriptor capture complete

The v4.39 two-board, 12-cell radio-off capture added bounded RX/TX descriptor snapshots to the history-window experiment. Eight early/late prefixes passed with CRC32 `76C6B656`; all four head cells timed out at operation 652 after 1,751 RX/TX EOF callbacks and remain INCONCLUSIVE for mapped-copy integrity. Every candidate flash and IQTEL2 restore passed, with radio off verified after all cells. No RF operation occurred.

The pinned ESP-IDF descriptor format identifies bit 31 as owner (CPU=0, DMA=1) and bit 30 as RX success EOF. Completed snapshots show CPU-owned RX/TX descriptors and RX EOF set. The head timeout snapshots show RX descriptor 0 CPU-owned, the following RX descriptors and TX still DMA-owned, and the RX tail EOF bit clear. Addresses and buffer/link fields repeat across both boards. This is consistent with an unfinished operation but does not identify what stopped progress; snapshots are task-context and not atomic.

## S3 PSRAM v4.40.1 — attempt-1752 state-register capture complete

The radio-off v4.40.1 image (`D9B8EEF6E732D2004A89DD23A1294C78CD88B0E7FC725F8FAF1072847E6FE737`) added raw RX `IN_STATE` and TX `OUT_STATE` values to the v4.39 descriptor snapshot. Both boards passed setup-only calibration before the 12-cell capture: operation 651/652 and mapped base matched, RX split/gap geometry was exact, allocation remained 1,197,432 bytes, and the setup path ran zero DMA trials. Every capture restored the enrolled IQTEL2 image and verified radio off.

Eight early/late cells passed the 653-operation mapped prefix with CRC32 `76C6B656`; four head-history cells timed out at operation 652 and remain **INCONCLUSIVE** for mapped-copy integrity. All 12 raw RX/TX low18 descriptor-address fields matched addresses in the captured descriptor inventory: RX `0x2CB28`, TX `0x2CAE8`. The complete raw-word pair differed consistently by outcome: RX/TX `0x002ECB28` / `0x0022CAE8` in all four head timeouts and `0x0002CB28` / `0x0002CAE8` in all eight completed prefixes. The pinned GDMA definition marks bits 19:18 and 22:20 reserved. Preserve the pattern as observed raw data; do not decode it as a state field. A task-context snapshot neither freezes GDMA nor explains the timeout.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v440-state-registers-1752-confirmed-target-comparison.md) has JSON SHA-256 `5A9DF44EC52B42532361626751C28943842A0ABF33869BD28B0312D47880D017` and Markdown SHA-256 `E7E25186418228585F7369BF05894A3D97C8898A7CA6A89ED5277403DE1E12EF`. The [summarizer](../specimens/s3-psram-probe/summarize_v440_state_registers_1752.py), [focused tests](../tests/test_s3_psram_v440_state_registers.py), [plan](../evidence/offline/s3-psram-copybench-20261203-v440-state-registers-1752-plan.md), [image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.40.1-state-registers-1752-compact-caps-v3.18-control.bin), [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.1-state-registers-1752-compact-caps-v3.18-control.json), and [v3.18 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.18-state-registers-1752-manifest.json) retain implementation identity and raw per-cell receipts.

**Next:** add bounded repeat snapshots after operation 652 completes or times out, at preregistered delays, without inserting reads into the start/ISR path. Compare state-word and descriptor changes for head versus early/late histories on both boards. Keep reserved fields raw and keep head timeout integrity **INCONCLUSIVE**.

## S3 PSRAM v4.40.4 — delayed state-only replication complete

The v4.40.4 radio-off image (SHA-256 `53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21`) completed the planned 12-cell post-result capture on S3-A and S3-B. Eight early/late cells completed two copies each; four head cells each completed one copy, then timed out on the next at operation 652 with 1,751/1,752 callbacks. All 20 completed copies passed CRC, guard and data-error checks. The four second-copy timeouts remain **INCONCLUSIVE** for copy integrity. All candidate restores passed and verified radio off; radio initialization and RF operation were absent.

All 48 scheduled state-only samples parsed and passed their deadline/order checks. The low18 descriptor address stayed RX `0x2CB28` / TX `0x2CAE8`; raw upper bits differed consistently between the completed and timed-out outcomes, while the pinned register definition labels those fields reserved. Retain the correlation without assigning a meaning or cause. See the [receipt-validated capture](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison.md), [expanded derived analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison-detail.md), [plan](../evidence/offline/s3-psram-copybench-20261204-v4404-post-result-state-only-plan.md), [firmware](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json). The detail JSON SHA-256 is `6B9C9631CCF33CA3E0ECBDB30279C4DBE5AAF373ECBAD0DE372E17D1B7D53380`.

**Next:** use the observed completed-versus-driver-current descriptor distinction to prepare a single-factor post-timeout recovery experiment. Preserve a pre-recovery sample, invoke only a documented selected-channel reset through the existing strict-idle gate, then record reset disposition and descriptor controls. Keep the attempt-1752 start and ISR paths unchanged; do not force a reset if the driver rejects the state, and keep timeout copy integrity **INCONCLUSIVE**.

## ESP32-S3 v4.41.0 — post-result descriptor replication complete

The radio-off [v4.41.0 firmware](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin) (267,664 bytes; SHA-256 `AD5477D62CE70C5D66981E08F12CA448BA197F66634F095F1843A07AA723700E`) completed the same 12-cell, two-board history matrix as v4.40.4. All 12 candidate writes and IQTEL2 restores passed with radio off. Eight early/late cells passed two copies; four head cells passed one copy and timed out on the second at operation 652 after 1,751/1,752 callbacks. All 20 completed copies passed CRC, guards, and data-error checks; the four timeout copies remain **INCONCLUSIVE**. No RF operation occurred.

Completed-copy throughput ranged from 1,606,937 to 6,069,759 bytes/s (median 6,068,803.5 bytes/s) in these short instrumented trials; this is not a sustained bandwidth qualification.

All 48 delayed samples parsed at or after the requested 0, 10, 100, and 1000 ms deadlines. The four head timeout cells retained a valid driver-current descriptor snapshot (`current_start_attempt=1752`, `active_transaction=true`) and no completed-operation-652 snapshot. The eight complete cells retained a valid completed-operation-652 snapshot and no driver-current snapshot. Across all 96 valid RX/TX descriptor lists, the two internal read passes matched, all lists were non-truncated, and capture errors were zero. Their control-word sequences reproduce the prior descriptor-owner distinction: completed RX owners are CPU/CPU/CPU/CPU with `suc_eof` at index 2 and completed TX owner is CPU; head-timeout RX owners are CPU/DMA/DMA/CPU with no `suc_eof` mark and TX owner is DMA. These are delayed task-context observations, not a frozen GDMA state or cause of failure.

See the [receipt-validated capture](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison.md), [descriptor analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison-descriptor-analysis-v2.md), [plan](../evidence/offline/s3-psram-copybench-20261204-v4410-post-result-descriptors-plan.md), [firmware](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.json). The analysis JSON SHA-256 is `CC66808D46DC4D7B348D81F0D6B8FDEE6F52C723C2C1E09961C95D74E1F97F4F`.

## S3 PSRAM v4.42.0 — strict-idle reset discriminator complete

The [v4.42.0 radio-off image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.bin) (`2486B09FF2588BCA0DB8A00142C238DE49848F49E41009B4CE9C65F4895BFF53`) added a single call to the existing RX-only reset API after the final 1000 ms task-context sample. The 12-cell S3-A/S3-B campaign produced 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`; all 20 completed copies passed integrity checks, and all candidate installs restored the radio-off IQTEL2 baseline. The four head-history second copies again timed out at operation 652 after 1,751/1,752 callbacks.

The API returned `ESP_ERR_INVALID_STATE` (259) in all four active head-timeout cells and did not issue a reset; the driver-current transaction remained active afterward. It returned success with RX reset result zero in all eight completed early/late cells, where the immediate snapshot remained idle. This confirms that the strict guard rejects reset while the transaction is active. It does not explain the missing callback or qualify a recovery path. Do not force a reset through that guard.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.md), [plan](../evidence/offline/s3-psram-copybench-20261204-v4420-post-result-descriptors-plan.md), [summarizer](../specimens/s3-psram-probe/summarize_v4420_post_result_descriptors.py), and [focused regression](../tests/test_s3_psram_v4420_strict_idle_rx_reset.py) retain receipts and validation. Source review shows all four timeout receipts have 1,752 starts, 1,751 RX/TX EOF callbacks, and RX raw status `IN_DONE | INFIFO_FULL_WM` with neither successful nor error EOF pending. The RX callback is dispatched only for a successful/error EOF status; therefore the current evidence favors a missing EOF event at the timeout snapshot over a callback lost after dispatch. `IN_DONE` is per descriptor, not proof that the complete four-descriptor receive link finished. The TX raw `OUT_DONE | OUT_TOTAL_EOF` bits were already present before start 1752 and are not a valid per-attempt signal. See the [ESP32-S3 TRM, GDMA interrupt definitions](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=367).

**Completed in v4.43.0:** the 12-cell capture reproduced the four active head timeouts and added four delayed raw/masked RX/TX interrupt snapshots, live enable masks, and EOF counts while preserving the transfer start/ISR behavior. The result and next discriminator follow.

## S3 PSRAM v4.43.0 — interrupt status and strict-idle response captured

The radio-off [v4.43.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.bin) has SHA-256 `5BCDB827E81C069C9A42384723E36DECD38D0B13B9ABDF3847D80A702C0E1191`; its build receipt SHA-256 is `4A666EA6ED76A9FF31E858D344BCA6DB7205C2E2744D6DCB00440BCD413C3C2E`. The image uses quad PSRAM at 40 MHz and omits radio initialization.

Fresh exact-image setup-only checks passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials and verified radio-off IQTEL2 restoration. The counterbalanced 12-cell capture produced 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`; all 12 cells restored the baseline. All 20 completed copies passed CRC, guards, and data-error checks. The four head-history cells timed out at operation 652 after 1,751/1,752 RX and TX EOF callbacks; the four timeout-copy results remain **INCONCLUSIVE**. No RF operation occurred.

All 48 delayed task-context samples passed order and deadline validation, and all 96 valid descriptor-list observations were non-truncated, error-free, and equal on their two reads. In all four head cells, RX raw pending status was `0x21` (`IN_DONE | INFIFO_FULL_WM`), masked status `0`, and enable mask `0x0E` at 0/10/100/1000 ms and after the reset decision. No `IN_SUC_EOF` or `IN_ERR_EOF` was pending. The last RX EOF callback (`raw=0x23`, `masked=0x02`) predates the timeout snapshot. TX raw status `0x09` (`OUT_DONE | OUT_TOTAL_EOF`) was present before attempt 1752 and is not a per-attempt result. The four head snapshots therefore reproduce a descriptor-done/FIFO-watermark state without the EOF required to finish the receive link, but the task-context samples do not establish when or why it arose.

The strict-idle reset was rejected with `ESP_ERR_INVALID_STATE` (259) in all four active head cells and issued no reset; the eight completed early/late cells were accepted with RX reset result zero. Keep the guard and do not force-reset the active state. Short copy rates were 1,607,189–6,072,342 bytes/s (median 6,071,306), not sustained-bandwidth evidence. See the [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.md) (JSON SHA-256 `7E4C9A40E7F30942942288D428E79E556145C77FCB4E7D0C41914A82D885698C`), [plan](../evidence/offline/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-plan.md), [summarizer](../specimens/s3-psram-probe/summarize_v4430_gdma_interrupt_status.py), [focused test](../tests/test_s3_psram_v4430_interrupt_status.py), and [campaign runner](../specimens/s3-psram-probe/run_v4430_gdma_interrupt_status_campaign.ps1).

**Completed by v4.45.0:** the RX_DONE observer stayed enabled while bounded raw RX descriptor-pointer sampling was toggled on the same radio-off image across eight counterbalanced cells. The successful attempt-1 terminal event produced a register/address pattern consistent with the TRM's final-descriptor case; attempt 1,752 retained a distinct raw pointer and stale last-success EOF association. All cells still timed out at attempt 1,752, remained **INCONCLUSIVE** for copy integrity, and restored radio off. See the [comparison report](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.md) and [specimen journal](../specimens/s3-psram-probe/README.md).

**Next:** build a small radio-off GDMA specimen with explicit one- and multi-descriptor chains. Sample raw pointer registers at a known non-final EOF and a final EOF, then compare the observed fields against descriptor addresses and the pinned TRM/IDF source. Keep the existing attempt-1,752 timeout evidence separate, preserve the strict-idle reset gate, and restore the enrolled baseline after every board run.

## Minimal GDMA EOF chain probe — paired result, 2026-12-04

The follow-on radio-off probe built and ran on both enrolled ESP32-S3 specimens. All 12 short internal-SRAM memory-to-memory transfers passed payload, RX ownership, EOF-count and idle checks. The callback-delivery event and three raw pointer fields mapped to the terminal descriptor in both EOF placements; BF1 mapped to the previous descriptor. Thus the registered middle-descriptor EOF was not reflected by those four callback-facing fields at delivery, even though the complete transfer passed. The derived analysis now classifies transfer integrity and pointer association separately, retaining the original raw captures and their former analyzer result. Both boards were restored to the radio-off IQTEL2 baseline. See the [specimen notes](../specimens/s3-psram-probe/README.md#radio-off-minimal-gdma-eof-chain--paired-physical-result-2026-12-04), [research journal](../research/S3-SPOOL-FOLLOWUP.md#minimal-gdma-eof-chain-probe--short-chain-callback-association--2026-12-04), and [receipt-checked physical comparison](../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/derived-comparison.md).

The result is scoped to a 96-byte three-descriptor chain. It does not resolve the callback-delivery delay versus register semantics, generalize pointer meanings, or explain the independent mapped-PSRAM timeout.

The longer-chain discriminator completed on 2026-12-04. The 16 × 3,072-byte internal-SRAM chain copied all 49,152 bytes in 12/12 trials on S3-A and S3-B. Six early-mark trials and six terminal-mark controls each show the EOF callback's event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 at terminal descriptor 15, with BF1 at descriptor 14. All early-mark transfers pass integrity although their callback-time pointer association mismatches descriptor 1. Both boards restored to the radio-off IQTEL2 baseline. The measurement does not sample the hardware EOF edge and does not explain the mapped-PSRAM timeout; see the [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/derived-comparison.md) and [research journal](../research/S3-SPOOL-FOLLOWUP.md#long-chain-gdma-eof-callback-observation--2026-12-04).

**Completed below:** the bounded observer recorded the pointer set in each `on_recv_done` callback with observer-on and count-only controls on both boards.

## Paired GDMA RX_DONE pointer progression — 2026-12-04

The new radio-off v0.1.0 observer ran three repeats per EOF placement and observer mode on each S3: 24 internal-SRAM AHB-GDMA transfers total. Every 49,152-byte transfer passed content, RX ownership (`0xFFFF`), callback/EOF counts, zero-error, and idle checks. Pointer capture recorded all 16 RX_DONE callbacks without overflow; count-only controls recorded zero snapshots while retaining the same 16 callbacks. No completion or event-count difference was detected. A subsequent matched cycle-count specimen measures the callback-body cost of the pointer observer; see below.

The callback-order pointer sequence was identical across both boards, EOF placements, and repeats. `IN_STATE` low18 and BF0 mapped descriptors 2–15 at callback ordinals 1–14, then descriptor 15 at ordinals 15–16. BF1 mapped descriptors 1–14 and then 14; `IN_DSCR` stopped mapping to a known descriptor after ordinal 13; `IN_SUC_EOF_DES_ADDR` remained zero through ordinal 15 and mapped descriptor 15 at ordinal 16. The callback ordinal is not treated as a descriptor index; register reads follow event dispatch and are not samples at a hardware edge.

Both candidates were installed app-only and both boards restored to the radio-off IQTEL2 baseline. This improves the callback-time map for this internal-memory chain but does not qualify PSRAM traffic or explain the separate mapped-PSRAM timeout. See the [receipt-checked result](../evidence/physical/auxiliary/s3-gdma-eof-progress-20261204/physical-attempt01/derived-comparison.md), [specimen](../specimens/s3-psram-probe/gdma-eof-progress/), and [research journal](../research/S3-SPOOL-FOLLOWUP.md#rx_done-callback-pointer-progression--paired-radio-off-capture-2026-12-04).

## Paired GDMA callback cycle-cost measurement — 2026-12-04

The follow-up radio-off `gdma-eof-cycle-cost` specimen ran on S3-A/COM16 and S3-B/COM27 with the same 16 × 3,072-byte internal-SRAM chain. Three repeats of count-only and pointer-observer arms were collected for both non-final and terminal EOF placement: 24 transfers and 192 matched callback samples. All 24 transfers passed their 49,152-byte integrity, callback/EOF, ownership, zero-error, and idle checks; both boards restored app-only to the IQTEL2 radio-off baseline.

The matched entry-to-after-observer CCOUNT interval measured a count-only median of 7 cycles and observer median of 159 cycles. Observer-minus-count median was **152 cycles (about 0.63 μs at the configured 240 MHz)** in every board/EOF condition, range 152–153 cycles. This interval includes the observer branch, pointer MMIO reads, snapshot stores, and any interrupt preemption. It excludes dispatch delay before the entry read and callback work after the exit read. It is not full ISR latency, transfer duration, PSRAM behavior, or a cause for the mapped-PSRAM timeout.

The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-cycle-cost-20261204/physical-attempt01/derived-comparison.md) has SHA-256 `C7D8481CAA6A62004A55ED6CDE56D5394FA68BAB1076DE5CDE4E22FD943A8C04`; its JSON has SHA-256 `975804714812BC1B9B58A793B2C61BB4CD87DE4FD9016A983EE275CC99B2DECC`. The candidate app SHA-256 is `8BA90B1C3FFB04103541A59C315A716EA52D4C67F1C0525884200F07BC6A3A2A`; build receipt SHA-256 is `837BCFEE8D6834E04A53F5B47A21C962C575FBC8DB59E8685F3B00FBBAC3A16C`. Focused capture/comparison tests pass 6/6, enrollment tests pass 7/7, and `git diff --check` passes (Git reported only existing LF/CRLF normalization warnings).

The requested S3-B v3.6 order-reversed selective-reset pair is already represented by the December 2 capture and a fresh December 3 repeat. Both preserve the TX-first/TX-only reset stall at attempt 1,755 / operation 655 and the RX-second/RX-only reset stall at attempt 2,854 / operation 1,754, with app-only radio-off restoration. They remain **INCONCLUSIVE** for copy integrity and do not establish reset causality. The additional repeat is documented in the [specimen journal](../specimens/s3-psram-probe/README.md#additional-order-reversed-repeat--2026-12-03); further duplicate runs are not the next discriminator.

**Next experiment:** compare a minimal fixed-geometry internal-SRAM versus PSRAM AHB-GDMA descriptor chain with early and terminal EOF placement. Timestamp whole transfers in task context, keep pointer reads out of the callback, and separately validate payload integrity, EOF delivery, ownership, and elapsed time. The target is to test a memory-domain effect without extending the SRAM callback trace into a PSRAM claim. Preserve radio-off startup, app-only writes/restores, and the strict-idle reset guard.

## S3 GDMA burst-size and descriptor-cut sweep — 2026-12-04

The paired radio-off v0.4.0 specimen completed 252 finite transfers across seven 1,052-byte RX partitions, 16/32/64-byte configured bursts, SRAM/PSRAM destinations, three repeats, and S3-A/COM16 plus S3-B/COM27. All 126 SRAM transfers passed. Each board's PSRAM result was 15/21 trials at burst 16, 9/21 at burst 32, and 6/21 at burst 64; all cells were identical over three repeats. The single-descriptor control passed at every burst setting.

In each failed PSRAM split, the second descriptor's bytes associated with the 4 KiB source backing buffer at the next configured burst boundary after the first descriptor. This is a repeatable physical byte pattern that changes with the configured burst; it does not establish the DMA, cache, or PSRAM cause. All 234 corresponding raw segment hashes match across boards. The [comparison report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.md) records the matrix and per-board receipts. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight; no RF path ran.

The candidate image SHA-256 is `707AA5761D1559EF4ABA2DA84F0FA8F8ADA626B90160F4EBB89A2EC3E61D58BC`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-burst-sweep-0.4.0.build.json) SHA-256 is `C0261697E63F4D9DEA7762870C85D3FEC230ADCAE8960917BD6F3955F8BF3CD9`. Focused host validation passed 35/35 tests. The build consumes the full 16 KiB IRAM region, so future interrupt-resident instrumentation must be size checked.

**Next implementation slice:** sweep PSRAM RX destination address phase inside a 64-byte cache line. Use only phases aligned to the selected burst (0/16/32/48 for 16; 0/32 for 32; 0 for 64), and use corresponding internal-SRAM controls. Maintain cache coherency by syncing the full 64-byte-aligned backing allocation before and after DMA while the descriptor uses the offset pointer. Record allocation base, effective pointer phase, actual RX alignment, raw bytes, and per-cell identity. Keep the source, cut, length, EOF placement, and host accounting fixed. This separates destination address phase from the measured cut-plus-burst association.

## Paired radio-off GDMA single-descriptor SRAM/PSRAM sweep — 2026-12-04

The v0.1.5 fixed-length discriminator passed on S3-A/COM16 and S3-B/COM27. Each board ran three repetitions for one 1,024-byte internal-SRAM source into one terminal-EOF descriptor, with SRAM and PSRAM destinations at configured bursts of 16, 32, and 64 bytes. All 36 physical cells passed 1,024/1,024 byte matching, descriptor-owner return, RX/TX EOF, zero errors, and idle checks. App-only candidate writes and IQTEL2 radio-off restores/final preflights passed; no RF operation occurred.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt07/derived-comparison.md) and [JSON receipt](../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt07/derived-comparison.json) retain image, build, per-board capture, restore, and final-preflight identities. The [specimen journal](../specimens/s3-psram-probe/README.md#paired-gdma-srampsram-single-descriptor-burst-sweep--2026-12-04) and [S3 spool follow-up](../research/S3-SPOOL-FOLLOWUP.md) record the result and failed intermediate attempts.

The measured task interval is from before RX start through task observation of RX/TX EOF and both engines idle. It is a 1,024-byte finite memory-to-memory observation, not isolated bus time, sustained throughput, RF acquisition, or proof of general PSRAM DMA feasibility. It shows the previous multi-descriptor PSRAM failure is not reproduced by a single 1,024-byte descriptor under these conditions.

The fixed 1,052-byte matrix completed on S3-A/COM16 and S3-B/COM27 with a corrected raw-byte specimen. All SRAM conditions and the `[1052]` PSRAM condition passed; the three multi-descriptor PSRAM partitions failed on both boards in all three repeats. Overall 30/48 transfers passed and 18/48 failed. Both boards were restored to IQTEL2 radio-off baseline and final-preflighted.

Independent raw capture found matching hashes for all 48 paired descriptor segments. In `[4,1048]` and `[4,1024,24]`, descriptor 1's raw bytes repeatedly matched 1,024 bytes beginning at source-buffer offset 32; `[1028,24]` copied 1,028 expected bytes and left its 24-byte tail sentinel and DMA-owned. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt03/derived-comparison-v2/derived-comparison.md) keeps byte classes and the distinction between a measured byte-pattern association and an unproven GDMA cause. Attempt02's wrong-CAPS deployment failure remains **NOT-RUN** for DMA and is retained with its successful restore.

**Completed below:** the two-board descriptor-cut campaign found a PSRAM pass at the tested 32-byte first cut and failures at the tested 28-byte and other multi-descriptor cuts.

## Paired GDMA descriptor-cut follow-up — 2026-12-04

The radio-off 1,052-byte campaign held the configured burst at 32 bytes and EOF at the terminal RX descriptor, then compared six partitions in both SRAM and PSRAM on S3-A/COM16 and S3-B/COM27. All 36 SRAM transfers passed. PSRAM passed 12/36: three repeats per board for the single-descriptor `[1052]` control and `[32,1020]`. The four other multi-descriptor PSRAM partitions each failed all six paired repeats, for 24 failures. Every board was restored app-only to the IQTEL2 radio-off baseline and final-preflighted; no RF path was present.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.md) validates 72 transfers and 78 matching cross-board raw descriptor-segment hashes. For `[28,1024]`, the second PSRAM descriptor's bytes match source-buffer offset 32; the `[32,1020]` PSRAM chain passes end to end. The evidence narrows the association to this geometry but does not identify a GDMA, cache, or PSRAM cause.

**Completed below:** the 1,052-byte cut sweep found end-to-end PSRAM passes at aligned 32-byte and 64-byte cuts and a repeatable 31-byte internal-SRAM target timeout.

## Paired GDMA descriptor-cut sweep — 2026-12-04

The radio-off, 32-byte-burst campaign ran nine 1,052-byte geometries on S3-A/COM16 and S3-B/COM27, three repeats per memory-domain condition. Overall 66/108 transfers passed. SRAM passed 48/54; the `[31,1021]` SRAM geometry timed out before any RX_DONE or EOF on both boards in all three repeats. PSRAM passed 18/54, consisting of `[1052]`, `[32,1020]`, and `[64,988]` (3/3 per board each). Its other six two-descriptor cuts failed on every repeat.

Raw bytes from failed PSRAM cells associate the second descriptor with source-buffer offsets 32, 64, or 96 according to the next 32-byte boundary after the first cut. The aligned 32- and 64-byte cuts passed end to end. All 96 available corresponding raw segment hashes match across boards; the six timed-out SRAM trials emitted no raw descriptor bytes and are summarized as timeouts. The [receipt-checked result](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) records these scopes separately. Both boards restored app-only to radio-off IQTEL2 and passed final preflight; no RF path ran.

This pattern is consistent with a tested 32-byte boundary relation but does not identify a DMA or cache mechanism. **Completed below:** the paired burst/cut, destination-phase, and source-phase sweeps extend this pattern while preserving raw readback and matched board controls.

## GDMA PSRAM cut/burst/source-phase sequence — current status, 2026-12-04

The burst sweep completed 252 radio-off finite copies on S3-A/COM16 and S3-B/COM27. All SRAM destinations and the single-descriptor PSRAM control passed. In failing PSRAM splits, the second RX descriptor's bytes associated with the next configured burst boundary after the first RX cut; all 234 corresponding segment hashes matched between boards. The result matrix repeated three times per condition.

The destination-phase sweep then varied PSRAM RX pointer phase among burst-compatible offsets while preserving source, cuts, burst, and EOF. Its 420 transfers produced 312 PASS and 108 FAIL. Among conditions with multiple legal phases, all 60 outcome groups and 108 raw segment groups per board were invariant; all 378 cross-board segment hashes matched. Destination phase therefore did not explain the cut/burst outcomes in the tested matrix.

The source-phase sweep varied the internal-SRAM TX pointer while capturing and validating its full 4 KiB backing region. Both boards completed 720 transfers (504 PASS, 216 FAIL); every SRAM destination passed, while PSRAM results repeated the cut/burst pattern. Outcomes and raw bytes were invariant across all 180 four-phase families, and all 360 cross-board paired condition/repeat groups matched. Failed PSRAM segments retained the same logical TX-payload offsets after source pointer phase changed. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.md) has SHA-256 `DF308BE070B228D14E70801B9AFC049D4E73499FDAAD7690D677F3A042B5AE52`.

These are repeatable AHB-GDMA memory-to-memory observations; they do not identify the hardware or cache mechanism and do not qualify RF acquisition or continuous streaming. Each campaign app-only restored both boards to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran.

**Completed:** a direct AHB-GDMA specimen reproduced the pinned IDF split/merge helper for a 1,052-byte payload. Across 108 sequentially paired physical trials (54 per board), the helper passed all 18 tested uses, raw `[28,1024]` PSRAM failed all 18, and all single-descriptor PSRAM/SRAM controls passed. The raw failure's second descriptor associated with source offset 32 at bursts 16/32 and offset 64 at burst 64, with the remaining tail bytes zero-filled. All raw hashes and dispositions matched across 54 cross-board pairs. The complete matrices came from separate S3-A attempt05 and S3-B attempt06 sessions; both boards restored app-only and passed final radio-off preflight. See the [sequential comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.md) and [specimen journal](../specimens/s3-psram-probe/gdma-eof-geometry-1052-idf-cache-split/README.md).

**Completed below:** compare the raw all-PSRAM `[1024,28]` control with the IDF mixed-domain split at the same persistent PSRAM base.

## Same-base raw PSRAM tail control — 2026-12-04

The v0.1.3 radio-off specimen completed 126 validated trials on S3-A/COM16 and S3-B/COM27: 108 PASS and 18 target FAIL. Both the IDF mixed-domain helper and raw all-PSRAM `[1024,28]` passed all 18 trials. Their two segment hashes matched in all 18 within-board burst/repeat pairs, and the shared PSRAM body-base check passed all 18. The only failing cell family remained PSRAM `[28,1024]` (all repeats at bursts 16/32/64); SRAM and single-descriptor controls passed. Cross-board raw hashes and dispositions matched for all 63 paired condition/repeat rows.

For the tested 1,052-byte transfer, the IDF helper's internal stash is not needed for a correct 28-byte terminal tail. This is a bounded finite-copy observation and does not explain the partial-first failure or identify a GDMA/cache mechanism. Both boards were app-only restored to radio-off IQTEL2 and passed final preflight; no RF path ran. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/derived-comparison-v2/derived-comparison.md) and [v0.1.3 specimen record](../specimens/s3-psram-probe/gdma-eof-geometry-1052-idf-cache-split-tail-control/README.md) preserve commands, raw evidence, and identities.

**Completed below:** the shared-allocation gap control preserved the failing PSRAM `[28,1024]` result and captured the aligned gap.

## Shared-allocation gap control for split PSRAM RX — 2026-12-04

The paired v0.1.4 radio-off matrix completed 162 copies: 126 PASS and 36 target FAIL. All 81 cross-board condition/repeat pairs matched in raw hashes and dispositions. Shared-allocation and separate-allocation `[28,1024]` trials had the same outcome and segment hashes across all 36 board/domain/burst/repeat comparisons, so shared allocation did not rescue the tested geometry.

All 18 PSRAM shared-gap trials changed the canary; all 18 SRAM controls left it intact. The PSRAM gap contained payload bytes `[28:offset]`, and segment 2 contained the payload suffix from `offset` through the end of the source followed by zeros. Offsets were 32 at bursts 16/32 and 64 at burst 64. This is a repeated byte-level alignment association; the mechanism remains unproven. Attempt01's command-registration failure remains preserved. Attempt02's raw records are unchanged; v3 offline reanalysis corrects 12 stored S3-A trial classifications affected by an analyzer's shared-SRAM phase assumption.

The [v3 receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v3/derived-comparison.md) has SHA-256 `3A9F5B13B88C45494477F0DA56C50BB4C3159A978D4B8362C8EAF190B421C241`; its JSON SHA-256 is `8B3EFBC64B1DFF76DF33B45C2E4F6D2B0F9140A0DC932DB9D2561385772D124D`. Both boards app-only restored to IQTEL2 radio-off baseline and passed final preflight; no Wi-Fi/PHY or RF path ran.

**Next:** hold the first descriptor at 28 bytes and vary the second descriptor offset independently from burst size, beginning with burst 32 and PSRAM offsets 32/64/96. Capture leading, inter-segment, and trailing guards in the same backing allocation, with matched SRAM controls. This tests whether the observed payload offset follows configured burst rounding or the second destination address.


## Fixed-extent destination-offset sweep — 2026-12-04

The v0.2.1 radio-off specimen fixed every shared backing allocation at 1,152 bytes, then varied the second `[28,1024]` destination pointer across offsets 32/64/96 at burst 32. It retained separate-allocation and single-descriptor controls in PSRAM and internal SRAM. S3-A/COM16 and S3-B/COM27 each completed 30 trials; the paired matrix produced 36 PASS and 24 target FAIL. All 30 cross-board raw-hash/disposition pairs matched, and all 36 within-board separate/shared pairs matched in result and raw segment hashes.

All 18 shared SRAM trials passed with the whole gap canary intact. All 18 shared PSRAM trials failed with the same raw signature at each destination offset: gap bytes `[0:4]` equal source payload `[28:32]`, and segment 2 equals payload `[32:1052]` followed by four zero bytes. The remaining gap bytes at offsets 64/96 remained canary. Moving the destination pointer did not change this signature. This associates the failure with the first 28-byte segment/burst-32 boundary in the tested PSRAM path, but it does not locate the internal address advance or establish a GDMA/cache mechanism.

The [v0.2.1 specimen record](../specimens/s3-psram-probe/gdma-eof-geometry-1052-destination-offset-sweep/README.md) provides reproduction commands. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.md) SHA-256 is `BE1C8B63EAEE1F8F509AE2D143C5FABCC66A48ADD306DF503F4620A86B5807A4`; its JSON SHA-256 is `43A2EB8A02C1F7677B59DD7DCB237E2C9B8C3F6D1641077375CDD50B954699C1`. The 245,280-byte app-only image SHA-256 is `F14BEA7BAC0C6F5659E750B667345CF5892C320A6DC06D28A973E00D41016D3C`; build-receipt SHA-256 is `EDB8625D765908AF34D54919DFDF6A6A9F34DC386D9102D4BD73836AE4C5858F`.

Attempt01 is retained as exploratory evidence but confounded by variable backing extents; v0.2.1 removes that difference. Attempt02 capture headers identify host analyzer 0.2.1. Offline v3 reanalysis with analyzer 0.2.2 corrected the reported expected-gap-length metadata from retained raw UART records; the 60 dispositions and captured bytes were unchanged. Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF, or streaming path ran.

**Completed below:** the fixed-offset burst sweep held the second destination at offset 64 and varied configured burst 16/32/64 in matched PSRAM and SRAM controls.


## Fixed destination offset / GDMA burst sweep — 2026-12-04

The v0.1.0 radio-off specimen held the shared `[28,1024]` second-segment destination at offset 64 within one 1,152-byte allocation and varied configured burst size across 16/32/64. Separate-allocation split and single-descriptor controls ran in PSRAM and SRAM. S3-A/COM16 and S3-B/COM27 completed the full 108-trial matrix: 72 PASS and 36 target FAIL. All 54 cross-board condition/repeat pairs matched in raw hashes and disposition; all 36 within-board separate/shared comparisons matched in result and raw hashes. Every SRAM trial and every single-descriptor PSRAM trial passed; PSRAM `[28,1024]` failed in both separate and shared allocations at every burst.

With destination offset fixed, the PSRAM byte transition tracked configured burst: source offset 32 at bursts 16/32 and offset 64 at burst 64. At bursts 16/32, the first four gap bytes held source `[28:32]`, segment 2 held `[32:1052]` followed by four zeros, and the rest of the gap remained canary. At burst 64, the full 36-byte gap held `[28:64]` and segment 2 held `[64:1052]` followed by 36 zeros. SRAM controls were sequential and preserved their gap canaries. This separates the observed byte association from destination-offset changes, but it does not identify a GDMA/cache/PSRAM mechanism.

The 245,104-byte app-only image SHA-256 is `C1F86A8F4BCBA4236A84A8C61F485DDBE34172A87B7D5B7E48113946FA235265`; its build receipt SHA-256 is `53703E90FC15FBC43634C74CAC12C5C7F99B948250BF94BC8FA3DBF2C27E0682`. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `51D8DFA2160B0185302B2AFB940A3EA538F963D332F2C1BAAFAC47F9BF07869D`; its JSON SHA-256 is `F6389AB2C1D508CB3E88D061B753D86521AD040F56CC91A1FFDE4954594383F1`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY, RF receive, transmission, or streaming path ran. The image uses all 16 KiB of IRAM.

See the [standalone specimen and reproduction commands](../specimens/s3-psram-probe/gdma-eof-geometry-1052-fixed-offset-burst-sweep/README.md), [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-0.1.0.build.json), and [raw per-board evidence directory](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/).

**Completed below:** the paired fixed-offset cut sweep varied the first descriptor length across the 32-byte boundary on both boards.

## Fixed-offset descriptor-cut sweep — 2026-12-04

At configured burst 32 and fixed shared destination offset 64, the 26-condition matrix ran three repetitions on both boards (156 trials): 96 PASS and 60 target FAIL. SRAM passed every condition. PSRAM passed the single-descriptor control and aligned `[32,1020]` split; cuts 24, 28, 33, 36, and 40 failed in both separate and shared allocation forms. All 78 cross-board condition/repeat pairs matched in raw segment hashes and disposition; all 72 separate/shared comparisons matched in result and raw hashes.

For shared PSRAM failures, segment-2 bytes associated with source offsets 32 after cut 24/28 and 64 after cuts 33/36/40; the 32-byte cut passed with the complete gap canary intact. This is finite-copy byte evidence around the boundary. The measured association does not identify the internal GDMA, cache, or PSRAM mechanism.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.md) SHA-256 is `44DA814F489361F7CBC104BB013FF23C4E40F4C81F73B2D989082FEA5BFD210A`; its JSON SHA-256 is `590EFF2C7BA5B144DCF149D2EA5049E879B50303582E988C941F607F196C4474`. The 245,488-byte app-only image SHA-256 is `054B55EB7AB00FDE1C502F3AF4BE27AD9AC4D7A4E9442CAA1AE301671FD8E1A9`; build receipt SHA-256 is `EF055B27512971C1E5689ABD6B64B487DA1E27D18DEAEA60BC9DD2B8205237CC`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran.

Attempt01 is retained as an incomplete capture after candidate deployment; both boards restored. Attempt02 is retained as a post-flash capability-verification failure on S3-A after the application write; S3-A was restored and S3-B was not modified. Attempt03 is a one-board, one-repeat commissioning smoke (16 PASS/10 FAIL) and is not pooled with attempt04. The attempt04 capture records and derived comparison are authoritative for the paired result.

**Completed below:** the paired 29–34-byte microcut sweep resolved the tested PSRAM and SRAM outcomes at one-byte spacing.

## Paired GDMA 32-byte boundary microcut — 2026-12-04

The independently buildable [microcut specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-boundary-microcut-sweep/README.md) held burst at 32 and shared segment-2 destination at offset 64, sweeping first cuts 29–34. The paired attempt04 produced 156 trials: 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched. Sixty pairs contained raw segment bytes and all 60 hash lists matched; 18 matching SRAM timeout pairs had no bytes. All 72 separate/shared outcomes matched; 54 byte-bearing pairs had matching hashes and 18 timeout pairs had no bytes. Raw-data presence was symmetric in every pair.

Shared PSRAM cuts 29/30/31 failed with a repeated source-offset-32 signature and exact predicted gap/segment pattern (6/6 trials per cut). Cut 32 passed 6/6 with its gap intact. Cuts 33/34 failed 6/6 each; the gap held payload `[cut:64]`, and segment 2 associated with source offset 64. Each returned 988 matching source bytes followed by four zeros and 27/26 untouched `0xA5` bytes. Captured source-backing bytes 1052–1055 were `7A FD 80 03`; the returned zeros differed from them. This refines the measured byte signature but does not identify its cause. Shared SRAM cuts 29–31 timed out before callbacks/EOF and produced no raw segment bytes; cuts 32–34 passed.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.md) SHA-256 is `8E781CDF8A7C47C7D86D06FB4D38C4DBA42486E9073615FC4021A6119A24BCFF`; the JSON SHA-256 is `52725078CD32DE967EAEB20D32D9D2486AEAE2B3450815F85E65F127E4B5BA18`. Candidate image SHA-256 is `7BA99B95B2A06B46048F93C304AB0D2C68DB44239C7A014750CD518DE54A4A3D`; build-receipt SHA-256 is `6B6C0D79A0D9F692081FCCEC47701E23A407BBAA53204DB9B6445CBBAC1CA359`. Both boards restored app-only to IQTEL2 radio-off and passed final preflight. No RF or streaming path ran.

The [attempt-dispositions record](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/attempt-dispositions.md) separates commissioning, interrupted, and paired runs. Focused validation passed 6/6 microcut tests and 23/23 flash-enrollment tests; Python compilation passed.

**Completed below:** the paired source-tail boundary check changed the bytes beyond the 1,052-byte TX extent and found no visible read of those bytes.

## Paired GDMA source-tail boundary check — 2026-12-04

The radio-off v0.1.0 specimen completed the 26-condition matrix three times on S3-A/COM16 and S3-B/COM27: 156 trials, 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched, and all 60 byte-bearing cross-board raw segment hashes matched. Both boards restored app-only to the IQTEL2 baseline and passed final radio-off preflight.

The full 4 KiB source backing was revalidated in every trial. The TX descriptor remained exactly 1,052 bytes, so the D0..EF pattern at source offsets 1052–1115 was outside the declared transfer. Across 60 PSRAM split trials, 804 candidate tail positions were inspected; zero matched the tail pattern. Cut 29/30/31 positions held zero bytes; cut 33/34 positions held four zero bytes followed by untouched 0xA5 destination sentinels. This shows no visible read beyond the declared TX extent in this profile. It does not test whether explicitly extending TX by the candidate boundary shortfall would fill the RX descriptor or explain the observed zero/sentinel bytes.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/physical-attempt01/derived-comparison-v4/derived-comparison.md) SHA-256 is 5A2073123247FA1E4A2ED24814C91F3BB390FD34C93C14856AE5F1EBEB9105E7; its JSON SHA-256 is 900B54469DF0FEB2744858B9E44BCFC9F888B15ADBAEDB4C7C20DD842720084B. The 245,520-byte app-only image SHA-256 is 754226840D39ED9652397BD50547BDECCC87A61F252032E16B30A7378E94A6DE; build-receipt SHA-256 is 00215D0F00B866D0D6443E8DE98D689EBE29CC52241E45B80395DF49338F4FF8. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/attempt-dispositions.md) separates the one-board smoke from the authoritative pair and identifies superseded preliminary summaries.

**Next:** hold the RX descriptor matrix and 1,052-byte receive accounting fixed while extending the TX descriptor only by round_up(cut, 32) - cut for PSRAM split cuts. Keep SRAM and zero-extension arms as controls. This tests whether a deliberately transmitted continuation supplies the observed candidate source-offset shortfall without changing the destination geometry.

## Paired GDMA fixed-RX TX-tail continuation — 2026-12-04

The independent v0.1.0 radio-off specimen kept RX at 1,052 bytes and extended only the PSRAM two-descriptor TX stream to the next configured 32-byte cut boundary. The one-board S3-A commissioning smoke completed 26 conditions (10 PASS, 16 target FAIL), then the paired S3-A/COM16 and S3-B/COM27 three-repeat matrix completed 156 trials (60 PASS, 96 target FAIL). Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight.

The full internal source backing was revalidated in every run. Across 60 PSRAM split trials with nonzero extension, all 804 candidate-tail bytes matched the D0..EF source pattern and all 60 sequences were exact across both boards and all repeats. TX lengths for cuts 29/30/31/33/34 were 1055/1054/1053/1083/1082 bytes; RX remained 1052. The cut-32 control has no extension and no candidate tail span. The exact continuation result supports the tested source-offset association and shows the explicitly extended TX stream supplies those bytes. The 96 target FAIL dispositions remain unchanged; all 60 marker-delivery trials are expected to mismatch the original 1,052-byte payload. This finite memory-copy evidence does not identify a GDMA/cache/PSRAM mechanism or qualify radio acquisition.

The [v3 receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/derived-comparison-v3/derived-comparison.md) SHA-256 is 38565FB3B9DDE2D5B04777000D2C58C8554478F261ABBA6C81B0B9529ACFC9EB; JSON SHA-256 is C64579A1C0D0AA85ED3E331BCC94A39B9F7BA59B529FFD6EB685BABC813AE737. The 245,680-byte application image SHA-256 is 35B65B39856AFFEA5A6BACB2154FC5E065B4B456C3001B7E8886C8C7F57B56F1; build-receipt SHA-256 is AC0DC1A1A9589810D5EEDAF0C4682439CF4D764DD4F58C65A641AFF8A8FA2AB8. See the [standalone specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-continuation/README.md) and [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/attempt-dispositions.md). Focused continuation tests passed 5/5, source-tail regressions 6/6, flash enrollment 24/24, and Python compilation passed.

**Next:** hold the 33-byte PSRAM RX cut and destination layout fixed while sweeping TX extension length from zero through the 31-byte boundary, with matched SRAM and exact RX-length controls. The dose-response can determine whether visible source-tail bytes grow one-for-one with the available TX continuation and whether the zero-extension arm reproduces the earlier zero/sentinel signature.

## Paired fixed-cut TX-extension dose sweep — 2026-12-05

The new standalone [radio-off dose-sweep specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-dose-sweep/README.md) held RX at 1,052 bytes, the shared PSRAM destination at offset 64, the first RX cut at 33/1,019, and the configured burst at 32 bytes. It swept TX extension from 0 to 31 bytes and interleaved unchanged-length PSRAM/SRAM controls. S3-A/COM16 and S3-B/COM27 each completed 108 trials (three repetitions of 36 conditions), for 216 physical trials total.

The 192 dose trials showed exact one-for-one marker visibility: for each extension e, all six board/repeat trials had an exact ordered prefix of e bytes at candidate source offset 1,052 / destination segment offset 988. At extension 31, the observed span was D0..EE. A repeatable suffix transition also appeared: for extensions 0–4, zero fill reached only the next four-byte boundary and the remaining scored bytes retained 0xA5; for extensions 5–31, bytes after the marker prefix were zero. The transition occurs between TX lengths 1,056 and 1,057, but this observation does not identify whether the cause is active writing, cache visibility, or buffer handling. Every dose condition remained target FAIL; extension length did not qualify logical payload integrity, and the unchanged-length shared/separate PSRAM split controls also failed. Each board had 9 PASS and 99 FAIL overall: single-descriptor PSRAM and both SRAM controls passed all repeats; separate-allocation PSRAM cut-33 and all shared-PSRAM dose cases failed. Cross-board dispositions matched 108/108 and every byte-bearing paired raw-segment hash matched.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.md) SHA-256 is 9A77975FA2013179CD8DB31A4A157252E4CE3B20B6B443F2E56316C09358E55B; the JSON SHA-256 is F2D9EFD4A3EECE6EA1694441DAFB44766A456EE3EE92B92D187CB7C3EAA63114. Candidate app SHA-256 is D4ED38D6E7EE00A79E70E155F5B51199CAFB7006FB91842388C2BE1A509979E7; build receipt SHA-256 is CE6E106F625A51C4558CE02D84EB672D063717A82A8FCADA2D9D40F4167F7670.

Both boards were restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY or RF path ran. The result establishes dose-dependent marker visibility for this one finite memory-to-memory geometry; it does not identify a DMA/cache/PSRAM mechanism or qualify radio acquisition.

**Next discriminator:** resolve the suffix transition with a destination-prefill crossover. Keep RX/source geometry, TX extension, burst, and cache preparation fixed; repeat extensions 0, 4, 5, and 31 with the entire destination allocation prefilled to 0xA5 or 0x5A in counterbalanced runs on both boards. Capture all destination and gap bytes, RX completion, and descriptor words if the instrumentation fits. Test whether post-marker bytes follow the changed canary or remain zero, while keeping marker visibility separate from payload PASS/FAIL. This remains finite radio-off DMA evidence.

## Paired GDMA destination-prefill crossover — 2026-12-05

The new [radio-off specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-prefill-crossover/README.md) held RX at 1,052 bytes, cut 33/1,019, shared PSRAM destination offset 64, and burst 32 while crossing TX extensions 0/4/5/31 with full-allocation prefills 0xA5/0x5A. Each enrolled S3 completed 24 trials; 48 total target results remained FAIL.

For every extension e, all six board/repetition trials showed exactly e marker bytes at destination offset 1,052. The 27-byte suffix at TX length 1,056 followed either selected canary. At TX length 1,057, the 26-byte suffix remained zero under both canaries on both boards. Extension 0 retained four zero bytes then 27 canary bytes; extension 31 delivered all 31 marker bytes. All 24 paired condition/repetition rows had identical tail data and full-allocation hashes. This is CPU-visible post-synchronization byte evidence for this finite memory-to-memory profile; the cause remains unresolved.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) SHA-256 is 2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555; JSON SHA-256 is 6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125. Candidate image SHA-256 is B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792; build receipt SHA-256 is E9572457535C5F14D8B0CC4E9A003A1874043380E7EE222C2C93F4C0E996A913. Both board applications were restored to the IQTEL2 radio-off baseline and passed final preflight. No RF or Wi-Fi/PHY path ran.

**Next discriminator:** compare full-allocation readback for (1) prefill with no DMA, (2) a CPU-only zero write over the candidate suffix followed by the same cache synchronization, and (3) the existing DMA transfer. If feasible, capture pre-sync and post-sync views plus descriptor state, keeping target transfer status separate from observed bytes.

## Paired GDMA destination-prefill controls — 2026-12-05

The [radio-off controls specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-prefill-controls/README.md) compared DMA extensions 4/5 under full PSRAM destination prefills 0xA5/0x5A with NO_DMA and CPU_ZERO controls. RX stayed 1,052 bytes at cuts 33/1,019, the shared destination offset remained 64, burst remained 32, and the full 1,152-byte allocation was recorded. S3-A/COM16 and S3-B/COM27 each completed eight conditions × three repeats.

Both original capture receipts were retained as-run with host result INCONCLUSIVE: the analyzer incorrectly expected the gap record to repeat a prefill scalar that its wire schema does not carry. The corrected offline analyzer reprocessed the immutable raw bytes and now validates both full matrices. All 24 cross-board condition/repetition pairs match in full-allocation hash and outcome. Each board had 12 DMA target FAIL results, six NO_DMA PASS controls preserving the full canary, and six CPU_ZERO PASS controls writing only `[1057,1083)` to zero. DMA extension 4 suffix bytes followed the selected prefill; extension 5 produced a 26-byte zero suffix under both prefills.

The [comparison report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/comparison.md) records the offline comparison separately from the original receipts. Both boards restored app-only to IQTEL2 and passed final radio-off preflight. No Wi-Fi/PHY or RF operation ran. The control agreement narrows interpretation but does not determine whether DMA wrote zeros or cache/memory visibility produced them.

**Completed below:** the paired explicitly cache-warmed pre-read experiment captured CPU-visible bytes before and after the pinned M2C synchronization while retaining the no-DMA/CPU-zero controls and separate DMA target status.

## Paired GDMA destination-cache residency — 2026-12-05

The standalone [radio-off cache-residency specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-cache-residency/README.md) completed 24 conditions on each enrolled S3. All 24 cross-board condition/repetition pairs matched in full-allocation hash, cache-window snapshots, and target disposition. Each board had 12 DMA target FAIL rows, six passing NO_DMA controls, and six passing CPU_ZERO controls.

All six DMA_WARM snapshots per board retained the prefilled 31-byte cache window before M2C; after M2C the window showed the five-byte D0..D4 source marker followed by 26 zero bytes. The six DMA_COLD pre-M2C snapshots already matched the post-M2C window. No-DMA preserved the canary and CPU_ZERO produced the expected five canary bytes plus 26 zeros. This directly records a cache-residency effect on CPU-visible bytes in this finite PSRAM transfer. It does not identify the writer or explain the suffix zeros; the DMA target status remains FAIL.

The [paired report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md) preserves the raw-receipt hashes and result. Candidate app SHA-256: `DF855DA37D28E6C466569EEBB6E15C5B023BA38C18A57D3A79CE17272391BA71`. Both boards were restored app-only to IQTEL2 and passed final radio-off preflight. The pinned ESP-IDF build succeeded and focused validation passed 48/48 tests; no Wi-Fi/PHY or RF path ran.

The result agrees with the pinned ESP32-S3 cache API contract: M2C invalidates the specified data-cache range before CPU reads, and the full allocation passed its cache-line alignment checks. Source hashes and the official v5.5.5 guide are recorded in the paired report.

## Paired finite S3 PSRAM spool replication — 2026-12-05

The reusable [paired runner](../specimens/s3-spool/run_paired_replication.ps1) checked that both enrolled boards were running the radio-off IQTEL2 baseline before writing the pinned app image, then captured and exported once on each board and restored both in its cleanup path. S3-A/COM16 and S3-B/COM27 reported ESP32-S3, 4 MiB flash and 2 MiB PSRAM. Both bounded 2.412 GHz receive-only runs passed with 1,099 frames, 562,617 and 562,616 complex pairs, respectively, no overflow/drop, all guards and CRCs valid, and radio off after discard.

Deferred exports were 1,156,146 B in 4.594 s (251.7 kB/s apparent) and 1,156,144 B in 4.609 s (250.8 kB/s apparent). These are finite host-observed export rates, not live-IQ, line-rate or calibrated RF measurements. Raw captures differ and ambient stimulus was uncontrolled, so this is independent replication rather than a waveform comparison.

The [receipt-checked report](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.md) and [machine comparison](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json) preserve exact hashes. Both boards restored app-only to the IQTEL2 baseline and passed final radio-off preflight. The source audit found the spool is CPU-copy/CPU-read/CPU-FIFO-write and is not a direct GDMA buffer; the separate GDMA cache-residency results do not imply that spool needs M2C synchronization.

**Disposition: PASS for paired finite spool capture and deferred export; NOT-RUN for continuous capture, calibrated RF characterization and live USB-IQ streaming.**

## S3 live-I/Q memory ownership audit — 2026-12-05

The source audit traced the active receive pipeline to a register-controlled dump ring in on-chip Internal SRAM1. `ring_capture_run()` starts the dump block, polls its write index, rotates three 64 KiB banks at `0x3fcb0000`–`0x3fcdffff`, and has CPU code process completed ranges. The ESP32-S3 TRM maps this region to Internal SRAM1; it is not the external PSRAM region in the separate GDMA/cache experiment. The active S3 sources contain no ESP-IDF `gdma_*` or `esp_cache_msync()` call. The existing `adctrig()` declaration is not invoked by the S3 profile.

The paired capture counted 72,015,083 source pairs / 4,500,947 µs on S3-A and 72,014,889 / 4,500,935 µs on S3-B; each reported maximum ring lateness of seven pairs, zero drops, and 1,099 completed I/Q frames. Dividing pair counts by ESP timer duration gives 15,999,984.7 and 15,999,984.2 pairs/s, approximately 0.96 and 0.99 ppm below the configured 16 MHz. This is an internal count/timer cross-check, not a calibrated clock measurement.

The [ownership audit](../research/S3-LIVE-IQ-MEMORY-OWNERSHIP.md) records the exact source hashes and the official [ESP32-S3 TRM memory map](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=403). The source diff SHA-256 is `506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE`.

## Offline paired IQS1 sample analysis - 2026-12-05

The dependency-free [analyzer](../specimens/s3-spool/analyze_iqs_samples.py) revalidated both capture and spool receipts, artifact hashes, envelope/frame CRCs, sequence/sample indexes, and post-capture radio-off/restoration receipts before producing time-domain metrics and a complex Welch spectrum. The pinned ESP-SDR `iqs_put()` source confirms signed 8-bit I then Q packing after shift/clamp. Both records showed zero rail samples and 21 occupied I / 20 occupied Q codes. Complex AC RMS was 2.625 LSB on S3-A and 2.446 LSB on S3-B. Their strongest non-DC bin was +61.035 Hz (-47.02 and -48.37 dBFS/bin under digital component normalization). These are separate ambient records; differences do not isolate board behavior, and the near-DC bin is not an identified RF signal. No ADC ENOB, RF power, sensitivity, or calibrated clock claim is made.

The [report](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.md), [JSON](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.json), and [S3-A](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/S3-A-spectrum.csv) / [S3-B](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/S3-B-spectrum.csv) spectra are reproducible from retained captures. Four synthetic tests passed for signed payload decoding, a known complex tone, clipping/code occupancy, and discontinuity rejection.

**Next:** prepare an interleaved source-off/source-on receiver comparison using one repeatable, bounded low-power ISM-band source. First verify the source firmware and output profile, then capture the same stimulus on both enrolled S3s in counterbalanced order. Treat the result as relative digital response unless the RF stimulus is independently measured. Do not start a bank-handoff investigation from these captures alone; their frame/index/CRC records show no discontinuity.

## Shared-barrier S3 source-off baseline — 2026-12-05

The source-on path could not run because the planned ESP8266 transmitter on COM12 was absent from the live port inventory. The paired capture runner therefore executed a source-off baseline: both S3 boards passed enrolled-identity and baseline radio-off preflight, received the pinned PSRAM spool app, captured through a two-worker shared start barrier, and were restored to the radio-off IQTEL2 baseline.

Both bounded 2.412 GHz captures passed their frame, CRC, guard, export, discard, and final restore checks. S3-A recorded 562,617 complex pairs in 4,500,945 µs; S3-B recorded 562,616 in 4,500,938 µs. Host command-send and `SPOOL CAPTURE_STARTED` receipt skews were 103.8 µs and 104.5 µs; `RXIDLE` receipt skew was 7.2035 ms. The host-visible serial transaction intervals overlapped 4,663.720 ms. Because the firmware sends `SPOOL CAPTURE_STARTED` before radio initialization and `RXIDLE` after shutdown, these timestamps do not establish exact sample-edge overlap.

Offline analysis measured 3.129 LSB and 2.528 LSB complex AC RMS, respectively. The strongest non-DC bins were −61.035 Hz at −46.193 dBFS/bin on S3-A and +61.035 Hz at −47.909 dBFS/bin on S3-B. These are digital ambient observations; clocks and sample indexes are not aligned and no hardware mismatch or RF level is inferred. The detailed [spool result](../specimens/s3-spool/README.md#shared-barrier-source-off-baseline--2026-12-05), [timing receipt](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/pair-receipt.json), and [sample analysis](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/sample-analysis/sample-analysis.md) retain the result.

At that capture, COM12 was absent. It later reappeared and passed a source-only identity/off preflight; the subsequent 4-bit source-off and two bounded source-on captures are recorded in the later [source-pilot evidence](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/run-receipt.json) and the S3 [specimen record](../specimens/s3-rabbit-hole/README.md).

## Finite 250k/2s S3 spool profile — 2026-12-05

**PASS, one physical S3-B finite capture.** The reproducible [build](../specimens/s3-spool/build-spool-250k2s.ps1) created candidate SHA-256 `69A30EC12A6DDF069BE98D4A4395E43C2B31BD9E9361406359CC52EBD4F4AA69`. S3-B/COM27 captured 500,273 complex pairs over 2,001,097 µs in 978 valid frames, with zero drops/overflows and all spool guards passing. The deferred 1,028,070-byte export took 4.094 s. The run used 16 MHz / 64 configured decimation; it is not a calibrated sample-rate or continuous-throughput result. Candidate install, qualified baseline restore and final radio-off preflight all passed. No TX was commanded and S3-A was left untouched.

The [attempt and sample analysis](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/) retain exact artifacts and hashes. The [specimen record](../specimens/s3-spool/README.md#finite-250k2s-s3-b-capture--2026-12-05) distinguishes this one finite capture from continuous acquisition. Attempt01 remains FAIL because an offset-type assertion stopped before RX; an amendment records that the candidate install, baseline restore and later radio-off preflight passed.

The same profile has now passed independently on S3-A/COM16: 500,271 pairs in 2,001,092 µs, 978 frames, zero drops/overflows and guard flags `7`; baseline restore and final radio-off preflight passed. The [receipt-checked pair comparison](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/pair-comparison02/comparison.md) shows S3-B at 500,273 pairs / 2,001,097 µs, a two-pair and 5 µs difference with equal frame counts. The runs were sequential and are not sample-index aligned.

COM12 has since reappeared and passed read-only ROM identification as ESP8266EX / 4 MiB / 26 MHz, plus INFO and gate checks reporting TX 0.1.18 radio off and `TG 0 0 0 0`. See the [sanitized current-state receipt](../evidence/physical/auxiliary/esp8266-com12-source-readonly-20261205.json). This does not bind the runtime version to an image hash or measure RF output; no TX was commanded.

**Next:** replicate the completed finite spool-shaped copy crossover on S3-B, then verify the exact COM12 source artifact and run the bounded counterbalanced source-off/source-on capture. Continue treating continuous acquisition, calibrated RF level and sample-clock calibration as separate research gates.

## S3 spool-shaped PSRAM copy crossover — 2026-12-05

The isolated radio-off [copy-crossover specimen](../specimens/s3-spool-copy-crossover/README.md) passed its ESP-IDF build, focused host tests, and matched physical 12-trial execution on both S3-A/COM16 and S3-B/COM27. Both boards reproduced the same path ranking and within 0.002% of each other's median throughput: CPU per-frame copies about 3.262 MB/s; per-frame AHB GDMA without bursts about 2.996 MB/s; internal staging of eight frames before 32-byte-burst GDMA plus CPU tail about 3.844 MB/s. All 72 path results passed integrity checks. This remains synthetic memory-copy evidence, not receiver improvement or RF throughput.

S3-A attempt01 failed before `RUN` because the enrolled USB identity was not present immediately after reset; its candidate was restored and the final radio-off check passed. The corrected runner waits for re-enumeration. S3-A attempt02 and S3-B attempt01 passed install, run, analysis, restore and final preflight. The [attempt ledger](../evidence/physical/auxiliary/s3-copy-crossover-20261205/attempt-dispositions.md) and [paired comparison](../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.md) retain both runs.

**Next:** prototype the replicated staged copy path in the real receive spool and compare capture integrity, drops, memory reserve, cadence and end-to-end export against the CPU-copy baseline before adopting it.

## S3 USB Serial/JTAG driver-ring benchmark — 2026-12-05

The radio-off [driver-ring specimen](../specimens/s3-usb-driver-bench/README.md) passed one deterministic 1,024,000-byte host transfer on each enrolled S3. Both candidate installs, explicit READY/START/BEGIN handshakes, 250-frame sequence/CRC/payload checks, IQTEL2 app-only restores and final radio-off preflights passed. Both raw streams had the same SHA-256 `3FB9EFC40F60ABA57569E867D99ED6E12125A464DDD96C8A5E4100D07EA10FA1`.

Host payload goodput was 254,987 B/s on S3-A and 254,973 B/s on S3-B; device producer time was 3,887,926 / 3,887,915 µs and final driver drain was 128,107 µs on both. The results reproduce across boards but remain finite USB transport measurements. They are about half the nominal 500 kB/s raw signed-I/Q requirement for 250 kcomplex-pair/s, so this path does not show direct-stream margin. The previous low-level spool FIFO export was about 251 kB/s apparent; framing and timing boundaries differ, so the small observed difference is not a controlled speedup.

The [paired comparison](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.md) binds raw bulk, host, build, restore and final-preflight receipts. It notes that the raw 56-byte completion receipt was validated but not separately retained. Neither run initialized RF or acquired IQ.

## Radio-off callback-free GDMA polling — 2026-12-05

A standalone [S3 specimen](../specimens/s3-spool-gdma-poll/README.md) passed matched tests on S3-A/COM16 and S3-B/COM27. Both boards completed 12 counterbalanced trials per path for a deterministic 1,156,004-byte internal-to-PSRAM workload. End-to-end median goodput was 13.645 MB/s for raw-poll 32-byte-burst GDMA and 7.805 MB/s for CPU copies (1.748× on S3-A; 1.748× on S3-B). Each GDMA trial completed 137 transfers with 137 RX/TX DONE and EOF events, zero DMA errors, intact CRC/data/guards, returned descriptor ownership, and idle channels.

The longest GDMA masked interval was 0.743 ms per transfer; CPU copying masked interrupts for up to 148.119 ms over its full workload. The [paired report](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.md) and [attempt ledger](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/attempt-dispositions.md) bind the candidate, transcripts, analysis, and baseline restores. S3-A attempt01 stopped before `RUN` after the monitor missed SAFEINFO; restore and final radio-off checks passed, and the handshake was corrected before both successful runs.

This result proves the tested raw-poll M2M path only, not a receiver or I/Q spool gain. The pinned receiver call-context audit below adds a prerequisite before integration. Preserve the existing receiver build until those checks pass.

## Receiver-spool GDMA integration prerequisite — 2026-12-05

Source review found that dual IQ capture flushes frames from the custom core-1 worker at interrupt level 15, while `ring_capture_run()` masks core-0 interrupts for the capture loop. The standard GDMA async-copy callback cannot complete during that mask, and `gdma_start()` / `gdma_stop()` enter driver critical sections. The standalone raw-poll result used those driver wrappers in a normal task context, so it is not yet evidence for a receiver integration path.

**Completed below:** the independent raw-LL/manual-descriptor-rearm specimen now passes this synthetic radio-off gate on both enrolled boards with byte/CRC/guard, descriptor ownership, EOF, idle-state and timeout checks. It still does not qualify the receiver's core-1 producer context or prove radio timing. **Next:** prototype bounded internal-DRAM staging with core-0 service in the real finite spool; reject queue overflow, DMA errors/timeouts, ring lateness, abandoned DSP work, or any capture-integrity failure. Compare against the CPU-copy spool with TX absent.

## Raw-LL manually rearmed GDMA under interrupt masking — paired result — 2026-12-05

The [v0.1.0](../specimens/s3-spool-gdma-rawll/README.md) and independently versioned [v0.1.1](../specimens/s3-spool-gdma-rawll-0.1.1/README.md) radio-off specimens passed on S3-A/COM16 and S3-B/COM27. Each board completed 12 counterbalanced CPU/GDMA trials and 24 path rows on a deterministic 1,156,004-byte workload. The 32-byte-burst raw-LL path manually rearms three descriptors per transfer and completed 137 transfers per trial with RX/TX DONE and EOF, zero DMA errors, valid EOF descriptor address and CPU ownership, idle channels, exact data/CRC, and intact guards.

Both boards reproduced 7,804,984 B/s median end-to-end CPU-copy goodput and 13,935,986 B/s raw-LL GDMA goodput including cache sync (1.785524×). Copy-only GDMA was 14,295,523.5 B/s on S3-A and 14,295,519 B/s on S3-B. The median longest masked transfer per trial was 135,555 / 135,552 cycles, about 0.565 ms at 240 MHz. These measurements are synthetic internal-to-PSRAM M2M, not receiver or IQ throughput.

Both v0.1.0 transcripts contained three non-fatal CPU0 IDLE0 watchdog events. Version 0.1.1 yields one tick between rows and explicitly reports runtime watchdog lines; both v0.1.1 transcripts have zero triggers with the measured per-path medians unchanged. All four attempts restored the qualified baseline app and passed final radio-off preflight. The receipt-checked [comparison](../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/pair-comparison01/comparison.md) retains the four physical receipts and transcript hashes.

**Next:** implement a finite receiver-spool prototype with a core-1 internal-DRAM frame staging queue and core-0 raw-LL service only when measured ring slack permits. Build and test it separately from the proven baseline; keep cache sync in normal task context before radio start and after RX stop, align the PSRAM spool base to 32 bytes, preserve each DMA source slot until TX EOF, and fail capture on any queue overflow, lateness, DMA error/timeout, descriptor mismatch, integrity error, or unaccounted DSP work. Compare against the existing CPU-copy spool at the same acquisition settings with TX absent.

## Finite receive spool with GDMA to quad PSRAM — 2026-12-05

The isolated [GDMA spool specimen](../specimens/s3-spool-gdma-rx/README.md) passes finite source-off capture and deferred export on both S3-A/COM16 and S3-B/COM27. Candidate 0.1.3 was built from the pinned ESP-SDR, ESP-DSP and ESP-IDF revisions, passed linker/IRAM checks, and installed app-only at `0x10000`. Its 256-byte serial report buffer preserves separate `SPOOL PATH` and `SPOOL CAPTURE_COMPLETE` records. Both attempts used the same 682,800-byte image with SHA-256 `EA8865F2D0E3A99F45BBC72513EB3674803F5E66B5AFE2F195F524367EC68CED`.

S3-A GDMA recorded 500,082 complex pairs in 977 frames over 2,000,333 µs; S3-B recorded 500,086 in 977 frames over 2,000,348 µs. Each reported 122 live batches, queue HWM 1, zero DMA failures, all guards, and zero drops/overflows. Maximum transfer cycles were 135,017 / 135,011 and CPU-tail bytes 768 / 776. Their CPU references also passed at 500,266 / 500,270 pairs over 2,001,070 / 2,001,085 µs. The within-board GDMA-minus-CPU counters were −184 pairs and −737 µs in each one-run comparison. S3-A admission measured 57,280 B internal heap before setup and 48,388 B afterward, with 808,500 B PSRAM free after spool allocation. Offline I/Q validation, export, discard, baseline restore and final radio-off preflight passed on both boards.

The receipt-checked [paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md) confirms the same candidate image and independent capture/analysis receipts. Deferred export took 4.079 / 4.094 s; this is finite spool export, not continuous USB-IQ throughput. The 250,000 pairs/s value is configured from 16 MHz / 64, not independently calibrated. These separate uncontrolled source-off records do not establish RF response or board-to-board sample alignment. No TX command or external source was used.

Variants 0.1.0 and 0.1.1 documented the internal-heap admission/FIR allocation boundary. Variant 0.1.2 performed successful GDMA work but exposed a truncated serial status line; its host runner rejected the fused completion record. Candidate 0.1.3 increased the buffer to 256 bytes and passed the full chain on both boards. The complete negative and positive evidence, exact images, sample analyses and reproduction commands are linked from the [specimen record](../specimens/s3-spool-gdma-rx/README.md).

Two more attempts completed, giving two CPU/GDMA rounds per board. All four GDMA runs retained zero drops/overflows, 977 frames, 122 live batches, queue HWM 1 and no DMA failures; each candidate restore and final radio-off check passed. GDMA sample-count repeat deltas were +2 on S3-A and −3 on S3-B. The receipt-checked [four-attempt report](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md) records the raw receipt hashes and complete counter deltas.

Across the four exports, raw IQS payload goodput was 250,982–251,905 B/s. The configured 250,000-pair/s signed-8-bit stream requires 500,000 B/s before framing. This constrains the demonstrated deferred-export path and makes full-rate live transport unsupported by these measurements; a live continuous run was not performed. The [separate driver-ring benchmark](../specimens/s3-usb-driver-bench/README.md) measured about 255 kB/s, with different timing boundaries and no IQ acquisition.

**Next:** reconstruct the pinned ESP-SDR continuous IQS path against its ownership and watchdog notes, then choose a bounded receive mode whose measured payload fits the host link. Keep ring handovers, firmware frame admission, USB acceptance and host decoding as separate counters. Calibrated source response and continuous-stream qualification remain open.

## S3 target/host software-clock correlation — 2026-12-05

The r10 candidate added an optional target `esp_timer_get_time()` query and a
host exact-affine interval solver. Sixteen causal request/reply brackets were
captured before and after a 4.5 s source-off receive on S3-B/COM27. The IQS
stream passed with 1,099 frames / 562,627 pairs and no reported CRC, gap, or
drop. The 787 µs target software-event interval maps to 786,863–787,055 ns on
the host clock under the feasible affine model; absolute event bounds remain
about 796 µs wide. This is not an RF sample-aperture or calibrated sample-rate
measurement. S3-B was restored to the radio-off baseline; final read-only
preflights passed on S3-B and S3-A. No transmitter command was issued.

Implementation, pinned build identity, test results, raw artifact hashes,
restoration receipts, and limitations are recorded in the
[r10 research note](../research/s3-target-host-clock-brackets-20261205.md),
[physical measurement](../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/measurement.md),
[rabbit-hole specimen](../specimens/s3-rabbit-hole/README.md), and
[spool specimen](../specimens/s3-spool/README.md). Next, repeat bounded
source-off captures to assess the software-event interval's repeatability.
Keep physical source-on epoch work separate until a defensible RF event-time
interpretation is available.

## Owner-requested reboot pause — 2026-12-05

The in-flight r10 round and final validation are complete. Testing stops for
the owner's PC reboot; automatic continuation should retain this pause until
the owner returns and requests continuation. The consolidated
[reboot handover](../research/reboot-handover-20261205.md) records the workspace,
last observed board states, completed research lines, evidence entry points,
quiescence check, and continuation choices. Current changes and artifacts are
saved locally in the dirty campaign worktree; remote Draft/HOLD publication
remains outstanding.
