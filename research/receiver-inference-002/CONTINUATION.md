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

The subsequent frozen randomized-matrix holdout finds repeatable normalized
payload-symbol shape: own-profile active correlation exceeds matched-off in
9/9 held-out folds and wrong-profile templates in 8/9. Own-template medians
for profiles 0/1/2 are 0.908/0.858/0.990. The same header search accepted 2/9
off fits; this is descriptive sample-index shape evidence, not new frame
recovery or a physical timing result.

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
- Frozen matrix method: [E4-REPEAT-SHAPE-METHOD.md](E4-REPEAT-SHAPE-METHOD.md).
- Matrix replay and result: [e4_repeat_shape_replay.mjs](e4_repeat_shape_replay.mjs),
  [repeat_shape.mjs](repeat_shape.mjs), and
  [e4-repeat-shape-receipt.json](e4-repeat-shape-receipt.json). The independent
  Python oracle verifies the input identities, header fits and all fold scores.
- Pinned capture code explains the gain fields: startup INFO is recorded before
  RX PREPARE, while all 18 sidecars record the fixed profile and successful
  RF/VGA 0/0 readback before capture. This is programmed/read-back state, not
  calibrated analog gain.

## Remaining uncertainty and next executable action

The affine grid did not recover exact frames. Its fitted drift landed at ±0.5
symbol for 5/9 active and 5/9 off records, and median training-correlation
increase was similar for active and off records; fitted drift is not a physical
clock measurement. The matrix shape result is only three blocks per profile and
belongs to that randomized capture series. The E4 scale and RF/sample timing
remain uncalibrated. Firmware, IQ-estimator-mode and transmitter strata differ
across the evening groups, so keep them separate.

At `90e4bd3f4026663864fd1a5aebad6f94f7b25e52`, final-head Windows/Linux receiver
replay and repository qualification PASS; the receiver workflow includes the
independent Python receipt check. Keep this branch offline. The next high-value
validation is a prospectively held-out, separately captured ESP8266 session
with randomized profiles and matched source-off controls, after the physical
continuation's identity, radio-off, position and cable-route preflight. Do not
reinterpret the current retrospective scores as that holdout.
