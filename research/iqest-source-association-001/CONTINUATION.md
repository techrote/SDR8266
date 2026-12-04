# Active continuation — IQ_EST source association 001

**As of 2026-12-04.** Objective: test whether one bounded Board B ASK frame is
associated with a repeatable increase in Board C raw IQ_EST signed-code power,
using randomized bracketed-off controls and source-off shams. The current
pre-data method is revision 5 in [`METHOD.md`](METHOD.md); the exact frozen
plan is [`plan.json`](plan.json), SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
Physical association data remain **NOT-RUN**.

## Hardware map and last verified state

| Role | Physical alias | Current locator | Last verified firmware / radio |
|---|---|---|---|
| Board A | left, idle control | COM21 | rawburst 0.1.3, 80 MHz / 115200, off |
| Board B | middle, bounded source | COM12 | TX fixed 0.1.18, 80 MHz / 115200, off |
| Board C | right, receiver | COM24 | rawburst 0.1.5, 160 MHz / 460800, off |

Latest positive INFO/off receipt: [`device-state-refresh-20261204T1933Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T1933Z.json),
PASS at 19:32:39Z. The owner-confirmed left-to-right role mapping is A/COM21,
B/COM12, C/COM24. COM28 remains unmatched; COM16/COM27 and all other S3
endpoints remain outside scope and unopened. Re-enumerate and positively
identify selected targets again immediately before any flash, capture, or
transmission.

The latest passive enumeration is
[`host-port-inventory-20261204T1949Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T1949Z.json):
CH340 candidates COM12/21/24, unmatched COM28, and excluded S3-class COM16/27.
It opened no serial endpoints and observed no radio state. The latest INFO/off
receipt remains the separate 19:32Z observation above; recheck selected board
identity and radio-off state immediately before any physical action.

The source-association candidate preflight attempt at 17:52Z is preserved at
[`preflight-baseline-20261204T1753Z.json`](../../evidence/physical/iqest-source-association-001/preflight-baseline-20261204T1753Z.json)
and is **INCONCLUSIVE** because that tool expects Board C rawreg .2.1 while it
was still rawburst .15. It performed no capture, flash, arm, seed draw, or TX.
Use the separate baseline identity receipt above for the current .13/.18/.15
state; do not misread the candidate preflight failure as evidence of a radio
state change. Board B's TX-clock readback is unavailable and provides no
independent RF-output evidence.

## Frozen physical method

