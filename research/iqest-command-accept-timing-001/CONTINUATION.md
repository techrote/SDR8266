# IQEST command-accept timing — active continuation

**Current handoff, 2026-12-05.** Exact-head CI for `e104f5bb` passed all six
jobs: push qualification `47524105179`, PR qualification `47524108952`, and
offline laboratory `47524109067` on Ubuntu and Windows. The first attempt to
write the required one-shot CI receipt then failed because the workflow-run
list API has no `completed_at` field; the previous mock incorrectly supplied
one. The live jobs endpoint does provide job-level completion timestamps. The
receipt writer now fetches each run's jobs, requires the exact expected job set
and successful completion, and uses the latest required-job completion for
each run. The focused CI, freeze, flash, capture and finalizer tests pass 75/75;
the CI receipt subset also passes 9/9. Commit `ffe69355` contains the fix, and
the one-shot source freeze refresh passes at that source commit with unchanged
plan SHA `3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0`.
The refreshed freeze receipt is now committed; exact-head hosted qualification
is pending. No physical operation was performed and the canonical
attempt-lock path remains unused. After the corrected head passes, write a
fresh CI receipt and execute the frozen revision-3 one-capture chain.

**Updated 2026-12-05 12:56Z.** The first repair head, `1281fffd`, passed both
firmware matrices and the Windows offline raw-register step, but Ubuntu
offline run `47520187023` failed inside the `.002` finalizer tests. Exact
comparison found three hashed Python inputs without Git text attributes:
`tests/test_iqest_raw_replay.py`, `tests/test_protocol.py`, and
`tests/test_restore_iqest_raw_candidate_v2.py`. Their Windows CRLF checkout
hashes differed from Ubuntu's LF bytes. The same test group also retained the
old `d744c088` operational-source assertion after the required source pin had
moved to `2d54015f`.

The follow-up makes all `.002` workspace text hashes obey Git attributes,
keeps `-text` evidence byte-exact, adds `tests/*.py text eol=lf` for root-level
Python tests, records the attribute file in the freeze, and updates the
source-commit assertion. A finalizer audit found a fourth `.002` test
dependency; `tests/*.py text eol=lf` covers every root-level Python test. The
regression test explicitly checks the offline-finalizer paths and dependencies.
The post-edit refresh returns **PASS** with the unchanged plan SHA
`8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA`; the
metadata-hash and text/binary normalization tests pass after that refresh, and
the operational-pin test passed in the preceding focused run. The other five
required CI jobs on `1281fffd` have completed: both firmware jobs and offline
Windows passed; both Windows host-qualification jobs and offline Ubuntu failed
on the same `.002` freeze mismatch and stale source-commit assertion. This
follow-up has not yet been hosted-qualified. No physical operation was
performed during this repair.

**Updated 2026-12-05 12:27Z.** Exact-head workflows for `5554f1e7` exposed
three host-gate problems. Windows ran receipt tests before building the pinned
`.2.3` candidate, so several finalizer checks stopped on the missing image;
Ubuntu hashed CRLF worktree bytes against an LF-based `.002` freeze; and three
diagnostic flash tests used wall-clock freshness receipts that could cross the
one-minute TTL under hosted scheduling. Commit `2d54015f` fixes these gates:
the workflow builds the pinned image first, the `.002` freeze normalizes only
Git-attributed text input bytes, and the diagnostic tests use a fixed test
clock while retaining production TTL checks. It also preserves the frozen
reader-status enum instead of recomputing it from the current checkout.

The refreshed `.002` plan-freeze verifies **PASS** on this Windows checkout,
and its scientific plan hash remains
`8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA`. The
text-versus-binary EOL regression passes, as do the earlier focused groups
(29/29 and 79/79), Python compilation, and `git diff --check`. A combined
`.002` freeze/finalizer/reader-smoke invocation was interrupted after several
minutes without a result; it is **NOT-CONCLUDED**, not a pass. No exact-head CI
has yet qualified commit `2d54015f` or the pending freeze updates. The RX
`.023` source freeze still has the pre-`2d54015f` workflow hash and must be
refreshed from the committed source before push. No board was opened, reset,
flashed, or captured during this repair.

