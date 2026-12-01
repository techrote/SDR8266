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

## 0.1.9 physical batches and current diagnostic candidate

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

The next candidate is a separately frozen eight-capture Board C diagnostic.
It uses the exact 0.1.9/80 MHz/115200 profile, alternating adjacent
bounded-active/source-off pairs at requested receiver offsets 0 and +12. Each
offset has one active-first and one off-first pair; Board B remains TX 0.1.18,
offset 0, with at most four explicit 30 ms channel-1 source windows. The +12
condition is a code-dynamics positive control, not a frequency reference. The
fixed analyzer keeps strict acquisition replay, three source-off status checks,
code diversity, DC mean, mean-removed RMS, lag-one coherence and phase slope as
separate outputs. Its paired 3x RMS threshold is a screening rule, not a
significance or RF-detection bound.

The diagnostic implementation is in
[`preregister_rawburst019_acqdiag.py`](../../tools/preregister_rawburst019_acqdiag.py),
[`install_rawburst019_acqdiag_receiver.py`](../../tools/install_rawburst019_acqdiag_receiver.py),
[`run_rawburst019_acqdiag.py`](../../tools/run_rawburst019_acqdiag.py),
[`analyze_rawburst019_acqdiag.py`](../../tools/analyze_rawburst019_acqdiag.py),
and [`restore_rawburst019_acqdiag_receiver.py`](../../tools/restore_rawburst019_acqdiag_receiver.py).
It is not ready for physical execution until this implementation is committed
and hosted qualification passes, followed by a fresh status-only A/B/C
preflight and a new committed preregistration. The preflight must reidentify
only Boards A/B/C; no S3 or Pico/ESP8285 port is to be opened. The candidate
restores Board C to exact rawburst 0.1.5/160 MHz/460800 baud and finishes with
all three ESP8266 boards verified radio-off.

Preserve any partial run and never retry a failed row. If the main runner
stops, execute the restore command with its exact plan and install checkpoint;
restoration has a recovery-mode validation path and probes the known firmware
profiles so a failed app write cannot strand Board C outside the restore
procedure. App-image readback is not a full-flash backup or restore.

The historical 16-row attempt plans and receipts, their implementation notes,
and the Attempt 3 disposition are linked from
[`docs/RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md) and
[`research/rawburst019-ready-go-20261201.md`](../../research/rawburst019-ready-go-20261201.md).
