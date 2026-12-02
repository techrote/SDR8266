# Bounded native test-tone physical experiment

**Mission:** `SDR8266-TX-001` (#5)
**Current disposition (2026-12-01 13:33 UTC):** Board B's bounded TX 0.1.21 source completed eight explicitly started 30 ms windows for the matched A/C screen. All source-state/stop gates passed; Board B was restored to its exact TX 0.1.18 application image, and all A/B/C radios ended off. Both receivers passed the fixed q screen, which establishes only relative code-domain response under the frozen settings. No absolute RF output, carrier accuracy, spectrum, EIRP or compliance result follows. See the [TX022 result](../research/tx022-matched-receivers-results-20261201.md).

**Historical TX 0.1.16 disposition (2026-11-29 16:14 UTC):** Board B TX 0.1.16 retains the bounded fixed ASK-frame result through the separate E4 path. In the direct low-IF comparison, Board A RX 0.1.16 measured 7.70× minimum active/max-source-off complex-I/Q RMS at D=15 across the short-window screen; no frame decoded and the tone was not independently classified. The peer response is not a calibrated transmitter or receiver measurement. RF power, carrier accuracy, spectrum, EIRP and compliance remain NOT-RUN.
**Runs:** 2026-11-28 06:24–2026-11-29 16:14 UTC
**Source specimens:** `sdr8266-tx-toneburst` 0.1.0–0.1.1 and `sdr8266-tx-fixed-2412` 0.1.2–0.1.16, Board B
**Receiver specimens:** `sdr8266-rx-iqest` 0.1.1–0.1.16, Boards A and B

## Fixed test configuration

The Board B specimen starts with the radio off. A host must verify the firmware and idle state, explicitly arm the fixed profile, then send `TX START`. There are no user-settable frequency, tone, amplitude, modulation or payload fields. The test profile is:

- Channel 1, 2412 MHz, within the owner-authorized 2.4 GHz ISM band.
- One fixed internal test tone (`tone_code=0`).
- Current TX 0.1.12 setup uses APWR input code 32 and ASK code 63; the fixed pilot switches between ASK codes 32 and 63 while holding the tone gate on. TX 0.1.12 supports only the reviewed `10101010` and `11001100` eight-symbol sequences. These are raw controls, not calibrated RF power.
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

## Additional single-run physical check

At 2026-11-28 08:30:31 UTC, Board A / COM21 was reidentified as RX IQ_EST 0.1.1 and Board B / COM24 as TX toneburst 0.1.1; both reported radio off before the run. One owner-authorized, fixed channel-1 / 2412 MHz toneburst was exercised. The receiver recorded one 4,096-result radio-off baseline and one active capture at `k=10`; each delivered 64/64 valid frames with zero CRC errors, sequence gaps or estimated drops.

| Measurement | Single-run result |
|---|---:|
| Baseline estimator complex RMS | 0.004885735 relative units |
| Active estimator complex RMS | 0.092618240 relative units |
| Active / baseline ratio | 18.9569× (25.5553 dB relative) |
| Capture integrity | PASS for both 64-frame captures |
| Source shutdown | Firmware gate, PBUS, manual-mode and Wi-Fi readbacks passed |

The [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T083031Z.comparison.json), [baseline capture](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T083031Z-baseline-01.capture.json), and [active capture](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T083031Z-active-01.capture.json) retain this run. The baseline preceded the active capture and was not interleaved; receiver gain/AGC changes and unrelated channel conditions were not independently excluded. This is a one-run relative IQ_EST contrast, not a repeated distribution, RF power reading, spectral measurement, tone classification or compliance result.

The receiver capture lasted about 119.7 ms while the firmware's SDK timer gate deadline is 100 ms. The post-capture ESTOP response therefore reported `previous_active=0` and `previous_gate_active=0`; this run did not exercise an active-gate stop. The separate [0.1.1 active-gate ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T064132Z.json) remains the active-stop evidence. The post-run [Board A RX status receipt](../evidence/physical/tx/board-a-rx-status-after-toneburst-20261128T083412Z.json) and [Board B TX status receipt](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T083100Z.json) report their assigned firmware and radio off.

## Three-cycle non-interleaved repeatability run

At 2026-11-28 08:35:22 UTC, the corrected host controller repeated the fixed test three times on Board A / COM21 (RX 0.1.1) and Board B / COM24 (TX 0.1.1). It collected three radio-off baselines followed by three active captures; the order was not interleaved. Every 4,096-result `k=10` capture delivered 64/64 valid frames with zero CRC errors, gaps or estimated drops.

| Measurement | Three-cycle result |
|---|---:|
| Baseline estimator RMS | 0.007955989, 0.005031591, 0.004867878 relative units |
| Active estimator RMS | 0.091700348, 0.092566088, 0.092811044 relative units |
| Minimum active / maximum baseline | 11.526× (21.2335 dB relative) |
| Capture integrity | PASS for all six captures |
| Source shutdown | PASS for 3/3 firmware readback sequences |

The [three-cycle comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T083522Z.comparison.json) links all six capture receipts and records the corrected repeat count. The result supports repeated relative IQ_EST response under these settings. Baselines were collected first, not interleaved, so receiver gain/AGC changes and unrelated channel conditions remain possible explanations for some baseline variation. The strongest baseline was still 11.526× below the weakest active RMS. No calibrated RF output, independent tone classification, spectrum, occupied bandwidth or compliance result was measured.

Each receiver window lasted 119.7 ms, while the tone gate has a 100 ms SDK timer deadline. All three post-capture ESTOP responses therefore reported `previous_active=0` and `previous_gate_active=0`; this run did not test stopping an active gate. The separate [active-gate ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T064132Z.json) remains the relevant check. Post-run Board A and Board B status receipts are [here](../evidence/physical/tx/board-a-rx-status-after-toneburst-20261128T083641Z.json) and [here](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T083632Z.json); both report their assigned firmware and radio off.

## Interleaved three-cycle replication

At 2026-11-28 08:42:36 UTC, the host controller was changed to take one radio-off baseline immediately before each paired active capture. Board A / COM21 ran RX IQ_EST 0.1.1; Board B / COM24 ran TX toneburst 0.1.1. The fixed profile remained channel 1 / 2412 MHz, within the owner-authorized 2.4 GHz ISM scope. All six 4,096-result `k=10` captures passed with 64/64 valid frames and zero CRC errors, gaps or estimated drops.

| Pair | Radio-off baseline RMS | Active RMS | Active / baseline |
|---:|---:|---:|---:|
| 1 | 0.004919099 | 0.092089989 | 18.721× |
| 2 | 0.004361868 | 0.096098424 | 22.031× |
| 3 | 0.004067357 | 0.096372137 | 23.694× |

The minimum paired ratio and the stricter minimum-active / maximum-baseline ratio were both 18.721× (25.4465 dB relative). Source gate/PBUS/manual-mode/Wi-Fi readbacks passed for all three stops. The current host controller also refuses to start the next pair if any prior stop readback fails; a mocked regression test covers that path. The [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T084236Z.comparison.json) records the pair order and pairwise ratios and links all raw `.s26wire` and `.cf32` captures. Post-run [Board A](../evidence/physical/tx/board-a-rx-status-after-toneburst-20261128T084320Z.json) and [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T084320Z.json) status receipts report their assigned firmware and radio off.

The baseline/active order was interleaved, which reduces sensitivity to slow drift compared with the earlier block-ordered runs. It does not exclude receiver AGC/gain changes, channel variation or other causes; Board A remains a relative estimator receiver, not a spectrum analyzer. No calibrated RF power, tone classification, spectrum, occupied bandwidth or compliance result is claimed. Each receiver window was about 119.706 ms, longer than the transmitter's 100 ms SDK timer gate. Post-capture ESTOP therefore did not exercise an active gate; the separate active-gate ESTOP receipt remains the only active-stop test.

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
2. Continue Issue #3 with longer controlled receiver characterization and independent RF instrumentation if available; the channel-response screen below did not qualify signal-specific response.
3. Continue Issue #7 with receive-side replay and measurement display. Continuous I/Q streaming remains a separate measured gate.
4. Keep further physical TX trials within the owner-authorized low-power 2.4 GHz ISM scope and the fixed bounded profile until RF power and spectral behavior can be measured independently. Continue offline modulation and link work meanwhile.

## Physical run command

The command below performs three radio-on custom-tone runs on the explicitly named owner-controlled boards. It is fixed to Board B at 2412 MHz and Board A as receiver; every start is preceded by receiver preparation. Use it only in the owner-authorized 2.4 GHz ISM context:

```powershell
python tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3
```

For an independent role-reversed receiver measurement, install the same validated TX 0.1.1 image on Board A and RX 0.1.4 on Board B, reidentify both boards, and use this command. The controller verifies the TX specimen on the source port and the RX protocol on the receiver before capture; board aliases and serial ports must be distinct. The fixed profile and all fail-closed stop checks are unchanged:

```powershell
python tools/sdr8266.py tx-toneburst-test --board B --port COM24 --source-board A --source-port COM21 --repeats 3
```

The single-run active-stop qualification is:

```powershell
python tools/sdr8266.py tx-active-estop --board B --port COM24
```

It queues ESTOP immediately behind the same fixed START, and confirms the firmware observed an active gate before shutdown. `tx-fixture --action status` is read-only. `--action estop` can only stop; it has no start path.

## RX 0.1.3 / TX 0.1.1 interleaved toneburst repeat

At 2026-11-28 09:40 UTC, the host ran three baseline/active pairs on Board A / COM21 (RX IQ_EST 0.1.3) and Board B / COM24 (TX toneburst 0.1.1). The profile remained fixed at channel 1 / 2412 MHz in the owner-authorized 2.4 GHz ISM band. Each receiver block contained 4,096 IQ_EST results at `k=10`. Every one of the six captures passed with 64/64 valid frames, zero CRC errors and zero sequence gaps; the three explicit source-stop checks passed.

| Pair | Relative IQ_EST RMS active / baseline |
|---:|---:|
| 1 | 21.027× |
| 2 | 19.840× |
| 3 | 19.705× |

The [comparison receipt](../evidence/physical/tx/board-a-rx-v013-board-b-fixed-tone-ch1-20261128T0940Z.comparison.json) reports a 19.702× minimum active / maximum baseline ratio (25.890 dB relative), with active RMS minimum 0.0900593 and baseline RMS maximum 0.00457100 in dimensionless estimator units. All capture paths were unique and hashed after a host output naming fix. A preceding run using the dotted firmware-version prefix is retained as **INCONCLUSIVE** under [`attempts/20261128T093508Z-prefix-collision`](../evidence/physical/tx/attempts/20261128T093508Z-prefix-collision/); its six logical references aliased to one output stem, so it is excluded from the qualified comparison.

The new run supports repeatable relative response under this fixed configuration. The Board A IQ_EST device is not a calibrated spectrum analyzer; ASK/APWR are undocumented controls and do not quantify output power. The tone signature was not independently classified, and no absolute RF power, spectrum, occupied bandwidth, EIRP, or compliance measurement was made. Receiver gain/AGC and unrelated channel changes were not independently excluded. Because each receiver capture outlasted the 100 ms SDK gate deadline, the post-capture ESTOP responses did not observe an active gate; the separate [active-gate ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T064132Z.json) remains the active-stop evidence. After the test, Board A RX 0.1.3 and Board B TX 0.1.1 both reported radio off: [Board A](../evidence/physical/rx/board-a-after-fixed-toneburst-20261128T0941Z.json), [Board B](../evidence/physical/tx/board-b-after-fixed-toneburst-20261128T0941Z.json).

### Post-hoc envelope timing check

The three accepted active captures and their three paired radio-off baselines were subsequently analyzed in non-overlapping 1 ms IQ_EST RMS windows. One shared threshold was set to three times the pooled baseline 99th percentile: 0.02381 dimensionless estimator units. None of the 372 baseline windows crossed it. Each active capture produced exactly one contiguous above-threshold segment from the start of the record through 67 ms; the expected four 10 ms segments separated by 10 ms gaps were not resolved.

This is **INCONCLUSIVE** for physical RF gate timing. The captures show an elevated peer estimator response for roughly the commanded 70 ms pattern duration, but the IQ_EST estimator/AGC time response has not been characterized independently, and a register readback only proves the software-visible register bit. Do not describe the radiated signal as a physically verified four-pulse waveform. The reproducible [envelope receipt](../evidence/physical/tx/board-a-rx-v013-board-b-fixed-tone-ch1-20261128T0940Z-envelope.json) records inputs, hashes, threshold, and per-run segments; [the host analyzer](../tools/analyze_tx_envelope.py) and unit tests can replay the derivation.

### Active-gate ESTOP follow-up

At 2026-11-28 10:05 UTC, Board B / COM24 ran the fixed channel-1 / 2412 MHz `START` immediately followed by `ESTOP`. The firmware reported that it had entered TX and observed the tone gate asserted when stop handling began (`previous_active=1`, `previous_gate_active=1`). Gate-off readback, PBUS teardown, manual-mode readback and Wi-Fi-off readback all passed. A separate read-only status probe at 10:05:56 UTC again reported radio off and shutdown checks passing. See the [follow-up active-gate receipt](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) and [post-ESTOP status receipt](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json).

This is a second firmware-observed active-gate stop success (2/2 across the two recorded runs); it does not measure emitted RF power or prove physical RF blanking. The ROM TX-clock state remains unreadable, and the earlier IQ_EST envelope analysis still leaves physical 4 × 10 ms timing inconclusive.

## RX 0.1.4 E4-assisted toneburst repeat

At 2026-11-28 10:48 UTC, the fixed comparison was repeated with Board A / COM21 on RX IQ_EST 0.1.4 and Board B / COM24 on TX toneburst 0.1.1. The transmitter remained on the fixed channel-1 / 2,412 MHz profile, four 10 ms gated bursts with 10 ms gaps, ASK input code 63 and APWR input code 0. These are firmware codes, not calibrated output-power settings. The operation stayed within the owner-authorized 2.4 GHz ISM scope.

All three interleaved baseline/active pairs completed: six 4,096-result captures, 64/64 valid IQ frames and 64/64 valid E4 frames per capture, with zero CRC errors, sequence gaps or estimated drops. TX source-stop and firmware radio-off checks passed 3/3. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative); the pairwise minimum was 15.403×. This is a physical peer-estimator contrast, not calibrated signal detection or absolute RF output.

Each capture delivered 1,024 E4 values at a derived cadence of 8,364.701 readings/s. Their series were checked against both raw-data and metadata SHA-256 values. A reproducible [E4 envelope analysis](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.e4-envelope.json) pools 384 non-overlapping 1 ms baseline-window means. Its baseline p99 threshold was 620,128 raw units; the 3× conservative threshold was 1,860,384. At the baseline p99 threshold, each active trace contained one long segment of 65.0–66.9 ms; at 3× p99, none of the active windows crossed threshold. The segment therefore does not resolve four separate 10 ms gates and 10 ms gaps. E4 adds another relative trace but leaves physical burst timing **INCONCLUSIVE**. The register is undocumented and uncalibrated, so these codes are not energy, RSSI, amplitude or RF power.

| Pair | IQ_EST RMS active / baseline | E4 median active / baseline raw-u32 ratio |
|---:|---:|---:|
| 1 | 21.509× | 179.223× |
| 2 | 21.870× | 138.105× |
| 3 | 15.403× | 77.972× |

The [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.json) links every `.cf32`, `.e4u32`, wire stream and capture receipt; the separate [E4 analysis receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.e4-envelope.json) records thresholds, sidecar hashes and per-capture segments. The implementation is in [analyze_tx_e4_envelope.py](../tools/analyze_tx_e4_envelope.py). After the repeat, [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json) again reported RX 0.1.4 and radio off, and [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json) reported TX 0.1.1 with gate, PBUS, manual-mode and Wi-Fi shutdown checks passing.

Reproduce after identifying both boards and checking their idle status:

```powershell
python tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3
python tools/analyze_tx_e4_envelope.py evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.json
```

This fixed repeat does not replace the missing independent RF power/spectrum measurement, does not establish physical four-pulse timing, and does not demonstrate continuous transmission capability.

## Role-reversed RX replication — Board B receiver

At 2026-11-28 11:08 and 11:09 UTC, the same fixed profile was repeated with Board A / COM21 running TX toneburst 0.1.1 and Board B / COM24 running RX IQ_EST 0.1.4. No waveform or frequency parameter changed: the source remained channel 1 / 2,412 MHz with four 10 ms gates and 10 ms gaps, ASK input code 63 and APWR input code 0, within the authorized 2.4 GHz ISM scope.

Two separate three-pair interleaved comparisons produced 12 captures. Each capture contained 4,096 IQ results plus 1,024 paired raw E4 values; all IQ/E4 frames validated with zero CRC errors, sequence gaps or estimated drops. Board A's source-stop and shutdown readbacks passed 6/6. The relative IQ_EST contrasts were:

| Run | Pairwise active / baseline RMS | Minimum active / maximum baseline |
|---|---|---:|
| 11:08 UTC | 15.698×, 11.431×, 14.704× | 9.597× (19.642 dB) |
| 11:09 UTC | 12.684×, 10.902×, 13.705× | 10.750× (20.628 dB) |

This supports repeatable relative peer response on both RX specimens under the fixed setup: Board A previously measured 15.370× with TX on Board B; Board B now measured 9.597× and 10.750× with TX on Board A. It does not isolate receiver AGC/gain, calibrate sensitivity, independently classify the tone, or measure RF power.

The E4 timing result was not repeatable. In the first run, the pooled baseline p99 / 3× thresholds were 598,785 / 1,796,356 raw-window-mean codes. Long segments at p99 were 1, 4 and 1 across the three active captures; the single four-segment trace lasted 6.69, 11.48, 16.26 and 9.56 ms. The pooled active/baseline raw-median ratio was 126.89×. In the repeated run, thresholds were 704,012 / 2,112,035; all three active traces contained one 66.0–66.9 ms segment and the pooled median ratio was 17.85×. The sparse raw register trace therefore remains **INCONCLUSIVE** for the four 10 ms gates and gaps. Raw E4 is an undocumented, uncalibrated code, not energy, amplitude, RSSI or power.

Receipts: [11:08 comparison](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.json), [11:08 E4 analysis](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.e4-envelope.json), [11:09 comparison](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.json), [11:09 E4 analysis](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.e4-envelope.json). The checksummed capture/metadata/wire sidecars are in [the physical TX evidence directory](../evidence/physical/tx). Board A source and Board B receiver post-run states are [here](../evidence/physical/tx/board-a-after-role-reversal-toneburst-20261128T110859Z.json), [here](../evidence/physical/rx/board-b-after-role-reversal-toneburst-20261128T110859Z.json), [here](../evidence/physical/tx/board-a-after-role-reversal-toneburst-20261128T111028Z.json), and [here](../evidence/physical/rx/board-b-after-role-reversal-toneburst-20261128T111028Z.json).

The roles were then restored with the checksum-verified RX 0.1.4 and TX 0.1.1 images. Final read-only probes report Board A RX 0.1.4 radio off and Board B TX 0.1.1 radio off: [Board A](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). The prior versions and the source's fixed fail-closed gate path remain preserved.

The role-reversed controller and alias checks pass 79 pinned host tests; hosted Windows checks, all four ESP8266 firmware builds, image receipt validation and artifact upload passed on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854). This remains relative functional receiver evidence, not a compliance or spectrum result.

## Short receiver window inside the TX timer interval

The 4,096-result receive capture used by earlier toneburst runs lasted longer than the TX firmware's nominal 100 ms SDK gate deadline and could not be used to judge timing. The host controller now accepts a bounded `--samples` value from 64 to 4,096 while retaining 4,096 as its default. A 768-result pilot completed in 22.954 ms, as derived from the sparse E4 cadence, and confirmed relative contrast but was too short to span the commanded 70 ms pattern. The follow-up therefore used 2,560 results.

At 2026-11-28 11:24 UTC, Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran TX toneburst 0.1.1. Three interleaved radio-off/active pairs used the same fixed channel-1 / 2412 MHz toneburst profile in the authorized low-power 2.4 GHz ISM scope. The acquisition timebase measured 33,458.804 IQ_EST results/s and 8,364.701 E4 readings/s; each 2,560-result capture covered 76.512 ms. All six IQ/E4 captures passed framing with zero CRC errors, sequence gaps or estimated drops, and source stop/shutdown checks passed 3/3. The stop responses observed `previous_active=0` and `previous_gate_active=0` after the bounded pattern; this was not an active-gate ESTOP trial.

| Pair | Radio-off IQ_EST RMS | Active IQ_EST RMS | Active / baseline |
|---:|---:|---:|---:|
| 1 | 0.005298831 | 0.117465885 | 22.168× |
| 2 | 0.004206319 | 0.118412908 | 28.151× |
| 3 | 0.004621652 | 0.117103680 | 25.338× |

The conservative minimum-active / maximum-baseline ratio was 22.100× (26.888 dB relative); this remains an uncalibrated IQ_EST peer response, with AGC/gain and absolute signal level uncontrolled. The checksum-verified [E4 envelope analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope.json) used 1 ms windows over 240 pooled baseline windows. At the pooled baseline p99 threshold (792,493 raw window-mean units), each active capture produced one contiguous 65.992, 66.948 and 65.992 ms segment, beginning at capture time zero. At the additional 3× threshold, no active windows crossed. Although the measured capture spans the commanded 70 ms pattern, the E4 estimator still does not resolve its four individual 10 ms gates and gaps. Physical waveform timing therefore remains **INCONCLUSIVE**; the approximately matching duration is not independent RF waveform proof. The E4 register remains undocumented and uncalibrated.

