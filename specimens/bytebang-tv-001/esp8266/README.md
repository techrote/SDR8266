# BYTEBANG ESP8266: internal I2S/SLC DMA

Build with `pio run` using the pinned environment in `platformio.ini`. The target
is ESP-12E, Arduino core 3.1.2, CPU 160 MHz, flash 40 MHz/DOUT. Firmware boots stopped
with Wi-Fi off. **All I2S GPIO routes stay disabled**, preserving USB-UART RX on
GPIO3 and avoiding bridge/output contention. There is no native-radio TX code.

See [ESP8266 implementation and physical procedure](../../../docs/bytebang/ESP8266.md),
[shared core](../common/bytebang_core.h), and [licence notice](NOTICE.md).

Commands: `INFO`, `STATUS`,
`CONFIG <PAL625|PAL312|TAL> <PLASMA|GATE|KALEIDO|TESTCARD> <PWM|PDM|SIGMA_DELTA> <width> <height> <bitrate>`,
`BENCH <1..625>`, `ARM <100..5000 milliseconds>`, `START`, `STOP`.
Each command ends with newline. Responses are JSON with `protocol: BYTEBANG/1`,
`ok`, and `command`; unsolicited boot/timeout/fault messages use command `EVENT`.
Rates admitted by the backend are 4, 8, 10, 16, 20, 40 and 80 million nominal
bits/s. The default is 4 Mbit/s PAL625 at 160 × 120.

Build and internal DMA evidence do not establish an observed electrical waveform,
analogue video, RF modulation, or reception. The exact compilation and native
qualification outcomes are recorded in the integrated mission evidence and CI.
No physical execution occurred in this software implementation session.
