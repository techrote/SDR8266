# Active continuation — RECEIVER-INFERENCE-002

**As of 2026-12-03 · E4 36-row physical holdout PASS; exact restoration and all-radio-off verified · PR #22 Draft/HOLD**

## Objective and active result

Determine why the owned ESP8266 E4 statistic stays active/off-associated when
the evening captures fail to recover their fixed message. The bounded
header-fitted affine-clock test is complete. On 18 source-pinned records, the
fixed and affine receivers both recover 0/9 active tails; the affine receiver
produces 0/9 CRC-valid matched-off candidates. The predeclared affine
timing-rescue criterion FAILS; the broader timing cause remains INCONCLUSIVE.
The earlier 9/9 active/off scalar RMS contrast is preserved and is not
information recovery.

The subsequent frozen randomized-matrix holdout finds repeatable normalized
payload-symbol shape: own-profile active correlation exceeds matched-off in
9/9 held-out folds and wrong-profile templates in 8/9. Own-template medians
for profiles 0/1/2 are 0.908/0.858/0.990. The same header search accepted 2/9
off fits; this is descriptive sample-index shape evidence, not new frame
recovery or a physical timing result.

The frozen first-order scalar response replay on the 18 evening records
produces no new active exact-frame rescue over the fixed baseline (0/9) and no
matched-off CRC-valid accept (0/9). The preregistered sensitivity gate FAILS
for lack of active recovery. It weakens this one-pole explanation for the
corpus but leaves the observation mechanism INCONCLUSIVE; it does not change
either the fixed-clock or affine-clock 0/9 frame results.

A separate RETROSPECTIVE_EXPLORATORY allocation audit covers the 18
randomized-matrix records, not the evening-failure group. The active-minus-off
profile-margin statistic is 0.5786094466270262; 210 of 216 within-block label
allocations are lower, with six tied at the maximum and none higher (ascending
rank interval 211–216/216). This is a descriptive rank, not a p-value or
prospective confirmation. The independent Python replay exactly reproduces
the 216 statistics and all nine observed active/off fold scores. It changes
none of the fixed, affine or one-pole 0/9 frame-recovery outcomes.

A post-run review corrected the receipt's “additional recovery” calculation
from a net aggregate-count difference to a per-record exact-frame rescue
(header accepted, expected frame and CRC valid, with no exact baseline match).
The records and 0/9 result are unchanged; a synthetic equal-count loss/rescue
case now guards the decision logic. The frozen timing grid and threshold were
not changed.

The frozen 36-row prospective holdout has since completed in one physical
session. Integrity and source-state gates PASS; 9/18 active and 0/18 off rows
recover the expected frame plus CRC. The profile-shape gate passes narrowly
(720 assignments: active-specificity p=0.04028; active-minus-off p=0.04722);
the separate source-state association is p=0.000125 over 8,000 assignments.
This is one-session sample-domain evidence only. Exact original application
images were restored and read back on A/B, C remained unflashed, and all three
radios were verified off at 07:49:45 UTC. See the current continuation entry
at the end of this file for identities, hashes and the next implementation.

## Ownership and physical state

The latest verified post-run state is from `2026-12-03T07:49:45Z`: A and B
were restored to their original app images, C remained unflashed, and all three
radios reported off. The last observed locators were A/left COM21, B/middle
COM12 and C/right COM24; reidentify after any enumeration change. The three
ESP32-S3 devices remain out of scope. The Pico/ESP8285 specimen was not used.

## Reproducibility identity

- Branch: `research/receiver-inference-002`; PR #22 remains Draft/HOLD on PR #21.
- Raw data and capture-sidecar revision: synthesis
  `c3bc9bcd3965abac5e473c1eeee44645ece54b03`.
- Frozen method: [E4-AFFINE-METHOD.md](E4-AFFINE-METHOD.md).
- Executable analysis: [e4_affine.mjs](e4_affine.mjs) and
  [e4_affine_replay.mjs](e4_affine_replay.mjs).
- Result: [e4-affine-receipt.json](e4-affine-receipt.json), with all 18 data
  and sidecar SHA/count identities, both manifest hashes, and canonical source
  hashes. The archive pins 18 records across nine active/off pairs and three
  separate evening strata.
