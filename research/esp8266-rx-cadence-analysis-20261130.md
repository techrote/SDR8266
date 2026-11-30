# ESP8266 IQ_EST timestamp cadence analysis — 2026-11-30

## Implementation

[`python/sdr8266/rxcadence.py`](../python/sdr8266/rxcadence.py) and
[`tools/analyze_rx_cadence.py`](../tools/analyze_rx_cadence.py) parse archived
S26B IQ_EST frames, unwrap the 32-bit ESP8266 CCOUNT timestamps, summarize
interval distributions, fit capture-wide cadence, compare capture halves, and
list intervals outside a configurable band around the median. The analyzer
does not treat an interval deviation as a dropped RF sample. It rejects
duplicate or ambiguous/backward CCOUNT transitions, validates frame CRC and
sequence state, and hashes the input wire file.

Five deterministic tests use a separate pure-Python modular-counter and least
squares reference. They cover counter rollover, interval outliers, wire
integrity, terminal-text resynchronization, malformed data, and argument
validation.

## Archived physical capture

The input is Board A's owned-source-off baseline capture from
`board-a-ap-channel-response-20261128T0920Z-r01-ch13-off`: 4,096 IQ_EST records,
firmware 0.1.2, reported 80 MHz CPU, and `k=12`. The preserved receiver receipt
reports 64 valid frames, no CRC or sequence errors, and 9,366.585 estimator
results/s from the median CCOUNT interval. The ESP8266 receiver was enabled for
acquisition, then shut down before serial transfer. The raw wire hash in the
new analysis matches the capture receipt.

The distribution contains 4,063/4,095 intervals at exactly 8,541 cycles. Both
the 5th and 95th percentiles are also 8,541 cycles, while two intervals exceed
the analyzer's default ±10% screen: 10,964 cycles after record 0 (1.284× the
median) and 9,620 cycles after record 255 (1.126×). Therefore the previously
reported 0.486% RMS interval jitter is driven by sparse outliers that the p05/
p95 summary does not expose. The second interval aligns with the 256-record
watchdog-service point (`ESP.wdtFeed()` after index 255) in the source snapshot
available before this capture. The build receipt does not bind the binary to
an exact source revision, so this is source-aligned candidate timing, not
binary-level attribution or causal proof. The first interval's cause is
unknown.

The measured record cadence remains a finite windowed IQ_EST output cadence.
It is not a raw ADC rate, calibrated RF sample rate, or evidence that an RF
sample was lost. CPU frequency is the 80 MHz firmware/device report and is not
independently calibrated by this offline analysis. No board was accessed and
no radio command was sent for this work.

Reproduce the archived analysis with:

```powershell
.\.venv\Scripts\python.exe tools\analyze_rx_cadence.py `
  evidence\physical\rx\board-a-ap-channel-response-20261128T0920Z-r01-ch13-off.s26wire `
  --cpu-mhz 80 --expected-samples 4096 `
  --output evidence\offline\esp8266-rx-cadence-board-a-archive-20261128.json
.\.venv\Scripts\python.exe -m unittest -v tests.test_rxcadence
```

The hash-linked derived receipt is
[`evidence/offline/esp8266-rx-cadence-board-a-archive-20261128.json`](../evidence/offline/esp8266-rx-cadence-board-a-archive-20261128.json).
