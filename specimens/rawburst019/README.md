# RAW32 PREPARE/GO receiver 0.1.9

This isolated ESP8266EX target adds a one-shot PREPARE/READY/GO protocol to
finite RAW32 capture. It is a controlled acquisition experiment, not a
continuous receiver, calibrated SDR, or claim that the upper 12 transported
bits contain additional sample precision.

## Firmware contract

Build with the pinned ESP8266 platform/core from this directory:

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

The primary endpoint is the preregistered mean-removed signed lower-20
code-norm RMS ratio within each adjacent pair. Its result is dimensionless and
does not assign physical meaning to the codes. The separate outcome labels are
acquisition integrity, commanded source-state gate, and scientific metric
screen. The independent verifier recomputes the metric directly from raw
payload bytes and checks the status, source, and restoration chain.

See the frozen preregistration and machine receipts under
[`evidence/physical/rawburst-0.1.9-ready-go-20261201`](../../evidence/physical/rawburst-0.1.9-ready-go-20261201/)
and the dated result in [`docs/RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md).
