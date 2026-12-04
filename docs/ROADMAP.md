# SDR8266 implementation roadmap

## Active continuation scope — 2026-12-04

This campaign operates only the three positively identified ESP8266 boards.
The ESP32-S3 specimens and their dated work below remain historical, read-only
context; do not open, reset, flash, or operate any S3 endpoint. The Pico W /
ESP8285 hybrid is optional and is not part of the current batch; its separate
narrow authorization remains in `AGENTS.md`.

PR #22 was manually merged into PR #21 only after its four exact-head workflows
passed. Closeout epic #26 is completed and closed. PR #21 is still open
Draft/HOLD at head `091a2c5d335e352c4fa32676c0b267786b6e235e`, based on
`campaign/s3-spool-preparation` at `c3bc9bcd3965abac5e473c1eeee44645ece54b03`;
no further mergedown is authorized. PR #27 is an open Draft/HOLD child at
`da51a00dc3ff68b5121f7d1fa669edcd70a33927`, based on PR #21's head. Its push
qualification, PR qualification, and Windows/Linux receiver-inference
offline-laboratory workflows all pass at that exact head. The paired synthetic
phase result remains a score/threshold interaction and establishes no physical
RF phase response.

### Latest qualification and device refresh - 2026-12-04 11:44Z

At exact PR #28 baseline head `25af3f5bf7282a01483cef31e705c62e9a2346aa`,
push qualification 47324913722, PR qualification 47324921735, and the
Windows/Ubuntu offline-laboratory run 47324921732 all passed. The subsequent
passive PnP inventory implementation, real inventory receipt, identity receipt,
and closeout documentation are a follow-on change and need fresh exact-head
qualification before PR closeout.

The INFO-only [identity receipt](../evidence/physical/receiver-inference-002/device-state-refresh-20261204T114424Z.json)
(SHA-256 `aa08d4acb651ef95a516c7872795e5d60e9dfa7095681deacd5649478e393a89`)
reidentified A/COM21 as rawburst 0.1.3 at 80 MHz/115200, B/COM12 as TX fixed
0.1.18 at 80 MHz/115200, and C/COM24 as rawburst 0.1.5 at 160 MHz/460800.
All report ESP8266EX / 4 MiB / radio off. Board B's shutdown predicates pass,
but TX-clock readback remains unavailable. Only INFO/INFO? was sent to the
three selected endpoints; no reset command, flash, capture, seed, TX, or RF
measurement occurred. COM28, COM16 and COM27 were not opened.

The initial v2 [present-only PnP inventory](../evidence/physical/receiver-inference-002/host-port-inventory-20261204T114442Z.json)
(SHA-256 `0c1f5d15ed8d3c1f335eadb0a7bafca0b079ebb78a28ec92d38baa4411e60ebc`)
records CH340 candidates COM12/21/24/28 and excluded S3-class ports COM16/27.
Its new CLI invokes only `Get-PnpDevice -Class Ports -PresentOnly`, redacts
full PnP instance IDs, and never opens a serial endpoint. COM28 remains
unmatched; no Board A/B/C assignment is inferred from COM numbers. See
[HOST-PORT-INVENTORY.md](HOST-PORT-INVENTORY.md).

A v3 [privacy-refined PnP receipt](../evidence/physical/receiver-inference-002/host-port-inventory-20261204T121815Z.json)
(SHA-256 `858fa64f86b21b2df692eb0f1e8f946951e2a2acd6242724b115e796f36d2430`)
repeated the passive snapshot at 12:18Z. It again lists six ports, with four
CH340 candidates and two excluded S3-class devices. V3 discards friendly names
after extracting COM locators and distinguishes unopened serial endpoints from
radio state, which the inventory does not observe. Nine focused tests pass;
the current combined branch still needs fresh exact-head hosted checks.

### Current physical outcome — Board C/right E4 session

The frozen session ran once on 2026-12-04. Capture integrity is **PASS**:
36/36 rows were retained and individually validated, with no retry and receiver
disarm `PASS`. Preparation was `READY`; the original images were restored and
the postrun state receipt passed with A/B/C radio off. Board B's TX-clock
readback remains unavailable.

Physical receipt replay is **FAIL** (`radio_off_not_verified`): the live
restore classifier checked INFO/off, but its `restore_classify/verified`
journal entries omitted the radio-state proof fields required by the pinned
replay. The first rejection is Board A; B and C have the same omission. Session
finalization is **BLOCKED** and the preregistered profile-shape inference is
**NOT RUN**. Preserve the original journal and raw captures unchanged. The
[failure diagnostic](../evidence/physical/receiver-inference-002/session-builder/physical-replay-failure.json)
records the exact evidence hashes and reason. The prospective logger correction
in this branch has regression tests; because it changes registered source
bytes, it cannot be used to finalize this already-captured plan. No causal
claim is made about board/station, ceiling, steel rail or nearby current-carrying
cable effects. The focused live module passes 24 tests, including complete
fake restore replay through the pinned validator with and without Board B's
ESTOP/recheck path. The independent [capture-artifact audit](../evidence/physical/receiver-inference-002/session-builder/capture-artifact-audit.json)
passes all 252 direct manifest file hashes, 36 unique nested wire hashes and
36 row artifact checks. It found a separate stale `metadata_sha256` alias in
all 36 sidecars: the path matches the CF32 metadata file, but the generic hash
does not match its final enriched bytes. The prospective capture writer,
finalizer and independent replay oracle now agree on both aliases and have
focused regression tests. Focused module results are live 24, capture 7,
finalizer 24 and replay oracle 11. The full repository suite passed 895 tests
with 3 skipped before these new regressions. Baseline exact-head checks at
`25af3f5` pass; the inventory/docs follow-on still needs its own checks.

The owner's left-to-right board names are A, B and C; COM locators are
transient. The 08:54Z sanitized INFO-only [identity receipt](../evidence/physical/receiver-inference-002/device-state-refresh-20261204T0854Z.json)
(SHA-256 `49abd33a2fdd693855dc19638cb9a44f20e535f39296e8a1e96fa776d85436e4`)
reidentified A/COM21 as rawburst 0.1.3 / 80 MHz / 115200, B/COM12 as TX fixed
0.1.18 / 80 MHz / 115200, and C/COM24 as rawburst 0.1.5 / 160 MHz / 460800.
All reported ESP8266EX / 4 MiB / radio off. Board B's shutdown predicates
passed, while TX-clock readback remains unavailable. The 08:53Z present-only
[Ports-class inventory](../evidence/physical/receiver-inference-002/host-port-inventory-20261204T085309Z.json)
(SHA-256 `7cf66ac3c557ba01e9b865c2c642fa4a9388b8ac8ad688c2ec9e8670df8369f8`)
found CH340 candidates COM21/COM12/COM24 and unmatched COM28; COM16/COM27 are
excluded S3-class endpoints and were not opened. An earlier `Win32_SerialPort`
query missed the CH340 devices, so use the present-only Ports-class inventory
and the selected-device INFO preflight rather than that earlier result. The
physical layout is **31 cm antenna-centre-to-centre and 29 cm PCB edge gap**,
with antenna traces aligned. The operation-time identity/off-state preflight
is archived with the session; repeat it immediately before any future physical
batch.

The 11:04Z passive inventory is superseded for endpoint presence by the
11:44Z PnP receipt above. The post-qualification INFO-only identity and
radio-off preflight is complete on A/B/C; no COM28, COM16 or COM27 endpoint
was opened.

### Completed physical question — Board C/right E4 replication

The preregistered question is whether the E4 profile-shape result repeats with
Board C as the right-side receiver, Board B as the fixed source, and Board A
idle. This changes receiver identity and station together. It cannot isolate
board from propagation path. The exact 0.1.16 TX session image and 0.1.18
restore image remain pinned; Board C uses RX IQ_EST 0.1.10 and restores
rawburst 0.1.5; Board A remains rawburst 0.1.3 and idle. The ceiling, steel
rail and close parallel current-carrying cable are fixed environmental
covariates; do not claim their effects.

