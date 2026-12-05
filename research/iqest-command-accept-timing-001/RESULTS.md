# IQEST command-accept timing — physical qualification

## Exact-head CI receipt timestamp correction — 2026-12-05

All six hosted jobs passed on exact head `e104f5bbc36471a306d3ac4997a61c6ab8243343`:
push qualification run `47524105179`, PR qualification run `47524108952`, and
offline laboratory run `47524109067` on Ubuntu and Windows. The receipt writer
then exposed a real API/test-fixture mismatch: GitHub's workflow-run list
objects contain `updated_at` but no `completed_at`, while the job objects
contain actual `completed_at` timestamps. The revised receipt writer queries
each exact workflow run's jobs, requires the expected job names and successful
terminal state, and records each job ID and completion timestamp. The run
completion bound is the latest completion among its required jobs; fractional
seconds remain preserved. Regression coverage now rejects a missing job, a
failed job, and a missing completion timestamp. The focused CI receipt, freeze,
candidate-flash, capture and finalizer suites pass **75/75**; the CI receipt
subset also passes **9/9** after the final source edit. Commit `ffe69355`
contains the fix. Its one-shot freeze refresh passes with pinned source count
52 and unchanged plan SHA-256
`3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0`. The
refreshed freeze receipt is committed and exact-head hosted qualification is
pending. No physical operation was performed and no one-shot attempt lock was
created.

## RX 0.2.3 exact-source build receipt refresh — 2026-12-05 11:24Z

After the Linux tool-name fix was committed at `9b196b2e`, the exact isolated
`.2.3` PlatformIO environment built successfully on Windows with the pinned
ESP8266 platform, framework and Xtensa package. The image remains 294,720 bytes
with the prospectively fixed SHA-256
`E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88`. A fresh
linked-map qualification passes with 34,152 bytes of static headroom, and the
refreshed build receipt binds the current qualifier source at commit
`9b196b2e`. Its receipt SHA-256 is
`806894539DD248A8A88CD99348EFF3545ADEE4B428D4623CB2CFA7879B6C3854`.

The prior receipt and source freeze are preserved at
[`rx-iqest-raw-register-0.2.3-160mhz-diagnostic-source-7646698.json`](../../evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic-source-7646698.json)
and [`rawreg-023-one-shot-freeze-before-linux-toolchain-repair-20261205.json`](rawreg-023-one-shot-freeze-before-linux-toolchain-repair-20261205.json).
The finalizer now pins the refreshed receipt. Its focused finalizer, freeze and
toolchain-name tests pass **24/24** with compilation and whitespace checks. The
one-shot source freeze has now been generated from clean commit
`46f7bdcdecc0af4998d10ef25544bc1f608f9fe7`; all 52 pins pass generation and the
frozen plan SHA is unchanged. The freeze and current continuation are ready to
commit. The next hosted gate requires all six push, PR and two-platform offline
jobs on the same exact head. No device was accessed; target execution remains
**NOT-RUN**.

## Exact-head CI repair — local verification complete, hosted gate pending — 2026-12-05 11:12Z

The first guarded push exposed two software-qualification issues. Push and PR
workflow runs `47510646176` and `47510650403` failed because the `.2.3` build
qualifier required Windows `.exe` filenames on Linux; the build itself and its
linked-memory qualification had passed. Offline run `47510650449` failed in
the historical `.002` checks: one test assumed a `NOT-INTEGRATED` reader status
required its source commit to be absent from history, and the saved protocol
freeze was stale after the current identity preflight and regression test were
added to the post-build operational source pin.

The qualifier now selects platform-specific Xtensa executable names, with
Windows and Linux regression coverage. The `.002` check now treats ancestry
and source/test hash matches as separate integration conditions. The
post-build pin includes the current identity preflight and its test at
`d744c088a5e96652dc278a631c4fa531d8a7b04c`; its scientific plan SHA-256 remains
`8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA`.
The refreshed `.002` freeze verifies. The affected local suites pass **73/73**,
Python compilation passes, and `git diff --check` passes. Hosted qualification
for the repaired source has not run yet. No board was opened, reset or flashed
for this repair. Next: refresh the RXRAWREG source freeze from the clean
committed code, push it, and require all push, PR and two-platform offline jobs
on that exact head before the single fixed capture.

## RXRAWREG-023 execution-guard hardening — 2026-12-05 10:28Z

The source-off receiver-local `radioOff()` diagnostic remains the selected
one-shot experiment. Before physical execution, the following guard defects
were closed:

- The serial-capable capture API now derives authority from the committed
  source-freeze, live exact-head CI, pinned build receipt, passing candidate
  flash/readback receipt, and its linked baseline/ROM/source-off receipts.
  It does not accept caller-constructed provenance mappings.
- The receiver entry point and offline finalizer require the canonical
  `capture-001` receipt path and experiment-wide attempt-lock path. The lock is
  still created exclusively before receiver-port validation or serial access.
