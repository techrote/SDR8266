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

## Attempt 2 — capture passed; host receipt gate failed — 2026-12-01

The separate Attempt 2 plan was qualified on exact source head
`f8a65f24d17faa36b5485c9511e797a488adc4e4`. The 0.1.9 A/C receiver installs
passed write verification and full 287,216-byte image readback; the installation
receipt SHA-256 is
`1468BAD9EAE2467FC55F6347F24BD60FE565F6E758FE08A85BEDCB54AFB2D75E`. Its
first scheduled row, C/B1 bounded-active, completed a 2,048-word RAW32 capture.
The capture sidecar reports exact count, CRC, hash, zero guard/outside changes,
target overrun/unwritten checks, and receiver radio-off **PASS**. Board B
started one explicit 30 ms pulse; the gate readback and host-estimated GO
admission passed, and `TX_STOPPED` reported source radio-off and shutdown
checks. One valid GO was issued for this scheduled capture; the earlier
wrong-nonce and expired-token safety probes used invalid GO tokens only.

The runner stopped immediately after capture 1/16 with the exact error
`RAW32 0.1.9 device identity omits its READY/GO lease capability`. Its
[run-order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/run/run-order.json)
is **FAIL**, SHA-256
`0689E67CDA2364FA7FB69E4FF713CC9F0D495D05794459CBF5D2700D9D2514E7`, and
preserves the payload SHA-256
`610BE1F8721F6C55FEF950B283BFE2CA893B23F168472D987784A9DF0889C78F` and
capture-receipt SHA-256
`DED9FC4353141565E7F500DDED09E0E2D5CCEF735FA3D4A2FDCF849218453C0B`. Source
inspection found the serializer copied `raw32_capable` and `raw32_encoding`
into the per-capture device identity but dropped the simultaneously advertised
`raw32_prepare_go` and `raw32_ready_lease_ms` fields. Strict offline replay
correctly rejected that incomplete identity. No pair completed, the fixed
paired metric was **NOT-ANALYZED**, and this run makes no source-association
claim. One individual capture's integrity passing does not qualify the frozen
16-row screen.

The [restoration receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/restoration.json)
is **RESTORED-UNVERIFIED** because the run was incomplete. Both exact original
app images nevertheless passed write verification and full readback; restored
profiles and the restoration script's A/B/C safe-off check passed. A separate
[status-only postflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/postflight/)
then independently reidentified A/0.1.3, B/TX 0.1.18 and C/0.1.5, all radio-off.
COM28 remained unopened; Pico/ESP8285 and S3 endpoints were not accessed.

The receipt builder now preserves the two 0.1.9 lease capability fields from
the pre-capture INFO response. The end-to-end synthetic READY/GO test now runs
the produced capture through strict `read_raw32()` replay. All 713 local tests,
`compileall`, and `git diff --check` pass.

## Attempt 3 — distinct plan frozen after host fix — 2026-12-01

A new status-only collection at
[`attempt-03/preflight-20261201T0226Z`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preflight-20261201T0226Z/collection.json)
passed at 02:26 UTC. A/COM21, B/COM24 and C/COM12 retain the established
USB fingerprints and expected centered/off profiles. COM28 is recorded as
unassigned and unopened. The separate
[Attempt 3 preregistration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preregistration.json)
has SHA-256
`950FCFA7D104C655CF9F6952E9AC9E958A1A983178C7C3BB06628F4F22378092`.
Its 16 rows, pair order, metric, thresholds, controls and stop criteria are
unchanged; its preflight and host implementation hashes are new. It remains
**NOT-RUN** until the correction and plan commit pass hosted qualification.
Attempt 2 remains immutable and is not retried.

Attempt 3 then installed and fully read back the 0.1.9 image on A/C, but the
first C/B1 bounded-active row was rejected by an inverted host condition gate.
The capture itself passed strict offline replay and all integrity, READY/GO,
source-gate and shutdown checks; the transaction stopped at 0/16 accepted
rows, with no completed pair and the scientific metric **NOT-ANALYZED**. The
runner rejected the correct `source_off_control=false` receipt on active rows
because an equality test was mistakenly placed in its OR-of-failures
condition. See the immutable [Attempt 3 result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md),
[run order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/run-order.json),
and [restoration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/restoration.json).

