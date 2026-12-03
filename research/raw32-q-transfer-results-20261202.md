# Sparse BANK32 q-transfer screen — 2026-12-02

## Question and frozen method

Does the existing TX021 signed-10-bit `q=0.16` classifier transfer from a
complete contiguous RAW32 record to the 2,048 words in a sparse 32×64 BANK32
capture? The fixed plan uses four randomized blocks on receivers A and C with
source-off, ARM-only, and bounded-active conditions. It requires each receiver
to complete four active banks above threshold and eight controls at or below
threshold. Results cannot be pooled or replaced. This experiment cannot
establish row-to-RF timing, absolute RF level, carrier calibration or sample
rate.

The immutable plan is seed `1118428927`, `q=0.16`, SHA-256
`623083BF8F1BD7D3319ED5CA8507F6A0761A77E60FDEC29DF6644D3AC5CB48F5`:
[`preregistration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/preregistration.json).
The fingerprint/status-only preflight passed at 01:38:38 UTC for A/COM21,
B/COM24 and C/COM12. An additional read-only identity match immediately before
run confirmed those same bindings; COM28 remained unmatched and unopened, and
COM16/COM27 remained excluded.

## Physical result

The runner started at 01:50:07 UTC and stopped at 01:53:35 UTC at the first
failed cell: sequence 18, block 3, position 6, Board A, bounded-active. The
Board B ARM response decoded as
`TX_ARMED channel=1 center_mhz=24`; the frozen TX 0.1.24 profile requires
channel 1 and center 2412 MHz. The host did not send `TX START` for sequence
18 and issued `TX ESTOP`. It saved the decoded response string but not its raw
UART bytes or terminator, so this observation cannot distinguish a partial
timeout read from another transport or firmware anomaly. No retry or cell
replacement occurred.

Sequences 1–17 have complete payloads and each independently passes BANK32
integrity replay. Sequence 18 has an incomplete sidecar and no complete
payload/metadata, so run acquisition integrity is **FAIL**. The fixed source
profile acknowledgment gate is also **FAIL**. The run used five successful
bounded-active starts before stopping; their upper-bound commanded gate-on
total is 200 ms against the frozen 320 ms cap. Their firmware timing and stop
receipts pass the predeclared checks. They are not independent measurements of
RF edges or RF output.

### Partial q observations

All 12 completed controls are at or below `q=0.16`, and all five complete
active banks are above it. These are partial observations, not a pass of the
24-cell screen.

| Receiver | Source off, n=3 | ARM-only, n=3 | Bounded active | Frozen receiver gate |
|---|---:|---:|---:|---|
| A | 0.01046–0.02446 | 0.01708–0.01993 | 0.29693–0.31760, n=2 | 2/4 active; 6/8 controls — **INCOMPLETE** |
| C | 0.02459–0.03195 | 0.00831–0.03169 | 0.44628–0.54914, n=3 | 3/4 active; 6/8 controls — **INCOMPLETE** |

No short-window threshold, row-level classifier or pooled receiver estimate
was calculated. The q-transfer gate is **INCOMPLETE**, with sequences 18–24
missing.

## Analysis correction and gate ledger

The first frozen-plan output
[`analysis.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis.json)
is retained unchanged. It reported target installation/readback **FAIL**
because the analyzer required `center_mhz=0` in the receiver status. Inspection
of BANK32-0.1.1 `reportIdentity()` and the saved A/C INFO receipts shows that
the field is omitted; radio-off is reported by `radio=off`, `channel=0`, and
`rx_pll_offset_units=0`.

The supplemental
[`analysis-corrected.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis-corrected.json)
records the SHA-256 of the preserved original and the corrected analyzer source
hash from commit `8b59552`. It accepts an omitted `center_mhz` while still
rejecting an explicit nonzero value, and it does not change the method or
threshold.

| Gate | Result | Evidence |
|---|---|---|
| Target image installation and readback | **FAIL** in original; **PASS** in supplemental correction | [`installation.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/installation.json), both analysis reports |
| Acquisition integrity | **FAIL** for the stopped run; the 17 complete banks replay independently | [`run.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/run.json), analyzer reports |
| Source ARM/START/STOP control | **FAIL** on sequence 18's malformed ARM response | [`bank-18.tx.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/bank-18.tx.json) |
| Whole-bank q transfer | **INCOMPLETE** | [`analysis-corrected.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis-corrected.json) |
| Exact restoration and all-board radio-off | **PASS** | [`restoration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/restoration.json), [`postflight`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/postflight/collection.json) |
| Overall disposition | **FAIL / INCOMPLETE** | corrected independent analysis |

The correction fixes an analyzer schema assumption only; it does not rescue
acquisition, source-control or scientific completion.

## Restoration and device state

All three exact original application images were read back and freshly
identified after restoration. The postflight reports all boards radio-off:

- A / COM21: RAWBURST 0.1.3, 80 MHz, 115200 baud.
- B / COM24: TX 0.1.18, stopped, 80 MHz, 115200 baud.
- C / COM12: RAWBURST 0.1.5, 160 MHz, 460800 baud.

These are software status and image-readback results, not independent RF power
measurements. The S3 endpoints were never opened or operated. The Pico/ESP8285
was not used.

## Next experiment at the time of the first stopped run — **SUPERSEDED**

Investigate the malformed ARM acknowledgment with one Board B ARM-only probe
using TX 0.1.24. Save exact received UART bytes, delimiters, read chunks,
monotonic read timing, and whether each read ended through LF, CRLF, or timeout.
Issue no `TX START`; promptly send `TX ESTOP`, require its safe-off response,
and query INFO for radio-off. Restore exact TX 0.1.18 and verify image readback.
Use a separately frozen plan and fresh fingerprint/status preflight. This
single diagnostic can tell a partial host timeout read from a complete
firmware response; it cannot determine why a one-off malformed response
occurred if it does not recur.

