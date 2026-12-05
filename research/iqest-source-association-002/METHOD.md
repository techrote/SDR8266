# IQ_EST bounded-source association follow-on — method

**Protocol status: FROZEN (invariant receipt only); execution status: NOT-READY.** IQEST-SOURCE-ASSOCIATION-002
is proposed from the exact R5
revision 5 plan at SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
The relationship and preserved fields are machine-checked by
[`freeze_iqest_source_association_002.py`](../../tools/freeze_iqest_source_association_002.py)
and the focused tests, and are content-bound in
[`plan-freeze.json`](plan-freeze.json). The dedicated one-capture `.2.2`
buffered-reader runner and finalizer are now source-pinned and integrated. Its
exact-head hosted CI and new source-off physical qualification remain pending.
The full 72-row active-source `.2.2` executor/finalizer is a separate future
implementation gate, so this protocol remains NOT-READY for execution.

## Relationship to R5

This is a separately named follow-on. It does not replace, retry, or reinterpret
R5. R5 remains **INCONCLUSIVE (5/72); scientific score NOT-RUN** because its
first active row exceeded the frozen 200 ms CAPTURE-write-to-complete-
`RX_BEGIN_RAWREG` receipt limit by 18.787 ms. The first-failure stop and no
retry rule remain intact.

The new plan retains R5's question, Board B source firmware and bounded frame,
72-row / 24-block schedule, schedule seed and order, Board A idle control,
Board B source-off/on/sham structure, 64-output IQ_EST power score, all source
and capture settings other than the receiver image and added command-accept
observation. It retains both R5 timing limits with the same endpoints:
CAPTURE-write-completion to complete post-acquisition `RX_BEGIN_RAWREG` ≤200 ms,
and TX START acknowledgement to full capture return ≤2 s. The early
`RX_ACCEPT_RAWREG` endpoint is an additional gate; it does not replace or rename
the R5 endpoint. The validator rejects changes to R5's scientific/control
fields and any additional plan changes beyond the declared adaptation.

The score remains
`P = mean(i16² + q16²)` across exactly 64 reconstructed signed IQ_EST outputs,
in uncalibrated estimator-code squared. For each active block,
`D_active = P_on - (P_off_before + P_off_after)/2`; for each sham block,
`D_sham = P_sham_center - (P_off_before + P_off_after)/2`; bracket drift is
`G = abs(P_off_after - P_off_before)`. PASS still requires at least 10 of 12
active deltas positive and
`median(D_active) >= 3 * max(median(G), median(abs(D_sham)), 1 code²)`.
No p-value, calibrated power, generic signal-detection, message-recovery, or
RF-output claim follows.

## Timing contract

For active rows, keep host endpoints on `time.perf_counter_ns()`:

| Endpoint | Meaning |
| --- | --- |
| TX START acknowledgement | Host received the complete source start acknowledgement |
| GATE? query start/response | Host wrote the query and received its complete response |
| RX RAWREG write start/completion | Host began the serial write and the write API returned |
| `RX_ACCEPT_RAWREG` receipt | Host received the complete early accept line |
| `RX_BEGIN_RAWREG` first byte | Host first observed buffered bytes belonging to the post-acquisition header |
| `RX_BEGIN_RAWREG` receipt | Host received the complete post-acquisition header |
| Capture return | Host received the complete framed payload and terminator |

The exact R5 host gates remain: GATE? RTT ≤100 ms, gate-response-to-RX-write
start ≤100 ms, CAPTURE-write-completion-to-complete-`RX_BEGIN_RAWREG` receipt
≤200 ms, and TX START acknowledgement to full capture return ≤2 s. The `.002`
plan adds a separately named CAPTURE-write-start-to-complete-
`RX_ACCEPT_RAWREG` receipt limit of ≤200 ms. Report both RX_BEGIN first-byte
observation and complete-line observation; the binding 200 ms gate uses the
complete line timestamp. Never report the ACK endpoint as passing the R5
RX_BEGIN gate.

Use the qualified bounded buffered reader in `python/sdr8266/rxwire.py` for
both ASCII endpoints. It timestamps the first host observation of buffered
bytes and completion of the newline-containing read, consumes data in bulk,
and preserves any read-ahead bytes for the binary frame parser. A host buffer
timestamp is not a UART wire timestamp. The prior `.2.2` source-off receipt
recorded the first RX_BEGIN byte about 10 ms after ACK but took 3.197 s to
complete the line using a per-byte `read(1)` loop; CCOUNT-derived receiver
capture span was about 54.606 ms. See
`evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/capture-01.capture.json`
(SHA-256 `E61381D8AF54AF4FE6A5FF423DE96317BEEFA8E4EB18FC3F1C0C742B20D4A0A9`).
This is a host-read diagnostic, not evidence of a 3.197 s acquisition. Keep the
R5 2 s capture-return limit unchanged; the payload floor is 1.117 s at
115200-baud 8N1, and the buffered path must pass the full limit before the
method is physically executable.

