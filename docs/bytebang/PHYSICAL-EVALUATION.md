# USB-only owner evaluation — BYTEBANG-TV-001

This procedure is prepared for a subsequent owner session. No board was flashed,
started or observed while preparing it. The current delivery establishes host
execution and target compilation; device, digital-output, analogue, RF and
receiver qualification remain **NOT RUN**. A successful USB telemetry session
can establish scoped device execution, but cannot promote any physical waveform
or receiver claim.

## Identify the exact board and image

Leave every header and test point unconnected. Use only the board's existing USB
connection. Record the board maker/model/revision, visible chip marking, flash
capacity, USB connector used, bridge or native USB identity, current port path,
USB VID/PID and serial or OS device-instance identity if available. Compare the
port list before and after connecting one board. Previously used COM numbers
are not current identification.

From the checked-out delivery source, install the pinned host dependencies and
perform passive discovery:

```sh
python -m pip install -r requirements-bytebang.txt
python tools/bytebang.py devices
```

`devices` lists ports without opening them. On Windows, cross-check Device
Manager's device details; on Linux, prefer the verified `/dev/serial/by-id/…`
mapping. The CLI listing alone does not prove board identity. Use an owner-local
record for private serial numbers rather than publishing them in an issue.

Before flashing, require explicit permission for that exact board, a private
backup of its current contents, a rollback plan and a build compatible with its
flash and USB layout. Close IDE serial monitors and other device clients so the
evaluation has exclusive access to the selected board.
Record the source commit, CI run/artifact, environment name, SDK/toolchain,
image size and SHA-256. Hash the downloaded files locally:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\firmware.bin
```

On Linux, `sha256sum firmware.bin` provides the equivalent check. Use the
delivery's matching flash bundle and its declared offsets, or the pinned source
build procedure reviewed for that board. An S3 application binary is not a
generic whole-flash image. Preserve the upload/verification log and every image
hash. INFO describes capabilities; it does not cryptographically attest the
installed flash or replace this provenance record.

| Specimen | Exact expected chip / backend | USB and pin ownership |
|---|---|---|
| ESP8266 `esp8266_i2s_internal` | `ESP8266` / `I2S-SLC-INTERNAL` | Uses UART0 at 115200 through the existing bridge. I2S remains internal: GPIO3 stays UART RX and no output pin is routed. Do not change its mux while the USB bridge drives the net. |
| S3 `i2s` | `ESP32-S3` / `I2S-DMA` | Requires the reviewed native USB Serial/JTAG connection; GPIO19/20 remain reserved. Finite START enables data GPIO4, clock GPIO5 and word-select GPIO6. |
| S3 `spi` | `ESP32-S3` / `SPI-DMA` | Same native USB assumption; finite START enables data GPIO4 and clock GPIO5. GPIO6 is reserved by this specimen and returned to idle with the other output pins. SPI transaction gaps are expected. |
| S3 `radio_disabled` | `ESP32-S3` / `NATIVE-RADIO-DISABLED` | INFO/STATUS/software BENCH only. ARM and START are refused. No RF transmission experiment is implemented. |

For each S3 board, including a SuperMini, inspect its actual schematic or
documented net assignments for GPIO4/5/6 before starting. An on-board LED or
peripheral may already own a pin. A USB-UART-only connection requires a reviewed
console build; do not assume the native USB image uses that bridge. The pins
are exposed even when no wires are connected. They remain idle at boot/stop;
software configuration is not an independent electrical measurement.

## Query, configure and preserve receipts

Replace `<CURRENT_PORT>` below with the identity-confirmed current port. Examples
use ESP8266; for S3 substitute the exact chip/backend pair from the table.
Use a fresh evidence directory for each board/image/session. The CLI refuses to
overwrite an existing output file, so adverse receipts survive a retry.

```sh
python tools/bytebang.py device info --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --output owner-run/info.json
python tools/bytebang.py device status --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --output owner-run/before.json
```

Require `BYTEBANG/1`, the intended chip/backend, STOPPED state and radio disabled.
For ESP8266 also require `gpio_output: false`. If the identity, USB arrangement,
image provenance or stopped state is unclear, stop this sequence and retain the
response. Device selection is explicit; the client does not try other ports.

The following modest TAL configuration is supported by both digital families:

```sh
python tools/bytebang.py device configure --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --profile tal --scene plasma --encoder pdm --width 64 --height 48 --sample-rate 4000000 --output owner-run/configure.json
python tools/bytebang.py device bench --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --lines 160 --output owner-run/bench.json
python tools/bytebang.py device status --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --output owner-run/configured-status.json
```

BENCH generates/checksums software lines without enabling the waveform
peripheral. It is not sustained DMA throughput. CONFIG and BENCH invalidate a
pending arm. Retain the accepted configuration and any unexpected reset events.
The serial client requests DTR/RTS low before opening, but OS/bridge behaviour
still needs verification; a reset between commands can restore boot defaults.
Confirm the active configuration before interpreting any subsequent result.

For a later PAL comparison, explicitly configure `--profile pal625 --width 160
--height 120 --sample-rate 4000000`, then repeat the record sequence in a new
directory. PLASMA, GATE and KALEIDO are animated firmware scenes; TESTCARD is a
diagnostic source. Higher rates/resolutions are experiments, not established
capacity claims.

## Admit one finite digital run, then verify stop

After the board/image/pin checks above, this command explicitly authorizes one
500 ms digital experiment. It identifies the requested backend, sends ARM then
START, polls telemetry, requests STOP in cleanup and requires a subsequent
STOPPED response. It records failures as well as successful completion:

```sh
python tools/bytebang.py device run --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --profile tal --scene plasma --encoder pdm --width 64 --height 48 --sample-rate 4000000 --duration-ms 500 --allow-digital-stream --output owner-run/finite-run.json
python tools/bytebang.py device status --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --output owner-run/after.json
```

Explicit run configuration is sent after identity verification and before ARM on
the same connection, avoiding a reset between a separate CONFIG and START.
The requested fields and acknowledgement are retained in the receipt. Omitting
all configuration options uses the device's current configuration; for a
reproducible experiment, provide them as above. Custom host TAL geometry is
rejected before opening the port because this firmware protocol cannot express it.

The host admits 100–5,000 ms, the common bounded subset. A firmware arm expires
after five seconds before START and is consumed once. ESP8266's direct ARM range
is 100–5,000 ms; S3 digital firmware admits 1–30,000 ms, but this initial procedure
uses the stricter host gate. Do not use the radio-disabled image for this step.

An explicit separate software stop is available if needed:

```sh
python tools/bytebang.py device stop --port "<CURRENT_PORT>" --expect-chip ESP8266 --expect-backend I2S-SLC-INTERNAL --output owner-run/manual-stop.json
```

START acknowledgement is not proof that asynchronous S3 peripheral setup
succeeded. STOP acknowledgement is not completion; inspect the following STATUS.
If communication is lost, the finite device deadline remains the software
backstop. Disconnect the existing USB power if activity or board behaviour is
unexpected, then retain that adverse outcome and re-identify the device before
another session. Do not keep retrying a faulting configuration.

Expected post-run evidence is STOPPED, radio disabled, positive completion work
for a started stream, zero reported descriptor/queue/SDK faults and stable
stopped counters in a later STATUS. ESP8266 reports completed lines/bytes,
underruns, elapsed software interval and heap/render costs. Its elapsed interval
is latched at the software halt request; it excludes later idle time. S3 reports
submitted bytes and DMA completions separately, along with rendered/submitted/
repeated frames and memory. Its physical underrun count is unknown (`null`);
queue overflow is only a limited fault detector. A repeated visual frame is
distinct from a DMA discontinuity. Preserve resets, watchdogs, errors, queue
drops, unexpectedly small work counts and incomplete stops as failures.

CPU utilisation and thermal values are not measured by these specimens. Record
them as NOT MEASURED unless an identified independent instrument is available.
Software elapsed time, requested bit rate and SPI driver-computed clock are
different quantities; none measures the physical last bit or continuous output
rate. The TUI's live mode is telemetry only and must not be mistaken for a
physical waveform capture.

## Evidence boundaries and successor prerequisites

| Claim | What this USB-only sequence can establish | Additional prerequisite |
|---|---|---|
| DEVICE PASS | Identified image executed the declared finite command sequence, with retained positive work and adverse counters | Owner performs the procedure and supplies exact provenance/receipts; no such result is supplied by this mission |
| DIGITAL OUTPUT QUALIFIED | NOT RUN; internal DMA/callback counts alone are insufficient | Separately authorized pin observation arrangement, board ownership review, independent capture of clock/bit order/sync/gaps/stop latency; the no-GPIO-wiring constraint would need an explicit change if probes require attachment |
| ANALOGUE QUALIFIED | NOT RUN; a reconstructed host image establishes a software model | Reviewed electrical reconstruction, levels, impedance/loading and independent measurement; added conditioning/wiring is outside this mission. Never connect an unconditioned GPIO to a 75-ohm input |
| RF QUALIFIED | NOT RUN; the delivered native-radio image refuses transmission | Explicit authorized lawful frequency/power/duration scope, suitable contained test fixture, finite interlock and independent RF observation. Previous 2.4 GHz permission does not authorize television-band transmission |
| RECEIVER QUALIFIED | NOT RUN; possession of a television or SDR is not a test result | Qualified compatible signal and identified receiving equipment successfully decoding within the declared setup |

Before TAL-WIDAC-001, identify each proposed S3 transmitter/receiver board,
native capture aperture and memory/transport limits; three boards are a proposed
one-transmitter/two-receiver arrangement, not proven concurrent receivers.
Identify the owner's actual SDR model, tuner/revision and supported driver, then
verify frequency coverage, usable capture bandwidth, sample modes and file
format from its primary documentation and a read-only enumeration. Do not assume
an unspecified dongle covers 2.4 GHz or a whole television channel.

BYTEBANG-TV-PHYSICAL-001 should first qualify software stop/resource behaviour,
then independent digital continuity, then any separately authorized analogue or
receiver experiment. Keep these gates separate. This document starts no successor
mission and authorizes no antenna, header wiring or intentional RF emission.

Backend details and primary hardware references: [ESP8266.md](ESP8266.md),
[ESP32S3.md](ESP32S3.md), [WIDAC.md](WIDAC.md), and
[INDEPENDENT-FIRMWARE-REVIEW.md](INDEPENDENT-FIRMWARE-REVIEW.md).
