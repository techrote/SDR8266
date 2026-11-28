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

## Original native-radio execution track
Start #2 and #4, inspect the pinned references, establish an offline build environment and deterministic sample fixtures. When owner confirms physical board identities and flash permissions, bring up A; keep B unchanged until a distinct experiment needs it. Develop #3 and #7 using offline data while physical access is blocked. Prioritize usable capture/replay, objective sample measurements, and a real Windows receiver workbench. Work on #5 offline feasibility only until physical TX admission is proven. Do not spend the initial mission building a universal SDR runtime or pursuing an open-air demonstration.

## Experimental allocation
A: initial diagnostic then RX candidate. B: unchanged control, then independent replication or separately approved test source/link peer. Both use their existing serial USB connections; no electrical inter-board links. A/B allocations are proposals, not detected device identities. Where a safe owned stimulus cannot be supplied, report unqualified physical RX rather than claiming demodulation of unrelated traffic. Where an approved RF fixture cannot be supplied, retain physical TX/LINK BLOCKED.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.

## BYTEBANG, PAL and TAL track

[BYTEBANG-TV-001 (#10)](https://github.com/techrote/SDR8266/issues/10) adds independently buildable candidates in [Draft/HOLD PR #11](https://github.com/techrote/SDR8266/pull/11). This track preserves the native-radio implementation and qualification history in [PR #9](https://github.com/techrote/SDR8266/pull/9). No automatic merge or consolidation is implied.

Implemented scope: portable packed encoders, PAL625/50 monochrome timing, PAL-like progressive, configurable host TAL, three animated firmware scenes, nine host scenes, independent decoding, colour-line and one-bit audio models, finite radio payloads, CLI/TUI, Windows/Linux tests and four compiled firmware environments. Device execution and all independently observed physical signal classes remain NOT RUN.

| Proposed mission | Priority and reason | Prerequisite / acceptance |
|---|---|---|
| [#12 BYTEBANG-TV-PHYSICAL-001](https://github.com/techrote/SDR8266/issues/12) | First physical continuation: identify board/USB arrangements and qualify finite execution | Exact board-specific authority and hashes; USB telemetry remains separate from digital/analogue/RF/receiver measurement |
| [#13 BYTEBANG-OPTIMISATION-001](https://github.com/techrote/SDR8266/issues/13) | Resolve sustained rates, S3 frame-state continuity, DMA resource limits and SPI gaps | Measured target workloads and independent output observation before declaring default capacity |
| [#14 TAL-CHROMA-001](https://github.com/techrote/SDR8266/issues/14) | Lower-frequency TAL colour performs better in the current model; PAL burst/framing still incomplete | Independent acquisition, full PAL reference framing, consistent error metrics and preserved failures |
| [#15 TAL-WIDAC-001](https://github.com/techrote/SDR8266/issues/15) | Resolve acquisition and usable video payload transport separately from historical write-rate claims | Offline models first; explicit controlled RF authorization and suitable independent observation before emissions |

These issues are **NOT STARTED**. BYTEBANG-TV-001 does not authorize successors. TAL-VISIONS-001, BYTEBANG-AUDIO-001 and SDR8266-WORKBENCH-002 remain later directions: expand expressive scenes after measured rendering limits; improve one-bit audio after baseline filter/SD1 comparisons; consider a graphical interface after the terminal workflow has owner feedback. Integrated broadcast sound, full PAL colour, arbitrary sparse raster order and a universal runtime remain deferred.

The repository name stays SDR8266 even if later work emphasizes ESP32-S3. Maintain separately buildable specimens until measurements justify consolidation.
