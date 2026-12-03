# Physical RX replication

**Current disposition (2026-12-03 03:29 UTC):** The TX022 ceiling-layout transfer passed acquisition integrity, source-state validation, and the unchanged `q=0.16` gate independently on Boards A and C. Each receiver classified all four bounded-active rows above threshold and all eight controls at or below threshold; the 12 matched classifications agreed. All 24 captures passed independent payload/hash/CRC/q replay. Exact application-image restoration and final radio-off checks passed on A/B/C. The result is a relative code-domain commanded-source-state association under this recorded layout, not calibrated RF or sample-clock measurement and not a causal test of spacing, rail, or cabling. See the [2026-12-03 result](../research/tx022-geometry-transfer-results-20261203.md) and the [2026-12-01 TX022 result](../research/tx022-matched-receivers-results-20261201.md).

**Historical disposition (2026-11-29 21:07 UTC):** PASS for bounded IQ_EST acquisition and serial integrity, finite RX 0.1.16 D=15 capture/cadence plus relative direct-I/Q source contrast, 20 integrity-checked raw-I/Q snapshots, and the 48-capture TX 0.1.19 ASK/OOK rawburst protocol. The new ASK-level code-energy comparison is scientifically INCONCLUSIVE: 9/12 paired directions agree, and its median ASK-code difference is only 0.143× the paired OOK gate-off variation. Earlier ±12 TX-offset contrast passed, while the preregistered nine-level monotonicity/R² gate failed; low-IF trials did not decode a frame. Absolute sample-clock/carrier calibration, selectivity, sensitivity, bandwidth and RF levels remain INCONCLUSIVE or NOT-RUN. Fresh probes report both boards radio off.

## TX022 fixed-q screen transferred to the ceiling line — 2026-12-03

The frozen transfer used the same 24-row, per-receiver design: four
source-off, four PHY-prepared ARM-only, and four bounded-active captures on
each of A and C. Board B supplied eight operator-started 30 ms channel-1
windows. All 24 captures passed integrity and source-state checks, with no
retry or failed row. Both receivers passed the fixed `q=0.16` threshold
independently, with 12/12 matched A/C classifications. A standard-library
signed-10 RAW32 replay independently reproduced each payload hash, CRC and q.

| Receiver | Source-off q (n=4) | ARM-only q (n=4) | Bounded-active q (n=4) | Gate |
|---|---:|---:|---:|---|
| A / left | 0.00408–0.01014 | 0.00413–0.01949 | 0.50949–0.51390 | PASS |
| C / right | 0.00710–0.00863 | 0.00726–0.00905 | 0.60040–0.60812 | PASS |

The recorded layout is 31 cm antenna-centre spacing and 29 cm PCB edge gap;
antenna traces point the same way and boards face down on artexed gypsum. The
steel tube rail is about 20 cm below. Cable routes and load details remain
unknown and were held as found. These setup details were not manipulated, so
the result does not isolate their effects. The fixed `q` metric is
dimensionless lower-20-bit signed-10 code-domain energy; upper bits remain
opaque. The user-supplied 40 MS/s scale is not calibrated. No calibrated RF,
exact RF/sample overlap, carrier/sample-rate or generic complex-I/Q claim
follows. ARM-only is gate-off, not a verified RF-off sham.

See the [dated report](../research/tx022-geometry-transfer-results-20261203.md)
for run hashes, restoration, verifier provenance and the full evidence links.

The post-hoc [RAW32 shape analysis](../research/tx022-raw32-shape-20261203.md)
validated the frozen run again, then found active peaks at normalized FFT bin
+1 on A and -1 on C in all four rows per receiver. The exploratory -2..+2
power share medians were 0.9283 and 0.9888; controls ranged from 0.0045 to
0.0487. It reports mean-removed and DC-retaining lag-one coherence separately.
This is **DESCRIPTIVE ONLY** from the same 24 captures: no new gate, RF
calibration, exact RF/sample overlap or generic complex-I/Q result follows.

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

## Matched D=15 80/160 MHz screen — 2026-11-29 16:35–16:37 UTC

RX 0.1.17 added a separately pinned 160 MHz build while keeping the existing RX 0.1.16 / 80 MHz image as the comparison and restore target. The same Board A / COM21 ESP8266EX was flashed with verified images for each configuration; RX INFO read back 80 and 160 MHz respectively. Board B / COM24 stayed on TX 0.1.16. Both images use the same ESP8266 platform/core, flash configuration, estimator path, and application source; CPU clock is the intended firmware change.

The two physical screens used the same three interleaved radio-off/active pairs, 1,024 output samples per capture, channel 1 / 2412 MHz, D=15, requested low IF 100 kHz (PLL −102, nominal 99,609 Hz), low-IF estimator `k=5`, fixed RF0/VGA0 receiver profile, and Board B's bounded four-pulse toneburst (ASK input 63, APWR input 32). The table reports medians of the three captures in each condition. Cadence is derived from target cycle-counter intervals; it is the delivered low-IF estimator-output cadence, not ADC conversion rate or continuous RF bandwidth.

| RX clock | Source-off cadence median (range) | Active cadence median (range) | Minimum active / maximum source-off I/Q RMS | Relative contrast | Active cadence vs 80 MHz |
|---:|---:|---:|---:|---:|---:|
| 80 MHz | 14,354.926/s (14,339.487–14,388.489) | 13,927.577/s (13,917.884–13,964.043) | 11.224× | 21.003 dB | 1.000× |
| 160 MHz | 26,481.298/s (26,472.535–26,569.246) | 25,316.456/s (25,308.447–25,332.489) | 59.366× | 35.471 dB | 1.818× |

All 12 captures returned the configured CPU frequency in firmware metadata. All 192 IQ/E4 transport frames per clock passed CRC and sequence checks, with zero reported gaps or drops. The 160 MHz output cadence is 1.82× the 80 MHz result in these runs; the relative source-on/off contrast was also larger. The runs were sequential, so the contrast difference cannot be attributed to CPU clock alone and does not exclude changing channel conditions. No low-IF frame decoded, and the tone was not independently classified. The test does not measure absolute RF power, calibrated frequency, receiver sensitivity/selectivity, spectrum, occupied bandwidth or compliance. All six post-burst STOP replies across both clock screens reported `previous_active=0` and `previous_gate_active=0`, so they do not add active-gate ESTOP evidence.

The [80 MHz aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json) and [160 MHz aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-rx160-20261129T1636Z.comparison.json) link each capture, CF32/E4 sidecar, and raw wire stream. The 160 MHz build is retained as [RX 0.1.17](../dist/rx-0.1.17/sdr8266-rx-iqest-0.1.17.bin) with its [target-build receipt](../evidence/build/rx-iqest-0.1.17.json). Board A was restored to RX 0.1.16 / 80 MHz using verified flash write; its final [identity receipt](../evidence/physical/rx/board-a-post-rx160-restore-final-20261129T163751Z.json) reports radio off and AGC restored. Board B's final [status receipt](../evidence/physical/tx/board-b-post-rx160-restore-final-20261129T163751Z.json) reports TX 0.1.16 radio off with shutdown checks passing.

## Finite raw-I/Q capture reconstruction — 2026-11-29 17:11–17:22 UTC

The independent `specimens/rawburst` candidate is informed by the pinned ESPBoOm8266 capture path but has its own source and startup protocol. Its 283,488-byte image (SHA-256 `D4EF023C775F5CAF6836C89C4EFE752A3714B4514931666E3C60F9CDAF828479`) was built for the 80 MHz / 4 MiB ESP-12E profile. The [static layout receipt](../evidence/build/rawburst-memory-map.json) places the 0x2040 capture/guard object at `0x3FFE8000`, the saved 8 KiB copy inside `.bss`, and heap after `.bss`; it does not prove runtime DMA bounds. Board A / COM21 was independently identified as ESP8266EX / 4 MiB / 80 MHz before flashing. Board B / COM24 supplied the existing fixed channel-1 / 2412 MHz toneburst source. The rawburst target's startup radio-off, explicit INIT, bounded capture and OFF path remain separate from the ordinary IQ_EST firmware.

Four 2,048-sample captures were made, each using the built-in fixed source controller. For all four, the receiver reported exactly 2,048 samples; host-side CAP20 CRC, payload length, changed-word, overrun-region and guard checks passed; the receiver reported radio off before transfer; and the source returned `TX_STOPPED` with shutdown checks passing. Capture receipts, payloads, decoded CF32 and analysis are retained as [run 01](../evidence/physical/rx/rawburst-board-a-active-01.cap20.capture.json), [run 02](../evidence/physical/rx/rawburst-board-a-active-02.cap20.capture.json), [run 03](../evidence/physical/rx/rawburst-board-a-active-03.cap20.capture.json) and [run 04](../evidence/physical/rx/rawburst-board-a-active-04.cap20.capture.json). The first three predated the transport stopwatch addition; run 04 includes its measured transfer interval.

Run 04 took 576.2087 ms from the host's CAP20 request write to completion of the 5,120-byte payload (71.085 kbit/s effective payload throughput); the END line completed at 581.830 ms. Those timings include target snapshot, DATA framing, UART transfer and host scheduling. They are not pure UART goodput or a repeated-capture rate. The target reported 4,138 CPU cycles from trigger to DONE; at the reported 80 MHz CPU setting this is about 51.7 microseconds of target cycles, not a calibrated sample interval. Host replay uses 40 MS/s solely as an explicit upstream-based assumption.

The decoded run 04 CF32 is 16,384 bytes, SHA-256 `3C5DAD87EA5063250196310D6DAEBB2818F7FF1479AC2FC0DB10DAA267FDE0FB`. Its analyzer reports dimensionless RMS 0.49474, DC I/Q `−0.04918, −0.34093`, strongest FFT bin 0 Hz at −7.48 dBFS, and a −79.77 dBFS median outside the peak guard, conditional on the unmeasured replay rate. All four strongest bins are at DC; the three earlier RMS values were 0.46915, 0.52388 and 0.46552. These are raw numeric observations, not calibrated RF amplitude or a verified tone. A centered source, receiver DC and their mixture all remain consistent with them.

No uncontrolled source-off snapshot was taken because it could contain ambient traffic, and the source status observed after the long UART transfer does not prove its RF gate state during the nominal 51.2-microsecond capture implied by the supplied 40 MS/s rate. Therefore finite sample acquisition and bounded transport/integrity are **PASS**, but source-specific RF detection is **INCONCLUSIVE**. Calibrated sample clock, RF center/power, bandwidth, sensitivity, image rejection, continuous capture and compliance are **NOT-RUN**. After the experiment Board A was restored with hash-verified RX 0.1.16 and reidentified with AGC restored/radio off ([flash log](../evidence/physical/rx/board-a-restore-rx0116-after-rawburst-repeat-20261129T1721Z.log), [status](../evidence/physical/rx/board-a-post-rawburst-repeat-restore-20261129T1722Z.json)); Board B TX 0.1.16 reports radio off/shutdown checks passing ([status](../evidence/physical/tx/board-b-post-rawburst-repeat-20261129T1722Z.json)).

## Controlled TX PLL-offset response — 2026-11-29 17:36–17:41 UTC

