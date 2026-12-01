# RAW32 0.1.9 READY/GO source-state screen — 2026-12-01

## Frozen question and plan

The registered question is whether the dimensionless, mean-removed signed
lower-20 code-norm RMS responds consistently to Board B's commanded bounded
source state on two same-hardware receivers. The fixed plan uses one 0.1.9
receiver image on Boards A and C, eight adjacent source-off/active pairs, a
single `0x5AA` prefill, and at most eight explicit 30 ms Board B events. Its
analysis, controls, admission margin, stop criteria and interpretation limits
are frozen in the original
[preregistration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preregistration.json),
SHA-256 `CA3FAFA63485FE6993321536571B76CCD737291DDC11C43B1D551A076F56262D`.

## Attempt 1 — preflight FAIL; restored

Dedicated hosted qualification passed on commit `94e0d70` before installation.
Board A and Board C each accepted the exact 287,216-byte 0.1.9 image; write
verification and full image-length readback matched
`286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`. The
[installation receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/installation.json)
has SHA-256 `5F981A5336795EC50BF643ABFB8926BC5C9D85EBA7FD15EECBEBA6761F3DBD23`.
All installed profiles were verified at 80 MHz / 115200 and all three boards
reported radio off.

The first runner attempt stopped in its protocol preflight on the first
`RAW32 PREPARE` with exact response `ERR RAW32 PREPARE failed radio_off=1`.
The [run-order receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/run/run-order.json)
is **FAIL**, SHA-256
`C8B5D0219693521D4DD24AF75AEDBEFF66F9895181AEB17211C20E00A0849E28`: zero of
16 captures, zero protocol probes completed, and no source event. It records
all-board radio-off verification. There is no sample analysis.

The immediate source-level cause is the negative-probe path omitted `INIT`
before issuing `PREPARE`. Firmware `prepareRaw32()` requires `rxReady`; boot
and `OFF` leave it false. The ordinary capture path correctly initializes
the receiver before its prepare callback. The generic firmware error only
reports that `PREPARE` failed while confirming radio-off, so `rxReady=false`
is an inference from the off-state and command sequence, not a separately
telemetried failure code.

The [restoration receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/restoration.json)
is **RESTORED-UNVERIFIED** because the run did not complete, SHA-256
`C99B8146A90B8A067DD86668D1E30063AFF64BA8B2037814B2878447257B526B`.
Both exact prior app images passed write verification and full readback:
Board A 0.1.3, `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`;
Board C 0.1.5, `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
Restored-profile checks and final all-board safe-off passed.

The [post-restoration status-only preflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preflight-init-fix-20261201T0154Z/collection.json)
passed at 01:55 UTC: A/COM21, B/COM24, C/COM12 and their established USB
fingerprints/profiles were reidentified and radio-off. COM28 appeared in
enumeration but remained unassigned and unopened. No Pico/ESP8285 or S3 device
was accessed.

## Corrected probe path — software qualification pending

The host probe now explicitly sends `INIT 1 0` and validates channel-1,
centered `rx-idle` status before each of its two negative `PREPARE`s. It
reinitializes after a wrong-token rejection, which correctly turns the radio
off before the expired-token probe. The regression test asserts both INIT to
PREPARE transitions, zero valid GO requests, and final radio-off state.

The targeted protocol module passes 17 tests, the complete local suite passes
713 tests, Python compileall passes, and `git diff --check` passes. The
corrected implementation and Attempt 1 evidence are committed as `04a2791`,
with the stricter transition-order regression in `959a9b9`. Hosted jobs for
the current head are queued; no physical use of the correction has occurred.

A distinct Attempt 2 plan is now frozen at
[`attempt-02/preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/preregistration.json),
SHA-256 `CF2A394076BD1A0DAC8040F2075BBC025C035102B8E8BD3F7CE23349C08A9CBA`.
It binds the new probe implementation to the 01:55 UTC post-restoration
preflight, SHA-256
`85BC74742C2F839BD2CA66EB4A46B5C4629D2F61B119DA273E85655CD34BB69E`. Offline
install and runner validation pass for all 16 schedule rows and three device
identities. The fixed analysis rules and stop criteria compare byte-for-byte
equal to Attempt 1; only preflight and implementation hashes differ. The plan
is **NOT-RUN**. Commit and hosted-qualify this replacement plan before the
separate Attempt 2 install/run/restore transaction. Never reuse or alter
Attempt 1's plan or evidence.

Neither a successful READY/GO protocol nor a code-domain association calibrates
RF output, ADC voltage, sample rate, absolute carrier frequency, exact RF/sample
overlap, or generic I/Q semantics.
