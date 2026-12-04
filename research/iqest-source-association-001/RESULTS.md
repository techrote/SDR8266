# IQ_EST bounded-source association — results

**Latest physical status — 2026-12-04 23:32Z:** R5 is **INCOMPLETE (5/72
captures)**. All five completed captures passed integrity and independent
saved-wire replay. The first active row `a10-on` failed the frozen operational
gate at 218.787 ms from CAPTURE write to the complete `RX_BEGIN_RAWREG` line,
18.787 ms above the unchanged 200 ms bound. The first-failure stop worked;
there was no retry or finalizer run. **Scientific association result: NOT
RUN.** Boards A/B/C have since been restored to their recorded baseline
firmware and a separate INFO-only postflight verified all three radio-off.

The earlier candidate-receipt packaging issue is resolved and remains
historical. The exact host head used for R5 was
`6765908d74fb8fb4a9ad4c14d566c899ae9651d3`, with source-freeze SHA-256
`B01B7E2DFE360EFD11421033E561BAFDB68379E38CB91384C6C523621102650D`. Exact-head
push qualification, PR qualification, Windows host qualification, and Windows
and Ubuntu offline workflows all passed before physical execution. Details and
machine evidence are below.

The active frozen method is revision 5: [`METHOD.md`](METHOD.md), plan
[`plan.json`](plan.json), SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
The pre-execution revision 4 is preserved byte-for-byte at
[`plan-revision-4-before-transfer-deadline.json`](plan-revision-4-before-transfer-deadline.json),
SHA-256 `E5396611F5FDDB746D57428FE39053D8EFE382E8A4A9521966C15E4A225A8971`.
Revisions 1–3 and their hashes remain recorded in `METHOD.md`.

Revision 5 was frozen before physical association data after an independent
wire-rate audit showed that revision 4's 1.0 s capture-return limit was
impossible at 115200 baud: 12,864 payload bytes alone require 1.117 s at 8N1.
The new 2.0 s bound is an operational transfer deadline. The 600/100/200 ms
source-frame and acquisition-completion gates, CCOUNT checks, and scientific
threshold are unchanged. Revision 4 has no physical data and is retained as
the superseded plan.

## Candidate provisioning and runner input gate — 2026-12-04 22:36Z (historical)

Passive PySerial inventory at 22:16:52Z found the three mapped CH340 endpoints
COM12/21/24 and unmatched COM28. COM28 and all ESP32-S3 endpoints remained
unopened. INFO-only baseline at 22:18:28Z identified A/COM21 rawburst .13,
B/COM12 TX .18 and C/COM24 rawburst .15, all ESP8266EX/4 MiB and radio-off.
The first R5 candidate-role check returned **INCONCLUSIVE** because it expects
C's rawreg .2.x profile; it was a firmware-profile mismatch, not a device or
radio-state failure.

Board C ROM identity preparation passed with esptool 4.14.0 at 22:20:43Z; the
tool queried `chip_id`, retained only its normalized SHA-256, and reset the
device into ROM mode and back without a flash write. Board C's pinned
0.2.1-rawreg image then passed write verification and independent 294,128-byte
full readback at 22:21:53Z (SHA-256
`6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624`). The
candidate-role preflight passed at 22:22:05Z. Board B TX .19 passed write
verification and 289,824-byte full readback at 22:23:15Z (SHA-256
`D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`);
post-install INFO reported radio off, zero TX window, shutdown checks PASS,
and gate `TG 0 0 0 0 63`. The 22:23:25Z all-board candidate-role preflight
passed with A=.13/off, B=.19/off, and C=.2.1/off.

The frozen runner verified its source freeze, plan and current all-board
preflight, then stopped at flash-receipt validation with the exact error
`ValueError: receiver build receipt path is invalid`. It stopped before
creating a session directory or opening any serial endpoint; no capture, seed
draw, TX arm/start or RF observation occurred. The C flash receipt contains
the exact build receipt filename and hash but not a path. Its referenced
preflash identity file was stored under `receiver-inference-002`; a
byte-identical copy is retained beside the R5 receipt, SHA-256
`3565E5EBE1FA5B1FFFA27DF585AB83AC6A321B36190F1E9197D853CA88494AFC`.

