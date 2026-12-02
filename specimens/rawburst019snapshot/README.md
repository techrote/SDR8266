# RAWBURST 0.1.9 snapshot-window diagnostic prototype

This isolated software prototype copies the pinned RAWBURST 0.1.9 PREPARE-GO
receiver and adds bounded streaming checks around `radioOff()`:

- Compare each captured source word against the existing saved copy before
  shutdown.
- Record a CRC of the saved words immediately before shutdown and recompute it
  after verified shutdown.
- After verified shutdown, compare the source prefix to the saved copy, check
  the unused source tail against the prefill marker, and check the 16-word guard.
- Report these measurements as descriptive integrity fields. A source mismatch
  does not change the capture error or suppress the saved payload. The original
  radio-off failure behavior remains in force.

The scans use scalar counters and CRC state; they allocate no second
sample-sized buffer. A passing linked map proves only that the source window,
guard, and saved copy are laid out in non-overlapping ranges. The checks do not
define RAWBURST word semantics or exclude transient changes that later revert.
The pre-off and post-off scans add work after capture; their target latency and
any interaction with a late producer have not been measured.

The one-shot physical smoke is a separate, controlled-source run: Board B
supplies one explicitly authorized, fixed 30 ms channel-1 RAWBURST_WINDOW
event. Board A takes one 1,024-word capture, verifies source-off and restores
its exact prior image. The runner checks source gate readback before its single
GO, verifies TX shutdown before reading the binary payload, and retains the
payload as opaque bytes. It does not decode or analyze communications. No
source-off raw capture is scheduled, because that could retain uncontrolled
ambient traffic. Source telemetry does not prove exact RF/sample overlap.

The smoke runner also requires a command-line opt-in, checks the current Board
A application image against the exact restore artifact before writing, records
the restore requirement before any flash write, and supports restore-only
recovery. It closes with A/B/C radio-off checks. A physical result is valid
only for the exact committed source/artifacts after exact-head hosted checks
and a fresh identity/profile/off preflight.

The original receiver source was copied from
`specimens/rawburst019/src/main.cpp` at SHA-256
`21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D`.

## Local build and map qualification

Run from the repository root:

```powershell
.\.venv\Scripts\pio.exe run -d specimens\rawburst019snapshot -t clean
.\.venv\Scripts\pio.exe run -d specimens\rawburst019snapshot
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst019snapshot\.pio\build\rawburst019snapshot080raw32\firmware.elf `
  --output specimens\rawburst019snapshot\qualification-map.json
.\.venv\Scripts\python.exe -m unittest tests.test_rawburst019snapshot
```

The build uses the same pinned ESP8266 platform/core, 80 MHz CPU, 115200-baud
RAW32, and PREPARE-GO settings as 0.1.9. This specimen is a software/build
candidate under a controlled, bounded experimental procedure. Build and map
qualification are not target execution; see the build receipt and the physical
smoke evidence when available.
