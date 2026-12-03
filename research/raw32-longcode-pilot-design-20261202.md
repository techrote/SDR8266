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

## Pre-pilot status — superseded by the completed run below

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

## Completed A/C long-code pilot — fixed-score FAIL / restored — 2026-12-02

The corrective helper change was committed as `6c82e40`, passed exact-head
hosted CI (16/16 push and PR jobs), and a fresh fingerprint-bound status/off
preflight preceded a new immutable plan. The frozen plan SHA-256 is
`EFA9494D70632894B00BB8EA809A998E739E9F5912EF9D441C46FF20224FE28F`; the
[run directory](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/)
contains the plan, all 24 raw captures and sidecars, production analysis,
installation and restoration receipts, independent score replay v2, and the
descriptive diagnostic report.

Acquisition integrity, source-event eligibility, exact original A/B/C image
restoration, and final all-board radio-off passed. There were eight active
starts, no retries, and 24.8 s of commanded gate-on reserved under the frozen
aggregate cap. The score gate remains **FAIL**: A passed 4/4 active cells with
all controls below 0.80; C passed 0/4 active cells, also with all controls
below 0.80. Production source association is **FAIL**. This does not show that
no emission occurred or that C is defective.

The original V1 verifier failure is preserved in `analysis.json`: it rejected
all 24 rows because production metrics do not include its required 32-element
`row_q_values`. The separately versioned
[V2 verifier](../tools/verify_raw32_longcode_pilot_scores_v2.py) passes
independent RAW32/metadata/hash and fixed-score replay, while explicitly
retaining campaign result **FAIL** and leaving source-event and restoration
gates outside its scope. V2 and its four focused tests have their source hashes
in [`score-replay-v2.json`](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/score-replay-v2.json).
The six new descriptive-analysis tests pass, the complete local repository
suite passes **1,311 tests**, and `compileall` passes. Hosted qualification for
this evidence/tool increment passes on commit
[`44a1dfd`](https://github.com/techrote/SDR8266/commit/44a1dfdbcf5388a29806362639cf38aa698ec0e7):
14 jobs across seven workflows succeeded. The [push host qualification](https://github.com/techrote/SDR8266/actions/runs/46863818835),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863818800),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863818842),
[PR host qualification](https://github.com/techrote/SDR8266/actions/runs/46863829065),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863829073),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863828999), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46863828992)
all passed.

The post-hoc
[descriptive analyzer](../tools/analyze_raw32_longcode_score_diagnostics.py)
and [receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/score-diagnostics.json)
show weaker code contrast at C despite strong bounded-active q magnitude:
mean q for code-1/code-0 rows is approximately 0.593/0.364 on A and
0.641/0.569 on C. The normalized active contrast is 47.5% on A and 11.8% on
C. A fixed −2..+2-row diagnostic lag set does not raise C to threshold. These
are normalized signed-10 sample-code statistics, not RF power or a validated
alternate detector. Board identity and physical position were not crossed, so
receiver hardware, placement/multipath, and RF-time alignment remain competing
hypotheses.

A separate independent replay counts `-256` and `+255` under the chosen pinned
upstream signed-10 lane-decoder convention, with row 31 excluded. They are
signed-9-range boundary values under that convention, not signed-10 extrema.
Active code-0 boundary-code occupancy is A 0/3,840 and C 3,758/3,840
(97.86%); code-1 occupancy is 4,096/4,096 for both. All 16 controls have zero
boundary-code samples. The original V1 hash-bound
[receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive.json)
is preserved. V2 corrects its semantics and records the same counts in the
[current receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive-v2.json),
SHA-256 `E9CEBA38CFBD52EE87D19A347B931ABCC2E7AB7CED50902EA3D7C87478BF78A`.
Local RAWBURST copies words unchanged; the decoder is an upstream
implementation convention, not an Espressif format specification. The cause
of the code pattern is unresolved. It does not establish ADC provenance,
analog clipping/saturation, headroom, or RF level and remains descriptive
only. See the [word-representation source audit](raw32-word-representation-audit-20261202.md)
for the capture path and a bounded gain-step discriminator.

After the owner reconnected the three boards, fresh 10:18, 10:57, 11:36 and
12:28 UTC status/off preflights passed. The latest
[post-CI receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-postci-20261202T122848Z/collection.json)
maps A/COM21 to RAWBURST 0.1.3, B/COM24 to stopped TX 0.1.18, and C/COM12 to
RAWBURST 0.1.5; all three report centered/radio-off. COM28 was unmatched and
not opened. The Pico and excluded S3 boards remain untouched. A first wrapper
attempt failed before PnP/serial I/O from a Python module-path shadow; see its
[attempt receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-attempts/preflight-python-path-shadow-20261202T1228Z.json).

**Next experiment candidate, not yet frozen:** counterbalance Boards A and C
through two recorded receiver positions while Board B and the source location
stay fixed. Seed-randomize the receiver-position assignment across eight
blocks, with two of each of A@P1/C@P2 and A@P2/C@P1 in each four-block half,
no run longer than two, and strict alternation excluded. Each block collects one
source-off, ARM-only and bounded-active capture for each receiver. This yields
48 banks, with four repeats of each condition in each of the four
receiver-position cells. Sixteen active starts of 3.1 s each give a frozen
49.6 s aggregate commanded-duration cap. Stop on the first identity, position
confirmation, profile, acquisition, timing, source-stop or restoration failure;
no retries or replacement banks. Restore exact A/B/C images and verify all
radios off.

Retain the existing zero-lag `|r| >= 0.80` score unchanged in every cell.
Preregister normalized active-q code contrast and signed-9-range boundary-code
occupancy under the chosen signed-10 decode as descriptive only, report all
four board-position cells separately, and do
not create a new score gate or pool outcomes. Four active repeats per cell
match the previous per-receiver replicate count while crossing receiver
identity and location. The run remains
diagnostic, not a sensitivity/population qualification. A prompt-and-pause
operator procedure must record placement at capture time; define and record
position relative to fixed Board B, receiver height, orientation and cable
routing before freezing. Strict alternation would confound assignment with
odd/even block order, so use a seeded sequence with two of each assignment in
each four-block half, no run longer than two, and no strict alternation. Freeze
that exact sequence in the plan. The deterministic schedule/placement-confirmation
gate, plan freezer, one-shot capture/restoration runner, analyzer and
independent verifier are implemented. The plan schema v2 binds a seeded
assignment sequence stratified across two four-block halves and excludes
strict alternation. Commit `f03c5e9` passes 46 focused crossover/endpoint/ARM
tests and all 1,349 repository tests; exact-head hosted CI passes all 14
push/PR jobs. No plan is frozen until real P1/P2 geometry is recorded. If
results follow location, investigate path
and placement; if they follow Board C at both positions, investigate its
receiver path; if neither repeats, pursue RF-time/relative-clock experiments.
Do not run the earlier code-decoy candidate before this receiver-versus-path
question is addressed.

## Measured-layout contract update — 2026-12-02

The schema-v2 reference above describes the earlier implementation. Before any
crossover plan was frozen, the geometry contract was tightened to plan schema
`sdr8266-raw32-longcode-crossover-plan/3`, geometry schema
`sdr8266-raw32-longcode-position-geometry/1`, and position-record and
placement-confirmation schemas `/2`. The frozen object now names the fixed
Board B source point, receiver reference point and bearing zero mark; the
bearing convention, shared height datum and orientation convention; and, for
each P1/P2, distance and measurement method, cable route, nearby-conductor
status/description, and placement fixation. The normalized object and digest
are checked by the preregistration, runner, block receipts, analyzer path and
independent verifier. The previous `/2` plan is rejected by design, and no
historical physical evidence is rewritten. The update passes 38 focused
crossover tests and the 1,464-test local suite. All six applicable exact-head
hosted jobs passed on [`02af7a2`](https://github.com/techrote/SDR8266/commit/02af7a2de45107ebb20b7fc8df41839767c4aa9f):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46933161042),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46933160982),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46933160993).
The long-code-bank workflow was path-filtered. Measured P1/P2 layout is still
absent, so the campaign remains **NOT-RUN**.

The matched receiver profile is explicit: the pilot and crossover install the
same pinned 291,488-byte BANK32-0.1.2 image (SHA-256
`7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00`) on both
A and C, then verify the image readback. The pilot installation record
[documents both target writes and statuses](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/installation.json).
Both receivers run at 80 MHz / 115200 baud, channel 1, zero RX offset, and the
same bank timing. Their earlier pre-install 0.1.3 / 0.1.5 profiles therefore
do not confound the planned comparison. This matches firmware/settings but
does not equalize intrinsic receiver-unit differences or establish sample/RF
calibration.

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
