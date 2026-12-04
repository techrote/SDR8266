# Active continuation — IQ_EST source association 001

**As of 2026-12-04 21:46Z.** Objective: test whether one bounded Board B ASK frame is
associated with a repeatable increase in Board C raw IQ_EST signed-code power,
using randomized bracketed-off controls and source-off shams. The current
pre-data method is revision 5 in [`METHOD.md`](METHOD.md); the exact frozen
plan is [`plan.json`](plan.json), SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
Physical association data remain **NOT-RUN** and execution is held until the
host-clock and build-receipt pin corrections are committed, re-frozen, and pass
exact-head CI.

## Hardware map and last verified state

| Role | Physical alias | Current locator | Last verified firmware / radio |
|---|---|---|---|
| Board A | left, idle control | COM21 | rawburst 0.1.3, 80 MHz / 115200, off |
| Board B | middle, bounded source | COM12 | TX fixed 0.1.18, 80 MHz / 115200, off |
| Board C | right, receiver | COM24 | rawburst 0.1.5, 160 MHz / 460800, off |

Latest positive INFO/off receipt:
[`device-state-refresh-20261204T203301Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T203301Z.json),
PASS at 20:33:20.796Z. It confirms A/COM21 rawburst .13, B/COM12 TX .18,
and C/COM24 rawburst .15; all three are ESP8266EX/4 MiB and radio-off. Board
B's TX-clock readback is unavailable. This receipt is older than the 15-minute
runtime-preflight limit as of this record and is not valid as the preflight for
execution. Positively reidentify and verify off state immediately before any
flash, capture, or transmission.

Latest passive enumeration:
[`host-port-inventory-20261204T214134Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T214134Z.json),
at 21:41:34Z. It saw CH340 bridge candidates COM12/21/24/28; COM28 remains
unmatched. The owner reports all three Wemos data cables connected to this PC.
No serial endpoint was opened, no MCU identity or board role was inferred, and
no radio state was observed. The 20:51Z inventory remains historical. The
20:33Z identity/off receipt above is still the latest positive firmware state
and is too old for the operation-time preflight.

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
SHA-256 `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770`,
bound to source commit `a78eb85588fbcb0e783fcce5bf88004ecba6a337`. The host-clock
fix changed `rxwire.py`, an input in this source-bound receipt, so the candidate
was rebuilt cleanly at `a78eb855`; its image SHA and ELF SHA remained byte-for-
byte identical. Target execution and physical flash remain **NOT-RUN**.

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
- Historical implementation checks remain recorded: 83/83 early focused
  tests; 945 full-discovery tests with 3 skips at pre-recovery head `8060787`;
  and a later 103-test operational run plus 7 distinct source-freeze tests.
  These are historical checkpoints, not current full-suite verification.
- At pre-recovery head `8060787e350b4474b0743748ac2ffb3802620941`, hosted
  firmware builds passed and the receiver-inference offline laboratory passed
  on Ubuntu and Windows. Push and PR qualification failed three Windows
  orchestration tests because `plan.json` had different line endings from its
  pinned raw-byte hash. The LF checkout fix resolved that failure; this older
  issue and its receipts remain historical and do not qualify later heads.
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
- R5 host provenance has an executable source-freeze generator/verifier at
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
  a committed freeze plus an operator-supplied full passing-head SHA before
  any serial validation. Hosted CI results must be confirmed separately; the
  verifier checks the supplied SHA against local `HEAD`. The session saves a
  copy and the finalizer checks its hash and pre-serial PASS receipt against
  the real checkout before scoring. New physical evidence under the two ESP8266
  evidence roots is permitted during the session; tracked source edits and
  untracked files elsewhere block it. TX .19 now has a source-bound build
  receipt. The clock-fix build refresh changed the RX receipt hash from the
  previously pinned `8E9BAC...53F9DFA` to
  `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770` while
  preserving the candidate image. A selected local run exposed stale pins in
  the scorer and capture loader; both constants now match the refreshed
  receipt. The exact regression passes 1/1, and the final four-module focused
  run passes 56/56 on Python 3.12.10. The committed `b19452c` source freeze
  predates these two pin edits and is stale; regenerate it from the next clean
  source/documentation commit, then commit and verify that freeze before push.
