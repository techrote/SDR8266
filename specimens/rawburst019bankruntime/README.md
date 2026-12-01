# RAW32 finite snapshot bank — executable candidate

**Status: TARGET BUILD PASS / TARGET NOT RUN / PHYSICAL NOT RUN.** This is an
isolated receive-only successor to the pinned RAWBURST 0.1.9 source. The
original `specimens/rawburst019` source/config and the compile-only
`specimens/rawburst019banklayout` study remain unchanged.

## Bounded runtime

The candidate stores 32 direct-to-destination rows of 64 RAW32 words in the
existing 2,048-word host buffer. Each row uses a fixed 2.2 ms schedule, starting
at +1.0 ms after the flushed `BANKSTART` marker. Firmware permits at most
1.0 ms start lateness; it aborts on the first missed bound, row-integrity
failure, lease expiry, unexpected input or explicit `BANK ABORT`.

The receiver stays initialized only for the finite bank. `BANK PREPARE` fills
and reads back all 2,048 hardware words and starts a 1.5 s readiness lease.
`BANK GO` consumes the nonce once, captures the fixed 32 rows directly into
their final saved-buffer slots, checks each row's status/count/changed words
and the guard, then checks the 1,984 words outside the 64-word hardware window.
All error, cancel and normal paths use the full `radioOff()` routine. Firmware
turns the receiver off before transferring metadata and payload.

Wire order is `BANKDATA` text, 32 little-endian 16-byte metadata records, the
8,192-byte little-endian RAW32 payload, then `BANKEND` text. Metadata fields
are `start_us`, `elapsed_cycles`, `status_word`, and `changed`. `start_us` is a
firmware `micros()` offset from the local bank epoch. It describes CPU-side
schedule only; it is not an RF edge or calibrated sample clock. CRCs protect
metadata and payload transport. Host checks and the exact schema are in
`python/sdr8266/rawburst_bank.py` and `tools/capture_raw32_bank.py`.

The firmware starts radio-off and exposes no transmitter. Physical flashing,
source association, runtime heap, target cadence, abort recovery and physical
capture remain **NOT-RUN** until a fresh fingerprint-bound receiver preflight
and source-off smoke pass.

## Build and static map

From the repository root:

```powershell
.venv\Scripts\python.exe tools\build_rawburst_bank_runtime.py
```

The build recompiles the same-source bank-disabled baseline and the runtime
target, checks the linked capture base, 64-byte guard, 8 KiB saved buffer,
512-byte metadata allocation and BSS growth, verifies the ESP8266 image header,
and writes a durable `.bin` plus machine receipts. The runtime adds 1,260 bytes
of `.rodata` protocol text compared with the same-source baseline; this is
reported separately from the 512-byte metadata BSS increase. A static map does
not measure free heap.
