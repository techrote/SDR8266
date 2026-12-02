# Board B ARM serial diagnostic — 2026-12-02

## Question and boundary

The sparse BANK32 q-transfer run reported `TX_ARMED channel=1 center_mhz=24`
where the frozen TX 0.1.24 profile expected 2412 MHz. That run stopped at
its first failed cell and was restored; it is not resumed or amended. This
separate one-event diagnostic asks whether exact UART capture with bounded
chunk reads can capture the complete startup/status and ARM response, or
whether a malformed acknowledgment remains observable.

The diagnostic permits at most one ARM and zero START commands. It does not
measure RF silence, an RF edge, RF power, or sample-clock calibration. The ARM
path prepares the PHY while reporting its tone gate; that is not a verified
zero-RF state.

## First attempt — stopped before ARM

The frozen run at
[`run-20261202T033422Z`](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/)
installed TX 0.1.24 on Board B and passed image readback. It failed before ARM
because the runner did not capture a complete safe-off `INFO` response. The
original [run receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/run.json),
[analysis](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/analysis.json),
and [restoration](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/restoration.json)
are preserved byte-for-byte. The [supplemental attempt-context receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/attempt-context.json)
hash-binds these files and clarifies how to interpret the incomplete full-run gates.

The boot capture retained 21 unterminated bytes over its 100 ms deadline. The
pre-ARM exchange made exactly one `INFO\n` write. Its line reader then stored
354 one-byte reads (startup binary text followed by the complete `TX_BOOT`
line) and 44 one-byte reads of the startup HELLO before the 2 s deadline. The
HELLO was incomplete and has type `hello`, not the required `info`; no safe-off
INFO was accepted. The UART write ledger contains only `INFO\n`; ARM intent,
ARM write attempts and START commands are all zero. No protocol-level ESTOP
was reached because the runner failed the pre-ARM gate; the outer recovery
path performed the safe-off check and restoration.

The legacy analyzer reports a failed full-procedure disposition, as expected
for an attempt that did not reach ARM. Its `no_tx_start` gate is also FAIL
because the procedure was incomplete and the gate receipt was never produced;
this must not be read as a START write. The run's exact write ledger and
zero command counters are the evidence for that observation. A supplemental
context receipt records this distinction without rewriting `analysis.json`.

Board B was restored to the exact TX 0.1.18 application image with readback
PASS. Fresh A/B/C status and radio-off postflight passed. The 04:07:51 UTC
read-only preflight subsequently matched the three boards by saved USB
fingerprints: A/COM21 RAWBURST 0.1.3 at 80 MHz/115200; B/COM24 stopped TX
0.1.18; C/COM12 RAWBURST 0.1.5 at 160 MHz/460800. All were centered and
radio-off. COM28 was unmatched and unopened; COM16/COM27 and the Pico were not
operated. See the [preflight collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T040742Z/collection.json).

## Implementation response

The current host patch keeps the generic byte-step serial helper as a
reference and adds opt-in reads of currently queued bytes for this diagnostic.
Each read records exact bytes, requested size, source (`serial` or
`replay-buffer`) and monotonic host brackets. A bounded pushback reader
preserves bytes beyond a line terminator. INFO parsing continues to skip
startup output and HELLO and requires a complete safe-off INFO response before
ARM.

The runner durably records ARM intent before its last instantaneous driver /
pushback queue check. It sends the one ARM only if that queue check is empty;
the attempt count advances at the actual write boundary. The analyzer requires
the embedded ARM guard and protocol-level guard receipt to match, requires the
guard's pass bit, and verifies the guard timestamp precedes the UART write.
Timing output reports the first serial read after the historical partial
prefix and the first nonempty such read separately. If prefix and remainder
share a chunk, later empty reads cannot support an inter-byte-delay claim.

Focused software checks pass 17 serial-capture tests and 39 ARM probe tests.
The full suite passes **1,212 tests in 108.160 s**; `compileall` and
`git diff --check` pass. Implementation/evidence commit `3952222` passed all
12 exact-head push/PR hosted jobs.

## Successor plan — frozen, **NOT-RUN**

