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
For serial: deterministic bytes and checksum, throughput, drops, reconnect and framing corruption. For I/Q: synthetic known tone and sign/order test, sample cadence and gap evidence, PSD/noise/DC/image estimates, distinguish calibrated from relative values. For DSP: independent analytic/oracle fixtures, frequency/phase conventions, error/quality/latency metrics and negative cases. For audio: WAV rate/format, waveform alignment, fidelity, duration, gaps and conservative playback levels. For links: independent frame identity and conditional-vs-whole-stream error semantics. For physical custom RF, require the independent TX gate in #5 and actual measured fixture evidence; if unavailable, no physical custom emission and BLOCKED status.

## Initial catalogue

The first campaign implementation is in Draft/HOLD. Qualification is deliberately split by evidence class.

| Specimen | Mission | Source / artifact | Native | Target build | Physical | Notes |
|---|---|---|---|---|---|---|
| Foundation diagnostic 0.1.1 | #2 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-diag-0.1.1.json) | PASS | PASS | PASS on Board A; radio reports off | CH340 framing/goodput measured through 460800 baud; 921600 failed/inconclusive |
| IQ_EST receiver candidate 0.1.0 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.0.json), [startup receipt](../evidence/physical/rx/board-a-rx-startup-0.1.0.json) | PASS for decoder/replay tests | PASS | PASS for radio-off identity probe; BLOCKED for RF acquisition | No authorized owned RF source; no capture command run |
| Offline DSP laboratory | #4 | [Python implementation](../python/sdr8266/dsp.py), [DSP receipt](../evidence/dsp/offline-qualification.json), [fixtures](../research/fixtures) | PASS | N/A | NOT-RUN | Deterministic synthetic audio/IQ only |
| Offline TX model and controller mock | #5 | [offline receipt](../evidence/offline/transmission-link.json) | PASS | N/A | BLOCKED | No RF backend, output, or compliance claim |
| Synthetic BPSK link | #6 | [offline receipt](../evidence/offline/transmission-link.json) | PASS | N/A | BLOCKED | Seeded baseband channel only; no two-board RF link |
| Windows workbench | #7 | [workbench](../tools/workbench.py) | PASS for replay/DSP path | N/A | NOT-RUN for live I/Q | Diagnostic identity probe only; no live capture implementation |
| Matched ESP8266 / ESP32 comparison | #8 | [handover](INITIAL-IMPLEMENTATION.md) | INCONCLUSIVE | N/A | NOT-RUN | Only external ESP32-family context available |

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.
