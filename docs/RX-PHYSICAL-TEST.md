# Physical RX replication

**Current disposition (2026-11-29 16:14 UTC):** PASS for bounded IQ_EST acquisition and serial integrity, and for finite RX 0.1.16 D=15 capture/cadence plus relative direct-I/Q source contrast. The new low-IF test did not decode a frame; tone attribution, selectivity, calibrated sensitivity, bandwidth and absolute RF levels remain INCONCLUSIVE or NOT-RUN. Both boards' latest probes report radio off.

## Setup and method

On 2026-11-28, both identified ESP8266EX boards were run with RX IQ_EST firmware 0.1.1 and the same bounded owned-source fixture firmware 0.1.1. The source was a hidden, clientless standard 802.11 SoftAP beacon on channel 13 (2,472 MHz), configured with a 0 dBm SDK output-power setting and a 10-second automatic stop. It carried no user payload. The SDK setting is not an EIRP measurement. No custom-PHY transmission or third-party traffic decoding was involved.

Each receiver requested 1,024 complex estimator results at `k=12`, so each result represents a 4,096-conversion IQ_EST window. Receiver and source roles were swapped between runs. The source start and stop acknowledgments were checked, and each receiver reported radio off before framed serial transfer. Both post-run source status checks reported inactive/radio-off. Board A's normal RX 0.1.1 role and Board B's normal TX 0.1.1 role were restored after the experiment; Board B's TX status passed its idle shutdown checks.

## Results

| Measurement | Board A receiver / Board B source | Board B receiver / Board A source |
|---|---:|---:|
| Run receipt | [capture](../evidence/physical/rx/board-a-owned-ap-from-b-ch13-k12-20261128T065208Z.capture.json) | [capture](../evidence/physical/rx/board-b-owned-ap-from-a-ch13-k12-20261128T064932Z.capture.json) |
| Firmware | RX 0.1.1 / AP fixture 0.1.1 | RX 0.1.1 / AP fixture 0.1.1 |
| Requested / received complex results | 1,024 / 1,024 | 1,024 / 1,024 |
| Valid / expected frames | 16 / 16 | 16 / 16 |
| CRC errors / sequence gaps / estimated drops | 0 / 0 / 0 | 0 / 0 / 0 |
| Median cadence | 8,475 cycles/result; 9,439.528 results/s | 8,475 cycles/result; 9,439.528 results/s |
| First-to-last estimator duration | 0.108419 s | 0.108419 s |
| RMS interval jitter | 0.9311% | 0.9311% |
| Framed host delivery | 92.13 kbit/s over 0.7391 s | 92.13 kbit/s over 0.7391 s |
| Host command elapsed | 3.433 s | 3.436 s |
| Analysis | [report](../evidence/physical/rx/board-a-owned-ap-from-b-ch13-k12-20261128T065208Z.analysis.json) | [report](../evidence/physical/rx/board-b-owned-ap-from-a-ch13-k12-20261128T064932Z.analysis.json) |

The repeated cycle count and sample cadence are the replicated result. The relative CF32 RMS values differ (0.00473 on A and 0.00682 on B), but the source board changed with the receiver, and source output, geometry, orientation, multipath and timing were not calibrated or interleaved. Do not interpret that difference as receiver sensitivity or a board-to-board gain result. The estimator codes and CF32 values are relative, dimensionless values; they are not volts, dBm, calibrated noise floor or a raw ADC stream.

The strongest spectral bin was at DC in both short captures. This does not establish an RF-carrier offset or signal detection: the fixture is a beacon with a changing packet waveform, and these brief IQ_EST records are not independently calibrated. No packet payload was decoded. The experiment confirms that both specimens can perform the finite acquisition and deliver a complete framed block under this owned-source condition.

## Reproduction

With the known boards attached to their current ports, and after re-identifying them following any disconnect or enumeration change:

```powershell
python tools/sdr8266.py rx-info --board A --port COM21
python tools/sdr8266.py ap-fixture --board B --port COM24 --action status
python tools/sdr8266.py rx-fixture-capture --board A --port COM21 --source-board B --source-port COM24 --samples 1024 --k 12 --timeout 8
python tools/sdr8266.py rx-info --board B --port COM24
python tools/sdr8266.py ap-fixture --board A --port COM21 --action status
```

Reverse A and B for the reciprocal capture, with RX 0.1.1 on the selected receiver and AP fixture 0.1.1 on the other board. The controller enforces distinct serial ports and identified board aliases, verifies the source startup state, applies a bounded start, runs the finite receiver command, and requests source stop in a `finally` block. Confirm radio-off after each capture. Do not use the AP fixture as a custom-transmission test or make calibrated RF claims from it.

The raw `.s26wire`, `.cf32` and `.cf32.json` files are retained beside the capture receipts. The raw stream hashes are recorded in the receipts; the CF32 sidecars provide the representation and capture metadata.

## Windows workbench finite capture

The Windows GUI now performs a finite receiver capture without taking control of the RF source. Fixture 0.1.2 starts on Board B from the separate CLI session command; that process prints its verified `AP_STARTED` response and holds COM24 open through the capture. The GUI opens only Board A's COM21 receiver port, records the operator's attestation, runs one capture, and loads the resulting CF32 data into the spectrum and waterfall replay view. The external session requests `AP STOP` after 24 seconds, while fixture firmware retains a 30-second automatic stop.

For the 2026-11-28 run, the GUI capture receipt timestamp is 07:24:14.878 UTC. The separate Board B session receipt records `AP_STARTED`, an observed 24,093 ms UART-held interval, and `AP_STOPPED reason=operator radio=off`; the capture timestamp falls inside that acknowledged session. The GUI did not query or write to COM24. These paired receipts support source-on timing during acquisition, but they do not by themselves establish signal-specific detection or calibrated receiver performance.

| Measurement | Result |
|---|---:|
| Firmware | RX IQ_EST 0.1.1 / AP fixture 0.1.2 |
| Requested / received results | 1,024 / 1,024 |
| Valid / expected frames | 16 / 16 |
| CRC errors / gaps / estimated drops | 0 / 0 / 0 |
| Median cadence | 8,475 cycles/result; 9,439.528 results/s |
| Acquisition interval / RMS interval jitter | 0.108419 s / 0.9311% |
| Serial frame delivery / framed goodput | 0.73915 s / 92.13 kbit/s |
| GUI capture command duration | 3.429 s |
| Relative CF32 RMS | 0.003949 (dimensionless estimator scale) |
| Strongest bin / median spectrum | DC, −52.31 dBFS / −89.40 dBFS |

Artifacts: [GUI capture receipt](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json), [analysis](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.analysis.json), [session start/stop receipt](../evidence/physical/rx-source/board-b-ap-fixture-session-20261128T072356Z.json), [CF32 samples](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.cf32), and [framed stream](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.s26wire).

The strongest spectral bin is still DC and the estimator scale remains uncalibrated. The GUI operation therefore qualifies finite capture, framing and replay integration; signal-specific detection, calibrated sensitivity/bandwidth and continuous live streaming remain INCONCLUSIVE or NOT-RUN. The earlier 10-second GUI trial is preserved at [the failed source-timing attempt](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T070645955630Z.capture.json) and [the successful finite capture without a source-session receipt](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T071043846607Z.capture.json); source-on attribution for those trials remains INCONCLUSIVE.

To reproduce the GUI path, run `python tools/sdr8266.py ap-fixture --board B --port COM24 --action session --session-ms 24000` in a separate terminal, wait for `AP_STARTED`, attest to the UART-held session in the workbench dialog, and capture on Board A / COM21. This external CLI session holds the source UART open and performs the explicit stop; it does not grant RF control to the GUI. Use `--action timeout` separately to observe and record the firmware's 30-second shutdown and radio-off readback.

## RX 0.1.3/AP fixture 0.1.4 channel-response screen

On 2026-11-28, the receiver was updated to 0.1.3 and the owned standard-Wi-Fi source to 0.1.4. Both firmware versions now treat the ESP8266 SDK opmode readback as the decisive software radio-off observation and report helper return values separately. A false `wifi_force_sleep` helper result was observed while opmode readback remained `NULL_MODE`; this is recorded as a diagnostic return, not misreported as an active radio. The fixture's 1,000 ms bounded channel-13 beacon session measured 1,023 ms, returned an explicit stop acknowledgment, and read back radio off: [session receipt](../evidence/physical/rx-source/board-b-ap-fixture-0.1.4-one-second-session-20261128T0919Z.json).

The first full attempt with the previous host terminal parser captured one baseline/source pair but failed to recognize a terminal marker split across serial reads, so cleanup could not be verified. That result is retained as [the superseded 09:20 response attempt](../evidence/physical/rx/board-a-ap-channel-response-20261128T0920Z.response.json). The parser was corrected to rescan accumulated bytes; the repeated runs below ended cleanly and all planned source stops were verified.

Each receiver made eight interleaved off/on pairs: channels 13, 12, 8 and 1, then the reverse order, at `k=12` and 4,096 estimator results per capture. There were 16 complete captures per receiver, 64/64 valid frames per capture (1,024 frames total), no CRC errors or sequence gaps, and 8/8 explicit source-stop/readback checks. Median cadence was 8,542 CPU cycles per estimator result, or 9,365.488 results/s; a 4,096-result acquisition covered approximately 0.4373 s. These are IQ_EST windowed means, not raw ADC samples.

| Receiver / source | Channel 1 E4 / RMS on:off median | Channel 8 E4 / RMS on:off median | Channel 12 E4 / RMS on:off median | Channel 13 E4 / RMS on:off median | All-pair same-channel / off-channel relative index E4 / RMS |
|---|---:|---:|---:|---:|---:|
| Board A / Board B | 0.751 / 1.062 | 1.196 / 0.982 | 1.098 / 1.109 | 1.066 / 0.876 | 0.892 / 0.790 |
| Board B / Board A | 1.221 / 0.960 | 1.287 / 0.966 | 0.980 / 1.129 | 0.936 / 0.794 | 0.727 / 0.703 |