The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.json) links all captures. Final radio-off checks passed: [Board A RX status](../evidence/physical/rx/board-a-after-toneburst-window-20261128T112543Z.json) and [Board B TX status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T112543Z.json). The shorter 768-result pilot and its separate [comparison](../evidence/physical/tx/board-a-rx014-board-b-toneburst-short-ch1-20261128T1125Z.comparison.json) / [E4 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-short-ch1-20261128T1125Z.comparison.e4-envelope.json) are retained as the acquisition-time sizing step.

Reproduce with the default pinned virtual environment and a fresh output prefix after verifying both devices and idle status:

```powershell
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 2560 --output evidence/physical/tx/<fresh-prefix>
.\.venv\Scripts\python.exe tools/analyze_tx_e4_envelope.py evidence/physical/tx/<fresh-prefix>.comparison.json
```

The 2,560-result capture is useful for observing the receiver estimator response within the nominal SDK interval; it does not prove that SDK timing is a hard RF deadline. No absolute RF power, spectrum, occupied bandwidth, EIRP or compliance measurement was made. Host qualification passes 80 tests, and the timed-capture implementation passed hosted Windows plus all four ESP8266 firmware builds on [run 46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).

## Receiver-tuning screen against the fixed 2412 MHz source

The host comparison now accepts `--channel` for the RX specimen while the low-power source remains fixed at channel 1 / 2412 MHz. On 2026-11-28, Board A / COM21 (RX IQ_EST 0.1.4) and Board B / COM24 (fixed TX toneburst 0.1.1) ran two sequential screens. Each used three interleaved radio-off/active pairs, 4,096 IQ_EST outputs, `k=10`, the same fixed four-pulse source, and verified firmware shutdown after each active capture. Channel 6 / 2437 MHz is 25 MHz above the channel-1 source.

| Receiver tune | Valid captures | Minimum active / maximum baseline IQ_EST RMS | E4 median raw-u32 active/off ratio | Relative IQ_EST contrast |
|---|---:|---:|---:|---:|
| Channel 1 / 2412 MHz | 6/6; zero CRC errors, gaps or estimated drops | 20.288× | 135.312× | 26.145 dB |
| Channel 6 / 2437 MHz | 6/6; zero CRC errors, gaps or estimated drops | 3.785× | 2.366× | 11.561 dB |

All six TX stops passed firmware shutdown checks. The conservative IQ_EST active/baseline ratio was 5.360× (14.584 dB) lower in the channel-6 screen, but channel 6 still showed a 3.785× estimator contrast. E4 median raw-code ratios showed the same direction, with no active channel-6 windows above the separate 3× pooled-baseline-p99 threshold. The screens were run sequentially rather than alternated by channel; receiver gain/AGC, environmental changes, and estimator response were not independently controlled. This is a **preliminary tuning-response observation**, not a qualified channel-selectivity or bandwidth measurement, and it does not identify the tone independently. E4 remains raw undocumented register data. No calibrated output power, spectrum, occupied bandwidth, EIRP, or compliance measurement was made.

The [channel-1 comparison](../evidence/physical/tx/board-a-rx014-board-b-toneburst-selectivity-ch1-20261128T1140Z.comparison.json) and [channel-6 comparison](../evidence/physical/tx/board-a-rx014-board-b-toneburst-selectivity-ch6-20261128T1141Z.comparison.json) link each capture, wire stream, I/Q data and E4 series. Their [channel-1 E4 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-selectivity-ch1-20261128T1140Z.comparison.e4-envelope.json) and [channel-6 E4 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-selectivity-ch6-20261128T1141Z.comparison.e4-envelope.json) retain thresholds and raw-series hashes. Final radio-off identity probes passed for [Board A](../evidence/physical/rx/board-a-after-selectivity-screen-20261128T1142Z.json) and [Board B](../evidence/physical/tx/board-b-after-selectivity-screen-20261128T1142Z.json).

The acquisition record lasts 76.512 ms in this source profile, and its sparse E4 stream has a derived cadence of 8,364.701 readings/s. To bound what the estimator can resolve, the E4 analyzer was rerun offline with a requested 0.25 ms window (rounded to two raw readings, 0.23910 ms actual) and a 0.12 ms window (one raw reading, 0.11955 ms actual). The one-reading analysis still found one approximately 66 ms segment per active capture; it did not reveal the four commanded 10 ms gates and gaps. A single high one-sample excursion also crossed the conservative threshold, while the other two active records did not. Physical gate timing therefore remains **INCONCLUSIVE**, including at the analyzer's finest available E4 sample resolution. The machine-readable derivations are [two-reading windows](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p25ms.json) and [one-reading windows](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p12ms.json). The analyzer labels the rounded sampling method and records actual window durations; it cannot create time resolution beyond the E4 stream.

Reproduce the receiver-tuning screen with a fresh prefix for each channel after verifying both device identities and radio-off state:

```powershell
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --channel 1 --samples 4096 --repeats 3 --output evidence/physical/tx/<channel-1-prefix>
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --channel 6 --samples 4096 --repeats 3 --output evidence/physical/tx/<channel-6-prefix>
```

Both radio-off probes passed after this screen. The paired data support continuing with an alternating-channel experiment and a better-characterized stimulus; they do not qualify receiver selectivity.

## Balanced receiver-channel continuation

To reduce channel-block ordering bias, six one-pair comparisons were acquired in the balanced order **1, 6, 6, 1, 1, 6**. Board A / COM21 remained RX IQ_EST 0.1.4; Board B / COM24 remained the fixed TX toneburst 0.1.1 source at channel 1 / 2412 MHz. Every comparison used 4,096 receiver results at `k=10`; each radio-off baseline was immediately followed by one bounded active source capture at the same receiver channel.

| Order | Receiver channel | Active / baseline IQ_EST RMS |
|---:|---:|---:|
| 1 | 1 / 2412 MHz | 19.331× |
| 2 | 6 / 2437 MHz | 2.810× |
| 3 | 6 / 2437 MHz | 2.733× |
| 4 | 1 / 2412 MHz | 20.169× |
| 5 | 1 / 2412 MHz | 12.329× |
| 6 | 6 / 2437 MHz | 2.233× |

All 12 IQ/E4 captures passed framing with zero CRC errors, sequence gaps or estimated drops; source stop/shutdown checks passed 6/6. The reproducible [stratified analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json) combines each channel's three separate comparisons without pooling baselines across different receiver tuning. Across the three screens per channel, minimum-active / maximum-baseline IQ_EST RMS was 12.303× on channel 1 (21.800 dB relative) and 1.993× on channel 6 (5.991 dB relative). The ratio of these conservative within-channel contrasts was 6.173× (15.810 dB relative). Each individual off-channel pair exceeded the controller's 2× threshold, but the pooled worst-case off-channel ratio falls just below it because one baseline was high relative to the weakest active record. This spread is retained rather than hidden.

The result is **PRELIMINARY_ON_CHANNEL_EXCESS** for the relative estimator response, while the pooled off-channel 2× screen and receiver-selectivity gate remain **INCONCLUSIVE**. The source tone is not independently classified; the estimator, gain/AGC response and RF path are uncalibrated. No absolute power, spectrum, sensitivity, bandwidth, EIRP or compliance result is claimed. Board A and Board B both passed radio-off identity/status probes after the sequence: [Board A](../evidence/physical/rx/board-a-after-alternating-channel-screen-20261128T1153Z.json), [Board B](../evidence/physical/tx/board-b-after-alternating-channel-screen-20261128T1153Z.json). Pre-test identity/idle receipts are retained alongside them.

The [six one-pair comparison receipts](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-01-ch1.comparison.json) ([2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-02-ch6.comparison.json), [3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-03-ch6.comparison.json), [4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-04-ch1.comparison.json), [5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-05-ch1.comparison.json), [6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-06-ch6.comparison.json)) preserve each channel setting, receiver data, raw E4 data and source-stop response. Recreate the derived stratification with:

```powershell
.\.venv\Scripts\python.exe tools/analyze_tx_channel_screen.py `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-01-ch1.comparison.json `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-02-ch6.comparison.json `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-03-ch6.comparison.json `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-04-ch1.comparison.json `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-05-ch1.comparison.json `
  evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z-06-ch6.comparison.json `
  --on-channel 1 --off-channel 6 `
  --output evidence/physical/tx/<fresh-analysis-receipt>.json
```

The new host analysis requires balanced receipt counts, identical fixed TX settings, complete capture integrity and verified shutdown for every active pair. It reports analysis-input PASS separately from its INCONCLUSIVE receiver-selectivity disposition.

## Balanced 50 MHz receiver-channel screen

The previous channel-6 comparison was repeated with a larger 50 MHz channel separation to probe the weak far-channel response. Board A / COM21 remained RX IQ_EST 0.1.4; Board B / COM24 remained the fixed channel-1 / 2412 MHz toneburst 0.1.1 source. Six one-pair comparisons used the balanced receiver order **1, 11, 11, 1, 1, 11**, each with 4,096 IQ_EST results at `k=10`, a radio-off baseline followed by one bounded source burst, and an explicit source shutdown check.

| Receiver channel | Pairwise active / baseline IQ_EST RMS | Conservative minimum-active / maximum-baseline |
|---|---|---:|
| 1 / 2412 MHz | 16.075×, 18.135×, 18.826× | 16.071× (24.121 dB relative) |
| 11 / 2462 MHz | 0.954×, 1.690×, 2.480× | 0.665× (−3.544 dB relative) |

All 12 IQ/E4 captures passed framing with zero CRC errors, sequence gaps or estimated drops; all six source shutdown checks passed. The conservative ratio of channel-1 to channel-11 response was 24.167× (27.665 dB relative). The disposition is **PRELIMINARY_ON_CHANNEL_EXCESS** for this uncalibrated estimator response and **INCONCLUSIVE** for receiver selectivity: the far-channel response varied across pairs and the pooled 2× screen did not pass. Estimator gain/AGC behavior, RF coupling and tone identity were not independently controlled. The IQ_EST codes are not calibrated RF power, voltage or sensitivity; no spectrum, bandwidth, EIRP or compliance measurement was made.

The checksum-verified 1 ms E4 envelope analysis found one 65.0–66.0 ms segment at the pooled baseline-p99 threshold in each of the three channel-1 active captures. No channel-11 active capture had a 5 ms-or-longer segment above that threshold. These sparse raw register codes still do not resolve the four programmed 10 ms gates and three intervening gaps, and they are not an external RF measurement. The [six E4 derivations](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1.comparison.e4-envelope.json) ([2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11.comparison.e4-envelope.json), [3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-03-ch11.comparison.e4-envelope.json), [4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-04-ch1.comparison.e4-envelope.json), [5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-05-ch1.comparison.e4-envelope.json), [6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-06-ch11.comparison.e4-envelope.json)) retain per-capture thresholds and segment details.

The [derived analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z.analysis.json) preserves the channel-stratified worst-case values and hashes of all six comparison receipts: [pair 1, channel 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1.comparison.json), [pair 2, channel 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11.comparison.json), [pair 3, channel 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-03-ch11.comparison.json), [pair 4, channel 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-04-ch1.comparison.json), [pair 5, channel 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-05-ch1.comparison.json), [pair 6, channel 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-06-ch11.comparison.json). Each comparison links its raw framed stream, CF32 samples, E4 series and capture metadata. Board A's pre-run and post-run probes report RX firmware and radio off ([before](../evidence/physical/rx/board-a-before-farchannel-screen-20261128T1206Z.json), [after](../evidence/physical/rx/board-a-after-farchannel-screen-20261128T1208Z.json)); Board B's pre-run and post-run probes report TX firmware, shutdown checks passing and radio off ([before](../evidence/physical/tx/board-b-before-far-channel-screen-20261128T1205Z.json), [after](../evidence/physical/tx/board-b-after-farchannel-screen-20261128T1208Z.json)).

The analyzer now accepts integrity-valid individual comparisons marked INCONCLUSIVE when their conservative contrast is below 2×, records that disposition, and aggregates the actual samples. It still rejects a capture-integrity failure, unverified source stop or inconsistent receipt metric. This is necessary to avoid dropping valid weak-response pairs from the channel summary.

To repeat, first reidentify both ESP8266 boards and verify radio-off status. Choose a new output stem so the earlier evidence is not overwritten. The current identities can be checked with:

```powershell
.\.venv\Scripts\python.exe tools/sdr8266.py rx-info --board A --port COM21
.\.venv\Scripts\python.exe tools/sdr8266.py tx-fixture --board B --port COM24 --action status
```

Then generate the acquisition order with:

```powershell
$run = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'")
$channels = @(1, 11, 11, 1, 1, 11)
for ($i = 0; $i -lt $channels.Count; $i++) {
  $n = '{0:D2}' -f ($i + 1)
  $channel = $channels[$i]
  $prefix = "evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-$run-$n-ch$channel"
  .\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test `
    --board A --port COM21 --source-board B --source-port COM24 `
    --channel $channel --samples 4096 --repeats 1 --output $prefix
}
```

Pass the six generated `.comparison.json` paths to `tools/analyze_tx_channel_screen.py --on-channel 1 --off-channel 11 --output <new-analysis.json>`. Each physical comparison has bounded fixed-pattern TX only; the firmware begins radio-off and the host sends ESTOP after capture.

### Complex I/Q spectral inspection

Each of the 12 captured complex files was also analyzed independently with the existing 4,096-point Hann spectrum command. The measured IQ_EST cadence was 33,458.804 samples/s, giving 8.169 Hz FFT-bin spacing. All three channel-1 source-on captures had their strongest complex-baseband bin between **7,180.25 and 7,482.49 Hz**, at −24.81 to −24.67 dBFS on the normalized CF32 scale. Their strongest bins were 54.8–55.8 dB above each capture's median non-peak spectral bin. All three matched channel-1 baselines had their strongest bin at DC; all three channel-11 source-on captures also had their strongest bin at DC rather than in the 7.18–7.48 kHz range.

This is **PASS for a repeatable source-correlated narrowband feature in Board A's complex IQ_EST stream under the channel-1 test configuration**. It is stronger evidence than a block RMS contrast alone, but the source tone and I/Q feature were not independently measured with a spectrum analyzer. It does not establish absolute RF frequency: the observed peak varied by about 302 Hz between captures, well above the FFT-bin spacing, and the cause is unresolved. The dBFS scale is normalized estimator output, not RF amplitude or power; receiver selectivity, sensitivity and frequency stability remain **INCONCLUSIVE**.

Representative full spectrum receipts include [channel-1 active pair 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1-active-01.cf32.analysis.json), [pair 4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-04-ch1-active-01.cf32.analysis.json), [pair 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-05-ch1-active-01.cf32.analysis.json), and [channel-11 active pair 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11-active-01.cf32.analysis.json), [pair 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-03-ch11-active-01.cf32.analysis.json), [pair 6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-06-ch11-active-01.cf32.analysis.json). The three matched channel-1 radio-off analysis receipts are retained beside their captures as `*-ch1-baseline-01.cf32.analysis.json`; the channel-11 baseline receipts are retained the same way. Reproduce an individual result from its saved raw complex file with:

```powershell
.\.venv\Scripts\python.exe tools/sdr8266.py analyze evidence/physical/tx/<capture>.cf32 --fft-size 4096 --output evidence/physical/tx/<capture>.cf32.analysis.json
```

## Balanced receiver window-k screen at matched acquisition duration

The comparison host now exposes a bounded `--window-k` setting (8–12) so the estimator can be characterized without changing either firmware image or the fixed source profile. A preliminary six-pair fixed-sample screen used 4,096 results at `k=8` and `k=12`. Since those settings have very different estimator cadences, these blocks spanned about 43 ms and 437 ms respectively; their RMS contrasts are not a matched-duration comparison and may sample different fractions of the 70 ms source pattern. The ratios in acquisition order were 21.634×, 4.419×, 4.053×, 16.080×, 17.862× and 4.761×. Its [six comparison receipts](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-01-k8.comparison.json) ([2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-02-k12.comparison.json), [3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-03-k12.comparison.json), [4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-04-k8.comparison.json), [5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-05-k8.comparison.json), [6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-k-balanced-20261128T122810Z-06-k12.comparison.json)) and pre/post status probes are retained; all six comparisons passed integrity and stop checks. That screen motivated the duration-matched repeat.

The follow-up used Board A / COM21 with RX IQ_EST 0.1.4 and Board B / COM24 with fixed TX toneburst 0.1.1, all at receiver/source channel 1 / 2412 MHz. The balanced order was **8, 12, 10, 10, 12, 8**. Sample counts were selected to deliver roughly 40 ms per capture: 3,792 at `k=8`, 1,338 at `k=10`, and 375 at `k=12`. Thus the internal estimator window lengths were 256, 1,024 and 4,096 conversions respectively, while the result cadence changed with `k`.

| RX window k | Estimator conversions/result | Results/capture | Observed IQ_EST cadence | Capture span from cycle counters | Active/baseline RMS ratios (two pairs) |
|---:|---:|---:|---:|---:|---:|
| 8 | 256 | 3,792 | 94,786.730 results/s | 40.180–40.183 ms | 17.245×, 17.950× |
| 10 | 1,024 | 1,338 | 33,458.804 results/s | 40.056–40.059 ms | 26.246×, 31.552× |
| 12 | 4,096 | 375 | 9,380.863 results/s | 39.929–39.933 ms | 15.680×, 10.077× |

All 12 physical IQ/E4 captures passed: no CRC errors, sequence gaps or estimated drops. All six source stops passed the firmware shutdown checks. Timestamp spans sum to 39.929–40.183 ms across captures; the separate result-count / median-cadence estimates are 39.975–40.006 ms. Both measures remain within the 0.2 ms matched-duration tolerance and are kept distinct in the [derived screen receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-screen-20261128T123043Z.json). The analyzer validates capture metadata and wire/E4 hashes, records the CF32 data hashes, and links each pair. The [six comparison receipts](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-01-k8-n3792.comparison.json) ([2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-02-k12-n375.comparison.json), [3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-03-k10-n1338.comparison.json), [4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-04-k10-n1338.comparison.json), [5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-05-k12-n375.comparison.json), [6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-06-k8-n3792.comparison.json)) retain the interleaved measurements and their raw `.s26wire`, `.cf32` and `.e4u32` artifacts. Final status probes again report [Board A RX 0.1.4 radio off](../evidence/physical/rx/board-a-after-matched-k-screen-20261128T123043Z.json) and [Board B TX 0.1.1 radio off with shutdown checks passing](../evidence/physical/tx/board-b-after-matched-k-screen-20261128T123043Z.json); pre-run identity/idle probes are retained beside them.

The observed `k=10` ratios were highest in this small screen, but only two pairs were run at each setting. Treat that as a characterization lead, not an optimal-window conclusion: receiver gain/AGC and unrelated channel changes were not independently excluded, the estimator output is not raw ADC I/Q, and the uncalibrated relative RMS values do not establish sensitivity or source power. Physical gate timing, RF spectrum, absolute power and compliance remain **INCONCLUSIVE**.

Reproduce the balanced acquisition using freshly identified boards, a new output prefix and radio-off prechecks:

```powershell
$rxPre = .\.venv\Scripts\python.exe tools/sdr8266.py rx-info --board A --port COM21
if ($LASTEXITCODE -ne 0) { throw "Board A RX precheck failed" }
$txPre = .\.venv\Scripts\python.exe tools/sdr8266.py tx-fixture --board B --port COM24 --action status
if ($LASTEXITCODE -ne 0) { throw "Board B TX precheck failed" }
$run = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'")
$settings = @(@(8,3792), @(12,375), @(10,1338), @(10,1338), @(12,375), @(8,3792))
for ($i = 0; $i -lt $settings.Count; $i++) {
  $n = '{0:D2}' -f ($i + 1)
  $k = $settings[$i][0]
  $samples = $settings[$i][1]
  $prefix = "evidence/physical/tx/rx-window-k-$run-$n-k$k-n$samples"
  .\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test `
    --board A --port COM21 --source-board B --source-port COM24 `
    --channel 1 --window-k $k --samples $samples --repeats 1 --output $prefix
  if ($LASTEXITCODE -ne 0) { throw "Pair $n failed; inspect its stop and status receipts before continuing" }
}
$rxPost = .\.venv\Scripts\python.exe tools/sdr8266.py rx-info --board A --port COM21
if ($LASTEXITCODE -ne 0) { throw "Board A RX postcheck failed" }
$txPost = .\.venv\Scripts\python.exe tools/sdr8266.py tx-fixture --board B --port COM24 --action status
if ($LASTEXITCODE -ne 0) { throw "Board B TX postcheck failed" }
```

Pass those six `.comparison.json` paths, in acquisition order, to [analyze_rx_window_k_screen.py](../tools/analyze_rx_window_k_screen.py) to regenerate a hash-verified summary. The analyzer requires the balanced plan, clean paired captures, the fixed 2.4 GHz ISM source profile and verified active-source stops; its PASS means the evidence was internally consistent, not that a calibrated receiver-performance gate passed.

For the output naming used above, the analysis command is:

```powershell
$comparisons = @(Get-ChildItem "evidence/physical/tx/rx-window-k-$run-*.comparison.json" | Sort-Object Name | Select-Object -ExpandProperty FullName)
if ($comparisons.Count -ne 6) { throw "Expected six comparison receipts; inspect the run outputs" }
.\.venv\Scripts\python.exe tools/analyze_rx_window_k_screen.py @comparisons `
  --output "evidence/physical/tx/rx-window-k-$run.window-k-screen.json"
