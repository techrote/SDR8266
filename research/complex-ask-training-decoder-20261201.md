# Training-only complex ASK replay — 2026-12-01

**Status: EXPLORATORY offline implementation and corpus reanalysis.** The
retained physical matrix is not a pre-registered held-out confirmation set:
the first corpus replay ran before its source hash had been recorded, then the
candidate ordering changed using training-only diagnostics before one final
replay. Both runs reported 0/9 active and 0/9 control CRC outcomes. Do not
treat this as a new physical source-attribution result.

## Question and method

The physical report records E4 recovery in 9/9 active captures and 0/9
radio-off controls, while the existing complex-IQ magnitude decoder recovered
0/9. This experiment asks whether a held-out ASK decode from complex IQ_EST can
recover profile bytes without fitting a complex direction on payload bits.

[askiq_train.py](../python/sdr8266/askiq_train.py) adds
decode_complex_ask_training. It searches 121 symbol periods over nominal ±3%
and every integer frame-start sample that leaves room for 40 symbols. The
phase/frequency-drift fit uses known mark symbols in the 0x55 preamble and
complex mark/space direction, threshold, and transition score use the 16 known
preamble/sync symbols (55 d3) only. The remaining 24 symbols are classified
after those choices are fixed; sequence, payload and CRC-8 are held out. The
expected profile is used only to report exact match after decoding.

The training gate requires zero preamble errors and at most one sync error,
matching the existing fixed-frame decoder's sync allowance. A matched
radio-off capture supplies a complex-mean DC estimate. A training-gate
candidate is not a detection; CRC and exact profile match are separate outputs.

[replay_askiq_training.py](../tools/replay_askiq_training.py) binds replay to
the exact retained matrix, checks its preregistration and pair hashes, invokes
the existing hash-checking link replay for all nine pairs, and verifies all 18
physical capture receipt/data chains before applying the new decoder. It only
prints derived JSON and performs no hardware operation.

## Synthetic checks

[test_askiq_train.py](../tests/test_askiq_train.py) has eight focused tests.
Generated captures cover all three fixed profiles, global phase and complex DC,
CFO and linear frequency drift, fractional frame start, symbol-rate error,
noise, a no-frame control, CRC corruption, validation, and identical training
choices when only sequence/payload/CRC change.

Focused result: **8/8 PASS**. Full repository suite: **992 tests PASS** in
80.403 seconds. Targeted compileall and git diff --check passed. These are
software checks only.

## Retained physical-corpus replay

Input matrix:

- [ASK profile matrix](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json), SHA-256 768D6CB82D82022A42A58AF7F50D98FCB3E485383D6878543C14ED1AE5FD4A12
- Preregistration SHA-256 94B1B70278F1CA011F18C7480E67A87E5E1E8D5771BD46F54E09B5AB470F3663
- Matrix capture-chain SHA-256 32A4C77EF4101AE0B13C817CB90970FAC77A320F002A4A3E255496B9ABADCD67
- Integrity-checked pairs: 9/9; unique physical capture receipts: 18/18.

The final-source replay produced **0/9 active CRC-valid frames, 0/9 exact
active profile frames, 0/9 control CRC-valid frames, and 0/9 exact profile
frames in controls**. Every record selected a candidate with zero
preamble/sync errors, yet every held-out CRC failed. The current training gate
alone is therefore not specific enough to call a detection. Candidate tails
are retained as diagnostics, not recovered messages:

| Trial | Expected profile | Active candidate | Radio-off candidate | Outcome |
|---|---|---|---|---|
| block 01, profile 1 | 55d3023c0c | 55d3400000 | 55d3a04014 | CRC fail / CRC fail |
| block 01, profile 2 | 55d3039646 | 55d3695a67 | 55d3850d89 | CRC fail / CRC fail |
| block 01, profile 0 | 55d301a5f5 | 55d32be50e | 55d3f8c736 | CRC fail / CRC fail |
| block 02, profile 0 | 55d301a5f5 | 55d3ffffff | 55d3f038c6 | CRC fail / CRC fail |
| block 02, profile 2 | 55d3039646 | 55d303334f | 55d3010009 | CRC fail / CRC fail |
| block 02, profile 1 | 55d3023c0c | 55d3ffe003 | 55d3800705 | CRC fail / CRC fail |
| block 03, profile 2 | 55d3039646 | 55d3ffffff | 55d3cc2f1d | CRC fail / CRC fail |
| block 03, profile 1 | 55d3023c0c | 55d3dfffff | 55d3e0fefc | CRC fail / CRC fail |
| block 03, profile 0 | 55d301a5f5 | 55d3f3ff9f | 55d38845aa | CRC fail / CRC fail |

The established comparator remains separate: E4 reports exact-profile CRC
recovery in **9/9 active** captures and **0/9 controls**; CF32 magnitude reports
**0/9 active**. See
[the physical report](../docs/RX-PHYSICAL-TEST.md#randomized-three-profile-aske4-repeatability--2026-11-29-2210-2218-utc).
That result is within-session and does not establish generic complex-I/Q
reception.

## Replay chronology and source binding

The initial exploratory replay JSON SHA-256 was
3391760438931E4EE2585B2B43805DE8968C5E4D0702C420FC9A01C0A9A0A637. It
reported 0/9 active and 0/9 control CRC-valid frames. Afterward, the per-period
top-eight candidate ordering was changed to prioritize transition-edge
accuracy/margin before aperture accuracy and normalized quality. The reported
phase-at-0.5-second diagnostic was also corrected. No threshold, search range,
training gate, or payload rule changed, but candidate ordering can change the
selected timing. Therefore the corpus result is exploratory.

The initial module hash was not recorded at runtime. Reversing those three
known post-run source edits after the fact gives reconstructed SHA-256
FB791BCD586107DAA0FD0CC20B4BDFC19E10BD174EEAC0C4BCC46C1E7EF28C4B; treat
this as a reconstruction, not a hash captured before execution. The final-source
replay JSON SHA-256 was
8506DFBFC405C3B72A1CFA33448B14DC8427230930E4FEF292606427DA0C6341. Final source
hashes are:

- askiq_train.py: 66E92F37785FA3B512E8D132A0700061CB7D11C23802797AF88F492547325FBF
- replay_askiq_training.py: 04A568929B10A716A1D87603B6900BA7D9B43307027576A94A3C9D81A18E7D9C
- test_askiq_train.py: 718120D86DCDDED5A2103F7CE9FB05B19A757156F3FD5792F593D26105788BBF

## Limits and next use

This did not recover any held-out physical payload. Baseline records also
selected training candidates, and all held-out CRCs failed. Do not promote the
candidate gate or tune it against this corpus. IQ_EST remains windowed estimator
output, not established raw ADC I/Q. The mean of a matched radio-off capture is
only a paired DC estimate. The quadratic phase model is extrapolated from
training marks across the held-out tail. The corpus was already analyzed for
the original E4/magnitude comparison and was not reserved as a blind test.

Reproduction command:

    python tools/replay_askiq_training.py

No devices were opened or operated for this batch.