After that CI result, a fresh status-only preflight passed at 04:50:30 UTC.
Fingerprints matched A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200, B/COM24
stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 / 160 MHz / 460800; all three
were centered and radio-off. COM28 was unmatched/unopened, and no S3 or Pico
endpoint was opened. The [preflight collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T045011Z/collection.json)
passed the plan validator.

The exact successor plan is
[`run-20261202T045030Z/preregistration.json`](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/preregistration.json),
SHA-256 `C9F63FA6255D4727D6599BDCD22BE0B2976DA076D5CEE6FC54C25A48038FA05A`.
It freezes the 04:50:30 preflight at 14.6 seconds old and all 28 implementation
hashes. The plan permits one ARM, forbids START and prohibits row replacement
or retry; it requires prompt ESTOP, fresh safe-off INFO, exact TX 0.1.18 image
readback and fresh all-board radio-off postflight. The plan/evidence commit
must pass exact-head CI, and the preflight must remain under 30 minutes old
when execution begins. At freeze time, no ARM had been issued. The plan file
retains its original immutable NOT-RUN state; its separate execution receipts
and outcome follow below.

## Successor run — one expected ACK, **PASS / restored**

The frozen plan above was executed once on the exact CI-qualified source head
`0f0a49b`. The [run receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/run.json)
records the exact command sequence `INFO`, one `TX ARM`, `TX ESTOP`, `INFO`;
ARM count is 1, START count is 0, and no active RF burst was commanded. The
complete expected TX 0.1.24 `TX_ARMED` response is 281 bytes with CRLF and
`center_mhz=2412`. Its six captured read lengths are 1, 63, 64, 32, 64, and
57 bytes. The historical prefix starts with the one-byte `T` read, then
completes in the next chunk with `12` and the rest of the ACK in that same
chunk.

The host timing distinguishes two intervals. The first blocking read waited
246.195 ms, below the prior 250 ms per-read timeout; it began 9.7343 ms after
the ARM write completed. The primary analyzer's 255.9293 ms
write-to-first-chunk-completion flag includes that pre-read gap, so it is not a
per-read timeout overrun. The full line was captured 279.7809 ms after write
completion. These host brackets support the hypothesis that a prior 250 ms
`readline()` could return a partial ARM response, but the failed q-transfer
run retained no raw UART bytes and does not establish that cause. Since the
prefix and remainder share a chunk, this record has no post-prefix inter-byte
measurement.

The frozen analysis, installation, restoration, and all-board postflight are
in the same run directory. All primary gates passed. Board B was restored to
the exact TX 0.1.18 application image (289,728 bytes, SHA-256
`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`) with
readback PASS. Fresh postflight matched A/B/C fingerprints and reported all
three radios off. COM28 remained unmatched/unopened; no S3 or Pico endpoint
was opened.

A later read-only identity/safe-off preflight at 05:25:45 UTC confirmed the
reconnected devices again map to A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200,
B/COM24 TX 0.1.18 stopped/centered, and C/COM12 RAWBURST 0.1.5 / 160 MHz /
460800; all reported radio-off. COM28 was unmatched/unopened, and COM16/COM27
were not opened. See the [current status-only collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T0525Z/collection.json).
This check records the current state, but it is not the new reader plan's
post-CI preflight.

Independent verifier receipts are append-only. The initial
`independent-verification.json` missed the cross-chunk prefix completion.
`independent-verification-v2.json` fixed that boundary field; the final
[`independent-verification-v3.json`](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/independent-verification-v3.json)
also binds its verifier hash, cross-checks primary timing against raw chunks,
and validates every radio-off readback flag and the immediate queue guard.
These are supplemental host analyses; the frozen physical plan and original
run/analysis/restoration receipts remain unchanged.

This PASS establishes one complete host-visible acknowledgment and a tested
stop/restore path. It is not a reliability estimate. ARM reports the tone gate
off, but there is no calibrated RF-zero measurement, spectrum, carrier, or
sample-clock calibration.

## q-transfer reader correction — **SOFTWARE PASS / physical successor INCOMPLETE, restored**

