# RAW32 PREPARE/GO receiver 0.1.9

This isolated ESP8266EX target adds a one-shot PREPARE/READY/GO protocol to
finite RAW32 capture. It is a controlled acquisition experiment, not a
continuous receiver, calibrated SDR, or claim that the upper 12 transported
bits contain additional sample precision.

## Firmware contract

Build with the pinned ESP8266 platform/core from the repository root:

```powershell
.venv\Scripts\pio.exe run -d specimens\rawburst019
.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst019\.pio\build\rawburst019080raw32\firmware.elf `
  --output evidence\build\rawburst-memory-map-0.1.9-raw32.json
.venv\Scripts\python.exe tools\build_rawburst019_receipt.py --force
```

The target uses 80 MHz CPU, 115200 baud 8N1, a 2,048-word maximum, centered
receiver PLL, and radio-off return. `RAW32 PREPARE` fills and reads back the
requested complete buffer before replying READY with sequence, nonce, lease,
prefill and CRC. The host validates that reply before a single token-bound
`RAW32 GO`. Firmware consumes the one-shot token before acquisition and rejects
wrong, repeated, malformed or expired GO requests radio-off. The READY lease is
1,500 ms; the host independently refuses READY-to-GO delay beyond 500 ms.

The PREPARE CRC records the buffer before source activation. The capture trailer
echoes the cached token/CRC; that is not a post-GO measurement that the buffer
remained unchanged. A valid capture still has separate exact-count, CRC, guard,
unwritten-word, overrun and radio-off gates. RAW32 bits 20–31 stay opaque.

The pre-run wrong-nonce and expired-token probes explicitly initialize the
receiver on channel 1 before each PREPARE. Each rejected GO returns it to
radio-off, so the receiver is initialized again before the second probe. The
probes never send a valid GO or open the source board.

The host capture protocol is implemented in
[`rawburst019.py`](../../python/sdr8266/rawburst019.py); it shares the guarded
finite-capture path in [`rawburst_capture.py`](../../python/sdr8266/rawburst_capture.py).
The profile compatibility lock serializes temporary legacy parser profiles
across threads.

## 0.1.9 physical batches and completed acquisition diagnostic

The original 16-capture matched-receiver screen used the preregistration,
runner, analyzer and verifier linked above. It is now closed. Attempt 1 stopped
before capture because the negative PREPARE probe omitted receiver
initialization. Attempt 2 stopped after one integrity-checked capture because
its host receipt omitted READY/GO lease capability fields. Attempt 3 installed
the exact target on A/C, accepted one valid C bounded-active capture, then
stopped because the runner compared the correct `source_off_control` marker
with an inverted failure condition. It accepted 0/16 rows, produced no matched
pairs, and its scientific result is **NOT-ANALYZED**. Do not rerun or edit any
of those one-shot plans or receipts.

Attempt 3's one payload passes strict replay and integrity checks. Its decoded
lower-20 signed A/B pairs are constant, so the descriptive mean-removed
Hann-spectrum has zero AC bins and no selected peak. This does not establish
RF absence, acquisition failure or a cause for constant codes. The separate
offline analyzer and its limits are documented in
[`raw32-spectrum.md`](../../docs/raw32-spectrum.md). Complete run, spectrum,
install and restoration receipts remain under
[`attempt-03`](../../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/).

The completed experiment used a frozen eight-capture Board C diagnostic. It used the
exact 0.1.9/80 MHz/115200 profile, alternating adjacent bounded-active/source-off
pairs at requested receiver offsets 0 and +12. Each offset has one active-first
and one off-first pair; Board B remains TX 0.1.18 at requested offset 0, with at
most four explicit 30 ms channel-1 source windows. The +12 setting is an
exploratory secondary condition, not a validated positive control: the earlier
Board A / rawburst 0.1.3 RX-offset screen had zero active slope at +12. The
current analyzer reports the +12 active-record consistency screen separately;
it cannot suppress the centered or paired outcomes. Per-offset active/off
ratios, acquisition integrity, source-state checks, code diversity, DC mean,
mean-removed RMS, lag-one coherence and phase slope remain separate outputs.
The paired 3x RMS rule is a screening threshold, not a significance or
RF-detection bound.

The first uncommitted candidate plan is retained as superseded history at
[`attempt-01/preregistration.json`](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-01/preregistration.json),
SHA-256 `E7B138FE616ACDCFADE959A00F8CE47EA75F9FCBD43CB4C5BC092E64570EE269`.
It has no captures and was superseded before installation because it required
an unvalidated +12 positive control. The replacement plan is
[`attempt-02/preregistration.json`](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-02/preregistration.json),
SHA-256 `C1F235805B440E6499DD72C989548F335E5A10E9FBDEA205C5DA46E15F13BCF2`.
That candidate was superseded before commit after a regression exposed that an
inconclusive +12 control floor could also mask the centered outcome. The final
replacement is [`attempt-03/preregistration.json`](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
Its immutable `NOT-RUN` field records the state when frozen; the run and
analysis receipts below record the completed execution. It binds the
status-only A/B/C preflight at
[`preflight-20261201T034606Z`](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/preflight-20261201T034606Z/),
which passed with COM28 unassigned/unopened and no capture or RF stimulus.

The diagnostic implementation is in
[`preregister_rawburst019_acqdiag.py`](../../tools/preregister_rawburst019_acqdiag.py),
[`install_rawburst019_acqdiag_receiver.py`](../../tools/install_rawburst019_acqdiag_receiver.py),
[`run_rawburst019_acqdiag.py`](../../tools/run_rawburst019_acqdiag.py),
[`analyze_rawburst019_acqdiag.py`](../../tools/analyze_rawburst019_acqdiag.py),
[`restore_rawburst019_acqdiag_receiver.py`](../../tools/restore_rawburst019_acqdiag_receiver.py),
and the independent standard-library
[`verify_rawburst019_acqdiag.py`](../../tools/verify_rawburst019_acqdiag.py).
The run completed 8/8 captures with all four bounded 30 ms windows and
wrong-nonce, expired-lease and duplicate-token checks passing. Both requested
offsets passed their two-pair active/off code-domain RMS screens. The
independent verifier confirmed all payload/sidecar hashes and CRCs, matched
all reported metrics exactly, bound the frozen plan, source hashes, device
identities, analysis summaries and exact installation/restoration images, and
verified A/B/C radio-off receipts. See the [run order](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json),
[analysis](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json),
[independent verification](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json),
[installation](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/installation.json),
and [restoration](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json).

Interpret the PASS narrowly: one Board C / one image / two pairs per offset;
the controls characterize source-off firmware status, not ambient RF. GO timing
uses host estimates and does not provide a shared RF/sample clock. These
receipts do not establish RF detection or output, calibrated carrier/sample
rate, generic complex-I/Q semantics, or replication on a second receiver.
Board C was restored to exact rawburst 0.1.5 / 160 MHz / 460800 baud by app
image readback; A/B/C were verified radio-off. This was not a full-flash restore.
No S3, Pico, ESP8285 or unassigned COM28 endpoint was operated.

Attempt-03's output paths are closed; never rerun it or replace a row. Future
plans must use new evidence paths. If a future runner stops, use its exact plan
and installation checkpoint with the restoration tool; its recovery-mode path
probes known firmware profiles. App-image readback is not a full-flash backup
or restore.

The following is the executed installation, run, restoration and analysis
sequence retained for audit. Do not execute it again against attempt-03:

```powershell
.venv\Scripts\python.exe tools\install_rawburst019_acqdiag_receiver.py `
  --preregistration evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\preregistration.json `
  --output evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\installation.json

