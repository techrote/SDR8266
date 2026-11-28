# SDR8266 implementation roadmap

The two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Board/backup identification; owner has authorized these two devices |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0; an owned source is required for physical stimulus |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows spectrum/waterfall, tuning within capture, audio demodulation and exports | #4 for DSP; #3 for live |
| M2 parallel | #5 TX | Offline feasibility and fail-closed experiment-control qualification; owner authorized low-power 2.4 GHz ISM investigation | Keep modeled, standard Wi-Fi, and custom-PHY emissions distinct; no compliance claim from the peer receiver |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; actual custom RF requires #5 physical approval |
| M4 | #8 COMPARE | Replayed evidence, comparison with WiDAC/S3, curated specimens | First relevant evidence |

## Initial implementation status — 2026-11-28

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: both boards identified and privately backed up; both ran the diagnostic; deterministic serial passes through 460800 on A/B, and B additionally passes 921600 8N2 | [Initial handover](INITIAL-IMPLEMENTATION.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport) |
| #3 RX | TARGET-BUILD PASS; Board A finite capture PASS using Board B's bounded owned channel-13 beacon fixture; calibrated/source-isolated performance remains INCONCLUSIVE | [RX specimen](../specimens/rx), [AP fixture](../specimens/ap-fixture), [latest capture](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T060652Z.capture.json), [analysis](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T060652Z.analysis.json) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates | [DSP receipt](../evidence/dsp/offline-qualification.json) |
| #5 TX | PASS for offline waveform quantization and inert interlock mock; custom-PHY physical test NOT-RUN; only standard Wi-Fi AP source used for RX | [Offline receipt](../evidence/offline/transmission-link.json), [AP fixture](../specimens/ap-fixture) |
| #6 LINK | PASS for deterministic synthetic BPSK with CRC, timing, phase, CFO and seeded noise; physical data link NOT-RUN | [Offline receipt](../evidence/offline/transmission-link.json) |
| #7 WORKBENCH | Native Windows replay-first application; recorded physical CF32 is available for replay, but capture control/live I/Q streaming is not in the GUI | [Workbench](../tools/workbench.py), [handover](INITIAL-IMPLEMENTATION.md) |
| #8 COMPARE | NOT-RUN as a matched physical experiment; external ESP32-S3 reports remain contextual | [Reference register](REFERENCES.md) |

## Follow-on progression
The initial campaign identified and privately backed up both boards, qualified their diagnostic serial paths, and then installed the RX candidate on A and a bounded standard-Wi-Fi AP source on B. A 1,024-result IQ_EST capture passed framing, gap and terminal-ack checks while the owned source's start/stop was acknowledged. Its measured cadence was 9.440 k results/s; the source's 0 dBm SDK setting is not a measured RF level. Continue with replay/workbench integration, repeated physical characterization, Board B receiver replication and separately controlled custom-PHY work. Preserve failed results and distinguish local measurements from upstream claims and offline calculations.

## Experimental allocation
A: RX IQ_EST 0.1.0 is installed and reports radio-off after capture. B: AP fixture 0.1.1 is installed and reports radio-off after capture; its 10-second open AP requires an explicit command. Original full-flash backups remain private and verified. Both use their existing serial USB connections; no electrical inter-board links. The AP beacon is a controlled RX stimulus, not a calibrated signal source. No custom-PHY TX, two-board data link, or matched Board B RX capture has been run.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.