```

### Reverse-balanced repeat and combined result

To check whether the initial k=10 contrast ranking depended on acquisition order, a second six-pair screen used the complementary balanced order **12, 10, 8, 8, 10, 12**. It used the same Board A RX 0.1.4 / Board B fixed TX 0.1.1 assignment, receiver/source channel 1 / 2412 MHz, matched sample counts and bounded stop behavior. All six new comparisons passed; the two new k=12 ratios were 4.176× and 5.088×, k=10 was 29.469× and 31.179×, and k=8 was 23.626× and 23.806×. After this sequence, [Board A](../evidence/physical/rx/board-a-after-reverse-window-k-screen-20261128T124928Z.json) and [Board B](../evidence/physical/tx/board-b-after-reverse-window-k-screen-20261128T124928Z.json) again reported their expected firmware and radio off. Pre-run identity/idle receipts are [here](../evidence/physical/rx/board-a-before-reverse-window-k-screen-20261128T124811Z.json) and [here](../evidence/physical/tx/board-b-before-reverse-window-k-screen-20261128T124811Z.json).

The receipt analyzer accepts both complementary screens together, verifies 24 captures and their linked raw files, and produces the [combined derived report](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json). Across four active/off pairs per k, the median relative RMS contrasts were 20.788× at k=8, 30.324× at k=10 and 7.583× at k=12 (ranges 17.245–23.806×, 26.246–31.552× and 4.176–15.680× respectively). All 24 IQ/E4 captures passed with zero CRC errors, sequence gaps or estimated drops, and all 12 source stops passed. Summed cycle-counter capture spans were 39.929–40.183 ms; the separate N/median-rate estimates were 39.975–40.006 ms.

This confirms only that the k=10 setting had the highest median relative estimator contrast in these four comparisons per setting. It is not a statistically controlled or calibrated comparison: receiver AGC/gain and unrelated channel changes were not excluded, and IQ_EST is not raw ADC I/Q. Do not promote it into an optimum-k, sensitivity, RF power, bandwidth or physical pulse-timing claim. Continue with a characterized known-level RF input if frequency/sensitivity/bandwidth questions are to be measured.

Regenerate the combined receipt from the two archived comparison groups with:

```powershell
$screen1 = @(Get-ChildItem evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-*.comparison.json | Sort-Object Name | Select-Object -ExpandProperty FullName)
$screen2 = @(Get-ChildItem evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-reverse-20261128T124811Z-*.comparison.json | Sort-Object Name | Select-Object -ExpandProperty FullName)
if ($screen1.Count -ne 6 -or $screen2.Count -ne 6) { throw "Expected six comparisons from each balanced screen" }
$comparisons = $screen1 + $screen2
.\.venv\Scripts\python.exe tools/analyze_rx_window_k_screen.py @comparisons `
  --output evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json
```

## Balanced 13-channel receiver screen — 2026-11-28 13:30–13:36 UTC

This bounded screen used only the identified ESP8266 boards: Board A / COM21 on RX IQ_EST 0.1.4 and Board B / COM24 on fixed TX toneburst 0.1.1. The transmitter stayed on channel 1 / 2412 MHz and emitted its fixed four 10 ms gates with 10 ms gaps. The receiver used `k=10` and 2,560 IQ_EST results per capture, tuned through channels 1–13. Each channel was measured once in a balanced order and once in its exact reverse:

`1, 13, 2, 12, 3, 11, 4, 10, 5, 9, 6, 8, 7` followed by `7, 8, 6, 9, 5, 10, 4, 11, 3, 12, 2, 13, 1`.

All 26 interleaved baseline/active comparisons passed their 52 IQ/E4 capture integrity checks, with zero CRC errors, sequence gaps or estimated drops. All 26 bounded transmitter stops passed. The hash-checking analyzer also verified every CF32 length, raw serial wire hash, E4 data/metadata hash, fixed source profile, and the Board A/Board B post-test radio-off receipts. Reproduce the full experiment with `.\tools\run_tx_13_channel_sweep.ps1`; `-PreflightOnly` performs identity and radio-off probes without starting an RF test. Reanalyze the retained receipts with `tools/analyze_tx_13_channel_sweep.py`.

| Receiver channel | Pair ratios (pass A, pass B) | Conservative min-active / max-baseline | 2× screen |
|---:|---:|---:|---|
| 1 | 28.863×, 27.549× | 27.549× | PASS |
| 2 | 0.986×, 1.205× | 0.890× | INCONCLUSIVE |
| 3 | 0.970×, 1.116× | 0.949× | INCONCLUSIVE |
| 4 | 0.949×, 1.526× | 0.949× | INCONCLUSIVE |
| 5 | 8.504×, 4.081× | 4.081× | PASS |
| 6 | 1.332×, 3.151× | 1.332× | INCONCLUSIVE |
| 7 | 1.085×, 1.038× | 1.032× | INCONCLUSIVE |
| 8 | 1.223×, 1.155× | 1.155× | INCONCLUSIVE |
| 9 | 1.365×, 3.913× | 1.365× | INCONCLUSIVE |
| 10 | 1.444×, 1.998× | 1.444× | INCONCLUSIVE |
| 11 | 1.969×, 6.895× | 1.845× | INCONCLUSIVE |
| 12 | 1.079×, 1.353× | 1.036× | INCONCLUSIVE |
| 13 | 2.015×, 2.089× | 1.976× | INCONCLUSIVE |

The conservative source-channel response was 27.549×. The largest off-channel conservative response was channel 5 at 4.081×, so the source-channel ratio was 6.751× above that off-channel stratum. The overall classification is **PRELIMINARY_ON_CHANNEL_EXCESS** for this relative estimator screen; receiver selectivity and bandwidth remain **INCONCLUSIVE**. Channel 5 and 11 changed substantially between the two passes, so these results do not establish a smooth tuning response.

The [machine-readable analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json) links all 26 comparisons, 52 capture receipts and their raw file hashes. The [pre-screen Board A](../evidence/physical/rx/board-a-before-channel-sweep-20261128T1325Z.json), [pre-screen Board B](../evidence/physical/tx/board-b-before-channel-sweep-20261128T1325Z.json), [post-screen Board A](../evidence/physical/rx/board-a-after-13-channel-screen-20261128T1336Z.json) and [post-screen Board B](../evidence/physical/tx/board-b-after-13-channel-screen-20261128T1336Z.json) probes verify the expected ESP8266 firmware and radio-off state. Both devices remained radio-off after the sweep.

This is an uncalibrated ESP8266 IQ_EST peer response, not a spectrum or power measurement. Receiver gain/AGC and ambient channel activity were not independently controlled. ASK 63 and APWR input code 0 are undocumented settings, not dBm. No calibrated RF power, EIRP, occupied-bandwidth, spectral-mask, sensitivity or compliance claim follows from this screen.

## Focused repeat of receiver channels 1, 5 and 11 — 2026-11-28 13:55–14:00 UTC

To investigate the off-channel response in the 13-channel screen, Board A / COM21 RX IQ_EST 0.1.4 and Board B / COM24 fixed TX toneburst 0.1.1 repeated four active/off pairs on receiver channels 1, 5 and 11. Board B remained on channel 1 / 2412 MHz with its existing four-gate toneburst. Channel order was 1, 5, 11, 11, 5, 1; each block collected two pairs using 4,096 estimator results per capture at k=10. The fixed transmitted source profile was unchanged.

Across the six comparison receipts, all 24 finite captures passed framing with zero CRC errors, sequence gaps or estimated drops. All 12 source stops had gate/PBUS/manual-mode/Wi-Fi shutdown readbacks. One channel-11 comparison returned INCONCLUSIVE because its conservative pair ratio was below the command's 2× screen; its capture integrity and source stop both passed. The reverse channel-11 block and the remaining calls completed. The reproduction runner checks receipt result against exit status and accepts such an INCONCLUSIVE measurement only when capture and stop checks pass. Both final Board A and Board B status probes report radio off.

| Receiver channel | Pairwise active/off ratios | Conservative min-active / max-baseline | Relative to channel 1 |
|---:|---:|---:|---:|
| 1 | 16.803×, 24.368×, 21.032×, 15.688× | 14.813× | reference |
| 5 | 5.712×, 3.495×, 8.116×, 3.354× | 2.925× | channel 1 / channel 5 = 5.064× |
| 11 | 3.480×, 1.577×, 3.722×, 4.110× | 1.295× | channel 1 / channel 11 = 11.439× |

The four channel-5 pairs all exceeded 2× in this relative estimator comparison. Channel 11 had mixed pairwise response and its conservative ratio remained below 2×. The independent channel-1-to-5 and channel-1-to-11 analyses are [here](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) and [here](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json). They include comparison receipt hashes and aggregate only within each receiver channel.

This repeat preserves a preliminary relative source-channel excess observation, not a calibrated receiver-selectivity result. IQ_EST is an uncalibrated estimator; gain/AGC and ambient RF activity were not independently controlled. The fixed firmware ASK and APWR codes are undocumented and do not measure RF power. No absolute power, sensitivity, bandwidth, spectrum, EIRP or compliance claim follows.

The six comparison receipts and 24 linked capture sets are retained under the board-a-rx014-board-b-toneburst-focus-20261128T1355Z prefix in evidence/physical/tx. The final [Board A](../evidence/physical/rx/board-a-after-focused-channel-screen-20261128T1400Z.json) and [Board B](../evidence/physical/tx/board-b-after-focused-channel-screen-20261128T1400Z.json) receipts verify radio-off status. Reproduce with [run_tx_focus_channel_screen.ps1](../tools/run_tx_focus_channel_screen.ps1); the executed [Board A](../evidence/physical/rx/board-a-preflight-only-20261128T140206Z.json) and [Board B](../evidence/physical/tx/board-b-preflight-only-20261128T140206Z.json) preflight receipts verify identity and radio-off state without starting RF. The script accepts -PreflightOnly for the same no-RF check. The offline analyzer can be run on the six comparison receipts with analyze_tx_channel_screen.py using the same channel groups described in the machine receipts.

## Reanalyze the focused comparison receipts

This offline command verifies the balanced receipt groups again without touching either board. It writes fresh timestamped derived summaries.

    $comparisons = @(Get-ChildItem evidence/physical/tx -Filter 'board-a-rx014-board-b-toneburst-focus-20261128T1355Z-*.comparison.json' | Sort-Object Name)
    if ($comparisons.Count -ne 6) { throw "Expected six comparison receipts" }
    $paths = @($comparisons | ForEach-Object { $_.FullName })
    $group15 = @($paths[0], $paths[1], $paths[4], $paths[5])
    $group111 = @($paths[0], $paths[2], $paths[3], $paths[5])
    $run = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
    $out15 = "evidence/physical/tx/focused-channel-1-vs-5-reanalysis-$run.json"
    $out111 = "evidence/physical/tx/focused-channel-1-vs-11-reanalysis-$run.json"
    .\\.venv\\Scripts\\python.exe tools/analyze_tx_channel_screen.py --on-channel 1 --off-channel 5 --output $out15 @group15
    .\\.venv\\Scripts\\python.exe tools/analyze_tx_channel_screen.py --on-channel 1 --off-channel 11 --output $out111 @group111

## Current-session 2412 MHz receiver and source check 2026-11-28 14:51 to 14:53 UTC

After the ESP8266 ports reappeared, the host confirmed COM21 / Board A on RX IQ_EST 0.1.4 and COM24 / Board B on fixed TX toneburst 0.1.1. Both are ESP8266EX with 4 MiB flash. A separate COM23 native-USB Espressif device was left untouched. The first off/on pair and the following three-pair repeat stayed on receiver/source channel 1 / 2412 MHz. The firmware emitted only its fixed four-gate tone pattern; no payload or arbitrary waveform was used.

The first pair had a 24.410× active/off estimator-RMS ratio (27.751 dB relative). In the three-pair repeat, pairwise ratios were 23.855×, 20.225× and 24.407×. The conservative minimum-active / maximum-baseline contrast was 20.225× (26.118 dB relative), so the repeat passed the project's 2× relative-response screen. All six captures had 128/128 valid IQ/E4 frames with zero CRC errors, sequence gaps or estimated drops. Source stop/readback passed 3/3. Separate post-run probes confirmed RX 0.1.4 and TX 0.1.1, with both boards radio-off.

The detailed [first-pair receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-first-radio-test-20261128T145148Z.comparison.json) and [three-pair receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z.comparison.json) preserve the measured contrasts and link the raw captures. The [Board A](../evidence/physical/rx/board-a-preflight-only-20261128T145339Z.json) and [Board B](../evidence/physical/tx/board-b-preflight-only-20261128T145339Z.json) post-run probes are radio-off checks only.

This is a repeatable relative ESP8266 peer-estimator response under the fixed setup. It is not a calibrated RF measurement: receiver gain/AGC and ambient RF remain uncontrolled, the estimator scale is uncalibrated, and ASK/APWR are undocumented codes. Firmware-reported gate/PBUS/manual-mode/Wi-Fi shutdown checks passed after each source session, while ROM TX-clock readback is unavailable. No absolute output power, EIRP, spectrum, occupied-bandwidth, pulse-timing or compliance claim follows.

### Offline spectra of the three-pair capture

The six saved CF32 records were analyzed offline with a 4,096-point FFT and their recorded cycle-derived IQ_EST cadence of 33,458.8 results/s (about 8.17 Hz/bin). All three radio-off baselines peaked at DC or the adjacent −8.17 Hz bin, between −59.16 and −53.97 dBFS. The active records peaked at 7,547.84 Hz, 7,547.84 Hz and 7,621.35 Hz, between −24.33 and −24.00 dBFS. This is a repeatable source-correlated complex-baseband estimator feature in the retained captures, while the apparent peak moved by 73.52 Hz across active records.

These are IQ_EST spectra, not a calibrated spectrum-analyzer result. The sample-rate estimate uses the firmware cycle counter and nominal CPU clock; the feature has not been independently classified as the transmitted RF tone, a receiver spur or a frequency-stability measurement. It does not establish absolute RF frequency, occupied bandwidth, output power or compliance.

The six reproducible [baseline 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-baseline-01.cf32.analysis.json), [active 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-active-01.cf32.analysis.json), [baseline 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-baseline-02.cf32.analysis.json), [active 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-active-02.cf32.analysis.json), [baseline 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-baseline-03.cf32.analysis.json) and [active 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z-active-03.cf32.analysis.json) analysis receipts were generated by the existing host analyzer. Recompute them without hardware access with:

    $prefix = "evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z"
    foreach ($role in @("baseline", "active")) {
        foreach ($index in 1..3) {
            $capture = "{0}-{1}-{2:D2}.cf32" -f $prefix, $role, $index
            $output = "$capture.reanalysis.json"
            .\.venv\Scripts\python.exe tools/sdr8266.py analyze $capture --fft-size 4096 --output $output
        }
    }

## Authorized 2412 MHz recheck — 2026-11-28 15:54–15:55 UTC

Following a fresh live identity/status preflight, Board A / COM21 RX IQ_EST 0.1.4 and Board B / COM24 fixed toneburst 0.1.1 completed one additional three-pair screen on channel 1 / 2412 MHz. Each baseline was immediately followed by one active acquisition. The receiver collected 1,338 results per capture at k=10, for 39.989 ms and an observed median cadence of 33,458.804 results/s.

| Pair | Baseline IQ_EST RMS | Active IQ_EST RMS | Pairwise ratio | Active strongest bin |
|---:|---:|---:|---:|---:|
| 1 | 0.003450 | 0.129611 | 37.572× | 6,926.82 Hz |
| 2 | 0.003860 | 0.127483 | 33.023× | 6,951.83 Hz |
| 3 | 0.003587 | 0.110546 | 30.823× | 7,677.02 Hz |

The conservative minimum active / maximum baseline ratio was **28.636× (29.138 dB relative)**. All six captures had 42/42 valid IQ/E4 frames, zero CRC errors, sequence gaps or estimated drops; Board B's firmware-observed source stop passed 3/3. This is **PASS for a repeatable relative peer-estimator response in this fixed setup**. The spectrum receipts show an active-minus-baseline complex-baseband feature; the strongest active bin moved by about 750 Hz across the three short records. This movement prevents a stable-frequency interpretation and does not identify the RF signal independently.

The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z.comparison.json), [active 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-active-01.cf32.analysis.json), [active 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-active-02.cf32.analysis.json), [active 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-active-03.cf32.analysis.json), [baseline 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-baseline-01.cf32.analysis.json), [baseline 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-baseline-02.cf32.analysis.json) and [baseline 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z-baseline-03.cf32.analysis.json) analysis receipts are reproducible offline from their matching `.cf32` files. The preflight ([Board A](../evidence/physical/rx/board-a-preflight-only-20261128T155427Z.json), [Board B](../evidence/physical/tx/board-b-preflight-only-20261128T155427Z.json)) and postflight ([Board A](../evidence/physical/rx/board-a-after-authorized-radio-recheck-20261128T155528Z.json), [Board B](../evidence/physical/tx/board-b-after-authorized-radio-recheck-20261128T155528Z.json)) receipts identify the expected ESP8266EX specimens and confirm both boards radio-off after the test.

The firmware tone source is fixed at ASK 63 / APWR input code 0, neither calibrated as power. Receiver gain/AGC and ambient RF activity remain uncontrolled. Firmware shutdown readbacks passed; ROM TX-clock readback is unavailable. There is no external measurement of output power, pulse timing, frequency, occupied bandwidth, EIRP, spectrum or compliance.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.



## Fixed-gain receiver and bounded OOK frame — 2026-11-28 18:11–18:25 UTC

Board A / COM21 received on channel 1 while Board B / COM24 ran the bounded source on channel 1 / 2412 MHz. The owner-authorized custom RF tests were confined to the 2.4 GHz ISM test setup. The fixed gain firmware restored AGC and radio-off state after each capture.

At RF0/VGA5 with the prior continuous-carrier 2ASK frame, transport and transmitter completion/shutdown passed, but the E4 series was near saturation and neither metric decoded the frame. At RF0/VGA0, the IQ_EST active/baseline RMS ratio was 3.566×. The E4 trace remained near its upper range; a partial preamble/sync candidate had one sync error, but no complete CRC-valid frame was recovered. These two fixed-gain captures are INCONCLUSIVE for received data.

TX 0.1.8 then sent the fixed 40-bit frame 55d301a5f5 using gated OOK: 30 ms symbols, ASK 127 for marks, and the tone gate off for spaces. This is 33.333 bit/s and a 1.2 s frame. Board B reported 39 symbol updates, maximum lateness 22 microseconds, automatic frame completion, and all shutdown readbacks passing. The full k=10 finite capture passed transport integrity and showed a 3.246× relative IQ_EST RMS contrast, but neither complex-IQ magnitude nor E4 yielded a sync candidate or CRC. The E4 series stayed high over most of the commanded frame; it did not resolve individual symbols in this setup. The k=8 follow-up captured only about 0.74 s, approximately the first 24 of 40 symbols, so it cannot qualify full-frame reception or CRC; it also did not resolve sync.

The frame-link result is **INCONCLUSIVE**. It establishes a source-correlated receive-estimator response, verified finite source timing and verified shutdown, but not demodulated payload delivery. The current TX firmware starts radio-off, requires explicit arm and frame-start commands, and applies a 1.4 s hard gate deadline. Its ASK and APWR controls have no calibrated output-power interpretation. No RF spectrum, occupied bandwidth, absolute output power, EIRP or compliance measurement was made.

The [VGA5 comparison](../evidence/physical/link/board-b-to-board-a-2ask-2412-33bps-fixedgain-20261128T1811Z.ask-link.json), [VGA0 2ASK comparison](../evidence/physical/link/board-b-to-board-a-2ask-2412-33bps-rf0vga0-20261128T1816Z.ask-link.json), [full OOK capture](../evidence/physical/link/board-b-to-board-a-ook-2412-33bps-rf0vga0-20261128T1823Z.ask-link.json), and [short OOK capture](../evidence/physical/link/board-b-to-board-a-ook-2412-33bps-rf0vga0-k8-20261128T1824Z.ask-link.json) preserve receipts and raw capture links. The current [RX build receipt](../evidence/build/rx-iqest-0.1.8.json) and [TX build receipt](../evidence/build/tx-fixed-2412-0.1.8.json) identify the artifacts.

## Live ESP8266 identity and radio-off check — 2026-11-28 18:29 UTC

The host enumerated COM21 and COM24 as the two connected CH340 serial ports. Protocol identity probes confirmed Board A as ESP8266EX / RX IQ_EST 0.1.8 and Board B as ESP8266EX / fixed TX 0.1.8, each with 4 MiB flash and an 80 MHz CPU. Board A reported radio off with AGC restored; Board B reported radio off with gate/PBUS/manual-mode/Wi-Fi shutdown checks passing. No other port was opened. The [Board A receipt](../evidence/physical/rx/board-a-recheck-20261128.json) and [Board B receipt](../evidence/physical/tx/board-b-recheck-20261128.json) record this identity-only check. No capture or RF stimulus was started during the recheck.

## OOK receive repeat with selectable RX gain — 2026-11-28 19:04–19:13 UTC

