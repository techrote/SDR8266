# UART SYNC diagnostic 0.1.0

This isolated ESP8266 image measures how serial reply length and baud affect a
host/device timestamp exchange. The application source contains no
transmitter implementation and does not include or call Wi-Fi, PHY, RF, or
receiver APIs. The pinned Arduino core v3 boot path sets Wi-Fi mode off and
enters forced sleep before `setup()`; the diagnostic does not read back that
state. Its INFO field `radio=framework-boot-off-no-readback` describes the
framework boot path and is not a hardware-state receipt.

The two compile-time profiles start at 115200 and 460800 baud, 8N1. They use
the same source and expose the same serial-only commands:

| Command | Response and effect |
| --- | --- |
| `INFO?` | ASCII version, current baud and selected reply length |
| `LEN 9`, `LEN 41`, `LEN 73` | Select the exact byte count for later `SYNC` replies |
| `SYNC` | Binary response with the current 9-byte `R + uint32 receive_us + uint32 response_start_us` prefix and deterministic padding to the selected length |

The image does not change baud at runtime. Install the selected static profile
before collecting its three reply-length conditions. Upload speed stays at
115200 independently of the runtime UART profile. This avoids treating a
host/firmware live-switch handshake as part of the timing experiment.

Build with the pinned PlatformIO environment:

```powershell
python -m platformio run -d specimens/uart-sync-diagnostic-0.1.0 -e uart_sync_diag_0_1_0_115200
python -m platformio run -d specimens/uart-sync-diagnostic-0.1.0 -e uart_sync_diag_0_1_0_460800
```

Before flashing, identify the ESP8266 using its saved USB identity and current
firmware status. After any experiment, restore the saved application image and
verify its readback hash and radio-off status using the existing per-board
procedure. The diagnostic image itself cannot enable a transmitter.
