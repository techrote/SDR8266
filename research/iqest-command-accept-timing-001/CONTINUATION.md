# IQEST command-accept timing — active continuation

**Updated 2026-12-05 07:24Z.** Exact-head push and PR workflows
`47491479056` and `47491483850` both PASS at
`c88e388ed7468ea92bc0ad0272cdf4c9ca6cef40`. The corrected `.2.2` reader
smoke ran exactly one source-off capture. Capture integrity and independent
replay passed, but the unchanged R5 write-return-to-`RX_BEGIN` host gate failed
at **221.7916 ms / 200 ms**. The early `RX_ACCEPT` observation passed at
10.0744 ms. No source TX or retry occurred. Board C was restored to the exact
`.15` image and a fresh all-board identity/radio-off check passed. Overall
smoke disposition is **INCONCLUSIVE** for receiver qualification; source
association was **NOT-TESTED**. See the
[analysis receipt](../../evidence/physical/iqest-source-association-002/reader-smoke-001/20261205T0720Z/analysis.json)
and [physical results](RESULTS.md).

Latest device state: Board A/left COM21 rawburst .13/off; Board B/middle COM12
TX fixed .18 with exact `TG 0 0 0 0` and shutdown checks/off; Board C/right
COM24 rawburst .15/off. Board B TX-clock readback remains unavailable. The
passive inventory lists COM12/21/24 CH340 candidates, unmatched COM28, and
excluded S3-class COM16/27. COM28 and the S3 endpoints were not opened.

Do not retry the frozen `.2.2` smoke or change its 200 ms limit. The 487-byte
`RX_BEGIN` line accounts for 42.2682 ms at host observation, matching its
42.2743 ms 115200-baud 8N1 serialization model; first-byte latency remains
unlocalized. The next batch is a new `.2.3` receiver image at 460800 baud with
device-local `radioOff()` CCOUNT telemetry after RX_BEGIN, and a separate
frozen one-shot source-off method. This tests the predicted 190.1 ms completion
without changing the gate or RX_BEGIN line. The full 72-row source-association protocol remains
NOT-READY until its active executor/finalizer is frozen and the timing and
physical gates pass. PR #32 remains Draft/HOLD. The 06:50Z checkpoint below is
historical and superseded. Full detail and receipts are in [RESULTS.md](RESULTS.md).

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
