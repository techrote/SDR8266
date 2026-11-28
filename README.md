# SDR8266

Experimental narrowband software-defined radio research on two owner-supplied ESP8266 development boards, using their onboard RF paths and ordinary USB-to-UART connections. Initial development requires no soldering or additional wiring.

**Status: initial implementation in Draft/HOLD.** Board A is physically characterized for identity and serial transport, the radio-disabled diagnostic is installed, and offline DSP plus an RX IQ_EST candidate build are available. Physical IQ acquisition, custom transmission, and any RF link remain unqualified or blocked as detailed in the [implementation handover](docs/INITIAL-IMPLEMENTATION.md).

## Start here

- [Programme issue #1](https://github.com/techrote/SDR8266/issues/1) — Luna Max mission coordination.
- [Agent instructions](AGENTS.md) — implementation and physical authorization boundaries.
- [Roadmap](docs/ROADMAP.md) — staged dependencies and deliverables.
- [Reference register](docs/REFERENCES.md) — upstream provenance and evidence limitations.
- [Evidence contract](docs/EVIDENCE.md) — reproducibility and qualification.
- [Initial implementation handover](docs/INITIAL-IMPLEMENTATION.md) — measured status, artifacts, recovery and next gates.

| Issue | Mission | Priority |
|---|---|---|
| [#2](https://github.com/techrote/SDR8266/issues/2) | FOUNDATION: board identity, serial transport, reproducible builds | P0 |
| [#3](https://github.com/techrote/SDR8266/issues/3) | RX: narrowband complex I/Q acquisition | P0 |
| [#4](https://github.com/techrote/SDR8266/issues/4) | DSP: offline AM/FM/SSB/CW and audio reconstruction | P0 |
| [#5](https://github.com/techrote/SDR8266/issues/5) | TX: offline feasibility, interlocks, conditional physical qualification | P1 |
| [#6](https://github.com/techrote/SDR8266/issues/6) | LINK: synthetic and controlled two-board experiments | P2 |
| [#7](https://github.com/techrote/SDR8266/issues/7) | WORKBENCH: Windows spectrum, waterfall and audio | P1 |
| [#8](https://github.com/techrote/SDR8266/issues/8) | COMPARE: evidence recovery and ESP32-family comparison | P2 |

## Scope

- Receive-oriented research into experimental internal RF acquisition; distinguish narrowband effective I/Q from the internal ADC and from packet-based Wi-Fi.
- Offline waveform generation, DSP, modulation/demodulation and original audio reconstruction.
- Windows capture/replay and useful visual/audio tools; ESP8266 has no native USB Audio Class interface.
- Separately gated research into custom native-radio TX and half-duplex two-board links. Do not equate a successful decode with RF compliance or continuous operation.

Physical custom RF emission remains blocked until the contained test fixture and independent RF measurement path are verified. Start with radio-disabled diagnostics and synthetic/offline DSP. Receive experiments use only authorized, owner-controlled fixtures and do not capture or decode third-party communications. Custom TX also requires the applicable rules and tested fail-closed stop controls. Consult current [Ofcom SRD requirements](https://www.ofcom.org.uk/spectrum/radio-equipment/short-range-devices?language=en). Two bare boards alone are not a compliance lab.

## Run the initial implementation

Create a Python 3.12 environment, install `requirements.txt`, then run `python tools/sdr8266.py workbench` for the replay-first Windows GUI. Use `python tools/qualify_dsp.py` to regenerate synthetic CF32/WAV fixtures and a DSP receipt, or `python -m unittest discover -v` for the native host checks. Firmware builds are pinned in `specimens/foundation` and `specimens/rx`; install `requirements-build.txt` to obtain the pinned PlatformIO and esptool frontends. See the handover before flashing or issuing any receiver command.

## Related work

- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR)
- [USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3)
- [Diviner empirical characterisation](https://github.com/techrote/cyd-diviner/pull/7)

Read-only references. Preserve independent experiments and exact evidence. No mandatory common platform. No repository-wide license is asserted here; verify rights before importing upstream code or data.
