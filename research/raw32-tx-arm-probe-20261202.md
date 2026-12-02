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
when execution begins. No ARM has yet been issued for this plan.

## Next executable action

After the plan/evidence commit passes hosted CI, confirm the frozen preflight
is still fresh; otherwise obtain a new preflight and freeze a new plan/output
path. Never reuse the first run directory. Execute once: verify TX 0.1.24
status, capture complete safe-off INFO, issue at most
one ARM, send no START, ESTOP, require fresh safe-off INFO, restore exact TX
0.1.18 with image readback, and verify all three boards radio-off. Stop on the
first failed gate. Analyze the exact raw UART bytes and receipts; retain all
negative results and keep protocol success separate from RF interpretation.
