# S3 USB Serial/JTAG driver TX benchmark

This is a small isolated ESP-IDF specimen for measuring the driver-backed
`usb_serial_jtag_write_bytes()` path on an ESP32-S3. It does not modify or depend
on the active S3 spool firmware. A radio-off, app-only physical run has passed
on both enrolled S3 boards; paired results and exact receipts are recorded at
the end of this file.

## Why a separate benchmark is useful

The source-off 250k/2s PSRAM spool receipts measured deferred end-to-end export,
not the driver ring. The paired results were:

| Board | IQS bytes | SPH1 body bytes | Host export interval | IQS bytes / interval | SPH1 body bytes / interval |
|---|---:|---:|---:|---:|---:|
| S3-A | 1,027,926 | 1,028,066 | 4.094 s | 251,081 B/s | 251,115 B/s |
| S3-B | 1,027,930 | 1,028,070 | 4.094 s | 251,082 B/s | 251,116 B/s |

The body count includes the 88-byte SPH1 header and 40-byte footer; the ASCII
`SPOOL_EXPORT_BEGIN` line is additional wire data. The host timer begins before
it sends `SPOOL EXPORT` and reads that line plus the body, so the quoted rates
are apparent end-to-end rates (and slightly undercount total wire bytes). The
same profile requires about 500 kB/s of signed 8-bit I/Q payload for 250,000
complex pairs/s.

That result is an end-to-end apparent goodput observation for the spool's
low-level USB Serial/JTAG FIFO pump. `spool_send_bounded()` calls
`burst_serial_try_send()` with up to 4096-byte requests; the ESP32-S3 branch
polls `usb_serial_jtag_ll_txfifo_writable()`, moves at most 64 bytes to the
hardware FIFO and flushes it. It does not use the ESP-IDF USB Serial/JTAG TX
ring API and does not call `usb_serial_jtag_wait_tx_done()` after export.

The pinned ESP-IDF 5.5.5 driver implementation accepts bytes into a FreeRTOS TX
ring via `usb_serial_jtag_write_bytes()`. That function can block when the ring
is full while its ISR drains to the 64-byte USB FIFO. The benchmark times the
producer/admission phase and its write calls, then makes exactly one bounded
`usb_serial_jtag_wait_tx_done()` call and reports that residual drain time.
Producer time therefore includes backpressure and concurrent host draining
after the ring fills; it is not a pure in-memory ring-copy timing. Host elapsed
time covers the complete framed bulk block and provides an independent
end-to-end measure.

## Firmware behavior and bounds

- USB Serial/JTAG only. The app does not initialize Wi-Fi, PHY, RF receive, or
  RF transmit. It reads only a bounded one-shot USB control command before the
  measured stream.
- Port enumeration and opening do not start the stream. After a 500 ms
  connection settle period, the firmware repeats an exact `READY` line while
  waiting up to 15 s for the exact `START\n` command. Once accepted, it drains
  queued control lines, emits a `BEGIN` acknowledgment, and only then emits one
  deterministic run and performs one
  bounded 12 s `wait_tx_done()`,
  sends a small control receipt outside the bulk timing, and remains idle. The
  single `wait_tx_done()` is after all bulk header/frame writes and before this
  control receipt; the receipt itself is CRC-checked by the host but excluded
  from bulk rate calculations.
- One boot permits one run. Disconnect, driver write timeout, or final drain
  timeout never resumes or restarts the stream. An operator reset and new host
  session are required for a fresh run.
- The host runner opens the selected port with DTR/RTS disabled, waits for the
  exact `READY` line, sends exactly one `START\n`, and drains repeated `READY`
  lines through the exact `BEGIN` acknowledgment. It tolerates a bounded partial
  control line if Windows opens the port mid-record, but sends nothing until a
  complete exact `READY` arrives. It sends no bulk payload to the device. The
  handshake prevents a status probe or USB enumeration from consuming the run
  and is outside the bulk timing.
- The bulk stream is exactly 250 frames x 4096 payload bytes with 16-byte
  sequence/length/CRC frame headers. Its 32-byte run header and frames total
  1,028,032 wire bytes; the deterministic payload is 1,024,000 bytes.
