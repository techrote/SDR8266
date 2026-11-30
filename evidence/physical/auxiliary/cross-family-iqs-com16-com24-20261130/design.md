# Cross-family IQS pilot design

**State:** draft; no source-on run is recorded. The owner has already
preauthorized only the fixed 30 ms COM24 profile in the 2.4 GHz ISM band, with
COM16 receive-only. The original 1.5 s schedule is rejected by the corrected
offline rehearsal. Two physical source-off 2.5 s IQS runs now pass, including
one through the pilot runner. Its 10 host failure-path tests and source-version
review pass; source-on remains NOT-RUN until the live identity, timing,
stream-integrity, active-gate, and stop checks pass.

## Why this path

The cold `RX CAP20` trial returned valid data and clean teardown, but
`RXACTIVE` followed the command by 59.9897 ms; the prior 20 ms gate therefore
failed and no TX occurred. COM16 was restored app-only to the owner WiDAC image
and read-only METAL verification showed the radio uninitialized/off. COM24
remains on ESP8266 TX 0.1.18, fixed low-power channel 1 / nominal 2412 MHz.
The source uses the existing `LOW_POWER_ISM_2412` profile only; its RF power
has not been measured.

The candidate starts a bounded `RX IQS 2500 128 8 6` S3 stream first, waits for
its exact configuration and eight consecutive valid frames, collects a 100 ms
source-off baseline, and only then begins source events. The required
source-off validation has now completed on COM16 at 8-bit complex, nominal
125 ksample/s and 16 MS/s internal: 611 valid frames covered 312,561 pairs in
2,500,496 device-reported microseconds, with zero CRC, sequence, sample-index,
gap-flag, drop-flag, device-drop, or abandoned-work events. The full result and
raw stream are in [`source-off-2500ms/`](source-off-2500ms/) and the
[source-off receipt](source-off-2500ms/source-off-iqs-2500ms-receipt.json).
This is a transport/continuity check, not calibrated RF evidence. Use COM16
native USB Serial/JTAG at 2,000,000 baud with DTR/RTS low and COM24 at 115,200
baud.

COM16 currently holds the owner WiDAC app. Before receive work, install only
the reviewed safe-RX 0.1.0 application image at `0x10000`, verify its local
SHA-256 and esptool write, and require exact `VERSION`, `CAPS`, and radio-off
`SAFEINFO?` replies before tuning. The safe-RX image SHA-256 is
`89BB302C13A34E5AE9E382CF5232A20CF1691AF2E3D9CF2458D49311F3D4FBA7`; leave the
bootloader and partition table unchanged. Restore the owner WiDAC application
at `0x10000` after a run or abort and verify its SHA-256 and uninitialized/off
status.

## Corrected schedule budget

COM24 uses TX 0.1.18. Existing source responses give 114 wire bytes for
ARM/ACK, 208 for START/ACK, 24 for the four-field active `TG` query/reply, 512
for the automatic `TX_STOPPED` line, 520 for the operator STOP/ACK, and 20 for
the gate-off query/reply. Gate-query round trip was 3.796 ms in the measured
30 ms source-window record. TX 0.1.18 `TG` reports active, gate, pulse index,
and remaining microseconds; ASK 63 and APWR 32 are checked from the fixed
`TX_ARMED` and `TX_STARTING` acknowledgments.

The TX 0.1.18 source revision `950ade3` flushes the `TX_STARTING` line before
it timestamps and opens the pulse gate. Thus the modeled 30 ms starts after the
ACK is drained; this is code-order evidence, not an external RF-edge timestamp.

The first wire-only rehearsal reported PASS but omitted ESP8266 PHY startup on
each ARM. `armTx()` calls `radioOff()`, which clears `phyReady`; `phyStart()`
then incurs explicit 100 ms and 40 ms delays before its ACK. Five ON events
therefore add at least 700 ms. A later controller review also found that each
ON event needs three TG transactions: source-off before ARM, immediate active
readback, and final source-off readback. With the runner's 10 ms maximum TG RTT,
140 ms PHY-start floor, 100 ms IQS readiness/baseline gate, and pair transitions,
the 2.5 s source schedule projects to 2,037.674 ms; its 200 ms end guard ends at
2,237.674 ms, before the 2,300 ms cutoff. The original 1.5 s plan rejects before
any START. The wire-only receipt is retained as superseded; it is not admission
evidence.

The replacement offline tool parses all 367 IQS1 frames from the existing
1.5 s COM16 capture, checking CRC, sequence/sample continuity, flags, and
terminal counters reconstructed from the run JSON. It then simulates a shared
receiver/source timeline. The raw IQSEND line and per-frame host timestamps
were not retained, so terminal fields are reconstructed and frame receipt
times are modeled from aggregate stream wall time. A synthetic extension
reuses captured payload bytes with recalculated framing CRCs to test the 2.5 s
parser/schedule; it is not new physical IQ data.

