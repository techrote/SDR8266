# Evidence and qualification contract

[Main raw-register recovery](MAIN-RAWREG-RECOVERY-20261223.md)
and [separate S3 review](MAIN-S3-REVIEW-20261223.md), 23 December 2026:
four exact donor commits retained locally; portable fix on a review draft.
One-shot NOT-RUN; S3 tracked patch HOLD pending named missing inputs.

## RXRAWREG-023 execution-guard hardening — 2026-12-05 10:28Z

Local focused verification passed **110/110** tests for the one-shot capture,
independent analysis, finalizer, hosted-CI timestamp validation, source freeze,
diagnostic flashing, ROM identity/recovery and restoration paths. Coverage now
includes forged-provenance rejection at the capture API boundary, alternate
capture/lock path rejection, subsecond CI chronology, and a stale post-ROM
source-off receipt or timed-out ROM query blocking flash write. Plan revision 3 is SHA-256
`3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0`.

These results are local software tests, not target execution. No endpoint was
opened. The source freeze and exact-head hosted workflows remain pending; the
physical one-shot is **NOT-RUN**. Current port ownership and radio-off state
must be refreshed only after exact-head CI passes. Keep the prior `.2.2`
timing-gate failure below immutable.

## `.2.2` buffered-reader smoke — timing gate failed; restored — 2026-12-05 07:24Z

The exact-head workflows passed at `c88e388e`. A fresh all-board baseline and
Board C ROM identity passed before the pinned `.2.2` image was flashed and
fully read back. One source-off capture then passed integrity and independent
wire replay (1,024 raw-register records, 64 exact IQ outputs, no CRC or
sequence errors), while the frozen CAPTURE-write-return-to-`RX_BEGIN` host
gate failed at 221.7916 ms against 200 ms. `RX_ACCEPT` passed at 10.0744 ms.
No retry or controlled TX occurred. The receiver was disarmed, Board C was
restored to exact `.15` readback, and the final A/B/C off check passed. The
[machine analysis](../evidence/physical/iqest-source-association-002/reader-smoke-001/20261205T0720Z/analysis.json)
links the capture, replay, flash, restoration and final-state receipts. Overall
smoke disposition is **INCONCLUSIVE** for receiver qualification; the specific
timing gate is **FAIL**. This is not source-association or calibrated RF
evidence. Keep PR #32 Draft/HOLD and preserve the frozen 200 ms gate for any
new versioned smoke. The 485-byte `RX_BEGIN_RAWREG` line plus CRLF took
42.2682 ms from first-byte to line-complete observation, closely matching its
42.2743 ms 115200-baud 8N1 serialization estimate. The 179.5234 ms to first
byte remains unexplained. Pinned firmware turns Wi-Fi off before the header;
the local Arduino ESP8266 SDK source has an asynchronous mode-change poll and
force-sleep delays, making shutdown a hypothesis rather than a measured cause.
A new `.2.3`/460800 source-off one-shot with CCOUNT timing reported after
RX_BEGIN is planned; the existing gate and header format stay fixed.

## `.002` buffered-reader pre-capture block and restoration — 2026-12-05 06:50Z

The first one-capture runner invocation was **BLOCKED before capture**. Board C
had passed the exact `.2.2` flash/readback gate, but host validation rejected
the real preflash receipt before opening a serial port or creating a smoke
output directory. The initial exception and post-hoc source/receipt analysis
are preserved in
[`attempt.json`](../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/attempt.json)
and
[`analysis.json`](../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/analysis.json).
No capture or TX command occurred.

The root causes were that A/B firmware INFO omits `serial_baud` while their
identity receipt records `host_baud`, and the frozen method requires an exact
Board B gate response that the prior INFO-only preflash producer did not save.
The test fixture had fabricated both fields. The runner contract and fixture
now match the real status schema; the selected-board baseline identity tool
adds a bounded read-only `TX GATE?` query and the runner requires the exact
receipt command order `["INFO", "TX GATE?"]`. An independent review found the
baseline's imported parsing and TX-off helpers were not yet pinned. The source
freeze now hashes the wrapper, implementation, tests, `rawburst_capture.py`,
`txcontrol.py`, and their focused tests; their checkout line endings are pinned
to LF. The 72-row scientific plan and thresholds are unchanged.

After the block, a fresh candidate-role A/B/C preflight passed. Board C was
restored with ROM continuity and full-image readback PASS at
[`restore-iqest-reader-smoke-blocked-20261205T0623Z.json`](../evidence/physical/receiver-inference-002/restore-iqest-reader-smoke-blocked-20261205T0623Z.json).
The final A/B/C identity/off receipt passes at
[`device-state-after-reader-smoke-blocked-restore-20261205T0625Z.json`](../evidence/physical/receiver-inference-002/device-state-after-reader-smoke-blocked-restore-20261205T0625Z.json).
Current source changes pass **84/84** baseline identity, reader-smoke, source
freeze and RX-wire tests and **70/70** rawburst-capture and TX-control helper
tests, source-freeze verification, Python compilation and `git diff --check`;
hosted exact-head checks are pending. A 06:41:49Z read-only identity refresh passes for A/COM21 rawburst
.13/off, B/COM12 TX .18 with exact gate-off/shutdown predicates, and C/COM24
rawburst .15/off. The receipt is
[`device-state-refresh-20261205T064148Z.json`](../evidence/physical/receiver-inference-002/device-state-refresh-20261205T064148Z.json).
The 06:42:21Z passive port inventory is
[`host-port-inventory-20261205T064221Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261205T064221Z.json);
it records CH340 candidates COM12/21/24, unmatched COM28 and excluded
S3-class COM16/27, with no endpoint opened. No new candidate flash or capture
may occur before both push and PR workflows pass at the corrected head, and a
new post-CI baseline must be collected.

## `.002` buffered-reader runner integration — 2026-12-05 05:59Z

The integrated one-capture `.2.2` runner/finalizer passes independent
read-only review, stable source-freeze verification and the focused suite
(**68/68** across freeze, runner and RX reader tests). A stale hard-coded plan
digest was caught by the first rerun after a readiness-text change; the plan
pin and generated freeze were corrected before the passing run. This is source
and host-test evidence only; physical smoke is NOT-RUN and exact-head hosted
CI is pending.

Fresh passive inventory
[`host-port-inventory-20261205T055331Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261205T055331Z.json)
records CH340 candidates COM12/21/24, unmatched COM28 and excluded S3-class
COM16/27. The CH340 bridge does not identify COM28's attached board. The scan
opened no endpoint and did not observe firmware or radio state.
The owner confirms all three Wemos USB data cables are connected to this PC.
After exact-head push and PR workflows pass, reidentify and verify off state
on only the three selected ESP8266 boards before the pinned physical smoke.
COM28 and both S3 ports remain unopened.

## Buffered-reader interruption recovery — 2026-12-05

The host reliability fix is committed on the PR #32 branch at
`08020f5b5d5d448fca0fbe78640a17eb9a5c358d`. It retains raw ACK/BEGIN/RX_END
lines and capture chunks until persisted; default Windows CLI Ctrl+C is deferred
until pyserial-returned bytes reach that retained queue. An attempted RX
ARM/PREPARE without verified RX_END triggers a bounded verified DISARM and an
attempt receipt. A complete RX wire is staged as `.partial.s26wire` before
offline decode and atomically promoted after success. Focused `tests.test_rxwire`
passes 36 tests, including synthetic read-to-buffer and acceptance-line
interruption recovery plus RX_END interruption dispatched with
`signal.raise_signal(SIGINT)`, exactly-once wire recovery and cleanup. Python
compilation and `git diff --check` pass. This guarantee is
scoped to the `.2.2` early-ACK buffered path; older non-early-ACK paths still
use raw pyserial. The second
Ctrl+C cleanup path records FAIL and does not claim the receiver is off.

The `.2.2` firmware image is unchanged: 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`. The
source-bound build receipt
[`rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`](../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json)
passes the existing linked-memory gate with 34,360 B static headroom; target
execution remains NOT-RUN. No physical capture has used the buffered reader.

The 05:24:14Z passive inventory
[`host-port-inventory-20261205T052414Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261205T052414Z.json)
lists mapped COM12/21/24 CH340 candidates, unmatched COM28 and excluded
S3-class COM16/27. It opened no endpoints and did not observe firmware or radio
state. COM28 remains unmatched; the three ESP8266 ports still require immediate
pre-operation INFO and radio-off verification. The owner confirms all three
Wemos data cables are connected to this PC. The source-on 2 s transfer gate
remains NOT-TESTED.

## Initial buffered host-reader checkpoint — 2026-12-05 (superseded)

The earlier 52-test checkpoint and its receipt remain historical. The latest
interruption-retention implementation and current source-bound build receipt
are recorded above.

