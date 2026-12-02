# BANK32 fixed long-code pilot — design and current status (2026-12-02)

## Question

Under a fixed 31-chip, 100 ms-per-chip ESP8266 source, do the signed-10 q
values from a 100 ms-spaced finite RAW32 bank follow the registered code on
each of two matched receivers, while the same detector stays below threshold
under source-off and ARM-only controls?

This is a sample-domain association experiment. It cannot determine absolute
RF power, frequency, sample rate, RF edge timing, or regulatory compliance.
The pilot has no CRC, so a score is not a decoded payload.

## Receiver and source profiles

- A and C use the same receive-only BANK32-0.1.2 target: ESP8266 at 80 MHz,
  115200 baud, channel 1 / 2412 MHz, 32 rows of 64 RAW32 words, first row at
  +1,000 us, then 100,000 us row spacing. Rows 0–30 map to pilot chips 0–30;
  row 31 is a post-code guard and is excluded from scoring. The receiver lease
  is 8 s. A/C results remain separate.
- B uses the exact TX 0.1.21 fixed `LONG_CODE_PILOT` profile at channel 1 /
  2412 MHz, 31 chips, 100 ms per chip, 3.1 s total, with a 3.3 s firmware
  hard-stop, ASK mark/space values 32/63, space gate on and APWR code 32.
  These register settings are uncalibrated. TX starts disabled. One explicit
  operator confirmation launches the frozen campaign, capped at eight active
  events; each event follows the fixed profile and first-failure stop/recovery
  rules.
- Original A/B/C application images and exact hashes are frozen for restore.
  Physical execution must finish with exact readback and fresh radio-off
  verification on all three boards.

## Schedule and controls

Four seeded randomized blocks each contain source-off, ARM-only and
bounded-active captures on both A and C: 4 × 3 × 2 = 24 banks. Each receiver
therefore has four bounded-active captures and eight controls. The controls
use the same receiver target and fixed analysis. Source-off permits only
before/after status queries; ARM-only sends ARM, sends no START, then ESTOPs
and verifies off; bounded-active requires exact source profile/START ACK,
natural 31-symbol completion, STOPPED counters and source-off checks.

There are no retries or replacement banks. The first failed identity, profile,
acquisition, source-event, timing, or restoration gate stops the run. At most
eight 3.1 s TX events (24.8 s aggregate commanded gate-on) are permitted.

## Fixed analysis

The detector averages the 64 captured RAW32 words into one q value per row,
using the signed-10 lanes. It computes the absolute Pearson correlation of
rows 0–30 against the fixed source bits
`1000110111010100001001011001111`. The `|r| >= 0.80` threshold was fixed
before physical data; there is no alignment search and no threshold retuning.
Absolute polarity is allowed. The identical detector applies to controls.
Each receiver passes only if all four active scores meet the threshold and all
eight source-off/ARM-only scores remain below it.

Acquisition integrity, source-event attribution, fixed-score association and
restoration are independent gates. No single gate substitutes for another.

## Timing model and method qualification

The runner checks host-clock brackets separately: source START ACK receipt to
receiver GO is 10–50 ms (target 25 ms); START command write to GO is at most
90 ms; receiver GO write to BANKSTART receipt is at most 15 ms. Firmware
flushes `TX_STARTING` before chip 0. These bounds support a conservative
modeled row-0 phase of 20–67.5 ms after chip 0; they are serial/host timing,
not a shared RF or sample clock.

The saved synthetic qualification used 5,000 vectors in each of seven classes.
Positive mark-high, mark-low, and ±5,000 ppm timing-skew classes passed
5,000/5,000 at the frozen threshold. Three selected null classes had 0/5,000
threshold hits each. Timing positives include the full 20–67.5 ms phase,
0–5 ms source transition lateness and deterministic in-envelope edge cases.
This is method-only evidence: the vectors are not measured ESP8266 samples,
the null hit rates are not physical false-alarm estimates, and the clock/RF
timing bounds have not been measured on either board. The finite 64-word sample
aperture is not expanded into a timestamped waveform model.

## Current status and next action

- Target build, image checksum and symbol-level SRAM map: **PASS**. Image is
  291,488 bytes, SHA-256
  `7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00`.
- Fixed matcher and synthetic qualification: **PASS**.
- Board C physical source-off acquisition smoke and exact 0.1.5 app-image
  restoration: **PASS**. Its frozen plan, A/B/C identity/off preflight, raw
  capture and run/restoration receipts are in
  [`run-20261202T0857Z`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/).
  The plan SHA-256 is `4E9E805E406B58B9724FFFA58106CB3BFA565829E200581F3B9990693CD6C816`.
  Payload SHA-256 is `59D6E47F3F3AABB1C0E021A2B669A279E232A374904A7DD749F87048A69724DE`;
  metadata SHA-256 is `CF37462034A54B3A995E95768382228E8780066BDC2D9A6D4CD2E9F66B77931A`.
