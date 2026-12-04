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

Latest positive INFO/off receipt: [`device-state-refresh-20261204T1753Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T1753Z.json),
PASS at 17:53Z. Latest passive enumeration:
[`host-port-inventory-20261204T175203Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T175203Z.json)
lists CH340 COM12/21/24 and unmatched COM28, plus excluded ESP32-S3-class
COM16/27. User-confirmed left-to-right role mapping is A/COM21, B/COM12,
C/COM24. COM28 remains unmatched; COM16/COM27 and all other S3 endpoints
remain outside scope and unopened. The passive scan establishes transport
candidates only. Re-enumerate and positively identify selected targets again
immediately before any flash, capture, or transmission.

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
This image is locally compiled but is not yet bound to a clean committed
build receipt or authorized flash receipt.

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
  A clean committed source-bound build receipt is still pending.
- The build-image parity and restore-preflight hardening suites pass 22/22.
  R5 deadline-boundary and source-association tests are present. Full local
  discovery, a clean post-hardening target build, source-bound receipt, and
  exact-head hosted qualification remain to be completed on this branch.

## Next executable actions

1. Finish the audited provenance and restoration-gate changes, preserve the
   `.2.1` linked-memory receipt, commit cleanly, rebuild and issue the
   source-bound build receipt, then pin that receipt hash in capture/scorer
   validation.
2. Run focused and full local checks plus exact-head hosted qualification.
   Keep the existing PR #30 branch and PR unchanged; create a Draft/HOLD child
   PR only after the qualified branch is pushed.
3. Re-enumerate and freshly INFO-check A=.13 / B=.18 / C=.15. Flash the
   pinned `.2.1` receiver only on the positively identified Board C, with
   exact readback. Recheck A/B/C roles and radio-off before installing Board
   B TX .19.
4. Run the frozen 72-row session only with passing fresh preflight receipts.
   On any failed row preserve the partial artifacts and stop. Finalize
   offline (its `result` covers scientific gates only); restore Board B TX .18,
   then save a fresh candidate-role A/B/C radio-off preflight and pass it to the
   Board C restore tool before restoring rawburst .15. Verify exact readback
   for both images and finish with a separate all-board radio-off preflight.
5. Record physical and scientific gates in `RESULTS.md`, `docs/ROADMAP.md`,
   `docs/EVIDENCE.md`, issue #1, and the stacked Draft/HOLD PR. Do not merge
   PR #30 or any parent PR without separate authorization.

## Restoration images

- Board B restore: TX fixed 0.1.18, 289,728 bytes, SHA-256
  `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- Board C restore: rawburst 0.1.5, 284,288 bytes, SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- Board A remains rawburst 0.1.3, unchanged.