The center-frequency CAP20 series above had a DC peak and could not distinguish a centered source from receiver offset. I added host-side phase-slope analysis and a fail-closed option to command bounded PLL offset on the owned TX board. Board A / COM21 ran rawburst 0.1.0; Board B / COM24 ran fixed TX 0.1.16 at channel 1 / 2412 MHz. Requested settings were +12 and −12 PLL units (nominally ±11,718.75 Hz at the source's reported 976.5625 Hz/unit), with two 2,048-sample captures at each sign. Four earlier center captures were analyzed as zero-offset controls. Each capture passed CAP20 CRC/count, guard, overrun, unwritten-word and receiver radio-off checks. The transmitter acknowledged the requested offset, stopped, restored its center offset and reported radio off after each capture.

The new [portable analysis receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json) rechecks all eight raw payload hashes. The minimum lag-one coherence among offset captures was 0.99846. Median phase slopes were +0.00049649 cycles/sample at +12, −0.00011498 at −12, and +0.00021714 across the four center captures. The +12 minus −12 difference is 0.00061147 cycles/sample. Under the explicit, unmeasured 40 MS/s replay assumption, that is 24.46 kHz versus the nominal requested 23.44 kHz difference (ratio 1.044). The analysis passes its predeclared criterion of two repeated captures per sign, minimum coherence 0.8 and an absolute phase-slope difference above 0.0001 cycles/sample.

This is a **PASS** for a repeatable sample-domain response correlated with the controlled transmitter's requested PLL setting. The relation is physically informative but does not calibrate either the requested PLL step or the rawburst sample clock; the numerical Hz values above are conditional calculations. Firmware did not expose a gate-state readback at the exact snapshot instant, so the result is not a calibrated RF tone measurement. Absolute carrier frequency/power, sensitivity, bandwidth, selectivity, continuous acquisition and compliance remain **NOT-RUN**. Board A was restored with a hash-verified RX 0.1.16 write ([flash log](../evidence/physical/rx/board-a-restore-rx0116-after-offset-20261129T1738Z.log)) and reidentified with AGC restored/radio off ([status](../evidence/physical/rx/board-a-post-rawburst-offset-20261129T1742Z.json)); Board B's TX 0.1.16 status confirms center offset zero, shutdown checks and radio off ([status](../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json)). The original private flash backups remain unchanged.

## Intermediate TX-offset scan — predeclared method, 2026-11-29 17:47 UTC

Before collecting further captures, run two Board A rawburst snapshots at each requested Board B TX PLL offset −9, −6, −3, +3, +6 and +9, interleaving positive and negative settings. Include the existing four center captures and two-per-sign ±12 captures in the analysis. The primary recorded quantities are each capture's hash-verified mean-removed lag-one phase slope and coherence, then the least-squares slope of the group-median phase slope against integer PLL units. Descriptive response criteria are: every capture at the nine tested offsets has coherence at least 0.8, the nine group medians are strictly increasing with requested offset, and their linear-fit R² is at least 0.95. These criteria assess monotonic sample-domain response only; they do not calibrate the PLL step, sample clock or RF. Keep the existing ±12 threshold gate separate, preserve every payload and stop/center-restore receipt, and do not take an ambient source-off raw capture.

## Intermediate TX-offset scan result — 2026-11-29 17:47–17:54 UTC

The new [analysis receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json) verifies 20 CAP20 payload hashes: four center captures and two captures at each of ±3, ±6, ±9 and ±12 PLL units. All 20 passed exact sample count, CAP20 CRC, guard, overrun, unwritten-word and receiver radio-off checks. Each of the 16 offset trials received the requested TX offset acknowledgment, then verified source stop, PLL center restoration and radio-off state. Minimum lag-one coherence across the nine groups was 0.9911.

The predeclared nine-group gate is **FAIL**: the medians are not monotonic and the all-level linear-fit R² is 0.8063, below 0.95. The −9 group is especially unstable: its two phase slopes span 0.0000246–0.0004519 cycles/sample, equivalent to 0.050–0.925 phase cycles across 2,048 samples. Both RMS values are small relative to the neighboring offsets. This is consistent with the finite record and mean removal becoming ambiguous near zero IF, possibly mixed with other receiver content, but the exact cause is **INCONCLUSIVE**; no uncontrolled source-off raw capture was taken.

The post-hoc center-to-positive branch (offsets 0 through +12) is monotonic with R² 0.9723; it is an exploratory subset, not the preregistered full-scan PASS. The negative-and-center branch has R² 0.3730 and is not monotonic. The separate ±12 difference gate remains **PASS** (0.00061147 cycles/sample; conditional 24.46 kHz at supplied 40 MS/s). These results show that the short burst can register a controlled relative shift in part of the tested range, while the raw phase estimate is not uniformly reliable over the full offset span. They do not calibrate frequency or show receiver bandwidth/selectivity.

Board A was restored with a verified RX 0.1.16 / 80 MHz write ([flash log](../evidence/physical/rx/board-a-restore-rx0116-after-multilevel-20261129T1753Z.log)) and freshly identified with AGC restored/radio off ([status](../evidence/physical/rx/board-a-post-rawburst-multilevel-20261129T1754Z.json)). Board B's fresh TX 0.1.16 probe reports PLL offset zero, shutdown checks passing and radio off ([status](../evidence/physical/tx/board-b-post-rawburst-multilevel-20261129T1754Z.json)).

## Preregistered rawburst scan with RX LO offset — 2026-11-29 18:18 UTC

The preceding scan had its largest ambiguity near zero relative offset. Before the next physical run, rawburst 0.1.1 adds an explicitly requested receive-PLL offset of −12..+12 units through the private `set_rf_freq_offset` helper. Board A / COM21 will run this image at channel 1 / 2412 MHz with RX offset +12; Board B / COM24 will remain on the existing fixed TX 0.1.16 channel-1 toneburst. The requested RX offset is firmware state only: the helper has no hardware readback. Each completed capture must report that the firmware issued a return-to-center request before disabling the radio. This does not prove the synthesizer reached center.

The target image is [284,096 bytes, SHA-256 `A1AD021385625A3B0CBF698E2E32343B0A0D3A0AC8290D9D5923719629AC4088`](../dist/rawburst-0.1.1/sdr8266-rx-rawburst-0.1.1.bin); its [firmware receipt](../evidence/build/rx-rawburst-0.1.1.json) and [linked SRAM-map gate](../evidence/build/rawburst-memory-map-rx-offset-20261129T1815Z.json) identify the exact build. Only Board A is to be flashed for this run. Both boards must first be independently reidentified on their current ports, have ESP8266EX / 4 MiB / 80 MHz confirmed, and report radio off; Board B must also pass its TX shutdown checks.

Collect two 2,048-sample CAP20 snapshots at each Board B requested TX PLL offset −12, −9, −6, −3, 0, +3 and +6, in this fixed interleaved order: −12, +3, −6, 0, −9, +6, −3, +6, −12, 0, −6, +3, −9, −3. Keep the source's existing bounded four-pulse toneburst and its radio-on time limits. Do not take an uncontrolled source-off snapshot. Relative requested TX-minus-RX offsets are −24, −21, −18, −15, −12, −9 and −6 units: the closest tested point stays six nominal PLL steps from DC. At the explicitly supplied 40 MS/s replay assumption, that nearest point spans only 0.307 phase cycles per 2,048-sample record. The PLL step and sample clock remain uncalibrated.

For every record, require exact CAP20 byte/sample count and CRC, all sentinel/guard/overrun/unwritten checks clear, and receiver radio-off status. Require the RX INIT acknowledgment to match +12 and state that PLL readback is unavailable; after capture require the software center-restore-issued flag. For each source start, retain the requested-offset acknowledgment, bounded completion/stop, center-offset restoration and radio-off/shutdown checks. The source firmware has no gate-state readback at the raw capture instant; 51.2 microseconds is only the nominal window implied by the supplied 40 MS/s rate, so even a successful scan remains a sample-domain attribution rather than calibrated RF evidence.

The predeclared analysis gate is **PASS** only if all seven settings have at least two integrity-valid captures, every capture has lag-one coherence ≥0.8, the seven phase-slope group medians are strictly monotonic in either orientation, and their linear fit has R² ≥0.95. Fewer than two valid captures for any setting is **INCONCLUSIVE**; a complete scan that misses a coherence, monotonicity or R² threshold is **FAIL**. Preserve failed and interrupted captures. No result from this procedure calibrates frequency, power, sensitivity, bandwidth, selectivity or regulatory compliance.

## RX LO-offset scan result — 2026-11-29 18:20–18:24 UTC

After the fresh Board A / COM21 and Board B / COM24 radio-off preflights, Board A was flashed with rawburst 0.1.1; esptool verified the write hash. Board A captured 14 bounded 2,048-sample CAP20 records while Board B supplied the declared fixed toneburst sequence on channel 1 / nominal 2412 MHz. The [run receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-run.json) records the exact source-offset order and all 14 individual payload hashes. Every capture returned the expected byte/sample count and CRC with all unwritten/overrun/guard checks clear; every TX stop/center-restore check and RX radio-off postcheck passed. Each INIT acknowledgment recorded RX +12 units and `pll_offset_readback=false`; firmware issued a center-restore request after each capture, but this remains software state without synthesizer readback.

The [independent analysis receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json) revalidates all 14 payload hashes and passes the preregistered seven-setting gate. Each TX setting −12, −9, −6, −3, 0, +3 and +6 has two captures; minimum lag-one coherence is 0.99397; group medians increase monotonically; and R² is 0.95366 against the 0.95 threshold. With Board A's requested RX shift held at +12, the nearest relative requested TX-minus-RX offset is −6 units. At the unmeasured 40 MS/s replay assumption, the fitted phase slope corresponds to about 915 Hz per requested TX unit, compared with the nominal 976.56 Hz/unit value. Neither number is calibrated.

This is a **PASS** for a repeatable, controlled-setting-correlated phase-slope response in the finite raw-I/Q sample domain. It does not demonstrate source-gate state during the nominal 51.2-microsecond window implied by the supplied 40 MS/s replay assumption, prove that the synthesizer followed either request, or measure absolute frequency, RF level, sensitivity, bandwidth, selectivity or compliance. No uncontrolled source-off raw capture was taken. Board A was restored with a hash-verified RX 0.1.16 / 80 MHz image ([write log](../evidence/physical/rx/board-a-restore-rx0116-after-rxlo-scan-20261129T1824Z.log)) and freshly identified with AGC restored/radio off ([status](../evidence/physical/rx/board-a-post-rxlo-scan-20261129T1824Z.json)); Board B remains TX 0.1.16 with center offset, shutdown checks passing and radio off ([status](../evidence/physical/tx/board-b-post-rxlo-scan-20261129T1824Z.json)). Original private flash backups remain unchanged.

## Preregistered role-reversed rawburst replication — 2026-11-29 18:34 UTC

The fixed-RX-LO scan above passed its gate by a small margin. Before a second physical run, replicate the same scan with board roles reversed to check whether its sample-domain relationship appears with the other physical receiver: Board B / COM24 will run rawburst 0.1.1 at requested RX +12; Board A / COM21 will run the existing fixed TX 0.1.16 toneburst source. Both boards must be reidentified by live firmware, confirmed as ESP8266EX / 4 MiB / 80 MHz and radio-off before either flash. Confirm that the original hash-verified private backups remain available. Flash only the two authorized boards; preserve the same images and exact build identities used above.

Run two 2,048-sample CAP20 captures at each TX request −12, −9, −6, −3, 0, +3 and +6 units with the same fixed interleaved order `−12, +3, −6, 0, −9, +6, −3, +6, −12, 0, −6, +3, −9, −3`, channel 1 / nominal 2412 MHz, RX +12 and the existing bounded toneburst. Keep every payload and sidecar; do not collect uncontrolled source-off samples. Require all existing framing, CRC, hash, guard/overrun/unwritten, source stop/TX center-restore and RX center-restore-issued/radio-off checks. The requested RX helper has no hardware readback, and the source exposes no gate state at the capture instant.

Analyze this replication separately from the first scan. **PASS** requires two integrity-valid captures at each of the seven settings, every lag-one coherence ≥0.8, strictly monotonic group medians in either orientation and R²≥0.95. Missing repeats are **INCONCLUSIVE**; a complete scan that misses a threshold is **FAIL**. Do not pool runs to turn a per-board failure into a pass. Whether it passes or fails, restore Board A to RX 0.1.16 / 80 MHz and Board B to TX 0.1.16, then reidentify both with radio off and TX centered. This is replication of a relative sample-domain response, not frequency calibration or RF-output qualification.

## Role-reversed RX-LO replication result — 2026-11-29 18:37–18:38 UTC

Fresh status-only preflights identified Board A / COM21 as ESP8266EX RX 0.1.16 and Board B / COM24 as ESP8266EX TX 0.1.16, each 4 MiB / 80 MHz and radio off; the TX shutdown checks passed. Their [preflight receipts](../evidence/physical/rx/board-a-pre-rxlo-reversed-20261129T1837Z.json) and [preflight receipt](../evidence/physical/tx/board-b-pre-rxlo-reversed-20261129T1837Z.json) identify this role-reversed run. Board A was flashed as the fixed TX source and Board B as rawburst 0.1.1 RX at requested +12. Both image writes were esptool-verified; the original hash-verified private flash backups remain unchanged.

The [run receipt](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-run.json) contains all 14 2,048-sample CAP20 captures, their sidecars and payload hashes. Board A transmitted the same interleaved requested offsets (−12, +3, −6, 0, −9, +6, −3, +6, −12, 0, −6, +3, −9, −3) on channel 1 / nominal 2412 MHz. Every capture passed the byte/sample count, CRC, payload hash, guard, overrun, unwritten-word and receiver radio-off checks. Every source schedule completed its stop and center-restore checks. No ambient source-off raw snapshot was taken.

The separate [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json) is **FAIL** against the preregistered response gate: all seven settings have two valid captures and minimum coherence is 0.99765, while the group medians are nonmonotonic and linear-fit R² is 0.91944 (required ≥0.95). The +3 to +6 interval reverses direction. Keep the earlier Board A receiver result (R²=0.95366) as a single-pairing observation; it does not replicate across the two board-role assignments. Do not pool the scans. Requested RX/TX PLL steps and 40 MS/s remain uncalibrated, the RX helper has no synthesizer readback, and TX gate state is unavailable at the raw snapshot instant. The sample-domain result does not calibrate RF frequency, output power, bandwidth, sensitivity or compliance.

Board A was restored with a hash-verified RX 0.1.16 / 80 MHz write ([flash log](../evidence/physical/rx/board-a-restore-rx0116-rxlo-reversed-20261129T1840Z.log)); its fresh [postflight](../evidence/physical/rx/board-a-post-rxlo-reversed-20261129T1841Z.json) reports AGC restored, RX offset zero and radio off. Board B was restored with a hash-verified TX 0.1.16 write ([flash log](../evidence/physical/tx/board-b-restore-tx0116-rxlo-reversed-20261129T1840Z.log)); its fresh [postflight](../evidence/physical/tx/board-b-post-rxlo-reversed-20261129T1841Z.json) reports TX offset zero, shutdown checks passing and radio off. An initial restore invocation named a nonexistent image and esptool rejected it before serial negotiation; the corrected verified write followed ([argument-error log](../evidence/physical/tx/board-b-restore-tx0116-rxlo-reversed-20261129T1840Z-invalid-image-path.log)).

## TX 0.1.18 gate-window RX-LO scans — 2026-11-29 19:05–19:25 UTC

An initial attempt with Board A / COM21 TX 0.1.17 and Board B / COM24 rawburst 0.1.1 was rejected by the fail-closed admission rule before CAP20. The read-only `TX GATE?` query RTT was 4,461 µs; at firmware readback, 6,700 µs remained, but the conservative time remaining at host reply was 2,239 µs, below the configured 2,500 µs minimum. No capture request or payload was made. The [receipt](../evidence/physical/rx/rawburst-rxlo-livegate-probe-20261129T1905Z/admission-failure.json) records recovery: receiver `OFF ok`, radio off and RX PLL center restore verified; source stopped after its pattern completed, radio off, shutdown checks passed and TX PLL center restore verified. This is an admission-timing failure, not an RX result.

TX 0.1.18 adds the explicitly started single 30 ms `RAWBURST_WINDOW` pulse and an independent 100 ms SDK gate deadline; startup remains radio-off. The [build receipt](../evidence/build/tx-fixed-2412-0.1.18.json) corresponds to a 289,728-byte image with SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C` ([image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin)). On Board A with rawburst 0.1.1 on Board B, the one-shot [CAP20 payload](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20) passed as a finite capture: 2,048 samples, 5,120 bytes, payload SHA-256 `8B1F4CB50B04588551CC522FEC64EA33D36E024707DA2AF4030DB69AF90EB76A`, with integrity checks and shutdown/center restoration passed. The [capture sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) records 4.025 ms gate-query RTT, 27,332 µs remaining at firmware readback, a conservative 23,307 µs at the host reply and CAP20 write 0.0303 ms after that reply. Payload completed 596.483 ms after CAP20 request, an effective 68.669 kbit/s including target capture, framing and host scheduling. This is not a pure UART rate.

The preregistered 14-capture [TX 0.1.18 scan](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-run.json) passed individual CAP20 transport/integrity checks, active-gate readback admission, bounded source shutdown, receiver OFF and TX/RX PLL-center restoration. Its independent [analysis](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json) **FAILS** the response gate narrowly: every source setting has two valid captures, minimum lag-one coherence is 0.998695, and the seven group medians are monotonic, but R²=0.9490436 versus the required 0.95. Therefore finite acquisition and control execution pass; requested-setting phase-slope attribution does not meet the preregistered gate. This does not invalidate the independent 18:20 scan or the role-reversed 18:37 failure, and the runs must not be pooled.

An independent second 14-capture run on the same Board A source / Board B receiver pairing is preserved in [run accounting](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json) and its separate [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json). It **PASS**es the preregistered response gate: 14/14 captures (two per each of seven offsets), minimum coherence 0.9991074, monotonic increasing group medians and R²=0.9874818. This repeat remains distinct from the immediately preceding 19:15 scan, which is **FAIL** at R²=0.9490436. Record both results; do not pool them or imply the narrow 19:15 miss has been erased. The earlier role-reversed scan also remains a separate failure. The replay's 40 MS/s is supplied, not measured; PLL offset units are requested controls without calibrated frequency readback. Gate query admission establishes an active readback shortly before CAP20 is written, but does not independently timestamp the raw sample trigger. No absolute RF frequency, power, sensitivity, bandwidth, selectivity, continuous acquisition or compliance claim is supported.

A third independent scan is recorded in [run receipt](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json). All 14 CAP20 captures and recovery checks passed, but the response analysis **FAILS**: minimum coherence 0.9940574 and R²=0.7417775. The seven group medians remain strictly monotonic increasing; at TX +6, one capture slope is sign-inconsistent (+0.0006923 cycles/sample versus −0.0003095 in its pair), which drives the fit failure. Across the three separate 19:15, 19:17 and 19:21 scans, gate dispositions are **FAIL / PASS / FAIL**. Thus a repeatable controlled-setting phase-slope response across runs remains **INCONCLUSIVE**; the single passing run is not sufficient to qualify the behavior. Do not pool scans. The source-gate readback and the sample request sequence do not timestamp the actual internal sample trigger. The unmeasured 40 MS/s rate and uncalibrated requested PLL controls continue to rule out absolute frequency and RF-performance claims.

A fourth opposite-sideband scan requested RX −12 and source TX settings −6, −3, 0, +3, +6, +9 and +12 twice each. Its [preregistration](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-preregistration-20261129T1923Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json) and separate [analysis](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) report 14/14 CAP20 and recovery checks **PASS**, while the phase-slope gate **FAILS**: minimum coherence 0.7800703, nonmonotonic group medians and R²=0.3639067. The relative requested +6 group is near DC and yields a large unstable phase slope under the unmeasured 40 MS/s assumption. Across all four independent gate-window scans, outcomes are **FAIL / PASS / FAIL / FAIL** (19:15 / 19:17 / 19:21 / 19:23); repeatable controlled-setting source attribution remains **INCONCLUSIVE**. The rawburst byte/sample path is repeatably executing its integrity and recovery checks, but the current phase-slope method does not qualify a consistent TX/RX tuning response. No absolute frequency or receiver-performance claim is supported.

A fifth scan held RX +12 and used TX −12, −9, −6, −3, 0 and +3 twice each, keeping at least nine requested units of TX/RX separation. Its [preregistration](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-preregistration-20261129T1925Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) show 12/12 CAP20 and recovery checks **PASS**, but response-gate **FAIL**: minimum coherence 0.9995202, one group-median inversion between TX −9 and −6, and R²=0.9266436. The preregistered attempt to remove the near-DC endpoint did not make the full fit pass. Across all five independent scans, gate dispositions are **FAIL / PASS / FAIL / FAIL / FAIL** (19:15, 19:17, 19:21, 19:23 opposite-sideband, 19:25 away-from-DC). Thus repeatable controlled-setting response remains **INCONCLUSIVE** even though all bounded capture/transport/recovery procedures pass. Do not pool runs. Sample rate and PLL requests remain uncalibrated; no absolute RF or receiver-performance claim is supported.

## Fixed-TX receiver-offset near-DC spread screen — 2026-11-29 19:35–19:42 UTC

The planned fixed-source comparison held Board A / COM21 TX 0.1.18 at requested +6 while Board B / COM24 rawburst 0.1.1 cycled receiver requests +12, 0 and −12. The 12 balanced blocks interleaved all three RX settings, for 12 captures per setting and 36 total; each capture was 2,048 samples on channel 1 / nominal 2412 MHz, decoded at a user-supplied 40 MS/s that was not physically measured. The preregistration, run accounting and analysis are separate: [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [scan-run receipt](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json), [scan analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json).

All 36 CAP20 captures passed payload count/hash/integrity and per-capture recovery checks. Each source schedule completed shutdown and TX PLL-center restoration; each receiver reported radio off and the firmware restore-command state. Nonzero RX-offset captures issued the center-restore command; RX-offset-0 captures were already at the requested center, so `restore_issued=false`. The RX firmware has no synthesizer readback, so the requested RX offsets and return to center are not measured physical LO states.

Requested TX-minus-RX offsets are −6 for RX +12, +6 for RX 0, and +18 for RX −12. The farther +18 control had dominant phase-slope sign in 12/12 captures, group MAD 1.8181e−5 cycles/sample and minimum lag-one coherence 0.9942. At −6, MAD was 7.6109e−6 (0.4186× the far-control MAD), with zero sign reversals and greater absolute deviation than the far control in 2/12 blocks. At +6, MAD was 3.9305e−4 (21.618× far), with four sign reversals and greater deviation in 11/12 blocks. Overall minimum lag-one coherence was 0.9041, above the preregistered diagnostic-eligibility threshold, and the hypothesis result is **INCONCLUSIVE**: the spread is strongly elevated at relative +6, but not at −6. This is one-sided asymmetry in a short sample-domain estimator, not symmetric evidence that proximity to DC generally increases spread.

The source was fixed at a requested TX +6; both that control and the RX PLL settings remain uncalibrated. At the supplied 40 MS/s replay rate the relative beat labels are nominal, not frequency measurements. This result does not calibrate RF frequency, establish bandwidth/sensitivity or continuous capture, or qualify the receiver generally. Keep all 36 captures separate from the prior five offset scans; do not pool results across experiments.

The earlier 18:20 fixed-offset response still did not reproduce on the role-reversed receiver at 18:37. Subsequent TX 0.1.18 same-pairing scans produced one response-gate PASS and four FAILs, so the overall controlled-setting behavior remains INCONCLUSIVE. Investigate the near-DC phase-slope instability and group-median variation, and tie any future analysis to a timestamp at the internal sample trigger or an independent calibrated measurement. Continue DSP, replay/workbench and comparative work in parallel; keep the source bounded and radio-off between operator-started bursts.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

This preregistered scan tested whether the apparent requested relative +6 phase-slope spread persists across two RX/TX common-mode settings. Board A / COM21 supplied TX 0.1.18 `RAWBURST_WINDOW` pulses; Board B / COM24 ran rawburst RX 0.1.1. Five conditions were interleaved across 12 balanced blocks: TX +6/RX 0 (relative +6), TX +12/RX +6 (relative +6), TX +6/RX +12 (relative −6), TX +6/RX −12 (relative +18 control), and TX +12/RX −6 (relative +18 control). Each of the 60 captures contained 2,048 samples on channel 1 / nominal 2412 MHz. The [preregistration](../evidence/physical/rx/rawburst-plus6-commonmode-preregistration-20261129T2005Z.json), [run receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-run.json), [analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json) and [per-capture sidecars/payloads](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z) retain the data.

All 60/60 CAP20 payload, count, hash and recovery checks passed. Every live gate admission exceeded the required 2.5 ms conservative margin (22.656–23.581 ms lower bounds at host reply); all source shutdown and TX offset-center restoration checks passed, as did receiver radio-off checks. The RX offset has no hardware readback, so requested RX settings are not measured LO values. The 40 MS/s replay rate is supplied, not measured.

The independent analysis is scientifically **INCONCLUSIVE** for relative-offset attribution. The far-control sign requirement was 11/12; TX +12/RX −6 (requested relative +18) was positive in only 9/12 captures and failed that control gate. The other +18 control reached 11/12. Both +6 groups nevertheless had elevated MAD against their matched far controls: TX +6/RX 0 was 49.50× with greater deviation in 11/12 balanced blocks; TX +12/RX +6 was 13.01× with greater deviation in 9/12. The −6 group was **AMBIGUOUS** (1.11× matched-control MAD; greater deviation in 6/12 blocks). Minimum lag-one coherence was 0.8885, above the 0.8 threshold, but it cannot compensate for the failed far-control sign screen.

Both +6 groups also had median centered relative code RMS near 0.026, compared with about 0.22 for the −6 and +18 groups. This code-domain contrast is consistent with weak-record short-phase-estimate instability as a possible confound, not proof of cause or RF amplitude. No requested PLL setting or sample rate is calibrated; this result establishes neither frequency in Hz nor stable receiver capability. Keep it separate from the five source-offset scans and the prior 36-capture fixed-TX/RX-offset screen; do not pool results.

### Post-hoc estimator and spectrum cross-check — 2026-11-29 20:16 UTC — DERIVED-DESCRIPTIVE

The post-hoc [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json) revalidates all 60 payloads (hash chain `A396580513A93E6EBE191B48EF958B1BC9B59C438CB8D8CDF8F262E435536CC0`) and compares lag estimates from 1 through 128 samples with full and segmented Hann spectra. It is **DERIVED-DESCRIPTIVE** / **DESCRIPTIVE_ONLY**: the same captured records are reanalyzed, not independently remeasured. The [analyzer](../tools/analyze_rawburst_commonmode_quality.py) and [quality implementation](../python/sdr8266/rawburst_quality.py) are linked for reproduction.

The two requested +6 groups have lag-one slope MADs of about 3.20e−4 and 4.51e−4 cycles/sample; their longer-lag estimates move near zero, vary in sign and lose coherence. The −6 and both +18 controls become much tighter from lag 8 onward. The 2,048-point Hann FFT has spacing 1/2,048 = 0.0004883 cycles/sample, too coarse to resolve the nominal +6 offset under the supplied assumptions. Both +6 groups have median non-DC peak at bin −1, as does −6; these spectra do not confirm phase direction.

A deterministic signed-10-bit clean +6 tone with matched centered RMS 0.02566 produces median lag-one absolute error 2.99e−6 cycles/sample and minimum coherence 0.99991. Thus low RMS alone does not explain the physical spread under a clean tone-plus-DC model. The synthetic fixture tests estimator/quantizer response only; it is not a model of the ESP8266 RF path. Sample cadence and RX/TX PLL rates are uncalibrated, so the physical result remains **INCONCLUSIVE** for receiver attribution, frequency and capability.

Concrete continuation: preregister a known balanced ASK/OOK pattern with interleaved TX-on and level-zero windows plus a matched far-offset control. Score a fixed pattern-correlation metric or an alternate estimator across repeated blocks. Keep any resulting physical RF claim **INCONCLUSIVE** unless separately calibrated.

## TX 0.1.19 one-symbol OOK source-correlation scan — 2026-11-29 20:33–20:40 UTC

The [rawburst host API](../python/sdr8266/rawburst_capture.py) supports `capture_port(..., source_symbol_index=0|1)` for this finite source-state experiment. It preflights the fixed ESP8266 OOK profile, selects only profile 0's first off/on symbol, then queries `TX GATE?`. TX 0.1.19 telemetry reports active state, gate readback, symbol index, remaining symbol time and ASK code; the guard requires the requested symbol/gate, ASK code 63 and at least 2.5 ms conservative remaining time after serial-query RTT before CAP20. The stop handler runs after the receiver's `DATA` header and before the payload is drained. It validates the TX stop response and shutdown fields, followed by payload CRC/END and receiver radio-off/restore checks.

The preregistered [plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [physical run receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) cover four requested settings, 12 paired gate-off/on observations each: relative +6 at TX +6/RX 0 and TX +12/RX +6; −6 at TX +6/RX +12; and +18 at TX +6/RX −12. The scan completed 96/96 CAP20 captures (2,048 samples each) and 48/48 pairs. All payload framing/hash, source gate/symbol/ASK63 readback, source-stop, receiver-radio-off and requested center-restore command checks passed. This is **PASS** for the bounded finite CAP20 acquisition and recovery gate. Receiver PLL offset is not hardware-read back; nonzero center restores are evidenced by command/firmware checks, while the RX offset-0 captures were already centered and issued no restore command.

The preregistered primary centered-RMS metric required at least 10/12 positive gate-on-minus-off pairs and positive median at both +6 settings. The [corrected analysis](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) found only 6/12 positive pairs at each +6: median +0.018392 relative code units at TX +6/RX 0 and median −0.057946 at TX +12/RX +6. Thus source correlation is **NOT ESTABLISHED**; the scientific disposition is **INCONCLUSIVE**. Secondary results are mixed: DC-magnitude deltas were positive in 10/12 at +18 (median +0.039270), 7/12 at −6 (+0.000565), 6/12 at the TX +12/RX +6 setting (+0.028183), and 4/12 at TX +6/RX 0 (−0.029860). The far-control DC increase is a secondary code-domain result and is not post hoc promoted to evidence of a +6 response. Raw-power deltas are also mixed.

Timing limits: sidecars report 4,472 trigger-to-DONE CPU cycles per capture, equal to 55.9 μs at the configured 80 MHz; this is CPU timing accounting, not sample-acquisition time or measured cadence. The supplied 40 MS/s is not a physical sample-rate measurement. The run recorded mean DATA-header-to-full-source-finish-callback completion of 259.206 ms (range 257.956–260.238 ms); TX_STOPPED acknowledgements report 5–7 frame bits started. Callback completion includes stop/status handling and is not an exact RF-off timestamp. Emission may continue while the receiver shuts down, so the DATA header and callback-complete time must not be read as RF transition timestamps. Host code now records separate header-to-STOP-write, TX_STOPPED-ack and callback-complete events for future scans, but those newer timestamps are not present in this run's receipts.

Board A / COM21 returned to TX 0.1.19 radio-off state with shutdown checks passing in the [post-scan status receipt](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json). The [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), tracked [image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin) and checksum manifests ([image](../dist/tx-0.1.19/SHA256SUMS.txt), [distribution](../dist/SHA256SUMS.txt)) identify the source firmware. TX PLL and RX requested offsets remain uncalibrated; no physical sample-rate measurement or RX PLL hardware readback is available. These data do not establish calibrated RF frequency/amplitude, sensitivity, bandwidth, absolute receiver performance, or continuous acquisition.

## TX 0.1.19 ASK-level versus controlled OOK gate-off scan — 2026-11-29 20:57–21:07 UTC

The first preregistered attempt, [plan](../evidence/physical/rx/rawburst-asklevel-preregistration-20261129T2057Z.json) and [run](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json), was **INCOMPLETE**. Its 24 ASK-level source captures passed, but all 24 receiver-only control attempts timed out before the first receiver `INFO` response; those control attempts produced no CAP20 payload. Later status-only probing of COM24 succeeded after a 250 ms open-settle delay, but did not isolate the cause. The initial runner omitted a TX source for those controls. Preserve this as a host control-path failure, not a physical receiver result; no receiver-only ambient payloads were collected.

The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) uses four randomized states per block: ASK code 63, ASK code 32, and two fixed OOK frame symbol-0 controls with the tone gate read back off. Every state now starts the controlled Board A source, so transmitter arm/start/stop, TX center restoration and the two-board serial path remain the same. Board A / COM21 was TX 0.1.19; Board B / COM24 was rawburst RX 0.1.1. Both were identified as ESP8266EX, 4 MiB, 80 MHz, and radio-off before the scan. The 12-block [run receipt](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-run.json) and 48 payloads/sidecars record 48/48 capture, hash, source-state, stop and receiver-off checks passing. A fresh [post-scan status receipt](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) confirms TX 0.1.19 radio off with shutdown checks passing and rawburst RX radio off at RX offset zero.

The independent [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) is **INCONCLUSIVE** for ASK-level distinguishability. The primary per-capture raw complex RMS-squared delta (ASK32 minus ASK63) had 9 positive, 2 negative and 1 zero block out of 12; the rule required one direction in at least 10/12. Median absolute ASK delta was 0.006656 normalized code-energy units, while the median absolute paired OOK gate-off control delta was 0.046578 (ratio 0.143; the preregistered minimum was 3.0). No source-linked rawburst ASK-level response is established. Median centered RMS was 0.03695 for ASK32, 0.11090 for ASK63 and 0.02290 for OOK gate-off; these secondary, uncalibrated code-domain summaries do not establish RF amplitude.

The result is scoped to 2,048-sample finite CAP20 snapshots at requested TX PLL +6 / RX center, channel 1 / nominal 2412 MHz, using ASK code values 32/63 and APWR code 32. The 40 MS/s replay rate and PLL steps are uncalibrated; RX PLL has no hardware readback. The scan establishes neither absolute RF power/frequency nor sensitivity, bandwidth, compliance, or continuous receiver performance. Next, use the already demonstrated scalar E4 receiver path or a different independently validated observable; do not repeat the same raw-RMS ASK contrast without a changed hypothesis.

## E4 fixed-frame repeatability check — 2026-11-29 21:17–21:26 UTC

To follow up the rawburst result through the previously demonstrated E4 path, Board A / COM21 was briefly flashed to RX 0.1.16 (mode 1) and then restored to RX 0.1.10; Board B / COM24 ran TX 0.1.19 and then the earlier TX 0.1.16 image. Every image was checked against its recorded SHA-256 before use. Board B sent only the existing fixed profile-0 ASK frame (40 bits, 1.2 s) on channel 1 / nominal 2412 MHz, with APWR input 32, ASK32/63 and both PLL offsets centered. The host ran three radio-off baseline / active-source pairs for each configuration at 4,096 receiver outputs, k=11, decimation 16, fixed RF0/VGA0.

All three configurations passed the finite capture framing/hash checks; all nine source schedules completed the fixed frame and passed TX shutdown checks. No active trial produced a complete E4 frame/sequence/payload/CRC decode: the three configurations were RX 0.1.16 mode 1 + TX 0.1.19 (0/3), RX 0.1.10 + TX 0.1.19 (0/3), and RX 0.1.10 + TX 0.1.16 (0/3). Radio-off baselines produced 0/9 complete CRC-valid frames. CF32 magnitude also decoded 0/9. Fresh post-run probes confirmed Board A RX 0.1.10 and Board B TX 0.1.16, both radio-off.

The last combination exactly matches an earlier same-day configuration that decoded 3/3 active E4 frames with 0/3 baseline decodes. The evening non-reproduction means that earlier E4 link result is not presently repeatable across sessions. This comparison cannot identify the cause: ambient RF and board placement were uncontrolled, and the sessions were separated by many hours. Firmware-only or TX-only regression is not established. Treat the receiver/link result as **INCONCLUSIVE**; keep finite transport and TX stop qualification as **PASS**.

The [comparison receipt](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json) links all current captures and analyses. The [preregistration](../evidence/physical/link/rx-e4-asklink-reversed-preregistration-20261129T211722Z.json), [mode-0/TX 0.1.19 control plan](../evidence/physical/link/rx-e4-asklink-reversed-mode0-control-preregistration-20261129T212027Z.json), and [TX revision control plan](../evidence/physical/link/rx-e4-tx-revision-control-preregistration-20261129T212312Z.json) preserve the sequential troubleshooting decisions. The earlier [3/3 E4 result](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json) and its [offline replay analysis](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.offline-analysis.json) remain a separate historical observation. See the final [Board A / Board B status](../evidence/physical/link/board-pair-e4-txrev-control-postrun-20261129T212650Z.json).

ASK/APWR codes are not calibrated power, requested center/PLL values are not calibrated frequency, and the estimator output is not a raw ADC stream. No absolute power, carrier accuracy, sensitivity, bandwidth, spectrum, EIRP or compliance conclusion follows from these tests.

## Randomized three-profile ASK/E4 repeatability — 2026-11-29 22:10–22:18 UTC

A preregistered, randomized three-block matrix returned Board A / COM21 to RX IQ_EST 0.1.10 with fixed RF0/VGA0, `k=11`, 4,096 IQ_EST results and E4 decimation 16. Board B / COM24 used TX 0.1.16 to schedule three immutable 40-bit ASK profiles at channel 1 / nominal 2412 MHz, with a matched radio-off receiver capture for each source trial. All 18 CAP20 captures passed payload integrity and replay checks; all nine source schedules passed their stop/shutdown checks.

The E4 scalar estimator decoded the expected complete frame and CRC in **9/9 active captures**, with **3/3 for each profile**. None of the nine paired radio-off baselines produced an exact profile frame; CF32 complex-I/Q magnitude also produced **0/9** exact decodes. These are per-matrix results. The same RX 0.1.10 / TX 0.1.16 profile-0 configuration decoded 0/3 active frames in the preceding 21:17–21:26 session, so across-session repeatability remains **INCONCLUSIVE** and the cause is unknown. This does not establish arbitrary payload reception, a generic complex-I/Q demodulator, continuous reception, sensitivity, or calibrated RF power/frequency.

The [preregistration](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) fixes profile order and capture policy; the hash-rechecking [analysis](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) replays all 18 captures. Final post-run identity shows Board A RX 0.1.10 and Board B TX 0.1.16, both radio off ([A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json), [B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json)).

## Rawburst finite capture-counter cadence — 2026-11-30

Board A / COM21 ran rawburst 0.1.2 while Board B / COM24 supplied the
owner-controlled TX 0.1.18 30 ms channel-1 source. The preregistered 24-capture
randomized schedule passed all CAP20 framing, CRC, payload-hash, guard, radio
shutdown and source-stop checks. The relative cadence gate **FAILED**: the
cycle-count fit had R²=0.967917 (required ≥0.98), maximum group-median residual
was 11.78% (limit 10%), and the 256- and 512-sample medians were both 2,541
cycles. The [analysis](../evidence/physical/rx/rawburst-cadence-20261130T0013Z/scan-analysis.json)
preserves all per-count values and conditional source-gate budgets. The
estimated budget margin passed conditionally, but host/USB queue delay was not
measured and the source gate was not read at the internal capture instant.

Board A was then flashed to rawburst 0.1.3 after build and linked-memory-map
checks passed. The flash was hash-verified; post-flash INFO reported ESP8266EX,
4 MiB, 80 MHz, map-safe capture storage and radio off. A preregistered
radio-off host-QPC calibration returned 101/101 CCOUNT samples, estimated
80.001407 MHz, R²=0.9999999990, and −7.19 ppm first/second-half slope
difference; median RTT was 5.55 ms. See the
[calibration receipt](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json).
This measures processor CCOUNT rate only. The rawburst RF acquisition clock
and absolute sample rate remain **unmeasured**. Board B remained TX 0.1.18 and
radio-off after the bounded source runs.

## Focused high-count CAP20 cadence — 2026-11-30

After the 0.1.2 full-range cadence gate failed on its 256/512-sample plateau,
a new preregistered experiment used Board A / COM21 rawburst 0.1.3, whose
capture-start counter is sampled after the `armed` read, immediately before
the pulse write. Board B / COM24 supplied one explicit fixed 30 ms
LOW_POWER_ISM_2412 gate pulse per trial. Five randomized blocks covered
1,024, 1,280, 1,536, 1,792 and 2,048 requested CAP20 words; no threshold from
the earlier run was changed.

All 25 captures passed count, CRC, exact payload length, hash, sentinel/guard,
and post-capture radio-off checks; all 25 sources passed TX_STOPPED shutdown
checks. The focused cadence gate **PASS**ed with a 2.00390625 CCOUNT-cycle per
requested word slope (95% normal-approximation interval 1.998929–2.008883),
R²=0.9999631, 0.263% maximum group-median residual fraction, and strictly
increasing medians. The observed medians were 2,436 / 2,958 / 3,462 / 3,984 /
4,488 cycles; every repeated value was identical and the five block slopes
matched exactly (CV=0%). At the reported 80 MHz this is a conditional finite
capture/DONE cadence of about 39.92 million requested words per second. It is
not an RF ADC sample rate or host-delivered IQ rate.

All gate checks passed admission. The conditional nominal 80 MHz timing model
estimated at least 21.82 ms remaining through observed DONE; host/USB output
queue delay was not measured, so exact RF-source overlap is **NOT AVAILABLE**.
The independent radio-off CPU calibration estimates CCOUNT at 80.001407 MHz
with R²=0.9999999990 and −7.19 ppm first/second-half slope difference; this
calibrates the ESP8266 CPU counter only. Raw RF acquisition cadence in physical
time, absolute sample rate, RF frequency, sensitivity, bandwidth and spectrum
remain unmeasured. The [preregistration](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json),
[run artifacts](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-analysis.json),
[receipt-scope correction](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/metadata-correction.json),
[CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json),
and postflight identities ([Board A](../evidence/physical/rx/board-a-rawburst013-post-highcount-20261130T0041Z.json),
[Board B](../evidence/physical/tx/board-b-tx0118-post-highcount-20261130T0041Z.json)) preserve the evidence.

## Independent high-count cadence repeat — 2026-11-30 01:16 UTC

A second prospective run used a new randomized schedule seed (`20261201`) and
the same five-count, five-block method and thresholds. Board A / COM21 remained
rawburst 0.1.3; Board B / COM24 remained the fixed TX 0.1.18 source. All 25
captures passed count, CRC, payload hash, sentinel/guard and receiver radio-off
checks. All 25 bounded source sessions passed TX_STOPPED shutdown checks. The
analyzer hash-checked 51 run artifacts and returned PASS for capture integrity
and the preregistered cadence gate.

The repeat exactly matches the first run's timing values: 2.00390625 CCOUNT
cycles per requested CAP20 word (95% normal-approximation interval
1.998929–2.008883), R²=0.9999630669, 0.263% maximum group-median residual,
zero block-slope CV, and identical per-count medians of 2,436 / 2,958 / 3,462 /
3,984 / 4,488 cycles. This is a temporal repeat on the same receiver and
source pair; it does not establish board-to-board reproducibility.

The minimum nominal 80 MHz budget margin through observed DONE was 21.664 ms.
The live gate admission passed, but RF gate readback at the actual acquisition
instant and host/USB queue delay are unavailable. Thus source overlap remains
conditional. The absolute RF acquisition sample rate remains **INCONCLUSIVE**;
the 40 MHz replay assumption is not a measured ADC or host-delivered rate.
Preflight and postflight receipts, preregistration, raw captures and analysis
are retained in the [repeat run directory](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z),
with its [preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json),
[Board A postflight](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json)
and [Board B postflight](../evidence/physical/tx/board-b-post-highcount-repeat-20261130T0117Z.json).

## Independent rawburst receiver-board replication — 2026-11-30 01:45 UTC

The added ESP8266 Board C / COM12 was independently identified as ESP8266EX,
26 MHz crystal, 4 MiB flash and CH340 bridge. Its prior TX 0.1.16 INFO status
reported radio, Wi-Fi and tone gate off. TX 0.1.16 does not implement the
`TX GATE?` status command (`ERR UNKNOWN_COMMAND`); the independent source Board B
/ COM24 is TX 0.1.18 and returned an all-zero inactive gate response. Board A
/ COM21 remained rawburst 0.1.3 and radio off.

The new Board C schedule was committed before the experiment with seed
`20261130`, the same five counts, five randomized blocks, source profile and
acceptance gates as the earlier focused repeat. COM12 was flashed with the
verified 284,304-byte rawburst 0.1.3 image (SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`). Its
postflash status reported ESP8266EX / 4 MiB / 80 MHz, `map_safe=true` and radio
off.

