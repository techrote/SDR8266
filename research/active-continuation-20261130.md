# Active continuation — SDR8266 — updated 2026-12-01 21:01 UTC

## Current active batch — row-timed bounded-source screen

The selected experiment is the 24-bank matched A/C comparison documented in
the [row-timing method note](raw32-rowtimed-pulse-envelope-20261201.md). The
question is whether complete 64-word receiver transaction rows track the
firmware-observed four-pulse gate-on/gap pattern, with matched source-off and
ARM-only controls. The analysis labels rows as inside an observed empirical
clock envelope; it does not claim an RF edge or sample aperture.

**Current state: implementation complete; physical run NOT-RUN.** Receiver
BANK32-0.1.1 and source TX 0.1.24 target builds pass. The [status-only preflight
collection](../evidence/physical/raw32-pulse-envelope-preflight-20261201T204055Z/collection.json)
at 2026-12-01 20:40 UTC freshly matched A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200,
B/COM24 TX 0.1.18 / 80 MHz / 115200 stopped/off, and C/COM12 RAWBURST 0.1.5 /
160 MHz / 460800; all three radios were off. It recorded no capture or RF
stimulus. COM28 was enumerated but unmatched and unopened. COM ports remain
locators; repeat the fingerprint/status check after hosted qualification if
this preflight has expired. No Pico or S3 endpoint has been used; the Pico
cable remains free.

The first hosted run on `204af71` found a receipt-workflow omission: CI built TX
timing 0.1.22 but its receipt collector also required 0.1.23 and 0.1.24. The
workflow now builds both missing targets and a test checks receipt-target
coverage. The preregistration also now distinguishes runtime stop gates from
the offline row-coverage interpretation: a valid balanced schedule continues
through all fixed banks; inadequate final coverage is reported as
`INCONCLUSIVE-TIMING-COVERAGE`, with no replacement rows. Plan and analysis
schemas are version 3. Independent synthetic clock-skew tests exercise +300
ppm and -450 ppm device/host slopes across uint32 wrap. A separate legal-bound
counterexample shows the fourth pulse can have no definitely-on row at the
maximum map/edge bounds; a deterministic test preserves that case and the
post-run inconclusive outcome. This is modeled timing, not a physical result.
The full repository suite passed **1,071 tests** on the preceding worktree, and
the focused row-timing/clock/receipt suite passes **31 tests**. All 15 target
builds and complete firmware receipt collection pass locally. Hosted
qualification on `5bf75f8` and the subsequent `9272e71` head passes all 12
checks. A preregistration freeze attempt then exposed a producer/consumer schema
mismatch: `prepare_raw32_preflight.py` writes top-level
`all_devices_radio_off_verified` and per-board `preflight_safe_off` entries,
while the preregistration required a nonexistent `preflight_safe_off.all_off`.
The consumer now requires the aggregate flag and verifies each A/B/C safe-off
result, radio-off flag, port and USB identity against its selected device.
Four focused regression cases accept the producer-shaped collection and reject
a mismatched identity, mismatched port and stale collection. The actual 20:40
collection passes this contract. A second consumer in
`run_raw32_pulse_envelope.py` had the same obsolete `.all_off` assumption; it
now checks the aggregate plus each Board A/B/C safe-off result, radio-off state,
alias, port and identity against the frozen plan. Three runner regressions
cover producer-shaped acceptance, identity mismatch and a false aggregate.
The runner suite passes 9 tests and preregistration suite 4 tests. The full
repository suite passes **1,074 tests**; compileall, runner CLI help and diff
checks pass.

All 12 hosted checks pass on `c68332d`, which contains the preregistration fix
but predates the runner correction. They do not qualify the current runner
source. The correction needs its own commit and all hosted checks before plan
freeze or physical execution. The 20:40:55 UTC preflight is fresh until
21:10:55 UTC; refresh all-board identity/safe-off and freeze a new plan if it
expires before the run. No target image has been flashed; no capture or
controlled TX event has occurred.

