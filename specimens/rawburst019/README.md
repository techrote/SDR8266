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

## 0.1.9 matched source-state screen

The active screen is preregistered by
[`preregister_rawburst019_ready_go.py`](../../tools/preregister_rawburst019_ready_go.py),
executed by [`run_rawburst019_ready_go.py`](../../tools/run_rawburst019_ready_go.py),
analyzed by [`analyze_rawburst019_ready_go.py`](../../tools/analyze_rawburst019_ready_go.py),
and independently checked after restoration by
[`verify_rawburst019_ready_go.py`](../../tools/verify_rawburst019_ready_go.py).
The plan freezes 16 captures as eight adjacent active/off pairs on Boards A and
C, using the same 0.1.9 image/profile on each receiver. Board B is the single
owned fixed source, radio-off by default, with at most eight explicit 30 ms
channel-1 events. Source start requires the host runner; the firmware default
is stopped. Active captures require a live gate check, a conservatively
host-estimated GO margin, and normal stop/shutdown readbacks. These host and
firmware checks do not establish independent RF power or exact sample overlap.

After the frozen plan is committed and hosted qualification passes, run this
single transaction from the repository root. It installs A then C, runs the
schedule once, restores both exact app images even if installation or capture
fails, and only analyzes/verifies a complete successful run:

Attempt 1 stopped before capture because the negative PREPARE probe omitted
receiver initialization. Attempt 2 completed one integrity-checked capture but
stopped because its host receipt omitted the 0.1.9 READY/GO lease capability
fields; it was restored and independently status-checked. The active replacement
is the distinct Attempt 3 plan. Do not rerun or alter either failed run.

```powershell
$Py = '.\.venv\Scripts\python.exe'
$Batch = 'evidence/physical/rawburst-0.1.9-ready-go-20261201'
$Attempt = Join-Path $Batch 'attempt-03'
$Plan = Join-Path $Attempt 'preregistration.json'
$Install = Join-Path $Attempt 'installation.json'
$RunDir = Join-Path $Attempt 'run'
$RunOrder = Join-Path $RunDir 'run-order.json'
$Restore = Join-Path $Attempt 'restoration.json'

& $Py tools/install_rawburst019_prepare_go_receivers.py `
  --preregistration $Plan --output $Install
$InstallExit = $LASTEXITCODE
if ($InstallExit -ne 0) {
  if (Test-Path $Install) {
    & $Py tools/restore_rawburst019_prepare_go_receivers.py `
      --preregistration $Plan --installation-checkpoint $Install `
      --output $Restore
  }
  throw 'Install failed. Keep the checkpoint and resolve restoration before any rerun.'
}

& $Py tools/run_rawburst019_ready_go.py `
  --preregistration $Plan --installation-checkpoint $Install `
  --output-dir $RunDir
$RunExit = $LASTEXITCODE
if (Test-Path $RunOrder) {
  & $Py tools/restore_rawburst019_prepare_go_receivers.py `
    --preregistration $Plan --installation-checkpoint $Install `
    --run-order $RunOrder --output $Restore
} else {
  & $Py tools/restore_rawburst019_prepare_go_receivers.py `
    --preregistration $Plan --installation-checkpoint $Install `
    --output $Restore
}
$RestoreExit = $LASTEXITCODE
if ($RestoreExit -ne 0) { throw 'Restoration failed. Preserve all evidence and recover before continuing.' }
$RestoreReport = Get-Content $Restore -Raw | ConvertFrom-Json
if ($RestoreReport.result -ne 'PASS') { throw 'Restoration is not independently marked PASS; stop and inspect the checkpoint.' }

if ($RunExit -eq 0 -and (Test-Path $RunOrder)) {
  $Analysis = Join-Path $RunDir 'analysis.json'
  $Verification = Join-Path $RunDir 'independent-verification.json'
  & $Py tools/analyze_rawburst019_ready_go.py `
    --preregistration $Plan --run-order $RunOrder --output $Analysis
  if ($LASTEXITCODE -ne 0) { throw 'Primary analysis failed; retain the restored run and inspect receipts.' }
  & $Py tools/verify_rawburst019_ready_go.py `
    --preregistration $Plan --installation-checkpoint $Install `
    --run-order $RunOrder --analysis $Analysis --restoration $Restore `
    --output $Verification
  if ($LASTEXITCODE -ne 0) { throw 'Independent verification failed; retain all receipts and inspect the mismatch.' }
}
```

The frozen plan is one-shot: stop on any failed capture or safety gate, preserve
the partial run, and do not retry or replace rows. If restoration does not
report PASS, leave the boards untouched and resolve the recorded recovery
state first. Restoration verifies app-image writes/readbacks and firmware
status; it is not a full-flash restore.

The primary endpoint is the preregistered mean-removed signed lower-20
code-norm RMS ratio within each adjacent pair. Its result is dimensionless and
does not assign physical meaning to the codes. The separate outcome labels are
acquisition integrity, commanded source-state gate, and scientific metric
screen. The independent verifier recomputes the metric directly from raw
payload bytes and checks the status, source, and restoration chain.

See the frozen preregistration and machine receipts under
[`evidence/physical/rawburst-0.1.9-ready-go-20261201`](../../evidence/physical/rawburst-0.1.9-ready-go-20261201/)
and the dated result in [`docs/RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md).