The detailed [Board A response receipt](../evidence/physical/rx/board-a-ap-channel-response-20261128T0926Z.response.json) and [Board B role-reversal receipt](../evidence/physical/rx/board-b-ap-channel-response-20261128T0931Z.response.json) include each pair, raw capture link, E4 aggregate and estimator RMS. The source-specific response remains **INCONCLUSIVE**: same-channel and off-channel values do not show a consistent positive contrast across boards or statistics. Source levels were not calibrated; beacon phase, propagation, ambient RF and receiver estimator/AGC behavior were not controlled. This screen does not establish detection, channel selectivity, usable bandwidth, sensitivity, absolute RF power, or spectrum compliance. Both boards were restored to their assigned RX/TX specimens after the role swap.

## RX 0.1.4 paired E4 time-series screen

On 2026-11-28, Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran the bounded AP fixture 0.1.4. The receiver now retains one raw `0x600005E4` word per four IQ_EST results in a statically allocated 4 KiB buffer. Each 64-result IQ frame is followed by a paired E4 frame with matching sequence and acquisition timestamp. The host validates the pairing and exports a little-endian `.e4u32` series and hashed JSON sidecar. The original IQ record format remains unchanged. Firmware startup reports 14,296 bytes free heap; the 0.1.4 target build uses 66,172 / 81,920 bytes (80.8%) static RAM. All 16 captures completed without a reported reset or framing loss, and the before/after startup probes both reported 14,296 bytes free. There is no reset counter or capture-time heap high-water metric, so this does not characterize worst-case runtime heap.

The source was a hidden, clientless standard SoftAP beacon on channel 13 / 2,472 MHz, with no user payload and an SDK power-limit setting of 0 dBm. The receiver alternated four source-off/on pairs while tuned to channel 13 (same channel) and four pairs while tuned to channel 1 (off channel). Every active source session had a bounded stop request and SDK off-state readback. This is a relative diagnostic, not a calibrated RF measurement.

| Measurement | Result |
|---|---:|
| Firmware / image | RX IQ_EST 0.1.4; 281,088 bytes; SHA-256 `FE4D4119218644D3E0084E9030B21C8A175F91B90C2D0F436F7CB02350FEBDC2` |
| Captures / pairs | 16 finite captures / 8 interleaved source-off/on pairs |
| Per-capture IQ / E4 samples | 4,096 IQ_EST results / 1,024 raw E4 words (stride 4) |
| Frames | 128 / 128 valid per capture; 2,048 total valid frames |
| Integrity / source shutdown | 0 CRC errors, 0 sequence gaps, 0 estimated drops; 8 / 8 source stops/readbacks |
| IQ_EST cadence | 8,528 cycles/result median; 9,380.863 results/s; 0.551% RMS interval jitter |
| Derived E4 series cadence | 2,345.216 readings/s; raw register units, not calibrated power |
| Channel 13 median active/off ratios | IQ_EST RMS 1.155 (1.25 dB relative); E4 mean 0.704 |
| Channel 1 median active/off ratios | IQ_EST RMS 1.021 (0.18 dB relative); E4 mean 0.940 |
| Same-/off-channel relative index | IQ_EST RMS 1.131; E4 0.749; neither is a calibrated selectivity metric |
| Final Board A / B state | RX 0.1.4 radio off / TX toneburst 0.1.1 radio off |

The receiver's IQ_EST RMS contrast varied from 0.867× to 1.467× on channel 13 and 0.901× to 1.122× on channel 1. The E4 ratios also varied substantially. The reproducible log-E4 autocorrelation screen found a median peak correlation of 0.195 active / 0.234 baseline on channel 13 and 0.158 active / 0.178 baseline on channel 1; active exceeded baseline in only 2/4 pairs on each channel. The short records therefore did not isolate a stable 9–11 Hz (approximately 100 ms) feature attributable to the beacon. **Capture framing and sparse E4 transfer PASS; source-specific response and channel selectivity remain INCONCLUSIVE.** The raw E4 register's semantics and transfer function are not established; it must not be called calibrated energy, RSSI, amplitude or power. The data do not establish sensitivity, noise floor, bandwidth, absolute RF level or spectrum compliance.

The aggregate [response report](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json) links all 16 capture receipts, wire recordings, CF32 samples, E4 series and hashes. The reproducible [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json) is generated by [analyze_rx_e4_periodicity.py](../tools/analyze_rx_e4_periodicity.py). Board A's [pre-run identity](../evidence/physical/rx/board-a-before-e4-rx014-20261128T1026Z.json), [startup receipt](../evidence/physical/rx/board-a-rx-0.1.4-startup-20261128T1030Z.json) and [post-run radio-off probe](../evidence/physical/rx/board-a-final-after-e4-rx014-20261128T1033Z.json) document installation and state. Board B's [pre-test TX identity](../evidence/physical/tx/board-b-before-rx014-20261128T1026Z.json), [post-screen AP status](../evidence/physical/rx-source/board-b-after-e4-session-20261128T1033Z.json) and [restored TX status](../evidence/physical/tx/board-b-final-after-ap-e4-tx011-20261128T1033Z.json) document the bounded source and final assignment.

Reproduce after re-identifying the boards and verifying the installed firmware:

```powershell
python tools/sdr8266.py rx-info --board A --port COM21
python tools/sdr8266.py ap-fixture --board B --port COM24 --action status
python tools/sdr8266.py rx-channel-response --board A --port COM21 --source-board B --source-port COM24 --channels 13,1 --repeats 4 --samples 4096 --k 12 --timeout 5 --output evidence/physical/rx/board-a-rx014-e4-response-repeat
python tools/sdr8266.py rx-info --board A --port COM21
python tools/sdr8266.py ap-fixture --board B --port COM24 --action status
```

The final experiment intentionally used an already owned 2.4 GHz SoftAP beacon, not custom-PHY transmission. Board B was then restored with the checksum-verified TX toneburst 0.1.1 image and its explicit status probe passed with radio off. Both board originals remain preserved in the private, hash-verified backup store.

## RX 0.1.4 role-reversed peer test

To check whether the fixed custom-tone response depended on the original receiver board, the roles were reversed twice. Board B / COM24 ran RX IQ_EST 0.1.4 while Board A / COM21 ran the same fixed TX 0.1.1 profile. The captures were finite 4,096-result blocks with 1,024 raw E4 values each. Across the two interleaved three-pair sets, all 12 captures passed IQ/E4 framing and integrity, with zero CRC errors, sequence gaps or estimated drops; all six source-stop/readback checks passed.

Board B's minimum active / maximum baseline IQ_EST RMS ratios were 9.597× and 10.750× (19.642 dB and 20.628 dB relative). All six active captures exceeded the controller's 2× criterion. This is **PASS for relative peer-estimator response on the second receiver board**, while signal classification, receiver sensitivity/selectivity, gain/AGC attribution, absolute amplitude and calibrated performance remain **INCONCLUSIVE**.

Raw E4 did not provide repeatable pulse timing. In the first set, a baseline-p99 threshold produced long-segment counts 1, 4, 1; the four segments in the middle capture had unequal 6.69, 11.48, 16.26 and 9.56 ms durations. In the repeated set, all three active records showed one long 66.0–66.9 ms segment. E4 remains uncalibrated and the four programmed 10 ms on-gates and gaps remain **INCONCLUSIVE**. See the [detailed TX report](TX-PHYSICAL-TEST.md), the two [Board B receiver comparisons](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.json) and [repeat](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.json), and the corresponding [E4 analyses](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.e4-envelope.json) and [repeat analysis](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.e4-envelope.json).

Afterward the original assignments were restored: [Board A RX 0.1.4 radio off](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json) and [Board B TX 0.1.1 radio off](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json).

## RX 0.1.4 shortened capture over the bounded tone pattern

To collect a complete fixed toneburst record within the TX firmware's nominal 100 ms SDK timer interval, the host comparison gained a validated receiver sample-count option. A 768-result pilot lasted 22.954 ms and was too short; the follow-up used 2,560 results on Board A / COM21 RX IQ_EST 0.1.4 with Board B / COM24 TX toneburst 0.1.1 at channel 1 / 2412 MHz. Measured cadence was 33,458.804 IQ_EST results/s (8,364.701 sparse E4 readings/s), yielding a 76.512 ms acquisition record.

All six IQ/E4 captures in three interleaved source-off/on pairs passed with zero CRC errors, sequence gaps or estimated drops; Board B shutdown checks passed 3/3. The minimum active / maximum baseline IQ_EST RMS contrast was 22.100× (26.888 dB relative), with pairwise ratios 22.168×, 28.151× and 25.338×. This is relative uncalibrated estimator response. E4 showed one above-baseline segment lasting 65.992, 66.948 and 65.992 ms in the three active records, rather than four resolved 10 ms gates and gaps. Thus full-pattern-length acquisition is now possible within the nominal timeout, but the physical gate waveform remains **INCONCLUSIVE**; the firmware's timer callback has not been externally measured as a hard RF deadline.

Receipts and the checksum-verified E4 analysis are linked from the [timed TX test section](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval). Final read-only probes again report Board A RX 0.1.4 and Board B TX 0.1.1 radio off: [Board A](../evidence/physical/rx/board-a-after-toneburst-window-20261128T112543Z.json) and [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T112543Z.json). No calibrated power, sensitivity, bandwidth, spectrum or compliance result follows from this peer test.

## Balanced far-channel response

