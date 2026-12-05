# Engineering instructions — SDR8266

## Mission
This is an experimental narrowband SDR research repository, not a production radio or unrestricted transmitter. Luna Max should follow issue #1 and the milestones in docs/ROADMAP.md. Deliver actual executable implementations, independent tests and reproducible artifacts, not status reports alone. Continue safe offline work if physical work is unavailable.

## Hardware and authority

**Active scope override, owner-confirmed 2026-12-04:** this campaign operates only the three positively identified ESP8266EX/CH340 development boards. The two ESP32-S3 boards are removed from scope: do not open, reset, flash or operate COM16, COM27, or any other S3 endpoint. S3 material in dated files is historical/read-only evidence and remains intact; earlier S3 activity does not create current S3 authorization. The counterfeit Pico W / ESP8285N08 hybrid is optional and is not part of the current batch; its narrower read-only-discovery and separate-approval boundary below still applies.

- Current physical aliases after the owner's left-to-right reconnect: Board A / left / initial locator COM21; Board B / middle / COM12; Board C / right / COM24. These are locators, not identity. Re-enumerate and positively identify all three before any physical action. The user's fixed layout is 31 cm antenna-centre-to-centre and 29 cm PCB-edge gap, same antenna-trace direction, boards facing down; keep historical environmental/cable covariates as reported and do not infer a geometry effect.