Board B / COM24 on fixed TX 0.1.8 transmitted four bounded channel-1 / 2412 MHz OOK frames under the authorized low-power 2.4 GHz ISM test scope. Board A / COM21 ran RX 0.1.9 with a verified AGC/fixed/fixed/AGC receiver-profile order. All four sources completed the fixed 40-bit schedule and reported shutdown checks passing; the eight finite RX captures passed framing and profile readback. Relative estimator contrast was 2.224× and 2.044× for AGC, and 3.759× and 3.351× for RF0/VGA0. No active record yielded a CRC-valid frame, so physical framed reception remains **INCONCLUSIVE**. The small-sample contrast difference is preliminary; ambient RF, gain response and absolute signal level were not calibrated. The [RX report](RX-PHYSICAL-TEST.md#runtime-agc-versus-fixed-gain-profile--2026-11-28-19041913-utc) links the four trial receipts, build identity, replayable runner and both post-test radio-off probes.

## ASK amplitude pilot on E4 (2026-11-28 20:15 UTC)

After reviewing the exact pinned [kaboom748 WLAN PHY revision](https://github.com/kaboom748/esp8266_WLAN_PHY/blob/33fd145925a4af96e07f564f547e9b05fd23a26f/README.md), the fixed pilot was changed to hold the tone gate on and switch the raw ASK scale between 32 and 63. The pinned source notes that APWR is a raw control rather than calibrated dBm or a guaranteed monotonic power setting, and recommends ASK 0–63 for fast amplitude control. This experiment used APWR input 32 and did not measure RF power.

Board B / COM24 (ESP8266EX, TX 0.1.11) drove Board A / COM21 (ESP8266EX, RX 0.1.9) at channel 1 / 2412 MHz. The host explicitly armed and started an eight-symbol 10101010 pilot, with 200 ms per symbol, fixed receiver RF0/VGA0, k=10, decimation 16 and 4,096 estimator results per finite capture. The source schedule lasted 1.6 s with a 1.8 s gate deadline. Baseline and active captures were collected for three matched pairs. Every capture passed framing/checksum validation, every source schedule completed, and all three final shutdown readbacks passed. The frame_max_symbol_lateness_us values were 19, 19 and 21. Both boards reported radio off afterward; Board A restored AGC.

| Pair | E4 active correlation | E4 active-minus-baseline correlation | CF32 magnitude active correlation | E4 | CF32 magnitude |
|---:|---:|---:|---:|---|---|
| 1 | 0.984761 | 0.344692 | 0.677596 | Detected | Not detected |
| 2 | 0.962949 | 0.506607 | 0.627908 | Detected | Not detected |
| 3 | 0.858365 | 0.508534 | 0.792547 | Detected | Not detected |

The controller's fixed-pattern gate requires absolute correlation ≥0.80 and active-over-baseline correlation ≥0.20 for every pair. E4 met both thresholds in all three pairs (PASS for repeatable E4 envelope-pattern detection in this setup). CF32 magnitude failed the correlation gate in all three pairs and is INCONCLUSIVE for I/Q amplitude-pattern detection. This E4 response does not establish a generally usable I/Q receiver path, demodulated symbols or payload delivery. The prior tone-gate-only pilots at TX 0.1.9 and 0.1.10 did not reveal the commanded pattern and remain INCONCLUSIVE.

The [pilot comparison receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-fixedgain-20261128T2015Z.pilot-link.json) links all six capture receipts, raw S26 streams, CF32 and E4 samples, controller readbacks and per-pair scores. The [TX 0.1.11 build receipt](../evidence/build/tx-fixed-2412-0.1.11.json) records a 280,496-byte ESP8266 image with SHA-256 E522BACE399B6F083ED357AF13010DD7873D79EDF54FDEA46E48818A2E69F3C0. The latest status-only [Board A](../evidence/physical/rx/board-a-final-recheck-20261128.json) and [Board B](../evidence/physical/tx/board-b-final-recheck-20261128.json) probes passed and observed radio off; no capture or stimulus ran during those probes.

No framed payload, calibrated output power, RF spectrum, occupied bandwidth, EIRP or compliance measurement was produced. Receiver gain was fixed but ambient RF and the board-to-board propagation path were not calibrated. The result is scoped to an uncalibrated detector-register envelope response on the selected boards and channel.

## Hosted qualification — commit 0186483

The documented 147-test Windows host suite, compileall, diff checks and local PlatformIO TX build pass. Hosted Windows host/offline qualification and all four ESP8266 firmware builds passed on [Actions run 46186631141](https://github.com/techrote/SDR8266/actions/runs/46186631141). The [firmware](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093) bundles remain available until 2026-12-28.

## Estimator-window follow-up — 2026-11-28 20:35–20:42 UTC

The three-pair k=8 attempt was blocked by capture length before any source arm or TX start. A 4,096-result radio-off capture lasted 0.7381 s at 5,581.5 IQ_EST results/s (1,024 E4 records at a derived 1,395.4/s), too short to contain the full 1.6 s pilot. The corrected [receive-only failure receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k8-no-tx-20261128T2042Z.pilot-link.json) now retains that baseline and its explicit analysis failure; the [capture receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k8-no-tx-20261128T2042Z-baseline-01.capture.json) confirms the source stayed off. No RF stimulus was used in this k=8 attempt.

The k=12 comparison completed three matched radio-off / active pairs with 4,096 IQ_EST results per capture. Capture duration was about 7.03 s (E4 cadence about 145.7/s), enough to include the complete 1.6 s source schedule. All six captures passed framing/checksum validation, all three TX schedules completed, and all three shutdown readbacks passed. Symbol-update lateness was 19, 21 and 21 microseconds.

| Pair | E4 active | E4 baseline | E4 active-minus-baseline | CF32 active | CF32 baseline | CF32 active-minus-baseline |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.991062 | 0.844331 | 0.146731 | 0.124229 | 0.340623 | -0.216395 |
| 2 | 0.995217 | 0.688356 | 0.306862 | 0.508983 | 0.513822 | -0.004839 |
| 3 | 0.984986 | 0.680160 | 0.304827 | 0.557793 | 0.408183 | 0.149610 |

The fixed detector requires active E4 correlation ≥0.80 and an active-over-baseline margin ≥0.20 in every pair. E4 met both gates only in pairs 2 and 3, because the first radio-off baseline itself correlated at 0.844331. CF32 magnitude failed the gates in all three pairs. The overall k=12 pilot result is **INCONCLUSIVE**, despite passing capture integrity and all source-control checks. This baseline correlation weakens the source-specific interpretation of the k=10 result; neither setting has produced complex-I/Q symbol recovery or framed payload.

The [k=12 comparison receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-20261128T2040Z.pilot-link.json) links all baseline/active samples and controller readbacks. The final status-only probes after both runs again confirmed Board A RX 0.1.9 radio off with AGC restored and Board B TX 0.1.11 radio off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-final-radio-recheck-20261128.json), [Board B](../evidence/physical/tx/board-b-final-radio-recheck-20261128.json).

## Two-pattern discriminator follow-up — 2026-11-28 21:03–21:07 UTC

TX firmware 0.1.12 adds two fixed eight-symbol ASK pilot choices, both at 200 ms/symbol, APWR input 32 and ASK 32/63 with the internal tone gate held on. The new `11001100` sequence is balanced and orthogonal at its symbol centers to the original `10101010` sequence. The host scores both patterns in every CF32-magnitude and E4 capture; a pair now needs absolute correlation ≥0.80, an active-over-baseline margin ≥0.20, and an expected-over-alternative-pattern margin ≥0.20. The two patterns use separate command strings and the firmware echoes the selected sequence in its start and completion responses.

Board B / COM24 (ESP8266EX, TX 0.1.12) drove Board A / COM21 (ESP8266EX, RX 0.1.9). Both were reidentified before the run; TX startup remained radio-off. The fixed channel-1 / 2412 MHz configuration and RF0/VGA0 receiver profile were unchanged. Each of the two screens collected three matched radio-off / active pairs at `k=12`, 4,096 IQ_EST results per capture (about 7.03 s), with a fixed 1.6 s source schedule. All 12 captures passed transport integrity; all six source schedules completed and passed firmware gate/PBUS/manual-mode/Wi-Fi shutdown checks. Board A restored AGC and Board B reported TX off after both screens.

| Selected TX pattern | E4 active correlations | Radio-off E4 correlations | Active correlation to other pattern | Pattern-specific pairs | CF32 active correlations | Disposition |
|---|---|---|---|---:|---|---|
| `11001100` | 0.998, 0.997, 0.995 | 0.534, 0.598, 0.860 | 0.094, 0.047, 0.163 (`10101010`) | 2/3 | 0.132, 0.611, 0.676 | INCONCLUSIVE; pair 3 baseline margin was 0.134 |
| `10101010` | 0.997, 0.963, 0.965 | 0.426, 0.425, 0.427 | 0.095, 0.228, 0.044 (`11001100`) | 3/3 | 0.493, 0.221, 0.445 | PASS for E4 pattern-specific envelope response |

For 10101010, the active-over-baseline E4 margins were 0.571, 0.538 and 0.537; active-over-alternative margins were 0.902, 0.736 and 0.921. The expected pattern was therefore favored in every active capture. For 11001100, the expected pattern was also favored over the alternative in all three active captures, but its third radio-off baseline correlated at 0.860, preventing the required baseline margin. In both runs, complex-I/Q magnitude failed to show a pattern; neither run decoded symbols into a payload. The differing baseline behavior demonstrates that the E4 gate remains sensitive to uncontrolled estimator variation and that its pass applies only to the fixed setup and sequence tested.

The [11001100 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern11001100-20261128T2103Z.pilot-link.json) and [10101010 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2105Z.pilot-link.json) link every capture receipt, `.s26wire`, CF32, E4 sidecar, metadata hash and source-control response. The [TX 0.1.12 build receipt](../evidence/build/tx-fixed-2412-0.1.12.json) identifies a 280,736-byte image with SHA-256 `63D7F6DF1DCF996744F5E5E666E87BF58FCFEAB3E123AA78027FA12CA653792C`; the [distributable image](../dist/tx-0.1.12/sdr8266-tx-fixed-2412-0.1.12.bin) and per-version checksum manifest are retained. Fresh final status probes report Board A RX 0.1.9/radio-off with AGC restored and Board B TX 0.1.12/radio-off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-pattern10101010-20261128.json), [Board B](../evidence/physical/tx/board-b-post-pattern10101010-20261128.json).

The receiver is an uncalibrated internal estimator, not a calibrated spectrum instrument. ASK/APWR values are raw controls with no numerical power meaning. No RF power, spectrum, occupied bandwidth, EIRP or compliance measurement was made; physical framed reception remains NOT-QUALIFIED.

## Re-enumeration, idle baseline, and replicated pattern test — 2026-11-28 21:14–21:19 UTC

Windows re-enumeration again found the two target CH340 ports at COM21 and COM24. One-shot firmware probes identified Board A as ESP8266EX / RX IQ_EST 0.1.9 / 4 MiB / 80 MHz and Board B as ESP8266EX / fixed TX 0.1.12 / 4 MiB / 80 MHz. Both reported radio off; Board A had restored AGC and Board B passed its shutdown readbacks. No other serial device was opened. The identity receipts are [Board A at 21:16](../evidence/physical/rx/board-a-recheck-status-20261128T2116Z.json) and [Board B at 21:16](../evidence/physical/tx/board-b-recheck-status-20261128T2116Z.json).

Before transmitting, three additional 4,096-result captures were collected with both owner boards idle. All 384 IQ/E4 records passed framing, with zero CRC errors, gaps or estimated drops. Offline replay passed sidecar hash checks. The idle IQ-magnitude correlation with 10101010 ranged from -0.464 to +0.807, while the 11001100 IQ-magnitude correlation ranged from 0.548 to 0.728. Idle E4 correlations ranged from -0.488 to +0.468 for 10101010 and -0.508 to +0.380 for 11001100. These radio-off records demonstrate that unconstrained CF32-magnitude correlation can produce a high pilot-like score; they do not establish a signal source. The [three-capture offline analysis](../evidence/physical/rx/pilot-radio-off-baseline-screen-20261128T21.analysis.json) links each raw capture.

Board B then transmitted the fixed 10101010 ASK pilot to Board A in three matched radio-off/active pairs at channel 1 / 2412 MHz. The eight-symbol 1.6 s schedule retained the existing 1.8 s gate deadline, explicit ARM/START, ASK 32/63, APWR input 32 and RF0/VGA0 receiver setting. Every capture passed transport integrity; all three source schedules completed and passed shutdown checks. E4 met the absolute, baseline-margin and alternative-pattern thresholds in every pair:

| Pair | E4 active | E4 off baseline | Active-minus-baseline | Active-minus-alternative | CF32 magnitude active |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.990826 | 0.334141 | 0.656684 | 0.835984 | 0.233430 |
| 2 | 0.989303 | 0.501036 | 0.488267 | 0.874927 | 0.500777 |
| 3 | 0.998934 | 0.594434 | 0.404500 | 0.964600 | 0.533917 |

This repeats **PASS for 10101010-specific E4 envelope response in this fixed two-board setup**. CF32 magnitude did not detect the expected sequence in any pair; its active correlations were below 0.80 and did not consistently exceed the radio-off baseline. No symbols or payload were recovered. The [pilot comparison receipt](../evidence/physical/tx/ask-amplitude-pilot-recheck-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2118Z.pilot-link.json) retains all samples and controller responses. Final status probes again reported both radios off, receiver AGC restored and transmitter shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-pilot-recheck-20261128T2118Z.json), [Board B](../evidence/physical/tx/board-b-post-pilot-recheck-20261128T2118Z.json).

The repeated E4 result and idle CF32 false-match reinforce that the internal E4 detector register responds reproducibly to the selected ASK envelope, but this is not yet a recovered complex-I/Q stream or a digital communication link. ASK and APWR remain raw uncalibrated controls. This test makes no absolute RF power, spectrum, bandwidth, EIRP or compliance claim.

## Complex-I/Q vector recheck and consistent-metric gate — 2026-11-28 21:42–21:48 UTC

The host now includes an exploratory phase-invariant fit using means from the central 40% of each symbol's complex I/Q samples. It centers the eight complex symbol means, fits the selected pattern over the same bounded start and period search, and scores the alternate pattern at that exact timing. Synthetic tests cover arbitrary phase, both patterns, noise, constant input, invalid and short captures. This metric is recorded independently and cannot change a qualified result.

COM21 / Board A and COM24 / Board B were re-enumerated as the target CH340 bridges. Read-only probes identified ESP8266EX, 4 MiB, 80 MHz, RX IQ_EST 0.1.9 on Board A and TX fixed 0.1.12 on Board B; both reported radio off before the experiment. The [Board A](../evidence/physical/rx/board-a-recheck-user-request-20261128.json) and [Board B](../evidence/physical/tx/board-b-recheck-user-request-20261128.json) identity receipts contain no unique chip IDs.

Board B then sent the fixed `10101010` ASK pilot on channel 1 / 2412 MHz under the existing owner authorization for low-power 2.4 GHz ISM-only tests. TX remained radio-off until explicit ARM/START and completed each 1.6 s schedule under its 1.8 s hard gate. APWR input 32 and ASK 32/63 remain uncalibrated control codes. All six 4,096-result RX captures passed transport integrity; all three schedules completed, and all three TX shutdown checks passed. The receiver restored AGC after the fixed RF0/VGA0 captures.

The offline fit added evidence that the expected pattern changes the complex I/Q vector, but it is not qualified: active scores were 0.673, 0.466 and 0.666, versus matched radio-off scores 0.079, 0.343 and 0.366. Active-minus-off margins were 0.594, 0.123 and 0.300. Same-timing margins over the alternate pattern were 0.467, 0.180 and 0.361. Three earlier idle-only vector scores were 0.278, 0.267 and 0.323. The vector metric has no prequalified threshold, its timing is selected by a bounded search, and none of these scores decodes symbols or a payload.

| Measurement path | Active expected-pattern scores | Matched radio-off scores | Pairs meeting the existing gate |
|---|---|---|---:|
| E4 detector register | 0.993, 0.999, 0.781 | 0.418, 0.540, 0.611 | 2/3 |
| CF32 magnitude | 0.149, 0.447, 0.825 | 0.354, 0.321, 0.342 | 1/3 |
| Exploratory complex vector | 0.673, 0.466, 0.666 | 0.079, 0.343, 0.366 | Not qualified |

The original capture controller reported `PASS` because E4 passed pairs 1 and 2 while CF32 magnitude passed pair 3. The gate has been tightened: one qualified metric must pass every matched pair. Replaying the saved records under that rule gives **INCONCLUSIVE**: E4 passes 2/3 and CF32 magnitude passes 1/3. This prevents a comparison from qualifying by switching measurement paths between pairs. The [raw-linked pilot receipt](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.pilot-link.json) preserves the original controller output; the [metric-consistent reassessment](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.metric-consistent-reassessment.json) rechecks hashes and gives the current disposition. A separate [per-capture analysis](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.analysis.json) is also retained.

Fresh post-test probes found Board A still on RX IQ_EST 0.1.9 with radio off and AGC restored, and Board B on TX fixed 0.1.12 with radio off and shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-complex-vector-recheck-20261128T2148Z.json), [Board B](../evidence/physical/tx/board-b-post-complex-vector-recheck-20261128T2148Z.json). The capture shows relative estimator-register response only. No calibrated RF level, carrier offset, spectrum, sensitivity, bandwidth, EIRP or compliance measurement was made.

Reproduce on the same identified setup with:

```powershell
$prefix = "evidence/physical/tx/complex-vector-retest-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
.\.venv\Scripts\python.exe tools/sdr8266.py tx-envelope-pilot --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 12 --gain-profile sp8esa-rf0-vga0 --pattern-bits 10101010 --output $prefix
.\.venv\Scripts\python.exe tools/analyze_pilot_captures.py --pilot-link "$prefix.pilot-link.json" --output "$prefix.metric-consistent-reassessment.json"
```

The next receiver experiment should address the local estimator's 16-result box average before more long-pilot repetitions. At the measured k=12 rate this reduces delivery to about 583 complex results/s and has a modeled first null near 583 Hz; kHz-scale complex rotation can therefore be strongly attenuated before it reaches CF32. Decimation 1 is already supported through the ordinary `RX CAPTURE` command; only the separate decimated command accepts 4 or 16. The k=10/decimation-1 screen below confirms that path physically. The next improvement is fractional-PLL receiver tuning after channel selection, with reversed small offsets to separate residual source response from zero-IF effects. The pinned [SP8ESA receiver notes](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/blob/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e/ODBIORNIK_IQ.md) document `set_rf_freq_offset` and its 1/1024 MHz step; this upstream method still needs a local build and board qualification.

A host-controller evidence fix retains a captured radio-off baseline and its analysis failure before aborting a pilot that cannot fit in the finite capture. The regression test verifies that no TX ARM command is sent in that case. The comparison disposition now requires one qualified metric to pass every pair; the new metric-consistency test prevents an aggregate PASS when different measurements pass different pairs.

## k=10, decimation-1 complex response screen — 2026-11-28 21:51–21:59 UTC

The ordinary RX `CAPTURE` path was physically exercised at `k=10`, decimation 1 on Board A / COM21 while Board B / COM24 ran its fixed 0.1.12 toneburst. The operator-gated source remained on channel 1 / 2412 MHz with its four 10 ms gated bursts and 100 ms hard timeout; receiver gain was fixed RF0/VGA0, startup stayed radio-off, and the host issued STOP after each capture. Each receiver capture lasted 153–165 ms, longer than the source's hard timeout. The source therefore self-timed out before the host STOP; all three STOP replies reported `previous_active=0` and `previous_gate_active=0`. Shutdown readbacks passed, but this did not test interrupting an active gate. Each six-capture block passed transport integrity: 128/128 frames with zero CRC errors, sequence gaps or estimated drops.

The comparison measured relative IQ_EST RMS ratios of 139.918×, 38.794× and 129.727×. The minimum active / maximum baseline ratio was 38.794× (31.78 dB relative). A per-capture DFT showed the strongest active bins at +8,540.0, +8,594.5 and +8,687.3 Hz, while the strongest baseline bins were at DC. Active RMS was 0.1630–0.1640 versus baseline RMS 0.00117–0.00420. This is a substantial complex-estimator response associated with the bounded source schedule in this fixed two-board setup, but it does not calibrate an RF carrier frequency or RF power.

The measured sample cadence varied with capture state: baseline captures delivered 25,999–26,819 complex results/s and active captures 24,745–24,791/s. Corresponding 4,096-result capture durations were 0.153–0.158 s and 0.165 s. The active peaks shifted by about 147 Hz between captures; therefore the spectral bins are relative measurements under this IQ_EST timing, not calibrated CFO measurements. These results also show why the 1.6 s pilot and k=10 finite captures cannot be combined as a single full-pilot record.

The archived capture metadata labels the source as APWR code 127, but that field was stale host-side descriptive text. The fixed firmware identity and each raw `TX_STARTING` response report `ask=63 apwr_code=32`; the controller's source label is corrected for subsequent captures. Original receipts are preserved without rewriting this metadata discrepancy.

The [physical comparison](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z.comparison.json) links all six capture files. Reproducible per-capture spectra are [baseline/active pair 1](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-baseline-01.analysis.json), [pair 1 active](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-01.analysis.json), [pair 2 baseline](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-baseline-02.analysis.json), [pair 2 active](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-02.analysis.json), [pair 3 baseline](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-baseline-03.analysis.json) and [pair 3 active](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-03.analysis.json). Final read-only probes again confirmed Board A RX 0.1.9/radio-off with AGC restored and Board B TX 0.1.12/radio-off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-after-k10-decim1-test-20261128T2157Z.json), [Board B](../evidence/physical/tx/board-b-after-k10-decim1-test-20261128T2157Z.json).

