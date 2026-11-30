# Auxiliary ESP8266 specimen — COM12 — 2026-11-30

## Identity and current state

Windows identifies COM12 as `USB-SERIAL CH340`, VID:PID `1A86:7523`, at USB
location path `PCIROOT(0)#PCI(0801)#PCI(0003)#USBROOT(0)#USB(1)`. This records
the current host mapping; recheck the COM number and USB location after a
disconnect or port change. Unique chip and Windows device-instance identifiers
are omitted.

A read-only `INFO?` serial query identifies the running firmware as
`sdr8266-rawburst` 0.1.4 on ESP8266EX, with 4 MiB flash and 160 MHz CPU. The
firmware reports `radio=off`, channel 0, RX offset 0 and `map_safe=true`; this
is a software status report, not an independent RF measurement. The firmware
exposes a maximum 2,048-word finite CAP20 capture. The exact carrier-board
make/revision is not reported and remains unspecified here.

The name, version, CPU and flash configuration match the pinned
[rawburst 0.1.4 build receipt](../evidence/build/rx-rawburst-160-0.1.4.json)
and [firmware image](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin).
The image SHA-256 is
`7A8016EDDB0E6FB816AB89FC4864B5596740545744EBCEBFDEE15F937FDAA3A1` and the
build-receipt SHA-256 is
`f3c0ab1d93366e04378ec28cd6b22619b27ea9db56856b23b7c6573c05be9ece`. These
hashes identify the repository build artifact; the installed flash image was
not read or hashed.

## Query and evidence

COM12 was opened at 115200 8N1 with DTR and RTS configured inactive before the
port handle was opened. No reset command, TX/RF command, input-buffer purge,
flash operation or other board port was used. A first generic `INFO` command
was unsupported and returned `ERR command`; the subsequent `INFO?` returned
the identity above. No startup/reset banner appeared in the captured response.

The redacted, hash-linked serial receipt is
[`identity-receipt.json`](../evidence/physical/auxiliary/esp8266-com12-20261130/identity-receipt.json)
(SHA-256 `f08cbd383b7d50c4e4d9d907b773af245c8ed0632cb2a0685c11b02cc381bb1a`).
Its `redacted_info_canonical_sha256` field hashes the firmware JSON with
unique chip identifiers omitted. The COM number and root-hub location are
current enumeration evidence rather than a permanent Windows assignment.

## Source-off rawburst transport check — 2026-11-30

Before acquisition, the COM12 preflight again passed the required ESP8266EX,
rawburst 0.1.4, 4 MiB, 160 MHz, map-safe and radio-off checks
([preflight receipt](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/preflight.json)).
Three sequential 2,048-word CAP20 captures then ran on channel 1 at 115,200
baud with no source port and the label `source-off transport check; no RF
stimulus commanded`. Each produced a 5,120-byte payload with a distinct SHA-256
and `result=PASS`:

- [Capture 01 payload](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-01.cap20) and [receipt](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-01.cap20.capture.json)
- [Capture 02 payload](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-02.cap20) and [receipt](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-02.cap20.capture.json)
- [Capture 03 payload](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-03.cap20) and [receipt](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/capture-03.cap20.capture.json)

The host acceptance gates passed for all three captures: payload CRC, 2,048
changed words, zero outside/guard words, firmware END radio-off, and post-capture
INFO radio-off. Each receipt reports about 569.2–569.3 ms from the CAP20 request
to complete payload delivery and 575.1 ms to the END line. Effective payload
goodput was 71.947–71.960 kbit/s (median 71.949 kbit/s); this includes receiver
capture, framing, UART transfer and host scheduling, so it is not pure UART
throughput. The existing capture receipts do not retain the raw END line; the
[summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json)
records which gates the capture tool enforced and the measured timing values.

All three target-reported trigger-to-DONE intervals were exactly 9,625 CCOUNT
cycles. At the firmware-reported 160 MHz this is 60.16 µs, but the CPU clock is
not calibrated here and this interval is not an RF sample-clock measurement.

The final independent [postflight status](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/postflight.json)
reports ESP8266EX/rawburst 0.1.4, map-safe, radio off, channel 0 and RX offset
zero. No source or RF stimulus command was used. Ambient RF conditions were
not characterized, and the raw CAP20 values were checked for transport
integrity only; no signal or communication content was analyzed. The supplied
40 MHz replay value is not a measured RF acquisition rate. These results do
not establish calibrated RF amplitude/frequency, sensitivity, bandwidth, noise
floor, or compliance.
