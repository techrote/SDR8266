# SDR8266-C2-DUAL-XTAL-RX-001 — Differential reference-clock laboratory

Status: PLAN / physical gates NOT-RUN — 2026-11-29. Principal [issue #17](https://github.com/techrote/SDR8266/issues/17); parent #1, comparative issue #8. Dedicated independent mission; existing ESP8266 boards, firmware, TX authority and active PRs are outside scope. Owner's concept: exploit both supported C2 crystal families as separate experimental baselines; begin with reversible firmware configuration mismatch, then examine physical substitutions and potential 5.8 GHz reception.

## Research question and evidence
Espressif documents 26 MHz and 40 MHz support from C2 revision v1.1; v0.0/v1.0 have XTAL-5948, so only 26 MHz is supported there. A later revision is necessary for a clean matched comparison. ESP-SDR's C2 build profile currently targets 26 MHz, and 40 MHz requires a matching rebuild. Upstream extended reception endpoints of approximately 1.85 and 2.95 GHz on a 26 MHz C2 are external observations, not local continuous-band coverage or sensitivity claims. Do not assume 40 MHz is already RF-qualified in ESP-SDR. Pin upstream [3ab3b65](https://github.com/ESPARGOS/esp-sdr/tree/3ab3b65bb62f2d9427ee33c2c3b627427e729294); inspect license and SDK binaries before any import. 

References:
- [C2 hardware design guide](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c2/schematic-checklist.html)
- [XTAL-5948](https://docs.espressif.com/projects/esp-chip-errata/en/latest/esp32c2/03-errata-description/esp32c2/crystal-40mhz-not-work.html)
- [Revision identification](https://docs.espressif.com/projects/esp-chip-errata/en/latest/esp32c2/01-chip-identification/index.html)
- [ESP-SDR C2 backend](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/esp32c2.md)
- [ESP-SDR upstream](https://github.com/ESPARGOS/esp-sdr/tree/3ab3b65bb62f2d9427ee33c2c3b627427e729294)
- [DigiKey procurement list](https://github.com/techrote/humagent/blob/main/notes/digikey-shopping.md)

## Hypotheses, not claims
- H0: correctly configured 26 and 40 MHz systems have equivalent achievable RF tuning after firmware compensation.
- H1: their reference divider, fractional-N resolution, VCO calibration, lock behavior, phase noise, spurs and actual sample cadence differ.
- H2: mismatched firmware causes a measurable RF translation in at least part of the tuning range; alternatives are auto-detection/correction, boot failure, no lock, unchanged physical VCO range or an ambiguous image.
- H3: the digital clock and RF reference assumptions can be isolated without compromising boot or host timing. Audit rtc_clk_xtal_freq_get/update and rtc_get_xtal and all relevant call sites; symbols alone do not establish a usable per-domain override. Track cached values and actual hardware dividers.
- H4: incremental nonstandard crystals may expand usable reception. A 52 MHz crystal is twice 26 MHz, but a PLL cannot move outside its physical VCO range merely because its reference changed. Alternative LO dividers, mixer harmonics and an external converter are separate hypotheses. Compare native 5 GHz ESP32-C5 as an optional independent control, not proof about C2.

## Experimental matrix
| Arm | Measured physical XTAL | Declared digital reference | PHY assumption | Intent |
|---|---:|---:|---:|---|
| A | 26 | 26 | 26 | supported control |
| B | 40 | 40 | 40 | supported control, v1.1+ |
| C | 26 | 40 | 40 | mismatched build, no soldering on 26 MHz board |
| D | 40 | 26 | 26 | mismatched build, no soldering on 40 MHz board |
| E | 26 | 26 | 40 | selective PHY-only mismatch, if technically separable |
| F | 40 | 40 | 26 | selective PHY-only mismatch, if technically separable |

All units MHz. C/D could be rejected at build, boot or runtime; report those as findings. No relaxation of normal installer protections: use separately named laboratory binaries, explicit manifests and owner-approved isolated fixtures only. C2 physical hardware is not yet identified or authorized. Read actual boot reference independently rather than relying on a firmware string or assumed board marking.

For subsequent owner-performed swaps, test 20, 24, 26, 32, 40, 48, 52 MHz (optional closer steps 25/27/30/36/38/42/44/50 after baseline). On each viable board, select 26 and 40 assumptions as separate experiments only where safe and feasible. Include restored controls; do not mix silicon revision, board variant, gain or RF path silently. Prefer multiple samples per supported baseline (at least two boards if available, three repeated captures per test point), within-board repeats and counterbalanced ordering. An illustrative fixed-ratio model f_RF' = f_RF * f_XTAL(actual)/f_XTAL(assumed) gives 26/40 = 0.65 and 40/26 = 1.53846. Scaling the external 1.85–2.95 GHz endpoints produces 1.2025–1.9175 and 2.846–4.538 GHz; neither interval is a measured or safe tuning range. At 52/26 the same model gives 3.7–5.9 GHz. A second-harmonic 2.9 GHz LO response is a distinct potential 5.8 GHz mechanism; balanced/quadrature front ends may reject even harmonics and lose valid I/Q. Do not conflate aliases, harmonic response and fundamental direct reception.

## Execution milestones
M0 — Offline archaeology: inventory exact IDF and ESP-SDR versions, licenses, boot/clock/PHY code, crystal detection and radio initialization side effects. Map digital PLL vs RF PLL vs sample clock, LO dividers, calibration boundaries, gain and raw capture buffer. Document which constraints are established by code versus inferred. Build host model that never presents calculated frequency as measured; test mismatched configurations, missing receipts, negative cases and ambiguity.

M1 — Stock qualification: independently build 26 and 40 MHz RX-only specimens in specimens/c2-dual-xtal-rx-001/; pin toolchains, archive manifest with silicon/flash/physical reference requirements, hash artifacts, preserve UART recovery. Owner identifies and authorizes each C2 before reversible flash or RF use. Keep a stock control unmodified. Confirm repeatable boot and radio-disabled status, calibrated external timing, serial integrity, bounded owned-source capture and safe return to radio off. A 40 MHz factory board is preferable to soldering merely to establish B; if unavailable report B blocked until owner-approved hardware change.

M2 — Whole-config mismatch: preflight only with radio disabled. Independently observe reset/boot, UART and timing; only proceed to finite shielded RX experiment if evidence and fixture gates pass. Separate bootloader, SDK and PHY declarations. Record whether firmware detects/corrects mismatch, refuses it or fails to start. Restore correct firmware after each arm.

M3 — PHY-selective reference: audit whether reference values are cached, derived or consumed through a shared accessor. Implement separately scoped, explicitly experimental override only if it is demonstrably separable and cannot escape the controlled RX-only fixture. Keep actual system clock and transport correctly configured. Fail closed on unknown revision/clock; no undocumented blind writes or guessed register addresses.

M4 — Hardware substitutions: owner measures footprint, verifies pad mapping, oscillator topology, load capacitance and ESR/drive requirements against actual parts; purchase is owner-controlled. Passive fundamental-mode four-pad 2016 (2.0 x 1.6 mm) or 2520 (2.5 x 2.0 mm), not active oscillators; provisional 8 pF is not established suitable. Compare startup margin, current, frequency and temperature before enabling RX. Separate external clock injection as later design review, not required initial work. No automatic voltage escalation. Modifications are owner-only and separately approved; retain original parts and rollback boards.

M5 — Receiver characterisation: compare matched reference arms and viable mismatches with independently calibrated, authorized owned test signals through a shielded/conducted setup. Establish LO response, useful endpoints, discontinuities, spurious/image behavior, source-power vs response, phase noise if instrument permits, gain and I/Q balance, sample cadence and usable bandwidth. Source-off and off-frequency controls, independent reference measurement and fundamental-versus-harmonic discrimination are mandatory. Only evaluate a 5.8 GHz claim using a calibrated 5.8 GHz source and controls that exclude fixture harmonics/images and leakage; if unavailable mark NOT-RUN. Do not infer absolute sensitivity or compliance from peer response.

M6 — Host integration and delivery: isolated capture importer, CF32 replay and existing workbench interface where useful. Preserve original sample representation, timebase, provenance, raw records and negative results. Treat ADC burst rate, sustained host rate and usable bandwidth as distinct. Provide comparative plots and uncertainty, exact binaries, tests and restore instructions. Draft/HOLD PR, independent review, no auto-merge.

## Physical safety and authority
No intentional DUT transmission, including misconfigured calibration TX; SDK PHY initialization can emit. Do not initialize an experimental radio without a validated shielded/conducted fixture, independent emission monitoring and owner authorization. Only owned signal sources and synthetic/replayed data; no third-party communications capture or decoding. Current ESP8266 permissions do not transfer to C2, nor authorize soldering, wiring, purchases or RF emissions. Radio-off boot, explicit finite session, timeout, host loss/reset fail-safe and independent shutdown check required. If containment or calibrated equipment is unavailable continue offline, record BLOCKED; no autonomous physical actions. Do not use existing live ESP8266 boards as uncontrolled stimulus.

## Evidence and admission
For every run: specimen identity, revision, board photo/footprint, measured physical crystal frequency and uncertainty, selected digital/PHY values, build/boot/SDK hashes, temperature, supply/current, hardware and clock configuration, independent timebase, RF fixture/calibration, gain, commanded vs independently measured RF, I/Q data and sample timing, control IDs, shutdown and restoration receipts, status (PASS/FAIL/INCONCLUSIVE/BLOCKED/NOT-RUN). Retain failed boot, failed lock and no-signal results. Internal VCO/lock telemetry is diagnostic only. CI builds and synthetic models do not establish physical RF success. Owner reviews before integration.

## Immediate next action
M0 and build/preflight planning can proceed without hardware. In parallel, owner inventories revision v1.1+ C2 SuperMinis, checks actual crystal footprint and load network, and obtains 26/40 MHz controls and staged substitutions from shopping list. No physical tests or purchases have occurred in this planning increment.
