# Active continuation — RECEIVER-INFERENCE-002

**As of 2026-12-03 · Offline only · PR #22 Draft/HOLD**

## Objective and active result

Determine why the owned ESP8266 E4 statistic stays active/off-associated when
the evening captures fail to recover their fixed message. The bounded
header-fitted affine-clock test is complete. On 18 source-pinned records, the
fixed and affine receivers both recover 0/9 active tails; the affine receiver
produces 0/9 CRC-valid matched-off candidates. The predeclared affine
timing-rescue criterion FAILS; the broader timing cause remains INCONCLUSIVE.
The earlier 9/9 active/off scalar RMS contrast is preserved and is not
information recovery.

A post-run review corrected the receipt's “additional recovery” calculation
from a net aggregate-count difference to a per-record exact-frame rescue
(header accepted, expected frame and CRC valid, with no exact baseline match).
The records and 0/9 result are unchanged; a synthetic equal-count loss/rescue
case now guards the decision logic. The frozen timing grid and threshold were
not changed.

## Ownership and physical state

This PR #22 batch performed no device, serial, firmware or RF operation. Board
ports, current firmware and radio states were not rechecked here; consult the
active ESP8266 physical continuation before any later physical work. The three
ESP32-S3 devices remain out of scope. The Pico/ESP8285 specimen was not used.

## Reproducibility identity

- Branch: `research/receiver-inference-002`; PR #22 remains Draft/HOLD on PR #21.
- Raw data and capture-sidecar revision: synthesis
  `c3bc9bcd3965abac5e473c1eeee44645ece54b03`.
- Frozen method: [E4-AFFINE-METHOD.md](E4-AFFINE-METHOD.md).
- Executable analysis: [e4_affine.mjs](e4_affine.mjs) and
  [e4_affine_replay.mjs](e4_affine_replay.mjs).
- Result: [e4-affine-receipt.json](e4-affine-receipt.json), with all 18 data
  and sidecar SHA/count identities, both manifest hashes, and canonical source
  hashes. The archive pins 18 records across nine active/off pairs and three
  separate evening strata.
- Pinned capture code explains the gain fields: startup INFO is recorded before
  RX PREPARE, while all 18 sidecars record the fixed profile and successful
  RF/VGA 0/0 readback before capture. This is programmed/read-back state, not
  calibrated analog gain.

## Remaining uncertainty and next executable action

The affine grid did not recover exact frames. Its fitted drift landed at ±0.5 symbol
for 5/9 active and 5/9 off records, and median training-correlation increase
was similar for active and off records; fitted drift is not a physical clock
measurement. The E4 scale and RF/sample timing remain uncalibrated. Firmware,
IQ-estimator-mode and transmitter strata differ across groups, so keep them
separate.

First run the final-head Windows/Linux PR workflow and verify the committed
receipt. Then, if continuing offline, test held-out repeat-shape consistency
after per-record offset/scale normalization, applying the identical bounded
alignment to matched-off and shuffled-profile controls. Freeze the alignment
grid before scoring and keep that result separate from the historical decoder
outcomes. No physical operation is currently part of that follow-up.
