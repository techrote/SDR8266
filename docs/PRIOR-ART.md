# ESP8266 SDR prior-art survey and relevance

Surveyed 2026-11-29. This is a review of the significant native ESP8266 radio work located for this campaign, not a claim that every historical ESP8266 radio project has been found. All upstream repositories were inspected read-only. Their claims, test results and performance numbers remain external until independently measured here.

## Highest relevance: estimator-based I/Q and low-IF

### SP8ESA / ESP8266_2.4GHz_SSB_TRX

Pinned revision [`a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e`](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e), MIT licensed. Its documented target is a 4 MiB Wemos D1 mini with CH340, Arduino ESP8266 core 3.1.2 and 160 MHz. That is close to this project's pinned core and bridge class; our actual boards are ESP8266EX / 4 MiB / CH340 but their carrier/module identity is not established, and our current firmware runs at 80 MHz.

- `IQSTREAM` reads the PHY calibration estimator's signed I/Q sums over `2^k` ADC conversions, divides by the window, and sends grouped int16 complex estimates with cycle-counter timing. The reported `k=10` cadence is about 35.7 k complex estimates/s over 2 Mbaud. This is an estimator output, not a raw ADC FIFO or 40 MS/s host stream.
- `IQLIF` requests 32-conversion estimator windows, subtracts a DC estimate, mixes with a cycle-counter NCO and applies a second-order CIC. The source uses D=15 by default and reports approximately 500k estimator windows/s and 36k decimated outputs/s at 160 MHz. Its receiver notes report conducted HackRF experiments with 30 dB attenuation, tone SNRs around 56–66 dB, and images around −31 to −33 dBc. These are author-reported measurements on that setup, not results for our boards.
- Its transmitter drives the internal tone slot using polar/Kahn EER: digital attenuation carries envelope and tone offset carries instantaneous frequency. The project reports UART-related spurs and heating during sustained TX. It is a useful architecture specimen, but it is not arbitrary baseband I/Q injection.