- Historical pre-reconnect role mapping (superseded by the owner-confirmed left-to-right reconnect above): Board A/left was COM21, Board B/middle was COM24 and Board C/right was COM12. USB port names are transient locators; reidentify after enumeration and never infer chip family or ownership from a COM number alone. A/B original flash backups were privately verified. Board C was authorized for flashing without a backup requirement.
- The 2026-12-04 11:44Z INFO-only refresh is historical: `evidence/physical/receiver-inference-002/device-state-refresh-20261204T114424Z.json` identifies A/COM21 as rawburst 0.1.3 at 80 MHz / 115200, B/COM12 as TX fixed 0.1.18 at 80 MHz / 115200, and C/COM24 as rawburst 0.1.5 at 160 MHz / 460800. All reported ESP8266EX / 4 MiB and radio-off. Board B passed available shutdown predicates except TX-clock readback remains unavailable; this is not independent RF-output evidence. Only INFO/INFO? was sent to selected ESP8266 ports; opening INFO may automatically reset a target.
- Passive inventory history is retained at `host-port-inventory-20261204T133126Z.json`, `host-port-inventory-20261204T135416Z.json`, `host-port-inventory-20261204T142013Z.json`, and `host-port-inventory-20261204T152713Z.json`. All list CH340 candidates COM12/21/24 plus unmatched COM28 and excluded S3-class COM16/27; the 15:27Z receipt records the owner report that all three Wemos data cables are on this PC. Passive receipts omit unique USB IDs, open no endpoints, and do not observe radio state. COM28 remains unmatched.
- The 17:52Z passive inventory and 17:53Z read-only identity/off refresh are historical. The latest passive inventory is `evidence/physical/receiver-inference-002/host-port-inventory-20261204T1834Z.json`; it lists CH340 candidates COM12/21/24/28 and excluded ESP32-S3-class COM16/27. The owner reconfirmed all three Wemos data cables are attached to this PC. COM28 remains unmatched; no unique USB IDs or radio state are recorded.
- Latest read-only identity/off refresh: `evidence/physical/receiver-inference-002/device-state-refresh-20261204T1834Z.json` PASS at 18:33Z on A/COM21 rawburst 0.1.3 / 80 MHz / 115200, B/COM12 TX-fixed 0.1.18 / 80 MHz / 115200, and C/COM24 rawburst 0.1.5 / 160 MHz / 460800. All identify ESP8266EX / 4 MiB and radio-off. Board B TX-clock readback remains unavailable. The 17:52Z candidate-role preflight attempt is retained as INCONCLUSIVE because Board C still runs rawburst .15; it did not capture, flash, arm or transmit. The 18:33Z INFO-only refresh is preparation evidence, not an operation-time check.
- Fresh 2026-12-04 19:32Z INFO-only identity/off refresh: `evidence/physical/receiver-inference-002/device-state-refresh-20261204T1933Z.json`, PASS. A/COM21 is rawburst .13 at 80 MHz / 115200, B/COM12 is TX fixed .18 at 80 MHz / 115200, and C/COM24 is rawburst .15 at 160 MHz / 460800; all ESP8266EX / 4 MiB and radio off. Board B TX-clock readback remains unavailable. Passive PySerial inventory at 19:33Z is `host-port-inventory-20261204T1933Z.json`: CH340 candidates COM12/21/24/28 and excluded S3-class COM16/27. COM28 remains unmatched. Only the three owner-mapped ESP8266 ports were opened for INFO; no flash, capture, arm, TX or RF measurement occurred.
- Fresh 2026-12-04 19:49Z passive inventory is `evidence/physical/receiver-inference-002/host-port-inventory-20261204T1949Z.json`. PySerial lists mapped CH340 candidates COM12/21/24, unmatched COM28, and excluded S3-class COM16/27. This endpoint enumeration opened no serial ports and observed no radio state. The 19:32Z INFO receipt remains the latest firmware/off observation; repeat selected-board identity/off checks immediately before physical work. Do not open COM28, COM16 or COM27.
- Earlier R5 candidate provisioning update (2026-12-04 22:36Z; superseded by the completed run below): fresh INFO identified A/COM21 rawburst .13, B/COM12 TX .18, and C/COM24 rawburst .15, all ESP8266EX/4 MiB/off. C .2.1 and B TX .19 installs passed exact full-image readback. The first runner attempt stopped before serial access because the C flash receipt omitted its build path. That receipt-contract issue was fixed, frozen, and exactly qualified before the later physical session. Preserve this as dated history; current physical results are in `research/iqest-source-association-001/RESULTS.md`.
- The latest completed raw-register physical batch is documented in `research/iqest-raw-register-replay-001/RESULTS.md`. The 15:28Z A/B/C INFO preflight and 15:32Z final identity receipts both PASS on A/COM21 rawburst 0.1.3 / 80 MHz / 115200, B/COM12 TX-fixed 0.1.18 / 80 MHz / 115200, and C/COM24 restored rawburst 0.1.5 / 160 MHz / 460800. All identify ESP8266EX / 4 MiB and radio off. Board B's TX-clock readback remains unavailable. Board C candidate and restoration full-image readbacks passed; all three finite receive captures shut down before transfer. No controlled TX occurred. These are the latest observed states, not a guarantee against later changes; re-enumerate and positively identify A/B/C immediately before any new physical action.
- Existing authorization for positively identified ESP8266 boards covers identification, ordinary reversible flashing, reset/recovery, receiver capture and bounded low-power custom transmission exclusively in the 2.4 GHz ISM band. Custom TX must start disabled, require an explicit operator action, enforce short duration limits, and have tested stop/recovery behavior. End physical sessions with verified source-off and receiver-off states. Distinguish firmware readback and relative peer reception from independently measured RF output.
- The hybrid's narrower scope begins with positive identity and read-only discovery using established recovery and RAM-only tooling. Request approval before persistent firmware changes or new physical RF transmission experiments on that specimen. ESP8266 authorization does not extend to the hybrid.
- No OTP/security changes, new drivers, soldering, additional wiring, unrelated device operations, third-party communication decoding or adjacent-repository edits. Keep private backups, credentials and unnecessary unique identifiers out of Git. Do not confuse ESP8266 and ESP8285 flash layouts. No spending without approval.

## Current continuation checkpoint — 2026-12-05 06:50Z

The initial `.002` buffered-reader physical smoke was blocked before capture
by baseline receipt-contract mismatches. The attempted runner opened no serial
port and no capture output directory; Board C had already been flashed with
the pinned `.2.2` candidate, then was restored to `.15` with exact full-image
readback. Fresh all-board identity/off verification passes. No capture or
controlled TX occurred. The active correction, root-cause receipts and next
execution gate are in
[`research/iqest-command-accept-timing-001/CONTINUATION.md`](research/iqest-command-accept-timing-001/CONTINUATION.md).

