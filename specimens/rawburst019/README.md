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