**Task fit:** this is the primary reconstruction target for the present receiver gap. An independent host arithmetic specimen now reproduces the 32-conversion estimator-word, DC tracker, cycle-counter NCO, two-stage modulo-u32 CIC and output scaling path; see [`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py), its direct-FIR oracle tests and the [offline qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json). This establishes a synthetic reference for a later separate firmware specimen. It does not reproduce the ESP8266 ROM estimator, UART framing latency, analog RF or the reported cadence. Do not copy upstream rate, image rejection or sensitivity into local qualification.

## Independent ESP8266 receiver implementations

### kaboom748 / ESP-AnalogRadio

The inspected receiver sketches are pinned in project references at [`0cabfa13ae883506af4aad99d9d34442b978aca3`](https://github.com/kaboom748/ESP-AnalogRadio/tree/0cabfa13ae883506af4aad99d9d34442b978aca3); the repository has since moved to [`93da6384ab0985df0d1d482b4c948fc212f1ae7a`](https://github.com/kaboom748/ESP-AnalogRadio/commit/93da6384ab0985df0d1d482b4c948fc212f1ae7a), where the examined AM and SSB receiver files were unchanged. The sketches declare Arduino ESP8266 core 3.1.2, 160 MHz and 1.5 Mbaud 8N2.

- The AM and SSB receivers each request 256-conversion estimator results, declare a nominal 96k estimates/s, remove I/Q DC, translate to a 24 kHz low IF, filter and decimate by two. AM sends mono PCM16 at 48 ksamples/s; SSB sends packed signed 10-bit I/Q at 48 k complex samples/s with indices and CRC16.
- These are materially different framing and host-compute choices from SP8ESA and the current SDR8266 firmware. Their stated cadence and output rates are source claims, not local measurements. Their window, CPU clock, IF, filter, decimation and UART rate differ together, so results do not isolate any one cause.
- The repository root is GPL-3.0 while some ESP8266 sketch headers state MIT and attribute SP8ESA. Treat this as a provenance/license conflict; the source remains read-only and no code is imported. Some older sketches can start CW at boot and remain active after disconnect, so they are unsuitable as blind diagnostic firmware.

**Task fit:** use the sketches to compare estimator-call setup, register arithmetic, framing and CPU-side demodulation after the SP8ESA loop has a reproducible baseline. First characterize the local CH340 payload rate and integrity at the declared high baud rates. Independently resolve the license boundary before any redistribution.

## PHY modulation and scalar reception

### kaboom748 / esp8266_WLAN_PHY

Pinned revision [`33fd145925a4af96e07f564f547e9b05fd23a26f`](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f), MIT licensed. Its examples target a D1 mini at 160 MHz; the ESPHome repository does not pin a release. It is valuable reverse-engineering material for PBUS/tone-slot control and OOK/ASK/FSK experiments.

- Most receive examples read the scalar energy estimator at `0x600005E4`, not a host-visible continuous complex stream. Static energy can distinguish OOK/ASK states; the project's own fast FSK tests report unreliable energy-only discrimination.
- The reports about native Wi-Fi QPSK/QAM rate paths do not demonstrate arbitrary CPU-injected constellation symbols or a general I/Q transmit FIFO. APWR is a raw control, not calibrated dBm. One checked-in test-tone configuration defaults to APWR 255 and has no thermal guard.

**Task fit:** useful for interpreting the existing E4 sidecar and bounding scalar envelope experiments. It does not solve the current CF32 decode gap and its high-power test YAML is not a candidate for our physical firmware.

## Adjacent methods and explicit boundaries

- [ESPARGOS ESP-SDR](https://espargos.net/news/iq-sampling-and-sdr-mode/) and [eSpDR](https://github.com/h0m3us3r/eSpDR) are relevant demonstrations of newer ESP32-family sample-dump paths. Their chips and debug/SRAM mechanisms differ; their multi-megasample results do not transfer to ESP8266. The S3 project is useful only for host DSP, replay and measurement-workbench practices, and its repository is not modified in this campaign.
- [SDR-Lite](https://seit.egr.msu.edu/paper/Mobicom2020-SDRLite.pdf) reconstructs signals through a commodity Wi-Fi PHY path. It is an informative system-level contrast, not evidence that ESP8266 exposes a general-purpose raw-I/Q ADC interface.
- The ESP8266EX datasheet documents the Wi-Fi SoC and integrated RF/baseband, but no generic SDR sample FIFO or calibrated SDR mode. The estimator methods above exploit implementation-specific PHY/ROM behavior.

## Relevance to current SDR8266 evidence

This repository's RX 0.1.15 low-IF candidate uses a 32-conversion estimator, an NCO and second-order CIC, but selected D=256 for its initial ASK experiment and performs bounded integer normalization. It delivered roughly 0.98k complex estimator records/s on these 80 MHz boards. RX 0.1.16 widens the finite direct low-IF setting to D=4..512; at D=15 it delivered 13.8–14.4k cycle-derived records/s across two short physical screens. This remains below SP8ESA's reported 36k/s IQLIF output at 160 MHz. The clock, code, estimator schedule, scaling and host path differ, so this is a discrepancy to investigate rather than a controlled performance comparison.

The 2026-11-29 crossover used the same 31-chip source profile, channel, gain profile, sample count and `k=11` / +8 receiver offset while changing firmware versions one side at a time. RX 0.1.15/TX 0.1.16, RX 0.1.10/TX 0.1.16 and RX 0.1.10/TX 0.1.14 each produced valid transport and completed bounded source shutdown, but none met the predeclared frame-correlation gate. The separate RX 0.1.15 low-IF long-code trial was also INCONCLUSIVE. An earlier positive E4 result therefore remains a historical observation that was not reproduced in this crossover; it does not demonstrate a physical receiver regression or a qualified digital link.

## Next experiments in priority order

1. The independent arithmetic model and RX 0.1.16 finite D=15 specimen are now built and exercised at 80 MHz. Next make an isolated CPU-clock comparison at 80/160 MHz with the same estimator window, D, capture size and output path; report cadence, framing and resource/thermal effects separately.
2. Measure deterministic sequence/CRC serial goodput and drops on both actual CH340 bridges at progressively higher rates. Do not infer a reliable 1.5 or 2 Mbaud stream from the adapter label or upstream claim.
3. Compare one variable at a time: estimator window and cadence first, then CPU clock and low-IF offset, all against matched source-off controls. RX 0.1.16 physically reproduced D=15 output cadence near 14k records/s and relative I/Q RMS contrast of 7.70× or more in two sample-window settings, but no frame decoded.
4. Use a predeclared tone/offset scan to characterize the local low-IF/CIC response before another coded transmission. Include a physical stimulus and offset reference; synthetic envelope controls do not model that analog path. The current D=15 result is not frequency-selectivity or sensitivity evidence.
5. Keep E4 scalar energy, complex-I/Q acquisition, synthetic data links and physical RF transmission as separate evidence classes. Continue TX only with bounded, explicit, low-power 2.4 GHz ISM experiments; output power/spectrum are still unmeasured.
6. Continue offline DSP and Windows replay/workbench development independently of the receiver blocker.

## Source revision and license register

| Project | Revision inspected | License / provenance | Local code imported |
|---|---|---|---|
| SP8ESA ESP8266 2.4 GHz SSB TRX | `a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e` | MIT | No |
| kaboom748 WLAN PHY | `33fd145925a4af96e07f564f547e9b05fd23a26f` | MIT | No |
| kaboom748 ESP-AnalogRadio | `0cabfa13ae883506af4aad99d9d34442b978aca3`; AM/SSB source also checked at `93da6384ab0985df0d1d482b4c948fc212f1ae7a` | Root GPL-3.0, conflicting sketch notices | No |