- GitHub `completed_at` values retain microsecond precision through both CI
  receipt creation and freeze validation. A fractional same-second chronology
  test rejects a baseline that predates CI completion.
- Candidate flashing limits the immediate ROM query to 10 seconds, then repeats
  the live A/B source-off check. The later check must postdate ROM identity and
  be no more than 15 seconds old at write start; a stale check blocks the write.

The fixed scientific gates and result interpretation are unchanged. The plan
is revision 3, SHA-256
`3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0`. Focused
local verification passes **110/110** tests across capture, analysis,
finalization, CI/freeze, candidate flash, ROM recovery and restoration. No
physical endpoint was opened for this batch. The source freeze and exact-head
hosted workflows are pending; physical execution is **NOT-RUN**. See the active
[continuation record](CONTINUATION.md) for the single next execution sequence.

## `.002` buffered-reader source-off smoke — timing gate failed; restored — 2026-12-05 07:24Z

### Qualification and controlled execution

Exact-head hosted checks passed before device access. Push workflow
`47491479056` and PR workflow `47491483850` both passed at
`c88e388ed7468ea92bc0ad0272cdf4c9ca6cef40`; firmware and Windows host jobs
passed. The fresh passive [PnP inventory](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T071959Z.json)
listed mapped ESP8266 CH340 candidates COM12/21/24, unmatched CH340 COM28,
and excluded S3-class COM16/27. It opened no endpoint. The fresh
[identity/off baseline](../../evidence/physical/receiver-inference-002/device-state-before-iqest-reader-smoke-20261205T071959Z.json)
passed for Board A/left COM21 rawburst .13 at 80 MHz, Board B/middle COM12 TX
fixed .18 at 80 MHz with `TG 0 0 0 0` and the available shutdown predicates,
and Board C/right COM24 rawburst .15 at 160 MHz. All identified ESP8266EX / 4
MiB and reported radio-off. Board B TX-clock readback remains unavailable.
COM28 and both S3 endpoints stayed unopened.

A read-only [Board C ROM identity](../../evidence/physical/receiver-inference-002/rom-identity-before-iqest-reader-smoke-20261205T0720Z.json)
passed. The pinned `.2.2` image was flashed to Board C and the full
294,304-byte readback passed at SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.
The [one-shot session](../../evidence/physical/iqest-source-association-002/reader-smoke-001/20261205T0720Z/session.json)
issued exactly one source-off capture, no TX command, and no retry.

### Gate results

The receiver returned a complete raw capture with `acquisition_integrity=PASS`
and radio-off before serial transfer. The host observed `RX_ACCEPT_RAWREG`
10,074,400 ns after command-write start, passing its frozen 200 ms gate. The
unchanged R5 endpoint from CAPTURE write API return through complete
`RX_BEGIN_RAWREG` line observation measured **221,791,600 ns**, exceeding its
frozen 200,000,000 ns limit by 21,791,600 ns. These are host API and line-read
timestamps, not wire timestamps. No threshold was changed after observing the
result.

The measured `RX_BEGIN_RAWREG` header was first observed 179,523,400 ns after
the write API returned, then completed 42,268,200 ns later. The header is 485
ASCII bytes plus CRLF (487 UART bytes). At 115200 baud, 8N1 serialization
predicts 42,274,306 ns, within about 6 microseconds of the host-observed
interval. This closely explains the final line-completion segment; it does
not explain the time until the first byte. If the first-byte observation
remained unchanged, 460800 baud predicts a 10,568,576 ns header and about
190,091,976 ns total, around 9.9 ms inside the same gate. This is a transport
model prediction, not a physical result; a new receiver image and frozen
one-shot experiment are required to test it.

