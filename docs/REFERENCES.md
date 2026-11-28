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