The TX ARM source path in
[`raw32_pulse_envelope.py`](../python/sdr8266/raw32_pulse_envelope.py) now
uses a 3 s absolute deadline, exact one-byte reads, a 512-byte line limit, a
4,096-read limit, and at most eight response lines. Each read call must return
within its requested timeout plus a fixed 25 ms Windows scheduling allowance;
the shared deadline remains hard. It stores exact response
bytes, terminator, per-read host brackets, timeout settings, and skipped
startup lines. Only the complete CRLF acknowledgment with all 13 exact TX
0.1.24 fields verifies ARM, so the caller cannot reach START after a partial,
late, malformed, or wrong-center response. The existing failure recovery
sends ESTOP before receiver recovery. The raw source-control receipt schema is
`/2`.

The independent
[`analyze_raw32_q_transfer.py`](../tools/analyze_raw32_q_transfer.py) parser
rebuilds each line from read bytes and checks the absolute deadline, byte/read
bounds, CRLF framing, strict ASCII, exact fields, response timestamps, and
artifact binding. It rejects text-only fallback. Host regressions cover the
delayed 281-byte ACK, `center_mhz=24`, missing fields, LF-only framing, partial
and late timeouts, read-count and per-read-overrun bounds, the ESTOP/no-START
failure path, and tampered analyzer receipts. The initial reader passed 1,236
tests in 114.274 s. A follow-up skipping redundant timeout assignments passed
the full suite (**1,236 tests in 127.520 s**), compileall, and `git diff --check`.
No target image was changed or flashed.

Commit `8abd841` passed all 12 exact-head hosted push/PR jobs. Its fresh
06:00:02 UTC status-only preflight identified A/COM21 RAWBURST 0.1.3 / 80 MHz
/ 115200, B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 / 160 MHz /
460800; all were centered and radio-off. The immutable successor plan was
[`run-20261202T0600Z-reader-8abd841`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/preregistration.json),
SHA-256 `0706350CAD29EF58806C6B078FD30489F07675D1682173675EEAF80B15A51B40`,
seed `60373811`, threshold `q=0.16`. It ran once after its evidence commit
passed exact-head CI.

The second physical attempt is **INCOMPLETE / restored**; see the full
[successor result and failure analysis](raw32-q-transfer-results-20261202.md).
The corrected reader captured a complete 281-byte, exact-profile ARM line,
but the one-byte loop took 1,660.36 ms and exceeded the fixed 500 ms receiver
READY-to-GO bound. The runner withheld GO, sent ESTOP, sent no TX START, and
recorded zero commanded gate-on. It then restored all three exact images and
passed fresh all-board radio-off checks. Its single eligible source-off bank
was below the `q=0.16` threshold; the physical q-transfer result remains
**INCOMPLETE**.

The failed hook receipt has about 1.407 s between 285 read calls. Local
PySerial 3.5 [source](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialutil.py)
shows that assigning an open port's `timeout` reconfigures it; the
[Windows backend](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialwin32.py)
reapplies COM state. The host fix now skips redundant timeout assignments,
retaining one-byte framing and the fixed stop gate. The deadline auditor
confirmed a late read still fails closed; Windows timeout granularity can
delay an already-failing deadline-edge response. The test-fixture correction
in commit `2a4c245` passed all 12 exact-head hosted jobs. Never resume either
failed plan or replace its stopping cell. Keep fixed `q=0.16`, separate A/C
gates, 320 ms aggregate cap, first-failure stop, exact restoration and fresh
all-board radio-off postflight.

The pushed reader-fix commit `61ed41f` passed every push job. Its PR firmware
and two specialized workflow pairs passed; the PR host suite exposed a
test-fixture timing failure because the mock response delay began before ARM
was written. The fixture now anchors arrival to the command write. All 8
focused reader tests and the full local suite (**1,236 tests in 112.285 s**)
pass. A fresh identity/off preflight then passed at 06:50:58 UTC; the next
24-bank plan is frozen at
[`run-20261202T0650Z-timeoutfix-2a4c245`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/preregistration.json),
with `q=0.16`, seed `1013669533`, and SHA-256
`AAEA7EF7D811013E0E14F0AA9D8A023552AD353ABF6B5E89C1EE348D997167CB`. Commit
`84b6a93` then passed all 12 exact-head jobs, and the plan audit found no source
hash mismatches. That successor ran once and completed **PASS / restored**;
see the [full result and limits](raw32-q-transfer-results-20261202.md) and its
[run receipt](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/run.json),
[analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/analysis.json),
[restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/restoration.json),
and [radio-off postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/postflight/collection.json).