- Frozen matrix method: [E4-REPEAT-SHAPE-METHOD.md](E4-REPEAT-SHAPE-METHOD.md).
- Matrix replay and result: [e4_repeat_shape_replay.mjs](e4_repeat_shape_replay.mjs),
  [repeat_shape.mjs](repeat_shape.mjs), and
  [e4-repeat-shape-receipt.json](e4-repeat-shape-receipt.json). The independent
  Python oracle verifies the input identities, header fits and all fold scores.
- Frozen scalar response method:
  [E4-STATE-RESPONSE-METHOD.md](E4-STATE-RESPONSE-METHOD.md). Its separate
  [algorithm](e4_state_response.mjs), [pinned replay](e4_state_response_replay.mjs),
  [receipt](e4-state-response-receipt.json), and independent standard-library
  Python oracle verify all 18 source files and sidecars. The header-only model
  selection leaves source role, expected tail and CRC out of the fit.
- Retrospective profile-label allocation method:
  [E4-RANDOMIZATION-METHOD.md](E4-RANDOMIZATION-METHOD.md), replay
  [e4_randomization_replay.mjs](e4_randomization_replay.mjs), independent
  standard-library oracle [e4_randomization_oracle.py](e4_randomization_oracle.py),
  and [receipt](e4-profile-label-randomization-receipt.json). This covers the
  separate randomized-matrix captures and is explicitly exploratory, not a
  p-value or prospective physical validation.
- Pinned capture code explains the gain fields: startup INFO is recorded before
  RX PREPARE, while all 18 sidecars record the fixed profile and successful
  RF/VGA 0/0 readback before capture. This is programmed/read-back state, not
  calibrated analog gain.

## Remaining uncertainty and next executable action

The affine and first-order response grids did not recover exact frames. Affine
fitted drift landed at ±0.5 symbol for 5/9 active and 5/9 off records, and
median training-correlation increase was similar for active and off records;
fitted drift is not a physical clock measurement. The one-pole response model
produced no active rescue and should not be expanded on this same corpus. The
matrix shape result is only three blocks per profile and belongs to that
randomized capture series. Its retrospective label-allocation rank is
exploratory and does not supply prospective confirmation. The E4 scale and
RF/sample timing remain uncalibrated. Firmware, IQ-estimator-mode and transmitter strata differ across
the evening groups, so keep them separate. Further mechanism identification
needs a prospectively held-out owned session with matched source-off controls;
continue under the active physical continuation and do not reinterpret this
retrospective result as a physical validation.

The latest local Node and Python replays pass; hosted Windows/Linux CI has not
yet run on this branch head. The receiver workflow verifies the prior E4
receipts, the prospective replay and the independent oracles. The next
high-value physical check is a separately preregistered Board C/right-side
replication, with Board B as source and A idle. It is a combined board-and-path
replication, not a pure receiver-board effect. The current controller and
provisioner hardcode A as receiver and C as idle; implement a versioned,
explicit receiver/idle role path before any follow-up capture. Keep the
existing fixed geometry and cable route as recorded, freeze the new plan
before acquisition, and report C separately rather than pooling it to rescue a
failed result.

## Continuation update — E4 prospective holdout frozen — 2026-12-03

This PR #22 increment remains offline; no device, serial, firmware or RF
operation occurred. The new [method](E4-PROSPECTIVE-HOLDOUT-METHOD.md),
deterministic [36-row plan](e4-prospective-holdout-plan.json), and frozen
[template artifact](e4-prospective-templates.json) make the next session
reproducible. The plan SHA-256 is
`b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`; the
template SHA-256 is
`2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`.
The schedule freezes seed 20261203, six blocks, six profile permutations,
three active-first and three off-first pairs for each profile, and an 8,000
assignment exact one-sided randomization test. Templates average the old three
active tails per profile; the exclusion ledger pins all 18 old raw/sidecar
records.

The new Node reader validates the schedule, hashes, roles, settings, TX INFO
state, and final restore/off declarations; it reports acquisition, source
state, exact-frame-plus-CRC, raw scalar, and profile-shape outcomes separately.
The independent Python fit/statistics oracle agrees on the frozen schedule and
templates. Its maximum template error is 1.11e-16. Synthetic future-capture
tests pass 3/3, including exact active recovery, off false-positive control,
the 8,000-assignment primary test, cross-language replay parity, and rejection
of an unsafe TX window. The separate prospective Node self-test passes 22/22,
in addition to 52/52 existing E4 checks. This is software qualification only;
the physical holdout is NOT-RUN and Windows/Linux Actions for this head are
pending.