The host validator now matches actual A/B/C baud receipt fields and requires
Board B's bounded read-only `TX GATE?` response plus exact `INFO`, `TX GATE?`
command order. The `.002` freeze binds the baseline wrapper, implementation,
tests, imported `rawburst_capture.py` / `txcontrol.py` helpers and their tests;
hash-bound text inputs have canonical LF checkout rules. The 72-row scientific
plan hash is unchanged. Focused baseline-identity, smoke-runner, source-freeze
and RX-reader checks pass 84/84; rawburst-capture and TX-control helper suites
pass 70/70. Freeze verification, Python compilation and `git diff --check`
pass. The source/evidence batch is locally verified but exact-head hosted
qualification remains pending. Keep PR #32 Draft/HOLD. Before another
candidate flash/capture, push the corrected branch, wait for exact-head push
and PR workflows, then take a fresh baseline/ROM/flash/readback chain. A fresh
read-only identity/off check at 06:41:49Z passed for A/left
COM21 rawburst .13, B/middle COM12 TX .18 with exact gate-off/shutdown checks,
and C/right COM24 rawburst .15; all report ESP8266EX/4 MiB. Passive inventory
at 06:42:21Z lists CH340 COM12/21/24, unmatched COM28 and excluded S3-class
COM16/27. Board B TX-clock readback remains unavailable. COM28 remains
unmatched; COM16/27 remain excluded and unopened.

## Previous continuation checkpoint — 2026-12-05 05:59Z (superseded by 06:50Z)

The active `.2.2` continuation is in
`research/iqest-command-accept-timing-001/CONTINUATION.md`. The completed
source-off batch remains PASS (12/12); the first session remains INCONCLUSIVE
and immutable. The `.002` one-capture buffered-reader runner/finalizer and
its source freeze are integrated; an independent read-only review found no
remaining readiness blocker. The regenerated freeze verifies and the focused
source-freeze, smoke-runner and reader suite passes 68/68 after correcting a
stale static plan-hash pin. The physical smoke remains NOT-RUN pending
exact-head hosted CI and fresh selected ESP8266 identity/off checks.

The latest passive scan is
`evidence/physical/receiver-inference-002/host-port-inventory-20261205T055331Z.json`.
It lists mapped CH340 candidates COM12/21/24, unmatched COM28 and excluded
S3-class COM16/27. All serial endpoints remained unopened; firmware and radio
state were not observed. The owner confirms all three Wemos data cables are
connected to this PC. Historical left-to-right aliases remain A/COM21,
B/COM12, C/COM24, but no current identity is inferred from the locators. Push
the committed integration to PR #32 and wait for exact-head push and PR
workflows before any physical operation. After both pass, refresh INFO/off on
only positively identified A/B/C, then follow the frozen baseline, ROM,
flash/readback, one-capture, replay, restoration and final-off sequence. Leave
COM28, COM16 and COM27 unopened; do not transmit.

## Previous continuation checkpoint — 2026-12-05 05:24Z (superseded by 05:59Z)

The active `.2.2` continuation and next executable action are recorded in
`research/iqest-command-accept-timing-001/CONTINUATION.md`. The 12-row frozen
source-off session remains PASS (12/12); its earlier session remains
INCONCLUSIVE and immutable. The host interruption-retention change remains
focused-tested; the RX host suite passes 36/36. New coverage includes synthetic
Ctrl+C between serial-read return and queue publication, interrupted acceptance
line draining, and an RX_END integration case that dispatches real SIGINT with
exactly-once partial-wire recovery and verified cleanup. The guarantee is
scoped to the selected `.2.2` buffered path; older non-early-ACK paths still
use raw pyserial. Python
compilation and `git diff --check` pass.