The preserved active capture decodes to a constant complex lower-20 code over
2,048 samples. The new descriptive [RAW32 spectrum report](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.spectrum.json)
shows zero mean-removed windowed AC bins/RMS and separate DC `−0.5 + 0.5j`
in uncalibrated code units. This describes the saved record only: it does not
show that RF was absent or explain why the codes are constant. The report and
the reusable strict-replay analyzer are documented in
[`docs/raw32-spectrum.md`](../docs/raw32-spectrum.md).

The runner now compares `source_off_control` with the expected inverse of the
scheduled active flag, and a regression exercises active/control expected and
mismatched markers. Attempt 3 remains immutable. The three boards completed
exact A/C app-image restoration/profile checks and all-board radio-off checks;
current verified profiles are A/COM21 rawburst 0.1.3, B/COM24 TX 0.1.18, and
C/COM12 rawburst 0.1.5. COM28 remained unopened; no S3/Pico/ESP8285 endpoint
was operated. Before another capture schedule, commit and qualify the corrected
implementation, obtain a fresh status-only preflight, and freeze a separate
plan. The previous 16-row schedule has not yet been repeated under the fix.

## Acquisition diagnostic continuation — implementation candidate, 2026-12-01

The previous 16-row schedule was not repeated. Independent review of retained
records found that Attempt 2's centered 0.1.9 active record had 164 distinct
signed A/B pairs, normalized mean-removed RMS 0.07430 and lag-one coherence
0.99480, while Attempt 3's corresponding single record was constant with zero
AC RMS. Earlier centered 0.1.8 records were nonconstant. The profiles differ,
so this comparison motivates an acquisition/reproducibility diagnostic but
does not identify a cause.

The next candidate holds receiver specimen C, 0.1.9 image, 80 MHz, 115200 baud,
2,048-word count and `0x5AA` prefill fixed. It requests RX offsets 0 and +12,
with two adjacent active/off pairs per offset and counterbalanced first
condition. Board B remains TX 0.1.18 at requested offset 0, with at most four
30 ms bounded channel-1 windows. Each source-off capture requires firmware
radio-off checks before receiver initialization, after PREPARE and after
capture. The +12 condition is an uncalibrated dynamic-content control.

The implementation includes a fixed-seed plan builder, schedule and parameter
validation against analyzer constants, Board-C-only target install, an
identity-bound one-shot runner, strict `read_raw32()` replay and content
analysis, and a restoration validator that depends on the exact frozen plan,
identity baseline and recovery image rather than experiment-source hashes.
Restoration scans the known version/baud pairs so it can still issue OFF if a
write leaves C on the target image. The analyzer checks capture identities and
the expected schedule in addition to payload and sidecar hashes. A centered
only code-domain PASS now receives a consistent disposition label.

The focused analyzer/workflow/spectrum tests pass **24/24** and the full local
suite passes **735 tests**; `compileall` and `git diff --check` also pass at
this working tree. Hosted checks are still pending; no new plan has been
frozen and no additional hardware was
operated. After qualification, the next physical sequence is: fresh
status-only preflight on A/B/C, commit the resulting plan, install C only, run
once without replacing failed rows, restore exact C 0.1.5/160 MHz/460800, and
require all A/B/C radios off. Pico/S3 endpoints are excluded and remain
unopened. Detailed execution instructions are in
[`specimens/rawburst019/README.md`](../specimens/rawburst019/README.md).

## Replacement acquisition diagnostic — 2026-12-01 03:50 UTC

The first eight-capture candidate is preserved as **SUPERSEDED / NOT-RUN**
under `evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-01/` (plan
SHA-256 `E7B138FE616ACDCFADE959A00F8CE47EA75F9FCBD43CB4C5BC092E64570EE269`).
Read-only review found that its label and required +12 slope/dynamics screen
called an unvalidated setting a positive control. Historical Board A / 0.1.3
data had zero active slope at requested RX +12, so this setting is retained as
an exploratory comparison condition, not a presumed success. This prior
result uses a different receiver and firmware and does not predict Board C / 0.1.9.

