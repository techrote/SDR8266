# TX022 ceiling geometry transfer — completed 2026-12-03

## Question and frozen protocol

This one-shot replication asked whether the existing per-receiver `q=0.16`
RAW32 source-state rule reproduced in the user's recorded three-board ceiling
layout. It is a context transfer, not a test that a particular spacing, rail,
or cable caused the response.

The frozen plan contains 24 captures: 12 each on receiver A and C, with four
source-off, four PHY-prepared ARM-only, and four bounded-active captures per
receiver. Board B was the source. Each capture stored 2,048 RAW32 words; the
unchanged `q` metric is
`sqrt(mean((A/512)^2 + (B/512)^2))` over the complete record. The registered
gate requires every source-off and ARM-only row to be at or below 0.16 and
every bounded-active row to be above 0.16, separately for each receiver. The
ARM-only state verifies the TX gate is off; it is not a verified RF-off sham.

The source used TX 0.1.21 and made eight operator-started 30 ms channel-1
windows at nominal 2.412 GHz (240 ms total commanded active duration). The
sample-rate metadata is user-supplied 40 MS/s, not physically calibrated.
There were no retries or replacement rows; the runner stops at the first
failed row.

## Recorded station and identities

The measured layout is **31 cm antenna centre to antenna centre**, **29 cm
PCB edge gap**, with antenna traces facing the same direction and all three
boards facing down. The boards are mounted on artexed gypsum; the steel tube
curtain rail is about 20 cm below. The user unplugged and reconnected boards
left to right, assigning L=A, M=B, R=C. A fresh status-only preflight matched
those aliases to live profiles: A RAWBURST 0.1.3/80 MHz, B stopped TX
0.1.18/80 MHz, C RAWBURST 0.1.5/160 MHz. All three were radio-off.

The CH340 hashes identify host USB endpoint paths, not unique ESP8266 boards;
alias assignment also relies on the user's positional reconnect and live
firmware profiles. COM21/COM12/COM24 were the preflight locators only. COM28
was unmatched and remained unopened. No S3 or Pico/ESP8285 endpoint was opened.

The user-reported close, parallel lead supplying a couple of amps and the long
USB leads were held as found. Their paths, closest distances, lengths,
endpoints, and load/power details remain unknown. No cable or load change was
made during the run, and these observations do not support a causal cable
claim.

## Physical and numerical results

Execution completed **24/24** rows with no failed sequence and zero retries.
Installation, per-row source-control checks, acquisition integrity,
restoration, and final radio-off checks all passed. The independent verifier
recomputed SHA-256, CRC-32, and signed-10-bit `q` for all 24 payloads using
standard-library arithmetic; every payload and metric matched. Its source-state
and restoration checks reuse the pinned TX021 validators, while its RAW32
metric reference is independent.

| Receiver | Source-off q, n=4 | ARM-only q, n=4 | Bounded-active q, n=4 | Fixed gate |
|---|---:|---:|---:|---|
| A (left) | 0.00408–0.01014 | 0.00413–0.01949 | 0.50949–0.51390 | PASS |
| C (right) | 0.00710–0.00863 | 0.00726–0.00905 | 0.60040–0.60812 | PASS |

Each receiver independently passed acquisition integrity, source-state
validation, and the unchanged per-row threshold rule. The 12 matched A/C
condition classifications agreed 12/12 times; there were no classification
mismatches. The scientific disposition is **PASS** for transfer of the fixed
sample-domain commanded-source-state rule under this recorded setup.

The result does not measure radiated power, carrier accuracy, spectrum,
compliance, ambient RF, or exact RF/sample overlap. The normalized metric is
dimensionless code-domain energy from the signed 10-bit lanes; upper word bits
remain opaque. It is not calibrated RF amplitude or a generic complex-I/Q
interpretation. The 40 MS/s time scale remains uncalibrated. The experiment
did not vary board positions, rail, cables, or power-load state, so it makes
no causal claim about those conditions and does not complete the separate A/C
position crossover.

## Restoration

All boards on which target installation was attempted were restored with
exact application-image writes and readback; this was not a full-flash
restore. Board A returned to RAWBURST 0.1.3, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`; Board B
returned to TX 0.1.18, SHA-256
`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; Board C
returned to RAWBURST 0.1.5, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
The restoration receipt verified each full application-image readback and
fresh all-board radio-off state.

## Reproduction and evidence

The preregistration was frozen 52 seconds after the status-only
[A/B/C preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postci-20261203T0320Z/collection.json).
The geometry/cable setup receipt is
[`setup-observation.json`](../evidence/physical/tx022-geometry-transfer-20261203/setup-observation.json),
SHA-256 `1EB58CE49A38AEB469F56C2079A3FC1B7F441C1A2A7A3C28C7BF6711355935D9`.
The frozen plan is
[`preregistration.json`](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/preregistration.json),
seed `6707EBEBC0A0CFC1`, SHA-256
`EB65019DC487A21647C222F85CEB97D5C8558E3BB68B918C675E232D5E65BBB9`.

The complete [run order](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/run-order.json)
records every row, payload hash, and source-state receipt, SHA-256
`3334F67D1B9CD0127B39D9BA381761B1C6BE8F4868EF027EAC61EC5C915F81D9`.
The [installation receipt](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/installation.json)
SHA-256 is `05EE15130379F98E7F8C28D54431C4662F9EEF3619146C1D211161D228992882`;
all 24 [raw captures and sidecars](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/captures/)
are preserved. The [restoration receipt](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/restoration.json)
SHA-256 is `0A62A5B051903D6FF35143D011B064919DDC106EE71B81B7A86F1DAED64492BF`.

The fixed [analysis](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/analysis.json)
SHA-256 is `1AC233832268394E230F31374205F1116F84651F5404F510ED929A09CDCC02A9`.
The [independent verification](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/independent-verification.json)
SHA-256 is `02B5D487932E9BFA674D3A415CC2B306ECA7B7B97108789A2358F65E0FAB6A26`;
its helper/module binding is retained in
[`verification-context.json`](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/verification-context.json),
SHA-256 `BB2B4BBDD5C8C06F856BD17FB618B9B11FFF628E0581CF1E7ADC43003CB23732`.

Recreate the deterministic offline analysis and independent audit with:

```powershell
python tools/analyze_tx022_matched_receivers.py --run-order evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/run-order.json
python tools/verify_tx022_matched_receivers_postrun.py --run-order evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/run-order.json --analysis evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/analysis.json
```

The execution claim is persistent. Do not replay this plan; any successor must
use a newly frozen plan and distinct evidence directory.
