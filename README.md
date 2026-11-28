# SDR8266

Experimental narrowband software-defined radio research on two owner-supplied ESP8266 development boards, using their onboard RF paths and ordinary USB-to-UART connections. Initial development requires no soldering or additional wiring.

**Status: implementation in Draft/HOLD.** Both ESP8266EX boards are identified, privately backed up and currently restored to Board A RX IQ_EST 0.1.4 and Board B fixed TX toneburst 0.1.1, both radio-off. The 2412 MHz low-power ISM-band toneburst has been measured with both receiver boards: Board A produced 15.370× in the earlier comparison, 22.100× in a 76.512 ms timed capture, and 20.288× in the channel-1 tuning control; role-reversed Board B produced 9.597× and 10.750×. A new receiver-tuning screen measured 20.288× on channel 1 and 3.785× on channel 6 (25 MHz offset), a preliminary relative response that does not qualify selectivity. All 12 new captures passed framing and all six source stops passed firmware shutdown checks. These are relative peer-estimator responses, not calibrated RF detection or output power. Sparse E4 timing still does not resolve the four programmed 10 ms gates and gaps. No calibrated RF power, spectrum or compliance measurement is available. Offline DSP, finite I/Q capture/replay and a Windows workbench with receiver-only finite physical capture are available; continuous streaming and framed over-air data link remain unimplemented. Commit [df9189d](https://github.com/techrote/SDR8266/commit/df9189d) passes 82 local tests and the hosted Windows / four-image ESP8266 workflow ([run 46141397286](https://github.com/techrote/SDR8266/actions/runs/46141397286)). See the [implementation handover](docs/INITIAL-IMPLEMENTATION.md), [ESP8266 DSP cost report](docs/COMPUTE-PHYSICAL-TEST.md), [RX physical replication](docs/RX-PHYSICAL-TEST.md) and [TX physical report](docs/TX-PHYSICAL-TEST.md).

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
| [#5](https://github.com/techrote/SDR8266/issues/5) | TX: offline feasibility, interlocks, fixed toneburst and bounded relative detection | P1 |
| [#6](https://github.com/techrote/SDR8266/issues/6) | LINK: synthetic and controlled two-board experiments | P2 |
| [#7](https://github.com/techrote/SDR8266/issues/7) | WORKBENCH: Windows replay, finite capture, spectrum, waterfall and audio | P1 |
| [#8](https://github.com/techrote/SDR8266/issues/8) | COMPARE: evidence recovery and ESP32-family comparison | P2 |

## Scope

- Receive-oriented research into experimental internal RF acquisition; distinguish narrowband effective I/Q from the internal ADC and from packet-based Wi-Fi.
- Offline waveform generation, DSP, modulation/demodulation and original audio reconstruction.
- Windows capture/replay and useful visual/audio tools; ESP8266 has no native USB Audio Class interface.
- Separately gated research into custom native-radio TX and half-duplex two-board links. Do not equate a successful decode with RF compliance or continuous operation.

The owner has authorized receive capture and custom transmission restricted to low-power operation in the 2.4 GHz ISM band. The current Board B TX specimen is radio-off at boot and emits only after explicit arm and start commands. Its fixed four-pulse pattern has a 100 ms SDK timer callback plus loop timeout; neither is described as a hard independent hardware timer. The host checks gate, PBUS, manual-mode and Wi-Fi shutdown readbacks. The ROM TX-clock state has no readback, and the codes are undocumented; no RF power, spectrum, EIRP or compliance measurement is available. The [physical test report](docs/TX-PHYSICAL-TEST.md) records the relative peer contrast, active-gate shutdown evidence and their limits. Receive experiments use owner-controlled fixtures and do not decode third-party communications. Consult [Ofcom IR 2030](https://www.ofcom.org.uk/siteassets/resources/documents/spectrum/interface-requirements/ir-2030.pdf) for the current UK interface requirements.

## Run the initial implementation

Create the pinned Python environment and install `requirements.txt`, then run `python tools/sdr8266.py workbench` for ESP8266 replay, DSP and finite receiver capture. The measured Board A IQ_EST capture is available under `evidence/physical/rx`; the [workbench capture procedure](docs/RX-PHYSICAL-TEST.md) records the owner-controlled fixture requirements. Both boards have also run `python tools/sdr8266.py compute-bench --board A --port COM21` on foundation diagnostic 0.1.3; see the [on-target method and physical receipts](docs/COMPUTE-PHYSICAL-TEST.md) before using the temporarily installed diagnostic. For GUI capture, start `python tools/sdr8266.py ap-fixture --board B --port COM24 --action session --session-ms 24000` in a separate terminal, wait for `AP_STARTED`, then attest in the dialog; the CLI holds the source UART open and the GUI opens only the receiver port. `python tools/sdr8266.py ap-fixture --board B --port COM24 --action timeout` measures the firmware's 30-second source shutdown. The optional `import-s3-i8` path belongs to the cross-project comparison documented in [COMPARATIVE-INVESTIGATION.md](docs/COMPARATIVE-INVESTIGATION.md). Use `python tools/qualify_dsp.py` to regenerate synthetic CF32/WAV fixtures and a DSP receipt, or `python -m unittest discover -v` for native host checks. Firmware builds are pinned in `specimens/foundation`, `specimens/rx`, `specimens/ap-fixture`, and `specimens/tx`; install `requirements-build.txt` for the pinned PlatformIO and esptool frontends. See the handover before flashing or issuing any receiver command. `rx-fixture-capture` runs one bounded owned-source capture. `tx-toneburst-test` in [TX physical test](docs/TX-PHYSICAL-TEST.md) runs the fixed custom tone with radio-off and shutdown checks; aliases and ports identify the source and receiver, and the roles can be reversed after both boards are verified. It operates the radios and must only be used in the owner-authorized low-power 2.4 GHz ISM test context.

## Related work

- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR)
- [USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3)
- [Diviner empirical characterisation](https://github.com/techrote/cyd-diviner/pull/7)

Read-only references. Preserve independent experiments and exact evidence. No mandatory common platform. No repository-wide license is asserted here; verify rights before importing upstream code or data.
