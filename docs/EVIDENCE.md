# Evidence and qualification contract

## Claim classes

- EXTERNAL: reported by upstream; cite pinned source and assumptions.
- DERIVED/SIMULATED: calculation or synthetic channel model; record inputs, units, seed and independent checks.
- NATIVE-EXECUTED: host implementation/tests; not target measurements.
- TARGET-BUILD: pinned firmware compiled/linked; not execution.
- PHYSICAL: executed identified board with exact firmware and controlled stimulus/fixture; raw data and limits required.

Per gate: PASS / FAIL / INCONCLUSIVE / BLOCKED / NOT-RUN. Do not promote a narrower evidence class to a broader physical claim.

## Minimum receipt
Mission and specimen ID; UTC time; source commit/tree and dirty-state; toolchain/SDK and dependency pins; build flags/board settings; image size and SHA-256; host OS/tool version; safe board alias and verified chip/flash/bridge (no public unnecessary unique identifiers); authorized fixture and conditions; sample format/rate, scaling, timestamps, requested vs observed duration; sent/received sample or byte counts; lost/corrupt frames and denominators; calibration limitations; raw artifact path/digest; test commands, expected vs observed outcomes and uncertainties. Record every failed attempt that bears on claims, not only best runs.

## Specific tests
For serial: deterministic bytes and checksum, throughput, drops, reconnect and framing corruption. For I/Q: synthetic known tone and sign/order test, sample cadence and gap evidence, PSD/noise/DC/image estimates, distinguish calibrated from relative values. For DSP: independent analytic/oracle fixtures, frequency/phase conventions, error/quality/latency metrics and negative cases. For audio: WAV rate/format, waveform alignment, fidelity, duration, gaps and conservative playback levels. For links: independent frame identity and conditional-vs-whole-stream error semantics. Owner authorization permits bounded custom experiments only at low power in the 2.4 GHz ISM band; use a tested fail-closed controller. A peer ESP8266 may provide functional detection/relative comparison for those tests. Calibrated EIRP, spectral-mask or regulatory-compliance claims require independent calibrated RF measurement and remain NOT-RUN until supplied.

## Initial catalogue

The first campaign implementation is in Draft/HOLD. Qualification is deliberately split by evidence class.

| Specimen | Mission | Source / artifact | Native | Target build | Physical | Notes |
|---|---|---|---|---|---|---|
| Foundation diagnostic 0.1.1 | #2 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.1.json) | PASS | PASS | PASS on A and B before experimental installs | CH340 framing/goodput measured through 460800 on both; Board B also passes 921600 8N2; higher-rate failures retained |
| Foundation diagnostic 0.1.3 DSPBENCH | #2/#4/#8 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.3.json), [physical report](COMPUTE-PHYSICAL-TEST.md), [A/B receipts](../evidence/physical/compute) | PASS for host result validation and target bounds check | PASS, 80 MHz ESP8266 target | PASS on A and B; firmware declares radio off | Same 17-tap, 256-output scalar FIR: 12.378× median cycle ratio for Q15 vs float; 0.354 LSB RMS / 0.963 LSB peak difference. Not a whole-modem benchmark |
| IQ_EST receiver candidate 0.1.1 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.1.json), [earlier A/B replication](RX-PHYSICAL-TEST.md) | PASS for decoder/replay tests | PASS | PASS for finite owned AP captures; source-specific response remains INCONCLUSIVE | Superseded by the longer 0.1.3 response screen below; not a raw ADC stream |
| IQ_EST receiver candidate 0.1.3 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.3.json), [Board A screen](../evidence/physical/rx/board-a-ap-channel-response-20261128T0926Z.response.json), [Board B role reversal](../evidence/physical/rx/board-b-ap-channel-response-20261128T0931Z.response.json), [test report](RX-PHYSICAL-TEST.md) | PASS for framing, parser and replay fixtures | PASS | PASS for all 32 bounded captures and 2,048 total valid 64-record frames; INCONCLUSIVE for source-specific response | Each 4,096-result `k=12` capture: 64/64 frames; zero CRC/gaps; 8,542 cycles/result (9,365.488 results/s). E4 and I/Q relative indices do not show consistent on-channel response; no calibrated sensitivity, bandwidth or absolute amplitude claim |
| IQ_EST receiver candidate 0.1.4 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.4.json), [Board A paired E4 screen](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [test report](RX-PHYSICAL-TEST.md) | PASS for paired-frame parser, E4 sidecar and replay tests | PASS | PASS for 16 bounded physical captures and 2,048 valid paired IQ/E4 frames; INCONCLUSIVE for source-specific response | Each 4,096-result capture: 64 IQ + 64 E4 frames, 1,024 E4 words at stride 4, 9,380.863 IQ results/s and 2,345.216 E4 readings/s; zero CRC/gaps; 8/8 source stops. E4 register values are raw and uncalibrated |
| Owned standard-Wi-Fi AP fixture 0.1.1 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.1.json), [source status receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS on Board B for acknowledged start/stop and startup/post-session radio-off | Hidden open channel 13 SoftAP beacon only; 10-second bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.2 | #3/#7 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.2.json), [physical session and timeout receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS for startup-off, AP start, UART-held 24 s session, explicit stop, and 30 s firmware timeout/readback | Hidden open channel 13 SoftAP beacon only; 30-second firmware bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.4 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.4.json), [one-second session receipt](../evidence/physical/rx-source/board-b-ap-fixture-0.1.4-one-second-session-20261128T0919Z.json), [A/B response screens](RX-PHYSICAL-TEST.md) | PASS | PASS | PASS for startup-off, 1.023 s bounded session, explicit stop/readback, and use in 32 captures | 16-session/60-second aggregate per-boot budget; 30-second session timeout; 0 dBm SDK setting is not calibrated EIRP |
| Offline DSP laboratory | #4 | [Python implementation](../python/sdr8266/dsp.py), [independent impairment runner](../tools/qualify_dsp_impairments.py), [independent receipt](../evidence/dsp/impairment-qualification.json), [quality report](DSP-QUALIFICATION.md), [CF32/WAV fixtures](../research/fixtures/dsp-independent), [ESP8266 FIR comparison](COMPUTE-PHYSICAL-TEST.md) | PASS for 23 independent analytic recovery gates and deterministic host fixtures | N/A | PASS for embedded FIR timing/equivalence; physical RF quality and full embedded demodulation NOT-RUN | DC mean correction is measurement-only for zero-IF AM/NFM; clipping, phase-jump and gap cases remain measurement-only. No RF or board used by the offline qualification |
| Fixed native test-tone TX 0.1.1 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-toneburst-0.1.1.json), [Board A and reversed Board B comparisons](TX-PHYSICAL-TEST.md), [timed capture and E4 analyses](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.json), [balanced 50 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z.analysis.json), [channel-1 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1-active-01.cf32.analysis.json), [channel-11 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11-active-01.cf32.analysis.json), [prior balanced 25 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json), [active-gate stop](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) | PASS for host interlock, sample/channel controls, E4-analysis and stratified-channel-analysis tests | PASS | PASS for bounded relative peer-estimator response on both receiver boards and six shutdown checks in the latest screen; source-correlated complex baseband feature observed on channel 1, while receiver selectivity remains INCONCLUSIVE | Balanced 1/11/11/1/1/11 screen: channel-1 pooled worst-case ratio 16.071×, channel-11 0.665×; pairwise far-channel results varied 0.954×–2.480×. Channel-1 active spectra show peaks at 7.18–7.48 kHz (302 Hz span); matched off baselines and channel-11 active spectra peak at/near DC. The 1 ms E4 analysis found one 65.0–66.0 ms above-baseline segment per channel-1 active capture and no 5 ms-or-longer segment in channel-11 captures; this does not resolve the four gates. IQ_EST/E4 are uncalibrated; no independent absolute RF frequency, power, spectrum, occupied-bandwidth or compliance measurement |
| Fixed native long-code TX 0.1.14 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.14.json), [image](../dist/tx-0.1.14/sdr8266-tx-fixed-2412-0.1.14.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29), [`k=11` repeatability replays](../evidence/physical/link) | PASS for fail-closed controller, parameterized replay/hash validation, timing-tolerance controls and 191 host tests | PASS, pinned ESP8266 build | PASS for bounded schedule and shutdown 8/8; PASS for known-code relative E4 detection 3/3 at `k=11`; complex-I/Q 0/3 | 31-chip ASK at channel 1 / 2412 MHz, 3.1 s active schedule / 3.3 s gate deadline; `k=12` E4 detection 2/5, `k=11` 3/3; ASK/APWR raw controls uncalibrated; RF calibration NOT-RUN |
| Fixed two-level ASK profile set TX 0.1.16 | #5/#6 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.16.json), [image](../dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [role-reversed `k=10` comparison](../evidence/physical/link/board-a-profile-0-to-board-b-reversed-k10-20261129T0345Z.ask-link.json), [profile replays](../evidence/physical/link) | PASS for guarded fixed-profile controller, exact profile/CRC replay and one-sync-error qualified recovery; 200 host tests | PASS, pinned ESP8266 build; image SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34` | PASS for 24 bounded schedules and capture integrity; 22/24 active profile/CRC decodes, 0/24 radio-off baseline CRC passes, IQ magnitude 0/24; normal roles restored and radio-off | Three immutable five-byte profiles; only 40-bit, 33.33 bit/s, 1.2 s frames at channel 1 / 2412 MHz; no arbitrary payload, rate-margin or continuous-link claim; ASK/APWR and estimator scale uncalibrated |
| RX gain-mode comparison on fixed ASK profile 0 | #3/#5/#6 | [AGC physical receipt](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z.ask-link.json), [fixed-gain repeat](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), [hash-checked replays](../evidence/physical/link), [report](TX-PHYSICAL-TEST.md#fixed-gain-versus-agc-profile-0-repeat--2026-11-29-04160422-utc) | PASS for six offline hash-checked capture replays | N/A | PASS for six bounded schedules and all 12 captures' integrity; fixed-gain E4 3/3, AGC E4 0/3, IQ magnitude 0/6; no radio-off CRC passes; final radio-off probes passed | Ordered three-pair same-profile comparison at `k=11`; AGC setting is a small setting-specific observation, not an AGC transfer or sensitivity qualification; ASK/APWR and estimator scale uncalibrated |
| Synthetic BPSK link | #6 | [offline qualification](../evidence/offline/transmission-link.json), [canonical CF32](../evidence/offline/transmission-link.cf32), [replay sidecar](../evidence/offline/transmission-link.cf32.json), [short-frame simulation](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.simulation.json), [short-frame replay](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.replay.json) | PASS for generated/replayed CRC-valid frames and explicit error accounting | N/A | NOT-RUN for physical BPSK | Synthetic CF32 only. BER uses CRC-valid compared payload bits; missing/CRC-failed frames count as frame errors and payload-bit erasures. A separate fixed ASK frame is physically decoded as documented below; this does not qualify physical BPSK |
| Windows workbench | #7 | [workbench](../tools/workbench.py), [CAP20 replay validator](../python/sdr8266/rawburst_replay.py), [receiver-only capture helper](../python/sdr8266/workbench_capture.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json) | PASS for replay/DSP/finite GUI capture, direct CAP20 receipt/hash validation, 10 UI-state tests, 337 hosted tests and hosted geometry/replay-state qualification at 960×700 / 900×580; local geometry also passes at 1180×760 / 900×580 | N/A | PASS for finite receiver capture and replay integration; source active during capture is time-scoped by the external UART-held session receipt; signal-specific detection INCONCLUSIVE; continuous streaming NOT-RUN | Sample rate is marked assumed; unknown gaps/drop counts remain unknown; screenshot-level visual QA NOT-RUN |
| ESP8266 / ESP32-S3 comparison | #8 | [dossier](COMPARATIVE-INVESTIGATION.md), [comparison receipt](../evidence/comparison/esp8266-vs-esp32s3-20261128.json), [ESP8266 A/B FIR report](COMPUTE-PHYSICAL-TEST.md), [S3 FIR receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md) | PASS for clean external I/Q conversion/replay and matched 17-tap FIR oracle checks | PASS for imported CF32 analysis; radio-off S3 FIR target run passed | PARTIAL: same-kernel cross-family compute is measured for one batch; calibrated same-stimulus RF and directly comparable memory remain NOT-RUN | ESP8266 estimator windows and S3 decimated IQ have different meanings; the FIR result is workload-specific, not general DSP throughput |
| Direct low-IF receiver candidate RX 0.1.15 | #3/#5/#6 | [firmware source](../specimens/rx), [build receipt; image artifact absent](../evidence/build/rx-iqest-0.1.15.json), [physical report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29), [arithmetic oracle](../tests/test_rx_lowif_math.py) | PASS for bounded CIC arithmetic/reference checks | PASS; pinned ESP8266 target image (292,720 bytes; SHA-256 in receipt; binary not present in current checkout) | INCONCLUSIVE for physical low-IF ASK reception: RX 0.1.15 decoded 0/2 fixed-gain and 0/2 AGC active frames at 100 kHz / D=256; captures and bounded source shutdown passed | RX 0.1.13's first 1/1 result was invalidated by a later-discovered CIC overflow; RX 0.1.15 cadence was about 983 output records/s. Separate legacy IQ_EST/E4 control decoded 2/2. Absolute RF sensitivity/bandwidth NOT-RUN |
| Synthetic RX low-IF reference model | #3/#4/#6 | [model](../research/lowif_model.py), [fixture tool](../tools/simulate_lowif.py), [CF32 fixture](../evidence/offline/lowif-model-profile0-100k-d256.cf32), [simulation receipt](../evidence/offline/lowif-model-profile0-100k-d256.simulation.json) | PASS: modeled fixed-frame CRC decode and 40 kHz residual-IF negative control | N/A | NOT-RUN; no hardware accessed or RF emitted | DERIVED/SIMULATED only; 1,464 CF32 outputs at 976.5625/s. Model verifies DSP path interoperation, not the analog radio or physical low-IF reception |
| Synthetic-versus-physical low-IF spectral comparison | #3/#4 | [analysis tool](../tools/compare_lowif_model_spectra.py), [hash-linked receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json) | PASS: model, analysis, capture, CF32 and sidecar hashes verified; spectral summaries computed | N/A | Re-analysis only; no hardware access or RF emission | DESCRIPTIVE_ONLY: synthetic magnitude energy is 92.3% below 1× symbol rate; RX 0.1.15 active median 10.9% and paired radio-off median 13.6%. Four physical pairs only; no cause or physical gate inferred |
| SP8ESA IQLIF arithmetic model and RX 0.1.16 D=15 physical screen | #3/#5/#6 | [independent arithmetic model](../research/sp8esa_iqlif_reference.py), [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json), [RX image](../dist/rx-0.1.16/sdr8266-rx-iqest-0.1.16.bin), [1,024-sample screen](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json), [512-sample repeat](../evidence/physical/link/board-b-to-board-a-lowif-d15-short-window-20261129T161249Z.comparison.json), [physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) | PASS for independent host arithmetic oracle and deterministic synthetic tests | PASS; pinned ESP8266 image built and write-verified on Board A | PASS for finite I/Q/E4 framing and repeated relative contrast; no low-IF frame decode | D=15 cadence 13.8–14.4k records/s; conservative active/source-off RMS contrast 7.70× across six pairs; all 144 IQ and 144 E4 frames valid. Source stop arrived after the fixed burst, so active-gate ESTOP NOT-RUN. ASK/APWR uncalibrated; RF power, frequency, spectrum, sensitivity, EIRP and compliance NOT-RUN |
| RX 0.1.16/0.1.17 matched D=15 clock comparison | #2/#3/#5/#8 | [RX 0.1.17 image](../dist/rx-0.1.17/sdr8266-rx-iqest-0.1.17.bin), [build receipt](../evidence/build/rx-iqest-0.1.17.json), [aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-rx160-20261129T1636Z.comparison.json), [RX report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) | PASS for matched target configuration and capture integrity checks | PASS; separate 160 MHz ESP8266 target built, image validated, then Board A restored to 80 MHz | PASS for finite transport/cadence contrast; NOT-DEMONSTRATED low-IF frame decode | 1,024-output active median cadence 13.93k/s at 80 MHz and 25.32k/s at 160 MHz (1.82×). Each screen had 3 interleaved pairs, zero CRC/gaps/drops. Contrast increased from 21.00 to 35.47 dB in sequential tests; not causally attributed. Both radios off after restore |
| Raw-burst receiver target and SRAM layout gate | #2/#3/#8 | [firmware image](../dist/rawburst-0.1.0/sdr8266-rx-rawburst-0.1.0.bin), [build receipt](../evidence/build/rx-rawburst-0.1.0.json), [ELF layout receipt](../evidence/build/rawburst-memory-map.json), [independent repeated layout receipt](../evidence/build/rawburst-memory-map-repeat-20261129T1745Z.json), [fourth physical capture](../evidence/physical/rx/rawburst-board-a-active-04.cap20.capture.json), [±12 analysis](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json), [multilevel analysis](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for pinned ESP8266 target build, repeated static linked SRAM placement, CAP20 host decode and exact payload/integrity checks | PASS for 20 bounded 2,048-sample captures on Board A against Board B's controlled channel-1 toneburst; all CRC/count/guard/post-capture radio-off checks passed | PASS for finite snapshot integrity and the repeated ±12 sample-domain contrast; FAIL for the preregistered nine-level monotonicity/R² gate (R²=0.8063). Absolute sample rate/frequency/power, continuous DMA safety, sensitivity and bandwidth NOT-RUN | Fourth center payload took 576.21 ms request-to-payload (71.09 kbit/s effective payload including target capture/framing/host scheduling); trigger-to-DONE was 4,138 CPU cycles. ±12 delta 0.00061147 cycles/sample; post-hoc center-to-positive fit R²=0.9723, negative-and-center fit R²=0.3730. 40 MS/s is a replay assumption. Both boards restored to RX/TX firmware with radio off |
| ESP8266 rawburst 0.1.2/0.1.3 timing characterization | #3 | [0.1.3 firmware](../dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin), [build receipt](../evidence/build/rx-rawburst-0.1.3.json), [full-range 0.1.2 analysis](../evidence/physical/rx/rawburst-cadence-20261130T0013Z/scan-analysis.json), [focused 0.1.3 plan/run/analysis](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json), [receipt-scope correction](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/metadata-correction.json), [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for host framing, hash and cadence analysis; prior full-range gate remains FAIL | PASS for linked SRAM layout, image validation and hash-verified Board A 0.1.3 image | PASS for 24/24 full-range CAP20 integrity checks (0.1.2), with cadence FAIL; PASS for 25/25 focused high-count captures and its finite cadence gate (0.1.3) | High-count regression: 2.00390625 CCOUNT cycles/word, R²=0.9999631; CPU CCOUNT calibration 80.001407 MHz. Both are separate from RF sample-rate calibration; physical RF acquisition clock remains unmeasured. Conditional source gate budget only; exact capture-time gate and USB queue delay unavailable |
| ESPBoOm8266 RAW32/CAP20 host decoder and fixture | #3/#7 | [independent decoder](../python/sdr8266/rawburst.py), [conversion CLI](../tools/decode_rawburst.py), [fixture generator](../tools/generate_rawburst_fixture.py), [synthetic artifacts](../evidence/offline/rawburst-tone-256/fixture.json), [investigation note](ESPBOOM8266-RAWIQ.md) | PASS for signed-10-bit boundaries, encoding parity, byte counts and padding validation | N/A; source-clean host tools only | NOT-RUN for physical capture; no board accessed | The 256-sample synthetic 128 kHz tone is serialized in both formats; both decode to identical 2,048-byte CF32 (SHA-256 `5BA63A40A4F01AFDD536D9467BAB7F20D38B8D657175893B4DB9969D8E3328F3`). Rate is user supplied and continuity outside the payload is unknown |
| Auxiliary COM12-to-dual-S3 finite snapshot experiment | #6/#8 | [capture and analyzer](../tools/capture_aux_s3_pair.py), [counter-order receipt](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json), [session 1](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [session 2](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for exact snapshot framing/CRC, signed I/Q summary and fail-closed TX preflight tests | PASS for pinned WiDAC finite-snapshot image on COM16 and COM27; exact flash region hashes recorded | PASS for eight finite snapshots, COM12 frame-complete shutdown, and S3 idle postflight; INCONCLUSIVE for source attribution | Active/baseline native-code RMS ratios: COM16 3.618× and 87.939×; COM27 1.845× and 75.568×. Baselines changed 8.76×/10.68× between sessions. Native codes are uncalibrated; no continuous stream, RF level, spectrum, sensitivity, bandwidth or compliance claim |

| ESP32-S3 SDR prior-art survey | #8 | [source-linked survey](../research/esp32s3-sdr-prior-art-20261130.md), [additional-specimen record](../research/additional-specimens-20261129.md) | PASS for fixed-revision, license, toolchain and architecture review | N/A; source-only survey | NOT-RUN by the survey; separate local target tests are listed below | ESPARGOS ESP-SDR is a useful onboard raw-IQ/decimated USB reference; CSI, finite raw IQ, sparse-spectrum processing, USB IQ streaming and external-FPGA export are distinct paths. Upstream performance reports are not transferred to these boards |
| ESP-SDR S3 safe receive adaptation 0.1.0 | #8 | [specimen and build](../specimens/s3-rabbit-hole/README.md), [build receipt](../specimens/s3-rabbit-hole/artifacts/build-receipt.json), [image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-safe-rx-0.1.0.bin), [physical journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [physical evidence](../evidence/physical/auxiliary/s3-rabbit-hole-20261130) | PASS for host framing/CRC/gap validation and tool compile | PASS; pinned ESP-IDF 5.5.5 safe-off compatibility build | PASS for finite CAP20 and sparse SPEC; gap-free IQS at 8-bit/125 ksample/s for 1.5 s on both S3s; FAIL continuity at 250 ksample/s; both restored to WiDAC radio-off startup | No calibrated stimulus; absolute RF level/frequency/sensitivity NOT-RUN. 52 SPEC frames are sparse-window outputs, not host IQ delivery. IQS worker-core status is code-inferred |
| COM16/COM27 IQS host-timing replication | #7/#8 | [timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [COM27 receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/com27-timing-receipt.json), [journal](../research/cross-family-iqs-source-on-20261130.md) | PASS for independent raw-frame reparse and reproducible timing audit | Existing pinned receive-only image built and app-only executed; both S3s restored to WiDAC idle | PASS for continuous sample-index/CRC integrity on both; formal V3 source attribution INCONCLUSIVE because host frame receipt times are bursty | 818/1,098 COM16 and 815/1,098 COM27 adjacent receipt intervals are shorter than nominal frame span. Host completion is not a per-frame sample clock; neither buffering stage nor source response is identified |
| COM12 initial read-only ESP8266 identity snapshot | #2/#3 | [receipt](../evidence/physical/auxiliary/esp8266-com12-20261130/identity-receipt.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md), [archived cadence analysis](../research/esp8266-rx-cadence-analysis-20261130.md) | PASS for read-only identity parsing and offline archived CCOUNT analysis | At the initial snapshot the reported 0.1.4 identity matched the pinned artifact; installed bytes were not read/hash-verified then | PASS for the initial read-only status: ESP8266EX, 4 MiB, reported 160 MHz and radio off | This is historical pre-install evidence, superseded by the later matched 0.1.5 transport trial. Archived Board A IQ_EST cadence is a finite estimator result, not a calibrated ADC rate |
| COM12 matched rawburst 0.1.5 source-off baud comparison | #2/#3/#8 | [hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [AB/BA/AB order](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json), [captures and status receipts](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130), [specimen instructions](../specimens/rawburst/README.md) | PASS for 9 analyzer tests including run-order and capture-receipt hash gates | PASS; rawburst 0.1.5 at 160 MHz built and flashed in both 115200 and 460800 profiles; final high-rate image write verification passed | PASS for all six source-off captures: 2,048 words, CRC/count/guard checks and radio-off teardown | Median request-to-payload times were 569.4525 ms / 232.9957 ms; effective payload rates 71.9287 / 175.7972 kbit/s; 2.4440× end-to-end ratio. Same firmware, CPU, channel, count and source-off condition. Not pure UART goodput; 40 MHz is user-supplied, CAP20 samples were not interpreted, and ambient RF was not characterized |
| ESP8266-to-S3 source association V3 / V4 | #5/#8 | [V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [research note](../research/cross-family-iqs-source-on-20261130.md), [V4 frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json), [V4 mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json) | PASS for exact V3 schedule/recovery receipt validation, V4 source-off admission and schema-v3 mock rehearsal | Receive-only target build; COM16 restored to WiDAC app and COM24 remained fixed source firmware | V3 physical source attribution INCONCLUSIVE; V4 source-on NOT-RUN and gated | V3 post-hoc origin sensitivities are non-confirmatory and V3 permits no retry. No calibrated RF amplitude, waveform, spectrum, sensitivity or compliance result |
| ESP8266 versus ESP32-S3 scalar FIR comparison | #4/#8 | [S3 firmware](../specimens/s3-dspbench), [build receipt](../evidence/build/s3-dspbench-0.1.0.json), [physical results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore verification](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for deterministic host oracle, CRCs and float-to-Q15 numeric error | PASS, pinned ESP-IDF 5.5.5 S3 image; existing WiDAC partition table matched | PASS for identical radio-off workload on COM16/COM27; both restored to original WiDAC app bytes and safe idle startup | For 8×256 outputs × 17 taps, S3 float/Q15 medians were 441,409/353,974 cycles on COM16 and 441,461/355,248 on COM27; Q15 error 0.354208 RMS / 0.962891 peak LSB. This specific batch is not a general modem benchmark; whole-runtime ESP8266/S3 heap figures are not directly comparable |
| Raw IQS1 multi-width decoder and synthetic tone | #3/#7 | [analyzer](../specimens/s3-spool/analyze_iqs_samples.py), [fixture generator](../specimens/s3-spool/generate_iqs1_fixture.py), [4-bit receipt](../evidence/offline/s3-iqs1-4bit-tone-20261205.iqs.json), [8-bit receipt](../evidence/offline/s3-iqs1-8bit-tone-20261205.iqs.json), [16-bit receipt](../evidence/offline/s3-iqs1-16bit-tone-20261205.iqs.json), [analysis reports](../specimens/s3-spool/README.md) | PASS for 4/8/16-bit signed decoding, IQS1 framing/CRC/continuity checks, and exact known-tone recovery; 54 focused tests passed | N/A | NOT-RUN; synthetic host fixtures only | 4,096 complex samples per width; all recovered 16,601.5625 Hz. Configured rate is not calibrated; digital dBFS is not RF power. |
| Raw IQS1 replay of paired physical spool exports | #3/#8 | [raw analyzer](../specimens/s3-spool/analyze_iqs_samples.py), [physical comparison receipt](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json), [S3-A report](../evidence/offline/s3-paired-physical-raw-decode-20261205/S3-A/raw-iqs-analysis.md), [S3-B report](../evidence/offline/s3-paired-physical-raw-decode-20261205/S3-B/raw-iqs-analysis.md) | PASS for raw framing/CRC/continuity and exact agreement with previous paired sample counts and statistics | N/A | Source files are prior physical S3-A/B finite source-off captures; this reanalysis was offline | 1,099 frames each; 562,617 / 562,616 pairs. The +61.035 Hz near-DC bins are ambient content, not identified RF signals or a valid board-noise comparison. |
| Gap-aware raw IQS1 diagnostic replay | #3/#7 | [loss analyzer](../specimens/s3-spool/analyze_iqs_samples.py), [original COM16 receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json), [8-bit/250k report](../evidence/offline/s3-iqs-loss-replay-20261205/COM16-8bit-250k/raw-iqs-analysis.md), [16-bit/125k report](../evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-125k/raw-iqs-analysis.md), [16-bit/250k stress report](../evidence/offline/s3-iqs-loss-replay-20261205/COM16-16bit-250k-stress/raw-iqs-analysis.md) | PASS for CRC-valid frame decoding and loss accounting; PSD correctly omitted on discontinuous streams | N/A | Inputs are earlier physical COM16 receiver captures; this replay was offline | 219 / 222 / 116 sample gaps and drop-flag frames; 118,784 / 59,392 / 90,368 missing pairs from indexes. Terminal counters are kept distinct. |

## Initial matched-duration receive-estimator screen — 2026-11-28 12:33 UTC

This physical screen used Board A and Board B, both identified as ESP8266EX with 4 MiB flash. Board A ran RX IQ_EST 0.1.4 and Board B ran the fixed TX toneburst 0.1.1 specimen; no S3 board or receiver was involved. A balanced `k=8,12,10,10,12,8` sequence used sample counts of 3,792 / 375 / 1,338 results to keep each capture near 40 ms. All 12 IQ/E4 captures had valid framing with zero CRC errors, sequence gaps or estimated drops; all 6 active-source shutdown checks passed. The observed rates were 94,786.730, 9,380.863 and 33,458.804 IQ_EST results/s at k=8,12,10 respectively. The two active/off IQ_EST RMS ratios at those settings were 17.245×/17.950×, 15.680×/10.077× and 26.246×/31.552×. The small number of pairs does not identify an optimal setting or calibrated receiver response.

The [hash-checked derived summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-screen-20261128T123043Z.json) links all six pair receipts and twelve raw I/Q, E4 and wire captures. The input comparisons remain [pair 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-01-k8-n3792.comparison.json), [pair 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-02-k12-n375.comparison.json), [pair 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-03-k10-n1338.comparison.json), [pair 4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-04-k10-n1338.comparison.json), [pair 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-05-k12-n375.comparison.json) and [pair 6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-06-k8-n3792.comparison.json). Post-run identity probes report Board A RX and Board B TX with radio off: [A](../evidence/physical/rx/board-a-after-matched-k-screen-20261128T123043Z.json), [B](../evidence/physical/tx/board-b-after-matched-k-screen-20261128T123043Z.json). The source remains fixed in the owner-authorized 2.4 GHz ISM test scope; absolute RF power, sensitivity and physical gate timing remain unqualified.

## Reverse-balanced window-k continuation — 2026-11-28 12:49 UTC

A second screen used complementary order 12/10/8/8/10/12. Together the two balanced screens provide four active/off pairs at each k. The combined median relative IQ_EST RMS contrasts are 20.788× at k=8 (range 17.245–23.806×), 30.324× at k=10 (26.246–31.552×), and 7.583× at k=12 (4.176–15.680×). All 24 IQ/E4 captures passed framing and all 12 source shutdown checks passed. Summed cycle-counter spans were 39.929–40.183 ms; N/median-rate duration estimates were 39.975–40.006 ms. The k=10 median is the highest in this dataset, but AGC/gain and unrelated channel changes remain uncontrolled, so no optimum-k or calibrated receiver claim is made.

The [combined hash-checked summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json) links both six-comparison groups and their 24 capture sets. Board A / COM21 RX 0.1.4 and Board B / COM24 TX 0.1.1 both passed their [final radio-off probes](../evidence/physical/tx/board-b-after-reverse-window-k-screen-20261128T124928Z.json); Board A's [RX identity receipt](../evidence/physical/rx/board-a-after-reverse-window-k-screen-20261128T124928Z.json) is also retained. No calibrated sensitivity, output power, spectrum, bandwidth or physical gate-timing result follows from these relative estimator values.

The RX replication used only the campaign's owned AP source; no 802.11 payload or third-party communication was decoded. Both receiver boards ran RX 0.1.1 with the same AP fixture 0.1.1 at 2,472 MHz, k=12 and 1,024 results. Each produced 16/16 valid IQ_EST frames, zero CRC errors or sequence gaps, and 8,475 cycles/result (9,439.528 results/s). The boards exchanged source/receiver roles, so estimator level is not a matched gain or sensitivity comparison. The later custom-tone comparison used TX firmware 0.1.0 and the Board A receiver after receive preparation. It produced three baselines and three active captures with 64/64 valid IQ_EST frames per capture, zero CRC errors or sequence gaps, and a minimum active-to-highest-baseline RMS ratio of 19.61 (25.85 dB). The contrast was not interleaved and receiver gain/AGC or unrelated channel changes were not excluded. Firmware 0.1.1 then passed one back-to-back START/ESTOP run where the target reported `previous_active=1`, `previous_gate_active=1`, gate-clear readback and other shutdown checks. TX-clock state has no readback. These results do not measure absolute RF power, spectral occupancy, EIRP, receiver sensitivity or compliance. The false-fail first 0.1.1 status check, two earlier RX startup attempts and terminal-marker parser defect are retained as negative/inconclusive receipts.

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.

## Earlier physical continuation — 2026-11-28 10:52 UTC

The 09:26 Board A and 09:31 Board B RX 0.1.3 screens each passed all eight 4,096-result `k=12` source-off/on pairs; together they delivered 2,048/2,048 valid 64-record frames (131,072 IQ_EST results) with zero CRC/gap errors and 16/16 owned-source stops verified. Observed cadence was 8,542 cycles/result (9,365.488 results/s). Their source-specific response disposition is INCONCLUSIVE, not a receiver-selectivity pass. See [RX report](RX-PHYSICAL-TEST.md) and [machine receipts](../evidence/physical/rx).

The corrected 09:40 Board A RX 0.1.3 / Board B TX 0.1.1 repeat passed all six capture-integrity checks and 3/3 source stops. Minimum active / maximum radio-off estimator RMS was 19.702× (25.890 dB relative). The fixed carrier profile was 2412 MHz in the owner-authorized 2.4 GHz ISM scope. There is no calibrated RF power, spectrum, EIRP, occupied-bandwidth or compliance result; the separate firmware-reported active-gate ESTOP remains the only active-gate stop evidence. The dotted-prefix output-collision attempt remains INCONCLUSIVE and is linked from the [TX physical report](TX-PHYSICAL-TEST.md).

The post-hoc [1 ms envelope analysis](../evidence/physical/tx/board-a-rx-v013-board-b-fixed-tone-ch1-20261128T0940Z-envelope.json) finds one 67 ms above-threshold IQ_EST segment in each active capture and none in the baseline captures. The receiver does not resolve the programmed 10 ms off gaps, so physical burst timing is INCONCLUSIVE despite software gate-bit readback.

At 10:05 UTC Board B then completed an additional fixed-profile, immediately stopped TX check. The target reported active TX with the tone gate asserted when ESTOP was handled, then passed gate-off, PBUS, manual-mode and Wi-Fi-off readbacks. A separate status probe at 10:05:56 again confirmed radio off. The campaign has 2/2 firmware-observed active-gate ESTOP passes; this remains shutdown-state evidence rather than an RF waveform or power measurement. See the [active-gate receipt](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) and [radio-off status receipt](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json).

At that point the latest read-only status probes passed: [Board A RX 0.1.3 radio-off](../evidence/physical/rx/board-a-final-radio-off-20261128T0949Z.json), [Board B TX 0.1.1 radio-off after the 10:05 ESTOP retest](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json). The rebuilt RX and AP fixture binaries matched their pinned receipt hashes; the last full local suite passed 66 tests and compileall passed. Hosted Windows host and ESP8266 firmware qualification passed for commit `f2d7b33`.

RX 0.1.4 then added a 4 KiB static E4-series buffer, carrying one raw `0x600005E4` value per four IQ_EST results in sequence/timestamp-paired frames. Board A / COM21 physically completed 16 captures (8 source-off/on pairs, receiver channels 13 and 1) from the owned Board B / COM24 SoftAP beacon. All 2,048 IQ/E4 frames validated with zero CRC errors, gaps or estimated drops; all 8 source sessions stopped with radio-off readback. Cadence was 8,528 cycles/result (9,380.863 IQ results/s) and a derived 2,345.216 E4 readings/s. Median on/off IQ RMS ratios were 1.155 on channel 13 and 1.021 on channel 1; E4 mean ratios were 0.704 and 0.940 respectively. Reproducible 90–110 ms autocorrelation analysis found active peaks higher than baseline in only 2/4 pairs per channel, with median peak correlations lower on active captures; no stable beacon-associated feature was isolated. Source-specific response is **INCONCLUSIVE**. The register values are not calibrated RSSI, energy, power or amplitude, and this is not evidence of receiver bandwidth or sensitivity. See [RX report](RX-PHYSICAL-TEST.md), [aggregate response receipt](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [analysis tool](../tools/analyze_rx_e4_periodicity.py), and [build receipt](../evidence/build/rx-iqest-0.1.4.json).

An additional fixed 2,412 MHz comparison used RX 0.1.4 on Board A and TX 0.1.1 on Board B, so the new E4 stream could be compared during the bounded four-burst pattern. All six captures and 3/3 source-stop checks passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios were 179.223×, 138.105× and 77.972× across the three pairs. A reproducible 1 ms analysis found one 65.0–66.9 ms segment per active trace at the pooled baseline p99 threshold, and no active windows above a 3×-p99 conservative threshold. The sparse E4 stream did not resolve the four 10 ms gates and gaps; physical burst timing remains **INCONCLUSIVE**. These E4 values are not calibrated RF power or amplitude. See [TX report](TX-PHYSICAL-TEST.md), [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.json), [E4 analysis receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.e4-envelope.json), and [analysis tool](../tools/analyze_tx_e4_envelope.py).

At that point, read-only probes reported Board A RX 0.1.4 and Board B TX toneburst 0.1.1 radio-off after the TX repeat: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json). Board B remained on the checksum-verified TX image. Original full-flash backups remain private. The RX build image is 281,088 bytes with SHA-256 `FE4D4119218644D3E0084E9030B21C8A175F91B90C2D0F436F7CB02350FEBDC2`. The local suite passed 77 tests; compileall, RX target build, firmware image validation and diff checks passed. Hosted Windows and ESP8266 firmware qualification passed on commit [`b41c0e0`](https://github.com/techrote/SDR8266/actions/runs/46137513431).

## Latest physical continuation — 2026-11-28 11:11 UTC

The RX 0.1.4 / TX 0.1.1 fixed-profile comparison was repeated with receiver roles reversed, using only Board A and Board B ESP8266EX devices. Board A / COM21 ran the fixed toneburst source; Board B / COM24 received. Two independent interleaved sets each contained three radio-off/active pairs at channel 1 / 2412 MHz. Across 12 captures, IQ and sparse E4 framing passed with zero CRC errors, sequence gaps or estimated drops; all six explicit source stops/readbacks passed. The minimum active/max-baseline IQ_EST RMS ratios were 9.597× and 10.750×. Combined with the previous Board A receiver result (15.370×), this is **PASS for relative peer-estimator response on both receiver specimens**, while calibration, signal classification, gain/AGC attribution, sensitivity and selectivity remain **INCONCLUSIVE**.

E4 timing was inconsistent: one of three active records in the first set resolved four unequal segments (6.69, 11.48, 16.26 and 9.56 ms); the other two showed one long segment. All three active records in the repeat showed one 66.0–66.9 ms segment. Physical resolution of the commanded four 10 ms gates and gaps remains **INCONCLUSIVE**. The E4 register is undocumented and uncalibrated. No RF power, spectrum, occupied bandwidth, EIRP or compliance result exists. See the [Board B receiver comparison](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.json), [repeat](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.json), and their linked raw capture/metadata/wire files and E4 analyses.

After the role-reversal test, checksum-verified image readbacks and final probes show Board A restored to RX 0.1.4 radio-off and Board B to TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). Private original flash backups remain outside the repository. Native host tests pass 79; hosted Windows tests and all four ESP8266 target builds, image receipt validation and artifact upload passed for commit `27ce9db` on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854).

## Latest capture-timing continuation — 2026-11-28 11:26 UTC

The TX comparison controller now accepts `--samples` in 64–4,096 result bounds, with the prior 4,096 default preserved. A 768-result pilot measured only 22.954 ms, so the timing-focused repeat used 2,560 results. Board A RX 0.1.4 and Board B TX 0.1.1 produced three interleaved baseline/active pairs at 2412 MHz. The derived IQ_EST cadence was 33,458.804 results/s; each capture lasted 76.512 ms. All six captures passed IQ/E4 framing with zero CRC errors, gaps or estimated drops; source stop/readback passed 3/3. Minimum active/max-baseline estimator RMS was 22.100× (26.888 dB relative).

The 1 ms checksum-validated E4 analysis found one 65.992, 66.948 and 65.992 ms segment per active capture above pooled baseline p99, with no windows above a 3× threshold. This spans the programmed pattern duration but does not resolve its four individual gates and three gaps. Physical waveform timing stays **INCONCLUSIVE**. Afterward both firmware status probes passed radio-off: [Board A](../evidence/physical/rx/board-a-after-toneburst-window-20261128T112543Z.json), [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T112543Z.json). Full receipts and reproduction steps are in the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval) and [RX report](RX-PHYSICAL-TEST.md). Local host tests pass 80; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted run [46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).

## Latest receiver-tuning continuation — 2026-11-28 11:42 UTC

The fixed 2412 MHz source was compared with Board A / RX 0.1.4 tuned first to channel 1 and then channel 6, 25 MHz higher. Each sequential screen used three interleaved baseline/active pairs, 4,096 results per capture, and passed all 12 capture-integrity and six source-stop checks. Minimum active/max-baseline IQ_EST RMS ratios were 20.288× on channel 1 and 3.785× on channel 6. This is a preliminary relative tuning-response observation; both screens retain active contrast, their order was not alternated, and gain/AGC plus the undocumented estimator response are not calibrated. Receiver selectivity and bandwidth remain **INCONCLUSIVE**. Afterward, Board A RX 0.1.4 and Board B TX 0.1.1 both passed radio-off status probes: [Board A](../evidence/physical/rx/board-a-after-selectivity-screen-20261128T1142Z.json), [Board B](../evidence/physical/tx/board-b-after-selectivity-screen-20261128T1142Z.json). The [TX physical report](TX-PHYSICAL-TEST.md#receiver-tuning-screen-against-the-fixed-2412-mhz-source) links both comparisons and all raw files.

The E4 analysis tool's method label now describes the requested window rounded to whole E4 readings. Offline reruns at one and two readings per window still find one approximately 66 ms active segment and do not resolve the gate pattern; see the [0.12 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p12ms.json) and [0.25 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p25ms.json). These are derived analyses of existing data, not new RF measurements.

Commit [`df9189d`](https://github.com/techrote/SDR8266/commit/df9189d) adds the tested receiver-channel option and preserves the channel-screen capture/analysis artifacts. The local suite passes 82 tests, compileall and diff checks pass, and hosted Windows host/offline qualification plus all four ESP8266 firmware builds, image validation and artifact upload passed on [run 46141397286](https://github.com/techrote/SDR8266/actions/runs/46141397286). PR #9 remains open Draft/HOLD.

## Latest balanced receiver-channel continuation — 2026-11-28 11:53 UTC

Board A / RX 0.1.4 and Board B / fixed TX 0.1.1 ran six one-pair comparisons in receiver-channel order 1, 6, 6, 1, 1, 6. Each source was fixed at 2412 MHz; each receiver capture used 4,096 results at `k=10`. All 12 captures passed framing, and all six source stops passed shutdown readbacks. Per-pair active/baseline IQ_EST ratios were 19.331×, 2.810×, 2.733×, 20.169×, 12.329×, and 2.233× in acquisition order.

The hash-linked [stratified analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json) keeps channel baselines separate. Across each channel's three comparisons, minimum-active/maximum-baseline was 12.303× for receiver channel 1 and 1.993× for channel 6, a 6.173× (15.810 dB relative) difference between those conservative contrasts. The off-channel combined ratio is just below the controller's 2× screen threshold despite each individual channel-6 pair exceeding 2×. This is **PRELIMINARY_ON_CHANNEL_EXCESS** for the relative estimator response, but the pooled off-channel screen and receiver selectivity remain **INCONCLUSIVE**. No RF tone classification, calibrated power or spectrum measurement is available.

Both boards passed final radio-off probes: [Board A](../evidence/physical/rx/board-a-after-alternating-channel-screen-20261128T1153Z.json), [Board B](../evidence/physical/tx/board-b-after-alternating-channel-screen-20261128T1153Z.json). The [TX report](TX-PHYSICAL-TEST.md#balanced-receiver-channel-continuation) links reproduction commands and the raw comparison series. The stratified analyzer validates capture result/state/profile fields and computes a within-channel min-active/max-baseline ratio; it does not claim receiver selectivity from those relative values.

The analysis code and 87-test host suite on commit [`579ae93`](https://github.com/techrote/SDR8266/commit/579ae93) passed locally with `compileall` and `git diff --check`. Hosted Windows host/offline qualification and all four ESP8266 builds, image receipt validation, and artifact upload passed on [push run 46142398036](https://github.com/techrote/SDR8266/actions/runs/46142398036) and [PR run 46142404882](https://github.com/techrote/SDR8266/actions/runs/46142404882). The implementation PR remains open Draft/HOLD.


## Balanced physical receiver-channel screen — 2026-11-28 13:30 UTC

The source was the fixed Board B / COM24 toneburst specimen on 2412 MHz; Board A / COM21 RX IQ_EST 0.1.4 was tuned through channels 1–13 twice in forward and exact reverse order. The [analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json) verifies 26 comparison receipts, all 52 capture receipts and raw artifact hashes, fixed source-profile and final radio-off status. All capture/framing checks passed and all 26 source-stop checks were verified.

| Receiver channel | Conservative active/off IQ_EST RMS ratio | Screen disposition |
|---:|---:|---|
| 1 | 27.549× | PASS for relative estimator contrast |
| 2 | 0.890× | INCONCLUSIVE |
| 3 | 0.949× | INCONCLUSIVE |
| 4 | 0.949× | INCONCLUSIVE |
| 5 | 4.081× | PASS for relative estimator contrast |
| 6 | 1.332× | INCONCLUSIVE |
| 7 | 1.032× | INCONCLUSIVE |
| 8 | 1.155× | INCONCLUSIVE |
| 9 | 1.365× | INCONCLUSIVE |
| 10 | 1.444× | INCONCLUSIVE |
| 11 | 1.845× | INCONCLUSIVE |
| 12 | 1.036× | INCONCLUSIVE |
| 13 | 1.976× | INCONCLUSIVE |

This supports only PRELIMINARY_ON_CHANNEL_EXCESS in this uncalibrated IQ_EST response. The channel-1 conservative response is 6.751× the largest off-channel conservative response (channel 5). Receiver selectivity and bandwidth remain INCONCLUSIVE because channel 5 and channel 11 varied substantially between passes, receiver gain/AGC and ambient activity were not controlled, and there is no calibrated RF reference. ASK 63 and APWR code 0 are undocumented inputs, not measured power. See the [physical method and limitations](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen), the [reproduction runner](../tools/run_tx_13_channel_sweep.ps1), and the [post-test Board A](../evidence/physical/rx/board-a-after-13-channel-screen-20261128T1336Z.json) and [Board B](../evidence/physical/tx/board-b-after-13-channel-screen-20261128T1336Z.json) radio-off probes.

The CRC-valid full-frame BPSK CFO estimator refinement is documented in the [offline link report](INITIAL-IMPLEMENTATION.md#bounded-13-channel-esp8266-screen-and-latest-handover). Synthetic estimates are 0.401100349 Hz for a 0.4 Hz injection and 359.999223 Hz for a 360 Hz injection, with valid CRC and zero compared-bit errors. No physical framed link is qualified.

## Focused physical channel repeat — 2026-11-28 13:55 UTC

A repeat on receiver channels 1, 5 and 11 used four radio-off/active pairs per channel, ordered 1,5,11,11,5,1. Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran the fixed 2412 MHz TX toneburst. All 24 IQ/E4 captures passed framing, all 12 source stops passed, and both final radio-off probes passed.

| Receiver channel | Conservative relative IQ_EST ratio | Pair count | Screen |
|---:|---:|---:|---|
| 1 | 14.813× | 4 | PASS for relative estimator contrast |
| 5 | 2.925× | 4 | PASS for relative estimator contrast |
| 11 | 1.295× | 4 | INCONCLUSIVE |

Channel 5 again exceeded the 2× contrast threshold in all four pairs; channel 11 varied, and its conservative aggregate remained below 2×. The independent [1-versus-5 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) gives a 5.064× ratio between the conservative channel groups. The [1-versus-11 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json) gives 11.439×. These are relative uncalibrated estimator responses, not selective passbands. Receiver selectivity, bandwidth, sensitivity and RF level remain INCONCLUSIVE.

The [physical procedure](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11), [runner](../tools/run_tx_focus_channel_screen.ps1), six comparison receipts and 24 capture sets are retained in evidence/physical/tx. The [Board A](../evidence/physical/rx/board-a-after-focused-channel-screen-20261128T1400Z.json) and [Board B](../evidence/physical/tx/board-b-after-focused-channel-screen-20261128T1400Z.json) post-test probes report radio off.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## ESP8266 peer-tone repeat — 2026-11-28 14:51–14:53 UTC

Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran fixed toneburst 0.1.1 at channel 1 / 2412 MHz. The three interleaved active/off contrasts were 23.855×, 20.225× and 24.407×; conservative minimum-active / maximum-baseline was 20.225× (26.118 dB relative). All six 4,096-result captures passed framing and checksum validation with zero CRC errors, sequence gaps or estimated drops; all three TX shutdown checks passed. This is PASS for repeatable relative response in the fixed setup only. The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z.comparison.json) and [offline spectra](../evidence/physical/tx) retain the raw data and derived analysis. The active traces' 7.548–7.621 kHz strongest bins are a source-correlated estimator feature, not an independently measured RF frequency; no calibrated RF output or spectrum claim is made.

## Independent DSP impairment qualification — 2026-11-28 15:06 UTC

The [analytic oracle](../tools/qualify_dsp_impairments.py) and [machine receipt](../evidence/dsp/impairment-qualification.json) report 23/23 applicable recovery gates passed across AM, NFM, USB, LSB and CW inputs. All 40 mode/scenario records are preserved with CF32/WAV outputs under [independent fixtures](../research/fixtures/dsp-independent). Whole-record mean subtraction remains measurement-only for zero-IF AM/NFM because it removes wanted carrier energy. These are host-side synthetic results, not physical RF measurements.

## Latest identity-only preflight — 2026-11-28 15:23 UTC

COM21 and COM24 re-enumerated as CH340 ports and passed live SDR8266 protocol identification. Board A reports ESP8266EX / RX IQ_EST 0.1.4, 4 MiB flash, 80 MHz and radio off; Board B reports ESP8266EX / fixed TX toneburst 0.1.1, 4 MiB, 80 MHz and radio/gate off with shutdown checks passing. The exact [Board A receipt](../evidence/physical/rx/board-a-preflight-only-20261128T152343Z.json) and [Board B receipt](../evidence/physical/tx/board-b-preflight-only-20261128T152343Z.json) record the check. COM23's separate native-USB Espressif device was left untouched. No firmware write, receive capture or RF stimulus was started.

## Workbench state and geometry qualification — 2026-11-28 15:42–15:50 UTC

Six UI-state tests cover stale capture results, Verify ID races and receiver-port exclusion; the four receiver capture-helper tests and full 123-test host suite pass. The [layout runner](../tools/qualify_workbench_layout.py) executes the real Tk workbench on its deterministic 48,000-sample / 24 kHz synthetic fixture and measures the standard 1180×760 and minimum 900×580 layouts. It reports a PASS: header/device/tuning rows fit both sizes, with 1164×544 and 884×364 plot viewports. The [receipt](../evidence/ui/workbench-layout-20261128T155058Z.json) confirms no serial ports were opened and no audio played. Screenshot-level visual review remains NOT-RUN because the desktop automation helper failed to initialize; continuous live streaming also remains NOT-RUN.

## Authorized ESP8266 radio recheck — 2026-11-28 15:54–15:55 UTC

After a fresh radio-off identity preflight, Board A / COM21 RX IQ_EST 0.1.4 and Board B / COM24 fixed toneburst 0.1.1 ran three interleaved baseline/active pairs on channel 1 / 2412 MHz. Each finite receiver block contained 1,338 IQ_EST results at a cycle-counter-derived 33,458.804 results/s (39.989 ms); the TX firmware used its fixed four 10 ms gated bursts, ASK code 63 and APWR input code 0. The conservative minimum-active / maximum-baseline estimator-RMS contrast was 28.636× (29.138 dB relative). All six captures had 42/42 valid IQ/E4 frames, zero CRC errors, gaps or estimated drops; source stops and firmware shutdown checks passed 3/3. The exact [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z.comparison.json) links the wire streams, CF32 files and E4 series.

Offline 4,096-point spectra for all six CF32 files are retained beside each capture. The three active records' strongest bins were 6,926.82, 6,951.83 and 7,677.02 Hz; the three radio-off baselines peaked at 0, +50.01 and −25.01 Hz. The active feature was source-correlated in this test but moved by about 750 Hz, so it is not treated as a stable RF-frequency measurement. CF32 dBFS and the estimator RMS remain uncalibrated. The preflight and postflight receipts ([Board A before](../evidence/physical/rx/board-a-preflight-only-20261128T155427Z.json), [Board B before](../evidence/physical/tx/board-b-preflight-only-20261128T155427Z.json), [Board A after](../evidence/physical/rx/board-a-after-authorized-radio-recheck-20261128T155528Z.json), [Board B after](../evidence/physical/tx/board-b-after-authorized-radio-recheck-20261128T155528Z.json)) verify both boards as ESP8266EX / 4 MiB / 80 MHz and radio off after the test. No absolute RF power, EIRP, occupied bandwidth, spectral mask or compliance claim follows from this relative peer-estimator observation.

## Final host and geometry rerun — 2026-11-28 16:00 UTC

After the stale failed-capture result path was covered, the complete Windows host suite passed 124 tests, Python compileall passed for the modified workbench and geometry runner, and `git diff --check` passed. The latest [Tk geometry receipt](../evidence/ui/workbench-layout-20261128T160048Z.json) records a PASS at 1180×760 and 900×580 using the final workbench source hash, with no serial ports opened and no audio played. This is geometry qualification only; screenshot-level visual inspection remains NOT-RUN.



## Latest ESP8266 identity and fixed OOK receiver result — 2026-11-28 18:11–18:29 UTC

A live serial recheck found COM21 and COM24 as CH340 ports. Firmware protocol identity confirmed ESP8266EX devices with 4 MiB flash and 80 MHz CPUs: Board A runs RX IQ_EST 0.1.8, Board B runs fixed TX 0.1.8. Both reported radio off; RX gain had returned to AGC and the transmitter shutdown checks passed. The exact [Board A](../evidence/physical/rx/board-a-recheck-20261128.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128.json) receipts are retained.

A bounded channel-1 / 2412 MHz 40-bit OOK frame was emitted under the owner's custom-transmission authorization, exclusively in the 2.4 GHz ISM setup. The 1.2 s source frame completed with all 39 symbol updates, 22 microseconds maximum observed lateness, and passing shutdown checks. All finite capture transport integrity checks passed. Relative IQ_EST RMS contrast was 3.246×, but no sync or CRC-valid payload was recovered; individual OOK symbols were not resolved in the raw E4 series. The result is **INCONCLUSIVE** for physical framed reception. The shorter k=8 acquisition covered only about 24 of 40 symbols and provides no full-frame CRC disposition.

The fixed-gain RF0/VGA5 and RF0/VGA0 ASK trials were also INCONCLUSIVE for data reception. VGA5 drove the E4 estimator near its upper range; VGA0 produced partial preamble/sync evidence but no CRC-valid frame. The reports preserve that failure separately from passing transport, firmware timing, and radio-off checks. See the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc) and the four hash-linked [physical comparison receipts](../evidence/physical/link).

At the end of this 18:11–18:29 UTC check, the executable images were [RX 0.1.8](../dist/sdr8266-rx-iqest-0.1.8.bin) with [build receipt](../evidence/build/rx-iqest-0.1.8.json) and [TX 0.1.8](../dist/sdr8266-tx-fixed-2412-0.1.8.bin) with [build receipt](../evidence/build/tx-fixed-2412-0.1.8.json). Output power and spectrum are uncalibrated; no EIRP or compliance claim is supported.

## RX gain-profile comparison and latest live identity — 2026-11-28 19:11–19:23 UTC

RX 0.1.9 adds a verified runtime choice between AGC and fixed RF0/VGA0. The [build receipt](../evidence/build/rx-iqest-0.1.9.json) identifies the ESP8266 image; its [distributable binary](../dist/rx-0.1.9/sdr8266-rx-iqest-0.1.9.bin) has SHA-256 `C988C43C6B26619BBA39C86F3645BA96224DE8858D49176DC18193BF22CC4D26`. Board A / COM21 was flashed after reidentification and verification of its private full-flash backup; Board B / COM24 remained on the [TX 0.1.8 image](../dist/sdr8266-tx-fixed-2412-0.1.8.bin), SHA-256 `DC9559C8D0940E7EDF206A0A03D5F02DF310D903C4DBA84DF5CEB23881831711`.

An owner-authorized channel-1 / 2412 MHz fixed OOK source comparison used the mirrored receiver-profile order AGC, fixed, fixed, AGC. Conservative baseline/active IQ_EST RMS ratios were 2.224×, 3.759×, 3.351× and 2.044×. All eight finite I/Q and E4 captures passed framing and profile readback; all four source schedules completed and passed firmware shutdown checks. No active capture produced a CRC-valid frame. The balanced comparison is therefore INCONCLUSIVE for framed reception; the profile contrast is preliminary and uncalibrated. Individual [trial receipts](../evidence/physical/link) retain paired raw serial, CF32 and E4 records. Both boards reported radio off at screen completion ([Board A](../evidence/physical/rx/board-a-post-balanced-gain-screen-20261128T191331Z.json), [Board B](../evidence/physical/tx/board-b-post-balanced-gain-screen-20261128T191331Z.json)).

A further read-only check at 19:23 UTC re-enumerated both CH340 bridges and queried the firmware protocols. COM21 again identified as Board A / ESP8266EX / 4 MiB / RX IQ_EST 0.1.9, with radio off and AGC restored; COM24 identified as Board B / ESP8266EX / 4 MiB / TX fixed 0.1.8, with radio off and shutdown checks passing. The fresh [Board A](../evidence/physical/rx/board-a-recheck-20261128T192347Z.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128T192347Z.json) receipts record identity/status only; no capture or RF stimulus was started.

## ESP8266 ASK amplitude-pilot result and current board state — 2026-11-28 20:15–20:20 UTC

Re-enumeration found the two CH340 bridges on COM21 and COM24. Firmware-level status then passed on Board A / COM21 (ESP8266EX, 4 MiB, 80 MHz, RX IQ_EST 0.1.9, radio off, AGC restored) and Board B / COM24 (ESP8266EX, 4 MiB, 80 MHz, fixed TX 0.1.11, radio off, shutdown checks passing). These read-only receipts report no capture or RF stimulus: [Board A](../evidence/physical/rx/board-a-final-recheck-20261128.json), [Board B](../evidence/physical/tx/board-b-final-recheck-20261128.json).

The latest TX 0.1.11 firmware image is 280,496 bytes, SHA-256 E522BACE399B6F083ED357AF13010DD7873D79EDF54FDEA46E48818A2E69F3C0; see its [build receipt](../evidence/build/tx-fixed-2412-0.1.11.json). It was exercised on Board B against Board A RX 0.1.9 with three paired fixed-gain captures at channel 1 / 2412 MHz. ASK codes 32 and 63 alternated with the tone gate held on. E4 detector correlations were 0.984761, 0.962949 and 0.858365 with active-over-baseline margins 0.344692, 0.506607 and 0.508534, passing both preset thresholds in 3/3 pairs. CF32 magnitude correlations 0.677596, 0.627908 and 0.792547 remained below the 0.80 threshold. The [physical pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-fixedgain-20261128T2015Z.pilot-link.json) records all raw captures, framing checks, source completion and shutdown responses. This is PASS for E4 envelope-pattern detection only; I/Q magnitude detection and framed payload decoding remain INCONCLUSIVE. No power, spectrum, EIRP or compliance measurement exists.

The earlier gate-only pilots with TX 0.1.9 and 0.1.10 failed to reveal the commanded symbol pattern. Those negative results remain in evidence/physical/tx; the 0.1.11 ASK-level response narrows the next experiment but does not yet demonstrate demodulation.

## Hosted qualification for commit 0186483 — 2026-11-28

Both jobs of the hosted qualification workflow completed successfully: [Windows host/offline qualification](https://github.com/techrote/SDR8266/actions/runs/46186631141) and the firmware build/image-validation job for foundation, RX IQ_EST, owned-source fixture and fixed TX specimens. The [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093) are available through 2026-12-28. The TX 0.1.11 distributable and per-version SHA-256 file are also committed under dist/tx-0.1.11.

## Receiver-window pilot follow-up and controller failure evidence — 2026-11-28 20:35–20:42 UTC

At k=8, the 4,096-result Board A radio-off capture lasted 0.7381 s (5,581.5 IQ_EST results/s; E4 series 1,395.4/s), less than the fixed 1.6 s pilot. The controller stopped before TX ARM/START and retained the baseline data plus the explicit analysis failure after the evidence fix. The [failure receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k8-no-tx-20261128T2042Z.pilot-link.json) shows source_control null and transmitter verified off; therefore no custom RF stimulus was emitted in that k=8 attempt.

At k=12, all six 4,096-result captures lasted about 7.03 s and passed framing/checksum validation. TX 0.1.11 completed the eight 200 ms ASK states in each of three active schedules and passed gate/PBUS/manual/Wi-Fi shutdown checks. E4 active pattern correlations were 0.991062, 0.995217 and 0.984986; the matched radio-off baseline correlations were 0.844331, 0.688356 and 0.680160. Thus the fixed 0.20 active-over-baseline gate failed pair 1 and passed pairs 2 and 3. CF32 active correlations were 0.124229, 0.508983 and 0.557793, all below the 0.80 threshold. The [k=12 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-20261128T2040Z.pilot-link.json) records the overall **INCONCLUSIVE** pattern result and links all raw samples.

Final status-only checks passed on both devices: Board A RX 0.1.9 radio off with AGC restored ([receipt](../evidence/physical/rx/board-a-final-radio-recheck-20261128.json)); Board B TX 0.1.11 radio off with firmware shutdown checks passing ([receipt](../evidence/physical/tx/board-b-final-radio-recheck-20261128.json)). The host controller now retains the short baseline receipt before failing analysis; its added regression test verifies that the transmitter was not armed. The complete documented native host suite passes 148 tests.

## TX 0.1.12 two-pattern receiver discriminator — 2026-11-28 21:03–21:07 UTC

Board B / COM24 was reidentified as ESP8266EX / 4 MiB / TX 0.1.11 / radio-off before flashing. Its original private 4 MiB backup still matched its private SHA-256 record. The pinned ESP8266 build produced a validated 280,736-byte TX 0.1.12 image with SHA-256 `63D7F6DF1DCF996744F5E5E666E87BF58FCFEAB3E123AA78027FA12CA653792C`; PlatformIO verified the flash write. A post-flash read-only probe confirmed the two fixed pilot capabilities and radio-off state. Board A stayed on RX 0.1.9.

The 11001100 and 10101010 screens each used three k=12 radio-off / active pairs at 4,096 IQ_EST results per capture. All 12 RX captures passed integrity checks; all six bounded schedules and firmware shutdown checks passed. The 10101010 screen passed pattern-specific E4 criteria in 3/3 pairs. The orthogonal 11001100 screen met the active threshold and alternative-pattern separation in all three pairs, but only 2/3 pairs met the strict active-over-baseline margin because baseline 3 correlated at 0.860. Both CF32-magnitude screens remained below the pattern gate. See the full [physical report](TX-PHYSICAL-TEST.md#two-pattern-discriminator-follow-up--2026-11-28-21032107-utc), [10101010 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2105Z.pilot-link.json) and [11001100 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern11001100-20261128T2103Z.pilot-link.json).

Final status-only probes report Board A RX 0.1.9 radio-off with AGC restored and Board B TX 0.1.12 radio-off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-pattern10101010-20261128.json), [Board B](../evidence/physical/tx/board-b-post-pattern10101010-20261128.json). Board A was not reflashed. The raw estimator and ASK/APWR controls remain uncalibrated; no power, spectrum, bandwidth, EIRP or compliance measurement was made.

## ESP8266 live recheck and ASK-pilot replication — 2026-11-28 21:14–21:19 UTC

COM21 and COM24 re-enumerated as the target CH340 bridges and protocol probes again identified two ESP8266EX boards with 4 MiB flash at 80 MHz. Board A / RX 0.1.9 and Board B / TX 0.1.12 both reported radio off before the experiment. Three additional receive-only idle captures passed framing and offline sidecar-hash verification. Their pilot-template fits included a CF32-magnitude false match up to 0.807 while both boards were idle, so CF32 correlation alone is not a reliable detector in this capture setup. The [baseline analysis](../evidence/physical/rx/pilot-radio-off-baseline-screen-20261128T21.analysis.json) links all raw records.

Board B then sent the fixed 10101010 envelope pilot on channel 1 / 2412 MHz in three explicitly started, 1.6 s bounded schedules. Board A's E4 correlations were 0.990826, 0.989303 and 0.998934, with baseline margins 0.656684, 0.488267 and 0.404500 and expected-versus-alternative margins 0.835984, 0.874927 and 0.964600. All three pairs passed the E4 pattern-specific gate; CF32 magnitude failed all three. Every capture and shutdown check passed. The [pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-recheck-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2118Z.pilot-link.json) includes the capture checks and raw-file links. Post-test [Board A](../evidence/physical/rx/board-a-post-pilot-recheck-20261128T2118Z.json) and [Board B](../evidence/physical/tx/board-b-post-pilot-recheck-20261128T2118Z.json) status receipts confirm radio off, AGC restoration and TX shutdown checks.

Disposition: repeated E4 detector-register envelope response only. Complex-I/Q symbol recovery, framed payload, calibrated output power, spectrum, bandwidth, EIRP and compliance remain unqualified or NOT-RUN.

## Complex-I/Q vector recheck — 2026-11-28 21:42–21:48 UTC

Fresh protocol identity and post-test radio-off receipts are [Board A before](../evidence/physical/rx/board-a-recheck-user-request-20261128.json), [Board B before](../evidence/physical/tx/board-b-recheck-user-request-20261128.json), [Board A after](../evidence/physical/rx/board-a-post-complex-vector-recheck-20261128T2148Z.json) and [Board B after](../evidence/physical/tx/board-b-post-complex-vector-recheck-20261128T2148Z.json). The 3-pair Board B TX 0.1.12 → Board A RX 0.1.9 physical run is the [pilot comparison](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.pilot-link.json), with [per-capture replay](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.analysis.json) and [metric-consistent reassessment](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.metric-consistent-reassessment.json). Capture integrity and TX shutdown pass; the revised pattern disposition is **INCONCLUSIVE** because E4 passes 2/3 pairs and CF32 magnitude passes 1/3. Exploratory complex-vector scores remain unqualified.

## k=10 decimation-1 complex response — 2026-11-28 21:51–21:59 UTC

The fixed TX 0.1.12 toneburst / RX 0.1.9 k=10 decimation-1 comparison passed framing and source shutdown checks. It measured a 38.794× minimum-active / maximum-baseline IQ_EST RMS ratio (31.78 dB relative). Active captures showed strongest relative DFT bins at +8,540 to +8,687 Hz while the baselines peaked at DC. The exact peak shifted with measured cadence and is not a calibrated carrier frequency. See the [physical comparison](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z.comparison.json), its six [spectrum receipts](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-01.analysis.json), and [post-test Board A](../evidence/physical/rx/board-a-after-k10-decim1-test-20261128T2157Z.json)/[Board B](../evidence/physical/tx/board-b-after-k10-decim1-test-20261128T2157Z.json) radio-off checks. This passes for relative IQ_EST contrast; fractional-PLL offset testing, calibrated RF power and spectrum remain NOT-RUN. The 153–165 ms receiver captures outlasted the source's 100 ms timeout, so STOP readbacks reported `previous_active=0`/`previous_gate_active=0`: shutdown passed, but active-gate interruption was not tested. The archived active-capture labels say APWR 127; fixed firmware identity and raw start responses say `apwr_code=32`. The stale descriptive metadata is preserved and the controller label corrected.

## TX 0.1.13 active-gate ESTOP — 2026-11-28 23:04–23:05 UTC

The current TX specimen was reidentified on Board B / COM24 and a single fixed-profile burst was started with ESTOP queued immediately afterward. The firmware reported `previous_active=1` and `previous_gate_active=1`; gate-off, PBUS, manual-mode and Wi-Fi shutdown checks passed. A separate status-only query then confirmed radio off. See the [pre-test identity/status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230444Z.json), [active-ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T230453Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230503Z.json), and full [TX physical report](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop--2026-11-28-2304-utc). This is firmware-observed shutdown-state evidence, not calibrated RF measurement or proof of radiated RF blanking time.

## TX 0.1.13 +4 active-gate ESTOP and PLL restore — 2026-11-28 23:13 UTC

Board B / COM24 was queried radio-off at TX PLL offset zero, then armed at +4 and sent START followed immediately by ESTOP. Firmware observed `previous_active=1` and `previous_gate_active=1`, reported prior offset 4 and center-restore issuance, and finished with INFO offset zero. Shutdown and independent post-test radio-off status passed. See [preflight](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231345Z.json), [active stop](../evidence/physical/tx/board-b-active-estop-20261128T231351Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231355Z.json), and [detailed method and limits](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop-at-offset-4--2026-11-28-2313-utc). This is firmware-observed control-state evidence, not a calibrated RF measurement.

## Short-window current-firmware RX/TX comparison — 2026-11-28 23:27 UTC

The six 2,048-result RX 0.1.10 captures and the three-pair comparison are linked from the [comparison receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.comparison.json); each capture links its `.s26wire`, CF32, E4 and metadata. The IQ [envelope receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope.json) uses each capture's own cadence estimate. All captures pass framing; conservative relative IQ_EST contrast is 33.069×. Neither the IQ estimator nor paired E4 envelope resolves the source's four 10 ms pulses and gaps: both are **INCONCLUSIVE** for pulse timing. The rate-corrected active segments are 63.687–64.667 ms for IQ and 62.707–63.687 ms for E4. The E4 analysis used a 4,054,780 raw-code pooled radio-off p99 threshold; one baseline had 0.929 ms and 1.859 ms excursions. Raw E4 values are not calibrated RF power. The replay receipt is [here](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json). The source had timed out before host STOP in all pairs. Board A radio-off/AGC-restored status and Board B radio-off/shutdown status are in [RX](../evidence/physical/rx/board-a-after-short-window-20261128T2335Z.json) and [TX](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T233514Z.json) receipts. Full method, table and reproduction command: [TX physical report](TX-PHYSICAL-TEST.md#short-window-current-firmware-rxtx-comparison--2026-11-28-2327-utc).

## RX PLL +8 and fixed ASK pilots — 2026-11-29

The 4,096-result, `k=10` toneburst screen delivered 19.354× conservative IQ_EST contrast; the active strongest bins moved to +83.7–282.6 Hz. Its IQ and sparse E4 envelopes did not recover four 10 ms gates. At `k=12`, TX 0.1.13's fixed `11001100` pattern produced E4 correlations of 0.960–0.990 and passed the paired E4 correlation/margin gates in all three fixed-gain pairs. The same RX +8 setup with `10101010` passed 2/3, while `11001100` with AGC passed 0/3. I/Q magnitude pattern detection passed 0/3 on each run; the complex-vector fit remains exploratory. Every pilot schedule completed with TX shutdown checks passing. See the [full report and limitations](TX-PHYSICAL-TEST.md), [fixed-gain receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-k12-20261129T002228Z.pilot-link.json), [AGC receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-agc-k12-20261129T002457Z.pilot-link.json), [toneburst comparison](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), and final [Board A](../evidence/physical/rx/board-a-after-plus8-pilot-20261129T002853Z.json) / [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261129T002629Z.json) radio-off status receipts.

The current exploratory complex-I/Q vector pilot fit now has seeded synthetic negative controls. Across 500 matched pairs per class, its unchanged margins falsely selected one of the two reviewed patterns in 16/500 white-noise, 4/500 slow-drift and 25/500 tone-plus-noise pairs; a non-reviewed eight-state ASK source produced 0/500 hits. Shrinking the symbol-period search to ±0.5% changed these counts to 16, 4, 24 and 0. The exact receipts and command are in the [TX report](TX-PHYSICAL-TEST.md#synthetic-complex-vector-detector-screen--2026-11-29). This is synthetic-only evidence, and the physical vector result remains exploratory.


## Fixed 31-chip ESP8266 ASK source and replay — 2026-11-29 01:13–01:48 UTC

Board B / COM24 was built and flashed with TX 0.1.14; the distributable image is 288,256 bytes with SHA-256 8D8B32B459C216B11BECE5C1E3B7E09E55FD2EB5A62A2650ECD85643EB630320. Board A / COM21 remains RX IQ_EST 0.1.10. The source is fixed to 2.4 GHz ISM channel 1 / 2412 MHz, explicitly armed/started, radio-off at boot, 31 symbols at 100 ms (3.1 s active), with a 3.3 s hard gate deadline and fixed ASK/APWR raw codes. Firmware completion, timing and shutdown checks passed in all five physical schedules.

The [E4 synthetic qualification](../evidence/offline/long-code-e4-pilot-start500ms-gate080-seed8266-500trials.json) reports 499/500 positive passes and zero false hits in each of six 500-trial synthetic null classes using a 0.80 signed-correlation and 0.20 paired-margin gate. This does not model calibrated board noise. The new [offline replay tool](../tools/replay_long_code_pilot.py) hash-verifies the saved CF32, E4, serial and metadata files, then reanalyzes them with the current 500 ms timing search and detector thresholds.

Across five matched physical pairs, all ten finite captures passed integrity and all five source schedules passed shutdown. The E4 fixed-code score passed only 2/5 pairs and complex-I/Q passed 0/5, so physical code reception is **INCONCLUSIVE**. The current-code [01:18 replay](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-20261129T0206Z.json), [01:33 three-pair replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-20261129T0206Z.json), and [01:43 replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-20261129T0206Z.json) preserve every capture reference and reanalysis score; each reports input integrity PASS and `hardware_accessed=false`. The [full TX report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29) documents exact controls, cadence, negative results and reproduction commands. Final status-only probes confirm both ESP8266 radios off: [Board A](../evidence/physical/rx/board-a-post-long-code-realigned-20261129T0144Z.json), [Board B](../evidence/physical/tx/board-b-post-long-code-realigned-20261129T0144Z.json).

The `k=12` set demonstrates fixed-source scheduling/shutdown and intermittent E4 response but does not qualify reception. The separate `k=11` result below passes the fixed known-code E4 gate in 3/3 pairs. Neither result recovers payload or establishes calibrated RF amplitude/frequency, sensitivity, spectrum, EIRP or compliance.

## `k=11` fixed-code response and timing-search sensitivity — 2026-11-29 02:22–02:25 UTC

The new controller `--window-k` setting enabled a one-variable receive comparison. At `k=11`, the three 4,096-result blocks spanned 3.681 s at about 1,112.8 IQ_EST results/s and 278.2 paired E4 readings/s. The same fixed 31-chip TX, channel, gain profile and RX PLL +8 setting were retained. All three bounded source schedules passed completion and shutdown checks; all captures passed framing and hash validation.

The fixed mark-high code passed the 0.80 active and 0.20 active-minus-baseline E4 gates in 3/3 pairs. Complex-I/Q remained 0/3. See the [one-pair comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.json), [two-pair repeat comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.json), [first replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.replay-20261129T0225Z.json), and [repeat replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.replay-20261129T0225Z.json). This is known-code detection through a relative, undocumented E4 estimator only; payload reception remains INCONCLUSIVE.

The offline replay and synthetic-screen tools now accept an explicit E4 period tolerance while preserving the previous ±0.5% default. At ±2%, the seeded screen retained 499/500 positive controls and had zero false hits in six 500-trial null classes: [screen receipt](../evidence/offline/long-code-e4-pilot-start500ms-period002-gate080-seed8266-500trials.json). Reanalysis of the five earlier `k=12` physical pairs at this wider tolerance still detected only 2/5 and increased several radio-off baseline scores: [01:18](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:33](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:43](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-period002-20261129T0218Z.json). Therefore the default search remains ±0.5%; this does not establish a general receiver timing tolerance.

Final status-only probes after the long-code test identified Board A / COM21 as RX 0.1.10 radio-off with AGC restored and Board B / COM24 as TX 0.1.14 radio-off with shutdown checks passed: [Board A](../evidence/physical/rx/board-a-post-k11-long-code-20261129T0223Z.json), [Board B](../evidence/physical/tx/board-b-post-k11-long-code-20261129T0223Z.json). That long-code test decoded no payload. A separate fixed ASK frame was subsequently decoded through E4; calibrated RF amplitude, spectrum, EIRP and compliance remain NOT-RUN.

## Fixed ASK frame TX 0.1.15 — 2026-11-29

Board B / COM24 was reflashed to TX 0.1.15 after reidentification and validating the [288,672-byte image](../dist/tx-0.1.15/sdr8266-tx-fixed-2412-0.1.15.bin) and its [build receipt](../evidence/build/tx-fixed-2412-0.1.15.json). SHA-256 is `CF92AE7E1FF5BDE16EB39A63DAD09D9E5731D04B6B448C7E162B80AD27F6680A`. The image supports a fixed `55 d3 01 a5 f5` two-level ASK frame at 33.33 bit/s, channel 1 / 2412 MHz, with explicit arm/start, radio-off startup and 1.4 s hard gate.

Across three matched Board B TX / Board A RX pairs at `k=11`, RF0/VGA0, 4,096 IQ_EST results and 16x E4 stride, the frame decoder recovered sync, sequence `01`, payload `a5` and CRC `f5` in 3/3 active captures; all three radio-off baselines had no frame decode. Capture transport and three TX completion/shutdown checks passed. The CF32/IQ-magnitude path did not decode. See the [one-pair receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-20261129T0249Z.ask-link.json), [two-pair repeat receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z.ask-link.json), [three hash-checked offline replays](../evidence/physical/link), and [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). Earlier TX 0.1.14 gated-OOK attempts are also retained and failed to resolve the frame sync/CRC: [initial](../evidence/physical/link/board-b-to-board-a-ask-k11-20261129T0233Z.ask-link.json) and [RX-first](../evidence/physical/link/board-b-to-board-a-ask-k11-rxfirst-20261129T0238Z.ask-link.json).

The host reanalysis suite passes 191 tests, Python compileall passes, and `git diff --check` passes. A later `k=10` repeat passed 3/3 in each board direction, again with 0/3 baseline decodes: [Board B TX → Board A RX comparison](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z.ask-link.json) and [Board A TX → Board B RX role-reversed comparison](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944.ask-link.json). Each of the six captures passed a separate [hash-checked offline replay](../evidence/physical/link). Board roles were restored afterward; current status-only probes identify Board A RX 0.1.10 and Board B TX 0.1.15 as ESP8266EX / 4 MiB devices with radios off: [Board A](../evidence/physical/rx/board-a-final-restored-20261129031200.json), [Board B](../evidence/physical/tx/board-b-final-restored-20261129031200.json). This remains one fixed-frame functional demonstration. Arbitrary frames, broader timing or power margin, continuous communication, calibrated RF output and compliance remain unqualified.

## ASK PLL offset and cadence screen — 2026-11-29

The [TX physical report](TX-PHYSICAL-TEST.md#ask-frame-cadence-and-independent-pll-offset-screen--2026-11-29-0436-0500-utc) catalogs eight three-pair aggregate receipts and adjacent raw capture/replay sidecars. All 48 full captures passed physical transport integrity and hash-checked offline replay integrity. All 24 complete source schedules passed completion/shutdown; the 12 noncenter TX offset schedules also verified center restore. One superseded host parser attempt is retained separately and records a bounded 18-symbol start followed by verified ESTOP/center restoration.

Evidence disposition: fixed E4 frame decode **PASS** for centered and TX +8 at `k=11`/16× (3/3 each), **INCONCLUSIVE** for TX −8 at the same settings (2/3), and **INCONCLUSIVE** across centered/RX ±8/TX ±8 at `k=12`/4×. Complex-I/Q exact frame decode is **NOT-DEMONSTRATED** in all 24 active captures. No absolute carrier, power, sensitivity, spectrum, EIRP or compliance measurement was made. Status-only receipts confirm Board A radio-off/AGC-restored and Board B radio-off/PLL-centered after the screen.

## Mirrored receiver gain order — 2026-11-29

The fixed/AGC/AGC/fixed `k=11` follow-up is preserved by the [physical aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json), four per-pair ASK receipts and raw IQ/E4 captures, eight [hash-checked offline replay receipts](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-replay-20261129T051912Z.json), and preflight/postflight status probes. All eight transport captures and replays passed integrity checks; all four bounded TX schedules completed and shut down. E4 decoded fixed-gain profile 0 in 2/2 captures and AGC in 0/2; two AGC baselines and one active AGC capture contain partial candidates and remain INCONCLUSIVE. CF32/IQ-magnitude yielded no CRC-valid frame. This is a small matched-order result, not a calibrated receiver or causal AGC measurement. The reusable [physical runner](../tools/run_ask_gain_mirrored_screen.ps1) enforces ESP8266 identity, radio-off preflight/postflight and per-frame shutdown checks.

The paired-stream timing/DC/quantization comparison is the [offline analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json). It verifies the physical UART and sidecar hashes, exact 4:1 CF32/E4 rate/index relation, and independent replay. At E4-derived timing, the two fixed-gain frame captures show strong E4 in-sample mark/space separation; CF32 magnitude is inconsistent and paired-off mean/median DC subtraction recovers no CRC-valid frame. An exploratory in-sample complex-vector fit gives 55% and 62.5% accuracy on the two fixed captures, while both matched radio-off projections give 50%; their fitted directions differ by 125.34°. These known-bit measurements are not a decoder or calibrated RF result. Reproduce with [analyze_ask_iq_e4.py](../tools/analyze_ask_iq_e4.py).

## RX_IQ raw-register experiment — 2026-11-29 11:36–11:53 UTC

RX 0.1.11 adds an opt-in sparse raw sidecar for candidate registers `0x60000580..0x6000058C`, captured at one snapshot per eight output IQ_EST records and capped at 2,048 IQ_EST outputs. Two Board B TX 0.1.16 / Board A RX 0.1.11 profile-0 pairs on channel 1 / 2412 MHz produced four 2,048-result captures; all IQ/E4/moment wire frames passed integrity. Active E4 replay decoded the fixed frame 2/2, radio-off controls decoded 0/2, and CF32 magnitude decoded 0/2. Every raw register word was exactly zero in all active and off snapshots. The analysis reports no correlations for constant input and explicitly leaves field semantics unverified.

This is only a direct MMIO-read result. The pinned SP8ESA receiver note describes these locations as second-order statistics based on `ram_rxiq_get_mis`, but the local RX path does not call that routine. The installed core's `libphy.a` contains the nontrivial symbol, while its usable prototype and call preconditions remain unresolved. Do not present the zeros as verified second-order statistics or as evidence against the upstream report. See the [physical RX report](RX-PHYSICAL-TEST.md#sparse-rx_iq-register-observation--2026-11-29-1136-1141-utc), [analysis receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-analysis.json), [link receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json), and the independently hash-checked [active/off replay receipts](../evidence/physical/link). Board A / COM21 was then reflashed with the same RX 0.1.11 image using esptool 4.14.0; write-hash verification passed, and the next identity probe reported 8,128 free heap, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-flash-rx0111-verified-20261129T1153Z.json), [status](../evidence/physical/rx/board-a-post-verified-rx0111-flash.json)). Board B / COM24 TX 0.1.16 independently passed its radio-off/shutdown probe ([status](../evidence/physical/tx/board-b-final-after-rx0111-write.json)).

## RX second-order routine SDK and ROM inspection — 2026-11-29 12:09–12:40 UTC

The pinned Arduino ESP8266 core selects `NONOSDK22x_190703` by default for RX; the `libphy.a` hash and `nm`/`objdump` evidence are recorded in the [audit receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json). `ram_rxiq_get_mis` is defined in `phy_chip_v6_cal.o`, referenced by `phy_chip_v6.o`, and installed by `register_chipv6_phy` at PHY table slot 18. The function reads the four candidate words, shifts them based on `a2`, performs multiword arithmetic and writes two output bytes through `a7`. The SDK RAM helper `ram_rxiq_cover_mg_mp` at object offset `0x1f30` calls slot 18 at `0x1ff6` with a two-byte output buffer.

A read-only 64 KiB ROM capture from Board A / COM21 (ESP8266EX) confirms that the parallel `rom_rxiq_cover_mg_mp` helper also loads and calls slot 18 at ROM addresses `0x40008c0f` and `0x40008c15`. The caller supplies a two-byte output buffer. The exact argument meanings and the application operation that reaches either cover helper remain unresolved; no direct call was made and no callback result was captured. Board A returned to RX 0.1.11, AGC restored, radio off; Board B reports TX 0.1.16 and radio off. This evidence does not change the direct raw-read finding: the all-zero snapshots are not callback output and neither validate nor refute the upstream second-order-statistics claim. The raw ROM dump remains in a private temporary location and is not committed. See the [audit note](../research/ram-rxiq-get-mis-audit.md) and [RX physical report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

The follow-up [CF32/E4 spectral receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-spectrum-analysis.json) hash-checks and replays both direct active/off pairs. The output cadence is 1,112.935 CF32 records/s and about 278.234 E4 values/s; their common bin spacing is 0.543 Hz. E4 decodes the owned profile-0 frame in 2/2 active captures, while CF32 magnitude and baseline-mean-corrected magnitude both yield 0/2 CRC-valid frames. The periodograms are labelled in estimator-output sequence coordinates, not RF frequency or bandwidth. Most CF32 complex AC-periodogram power is above four times the symbol rate, whereas almost all separate E4 statistic power is below one symbol rate. The result documents a CF32/E4 path divergence and does not identify its cause.

RX IQ_EST mode 1 was built as ESP8266 firmware 0.1.12, physically written and hash-verified on Board A, then compared with mode 0 on the same bounded 2412 MHz ASK source and capture settings. Each mode has five active/off pairs: E4 decodes 5/5 for both modes, CF32 magnitude decodes 0/5 for both, and radio-off controls remain negative. Mode 1's post-hoc E4-timed CF32 known-bit statistic averages 50.5% in-sample accuracy versus 42.5% for mode 0, but remains near chance and never produces a CRC-valid CF32 frame. The comparison is **INCONCLUSIVE** for any mode-1 benefit; its periodogram ratios are sequence-domain measurements, not RF SNR. The [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) links all four analysis files and their physical source receipts. Board A was restored to RX 0.1.11, AGC and radio-off; Board B remains TX 0.1.16 radio-off. The tested [0.1.12 image](../dist/sdr8266-rx-iqest-0.1.12.bin) and [build receipt](../evidence/build/rx-iqest-0.1.12.json) are retained.

## RX clock comparison and expanded prior art — 2026-11-29

RX 0.1.17 at 160 MHz was matched against RX 0.1.16 at 80 MHz on Board A using the same 1,024-output D=15 / 100 kHz low-IF capture and fixed Board B 2412 MHz source. Active output cadence increased from 13.93k/s to 25.32k/s (1.82×); all 384 IQ/E4 transport frames passed, but no low-IF frame decoded. The experiments were sequential, so source-on/off contrast does not isolate the clock effect. See the [matched clock report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) and [RX 0.1.17 build receipt](../evidence/build/rx-iqest-0.1.17.json).

The additional prior-art search identified [ESPBoOm8266](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd), a separate GPL-3.0 finite raw-I/Q burst path, and [ESPBoOm8266TX](https://github.com/kaboom748/ESPBoOm8266TX/tree/e165a46e6718a07abdcfaf2ca53cdb687dd75e07), a gated-carrier/web controller. They remain read-only references; no source was copied or firmware executed. An independently written local raw-burst target has since been flashed and exercised with a controlled owned source. See the [reconstruction note](ESPBOOM8266-RAWIQ.md), [physical RX report](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc) and [specimen instructions](../specimens/rawburst/README.md) for the result and limits.

## ESPBoOm8266 raw-I/Q host reconstruction — 2026-11-29

A source-clean host path now decodes the pinned reference's 32-bit word and little-endian 20-bit compact formats into dimensionless CF32, with explicit `A − jB` ordering, `/512` normalization, a user-supplied unmeasured sample rate, and unknown continuity outside the finite payload. The deterministic [fixture](../evidence/offline/rawburst-tone-256/fixture.json) contains both representations of one 256-sample 128 kHz synthetic tone. The two decoded CF32 files have the same SHA-256; the [conversion receipts](../evidence/offline/rawburst-tone-256) preserve input/output hashes and metadata. No ESP8266 or RF path was used for that host reconstruction. The independent target passes its linked map gate and has since completed 20 bounded physical CAP20 captures; the ±12 response passed while the preregistered multilevel linearity gate failed. Details and the candidate near-DC limitation appear below.

## ESP8266 raw-burst physical qualification — 2026-11-29 17:11–17:22 UTC

Board A / COM21 ran the source-clean rawburst 0.1.0 target for four controlled 2,048-sample captures against Board B / COM24's fixed channel-1 / 2412 MHz low-power toneburst. Every CAP20 payload was 5,120 bytes and passed CRC, exact sample count, unwritten/overrun/guard checks and Board A's post-capture radio-off readback. All four source sessions returned TX_STOPPED with their shutdown checks passing. The pinned target image and static SRAM placement receipt are linked in the catalogue row above.

The fourth capture's request-to-payload interval was 576.21 ms (71.09 kbit/s effective payload), and request-to-END was 581.83 ms. These include snapshot time, protocol header/end and host scheduling; they are not pure UART goodput. Trigger-to-DONE was 4,138 CPU cycles at the target's 80 MHz clock setting. The 40 MS/s decode value is a user-supplied replay assumption, not a measured sample clock. The fourth replay has 0 Hz strongest bin, −7.48 dBFS strongest-bin level and dimensionless RMS 0.49474. A centered source and receiver DC cannot be distinguished with this active-only test. Raw source-off capture was not taken to avoid uncontrolled ambient RF.

Thus finite acquisition, transfer integrity and radio-off recovery are **PASS**. Source-specific raw-I/Q detection is **INCONCLUSIVE**; calibrated sample rate, RF power/frequency/spectrum, sensitivity, bandwidth, continuous DMA safety and third-party frame reception are **NOT-RUN**. Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off; Board B remains TX 0.1.16 with shutdown checks passing and radio off ([Board A](../evidence/physical/rx/board-a-post-rawburst-repeat-restore-20261129T1722Z.json), [Board B](../evidence/physical/tx/board-b-post-rawburst-repeat-20261129T1722Z.json)).

## Controlled raw-burst TX-offset response — 2026-11-29 17:36–17:42 UTC

Four additional Board A / COM21 rawburst captures used Board B / COM24's fixed low-power channel-1 source, two at requested TX PLL +12 units and two at −12. Four previously collected center captures were analyzed as controls. All eight CAP20 payload hashes and exact sample counts passed; each offset trial acknowledged its requested setting and verified TX stop, center-offset restoration and post-capture radio-off state. The [analysis receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json) reports minimum offset-capture lag-one coherence 0.99846 and a median plus-minus phase-slope difference 0.00061147 cycles/sample. This exceeds the predeclared 0.0001 cycles/sample response threshold and passes as a repeated response to the controlled TX offset.

At the supplied 40 MS/s replay assumption, that delta is 24.46 kHz versus the nominal requested 23.44 kHz. Neither the replay sample rate nor TX PLL step is calibrated, and firmware has no TX gate-state readback exactly at the raw snapshot instant. Therefore this result supports a relative source-correlated sample-domain response; it does not establish absolute frequency, RF output level, sensitivity, receiver bandwidth, continuous acquisition or compliance. The follow-up ends with fresh radio-off probes: [Board A RX 0.1.16, AGC restored](../evidence/physical/rx/board-a-post-rawburst-offset-20261129T1742Z.json) and [Board B TX 0.1.16, center PLL offset and shutdown checks](../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json). Original private flash backups remain unchanged.

## Raw-burst multilevel offset characterization — 2026-11-29 17:47–17:54 UTC

The follow-up preregistered two captures at every TX PLL setting in −12, −9, −6, −3, 0, +3, +6, +9 and +12 units, with four existing center captures retained. All 20 sample payloads passed hash/count/CAP20 and firmware integrity checks; all 16 nonzero-offset source schedules acknowledged the setting and verified stop, center restoration and post-capture radio-off. The [multilevel analysis receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json) records every capture and the fitted group medians.

The predeclared whole-range result is **FAIL**: group medians are nonmonotonic and linear-fit R² is 0.8063 versus the required 0.95. Minimum measured lag-one coherence is 0.9911. The negative-and-center branch has R² 0.3730; the post-hoc center-to-positive branch is monotonic with R² 0.9723. The two −9 estimates span 0.050–0.925 phase cycles across 2,048 samples, conditional on the supplied 40 MS/s rate. Near-zero IF combined with mean removal and short capture length is a candidate explanation, not a verified cause. The earlier ±12 contrast gate remains PASS but does not qualify full-range tuning or calibrated frequency.

After the scan, Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off ([verified flash](../evidence/physical/rx/board-a-restore-rx0116-after-multilevel-20261129T1753Z.log), [identity](../evidence/physical/rx/board-a-post-rawburst-multilevel-20261129T1754Z.json)). Board B remains TX 0.1.16, offset zero, shutdown checks passing and radio off ([status](../evidence/physical/tx/board-b-post-rawburst-multilevel-20261129T1754Z.json)).

## Rawburst fixed-RX-LO scan — 2026-11-29 18:20–18:24 UTC

Rawburst 0.1.1 added bounded RX PLL requests ±12 units with explicit disclosure that the private SDK helper has no hardware readback. Board A / COM21 ran +12 while Board B / COM24 emitted the existing fixed low-power four-pulse toneburst on channel 1; its requested TX offsets were interleaved across −12, −9, −6, −3, 0, +3 and +6, twice each. The [run receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-run.json) links 14 CAP20 payloads and their capture sidecars. The independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json) rechecks every payload hash. All 14 captures passed count/CRC/map/guard/overrun/unwritten and receiver radio-off checks; all source stops, TX center restores and shutdown checks passed.

The predeclared response gate **PASS**es with two captures per setting, minimum lag-one coherence 0.99397, monotonic group medians and R²=0.95366 (threshold 0.95). Under the uncalibrated 40 MS/s replay assumption the fitted response is 915.0 Hz per requested TX PLL unit; the nominal setting is 976.56 Hz/unit. The receiver has no PLL readback, and TX gate status was not exposed at the exact capture instant. This supports a repeatable setting-correlated sample-domain response, not calibrated RF frequency, power, bandwidth, sensitivity or compliance. Board A was restored to hash-verified RX 0.1.16 / 80 MHz, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-restore-rx0116-after-rxlo-scan-20261129T1824Z.log), [identity](../evidence/physical/rx/board-a-post-rxlo-scan-20261129T1824Z.json)); Board B remains TX 0.1.16, centered and radio off ([status](../evidence/physical/tx/board-b-post-rxlo-scan-20261129T1824Z.json)).

## Role-reversed RX-LO replication — 2026-11-29 18:37–18:38 UTC

The receiver and source roles were reversed: Board B / COM24 ran rawburst 0.1.1 RX +12 and Board A / COM21 ran the fixed TX 0.1.16 source. The [run receipt](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json) preserve all 14 captures. Every CAP20 count/CRC/hash/integrity and off-state check passed; every bounded source stop and center restore check passed. The preregistered response gate is **FAIL**: minimum coherence 0.99765, group medians nonmonotonic and R²=0.91944 (threshold ≥0.95). This scan was analyzed separately from the first pairing (R²=0.95366); the response did not replicate across receivers. PLL controls and sample rate remain uncalibrated, and source gate state at capture is unobserved. No absolute RF or compliance claim follows.

Both boards were restored with verified images and fresh status-only probes: [Board A RX 0.1.16, AGC restored and radio off](../evidence/physical/rx/board-a-post-rxlo-reversed-20261129T1841Z.json); [Board B TX 0.1.16, centered with shutdown checks passing and radio off](../evidence/physical/tx/board-b-post-rxlo-reversed-20261129T1841Z.json). The original private full-flash backups remain outside the repository.

## TX 0.1.18 gate-window and rawburst RX-LO qualification — 2026-11-29 19:05–19:25 UTC

The TX 0.1.17 admission check failed before CAP20. Its read-only gate query took 4,461 µs; firmware readback reported 6,700 µs remaining, leaving a conservative 2,239 µs at the host reply against the required 2,500 µs. No CAP20 request or payload was produced. The [admission receipt](../evidence/physical/rx/rawburst-rxlo-livegate-probe-20261129T1905Z/admission-failure.json) classifies this as a source-gate admission failure, not an RX failure. Recovery confirmed Board B / COM24 radio off with RX PLL center restore issued and verified; Board A / COM21 reported source completion, shutdown checks and TX PLL center restoration.

TX 0.1.18 adds an explicit one-shot `RAWBURST_WINDOW`: a 30 ms tone-gate pulse with an independent 100 ms SDK gate deadline and a read-only `TX GATE?` query. Startup remains radio-off and the pulse requires explicit operator arm/start. The [target build receipt](../evidence/build/tx-fixed-2412-0.1.18.json) records the 289,728-byte image and SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; the exact image is [dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

The one-shot physical CAP20 probe is **PASS** for finite acquisition, transport integrity and bounded-source shutdown. It captured 2,048 signed complex samples (5,120 bytes; SHA-256 `8B1F4CB50B04588551CC522FEC64EA33D36E024707DA2AF4030DB69AF90EB76A`). Gate readback was active with 27,332 µs at firmware readback and a 23,307 µs conservative lower bound at host reply; query RTT was 4.025 ms, and the CAP20 write followed the reply by 0.0303 ms. Payload transfer completed 596.483 ms after the host request (68.669 kbit/s effective, including capture, framing and host scheduling). The firmware reported the 30 ms window complete, radio off and TX PLL center restoration verified; the receiver ended radio-off with RX center restoration issued. See the [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and [payload](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20). The nominal 40 MS/s is user-supplied, not measured; requested PLL offsets are uncalibrated, and the gate query does not timestamp the internal sample trigger. No absolute RF, sensitivity, bandwidth or compliance claim follows.

The separate 14-capture TX 0.1.18 scan has **PASS** for all CAP20/count/hash/CRC/guard checks, live-gate readback admission, source shutdown, RX off and PLL-center restoration. Its independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json) is **FAIL** only on the preregistered R² criterion: minimum coherence 0.998695 and all seven group medians are monotonic, but R²=0.9490436 is below 0.95. This is a narrow failure of the requested-setting phase-slope fit, not evidence that the bounded source or capture transport failed. Keep this scan separate from earlier pairings: TX/RX PLL requests and the 40 MS/s replay rate remain uncalibrated, so there is no absolute frequency or RF-output result.

A subsequent independent 14-capture run is preserved in [rawburst-rxlo-window-repeat-20261129T1917Z](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json) and its separate [analysis](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json). It is **PASS** against the same requested-setting response gate: two captures per each of seven offsets, minimum coherence 0.9991074, monotonic increasing group medians and R²=0.9874818. This is an independent run result and is not pooled with or used to change the 19:15 **FAIL** (R²=0.9490436). The pass establishes only the preregistered relative sample-domain response in that run; requested PLL units and 40 MS/s replay rate are uncalibrated, and it does not supersede the earlier role-reversed replication failure.

The third independent sweep, [run receipt](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), also passed 14/14 CAP20 transport and recovery checks but **FAILS** the response gate. Its group medians remain strictly monotonic increasing; one TX +6 capture has a sign-inconsistent slope (+0.0006923 cycles/sample versus −0.0003095 in its paired capture), producing R²=0.7417775 despite minimum coherence 0.9940574. The 19:15, 19:17 and 19:21 outcomes remain separate: **FAIL / PASS / FAIL**.

A fourth, opposite-sideband sweep used requested RX −12 with TX −6..+12. Its [preregistration](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-preregistration-20261129T1923Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) preserve 14/14 capture/recovery PASS and response-gate **FAIL**: minimum coherence 0.7800703, nonmonotonic group medians and R²=0.3639067. The near-DC relative +6 group produces a large unstable phase slope in the supplied-rate analysis.

A fifth scan held requested RX +12 and excluded TX +6 so all six TX groups (−12..+3) remained at least nine requested units apart from the receiver setting. The [preregistration](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-preregistration-20261129T1925Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) report 12/12 CAP20 and recovery checks **PASS**, but response-gate **FAIL**: minimum coherence 0.9995202, one inversion between the −9 and −6 group medians, and R²=0.9266436. Excluding the earlier near-DC relative endpoint did not clear the full gate. Across all five scans, results are **FAIL / PASS / FAIL / FAIL / FAIL**. Repeatable controlled-setting source attribution/tuning response remains **INCONCLUSIVE**, although the rawburst acquisition and recovery path pass. Keep all scans separate; do not pool captures or generalize the single passing scan.

## Fixed-TX receiver-offset near-DC spread screen — 2026-11-29 19:35–19:42 UTC

This was a separate receiver comparison, not another source-offset scan. Board A / COM21 held TX 0.1.18 at requested +6 on channel 1; Board B / COM24 ran rawburst 0.1.1 at requested RX +12, 0 and −12, in 12 balanced blocks (12 captures per setting), 2,048 samples each. All 36 CAP20 payloads passed count/hash/integrity and recovery checks; source shutdown and TX-center restoration passed. Each receiver sidecar reports radio-off after capture and the center-restore command state; at RX offset 0, the firmware records no restore command because it was already centered. The RX PLL helper has no hardware readback, so these are command/software checks, not measured physical LO offsets. See the [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run accounting](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) and [per-capture sidecars/raw payloads](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z).

The preregistered symmetric near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control (RX −12) had dominant slope sign in 12/12, MAD 1.8181e−5 cycles/sample and minimum group coherence 0.9942. At relative −6 (RX +12), MAD was 7.6109e−6 (0.4186× far), with zero reversals and greater absolute deviation in 2/12 blocks. At relative +6 (RX 0), MAD was 3.9305e−4 (21.618× far), with four sign reversals and greater deviation in 11/12 blocks. This is an observed one-sided +6 asymmetry in these short, user-rate-conditioned sample records, not symmetric support for a near-DC effect. The 40 MS/s replay rate is supplied, not measured; requested PLL settings are uncalibrated. No frequency calibration, bandwidth, sensitivity, continuous-capture or general receiver qualification follows, and these captures are not pooled with the five prior RX-LO scans.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

This preregistered follow-up tested whether the relative +6 phase-slope spread followed the requested relative setting across common-mode RX/TX requests. Board A / COM21 supplied TX 0.1.18 single 30 ms `RAWBURST_WINDOW` pulses; Board B / COM24 ran rawburst RX 0.1.1. On channel 1 / nominal 2412 MHz, it captured five conditions in 12 balanced blocks (12 captures per condition; 60 total), each 2,048 samples. The [preregistration](../evidence/physical/rx/rawburst-plus6-commonmode-preregistration-20261129T2005Z.json), [run receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json) and [capture sidecars and payloads](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z) retain the ordered data.

All 60 captures passed CAP20 payload/count/hash/recovery checks, source gate admission, and TX shutdown/offset-center restoration; receiver radio-off checks passed. Conservative gate-margin lower bounds at host reply ranged from 22.656 to 23.581 ms, above the required 2.5 ms. RX PLL settings have no hardware readback; capture metadata records requested configuration, not a measured receiver LO. The 40 MS/s replay rate is user-supplied, not measured.

The analysis is **INCONCLUSIVE** for general relative-offset attribution. The preregistered dominant-sign threshold is 11/12. One +18 far control, TX +12 / RX −6, had a positive dominant sign in only 9/12 captures (75%), so the far-control sign screen failed; the other +18 control, TX +6 / RX −12, met it at 11/12. Both requested +6 conditions showed elevated phase-slope MAD against their matched +18 controls: TX +6 / RX 0 was 49.50× with greater absolute deviation in 11/12 blocks; TX +12 / RX +6 was 13.01× with greater deviation in 9/12. The requested −6 condition (TX +6 / RX +12) was ambiguous at 1.11× its matched far control and 6/12 blocks. Minimum lag-one coherence was 0.8885, above the 0.8 eligibility threshold, but it does not override the failed far-control criterion.

Both +6 groups also had median centered relative code RMS around 0.026, compared with about 0.22 for the −6 and +18 groups. This is relative code-domain evidence consistent with weak-record phase-slope instability as a possible confound; it does not establish the cause, RF level, or a receiver capability. PLL units and the supplied sample rate remain uncalibrated, so no frequency-in-Hz or stable receiver-performance claim follows. Keep this experiment separate from the prior five source-offset scans and the 36-capture fixed-TX/RX-offset screen; do not pool their results.

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC — DERIVED-DESCRIPTIVE

The offline [quality analyzer](../tools/analyze_rawburst_commonmode_quality.py), [quality module](../python/sdr8266/rawburst_quality.py) and associated [test module](../tests/test_rawburst_quality.py) revalidated all 60 CAP20 payloads against the capture hash chain and emitted a separate [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json), `DERIVED-DESCRIPTIVE` / `DESCRIPTIVE_ONLY`, chain SHA-256 `A396580513A93E6EBE191B48EF958B1BC9B59C438CB8D8CDF8F262E435536CC0`. It compares lag estimates at 1, 2, 4, 8, 16, 32, 64 and 128 samples plus full-record and four-segment Hann spectra from the same finite records; these are alternate analyses of the same samples, not independent physical measurements.

At lag one, the two requested +6 groups have slope MADs of 3.20e−4 and 4.51e−4 cycles/sample. Their longer-lag median slope estimates collapse toward zero and vary in sign; coherence also degrades at longer lags. By contrast, both +18 controls and the −6 group retain much tighter estimates from lag 8 onward, with median slopes near their lag-one values. The full 2,048-point FFT spacing is 1/2,048 = 0.0004883 cycles/sample, too coarse to resolve the nominal requested +6 offset under the supplied sample-rate/PLL assumptions. Both +6 groups' median non-DC peak is the −1 bin, the same as the −6 group, so the spectrum does not validate phase direction.

A deterministic signed-10-bit clean +6 tone at matched centered RMS 0.02566 has median lag-one absolute error 2.99e−6 cycles/sample and minimum coherence 0.99991. Low code RMS alone therefore does not explain the physical spread under this clean tone-plus-DC model. The fixture isolates estimator/quantizer behavior only; it is not an RF-path model. All physical sample and PLL rates remain uncalibrated, and the scan's receiver attribution remains **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:21–20:40 UTC

The TX 0.1.19 ESP8266 target build passed image-header/checksum validation: 289,824 bytes, SHA-256 `D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`. It uses the pinned ESP8266 platform 4.2.1 / core 3.30102.0, 80 MHz CPU and 4 MiB ESP-12E profile. The [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), tracked [exact image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), [per-image checksum manifest](../dist/tx-0.1.19/SHA256SUMS.txt) and [distribution checksum manifest](../dist/SHA256SUMS.txt) are retained.

Board A / COM21 passed status-only probes before and after the update, reporting TX 0.1.18/radio off then TX 0.1.19/radio off with shutdown checks passing. The post-scan Board A status also reports TX 0.1.19, radio off and shutdown checks passing. See the [pre-update status](../evidence/physical/tx/board-a-pre-tx0119-20261129T2023Z.json), [post-update status](../evidence/physical/tx/board-a-post-tx0119-20261129T2025Z.json) and [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json). These status receipts contain no unique chip identifiers; the status probes themselves do not start custom transmission.

TX 0.1.19 implements `TX GATE?` telemetry for active state, gate readback, current fixed-frame symbol index, remaining symbol time and ASK scale code. The [host capture API](../python/sdr8266/rawburst_capture.py) selects only profile 0's first off/on symbols, checks the expected gate/symbol/ASK code and at least 2.5 ms conservative remaining time after serial-query RTT before CAP20. It issues TX STOP after the receiver's `DATA` header and before UART payload drain, then validates the stop response, capture CRC/END and shutdown/restoration checks. In this scan the stop acknowledgements recorded 5–7 frame bits started. This validates control and bounded acquisition/recovery behavior; it does not timestamp RF cessation.

The preregistered [plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) describe 96 CAP20 captures / 48 pairs: 12 paired off/on observations at each of four requested settings (relative +6 twice, −6 control, and +18 far control). All 96 payload framing/hash checks and source gate/symbol/ASK63 telemetry checks passed; source stops, receiver radio-off state and requested receiver center-restore command checks also passed. RX PLL offset has no hardware readback, so restore evidence is command/firmware-side only; at requested RX offset 0 the receiver was already centered and no restore command was issued. The capture/recovery gate is **PASS** for this bounded finite protocol.

The corrected [analysis receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for the preregistered source-correlation claim. Its primary paired centered-RMS metric required at least 10/12 positive deltas and a positive median at both requested +6 settings. Each +6 setting had only 6/12 positive pairs; the TX +6 / RX 0 median was +0.018392 relative code units, while TX +12 / RX +6 was −0.057946. No +6 source correlation is established. Secondary measures are mixed: the far +18 control had positive DC-magnitude deltas in 10/12 pairs (median +0.039270 relative code units), while −6 had 7/12, TX +12/RX +6 had 6/12 and TX +6/RX 0 had 4/12. That post hoc far-control DC result is not evidence for a +6 response; raw-power deltas are also mixed.

The run supplied 40,000,000 samples/s but did not measure the physical sample rate; requested PLL units are uncalibrated and RX PLL has no hardware readback. Each capture reports 4,472 trigger-to-DONE CPU cycles (55.9 μs at the configured 80 MHz), which is CPU-cycle accounting and not a measured acquisition duration or sample cadence. The recorded mean DATA-header-to-source-finish-callback completion was 259.206 ms (range 257.956–260.238 ms); this includes the full stop/status completion path and is not an RF-off timestamp. Emission may continue during receiver shutdown. The captured acknowledgements only show that 5–7 frame bits had started. Host instrumentation added later now records separate DATA-header-to-STOP-write, TX_STOPPED-ack and full callback-completion times for future runs; it does not retroactively add those event times to these 96-capture receipts.

Accordingly, disposition is **PASS** for the bounded CAP20/capture-integrity/source-stop/recovery protocol, but **INCONCLUSIVE / NOT ESTABLISHED** for source-correlated receiver response. No calibrated RF frequency, amplitude, sensitivity, bandwidth, compliance, or continuous receiver capability is claimed.

## TX 0.1.19 ASK-level rawburst attempt 001 — INCOMPLETE

The [preregistration](../evidence/physical/rx/rawburst-asklevel-preregistration-20261129T2057Z.json) scheduled two read-back ASK levels and two receiver-only controls. Its [physical run receipt](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) records all 24 ASK source captures passing, but all 24 controls timed out before receiver `INFO`; no CAP20 payload was produced for those controls. This is a host control-path failure and an **INCOMPLETE** run, not evidence for or against reception. The source board's initial/final status remained radio-off. No receiver-only ambient sample capture was made.

## TX 0.1.19 ASK-level versus OOK gate-off correlation — 2026-11-29 21:04–21:07 UTC

The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) uses 12 randomized blocks of ASK32, ASK63, and two controlled OOK gate-off states. All 48 finite CAP20 captures passed payload/hash/source-readback/stop/recovery checks. The [run receipt](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-run.json) and its per-capture payloads/sidecars retain the sequence. The independent [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) is **INCONCLUSIVE**: 9 positive, 2 negative and 1 zero ASK32-minus-ASK63 raw-energy deltas; median absolute ASK delta 0.006656 versus 0.046578 for paired OOK gate-off controls (ratio 0.143; required ratio 3.0). No ASK-level association is established. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) reports both ESP8266EX radios off; Board A TX 0.1.19 shutdown checks pass and Board B RX 0.1.1 is centered. PLL and sample-rate calibration, RF output level, sensitivity and bandwidth remain NOT-RUN/INCONCLUSIVE.

## E4 fixed-frame repeatability follow-up — 2026-11-29

Three current three-pair E4 checks all passed finite capture integrity and TX completion/shutdown controls, but each yielded 0/3 active CRC-valid frames. The last trial restored the exact RX 0.1.10 / TX 0.1.16 versions that had passed 3/3 earlier that day, so the result is **INCONCLUSIVE** for repeatability and cannot be attributed to firmware from this non-contemporaneous comparison. See the [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json), [three run receipts and capture artifacts](../evidence/physical/link), [historical 3/3 reference](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), and final [Board A / Board B radio-off status](../evidence/physical/link/board-pair-e4-txrev-control-postrun-20261129T212650Z.json). No calibrated RF property is inferred.

## Direct rawburst CAP20 workbench replay — 2026-11-29

The Windows workbench now opens a finite .cap20 capture directly when the adjacent .cap20.capture.json receipt validates. The reader checks result=PASS, the signed-10-bit A/B encoding and complex convention, normalization, sample count, exact payload length, SHA-256, radio-off post-state, and the explicitly unmeasured sample-rate flag before decoding CAP20. It preserves the original capture receipt for the measurement receipt and diagnostics. A damaged or mismatched capture is rejected before replacing the current replay input.

The workbench labels the supplied 40 MS/s as **assumed** in the spectrum title, frequency axis, and status line. It leaves capture gaps and dropped samples as unknown in the visible status and as null in the machine measurement receipt. CAP20 components remain dimensionless signed-code values (I=A/512, Q=-B/512), not calibrated RF amplitude. The test uses the recorded [Board A CAP20 capture](../evidence/physical/rx/rawburst-board-a-active-01.cap20) and its adjacent receipt; it opens no serial port, plays no audio, and causes no radio activity.

The first layout check exposed a genuine 900×580 footer overflow (909 requested pixels for a 900-pixel window); the redundant filename and longer status text were removed from the footer while the plot title retains the filename and the footer keeps rate basis, sample count, gaps, and drops. See the [initial failure receipt](../evidence/ui/workbench-cap20-replay-20261129T214151Z.json). The corrected [local committed-tree qualification](../evidence/ui/workbench-cap20-replay-committed.json) passes at 1180×760 with a 1164×544 plot and at 900×580 with an 884×364 plot. The initial hosted attempt at commit `adef6ac` failed because the 1024×768 runner clipped the requested 1180×760 window. Commit [`4d6e567`](https://github.com/techrote/SDR8266/commit/4d6e567) made the standard case screen-aware while retaining the 900×580 minimum; the hosted [receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json) passes at 960×700 (944×484 plot) and 900×580 (884×364 plot). Both [push](https://github.com/techrote/SDR8266/actions/runs/46315252565) and [PR](https://github.com/techrote/SDR8266/actions/runs/46315261196) workflow runs pass, including all 337 Windows host tests and ESP8266 firmware builds. The desktop automation helper could not initialize, so screenshot-level visual inspection remains **NOT-RUN**; no screenshot, serial I/O, audio playback, or radio operation was used for these qualifications.

## Randomized three-profile ASK/E4 matrix — 2026-11-29 22:10–22:18 UTC

The preregistered [plan](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) randomized three immutable fixed-frame ASK profiles over three blocks. It retained nine matched source-active/radio-off CAP20 pairs (18 captures total), each 4,096 IQ_EST results with RX fixed RF0/VGA0, `k=11` and E4 decimation 16. All 18 hashes/framing/replays and all nine TX shutdown receipts passed.

Scalar E4 recovered the expected full profile/sequence/payload/CRC on all 9/9 active captures (3/3 per profile); radio-off baselines returned 0/9 exact frames. CF32 magnitude also returned 0/9 exact frames. The independent [hash-rechecking analyzer](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) records PASS for this matrix, while cross-session repetition remains **INCONCLUSIVE** because the preceding same-firmware profile-0 session recorded 0/3. Capture integrity, within-session E4 recovery and across-session repeatability are distinct gates. This does not establish generic complex-I/Q decoding, arbitrary payloads, continuous communication, calibrated carrier/power, sensitivity, spectrum, bandwidth or compliance. Final [Board A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json) and [Board B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json) receipts show both radios off.

## Auxiliary COM12-to-dual-S3 finite snapshot experiment — 2026-11-29 22:59–23:12 UTC

Two counter-ordered sessions used the owner-confirmed extra ESP8266 COM12 as a bounded fixed-frame source and the matching WiDAC snapshot images on COM16 and COM27. Each session produced four 16,380-word snapshots (one source-off baseline and one source-active window on each S3); all eight 65,520-byte payloads passed CRC, tail-canary, register-restore and transfer checks. Both explicit COM12 profile-0 frames ended with frame-complete shutdown readbacks, and later read-only probes confirmed both S3s returned to radio-uninitialized startup. See the [first receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [reverse-order receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json) and hash-checking [counter-order analysis](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json).

All four active/baseline code-RMS ratios were positive: 3.618× and 87.939× on COM16, 1.845× and 75.568× on COM27. Source-off baseline RMS moved 8.76× and 10.68× across sessions. With only one snapshot per condition per session, this is **INCONCLUSIVE** for source attribution and no frame decode was attempted. Native code magnitude is uncalibrated; the 16 MS/s setting is nominal and the capture is a finite snapshot, not a continuous stream. No calibrated frequency, power, spectrum, sensitivity, bandwidth, EIRP or compliance claim is made. The capture implementation and concise hardware record are in the [additional-specimen journal](../research/additional-specimens-20261129.md).

## Independent rawburst high-count cadence repeat — 2026-11-30 01:16 UTC

The preregistered repeat used a new randomized schedule seed and preserved the
same receiver, source, firmware, settings and thresholds as the initial
0.1.3 high-count run. All 25 captures and 25 TX_STOPPED checks passed. The
hash-verifying analyzer passed over 51 run artifacts and reproduced the exact
same 2.00390625 CCOUNT cycles/requested-word slope, R²=0.9999631, and per-count
medians. The conditional nominal source margin through observed DONE was at
least 21.664 ms, but direct gate readback at the acquisition instant and
host/USB queue delay are unavailable. Absolute RF acquisition sample rate is
still **INCONCLUSIVE**. See the [preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json),
[run and captures](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json)
and [postflight status](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

## Independent ESP8266 receiver-unit cadence replication — 2026-11-30

The third ESP8266, Board C / COM12, independently reproduced the focused
rawburst 0.1.3 finite CAP20 counter slope against the same Board B / COM24 TX
0.1.18 source. All 25 captures and all 25 TX stop checks passed. The analyzer
verified 51 run artifacts and reports slope 2.00390625 CCOUNT cycles/requested
word, R² 0.9999631, and zero variation in per-block slopes. A radio-off
101-query calibration measured Board C CCOUNT at 80.001892 MHz, about 6 ppm
above Board A. These results strengthen board-to-board reproducibility of the
finite control/capture path; they still do not measure RF sample cadence.

- [Preregistered Board C method](../evidence/physical/rx/rawburst-cadence-board-c-independent-preregistration-20261130.json)
- [Raw captures and hash manifest](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z)
- [Analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
- [Board C CCOUNT calibration](../evidence/physical/rx/board-c-rawburst-ccount-calibration-20261130T0144Z.json)
- [Board C restoration/postflight](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json)

## Matched rawburst 80/160 MHz clock scaling — 2026-11-30

Board A and Board C each repeated the same randomized finite CAP20 scan at
160 MHz against Board B's bounded 30 ms source. Both 25-capture runs passed
all integrity/radio-off checks and all 25 source stop checks. Their slope was
4.0078125 CCOUNT cycles/requested word, twice the same-board 80 MHz slope of
2.00390625. Separate radio-off CCOUNT calibrations put both 160/80 normalized
wall-time ratios at approximately 1.0000; the preregistered wall-clock cadence
gate passed on both units. This measures finite first-observed-DONE timing,
not the undocumented RF ADC/sample clock. Absolute RF sample rate remains
**INCONCLUSIVE**.

- [Board A preregistration](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-preregistration-20261130.json)
- [Board A captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z)
- [Board A normalized comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
- [Board C preregistration](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-preregistration-20261130.json)
- [Board C captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z)
- [Board C normalized comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json)
- [160 MHz firmware image and build receipt](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin)
- [Board A restored / Board C retained status](../evidence/physical/rx/board-a-post-restore-rawburst013-20261130T0227Z.json), [Board C status](../evidence/physical/rx/board-c-rawburst160-postflight-20261130T0221Z.json)

## Auxiliary ESP32-S3 receive and transport exploration — 2026-11-30

COM16 and COM27 independently ran the bounded receive-only ESP-SDR adaptation.
Both were returned to the known WiDAC app and verified radio-uninitialized.
Finite CAP20 and sparse-spectrum acquisition worked; gap-free host IQS was
measured at 8-bit complex / 125 ksample/s on both boards (~244 kB/s payload).
At 250 ksample/s the stream had sample-index gaps, and 2–8 Mbaud virtual-COM
settings did not raise the framed throughput ceiling. No calibrated stimulus
was available; absolute RF response remains NOT-RUN.

- [Specimen research journal](../research/esp32s3-sdr-rabbit-holes-20261130.md)
- [Safe receive specimen, pinned source patch and reproduction instructions](../specimens/s3-rabbit-hole/README.md)
- [COM16 capture and stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json)
- [COM16 gap-free 8-bit / 125 ksample/s receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/rate-sweep/com16-iqs-baud2000000-experiment.json)
- [COM27 independent stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27/com27-iqs-baud2000000-experiment.json)
- [COM16 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16-post-restoration-status.json) · [COM27 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-post-restoration-status.json)

## Cross-family S3 CAP20 admission attempt — 2026-11-30

The preregistered COM16 receiver / COM24 ESP8266-source experiment was
**ABORTED BEFORE TX**. Its single source-off CAP20 passed framing and CRC for
4,096 complex pairs (10,240 bytes; device-reported capture time 264 µs), but
host command-to-`RXACTIVE` latency was 59.9897 ms against the 20 ms admission
limit. This exceeded the fixed source's 30 ms window, so there were zero
source-on transmissions and zero paired trials. This is not an RF comparison;
source correlation, sensitivity, and relative RF response remain **NOT-RUN**.

Recovery passed: COM24 reports radio off and `TG 0 0 0 0`; COM16 was restored
app-only to the owner-held WiDAC image and reports radio uninitialized/off.
One earlier host setup attempt exited before sending a receiver command and is
not counted as a physical trial. The [final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off trial receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
[raw CAP20 payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin),
and [operator summary](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/result.md)
preserve the gate failure and safe-off checks. Next work is a no-RF latency
investigation of receiver initialization/admission; retain the 20 ms gate and
do not interpret a source-on result until a new preregistered plan can satisfy it.

## Cross-family S3 IQS source-off duration validation — 2026-11-30

The new continuous-IQS candidate passed its required 2.5 s source-off physical
check on COM16. The S3 returned 611 valid IQS1 frames containing 312,561
complex pairs over 2,500,496 device-reported microseconds; CRC, sequence,
sample-index, gap/drop flags, device drops, and abandoned work were all zero.
The host received 625,122 payload bytes at about 245.0 kB/s and 642,230 framed
bytes at about 251.7 kB/s. Radio-off teardown passed. COM24 was positively
identified as the existing ESP8266EX TX 0.1.18 unit and read back radio/gate
off before and after the receiver run; no TX occurred.

COM16 was temporarily flashed with the reviewed safe-RX application only at
`0x10000`, then restored app-only to the owner WiDAC image. Both esptool
`--verify` operations passed; final read-only METAL status reports the recorded
WiDAC source/SDK and an uninitialized, radio-off state. This closes only the
source-off duration/continuity prerequisite. It does not establish a source
response, calibrated RF level, receiver sensitivity, frequency accuracy,
bandwidth, or compliance. The five-pair source-on pilot remains **NOT-RUN**.
At the time of this source-off validation, the pilot had not run. The later
V3 source-on attempt and its INCONCLUSIVE timing analysis are recorded in the
dedicated section below; this historical paragraph is not the current state.
The exact pilot runner has now passed a second receiver-only physical smoke
(611 frames, 312,560 pairs, zero loss) after its first invocation safely
rejected a boot-console prefix before RX; the bounded startup drain fixes that
framing case. See the
[runner-smoke receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke-2/receiver-only-smoke-receipt.json)
and preserved
[preflight failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke/run-receipt.json).

- [Source-off receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/source-off-iqs-2500ms-receipt.json)
- [Raw IQS stream](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-8b_125ksps_baud2000000.iqs)
- [Parsed run result](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-baud2000000-experiment.json)
- [Pilot design and remaining gates](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/design.md)

## Cross-family S3 IQS bounded source pilot — 2026-11-30

After the 4.5 s source-off gate and full mock rehearsal passed, COM16 completed
one preregistered five-pair capture alongside five bounded 30 ms source events
from COM24's fixed low-power channel-1 profile. Every start, automatic stop,
operator stop, gate-off readback, and final radio-off check passed. The
concurrent 4.5 s IQS stream contained 1,099 frames and 562,591 complex pairs,
with zero CRC/sequence/index/flag/drop errors. COM16 was restored app-only to
the owner WiDAC image; COM24 ended radio/gate off.

The experiment's formal source-attribution result is **INCONCLUSIVE**. The
registered per-frame host-time mapping assigned intervals that overlap: 818 of
1,098 COM16 host completion gaps were shorter than a nominal next-frame sample
span, and six of ten selected condition windows contained 32.768 ms of nominal
samples inside 30 ms. A constant lag cannot fix that. The +19.34 dB host-time
arithmetic is retained as diagnostic only. Two post-hoc contiguous
sample-index origin mappings give different, non-confirmatory sensitivities;
neither changes the disposition or authorizes a V3 retry.

- [V3 result, both timing sensitivities, and next-design rationale](../research/cross-family-iqs-source-on-20261130.md)
- [Authoritative V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json)
- [Corrected canonical V3 analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3.json)
- [V3 preregistration and final disposition](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v3.json)
- [V4 sample-index preregistration draft](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json) · [origin rationale](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-rationale.md)
- [COM27 independent receive-only timing replication](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md)

## ESP8266 archived IQ_EST cadence follow-up — 2026-11-30

An offline parser applied CCOUNT-unwrapped interval analysis to a preserved
Board A receive capture. It validated 4,096 records over 64 frames with no CRC
or sequence errors. Median cadence was 8,541 CCOUNT cycles (9,366.585
estimator results/s at the firmware-reported 80 MHz CPU clock); 4,063 of 4,095
intervals equaled that median, while two exceeded the ±10% screen. One occurs
after record 255, coinciding with the 256-record watchdog service point. That
is a plausible timing cause, not a proven mechanism or an RF-sample-loss
finding. The physical receiver result remains a finite estimator cadence, not
a calibrated ADC rate.

- [Analysis note](../research/esp8266-rx-cadence-analysis-20261130.md)
- [Hash-linked offline receipt](../evidence/offline/esp8266-rx-cadence-board-a-archive-20261128.json)
- [Analyzer and parser](../tools/analyze_rx_cadence.py) · [library implementation](../python/sdr8266/rxcadence.py)

## Hybrid RP2040/ESP8285 and COM12 specimen — 2026-11-30

Read-only discovery positively matched the counterfeit Pico W RP2040 to the
private FNR-002 Board A identity. The owner then performed the runbook's
dual-button USB reconnect. A guarded RAM-only UART bridge identified the live
ESP8285N08 ROM as the matching private specimen and read its 1 MiB flash ID;
it issued no flash-read/write or RF command. The RP2040 was subsequently
returned to BOOTSEL and the bridge unloaded; no RP flash write occurred. The
ESP8285 ROM was positively confirmed immediately before the RP-only return to
BOOTSEL, but its state after that endpoint disappeared is unverified. See the
[specimen journal](../research/hybrid-rp2040-esp8285n08-20261130.md), the
[sanitized receipt](../evidence/physical/auxiliary/hybrid-rp2040-esp8285n08-com12-readonly-20261130.json).

## S3 IQS host-timing source audit — 2026-11-30

Pinned ESP-SDR source inspection explains why `host_complete_ns` cannot serve
as the frame sample clock, distinguishes whole-frame software queueing from
peripheral FIFO acceptance, and scopes the next receive-only instrumentation
needed to localize delivery stalls. This is source-derived analysis, not a new
physical measurement; it does not change the cross-family V3 INCONCLUSIVE
disposition. See the [audit and source references](../research/s3-iqs-host-timing-path-20261130.md)
and the separate [bounded receive-only telemetry design](../research/s3-iqs-transport-telemetry-design-20261130.md).

## S3 IQS telemetry build and frozen V4 mock rehearsal — 2026-11-30

The opt-in `S3_IQS_TELEMETRY` diagnostic image was built against the pinned
ESP-SDR/ESP-DSP sources and local ESP-IDF 5.5.5 compatibility toolchain. The
image is 664,000 bytes, SHA-256
`257EABD409540C3EEF2340121D897899517C1410A1E15BCF12157ED887434416`; 13
parser/receipt tests pass. The telemetry-enabled image was then run on COM27
but failed before IQS acquisition: `ERR rx_init stage=2 code=257`, mapped to
`esp_wifi_init` / `ESP_ERR_NO_MEM` (`0x101`) by the pinned local ESP-IDF
headers. No IQS frame or telemetry block was sent. A fresh SAFEINFO probe
reported radio off, and a separate telemetry-disabled run on COM27 then
captured 4.5 s of 8-bit complex IQS at nominal 125 ksample/s: 1,099 frames,
562,593 complex pairs, zero CRC/sequence/sample-index gaps or drop flags,
zero device drops, and 248.8 kB/s host payload goodput. Its [experiment
receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json)
and [raw IQS](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-8b_125ksps_baud2000000.iqs)
are retained. The [telemetry failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json)
records the error; added telemetry memory pressure is implicated but the
exact allocator failure was not instrumented. The probes-disabled candidate is
662,000 bytes (SHA-256
`F0F7605CD1BD533C31F2A6E684C526DDDA891C60C31BF1EF26E6CD7CECE926C2`) and is
not byte-identical to the frozen safe-RX image at 661,968 bytes (first
differing offset 113). The 32-byte length difference does not mean only 32
bytes differ. The original safe-RX artifact and build receipt pinned by V4
remain unchanged. See the [diagnostic build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-build-receipt.json),
[image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-0.1.0.bin),
[disabled-candidate receipt](../specimens/s3-rabbit-hole/artifacts/safe-rx-disabled-candidate-build-receipt.json),
and [parser/receipt tests](../tests/test_s3_iqs_telemetry.py).

The V4 plan is frozen, not executed, and remains source-on gated. Its
preregistration SHA-256 is
`DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`; its
schema-v3 offline mock rehearsal passed with SHA-256
`DFEA54B0D8D599A079C5E925BB2953E376624CD217CA780864D8395B39C0117E`.
Forty focused tests pass. The active-disconnect deadline, reconnect and
verified-off path is source-backed but simulated in the mock. A physical V4
attempt was **BLOCKED before opening either port** because COM16 was absent.
No randomization or run lock was created, and the runner wrote zero source
START commands. A later read-only COM24 TX status probe verified its radio off.
See the [execution gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json),
[COM24 status recheck](../evidence/physical/auxiliary/esp8266-com12-matched-rawburst-015-source-off-20261130/preflight-recheck-com24.json),
[frozen plan](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json)
and [mock rehearsal](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).
The plan remains source-on gated until COM16 is present; these results do not
change V3's **INCONCLUSIVE** disposition or authorize a V3 retry.

## COM27 reduced-buffer telemetry retry — 2026-11-30 10:50 UTC

The app-only 1,200-record telemetry image (SHA-256
`3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`)
passed COM27 Wi-Fi initialization: the bounded command received
`RXACTIVE bounded`. It then returned an IQSEND terminal before any IQS frame;
the raw `.iqs` artifact is zero bytes. The host error contained a six-byte
`IQTELE` prefix and following `RR` line. Together these match the firmware's
`IQTELERR` fallback, but the terminal bytes were not retained as a raw
transcript and the parsed IQSEND status/detail was not saved. The physical
attempt therefore **FAILS** to produce I/Q or telemetry, while the precise
post-initialization failure remains unknown. Low internal memory during IQS
buffer/FIR setup is a source-informed hypothesis, not a measured cause.

The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json)
links the candidate image, empty capture, 1,620-byte host read trace and a
post-failure SAFEINFO result showing radio off, Wi-Fi uninitialized and RX not
ready. COM27 was restored with a verified app-only write to the known WiDAC
image; its subsequent [metal status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-post-restore-metal-status-20261130T1051Z.json)
confirms the expected image and radio-off state. The command was receive-only;
no transmission occurred.

The host runner now records a device failure report and verifies the idle
reply before exiting on this protocol error. The IQTEL2 candidate removes the
per-record sequence field, reconstructing sequence from accepted enqueue
counts and reducing the 1,200-record block from 19,336 to 14,536 bytes. It
built against ESP-IDF 5.5.5 as a 663,968-byte image, SHA-256
`4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`; see
the [build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json)
and [app image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-v2-0.1.0.bin).
On COM27 this v2 image passed radio initialization, then failed before capture
at `ring_capture_run` FIR setup: device status 1 / detail 4, zero units/pairs,
zero elapsed time, and no I/Q or telemetry block. This maps to the explicit
`fir_setup(d)` failure branch in the pinned source. The host preserved the
device report, exact `IQTELERR\n` bytes, `RXIDLE` teardown and SAFEINFO radio-off
check in the [host failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqs-telemetry-host-failure.json).
The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json)
links its build, flash, capture, trace and recovery evidence. COM27 was restored
app-only to the known WiDAC image and its radio-off state was reverified
([restore status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-v2-post-restore-metal-status-20261130T1118Z.json)).
The earlier 1,536-record `ESP_ERR_NO_MEM` result, v1 early IQS failure, v2 FIR
setup failure, and telemetry-disabled 4.5-second capture remain separate
observations.

## COM12 ESP8266 source-off CAP20 transport check — 2026-11-30

COM12 / Board C passed identity and radio-off preflight as ESP8266EX rawburst
0.1.4, 4 MiB, 160 MHz, map-safe. Three channel-1, 2,048-word source-off
captures at 115,200 baud passed payload CRC, exact changed-word count,
outside/guard checks, and firmware plus post-capture radio-off status. Median
request-to-payload effective goodput was 71.949 kbit/s, including receiver
capture, framing, UART delivery, and host scheduling; it is not pure UART
goodput. No source/RF stimulus was commanded and captured sample content was
not analyzed. See the [run summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json),
[preflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/preflight.json),
[postflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/postflight.json),
[three payloads and capture receipts](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/),
and [specimen note](../research/auxiliary-esp8266-com12-20261130.md).

## COM12 rawburst 0.1.5 / 460800-baud controlled-source transport — 2026-11-30

COM12 / Board C ran rawburst 0.1.5 at 460800 baud, 8N1, for three sequential
2,048-word CAP20 captures. COM24 supplied the controlled 30 ms channel-1 /
2412 MHz TX pulse for each capture. All payload CRC/count/guard/radio-off gates
passed, and all three per-capture TX-stop receipts report the COM24 transmitter
radio off with gate, PBUS, manual mode, Wi-Fi and TX-clock shutdown checks
passing. The COM24 preflight and postflight status receipts also pass. The
requested analog TX setting is firmware state, not a measured RF power.

The [analysis receipt](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json)
revalidates all three 5,120-byte payload SHA-256 values and reports 232.8077–
233.7085 ms request-to-payload completion (median 233.6515 ms) and 175.2611–
175.9392 kbit/s effective payload rate (median 175.3038 kbit/s). These timing
values include target capture, framing, UART transfer and host scheduling;
they are not pure UART goodput. Compared with the earlier 0.1.4/115200
source-off group's 71.9491 kbit/s median, the 2.4365× ratio is descriptive
only because firmware and source conditions differ. The raw payloads were
hash-checked only; no IQ decoding, signal-content interpretation or RF-response
inference was performed. The [firmware build receipt](../evidence/build/rx-rawburst-460800-0.1.5.json)
records a 284,288-byte image, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; its
[linked SRAM map qualification](../evidence/build/rawburst-memory-map-460800baud-20261130.json)
passes. See the [full COM12 specimen note](../research/auxiliary-esp8266-com12-20261130.md)
and [capture/source evidence folder](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

## COM12 matched rawburst 0.1.5 source-off baud comparison — 2026-11-30

The positively reidentified COM12 / Board C (ESP8266EX, CH340, 4 MiB flash,
26 MHz crystal) completed six 2,048-word CAP20 captures on channel 1 in the
preregistered 115200→460800 / 460800→115200 / 115200→460800 order. Both
profiles used rawburst 0.1.5, 160 MHz CPU, 8N1 and no host-controlled source;
all payload CRC/count/guard checks and post-capture radio-off checks passed.

At 115200 baud, request-to-payload completion was 569.3094–569.6020 ms
(median 569.4525 ms) and effective payload delivery was 71.9099–71.9468 kbit/s
(median 71.9287 kbit/s). At 460800 baud, completion was 232.8751–232.9961 ms
(median 232.9957 ms) and effective payload delivery was 175.7969–175.8883
kbit/s (median 175.7972 kbit/s). The matched median ratio is 2.4440×. Timing
includes target capture, framing, UART delivery and host scheduling, not only
UART transfer. The 40 MHz sample-rate field is supplied metadata, not a
measurement. CAP20 payloads were hash/CRC checked but not unpacked or
interpreted; ambient RF was not characterized.

The two exact firmware image hashes, upload verification and final COM12 state
are recorded in the [installation receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/installation-receipt.json).
The six capture receipt hashes are bound by the [run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json)
and revalidated by the [analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json).
COM12 finished on the 460800-baud rawburst 0.1.5 profile with radio off.

## COM12 rawburst sample-content phase-slope screen — 2026-11-30

Board C / COM12 was identified as ESP8266EX / 4 MiB, rawburst 0.1.5,
160 MHz, 460800 baud 8N1, radio off. Board B / COM24 was TX 0.1.18,
centered, radio off. Board A / COM21 was not opened. The frozen
[preregistration](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-com12-phase-slope-20261130T1039Z.json)
specified receiver PLL request +12 and the same seven TX offsets, two repeats
per setting, and analysis thresholds as the earlier COM21 screen. The
historical comparator is identified more precisely in the separate
[preregistration erratum](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-erratum-20261130T1048Z.json):
it used RX 0.1.1 / 80 MHz and TX 0.1.16, while this run used RX 0.1.5 /
160 MHz / 460800 baud and TX 0.1.18. The plans and source profiles are not
fully matched.

All fourteen 2,048-sample CAP20 captures passed count, CRC, SHA-256, guard,
overrun/unwritten and receiver radio-off checks. Every 30 ms source pulse
passed the live gate query, stop, TX center-restore and shutdown checks. The
predeclared phase-slope gate **PASSes**: minimum lag-one coherence 0.99636,
strictly increasing group medians and R² 0.95485 against a 0.95 threshold.
This is one independent Board C pairing result, not calibrated RF frequency
or a cross-session repeatability claim.

The [capture run](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-run.json),
[hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json),
[COM12 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com12.json)
and [COM24 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com24.json)
are retained with all raw records. The first analysis invocation rejected
version 0.1.5 before reading sample data; the
[pre-analysis amendment](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/analysis-compatibility-amendment-20261130T104216Z.json)
records the identity-allowlist-only change. The decoder, numeric estimator
and gates were unchanged. Requested PLL values and 40 MS/s remain uncalibrated;
the result says nothing about absolute RF frequency, power, sensitivity,
bandwidth or compliance. See the [COM12 research journal](../research/auxiliary-esp8266-com12-20261130.md)
and [RX physical report](RX-PHYSICAL-TEST.md).

## Continuation close and PSRAM gate — 2026-11-30

The repository's offline `unittest` suite completed **470/470 PASS** on
Windows/Python 3.13.16. The targeted compile check and `git diff --check` also
passed. `pytest` is not installed in the active environment; it was not added.
The v2 app image SHA-256 matches its build receipt. The machine-readable check
is [host-suite-handover-20261130.json](../evidence/offline/host-suite-handover-20261130.json).

The specimen inventory is three ESP8266 boards, two ESP32-S3 boards and one
RP2040/Pico clone with an ESP8285N08. The COM27 IQTEL2 receiver experiment ended
at FIR setup with status 1/detail 4 before acquisition; the exact response and
successful radio-off restoration are recorded above. A dynamic PSRAM-only
telemetry allocation remains unbuilt. The prior octal-mode PSRAM candidate
failed the fixed linker guard, and the supplied S3's PSRAM bus mode and usable
capacity have not been established. Do not treat this candidate as qualified;
the staged next steps and stop point are in the
[campaign handover](../research/continuation-handover-20261130.md).

## S3 hybrid-queue pump-timing crossover — 2026-11-30

An eight-capture crossover on enrolled S3-B / COM27 compared r6 IQTEL2
without added timing samples against r8 IQTEL3 timing, using the same 32 KiB
hybrid queue, 4.5 s receive-only configuration and native USB Serial/JTAG
transport. All captures passed with zero frame drops, CRC errors, sequence
gaps and sample-index gaps. Median framed goodput was 252,236 B/s for r6 and
251,995 B/s for r8; median queue high-water was 16,874 and 18,046 bytes. Added
timing sampling reduced median nonempty pump calls by 13.96% while goodput
changed by -0.095%. The measured first-failed-attempt-to-next-accepted-write
interval includes time between pump calls and is not a continuous peripheral
FIFO-full duration. This is finite, single-board evidence, not a general
overhead or reliability qualification.

The exact r8 image is [esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin](../specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin),
SHA-256 `2CDB4F93A133F8EB1922F704F8ADDE3957959526AB5DC3CAFDE19ADAEC1EED42`;
its [build receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r8.json)
and [source patch](../specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r8.patch)
bind the source and toolchain identities. The [analysis](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json)
rehashes capture and telemetry artifacts, verifies compressed and decompressed
host-read traces, and validates app-only flash and final restore receipts.
S3-B was restored to the IQTEL2 baseline
(`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`) with
radio-off verification; S3-A remained on baseline. The first r7 candidate was
rejected before RX because its spool `CAPS` reply omitted the timing feature;
see the [preflight abort receipt](../evidence/physical/auxiliary/s3-txq-timing-20261130/r7-preflight-abort.json).
No transmission occurred.

## S3 spool-shaped PSRAM copy crossover — 2026-11-30

On S3-B / COM27, a radio-disabled ESP-IDF 5.5.5 / pinned commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f` benchmark copied the 1,156,004-byte
spool shape from internal RAM to quad PSRAM. Firmware 0.2.0 completed 12
balanced CPU-frame versus eight-frame staged AHB-GDMA trials each. Every trial
passed full content comparison, CRC32 `76505282`, guard and radio-state checks.
Median serialized copy time/rate was 148,159 us / 7.802 MB/s for CPU frame
copies and 91,013 us / 12.702 MB/s for the staged 8,416-byte DMA path (1.63x).
This is a single-board memory-copy result, not live receiver timing or proof
that DMA should be integrated into capture.

The separate per-frame no-burst AHB-GDMA mode passed one full copy at 6.670
MB/s, then timed out on the second full-spool copy. It ran with only that DMA
handle installed, so the failure does not require a second handle or mode
transition. An earlier diagnostic image accepted a request but observed no
application completion callback or semaphore signal within five seconds; the
application callback counter was unchanged, semaphore-give failures were zero,
and raw GDMA EOF/descriptor status was not available. The zero-based operation
index was 657 (the 658th transfer), and callback/semaphore counters are in the
[attempt 04 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt04/copy-benchmark.json).
The firmware reset before releasing potentially DMA-owned memory. All four
candidate attempts have passing app-only restoration receipts, and S3-B ended
on the qualified IQTEL2 baseline with radio off.

The exact 0.2.0 image is [here](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.2.0.bin),
191,312 bytes, SHA-256
`12706C60A3051C20F896EE075D221F2E1EB3D7A437A34CE8C03E9A0A9DB5C421`;
the [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.2.0.json)
binds the source and configuration. Full run data and images are in the
[CPU/batch evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-cpu-batch/)
and [per-frame repeat directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat/).
The earlier three-path attempts, zero-trial parser failures and all restore
receipts remain in the [experiment evidence collection](../evidence/physical/auxiliary/).
The v0.3 isolated repeat passed the first copy at 6.636 MB/s and again timed out
on trial 1 at zero-based operation index 657 (658th transfer), destination
offset 691,164, length 1,052 bytes. Application callback count was 1,756, exactly
the 1,099 callbacks from trial 0 plus 657 from trial 1; semaphore-give failures
were zero. This reproduces attempt 04's same second-spool offset in the isolated
mode. The result identifies a missing application callback, but raw GDMA
EOF/descriptor status remains unknown. Exact v0.3 image, build receipt and
[physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat-v0.3/) are retained.
At the v0.3 checkpoint, the repository host suite completed 537/537 tests and
the focused copybench suite passed 11/11 tests; the v0.3 firmware built with
the pinned ESP-IDF 5.5.5 toolchain.

The v0.4 factor-5 and v0.5 factor-7 destination permutations both passed the
first sequential spool and timed out on the second spool using the same handle.
The former destination slot 657 was reached and passed under factor 5; the
timeouts then occurred at operations 649 and 643, on different destination
slots. Internal free/largest heap samples stayed flat at 295,784 / 245,760 B
after the initial 184-byte change. This weakens fixed-address and monotonic
heap-loss explanations. See the [v0.4 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.4/copy-benchmark.json)
and [v0.5 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.5/copy-benchmark.json).

The v0.6 handle-reinstall experiment then passed both full sequential copies,
at 6.625310 and 6.627703 MB/s, with CRC32 `76505282`, guards and radio-off
checks passing. Uninstalling/reinstalling the no-burst handle between spools
took 424 us; S3-B was restored app-only to IQTEL2 with radio-off verification.
The 193,360-byte image SHA-256 is
`98B658C1B063AD9FE0CC3D0F704465CC388F31780BDBF5CDAFEDE2D407CB8AA6`; the
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.6.0.json)
and [physical evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
retain the executable image, trials and restore receipt. A pass following
reinstallation is consistent with handle-lifetime or transaction-state
involvement, but does not establish cause because the run lacks an
unchanged-handle control and the public wrapper hides raw GDMA status.
Pinned-IDF source review found per-operation descriptor/stash replacement and
an RX EOF wrapper that discards flags and registers no descriptor-error/TX
callbacks. A backlog-2 two-spool test is the next discriminator; a direct
GDMA or instrumented-IDF probe is needed to observe raw event status.

The v0.7 four-spool backlog-2 diagnostic did not complete all four spools. Its
first sequential spool passed all content/CRC/guard checks at 6.648592 MB/s
with 1,099 callbacks. The second spool timed out at local operation 657,
source offset 17,884 and destination offset 691,164, after 1,756 cumulative
callbacks; semaphore-give failures were zero. The pinned driver rotates two
transaction objects for serialized `backlog=2` operation, so each had completed
878 transfers when this timeout occurred. This weakens a strict
per-transaction threshold near 1,750 and favors shared-handle/channel or global
age/phase effects, but does not identify raw GDMA status or prove the mechanism.
Internal free memory was 295,904 B after install, settled at 295,536 B after
the first 128 operations, then stayed flat; largest free block remained
245,760 B. The [193,648-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.7.0.bin)
has SHA-256 `DAA7E999FE42A47FF308B77F2090DA97CFCA63FBED22CE8FFE575F6FAB30A69A`;
the [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.7.0.json)
and [physical run directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/)
retain candidate flash identity, the raw timeout and the passing IQTEL2 restore.
S3-B ended radio-off on the qualified IQTEL2 baseline.

After the v0.7 host callback accounting changes, the repository host suite
passed 544/544 tests and the focused copybench suite passed 18/18 tests on the
checked-in Windows `.venv`; Python compilation, firmware build and
`git diff --check` also passed.

The next discriminator requires visibility below `esp_async_memcpy`: count RX
normal/abnormal EOF, RX descriptor error, TX EOF/descriptor error, `gdma_start`
results and driver state transitions in a reproducible pinned-IDF copy or
direct-GDMA diagnostic. The public wrapper does not expose those events.

## S3 same-group GDMA channel-recreation control — 2026-12-01

The v3.3 radio-off run on S3-B / COM27 passed 4,396 spool-shaped PSRAM copies
in four trials, recreating the RX/TX copy-channel pair at each 1,099-copy idle
barrier while retaining the async-memcpy context and transaction pool. A
separate unconnected RX-only keeper channel on pair 1 held the GDMA group
initialized through all three recreations. The group reference count stayed
at 2, init count at 1, and deinit count at 0. Guards and contents passed, with zero
reported data, descriptor, start, or EXTMEM-reject errors. Throughput was
6.125368–6.133981 MB/s (median 6.133461 MB/s).

Together with v3.2, this shows that the tested workload does not require
async-memcpy context/pool reinstall or GDMA group teardown/reset. The v3.2/v3.3
channel-pair recreation path also calls `gdma_connect()`, which resets each
channel FSM/FIFO on ESP32-S3. Their contrast with v2.9 therefore does not
isolate an effect beyond reset; interrupt and channel-object replacement remain
bundled. v3.4 separately establishes that reset at each 1,099-copy barrier is
sufficient on the same channel objects. The next discriminator is the reset
interval near the earlier 1,755-submission stall. These short runs do not
qualify sustained SDR streaming or establish a throughput improvement. COM27
was restored app-only to IQTEL2 and verified radio-off; no RF commands were
sent.

Exact evidence includes the [physical benchmark receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/copy-benchmark.json),
[restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/restore-S3-B-baseline.json),
[209,536-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.bin)
(SHA-256 `B49EBB0079869C7CCF6240AB9374635CD45083C70040947FE383A986A3D7E7B1`),
and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.json).
The [specimen record](../specimens/s3-psram-probe/README.md#v33-same-group-keeper-control)
and [follow-up research note](../research/S3-SPOOL-FOLLOWUP.md#v33-same-group-keeper-control)
include v3.1/v3.2 context and both pre-copy validation failures. All three
v3.3 attempts retained passing radio-off restores; only attempt 3 ran the full
copy discriminator.

## S3 same-channel GDMA reset-each-epoch control — 2026-12-01

The v3.4 radio-off run on S3-B / COM27 passed 4,396 spool-shaped PSRAM copies
in four 1,099-copy trials. It reset the same RX/TX channels after trials 0, 1,
and 2 while retaining channel allocation, callbacks, async-memcpy context/pool,
and the transfer mapping. Contents and guards passed with zero data,
descriptor, start, or EXTMEM-reject errors. CRC32 was `76505282` then
`A712CD20` for trials 1–3. Throughput was 6.123486–6.126569 MB/s (median
6.126147 MB/s). Reset calls returned zero and the FSM remained idle at all
three barriers; cumulative RX/TX start, EOF, and callback counts matched
1,099/2,198/3,297.

This establishes that a reset at every 1,099-copy barrier is sufficient for
this specific radio-off memory-copy workload. It does not show reset is
necessary, determine the minimum cadence, or qualify SDR capture/streaming.
TX pending raw status was `0x9` before and after each reset while masked status
was zero; RX pending status remained zero. In pinned ESP-IDF 5.5.5's S3
`gdma_ll.h`, bits 0 and 3 are `TX_DONE` and `TX_TOTAL_EOF`; this normal
completion latch is consistent with the zero TX error count and successful
subsequent epochs. No status clearing was attempted.

The first run stopped after trial 0 because the host treated the `channel_reset`
intertrial record as a completion marker. This was a host parser false-stop,
not a target/DMA failure. The runner now requires a separate validated `done`
record. Both the [initial stopped receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/restore-S3-B-baseline.json)
and the corrected [full physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/restore-S3-B-baseline.json)
are retained. The [208,464-byte firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin)
has SHA-256 `25BE65A0B3BFF9D6D5F1F31DA4B7B7D05C7A482E7CDF04871398018C07E015A7`;
see its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json).
The pinned base is ESP-IDF 5.5.5 commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f`; the diagnostic patch hash is
`E437930853F546332B5FBBF12CA4F58CBBF1488C87FC136E98C03C26731B4C75`.
COM27 was restored app-only to IQTEL2 with radio-off SAFEINFO before and after;
no RF commands were sent.

Pinned ESP-IDF 5.5.5 source review corrected the route hypothesis:
`gdma_connect()` resets the S3 channel FSM/FIFO before restoring the route.
Therefore v3.2/v3.3 channel recreation included a reset on each new pair, and
ordinary disconnect/reconnect cannot isolate route changes from reset. A true
reset-free route control would require custom GDMA-internal LL programming.
The v3.5 same-channel interval bracket is now complete; see the [v3.5 evidence
record](#s3-same-channel-gdma-reset-interval-bracket--2026-12-01),
[specimen record](../specimens/s3-psram-probe/README.md#v35-same-channel-reset-interval-bracket--scoped-boundary-reproduced),
and [S3 follow-up note](../research/S3-SPOOL-FOLLOWUP.md#reset-interval-bracket-v35-result).

## S3 same-channel GDMA reset-interval bracket — 2026-12-01

The radio-off v3.5 experiment on S3-B / COM27 bracketed the v2.9 post-reset
stall while preserving the v3.4 mapping, backlog-4 setup, channel objects,
callbacks, async-memcpy context/pool, and same-object resets at idle barriers.
The board was identified as ESP32-S3 with 4 MiB flash and 2 MiB quad PSRAM at
40 MHz. The firmware did not initialize the radio; SAFEINFO was radio-off
before and after; no RF commands were sent.

The **1,754-operation arm passed**: one 1,099-operation baseline followed by
three 1,754-operation epochs, each moving 1,845,064 bytes. CRC32 was `76505282`
for every trial, guards/content passed, and data, descriptor, start, and
EXTMEM-reject error counts were zero. Cumulative callbacks at the reset
barriers were 1,099, 2,853, and 4,607; final callbacks were 6,361. Mean
reported internal-copy throughput was 6.143 MB/s across four trials.

The **1,755-operation arm remains INCONCLUSIVE** for copy integrity and is
classified as the preregistered `expected_boundary_timeout`. After the
1,099-operation baseline passed and reset, trial 1 timed out at zero-based
`operation_index=1754` (submission 1,755 since reset), on a 1,052-byte copy at
destination phase 28, after 2,853 callbacks. The preserved snapshot showed
2,854 RX/TX start attempts and 2,853 normal RX/TX EOFs, with zero abnormal EOF,
descriptor, or start errors. RX/TX raw pending status was `0x21`/`0x09`, masked
status was zero, FSM state was 3, RX was unparked and TX parked, and
EXTMEM_REJECT raw/status/address were zero. Register decoding identifies RX
raw `0x21` as `IN_DONE` plus `INFIFO_FULL_WM`, and TX raw `0x09` as `OUT_DONE`
plus `OUT_TOTAL_EOF`; no latched FIFO overflow/underflow, descriptor error or
empty, RX success/error EOF, or TX EOF bits were present. `INT_ST` masked zero
means those raw causes were not asserting through the enabled/masked path.
RX's descriptor FSM was working/unparked; TX's was idle/parked. RX FIFO level
counts were L1/L2/L3 = 20/16/16 bytes, with L2/L3 reporting full; TX levels
were 16/16/16 bytes and all reported full. The register snapshot is not a
coherent freeze; zero EXTMEM_REJECT readout cannot rule out transient/cleared
status or other memory/cache faults.

The [v2.9 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/copy-benchmark.json)
independently shows the same reset-age boundary: after a 1,099-copy epoch it
timed out at operation index 655 of the next epoch, also
after 1,754 completed submissions since the previous reset. Its recorded
raw/FIFO/FSM/parked/EXTMEM signature matches v3.5. Thus the tested
configuration supports a scoped boundary of 1,754 completed submissions per
same-channel reset, with the next submission stalling; the mechanism is not
yet established and this is not a universal DMA limit.

Both arms restored S3-B app-only to IQTEL2. Both restore receipts are PASS,
record the same baseline SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, and
verify radio off. The 241,120-byte [v3.5 firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.bin)
has SHA-256 `EE3FE432D6D36EFA03141768EACDF627E00CFD5EA598A24266F586D1750365A1`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.json)
records ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, patch
SHA-256 `8E72822C70B5F1FA10D36DFA38DB0D7E138C944188B825CFEA56FD4623F389BA`,
`idf_submodule_check_skipped: true`, and radio initialization absent.

The [1,754 physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1754/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1754/restore-S3-B-baseline.json),
and the [1,755 physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1755/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1755/restore-S3-B-baseline.json)
preserve the outcomes. A preceding wrapper attempt failed admission because
the app-flash CLI lacked the new v3.5 profile mapping. It stopped before
candidate flash, ran no copy trial, and restored the IQTEL2 baseline with
PASS/radio-off verification; see its [restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-1754-backlog4-control/restore-S3-B-baseline.json).
The capability mapping and focused flash CLI tests were then corrected before
the completed physical runs.

The planned selective-reset discriminator was completed on S3-B; the RX-only
and TX-only outcomes are recorded in the following [v3.6 evidence
section](#s3-selective-gdma-channel-reset-arms--2026-12-02). Keep radio
initialization off and do not infer SDR reception, USB streaming, or general
PSRAM-DMA limits from this memory-copy work.

## S3 selective GDMA channel-reset arms — 2026-12-02

The radio-off v3.6 selective-reset pair ran on S3-B / COM27 using the same
source/destination geometry and a fresh 1,099-copy control in each arm. The
board reported 240 MHz CPU, 40 MHz PSRAM, 2 MiB PSRAM, and
`radio_initialized=false`. Both baseline trials transferred 1,156,004 bytes,
passed content and guards with CRC32 `76505282`, and reported 1,099 callbacks
at about 6.095 MB/s. The 213,152-byte candidate image SHA-256 is
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B`. The
build script enforced and re-read `CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192`; the
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.json)
binds sdkconfig SHA-256
`9CE0290E457A97D9A53CC4D79F4174EB3FD7E52EF05A7E4CA122E17C341FA086`. The
minimum measured task-stack watermark was 4,332 bytes free.

The [RX-only arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.json)
passed its reset and did not stall at the first snapshot (global start attempt
1,755). It timed out at attempt 2,854 / operation index 1,754, after 2,853
callbacks and 2,853 RX/TX EOFs. The [TX-only arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.json)
timed out at the first snapshot, attempt 1,755 / operation index 655, after
1,754 callbacks and 1,754 RX/TX EOFs. Both timeouts had zero descriptor,
start, or abnormal-EOF errors, no EXTMEM_REJECT readout, RX/TX raw pending
status `0x21`/`0x09` with masks zero, FSM state 3, RX unparked, and TX parked.
Both results are **INCONCLUSIVE** for copy integrity. Complete timestamped
UART event transcripts are retained for [RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.uart.jsonl)
and [TX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.uart.jsonl).

This is an observed one-mapping-cycle difference between the two selected-reset
arms, not proof that RX reset caused the difference. The reported channel-age
fields are derived from application callback/reset bookkeeping, not independent
hardware counters; both channels remain coupled through the GDMA M2M trigger,
and timeout snapshots are not coherent freezes. Both wrappers restored the
same IQTEL2 app-only image with PASS and radio-off verification: [RX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/restore-S3-B-baseline.json)
and [TX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/restore-S3-B-baseline.json).

The first corrected RX repeat exposed a host validator error: its expected
source offset used the raw operation index instead of the 1,099-slot mapping
cycle. The firmware and captured physical timeout used the mapped slot. The
validator/test fixture now encode that source-index wrap, and all 61 focused
runner/flash-cli tests pass. Retry4 remains preserved; retry5 is the accepted
machine-checked RX receipt. The order-reversed replication below reproduced
the same outcomes. The next discriminator is a matched v3.6 no-reset arm;
v3.5 already tested paired RX/TX resets. This is memory-copy evidence and does
not qualify SDR reception or USB capture.

### Order-reversed replication

The TX-only arm ran first and again timed out at global attempt 1,755 / local
operation 655, after 1,754 callbacks and RX/TX EOFs. Its baseline passed at
CRC32 `76505282` and 6,094,817 B/s. The RX-only arm ran second, passed the
1,755 boundary and again timed out at attempt 2,854 / operation 1,754, after
2,853 callbacks and RX/TX EOFs. Its baseline passed with the same CRC at
6,095,042 B/s. Both timeout snapshots matched the earlier raw `0x21`/`0x09`
signature, with no descriptor/start/abnormal-EOF errors or EXTMEM_REJECT; both
integrity results are **INCONCLUSIVE**.

Receipts: [TX first](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/copy-benchmark.json),
[RX second](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/copy-benchmark.json).
Both wrappers restored IQTEL2 with PASS and radio-off verification: [TX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/restore-S3-B-baseline.json),
[RX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/restore-S3-B-baseline.json).
The reversed order makes a simple run-order explanation less likely but does
not prove reset causality. The next control should use the same v3.6 image,
baseline, mapping, backlog, and instrumentation while explicitly making zero
reset API calls.

See the [v3.6 follow-up journal](../research/S3-SPOOL-FOLLOWUP.md#v36-selective-reset-directional-pair)
and [specimen record](../specimens/s3-psram-probe/README.md#v36-selective-channel-reset--scoped-directional-observation).

### Additional order-reversed repeat — S3-B — 2026-12-03

A fresh TX-first/RX-second repeat used the same 213,152-byte image and fixed
mapping on S3-B / COM27. The baseline passed in each arm with CRC32
`76505282`, zero data/guard errors, and 6,094,495 B/s (TX first) and
6,094,720 B/s (RX second). Both candidates reported
`radio_initialized=false`; the image SHA-256 remains
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B`.

The [TX-only arm](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/copy-benchmark.json)
stalled at the unreset RX boundary, global attempt 1,755 / operation 655,
after 1,754 callbacks and matching RX/TX EOFs. The [RX-only arm](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/copy-benchmark.json)
crossed the unreset TX boundary at attempt 1,755, then stalled at the selected
RX boundary, attempt 2,854 / operation 1,754, after 2,853 callbacks and
matching RX/TX EOFs. Both snapshots had zero descriptor/start/abnormal-EOF
errors, RX/TX pending raw status `0x21`/`0x09` with masks zero, FSM state 3,
RX unparked and TX parked. Both mapped-copy results are **INCONCLUSIVE**.

Each arm's app-only IQTEL2 restore passed and verified SAFEINFO radio-off:
[TX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/restore-S3-B-baseline.json),
[RX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/restore-S3-B-baseline.json).
The [machine-checked paired summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/order-reversed-repeat-summary.md)
is generated by
[`summarize_v36_order_reversed_repeat.py`](../specimens/s3-psram-probe/summarize_v36_order_reversed_repeat.py)
and validates the candidate, baseline, timeout, flash, build, UART, and restore receipts.
The [build receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/build-receipt.json)
and corresponding RX receipt bind both arms to the same image. The repeat
reproduces the prior directional association under reversed run order, but
remains one S3-B schedule and does not establish reset causality, independent
channel age, SDR acquisition capability, or a general GDMA limit.

### v3.7 matched no-reset control — two radio-off repeats

The v3.7 image uses the same v3.6 selective-reset instrumentation and workload,
with an explicit `NONE` command that emits a strict post-baseline checkpoint
and does not call either GDMA channel-reset API. The exact 215,136-byte image
SHA-256 is
`0D0BF5BDBCE35B4C82E5FC7CA7AF40DB03DACB48480E5B8DCAFE4853F4DFA914`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.json)
binds IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, a separate profile, and absent radio initialization.

Two runs on S3-B / COM27 used that same image. The [first receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/copy-benchmark.json)
and [repeat receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/copy-benchmark.json)
each show a passing 1,099-copy baseline, CRC32 `76505282`, no content or guard
errors, and respectively 6,095,363 and 6,095,588 B/s. Each strict checkpoint
reports `reset_api_calls=0`, both directions `NOT_ATTEMPTED`, unchanged counters,
and FSM idle before and after. Both no-reset epochs completed 655 mapped DMA
copies and then timed out at global start attempt 1,755 / operation index 655.
At timeout the raw pending RX/TX statuses were `0x21`/`0x09`, FSM state was 3,
both EOF counts were 1,754, descriptor/start/abnormal-EOF error counts were
zero, and EXTMEM_REJECT readout remained zero. Copy integrity is **INCONCLUSIVE**.

Both runs restored the qualified IQTEL2 app-only image with PASS and radio-off
verification: [first restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/restore-S3-B-baseline.json)
and [repeat restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/restore-S3-B-baseline.json).
The first wrapper revision returned nonzero because it did not yet admit the
new expected `NO_RESET_BOUNDARY_TIMEOUT` disposition; its host receipt was
valid and its `finally` restoration passed. The admission check was tightened
to require the validated timeout, `NONE`, zero reset records, one passing
checkpoint, and attempt 1,755 or 2,854. The repeat then completed through the
wrapper with exit 0. See the consolidated
[comparison summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/comparison-summary.json).

The two no-reset runs reproduce the first-boundary stall on one board. Combined
with the two earlier pairs, the observed pattern is no-reset and TX-only reset
at attempt 1,755, while RX-only reset passes that boundary and stalls at 2,854.
This is not causal proof: channel-age figures derive from application
bookkeeping, RX/TX remain coupled through the M2M trigger, and timeout snapshots
are not coherent freezes. No RF command was used; this is not receiver or
capture-to-USB qualification. Next, compare the raw pre-start snapshots across
all six selective/no-reset arms before designing another intervention.

### S3 v3.8 boundary selective reset — 2026-12-02

Count clarification: the reported 1,755 operations are the entire second
trial, including the 655 mapped copies before the reset at operation index
655. Successful arms completed 1,100 mapped copies after reset. Interpret
earlier descriptions of a “1,755-operation epoch” as a total-trial count.

The 214,160-byte v3.8 firmware image is SHA-256
`3A4B3F8986838300E81499DFDB8C870B903E72C2C2CB4B06A08C92F8401CA7A4`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.json)
records the pinned IDF commit, quad PSRAM at 40 MHz, and absent radio
initialization. Four physical arms on S3-B / COM27 repeated the paired
RX-only/TX-only reset intervention in both run orders.

All four 1,099-copy baselines passed with CRC32 `76505282`, zero data/guard
errors, and about 6.095 MB/s. At attempt 1,755, each strict software-idle gate
passed with 1,754 callbacks/starts/EOFs, no reported errors, and the selected
reset API returned 0. RX pending raw/masked status was `0/0`; TX was `9/0`.
The [TX-first receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry4/boundary-selective-reset-TX/copy-benchmark.json)
and [order-reversed TX receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-TX/boundary-selective-reset-TX/copy-benchmark.json)
both show 655 mapped completions before operation 655 timed out at attempt
1,755. Both mapped-copy dispositions are **INCONCLUSIVE**.

The [RX-second receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-RX-retry1/boundary-selective-reset-RX/copy-benchmark.json)
and [order-reversed RX receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-RX/boundary-selective-reset-RX/copy-benchmark.json)
show completion of all 1,755 mapped operations / 1,846,116 bytes (655 before
reset and 1,100 after), CRC32
`76505282`, zero data errors, and intact guards. They captured pre-start
snapshots at attempts 1,755 and 2,854. All four wrappers restored app-only
IQTEL2 with PASS and verified radio off: [TX-first restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry4/boundary-selective-reset-TX/restore-S3-B-baseline.json),
[RX-second restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-RX-retry1/boundary-selective-reset-RX/restore-S3-B-baseline.json),
[RX-first restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-RX/boundary-selective-reset-RX/restore-S3-B-baseline.json),
and [TX-second restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-TX/boundary-selective-reset-TX/restore-S3-B-baseline.json).
No RF command was issued.

Pinned IDF source inspection shows `gdma_reset()` calls the low-level reset for
only the selected direction, whose ESP32-S3 helper resets that channel's FSM
and FIFO pointer. The directional difference repeated under order reversal on
this specimen. This is **INCONCLUSIVE** for root cause: the software idle gate
and driver counters are not independent channel-age counters, live hardware
register snapshots can race, and this does not qualify radio or host capture.
The next experiment was v3.9; its results and receipts follow.

### S3 v3.9 boundary-reset hardware snapshots — 2026-12-02

The 215,152-byte v3.9 image is SHA-256
`00C20F87FE2B2F1569D145A5D5AA2089EB89A481DAFD9FDEB17EF57CF58D3EBA`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization.

The accepted [RX-first receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt03/boundary-selective-reset-RX/copy-benchmark.json)
passed the first-boundary RX reset, then completed all 1,755 mapped operations
with CRC32 `76505282`, no data errors, and intact guards. The reversed
[TX-second receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-TX-second/boundary-selective-reset-TX/copy-benchmark.json)
passed the TX reset API, then timed out on mapped operation 655 after 655
mapped completions. Its mapped-copy integrity is **INCONCLUSIVE**.

Both reset gates passed with software FSM idle, unchanged counts of 1,754,
zero errors, zero masked pending status, and both hardware links parked. The
read-only before/after snapshots were identical within each arm: link heads
and prefetch addresses were zero; parked bits were one; RX/TX interrupt
enables were `0xe`/`0x6`; FIFO status was `0xf00003a`/`0x780002a`; RX/TX pending
raw/masked status was `0/0` and `9/0`; EOF addresses and EXTMEM_REJECT values
were unchanged. This only describes registers exposed by the pinned patch and
is not a coherent hardware freeze or proof that reset had no internal effect.

Each arm restored app-only IQTEL2 with radio-off verification; no RF command
was issued. The [RX-arm preflight rejection](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-first/boundary-selective-reset-RX/runner-preflight-failure.json)
started no flash or benchmark. A later [INFO? preflight failure](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt02/boundary-selective-reset-RX/runner-info-preflight-failure.json)
occurred after candidate app verification but before benchmark start; its
baseline restoration passed. The [manual serial note](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-INFO-diagnostic/manual-serial-query.json)
preserves the available summary but is not a raw transcript. These failures
are excluded from the physical pair. The [specimen record](../specimens/s3-psram-probe/README.md#v39-boundary-reset-hardware-snapshots)
and [research journal](../research/S3-SPOOL-FOLLOWUP.md#v39-boundary-reset-hardware-snapshots)
include the scope and next canary experiment.

### S3 v4.0 internal-canary replication — 2026-12-02

The 217,376-byte radio-disabled candidate is SHA-256
`C9AE37E4384648C7770079AD2644114222FA660001C42545F8915F5231DD2BDA` and
uses pinned IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, v3.6 patch SHA-256
`2688AE1F1A43E353360C5148FFAD3BBCD5BC89F3037CEC259226D3096DB5B0F8`, and
quad PSRAM at 40 MHz.

Four counterbalanced S3-B / COM27 arms and four more S3-A / COM16 arms all
passed the 1,099-copy baseline (CRC32 `76505282`) and the 1,052-byte
internal-to-internal DMA canary (CRC32 `F45CB9A4`). In both orders on both
boards, RX-selected reset completed 1,755 mapped operations with CRC32
`76505282`, no data errors, and intact guards. TX-selected reset timed out on
mapped operation 655 at global attempt 1,756 in all four arms; mapped-copy
integrity is **INCONCLUSIVE**. All eight app-only IQTEL2 restorations returned
PASS and verified `radio=off`; no RF command was issued.

The [two-board summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-two-board-replication.json)
links per-arm receipts and hashes. The [S3-B pair summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-paired-comparison.json)
also records its first TX host-validator defect and the separate raw-UART
revalidation. That defect was corrected to admit the v4-specific snapshot tag
at attempt 1,755 while enforcing live timeout counts of 1,756 starts and 1,755
EOF completions.

This is a replicated reset-selection association for one instrumented workload
across two S3 specimens, not identification of the GDMA/PSRAM mechanism or a
general S3 limit. The TX timeout snapshot has RX/TX raw pending status
`0x21`/`0x09`, masked status zero, FSM 3, RX link unparked/TX parked, and sampled
EXTMEM_REJECT zero; reads are best-effort, not a coherent freeze. Next compare
against a strict no-reset arm that performs the same internal canary before
operation 655, then restore baseline as usual.

### S3 v4.1 no-reset internal-canary control — 2026-12-02

The 213,760-byte candidate is SHA-256
`BCA49E62910B9A8F2C586673E975455F28DD0C0BF8A8CAA7DC442AF1F53A3A9C`; the
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 selective-reset
patch, quad PSRAM at 40 MHz, and absent radio initialization.

The [S3-B / COM27 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/copy-benchmark.json)
and [S3-A / COM16 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/copy-benchmark.json)
both report `INCONCLUSIVE`: the 1,099-copy baseline passed (CRC32 `76505282`,
about 6.094 MB/s), the before/after no-reset checkpoints passed, and the
1,052-byte internal-memory DMA canary passed with CRC32 `F45CB9A4`. Both made
zero reset API calls. Mapped operation 655 then timed out at global start
attempt 1,756 after 655 mapped completions. The failure's copy integrity is
**INCONCLUSIVE**; the run has no reported reset, start, descriptor, or EOF
error that establishes a cause.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-two-board-comparison.json)
validates both arm records and stores hashes for each raw receipt, UART log,
candidate flash, and baseline restore.

Each accepted run's candidate app-write receipt is PASS and its app-only IQTEL2
restoration verified post-flash status; `SAFEINFO` before and after reports
radio off. The [S3-A restoration](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/restore-S3-A-baseline.json)
and [S3-B restoration](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/restore-S3-B-baseline.json)
receipts are separate. An earlier S3-B runner preflight rejected the profile
before candidate app write; that separate [restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control/restore-S3-B-baseline.json)
passed and is excluded from the measured pair. No RF command was issued.

Across both boards, the internal canary does not change the observed no-reset
mapped timeout for this profile. The next comparison is a guarded RX→TX versus
TX→RX sequential reset pair, with the same canary and mapped follow-up. See the
[research journal](../research/S3-SPOOL-FOLLOWUP.md#v41-no-reset-internal-canary-control--replicated-on-both-s3-boards).

### S3 v4.2 ordered dual-reset control — 2026-12-02

The 231,248-byte radio-disabled candidate has SHA-256
`7F2963A3143BD0385221F191E0FF41E16D2A02867B38F8BEED8965C68248464C`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 selective-reset
patch, quad PSRAM at 40 MHz, and absent radio initialization.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-comparison.json)
binds all six arms to firmware, build, UART, candidate-install, and
baseline-restore hashes. Four counterbalanced arms ran on S3-B / COM27; the
execution-order-reversed pair ran on S3-A / COM16. In every arm, the 1,099-copy
baseline passed, two separately guarded one-channel resets passed at global
attempt 1,755, all four hardware snapshots showed valid parked RX/TX links with
radio uninitialized, and the 1,052-byte internal-memory canary passed with
CRC32 `F45CB9A4`. The second trial contains 1,755 mapped copies total, including
655 copies before the reset boundary and 1,100 copies after the canary. Those
1,100 resumed copies completed with CRC32 `76505282`, zero data errors, and
intact guards.

Both RX→TX and TX→RX completed on both boards. Median second-trial rates were
2.5048 MB/s and 2.5050 MB/s; these include the prefix, reset calls, and canary.
No order-dependent difference was observed in this six-run set. Candidate
writes were enrolled-ROM identity verified and app-only; each wrapper restored the IQTEL2 baseline and verified
`SAFEINFO radio=off`. No RF commands were sent. This does not isolate which
reset is necessary, establish a mechanism, or qualify any radio acquisition.

The next useful discriminator is to extend the post-canary segment from 1,100
to 5,265 mapped operations, preserving the guards and stopping on any timeout
without another reset. The detailed analysis is in the
[S3 spool follow-up journal](../research/S3-SPOOL-FOLLOWUP.md#v42-ordered-dual-channel-reset-control--six-runs-on-both-s3-boards).

### S3 v4.3.1 extended epoch, reversed reset order — 2026-12-02

The 231,792-byte radio-disabled image has SHA-256
`8EF636A5FD9709DA7E400A770AFFC69A3A01E9E245B92C20C1AE838BFB6793FE`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.json)
identifies the pinned IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, v3.6
selective-reset patch, quad PSRAM at 40 MHz, and absent radio initialization.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt03/comparison-receipt.json)
hash-binds both S3-B / COM27 arms to their firmware, build, raw UART, install,
and restore evidence. Both arms passed the 1,099-copy baseline, two guarded
one-channel resets at global attempt 1,755, four valid parked/radio-off reset
snapshots, the 1,052-byte internal-memory canary (CRC32 `F45CB9A4`), and a
second state snapshot at attempt 2,854. Both then timed out at global attempt
3,514 on trial operation index 2,413, destination slot 215 / relative offset
233,060, source offset 24,196. Before the timeout transfer, the run reported
3,513 application callbacks and RX/TX EOFs. The driver FSM was still RUN, RX
was not parked, TX was parked, and no descriptor errors or external-memory
reject were reported. Copy integrity is **INCONCLUSIVE**.

The repeated timeout in RX→TX and TX→RX shows no order-dependent difference in
these two runs. It does not identify whether the failure follows the repeated
destination slot, cumulative transaction count, or another interaction.
Identity-verified app-only candidate installs were followed by
identity-verified app-only IQTEL2 restores; each `SAFEINFO` verified
`radio=off`. No RF command was issued. Earlier v4.3.0 and v4.3.1 runner/profile
failures remain in their own evidence directories and are excluded from the
accepted comparison.

An independent RX→TX replication on S3-A / COM16 has since matched the S3-B
signature at operation index 2,413, slot 215, and global attempt 3,514. The
[three-arm receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json)
binds that arm to its own raw UART, candidate install, and app-only restore
receipts. This makes a single-board anomaly less likely, but only one reset
order has been tested on S3-A; it does not establish a general mechanism.

The v4.3.1 close plan proposed rotating the entire destination mapping by one
slot. The v4.4.0 attempt stalled before the reset/canary boundary, so the
accepted follow-up instead preserved the original mapping through that
boundary and applied rotation afterward; see the v4.4.1 result below.

## S3 v4.4.1 post-canary destination rotation — 2026-12-02

The 232,016-byte radio-disabled candidate has SHA-256
`B492AEF74E6EFFB18094B6C6F0AE4CE221E770F08CAA9C94ADACBE5F65E1C558`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
selective-reset GDMA patch, quad PSRAM at 40 MHz, and absent radio initialization.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control/rotation-comparison.json)
hash-binds three accepted arms: RX→TX and TX→RX on S3-B / COM27, and TX→RX
on S3-A / COM16. All passed the 1,099-copy baseline, two guarded one-channel
resets, four valid parked-link snapshots, the 1,052-byte internal-memory
canary (CRC32 `F45CB9A4`), and the second state snapshot at attempt 2,854.
All three timed out at global attempt 3,513 / trial operation 2,412 while
targeting slot 215, relative destination offset 233,060, absolute address
`0x3C0696BC`, phase 28, from source offset 23,144. The transfer had 3,512
callbacks and RX/TX EOFs against 3,513 starts; FSM remained RUN, RX was not
parked, TX was parked, and no descriptor error or EXTMEM reject was reported.
Copy integrity after the timeout is **INCONCLUSIVE**.

Compared with accepted v4.3.1 arms, destination slot, relative offset, phase,
and absolute address stay fixed while source offset changes by −1,052 bytes and
operation/global start count each move by −1. This is stronger localization of
the repeated destination mapping than the earlier unrotated result, and it
replicates across both specimens and reset orders on S3-B. It does not prove a
hardware cause or distinguish destination-slot bookkeeping from an absolute
address, cache-line interaction, or another coupled effect. The earlier
v4.4.0 whole-epoch rotation stalled at operation 654 before its canary boundary
and is recorded only as context, not as a matched arm.

Each candidate app write passed enrolled ROM identity and post-write checks;
each app-only IQTEL2 restore passed and reported `SAFEINFO radio=off`. Firmware
radio initialization was absent and no RF command was issued. The next
radio-off discriminator shifts the second mapped trial's destination base by
32 bytes, preserving phase modulo 32 while changing the absolute PSRAM address.

## S3 v4.5.0 post-canary base shift — 2026-12-02

The 232,176-byte radio-disabled image has SHA-256
`20BE42D319EC02627293ADF826BBF5B3A58181B632B6C1DCCAF52ACAAEC44173`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
selective-reset GDMA patch, quad PSRAM at 40 MHz, and absent radio initialization.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02/base-shift-comparison.json)
validates the matched v4.4.1 TX→RX control and two v4.5.0 runs on S3-B / COM27:
TX→RX and RX→TX. Both v4.5 arms passed the 1,099-copy baseline (CRC32
`76505282`), both guarded channel resets, the 1,052-byte internal-memory
canary (CRC32 `F45CB9A4`), and the boundary snapshot at attempt 2,854. Both
then timed out at global attempt 3,513 / trial operation 2,412 / destination
slot 215 / relative offset 233,060 / source offset 23,144 / phase 28. The
absolute destination moved exactly +32 bytes, from `0x3C0696BC` to
`0x3C0696DC`. Each run had 3,512 callbacks and RX/TX EOFs against 3,513 starts;
the FSM remained RUN, RX was unparked, TX was parked, and no descriptor error
or EXTMEM reject was reported. Copy integrity remains **INCONCLUSIVE**.

Regenerate the receipt from its raw inputs with the
[comparison script](../specimens/s3-psram-probe/compare_v450_destination_base_shift.py);
the output records the script hash and hashes for each run, UART log, firmware,
build receipt, candidate installation, and restoration.

The same signature in both reset orders makes a reset-order-specific
interpretation less likely. Its persistence at the shifted address weakens a
fixed-absolute-address explanation for this one +32-byte move, while preserving
the destination phase and relative slot mapping. It does not separate slot
identity from operation/source age or other coupled effects. The comparison
receipt binds each raw UART transcript, candidate image/build receipt,
app-only installation, and app-only IQTEL2 restoration. All restores passed
and verified `SAFEINFO radio=off`; firmware radio initialization was absent
and no RF command was issued.

The v4.6.0 two-slot rotation experiment is recorded below. It retained the
+32-byte shift and moved the repeated timeout one operation/source payload
backward while holding destination slot 215 and its address fixed. The next
radio-off discriminator increases rotation from two to three; either timeout
remains **INCONCLUSIVE** pending full integrity or further replication. See the
[v4.6.0 research journal](../research/S3-SPOOL-FOLLOWUP.md#v460-post-canary-two-slot-rotation--both-reset-orders-on-s3-b),
[specimen record](../specimens/s3-psram-probe/README.md#v460-post-canary-two-slot-rotation--both-reset-orders-on-s3-b),
and [roadmap](ROADMAP.md).

## S3 v4.6.0 post-canary two-slot rotation — 2026-12-02

The 232,192-byte radio-disabled image has SHA-256
`48E2B846B6711A6C6755FBBAC6F87CAE30A0544A0FD2BD149E081FFC1CD8C73A`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
selective-reset GDMA patch, quad PSRAM at 40 MHz, and absent radio initialization.
Only post-canary rotation changed from one to two slots; the +32-byte base
shift applied only to mapped trial 1.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt02/rotation-comparison.json)
validates S3-B / COM27 TX→RX and RX→TX arms against v4.5.0 and the v4.4.1
control. Both v4.6.0 arms passed the 1,099-copy baseline (CRC32 `76505282`),
both guarded channel resets, the 1,052-byte internal canary (CRC32 `F45CB9A4`),
and both boundary snapshots. Both timed out at global attempt 3,512 / mapped
operation 2,411 / slot 215 / source offset 22,092 / destination offset 233,060 /
phase 28 / address `0x3C0696DC`. Each had 3,511 callbacks and RX/TX EOFs against
3,512 starts; no descriptor error or EXTMEM reject was reported. The result
and mapped-copy integrity are **INCONCLUSIVE**.

Relative to v4.5.0's operation 2,412 / source offset 23,144 result, the timeout
occurred one operation and one source payload earlier while staying on slot
215 at the same shifted absolute destination address, offset, and phase. This
matches the preregistered slot-following signature, not the operation/source-age
signature. This is evidence for a slot-relative association in these tested
mappings only; it neither establishes a DMA/PSRAM root cause nor validates
completed data. Both restores passed app-only IQTEL2 verification and
`SAFEINFO radio=off`; radio initialization was absent and no RF command was
issued.

The [comparison script](../specimens/s3-psram-probe/compare_v460_destination_rotate2.py)
revalidates the v4.4.1/v4.5.0 arms and verifies both v4.6.0 raw UART traces,
firmware, build receipts, candidate app writes, and app-only restores. The
[attempt01 host-admission record](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
captures the observed `ValueError` before serial acquisition, and links PASS
candidate-install and restore receipts. Raw runner stdout was not retained;
attempt01 is not a measurement. The next discriminator increases rotation from two to three while
holding the base shift and all other parameters fixed. The preregistered
slot-following and operation/source-age signatures are documented in the
[specimen notes](../specimens/s3-psram-probe/README.md#v460-post-canary-two-slot-rotation--both-reset-orders-on-s3-b)
and [research journal](../research/S3-SPOOL-FOLLOWUP.md#v460-post-canary-two-slot-rotation--both-reset-orders-on-s3-b).

## S3 v4.7.0 post-canary three-slot rotation — 2026-12-02

The 232,192-byte radio-disabled image has SHA-256
`24AF17596ED5B75847132367C13E49720F6DC3DCFE8568AB364589AF74003E6F`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
selective-reset patch, quad PSRAM at 40 MHz, and absent radio initialization.
It retains v4.6.0's mapped-trial-1 destination base shift of 32 bytes and
changes only post-canary destination rotation from two to three slots beginning
at operation 655.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02/rotation-comparison.json)
validates S3-B / COM27 TX→RX and RX→TX arms and revalidates both v4.6.0 arms.
Both v4.7 arms passed the 1,099-copy baseline (CRC32 `76505282`), both guarded
channel resets, the internal-memory canary (CRC32 `F45CB9A4`), and both
boundary snapshots. Both timed out at global attempt 3,511 / mapped operation
2,410 / destination slot 215 / source offset 21,040 / destination offset
233,060 / phase 28 / address `0x3C0696DC`. Each recorded 3,510 application
callbacks and RX/TX EOFs against 3,511 start attempts, with no descriptor error
or EXTMEM reject. The result and mapped-copy integrity are **INCONCLUSIVE**.

Compared with v4.6.0, operation and source offset each moved back by one
1,052-byte copy while slot, relative offset, absolute address, and phase stayed
fixed. This matches the registered slot-following signature in both reset
orders rather than the tested fixed operation/source-age signature. It still
does not identify a GDMA/PSRAM cause: this pair does not independently vary
destination address, modulo-32 phase, source payload, and slot identity. Both
candidate app writes passed identity checks and both app-only IQTEL2 restores
passed with `SAFEINFO radio=off`; no RF command was issued.

An initial TX→RX attempt installed the candidate, then the Python host runner
rejected the v4.7 profile before serial acquisition because its profile
allowlist omitted that profile. The [failure record](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
links the candidate install and successful IQTEL2 restore receipts; raw runner
stdout was not retained, and this is not a measurement. The corrected run pair
is independently validated by
[`compare_v470_destination_rotate3.py`](../specimens/s3-psram-probe/compare_v470_destination_rotate3.py).

Next keep rotation 3, source/operation schedule, reset/canary sequence, and
logical slot fixed while increasing the destination base shift from +32 to
+36 bytes. The slot-following prediction is operation 2,410 / slot 215 /
source 21,040 / destination offset 233,060 / address `0x3C0696E0` / phase 0;
the operation/source-age alternative is operation 2,411 / slot 216 / source
22,092 / destination 234,144 / address `0x3C069B1C` / phase 28. A +4 shift
preserves four-byte alignment but changes both address and phase, so either
result remains **INCONCLUSIVE** for mechanism attribution. See the
[specimen record](../specimens/s3-psram-probe/README.md#v470-post-canary-three-slot-rotation--both-reset-orders-on-s3-b),
[research journal](../research/S3-SPOOL-FOLLOWUP.md#v470-post-canary-three-slot-rotation--both-reset-orders-on-s3-b),
and [roadmap](ROADMAP.md).

## S3 v4.8.0 mapped-trial-1 destination base shift +36 — 2026-12-02

The 232,192-byte radio-disabled image has SHA-256
`052E2092985F9D007BC1A1B6370055D3A93BF5CFC27DBCBD322FE85FC46136AA`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
selective-reset patch, quad PSRAM at 40 MHz, and absent radio initialization.
The v4.8.0 change retains v4.7.0's post-canary rotation=3 and advances only
the mapped-trial-1 destination base shift from +32 to +36 bytes.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02/destination-base-shift-comparison.json)
validates S3-B / COM27 TX→RX and RX→TX arms and revalidates both v4.7.0 arms.
Both v4.8 arms passed the 1,099-copy baseline (CRC32 `76505282`), both guarded
channel resets, the 1,052-byte internal-memory canary (CRC32 `F45CB9A4`), and
both boundary snapshots. Both then timed out at global attempt 3,496 / mapped
operation 2,395 / slot 200 / source offset 5,260 / destination offset 216,800 /
phase 28 / address `0x3C06575C`. Each recorded 3,495 application callbacks and
RX/TX EOFs against 3,496 start attempts, with no descriptor errors or EXTMEM
reject. Both outcomes and mapped-copy integrity are **INCONCLUSIVE**.

Compared with v4.7.0, the unexpected timeout moved 15 operations, slots, and
source payloads earlier and to a different absolute address while retaining
phase 28. The same result in both reset orders weakens a reset-order
explanation. The cross-version phase match is a useful hypothesis for a
controlled +40-byte shift, but phase remains correlated with other state and
does not establish the GDMA/PSRAM cause. Both app-only IQTEL2 restores passed
identity checks and `SAFEINFO radio=off`; no RF command was sent.

The initial TX→RX attempt also recorded the raw timeout but its host runner
raised `KeyError: expected_boundary_timeout_record` during receipt assembly.
That install/restore attempt is preserved separately and excluded from the
validated pair. The corrected pair is checked by
[`compare_v480_destination_rotate3_base_shift36.py`](../specimens/s3-psram-probe/compare_v480_destination_rotate3_base_shift36.py).
Continue with a +40-byte mapped-trial-1 shift: an operation/source-age repeat
predicts operation 2,395 / slot 200 / source 5,260 / destination 216,800 /
address `0x3C065760` / phase 0. A phase-28-following alternative predicts
operation 2,396 / slot 201 / source 6,312 / destination 217,884 / address
`0x3C065B9C` / phase 28. These signatures are preregistered alternatives;
any timeout remains **INCONCLUSIVE**.
### S3 v4.9.0 mapped-trial-1 base shift +40 — 2026-12-02

The 232,224-byte radio-disabled image has SHA-256
52984A4AEAB9EAE7E06B3E2A797C5D1674C79FBC7A6F107510B30F6A179D1D80.
Its build receipt pins ESP-IDF commit b774170ff46c393eeb5e495ea37936038d3f4f4f,
the v3.6 selective-reset patch, ESP32-S3 / 4 MiB flash, quad PSRAM at 40 MHz,
and absent radio initialization. It preserves post-canary rotation=3 and
changes only the mapped-trial-1 base shift from +36 to +40 bytes.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04/destination-base-shift-comparison.json)
validates S3-B / COM27 in TX→RX and RX→TX order and revalidates v4.8. Both
arms passed the 1,099-copy baseline (CRC32 76505282), two guarded channel
resets, the 1,052-byte internal canary (CRC32 F45CB9A4), and both boundary
snapshots. Both timed out unexpectedly at global attempt 3,513 / operation
2,412 / slot 217 / source offset 23,144 / destination offset 235,228 / address
0x3C069F5C / phase 28. Each recorded 3,512 callbacks and RX/TX EOFs against
3,513 starts, with no descriptor errors or EXTMEM reject. Copy integrity is
**INCONCLUSIVE**; the comparison validates the +17-operation, +17-slot shift
from v4.8 while leaving cause unestablished.

The separate [attempt receipts](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt02/dual-reset-order-TX-RX/launch-status.json)
record a Python profile-rejection after candidate install, and
[attempt03](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt03/dual-reset-order-TX-RX/launch-status.json)
records a host validator rejection before any trial. Both restored radio-off.
Attempt01 was blocked before candidate write and is
[recorded separately](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.9.0-post-canary-rotate3-base-shift40-TX-RX/launch-status.json).

### S3 v4.10.0 mapped-trial-1 base shift +44 — 2026-12-02

The 232,224-byte radio-disabled image has SHA-256
92FD5466702D46DFBCA28FEE32511569FD308050836A9D7BE01A4C862C1717C7.
Its build receipt pins the same IDF, GDMA patch, flash configuration, and
radio-off design. It preserves rotation=3 and changes only the mapped-trial-1
base shift from +40 to +44 bytes.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX/destination-base-shift-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27. Both arms passed the baseline
(CRC32 76505282) and then timed out unexpectedly at global attempt 1,751 /
operation 650 / slot 650 / source offset 10,520 / destination offset 704,600 /
address 0x3C0DC8DC / phase 28. Both recorded 1,749 application callbacks
and RX/TX EOFs against 1,750 starts; descriptor errors and EXTMEM reject were
zero. The timeout preceded the first planned reset at attempt 1,755, leaving
zero reset records, hardware snapshots, canaries, or boundary snapshots. Thus
the configured reset order was not exercised. The preregistered timeout
signatures at attempts 3,496 and 3,498 were not reached. Integrity and causal
attribution remain **INCONCLUSIVE**.

The initial v4.10 host failures are retained in
[attempt01](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt01-TX-RX/dual-reset-order-TX-RX/launch-status.json),
[attempt02](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt02-TX-RX/dual-reset-order-TX-RX/wrapper-status.json),
and [attempt03](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt03-RX-TX/dual-reset-order-RX-TX/wrapper-status.json).
Attempt01 was rejected before candidate write; attempts02–03 retained valid
radio-off physical receipts but were rejected by a stale PowerShell reset
snapshot guard. Corrected-wrapper repeats in attempts04–05 produced the
hash-validated comparison above. Every attempt restored the qualified IQTEL2
baseline and verified radio off. No RF command was issued.

Next hold operation 650 / slot 650 / source offset 10,520 / destination offset
704,600 fixed and change only the base shift to +48. The predicted destination
address is 0x3C0DC8E0, phase 0. A same-age timeout at phase 0 would show that
phase 28 is not necessary for this failure. If the copy passes that point,
address and phase remain coupled and require another discriminator.

### S3 v4.11.0 mapped-trial-1 base shift +48 — 2026-12-02

The 232,224-byte radio-disabled image has SHA-256
`BADEF614D34CB936538B1EB60E4DF897E143B2F468D3F25A2555EDA789D21827`.
The [paired comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates both reset-order configurations on S3-B / COM27. Each passed its
1,099-copy baseline (CRC32 `76505282`) and then timed out before either planned
reset, at global attempt 1,752 / operation 651 / slot 651 / source offset
11,572 / destination offset 705,684 / address `0x3C0DCD1C` / phase 28. Both
arms reported 1,750 callbacks and EOFs against 1,751 RX/TX starts, zero
descriptor errors, and no EXTMEM reject. There are no reset records, snapshots
or canaries; integrity remains **INCONCLUSIVE**. Restores to the qualified
radio-off IQTEL2 baseline passed on both runs. No RF command was issued.

Against v4.10, the +4-byte shift moved the timeout forward one operation while
retaining phase 28. Operation, source payload and absolute address also
changed, so this is a phase correlation and not causal attribution. The
[comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
registers +52 bytes as the next single-variable discriminator. If the phase
tracks again, predict attempt 1,753 / operation 652 / slot 652 / source 12,624
/ destination 706,768 / address `0x3C0DD15C` / phase 28. The earlier host and
wrapper failures are retained in [retry1](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry1/dual-reset-order-TX-RX/copy-benchmark.json)
and the first [v4.11 attempt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.11.0-post-canary-rotate3-base-shift48-TX-RX/copy-benchmark.json).

### S3 v4.12.0 mapped-trial-1 base shift +52 — 2026-12-02

The 232,224-byte radio-disabled image has SHA-256
`506C09F8CA604807E6F0A05BF4CDF8F74E1AF06A09A04EDCD3C60550C0C0D2DF`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and absent radio initialization. The build passed.

The [hash-bound paired comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27, including raw UART, exact firmware
and build identity, candidate flash receipts, and app-only IQTEL2 restorations.
Both arms passed the 1,099-copy baseline (CRC32 `76505282`) and then produced
the preregistered timeout at attempt 1,753 / operation 652 / slot 652 / source
12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. Each reported
1,751 callbacks and RX/TX EOFs against 1,752 starts, zero descriptor errors,
and no EXTMEM reject. No reset, hardware snapshot, or canary ran. Copy integrity
remains **INCONCLUSIVE**; the configured reset order is not a tested factor.
Both restores verified radio off; no RF command was issued.

The initial host attempt flashed the same candidate but stopped before a trial
because its shift allowlist ended at +48 bytes. It recorded zero trial/reset
events and restored the qualified baseline; the failure and recovery are
included in the paired comparison. The runner allowlist was then corrected.

Against v4.11 (+48), v4.12 (+52) advanced the timeout by one operation while
retaining phase 28. Across +44/+48/+52, each four-byte change corresponds to a
one-operation advance, but operation, payload, destination offset, and absolute
address all change. This is a repeatable association, not causal attribution.
The [comparison tool](../specimens/s3-psram-probe/compare_v412_destination_rotate3_base_shift52.py)
revalidates the v4.11 pair and enforces the v4.12 signature.

Next change only the mapped-trial-1 base shift from +52 to +84 bytes. The +32
displacement preserves phase at the same operation. If operation 652 again
times out, predict attempt 1,753 / slot 652 / source 12,624 / destination
706,768 / address `0x3C0DD17C` / phase 28. This compares a new absolute
destination address at the same logical operation and phase; any other outcome
remains **INCONCLUSIVE**. The reset-order factor remains untested until mapped
work reaches the boundary reset.

## S3-B mapped PSRAM destination shift +85 — physical pair PASS; cause INCONCLUSIVE — 2026-12-02

The radio-disabled v4.14.0 image (`7647C03239BB6447A08F004502C0E382DD1F57CB5573E5787B799C4D44570307`)
was built with pinned ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad
PSRAM at 40 MHz, and no radio initialization. On S3-B / COM27, both TX→RX and
RX→TX arms passed the 1,099-copy baseline (CRC32 `76505282`), two boundary
resets at operation 655, the internal-memory canary (CRC32 `F45CB9A4`), and the
5,920-operation mapped trial (CRC32 `1A4E76D8`, 7,020 callbacks). Contents,
guards, application callback counts and RX/TX EOF counts passed. Each run
restored app-only to IQTEL2 and verified radio off.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.14.0-final-host-fix/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
SHA-256 is `14B00D1608732F2E3531FBB5B27EED0B937F517482C9B3BE8D008C1AFC5C7495`;
the [offline verifier](../specimens/s3-psram-probe/compare_v4140_destination_rotate3_base_shift85.py)
validates report/UART agreement and the exact image, build, flash, reset,
canary, and restoration identities.

The corrected v4.13.1 +84 predecessor pair passed baseline then timed out before
reset at attempt 1,753 / operation 652 / slot 652 / source offset 12,624 /
destination offset 706,768 / address `0x3C0DD17C` / phase 28 in both
configured orders. At +85, both arms passed that logical point and completed
the reset/canary/epoch path. The +85 physical result is **PASS**; comparison of
the two settings for mechanism is **INCONCLUSIVE**. The base shift and firmware
image changed together on one board, so this does not establish a causal
one-byte alignment effect or diagnose GDMA/PSRAM. This was internal synthetic
memory traffic only: no RF capture or transmission occurred.

The +86-byte follow-up is recorded below.

## S3 mapped PSRAM destination shift +86 — two-board pair PASS; cause INCONCLUSIVE — 2026-12-02

The 232,336-byte radio-disabled v4.15.0 image SHA-256 is
`0563267E9C7EF61BF17A3AEA3FC4DCA3CACA2A3DD1DAF5980388D448A262AE62`. It was
built against ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` with
the v3.6 selective-reset instrumentation, quad PSRAM at 40 MHz, and no radio
initialization.

Both reset orders passed on S3-B / COM27 and were repeated on S3-A / COM16.
Each of the four physical arms passed the baseline (1,099 copies, CRC32
`76505282`), applied RX and TX channel resets in its configured order at
operation 655, passed the internal canary (CRC32 `F45CB9A4`), and completed
the 5,920-operation mapped epoch (CRC32 `1A4E76D8`, 7,020 callbacks). Contents,
guards, callback/EOF counts, and reset snapshots passed. Each candidate flash
and app-only IQTEL2 restore was identity-verified; all four post-run status
checks reported `SAFEINFO radio=off`. No RF command was sent.

The [S3-B comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
SHA-256 is
`452384241D74E7079C1FBD358D0922BDA4FE92A83045C44BC4C0DC5F1B5798E9`; the
[cross-board receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86-board-replication/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
SHA-256 is
`EC3951D6AF61E736A54E1D26711A3B26259267622EBEAEA272A2DC348E89B1C1`. The
[offline verifier](../specimens/s3-psram-probe/compare_v4150_destination_rotate3_base_shift86.py)
checks the image/build identities, reports against raw UART streams, reset
order, snapshots, canaries, enrolled board/port receipts, and safe restoration.

The +84/+85/+86 comparison remains **INCONCLUSIVE** for cause. The +84 profile
timed out before either reset; +85 and +86 completed the reset/canary/epoch
path. Two-board replication establishes that +86 passed on both enrolled
specimens, but the different shifts also use different firmware builds, and
the four runs share the same +86 binary. This is not an alignment diagnosis or
a population-wide reliability claim. The next discriminator is a preregistered
+87-byte mapped-trial-1 destination shift, with the same radio-off protocol.

## S3 mapped PSRAM destination shift +87 — four-arm, two-board pair PASS; cause INCONCLUSIVE — 2026-12-02

The v4.16.0 image is 232,336 bytes with SHA-256
`9F6738E7061DE200768504A220E2D748289DFBDBB79C0F83074041B026231D64`.
Its build receipt hashes to
`DB060B6CD4F88178D3FB480E7275CEE4E24BF8131A0F216724E0D3FC6FB4EF4E` and pins
ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and absent radio initialization.

S3-B / COM27 passed RX→TX and TX→RX, followed by the same image on S3-A / COM16
in both orders. All four arms passed baseline CRC32 `76505282`, internal
canary CRC32 `F45CB9A4`, mapped-epoch CRC32 `1A4E76D8`, zero copy/guard errors,
and the expected 7,020 callbacks. Each arm recorded two successful ordered
resets, four valid hardware snapshots, and successful GDMA diagnostics.
Candidate installation and IQTEL2 restoration passed ROM identity and app
verification; all four restores reported radio off. RF command count was zero.

The [offline comparison tool](../specimens/s3-psram-probe/compare_v4160_destination_rotate3_base_shift87.py)
validates each JSON report against its raw UART stream, image/build receipt,
reset order, canary, and install/restore receipts. It writes the
[aggregate comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-cross-board-pair-comparison.json)
with physical disposition `PASS_BOTH_RESET_ORDERS_ON_BOTH_BOARDS` and causal
attribution `NOT_ESTABLISHED`.

The +84/+85/+86/+87 comparison remains **INCONCLUSIVE** for mechanism. The
v4.13.1 +84 profile timed out before the reset boundary; v4.14.0 +85, v4.15.0
+86, and v4.16.0 +87 completed. Each setting used a different firmware image
and allocation slack, so the sequence does not isolate the byte offset. The
next test uses one v4.17 image with a fixed-size allocation and a validated
runtime-selected +84…+87 offset. Source mapping, reset order, canary, and
5,920-operation epoch stay fixed; radio initialization remains absent.

### v4.17 runtime-selected destination offset — eight arms, two boards

The [v4.17 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.bin)
is 251,136 bytes, SHA-256
`236BB9E6FF05100D261371BD1B9FCA36E98D9F93E538DC7D2D2F4DE89D8AF134`. The
build-receipt SHA-256 is
`4B33386C06A0D21B4AB44AAB6EFD1CEB565584E79DAAB4C646F3C197F1D2DFC3`; it pins
ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and absent radio initialization. Every arm used this exact image and
the same 1,191,315-byte destination allocation with +87 bytes of shift slack.

The [eight-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-runtime-offset-cross-board-comparison.json)
is regenerated and checked against raw UART by the
[offline validator](../specimens/s3-psram-probe/compare_v4170_runtime_destination_shift.py).
The arm roots are [attempt 11, S3-B +84 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt11/runtime-shift-84-TX-RX),
[attempt 12, S3-B +85 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt12/runtime-shift-85-TX-RX),
[attempt 13, S3-B +86 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt13/runtime-shift-86-TX-RX),
[attempt 14, S3-B +87 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt14/runtime-shift-87-TX-RX),
[attempt 15, S3-B +85 RX-TX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt15/runtime-shift-85-RX-TX),
[attempt 16, S3-A +85 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt16/runtime-shift-85-TX-RX),
[attempt 17, S3-A +85 RX-TX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt17/runtime-shift-85-RX-TX), and
[attempt 18, S3-A +84 TX-RX](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-attempt18/runtime-shift-84-TX-RX).

Both +84 arms passed the baseline CRC32 `76505282`, then matched the
preregistered timeout at global attempt 1,753 / mapped operation and slot 652 /
destination offset 706,768 / address `0x3C0DD17C` / phase 28. Both are
**INCONCLUSIVE** for mapped-copy integrity and did not reach the reset boundary.
All four +85 arms passed baseline CRC32 `76505282`, the ordered channel resets,
internal-memory canary CRC32 `F45CB9A4`, and the 5,920-operation epoch CRC32
`1A4E76D8` with 7,020 callbacks. S3-B +86 and +87 also completed that epoch in
TX-RX order. All eight flash and restore receipts passed board/port and ROM
identity checks, restored the pinned IQTEL2 app, and verified radio off. No RF
command was issued.

The physical disposition is `PLUS84_REGISTERED_TIMEOUT_REPRODUCED_ON_BOTH_BOARDS;
PLUS85_PASS_BOTH_ORDERS_ON_BOTH_BOARDS; PLUS86_AND_PLUS87_PASS_ON_S3_B_TX-RX`.
The comparison remains **INCONCLUSIVE** for mechanism: the fixed binary and
allocation now isolate the selected shift as the changed setting, but a
one-byte offset changes absolute destination address and modulo-32 phase
together. The +86 and +87 arms each have only one observation. The next
discriminator holds each observed phase while changing absolute address by
32 bytes (+84/+116 and +85/+117), using one fixed +117-byte allocation and
explicit address readback.

### v4.18 runtime equal-phase address pairs — two boards, both reset orders

The [v4.18 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.bin)
is 251,296 bytes, SHA-256
`B654D668869834DBA943E56B42815F7F196ED7FAB6D7C8E0355A08124195DC4C`. Its
build-receipt SHA-256 is
`53AFB753E68871C5991973D636161DD4C0FF83570107D34E6E8686F4E96B5AF3`; the
receipt pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and no radio initialization. One fixed 1,191,345-byte destination
allocation provided +117 bytes of runtime shift slack.

The [offline validator and 16-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.18-runtime-phase-address-discriminator.json)
check S3-A / COM16 and S3-B / COM27 in both RX→TX and TX→RX orders. They include
the accepted S3-B +84 RX→TX arm at
[its separate retry root](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v418-84-casefold-fix/runtime-shift-84-RX-TX)
and the other 15 arms under the four board/order roots. The validator compares
raw UART against JSON receipts and checks exact image/build hashes,
setup-reported addresses, timeout signatures and DMA snapshots, trial CRCs,
reset records, four valid hardware snapshots, canary, board/port writes,
IQTEL2 restore, and radio-off status.

+84 and +116 both timed out at attempt 1,753 / operation 652 / destination
offset 706,768, at addresses `0x3C0DD17C` and `0x3C0DD19C` respectively; each
address is phase 28 and the pair differs by 32 bytes. Both first passed the
1,099-operation baseline (CRC32 `76505282`). The mapped epoch did not complete,
so those copy-integrity dispositions remain **INCONCLUSIVE**.

+85 and +117 both completed the 5,920-operation mapped epoch at target phases
29 and target addresses `0x3C0DD17D` / `0x3C0DD19D`, also 32 bytes apart. Both
passed the baseline, two guarded resets, four parked-state snapshots, canary
CRC32 `F45CB9A4`, mapped CRC32 `1A4E76D8`, 7,020 callbacks, and all data/guard
checks. Each arm restored app-only to IQTEL2 and verified radio off. No RF
command was sent.

The same pattern held in every board/order matrix: phase 28 timed out at both
addresses; phase 29 passed at both. All eight timeout DMA snapshots were
identical in the checked status: 1,751 RX and TX EOFs against 1,752 starts,
zero abnormal/descriptor errors, RX unparked, TX parked, and no EXTMEM_REJECT
raw bit or address. This is a strong **ADDRESS_MOD32_ASSOCIATION** across the
enrolled devices/orders, not a general root-cause proof; other 32-byte-periodic
bus effects and the two-specimen scope remain. The aggregate report also
preserves four v4.18 development retries and their successful restorations,
separate from the 16 admitted arms.

### v4.19 runtime destination phase sweep — S3-B RX→TX — 2026-12-02

The [single radio-off v4.19 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.bin)
is 251,216 bytes, SHA-256
`28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787`; build
receipt SHA-256
`A8A49378D5B62223C03A0A1B57D63D39D8D647F8248930E2448077D4C684A3C3`. It pins
ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`; radio initialization
is absent. Destination allocation was fixed at 1,191,345 bytes with +117
bytes of shift slack. Each physical arm used S3-B / COM27, radio-off startup,
RX→TX reset order, and app-only restore followed by SAFEINFO verification.

The [validated 34-arm comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.md)
is produced by
[`compare_v419_phase_sweep.py`](../specimens/s3-psram-probe/compare_v419_phase_sweep.py).
The [JSON comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json)
uses the [initial +84…+88 manifest](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.19-runtime-phase-sweep-S3-B-RX-TX/phase-sweep-manifest.jsonl),
the [+88…+92 continuation](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.19-runtime-phase-sweep-S3-B-RX-TX-continuation-88-117/phase-sweep-manifest.jsonl),
and the [+92…+117 continuation](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.19-runtime-phase-sweep-S3-B-RX-TX-continuation-92-117/phase-sweep-manifest.jsonl).
The repeated +88 and +92 arms agree; the accepted 34-arm disposition is 25
PASS, 9 INCONCLUSIVE, 0 FAIL. All 34 candidate flashes passed identity
verification and all 34 app-only restores verified the qualified IQTEL2
radio-off image.

The 32 effective destination-base phases are covered once by +84…+115; +116
and +117 repeat the +84 and +85 phases at addresses 32 bytes later. All nine
timeouts ended at destination-address phase 28; no RX/TX descriptor error or
EXTMEM_REJECT status was recorded. Their offsets and global attempts are
+84/1753, +88/1754, +92/1755, +96/3511, +100/3496, +104/3513, +108/1751,
+112/1752, and +116/1753. Other offsets completed both guarded reset steps,
the internal canary, and the 5,920-operation mapped trial. A timeout remains
INCONCLUSIVE for mapped-copy integrity. The repeated destination phase is an
association in this instrumented experiment, not a causal finding: phase 28
also occurs elsewhere in successful operation sequences.

At +92, the summary fields report two reset API calls and a passing canary,
but the corresponding raw reset, hardware snapshot, and canary arrays contain
no records. The arm remains INCONCLUSIVE and both forms of evidence are kept
visible. The initial v4.19 +84 protocol attempt is separately preserved; the
image reported v4.19/CAPS, but its DSTSHIFT dispatch branch was inactive, so
no trial was recorded. That image was restored successfully and is excluded
from the 34-arm result. The corrected image fixes the v4.17–v4.19 version and
offset dispatch branches. No radio or RF operation was invoked.

### v4.19 selected reset-order comparison — S3-B — 2026-12-02

The selected TX→RX run tested +84/+85, +88/+89, +92/+93, +96/+97, +100/+101,
+104/+105, +108/+109, +112/+113, and +116/+117 on S3-B / COM27. It used the
same 251,216-byte image and fixed 1,191,345-byte destination allocation as the
RX→TX full sweep. The
[paired analysis receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.json)
and [table](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.md)
are reproducible with
[`compare_v419_reset_order_pairs.py`](../specimens/s3-psram-probe/compare_v419_reset_order_pairs.py).

All 18 selected dispositions match across reset order: nine offsets completed
the 1,099-copy baseline, both ordered reset steps, the internal canary, and
the 5,920-operation mapped epoch in each order; nine offsets remained
INCONCLUSIVE after a phase-28 DMA completion timeout. For each timeout pair,
the global attempt and destination address match across orders. Only +84 and
+116 validated against the registered signature in both orders; +88, +92,
+96, +100, +104, +108, and +112 remain unexpected INCONCLUSIVE timeouts even
though their address phase and paired address/attempt reproduce. The +92
RX→TX aggregate still reports reset/canary summary fields without corresponding
raw records; that telemetry mismatch is not reconciled by the TX→RX run.

Every TX→RX flash and app-only IQTEL2 restore passed, with radio-off verified
after all 18 arms. No RF command or radio initialization was used. This
selected sample shows no reset-order disposition reversal on S3-B; it does not
establish general reset-order independence, copy integrity for timed-out
arms, or a hardware cause. The planned S3-A full sweep was completed and is
recorded in the following section.

### v4.19 S3-A replication, selected four-way matrix and stride audit — 2026-12-02

The S3-A / COM16 RX→TX full sweep used the same 251,216-byte v4.19 image
(`28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787`) and
fixed +117-byte allocation reserve as S3-B. The
[validated S3-A summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-S3-A-RX-TX-summary.md)
and [JSON receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-S3-A-RX-TX-summary.json)
report 25 PASS, 9 INCONCLUSIVE, 0 FAIL, and 34 successful app-only IQTEL2
radio-off restores. The
[two-board comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-two-board-comparison.md)
matches the S3-A and S3-B RX→TX signatures at all 34 shifts.

S3-A's selected TX→RX run completed 18 arms with all 18 restores verified
radio off; the
[paired report](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-S3-A-reset-order-paired-comparison.md)
has nine PASS/PASS and nine INCONCLUSIVE/INCONCLUSIVE pairs against its own
RX→TX sweep. The
[selected four-way comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-selected-four-way-comparison.md)
then aligned 18 shifts across S3-A and S3-B in both RX→TX and TX→RX order:
72/72 arms match their per-shift outcome, timeout attempt/address/phase, and
recorded reset/canary signature; all 72 arms restored radio off. Only +84 and
+116 match the registered timeout signature in all four corresponding arms.
The +92 summary/raw reset/canary telemetry mismatch remains visible and
INCONCLUSIVE. No RF command or radio initialization was used.

The
[stride/alignment audit](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-stride-alignment-analysis.md)
is independently derived from the two full-sweep receipts with
[`analyze_v419_stride_alignment.py`](../specimens/s3-psram-probe/analyze_v419_stride_alignment.py).
Both boards have the same schedule: stride 1,084 bytes (28 mod 32, 0 mod 4),
baseline origin phase 24, and mapped-trial post-boundary slot rotation 3 from
operation 655. Every timeout base is divisible by four; every passing mapped
base is not. The baseline passes after 137 phase-28 starts, and the mapped
timeouts complete 81–302 earlier phase-28 starts before stalling. Passing
mapped epochs have zero phase-28 starts. Therefore v4.19 does not control
phase-28 visitation independently of mapped-base alignment.

The next profile is a single radio-off v4.20 image with fixed allocation and
runtime stride, base shift, and pre-boundary slot rotation. Size allocation
for the maximum 1,085-byte stride plus shift slack: its logical span is 1,098
bytes larger than the 1,084-byte profile, and trailing-guard checks must use
the selected logical endpoint. It will retain the trial-0 baseline and mapped
post-boundary rotation 3. Use a 1,085-byte stride to advance destination
phase by 29 modulo 32; test phase-28 targets at
operation 652 for base phases 12 and 15 (+84/+87), plus phase-31 controls that
move the phase-28 target to operation 653. Include 1,084-byte v4.19-equivalent
anchors in the same image. Keep timeout outcomes INCONCLUSIVE until mapped
integrity completes. The
[offline schedule plan](../evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md)
is generated by
[`plan_v420_stride_rotation_matrix.py`](../specimens/s3-psram-probe/plan_v420_stride_rotation_matrix.py)
and validates the four primary cells, matched phase histories, guard sizing,
and operation 650–654 address schedules before firmware implementation.

### v4.20 runtime stride/rotation matrix — S3-B — 2026-12-03

The preregistered six-cell matrix ran on S3-B / COM27 using one radio-off,
252,032-byte image (SHA-256
`75E8FF2A08A6A36FEFCE6C2FBD98F7A002868757C007B22910A07526DD40E6FE`), fixed
1,192,443-byte allocation, ESP-IDF commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f`, and RX→TX reset order. All six
candidate app installations and app-only IQTEL2 restorations passed with
radio-off status verified. The reproducible
[matrix summary](../evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation/v420-matrix-summary.md)
links every raw benchmark, UART, flash, and restore receipt.

The +84/1084/0 v4.19-equivalent anchor timed out at mapped operation 652,
slot 652, phase 28, address `0x3C0DD17C`; the mapped epoch did not complete,
so mapped-copy integrity is **INCONCLUSIVE**. The +87/1084/0 anchor and all
four 1085-byte stride cells completed 5,920 mapped operations with CRC
`1A4E76D8`, guards, and internal canary passing: aggregate **5 PASS, 1
INCONCLUSIVE, 0 FAIL**. The 1085-byte cells reached phase 28 at operation
652 or 653 and passed, so phase 28 alone does not explain this one timeout.
Stride, slot rotation, and absolute-address sequence changed together; this
matrix identifies no cause. Each tuple ran once, and the diagnostic
callbacks/register snapshots may affect timing. No RF operation was
performed.

Next, repeat the +84/1084/0 anchor in an interleaved order, then vary one of
stride, pre-boundary slot rotation, or base/address sequence at a time while
holding the others fixed. Preserve timeouts as INCONCLUSIVE unless mapped
integrity checks complete.

### v4.20 interleaved anchor/control repeatability — S3-B — 2026-12-03

The same image and reset order were run in ABBA order: +84/1084/0,
+87/1084/0, +87/1084/0, +84/1084/0. Both +84 anchors passed the 1,099-copy
baseline then timed out at mapped operation 652 / phase 28 / address
`0x3C0DD17C`; their mapped integrity remains **INCONCLUSIVE**. Both +87
controls passed the baseline and all 5,920 mapped operations with CRC
`1A4E76D8`, guards, and canary passing. Each app-only candidate install and
IQTEL2 radio-off restore passed; no RF command was issued.

The [repeatability report](../evidence/physical/auxiliary/s3-psram-copybench-v420-repeatability-20261203/v420-repeatability-summary.md)
is regenerated by
[`summarize_v420_repeatability.py`](../specimens/s3-psram-probe/summarize_v420_repeatability.py)
and validates all four run, flash, and restore receipts. Same-tuple outcomes
matched in both repetitions (2 PASS, 2 INCONCLUSIVE, 0 FAIL). This supports
repeatability of the selected contrast on S3-B under this instrumented
profile; +84 and +87 still differ in base phase/address, so it does not
identify a cause.

The one-factor v4.21 discriminator is complete. It held base shift and
1,084-byte stride fixed while varying pre-boundary slot rotation by eight.
Since `8 × 1084 = 8672` is divisible by 32, this shifted the address sequence
while preserving the phase history. Both +84 rotations timed out at operation
652, phase 28; both +87 rotations passed 5,920 operations with matching CRCs,
guards, and internal canary. The two rotation settings therefore had the same
observed disposition within each base-shift pair. This shows that the tested
8-slot address-sequence change alone did not change the outcome. It does not
establish that phase causes the +84/+87 contrast, and the one-run-per-cell
matrix does not estimate variability.

The [v4.21 receipt summary](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v421-phase-preserving-rotation-summary.md)
is generated by
[`summarize_v421_phase_preserving_rotation.py`](../specimens/s3-psram-probe/summarize_v421_phase_preserving_rotation.py).
It validates all four raw UART, benchmark, build, firmware, install, and
restoration records, including the exact timeout geometry and runtime map
acknowledgements. The
[offline schedule](../evidence/offline/s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.md)
contains the pre-registered tuples and expected phase/address calculations.
All tests were radio-off memory-copy experiments; there was no RF acquisition
or transmission. The +84 arms timed out before the first scheduled reset and
executed none; the +87 passing arms executed and verified both RX-then-TX
resets. Continue with a targeted failure-mechanism investigation using the
captured GDMA snapshots and pinned ESP-IDF implementation before choosing
another hardware matrix.

An offline comparison of five retained +84 operation-652 timeouts is available
in the [v4.20/v4.21 snapshot report](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-timeout-snapshot-comparison.md).
The exact GDMA snapshot fields match across the repeated v4.20 arms and both
v4.21 address rotations. The report preserves the post-timeout sampling limits
and identifies RX/TX descriptor-state skew without claiming a root cause.

The [RX cache-split geometry comparison](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-rx-cache-split-geometry.md)
derives the 32-byte cache-line head/body/tail segmentation from the pinned IDF
helper and the v4.21 build configuration. Phase 28 yields 4/1,024/24-byte
segments; phase 31 yields 1/1,024/27 bytes. Both PASS and INCONCLUSIVE cases
occur with phase-28 geometry, so segment lengths alone do not explain the
timeout. The next useful step is passive per-transaction logging of the
software-owned split pointers/lengths and link-list heads around operation 652;
the present firmware does not expose those values.

## v4.22 S3 transaction-geometry diagnostic — two-board replication — 2026-12-03

The passive GDMA transaction-geometry capture completed on S3-B / COM27 using
the radio-off v3.7-instrumented image. The image is 252,848 bytes, SHA-256
A0F1D818444579A716FD4EF2CB5A63494C29DBF211FA782A542C34F61FECE9F0; its
build receipt verifies PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY=1 in
compile_commands.json. The [instrumentation manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.7-manifest.json)
records the cumulative IDF patch and build identity, and the
[transaction-geometry journal](../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md)
summarizes the experiment.

#### First pair: S3-B / COM27

| Cell | Physical outcome | Captured pre-start geometry at attempt 1,752 | Copy integrity |
|---|---|---|---|
| +84 / 1084 / 0 | Timeout at operation 652, phase 28, 0x3C0DD17C | 1,052 B transfer; 32 B line; 1 TX / 1 RX node; 4 RX links; head/body/tail 4/1,024/24 B; RX/TX mount 0/0 | **INCONCLUSIVE** |
| +87 / 1084 / 0 | All 5,920 mapped operations passed; CRC 1A4E76D8 | 1,052 B transfer; 32 B line; 1 TX / 1 RX node; 4 RX links; head/body/tail 1/1,024/27 B; RX/TX mount 0/0 | **PASS** |

Both cells use the same source (0x3FCB0E50), stash (0x3FCEC4D4), and body
DMA/recovery address (0x3C0DD180). The capture is software-owned setup
metadata immediately before gdma_start(); no descriptor memory was read and
no new MMIO, status clear, or DMA write was added. Candidate installation
and app-only IQTEL2 restoration passed after each cell; both post-run SAFEINFO
responses showed radio off.

This is a direct measurement of transaction setup, not a cause test. The split
geometry differs between the tested destination addresses and the two
outcomes differ. Prior v4.20 phase-28 PASS cells at +84/1085 and +87/1085 were
predicted by the pinned helper to have the same split lengths; those older
captures did not record per-transaction geometry. Split length alone remains
insufficient as an explanation, and the +84 timeout remains INCONCLUSIVE for
mapped-copy integrity.

Two rejected attempts are retained. Attempt 1 was stopped by host
patch-manifest precedence before the benchmark; candidate install and restore
passed. Attempt 2 ran without the compile definition despite a receipt flag,
so its missing geometry was rejected by the host; it also restored
successfully. The verified build now checks the generated compile command
before writing its receipt. No RF was initialized or used.

- [Exact verified image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control-transaction-geometry-v3.7-verified.bin) · [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control-transaction-geometry-v3.7-verified.json)
- [+84 benchmark, UART, flash, and restore receipts](../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt03/v4.21.0-S3-B-shift84-stride1084-pre0-RX-TX)
- [+87 benchmark, UART, flash, and restore receipts](../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt03/v4.21.0-S3-B-shift87-stride1084-pre0-RX-TX)

#### Cross-board repeat: S3-A / COM16

The identical image and both runtime cells were then run on the independently
identified S3-A. The measured records match S3-B: +84 timed out at operation
652 with the same destination and 4/1,024/24-byte split; mapped-copy integrity
is **INCONCLUSIVE**. +87 passed all 5,920 mapped operations with CRC
`1A4E76D8` and the same 1/1,024/27-byte split. Both candidate flashes and
app-only IQTEL2 restores passed, and each post-run SAFEINFO showed radio off.

- [+84 S3-A benchmark, UART, flash, and restore receipts](../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt04/v4.21.0-S3-A-shift84-stride1084-pre0-RX-TX)
- [+87 S3-A benchmark, UART, flash, and restore receipts](../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt04/v4.21.0-S3-A-shift87-stride1084-pre0-RX-TX)

The +84 timeout / +87 pass pairing and corresponding split records now
replicate on both enrolled S3 boards. This makes a specimen-specific fault
less likely, but does not identify a cause: destination address, phase, and
split shape still covary. The subsequent same-image pass/timeout comparison
is recorded below.

## v4.20.1 same-image transaction-geometry comparison — 2026-12-03

One v4.20.1 geometry image ran on S3-B / COM27 for +84/1085/4 and +84/1084/0.
At global start attempt 1,752 both cells measured the same 1,052-byte transfer,
32-byte line, source/stash, one TX node, one RX node, four RX links, zero mount
errors, phase 28, and RX split 4/1,024/24 bytes. Their absolute destination
addresses differ by 4,992 bytes. The +84/1085/4 control completed all 5,920
mapped operations with CRC `1A4E76D8`, guards, and canary passing. The +84/1084/0
cell timed out at operation 652; integrity remains **INCONCLUSIVE**.

The timeout GDMA snapshot excluding geometry is field-for-field identical to
the retained v4.21 +84 timeout, and its geometry object matches exactly. The
pair demonstrates that split shape alone is insufficient to explain the
timeout. Stride, pre-boundary rotation, absolute destination, and prior phase
history still differ, so no root cause is isolated. Radio initialization was
absent; candidate flashing and IQTEL2 app-only restoration passed, and each
SAFEINFO check showed radio off.

- [Comparison report](../evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.md) · [machine-readable comparison](../evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.json)
- [Exact v4.20.1 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control.bin) · [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control.json)
- [PASS benchmark, UART, flash, and restoration receipts](../evidence/physical/auxiliary/s3-psram-copybench-v4201-transaction-geometry-v37-attempt04/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX)
- [Timeout benchmark, UART, flash, and restoration receipts](../evidence/physical/auxiliary/s3-psram-copybench-v4201-transaction-geometry-v37-attempt05/v4.20.1-S3-B-shift84-stride1084-pre0-RX-TX)

The pinned source trace is now recorded in the
[research journal](../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md). The
measured operation-652 geometry is identical in these same-image PASS and
timeout cells. The acknowledged application mapping projects different
operation-651 predecessors: `0x3C0DCD40` / 0/1,024/28 bytes for the timeout
tuple, and `0x3C0DE0BF` / 1/1,024/27 bytes for the passing tuple. These
operation-651 values are source-derived, not physically captured. The
[offline one-byte crossover plan](../evidence/offline/s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.md)
holds each measured operation-652 target fixed while moving its predecessor;
the predecessor split and inter-write gap also change, so the test cannot
isolate a particular cache or hardware cause.

The v4.23 fail-closed ACK protocol and verified-prefix host path are now
implemented and physically exercised on S3-B / COM27. The two 1084/rotation-0
predecessor-bias cells timed out at mapped operation 652 and remain
**INCONCLUSIVE** for copy integrity. The two 1085/rotation-4 cells passed and
CRC-checked 653 mapped operations through operation index 652; neither is a
full-epoch result. Candidate installations and app-only IQTEL2 restoration
passed in all four cells, with radio-off SAFEINFO after each.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v423-op651-prefix-crossover-comparison.md)
and [focused research journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md)
include the exact firmware hash, all physical receipts, transaction geometry,
three retained pre-DMA protocol failures, the host completion-classifier fix,
and the repeated PASS_PREFIX arm.

The next offline design holds operation-652 address, phase, and split fixed
while crossing stride and pre-rotation. The
[v4.24 plan](../evidence/offline/s3-psram-copybench-20261203-v424-op652-fixed-target-plan.md)
requires an enlarged destination allocation and an exact pre-DMA address
check. Build and qualify those guards before another physical arm; restore
IQTEL2 app-only and verify radio off after each run.

The v4.24 physical comparison is now complete. Its
[receipt-validated summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v424-op652-fixed-target-comparison.md)
and [generator](../specimens/s3-psram-probe/summarize_v424_op652_fixed_target.py)
validate all four S3-B / COM27 cells at fixed operation-652 destination
`0x3C0DE4FC`, phase 28, and RX split 4/1024/24. Both stride-1085 cells passed
the CRC-checked 653-operation prefix across rotations 0/4; both stride-1084
cells timed out at operation 652 and remain **INCONCLUSIVE** for copy integrity.
All arms restored the IQTEL2 baseline and verified radio off. The first stale
allocation-capacity attempt is recorded as a successful pre-DMA rejection,
with no mapped DMA started. The
[focused journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md) records the
interpretation and remaining confounds.

**v4.25 physical result:** the four-cell matched-predecessor experiment ran on
S3-B / COM27 at the fixed operation-651 and operation-652 destinations
`0x3C0DE0C0` and `0x3C0DE4FC`, with RX splits 0/1024/28 and 4/1024/24 and a
32-byte gap. Both stride-1085 cells passed the CRC-checked 653-operation
prefix across rotations 0/4; both stride-1084 cells timed out at operation 652
and remain **INCONCLUSIVE** for copy integrity. All four arms restored the
IQTEL2 image and verified radio off. The initial host validation error is
recorded as pre-DMA/no-copy-test and was restored. See the
[receipt-validated summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison.md),
[validator](../specimens/s3-psram-probe/summarize_v425_op651_matched_predecessor.py),
and [focused research journal](../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md).
The result follows the tested stride-associated earlier history even when the
immediate two-write destination geometry is matched; no low-level mechanism is
established. The same four-cell disposition replicated on S3-A / COM16 after a
read-only baseline preflight. See the [S3-A comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison-S3-A.md)
and [two-board receipt comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-s3-pair-replication.md).
Within each stride, pre-rotation 0/4 is canceled by the base adjustment needed
to keep op651 fixed, so these are two board replicates of two distinct address
schedules, not four distinct histories.

**v4.26 physical result:** grouped and alternating local address histories
both passed on S3-A / COM16 and S3-B / COM27. Operation 651 remained at
`0x3C0DE0C0` (RX split 0/1024/28); operation 652 remained at
`0x3C0DE4FC` (RX split 4/1024/24), with a 32-byte gap. The schedules differ
only at mapped operation indices 622–634. Each cell checked the 1,099-operation
baseline and 653 mapped operations through index 652 with CRC `76C6B656`; all
data, guard, RX-start, and descriptor error counts were zero. Candidate app
flashing, radio-off baseline preflight, IQTEL2 restore, and post-restore
radio-off verification passed in every cell. The 14/19 μs paired elapsed-time
deltas are single-run measurements and do not support a performance claim.
See the [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v426-op651-local-history-order-comparison.md),
[generator](../specimens/s3-psram-probe/summarize_v426_local_history_order.py),
and [local history plan](../evidence/offline/s3-psram-copybench-20261203-v426-local-history-order-plan.md).

The v4.26 prefix pass does not identify why the prior uniform 1,084-byte
history timed out. Relative to that map, v4.26 shifted the earlier mapped
addresses by eight bytes until its eight 1,085-byte increments caught up.
The [v4.27 physical comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.md)
now compares that grouped window at pitch steps 620–635 against the same
eight 1,085-byte pitches at steps 100–115. Both schedules passed on both S3
boards, with all four mapped CRCs `76C6B656`, zero data/canary/GDMA errors,
fixed operation-651/652 targets, and verified radio-off restores. The measured
late-minus-early timing differences (-265/-270 μs) are descriptive single-run
values. The
[validator](../specimens/s3-psram-probe/summarize_v427_history_window_relocation.py)
checks the exact build/restore hashes, board identity, live layout, host ACK,
CRC, guards, transaction geometry, and retained failed attempts. The
[v4.27 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.27.0-op651-history-window-relocation-v3.7-control.bin)
is SHA-256 `B4498E9727FC60DE9DE8BA63A7B35FE9699F80BB76826FFB62230363E08BC3F7`;
the [offline plan](../evidence/offline/s3-psram-copybench-20261203-v427-history-window-relocation-plan.md)
contains the independent address oracle.

The result does not isolate why v4.25's uniform 1,084-byte schedule timed out:
the two v4.27 maps both retain an eight-byte cumulative change but place its
history differently. The next bounded discriminator moves the 16-step window
to steps 0–15, preserving both fixed endpoints, to test whether a short initial
phase excursion is sufficient. The two failed S3-B attempts remain separately
classified in the comparison: a post-flash verifier exception after a verified
app write, then a no-DMA host-ack timeout; both restored the enrolled baseline.

**v4.28 head-window result:** two repetitions on each S3 board completed the
1,099-operation deterministic baseline with CRC `76505282`, then timed out at
mapped operation 652, destination `0x3C0DE4FC`, phase 28. The four timeout
records agree on 1,751 callbacks, zero semaphore-give failures, and a 5,000 ms
callback timeout. The candidate flash, radio-off preflight, and IQTEL2 restore
passed in all cells. No mapped-trial CRC or canary result was produced, so the
physical disposition remains **INCONCLUSIVE**. The
[receipt-validated four-run report](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v428-op651-head-pitch-window-comparison.md)
links every run, UART transcript, and restore; its
[generator](../specimens/s3-psram-probe/summarize_v428_head_pitch_window.py)
checks the exact firmware, board/port, live setup/layout, GO acknowledgment,
GDMA snapshot, and restoration receipts. The
[v4.28 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin)
has SHA-256 `8E1500B09B9DEE6ADED95732B8F06CAED746571C96FDD5E983BA35E4D42793CB`;
the [offline plan](../evidence/offline/s3-psram-copybench-20261203-v428-head-pitch-window-plan.md)
predicts the exact fixed targets and split geometry.

The head schedule differs from the passing v4.27 early and late address
histories at operations 9–115 and 9–635 respectively. This is a repeated
schedule-associated contrast, not a causal result: the firmware images differ,
and the v4.28 mapped attempt did not complete with an integrity receipt. The
original v4.28 raw run records also set `history_window_relocation_control`
true for head mode; the runner source now corrects this metadata for future
runs without modifying the captured receipts. The next experiment should put
head, early, and late schedule selection into one image and counterbalance
repeated cells on both boards.

**v4.29 same-image crossover:** all twelve cells passed the deterministic
1,099-operation baseline (CRC 76505282), candidate app verification, and
radio-off IQTEL2 restoration. Each of the early and late runtime histories
passed the bounded 653-copy prefix through operation 652 on both boards and
both repeats, with CRC 76C6B656 and intact prefix/trailing canaries. Each of
the four head-history cells timed out at operation 652, destination
0x3C0DE4FC / phase 28, after 1,751 callbacks and zero semaphore-give failures;
the repeated GDMA snapshots had no abnormal RX EOF, descriptor error, or
start failure. No mapped head trial or integrity result exists. The overall
disposition is **INCONCLUSIVE** despite the repeated same-image association.
In all four head cells, UART also records the firmware fail-safe software
restart after FAIL and then a radio-off SAFEINFO response; the baseline restore
passed afterward. The firmware restarts when DMA may still own buffers rather
than freeing them under an active transaction.
The [twelve-cell report](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-window-comparison.md)
links every run, UART transcript, and restore; its
[summarizer](../specimens/s3-psram-probe/summarize_v429_runtime_history_window.py)
checks the exact image, board/port, runtime mode, live map, GO acknowledgment,
prefix CRC/canaries, timeout signature, and restoration. The
[v4.29 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.29.0-op651-runtime-history-window-crossover-v3.7-control.bin)
has SHA-256 F3ABD7102EB3262D77D9CA9CE716D89B76B9D4DEE8ED050B3C1F7102498EAD09.
The one-image comparison removes firmware image identity as the main
v4.27/v4.28 contrast, but does not prove a causal mechanism. Only operations
0–652 were qualified; no radio was initialized and no RF behavior was tested.
The [terminal trace analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-trace-analysis.md)
shows that head remained in MCP_FSM_RUN with a current mounted transaction,
RX pending raw status 0x21, and no descriptor errors. Successful early/late
snapshots ended in MCP_FSM_IDLE. The 259 mount-result value in completed
snapshots is an ESP_ERR_INVALID_STATE absence sentinel, not a mount failure.
All three older snapshot slots were invalid in every cell because their
capture points (attempts 1755, 1757, and 2854) follow the bounded prefix's last
attempt, 1752.

## S3 v4.30 attempt-1752 pre-start register crossover — INCONCLUSIVE mechanism — 2026-12-03

The radio-off v4.30 image ran the same counterbalanced head/early/late
operation-651 history crossover twice on each S3 board. All twelve
1,099-operation baseline checks passed with CRC 76505282; all early and late
cells passed the bounded mapped prefix through operation 652 with CRC
76C6B656; all four head cells timed out at operation 652 and remain
INCONCLUSIVE for copy integrity because no mapped trial CRC or canary result
exists. Every cell passed candidate verification, radio-off preflight, and
IQTEL2 baseline restoration.

The new read-only snapshot immediately before start attempt 1752 was
identical in all twelve cells. The driver FSM was 3, RX/TX raw interrupt
status 0/9, masked status 0/0, FIFO status 0x0F00003A / 0x0780002A, both
link FSMs parked, and both transaction mount results zero. All sampled
registers and descriptor addresses had the same values across S3-A / COM16,
S3-B / COM27, and head/early/late histories. This rules out a measured
pre-start register-state difference in the captured fields as the explanation
for the repeated head-vs-early/late disposition contrast. The snapshot does
not establish what changes after start, prove causality, or identify a
GDMA/PSRAM/cache/silicon mechanism. Only operations 0–652 were exercised;
radio initialization was absent.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-comparison.md)
links the exact firmware and build receipt, preregistration, twelve per-cell
UART/run/restore receipts, and snapshot fields. The
[strict summarizer](../specimens/s3-psram-probe/summarize_v430_runtime_history_prestart_1752.py)
recomputes the result. The first deployment attempt is retained as
PREFLIGHT_BLOCKED_NO_WRITE: a helper CLI profile-registration defect rejected
the candidate before opening a serial port; no device access or write occurred.
The corrected retry used separate retry1 evidence roots.

**Next:** add a read-only snapshot immediately after the RX and TX gdma_start()
calls return for attempt 1752. Preserve the pre-start snapshot and the same
runtime history selector, target, layout checks, prefix classification, and
radio-off restore process.

## S3 v4.31 attempt-1752 post-start register crossover — INCONCLUSIVE mechanism — 2026-12-03

The exact radio-off v4.31 image retained the pre-start snapshot and captured
the same register set immediately after both RX and TX `gdma_start()` calls
returned for attempt 1752. The image SHA-256 is
`ED33BC50DC66F8E3266DFB8F0B92A186C32051B0FEBDF37227DA7E4894310490`;
the build receipt SHA-256 is
`429FC9EA9FEF8575FCB8D90DAF469C8728C0D146F62686A234007154C0909A43`.
Radio initialization is absent.

All twelve counterbalanced cells passed candidate verification, radio-off
preflight, and IQTEL2 restoration. Early and late each passed all four bounded
prefixes through operation 652 with CRC `76C6B656`. All four head cells timed
out at operation 652 and remain INCONCLUSIVE for mapped-copy integrity because
there is no mapped trial CRC or canary result. All twelve pre-start register
snapshots match.

After both start calls, both return codes were zero. The sampled FSM, interrupt
state, TX FIFO status, descriptor addresses, and parked flags matched across
history modes. The RX FIFO status did not: head history consistently measured
20 L1 FIFO bytes with full=0, while early/late consistently measured 24 bytes
with full=1. This decode uses the ESP32-S3 GDMA register definitions in pinned
ESP-IDF v5.5.5 `components/soc/esp32s3/register/soc/gdma_reg.h`: L1 byte count
is bits [11:6], full is bit 0, and empty is bit 1. The sampled association
locates a state difference after submission but does not establish that FIFO
occupancy caused the later timeout.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry2-comparison.md)
contains the twelve per-cell run, UART, flash, restore, and session receipts.
The [strict summarizer](../specimens/s3-psram-probe/summarize_v431_runtime_history_poststart_1752.py)
revalidates them and decodes the FIFO fields. The first deployment attempt is
retained as `PREFLIGHT_BLOCKED_NO_WRITE`: the flash helper CLI omitted v4.31
from its choices and stopped before serial/device access. The corrected run
uses separate retry2 evidence roots.

**Next:** sample only RX `INFIFO_STATUS` immediately after the RX start call
and before the TX start call, then retain the existing after-both snapshot.
This should localize when the head versus early/late FIFO state appears. The
extra register read may perturb asynchronous timing, so compare the full
counterbalanced schedule and keep the result scoped to this instrumented
prefix.

## S3 v4.32 attempt-1752 pre-TX RX FIFO crossover — INCONCLUSIVE mechanism — 2026-12-03

The exact radio-off v4.32 image (SHA-256 `9CB82C6344097D27E6F4F75253713479F7D0851ADB8F429BC11115B504555189`; build receipt SHA-256 `6DE473069FB117ACDAAD3F7D28F37D5B1A52BF3BA733D136F6D532B6641E0781`) retained the v4.30 pre-start and v4.31 after-both snapshots and added one read of RX `INFIFO_STATUS` immediately after RX `gdma_start()` returned and before TX `gdma_start()` was called. Radio initialization was absent.

All twelve counterbalanced cells on S3-A/COM16 and S3-B/COM27 passed candidate identity, radio-off preflight, and IQTEL2 restoration. Early/late each passed all four bounded prefixes with CRC `76C6B656`; all four head cells timed out at operation 652 and remain INCONCLUSIVE because no mapped CRC/canary result exists. Every pre-start and pre-TX sample was identical: RX L1 FIFO 0 bytes, full=0, empty=1; RX start returned zero. After both starts, head read 20 bytes/full=0 and early/late 24 bytes/full=1.

The v4.32 register value therefore does not distinguish the histories before TX start; the difference is visible by the after-both sample. This brackets the state association to the interval containing TX start, but does not establish causality. The one added MMIO read may itself perturb asynchronous timing. See the [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-retry1-comparison.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v432_pretx_rx_fifo_1752.py), [offline plan](../evidence/offline/s3-psram-copybench-20261203-v432-pretx-rx-fifo-1752-plan.md), [image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.json).

The first deployment attempt is retained as `PREFLIGHT_BLOCKED_NO_WRITE`: the host helper omitted v4.32 from argparse choices and stopped before serial or device access. The corrected retry added the CLI choice and a regression test. This next capture was completed in v4.33.

## S3 v4.33 attempt-1752 TX-start RX FIFO crossover — INCONCLUSIVE mechanism — 2026-12-03

The exact radio-off v4.33 image (SHA-256 `1CAF410F6F2E6B09E598C147F39F0EB882F6833EB28CC82A23AE02A3E9A6CF24`; build receipt SHA-256 `30ABA9867A5AFF50FE2BF9B462F22CF69B12C617530E7919F45474F69EE6785B`) retained the v4.30 pre-start, v4.32 pre-TX, and after-both samples. It added one read of the paired RX `INFIFO_STATUS` immediately after the TX hardware start request inside `gdma_start_with_rx_fifo_status()`, before the TX channel critical section exits. Radio initialization is absent.

All twelve counterbalanced cells on S3-A/COM16 and S3-B/COM27 passed candidate identity, radio-off preflight, and IQTEL2 restoration. Early and late histories each passed all four bounded prefixes with CRC `76C6B656`; all four head-history cells timed out at operation 652 and remain INCONCLUSIVE for mapped-copy integrity because no mapped CRC/canary result exists. Every pre-start and pre-TX sample was RX L1 FIFO 0 bytes, full=0, empty=1. The inside-TX-start sample was 24 bytes/full in all twelve cells. At the later after-both sample, head was 20 bytes/not-full in all four cells, while early/late remained 24 bytes/full in all eight.

The first observed history separation is therefore between the inside-TX-start read and the after-both snapshot. This is a temporal bracket, not causal evidence: the FIFO can advance after the TX start request, and the added MMIO read may perturb timing. No radio initialization or RF operation occurred. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-comparison.md) (Markdown SHA-256 `BB3B0AEAB7C057A4229A4EF75A834A39081FFE85B05F29F418191817F702F876`; JSON SHA-256 `83F4821CD8AD9101493DF7A586F62E2C302A15805F3AED596E476E1CB89B96CD`) links all twelve run receipts. The [strict summarizer](../specimens/s3-psram-probe/summarize_v433_tx_start_rx_fifo_1752.py), [offline plan](../evidence/offline/s3-psram-copybench-20261203-v433-tx-start-rx-fifo-1752-plan.md), [image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.json) preserve implementation identity.

**Next discriminator:** capture RX `INFIFO_STATUS` immediately after the TX channel critical section exits, but before the instrumented start function returns. Compare that stage with the existing inside-lock and after-both samples. This can separate state visible at unlock from state first visible later in the RX EOF callback interval; it remains temporal evidence only.

## ESP32-S3 v4.34 post-unlock RX FIFO capture — 2026-12-03

The radio-off v4.34 image adds a third attempt-1752 RX `INFIFO_STATUS` sample immediately after the TX channel critical section exits. Image SHA-256 is `40AE75D5E37B25A88F1FAE97C9B553822FF2294C7547DF12AD5E1A59FB2AFFF4`; build receipt SHA-256 is `E14F8CDD83DDC810E48F79DC1631F1E22DB0A7B0A6ABCFE33FD38A3108E8B682`. It was built against pinned ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.12 patch SHA-256 `61D9ED703A5DE74EFE02B1601F0ED74788989A662E7C6B6976E24DAB22643414`; radio initialization is absent.

Two setup-only attempts caught the v4.34 live mapped base at `0x3c041c24` on both boards, 65,536 bytes above v4.33's `0x3c031c24`. The host rejected the old fixed operation-652 target before sending GO; neither attempt ran DMA, and each radio-off baseline restore passed. The v4.34 pair was then preregistered at operation 651 `0x3c0ee0c0` and operation 652 `0x3c0ee4fc`, preserving RX splits 0/1024/28 and 4/1024/24, respectively, with a 32-byte gap.

Across the twelve counterbalanced cells on S3-A/COM16 and S3-B/COM27, all early/late histories passed four bounded prefixes each with CRC `76C6B656`; all four head cells timed out on operation 652 after 1,751 mapped callbacks and remain **INCONCLUSIVE** because no mapped CRC/canary result exists. Stage 2 (inside TX start) and stage 3 (immediately after TX unlock) were 24 bytes/full in all twelve cells. Stage 4 (after both start calls returned) was 20 bytes/not-full for head and 24 bytes/full for early/late. The first observed history separation is therefore between stages 3 and 4. This is temporal localization only; asynchronous progress and instrumentation perturbation prevent causal attribution.

All twelve final candidate flashes and radio-off IQTEL2 restores passed; the two setup-only candidate images were also restored and verified. No RF receive or transmit occurred. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison.md) has JSON SHA-256 `17B2C9EDA1960E53F07E17B4A648174BA5BC048FF11E4EC9898F692AE33FF88B` and Markdown SHA-256 `8D3668AA4EFECBD2C90104717090EE5FBC3C2B36D64E981CE35A86CAA4B87011`. See the [strict summarizer](../specimens/s3-psram-probe/summarize_v434_tx_unlock_rx_fifo_1752.py), [rebased plan](../evidence/offline/s3-psram-copybench-20261203-v434-tx-unlock-rx-fifo-1752-rebased-target-plan.md), [v4.34 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.json).

## ESP32-S3 v4.35 caller-return RX FIFO capture — 2026-12-03

The exact radio-off v4.35 image (263,680 bytes; SHA-256 `67E2C503CEC7E703130FAF057D2CDED338F375EE4425B4C15DF7FB7DA00D0016`) retains the v4.33 inside-TX-start and v4.34 post-unlock reads, adds stage 4 immediately after the staged TX-start helper returns, and retains stage 5 after both start calls. The build receipt SHA-256 is `0BC6AFEBB7F50A8D1808EAB85CEE9AB2F0A5E447F17A55136AC2D7975C583FDC`; cumulative v3.13 patch SHA-256 is `CFA37CA73699C990DAE01B6749E6D6C9D54799D71B36D3DAD42C52EB3E9C8332`. ESP-IDF base is `b774170ff46c393eeb5e495ea37936038d3f4f4f`, PSRAM is quad at 40 MHz, and radio initialization is absent.

Setup-only calibration on S3-A/COM16 and S3-B/COM27 matched mapped base `0x3c041c24`, operation 651 `0x3c0ee0c0`, operation 652 `0x3c0ee4fc`, RX splits 0/1024/28 and 4/1024/24, and a 32-byte gap. Each calibration withheld GO and ran zero DMA trials. The [calibration comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-target-calibration.md) has JSON SHA-256 `3D2946FD8249DECA5B89AEAF9DC4033D404C540CE62665712F854B1262837219` and Markdown SHA-256 `0F1D43274078BEC71B0DBC3096A5C45D67B45911C95A1F12BF709B3C6A97FA3F`.

The paired twelve-cell [capture comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-comparison.md) has JSON SHA-256 `FF507F45B1BE885946C9BAD4D62101A4F0DB81656430E9B9234FB757DAFED083` and Markdown SHA-256 `00EDFFBBF2A123A91B49A5FEB9FCD93242B4292E0F0C353C1E3B3CA7C57D6725`. Stage 2 and 3 were 24 bytes/full across all cells. Stage 4 immediately after helper return and stage 5 after both start calls were 20 bytes/not-full for head, 24 bytes/full for early/late. Early/late passed all eight mapped prefixes through operation 652 with CRC `76C6B656`, zero data errors, and intact canaries. Head timed out at operation 652 in all four cells after 1,751 callbacks and remains INCONCLUSIVE because no mapped CRC/canary result exists. All 12 candidate flashes and radio-off baseline restores passed. No RF operation occurred. The new observation narrows timing from stage 3 to stage 4 but does not establish causality.

The [strict summarizer](../specimens/s3-psram-probe/summarize_v435_tx_return_rx_fifo_1752.py), [preregistered plan](../evidence/offline/s3-psram-copybench-20261203-v435-tx-return-rx-fifo-1752-plan.md), [v4.35 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.json) preserve implementation identity.

## ESP32-S3 v4.36 pre-return RX FIFO capture — 2026-12-03

The exact radio-off v4.36 image is 264,144 bytes with SHA-256 `DC492597E96D83EF69264504231F71A249E036149880DBF5FAC4188D382728D5`; its build receipt SHA-256 is `8C69038119E86CEFF1CFF94181D66CD1F2562B95777CB1F37B2F86C314352405`. It uses pinned ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.14 patch SHA-256 `45184C9498B57DC97F6BDB026B9F090E7F5978C9DCC084D77339C4078A0D5B87`, quad PSRAM at 40 MHz, and no radio initialization. Stage 4 is one RX `INFIFO_STATUS` read immediately before the staged TX-start helper returns. Stages 5 and 6 are the caller-return and after-both snapshots.

Setup-only calibration passed on S3-A/COM16 and S3-B/COM27: mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, RX splits `[0,1024,28]` / `[4,1024,24]`, 32-byte gap, and 1,197,432-byte destination allocation. Both setup-only runs withheld GO and ran zero DMA trials, then restored the radio-off IQTEL2 baseline.

The counterbalanced twelve-cell run returned 8 `PASS_PREFIX` and 4 `INCONCLUSIVE` head-history timeouts. Stage 2 was 24 bytes/full in every cell. At stage 3 after TX unlock, head measured 20 bytes/not-full in all four cells; early/late stayed 24 bytes/full in all eight. Stages 4–6 retained that split. Thus the new stage-4 observation did not narrow the interval in this build. The strict cross-build comparison finds v4.35/v4.36 match at stage 2, caller-return, and after-both for all cells; the four head cells differ at stage 3. Since firmware differs between builds, the stage-3 shift cannot be attributed to the new read alone.

All eight early/late prefixes completed 653 mapped operations with CRC `76C6B656`, zero data errors, and intact canaries. All four head cells timed out at operation 652 after 1,751 callbacks; they produced no mapped CRC or canary result, so copy integrity is **INCONCLUSIVE**. All twelve candidate flashes and radio-off IQTEL2 restores passed. No RF receive or transmit occurred.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v436-runtime-history-tx-pre-return-rx-fifo-1752-confirmed-target-comparison.md) has JSON SHA-256 `7D25C7CAB04AF7B3FEDA8D6197B17FAE2AB8114DD54B0C55552BEA5DA5D0435E` and Markdown SHA-256 `68F4B725E89B6FAB031E4DB34209DEFDFEDE4F5A4A5FB09E39B860D22CE5FC26`. The [strict summarizer](../specimens/s3-psram-probe/summarize_v436_tx_pre_return_rx_fifo_1752.py), [calibrated plan](../evidence/offline/s3-psram-copybench-20261203-v436-tx-pre-return-rx-fifo-1752-plan.md), [candidate image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.bin), [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.json), and [v3.14 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.14-tx-pre-return-rx-fifo-1752-manifest.json) preserve implementation identity and per-cell evidence.

The initial host preflight is retained as `PREFLIGHT_BLOCKED_NO_WRITE`: the flash utility did not yet register v4.36 and stopped before a flash attempt. After registering the capability profile and exact inherited CAPS checks, setup-only calibration and the twelve-cell run passed. The wrapper now emits the v4.36-specific session-summary schema; the original per-cell runner receipts already carried the correct v4.36 schema and were strictly validated.

## ESP32-S3 v4.37 pre-unlock RX FIFO capture — 2026-12-03

The radio-off v4.37 image is 264,640 bytes with SHA-256 `CC11C2CE47280092123DA7285946F8B0D3445B395F4E921E4BF477D5CAFEF4A2`; its build receipt SHA-256 is `9636F75DF648F6F16A96C3668524559665EB8B91A9BF30B1CC3C4BD955B5D3A5`. It uses ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.15 patch SHA-256 `F9ABA3BAE4055E7A8C481FAF582D7543F1452609C55025CB00F30E1B1995DA6B`, quad PSRAM at 40 MHz, and no radio initialization. The new attempt-1752 RX `INFIFO_STATUS` read is immediately before TX lock exit and extends the critical section.

Fresh setup-only calibration passed on both boards at mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, RX splits `[0,1024,28]` / `[4,1024,24]`, 32-byte gap, and 1,197,432-byte allocation. It withheld GO and started zero DMA trials. In the twelve counterbalanced capture cells, the first head-versus-early/late FIFO-state difference was at stage 4 (post-unlock), not the newly added stage 3 (pre-unlock): all stage-3 samples were 24 bytes/full; stage 4 was 20 bytes/not-full for head and 24 bytes/full for early/late.

Eight early/late mapped prefixes passed with CRC `76C6B656`, zero data errors, and intact canaries. Four head cells timed out at operation 652 after 1,751 callbacks; they produced no mapped CRC/canary result and remain INCONCLUSIVE for copy integrity. All twelve candidate flashes and radio-off IQTEL2 restores passed. No RF operation occurred. Existing stage signatures matched v4.36 at corresponding stages, but the additional read is a timing perturbation and these measurements do not establish causality.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison.md) has JSON SHA-256 `8E222327C5E88C4D4C10F73C9E4D42BF3FDE79B63BC2B17BFE7A66EB477E9497` and Markdown SHA-256 `3EDDA7744E30EF7D028B4985199FC4E51F0B8A701E13DDDC537AB315201AC994`. The [strict summarizer](../specimens/s3-psram-probe/summarize_v437_tx_pre_unlock_rx_fifo_1752.py), [focused regression test](../tests/test_s3_psram_v437_tx_pre_unlock_rx_fifo.py), [preregistered plan](../evidence/offline/s3-psram-copybench-20261203-v437-tx-pre-unlock-rx-fifo-1752-plan.md), [firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin), and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.json) retain source, build, and per-cell evidence.

The proposed same-image read-enabled/read-disabled observer control was completed in v4.38 below.

## ESP32-S3 v4.38 pre-unlock observer A/B — 2026-12-03

The v4.38 radio-off image is 265,632 bytes with SHA-256 `009BB18E86ACA1B2F17FE36798B72378B0CAEE054E5C6D624E54889700F144F8`; the build receipt SHA-256 is `C028AFB5B4A93D326AD6D4B65CDA19133B9A4F0D89B20D594AD0B5C8F0772118`. It uses ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.16 patch SHA-256 `C6961574466893FF29907B6A1CCA891552DC8E8FFF499A8F784A202E1ADDEC45`, quad PSRAM at 40 MHz, and no radio initialization. The stage-3 pre-unlock RX FIFO read is independently controlled by an idle-only runtime setting, disabled by default.

Fresh setup-only calibration passed on S3-A/COM16 and S3-B/COM27 before DMA. Both confirmed mapped base `0x3c041c24`, operation 651/652 at `0x3c0ee0c0` / `0x3c0ee4fc`, splits `[0,1024,28]` / `[4,1024,24]`, a 32-byte gap, 653 operations, and 1,197,432-byte allocation. Calibration withheld GO and ran zero DMA trials.

The 24-cell same-image capture used two repeats for each of three history windows and observer states on both boards. Sixteen early/late cells passed 653 mapped operations with CRC `76C6B656`, zero data errors, and intact canaries. Eight head cells timed out at operation 652 after 1,751 callbacks; they have no mapped CRC/canary result and remain **INCONCLUSIVE** for copy integrity. All 24 candidate flashes and radio-off IQTEL2 restores passed.

The enabled stage-3 read was valid in all 12 enabled cells and decoded to 24 bytes/full/non-empty. The disabled arm left stage 3 unread in all 12 cells. At retained stages 2 and 4–7, raw RX FIFO values, stage indices, and attempt indices matched between the two arms in all twelve paired comparisons. Copy disposition also matched in all twelve pairs. Across history, stage 4 read 20 bytes/not-full for head and 24 bytes/full for early/late. In the full stage-7 snapshot, raw RX `INFIFO_STATUS` was the only field that differed between head and early/late across all 16 board/repeat/observer comparisons; sampled FSM, interrupt, EOF descriptor, prefetch, parked, TX FIFO, and external-memory-rejection fields matched. The reported link-head fields are software link-list bases, not hardware progress cursors. Attempt-level timeout receipts show 1,752 starts, 1,751 RX/TX EOFs, and zero start or descriptor errors. This same-image A/B found no observer effect at retained samples or outcome; it does not exclude unobserved descriptor progress, timing changes between reads, or establish the DMA failure mechanism.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-confirmed-target-comparison.md) has JSON SHA-256 `2262293A3A608E749F8C8DF35BB5509F054F4D3454F18F23642A24BFCA134C53` and Markdown SHA-256 `6AE3A5BE11C6705CBD79DF7C7243A0ED99B24AC1A6CAB727520860840A403BB7`. The [strict summarizer](../specimens/s3-psram-probe/summarize_v438_tx_pre_unlock_observer_ab_1752.py), [focused regression test](../tests/test_s3_psram_v438_observer_ab_summary.py), [preregistered plan](../evidence/offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan.md), [firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.bin), [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.json), and [v3.16 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json) retain implementation identity and all per-cell receipts. No RF receive or transmit occurred.

## ESP32-S3 v4.39 descriptor capture — 2026-12-03

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-confirmed-target-comparison.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v439_descriptor_ownership_1752.py), [focused receipt test](../tests/test_s3_psram_v439_descriptor_ownership_summary.py), [preregistered plan](../evidence/offline/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-plan.md), and [v4.39 build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.39.0-descriptor-ownership-1752-v3.17-control.json) record the complete two-board, 12-cell capture. The v4.39 image SHA-256 is `AFE712D6BC0B2A1AAAA01FD8F12307B0F8602D2438B73275EEF668DB726392D8`; all cells restored the enrolled IQTEL2 baseline and verified radio off.

Eight early/late cells passed the 653-operation mapped prefix with CRC `76C6B656`, zero data errors, and intact guards/canaries. Four head-history cells timed out at operation 652 after 1,751 RX/TX EOF callbacks from 1,752 starts; mapped-copy integrity remains **INCONCLUSIVE** in those cells. No RF receive or transmit occurred.

The pinned ESP-IDF v5.5.5 `dma_types.h` descriptor layout (SHA-256 `29513EB49717FDA37F0693DDDCC958BB156CE16D1808FE129895F67D5445BCBF`) decodes owner bit 31 as CPU=0/DMA=1 and `suc_eof` bit 30. The completed captures show CPU-owned RX/TX descriptors and RX success EOF; active head-timeout captures show RX descriptor 0 CPU-owned, RX descriptors 1–2 and TX still DMA-owned, with RX tail success-EOF clear. The repeated descriptor addresses/buffers/links match across boards and history windows. This explains the observed completion-state distinction, not the cause of the timeout: active task-context reads are not frozen or atomic.

The recommended v4.39 state-register snapshot was implemented and qualified in the v4.40.1 evidence below.

## ESP32-S3 v4.40.1 attempt-1752 state-register capture — 2026-12-04

The v4.40.1 radio-off image (`D9B8EEF6E732D2004A89DD23A1294C78CD88B0E7FC725F8FAF1072847E6FE737`, 266,544 bytes) adds the raw RX `IN_STATE` and TX `OUT_STATE` channel words to the v4.39 descriptor snapshot. It was built with pinned ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the v3.18 state-register patch. The build receipt SHA-256 is `C73DFA09EBD7C2489E6BCB8F8B625824FEF53EE83DA2CB32CEB16A07C436209C`; radio initialization is absent.

Fresh radio-off setup-only calibration passed on S3-A/COM16 and S3-B/COM27 before DMA. Each calibration verified the registered operation 651/652 target, mapped base, RX split/gap geometry, 653 operations, and 1,197,432-byte destination allocation; zero DMA trials ran. The 12-cell capture then produced eight `PASS_PREFIX` early/late cells and four `INCONCLUSIVE` head-history timeouts at operation 652. The passing prefixes had CRC32 `76C6B656`. All 12 candidate flash identities and IQTEL2 restores passed, with radio off verified after every cell. Radio initialization was absent, and no RF receive or transmit occurred.

For every cell, the documented low 18 bits matched the corresponding RX/TX descriptor address in the captured inventory: RX `0x2CB28`, TX `0x2CAE8`. The raw words separated by result in all 12 observations: the four head timeouts retained RX `0x002ECB28` and TX `0x0022CAE8`; the eight completed prefixes retained RX `0x0002CB28` and TX `0x0002CAE8`. In the pinned GDMA register definition, bits 19:18 and 22:20 are reserved. They remain uninterpreted; their association with the timeout outcome does not identify a GDMA state or establish causality. These are task-context reads and do not freeze GDMA.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v440-state-registers-1752-confirmed-target-comparison.md) has JSON SHA-256 `5A9DF44EC52B42532361626751C28943842A0ABF33869BD28B0312D47880D017` and Markdown SHA-256 `E7E25186418228585F7369BF05894A3D97C8898A7CA6A89ED5277403DE1E12EF`. The [strict summarizer](../specimens/s3-psram-probe/summarize_v440_state_registers_1752.py), [focused tests](../tests/test_s3_psram_v440_state_registers.py), [preregistered plan](../evidence/offline/s3-psram-copybench-20261203-v440-state-registers-1752-plan.md), [image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.40.1-state-registers-1752-compact-caps-v3.18-control.bin), [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.1-state-registers-1752-compact-caps-v3.18-control.json), and [v3.18 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.18-state-registers-1752-manifest.json) retain source identity and per-cell evidence.

**Next:** measure whether the raw state words and captured descriptor ownership persist or change after the head timeout. Use bounded repeated task-context snapshots at declared delays, with the attempt-1752 start/ISR path unchanged, paired head and early/late controls on both boards. Retain reserved bits raw and classify any additional timeout as **INCONCLUSIVE** for copy integrity.

## ESP32-S3 v4.40.4 post-result state-only capture — 2026-12-04

The radio-off [v4.40.4 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin) has SHA-256 `53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json) has SHA-256 `A4095ADEE41BB3A0CBAA144EF97218A3EB4DF811609FA93F428B98CBB84545D5`. It pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`; radio initialization is absent.

All 12 counterbalanced cells on S3-A/COM16 and S3-B/COM27 passed candidate identity and restored the enrolled IQTEL2 baseline with radio off. The eight early/late cells completed both bounded copy trials (16 trials total) through operation 652; the four head cells each completed one valid first trial, then timed out in the next trial at operation 652 (`0x3c0ee4fc`) after 1,751 of 1,752 expected callbacks. All 20 completed trials passed CRC, data-error and guard checks. The four second-trial timeouts remain **INCONCLUSIVE** for that operation's copy integrity. No RF operation occurred.

The compact post-result path produced 48/48 valid samples at requested 0, 10, 100 and 1000 ms, with all actual times at or after their requested deadlines. At 1000 ms, all four head timeouts retained raw RX/TX words `0x002ECB28` / `0x0022CAE8`; all eight completed cells retained `0x0002CB28` / `0x0002CAE8`. In every cell the decoded low18 address was RX `0x2CB28`, TX `0x2CAE8`. The pinned register definition marks the raw upper fields reserved, so this is only a result-correlated raw observation, not a decoded GDMA state or causal explanation. It does not freeze GDMA.

The [receipt-validated capture comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison.md) is retained unchanged. The [expanded derived analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison-detail.md) includes per-trial rates and terminal timeout fields; its JSON SHA-256 is `6B9C9631CCF33CA3E0ECBDB30279C4DBE5AAF373ECBAD0DE372E17D1B7D53380`. The plan records the 12-cell capture as complete with mixed disposition. The focused v4.40 tests pass 16/16.

## ESP32-S3 v4.41.0 delayed descriptor capture — 2026-12-04

The radio-off [v4.41.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin) is 267,664 bytes, SHA-256 `AD5477D62CE70C5D66981E08F12CA448BA197F66634F095F1843A07AA723700E`. The [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.json) is SHA-256 `9855C5EED654D947EC410393B751B28F0A83C23C3F66EDDAC2149759E3822E48`. It pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA instrumentation patch SHA-256 `3FDC37CFCF049DFDD0959A97E644DFB9CA265863796F9C2BA4CC4437ED94D63B`; radio initialization is absent.

Fresh setup-only calibration passed on S3-A/COM16 and S3-B/COM27 before DMA: the exact candidate identity, target geometry, radio-off behavior, all four delayed descriptor records, zero setup DMA trials, and IQTEL2 restoration were verified. The [12-cell comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison.md) completed with **8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`**. All 20 completed copies passed CRC, guards, and data-error checks. The four head-window cells each timed out on the second copy at operation 652 (`0x3c0ee4fc`) with 1,751/1,752 callbacks; their copy integrity remains **INCONCLUSIVE**. All twelve cells restored the IQTEL2 baseline and verified radio off. No RF receive or transmit occurred.

Measured completed-copy throughput ranged from 1,606,937 to 6,069,759 bytes/s, with a median of 6,068,803.5 bytes/s. These are short-copy rates from this instrumented profile, not a sustained PSRAM bandwidth qualification.

The descriptor-aware [expanded analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison-descriptor-analysis-v2.md) validates 48 ordered 0/10/100/1000 ms post-result samples. Across these, 32 completed-operation-652 snapshots were valid and 16 driver-current snapshots were valid and marked as the attempt-1752 transaction. All 96 valid RX/TX descriptor-list observations were non-truncated, returned zero capture errors, and had matching two-pass comparisons. Completed cells repeated RX control words `0x00004004 / 0x00400400 / 0x40018018 / 0x00000000` and TX `0x4041C41C`. Head timeouts repeated RX `0x00004004 / 0x80400400 / 0x80018018 / 0x00000000` and TX `0xC041C41C`. Under the pinned descriptor layout, owner bit 31 decodes to CPU/DMA and `suc_eof` is bit 30. This reproduces the completion-versus-driver-current distinction across both boards and all four delays; the delayed task-context observations do not freeze GDMA or establish the cause of timeout.


## ESP32-S3 v4.42.0 strict-idle RX-reset capture — 2026-12-04

The radio-off [v4.42.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.bin) is 268,208 bytes with SHA-256 `2486B09FF2588BCA0DB8A00142C238DE49848F49E41009B4CE9C65F4895BFF53`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.json) is SHA-256 `1E0C5AEBF5F942B0DA5A48544DC40E7C5CF9D32FFBFF5D591942E358EFBC4334`; radio initialization is absent. The firmware adds one call to the existing selected RX reset API after the 1000 ms sample. It does not alter the attempt-1752 start or ISR path.

The first S3-A setup-only attempt exposed a duplicate argparse option and stopped before the runner or any DMA operation; the candidate was restored and radio-off restoration verified. After correcting the parser, fresh exact-image setup-only checks passed on S3-A/COM16 and S3-B/COM27 with the registered geometry, four delayed descriptor samples, zero DMA trials, and IQTEL2 radio-off restoration. The [12-cell capture comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.md) is **MIXED: 8 `PASS_PREFIX_RESTORED`; 4 `INCONCLUSIVE_RESTORED`**. All 20 completed copies passed CRC, guard, and data-error checks. Each head cell timed out on operation 652 (`0x3c0ee4fc`) after 1,751/1,752 callbacks; those copy results remain **INCONCLUSIVE**. Every cell restored the radio-off IQTEL2 baseline.

The strict-idle API rejected all four head timeouts with result 259 (`ESP_ERR_INVALID_STATE`): no reset was issued, per-channel reset results stayed not-attempted, and the transaction remained active in the immediate post-call snapshot. In the eight completed early/late cells, the API returned zero, the selected RX `gdma_reset` result was zero, and the immediate snapshot had no active transaction. This validates the guard's observed behavior; it does not recover an active timeout or establish that resetting completed channels changes copy outcomes.

The [comparison JSON](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.json) (SHA-256 `B1423867893E1A258E6A3290837AEE5A34A207C08C43E4489FF41BF7128F5CA6`) validates 48 ordered post-result samples and 96 valid, non-truncated, zero-error descriptor-list observations whose two internal reads matched. Completed RX/TX control words reproduce the v4.41 CPU-owned completion pattern; head-timeout driver-current words reproduce the DMA-owned active pattern. These are task-context observations and do not freeze GDMA, establish hardware ownership, or explain the timeout. Short completed-copy rates ranged from 1,607,147 to 6,072,438 bytes/s (median 6,071,194 bytes/s), not a sustained bandwidth qualification. No RF operation occurred.

The [preregistered plan](../evidence/offline/s3-psram-copybench-20261204-v4420-post-result-descriptors-plan.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v4420_post_result_descriptors.py), and [focused v4.42 test](../tests/test_s3_psram_v4420_strict_idle_rx_reset.py) preserve the gates and receipt checks. The v4.42 test passes 4/4; the v4.41 descriptor regression passes 5/5.

### Callback-path source check

All four head-timeout receipts show 1,752 RX/TX starts with zero start failures, but only 1,751 RX normal-EOF and TX-EOF callbacks. At the timeout snapshot, RX raw status was `33` (`IN_DONE` bit 0 plus FIFO watermark bit 5), masked status `0`, and enabled mask `0xE`; neither `RX_SUC_EOF` bit 1 nor `RX_ERR_EOF` bit 2 was pending. The last recorded RX EOF callback was from the preceding completion (`raw=35`, `masked=2`). The pinned `gdma_default_rx_isr()` clears raw status before dispatch and invokes the async-memcpy EOF callback only when a raw successful/error EOF bit is present. This evidence points to the required RX EOF event being absent at the timeout snapshot, rather than an EOF event being recorded and then lost in callback dispatch. The sample is taken after the bounded 5 s completion wait, so it does not show exactly when the status arose.

TX pending raw status `9` (`OUT_DONE` plus `OUT_TOTAL_EOF`) was already present in the pre-start snapshot and had masked status `0`; it must not be attributed to attempt 1752. Successful cells reached 1,752 EOF callbacks, while all four head cells remained at 1,751. The [ESP32-S3 TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=367) defines `IN_DONE` as completion of the data for a receive descriptor and `IN_SUC_EOF` as the successful receipt of a descriptor carrying `suc_eof`; the observed `IN_DONE` bit alone does not prove that the four-descriptor RX link completed.

**Completed in v4.43.0:** the radio-off capture added raw/masked status, live enable masks, and EOF callback counts to all four delayed samples and the post-reset snapshot. The following section records the two-board result.

## ESP32-S3 v4.43.0 post-result GDMA interrupt capture — 2026-12-04

The [radio-off v4.43.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.bin) is 268,736 bytes with SHA-256 `5BCDB827E81C069C9A42384723E36DECD38D0B13B9ABDF3847D80A702C0E1191`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.json) has SHA-256 `4A666EA6ED76A9FF31E858D344BCA6DB7205C2E2744D6DCB00440BCD413C3C2E`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA v3.18 patch SHA-256 `3FDC37CFCF049DFDD0959A97E644DFB9CA265863796F9C2BA4CC4437ED94D63B`. The build receipt identifies an ESP32-S3, quad PSRAM at 40 MHz, and no radio initialization.

Fresh exact-image setup-only calibration passed on S3-A/COM16 and S3-B/COM27. Both validated the registered operation-651/652 geometry and four delayed samples with zero DMA trials, then restored the IQTEL2 baseline and verified radio off. The [12-cell capture](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.md) completed with **8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`**. All 20 completed copies passed CRC, guard, and data-error checks. Each of the four head-window cells completed one copy and timed out at operation 652 (`0x3c0ee4fc`) on the next after 1,751/1,752 RX and TX EOF callbacks. Their timeout-copy integrity remains **INCONCLUSIVE**. All 12 cells restored radio off; no RF receive or transmit occurred.

The capture validated 48/48 ordered task-context samples at requested delays of 0, 10, 100, and 1000 ms, all at or after their deadlines. It retained 96 valid, non-truncated descriptor-list observations with zero read errors and equal two-pass reads. The four head timeouts showed the same interrupt state at every sample: RX raw `0x21` (`IN_DONE | INFIFO_FULL_WM`), masked `0`, enable `0x0E`; TX raw `0x09` (`OUT_DONE | OUT_TOTAL_EOF`), masked `0`, enable `0x06`. RX starts were 1,752 versus 1,751 normal EOF callbacks, with no abnormal EOF. The most recent RX EOF callback reported raw `0x23` / masked `0x02`, a historical event from before the timeout; the sampled pending RX state had neither `IN_SUC_EOF` nor `IN_ERR_EOF`. The TX raw `0x09` was already present before attempt 1752 and is not attributable to that attempt. The pinned register definitions and [ESP32-S3 TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=367) define these bits; `IN_DONE` is completion of one receive descriptor and does not prove completion of the full four-descriptor link.

The strict-idle RX reset was rejected with result 259 (`ESP_ERR_INVALID_STATE`) in all four still-active head cells; no reset was issued and the transaction remained active. In the eight completed early/late cells, the reset was accepted with RX result zero and the immediate snapshot was idle. This validates the guard response, not an active-timeout recovery method. At 1000 ms the raw state words remained `0x002ECB28` / `0x0022CAE8` for head timeouts and `0x0002CB28` / `0x0002CAE8` for completed cells; only the low18 descriptor-address fields are decoded. These and the interrupt samples are task-context observations, not a frozen or causal trace.

Completed-copy rates ranged from 1,607,189 to 6,072,342 bytes/s (median 6,071,306 bytes/s). These short instrumented copies do not qualify sustained PSRAM bandwidth. The [comparison JSON](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.json) SHA-256 is `7E4C9A40E7F30942942288D428E79E556145C77FCB4E7D0C41914A82D885698C`; the [preregistered plan](../evidence/offline/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-plan.md) records `CAPTURE_COMPLETE` with the mixed disposition. The focused v4.43 tests pass 5/5, and the flash CLI regression passes 32/32.

**Completed by v4.44.0:** a bounded, idle-configured RX_DONE callback observer was enabled/disabled on the same radio-off image across both boards. The result is recorded below.

## ESP32-S3 v4.44.0 RX_DONE observer A/B — 2026-12-04

The radio-off [v4.44.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin) is 270,400 bytes, SHA-256 `7000CA709B69E08B8CCF8F095B2D537B3D5D1881B80205B0F28BD40AF254EDE9`. The [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json) SHA-256 is `AA7D0E6D4C6FB922E6E060504AFF2AC64D5E075E4DD1CEEAE4B2F0691F4FE57C`; it pins the v3.19 GDMA patch, quad PSRAM at 40 MHz, and absent radio initialization.

Both setup-only calibrations passed with zero DMA trials and verified IQTEL2 restoration. All eight counterbalanced radio-off captures restored successfully but remained `INCONCLUSIVE_RESTORED` for copy integrity: each timed out at attempt 1,752 after 1,751 RX/TX normal-EOF callbacks. The strict-idle reset returned 259 and issued no reset in all eight cells.

Observer-disabled cells mask RX_DONE in the hardware interrupt enable, so zero recorded callbacks are expected and do not establish event absence. Each enabled cell recorded 3,285 descriptor-done callback invocations over the run and one callback tagged to attempt 1,752, with raw status `0x21` and masked status `0x01`. The timeout and EOF count were unchanged.

The delayed active RX descriptor controls were stable across all cells/samples: `0x00004004 / 0x80400400 / 0x80018018 / 0x00000000`; TX was `0xC041C41C`. The first descriptor is CPU-owned while the next two active descriptors are DMA-owned; the fourth slot is unused. Given the 4/1,024/24-byte head/body/tail geometry and one callback at attempt 1,752, this is consistent with head-segment completion without full RX link completion. The callback did not capture a descriptor identity, so that association remains inferential.

The [machine-readable plan and all eight capture summaries](../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.json), [rendered plan](../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.md), [specimen notes](../specimens/s3-psram-probe/README.md), and [research journal](../research/S3-SPOOL-FOLLOWUP.md) preserve the result. Focused host tests pass 8/8. No RF receive or transmission occurred.

### GDMA descriptor-pointer semantics review

The [ESP32-S3 TRM v1.8 GDMA register descriptions](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=390) distinguish the RX state pointer, EOF descriptor address, next descriptor pointer, current pre-read pointer, and previous pre-read pointer. However, the pinned [ESP-IDF v5.5.5 register header](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/soc/esp32s3/register/soc/gdma_reg.h) describes several corresponding pointer registers differently. The v4.44 callback used `rx_eof_desc_addr`, which IDF only populates when an EOF status is present; no descriptor address was captured for its RX_DONE-only event. The v4.45 event-time capture below adds one terminal-EOF datapoint consistent with the TRM's special final-descriptor case, but it does not establish intermediate-state semantics.

## ESP32-S3 v4.45.0 RX_DONE pointer-capture A/B — 2026-12-04

The radio-off [v4.45.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin) is 272,704 bytes, SHA-256 `49653F14799AAEEED20C8CBC8F325CF4A0D769C50E87F55C53AFA6151F2FAEC0`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json) SHA-256 is `C011BBDA0BFA7CC9340FDBCACAC0D94F8F0A3674A69724571F398F1C5478DFBE`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.20 pointer-capture patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, quad PSRAM at 40 MHz, and absent radio initialization.

Fresh setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials and verified IQTEL2 radio-off restoration. The [eight-cell capture](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.md) kept RX_DONE enabled in both arms and changed only bounded pointer sampling. Each cell restored the radio-off baseline. All eight timed out at start attempt 1,752 after 1,751 normal RX EOF callbacks; each result is `INCONCLUSIVE_RESTORED` for copy integrity. The strict-idle reset returned 259 (`ESP_ERR_INVALID_STATE`) and issued no reset in all eight active timeout cells. No RF receive or transmission occurred.

The observer counted 3,285 descriptor-done callbacks per cell and one callback at attempt 1,752 in every arm. Disabled pointer sampling recorded no raw pointer records; enabled sampling recorded two records for attempt 1 and one for attempt 1,752. Callback counts, timeout outcome, and the full active RX descriptor address list were unchanged across boards, states, and repeats. Thus the campaign detected no outcome change from the register reads, while its all-timeout disposition cannot rule out smaller timing effects.

On the known successful attempt-1 terminal EOF event, raw/masked interrupt status was `0x23/0x03`; event EOF, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low 18 bits, and BF0 all identify `0x3FCECA80`; `IN_DSCR` is zero and BF1 is `0x3FCECA74`. The preceding callback has status `0x21/0x01` and zero event EOF address. These words are identical in all four pointer-enabled cells. The successful terminal-event pattern supports the TRM's special final-descriptor description over a literal reading of the pinned IDF comments, but does not validate intermediate descriptor states.

At attempt 1,752, one callback had status `0x21/0x01`, zero event EOF address, raw `IN_STATE=0x2ECCA8` (low 18 bits `0x2CCA8`), `IN_DSCR=0`, BF0 `0x3FCECCA8`, and BF1 `0x3FCECC9C`. The active RX descriptor list was `0x3FCECC90 / 0x3FCECC9C / 0x3FCECCA8 / 0x3FCECCB4` in every cell. `IN_SUC_EOF_DES_ADDR=0x3FCECBE4` matched the recorded last-success and live-success address, and was absent from the current active list. These literal associations do not establish descriptor ownership, intermediate register semantics, or the timeout cause.

The [machine-readable comparison](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.json) SHA-256 is `11AFCD3426B423EFF459C0E156F1E1D092EE3B7EF76491DF56ABDBCABE0976F1`; the [comparison Markdown](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.md) SHA-256 is `60B65951A207B1AE5B331059CA869F6D6AAB035B8B5AF1166C1599D93083DE62`. The [plan JSON](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.json) SHA-256 is `802C00529668DA8D8DACA269018C2857EDC9F9589B846A674B421A284D46033C`. The [summarizer](../specimens/s3-psram-probe/summarize_v4450_rx_done_pointer_capture.py), [firmware enrollment tests](../tests/test_s3_v4450_flash_enrollment.py), and [capture comparison tests](../tests/test_s3_v4450_pointer_capture_comparison.py) reproduce the registered checks. The initial setup attempt that stopped before flash because the v4.45 profile was missing from the enrollment tool is recorded as `PREFLIGHT_BLOCKED_NO_WRITE`; no candidate flash was attempted.

**Next:** validate this terminal-event pattern with a minimal controlled GDMA chain that samples a known non-final EOF and the final EOF. Preserve the v4.45 timeout record as a separate condition; do not infer its cause from the pointer values.

## Paired radio-off GDMA EOF descriptor probe — 2026-12-04

The standalone [v0.1.1 firmware](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-probe-0.1.1.bin) (180,704 bytes, SHA-256 `B0C3666908D585ACA308C8CE7B545197B0A15568323157BF6F06516D9D4E361B`) uses ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f` with GDMA patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`. It performs only internal-SRAM AHB-GDMA memory-to-memory copies; Wi-Fi/PHY and radio initialization are absent.

| Specimen | Trial | Transfer | Callback association | Restore |
|---|---|---|---|---|
| S3-A / COM16 | EOF on middle descriptor 1, then descriptor 2 | 3/3 PASS; 96/96 bytes, owner mask 7, RX idle | 0/3 match expected descriptor; event/SUC_EOF/IN_STATE/BF0 map to terminal descriptor 2; BF1 to descriptor 1 | IQTEL2 baseline SHA `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, PASS, radio off |
| S3-A / COM16 | EOF on terminal descriptor 2 | 3/3 PASS; 96/96 bytes, owner mask 7, RX idle | 3/3 match descriptor 2; BF1 maps to descriptor 1 | Same baseline and radio-off verification |
| S3-B / COM27 | EOF on middle descriptor 1, then descriptor 2 | 3/3 PASS; 96/96 bytes, owner mask 7, RX idle | 0/3 match expected descriptor; event/SUC_EOF/IN_STATE/BF0 map to terminal descriptor 2; BF1 to descriptor 1 | Same baseline and radio-off verification |
| S3-B / COM27 | EOF on terminal descriptor 2 | 3/3 PASS; 96/96 bytes, owner mask 7, RX idle | 3/3 match descriptor 2; BF1 maps to descriptor 1 | Same baseline and radio-off verification |

The receipt-checked [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/derived-comparison.md) records the twelve raw-linked runs; its JSON SHA-256 is `AD693DF30CE20B33D084ED35CF8CB71B24A0E2AF8E6CE1095E533DB00EB19A17`. Candidate-flash, raw-capture, restore, and final-preflight receipts remain under [physical-attempt02](../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/). The original raw summaries label the six middle-EOF runs per board `FAIL` because the initial classifier incorrectly included pointer association in transfer integrity. The derived report corrects that classification while preserving all raw bytes and separately retaining the association mismatch. The capture analyzer and [focused tests](../tests/test_s3_gdma_eof_probe_capture.py) now report transfer PASS plus association MISMATCH for that measured condition.

Scope: register-to-descriptor association at callback delivery for this exact 96-byte chain. The experiment does not sample an atomic EOF edge, establish universal register semantics, or explain the PSRAM timeout. The first v0.1.0 attempt is **INCONCLUSIVE** because its firmware callback-count gate prevented data and register snapshots. No RF, PSRAM, or Wi-Fi/PHY operation occurred.

## Paired radio-off long-chain GDMA EOF probe — 2026-12-04

The [v0.1.0 specimen](../specimens/s3-psram-probe/gdma-eof-long-chain/main/main.c) uses a 16 × 3,072-byte internal-SRAM RX chain (49,152 bytes). Its 278,992-byte app-only image SHA-256 is `B195A524AD0F81EE647D56DCFB7E79B023380833C420A92FEA72621FA25DEB33`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-long-chain-0.1.0.build.json) records ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, no radio initialization, and no PSRAM/RF path.

Attempt01 is **NOT-RUN** because the host command `RUN EARLY` was rejected with `ERR unsupported_command` before any GDMA transfer. The host was corrected to use `RUN NONFINAL`; attempt02 completed six trials each on S3-A/COM16 and S3-B/COM27. All 12 copies passed 49,152-byte content comparison, returned 16 RX descriptors to CPU ownership (`0xFFFF`), reported 16 RX_DONE, one RX EOF, one TX EOF, zero RX errors, and idle state. Non-final trials set EOF on descriptor 1; controls set it on descriptor 15.

In all 12 callbacks, event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 map to terminal descriptor 15; BF1 maps descriptor 14. Thus all six non-final marks differ from the descriptor observed at callback delivery despite transfers that later pass integrity, while all six terminal controls match. Transfer disposition is **PASS** and callback pointer association for the early marks is **MISMATCH**. Because register reads occur after dispatch begins, this does not identify the pointer values at the hardware EOF edge or establish general register semantics. The post-run completion record does not time full-chain completion relative to the callback snapshot.

Both boards passed app-only restoration to IQTEL2 SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`; their final preflights verify radio off. No RF, Wi-Fi/PHY, or PSRAM operation occurred. The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/derived-comparison.md) is SHA-256 `437EDDAB6F2FC8E033578E0901D26EFA186B7246BFACCE51642B6BC3A61AF49E`; its [JSON](../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/derived-comparison.json) is `ED957D1A122789B5CF0E144B273963373BE04E3FC1AE253F5E9B9B287576EED0`. Both attempts retain candidate, capture, restore, and preflight receipts in [the evidence directory](../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/). The [summarizer](../specimens/s3-psram-probe/gdma-eof-long-chain/summarize_gdma_eof_long_chain.py) and focused [comparison](../tests/test_s3_gdma_eof_long_chain_comparison.py) and [capture](../tests/test_s3_gdma_eof_long_chain_capture.py) tests reproduce the checks.

## Paired radio-off GDMA RX_DONE pointer progression — 2026-12-04

The [v0.1.0 observer specimen](../specimens/s3-psram-probe/gdma-eof-progress/main/main.c) uses a 16 × 3,072-byte internal-SRAM AHB-GDMA chain. The 279,904-byte application image SHA-256 is `F08476B77CB8AA4FA13907CBA6E3A83AFF469F7366EA51743624FF52493FF459`. Its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-progress-0.1.0.build.json) pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the v3.20 GDMA patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`; radio initialization and PSRAM/RF paths are absent.

S3-A/COM16 and S3-B/COM27 each ran three repeats for non-final and terminal EOF placement, with pointer sampling enabled and disabled: 24 physical transfers. All copies passed 49,152/49,152-byte comparison, 16 RX_DONE, one RX EOF, one TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. The 12 observer-on runs each captured 16 pointer snapshots with no overflow. The 12 count-only controls captured zero snapshots while retaining 16 RX_DONE callbacks. This A/B detects no integrity or callback-count change; there was no duration or jitter measurement, so it does not bound timing effects.

Across boards, EOF placements, and repeats the same callback-order trace appeared. `IN_STATE` low18 and BF0 mapped descriptors 2–15 at ordinals 1–14, then descriptor 15 at ordinals 15 and 16. BF1 mapped descriptors 1–14 and then 14 for the final two callbacks. `IN_DSCR` mapped descriptors 3–15 through ordinal 13 and then did not match a descriptor in this inventory. `IN_SUC_EOF_DES_ADDR` did not match a descriptor at ordinals 1–15 and mapped descriptor 15 at ordinal 16. Raw status included `IN_DONE` throughout, an additional `INFIFO_FULL_WM` bit at ordinal 5, and RX EOF at ordinal 16. These are callback-time address associations. The callback ordinal is not a descriptor identity; MMIO reads occur after callback dispatch starts and are not atomic hardware-edge samples.

Both app-only installs passed and both boards restored to the IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. No PSRAM, Wi-Fi/PHY, RF receive, or transmission was involved. The receipt-checked [derived Markdown](../evidence/physical/auxiliary/s3-gdma-eof-progress-20261204/physical-attempt01/derived-comparison.md) SHA-256 is `AE9AAEA8A7A4DD99F10EA66944486AB8057DC26BDF9C34CA8F1EFBF0C470352E`; its [JSON](../evidence/physical/auxiliary/s3-gdma-eof-progress-20261204/physical-attempt01/derived-comparison.json) SHA-256 is `78B49E0DA4A509CEEBF712700DCCC2B67C1707BCD51CCC040EEB9DA31D87E5F5`. The [summarizer](../specimens/s3-psram-probe/gdma-eof-progress/summarize_gdma_eof_progress.py) and [focused tests](../tests/test_s3_gdma_eof_progress_comparison.py) validate raw receipt identities, transfer checks, the trace, and restoration.

Disposition: internal-SRAM transfer and restoration **PASS**; callback-order progression **REPRODUCED**; hardware-edge semantics and timing perturbation **INCONCLUSIVE**; mapped-PSRAM timeout explanation **NOT ESTABLISHED**.

## Paired GDMA callback cycle-cost capture — 2026-12-04

The radio-off `gdma-eof-cycle-cost` specimen measures `esp_cpu_get_cycle_count()` at callback entry and immediately after the optional pointer observer. Both arms execute the same two counter reads and save one delta per RX_DONE callback; the observe arm additionally reads pointer MMIO registers and stores the snapshot. The 16 × 3,072-byte transfers use internal SRAM only.

S3-A/COM16 and S3-B/COM27 each completed three counterbalanced repeats for non-final and terminal EOF placement in both arms: 24 transfers total. All transfers passed 49,152-byte integrity, 16 RX_DONE callbacks, one RX EOF and TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. All 192 matched callback samples were complete with no overflow. Count-only median was 7 cycles; pointer-observer median was 159 cycles; paired observer-minus-count median was **152 cycles** (range 152–153) in each board/EOF condition. At the configured 240 MHz this difference is approximately 0.63 μs, derived from the cycle count.

This is elapsed CPU cycles over the exact callback-body interval, not full ISR latency or DMA transfer duration. The delta includes the observer branch, MMIO reads, snapshot stores, and any interrupt preemption during the interval. It excludes interrupt-dispatch delay before the entry sample and callback work after the exit sample. This measurement does not establish PSRAM timing or explain the mapped-PSRAM timeout. Both boards passed app-only IQTEL2 restoration and final radio-off preflight; no Wi-Fi/PHY, PSRAM, RF receive, or transmission path was used.

The candidate image SHA-256 is `8BA90B1C3FFB04103541A59C315A716EA52D4C67F1C0525884200F07BC6A3A2A`; its build receipt SHA-256 is `837BCFEE8D6834E04A53F5B47A21C962C575FBC8DB59E8685F3B00FBBAC3A16C`. The [receipt-validated comparison](../evidence/physical/auxiliary/s3-gdma-eof-cycle-cost-20261204/physical-attempt01/derived-comparison.md) has SHA-256 `C7D8481CAA6A62004A55ED6CDE56D5394FA68BAB1076DE5CDE4E22FD943A8C04`; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-cycle-cost-20261204/physical-attempt01/derived-comparison.json) has SHA-256 `975804714812BC1B9B58A793B2C61BB4CD87DE4FD9016A983EE275CC99B2DECC`. The [build script](../specimens/s3-psram-probe/gdma-eof-cycle-cost/build.ps1), [capture runner](../specimens/s3-psram-probe/gdma-eof-cycle-cost/run_physical_campaign.ps1), [strict summarizer](../specimens/s3-psram-probe/gdma-eof-cycle-cost/summarize_gdma_eof_cost.py), and focused tests reproduce build/capture enrollment and receipt checks.

## Paired radio-off GDMA SRAM/PSRAM single-descriptor sweep — 2026-12-04

The [v0.1.5 specimen](../specimens/s3-psram-probe/gdma-eof-memory-domain/main/main.c) uses one 1,024-byte internal-SRAM TX source and one terminal-EOF RX descriptor. It selects internal SRAM or PSRAM as the destination and runs configured bursts of 16, 32, and 64 bytes. The 197,888-byte app-only image SHA-256 is B5D6DF0A5FDE0329240D2A3093E8A4D0649CB4BD5BA3865A9AF7AF308219A67A; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-memory-domain-0.1.5.build.json) SHA-256 is 09A60E627D3DBA47AC13971A6F5332BD2E57480719960769E5224E3405C5CCD0. It pins ESP-IDF v5.5.5 base b774170ff46c393eeb5e495ea37936038d3f4f4f, GDMA patch v3.20 SHA-256 6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E, quad PSRAM at 40 MHz, and absent radio initialization.

S3-A/COM16 and S3-B/COM27 each passed three repeats for all six domain/burst combinations. All 36 transfers matched 1,024/1,024 bytes, had zero sentinel or other bytes, returned the single RX descriptor to CPU ownership, reported RX/TX EOF, zero errors, and idle engines. The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt07/derived-comparison.md) is validated against raw captures and candidate/restore/final-preflight receipts; its JSON SHA-256 is 20847922152C59CC0B8862A4346E43248BEF8758E02CEEF59ED626818A3D5129 and Markdown SHA-256 is 674C365B7D5812B32DB252B9430473A4ED0D39552984188B9109CC4347484121. Both boards restored app-only to IQTEL2 SHA-256 E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA and passed final radio-off preflight. No RF receive or transmission occurred.

Task-context elapsed values ranged 49–72 μs for SRAM and 90–124 μs for PSRAM. The timer spans from before RX start through task observation of both EOFs and idle engines. It is not isolated GDMA bus timing or sustained-throughput evidence. This establishes only the tested single-descriptor transfer, not continuous receiver streaming or general PSRAM DMA feasibility.

Attempt05 is preserved as **INCONCLUSIVE** because the v0.1.3 host parser returned at a target error before consuming the matching completion. Attempt06 used command-aligned parsing and showed PSRAM cells passing, but SRAM controls failed before transfer because v0.1.4 still wrote SRAM descriptor slots 1 and 2 after reducing the arrays to one element. Those out-of-bounds writes overwrote pointer/size state. v0.1.5 removes the stale writes; the v0.1.3 and v0.1.4 source snapshots and both raw attempts remain unchanged.

The [build and capture specimen](../specimens/s3-psram-probe/gdma-eof-memory-domain/), [receipt-checked summarizer](../specimens/s3-psram-probe/gdma-eof-memory-domain/summarize_gdma_psram_single_desc.py), [capture tests](../tests/test_s3_gdma_psram_single_desc_capture.py), and [summary tests](../tests/test_s3_gdma_psram_single_desc_summary.py) reproduce the identity, framing, integrity, and restoration checks.

## Paired raw-byte GDMA descriptor geometry — 2026-12-04

The corrected radio-off raw-byte v0.1.1 specimen captured every descriptor's data for a fixed 1,052-byte copy with configured 32-byte burst and terminal EOF. On S3-A/COM16 and S3-B/COM27, the matrix result was **FAIL** overall: 30/48 transfers passed and 18/48 failed. Every SRAM condition and the single-descriptor PSRAM condition passed 3/3 per board; PSRAM `[4,1048]`, `[1028,24]`, and `[4,1024,24]` failed 3/3 per board.

Independent analysis verified 48/48 corresponding raw descriptor hashes equal between boards. In `[4,1048]` and `[4,1024,24]`, descriptor 1 matched 1,024 bytes of the zero-padded 4 KiB source buffer beginning at offset 32 on all three repeats for both boards. The original per-descriptor byte classification shows expected-position matches, other bytes, and untouched sentinel bytes separately. This is an observed byte-pattern association, not a proven GDMA root cause. `[1028,24]` copied the first 1,028 bytes and left the 24-byte tail sentinel and DMA-owned.

Attempt02 is retained as **NOT-RUN** for DMA: host post-flash verification rejected the raw specimen's incorrect CAPS identity before any transfer, and S3-B passed app-only IQTEL2 restoration and final preflight. The corrected [attempt03 comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt03/derived-comparison-v2/derived-comparison.md) includes per-board receipts, raw hashes, byte classes, and source-buffer offset candidates. Both boards ended on radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`; no RF operation occurred.

**Completed below:** the paired 28/32-byte cut campaign reproduced a PSRAM pass at the 32-byte cut and failures at the tested non-32-byte multi-descriptor cuts.

## Paired radio-off GDMA 28/32-byte descriptor-cut sweep — 2026-12-04

The [cut32 specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-cut32/) used a fixed 1,052-byte internal-SRAM source, 32-byte configured burst, terminal EOF, and raw post-transfer bytes from every RX descriptor. The app-only candidate image SHA-256 is `E57CAC6D4AA6B9A3316E7D8C02702DC6F90B934830E06843983D67D8C9E4B62B`; its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-cut32-0.2.0.build.json) SHA-256 is `85F7C27A6BF0160864049470228765282DFC2E51B499273D90A987695A5A478E`. It pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, quad PSRAM at 40 MHz, 240 MHz CPU, and no radio initialization or RF path.

S3-A/COM16 and S3-B/COM27 completed 72 transfers: all 36 SRAM transfers passed; PSRAM passed 12/36 transfers and failed 24/36. On each board, `[1052]` and `[32,1020]` passed 3/3; `[4,1048]`, `[28,1024]`, `[4,24,1024]`, and `[4,28,1020]` failed 3/3. Thus the tested two-descriptor cut changed from 0/6 PASS at `[28,1024]` to 6/6 PASS at `[32,1020]`, while the tested SRAM controls remained clean. Independent analysis matched all 78 corresponding raw descriptor-segment hashes across boards.

Raw bytes from the failed `[28,1024]` PSRAM cells associate the second descriptor with source-buffer offset 32 for 1,024/1,024 bytes. The three-descriptor failures also show offsets 32 and 64 in the observed byte patterns, with untouched sentinel tails. These are pattern associations from finite memory-to-memory copies, not an identified DMA or cache mechanism. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `0DD78BA442A7D6AE420F8345E1930D0F4C838474D61459900CF4970D5D19B57A`; its [JSON receipt](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `2CF84F8B69E6155767B462477451E147EDD3385B8EB71FDFFF3B885336C66735`.

Both boards were restored app-only to IQTEL2 radio-off image SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission operation occurred.

**Completed below:** the nine-geometry cut sweep reproduced PSRAM passes at 32- and 64-byte cuts and added a separate internal-SRAM timeout at the 31-byte cut.

## Paired radio-off GDMA descriptor-cut sweep — 2026-12-04

The [cutsweep specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-cutsweep/) used a 1,052-byte internal-SRAM source, terminal EOF, raw per-descriptor readback, and a configured 32-byte GDMA burst. It tested single-descriptor `[1052]` and two-descriptor first cuts of 4, 28, 31, 32, 33, 36, 64, and 65 bytes. The app-only image SHA-256 is `CA8BA505438066864399BB308B6C13CA0D923183CDC1A7DB10DBE453CF0F92ED`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-cutsweep-0.3.0.build.json) SHA-256 is `815EC696F81CB0824D6740056F29BB2F595C635DB3D5FC3ACD270C3FD469A862`.

S3-A/COM16 and S3-B/COM27 completed 108 transfers: 66 passed and 42 failed. SRAM passed 48/54; the six `[31,1021]` SRAM trials returned target TIMEOUT with zero RX_DONE, RX EOF, and TX EOF, RX not idle, and no raw descriptor payload. Those timeout records are retained separately from byte-corruption results. PSRAM passed 18/54: all three repeats per board for the single-descriptor `[1052]` control and cuts `[32,1020]` and `[64,988]`. The other six two-descriptor cuts failed all 36 paired repeats.

For failed PSRAM cuts, the second descriptor repeatedly matched the zero-padded 4 KiB source buffer beginning at the next 32-byte boundary: offsets 32 for cuts 4, 28, and 31; 64 for cuts 33 and 36; and 96 for cut 65. Aligned cuts 32 and 64 passed end to end. This cross-geometry byte association is consistent with a 32-byte boundary relation under the tested 32-byte burst; it does not identify a DMA, cache, or PSRAM mechanism. All 96 corresponding raw descriptor-segment hashes match across boards. Both boards restored app-only to IQTEL2 radio-off SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight; no RF path ran.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `4B7EFA1FBD7550D3EB3AC7A58FBC1D512657BC9FE2834D1E94D55B23D57337E5`; its [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `FA77D06E495954646EA4D344200CDB1E5B08250C869D8DACD513C688046B61AA`.

**Completed below:** the paired burst sweep varied configured burst while retaining multiple descriptor cuts and full raw readback.

## Paired radio-off GDMA burst-size and descriptor-cut sweep — 2026-12-04

The [v0.4.0 specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-burst-sweep/) tested seven partitions of a 1,052-byte internal-SRAM source with 16-, 32-, and 64-byte configured burst, terminal EOF, internal-SRAM and PSRAM destinations, and three repeats on S3-A/COM16 and S3-B/COM27. It completed 252 transfers: 186 passed and 66 failed. All 126 SRAM transfers passed. Per board, PSRAM passed 15/21 trials at burst 16, 9/21 at burst 32, and 6/21 at burst 64. Every cell reproduced its result across all three repeats. The `[1052]` single-descriptor control passed at every burst setting.

For each failed multi-descriptor PSRAM cell, the second descriptor's raw bytes associate with the statically initialized source backing buffer at the next configured burst boundary after the first cut. The 28-byte cut associated at offset 32 for bursts 16 and 32, then offset 64 at burst 64. The 33-byte cut associated at offsets 48, 64, and 64 for bursts 16, 32, and 64. Partial bodies left 11 untouched sentinel bytes for the 33-byte cut at burst 16 and 27 at burst 32. These are byte-level observations; they do not establish the mechanism. All 234 corresponding raw descriptor-segment hashes matched between boards.

The app-only image is 238,912 bytes, SHA-256 `707AA5761D1559EF4ABA2DA84F0FA8F8ADA626B90160F4EBB89A2EC3E61D58BC`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-burst-sweep-0.4.0.build.json) SHA-256 is `C0261697E63F4D9DEA7762870C85D3FEC230ADCAE8960917BD6F3955F8BF3CD9`. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.md) SHA-256 is `7297B7E8D62DFD5C7399427B498C51B6A39ED358BA7C294CE4C0F73E777A8D27`; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.json) SHA-256 is `2E3E8BE71EB7D3DD1C9F0659D64B854B3E2680CB507F6942D45281B83975F455`. Both boards restored app-only to IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission operation ran.

The build used 16,384/16,384 IRAM bytes; this image leaves no IRAM headroom for additional interrupt-resident code. Focused capture, summary, prior-cut, and flash-enrollment tests passed 35/35. The next discriminator varies PSRAM destination address phase within the 64-byte cache line while respecting burst alignment, with matching SRAM phase controls and cache sync performed on the full aligned backing allocations.

## Paired radio-off GDMA destination-phase sweep — 2026-12-04

The [phase-sweep specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-phase-sweep/) copied 1,052 bytes from an internal-SRAM source with terminal RX EOF. Five descriptor partitions were tested against SRAM/PSRAM destinations, configured 16/32/64-byte bursts, and three repeats on S3-A/COM16 and S3-B/COM27. PSRAM pointer phases were constrained by the measured external RX alignment: 0/16/32/48 for burst 16, 0/32 for burst 32, and 0 for burst 64. Cache synchronization used full aligned backing allocations; every case recorded and host-validated base and effective destination addresses. The image has application-only size 239,504 bytes and SHA-256 `566BE26727E264803A40855D31B2B7AB50F46C8F1287A6D52F09AE5BD8D93678`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-phase-sweep-0.5.0.build.json) SHA-256 is `DC0202928500A26EE94CE6CE1D1FDBA4D08690C3648B9D575B56C51AFB6BA01D`.

All 420 trials returned raw descriptor data: 312 PASS and 108 target-reported FAIL, with no inconclusive trial. Both boards completed 156 PASS and 54 FAIL. All 105 SRAM trials per board passed. PSRAM results were fully repeatable and followed cut/burst conditions independent of the destination phases tested. For each board, all 108/108 multi-phase raw-segment groups had identical hashes across legal phases; all 60/60 multi-phase trial groups had the same PASS/FAIL result. Burst 64 has only a single legal phase, so those 54 raw-segment groups and 30 outcome groups provide no phase contrast. All 378 corresponding raw descriptor hashes matched between boards.

The [phase-invariance report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.md) SHA-256 is `32F69D9DF6EB8D5D41BCDE60C208B370A89F4B74FE427A4BF27DB9B918810803`; its [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.json) SHA-256 is `06C1597E42607AC5204A6B74D57CECF89E5D5D698923FB9223C1C702475DDC73`. The build reports the full 16 KiB IRAM region used. Both boards restored app-only to IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight; no Wi-Fi/PHY, RF receive, or transmission path ran.

## Paired radio-off GDMA source-phase sweep — 2026-12-04

The independently buildable [source-phase specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-source-phase-sweep/) sends an identical 1,052-byte payload from selected offsets in a captured 4 KiB internal-SRAM backing region through one TX descriptor. Five terminal-EOF RX partitions, three configured bursts, SRAM/PSRAM destinations, and four burst-compatible source phases were tested with three repeats on S3-A/COM16 and S3-B/COM27. The destination phase remained zero. The 240,064-byte app-only image SHA-256 is `AE1DF29C3A7EFC4B587D6B6D5047D485BF0A051684F26FBBE143D273AC6629DB`; build-receipt SHA-256 is `3B950F83FCF6A9C5B92C6249950CDCACE4CAEB7E16A5DEE1022AA5EBD0CFEDA4`.

All 720 trials produced validated records: 504 PASS and 216 target-reported FAIL. Each board produced 252 PASS and 108 FAIL. All 360 SRAM-destination transfers passed. PSRAM outcomes were unchanged across all selected source phases and three repetitions. The 180 matched phase families were outcome- and raw-segment-invariant; all 360 paired condition/repeat records had identical raw segment hashes, source-backing hashes, and outcomes across boards.

In failed PSRAM splits, the second RX descriptor's bytes associate with the next configured burst boundary in logical TX-payload coordinates: first cut 28 maps to 32/32/64 at bursts 16/32/64; cut 32 fails only at burst 64 and maps to 64; cut 33 maps to 48/64/64; cut 48 fails at bursts 32/64 and maps to 64. The source-phase sweep verifies that these associations do not shift with the physical source pointer phase. This is strong repeatable byte evidence for a burst-rounded boundary association, not identification of the GDMA, cache, PSRAM, or silicon mechanism.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.md) SHA-256 is `DF308BE070B228D14E70801B9AFC049D4E73499FDAAD7690D677F3A042B5AE52`; its [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.json) SHA-256 is `F2B68C33E81BC0A63A40943A54CAABE7C0D74A762201B8A1C34558A054E5B781`. Both boards passed app-only IQTEL2 radio-off restoration and final preflight. No RF path ran; focused host/enrollment validation passed 21/21 tests.

**Completed below:** the pinned ESP-IDF cache-aligned split/stash helper was exercised directly with raw body, stash, and merged-payload verification.

## Paired radio-off ESP-IDF cache-aligned RX split/stash — 2026-12-04

The [v0.1.2 specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-idf-cache-split/) tested a fixed 1,052-byte payload through direct AHB-GDMA at configured bursts of 16/32/64 bytes. The ESP-IDF helper split the cache-aligned PSRAM buffer into a 1,024-byte body and a 28-byte internal-SRAM stash tail; target raw body/stash data were captured before merge, and the host independently checked the merged logical buffer.

The complete sequential S3-A/S3-B replication includes 108 analyzed trials: 90 PASS and 18 target-reported FAIL. Each board completed 54 trials with identical dispositions, and all 54 cross-board condition/repeat raw-segment hashes match. The helper passed all 18 trials and produced the same 1,052-byte merged payload hash `9CB0C7D0C2C053E5F0B44650C6926DA0C2EAEAD49EBD777879AD39D1E5588738`. Single-descriptor PSRAM and SRAM controls passed. Raw `[28,1024]` PSRAM failed in all 18 repeats.

The raw failing trace shows that the second 1,024-byte segment associated with source offset 32 at bursts 16/32 (1,020 matching source bytes and four zero-filled bytes at the end), and offset 64 at burst 64 (988 matching bytes and 36 zero-filled bytes). This is consistent with a burst-dependent discontinuity after the 28-byte PSRAM segment. It does not identify a GDMA, cache, PSRAM, or silicon mechanism. An all-PSRAM `[1024,28]` geometry remains untested, so the internal stash effect is not isolated from descriptor order.

S3-A's complete three-repeat matrix came from physical-attempt05; S3-B's complete three-repeat matrix came from physical-attempt06. These were separate sequential candidate-write/restore runs, not simultaneous acquisition. Attempt05's incomplete S3-B capture and earlier incomplete attempts remain preserved and are excluded from the 108-trial analysis. Both boards passed app-only restore to the IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.md) SHA-256 is `54125C9D982915C495C15B8BE1F80DE693CE6A5808464393113F92BA939170D6`; the [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.json) SHA-256 is `37E76A9EA86333051BE107831FB99B7BF587976FD8F30585C25229D268588DE5`. The 242,704-byte app image SHA-256 is `3D7156604C9B1B989A324B5E3E34693B02DC8C921FE10FAC83963D0E88840A14`; its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2.build.json) SHA-256 is `D08E4D745EF2C6F70052B61785BCB8090723DFC7CF7E809E39C1A1D705230C63`. Focused capture, summary, enrollment, and IDF-helper tests passed 21/21.

**Completed below:** compare raw all-PSRAM `[1024,28]` with the IDF mixed-domain helper at the same PSRAM base.

## Paired radio-off IDF split/stash versus same-base raw PSRAM tail control — 2026-12-04

The v0.1.3 specimen compared the IDF helper's `[1024,28]` split (1,024-byte PSRAM body plus 28-byte internal-SRAM stash) with a raw all-PSRAM `[1024,28]` chain. Within every board/burst/repeat pair, both used the same persistent 1,088-byte PSRAM body allocation. S3-A/COM16 and S3-B/COM27 each ran three repeats at configured bursts of 16, 32, and 64 bytes alongside five additional PSRAM/SRAM controls.

All 126 trials were validated: 108 PASS and 18 target-reported FAIL. The failures were the three repeats of PSRAM `[28,1024]` at each burst on both boards. The helper and raw `[1024,28]` controls passed all 18 trials each; their base addresses and two raw segment hashes matched in all 18 paired trials. All other SRAM and single-descriptor controls passed. All 63 corresponding cross-board condition/repeat pairs had identical dispositions and raw segment hashes.

For this exact buffer and tested settings, an internal-SRAM stash is not required to receive the 28-byte terminal tail correctly: the all-PSRAM chain returns identical segment bytes at the same PSRAM body base. This does not identify why `[28,1024]` fails or establish a GDMA/cache/PSRAM mechanism. The result is finite memory-to-memory evidence only.

The [v0.1.3 paired comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/derived-comparison-v2/derived-comparison.md) SHA-256 is `80848A88A767815526F1C6F9177BEFD8863C7131F5FDFBD4CF2EFEB49E050C1D`; the machine comparison is in the same directory. The 243,008-byte image SHA-256 is `26CAD20B0410FD9C0E460563A1BF1B42729772F13BF9F04CC2134C5151874FFA`; its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3.build.json) SHA-256 is `CAB3E98234CE6B54B43449F6262B059F1E15E82F313311C1D3C7482E47E966E1`. Both boards were restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran. The build consumes all 16 KiB of IRAM.

The one-repeat S3-A commissioning run is preserved separately in `physical-attempt01`; only the paired three-repeat `physical-attempt02` enters the summary. The [standalone specimen instructions and findings](../specimens/s3-psram-probe/gdma-eof-geometry-1052-idf-cache-split-tail-control/README.md) include reproduction commands. **Completed below:** the follow-up keeps the failing `[28,1024]` lengths, places the second descriptor inside the first descriptor's aligned PSRAM allocation, and captures the gap after full-allocation synchronization.

## Paired radio-off shared-allocation gap control for `[28,1024]` — 2026-12-04

The v0.1.4 candidate image is 245,008 bytes, SHA-256 `13B76E1A32C6B121B3EF0D88671828155EE7D22301AD77A6D86A983A30CBA785`; its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-shared-gap-control-0.1.4.build.json) SHA-256 is `0CEB6DDCBEA7B2020812FE69DAA974587A9AF96E61FA89F5361533AA7AF358FF`. Attempt01 is preserved as a firmware command-registration mismatch; it did not run the matrix and both boards restored. Attempt02 completed 81 trials per board: 126 PASS and 36 target FAIL overall. All 81 cross-board condition/repeat pairs matched in disposition and raw segment hashes.

Shared and separate allocation `[28,1024]` arms matched in result and raw segment hashes across all 36 board/domain/burst/repeat comparisons, so shared allocation did not rescue the tested PSRAM geometry. The shared PSRAM gap canary changed in 18/18 trials, while the SRAM canary remained intact in 18/18 controls. Each PSRAM gap contained `payload[28:offset]`; segment 2 contained `payload[offset:1052]` followed by zero padding to 1,024 bytes. Here `offset` was 32 at bursts 16/32 and 64 at burst 64. This repeated byte-level alignment pattern does not prove a descriptor overrun or identify a GDMA/cache/PSRAM/silicon mechanism.

The stored S3-A capture classification is preserved. The original host analyzer assumed a zero phase for shared-SRAM segment 2, which is burst-aligned at offset 32 or 64; offline v3 reanalysis corrected 12 trial rows from the unchanged raw UART records and checks the PSRAM alignment byte pattern. The [receipt-checked v3 comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v3/derived-comparison.md) SHA-256 is `3A9F5B13B88C45494477F0DA56C50BB4C3159A978D4B8362C8EAF190B421C241`; its JSON SHA-256 is `8B3EFBC64B1DFF76DF33B45C2E4F6D2B0F9140A0DC932DB9D2561385772D124D`. See the [specimen reproduction record](../specimens/s3-psram-probe/gdma-eof-geometry-1052-shared-gap-control/README.md). Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight; no RF path ran.


## Paired radio-off fixed-extent destination-offset sweep — 2026-12-04

The [v0.2.1 specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-destination-offset-sweep/README.md) held all shared backing allocations at 1,152 bytes and swept the second destination pointer across offsets 32/64/96 at burst 32. The paired ten-condition matrix ran three repeats on S3-A/COM16 and S3-B/COM27, for 60 copies total: 36 PASS and 24 target FAIL. All 30 cross-board paired raw-segment hashes and dispositions matched; 36 within-board/domain/repeat separate-versus-shared pairs matched in outcome and raw hashes.

All shared SRAM conditions passed (18/18) and preserved the whole gap canary. All shared PSRAM conditions failed (18/18) with the same byte signature at each offset: the first four gap bytes equal source payload `[28:32]`; segment 2 equals source payload `[32:1052]` (1,020 bytes) followed by four zeros. At offsets 64/96, the remainder of the gap stayed canary. Thus the PSRAM segment transition was unchanged when its destination pointer moved, while matched SRAM stayed sequential. This is measured byte placement; it does not prove whether the four-byte advance is imposed by GDMA, cache handling, or another layer.

The capture receipts were produced with host analyzer 0.2.1. The [receipt-checked derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.md) reanalyzes the preserved raw UART records with offline analyzer 0.2.2, which corrects an expected-gap-length metadata field. No raw capture or target disposition was changed. Comparison Markdown SHA-256 `BE1C8B63EAEE1F8F509AE2D143C5FABCC66A48ADD306DF503F4620A86B5807A4`; JSON SHA-256 `43A2EB8A02C1F7677B59DD7DCB237E2C9B8C3F6D1641077375CDD50B954699C1`. Image SHA-256 `F14BEA7BAC0C6F5659E750B667345CF5892C320A6DC06D28A973E00D41016D3C`; build receipt SHA-256 `EDB8625D765908AF34D54919DFDF6A6A9F34DC386D9102D4BD73836AE4C5858F`.

Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF operation ran. Attempt01 is retained but not combined with this result because its PSRAM backing allocation changed with offset, unlike the SRAM allocation. **Completed below:** the follow-up held destination offset at 64 and varied configured burst 16/32/64 with matched SRAM controls.


## Paired radio-off fixed-destination-offset burst sweep — 2026-12-04

The [v0.1.0 standalone specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-fixed-offset-burst-sweep/README.md) used a fixed 1,152-byte shared backing allocation, a second `[28,1024]` destination at offset 64, and configured bursts of 16/32/64. Separate-allocation `[28,1024]` and single-descriptor `[1052]` controls were captured in PSRAM and SRAM, three repetitions per condition on S3-A/COM16 and S3-B/COM27. The 108 validated trials produced 72 PASS and 36 target FAIL. All 54 cross-board raw-hash/disposition pairs matched. All 36 within-board separate/shared comparisons matched in raw segment hashes and outcome.

Every SRAM cell and single-descriptor PSRAM cell passed. Both separate and shared PSRAM `[28,1024]` chains failed at every burst. In the shared PSRAM conditions, the observed source association changed from offset 32 at bursts 16/32 to offset 64 at burst 64, with destination offset fixed at 64. At bursts 16/32 the gap's first four bytes equaled source `[28:32]`, then remained canary; segment 2 equaled `[32:1052]` plus four zeros. At burst 64 the full gap equaled `[28:64]`, and segment 2 equaled `[64:1052]` plus 36 zeros. Shared SRAM gap canaries remained intact. This supports a configured-burst association for the byte transition in this bounded finite-copy setup, without identifying the internal DMA/cache/PSRAM cause.

The app-only image is 245,104 bytes, SHA-256 `C1F86A8F4BCBA4236A84A8C61F485DDBE34172A87B7D5B7E48113946FA235265`; the [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-0.1.0.build.json) SHA-256 is `53703E90FC15FBC43634C74CAC12C5C7F99B948250BF94BC8FA3DBF2C27E0682`. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `51D8DFA2160B0185302B2AFB940A3EA538F963D332F2C1BAAFAC47F9BF07869D`; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `F6389AB2C1D508CB3E88D061B753D86521AD040F56CC91A1FFDE4954594383F1`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY, RF receive, transmission, or streaming path ran. The specimen consumes all 16 KiB of IRAM.

**Completed below:** the fixed-offset descriptor-cut sweep tested cuts 24/28/32/33/36/40 in matched shared, separate, SRAM, and single-descriptor controls.

## Paired radio-off fixed-offset descriptor-cut sweep — 2026-12-04

The [standalone specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-fixed-offset-cut-sweep/README.md) held burst at 32 bytes and the shared second destination at offset 64, then tested six first-descriptor cuts. Both boards completed the paired three-repeat matrix: 156 trials, 96 PASS and 60 target FAIL. All SRAM conditions passed. PSRAM passed single-descriptor transfers and the aligned 32-byte cut; the other five tested PSRAM cuts failed in both separate and shared forms. All 78 cross-board paired condition/repeat rows matched in raw segment hashes and disposition; all 72 separate/shared comparisons matched in outcome and raw hashes.

At the shared destination, failing PSRAM segment 2 associated with source offset 32 for cuts 24/28 and offset 64 for cuts 33/36/40. Cut 32 passed with the full inter-segment gap unchanged. These are observed byte associations from finite radio-off memory copies, not proof of a specific hardware mechanism.

Attempt01 completed candidate app deployment but produced no capture matrix; both boards restored. Attempt02 failed S3-A post-flash capability verification after its app write, restored S3-A, and did not modify S3-B. Attempt03 is an S3-A one-repeat smoke only and remains separate. Attempt04 is the receipt-checked paired result. The [comparison Markdown](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.md) SHA-256 is `44DA814F489361F7CBC104BB013FF23C4E40F4C81F73B2D989082FEA5BFD210A`; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.json) SHA-256 is `590EFF2C7BA5B144DCF149D2EA5049E879B50303582E988C941F607F196C4474`. Candidate image SHA-256 `054B55EB7AB00FDE1C502F3AF4BE27AD9AC4D7A4E9442CAA1AE301671FD8E1A9`; build receipt SHA-256 `EF055B27512971C1E5689ABD6B64B487DA1E27D18DEAEA60BC9DD2B8205237CC`. Both boards restored to radio-off IQTEL2 and passed final preflight; no RF path ran.

**Completed below:** the paired 29–34-byte microcut sweep mapped the tested transition at one-byte spacing.

## Paired radio-off GDMA boundary microcut — 2026-12-04

The [standalone microcut specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-boundary-microcut-sweep/README.md) held burst at 32 bytes and shared second destination at offset 64, testing first cuts 29–34 with separate/shared allocation, PSRAM/SRAM, and single-descriptor controls. Attempt04 completed 156 trials across S3-A/COM16 and S3-B/COM27: 60 PASS and 96 target FAIL.

All 78 cross-board dispositions matched. Sixty pairs carried raw segment bytes and all 60 hash lists matched; 18 matching SRAM timeout pairs had no segment bytes. Separate/shared outcomes matched for 72/72 pairs; 54 byte-bearing pairs had matching raw hashes, while 18 timeout pairs had no bytes. There were no asymmetric raw-data pairs.

Shared PSRAM cuts 29/30/31 failed 6/6 each, associated segment 2 with source offset 32, and matched the predicted gap/segment pattern exactly. Cut 32 passed 6/6 with intact gap. Cuts 33/34 failed 6/6 each, with segment-2 candidate offset 64 but no exact predicted-pattern match. Raw records show 988 payload bytes from source offset 64, followed by four zeros and 27/26 untouched `0xA5` bytes; the captured source backing at indices 1052–1055 was `7A FD 80 03`. This repeated result is a byte-level signature, not an explanation of the hardware mechanism. Shared SRAM cuts 29–31 timed out before callbacks/EOF and produced no raw data; cuts 32–34 passed.

The [corrected receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.md) SHA-256 is `8E781CDF8A7C47C7D86D06FB4D38C4DBA42486E9073615FC4021A6119A24BCFF`; its JSON SHA-256 is `52725078CD32DE967EAEB20D32D9D2486AEAE2B3450815F85E65F127E4B5BA18`. The image SHA-256 is `7BA99B95B2A06B46048F93C304AB0D2C68DB44239C7A014750CD518DE54A4A3D`; build receipt SHA-256 is `6B6C0D79A0D9F692081FCCEC47701E23A407BBAA53204DB9B6445CBBAC1CA359`. Both boards restored app-only to IQTEL2 radio-off baseline and passed final preflight. No RF path ran. Attempts01–03 remain separately classified in the [attempt-dispositions record](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/attempt-dispositions.md).

**Completed below:** source backing beyond the TX descriptor was patterned and captured on both boards; it was not visible in the RX output.

## Paired GDMA source-tail boundary check — 2026-12-04

The radio-off v0.1.0 candidate completed the paired 26-condition matrix on S3-A/COM16 and S3-B/COM27 with three repeats per condition: 156 trials, 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched; all 60 byte-bearing cross-board segment-hash pairs matched. Both candidates were app-only installed and both boards were restored to IQTEL2 radio-off baseline with PASS final preflight.

The raw capture verifies the complete 4 KiB source backing in every run. The TX descriptor length remained 1,052 bytes; therefore its D0..EF source-tail pattern at offsets 1052–1115 was outside the declared TX transfer. In 60 PSRAM split trials, 804 candidate-tail byte positions were inspected. None matched the pattern. At cuts 29–31 the candidate positions contained zeros; at cuts 33/34 they contained four zeros and then untouched 0xA5 sentinels. This establishes no visible read beyond the declared TX descriptor in this profile; it does not test a deliberately extended TX continuation or determine why the destination contains zeros/sentinels.

The [authoritative v4 comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/physical-attempt01/derived-comparison-v4/derived-comparison.md) SHA-256 is 5A2073123247FA1E4A2ED24814C91F3BB390FD34C93C14856AE5F1EBEB9105E7; JSON SHA-256 is 900B54469DF0FEB2744858B9E44BCFC9F888B15ADBAEDB4C7C20DD842720084B. Candidate image SHA-256 is 754226840D39ED9652397BD50547BDECCC87A61F252032E16B30A7378E94A6DE; build receipt SHA-256 is 00215D0F00B866D0D6443E8DE98D689EBE29CC52241E45B80395DF49338F4FF8. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/attempt-dispositions.md) distinguishes commissioning from paired evidence and marks earlier derived reports superseded.

No Wi-Fi/PHY, RF receive, transmission, or streaming path ran.

**Next:** keep the RX descriptor matrix and 1,052-byte accounting fixed, then explicitly extend TX by the burst-rounding shortfall for the PSRAM split cells. Matched zero-extension and SRAM controls will show whether a transmitted continuation fills the candidate offset span.

## Fixed-RX TX-tail continuation specimen

The new radio-off specimen preserves 1,052-byte RX lengths and extends TX only for PSRAM two-descriptor splits. S3-A/COM16 smoke and the paired S3-A/S3-B three-repeat campaign completed; both devices were restored to the IQTEL2 baseline and passed final preflight. Across the 60 nonzero-extension PSRAM split trials, 804/804 candidate-tail byte positions and all 60 marker sequences matched the independent source fixture. This shows that the added TX continuation supplies the candidate bytes in this finite-copy profile. The 96 target FAIL outcomes remain as observed; marker-delivery trials fail the original logical payload check by design. The result does not identify the GDMA/cache/PSRAM mechanism or qualify RF acquisition.

The [v3 comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/derived-comparison-v3/derived-comparison.md) and [attempt dispositions](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/attempt-dispositions.md) retain the raw-receipt links and hashes. The source specimen and reproduction commands are in [gdma-eof-geometry-1052-tail-continuation](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-continuation/README.md).

## Fixed-cut TX-extension dose sweep — 2026-12-05

Physical attempt: [physical-attempt01](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/). S3-A/COM16 and S3-B/COM27 were independently preflighted as the enrolled 4 MiB-flash / 2 MiB-PSRAM specimens on the IQTEL2 radio-off baseline. Each board ran 108 conditions (36 conditions × 3 repetitions), then was restored app-only and passed final radio-off preflight.

The fixed geometry used a 1,052-byte RX total, 33/1,019 RX cuts, shared PSRAM destination offset 64, and 32-byte configured burst. TX extension 0–31 was swept only in shared PSRAM; four controls retained TX length 1,052. Across 192 extension trials, all six trials at each extension e showed exactly e bytes of the D0..EF source-tail pattern as an ordered prefix at candidate source offset 1,052 / destination segment offset 988. The 31-byte observed span at extension 31 is D0..EE. Raw tails show a repeatable suffix transition: extensions 0–4 retain 0xA5 after zero fill up to the next four-byte boundary; extensions 5–31 retain zeros after the exact marker prefix. It appears when TX length crosses 1,056 to 1,057 bytes; mechanism is unresolved. All dose target results remained FAIL; the three single-descriptor PSRAM / separate SRAM / shared SRAM controls passed all repeats, while separate-allocation PSRAM cut-33 failed all repeats. Each board recorded 9 PASS and 99 FAIL. Cross-board condition dispositions matched 108/108 and byte-bearing raw-segment hashes matched 108/108.

The [Markdown comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.md) SHA-256 is 9A77975FA2013179CD8DB31A4A157252E4CE3B20B6B443F2E56316C09358E55B; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.json) SHA-256 is F2D9EFD4A3EECE6EA1694441DAFB44766A456EE3EE92B92D187CB7C3EAA63114. Candidate image SHA-256: D4ED38D6E7EE00A79E70E155F5B51199CAFB7006FB91842388C2BE1A509979E7. Build receipt SHA-256: CE6E106F625A51C4558CE02D84EB672D063717A82A8FCADA2D9D40F4167F7670.

This is finite radio-off memory-to-memory GDMA evidence only. It does not locate the mechanism in GDMA, cache handling, PSRAM, or silicon and does not qualify RF reception. The follow-up holds geometry fixed and changes the full-destination prefill between 0xA5 and 0x5A at extensions 0, 4, 5, and 31, testing whether the suffix follows the canary or remains zero.

## GDMA destination-prefill crossover — 2026-12-05

Physical [attempt01](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/) completed on S3-A/COM16 and S3-B/COM27. Each board ran three repeats of eight conditions: TX extensions 0/4/5/31 crossed with 0xA5/0x5A prefill. RX remained 1,052 bytes at cuts 33/1,019; shared PSRAM second-descriptor offset was 64; configured burst was 32. All 48 target dispositions were FAIL, and all host-side record/allocation checks passed.

For each extension, all six trials across the boards showed an exact ordered marker prefix equal to the extension. The suffix follows the selected prefill at TX length 1,056 (27 bytes after extension 4), but contains 26 zeros at TX length 1,057 under both prefill patterns. Extension 0 has four zeros and 27 prefill bytes; extension 31 has no post-marker suffix. All 24 paired board/condition/repetition rows matched in the 31-byte candidate tail and SHA-256 of the full 1,152-byte destination allocation.

The [Markdown comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) SHA-256 is 2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555; the [JSON comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.json) SHA-256 is 6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125. Candidate image SHA-256: B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792. Build receipt SHA-256: E9572457535C5F14D8B0CC4E9A003A1874043380E7EE222C2C93F4C0E996A913. Both app-only restorations and final radio-off preflights passed. No RF path ran.

The prefill comparison shows the zero suffix at TX=1,057 is not the original 0xA5 value and is not the alternate 0x5A value. It cannot distinguish active zero writes from cache visibility or another memory-path effect. Next compare no-DMA canary preservation, explicit CPU zero write plus the same cache-sync sequence, and DMA while retaining the full allocation.

## GDMA destination-prefill controls — 2026-12-05

The paired [physical attempt](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/) used enrolled S3-A/COM16 and S3-B/COM27. Both passed preflight on the 4 MiB-flash / 2 MiB-PSRAM baseline. Each completed 24 records (eight cells × three repetitions), then restored the IQTEL2 application and passed final radio-off preflight. No Wi-Fi/PHY or RF path ran.

The as-run capture receipts are retained with result `INCONCLUSIVE`: the original analyzer expected a prefill scalar on the `gap` row despite the correct wire schema carrying gap bytes directly. The immutable raw receipts are [S3-A](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/S3-A/capture-S3-A.json) (SHA-256 `83211EA9EF983FA900E1A8CAF95F67ABB58C6EEC1CD5C760D8DA7730259D35F5`) and [S3-B](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/S3-B/capture-S3-B.json) (SHA-256 `56D6210C715DC1AC6B6DA3E40F27E54E37B37EEE75EBC9B49263B16036161EF1`). Corrected offline reanalysis validated all 24 rows per board and found identical full-allocation SHA-256 in all 24 paired condition/repetition rows. Per board the DMA cells remained 12 target FAIL; six NO_DMA and six CPU_ZERO control cells passed.

Read the [receipt-linked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/comparison.md) (Markdown SHA-256 `69E94AB6D6258F7F74550DF21C26A8D5391A7511DB4C37A3AFB08100009506D4`) and [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/comparison.json) (SHA-256 `0C6B4412FFADE1A56E19EA199E4E893564FEBFA39473A7D1F4898753F0119391`). Reanalysis receipts: [S3-A](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/reanalysis-S3-A.json), SHA-256 `409188B71D9814235C9B7E80ACE7AFC4803151AC2F169E366AA74FB168DC18CA`; [S3-B](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/reanalysis-S3-B.json), SHA-256 `61B850F2CDA821D9D70E4E9796B5C3CC21CB2AB08653F63AD21424A89E7AC576`.

Candidate app image SHA-256 is `C3B0F2AE68D1ADB2C55A6414A292611319ACB65A2A85979C8B2DE27E9F6E7938`. The [build receipt preserved as flashed](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/candidate-build-as-flashed.json) is SHA-256 `CEDD7CC035AE57F9CC1B579143EEA18BC4CF94ED07F9FC4CBD697742B8209F28`; the current regenerated receipt reflects the corrected host analyzer and is SHA-256 `8DC8BF2701DD425F0B68072DBFD578369D6D3CE5E3EB4276FBD132DE55B58D19`. Restore/final-preflight receipt pairs are retained for [S3-A](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/S3-A/) and [S3-B](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/S3-B/). The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/attempt-dispositions.md) records the original and corrected dispositions.

## GDMA destination-cache residency — paired result, 2026-12-05

The radio-off [cache-residency specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-cache-residency/README.md) completed the preregistered eight-condition matrix three times on each enrolled board, S3-A/COM16 and S3-B/COM27: 24 records per board and 48 physical trials total. Each candidate passed its identity/capability check. Both boards were restored app-only to the IQTEL2 baseline and passed final radio-off preflight.

For both boards, the 12 DMA target results remained FAIL, while six NO_DMA and six CPU_ZERO controls passed. All 24 paired board/condition/repetition rows matched in target disposition, warm/pre-M2C/post-M2C snapshots, and full 1,152-byte destination SHA-256. In DMA_WARM, all six pre-M2C windows retained their selected 0xA5/0x5A canary; post-M2C showed `D0 D1 D2 D3 D4` followed by 26 zero bytes. In DMA_COLD, each pre-M2C window already matched that post-M2C value. NO_DMA preserved the full canary window before and after sync; CPU_ZERO showed five canary bytes and 26 CPU-written zeros in both snapshots. These byte observations demonstrate a cache-residency effect on the CPU-visible pre-M2C view in this experiment. They do not identify the physical writer or the mechanism behind the zero suffix. The measured behavior agrees with Espressif's [ESP-IDF v5.5.5 ESP32-S3 memory synchronization contract](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/mm_sync.html), and the pinned implementation's line-range checks are recorded in the paired report.

The [Markdown report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md) SHA-256 is `769BF7040CC942DB7514D51353BFBBA52C4377513AB838A467CA9C58DAD059FC`; the [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.json) SHA-256 is `71FF8F0CAC10E860C8BDC640982E3F34F61204289D8D7A79B1D049BB63525454`. Raw capture hashes: [S3-A](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/S3-A/capture-S3-A.json) `D0A43F01F0F48235127F71DBA750E513DF9220391690B8E8281C77929D7AB0C0`; [S3-B](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/S3-B/capture-S3-B.json) `5497CC35F424005B68A737049F9ED805DF5D07189781A187DB6AA6B1A9603A56`.

The [build receipt preserved as flashed](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/candidate-build-as-flashed.json) SHA-256 is `4186C271D9CA3DBAB00C178F422D315ADF0071EEBB22DDE96CF963D4FCEDBC82`; candidate app image SHA-256 is `DF855DA37D28E6C466569EEBB6E15C5B023BA38C18A57D3A79CE17272391BA71`. Restore and final-preflight receipts are retained for [S3-A](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/S3-A/) and [S3-B](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/S3-B/); the [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/attempt-dispositions.md) marks attempt01 authoritative. Focused tests passed 48/48; the pinned IDF build succeeded. No Wi-Fi/PHY or RF path ran.

## Offline paired S3 IQS1 sample analysis - 2026-12-05

The [dependency-free analyzer](../specimens/s3-spool/analyze_iqs_samples.py) read both retained `.iqs` files, verified their SHA-256 values against the paired comparison and per-board receipts, decoded both exported SPH1 envelopes again, and required matching IQS1 frame CRCs, whole-stream CRCs, contiguous frame/sample indexes, signed 8-bit I-then-Q profile, and radio-off/restoration receipts. The exact pinned [ESP-SDR `iqs_put()` source](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L884-L903) confirms the signed clamp/shift and 8-bit I/Q byte order.

Neither capture had a component at -128 or +127. Both had 21 occupied I codes and 20 occupied Q codes. S3-A means were -3.2192 / -0.8872 LSB (I/Q) with 2.6254 LSB complex AC RMS; S3-B means were +0.1566 / -1.5498 LSB with 2.4456 LSB complex AC RMS. On 2,048-point, 50%-overlapped Hann complex Welch spectra with per-window mean removed, the strongest non-DC bin was +61.035 Hz on each file, at -47.020 / -48.368 dBFS/bin. This normalization is digital full-scale per-bin power, not dBm. These are separate ambient captures with slightly different sample counts and cannot establish a board-to-board receiver difference. Code occupancy entropy is not an ENOB estimate; the nominal 125 kcomplex-pair/s rate remains configuration-derived, not calibrated.

The [human report](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.md) SHA-256 is `D716BFE5B4443C389740FE290A71BB129E533F167B525B5B2B91613A4D5F1049`. The [machine report](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.json) SHA-256 is `FD6AC675216E2D09D30FB54FF8ECABAD127F0B994086BF24C387865A42AE68CB`. [S3-A spectrum](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/S3-A-spectrum.csv): `44997A5F718F10331BE7A6A0F03DE1161A05F3EE19662E66A8E531A841EEB453`; [S3-B spectrum](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/S3-B-spectrum.csv): `C3080B5FF361446F2B14F1342E6BF9F693A93B70FA04428A52E96DC135660A9C`. The [focused test module](../tests/test_s3_spool_iqs_sample_analysis.py) passed 4/4 synthetic checks; its SHA-256 is `DB7ADA2AC1449B8D8170AB08CF7C7119880348FF04C3F671B18ED87EC29A45AC`. Analyzer SHA-256 is `8180BD2119E89B735384D8EAD9B49672B02F192C62FBEFD99225C8A9866CA18B`. The existing envelope, paired-comparison, and new sample-analysis suites passed 18/18 together. No board was accessed for this analysis.

The sample-level diagnostics contain no sequence gap or clipping indication that would justify the proposed bank-handoff trace. The next physical receive specimen should use a single repeatable, bounded ISM-band stimulus in source-off/source-on pairs and counterbalanced S3 order; keep conclusions relative unless the stimulus is independently measured.

## Paired finite S3 PSRAM spool replication — 2026-12-05

The [paired spool runner](../specimens/s3-spool/run_paired_replication.ps1) validated the pinned 675,936-byte app (SHA-256 `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`), preflighted both enrolled radio-off baselines, installed app-only on COM16/S3-A and COM27/S3-B, executed one bounded 4.5 s receive-only capture per board at 2.412 GHz, exported IQS1 after stopping RX, and restored each board to the app-only IQTEL2 baseline. Both post-capture SAFEINFO states reported radio off; each final preflight passed.

S3-A captured 1,099 frames / 562,617 complex pairs in 4,500,947 µs; S3-B captured 1,099 frames / 562,616 pairs in 4,500,935 µs. Both reported zero drops and overflows, all guard checks and CRC validation passed, and the IQS1 artifacts matched their receipt lengths and SHA-256 values. Deferred export was 1,156,146 B in 4.594 s (251.7 kB/s apparent) on S3-A and 1,156,144 B in 4.609 s (250.8 kB/s apparent) on S3-B. The rate includes protocol and host handling; it is not continuous USB-IQ goodput. The configured 125 kcomplex-pair/s cadence and ambient sample codes are not calibrated time or RF measurements. These are separate ambient captures, not a matched waveform comparison.

The [Markdown comparison](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.md) and [JSON comparison](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json) were regenerated by the dependency-free [receipt analyzer](../specimens/s3-spool/analyze_paired_replication.py). The report contains hashes for candidate/build receipt, IQS1 and spool files, capture receipts, candidate writes, restores and final preflights. The [attempt ledger](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/attempt-dispositions.md) records attempt01 as PASS. Both boards are currently restored to baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`; no external source or TX path was used.

Source review of the pinned spool patch shows CPU `memcpy` into the PSRAM store, CPU CRC reads and CPU copies through the USB Serial/JTAG transmit FIFO. The spool pointer is not submitted to GDMA. The separate GDMA cache-residency experiment therefore does not establish a cache-sync need in this pipeline; M2C invalidation should be reserved for a future buffer that is actually written by DMA.

The [live-I/Q source audit](../research/S3-LIVE-IQ-MEMORY-OWNERSHIP.md) traced the active S3 sample ring. It uses direct dump-register control and three banks at `0x3fcb0000`–`0x3fcdffff`; the official ESP32-S3 memory map places this range in Internal SRAM1. CPU code polls the write index, rotates banks and processes completed ranges. `receiver.c` declares `adctrig()` but the active S3 profile does not call it; no `gdma_*` or `esp_cache_msync()` call appears in the active capture files. This distinguishes the live acquisition memory path from the CPU-owned PSRAM spool and the separate GDMA-to-PSRAM probe. The firmware source diff SHA-256 is `506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE`; inspected file hashes and the official [ESP32-S3 TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=403) are in the audit.

The [Markdown comparison](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.md) SHA-256 is `59FF515D6115D1863913686843E53270A65BC7FE4D1FD92B93DF131D0F7546CC`; the [machine comparison](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.json) SHA-256 is `FC1E93C34E9401956797C59472AC96837FAF1933CA9DF950B79D044350F6BE20`. The [as-flashed candidate build receipt](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/candidate-build-as-flashed.json) SHA-256 is `8C152C358EE523713A316705D4D7E4AAC1961D1B01D02132E22E9BC690110512`; the [reproducible source build receipt](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/candidate-build-reproduction.json) SHA-256 is `C45A81F81E014040B389FD0F00487C2C0492D64837461F1C189884AC614B3CE7`. Candidate app image SHA-256 is `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`.

## S3 shared-barrier source-off baseline — 2026-12-05

The standalone [campaign runner](../specimens/s3-spool/run_concurrent_replication.ps1) positively enrolled COM16/S3-A and COM27/S3-B, preflighted both radio-off IQTEL2 baseline apps before writes, installed the pinned finite spool app-only on each board, and used a shared host barrier to start two bounded source-off capture transactions. Its `finally` path restored each attempted board and passed final radio-off preflight. The [attempt ledger](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/attempt-dispositions.md) records the disposition. COM12 was absent; all TX commands were absent and no transmission occurred.

Both captures passed 1,099 frames, guards `7`, zero drops/overflow, frame and stream CRCs, deferred export and discard. S3-A recorded 562,617 complex pairs over 4,500,945 µs; S3-B recorded 562,616 over 4,500,938 µs. The [pair receipt](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/pair-receipt.json) reports host command-send skew 103.8 µs, start-ack receipt skew 104.5 µs, RXIDLE receipt skew 7,203.5 µs, firmware-duration difference 7 µs, and 4,663.720 ms host serial-transaction overlap. Because firmware emits `SPOOL CAPTURE_STARTED` before `rx_radio_start()` and `RXIDLE` after shutdown, exact RF sample-edge overlap and phase/index alignment are not proven.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/comparison.md) has SHA-256 `6BE513E78A6F4BC2B3E9D04CFB1C51CCF0BB5261C2196063AACCE7828DD8190B`; its [machine JSON](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/comparison.json) is `1DB0012CA4034142707CC13B99EC7B1561E97D6ABBFDEF81CED917ECDFCFC28A`; the rederived pair receipt is `22C83B0C7F859C02A00E62B52E6B2379B6C40EAA868E266E5B59DFA33487AF8C`.

The [offline sample report](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/sample-analysis/sample-analysis.md) and [JSON](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/sample-analysis/sample-analysis.json) report complex AC RMS 3.129 LSB (S3-A) and 2.528 LSB (S3-B), plus strongest non-DC bins −61.035 Hz / −46.193 dBFS/bin and +61.035 Hz / −47.909 dBFS/bin. These are uncalibrated 8-bit ambient code statistics, not hardware mismatch or RF-level measurements. Sample clocks and phase were not aligned.

The exact app image is 675,936 bytes, SHA-256 `A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697`; both boards were restored to baseline app SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. Reproducible inputs and outputs are under `evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/`.

## Finite S3 250k/2s spool capture — 2026-12-05

The isolated [build script](../specimens/s3-spool/build-spool-250k2s.ps1) used pinned ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`. Static IRAM/data/BSS guards passed. The [675,952-byte candidate](../specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-250k2s-0.1.0.bin) SHA-256 is `69A30EC12A6DDF069BE98D4A4395E43C2B31BD9E9361406359CC52EBD4F4AA69`; build-receipt SHA-256 is `B7E705FFBCB8F7275DD09BAF05AFE1FB1A39040D5C502B7A36382541C20C8BDF`. It configures 16 MHz / 64 = 250,000 nominal complex pairs/s for 2,000 ms and predicts 500,000 pairs / 977 IQS1 frames within 1,262,400 bytes. The source patch preserves the original telemetry profile and linker layout guards.

The [COM27/S3-B physical attempt](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/) passed the enrolled baseline preflight, ROM identity check, app-only candidate write at `0x10000`, IQS1 capture/export/discard, baseline restore and final read-only radio-off preflight. Firmware reported 500,273 complex pairs / 2,001,097 µs, 978 frames, 1,027,930 IQS1 bytes, zero drops/overflows, valid frame and stream CRCs, and guard flags `7`. The complete 1,028,070-byte SPH1 export took 4.094 s (about 251 kB/s apparent for this host-handled finite export). That is about half the 500 kB/s payload rate required for continuous signed 8-bit I/Q at 250 kpair/s; this deferred export does not demonstrate live-stream margin. Both runtime spool admissions allocated 1,262,400 bytes and left 793,012 bytes free against a 262,144-byte minimum-free reserve; each IQS1 stream occupied about 81.4% of that capacity.

The S3-B physical and restore gates passed, but its first wrapper run exited `1` after restoration because the offline analyzer was invoked without its required `--attempt-dir`; manual reanalysis then passed. The [postprocessing amendment](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/postprocessing-amendment.json) preserves this distinction. The CLI was corrected before the S3-A run, whose runner completed end-to-end.

The [receipt-checked offline analysis](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/sample-analysis/single-capture-analysis.md) SHA-256 is `F75D4336B45110BB604D352B4D4D4E8C194D42C1DE0F932679AE5314E1AE82A6`; machine JSON SHA-256 is `9722FE78BC600F3F9F0B0238A34A34E1A4BBA2FC1541DF0756A34BF35747E2D0`. IQS1 SHA-256 is `630DFB61DB5AF3F28D30E598B9AD6D843D2BFEBB336D4C2E98825B0B93132A98`; SPH1 SHA-256 is `12BD90BD536EF2E51EC3A0F1855C43176C4F730E4A3C75BD5A7EFC977DC0B12F`. Sample analysis found 3.051 LSB complex AC RMS, no rail components and strongest non-DC bin +122.070 Hz / −47.256 dBFS/bin. This is an uncontrolled source-off ambient record, not signal identification, calibrated RF amplitude/sensitivity, ENOB, or proof of receiver mismatch. The configured rate is uncalibrated; no TX command was issued. S3-B finished on radio-off IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`; S3-A was not touched.

The [single-board campaign runner](../specimens/s3-spool/run_250k2s_capture.ps1) preserves the complete preflight/install/capture/restore chain. Attempt01 is retained as FAIL because its wrapper rejected the flash helper's string `0x10000` offset before capture. The candidate install and restore receipts passed, and a follow-up baseline preflight passed; the [amendment](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt01/receipt-amendment.json) records capture/RX/TX as NOT-RUN. The runner and analysis receipt validation now accept this serialized offset form.

The same exact app was independently installed/captured/restored on S3-A/COM16. It recorded 500,271 pairs / 2,001,092 µs and 1,027,926 IQS1 bytes. S3-B/COM27 recorded 500,273 / 2,001,097 and 1,027,930 bytes. Both had 978 frames, zero drops/overflows, guard flags `7`, successful export/discard, and passing radio-off restores. The [independent pair analyzer](../specimens/s3-spool/analyze_250k2s_pair.py) rechecks each physical, capture, sample-analysis, install and restore receipt, recomputes both raw capture analyses, then writes the [comparison JSON and Markdown](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/pair-comparison02/). The pair differs by 2 samples and 5 µs; both are sequential, independent runs and cannot be used for sample-edge or phase alignment. Their ambient source-off RMS values (3.342 / 3.051 LSB) and strongest bins (+122.070 Hz at −46.455 / −47.256 dBFS/bin) are digital observations, not a receiver-mismatch or calibrated RF comparison. Both boards finished on the IQTEL2 baseline SHA-256 above. No source transmitter or TX command was used; COM12 was absent from the live port inventory.

The pair comparison JSON SHA-256 is `AA95F5B78CBD65A921C710160E7EDF7307877AA527F9E35CE9FA21FAB553AC22`; Markdown SHA-256 is `40F624E57232EFDD5A8F62B4AD0DD47D7FBD0B71670FCE526B941B42D2383DB5`. The [attempt ledger](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/attempt-dispositions.md) preserves corrected wrapper failures separately from passing physical captures/restores. The focused envelope, capture-chain, sample-analysis, paired-capture and pair-comparison suites passed 25/25 tests. Python compilation, PowerShell parser validation and `git diff --check` also passed. The candidate is a finite PSRAM spool with deferred USB export; continuous capture, calibrated RF response and source-on comparison remain unverified.

## S3 spool-shaped PSRAM copy crossover — 2026-12-05

The isolated ESP-IDF 5.5.5 build produced [candidate app](../specimens/s3-spool-copy-crossover/artifacts/s3-spool-copy-crossover-0.1.0.bin), 206,816 bytes, SHA-256 `1CDFBE63B43A3FFA4B8ED60A9ECC6CC579BCC2D987CE4D034757B37799592A9B`. Its [build receipt](../specimens/s3-spool-copy-crossover/artifacts/build-receipt.json) SHA-256 is `98D6A108680FF911F28423279B388551844FB4D01758CA72D88240F22D1159A0`; the source-manifest SHA-256 is `4AD7046A7A02DEF53A020EF115B4401F85837BABA018A70C68C78BEA3C8B4C48`. Six focused host tests passed.

S3-A/COM16 physical-attempt02 passed 12 counterbalanced trials / 36 path rows at 240 MHz with 2 MiB quad PSRAM. Median results: CPU per-frame copies 354,385 µs / 3,261,995 B/s; per-frame AHB GDMA without bursts 385,841 µs / 2,996,062 B/s; eight-frame staging, 32-byte GDMA bursts and CPU tail 300,705 µs / 3,844,312 B/s. All data, frame CRC, stream CRC, guard and completion-callback checks passed. The staged path was 17.9% faster than CPU copies by median throughput in this one-board deterministic workload; no radio or RF path was initialized.

The [physical receipt](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/physical-receipt.json) SHA-256 is `F38673EB2BA6B8FBE263A7AF423F0A2AE9AE5A449AB441C1912A61F1522B2AD5`; the [serial transcript](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/serial-transcript.log) SHA-256 is `C59209E04380BEAE384BD79832C013AF99B763E42E6F2A71F0B17859BFAF0E4F`. The [machine analysis](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/analysis/copy-crossover-analysis.json) SHA-256 is `0922EAD443BD1A33B4208DA3626C4632E14C6044A14FA510FC9E8B7735A21E40`; its [Markdown report](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/analysis/copy-crossover-analysis.md) SHA-256 is `BE1809AEFB71A63A2CA1B47CDC06EFE3943B4C6A47EFE9B49B4698123A8BE0D1`. The [attempt ledger](../evidence/physical/auxiliary/s3-copy-crossover-20261205/attempt-dispositions.md) records attempt01's re-enumeration failure before `RUN` and its passing restore/final radio-off check. At this initial entry S3-B had not yet run; the later paired-replication record below supersedes that scope.

## COM12 read-only source reidentification — 2026-12-05

COM12/Board C was again identified as ESP8266EX with 26 MHz crystal and 4 MiB flash. Read-only INFO reported TX firmware 0.1.18, 80 MHz and radio off; `TX GATE?` returned `TG 0 0 0 0`. The [sanitized receipt](../evidence/physical/auxiliary/esp8266-com12-source-readonly-20261205.json) records the current state. No flash or RF command was issued. This supersedes the earlier live-inventory absence only for the current observation; exact source-image identity and bounded source-on admission are still open.

## S3 spool-shaped copy crossover — paired replication — 2026-12-05

The finite synthetic copy matrix passed independently on S3-A/COM16 and S3-B/COM27: 12 counterbalanced trials per board, 72 path rows total. All copies passed byte, frame CRC, stream CRC, guard and callback checks. Median rates (A / B) were CPU per-frame copies 3,261,995 / 3,261,981 B/s; per-frame AHB GDMA without bursts 2,996,062 / 2,996,078 B/s; and eight-frame internal staging followed by 32-byte-burst GDMA and CPU tail 3,844,312 / 3,844,254 B/s. The path ranking repeated on both boards and staged throughput differed by less than 0.002% between them. Both boards restored the app-only IQTEL2 baseline and passed final radio-off preflight.

The [receipt-checked paired report](../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.md) SHA-256 is `9FF58C0363C99378A7728304D652EA0B6085088DB781EAC0FD4808D6F28C3F9F`; the [machine JSON](../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.json) SHA-256 is `D0D2373DC447DCE021BC4FFB97F8D9B746805E9717AAD4D9D8038716AAF1E0D2`. It reanalyzes both raw logs and binds both candidate, build and restoration receipts. The [attempt ledger](../evidence/physical/auxiliary/s3-copy-crossover-20261205/attempt-dispositions.md) preserves the earlier S3-A pre-RUN enumeration failure. This replicated 17.9% staged-path advantage over CPU copying motivates a receive-spool prototype but does not prove receiver improvement or live-IQ continuity.

## S3 USB Serial/JTAG driver-ring paired bench — 2026-12-05

The isolated radio-off candidate was 157,136 bytes, SHA-256 `F85F7584F8B43B79393895D9A68A4856653E664B4F838E10C01DE06123520B76`. Its [build receipt](../specimens/s3-usb-driver-bench/artifacts/build-receipt.json) SHA-256 is `6AEB957CF28115E2D258002807AAEA88CF2E35B050A94039E12BCBC382ADE06E`. Both S3s passed enrolled IQTEL2 baseline preflight, ROM/flash identity, verified app-only candidate install at `0x10000`, READY/START/BEGIN handshake, host frame/data validation, IQTEL2 restore and final radio-off preflight. No RF command was issued.

Each board transferred 1,024,000 deterministic payload bytes in 250 CRC-checked frames; both raw bulk streams matched SHA-256 `3FB9EFC40F60ABA57569E867D99ED6E12125A464DDD96C8A5E4100D07EA10FA1` and decoded payload SHA-256 `E7F192C60C3D923DBF09EE8FC1441C1341D4523079BF381D703B5966BA3BE4FE`. Payload goodput was 254,986.835 B/s on S3-A and 254,972.651 B/s on S3-B. Producer times were 3,887,926 / 3,887,915 µs; residual `wait_tx_done()` drain was 128,107 µs on both.

The [paired Markdown report](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.md) SHA-256 is `9FF85467D0016F7D50A206BDEA54D375998FFF4DBB9512C3C3C6641183418DC4`; its [machine comparison](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.json) SHA-256 is `07AE2433E57F74BD76A2A3C1F3CF277B025E882DF609F29B0DA4841D8A52B53C`. The comparison analyzer SHA-256 is `35A8329A967E614AC42B62AF87C8AD53ADD91CA1A3BDC35E5F3509477454DF78`. See the [attempt ledger](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/attempt-dispositions.md) for per-board receipts and the raw completion-record retention limitation.

The finite payload goodput is about half the nominal 500 kB/s raw-I/Q requirement at 250 kcomplex-pair/s. This does not establish a continuous-stream limit because the test generates deterministic data rather than acquiring IQ. The earlier low-level spool FIFO export was about 251 kB/s apparent, but the framing and timers differ, so these close rates do not prove a driver-ring speedup. Neither run initialized the PSRAM receiver or RF.

## S3 callback-free raw-poll GDMA paired result — 2026-12-05

The [standalone specimen](../specimens/s3-spool-gdma-poll/README.md) passed an ESP-IDF 5.5.5 radio-off physical campaign on S3-A/COM16 and S3-B/COM27 using identical 195,200-byte app image SHA-256 `C1196940EBF47175559D2BB07C02C8502DDFF0B5D7B860115FC7379DD9D529A9`. Each board completed 12 counterbalanced CPU/GDMA pairs across a 1,156,004-byte deterministic workload (24 path rows per board, 137 raw-poll GDMA transfers per GDMA trial). End-to-end median goodput, including both cache-sync calls, was 13,645,317 / 7,804,984 B/s on S3-A and 13,644,593 / 7,804,984 B/s on S3-B for GDMA / CPU (1.7483× / 1.7482×). Copy-only medians are retained separately in the report.

Every GDMA trial showed 137 RX/TX DONE and EOF events, no DMA errors, returned CPU descriptor ownership, idle channels, valid bytes/CRC/guards, and zero terminal descriptor-empty status. Longest masked intervals were 0.743 ms for GDMA and 148.119 ms for the full CPU-copy path. Both candidate installs, transcript analyses, app-only IQTEL2 baseline restores, and final radio-off preflights passed; no RF command or Wi-Fi/PHY initialization occurred.

The [paired Markdown](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.md) SHA-256 is `F3138BA3D9520B99A8D4C142C1D308ACA6A678853C91E97064303A8A507CEA15`; [comparison JSON](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.json) SHA-256 is `E3FE3ED3B2152F25D843838D95BA877F449BC03A2FE638CAEEE410D34ACB6794`. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/attempt-dispositions.md) preserves all results, including S3-A attempt01, which installed the candidate but withheld `RUN` because the serial monitor missed SAFEINFO; baseline restore and final radio-off checks passed. The response to `INFO?` now repeats both SAFEINFO and ready.

Scope is synthetic internal-to-PSRAM memory copying, not I/Q capture or receiver performance. Next is a separate finite receive-spool implementation with a matched CPU-copy control and explicit cadence, loss, integrity, memory-reserve, and export measurements.

## Raw-LL manual descriptor-rearm GDMA — paired physical result — 2026-12-05

The independent [v0.1.0 specimen](../specimens/s3-spool-gdma-rawll/README.md) and watchdog-yield [v0.1.1 specimen](../specimens/s3-spool-gdma-rawll-0.1.1/README.md) each ran on S3-A/COM16 and S3-B/COM27. Both images were radio-off applications built with ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`; v0.1.1 is 195,824 bytes with image SHA-256 `5F1B7963E3E000E5F8190B29489156295A897D235CFD5CF9FA87A11C9AA8841E` and source-manifest SHA-256 `A2F6C9206ABE6BD5EC1956DD74ACD894E5BE7167E5B6D92D5F827E4F946D26E4`.

All four physical attempts passed baseline preflight, ROM identity and flash checks, candidate verification, 12 counterbalanced trials / 24 path rows, app-only baseline restore, and final radio-off preflight. Each GDMA path moved a deterministic 1,156,004-byte internal-to-PSRAM workload using 137 transfers of 8,416 bytes plus a CPU tail. Every raw-LL transfer reported RX/TX DONE and EOF, zero DMA errors, no RX descriptor-empty events, terminal EOF descriptor addresses, CPU ownership restored, idle channels, matching CRC and exact bytes, and intact guards. No radio initialization or RF command occurred.

Both boards reproduced median end-to-end goodput of 7,804,984 B/s for CPU per-frame copies and 13,935,986 B/s for raw-LL burst-32 GDMA including cache sync (1.785524×). Copy-only GDMA medians were 14,295,523.5 B/s (S3-A) and 14,295,519 B/s (S3-B). The median of each trial's maximum masked transfer was 135,555 cycles on S3-A and 135,552 cycles on S3-B (about 0.565 ms at 240 MHz). This extends the earlier raw-poll driver-wrapper test with descriptor rearm and raw MMIO start/status/stop under the masked path.

The original v0.1.0 transcripts each contained three non-fatal CPU0 `IDLE0` task-watchdog trigger events. Version 0.1.1 adds a one-tick yield between completed path rows and records watchdog lines in analysis. Both v0.1.1 transcripts report zero such events while per-path medians remain unchanged. The receipt-checking [pair comparison](../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/pair-comparison01/comparison.md) SHA-256 is `B98C3BB26F75DC5854731890BFE78485862BBD036E9AE0BB7F309DCF33DAA2EF`; machine JSON SHA-256 is `B863B7ACE972CD4BDA3A240B031CD6341118F0240BABA4BD247E5FA97A121E1F`.

This satisfies the radio-off raw-LL specimen gate for synthetic M2M only. It does not show receiver-spool gain, core-1 worker safety, radio timing preservation, I/Q acquisition quality, continuous sample capture, or end-to-end SDR throughput. The separate receiver call-context audit remains binding: proceed with a bounded internal-DRAM staging queue and measured-slack core-0 service prototype, with failures invalidating capture; do not call GDMA driver wrappers, wait on an ISR, allocate, or synchronize cache inside the masked capture path.

## Finite receiver IQ spool through GDMA to PSRAM — 2026-12-05

Candidate 0.1.3 built successfully from pinned ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`. Its 682,800-byte app image SHA-256 is `EA8865F2D0E3A99F45BBC72513EB3674803F5E66B5AFE2F195F524367EC68CED`; the hash-bound [build receipt](../specimens/s3-spool-gdma-rx/artifacts/build-receipt-0.1.3.json) records quad PSRAM at 40 MHz, a one-slot 8,416-byte GDMA batch, linker guards, and the IRAM service location.

S3-A/COM16 and S3-B/COM27 passed enrolled baseline preflight, ROM identity, app-only install at `0x10000`, finite CPU reference, GDMA capture, deferred export, discard, app-only baseline restore, and final radio-off preflight using the same candidate image. S3-A recorded 500,082 complex pairs in 977 frames over 2,000,333 µs; S3-B recorded 500,086 in 977 frames over 2,000,348 µs. Both had zero overflows/drops, guard flags `7`, 122 live batches, queue HWM `1`, and no DMA failures. Maximum transfer cycles were 135,017 / 135,011 and CPU-tail bytes 768 / 776. The [receipt-checked paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md) preserves both runs and CPU-reference comparisons. S3-A admission measured 57,280 B internal heap before and 48,388 B after GDMA setup. Per-board [physical receipts](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/) and [sample analyses](../specimens/s3-spool-gdma-rx/README.md) retain detailed evidence.

The progression preserves the failures: three-slot v0.1.0 required more internal heap than measured; two-slot v0.1.1 admitted GDMA but FIR setup failed with 39,940 B remaining; one-slot v0.1.2 performed 122 live batches and emitted a completion, but its 160-byte status buffer truncated the newline and the strict host parser rejected the fused line. Candidate 0.1.3 increased the buffer to 256 bytes and passed capture and export. All attempts restored the baseline and passed final radio-off preflight.

The four sample analyses are separate uncontrolled source-off ambient records (complex AC RMS ranges were 1.941–1.956 LSB on S3-A and 3.394–3.435 LSB on S3-B; all strongest non-DC bins were near −122.070 Hz). These are not calibrated RF responses or a valid board-noise comparison. The [first paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md), [second paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison02/comparison.md), and [receipt-checked repeatability analysis](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md) validate two CPU/GDMA rounds per board. The repeated GDMA count deltas were +2 pairs on S3-A and −3 on S3-B; all four runs retained 977 frames, 122 live batches, queue HWM 1, zero drops/overflows/DMA failures, guards `7`, and verified restores/final radio-off preflights.

Across the four deferred exports, raw IQS payload goodput was 250,982–251,905 B/s. The configured 250,000 complex-pairs/s signed-8-bit rate implies 500,000 B/s of raw payload, so the current export measurements do not support that rate as a live stream; no live continuous run was performed. A separate deterministic driver-ring benchmark observed about 255 kB/s but does not acquire IQ. The rate remains configured from 16 MHz / 64, not independently calibrated. No TX command or external source was used. See the [specimen record](../specimens/s3-spool-gdma-rx/README.md) for build recipes and continuation.

## Enrolled S3 radio-off preflight — 2026-12-05

The radio-off-only `--preflight-only` path positively resolved S3-A/COM16 and
S3-B/COM27 through the private enrollment map. On both boards, `SAFEINFO?`
reported radio off, Wi-Fi uninitialized/stopped, and TX not exposed; `VERSION?`
reported ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty`; and `CAPS`
listed the receive-only command set. Only `SAFEINFO?`, `VERSION?`, and `CAPS`
were sent. No frequency tune, RX session, RF transmission, or firmware write
occurred. The app image hash was not read from the targets. See the [S3-A
receipt](../evidence/physical/auxiliary/s3-read-only-preflight-20261205/s3-a-preflight.json)
(SHA-256 `6A8306C60B13E325F1B3B84F16A74FC8AA6426FD0C24D241B38005456FAED198`)
and [S3-B receipt](../evidence/physical/auxiliary/s3-read-only-preflight-20261205/s3-b-preflight.json)
(SHA-256 `A8563D39FC9AE3C65BC234F0BC6BC9983CD0FF929E4333B3C55A5185A37DA619`).

## Cross-family S3 IQS with bounded ESP8266 source — 2026-12-05

Read-only TX status probes on COM21 and COM24 timed out before identity; neither
sent ARM or START. A source-only preflight then verified COM12 live firmware as
ESP8266EX / `sdr8266-tx-fixed-2412` 0.1.18, 80 MHz, 4 MiB, radio off, with
`TG 0 0 0 0`. The public receipt omits unique IDs; the application image SHA
was not read. The [COM12 preflight](../evidence/physical/auxiliary/s3-4bit-source-preflight-20261205/board-c/source-preflight.json)
SHA-256 is `83A080DCB1BCEADCFCA2316C3724255CD9D6A4DB5C2B146B9C41B45443F561E0`.

The first cross-family run stopped at S3 receive admission because the existing
validator rejected the known optional `RX_IQS_TEL` capability; it did not open
the source port, and no RX/TX command ran. The [attempt01 receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt01/run-receipt.json)
SHA-256 is `0A3E74974049223AF5F17986D67D2654D1C95AD899499555D6BE503C28B87A91`.
The validator now requires all baseline capabilities and permits this one
known optional capability. The existing controller also accepts an explicit
`--source-port`, preserving its prior COM24 default.

Attempt02 ran S3-A/COM16 at 8-bit / 125 kcomplex-pairs/s for 4,500 ms while
COM12 sent five explicit 30 ms `RAWBURST_WINDOW` pulses on fixed channel 1 /
2412 MHz. All 5/5 pulse starts passed active-gate readback, automatic
`rawburst-window-complete`, operator-stop, and final `TG 0 0 0 0` checks. The
source profile reports `measured_rf_power=false`; its APWR/ASK codes do not
establish output power.

The transmitter control gate **PASSed** and the IQS continuity gate **FAILed**.
The receiver reported 1,098 CRC-valid frames / 562,097 received complex pairs
over 4,500,877 µs, one dropped frame, zero sequence gaps, and a single 512-pair
sample-index gap flagged on the final frame. From IQS configuration receipt to
the last host frame completion (4.5785 s), framed delivery was 252,251 B/s and
payload delivery 245,536 B/s. The [gap-aware analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/raw-iqs-analysis/raw-iqs-analysis.md)
reports complex AC RMS 4.5914 LSB over received samples and omits PSD because
the stream is discontinuous. These values do not attribute signal response to
the source and do not measure RF power, carrier accuracy, spectrum, sensitivity,
or regulatory compliance.

The hash-linked [run receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/run-receipt.json)
is `6FE7B4E815E81D2EF0E01E889B6BF2001A2F9DF6C8963609F864BD04EDE29F38`; the
raw [IQS1 stream](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/com16-iqs.iqs)
is `29E95FBB8A1183934738B334DB9468980D18A44FB419ED7B4C3098706D1FFB2D`.
Independent postflight queries confirmed COM12 and S3-A radio off: [source
receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/postflight-source/source-preflight.json)
(`23C909190307D3D0989F1377AD9BFAD376BF7C99CA0DC7FCE90E6B2C0632F920`) and
[receiver receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt02/postflight-receiver/s3-a-preflight.json)
(`50F8DE5A353EE15935CB54025D7E8222005F954A67F6B701B2BE56366433FA86`).
The planned 4-bit / 250 kpair/s mode and coordinated source pulse have now run
on S3-A/COM16. Their results and present timing limitations are recorded below.

## S3 4-bit IQS and repeated ESP8266 source pilot — 2026-12-05

The enrolled S3-A/COM16 radio-off preflight passed before a 3-second source-off
`RX IQS 3000 64 4 6` capture. It returned 750,206 pairs in 733 CRC-valid frames,
with zero sequence/index gaps, flags, or device drops. Payload / framed host
goodput was 246,386 / 253,127 B/s over 3.0448 s. Both SAFEINFO checks reported
radio off. The [preflight](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/preflight/s3-a-preflight.json)
SHA-256 is `E4A8393B23430E60D8F7C966623FA3679194E846392E0F370500C5031AA99F37`;
the [capture receipt](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/com16-iqs-baud2000000-experiment.json)
is `87CFA04FB984C23FC389580045AF1DB013F5EC4B6AEFDFEB658E9E9517884B1D`; raw
[IQS1](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/com16-iqs-4b_250ksps_baud2000000.iqs)
is `87E8411867E6E7884B01A04C51AC92A5C575A59C5DDB7D6C6A922293443AE631`.
Its [offline analysis](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/capture/analysis/raw-iqs-analysis.md)
SHA-256 is `B35853A2B3B17C17B182693C99D6EBB9677C006BFF1AF01D8340957238499ACC`.

Two more source-off captures bracketed the second bounded source-on run. They
each passed with 733 frames, zero loss, and about 246 kB/s payload goodput.
Across the three source-off captures, complex AC RMS was 0.1648, 0.1763 and
0.1092 LSB. The [between-run receipt](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/post-pilot/com16-iqs-baud2000000-experiment.json)
is `A132FB08E3B13EAE8FE3BD5BFCCA07D0C449BB205A3D2EDA19B0E2F12FA9C3D0`, with
raw stream `86235498D36E069029EF39C29F51E097BAC8A9ADE50DB48A9A511B0283D3C8A6`;
the [final control receipt](../evidence/physical/auxiliary/s3-iqs-4b-sourceoff-20261205/final-control/com16-iqs-baud2000000-experiment.json)
is `DB76B9CFAFA80904197ECA33A1ED9334DDAB3FC04E59A649D058B7136763E6F7`, with
raw stream `456652A3CFE39A666C56A5DDC05661E803F1E410F702494B735ACC2F55AA2663`.
The initial, between-run, and final analyses are separately retained under the
same evidence directory. These very low 4-bit ambient values occupy only two or
three component codes and are quantization-limited; they are not a sensitivity
or calibrated noise-floor result.

The explicit source-only preflight passed on COM12 before each pilot. Live INFO
reported ESP8266EX / `sdr8266-tx-fixed-2412` 0.1.18, 80 MHz, 4 MiB, radio off,
and `TG 0 0 0 0`; neither preflight sent ARM or START. The
[attempt03 preflight](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03-source-preflight/source-preflight.json)
SHA-256 is `E9D02AA378863DACAC78A42FD9396F6693B75B4AE6E5954550497F8F54BDCED8`;
the [attempt04 preflight](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04-source-preflight/source-preflight.json)
is `704A75F0393B635D5AE14582BEB32EC8E2AB405CF6B2857C0A0D83BA2D3383EF`.
Neither preflight reads the installed application image SHA-256.

The coordinated controller accepted `--iqs-decimation 64 --iqs-bits 4` while
keeping the sole S3 reader in its own thread. Attempts03 and 04 each ran a
4.5-second 250 kcomplex-pair/s IQS stream with five explicit 30 ms
`RAWBURST_WINDOW` pulses on channel 1 / 2412 MHz. Both transmitter controls
passed 5/5 active-gate readbacks, automatic completion, operator stop, and
final gate-off reads. Both IQS streams passed with 1,099 frames, 1,125,215 /
1,125,220 pairs, and zero CRC errors, gaps, flags, or device drops; the final
S3 and source status reported radio off. Host payload / framed goodput was
246,672 / 253,418 B/s and 246,650 / 253,395 B/s. The
[attempt03 receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/run-receipt.json)
SHA-256 is `D4F07BA28A9C2A8D05CF13CA6262A92B2BDCEBAB4DB6736F4290E5703AB2655D`;
its raw [IQS1](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/com16-iqs.iqs)
is `5890136549FA112CAA8C1C424F66E0981EE005B586AA1060F2C6C89E852C6E13` and
its [analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03/raw-iqs-analysis/raw-iqs-analysis.md)
is `8B51E8F18AE9206B842D1540810B1973B0FCB73049DD9E6641C61E29A69DC744`. The
[attempt04 receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/run-receipt.json)
is `4E3BD939C3E9C9F4A4EDA0CBECC47C133D40B5CFB4378410E2E4796ECD7DD18B`;
its raw [IQS1](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/com16-iqs.iqs)
is `E971CD51D5FEBF20A017ABF78ABDBEE83B77ADD6C47BBFB531EBE5F1D1F804F0` and
its [analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04/raw-iqs-analysis/raw-iqs-analysis.md)
is `3690CFDEB1909479C887A0B639E95D5F3BF21C8E16B668B51D1511029F51D821`.

The two source-on spectra repeat a candidate feature near +110 kHz: +110,229 Hz
at −21.153 dBFS/bin and +109,863 Hz at −20.997 dBFS/bin. Their complex AC RMS
was 0.9531 and 1.1211 LSB; the source-off controls were 0.1092–0.1763 LSB with
strongest bins near ±122 Hz. This is a provisional source-associated digital
response, not a confirmed carrier measurement. The sample rate is configured,
not calibrated; COM12 reports `measured_rf_power=false`; no RF power, sensitivity
or compliance claim follows.

The offline [event-window replay](../evidence/offline/s3-source-event-alignment-20261205/event-alignment.md)
revalidates the run receipts, input hashes, IQS1 framing, CRCs, sample-index
continuity, per-pulse automatic/operator radio-off checks, final source-off gate
state, paired gate-off controls, and receiver radio-off receipt. It computes
per-frame 1,024-sample FFT metrics by sample index rather than treating host
completion as sample time, and includes only whole FFT frames fully contained
within each event window. The event-specific TG-derived midpoint preceded the
`TX_STARTING` acknowledgement by 0.573–1.204 ms / 0.439–1.148 ms. The analyzer
evaluates both recorded onset markers across each of 16 hypothetical signed
first-sample offsets from −5 through +10 ms. All 5/5 source-on windows exceed
their paired gate-off median in both runs for both markers (320/320 paired
comparisons). At zero offset using `TX_STARTING` timing, source-on window
median peaks span 109,619–110,352 Hz and 10.96–20.31 LSB²/bin; each pulse
contains 5–7 fully-contained frames with nonzero target-band peak power. The
largest adjacent-control median is 0.0191 LSB²/bin. The zero OFF-window median
is an FFT metric after mean removal, not a calibrated noise floor.

On the configured 250 kpair/s timebase, the first-frame host completion
receipts give one-sided sample-zero epoch upper bounds of ≤14.9419 ms and
≤10.5097 ms; they do not measure the epoch or establish a lower bound. Median /
p95 host completion lag relative to nominal sample end was 42.7879 / 64.1170 ms
and 43.0927 / 64.2222 ms; these are transport delays, not target timestamps.
The offset sweep improves sample-domain event association but does not calibrate
sample epoch. The TG midpoint is inferred from a host query interval and
remaining-gate reply; its difference from the `TX_STARTING` acknowledgement is
not a measured uncertainty bound. Both markers are analyzed, but actual source
onset and pulse-duration error remain unbounded. The analysis does not
distinguish radiated RF from board, serial, shared-power, or host-mediated
coupling.

The reproducible [analyzer](../specimens/s3-rabbit-hole/tools/analyze_pilot_event_alignment.py)
produced [Markdown report](../evidence/offline/s3-source-event-alignment-20261205/event-alignment.md)
(SHA-256 `4BBABE8B13AC74CE28FDCF5311B0CD52F219CEC32F772CB8A0FD7C5305CCCDD4`),
[JSON](../evidence/offline/s3-source-event-alignment-20261205/event-alignment.json)
(SHA-256 `1538AD0F6936DE68426C21AC3DB586F1AC6D2E83CCE3495508BA381292D97A74`),
[event windows CSV](../evidence/offline/s3-source-event-alignment-20261205/event-windows.csv)
(`728254F04F6AFD372F598B32C86AAD1139A6DB2CFBDBB424E9F682D11EE96165`),
[per-frame CSV](../evidence/offline/s3-source-event-alignment-20261205/per-frame.csv)
(`B8BD285B39FC98C00F05BB9FB34DB62D0E59FFDD6526CD4F19C9426835E8D6E4`), and
[figure](../evidence/offline/s3-source-event-alignment-20261205/event-alignment.png)
(`B6571B023F616E87027B329AD2BD420620ED390D96F0615B2C5F85B9DDD46E29`). The
two input IQS1 SHA-256 values are `5890136549FA112CAA8C1C424F66E0981EE005B586AA1060F2C6C89E852C6E13`
and `E971CD51D5FEBF20A017ABF78ABDBEE83B77ADD6C47BBFB531EBE5F1D1F804F0`.

A separate read-only [source audit](../research/s3-iqs-target-epoch-hook-audit-20261205.md)
traced the IQS1 path from RX start through first sample materialization and
frame enqueue. It found no hardware sample-edge timestamp; the proposed
one-shot target hook would identify a software event only. That dated audit
was source-only; the later implementation and target results are recorded
below. Audit SHA-256:
`0305FFD83B3CE10DB26290140ACC830017D2F6617DEA62FC2FAEB5831D06D48A`.

## S3 IQTEL4 sample-epoch software event — 2026-12-05

The additive r9 image (`896711C5F90F0C91073AAD308D643B230174A40D3858DB66AA48D4FE057E266D`)
was installed app-only on enrolled S3-B / COM27 at `0x10000`; ROM identity,
4 MiB flash, image verification and post-install radio-off state passed. One
4.5 s source-off `RX IQSTEL` capture delivered 1,099 IQTEL4 records and 562,629
gap-free 8-bit I/Q pairs at the configured 125 kpair/s. IQTEL4 recorded
`t_start_us=20507360`, `iqs_index0_materialized_us=20508145`, a 785 µs
difference between target software events, with valid CRC and zero event drops.
This difference does not identify an RF sample aperture. Offline IQS1 replay
passed frame/CRC/index checks and found no loss. The strongest non-DC bin was
+61.035 Hz / −48.810 dBFS per bin on the configured rate axis; this is an
uncalibrated digital-code result, not RF level or sensitivity.

S3-B was then restored app-only to the qualified IQTEL2 baseline
(`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`). Final
read-only checks passed radio-off on S3-A / COM16 and S3-B / COM27. No TX or
external source transmission occurred. A subsequent counterbalanced two-board
r8/r9 crossover recorded four more receives: all four were loss-free, and the
same 785 µs software-event difference appeared on both r9 runs. Two runs per
variant do not attribute small transport variation to the hook or qualify rare
failure rates. See the [crossover comparison](../evidence/physical/auxiliary/s3-r8-r9-crossover-20261205/comparison.md),
[initial physical measurement with artifact hashes](../evidence/physical/auxiliary/s3-r9-epoch-20261205/measurement.md),
[capture receipt](../evidence/physical/auxiliary/s3-r9-epoch-20261205/capture-S3-B/com27-iqs-telemetry-experiment.json),
[offline IQS1 replay](../evidence/offline/s3-r9-epoch-20261205/S3-B/raw-iqs-analysis.md),
[install receipt](../evidence/physical/auxiliary/s3-r9-epoch-20261205/install-S3-B-candidate.json),
[restore receipt](../evidence/physical/auxiliary/s3-r9-epoch-20261205/restore-S3-B-baseline.json),
and [final board preflight](../evidence/physical/auxiliary/s3-r9-epoch-20261205/final-preflight-S3-B/s3-b-preflight.json).

## S3 IQTEL4 host/target software-clock bracket — 2026-12-05

Pinned r10 candidate (`742841F719F30828DEB7F80B922AC76D2A90F9D10FACC5153A7399CBA64AFE2C`)
added a compile-gated sequenced target timer query. A host exact-rational solver
retained all affine clock mappings consistent with 16 causal send/receive
brackets before and after a 4.5 s source-off receive on S3-B/COM27. The capture
passed with 1,099 frames / 562,627 contiguous 8-bit I/Q pairs, zero CRC/gap/drop
errors, and a 15,418-byte TX-queue high-water mark. The 787 µs target software
event interval maps to 786,863–787,055 ns host time; the two absolute host event
intervals remain about 796 µs wide. This maps software timer events only and
does not calibrate an RF/ADC aperture, sample rate, filter delay, or RF onset.

Candidate install, capture, clock analysis, app-only baseline restore, and
final radio-off preflight all passed. S3-A/COM16 passed a separate read-only
final baseline preflight. No transmitter command or RF transmission occurred.
See the [receipt-bound physical measurement](../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/measurement.md),
[physical receipt](../evidence/physical/auxiliary/s3-target-clock-brackets-20261205/S3-B/physical-attempt01/physical-receipt.json),
[r10 build receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r10.json),
[r10 patch](../specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r10.patch),
and [research note](../research/s3-target-host-clock-brackets-20261205.md).
Focused host tests passed (6 clock-bound tests and 37 IQTEL tests); the pinned
ESP-IDF build and static memory guards passed. Repeat bounded source-off runs
before making a repeatability claim; source-on sample epoch remains open.