- Exact-head hosted status at `3fbcff8acc4bb38b11dffdc9ebcdeaf62fedb457`:
  push run `47419458202` and PR run `47419467140` firmware jobs **PASS**;
  receiver-inference offline Windows and Ubuntu jobs **PASS** in run
  `47419467240`. Both Windows full qualification
  host jobs **FAIL** after the first active row (`a10-on`), at five completed
  captures, in the two schedule-orchestration tests. Python 3.12.10 on Windows
  reports `time.monotonic_ns()` as `GetTickCount64()` with 15.625 ms
  resolution; measurements inside one tick were identical, failing strict
  endpoint ordering and the request-to-`RX_BEGIN` check. The failure was
  reproduced locally. The [runtime receipt](../../evidence/host/python312-clock-info-20261204T211700Z.json)
  records `perf_counter()` as `QueryPerformanceCounter()` with 100 ns
  resolution on this host. Python's [3.12 time documentation](https://docs.python.org/3.12/library/time.html#time.perf_counter)
  defines it as the highest-resolution short-duration clock, and the [pinned
  CPython 3.12.10 source](https://github.com/python/cpython/blob/v3.12.10/Python/pytime.c)
  shows the Windows implementation.
- The runner and `rxwire` now use `perf_counter_ns()` consistently for the
  serialized host timing endpoints. The frozen plan, method, thresholds and
  scientific decision rule are unchanged. The initial 48/48 runs predated the
  refreshed build receipt and did not catch its stale runtime pin. After both
  pins were corrected, the focused freeze/orchestration/scorer/RX-wire set
  passed 56/56 on Python 3.12.10 in 280.109 s; Python 3.13 clock-focused
  results remain historical. These are local results only. Exact-head hosted
  qualification is pending.
- The 21:41:34Z passive enumeration lists CH340 bridge candidates COM12/21/24/28;
  COM28 is unmatched and the owner reports all three Wemos cables connected.
  No endpoint was opened and no identity or radio state was observed. The
  latest positive identity/off receipt is 20:33:20.796Z and identifies A/COM21
  `.13`, B/COM12 `.18`, C/COM24 `.15`, all radio-off; it must be refreshed
  immediately before any physical operation. No flash, capture, TX arm/start,
  or RF measurement has occurred.

## Next executable actions

1. Commit the two corrected RX build-receipt pins and these operational
   records. Regenerate and commit the source freeze after that clean source
   commit; verify that it binds both updated host sources and selected tests.
2. Push the final frozen head to PR #31 and require exact-head PASS for both
   qualification firmware jobs, the Windows full host suite, and the
   receiver-inference offline Windows/Ubuntu matrix. The `3fbcff8` checks and
   older `8060787` checks do not qualify the new head. Keep PR #31 Draft/HOLD.
3. After CI passes, freshly enumerate and INFO-check A=.13, B=.18, C=.15 and
   all radio-off; prepare the sanitized Board C ROM identity receipt from that
   same fresh baseline. Flash the pinned `.2.1` image only on positively
   identified Board C and verify exact readback. If its app cannot answer, use
   the pinned ROM-matched .15 recovery tool.
4. Produce a fresh candidate-role preflight for A=.13 / B=.18 / C=.2.1. Install
   Board B TX .19 only with that PASS receipt and exact readback; then obtain a
   second fresh all-board preflight for the frozen runner. Execute the fixed
   72-row session with the committed source freeze and exact passing-head SHA.
   Do not retry or replace a failed row; preserve partial artifacts and stop.
5. Independently finalize the session, restore Board B TX .18 and Board C
   rawburst .15 using the pinned images and procedures, verify exact readbacks,
   and finish with a separate fresh A/B/C radio-off identity receipt.
6. Record physical and scientific gates in `RESULTS.md`, `docs/ROADMAP.md`,
   `docs/EVIDENCE.md`, issue #1 and PR #31. Do not merge PR #31, PR #30, PR #29,
   or a parent branch without separate authorization.

## Restoration images

- Board B restore: TX fixed 0.1.18, 289,728 bytes, SHA-256
  `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- Board C restore: rawburst 0.1.5, 284,288 bytes, SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- Board A remains rawburst 0.1.3, unchanged.
