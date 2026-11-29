# SDR8266

Experimental narrowband software-defined radio research on two owner-supplied ESP8266 development boards, using their onboard RF paths and ordinary USB-to-UART connections. Initial development requires no soldering or additional wiring.

**Status: foundation merged in [PR #9](https://github.com/techrote/SDR8266/pull/9); current receive/transmit characterization is Draft/HOLD in [PR #16](https://github.com/techrote/SDR8266/pull/16).** The latest probes identify Board A / COM21 as ESP8266EX RX IQ_EST 0.1.10 and Board B / COM24 as ESP8266EX fixed TX 0.1.13; both have 4 MiB flash and report radio off. RX PLL +8 moved the bounded toneburst's active peaks to +83.7–282.6 Hz and retained 19.354× minimum-active / maximum-baseline I/Q contrast. At `k=12`, the fixed-gain `11001100` pilot passed the sparse E4 pattern detector in 3/3 pairs; `10101010` passed 2/3. Complex-I/Q magnitude detection remained 0/3 for both patterns, and the phase-invariant vector detector remains exploratory: its seeded controls produced false pattern hits in 0.8–5.0% of three negative fixture classes. Runtime AGC did not repeat the E4 result. These tests use the ESP8266 boards only and establish relative estimator behavior, not calibrated RF measurements or payload reception. Sensitivity, selectivity, power, spectrum, compliance and CRC-valid physical payload recovery remain unqualified. See the [RX +8 physical report](docs/TX-PHYSICAL-TEST.md), [synthetic vector screen](evidence/offline/pilot-vector-null-screen-seed8266-500trials.json), [Board A status](evidence/physical/rx/board-a-next-gate-status-20261129T0052Z.json), [Board B status](evidence/physical/tx/board-b-next-gate-status-20261129T0052Z.json), [fixed-gain `11001100` receipt](evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-k12-20261129T002228Z.pilot-link.json), [AGC comparison](evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-agc-k12-20261129T002457Z.pilot-link.json), [toneburst comparison](evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), [PLL offset screen](docs/TX-PHYSICAL-TEST.md#bounded-fractional-pll-offset-screen--2026-11-28), [implementation handover](docs/INITIAL-IMPLEMENTATION.md), and [DSP cost report](docs/COMPUTE-PHYSICAL-TEST.md).

An earlier physical screen visited receiver channels 1–13 in forward/reverse balanced order against Board B's fixed 2412 MHz tone. All 52 captures and 26 source-stop checks passed. Conservative IQ_EST response was 27.549× on source channel 1 and 4.081× on the strongest off-channel stratum (channel 5); channel-to-channel results varied, so receiver selectivity remains INCONCLUSIVE. No calibrated power or spectrum measurement is available. The [raw captures, checksums and analysis](docs/TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen) are retained; both radios are off afterward.

A focused, reverse-balanced repeat of channels 1, 5 and 11 used four active/off pairs per channel. Relative IQ_EST ratios were 14.813×, 2.925× and 1.295×; channel 5's response repeated, while channel 11 remained inconclusive under the conservative 2× screen. Receiver selectivity remains INCONCLUSIVE. The [report and preflight-tested runner](docs/TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11) and [analysis receipts](docs/EVIDENCE.md) include the retained data and limitations.

The BPSK decoder now refines CFO over the full CRC-valid frame: the canonical synthetic 0.4 Hz offset estimates 0.4011 Hz, and the 360 Hz fixture estimates 359.9992 Hz. A six-frame synthetic campaign now exercises positive/negative CFO, phase and timing offsets, a whole-frame erasure and a CRC-detected symbol corruption; it reports sequence gaps, CRC outcomes, conditional BER denominators, unavailable bits, synthetic-slot goodput and host decode time. This qualifies offline accounting only: physical OOK experiments have been attempted, with no CRC-valid payload recovered; the physical framed-link gate remains INCONCLUSIVE. Run it with `python tools/qualify_link_campaign.py`; the [campaign receipt](evidence/offline/link-campaign.json), [CF32 captures and replay reports](research/fixtures/link-campaign) retain the evidence. The workbench also rejects dataset replacement during finite capture and discards delayed identity responses after Clear ID or a COM-port change. See the [host qualification workflow](.github/workflows/qualification.yml).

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

Create the pinned Python environment and install `requirements.txt`, then run `python tools/sdr8266.py workbench` for ESP8266 replay, DSP and finite receiver capture. The receiver CLI accepts `--gain-profile agc` or `--gain-profile sp8esa-rf0-vga0`; firmware identity and `RX_PREPARED` readback must confirm the requested mode. `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/run_rx_gain_profile_screen.ps1 -PreflightOnly` checks the current Board A / Board B identities and radio-off states without RF. Running the script without `-PreflightOnly` starts four bounded owner-authorized OOK trials on 2.4 GHz channel 1 to reproduce the balanced AGC/fixed screen. The measured Board A IQ_EST captures are available under `evidence/physical/rx`; the [RX physical report](docs/RX-PHYSICAL-TEST.md) describes the owned-source procedure and limitations. Both boards have also run `python tools/sdr8266.py compute-bench --board A --port COM21` on foundation diagnostic 0.1.3; see the [on-target method and physical receipts](docs/COMPUTE-PHYSICAL-TEST.md). For GUI capture, start `python tools/sdr8266.py ap-fixture --board B --port COM24 --action session --session-ms 24000` in a separate terminal, wait for `AP_STARTED`, then attest in the dialog; the CLI holds the source UART open and the GUI opens only the receiver port. The optional `import-s3-i8` path belongs to the cross-project comparison documented in [COMPARATIVE-INVESTIGATION.md](docs/COMPARATIVE-INVESTIGATION.md). Use `python tools/qualify_dsp.py` to regenerate synthetic CF32/WAV fixtures and a DSP receipt, or `python -m unittest discover -v` for native host checks. Firmware builds are pinned in `specimens/foundation`, `specimens/rx`, `specimens/ap-fixture`, and `specimens/tx`; install `requirements-build.txt` for PlatformIO and esptool. `tx-toneburst-test` supports separate `--rx-pll-offset-units` and `--tx-pll-offset-units` settings within ±12; keep one side at zero when attributing a shift. Reproduce the paired offset summary from saved data with `python tools/analyze_pll_offset_screen.py --manifest evidence/physical/tx/pll-offset-foundation-archive.json`; the [TX physical report](docs/TX-PHYSICAL-TEST.md#bounded-fractional-pll-offset-screen--2026-11-28) documents the commands and measurement limits. These procedures operate the radios and remain restricted to the owner-authorized low-power 2.4 GHz ISM test context.

## Synthetic BPSK capture and replay

`link --capture` writes the seeded channel output as a reusable CF32 I/Q record. `link-replay` decodes one recorded frame, verifies its CRC and optional expected payload/sequence, reports the CFO estimate and sample offset, and separates frame errors from payload BER. BER is conditional on CRC-valid decoded bits; a missing or CRC-failed frame is counted as a frame error with unavailable payload bits, not fabricated bit errors. This is offline computation and does not enable a board radio. For a deterministic short-frame/CFO/timing case:

```powershell
$prefix = "evidence/offline/bpsk-replay-$([DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ'))"
$payload = "d39100000000"
python tools/sdr8266.py link --payload-hex $payload --sequence 8266 `
  --sample-rate 24000 --sps 6 --snr 50 --cfo 360 --phase 2.5 `
  --timing-offset 5 --seed 8266 --capture "$prefix.cf32" `
  --output "$prefix.simulation.json"
python tools/sdr8266.py link-replay "$prefix.cf32" --sps 6 `
  --expected-payload-hex $payload --expected-sequence 8266 `
  --max-cfo-cycles-per-symbol 0.25 --output "$prefix.replay.json"
```

The CRC-valid full-frame refinement recovers sample offset 5, estimates 359.9992 Hz for the 360 Hz injected offset, validates CRC and matches all 48 expected bits. The [refined CF32 capture](evidence/offline/bpsk-fullframe-cfo-20261128T1325Z.cf32), [simulation receipt](evidence/offline/bpsk-fullframe-cfo-20261128T1325Z.simulation.json) and [replay receipt](evidence/offline/bpsk-fullframe-cfo-20261128T1325Z.replay.json) are retained. The estimate uses synthetic samples and nominal sample-rate metadata; it is not an RF frequency measurement. Physical OOK frame experiments have been run without CRC-valid payload recovery; physical BPSK communication has not been demonstrated.

## Offline DSP impairment qualification

The independent DSP qualification covers 23 gated AM, NFM, USB, LSB and CW cases with analytic input oracles, noise, known frequency offset, quantization and DC/IQ disturbance. All 23 pass their correlation and gain-fitted SNR thresholds. Clipping, a phase jump and a zero-filled gap remain measurement-only; the report also preserves the failure of whole-record mean subtraction on zero-IF AM/NFM. Run tools/qualify_dsp_impairments.py and read the [DSP report](docs/DSP-QUALIFICATION.md) and [machine receipt](evidence/dsp/impairment-qualification.json). This is host synthetic evidence with no RF or hardware use.

## Related work

- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR)
- [USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3)
- [Diviner empirical characterisation](https://github.com/techrote/cyd-diviner/pull/7)

Read-only references. Preserve independent experiments and exact evidence. No mandatory common platform. No repository-wide license is asserted here; verify rights before importing upstream code or data.