| Part | Budget |
|---|---:|
| Eight readiness frames in the fixture replay model | 33.595 ms (overlaps the baseline) |
| Source-off baseline from IQS configuration | 100 ms |
| Five ON events, including 140 ms PHY startup and three 10 ms TG bounds each | 1,587.674 ms (317.535 ms each) |
| Five 30 ms OFF windows and before/after gate checks | 250 ms (50 ms each) |
| Host command and pair-transition allowance | 100 ms |
| Parser and host scheduling guard | 200 ms |
| **Total reserved** | **2,237.674 ms** |
| **Margin to the 2,500 ms device duration** | **262.326 ms** |
| **Margin to the 2,300 ms source-start cutoff** | **62.326 ms** |

The source schedule projects to 2,037.674 ms; the 200 ms guard ends at
2,237.674 ms, before the 2,300 ms cutoff. The deterministic rehearsal parses the
recorded 1.5 s fixture, rejects the original short schedule with zero mock
STARTs, and completes five mock starts in the synthetic 2.5 s extension using
the same 100 ms since-configuration baseline gate and 10 ms TG RTT limit as the
live runner. The physical source-off 2.5 s run and a second receiver-only pilot-runner
smoke both passed. It models readiness/CRC/gap failures, source command and acknowledgment
failures, schedule overrun, lost START acknowledgment, and post-START live-gate
failure. A live TG failure or stream error after START may follow one already
written bounded pulse; issue ESTOP immediately, verify off, and prohibit all
later starts. This is offline evidence only. See
[`full-stream-rehearsal.json`](full-stream-rehearsal.json),
[`tools/rehearse_full_stream.py`](tools/rehearse_full_stream.py), and the
superseded [`offline-preflight.json`](offline-preflight.json).

## Physical admission and recovery

Before any source start, require COM24 TX 0.1.18 identity and radio/gate-off
readbacks, COM16 safe-RX image verification and radio-off status, the exact
IQS configuration, eight complete valid frames, and the full 100 ms baseline.
The schedule projection must finish by 2,300 ms with a 200 ms guard. The
source-off 2.5 s IQS prerequisite passed twice on COM16, including once
through the exact pilot runner's receive-only mode: 611 frames and 312,560
pairs, with zero frame or device loss and a verified `RXIDLE`/radio-off teardown.
One earlier invocation was rejected before RX because late boot-console text
prefixed `SAFEINFO`; the runner now drains startup output before command framing.
Any failure in a later run's live integrity or teardown checks still blocks or
terminates source activity immediately. The receipts preserve app-only install
and restoration; COM16 returned to the owner WiDAC image with radio
uninitialized/off and COM24 remained radio/gate off. See the
[runner-smoke receipt](source-off-runner-smoke-2/receiver-only-smoke-receipt.json)
and preserved [preflight failure](source-off-runner-smoke/run-receipt.json).

For each ON event, verify source off; send the fixed ARM and START commands
once; query active TG immediately; require `TG 1 1 0 <remaining_us>`, query RTT
no greater than 10 ms, and remaining time at least 20,000 us. The TG query is
after START. If this check fails, one bounded pulse may already have begun:
ESTOP, verify safe-off, and stop the run with no retries. Allow only the exact
30 ms RAWBURST_WINDOW to complete, require its automatic stop checks, issue one
operator STOP, and verify the second stop plus gate-off. A missing START ACK is
treated as one possible pulse and requires immediate ESTOP. An IQS integrity
failure is checked during ARM and while awaiting source responses; it blocks
TX START before the pulse or ESTOPs immediately if START was already written.

On any error, issue TX ESTOP, verify source shutdown and gate off, let the
bounded IQS session end, and verify COM16 radio-off. Restore COM16 app-only to
the owner WiDAC image and verify the recorded hash. Leave COM24 on its original
TX 0.1.18 profile, radio/gate off. The S3 firmware is receive-only throughout.

## Measurement and decision

Record every IQS frame, CRC, sequence, sample index, flags, and host monotonic
receipt time, plus all COM24 command writes, acknowledgments, and gate readbacks.
The two devices have no shared sample clock; estimate one common lag over
0–98.304 ms in 4.096 ms steps and repeat the full search over all 10 balanced
pair-order assignments for the max-statistic null.

The five pair orders are reproducibly selected by enumerating the 10 balanced
assignments lexicographically as `itertools.combinations(range(5), 2)`, where
the selected pair positions are ON→OFF and the others OFF→ON, then applying
`random.Random(82662420261130).choice(assignments)`. This yields ON→OFF for
pairs 3 and 4; all 10 assignments are included in the randomization test.

This pilot is an exploratory lead only if all five pairs and the IQS stream are
integrity-valid, at least four paired native-code power deltas are positive,
the median paired change is at least 3 dB, the lag-adjusted exact
randomization p value is at most 0.10, and the best lag is not a grid boundary.
Otherwise the result is inconclusive. Even a positive pilot is not a calibrated
RF measurement or a general performance claim.