Target artifacts: [BANK32-0.1.1 build receipt](../evidence/build/rawburst-bank-runtime-0.1.1-20261201.json)
and [map receipt](../evidence/build/rawburst-bank-runtime-0.1.1-map-20261201.json);
[TX 0.1.24 build receipt](../evidence/build/tx-fixed-2412-timing-0.1.24.json).
Images: receiver SHA-256
`F5D973742DFC2D864A743F60BA489C0650D0271A16E713D9693DCB39E8F63E13` and
source SHA-256
`5768271EC72EF8C480143101326C64ED1D5AE28D65EBD26BDFCE670C4F8A737F`. Neither
has been flashed. The earlier full repository suite passed **1,062 tests in
84.338 s**; the corrected implementation suite passed **1,066 tests**. Python
compileall, CLI help and `git diff --check` pass.

Commit `204af71` adds this implementation/evidence batch on
`campaign/initial-implementation`, following `58e2e09`. Exact firmware source
hashes, clocks, experiment gates, and stop/restore procedure are pinned in the
method note. The original 1,062-test qualification was local only; hosted
qualification on `204af71` had two firmware receipt failures and the remaining
checks passed. Commit `5bf75f8` fixes the workflow and coverage policy and passes
all hosted jobs. Commit `c68332d` fixes preregistration's safe-off schema
binding and passes all 12 hosted checks; the run-time consumer fix is the next
commit and still needs exact-head hosted qualification. Then run a fresh
all-board status-only preflight if required and freeze the schema-v3 NOT-RUN plan,
execute the one-shot experiment, independently replay raw evidence, and record
physical disposition, restoration and final all-board radio-off states.

The independent method review rates this as a descriptive row-timing screen:
a positive result associates q64 transactions with firmware-observed gate
intervals under these settings, not radiated RF overlap or calibrated sampling.
If registered timing coverage is inconclusive, preserve that outcome and
separately preregister a two-pulse 20 ms on / 20 ms gap / 20 ms on profile to
give each interval more room for complete rows without changing the frozen
screen's thresholds.

## Previous implementation snapshot — corrected BANK32 smoke PASS (superseded)

## Current continuation — corrected BANK32 smoke PASS

Commit `56df5b1` corrected the two-checkpoint lateness validation, retained the
first failed run and froze a successor plan. All 12 hosted push/PR jobs passed
before its physical execution. The one-shot Board C run completed **PASS** at
16:47 UTC, with exact C 0.1.5 app-image restoration and final A/B/C radio-off
checks **PASS**. Receipts, hashes and limits are in the
[`raw32-bank-smoke-20261201.md` report](raw32-bank-smoke-20261201.md) and its
linked machine files. The first failed plan/run remain immutable.

Independent raw-file recomputation matches the capture sidecar. The 512-byte
metadata CRC/SHA are `61616B81` /
`9A6A33331B119A1683FA78ABBA74D7B5B5789EF065ECE126FDCA4F5AF6F4DD6B`; the
8,192-byte payload CRC/SHA are `108F3F9E` /
`5F82C2C110A3621F530146D4EE34689AC5534A4CC959DDDAA6162034DDBE0607`.
Firmware wait-release max lateness was 17 µs and later metadata-start maximum
33 µs; per-row lateness ranged 10–33 µs and the inter-row interval median was
2,200 µs (range 2,178–2,206). Free heap was 31,864 bytes before INIT and
30,896 bytes after capture. These are local CPU scheduling and one-run memory
observations, not an RF clock or sample calibration.

The independent standard-library [verifier](../tools/verify_raw32_bank_smoke.py)
passes 33 gates and its
[receipt](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/independent-verification.json)
hashes to `79D527058B9A4831A583F863405569E27BEE85D1E248E1C7F8673864BCD56E06`.
Four synthetic verifier cases pass. The full repository suite passes 1,013
tests in 80.682 seconds; compileall and `git diff --check` pass.

No `TX START` command or controlled source event occurred; ambient RF was not
measured. COM28 was enumerated but unmatched and unopened. The Pico cable is
free; S3 and Pico/ESP8285 endpoints remain outside scope.

**Next selected implementation:** the separate 24-bank time-resolved pulse-
envelope screen is the best way to test whether 64-word rows follow the fixed
four-pulse toneburst, since TX022 already passed the full-record source-state
screen on A and C while the microblock result remained descriptive. Before
that physical screen, implement the missing bounded TX 0.1.22 gate-readback
timing trace and dual-serial bank/TX coordinator. Keep the eight trace edges
fixed, source start operator-gated, timeout/ESTOP source-off, and report each
64-word bank descriptively without reusing the full-record `q=0.16` threshold.
See the [design proposal](raw32-bank-pulse-envelope-next-experiment-20261201.md).