**Updated 2026-12-05 11:24Z.** The RXRAWREG-023 one-shot still has four
pre-execution safeguards: serial acquisition accepts only repository receipts
and verifies the committed freeze, exact-head CI, pinned build, flash/readback,
baseline, ROM identity and source-off evidence; capture/finalization enforce
canonical output and attempt-lock paths; CI timestamps retain microseconds;
candidate flashing bounds the ROM query and rechecks A/B source-off within 15
seconds before writing. The scientific plan is unchanged at revision 3, SHA-256
`3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0`.

The latest pushed head, `21856d22`, failed all three workflows. The full-history
checkout fix removed the shallow-history failure. The remaining failures were
the Ubuntu build qualifier requiring Windows `.exe` names, a historical `.002`
reader-status test that assumed `NOT-INTEGRATED` meant a missing ancestor, and
a stale `.002` freeze after its operational identity preflight/test pin was
expanded. The qualifier now selects host tool names, the `.002` status check
tests ancestry and source/test hashes independently, and the operational pin
includes the already-integrated preflight at `d744c088`. Its scientific plan
hash remains `8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA`.
The refreshed `.002` freeze verifies. All **73/73** affected offline tests
pass; Python compilation and `git diff --check` pass. These fixes are local and
not yet on a hosted CI head.

The repair is committed at `9b196b2e`. Its exact `.2.3` environment built
locally; the 294,720-byte candidate retained SHA-256
`E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88`, and a
fresh linked-map check passes with 34,152 bytes of static headroom. The new
source-bound build receipt is SHA-256
`806894539DD248A8A88CD99348EFF3545ADEE4B428D4623CB2CFA7879B6C3854`, from
source commit `9b196b2e`; the earlier `7646698` receipt is preserved as a
dated-source record. The previous one-shot freeze is also archived. Updating
the finalizer to this receipt pin passes **24/24** finalizer, freeze and
toolchain-name tests. These are offline checks; no serial endpoint was opened
and no board was reset or flashed.

The updated RXRAWREG freeze has been generated from clean source commit
`46f7bdcdecc0af4998d10ef25544bc1f608f9fe7`; it pins 52 source/test files and
retains the same fixed plan hash. The freeze and this continuation update are
ready for commit. Next: commit them, verify the committed freeze, push the exact
head, and require all six jobs across push qualification, PR qualification and
the two-platform offline workflow to pass. The one-shot remains **NOT-RUN**.
The owner reports all three Wemos cables are connected to this PC. Refresh
board identity and radio-off state after CI; the last mapped ports are
historical A/left COM21, B/middle COM12, C/right COM24. Keep unmatched COM28 and
S3-class COM16/27 unopened. If the gate passes, make the fixed single Board C
capture with Board B source-off and Board A idle, replay it independently,
restore `.15`, and verify all three radio-off states. Leave PR #32 Draft/HOLD;
do not merge.

**Updated 2026-12-05 09:48Z.** The `.2.2` source-off smoke remains
**INCONCLUSIVE**: acquisition integrity, independent replay, restoration and
final all-board off passed, but its unchanged 200 ms `RX_BEGIN` host gate
failed at 221.7916 ms. It was not repeated.

The next bounded experiment is now frozen as
[`rawreg-023-one-shot-plan.json`](rawreg-023-one-shot-plan.json), SHA-256
`5691589B94A678AFDFE0ACFB568024E3B172AB933840F2AEF8A075FFBA6FFA3D`.
It asks whether the receiver-local CCOUNT span from the last IQ record to the
pre-header marker is majority-consumed by the aggregate synchronous
`radioOff()` call in **one** Board C source-off capture. Board B remains
source-off, Board A idle, and custom TX/retries are forbidden. The `>0.5`
classification is fixed in advance. The source/disassembly audit identifies a
plausible shutdown-delay path, but the capture can measure only the aggregate
call's share of post-final-sample cleanup through the pre-header marker. This
is not the share of host command-to-`RX_BEGIN` latency; it cannot assign nested
SDK delays or explain the earlier `.2.2` host gate as a causal result. The
majority class may have low discriminatory value because source already
contains fixed delays. Source association and calibrated RF interpretation
remain **NOT-TESTED**.

