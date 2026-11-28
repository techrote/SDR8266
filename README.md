# SDR8266

Experimental signal generation and software-defined radio research for ESP8266 and ESP32-S3 development boards. The repository keeps its SDR8266 name as the hardware portfolio grows. Work spans native-radio research, packed one-bit waveform synthesis, television timing, procedural graphics and independent host reconstruction.

**BYTEBANG-TV-001: implemented Draft/HOLD research candidate in [PR #11](https://github.com/techrote/SDR8266/pull/11). Host models and tests execute; four firmware specimens compile. No board execution, independently observed digital output, analogue composite output, RF television or receiver decode is qualified by this mission.**

The existing native-radio campaign remains independently reviewed in [Draft PR #9](https://github.com/techrote/SDR8266/pull/9). Its source and evidence history are preserved; this branch does not merge or replace it.

## Start here

- [Final BYTEBANG delivery report](docs/bytebang/DELIVERY.md) — qualified revision, six downloadable artifacts, results and remaining gates.
- [BYTEBANG lab quick start](docs/bytebang/README.md) — Windows/Linux CLI, TUI, waveform capture, replay, colour and audio.
- [Architecture and capability map](docs/bytebang/ARCHITECTURE.md) — portable algorithms and distinct streaming backends.
- [Physical evaluation](docs/bytebang/PHYSICAL-EVALUATION.md) — exact USB-only owner procedure and outstanding observation gates.
- [BYTEBANG mission #10](https://github.com/techrote/SDR8266/issues/10) and [Draft/HOLD delivery PR #11](https://github.com/techrote/SDR8266/pull/11) — exact qualified source, CI and downloadable artifacts.
- [Programme issue #1](https://github.com/techrote/SDR8266/issues/1) — Luna Max mission coordination.
- [Agent instructions](AGENTS.md) — implementation and physical authorization boundaries.
- [Roadmap](docs/ROADMAP.md) — staged dependencies and deliverables.
- [Reference register](docs/REFERENCES.md) — upstream provenance and evidence limitations.
- [Evidence contract](docs/EVIDENCE.md) — reproducibility and qualification.

| Issue | Mission | Priority |
|---|---|---|
| [#2](https://github.com/techrote/SDR8266/issues/2) | FOUNDATION: board identity, serial transport, reproducible builds | P0 |
| [#3](https://github.com/techrote/SDR8266/issues/3) | RX: narrowband complex I/Q acquisition | P0 |
| [#4](https://github.com/techrote/SDR8266/issues/4) | DSP: offline AM/FM/SSB/CW and audio reconstruction | P0 |
| [#5](https://github.com/techrote/SDR8266/issues/5) | TX: offline feasibility, interlocks, conditional physical qualification | P1 |
| [#6](https://github.com/techrote/SDR8266/issues/6) | LINK: synthetic and controlled two-board experiments | P2 |
| [#7](https://github.com/techrote/SDR8266/issues/7) | WORKBENCH: Windows spectrum, waterfall and audio | P1 |
| [#8](https://github.com/techrote/SDR8266/issues/8) | COMPARE: evidence recovery and ESP32-family comparison | P2 |
| [#10](https://github.com/techrote/SDR8266/issues/10) | BYTEBANG-TV-001: PAL/TAL, one-bit synthesis, Visions and comparative backends | Draft/HOLD |

## Scope

- Portable BYTEBANG PWM, distributed patterns and sigma-delta; PAL625/50 monochrome timing, PAL-like progressive and configurable TAL models.
- Three fixed-point animated firmware scenes, nine host scenes, independent television decoding, experimental colour and audio, finite radio-payload models and a terminal workbench.
- Separately compiled ESP8266 internal I2S/SLC DMA and ESP32-S3 I2S, SPI and radio-disabled candidates. SPI transaction gaps and USB pin ownership are explicit limitations.
- Receive-oriented research into experimental internal RF acquisition; distinguish narrowband effective I/Q from the internal ADC and from packet-based Wi-Fi.
- Offline waveform generation, DSP, modulation/demodulation and original audio reconstruction.
- Windows capture/replay and useful visual/audio tools; ESP8266 has no native USB Audio Class interface.
- Separately gated research into custom native-radio TX and half-duplex two-board links. Do not equate a successful decode with RF compliance or continuous operation.

No nonstandard physical RF emission is authorized by this repository setup. Start with radio-disabled diagnostics and synthetic/offline DSP. Receive experiments use only authorized, owner-controlled fixtures and do not capture or decode third-party communications. Custom TX requires explicit owner approval, a verified lawful contained test setup, independent RF measurement and fail-closed controls. Consult current [Ofcom SRD requirements](https://www.ofcom.org.uk/spectrum/radio-equipment/short-range-devices?language=en). Possession of bare boards, an analogue television and an unspecified SDR receiver does not establish that fixture. Previous 2.4 GHz research permissions do not authorize conventional television bands.

## Related work

- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR)
- [USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3)
- [Diviner empirical characterisation](https://github.com/techrote/cyd-diviner/pull/7)

Read-only references. Preserve independent experiments and exact evidence. No mandatory common platform. No repository-wide license is asserted here; verify rights before importing upstream code or data.