The device-local CCOUNT data report 4.0299 ms from command acceptance to first
IQ, then 54.5925 ms from first to last IQ at the firmware-reported 160 MHz.
These cycle-derived values cannot be subtracted from host `perf_counter_ns`
timestamps as though they shared a clock. Pinned source order in
[`rawreg_main.cpp`](../../specimens/rx/src/rawreg_main.cpp#L287) shows
`acquire()` turns the radio off and checks the predicate before
`capture()` emits `RX_BEGIN_RAWREG`. The pinned local PlatformIO package
`framework-arduinoespressif8266@3.30102.0` implements the Wi-Fi mode change as
an asynchronous transition with an `esp_delay(..., 100)` polling interval;
`forceSleepBegin()` also enters/validates off mode and delays 10 ms, followed
by the receiver's 3 ms delay. That path is a plausible source of the delay to
the first header byte, but its duration was not bracketed in this capture.
This remains a hypothesis, not a measured cause.

Independent replay passed: 1,024 raw-register records / 12,288 bytes, 64 exact
IQ outputs, 16 exact E4 stride outputs, 27 valid S26B frames, zero CRC errors,
and zero sequence gaps. The capture receipt itself passed; its row failed
solely because of the frozen R5 host timing gate. The raw capture and
[independent replay receipt](../../evidence/physical/iqest-source-association-002/reader-smoke-001/20261205T0720Z/capture-01.replay.json)
are retained unchanged. The [machine analysis](../../evidence/physical/iqest-source-association-002/reader-smoke-001/20261205T0720Z/analysis.json)
binds them to the input, restoration and final-state receipt hashes.

The runner explicitly disarmed Board C and its post-capture A/B/C preflight
passed. The pinned `.15` restoration passed ROM continuity and full 284,288-byte
readback at SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. A fresh
[final identity/off check](../../evidence/physical/receiver-inference-002/device-state-after-iqest-reader-smoke-restore-20261205T0724Z.json)
passed: A/.13/off, B/TX .18/gate-off/off, and C/.15/off. No custom TX or
independent RF-output measurement occurred.

**Overall smoke: INCONCLUSIVE for receiver qualification; RX_BEGIN timing
gate: FAIL; acquisition integrity: PASS; independent replay: PASS; restoration
and final off: PASS. Source association: NOT-TESTED.** The CCOUNT-derived
capture-duration value remains an internal nominal diagnostic; it does not
calibrate the RF sample clock or identify an RF observation model. The full
72-row source-association protocol remains NOT-READY. Do not retry this frozen
one-shot `.2.2` smoke or alter its timing threshold. The next bounded test is
a new `.2.3` image at 460800 baud, with CCOUNT timing around `radioOff()` and
header setup reported after the existing RX_BEGIN gate, under a separately
frozen source-off one-shot method. This tests the transport prediction and
measures the shutdown path without changing the 200 ms gate or the RX_BEGIN
line. The earlier 06:50Z pre-capture block is preserved below and was not an
acquisition or RF failure.

## Prior `.002` buffered-reader runner integration checkpoint — 2026-12-05 05:59Z (historical; superseded)

**Source integration and focused verification: PASS; physical smoke: NOT-RUN.**
The one-capture `.2.2` source-off runner and finalizer are integrated with the
buffered reader, interruption-retention tests and stable source freeze. An
independent read-only review found no remaining readiness blocker and verified
the runner plan digest, freeze and pinned source hashes. The freeze validator
passes. Focused tests for the `.002` freeze, one-capture runner and RX reader
pass **68/68**. The first post-edit run correctly caught a stale hard-coded
smoke-plan digest after a readiness sentence changed; the digest was updated,
the freeze regenerated, and the full focused run then passed.

The latest passive Windows PnP inventory is
[`host-port-inventory-20261205T055331Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T055331Z.json).
It lists COM12/21/24 as mapped CH340 candidates, unmatched CH340 COM28 and
excluded S3-class COM16/27. The CH340 bridge type does not identify COM28's
attached board. No serial port was opened; the receipt does not
observe firmware or radio state. The owner confirms that all three Wemos USB
data cables are connected to this PC. The last live all-board INFO/off receipt
is 03:01Z and remains historical until refreshed.

Exact-head push and PR workflows remain pending. Physical execution is still
NOT-READY until both workflows pass, followed by a fresh selected A/B/C
identity/off check and the frozen baseline, Board C ROM identity,
`.2.2` flash/readback, one-capture, independent replay, `.15` restoration and
final all-board off sequence. No port was opened and no RF operation occurred
in this checkpoint. This integration does not qualify the full 72-row
active-source executor or the TX START-to-capture-return 2 s gate.

## Buffered host-reader implementation checkpoint — 2026-12-05 04:02Z

The previous `.2.2` source-off capture showed a large host-side gap after the
receiver-local finite capture: `RX_BEGIN_RAWREG` began 10.0439 ms after the
complete `RX_ACCEPT_RAWREG` line was read, but its full line took 3.1969891 s
to complete at the host. The receiver CCOUNT capture span was 54.605525 ms.
These observations use different clocks. The host values are serial API/read
observations and do not measure wire time; the CCOUNT span is CPU-local and is
not RF sample timing.

The capture-scoped buffered serial reader was committed as `7942c751`. It uses
bulk reads and retains bytes read ahead across textual header and binary-frame
boundaries, while recording host observation times. It changes no firmware and
does not alter the `.2.2` image. A fresh `.2.2` build receipt from clean source
commit `434a3750` is
[`rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-434a3750.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-434a3750.json),
SHA-256 `CC748C3827517646B62E8581B4DAE7A216A450B3E8E6151711BAC1AF9D1C3A0A`.
The exact candidate remains 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`. The
refreshed memory-map receipt passes and records 34,360 bytes static headroom.
Focused local tests pass 52/52; `git diff --check` passes. Hosted CI for the
updated PR head and physical buffered-reader qualification have not run yet.

A separate one-capture source-off qualification is being prepared. It will
preserve the existing 200 ms accept deadline, separately evaluate the early
accept and post-acquisition header endpoints, check finite acquisition and
independent replay, and require exact `.15` restoration and final all-board
radio-off observations. It will not command TX. The frozen 2 s source-on
transfer gate remains NOT-TESTED. The passive [PnP inventory](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T035930Z.json)
at 03:59:31Z shows CH340 candidates COM12/21/24/28 and excluded S3-class
COM16/27; it opened no serial endpoint and provides no firmware identity or
radio state. The owner confirms all three ESP8266 USB data cables are attached
to this PC. Reidentify A/B/C immediately before any device operation.

## Completed source-off qualification — second session, 2026-12-05 03:01Z

**Completed result: PASS (12/12 rows).** This is a new session after the first
session stopped INCONCLUSIVE at row 1 on a host receipt-parser mismatch. The
first session and its post-hoc replay remain immutable and INCONCLUSIVE; this
run neither replaces nor retries its row.

### Method, roles and pinned inputs

The unchanged preregistered method is [PLAN.json](PLAN.json), SHA-256
`8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97`. The
question was whether the 0.2.2 early accept event, receiver-local CCOUNT timing,
finite capture, independent replay, and stop/restore path pass across 12
sequential captures with no commanded source. No TX command was issued. Board A
(left, COM21) remained rawburst 0.1.3/off; Board B (middle, COM12) remained TX
fixed 0.1.18 with gate/window stopped and radio off; Board C (right, COM24) ran
the 160 MHz raw-register 0.2.2 receiver at 115200 baud during acquisition.
The frozen fixture was 31 cm antenna-centre spacing and 29 cm board-edge gap,
with aligned antenna traces and boards facing down; the nearby steel rail and
parallel high-current cable remain unmeasured covariates.

The clean-source build receipt is
[evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json),
SHA-256 `A9CF56C63C0BF47DB9006D15FC8D4AF68D058F278804AECD0D9229498A2390C6`.
The flashed image was 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`; the
full-image flash readback passed. Fresh baseline INFO/off, ROM identity, flash,
pre-capture preflight, and candidate-role pre-restore preflight receipts are
linked in the [second session bundle](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/).

### Fixed-gate results

All 12 captures passed the host ACK deadline, CCOUNT checks, finite acquisition
integrity, frame counts/CRCs, capture-time transform, independent saved-wire
replay, and transfer deadline. Each delivered 64 IQ outputs, 1,024 raw-register
records (12,288 bytes), and 16 E4 outputs in 27 valid frames (25 raw-register
frames plus IQ and E4); there were zero CRC errors, sequence gaps, or estimated
drops. The per-capture wire files are 13,421 bytes each and are retained with
the decoded streams, sidecars, capture receipts, and replay reports.

| Measure | Minimum | Median | Maximum |
|---|---:|---:|---:|
| Host write-start to complete ACK line | 169.4971 ms | 169.8322 ms | 170.5458 ms |
| Receiver CCOUNT accept-to-first-IQ | 643,092 cycles | 643,885 cycles | 644,714 cycles |
| Same CCOUNT interval at nominal 160 MHz | 4.0193 ms | 4.0243 ms | 4.0295 ms |
| Receiver CCOUNT capture span | 54.6046 ms | 54.6135 ms | 54.6314 ms |
| Finite frame transfer elapsed | 0.2189 ms | 0.5687 ms | 5.5128 ms |

Host timings are serial API/read observations, not wire timing. CCOUNT values
are receiver CPU-local application intervals divided by the nominal CPU setting;
they are not calibrated RF sample times or a shared clock.

The runner kept `session.json` in IN_PROGRESS after capture completion while
restoration was still required. The separate [finalization.json](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/finalization.json)
reports PASS, validates all 12 rows, and binds the plan, candidate build/flash,
restore, and final all-board state. The [candidate-role pre-restore preflight](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/candidate-role-pre-restore-20261205T0300Z.json)
passed before restoration.

### Restoration, verification and interpretation

Board C was restored to rawburst 0.1.5 at 160 MHz / 460800 baud. Its exact
284,288-byte full readback passed at SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; the
restore tool's separate live Board A/B source-off check also passed. The fresh
[final A/B/C INFO/off receipt](../../evidence/physical/receiver-inference-002/device-state-after-command-accept-restore-20261205T0302Z.json)
passed at 03:01:46Z: A/.13, B TX/.18 gate-off, and C/.15 all reported
ESP8266EX / 4 MiB and radio off. Board B TX-clock readback remains unavailable.
No controlled TX was commanded.

Exact-head push and PR workflows passed on the experiment head
`7d72ffb9fa8b54357389335a50e2e42041354f31`: [push workflow 47468156466](https://github.com/techrote/SDR8266/actions/runs/47468156466)
and [PR workflow 47468160796](https://github.com/techrote/SDR8266/actions/runs/47468160796),
including Windows host discovery and ESP8266 firmware builds. The subsequent
evidence/documentation commit must be requalified at its own exact head before
another physical operation. A separate local full-discovery run was stopped
after hosted qualification passed to remove host load before timing; it is not
claimed as a local suite pass.

This establishes command/capture protocol conformance for this setup only. It
does not test controlled-source association, physical IQ_EST meaning beyond the
implemented application transform, RF output, absolute signal level, sensitivity,
bandwidth, spectrum, RF sample rate, PLL calibration, or causal geometry/cable
or rail effects. Preserve R5 as INCOMPLETE at 5/72 with its scientific score
NOT-RUN and frozen thresholds unchanged.

## Session outcome — 2026-12-05 01:43Z

**Result: INCONCLUSIVE.** The first session stopped at capture 01 because the
host replay gate looked for `rx_accept_line` at the top level of the capture
receipt, while the actual receipt schema stores it at
`measurements.rx_accept_line`. The physical operation, receiver response, and
saved capture were not lost; the qualification program correctly stopped
because it could not complete its predeclared independent gate. Captures 02–12
were not attempted. Do not relabel this session PASS or treat the later replay
as a retroactive completion.

The frozen method is [`PLAN.json`](PLAN.json), SHA-256
`8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97`.
It required 12 sequential source-off captures and specified stop-at-first-gate
failure with no row retries. This is an acquisition/host-protocol qualification,
not a source-association, RF-calibration, sample-clock, geometry, or statistical
repeatability study.

## Configuration and controls

The session receipt is
[`session.json`](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/session.json),
SHA-256 `73D3203CDB94788124D10E50D4663751CFC22F36966D8140E610D32E23C40A68`.
It records `controlled_tx_commanded=false` and pins Board A/left as an idle
rawburst 0.1.3 control at 80 MHz / 115200 baud, Board B/middle as TX fixed
0.1.18 at 80 MHz / 115200 baud with gate-off response `TG 0 0 0 0`, and
Board C/right as the 0.2.2 raw-register receiver at 160 MHz / 115200 baud.
Only Board C received capture commands. The frozen capture profile was channel
1, 64 IQ outputs, window 11, decimation 16, fixed gain, centered PLL, a 5 s
frame-transfer limit and a 10 s post-acquisition-header deadline.

Fresh A/B/C identity/off evidence is in
[`device-state-refresh-20261205T014022Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261205T014022Z.json),
the Board C ROM identity in
[`rom-identity-20261205T014034Z.json`](../../evidence/physical/iqest-command-accept-timing-001/rom-identity-20261205T014034Z.json),
and candidate flash/readback in
[`candidate-flash-20261205T014110Z.json`](../../evidence/physical/iqest-command-accept-timing-001/candidate-flash-20261205T014110Z.json).
The candidate image was 294,304 bytes, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.
The capture-time candidate preflight passed before the failed gate; no source
transmission was commanded.

## Capture 01 and post-hoc replay

The original capture receipt is
[`capture-01.capture.json`](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/capture-01.capture.json),
SHA-256 `AD7A771BA95944EF927ADDDC1B7B1EFF133648693F9ED15BAF99D5F3E99ED567`.
The raw finite wire is
[`capture-01.s26wire`](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/capture-01.s26wire),
13,421 bytes, SHA-256
`FDE7736B4D6D9A5C1CE2D5F778ADAB39FF8294686F48A65D4F0FF485BC018C09`.
The capture reports 64 IQ outputs, 1,024 raw IQ_EST register words (12,288
bytes), 16 E4 stride outputs, 27 valid frames total (25 raw-register plus one
IQ and one E4 frame), zero CRC errors, zero sequence gaps/drops, and exact
capture-time application-transform replay.

After correcting only the host parser, independent saved-wire replay passed in
[`capture-01.rawreg-replay-posthoc.json`](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/capture-01.rawreg-replay-posthoc.json),
SHA-256 `D40EB031D928F8D9D726E3A1A6030A0CAC34B1927EBB1463768847CF1A8C7B24`.
The replay reports a matching transform and wire hash. The observed host
write-start to complete ACK-read interval was 170,235,600 ns using
`perf_counter_ns`; it is a host serial API/read observation, not wire time.
The receiver-local ACK-to-first-IQ delta was 644,626 CCOUNT cycles (4.0289 ms
at the configured nominal 160 MHz), with 63 valid positive modular output
intervals and a 54.617 ms CCOUNT-derived capture span. These CPU-local values
do not calibrate RF sample timing or the nominal sample-rate/PLL scale.

## Restoration and final state

Board C was disarmed and restored to the pinned rawburst 0.1.5 image. The
restore receipt
[`command-accept-restore-20261205T0148Z.json`](../../evidence/physical/receiver-inference-002/command-accept-restore-20261205T0148Z.json)
passed ROM identity matching, write verification and exact 284,288-byte full
readback, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. The
final all-board INFO/off receipt
[`device-state-after-command-accept-restore-20261205T014952Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-command-accept-restore-20261205T014952Z.json)
passed at 01:49:53Z: A/COM21 rawburst 0.1.3/off, B/COM12 TX fixed 0.1.18/off,
and C/COM24 rawburst 0.1.5/off. Board B's TX-clock readback remains
unavailable; firmware shutdown predicates do not independently measure RF
output. No custom TX was commanded.

## Host port inventory after restoration

Passive PySerial inventory at 02:07:47Z is
[`host-port-inventory-20261205T020747Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T020747Z.json).
It listed CH340 candidates COM12/21/24, unmatched CH340 COM28, and excluded
ESP32-S3-class COM16/27. It opened no serial endpoints, so it does not refresh
firmware or radio state. A Win32 `Win32_SerialPort` enumeration seconds
earlier, preserved in
[`host-port-inventory-20261205T020726Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T020726Z.json),
listed only COM16/27 and omitted the CH340 devices that PySerial found. This
host-enumeration discrepancy is why the next preflight must use the repository's
validated PySerial path and positively query only the mapped ESP8266 boards;
COM28 remains unmatched and must remain unopened.

## Implementation fixes and verification

Commit `4b8202ca066470aab42ab331edf2b5a59034ddd4` fixes three independently
reproduced host-side defects:

1. Replay now reads the ACK from `measurements.rx_accept_line` and rejects a
   conflicting duplicate rather than requiring a nonexistent top-level field.
2. Qualification derives the finite-frame count from the shared 42-record
   wire limit (1,024 records = 25 raw frames plus two application frames),
   instead of requiring inconsistent hard-coded 4/2 counts alongside 12,288
   raw bytes.
3. Restore validation checks the actual identity receipt's shutdown predicates
   instead of requiring a `gate_response` field that INFO-only receipts do not
   contain. Candidate preflight still checks the exact gate-off response.

The closeout follow-up adds an explicit stopped-session receipt and fixes three
more source/receipt mismatches found when applying it to the saved evidence:

4. SHA-256 comparisons accept upper- or lowercase hexadecimal while still
   requiring exactly 64 valid hex digits; the captured raw-wire field is
   lowercase.
5. Restoration validation now binds the separate candidate-role pre-restore
   preflight by its own path/hash and time bracket. The runner's post-capture
   candidate preflight is a different receipt and cannot stand in for it.
6. Final all-board baud validation reads `host_baud` from the identity receipt;
   firmware status does not report `serial_baud` for every restored profile.

The new
[`closeout.json`](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/closeout.json),
SHA-256 `D6CA92687C9F61E3F99B6C8D5331258AD231DE979128F25E8F205DF86C2DB864`,
has `closeout_result=PASS`, `session_result=INCONCLUSIVE`,
`restoration_result=PASS`, and binds the final all-board off observation at
01:49:53Z. It explicitly says current hardware state was not rechecked after
that receipt; passive enumeration does not refresh device state.

Focused regression set: 54 tests passed across stopped-session closeout,
restore-v2, raw replay, command-accept finalization and qualification. The
offline closeout command passed on the retained session/restore/status
receipts. Python compilation and `git diff --check` passed. The broader local
suite remains INCONCLUSIVE from the earlier interrupted discovery run.
Exact-head push and PR qualification are required for the final pushed head;
the current pending run must be refreshed after this continuation correction.

The session's original `.2.2` build receipt remains immutable because the
session, candidate-flash receipt and restoration receipt pin its hash. A new
receipt was generated from clean source commit `241c1c5981e11c319f1b54b01a83e5ef27b48e56`:
[`rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json),
SHA-256 `A9CF56C63C0BF47DB9006D15FC8D4AF68D058F278804AECD0D9229498A2390C6`.
The PlatformIO build and linked-memory gate PASS. The image remains 294,304
bytes with SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`; require
that exact identity or stop. The build receipt's target execution remains
NOT-RUN; final exact-head hosted CI and the next live preflight remain pending.

## Next execution gate

Keep this first session immutable and INCONCLUSIVE. The capture bundle, closeout
implementation and clean-source build receipt are committed. Push the final
result head and require both push and PR qualification workflows to pass at that
exact SHA, including the Windows host suite and firmware matrix. Then
re-enumerate and positively identify only A/B/C, obtain a fresh A/B/C INFO/off
preflight, and run a new separately identified 12-row source-off qualification
with the same frozen plan, profile and thresholds. The second run is a new
session after correcting a host gate defect; it does not replace or retry a row
in this stopped session. Stop at the first failed gate. Regardless of outcome,
disarm Board C, use a fresh candidate-role pre-restore preflight to bind the
pinned rawburst 0.1.5 restoration, read it back exactly and verify all three
radios off. Run the all-pass finalizer only for 12/12 passing rows; for a
stopped session use the closeout tool so experiment outcome and restoration
status remain separate.

Only if all 12 records and the restoration finalizer pass should the next
physical batch be a separately frozen `.2.2` source-association method. Preserve
the R5 gate, source, control schedule and thresholds unchanged; `.2.1` R5
remains INCOMPLETE at 5/72 and its scientific score remains NOT RUN.

## Host interruption-retention qualification — 2026-12-05

### Implementation result — PASS; physical execution — NOT-RUN

The committed host reliability change is
[`08020f5b5d5d448fca0fbe78640a17eb9a5c358d`](https://github.com/techrote/SDR8266/commit/08020f5b5d5d448fca0fbe78640a17eb9a5c358d).
The buffered reader retains response lines and capture chunks until their
callers persist them, defers default-main-thread Ctrl+C until bytes returned
from pyserial have been published into the retained queue, and recovers pending
bytes before the serial session closes. A receiver ARM/PREPARE attempt with no
verified RX_END/off acknowledgment now invokes verified DISARM and records an
attempt receipt even if no capture request was sent. After RX_END, the complete
binary wire is staged as `.partial.s26wire` before offline decode; successful
completion promotes that staged file to `.s26wire`. A decode-time
KeyboardInterrupt writes an attempt receipt and preserves the staged wire.

Focused `python -m unittest tests.test_rxwire` passes **34/34**. Python
compilation and `git diff --check` pass. The `.2.2` PlatformIO environment
builds successfully. The source-bound
[`build receipt`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json)
passes with the unchanged ELF/image and linked-memory receipt: 294,304-byte
image SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55` and
34,360 B linked static DRAM headroom. The build receipt is not target execution;
firmware flashing/capture with this reader remains NOT-RUN.

The latest passive inventory is
[`host-port-inventory-20261205T051041Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T051041Z.json).
It lists COM12/21/24/28 as CH340 candidates and COM16/27 as excluded S3-class
ports. No endpoint was opened, and this scan does not observe firmware or radio
state. The owner confirms all three Wemos USB data cables are attached to this
PC. Historical left-to-right reconnect records identify A/COM21, B/COM12,
C/COM24; COM28 remains unmatched. Fresh INFO/off preflight is still required
immediately before operation. Hosted exact-head CI and the integrated frozen
runner remain pending before the one-capture source-off physical smoke. No
source-on 2 s gate or controlled TX was run.

This host test proves retention for the default Windows CLI SIGINT path and
the injected interruption cases; it does not prove recovery of bytes still in
flight outside host buffers, calibrated RF acquisition, or output from the
receiver. A second interrupt during DISARM is retained as cleanup FAIL, with
radio state unknown.

### Read-to-buffer, interrupted-line and RX_END regressions — 2026-12-05 05:24Z

The interruption tests cover Ctrl+C after `serial.read()` has consumed and
returned bytes but before segment publication; Ctrl+C during an
`RX_ACCEPT_RAWREG` line read followed by draining acceptance/header bytes into
partial wire; and a real `signal.raise_signal(SIGINT)` during the separate
RX_END read. The RX_END integration fixture asserts the partial wire contains
the frame stream and exactly one `RX_END radio=off` line, the drain receipt
reports PASS, and verified cleanup runs. The focused RX host suite passes
**36/36**. This guarantee applies to the
`.2.2` early-ACK buffered reader; older capture firmware paths use raw pyserial
and do not inherit this guarantee. No hardware was used.

A fresh passive Windows PnP inventory at 05:24:14Z is retained at
[`host-port-inventory-20261205T052414Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T052414Z.json).
It lists mapped CH340 candidates COM12/21/24, unmatched COM28 and excluded
S3-class COM16/27; no endpoint was opened and firmware/radio state was not
observed. The owner confirms all three Wemos data cables are connected to this
PC. Physical buffered-reader qualification remains **NOT-RUN** pending frozen
`.002` runner integration, exact-head hosted CI, and fresh A/B/C INFO/off
preflight.

## `.002` buffered-reader smoke blocked before capture and restored — 2026-12-05

### Physical execution — BLOCKED before capture; capture result — NOT-RUN

After the exact-head CI checkpoint at `4037482b67365992fe03804d82d99104db5912c8`,
fresh selected-board identity/off preflight passed for A/COM21 rawburst 0.1.3,
B/COM12 TX fixed 0.1.18, and C/COM24 rawburst 0.1.5; all reported ESP8266EX /
4 MiB and radio-off. Board B INFO reported the gate-off readback and shutdown
predicates, but this INFO-only baseline did not query `TX GATE?`. A read-only
Board C ROM identity receipt was bound to that baseline. The pinned 294,304-byte
`.2.2` candidate was written to C and passed esptool verification and complete
flash readback, SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.

The one-capture runner stopped **before capture** with the exact exception
preserved in
[`attempt.json`](../../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/attempt.json).
It created no smoke output directory, opened no serial port, issued no capture
command and commanded no TX. This is a BLOCKED pre-capture execution, not an
INCONCLUSIVE or failed scientific observation: capture-attempt count was zero.

Post-hoc inspection identified two receipt-contract defects. First, A/B INFO
does not include `serial_baud`; the baseline identity receipt records their
115200 host baud as `host_baud`. C INFO reports `serial_baud=460800`. Second,
the frozen method requires an exact Board B `TG 0 0 0 0` response, but the
preflash identity producer queried INFO only and did not save that field. Its
INFO response did show `tone_gate_off_readback=true`, zero TX window and the
available safe-shutdown predicates. The test fixture had invented the missing
A/B baud and gate-response fields, masking both mismatches. The
[post-hoc analysis receipt](../../evidence/physical/iqest-source-association-002/reader-smoke-001/blocked-20261205T061938Z/analysis.json)
records both causes and a replay of the corrected profile validator on the
retained real baseline.

### Recovery — PASS

A fresh candidate-role preflight at 06:23:32Z passed for A/.13/off, B/TX .18
with exact `TG 0 0 0 0`/off, and C/.2.2/off. The restore tool verified Board C
ROM continuity, wrote the pinned rawburst `.15` image and read back all
284,288 bytes. Restore SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
The [restoration receipt](../../evidence/physical/receiver-inference-002/restore-iqest-reader-smoke-blocked-20261205T0623Z.json)
and [final all-board identity/off receipt](../../evidence/physical/receiver-inference-002/device-state-after-reader-smoke-blocked-restore-20261205T0625Z.json)
both pass. At 06:24:48Z, A/COM21 was rawburst .13/off, B/COM12 was TX .18
with gate off and radio off, and C/COM24 was rawburst .15/off. Board B's
TX-clock readback remains unavailable. These are firmware and flash readbacks,
not independent RF-output measurements. COM28 remained unmatched and
unopened; COM16/27 remained unopened.

### Implementation correction — PASS locally; hosted qualification pending

The smoke validator now requires the recorded host baud on every selected
board, rejects unexpected firmware baud fields on the pinned A/B INFO profiles,
and requires C INFO's exact 460800 baud. The selected-board preflash identity
utility now performs a bounded read-only `TX GATE?` query on Board B and records
the exact `TG 0 0 0 0` success; a wrong response fails before it opens C. The
runner requires the exact recorded command order `["INFO", "TX GATE?"]`, so a
literal gate value without evidence of the query is rejected. Tests use the
actual INFO shape and cover wrong host baud, unexpected A/B INFO baud fields,
gate response, missing/reordered query, and stop-before-later-board behavior.
An independent freeze audit found that the baseline's imported parser and TX
shutdown predicates were not yet byte-pinned. The `.002` freeze now hashes the
baseline wrapper, producer and tests, the `rawburst_capture.py` and `txcontrol.py`
helper modules, and their focused tests. Hash-bound test files have canonical
LF checkout rules. The scientific plan hash remains
`8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA`; no
schedule, threshold, capture count or firmware image changed. The earlier freeze
is preserved at
[`plan-freeze-before-baseline-baud-fix-20261205.json`](../../research/iqest-source-association-002/plan-freeze-before-baseline-baud-fix-20261205.json)
and the immediately preceding freeze at
[`plan-freeze-before-identity-helper-pin-20261205.json`](../../research/iqest-source-association-002/plan-freeze-before-identity-helper-pin-20261205.json).

Local verification passes: **84/84** baseline identity, reader-smoke, `.002`
freeze and RX wire tests, plus **70/70** rawburst-capture and TX-control helper
tests; freeze `--verify`, Python compilation and `git diff --check` pass. The
source/evidence batch is locally verified but exact-head hosted qualification
is pending. Keep PR #32 Draft/HOLD. After the corrected branch's push and PR
workflows pass, start a new experiment
directory with a fresh `.15` preflash baseline from the gate-query-enabled
identity tool, fresh ROM receipt and exact `.2.2` flash/readback. Then make one
source-off capture attempt, independently replay it, restore C, and verify the
final all-board off state. No retries, TX or source-on timing gate are part of
this smoke. A fresh read-only state refresh at 06:41:49Z passed for A/COM21
rawburst .13/off, B/COM12 TX .18 with exact gate-off and shutdown predicates,
and C/COM24 rawburst .15/off; all three identified as ESP8266EX/4 MiB. See
[`device-state-refresh-20261205T064148Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261205T064148Z.json).
The 06:42:21Z passive inventory
[`host-port-inventory-20261205T064221Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261205T064221Z.json)
records CH340 candidates COM12/21/24, unmatched COM28 and excluded S3-class
COM16/27 without opening endpoints. The next physical run still requires a new
post-CI baseline and full one-shot chain. The separate 72-row `.002`
source-association experiment remains the next research batch only after this
smoke and restoration finalization.
