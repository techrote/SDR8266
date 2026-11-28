# SDR8266

Experimental narrowband software-defined radio research on two owner-supplied ESP8266 development boards, using their onboard RF paths and ordinary USB-to-UART connections. Initial development requires no soldering or additional wiring.

**Status: implementation in Draft/HOLD.** Both boards are identified and backed up. Board A now runs the receive-only IQ_EST candidate, Board B runs a bounded standard-Wi-Fi source fixture, and one controlled physical IQ_EST capture passed frame-integrity and end-marker checks. The capture is not calibrated and does not isolate the beacon's contribution. Offline DSP and a replay-first Windows tool are available; live IQ streaming, custom-PHY transmission and a data link are not yet implemented or qualified. See the [implementation handover](docs/INITIAL-IMPLEMENTATION.md).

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

The owner has authorized receive capture and custom transmission restricted to low-power operation in the 2.4 GHz ISM band. No custom-PHY emission has yet been run; the current Board B fixture emits only standard Wi-Fi beacons for bounded RX testing. Any custom test will start disabled, require explicit operator start, have a short hard timeout and tested stop behavior, and remain within the authorized band and power scope. Receive experiments use owned fixtures and do not decode third-party communications. A second board can provide functional relative detection; it does not establish calibrated EIRP, spectral mask or regulatory compliance. Consult current [Ofcom SRD requirements](https://www.ofcom.org.uk/spectrum/radio-equipment/short-range-devices?language=en).

## Run the initial implementation

Create a Python 3.12.10 environment for CI parity (the current Windows host was also qualified with Python 3.13.16), install `requirements.txt`, then run `python tools/sdr8266.py workbench` for the replay-first Windows GUI. Use `python tools/qualify_dsp.py` to regenerate synthetic CF32/WAV fixtures and a DSP receipt, or `python -m unittest discover -v` for the native host checks. Firmware builds are pinned in `specimens/foundation`, `specimens/rx`, and `specimens/ap-fixture`; install `requirements-build.txt` to obtain the pinned PlatformIO and esptool frontends. See the handover before flashing or issuing any receiver command. `python tools/sdr8266.py rx-fixture-capture --board A --port COM21 --source-board B --source-port COM24` runs one bounded owned-source capture and saves replayable CF32 plus a receipt.

## Related work

- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR)
- [USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3)
- [Diviner empirical characterisation](https://github.com/techrote/cyd-diviner/pull/7)

Read-only references. Preserve independent experiments and exact evidence. No mandatory common platform. No repository-wide license is asserted here; verify rights before importing upstream code or data.