The new capture-scoped bulk reader is committed in PR #32 at `7942c751`; it
preserves serial read-ahead across response and binary boundaries and reports
host observation timestamps. Focused local tests pass 52/52. The exact `.2.2`
firmware image is unchanged and is bound by the refreshed
[`build receipt`](../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-434a3750.json)
and [memory-map receipt](../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-7942c75-map.json).
No physical capture has yet used the buffered reader; that qualification is
NOT-RUN. A passive 03:59:31Z PnP inventory
[`host-port-inventory-20261205T035930Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261205T035930Z.json)
lists COM12/21/24/28 CH340 candidates and excludes COM16/27 as S3-class; it
opened no endpoints and carries no identity/off state. The user confirms the
three ESP8266 USB data cables are connected to this PC. The source-on 2 s
transfer gate remains NOT-TESTED.

## IQ_EST command-accept source-off qualification — 2026-12-05

### Latest session — PASS, 12/12 source-off captures

The second, separately identified session completed under the unchanged
[preregistered plan](../research/iqest-command-accept-timing-001/PLAN.json).
All 12 acquisition-integrity, host ACK, CCOUNT, transform, independent replay
and finite-transfer gates passed. Host write-start to ACK median was
169.8322 ms (169.4971–170.5458 ms). The
[finalizer receipt](../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/finalization.json)
reports PASS and binds the row results, 0.2.2 candidate flash/readback,
restoration and final all-board off receipt. The full raw wire and replay bundle
is retained at
[evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z](../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/).
Board C was restored to rawburst .15 with exact readback; final INFO/off passed
for all three boards at 03:01:46Z. No controlled TX was commanded.

Exact-head push and PR workflows passed on experiment head 7d72ffb9
([push 47468156466](https://github.com/techrote/SDR8266/actions/runs/47468156466),
[PR 47468160796](https://github.com/techrote/SDR8266/actions/runs/47468160796)).
The subsequent evidence/documentation head needs its own exact-head checks before
further physical work. The first source-off session below remains INCONCLUSIVE
and immutable; it is not replaced by the passing second session.

The first `.2.2` source-off session is **INCONCLUSIVE**. It acquired one
integrity-passing finite capture and stopped because the host replay gate
expected the ACK at the wrong JSON level. The saved raw-wire replay later
passed, but the frozen method requires 12 records and explicitly stops at the
first failed gate; no retroactive PASS applies. The full
[result record](../research/iqest-command-accept-timing-001/RESULTS.md) and
[raw capture bundle](../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/)
preserve the error and post-hoc replay. The follow-up adds fail-closed closeout
for stopped sessions and corrects hash-case, restoration-preflight binding and
`host_baud` receipt validation. Fifty-four focused regression tests and the
offline closeout pass. The clean-source `.2.2` firmware receipt is now PASS and
preserves the expected image identity. Exact-head hosted checks passed on experiment head 7d72ffb9; preserve the
original build receipt hash pinned by that first session. The evidence/docs
commit that follows requires its own exact-head check before further board
operation.

Board C was restored to rawburst .15 with exact full-image readback. The
[post-restore identity/off receipt](../evidence/physical/receiver-inference-002/device-state-after-command-accept-restore-20261205T014952Z.json)
passed for all three ESP8266 boards. Board B TX-clock readback remains
unavailable. No controlled TX was commanded and no independent RF output or
absolute sample timing was measured.

## IQ_EST bounded-source association — 2026-12-04

### Latest physical outcome — 2026-12-04 23:32Z

R5 executed once on its qualified exact head and stopped at its first failed
operational gate after **5/72 captures**. Acquisition integrity and independent
saved-wire replay passed for all five. The active row `a10-on` measured
218.787 ms from CAPTURE write to complete `RX_BEGIN_RAWREG`, exceeding the
predeclared 200 ms limit by 18.787 ms. The receiver's local command-accept to
first-IQ CCOUNT was 0.987 ms and the capture/replay/shutdown gates passed, but
the full-header host interval could not be decomposed by this firmware. The
scientific source-association gate is **NOT RUN**: no finalizer, score, retry,
or further scheduled row was run. See the complete
[`R5 result record`](../research/iqest-source-association-001/RESULTS.md#r5-physical-execution-and-restoration--2026-12-04-2332z),
[`partial session`](../evidence/physical/iqest-source-association-001/r5-session-20261204T231356Z/),
and [`active continuation`](../research/iqest-source-association-001/CONTINUATION.md).

Board B was restored to TX .18 and Board C to rawburst .15 with exact full
readbacks. A separate INFO-only postflight
[`device-state-after-c-restore-20261204T233118Z.json`](../evidence/physical/receiver-inference-002/device-state-after-c-restore-20261204T233118Z.json)
passed for A/.13, B/.18, C/.15 and reported all three radios off. Board B TX
clock readback remains unavailable. The restored firmware reports are not an
independent RF-output measurement.

The next ESP8266 physical method is frozen at revision 5 in
[`research/iqest-source-association-001/METHOD.md`](../research/iqest-source-association-001/METHOD.md)
and [`plan.json`](../research/iqest-source-association-001/plan.json), SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`. The
pre-execution revision 4 is retained byte-for-byte as
[`plan-revision-4-before-transfer-deadline.json`](../research/iqest-source-association-001/plan-revision-4-before-transfer-deadline.json)
with SHA-256 `E5396611F5FDDB746D57428FE39053D8EFE382E8A4A9521966C15E4A225A8971`;
revisions 1–3 and their hashes remain in the method. A wire-rate audit found
R4's 1.0 s host-return limit impossible at 115200 baud because the 12,864-byte
payload alone needs 1.117 s at 8N1. R5 uses a bounded 2.0 s transfer deadline.
It leaves the source/acquisition overlap unchanged: ≥600 ms conservative
source remainder, ≤100 ms gate-response-to-write, and ≤200 ms write-to-RX_BEGIN
leave ≥300 ms under the firmware timing model. The R5 receiver is
`rxrawreg160timing` 0.2.1-rawreg at 160 MHz / 115200 baud, with independently
wire-verified command-accept/first-IQ CCOUNT and all 63 output intervals ≤100
ms. These are CPU-local application timing checks, not RF aperture or shared
sample-clock calibration.

The initial pre-execution plan is retained byte-for-byte as
[`plan-initial-v1.json`](../research/iqest-source-association-001/plan-initial-v1.json)
with SHA-256 `B81D60AFCAAB901CCC04DF70F9155D049BBC3E6C370AC1B9847EBF91AF8FA590`;
revision 2 is retained byte-for-byte at
[`plan-revision-2-before-wire-timing-gates.json`](../research/iqest-source-association-001/plan-revision-2-before-wire-timing-gates.json)
with SHA-256 `EBFAB2371D9B36FC664A71645687CA29E0574BD2DD78578D545BC2EBCF95A549`.
The method compares 12 randomized Board B source-on off/on/off blocks with 12 source-off
center-slot sham blocks, each measured by Board C raw-register IQ_EST capture
and independent replay. Its code-power units are uncalibrated signed
estimator-code². The fixed scientific gate is at least 10/12 positive active
contrasts and median active contrast ≥3× max(median bracket drift, median
absolute sham contrast, 1 code²); it computes no p-value.

The scientific association result is **NOT-RUN**, although the later R5
partial-session captures are preserved above. The 22:16:52Z passive
PnP/PySerial inventory is
[`host-port-inventory-20261204T221652Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261204T221652Z.json):
CH340 candidates COM12/21/24 and unmatched COM28. It opened no endpoint and
observed no identity or radio state. The 22:23:25Z candidate-role preflight
[`preflight-execution-20261204T222315Z.json`](../evidence/physical/iqest-source-association-001/preflight-execution-20261204T222315Z.json)
verifies A/COM21 `.13`, B/COM12 TX `.19`, and C/COM24 rawreg `.2.1`, all
ESP8266EX/4 MiB and radio-off; B's TX-clock readback remains unavailable.
Board C's sanitized ROM identity receipt and exact `.2.1` image readback PASS;
Board B's exact TX `.19` readback and postflash off/gate checks PASS. The
candidate build receipt is **PASS** at
[`rx-iqest-raw-register-0.2.1-160mhz.json`](../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json),
SHA-256 `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770`,
for source commit `a78eb85588fbcb0e783fcce5bf88004ecba6a337`. Updating the
source-bound hash after the host-clock correction required a clean rebuild.
PlatformIO reproduced the same 294,128-byte image SHA
`6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624`, ELF SHA,
and linked-memory receipt. This is build and layout evidence. The linked-memory receipt remains **PASS** with a
12 KiB raw-register BSS buffer and 34,424 bytes static headroom. Board B and
Board C recovery helpers add ROM-matched exact-image restoration paths. This
22:23Z candidate-install checkpoint preceded the later 23:14Z R5 session; it
is not the current operational status.

At exact head `3fbcff8acc4bb38b11dffdc9ebcdeaf62fedb457`, both qualification
firmware jobs passed, but the Windows full-host job failed two orchestration
tests after five of 72 captures; the first active row was reached and stopped.
The [push run](https://github.com/techrote/SDR8266/actions/runs/47419458202)
and [PR run](https://github.com/techrote/SDR8266/actions/runs/47419467140)
share that outcome. The [offline laboratory run](https://github.com/techrote/SDR8266/actions/runs/47419467240)
passed on Windows and Ubuntu. The cause was reproduced on Windows Python
3.12.10: `time.monotonic_ns()` used `GetTickCount64()` at 15.625 ms resolution,
so several sub-15-ms source/request/RX_BEGIN endpoints could carry identical
timestamps and fail strict ordering or the 200 ms receipt gate. The runner and
`rxwire` now record every endpoint in this path using `time.perf_counter_ns()`;
the sanitized [local clock-info receipt](../evidence/host/python312-clock-info-20261204T211700Z.json)
records `QueryPerformanceCounter()` at 100 ns resolution for `perf_counter`
and `GetTickCount64()` at 15.625 ms for `monotonic`. Python describes
`perf_counter()` as the highest-resolution short-duration clock, while the
[pinned CPython 3.12.10 source](https://github.com/python/cpython/blob/v3.12.10/Python/pytime.c)
shows its Windows QueryPerformanceCounter implementation. Wait and timeout
deadlines still use `time.monotonic()` seconds. Scientific and
operational thresholds did not change. The RX build-receipt refresh exposed two
host-side constants still pinned to the prior receipt hash; the capture loader
and scorer now bind the refreshed SHA `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770`.
The exact regression passes 1/1, and the focused freeze/orchestration/scorer/
RX-wire set passes 56/56 on Windows Python 3.12.10 in 280.109 s. Earlier 48/48
clock-focused runs predated the receipt rebuild and did not cover that mismatch.
An optional broader local Windows discovery attempt was interrupted before its
summary while a CPU-heavy offline test continued; it had emitted one error
marker without a retained traceback. That attempt is inconclusive, not a full
suite pass or an attributed regression. At exact head
`f1662c33e39fc3fff3494c5a2cc0ee8dd3fb1338`, push qualification
[`47432773116`](https://github.com/techrote/SDR8266/actions/runs/47432773116),
PR qualification
[`47432786344`](https://github.com/techrote/SDR8266/actions/runs/47432786344),
and the receiver-inference offline matrix
[`47432781507`](https://github.com/techrote/SDR8266/actions/runs/47432781507)
all passed. This was exact-head qualification of `f166`, not of the receipt
contract changes currently in the working tree.
The existing `*_monotonic_ns` receipt keys remain for compatibility, but the
updated runner stores `perf_counter_ns()` values in them. Only compare
endpoints from the same run; their absolute epochs are not comparable with
older receipts or another process.
The source-freeze receipt committed at `3fbcff8` was superseded after these
source changes. Its successor at `b19452c` became stale after two runtime pins
were corrected; `f1662c3` then passed exact-head hosted checks and was used for
the recorded candidate installs. The current receipt-contract edits change
frozen source, so a new freeze and exact-head hosted qualification are required
before any further physical operation. See the
[Python 3.12 time documentation](https://docs.python.org/3.12/library/time.html#time.perf_counter)
for the runtime clock contract. The
[result record](../research/iqest-source-association-001/RESULTS.md)
is the source of truth after execution. A positive outcome would establish only
a source-associated code response at the combined receiver/station setup; it
would not calibrate RF amplitude/frequency/sample timing, distinguish
radiated from conducted coupling, establish E4 semantics, or recover a frame.

The R5 source-freeze implementation binds runner and finalizer code, dependent
host tools/modules, method and fixed plan, firmware sources/configuration,
candidate images with source-bound build receipts, selected tests, workflow and
dependencies, plus exact .18/.15 restoration image and legacy receipt bytes.
The old restoration receipts are explicitly not source-bound. Before any session
serial access, the verifier checks source provenance, unchanged tracked bytes
and freeze ancestry, then compares the operator-supplied full SHA with current
local `HEAD`; required hosted CI results must be verified separately. Both
operational CLIs then use a fresh isolated Python bytecode cache for project
imports, preventing ignored stale `.pyc` files from replacing the verified
source. A same-size/same-second stale-cache regression is covered. The freeze
JSON has a fixed LF attribute and a fresh Windows `core.autocrlf=true` checkout
is tested. Working-tree hashes remain specific to the checkout that generated
the freeze. The verifier permits untracked outputs under the physical ESP8266
evidence roots only. The runner stores the freeze and its pre-serial
verification record for the finalizer. TX `.19` now has a clean source-bound
build receipt at
[`tx-fixed-2412-0.1.19.json`](../evidence/build/tx-fixed-2412-0.1.19.json),
with output image SHA-256
`D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`.
The source-freeze receipt was committed at `3fbcff8` and binds that artifact;
it was superseded by `b19452c` after the host-timing correction. The `f1662c3`
freeze passed exact-head CI but is stale after the new receipt-contract edits.
Generate and commit a successor freeze, then require exact-head hosted
qualification on that final source before resuming the experiment.
TX `.18` and rawburst `.15`
restoration images remain pinned by their legacy receipts, which are explicitly
not source-bound.

### Candidate installation and pre-serial receipt guard — 2026-12-04 22:36Z

Board C ROM identity preparation passed at 22:20Z using esptool 4.14.0; it
retained only the normalized ID hash and performed a ROM-mode reset without
flash write. Board C `.2.1` and Board B TX `.19` installations both passed
write verification and exact full-image readback. Postflash INFO and the
22:23:25Z three-board preflight reported A `.13/off`, B `.19/off`, and C
`.2.1/off`. **As of this 22:36Z checkpoint**, no source-on, source-off sham,
receiver capture, seed draw, RF measurement or association score had occurred;
the later 23:14Z partial session and its outcome are recorded above.

The first runner invocation stopped before creating a session directory or
opening serial because the Board C PASS flash receipt lacked the path to its
build receipt. The receipt still binds the exact pinned build filename/hash.
Offline validation also required its preflash INFO receipt beside the flash
receipt; a byte-identical copy is now retained in the R5 evidence directory.
The runner accepts only the unique pinned RX build path for this legacy
receipt while requiring the exact build-receipt hash and candidate identity.
The preflash INFO receipt is retained beside it as a byte-identical copy; the
physical flash receipt and firmware build inputs remain unchanged. Focused
receipt/orchestration tests pass on Windows Python 3.12.10, and both actual
candidate flash receipts pass offline runtime input validation. The successor
source freeze and exact-head hosted qualification are required before another
physical operation.

## IQ_EST register-to-output arithmetic — 2026-12-04

The offline
[`IQ_EST register conversion model`](../research/iqest-register-model-001/RESULTS.md)
records a PASS for source-visible signed I/Q shifts, truncating decimation,
int16 saturation, unsigned E4 averages, sparse stride-four output and host
complex-code normalization. Its pure-Python implementation and 14 focused
tests are under `python/sdr8266/iqest_register_model.py` and
`tests/test_iqest_register_model.py`; the clean-checkout fixed-vector receipt
is generated by `tools/qualify_iqest_register_model.py`. Firmware
qualification also compiles a five-assertion probe with the pinned Xtensa
compiler to check signed-conversion assumptions at compile time; it does not
execute on target. The producer-semantic gate is separately BLOCKED: the
available ROM map has entry addresses but no implementation or prototype, and
saved captures contain no raw input words.
No ADC sample-count, E4 meaning, RF amplitude, calibrated frequency or
sample-rate claim follows. It does not repair the later Board C physical
session's receipt-replay failure recorded in PR #28.

## IQ_EST raw-register replay candidate — 2026-12-04

The follow-on diagnostic is implemented in the build-isolated
[`specimens/rx/src/rawreg_main.cpp`](../specimens/rx/src/rawreg_main.cpp), with 80/160 MHz
profiles in [`specimens/rx/platformio.ini`](../specimens/rx/platformio.ini),
an independent replay path in
[`python/sdr8266/iqest_raw_replay.py`](../python/sdr8266/iqest_raw_replay.py),
the fixed-profile physical capture command
[`tools/capture_iqest_raw_registers.py`](../tools/capture_iqest_raw_registers.py),
and the persisted-wire CLI
[`tools/replay_iqest_raw_register_capture.py`](../tools/replay_iqest_raw_register_capture.py).
The 64-output cap stores 1,024 × 12-byte raw words at D=16; the receiver shuts
down before transfer and the host checks CRC, contiguous sequence, exact byte
counts, IQ/E4 outputs, and the raw E4 aggregate. A first linked build using
the ordinary 4,096-output buffers failed because `.bss` extended to
`0x3FFFD608`, outside the linker DRAM region. The separate diagnostic profiles
reduce inactive output buffers to 64 records; the rebuilt images pass the
16 KiB static-headroom map gate with 34,616 bytes at 80 MHz and 34,552 bytes
at 160 MHz between heap start and DRAM end. Runtime admission requires at
least 12 KiB free heap before RX preparation and again before capture.

Focused host checks pass 15/15 raw-register/build/map/replay tests, 25/25
RX-wire tests, 3/3 candidate flash/preflight tests, and 8/8 executable
restoration/readback tests. The four source-bound historical E4
register-decimation tests also pass with `main.cpp` restored byte for byte.
Fresh local builds of `rx`, `rx160`, `rxrawreg`, and `rxrawreg160` all pass;
both raw-register map gates pass: 34,616 bytes at 80 MHz and 34,552 bytes at
160 MHz of linked static DRAM headroom. The pinned rawburst 0.1.5 restoration
image rebuilds to 284,288 bytes and the exact recorded SHA-256. Full
repository discovery passes: **909 tests, 3 skipped** in 1,036.947 s; the
skips are Windows symlink-permission cases (WinError 1314). Python compilation
and `git diff --check` pass. The clean committed 160 MHz image is 293,888 bytes,
SHA-256 `0348628D4CCD377A9EAE1846A40E997671A89BFAA9D993ADBF12F22C13B29843`,
with a source-bound receipt at
[`evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json`](../evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json).
Exact-head hosted qualification passed on code head `c6182c7c534581724fcfc8031f3bd53171379122`
(push `47360874544`, PR `47360887661`, Windows/Ubuntu offline lab
`47360888270`). The later evidence/documentation closeout commit requires its
own exact-head hosted checks. The experiment plan in
[`research/iqest-raw-register-replay-001/PLAN.md`](../research/iqest-raw-register-replay-001/PLAN.md)
requires three exact fixed-profile, source-off captures and exact restoration
through `tools/restore_iqest_raw_candidate.py`. The firmware checks its 12 KiB
heap admission before RX preparation and again before collection. Fresh
passive inventory is
[`host-port-inventory-20261204T152713Z.json`](../evidence/physical/receiver-inference-002/host-port-inventory-20261204T152713Z.json).
The INFO-only preflight and post-restore identity receipts are
[`rawreg-preflight-20261204T152855Z.json`](../evidence/physical/receiver-inference-002/rawreg-preflight-20261204T152855Z.json)
and [`rawreg-final-identity-20261204T153248Z.json`](../evidence/physical/receiver-inference-002/rawreg-final-identity-20261204T153248Z.json).
They positively identify A/COM21 rawburst 0.1.3, B/COM12 TX-fixed 0.1.18,
and C/COM24 rawburst 0.1.5; all are ESP8266EX / 4 MiB and report radio off.
COM28 remains unmatched and unopened; COM16/27 remain outside scope and
unopened.

Physical application-transform conformance is **PASS** for all three frozen
repeats. Candidate flashing and full image readback are recorded in
[`rawreg-flash-20261204T152913Z.json`](../evidence/physical/receiver-inference-002/rawreg-flash-20261204T152913Z.json).
The three `.capture.json` receipts, `.s26wire` streams, compact IQ/E4 artifacts
and independent replay receipts are retained alongside it under
`evidence/physical/receiver-inference-002/`, with exact files and hashes listed
in [`RESULTS.md`](../research/iqest-raw-register-replay-001/RESULTS.md).
Every capture reports 27 valid frames, 12,288 raw-register bytes, zero CRC
errors/sequence gaps, exact IQ/E4/summary replay and radio-off before transfer.
The 1,024 raw register values are the input to the application transform;
they do not establish the physical meaning of E4 or the ROM producer.

Board C was restored to the exact rawburst 0.1.5 image and status at
[`rawreg-restore-20261204T153142Z.json`](../evidence/physical/receiver-inference-002/rawreg-restore-20261204T153142Z.json);
full 284,288-byte readback SHA-256 matches the pinned image and radio-off
verification passes. No controlled source/TX was used and no ambient traffic
was decoded. Source association, calibrated RF interpretation, and absolute
sample/PLL scale remain untested or blocked.

## PR completion and mergedown — 2026-12-04

The repository's current stacked-PR topology, exact-head qualification gates,
manual merge procedure and conditional PR #22 authorization are recorded in
[PR-COMPLETION-AND-MERGEDOWN.md](PR-COMPLETION-AND-MERGEDOWN.md) and tracked by
[epic #26](https://github.com/techrote/SDR8266/issues/26).

PR #22 was manually merged into PR #21 after all four exact-head workflows
passed at `243ec2fb11ffddeb3aef35c1d952f0fd446a570f`, against base
`5de469a33e98cf71545f5971d90f3ce0a30f6c8f`. The normal merge commit is
[`c8022ae`](https://github.com/techrote/SDR8266/commit/c8022aead3783624d559095f778fd9c2a45dd526);
its first parent is that base and its second parent is the qualified head.
[Push qualification](https://github.com/techrote/SDR8266/actions/runs/47249009034),
[push offline laboratory](https://github.com/techrote/SDR8266/actions/runs/47249008928),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47249015995),
and [PR offline laboratory](https://github.com/techrote/SDR8266/actions/runs/47249015677)
all passed their firmware/host and Ubuntu/Windows jobs. PR #21 remains open and
Draft/HOLD; this child merge does not authorize its mergedown or any other PR.

The 55-commit, 460-path diff received two independent read-only reviews. No
new hardware operation occurred in this closeout. The structured identifier
scan covered JSON/JSONL fields, not every byte of retained raw sample
payloads; see the mergedown procedure for that review limit and the physical
tool port-map caveat. The full local repository test discovery was incomplete;
the exact-head hosted qualification and replay workflows passed.

## Cross-branch synthesis, 2026-12-01

[SDR-RENAISSANCE-SYNTHESIS-001](../research/SDR-RENAISSANCE-SYNTHESIS-001.md) freezes the complete six-branch intake, separates inventory from targeted independent replay, and records derived RF, DSP, queue, memory and clock findings. Its [source snapshot](../evidence/derived/sdr-renaissance-001/source-snapshot.json), [execution record](../evidence/derived/sdr-renaissance-001/execution-validation.json) and [future protocols](../research/sdr-renaissance-next-experiments.json) preserve provenance and uncertainty. Original evidence and historical gates are unchanged. OBSERVED/DERIVED/MODEL/HYPOTHESIS/SPECULATION/REFUTED/INCONCLUSIVE are interpretation labels and do not elevate PHYSICAL, NATIVE-EXECUTED or TARGET-BUILD scope.

## Evening E4 affine-clock sensitivity — 2026-12-02

The offline [RECEIVER-INFERENCE-002 result](../research/receiver-inference-002/RESULTS.md#e4-affine-clock-sensitivity--2026-12-02) compares the frozen PR #21 header-only fixed-clock decoder with one bounded affine within-frame drift model on 18 source-pinned E4 records. The 9 active captures produced 0/9 exact expected tails under both methods; the 9 matched off controls produced 0/9 CRC-valid candidates under the affine search. The [method](../research/receiver-inference-002/E4-AFFINE-METHOD.md) and [hash/count-linked receipt](../research/receiver-inference-002/e4-affine-receipt.json) are retained. The result weakens this timing-rescue model only; E4 remains an uncalibrated scalar statistic and the three firmware/configuration strata remain separate. No physical operation occurred.

## E4/CF32 observation-domain follow-up — 2026-12-03

The retrospective [innovation-specificity receipt](../research/receiver-inference-002/e4-iq-innovation-specificity-receipt.json) replays all 36 E4/CF32 captures with first differences and fixed E4 lags `{0,1,4,16,64}`. Active zero-lag r mean/median is `-0.024/+0.005`; active specificity score mean/median is `-0.033/+0.004`, compared with `-0.245/-0.188` off. Mean paired active-minus-off specificity is `+0.212`, primarily because off scores are more negative. It shows no positive exact-lag fast component in active captures; it does not identify the remaining slow level association as RF envelope or receiver state. The Node [analysis](../research/receiver-inference-002/e4_iq_innovation_specificity.mjs), [independent Python replay](../research/receiver-inference-002/e4_iq_innovation_specificity_oracle.py), and [tests](../tests/test_e4_iq_innovation_specificity.py) are retrospective and compute no p-values. Receipt SHA-256: `7989f56633c799d64c09168c164304825ee3864a577bf5b07f468ed81ce67e93`.

The separate pure-byte [Board C v2 replay oracle](../python/sdr8266/e4_board_c_v2_replay_oracle.py) rechecks an executable-shaped capture bundle and recomputes the frozen fit/decode and assignment summaries without importing the finalizer or trusting its readiness flag. Its eight tests use synthetic evidence; this is not a physical Board C capture or proof of hardware execution. Both additions are offline work; no new seed, flash, capture or RF operation occurred, and no absolute RF/sample-clock claim is made.

The complete offline batch is committed at [`3fd59ff`](https://github.com/techrote/SDR8266/commit/3fd59ffb5bbf53fc82c6079520aad7d16ff7e2fc). All four exact-head workflows passed: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47129327567), [push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129327509), [PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129348207), and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47129347670). Windows checkout initially changed the raw bytes of the source-hashed scripts under `core.autocrlf`; `.gitattributes` now pins both to LF and the focused test rejects CRLF bytes. No physical operation occurred in the correction.

## ESP8266 identity and radio-off refresh — 2026-12-03 12:57 UTC

Sequential read-only INFO/status checks reidentified Board A/left on COM21 as rawburst 0.1.3 at 80 MHz, Board B/middle on COM12 as TX fixed 0.1.18 at 80 MHz, and Board C/right on COM24 as rawburst 0.1.5 at 160 MHz. All three reported ESP8266EX, 4 MiB flash and radio off; Board B passed its firmware shutdown checks, while TX-clock readback remains unavailable. The unmatched CH340 candidate COM28 and the excluded S3 VID/PID endpoints COM16/COM27 were left unopened. Opening INFO ports may auto-reset a board. No firmware write, capture, or TX start occurred. The user-confirmed antenna-centre spacing remains 31 cm, PCB edge gap 29 cm, with antenna traces in the same direction. See the [sanitized refresh receipt](../evidence/physical/receiver-inference-002/device-state-refresh-20261203T125744Z.json) (SHA-256 `66f1ad49b3c46e144cbab750dfb4ac7c9ed9ad1320cbec0f2973290d39ee32b3`). Firmware radio-off fields are readback, not independent RF measurement.

## Claim classes

- EXTERNAL: reported by upstream; cite pinned source and assumptions.
- DERIVED/SIMULATED: calculation or synthetic channel model; record inputs, units, seed and independent checks.
- NATIVE-EXECUTED: host implementation/tests; not target measurements.
- TARGET-BUILD: pinned firmware compiled/linked; not execution.
- PHYSICAL: executed identified board with exact firmware and controlled stimulus/fixture; raw data and limits required.

Per gate: PASS / FAIL / INCONCLUSIVE / BLOCKED / NOT-RUN. Do not promote a narrower evidence class to a broader physical claim.

## Minimum receipt
Mission and specimen ID; UTC time; source commit/tree and dirty-state; toolchain/SDK and dependency pins; build flags/board settings; image size and SHA-256; host OS/tool version; safe board alias and verified chip/flash/bridge (no public unnecessary unique identifiers); authorized fixture and conditions; sample format/rate, scaling, timestamps, requested vs observed duration; sent/received sample or byte counts; lost/corrupt frames and denominators; calibration limitations; raw artifact path/digest; test commands, expected vs observed outcomes and uncertainties. Record every failed attempt that bears on claims, not only best runs.

## Specific tests
For serial: deterministic bytes and checksum, throughput, drops, reconnect and framing corruption. For I/Q: synthetic known tone and sign/order test, sample cadence and gap evidence, PSD/noise/DC/image estimates, distinguish calibrated from relative values. For DSP: independent analytic/oracle fixtures, frequency/phase conventions, error/quality/latency metrics and negative cases. For audio: WAV rate/format, waveform alignment, fidelity, duration, gaps and conservative playback levels. For links: independent frame identity and conditional-vs-whole-stream error semantics. Owner authorization permits bounded custom experiments only at low power in the 2.4 GHz ISM band; use a tested fail-closed controller. A peer ESP8266 may provide functional detection/relative comparison for those tests. Calibrated EIRP, spectral-mask or regulatory-compliance claims require independent calibrated RF measurement and remain NOT-RUN until supplied.

## Initial catalogue

The first campaign implementation is in Draft/HOLD. Qualification is deliberately split by evidence class.

| Specimen | Mission | Source / artifact | Native | Target build | Physical | Notes |
|---|---|---|---|---|---|---|
| Foundation diagnostic 0.1.1 | #2 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.1.json) | PASS | PASS | PASS on A and B before experimental installs | CH340 framing/goodput measured through 460800 on both; Board B also passes 921600 8N2; higher-rate failures retained |
| Foundation diagnostic 0.1.3 DSPBENCH | #2/#4/#8 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.3.json), [physical report](COMPUTE-PHYSICAL-TEST.md), [A/B receipts](../evidence/physical/compute) | PASS for host result validation and target bounds check | PASS, 80 MHz ESP8266 target | PASS on A and B; firmware declares radio off | Same 17-tap, 256-output scalar FIR: 12.378× median cycle ratio for Q15 vs float; 0.354 LSB RMS / 0.963 LSB peak difference. Not a whole-modem benchmark |
| IQ_EST receiver candidate 0.1.1 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.1.json), [earlier A/B replication](RX-PHYSICAL-TEST.md) | PASS for decoder/replay tests | PASS | PASS for finite owned AP captures; source-specific response remains INCONCLUSIVE | Superseded by the longer 0.1.3 response screen below; not a raw ADC stream |
| IQ_EST receiver candidate 0.1.3 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.3.json), [Board A screen](../evidence/physical/rx/board-a-ap-channel-response-20261128T0926Z.response.json), [Board B role reversal](../evidence/physical/rx/board-b-ap-channel-response-20261128T0931Z.response.json), [test report](RX-PHYSICAL-TEST.md) | PASS for framing, parser and replay fixtures | PASS | PASS for all 32 bounded captures and 2,048 total valid 64-record frames; INCONCLUSIVE for source-specific response | Each 4,096-result `k=12` capture: 64/64 frames; zero CRC/gaps; 8,542 cycles/result (9,365.488 results/s). E4 and I/Q relative indices do not show consistent on-channel response; no calibrated sensitivity, bandwidth or absolute amplitude claim |
| IQ_EST receiver candidate 0.1.4 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.4.json), [Board A paired E4 screen](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [test report](RX-PHYSICAL-TEST.md) | PASS for paired-frame parser, E4 sidecar and replay tests | PASS | PASS for 16 bounded physical captures and 2,048 valid paired IQ/E4 frames; INCONCLUSIVE for source-specific response | Each 4,096-result capture: 64 IQ + 64 E4 frames, 1,024 E4 words at stride 4, 9,380.863 IQ results/s and 2,345.216 E4 readings/s; zero CRC/gaps; 8/8 source stops. E4 register values are raw and uncalibrated |
| Owned standard-Wi-Fi AP fixture 0.1.1 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.1.json), [source status receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS on Board B for acknowledged start/stop and startup/post-session radio-off | Hidden open channel 13 SoftAP beacon only; 10-second bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.2 | #3/#7 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.2.json), [physical session and timeout receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS for startup-off, AP start, UART-held 24 s session, explicit stop, and 30 s firmware timeout/readback | Hidden open channel 13 SoftAP beacon only; 30-second firmware bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.4 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.4.json), [one-second session receipt](../evidence/physical/rx-source/board-b-ap-fixture-0.1.4-one-second-session-20261128T0919Z.json), [A/B response screens](RX-PHYSICAL-TEST.md) | PASS | PASS | PASS for startup-off, 1.023 s bounded session, explicit stop/readback, and use in 32 captures | 16-session/60-second aggregate per-boot budget; 30-second session timeout; 0 dBm SDK setting is not calibrated EIRP |
| Offline DSP laboratory | #4 | [Python implementation](../python/sdr8266/dsp.py), [independent impairment runner](../tools/qualify_dsp_impairments.py), [independent receipt](../evidence/dsp/impairment-qualification.json), [quality report](DSP-QUALIFICATION.md), [CF32/WAV fixtures](../research/fixtures/dsp-independent), [ESP8266 FIR comparison](COMPUTE-PHYSICAL-TEST.md) | PASS for 23 independent analytic recovery gates and deterministic host fixtures | N/A | PASS for embedded FIR timing/equivalence; physical RF quality and full embedded demodulation NOT-RUN | DC mean correction is measurement-only for zero-IF AM/NFM; clipping, phase-jump and gap cases remain measurement-only. No RF or board used by the offline qualification |
| Fixed native test-tone TX 0.1.1 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-toneburst-0.1.1.json), [Board A and reversed Board B comparisons](TX-PHYSICAL-TEST.md), [timed capture and E4 analyses](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.json), [balanced 50 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z.analysis.json), [channel-1 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1-active-01.cf32.analysis.json), [channel-11 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11-active-01.cf32.analysis.json), [prior balanced 25 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json), [active-gate stop](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) | PASS for host interlock, sample/channel controls, E4-analysis and stratified-channel-analysis tests | PASS | PASS for bounded relative peer-estimator response on both receiver boards and six shutdown checks in the latest screen; source-correlated complex baseband feature observed on channel 1, while receiver selectivity remains INCONCLUSIVE | Balanced 1/11/11/1/1/11 screen: channel-1 pooled worst-case ratio 16.071×, channel-11 0.665×; pairwise far-channel results varied 0.954×–2.480×. Channel-1 active spectra show peaks at 7.18–7.48 kHz (302 Hz span); matched off baselines and channel-11 active spectra peak at/near DC. The 1 ms E4 analysis found one 65.0–66.0 ms above-baseline segment per channel-1 active capture and no 5 ms-or-longer segment in channel-11 captures; this does not resolve the four gates. IQ_EST/E4 are uncalibrated; no independent absolute RF frequency, power, spectrum, occupied-bandwidth or compliance measurement |
| Fixed native long-code TX 0.1.14 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.14.json), [image](../dist/tx-0.1.14/sdr8266-tx-fixed-2412-0.1.14.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29), [`k=11` repeatability replays](../evidence/physical/link) | PASS for fail-closed controller, parameterized replay/hash validation, timing-tolerance controls and 191 host tests | PASS, pinned ESP8266 build | PASS for bounded schedule and shutdown 8/8; PASS for known-code relative E4 detection 3/3 at `k=11`; complex-I/Q 0/3 | 31-chip ASK at channel 1 / 2412 MHz, 3.1 s active schedule / 3.3 s gate deadline; `k=12` E4 detection 2/5, `k=11` 3/3; ASK/APWR raw controls uncalibrated; RF calibration NOT-RUN |
| Fixed two-level ASK profile set TX 0.1.16 | #5/#6 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.16.json), [image](../dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [role-reversed `k=10` comparison](../evidence/physical/link/board-a-profile-0-to-board-b-reversed-k10-20261129T0345Z.ask-link.json), [profile replays](../evidence/physical/link) | PASS for guarded fixed-profile controller, exact profile/CRC replay and one-sync-error qualified recovery; 200 host tests | PASS, pinned ESP8266 build; image SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34` | PASS for 24 bounded schedules and capture integrity; 22/24 active profile/CRC decodes, 0/24 radio-off baseline CRC passes, IQ magnitude 0/24; normal roles restored and radio-off | Three immutable five-byte profiles; only 40-bit, 33.33 bit/s, 1.2 s frames at channel 1 / 2412 MHz; no arbitrary payload, rate-margin or continuous-link claim; ASK/APWR and estimator scale uncalibrated |
| RX gain-mode comparison on fixed ASK profile 0 | #3/#5/#6 | [AGC physical receipt](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z.ask-link.json), [fixed-gain repeat](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), [hash-checked replays](../evidence/physical/link), [report](TX-PHYSICAL-TEST.md#fixed-gain-versus-agc-profile-0-repeat--2026-11-29-04160422-utc) | PASS for six offline hash-checked capture replays | N/A | PASS for six bounded schedules and all 12 captures' integrity; fixed-gain E4 3/3, AGC E4 0/3, IQ magnitude 0/6; no radio-off CRC passes; final radio-off probes passed | Ordered three-pair same-profile comparison at `k=11`; AGC setting is a small setting-specific observation, not an AGC transfer or sensitivity qualification; ASK/APWR and estimator scale uncalibrated |
| Synthetic BPSK link | #6 | [offline qualification](../evidence/offline/transmission-link.json), [canonical CF32](../evidence/offline/transmission-link.cf32), [replay sidecar](../evidence/offline/transmission-link.cf32.json), [short-frame simulation](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.simulation.json), [short-frame replay](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.replay.json) | PASS for generated/replayed CRC-valid frames and explicit error accounting | N/A | NOT-RUN for physical BPSK | Synthetic CF32 only. BER uses CRC-valid compared payload bits; missing/CRC-failed frames count as frame errors and payload-bit erasures. A separate fixed ASK frame is physically decoded as documented below; this does not qualify physical BPSK |
| Windows workbench | #7 | [workbench](../tools/workbench.py), [CAP20 replay validator](../python/sdr8266/rawburst_replay.py), [receiver-only capture helper](../python/sdr8266/workbench_capture.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json) | PASS for replay/DSP/finite GUI capture, direct CAP20 receipt/hash validation, 10 UI-state tests, 337 hosted tests and hosted geometry/replay-state qualification at 960×700 / 900×580; local geometry also passes at 1180×760 / 900×580 | N/A | PASS for finite receiver capture and replay integration; source active during capture is time-scoped by the external UART-held session receipt; signal-specific detection INCONCLUSIVE; continuous streaming NOT-RUN | Sample rate is marked assumed; unknown gaps/drop counts remain unknown; screenshot-level visual QA NOT-RUN |
| ESP8266 / ESP32-S3 comparison | #8 | [dossier](COMPARATIVE-INVESTIGATION.md), [comparison receipt](../evidence/comparison/esp8266-vs-esp32s3-20261128.json), [ESP8266 A/B FIR report](COMPUTE-PHYSICAL-TEST.md), [S3 FIR receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md) | PASS for clean external I/Q conversion/replay and matched 17-tap FIR oracle checks | PASS for imported CF32 analysis; radio-off S3 FIR target run passed | PARTIAL: same-kernel cross-family compute is measured for one batch; calibrated same-stimulus RF and directly comparable memory remain NOT-RUN | ESP8266 estimator windows and S3 decimated IQ have different meanings; the FIR result is workload-specific, not general DSP throughput |
| Direct low-IF receiver candidate RX 0.1.15 | #3/#5/#6 | [firmware](../specimens/rx), [build](../evidence/build/rx-iqest-0.1.15.json), image not present in tracked tree (see linked build receipt), [physical report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29), [arithmetic oracle](../tests/test_rx_lowif_math.py) | PASS for bounded CIC arithmetic/reference checks | PASS; pinned ESP8266 target image | INCONCLUSIVE for physical low-IF ASK reception: RX 0.1.15 decoded 0/2 fixed-gain and 0/2 AGC active frames at 100 kHz / D=256; captures and bounded source shutdown passed | RX 0.1.13's first 1/1 result was invalidated by a later-discovered CIC overflow; RX 0.1.15 cadence was about 983 output records/s. Separate legacy IQ_EST/E4 control decoded 2/2. Absolute RF sensitivity/bandwidth NOT-RUN |
| Synthetic RX low-IF reference model | #3/#4/#6 | [model](../research/lowif_model.py), [fixture tool](../tools/simulate_lowif.py), [CF32 fixture](../evidence/offline/lowif-model-profile0-100k-d256.cf32), [simulation receipt](../evidence/offline/lowif-model-profile0-100k-d256.simulation.json) | PASS: modeled fixed-frame CRC decode and 40 kHz residual-IF negative control | N/A | NOT-RUN; no hardware accessed or RF emitted | DERIVED/SIMULATED only; 1,464 CF32 outputs at 976.5625/s. Model verifies DSP path interoperation, not the analog radio or physical low-IF reception |
| Synthetic-versus-physical low-IF spectral comparison | #3/#4 | [analysis tool](../tools/compare_lowif_model_spectra.py), [hash-linked receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json) | PASS: model, analysis, capture, CF32 and sidecar hashes verified; spectral summaries computed | N/A | Re-analysis only; no hardware access or RF emission | DESCRIPTIVE_ONLY: synthetic magnitude energy is 92.3% below 1× symbol rate; RX 0.1.15 active median 10.9% and paired radio-off median 13.6%. Four physical pairs only; no cause or physical gate inferred |
| SP8ESA IQLIF arithmetic model and RX 0.1.16 D=15 physical screen | #3/#5/#6 | [independent arithmetic model](../research/sp8esa_iqlif_reference.py), [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json), [RX image](../dist/rx-0.1.16/sdr8266-rx-iqest-0.1.16.bin), [1,024-sample screen](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json), [512-sample repeat](../evidence/physical/link/board-b-to-board-a-lowif-d15-short-window-20261129T161249Z.comparison.json), [physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) | PASS for independent host arithmetic oracle and deterministic synthetic tests | PASS; pinned ESP8266 image built and write-verified on Board A | PASS for finite I/Q/E4 framing and repeated relative contrast; no low-IF frame decode | D=15 cadence 13.8–14.4k records/s; conservative active/source-off RMS contrast 7.70× across six pairs; all 144 IQ and 144 E4 frames valid. Source stop arrived after the fixed burst, so active-gate ESTOP NOT-RUN. ASK/APWR uncalibrated; RF power, frequency, spectrum, sensitivity, EIRP and compliance NOT-RUN |
| RX 0.1.16/0.1.17 matched D=15 clock comparison | #2/#3/#5/#8 | [RX 0.1.17 image](../dist/rx-0.1.17/sdr8266-rx-iqest-0.1.17.bin), [build receipt](../evidence/build/rx-iqest-0.1.17.json), [aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-rx160-20261129T1636Z.comparison.json), [RX report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) | PASS for matched target configuration and capture integrity checks | PASS; separate 160 MHz ESP8266 target built, image validated, then Board A restored to 80 MHz | PASS for finite transport/cadence contrast; NOT-DEMONSTRATED low-IF frame decode | 1,024-output active median cadence 13.93k/s at 80 MHz and 25.32k/s at 160 MHz (1.82×). Each screen had 3 interleaved pairs, zero CRC/gaps/drops. Contrast increased from 21.00 to 35.47 dB in sequential tests; not causally attributed. Both radios off after restore |
| Raw-burst receiver target and SRAM layout gate | #2/#3/#8 | [firmware image](../dist/rawburst-0.1.0/sdr8266-rx-rawburst-0.1.0.bin), [build receipt](../evidence/build/rx-rawburst-0.1.0.json), [ELF layout receipt](../evidence/build/rawburst-memory-map.json), [independent repeated layout receipt](../evidence/build/rawburst-memory-map-repeat-20261129T1745Z.json), [fourth physical capture](../evidence/physical/rx/rawburst-board-a-active-04.cap20.capture.json), [±12 analysis](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json), [multilevel analysis](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for pinned ESP8266 target build, repeated static linked SRAM placement, CAP20 host decode and exact payload/integrity checks | PASS for 20 bounded 2,048-sample captures on Board A against Board B's controlled channel-1 toneburst; all CRC/count/guard/post-capture radio-off checks passed | PASS for finite snapshot integrity and the repeated ±12 sample-domain contrast; FAIL for the preregistered nine-level monotonicity/R² gate (R²=0.8063). Absolute sample rate/frequency/power, continuous DMA safety, sensitivity and bandwidth NOT-RUN | Fourth center payload took 576.21 ms request-to-payload (71.09 kbit/s effective payload including target capture/framing/host scheduling); trigger-to-DONE was 4,138 CPU cycles. ±12 delta 0.00061147 cycles/sample; post-hoc center-to-positive fit R²=0.9723, negative-and-center fit R²=0.3730. 40 MS/s is a replay assumption. Both boards restored to RX/TX firmware with radio off |
| ESP8266 rawburst 0.1.2/0.1.3 timing characterization | #3 | [0.1.3 firmware](../dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin), [build receipt](../evidence/build/rx-rawburst-0.1.3.json), [full-range 0.1.2 analysis](../evidence/physical/rx/rawburst-cadence-20261130T0013Z/scan-analysis.json), [focused 0.1.3 plan/run/analysis](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json), [receipt-scope correction](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/metadata-correction.json), [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for host framing, hash and cadence analysis; prior full-range gate remains FAIL | PASS for linked SRAM layout, image validation and hash-verified Board A 0.1.3 image | PASS for 24/24 full-range CAP20 integrity checks (0.1.2), with cadence FAIL; PASS for 25/25 focused high-count captures and its finite cadence gate (0.1.3) | High-count regression: 2.00390625 CCOUNT cycles/word, R²=0.9999631; CPU CCOUNT calibration 80.001407 MHz. Both are separate from RF sample-rate calibration; physical RF acquisition clock remains unmeasured. Conditional source gate budget only; exact capture-time gate and USB queue delay unavailable |
| ESPBoOm8266 RAW32/CAP20 host decoder and fixture | #3/#7 | [independent decoder](../python/sdr8266/rawburst.py), [conversion CLI](../tools/decode_rawburst.py), [fixture generator](../tools/generate_rawburst_fixture.py), [synthetic artifacts](../evidence/offline/rawburst-tone-256/fixture.json), [investigation note](ESPBOOM8266-RAWIQ.md) | PASS for signed-10-bit boundaries, encoding parity, byte counts and padding validation | N/A; source-clean host tools only | NOT-RUN for physical capture; no board accessed | The 256-sample synthetic 128 kHz tone is serialized in both formats; both decode to identical 2,048-byte CF32 (SHA-256 `5BA63A40A4F01AFDD536D9467BAB7F20D38B8D657175893B4DB9969D8E3328F3`). Rate is user supplied and continuity outside the payload is unknown |
| Auxiliary COM12-to-dual-S3 finite snapshot experiment | #6/#8 | [capture and analyzer](../tools/capture_aux_s3_pair.py), [counter-order receipt](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json), [session 1](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [session 2](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for exact snapshot framing/CRC, signed I/Q summary and fail-closed TX preflight tests | PASS for pinned WiDAC finite-snapshot image on COM16 and COM27; exact flash region hashes recorded | PASS for eight finite snapshots, COM12 frame-complete shutdown, and S3 idle postflight; INCONCLUSIVE for source attribution | Active/baseline native-code RMS ratios: COM16 3.618× and 87.939×; COM27 1.845× and 75.568×. Baselines changed 8.76×/10.68× between sessions. Native codes are uncalibrated; no continuous stream, RF level, spectrum, sensitivity, bandwidth or compliance claim |

| ESP32-S3 SDR prior-art survey | #8 | [source-linked survey](../research/esp32s3-sdr-prior-art-20261130.md), [additional-specimen record](../research/additional-specimens-20261129.md) | PASS for fixed-revision, license, toolchain and architecture review | N/A; source-only survey | NOT-RUN by the survey; separate local target tests are listed below | ESPARGOS ESP-SDR is a useful onboard raw-IQ/decimated USB reference; CSI, finite raw IQ, sparse-spectrum processing, USB IQ streaming and external-FPGA export are distinct paths. Upstream performance reports are not transferred to these boards |
| ESP-SDR S3 safe receive adaptation 0.1.0 | #8 | [specimen and build](../specimens/s3-rabbit-hole/README.md), [build receipt](../specimens/s3-rabbit-hole/artifacts/build-receipt.json), [image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-safe-rx-0.1.0.bin), [physical journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [physical evidence](../evidence/physical/auxiliary/s3-rabbit-hole-20261130) | PASS for host framing/CRC/gap validation and tool compile | PASS; pinned ESP-IDF 5.5.5 safe-off compatibility build | PASS for finite CAP20 and sparse SPEC; gap-free IQS at 8-bit/125 ksample/s for 1.5 s on both S3s; FAIL continuity at 250 ksample/s; both restored to WiDAC radio-off startup | No calibrated stimulus; absolute RF level/frequency/sensitivity NOT-RUN. 52 SPEC frames are sparse-window outputs, not host IQ delivery. IQS worker-core status is code-inferred |
| COM16/COM27 IQS host-timing replication | #7/#8 | [timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [COM27 receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/com27-timing-receipt.json), [journal](../research/cross-family-iqs-source-on-20261130.md) | PASS for independent raw-frame reparse and reproducible timing audit | Existing pinned receive-only image built and app-only executed; both S3s restored to WiDAC idle | PASS for continuous sample-index/CRC integrity on both; formal V3 source attribution INCONCLUSIVE because host frame receipt times are bursty | 818/1,098 COM16 and 815/1,098 COM27 adjacent receipt intervals are shorter than nominal frame span. Host completion is not a per-frame sample clock; neither buffering stage nor source response is identified |
| COM12 initial read-only ESP8266 identity snapshot | #2/#3 | [receipt](../evidence/physical/auxiliary/esp8266-com12-20261130/identity-receipt.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md), [archived cadence analysis](../research/esp8266-rx-cadence-analysis-20261130.md) | PASS for read-only identity parsing and offline archived CCOUNT analysis | At the initial snapshot the reported 0.1.4 identity matched the pinned artifact; installed bytes were not read/hash-verified then | PASS for the initial read-only status: ESP8266EX, 4 MiB, reported 160 MHz and radio off | This is historical pre-install evidence, superseded by the later matched 0.1.5 transport trial. Archived Board A IQ_EST cadence is a finite estimator result, not a calibrated ADC rate |
| COM12 matched rawburst 0.1.5 source-off baud comparison | #2/#3/#8 | [hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [AB/BA/AB order](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json), [captures and status receipts](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130), [specimen instructions](../specimens/rawburst/README.md) | PASS for 9 analyzer tests including run-order and capture-receipt hash gates | PASS; rawburst 0.1.5 at 160 MHz built and flashed in both 115200 and 460800 profiles; final high-rate image write verification passed | PASS for all six source-off captures: 2,048 words, CRC/count/guard checks and radio-off teardown | Median request-to-payload times were 569.4525 ms / 232.9957 ms; effective payload rates 71.9287 / 175.7972 kbit/s; 2.4440× end-to-end ratio. Same firmware, CPU, channel, count and source-off condition. Not pure UART goodput; 40 MHz is user-supplied, CAP20 samples were not interpreted, and ambient RF was not characterized |
| ESP8266-to-S3 source association V3 / V4 | #5/#8 | [V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [research note](../research/cross-family-iqs-source-on-20261130.md), [V4 frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json), [V4 mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json) | PASS for exact V3 schedule/recovery receipt validation, V4 source-off admission and schema-v3 mock rehearsal | Receive-only target build; COM16 restored to WiDAC app and COM24 remained fixed source firmware | V3 physical source attribution INCONCLUSIVE; V4 source-on NOT-RUN and gated | V3 post-hoc origin sensitivities are non-confirmatory and V3 permits no retry. No calibrated RF amplitude, waveform, spectrum, sensitivity or compliance result |
| ESP8266 versus ESP32-S3 scalar FIR comparison | #4/#8 | [S3 firmware](../specimens/s3-dspbench), [build receipt](../evidence/build/s3-dspbench-0.1.0.json), [physical results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore verification](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for deterministic host oracle, CRCs and float-to-Q15 numeric error | PASS, pinned ESP-IDF 5.5.5 S3 image; existing WiDAC partition table matched | PASS for identical radio-off workload on COM16/COM27; both restored to original WiDAC app bytes and safe idle startup | For 8×256 outputs × 17 taps, S3 float/Q15 medians were 441,409/353,974 cycles on COM16 and 441,461/355,248 on COM27; Q15 error 0.354208 RMS / 0.962891 peak LSB. This specific batch is not a general modem benchmark; whole-runtime ESP8266/S3 heap figures are not directly comparable |

## Initial matched-duration receive-estimator screen — 2026-11-28 12:33 UTC

This physical screen used Board A and Board B, both identified as ESP8266EX with 4 MiB flash. Board A ran RX IQ_EST 0.1.4 and Board B ran the fixed TX toneburst 0.1.1 specimen; no S3 board or receiver was involved. A balanced `k=8,12,10,10,12,8` sequence used sample counts of 3,792 / 375 / 1,338 results to keep each capture near 40 ms. All 12 IQ/E4 captures had valid framing with zero CRC errors, sequence gaps or estimated drops; all 6 active-source shutdown checks passed. The observed rates were 94,786.730, 9,380.863 and 33,458.804 IQ_EST results/s at k=8,12,10 respectively. The two active/off IQ_EST RMS ratios at those settings were 17.245×/17.950×, 15.680×/10.077× and 26.246×/31.552×. The small number of pairs does not identify an optimal setting or calibrated receiver response.

The [hash-checked derived summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-screen-20261128T123043Z.json) links all six pair receipts and twelve raw I/Q, E4 and wire captures. The input comparisons remain [pair 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-01-k8-n3792.comparison.json), [pair 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-02-k12-n375.comparison.json), [pair 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-03-k10-n1338.comparison.json), [pair 4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-04-k10-n1338.comparison.json), [pair 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-05-k12-n375.comparison.json) and [pair 6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-06-k8-n3792.comparison.json). Post-run identity probes report Board A RX and Board B TX with radio off: [A](../evidence/physical/rx/board-a-after-matched-k-screen-20261128T123043Z.json), [B](../evidence/physical/tx/board-b-after-matched-k-screen-20261128T123043Z.json). The source remains fixed in the owner-authorized 2.4 GHz ISM test scope; absolute RF power, sensitivity and physical gate timing remain unqualified.

## Reverse-balanced window-k continuation — 2026-11-28 12:49 UTC

A second screen used complementary order 12/10/8/8/10/12. Together the two balanced screens provide four active/off pairs at each k. The combined median relative IQ_EST RMS contrasts are 20.788× at k=8 (range 17.245–23.806×), 30.324× at k=10 (26.246–31.552×), and 7.583× at k=12 (4.176–15.680×). All 24 IQ/E4 captures passed framing and all 12 source shutdown checks passed. Summed cycle-counter spans were 39.929–40.183 ms; N/median-rate duration estimates were 39.975–40.006 ms. The k=10 median is the highest in this dataset, but AGC/gain and unrelated channel changes remain uncontrolled, so no optimum-k or calibrated receiver claim is made.

The [combined hash-checked summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json) links both six-comparison groups and their 24 capture sets. Board A / COM21 RX 0.1.4 and Board B / COM24 TX 0.1.1 both passed their [final radio-off probes](../evidence/physical/tx/board-b-after-reverse-window-k-screen-20261128T124928Z.json); Board A's [RX identity receipt](../evidence/physical/rx/board-a-after-reverse-window-k-screen-20261128T124928Z.json) is also retained. No calibrated sensitivity, output power, spectrum, bandwidth or physical gate-timing result follows from these relative estimator values.

The RX replication used only the campaign's owned AP source; no 802.11 payload or third-party communication was decoded. Both receiver boards ran RX 0.1.1 with the same AP fixture 0.1.1 at 2,472 MHz, k=12 and 1,024 results. Each produced 16/16 valid IQ_EST frames, zero CRC errors or sequence gaps, and 8,475 cycles/result (9,439.528 results/s). The boards exchanged source/receiver roles, so estimator level is not a matched gain or sensitivity comparison. The later custom-tone comparison used TX firmware 0.1.0 and the Board A receiver after receive preparation. It produced three baselines and three active captures with 64/64 valid IQ_EST frames per capture, zero CRC errors or sequence gaps, and a minimum active-to-highest-baseline RMS ratio of 19.61 (25.85 dB). The contrast was not interleaved and receiver gain/AGC or unrelated channel changes were not excluded. Firmware 0.1.1 then passed one back-to-back START/ESTOP run where the target reported `previous_active=1`, `previous_gate_active=1`, gate-clear readback and other shutdown checks. TX-clock state has no readback. These results do not measure absolute RF power, spectral occupancy, EIRP, receiver sensitivity or compliance. The false-fail first 0.1.1 status check, two earlier RX startup attempts and terminal-marker parser defect are retained as negative/inconclusive receipts.

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.

## Earlier physical continuation — 2026-11-28 10:52 UTC

The 09:26 Board A and 09:31 Board B RX 0.1.3 screens each passed all eight 4,096-result `k=12` source-off/on pairs; together they delivered 2,048/2,048 valid 64-record frames (131,072 IQ_EST results) with zero CRC/gap errors and 16/16 owned-source stops verified. Observed cadence was 8,542 cycles/result (9,365.488 results/s). Their source-specific response disposition is INCONCLUSIVE, not a receiver-selectivity pass. See [RX report](RX-PHYSICAL-TEST.md) and [machine receipts](../evidence/physical/rx).

The corrected 09:40 Board A RX 0.1.3 / Board B TX 0.1.1 repeat passed all six capture-integrity checks and 3/3 source stops. Minimum active / maximum radio-off estimator RMS was 19.702× (25.890 dB relative). The fixed carrier profile was 2412 MHz in the owner-authorized 2.4 GHz ISM scope. There is no calibrated RF power, spectrum, EIRP, occupied-bandwidth or compliance result; the separate firmware-reported active-gate ESTOP remains the only active-gate stop evidence. The dotted-prefix output-collision attempt remains INCONCLUSIVE and is linked from the [TX physical report](TX-PHYSICAL-TEST.md).

The post-hoc [1 ms envelope analysis](../evidence/physical/tx/board-a-rx-v013-board-b-fixed-tone-ch1-20261128T0940Z-envelope.json) finds one 67 ms above-threshold IQ_EST segment in each active capture and none in the baseline captures. The receiver does not resolve the programmed 10 ms off gaps, so physical burst timing is INCONCLUSIVE despite software gate-bit readback.

At 10:05 UTC Board B then completed an additional fixed-profile, immediately stopped TX check. The target reported active TX with the tone gate asserted when ESTOP was handled, then passed gate-off, PBUS, manual-mode and Wi-Fi-off readbacks. A separate status probe at 10:05:56 again confirmed radio off. The campaign has 2/2 firmware-observed active-gate ESTOP passes; this remains shutdown-state evidence rather than an RF waveform or power measurement. See the [active-gate receipt](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) and [radio-off status receipt](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json).

At that point the latest read-only status probes passed: [Board A RX 0.1.3 radio-off](../evidence/physical/rx/board-a-final-radio-off-20261128T0949Z.json), [Board B TX 0.1.1 radio-off after the 10:05 ESTOP retest](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json). The rebuilt RX and AP fixture binaries matched their pinned receipt hashes; the last full local suite passed 66 tests and compileall passed. Hosted Windows host and ESP8266 firmware qualification passed for commit `f2d7b33`.

RX 0.1.4 then added a 4 KiB static E4-series buffer, carrying one raw `0x600005E4` value per four IQ_EST results in sequence/timestamp-paired frames. Board A / COM21 physically completed 16 captures (8 source-off/on pairs, receiver channels 13 and 1) from the owned Board B / COM24 SoftAP beacon. All 2,048 IQ/E4 frames validated with zero CRC errors, gaps or estimated drops; all 8 source sessions stopped with radio-off readback. Cadence was 8,528 cycles/result (9,380.863 IQ results/s) and a derived 2,345.216 E4 readings/s. Median on/off IQ RMS ratios were 1.155 on channel 13 and 1.021 on channel 1; E4 mean ratios were 0.704 and 0.940 respectively. Reproducible 90–110 ms autocorrelation analysis found active peaks higher than baseline in only 2/4 pairs per channel, with median peak correlations lower on active captures; no stable beacon-associated feature was isolated. Source-specific response is **INCONCLUSIVE**. The register values are not calibrated RSSI, energy, power or amplitude, and this is not evidence of receiver bandwidth or sensitivity. See [RX report](RX-PHYSICAL-TEST.md), [aggregate response receipt](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [analysis tool](../tools/analyze_rx_e4_periodicity.py), and [build receipt](../evidence/build/rx-iqest-0.1.4.json).

An additional fixed 2,412 MHz comparison used RX 0.1.4 on Board A and TX 0.1.1 on Board B, so the new E4 stream could be compared during the bounded four-burst pattern. All six captures and 3/3 source-stop checks passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios were 179.223×, 138.105× and 77.972× across the three pairs. A reproducible 1 ms analysis found one 65.0–66.9 ms segment per active trace at the pooled baseline p99 threshold, and no active windows above a 3×-p99 conservative threshold. The sparse E4 stream did not resolve the four 10 ms gates and gaps; physical burst timing remains **INCONCLUSIVE**. These E4 values are not calibrated RF power or amplitude. See [TX report](TX-PHYSICAL-TEST.md), [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.json), [E4 analysis receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.e4-envelope.json), and [analysis tool](../tools/analyze_tx_e4_envelope.py).

At that point, read-only probes reported Board A RX 0.1.4 and Board B TX toneburst 0.1.1 radio-off after the TX repeat: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json). Board B remained on the checksum-verified TX image. Original full-flash backups remain private. The RX build image is 281,088 bytes with SHA-256 `FE4D4119218644D3E0084E9030B21C8A175F91B90C2D0F436F7CB02350FEBDC2`. The local suite passed 77 tests; compileall, RX target build, firmware image validation and diff checks passed. Hosted Windows and ESP8266 firmware qualification passed on commit [`b41c0e0`](https://github.com/techrote/SDR8266/actions/runs/46137513431).

## Latest physical continuation — 2026-11-28 11:11 UTC

The RX 0.1.4 / TX 0.1.1 fixed-profile comparison was repeated with receiver roles reversed, using only Board A and Board B ESP8266EX devices. Board A / COM21 ran the fixed toneburst source; Board B / COM24 received. Two independent interleaved sets each contained three radio-off/active pairs at channel 1 / 2412 MHz. Across 12 captures, IQ and sparse E4 framing passed with zero CRC errors, sequence gaps or estimated drops; all six explicit source stops/readbacks passed. The minimum active/max-baseline IQ_EST RMS ratios were 9.597× and 10.750×. Combined with the previous Board A receiver result (15.370×), this is **PASS for relative peer-estimator response on both receiver specimens**, while calibration, signal classification, gain/AGC attribution, sensitivity and selectivity remain **INCONCLUSIVE**.

E4 timing was inconsistent: one of three active records in the first set resolved four unequal segments (6.69, 11.48, 16.26 and 9.56 ms); the other two showed one long segment. All three active records in the repeat showed one 66.0–66.9 ms segment. Physical resolution of the commanded four 10 ms gates and gaps remains **INCONCLUSIVE**. The E4 register is undocumented and uncalibrated. No RF power, spectrum, occupied bandwidth, EIRP or compliance result exists. See the [Board B receiver comparison](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.json), [repeat](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.json), and their linked raw capture/metadata/wire files and E4 analyses.

After the role-reversal test, checksum-verified image readbacks and final probes show Board A restored to RX 0.1.4 radio-off and Board B to TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). Private original flash backups remain outside the repository. Native host tests pass 79; hosted Windows tests and all four ESP8266 target builds, image receipt validation and artifact upload passed for commit `27ce9db` on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854).

## Latest capture-timing continuation — 2026-11-28 11:26 UTC

The TX comparison controller now accepts `--samples` in 64–4,096 result bounds, with the prior 4,096 default preserved. A 768-result pilot measured only 22.954 ms, so the timing-focused repeat used 2,560 results. Board A RX 0.1.4 and Board B TX 0.1.1 produced three interleaved baseline/active pairs at 2412 MHz. The derived IQ_EST cadence was 33,458.804 results/s; each capture lasted 76.512 ms. All six captures passed IQ/E4 framing with zero CRC errors, gaps or estimated drops; source stop/readback passed 3/3. Minimum active/max-baseline estimator RMS was 22.100× (26.888 dB relative).

The 1 ms checksum-validated E4 analysis found one 65.992, 66.948 and 65.992 ms segment per active capture above pooled baseline p99, with no windows above a 3× threshold. This spans the programmed pattern duration but does not resolve its four individual gates and three gaps. Physical waveform timing stays **INCONCLUSIVE**. Afterward both firmware status probes passed radio-off: [Board A](../evidence/physical/rx/board-a-after-toneburst-window-20261128T112543Z.json), [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T112543Z.json). Full receipts and reproduction steps are in the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval) and [RX report](RX-PHYSICAL-TEST.md). Local host tests pass 80; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted run [46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).

