# ESP8266 SDR prior-art survey and relevance

Surveyed 2026-11-29. This is a review of the significant native ESP8266 radio work located for this campaign, not a claim that every historical ESP8266 radio project has been found. All upstream repositories were inspected read-only. Their claims, test results and performance numbers remain external until independently measured here.

## Independent reviewer synthesis

Two prior-art reviewers independently compared the surveyed work with the current SDR8266 issues. Their strongest agreement is that **SP8ESA IQLIF is the most helpful next reference for issue #3**: it shares the estimator/NCO/CIC family and has a locally reproducible arithmetic path, while its RF measurements remain external. The useful next action is a controlled offset/CIC response experiment before another coded low-IF reception attempt.

The reviews also distinguish three complementary, lower-confidence contributions. **ESPBoOm8266** is the most helpful alternative to the estimator stream because it yields finite raw snapshots; our independent target now proves the target can return guarded, CRC-valid packed samples, but the all-DC peak does not yet show that those samples track the controlled source. **ESP-AnalogRadio** offers a different 256-conversion estimator and framing design that may help with cadence and host transport, but its declared rates are not local measurements and source provenance/licensing is unresolved. **WLAN PHY / ESPBoOm8266TX** help interpret scalar E4 and fixed TX control behavior, but neither is evidence of a general arbitrary-I/Q transmit interface or calibrated output power.

For issue #7, ESP-AnalogRadio and ESPARGOS are useful only as display/interaction references; the local replay-first Windows workbench should remain tied to our capture formats and measured controls. For issue #8, SDR-Lite and newer ESP32 projects provide architecture context, not ESP8266 rate or RF evidence. This cross-review suggests continuing with the established SP8ESA receive arithmetic and a source-offset raw-burst attribution test, while keeping DSP/replay work independent. Importing upstream firmware or equating any author's published rate with this board would not help the present qualification gates.

## Highest relevance: estimator-based I/Q and low-IF

### SP8ESA / ESP8266_2.4GHz_SSB_TRX

Pinned revision [`a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e`](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e), MIT licensed. Its documented target is a 4 MiB Wemos D1 mini with CH340, Arduino ESP8266 core 3.1.2 and 160 MHz. That is close to this project's pinned core and bridge class; our actual boards are ESP8266EX / 4 MiB / CH340 but their carrier/module identity is not established, and our current firmware runs at 80 MHz.

- `IQSTREAM` reads the PHY calibration estimator's signed I/Q sums over `2^k` ADC conversions, divides by the window, and sends grouped int16 complex estimates with cycle-counter timing. The reported `k=10` cadence is about 35.7 k complex estimates/s over 2 Mbaud. This is an estimator output, not a raw ADC FIFO or 40 MS/s host stream.
- `IQLIF` requests 32-conversion estimator windows, subtracts a DC estimate, mixes with a cycle-counter NCO and applies a second-order CIC. The source uses D=15 by default and reports approximately 500k estimator windows/s and 36k decimated outputs/s at 160 MHz. Its receiver notes report conducted HackRF experiments with 30 dB attenuation, tone SNRs around 56–66 dB, and images around −31 to −33 dBc. These are author-reported measurements on that setup, not results for our boards.
- Its transmitter drives the internal tone slot using polar/Kahn EER: digital attenuation carries envelope and tone offset carries instantaneous frequency. The project reports UART-related spurs and heating during sustained TX. It is a useful architecture specimen, but it is not arbitrary baseband I/Q injection.