All **25/25** finite CAP20 captures passed count, CRC, exact length, payload
hash, sentinel/guard and receiver radio-off checks; all **25/25** bounded
source schedules passed TX_STOPPED shutdown checks. The hash-verifying
analyzer checked 51 run artifacts. The preregistered finite timing gate
**PASS**ed with a 2.00390625 CCOUNT-cycle/requested-word slope (95% normal
interval 1.998929–2.008883), R²=0.9999631, 0.263% maximum group-median
residual, strictly increasing medians and zero block-slope CV. Per-count
medians were again 2,436 / 2,958 / 3,462 / 3,984 / 4,488 cycles, exactly
matching both Board A high-count runs.

Board C's independent radio-off calibration used 101/101 timed CCOUNT queries
and estimated **80.001892 MHz** (R²=0.9999999993; first/second-half difference
−12.76 ppm; median RTT 5.06 ms). This is 6.06 ppm above Board A's measured
80.001407 MHz. The CPU-clock calibration supports comparing the CCOUNT timing
results; it does not calibrate the raw RF acquisition clock. The absolute
sample rate therefore remains **INCONCLUSIVE**. The live source-gate admission
passed and the nominal 80 MHz budget is **PASS_CONDITIONAL** (minimum estimated
margin 22.067 ms through observed DONE); gate state at the internal acquisition
instant and host/USB output-queue delay remain unavailable.

