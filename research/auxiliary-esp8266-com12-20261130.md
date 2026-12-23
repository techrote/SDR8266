# Auxiliary ESP8266 specimen — COM12 — 2026-11-30

## Identity and current state

Windows identifies COM12 as `USB-SERIAL CH340`, VID:PID `1A86:7523`, at USB
location path `PCIROOT(0)#PCI(0801)#PCI(0003)#USBROOT(0)#USB(1)`. This records
the current host mapping; recheck the COM number and USB location after a
disconnect or port change. Unique chip and Windows device-instance identifiers
are omitted.

A read-only `INFO?` serial query initially identified `sdr8266-rawburst` 0.1.4
on ESP8266EX, with 4 MiB flash and 160 MHz CPU. Following the later 460800-baud
trial below, the final read-only status identifies rawburst 0.1.5 at 460800
baud, 8N1; the firmware reports `radio=off`, channel 0, RX offset 0 and
`map_safe=true`. These are software status reports, not independent RF
measurements. The firmware exposes a maximum 2,048-word finite CAP20 capture.
The exact carrier-board make/revision is not reported and remains unspecified
here.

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

## Rawburst 0.1.5 / 460800-baud controlled-source transport trial — 2026-11-30

After verifying the COM12 Board C identity, rawburst 0.1.5 was installed. The
new [build receipt](../evidence/build/rx-rawburst-460800-0.1.5.json) records a
284,288-byte image with SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; the
[SRAM layout receipt](../evidence/build/rawburst-memory-map-460800baud-20261130.json)
passes the linked capture-storage, guard, saved-copy and heap-placement checks.
The profile uses runtime 460800 baud, 8N1, while ROM upload remains at 115200.

Three sequential 2,048-word CAP20 captures ran on COM12 at 460800 baud while
COM24 supplied an owner-controlled 30 ms channel-1 / 2412 MHz transmit pulse
for each capture. Firmware reports the requested analog setting but does not
measure RF output power. Each 5,120-byte payload and capture receipt is
retained in the [trial evidence folder](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).
All three capture payload CRC/count/guard/radio-off gates passed; each capture
receipt also records the COM24 `TX_STOPPED` acknowledgement, transmitter radio
off, gate off, PBUS teardown, Wi-Fi off, TX-clock disable and centered PLL
readbacks. Separate [COM24 preflight](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/com24-source-preflight.json)
and [postflight](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/com24-source-postflight.json)
receipts report TX 0.1.18 radio off. COM12's [postflight status](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/postflight-info.json)
reports rawburst 0.1.5 at 460800 baud, 8N1, map-safe and radio off.

The hash-validating [analysis receipt](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json)
reports 232.8077–233.7085 ms request-to-payload completion (median 233.6515
ms) and 175.2611–175.9392 kbit/s effective payload rate (median 175.3038
kbit/s). The duration includes target capture, framing, UART transfer and host
scheduling, so the rate is not pure UART goodput. The three payload SHA-256
values are `2531B6195C05AC9573F66897025E993C8ED41DE3216348A796A4D3432CAD900E`,
`DCC9EE2C616EBE5991E5DFD5B79CFA8C41D8976641D7D28D51EDC96DF553B731`, and
`EF7F76CC5BFD7AC09E5560FA66964D467B4D8DF6E2593213A7A683CC3F1AB678`.

Against the earlier 0.1.4/115200 source-off group, the median effective-rate
ratio is 2.4365×, explicitly **descriptive only**: both firmware version and
source condition differ, so the trial does not isolate a baud-rate effect.
The source-off baseline's 40 MHz replay value is not a measured sample rate.
The payloads were hash-checked only; no IQ words, signal content or RF response
were decoded or interpreted. Neither group establishes calibrated RF level,
sensitivity, bandwidth, frequency accuracy or compliance.

## Matched rawburst 0.1.5 source-off baud comparison — 2026-11-30

After the prior controlled-source run, COM12 was positively reidentified by
read-only ROM queries as ESP8266EX with 4 MiB flash and a 26 MHz crystal. The
COM12 CH340 mapping and existing rawburst receiver radio-off status were
confirmed. No unique chip identifier is included in the public evidence.

