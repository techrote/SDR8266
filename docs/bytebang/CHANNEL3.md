# channel3 provenance and capability audit

The reference was inspected read-only at upstream commit
[`51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8`](https://github.com/cnlohr/channel3/tree/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8).
It was not executed, flashed, or used to transmit. No channel3 source or waveform
tables were copied into BYTEBANG.

## Source and licence

The root [LICENSE](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/LICENSE)
is MIT, with CNLohr's 2016 copyright and Paul Schlarmann's 2022 PAL changes.
The low-level driver also records earlier Espressif origins. A future source
import must retain applicable path-specific notices and inspect the pinned
`esp82xx` submodule separately. This mission independently implements the timing
and graphics algorithms.

## What the source establishes

| Observation | Exact source | Evidence boundary |
|---|---|---|
| Uses GPIO3/RX as a radiating output, with an attached antenna | [README](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/README.md) | An added antenna violates this mission's USB-only constraint; GPIO3 may also conflict electrically with a USB-UART bridge. |
| Nominal 80 MHz I2S bitclock, circular SLC DMA, three line buffers | [video_broadcast.c](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/user/video_broadcast.c), [header](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/user/video_broadcast.h) | External implementation; no newly measured sustained rate on the owner's boards. |
| PAL switch defines 160 words per line and 625 lines | [user.cfg](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/user.cfg), [table generator](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/tablemaker/MakeCbTables.c) | Derived line duration: 160 × 32 / 80 MHz = 64 microseconds. |
| PAL branch retains NTSC chroma tables and channel-3 carrier synthesis | [synthtables.c](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/tablemaker/synthtables.c) | It is not a conventional PAL colour encoder. |
| PAL pulse widths are quantised in 32-bit words | [video_broadcast.c](https://github.com/cnlohr/channel3/blob/51b556d72f6ca67b1a6512b9ccf24c2bfe7bc5b8/user/video_broadcast.c) | Short, normal and long constants 5, 10 and 75 imply 2.0, 4.0 and 30.0 microseconds at nominal 80 MHz. These differ from this mission's 2.35, 4.7 and 27.3 microsecond reference. |

The README describes monochrome PAL operation with retained NTSC colour
information. That is an upstream report, not a standards-compliance measurement
or proof of receiver compatibility on the owner's equipment.

## Consequences for BYTEBANG

The useful architectural ideas are packed-bit synthesis, phase-aware dictionaries,
DMA scheduling, and fixed-point visuals. BYTEBANG preserves these research ideas
while providing separate monochrome reference timing, independent decoding,
finite experiment control, and an un-routed ESP8266 DMA specimen. The default
firmware has no native-radio transmission calls and never maps GPIO3 to I2S.

The nominal 80 Mbit/s calculation remains 10 MB/s, 640 bytes per 64 microsecond
scanline, and 400,000 packed bytes per 625-line frame. These are arithmetic
requirements, not measured device results. Continuous radio output, receiver lock,
colour reproduction and analogue reconstruction remain NOT RUN in this mission.
