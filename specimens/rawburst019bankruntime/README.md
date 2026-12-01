# RAW32 finite snapshot bank — executable candidate

**Status: TARGET BUILD PASS / FIRST BOARD C RUN FAIL / CORRECTED SOURCE-OFF SMOKE PASS / RESTORATION PASS.**
This is an isolated receive-only successor to the pinned RAWBURST 0.1.9 source.
The original `specimens/rawburst019` source/config and the compile-only
`specimens/rawburst019banklayout` study remain unchanged. The first physical
source-off smoke completed all 32 rows and transferred their metadata/payload,
but the old host parser rejected the `BANKEND` timing-summary equality. The
separate [attempt report](../../research/raw32-bank-smoke-20261201.md) retains
the exact failure and restoration receipts.

The first host failure was caused by requiring equality between firmware's
wait-release lateness and the later metadata-start timestamp. The corrected
host parser preserves both checkpoints, bounds each at 1,000 µs and checks
their expected order. Its distinct successor source-off plan
([`preregistration.json`](../../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`)
ran **PASS** after all 12 hosted jobs passed on `56df5b1`. Board C's exact
0.1.5 app image and final A/B/C radio-off checks passed. The first failed plan
and capture remain unchanged; see the [two-attempt report](../../research/raw32-bank-smoke-20261201.md).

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

The firmware starts radio-off and exposes no transmitter. On the one Board C
source-off execution, `INFO` reported 31,864 bytes free heap before capture;
the capture-time metadata recorded 32 row starts 10–34 µs after their local
CPU schedule, with 2,179–2,207 µs inter-row intervals (median 2,199 µs). These
are one-run `micros()` schedule observations, not RF edges, sample-clock
calibration or a cross-board clock. Full payload and metadata CRCs passed, and
the receiver was off before transfer. The host's later equality check returned
FAIL because firmware wait-release lateness and metadata start lateness are
different checkpoints. The firmware-reported BANKEND number was not saved by
that parser path. Board C was restored to the exact 0.1.5 app image and all
three boards ended verified radio-off. Controlled source association, physical
abort testing and signal/sample interpretation remain **NOT-RUN**.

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