The host fix uses only the unique pinned RX build-receipt path when a legacy
flash receipt omits the path, still requires the exact receipt SHA and image
identity, and rejects any conflicting supplied path. The preflash identity
sidecar is a byte-identical copy; neither installed flash receipt nor firmware
build input was rewritten. On Windows Python 3.12.10, the focused receipt and
orchestration modules pass **17/17**; an offline replay of both real candidate
flash receipts also passes. The source-freeze generator rejected a trial edit
to the host flash utility because that utility is fingerprinted by the
existing build receipt. That edit was dropped; the firmware image and its
source provenance remain unchanged. The runner fix still needs a successor
freeze and exact-head hosted qualification before another physical session.

## Current physical gate status

| Gate | Status | Evidence |
|---|---|---|
| R5 execution | INCOMPLETE, 5/72 | [`r5-session-20261204T231356Z`](../../evidence/physical/iqest-source-association-001/r5-session-20261204T231356Z/): stopped at first failed operational gate; no retry |
| Five completed capture/replay pairs | PASS | All five rows passed acquisition integrity and independent saved-wire replay |
| `a10-on` CAPTURE-write to complete `RX_BEGIN_RAWREG` | FAIL | 218,787 µs against frozen 200,000 µs; exact gate and surrounding measurements are in the session receipts |
| Scientific source-association score | NOT RUN | No independent finalizer; partial rows are not scored or interpreted |
| Board B restoration | PASS | TX .18 exact full readback: [`restore receipt`](../../evidence/physical/iqest-source-association-001/board-b-tx-0.1.18-restore-20261204T231934Z.json) |
| Board C restoration | PASS | Rawburst .15 exact full readback: [`esptool recovery receipt`](../../evidence/physical/iqest-source-association-001/board-c-rawburst-0.1.5-esptool-restore-20261204T233118Z.json) |
| Final A/B/C identity and radio-off | PASS | [`device-state-after-c-restore-20261204T233118Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-c-restore-20261204T233118Z.json): A .13, B .18, C .15; all ESP8266EX/4 MiB/off |

### Candidate-install and qualification history before the session

| Gate | Status | Evidence |
|---|---|---|
| Latest passive port inventory | PASS | [`host-port-inventory-20261204T221652Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T221652Z.json): candidates COM12/21/24 plus unmatched COM28; no endpoints opened, no MCU or radio identity inferred |
| Latest candidate-role all-board preflight | PASS | [`preflight-execution-20261204T222315Z.json`](../../evidence/physical/iqest-source-association-001/preflight-execution-20261204T222315Z.json): A=.13/off, B=.19/off, C=.2.1/off; COM28 unselected and S3 endpoints unopened. Too old for another operation-time check. |
| Board C ROM identity preparation | PASS | [`board-c-rom-identity-20261204T222103Z.json`](../../evidence/physical/iqest-source-association-001/board-c-rom-identity-20261204T222103Z.json): read-only esptool 4.14.0 chip query, normalized ID hash only; no flash write |
| Source-bound candidate build receipts | PASS | RX [`rx-iqest-raw-register-0.2.1-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json), SHA-256 `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770`, source commit `a78eb85588fbcb0e783fcce5bf88004ecba6a337`; TX .19 source-bound receipt [`tx-fixed-2412-0.1.19.json`](../../evidence/build/tx-fixed-2412-0.1.19.json) binds the pinned `D71C...AD101` image. |
| Board C .2.1 candidate flash/readback | PASS | [`board-c-rxrawreg-0.2.1-flash-20261204T222055Z.json`](../../evidence/physical/iqest-source-association-001/board-c-rxrawreg-0.2.1-flash-20261204T222055Z.json): write verify and full 294,128-byte readback matched the pinned image hash |
| Board B TX .19 candidate flash/readback | PASS | [`board-b-tx-0.1.19-install-20261204T222205Z.json`](../../evidence/physical/iqest-source-association-001/board-b-tx-0.1.19-install-20261204T222205Z.json): full readback matched; postflash radio off, zero window, shutdown checks PASS and gate off |
| RX build-receipt runtime pins | PASS-LOCAL | Receipt rebuild changed the canonical RX receipt SHA from the old pin `8E9BAC...53F9DFA` to `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770` without changing the firmware image. An initial selected run caught stale pins in the capture loader and scorer; both host constants now bind the refreshed receipt. |
| Focused host-clock/source-association regression set | PASS-LOCAL | Exact failing regression passed 1/1 after the pin correction. The freeze, orchestration, scorer, and RX-wire modules then passed 56/56 on Python 3.12.10 in 280.109 s. This is a focused local result, not full repository discovery or hosted qualification. Earlier 48/48 clock-focused runs predated the build-receipt refresh and did not exercise the new receipt hash. |
| Full local Windows discovery after clock correction | INCONCLUSIVE | `py -3.12 -m unittest discover -s tests` was interrupted before its summary while a CPU-heavy offline test continued; output had shown one error marker, but no traceback or completed result was retained. Do not count this attempt as a full-suite PASS or attribute the error without reproduction. Exact-head hosted qualification remains required. |
| Full local unittest discovery at pre-recovery head `8060787` | PASS | 945 tests in 918.846 s; 3 skipped by host/environment conditions |
| Exact-head hosted qualification at pre-recovery head `8060787` | FAIL | Firmware jobs passed; both Windows host suites had three plan-hash errors because the active `plan.json` lacked a canonical LF checkout rule |
| Receiver-inference offline lab at pre-recovery head `8060787` | PASS | Ubuntu and Windows offline matrix jobs passed |
| Windows plan checkout correction | PASS-LOCAL | `.gitattributes` now pins `research/iqest-source-association-001/plan.json` to LF; simulated `core.autocrlf=true` checkout preserved the frozen SHA and the seven orchestration tests pass |
| R5 host source-freeze implementation | PASS-LOCAL | `tools/freeze_iqest_source_association_host.py` binds plan, method, host sources/dependencies/tests, firmware/configuration, candidate images/build receipts, and exact TX .18/RX .15 restoration images with legacy receipts. Restoration builds remain not source-bound. Build-source inventories reject omitted and post-build-added TX/RX inputs; tests cover Windows line endings, stale `.pyc`, pre-import gates, post-qualification edits, and evidence outputs. Freeze `f1662c3` passed qualification but is stale after the receipt-contract changes; regenerate after the clean source/documentation commit. |
| Exact-head hosted qualification at `3fbcff8acc4bb38b11dffdc9ebcdeaf62fedb457` | PARTIAL / FAIL | Push run `47419458202` and PR run `47419467140` firmware jobs passed. Receiver-inference offline Windows and Ubuntu passed in run `47419467240`. Both Windows full qualification host jobs failed in the two schedule-orchestration tests after five captures, at first active row `a10-on`; cause and local reproduction are recorded below. This head is not qualified for physical work. |
| Exact-head qualification at `f1662c33e39fc3fff3494c5a2cc0ee8dd3fb1338` | PASS | Push qualification `47432773116`, PR qualification `47432786344`, and receiver-inference offline Windows/Ubuntu `47432781507` all passed. This qualifies the prior source freeze only; subsequent receipt-contract edits require new exact-head checks. |
| Host timing and receipt-pin correction after `3fbcff8` | PASS-LOCAL + HOSTED | Runner and `rxwire` use `perf_counter_ns()` consistently for serialized host timing endpoints; scorer and capture loader pin the refreshed RX build-receipt SHA. The exact head `f1662c3` passed hosted qualification. The frozen R5 method and scientific rule did not change. |
| Frozen runner input/receipt validation | BLOCKED-PRE-SERIAL | Initial launch stopped on missing `build_receipt_path`; no serial opened or session directory created. Both validator fixes pass local regression and real-receipt replay but require a new freeze and hosted qualification. |
| Focused receipt-contract regression | PASS-LOCAL | `tests.test_flash_iqest_raw_candidate` and `tests.test_iqest_source_association_orchestration`: 17/17 on Python 3.12.10; `git diff --check` PASS |
| 72-capture acquisition and independent replay | NOT-RUN | No association session |
| Per-row source-state gate | NOT-RUN | No association session |
| Frozen code-power scientific score | NOT-RUN | No finalizer receipt |
| Board B .18 / Board C rawburst .15 restoration | NOT-RUN | Both candidate images are currently installed; restoration follows session finalization or any decision to stop the batch |
| Final A/B/C radio-off restoration check | NOT-RUN | The latest candidate preflight passed all-off at 22:23:25Z; perform a separate final all-board check after restoration |

Board B's available shutdown predicates pass, but its TX-clock readback is not
available and is not an independent RF-output measurement. The current
baseline receipt is a read-only identity/status check; it is not the
candidate-role preflight required to install or run the experiment.

The pre-recovery hosted qualification at head `8060787e` found a Windows-only
working-tree mismatch: the Git blob and local/Linux bytes of the frozen plan
hash correctly, while the Windows checkout did not. The explicit LF rule now
preserves the plan SHA under a simulated `core.autocrlf=true` checkout. Those
three failures were corrected and remain historical. On later exact head
`3fbcff8`, the firmware jobs and offline Windows/Ubuntu laboratory passed, but
both Windows full-host jobs stopped at five captures in the orchestration
tests. The first active row, `a10-on`, used Windows Python 3.12.10
`time.monotonic_ns()`, which this Windows Python 3.12.10 runtime reports as
`GetTickCount64()` with 15.625 ms resolution. When successive host endpoints fell within one tick, equal
timestamps triggered the strict endpoint-order and CAPTURE-to-`RX_BEGIN`
checks. This failure is reproduced locally under Python 3.12.10; a run that
crossed a tick could pass, so the old test was nondeterministic. The [sanitized
runtime receipt](../../evidence/host/python312-clock-info-20261204T211700Z.json)
records `perf_counter()` as `QueryPerformanceCounter()` at 100 ns resolution
on this host. Python's [3.12 time documentation](https://docs.python.org/3.12/library/time.html#time.perf_counter)
defines it as the highest-resolution short-duration clock, and the [pinned
CPython 3.12.10 source](https://github.com/python/cpython/blob/v3.12.10/Python/pytime.c)
shows the Windows implementation. The runner and `rxwire`
now use `perf_counter_ns()` for these serialized host endpoints. The frozen
600/100/200 ms gates, 10 ms CCOUNT gate, 100 ms receiver span limit, and
scientific threshold were not changed. Focused 3.12.10 and 3.13 results are
local only; the corrected head still needs exact-head hosted qualification.
Existing `*_monotonic_ns` receipt field names remain for schema compatibility;
after this correction they contain `perf_counter_ns()` readings. Subtract only
endpoints recorded by the same run; do not compare their absolute values with
older receipts or another process's clock epoch.

The new restoration fallbacks record only a one-way ROM identity hash. Board C
preparation checks the selected CH340 and live .15/off firmware profile; its
recovery path requires the unchanged baseline receipt and a live matching ROM
identity before restoring .15 with full readback and final status verification.
The recovery receipt is atomically replaced at each durable phase and distinguishes
write failure, interruption, readback mismatch, unsafe final status, and
blocked identity. Board B ROM recovery accepts an incomplete install receipt
or a fully readback-verified TX .19 receipt if the app later stops answering;
it now records pre-write rejection, rejects future-dated source receipts, and
retains the interrupted port-validation phase. Both paths have fake-device
coverage only; no recovery or flash command has run on physical hardware.

The 19:32:39Z INFO/off, 19:49Z, and 20:51Z passive inventory receipts remain
historical. The latest passive inventory is the 21:41:34Z
[`host-port-inventory-20261204T214134Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T214134Z.json):
CH340 bridge candidates COM12/21/24/28; COM28 is unmatched; the owner reports
all three Wemos cables connected. No endpoint was opened and no MCU identity,
role, or radio state was inferred. The 20:33:20.796Z
[`device-state-refresh-20261204T203301Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T203301Z.json)
positively identified A/COM21 `.13`, B/COM12 `.18`, and C/COM24 rawburst
`.15`; all were ESP8266EX/4 MiB/radio-off. No flash, capture, seed draw, arm,
transmit, or RF measurement occurred. The 20:33Z receipt is older than the
15-minute runtime-preflight limit and must be refreshed before physical work.

The R5 host runner now checks a committed source-freeze before serial access and
requires the operator-supplied full commit SHA to equal current `HEAD`. It does
not query GitHub or verify hosted workflow results; the operator must separately
confirm all required workflows passed on that exact commit. The session copies
the freeze, and the finalizer checks the copy and its pre-serial PASS receipt
against the real checkout before scoring. The freeze records canonical Git
blobs and Windows working-tree hashes for scoped operational code, the
plan/method, firmware/configuration, candidate images with source-bound build
receipts, dependencies, workflow and tests. It also pins exact TX .18 and RX
.15 restoration images plus legacy receipts; those older receipts are not
source-bound. Both CLIs gate imports on the freeze and use a fresh Python
bytecode-cache namespace so ignored stale `.pyc` files cannot replace verified
sources. Tests cover new/missing build inputs, a fresh Windows checkout, stale
bytecode, and post-qualification scorer edits. The TX .19 source-bound receipt
now exists. Freeze `3fbcff8` was superseded after the host-clock fix changed
frozen Python and test inputs. The successor freeze at `b19452c` bound the
refreshed RX build receipt but froze stale scorer/capture-loader receipt pins;
after those pins were corrected, it also became stale. Generate and commit a
new freeze after the current source/documentation commit. Exact-head hosted
qualification remains separate from freeze verification.

## Offline method and implementation gates

The fixed method compares 12 randomized active `off/on/off` blocks with 12
source-off center-slot shams, for 72 finite Board C captures. The scientific
gate remains at least 10/12 positive active contrasts and median active
contrast at least three times the maximum of median bracket drift, median
absolute sham contrast, and 1 code². No p-value is computed and no threshold
may change after physical data.

The firmware profile is `rxrawreg160timing` 0.2.1-rawreg, 160 MHz, 115200
baud, 64 outputs. It reports command-accept and first-IQ CCOUNT values; the
independent saved-wire replay verifies those values and all 63 output
intervals. Those checks are CPU-local application timing only, not RF aperture
timing or a calibrated sample clock. No absolute RF-output measurement exists.

## Physical session

No association-session artifacts exist. On execution, record the session
directory, fresh candidate-role preflight, exact receiver and source build
provenance, all 72 capture/replay pairs, independent finalizer output, exact
restoration readbacks, and final A/B/C identity/off receipt. Abort on the
first failed row, preserve partial evidence, stop the source safely, and do
not replace or retry a frozen row.
The finalizer's `result` covers acquisition, source-state and scientific gates
only. Keep `experiment_closeout` pending until both exact restoration receipts
and a separate final all-board radio-off preflight pass.

## Claim boundary

Only a complete PASS at acquisition integrity, source-state integrity,
scientific response, restoration, and final radio-off gates can support a
bounded source-associated IQ_EST estimator-code response at this combined
receiver/station setup. The experiment does not distinguish radiated from
conducted coupling, establish payload recovery or ROM IQ_EST physical meaning,
or calibrate ADC interpretation, sample rate, PLL scale, RF amplitude, EIRP,
spectral mask, or regulatory compliance.

## R5 physical execution and restoration — 2026-12-04 23:32Z

### Qualification and session integrity

The coordinator ran from exact qualified source head
`6765908d74fb8fb4a9ad4c14d566c899ae9651d3`. Its committed host-source freeze
passed against plan SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`; freeze
SHA-256 was
`B01B7E2DFE360EFD11421033E561BAFDB68379E38CB91384C6C523621102650D`. Six
exact-head hosted checks passed before the physical session:

| Workflow | Run | Result |
|---|---:|---|
| Push firmware qualification | [47441862100](https://github.com/techrote/SDR8266/actions/runs/47441862100) | PASS |
| Push Windows host qualification | [47441862100](https://github.com/techrote/SDR8266/actions/runs/47441862100) | PASS |
| PR firmware qualification | [47441871552](https://github.com/techrote/SDR8266/actions/runs/47441871552) | PASS |
| PR Windows host qualification | [47441871552](https://github.com/techrote/SDR8266/actions/runs/47441871552) | PASS |
| Offline laboratory, Ubuntu | [47441871511](https://github.com/techrote/SDR8266/actions/runs/47441871511) | PASS |
| Offline laboratory, Windows | [47441871511](https://github.com/techrote/SDR8266/actions/runs/47441871511) | PASS |

The fresh operation-time preflight
[`preflight-post-ci-20261204T231356Z.json`](../../evidence/physical/iqest-source-association-001/preflight-post-ci-20261204T231356Z.json)
passed: Board A/COM21 rawburst 0.1.3/off, Board B/COM12 TX 0.1.19/off, and
Board C/COM24 rawreg 0.2.1/off. Only those positively identified ESP8266
endpoints were opened. COM28 remained unmatched and unopened; COM16/COM27 and
all S3 endpoints remained unopened. The source-freeze, plan, image, preflight,
and partial session records are retained under
[`evidence/physical/iqest-source-association-001`](../../evidence/physical/iqest-source-association-001/).

### Operational stop and acquisition gates

Session
[`r5-session-20261204T231356Z`](../../evidence/physical/iqest-source-association-001/r5-session-20261204T231356Z/)
ended **CAPTURE_INCOMPLETE** after five of 72 scheduled captures. Rows
`s11-off-before`, `s11-sham-center`, `s11-off-after`, `a10-off-before`, and
`a10-on` each passed capture integrity, independent saved-wire replay, and
their source/off checks. The first four were source-off controls. The bounded
Board B source was reported active during `a10-on`, naturally completed its
single fixed 40-bit frame, and reported stopped/off afterward. Board A remained
idle/off.

The `a10-on` capture itself passed its independent gates: 27/27 valid frames,
1,024/1,024 raw-register records, 12,288/12,288 raw-register bytes, zero CRC
errors and sequence gaps, exact independent transform replay, 63/63 valid
receiver CCOUNT intervals, command-accept to first IQ of 157,942 cycles
(0.987 ms at the firmware-reported 160 MHz), capture span 54.6203 ms from
receiver-local CCOUNT, and radio-off before transfer. This is application
capture/replay conformance; the CCOUNT values do not share an RF sample clock
with the host or source.

The source-control gate failed only because CAPTURE write to receipt of the
complete `RX_BEGIN_RAWREG` line measured 218,787 µs against the frozen 200,000
µs maximum. The value exceeds that bound by 18,787 µs. Other recorded timing
checks passed: source gate query to CAPTURE write was 116 µs; the source frame
remaining lower bound was 1,163,054 µs; the source status showed the gate
active; and natural source stop and all-off checks passed. The coordinator
stopped at the first failed row, preserved all artifacts, and did not retry,
draw another seed, continue the schedule, invoke the independent finalizer, or
score the partial rows. Therefore the active capture is not an association
result and the 72-row scientific gate is **NOT RUN**.

An independent timing audit traced the measured endpoint to the complete
header receipt: firmware emits `RX_BEGIN_RAWREG` after acquisition and radio
shutdown, and the host timestamps it after the full line arrives. Thus the
218.787 ms combines command acceptance, acquisition, shutdown, and host/serial
delivery. The receipt cannot localize the excess to Windows scheduling,
USB/serial delivery, or device execution. Do not change R5's frozen 200 ms
threshold or attribute a cause retrospectively. A prospective firmware/host
revision should expose an explicit pre-acquisition command-accept event and
retain a separately named post-acquisition result event; a bounded source-off
qualification can then characterize host and device-local intervals before a
new association method is registered.

### Restoration and final state

Board B was restored first to TX fixed 0.1.18 using the pinned image; exact
289,728-byte readback matched SHA-256
`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C` and its
postflash checks reported radio off, zero TX window, and shutdown predicates
passed. Receipt:
[`board-b-tx-0.1.18-restore-20261204T231934Z.json`](../../evidence/physical/iqest-source-association-001/board-b-tx-0.1.18-restore-20261204T231934Z.json).

The checked-in Board C restore wrapper rejected the actual fresh R5 preflight
before flash write. It incorrectly requires `firmware_status.serial_baud`,
which the preflight v1 schema omits, and the response `TG 0 0 0 0 0` instead of
the valid TX 0.1.18 response `TG 0 0 0 0`. Existing tests synthesized both
incorrect expectations. This validator failure did not mean the device was
unsafe; the wrapper stopped before write. The candidate was then restored
through the pinned esptool 4.14.0 path after a matching ROM identity hash,
`image_info`, `write_flash --verify`, and an independent exact 284,288-byte
readback. Restored image SHA-256 is
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. Receipt:
[`board-c-rawburst-0.1.5-esptool-restore-20261204T233118Z.json`](../../evidence/physical/iqest-source-association-001/board-c-rawburst-0.1.5-esptool-restore-20261204T233118Z.json).

The separate INFO-only postflight
[`device-state-after-c-restore-20261204T233118Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-c-restore-20261204T233118Z.json)
passed on all three boards: A rawburst 0.1.3/off, B TX fixed 0.1.18/off, and
C rawburst 0.1.5/off. Board B's TX-clock readback remains unavailable; the
firmware off-state checks are not independent RF-output evidence. No source
transmission remains active. The historical R5 session preflight, failed
partial run, and both restoration receipts are immutable evidence.
