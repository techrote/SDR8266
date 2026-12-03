# ESP32-S3 SDR prior art and experiment shortlist — 2026-11-30

## Scope and specimen state

Source-only review for the USB-only ESP32-S3 pair COM16/COM27. No board was accessed, flashed, or used for RF during this investigation. The local specimen record says both are ESP32-S3 revision 0.2 with 4 MiB flash, currently on WiDAC commit [`b1b1337317b077f31752557f1318417774e07873`](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/b1b1337317b077f31752557f1318417774e07873), ESP-IDF 5.5.5, and safe idle startup with the PHY uninitialized. See [the COM16/COM27 record](additional-specimens-20261129.md#com16--reported-esp32-s3-candidate).

External repository heads were checked read-only with `git ls-remote` on 2026-11-30. The SHA links below identify the exact snapshot reviewed. Performance numbers from external projects remain their authors’ reports, not measurements on these specimens.

## The paths are different

| Path | What reaches the host | Practical meaning |
|---|---|---|
| Finite raw-I/Q capture | ESP-SDR reports signed 8-bit or packed 10-bit I/Q bursts up to 16,380 complex samples, at nominal 16/40/80 MS/s modes. | A bounded time window: at 16 MS/s, 16,380 pairs represent about 1.024 ms. Nominal internal capture cadence is not host-delivered throughput. |
| Continuous capture with sparse spectra | On S3, the receiver keeps capturing while the firmware selects windows for 256–2048-bin FFTs. | Capture may have no gaps while only a small share of samples is analyzed. Output is spectra, not IQ. The “continuous” label does not mean every sample is available to a host. |
| Decimated USB IQ | S3 firmware filters a 16 MS/s ring on core 1 and streams framed IQ over native USB at 250 down to 15.625 kS/s. | This is the directly useful continuous receiver path. IQS frames include sequence, sample index, drop/gap flags, and CRC32. ESP-SDR reports gap-free 250 kS/s at 4/8-bit components and 125 kS/s at 16-bit; 16-bit at 250 kS/s exceeds the USB Serial/JTAG payload capacity. |
| Wi-Fi CSI | A `wifi_csi_info_t` estimate and packet metadata arrive in a callback for each received CSI-bearing Wi-Fi packet. | Packet/subcarrier channel information for sensing and channel studies, not a free-running ADC stream or arbitrary FM/AM/SSB baseband. Callback memory expires on return; copy to a queue before processing. |
| External FPGA export | eSpDR sends 80 million I/Q pairs/s from S3 across 16 GPIO data lines to an Alchitry FPGA, then buffers/compresses and transfers via FT600 USB 3. | A high-rate proof using substantial extra hardware and wiring. It is not a path for the present USB-only boards. |

The ESP-SDR capture path is an undocumented radio/PHY receive-sample path, not the ordinary ESP-IDF ADC peripheral. CSI is a different, decoded PHY estimate. Do not compare CSI arrays, finite raw-IQ words, spectrum bins, and host IQ rates as the same sample product.

## Useful implementations and provenance

### ESP-SDR: primary S3 receiver reference

[ESPARGOS/esp-sdr at `3ab3b65bb62f2d9427ee33c2c3b627427e729294`](https://github.com/ESPARGOS/esp-sdr/tree/3ab3b65bb62f2d9427ee33c2c3b627427e729294) is licensed GPL-3.0-or-later. Its [S3 build profile](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/firmware-targets.json) pins ESP-IDF commit `25fe69f946311abdaf9ad56591f25fedbc20ac98` and requires at least 2 MiB flash. The [README](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/README.md), [spectrum description](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/spectrum.md), and [IQ stream protocol/results](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/iq-stream.md) make the above distinctions explicit. Code reuse must preserve the project’s license and notices; its documented third-party DSP/FFT components retain their own licenses.

This target matrix covers ESP32-family parts including S3 and C3, but not ESP8266/ESP8285. The method is a strong S3 reconstruction candidate, not evidence that the ESP8266 or ESP8285 shares the same implementation.

### Host integration and physical receiver measurements

[Z2Labs’ SDR++ source at `788f463fe71ac3321ac42513d586af2f709f587d`](https://github.com/z2labs/sdrpp-esp-sdr-source/tree/788f463fe71ac3321ac42513d586af2f709f587d) is GPL-3.0. It speaks the ESP-SDR IQS protocol over native USB, checks CRC and sample-index continuity, and exposes a Windows SDR++ module; its build is against the matching SDR++ C++ API. The companion [SpyServer/RTL-TCP bridge at `7da8aea5b667513dec8abd52675923cce1aefae3`](https://github.com/z2labs/esp-sdr-bridge/tree/7da8aea5b667513dec8abd52675923cce1aefae3) is also GPL-3.0 and supports SDR++, SDR#, GNU Radio, and gqrx.

The [measurement report](https://github.com/z2labs/sdrpp-esp-sdr-source/blob/788f463fe71ac3321ac42513d586af2f709f587d/docs/MEASUREMENTS.md) describes a 2026-10-03 VSG60 study: 5.6-hour soak with no CRC errors/gaps/lost samples; IQ passband, image, frequency stability, and blocking results; and conducted follow-up measurements. The soak used near-field radiated coupling, so its dBm labels are VSG output levels rather than calibrated receiver-input levels. This is unusually helpful methodology and host tooling, not a guarantee of COM16/COM27 performance.

### CSI: a separate sensing experiment

[Espressif ESP-CSI at `8633d67152db2808f141cc1595970aa9cf406045`](https://github.com/espressif/esp-csi/tree/8633d67152db2808f141cc1595970aa9cf406045) is Apache-2.0. Its examples include CSI receive, send, and router-ping capture; its README lists ESP32-S3 support but not ESP8266. The [ESP-IDF v5.0 S3 Wi-Fi API](https://docs.espressif.com/projects/esp-idf/en/v5.0/esp32s3/api-reference/network/esp_wifi.html) documents the per-result callback and transient CSI buffer. This is useful for packet-linked channel sensing and timing statistics, not for replacing the IQ path.

### USB audio and S3 data-movement peripherals

Espressif’s [`usb_device_uac` v1.3.2](https://components.espressif.com/components/espressif/usb_device_uac/versions/1.3.2) is Apache-2.0, targets S3, requires ESP-IDF >=5.0, and depends on TinyUSB `^0.19.0~3`. It supports microphone/speaker channels and configurable rates, but its registry notes that mic/speaker rates cannot be changed dynamically. It is a plausible standard USB audio endpoint for demodulated audio; it does not expand IQ bandwidth. The official [I2S USB example](https://github.com/espressif/esp-idf/blob/63cfb033de58a1436ca6311704ac0d6b4269fe99/examples/peripherals/i2s/i2s_advance/i2s_usb/README.md) supports S3 but demonstrates an external ES8311 codec/speaker setup. Check the actual board connector, USB controller, and coexistence with the current USB Serial/JTAG link before attempting UAC.

The [S3 TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf) documents shared GDMA channels for peripherals including I2S, ADC, RMT, SPI, and LCD/CAM. ESP32-S3 has no RP2040-style PIO; use its I2S/GDMA/RMT facilities for ordinary peripheral streaming where applicable. Nothing in that documentation establishes a generic GDMA connection to the undocumented Wi-Fi capture engine.

### Other architectures and TX findings

- [eSpDR at `f279bf823eee41796dfd1ac21f13e1ed9b418c82`](https://github.com/h0m3us3r/eSpDR/tree/f279bf823eee41796dfd1ac21f13e1ed9b418c82) is 0BSD for original code, with third-party license obligations retained. Its [README](https://github.com/h0m3us3r/eSpDR/blob/f279bf823eee41796dfd1ac21f13e1ed9b418c82/README.md) describes 10-bit I/Q, dual-core GPIO export, an external FPGA/DDR3/FT600 chain, and end-to-end CRC/gap accounting. It is valuable as a data-path limit study, but incompatible with the current no-extra-wiring scope.
- [lozaning/ESP32SDR at `dbff7bb8ca8470e92e18de9cfd3f81aabe55f6f1`](https://github.com/lozaning/ESP32SDR/tree/dbff7bb8ca8470e92e18de9cfd3f81aabe55f6f1) uses two LILYGO T-Dongle-S3 boards and a build script pinned to ESP-IDF commit `25fe69f946311abdaf9ad56591f25fedbc20ac98`. The README reports RX raw-IQ plus host-orchestrated OOK/ASK/2-FSK/GFSK messaging, while arbitrary DAC replay does not radiate. Its 0%-BER claim is for the synchronized host-controlled bit experiment. No repository license file was present in the reviewed root listing; do not copy code pending license clarification. The README calls for shielding or appropriate licensing for real TX.
- [ESP32S3_SDR_Guition at `90586a62fa0cff64dd4ab5905739aca3885316ba`](https://github.com/stojanmar/ESP32S3_SDR_Guition/tree/90586a62fa0cff64dd4ab5905739aca3885316ba) demonstrates a conventional external-front-end approach: Tayloe mixer, Si5351, PCM1808 I2S ADC, S3 demod/UI, 48 kHz audio and AM/SSB/NFM. It lists Arduino IDE 2.3.5 and ESP32 Arduino core 2.0.5. No license file was evident; it requires hardware outside this USB-only campaign. It is a DSP/UI example, not evidence about the onboard Wi-Fi receiver.

## Ranked experiments for COM16/COM27

These are candidate work items after coordination with the current owner of the two boards. This note performed none of them.

1. **Reproduce finite ESP-SDR captures on one board.** Record exact firmware/IDF/settings, compare decoded word format, sample count, capture horizon, CRC, and host transfer against the local WiDAC finite capture. Keep the second matched board on its current WiDAC image as a control until the first result is reviewed.
2. **Compare sparse-spectrum and finite-capture modes.** On identical tuning and stimulus, report spectrum span/bin settings, observed update rate, capture gaps, and—where exposed—fraction of samples actually analyzed. Do not label spectrum output as continuous IQ.
3. **Characterize decimated IQ streaming.** Start with ESP-SDR’s documented 8-bit/250 kS/s and 16-bit/125 kS/s modes. Log bytes/s, frame CRCs, sequence gaps, sample-index continuity, host read stalls, and finite replay files. Feed the same recorded samples into the existing host DSP/workbench.
4. **Evaluate UAC for post-demodulated audio.** First confirm the board USB path and supported TinyUSB/USB-OTG configuration. Only then test a fixed-rate, conservative-level audio stream; keep IQ on the separately qualified receive protocol.
5. **Optional CSI sensing experiment.** Treat it as a separate packet-linked dataset with received-packet count and callback/drop statistics. Use it only if channel or motion sensing is useful to the campaign.
6. **Keep external FPGA and alternative analog-front-end architectures as comparison material.** They require hardware not present in this campaign. Treat S3 TX findings as prior-art review only until a separately bounded experiment is chosen.

## Uncertainties and limits

The capture, throughput, and RF characterization figures above are upstream project reports, not independent measurements on COM16/COM27. Their gain and absolute RF levels cannot be transferred to these boards. The S3’s undocumented capture path remains revision/SDK dependent. The WiDAC finite image and ESP-SDR’s streaming firmware are different implementations and have not been compared on matched captures here. UAC connector/controller coexistence is unverified for these specimens. ESP-SDR and ESP-CSI are ESP32-family software, not ESP8266 ports.