Board A stays idle, Board B runs fixed TX .19 profile 0 at requested channel
1 / 2412 MHz, and Board C runs `rxrawreg160timing` 0.2.1-rawreg at 160 MHz /
115200 baud. The receiver collects 64 outputs (`k=11`, D=16, fixed RF0/VGA0)
as 1,024 raw 12-byte IQ_EST register records and emits command-accept/first-IQ
CCOUNT telemetry. Candidate image: 294,128 bytes, SHA-256
`6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624`.
The clean-source build receipt is PASS at
[`rx-iqest-raw-register-0.2.1-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json),
SHA-256 `8E9BAC2F1B99C4D6927F94C99A09A834B1F2F11A2C9F81073E20557A753F9DFA`,
bound to source commit `0ad3f4e0cb25e7de1465d818804857468f434d0b`. Target
execution and physical flash remain **NOT-RUN**.

The schedule is 12 randomized `off/on/off` source blocks plus 12 source-off
center-slot sham blocks. Keep the fixed 10/12-positive and 3× control-magnitude
scientific gate unchanged. The setup supports only a frame-level
source-associated estimator-code response; it does not separate radiative
from conducted coupling or calibrate RF output, IQ_EST meaning, sample rate or
PLL scale.

Revision 5 corrected an impossible R4 transfer limit before any physical
association data. At 115200 baud, 12,864 payload bytes require 1.117 s on 8N1
before frame/text overhead, so capture return is bounded at 2.0 s. This is a
host-transfer gate only. The acquisition-overlap gates remain: at least 600 ms
conservative source-frame remainder after full query RTT, one stale-symbol
allowance and 500 us; no more than 100 ms gate-response-to-CAPTURE write; no
more than 200 ms CAPTURE-write-to-RX_BEGIN; command-accept-to-first-IQ no more
than 10 ms by raw-wire-verified CCOUNT; and all 63 output intervals valid
with a span no greater than 100 ms. The source-off capture baseline was
54.58665–54.610175 ms; these are CPU-local application timing checks, not an
RF aperture or shared sample clock. Natural-stop line read time after capture
is recorded for diagnostics only and is not compared with capture timing.

The earlier plan revisions are preserved byte-for-byte:

- Revision 1: `plan-initial-v1.json`, SHA-256
  `B81D60AFCAAB901CCC04DF70F9155D049BBC3E6C370AC1B9847EBF91AF8FA590`.
- Revision 2: `plan-revision-2-before-wire-timing-gates.json`, SHA-256
  `EBFAB2371D9B36FC664A71645687CA29E0574BD2DD78578D545BC2EBCF95A549`.
- Revision 3: `plan-revision-3-before-command-accept-timing.json`, SHA-256
  `495E85C4E3543C8998A37D3EFECB98619F17AB0B3FEB90311C40B48C0B0F0BF6`.
- Revision 4: `plan-revision-4-before-transfer-deadline.json`, SHA-256
  `E5396611F5FDDB746D57428FE39053D8EFE382E8A4A9521966C15E4A225A8971`.

## Implementation and qualification state

- The R5 coordinator runs the frozen 24-block / 72-capture schedule with
  explicit A/B/C identity checks, source INFO/gate/ACK/stop receipts,
  independent saved-wire replay, first-failure stop, single-ESTOP recovery,
  Ctrl+C cleanup, and final all-board off checks.
- The scorer reverses exact CF32 normalization to signed int16 code power and
  applies the fixed active/off/sham rule. The independent finalizer binds
  image provenance, plan/order, hashes, saved wire, replay, and source-control
  receipts before scoring.
- The `.2.1` candidate image is tracked at `dist/rxrawreg/` and its preserved
  linked-memory receipt is PASS at
  [`rx-iqest-raw-register-0.2.1-160mhz-map.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz-map.json):
  exact ELF SHA, 12 KiB BSS capture buffer, and 34,424 bytes static headroom.
  The source-bound receipt hash and commit are given above.
- Focused implementation suites pass 83/83, including build-image parity,
  raw-wire replay, timing boundaries, full schedule orchestration and fresh
  restore-preflight gates. Full discovery on the pre-recovery source head
  passes **945 tests**, 3 skipped, in 918.846 s.
- At pre-recovery head `8060787e350b4474b0743748ac2ffb3802620941`, hosted
  firmware builds passed and the receiver-inference offline laboratory passed
  on Ubuntu and Windows. Push and PR qualification failed only in three
  Windows orchestration tests because `plan.json` was checked out with
  different line endings from its pinned raw-byte hash. The active plan now
  has an explicit LF checkout rule; a simulated clean Windows checkout kept
  SHA-256 `D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`,
  and those seven orchestration tests pass locally. These old hosted runs do
  not qualify the corrected head.
- Board B's ROM recovery accepts an incomplete flash receipt and a verified
  TX .19 install receipt if its app later stops answering; wrong or incomplete
  readbacks remain rejected. Future-dated source receipts are blocked before
  port validation. Board C now has a preflash ROM-identity receipt and
  ROM-matched .15 recovery path. Baseline creation time must be timezone
  aware, not future-dated, and no later than completion. ROM-prep receipt
  updates are atomically replaced and flushed;
  tests cover wrong identity, failed/interrupted writes, readback failure,
  unsafe final status and interrupted port validation. All ten fake-device
  Board C recovery tests pass. The current focused local run passes 103
  source-association, orchestration, ROM-recovery, raw-register build/map/replay,
  flash/restore and RX-wire tests; seven distinct source-freeze integration/edge
  tests also pass in targeted runs (110 unique targeted tests total; full
  discovery was not rerun). No candidate image has been flashed; exact-head
  hosted checks remain required.