For a future physical session, use the user's already-confirmed 31 cm antenna
centre spacing and 29 cm board edge gap; do not re-ask. Main-branch records
place Board A left / Board B middle / Board C right and record the ceiling,
rail and as-found cable routing. The last recorded all-off state is in the
main branch active continuation; this offline PR #22 turn did not recheck it.
Before acquisition, refresh identity/radio-off status, restore the exact
pinned RX/TX images on A/B, leave C idle/off, capture per-row TX INFO receipts,
and end with exact original-image readback plus all-board radio-off verification.

## Historical first preflight — 2026-12-03

This update supersedes the preceding port-availability statement. The user
reconnected all three ESP8266 boards. A read-only identity plus safe-off
preflight passed at `2026-12-03T05:49:42.140340Z` and was retained under
[`evidence/physical/receiver-inference-002/preflight-20261203T054941Z`](../../evidence/physical/receiver-inference-002/preflight-20261203T054941Z).
Board A is left / COM21, ESP8266EX 4 MiB RAWBURST 0.1.3, 80 MHz and 115200
baud; Board B is middle / COM12, ESP8266EX 4 MiB TX 0.1.18, 80 MHz and 115200
baud; Board C is right / COM24, ESP8266EX 4 MiB RAWBURST 0.1.5, 160 MHz and
460800 baud. All three reported radio off. Board B also reported gate off,
shutdown checks passed and TX-clock disable issued; firmware has no TX-clock
readback. COM28 was unmatched and unopened. The enumerated COM16/COM27
VID_303A/PID_1001 endpoints remain out of scope and untouched. No firmware was
flashed, no E4 capture was taken and no custom TX was started.

The stable USB-location hash fields were removed from the four fresh preflight
JSON receipts before publication. The adjacent redaction ledger preserves the
original and sanitized file hashes and the exact fields removed. The port
locators are retained only to document this enumeration; reidentify devices
on any later enumeration.

Physical setup is fixed as the user confirmed: antenna centers 31 cm apart,
PCB edges 29 cm apart, all three PCB antenna traces in the same direction,
boards taped face-down to the artexed gypsum-board ceiling, with the steel
curtain rail about 20 cm below. The user reports a high-current cable very
close and parallel to the antenna line, supplying a couple of amps; clearance,
parallel length and current spectrum were not measured. Keep that cable, load,
and nearby objects as found during this one-session run and record the visible
route without inventing a distance. It is a covariate; the planned comparison
does not isolate geometry or RF path.

Current frozen artifact identities:

- Plan SHA-256: `b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`.
- Templates SHA-256: `2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`.
- Schedule SHA-256: `1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9`.
- Replay source SHA-256: `834a2615f750dec4046ad23adb3e06a4d87c573e2558a70b78efe11a06f96913`.

Before physical capture, an adversarial synthetic counterexample amended the
primary gate (before any new holdout capture): PASS now requires positive
active and active-minus-off margins, with one-sided `p_active` and
`p_difference` both <= 0.05 on the same 720 assignments. The independent
counterexample rejects a false pass driven by source-off inversion or a weak
active margin. The synthetic strong-profile fixture remains software-only;
it yields active mean 0.609277, off mean -0.050416, difference 0.659694,
`p_active` 0.001389 and `p_difference` 0.001389. The independent Python oracle
and Node reader agree; no physical inference follows from those fixtures.

At this point in the work the receipt adapter had not yet been implemented.

## Historical continuation — adapter audit and device availability before replug — 2026-12-03

The E4 provisioning/restoration adapter now exists in
`python/sdr8266/e4_holdout_provision.py`. It binds pinned original and target
app images, verifies exact app readbacks, installs RX 0.1.10 only on A and TX
0.1.16 only on B, never flashes C, and can restore A/B. It creates the
plan-bound preflight/install/postrun receipts required by the capture
controller. The independent audit found two needed safeguards: runtime-loss
fallback must prove the expected installed image before recovery writes, and
failure text must not expose serial identifiers. Both fixes are now in place;
all 8 provisioning tests and the 63-test focused controller/TX suite pass.
The full repository suite passes 610 tests with one Windows symlink-privilege
skip. No device has been flashed or captured.