- Each `write_bytes()` call has a 500 ms timeout. The host allows 15 s to read
  the bulk stream and 5 s for the 56-byte completion receipt. The tested host
  uses a 2,000,000 baud setting, 0.15 s pyserial timeout, no flow control, and
  preserves pending target `READY` records on port open before sending `START\n`.
  It reads up to 65,536 bytes per call, matching the spool host's read policy.
  Host bulk timing starts when the complete `BEGIN` acknowledgment is
  recognized and ends after the final bulk byte, so any already-buffered start
  of the stream is included. COM-open/handshake time is excluded.

## Build and host validation

With ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` installed
under the default local paths:

```powershell
./build.ps1 -FullClean
python -m unittest discover -s tests -v
```

The build script does not flash or reset a board. It writes the app image under
`artifacts/`. After an owner-coordinated physical run, use the host reader with
an explicitly selected COM port and a fresh output path:

```powershell
python host/run.py --port COMxx --output-dir evidence/run-01
```

The host waits for the repeated READY record, sends exactly one fixed `START\n`
line, drains READY repetitions through the BEGIN acknowledgment, then verifies
exact framing, sequence continuity, per-frame CRC, deterministic payload and
completion receipt CRC. It saves the bulk bytes and a JSON receipt. It performs
no reconnect, resume, or second start attempt.

For the enrolled physical run, use the wrapper that preflights, app-only
installs, captures and restores the IQTEL2 baseline:

```powershell
python specimens/s3-usb-driver-bench/run_physical.py --board-id S3-A --execute
python specimens/s3-usb-driver-bench/run_physical.py --board-id S3-B --execute
```

Each board is run separately and its exact evidence is written under
`evidence/physical/auxiliary/s3-usb-driver-bench-20261205/`.

## Interpretation and pinned provenance

This test can determine whether a full driver-backed USB Serial/JTAG producer
path offers more throughput than the existing low-level FIFO export pump. It
cannot establish continuous IQ capture, RF bandwidth, RF reception, or a
continuous 500 kB/s application guarantee. The spool candidate itself was
built from ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294` and ESP-DSP
`a53a0756833c045311ea1d79a2badf495cdfde4c`; the standalone benchmark compiles
only this specimen against the same pinned ESP-IDF.

Exact local source, SDK component, configuration, and firmware hashes are in
`artifacts/build-receipt.json` after the build, along with hashes of the
compared 250k/2s spool receipt, full source patch, and app image. No RF or
RF receive or transmit is initialized by this specimen.

## Paired physical result — 2026-12-05

S3-A/COM16 and S3-B/COM27 each passed one finite 1,024,000-byte deterministic
transfer through the ESP-IDF USB Serial/JTAG driver TX ring. The same 1,028,032
wire bytes, payload SHA-256, frame sequence and per-frame CRCs were observed on
both boards. Each candidate app was ROM/flash-size checked, verified at
`0x10000`, then app-only restored to the qualified IQTEL2 baseline; both final
radio-off preflights passed. No RF command was issued.

| Board | Payload goodput | Host interval | Device producer | Residual drain |
|---|---:|---:|---:|---:|
| S3-A | 254,987 B/s | 4.015894 s | 3,887,926 µs | 128,107 µs |
| S3-B | 254,973 B/s | 4.016117 s | 3,887,915 µs | 128,107 µs |

The identical path replicated across the pair, with a 14 B/s difference. The
finite host-observed payload rate is about half the 500 kB/s required by the
nominal 250 kcomplex-pair/s signed 8-bit I/Q profile; the specimen does not
acquire IQ and does not qualify continuous capture. The driver-ring rate is
close to the previous low-level spool FIFO observation, but timer and framing
boundaries differ, so the apparent difference does not establish a speedup.

The [paired report](../../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.md)
and [machine comparison](../../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.json)
bind the attempt, host, build and bulk-stream hashes. The [attempt ledger](../../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/attempt-dispositions.md)
links per-board receipts and states the remaining limitation: the host validated
the 56-byte completion receipt CRC but did not preserve its raw bytes.
