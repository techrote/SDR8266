# SP8ESA IQLIF reconstruction

## Reference and purpose

The target is the receive loop at the pinned [SP8ESA revision `a5bc0f3`](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/blob/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e/CW_CARRIER_TEST/CW_CARRIER_TEST.ino#L961-L1038). This is an independent implementation and arithmetic model; no upstream firmware or source file is imported.

The upstream loop reads 32-conversion estimator results, removes a slowly tracked I/Q offset, translates with a CPU-cycle NCO and applies a two-stage CIC. It defaults to decimation 15 and scales by `5 + ceil(2 log2 D)`. Its reported estimator cadence, SNR, image rejection and RF behavior remain external claims.

## Host arithmetic specimen

[`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py) takes synthetic signed estimator register words and cycle-counter values. It preserves the upstream operation order and modulo-u32 integrator/comb arithmetic, then returns bounded signed-16-bit I/Q. Its timestamp fields are acquisition-loop anchors; they do not model target UART emission timing.

The independent CIC oracle uses a wide-integer triangular FIR rather than reusing the model's integrator implementation. Host tests cover D=4, 15, 16 and 63, modulo-u32 wrap, positive and negative residual tones, DC settling, cadence derived from cycle-count deltas and counter wrap. The [deterministic qualification tool](../tools/qualify_sp8esa_iqlif.py) passes with the recorded result:

| Synthetic case | Result |
|---|---:|
| +4 kHz residual, D=15 | FFT peak +3,998.75 Hz |
| −4 kHz residual, D=15 | FFT peak −3,998.75 Hz |
| DC only after tracker settling | 2.02 output-count RMS |
| Fixture cycle-counter wrap | Crossed in both tone cases |

Reproduce without hardware:

```powershell
.\.venv\Scripts\python.exe tools\qualify_sp8esa_iqlif.py `
  --output evidence\offline\sp8esa-iqlif-reference-reproduced.json
.\.venv\Scripts\python.exe -m unittest -v tests.test_sp8esa_iqlif_reference
```

The checked-in [receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json) is `DERIVED/SIMULATED`. The fixture requests 550 k estimator windows/s and models 160 MHz; these are inputs selected for the simulation, not measurements on either supplied board. The host sine table may differ by one count from target `sinf` rounding. There is no analog front end, ROM estimator, AGC, UART or thermal model.

## ESP8266 target continuation

The local RX 0.1.15 low-IF specimen uses the same estimator window, DC tracker, NCO phase convention and CIC topology, but it clamps mixer inputs and applies a bounded `512 / D²` relative normalization to keep its advertised D≤512 arithmetic safe. Its 100 kHz / D=256 ASK recovery remains INCONCLUSIVE. RX 0.1.16 exposes D=4..512 to reach the upstream D=15 operating point, without changing the existing bounded output scaling. Do not treat either as an exact port of the upstream output scaling.

RX 0.1.16 accepts D=4..512 for the bounded low-IF capture command while leaving ordinary IQ_EST behavior unchanged. Board A / COM21 was flashed with this image and run at D=15, requested IF 100 kHz (PLL step −102; nominal realized IF 99,609 Hz), `k=5`, 80 MHz CPU. Three source-off/active pairs were collected at 1,024 samples and three at 512 samples against Board B / COM24's fixed 2412 MHz toneburst. The cycle-derived output cadence ranged from 13,918 to 14,414 complex records/s; median active/source-off rates were 13,928/14,355 records/s in the 1,024-sample screen and 13,834/14,298 records/s in the 512-sample screen. All 144 IQ frames and 144 stride-4 E4 frames passed framing, CRC and sequence checks, with no reported drops. The conservative minimum active-RMS / maximum source-off-RMS ratio across the two screens was 7.70× (17.73 dB relative); the separate 1,024-sample screen measured 11.22× (21.00 dB).

A separately pinned RX 0.1.17 image changes the board clock to 160 MHz while retaining the same CPU code and capture settings. A matched 1,024-output three-pair screen on Board A / COM21 delivered 25,316.456/s median active cadence (range 25,308.447–25,332.489/s), compared with 13,927.577/s at 80 MHz (1.82×). The corresponding minimum-active/max-baseline I/Q RMS contrasts were 59.366× (35.471 dB) and 11.224× (21.003 dB). These physical screens were sequential; the relative-contrast change cannot be attributed to CPU clock alone. All 384 IQ/E4 wire frames across both clocks passed integrity, with no low-IF frame decoded. The [RX report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) includes each receipt and the limits. Board A was restored to the 80 MHz image after the test.

This is a **PHYSICAL relative-output contrast** for this owned source and configuration. It did not decode a frame, isolate source tone identity independently, or control every ambient/gain influence. Each stop was verified after the source's fixed burst had ended (`previous_active=0`, `previous_gate_active=0`), so these runs do not qualify interruption while the gate is active. ASK/APWR are uncalibrated codes; no RF power, spectrum, bandwidth, sensitivity or compliance measurement was made. The exact receipts and interpretation are in the [RX physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) and [TX physical report](TX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc).

## Prior-art relevance

The broader ESP8266 SDR survey, pinned revisions, license notes, implementation fit and ranked follow-up experiments are in [PRIOR-ART.md](PRIOR-ART.md). SP8ESA IQLIF is the strongest estimator/CIC reconstruction target; ESPBoOm8266 is a distinct raw-I/Q burst alternative (see [its investigation note](ESPBOOM8266-RAWIQ.md)); ESP-AnalogRadio is a useful estimator/framing comparison; WLAN_PHY informs scalar E4 and tone-slot controls. Newer ESP32 SDR results remain analogies only. Our matched local D=15 screen produced 25.3k/s at 160 MHz versus 13.9k/s at 80 MHz, both below the upstream author's reported 36k/s at 160 MHz. The implementation/scaling and timing measurement still differ, so this is not an apples-to-apples upstream performance comparison. Next characterize the direct low-IF response over a predeclared IF/CIC scan, and independently evaluate safe finite raw-I/Q snapshots before another coded reception attempt.
