# BANK32-0.1.2 — long-code snapshot receiver candidate

This isolated target is a receive-only 32-row × 64-word RAW32 bank with a
fixed 100,000 µs row period. Row 0 is scheduled at +1,000 µs from the local
`BANKSTART` epoch; row 31 is scheduled at +3,101,000 µs and is reserved as a
post-code guard. The 31-chip source pilot lasts 3,100 ms. This layout is a
candidate for a one-row-per-chip observation, not a claim that samples or row
timestamps are calibrated in RF time.

The target retains the existing finite `BANK PREPARE` / `BANK GO` protocol,
binary CPU-local epoch metadata, prefill and guard checks, 1,000 µs row-start
lateness limit, 1.5 s prepare lease and 8 s receiver lease. It starts
radio-off, contains no TX path, checks all 32 rows, and invokes the full
`radioOff()` path before transferring metadata and payload. Build and map
qualification are not physical cadence qualification.

## Build

From the repository root:

```powershell
.\.venv\Scripts\python.exe tools\build_rawburst_longcode_bank.py
```

The build compiles a same-source bank-disabled baseline and this target,
checks the linked 64-byte guard, saved buffer, 640-byte metadata allocation
and heap placement, validates the ESP8266 image header, and writes the
firmware image plus build/map receipts. Dynamic heap, 100 ms cadence, abort
recovery and radio-off readback still require a fresh source-off physical
smoke before any controlled source run.

## Experiment boundary

The follow-on experiment uses the existing fixed 31-chip source; that pilot
does not carry an on-air CRC. Any source-attribution decision must use a
preregistered fixed-alignment matched-code statistic, apply the same alignment
to source-off and ARM-only controls, and keep acquisition integrity,
source-command lifecycle and interpretation as separate gates. This target
does not authorize or perform source transmission by itself.
