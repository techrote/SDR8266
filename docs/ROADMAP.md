# SDR8266 implementation roadmap

The two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Owner supplies boards; explicit flash permission |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0 for physical work |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows spectrum/waterfall, tuning within capture, audio demodulation and exports | #4 for DSP; #3 for live |
| M2 parallel | #5 TX | Offline feasibility and fail-closed experiment-control qualification | Physical RF only with explicit lawful contained fixture and independent measurement gate |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; actual custom RF requires #5 physical approval |
| M4 | #8 COMPARE | Replayed evidence, comparison with WiDAC/S3, curated specimens | First relevant evidence |

## Initial implementation status — 2026-11-28

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: both boards identified and privately backed up; Board A radio-disabled diagnostic installed; Board A deterministic serial passes through 460800 baud | [Initial handover](INITIAL-IMPLEMENTATION.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport) |
| #3 RX | TARGET-BUILD PASS; Board A startup identity/radio-off probe PASS; PHYSICAL ACQUISITION BLOCKED without an authorized owned RF source | [RX specimen](../specimens/rx), [startup receipt](../evidence/physical/rx/board-a-rx-startup-0.1.0.json), [handover](INITIAL-IMPLEMENTATION.md) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates | [DSP receipt](../evidence/dsp/offline-qualification.json) |
| #5 TX | PASS for offline waveform quantization and inert interlock mock; physical RF BLOCKED pending contained fixture and independent measurement | [Offline receipt](../evidence/offline/transmission-link.json) |
| #6 LINK | PASS for deterministic synthetic BPSK with CRC, timing, phase, CFO and seeded noise; physical RF link BLOCKED | [Offline receipt](../evidence/offline/transmission-link.json) |
| #7 WORKBENCH | Native Windows replay-first application implemented; board identity only, no live I/Q stream | [Workbench](../tools/workbench.py), [handover](INITIAL-IMPLEMENTATION.md) |
| #8 COMPARE | NOT-RUN as a matched physical experiment; external ESP32-S3 reports remain contextual | [Reference register](REFERENCES.md) |

## Follow-on progression
The initial campaign has identified and privately backed up both boards, installed and verified the radio-disabled foundation diagnostic on A, and preserved B with its original contents. A temporary RX-candidate startup probe also passed; the diagnostic was restored afterward. Continue with replayable RX validation and offline DSP/workbench improvements while physical RF acquisition and custom TX remain gated on the controlled fixture and measurement paths in the issue checklists. Prioritize evidence from exact board captures and preserve failed results; do not turn upstream estimator rates or synthetic calculations into local measurements.

## Experimental allocation
A: foundation diagnostic is currently installed; the RX candidate was used for a startup probe and then replaced with the diagnostic again. B remains on its original firmware after private backup. Both use their existing serial USB connections; no electrical inter-board links. A/B allocations are proposals, not detected device identities. Where a safe owned stimulus cannot be supplied, report unqualified physical RX rather than claiming demodulation of unrelated traffic. Where an approved RF fixture cannot be supplied, retain physical TX/LINK BLOCKED.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.
