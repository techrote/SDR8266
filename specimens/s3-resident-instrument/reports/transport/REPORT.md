# Resident export capacity model

**Evidence: native production graph/export code in logical time. Target execution: NOT_RUN.**

All 47 cases ran for 30 nominal seconds, preserving raw/event IQ8 bytes, validating delivered frame CRCs and per-lane sequences, and satisfying exact export conservation with a complete finite drain.

## Scope and assumptions

Processing and acquisition have zero modeled duration. The link supplies 252,000 framed bytes/s; unused idle capacity is discarded. This isolates wire-volume and queue-capacity effects. It does not establish ESP32-S3 throughput, real deadlines, physical memory peaks, PSRAM contention or sustainable USB service. The assumed service level is anchored to the retained finite campaign, whose throughput definitions and framing differ.

The main matrix uses 32, 64, 125, 250 and 500 thousand generated complex pairs/s, seven actual graphs,256-pair input blocks, an 8 KiB event lane, 8 KiB summary lane and 32 KiB raw/channel lane. The additional 125k cases compare 16/32 KiB raw lanes,256/512-pair raw blocks, finite host stalls, and HYBRID plus deliberately saturating background raw export.

## Measured wire volume at the 125k workload

These are actual record sizes/counts from the native experiment. The ratio compares 250,000 B/s of raw IQ8 payload with each profile's offered framed output, including metadata/statistics. The raw row's refused records are losses, not a compression benefit.

| Profile | Offered framed B/s | Raw payload/output ratio | Refused record attempts | Delivered raw events |
| --- | ---: | ---: | ---: | ---: |
|raw-reference|282,182.5|0.89x|1,515|0|
|spectral-fast|12,669.2|19.73x|0|0|
|spectral-hires|17,530.1|14.26x|0|0|
|channel|42,429.4|5.89x|0|0|
|multichannel|63,177.7|3.96x|0|0|
|event|3,155.6|79.22x|0|30|
|hybrid|22,706.1|11.01x|0|30|

The event workload deliberately retains configured windows, not the complete continuously sampled stream or every sample of each 20 ms burst. At 125k, the default 256-pair prehistory and 767-pair post-trigger window plus trigger sample retain 1024 pairs, approximately 8.192 ms per detected event. Its large reduction is workload/configuration dependent; it is not a general detection guarantee.

## Host-stall and priority behavior

The stress schedule stops service for 250 ms at 2 s and 1 s at 15 s. Raw records cannot consume the event or summary reserves. A current partially written frame completes before priority changes; no frames are interleaved.

| Raw lane | Background raw pairs refused | Summary records refused | Event records refused | Complete raw events | Event delivery p95 / maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
|16KiB|819,712|40|0|30|17.928/760.840ms|
|32KiB|812,544|40|0|30|17.928/760.840ms|

The long interruption exposes the tradeoff clearly: summaries can be lost while the reserved event lane retains all configured captures in this population. Tail delay still grows during the stall. A larger raw lane delays/refuses fewer raw records, but it cannot repair a persistent offered-rate deficit. Original source indices and all refusal counters remain available.

## Reproduction and artifacts

Run `python specimens/s3-resident-instrument/labs/run_transport_lab.py --output <directory> --seconds 30 --plot`. MSVC is selected on Windows; GCC/Clang are supported through `--cc`. `--sanitize` enables the Linux sanitizer campaign. Python plotting is optional and uses matplotlib.

`sweep.jsonl` retains every lane's occupancy histogram, high-water mark and offer/refusal counts; `sweep.csv` contains the scalar comparison; `manifest.json` binds the executable, source files, actual command and result hashes. The companion archived acquisition audit reads exact retained IQS/IQTEL2/host-trace blobs independently. No board or historical COM port is opened by either laboratory.
