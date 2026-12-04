# IQ_EST bounded-source association — results

**Physical result: NOT-RUN.** No source-on, source-off sham, or receiver
capture has been collected for this method. This record must be updated only
from a preserved session and independent finalizer output.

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
| Latest passive port inventory | PASS | [`host-port-inventory-20261204T1949Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T1949Z.json): CH340 COM12/21/24 plus unmatched COM28; S3-class COM16/27 excluded and unopened; no serial endpoint opened |
| Latest baseline A/B/C INFO and radio-off | PASS | [`device-state-refresh-20261204T1933Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T1933Z.json): A=.13, B=.18, C=rawburst .15; all ESP8266EX/4 MiB and radio-off; Board B TX-clock readback remains unavailable |
| Candidate-role preflight for A=.13, B=.18, C=rawreg .2.1 | NOT-RUN | The 17:52Z attempt was INCONCLUSIVE because C was still rawburst .15; no flash, capture, arm, or TX occurred |
| Board C ROM identity preparation | NOT-RUN | Recovery tooling is implemented; create its receipt only from a newly refreshed .13/.18/.15 baseline immediately before flashing |
| Source-bound `.2.1` build receipt | PASS | [`rx-iqest-raw-register-0.2.1-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json), SHA-256 `8E9BAC2F1B99C4D6927F94C99A09A834B1F2F11A2C9F81073E20557A753F9DFA`, source commit `0ad3f4e0cb25e7de1465d818804857468f434d0b`; target execution remains NOT-RUN |
| Focused local implementation suites | PASS | 103 tests across source-association/scoring, orchestration, Board B/C ROM recovery, raw-register build/map/replay, flash/restore, and RX wire modules; 7 distinct source-freeze integration/edge tests also pass in targeted runs (110 unique targeted tests total). The full repository suite was not rerun. |
| Full local unittest discovery at pre-recovery head `8060787` | PASS | 945 tests in 918.846 s; 3 skipped by host/environment conditions |
| Exact-head hosted qualification at pre-recovery head `8060787` | FAIL | Firmware jobs passed; both Windows host suites had three plan-hash errors because the active `plan.json` lacked a canonical LF checkout rule |
| Receiver-inference offline lab at pre-recovery head `8060787` | PASS | Ubuntu and Windows offline matrix jobs passed |
| Windows plan checkout correction | PASS-LOCAL | `.gitattributes` now pins `research/iqest-source-association-001/plan.json` to LF; simulated `core.autocrlf=true` checkout preserved the frozen SHA and the seven orchestration tests pass |
| R5 host source-freeze implementation | PASS-LOCAL | `tools/freeze_iqest_source_association_host.py` binds plan, method, host sources/dependencies/tests, firmware/configuration, candidate images/build receipts, and exact TX .18/RX .15 restoration images with legacy receipts. Restoration builds remain not source-bound. Build-source inventories reject omitted and post-build-added TX/RX inputs; tests cover a fresh Windows `core.autocrlf=true` checkout, stale same-size/same-second `.pyc`, pre-import runner/finalizer gates, real finalizer rejection after scorer edits, exact-head equality and physical-evidence outputs. Production freeze receipt awaits TX .19 source-bound build provenance. |
| TX .19 source-bound build receipt | NOT-RUN | Existing legacy receipt has no source input hashes. Rebuild after the code commit and require the built image to match the pinned `D71C...AAD101` before refreshing provenance. |
| Exact-head hosted workflows after recovery and LF fixes | NOT-RUN | They must pass on the new pushed PR #31 head before flashing |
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
preserves the plan SHA under a simulated `core.autocrlf=true` checkout. The
three failed Windows tests all exercised the frozen session plan; no firmware
build or offline-lab gate failed. Requalification on the corrected recovery
head is still required before any candidate flash.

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

On 2026-12-04 at 19:32:39Z, the authorized read-only INFO/off refresh again
identified A/COM21 `.13`, B/COM12 `.18`, and C/COM24 rawburst `.15`; all were
ESP8266EX/4 MiB/radio-off. The 19:49Z passive inventory found mapped CH340
candidates COM12/21/24 and unmatched COM28, with COM16/27 still S3-class and
unopened. The passive scan opened no endpoint and observed no radio state. No
flash, capture, seed draw, arm, transmit, or RF measurement occurred.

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
bytecode, and post-qualification scorer edits. The production freeze artifact
has not yet been generated because the old TX .19 receipt lacks source hashes.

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
