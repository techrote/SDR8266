# BYTEBANG-TV-001 architecture and capability map

This increment shares signal contracts and qualification tools while retaining distinct hardware implementations. It adds no universal ESP runtime and does not alter the existing native-radio campaign in PR #9. The integration boundary is a finite packed waveform or an explicit command/receipt, not an assumed common peripheral clock.

## Layers and ownership

| Layer | Implementation | Contract |
|---|---|---|
| Source/Visions | `python/bytebang/scenes.py`; fixed-point C++ `bytebang_core.h` | Deterministic monochrome raster or line evaluation from scene/frame index |
| Timing/luminance | `television.py`; independently written C++ core | Explicit profile, geometry, bit clock, half-line field phase and normalized levels |
| One-bit encoding | `encoders.py`; portable C++ encoder state | PWM/PDM/SD1; MSB-first bytes; exact bit count and bounded state |
| ESP8266 streaming | `esp8266/src/main.cpp` | Eight line descriptors, SLC/I2S internal DMA, finite run, no GPIO routing |
| S3 streaming | `esp32s3/src/main.cpp` | Two precomputed DMA-capable frames; independent I2S and SPI environments |
| Experimental radio | `radio.py`; `radio_disabled` image | Finite offline payload/aperture models; hardware RF start unavailable |
| Independent receiver | `decoder.py`, `chroma.py` | Sync and raster reconstruction from packed samples, explicit custom TAL hints |
| Interchange/evidence | `artifacts.py`, qualification/package tools | Capture bounds, SHA-256, source identity, model/device provenance |
| CLI/TUI/control | `cli.py`, `tui.py`, `device.py` | Simulation/replay/live separation; explicit chip/backend admission; verified software stop |

The independent TV decoder never imports producer timing/raster scheduling. It detects pulse edges, estimates line cadence, distinguishes PAL half-line field markers from TAL full-line markers, verifies the horizontal sync lattice, then reconstructs luminance. Firmware-generated C++ bits are decoded by that Python implementation in CI. Known clock and published PAL aperture assumptions are reported; this is not a blind calibrated analogue receiver.

## Packed waveform and protocol

The capture schema stores raw MSB-first packed bytes plus exact meaningful bit count, sample rate and SHA-256. Unused trailing bits must be zero. Size/rate/allocation limits reject malformed captures before large allocations. Source pixels may accompany a capture for comparison, but replay does not consume them. Float32 export is little-endian and uses an explicitly selected digital averaging model.

`BYTEBANG/1` uses bounded newline commands and JSON replies with protocol, command and boolean `ok`. INFO identifies chip/backend; STATUS reports state and available counters. CONFIG selects a bounded specimen. ARM is finite and expires; START consumes the arm; STOP must be followed by observed software STOPPED. Firmware parsers reject malformed bytes and integer overflow. Rejected control changes invalidate a stale arm. Host identity and output-path admission happen before a device mutation or port open where applicable.

The host finite-run controller requires positive completed-DMA telemetry and a verified stopped state. An accepted START, a preloaded buffer, missing counters or an all-zero stopped trace cannot produce a completed-run receipt. Reported DMA activity still does not independently qualify output timing. Radio-disabled firmware rejects both ARM and START; the CLI exposes no RF command.

## Hardware-specific choices

| Property | ESP8266 I2S/SLC | S3 I2S | S3 SPI |
|---|---|---|---|
| Console | Existing UART0/USB bridge | Native USB Serial/JTAG | Native USB Serial/JTAG |
| Pin policy | No I2S GPIO routing; preserve GPIO3 bridge RX | Preserve GPIO19/20; default output4/5/6 after admitted start | Preserve GPIO19/20; default data4/clock5 after admitted start |
| Nominal request rates | 4/8/10/16/20/40/80 Mbit/s | 2/4/8/16 Mbit/s | 2/4/8/16 Mbit/s; driver reports selected clock |
| Buffering | Eight line descriptors, refill in main loop | Two complete frames plus DMA descriptors | Two complete frames, 1,024-byte transactions |
| Overload behaviour | Detected late/reordered descriptor or underrun stops stream | Repeat last frame if renderer is late; detected queue overflow stops | Repeat last frame; transaction gaps explicitly retained |
| Physical evidence | NOT RUN | NOT RUN | NOT RUN |

Nominal clocks are independently derived per backend. A hypothetical 80 Mbit/s stream consumes 10 MB/s and 640 bytes per 64 µs line; no sustained result is inferred. S3 I2S uses two 32-bit slots and a PLL-derived fractional divider. SPI is useful for finite waveform experiments but its gaps prevent a continuous PAL claim. LCD_CAM/parallel output was researched and left as a successor because no implementation or comparative physical advantage was established within this candidate.

The S3 100,000-byte frame cap bounds each allocation, not total runtime memory. Two frames, DMA driver buffers, tasks and SDK heaps are additional. Static linker RAM numbers cannot stand in for peak/steady runtime heap. ESP8266 renders lines under a stricter refill deadline; frame buffering would consume scarce RAM. Runtime CPU, sustained rates, underruns, watchdogs and temperature all require an identified physical board.

Stateful SD1 carries error between lines in the portable core. S3 regenerates each animation frame from reset encoder state and repeats that finite buffer; cross-frame SD/PDM phase is therefore not continuous in this backend. That limitation is recorded for later optimization and colour work. The host model offers finite 8/16/32-bit dictionaries and bounded experimental SD2, while production firmware keeps PWM, ordered PDM and SD1. Host distributed-word PDM and embedded 256-phase ordered PDM are distinct algorithms and are labelled accordingly.

## Television, colour and audio boundaries

PAL625 implements the monochrome 625-line/50-field timing reference, including half-line field offset, equalizing/broad pulses, blanking and active raster scaling. PAL312 is 50.080128 frames/s; receiver acceptance is unknown. TAL supports custom host geometry, reversal and repetition; firmware currently exposes economical default geometry. Sparse updates belong to the separate finite radio model, not arbitrary raster scan ordering.

PLASMA, GATE and KALEIDO are animated on both firmware cores by construction and host export, with TESTCARD as a static reference. Physical display or target frame rate is not established. Five additional host scenes and ordered intensity dithering extend the portfolio. Dynamic resolution/load adaptation beyond S3 frame repetition is deferred.

Colour consists of separate host palettes, phase/line-sequential TAL models, artifact-colour predictions and a PAL chroma-line primitive. Complete PAL eight-field burst blanking, absolute colour-field epoch, acquisition PLL and physical chroma are outstanding. Audio provides finite oscillators/bytebeat/FM, SD/PDM encoding, multiplexing and WAV reconstruction; simultaneous real-time audiovisual output and broadcast sound modulation are not implemented.

Native-radio models exercise finite one-bit luminance packets, CRCs, line erasures, rational pacing and acquisition-aperture budgets. Historical WiDAC rates and conditional BER stay EXTERNAL. Known-boundary finite model decode is not new hardware acquisition or application throughput.

## Qualification and unresolved work

The reproducible host campaign includes 90 required profile/resolution, cross-language and animation cases, with separate audio, chroma and radio result tables. Negative outcomes remain in the artifacts and adverse-development register. Both Windows/Linux host CI and all four target build environments are linked from the Draft PR; sanitizers exercise production core/parser helpers.

No board or COM port was used. No GPIO wiring, analogue reconstruction, RF transmission or receiver experiment occurred. The first successors are physical identification/measurement (#12), measured streaming optimization (#13), improved colour acquisition/framing (#14), and separately gated native-radio video research (#15). None is automatically started by this increment.