The offline session builder connects plan/seed admission, the 36-row capture
manifest, raw prepare/restore journals and terminals, device-state receipts,
finalization, and independent replay. Its output archives exact evidence input
bytes and output hashes; replay requires a separately obtained checkout whose
registered source hashes match the archived seed manifest. Text-source hashes
normalize CRLF to LF while firmware `.bin` hashes remain byte-exact, and the
builder rejects source drift before and after validation. The freeze correction
passed exact-head push qualification
[`47303048543`](https://github.com/techrote/SDR8266/actions/runs/47303048543),
PR qualification
[`47303056531`](https://github.com/techrote/SDR8266/actions/runs/47303056531),
and Windows/Ubuntu offline lab
[`47303056450`](https://github.com/techrote/SDR8266/actions/runs/47303056450)
at head `29debfc7e8b5a9dda6e148f209baded57b8d8f43`, based on
`091a2c5d335e352c4fa32676c0b267786b6e235e`.

A freeze attempt at that head generated a plan whose state said
`FROZEN_EXECUTABLE` while copied reason/open-gate text still said source review,
qualification, seed and plan generation were pending. Independent admission
review marked that package **NOT ADMITTED FOR PHYSICAL EXECUTION**; preserve its
five files unchanged and never use its seed. The corrective freezer derives
separate completed-freeze and operation-time gate lists, rejects stale text,
and requires hash-linked source-review plus exact-head workflow attestations
before drawing any seed. The rejected package and audit remain unchanged. The
replacement freeze package is recorded at
[`board-c-v2-session-20261204T093122Z`](../evidence/physical/receiver-inference-002/board-c-v2-session-20261204T093122Z/).
Its 36-row executable plan SHA is
`761dbf4197a5757313cf25f560cd958e022d9bceb30e4dd92684d382efc79333`, schedule
SHA `bc33f87d856826f3d76d2a9bcc3200d2d0e99ffb5b0a1f68e54e026fd5adf933`, and
detached seed-receipt SHA
`c3465b093dc132fb702d7af0b0dc80f25a5e4103d8e10d302557cdc48bad9ef1`.
Its separate byte-only plan/seed replay passed. This path verifies hash links
and regenerated schedule consistency but shares the registered finalizer and
schedule generator; it is not an independent schedule algorithm. Exact-head
reviewer/qualification fields are caller attestations; this code checks their
schema and hash links but cannot query GitHub or authenticate reviewer
identity. Replay cannot prove host CSPRNG origin.

The 08:46Z passive WMI snapshot omitted CH340 endpoints, but the 08:53Z
present-only Ports-class inventory found the selected CH340 locators and one
unmatched CH340 candidate; the owner confirmed all three data cables were
connected to this PC. The 08:54Z INFO receipt reidentified A/B/C and reported
radio off. These are baseline observations, not operation-time evidence. The
checked-in plan remains `DRAFT_NOT_EXECUTABLE`; its separate per-session
executable plan is frozen, while physical work remains **NOT-RUN** pending
package commit and exact-head requalification. Then re-enumerate and positively
identify A/B/C, verify exact original images, roles, baud and radio-off state,
record the plan/port-bound original-state receipt, prepare B/C only, require
READY terminal+journal evidence, and collect the fresh runtime preflight.
Physical execution must still pass the single 36-row no-retry capture,
restoration/readback/off-state, postrun receipt, archive finalization and
independent replay gates.

The D=16 residual phase/aperture grid and paired synthetic follow-up are
completed offline results. The paired replay uses phases `[0,16,32,48]`, a
60% primary aperture and fixed 40%/80% diagnostics. It reports no physical RF
response, calibrated false-positive rate, E4 meaning, or sample clock. See the
[paired result on PR #27](https://github.com/techrote/SDR8266/pull/27) and the
[earlier residual-grid analysis](../research/receiver-inference-002/RESULTS.md#e4-residual-timing-aperture-and-raw-window-phase-grid--2026-12-04).
Calibrated interpretation remains **NOT AVAILABLE**; models use stored-sample
coordinates only.

The original two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards; auxiliary specimens are recorded separately.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Board/backup identification; owner has authorized these two devices |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0; raw-burst image/map and bounded snapshots pass integrity gates; five TX 0.1.18 fixed-RX-LO scans have independent response-gate outcomes FAIL/PASS/FAIL/FAIL/FAIL (19:15–19:25), and the separate 20:07 cross-common-mode screen is scientifically INCONCLUSIVE; the TX 0.1.19 OOK scan passed bounded capture/recovery but remains INCONCLUSIVE for source correlation; the 48-capture ASK-level/OOK gate-off run also passed capture/recovery but did not meet its raw-code-energy association threshold (9/12 directional blocks; 0.143× control); calibration and continuous capture remain open |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows replay/spectrum/waterfall, tuning, audio demodulation/exports, plus bounded receiver-only finite capture | #4 for DSP; #3 for capture; continuous streaming is a later measured gate |
| M2 parallel | #5 TX | Offline feasibility, fail-closed controller, relative peer contrast and bounded 2.4 GHz ISM source tests; TX 0.1.18 one-shot gate and TX 0.1.19 fixed ASK/OOK windows physically exercised | Keep modeled, standard Wi-Fi, and custom-PHY emissions distinct; no calibrated RF or compliance claim from firmware readback or peer capture |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; #5 now has a bounded physical test but no calibrated RF qualification |
| M4 | #8 COMPARE | Replayed evidence, comparison with WiDAC/S3, curated specimens | Relevant ESP-SDR and DSP evidence is recorded; cross-family matched RF stimulus and direct memory comparisons remain open |

## Initial implementation status — updated 2026-11-30

The 2026-11-29 receiver crossover did not reproduce an earlier E4-positive long-code result: RX 0.1.15/TX 0.1.16, RX 0.1.10/TX 0.1.16, and the exact historical RX 0.1.10/TX 0.1.14 pair were all INCONCLUSIVE under the same bounded `k=11` / +8 comparison. RX 0.1.16 was then built and tested at D=15 with six interleaved source-off/active low-IF pairs: transport was complete and cycle-derived cadence was 13.8–14.4k complex records/s, but no coded frame or calibrated characteristic was established. A matched RX 0.1.17 160 MHz screen then delivered 25.3k/s active cadence versus 13.9k/s at 80 MHz (1.82x), with complete transport but no low-IF frame decode. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc) and [D=15 physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc). At that earlier point both boards reported radio off: Board A RX 0.1.16, AGC restored, 5,952 free heap bytes; Board B TX 0.1.16, shutdown checks passing. Hosted qualification for commit 2949ae5 passed both workflows: [push run 46280570191](https://github.com/techrote/SDR8266/actions/runs/46280570191) and [PR run 46280574880](https://github.com/techrote/SDR8266/actions/runs/46280574880), covering Windows host tests/offline qualification and all four ESP8266 builds. The older positive remains historical evidence and is not upgraded to reproducible reception.

The later gate-window campaign used Board A / COM21 as the source (TX 0.1.18) and Board B / COM24 as the rawburst receiver (0.1.1). It added finite source-gate observation and five separate offset scans, including opposite-sideband and away-from-DC comparisons; see the dated continuation below for individual results and the overall disposition.

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: original A/B pair identified and privately backed up; diagnostic and deterministic serial gates pass; radio-disabled 80 MHz FIR benchmark executed on both. Auxiliary COM12 / Board C passed three source-off 2,048-word CAP20 checks at 115,200 baud on rawburst 0.1.4 (median 71.949 kbit/s end-to-end effective payload rate); a later rawburst 0.1.5 / 460800 trial passed three captures with controlled COM24 30 ms pulses (median 175.304 kbit/s). The 2.4365x historical ratio remains confounded. A matched rawburst 0.1.5 source-off comparison at both baud rates passed all six integrity/off-state checks; median effective payload rates were 71.929 and 175.797 kbit/s, a descriptive 2.444x end-to-end ratio rather than pure UART goodput. | [Initial handover](INITIAL-IMPLEMENTATION.md), [compute test](COMPUTE-PHYSICAL-TEST.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched source-off comparison](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md) |
| #3 RX | PASS for finite IQ_EST capture, paired E4 integrity, fixed-profile decoding through E4 under tested settings, and D=15 low-IF transport/cadence; neither low-IF screen decoded a frame. The independent rawburst path passes static SRAM and bounded CAP20 integrity/recovery. Matched rawburst 0.1.3/0.1.4 80/160 MHz finite DONE-cadence runs passed 25 captures on each of Boards A and C; normalized wall-time ratios were 0.999990 and 1.000000. This qualifies finite request-to-DONE cadence, not the RF sample clock or continuous capture. COM12 previously added three 2,048-word 0.1.4/115200 source-off checks and a separate 0.1.5/460800 three-capture run with controlled COM24 30 ms pulses. The subsequent matched rawburst 0.1.5 source-off comparison held CPU, channel, count and acquisition path fixed while varying UART baud; all six captures passed CRC/count/guard and receiver radio-off checks. Median end-to-end effective payload rates were 71.929 kbit/s at 115200 and 175.797 kbit/s at 460800 (2.444x). The timing includes target capture and host scheduling, not just UART transfer; CAP20 content was not analyzed in that source-off transport comparison. A separate 14-capture COM12/COM24 phase-slope screen passed its predeclared sample-domain gate (minimum coherence 0.99636; group-median slope R² 0.95485), but remains one independent pairing screen with uncalibrated PLL and sample-rate scales. Five separate TX 0.1.18 RX-LO scans completed all scheduled capture/recovery checks; response dispositions are FAIL/PASS/FAIL/FAIL/FAIL. A separate fixed-TX +6 / RX +12,0,−12 screen passed 36/36 capture/recovery checks but is INCONCLUSIVE for symmetric near-DC spread. The 20:07 cross-common-mode screen passed 60/60 acquisition/gate/recovery checks but is scientifically INCONCLUSIVE: one +18 far control failed the 11/12 sign screen; both +6 MADs were elevated while −6 was ambiguous, and +6 median code RMS was much lower. The TX 0.1.19 OOK scan passed 96/96 bounded capture/recovery checks but its preregistered source-correlation criterion was not met (6/12 positive pairs at each +6 setting; 10/12 required). A separate ASK32/ASK63 versus controlled OOK gate-off scan passed 48/48 capture/recovery checks but remained INCONCLUSIVE (9/12 directional blocks; 0.143× control energy variation). Absolute frequency, RF sample-rate calibration, sensitivity, general CF32 demodulation and continuous capture remain open | [RX physical report](RX-PHYSICAL-TEST.md), [matched 80/160 comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json), [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [COM12 460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched COM12 source-off analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [five-scan disposition](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json), [20:07 analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json), [raw-burst investigation](ESPBOOM8266-RAWIQ.md), [specimen](../specimens/rawburst/README.md) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates; scalar float/Q15 FIR cost and numeric equivalence measured on both ESP8266 boards | [DSP receipt](../evidence/dsp/offline-qualification.json), [on-target compute test](COMPUTE-PHYSICAL-TEST.md) |
| #5 TX | PASS for bounded TX 0.1.18 `RAWBURST_WINDOW` build/flash/control: one-shot 30 ms source window, 100 ms independent SDK deadline, live gate-query admission, explicit stop, radio-off and TX PLL-center restoration. All five source-scan schedules also passed their individual completion/recovery checks. TX 0.1.19 target build and Board A status identity pass; symbol/gate telemetry and header-triggered source stop are implemented; the 96-capture OOK run passed bounded stop/recovery checks but source correlation remains INCONCLUSIVE. The follow-up 48-capture ASK-level/OOK control run also passed recovery but found no qualified raw-energy association. This does not qualify absolute RF frequency or output; ASK/APWR codes and PLL settings remain uncalibrated. RF power, spectrum, EIRP and compliance are NOT-RUN | [TX physical report](TX-PHYSICAL-TEST.md), [TX 0.1.18 build](../evidence/build/tx-fixed-2412-0.1.18.json), [image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin), [19:15 scan](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-run.json), [19:17 scan](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json), [19:21 scan](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json), [19:23 scan](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json), [19:25 scan](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) |
| #6 LINK | PASS for deterministic BPSK generation/replay with explicit synthetic error accounting and for the fixed ASK profile/settings already decoded through E4. The new D=15 test establishes a repeatable relative peer contrast only; it yields no decoded digital frame. Arbitrary physical payloads, broader rates, link margin and continuous communication remain INCONCLUSIVE/NOT-RUN | [Campaign tool](../tools/qualify_link_campaign.py), [campaign receipt](../evidence/offline/link-campaign.json), [physical ASK report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [D=15 screen](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [CF32 fixtures and per-frame replay reports](../research/fixtures/link-campaign) |
| #7 WORKBENCH | PASS for recorded replay/DSP, receipt/hash-checked direct CAP20 replay, and finite receiver-only GUI capture; 10 UI-state tests and 337 hosted host tests pass. CAP20 sample-rate assumption and unknown continuity/gaps are explicit; hosted geometry/replay-state qualification passes at 960×700 and 900×580 (plots 944×484 and 884×364), while local qualification also passes at 1180×760. Continuous streaming and screenshot-level visual QA remain NOT-RUN | [Workbench](../tools/workbench.py), [CAP20 loader](../python/sdr8266/rawburst_replay.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json), [RX report](RX-PHYSICAL-TEST.md) |
| #8 COMPARE | PARTIAL: source-linked ESP-SDR receive adaptation was exercised on COM16/COM27. Both delivered gap-free 8-bit complex IQS at 125 ksample/s for 1.5 s (~244 kB/s payload); 250 ksample/s produced gaps and 2–8 Mbaud virtual-COM settings did not raise the framed ceiling. The first opt-in S3 `RX IQSTEL` profile (1,536 telemetry records) failed on COM27 at `esp_wifi_init` with `ESP_ERR_NO_MEM`. The 1,200-record build (SHA-256 `3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`) passed radio initialization but produced no IQS frames or valid telemetry block; its IQSEND status detail was not retained. COM27 was restored app-only to WiDAC and radio-off status reverified. The telemetry-disabled profile delivered 4.5 s of gap-free 8-bit IQS (562,593 pairs, 248.8 kB/s). The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the original V4-pinned safe image and receipt remain unchanged. V3 source attribution is INCONCLUSIVE with no retry. V4 is frozen with source-off and mock gates passing; its physical attempt was BLOCKED before either port opened because COM16 was absent, so there was no source START. Finite CAP20 and sparse-spectrum results are separately recorded. A matched COM12 rawburst 0.1.5 source-off test measured 2.444x median end-to-end payload-rate improvement from 115200 to 460800 baud; this is not pure UART goodput, and its captures were not interpreted; a separate COM12 phase-slope screen is recorded under #3. The radio-off S3/ESP8266 FIR comparison matched the host oracle and gives workload-specific cycle ratios; broad DSP/modem performance, directly comparable memory and calibrated same-stimulus RF remain NOT-RUN | [ESP-SDR prior-art survey](../research/esp32s3-sdr-prior-art-20261130.md), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [S3 receive specimen](../specimens/s3-rabbit-hole/README.md), [S3 physical receipts](../evidence/physical/auxiliary/s3-rabbit-hole-20261130), [COM27 IQS results](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json), [COM27 telemetry failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json), [V4 gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json), [matched COM12 baud analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [COM27 1,200-record telemetry attempt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json), [COM27 IQTEL2 FIR failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json), [IQTEL2 build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json), [S3 FIR results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore checks](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [comparison dossier](COMPARATIVE-INVESTIGATION.md), [prior-art survey](PRIOR-ART.md), [ESP8266 compute report](COMPUTE-PHYSICAL-TEST.md), [reference register](REFERENCES.md) |

Issue #5 also has a bounded source-execution follow-up: COM24 / TX 0.1.18 completed three operator-started 30 ms channel-1 source pulses during the COM12 transport trial, with per-capture active-gate, TX-stop and radio-off readbacks passing. RF output and spectrum remain unmeasured; see the [dated TX record](TX-PHYSICAL-TEST.md#com24-bounded-source-pulses-during-com12-transport-trial--2026-11-30) and [source receipts](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

Hosted qualification for current integrated commit [`465379d`](https://github.com/techrote/SDR8266/commit/465379d) passed both `host-windows` and `firmware` jobs in [PR run 46343324681](https://github.com/techrote/SDR8266/actions/runs/46343324681). The firmware job built and qualified the rawburst 160 MHz image and SRAM map; this CI result does not substitute for the physical cadence measurements above. PR #16 remains open as Draft/HOLD.

## Rawburst timing update — 2026-11-30

The preregistered rawburst 0.1.2 full-range cadence scan passed all 24 capture
and shutdown-integrity checks but **FAILED** its relative timing gate (R²
0.967917; the 256- and 512-sample medians both measured 2,541 cycles). Board A
then ran rawburst 0.1.3. Its radio-off host-QPC CCOUNT calibration estimated
80.001407 MHz with R² 0.9999999990 and −7.19 ppm half-fit difference. A new
prospective 25-capture high-count scan on 0.1.3 **PASSED** the finite
1,024–2,048-word cadence gate: 2.00390625 CCOUNT cycles/requested CAP20 word,
R² 0.9999631, identical repeat values, and 0.263% maximum group-median
residual. This is finite capture/DONE scaling; the undocumented RF acquisition
clock and host-delivered sample rate remain unmeasured. Both boards passed
post-run radio-off checks. See the [physical RX report](RX-PHYSICAL-TEST.md#focused-high-count-cap20-cadence--2026-11-30),
[focused preregistration](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json),
[run](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-run.json),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-analysis.json),
and [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json).

## Same-board cadence replication — 2026-11-30 01:16 UTC

The focused rawburst 0.1.3 high-count cadence PASS repeated on Board A / COM21
with a new randomized schedule, using the same Board B / COM24 TX 0.1.18
source. All 25 captures and all 25 source-stop checks passed. The fit exactly
matched the first run (2.00390625 CCOUNT cycles/requested word, R²=0.9999631,
0.263% maximum group-median residual, block-slope CV=0); the minimum nominal
gate-budget margin through DONE was 21.664 ms. This is a same-pair temporal
replication, not a second receiver board. Absolute RF sample rate and exact
source overlap remain INCONCLUSIVE/conditional. See the [repeat analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json),
[preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json)
and [postflight identities](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

The local 2026-11-30 recheck passes the full 355-test host suite and Python
compileall. A fresh PlatformIO 6.2.0 build reproduced the installed rawburst
0.1.3 image byte-for-byte (284,304 bytes; SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`); image
checksum and linked SRAM layout both pass. Re-running the focused analyzer
hash-checked the original 52 artifacts and reproduced its PASS. Hosted
qualification for this branch update remains pending.

## Follow-on progression
The initial campaign identified and privately backed up both boards, qualified their diagnostic serial paths, and installed receive and bounded fixture firmware. RX 0.1.1 was first replicated on both boards using AP fixture 0.1.1; RX 0.1.3/AP fixture 0.1.4 then established longer finite captures on both receiver boards. RX 0.1.4 pairs each 64-result IQ frame with a 16-word E4 frame while preserving the IQ record format. Board A physically delivered 16/16 captures with 128/128 valid paired frames per capture at 9,380.863 IQ results/s and 2,345.216 E4 readings/s; 8/8 source stops were verified. The fixed custom-tone test has since been repeated with both RX specimens: minimum active/max-baseline IQ_EST ratios were 15.370× on Board A and 9.597× / 10.750× on Board B. This is repeatable relative peer response, while tone identity, calibrated sensitivity and E4 gate timing remain inconclusive. TX 0.1.1 also passed 2/2 firmware-observed active-gate ESTOP checks. No calibrated output, spectrum or compliance result exists. AP fixture 0.1.2's GUI session and timeout evidence remains recorded; fixture 0.1.4 adds verified opmode off-state observation and finite session budgets. Issue #8 remains a source-scoped comparison, not a matched architecture benchmark. Same-stimulus RF, compute/memory matching, calibrated output and continuous-audio comparison remain unqualified. Continue receiver characterization, DSP/link improvements and transmission research; preserve failed results and separate measurements from simulations.

Foundation diagnostic 0.1.3 adds an explicit radio-disabled float/Q15 FIR microbenchmark and rejects out-of-range trial counts on-device. Both ESP8266 boards independently measured the same 17-tap, 256-output kernel: median counts were 5,849,224 float / 472,566 Q15 cycles on A and 5,849,222 / 472,566 cycles on B (12.378× cycle ratio), with 0.354 LSB RMS and 0.963 LSB peak difference. See [the physical compute report](COMPUTE-PHYSICAL-TEST.md) and its paired receipts. The boards have been restored to RX IQ_EST 0.1.1 (A) and TX toneburst 0.1.1 (B), with radio-off status reports. This closes an initial embedded arithmetic cost gate; it is not a complete demodulator or ESP8266/ESP32 matched compute result.

## Experimental allocation
Allocation through 18:41 UTC was Board A / COM21 RX IQ_EST 0.1.16 and Board B / COM24 TX 0.1.16, both radio-off; those statuses and full-flash backup manifests are recorded in the linked historical receipts. The RX 0.1.16 D=15 screen delivered 512/1,024-sample low-IF blocks at about 13.8–14.4k records/s with valid transport and at least 7.70× relative active/source-off contrast, but no decoded frame. Earlier rawburst work included a center-RX nine-level fit failure, a fixed +12 pass on one board pairing and a role-reversed failure. Those scans remain separate historical outcomes. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc), [D=15 result](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [raw-burst results](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc), and earlier [RX-LO results](RX-PHYSICAL-TEST.md).

The later TX 0.1.18 window tests used Board A / COM21 as source and Board B / COM24 as rawburst 0.1.1 receiver; each bounded source schedule reported shutdown and PLL-center restoration, and each receiver capture returned radio-off. Four separate seven-offset scans and one six-offset scan completed all scheduled CAP20 and recovery checks. Their response gates are 19:15 **FAIL** (minimum coherence 0.998695; monotonic medians; R²=0.9490436), 19:17 **PASS** (0.9991074; monotonic medians; R²=0.9874818), 19:21 **FAIL** (0.9940574; group medians strictly monotonic increasing, but one TX +6 capture slope is sign-inconsistent at +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775), 19:23 opposite-sideband **FAIL** (minimum coherence 0.7800703, nonmonotonic medians, R²=0.3639067), and 19:25 away-from-DC **FAIL** (minimum coherence 0.9995202, one −9/−6 median inversion, R²=0.9266436). Do not pool scans. Because only one of five predeclared response gates passes, controlled-setting response as repeatable behavior is **INCONCLUSIVE**. The 30 ms window and live gate readback improve source-control evidence; they do not timestamp the internal raw-sample trigger. The 40 MS/s replay rate and requested PLL values are uncalibrated, so no absolute RF-frequency or output claim follows. The five exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) and [19:25](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) analysis receipts are retained separately. Both original full-flash backups remain private and manifest-verified.

## 2026-11-29 continuation — RX LO offset attribution

The rawburst 0.1.1 receiver-control build passed the pinned target build and linked SRAM-map gate. Its fixed-RX-LO scan completed 14/14 integrity-checked captures at Board A RX +12 and Board B TX −12..+6. The preregistered phase-slope gate passes narrowly (minimum coherence 0.99397, monotonic medians, R² 0.95366). This improves evidence that the finite raw-I/Q path responds to controlled requested source settings while avoiding the earlier near-DC region. Neither PLL request has physical readback, TX gate state is unknown at the instantaneous capture, and the replay rate remains assumed; no absolute RF or receiver performance limit is established. Board A was restored to RX 0.1.16 and Board B remains TX 0.1.16; both freshly report radio off. Next work should separate sample-clock / tone frequency calibration from short-record phase estimates, retain the new RX-offset specimen, and continue independent computational SDR, workbench, and comparative issues. Receipts and scope are in the [RX result](RX-PHYSICAL-TEST.md#rx-lo-offset-scan-result--2026-11-29-1820-1824-utc).

## 2026-11-29 continuation — TX 0.1.18 gate window and five-scan RX-LO result

The 0.1.17 admission probe failed closed before CAP20: gate-query RTT 4,461 µs left a conservative 2,239 µs at host reply versus the 2,500 µs minimum; receiver/source radio-off and PLL-center recovery checks passed. TX 0.1.18 was then built as a 289,728-byte image with SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`. It adds an explicitly started one-shot 30 ms rawburst source gate and separate 100 ms SDK deadline, plus the read-only gate query. A single 2,048-sample / 5,120-byte CAP20 transfer passed its integrity and shutdown checks; 4.025 ms query RTT left 23,307 µs conservative margin at reply and the host issued CAP20 0.0303 ms later. The measured 68.669 kbit/s includes target capture, framing and host scheduling. See [TX physical evidence](TX-PHYSICAL-TEST.md), [build receipt](../evidence/build/tx-fixed-2412-0.1.18.json), [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and exact [firmware image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

Three 14-capture RX-LO scans used source TX offsets −12, −9, −6, −3, 0, +3 and +6 twice each with rawburst RX offset +12. A fourth opposite-sideband scan requested RX −12 and TX −6..+12 twice each; a fifth away-from-DC scan returned to RX +12 and TX −12..+3. All 68 captures passed their individual transport and recovery checks, including gate admission and bounded source shutdown. Independent analyses give: 19:15 **FAIL** (minimum coherence 0.998695, monotonic medians, R²=0.9490436); 19:17 **PASS** (0.9991074, monotonic medians, R²=0.9874818); 19:21 **FAIL** (0.9940574, group medians strictly monotonic increasing, but one TX +6 capture is sign-inconsistent: +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775); 19:23 **FAIL** (0.7800703, nonmonotonic medians, R²=0.3639067); 19:25 **FAIL** (0.9995202, one −9/−6 median inversion, R²=0.9266436). The near-DC endpoints are candidate contributors to instability, not a verified cause: the away-from-DC scan also missed the full fit gate. The exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23 opposite-sideband](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json), and [19:25 away-from-DC](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) receipts remain separate. Do not pool the captures; repeatable controlled-setting response is **INCONCLUSIVE**. Earlier role-reversed failure remains independent evidence.

## 2026-11-29 continuation — fixed-TX receiver-offset spread comparison

The planned comparison fixed TX at requested +6 and ran 12 balanced RX setting blocks at +12, 0 and −12. All 36 2,048-sample CAP20 captures passed payload/hash/recovery checks; each TX schedule shut down and restored its center, and each receiver returned radio-off with the center-restore command state recorded. The RX firmware does not read back the physical PLL. The [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run receipt](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) keep this comparison separate from the prior five scans.

The near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control had phase-slope sign dominance 12/12 and MAD 1.8181e−5 cycles/sample. Relative −6 had MAD 0.4186× far, zero reversals and greater deviation in 2/12 blocks; relative +6 had MAD 21.618× far, four reversals and greater deviation in 11/12 blocks. Overall minimum coherence was 0.9041. The observed asymmetry does not support a symmetric near-DC effect. The rate and PLL requests remain uncalibrated; no absolute frequency, bandwidth, sensitivity or general receiver claim follows. Preserve separate DSP, workbench and comparison tasks; any later RF claim needs calibrated timing or independent measurement.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.

## Mirrored gain-order qualification — 2026-11-29

The latest physical screen reverses the previous AGC-first sequence on the two identified ESP8266 boards: fixed/AGC/AGC/fixed, profile 0, `k=11`, 16× E4 decimation. E4 recovered the exact frame in 2/2 fixed-gain captures and 0/2 AGC captures. Two AGC radio-off baselines and one AGC active capture contain partial candidates and remain INCONCLUSIVE; this strengthens the observation that fixed gain may help this detector, but does not isolate gain from ambient RF or qualify AGC generally. All eight captures and replays passed integrity, and all four TX schedules and final off-state checks passed. Details: [physical report](TX-PHYSICAL-TEST.md#mirrored-receiver-gain-order--2026-11-29-05160517-utc), [runner](../tools/run_ask_gain_mirrored_screen.ps1), [aggregate evidence](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json).

The paired CF32/E4 analyzer verifies capture and sidecar hashes, then applies the independent E4 timing estimate to CF32 and E4 symbol interiors. Output rates are about 1,115 CF32 samples/s and 279 E4 readings/s with 4:1 index pairing. The two E4-positive fixed-gain captures show strong E4 mark/space separation (in-sample d-prime 3.43 and 4.47), while CF32 magnitude remains weak/inconsistent and paired-off DC removal yields no CRC-valid frame. An exploratory complex-vector measurement passes its synthetic rotated-ASK positive control but gives only 55% and 62.5% in-sample accuracy on the two fixed physical captures; the fitted phases differ by 125.34°, and matched radio-off projections give 50%. The complete [analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json) and method are in the [RX report](RX-PHYSICAL-TEST.md#paired-cf32-and-e4-estimator-analysis--2026-11-29). No phase-aware decoder change is justified. Next: reconstruct the upstream IQ_EST producer and E4 calibration/register semantics against the pinned firmware, then decide whether a new RX experiment is justified by a specific, falsifiable mechanism.

## Latest hosted qualification — 2026-11-28

Commit `018648339a046d3e938a092a0f18d37220509be0` passed both hosted workflow jobs: Windows host/offline qualification and all four ESP8266 firmware builds with image validation. See [Actions run 46186631141](https://github.com/techrote/SDR8266/actions/runs/46186631141), the [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093). The two downloadable artifacts expire 2026-12-28; checked-in firmware images and exact hashes are retained under `dist/`.

## Offline framed-link continuation — 2026-11-28

Issue #6 now has a deterministic BPSK CF32 capture/replay implementation on commit [a0ce444](https://github.com/techrote/SDR8266/commit/a0ce444328cdf1e8f4de44483841ff3a42a8384a). It validates frame sync, sequence and CRC, applies bounded constant-CFO correction, and reports bit-error denominators separately from unavailable payload bits. The 99-byte synthetic fixture passes CRC and 792/792 bits; the preamble-in-payload fixture passes CRC and 48/48 bits at 360 Hz injected CFO. Timing recovery is integer-sample only. The preamble-only CFO estimate reported here was superseded by the CRC-valid full-frame refinement documented in the 13:30 UTC continuation. Repository virtual-environment qualification passes 108 tests and offline replay; both hosted jobs pass on [push run 46149004896](https://github.com/techrote/SDR8266/actions/runs/46149004896) and [PR run 46149010093](https://github.com/techrote/SDR8266/actions/runs/46149010093). This does not qualify physical framed communication: Issue #6's A/B data link remains NOT-RUN.

## Campaign status through 2026-11-28 10:52 UTC

The latest receiver screen ran RX 0.1.4 on Board A with the owned standard-Wi-Fi AP beacon on Board B. Four source-off/on pairs were interleaved at receiver channels 13 and 1. The accepted 16 captures contain 2,048 valid paired IQ/E4 frames (65,536 IQ results and 16,384 sparse E4 readings), with no CRC errors, sequence gaps, or unverified AP stops. Cadence measured 8,528 cycles/IQ result (9,380.863 IQ results/s) and 2,345.216 E4 readings/s. The reproducible 90–110 ms log-E4 autocorrelation screen found the active peak exceeded baseline in only 2/4 pairs per channel; response/selectivity remains INCONCLUSIVE. The earlier split-terminal-marker attempt remains retained as a failure/inconclusive record.

The latest fixed-profile TX 0.1.1 comparison passed all six captures and three source-stop checks, measuring 19.702× minimum active/max-baseline estimator RMS (25.890 dB relative) at channel 1 / 2412 MHz. This is a functional relative observation from a peer estimator, not a power/spectrum measurement. Active-gate ESTOP passed 2/2 firmware-reported checks. After the RX 0.1.4 screen, Board B was restored from the bounded AP fixture to TX 0.1.1; read-only probes report Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A receipt](../evidence/physical/rx/board-a-final-after-e4-rx014-20261128T1033Z.json), [Board B receipt](../evidence/physical/tx/board-b-final-after-ap-e4-tx011-20261128T1033Z.json).

An additional bounded 2412 MHz TX comparison then used Board A RX 0.1.4 so the new sparse E4 stream could be evaluated during the existing four-burst profile. All six captures and 3/3 firmware-observed source stops passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios ranged from 77.972× to 179.223×; 1 ms E4 windows produced one 65.0–66.9 ms segment per active capture and did not resolve the four 10 ms gates or gaps. This derived relative E4 trace is uncalibrated and leaves physical pulse timing INCONCLUSIVE. Final probes again confirm Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json).

Latest native verification: 79 host tests pass, Python compileall and `git diff --check` pass. Hosted Windows checks and all four ESP8266 firmware builds, image receipt validation and artifact upload passed on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854). TX 0.1.1 remains installed and radio-off. Keep Issues #3 and #5 open for improved controlled receiver response and independent RF measurement; Issue #6's physical framed data link remains NOT-RUN.

### Role-reversed RX/TX repeat — 11:11 UTC

After the Board A receiver test, the boards were deliberately role-reversed: Board A / COM21 TX 0.1.1 and Board B / COM24 RX 0.1.4. Two identical three-pair interleaved tests ran at 2412 MHz within the authorized low-power 2.4 GHz ISM scope. All 12 captures validated (4,096 IQ and 1,024 E4 results each), with zero CRC errors, gaps or estimated drops; source-stop/readback checks passed 6/6. Board B produced 9.597× and 10.750× minimum active/max-baseline IQ_EST RMS contrasts. The earlier Board A RX 0.1.4 comparison measured 15.370×. These results show relative peer-estimator response on both receivers but do not identify the signal independently, calibrate sensitivity or isolate gain/AGC.

The E4 envelope did not repeat: one of the first three active records split into four unequal segments while its peers did not; all three repeated records showed one 66.0–66.9 ms segment. Physical four-gate timing remains INCONCLUSIVE. Final probes confirm the original assignments restored, radio off on both: [Board A RX 0.1.4](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B TX 0.1.1](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). The two comparison and analysis receipts are linked from the [TX report](TX-PHYSICAL-TEST.md).

Controller role-reversal support passes 79 native tests; Python compileall, `git diff --check`, hosted Windows tests and all four ESP8266 firmware builds pass. Hosted run [46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854) qualified commit `27ce9db`. No ESP32 board or repository was used for these radio tests.

### Short-window receiver timing test — 11:26 UTC

To observe the full programmed pattern within the nominal TX timer interval, the host controller gained a configurable but bounded `--samples` argument; its original 4,096-result default remains unchanged. A 768-result pilot measured 22.954 ms. The 2,560-result follow-up measured 76.512 ms at 33,458.804 IQ_EST results/s. Three interleaved Board A RX 0.1.4 / Board B TX 0.1.1 pairs at 2412 MHz produced a 22.100× minimum active/max-baseline contrast. All six IQ/E4 captures passed integrity and source stops passed 3/3.

The one-millisecond E4 analysis still reports a single 65.992–66.948 ms above-baseline segment per active capture, not four distinct gates; burst timing remains INCONCLUSIVE. Final Board A RX and Board B TX probes again passed with radio off. The implementation and evidence are linked from the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval). The local suite passes 80 host tests; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted Windows and all four ESP8266 builds on [run 46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).


## Balanced channel and CFO continuation — 2026-11-28 13:30 UTC

A bounded 13-channel receiver screen used Board A / COM21 with RX IQ_EST 0.1.4 and Board B / COM24 with fixed toneburst 0.1.1 at channel 1 / 2412 MHz. Receiver order was 1,13,2,12,3,11,4,10,5,9,6,8,7 then its exact reverse. All 52 IQ/E4 captures passed integrity checks, all 26 source stops passed, and both boards passed final radio-off probes. The conservative relative IQ_EST ratio was 27.549× on source channel 1 and 4.081× on the strongest off-channel stratum, channel 5. This is PRELIMINARY_ON_CHANNEL_EXCESS; channel selectivity and bandwidth remain INCONCLUSIVE because channel response varied between passes and gain/AGC plus ambient RF were uncontrolled. The detailed table, receipts and runner are in the [TX physical report](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen).

Issue #6 synthetic CFO evidence was improved on commit 7183871: after CRC-valid decoding, the decoder refines the phase slope over the full frame. The 0.4 Hz synthetic fixture now estimates 0.401100349 Hz; the 360 Hz preamble-in-payload fixture estimates 359.999223 Hz. Both have valid CRC and zero compared-bit errors. This is host-generated CF32 evidence only; physical framed ESP8266 communication remains NOT-RUN. The current campaign commit 191fb90 passed the native suite (112 tests), offline qualification and both hosted CI workflows: [push run 46151377932](https://github.com/techrote/SDR8266/actions/runs/46151377932) and [PR run 46151382526](https://github.com/techrote/SDR8266/actions/runs/46151382526). PR #9 remains Draft/HOLD.

## Focused receiver-channel continuation — 2026-11-28 13:55 UTC

A balanced repeat on channels 1, 5 and 11 added four active/off pairs per channel against the fixed Board B 2412 MHz tone. Board A's conservative IQ_EST ratios were 14.813×, 2.925× and 1.295× respectively. Channel 5's excess repeated in all four pairs; channel 11 remained below the conservative 2× threshold. All 24 captures and 12 bounded source stops passed; post-test status reports both ESP8266 radios off. The analyzer outputs are [channel 1 vs 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) and [channel 1 vs 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json), with method and limitations in the [TX report](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11). These results strengthen a relative source-channel-excess observation; calibrated receiver selectivity remains INCONCLUSIVE. The [PowerShell runner](../tools/run_tx_focus_channel_screen.ps1) was checked in preflight-only mode.

## Current-session radio recheck — 2026-11-28 14:51–14:53 UTC

COM21 and COM24 returned as CH340 devices and were confirmed over their live protocols as the two ESP8266EX boards; COM23 remained untouched. Board A RX IQ_EST 0.1.4 and Board B fixed TX toneburst 0.1.1 passed preflight radio-off checks. One channel-1 pair measured 24.410× relative IQ_EST RMS contrast. A separate three-pair repeat measured 23.855×, 20.225× and 24.407×, with a conservative 20.225× minimum-active / maximum-baseline ratio. All six captures and all three bounded source stops passed; both boards again reported radio off. Raw evidence and limitations are in the [RX report](RX-PHYSICAL-TEST.md) and [TX report](TX-PHYSICAL-TEST.md). This strengthens only the fixed-configuration relative response result; calibration and selectivity gates remain open.
Offline analysis of the three active CF32 captures found strongest IQ_EST bins at 7.548–7.621 kHz, while the three baselines peaked at DC or −8.17 Hz. This is a source-correlated baseband feature, not an independently classified RF tone or calibrated frequency measurement.

## Independent DSP oracle and impairment qualification — 2026-11-28 15:06 UTC

The host DSP lane now generates its own analytic AM, NFM, USB, LSB and keyed-CW sources, then checks eight input scenarios per mode. All 23 applicable recovery gates passed correlation ≥0.98 and gain-fitted SNR ≥20 dB. The report retains clipping, 3 rad phase-jump and 64-sample gap cases as measurements, and scopes whole-record mean subtraction out of AM/NFM recovery because it removes wanted coherent carrier energy at zero IF. The [DSP report](DSP-QUALIFICATION.md), [machine receipt](../evidence/dsp/impairment-qualification.json), deterministic CF32/WAV outputs, [runner](../tools/qualify_dsp_impairments.py) and tests are checked in; CI now regenerates and uploads the outputs. No physical RF or board was used by this DSP qualification.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## RX/TX 0.1.8 qualification update — 2026-11-28

The full Windows host suite passes 139 tests, Python compileall passes, and diff checks pass. RX 0.1.8 and TX 0.1.8 rebuild with the pinned PlatformIO ESP8266 platform 4.2.1 and Arduino core 3.1.2. RAM use is 81.4% for RX and 37.3% for TX; flash use is 26.6% and 26.4%. The [build receipts](../evidence/build) include image SHA-256 identities.

The latest two-board identity check confirms ESP8266EX / 4 MiB devices on COM21 and COM24, with RX 0.1.8 on A, fixed TX 0.1.8 on B, and both radios off. Fixed-gain and OOK physical frame reception remain INCONCLUSIVE; the detailed limits and captures are in the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc). PR #9 remains Draft/HOLD.

## Fresh two-board radio qualification — 2026-11-28 21:42–21:59 UTC

COM21 and COM24 re-enumerated as the two target CH340 bridges. Protocol identity confirms Board A ESP8266EX / RX IQ_EST 0.1.9 and Board B ESP8266EX / fixed TX 0.1.12; both are 4 MiB / 80 MHz. A fresh three-pair 10101010 pilot confirmed all framing and stop checks but was reclassified **INCONCLUSIVE** under the tightened requirement that one measurement path pass every pair (E4 2/3; CF32 magnitude 1/3). The new phase-invariant complex-vector analysis is exploratory and has no qualified threshold.

A separate k=10, decimation-1 bounded-toneburst screen confirmed the ordinary RX capture path and measured 38.794× minimum active / maximum radio-off IQ_EST RMS contrast. The strongest active DFT bins were +8.54–8.69 kHz while baselines peaked at DC; the active cadence varied 24.745–24.791 kresults/s and baseline cadence 25.999–26.819 kresults/s, so this frequency is not a calibrated CFO. All 6 captures passed 128/128 transport frames; transmitter shutdown checks and post-test radio-off probes passed. Raw-linked results and limits are in the [TX physical report](TX-PHYSICAL-TEST.md#k10-decimation-1-complex-response-screen--2026-11-28-21512159-utc).

The receive-only firmware accepts decimation 1 through RX CAPTURE; only RX CAPTURE_DECIMATED limits values to 4 or 16. RX 0.1.10 fractional-PLL control has been physically exercised at −4, +4 and +8 units on the identified ESP8266 boards. The earlier TX 0.1.14 long-code experiment passed the E4 code detector in 2/5 `k=12` pairs; a separate `k=11` repeat passed 3/3 for the known code. The later fixed 40-bit ASK frame decoded through E4 in 3/3 pairs at `k=11`, 3/3 at `k=10` in the original board roles, and 3/3 after reversing roles; all nine radio-off baselines were negative. Complex-I/Q magnitude did not decode. This supports a repeatable relative E4 result for one fixed frame, while broader receiver performance and the digital link remain limited. The 500-trial synthetic E4 gate screens are not calibrated noise models. Board A RX and Board B TX are restored, identified ESP8266EX / 4 MiB devices with both radios off; current receipts and limitations are in the [implementation handover](INITIAL-IMPLEMENTATION.md#fixed-ask-frame-continuation--2026-11-29) and [TX report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). PR #9 stays merged; continuation PR #16 remains Draft/HOLD.

## RX second-order routine audit — 2026-11-29

The RX 0.1.11 raw-register manifests and offline replay receipts hash the exact committed sidecar bytes; all four replays pass integrity, with both active E4 decodes and both negative radio-off controls preserved. The 218-test host suite and compileall passed, and hosted run `46261066524` passed the Windows/offline host and all four ESP8266 firmware-build jobs. Static inspection of the exact default SDK archive places `ram_rxiq_get_mis` in PHY table slot 18; the SDK's `ram_rxiq_cover_mg_mp` calls that slot at object offsets `0x1ff0` / `0x1ff6`. A read-only 64 KiB ROM dump from Board A / COM21 matches the pinned `ESP8266EX` ROM map and shows the parallel `rom_rxiq_cover_mg_mp` helper loading and calling slot 18 at `0x40008c0f` / `0x40008c15`; both sites supply a two-byte output buffer. Board A returned to RX 0.1.11, radio off, AGC restored; Board B remains TX 0.1.16, radio off. This resolves two helper call sites but not their application reachability, argument meanings or a safe way to capture outputs. The raw MMIO zeros remain uninterpreted. See the [audit note](../research/ram-rxiq-get-mis-audit.md), [receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json) and [RX report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

## IQ_EST mode comparison continuation — 2026-11-29

RX 0.1.12 adds the upstream IQ_EST mode-1 setting and reports it in firmware identity/capture metadata. Five controlled profile-0 captures per mode were run on ESP8266 Board A against the owned ESP8266 Board B ASK source at channel 1 / 2412 MHz. E4 decoded 5/5 active frames under both modes; CF32 magnitude decoded 0/5 under either. Mode 1's post-hoc known-bit statistic was closer to separation on average, but remained near chance and did not become CRC-valid decoding. The paired [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) therefore classifies mode-1 benefit as **INCONCLUSIVE**, not as an SNR result. Board A was returned to RX 0.1.11. Continue with upstream IQ_EST producer/E4 call-path analysis before changing embedded DSP; retain RX 0.1.12 as an independently buildable test specimen.

## Direct low-IF reconstruction continuation — 2026-11-29

RX 0.1.13–0.1.15 added an experimental direct estimator/NCO/CIC capture path. RX 0.1.13's first 100 kHz / D=256 fixed-frame decode was later invalidated when review exposed CIC accumulator wrap. The corrected RX 0.1.15 bounded CIC passes the independent wide-integer arithmetic oracle, but physical reception remains **INCONCLUSIVE**: 0/2 exact decodes with fixed gain and 0/2 with AGC at 100 kHz / D=256; the matched 50 kHz and RX 0.1.14 runs also decoded 0/2. Delivered cadence at D=256 was about 983 complex estimator records/s. The separate legacy IQ_EST/E4 route passed a two-pair control. The full trial table, source schedules, artifacts and limitations are in the [RX report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29). Board A was restored to RX 0.1.11 and Board B remains TX 0.1.16; fresh probes confirm both ESP8266 radios off ([A](../evidence/physical/rx/board-a-post-rx0111-restore-20261129T141340Z.json), [B](../evidence/physical/tx/board-b-status-after-lowif-20261129T141340Z.json)).

The deterministic host model now decodes profile 0 through the bounded fixed-point/NCO/CIC path across cycle-counter wrap; its 40 kHz residual-IF negative control does not decode. A hash-verified spectral comparison finds 92.3% of model magnitude energy below one symbol rate, versus a 10.9% median in four active physical captures and 13.6% in paired radio-off captures. Above four symbol rates, the median fractions are 1.2% in the model, 64.6% active and 57.7% radio-off. Active low-band changes are not directionally consistent and the high-band metric is descriptive with four pairs only. See the [comparison receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json). Commit [e077f36](https://github.com/techrote/SDR8266/commit/e077f36216a28b396a6ffcd3f8b22750c714d734) passes both hosted jobs ([push 46274742373](https://github.com/techrote/SDR8266/actions/runs/46274742373), [PR 46274747362](https://github.com/techrote/SDR8266/actions/runs/46274747362)). This suggests that another physical trial should have independent timing and a prespecified low-band envelope discriminator; the current spectra do not explain the physical miss. Preserve the established E4 frame as a separate path and continue offline DSP, workbench and comparative issue work independently.

## SP8ESA IQLIF arithmetic reconstruction — 2026-11-29

The pinned SP8ESA receive loop was reimplemented as an independent host-only arithmetic specimen in [`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py). It models signed estimator-register conversion, the Q8 DC tracker, cycle-counter lookup-table NCO, second-order modulo-u32 CIC, normalization and int16 saturation. A direct wide-integer triangular-FIR oracle checks the CIC independently; synthetic ±4 kHz residual tones pass across cycle-counter wrap and the DC-only tail falls below three output counts. See the [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json) and [test module](../tests/test_sp8esa_iqlif_reference.py).

This is **DERIVED/SIMULATED**, not a physical receiver result. It does not reproduce the ROM estimator, analog front end, estimator noise, variable cadence or UART timing. RX 0.1.16 now accepts D=15; Board A produced 13.8–14.4k cycle-derived complex records/s over two finite screen lengths, with complete framing and at least 7.70× source-active/source-off RMS contrast. No low-IF coded frame decoded. The local matched 160 MHz image delivered 25.3k/s versus 13.9k/s at 80 MHz (1.82×), still below the upstream 36k/s report; the upstream implementation and measurement path differ. Next measure the IF/CIC response with a predeclared tone sweep, and independently inspect the finite raw-I/Q snapshot path before retrying coded reception. The [D=15 capture record](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) and [clock comparison](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) document the physical boundaries.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

A separate, preregistered five-condition scan completed 60/60 CAP20 capture/hash/recovery checks, with live gate admission, TX shutdown/offset-center restoration, and receiver radio-off checks passing. Every conservative gate-margin lower bound at host reply exceeded 2.5 ms (range 22.656–23.581 ms). Its analysis is scientifically **INCONCLUSIVE**: TX +12/RX −6 at relative +18 had 9/12 positive dominant signs against the 11/12 requirement. Both +6 groups had elevated matched-control MAD (49.50× and 13.01×), while the −6 group was ambiguous (1.11×, 6/12 block wins). The +6 groups' centered relative code RMS medians were about 0.026 versus about 0.22 for −6 and +18, consistent with weak-record instability as a possible confound. RX PLL has no hardware readback; requested units and 40 MS/s are uncalibrated. See the [RX report](RX-PHYSICAL-TEST.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc) and [EVIDENCE.md](EVIDENCE.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc).

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC

The post-hoc [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json) rechecks the same 60 payloads and is **DERIVED-DESCRIPTIVE**, not a new physical result. Multi-lag estimates show noisy near-zero +6 behavior but stable control medians from lag 8 onward; the 2,048-point FFT cannot resolve the nominal +6 setting, and the +6/−6 peak bins do not establish phase direction. A clean signed-10-bit synthetic tone at matched relative RMS remains stable, so low RMS alone is insufficient as an explanation. Continue with a preregistered balanced ASK/OOK pattern, interleaved TX-on/level-zero windows and a far-offset control, scored by fixed pattern correlation or an alternate estimator. Physical RF interpretation stays **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:33–20:40 UTC

The [preregistered plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) record 96/96 CAP20 payload captures and 48 paired observations. All framing/hash, source gate/symbol/ASK63, source-stop, receiver radio-off and requested center-restore checks passed: bounded finite acquisition/recovery is **PASS**. RX PLL center is not hardware-read back.

The corrected [analysis](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for source correlation. The preregistered paired centered-RMS metric required at least 10/12 positive deltas at both requested +6 conditions; each achieved 6/12. No +6 source response is established. Secondary DC/raw-power measures are mixed; the far +18 DC change was positive in 10/12, but is not evidence for a +6 response. Supplied 40 MS/s and requested offsets are uncalibrated. The 4,472-cycle trigger-to-DONE figure is CPU accounting (55.9 μs at 80 MHz), not acquisition time. Mean DATA-header-to-full-stop-callback completion was 259.206 ms, with 5–7 frame bits reported started; this is not an RF-off timestamp, and emission may continue while receiver shutdown proceeds. Subsequent host instrumentation separates STOP command-write, TX_STOPPED acknowledgement and callback completion for future captures; it does not change this run's records.

Board A's [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json) reports TX 0.1.19/radio off and shutdown checks passing. The build artifacts are indexed in the [RX report](RX-PHYSICAL-TEST.md#tx-0119-one-symbol-ook-source-correlation-scan--2026-11-29-2033-2040-utc); firmware identity is also recorded in the [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), [image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), and checksum manifests ([image](../dist/tx-0.1.19/SHA256SUMS.txt), [distribution](../dist/SHA256SUMS.txt)). This scan does not establish calibrated RF frequency/amplitude, receiver sensitivity or bandwidth, or continuous acquisition.

## ASK-level rawburst follow-up — 2026-11-29 20:57–21:07 UTC

The initial runner's receiver-only control path timed out on the receiver `INFO` response before CAP20, so its [run](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) is retained as **INCOMPLETE**. Its 24 ASK source captures passed; its 24 receiver-only controls produced no payload. The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) replaced that path with explicitly started OOK gate-off controls. All 48 captures passed payload/hash/source-state/stop/recovery checks, and the [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) remains **INCONCLUSIVE**: 9/12 ASK-level deltas had one sign, but median absolute delta was only 0.143× paired OOK gate-off variation. No ASK-level response is established by this raw-RMS metric.

The next issue #3 hardware direction should use an alternate validated receiver observable, such as the existing scalar E4 path, rather than repeating this metric. Continue independent issue #4 DSP and issue #7 replay/workbench work while that receiver path is assessed. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) confirms Board A TX 0.1.19 and Board B rawburst RX 0.1.1 are radio-off; PLL and sample-rate calibration remain outstanding.

## E4 fixed-frame repeatability check — 2026-11-29 21:17–21:26 UTC

Three current, bounded reversed-role comparisons (Board B TX → Board A RX) each completed all fixed TX frames and passed capture integrity and stop checks, but each produced 0/3 E4 CRC-valid decodes. The last used RX 0.1.10 / TX 0.1.16, matching the earlier 3/3 E4 session; current failure after earlier success establishes poor across-session repeatability, not a firmware regression or calibrated receiver failure. Current final firmware is Board A RX 0.1.10 and Board B TX 0.1.16; both radios are off. The [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json) preserves the preregistrations, runs, offline analyses, historical reference and final status.

Do not pool these sessions. Next, keep issue #3 scoped to diagnosing E4/rawburst repeatability with capture timing, board placement and environmental conditions recorded together; continue issue #4 host DSP and issue #7 replay/workbench tasks independently. Requested carrier/PLL values, ASK/APWR scale and estimator codes remain uncalibrated.

## Randomized three-profile E4 discriminator — 2026-11-29 22:10–22:18 UTC

The new [preregistered matrix](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) completed nine balanced low-power fixed-profile source schedules and 18 matched finite captures. All capture hashes/framing/replays and bounded TX shutdown checks passed. E4 decoded 9/9 active fixed frames (3/3 for each of three immutable profiles); all nine radio-off controls and all nine CF32 magnitude decodes were negative. The separate [replay analysis](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) verifies the result from retained data.

This is a PASS for the exact within-session E4 matrix, not a resolution of the preceding 0/3 same-firmware session; across-session repeatability remains **INCONCLUSIVE**. Issue #3 should now record placement, orientation and session timing alongside any repeat before diagnosing receiver firmware. Issue #6 has one bounded fixed-frame link matrix but no general payload or continuous-link qualification. Both ESP8266 radios were reidentified off at completion ([A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json), [B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json)).

## Independent receiver-board cadence replication — 2026-11-30 01:45 UTC

Board C / COM12 was identified as ESP8266EX / 4 MiB / 26 MHz crystal / CH340,
then flashed with verified rawburst 0.1.3. The prospective randomized 25-
capture experiment used Board B / COM24 as the same bounded low-power channel-1
source. All captures, integrity guards, 25 TX_STOPPED checks and receiver
radio-off checks passed. The preregistered slope was 2.00390625 CCOUNT cycles
per requested word (R²=0.9999631), exactly matching the two independent Board
A scans and their per-count medians.

A radio-off Board C CCOUNT calibration estimated 80.001892 MHz (101/101
samples, R²=0.9999999993, −12.76 ppm half-fit difference), 6.06 ppm above the
Board A calibration. This calibrates the CPU counter, not the RF sample clock.
The nominal source budget passed conditionally; direct gate state at the actual
capture instant and host/USB queue delay remain unavailable. Absolute RF
sample rate remains **INCONCLUSIVE**. COM12 was restored to verified TX 0.1.16;
fresh status probes confirm Boards A, B and C are radio-off. See the [RX
physical report](RX-PHYSICAL-TEST.md#independent-rawburst-receiver-board-replication--2026-11-30-0145-utc),
[analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
and [restoration receipt](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json).

## Matched rawburst 80/160 MHz cadence replication — 2026-11-30

The preregistered 160 MHz profile passed on Board C and Board A with all 25
captures and 25 bounded-source stop checks passing on each. The measured
cycles/requested-word slope doubled from 2.00390625 to 4.0078125, while
independently calibrated 160/80 wall-time ratios were 1.000000 and 0.999990.
The predeclared finite DONE wall-clock cadence gate passed on both units.
This does not identify the RF sample rate; continuous capture and calibrated
RF limits remain open. Board A was restored to rawburst 0.1.3 / 80 MHz, Board C
retains rawburst 0.1.4 / 160 MHz, and Board B's TX source reports radio and
gate off. The full evidence is in the [RX physical report](RX-PHYSICAL-TEST.md#matched-80160-mhz-finite-done-cadence-experiment--2026-11-30),
[Board A comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
and [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json).

## Auxiliary ESP32-S3 receive exploration — 2026-11-30

The two owner-confirmed S3 boards ran the pinned ESP-SDR receive path with
radio-off startup and bounded operator-triggered captures. Gap-free USB IQS
was measured at 8-bit complex / 125 ksample/s on both; 250 ksample/s produced
gaps and higher virtual-COM baud settings did not raise the ~251 kB/s framed
ceiling. CAP20 and sparse-spectrum modes are distinct products. Both boards
were restored to the known WiDAC application with radio uninitialized. See
the [comparative record](COMPARATIVE-INVESTIGATION.md#esp32-s3-receive-and-native-usb-transport--2026-11-30)
and [specimen journal](../research/esp32s3-sdr-rabbit-holes-20261130.md).

The first preregistered COM16/COM24 cross-family attempt was **ABORTED BEFORE
TX**: the source-off CAP20 passed integrity, but command-to-`RXACTIVE` took
59.9897 ms against the 20 ms admission gate and the 30 ms source window. No TX
started and no paired source-on trial was collected; same-stimulus RF response
remains **NOT-RUN**. COM24 ended radio/gate off and COM16 passed app-only
restoration to the radio-uninitialized WiDAC image. The next step is a no-RF
investigation of RX initialization/admission latency; keep the existing gate
and write a new preregistration before another source-on attempt. See the
[final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
and [raw payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin).

## Corrected specimen inventory and cross-family timing follow-up — 2026-11-30

The current inventory is **three ESP8266 boards (COM21, COM24, COM12), two
ESP32-S3 boards (COM16, COM27), and one separate RP2040/ESP8285N08 hybrid**.
COM27 is the second S3; the Pico hybrid is not an ESP32-S3. Port numbers are
current locators and are rechecked independently before hardware operations.

At the initial cross-family probe, Board C / COM12 was identified read-only
as ESP8266EX / 4 MiB with reported rawburst 0.1.4 at 160 MHz and radio off;
the installed flash bytes were not read/hash-verified at that time. The later
matched COM12 transport comparison installed rawburst 0.1.5 and finished at
460800 baud with radio off (see the dated comparison section below). A separate
archived Board A IQ_EST analysis added CCOUNT
cadence distribution detail without treating sparse outliers as RF sample
loss. The COM12 identity receipt and cadence analysis are indexed in
[EVIDENCE.md](EVIDENCE.md).

COM27 independently repeated COM16's bounded source-off 8-bit / 125 ksample/s
IQS stream. Framing, CRCs and sample indices were continuous, but 815/1,098
host frame-completion gaps were shorter than a nominal frame span. The COM16
source-off capture had the same pattern (818/1,098). Therefore host frame
completion is not a valid per-frame sample clock. V3's five-pair COM24 source
pilot completed all source-off, bounded-start, stop and radio/gate-off checks,
but its preregistered source-attribution analysis is **INCONCLUSIVE** because
the host-time model assigns overlapping sample intervals. Its preliminary
+19.34 dB arithmetic is retained only as invalid diagnostic data, and V3
permits no retry.

V4 now freezes a contiguous sample-index timeline and fixed first-frame
capture-origin grid without using V3 power values. The preregistration
SHA-256 is `DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`;
the 4.5 s source-off admission and schema-v3 mock rehearsal passed, and 40
focused V4 tests pass. Active-disconnect recovery is source-backed but
simulated. V4 remains NOT-EXECUTED/SOURCE-ON-GATED: physical COM16/COM24 source
execution and the fixed run-lock receipt are NOT-RUN. V3 remains
INCONCLUSIVE and permits no retry. See the [V3 audit and V4 research note](../research/cross-family-iqs-source-on-20261130.md),
[frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json),
and [mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).

The opt-in S3 `RX IQSTEL` diagnostic adds receive-only queue/pump timing and host read-trace diagnostics. The original 1,536-record profile failed during Wi-Fi initialization with `ESP_ERR_NO_MEM`; the 1,200-record profile passed radio initialization but produced no IQS frames or valid telemetry block on COM27. Its exact IQSEND result was not retained, and the host timing trace is insufficient to identify the setup failure. COM27 was restored app-only to WiDAC with radio-off state reverified. The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the telemetry-disabled 4.5-second 125 ksample/s capture remains the qualified physical baseline. Full hashes and scope are in [EVIDENCE.md](EVIDENCE.md).

The later S3 spool work added an app-only, radio-off startup, PSRAM-backed IQS
spool, and the hybrid 32 KiB live queue. A ten-capture capacity sweep recorded
zero drops in 10/10 hybrid runs and drops in 6/10 internal-only 16 KiB runs on
S3-B / one host. The follow-up r6/r8 timing crossover completed four captures
per profile with zero drops in both groups. Added timing instrumentation
reduced median nonempty pump calls by 13.96%, raised median queue high-water by
1,172 bytes and changed framed goodput by -0.095%. The measured first-failed-
attempt to next-accepted-write interval includes time between pump calls; it is
not continuous peripheral FIFO-full time. Details and receipts are in the
[specimen record](../specimens/s3-spool/README.md#queue-pump-timing-comparison--2026-11-30),
[timing analysis](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json)
and [comparative evidence](../research/S3-SPOOL-FOLLOWUP.md). S3-B finished on
the radio-off IQTEL2 baseline, and S3-A stayed on baseline. These finite
ambient-code captures do not qualify continuous rate, calibrated RF timing or
signal quality.

The radio-off spool-shaped PSRAM copy crossover completed on S3-B / COM27.
Twelve balanced CPU-versus-batched AHB-GDMA trials passed all content, CRC,
guard and radio-state checks. Median throughput was 7.802 MB/s for CPU frame
copies and 12.702 MB/s for eight-frame staging/GDMA (1.63x) within this
serialized 1,156,004-byte memory test. The unaligned per-frame DMA path passed
the first spool but repeatedly timed out on later same-handle spools. Factor-5
and factor-7 destination permutations changed the timeout locations and allowed
the former failing PSRAM slot to pass, weakening a fixed-address hypothesis.
The sampled internal heap stayed flat after an initial 184-byte allocation
change.

A v0.6 test passed two sequential per-frame copies with the no-burst DMA handle
uninstalled and reinstalled between spools. Rates were 6.625310 and 6.627703
MB/s, CRC32/guard/radio checks passed, and handle installation took 424 us.
This supports a handle-lifetime or transaction-state lead but does not prove
the cause: there was no unchanged-handle control in that run, and the public
API hides raw GDMA EOF/descriptor status. The pinned IDF implementation rebuilds
descriptor lists and cache-alignment stash per copy; its async wrapper only
reports RX EOF through a callback that discards the raw event flags.
The v0.7 four-spool backlog-2 run timed out at the same 1,756 cumulative
callbacks; each of the two rotating transaction objects had completed 878
copies. This weakens a per-object reuse threshold and favors shared-handle,
channel or global-age/phase effects, but raw completion status remains unknown.
S3-B ended on the qualified IQTEL2 baseline with radio off. Exact firmware,
measurements and limitations are in the [specimen record](../specimens/s3-psram-probe/README.md#spool-shaped-psram-copy-investigation),
[S3 follow-up note](../research/S3-SPOOL-FOLLOWUP.md#spool-shaped-psram-copy-crossover),
[v0.6 physical evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
and [v0.7 diagnostic evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/).

Add raw RX normal/abnormal EOF, RX descriptor-error, TX event,
`gdma_start` return and async-copy FSM transition accounting to a reproducible
pinned-driver diagnostic. Keep per-frame DMA out of the receiver until this
completion behavior is understood.

After the DMA completion mechanism is understood, test the ESP-IDF
driver-backed USB transmit ring as a separate
post-capture path; the current capture loop masks interrupts, so its ISR cannot
service the queued ring during live acquisition. A clean memory-copy result is
not evidence of receiver-loop timing or DMA integration suitability. The older
campaign handover remains a historical stop-point record:
[2026-11-30 handover](../research/continuation-handover-20261130.md).

## Matched COM12 rawburst 0.1.5 source-off transport comparison — 2026-11-30

COM12 / Board C was reidentified as ESP8266EX with 4 MiB flash, a 26 MHz
crystal and CH340 bridge. The same rawburst 0.1.5 / 160 MHz application was
installed at 115200 and 460800 baud in 8N1. Six 2,048-word channel-1 CAP20
captures followed the registered 115200→460800 / 460800→115200 /
115200→460800 sequence. No source port was opened and no RF stimulus was
commanded. All six CRC/count/guard checks and receiver radio-off teardown
checks passed.

Median request-to-payload completion was 569.4525 ms at 115200 baud and
232.9957 ms at 460800 baud. Median effective payload rates were 71.9287 and
175.7972 kbit/s, a 2.4440× end-to-end ratio. The rates include target capture,
framing and host scheduling; they are not pure UART goodput. CAP20 data was
not unpacked, 40 MHz remains supplied replay metadata, and ambient RF was not
characterized. COM12 finished on rawburst 0.1.5 / 460800 with radio off.

See the [hash-linked analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
and the [raw captures and sidecars](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/).

## RECEIVER-INFERENCE-002 E4 timing sensitivity — 2026-12-02

The new offline affine-clock sensitivity compared the PR #21 single-lock,
header-only fixed-clock receiver against a frozen 21-point within-frame drift
grid across three previously unsuccessful evening E4 groups. The method was
selected before replay, all 18 E4 samples and capture sidecars passed pinned
hash/count checks, and matched source-off captures received the same search.
Exact tail recovery remained 0/9 for active captures under both receivers;
matched off CRC-valid candidates remained 0/9. The predeclared timing-rescue
criterion FAILS; the broader timing cause is INCONCLUSIVE. The affine fit often selected
its ±0.5-symbol frame-boundary limit for both active and off records, so its
fitted drift is not a physical clock estimate. E4 remains an uncalibrated
unsigned statistic, and the three receiver-firmware/IQ-mode strata are not
pooled. Startup AGC status is separate from the fixed-profile readback recorded
before each capture. See the [method](../research/receiver-inference-002/E4-AFFINE-METHOD.md),
[receipt](../research/receiver-inference-002/e4-affine-receipt.json) and
[results](../research/receiver-inference-002/RESULTS.md#e4-affine-clock-sensitivity--2026-12-02).
No physical operation occurred. PR #22 remains Draft/HOLD, stacked on PR #21;
final-head Windows/Linux qualification is pending.

## RECEIVER-INFERENCE-002 randomized E4 repeat-shape diagnostic — 2026-12-03

A frozen leave-one-block-out comparison evaluated the 24 header-aligned, header-normalized payload-symbol aperture means for three randomized ASK profiles across three blocks. All 18 samples and capture sidecars passed source-pinned hash/count, profile, pairing and preparation checks. Median active correlation with the held-out profile template was 0.908, 0.858 and 0.990 for profiles 0, 1 and 2; own-template scores exceeded matched-off controls in 9/9 folds and the strongest wrong-profile template in 8/9. The same best-header search accepted 2/9 off controls, so report this only as descriptive temporal-shape evidence, not a new decoder success or receiver model. The independent standard-library Python oracle matched every fold and profile median with zero displayed local difference (fit/score tolerances 1e-7/1e-10). See the [frozen method](../research/receiver-inference-002/E4-REPEAT-SHAPE-METHOD.md), [receipt](../research/receiver-inference-002/e4-repeat-shape-receipt.json) and [results](../research/receiver-inference-002/RESULTS.md#e4-randomized-matrix-repeat-shape-diagnostic--2026-12-03). Exact-head [Windows/Linux replay](https://github.com/techrote/SDR8266/actions/runs/47003745451) and [repository qualification](https://github.com/techrote/SDR8266/actions/runs/47003745422) PASS at `90e4bd3`. No hardware was operated.

## RECEIVER-INFERENCE-002 prospective E4 holdout — 2026-12-03

The 36-row frozen physical holdout ran once with Board A receiving, Board B as the bounded source, and C idle/off. Integrity and hash-bound source-state checks PASS; 9/18 active captures recover the expected frame plus CRC and 0/18 off controls do. The conjunctive profile-shape gate narrowly PASSes (active-specificity p=0.04028; active-minus-off p=0.04722 over 720 assignments); source-state association is p=0.000125 over 8,000 assignments. The independent Python oracle reproduces the Node replay through an explicit hash-verifying compatibility adapter; the original finalized manifest is unchanged. The fixed date-like seed has no separate random-draw receipt, so p-values are nominal conditional on the registered assignment model, not independently verified exact design-based probabilities; see the [qualification](../research/receiver-inference-002/RESULTS.md#retrospective-randomization-provenance-qualification). This is a single-session sample-domain result, not calibrated RF output, sample rate, generic I/Q or cross-session replication. A/B original application images were restored and read back, C was not flashed, and all three radios were verified off. See [physical results and limitations](../research/receiver-inference-002/RESULTS.md#e4-prospective-physical-holdout--2026-12-03) and the [active continuation](../research/receiver-inference-002/CONTINUATION.md#active-continuation--receiver-inference-002). A future Board-C/right-side replication remains a separate combined board-and-path experiment after its physical controller and independent replay qualify.

The post-hoc profile/block decomposition shows the narrow primary shape result is block-sensitive: profile 1 recovered 1/6 frames with negative margins in 6/6 rows, and omitting either block 5 or 6 makes the descriptive active margin negative. The source-bound [report](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json) changes no preregistered gate and computes no new p-values. The user-confirmed layout remains 31 cm antenna-centre spacing and 29 cm PCB edge gap. The Board-C/right-side replication method and 36-row plan are now drafted but explicitly not executable; implement and qualify the role-aware v2 controller and independent replay before freezing them.

### Board C v2 offline plan and state-decision path — 2026-12-03

The offline-only implementation validates the DRAFT_NOT_EXECUTABLE Board-C
plan, pins its whole-document identity at
`5886caa461296d3733226c5f5cc5262fc722a6683aea902bb03b7ab180a4912e`, and
provides plan, provision and restore-decision CLIs. It binds the A-idle/
B-source/C-receiver map, exact app images and CPU/baud profiles, fixed
protocol, 36-row schedule, geometry and current port map. A valid reschedule
with a recomputed schedule digest is rejected. The state-decision path matches
ESP8266EX family, 4 MiB flash, exact firmware/version/CPU/baud/image profiles,
requires radio off, prohibits Board A writes, supports B/C partial-restore
decisions, and recomputes the entire current preview before accepting it. No
serial, flash or RF operation is available; caller-supplied states are
explicitly unauthenticated decision inputs, not physical receipts. The fixed
20261204 seed is a deterministic offline fixture, not a random draw. The
physical seed protocol specifies four raw OS-CSPRNG bytes decoded as unsigned
big-endian, recording/rejecting zero and accepting the first nonzero uint32
without modulo reduction; provenance binds raw draws, host/runtime,
method/generator/template/schedule and full-plan hashes. No seed has been drawn.

A synthetic-only transaction model now tests provision/rollback/restore with
marked fake device and receipt doubles. It verifies all boards before writes,
writes B then C only, restores attempted boards in reverse on provision
failure, permits safe partial-restore retries, and checks radio-off after each
final full-image readback. A regression models a readback-triggered reset and
prevents false `READY`. The fixture requires
`physical_execution_permitted=false`; no serial/esptool adapter, CLI,
persistent physical receipt writer or TX START operation exists. These markers
are misuse guardrails, not physical authorization; keep the simulator isolated.
Focused transaction, draft-plan, decision-helper and CLI checks pass 41 tests
(one expected Windows symlink-privilege skip); the full local suite passes 671
tests with two expected skips. Exact-head push/PR receiver-lab and repository
qualification all pass at `9eebe05432554f6b9bd7ab4febeccb879f4125e8`:
[push qualification](https://github.com/techrote/SDR8266/actions/runs/47099636474),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47099636559),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47099645544),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47099645491).
The human-readable Board C primary and E4/CF32 aligned-energy method drafts
now match the four-byte big-endian nonzero CSPRNG rule and full provenance
protocol above. All four exact-head push/PR receiver-lab and repository
qualification workflows pass at documentation head
`7a1a2eebf5865be045c10b613348c42d9da480f6`: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47100964375),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47100964429),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47100975555),
and [PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47100975595).
An offline-only Board C v2 candidate generator and independent standard-library
schedule/receipt oracle are now implemented. The deterministic 20261204 test
vector reproduces all 36 rows of the draft; the oracle binds the pinned draft,
method, analysis sources, generator, template, seed bytes, schedule and full
candidate serialization, and explicitly reports that CSPRNG origin is not
proven. Fifteen focused candidate tests and the full 686-test suite (two
skips) pass locally. All four exact-head hosted checks pass at
`f4759cf5a2bc82d3496e9bfb859817f3a7bf30c6`: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47105552611),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47105552703),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47105562332),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47105562235).
No seed was drawn and no physical operation occurred.

The separate [TX022 ceiling transfer](https://github.com/techrote/SDR8266/blob/ad335cfc75a633c9e25490a42f52994df64807ee/research/tx022-geometry-transfer-results-20261203.md)
already used the recorded 31 cm antenna-centre spacing / 29 cm PCB gap and
passed its fixed Board A/C RAW32 `q=0.16` source-state gate on all 24 captures,
with 12/12 matched condition classifications. Do not repeat that q comparison.
It does not establish E4 frame recovery or profile-shape reproducibility; the
current Board C/right E4 replication remains a separate cross-session
board-and-path question. The next implementation is a distinct fail-closed
B-source/C-receiver prepare/restore adapter; capture, finalization and
physical-receipt replay still need implementation and review before this
method/toolchain can be frozen or any physical seed drawn.

Exact-head Windows/Linux receiver replay and push/PR repository qualification
pass for the earlier plan-only implementation commit
[`a305c48`](https://github.com/techrote/SDR8266/commit/a305c48e2462786f3db62359b8581b6add8b1d1a):
[push receiver](https://github.com/techrote/SDR8266/actions/runs/47075670601),
[push qualification](https://github.com/techrote/SDR8266/actions/runs/47075670619),
[PR receiver](https://github.com/techrote/SDR8266/actions/runs/47075680936),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47075680863).

### E4/CF32 aligned-energy association — exploratory post-hoc replay

The fixed metadata relation `E4[n]` ↔ `CF32[4n]` was evaluated over all 36
hash-verified holdout captures, without lag or timing search. The active median
per-capture correlation is 0.7136010792; off median is -0.0894950151; mean
paired Fisher-z(active minus off) is 0.9473198530. All 8,000 balanced
assignments put the observed statistic at rank 1; the observed assignment is
the sole value within tie tolerance at the maximum (nominal upper-tail fraction
0.000125). Because this statistic was selected
after the Board-A result was known, it is **EXPLORATORY_POSTHOC**, not
confirmatory evidence. It supports aligned association between two estimator
outputs only; it does not establish E4 register semantics, calibrated RF
power, coherence or message recovery. The [method](../research/receiver-inference-002/E4-IQ-ALIGNED-ENERGY-METHOD.md),
[receipt](../research/receiver-inference-002/e4-iq-energy-coupling-receipt.json),
Node replay and independent standard-library oracle preserve all input and
source hashes. Receipt SHA-256:
`b130527deffef50132773187c043b2335ee9674bc6a1fbb4caaba0ea74012e7c`.

### Fixed-lag E4/CF32 specificity — retrospective descriptive

The [fixed-lag method](../research/receiver-inference-002/E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md)
rechecks all 36 E4/CF32 raw hashes and counts at offsets
`[0,1,2,3,4,16,64,256]` CF32 outputs, with no wrap, lag search or p-values.
The active median r and paired Fisher-z difference decrease gradually across
the set (0.71360 / 0.94732 at δ=0; 0.54851 / 0.58661 at δ=256), not as a unique
zero-offset peak. This is compatible with shared envelope or acquisition-
state variation and does not isolate direct estimator coupling. The separate
[receipt](../research/receiver-inference-002/e4-iq-energy-fixed-lag-diagnostic-receipt.json)
is retrospective descriptive only (SHA-256
`0c14476d2a6ab5a80e8ae363f9e388924cb9f617e6568a73c4a24575446b17a8`); the
fixed offsets are now a non-gating future Board C outcome. An independent
Python calculation compares 2,800 numeric fields across all descriptive
levels. It reuses the frozen base Python oracle for evidence structure,
metadata, and sidecar checks. The synthetic smooth-envelope and independent-
innovation controls are arithmetic checks, not an RF model.

### RECEIVER-INFERENCE-002 Board C v2 offline transaction and finalizer — 2026-12-03

The synthetic transaction seam now binds the candidate receipt, regenerated
36-row schedule, registered source bytes, image hashes, and three distinct
board locators before simulating provision or restoration. Board A remains
verify-only; B/C writes are journaled, provision failures roll back known
attempts in reverse order, unknown partial images fail closed, and partial
restoration can be retried only for boards still on session images. This stays
fake-only, with no serial/esptool adapter or TX START path.

The pure offline [Board C v2 finalizer](../python/sdr8266/e4_board_c_v2_finalizer.py)
cross-binds a 36-row schedule to raw E4, receiver settings, sidecars,
source-state records, row bindings, idle-board status, and exact original-image
and all-radio-off restoration receipts. It parses the repository TX firmware's
unique response fields and checks the 40-bit frame, 39 symbol updates, natural
stop and 500 us lateness bound. It validates supplied bytes only: it does not
authenticate their physical origin, prove CSPRNG origin, capture or decode
samples, write a physical receipt, or authorize hardware. The exact-trace and
response-schema adversarial tests are included in
[`test_e4_board_c_v2_finalizer.py`](../tests/test_e4_board_c_v2_finalizer.py).

Local verification: 717 Python unittest cases pass with two expected Windows
symlink-privilege skips; the focused finalizer/transaction suite passes 50
cases. Python compilation, `git diff --check`, the independent Board C plan
oracle, and the offline workbench numerical check pass. All four exact-head
hosted workflows passed: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47118568295),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47118568328),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47118580605),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47118580495).
The only physical activity in this batch was the separately recorded
read-only ESP8266 identity/status refresh; no seed draw, firmware write,
capture, or TX occurred. The physical setup remains the user's confirmed
31 cm antenna-centre-to-centre spacing and 29 cm PCB edge gap, with antenna
traces aligned. The independent byte-replay oracle and retrospective
innovation-specificity audit are recorded in the following section. Continue
the separately reviewed physical capture and receipt path only after its full
toolchain is qualified; do not draw a physical seed or execute the draft before
then.

### RECEIVER-INFERENCE-002 independent replay and observation audit — 2026-12-03

The new pure-byte [Board C v2 replay oracle](../python/sdr8266/e4_board_c_v2_replay_oracle.py)
independently validates an executable-shaped plan, 36-row session/capture
bundle, evidence references, bindings, state checks, E4 metadata and raw bytes,
then recomputes fixed header-only fits, frame/CRC outcomes, and the registered
720/8,000 assignment summaries. Header acceptance is reported but does not gate
a complete fit, as defined by the frozen method. It does not import the
finalizer or trust the capture manifest's `replay_ready` claim. Adversarial
review found and fixed two false-accept paths: noncanonical UTC timestamps and
missing cross-binding between the template artifact and both frozen plan
hashes. Eight focused
synthetic tests now cover those cases, mutated raw bytes, rehashed metadata,
off-row TX activity, forged readiness, and geometry. The positive gates are
software-conformance evidence only; there is no physical Board C bundle and
the oracle cannot authenticate hardware activity or a CSPRNG draw.

The [E4/CF32 innovation-specificity receipt](../research/receiver-inference-002/e4-iq-innovation-specificity-receipt.json)
applies first differences at fixed E4 lags `{0,1,4,16,64}` to the existing 36
Board-A captures. Active zero-lag r has mean/median `-0.024/+0.005`; active
specificity S has mean/median `-0.033/+0.004`, versus `-0.245/-0.188` for
matched-off. Mean paired active-minus-off S is `+0.212`, mainly because the
off scores are more negative; the result does not show positive exact-lag fast
co-variation in active rows. This is **RETROSPECTIVE_EXPLORATORY**, with no
p-values. Differencing can erase a smoothed response, and E4/CF32 share
receiver acquisition machinery. The dual-language [analysis](../research/receiver-inference-002/e4_iq_innovation_specificity.mjs),
[Python replay](../research/receiver-inference-002/e4_iq_innovation_specificity_oracle.py),
synthetic slow/fast/independent/delayed controls and tests bind the 31 cm
antenna-centre / 29 cm PCB-gap record without claiming physical placement was
independently measured.

The full local suite passes **729 tests with 2 expected Windows
symlink-privilege skips**; the combined new and existing E4/CF32 focused set
passes 19 tests. The receiver-inference workflow runs both new test suites and
uploads the hash-bound innovation report. Initial Windows runs found that
`core.autocrlf` changed raw bytes for the two receipt-pinned analysis scripts;
explicit LF checkout rules in `.gitattributes` and an LF-only regression fixed
the mismatch. All four exact-head workflows pass for code head
[`3fd59ff`](https://github.com/techrote/SDR8266/commit/3fd59ffb5bbf53fc82c6079520aad7d16ff7e2fc):
[push qualification](https://github.com/techrote/SDR8266/actions/runs/47129327567),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129327509),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129348207),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47129347670).
No board was opened, flashed or captured and no seed or TX was used in this
offline batch.

The next physical candidate remains a Board-C/right-side replication with
Board B as source and A idle, testing the combined receiver-and-path condition.
The draft pins TX 0.1.16 because the prior Board-A holdout used that exact
source image; Board B currently holds its original TX 0.1.18 image. Source
review found the fixed ASK profile table, start/stop logic and source commands
unchanged through 0.1.18, but the image hashes differ and 0.1.18 adds another
main-loop path. Keep 0.1.16 for an exact transmitter-image replication; using
0.1.18 would require a reviewed plan/hash revision and would be a close
behavioral replication. First implement and independently qualify the separate
v2 physical prepare/restore/capture/receipt path. Keep the v1 A-receiver /
C-idle controller unchanged, and do not draw a seed or execute the draft
before exact-head qualification.

## RECEIVER-INFERENCE-002 order-specificity and v2 evidence gate — 2026-12-03

The frozen retrospective E4/CF32 bit-order assay found positive exact-order
advantage in 13/18 active E4 records (median `+0.169`), versus median `-0.359`
for matched-off placebo rows. The paired active-minus-off median was `+0.501`
and positive in 16/18 pairs. All 9 active records previously decoded exactly
scored positive; among 9 exact-decode failures, 4 scored positive and the
median was `-0.089`. CF32 magnitude did not reproduce the pattern. These are
descriptive sample-domain scores from one receiver/session, not p-values,
calibrated RF, E4 semantics, or a generic payload decoder. The pinned method,
Node replay, independent Python oracle, freeze, result and four focused tests
are in the continuation entry below; independent implementations matched
9,577 numeric fields.

The offline Board C v2 capture path now binds E4 and CF32 artifacts, metadata,
schedule rows and receiver/source state, with finite-float and four-to-one
cadence checks in both finalizer and independent oracle. Failed capture rows
retain source-state evidence but do not count complete. The review inventory
now includes capture/state/replay code, runtime dependencies, focused tests,
five exact app images and build receipts. Hosted CI runs the newly added suites
and the order-specificity replay.

**Physical execution remains HOLD.** At the time this 2026-12-03 entry was
written, an independent audit found there was no production session
builder/finalizer seam that replayed and bound the seed, prepare
terminal/journal, capture manifest, restore terminal/journal, ports, and
preflight/runtime/postrun receipts together. No production seed draw or
physical operation occurred in that offline batch. The session-builder work
that addresses that seam, and its current source-integrity and qualification
gates, are recorded in the active continuation at the top of this roadmap.
The then-suggested balanced left/right alternative is not the selected
experiment: the current preregistration is the combined Board-C/right-side
replication with Board B as source and A idle. The user-confirmed fixture
geometry remains 31 cm antenna centre-to-centre and 29 cm PCB gap, with aligned
traces and boards facing down.

## RECEIVER-INFERENCE-002 E4 one-symbol-history comparison — 2026-12-03

The frozen [method](../research/receiver-inference-002/E4-SYMBOL-HISTORY-METHOD.md)
compares static, predecessor and successor scalar predictors on the existing
18-row randomized-matrix archive. All raw and sidecar hashes pass, and direct
Git-tree checks confirm the 18 sample/sidecar pairs are byte-identical to the
manifest-declared synthesis revision. The independent NumPy oracle matches
923 numeric fields from the Node report. Active median gain is only `+0.18%`
for the predecessor and `-0.76%` for the successor; active gain exceeds matched
off in 5/9 pairs for either model. The positive paired means are mostly driven
by more-negative source-off prediction, and predecessor contrast reverses in
block 3. This is **INCONCLUSIVE** for repeatable sample-domain history, with no
p-values or gates. It does not establish estimator/RF memory or sample-clock
calibration. See the [receipt](../research/receiver-inference-002/e4-symbol-history-result.json)
and detailed [interpretation](../research/receiver-inference-002/RESULTS.md#e4-randomized-matrix-one-symbol-history-model--2026-12-03).
That unchanged out-of-cohort replay on the separate 36-capture holdout is now
complete. See the new [Board A holdout result](../research/receiver-inference-002/RESULTS.md#e4-board-a-holdout-one-symbol-history-replay--2026-12-03): active predecessor gain is small, active successor mean is negative, and paired contrasts are driven mostly by poor source-off predictions. This is **INCONCLUSIVE** for active-specific history and does not identify an estimator/RF mechanism. Node and independent NumPy replay agree over 2,218 numeric fields; no physical operation occurred. The next batch is software-only qualification of the drafted Board-C/right transaction, restoration and receipt path using synthetic devices/evidence and the independent replay oracle. Resolve the pinned TX 0.1.16 versus current TX 0.1.18 image identity before any future physical plan is executable.

## RECEIVER-INFERENCE-002 completed-session receipt gate — local qualification — 2026-12-03

The Board C v2 finalizer now fails closed if only a schema-shaped session with
self-asserted restoration flags is supplied. A passing result requires raw
seed receipt, explicit ports, actual prepare and restore terminal/journal
bytes, and raw preflight/runtime/postrun state receipts. The finalizer replays
the receipt chain in a fresh temporary root, binds the prepare identity to the
capture manifest, binds restore/state identities into the session, and checks
prepare < runtime < capture < restore < postrun ordering. The new bundle
validator is included in the freeze/live reviewed-source inventory. The
independent replay still cannot authenticate serialized physical actions or
the operating system's CSPRNG origin.

Synthetic coverage rejects a missing bundle, missing/tampered restore
evidence, a restore journal linked to another prepare, capture hash mismatch,
postrun identity/hash/time mismatch, and a complete bundle without source
authenticity claims. Local checks pass: **844 tests with 3 expected
platform-dependent skips**, plus Python compilation and `git diff --check`.
The E4/CF32 order-specificity receipt replays all 36 rows/18 pairs; the
independent Python implementation agrees across 9,577 numeric fields (maximum
relative difference `4.86e-13`). A clean Windows-style checkout with
`core.autocrlf=true` preserves pinned hashes and passes both replays and the
four focused assay tests. Exact-head Windows/Linux hosted qualification is
pending.

No production seed, serial access, flash, capture or transmission occurred in
this offline batch. The user-confirmed fixture remains **31 cm antenna-centre
spacing / 29 cm PCB edge gap**, aligned antenna traces, boards facing down;
the nearby parallel high-current cable remains an unmeasured covariate. Keep
PR #22 Draft/HOLD until exact-head hosted checks pass. A later physical batch
must use a fresh review/seed receipt and the pinned TX 0.1.16 session image,
restoring Board B's original TX 0.1.18 image. Do not repeat the prior RAWBURST
q=0.16 classification sweep.

## RECEIVER-INFERENCE-002 Board B pre-write safety gate — 2026-12-03

The live prepare, restore and rollback paths now re-identify Board B's exact TX
profile and verify its off predicates immediately before an application-image
write. An active source receives only the bounded ESTOP recovery and a fresh
off readback. The durable pre-write proof is adjacent to the write intent, and
physical receipt replay rejects missing or reordered proof. Synthetic tests
cover re-armed Board B and ESTOP success/failure. The focused safety/finalizer
set passes 84 tests; the complete local suite passes **854 tests with 3
expected platform-dependent skips**. No hardware or seed was used. Exact-head
hosted checks passed for implementation commit `162acb43a025e5cb3cff79861325ff4a21935d05`:
[qualification push run #630](https://github.com/techrote/SDR8266/actions/runs/47200947548),
[qualification PR run #631](https://github.com/techrote/SDR8266/actions/runs/47200961852),
[offline lab push run #73](https://github.com/techrote/SDR8266/actions/runs/47200947564),
and [offline lab PR run #74](https://github.com/techrote/SDR8266/actions/runs/47200961965)
all passed their Windows/Linux jobs. PR #22 stays Draft/HOLD.

R&D source inspection found E4 and CF32 are generated from the same IQ_EST
decimation loop. The best next experiment is therefore the already-frozen
Board C/right, Board B-source replication of the narrow E4 profile-shape
result, interpreted as a combined board-and-station test. The recorded setup
remains **31 cm antenna-centre spacing / 29 cm PCB edge gap**, aligned antenna
traces, all boards facing down. Keep the steel rail and nearby current-carrying
cable as unmeasured environmental covariates. Physical execution requires a
fresh reviewed-source receipt and a fresh seed receipt.

## RECEIVER-INFERENCE-002 pinned firmware provenance — 2026-12-03

The source-to-image gate for the planned Board C v2 session is now implemented.
Five clean historical rebuilds passed locally with exact binary parity and
valid ESP8266 image checksums: rawburst 0.1.3, TX 0.1.16, TX 0.1.18, RX
IQ_EST 0.1.10, and rawburst 0.1.5 at 460800 baud. The machine result and
method are in the [provenance receipt](../evidence/build/pinned-firmware-provenance.json)
and [qualification note](../research/receiver-inference-002/PINNED-FIRMWARE-PROVENANCE.md).
The firmware receipt generator now binds a clean commit/tree, build command,
and source/config hashes from canonical Git blobs. The pre-seed freezer
rehashes its entire registered operational and firmware inventory before
requesting random bytes.

The complete local suite passes **860 tests with 3 expected
platform-dependent skips**; the focused freeze/provenance suite passes **23**.
Exact-head hosted qualification is pending. No seed or hardware action
occurred. Keep PR #22 Draft/HOLD until hosted jobs pass; then refresh selected
ESP8266 identities and radio-off state, issue a new review and seed receipt,
and run only the frozen 36-capture Board C/right replication. Keep the fixture
at **31 cm antenna-centre to antenna-centre and 29 cm PCB edge gap**. This
replicates the combined board-and-station path and does not calibrate RF output.

## RECEIVER-INFERENCE-002 child mergedown — 2026-12-04

PR #22 is complete and merged only into its parent PR #21. The exact candidate
`243ec2fb11ffddeb3aef35c1d952f0fd446a570f` passed all four hosted workflows:
[push qualification](https://github.com/techrote/SDR8266/actions/runs/47249009034),
[push offline laboratory](https://github.com/techrote/SDR8266/actions/runs/47249008928),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47249015995),
and [PR offline laboratory](https://github.com/techrote/SDR8266/actions/runs/47249015677).
The [normal merge commit](https://github.com/techrote/SDR8266/commit/c8022aead3783624d559095f778fd9c2a45dd526)
has first parent `5de469a33e98cf71545f5971d90f3ce0a30f6c8f` (the reviewed PR #21
base) and second parent `243ec2fb11ffddeb3aef35c1d952f0fd446a570f` (the
qualified PR #22 head).

PR #21 remains open and Draft/HOLD. Its new head must be re-reviewed and
requalified against its own base before any later merge; no parent, sibling,
ancestor, or mainline PR was included in this action. The full local repository
test discovery was incomplete, while focused local checks, full-base
`git diff --check`, and the exact-head hosted qualification/replay workflows
passed. No hardware or serial port was operated in this closeout. The full
diff retains prior Board-A/Board-B ESP8266 evidence and guarded physical tools;
structured identifier scans do not establish that retained raw sample bytes
are free of unintended ambient content. See the
[mergedown review and procedure](PR-COMPLETION-AND-MERGEDOWN.md) and [epic #26](https://github.com/techrote/SDR8266/issues/26).