- R5 host provenance now has an executable source-freeze generator/verifier at
  `tools/freeze_iqest_source_association_host.py`. It binds the exact plan,
  method, runner/finalizer/replay, all local SDR8266 Python and tools sources,
  firmware/configuration, candidate images and source-bound receipts, both
  exact restoration images and legacy build receipts, dependencies, workflow
  and selected tests. Restoration receipts retain image hashes and historical
  rebuild parity but are explicitly not source-bound. It verifies candidate
  build source/image links, rejects missing or post-build-added firmware inputs,
  and captures Git blob plus current Windows working-tree hashes. The runner
  and finalizer verify before operation imports and use a fresh temporary
  Python bytecode cache. The tracked freeze JSON has an LF checkout rule. The
  run command requires
  the committed freeze plus an operator-supplied full passing-head SHA before
  any serial validation. Hosted CI results must be confirmed separately; the
  verifier checks the supplied SHA against local `HEAD`. The session saves a
  copy and the finalizer checks its hash and pre-serial PASS receipt against
  the real checkout before scoring. New physical evidence under the two ESP8266
  evidence roots is permitted during the session; tracked source edits and
  untracked files elsewhere block it. The frozen source receipt is NOT-YET
  CREATED because TX .19's old build receipt has no source provenance.
- The latest passive PnP/PySerial inventory at 19:49Z lists CH340 COM12/21/24
  and unmatched COM28, with S3-class COM16/27 excluded. Fresh INFO-only status
  at 19:32:39Z PASSes A/COM21 .13, B/COM12 .18, C/COM24 rawburst .15; all
  ESP8266EX/4 MiB/radio-off. The 19:49Z inventory opened no port and observed
  no radio state; the last positive firmware/off observation remains 19:32Z.

## Next executable actions

1. Commit this recovery/provenance implementation and its focused passing tests
   as one coherent batch. Then perform a fresh clean PlatformIO TX 0.1.19 build
   and compare its output SHA with the pinned `D71C...AD101` image. Only if it is
   byte-identical, generate a source-bound TX receipt with
   `tools/firmware_receipts.py` and commit it. If the build differs, retain the
   evidence and investigate; do not substitute the new image into R5.
2. From the clean source-bound code/artifact commit, generate and commit
   `research/iqest-source-association-001/host-source-freeze.json`. Push these
   commits to PR #31's existing branch. PR #31 stays OPEN Draft/HOLD and targets
   PR #30's `research/rx-raw-register-replay-001` branch; #30 and #29 stay
   untouched.
3. Require passing exact-head qualification on the final source-freeze commit,
   including the Windows full suite, both qualification firmware jobs, and the
   Windows/Ubuntu receiver-inference offline matrix. The older runs at `8060787`
   do not qualify any new head.
4. Re-enumerate and freshly INFO-check A=.13 / B=.18 / C=.15. Prepare the
   sanitized Board C ROM identity receipt against that same fresh baseline.
   Flash the pinned `.2.1` receiver only on positively identified Board C and
   verify exact image readback. If that app cannot answer, use the pinned
   ROM-matched .15 recovery tool. Recheck A/B/C roles and radio-off.
5. Generate a fresh candidate-role all-board preflight with A=.13, B=.18 and
   C=.2.1. Install Board B TX .19 only with that PASS receipt and exact
   readback; then create a second fresh all-board preflight for the frozen
   runner. Execute with `--source-freeze` and the final exact `--qualified-head`
   SHA. Run the fixed 72-row session without retries. On any failed row,
   preserve partial evidence and stop. Finalize offline; restore Board B TX
   .18, then obtain a fresh candidate-role preflight and restore Board C
   rawburst .15. Verify both exact readbacks and finish with a separate fresh
   all-board radio-off preflight.
6. Record physical and scientific gates in `RESULTS.md`, `docs/ROADMAP.md`,
   `docs/EVIDENCE.md`, issue #1 and PR #31. Keep PR #31 Draft/HOLD; do not merge
   PR #30, PR #29 or any parent without separate authorization.

## Restoration images

- Board B restore: TX fixed 0.1.18, 289,728 bytes, SHA-256
  `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- Board C restore: rawburst 0.1.5, 284,288 bytes, SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- Board A remains rawburst 0.1.3, unchanged.