The receiver host path now records required hosted-CI provenance before it can
open serial. If it has issued `RX PREPARE` and has not verified a valid
`RX_END radio=off`, it makes one `RX DISARM` attempt and requires the exact
radio-off acknowledgment plus fresh `.2.3 INFO/off`; it never retries the
capture. Focused affected-path verification passes **57/57** one-shot,
analysis, freeze, CI-receipt and finalizer tests and **76/76** source
association, flash/restore and RX-wire tests; Python compilation and
`git diff --check` pass. A whole-repository run was started but stopped in the
computational historical E4 timing/aperture-grid replay after about ten
minutes, with no failure reported before interruption.

The clean-source `.2.3` build passed at source commit
`7646698dd5026f3f882ef2e576b2abccaf12743c`; its stable receipt is
[`rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json`](../../evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json),
SHA-256 `A50382D49426BF5598DBCB1A06BB30466783999B68D0C3452F51F1E8739785D4`.
The target image remains 294,720 bytes, SHA-256
`E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88`; the
committed linked-map receipt passes with 34,152 bytes static headroom. The
finalizer now binds this receipt, and the offline workflow builds the exact
candidate before its receipt tests. The committed source freeze and three
exact-head hosted workflow passes are still pending; physical execution is
**NOT-RUN**.

The last live identity/off check is historical at 08:15Z: A/left COM21 rawburst
.13/off; B/middle COM12 TX .18 with `TG 0 0 0 0`, available shutdown
predicates and radio off; C/right COM24 rawburst .15/off. Board B TX-clock
readback remains unavailable. The 08:18Z passive inventory saw mapped CH340
COM12/21/24, unmatched COM28 and excluded S3-class COM16/27; COM28 and COM16/27
were not opened. The owner has reconfirmed all three Wemos cables connect to
this PC. See the dated [identity receipt](../../evidence/physical/receiver-inference-002/device-state-refresh-20261205T0815Z.json)
and [passive inventory](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T0816Z.json).
After exact-head CI, refresh selected A/B/C identity and off state before any
flash. The full 72-row source-association protocol remains **NOT-READY**.
PR #32 remains Draft/HOLD; no merge or auto-merge is authorized. Historical
checkpoints below remain dated records. Full detail is in
[RESULTS.md](RESULTS.md).
## Prior `.002` smoke recovery checkpoint — 2026-12-05 06:50Z (superseded)

The first pinned smoke invocation used the correct preflash identity receipt,
ROM receipt and exact `.2.2` flash/readback, but exited before opening serial or
creating its output directory. It rejected A/B because their INFO payloads omit
`serial_baud` (their receipt-level `host_baud` is 115200); it also required an
exact Board B `TG 0 0 0 0` field that the prior INFO-only baseline producer did
not collect. The exact initial exception and post-hoc root cause are retained
in [attempt.json](../../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/attempt.json)
and [analysis.json](../../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/analysis.json).

The runner now validates receipt-level host baud for every board, requires the
pinned A/B INFO fields to omit `serial_baud`, and requires Board C INFO to
report 460800. The selected Board B identity preflight now adds a bounded,
read-only `TX GATE?` query and records only the exact `TG 0 0 0 0` success;
it stops before opening Board C if that gate is wrong. The method's scientific
plan, thresholds, one-capture count and image are unchanged. The plan-freeze
hashes this wrapper, implementation and regression tests, the imported
`rawburst_capture.py` / `txcontrol.py` helpers and their focused tests. Its
receipt contract requires the exact Board B `INFO`, `TX GATE?` command order;
missing or reordered query evidence is rejected. All hash-bound text inputs
have canonical LF checkout rules. Earlier freezes are retained as
`research/iqest-source-association-002/plan-freeze-before-baseline-baud-fix-20261205.json`
and `research/iqest-source-association-002/plan-freeze-before-identity-helper-pin-20261205.json`.

