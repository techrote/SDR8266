# Bounded standard-Wi-Fi source for RX testing

This is an independently buildable, standard 802.11 SoftAP fixture for testing
the receiver with an owned signal. It starts with Wi-Fi disabled and has no
automatic transmission. Each explicit `AP START` command emits only hidden
channel 13 AP beacons, without a client password or user data, for at most 30
seconds. The ESP8266 Arduino core is asked to cap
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
The tested 0.1.4 image identity is recorded in
[`evidence/build/ap-fixture-0.1.4.json`](../../evidence/build/ap-fixture-0.1.4.json).
The maximum active time and channel are fixed in source. Version 0.1.3 allows a
new bounded session after the previous one has been stopped or timed out; it
rejects a start while already active. Version 0.1.4 uses the SDK opmode
readback as the decisive off-state check and reports AP-disable, Wi-Fi-mode,
and force-sleep helper results separately. Startup remains radio-off, and
every session still requires an explicit `AP START`. It permits at most 16
sessions and 60 seconds aggregate active time per boot, with the existing
30-second per-session timeout.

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
30-second source and acquires Board A's finite capture. It sends `AP STOP` in a
`finally` path; the firmware timer still forces radio-off at 30 seconds if the
host, receiver or serial path fails. Reidentify both boards after every reset
or port change.

For the interleaved tuned-channel response screen, install fixture 0.1.4 and
run:

```powershell
python tools/sdr8266.py rx-channel-response --board A --port COM21 `
  --source-board B --source-port COM24 --channels 13,12,8,1 `
  --repeats 2 --samples 4096 --k 12
```

The receiver is prepared on each channel, then the source is started just
before one finite capture. A source-off baseline immediately precedes each
source-on capture. The controller requires an explicit stop and a radio-off
INFO readback before continuing. This is a sparse relative selectivity screen:
it is not a calibrated receiver bandwidth/sensitivity measurement, and channel
13 channel energy or estimator magnitude cannot establish absolute RF level.

For the workbench capture dialog, start an external session in a separate
terminal:

```powershell
python tools/sdr8266.py ap-fixture --board B --port COM24 `
  --action session --session-ms 24000
```

The command prints its verified `AP_STARTED` line and keeps the source UART
open while the workbench opens only the receiver port. It sends `AP STOP`
after 24 seconds; if the host exits or loses serial, firmware shuts the radio
off within the 30-second hard bound. The GUI checkbox records the operator's
observation and does not query or control the source.

The firmware's automatic shutdown can be measured independently with
`python tools/sdr8266.py ap-fixture --board B --port COM24 --action timeout`.
That operation holds the source UART open, waits for `AP_STOPPED reason=timeout`,
then requests INFO and requires a radio-off readback. If the firmware misses
its deadline, the host sends an emergency `AP STOP` after a 2-second grace
period and records the timeout gate as FAIL.