The 115200 and 460800 applications are both rawburst 0.1.5 at 160 MHz, 8N1,
with the same channel-1 / 2,048-word capture path. The 284,288-byte images
were validated before flashing; each upload completed with write verification.
The registered order was 115200 then 460800, 460800 then 115200, and
115200 then 460800. No source port was opened and no RF stimulus was
commanded. All six captures passed CRC, exact word count, outside/guard and
post-capture radio-off checks.

At 115200 baud, request-to-payload completion was 569.3094–569.6020 ms
(median 569.4525 ms), or 71.9099–71.9468 kbit/s effective payload delivery
(median 71.9287 kbit/s). At 460800 baud, completion was 232.8751–232.9961 ms
(median 232.9957 ms), or 175.7969–175.8883 kbit/s (median 175.7972 kbit/s).
The median rate ratio is 2.4440×. This end-to-end metric includes target
capture, framing, UART and host scheduling, so it is not a pure UART measure.
The capture payloads were hash/CRC checked but not unpacked or interpreted.
The 40 MHz sample-rate field is supplied metadata; ambient RF was not
characterized.

COM12 finished on the 460800-baud 0.1.5 profile, with radio off. The full
[analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
and [physical artifacts](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/)
retain each capture and status receipt.

## Board C rawburst sample-content phase-slope screen — 2026-11-30

COM12 / Board C was independently reidentified as ESP8266EX / 4 MiB,
rawburst 0.1.5, 160 MHz, 460800 baud 8N1, radio off. COM24 / Board B was
reidentified as TX 0.1.18, centered and radio off. COM21 / Board A was not
opened. The preregistered [14-capture protocol](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-com12-phase-slope-20261130T1039Z.json)
held the requested receiver offset at +12 and repeated each of seven TX PLL
settings twice in an interleaved order. Every 2,048-sample CAP20 record passed
count, CRC, hash, guard and radio-off checks. All fourteen source controls
passed the live gate query, 30 ms bound, TX stop, center restoration and
shutdown readbacks. COM12 and COM24 independently reported radio off after
the run.

The predeclared sample-domain gate **PASSes**: minimum lag-one coherence is
0.99636, group-median slopes are strictly increasing over the ordered TX
settings, and fitted R² is 0.95485 against the 0.95 threshold. This is one
independent pairing screen, not a fully matched image replication: COM12 uses
0.1.5 / 160 MHz / 460800 baud and COM24 TX 0.1.18, whereas the historical
positive COM21 run used RX 0.1.1 / 80 MHz and TX 0.1.16 / 80 MHz. The
preregistration's source-version typo is recorded in a separate
[erratum](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-erratum-20261130T1048Z.json);
the frozen preregistration was not rewritten.

The [raw capture set and run receipt](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/)
and hash-validating [analysis](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json)
retain all fourteen inputs. The first offline analyzer invocation stopped
before analyzing data because its target-version allowlist omitted 0.1.5;
the [compatibility amendment](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/analysis-compatibility-amendment-20261130T104216Z.json)
records that only the allowlist changed. The numerical method and thresholds
are unchanged. The requested PLL units and 40 MS/s conversion remain
uncalibrated; this result does not establish absolute RF frequency, power,
sensitivity, bandwidth or compliance.

## Read-only source status — 2026-12-05

COM12 reappeared in the Windows serial inventory as the CH340 bridge and was
reidentified through read-only ROM queries as ESP8266EX, 26 MHz crystal and
4 MiB flash (JEDEC `C4:6016`). A DTR/RTS-low 115200 8N1 `INFO` query reported
`sdr8266-tx-fixed-2412` 0.1.18 on ESP8266EX / 80 MHz with radio off and all
reported shutdown, tone-gate, PBUS and Wi-Fi checks passing. `TX GATE?`
returned `TG 0 0 0 0`. No flash or RF command was issued. The sanitized
[read-only receipt](../evidence/physical/auxiliary/esp8266-com12-source-readonly-20261205.json)
omits unique chip identifiers.

This is a new current-state observation; it does not change the historical
2026-11-30 receive and source records. The runtime INFO identity is not a
flash-image hash. Before a later source-on experiment, bind the installed
source to the exact artifact and verify the fixed bounded LOW_POWER_ISM_2412
command admission. RF power and spectrum remain unmeasured.
