# Buffered-reader source-off qualification 001

**Protocol: frozen; software runner: implemented and locally qualified; exact-head CI pending; physical execution: NOT-READY.**
This is a one-capture, Board B source-off qualification for the `.2.2`
buffered serial reader. It is separate from the 72-row source-association
protocol and does not change R5 or its first-failure outcome.

## Question and expected behavior

Can the pinned `rxrawreg160accept` 0.2.2 receiver and buffered host reader
receive both complete response headers within their predeclared host limits,
while preserving the complete finite capture, independent replay, disarm,
exact restoration and all-board off-state evidence?

Board B stays identified, radio-off, TX-window zero and gate-off for the whole
smoke. The runner never issues TX ARM, START, STOP, ESTOP or a source command.
Board C is prepared with the fixed receiver profile, accepts one explicit
finite raw-register capture request and should emit a complete
`RX_ACCEPT_RAWREG` before acquisition. Firmware then performs the finite
acquisition, shuts down its radio and emits `RX_BEGIN_RAWREG` before sending
the framed wire data. The early ACK is a command-accept indication; it is not
an RF event or a substitute for the later header.

## Separate timing gates

All timestamps come from host `time.perf_counter_ns()` serial API/read
observations. They are not UART wire timestamps. The runner records and gates
these two endpoints independently:

1. CAPTURE write start to complete `RX_ACCEPT_RAWREG` line receipt: at most
   200 ms.
2. CAPTURE write API completion to complete post-acquisition
   `RX_BEGIN_RAWREG` line receipt: at most 200 ms, the unchanged R5 endpoint.

The first-byte time for `RX_BEGIN_RAWREG` is diagnostic only. A single row is
attempted; a timeout, malformed header or failed gate stops the smoke. There
is no retry or replacement row. The active TX START acknowledgement to capture
return limit remains 2 s in R5 and `.002`; this source-off smoke records it as
**NOT-TESTED** because no TX START occurs.

## Fixed capture and integrity

Use the refreshed, source-bound `.2.2` receipt at
`evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`
(SHA-256 `A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209`),
source commit `ef84a74464d05ea9bed91eb7ca5c58a35484ef0f`.
Its image remains 294,304 bytes with SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`; the
passing memory-map receipt is independently pinned in the build record. The
older 241c build receipt remains immutable and cannot qualify a flash receipt
after the buffered reader source change. Require a fresh Board C flash/readback
receipt bound to the refreshed build receipt and exact same image.

The required host execution source is `python/sdr8266/rxwire.py` SHA-256
`66311D19C5D618176C3E5969AC646738AC74791ECC54FF19CE07A9FC75FA8D06`; its
`8B2FC2B3D951D7239BDBF48C30B16B6EEB96331FE2D4F321992190DAAA2B6797` at test
commit `08d5d4d7791ee9e41183231bf294f49d46fcc78a`. That test commit descends
from the reader source commit. **Source integration: INTEGRATED.** The current
execution branch contains both commits and exact blobs; the committed-source
guard rechecks that ancestry and the two hashes before any serial access. This
source integration is PASS, while
physical qualification remains NOT-RUN until exact-head CI and the fresh
identity, flash/readback, one-capture, replay, restoration and final off gates
pass.

Before flashing, require a fresh all-board baseline: Board A rawburst 0.1.3/off,
Board B TX fixed 0.1.18/off with zero TX window, exact `TG 0 0 0 0` from a
read-only `TX GATE?` query, and shutdown predicates; Board C rawburst 0.1.5/off
is also required. Obtain a positive Board C ROM
identity receipt bound to that baseline, then flash the pinned `.2.2` image and
verify complete readback. The runner validates those receipts and their order,
then performs a new candidate-role A/B/C identity/off preflight before the
single capture. COM16, COM27 and unmatched COM28 are rejected before serial
access. The current passive inventory classifies COM16/27 as S3-class and
COM28 as an unowned CH340 candidate; the live preflight validates the selected
CH340 endpoints before opening them.

The finalizer checks the hash-bound UTC receipt order from baseline through
ROM, flash/readback, candidate preflight, capture start/return, receiver DISARM,
post-capture all-board preflight and session completion. The post-capture
all-board receipt must follow DISARM by no more than five minutes. A saved
PASS from before capture or from an unrelated port map cannot satisfy the
off-state gate.

The capture profile is one channel-1 row, 64 IQ_EST outputs, window k=11,
fixed gain, decimation 16 and zero PLL offset: 1,024 raw-register records and
27 expected frames. Require exact live firmware/readback identity, all frame
counts, CRC and sequence checks, no estimated drops, RX_END radio-off before
transfer, receiver-local CCOUNT checks and capture-time raw-register replay.
Then independently replay the saved raw wire and require exact integrity and
agreement. The finite payload deadline is 5 s; it is a host transfer bound,
not a calibrated RF timing measurement.

## Stop, recovery and finalization

After the one capture attempt, explicitly DISARM Board C and read back radio
off, then re-identify A/B/C and require their candidate-role profiles and
radio-off states. The session remains pending until Board C is restored with
the established rawburst 0.1.5 image, full readback SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`, and a
fresh final all-board identity/off check. The finalizer also requires the
restore tool's pre-write Board A/B source-off check and a candidate-role
preflight that brackets the capture and restoration. Missing or mismatched
restoration evidence cannot produce PASS.

A capture failure is preserved as a failed or inconclusive one-shot attempt;
the runner never sends a second capture. If receiver state is uncertain, it
records the uncertainty, attempts only the bounded receiver DISARM/off check,
and leaves restoration required. End the physical session with verified
source-off and receiver-off state.

If the host receives `KeyboardInterrupt` during capture, the runner writes a
durable interruption receipt, prohibits retry, and still attempts DISARM and
postflight. The pinned lower-level handler saves bytes already buffered by the
reader and bytes currently available from the serial port into
`.partial.s26wire` and `.attempt.json`, stages a complete `RX_END` wire before
offline decode, and re-raises the interrupt. Successful decode atomically
promotes the staged wire. The runner hash-binds the partial wire, capture
library attempt, and interruption receipt when present. Bytes still in flight
outside host buffers cannot be guaranteed; an absent artifact is unknown and
does not prove that the receiver returned no bytes. The pinned reader and
interruption-test blobs are integrated and source-verified. Physical execution
remains NOT-READY until exact-head hosted CI passes and the fresh baseline,
ROM identity, flash/readback, single capture, replay, restoration and final
all-board off gates complete.

## Claim limit

A PASS qualifies one source-off capture's host header-read path and its finite
capture/replay/restoration protocol on this setup. It does not establish
controlled-source association, the active 2 s TX-to-return gate, shared RF
sample timing, calibrated RF output, or a causal geometry/environmental
effect. The adjacent Wemos antennas are 31 cm centre-to-centre on the ceiling;
that fixture description does not isolate the ceiling, rail, cable, or path.
