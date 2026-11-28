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

## Reconstruction notes

- `SP8ESA/ESP8266_2.4GHz_SSB_TRX` is MIT-licensed at the inspected repository revision. Its receive path invokes the ROM `rom_iq_est_enable` / `rom_iq_est_disable` functions, reads the I/Q sum registers at `0x600005DC` and `0x600005E0`, then divides by the selected estimator window. This is a repeated windowed complex estimate, not a raw ADC FIFO. The upstream reports a 40 MS/s internal ADC and approximately 35.7 k complex estimates/s at `k=10`; those are EXTERNAL findings, not measurements on the supplied boards. The host stream rate is further constrained by serial framing.
- The upstream data path groups 16 I/Q values per sample frame and includes cycle-counter timing. The local candidate retains the underlying signed estimator codes, uses a bounded 64-record serial frame, and derives cadence from target cycle-counter deltas. It expresses normalized `i16 / 32768` values only as dimensionless relative complex samples, not calibrated RF amplitude.
- `kaboom748/esp8266_WLAN_PHY` is MIT-licensed at the inspected top-level revision. Its IQ_EST examples similarly expose window statistics. Other RF test modes include transmit-capable behavior and are not used by this implementation.
- `kaboom748/ESP-AnalogRadio` is GPL-3.0 at the inspected repository top level; some individual receiver sketches carry different notices. No code was imported because that path-specific licensing and dependency boundary was not resolved for redistribution.
- Upstream sketches make different board, PHY and SDK assumptions. The local build uses Arduino ESP8266 core 3.1.2 and an ESP-12E-compatible PlatformIO profile, but the supplied carrier/module identity remains unknown. No upstream code or binary is copied into the specimen.

The reported 35.7 kS/s estimator cadence is an estimate derived from upstream documentation and the estimator window, not a promised value for this firmware or hardware. Board A has now produced a local 9.440 kS/s median cadence at k=12 during a bounded owned-source capture. See its [physical receipt](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T055711Z.capture.json) and [analysis](../evidence/physical/rx/board-a-owned-ap-ch13-k12-20261128T055711Z.analysis.json); these do not establish calibrated bandwidth, sensitivity or source-isolated detection.

## Evidence distinctions
Internal ADC rate, estimator output cadence, host-delivered complex sample rate and usable bandwidth are different. A narrowband I/Q receiver is not evidence of a wideband general-purpose SDR. Serial capture artifacts and finite decodes are not proof of continuous signal fidelity. A peer receiver can show functional detection and relative changes; it cannot establish calibrated EIRP or regulatory compliance. Full-duplex, arbitrary constellation support and exact calibrated amplitude remain unverified.

Record upstream license text and path-specific rights before importing; no repository-wide license asserted. Do not redistribute third-party recordings or private data. Refer to original source and use deterministic generated fixtures for this project.
