# ESP32-S3 BYTEBANG-TV-001 specimens

Build separate `i2s`, `spi` and `radio_disabled` environments with the pinned
`platformio.ini`. Read [the complete S3 backend and physical-boundary notes](../../../docs/bytebang/ESP32S3.md)
before any board operation. These Linux/WSL commands compile only (the pinned Ninja package is Linux x86-64):

```sh
pio run -d specimens/bytebang-tv-001/esp32s3 -e i2s
pio run -d specimens/bytebang-tv-001/esp32s3 -e spi
pio run -d specimens/bytebang-tv-001/esp32s3 -e radio_disabled
```

Outputs are under `.pio/build/<environment>/`. All images boot stopped, use
native USB Serial/JTAG, reserve GPIO19/20, omit radio initialization, and have
no RF command path. `radio_disabled` rejects ARM and START. SPI transactions
have gaps; I2S continuity and all physical waveform claims require observation.
No firmware is flashed or executed by these build commands.
