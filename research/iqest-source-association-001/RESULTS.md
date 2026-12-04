# IQ_EST bounded-source association — results

**Physical result: NOT-RUN.** No source-on, source-off sham, or receiver
capture has been collected for this method. This record must be updated only
from a preserved session and independent finalizer output.

**Operational status as of 2026-12-04 21:46Z:** physical work is held pending
the final host receipt-pin commit, regeneration of the source freeze, and
exact-head hosted qualification. The frozen experiment plan and scientific
threshold remain unchanged.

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

## Current device evidence

| Gate | Status | Evidence |
|---|---|---|
| Latest passive port inventory | PASS | [`host-port-inventory-20261204T214134Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T214134Z.json): CH340 bridge candidates COM12/21/24/28; COM28 unmatched; owner reports all three Wemos cables connected; no endpoint opened and no MCU identity, role, or radio state inferred |
| Latest positive baseline A/B/C INFO and radio-off | PASS | [`device-state-refresh-20261204T203301Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T203301Z.json): A left/COM21 rawburst .13, B middle/COM12 TX .18, C right/COM24 rawburst .15; all ESP8266EX/4 MiB and radio-off. Board B TX-clock readback is unavailable. This receipt is older than the 15-minute runtime-preflight limit as of this record; refresh before any physical step. |
| Candidate-role preflight for A=.13, B=.18, C=rawreg .2.1 | NOT-RUN | The 17:52Z attempt was INCONCLUSIVE because C was still rawburst .15; no flash, capture, arm, or TX occurred |
| Board C ROM identity preparation | NOT-RUN | Recovery tooling is implemented; create its receipt only from a newly refreshed .13/.18/.15 baseline immediately before flashing |
| Source-bound candidate build receipts | PASS | RX [`rx-iqest-raw-register-0.2.1-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json), SHA-256 `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770`, source commit `a78eb85588fbcb0e783fcce5bf88004ecba6a337`; TX .19 source-bound receipt [`tx-fixed-2412-0.1.19.json`](../../evidence/build/tx-fixed-2412-0.1.19.json) binds the pinned `D71C...AD101` image. Target execution remains NOT-RUN. |
| RX .2.1 build requalification after host-clock correction | PASS | The first `--create` rejected the old source-bound receipt because `python/sdr8266/rxwire.py` no longer matched. `pio run -e rxrawreg160timing`, linked-memory map inspection and receipt generation then passed at `a78eb855`; the new receipt hashes the changed `rxwire.py`. Image SHA `6939276B...8DACC624` (294,128 bytes) and ELF SHA `2E29DE1E...2DE32B` match the prior candidate exactly. Build-only; no flash or target execution. |
| RX build-receipt runtime pins | PASS-LOCAL | Receipt rebuild changed the canonical RX receipt SHA from the old pin `8E9BAC...53F9DFA` to `660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770` without changing the firmware image. An initial selected run caught stale pins in the capture loader and scorer; both host constants now bind the refreshed receipt. |
| Focused host-clock/source-association regression set | PASS-LOCAL | Exact failing regression passed 1/1 after the pin correction. The freeze, orchestration, scorer, and RX-wire modules then passed 56/56 on Python 3.12.10 in 280.109 s. This is a focused local result, not full repository discovery or hosted qualification. Earlier 48/48 clock-focused runs predated the build-receipt refresh and did not exercise the new receipt hash. |
| Full local Windows discovery after clock correction | INCONCLUSIVE | `py -3.12 -m unittest discover -s tests` was interrupted before its summary while a CPU-heavy offline test continued; output had shown one error marker, but no traceback or completed result was retained. Do not count this attempt as a full-suite PASS or attribute the error without reproduction. Exact-head hosted qualification remains required. |
| Full local unittest discovery at pre-recovery head `8060787` | PASS | 945 tests in 918.846 s; 3 skipped by host/environment conditions |
| Exact-head hosted qualification at pre-recovery head `8060787` | FAIL | Firmware jobs passed; both Windows host suites had three plan-hash errors because the active `plan.json` lacked a canonical LF checkout rule |
| Receiver-inference offline lab at pre-recovery head `8060787` | PASS | Ubuntu and Windows offline matrix jobs passed |
| Windows plan checkout correction | PASS-LOCAL | `.gitattributes` now pins `research/iqest-source-association-001/plan.json` to LF; simulated `core.autocrlf=true` checkout preserved the frozen SHA and the seven orchestration tests pass |
| R5 host source-freeze implementation | PASS-LOCAL | `tools/freeze_iqest_source_association_host.py` binds plan, method, host sources/dependencies/tests, firmware/configuration, candidate images/build receipts, and exact TX .18/RX .15 restoration images with legacy receipts. Restoration builds remain not source-bound. Build-source inventories reject omitted and post-build-added TX/RX inputs; tests cover Windows line endings, stale `.pyc`, pre-import gates, post-qualification edits, and evidence outputs. Freeze `b19452c` is stale because it predates the final runtime receipt-pin edits; regenerate and commit a successor freeze after the clean source/documentation commit. |
| Exact-head hosted qualification at `3fbcff8acc4bb38b11dffdc9ebcdeaf62fedb457` | PARTIAL / FAIL | Push run `47419458202` and PR run `47419467140` firmware jobs passed. Receiver-inference offline Windows and Ubuntu passed in run `47419467240`. Both Windows full qualification host jobs failed in the two schedule-orchestration tests after five captures, at first active row `a10-on`; cause and local reproduction are recorded below. This head is not qualified for physical work. |
| Host timing and receipt-pin correction after `3fbcff8` | PASS-LOCAL | Runner and `rxwire` use `perf_counter_ns()` consistently for serialized host timing endpoints; the scorer and capture loader now pin the refreshed RX build-receipt SHA. The frozen R5 method, thresholds, and scientific decision rule are unchanged. The source edits and this record still need a clean commit, followed by a successor freeze commit; exact-head hosted qualification remains pending. |
| Pinned Board B TX .19 install and exact readback | NOT-RUN | No install receipt |
| 72-capture acquisition and independent replay | NOT-RUN | No association session |
| Per-row source-state gate | NOT-RUN | No association session |
| Frozen code-power scientific score | NOT-RUN | No finalizer receipt |
| Board B .18 / Board C rawburst .15 restoration | NOT-RUN | Candidate images have not been installed |
| Final A/B/C radio-off | NOT-RUN | Must be verified after any physical session |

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