Primary machine records: [`run.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/run.json),
[`restoration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/restoration.json),
[`postflight`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/postflight/collection.json).

## Successor run after ARM reader correction — **INCOMPLETE / restored** — 2026-12-02

The partial-response hypothesis was tested with a separately frozen plan,
[`run-20261202T0600Z-reader-8abd841`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/preregistration.json),
SHA-256 `0706350CAD29EF58806C6B078FD30489F07675D1682173675EEAF80B15A51B40`,
seed `60373811`, and unchanged `q=0.16` threshold. Commit `8abd841` passed
all 12 implementation push/PR jobs; the fresh A/B/C identity/off preflight
passed at 06:00:02 UTC. The plan/evidence commit `8c65a3f` also passed all 12
exact-head jobs before the physical run.

The runner installed and read back the three planned test images, then stopped
at the first failure. Sequence 1 was a complete Board A source-off bank and
passed independent integrity replay at `q=0.01603727`, below threshold.
Sequence 2 was Board A bounded-active. The receiver returned a valid
`BANKREADY`; the source received one `TX ARM` and returned the complete 281-byte
CRLF acknowledgment with all 13 expected TX 0.1.24 fields. The host hook took
`1660.5515 ms`, exceeding the receiver’s 1500 ms READY lease and the fixed
500 ms READY-to-GO bound. The runner sent ESTOP and withheld GO. No TX START was
sent and commanded gate-on remained 0 ms. ARM’s gate-off readback is not an
independently measured RF-zero result; RF output was not measured.

The independent [analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/analysis.json)
reports acquisition integrity **FAIL**, source control **FAIL**, execution
first-failure policy **INCOMPLETE**, and whole-bank q transfer **INCOMPLETE**.
Only the sequence 1 bank is eligible; no active bank or receiver disposition
can be claimed. Exact A/B/C original-image restoration and fresh all-board
radio-off postflight both **PASS**. See the [run](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/run.json),
[installation](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/installation.json),
[restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/restoration.json),
and [postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/postflight/collection.json).

The retained ARM capture has 285 read calls for 281 bytes (four empty polls).
Read-call brackets total `244.973 ms`, while gaps between calls total
`1407.055 ms` (median `4.977 ms`, maximum `5.047 ms`). Local PySerial 3.5
source shows that setting `timeout` on an open port calls
`_reconfigure_port()` even when the value is unchanged; the Windows backend
reapplies COM timeout/mask/state through Win32 calls. This matches the observed
inter-call delay and gives a concrete host-side mechanism, though the previous
sequence-18 run has no raw UART bytes and remains unexplained at byte level.
The current successor plan is closed: sequence 2 is not retried or replaced.

The timeout-assignment change was implemented and passed the full host suite;
the physical result above was obtained before that fix and is not a test of its
timing improvement. PySerial 3.5's
[timeout setter](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialutil.py)
reconfigures an open port, and its
[Windows backend](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialwin32.py)
reapplies COM state. The fix skips equal timeout assignments, preserves exact
one-byte framing, and restores the caller's timeout. The deterministic test
fixture correction in commit `2a4c245` passed all 12 exact-head hosted jobs.
After its CI, a fresh 06:50:58 UTC identity/off A/B/C preflight passed and a
new 24-bank plan was frozen at `q=0.16`, seed `1013669533`, SHA-256
`AAEA7EF7D811013E0E14F0AA9D8A023552AD353ABF6B5E89C1EE348D997167CB`:
[`preregistration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/preregistration.json).
Plan/evidence commit `84b6a93` passed all 12 exact-head hosted jobs, and the
frozen-plan audit reported zero source-hash mismatches. The one-shot physical
successor completed **PASS / restored** with the original 500 ms READY-to-GO
bound, READY lease, `q` threshold, first-failure stop, gate-on cap, exact
restoration and fresh all-board radio-off postflight. Detailed results follow.

## Timeout-fix successor — **PASS / restored**

The fixed plan completed all 24 banks. All 24 payloads passed independent
integrity replay, and all source-control records passed. For each receiver,
all four bounded-active banks exceeded the preregistered `q=0.16` threshold;
all eight source-off and ARM-only controls remained at or below it:

| Receiver | Active q (4/4 above threshold) | Source-off q (4) | ARM-only q (4) |
| --- | ---: | ---: | ---: |
| A | 0.295053–0.441624 | 0.005068–0.021144 | 0.004562–0.018337 |
| C | 0.453526–0.534175 | 0.021322–0.045129 | 0.007761–0.030038 |

All eight active events returned the exact 281-byte `center_mhz=2412` ARM ACK
and passed the fixed start, edge, stop and source-off checks. ACK completion was
282.393–283.487 ms after the ARM command write (median 283.003 ms); aggregate
commanded gate-on remained capped at 320 ms. The run records contain all bank,
source, installation and restoration details: [plan](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/preregistration.json),
[run](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/run.json),
[independent analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/analysis.json),
[restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/restoration.json),
and [fresh all-board postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/postflight/collection.json).
Exact original A/B/C images read back successfully; every board was freshly
verified radio-off.

This resolves sparse BANK32 `q=0.16` source-associated transfer under the
tested profile. It remains a whole-bank sample-domain classification result:
no independent RF edge or output measurement, absolute RF calibration, or
sample-clock calibration was made. ARM gate-off readback does not establish
independent RF zero. Do not pool this run with either stopped predecessor.