COM12 was restored with esptool verification to the known TX 0.1.16 image
(SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34`).
Fresh Board A / COM21, Board B / COM24 and Board C / COM12 status receipts all
pass with radio off. The evidence consists of the
[pre-registration](../evidence/physical/rx/rawburst-cadence-board-c-independent-preregistration-20261130.json),
[raw run and captures](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z),
[analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json),
[preflight](../evidence/physical/rx/board-c-pre-independent-cadence-20261130.json),
[postflash receiver status](../evidence/physical/rx/board-c-rawburst013-postflash-20261130T0143Z.json),
[Board C CCOUNT pre-registration](../evidence/physical/rx/rawburst-ccount-board-c-preregistration-20261130.json),
[CCOUNT calibration](../evidence/physical/rx/board-c-rawburst-ccount-calibration-20261130T0144Z.json),
[flash log](../evidence/physical/rx/board-c-flash-rawburst013-20261130T0142Z.log),
[restore log](../evidence/physical/rx/board-c-restore-tx0116-20261130T0145Z.log),
and [postflight/restoration receipt](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json).

This is an independent receiver-unit replication on a second board, with the
same source board and host. It qualifies only finite CAP20 transport and the
measured CPU-cycle scaling in the tested count range. It does not qualify
continuous capture, calibrated RF rate/frequency/amplitude, sensitivity,
bandwidth, spectrum or regulatory compliance.

## Matched 80/160 MHz finite DONE-cadence experiment — 2026-11-30

The rawburst specimen now has a pinned 160 MHz build profile, firmware 0.1.4,
beside the existing 80 MHz 0.1.3 profile. Both use the same ESP-12E/4 MiB/DOUT
layout, SRAM capture map, capture commands, CAP20 encoding and host protocol.
The 160 MHz image is 284,256 bytes, SHA-256
`7A8016EDDB0E6FB816AB89FC4864B5596740545744EBCEBFDEE15F937FDAA3A1`; its
image checksum and linked-SRAM gate passed. The [build receipt](../evidence/build/rx-rawburst-160-0.1.4.json),
[memory-map receipt](../evidence/build/rawburst-memory-map-160mhz-20261130.json),
[image](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin) and
[hash list](../dist/SHA256SUMS.txt) identify the artifact.

The clock-scaling protocol was committed before each physical flash. On Board C
/ COM12 and then Board A / COM21, firmware 0.1.4 completed the same randomized
25-capture count scan against Board B / COM24's bounded fixed 30 ms channel-1
source. Each scan passed **25/25** CAP20 count/CRC/hash/sentinel/guard/radio-off
checks and **25/25** TX_STOPPED shutdown checks. Both hash-verifying analyzers
checked 51 artifacts and passed the finite cadence gates. At 160 MHz, each
receiver measured 4.0078125 CCOUNT cycles/requested word (95% normal-approx
interval 4.002282–4.013343), R²=0.9999886, zero block-slope CV and strictly
increasing per-count medians of 5,525 / 6,545 / 7,565 / 8,605 / 9,625 cycles.
The earlier same-board 80 MHz scans measured 2.00390625 cycles/requested word.

Independent radio-off 101-query calibrations measured CCOUNT at 160.003715 MHz
on Board C and 160.004407 MHz on Board A (R² above 0.999999998). Using those
clock estimates, the preregistered 160/80 ratio of normalized microseconds per
requested word was **1.000000 on Board C** and **0.999990 on Board A**; both
pass the predeclared wall-clock-cadence interval [0.90, 1.10]. Thus the CPU
cycle slope doubled while the calibrated time to first observed DONE per
requested word stayed effectively constant on both receiver units. This
supports a repeatable wall-clock finite-capture/DONE cadence across the tested
CPU settings. It does **not** measure the undocumented RF sampling clock or
prove that each requested word corresponds to one RF ADC sample. Absolute RF
sample rate, continuous capture, calibrated frequency/amplitude, bandwidth,
sensitivity, spectrum and compliance remain **INCONCLUSIVE or NOT-RUN**.

The source-gate admission passed in every capture; the nominal reported-clock
budget remained **PASS_CONDITIONAL** with minimum estimated margin above 21 ms.
The RF gate was not observed at the exact internal acquisition instant, host/
USB queue delay is unmeasured, and the source's requested power setting is not
calibrated.

At the end of the earlier clock-scaling comparison, Board A had been restored
to rawburst 0.1.3 / 80 MHz and Board C was on rawburst 0.1.4 / 160 MHz. The
subsequent COM12 transport campaign installed rawburst 0.1.5 / 160 MHz at
460800 baud. After the COM12 sample-content screen below, Board C / COM12
reports rawburst 0.1.5 radio off; Board B / COM24 reports TX 0.1.18 centered
with shutdown checks and radio off. Board A / COM21 was not opened by that
screen. No persistent flash backup or unique chip identifier is included in
the public evidence.

Board A evidence: [pre-registration](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-preregistration-20261130.json),
[clock-calibration plan](../evidence/physical/rx/rawburst-ccount-board-a-160mhz-preregistration-20261130.json),
[raw captures and analysis](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z),
[clock-scaling comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json),
[CCOUNT calibration](../evidence/physical/rx/board-a-rawburst160-ccount-calibration-20261130T0225Z.json),
[flash/restore logs](../evidence/physical/rx/board-a-flash-rawburst160-20261130T0224Z.log),
[restored status](../evidence/physical/rx/board-a-post-restore-rawburst013-20261130T0227Z.json).

Board C evidence: [pre-registration](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-preregistration-20261130.json),
[clock-calibration plan](../evidence/physical/rx/rawburst-ccount-board-c-160mhz-preregistration-20261130.json),
[raw captures and analysis](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z),
[clock-scaling comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json),
[CCOUNT calibration](../evidence/physical/rx/board-c-rawburst160-ccount-calibration-20261130T0220Z.json),
[flash log](../evidence/physical/rx/board-c-flash-rawburst160-20261130T0218Z.log),
[installed status](../evidence/physical/rx/board-c-rawburst160-postflight-20261130T0221Z.json).

The analysis utility is [compare_rawburst_clock_scaling.py](../tools/compare_rawburst_clock_scaling.py).

## Board C rawburst phase-slope response screen — 2026-11-30

The auxiliary Board C / COM12 was reidentified as ESP8266EX / 4 MiB,
rawburst 0.1.5 / 160 MHz / 460800 baud 8N1, radio off. Board B / COM24 was
TX 0.1.18, centered, radio off. Board A / COM21 was left unopened. A frozen
[preregistration](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-com12-phase-slope-20261130T1039Z.json)
specified receiver PLL request +12, 2,048 samples per finite CAP20 record,
seven TX PLL settings repeated twice in a balanced interleaved order, and
the same phase-slope thresholds as the earlier COM21 scan. The 40 MS/s value
remains an analysis assumption.

All 14 captures passed CAP20 framing, CRC, hash, exact count, guard and
post-capture radio-off checks. All 14 source events passed the pre-capture
active-gate query, 30 ms bound, explicit TX stop, TX center restore and
shutdown readbacks. The hash-validating [analysis](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json)
passes the preregistered sample-domain gate: minimum lag-one coherence
0.99636, strictly increasing group medians and R² 0.95485 (threshold 0.95).
The exact fourteen raw records and run receipt are in the [run directory](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/).

This is a promising independent Board C pairing screen, not a fully matched
image replication or cross-session qualification. The earlier positive COM21
scan used rawburst RX 0.1.1 at 80 MHz and TX 0.1.16; this run used RX 0.1.5
at 160 MHz / 460800 baud and TX 0.1.18. The preregistration's erroneous
historical source version is corrected in the [erratum](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-erratum-20261130T1048Z.json)
without rewriting the frozen plan. The first analysis attempt stopped on an
identity-version allowlist omission before analyzing any samples; the
[compatibility amendment](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/analysis-compatibility-amendment-20261130T104216Z.json)
records the analysis-only fix and the unchanged method/gates. The result is a
relative response to requested settings only. PLL units and sample rate are
uncalibrated, and no absolute RF frequency, power, sensitivity, bandwidth or
compliance conclusion follows.

## Matched COM12 rawburst 0.1.5 source-off baud comparison — 2026-11-30

COM12 / Board C was reidentified as ESP8266EX with 4 MiB flash and a 26 MHz
crystal. Rawburst 0.1.5 at 160 MHz was flashed and write-verified in both
115200 and 460800 baud profiles. The same 8N1, channel-1, 2,048-word CAP20
path ran six times in 115200→460800 / 460800→115200 / 115200→460800 order.
No source port was opened and no RF stimulus was commanded. All six payloads
passed CRC, exact sample count, outside/guard and post-capture radio-off
checks. The final installed profile is rawburst 0.1.5 at 460800 baud, radio off.

| Runtime baud | Request-to-payload completion | Effective payload rate |
|---|---:|---:|
| 115200 | 569.3094–569.6020 ms; median 569.4525 ms | 71.9099–71.9468 kbit/s; median 71.9287 kbit/s |
| 460800 | 232.8751–232.9961 ms; median 232.9957 ms | 175.7969–175.8883 kbit/s; median 175.7972 kbit/s |

The 2.4440× median ratio is a same-firmware end-to-end delivery result. Timing
includes target capture, framing, UART transfer and host scheduling; it is not
pure UART goodput. CAP20 words were not unpacked or interpreted. The 40 MHz
sample-rate field is user supplied, not measured; ambient RF was not
characterized.

See the hash-validating [analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[run order](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
and [capture artifacts](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/).

## Matched Board A / Board C rawburst source-attribution replication — 2026-11-30 12:38–12:40 UTC

This batch tested whether the controlled TX PLL phase-slope response reproduced
on Boards A and C with the same receiver image and settings, and whether it
was absent in source-off sham controls. The [frozen preregistration](../evidence/physical/esp8266-matched-rx-replication-20261130/preregistration.json)
was committed before any source pulse. It specified two randomized TX-offset
orders, reversed A/C receiver order between replicates, and balanced
source-on/source-off order: 56 captures total, 28 bounded source events and
28 controls. Each capture used rawburst 0.1.5, 160 MHz, 460800 baud 8N1,
channel 1, 2,048 samples, requested RX offset +12, and one of seven fixed TX
offsets from −12 through +6 units. The supplied 40 MS/s replay value is not a
physical sample-rate measurement.

Board A / COM21 was first read-only identified as ESP8266EX / 4 MiB / rawburst
0.1.3 / 80 MHz / radio off. A read-only ROM probe independently confirmed
ESP8266EX and 4 MiB flash; the unique chip ID was omitted. Board A was then
flashed with the exact [rawburst 0.1.5 image](../dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin)
(SHA-256 `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`).
Esptool 4.14.0 write verification passed and runtime INFO confirmed the
matched profile with radio off. This verifies the written image region; no
full-flash dump/hash was made. Board C was already on the same profile, and
Board B / COM24 was TX 0.1.18 with its radio and gate off.

All 56 captures passed payload CRC/hash, exact count, outside/guard and
receiver radio-off checks. The firmware returns a DATA payload only on the
successful capture path, which rejects unwritten and overrun conditions; this
is source-path evidence, not a separate internal-register readback. All 28 TX
starts reported the fixed 30 ms RAWBURST_WINDOW profile and active gate
readback; each stop, center restore, gate/PBUS/Wi-Fi/TX-clock and radio-off
shutdown check passed. The source was independently status-checked off before
and after every capture. The hash-validating [run order](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/run-order.json)
and [analysis](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/analysis.json)
retain the raw CAP20 files and sidecars.

The preregistered seven-offset result is **INCONCLUSIVE**. Board C passes its
active phase-slope gate: minimum lag-one coherence 0.99565 and group-median
R² 0.98923, strictly monotonic across all seven offsets. Board A fails that
gate: one of 14 active records has coherence 0, the group medians flatten to
zero at requested TX offsets 0, +3 and +6, and the full-range fit is
nonmonotonic with R² 0.92089. The source-off sham series does not pass the
active gate on either receiver. The predeclared paired active-minus-sham phase
fit also fails (R² 0.00613 on A and 0.01270 on C); the sham phase estimates
are mostly low-coherence and are not a reliable numerical phase reference.
No threshold was changed after the run.

A separate **exploratory-only** summary finds source-on lag-one coherence
higher than its paired source-off capture in 13/14 Board A pairs and 14/14
Board C pairs. A post-hoc four-offset Board A subset (TX −12, −9, −6, −3)
has monotonic group medians and R² 0.97241, but this is not the frozen
gate and is not a PASS. The observed flattening is consistent with a
board-specific near-DC/mean-removal ambiguity or relative LO difference; this
mechanism is not established. Requested PLL units have no hardware readback,
and the RF sample rate is uncalibrated. See the [batch summary](../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json)
for independent integrity, source-control, scientific and restoration
outcomes.

After analysis, Board A was restored to the pinned rawburst 0.1.3 / 80 MHz
image (SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`);
esptool verification and runtime INFO passed. Final independent status
checks passed: Board A rawburst 0.1.3 / 80 MHz, Board C rawburst 0.1.5 /
160 MHz / 460800 baud, and Board B TX 0.1.18 all report radio off; both
receivers are on channel 0 with RX offset zero. No calibrated RF output,
frequency, sensitivity, bandwidth, spectrum or compliance claim follows.

