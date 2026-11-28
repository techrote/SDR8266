# SDR8266 implementation roadmap

The two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Board/backup identification; owner has authorized these two devices |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0; an owned source is required for physical stimulus |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows replay/spectrum/waterfall, tuning, audio demodulation/exports, plus bounded receiver-only finite capture | #4 for DSP; #3 for capture; continuous streaming is a later measured gate |
| M2 parallel | #5 TX | Offline feasibility, fail-closed controller, relative peer contrast and active-gate stop checks; owner authorized low-power 2.4 GHz ISM investigation | Keep modeled, standard Wi-Fi, and custom-PHY emissions distinct; no compliance claim from peer detection |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; #5 now has a bounded physical test but no calibrated RF qualification |
| M4 | #8 COMPARE | Replayed evidence, comparison with WiDAC/S3, curated specimens | First relevant evidence |

## Initial implementation status — 2026-11-28

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: both boards identified and privately backed up; both ran the diagnostic; deterministic serial passes through 460800 on A/B, and B additionally passes 921600 8N2 | [Initial handover](INITIAL-IMPLEMENTATION.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport) |
| #3 RX | PASS for finite IQ_EST acquisition and framing on both boards using the bounded owned channel-13 beacon fixture; calibrated/source-isolated performance remains INCONCLUSIVE | [RX specimen](../specimens/rx), [A/B replication report](RX-PHYSICAL-TEST.md), [latest A capture](../evidence/physical/rx/board-a-owned-ap-from-b-ch13-k12-20261128T065208Z.capture.json), [latest B capture](../evidence/physical/rx/board-b-owned-ap-from-a-ch13-k12-20261128T064932Z.capture.json) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates | [DSP receipt](../evidence/dsp/offline-qualification.json) |
| #5 TX | PASS for offline waveform quantization, target build, three-run relative estimator-RMS contrast and one firmware-observed active-gate ESTOP; INCONCLUSIVE for TX-clock state, calibrated output, spectrum and compliance | [Offline receipt](../evidence/offline/transmission-link.json), [TX firmware](../specimens/tx), [0.1.1 build receipt](../evidence/build/tx-toneburst-0.1.1.json), [physical result](../docs/TX-PHYSICAL-TEST.md) |
| #6 LINK | PASS for deterministic synthetic BPSK with CRC, timing, phase, CFO and seeded noise; physical framed data link NOT-RUN (Issue #5 tone detection is not a link) | [Offline receipt](../evidence/offline/transmission-link.json) |
| #7 WORKBENCH | PASS for recorded replay/DSP and finite receiver-only GUI capture with externally held source UART; continuous I/Q streaming NOT-RUN | [Workbench](../tools/workbench.py), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json), [RX report](RX-PHYSICAL-TEST.md) |
| #8 COMPARE | PARTIAL: two-board ESP8266 RX replication and pinned ESP32-S3 physical data are indexed; clean S3 I/Q converts and replays in the workbench. Same-stimulus RF, compute and memory comparisons remain NOT-RUN | [Comparison dossier](COMPARATIVE-INVESTIGATION.md), [machine-readable receipt](../evidence/comparison/esp8266-vs-esp32s3-20261128.json), [reference register](REFERENCES.md) |

## Follow-on progression
The initial campaign identified and privately backed up both boards, qualified their diagnostic serial paths, and installed receive and bounded fixture firmware. RX 0.1.1 was replicated on both boards using AP fixture 0.1.1. Each 1,024-result, k=12, channel-13 capture passed framing and terminal-ack checks with 16/16 valid frames, zero gaps/CRC errors, and an observed median of 8,475 cycles/result (9.440 k results/s). The role-swapped values are not a calibrated gain/sensitivity comparison. The AP source's 0 dBm SDK setting is not measured RF level. The earlier three-run custom-tone comparison showed a 19.61× minimum relative estimator-RMS contrast (25.85 dB), while TX 0.1.1 later passed one back-to-back active-gate ESTOP. AP fixture 0.1.2 now has a 30-second timer; its physical UART-held session/stop and automatic timeout are recorded. Issue #7 now has a finite GUI capture against that source, with zero framing gaps/errors and an external receipt overlapping the capture. Issue #8 now has an evidence-scoped comparison and a tested importer/replay path for the owner's clean 125 kS/s S3 capture. That is not a matched architecture benchmark: same-stimulus RF, compute, memory, calibrated output and continuous-audio comparison remain unqualified. Continue receiver characterization, DSP/link improvements and transmission research; preserve failed results and separate measurements from simulations.

## Experimental allocation
A: RX IQ_EST 0.1.1 is installed and reports radio-off after capture. B: TX toneburst 0.1.1 is installed; current shutdown checks pass and its tone path requires explicit arm and start commands. Original full-flash backups remain private and verified. Both use their existing USB serial connections; no electrical inter-board links. The AP beacon is a controlled RX stimulus, not a calibrated signal source. The earlier relative custom-tone comparison used Board B TX 0.1.0; a one-run active-gate ESTOP check passed with 0.1.1. No digital payload link or calibrated TX/RF compliance result has been run.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.
