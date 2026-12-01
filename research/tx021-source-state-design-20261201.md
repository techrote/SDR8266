# TX 0.1.21 source-state screen — design draft

**Status: DRAFT / NOT FROZEN / NOT RUN.** Do not execute until the revised
design, controller, analyzer and recovery tests have been independently
reviewed. Any eventual physical run needs a fresh identity/status preflight and
the explicit host opt-in `--allow-bounded-active`.

## Question and prior-art boundary

On Board C's RAWBURST 0.1.9 RAW32 path, does the fixed code-domain metric
`q = sqrt(mean((A/512)^2 + (B/512)^2))` meet the already proposed 0.16 screen
for six bounded-active records and remain at or below 0.16 for six source-off
and six PHY-prepared gate-off records, with Board B running the current TX
0.1.21 source? The novel control is ARM-only with its tone gate verified off;
it is labelled **PHY-prepared gate-off; not verified RF-off sham**.

The 0.16 threshold was proposed from PR #21 head
`5de469a33e98cf71545f5971d90f3ce0a30f6c8f` (unmerged, cloud-only derived
analysis). Its reported 16/16 RAWBURST 0.1.8 active/off pairs across Boards A/C
exceeded the fixed RMS screen (median active/off ratio 82.6423x; minimum active
to maximum off 12.71x); the upper-bit prefill gate failed. Applying q=0.16 to
the four existing Board C RAWBURST 0.1.9 source-off/active pairs also separates
the four records in each class retrospectively. Those data are **prior art**,
not threshold validation or fully unseen classifier evidence. This new batch
prospectively adds the ARM-only gate control and a balanced repeat under current
TX 0.1.21 / RAWBURST 0.1.9. It is one Board C session, not an independent
temporal replicate.

The prior-art records referenced by PR #21 are
`research/sdr-renaissance-esp8266.md`,
`evidence/derived/sdr-renaissance-001/esp8266-analysis.json`, and
`research/sdr-renaissance-next-experiments.json`. They are absent from this
checkout; the plan pins the supplied PR head and findings without inventing
local file hashes.

## Fixed design

- Board B source: TX 0.1.21, channel 1 / requested 2412 MHz, fixed profile;
  image SHA-256
  `21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`.
- Board C receiver: RAWBURST 0.1.9, RAW32 PREPARE/GO, 80 MHz / 115200 baud,
  channel 1, centered, 2,048 words; image SHA-256
  `286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`.
- Board A is status-only and must remain on RAWBURST 0.1.3. No image will be
  installed on A.
- Six blocks use each of the six permutations of OFF, ARM-only and ACTIVE once.
  The seeded permutation order is frozen in the NOT-RUN plan. There are 18
  captures and exactly six permitted 30 ms active windows.
- Every row uses the fixed 0x5AA prefill and 2,048 RAW32 words. The plan binds
  global row sequence, B/C identity fingerprints, condition, prefill, nonce,
  payload path and hashes. The firmware capture sequence is recorded separately.

## Predeclared analysis

The only primary detector is q above. For each row passing acquisition
integrity and its independent source-state gate:

- source-off and ARM-only must have q <= 0.16;
- bounded-active must have q > 0.16.

Any valid counterexample is FAIL. PASS requires all 18 rows to be complete and
follow the rule. Missing or invalid rows, without a valid counterexample, are
INCONCLUSIVE. Do not refit the threshold, replace rows, pool receivers, or
promote exploratory metrics into the primary gate. Mean-complex magnitude and
paired ARM-only minus OFF / ACTIVE minus ARM-only q deltas are descriptive only.

Acquisition integrity, source-state control validation and the fixed q screen
remain separate outputs. Missing source-control receipts are NOT-RUN /
INCONCLUSIVE, not an acquisition-integrity failure. A payload can have valid
bytes and CRC while its control gate fails; retain its integrity metrics and
exclude it from the primary screen. Calibrated interpretation remains
NOT-CALIBRATED.

The aggregate campaign result also requires a terminal runner PASS and a
hash-validated restoration PASS. The machine report preserves
`sample_domain_disposition` separately, so an execution or restoration failure
cannot hide a valid q decision or turn an incomplete screen into a scientific
counterexample.

An independent standard-library RAW32 oracle recomputes payload SHA-256, CRC-32
and q from little-endian 32-bit words using explicit signed-10 extraction and
`math.fsum`. The NumPy decoder and independent result must agree within the
predeclared floating-point tolerance.

## Per-row source-state controls

- **OFF:** source radio-off before receiver setup, after receiver preparation
  and after capture; no ARM or START command.
- **ARM-only:** require TX_ARMED ACK, immediate INFO latest-ARM cross-check,
  matching live tone-gate-off query, and no TX START. Capture within the fixed
  1,000 ms ARM-ACK-to-GO bound and 5,000 ms lease; ESTOP after the capture and
  verify radio-off. This is PHY-prepared, not a verified RF-off sham.
- **ACTIVE:** one ARM and one explicit `TX START RAWBURST_WINDOW` for 30 ms;
  require live tone-gate-on readback and at least 10,000 us conservative
  remaining gate time after the complete RAW32 GO line. Stop promptly on DATA
  and verify stop, gate-off, shutdown and radio-off. The firmware's 100 ms
  timeout is a fallback, not an independent RF measurement.

The capture adapter must use RAWBURST 0.1.9's exact `RAW32 PREPARE` then
one-shot `RAW32 GO sequence nonce` token protocol, including full READY prefill
readback. It must not emit the legacy `RAW32 count` command. Source-gate query
round trip is subtracted before admitting GO. Host timing does not calibrate
the RF sample clock or prove exact RF/capture overlap.

## Stop, cleanup and interpretation

Stop at the first failed row; no retry or replacement. Before any device
operation, check every payload, capture sidecar, failure receipt, run-order,
installation, analysis and restoration path for collisions. Checkpoint each
row as RUNNING before capture. On any exit after positive identity mapping,
attempt safe-off independently on A/B/C, restore B and C only if target install
was attempted, then obtain fresh A/B/C radio-off status. Attempt exact B/C app
image restoration even if a preceding safe-off/profile probe failed; preserve
both recovery outcomes. A preflight-only failure must not rewrite firmware.

Immediately before install, remap current serial enumeration by archived USB
fingerprint, never by stale COM number. Record all enumerated CH340 candidates
and leave unmatched candidates unopened. Recheck Board A/B/C fingerprints and
live profiles. S3 endpoints and the Pico/ESP8285 hybrid are outside this
campaign.

This is a code-domain screen. It cannot establish absolute RF output, power,
frequency, spectrum, ambient RF, a calibrated sample rate, generic complex-I/Q
semantics, or zero emission during ARM-only.
