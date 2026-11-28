# Bounded native test-tone physical experiment

**Mission:** `SDR8266-TX-001` (#5)
**Disposition:** PASS for relative estimator-RMS contrast and for the firmware-observed active gate-stop check; INCONCLUSIVE for calibrated RF output or compliance.
**Runs:** 2026-11-28 06:24:19–06:41:32 UTC
**Source specimens:** `sdr8266-tx-toneburst` 0.1.0 (contrast run) and 0.1.1 (active-stop run), Board B
**Receiver specimen:** `sdr8266-rx-iqest` 0.1.1, Board A

## Fixed test configuration

The Board B specimen starts with the radio off. A host must verify the firmware and idle state, explicitly arm the fixed profile, then send `TX START`. There are no user-settable frequency, tone, amplitude, modulation or payload fields. The test profile is:

- Channel 1, 2412 MHz, within the owner-authorized 2.4 GHz ISM band.
- One fixed internal test tone (`tone_code=0`).
- ASK code 63 and APWR input code 0; these are undocumented controls, not a calibrated or monotonic power scale.
- Four 10 ms tone gates separated by three 10 ms gaps, with a 100 ms ESP8266 SDK timer callback that clears the tone-gate register. This callback is not a separately verified hardware timer and does not prove a hard deadline if interrupts/system work are blocked.
- A five-second arm expiry, operator stop and emergency-stop command. On completion, timeout or stop, the firmware clears and reads back the tone gate, requests TX-clock disable, performs PBUS teardown commands, checks manual mode and Wi-Fi mode, and reports whether those firmware shutdown checks passed. The ROM TX-clock state has no readback.
- Reset starts with the tone gate cleared, a TX-clock disable call issued, and Wi-Fi mode checked as off.

The owner authorized low-power custom operation in the 2.4 GHz ISM band. This prototype has no calibrated RF-power control or measurement, so this result cannot independently verify a numerical output-power limit. The reported ASK/APWR codes must not be described as dBm, EIRP or proof of “low power.” The firmware is fixed-frequency, short-duration and fail-closed, but regulatory suitability remains unqualified.

## Physical method and results

For each of three repetitions, the 0.1.0 host controller first verified Board B was radio off and captured 4,096 IQ_EST outputs on Board A with channel 1, `k=10` (1,024 raw ADC samples per estimator result). It then prepared Board A for receive before explicitly arming and starting Board B. The receiver capture covered 119.7 ms; the tone pattern ended earlier. The host sent `TX ESTOP` after capture. The v0.1.0 firmware returned `previous_active=0`; this run did not demonstrate an emergency stop during an active gate and had no gate/PBUS readback receipt.

The fixed test tone produced a repeatable increase in estimator magnitude relative to the matched Board A radio-off baselines:

| Metric | Measured result |
|---|---:|
| Baseline captures | 3 × 4,096 estimator results |
| Active captures | 3 × 4,096 estimator results |
| Valid frames per capture | 64/64 for all six captures |
| CRC errors / sequence gaps | 0 / 0 for all six captures |
| Maximum baseline complex RMS | 0.00471685 relative units |
| Minimum active complex RMS | 0.09250575 relative units |
| Minimum active / maximum baseline | 19.6118× |
| Relative contrast | 25.8503 dB |
| Firmware-reported stop after scheduled pattern / final radio-off | 3/3 v0.1.0 active runs |
| Comparison result | PASS for relative estimator-RMS contrast |

The comparison receipt and the six raw framed streams, CF32 samples and sidecars are in [`evidence/physical/tx`](../evidence/physical/tx/). The comparison uses uncalibrated estimator RMS. Baselines were collected before active runs, not interleaved, and receiver gain/AGC or unrelated channel changes were not independently excluded. This is repeatable relative contrast under the recorded setup, not a tone classifier or source-isolated measurement.

At 2026-11-28 06:41:32 UTC, the separate v0.1.1 `tx-active-estop` run sent fixed `TX START` and `TX ESTOP` back-to-back in one serial write. The target reported `previous_active=1` and `previous_gate_active=1` when handling stop, then passed gate-off readback, PBUS teardown completion, manual-mode readback and Wi-Fi mode-off readback. Final `INFO` also reported radio off. This is PASS for firmware-observed active gate shutdown checks. The ROM TX-clock state has no readback, so this is not an external RF-off measurement.

## Software and build identity

- Source: [`specimens/tx`](../specimens/tx), [`python/sdr8266/txcontrol.py`](../python/sdr8266/txcontrol.py), and [`tools/sdr8266.py`](../tools/sdr8266.py).
- TX 0.1.0 contrast-test image: 276,432 bytes; SHA-256 `599DCB20C4E543D4454888FA4EBDB4862E92AD9C67F7E9129627546043AB55EF`; see the [build receipt](../evidence/build/tx-toneburst-0.1.0.json).
- Current TX 0.1.1 image: 278,048 bytes; SHA-256 `C958AE81D2EE328EFA504288573A59FC5610B483F02B0BC0F655737C4167A092`; see the [build receipt](../evidence/build/tx-toneburst-0.1.1.json).
- RX image: 280,128 bytes; SHA-256 `5541DC6652A77E18B77596EC6CFD0FAD847BDCC6A17E37097A14E02B4FE2AE5F`; see the [build receipt](../evidence/build/rx-iqest-0.1.1.json).
- Both images were written with esptool verification. Board B currently boots TX firmware 0.1.1; Board A boots RX firmware 0.1.1. Their current firmware-off checks passed after the active-stop run.
- The method reconstructs only the bounded internal test-tone path reported by [SP8ESA at pinned commit `a5bc0f3`](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e), which credits [kaboom748/esp8266_WLAN_PHY at pinned commit `33fd145`](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f). Upstream code and binaries were not imported.

The first 0.1.1 read-only status probe at 06:38:17 returned FAIL and did not issue ARM or START: the controller treated a false `WiFi.forceSleepBegin()` return as a failed radio-off state even though the firmware reported Wi-Fi mode off and the tone gate clear. This failure receipt is retained. Firmware 0.1.1 was corrected to use the direct Wi-Fi mode readback for that state check while recording the force-sleep return separately; subsequent status and active-stop checks passed.

The relevant current UK reference is [Ofcom IR 2030, published 23 October 2026](https://www.ofcom.org.uk/siteassets/resources/documents/spectrum/interface-requirements/ir-2030.pdf). It sets conditions by device category and emission type; this experiment has not established a suitable classification or demonstrated conformity. Owner authorization and operation inside the 2.4 GHz band are not a spectrum-compliance measurement.

## Next steps

1. Preserve this fixed tone specimen and its evidence as a bounded capability demonstration.
2. Continue Issue #3 by replicating the receive measurement on Board B with the owned, payload-free AP fixture, then compare cadence and radio-off baseline across boards.
3. Continue Issue #7 by integrating this real capture format into the replay workbench and improve explicit estimator-unit/gap display. Live, continuous RX remains separate work.
4. Do not expand the transmitter to arbitrary waveforms or data payloads until an independent method can bound RF output and spectral behavior. Continue offline modulation and link work meanwhile.

## Physical run command

The command below performs three radio-on custom-tone runs on the explicitly named owner-controlled boards. It is fixed to Board B at 2412 MHz and Board A as receiver; every start is preceded by receiver preparation. Use it only in the owner-authorized 2.4 GHz ISM context:

```powershell
python tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3
```

The single-run active-stop qualification is:

```powershell
python tools/sdr8266.py tx-active-estop --board B --port COM24
```

It queues ESTOP immediately behind the same fixed START, and confirms the firmware observed an active gate before shutdown. `tx-fixture --action status` is read-only. `--action estop` can only stop; it has no start path.