The fresh candidate-role A/B/C preflight passed with A/.13/off, B/TX .18,
`TG 0 0 0 0`/off, and C/.2.2/off. Restoration receipt
[`restore-iqest-reader-smoke-blocked-20261205T0623Z.json`](../../evidence/physical/receiver-inference-002/restore-iqest-reader-smoke-blocked-20261205T0623Z.json)
reports ROM continuity PASS and exact 284,288-byte `.15` readback SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
Final identity/off receipt
[`device-state-after-reader-smoke-blocked-restore-20261205T0625Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-reader-smoke-blocked-restore-20261205T0625Z.json)
passes for A/COM21, B/COM12 and C/COM24. Board B TX-clock readback remains
unavailable; these are firmware readbacks, not independent RF-output
measurements. COM28 remains unmatched and unopened; COM16/27 remain unopened.

Fresh read-only state check at 06:41:49Z is retained in
[`device-state-refresh-20261205T064148Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261205T064148Z.json):
A/left COM21 is rawburst .13/off, B/middle COM12 is TX fixed .18 with exact
gate-off response and shutdown checks/off, and C/right COM24 is rawburst
.15/off. All report ESP8266EX/4 MiB. TX-clock readback remains unavailable.
The 06:42:21Z passive inventory
[`host-port-inventory-20261205T064221Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T064221Z.json)
lists CH340 candidates COM12/21/24, unmatched COM28 and excluded S3-class
COM16/27. It opened no endpoint and observed no radio state. These fresh
receipts are before the next hosted qualification; the physical smoke still
requires a new post-CI baseline and one-shot execution chain.

Local checks: **84/84** baseline identity, smoke runner, source-freeze and RX
reader tests PASS, followed by **70/70** rawburst-capture and TX-control helper
tests PASS; `freeze_iqest_source_association_002.py --verify`, Python
compilation and `git diff --check` PASS. At this checkpoint the source/evidence
batch is locally verified but exact-head hosted qualification is pending. Keep
PR #32 Draft/HOLD. Push the corrected branch, require exact-head push and PR
workflows to pass, then start a new run with a fresh `.15` baseline from the
gate-query-enabled identity tool, fresh ROM receipt and exact `.2.2`
flash/readback. Capture remains a single no-retry attempt with no source TX;
complete independent replay, restoration and final all-board off checks before
finalizing. The 06:50Z checkpoint was based on
`4037482b67365992fe03804d82d99104db5912c8`; record the actual pushed head in
the next run receipt.

## Previous `.002` runner integration checkpoint — 2026-12-05 05:59Z (superseded)

## Latest `.002` runner integration checkpoint — 2026-12-05 05:59Z

The source-pinned one-capture runner
[`qualify_iqest_reader_smoke_002.py`](../../tools/qualify_iqest_reader_smoke_002.py)
and fail-closed finalizer are integrated with the buffered `.2.2` reader and
its actual-SIGINT interruption tests. The stable freeze no longer stores a
movable execution-head field; it rechecks exact blobs, ancestry, firmware/build
identity, method and plan hashes. The independent read-only review verified
the runner's plan digest, freeze, pinned file hashes and readiness wording.
It found one stale interruption-receipt string, now corrected to describe the
already-integrated persistence path. A first post-refresh focused-suite run
found that the smoke runner's static plan digest had not been updated after a
readiness-text edit; the pin is corrected and the full focused 68-test suite
then passed.

The 05:53:31Z passive inventory is
[`host-port-inventory-20261205T055331Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T055331Z.json).
It lists COM12/21/24 as mapped CH340 candidates, COM28 as unmatched CH340,
and COM16/27 as excluded S3-class ports. No endpoint was opened and firmware
or radio state was not observed. The owner confirms all three Wemos USB data
cables are connected to this PC. The last INFO/off receipt remains the 03:01Z
historical result; it must be refreshed immediately before a later operation.
The preceding 05:49:20Z passive scan is also retained in
[`host-port-inventory-20261205T054920Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T054920Z.json)
and reported the same candidate map.

Next: commit the integrated source freeze and dated records, push the exact
branch head, and wait for both push and PR hosted
workflows. Only if both pass, positively identify and verify radio-off on A/B/C
using the selected mapped ESP8266 ports, then follow the frozen baseline, ROM
identity, exact `.2.2` flash/readback, one-capture, independent replay, `.15`
restoration and final all-board off checks. COM28 and COM16/27 stay unopened;
no TX is part of this smoke.

## Latest host interruption-safety batch — 2026-12-05

Commit `08020f5b5d5d448fca0fbe78640a17eb9a5c358d` makes ACK/BEGIN/RX_END lines
and capture chunks transactional until the caller has persisted them. On the
default Windows CLI path, Ctrl+C is deferred during a pyserial read until
returned bytes are buffered. If an RX ARM/PREPARE write was attempted without
an RX_END/off acknowledgment, the host runs verified DISARM and writes an
attempt receipt, including when the capture request was never sent. The
complete binary wire is staged to `.partial.s26wire` before offline decoding;
a successful decode promotes it to `.s26wire`. Focused `tests.test_rxwire`
passes 36/36, Python compilation passes, and `git diff --check` passes. New
tests cover Ctrl+C between serial-read return and buffer publication,
interrupted acceptance-line draining, and real `signal.raise_signal(SIGINT)`
during the separate RX_END read with exactly-once wire recovery and verified
cleanup. The tested guarantee is scoped to the `.2.2` early-ACK buffered path;
older non-early-ACK
captures still use raw pyserial. A second Ctrl+C during DISARM records cleanup
FAIL and leaves radio state unknown.

The refreshed candidate build receipt is
[`rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json),
SHA-256 `A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209`.
It binds the committed host source and reuses the unchanged ELF/image and
linked-memory receipt. Image SHA-256 remains
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`, size
294,304 bytes; linked static DRAM headroom remains 34,360 bytes. Target
execution remains NOT-RUN.

The fresh 05:24:14Z passive inventory is
[`host-port-inventory-20261205T052414Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T052414Z.json).
It found mapped CH340 candidates COM12/21/24, unmatched CH340 COM28 and excluded
S3-class COM16/27. It opened no endpoints and observed no radio state. The
owner confirms all three Wemos USB data cables are connected to this PC. The
documented left-to-right aliases remain A/COM21, B/COM12, C/COM24; COM28 remains
unmatched and unopened.