## Latest receiver-tuning continuation — 2026-11-28 11:42 UTC

The fixed 2412 MHz source was compared with Board A / RX 0.1.4 tuned first to channel 1 and then channel 6, 25 MHz higher. Each sequential screen used three interleaved baseline/active pairs, 4,096 results per capture, and passed all 12 capture-integrity and six source-stop checks. Minimum active/max-baseline IQ_EST RMS ratios were 20.288× on channel 1 and 3.785× on channel 6. This is a preliminary relative tuning-response observation; both screens retain active contrast, their order was not alternated, and gain/AGC plus the undocumented estimator response are not calibrated. Receiver selectivity and bandwidth remain **INCONCLUSIVE**. Afterward, Board A RX 0.1.4 and Board B TX 0.1.1 both passed radio-off status probes: [Board A](../evidence/physical/rx/board-a-after-selectivity-screen-20261128T1142Z.json), [Board B](../evidence/physical/tx/board-b-after-selectivity-screen-20261128T1142Z.json). The [TX physical report](TX-PHYSICAL-TEST.md#receiver-tuning-screen-against-the-fixed-2412-mhz-source) links both comparisons and all raw files.

The E4 analysis tool's method label now describes the requested window rounded to whole E4 readings. Offline reruns at one and two readings per window still find one approximately 66 ms active segment and do not resolve the gate pattern; see the [0.12 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p12ms.json) and [0.25 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p25ms.json). These are derived analyses of existing data, not new RF measurements.

Commit [`df9189d`](https://github.com/techrote/SDR8266/commit/df9189d) adds the tested receiver-channel option and preserves the channel-screen capture/analysis artifacts. The local suite passes 82 tests, compileall and diff checks pass, and hosted Windows host/offline qualification plus all four ESP8266 firmware builds, image validation and artifact upload passed on [run 46141397286](https://github.com/techrote/SDR8266/actions/runs/46141397286). PR #9 remains open Draft/HOLD.

## Latest balanced receiver-channel continuation — 2026-11-28 11:53 UTC

Board A / RX 0.1.4 and Board B / fixed TX 0.1.1 ran six one-pair comparisons in receiver-channel order 1, 6, 6, 1, 1, 6. Each source was fixed at 2412 MHz; each receiver capture used 4,096 results at `k=10`. All 12 captures passed framing, and all six source stops passed shutdown readbacks. Per-pair active/baseline IQ_EST ratios were 19.331×, 2.810×, 2.733×, 20.169×, 12.329×, and 2.233× in acquisition order.

The hash-linked [stratified analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json) keeps channel baselines separate. Across each channel's three comparisons, minimum-active/maximum-baseline was 12.303× for receiver channel 1 and 1.993× for channel 6, a 6.173× (15.810 dB relative) difference between those conservative contrasts. The off-channel combined ratio is just below the controller's 2× screen threshold despite each individual channel-6 pair exceeding 2×. This is **PRELIMINARY_ON_CHANNEL_EXCESS** for the relative estimator response, but the pooled off-channel screen and receiver selectivity remain **INCONCLUSIVE**. No RF tone classification, calibrated power or spectrum measurement is available.

Both boards passed final radio-off probes: [Board A](../evidence/physical/rx/board-a-after-alternating-channel-screen-20261128T1153Z.json), [Board B](../evidence/physical/tx/board-b-after-alternating-channel-screen-20261128T1153Z.json). The [TX report](TX-PHYSICAL-TEST.md#balanced-receiver-channel-continuation) links reproduction commands and the raw comparison series. The stratified analyzer validates capture result/state/profile fields and computes a within-channel min-active/max-baseline ratio; it does not claim receiver selectivity from those relative values.

The analysis code and 87-test host suite on commit [`579ae93`](https://github.com/techrote/SDR8266/commit/579ae93) passed locally with `compileall` and `git diff --check`. Hosted Windows host/offline qualification and all four ESP8266 builds, image receipt validation, and artifact upload passed on [push run 46142398036](https://github.com/techrote/SDR8266/actions/runs/46142398036) and [PR run 46142404882](https://github.com/techrote/SDR8266/actions/runs/46142404882). The implementation PR remains open Draft/HOLD.


## Balanced physical receiver-channel screen — 2026-11-28 13:30 UTC

The source was the fixed Board B / COM24 toneburst specimen on 2412 MHz; Board A / COM21 RX IQ_EST 0.1.4 was tuned through channels 1–13 twice in forward and exact reverse order. The [analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json) verifies 26 comparison receipts, all 52 capture receipts and raw artifact hashes, fixed source-profile and final radio-off status. All capture/framing checks passed and all 26 source-stop checks were verified.

| Receiver channel | Conservative active/off IQ_EST RMS ratio | Screen disposition |
|---:|---:|---|
| 1 | 27.549× | PASS for relative estimator contrast |
| 2 | 0.890× | INCONCLUSIVE |
| 3 | 0.949× | INCONCLUSIVE |
| 4 | 0.949× | INCONCLUSIVE |
| 5 | 4.081× | PASS for relative estimator contrast |
| 6 | 1.332× | INCONCLUSIVE |
| 7 | 1.032× | INCONCLUSIVE |
| 8 | 1.155× | INCONCLUSIVE |
| 9 | 1.365× | INCONCLUSIVE |
| 10 | 1.444× | INCONCLUSIVE |
| 11 | 1.845× | INCONCLUSIVE |
| 12 | 1.036× | INCONCLUSIVE |
| 13 | 1.976× | INCONCLUSIVE |

This supports only PRELIMINARY_ON_CHANNEL_EXCESS in this uncalibrated IQ_EST response. The channel-1 conservative response is 6.751× the largest off-channel conservative response (channel 5). Receiver selectivity and bandwidth remain INCONCLUSIVE because channel 5 and channel 11 varied substantially between passes, receiver gain/AGC and ambient activity were not controlled, and there is no calibrated RF reference. ASK 63 and APWR code 0 are undocumented inputs, not measured power. See the [physical method and limitations](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen), the [reproduction runner](../tools/run_tx_13_channel_sweep.ps1), and the [post-test Board A](../evidence/physical/rx/board-a-after-13-channel-screen-20261128T1336Z.json) and [Board B](../evidence/physical/tx/board-b-after-13-channel-screen-20261128T1336Z.json) radio-off probes.

The CRC-valid full-frame BPSK CFO estimator refinement is documented in the [offline link report](INITIAL-IMPLEMENTATION.md#bounded-13-channel-esp8266-screen-and-latest-handover). Synthetic estimates are 0.401100349 Hz for a 0.4 Hz injection and 359.999223 Hz for a 360 Hz injection, with valid CRC and zero compared-bit errors. No physical framed link is qualified.

## Focused physical channel repeat — 2026-11-28 13:55 UTC

A repeat on receiver channels 1, 5 and 11 used four radio-off/active pairs per channel, ordered 1,5,11,11,5,1. Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran the fixed 2412 MHz TX toneburst. All 24 IQ/E4 captures passed framing, all 12 source stops passed, and both final radio-off probes passed.

| Receiver channel | Conservative relative IQ_EST ratio | Pair count | Screen |
|---:|---:|---:|---|
| 1 | 14.813× | 4 | PASS for relative estimator contrast |
| 5 | 2.925× | 4 | PASS for relative estimator contrast |
| 11 | 1.295× | 4 | INCONCLUSIVE |

Channel 5 again exceeded the 2× contrast threshold in all four pairs; channel 11 varied, and its conservative aggregate remained below 2×. The independent [1-versus-5 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) gives a 5.064× ratio between the conservative channel groups. The [1-versus-11 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json) gives 11.439×. These are relative uncalibrated estimator responses, not selective passbands. Receiver selectivity, bandwidth, sensitivity and RF level remain INCONCLUSIVE.

The [physical procedure](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11), [runner](../tools/run_tx_focus_channel_screen.ps1), six comparison receipts and 24 capture sets are retained in evidence/physical/tx. The [Board A](../evidence/physical/rx/board-a-after-focused-channel-screen-20261128T1400Z.json) and [Board B](../evidence/physical/tx/board-b-after-focused-channel-screen-20261128T1400Z.json) post-test probes report radio off.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## ESP8266 peer-tone repeat — 2026-11-28 14:51–14:53 UTC

Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran fixed toneburst 0.1.1 at channel 1 / 2412 MHz. The three interleaved active/off contrasts were 23.855×, 20.225× and 24.407×; conservative minimum-active / maximum-baseline was 20.225× (26.118 dB relative). All six 4,096-result captures passed framing and checksum validation with zero CRC errors, sequence gaps or estimated drops; all three TX shutdown checks passed. This is PASS for repeatable relative response in the fixed setup only. The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z.comparison.json) and [offline spectra](../evidence/physical/tx) retain the raw data and derived analysis. The active traces' 7.548–7.621 kHz strongest bins are a source-correlated estimator feature, not an independently measured RF frequency; no calibrated RF output or spectrum claim is made.

## Independent DSP impairment qualification — 2026-11-28 15:06 UTC

The [analytic oracle](../tools/qualify_dsp_impairments.py) and [machine receipt](../evidence/dsp/impairment-qualification.json) report 23/23 applicable recovery gates passed across AM, NFM, USB, LSB and CW inputs. All 40 mode/scenario records are preserved with CF32/WAV outputs under [independent fixtures](../research/fixtures/dsp-independent). Whole-record mean subtraction remains measurement-only for zero-IF AM/NFM because it removes wanted carrier energy. These are host-side synthetic results, not physical RF measurements.

## Latest identity-only preflight — 2026-11-28 15:23 UTC

COM21 and COM24 re-enumerated as CH340 ports and passed live SDR8266 protocol identification. Board A reports ESP8266EX / RX IQ_EST 0.1.4, 4 MiB flash, 80 MHz and radio off; Board B reports ESP8266EX / fixed TX toneburst 0.1.1, 4 MiB, 80 MHz and radio/gate off with shutdown checks passing. The exact [Board A receipt](../evidence/physical/rx/board-a-preflight-only-20261128T152343Z.json) and [Board B receipt](../evidence/physical/tx/board-b-preflight-only-20261128T152343Z.json) record the check. COM23's separate native-USB Espressif device was left untouched. No firmware write, receive capture or RF stimulus was started.

## Workbench state and geometry qualification — 2026-11-28 15:42–15:50 UTC

Six UI-state tests cover stale capture results, Verify ID races and receiver-port exclusion; the four receiver capture-helper tests and full 123-test host suite pass. The [layout runner](../tools/qualify_workbench_layout.py) executes the real Tk workbench on its deterministic 48,000-sample / 24 kHz synthetic fixture and measures the standard 1180×760 and minimum 900×580 layouts. It reports a PASS: header/device/tuning rows fit both sizes, with 1164×544 and 884×364 plot viewports. The [receipt](../evidence/ui/workbench-layout-20261128T155058Z.json) confirms no serial ports were opened and no audio played. Screenshot-level visual review remains NOT-RUN because the desktop automation helper failed to initialize; continuous live streaming also remains NOT-RUN.

## Authorized ESP8266 radio recheck — 2026-11-28 15:54–15:55 UTC

After a fresh radio-off identity preflight, Board A / COM21 RX IQ_EST 0.1.4 and Board B / COM24 fixed toneburst 0.1.1 ran three interleaved baseline/active pairs on channel 1 / 2412 MHz. Each finite receiver block contained 1,338 IQ_EST results at a cycle-counter-derived 33,458.804 results/s (39.989 ms); the TX firmware used its fixed four 10 ms gated bursts, ASK code 63 and APWR input code 0. The conservative minimum-active / maximum-baseline estimator-RMS contrast was 28.636× (29.138 dB relative). All six captures had 42/42 valid IQ/E4 frames, zero CRC errors, gaps or estimated drops; source stops and firmware shutdown checks passed 3/3. The exact [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z.comparison.json) links the wire streams, CF32 files and E4 series.

Offline 4,096-point spectra for all six CF32 files are retained beside each capture. The three active records' strongest bins were 6,926.82, 6,951.83 and 7,677.02 Hz; the three radio-off baselines peaked at 0, +50.01 and −25.01 Hz. The active feature was source-correlated in this test but moved by about 750 Hz, so it is not treated as a stable RF-frequency measurement. CF32 dBFS and the estimator RMS remain uncalibrated. The preflight and postflight receipts ([Board A before](../evidence/physical/rx/board-a-preflight-only-20261128T155427Z.json), [Board B before](../evidence/physical/tx/board-b-preflight-only-20261128T155427Z.json), [Board A after](../evidence/physical/rx/board-a-after-authorized-radio-recheck-20261128T155528Z.json), [Board B after](../evidence/physical/tx/board-b-after-authorized-radio-recheck-20261128T155528Z.json)) verify both boards as ESP8266EX / 4 MiB / 80 MHz and radio off after the test. No absolute RF power, EIRP, occupied bandwidth, spectral mask or compliance claim follows from this relative peer-estimator observation.

## Final host and geometry rerun — 2026-11-28 16:00 UTC

After the stale failed-capture result path was covered, the complete Windows host suite passed 124 tests, Python compileall passed for the modified workbench and geometry runner, and `git diff --check` passed. The latest [Tk geometry receipt](../evidence/ui/workbench-layout-20261128T160048Z.json) records a PASS at 1180×760 and 900×580 using the final workbench source hash, with no serial ports opened and no audio played. This is geometry qualification only; screenshot-level visual inspection remains NOT-RUN.



## Latest ESP8266 identity and fixed OOK receiver result — 2026-11-28 18:11–18:29 UTC

A live serial recheck found COM21 and COM24 as CH340 ports. Firmware protocol identity confirmed ESP8266EX devices with 4 MiB flash and 80 MHz CPUs: Board A runs RX IQ_EST 0.1.8, Board B runs fixed TX 0.1.8. Both reported radio off; RX gain had returned to AGC and the transmitter shutdown checks passed. The exact [Board A](../evidence/physical/rx/board-a-recheck-20261128.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128.json) receipts are retained.

A bounded channel-1 / 2412 MHz 40-bit OOK frame was emitted under the owner's custom-transmission authorization, exclusively in the 2.4 GHz ISM setup. The 1.2 s source frame completed with all 39 symbol updates, 22 microseconds maximum observed lateness, and passing shutdown checks. All finite capture transport integrity checks passed. Relative IQ_EST RMS contrast was 3.246×, but no sync or CRC-valid payload was recovered; individual OOK symbols were not resolved in the raw E4 series. The result is **INCONCLUSIVE** for physical framed reception. The shorter k=8 acquisition covered only about 24 of 40 symbols and provides no full-frame CRC disposition.

The fixed-gain RF0/VGA5 and RF0/VGA0 ASK trials were also INCONCLUSIVE for data reception. VGA5 drove the E4 estimator near its upper range; VGA0 produced partial preamble/sync evidence but no CRC-valid frame. The reports preserve that failure separately from passing transport, firmware timing, and radio-off checks. See the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc) and the four hash-linked [physical comparison receipts](../evidence/physical/link).

At the end of this 18:11–18:29 UTC check, the executable images were [RX 0.1.8](../dist/sdr8266-rx-iqest-0.1.8.bin) with [build receipt](../evidence/build/rx-iqest-0.1.8.json) and [TX 0.1.8](../dist/sdr8266-tx-fixed-2412-0.1.8.bin) with [build receipt](../evidence/build/tx-fixed-2412-0.1.8.json). Output power and spectrum are uncalibrated; no EIRP or compliance claim is supported.

## RX gain-profile comparison and latest live identity — 2026-11-28 19:11–19:23 UTC

RX 0.1.9 adds a verified runtime choice between AGC and fixed RF0/VGA0. The [build receipt](../evidence/build/rx-iqest-0.1.9.json) identifies the ESP8266 image; its [distributable binary](../dist/rx-0.1.9/sdr8266-rx-iqest-0.1.9.bin) has SHA-256 `C988C43C6B26619BBA39C86F3645BA96224DE8858D49176DC18193BF22CC4D26`. Board A / COM21 was flashed after reidentification and verification of its private full-flash backup; Board B / COM24 remained on the [TX 0.1.8 image](../dist/sdr8266-tx-fixed-2412-0.1.8.bin), SHA-256 `DC9559C8D0940E7EDF206A0A03D5F02DF310D903C4DBA84DF5CEB23881831711`.

An owner-authorized channel-1 / 2412 MHz fixed OOK source comparison used the mirrored receiver-profile order AGC, fixed, fixed, AGC. Conservative baseline/active IQ_EST RMS ratios were 2.224×, 3.759×, 3.351× and 2.044×. All eight finite I/Q and E4 captures passed framing and profile readback; all four source schedules completed and passed firmware shutdown checks. No active capture produced a CRC-valid frame. The balanced comparison is therefore INCONCLUSIVE for framed reception; the profile contrast is preliminary and uncalibrated. Individual [trial receipts](../evidence/physical/link) retain paired raw serial, CF32 and E4 records. Both boards reported radio off at screen completion ([Board A](../evidence/physical/rx/board-a-post-balanced-gain-screen-20261128T191331Z.json), [Board B](../evidence/physical/tx/board-b-post-balanced-gain-screen-20261128T191331Z.json)).

A further read-only check at 19:23 UTC re-enumerated both CH340 bridges and queried the firmware protocols. COM21 again identified as Board A / ESP8266EX / 4 MiB / RX IQ_EST 0.1.9, with radio off and AGC restored; COM24 identified as Board B / ESP8266EX / 4 MiB / TX fixed 0.1.8, with radio off and shutdown checks passing. The fresh [Board A](../evidence/physical/rx/board-a-recheck-20261128T192347Z.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128T192347Z.json) receipts record identity/status only; no capture or RF stimulus was started.

## ESP8266 ASK amplitude-pilot result and current board state — 2026-11-28 20:15–20:20 UTC

Re-enumeration found the two CH340 bridges on COM21 and COM24. Firmware-level status then passed on Board A / COM21 (ESP8266EX, 4 MiB, 80 MHz, RX IQ_EST 0.1.9, radio off, AGC restored) and Board B / COM24 (ESP8266EX, 4 MiB, 80 MHz, fixed TX 0.1.11, radio off, shutdown checks passing). These read-only receipts report no capture or RF stimulus: [Board A](../evidence/physical/rx/board-a-final-recheck-20261128.json), [Board B](../evidence/physical/tx/board-b-final-recheck-20261128.json).

The latest TX 0.1.11 firmware image is 280,496 bytes, SHA-256 E522BACE399B6F083ED357AF13010DD7873D79EDF54FDEA46E48818A2E69F3C0; see its [build receipt](../evidence/build/tx-fixed-2412-0.1.11.json). It was exercised on Board B against Board A RX 0.1.9 with three paired fixed-gain captures at channel 1 / 2412 MHz. ASK codes 32 and 63 alternated with the tone gate held on. E4 detector correlations were 0.984761, 0.962949 and 0.858365 with active-over-baseline margins 0.344692, 0.506607 and 0.508534, passing both preset thresholds in 3/3 pairs. CF32 magnitude correlations 0.677596, 0.627908 and 0.792547 remained below the 0.80 threshold. The [physical pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-fixedgain-20261128T2015Z.pilot-link.json) records all raw captures, framing checks, source completion and shutdown responses. This is PASS for E4 envelope-pattern detection only; I/Q magnitude detection and framed payload decoding remain INCONCLUSIVE. No power, spectrum, EIRP or compliance measurement exists.

The earlier gate-only pilots with TX 0.1.9 and 0.1.10 failed to reveal the commanded symbol pattern. Those negative results remain in evidence/physical/tx; the 0.1.11 ASK-level response narrows the next experiment but does not yet demonstrate demodulation.

## Hosted qualification for commit 0186483 — 2026-11-28

Both jobs of the hosted qualification workflow completed successfully: [Windows host/offline qualification](https://github.com/techrote/SDR8266/actions/runs/46186631141) and the firmware build/image-validation job for foundation, RX IQ_EST, owned-source fixture and fixed TX specimens. The [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093) are available through 2026-12-28. The TX 0.1.11 distributable and per-version SHA-256 file are also committed under dist/tx-0.1.11.

## Receiver-window pilot follow-up and controller failure evidence — 2026-11-28 20:35–20:42 UTC

At k=8, the 4,096-result Board A radio-off capture lasted 0.7381 s (5,581.5 IQ_EST results/s; E4 series 1,395.4/s), less than the fixed 1.6 s pilot. The controller stopped before TX ARM/START and retained the baseline data plus the explicit analysis failure after the evidence fix. The [failure receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k8-no-tx-20261128T2042Z.pilot-link.json) shows source_control null and transmitter verified off; therefore no custom RF stimulus was emitted in that k=8 attempt.

At k=12, all six 4,096-result captures lasted about 7.03 s and passed framing/checksum validation. TX 0.1.11 completed the eight 200 ms ASK states in each of three active schedules and passed gate/PBUS/manual/Wi-Fi shutdown checks. E4 active pattern correlations were 0.991062, 0.995217 and 0.984986; the matched radio-off baseline correlations were 0.844331, 0.688356 and 0.680160. Thus the fixed 0.20 active-over-baseline gate failed pair 1 and passed pairs 2 and 3. CF32 active correlations were 0.124229, 0.508983 and 0.557793, all below the 0.80 threshold. The [k=12 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-20261128T2040Z.pilot-link.json) records the overall **INCONCLUSIVE** pattern result and links all raw samples.

Final status-only checks passed on both devices: Board A RX 0.1.9 radio off with AGC restored ([receipt](../evidence/physical/rx/board-a-final-radio-recheck-20261128.json)); Board B TX 0.1.11 radio off with firmware shutdown checks passing ([receipt](../evidence/physical/tx/board-b-final-radio-recheck-20261128.json)). The host controller now retains the short baseline receipt before failing analysis; its added regression test verifies that the transmitter was not armed. The complete documented native host suite passes 148 tests.

## TX 0.1.12 two-pattern receiver discriminator — 2026-11-28 21:03–21:07 UTC

Board B / COM24 was reidentified as ESP8266EX / 4 MiB / TX 0.1.11 / radio-off before flashing. Its original private 4 MiB backup still matched its private SHA-256 record. The pinned ESP8266 build produced a validated 280,736-byte TX 0.1.12 image with SHA-256 `63D7F6DF1DCF996744F5E5E666E87BF58FCFEAB3E123AA78027FA12CA653792C`; PlatformIO verified the flash write. A post-flash read-only probe confirmed the two fixed pilot capabilities and radio-off state. Board A stayed on RX 0.1.9.

The 11001100 and 10101010 screens each used three k=12 radio-off / active pairs at 4,096 IQ_EST results per capture. All 12 RX captures passed integrity checks; all six bounded schedules and firmware shutdown checks passed. The 10101010 screen passed pattern-specific E4 criteria in 3/3 pairs. The orthogonal 11001100 screen met the active threshold and alternative-pattern separation in all three pairs, but only 2/3 pairs met the strict active-over-baseline margin because baseline 3 correlated at 0.860. Both CF32-magnitude screens remained below the pattern gate. See the full [physical report](TX-PHYSICAL-TEST.md#two-pattern-discriminator-follow-up--2026-11-28-21032107-utc), [10101010 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2105Z.pilot-link.json) and [11001100 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern11001100-20261128T2103Z.pilot-link.json).

Final status-only probes report Board A RX 0.1.9 radio-off with AGC restored and Board B TX 0.1.12 radio-off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-pattern10101010-20261128.json), [Board B](../evidence/physical/tx/board-b-post-pattern10101010-20261128.json). Board A was not reflashed. The raw estimator and ASK/APWR controls remain uncalibrated; no power, spectrum, bandwidth, EIRP or compliance measurement was made.

## ESP8266 live recheck and ASK-pilot replication — 2026-11-28 21:14–21:19 UTC

COM21 and COM24 re-enumerated as the target CH340 bridges and protocol probes again identified two ESP8266EX boards with 4 MiB flash at 80 MHz. Board A / RX 0.1.9 and Board B / TX 0.1.12 both reported radio off before the experiment. Three additional receive-only idle captures passed framing and offline sidecar-hash verification. Their pilot-template fits included a CF32-magnitude false match up to 0.807 while both boards were idle, so CF32 correlation alone is not a reliable detector in this capture setup. The [baseline analysis](../evidence/physical/rx/pilot-radio-off-baseline-screen-20261128T21.analysis.json) links all raw records.

Board B then sent the fixed 10101010 envelope pilot on channel 1 / 2412 MHz in three explicitly started, 1.6 s bounded schedules. Board A's E4 correlations were 0.990826, 0.989303 and 0.998934, with baseline margins 0.656684, 0.488267 and 0.404500 and expected-versus-alternative margins 0.835984, 0.874927 and 0.964600. All three pairs passed the E4 pattern-specific gate; CF32 magnitude failed all three. Every capture and shutdown check passed. The [pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-recheck-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2118Z.pilot-link.json) includes the capture checks and raw-file links. Post-test [Board A](../evidence/physical/rx/board-a-post-pilot-recheck-20261128T2118Z.json) and [Board B](../evidence/physical/tx/board-b-post-pilot-recheck-20261128T2118Z.json) status receipts confirm radio off, AGC restoration and TX shutdown checks.

Disposition: repeated E4 detector-register envelope response only. Complex-I/Q symbol recovery, framed payload, calibrated output power, spectrum, bandwidth, EIRP and compliance remain unqualified or NOT-RUN.

## Complex-I/Q vector recheck — 2026-11-28 21:42–21:48 UTC

Fresh protocol identity and post-test radio-off receipts are [Board A before](../evidence/physical/rx/board-a-recheck-user-request-20261128.json), [Board B before](../evidence/physical/tx/board-b-recheck-user-request-20261128.json), [Board A after](../evidence/physical/rx/board-a-post-complex-vector-recheck-20261128T2148Z.json) and [Board B after](../evidence/physical/tx/board-b-post-complex-vector-recheck-20261128T2148Z.json). The 3-pair Board B TX 0.1.12 → Board A RX 0.1.9 physical run is the [pilot comparison](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.pilot-link.json), with [per-capture replay](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.analysis.json) and [metric-consistent reassessment](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.metric-consistent-reassessment.json). Capture integrity and TX shutdown pass; the revised pattern disposition is **INCONCLUSIVE** because E4 passes 2/3 pairs and CF32 magnitude passes 1/3. Exploratory complex-vector scores remain unqualified.

## k=10 decimation-1 complex response — 2026-11-28 21:51–21:59 UTC

The fixed TX 0.1.12 toneburst / RX 0.1.9 k=10 decimation-1 comparison passed framing and source shutdown checks. It measured a 38.794× minimum-active / maximum-baseline IQ_EST RMS ratio (31.78 dB relative). Active captures showed strongest relative DFT bins at +8,540 to +8,687 Hz while the baselines peaked at DC. The exact peak shifted with measured cadence and is not a calibrated carrier frequency. See the [physical comparison](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z.comparison.json), its six [spectrum receipts](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-01.analysis.json), and [post-test Board A](../evidence/physical/rx/board-a-after-k10-decim1-test-20261128T2157Z.json)/[Board B](../evidence/physical/tx/board-b-after-k10-decim1-test-20261128T2157Z.json) radio-off checks. This passes for relative IQ_EST contrast; fractional-PLL offset testing, calibrated RF power and spectrum remain NOT-RUN. The 153–165 ms receiver captures outlasted the source's 100 ms timeout, so STOP readbacks reported `previous_active=0`/`previous_gate_active=0`: shutdown passed, but active-gate interruption was not tested. The archived active-capture labels say APWR 127; fixed firmware identity and raw start responses say `apwr_code=32`. The stale descriptive metadata is preserved and the controller label corrected.

## TX 0.1.13 active-gate ESTOP — 2026-11-28 23:04–23:05 UTC

The current TX specimen was reidentified on Board B / COM24 and a single fixed-profile burst was started with ESTOP queued immediately afterward. The firmware reported `previous_active=1` and `previous_gate_active=1`; gate-off, PBUS, manual-mode and Wi-Fi shutdown checks passed. A separate status-only query then confirmed radio off. See the [pre-test identity/status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230444Z.json), [active-ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T230453Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230503Z.json), and full [TX physical report](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop--2026-11-28-2304-utc). This is firmware-observed shutdown-state evidence, not calibrated RF measurement or proof of radiated RF blanking time.

## TX 0.1.13 +4 active-gate ESTOP and PLL restore — 2026-11-28 23:13 UTC

Board B / COM24 was queried radio-off at TX PLL offset zero, then armed at +4 and sent START followed immediately by ESTOP. Firmware observed `previous_active=1` and `previous_gate_active=1`, reported prior offset 4 and center-restore issuance, and finished with INFO offset zero. Shutdown and independent post-test radio-off status passed. See [preflight](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231345Z.json), [active stop](../evidence/physical/tx/board-b-active-estop-20261128T231351Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231355Z.json), and [detailed method and limits](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop-at-offset-4--2026-11-28-2313-utc). This is firmware-observed control-state evidence, not a calibrated RF measurement.

## Short-window current-firmware RX/TX comparison — 2026-11-28 23:27 UTC

The six 2,048-result RX 0.1.10 captures and the three-pair comparison are linked from the [comparison receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.comparison.json); each capture links its `.s26wire`, CF32, E4 and metadata. The IQ [envelope receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope.json) uses each capture's own cadence estimate. All captures pass framing; conservative relative IQ_EST contrast is 33.069×. Neither the IQ estimator nor paired E4 envelope resolves the source's four 10 ms pulses and gaps: both are **INCONCLUSIVE** for pulse timing. The rate-corrected active segments are 63.687–64.667 ms for IQ and 62.707–63.687 ms for E4. The E4 analysis used a 4,054,780 raw-code pooled radio-off p99 threshold; one baseline had 0.929 ms and 1.859 ms excursions. Raw E4 values are not calibrated RF power. The replay receipt is [here](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json). The source had timed out before host STOP in all pairs. Board A radio-off/AGC-restored status and Board B radio-off/shutdown status are in [RX](../evidence/physical/rx/board-a-after-short-window-20261128T2335Z.json) and [TX](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T233514Z.json) receipts. Full method, table and reproduction command: [TX physical report](TX-PHYSICAL-TEST.md#short-window-current-firmware-rxtx-comparison--2026-11-28-2327-utc).

## RX PLL +8 and fixed ASK pilots — 2026-11-29

The 4,096-result, `k=10` toneburst screen delivered 19.354× conservative IQ_EST contrast; the active strongest bins moved to +83.7–282.6 Hz. Its IQ and sparse E4 envelopes did not recover four 10 ms gates. At `k=12`, TX 0.1.13's fixed `11001100` pattern produced E4 correlations of 0.960–0.990 and passed the paired E4 correlation/margin gates in all three fixed-gain pairs. The same RX +8 setup with `10101010` passed 2/3, while `11001100` with AGC passed 0/3. I/Q magnitude pattern detection passed 0/3 on each run; the complex-vector fit remains exploratory. Every pilot schedule completed with TX shutdown checks passing. See the [full report and limitations](TX-PHYSICAL-TEST.md), [fixed-gain receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-k12-20261129T002228Z.pilot-link.json), [AGC receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-agc-k12-20261129T002457Z.pilot-link.json), [toneburst comparison](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), and final [Board A](../evidence/physical/rx/board-a-after-plus8-pilot-20261129T002853Z.json) / [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261129T002629Z.json) radio-off status receipts.

The current exploratory complex-I/Q vector pilot fit now has seeded synthetic negative controls. Across 500 matched pairs per class, its unchanged margins falsely selected one of the two reviewed patterns in 16/500 white-noise, 4/500 slow-drift and 25/500 tone-plus-noise pairs; a non-reviewed eight-state ASK source produced 0/500 hits. Shrinking the symbol-period search to ±0.5% changed these counts to 16, 4, 24 and 0. The exact receipts and command are in the [TX report](TX-PHYSICAL-TEST.md#synthetic-complex-vector-detector-screen--2026-11-29). This is synthetic-only evidence, and the physical vector result remains exploratory.


## Fixed 31-chip ESP8266 ASK source and replay — 2026-11-29 01:13–01:48 UTC

Board B / COM24 was built and flashed with TX 0.1.14; the distributable image is 288,256 bytes with SHA-256 8D8B32B459C216B11BECE5C1E3B7E09E55FD2EB5A62A2650ECD85643EB630320. Board A / COM21 remains RX IQ_EST 0.1.10. The source is fixed to 2.4 GHz ISM channel 1 / 2412 MHz, explicitly armed/started, radio-off at boot, 31 symbols at 100 ms (3.1 s active), with a 3.3 s hard gate deadline and fixed ASK/APWR raw codes. Firmware completion, timing and shutdown checks passed in all five physical schedules.

The [E4 synthetic qualification](../evidence/offline/long-code-e4-pilot-start500ms-gate080-seed8266-500trials.json) reports 499/500 positive passes and zero false hits in each of six 500-trial synthetic null classes using a 0.80 signed-correlation and 0.20 paired-margin gate. This does not model calibrated board noise. The new [offline replay tool](../tools/replay_long_code_pilot.py) hash-verifies the saved CF32, E4, serial and metadata files, then reanalyzes them with the current 500 ms timing search and detector thresholds.

Across five matched physical pairs, all ten finite captures passed integrity and all five source schedules passed shutdown. The E4 fixed-code score passed only 2/5 pairs and complex-I/Q passed 0/5, so physical code reception is **INCONCLUSIVE**. The current-code [01:18 replay](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-20261129T0206Z.json), [01:33 three-pair replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-20261129T0206Z.json), and [01:43 replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-20261129T0206Z.json) preserve every capture reference and reanalysis score; each reports input integrity PASS and `hardware_accessed=false`. The [full TX report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29) documents exact controls, cadence, negative results and reproduction commands. Final status-only probes confirm both ESP8266 radios off: [Board A](../evidence/physical/rx/board-a-post-long-code-realigned-20261129T0144Z.json), [Board B](../evidence/physical/tx/board-b-post-long-code-realigned-20261129T0144Z.json).

The `k=12` set demonstrates fixed-source scheduling/shutdown and intermittent E4 response but does not qualify reception. The separate `k=11` result below passes the fixed known-code E4 gate in 3/3 pairs. Neither result recovers payload or establishes calibrated RF amplitude/frequency, sensitivity, spectrum, EIRP or compliance.

## `k=11` fixed-code response and timing-search sensitivity — 2026-11-29 02:22–02:25 UTC

The new controller `--window-k` setting enabled a one-variable receive comparison. At `k=11`, the three 4,096-result blocks spanned 3.681 s at about 1,112.8 IQ_EST results/s and 278.2 paired E4 readings/s. The same fixed 31-chip TX, channel, gain profile and RX PLL +8 setting were retained. All three bounded source schedules passed completion and shutdown checks; all captures passed framing and hash validation.

The fixed mark-high code passed the 0.80 active and 0.20 active-minus-baseline E4 gates in 3/3 pairs. Complex-I/Q remained 0/3. See the [one-pair comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.json), [two-pair repeat comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.json), [first replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.replay-20261129T0225Z.json), and [repeat replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.replay-20261129T0225Z.json). This is known-code detection through a relative, undocumented E4 estimator only; payload reception remains INCONCLUSIVE.

The offline replay and synthetic-screen tools now accept an explicit E4 period tolerance while preserving the previous ±0.5% default. At ±2%, the seeded screen retained 499/500 positive controls and had zero false hits in six 500-trial null classes: [screen receipt](../evidence/offline/long-code-e4-pilot-start500ms-period002-gate080-seed8266-500trials.json). Reanalysis of the five earlier `k=12` physical pairs at this wider tolerance still detected only 2/5 and increased several radio-off baseline scores: [01:18](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:33](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:43](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-period002-20261129T0218Z.json). Therefore the default search remains ±0.5%; this does not establish a general receiver timing tolerance.

Final status-only probes after the long-code test identified Board A / COM21 as RX 0.1.10 radio-off with AGC restored and Board B / COM24 as TX 0.1.14 radio-off with shutdown checks passed: [Board A](../evidence/physical/rx/board-a-post-k11-long-code-20261129T0223Z.json), [Board B](../evidence/physical/tx/board-b-post-k11-long-code-20261129T0223Z.json). That long-code test decoded no payload. A separate fixed ASK frame was subsequently decoded through E4; calibrated RF amplitude, spectrum, EIRP and compliance remain NOT-RUN.

## Fixed ASK frame TX 0.1.15 — 2026-11-29

Board B / COM24 was reflashed to TX 0.1.15 after reidentification and validating the [288,672-byte image](../dist/tx-0.1.15/sdr8266-tx-fixed-2412-0.1.15.bin) and its [build receipt](../evidence/build/tx-fixed-2412-0.1.15.json). SHA-256 is `CF92AE7E1FF5BDE16EB39A63DAD09D9E5731D04B6B448C7E162B80AD27F6680A`. The image supports a fixed `55 d3 01 a5 f5` two-level ASK frame at 33.33 bit/s, channel 1 / 2412 MHz, with explicit arm/start, radio-off startup and 1.4 s hard gate.

Across three matched Board B TX / Board A RX pairs at `k=11`, RF0/VGA0, 4,096 IQ_EST results and 16x E4 stride, the frame decoder recovered sync, sequence `01`, payload `a5` and CRC `f5` in 3/3 active captures; all three radio-off baselines had no frame decode. Capture transport and three TX completion/shutdown checks passed. The CF32/IQ-magnitude path did not decode. See the [one-pair receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-20261129T0249Z.ask-link.json), [two-pair repeat receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z.ask-link.json), [three hash-checked offline replays](../evidence/physical/link), and [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). Earlier TX 0.1.14 gated-OOK attempts are also retained and failed to resolve the frame sync/CRC: [initial](../evidence/physical/link/board-b-to-board-a-ask-k11-20261129T0233Z.ask-link.json) and [RX-first](../evidence/physical/link/board-b-to-board-a-ask-k11-rxfirst-20261129T0238Z.ask-link.json).

The host reanalysis suite passes 191 tests, Python compileall passes, and `git diff --check` passes. A later `k=10` repeat passed 3/3 in each board direction, again with 0/3 baseline decodes: [Board B TX → Board A RX comparison](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z.ask-link.json) and [Board A TX → Board B RX role-reversed comparison](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944.ask-link.json). Each of the six captures passed a separate [hash-checked offline replay](../evidence/physical/link). Board roles were restored afterward; current status-only probes identify Board A RX 0.1.10 and Board B TX 0.1.15 as ESP8266EX / 4 MiB devices with radios off: [Board A](../evidence/physical/rx/board-a-final-restored-20261129031200.json), [Board B](../evidence/physical/tx/board-b-final-restored-20261129031200.json). This remains one fixed-frame functional demonstration. Arbitrary frames, broader timing or power margin, continuous communication, calibrated RF output and compliance remain unqualified.

## ASK PLL offset and cadence screen — 2026-11-29

The [TX physical report](TX-PHYSICAL-TEST.md#ask-frame-cadence-and-independent-pll-offset-screen--2026-11-29-0436-0500-utc) catalogs eight three-pair aggregate receipts and adjacent raw capture/replay sidecars. All 48 full captures passed physical transport integrity and hash-checked offline replay integrity. All 24 complete source schedules passed completion/shutdown; the 12 noncenter TX offset schedules also verified center restore. One superseded host parser attempt is retained separately and records a bounded 18-symbol start followed by verified ESTOP/center restoration.

Evidence disposition: fixed E4 frame decode **PASS** for centered and TX +8 at `k=11`/16× (3/3 each), **INCONCLUSIVE** for TX −8 at the same settings (2/3), and **INCONCLUSIVE** across centered/RX ±8/TX ±8 at `k=12`/4×. Complex-I/Q exact frame decode is **NOT-DEMONSTRATED** in all 24 active captures. No absolute carrier, power, sensitivity, spectrum, EIRP or compliance measurement was made. Status-only receipts confirm Board A radio-off/AGC-restored and Board B radio-off/PLL-centered after the screen.

## Mirrored receiver gain order — 2026-11-29

The fixed/AGC/AGC/fixed `k=11` follow-up is preserved by the [physical aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json), four per-pair ASK receipts and raw IQ/E4 captures, eight [hash-checked offline replay receipts](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-replay-20261129T051912Z.json), and preflight/postflight status probes. All eight transport captures and replays passed integrity checks; all four bounded TX schedules completed and shut down. E4 decoded fixed-gain profile 0 in 2/2 captures and AGC in 0/2; two AGC baselines and one active AGC capture contain partial candidates and remain INCONCLUSIVE. CF32/IQ-magnitude yielded no CRC-valid frame. This is a small matched-order result, not a calibrated receiver or causal AGC measurement. The reusable [physical runner](../tools/run_ask_gain_mirrored_screen.ps1) enforces ESP8266 identity, radio-off preflight/postflight and per-frame shutdown checks.

The paired-stream timing/DC/quantization comparison is the [offline analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json). It verifies the physical UART and sidecar hashes, exact 4:1 CF32/E4 rate/index relation, and independent replay. At E4-derived timing, the two fixed-gain frame captures show strong E4 in-sample mark/space separation; CF32 magnitude is inconsistent and paired-off mean/median DC subtraction recovers no CRC-valid frame. An exploratory in-sample complex-vector fit gives 55% and 62.5% accuracy on the two fixed captures, while both matched radio-off projections give 50%; their fitted directions differ by 125.34°. These known-bit measurements are not a decoder or calibrated RF result. Reproduce with [analyze_ask_iq_e4.py](../tools/analyze_ask_iq_e4.py).

## RX_IQ raw-register experiment — 2026-11-29 11:36–11:53 UTC

RX 0.1.11 adds an opt-in sparse raw sidecar for candidate registers `0x60000580..0x6000058C`, captured at one snapshot per eight output IQ_EST records and capped at 2,048 IQ_EST outputs. Two Board B TX 0.1.16 / Board A RX 0.1.11 profile-0 pairs on channel 1 / 2412 MHz produced four 2,048-result captures; all IQ/E4/moment wire frames passed integrity. Active E4 replay decoded the fixed frame 2/2, radio-off controls decoded 0/2, and CF32 magnitude decoded 0/2. Every raw register word was exactly zero in all active and off snapshots. The analysis reports no correlations for constant input and explicitly leaves field semantics unverified.

This is only a direct MMIO-read result. The pinned SP8ESA receiver note describes these locations as second-order statistics based on `ram_rxiq_get_mis`, but the local RX path does not call that routine. The installed core's `libphy.a` contains the nontrivial symbol, while its usable prototype and call preconditions remain unresolved. Do not present the zeros as verified second-order statistics or as evidence against the upstream report. See the [physical RX report](RX-PHYSICAL-TEST.md#sparse-rx_iq-register-observation--2026-11-29-1136-1141-utc), [analysis receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-analysis.json), [link receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json), and the independently hash-checked [active/off replay receipts](../evidence/physical/link). Board A / COM21 was then reflashed with the same RX 0.1.11 image using esptool 4.14.0; write-hash verification passed, and the next identity probe reported 8,128 free heap, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-flash-rx0111-verified-20261129T1153Z.json), [status](../evidence/physical/rx/board-a-post-verified-rx0111-flash.json)). Board B / COM24 TX 0.1.16 independently passed its radio-off/shutdown probe ([status](../evidence/physical/tx/board-b-final-after-rx0111-write.json)).

## RX second-order routine SDK and ROM inspection — 2026-11-29 12:09–12:40 UTC

The pinned Arduino ESP8266 core selects `NONOSDK22x_190703` by default for RX; the `libphy.a` hash and `nm`/`objdump` evidence are recorded in the [audit receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json). `ram_rxiq_get_mis` is defined in `phy_chip_v6_cal.o`, referenced by `phy_chip_v6.o`, and installed by `register_chipv6_phy` at PHY table slot 18. The function reads the four candidate words, shifts them based on `a2`, performs multiword arithmetic and writes two output bytes through `a7`. The SDK RAM helper `ram_rxiq_cover_mg_mp` at object offset `0x1f30` calls slot 18 at `0x1ff6` with a two-byte output buffer.

A read-only 64 KiB ROM capture from Board A / COM21 (ESP8266EX) confirms that the parallel `rom_rxiq_cover_mg_mp` helper also loads and calls slot 18 at ROM addresses `0x40008c0f` and `0x40008c15`. The caller supplies a two-byte output buffer. The exact argument meanings and the application operation that reaches either cover helper remain unresolved; no direct call was made and no callback result was captured. Board A returned to RX 0.1.11, AGC restored, radio off; Board B reports TX 0.1.16 and radio off. This evidence does not change the direct raw-read finding: the all-zero snapshots are not callback output and neither validate nor refute the upstream second-order-statistics claim. The raw ROM dump remains in a private temporary location and is not committed. See the [audit note](../research/ram-rxiq-get-mis-audit.md) and [RX physical report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

The follow-up [CF32/E4 spectral receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-spectrum-analysis.json) hash-checks and replays both direct active/off pairs. The output cadence is 1,112.935 CF32 records/s and about 278.234 E4 values/s; their common bin spacing is 0.543 Hz. E4 decodes the owned profile-0 frame in 2/2 active captures, while CF32 magnitude and baseline-mean-corrected magnitude both yield 0/2 CRC-valid frames. The periodograms are labelled in estimator-output sequence coordinates, not RF frequency or bandwidth. Most CF32 complex AC-periodogram power is above four times the symbol rate, whereas almost all separate E4 statistic power is below one symbol rate. The result documents a CF32/E4 path divergence and does not identify its cause.

RX IQ_EST mode 1 was built as ESP8266 firmware 0.1.12, physically written and hash-verified on Board A, then compared with mode 0 on the same bounded 2412 MHz ASK source and capture settings. Each mode has five active/off pairs: E4 decodes 5/5 for both modes, CF32 magnitude decodes 0/5 for both, and radio-off controls remain negative. Mode 1's post-hoc E4-timed CF32 known-bit statistic averages 50.5% in-sample accuracy versus 42.5% for mode 0, but remains near chance and never produces a CRC-valid CF32 frame. The comparison is **INCONCLUSIVE** for any mode-1 benefit; its periodogram ratios are sequence-domain measurements, not RF SNR. The [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) links all four analysis files and their physical source receipts. Board A was restored to RX 0.1.11, AGC and radio-off; Board B remains TX 0.1.16 radio-off. The tested [0.1.12 image](../dist/sdr8266-rx-iqest-0.1.12.bin) and [build receipt](../evidence/build/rx-iqest-0.1.12.json) are retained.

## RX clock comparison and expanded prior art — 2026-11-29

RX 0.1.17 at 160 MHz was matched against RX 0.1.16 at 80 MHz on Board A using the same 1,024-output D=15 / 100 kHz low-IF capture and fixed Board B 2412 MHz source. Active output cadence increased from 13.93k/s to 25.32k/s (1.82×); all 384 IQ/E4 transport frames passed, but no low-IF frame decoded. The experiments were sequential, so source-on/off contrast does not isolate the clock effect. See the [matched clock report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) and [RX 0.1.17 build receipt](../evidence/build/rx-iqest-0.1.17.json).

The additional prior-art search identified [ESPBoOm8266](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd), a separate GPL-3.0 finite raw-I/Q burst path, and [ESPBoOm8266TX](https://github.com/kaboom748/ESPBoOm8266TX/tree/e165a46e6718a07abdcfaf2ca53cdb687dd75e07), a gated-carrier/web controller. They remain read-only references; no source was copied or firmware executed. An independently written local raw-burst target has since been flashed and exercised with a controlled owned source. See the [reconstruction note](ESPBOOM8266-RAWIQ.md), [physical RX report](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc) and [specimen instructions](../specimens/rawburst/README.md) for the result and limits.

## ESPBoOm8266 raw-I/Q host reconstruction — 2026-11-29

A source-clean host path now decodes the pinned reference's 32-bit word and little-endian 20-bit compact formats into dimensionless CF32, with explicit `A − jB` ordering, `/512` normalization, a user-supplied unmeasured sample rate, and unknown continuity outside the finite payload. The deterministic [fixture](../evidence/offline/rawburst-tone-256/fixture.json) contains both representations of one 256-sample 128 kHz synthetic tone. The two decoded CF32 files have the same SHA-256; the [conversion receipts](../evidence/offline/rawburst-tone-256) preserve input/output hashes and metadata. No ESP8266 or RF path was used for that host reconstruction. The independent target passes its linked map gate and has since completed 20 bounded physical CAP20 captures; the ±12 response passed while the preregistered multilevel linearity gate failed. Details and the candidate near-DC limitation appear below.

## ESP8266 raw-burst physical qualification — 2026-11-29 17:11–17:22 UTC

Board A / COM21 ran the source-clean rawburst 0.1.0 target for four controlled 2,048-sample captures against Board B / COM24's fixed channel-1 / 2412 MHz low-power toneburst. Every CAP20 payload was 5,120 bytes and passed CRC, exact sample count, unwritten/overrun/guard checks and Board A's post-capture radio-off readback. All four source sessions returned TX_STOPPED with their shutdown checks passing. The pinned target image and static SRAM placement receipt are linked in the catalogue row above.

The fourth capture's request-to-payload interval was 576.21 ms (71.09 kbit/s effective payload), and request-to-END was 581.83 ms. These include snapshot time, protocol header/end and host scheduling; they are not pure UART goodput. Trigger-to-DONE was 4,138 CPU cycles at the target's 80 MHz clock setting. The 40 MS/s decode value is a user-supplied replay assumption, not a measured sample clock. The fourth replay has 0 Hz strongest bin, −7.48 dBFS strongest-bin level and dimensionless RMS 0.49474. A centered source and receiver DC cannot be distinguished with this active-only test. Raw source-off capture was not taken to avoid uncontrolled ambient RF.

Thus finite acquisition, transfer integrity and radio-off recovery are **PASS**. Source-specific raw-I/Q detection is **INCONCLUSIVE**; calibrated sample rate, RF power/frequency/spectrum, sensitivity, bandwidth, continuous DMA safety and third-party frame reception are **NOT-RUN**. Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off; Board B remains TX 0.1.16 with shutdown checks passing and radio off ([Board A](../evidence/physical/rx/board-a-post-rawburst-repeat-restore-20261129T1722Z.json), [Board B](../evidence/physical/tx/board-b-post-rawburst-repeat-20261129T1722Z.json)).

## Controlled raw-burst TX-offset response — 2026-11-29 17:36–17:42 UTC

Four additional Board A / COM21 rawburst captures used Board B / COM24's fixed low-power channel-1 source, two at requested TX PLL +12 units and two at −12. Four previously collected center captures were analyzed as controls. All eight CAP20 payload hashes and exact sample counts passed; each offset trial acknowledged its requested setting and verified TX stop, center-offset restoration and post-capture radio-off state. The [analysis receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json) reports minimum offset-capture lag-one coherence 0.99846 and a median plus-minus phase-slope difference 0.00061147 cycles/sample. This exceeds the predeclared 0.0001 cycles/sample response threshold and passes as a repeated response to the controlled TX offset.

At the supplied 40 MS/s replay assumption, that delta is 24.46 kHz versus the nominal requested 23.44 kHz. Neither the replay sample rate nor TX PLL step is calibrated, and firmware has no TX gate-state readback exactly at the raw snapshot instant. Therefore this result supports a relative source-correlated sample-domain response; it does not establish absolute frequency, RF output level, sensitivity, receiver bandwidth, continuous acquisition or compliance. The follow-up ends with fresh radio-off probes: [Board A RX 0.1.16, AGC restored](../evidence/physical/rx/board-a-post-rawburst-offset-20261129T1742Z.json) and [Board B TX 0.1.16, center PLL offset and shutdown checks](../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json). Original private flash backups remain unchanged.

## Raw-burst multilevel offset characterization — 2026-11-29 17:47–17:54 UTC

The follow-up preregistered two captures at every TX PLL setting in −12, −9, −6, −3, 0, +3, +6, +9 and +12 units, with four existing center captures retained. All 20 sample payloads passed hash/count/CAP20 and firmware integrity checks; all 16 nonzero-offset source schedules acknowledged the setting and verified stop, center restoration and post-capture radio-off. The [multilevel analysis receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json) records every capture and the fitted group medians.

The predeclared whole-range result is **FAIL**: group medians are nonmonotonic and linear-fit R² is 0.8063 versus the required 0.95. Minimum measured lag-one coherence is 0.9911. The negative-and-center branch has R² 0.3730; the post-hoc center-to-positive branch is monotonic with R² 0.9723. The two −9 estimates span 0.050–0.925 phase cycles across 2,048 samples, conditional on the supplied 40 MS/s rate. Near-zero IF combined with mean removal and short capture length is a candidate explanation, not a verified cause. The earlier ±12 contrast gate remains PASS but does not qualify full-range tuning or calibrated frequency.

After the scan, Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off ([verified flash](../evidence/physical/rx/board-a-restore-rx0116-after-multilevel-20261129T1753Z.log), [identity](../evidence/physical/rx/board-a-post-rawburst-multilevel-20261129T1754Z.json)). Board B remains TX 0.1.16, offset zero, shutdown checks passing and radio off ([status](../evidence/physical/tx/board-b-post-rawburst-multilevel-20261129T1754Z.json)).

## Rawburst fixed-RX-LO scan — 2026-11-29 18:20–18:24 UTC

Rawburst 0.1.1 added bounded RX PLL requests ±12 units with explicit disclosure that the private SDK helper has no hardware readback. Board A / COM21 ran +12 while Board B / COM24 emitted the existing fixed low-power four-pulse toneburst on channel 1; its requested TX offsets were interleaved across −12, −9, −6, −3, 0, +3 and +6, twice each. The [run receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-run.json) links 14 CAP20 payloads and their capture sidecars. The independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json) rechecks every payload hash. All 14 captures passed count/CRC/map/guard/overrun/unwritten and receiver radio-off checks; all source stops, TX center restores and shutdown checks passed.

The predeclared response gate **PASS**es with two captures per setting, minimum lag-one coherence 0.99397, monotonic group medians and R²=0.95366 (threshold 0.95). Under the uncalibrated 40 MS/s replay assumption the fitted response is 915.0 Hz per requested TX PLL unit; the nominal setting is 976.56 Hz/unit. The receiver has no PLL readback, and TX gate status was not exposed at the exact capture instant. This supports a repeatable setting-correlated sample-domain response, not calibrated RF frequency, power, bandwidth, sensitivity or compliance. Board A was restored to hash-verified RX 0.1.16 / 80 MHz, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-restore-rx0116-after-rxlo-scan-20261129T1824Z.log), [identity](../evidence/physical/rx/board-a-post-rxlo-scan-20261129T1824Z.json)); Board B remains TX 0.1.16, centered and radio off ([status](../evidence/physical/tx/board-b-post-rxlo-scan-20261129T1824Z.json)).

## Role-reversed RX-LO replication — 2026-11-29 18:37–18:38 UTC

The receiver and source roles were reversed: Board B / COM24 ran rawburst 0.1.1 RX +12 and Board A / COM21 ran the fixed TX 0.1.16 source. The [run receipt](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json) preserve all 14 captures. Every CAP20 count/CRC/hash/integrity and off-state check passed; every bounded source stop and center restore check passed. The preregistered response gate is **FAIL**: minimum coherence 0.99765, group medians nonmonotonic and R²=0.91944 (threshold ≥0.95). This scan was analyzed separately from the first pairing (R²=0.95366); the response did not replicate across receivers. PLL controls and sample rate remain uncalibrated, and source gate state at capture is unobserved. No absolute RF or compliance claim follows.

Both boards were restored with verified images and fresh status-only probes: [Board A RX 0.1.16, AGC restored and radio off](../evidence/physical/rx/board-a-post-rxlo-reversed-20261129T1841Z.json); [Board B TX 0.1.16, centered with shutdown checks passing and radio off](../evidence/physical/tx/board-b-post-rxlo-reversed-20261129T1841Z.json). The original private full-flash backups remain outside the repository.

## TX 0.1.18 gate-window and rawburst RX-LO qualification — 2026-11-29 19:05–19:25 UTC

The TX 0.1.17 admission check failed before CAP20. Its read-only gate query took 4,461 µs; firmware readback reported 6,700 µs remaining, leaving a conservative 2,239 µs at the host reply against the required 2,500 µs. No CAP20 request or payload was produced. The [admission receipt](../evidence/physical/rx/rawburst-rxlo-livegate-probe-20261129T1905Z/admission-failure.json) classifies this as a source-gate admission failure, not an RX failure. Recovery confirmed Board B / COM24 radio off with RX PLL center restore issued and verified; Board A / COM21 reported source completion, shutdown checks and TX PLL center restoration.

TX 0.1.18 adds an explicit one-shot `RAWBURST_WINDOW`: a 30 ms tone-gate pulse with an independent 100 ms SDK gate deadline and a read-only `TX GATE?` query. Startup remains radio-off and the pulse requires explicit operator arm/start. The [target build receipt](../evidence/build/tx-fixed-2412-0.1.18.json) records the 289,728-byte image and SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; the exact image is [dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

The one-shot physical CAP20 probe is **PASS** for finite acquisition, transport integrity and bounded-source shutdown. It captured 2,048 signed complex samples (5,120 bytes; SHA-256 `8B1F4CB50B04588551CC522FEC64EA33D36E024707DA2AF4030DB69AF90EB76A`). Gate readback was active with 27,332 µs at firmware readback and a 23,307 µs conservative lower bound at host reply; query RTT was 4.025 ms, and the CAP20 write followed the reply by 0.0303 ms. Payload transfer completed 596.483 ms after the host request (68.669 kbit/s effective, including capture, framing and host scheduling). The firmware reported the 30 ms window complete, radio off and TX PLL center restoration verified; the receiver ended radio-off with RX center restoration issued. See the [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and [payload](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20). The nominal 40 MS/s is user-supplied, not measured; requested PLL offsets are uncalibrated, and the gate query does not timestamp the internal sample trigger. No absolute RF, sensitivity, bandwidth or compliance claim follows.

The separate 14-capture TX 0.1.18 scan has **PASS** for all CAP20/count/hash/CRC/guard checks, live-gate readback admission, source shutdown, RX off and PLL-center restoration. Its independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json) is **FAIL** only on the preregistered R² criterion: minimum coherence 0.998695 and all seven group medians are monotonic, but R²=0.9490436 is below 0.95. This is a narrow failure of the requested-setting phase-slope fit, not evidence that the bounded source or capture transport failed. Keep this scan separate from earlier pairings: TX/RX PLL requests and the 40 MS/s replay rate remain uncalibrated, so there is no absolute frequency or RF-output result.

A subsequent independent 14-capture run is preserved in [rawburst-rxlo-window-repeat-20261129T1917Z](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json) and its separate [analysis](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json). It is **PASS** against the same requested-setting response gate: two captures per each of seven offsets, minimum coherence 0.9991074, monotonic increasing group medians and R²=0.9874818. This is an independent run result and is not pooled with or used to change the 19:15 **FAIL** (R²=0.9490436). The pass establishes only the preregistered relative sample-domain response in that run; requested PLL units and 40 MS/s replay rate are uncalibrated, and it does not supersede the earlier role-reversed replication failure.

The third independent sweep, [run receipt](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), also passed 14/14 CAP20 transport and recovery checks but **FAILS** the response gate. Its group medians remain strictly monotonic increasing; one TX +6 capture has a sign-inconsistent slope (+0.0006923 cycles/sample versus −0.0003095 in its paired capture), producing R²=0.7417775 despite minimum coherence 0.9940574. The 19:15, 19:17 and 19:21 outcomes remain separate: **FAIL / PASS / FAIL**.

A fourth, opposite-sideband sweep used requested RX −12 with TX −6..+12. Its [preregistration](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-preregistration-20261129T1923Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) preserve 14/14 capture/recovery PASS and response-gate **FAIL**: minimum coherence 0.7800703, nonmonotonic group medians and R²=0.3639067. The near-DC relative +6 group produces a large unstable phase slope in the supplied-rate analysis.

A fifth scan held requested RX +12 and excluded TX +6 so all six TX groups (−12..+3) remained at least nine requested units apart from the receiver setting. The [preregistration](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-preregistration-20261129T1925Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) report 12/12 CAP20 and recovery checks **PASS**, but response-gate **FAIL**: minimum coherence 0.9995202, one inversion between the −9 and −6 group medians, and R²=0.9266436. Excluding the earlier near-DC relative endpoint did not clear the full gate. Across all five scans, results are **FAIL / PASS / FAIL / FAIL / FAIL**. Repeatable controlled-setting source attribution/tuning response remains **INCONCLUSIVE**, although the rawburst acquisition and recovery path pass. Keep all scans separate; do not pool captures or generalize the single passing scan.

## Fixed-TX receiver-offset near-DC spread screen — 2026-11-29 19:35–19:42 UTC

This was a separate receiver comparison, not another source-offset scan. Board A / COM21 held TX 0.1.18 at requested +6 on channel 1; Board B / COM24 ran rawburst 0.1.1 at requested RX +12, 0 and −12, in 12 balanced blocks (12 captures per setting), 2,048 samples each. All 36 CAP20 payloads passed count/hash/integrity and recovery checks; source shutdown and TX-center restoration passed. Each receiver sidecar reports radio-off after capture and the center-restore command state; at RX offset 0, the firmware records no restore command because it was already centered. The RX PLL helper has no hardware readback, so these are command/software checks, not measured physical LO offsets. See the [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run accounting](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) and [per-capture sidecars/raw payloads](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z).

The preregistered symmetric near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control (RX −12) had dominant slope sign in 12/12, MAD 1.8181e−5 cycles/sample and minimum group coherence 0.9942. At relative −6 (RX +12), MAD was 7.6109e−6 (0.4186× far), with zero reversals and greater absolute deviation in 2/12 blocks. At relative +6 (RX 0), MAD was 3.9305e−4 (21.618× far), with four sign reversals and greater deviation in 11/12 blocks. This is an observed one-sided +6 asymmetry in these short, user-rate-conditioned sample records, not symmetric support for a near-DC effect. The 40 MS/s replay rate is supplied, not measured; requested PLL settings are uncalibrated. No frequency calibration, bandwidth, sensitivity, continuous-capture or general receiver qualification follows, and these captures are not pooled with the five prior RX-LO scans.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

This preregistered follow-up tested whether the relative +6 phase-slope spread followed the requested relative setting across common-mode RX/TX requests. Board A / COM21 supplied TX 0.1.18 single 30 ms `RAWBURST_WINDOW` pulses; Board B / COM24 ran rawburst RX 0.1.1. On channel 1 / nominal 2412 MHz, it captured five conditions in 12 balanced blocks (12 captures per condition; 60 total), each 2,048 samples. The [preregistration](../evidence/physical/rx/rawburst-plus6-commonmode-preregistration-20261129T2005Z.json), [run receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json) and [capture sidecars and payloads](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z) retain the ordered data.

All 60 captures passed CAP20 payload/count/hash/recovery checks, source gate admission, and TX shutdown/offset-center restoration; receiver radio-off checks passed. Conservative gate-margin lower bounds at host reply ranged from 22.656 to 23.581 ms, above the required 2.5 ms. RX PLL settings have no hardware readback; capture metadata records requested configuration, not a measured receiver LO. The 40 MS/s replay rate is user-supplied, not measured.

The analysis is **INCONCLUSIVE** for general relative-offset attribution. The preregistered dominant-sign threshold is 11/12. One +18 far control, TX +12 / RX −6, had a positive dominant sign in only 9/12 captures (75%), so the far-control sign screen failed; the other +18 control, TX +6 / RX −12, met it at 11/12. Both requested +6 conditions showed elevated phase-slope MAD against their matched +18 controls: TX +6 / RX 0 was 49.50× with greater absolute deviation in 11/12 blocks; TX +12 / RX +6 was 13.01× with greater deviation in 9/12. The requested −6 condition (TX +6 / RX +12) was ambiguous at 1.11× its matched far control and 6/12 blocks. Minimum lag-one coherence was 0.8885, above the 0.8 eligibility threshold, but it does not override the failed far-control criterion.

Both +6 groups also had median centered relative code RMS around 0.026, compared with about 0.22 for the −6 and +18 groups. This is relative code-domain evidence consistent with weak-record phase-slope instability as a possible confound; it does not establish the cause, RF level, or a receiver capability. PLL units and the supplied sample rate remain uncalibrated, so no frequency-in-Hz or stable receiver-performance claim follows. Keep this experiment separate from the prior five source-offset scans and the 36-capture fixed-TX/RX-offset screen; do not pool their results.

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC — DERIVED-DESCRIPTIVE

The offline [quality analyzer](../tools/analyze_rawburst_commonmode_quality.py), [quality module](../python/sdr8266/rawburst_quality.py) and associated [test module](../tests/test_rawburst_quality.py) revalidated all 60 CAP20 payloads against the capture hash chain and emitted a separate [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json), `DERIVED-DESCRIPTIVE` / `DESCRIPTIVE_ONLY`, chain SHA-256 `A396580513A93E6EBE191B48EF958B1BC9B59C438CB8D8CDF8F262E435536CC0`. It compares lag estimates at 1, 2, 4, 8, 16, 32, 64 and 128 samples plus full-record and four-segment Hann spectra from the same finite records; these are alternate analyses of the same samples, not independent physical measurements.

At lag one, the two requested +6 groups have slope MADs of 3.20e−4 and 4.51e−4 cycles/sample. Their longer-lag median slope estimates collapse toward zero and vary in sign; coherence also degrades at longer lags. By contrast, both +18 controls and the −6 group retain much tighter estimates from lag 8 onward, with median slopes near their lag-one values. The full 2,048-point FFT spacing is 1/2,048 = 0.0004883 cycles/sample, too coarse to resolve the nominal requested +6 offset under the supplied sample-rate/PLL assumptions. Both +6 groups' median non-DC peak is the −1 bin, the same as the −6 group, so the spectrum does not validate phase direction.

A deterministic signed-10-bit clean +6 tone at matched centered RMS 0.02566 has median lag-one absolute error 2.99e−6 cycles/sample and minimum coherence 0.99991. Low code RMS alone therefore does not explain the physical spread under this clean tone-plus-DC model. The fixture isolates estimator/quantizer behavior only; it is not an RF-path model. All physical sample and PLL rates remain uncalibrated, and the scan's receiver attribution remains **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:21–20:40 UTC

The TX 0.1.19 ESP8266 target build passed image-header/checksum validation: 289,824 bytes, SHA-256 `D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`. It uses the pinned ESP8266 platform 4.2.1 / core 3.30102.0, 80 MHz CPU and 4 MiB ESP-12E profile. The [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), tracked [exact image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), [per-image checksum manifest](../dist/tx-0.1.19/SHA256SUMS.txt) and [distribution checksum manifest](../dist/SHA256SUMS.txt) are retained.

Board A / COM21 passed status-only probes before and after the update, reporting TX 0.1.18/radio off then TX 0.1.19/radio off with shutdown checks passing. The post-scan Board A status also reports TX 0.1.19, radio off and shutdown checks passing. See the [pre-update status](../evidence/physical/tx/board-a-pre-tx0119-20261129T2023Z.json), [post-update status](../evidence/physical/tx/board-a-post-tx0119-20261129T2025Z.json) and [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json). These status receipts contain no unique chip identifiers; the status probes themselves do not start custom transmission.

TX 0.1.19 implements `TX GATE?` telemetry for active state, gate readback, current fixed-frame symbol index, remaining symbol time and ASK scale code. The [host capture API](../python/sdr8266/rawburst_capture.py) selects only profile 0's first off/on symbols, checks the expected gate/symbol/ASK code and at least 2.5 ms conservative remaining time after serial-query RTT before CAP20. It issues TX STOP after the receiver's `DATA` header and before UART payload drain, then validates the stop response, capture CRC/END and shutdown/restoration checks. In this scan the stop acknowledgements recorded 5–7 frame bits started. This validates control and bounded acquisition/recovery behavior; it does not timestamp RF cessation.

The preregistered [plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) describe 96 CAP20 captures / 48 pairs: 12 paired off/on observations at each of four requested settings (relative +6 twice, −6 control, and +18 far control). All 96 payload framing/hash checks and source gate/symbol/ASK63 telemetry checks passed; source stops, receiver radio-off state and requested receiver center-restore command checks also passed. RX PLL offset has no hardware readback, so restore evidence is command/firmware-side only; at requested RX offset 0 the receiver was already centered and no restore command was issued. The capture/recovery gate is **PASS** for this bounded finite protocol.

The corrected [analysis receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for the preregistered source-correlation claim. Its primary paired centered-RMS metric required at least 10/12 positive deltas and a positive median at both requested +6 settings. Each +6 setting had only 6/12 positive pairs; the TX +6 / RX 0 median was +0.018392 relative code units, while TX +12 / RX +6 was −0.057946. No +6 source correlation is established. Secondary measures are mixed: the far +18 control had positive DC-magnitude deltas in 10/12 pairs (median +0.039270 relative code units), while −6 had 7/12, TX +12/RX +6 had 6/12 and TX +6/RX 0 had 4/12. That post hoc far-control DC result is not evidence for a +6 response; raw-power deltas are also mixed.

The run supplied 40,000,000 samples/s but did not measure the physical sample rate; requested PLL units are uncalibrated and RX PLL has no hardware readback. Each capture reports 4,472 trigger-to-DONE CPU cycles (55.9 μs at the configured 80 MHz), which is CPU-cycle accounting and not a measured acquisition duration or sample cadence. The recorded mean DATA-header-to-source-finish-callback completion was 259.206 ms (range 257.956–260.238 ms); this includes the full stop/status completion path and is not an RF-off timestamp. Emission may continue during receiver shutdown. The captured acknowledgements only show that 5–7 frame bits had started. Host instrumentation added later now records separate DATA-header-to-STOP-write, TX_STOPPED-ack and full callback-completion times for future runs; it does not retroactively add those event times to these 96-capture receipts.

Accordingly, disposition is **PASS** for the bounded CAP20/capture-integrity/source-stop/recovery protocol, but **INCONCLUSIVE / NOT ESTABLISHED** for source-correlated receiver response. No calibrated RF frequency, amplitude, sensitivity, bandwidth, compliance, or continuous receiver capability is claimed.

## TX 0.1.19 ASK-level rawburst attempt 001 — INCOMPLETE

The [preregistration](../evidence/physical/rx/rawburst-asklevel-preregistration-20261129T2057Z.json) scheduled two read-back ASK levels and two receiver-only controls. Its [physical run receipt](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) records all 24 ASK source captures passing, but all 24 controls timed out before receiver `INFO`; no CAP20 payload was produced for those controls. This is a host control-path failure and an **INCOMPLETE** run, not evidence for or against reception. The source board's initial/final status remained radio-off. No receiver-only ambient sample capture was made.

## TX 0.1.19 ASK-level versus OOK gate-off correlation — 2026-11-29 21:04–21:07 UTC

The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) uses 12 randomized blocks of ASK32, ASK63, and two controlled OOK gate-off states. All 48 finite CAP20 captures passed payload/hash/source-readback/stop/recovery checks. The [run receipt](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-run.json) and its per-capture payloads/sidecars retain the sequence. The independent [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) is **INCONCLUSIVE**: 9 positive, 2 negative and 1 zero ASK32-minus-ASK63 raw-energy deltas; median absolute ASK delta 0.006656 versus 0.046578 for paired OOK gate-off controls (ratio 0.143; required ratio 3.0). No ASK-level association is established. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) reports both ESP8266EX radios off; Board A TX 0.1.19 shutdown checks pass and Board B RX 0.1.1 is centered. PLL and sample-rate calibration, RF output level, sensitivity and bandwidth remain NOT-RUN/INCONCLUSIVE.

## E4 fixed-frame repeatability follow-up — 2026-11-29

Three current three-pair E4 checks all passed finite capture integrity and TX completion/shutdown controls, but each yielded 0/3 active CRC-valid frames. The last trial restored the exact RX 0.1.10 / TX 0.1.16 versions that had passed 3/3 earlier that day, so the result is **INCONCLUSIVE** for repeatability and cannot be attributed to firmware from this non-contemporaneous comparison. See the [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json), [three run receipts and capture artifacts](../evidence/physical/link), [historical 3/3 reference](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), and final [Board A / Board B radio-off status](../evidence/physical/link/board-pair-e4-txrev-control-postrun-20261129T212650Z.json). No calibrated RF property is inferred.

## Direct rawburst CAP20 workbench replay — 2026-11-29

The Windows workbench now opens a finite .cap20 capture directly when the adjacent .cap20.capture.json receipt validates. The reader checks result=PASS, the signed-10-bit A/B encoding and complex convention, normalization, sample count, exact payload length, SHA-256, radio-off post-state, and the explicitly unmeasured sample-rate flag before decoding CAP20. It preserves the original capture receipt for the measurement receipt and diagnostics. A damaged or mismatched capture is rejected before replacing the current replay input.

The workbench labels the supplied 40 MS/s as **assumed** in the spectrum title, frequency axis, and status line. It leaves capture gaps and dropped samples as unknown in the visible status and as null in the machine measurement receipt. CAP20 components remain dimensionless signed-code values (I=A/512, Q=-B/512), not calibrated RF amplitude. The test uses the recorded [Board A CAP20 capture](../evidence/physical/rx/rawburst-board-a-active-01.cap20) and its adjacent receipt; it opens no serial port, plays no audio, and causes no radio activity.

The first layout check exposed a genuine 900×580 footer overflow (909 requested pixels for a 900-pixel window); the redundant filename and longer status text were removed from the footer while the plot title retains the filename and the footer keeps rate basis, sample count, gaps, and drops. See the [initial failure receipt](../evidence/ui/workbench-cap20-replay-20261129T214151Z.json). The corrected [local committed-tree qualification](../evidence/ui/workbench-cap20-replay-committed.json) passes at 1180×760 with a 1164×544 plot and at 900×580 with an 884×364 plot. The initial hosted attempt at commit `adef6ac` failed because the 1024×768 runner clipped the requested 1180×760 window. Commit [`4d6e567`](https://github.com/techrote/SDR8266/commit/4d6e567) made the standard case screen-aware while retaining the 900×580 minimum; the hosted [receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json) passes at 960×700 (944×484 plot) and 900×580 (884×364 plot). Both [push](https://github.com/techrote/SDR8266/actions/runs/46315252565) and [PR](https://github.com/techrote/SDR8266/actions/runs/46315261196) workflow runs pass, including all 337 Windows host tests and ESP8266 firmware builds. The desktop automation helper could not initialize, so screenshot-level visual inspection remains **NOT-RUN**; no screenshot, serial I/O, audio playback, or radio operation was used for these qualifications.

## Randomized three-profile ASK/E4 matrix — 2026-11-29 22:10–22:18 UTC

The preregistered [plan](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) randomized three immutable fixed-frame ASK profiles over three blocks. It retained nine matched source-active/radio-off CAP20 pairs (18 captures total), each 4,096 IQ_EST results with RX fixed RF0/VGA0, `k=11` and E4 decimation 16. All 18 hashes/framing/replays and all nine TX shutdown receipts passed.

Scalar E4 recovered the expected full profile/sequence/payload/CRC on all 9/9 active captures (3/3 per profile); radio-off baselines returned 0/9 exact frames. CF32 magnitude also returned 0/9 exact frames. The independent [hash-rechecking analyzer](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) records PASS for this matrix, while cross-session repetition remains **INCONCLUSIVE** because the preceding same-firmware profile-0 session recorded 0/3. Capture integrity, within-session E4 recovery and across-session repeatability are distinct gates. This does not establish generic complex-I/Q decoding, arbitrary payloads, continuous communication, calibrated carrier/power, sensitivity, spectrum, bandwidth or compliance. Final [Board A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json) and [Board B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json) receipts show both radios off.

## Auxiliary COM12-to-dual-S3 finite snapshot experiment — 2026-11-29 22:59–23:12 UTC

Two counter-ordered sessions used the owner-confirmed extra ESP8266 COM12 as a bounded fixed-frame source and the matching WiDAC snapshot images on COM16 and COM27. Each session produced four 16,380-word snapshots (one source-off baseline and one source-active window on each S3); all eight 65,520-byte payloads passed CRC, tail-canary, register-restore and transfer checks. Both explicit COM12 profile-0 frames ended with frame-complete shutdown readbacks, and later read-only probes confirmed both S3s returned to radio-uninitialized startup. See the [first receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [reverse-order receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json) and hash-checking [counter-order analysis](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json).

All four active/baseline code-RMS ratios were positive: 3.618× and 87.939× on COM16, 1.845× and 75.568× on COM27. Source-off baseline RMS moved 8.76× and 10.68× across sessions. With only one snapshot per condition per session, this is **INCONCLUSIVE** for source attribution and no frame decode was attempted. Native code magnitude is uncalibrated; the 16 MS/s setting is nominal and the capture is a finite snapshot, not a continuous stream. No calibrated frequency, power, spectrum, sensitivity, bandwidth, EIRP or compliance claim is made. The capture implementation and concise hardware record are in the [additional-specimen journal](../research/additional-specimens-20261129.md).

## Independent rawburst high-count cadence repeat — 2026-11-30 01:16 UTC

The preregistered repeat used a new randomized schedule seed and preserved the
same receiver, source, firmware, settings and thresholds as the initial
0.1.3 high-count run. All 25 captures and 25 TX_STOPPED checks passed. The
hash-verifying analyzer passed over 51 run artifacts and reproduced the exact
same 2.00390625 CCOUNT cycles/requested-word slope, R²=0.9999631, and per-count
medians. The conditional nominal source margin through observed DONE was at
least 21.664 ms, but direct gate readback at the acquisition instant and
host/USB queue delay are unavailable. Absolute RF acquisition sample rate is
still **INCONCLUSIVE**. See the [preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json),
[run and captures](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json)
and [postflight status](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

## Independent ESP8266 receiver-unit cadence replication — 2026-11-30

The third ESP8266, Board C / COM12, independently reproduced the focused
rawburst 0.1.3 finite CAP20 counter slope against the same Board B / COM24 TX
0.1.18 source. All 25 captures and all 25 TX stop checks passed. The analyzer
verified 51 run artifacts and reports slope 2.00390625 CCOUNT cycles/requested
word, R² 0.9999631, and zero variation in per-block slopes. A radio-off
101-query calibration measured Board C CCOUNT at 80.001892 MHz, about 6 ppm
above Board A. These results strengthen board-to-board reproducibility of the
finite control/capture path; they still do not measure RF sample cadence.

- [Preregistered Board C method](../evidence/physical/rx/rawburst-cadence-board-c-independent-preregistration-20261130.json)
- [Raw captures and hash manifest](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z)
- [Analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
- [Board C CCOUNT calibration](../evidence/physical/rx/board-c-rawburst-ccount-calibration-20261130T0144Z.json)
- [Board C restoration/postflight](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json)

## Matched rawburst 80/160 MHz clock scaling — 2026-11-30

Board A and Board C each repeated the same randomized finite CAP20 scan at
160 MHz against Board B's bounded 30 ms source. Both 25-capture runs passed
all integrity/radio-off checks and all 25 source stop checks. Their slope was
4.0078125 CCOUNT cycles/requested word, twice the same-board 80 MHz slope of
2.00390625. Separate radio-off CCOUNT calibrations put both 160/80 normalized
wall-time ratios at approximately 1.0000; the preregistered wall-clock cadence
gate passed on both units. This measures finite first-observed-DONE timing,
not the undocumented RF ADC/sample clock. Absolute RF sample rate remains
**INCONCLUSIVE**.

- [Board A preregistration](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-preregistration-20261130.json)
- [Board A captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z)
- [Board A normalized comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
- [Board C preregistration](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-preregistration-20261130.json)
- [Board C captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z)
- [Board C normalized comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json)
- [160 MHz firmware image and build receipt](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin)
- [Board A restored / Board C retained status](../evidence/physical/rx/board-a-post-restore-rawburst013-20261130T0227Z.json), [Board C status](../evidence/physical/rx/board-c-rawburst160-postflight-20261130T0221Z.json)

## Auxiliary ESP32-S3 receive and transport exploration — 2026-11-30

COM16 and COM27 independently ran the bounded receive-only ESP-SDR adaptation.
Both were returned to the known WiDAC app and verified radio-uninitialized.
Finite CAP20 and sparse-spectrum acquisition worked; gap-free host IQS was
measured at 8-bit complex / 125 ksample/s on both boards (~244 kB/s payload).
At 250 ksample/s the stream had sample-index gaps, and 2–8 Mbaud virtual-COM
settings did not raise the framed throughput ceiling. No calibrated stimulus
was available; absolute RF response remains NOT-RUN.

- [Specimen research journal](../research/esp32s3-sdr-rabbit-holes-20261130.md)
- [Safe receive specimen, pinned source patch and reproduction instructions](../specimens/s3-rabbit-hole/README.md)
- [COM16 capture and stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json)
- [COM16 gap-free 8-bit / 125 ksample/s receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/rate-sweep/com16-iqs-baud2000000-experiment.json)
- [COM27 independent stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27/com27-iqs-baud2000000-experiment.json)
- [COM16 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16-post-restoration-status.json) · [COM27 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-post-restoration-status.json)

## Cross-family S3 CAP20 admission attempt — 2026-11-30

The preregistered COM16 receiver / COM24 ESP8266-source experiment was
**ABORTED BEFORE TX**. Its single source-off CAP20 passed framing and CRC for
4,096 complex pairs (10,240 bytes; device-reported capture time 264 µs), but
host command-to-`RXACTIVE` latency was 59.9897 ms against the 20 ms admission
limit. This exceeded the fixed source's 30 ms window, so there were zero
source-on transmissions and zero paired trials. This is not an RF comparison;
source correlation, sensitivity, and relative RF response remain **NOT-RUN**.

Recovery passed: COM24 reports radio off and `TG 0 0 0 0`; COM16 was restored
app-only to the owner-held WiDAC image and reports radio uninitialized/off.
One earlier host setup attempt exited before sending a receiver command and is
not counted as a physical trial. The [final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off trial receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
[raw CAP20 payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin),
and [operator summary](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/result.md)
preserve the gate failure and safe-off checks. Next work is a no-RF latency
investigation of receiver initialization/admission; retain the 20 ms gate and
do not interpret a source-on result until a new preregistered plan can satisfy it.

## Cross-family S3 IQS source-off duration validation — 2026-11-30

The new continuous-IQS candidate passed its required 2.5 s source-off physical
check on COM16. The S3 returned 611 valid IQS1 frames containing 312,561
complex pairs over 2,500,496 device-reported microseconds; CRC, sequence,
sample-index, gap/drop flags, device drops, and abandoned work were all zero.
The host received 625,122 payload bytes at about 245.0 kB/s and 642,230 framed
bytes at about 251.7 kB/s. Radio-off teardown passed. COM24 was positively
identified as the existing ESP8266EX TX 0.1.18 unit and read back radio/gate
off before and after the receiver run; no TX occurred.

COM16 was temporarily flashed with the reviewed safe-RX application only at
`0x10000`, then restored app-only to the owner WiDAC image. Both esptool
`--verify` operations passed; final read-only METAL status reports the recorded
WiDAC source/SDK and an uninitialized, radio-off state. This closes only the
source-off duration/continuity prerequisite. It does not establish a source
response, calibrated RF level, receiver sensitivity, frequency accuracy,
bandwidth, or compliance. The five-pair source-on pilot remains **NOT-RUN**.
At the time of this source-off validation, the pilot had not run. The later
V3 source-on attempt and its INCONCLUSIVE timing analysis are recorded in the
dedicated section below; this historical paragraph is not the current state.
The exact pilot runner has now passed a second receiver-only physical smoke
(611 frames, 312,560 pairs, zero loss) after its first invocation safely
rejected a boot-console prefix before RX; the bounded startup drain fixes that
framing case. See the
[runner-smoke receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke-2/receiver-only-smoke-receipt.json)
and preserved
[preflight failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke/run-receipt.json).

- [Source-off receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/source-off-iqs-2500ms-receipt.json)
- [Raw IQS stream](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-8b_125ksps_baud2000000.iqs)
- [Parsed run result](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-baud2000000-experiment.json)
- [Pilot design and remaining gates](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/design.md)

## Cross-family S3 IQS bounded source pilot — 2026-11-30

After the 4.5 s source-off gate and full mock rehearsal passed, COM16 completed
one preregistered five-pair capture alongside five bounded 30 ms source events
from COM24's fixed low-power channel-1 profile. Every start, automatic stop,
operator stop, gate-off readback, and final radio-off check passed. The
concurrent 4.5 s IQS stream contained 1,099 frames and 562,591 complex pairs,
with zero CRC/sequence/index/flag/drop errors. COM16 was restored app-only to
the owner WiDAC image; COM24 ended radio/gate off.

The experiment's formal source-attribution result is **INCONCLUSIVE**. The
registered per-frame host-time mapping assigned intervals that overlap: 818 of
1,098 COM16 host completion gaps were shorter than a nominal next-frame sample
span, and six of ten selected condition windows contained 32.768 ms of nominal
samples inside 30 ms. A constant lag cannot fix that. The +19.34 dB host-time
arithmetic is retained as diagnostic only. Two post-hoc contiguous
sample-index origin mappings give different, non-confirmatory sensitivities;
neither changes the disposition or authorizes a V3 retry.

- [V3 result, both timing sensitivities, and next-design rationale](../research/cross-family-iqs-source-on-20261130.md)
- [Authoritative V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json)
- [Corrected canonical V3 analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3.json)
- [V3 preregistration and final disposition](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v3.json)
- [V4 sample-index preregistration draft](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json) · [origin rationale](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-rationale.md)
- [COM27 independent receive-only timing replication](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md)

## ESP8266 archived IQ_EST cadence follow-up — 2026-11-30

An offline parser applied CCOUNT-unwrapped interval analysis to a preserved
Board A receive capture. It validated 4,096 records over 64 frames with no CRC
or sequence errors. Median cadence was 8,541 CCOUNT cycles (9,366.585
estimator results/s at the firmware-reported 80 MHz CPU clock); 4,063 of 4,095
intervals equaled that median, while two exceeded the ±10% screen. One occurs
after record 255, coinciding with the 256-record watchdog service point. That
is a plausible timing cause, not a proven mechanism or an RF-sample-loss
finding. The physical receiver result remains a finite estimator cadence, not
a calibrated ADC rate.

- [Analysis note](../research/esp8266-rx-cadence-analysis-20261130.md)
- [Hash-linked offline receipt](../evidence/offline/esp8266-rx-cadence-board-a-archive-20261128.json)
- [Analyzer and parser](../tools/analyze_rx_cadence.py) · [library implementation](../python/sdr8266/rxcadence.py)

## Hybrid RP2040/ESP8285 and COM12 specimen — 2026-11-30

Read-only discovery positively matched the counterfeit Pico W RP2040 to the
private FNR-002 Board A identity. The owner then performed the runbook's
dual-button USB reconnect. A guarded RAM-only UART bridge identified the live
ESP8285N08 ROM as the matching private specimen and read its 1 MiB flash ID;
it issued no flash-read/write or RF command. The RP2040 was subsequently
returned to BOOTSEL and the bridge unloaded; no RP flash write occurred. The
ESP8285 ROM was positively confirmed immediately before the RP-only return to
BOOTSEL, but its state after that endpoint disappeared is unverified. See the
[specimen journal](../research/hybrid-rp2040-esp8285n08-20261130.md), the
[sanitized receipt](../evidence/physical/auxiliary/hybrid-rp2040-esp8285n08-com12-readonly-20261130.json).

## S3 IQS host-timing source audit — 2026-11-30

Pinned ESP-SDR source inspection explains why `host_complete_ns` cannot serve
as the frame sample clock, distinguishes whole-frame software queueing from
peripheral FIFO acceptance, and scopes the next receive-only instrumentation
needed to localize delivery stalls. This is source-derived analysis, not a new
physical measurement; it does not change the cross-family V3 INCONCLUSIVE
disposition. See the [audit and source references](../research/s3-iqs-host-timing-path-20261130.md)
and the separate [bounded receive-only telemetry design](../research/s3-iqs-transport-telemetry-design-20261130.md).

## S3 IQS telemetry build and frozen V4 mock rehearsal — 2026-11-30

The opt-in `S3_IQS_TELEMETRY` diagnostic image was built against the pinned
ESP-SDR/ESP-DSP sources and local ESP-IDF 5.5.5 compatibility toolchain. The
image is 664,000 bytes, SHA-256
`257EABD409540C3EEF2340121D897899517C1410A1E15BCF12157ED887434416`; 13
parser/receipt tests pass. The telemetry-enabled image was then run on COM27
but failed before IQS acquisition: `ERR rx_init stage=2 code=257`, mapped to
`esp_wifi_init` / `ESP_ERR_NO_MEM` (`0x101`) by the pinned local ESP-IDF
headers. No IQS frame or telemetry block was sent. A fresh SAFEINFO probe
reported radio off, and a separate telemetry-disabled run on COM27 then
captured 4.5 s of 8-bit complex IQS at nominal 125 ksample/s: 1,099 frames,
562,593 complex pairs, zero CRC/sequence/sample-index gaps or drop flags,
zero device drops, and 248.8 kB/s host payload goodput. Its [experiment
receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json)
and [raw IQS](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-8b_125ksps_baud2000000.iqs)
are retained. The [telemetry failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json)
records the error; added telemetry memory pressure is implicated but the
exact allocator failure was not instrumented. The probes-disabled candidate is
662,000 bytes (SHA-256
`F0F7605CD1BD533C31F2A6E684C526DDDA891C60C31BF1EF26E6CD7CECE926C2`) and is
not byte-identical to the frozen safe-RX image at 661,968 bytes (first
differing offset 113). The 32-byte length difference does not mean only 32
bytes differ. The original safe-RX artifact and build receipt pinned by V4
remain unchanged. See the [diagnostic build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-build-receipt.json),
[image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-0.1.0.bin),
[disabled-candidate receipt](../specimens/s3-rabbit-hole/artifacts/safe-rx-disabled-candidate-build-receipt.json),
and [parser/receipt tests](../tests/test_s3_iqs_telemetry.py).

The V4 plan is frozen, not executed, and remains source-on gated. Its
preregistration SHA-256 is
`DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`; its
schema-v3 offline mock rehearsal passed with SHA-256
`DFEA54B0D8D599A079C5E925BB2953E376624CD217CA780864D8395B39C0117E`.
Forty focused tests pass. The active-disconnect deadline, reconnect and
verified-off path is source-backed but simulated in the mock. A physical V4
attempt was **BLOCKED before opening either port** because COM16 was absent.
No randomization or run lock was created, and the runner wrote zero source
START commands. A later read-only COM24 TX status probe verified its radio off.
See the [execution gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json),
[COM24 status recheck](../evidence/physical/auxiliary/esp8266-com12-matched-rawburst-015-source-off-20261130/preflight-recheck-com24.json),
[frozen plan](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json)
and [mock rehearsal](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).
The plan remains source-on gated until COM16 is present; these results do not
change V3's **INCONCLUSIVE** disposition or authorize a V3 retry.

## COM27 reduced-buffer telemetry retry — 2026-11-30 10:50 UTC

The app-only 1,200-record telemetry image (SHA-256
`3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`)
passed COM27 Wi-Fi initialization: the bounded command received
`RXACTIVE bounded`. It then returned an IQSEND terminal before any IQS frame;
the raw `.iqs` artifact is zero bytes. The host error contained a six-byte
`IQTELE` prefix and following `RR` line. Together these match the firmware's
`IQTELERR` fallback, but the terminal bytes were not retained as a raw
transcript and the parsed IQSEND status/detail was not saved. The physical
attempt therefore **FAILS** to produce I/Q or telemetry, while the precise
post-initialization failure remains unknown. Low internal memory during IQS
buffer/FIR setup is a source-informed hypothesis, not a measured cause.

The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json)
links the candidate image, empty capture, 1,620-byte host read trace and a
post-failure SAFEINFO result showing radio off, Wi-Fi uninitialized and RX not
ready. COM27 was restored with a verified app-only write to the known WiDAC
image; its subsequent [metal status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-post-restore-metal-status-20261130T1051Z.json)
confirms the expected image and radio-off state. The command was receive-only;
no transmission occurred.

The host runner now records a device failure report and verifies the idle
reply before exiting on this protocol error. The IQTEL2 candidate removes the
per-record sequence field, reconstructing sequence from accepted enqueue
counts and reducing the 1,200-record block from 19,336 to 14,536 bytes. It
built against ESP-IDF 5.5.5 as a 663,968-byte image, SHA-256
`4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`; see
the [build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json)
and [app image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-v2-0.1.0.bin).
On COM27 this v2 image passed radio initialization, then failed before capture
at `ring_capture_run` FIR setup: device status 1 / detail 4, zero units/pairs,
zero elapsed time, and no I/Q or telemetry block. This maps to the explicit
`fir_setup(d)` failure branch in the pinned source. The host preserved the
device report, exact `IQTELERR\n` bytes, `RXIDLE` teardown and SAFEINFO radio-off
check in the [host failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqs-telemetry-host-failure.json).
The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json)
links its build, flash, capture, trace and recovery evidence. COM27 was restored
app-only to the known WiDAC image and its radio-off state was reverified
([restore status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-v2-post-restore-metal-status-20261130T1118Z.json)).
The earlier 1,536-record `ESP_ERR_NO_MEM` result, v1 early IQS failure, v2 FIR
setup failure, and telemetry-disabled 4.5-second capture remain separate
observations.

## COM12 ESP8266 source-off CAP20 transport check — 2026-11-30

COM12 / Board C passed identity and radio-off preflight as ESP8266EX rawburst
0.1.4, 4 MiB, 160 MHz, map-safe. Three channel-1, 2,048-word source-off
captures at 115,200 baud passed payload CRC, exact changed-word count,
outside/guard checks, and firmware plus post-capture radio-off status. Median
request-to-payload effective goodput was 71.949 kbit/s, including receiver
capture, framing, UART delivery, and host scheduling; it is not pure UART
goodput. No source/RF stimulus was commanded and captured sample content was
not analyzed. See the [run summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json),
[preflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/preflight.json),
[postflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/postflight.json),
[three payloads and capture receipts](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/),
and [specimen note](../research/auxiliary-esp8266-com12-20261130.md).

## COM12 rawburst 0.1.5 / 460800-baud controlled-source transport — 2026-11-30

COM12 / Board C ran rawburst 0.1.5 at 460800 baud, 8N1, for three sequential
2,048-word CAP20 captures. COM24 supplied the controlled 30 ms channel-1 /
2412 MHz TX pulse for each capture. All payload CRC/count/guard/radio-off gates
passed, and all three per-capture TX-stop receipts report the COM24 transmitter
radio off with gate, PBUS, manual mode, Wi-Fi and TX-clock shutdown checks
passing. The COM24 preflight and postflight status receipts also pass. The
requested analog TX setting is firmware state, not a measured RF power.

The [analysis receipt](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json)
revalidates all three 5,120-byte payload SHA-256 values and reports 232.8077–
233.7085 ms request-to-payload completion (median 233.6515 ms) and 175.2611–
175.9392 kbit/s effective payload rate (median 175.3038 kbit/s). These timing
values include target capture, framing, UART transfer and host scheduling;
they are not pure UART goodput. Compared with the earlier 0.1.4/115200
source-off group's 71.9491 kbit/s median, the 2.4365× ratio is descriptive
only because firmware and source conditions differ. The raw payloads were
hash-checked only; no IQ decoding, signal-content interpretation or RF-response
inference was performed. The [firmware build receipt](../evidence/build/rx-rawburst-460800-0.1.5.json)
records a 284,288-byte image, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; its
[linked SRAM map qualification](../evidence/build/rawburst-memory-map-460800baud-20261130.json)
passes. See the [full COM12 specimen note](../research/auxiliary-esp8266-com12-20261130.md)
and [capture/source evidence folder](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

## COM12 matched rawburst 0.1.5 source-off baud comparison — 2026-11-30

The positively reidentified COM12 / Board C (ESP8266EX, CH340, 4 MiB flash,
26 MHz crystal) completed six 2,048-word CAP20 captures on channel 1 in the
preregistered 115200→460800 / 460800→115200 / 115200→460800 order. Both
profiles used rawburst 0.1.5, 160 MHz CPU, 8N1 and no host-controlled source;
all payload CRC/count/guard checks and post-capture radio-off checks passed.

At 115200 baud, request-to-payload completion was 569.3094–569.6020 ms
(median 569.4525 ms) and effective payload delivery was 71.9099–71.9468 kbit/s
(median 71.9287 kbit/s). At 460800 baud, completion was 232.8751–232.9961 ms
(median 232.9957 ms) and effective payload delivery was 175.7969–175.8883
kbit/s (median 175.7972 kbit/s). The matched median ratio is 2.4440×. Timing
includes target capture, framing, UART delivery and host scheduling, not only
UART transfer. The 40 MHz sample-rate field is supplied metadata, not a
measurement. CAP20 payloads were hash/CRC checked but not unpacked or
interpreted; ambient RF was not characterized.

The two exact firmware image hashes, upload verification and final COM12 state
are recorded in the [installation receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/installation-receipt.json).
The six capture receipt hashes are bound by the [run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json)
and revalidated by the [analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json).
COM12 finished on the 460800-baud rawburst 0.1.5 profile with radio off.

## COM12 rawburst sample-content phase-slope screen — 2026-11-30

Board C / COM12 was identified as ESP8266EX / 4 MiB, rawburst 0.1.5,
160 MHz, 460800 baud 8N1, radio off. Board B / COM24 was TX 0.1.18,
centered, radio off. Board A / COM21 was not opened. The frozen
[preregistration](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-com12-phase-slope-20261130T1039Z.json)
specified receiver PLL request +12 and the same seven TX offsets, two repeats
per setting, and analysis thresholds as the earlier COM21 screen. The
historical comparator is identified more precisely in the separate
[preregistration erratum](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-erratum-20261130T1048Z.json):
it used RX 0.1.1 / 80 MHz and TX 0.1.16, while this run used RX 0.1.5 /
160 MHz / 460800 baud and TX 0.1.18. The plans and source profiles are not
fully matched.

All fourteen 2,048-sample CAP20 captures passed count, CRC, SHA-256, guard,
overrun/unwritten and receiver radio-off checks. Every 30 ms source pulse
passed the live gate query, stop, TX center-restore and shutdown checks. The
predeclared phase-slope gate **PASSes**: minimum lag-one coherence 0.99636,
strictly increasing group medians and R² 0.95485 against a 0.95 threshold.
This is one independent Board C pairing result, not calibrated RF frequency
or a cross-session repeatability claim.

The [capture run](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-run.json),
[hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json),
[COM12 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com12.json)
and [COM24 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com24.json)
are retained with all raw records. The first analysis invocation rejected
version 0.1.5 before reading sample data; the
[pre-analysis amendment](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/analysis-compatibility-amendment-20261130T104216Z.json)
records the identity-allowlist-only change. The decoder, numeric estimator
and gates were unchanged. Requested PLL values and 40 MS/s remain uncalibrated;
the result says nothing about absolute RF frequency, power, sensitivity,
bandwidth or compliance. See the [COM12 research journal](../research/auxiliary-esp8266-com12-20261130.md)
and [RX physical report](RX-PHYSICAL-TEST.md).

## Continuation close and PSRAM gate — 2026-11-30

The repository's offline `unittest` suite completed **470/470 PASS** on
Windows/Python 3.13.16. The targeted compile check and `git diff --check` also
passed. `pytest` is not installed in the active environment; it was not added.
The v2 app image SHA-256 matches its build receipt. The machine-readable check
is [host-suite-handover-20261130.json](../evidence/offline/host-suite-handover-20261130.json).

The specimen inventory is three ESP8266 boards, two ESP32-S3 boards and one
RP2040/Pico clone with an ESP8285N08. The COM27 IQTEL2 receiver experiment ended
at FIR setup with status 1/detail 4 before acquisition; the exact response and
successful radio-off restoration are recorded above. A dynamic PSRAM-only
telemetry allocation remains unbuilt. The prior octal-mode PSRAM candidate
failed the fixed linker guard, and the supplied S3's PSRAM bus mode and usable
capacity have not been established. Do not treat this candidate as qualified;
the staged next steps and stop point are in the
[campaign handover](../research/continuation-handover-20261130.md).

## S3 hybrid-queue pump-timing crossover — 2026-11-30

An eight-capture crossover on enrolled S3-B / COM27 compared r6 IQTEL2
without added timing samples against r8 IQTEL3 timing, using the same 32 KiB
hybrid queue, 4.5 s receive-only configuration and native USB Serial/JTAG
transport. All captures passed with zero frame drops, CRC errors, sequence
gaps and sample-index gaps. Median framed goodput was 252,236 B/s for r6 and
251,995 B/s for r8; median queue high-water was 16,874 and 18,046 bytes. Added
timing sampling reduced median nonempty pump calls by 13.96% while goodput
changed by -0.095%. The measured first-failed-attempt-to-next-accepted-write
interval includes time between pump calls and is not a continuous peripheral
FIFO-full duration. This is finite, single-board evidence, not a general
overhead or reliability qualification.

The exact r8 image is [esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin](../specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin),
SHA-256 `2CDB4F93A133F8EB1922F704F8ADDE3957959526AB5DC3CAFDE19ADAEC1EED42`;
its [build receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r8.json)
and [source patch](../specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r8.patch)
bind the source and toolchain identities. The [analysis](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json)
rehashes capture and telemetry artifacts, verifies compressed and decompressed
host-read traces, and validates app-only flash and final restore receipts.
S3-B was restored to the IQTEL2 baseline
(`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`) with
radio-off verification; S3-A remained on baseline. The first r7 candidate was
rejected before RX because its spool `CAPS` reply omitted the timing feature;
see the [preflight abort receipt](../evidence/physical/auxiliary/s3-txq-timing-20261130/r7-preflight-abort.json).
No transmission occurred.

## S3 spool-shaped PSRAM copy crossover — 2026-11-30

On S3-B / COM27, a radio-disabled ESP-IDF 5.5.5 / pinned commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f` benchmark copied the 1,156,004-byte
spool shape from internal RAM to quad PSRAM. Firmware 0.2.0 completed 12
balanced CPU-frame versus eight-frame staged AHB-GDMA trials each. Every trial
passed full content comparison, CRC32 `76505282`, guard and radio-state checks.
Median serialized copy time/rate was 148,159 us / 7.802 MB/s for CPU frame
copies and 91,013 us / 12.702 MB/s for the staged 8,416-byte DMA path (1.63x).
This is a single-board memory-copy result, not live receiver timing or proof
that DMA should be integrated into capture.

The separate per-frame no-burst AHB-GDMA mode passed one full copy at 6.670
MB/s, then timed out on the second full-spool copy. It ran with only that DMA
handle installed, so the failure does not require a second handle or mode
transition. An earlier diagnostic image accepted a request but observed no
application completion callback or semaphore signal within five seconds; the
application callback counter was unchanged, semaphore-give failures were zero,
and raw GDMA EOF/descriptor status was not available. The zero-based operation
index was 657 (the 658th transfer), and callback/semaphore counters are in the
[attempt 04 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt04/copy-benchmark.json).
The firmware reset before releasing potentially DMA-owned memory. All four
candidate attempts have passing app-only restoration receipts, and S3-B ended
on the qualified IQTEL2 baseline with radio off.

The exact 0.2.0 image is [here](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.2.0.bin),
191,312 bytes, SHA-256
`12706C60A3051C20F896EE075D221F2E1EB3D7A437A34CE8C03E9A0A9DB5C421`;
the [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.2.0.json)
binds the source and configuration. Full run data and images are in the
[CPU/batch evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-cpu-batch/)
and [per-frame repeat directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat/).
The earlier three-path attempts, zero-trial parser failures and all restore
receipts remain in the [experiment evidence collection](../evidence/physical/auxiliary/).
The v0.3 isolated repeat passed the first copy at 6.636 MB/s and again timed out
on trial 1 at zero-based operation index 657 (658th transfer), destination
offset 691,164, length 1,052 bytes. Application callback count was 1,756, exactly
the 1,099 callbacks from trial 0 plus 657 from trial 1; semaphore-give failures
were zero. This reproduces attempt 04's same second-spool offset in the isolated
mode. The result identifies a missing application callback, but raw GDMA
EOF/descriptor status remains unknown. Exact v0.3 image, build receipt and
[physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat-v0.3/) are retained.
At the v0.3 checkpoint, the repository host suite completed 537/537 tests and
the focused copybench suite passed 11/11 tests; the v0.3 firmware built with
the pinned ESP-IDF 5.5.5 toolchain.

The v0.4 factor-5 and v0.5 factor-7 destination permutations both passed the
first sequential spool and timed out on the second spool using the same handle.
The former destination slot 657 was reached and passed under factor 5; the
timeouts then occurred at operations 649 and 643, on different destination
slots. Internal free/largest heap samples stayed flat at 295,784 / 245,760 B
after the initial 184-byte change. This weakens fixed-address and monotonic
heap-loss explanations. See the [v0.4 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.4/copy-benchmark.json)
and [v0.5 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.5/copy-benchmark.json).

The v0.6 handle-reinstall experiment then passed both full sequential copies,
at 6.625310 and 6.627703 MB/s, with CRC32 `76505282`, guards and radio-off
checks passing. Uninstalling/reinstalling the no-burst handle between spools
took 424 us; S3-B was restored app-only to IQTEL2 with radio-off verification.
The 193,360-byte image SHA-256 is
`98B658C1B063AD9FE0CC3D0F704465CC388F31780BDBF5CDAFEDE2D407CB8AA6`; the
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.6.0.json)
and [physical evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
retain the executable image, trials and restore receipt. A pass following
reinstallation is consistent with handle-lifetime or transaction-state
involvement, but does not establish cause because the run lacks an
unchanged-handle control and the public wrapper hides raw GDMA status.
Pinned-IDF source review found per-operation descriptor/stash replacement and
an RX EOF wrapper that discards flags and registers no descriptor-error/TX
callbacks. A backlog-2 two-spool test is the next discriminator; a direct
GDMA or instrumented-IDF probe is needed to observe raw event status.

The v0.7 four-spool backlog-2 diagnostic did not complete all four spools. Its
first sequential spool passed all content/CRC/guard checks at 6.648592 MB/s
with 1,099 callbacks. The second spool timed out at local operation 657,
source offset 17,884 and destination offset 691,164, after 1,756 cumulative
callbacks; semaphore-give failures were zero. The pinned driver rotates two
transaction objects for serialized `backlog=2` operation, so each had completed
878 transfers when this timeout occurred. This weakens a strict
per-transaction threshold near 1,750 and favors shared-handle/channel or global
age/phase effects, but does not identify raw GDMA status or prove the mechanism.
Internal free memory was 295,904 B after install, settled at 295,536 B after
the first 128 operations, then stayed flat; largest free block remained
245,760 B. The [193,648-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.7.0.bin)
has SHA-256 `DAA7E999FE42A47FF308B77F2090DA97CFCA63FBED22CE8FFE575F6FAB30A69A`;
the [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.7.0.json)
and [physical run directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/)
retain candidate flash identity, the raw timeout and the passing IQTEL2 restore.
S3-B ended radio-off on the qualified IQTEL2 baseline.

After the v0.7 host callback accounting changes, the repository host suite
passed 544/544 tests and the focused copybench suite passed 18/18 tests on the
checked-in Windows `.venv`; Python compilation, firmware build and
`git diff --check` also passed.

The next discriminator requires visibility below `esp_async_memcpy`: count RX
normal/abnormal EOF, RX descriptor error, TX EOF/descriptor error, `gdma_start`
results and driver state transitions in a reproducible pinned-IDF copy or
direct-GDMA diagnostic. The public wrapper does not expose those events.

## Randomized-matrix E4 repeated-shape diagnostic — 2026-12-03

The offline [RECEIVER-INFERENCE-002 result](../research/receiver-inference-002/RESULTS.md#e4-randomized-matrix-repeat-shape-diagnostic--2026-12-03) uses leave-one-block-out profile templates and header-only alignment on nine active/off pairs. Own-profile active shape scores beat matched-off in 9/9 folds and wrong-profile templates in 8/9; the best-header search also accepted 2/9 off fits. The [frozen method](../research/receiver-inference-002/E4-REPEAT-SHAPE-METHOD.md), [source-linked receipt](../research/receiver-inference-002/e4-repeat-shape-receipt.json) and independent Python oracle retain the descriptive result. No physical operation occurred.

## RECEIVER-INFERENCE-002 prospective E4 physical holdout — 2026-12-03

The frozen 36-row Board-A/left receiver, Board-B source holdout completed once. Integrity and hash-bound source-state checks PASS; the expected frame plus CRC appears in 9/18 active captures and 0/18 off controls. The preregistered profile-shape gate PASSes narrowly in this single session (720 assignments: active-specificity p=0.04028, active-minus-off p=0.04722); source-state association is p=0.000125 over 8,000 assignments. These are separate sample-domain gates, not calibrated power, sample rate, generic I/Q, or cross-session replication. The date-like plan seed has no separate random-draw receipt, so the reported p-values are nominal conditional on the registered assignment model, not independently verified exact design-based probabilities; see the [retrospective qualification](../research/receiver-inference-002/RESULTS.md#retrospective-randomization-provenance-qualification). Original A/B application images were restored and read back, C remained unflashed, and all three radios were verified off.

The original [finalized manifest](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json), separate [replay adapter manifest](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json), [Node report](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json), [Python oracle report](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-python-oracle.json), [invocation receipt](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json), and [completed restoration receipt](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/restore/completed-session.json) preserve the result. The compatibility adapter verifies the original manifest and all 36 hash-bound source-state receipts, then adds only duplicated phase/alias fields expected by both pinned readers to a derived copy. The original manifest remains unchanged, and the invocation receipt binds the original and derived inputs, source/tools and both reports.

The transient incomplete capture accumulator embeds a startup INFO transcript with an unnecessary per-chip identifier. The original remains local and is excluded from Git. Its [byte-preserving redacted mirror](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.incomplete.redacted.json) and [redaction ledger](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.source-redaction.json) are committed; the ledger links the original hash to the mirror after replacing exactly one `chip_id` value, with all other bytes unchanged. The replay verifies the finalized manifest's row-level raw, metadata, capture-sidecar, binding and source-state evidence without opening the original accumulator.

Geometry was fixed at 31 cm antenna-centre spacing and 29 cm board-edge gap; all traces were aligned and boards faced down. The steel rail was approximately 20 cm below. The close parallel cable supplying about 2 A remained an unmeasured covariate; clearance, parallel length and current spectrum were not measured. A follow-up Board-C/right-side replication is recommended, but it requires an explicit role-aware controller/provisioner path and can test only the combined board-and-path condition.

The source-bound [post-hoc profile/block decomposition](../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json) reports profile recovery of 3/6, 1/6, and 5/6, with all six profile-1 active margins below zero. Omitting block 5 or 6 makes the overall active margin negative. This is marked **POST_HOC_DESCRIPTIVE_ONLY**: it adds no p-values, changes no frozen gate, and shows the narrow one-session PASS is block-sensitive. The offline [replay tool](../tools/e4_holdout_descriptive_decomposition.py) checks the invocation-bound Node report hash before calculating these summaries.

The separate Board-C/right-side replication remains a draft. Offline plan and
provision/restore-decision code ([plan module](../python/sdr8266/e4_board_c_v2_plan.py),
[decision module](../python/sdr8266/e4_board_c_v2_provision.py),
[CLI](../tools/sdr8266.py), focused tests, and the independent schedule oracle)
bind the exact draft hash, role/profile map, schedule, local firmware images,
ports and caller-supplied radio-off runtime profiles. They have no serial,
flash, or RF path and do not constitute a physical preparation or restoration
receipt. The physical controller, capture, finalizer, and independent physical
receipt replay are still unimplemented. The draft now also specifies the
aligned E4/CF32 secondary metric described in the result below; the Board-A
value remains post-hoc discovery only.

### E4/CF32 aligned-energy association — exploratory post-hoc replay

The hash-bound [receipt](../research/receiver-inference-002/e4-iq-energy-coupling-receipt.json)
and [method](../research/receiver-inference-002/E4-IQ-ALIGNED-ENERGY-METHOD.md)
compare `log1p(E4[n])` with `log1p(|CF32[4n]|^2)` at the metadata-fixed stride
of four, with no timing or lag search. All 36 capture bindings, sidecars,
metadata and E4/CF32 streams pass SHA/count checks. A Node replay and independent
standard-library Python oracle match the receipt and each other. Active median
correlation is 0.7136010792, off median -0.0894950151; mean paired Fisher-z
difference is 0.9473198530. All 8,000 balanced assignments give rank 1 with
one tie at the maximum. The nominal assignment fraction is 0.000125, but the
statistic was chosen after the Board-A outcome was observed and is explicitly
**EXPLORATORY_POSTHOC**, not confirmatory. It describes association between
estimator outputs; it does not identify E4 register meaning or calibrated RF
power. Receipt SHA-256 is
`b130527deffef50132773187c043b2335ee9674bc6a1fbb4caaba0ea74012e7c`.

## E4 one-symbol-history model — 2026-12-03

The frozen [method](../research/receiver-inference-002/E4-SYMBOL-HISTORY-METHOD.md)
fits static and one-symbol neighbor models on known header symbols, then scores
fixed held-out tails in 18 existing randomized-matrix E4 records. All 18 raw
hash/count checks and sidecar hashes pass; a direct Git-tree check matches the
input bytes at the declared synthesis revision. The independent NumPy oracle
matches 923 numeric fields from the Node [report](../research/receiver-inference-002/e4-symbol-history-result.json)
(maximum relative difference `1.50e-10`). Active median relative-SSE gain is
`+0.18%` for predecessor and `-0.76%` for successor; for both, active gain
exceeds matched off in only 5/9 pairs. Positive paired means are mainly due to
negative off-control gains, and the predecessor difference reverses by block
3. This is **INCONCLUSIVE** for repeatable sample-domain history and does not
identify RF or estimator memory. No p-values/gates were used, and the E4 sample
clock remains uncalibrated. No hardware operation occurred. See the detailed
[result and limits](../research/receiver-inference-002/RESULTS.md#e4-randomized-matrix-one-symbol-history-model--2026-12-03).