.venv\Scripts\python.exe tools\run_rawburst019_acqdiag.py `
  --preregistration evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\preregistration.json `
  --installation-checkpoint evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\installation.json `
  --output-dir evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run

.venv\Scripts\python.exe tools\restore_rawburst019_acqdiag_receiver.py `
  --preregistration evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\preregistration.json `
  --installation-checkpoint evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\installation.json `
  --run-order evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\run-order.json `
  --output evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\restoration.json
```

Restoration is mandatory after any runner PASS, FAIL or interruption. If the
runner did not create `run-order.json`, omit only the `--run-order` argument;
still restore and record the outcome. Run analysis only after a complete
eight-row PASS, protocol safety probes, restoration PASS and all-board
radio-off PASS:

```powershell
.venv\Scripts\python.exe tools\analyze_rawburst019_acqdiag.py `
  --run-order evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\run-order.json `
  --output evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\analysis.json
```

The independent verifier produced the [final verification receipt](../../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json)
with this command:

```powershell
.venv\Scripts\python.exe tools\verify_rawburst019_acqdiag.py `
  --run-order evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\run-order.json `
  --analysis evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\analysis.json `
  --preregistration evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\preregistration.json `
  --installation-checkpoint evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\installation.json `
  --restoration evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\restoration.json `
  --output evidence\physical\rawburst-0.1.9-acqdiag-20261201\attempt-03\run\independent-verification-final.json
```