- Board B remained source-off; the smoke runner sent STATUS only and no ARM or
  START. The smoke does not measure ambient RF, source association, RF timing,
  sample rate, RF output or power.
- The independent smoke verifier and standard-library campaign score replay
  both pass. The campaign replay covers raw-byte integrity, metadata/schedule,
  fixed rows 0–30 scoring and agreement with production metrics. It does not
  independently revalidate Board B source-event acknowledgments or A/B/C
  restoration; those remain mandatory production campaign gates. The first
  A/C source-association launch is **SETUP-FAIL before flash**. Its stale plan
  must not be rerun; the corrected implementation needs exact-head hosted CI,
  then a fresh A/B/C status-only preflight and a new frozen plan.
- Earlier local full suite: **1,281 tests PASS**. Exact-head hosted CI for the
  smoke implementation: **8/8 PASS** on `807e3d4d5b29b09ad24b2c29851dd34f6e418644`.

The smoke and restoration and both verifier layers have passed locally. Commit
and push the batch, then qualify its exact head. After hosted CI, obtain a fresh
fingerprint-bound status-only preflight for A/B/C and freeze/run the 24-bank A/C
pilot once. Preserve failed attempts unchanged. The executable freeze/run/analyze tools are
[`preregister_raw32_longcode_pilot.py`](../tools/preregister_raw32_longcode_pilot.py),
[`run_raw32_longcode_pilot.py`](../tools/run_raw32_longcode_pilot.py), and
[`analyze_raw32_longcode_pilot_campaign.py`](../tools/analyze_raw32_longcode_pilot_campaign.py).

## First pilot launch — SETUP-FAIL before flash — 2026-12-02 09:32 UTC

The 09:30 preflight passed and the immutable plan used seed
`FBFDC89729C42B68` with SHA-256
`C84E058FD06B9BA4225E176D770D14DDD424FC8DFAF447B2C699FCE1F1EA3DC3`. The
runner failed with `AttributeError: module 'run_raw32_pulse_envelope' has no
attribute '_read_flash_hash'` during original-application image readback,
before target installation. The [run receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/run.json)
contains zero banks and zero active events; the
[installation checkpoint](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/installation.json)
records no flash attempt. No ARM, START, or custom RF transmission occurred.
The [no-flash closeout](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/restoration.json)
reported radio-off false because its source check expected TX 0.1.21 while
Board B remained at TX 0.1.18. The separate
[09:33:30 postflight](../evidence/physical/raw32-longcode-pilot-20261202/postflight-setup-failure-20261202T0933Z/collection.json)
verified the original A/B/C profiles and radio-off states.

The correction routes readback, target flashing and restore flashing through
the identity-bound BANK32 smoke helper, includes its test module in the frozen
implementation closure, writes the baseline profiles checkpoint before
readback, and uses the recovery helper that supports both TX 0.1.18 and 0.1.21
for source-off. No-flash closeout now records per-board off evidence and keeps
that evidence if status collection raises. Five new focused regressions cover
these paths and pre-flash closeout. The exact hosted test set now passes **84 tests** locally, with
`compileall` and `git diff --check` passing. Hosted CI for this correction is
**NOT-RUN**. After exact-head CI passes, reidentify the boards, collect fresh
status-only A/B/C preflight, freeze a new plan with the same seed to preserve
the order, and run once. The original plan and failure receipts remain
unchanged.

## Evidence and implementation

- [BANK32-0.1.2 target build](../evidence/build/rawburst-bank-runtime-0.1.2-20261202.json)
  · [SRAM map receipt](../evidence/build/rawburst-bank-runtime-0.1.2-map-20261202.json)
- [Preserved target image](../dist/rawburst-bank32-0.1.2/sdr8266-rawburst-bank32-0.1.2.bin)
  · [SHA256SUMS](../dist/rawburst-bank32-0.1.2/SHA256SUMS.txt)
- [Synthetic qualification receipt](../evidence/derived/raw32-longcode-bank-synthetic-qualification-20261202.json)
- [Runtime firmware source](../specimens/rawburst019longcodebankruntime/src/main.cpp)
  · [Receiver host protocol](../python/sdr8266/rawburst_longcode_bank.py)
  · [Fixed scorer and source-state validator](../python/sdr8266/raw32_longcode_bank.py)

No Pico/ESP8285 or S3 was operated. COM28 remains unmatched and unopened.
