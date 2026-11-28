# Bounded standard-Wi-Fi source for RX testing

This is an independently buildable, standard 802.11 SoftAP fixture for testing
the receiver with an owned signal. It starts with Wi-Fi disabled and has no
automatic transmission. A single `AP START` command emits only hidden channel
13 AP beacons, without a client password or user data, for at most 10 seconds. The ESP8266 Arduino core is asked to cap
the Wi-Fi output-power setting at 0 dBm before and after AP startup; this is a
configured software limit, not a measured EIRP or spectral result. The AP has
no client slots and does not send user payloads. `AP STOP` shuts down early.

The test source is 2.472 GHz (channel 13), within the 2.4 GHz ISM band. It uses
the stock ESP8266 Wi-Fi stack, not the custom PHY path. It is suitable for a
relative receiver detection/cadence experiment, not for calibrating emission
power, spectral mask, or legal compliance. Keep captures limited to this
owned fixture; do not scan or decode third-party communications.

## Build

Build with pinned PlatformIO/core settings using `pio run` in this directory.
The maximum active time and channel are fixed in source. The fixture can be
started only once per boot, so an accidental restart requires a board reset.

## Operation

Install only on the privately backed-up, identified Board B. First verify the
fixture with `python tools/sdr8266.py ap-fixture --board B --port COM24
--action status`. The most reliable controlled capture is one orchestrated
command:

```powershell
python tools/sdr8266.py rx-fixture-capture --board A --port COM21 `
  --source-board B --source-port COM24 --samples 1024 --k 12
```

The controller holds Board B's serial connection open while it starts the
10-second source and acquires Board A's finite capture. This avoids a USB
serial reconnect resetting the one-shot source. It sends `AP STOP` in a
`finally` path; the firmware timer still forces radio-off at 10 seconds if the
host, receiver or serial path fails. Reidentify both boards after every reset
or port change.