**Task fit:** this is the primary reconstruction target for the present receiver gap. An independent host arithmetic specimen now reproduces the 32-conversion estimator-word, DC tracker, cycle-counter NCO, two-stage modulo-u32 CIC and output scaling path; see [`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py), its direct-FIR oracle tests and the [offline qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json). This establishes a synthetic reference for a later separate firmware specimen. It does not reproduce the ESP8266 ROM estimator, UART framing latency, analog RF or the reported cadence. Do not copy upstream rate, image rejection or sensitivity into local qualification.

## Independent ESP8266 receiver implementations

### kaboom748 / ESPBoOm8266 raw-I/Q burst receiver

Pinned revision [`6f50a340946980ca5411afb172490515c110f8dd`](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd), GPL-3.0. The owner describes its raw-I/Q capture mechanism as a port/discovery for ESP8266; its browser interface is credited to ESPARGOS `esp-web-sdr`. The v4 project uses Arduino ESP8266 core 3.1.2, the default `NONOSDK22x_190703` SDK, an 80 MHz NodeMCU/ESP-12E with 4 MiB flash, a reserved low-memory capture buffer, and signed 10-bit I/Q pairs. A full 2,048-sample capture corresponds to 51.2 microseconds at the claimed nominal 40 million complex samples/s. Transfer is a separate, much slower burst over USB serial: the internal rate is not a host-delivered continuous stream.

The project is a distinct receive architecture from estimator-window IQSTREAM/IQLIF: it attempts short raw-I/Q snapshots and browser FFT/waterfall analysis. Its [README](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/README.md) and [validation record](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/VALIDATION.md) distinguish v2 RF observations from v4 build/serial-command checks. The v2 report describes tuning-dependent spectral-feature movement and gain-related clipping, but no strict Wi-Fi frame decode. The v4 checks did not repeat a capture or RF test. Serial truncation/resynchronization and the reserved-memory layout are central qualifications, not incidental UI details.

**Task fit:** this remains the strongest alternative if the estimator/CIC path cannot yield a reproducible low-IF frame. The independent host decoder and dual-encoding synthetic fixture reproduce signed-10-bit `RAW?`/`CAP20` payloads as CF32. A separate 80 MHz ESP8266 specimen passed its linked SRAM placement gate and was executed on Board A for four bounded 2,048-sample captures using Board B's controlled 2412 MHz toneburst. Count, CRC, unwritten-word, overrun, guard and radio-off checks passed. The fourth run delivered 71.09 kbit/s effective CAP20 payload throughput over a 576.21 ms request-to-payload interval; framing, target capture and host scheduling are included, so this is not UART-only goodput. Its CF32 strongest bin is DC, which cannot separate centered-source energy from receiver DC without a safe controlled baseline. Source-specific raw-I/Q detection therefore remains **INCONCLUSIVE**, and continuous acquisition, calibrated sample rate and runtime DMA safety remain unqualified. Do not flash the upstream sketch unchanged: it automatically tunes/captures before ready and assumes a particular memory layout and clock. No upstream source or UI has been imported.

### kaboom748 / ESP-AnalogRadio

The inspected receiver sketches are pinned in project references at [`0cabfa13ae883506af4aad99d9d34442b978aca3`](https://github.com/kaboom748/ESP-AnalogRadio/tree/0cabfa13ae883506af4aad99d9d34442b978aca3); the repository has since moved to [`93da6384ab0985df0d1d482b4c948fc212f1ae7a`](https://github.com/kaboom748/ESP-AnalogRadio/commit/93da6384ab0985df0d1d482b4c948fc212f1ae7a), where the examined AM and SSB receiver files were unchanged. The sketches declare Arduino ESP8266 core 3.1.2, 160 MHz and 1.5 Mbaud 8N2.

- The AM and SSB receivers each request 256-conversion estimator results, declare a nominal 96k estimates/s, remove I/Q DC, translate to a 24 kHz low IF, filter and decimate by two. AM sends mono PCM16 at 48 ksamples/s; SSB sends packed signed 10-bit I/Q at 48 k complex samples/s with indices and CRC16.
- These are materially different framing and host-compute choices from SP8ESA and the current SDR8266 firmware. Their stated cadence and output rates are source claims, not local measurements. Their window, CPU clock, IF, filter, decimation and UART rate differ together, so results do not isolate any one cause.
- The repository root is GPL-3.0 while some ESP8266 sketch headers state MIT and attribute SP8ESA. Treat this as a provenance/license conflict; the source remains read-only and no code is imported. Some older sketches can start CW at boot and remain active after disconnect, so they are unsuitable as blind diagnostic firmware.

The current checked head [`93da6384ab0985df0d1d482b4c948fc212f1ae7a`](https://github.com/kaboom748/ESP-AnalogRadio/tree/93da6384ab0985df0d1d482b4c948fc212f1ae7a) also contains a newer [`SSBReceiverHQ.ino`](https://github.com/kaboom748/ESP-AnalogRadio/blob/93da6384ab0985df0d1d482b4c948fc212f1ae7a/SSB-RX-YEAHHHHHv1/SSBReceiverHQ.ino) and updated [bench notes](https://github.com/kaboom748/ESP-AnalogRadio/blob/93da6384ab0985df0d1d482b4c948fc212f1ae7a/README.md). That source declares 96 k estimator windows/s, 24 kHz low IF and 48 k complex samples/s using indexed, CRC16-protected packed 10-bit records. The README reports HackRF-bench results including a 27.49 dB mono-FM tone SNR and an ESP8266 FM residual measurement; the author notes those results combine transmitter, receiver and bench contributions and do not measure calibrated output power. These are upstream claims and a useful framing/test-method reference, not reproduced capability or absolute RF measurement on the supplied boards. The repository-root GPL-3.0 license and sketch-level MIT/attribution notices remain a source-reuse ambiguity.

**Task fit:** use the sketches to compare estimator-call setup, register arithmetic, framing and CPU-side demodulation after the SP8ESA loop has a reproducible baseline. First characterize the local CH340 payload rate and integrity at the declared high baud rates. Independently resolve the license boundary before any redistribution.

## PHY modulation and scalar reception

### kaboom748 / ESPBoOm8266TX

Pinned revision [`e165a46e6718a07abdcfaf2ca53cdb687dd75e07`](https://github.com/kaboom748/ESPBoOm8266TX/tree/e165a46e6718a07abdcfaf2ca53cdb687dd75e07), GPL-3.0. Its V2 sketch demonstrates a 2.4 GHz carrier with 1 MHz steps, raw ASK/APWR controls and hardware-timed duty gating. The browser drawing DEMO scans a pattern across frequency; it is not a payload modem or arbitrary-I/Q transmitter. Control alternates 2–3 second TX blocks with Wi-Fi feedback and fresh browser confirmation, while the total session can continue indefinitely as long as that page stays open. The project itself warns that ASK/APWR values are not calibrated power readings and that firmware limits do not establish compliance.

**Task fit:** compare its user-visible duty/session behavior with issue #5, while retaining the local serial fail-closed controller and shutdown checks. Its multi-second stop delay, missing thermal shutdown and web/credential design make it a poor physical-flash candidate. It is in the same derivative lineage as ESPBoOm8266 and `esp8266_WLAN_PHY`, not independent evidence for new RF capability. No code has been imported.

### kaboom748 / esp8266_WLAN_PHY

Pinned revision [`33fd145925a4af96e07f564f547e9b05fd23a26f`](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f), MIT licensed. Its examples target a D1 mini at 160 MHz; the ESPHome repository does not pin a release. It is valuable reverse-engineering material for PBUS/tone-slot control and OOK/ASK/FSK experiments.

- Most receive examples read the scalar energy estimator at `0x600005E4`, not a host-visible continuous complex stream. Static energy can distinguish OOK/ASK states; the project's own fast FSK tests report unreliable energy-only discrimination.
- The reports about native Wi-Fi QPSK/QAM rate paths do not demonstrate arbitrary CPU-injected constellation symbols or a general I/Q transmit FIFO. APWR is a raw control, not calibrated dBm. One checked-in test-tone configuration defaults to APWR 255 and has no thermal guard.

**Task fit:** useful for interpreting the existing E4 sidecar and bounding scalar envelope experiments. It does not solve the current CF32 decode gap and its high-power test YAML is not a candidate for our physical firmware.

## Adjacent methods and explicit boundaries

- [ESPARGOS ESP-SDR](https://espargos.net/news/iq-sampling-and-sdr-mode/), [eSpDR](https://github.com/h0m3us3r/eSpDR) and the pinned [WiDAC S3 specimen](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/b1b1337317b077f31752557f1318417774e07873) are relevant demonstrations of newer ESP32-family sample-dump paths. WiDAC exposes finite native I10/−Q10/metadata snapshots with CRC-checked USB Serial/JTAG block export; this is useful for a matched, exact-image receiver comparison, not evidence of continuous streaming. Their chips and debug/SRAM mechanisms differ; their high internal sample-rate settings do not transfer to ESP8266 or establish host-delivered rate. Reference repositories remain read-only in this campaign.
- [SDR-Lite](https://seit.egr.msu.edu/paper/Mobicom2020-SDRLite.pdf) reconstructs signals through a commodity Wi-Fi PHY path. It is an informative system-level contrast, not evidence that ESP8266 exposes a general-purpose raw-I/Q ADC interface.
- The ESP8266EX datasheet documents the Wi-Fi SoC and integrated RF/baseband, but no generic SDR sample FIFO or calibrated SDR mode. The estimator methods above exploit implementation-specific PHY/ROM behavior.

## Relevance to current SDR8266 evidence

This repository's RX 0.1.15 low-IF candidate uses a 32-conversion estimator, an NCO and second-order CIC, but selected D=256 for its initial ASK experiment and performs bounded integer normalization. It delivered roughly 0.98k complex estimator records/s on these 80 MHz boards. RX 0.1.16 widens the finite direct low-IF setting to D=4..512; at D=15 it delivered 13.8–14.4k cycle-derived records/s on the 80 MHz board. A separate RX 0.1.17 build was measured at 25.3k/s on the same board at 160 MHz, a 1.82× cadence increase in matched 1,024-output screens. This remains below SP8ESA's reported 36k/s IQLIF output at 160 MHz. The local 80/160 MHz comparison changes only CPU clock in the pinned local firmware/source arrangement, but the physical runs were sequential and do not exclude all receiver/channel effects.

The 2026-11-29 crossover used the same 31-chip source profile, channel, gain profile, sample count and `k=11` / +8 receiver offset while changing firmware versions one side at a time. RX 0.1.15/TX 0.1.16, RX 0.1.10/TX 0.1.16 and RX 0.1.10/TX 0.1.14 each produced valid transport and completed bounded source shutdown, but none met the predeclared frame-correlation gate. The separate RX 0.1.15 low-IF long-code trial was also INCONCLUSIVE. An earlier positive E4 result therefore remains a historical observation that was not reproduced in this crossover; it does not demonstrate a physical receiver regression or a qualified digital link.

## Next experiments in priority order

1. The RX 0.1.16 80 MHz and RX 0.1.17 160 MHz D=15 comparison is now physically complete: three interleaved pairs per clock, with matched source and capture settings. Continue with a predeclared low-IF offset/CIC response scan; do not infer sensitivity or selectivity from the peer-tone RMS contrast.
2. The isolated ESP8266 finite raw-burst specimen has a static ELF placement PASS, 20 center-RX captures and two preregistered seven-setting RX +12 scans. The center-RX nine-level gate fails (R² 0.8063); the first fixed-RX scan passes on Board A RX / Board B TX (R² 0.95366, minimum coherence 0.99397), while the role-reversed Board B RX / Board A TX replication fails (nonmonotonic medians, R² 0.91944, minimum coherence 0.99765). The first pass is therefore pairing-specific so far. This weakens the simple hypothesis that shifting the finite-record beat away from receiver DC is sufficient; board, source, timing or helper behavior may contribute, and the cause remains unresolved. Inspect source/capture ordering and the RX helper, then independently measure sample/timing behavior before preregistering another physical scan. Do not collect ambient raw data, copy upstream startup behavior or assume its memory map transfers unchanged.
3. Measure deterministic sequence/CRC serial goodput and drops on both actual CH340 bridges at progressively higher rates. Do not infer a reliable 1.5 or 2 Mbaud stream from the adapter label or upstream claim.
4. Compare one variable at a time against matched source-off controls. The D=15 screens show relative complex-I/Q contrast but decode no low-IF frame and do not qualify physical selectivity or sensitivity.
5. Keep E4 scalar energy, complex-I/Q acquisition, synthetic data links and physical RF transmission as separate evidence classes. Continue TX only with bounded, explicit, low-power 2.4 GHz ISM experiments; output power/spectrum are still unmeasured.
6. Continue offline DSP and Windows replay/workbench development independently of the receiver blocker.

## Source revision and license register

| Project | Revision inspected | License / provenance | Local code imported |
|---|---|---|---|
| SP8ESA ESP8266 2.4 GHz SSB TRX | `a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e` | MIT | No |
| kaboom748 WLAN PHY | `33fd145925a4af96e07f564f547e9b05fd23a26f` | MIT | No |
| kaboom748 ESP-AnalogRadio | `0cabfa13ae883506af4aad99d9d34442b978aca3`; AM/SSB source also checked at `93da6384ab0985df0d1d482b4c948fc212f1ae7a` | Root GPL-3.0, conflicting sketch notices | No |
| kaboom748 ESPBoOm8266 | `6f50a340946980ca5411afb172490515c110f8dd` | GPL-3.0; browser interface credited to ESPARGOS | No |
| kaboom748 ESPBoOm8266TX | `e165a46e6718a07abdcfaf2ca53cdb687dd75e07` | GPL-3.0; related to WLAN PHY and ESPBoOm8266 | No |