Reproduce the toneburst screen and each spectrum report with:

```powershell
$prefix = "evidence/physical/tx/k10-tone-retest-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 10 --channel 1 --output $prefix
Get-ChildItem "$prefix-*.cf32" | ForEach-Object { .\.venv\Scripts\python.exe tools/sdr8266.py analyze $_.FullName --fft-size 4096 --output ($_.FullName + ".analysis.json") }
```

This screen is **PASS** for relative IQ_EST RMS contrast only. It does not establish exact carrier frequency, useful receiver bandwidth, calibrated sensitivity, transmit power, occupied spectrum, EIRP or compliance. The next research step is to add a fail-closed, receive-only fractional-PLL offset control, then test small positive/negative offsets with the same bounded source and compare expected sign reversal in complex baseband.

## Bounded fractional-PLL offset screen — 2026-11-28

The RX and TX specimens now expose separate signed fractional-PLL settings, limited to ±12 integer steps after channel selection. The pinned upstream API unit is 1/1024 MHz (976.5625 Hz). Board A / COM21 ran RX IQ_EST 0.1.10; Board B / COM24 ran fixed TX 0.1.13. Before flashing, both boards were reidentified as ESP8266EX / 4 MiB and both private original flash backups re-matched their private manifest sizes and hashes. Esptool readback verification passed; after the test, Board A reported RX/radio off with AGC restored and Board B reported TX/radio off with shutdown checks passing: [final Board A probe](../evidence/physical/rx/board-a-after-pll-offset-tests-20261128T2302Z.json), [final Board B probe](../evidence/physical/tx/board-b-after-pll-offset-tests-20261128T2302Z.json).

The source remained the fixed four-pulse, 10 ms-on / 10 ms-off toneburst on channel 1 / 2412 MHz, with ASK input 63 and APWR input 32. The receiver captured 4,096 IQ_EST outputs at `k=10`, decimation 1. Five separate screens were run: both offsets centered, RX −4 / +4 while TX stayed centered, and TX −4 / +4 while RX stayed centered. Each screen interleaved three radio-off baselines with three active captures. All 30 captures had 128/128 valid paired IQ/E4 frames, zero CRC errors, sequence gaps or estimated drops. All source shutdown checks passed and the comparison controller accepted every active/off pair at the minimum 2× relative-RMS gate.

| Screen | Requested RX / TX offset | Median active strongest bin | Median circular shift from center | Minimum active / max baseline RMS | Result |
|---|---|---:|---:|---:|---|
| Center control | 0 / 0 | +8.47 kHz | reference | 17.54× | PASS |
| RX negative | −4 / 0 | −12.07 kHz (near Nyquist) | +4.31 kHz | 22.69× | PASS |
| RX positive | +4 / 0 | +4.46 kHz | −3.97 kHz | 27.88× | PASS |
| TX negative | 0 / −4 | +4.50 kHz | −3.95 kHz | 22.54× | PASS |
| TX positive | 0 / +4 | −12.26 kHz (near Nyquist) | +4.11 kHz | 15.17× | PASS |

The median observed circular shifts are close to the nominal ±3.906 kHz setting. Receiver offset moves the captured relative baseband feature with the opposite sign; transmitter offset moves it with the requested sign. The RX −4 and TX +4 strongest bins wrap to the negative Nyquist edge at the measured 24.6–24.9 kresult/s cadence. The [derived receipt](../evidence/physical/tx/pll-offset-rx-tx-screen-20261128.json) records all 15 active strongest bins, per-capture measured cadence, pair ratios and source control receipts. Its method normalizes each peak to that capture's measured sample rate and compares circular frequency, so Nyquist wrapping is explicit. The original v1 receipt is retained as historical evidence. The v2 closure analyzer independently checks relative acceptance and exact historical blob identities. Recompute without RF or serial access with:

```powershell
.\.venv\Scripts\python.exe tools/analyze_pll_offset_screen.py `
  --manifest evidence/physical/tx/pll-offset-foundation-archive.json `
  --center evidence/physical/tx/board-a-rx0110-board-b-tx0113-pll-center-control-20261128T2252Z.comparison.json `
  --rx-minus4 evidence/physical/tx/board-a-rx0110-board-b-tx0113-rx-offset-minus4-fixed-20261128T2246Z.comparison.json `
  --rx-plus4 evidence/physical/tx/board-a-rx0110-board-b-tx0113-rx-offset-plus4-fixed-20261128T2250Z.comparison.json `
  --tx-minus4 evidence/physical/tx/board-a-rx0110-board-b-tx0113-tx-offset-minus4-20261128T2254Z.comparison.json `
  --tx-plus4 evidence/physical/tx/board-a-rx0110-board-b-tx0113-tx-offset-plus4-20261128T2258Z.comparison.json `
  --output evidence/physical/tx/pll-offset-rx-tx-screen-closure-v2.json
```

The first RX −4 attempt stopped before transmitter arm because firmware printed the PLL state after receiver shutdown had already reset the variable to zero. That failure is retained in [its comparison receipt](../evidence/physical/tx/board-a-rx0110-board-b-tx0113-rx-offset-minus4-20261128T2242Z.comparison.json). RX firmware now reports the applied request captured before shutdown; the corrected build was flashed and the successful RX −4 comparison recorded every requested and reported offset as −4.

Each 4,096-result capture outlasted the TX specimen's 100 ms toneburst deadline. The source had already timed out when host STOP arrived, so replies showed `previous_active=0` and `previous_gate_active=0`. For nonzero TX offsets, both `TX_STOPPED` and final INFO reported center-restore issuance. This verifies the bounded schedule, timeout and firmware shutdown path, but it does not qualify an operator ESTOP while an active gate is on. The offset function has no frequency readback. Results are relative IQ_EST baseband observations only: they do not measure the RF carrier, and they provide no calibrated RF power, spectrum, EIRP or compliance result. ASK/APWR values remain uncalibrated raw controls.

Reproduce one direction at a time with the already identified boards and verify the radio-off status probes before use:

```powershell
$prefix = "evidence/physical/tx/rx-offset-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --channel 1 --window-k 10 --rx-pll-offset-units 4 --output $prefix
```

For the TX setting use `--rx-pll-offset-units 0 --tx-pll-offset-units 4`; use `-4` for the opposite direction. Do not enable both offsets in the same attribution run. The exact image hashes and build resources are in the [RX 0.1.10 receipt/image](../evidence/build/rx-iqest-0.1.10.json) / [binary](../dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin) and [TX 0.1.13 receipt/image](../evidence/build/tx-fixed-2412-0.1.13.json) / [binary](../dist/tx-0.1.13/sdr8266-tx-fixed-2412-0.1.13.bin). The firmware update, validation and current board assignment are summarized in the [implementation handover](INITIAL-IMPLEMENTATION.md#fractional-pll-receiver-and-transmitter-screen--2026-11-28).

## TX 0.1.13 active-gate ESTOP — 2026-11-28 23:04 UTC

Board B / COM24 was first queried read-only and identified as ESP8266EX / 4 MiB / TX fixed 0.1.13, radio off with shutdown readbacks passing ([pre-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230444Z.json)). The existing single-burst controller then armed the reviewed fixed-profile specimen and sent `TX START` followed immediately by `TX ESTOP`. Its start acknowledgement reported the bounded channel-1 / 2412 MHz toneburst with a 100 ms SDK-timer gate deadline, `ask=63`, and `apwr_code=32` (`measured_rf_power=false`).

The stop response reported `reason=emergency-stop`, `previous_active=1`, and `previous_gate_active=1`. Tone-gate-off, PBUS teardown, manual-mode-off and Wi-Fi-off checks all passed. The host receipt records `active_gate_stop_demonstrated=true`, `final_radio_off_checks_passed=true`, and final INFO reports radio off and shutdown checks passed. A separate post-test status-only probe at 23:05:03 UTC also passed ([post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230503Z.json)). The complete [active-ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T230453Z.json) preserves the ARM/START/STOP/INFO responses.

This is **PASS for one firmware-observed active-gate ESTOP on the current TX 0.1.13 specimen**. It extends the earlier 0.1.1 results to the flashed offset-capable firmware. It does not measure RF blanking time, carrier, power, spectrum, occupied bandwidth, EIRP or compliance; the ROM TX-clock state has no readback, and the APWR code is not calibrated. No payload was sent. Reproduce only on the identified owner board in the authorized bounded 2.4 GHz ISM test context with `python tools/sdr8266.py tx-active-estop --board B --port COM24`.

## TX 0.1.13 active-gate ESTOP at offset 4 — 2026-11-28 23:13 UTC

To exercise emergency recovery with a noncenter TX setting, Board B / COM24 first passed a status-only preflight as TX 0.1.13 / ESP8266EX / 4 MiB, radio off, TX PLL offset zero and shutdown checks passed ([receipt](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231345Z.json)). The host armed the fixed 2412 MHz channel-1 profile with `TX ARM LOW_POWER_ISM_2412 OFFSET 4`, then sent START and ESTOP back-to-back. The +4 request is nominally +3,906.25 Hz; ASK 63 and APWR code 32 remained fixed and uncalibrated.

The firmware confirmed `pll_offset_units=4` in its arm/start responses. When ESTOP was handled it reported `previous_active=1`, `previous_gate_active=1`, `previous_pll_offset_units=4`, and `pll_offset_center_restore_issued=1`. Gate-off, PBUS teardown, manual-mode-off and Wi-Fi-off checks passed. Final INFO reported offset zero and center-restore issuance; a separate status query passed with radio off and shutdown checks passing. The [active-stop receipt](../evidence/physical/tx/board-b-active-estop-20261128T231351Z.json) and [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231355Z.json) retain the responses.

The host controller now accepts `tx-active-estop --pll-offset-units N` only for bounded integer N from −12 to +12. For nonzero values it fails qualification unless the stop response identifies the prior offset and center-restore issuance, and final INFO reports center. Native tests cover valid restoration and fail-closed handling when restoration is missing. This physical run is **PASS for the firmware-observed active-gate stop and offset-center restore path at +4 on TX 0.1.13**. It does not measure radiated frequency, RF blanking time, power, spectrum, occupied bandwidth, EIRP or compliance. Reproduce in the same authorized bounded test context with `python tools/sdr8266.py tx-active-estop --board B --port COM24 --pll-offset-units 4`.

## Short-window current-firmware RX/TX comparison — 2026-11-28 23:27 UTC

Board A / COM21 was identified as ESP8266EX RX IQ_EST 0.1.10 with startup radio-off; Board B / COM24 was identified as ESP8266EX fixed TX 0.1.13 with radio-off and TX PLL offset zero. The three-pair comparison used Board A channel 1, `k=10`, decimation 1 and 2,048 results per baseline/active capture. Board B remained on its fixed 2412 MHz channel-1, four 10 ms gated bursts with 10 ms gaps, ASK 63 and APWR code 32. The settings and stimulus were held identical across all pairs; the controls are not RF calibrated.

All six captures passed integrity checks with 64/64 valid paired IQ/E4 records, zero CRC errors, sequence gaps or estimated drops. The conservative minimum-active / maximum-baseline IQ_EST RMS ratio was **33.069× (30.389 dB relative)**. Pairwise ratios were 138.393×, 33.316× and 160.236×. Baseline and active rate estimates differed: baseline medians were 25.823–26.720 kresults/s, while all active medians were 24.495 kresults/s. Cycle-counter acquisition durations were 78.764–81.849 ms for baselines and 84.895–85.337 ms for active captures.

| Pair | Baseline rate (kresults/s) | Active rate (kresults/s) | Baseline / active cycle duration (ms) | Active / baseline RMS |
|---:|---:|---:|---:|---:|
| 1 | 26.578 | 24.495 | 79.223 / 84.895 | 138.393× |
| 2 | 25.823 | 24.495 | 81.849 / 85.337 | 33.316× |
| 3 | 26.720 | 24.495 | 78.764 / 85.195 | 160.236× |

The short CF32 captures contain a strong relative response, but their spectral/envelope signature did not independently classify the transmitted pulse train. Replaying all three baseline/active pairs through the updated [burst-envelope analyzer](../tools/analyze_tx_envelope.py) measured a baseline-derived threshold of 0.023657 and one contiguous high segment per active capture, 63.687, 64.667 and 63.687 ms from capture start. These durations use each rounded block's actual time at that capture's derived rate. It did not resolve four separate 10 ms pulses or their 10 ms gaps. The envelope result is **INCONCLUSIVE** for physical pulse timing because the IQ_EST estimator/AGC temporal response is not independently characterized.

The paired sparse E4 series was analyzed independently at each sidecar's derived cadence (6.124–6.680 kresults/s). A target 1 ms mean envelope, using actual rounded block durations of 0.929–1.054 ms, and a pooled radio-off 99th-percentile threshold of 4,054,780 raw register units produced one contiguous above-threshold segment per active capture: 62.707, 63.687 and 62.707 ms. It likewise did not resolve four pulses or their gaps. One baseline capture contained brief 0.929 and 1.859 ms excursions, which raised the pooled threshold; the other two baselines had no above-threshold windows. E4 values are uncalibrated register readings, not RF power. This second estimator view corroborates that the saved captures do not resolve pulse timing; it does not establish the physical RF gate waveform. The E4 result is **INCONCLUSIVE**.

The transmitter had self-timed out by the time the host STOP was processed in all three pairs (`previous_active=0`, `previous_gate_active=0`). Shutdown readbacks passed; this comparison does not test an in-gate stop. The captures themselves were shorter than 100 ms, but host/controller transfer overhead means the source timeout still preceded STOP. No calibrated carrier frequency, RF power, spectrum, occupied bandwidth, EIRP, compliance or payload decode was established.

The [comparison receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.comparison.json) links every raw wire, CF32, E4 and metadata capture. The [IQ envelope receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope.json) records per-capture sample rates and segment results; the reproducible [paired E4 analysis receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json) records the independent register-series result and hashes. Post-test status-only probes again reported Board A radio off with AGC restored ([RX receipt](../evidence/physical/rx/board-a-after-short-window-20261128T2335Z.json)) and Board B radio off with TX shutdown checks passed ([TX receipt](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T233514Z.json)).

Reproduce the capture and analysis with:

```powershell
$prefix = "evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-retest"
.\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 2048 --channel 1 --window-k 10 --rx-pll-offset-units 0 --tx-pll-offset-units 0 --output $prefix
.\.venv\Scripts\python.exe tools/analyze_tx_envelope.py `
  --baseline "$prefix-baseline-01.cf32" --baseline "$prefix-baseline-02.cf32" --baseline "$prefix-baseline-03.cf32" `
  --active "$prefix-active-01.cf32" --active "$prefix-active-02.cf32" --active "$prefix-active-03.cf32" `
  --output "$prefix.envelope.json"
```

## RX +8 PLL placement and fixed ASK pilots — 2026-11-29 00:14–00:28 UTC

The boards were reidentified before the radio tests: Board A / COM21 was ESP8266EX RX IQ_EST 0.1.10, and Board B / COM24 was ESP8266EX fixed TX 0.1.13. Both are 4 MiB / 80 MHz. The RX controller and CLI now pass a bounded receiver PLL offset to the existing fixed envelope-pilot test; the transmit waveform remains one of the two reviewed eight-symbol patterns. The controller accepts TX 0.1.12 or 0.1.13 only when firmware advertises the exact fixed pattern capability. No firmware was changed or flashed.

### Four-pulse tone placement

At RX +8 (requested +7,812.5 Hz), with TX centered, Board A captured three baseline/active pairs of 4,096 results at `k=10`, decimation 1. Each capture passed 128/128 paired IQ/E4 frames. The minimum active / maximum baseline I/Q RMS ratio was 19.354× (25.735 dB relative); pair ratios were 37.336×, 19.354× and 40.311×. The active strongest DFT bins moved near zero to +83.7, +180.7 and +282.6 Hz, while baselines peaked at DC. These are capture-relative bins under the estimator's measured cadence, not calibrated LO or RF frequency.

The rate-corrected 1 ms IQ envelopes still contain one 62.930–63.827 ms region per active capture, not four pulse intervals. The sparse E4 windows were inconsistent across the three captures: one contained a 62.707 ms region, one contained many irregular 0.973–2.918 ms excursions, and one contained a 61.387 ms region. The paired [envelope receipt](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.envelope.json) therefore remains **INCONCLUSIVE** for gate timing. The [comparison](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), six captures and their [per-capture spectra](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z-active-01.cf32.analysis.json) preserve the source data. The transmitter had self-timed out before the host STOP; this was not an active-gate stop test.

### Fixed-gain balanced pilot

The reviewed `10101010` ASK amplitude pilot at RX +8 produced **INCONCLUSIVE** E4 classification: the existing per-pair gate passed 2/3 pairs, with pair 1's active-over-baseline margin 0.187 (required 0.20). Complex-I/Q magnitude passed 0/3. A phase-invariant complex-vector diagnostic scored 0.702–0.750 with 0.40–0.58 active-over-baseline and 0.40–0.55 expected-over-alternative margins in all three pairs; it remains explicitly exploratory and does not affect qualification. See the [pilot receipt](../evidence/physical/link/board-b-to-board-a-pilot-10101010-rx-plus8-k12-20261129T002009Z.pilot-link.json).

The orthogonal `11001100` ASK pilot at the same RX setting passed the existing **E4 pattern gate in all three pairs**. E4 active correlations were 0.960–0.990, each clearing both the 0.80 absolute threshold and the 0.20 baseline/alternative margins. Complex-I/Q magnitude passed 0/3; the exploratory complex-vector scores were 0.784–0.855 but remain unqualified. The source reported all eight states complete, maximum symbol lateness 20–22 µs, and firmware shutdown readbacks passed in all three pairs. This is **PASS for E4 raw-register pattern detection in this fixed two-board setup**, not complex-I/Q demodulation, payload reception, calibrated RF level, spectrum, or compliance. The [receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-k12-20261129T002228Z.pilot-link.json) retains every paired capture and source response.

Repeating `11001100` with RX +8 and runtime AGC was **INCONCLUSIVE**: E4 passed 0/3 and complex-I/Q magnitude 0/3. The exploratory vector scored 0.58–0.78, with the active-over-baseline margin failing in pair 2. All three fixed sources completed and passed shutdown readbacks; see the [AGC receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-agc-k12-20261129T002457Z.pilot-link.json). Across the fixed-gain `11001100` and AGC runs, 12/12 captures passed transport integrity.

Independent post-test probes confirmed Board A radio off with AGC restored ([RX status](../evidence/physical/rx/board-a-after-plus8-pilot-20261129T002853Z.json)) and Board B radio off with gate, PBUS, manual-mode and Wi-Fi shutdown checks passing ([TX status](../evidence/physical/tx/board-b-tx-toneburst-status-20261129T002629Z.json)). All RF tests remained operator-started on channel 1 / 2412 MHz using fixed ASK/APWR inputs 32/63 and 32; the codes are uncalibrated. No payload was sent.

Reproduce the fixed-gain balanced pilot screen with the reidentified ESP8266 boards:

```powershell
$prefix = "evidence/physical/link/pilot-plus8-retest-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
.\.venv\Scripts\python.exe tools/sdr8266.py tx-envelope-pilot --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 12 --gain-profile sp8esa-rf0-vga0 --pattern-bits 11001100 --rx-pll-offset-units 8 --output $prefix
```

### Synthetic complex-vector detector screen — 2026-11-29

The new [reproducible qualification tool](../tools/qualify_pilot_vector_nulls.py) holds the existing candidate thresholds fixed at 0.80 absolute correlation, 0.20 active-over-baseline margin and 0.20 expected-over-alternative margin. It uses 4,096 complex samples at 583 Hz, the physical capture's approximate cadence, and the same 20 ms start / ±1% period search. The [500-trial receipt](../evidence/offline/pilot-vector-null-screen-seed8266-500trials.json) records ideal synthetic positive-control passes of 488/500 for each reviewed pattern. Its independent negative pair screens produced false pattern hits in 16/500 white-noise pairs (3.2%), 4/500 slow-drift pairs (0.8%), and 25/500 tone-plus-noise pairs (5.0%); an unrelated, non-reviewed eight-state ASK source produced 0/500 hits. These fixtures are stress cases, not calibrated ESP8266 estimator or band-noise models.

Reducing the fit period tolerance from ±1% to ±0.5% made little difference: the [second 500-trial receipt](../evidence/offline/pilot-vector-null-screen-seed8266-500trials-period005.json) records 3.2%, 0.8%, 4.8% and 0/500 respectively. The actual fixed-gain `11001100` vector scores were 0.855, 0.779 and 0.851, with active-over-baseline margins 0.500, 0.431 and 0.581. The existing 0.80 absolute threshold therefore still passes only 2/3 pairs; the vector metric remains **EXPLORATORY_NOT_QUALIFIED**. Tightening the search alone does not solve the false-hit behavior, and these values do not demote the separate E4 result.

Reproduce either screen with `python tools/qualify_pilot_vector_nulls.py --trials 500 --seed 8266`; add `--period-tolerance 0.005` to reproduce the narrower search. The workflow reruns a 150-trial deterministic screen on every push and pull request. The next useful hardware discriminator is a longer fixed code with a prequalified matched detector; repeating the same eight-state pilots would not answer the current false-hit question. The displayed Board A and Board B post-test receipts report both radios off.

The latest 00:52 UTC status-only recheck confirms Board A RX 0.1.10 radio-off / AGC-restored and Board B TX 0.1.13 radio-off / shutdown-checked ([Board A](../evidence/physical/rx/board-a-next-gate-status-20261129T0052Z.json), [Board B](../evidence/physical/tx/board-b-next-gate-status-20261129T0052Z.json)). Neither probe started acquisition or transmission.

