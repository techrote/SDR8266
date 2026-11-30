# Cross-family IQS/source pilot — 2026-11-30

**Formal V3 source-attribution disposition: INCONCLUSIVE; Draft/HOLD.** The physical gates passed and the five bounded source events completed, but the preregistered host-time frame-window model is physically inconsistent for this capture. A positive source-associated response is therefore not established by V3. This is not evidence that no response exists.

## Specimens and bounded run

- **Receiver:** COM16 ESP32-S3, running the receive-only ESP-SDR adaptation. The 4.5 s stream used `RX IQS 4500 128 8 6`: nominal 125 kcomplex-samples/s, interleaved signed 8-bit I/Q, tuned to nominal 2412 MHz.
- **Source:** COM24 ESP8266EX, fixed `LOW_POWER_ISM_2412` firmware profile, nominal 2412 MHz, ASK code 63 and APWR code 32. The firmware reports that output power is not measured.
- **Protocol:** five randomized OFF/ON pairs, with exactly five 30 ms `RAWBURST_WINDOW` source starts. Each start received an active-gate readback, automatic stop checks, operator stop acknowledgement, and gate-off readback. No retry or additional pulse was sent.

The source-off 4.5 s gate passed first: 1,099 frames and 562,594 complex pairs, zero CRC/sequence/sample-index/gap/drop errors, zero device drops, and clean receiver teardown. The receive-only runner did not open COM24. In the source-on run, the concurrent IQS stream also passed: 1,099 frames, 562,591 complex pairs, zero stream errors or device drops. COM24 was independently read back radio-off and `TG 0 0 0 0` after the pilot.

COM16 was then restored by an application-only write at `0x10000` to the owner-held WiDAC image; esptool verification passed. Final read-only status reports COM16 radio uninitialized/off and COM24 radio/gate off. COM27 was not accessed.

## Timing audit and analysis disposition

The raw IQS stream itself passed framing, CRC, sequence, sample-index, and device-drop checks. The timing model used to assign complete frames to 30 ms condition windows did not pass a physical consistency check:

- Of the 1,098 adjacent frame-completion gaps, **818 are shorter than the 4.096 ms nominal sample span of a 512-pair frame**. The host can receive buffered frames in bursts; completion times therefore cannot be interpreted as a uniformly advancing sample clock.
- Under the registered host-completion-time model at its selected 12.288 ms lag, **6 of the 10 condition windows were assigned 8 full 512-pair frames**. Those frames span 32.768 ms, longer than the 30 ms window.
- Subtracting one common lag shifts every inferred frame interval by the same amount. It cannot remove overlap between adjacent inferred frame intervals or make a 32.768 ms set fit inside a 30 ms condition window.

The preregistered host-time window assignments and their inferential test are therefore invalid for source attribution. The preliminary calculation below is retained only as diagnostic arithmetic and must not be reported as a confirmatory or exploratory association result. A separate receive-only run on COM27 independently reproduced the transport-timing pattern: 815 of 1,098 gaps (74.23%) were shorter than a nominal frame, while the sample-index stream remained continuous. Neither run identifies whether USB buffering, Windows scheduling, or host parsing dominates.

### Invalid host-time diagnostic — not confirmatory

Using the physically inconsistent host-completion timing model, the preliminary calculation selected 12.288 ms and produced these pair deltas:

| Pair | OFF/ON order | Diagnostic change in median frame power |
|---:|---|---:|
| 1 | OFF → ON | +18.1663 dB |
| 2 | OFF → ON | +20.5710 dB |
| 3 | ON → OFF | +20.2163 dB |
| 4 | ON → OFF | +18.2451 dB |
| 5 | OFF → ON | +19.5060 dB |

The resulting mean was +19.3409 dB, median +19.5060 dB, with 5/5 positive pairs and a lag-adjusted arithmetic p-value of 0.10. Because overlapping sample intervals were assigned to condition windows, these numbers and that p-value are **invalid for the registered source-attribution decision**.

### Post-hoc sample-index sensitivities — non-confirmatory

