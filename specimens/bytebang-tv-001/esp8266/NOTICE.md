# Dependency and source notices

`src/main.cpp` is LGPL-2.1-or-later. Its original bounded DMA scheduling and
command controller use the ESP8266 register configuration documented by Espressif
and informed by the Arduino ESP8266 I2S driver at commit
`210897ef83305496947c4e73c937bab52a33cb48`:

- `cores/esp8266/core_esp8266_i2s.cpp`: Copyright (c) 2015 Hristo Gochkov;
  LGPL-2.1-or-later, also derived from an Espressif I2S example.
- SDK and core headers retain their own upstream notices. The pinned
  Arduino framework links SDK libraries with their upstream licence terms.
- The complete corresponding source for this specimen is supplied in this
  repository; the dependency is pinned and the ELF remains in build artifacts.
- `../common/bytebang_core.h` is an original implementation, not a copy of channel3.
- No channel3 waveform tables, rendering functions, or firmware are imported.

The LGPL-2.1 text is supplied in `LICENSE-LGPL-2.1.txt`.