## Frozen method and completed result

[PLAN.json](PLAN.json) SHA-256:
`8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97`.
The method qualified the .2.2 early command-accept event, receiver-local CCOUNT
intervals, finite capture, independent replay and restoration under source-off
conditions. It did not command Board B TX or test signal association.

The second session is
[evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/).
All 12 rows passed the frozen gates. Host write-to-ACK interval min/median/max
was 169.4971/169.8322/170.5458 ms. Receiver-local accept-to-first-IQ CCOUNT
was 643,092/643,885/644,714 cycles; the nominal 160 MHz conversion is not RF
sample timing. The independent
[finalization receipt](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/finalization.json)
reports PASS and binds every row to the exact candidate, restoration and final
off state.

The preceding first session at
[source-off-20261205T014332Z](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/)
stopped INCONCLUSIVE at row 1 on the ACK receipt-schema mismatch. It remains
INCONCLUSIVE despite successful post-hoc replay; it is not relabeled or
replaced by the second session.

## Pinned firmware and last verified device state

Current candidate build receipt:
[`rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json),
source commit `ef84a74464d05ea9bed91eb7ca5c58a35484ef0f`, receipt SHA-256
`A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209`. Candidate
image is 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`. This
build receipt binds current host sources; firmware ELF and linked-memory
receipt are unchanged from the prior buffered-reader build.

The final verified restore state is
[device-state-after-command-accept-restore-20261205T0302Z.json](../../evidence/physical/receiver-inference-002/device-state-after-command-accept-restore-20261205T0302Z.json),
completed at 03:01:46Z: Board A/left COM21 rawburst .13 / off; Board B/middle
COM12 TX fixed .18 / gate-off / off; Board C/right COM24 rawburst .15 / off.
All identify ESP8266EX / 4 MiB. Board B TX-clock readback remains unavailable.
Board C restore exact readback SHA-256 is
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
These are the last observed states, not a guarantee against later changes.
The 02:56Z [passive inventory](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T025633Z.json)
listed CH340 COM12/21/24 and unmatched COM28, plus excluded COM16/27; only
COM21/12/24 were opened for selected ESP8266 INFO/off checks. The later
03:59:31Z [PnP inventory](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T035930Z.json)
again listed CH340 candidates COM12/21/24/28 and excluded COM16/27, opened no
endpoint, and observed no firmware or radio state. The owner confirms all three
ESP8266 USB data cables are connected to this PC. COM28, COM16 and COM27 remain
unopened. Obtain a fresh selected-board INFO/off receipt immediately before
any physical action.

## Prior host timing observation

The prior `.2.2` capture
recorded 10.0439 ms from complete `RX_ACCEPT_RAWREG` line read to first byte of
`RX_BEGIN_RAWREG`, then 3.1969891 s to complete that line, while receiver-local
CCOUNT capture span was 54.605525 ms. These are distinct host and receiver
clock domains and do not show an acquisition-duration defect. The one-capture
physical qualification must pass acquisition integrity, independent replay,
exact `.15` restoration and final all-board radio-off checks. The source-on 2 s
transfer gate remains NOT-TESTED.

## Repository and delivery status

The session ran from source head
`7d72ffb9fa8b54357389335a50e2e42041354f31`. Exact-head push workflow
[47468156466](https://github.com/techrote/SDR8266/actions/runs/47468156466)
and PR workflow
[47468160796](https://github.com/techrote/SDR8266/actions/runs/47468160796)
passed their Windows host suites and firmware matrices. New evidence and docs
must be committed and exact-head checks rerun before further physical work.
PR #32 remains OPEN Draft/HOLD on branch
`research/iqest-command-accept-timing-001`, based on PR #31's
`research/rawreg-source-association-001`. No merge or auto-merge is authorized.

## Next executable action

Integrate the `.002` runner's updated source/build pins. Commit evidence and docs,
push the exact PR #32 head, and require push and PR workflows to pass before
opening only A/B/C for fresh identity/off checks. Then run one source-off
buffered-reader capture using the pinned `.2.2` image, independently replay it,
restore C to `.15` with exact readback, and verify all A/B/C radios off. Stop at
the first failed gate; no retry and no custom TX. The source-on 2 s transfer
gate stays NOT-TESTED. R5 remains INCOMPLETE at 5/72 and its scientific score
remains NOT RUN. The completed `.2.2` 12/12 source-off result is protocol
qualification, not source-attribution evidence.

A separate rawreg C++/Python differential-conformance implementation is being
completed in worktree `C:\cyd-diviner\SDR8266-iqest-rawreg-differential-001`
on branch `research/iqest-rawreg-differential-001`; it has not been integrated
into PR #32. Keep that work independent and do not use it to alter this frozen
.2.2 session or image.

## Limits

Host ACK timing is `perf_counter_ns` serial API/read timing, not wire time.
CCOUNT intervals divided by nominal CPU frequency are CPU-local, not calibrated
RF sample timing or a shared clock. Application replay does not establish ROM
producer semantics, absolute RF level, sample rate, PLL scale or EIRP. Firmware
radio-off reporting and flash readback are not independent RF-output evidence.
