# Active continuation — IQ_EST source association 001

> Campaign active pointer moved on 2026-12-05 to
> [`research/iqest-command-accept-timing-001/CONTINUATION.md`](../iqest-command-accept-timing-001/CONTINUATION.md).
> This document remains the historical R5 record; its incomplete 5/72 result
> and NOT-RUN association score are unchanged.

**Updated 2026-12-04 after 23:32Z restoration closeout.** This R5 physical
session is **INCOMPLETE (5/72 captures)**. Capture integrity and independent
replay passed for all five completed rows, but row `a10-on` failed the frozen
operational gate: host CAPTURE-write to complete `RX_BEGIN_RAWREG` receipt was
218.787 ms against the predeclared 200 ms maximum. The coordinator stopped
without retry. The scientific association score is **NOT RUN**; do not finalize
or relabel this partial session.

The frozen method and plan remain revision 5, plan SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`. The
qualified host source head used for the session is
`6765908d74fb8fb4a9ad4c14d566c899ae9651d3`; source-freeze SHA-256 is
`B01B7E2DFE360EFD11421033E561BAFDB68379E38CB91384C6C523621102650D`. All six
exact-head hosted firmware, Windows qualification, and Windows/Ubuntu offline
jobs passed before physical execution. PR #31 remains OPEN Draft/HOLD on top of
PR #30; no mergedown is authorized by this continuation.

## Current verified board state

| Role | Alias | Last verified firmware | Radio state |
|---|---|---|---|
| A | left, idle | rawburst 0.1.3, 80 MHz / 115200 | off |
| B | middle, source | TX fixed 0.1.18, 80 MHz / 115200 | off; TX-clock readback unavailable |
| C | right, receiver | rawburst 0.1.5, 160 MHz / 460800 | off |

Separate final INFO-only postflight PASS:
[`device-state-after-c-restore-20261204T233118Z.json`](../../evidence/physical/receiver-inference-002/device-state-after-c-restore-20261204T233118Z.json).
It positively identified all three ESP8266EX/4 MiB boards and verified each
radio off. COM28 remained unopened and unmatched; COM16/COM27 and all S3
endpoints remained unopened and out of scope. The fixed ceiling fixture is
31 cm antenna-centre spacing, 29 cm PCB edge gap, aligned antenna traces and
downward-facing boards; these geometry and nearby environmental conditions
were not varied or tested as causal factors.

## R5 physical outcome and restoration

Session directory:
[`r5-session-20261204T231356Z`](../../evidence/physical/iqest-source-association-001/r5-session-20261204T231356Z/).
The fresh operation-time preflight passed on A `.13/off`, B `.19/off`, and C
`.2.1/off`. Rows `s11-off-before`, `s11-sham-center`, `s11-off-after`,
`a10-off-before`, and `a10-on` each have acquisition-integrity and independent
saved-wire replay PASS. The last row observed the bounded source on and then
confirmed its natural frame stop, source-off, and idle-board-off states.

The `a10-on` capture is complete: 27 valid frames, 1,024 raw-register records,
zero CRC errors/gaps, exact independent application-transform replay, all 63
receiver CCOUNT intervals valid, 0.987 ms command-accept-to-first-IQ by local
CCOUNT, and 54.6203 ms receiver-local capture span. Its only failure was the
host interval from CAPTURE write to receipt of the full `RX_BEGIN_RAWREG` line:
218,787 µs, 18,787 µs over the frozen 200,000 µs gate. Firmware emits that line
after finite acquisition and radio shutdown; the host timestamp is taken after
the full line arrives. This endpoint combines command, acquisition, shutdown,
and serial/host delivery. The receipt cannot attribute the excess to a single
mechanism. Keep the 200 ms R5 threshold unchanged and do not retry this session.

Board B was restored to TX fixed 0.1.18 with exact full-image readback PASS;
receipt:
[`board-b-tx-0.1.18-restore-20261204T231934Z.json`](../../evidence/physical/iqest-source-association-001/board-b-tx-0.1.18-restore-20261204T231934Z.json).
The checked-in Board C restore wrapper rejected the genuine R5 preflight
before writing because it expected a `serial_baud` field that the preflight
does not emit and a five-zero gate response instead of TX 0.1.18's valid
`TG 0 0 0 0`. The candidate was restored through pinned esptool 4.14.0 after
ROM-ID hash match, with exact 284,288-byte readback PASS; receipt:
[`board-c-rawburst-0.1.5-esptool-restore-20261204T233118Z.json`](../../evidence/physical/iqest-source-association-001/board-c-rawburst-0.1.5-esptool-restore-20261204T233118Z.json).
The R5 image and freeze records remain immutable. Repair this validator in a
separate versioned tool and add tests against the actual receipt schema.

## Next implementation batch

The timing audit indicates the current gate measures completion of the full
header after acquisition/shutdown, not receiver command acceptance. Develop a
new receive-only rawreg firmware/host protocol that emits an explicit early
`RX_ACCEPT` event with receiver-local CCOUNT before acquisition, retains the
complete post-capture header under an accurately named event, and records host
write start/end plus response timing without conflating clocks. Preserve the
R5 200 ms bound prospectively as a command-accept bound unless independent
source inspection justifies and preregisters another criterion. Keep local
CCOUNT acceptance-to-first-IQ and capture-interval checks separate from host
timing; do not call either an RF sample clock.

Next steps:

1. Record the R5 partial session, recovery, and final off-state in `RESULTS.md`,
   `docs/ROADMAP.md`, `docs/EVIDENCE.md`, the programme issue, and PR #31.
2. Add prospective timing firmware/host tests and a distinct v2 Board C restore
   utility that preserves the source bytes bound into the R5 candidate build
   receipt.
3. Build and qualify the new receive-only image on an exact Draft/HOLD mission
   branch. Freeze a bounded **source-off** timing qualification before
   captures; record acceptance, complete-header, transfer, CCOUNT, replay and
   radio-off gates. No source transmission is needed for this qualification.
4. Restore the documented A/B/C profiles and verify all radios off after the
   qualification. Only then decide whether a newly registered source
   association method is justified.

Do not use this partial session as source-association evidence. Preserve all
raw wire and replay files. Do not change R5's plan, rerun its schedule, execute
its finalizer, or infer RF amplitude, IQ_EST physical meaning, sample rate,
PLL calibration, or radiated-versus-conducted coupling from these records.