Disposition: repeated E4 detector-register envelope response only. Complex-I/Q symbol recovery, framed payload, calibrated output power, spectrum, bandwidth, EIRP and compliance remain unqualified or NOT-RUN.


## Fixed 31-chip long-code ASK pilot — 2026-11-29

### Build, flash and bounded source

The pinned ESP8266 TX build produced [TX 0.1.14](../dist/tx-0.1.14/sdr8266-tx-fixed-2412-0.1.14.bin), 288,256 bytes, SHA-256 8D8B32B459C216B11BECE5C1E3B7E09E55FD2EB5A62A2650ECD85643EB630320; see the [build receipt](../evidence/build/tx-fixed-2412-0.1.14.json) and [SHA256SUMS](../dist/tx-0.1.14/SHA256SUMS.txt). PlatformIO used ESP8266 platform 4.2.1, Arduino core 3.1.2, the pinned Xtensa toolchain and ESP12E/80 MHz settings. Image header/checksum validation passed. After a fresh identity check and private full-flash backup verification, only Board B / COM24 was flashed with esptool 4.14.0 using: python -m esptool --chip esp8266 --port COM24 --baud 115200 write_flash --flash_size keep --flash_mode keep --verify 0x000000 dist/tx-0.1.14/sdr8266-tx-fixed-2412-0.1.14.bin. Read-only post-flash identity reports ESP8266EX / 4 MiB / TX 0.1.14 / radio off. Board A / COM21 remains RX IQ_EST 0.1.10.

The new fixed source emits the 31-bit sequence 1000110111010100001001011001111, with 100 ms symbols and 3.1 s total active time, only after explicit ARM and START. Startup remains radio-off. It is fixed to channel 1 / 2412 MHz, ASK mark 32 / space 63 and APWR input code 32; these raw controls are not calibrated power. The firmware applies a 3.3 s gate deadline. Every tested schedule reported all 31 bits started, 30 symbol updates, no more than 22 µs symbol lateness, completion and TX gate/PBUS/manual-mode/Wi-Fi shutdown checks. The host controller verifies TX 0.1.14 and the advertised long-code capability, requires different ESP8266 boards, and uses only a bounded explicit schedule. No payload or arbitrary waveform was sent.

### Synthetic E4 gate and offline replay

The scalar E4 detector uses positive mark-high normalized correlation over the central 60% of each symbol, a 0.80 active-score threshold, a 0.20 active-over-baseline margin, ±0.5% symbol-period tolerance and a 0–0.5 s start search. Its [seeded 500-trial screen](../evidence/offline/long-code-e4-pilot-start500ms-gate080-seed8266-500trials.json) contains 499/500 synthetic positive passes and zero false hits in each of six 500-trial null classes (3,000 tested null pairs total). With the broader 500 ms search, a 0.65 threshold produced 2/100 white-noise false hits; 0.75 produced one false hit in 500 unrelated balanced codes. The 0.80 threshold removed observed hits in these seeded controls while retaining 99.8% positive passes. A second [500-trial screen at ±2% period tolerance](../evidence/offline/long-code-e4-pilot-start500ms-period002-gate080-seed8266-500trials.json) also retained 499/500 positive passes and zero observed false hits in every null class. Both screens are synthetic scalar controls, not calibrated ESP8266 PHY/noise models, and do not prove physical receiver performance.

The new [replay_long_code_pilot.py](../tools/replay_long_code_pilot.py) reprocesses saved CF32/E4 data without opening serial ports. It verifies the comparison, per-capture receipt, wire, CF32, sidecar and E4 hashes, then reruns the current complex-I/Q and E4 detectors. The CLI exposes `--e4-period-tolerance` for an explicit timing search; its default remains ±0.5%. The original physical comparison receipts are retained unchanged so their initially applied gates remain visible.

The synchronous RX firmware acquires all requested samples before emitting RX_BEGIN; therefore a host command at RX_BEGIN would arrive after the measurement. The controller starts the source in the existing before_capture hook after RX_PREPARE and immediately before the RX capture command. A post-RX_BEGIN trigger experiment was removed before physical use.

### Physical two-board results

Before and after the tests, Board A / COM21 was identified as ESP8266EX RX 0.1.10 / 4 MiB / 80 MHz and Board B / COM24 as ESP8266EX TX 0.1.14 / 4 MiB / 80 MHz. All preflight and postflight probes reported radio off; Board A restored AGC and Board B passed shutdown checks. See the [01:43 preflight](../evidence/physical/rx/board-a-pre-long-code-realigned-20261129T0143Z.json) / [TX preflight](../evidence/physical/tx/board-b-pre-long-code-realigned-20261129T0143Z.json) and [postflight A](../evidence/physical/rx/board-a-post-long-code-realigned-20261129T0144Z.json) / [postflight B](../evidence/physical/tx/board-b-post-long-code-realigned-20261129T0144Z.json).

All five fixed schedules completed and passed firmware shutdown checks. All ten 4,096-result RX captures passed framing and raw/sidecar hash checks, with zero CRC errors or sequence gaps. Each capture spans about 7.03 s at the observed 582.27 IQ_EST results/s; the stride-4 E4 series is about 145.57 readings/s. The same fixed-gain profile, RX PLL +8 setting, 2412 MHz channel, ASK/APWR controls and capture settings were used throughout.

| Physical run | Pairs | E4 active scores | E4 baseline scores | E4 margins | Result under current 0.80 / 0.20 gate |
|---|---:|---|---|---|---|
| [01:18 initial pair replay](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-20261129T0206Z.json) | 1 | 0.7658 | 0.2603 | 0.5055 | 0/1 detected |
| [01:33 three-pair replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-20261129T0206Z.json) | 3 | −0.1286, 0.9189, 0.9750 | 0.4278, 0.3258, 0.2486 | −0.5564, 0.5930, 0.7264 | 2/3 detected |
| [01:43 repeat replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-20261129T0206Z.json) | 1 | 0.5838 | 0.3053 | 0.2786 | 0/1 detected |

Across the five pairs, E4 passed in 2/5 and complex-I/Q passed in 0/5. The resulting physical fixed-code receive disposition is **INCONCLUSIVE**. The 01:33 execution receipt used the earlier 0.65 E4 threshold and a narrower search; the linked hash-checked replay recalculates its scores using the current 0.80 threshold and 500 ms search. The 01:43 pair also remains INCONCLUSIVE under both thresholds. This evidence supports only intermittent relative E4 estimator response to the fixed source; it does not demonstrate reliable symbol recovery, arbitrary data, a two-way link, calibrated RF amplitude/frequency, sensitivity, spectrum, occupied bandwidth, EIRP or compliance.

The [±2% timing replays](../evidence/physical/link) kept the same 0.80 / 0.20 decision gates and also detected only 2/5 `k=12` pairs. Several radio-off baseline scores increased under the wider search, so expanding the timing window did not resolve the inconsistent result. The ±0.5% default was retained.

Reproduce the offline screen and reanalysis with:

    .\.venv\Scripts\python.exe tools\qualify_e4_long_code_pilot.py --trials 500 --seed 8266 --output evidence/offline/new-e4-screen.json
    .\.venv\Scripts\python.exe tools\replay_long_code_pilot.py --comparison evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.json --output evidence/physical/link/new-long-code-replay.json

Reproduce a bounded physical run only after fresh radio-off identity probes on the two intended ESP8266 boards:

    $prefix = "evidence/physical/link/long-code-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    .\.venv\Scripts\python.exe tools\sdr8266.py tx-long-code-pilot --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 12 --gain-profile sp8esa-rf0-vga0 --rx-pll-offset-units 8 --output $prefix

The `k=12` block spans about 7.03 s but yields only about 14.6 E4 readings per 100 ms symbol. A separate `k=11` test below increases the observed cadence while retaining the complete code inside each capture.

### Receiver cadence and repeatability at k=11 — 2026-11-29 02:22–02:24 UTC

After the `k=12` timing-window search failed to improve its 2/5 detector rate, one receiver setting was changed: estimator window `k=11`. Board A / COM21 remained RX IQ_EST 0.1.10 and Board B / COM24 remained TX 0.1.14. The source code, channel 1 / 2412 MHz, fixed RF0/VGA0 gain, receiver PLL +8, 4,096-result capture and 16x decimation were held constant. The fail-closed controller verified the source radio-off before each baseline, checked the full-code fit before arming TX, then required the same fixed ARM/START and shutdown acknowledgments.

The 4,096-result blocks lasted 3.681 s, long enough to contain the 3.1 s source sequence. Measured IQ_EST rates were 1,112.92, 1,112.84 and 1,112.75 results/s; paired stride-4 E4 rates were 278.23, 278.21 and 278.19 readings/s, or about 27.8 E4 readings per 100 ms symbol. The 100 ms source completed all 31 chips on all three trials; maximum symbol lateness was 21–22 µs. Capture integrity and source gate/PBUS/manual-mode/Wi-Fi shutdown checks passed in every pair.

| Pair | E4 active correlation | E4 radio-off baseline | Margin | CF32 active correlation | Disposition |
|---:|---:|---:|---:|---:|---|
| 1, initial run | 0.9262 | 0.4250 | 0.5012 | 0.2257 | E4 PASS; CF32 no detection |
| 1, repeat run | 0.8638 | 0.4498 | 0.4140 | 0.4026 | E4 PASS; CF32 no detection |
| 2, repeat run | 0.8019 | 0.3202 | 0.4818 | 0.4467 | E4 PASS; CF32 no detection |

The fixed mark-high code passed the predeclared E4 gate (active ≥0.80 and active-minus-baseline ≥0.20) in **3/3 matched pairs**. Complex-I/Q remained **0/3**, with its active scores below the 0.80 gate. This is **PASS for repeatable detection of this one known code through the undocumented relative E4 estimator at `k=11` only**. It does not decode payloads or qualify a general I/Q receiver, reliable arbitrary data, absolute sensitivity, RF power, spectrum, occupied bandwidth, EIRP or compliance.

The controller produced the [one-pair comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.json) and [two-pair repeat comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.json). Current-code, serial-free [hash-checked replay of the first pair](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.replay-20261129T0225Z.json) and [both repeats](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.replay-20261129T0225Z.json) independently confirms the scores and TX control integrity. Final status-only probes confirm Board A [RX radio off](../evidence/physical/rx/board-a-post-k11-long-code-20261129T0223Z.json) and Board B [TX radio off with all shutdown checks](../evidence/physical/tx/board-b-post-k11-long-code-20261129T0223Z.json).

Reproduce the `k=11` test after fresh identity/status checks on the two intended ESP8266 boards by adding `--window-k 11` to the physical-run command above. For an offline timing-sensitivity comparison, pass `--e4-period-tolerance 0.02` to `replay_long_code_pilot.py` and the corresponding `--period-tolerance 0.02` to `qualify_e4_long_code_pilot.py`; the default analysis remains ±0.5%.

## Fixed 40-bit ASK frame — 2026-11-29

### Firmware and bounded source

Board B / COM24 was reidentified as ESP8266EX / 4 MiB / 80 MHz before flashing TX 0.1.15. The pinned PlatformIO build passed image validation and produced the 288,672-byte [firmware image](../dist/tx-0.1.15/sdr8266-tx-fixed-2412-0.1.15.bin), SHA-256 `CF92AE7E1FF5BDE16EB39A63DAD09D9E5731D04B6B448C7E162B80AD27F6680A`; see the [build receipt](../evidence/build/tx-fixed-2412-0.1.15.json). Board B was flashed only after a fresh identity/status probe and image-hash validation. The post-flash response identified ESP8266EX and confirmed the image hash; Board A / COM21 remained on RX IQ_EST 0.1.10.

The new frame mode is fixed in firmware as `55 d3 01 a5 f5`: alternating preamble, sync `d3`, sequence `01`, payload `a5`, and CRC-8/ATM `f5`. It sends 40 bits at 33.33 bit/s, one 30 ms symbol per bit, for 1.2 s total. The source uses channel 1 / 2412 MHz, ASK32 for marks and ASK63 for spaces, with the tone gate enabled in both states. Startup is radio-off; explicit ARM and START commands are required. Automatic frame completion and an independent 1.4 s SDK timer hard gate return to radio-off. This mode accepts no arbitrary payload or waveform. ASK/APWR inputs are uncalibrated digital controls, not measured RF power.

### Matched physical results

The host issued the RX capture request before starting TX, with a 250 ms RX-first delay to allow the synchronous finite capture to begin before the frame. At receiver `k=11`, RF0/VGA0 fixed gain, channel 1, 4,096 requested IQ_EST results and 16x E4 decimation, three matched radio-off / active pairs were acquired. All six captures passed wire/hash integrity checks, and all three TX schedules completed 40 bits, reported 39 symbol updates, and passed gate/PBUS/manual-mode/Wi-Fi shutdown readbacks. The two-pair repeat reports maximum symbol lateness of 21–22 µs. Both final independent status probes reported the intended ESP8266 boards radio-off, with Board A AGC restored.

| Pair | Receiver baseline | Active E4 result | Active complex-I/Q magnitude | Source schedule |
|---:|---|---|---|---|
| 1 | No fixed frame decoded | Fixed frame + CRC PASS | FAIL | Completion and shutdown PASS |
| 2 | No fixed frame decoded | Fixed frame + CRC PASS | FAIL | Completion and shutdown PASS |
| 3 | No fixed frame decoded | Fixed frame + CRC PASS | INCONCLUSIVE | Completion and shutdown PASS |

The active E4 decoder recovered `d3 01 a5 f5` after the `55` preamble and validated the expected CRC in **3/3** captures. The baseline decoder returned no frame in **0/3** captures. The CF32/IQ-magnitude detector did not resolve a frame in any active capture; the successful decode uses only the relative E4 estimator stream. The E4 cadence was about 279 readings/s (roughly 8.4 readings per 30 ms symbol), while IQ_EST cadence was about 1,116 results/s. This qualifies only the same known short frame under this exact two-board configuration. It does not demonstrate variable payload support, broad operating margin, reliable arbitrary data, continuous streaming, calibrated sensitivity, frequency accuracy or output power.

Two earlier gated-OOK trials with TX 0.1.14 are retained: [initial OOK run](../evidence/physical/link/board-b-to-board-a-ask-k11-20261129T0233Z.ask-link.json) and [RX-first OOK repeat](../evidence/physical/link/board-b-to-board-a-ask-k11-rxfirst-20261129T0238Z.ask-link.json). Both preserved capture integrity and TX shutdown checks but failed to recover sync/CRC. Starting RX before TX did not fix that OOK result. The subsequent two-level ASK mode is a distinct tested waveform and must not be described as an OOK pass.

The matched-run receipts are the [initial pair](../evidence/physical/link/board-b-to-board-a-ask-level-k11-20261129T0249Z.ask-link.json) and [two-pair repeat](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z.ask-link.json). The three active captures were independently reprocessed without hardware by the [hash-checking ASK replay tool](../tools/replay_ask_frame.py): [pair 1](../evidence/physical/link/board-b-to-board-a-ask-level-k11-20261129T0249Z-active-01.ask-replay-20261129T025702Z.json), [pair 2](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z-active-01.ask-replay-20261129T025702Z.json), [pair 3](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z-active-02.ask-replay-20261129T025702Z.json). All three replay receipts verify capture and input-file hashes and report `hardware_accessed=false`.

The final status-only probes report Board A [RX 0.1.10 radio-off with AGC restored](../evidence/physical/rx/board-a-final-ask-level-20261129T025049Z.json) and Board B [TX 0.1.15 radio-off](../evidence/physical/tx/board-b-final-ask-level-20261129T025049Z.json). See also the [post-flash TX status](../evidence/physical/tx/board-b-after-0.1.15-flash-20261129T0251Z.json).

Reproduce the same fixed frame after fresh identity and radio-off checks on the two intended ESP8266 boards. Use a new output prefix so prior evidence remains unchanged:

    $prefix = "evidence/physical/link/ask-level-k11-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    .\.venv\Scripts\python.exe tools\sdr8266.py tx-ask-link --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 11 --gain-profile sp8esa-rf0-vga0 --output $prefix

Physical custom TX remains limited to the authorized low-power 2.4 GHz ISM operation. No calibrated carrier frequency, power, occupied bandwidth, EIRP or compliance measurement was made.

### Receiver window and board-role replication — 2026-11-29 03:05–03:12 UTC

At `k=10`, the original Board B TX 0.1.15 → Board A RX 0.1.10 direction repeated the same fixed frame three times. E4 decoded sequence, payload and CRC in 3/3 active captures; all 3 radio-off baselines had no frame; all captures passed integrity and all TX completion/shutdown checks passed. The [comparison receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z.ask-link.json) and three [hardware-free replays](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z-active-01.ask-replay-20261129030729.json), [2](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z-active-02.ask-replay-20261129030729.json), [3](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z-active-03.ask-replay-20261129030729.json) independently confirm the frame via E4. CF32/IQ-magnitude failed in all three active records. The conservative active/max-baseline IQ_EST RMS ratio was 4.350; it is an uncalibrated relative estimator statistic, not received power.

To check whether the result depended on the initial board assignment, the boards were reidentified, radio-off verified and roles reversed: Board A received the already hash-validated TX 0.1.15 image; Board B received RX 0.1.10. Both images were flashed through ROM serial download with esptool 4.14.0 and `--verify`; both reports identified ESP8266EX / 4 MiB. At the same `k=10`, channel, gain profile, 4,096 IQ_EST results, decimation and fixed frame, E4 again decoded 3/3 active captures, with 0/3 baseline decodes and CF32/IQ-magnitude failing 0/3. Every bounded source schedule completed and passed shutdown checks. The [role-reversed comparison](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944.ask-link.json) and its three [hardware-free replays](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944-active-01.ask-replay-20261129031050.json), [2](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944-active-02.ask-replay-20261129031050.json), [3](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944-active-03.ask-replay-20261129031050.json) verify the data and hashes. The conservative active/max-baseline IQ_EST RMS ratio was 2.966, also uncalibrated.

This adds repeatability across both supplied boards and `k=10` / `k=11` receiver configurations: the fixed E4 decoder passed all 9 active frames and rejected all 9 baselines. It still tests one known frame at one fixed symbol rate and one receiver gain setting; it does not qualify arbitrary payloads or continuous communication. After the role-reversed test, Board A was restored to RX 0.1.10 and Board B to TX 0.1.15. Latest independent status probes identify ESP8266EX / 4 MiB devices, confirm Board A AGC restored and both radios off: [Board A](../evidence/physical/rx/board-a-final-restored-20261129031200.json), [Board B](../evidence/physical/tx/board-b-final-restored-20261129031200.json). Pre-swap and reverse-role status reports are retained in the same RX/TX evidence folders.

### Fixed ASK profile expansion and k=11 replay — 2026-11-29 03:34–03:59 UTC

TX 0.1.16 adds two immutable frame profiles alongside original profile 0:

| ID | Fixed frame | Sequence | Payload | CRC-8 |
|---:|---|---:|---:|---:|
| 0 | `55 d3 01 a5 f5` | `01` | `a5` | `f5` |
| 1 | `55 d3 02 3c 0c` | `02` | `3c` | `0c` |
| 2 | `55 d3 03 96 46` | `03` | `96` | `46` |

Each profile uses the same 40-bit / 33.33 bit/s / 1.2 s bounded ASK waveform. The firmware accepts only the three named frames; profiles 1 and 2 require the explicit `TX START ASK_LEVEL_FRAME PROFILE 1` or `PROFILE 2` command. TX 0.1.16 starts with the radio disabled and still requires explicit ARM and START. Channel 1 / 2412 MHz, ASK32 marks, ASK63 spaces and APWR input 32 were used. Those numeric register settings are uncalibrated and do not state output power.

