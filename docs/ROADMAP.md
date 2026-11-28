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

## First Luna Max execution
Start #2 and #4, inspect the pinned references, establish an offline build environment and deterministic sample fixtures. When owner confirms physical board identities and flash permissions, bring up A; keep B unchanged until a distinct experiment needs it. Develop #3 and #7 using offline data while physical access is blocked. Prioritize usable capture/replay, objective sample measurements, and a real Windows receiver workbench. Work on #5 offline feasibility only until physical TX admission is proven. Do not spend the initial mission building a universal SDR runtime or pursuing an open-air demonstration.

## Experimental allocation
A: initial diagnostic then RX candidate. B: unchanged control, then independent replication or separately approved test source/link peer. Both use their existing serial USB connections; no electrical inter-board links. A/B allocations are proposals, not detected device identities. Where a safe owned stimulus cannot be supplied, report unqualified physical RX rather than claiming demodulation of unrelated traffic. Where an approved RF fixture cannot be supplied, retain physical TX/LINK BLOCKED.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.