Two distinct post-hoc origin mappings were independently calculated from the same continuous sample indices. They are both sensitivities only; their lag values are defined against different anchors and must not be mixed:

| Mapping | Selected offset and origin | Mean paired change | Median paired change | Positive pairs | Exact p |
|---|---|---:|---:|---:|---:|
| Median host-receipt residual minus offset | 32.768 ms; origin `554100178602900 ns` | +20.1754 dB | +20.5467 dB | 5/5 | 0.10 |
| IQS configuration-line receipt plus offset | 16.384 ms; origin `554100179877100 ns` | +20.2279 dB | +20.6716 dB | 5/5 | 0.10 |

Both use physically contiguous sample-index intervals, but both alignments and their search ranges were chosen after observing V3. The small difference between these calculated effects demonstrates that source-window assignment still depends on the chosen origin convention. Neither result repairs the failed registered host-time model or establishes a source-attribution lead. They are useful only for designing a new preregistered timing model.

## Earlier gates and limitations

V1 qualified its 2.5 s receive stream but aborted after ARM because the live schedule missed the cutoff; it wrote no TX START. V2's 5 s source-off stream had one terminal drop/gap and was not admitted to source-on testing. V3 shortened the stream to 4.5 s without changing the IQS rate, source settings, pair order, pulse duration, or analysis thresholds.

V3's one-shot run is complete. **No further source start is authorized under V3**; any additional TX experiment needs a fresh preregistration and its own admission gates.

The source profile values are firmware control settings, not dBm. There was no calibrated RF power meter, spectrum analyzer, external trigger, or independent RF-edge timestamp. The recorded effect is therefore a relative change in native IQS code power; it cannot establish absolute output, receiver sensitivity, spectral quality, regulatory compliance, or performance beyond this configuration and specimen pair.

## Reproducible records

- [V3 preregistration and post-run disposition](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v3.json)
- [Analysis-plan lock used for reduction](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v3-analysis-lock.json)
- [4.5 s source-off receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-4500ms/receiver-only/run-receipt.json) and [raw IQS](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-4500ms/receiver-only/com16-iqs.iqs)
- [Source-on pilot receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/run-receipt.json), [raw IQS](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/com16-iqs.iqs). The raw IQS SHA-256 is recorded in the analysis receipt.
- [Exact initial host-time arithmetic](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-initial-unreviewed.json) and permutation maxima — preserved as diagnostic-only input to the audit; its initial lead label was invalid because its host-time frame assignments overlap.
- [Timing audit and both post-hoc sample-index sensitivities](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json) — authoritative V3 disposition: INCONCLUSIVE.
- [Corrected canonical V3 analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3.json) and [guardrail implementation](../tools/analyze_cross_family_iqs_tx_pilot.py) — host-receipt-axis consistency is now a required decision check.
- [COM27 receive-only timing replication](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md) and [receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/com27-timing-receipt.json) — confirms the burst pattern on the second S3 specimen.
- [Per-frame power CSV](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/frame-power-v3.csv)
- [Final hardware status](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/final-hardware-status.json) and [COM16 WiDAC restore log](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/com16-owner-widac-restore.log)

Key hashes: source-off raw IQS `503E4B92D95C8141B4B51D7D4CC934926ABD5F7002F096A9FABBD2EFDC0351EE`; source-on raw IQS `3A40305702C627AD8F194431D941FF04DEC796E333759E5D149F9276EDEA12D2`; source-on run receipt `8310CC4A8225867429D62B4A647DE677D298ED9E48EECCF4B01A3B6A067047AF`.

## New V4 sample-index preregistration draft

The [V4 draft](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json) and [origin-grid rationale](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-rationale.md) use one sample-index timeline with a fixed first-frame origin grid. They explicitly do not use either post-hoc V3 sensitivity to select the grid. V4 is offline design work only, remains Draft/HOLD, and requires a new source-off integrity capture and full mock rehearsal before any further source-on run.

No merge is proposed. Keep Draft/HOLD for owner review; do not treat either numerical analysis as confirmation. Independent RF measurement remains necessary for calibrated transmission claims.