The subsequent six-pair receiver-channel screen used a 50 MHz separation between Board B's fixed 2412 MHz source and Board A tuned to channel 11 / 2462 MHz. In balanced order 1/11/11/1/1/11, the channel-1 IQ_EST active/baseline ratios were 16.075×, 18.135× and 18.826×, while the channel-11 ratios were 0.954×, 1.690× and 2.480×. All 12 finite IQ/E4 captures had valid framing, zero reported CRC errors/gaps/drops, and all six source shutdown checks passed. The stratified conservative response ratio was 16.071× on channel 1 and 0.665× on channel 11. This is **PRELIMINARY_ON_CHANNEL_EXCESS** for relative estimator response; the physical selectivity and signal-identification gates remain **INCONCLUSIVE** because the off-channel response varied and estimator gain/AGC and RF coupling are not independently measured. It is not calibrated sensitivity, bandwidth, power or spectrum evidence. See the [TX physical report](TX-PHYSICAL-TEST.md#balanced-50-mhz-receiver-channel-screen) for machine receipts, reproduction commands and full limitations. Both final probes again showed the assigned RX/TX firmware with radio off.

The complex-sample FFT adds source-correlated evidence: all three active channel-1 captures have a strongest baseband bin at 7,180–7,482 Hz (−24.81 to −24.67 dBFS relative to the normalized estimator scale), while the matched radio-off channel-1 captures and all active channel-11 captures peak at or near DC. Treat this as detection of a controlled-source-correlated feature in the estimator stream; it is not independent RF frequency calibration or a spectrum-compliance measurement. The roughly 302 Hz spread between on-channel peak frequencies leaves frequency stability **INCONCLUSIVE**. Per-capture analysis receipts and method are in the [TX report](TX-PHYSICAL-TEST.md#complex-iq-spectral-inspection).

The next receiver characterization varied `k=8,10,12` while holding each record near 40 ms, then repeated in a complementary acquisition order. Across four active/off pairs per setting, measured result cadences were 94,786.730, 33,458.804 and 9,380.863 IQ_EST results/s; median relative RMS contrasts were 20.788×, 30.324× and 7.583× respectively. All 24 paired-frame captures were clean and all 12 source stops passed. This remains a small characterization screen: it suggests stronger relative response at `k=10` under these conditions but does not establish an optimal estimator window, calibrated sensitivity, raw-ADC sample rate or a stable gain response. The [two-screen derived receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json) and [TX report](TX-PHYSICAL-TEST.md#balanced-receiver-window-k-screen-at-matched-acquisition-duration) link the raw captures and hash-checking summary tool.

After the two screens, fresh read-only probes reconfirmed the assigned boards: [Board A](../evidence/physical/rx/board-a-radio-off-recheck-20261128T125649Z.json) reported ESP8266EX RX IQ_EST 0.1.4, 4 MiB flash and SDK opmode `NULL_MODE` / radio off; [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T125456Z.json) reported ESP8266EX bounded TX toneburst 0.1.1, shutdown checks passing and radio off. The probes did not start captures or provide RF stimulus. No ESP32 or S3 board was used for the physical radio tests.


## RX channel screen cross-reference

The latest 13-channel experiment is reported in the [balanced 13-channel TX/RX physical screen](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen). It used the identified ESP8266 boards only, with Board B's fixed 2412 MHz tone and Board A tuning through channels 1–13 in two balanced orders. All 52 IQ/E4 capture receipts passed and all 26 source stops passed. The relative IQ_EST response was strongest at channel 1, but channel 5 also showed a repeatable contrast and channels 5/11 varied between passes. Therefore source-channel excess is preliminary; RX channel selectivity, bandwidth and sensitivity remain INCONCLUSIVE. See the [machine analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json) and [post-test radio-off probes](../evidence/physical/rx/board-a-after-13-channel-screen-20261128T1336Z.json) and [Board B](../evidence/physical/tx/board-b-after-13-channel-screen-20261128T1336Z.json).

## Focused repeat of the channel-5 response

A subsequent balanced repeat compared receiver channels 1, 5 and 11, with four off/on pairs per channel. It used the same fixed Board B toneburst on channel 1 / 2412 MHz. The conservative relative IQ_EST ratios were 14.813× on channel 1, 2.925× on channel 5 and 1.295× on channel 11. All 24 captures passed framing and all 12 source stops passed firmware shutdown checks. This repeats channel 5's off-channel relative excess while keeping channel-11 response below the conservative 2× screen. Because IQ_EST, receiver gain/AGC and ambient RF are uncalibrated or uncontrolled, receiver selectivity remains INCONCLUSIVE. See the [full TX/RX report](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11), both [machine analyses](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) and [1 versus 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json). Both boards ended radio-off.

## Current-session ESP8266 radio check 2026-11-28 14:51 to 14:53 UTC

The COM ports reappeared and were reidentified without touching the separate Espressif native-USB device on COM23. COM21 and COM24 enumerate as CH340 bridges, and their live firmware replies identify Board A as ESP8266EX RX IQ_EST 0.1.4 and Board B as ESP8266EX fixed TX toneburst 0.1.1; both report 4 MiB flash and 80 MHz. Preflight probes at [14:51:05](../evidence/physical/rx/board-a-preflight-only-20261128T145105Z.json), [14:52:16](../evidence/physical/rx/board-a-preflight-only-20261128T145216Z.json) and [14:53:39](../evidence/physical/rx/board-a-preflight-only-20261128T145339Z.json) checked identity and radio-off state without transmission.

One first interleaved baseline/active pair at receiver channel 1, k=10, and 4,096 IQ_EST results measured an active/off estimator-RMS ratio of 24.410× (27.751 dB relative). The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-first-radio-test-20261128T145148Z.comparison.json) links its baseline and active capture receipts.

A three-pair repeat at the same settings returned pairwise active/off RMS ratios of 23.855×, 20.225× and 24.407×. The conservative minimum-active / maximum-baseline contrast was 20.225× (26.118 dB relative). All six IQ/E4 captures passed: 128/128 frames each, with zero CRC errors, sequence gaps or estimated drops. All three source stop/readback checks passed, followed by fresh radio-off and identity probes on both boards. The [three-pair comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z.comparison.json) links all capture receipts, CF32 samples, E4 series and UART wire files. In its first active capture, the measured cycle counter implies 33,458.8 IQ_EST results/s and a 122.4 ms acquisition span; these are finite estimator results, not raw ADC samples or continuous streaming.

This is **PASS for repeatable relative peer-estimator response** for the fixed source/receiver setup. It does not qualify calibrated sensitivity, selectivity, RF power, spectrum, occupied bandwidth, pulse timing or compliance. Receiver gain/AGC and ambient RF were not independently controlled. ASK/APWR values remain undocumented controls, and the receiver is not a spectrum analyzer.

Reproduce after checking the board identities and expected radio-off state:

    .\.venv\Scripts\python.exe tools/sdr8266.py ports
    .\.venv\Scripts\python.exe tools/sdr8266.py rx-info --board A --port COM21
    .\.venv\Scripts\python.exe tools/sdr8266.py tx-fixture --board B --port COM24 --action status
    $run = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
    $output = "evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-$run"
    .\.venv\Scripts\python.exe tools/sdr8266.py tx-toneburst-test --board A --port COM21 --source-board B --source-port COM24 --repeats 3 --samples 4096 --channel 1 --window-k 10 --output $output
    .\.venv\Scripts\python.exe tools/sdr8266.py rx-info --board A --port COM21
    .\.venv\Scripts\python.exe tools/sdr8266.py tx-fixture --board B --port COM24 --action status

The host controller refuses to overwrite existing artifacts, uses only the fixed 2412 MHz profile, stops the source after every pair, and requires shutdown readbacks before reporting the comparison.

Offline 4,096-point spectra of the three active CF32 records show a source-correlated baseband feature at 7.548–7.621 kHz; the three radio-off baselines peak at DC or −8.17 Hz. The feature's interpretation and absolute frequency remain unqualified. See the [six analysis receipts and method](TX-PHYSICAL-TEST.md#offline-spectra-of-the-three-pair-capture).

## Runtime AGC versus fixed-gain profile — 2026-11-28 19:04–19:13 UTC

RX 0.1.9 adds an operator-selected capture gain profile. The existing `sp8esa-rf0-vga0` profile remains the default. The new `agc` option requests normal PBUS work mode, and both profile choices require an exact `RX_PREPARED` state/readback before capture. Startup remains radio-off, every finite capture restores AGC and shuts down Wi-Fi, and the host rejects a requested profile the firmware does not advertise. Board A / COM21 was flashed only after its ESP8266EX identity and private full-flash backup were reverified; Board B / COM24 remained on TX 0.1.8.

The matched screen used the same fixed 40-bit OOK frame (`55d301a5f5`, 33.333 bit/s, 1.2 s) on channel 1 / 2412 MHz, with one source-off baseline and one active capture per trial. Each capture used k=10, 4,096 IQ_EST outputs and 16× averaging (about 2.0 s). The mirrored gain order was AGC, fixed, fixed, AGC:

| Trial | RX gain profile | Conservative active/off IQ_EST RMS ratio | Capture | OOK decode |
|---:|---|---:|---|---|
| 1 | AGC | 2.224× | PASS | INCONCLUSIVE |
| 2 | RF0/VGA0 | 3.759× | PASS | INCONCLUSIVE |
| 3 | RF0/VGA0 | 3.351× | PASS | INCONCLUSIVE |
| 4 | AGC | 2.044× | PASS | INCONCLUSIVE |

All eight baseline/active captures had valid paired IQ/E4 framing, zero CRC or sequence errors, and verified receiver profile acknowledgments. All four OOK frames completed their 40 symbol schedule, all four source shutdown readbacks passed, and final probes reported Board A RX 0.1.9 radio-off with AGC restored plus Board B TX 0.1.8 radio-off. No active capture produced a CRC-valid payload. One active AGC record produced a partial complex-IQ candidate with a sync error; the other active records did not produce valid sync. See the [trial 1](../evidence/physical/link/board-b-to-board-a-rx019-gain-balanced-agc-01-20261128T191109Z.ask-link.json), [trial 2](../evidence/physical/link/board-b-to-board-a-rx019-gain-balanced-fixed-02-20261128T191133Z.ask-link.json), [trial 3](../evidence/physical/link/board-b-to-board-a-rx019-gain-balanced-fixed-03-20261128T191159Z.ask-link.json), and [trial 4](../evidence/physical/link/board-b-to-board-a-rx019-gain-balanced-agc-04-20261128T191222Z.ask-link.json) receipts; each links its raw UART, CF32, E4 and capture metadata.

Within this four-pair screen, fixed gain had a 3.555× median contrast versus 2.134× for AGC. Treat that as **PRELIMINARY relative estimator response only**: two pairs per profile are a small sample, the estimator is uncalibrated, and ambient 2.4 GHz activity and receiver gain state were not independently measured. The earlier unbalanced fixed-gain single-pair contrast of 16.928× fell to 2.096× in its two-pair repeat, demonstrating substantial acquisition-to-acquisition variability. Neither profile qualifies symbol recovery, sensitivity, selectivity, bandwidth, calibrated amplitude, RF output or compliance.

RX 0.1.9 built to 282,880 bytes (RAM 66,888 / 81,920; flash 278,727 / 1,044,464); the [build receipt](../evidence/build/rx-iqest-0.1.9.json) and [binary](../dist/rx-0.1.9/sdr8266-rx-iqest-0.1.9.bin) preserve its SHA-256. The [balanced reproduction runner](../tools/run_rx_gain_profile_screen.ps1) implements the same AGC/fixed/fixed/AGC order; its `-PreflightOnly` mode was run and confirmed both ESP8266 identities and radio-off states without RF. Post-test status receipts: [Board A](../evidence/physical/rx/board-a-post-balanced-gain-screen-20261128T191331Z.json), [Board B](../evidence/physical/tx/board-b-post-balanced-gain-screen-20261128T191331Z.json).

## Fractional-PLL receiver offset follow-up — 2026-11-28

RX 0.1.10 adds a signed `set_rf_freq_offset` request after the ESP8266 channel is selected, bounded to ±12 units of 976.5625 Hz. Board A / COM21 ran separate three-pair screens at −4 and +4 while Board B / COM24 stayed at the centered fixed TX source. The center-control active feature was at a median +8.47 kHz IQ_EST bin. At RX −4 the strongest bin wrapped near −12.07 kHz and the circular baseband shift relative to center was +4.31 kHz; at RX +4 it was +4.46 kHz with a −3.97 kHz circular shift. Minimum active/max-baseline IQ_EST RMS ratios were 22.69× and 27.88×. All 18 captures across the two offset screens and center control passed framing with no sequence gaps; each TX shutdown check passed.

The initial RX −4 attempt stopped before TX arm because firmware reported the requested offset after shutdown had already recentred the receiver. The firmware was corrected to retain the applied request for `RX_BEGIN`, rebuilt and reflashed; the corrected captures and metadata record −4. The host and firmware deliberately label this as requested configuration because the underlying PLL helper has no frequency readback. The peaks close to Nyquist and their circular shifts are relative signal-processing observations, not calibrated LO or RF frequencies. The full joint RX/TX method, raw-linked comparisons, analyzer, and limitations are in the [bounded PLL offset screen](TX-PHYSICAL-TEST.md#bounded-fractional-pll-offset-screen--2026-11-28). RX 0.1.10's [build receipt](../evidence/build/rx-iqest-0.1.10.json), [image](../dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin), and [final radio-off/AGC-restored probe](../evidence/physical/rx/board-a-after-pll-offset-tests-20261128T2302Z.json) retain the current receiver state.

## RX 0.1.10 short-window contrast and cadence — 2026-11-28 23:27 UTC

Board A / COM21 RX 0.1.10 captured three radio-off / fixed-source pairs from Board B / COM24 TX 0.1.13. Each capture requested 2,048 IQ_EST results at `k=10`, decimation 1. All six captures had 64/64 valid paired IQ/E4 records, zero CRC errors, sequence gaps or estimated drops. The minimum active / maximum baseline IQ_EST RMS ratio was 33.069×. The capture-specific measured cadence was 25.823–26.720 kresults/s for the off baselines and 24.495 kresults/s for all active captures; these are finite estimator-output rates and vary with acquisition state.

The comparative response passes the relative IQ_EST contrast gate, but the rate-corrected target 1 ms post-hoc envelope contains one contiguous 63.687–64.667 ms segment per active capture and does not resolve four 10 ms source pulses or their gaps. Paired E4 gives one 62.707–63.687 ms region per active capture. Pulse recovery is **INCONCLUSIVE**; estimator/AGC response is not characterized well enough to equate either envelope with transmitted gate timing. The TX source had already self-timed out before host STOP in every pair, so this was not an active-gate stop test. No calibrated sensitivity, RF frequency, power, bandwidth, spectrum, or framed payload result follows from this experiment. See the full [short-window physical method and analysis](TX-PHYSICAL-TEST.md#short-window-current-firmware-rxtx-comparison--2026-11-28-2327-utc), [raw-linked comparison](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.comparison.json), [IQ envelope receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope.json), [paired E4 receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json), and final [Board A](../evidence/physical/rx/board-a-after-short-window-20261128T2335Z.json) / [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T233514Z.json) radio-off probes.

The independently sampled E4 register series also showed one 62.707–63.687 ms above-threshold region per active capture, with no resolved pulse gaps. The pooled radio-off p99 threshold was influenced by brief baseline excursions. Its raw values are uncalibrated, and this is an estimator-output result rather than a direct gate or RF waveform measurement. The paired replay is in the [E4 receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json).

## RX +8 PLL pilot characterization — 2026-11-29 00:14–00:28 UTC

RX IQ_EST 0.1.10 on Board A / COM21 was tuned at requested PLL offset +8 (nominal +7,812.5 Hz) while TX 0.1.13 on Board B / COM24 remained centered. A three-pair 4,096-result `k=10`, decimation-1 toneburst comparison passed all paired framing checks and measured 19.354× minimum active / maximum baseline I/Q RMS. The strongest active spectral bins moved from the earlier +8.5 kHz region to +83.7–282.6 Hz, with radio-off baselines peaking at DC. These are relative estimator observations; there is no LO readback or calibrated frequency. Neither IQ nor E4 resolved the four 10 ms toneburst pulses.

The existing pilot host controller now accepts the bounded RX PLL request and current TX 0.1.13 when the required fixed-pattern capability is advertised. With fixed RF0/VGA0 and `k=12`, the balanced `11001100` pilot passed the existing raw E4 pattern gate in all three pairs; E4 correlations were 0.960–0.990. Complex-I/Q magnitude passed 0/3. The `10101010` pilot passed the E4 gate in 2/3 pairs, with one active/baseline margin just below threshold. The complex-vector metric yielded repeatable 0.702–0.855 scores across fixed-gain patterns but remains exploratory and unqualified. Runtime AGC with `11001100` passed neither E4 nor I/Q magnitude gates. Each of the nine active pilot schedules completed its eight states; TX reported 16–22 µs maximum symbol lateness and all shutdown checks passed.

The result is **PASS for raw E4 pattern detection in one fixed pattern/configuration**, **INCONCLUSIVE for complex-I/Q magnitude pattern detection**, and **NOT-RUN for CRC-valid payload reception**. Do not describe this as a general receiver or calibrated RF measurement. The complete [TX physical report](TX-PHYSICAL-TEST.md#rx-8-pll-placement-and-fixed-ask-pilots--2026-11-29-0014-0028-utc) links the [toneburst comparison](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), all three [fixed-gain pilot receipts](../evidence/physical/link), and final [Board A](../evidence/physical/rx/board-a-after-plus8-pilot-20261129T002853Z.json) / [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261129T002629Z.json) radio-off probes.

The follow-up [synthetic vector-detector screen](TX-PHYSICAL-TEST.md#synthetic-complex-vector-detector-screen--2026-11-29) found 0.8–5.0% false pattern hits in three of four negative fixture classes at the unchanged candidate gate. A ±0.5% period search did not materially reduce them. The vector score remains unqualified; this does not change the E4-only result.

At 2026-11-29 00:52 UTC, a fresh read-only identity/status probe again identified Board A / COM21 as RX 0.1.10 / ESP8266EX / 4 MiB with radio off and AGC restored ([receipt](../evidence/physical/rx/board-a-next-gate-status-20261129T0052Z.json)). Board B / COM24 independently reported TX 0.1.13 / ESP8266EX / 4 MiB, radio off and shutdown checks passed ([receipt](../evidence/physical/tx/board-b-next-gate-status-20261129T0052Z.json)).

## Fixed-gain and AGC profile-0 repeat — 2026-11-29 04:16–04:22 UTC

The fixed ASK profile campaign's next receiver comparison held profile 0 (`55 d3 01 a5 f5`), channel 1 / 2412 MHz, `k=11`, 4,096 IQ_EST results, 16× E4 decimation and Board B TX / Board A RX roles constant. A three-pair AGC run decoded 0/3 frames; the immediately following `sp8esa-rf0-vga0` fixed-gain run decoded 3/3 exact sequence/payload/CRC frames. Complex-I/Q magnitude decoded 0/3 in both. Radio-off controls yielded 0/3 CRC-valid frames in each run; one AGC baseline had only a partial sync candidate. All 12 captures passed integrity, and all six source schedules passed completion and shutdown checks. The conservative IQ_EST active / maximum-baseline RMS ratios were 0.915 (AGC) and 1.075 (fixed gain). These are uncalibrated relative statistics.

The replay receipts independently hash-validate the raw records. See the [full comparison and limitations](TX-PHYSICAL-TEST.md#fixed-gain-versus-agc-profile-0-repeat--2026-11-29-04160422-utc), the [AGC run](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z.ask-link.json), the [fixed-gain repeat](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), and final [Board A](../evidence/physical/rx/board-a-post-agc-profile-k11-20261129T0418Z.json) / [Board B](../evidence/physical/tx/board-b-post-agc-profile-k11-20261129T0418Z.json) radio-off probes. Board A was restored to AGC. This ordered three-pair screen is evidence for a possible gain-setting effect on this fixed E4 decoder only; it does not qualify the AGC response generally or establish sensitivity. Complex-I/Q symbol recovery and quantization/cadence characterization remain open.

## ASK receiver cadence and PLL follow-up — 2026-11-29 04:36–05:00 UTC

Board A / COM21 RX 0.1.10 and Board B / COM24 TX 0.1.16 ran matched fixed profile-0 captures with fixed RF0/VGA0 gain. The 4× IQ_EST decimation path at `k=12` delivered 2.286–2.304 kresults/s and 571–576 sparse E4 readings/s, but centered, RX ±8 and TX ±8 settings each recovered 0/3 exact frames through either E4 or complex-I/Q magnitude. Their active/max-baseline IQ_EST RMS ratios ranged from 0.753× to 43.122×, showing that this uncalibrated statistic did not predict frame recovery.

A centered `k=11`, 16× control recovered profile 0 with exact sequence, payload and CRC in 3/3 active E4 captures while its radio-off baselines had no expected CRC-valid frame. The matched TX +8 run also passed 3/3; TX −8 passed 2/3 and remained INCONCLUSIVE overall. All three runs failed to recover a frame through complex-I/Q magnitude. The measured cadence was about 1,115 IQ_EST results/s and 279 E4 readings/s. This retains finite E4 frame reception as a qualified, narrow operating point; it does not qualify general complex-I/Q demodulation, sensitivity, frequency accuracy or continuous streaming.

The RX +8 and −8 captures recorded the requested units and then returned to offset zero. The TX offset runs separately confirmed center restoration at source STOP and final INFO. All 48 complete captures passed transport and replay hash checks; all 24 complete TX schedules passed completion and shutdown checks. The detailed matrix, aggregate receipts, failed first parser attempt and reproduction command are in the [ASK cadence and independent PLL screen](TX-PHYSICAL-TEST.md#ask-frame-cadence-and-independent-pll-offset-screen--2026-11-29-0436-0500-utc). Final status-only probes report Board A radio off / AGC restored and Board B radio off with TX offset zero: [Board A](../evidence/physical/rx/board-a-post-txminus8-k11-20261129T050000Z.json), [Board B](../evidence/physical/tx/board-b-post-txminus8-k11-20261129T050000Z.json).

## Firmware crossover after non-reproduced E4 result — 2026-11-29 15:26–15:41 UTC

An earlier fixed-pattern E4-positive result was not reproducing under the then-current RX 0.1.15 / TX 0.1.16 condition. To separate firmware version from the receiver mechanism, Board A was crossed back to RX 0.1.10 while Board B stayed at TX 0.1.16, then Board B was temporarily crossed back to TX 0.1.14 for an exact historical-pair repeat. Every condition used the same fixed 31-chip ASK code, channel 1 / 2412 MHz, APWR control 32, ASK 32/63, RF0/VGA0 receiver profile, 4,096 IQ_EST results and `k=11` with requested RX PLL offset +8 units. Radio-off baselines were interleaved with two active source schedules per condition. Each 3.1 s transmission was explicitly armed and started; completion and the firmware's gate/PBUS/manual-mode/Wi-Fi off readbacks passed. All IQ, E4 and wire capture integrity checks passed. These controls do not measure radiated power or spectrum.

| Receiver / source firmware | Method | Active metric by pair | Predeclared gate | Result |
|---|---|---|---|---|
| RX 0.1.15 / TX 0.1.16 | IQ_EST complex plus E4, `k=11`, +8 | E4 0.699 / 0.405 (margin 0.294); 0.788 / 0.453 (margin 0.335) | E4 active ≥0.80 and active-minus-baseline ≥0.20 in both pairs | INCONCLUSIVE |
| RX 0.1.15 / TX 0.1.16 | Direct low-IF, 100 kHz requested, D=256 | Magnitude-envelope 0.693 / 0.528 (margin 0.166); 0.363 / 0.466 (margin −0.103) | Absolute correlation ≥0.80 and margin ≥0.20 in both pairs | INCONCLUSIVE |
| RX 0.1.10 / TX 0.1.16 | IQ_EST complex plus E4, `k=11`, +8 | E4 0.709 / 0.246 (margin 0.463); 0.624 / 0.421 (margin 0.203) | Same E4 gate | INCONCLUSIVE |
| RX 0.1.10 / TX 0.1.14 | IQ_EST complex plus E4, `k=11`, +8 | E4 0.473 / 0.407 (margin 0.066); 0.647 / 0.402 (margin 0.244) | Same E4 gate | INCONCLUSIVE |

Complex-I/Q magnitude did not meet its absolute threshold in any standard-path pair. The final historic-pair crossover's second E4 pair had a positive margin but remained below the 0.80 active threshold; it therefore does not pass. The exact historic RX/TX firmware pair did not reproduce the older positive result in this session. This does not establish that a firmware regression occurred: RF environment, relative oscillator conditions, timing, or other apparatus state may differ. It does show that the prior positive is not repeatable evidence under this crossover. The two low-IF envelope captures also remain separate from E4 and synthetic detector qualification.

The four full receipts link raw `.cf32`, `.e4u32`, `.s26wire` captures and capture metadata: [RX 0.1.15/TX 0.1.16 standard](../evidence/physical/link/board-b-to-board-a-long-code-standard-k11-plus8-20261129T1530Z.long-code-pilot.json), [RX 0.1.15/TX 0.1.16 low-IF](../evidence/physical/link/board-b-to-board-a-long-code-lowif-100k-20261129T1526Z.long-code-pilot.json), [RX 0.1.10/TX 0.1.16](../evidence/physical/link/board-b-to-board-a-long-code-rx0110-tx0116-k11-plus8-20261129T1534Z.long-code-pilot.json), and [RX 0.1.10/TX 0.1.14](../evidence/physical/link/board-b-to-board-a-long-code-rx0110-tx0114-k11-plus8-20261129T1535Z.long-code-pilot.json). Offline replays are linked for all four; the final historical-pair replay is [here](../evidence/physical/link/board-b-to-board-a-long-code-rx0110-tx0114-k11-plus8-20261129T1535Z.long-code-pilot.replay-20261129T1542Z.json). The [synthetic low-IF envelope screen](../evidence/offline/lowif-envelope-pilot-screen-20261129.json) had 100/100 positive detections and 0/100 hits for each tested null class, but operates on synthetic output-domain data and does not model RF, oscillator offset, or the CIC response.

After the crossover, both boards were restored with esptool 4.14.0 hash verification. Board A now runs RX 0.1.15 with startup radio off, AGC restored and 5,952 free heap bytes; low-IF capture is advertised. Board B runs TX 0.1.16 with startup radio off and shutdown checks passing. See the [Board A flash](../evidence/physical/rx/board-a-flash-final-rx0115-20261129T1540Z.json), [Board A post-flash identity](../evidence/physical/rx/board-a-post-final-rx0115-restore-20261129T1540Z.json), [Board B flash](../evidence/physical/tx/board-b-flash-final-tx0116-20261129T1542Z.json) and [Board B post-flash status](../evidence/physical/tx/board-b-post-final-tx0116-20261129T1542Z.json). The original full-flash backups were rechecked against the private manifest before both writes and remain outside the repository.

The next physical receiver experiment should first isolate the low-IF passband and offset with a bounded tone/offset raster and matched radio-off captures. Before another coded link, reconstruct SP8ESA's exact 32-conversion / D=15 IQLIF path as a separate candidate and establish actual CH340 integrity at higher baud rates. See [the prior-art relevance survey](PRIOR-ART.md).

## Mirrored receiver gain order — 2026-11-29 05:16–05:17 UTC

A follow-up in fixed/AGC/AGC/fixed order repeated profile 0 at `k=11`, 16× E4 decimation and zero RX PLL offset. The fixed-gain captures decoded the exact frame in 2/2 pairs; AGC decoded 0/2, with one active partial candidate INCONCLUSIVE and one no-frame FAIL. Both AGC radio-off baselines also had partial candidates and remain INCONCLUSIVE. All eight captures passed transport/hash checks, and eight hardware-free replays reproduced the per-capture outcomes. All four source schedules completed and shut down; postflight verified Board A radio-off with AGC/PLL restored and Board B radio-off with TX PLL centered. The result is consistent with the earlier 0/3 AGC versus 3/3 fixed-gain screen, while uncontrolled ambient RF and the inconclusive AGC baselines prevent a causal or general AGC conclusion. CF32 magnitude continues to produce no CRC-valid frame. See the [mirrored-order TX report](TX-PHYSICAL-TEST.md#mirrored-receiver-gain-order--2026-11-29-05160517-utc), the [physical aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json), and the [replay aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-replay-20261129T051912Z.json).

## Paired CF32 and E4 estimator analysis — 2026-11-29

The new [offline analyzer](../tools/analyze_ask_iq_e4.py) hash-checks the physical UART receipt, CF32 data/metadata, E4 data/metadata, and independent active/off replay results before comparing the streams. Across the four mirrored pairs, CF32 cadence was 1,114.6–1,116.1 outputs/s and E4 cadence was 278.66–279.03 readings/s. The rates are exactly 4:1 within the recorded precision; firmware metadata specifies that E4 entry `n` corresponds to IQ_EST output `4n`. This is finite windowed-estimator output, not raw ADC sampling.

For the two fixed-gain captures whose E4 replay decoded the full CRC-valid frame, the independently estimated E4 timing was 29.76 ms/symbol (33.60 bit/s). Sampling known bit interiors at that timing produced E4 mark/space in-sample d-prime values of 3.43 and 4.47, with 95% and 97.5% threshold accuracy. These are descriptive measurements using the E4 decoder's timing and the known test bits; they are not a second decoder validation. On the same timing, CF32 magnitude produced inconsistent mark/space direction and weaker separation (d-prime −1.51 and 0.58; in-sample accuracy 17.5% and 60%). Subtracting the matched radio-off I/Q mean or median did not recover a CRC-valid CF32 frame in any of the four active captures. The two AGC captures had no CRC-valid E4 timing reference, and are not counted as valid symbol-timing trials.

The analysis supports a narrow statement: these captures carry a stronger fixed-frame envelope in the separate E4 estimator than in the CF32 magnitude path. It does not identify why, prove an RF sensitivity advantage, or justify adding an IQ decoder correction. The [hash-linked analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json) reports each pair, capture rate, quantization, DC estimate, correlation, timing reference and decoder result. Reproduce without hardware using:

    .\.venv\Scripts\python.exe tools\analyze_ask_iq_e4.py --link-receipt evidence\physical\link\board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json --output evidence\offline\new-ask-iq-e4-analysis.json

The follow-up [complex-vector analysis](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json) includes a seeded rotated-ASK synthetic positive and radio-off null control. Its exploratory physical fit uses E4 timing, then fits a complex mark/space direction from the known active bits; this is deliberately an in-sample diagnostic, not a receiver. The two E4-CRC-valid fixed-gain frames give phases of 130.52° and 5.18° (125.34° apart), in-sample d-prime values of 0.055 and 0.317, and classification accuracy of 55% and 62.5%. The corresponding radio-off projections classify 50%. The AGC captures have no CRC-valid E4 timing reference and are excluded from that comparison. Although the synthetic positive is recovered by the measurement helper, the recorded physical IQ does not show useful phase-projected separation. No phase-aware decoder change is justified.

The next gate is source-level reconstruction of the ESP8266 estimator and calibration path: trace the upstream IQ_EST producer and E4 register semantics against the pinned firmware, then decide whether the E4/CF32 divergence has a testable offline explanation before scheduling another physical RX screen.

## Sparse RX_IQ register observation — 2026-11-29 11:36–11:41 UTC

Board A / COM21 was reidentified as ESP8266EX, 4 MiB, 80 MHz and flashed with RX IQ_EST 0.1.11. Board B / COM24 ran the already identified fixed-frame TX 0.1.16. The receiver's new opt-in sidecar reads four raw words at `0x60000580`, `0x60000584`, `0x60000588` and `0x6000058C` once per eight output IQ_EST records. It does not change the default IQ/E4 wire path. The bounded sidecar holds at most 2,048 snapshots; the firmware advertises 8,128 free heap at startup.

Two radio-off / active pairs used fixed ASK profile 0 (`55 d3 01 a5 f5`) at channel 1 / 2412 MHz, `k=11`, 16× box decimation, 2,048 IQ_EST outputs per capture and fixed RF0/VGA0 receive gain. Each capture delivered 2,048 complex records, 512 E4 words (stride 4) and 256 four-word snapshots (stride 8), with about 1,113–1,115 complex results/s. Both active captures decoded the exact sequence, payload and CRC through E4; neither matched radio-off baseline decoded a frame. CF32 magnitude decoded neither active capture. All four transport captures passed integrity and all four hash-checked offline replay receipts reproduced those outcomes.

Every sampled word at all four candidate registers was exactly zero in every active and baseline snapshot: 256 values per register per capture, one unique value. Correlations with E4 and CF32 magnitude-squared are undefined for constant inputs. This is a **measured raw-read result**, not a measurement of second-order IQ statistics. The pinned upstream note attributes second-order meaning to these addresses by way of `ram_rxiq_get_mis`; the local firmware did not invoke that routine. The installed core binary contains a nontrivial symbol with that name, but its supported signature and call preconditions have not been established. Therefore the zero result neither confirms nor disproves the upstream field interpretation.

The host analyzer [receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-analysis.json) replays and hash-checks both active/off pairs and reports the raw distributions. The [link receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json) and per-capture `.capture.replay.json` files retain the decoded/negative-control outcomes. The flashed image is [`RX 0.1.11`](../dist/rx-0.1.11/sdr8266-rx-iqest-0.1.11.bin), SHA-256 `1F32307282239238CCD9005EB81F81AC34F0CE3355E1FB74A978FCFD0E2A6B05`; its pinned build is in the [build receipt](../evidence/build/rx-iqest-0.1.11.json). A final write was separately verified by esptool ([flash receipt](../evidence/physical/rx/board-a-flash-rx0111-verified-20261129T1153Z.json)); the post-reset identity probe reports RX 0.1.11, 8,128 free heap, AGC restored and radio off ([status](../evidence/physical/rx/board-a-post-verified-rx0111-flash.json)). Board B's final radio-off/shutdown probe is [here](../evidence/physical/tx/board-b-final-after-rx0111-write.json).

Reproduce the controlled test with the identified boards, after fresh identity checks:

```powershell
python tools/sdr8266.py tx-ask-link --board A --port COM21 --source-board B --source-port COM24 --repeats 2 --samples 2048 --window-k 11 --decimation 16 --gain-profile sp8esa-rf0-vga0 --frame-id 0 --capture-moments --output evidence\physical\link\new-rx-moment-test
python tools/analyze_rx_iq_moments.py --link-receipt evidence\physical\link\new-rx-moment-test.ask-link.json --output evidence\offline\new-rx-moment-analysis.json
```

The transmission used the owner-authorized 2.4 GHz ISM test scope, a bounded 1.2 s fixed ASK schedule at 33.33 bit/s, ASK mark/space codes 32/63 and APWR input code 32. Absolute RF output power was not measured; the code is not a power calibration. The follow-up ROM inspection below found the slot-18 call site inside `rom_rxiq_cover_mg_mp`. The direct raw reads above still do not record the two bytes computed by that callback, and the operation that reaches either cover helper is not yet established. The next receiver step is to trace that reachability and design an observation that captures callback outputs without guessing arguments or corrupting PHY state.

## SDK `ram_rxiq_get_mis` and Board A ROM caller audit — 2026-11-29

Static inspection of the pinned PlatformIO Arduino ESP8266 core confirms that the specimen's default SDK archive is `NONOSDK22x_190703` (`libphy.a` SHA-256 `6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`). `phy_chip_v6_cal.o` defines `ram_rxiq_get_mis` at offset `0x1d54`, size `0x1ca`; `phy_chip_v6.o` references it through an `R_XTENSA_32` data relocation and `register_chipv6_phy` installs it at PHY table slot 18 (byte offset 72).

Its disassembly reads the four candidate locations `0x60000580..0x6000058c`, applies a shift derived from `a2`, performs additional multiword arithmetic and writes two one-byte outputs through `a7`. That is more than a raw four-word accessor. The full source-level ABI, meanings and units, required receiver state and valid call timing remain unknown. The same `phy_chip_v6_cal.o` member defines `ram_rxiq_cover_mg_mp` at offset `0x1f30`; its body loads slot 18 at `0x1ff0`, calls at `0x1ff6`, and passes a pointer to two local result bytes in `a7`, which it reads after the call.

For the ROM check, Board A / COM21 was confirmed as an ESP8266EX on the CH340 bridge. PlatformIO esptool 4.11.0 read 65,536 bytes from the ROM address window `0x40000000..0x4000ffff`; the private temporary dump SHA-256 is `32F199BF10DA9A08C6C4E1B556B29C7606656B8A6D04E4F17D5AFA74E5D98C68`. No flash write or RF operation was performed. The pinned core ROM map places `rom_rxiq_cover_mg_mp` at `0x40008b6c`. In the dump, that routine dereferences the PHY table global at `0x3fffc730`, reads byte offset 72 (slot 18) at `0x40008c0f`, and calls the slot at `0x40008c15` with a pointer to two local output bytes in `a7`. The map also names a distinct ROM function `rom_rxiq_get_mis` at `0x40006628`; its existence does not make it the SDK RAM callback installed in slot 18. The separate `rom_dc_iq_est` path was observed to call slots 13 and 12.

This resolves call sites in the SDK RAM cover helper and the ROM cover helper, not the higher-level operation that reaches either one. No direct application call was made and no callback output was captured. The two active and two radio-off captures therefore remain only raw MMIO observations; their all-zero values do not validate or refute the upstream second-order-statistics interpretation. After the read, Board A returned to RX 0.1.11 at 80 MHz with AGC restored, `sdk_opmode=0`, `radio=off` and 8,128 free heap. COM24 independently reported TX 0.1.16 at 80 MHz, `radio=off` and shutdown checks passing. Unique device identifiers were discarded. See the [audit note](../research/ram-rxiq-get-mis-audit.md) and [machine-readable receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json).

## CF32 cadence, quantization and estimator-output spectrum — 2026-11-29

The offline IQ/E4 analyzer now accepts the direct `tx-ask-link` aggregate format used by the sparse-register run, verifies each active/off capture and sidecar hash, and computes a separate full-capture Hann periodogram for complex CF32, its magnitude envelope, baseline-mean-corrected magnitude and E4. The frequency bins use each stream's measured output cadence. This is sequence-domain characterization; it is not an RF spectrum, receiver bandwidth or raw ADC rate. Reproduce without hardware:

```powershell
.\.venv\Scripts\python.exe tools\analyze_ask_iq_e4.py --link-receipt evidence\physical\link\board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json --output evidence\offline\board-b-profile0-rxmom-rx0111-spectrum-analysis.json
```

Both captures delivered 2,048 CF32 records at 1,112.935 records/s and 512 E4 values at about 278.234/s (4:1 cadence/index pairing); the common Fourier bin spacing is 0.543 Hz. The measured signed-I16-to-CF32 mapping is exact at the reported precision. Active captures had 745/736 unique I codes and 726/747 unique Q codes; E4's independently estimated symbol rates were 33.60 and 33.77 symbols/s.

E4 reproduced the fixed frame in 2/2 active captures; both radio-off controls were negative. With the same E4 timing and known bits, E4's in-sample mark/space d-prime was 17.59 and 12.86 at 100% classification. CF32 magnitude d-prime was only 0.030 and −0.386 at 55% and 40%; subtracting the matched radio-off complex mean changed those values to 0.040 and −0.420 at 57.5% and 45%. No CF32 variant passed CRC. These are descriptive known-bit measurements, not an independent frame decoder.

The complex CF32 periodogram's integrated AC power was 379× and 730× its matched radio-off control, yet 98.4% and 98.1% of its AC periodogram energy fell above four times the E4-derived symbol rate. The separate E4 statistic stream had 98.7% and 98.8% below one symbol rate and reproduced the frame. This shows that CF32 sequence variation is present but is not separated into useful ASK symbol levels by the current magnitude path. Peak sequence bins at −377.68 Hz and −535.82 Hz are referenced to the estimator-record cadence and have no direct RF-frequency interpretation. The short captures do not establish the cause of the high-frequency CF32 variation.

The [hash-linked spectral analysis receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-spectrum-analysis.json) preserves the active/off spectra, power bands, CF32 quantization and symbol statistics. Next, resolve how the upstream IQ_EST producer forms its windowed complex output and what path generates the separate E4 statistic before changing the physical decoder or scheduling another receiver screen.

## IQ_EST mode 0 versus mode 1 — 2026-11-29

The pinned upstream receiver exposes a mode argument to `rom_iq_est_enable` and reports an unexplained SNR difference between its two settings. RX 0.1.12 adds an explicit mode-1 setting and includes it in firmware identity and capture metadata. Its ESP8266 image is 285,312 bytes with SHA-256 `392F86DA7E6B07542AD13E6AF99C0FD4D34EEE2A29601D8B4D6D1C7DFBC115FB`; the [build receipt](../evidence/build/rx-iqest-0.1.12.json) validates the ESP8266 image header and checksum. Board A was flashed with esptool 4.14.0, which verified the written hash, then identified as RX 0.1.12 / mode 1 with `radio=off`, SDK opmode 0 and AGC restored ([write](../evidence/physical/rx/board-a-flash-rx0112-mode1-verified-20261129T130821Z.json), [identity](../evidence/physical/rx/board-a-post-iqmode1-rx0112-20261129T1308Z.json)).

Both modes used Board A as receiver and Board B / TX 0.1.16 as the owned source. Each trial paired a 2,048-result CF32 capture and 512-value E4 sidecar at `k=11`, 16:1 decimation, fixed RF=0/VGA=0 capture profile and zero requested PLL offset with an equal-duration radio-off control. Board B sent the same bounded 1.2 s, 40-bit ASK profile on channel 1 / 2412 MHz at 33.33 symbols/s; its fixed digital ASK codes were 32/63 with APWR input code 32. Source shutdown checks passed every trial. Absolute radiated power was not measured and these codes are not calibrated RF power.

The five mode-0 observations consist of two pairs in the [first receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json) plus three fresh pairs after the mode-1 run in the [matched repeat](../evidence/physical/link/board-b-profile0-rxmode0-rx0111-rep2-20261129T1312Z.ask-link.json). The five mode-1 pairs are in the [initial capture](../evidence/physical/link/board-b-profile0-rxmode1-rx0112-20261129T1309Z.ask-link.json) and [three-pair replication](../evidence/physical/link/board-b-profile0-rxmode1-rx0112-rep2-20261129T1310Z.ask-link.json). This A-B-B-A order is not randomized; matched settings and equal trial counts do not remove time/order effects.

E4 decoded the known frame in **5/5 trials in each mode**, with no positive E4 decodes in the paired radio-off controls. CF32 magnitude produced **0/5 CRC-valid frames in mode 0 and 0/5 in mode 1**. Mode 1's post-hoc, E4-timed known-bit statistic had mean d-prime −0.059 and mean in-sample classification accuracy 50.5%, versus −0.475 and 42.5% for mode 0. The mode-1 mean difference is +0.416 d-prime and +8 percentage points, but its median accuracy is 50%; all symbol measurements use E4-derived timing and known transmitted bits and are not held-out decoding. These results do not establish an SNR improvement.

Measured output cadences were about 1,112.94–1,113.00 CF32 records/s and 278.23–278.25 E4 values/s, preserving the 4:1 sample alignment in both modes. The median complex CF32 active/off sequence-periodogram ratio was 379× for mode 0 and 172× for mode 1; individual ratios varied substantially. This statistic is neither RF SNR nor received power. The compared spectral peaks and sample rates refer to finite estimator-output sequences, not raw ADC sampling, RF bandwidth or carrier offset.

The hash-linked [five-pair mode comparison](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) is reproducible from the two per-mode analysis sets with [`compare_iq_estimator_modes.py`](../tools/compare_iq_estimator_modes.py). It classifies mode-1 receiver benefit as **INCONCLUSIVE**: both modes recover only through E4 and neither recovers the frame through CF32 magnitude. The [mode-0 matched analysis](../evidence/offline/board-b-profile0-rxmode0-rx0111-rep2-spectrum-analysis.json) and [mode-1 replication analysis](../evidence/offline/board-b-profile0-rxmode1-rx0112-rep2-spectrum-analysis.json) preserve individual observations and hashes. Board A was restored with a verified RX 0.1.11 image ([restore receipt](../evidence/physical/rx/board-a-restore-rx0111-verified-20261129T131203Z.json)) and now reports RX 0.1.11, AGC restored and radio off; Board B remains TX 0.1.16, radio off with shutdown checks passing ([Board A](../evidence/physical/rx/board-a-final-after-mode-comparison-20261129T1316Z.json), [Board B](../evidence/physical/tx/board-b-final-after-mode-comparison-20261129T1316Z.json)).

## Direct low-IF reconstruction candidate — RX 0.1.13–0.1.15 — 2026-11-29

This specimen adapts the pinned upstream [IQLIF receiver loop](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/blob/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e/CW_CARRIER_TEST/CW_CARRIER_TEST.ino). The upstream design repeatedly requests 32-conversion IQ_EST windows, corrects slow DC drift, mixes with a cycle-counter NCO and applies a second-order CIC decimator. The local command is `RX CAPTURE_LOWIF`; it transfers bounded signed-i16 I/Q and the separate raw E4 register series through the existing framed UART protocol. It does not expose raw ADC samples. Requested IF is translated into a PLL offset before the software mixer; the receipt records requested and realized IF and the applied offset units.

The first physical result was not repeatable. A single 100 kHz / D=256 capture on RX 0.1.13 decoded the fixed profile-0 frame in both the CF32-magnitude and E4 paths. Code review then found that this build's 32-bit CIC accumulators could wrap at the selected decimation, invalidating that positive result as qualification evidence. The following receiver attempts used Board A / COM21 and the same Board B / COM24 fixed 40-bit ASK profile-0 source at channel 1 / 2412 MHz, 33.33 bit/s, ASK codes 32/63 and raw APWR code 32. All source runs were explicitly started, bounded, completed, and shut down; these raw codes are not a calibrated RF-power setting.

| Receiver condition | Active captures | E4 frame decode | CF32-magnitude frame decode | Measured output cadence | Disposition |
|---|---:|---:|---:|---:|---|
| RX 0.1.13, 100 kHz requested IF, D=256; first pair | 1 | 1/1 | 1/1 | about 1.14 ksample/s | Exploratory only; later arithmetic review invalidated CIC-wrap behavior |
| RX 0.1.13, 100 kHz, D=256; repeat | 2 | 0/2 | 1/2 | about 1.14 ksample/s | INCONCLUSIVE |
| RX 0.1.13, 50 kHz, D=256 | 2 | 0/2 | 0/2 | about 1.14 ksample/s | INCONCLUSIVE |
| RX 0.1.14, 100 kHz, D=256; 64-bit CIC arithmetic | 2 | 0/2 | 0/2 | about 0.97 ksample/s | INCONCLUSIVE; output codes were only around ±30 |
| RX 0.1.15, 100 kHz, D=256; bounded 32-bit CIC, fixed RF0/VGA0 | 2 | 0/2 | 0/2 | about 0.983 ksample/s | INCONCLUSIVE |
| RX 0.1.15, 100 kHz, D=256; AGC | 2 | 0/2 | 0/2 | about 0.983 ksample/s | INCONCLUSIVE |

The corrected RX 0.1.15 implementation caps each signed mixer input, uses modulo-32-bit two-integrator/two-comb CIC arithmetic with a proved bound of `4096 × D² ≤ 2³⁰` for `D ≤ 512`, and applies per-output 64-bit integer normalization to recover the intended relative scale. The independent host oracle compares this implementation with a wide-integer CIC reference at D=32, 64, 256 and 512. That numerical result is a **PASS for the arithmetic bound/reference test**, not a physical receiver result. The per-output `int64` multiply/divide also limits cadence: 4,096 outputs at D=256 require 1,048,577 estimator windows including the initial window and took roughly 4.17 seconds (about 983 delivered complex estimator records/s). This is far below the upstream estimator-rate reports and is a local software-path measurement, not RF bandwidth.

The corresponding [build receipts](../evidence/build/rx-iqest-0.1.13.json), [RX 0.1.14 receipt](../evidence/build/rx-iqest-0.1.14.json) and [RX 0.1.15 receipt](../evidence/build/rx-iqest-0.1.15.json) retain image identity; RX 0.1.15 is 292,720 bytes with SHA-256 `7C8DA800967D6351119E4F7019714BAFF47FCB7365E585860615191C21034F6C`. The RX 0.1.15 build uses 74,512/81,920 bytes of static RAM (91.0%) and 288,567/1,044,464 bytes of application flash (27.6%); its startup identity reported 5,952 free heap bytes. Physical aggregates preserve the [initial pair](../evidence/physical/link/board-b-to-board-a-lowif-d256-profile0-rx0113-20261129T1345Z.ask-link.json), [100 kHz repeat](../evidence/physical/link/board-b-to-board-a-lowif-d256-profile0-rx0113-replication-20261129T1347Z.ask-link.json), [50 kHz comparison](../evidence/physical/link/board-b-to-board-a-lowif-50k-d256-profile0-rx0113-rep2-20261129T1354Z.ask-link.json), [RX 0.1.14 arithmetic change](../evidence/physical/link/board-b-to-board-a-lowif-d256-profile0-rx0114-overflowfix-rep2-20261129T1400Z.ask-link.json), [RX 0.1.15 fixed-gain run](../evidence/physical/link/board-b-to-board-a-lowif-d256-profile0-rx0115-scaledcic-rep2-20261129T1407Z.ask-link.json), and [RX 0.1.15 AGC run](../evidence/physical/link/board-b-to-board-a-lowif-d256-profile0-rx0115-agc-rep2-20261129T1408Z.ask-link.json), each with raw captures and analyzer receipts under `evidence/`.

As a positive control of the established route, RX 0.1.13's legacy mode-1 IQ_EST capture recovered the same fixed frame through E4 in 2/2 active captures and 0/2 radio-off controls, while CF32 magnitude recovered 0/2. This control does not exercise the direct low-IF loop and does not rescue its result. The [control receipt](../evidence/physical/link/board-b-to-board-a-iqest-mode1-rx0113-control-rep2-20261129T1349Z.ask-link.json) keeps the two receive mechanisms separate.

Overall disposition: the direct low-IF hardware acquisition is **INCONCLUSIVE**. The `.13` single-pair success is not qualification evidence because its CIC arithmetic was invalid; the bounded `.15` implementation passes its host arithmetic oracle but has no repeatable physical frame decode. No absolute sensitivity, bandwidth, RF amplitude or continuous-capture claim follows. We stopped custom RF trials at this point. Board A was then reidentified and restored to the known RX 0.1.11 specimen with write-hash verification; the post-flash probe reports ESP8266EX / 4 MiB / 80 MHz, AGC restored and radio off ([flash receipt](../evidence/physical/rx/board-a-restore-rx0111-verified-20261129T1413Z.json), [post-flash identity](../evidence/physical/rx/board-a-post-rx0111-restore-20261129T141340Z.json)). Board B remains TX 0.1.16 with radio off and shutdown checks passing ([status](../evidence/physical/tx/board-b-status-after-lowif-20261129T141340Z.json)).

Reproduce the offline comparison without connected hardware:

```powershell
.\.venv\Scripts\python.exe tools\compare_iq_estimator_modes.py `
  --mode0-analysis evidence\offline\board-b-profile0-rxmom-rx0111-spectrum-analysis.json `
  --mode0-analysis evidence\offline\board-b-profile0-rxmode0-rx0111-rep2-spectrum-analysis.json `
  --mode1-analysis evidence\offline\board-b-profile0-rxmode1-rx0112-spectrum-analysis.json `
  --mode1-analysis evidence\offline\board-b-profile0-rxmode1-rx0112-rep2-spectrum-analysis.json `
  --output evidence\offline\new-mode-comparison.json
```

## Deterministic low-IF host model — 2026-11-29

To separate algorithm correctness from the physical result, [`research/lowif_model.py`](../research/lowif_model.py) now models the RX 0.1.15 signed-i16 bound, Q8 DC tracker, cycle-counter NCO, modulo-32-bit CIC, and target normalization. The [fixture tool](../tools/simulate_lowif.py) generates a deterministic CF32 capture, then passes it to the existing profile-0 ASK decoder. It deliberately does not model the ESP8266's RF front end or estimator analog behavior.

Reproduce the checked-in fixture without hardware:

```powershell
.\.venv\Scripts\python.exe tools\simulate_lowif.py `
  --if-hz 100000 --decimation 256 `
  --output evidence\offline\lowif-model-profile0-100k-d256.cf32 `
  --receipt evidence\offline\lowif-model-profile0-100k-d256.simulation.json
```

With an 80 MHz modeled CPU, 250 k estimator windows/s, D=256, requested IF 100 kHz (PLL −102 steps, realized 99,609.375 Hz), a deterministic ±2-cycle interval perturbation, and a counter starting close to `0xffffffff`, the model produces 1,464 CF32 samples at 976.5625 samples/s. The fixed profile `55 d3 01 a5 f5` decodes exactly with zero sync errors and valid CRC. A synthetic residual-frequency error of 40 kHz is a negative control and produces no frame decode. The test does cross the 32-bit cycle-counter wrap.

The [CF32 file](../evidence/offline/lowif-model-profile0-100k-d256.cf32), [format sidecar](../evidence/offline/lowif-model-profile0-100k-d256.cf32.json), and [hash-bearing simulation receipt](../evidence/offline/lowif-model-profile0-100k-d256.simulation.json) are **DERIVED/SIMULATED**. Input carrier, mark/space amplitudes, DC values and noise are synthetic arbitrary estimator codes. This confirms that the modeled digital sequence and current fixed-frame decoder interoperate; it does not explain the failed physical captures or qualify RF acquisition.

## Archived low-IF spectrum comparison — 2026-11-29

The [comparison tool](../tools/compare_lowif_model_spectra.py) verifies the model receipt and CF32 bytes, then rechecks the paired-analysis receipt, link receipt, active/off capture receipts, CF32 files and sidecars for the two RX 0.1.15 fixed-gain pairs and two AGC pairs. It applies the same two-sided FFT procedure to the complex records and magnitude envelope: arithmetic-mean removal, symmetric Hann window, then the fraction of periodogram energy at `|f| <= 1 × 33.3333 Hz` and `|f| > 4 × 33.3333 Hz`. The middle band remains in the denominator. The receipt is [here](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json).

For magnitude, the synthetic model has 92.3% of its centered periodogram energy in the low band and 1.2% above four times the symbol rate. The four physical active captures have a median 10.9% in the low band (range 8.0–18.5%) and 64.6% in the high band (54.6–74.0%). Their paired radio-off captures have medians 13.6% low and 57.7% high. Active-minus-off low-band fractions range from −3.38 to +0.48 percentage points, with median −1.46 points; the active-minus-off high-band fractions are positive in all four pairs (median +6.90 points, range +1.75 to +13.67 points).

This is an exploratory **DESCRIPTIVE_ONLY** result, not a pre-registered physical gate. The physical sample records are 4,096 samples each and the synthetic capture is 1,464 samples; normalized fractions do not remove the effects of different observation durations or unmodeled analog/noise paths. Two pairs per gain setting are too few to infer a stable distribution. High-band energy also appears in the radio-off controls, so its presence cannot be attributed solely to the owned source. The comparison narrows the next question to whether repeated, independently timed active captures add a repeatable low-band envelope component; it does not identify the hardware failure cause. Direct physical low-IF reception remains **INCONCLUSIVE**.

Reproduce to a new receipt path (the tool will not overwrite an existing file):

```powershell
.\.venv\Scripts\python.exe tools\compare_lowif_model_spectra.py `
  --output evidence\offline\lowif-model-vs-physical-spectra-reproduced.json
```

## D=15 low-IF peer contrast and cadence — 2026-11-29 16:11–16:13 UTC

RX 0.1.16 on Board A / COM21 added D=4..512 to its bounded low-IF command; the legacy IQ_EST path is unchanged. Two three-pair screens used D=15, `k=5`, requested IF 100 kHz, RX PLL step −102 (nominally 99,609 Hz after quantization), channel 1, and fixed RF0/VGA0 receive gain. Board B / COM24 supplied its explicit fixed four-pulse channel-1 toneburst on 2412 MHz (ASK input 63, APWR input 32). Each source-off receiver capture was immediately followed by an active-source capture; the first screen requested 1,024 complex outputs, the second 512.

| Screen | Source-off cadence median | Active cadence median | Minimum active / maximum source-off complex-I/Q RMS | Relative contrast |
|---|---:|---:|---:|---:|
| 1,024 outputs | 14,354.926/s | 13,927.577/s | 11.224× | 21.003 dB |
| 512 outputs | 14,298.478/s | 13,833.646/s | 7.701× | 17.730 dB |

Across all twelve captures, cycle-derived cadence ranged from 13,917.884 to 14,414.411 outputs/s. All 144 IQ wire frames and 144 stride-4 E4 frames were valid; no CRC errors, sequence gaps or reported drops occurred. The complete [1,024-output aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json) and [512-output aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-short-window-20261129T161249Z.comparison.json) link the individual captures, CF32/E4 files, sidecars and wire streams. Board A's [post-flash identity](../evidence/physical/rx/board-a-post-flash-rx0116-20261129T161024Z.json) and the final [Board A](../evidence/physical/rx/board-a-final-rx0116-20261129T161440Z.json) / [Board B](../evidence/physical/tx/board-b-final-tx0116-20261129T161440Z.json) probes report RX 0.1.16 / TX 0.1.16 with both radios off; AGC was restored after capture.

The conservative cross-screen ratio is 7.701×, or 17.730 dB, between the smallest active RMS and largest source-off RMS. This is a repeatable **relative direct low-IF complex-I/Q output contrast** for the owned source in these tested conditions. It did not decode a fixed frame, independently classify the received tone, qualify RF selectivity or sensitivity, or establish a continuous receiver. The experiment does not independently exclude ambient/gain influences. All six source-stop commands were acknowledged, but replies reported `previous_active=0` and `previous_gate_active=0`: the fixed toneburst had ended before STOP was processed. These captures therefore do not test active-gate interruption. One per-capture prose label says `k=10` because the host copied the legacy-window option into its descriptive label; the low-IF INFO/capture metadata, command, and comparison aggregate record the actual low-IF window `k=5`. The host label is corrected in the implementation and covered by a regression test; the capture data and settings are unchanged. ASK/APWR remain uncalibrated codes; no absolute RF power, carrier, spectrum, occupied bandwidth, EIRP or compliance measurement was made. The separate previously reported active-gate ESTOP test remains the applicable shutdown evidence.