## Focused Board A RX-LO screen — 2026-11-30, method finalized

This follow-up is designed to test whether the Board A near-zero phase-slope
flattening in the matched A/C run follows requested relative TX-minus-RX
setting. Board B remains fixed at TX offset 0; Board A receives at requested
RX offsets +6, −6 and +12, corresponding to requested relative settings −6,
+6 and −12. The first two form the symmetric near pair; −12 is the farther
control. Requested units are uncalibrated and are not a frequency measurement.

The frozen design contains four independently shuffled blocks, with one
active/source-off pair at every RX setting in each block: 24 CAP20 captures,
12 active source events and 12 explicit source-off controls. Pair order is
counterbalanced twice each way per RX setting. Active captures use the existing
rawburst 0.1.3 / TX 0.1.18 protocol at 2,048 samples and 115,200 baud. Each
active capture starts one operator-requested 30 ms `RAWBURST_WINDOW` pulse at
the fixed LOW_POWER_ISM_2412 profile; firmware enforces its 100 ms hard gate.
No firmware flash is planned. Receiver center restoration and radio-off plus
source gate-off/status checks are required for every capture and final postflight.

Admission timing is a separate safety gate: a source-active readback must leave
at least 1.5 ms of the gate's host-reported lower bound after subtracting the
measured gate-reply-to-CAP20-host-write interval, and that interval must be at
most 1.0 ms. This is host timing only; it does not establish a shared RF/sample
clock or prove overlap with the receiver's internal acquisition trigger.

Analysis keeps acquisition integrity, bounded TX, source association and
near-DC spread as separate gates. The existing fixed-TX RX-LO analyzer receives
only the 12 active captures. Paired lag-one coherence is screened against each
sham; phase subtraction is omitted unless both paired records have coherence
at least 0.8. The association screen requires active coherence to exceed its
paired sham in at least 9/12 pairs and median active-minus-sham coherence of
at least 0.20. These are deliberately lower screening floors than the previous
matched A/C screen's active-over-sham result (27/28 pairs, median differences
0.484 on A and 0.471 on C); they are not significance or false-alarm thresholds.
Four blocks are a bounded screen, not the earlier twelve-block
qualification. The first identity, integrity, source stop or restoration
failure aborts later scheduled captures and source events. Absolute RF/sample
rate calibration is not a gate for this relative screen.

Fresh status-only profile checks at 14:06 UTC identified Board A / COM21 as
rawburst 0.1.3 / 80 MHz / 115200, Board B / COM24 as TX 0.1.18 / 80 MHz, and
Board C / COM12 as rawburst 0.1.5 / 160 MHz / 460800; all three were radio off.
The receipts are retained under
[`evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed`](../evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/).
The method and runner are implemented and independently reviewed. The
committed [frozen preregistration](../evidence/physical/esp8266-rx-offset-bracket-20261130/preregistration.json)
has SHA-256 `7739D150B4FD3D32D5CBE1C5F102E7236E57AAA722E5BB8EA235DD12ECE1C533`
and validates all 24 schedule entries and pinned inputs. It has not been
modified after freeze. It was committed before the first source pulse; the
completed run order, analysis and final board-state receipts follow below.

## Board A fixed-TX screen result — 2026-11-30 14:15–14:17 UTC

The frozen 24-capture schedule ran on freshly identified Board A / COM21
(rawburst 0.1.3 / 80 MHz) and Board B / COM24 (TX 0.1.18 / 80 MHz). Board B's
requested TX offset stayed at 0; Board A's requested RX offsets were +6, −6
and +12. The run retained all 24 CAP20 payloads and sidecars. Every payload
passed hash/CRC/count/guard/overrun/unwritten checks, each receiver restore and
radio-off check passed, and all 12 source pulses passed `TX_STOPPED`, center
restore and shutdown checks. Board B's status-only gate/radio-off checks passed
before and after every capture. The source gate reply-to-CAP20 host-write delay
ranged from 0.0113 to 0.0158 ms; the lowest remaining host-reported gate margin
at the write was 23.679 ms. These host intervals do not measure RF timing or
prove the internal acquisition trigger overlapped the source window.

The [hash-linked run order](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/run-order.json),
[run summary](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/run-summary.json),
[postflight](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/postflight.json)
and [analysis](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/analysis.json)
retain the outcome. Acquisition integrity, bounded TX, host gate-admission
timing, explicit source-off controls and final Board A/B safe-off are **PASS**.
The source-association gate also **PASS**es: active lag-one coherence exceeds
the paired source-off capture in 12/12 pairs, with median contrast 0.508211.
Coherence is not an RF power measurement. Source-off sham coherence remained
below 0.8, so paired phase subtraction is unavailable.

The preregistered near-DC spread result is **INCONCLUSIVE**. For requested
relative TX-minus-RX +6 (Board A RX −6), the active median slope was
`+0.000254600` cycles/sample with MAD `8.25e−6`; for relative −6 (RX +6) and
the −12 far control (RX +12), all four active slope estimates at each setting
were zero. The symmetric pair therefore did not show the predeclared spread
pattern. This is an asymmetric sample-domain observation consistent with
requested-setting-dependent behavior; it does not establish actual synthesizer
offsets or explain why the other groups returned zero phase slope. Board A's
RX offset has no hardware readback; the nominal PLL scale and 40 MS/s replay
rate remain uncalibrated.

The runner verified Board A on its rawburst 0.1.3 / 80 MHz profile at channel 0,
RX offset 0 and radio off, and Board B TX 0.1.18 at channel 0, offset 0, gate
off and radio off. The final [Board C status-only receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/postflight/board-c-status.json)
also reports rawburst 0.1.5 / 160 MHz, centered and radio off. No board was
flashed, and no absolute RF frequency, power, spectrum, sensitivity, bandwidth
or compliance measurement was made.

### Post-hoc multi-lag check — DERIVED-DESCRIPTIVE

The existing `summarize_short_record` routine in
[`python/sdr8266/rawburst_quality.py`](../python/sdr8266/rawburst_quality.py)
was applied to the 12 active records as an alternate finite-record diagnostic.
It did not change any preregistered threshold or disposition. For requested
relative +6, group-median phase slope stayed near `0.000254` cycles/sample at
lags 1, 2, 4, 8, 16, 32 and 64; it was `0.0002669` at lag 128. Median
coherence at lags 1, 8, 32 and 128 was 0.99992, 0.99927, 0.99324 and 0.92889.
At relative −6 and −12, the median slope remained zero at every tested lag;
lag-128 median coherence was 0.91319 and 0.95204 respectively. This indicates
that the sample asymmetry is not confined to the one-sample estimator, while
remaining an alternate calculation on the same CAP20 records rather than an
independent physical measurement or frequency calibration.

## TX/RX offset-placement crossover — implementation and pre-run state — 2026-11-30

The registered question is whether matched requested TX-minus-RX settings of −6 and +6 yield different finite sample-domain phase responses when Board A's receiver path or Board B's source path receives the nonzero offset request. The four cells are `(TX 0, RX +6)`, `(TX −6, RX 0)`, `(TX 0, RX −6)`, and `(TX +6, RX 0)`. These are uncalibrated requested units; both firmware paths call the same private SDK helper, so this compares board assignment and radio context, not separate setter implementations.

The schedule contains four randomized blocks, four active cells and matched source-off controls: 32 captures total, 16 explicit 30 ms source windows. Each active capture must show TX-active and gate-register readbacks, with the lower-bound remaining time at host reply minus measured reply-to-CAP20-write delay at least 2,500 µs; all 16 active captures must pass. Association is screened separately for each cell (at least 3/4 active coherences above paired sham and median contrast ≥0.20); every active record must also have lag-one coherence ≥0.8. Assignment contrasts use per-block source-minus-receiver slope differences; dependence requires the predeclared tolerance and same direction in at least 3/4 blocks. Any cell failing source association leaves the global disposition **INCONCLUSIVE**. All absolute frequency, sample-rate and RF interpretation remains unavailable.

RX rawburst 0.1.6 / 80 MHz / 115200 and TX 0.1.20 / 80 MHz are build-qualified with PHY crystal-selector telemetry. Images are respectively 284,576 bytes / SHA-256 `DC19697D4419EBFED8648EF3891793BFF3AC6757F62F28627403C1E439C82996` and 290,064 bytes / SHA-256 `BF6C7B461DCF2117DA938D8F838DC59B8324DD0AC2727723D45E624661C68A87`. The RX map keeps the 8,192-byte capture buffer at `0x3FFE8000` with its 64-byte guard and passes the SRAM placement gate.

INIT/ARM acknowledgments report `phy_xtal_selector_sampled` and `requested_offset_helper_called`. The latter reports only whether the requested nonzero-offset branch ran; center-restoration helper calls are tracked by shutdown receipts. These fields are implementation telemetry, not PLL hardware readback. The built images have not yet been installed and this crossover is **NOT-RUN** at this update. Board C remains a status-only specimen outside the run.

## Post-hoc matched-run code geometry — 2026-11-30

The hash-validating offline [code-geometry analyzer](../tools/analyze_rawburst_code_geometry.py)
was applied to all 56 records from the completed matched Board A/C run. It
reports encoded A/B code occupancy, population covariance, complex
pseudocovariance, circularity and covariance-ellipse shape without setting a
new decision threshold. All payloads, adjacent capture receipts, run-order
hashes and source-status receipts validate. The [independent scalar verifier](../tools/verify_rawburst_code_geometry.py)
reproduces every per-capture metric with zero numeric difference.

Board A source-on circularity has median 0.858574 across 13/14 defined records;
source-off median is 0.045766. One active Board A capture has zero centered
variance, making circularity undefined. Board C medians are 0.458086 active
(14/14 defined) and 0.034314 source-off. Active circularity is higher in 12/14
paired records on each receiver. Neither receiver has an encoded endpoint hit.
These descriptive code-domain differences do not change the preregistered
matched receiver **INCONCLUSIVE** result or prove RF attribution, physical
sample meaning, sample-clock rate, or calibrated amplitude. Full definitions,
limits, and hashes are in the [method note](rawburst-code-geometry.md),
[machine analysis](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json)
and [verification receipt](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry-verification.json).

## RAW32 opaque upper-word diagnostic — preparation state — 2026-11-30

Rawburst 0.1.7 now has a separately advertised full-word transport path. The
planned acquisition asks whether transported word bits 20–31 continue to match
the acquisition buffer's known `0x5AA` upper-bit sentinel on two receivers
running identical 80 MHz / 115200 profiles. It describes per-capture match
fraction, value histogram and set-bit counts. Each 2,048-word capture is one
replicate. The upper bits remain opaque; no ADC width, source association or RF
calibration interpretation is registered.

The planned order is A,C,C,A,A,C. Each entry uses one explicit 30 ms Board B
channel-1 `RAWBURST_WINDOW` event. There are no source-off controls because this
batch checks the transport/sentinel path, not source attribution. Required
gates are the exact RAW32 header/count/length/CRC/trailer/sequence, changed-word
count, guard/outside-buffer checks, source gate/start/stop checks and receiver
radio-off confirmation. The fixed interpretation has no threshold.

Board A and C start with distinct rawburst 0.1.3 and 0.1.5 profiles. The
installer uses that distinction to flash A first, records C still on 0.1.5,
then installs C and records both on 0.1.7. After capture, restoration writes
Board A back to 0.1.3 and Board C back to 0.1.5, verifies exact-length flash
readbacks by SHA-256, checks the centered/off firmware profiles and ESTOPs the
Board B source. The separate closure verifier keeps restoration success apart
from the capture-run disposition.

