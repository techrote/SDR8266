# Active continuation — SDR8266 — 2026-11-30

This is the current working record. The [dated handover](continuation-handover-20261130.md)
remains historical evidence; its ESP32-S3 PSRAM queue is superseded and out of
scope. The active physical scope is Boards A/B/C (three ESP8266 boards). The
Pico/ESP8285 remains read-only discovery unless its separate authorization is
extended. No S3 or hybrid device was opened in this batch.

## Objective and current batch

Continue the ESP8266 finite rawburst instrument with supported, bounded source
experiments; keep sample-domain results separate from calibrated RF claims.
The completed batch tested matched receiver phase-slope attribution and
source-off sham controls.

- Frozen plan: [preregistration](../evidence/physical/esp8266-matched-rx-replication-20261130/preregistration.json), committed at `14cee84` before any source pulse.
- Implementation: matched runner/analyzer, source-off receiver capture opt-in, input-hash and frozen-schedule checks; preparation commits `5af6439` and `006c12b`.
- Outcome: 56/56 acquisition-integrity checks PASS; 28/28 bounded TX start/gate/stop checks PASS; 28/28 source-off control markers PASS; matched phase-slope replication **INCONCLUSIVE**.
- Board C passed the active seven-offset gate (minimum coherence 0.99565, R² 0.98923). Board A failed (one active capture coherence 0, flattened group medians at TX 0/+3/+6, R² 0.92089). The sham phase estimates were mostly low-coherence; paired phase subtraction failed. Exploratory coherence contrasts and the post-hoc Board A −12…−3 branch remain non-gating.
- Absolute RF/sample-rate calibration: **NOT-RUN**. The supplied 40 MS/s is only a replay assumption.
- Complete [batch summary](../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json), [run order and CAP20 files](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/run-order.json), and [analysis](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/analysis.json).

## Current hardware ownership and state

| Alias | Last port locator | Firmware/profile | Last verified radio state |
|---|---|---|---|
| Board A | COM21 | rawburst 0.1.3, 80 MHz, 115200 baud | OFF, channel 0, RX offset 0; restored and independently checked |
| Board B | COM24 | fixed TX 0.1.18, 80 MHz | OFF; gate off and shutdown checks passing |
| Board C | COM12 | rawburst 0.1.5, 160 MHz, 460800 baud | OFF, channel 0, RX offset 0 |

Ports are transient locators. Re-enumerate and verify firmware identity before
any next operation. The three ESP32-S3 devices remain excluded. No unique chip
ID, private backup, or credentials are in the public receipts.

## Artifact and restoration identity

- Matched RX image: `dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin`, SHA-256 `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- TX source image: `dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin`, SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- Board A restore image: `dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin`, SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`.
- Installation/restoration receipts record esptool `--verify`; they do not claim a complete flash dump hash.
- Final [safe-off receipt](../evidence/physical/esp8266-matched-rx-replication-20261130/final-safe-off.json) passed for all three boards.

## Next executable action

The matched run suggests Board A's phase-slope estimator enters a near-DC
flattening region at the upper end of the requested TX sweep, while Board C
remains monotonic. The exact cause is not established because requested PLL
settings have no hardware readback and the RF sample rate is uncalibrated.

Build a small Board A RX-PLL bracket runner around a fixed Board B TX setting,
with paired source-off controls and optional Board C reference. Candidate
settings: receiver offsets +12, +9 and +6 units with Board B TX offset fixed at
0; interleave four source-on/off pairs per setting. Freeze the offset order,
repeat count, phase/coherence gates, abort behavior and restoration before any
new source pulse. Treat source-off phase estimates below the registered
coherence floor as invalid for numerical phase subtraction. Use the bracket to
test the near-DC hypothesis only; do not interpret its slope as calibrated
frequency. No new physical run has been performed or preregistered yet.