## Superseded pre-run snapshot — 2026-12-01 16:36 UTC

## Superseded continuation — corrected BANK32 source-off plan

The physical scope remains ESP8266 Boards A/B/C. S3 and Pico/ESP8285 are
outside scope; the Pico cable is free. The first Board C `BANK32-0.1.0`
source-off run is **FAIL** at the host's strict `BANKEND max_lateness_us`
equality check after transfer of all 32 rows. Integrity and receiver-off
checks passed; exact Board C 0.1.5 app-image restoration and final A/B/C
radio-off receipts passed. The old parser did not retain the consumed BANKEND
line, so its firmware lateness value is unrecoverable. See the
[`raw32-bank-smoke-20261201.md` report](raw32-bank-smoke-20261201.md).

The corrected parser preserves the BANKEND line and row metadata before
validation, independently bounds both CPU-local lateness checkpoints at
1,000 µs, and checks their expected order rather than requiring equality. The
focused parser/runner tests pass 30/30; the full suite passes 1,009 tests in
84.144 seconds. Compileall, CLI help and `git diff --check` pass.

Fresh status-only preflight at 16:33:57 UTC matched saved identities and
profiles: A/COM21 RAWBURST 0.1.3, B/COM24 TX 0.1.18, C/COM12 RAWBURST 0.1.5.
All three ended centered/source-off and radio-off. COM28 was enumerated but
unmatched and unopened. The new plan is
[`run-20261201T1633Z-corrected/preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`;
offline validation passes and it remains **NOT-RUN**. The corrected source,
preflight and plan still need commit/push and hosted qualification.

Next: commit and push the coherent correction, wait for all hosted checks on
that exact head, then execute the successor source-off plan once and preserve
the new run/restoration receipts. Never reuse the first plan or output path.
No `TX START` command or controlled source event has been sent; ambient RF was
not measured. The user authorized ESP8266 board operations under the stated
2.4 GHz ISM boundary; this current plan uses no transmission.

## Superseded first-run snapshot — 2026-12-01 16:20 UTC

The physical scope remains the three ESP8266 boards A/B/C. No S3 or
Pico/ESP8285 endpoint was opened or operated; the Pico cable is free. Branch
`campaign/initial-implementation` is remote at `e333a1c`; local uncommitted
work records the first smoke's failure and corrects its host timing summary
validation.

The frozen
[`run-20261201T1607Z` plan](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json)
was executed once. The target completed and delivered the 32×64 bank with
valid metadata/payload CRCs, row status/count and markers. The host disposition
is **FAIL** because it required exact equality between firmware wait-release
lateness and a later metadata-start timestamp. The capture and receipts remain
preserved unchanged. The consumed BANKEND wire line was not saved by the old
exception path, so its numeric max-lateness value cannot be reconstructed.
Full details and hashes are in the
[`raw32-bank-smoke-20261201.md` report](raw32-bank-smoke-20261201.md).

Restoration is **PASS**: C's exact 0.1.5 application image read back at
284,288 bytes with the frozen SHA-256, and all A/B/C radio-off checks passed.
No TX START command or controlled source event occurred; ambient RF was not
measured. No S3 or Pico operation occurred.

The host correction now stores the BANKEND line and decoded row metadata
before validation, bounds both CPU-local lateness measurements at 1,000 µs,
and checks their expected order instead of equality. The parser suite passes
16/16. The smoke runner CLI summary reports
radio-off from the final restoration/safe-off receipt. The 1,004-test full
suite and all 12 hosted jobs passed on `e333a1c` before this correction; full
local and hosted qualification for the correction is pending.

**Next executable action:** run the complete suite, refresh A/B/C identity and
safe-off evidence, freeze a new one-shot source-off plan under a new output
directory, commit/push and wait for all six hosted workflows. Then run that
successor plan once and verify the new run/restoration receipts. Never reuse
the first plan or change its failed evidence. If the correction still fails,
retain the new output and stop for another source-based diagnosis.

## Superseded pre-run snapshot — 2026-12-01 16:07 UTC

## Pre-run continuation snapshot — BANK32 source-off smoke — NOT-RUN

The active physical scope is Boards A/B/C only (ESP8266). S3 endpoints and the
Pico/ESP8285 specimen were not opened or operated; the Pico cable is free.
Branch `campaign/initial-implementation` is at remote head `fd94ca6` with the
following BANK32 smoke implementation, build-receipt refresh, preflight and
frozen plan currently uncommitted. PR #16 remains open Draft/HOLD.

Fresh status-only preflight passed at 2026-12-01 15:59:21 UTC. Fingerprints
mapped Board A/COM21 to RAWBURST 0.1.3 / 80 MHz / 115200, Board B/COM24 to
stopped TX 0.1.18, and Board C/COM12 to RAWBURST 0.1.5 / 160 MHz / 460800.
All centered/radio-off and source shutdown checks passed. COM28 was unmatched
and left unopened. The [collection receipt](../evidence/physical/raw32-bank-preflight-20261201T1559Z/collection.json)
is status-only; no capture or RF stimulus occurred.

The exact one-shot source-off Board C plan is
[`preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json),
SHA-256 `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`.
It pins BANK32 image/map/restore assets, A/B/C identities, implementation
sources and a single 32×64 bank. The plan validates as `NOT-RUN`. The executor
has fingerprint-based COM recovery, exact C image readback, BANK32 INFO/OFF/INFO,
and all-board safe-off. Its 12 focused fault-injection tests pass.

Full local qualification passes **1,004 tests in 82.468 seconds**,
`compileall`, the bank target/map build, three CLI help checks, and
`git diff --check`. Hosted qualification at `fd94ca6` had two main-workflow
failure causes: the missing TX timing build artifact and the platform-specific
`esptool` command name. Both are corrected locally; builder invocation through
`python -m esptool` and the refreshed target receipt pass. No target flash has
occurred. Commit and push this batch and wait for all six hosted checks. If the
preflight exceeds 30 minutes before execution, make a new status-only
preflight and successor plan; do not extend the frozen plan's age.

**Next executable action:** on the exact fully qualified head, execute the
frozen one-shot plan with `tools/run_raw32_bank_smoke.py run`, then verify its
run/restoration receipts. The expected output directory is frozen in the
plan. Recovery after an interrupted flash uses the same plan plus its
`installation.json` checkpoint and `restore` subcommand. Keep the smoke
source-off; no bank-source association, RF timing, sample rate or calibration
claim follows. Preserve both operation and restoration dispositions. After the
smoke, append the actual result here and in `docs/ROADMAP.md`, then update issue
#1 and Draft/HOLD PR #16.

The 24-bank A/C pulse-envelope proposal is only a follow-up design; do not run
it until the smoke passes and a separate dual-serial implementation and plan
are qualified. See
[`raw32-bank-pulse-envelope-next-experiment-20261201.md`](raw32-bank-pulse-envelope-next-experiment-20261201.md).

## Superseded continuation snapshot — 2026-12-01 15:32 UTC

## Current continuation — bank runtime and ASK decoder result

Repository: `C:\cyd-diviner\SDR8266`, branch `campaign/initial-implementation`.
Remote head was `8963fb3`; eight local commits are ahead, ending with
`0c3d121` (continuation update) after `a4bc57f` (BANK32 runtime/host) and
`b08166a` (training-only ASK replay).
The runtime build and preflight receipts are committed; the full bank protocol
has not been run. This batch used no capture or RF stimulus. The Pico/ESP8285
and ESP32-S3 remain excluded.

The TX021 18-capture RAW32 microblock reanalysis is complete at `6b7d1f9`
with docs at `8963fb3`. Integrity is **PASS**; scientific disposition is
**DESCRIPTIVE_ONLY**. It verified all original plan/run/analysis/payload/
sidecar links and computed signed-10 `q` for fixed 32/64/128/256-sample
windows, retaining each full capture as the replicate. At 64 samples, the
source-off / ARM-only / bounded-active capture medians of within-capture
window medians are 0.007776 / 0.006915 / 0.622925. No `q=0.16` short-window
classification, threshold fit, code recovery or sample-rate conversion is
claimed. The [result](tx021-raw32-microblock-reanalysis-20261201.md) and
[receipt](../evidence/derived/raw32-microblocks-tx021-20261201.json) retain
the raw summaries; the ARM-only condition remains PHY-prepared gate-off, not
verified RF-off.

Commit `a4bc57f` adds the isolated `BANK32-0.1.0` receiver for 32 direct rows ×
64 RAW32 words, full prefill/readback, one-shot nonce/lease, row status/count/marker,
guard/outside checks, 1,000 µs CPU-schedule bound, abort and full radio-off
before transfer. Target build, image header and static map pass; 512 B of
metadata BSS and 1,260 B protocol `.rodata` are recorded. The 13-case host
fake-serial suite and 4 map-validator tests pass. Dynamic heap, target cadence,
abort on device and physical behavior remain **NOT-RUN**. See the
[implementation/design record](rawburst-snapshot-bank-design-20261201.md),
[runtime specimen](../specimens/rawburst019bankruntime/README.md),
[build receipt](../evidence/build/rawburst-bank-runtime-0.1.0-20261201.json),
and [map receipt](../evidence/build/rawburst-bank-runtime-0.1.0-map-20261201.json).

The offline training-only complex ASK decoder is committed at `b08166a`. It
uses fixed preamble/sync symbols for all timing and direction choices, then
checks sequence/payload/CRC as held-out data. In its retained 9-pair corpus
replay, candidates passed the training gate in all 18 captures but CRC-valid
recovery was 0/9 active and 0/9 controls. The ordering changed after the first
replay, and that run's source hash was not captured; this remains
**EXPLORATORY**. Existing fixed-profile E4 remains a separate 9/9 active and
0/9 control comparator. See the [dated result](complex-ask-training-decoder-20261201.md).

The q64 `r ≥ 0.65` four-pulse template screen is fixed for exploratory
reporting only. TX021 has no pulse-labelled four-pulse captures, and its
with-replacement synthetic null includes counterexamples; do not use it as a
physical confirmation threshold. CPU `micros()` and host command times are
not RF edges or a shared sample clock. The TX edge-timing successor is also
target-built but has not been flashed or physically timed.

Verification on bank implementation commit `a4bc57f` passes **992 unittest
tests in 80.170 s**; the latest `0c3d121` commit only updates continuation docs.
`compileall`, bank CLI help, and `git diff --check`. Board A/B/C status and
safe-off were freshly rechecked at 2026-12-01 15:29:23 UTC. Fingerprint mapping
matched the recorded A/B/C identities; status profiles passed for A RAWBURST
0.1.3 / 80 MHz / 115200, B TX 0.1.18 stopped, and C RAWBURST 0.1.5 / 160 MHz /
460800. All report radio-off. COM28 was unmatched and left unopened. See the
[fresh preflight collection](../evidence/physical/raw32-bank-preflight-20261201T1529Z/collection.json).
Next push all eight ahead commits and qualify hosted workflows, then freshly
reidentify devices before a source-off bank smoke on one receiver. Restore its
exact application image and verify all
three radios off. No active
bank comparison is frozen. After a passing smoke, the highest-value candidate
is a separately preregistered 24-bank pulse-envelope pilot: 12 each on A/C,
balanced source-off / PHY-prepared gate-off / bounded-active conditions, with
Board B providing the existing four-pulse pattern. It needs a dual-serial host
coordinator to join receiver rows with transmitter timing telemetry. Keep
short-row q and pulse/gap scores descriptive; no full-record threshold transfer
or RF-edge calibration. The [read-only metastudy and protocol design](raw32-bank-pulse-envelope-next-experiment-20261201.md)
and referenced TX021/TX022/BANK32 receipts support this next question. The Pico
cable is free.

## Completed physical batch — TX022 matched A/C

Physical scope remains Boards A/B/C only; all are ESP8266. The TX022 source
revision was `248645645a1e62e79554c26d3d83e7a4392c15c4`; all six hosted push/PR
workflows passed before the run. Fresh fingerprint mapping and status-only
preflight passed at 13:17:52 UTC. The 24-capture plan froze 27.7 seconds later
with seed `1C0D9C4D483F6CBE` and SHA-256
`F39319F88AA351F6CED395411E9E63D987A46CF7601AE15B5F76C4F29FC380B0`.

The physical run completed 24/24 rows with no retry or failed sequence.
Installation, acquisition integrity, source-state validation, exact A/B/C
application-image readback and final all-board radio-off gates passed. Board B
provided eight operator-started 30 ms windows at channel 1; total commanded TX
was capped at 240 ms. Board A and C independently passed the fixed q=0.16
screen: every active row exceeded threshold and every source-off/ARM-only
control was at or below it. The 12 paired A/C condition classifications agreed
with no mismatch. ARM-only remains PHY-prepared gate-off, not verified RF-off;
sample clock, carrier, absolute RF output and spectrum are uncalibrated.
Methods and raw evidence are in the
[dated TX022 result](tx022-matched-receivers-results-20261201.md).

The frozen standalone verifier first failed with
`AttributeError: module 'analyze_tx021_source_attribution' has no attribute '_validate_campaign_binding'`.
The TX021 row helpers are in pinned `python/sdr8266/tx021analysis.py`, not that
CLI module. The frozen plan and verifier source text were left unchanged; the
plan's implementation hashes normalize line endings, which the supplemental
context receipt records alongside raw worktree-byte hashes. The
[postrun compatibility driver](../tools/verify_tx022_matched_receivers_postrun.py)
binds the two helpers in memory and verifies all 24 rows with an independent
standard-library RAW32 hash/CRC/q reference; source-state, binding, identity
and restoration validators are shared with pinned TX021 code. The
[context receipt](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/verification-context.json)
records both the original error and recovery hashes.

Final board state: A RAWBURST 0.1.3 at 80 MHz / 115200, B TX 0.1.18 stopped,
C RAWBURST 0.1.5 at 160 MHz / 460800; all radio-off. COM21/24/12 are current
locators resolved from stored fingerprints. COM28 was unmatched and left
unopened. No S3 or Pico/ESP8285 device was accessed; its USB cable is free.
PR #16 remains Draft/HOLD, unmerged. Updating issue #1 and PR #16 with the
completed batch was posted after all six workflows passed:
[issue #1 comment](https://github.com/techrote/SDR8266/issues/1#issuecomment-7313262449)
and [PR #16 comment](https://github.com/techrote/SDR8266/pull/16#issuecomment-7313265205).
PR #16 remains OPEN / Draft/HOLD; no merge occurred.

Closeout verification passes: **929 unittest tests in 69.0 seconds**,
`compileall`, and `git diff --check`. The compatibility bridge has its focused
unit test and a live-corpus integration PASS over all 24 captures.

## TX022 next action at 13:53 UTC — superseded by microblock completion

The next R&D batch at that time was underway in isolated worktree
`C:/cyd-diviner/SDR8266-raw32-microblocks`, branch
`codex/raw32-microblocks-20261201` at `89517df`. It analyzes the completed
TX021 18-row RAW32 corpus in fixed 32/64/128/256-word chunks to select a sparse
snapshot size. Do not classify shorter windows using q=0.16, fit a threshold,
or claim code recovery from these fragments. If the distribution supports it,
build a compile-only 31×64-word RAWBURST bank for the 3.1-second TX 0.1.21
long-code pilot and qualify SRAM/map/guard placement before any runtime or
physical pattern experiment.

Earlier timestamped sections below are retained evidence/history, not active
work queues.

## Objective and current outcome

Build useful experimental receiver and acquisition capabilities from the
ESP8266 native PHY. The Board C serial-session crossover completed on 2026-12-01
and is independently verified with a documented supplementary path/schema
correction. The preregistered active/off mean-magnitude gate is **PASS** in all
four pairs. The exact constant-record pattern was **NOT-REPRODUCED**; the
connection-mode effect remains **INCONCLUSIVE** because the plan calls for
descriptive counts only and used two pairs per mode. An independent read-only
review decoded all eight payloads, checked their hashes and reproduced the
paired mean directions.

## Verified ESP8266 state and scope

| Board | Last verified profile | Port at last verification | Radio state |
|---|---|---:|---|
| A | rawburst 0.1.3, 80 MHz / 115200 | COM21 | Off |
| B | TX 0.1.18, stopped / centered | COM24 | Off |
| C | rawburst 0.1.5, 160 MHz / 460800 | COM12 | Off after exact app-image restore |

Final status and exact C image readback are in the [restoration receipt](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/restoration.json),
created at 08:29 UTC. A fresh USB fingerprint check mapped A/B/C; COM28 was an
unmatched CH340 and was never opened. COM16/COM27 were observed only as
Espressif PnP metadata and were never opened. The Pico/ESP8285 was not accessed;
its cable is free.

## Current evidence batch

- Frozen [eight-row plan](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/preregistration.json),
  SHA-256 `EB59787B703F5B1061A19582FA1D0A1AE18A1FB8147504AC4A73F0B99A962EF6`.
- [Run order](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/run-order.json)
  records 8/8 intact captures, four bounded 30 ms source events, all-board
  source/receiver off before restore, and successful connection manipulation.
- [Independent verification](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/independent-verification.json)
  passes acquisition integrity, source state, session sequence and restoration.
  The original verifier and analyzer sources remain unchanged at their frozen
  hashes; supplementary wrappers document three verifier comparison defects
  and the analyzer's omitted `pair_order` metadata.
- [Analysis](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json)
  reports active/off normalized mean magnitudes of 0.5572/0.00635,
  0.5618/0.00631, 0.7057/0.00625 and 0.5743/0.00670, all four pairs passing.
  Constant records were 0/4 in both modes. Persistent pair 1 active had 8
  unique lower-20 words and a longest run of 1300/2048; this is not the frozen
  exact-constant endpoint and does not establish a mode effect.
- Board C was restored to exact 0.1.5 app image SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
  A/B/C all finished radio-off. This is not a full-flash restore.
- The hash-linked [endpoint corpus audit](../research/rawburst019-endpoint-corpus-20261201.md)
  and [machine receipt](../evidence/derived/rawburst019-endpoint-corpus-20261201T0826Z.json)
  preserve the 122-capture retrospective result and its limits.
- The independent DSP track adds [Welch PSD analysis](../docs/WELCH-PSD.md)
  and a CLI that requires an explicit input rate and records assumed-rate
  provenance. It does not calibrate the ESP8266 sample clock.
- The schema-2 RAWBURST boot-mode path keeps the original v1 sources unchanged.
  Its new preregistration pins the selected tools and their local import
  closure; tests cover both randomized block orders, tampered dependency hashes,
  v1/v2 rejection boundaries and identity-bound safe-off before an aborted
  install. Connection counts cover scheduled capture-session opens only.
- TX 0.1.21 target image is built and validates at SHA-256
  `21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`.
  It records ARM-time gate-register readback and the clock-disable call as
  issued. ROM TX-clock readback is unavailable. The image is not flashed or
  physically run.

Detailed methods and exact receipt hashes are in the
[crossover research note](rawburst019-bootmode-crossover-20261201.md).

## Repository and qualification

Branch: `campaign/initial-implementation`; implementation/evidence commit
`73b02cb` follows base `2d01aba`. The code and raw receipts are committed
locally; push and hosted qualification are pending.
The working tree contains the session-crossover workflow, endpoint-corpus
replay, Welch PSD utility, supplemental verifier/analyzer compatibility
wrappers, versioned successor workflow, TX ARM telemetry build, physical
receipts and dated documentation. The full local suite passes **863 tests in
66.121 s**; compileall and selected Welch, endpoint and schema-2 CLI help checks
pass. The staged diff check reports one trailing blank line at EOF in
`tools/rawburst019_bootmode_common.py`. That file's exact source hash is pinned
by the frozen physical plan and matches its receipt, so it remains byte-exact;
all other files pass `git diff --cached --check`. Hosted qualification and
issue/PR updates are pending. Do not merge PR #16.

## Superseded next executable work — 2026-12-01 09:30 UTC

Keep the frozen plan and all source files it pins immutable. The schema-2
successor corrects persistent-first bookkeeping and has focused coverage for
both block orders. Next, finish the host controller and preregistration for a
separate Board B source-off/armed-but-never-started/bounded-active comparison.
Use TX 0.1.21 only after a fresh identity/status preflight and explicit install;
require its ARM acknowledgement, live tone-gate readback and host trace proving
no `TX START`. Capture within the five-second arm lease and verify ESTOP and
final A/B/C radio-off. Record the TX-clock disable call as issued with readback
unavailable; `WIFI_STA` preparation is not an RF-off baseline. Keep source
association, ambient RF, calibrated interpretation and generic I/Q claims as
separate gates.
