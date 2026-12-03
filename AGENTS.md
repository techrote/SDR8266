# Engineering instructions — SDR8266

## Mission
This is an experimental narrowband SDR research repository, not a production radio or unrestricted transmitter. Luna Max should follow issue #1 and the milestones in docs/ROADMAP.md. Deliver actual executable implementations, independent tests and reproducible artifacts, not status reports alone. Continue safe offline work if physical work is unavailable.

## Hardware and authority
The active continuation scope is three ESP8266EX/CH340 boards only: Board A (initially COM21), Board B (initially COM24), and Board C (initially COM12). Port names are transient locators; reidentify devices after enumeration changes and never infer chip family or board ownership from a COM number alone. The two ESP32-S3 boards used in dated historical experiments are outside the current physical scope: do not open, reset, flash, or operate COM16, COM27, or any S3 endpoint. Keep their dated results as historical evidence. The counterfeit Pico W / RP2040 plus ESP8285N08 is optional and is not part of the current batch; start with positive identity and read-only discovery only, reuse existing guarded RAM-only tooling and its recovery path, and ask before persistent firmware changes or new physical RF transmission. ESP8266 permission does not transfer to it. The original Board A/B flash backups were privately verified. Ordinary reversible flashing is authorized on all three ESP8266 boards; Board C did not require a backup. No OTP/security writes, new drivers, soldering, external wiring or unrelated hardware operations. No spending without approval.

## Current continuation device map — 2026-12-03

The historical initial locator mapping above is retained. After the operator
reconnected the mounted boards left-to-right, fresh firmware identification
confirms L=Board A on COM21, M=Board B on COM12, and R=Board C on COM24. The
2026-12-03 01:47 UTC and post-run 02:31 UTC identity/status/safe-off
preflights passed for all three. The lifecycle v2 experiment restored A's
exact prior image. Current profiles remain A RAWBURST 0.1.3 at 80 MHz, B
stopped TX 0.1.18, and C RAWBURST 0.1.5 at 160 MHz, all radio-off. The
post-run collection is
`evidence/physical/esp8266-ceiling-line-20261203/preflight-postrun-20261203T0231Z/`.
COM28 remains an unmatched CH340 and was not opened. COM16/COM27 and all S3
endpoints remain outside scope; the Pico was untouched. The user has confirmed
31 cm antenna-centre spacing, 29 cm PCB edge gap, common trace direction and
face-down boards; preserve these values without re-estimating them from photos.

## RF boundaries
Default to radio-disabled diagnostic firmware, synthetic fixtures, recorded replay, and offline DSP. RX experiments use authorized owned test sources and do not intercept or decode third-party communications. Check SDK initialization/calibration for unintended emission. The owner has explicitly authorized receiver capture and bounded custom transmission research on the three ESP8266 boards under issue #5's low-power, 2.4 GHz ISM-only scope. Reidentify each target and use only firmware paths already admitted for that specimen. Custom TX must start disabled, require an explicit operator action, enforce short duration limits, and pass tested stop/recovery behavior. Do not run automatic startup TX, uncontrolled sweeps, continuous unverified radiation, interference or transmissions outside that band/scope. A peer board may provide functional relative detection and comparative observations; it does not establish calibrated EIRP, spectral mask or regulatory compliance. End physical sessions with verified source-off and receiver-off states. Require independent calibrated RF measurement before making compliance or absolute-output claims. A successful two-board decode is not proof of lawful emissions.

## Implementation
Pin exact upstream commits, toolchains, board build settings and dependencies; verify licenses before copying. No blind execution of upstream sketches or downloads. References are read-only. Keep independently buildable candidates under specimens/<mission-id>/; share evidence utilities selectively, not a mandatory runtime. Keep host tools in tools/, models and synthetic fixtures in research/, and evidence metadata in evidence/ or scoped specimen directories. Avoid large binary blobs and private dumps; deliver large artifacts through CI releases/artifacts with hashes. Tests must establish meaningful positive and negative behavior. Hosted CI builds do not prove target execution.

## Delivery
One coherent mission branch and Draft/HOLD PR per milestone or clearly related implementation. Do not auto-merge or modify other repos. Use the evidence contract. Keep exact source, configuration and artifact identity and distinguish external reports, synthetic calculations, native execution, target compilation and measured physical results. Record FAIL/INCONCLUSIVE/BLOCKED/NOT-RUN honestly. Update the parent issue and catalogue with exact links and remaining gates. Preserve negative experiments and successful intermediate configurations.
