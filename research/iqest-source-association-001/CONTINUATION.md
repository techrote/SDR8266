# Active continuation — IQ_EST source association 001

**As of 2026-12-04 22:36Z.** Objective: test whether one bounded Board B ASK frame is
associated with a repeatable increase in Board C raw IQ_EST signed-code power,
using randomized bracketed-off controls and source-off shams. Method revision 5
and plan SHA-256 `D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`
remain frozen. The physical 72-capture association result is **NOT-RUN**. Both
candidate apps are installed and radio-off, but a pre-serial receipt validator
found two packaging gaps. Their fixes pass focused local checks and still need
a clean source commit, regenerated freeze, and exact-head hosted qualification
before physical capture resumes.

## Hardware map and last verified state

| Role | Physical alias | Current locator | Last verified firmware / radio |
|---|---|---|---|
| Board A | left, idle control | COM21 | rawburst 0.1.3, 80 MHz / 115200, off |
| Board B | middle, bounded source | COM12 | TX fixed 0.1.19, 80 MHz / 115200, off |
| Board C | right, receiver | COM24 | rawreg 0.2.1, 160 MHz / 115200, off |

Latest candidate-role all-board INFO/off preflight:
[`preflight-execution-20261204T222315Z.json`](../../evidence/physical/iqest-source-association-001/preflight-execution-20261204T222315Z.json),
PASS at 22:23:25Z. It verifies A/COM21 rawburst .13, B/COM12 TX .19, and
C/COM24 rawreg .2.1, all ESP8266EX/4 MiB and radio-off; B's manual gate is
off. This is no longer fresh enough for a later operation. The exact B and C
flash receipts separately pass full image readback and post-install off-state
checks. Board B TX-clock readback remains unavailable.

The fresh passive PySerial inventory at 22:16Z lists CH340 candidates COM12,
COM21, COM24 and unmatched COM28; selected-device identity is established only
by the INFO receipts. COM28, COM16, COM27, and all S3 endpoints remained
unopened. The user's left-to-right map remains A/B/C; 31 cm antenna-centre
spacing and 29 cm board-edge gap are fixed fixture metadata, not a tested
geometry effect.

The 22:17Z candidate-role preflight against the old .13/.18/.15 apps is retained
as **INCONCLUSIVE**: the selected R5 tool correctly rejected C's rawburst .15
profile. A matched INFO-only baseline then passed at 22:18Z. ROM identity
preparation for C passed at 22:20Z (esptool 4.14.0 `chip_id`; the board reset
into ROM and back, no flash write). C's pinned .2.1 image passed write verify
and full readback at 22:21:53Z. Candidate-role preflight passed at 22:22:05Z;
B's pinned TX .19 image passed write verify, full readback, safe-off and gate
checks at 22:23:15Z; the final candidate-role all-board preflight passed at
22:23:25Z. Receipts are listed in [`RESULTS.md`](RESULTS.md).

The first frozen-runner invocation stopped **before serial access, session
directory creation, capture, arm or TX** with `ValueError: receiver build
receipt path is invalid`. C's valid PASS flash receipt stored the pinned build
receipt filename/hash but omitted its path. Offline inspection also found its
preflash identity receipt was in `receiver-inference-002` instead of beside
the R5 flash receipt. The identity receipt was copied byte-for-byte into this
evidence directory, and offline validation of both flash receipts then passed.
The runner now accepts only the unique pinned RX build path for the legacy
receipt; the exact build hash, candidate image and source identity remain
required. The matching preflash INFO receipt is retained as a byte-identical
sidecar, without rewriting the physical flash receipt or build inputs. Focused
receipt and orchestration regressions pass 17/17. A trial flash-utility edit
was removed after the source-freeze generator correctly rejected its changed
fingerprint in the existing RX build receipt; the firmware artifact remains
unchanged. The runner fix is committed, but its successor freeze and exact-head
hosted qualification are still required before another physical run.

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
  discovery was not rerun). Those were pre-R5 physical checkpoints. Candidate
  images were subsequently installed and read back as recorded in the 22:36Z
  update above; exact-head checks after the receipt-contract fix remain required.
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
- The source-association runner's 22:25Z invocation checked the committed
  freeze and inputs, then stopped before serial validation because the RX
  flash receipt lacked `build_receipt_path`. It created no session directory
  and performed no capture, arm or TX. The current candidate-role preflight
  and both exact readback receipts remain the latest positive off evidence.
  Local offline replay of both flash receipts now passes after retaining the
  exact preflash identity sidecar.

## Next executable actions

1. Verify the committed pinned-path fallback and byte-identical preflight
   sidecar against the installed physical receipts; keep those receipts
   immutable. No firmware rebuild or reflashing is needed for this host-only
   runner correction.
2. Regenerate the committed host freeze from that clean checkpoint, verify it
   against the full source scope, commit the freeze, and push the exact branch.
   Require exact-head PASS for both qualification firmware jobs, the Windows
   full host suite, and the receiver-inference offline Windows/Ubuntu matrix.
   Keep PR #31 Draft/HOLD.
3. After those checks pass, re-enumerate and INFO-check A=.13/off, B=.19/off,
   C=.2.1/off. Run the already-frozen 72-capture schedule with the new exact
   head and current preflight; never retry/replace a failed row. Preserve
   partial artifacts and stop at the first failure.
4. Independently finalize all 72 rows and fixed gates. Restore Board B TX .18
   with exact readback, take the fresh candidate-role preflight, restore Board
   C rawburst .15 with exact readback, then perform a separate final A/B/C
   identity/off check.
5. Update the physical/scientific gates in `RESULTS.md`, `docs/ROADMAP.md`,
   `docs/EVIDENCE.md`, issue #1, and PR #31. Do not merge PR #31, PR #30, PR #29,
   or a parent branch without separate authorization.

## Restoration images

- Board B restore: TX fixed 0.1.18, 289,728 bytes, SHA-256
  `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- Board C restore: rawburst 0.1.5, 284,288 bytes, SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- Board A remains rawburst 0.1.3, unchanged.
