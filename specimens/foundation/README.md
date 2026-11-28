# Foundation diagnostic specimen

Candidate `sdr8266-foundation` firmware v0.1.3 for the known ESP8266EX / 4 MiB devices.
It provides serial identity and deterministic transport tests plus a bounded
on-target arithmetic benchmark; it contains no RX acquisition or TX implementation.

## Pinned target build

- PlatformIO Espressif 8266 platform: `4.2.1`
- Arduino ESP8266 core package: `3.30102.0` (core 3.1.2)
- Board profile: `esp12e`, 80 MHz CPU, 40 MHz flash clock, DOUT, 4 MiB profile
- Firmware protocol: version 1
- Default UART: 115200 8N1; `SETBAUD` offers bounded tested candidates
- High-rate UART mode uses 8N2 at 921600 baud and above to allow CH340/host
  buffering margin; low rates use 8N1.

Build from this directory with `pio run`. The intended image is
`.pio/build/diag/firmware.bin`; preserve its size and SHA-256 before installation.
Do not use an upload command unless the selected serial port has just been
reidentified as one of the two authorized ESP8266 boards and its private backup
has passed size/hash verification.

## Radio state

The application disables Wi-Fi and requests PHY sleep before reporting `hello`.
There are no receive or transmit calls. This is a software-state statement, not
an RF measurement: SDK startup and calibration behavior has not been measured
with an independent RF instrument.

## Commands

- `INFO` returns firmware, chip/clock/flash configuration, heap and reset reason.
- `PING` returns an MCU microsecond timestamp.
- `SETBAUD <rate>` changes the runtime UART to 115200, 230400, 460800, 921600,
  1500000 or 2000000 baud; reset returns to the build default.
- `BENCH <payload-bytes> [seed]` emits bounded deterministic bytes in `S26B`
  frames, each with sequence, `micros()` timestamp, length and CRC-32. The
  payload is not I/Q and does not involve the radio.
- `DSPBENCH [trials=7]` runs matched 17-tap real FIR kernels over the same
  deterministic 256-sample Q15 input. It reports cycle-count min/median/max for
  scalar float and Q15 implementations, output error in micro-LSB, scratch
  array bytes and free heap before/after. Trials are bounded to 3..15, with
  eight 256-sample blocks per timing observation. The radio stays disabled.
  This measures these two kernels under the pinned 80 MHz build; it is not a
  whole-modem throughput result. Collect a serial receipt with
  `python tools/sdr8266.py compute-bench --board A --port COM21` after the
  board is positively identified as the foundation diagnostic 0.1.3.

The host `sdr8266 bench` command records goodput, frame counts, CRC failures,
sequence gaps and elapsed time. Results must be attributed to a particular
board and cable path; target compilation alone is not a physical result.