The analyzer now reports +12 active-record consistency separately and never
uses it to suppress either requested offset's matched-pair outcome. When one
offset's source-off RMS is below the fixed floor, that offset is
**INCONCLUSIVE**; the other offset still receives its own disposition. New
regressions cover both a +12 active-content failure and a +12 control-floor
case alongside a centered pair-screen PASS. Analysis output schema is now
`sdr8266-rawburst019-acqdiag-analysis/2`.

Attempt 02 corrected the positive-control label but remained too coupled: an
inconclusive +12 source-off floor could still override a centered PASS in the
top-level disposition. That uncommitted, **NOT-RUN** plan remains preserved at
`attempt-02/`. Final replacement plan is
[`attempt-03/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
It binds the complete current source hashes, reports each offset's paired
result independently, and retains the eight randomized/counterbalanced rows
and maximum of four 30 ms source events. The bound 03:46 UTC status-only A/B/C
preflight passed with COM28 unassigned/unopened and all three radios off. No
install, capture or source event has occurred for any diagnostic plan. The
implementation and final plan must be committed and hosted-qualified before
the Board-C-only install and run.

## Completed acquisition diagnostic — 2026-12-01 04:46 UTC

This closeout supersedes the pre-run state above. It concerns the separate
`rawburst-0.1.9-acqdiag-20261201/attempt-03/` tree; it is distinct from the
earlier READY/GO failure's similarly named attempt-03 directory.

The final, hosted-qualified plan (SHA-256
`D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`)
completed 8/8 captures on Board C. Acquisition integrity, source gate and
admission checks, bounded 30 ms stop/recovery, negative/replay-token probes,
the registered per-offset RMS screens, exact C 0.1.5 app-image restoration,
and all-board radio-off gates passed. The centered and exploratory +12 screens
both passed their two pairs; ratios were 8.1108 / 52.6146 and 102.7373 /
152.0727 respectively. Centered active RMS was 0.03927 for the first pair and
0.19194 for the second, so keep the conclusion at small-screen scale.

The independent standard-library verifier
[`tools/verify_rawburst019_acqdiag.py`](../tools/verify_rawburst019_acqdiag.py)
does not import the primary replay/analyzer. Its
[verification receipt](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json)
binds the frozen plan and implementation/build hashes, A/B/C identities and
profiles, contained run paths, all eight payload/sidecar SHA/CRC chains,
independently decoded signed lower-20 A/B metrics, registered pair screens,
analysis summaries, restoration and final radio-off statuses. It reproduced
all primary per-capture metrics exactly (maximum absolute difference 0.0).
This PASS does not establish calibrated RF presence/output or exact overlap,
sample-rate scale, generic I/Q semantics or second-receiver replication.

The [run order](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json)
has SHA-256 `4E1FBEAB9AF9BCC28CC00A1632F65CA38F8F80438005DE21A156281B1F412AC1`;
the [analysis](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json)
has SHA-256 `79E8411C0C3EB2B9823F9B1B1185073D2B28725EFAF7362F186389BCFFD1A111`;
the [restoration](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json)
has SHA-256 `D2B2EBA342BBD171C6CE9E4323658C55272D78E80808C4C0A1B63580F4447F78`.
Board C returned to exact 0.1.5 / 160 MHz / 460800 baud app image. A/B/C were
verified radio-off. This was not full-flash restoration; no S3, Pico/ESP8285,
or COM28 endpoint was operated. The one-shot plan/output paths are closed.

## Next R&D candidate — centered Board A/C replication

The strongest follow-up is an 8-capture centered-only matched receiver screen:
Boards A and C both on the same RAW32 0.1.9 / 80 MHz / 115200 image, Board B
held at TX 0.1.18 / requested offset 0, two adjacent source-off/active pairs
per receiver, one active-first and one off-first pair on each receiver, receiver
order A→C then C→A, and no more than four 30 ms windows. Gate each receiver
independently: both controls above the fixed 0.001 RMS floor and both
active/off RMS ratios at least 3; the replication passes only if both receivers
pass. Keep acquisition, source-state and safe-off outcomes separate. The
question is whether centered Board C response reproduces on Board A under the
same image/profile. Earlier 0.1.8 ratios were post-hoc and do not count as
confirmatory. The 4.9x difference in centered active RMS motivates reporting
per-pair variation.

This candidate is not yet preregistered or executed. It is within existing
ESP8266 authorization but requires fresh status-only A/B/C identity checks,
new plan/source hashes, new evidence paths, per-board restore images (A/0.1.3
and C/0.1.5), and independent final off verification. Keep all S3/Pico/hybrid
interfaces closed. The implementation follow-up should version the acqdiag
schema and extend installation, runner, analysis and restoration to bind both
receiver identities rather than copying the old 16-row sweep.

## Matched A/C v2 implementation status — 2026-12-01 06:11 UTC

The proposed cross-receiver replication is now executable in a versioned v2
workflow. Its fixed schedule is A-P1, C-P1, C-P2, A-P2, with one active-first
and one off-first adjacent pair for each receiver. Both receiver images are
RAW32 0.1.9 / 80 MHz / 115200; Board B stays TX 0.1.18 at requested offset 0.
The plan permits eight captures and at most four commanded 30 ms channel-1
gate pulses. The firmware separately reports a 100 ms ESP8266 SDK timer
callback as a software gate-off fallback; this is not a hardware-timed
guarantee or an RF-duration measurement. The plan freezes both values and the
runner/verifier require the exact start acknowledgment. It gates each receiver
independently on both source-off controls being above 0.001 mean-removed RMS
and both active/off ratios being >=3.0. No receiver-averaging can turn a
failure or inconclusive pair into a PASS.

The implementation includes fresh status-only A/B/C preflight validation,
source/build/code hash binding, exact A/C image install/readback and restore, a
stop-on-first-failure runner, primary per-pair analysis, and a standard-library
verifier that independently decodes lower-20 signed fields and rechecks
byte/token/guard/source-stop evidence. Independent design review confirmed
this addresses a real gap: the earlier 0.1.8 ratios were post-hoc, the 56-capture
A/C phase-slope screen was inconclusive under different settings, and the
completed 0.1.9 result had only Board C. The experiment supports a small
fixed-profile, two-pair receiver screen only; it cannot establish RF
causality/output, calibrated sample rate/amplitude, exact RF/capture overlap,
generic I/Q semantics or population-level repeatability.

An audit found final safe-off was preceded by a checkpoint write that could
abort cleanup. Install/run now safe-off before their terminal writes; restore
continues exact A/C app images and final safe-off even if checkpoint persistence
fails. Such runs are marked FAIL and not analyzed. Base commit `4863a40` passed
its hosted checks. After the safety-review correction, 39 focused v2 tests,
all 780 repository tests in 64.379 s, compileall and selected CLI help pass
locally. Correction commit `62ed21c` is committed locally and awaits
push/hosted qualification. The v2 plan is NOT-FROZEN and NOT-RUN;
the 04:46 A/B/C all-off state is the last recorded physical state. Fresh
status-only preflight, a separately committed/hosted plan, and final
restoration/off checks remain gates to physical execution.

## Superseding v2 continuation — 2026-12-01 06:24 UTC

The duration clarification is now pushed as `65c329f`; all 12 PR #16 hosted
check rows pass. Fresh fingerprint-based status-only identification mapped
A/COM21, B/COM24 and C/COM12 and left the fourth CH340, COM28, unassigned and
unopened. Profiles match the expected restoration baseline and all radios
ended off. See the [preflight](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json).

Initial plan generation exposed two validator defects before any firmware was
flashed: the 0.1.9 build receipt names its exact repository-relative image,
and the plan sampled preflight age slightly before its own creation time.
Accepting only the exact relative path or basename and using one frozen UTC
timestamp fix these checks. Regression tests cover wrong-path tampering and
plan generation without an explicit timestamp. The corrected plan is
[frozen **NOT-RUN**](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json),
SHA-256 `DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C`,
and locally validates against the fresh preflight. No capture or source event
has occurred. The fixes, plan and status receipts require a coherent commit,
push and hosted qualification before the one-shot install/run. This section
supersedes the pending-check status above; earlier evidence remains unchanged.