The pinned ESP8266 build produced the 289,104-byte [TX 0.1.16 image](../dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin), SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34`; the [build receipt](../evidence/build/tx-fixed-2412-0.1.16.json) records toolchain and image identity. Board B / COM24 was reidentified, flashed with verification, and used as TX. The boards were then swapped for the role-reversal screen; each remained one of the two identified ESP8266EX / 4 MiB devices. Afterward Board A / COM21 was restored to RX 0.1.10 and Board B / COM24 to TX 0.1.16. Fresh final probes again report radio off and Board A AGC restored: [Board A](../evidence/physical/rx/board-a-post-k11-profile-reanalysis-20261129T0359Z.json), [Board B](../evidence/physical/tx/board-b-post-k11-profile-reanalysis-20261129T0359Z.json).

At `k=10`, TX Board B → RX Board A produced CRC-valid E4 decodes for 5/6 captures in the first pass: profiles 0 and 1 each decoded once; profile 2 decoded in 3/3 repeats while its initial single capture remained INCONCLUSIVE. The reverse-role A → B screen then decoded all nine transmissions (3/3 for every profile). Across both directions, this is 14/15 valid frame decodes. All 15 radio-off baselines had no CRC-valid expected profile. All 15 schedules completed and passed shutdown checks; every paired IQ/E4 capture passed transport integrity.

At `k=11`, TX Board B → RX Board A decoded profile 0 in 3/3 and profile 2 in 3/3. Profile 1 decoded in 2/3; the remaining capture found a preamble/sync candidate with one measured sync-bit error but no CRC-valid complete frame, so it remains INCONCLUSIVE. The third profile-2 capture also had one measured sync-bit error but recovered the exact sequence, payload and CRC; it now passes the improved exact-profile gate. The nine matched radio-off baselines produced zero CRC-valid frame passes; one had a partial sync candidate and no valid CRC. All nine TX schedules completed and passed shutdown, and all 18 captures passed integrity checks. The original k11 profile receipts preserve the strict-decoder results; the [new per-capture hash-checked replay receipts](../evidence/physical/link) record the reanalysis. Representative cases are profile 1 [active INCONCLUSIVE](../evidence/physical/link/board-b-profile-1-to-board-a-k11-20261129T0351Z-active-01.ask-replay-20261129T0358Z.json), profile 2 [one-sync-error CRC PASS](../evidence/physical/link/board-b-profile-2-to-board-a-k11-20261129T0352Z-active-03.ask-replay-20261129T0358Z.json), and profile 1 [radio-off partial candidate](../evidence/physical/link/board-b-profile-1-to-board-a-k11-20261129T0351Z-baseline-01.ask-replay-20261129T0358Z.json).

Across all profile tests, 22/24 active frames have a complete expected profile/CRC E4 decode, with two INCONCLUSIVE; 0/24 matched radio-off baselines pass a complete CRC-valid frame. Complex-I/Q magnitude decoded 0/24. This supports fixed-profile, short-frame E4 estimator reception under these two-board settings, not general I/Q demodulation or continuous communication. One accepted sync-bit error is allowed only when sequence, payload and CRC agree exactly with the selected immutable profile. A sync candidate without a valid complete CRC remains INCONCLUSIVE. The synthetic [profile decoder qualification receipt](../evidence/offline/ask-frame-profile-sync-tolerance-20261129.json) and its [I/Q fixtures](../research/fixtures/ask-frame-profiles-sync-tolerance) include exact profiles, CRC corruption, wrong profile, one-sync-error and noise-only cases.

The host suite passes **200 tests**; `compileall`, the four pinned ESP8266 specimen builds and `git diff --check` pass. This was a bounded, low-power, channel-1 ISM experiment only. No calibrated RF power, carrier accuracy, sensitivity, occupied bandwidth, spectrum, EIRP or compliance measurement was made. Arbitrary frames, variable-rate margin and continuous communication remain NOT-RUN.

To reproduce the synthetic profile qualification:

    .\.venv\Scripts\python.exe tools\qualify_ask_frame.py --output-dir research/fixtures/ask-frame-profiles-sync-tolerance --receipt evidence/offline/ask-frame-profile-sync-tolerance-20261129.json

To replay a saved active capture, let the receipt select its recorded fixed profile. For a radio-off baseline, specify the profile under test. For example:

    .\.venv\Scripts\python.exe tools\replay_ask_frame.py --capture evidence/physical/link/board-b-profile-1-to-board-a-k11-20261129T0351Z-baseline-01.capture.json --output evidence/physical/link/board-b-profile-1-to-board-a-k11-20261129T0351Z-baseline-01.ask-replay-new.json --frame-id 1

The replay tool verifies the saved CF32/E4 hashes and does not open a serial port. A physical reproduction uses `tools/sdr8266.py tx-ask-link --frame-id {0,1,2}` on freshly identified Board B / COM24 while capturing with Board A / COM21. Each transmission still requires explicit arm/start and is bounded to a 1.2 s waveform and 1.4 s shutdown deadline.

### Fixed gain versus AGC, profile 0 repeat — 2026-11-29 04:16–04:22 UTC

After the three-profile campaign, Board A / COM21 was reidentified as ESP8266EX RX IQ_EST 0.1.10 / 4 MiB / 80 MHz, radio off, with AGC restored. Board B / COM24 was reidentified as ESP8266EX TX 0.1.16 / 4 MiB / 80 MHz, radio off with shutdown checks passing. Both are CH340 USB-to-UART devices. The receiver protocol reports the expected finite IQ_EST/IQ/E4 format; the transmitter advertises the three fixed ASK profiles.

The first three-pair run repeated fixed profile 0 (`55 d3 01 a5 f5`) at `k=11` with receiver AGC. It decoded **0/3** active frames through E4 and 0/3 through CF32 magnitude; the matched baselines had no CRC-valid frame, with one incomplete sync candidate. The conservative active / maximum-baseline IQ_EST RMS ratio was 0.915. All six captures passed transport integrity and all three bounded TX schedules completed with shutdown checks.

Immediately afterward, the same profile and capture settings were repeated with the `sp8esa-rf0-vga0` fixed-gain profile. E4 recovered the exact sequence, payload and CRC in **3/3** active captures; CF32 magnitude remained 0/3. All three matched radio-off baselines had no frame candidate or CRC pass. The conservative active / maximum-baseline IQ_EST RMS ratio was 1.075. All six captures passed integrity and all three TX schedules completed with shutdown checks. The corresponding run receipts are [AGC](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z.ask-link.json) and [fixed gain](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json). Hash-checked current-code replays are retained for [AGC active](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z-active-01.ask-replay-20261129T0418Z.json), [AGC baseline](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z-baseline-01.ask-replay-20261129T0418Z.json), [fixed-gain active](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z-active-01.ask-replay-20261129T042247Z.json), and [fixed-gain baseline](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z-baseline-01.ask-replay-20261129T042247Z.json); each aggregate receipt links the remaining captures and replays.

The measured finite estimator cadence was 1,115.5 IQ_EST results/s and 278.9 sparse E4 readings/s in the AGC captures, versus 1,115.2 IQ_EST results/s and 278.8 E4 readings/s at fixed gain. These are host-delivered estimator outputs from the finite capture, not the undocumented internal RF ADC rate or a continuous-stream guarantee.

This back-to-back screen supports a receiver-setting effect in the E4 decode outcome, but the setting order was not randomized and ambient RF was not controlled. It is a small, fixed-profile observation rather than a general AGC or receiver-sensitivity qualification. The numeric ASK/APWR inputs and E4 scale remain uncalibrated. Independent post-run probes report both radios off and the receiver restored to AGC: [Board A](../evidence/physical/rx/board-a-post-agc-profile-k11-20261129T0418Z.json), [Board B](../evidence/physical/tx/board-b-post-agc-profile-k11-20261129T0418Z.json). The next receiver gate remains complex-I/Q symbol recovery and cadence/quantization characterization, separate from the E4 estimator result.

## ASK frame cadence and independent PLL offset screen — 2026-11-29 04:36–05:00 UTC

The next screen separated receiver PLL changes from transmitter PLL changes and compared the higher-cadence RX setting with the previously successful E4 setting. Board B / COM24 TX 0.1.16 sent only fixed profile 0 (`55 d3 01 a5 f5`) on channel 1 / 2412 MHz; Board A / COM21 ran RX IQ_EST 0.1.10. Every full run used three interleaved radio-off / active pairs, RF0/VGA0 receiver gain and a 4,096-result finite capture. Offset values were requested in signed steps of 976.5625 Hz; `+8` and `−8` are nominal ±7,812.5 Hz settings, not calibrated carrier measurements. RX and TX offsets were changed separately, and TX remained inside the authorized low-power 2.4 GHz ISM test context.

| RX `k` / decimation | RX offset | TX offset | Active E4 exact frames | Active CF32 exact frames | Active / max-baseline IQ_EST RMS |
|---|---:|---:|---:|---:|---:|
| 12 / 4 | 0 | 0 | 0/3 | 0/3 | 28.358× |
| 12 / 4 | +8 | 0 | 0/3 | 0/3 | 37.137× |
| 12 / 4 | −8 | 0 | 0/3 | 0/3 | 0.753× |
| 12 / 4 | 0 | +8 | 0/3 | 0/3 | 0.757× |
| 12 / 4 | 0 | −8 | 0/3 | 0/3 | 43.122× |
| 11 / 16 | 0 | 0 | 3/3 | 0/3 | 0.366× |
| 11 / 16 | 0 | +8 | 3/3 | 0/3 | 0.801× |
| 11 / 16 | 0 | −8 | 2/3 | 0/3 | 2.918× |

The four-times-decimated captures delivered about 2,286–2,304 IQ_EST results/s and 571–576 E4 readings/s. That setting produced no exact frame recovery in the centered or offset runs; observed partial or wrong-profile candidates remain INCONCLUSIVE. At `k=11` with 16× decimation, rates were about 1,115–1,117 IQ_EST results/s and 279 E4 readings/s. The centered and TX +8 runs recovered the exact sequence, payload and CRC in all three active captures. TX −8 recovered 2/3; its remaining capture found no CRC-valid complete frame. None of these active captures produced an exact CF32/IQ-magnitude frame decode. No radio-off baseline produced the expected CRC-valid profile.

All eight full aggregate runs preserve six physical captures apiece, and all 48 captures passed transport integrity and independent hash-checked replay integrity. Each of the 24 complete source schedules completed all 40 symbols and passed shutdown checks. The twelve schedules with nonzero TX offsets each reported the requested offset at ARM/START, then reported center restore at STOP; final INFO showed PLL offset zero. Board A's post-run status confirmed RX radio off, AGC restored and receiver offset zero; Board B's status confirmed TX radio off, shutdown checks passed and transmitter offset zero.

The k12/decimation-4 row set is **INCONCLUSIVE** for frame reception despite large relative RMS ratios. The k11/decimation-16 centered and TX +8 runs are **PASS** for this fixed E4 frame only; the matched TX −8 run is **INCONCLUSIVE** at 2/3. The IQ_EST RMS ratios vary widely and are not calibrated power, and they do not predict whether the decoder recovers the frame. These small sequential trials do not measure carrier frequency, sensitivity, occupied bandwidth, spectrum, EIRP or compliance, and do not qualify arbitrary payloads or continuous communication.

The eight aggregate receipts are the [centered k12/4 run](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k12-d4-20261129T043636Z.ask-link.json), [RX +8](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k12-d4-rxplus8-20261129T044019Z.ask-link.json), [RX −8](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k12-d4-rxminus8-20261129T044418Z.ask-link.json), [TX +8 k12/4](../evidence/physical/link/board-b-txplus8-profile-0-to-board-a-fixed-k12-d4-20261129T045233Z.ask-link.json), [TX −8 k12/4](../evidence/physical/link/board-b-txminus8-profile-0-to-board-a-fixed-k12-d4-20261129T045347Z.ask-link.json), [centered k11/16](../evidence/physical/link/board-b-profile-0-to-board-a-centered-k11-d16-control-20261129T045526Z.ask-link.json), [TX +8 k11/16](../evidence/physical/link/board-b-txplus8-profile-0-to-board-a-k11-d16-20261129T045657Z.ask-link.json), and [TX −8 k11/16](../evidence/physical/link/board-b-txminus8-profile-0-to-board-a-k11-d16-20261129T045824Z.ask-link.json). Each receipt links its captures; adjacent `ask-replay` receipts record independent offline replays with `hardware_accessed=false`.

The first TX +8 attempt at k12/decimation 4 exposed a host parser order mismatch after the firmware had acknowledged START. The controller rejected the response and issued ESTOP after 18/40 symbols; STOP and final INFO both confirmed radio off and center restore. The failed attempt remains in the [failure receipt](../evidence/physical/link/board-b-txplus8-profile-0-to-board-a-fixed-k12-d4-20261129T045123Z.ask-link.json). The parser now checks the firmware's actual `pll_offset_units` field position, and host tests cover bounded source offset, independent RX/TX selection and center-restore verification. The later full TX +8 runs passed start, completion and shutdown checks. Final status probes are [Board A RX](../evidence/physical/rx/board-a-post-txminus8-k11-20261129T050000Z.json) and [Board B TX](../evidence/physical/tx/board-b-post-txminus8-k11-20261129T050000Z.json).

Reproduce the successful TX +8 setting after fresh board identity/status checks with:

    .\.venv\Scripts\python.exe tools\sdr8266.py tx-ask-link --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --window-k 11 --decimation 16 --tx-pll-offset-units 8 --gain-profile sp8esa-rf0-vga0 --frame-id 0 --output evidence/physical/link/new-tx-plus8-run

For a receiver-only offset, use `--rx-pll-offset-units` and leave the transmitter offset at zero. The controller rejects simultaneous nonzero RX/TX offsets so the two changes can be attributed separately.

## Mirrored receiver gain order — 2026-11-29 05:16–05:17 UTC

To check whether the earlier AGC-then-fixed result was an order effect, the Board B TX 0.1.16 → Board A RX 0.1.10 comparison was repeated in fixed/AGC/AGC/fixed order. It held profile 0 (`55 d3 01 a5 f5`), channel 1 / 2412 MHz, `k=11`, 4,096 IQ_EST results, 16× E4 decimation, zero RX/TX PLL offset and one finite pair per step. The runner reidentified both ESP8266EX / 4 MiB / 80 MHz boards, required radio-off startup, verified every TX completion and shutdown, and checked final radio-off, AGC restoration and centered PLL state.

| Order | Gain | Radio-off baseline | Active E4 frame | CF32 magnitude | Active / max-baseline IQ_EST RMS |
|---:|---|---|---|---|---:|
| 1 | Fixed RF0/VGA0 | No expected frame | Exact sequence/payload/CRC PASS | No frame | 0.656× |
| 2 | AGC | INCONCLUSIVE partial candidate | INCONCLUSIVE partial candidate | No valid frame | 1.063× |
| 3 | AGC | INCONCLUSIVE partial candidate | No expected frame | No frame | 1.070× |
| 4 | Fixed RF0/VGA0 | No expected frame | Exact sequence/payload/CRC PASS | No frame | 0.746× |

All eight captures passed framing/hash integrity; independent replay of each capture passed its hash checks and used no hardware. All four bounded TX schedules completed the 40-bit frame and passed shutdown. The script's top-level PASS denotes these procedure, capture and shutdown gates; it does not mean each active frame decoded. Replay found two fixed-gain decodes and no CRC-valid AGC decode. Both AGC baselines and one AGC active capture remain INCONCLUSIVE because partial candidates were present; therefore this small mirrored-order repeat supports a possible gain-setting effect but does not establish causation or general AGC behavior. CF32 magnitude still did not decode a frame. The RMS ratios are relative uncalibrated estimator values and do not predict decoding.

The [physical aggregate receipt](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json) links each pair and the [offline replay aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-replay-20261129T051912Z.json) links all eight independent replays. The [preflight](../evidence/physical/link/board-a-mirrored-gain-preflight-20261129T051614Z.json) and final [Board A](../evidence/physical/link/board-a-mirrored-gain-postflight-20261129T051739Z.json) / [Board B](../evidence/physical/link/board-b-mirrored-gain-postflight-20261129T051739Z.json) status receipts retain board identity and safe final state. Reproduce after a fresh identity check with:

    .\tools\run_ask_gain_mirrored_screen.ps1 -StartingProfile fixed

Use `-StartingProfile agc` for the reverse AGC/fixed/fixed/AGC sequence. This remains one known fixed frame and a small ordered screen, not arbitrary data, continuous communication, calibrated sensitivity, carrier frequency, output power, spectrum or compliance qualification. Physical TX was limited to the authorized low-power 2.4 GHz ISM channel 1 setting.

An independent offline paired-stream analysis of these four active/off pairs is recorded in the [RX physical report](RX-PHYSICAL-TEST.md#paired-cf32-and-e4-estimator-analysis--2026-11-29). It keeps E4 timing separate from CF32 decoding and finds no CRC-valid CF32 result after simple paired-baseline DC removal.

## Fixed ASK frame with sparse receiver-register capture — 2026-11-29 11:36 UTC

The two-board fixed profile-0 link was repeated with RX IQ_EST 0.1.11 on Board A and TX fixed-2412 0.1.16 on Board B. The finite receiver capture additionally recorded four raw `RX_IQ` candidate register words every eight IQ_EST outputs. The scheduled source was the bounded 40-bit frame `55 d3 01 a5 f5`, on channel 1 / 2412 MHz, at 33.33 bit/s for 1.2 s; the selected codes were ASK32 mark, ASK63 space and APWR32. Absolute RF power was not measured, and APWR is not a calibrated power value.

Both complete schedules reported 40/40 symbols, maximum symbol lateness of 22 µs, and successful gate/PBUS/Wi-Fi shutdown checks. Emergency stop was not needed. The receiver's E4 path decoded both active frames and neither of the two matched radio-off baselines; all four captures passed integrity and independent replay. The CF32 magnitude path decoded 0/2 active frames. The raw register snapshots were all zero in active and off captures; they provide no evidence of decoded amplitude or power. See the [RX report](RX-PHYSICAL-TEST.md#sparse-rx_iq-register-observation--2026-11-29-1136-1141-utc) for the interpretation boundary and the hash-checked [link receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json).

One preceding host attempt was rejected at RX_BEGIN validation because its advertised E4 sample count was wrong. The control flow stopped before sending `TX ARM`; the failed preflight receipt is retained at [`1135Z`](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1135Z.ask-link.json). The E4/moment counts were separated, the firmware was rebuilt and reflashed on Board A, and the corrected run above passed. A final esptool verified write of the same RX 0.1.11 image passed ([flash receipt](../evidence/physical/rx/board-a-flash-rx0111-verified-20261129T1153Z.json)); the subsequent Board A probe reports radio off with AGC restored ([receipt](../evidence/physical/rx/board-a-post-verified-rx0111-flash.json)). Board B TX 0.1.16 reports radio off with its shutdown checks passing ([receipt](../evidence/physical/tx/board-b-final-after-rx0111-write.json)).

## D=15 low-IF peer contrast and cadence — 2026-11-29 16:11–16:13 UTC

The TX 0.1.16 fixed toneburst source on Board B / COM24 was measured by RX 0.1.16 on Board A / COM21 using the new direct low-IF capture path. The bounded source was fixed to channel 1 / 2412 MHz and the existing four 10 ms-on / 10 ms-off tone-gate pattern, with ASK input 63 and APWR input code 32. Receiver settings were D=15, requested IF 100 kHz, PLL step −102 (nominally 99,609 Hz), `k=5`, and fixed RF0/VGA0. These are owner-authorized experimental operations in the 2.4 GHz ISM band; the APWR and ASK inputs are not calibrated power values.

The [1,024-output comparison](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json) and [512-output repeat](../evidence/physical/link/board-b-to-board-a-lowif-d15-short-window-20261129T161249Z.comparison.json) each contain three immediate source-off/active pairs. Minimum active/max-source-off direct-I/Q RMS contrast was 11.224× and 7.701× respectively. All IQ and E4 framing checks passed. The bounded source was acknowledged and every stop returned shutdown checks passing; however all STOP responses say `previous_active=0`, `previous_gate_active=0`. The source had completed its fixed pulse train before STOP handling, so this result does not add an active-gate emergency-stop qualification.

This is only repeatable relative receiver-output contrast in the tested arrangement. It does not measure transmitter power, carrier accuracy, spectrum, occupied bandwidth, EIRP, compliance or a decoded link. Board B's final [status receipt](../evidence/physical/tx/board-b-final-tx0116-20261129T161440Z.json) reports radio off and shutdown checks passing; Board A's [RX status receipt](../evidence/physical/rx/board-a-final-rx0116-20261129T161440Z.json) reports radio off and AGC restored.

## RX 80/160 MHz D=15 comparison using fixed TX 0.1.16 — 2026-11-29 16:35–16:37 UTC

Board B / COM24 retained the fixed, owner-started channel-1 / 2412 MHz toneburst source while Board A / COM21 was tested first with RX 0.1.16 at 80 MHz, then RX 0.1.17 at 160 MHz. The source waveform and ASK/APWR input codes were held fixed (four 10 ms gates, ASK 63, APWR 32); the receiver used D=15, requested 100 kHz low IF, PLL −102 (nominal 99,609 Hz), `k=5`, RF0/VGA0, and 1,024 outputs. The 160 MHz RX firmware reported 160 MHz for every capture. The 80/160 MHz comparison is about local finite-capture processing cadence and relative receiver output, not an RF output comparison.

The 80 MHz screen measured a median active cadence of 13,927.577 outputs/s and 21.003 dB minimum-active/max-baseline complex-I/Q RMS contrast. At 160 MHz, those values were 25,316.456 outputs/s and 35.471 dB; all 12 captures across the two screens passed paired IQ/E4 framing with zero CRC errors, gaps or reported drops. The active 160 MHz cadence was 1.818× the 80 MHz median. The [160 MHz aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-rx160-20261129T1636Z.comparison.json) records each source schedule and capture hash.

All source schedules completed and the TX firmware reported radio-off shutdown checks. STOP was processed after each four-pulse schedule had already ended (`previous_active=0`, `previous_gate_active=0`), so this comparison is not an active-gate stop test. The larger 160 MHz source-on/off RMS contrast is an observation from sequential runs; AGC/channel changes were not independently excluded. The captures did not decode a low-IF frame or independently classify the tone. ASK/APWR are uncalibrated codes; no RF power, carrier accuracy, spectrum, occupied bandwidth, EIRP or compliance result is claimed. Board A was returned to RX 0.1.16 / 80 MHz and both boards were independently probed radio-off afterward.

## Owned-source TX PLL offset in raw-I/Q burst test — 2026-11-29 17:36–17:41 UTC

For the rawburst receive experiment, Board B / COM24's fixed TX 0.1.16 tone source was scheduled on channel 1 / 2412 MHz with requested PLL offsets +12 and −12 units (two captures per setting). The firmware acknowledges those offsets, but the nominal 976.5625 Hz/unit value is not calibrated. Each capture was followed by the existing stop protocol, which verified offset restoration to zero and radio-off shutdown. The fixed source uses ASK input 63 and APWR input code 32; neither code is a measured RF power. No calibrated spectrum or output-power instrument was attached.

This is not a stand-alone RF-frequency measurement. The paired rawburst analysis compares sample-domain phase slopes from two captures at each sign and four center captures; it passes the predeclared relative-response gate. The observed plus-minus delta is 0.00061147 cycles/sample, or 24.46 kHz only under the explicit 40 MS/s replay assumption. The result supports a change correlated with the requested TX setting but does not establish actual radiated frequency, output power, bandwidth or compliance. The rawburst receiver lacked an instantaneous TX gate-state readback; stop/center restoration was verified after each transfer. See the [RX report](RX-PHYSICAL-TEST.md#controlled-tx-pll-offset-response--2026-11-29-1736-1741-utc), [analysis receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json), and final [Board B off-state receipt](../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json).

The predeclared multilevel follow-up added ±3, ±6 and ±9 settings (two captures each) and included the four center and four ±12 captures. All 16 offset schedules acknowledged the selected setting, verified TX stop and center restoration, and ended radio-off; no calibrated RF measurement was made. The full nine-level sample-domain phase-slope gate **failed** its monotonicity/R² criteria, although the ±12 contrast gate still passes. The post-hoc 0-to-+12 branch fit is monotonic (R²=0.9723); the negative branch fit is not (R²=0.3730), with −9 captures near the finite estimator's DC ambiguity. This does not demonstrate transmitter failure; it limits the receiver's current phase-slope attribution. The [multilevel receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json) preserves all 20 raw payload hashes and is discussed in the [RX report](RX-PHYSICAL-TEST.md#intermediate-tx-offset-scan-result--2026-11-29-1747-1754-utc).

## Fixed RX-LO-shifted raw-I/Q scan — 2026-11-29 18:20–18:24 UTC

The next receiver-attribution attempt kept Board A's requested RX PLL offset at +12 while Board B's fixed low-power channel-1 source stepped through −12, −9, −6, −3, 0, +3 and +6 TX PLL units twice each. The 14 captures passed their CAP20, payload-hash, guard/overrun/unwritten, radio-off and post-source shutdown checks. The preregistered sample-domain phase-slope gate passes with minimum coherence 0.99397, monotonic group medians and R²=0.95366. See the [run receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-run.json), hash-rechecking [analysis](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json) and [RX physical interpretation](RX-PHYSICAL-TEST.md#rx-lo-offset-scan-result--2026-11-29-1820-1824-utc).

The receiver's +12 offset and transmitter PLL values are requested controls without hardware readback, and 40 MS/s is still a replay assumption. TX STOP/offset-center restoration occurs after capture transfer; the source does not expose gate state at the capture instant. The result is therefore limited to a repeatable phase-slope response correlated with requested settings. It is not a calibrated RF-frequency, power, spectrum, bandwidth, EIRP or compliance measurement. Board A returned to RX 0.1.16 / 80 MHz and both boards were reidentified radio-off ([A](../evidence/physical/rx/board-a-post-rxlo-scan-20261129T1824Z.json), [B](../evidence/physical/tx/board-b-post-rxlo-scan-20261129T1824Z.json)).

## TX source role-reversal follow-up — 2026-11-29 18:37–18:38 UTC

The same fixed TX 0.1.16 toneburst controller was used on Board A / COM21 while Board B / COM24 ran rawburst RX 0.1.1 with requested RX +12. Fourteen scheduled low-power channel-1 bursts across seven requested TX PLL offsets all completed with source-stop and TX-center-restore checks passing; the RX CAP20 transport and post-capture off checks also passed. The hash-linked [run receipt](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-run.json) and [separate analysis](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json) preserve the result. The RX phase-slope fit failed the preregistered monotonicity/R² gate (R²=0.91944); this is a receiver/source-setting attribution failure, not evidence that the transmitter failed to execute the bounded schedules. The existing TX fixture reports no gate state at the raw capture instant and has no TX PLL hardware readback, so the result does not calibrate radiated frequency or level. Board A is restored to RX 0.1.16; Board B is restored to centered TX 0.1.16; both freshly report radio off.

## TX 0.1.18 single-window rawburst qualification — 2026-11-29 19:05–19:25 UTC

TX 0.1.17's first live-gate admission follow-up was correctly rejected before CAP20: a read-only query took 4,461 µs, leaving a conservative 2,239 µs at host reply against the 2,500 µs policy margin. No CAP20 request/data was produced; receiver radio-off and RX-center restoration, source radio-off/shutdown and TX-center restoration all verified. The [admission-failure receipt](../evidence/physical/rx/rawburst-rxlo-livegate-probe-20261129T1905Z/admission-failure.json) scopes this as a gate-query timing failure rather than an RX failure.

TX 0.1.18 introduces an explicit `TX START RAWBURST_WINDOW`: a single 30 ms channel-1 / nominal 2412 MHz gate pulse, with an independent 100 ms SDK gate deadline and a read-only gate query. Startup is radio-off and operation still requires explicit arm/start. The [target build receipt](../evidence/build/tx-fixed-2412-0.1.18.json) records 289,728 bytes and SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; the exact [firmware image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin) is retained.

The one-shot physical probe's 2,048-sample / 5,120-byte CAP20 payload passed count, CRC/hash, guard, overrun and unwritten checks. The TX 0.1.18 gate readback was active at 27,332 µs remaining (23,307 µs conservative lower bound at host reply), with 4.025 ms query RTT; the host issued CAP20 0.0303 ms after reply. The [capture sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) records 68.669 kbit/s effective request-to-payload rate including target capture, framing and host scheduling. Source completion, radio-off shutdown and TX PLL center restore passed; the receiver ended off and RX center restore was issued. This validates a bounded source-control/capture sequence, not calibrated RF output or exact sample-trigger/gate overlap.

The separate [14-capture scan receipt](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-run.json) passes per-capture transport/integrity and control checks. Its [analysis receipt](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json) fails the preregistered response gate only on R²: minimum lag-one coherence 0.998695, monotonic medians across −12..+6 requested TX units, and R²=0.9490436 versus ≥0.95 required. Keep this as a near-threshold fit failure, separate from the earlier scan pairings; no data supports an absolute frequency or power interpretation. The requested TX/RX PLL settings are uncalibrated, and the 40 MS/s replay rate is not physically measured.

A second, independent 14-capture run on the same source/receiver pairing has its own [run receipt](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json). It **PASS**es the preregistered response gate: two captures at each of seven offsets, minimum coherence 0.9991074, monotonic increasing group medians and R²=0.9874818. Keep this PASS distinct from the preceding 19:15 FAIL; do not pool runs or treat this as calibration. The earlier role-reversed scan remains a separate failure. The 40 MS/s replay rate and PLL steps are uncalibrated, and neither scan supports absolute RF frequency/power, sensitivity, bandwidth or compliance claims.

A third independent sweep also completed 14/14 CAP20 and recovery checks: [run receipt](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json). Its separate [analysis](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json) **FAILS** with minimum coherence 0.9940574 and R²=0.7417775. Group medians remain strictly monotonic increasing; one TX +6 capture has a sign-inconsistent phase slope (+0.0006923 cycles/sample versus −0.0003095 in the paired capture), causing the poor fit. Across the separate 19:15, 19:17 and 19:21 scans, response-gate results are **FAIL / PASS / FAIL**; consequently, controlled response as a repeatable behavior remains **INCONCLUSIVE**. The individual 19:17 pass stands only as that run's relative sample-domain result. Do not pool scans or infer calibrated frequency/power, sensitivity, bandwidth, or compliance.

A fourth opposite-sideband screen requested Board B RX −12 while Board A stepped TX −6..+12 twice each. The [preregistration](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-preregistration-20261129T1923Z.json), [run](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json) and separate [analysis](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) show all 14 CAP20 captures and recovery checks **PASS**, but the response gate **FAILS**: minimum coherence 0.7800703, nonmonotonic medians and R²=0.3639067. The relative +6 setting lies near DC in this arrangement and yielded an unstable large phase-slope estimate under the uncalibrated replay rate. Across the four independent sweeps, dispositions are **FAIL / PASS / FAIL / FAIL**. Individual rawburst acquisition and source recovery pass; the controlled-setting phase-slope response is **INCONCLUSIVE** as a repeatable behavior. No pooling, absolute frequency/power, sensitivity, bandwidth or compliance claim is justified.

A fifth [away-from-DC preregistration](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-preregistration-20261129T1925Z.json) held receiver request +12 and scanned six TX settings from −12 through +3, two captures per setting, leaving at least nine requested units of separation. All 12 captures and recovery checks **PASS** in the [run receipt](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json). The separate [analysis](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) **FAILS**: minimum coherence 0.9995202, a group-median inversion from −9 to −6, and R²=0.9266436. Removing the near-DC endpoint therefore did not pass the full response gate. Across five independent sweeps the individual results are **FAIL / PASS / FAIL / FAIL / FAIL**; repeatable controlled TX/RX setting response remains **INCONCLUSIVE**, while finite rawburst acquisition and recovery pass. Do not pool runs or claim calibration.

## Fixed-source gate-window schedules for RX-offset screen — 2026-11-29 19:35–19:42 UTC

TX 0.1.18 held the requested source PLL offset at +6 while 36 receiver captures interleaved Board B RX requests +12, 0 and −12. Each operator-started 30 ms `RAWBURST_WINDOW` passed active-gate admission; all source schedules passed stop, radio-off and TX PLL-center restoration checks. The [run receipt](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) show successful bounded source-control execution. The RX-side dispersion result remains **INCONCLUSIVE** for a symmetric near-DC effect; interpretation and receive-side caveats are in the [RX report](RX-PHYSICAL-TEST.md#fixed-tx-receiver-offset-near-dc-spread-screen--2026-11-29-1935-1942-utc). This is source schedule evidence, not RF frequency/power calibration.

## E4 fixed-frame repeatability follow-up — 2026-11-29

After the rawburst ASK-level scan, three interleaved E4 profile-0 checks used Board B as the explicit fixed-frame source and Board A as the finite IQ_EST/E4 receiver. TX versions 0.1.19 and 0.1.16 both completed all scheduled 40-bit frames; all nine stop acknowledgements passed the firmware shutdown checks. The finite receive captures also passed framing and hashes. However, the paired E4 decoder produced no CRC-valid active frame in 9 trials, and the paired radio-off controls produced 0/9 complete frames. The same RX 0.1.10 / TX 0.1.16 configuration had decoded 3/3 earlier in the day.

This is **PASS** for the fixed source schedule and firmware-reported stop/recovery, but **INCONCLUSIVE** for repeatable E4 reception. It does not establish a TX firmware regression or a receiver hardware failure; ambient RF and physical setup were uncontrolled between sessions. Final post-run status shows Board A on RX 0.1.10 and Board B on TX 0.1.16, both radio off. The [comparison receipt](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json) contains direct links to the three runs and hash-checked analyses. All ASK/APWR inputs and requested carrier/PLL settings remain uncalibrated; no RF output-power, spectrum, occupied-bandwidth, EIRP or compliance claim is made.

## Randomized fixed-profile source repeatability — 2026-11-29 22:10–22:18 UTC

Board B / COM24 TX 0.1.16 completed nine operator-scheduled, fixed 40-bit ASK frames (three immutable profiles, three repetitions each) at channel 1 / nominal 2412 MHz. All nine schedules completed the stop/shutdown checks; the paired Board A / COM21 RX captures were finite and validated. The receive-side E4 estimator recovered 9/9 expected frames, while each corresponding radio-off baseline had no exact CRC-valid frame. See the randomized [preregistration](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json), hash-linked [matrix analysis](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json), and the [RX interpretation](RX-PHYSICAL-TEST.md#randomized-three-profile-aske4-repeatability--2026-11-29-2210-2218-utc).

This qualifies source scheduling, finite capture integrity, shutdown and E4 recovery for these exact profiles within this session. It does not resolve the preceding same-firmware 0/3 session; cross-session repeatability remains **INCONCLUSIVE**. The ASK/APWR inputs, nominal carrier setting, RF output and spectrum are uncalibrated. Both boards were subsequently reidentified with their radios off.

## COM24 bounded source pulses during COM12 transport trial — 2026-11-30

Board B / COM24 running TX 0.1.18 supplied three operator-started, fixed
30 ms `RAWBURST_WINDOW` pulses on channel 1 / nominal 2412 MHz while Board C /
COM12 ran rawburst 0.1.5 CAP20 transport captures at 460800 baud. The source
used the fixed LOW_POWER_ISM_2412 firmware profile, requested APWR code 32 and
ASK code 63. Each capture receipt records the source arm/start acknowledgments,
active gate readback, and a completed `TX_STOPPED` response with gate, PBUS,
manual-mode, Wi-Fi, TX-clock and radio-off checks passing. Separate COM24
preflight and postflight INFO receipts also report radio off.

This is a bounded source-execution and shutdown result paired with a transport
test. CAP20 payload bytes were hash-checked only; no IQ content or receive
response was analyzed. APWR/ASK settings, carrier frequency and RF output were
not calibrated, and no spectrum, occupied-bandwidth, EIRP or compliance
measurement was made. See the [installation and source receipt](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/installation-receipt.json),
[three capture/source receipts](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/),
and [hash-validating transport analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json).

## Board B bounded source events for matched A/C rawburst experiment — 2026-11-30

Board B / COM24 running the pinned TX 0.1.18 image provided 28 host-started
RAWBURST_WINDOW events during the matched Board A / Board C receiver test.
Each requested pulse was fixed at 30 ms on channel 1 / nominal 2412 MHz, with
a 100 ms firmware hard-gate deadline and requested TX PLL offsets from −12 to
+6 units. Every capture verified the gate active before CAP20, then verified
`TX_STOPPED`, PLL center restoration and gate/PBUS/manual-mode/Wi-Fi/TX-clock
shutdown checks. Per-capture source status was radio-off before and after each
active and sham capture, and final source status passed after the run.

This establishes bounded firmware command and shutdown behavior for this
source/receiver session. It does not independently measure actual radiation,
carrier accuracy, RF power, spectrum, occupied bandwidth, EIRP or compliance.
The source image SHA-256 is
`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; the
full run and per-capture stop records are linked from the [RX report](RX-PHYSICAL-TEST.md#matched-board-a--board-c-rawburst-source-attribution-replication--2026-11-30-1238-1240-utc)
and [batch summary](../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json).
Board B finished TX 0.1.18 with radio and gate off.

## Board B bounded events for Board A RX-LO screen — 2026-11-30 14:15–14:17 UTC

Board B / COM24 on TX 0.1.18 supplied 12 explicit 30 ms `RAWBURST_WINDOW`
pulses at its fixed requested TX offset 0 and channel 1 / nominal 2412 MHz.
The host confirmed the active gate before CAP20; each stop reported
`TX_STOPPED`, centered the requested PLL setting and passed gate/PBUS/manual
mode/Wi-Fi/TX-clock/radio-off shutdown checks. Status-only source gate/radio-off
checks passed before and after all 24 captures, including the 12 source-off
controls. Gate-reply-to-CAP20-host-write delay ranged from 0.0113 to 0.0158 ms;
this is a host timing observation, not an RF-off or receiver-trigger timestamp.

Board B ended TX 0.1.18 at channel 0 / requested offset 0 with its tone gate
off and shutdown checks passing. This is a firmware control/recovery PASS, not
an independently measured RF output, power, spectrum or compliance result.
See the [run order](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/run-order.json),
[postflight](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/postflight.json)
and [RX analysis](RX-PHYSICAL-TEST.md#board-a-fixed-tx-screen-result--2026-11-30-1415-1417-utc).

## TX 0.1.20 selector-telemetry build — 2026-11-30

TX 0.1.20 adds per-ARM crystal-selector sampling and an explicit requested-offset-helper flag to the existing bounded fixed-2412 source. Its prior safety behavior is retained: startup is radio-off, custom TX requires explicit host commands, the `RAWBURST_WINDOW` is 30 ms with a 100 ms hard deadline, and stop/recovery reports gate, PBUS, manual-mode, Wi-Fi, TX-clock and offset-center state. The new build is 290,064 bytes with SHA-256 `BF6C7B461DCF2117DA938D8F838DC59B8324DD0AC2727723D45E624661C68A87`.

This build has not yet been flashed or used for physical RF activity at this update. Its selector telemetry is not a hardware PLL readback or RF measurement; APWR/ASK settings, absolute output, spectrum and compliance remain uncalibrated or NOT-RUN. The next registered use is the short Board A/B offset-placement screen linked in [RX-PHYSICAL-TEST.md](RX-PHYSICAL-TEST.md).

## TX 0.1.21 ARM telemetry target build — 2026-12-01 — NOT-RUN

The fixed-2412 TX 0.1.21 target adds an ARM-path status snapshot. After issuing
`rom_set_txclk_en(0)`, it reads tone register `0x600005B8`, records the clock
disable call as issued, and fails closed if the gate bit reads high. The
`TX_ARMED` acknowledgement includes the ARM-time register value and gate
readback; `INFO` includes whether that snapshot exists. Both responses say
`tx_clock_readback_available=false`. The legacy `tx_clock_readback=false`
field remains an unavailable-readback placeholder, not a measured clock state.

The [build receipt](../evidence/build/tx-fixed-2412-armreadback-0.1.21.json)
binds the 290,608-byte image
[`sdr8266-tx-fixed-2412-armreadback-0.1.21.bin`](../dist/tx-armreadback-0.1.21/sdr8266-tx-fixed-2412-armreadback-0.1.21.bin)
at SHA-256
`21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`. Four
focused source/image tests pass. The image has not been flashed and there are no
physical observations for this version. Board B's last verified profile
remains TX 0.1.18, radio off.

The next separate arm-only physical condition should require a current
identity-matched status check, ARM acknowledgement, live tone-gate readback,
host evidence that no `TX START` was sent, capture within the five-second arm
lease, and verified ESTOP/shutdown. It must report “clock-disable call issued;
readback unavailable.” Since PHY preparation enters `WIFI_STA`, it is not a
radio-off or zero-RF control; it includes any incidental SDK/PHY behavior. Keep
source-off, arm-only and bounded-active rows separate and analyze them under a
new frozen plan.

## TX 0.1.21 bounded source-state screen — completed 2026-12-01 11:37–11:42 UTC

Board B ran the pinned TX 0.1.21 image as the source for six explicitly
operator-authorized bounded-active windows, each requested for 30 ms on channel
1 / nominal 2412 MHz. Six additional ARM-only rows required a matching fresh
INFO cross-check, live tone-gate-off readback and no `TX START`; six source-off
rows issued no ARM or START. All 18 per-row source-state and stop/off receipts
passed. The receiver's fixed q screen separated the scheduled conditions after
the documented post-run float64 precision repair.

Board B reported its gate state and stop/recovery firmware checks; these are
not an independent measurement of RF power, carrier accuracy, spectral shape,
duration or zero emission during ARM-only. The transmitter was restored by
exact application-image readback to TX 0.1.18; all three ESP8266 radios ended
off. The complete source and receiver result is in the [RX physical report](RX-PHYSICAL-TEST.md#tx-0121-source-state-raw32-screen--completed-2026-12-01-1137-1142-utc)
and [dated batch report](../research/tx021-source-state-results-20261201.md).

## TX 0.1.24 row-timed pulse-envelope source — target build / NOT-RUN

TX 0.1.24 adds a binary 9-byte `T` SYNC response containing the source
`micros()` time at command entry and just before reply transmission. Its
finite 4 × 10 ms gate-on pattern brackets every gate-register transition with
a write-request time and register-readback time. The first write request is
the source trace epoch. Firmware and receipt validation enforce the fixed
profile, pattern-complete stop, hard timeout and radio-off readbacks.

The 291,664-byte image hash is
`5768271EC72EF8C480143101326C64ED1D5AE28D65EBD26BDFCE670C4F8A737F`. It is
a **TARGET-BUILD / NOT-RUN**; it has not been flashed. No transmission or RF
measurement is associated with this image. The source clocks and register
states support only the experimental timing design in the
[row-timed method note](../research/raw32-rowtimed-pulse-envelope-20261201.md),
not an RF-edge, power, carrier, spectrum or sample-clock claim.

## TX 0.1.21 fixed long-code source events in the A/C BANK32 pilot — completed / restored — 2026-12-02

Board B's fixed `LONG_CODE_PILOT` profile supplied the bounded-active cells in
the 24-bank A/C experiment. The plan admitted exactly eight 31-chip events at
100 ms per chip (3.1 s each), with the existing 3.3 s firmware hard stop and
24.8 s aggregate commanded-duration cap. Every start acknowledgement matched
the frozen profile, each event completed normally, and the source stop/off
receipts passed. This is the source-state gate only; software readbacks do not
measure RF-zero, emitted power, actual RF gate duration or spectral shape.

The experiment's acquisition and source-event gates passed, but the fixed
receiver code-score gate failed on Board C (0/4 active cells); Board A passed
4/4. The separate [RX report](RX-PHYSICAL-TEST.md#bank32-012-matched-ac-long-code-source-pilot--completed--scientific-fail--restored--2026-12-02)
records the frozen score and all controls. No conclusion about absolute RF
output or calibrated link margin follows.

The transmitter used the installed TX 0.1.21 image during the run, then exact
TX 0.1.18 application-image restoration/readback passed. Board B's fresh
10:18 UTC status/off recheck again identified stopped TX 0.1.18. The
[frozen plan, source receipts, run, restoration, replay and postflight](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/)
retain the exact sequence and hashes. The next candidate holds Board B at a
fixed position while A and C cross two recorded receiver positions; it remains
unfrozen and will keep the same per-event hard stop.
