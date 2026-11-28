# Reference register

Initial reference snapshots inspected during repository bootstrap on 2026-11-28. Pin and verify before use; upstream claims are EXTERNAL, not newly reproduced measurements.

| Reference | Pinned snapshot | Relevance / boundary |
|---|---|---|
| SP8ESA/ESP8266_2.4GHz_SSB_TRX | [a5bc0f3](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e) | Reports narrowband complex I/Q reception and nonstandard native PHY SSB, AM/FM and CW; D1 mini-style board and Arduino core 3.1.2 cited by upstream. Includes known serial-coupled spurs and thermal limitations. Do not blindly execute TX examples. |
| kaboom748/esp8266_WLAN_PHY | [33fd145](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f) | Experimental PHY reverse engineering; distinguish demonstrated modes from exploratory QAM/QPSK research. Not an official SDK or certification. |
| kaboom748/ESP-AnalogRadio | [0cabfa1](https://github.com/kaboom748/ESP-AnalogRadio/tree/0cabfa13ae883506af4aad99d9d34442b978aca3) | Experimental audio radio and browser interfaces; reported capabilities require independent reproduction. |
| Espressif | [ESP8266EX datasheet](https://documentation.espressif.com/0a-esp8266ex_datasheet_en.html) | Documented hardware/peripherals; no documented generic SDR interface or native USB Audio Class. |
| Ofcom | [Short-range devices and current IR2030](https://www.ofcom.org.uk/spectrum/radio-equipment/short-range-devices?language=en) | Check current applicable conditions before RF tests; modified PHY is not automatically compliant. |
| WiDAC-ESP32S3-SDR | [ca9117a](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/ca9117a2c390cd3c324e123afe58582ee448c2fb) | Related radio and low-latency audio investigations; read only. |
| USBaudio-ESP32S3 | [768c0af](https://github.com/techrote/USBaudio-ESP32S3/tree/768c0af7e81d6bbd490b41e8b4c214626e1087ec) | Accepted RAG convergence, computational models and evidence practices; distinct project. |
| cyd-diviner | [PR #7](https://github.com/techrote/cyd-diviner/pull/7) | Historical empirical captures; pin exact source and artifact hashes if reused. |

## Evidence distinctions
Internal ADC rate, estimator output cadence, host-delivered complex sample rate and usable bandwidth are different. A narrowband I/Q receiver is not evidence of a wideband general-purpose SDR. Serial capture artifacts and finite decodes are not proof of continuous signal fidelity. Independent spectral instrumentation is necessary to establish emissions; one receiving board cannot establish regulatory compliance. Full-duplex, arbitrary constellation support and exact calibrated amplitude remain unverified.

Record upstream license text and path-specific rights before importing; no repository-wide license asserted. Do not redistribute third-party recordings or private data. Refer to original source and use deterministic generated fixtures for this project.

## BYTEBANG-TV-001 reference increment

Inspected on 2026-11-28. These supplement the original register and do not rewrite
its historical snapshots. Newly executed models are identified separately from
upstream physical claims.

| Reference | Pinned source | Actual use / limit |
|---|---|---|
| cnlohr/channel3 | [51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8](https://github.com/cnlohr/channel3/tree/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8) | MIT source audit; no source imported. PAL line-count support retains NTSC chroma tables and coarse pulse constants. See [audit](bytebang/CHANNEL3.md). |
| WiDAC research branch | [03925cb6125583e7a7e0748d489a5e483239e11f](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/03925cb6125583e7a7e0748d489a5e483239e11f) | Finite direct-PHY, clock/payload/acquisition evidence inspected; no historical result claimed as new reproduction. See [comparison](bytebang/WIDAC.md). |
| Diviner Visions | [7b1b37eec6ac126f334a0b008d91135071ea60fa](https://github.com/techrote/cyd-diviner/tree/7b1b37eec6ac126f334a0b008d91135071ea60fa) | MIT reviewed; broad scene concepts independently reimplemented, no code/fonts/assets copied. PR #7 remains historical evidence. |
| CYD SYNTH VIBEWARE | [bf08fb5a38a7fa692026af3bfb08943fb72506ef](https://github.com/techrote/cyd-SYNTH-VIBEWARE/tree/bf08fb5a38a7fa692026af3bfb08943fb72506ef) | No asserted repository-wide reuse licence; PHOSPHOR/PHASESPACE directions independently implemented. |
| ITU-R BT.470-6 | [1998 edition](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.470-6-199811-S!!PDF-E.pdf) | Published timing/chroma constants as mathematical references; no broadcast or electrical compliance claim. |
| ESP-IDF 5.4.0 | [67c1de1eebe095d554d281952fde63c16ee2dca0](https://github.com/espressif/esp-idf/tree/67c1de1eebe095d554d281952fde63c16ee2dca0) | S3 I2S/SPI/native USB driver contracts; pins and peripheral settings documented per specimen. |
| PlatformIO espressif32 6.10.0 | [4d72e44ebe60c2fde58496f9a72a0e0dd4861cf7](https://github.com/platformio/platform-espressif32/tree/4d72e44ebe60c2fde58496f9a72a0e0dd4861cf7) | Independently compiled environment with resolved dependency receipt; helper package host availability checked. |

The owner's SDR dongle is not identified. Its tuning range, effective bandwidth
and capture modes cannot be inferred from the word SDR. Those facts must be
verified from its actual model/revision before any physical measurement plan.
