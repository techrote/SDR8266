# ESP32-S3 radio-disabled DSP benchmark

This standalone ESP-IDF image replays the exact scalar 17-tap FIR fixture used
by SDR8266 Foundation 0.1.3. It accepts only `S3DSP INFO` and
`S3DSP DSPBENCH` over native USB Serial/JTAG. The specimen makes no Wi-Fi,
PHY-initialization, ADC, receiver or transmitter calls. The linked image has no
Wi-Fi objects; ESP-IDF pulls in one generic `phy_override.c` object for efuse
and temperature-sensor symbols, but no PHY initialization routine is linked or
called. The benchmark performs seven
alternating float/Q15 trials, with eight 256-output passes per measurement.

The target reports each CCOUNT interval, output CRCs, Q15 error and internal
heap/scratch accounting. The host runner independently regenerates the exact
Q15 input, computes both reference output arrays with binary32 rounding, and
checks their CRCs and numerical error. The serial response timing is recorded
separately from CCOUNT and is not DSP execution time or streaming throughput.

## Build

Use the pinned ESP-IDF 5.5.5 checkout and matching tools:

```powershell
.
specimens\s3-dspbench\build.ps1 `
  -IdfRoot C:\Users\_\.codex\esp-idf-v5.5.5 `
  -IdfToolsRoot C:\Users\_\.codex\idf-tools-v5.5.5 `
  -BuildDirectory C:\cyd-diviner\SDR8266\.pio\s3-dspbench
```

The script builds only. The `factory` partition remains at `0x10000`, matching
the existing S3 image layout. Physical flashing must write only this app region
and must restore the original WiDAC app afterward.

## Run

With the radio-disabled image running on the two identified S3s:

```powershell
python tools\run_s3_dspbench.py `
  --com16 COM16 --com27 COM27 `
  --output evidence\physical\auxiliary\s3-dspbench-pair-20261130\results.json
```

The runner opens the ports with DTR/RTS low, performs read-only `INFO` checks,
runs the deterministic benchmark sequentially, verifies the host oracle and
records a sanitized receipt without MAC addresses. It does not reset, flash,
initialize RF or transmit.

This is one scalar FIR workload at one S3 clock/toolchain configuration. It is
not a full DSP, receiver, continuous I/Q, audio or RF qualification. Architecture
and compiler differences remain part of the comparison.
