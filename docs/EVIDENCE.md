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
| IQ_EST receiver candidate 0.1.0 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.0.json), [latest open-fixture capture](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T060652Z.capture.json), [analysis](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T060652Z.analysis.json) | PASS for decoder/replay tests | PASS | PASS for finite 1,024-result capture and serial framing; INCONCLUSIVE for calibrated/source-isolated receiver performance | 9.440 k results/s from 4,096-raw-sample estimator windows; 16/16 frames, zero CRC errors/gaps; not a raw ADC stream |
| Owned standard-Wi-Fi AP fixture 0.1.1 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.1.json), [source status receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS on Board B for acknowledged start/stop and startup/post-session radio-off | Hidden open channel 13 SoftAP beacon only; 10-second bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Offline DSP laboratory | #4 | [Python implementation](../python/sdr8266/dsp.py), [DSP receipt](../evidence/dsp/offline-qualification.json), [fixtures](../research/fixtures) | PASS | N/A | NOT-RUN | Deterministic synthetic audio/IQ only |
| Offline TX model and controller mock | #5 | [offline receipt](../evidence/offline/transmission-link.json) | PASS | N/A | NOT-RUN | No custom-PHY backend/output is connected; owner authorization is recorded, and no custom emission is claimed |
| Synthetic BPSK link | #6 | [offline receipt](../evidence/offline/transmission-link.json) | PASS | N/A | NOT-RUN | Seeded baseband channel only; no two-board data-link payload has been transmitted |
| Windows workbench | #7 | [workbench](../tools/workbench.py) | PASS for replay/DSP path | N/A | NOT-RUN for live I/Q | It can open recorded CF32; capture control is a separate CLI, not a live streaming UI |
| Matched ESP8266 / ESP32 comparison | #8 | [handover](INITIAL-IMPLEMENTATION.md) | INCONCLUSIVE | N/A | NOT-RUN | Only external ESP32-family context available |

The first physical receive capture used only the campaign's owned AP source; no 802.11 payload or third-party communication was decoded. The result qualifies finite estimator acquisition and framed serial transport, not attribution, sensitivity, absolute noise floor, or calibrated RF amplitude. Two startup attempts and one terminal-marker parser defect are retained as negative/inconclusive receipts before the final passing captures.

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.
