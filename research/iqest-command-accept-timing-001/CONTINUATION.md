# IQEST command-accept timing — active continuation

**Updated 2026-12-05.** The first `.2.2` source-off session is recorded as
**INCONCLUSIVE** in [RESULTS.md](RESULTS.md). A physical capture passed its
integrity and post-hoc replay gates, but the host ACK parser stopped the
12-capture method at row 01 because it expected the ACK at the wrong JSON
level. The bug is fixed in local commit `4b8202ca`; the first session remains
immutable and is not relabeled.

## Frozen method and scope

The unchanged method is [PLAN.json](PLAN.json), SHA-256
`8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97`.
It asks whether the `.2.2` early command-accept event, receiver-local CCOUNT
timing and finite capture gates operate across 12 sequential source-off rows.
It is not an RF calibration, source-association, sample-clock or geometry
experiment. Board B remains on its pinned TX fixed `.18` image with the gate
off; the procedure issues no TX commands. Stop at the first gate failure and
do not retry a row.

## Current device and repository state

The last positive all-board state is
[`device-state-after-command-accept-restore-20261205T014952Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-command-accept-restore-20261205T014952Z.json),
completed at 01:49:53Z: Board A/left COM21 rawburst `.13`/off, Board B/middle
COM12 TX fixed `.18`/off, Board C/right COM24 rawburst `.15`/off. Board B's
TX-clock readback remains unavailable. Board C restore passed exact full image
readback SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
These are historical observations for the next session; repeat passive
enumeration and positive identity/off checks immediately before hardware use.
Only the three known ESP8266 boards are in scope; leave COM16/COM27 S3s and all
unmatched endpoints unopened.

At 02:07:47Z, passive PySerial enumeration listed mapped CH340 candidates
COM12/21/24, unmatched CH340 COM28 and excluded S3-class COM16/27 in
[`host-port-inventory-20261205T020747Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T020747Z.json).
The WMI `Win32_SerialPort` query seconds earlier listed only the S3s, so use
PySerial for the fresh passive port map. Neither inventory opened ports or
updates the 01:49Z firmware/radio observation.

The parser, wire-count and restore-validator fixes are in commit
`4b8202ca066470aab42ab331edf2b5a59034ddd4`. Commit
`aae875e10328a110e564c931b2bb1892871334a0` adds the stopped-session closeout
tool and fixes saved-receipt hash-case, pre-restore candidate-preflight binding
and final-state host-baud validation; commit `241c1c5981e11c319f1b54b01a83e5ef27b48e56`
records the hash-linked closeout. Fifty-four focused tests pass, and the
offline closeout preserves INCONCLUSIVE session status. PR #32 is open
Draft/HOLD, based on PR #31's branch. Do not merge or enable auto-merge.

The original `.2.2` source-bound build receipt remains unchanged because the
physical session pins its hash. A fresh receipt for the corrected source is
[`evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json),
SHA-256 `A9CF56C63C0BF47DB9006D15FC8D4AF68D058F278804AECD0D9229498A2390C6`.
PlatformIO build and linked-memory gate PASS. The image remains 294,304 bytes,
SHA-256 `F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`;
target execution remains NOT-RUN.

## Next executable steps

1. Commit the new build receipt and its result reference; preserve the original
   receipt pinned by the first session.
2. Push the branch and require both exact-head push and PR qualification
   workflows to pass, including their Windows host suite and firmware matrix.
   Resolve failures before opening a board.
3. Re-enumerate Windows serial endpoints passively. Positively identify A/B/C
   on the live port map using INFO and shutdown predicates; do not open S3 or
   unmatched endpoints.
4. Create a new, timestamped source-off session directory. Use the same frozen
   profile and thresholds in `PLAN.json`; this is a new session after fixing a
   host gate defect, not a continuation or relabel of the stopped session.
   Flash only the exact source-bound `.2.2` candidate to Board C with full
   readback, keep A/B off, and stop at the first failed or incomplete gate.
5. In every outcome, disarm Board C, obtain the fresh candidate-role
   pre-restore A/B/C off receipt, restore the pinned rawburst `.15` image with
   that separate preflight and exact candidate flash receipt, verify readback,
   and collect a fresh all-board INFO/off receipt. For 12/12 passing rows run
   `finalize_iqest_command_accept_timing.py` with the candidate-role preflight;
   for a stopped FAIL/INCONCLUSIVE batch run
   `closeout_iqest_command_accept_timing.py` with the same preflight. The latter
   preserves the session result while binding successful restoration. End
   with source-off and receiver-off verified.
6. If and only if all 12 rows and restoration finalization pass, freeze a new
   `.2.2` source-association protocol that preserves R5's scientific gate,
   thresholds and controls. R5 remains INCOMPLETE (5/72), with its score
   NOT-RUN; do not change it or substitute its `.2.1` receiver pin.

## Limits

Host ACK timing is `perf_counter_ns` serial API/read timing, not wire timing.
CCOUNT intervals are CPU-local under the nominal CPU setting, not calibrated RF
sample timing. Raw-register application replay reproduces the saved arithmetic
but does not establish the ROM producer's semantics, ADC interpretation,
absolute RF level or sample-rate scale. Firmware radio-off reporting is not an
independent RF-output measurement.