The receiver-local checks are independent: match the accept CCOUNT reported in
`RX_ACCEPT_RAWREG` to the CCOUNT in `RX_BEGIN_RAWREG`; compute the modulo-32
accept-to-first-IQ difference and all 63 adjacent IQ CCOUNT intervals from the
hashed raw wire. At the reported 160 MHz CPU setting, require accept-to-first-IQ
≤1,600,000 cycles (10 ms), every adjacent interval positive and below 2³¹,
and total capture span ≤16,000,000 cycles (100 ms). These are CPU-local
application timing checks. They do not synchronize Board B and Board C, define
the physical IQ sample timestamp, or calibrate the RF/sample clock.

Keep the existing source gate protocol: after START, query Board B's active
symbol and ASK code, subtract the full query RTT, stale-symbol allowance and
500 µs symbol-update allowance, and require at least 600 ms conservative frame
remainder. The fixed host limit from gate response to RX write and the early
accept limit are separate operational checks. Do not combine host and CCOUNT
durations into a shared-clock claim.

Preserve all R5 first-failure, source ESTOP recovery, receiver disarm, off-state,
natural stop, and exact restoration rules.

Two historical source-off results are distinct and immutable. The 01:43Z
[session receipt](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T014332Z/session.json)
(SHA-256 `73D3203CDB94788124D10E50D4663751CFC22F36966D8140E610D32E23C40A68`)
stopped INCONCLUSIVE on row 1 because the capture lacked a complete
`RX_ACCEPT_RAWREG` line; post-hoc replay did not upgrade the session. The later
02:58Z session passed all 12/12 fixed-profile captures and restoration under
source-off conditions, with no controlled TX command. Its
[session receipt](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/session.json)
has SHA-256
`285EA572DA0007D8C939AC730FC979661C8699C1E2864238CC4B4C47CFAA4D27`, and its
[finalization receipt](../../evidence/physical/iqest-command-accept-timing-001/source-off-20261205T0258Z/finalization.json)
has SHA-256
`A02E18893060B9D9FE4220168A41A291C4F605DF31FB177F0C0C03C7989E23B2`. This
qualification's host CAPTURE-write-to-complete-accept-line interval was
169.4971/169.8322/170.5458 ms (min/median/max), within the 200 ms accept gate.
It qualifies the old source-off capture/replay/restoration path only. The
session used the per-byte line reader: capture 01's `RX_BEGIN_RAWREG` first byte
was observed 10.044 ms after the complete `RX_ACCEPT_RAWREG` line, but the full
header took 3.197 s to complete. After buffered-reader integration run a new
small source-off read-path qualification. The full TX START-ack-to-capture-return
≤2 s gate remains to be demonstrated in a later active protocol; the source-off
session does not test that gate.

## Artifact identity and readiness

The plan pins the `.2.2` image SHA `F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.
The original source-bound receipt
[`rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-source-241c1c5.json)
remains immutable at source commit `241c1c5981e11c319f1b54b01a83e5ef27b48e56`.
The candidate now pins the final refreshed
[`rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json)
(SHA-256 `A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209`)
at source commit `ef84a74464d05ea9bed91eb7ca5c58a35484ef0f`, with a passing map
receipt from `7942c751`. The receipt binds `python/sdr8266/rxwire.py` SHA-256
`66311D19C5D618176C3E5969AC646738AC74791ECC54FF19CE07A9FC75FA8D06`; focused
interruption tests are pinned at `tests/test_rxwire.py` SHA-256
`8B2FC2B3D951D7239BDBF48C30B16B6EEB96331FE2D4F321992190DAAA2B6797` from
commit `08d5d4d7791ee9e41183231bf294f49d46fcc78a`. The
same 294,304-byte image SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`. The
validator checks every receipt source hash at its exact build commit, confirms
that only the declared host-reader hash changed since the original receipt,
and keeps firmware inputs identical. The refreshed image remains 294,304 bytes with SHA-256
`F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`, and the
firmware source and PlatformIO configuration remain byte-identical from the
original build through base `6618d588e293380a944c63b802f091c2cbad3718`, the
refreshed build and current implementation. The older generic
`.2.2-160mhz.json` receipt is not used. The refreshed receipt records
`target_execution=NOT_RUN`; it proves build/image identity and linked layout,
not target execution or RF output.

A separate one-capture buffered-reader source-off runner/finalizer is defined
under `research/iqest-source-association-002/reader-smoke-001/`. It requires a
fresh A/.13, B/.18/gate-off, C/.15/off baseline, matching Board C ROM identity,
exact refreshed `.2.2` flash/readback, one finite capture, independent replay,
receiver DISARM and post-capture off checks, then the exact `.15` restoration
and final A/B/C identity/off proof. Its two 200 ms endpoints are independently
gated; its active START-ack-to-return 2 s gate remains NOT-TESTED. This new
smoke is not physically executed yet. At this freeze, the isolated `.002`
execution branch does not contain the pinned `ef84a744` `rxwire.py` and test
blobs. The runner requires the exact source commit to be an ancestor of
execution HEAD and requires both blob hashes to match, so its source guard
fails closed until the parent integrates those blobs and re-freezes the
committed runner inputs. The old-reader 02:58Z 12/12 source-off
PASS does not qualify the buffered path. The full 72-row R5-compatible active
executor/finalizer remains a separate requirement; the current R5 executor and
host-source freeze pin `.2.1`. Physical readiness stays NOT-READY until the
exact smoke and active-protocol sources, tests, CI and corresponding physical
gates qualify.