A follow-up read-only audit added two finalization checks: the offline
finalizer now requires Board C's exact rawburst 0.1.5 radio-off receipt during
runtime preflight, before and after every row, and at runtime postrun; it also
requires Board A/B postrun off evidence. Capture failure text now passes through
the same port/USB/serial-identifier redactor used by provisioning. The host
natural-stop wait uses 250 ms UART slack after the 1.4 s firmware gate, plus a
separate 100 ms final-read grace (1.75 s maximum from the received
`TX_STARTING` acknowledgment). A retained 504-byte stop line takes about 44 ms
at 115200 baud. Firmware teardown/log scheduling has no independent worst-case
measurement; this host wait does not calibrate RF duration or power.

Restoration runtime-loss fallback remains intentionally strict. If firmware
INFO is lost, it writes the pinned original only after the alias-specific
target app is read back exactly. A corrupted/partial target image fails closed;
the adapter will not infer Board A/B ownership from a COM locator and flash
size. Preserve that receipt and positively reidentify the physical board
before a manual recovery write.

The earlier 05:49 identity/off preflight is not current readiness. At
`2026-12-03T06:32Z`, a new read-only Windows serial-port enumeration showed
only COM16 and COM27, the excluded ESP32-S3 endpoints. Neither was opened.
COM21, COM12 and COM24 were absent. Positively identify all three ESP8266s and
verify radio-off again when they are available; COM values are transient
locators.

The latest read-only Windows enumeration at `2026-12-03T07:15:35Z` again
showed only COM16 and COM27, both excluded ESP32-S3 endpoints. Neither was
opened; no ESP8266 endpoint was present.

The physical layout is confirmed: **31 cm antenna-centre spacing and 29 cm
PCB edge gap**, all three antenna traces the same way, boards facing down on
the artexed gypsum ceiling, steel rail about 20 cm below. Keep the reported
nearby parallel high-current cable, its load and other surroundings unchanged;
clearance and parallel length remain unmeasured. This experiment is limited to
the recorded one-session setup and cannot isolate the RF path.

Frozen identities remain: plan `b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`,
templates `2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`,
schedule `1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9`,
and replay source `834a2615f750dec4046ad23adb3e06a4d87c573e2558a70b78efe11a06f96913`.

After fresh positive device identification, prepare in a new evidence
directory using
`python tools/sdr8266.py tx-e4-holdout-prepare --synthesis-root .
--receiver-port <A-port> --source-port <B-port> --idle-port <C-port>
--output-dir evidence/physical/receiver-inference-002/<session>/prepare
--cable-route "as photographed; nearby high-current cable close and parallel,
supplying a couple of amps; clearance and parallel length not measured"
--install-pinned-images`. Run the frozen 36 rows once, without retries or
replacement captures. Then restore and verify exact original A/B image hashes,
confirm C remains original and all three radios are off, finalize only a
complete capture, and run both pinned Node and independent Python replay.

At that historical point physical preparation was **BLOCKED / NOT-RUN** by the
missing ESP8266 endpoints. The subsequent completed run is recorded below.

## Current continuation — E4 single-session holdout completed — 2026-12-03

### Physical state and exact source

Fresh enumeration at `2026-12-03T07:26:31Z` showed CH340 endpoints COM12,
COM21 and COM24 and additional COM28; S3 endpoints COM16/COM27 were not
opened. Sequential INFO at `2026-12-03T07:32:25Z` positively mapped the
user's left-to-right board labels as follows:

| Alias | Position | Last locator | Pre-run firmware | Post-run state |
|---|---|---|---|---|
| Board A | left | COM21 | rawburst 0.1.3, 80 MHz, 115200 | original image restored/read back; radio off |
| Board B | middle | COM12 | TX 0.1.18, 80 MHz, 115200 | original image restored/read back; radio off |
| Board C | right | COM24 | rawburst 0.1.5, 160 MHz, 460800 | not flashed; original read back; radio off |