The historical 16-row attempt plans and receipts, their implementation notes,
and the Attempt 3 disposition are linked from
[`docs/RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md) and
[`research/rawburst019-ready-go-20261201.md`](../../research/rawburst019-ready-go-20261201.md).

## Centered matched Board A/C replication — v2

This is the next experiment after the completed single-Board-C screen. It asks
whether the centered commanded-source-state code-domain result reproduces on
both Boards A and C with the same RAW32 0.1.9 / 80 MHz / 115200 receiver image.
Board B remains TX 0.1.18 at requested offset 0. The fixed schedule contains
two adjacent source-off/active pairs per receiver, one active-first and one
off-first per board, and no more than four 30 ms commanded channel-1 pulses.
The source also reports a separate 100 ms ESP8266 SDK timer callback deadline
as a software gate-off fallback. That callback is not a hardware-timed
guarantee or a measurement of RF duration. Each receiver is judged separately:
both source-off mean-removed RMS values must be strictly above 0.001 and both
active/off ratios must be at least 3. Overall replication passes only if A and
C each pass. A control-floor miss is INCONCLUSIVE for that pair; it is never
pooled with the other receiver.

The scientific claim is limited to the fixed receiver profiles, commanded
Board B state, lower-20 signed code-domain RMS and the stated two-pair screen.
The off control is firmware radio-off status, not a measurement of ambient RF.
Source gate/status readbacks do not independently measure RF output or prove
exact RF/capture overlap. This experiment does not calibrate frequency, sample
rate or amplitude and does not establish generic complex-I/Q semantics or
population-level repeatability. The schedule, fixed threshold and interpretation
must be frozen before installation; do not add rows or revise gates after seeing
capture data.

After the v2 code commit has passed hosted qualification, positively reidentify
the three ESP8266 boards from current USB enumeration and their frozen hardware
fingerprints. Use the status-only tool to collect fresh A/B/C profiles. It
requires Board A rawburst 0.1.3 / 80 MHz / 115200, Board B TX 0.1.18 stopped,
and Board C rawburst 0.1.5 / 160 MHz / 460800. It ends with all three boards
radio-off. Port names are live locators; do not assign board ownership from a
COM number alone.

Example PowerShell sequence from the repository root (replace the three port
variables with the freshly identified CH340 locators):

```powershell
$preflightDir = "evidence\physical\rawburst-0.1.9-acqdiag-v2-20261201\preflight-<UTC-stamp>"
.venv\Scripts\python.exe tools\prepare_raw32_preflight.py `
  --board-a-port $boardA --board-b-port $boardB --board-c-port $boardC `
  --output-dir $preflightDir

$collectionPath = Join-Path $preflightDir "collection.json"
$collection = Get-Content $collectionPath -Raw | ConvertFrom-Json
$stamp = [DateTimeOffset]::Parse($collection.created_utc).UtcDateTime.ToString("yyyyMMdd'T'HHmmss'Z'")
$collectionHash = (Get-FileHash $collectionPath -Algorithm SHA256).Hash.Substring(0, 10)
$runRoot = "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-$stamp-$collectionHash"
$plan = "$runRoot/preregistration.json"
.venv\Scripts\python.exe tools\preregister_rawburst019_acqdiag_v2.py `
  --preflight-dir $preflightDir --output $plan
```

Commit and push the generated plan, then wait for its hosted checks to pass
before installing either receiver. The preflight must still be within 30
minutes and all frozen source/build hashes must match. The install and run paths
are fixed in the plan; the runner rechecks live USB fingerprints and installed
profiles before any capture. Board A/C flash operations are exact app-image
writes with full image-length readback. Board A restores from the exact 0.1.3
image and Board C from the exact 0.1.5 image; this is not a full-flash restore.

```powershell
$frozen = Get-Content $plan -Raw | ConvertFrom-Json
$installation = $frozen.outputs.installation_checkpoint
$runOrder = $frozen.outputs.run_order
$analysis = $frozen.outputs.analysis
$verification = $frozen.outputs.independent_verification
$restoration = $frozen.outputs.restoration_checkpoint

.venv\Scripts\python.exe tools\install_rawburst019_acqdiag_v2.py `
  --preregistration $plan --output $installation

.venv\Scripts\python.exe tools\run_rawburst019_acqdiag_v2.py `
  --preregistration $plan --installation-checkpoint $installation `
  --output-dir (Split-Path $runOrder)

.venv\Scripts\python.exe tools\restore_rawburst019_acqdiag_v2.py `
  --preregistration $plan --installation-checkpoint $installation `
  --run-order $runOrder --output $restoration
```

Restoration is mandatory after a run PASS, FAIL, or interruption. If no
run-order file was created, omit only `--run-order`; restore from the frozen
plan and installation checkpoint. Analyze only after a complete 8/8 run,
restoration PASS and final A/B/C radio-off PASS:

```powershell
.venv\Scripts\python.exe tools\analyze_rawburst019_acqdiag_v2.py `
  --preregistration $plan --installation-checkpoint $installation `
  --run-order $runOrder --restoration $restoration --output $analysis

.venv\Scripts\python.exe tools\verify_rawburst019_acqdiag_v2.py `
  --run-order $runOrder --analysis $analysis --preregistration $plan `
  --installation-checkpoint $installation --restoration $restoration `
  --output $verification
```

Each tool runs final A/B/C safe-off before its final receipt write. The
restoration tool continues exact A/C image restores and final safe-off after a
checkpoint write error, reports the persistence failures, and exits with a
non-PASS result. If the evidence volume fails during capture, do not resume or
repeat the TX schedule. Use the frozen plan and existing installation
checkpoint to run the restoration command immediately. The TX firmware reports
a 100 ms SDK timer callback deadline as a software gate-off fallback; it is not
a hardware-timed guarantee or an RF-duration measurement. After storage is
available, collect fresh status-only A/B/C receipts to document the restored
profiles and off state.
An incomplete run is not eligible for scientific analysis.

If installation fails after the initial installation checkpoint was written,
inspect that checkpoint and restore immediately with the same restoration
command, omitting `--run-order` because acquisition has not started. A
checkpoint write failure before any flash command means no installation was
attempted; in that case, use the status-only preflight tool to confirm the
profiles and radio-off state.

## Board C serial-session crossover — completed 2026-12-01

This section supersedes the earlier v2 “next experiment” status above. The
completed crossover compared four fresh-open captures against four captures
through one caller-owned receiver session. The frozen
[plan](../../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/preregistration.json),
[run order](../../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/run-order.json),
[independent verification](../../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/independent-verification.json),
[analysis](../../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json),
and [restoration](../../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/restoration.json)
are immutable; do not execute this plan again.

The borrowed-session API now lives in
[`rawburst019_serial_session.py`](../../python/sdr8266/rawburst019_serial_session.py)
so the historical fresh-open implementation in `rawburst019.py` remains
byte-for-byte hash-stable for prior plans. `capture_raw32_019_serial()` uses a
caller-owned, already-open receiver serial object, issues explicit receiver
initialization before each capture, and does not flush or close the receiver.
The caller must identify the USB fingerprint, open at the selected baud and
drain any prior protocol response. Only the source port is opened and closed
inside each capture. The crossover's tests cover repeated sequence handling,
source-off checks, and proof that the borrowed receiver is neither closed nor
reset.

All four active mean-vector magnitudes exceeded their paired off controls.
Exact constant records were not reproduced: both source states had 0/4
constant records in each mode. A persistent-session active capture had eight
distinct lower-20 words and a 1,300-sample identical run, but the mode effect
remains **INCONCLUSIVE** under the fixed two-pair-per-mode descriptive design.
Board C was restored to the exact 0.1.5 application image and A/B/C were
verified radio-off. This does not calibrate RF output, sample rate, ambient RF
or generic complex-I/Q semantics. See the
[research note](../../research/rawburst019-bootmode-crossover-20261201.md) for
the source-hash-linked verifier/analyzer correction record and next control.