The fresh 05:24:14Z passive inventory is
`evidence/physical/receiver-inference-002/host-port-inventory-20261205T052414Z.json`.
It lists mapped CH340 candidates COM12/21/24, unmatched CH340 COM28, and
excluded S3-class COM16/27. All serial endpoints remained unopened; firmware
and radio state were not observed. The owner confirms all three Wemos data
cables are connected to this PC. Historical reconnect records map A/COM21,
B/COM12, C/COM24; re-identify only those selected boards before any operation
and leave COM28, COM16 and COM27 unopened. The buffered-reader physical smoke
remains NOT-RUN pending `.002` runner integration, exact-head hosted CI, and a
fresh identity/off preflight. PR #32 remains Draft/HOLD; no merge is authorized.

## Previous continuation checkpoint — 2026-12-05 05:15Z (superseded by 05:24Z)

The active `.2.2` continuation is in
`research/iqest-command-accept-timing-001/CONTINUATION.md`. The 12-row frozen
source-off session remains PASS (12/12); the earlier session remains
INCONCLUSIVE and immutable. Host interruption recovery is committed in
`08020f5b5d5d448fca0fbe78640a17eb9a5c358d`: retained line/capture transactions,
SIGINT deferral around default-main-thread pyserial reads, verified DISARM for
any attempted RX ARM/PREPARE without RX_END, attempt receipts, and pre-decode
`.partial.s26wire` persistence. Focused `tests.test_rxwire` passes 34/34,
Python compilation passes, and `git diff --check` passes. The unchanged `.2.2`
image is 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`; its
source-bound build receipt is
`evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`
(SHA-256 `A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209`);
target execution remains NOT-RUN.

The latest 05:10:41Z passive inventory is
`evidence/physical/receiver-inference-002/host-port-inventory-20261205T051041Z.json`.
It lists CH340 candidates COM12/21/24/28 and excluded S3-class COM16/27; all
endpoints stayed unopened and firmware/radio state was not observed. The owner
confirms all three Wemos USB data cables are connected to this PC. Historical
left-to-right identity records map A/COM21, B/COM12, C/COM24. COM28 remains
unmatched and unopened. Fresh INFO/off preflight for only A/B/C is required
immediately before any operation. The buffered-reader physical smoke is
NOT-RUN pending `.002` runner integration, exact-head CI, and that fresh
preflight. PR #32 remains Draft/HOLD; no merge is authorized.

## Earlier continuation checkpoint — 2026-12-05 (superseded by 05:15Z)

The `.2.2` source-off qualification is tracked in
`research/iqest-command-accept-timing-001/CONTINUATION.md` and `RESULTS.md`.
The first physical session remains INCONCLUSIVE: one integrity-passing capture
was saved, then a host ACK-receipt schema mismatch stopped the frozen 12-row
protocol. Its closeout preserves that result. A new, distinct second session
passed all 12 predeclared source-off capture gates and the independent
finalization/restoration path. Board C was restored with exact readback to
rawburst 0.1.5; the 03:01:46Z all-board INFO/off receipt passed for A/.13,
B TX/.18 gate-off, and C/.15. No controlled TX was commanded. The latest
passive PySerial inventory is at
`evidence/physical/receiver-inference-002/host-port-inventory-20261205T025633Z.json`;
COM28 remains unmatched, and COM16/COM27 remain excluded and unopened.
Exact-head hosted push and PR workflows passed on session head
`7d72ffb9fa8b54357389335a50e2e42041354f31`. The evidence/documentation commit
requires new exact-head checks before further physical operation. PR #32 remains
Draft/HOLD; no merge is authorized.

The capture-scoped buffered reader is implemented and its refreshed `.2.2`
build and memory-map receipts pass; focused local checks pass 52/52. The
03:59:31Z passive PnP inventory
`evidence/physical/receiver-inference-002/host-port-inventory-20261205T035930Z.json`
lists CH340 candidates COM12/21/24/28 and excluded S3-class COM16/27. No
endpoint was opened and no firmware/radio state was observed; the owner confirms
all three ESP8266 data cables are connected to this PC. A one-capture
source-off buffered-reader qualification is NOT-RUN pending its frozen runner,
exact-head CI, and fresh selected-board identity/off checks. The source-on 2 s
gate remains NOT-TESTED. Preserve PR #32 Draft/HOLD and do not merge it.

## RF boundaries
Default to radio-disabled diagnostic firmware, synthetic fixtures, recorded replay, and offline DSP. RX experiments use authorized owned test sources and do not intercept or decode third-party communications. Check SDK initialization/calibration for unintended emission. The owner has explicitly authorized receiver capture and bounded custom transmission research under issue #5's low-power, 2.4 GHz ISM-only scope. Reidentify each target and use only firmware paths already admitted for that specimen; Board B/middle/COM12 has prior bounded ASK source use documented and currently serves as a receive specimen. Custom-PHY experiments must start disabled, require explicit operator action, use a short hard duration limit, tested emergency stop, and safe-off behavior on timeout, reset, communication failure or disconnect. Do not run automatic startup TX, uncontrolled sweeps, continuous unverified radiation, interference or transmissions outside that band/scope. A peer board may provide functional relative detection and comparative observations as accepted in issue #5; it does not establish calibrated EIRP, spectral mask or regulatory compliance. Require independent calibrated RF measurement before making compliance or absolute-output claims. A successful two-board decode is not proof of lawful emissions.

## Implementation
Pin exact upstream commits, toolchains, board build settings and dependencies; verify licenses before copying. No blind execution of upstream sketches or downloads. References are read-only. Keep independently buildable candidates under specimens/<mission-id>/; share evidence utilities selectively, not a mandatory runtime. Keep host tools in tools/, models and synthetic fixtures in research/, and evidence metadata in evidence/ or scoped specimen directories. Avoid large binary blobs and private dumps; deliver large artifacts through CI releases/artifacts with hashes. Tests must establish meaningful positive and negative behavior. Hosted CI builds do not prove target execution.

## Delivery
One coherent mission branch and Draft/HOLD PR per milestone or clearly related implementation. Do not auto-merge or modify other repos. Use the evidence contract. Keep exact source, configuration and artifact identity and distinguish external reports, synthetic calculations, native execution, target compilation and measured physical results. Record FAIL/INCONCLUSIVE/BLOCKED/NOT-RUN honestly. Update the parent issue and catalogue with exact links and remaining gates. Preserve negative experiments and successful intermediate configurations.

## Superseded continuation — 2026-12-04 23:32Z (superseded 2026-12-05)

The current active experiment and executable next steps are recorded at
[`research/iqest-command-accept-timing-001/CONTINUATION.md`](research/iqest-command-accept-timing-001/CONTINUATION.md).
The dated R5 record below remains intact as historical evidence.

R5 source-association session ended **INCOMPLETE (5/72)** at its first failed
operational gate. Five captures passed acquisition integrity and independent
replay, but `a10-on` measured 218.787 ms from CAPTURE write to the complete
`RX_BEGIN_RAWREG` line against the frozen 200 ms bound. Do not retry or score
the partial run; scientific result is **NOT RUN**. See
[`research/iqest-source-association-001/RESULTS.md`](research/iqest-source-association-001/RESULTS.md)
and the immutable session at
`evidence/physical/iqest-source-association-001/r5-session-20261204T231356Z/`.

The candidate boards have been restored: A/left rawburst .13, B/middle TX .18,
C/right rawburst .15. Exact restoration readbacks and the separate INFO-only
postflight PASS are in the results record; all three report radio off. Board
B's TX-clock readback is unavailable. COM28 remains unmatched and unopened;
COM16/COM27 and all S3 endpoints remain out of scope and unopened.

Next implementation: expose an early receiver `RX_ACCEPT` event before finite
raw-register acquisition, retain a separately named post-acquisition header,
and measure host and CCOUNT intervals independently. First run a frozen,
bounded source-off timing qualification. Add a versioned Board C restore tool
and tests for the actual preflight schema without editing the old utility
fingerprinted by the R5 build receipt. Keep PR #31 Draft/HOLD and update issue
#1 / PR #31 after the current physical closeout record is committed.