COM28 was unmatched and unopened. COM16/COM27 and all S3 endpoints remained
untouched. No Pico/hybrid operation occurred. Last verified post-run receipt
time is `2026-12-03T07:49:45Z`; it reports all radios off. Board B's firmware
reports TX-clock-disable issued but has no TX-clock readback. No independent RF
output instrument was used.

The capture session temporarily installed RX 0.1.10 on A and TX 0.1.16 on B.
The frozen 36 rows ran once with 18 active and 18 matched-off captures across
the three profiles. The original A/B application images were read back exactly
after restoration; C was never flashed. The physical geometry is the user's
confirmed **31 cm antenna-centre spacing** and **29 cm PCB edge gap**, traces
aligned, boards facing down on the artexed gypsum ceiling, steel rail about
20 cm below. The reported close parallel cable supplied about 2 A; clearance,
parallel length and current spectrum were not measured. No geometry/cable
effect is isolated.

### Result and evidence identities

- Final original manifest SHA-256:
  `e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5`.
- Derived replay manifest SHA-256:
  `ae70da3ee04090bfc233ecaf38fbd0da6efe91071392ea9e1ddb3cb333325ebf`.
- Restoration session receipt SHA-256:
  `9ac78965036460283c59a172bc7ff0b0ab3482e7dbec9cbf018dc85218a8f6c4`.
- Host source SHA-256 used for the physical run: `tools/sdr8266.py`
  `5da92a974f0c0b959c2ff460cea8be7c927fdc2f26d1af2206764dfabfd57fd2`,
  `python/sdr8266/txcontrol.py`
  `565f3ecb03224ad4e1fba5f5debfa72c73503ed1e16f71e063f5da497f86ec15`,
  `python/sdr8266/e4_holdout_provision.py`
  `5c7ae4067142ae8d5ccd78dc081373359dba44b348874c52299cd133d29d3e45`,
  and `python/sdr8266/receipt_redaction.py`
  `86e7daedceddac929103f5db1f01beab0f023da21c7ca2cbc03ef676cd8c5101`.
- Capture evidence:
  [`evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z`](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z).
- Both Node and independent Python readers passed through an invocation
  receipt. The pinned readers expected phase/alias duplicated in each
  source-state reference; the physical manifest instead stores them inside
  the referenced hash-bound receipt. The adapter verifies all 36 original
  receipts and adds only those two derived fields to a separate replay copy.
  The Python oracle consumed that adapted manifest; the invocation receipt
  binds both manifests, plans, templates, tools and reports. The original
  capture manifest was not changed.
- The transient incomplete capture accumulator embeds a startup INFO
  transcript containing an unnecessary per-chip identifier. The original is
  retained locally and excluded from Git. Its byte-preserving redacted mirror
  and [redaction ledger](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.source-redaction.json)
  are committed; one `chip_id` value changed and every other byte stayed the
  same. The original hash is linked to the mirror, and offline replay reads
  finalized row evidence rather than the original accumulator.
- Acquisition integrity and source-state: **PASS**.
- Exact expected frame plus CRC: 9/18 active; 0/18 off.
- Profile-shape primary gate: **PASS in this single session**, narrowly;
  active-specificity p=0.0402778 and active-minus-off p=0.0472222 (720
  assignments).
- Source-state association: p=0.000125 (8,000 assignments). This does not
  establish frame recovery, calibrated power, sample rate, or generic I/Q.
- Local software: 617 unittest cases PASS with one Windows symlink-privilege
  skip; focused controller/TX 63/63, provision 8/8 and adapter/receipt 7/7.
  Node prospective self-check 22/22; independent replay agrees within
  1.49e-8 scalar/fit and 2.22e-16 shape error. Hosted Windows/Linux CI is
  pending for this branch head.

### Next executable action

Implement a separately versioned role-aware E4 experiment path so receiver and
idle board aliases are explicit in plans, provision/restore receipts,
controller ports, replay validation and evidence. Then preregister a new
Board-C/right-side 36-row replication with Board B as source and Board A idle;
install RX 0.1.10 only on C, preserve the same profiles/settings and frozen
analysis gates, and restore B/C originals with all-board off verification.
Keep the result separate from this Board-A/left-side session. The comparison
tests the combined receiver-and-path condition, not a pure board effect.