The implementation has target and map receipts, synthetic tests, sidecar
port/settings binding and independent analysis-summary checks. The physical
plan remains **NOT-FROZEN** until fresh status-only A/B/C receipts are
collected and hashed. At 17:35 UTC no ESP8266 CH340 interface was enumerated;
the [availability receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1735Z.json)
records metadata enumeration only. No board status query or RF action occurred;
the physical batch is **NOT-RUN** and current live firmware state is
**UNVERIFIED**. See the [build/map receipts](EVIDENCE.md#raw32-transport-build-and-physical-batch-readiness--2026-11-30)
and [ordered run instructions](../specimens/rawburst/README.md#raw32-full-word-diagnostic-profile--017).

### Preflight and alias-identity closure — 2026-11-30

The preflight collector fingerprints each CH340 hardware ID and requires three
distinct identities for Boards A/B/C. It retains the fingerprint rather than
the raw adapter ID, records status-only profile results, then attempts an
identity-gated OFF on each receiver and ESTOP on the source. These closure
results are separate: an initial profile mismatch remains **FAIL** even when
the stop command succeeds. Install, capture, and restore tools recheck each
frozen port/fingerprint mapping before device operations and abort on a remap.

The independent RAW32 verifier now checks each run entry's 1-based sequence
and independently compares sidecar payload SHA-256 and byte length with the
captured bytes. These software checks do not represent physical installation,
capture, or source events; fresh Board A/B/C identification remains required.

## Sub-cycle complex-code model review — 2026-11-30

An offline follow-up addresses the `1/2048` cycles/sample search boundary in
the retained 24-capture RX-LO screen. It compares DC-only, complex linear-trend
and DC-plus-complex-tone models on the original CAP20 records, profiling the
tone over a signed `±1/N` cycles/sample grid. Four contiguous holdout blocks
report prediction error; the analysis also records DC/tone Gram conditioning.
The [machine result](../evidence/offline/rawburst-subcycle-model-review-20261130.json)
rechecks every payload and capture receipt against the run order and registered
analysis. The [method note](rawburst-subcycle-model.md) documents formulas,
checks and limits.

For the four source-on records at requested RX `-6`, the tone fit has lower
median full-record residual fraction (`0.0989` vs `0.4025` for a trend) and
lower median held-out error (`0.116×` the trend). At RX `+6/+12`, the fitted
tone is nearly DC and the median finite Gram condition is about `318,729`; the
tone does not improve held-out error over a linear trend. Across all active
records the median tone/trend held-out error ratio is `1.00002`. This is a
descriptive model comparison; the registered RX-LO disposition remains
**INCONCLUSIVE**. It adds no source-attribution gate and yields no physical-Hz,
sample-clock, ADC-width or calibrated-amplitude claim.

The current physical continuation is still waiting for fresh ESP8266 CH340
enumeration. The 18:48 UTC metadata-only receipt showed only excluded COM16 and
COM27 S3 interfaces; neither was opened and no serial query or radio action
occurred. Current live ESP8266 firmware is **UNVERIFIED** until positive
reidentification. See the sanitized
[availability receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1848Z.json).

## RAW32 0.1.8 prefill-selection screen — frozen preregistration — 2026-11-30

The six-capture 0.1.7 RAW32 report found no `0x5AA` upper-word matches and a
constant upper value `0x003`, but it did not include source-off captures or a
second buffer-fill pattern. The new screen asks whether captured upper-12-bit
values follow either selected pre-arm fill (`0x5AA` or `0xA55`) on two
receivers, with a source-off sham and one short bounded source event in each
matched pair. The pre-arm pattern readback is separately checked over all 2,048
words with an independent host CRC. Neither gate interprets upper bits as
sample format or RF data.

The frozen plan at
[`preregistration.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration.json)
specifies four blocks, two receivers, complementary prefills, source-off and
bounded-active conditions, and 32 captures total. The replicate unit is the
capture; words within a capture are not treated as independent trials. The
requested-versus-complement bit-agreement score is averaged across the two
prefill captures per block/receiver/source condition. Each cell passes only
when all four block scores are at least 0.90, fails only when all four absolute
scores are at most 0.10, and is otherwise INCONCLUSIVE. Paired source-on/off
histogram distance has no threshold and is descriptive only.

The preregistration binds the A/B/C status-only identity/profile/off receipts
at [21:29 UTC](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2129Z/),
the target build, the linked map and the complete implementation hash set. At
freeze, A was rawburst 0.1.3, B TX 0.1.18 and C rawburst 0.1.5; all were
centered and radio off. The target build and map checks pass. The plan is still
**NOT-RUN** as of the initial 21:29 freeze: no target image had been installed
at that point. The later first physical attempt and its recovery are recorded
below.

### RAW32 0.1.8 prefill screen — first attempt — 2026-11-30 22:12 UTC

The exact 0.1.8 image installed successfully on A then C. Each 285,472-byte
image write passed esptool verification and full readback SHA; both devices
reported rawburst 0.1.8, and Board B remained TX 0.1.18 stopped/off. The
committed plan's first schedule row then failed before any capture was
accepted: Board C, sequence 1, bounded-active returned
`RAW32 timing counters are out of the expected bounded range`. The runner
stopped at sequence 1, completed 0/32 captures, retained no RAW32 payload, and
verified all-board safe-off. The failed row was not retried. Its immutable
[run-order receipt](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-01/run-order.json)
has SHA-256 `29C8EE4B38B08CE9B8F9D767A448575C38A1F394DB210C7278709EA6E4B50AFD`.

Source inspection found the timing-contract mismatch: the 0.1.8 CCOUNT starts
before the full 2,048-word prefill write/readback, but the host adapter reused
the legacy `<80,000`-cycle cap. The actual timing field was not retained by the
failed host receipt, so its value is unknown. The host correction now treats
the 0.1.8 command-to-capture value as a positive uint32 operation diagnostic,
with the scientific prefill gates unchanged; 0.1.7 retains its prior bound.

Restoration is **RESTORED-UNVERIFIED** because the run did not complete, but
both original images pass full readback: A 284,304 bytes, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`; C
284,288 bytes, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
The restore receipt is
[`restoration.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/restoration.json),
SHA-256 `C284FC355043A69650B78081AED6D5D9E35CBC1961EB6EBAE2232B7D34A3E9D6`.
A separate 22:20 status-only postflight again passed A/B/C original profiles
centered and radio off:
[`postflight-20261130T2220Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/postflight-20261130T2220Z/).
The 663-test local suite, `compileall`, and `git diff --check` pass for the
counter-contract correction. No new source transmission occurred after the
first failed row. No RF/sample interpretation is qualified by this attempt.

See the [full batch record](../research/rawburst018-prefill-screen-20261130.md).

### Resume identity/off preflight — 2026-11-30 22:37 UTC

Status-only reidentification passed on the three in-scope ESP8266 boards:
A/COM21 fingerprint `64F198...A41B` rawburst 0.1.3 / 80 MHz / 115200;
B/COM24 `2DE889...218C` TX 0.1.18 / 80 MHz / 115200; and C/COM12
`2E6858...572D` rawburst 0.1.5 / 160 MHz / 460800. All are centered or stopped,
and radio-off verification passed. COM28 is unassigned and unopened. The full
status-only collection is in
[`preflight-20261130T2237Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2237Z/).
No new install or RF event occurred. Pico and S3 devices remain untouched.

## RAW32 0.1.8 result and lower-word post-hoc analysis — 2026-11-30 23:06 UTC

The corrected frozen plan completed all 32 captures on Boards A/C. Installation,
sample counts, payload/sidecar hashes and CRCs, guards, pre-arm prefill
readback, source stops, and all-board safe-off passed. The fixed preregistered
analyzer reports acquisition **PASS** and scientific **FAIL**: all four
receiver × source-state pattern-follow cells scored 0.0, and every returned
word had upper bits `0x003`. The selected `0x5AA`/`0xA55` patterns were not
present in the returned upper bits. Upper-bit source-on/off histogram TV was
0.0; this statistic is limited to the same upper-bit point mass.

A distinct hash-checking offline analysis
([tool](../tools/analyze_rawburst018_low20_posthoc.py),
[machine result](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json))
then decoded the repository's lower-20 signed A/B code convention. The
dimensionless uncentered code-norm RMS was higher in all 16 matched
bounded-active/off pairs: median `82.6423×`, range `13.3724×`–`155.2052×`.
Board A was 8/8 (median `118.7656×`); Board C was 8/8 (median `75.9020×`).
Mean-removed ratios were also higher in 16/16 pairs (range `5.8256×`–
`107.3888×`). This is post-hoc exploratory evidence because these features
were not registered for the screen. It suggests a strong commanded-source-
state-associated code response worth an independent preregistered replication,
but it does not change the registered prefill **FAIL** or establish calibrated
RF amplitude, ADC voltage, exact sample overlap, or generic I/Q demodulation.

On active rows, the minimum conservative source-gate lower bound at the host
reply was `22.162 ms`; the receiver's command-to-capture-start diagnostic was
`918618`–`918896` cycles at reported 80 MHz. The approximately `143.6 ms`
RAW32 data-header latency occurs after acquisition and includes data delivery;
it is not evidence that the source window missed the capture. These are
separate host and firmware observations, not a shared RF/sample clock.

Restoration and independent verification both passed. Board C's initial
restored-profile query at 115200 timed out; its recorded retry at 460800 found
the expected rawburst 0.1.5 profile, followed by exact image readback PASS. A
fresh 23:12 UTC status-only preflight then passed all three established
ESP8266 identities, centered/stopped profiles and radio-off checks. See the
[full batch report](../research/rawburst018-prefill-screen-20261130.md) and
[run-order](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/run-order.json).

The next experiment should be a smaller independent replication with one
fixed prefill, balanced source-on/off pairs across A/C, and the lower-20
code-norm metric and threshold fixed before acquisition. Preserve separate
acquisition-integrity, firmware source-gate/stop, code-domain association, and
calibration outcomes.

At 23:36 UTC a new status-only identity/profile check again passed all three
boards, centered/stopped and radio-off. Its collection is
[`preflight-20261130T2336Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2336Z/collection.json)
(SHA-256 `7A41FC29B22F52200DEFBFC63AAB47F2C0F99B94D3AB6C49981AFFEEE6184EC0`).

## RAW32 0.1.9 PREPARE/GO matched source-state screen — Attempt 1 stopped before capture — 2026-12-01

After the dedicated and repository-wide hosted qualification passed, Board A
and Board C were installed with the same 0.1.9 / 80 MHz / 115200 receiver
image. Both 287,216-byte app-image write verifications and complete readback
hashes matched `286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`.
The frozen schedule was eight adjacent source-off/active pairs across A/C;
the source remained stopped during installation.

Attempt 1 **FAIL**ed during the runner's protocol preflight on the first
`RAW32 PREPARE` response, exactly `ERR RAW32 PREPARE failed radio_off=1`.
Zero of 16 captures were accepted; the wrong-nonce/expiry probes did not
complete; no valid GO or Board B source event was sent. The run-order receipt
has SHA-256
`C8B5D0219693521D4DD24AF75AEDBEFF66F9895181AEB17211C20E00A0849E28` and
records all-board radio-off verification. No sample analysis was run.

Source inspection found that the pre-run negative-protocol probe issued
PREPARE without first sending `INIT 1 0`. Firmware `prepareRaw32()` requires
`rxReady`; startup/OFF leaves it false, while the regular capture path
initializes the receiver before PREPARE. The generic error response confirms
radio-off but does not identify the failed guard; `rxReady=false` is therefore
the source-backed inference from the off-state and exact command sequence.

Both receivers were restored to their exact previous app images, with
write-verification and full-length readback PASS: A/0.1.3
(`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`) and
C/0.1.5 (`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`).
The recovery is **RESTORED-UNVERIFIED** because acquisition was incomplete;
restored profiles and final A/B/C safe-off checks passed. The restoration hash
is `C99B8146A90B8A067DD86668D1E30063AFF64BA8B2037814B2878447257B526B`.

The host safety probe now explicitly initializes and verifies centered
channel-1 RX-idle before both negative PREPAREs, with a second INIT after the
wrong-token path turns the radio off. Its test verifies the INIT/PREPARE order,
two invalid GO attempts, zero valid GO and final off state. Local verification
passes 713 tests, compileall and `git diff --check`. Commits `04a2791` and
`959a9b9` contain the corrected probe and evidence. Hosted checks for the
current head are queued. A separate Attempt 2
[preregistration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/preregistration.json),
SHA-256 `CF2A394076BD1A0DAC8040F2075BBC025C035102B8E8BD3F7CE23349C08A9CBA`,
passes offline installation and schedule validation. Its metric, thresholds
and stop rules match Attempt 1 exactly. It remains **NOT-RUN** pending hosted
qualification. A fresh 01:55 UTC status-only check reidentified all three
ESP8266 devices at their original profiles, radio-off. COM28 was left
unopened. The experiment remains **NOT-RUN scientifically**: there is no
capture or source-state result, and no claim about RF calibration, sample rate,
exact overlap or generic I/Q follows.

See the [batch record](../research/rawburst019-ready-go-20261201.md),
[installation](../evidence/physical/rawburst-0.1.9-ready-go-20261201/installation.json),
[failed run](../evidence/physical/rawburst-0.1.9-ready-go-20261201/run/run-order.json),
[restoration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/restoration.json),
and [post-restoration preflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preflight-init-fix-20261201T0154Z/collection.json).

## RAW32 0.1.9 source-state screen — Attempt 2 host receipt failure — 2026-12-01

The qualified Attempt 2 install wrote the exact 287,216-byte image to A/C and
passed full image readback. The runner performed one scheduled C/B1
bounded-active capture (2,048 words); that capture's local integrity gates
passed, and its paired source-off capture had not yet begun. Board B emitted
one explicit 30 ms event. Its gate query, host-estimated admission margin,
stop acknowledgement and shutdown status passed. The capture's radio-off,
CRC, exact-count, guard/outside and unwritten/overrun checks passed.

The runner then stopped with
`RAW32 0.1.9 device identity omits its READY/GO lease capability`. The shared
serializer omitted two capabilities that the receiver's INFO had advertised:
`raw32_prepare_go=true` and `raw32_ready_lease_ms=1500`. The immutable
[run-order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/run/run-order.json)
is **FAIL** (0/16 accepted schedule rows); the registered pair metric is
**NOT-ANALYZED**. The individual capture's acquisition gates passed, but this
does not qualify the matched-pair screen or support a source-associated
conclusion. No calibrated RF or sample-rate claim follows.

The [restoration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/restoration.json)
records exact A/C original-image write and full readback PASS, restored-profile
PASS and all-board safe-off PASS, while conservatively labeling the incomplete
transaction **RESTORED-UNVERIFIED**. Separate [status-only postflight
receipts](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/postflight/)
reidentified A/0.1.3, B/TX 0.1.18 and C/0.1.5, all radio-off. The missing
receipt fields are now copied from the pre-capture INFO snapshot, and a
synthetic end-to-end test verifies strict 0.1.9 replay. Attempt 3 is separately
preregistered; it retains the same schedule, metric, thresholds and stop rules
under new source and preflight hashes. See the [batch report](../research/rawburst019-ready-go-20261201.md).
### Corrected parser and replacement plan — 2026-11-30 22:50 UTC

Commit `0b6629a` keeps the 0.1.7 `<80,000`-cycle bound while accepting the
0.1.8 command-to-capture counter as positive uint32 diagnostic data. The local
suite passes 663 tests; both hosted workflows pass. The replacement plan
[`preregistration-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json)
is **NOT-RUN**, SHA-256 `073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`;
its 32-row schedule and implementation/artifact/map/preflight hashes validate
without hardware. Commit and qualify the plan, then reidentify A/B/C immediately
before any installation.

## RAW32 0.1.9 Attempt 3 — active capture retained; runner stopped — 2026-12-01

Attempt 3's exact target image installed and read back on A/C. Its first
scheduled C/B1 bounded-active capture passed strict RAW32 replay, exact 2,048
sample count, CRC/SHA, prefill and READY/GO token/lease checks, zero guard and
outside writes, firmware overrun/unwritten gates, receiver radio-off, Board B
gate/admission checks, and normal source stop/shutdown. Board B was explicitly
started for one 30 ms channel-1 / nominal 2412 MHz event.

The runner stopped after that capture because its OR-of-failures predicate
treated the expected active-record marker `source_off_control=false` as an
error. The run-order is **FAIL**, 0/16 rows accepted, no completed pair, and
the fixed paired analysis is **NOT-ANALYZED**. The runner now validates the
marker against each scheduled condition, with active and source-off regression
coverage. See the immutable [Attempt 3 result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md)
and [run order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/run-order.json).

The preserved payload strictly replays to one constant decoded lower-20
complex code over the finite record. Its [descriptive spectrum](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.spectrum.json)
has zero mean-removed windowed AC bins/RMS and a separate DC mean of
`−0.5 + 0.5j` normalized, uncalibrated code units. It is one active-condition
observation and cannot explain why the codes are constant, establish RF
absence, or show a source effect. The strict-replay analyzer's transform,
output fields and limits are documented in [RAW32 spectrum explorer](raw32-spectrum.md).

The [restoration receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/restoration.json)
is **RESTORED-UNVERIFIED** for incomplete acquisition. Exact A/0.1.3 and
C/0.1.5 app-image readbacks/profile checks and the final A/B/C radio-off checks
passed. COM28 stayed unopened and no S3/Pico/ESP8285 endpoint was operated.
Any follow-up schedule uses its own preregistration bound to the corrected
runner and fresh status-only preflight; Attempt 3's files remain immutable.

## Board C acquisition-content diagnostic — preregistration correction — 2026-12-01

The next candidate is an eight-record within-Board-C diagnostic, chosen after
review of retained data. Attempt 2's 0.1.9 centered active capture contained
164 distinct signed A/B pairs, normalized mean-removed RMS 0.07430 and
lag-one coherence 0.99480; Attempt 3's centered active capture was constant
with zero AC RMS. Earlier 0.1.8 centered active captures were nonconstant.
Different firmware/clock conditions keep this a reproducibility question, not
a cause attribution. A separate +12 requested RX offset is retained as an
exploratory secondary condition while Board B stays at requested TX offset 0.
It is not a validated positive control: the earlier Board A / rawburst 0.1.3
RX-offset screen reported zero active slope at requested RX +12. That older
result does not predict Board C / 0.1.9, but it rules out presuming a positive
response. Requested PLL units and sample-rate scale remain uncalibrated.

The fixed seeded order contains two adjacent active/off pairs at each offset,
one active-first and one off-first per offset. Board B may produce at most four
explicit 30 ms channel-1 windows. The predeclared analysis reports signed A/B
pair diversity, normalized complex mean, mean-removed RMS, lag-one coherence
and phase slope. Its +12 active-record consistency screen is reported
descriptively and does not gate either offset's paired result or the centered
result. At each offset, the paired active/off RMS screen requires two valid
controls and both ratios >=3; if that offset's source-off controls are below
the registered RMS floor, that offset is **INCONCLUSIVE** while the other
offset retains its own outcome. These small-sample rules are diagnostic
screens, not significance thresholds, RF detection or calibrated amplitude
claims.

The first preflight-bound candidate was replaced before commit, installation
or source events because it treated +12 as a required positive control. Its
unchanged **NOT-RUN** plan is retained at
[`attempt-01/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-01/preregistration.json),
SHA-256 `E7B138FE616ACDCFADE959A00F8CE47EA75F9FCBD43CB4C5BC092E64570EE269`.
Replacement **NOT-RUN** plan:
[`attempt-02/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-02/preregistration.json),
SHA-256 `C1F235805B440E6499DD72C989548F335E5A10E9FBDEA205C5DA46E15F13BCF2`.
That plan was superseded before commit after a regression exposed that its
top-level disposition let an inconclusive +12 control floor mask a centered
pair-screen PASS. Final **NOT-RUN** plan:
[`attempt-03/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
It assigns each requested offset its own result. Both plans bind the same
status-only A/B/C collection at
[`03:46 UTC`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/preflight-20261201T034606Z/collection.json),
which passed identity/profile and all-radio-off checks, recorded COM28 as
unassigned/unopened, and used no capture or RF stimulus. Hosted qualification
of the implementation and replacement plan is still required before install.

The preceding candidate wording records its pre-run state and is superseded by
the completed closeout below. The code is implemented in the [preregistration,
install, runner, analyzer, recovery and independent verification tools](../specimens/rawburst019/README.md).

## RAW32 0.1.9 Board C acquisition diagnostic — completed 2026-12-01

The final preregistration was attempt-03 at
[`rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
Its immutable `NOT-RUN` field records its pre-execution state; the physical
run and derived analysis are recorded separately. The experiment held Board C
on RAW32 0.1.9 / 80 MHz / 115200 baud / 2,048 samples and Board B on TX 0.1.18
at requested TX offset 0. It collected two adjacent bounded-active/source-off
pairs at RX offsets 0 and +12, counterbalancing pair order and limiting the
source to four acknowledged 30 ms channel-1 windows.

**Acquisition integrity: PASS.** The
[run-order receipt](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json),
SHA-256 `4E1FBEAB9AF9BCC28CC00A1632F65CA38F8F80438005DE21A156281B1F412AC1`,
contains all eight planned captures. Each payload passed exact 2,048-sample,
CRC/SHA, guard/outside, unwritten/overrun and receiver radio-off checks. Wrong
nonce, expired lease and duplicate-consumed-token rejection probes passed
without a valid GO for the negative probes.

**Commanded source-state screen: PASS at both requested offsets.** The
[primary analysis](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json),
SHA-256 `79E8411C0C3EB2B9823F9B1B1185073D2B28725EFAF7362F186389BCFFD1A111`,
reports active/off mean-removed RMS ratios `8.1108` and `52.6146` at centered
RX offset 0, and `102.7373` and `152.0727` at exploratory +12. All source-off
RMS controls exceeded the preregistered `0.001` code-unit floor. The two
centered active RMS values (`0.03927` and `0.19194`) differ substantially, so
this two-pair screen does not establish stable amplitude or replication. The
+12 active-content consistency screen passed descriptively; +12 is not a
validated positive control and does not gate the centered result.

**Source-state checks: PASS; calibrated RF attribution: NOT ESTABLISHED.** The
Board B gate readbacks, host-estimated GO-admission margins, stop acknowledgments
and shutdown checks passed for all four commanded events. Firmware receipts
do not provide a shared RF/sample clock or an independent measurement of RF
output or exact RF/capture overlap. Source-off status checks characterize the
source firmware; ambient RF was not characterized. The result is therefore a
commanded-source-state code-domain response screen, not calibrated RF
detection, carrier offset, output power, sample rate, sensitivity or generic
complex-I/Q validation.

The independent standard-library
[verification receipt](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json)
passes the full chain: it rehashes the pinned implementation and build
artifacts, checks A/B/C port and USB identities plus receiver/source profiles,
confines capture files to the run directory, validates all eight payload and
sidecar chains, recomputes lower-20 signed A/B metrics and the registered pair
screens, and compares analysis summaries. Maximum absolute difference from
the primary per-capture metrics was `0.0`. A post-run audit found that the
first verifier draft accepted exponent overflow such as `1e999`; the final
parser rejects non-finite values and requires integer admission margins at the
fixed 10,000 us floor. The recorded run used finite integer margins and its
result did not change. The verifier does not add an RF interpretation.

Board C restoration passed exact 284,288-byte app-image readback to
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF` and
restored 0.1.5 / 160 MHz / 460800 baud. The
[restoration receipt](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json),
SHA-256 `D2B2EBA342BBD171C6CE9E4323658C55272D78E80808C4C0A1B63580F4447F78`,
and final A/B/C status checks verify all radios off. This is an app-image
restore, not a full-flash restore. No S3, Pico/ESP8285 or unassigned endpoint
was operated. Keep this attempt's plan and outputs immutable; a replication
must use a new preregistration and new output directory.

## Matched Board A/C centered replication — v2 implementation, 2026-12-01

This follow-up addresses the remaining receiver-reproducibility gap: the
completed centered 0.1.9 screen above used only Board C. Historical 0.1.8
active/off ratios are post-hoc because their registered upper-bit prefill gate
failed; the earlier A/C phase-slope experiment used different firmware and
settings and was inconclusive. Neither is treated as confirmation for this
protocol.

The v2 tools and tests implement an eight-capture centered-only screen.
Boards A and C use the same RAW32 0.1.9 / 80 MHz / 115200 image; Board B stays
on TX 0.1.18 at requested offset 0. Each receiver gets two adjacent
source-off/active pairs, one active-first and one off-first, in fixed A-P1,
C-P1, C-P2, A-P2 order. The run allows at most four commanded 30 ms channel-1
gate pulses. The firmware separately reports a 100 ms ESP8266 SDK timer
callback as a software gate-off fallback. The callback is not a hardware-timed
guarantee or an RF-duration measurement; both values are frozen in the plan and
required in the start receipt. Each receiver passes only if both source-off
controls exceed 0.001 mean-removed RMS and both active/off ratios reach 3.0. A
low control floor makes that pair inconclusive; cross-board PASS requires both
receivers to pass independently.

The primary analysis and independent verifier keep acquisition integrity,
source-state validation and code-domain contrast separate. The verifier
independently decodes signed lower-20 fields and replays payload CRC,
prefill/token/lease, buffer guard and source stop checks. A methods review
found that a receipt-write failure could skip final safe-off. The v2 install
and run tools now issue safe-off before their terminal checkpoint; restoration
continues exact A/C image writes and final A/B/C safe-off after checkpoint
write failures, while marking evidence persistence failure as **FAIL**.

At 06:09 UTC the v2 plan is **NOT-FROZEN / NOT-RUN**. The latest recorded
physical state is still the prior 04:46 closeout: A/0.1.3, B/TX 0.1.18 and
C/0.1.5, all radio-off after C's exact app-image restore. No fresh v2 preflight,
flash, capture or source event has occurred. The initial implementation commit
[`4863a40`](https://github.com/techrote/SDR8266/commit/4863a408cb0ab8cc7e206d43bcd91a8516f30b6f)
passed its hosted checks. After a safety review corrected the duration schema,
39 focused v2 tests, all 780 repository tests in 64.379 s, compileall and
selected CLI help pass locally; correction commit `62ed21c` awaits
push/hosted qualification. These are host results, not
physical qualification. Fresh status-only A/B/C receipts, a separately
committed/hosted plan, exact A/C restoration and final all-board radio-off
verification remain required before interpreting the screen. The [specimen
workflow](../specimens/rawburst019/README.md) contains commands and the
storage-failure recovery path.

## Matched Board A/C v2 — fresh preflight and frozen plan — 2026-12-01

The corrected v2 source is based on `65c329f`, whose 12 PR #16 hosted check
rows passed. After fingerprint matching the current CH340 inventory, the
status-only collection positively identifies Board A at COM21, Board B at
COM24, Board C at COM12, and leaves COM28 unassigned and unopened. All three
expected profiles passed and the preflight ended with all radios off. No
capture or RF stimulus occurred.

The fresh [preflight collection](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json)
was created at 06:18:13 UTC and has SHA-256
`A0F0EC92CB996AFE1D87397D4A716444D657763EB3BCCEEA08A481E5430BD284`. The
fixed eight-capture [preregistration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json)
was created at 06:24:15 UTC, validates against the preflight and has SHA-256
`DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C`. It
remains **NOT-RUN**. The plan caps the campaign at four operator-commanded
30 ms gate pulses and separately checks the firmware's 100 ms SDK timer
callback deadline; that callback is a software fallback, not a hardware-timed
duration guarantee or RF measurement.

During plan validation, the preregistration first rejected the target build
receipt because it records the full repository-relative image path instead of
only the basename. After fixing that comparison, validation exposed a second
issue: the preflight age was sampled immediately before the plan creation
timestamp, so recomputation differed by 34 ms. The image check now accepts
only the exact relative path or basename, and preregistration freezes one
timestamp for both freshness and plan metadata. Regression tests cover both
cases. These plan/source corrections must be committed, pushed and hosted
qualified before any install or source operation.

## Matched Board A/C RAW32 v2 — completed 2026-12-01 06:39 UTC

This section supersedes the 06:24 v2 pre-run status above. The frozen plan
(`DC6E0579…F7B12C`) completed eight captures in the fixed A-P1, C-P1, C-P2,
A-P2 order. A/C ran RAW32 0.1.9 / 80 MHz / 115200; Board B remained TX 0.1.18.
At most four bounded 30 ms channel-1 source pulses were acknowledged. Every
payload and sidecar passed count, payload SHA/CRC, full prefill/readback and
token checks, guard/outside/unwritten/overrun checks and receiver radio-off
readback. The wrong-nonce, expired-lease and duplicate-token probes failed
closed with radio off. Source gate, GO-admission and normal stop receipts
passed for all four active rows. These checks establish acquisition and
firmware control integrity, not independent RF output or duration.

The preregistered per-pair code-domain gate is **FAIL**. Active/off mean-removed
RMS ratios were A-P1 3.67523 (**PASS**), C-P1 21.15882 (**PASS**), C-P2 0.0
(**FAIL**) and A-P2 104.89826 (**PASS**). Board A passes both pairs; Board C
fails because C-P2's active record is constant after mean removal (RMS 0) while
the paired source-off record has RMS 0.00478317. Analysis execution and all
acquisition/source-state gates are **PASS**; no threshold or result was changed
after observing the data. The separate [four-window persistence receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/persistence-analysis.json)
confirms that active capture 5 is constant across all four 512-sample windows,
while its paired source-off capture varies in every window. It is descriptive
only and leaves the registered **FAIL** unchanged.

The corrected independent standard-library replay is **PASS**, binds all
payloads and sidecars and reproduces every primary capture metric exactly
(maximum difference 0.0). Its first runs uncovered verifier schema assumptions:
optional A/C profile `board_alias`, omitted Board B host baud, run-order versus
boot-local RAW32 sequence, and allowed source-off query metadata. The exact
errors and corrected verifier hash are recorded in the
[batch report](../research/rawburst019-acqdiag-v2-20261201.md). The plan and
raw captures were not changed.

Exact A 0.1.3 and C 0.1.5 application images were read back after the run; all
three ESP8266 boards then verified radio-off. Final profiles are A/0.1.3 /
80 MHz / 115200, B/TX 0.1.18 stopped, and C/0.1.5 / 160 MHz / 460800. This is
an application-image restoration, not a full-flash restore. The complete
[run order](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/run-order.json),
[analysis](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/analysis.json),
[independent verification](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/independent-verification.json)
and [restoration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/restoration.json)
are retained. No S3 or Pico/ESP8285 device was accessed. This result does not
calibrate the 40 MS/s assumption, RF frequency/power, sample semantics or
capture/source overlap and does not establish ambient-RF absence.

## Board C receiver serial-session crossover — completed 2026-12-01

This follow-up tested whether reopening the receiver connection between
captures was associated with the earlier intermittent constant lower-20 RAW32
records. The fixed plan used Board C RAW32 0.1.9 / 80 MHz / 115200 and Board B
TX 0.1.18 on channel 1. It scheduled two adjacent active/off pairs per mode,
balanced active-first/off-first order, and allowed four commanded 30 ms source
events. The full method, source/code results, correction trail and next
candidate are in the [crossover research note](../research/rawburst019-bootmode-crossover-20261201.md).

All eight finite records passed count, hash/CRC, READY/GO, prefill, guard,
overrun and receiver off checks. Four bounded active events passed gate,
admission, normal stop and source-off verification. The boot/session
manipulation passed: fresh opens returned protocol sequence 1 in four distinct
sessions; one persistent open produced sequences 1 through 4. This does not
prove a particular USB DTR reset edge.

The preregistered normalized complex mean-magnitude comparison passed in all
four pairs. Active/source-off magnitudes were 0.557181/0.006354,
0.561824/0.006313, 0.705707/0.006253 and 0.574322/0.006703. No exact constant
records recurred (0/4 in each mode). Persistent pair 1 active still had only 8
unique lower-20 words with a 1,300-word identical run, so the earlier flatness
observation was not reproduced exactly. Counts were prespecified as
descriptive with no significance test; the effect of connection mode remains
**INCONCLUSIVE**.

The plan-pinned verifier and analyzer were left untouched after they exposed
path/count/schema and pair-order metadata defects. The supplemental verification
and analysis receipts record their source hashes and exact original errors.
No capture, threshold or physical receipt was changed. Independent integrity,
source-state validation, analysis execution and restoration pass. Board C's
exact 0.1.5 app image was read back, and A/B/C ended radio-off. This does not
calibrate RF output, ambient RF, exact RF/capture overlap or sample rate.

## TX 0.1.21 source-state RAW32 screen — completed 2026-12-01 11:37–11:42 UTC

Board B TX 0.1.21 and Board C RAWBURST 0.1.9 completed the frozen 18-row
source-off / ARM-only gate-off / bounded-active screen. All 18 captures passed
acquisition integrity after a post-run arithmetic correction, all 18 source
control gates passed, the runner completed without retry, and restoration
readback plus final A/B/C radio-off checks passed. The fixed `q=0.16` detector
passes after the explicit correction: six rows per condition satisfy the
predeclared rule. Source-off q is 0.006902–0.008635, ARM-only gate-off q is
0.006461–0.008593, and bounded-active q is 0.553295–0.669033.

The first analysis is preserved unchanged and remains **INCONCLUSIVE** at the
sample-domain gate because complex64 magnitude squaring differed from the
independent standard-library RAW32 calculation by at most `1.3039536e-8`,
causing the analyzer's q consistency check to reject all rows. The correction
promotes I/Q to float64 before squaring; it does not change q, the threshold,
schedule, source controls or captures. The versioned reanalysis verifies the
exact frozen plan with only this one post-run source hash correction. See the
[dated report](../research/tx021-source-state-results-20261201.md),
[frozen plan](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json),
[corrected analysis](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json),
[preserved initial analysis](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis-initial-float32-precision-failure.json),
[run order](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/run-order.json),
and [restoration](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/restoration.json).

ARM-only remains a PHY-prepared gate-off control, not a verified RF-off sham.
This one-session code-domain result is not a calibrated RF, carrier, spectrum,
sample-rate, ambient-RF or generic complex-I/Q result. Board B returned to TX
0.1.18, Board C to RAWBURST 0.1.5, Board A was not rewritten, and all three
boards ended radio-off.

## BANK32-0.1.1 row-timed pulse-envelope receiver — target build / NOT-RUN

BANK32-0.1.1 records a receiver-local `micros()` start and capture-end time for
each of 32 rows in a finite 2,048-word RAW32 bank. Each row contains 64 packed
words; the planned experiment schedules rows from 1 ms after BANKSTART at
3 ms intervals. The added 640-byte metadata layout is validated by host
decoding, CRC/hash checks and the static SRAM-map gate. The target has not been
flashed or physically run.

The selected four-pulse screen uses complete firmware capture transactions for
software-clock association. It does not claim that these intervals equal the
PHY sample aperture. Binary pre/post SYNC maps each board's CPU `micros()` to
host monotonic time, with empirical envelope limits and the affine-map caveat
specified in the [frozen-method design note](../research/raw32-rowtimed-pulse-envelope-20261201.md).
No sample rate, RF edge or absolute RF quantity is calibrated by these times.

## BANK32-0.1.2 matched A/C long-code source pilot — completed / scientific FAIL / restored — 2026-12-02

The frozen 24-bank run compared receiver Board A and Board C against the same
Board B fixed 31-chip, 100 ms-per-chip source. Each receiver had four active,
four source-off and four ARM-only banks. All capture payloads, metadata,
schedule records and source-state files passed integrity checks. The source
runner recorded eight bounded starts with normal profile completion and source
off checks; the run used the full 24.8 s aggregate commanded-duration cap. That
ledger value is not an independent RF gate-time measurement.

The fixed sample-domain gate remains **FAIL**. Zero-lag Pearson scoring uses
rows 0–30 against the frozen code, excludes row 31, performs no alignment
search and keeps `|r| >= 0.80`. A passes all four active scores (`0.907–0.937`)
and all eight controls remain below threshold. C passes none of its four active
scores (`0.222–0.610`); its eight controls also remain below threshold. The
run's acquisition-integrity, source-event eligibility, exact A/B/C original
image restoration/readback and final radio-off gates pass. The independent
score replay reproduces all 24 fixed scores. The original V1 replay failure is
preserved: its schema requires per-capture 32-row q arrays absent from the
production analysis. V2 independently replays the raw data and score
classifications while keeping its verifier PASS distinct from the campaign
FAIL.

A separate post-hoc descriptive analysis reports mean normalized q magnitude
of about `0.593` on code-1 rows and `0.364` on code-0 rows for A; C reports
`0.641` and `0.569`. This is about 47.5% versus 11.8% normalized active
contrast. A fixed −2..+2 row-lag diagnostic does not raise any C active score
to 0.80. The q feature is a normalized statistic from signed-10 packed lanes,
not a calibrated RF magnitude or power. C's active captures have elevated q
magnitude relative to its controls, but weaker code-level contrast under this
feature; this does not turn the frozen source-association gate into a pass. The result
does not establish why: receiver board response, unrecorded physical position
or multipath, and RF-time/relative-clock behavior remain hypotheses. The data
do not establish a shared sample clock, RF timing or generic complex-I/Q
recovery.

A second independent, hash-bound descriptive replay counts values `-256` and
`+255` after applying the pinned upstream signed-10 lane decoder to rows 0–30;
row 31 remains excluded. These are signed-9-range boundary values under that
convention, not signed-10 extrema. For active code-0 rows, Board A has 0/3,840
boundary-code samples while Board C has 3,758/3,840 (97.86%); code-1 rows are
4,096/4,096 for each board. Every one of the 16 controls has zero boundary-code
samples. The original V1 [receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive.json)
is preserved; its wording is superseded by the hash-bound [V2 receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive-v2.json),
SHA-256 `E9CEBA38CFBD52EE87D19A347B931ABCC2E7AB7CED50902EA3D7C87478BF78A`.
The analyzer and tests are [here](../tools/analyze_raw32_longcode_endpoint_occupancy.py)
and [here](../tests/test_analyze_raw32_longcode_endpoint_occupancy.py). Local
RAWBURST copies each captured word unchanged; the decoder is an implementation
convention, not an Espressif format specification. The boundary-code pattern's
cause is unresolved: sign extension, a clamp or another transformation remain
possible. It does not establish ADC provenance, analog clipping/saturation,
headroom, or RF level and does not alter the fixed-score **FAIL**. See the
[word-representation audit](../research/raw32-word-representation-audit-20261202.md)
for source boundaries and a bounded gain-step discriminator.

## BANK32 gain-step selector smoke — PASS / restored — 2026-12-02

The source-off `BANK32-GAIN-0.1.0` selector smoke ran after exact-head CI and a
fresh identity-bound A/B/C preflight. A was positively identified as RAWBURST
0.1.3 on COM21, B as stopped TX 0.1.18 on COM24, and C as RAWBURST 0.1.5 on
COM12. A's initial application readback matched the exact 0.1.3 restore image.
Only A was flashed. Explicit INIT and final INFO readbacks passed for profiles
0, 1 and 2: `gain_pbus_b2_a1=454`, `gain_pbus_b3_a1=0`, and
`gain_pbus_b3_a2=6/14/22`; `gain_layout=50462976` was constant. Receiver OFF
was acknowledged after each profile.

The run started no capture, issued no TX ARM/START, and applied no RF stimulus.
Board A was restored and its exact 0.1.3 application image was read back;
final software-reported source/receiver OFF checks passed on A/B/C. The
[preflight](../evidence/physical/raw32-gain-step-selector-smoke-20261202/preflight-20261202T151820Z/collection.json),
[smoke receipt](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/selector-smoke.json),
[restoration receipt](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/restoration.json),
and [hash manifest](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/batch-manifest.json)
preserve the batch. This PASS demonstrates firmware selector and PBUS/layout
readback only; it does not demonstrate a change in sample codes, calibrated
gain, or independently measured RF output.

## BANK32 relative gain-step candidate — target build PASS / 36-bank physical NOT-RUN — 2026-12-02

The isolated BANK32-GAIN-0.1.0 target adds explicit readback-verified receiver
profiles 0, 1 and 2 while keeping the default profile fixed at 0 and startup
radio-off. The 292,224-byte image and linked SRAM map pass their local build
gates; its source-off profile selector runtime smoke is recorded above. The
36-bank capture comparison has not run.

The proposed physical screen uses Board A as the fixed receiver and Board B as
the bounded source, with four randomized blocks of the 3 × (source-off,
ARM-only, bounded-active) design. It asks whether code support crosses the
signed-9 interval and whether the same gain passes the unchanged fixed
source-association score. A clean gain-0 baseline and all 24 source-off/ARM-only
controls are required for endpoint expansion. This is not a calibrated gain or
RF-level test and does not identify ADC/clipping semantics. The full
[method and stop rules](../research/raw32-gain-step-method-20261202.md) link the
preregistration, runner, analyzer, verifier, build receipts and current
physical-state record. Geometry and a post-CI fresh A/B/C preflight remain
preconditions; no plan or capture is frozen.

The [frozen plan, run and raw captures, production analysis, V1/V2 replays,
diagnostics, and restoration](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/)
preserve the complete batch. The correction for the first setup failure is in
commit `6c82e40`; the immutable 09:30 setup-failure receipt remains separate.
After the operator reconnected the boards, fresh 10:18, 10:57, 11:36 and
[12:28 UTC post-CI identity/off preflights](../evidence/physical/raw32-longcode-crossover-20261202/preflight-postci-20261202T122848Z/collection.json)
passed for A/COM21, B/COM24 and C/COM12. A is RAWBURST 0.1.3, B is stopped TX
0.1.18, and C is RAWBURST 0.1.5; all are centered and software-reported
radio-off. The extra CH340 at COM28 was unmatched and not opened. The first
post-CI host wrapper failed before PnP enumeration because of Python module
shadowing; the [attempt receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-attempts/preflight-python-path-shadow-20261202T1228Z.json)
records that no port was opened. COM16/COM27 S3 interfaces were not opened;
the Pico was not used.

The next candidate is a counterbalanced A/C receiver-by-position crossover
with Board B held fixed. It will preserve the original fixed score as an
unchanged reference and report active normalized q contrast and endpoint
occupancy descriptively by board-position cell. A deterministic eight-block,
48-bank schedule and radio-off-bound position confirmation gate now pass 10
focused tests; the current tool is explicitly a schedule preview, not a
physical runner or plan. Capture, installation, restoration and final safe-off
integration still need implementation and hosted qualification. Position
labels, operator move confirmations and balanced repeat count must be frozen
before collection. No crossover has been preregistered or executed.

## RAWBURST 0.1.9 snapshot smoke attempt 1 — FAIL / no target action — 2026-12-02

The exact-head candidate passed all eight push/PR workflows on
`7108bc7367d98cfafa37230aa6b20e8f0dfe3b2d`; the full local suite passed 1,545
tests. The fresh 21:58 UTC status/off preflight identified A/COM21 as RAWBURST
0.1.3, B/COM12 as stopped TX 0.1.18, and C/COM24 as RAWBURST 0.1.5. All
three were centered and radio-off.

The [attempt receipt](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2202Z/run-receipt.json)
records **FAIL before Board A application readback, flash, capture or source
start**. RAWBURST 0.1.3 does not advertise `serial_baud`, but the host runner
incorrectly required that field in its profile gate and refused to send its
OFF command. Its final all-board off gate therefore did not pass. The separate
[22:02:04 recovery preflight](../evidence/physical/esp8266-ceiling-line-20261202/preflight-recovery-20261202T2202Z/collection.json)
used the established status-only path to verify A/B/C centered and radio-off.
The mismatch was a host compatibility bug; no RF event or receiver result was
obtained.

The local correction accepts an unreported baud only for Board A's known
0.1.3 profile when the host selects 115200 baud; reported mismatches and other
firmware profiles still fail closed. Commit `1ac1641` contains four regression
tests. The new clean-source build receipt records 37 focused tests, a passing
map and SHA-256
`282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795`; the
runner is repinned locally and passes its artifact gate. Commit the receipt and
pin, run exact-head hosted checks and a fresh status/off preflight before the
one actual bounded-source smoke. Do not retry after a source-start attempt.

## RAWBURST 0.1.9 controlled-source snapshot — PASS / restored — 2026-12-02

The corrected one-shot runner completed at 22:17:32 UTC after the 22:17:09
post-CI identity/status/off preflight. Board B/COM12 delivered one fixed
30 ms channel-1, nominal 2412 MHz `RAWBURST_WINDOW`; Board A/COM21 captured
1,024 opaque RAW32 words in one GO. Board C/COM24 stayed off. The runner
receipt records exactly one source-start sequence, one acknowledged start,
one capture GO, and a 386.4937 ms READY-to-GO interval against the fixed
500 ms ceiling.

Acquisition integrity **PASS** and snapshot stability **PASS at the recorded
read points** are separate gates. The 4,096-byte payload CRC32 is `5E24D678`
and SHA-256 is
`438F07CAC7530FB8C64094F076DAA4EC8B09F73181F6848105B36EC7BB12B932`;
the full 4,747-byte frame SHA-256 is
`6B496C002A1CB5BBD5F49621A6F0BAE20E3D933230185CACA051D68ED521FA60`.
An independent read-only byte audit matched the frame and saved payload and
recomputed CRC/SHA without interpreting payload words. The saved [audit
receipt](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2217Z/independent-byte-audit.json)
is reproducible using the [standard-library verifier](../tools/verify_rawburst019snapshot_bytes.py).
The pre-/post-off
prefix values and saved-copy CRCs, tail and guard checks matched at the
reported read points; transient changes that later revert remain untested.

The source gate passed and the firmware's fixed window completed naturally
with radio off, followed by passing shutdown checks. This does not prove exact
RF/sample overlap or independently measured output. Board A's exact prior
284,304-byte RAWBURST 0.1.3 image was restored and read back (SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`);
the runner final checks passed all three radios off and `restore_required` is
false. No ADC/IQ, sample-rate, carrier or RF-power claim follows.

The next implementation is an isolated fixed 10 ms / 100 ms post-radio-off
reread of the same prefix/tail/guard with timing receipts and unchanged
current integrity gates. The A/C 48-bank position crossover stays **NOT-RUN**
until rail and cable clearances, bearing/height references and repeatable
fixation are recorded. The operator-confirmed 31 cm antenna-centre spacing and
29 cm PCB edge gap are the station values; keep them as given and do not
estimate them from photos. All traces point the same way, boards face down and
Board B is at M, so L/R are 31 cm from B on opposite row bearings.

## Delayed-readout lifecycle v1 — historical pre-run checkpoint

The following build-only entry was current before the 2026-12-03 physical run;
its disposition is now recorded below.

The next receiver image is an isolated lifecycle successor, not yet a physical
result. It adds read-only prefix, unused-tail and guard scans at fixed 10 ms
and 100 ms offsets after `radioOff()` returns, recording point and per-scan
target-local `micros()` timing. Those offsets are not an independently
calibrated timebase. Existing acquisition and snapshot.1 checks remain unchanged and the
new lifecycle gate is separate. The 289,936-byte image hash is
`FC4B056965DC9D07BCA51F9159B51CC287377A8BB9121AF8A3140061D9DB9B81`; its
clean-input build receipt and SRAM-map hashes are linked in
[EVIDENCE](EVIDENCE.md#delayed-readout-lifecycle-successor--target-build--not-run--2026-12-02).
Seven focused synthetic tests pass; no device has been flashed.

The existing one-shot runner now exposes this target only through explicit
`--profile lifecycle`; `snapshot` remains its default. It validates the pinned
candidate artifacts, accepts only the strict extended trailer, records the
lifecycle gate separately, and supports profile-aware safe-off and restore-only
recovery. Runner and target lifecycle tests pass, as does the 1,569-test full
repository suite. Physical use remains **NOT-RUN** until push and exact-head
CI pass, followed by a fresh A/B/C status/off preflight. Then run only one
bounded source event, retain the payload as opaque RAW32 bytes, and report
acquisition, snapshot, lifecycle, source-control, restoration and final-off
gates separately.

## Delayed-readout lifecycle v1 physical run — timing FAIL / restored — 2026-12-03

At 01:26 UTC the runner made one Board B bounded source-window start and one
Board A 1,024-word RAW32 capture; neither operation was retried. Acquisition
integrity and snapshot.1 stability **PASS**. The independent byte audit passed
and confirmed all delayed prefix/tail/guard comparisons and CRCs with zero
mismatches, but the separate lifecycle timing gate **FAIL**.

| Point | Start | End | Prefix / tail / guard scan duration |
| --- | ---: | ---: | ---: |
| 10 ms | 15,405 µs (5,405 µs late) | 25,833 µs (15,833 µs from target) | 5,215 / 5,125 / 85 µs |
| 100 ms | 100,002 µs (2 µs late) | 110,428 µs (10,428 µs from target) | 5,211 / 5,133 / 81 µs |

The unchanged gates are 2,500 µs maximum start lateness, 10,000 µs maximum
duration from target and 5,000 µs maximum per scan. Prefix, tail and guard
values were intact; all four over-budget prefix/tail scans and both point
durations explain the lifecycle FAIL. The [run receipt, raw bytes and
independent audit](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/)
preserve the exact result.

Board A restoration/readback passed for the exact prior RAWBURST 0.1.3 image
(284,304 bytes, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`). Runner
final checks passed all three radios off. The fresh [01:47 UTC preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postaudit-20261203T0147Z/collection.json)
again confirmed L=A/COM21, M=B/COM12, R=C/COM24 and radio-off state. This is
not a source-association, RF calibration or sample-rate result.

## Delayed-readout lifecycle v2 — completed / physical PASS — 2026-12-03

An isolated v2 is under
[`specimens/rawburst019snapshot_lifecycle_v2`](../specimens/rawburst019snapshot_lifecycle_v2/).
It preserves the original limits and value checks, performs the 10 ms point
before baseline scans, and uses scan-entry memory fencing with inline CRC.
Eleven focused tests, the target build and linked map pass; image size is
290,256 bytes with SHA-256
`DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982`. Its
clean-source receipt SHA-256 is
`E54A5AE50A8235C15BD027BA5EC9E5069FE25C1CB617618D1A26DAE9CA2E35F0`; map
SHA-256 is `5456A786646ABC86727A3BB5D4E0A71D96B7C1E5DE14C4D46DBC0FB110EC477F`.
The earlier untracked-source receipt is superseded. Commit
`133402ef8bea2b6fd85aa0f5079146546c1b75d6` integrates it as the explicit
`lifecycle-v2` runner profile, with exact artifact/build pins, a profile-
specific host gate and restore-only binding. Snapshot remains the default;
lifecycle v1 is preserved. The focused runner suite passes 13/13 and the full
local suite passes 1,575 tests. All eight push/PR hosted workflows passed on
exact head `70db1698542843d0ff528a65de238950057a6941` before the physical run.

After the fresh 02:28 UTC identity/status/off preflight, one run used the pinned
v2 image, exactly one Board B fixed 30 ms channel-1 / nominal 2412 MHz source
window and one Board A 1,024-word RAW32 capture. No retry was attempted.
Acquisition integrity, snapshot stability, source-control shutdown, and
independent byte/lifecycle replay **PASS**. The lifecycle gate **PASS** under
the unchanged v1 limits:

| Point | Start / lateness | End / duration from target | Prefix / tail / guard scan duration |
| --- | ---: | ---: | ---: |
| 10 ms | 10,006 µs / 6 µs | 11,719 µs / 1,719 µs | 838 / 829 / 39 µs |
| 100 ms | 100,002 µs / 2 µs | 101,633 µs / 1,633 µs | 820 / 794 / 13 µs |

Every prefix, unused-tail and guard comparison had zero mismatches and matching
CRC. The [run directory](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-v2-20261203T0229Z/)
contains the receipt, raw frame, opaque payload, READY line and independent
byte/lifecycle audit. Payload length is 4,096 bytes, CRC32 `02CEDA5E`, SHA-256
`7A06309BA7311F40D9249C8D849C8CB5F6DD9496F71192573FC739013ADB9C9E`; frame
SHA-256 is `5E78998CE2DD23BADA78A4A809593BBDF9CF41ADB0F14B7CEB2C5D951C2A9D16`.
No payload words were unpacked.

Board A was restored and read back to its exact prior 284,304-byte RAWBURST
0.1.3 image, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`;
`restore_required=false`. Runner final checks and the independent 02:31 UTC
post-run preflight passed radio-off for A, B and C. The one source-control PASS
reports one bounded source event, a live gate readback before GO and source
shutdown; it does not test causal source attribution or prove exact RF/sample
overlap. This run does not establish generic RAW32 sample semantics, calibrated
RF output or sample rate.
