# IQEST command-accept timing — active continuation

**Updated 2026-12-05 03:02Z.** The distinct second source-off session completed
PASS (12/12) under the unchanged frozen method. The first session remains
INCONCLUSIVE and immutable. Full details and links are in [RESULTS.md](RESULTS.md).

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

Candidate build receipt:
[evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json),
source commit `241c1c5981e11c319f1b54b01a83e5ef27b48e56`, receipt SHA-256
`A9CF56C63C0BF47DB9006D15FC8D4AF68D058F278804AECD0D9229498A2390C6`. Candidate
image is 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.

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
COM21/12/24 were opened for selected ESP8266 INFO/off checks. COM28, COM16,
and COM27 remain unopened.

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

Implement a separately named .2.2 source-association plan and freeze that keeps
R5's source, schedule, statistical gate, thresholds and controls unchanged while
using the newly qualified early accept/header endpoints. Do not mutate or score
R5: it remains INCOMPLETE at 5/72 and the scientific score is NOT RUN. Run the
new freeze's synthetic/replay gates and exact-head CI before another physical
source-on session. The `.2.2` source-off PASS is protocol qualification, not
source-attribution evidence.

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
