# Acquisition and transport laboratories

These programs open no serial device and contain no RF control.

## Production exporter in logical time

`sri_transport_lab.c` drives the actual resident graph and `sri_export` with
generated IQ8, then decodes fragmented output, validates every frame CRC,
compares every exported raw/event sample with the independent signal formula,
checks per-lane sequence gaps and exact exporter conservation, and requires a
complete finite drain. All checks remain enabled in release builds.

The experiment explicitly assumes **zero DSP and acquisition processing time**.
Its fixed 252,000 framed-byte/s link is an assumed service level anchored to a
finite historical campaign, with different wire framing. Neither the host's
execution duration nor the logical link model is target throughput evidence.
The 16/32 KiB lane capacities do not model SRAM/PSRAM access latency or physical
memory admission. Actual target service/timing is measured by the separate
radio-disabled FreeRTOS benchmark instrument.

```sh
python specimens/s3-resident-instrument/labs/run_transport_lab.py \
  --seconds 30 --output /path/to/transport-results --plot
```

The runner compiles portable common components (excluding the ESP-only FFT
adapter), records exact source/binary/command hashes, and emits JSONL, CSV,
Markdown and an optional SVG. GCC/Clang are supported; Windows uses MSVC from a
developer command prompt. `--sanitize` requests the GCC/Clang sanitizer run.

The 47-case matrix includes five nominal sample rates, seven real processing
profiles, raw block batching, finite link stalls, bounded lane capacity, and a
HYBRID profile with intentionally saturating raw background traffic. Reported
event delivery latency is logical time at the end of a service quantum, with
one-block resolution. Refused raw output never changes original source indices
or masquerades as useful compression. A completed drain also does not erase
earlier refusals.

## Independent archived acquisition audit

```sh
python specimens/s3-resident-instrument/labs/audit_physical.py \
  --output /path/to/acquisition-audit --plot
```

This reads exact objects at
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`, independently checks all retained raw
IQS frame CRCs and original sample identities for the twenty-run queue campaign,
checks IQTEL2 event CRCs and counters, matches received frame indices to accepted
device queue events, verifies retained artifact SHA256 values, decompresses and
authenticates host read traces, and revalidates the all-internal 32 KiB admission
refusal. It never modifies historical evidence.

The audit preserves two host throughput definitions separately. Its independent
read-span metric runs from the first IQS prefix read's start through the final
IQS CRC read's end. The old summary's broader capture-window metric is retained
alongside it. A small difference between those metrics is not a throughput
improvement. The late-window queue fit is explicitly 3.0..4.4 seconds and must
not be silently substituted for other predecessors' fit windows.

The retained same-board finite results support burst-capacity comparison, not
population reliability, increased sustained USB throughput, calibrated RF
amplitude, or new target execution. Historical port labels identify archived
files only and must never be reused as current device identities.
