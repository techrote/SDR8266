# RAW32 finite snapshot bank — implementation and experiment status — 2026-12-01

**Status: TARGET BUILD PASS / FIRST SOURCE-OFF RUN FAIL / CORRECTED SOURCE-OFF SMOKE PASS / RESTORATION PASS.**
The 32×64 receiver is implemented in an isolated specimen and has a host
fake-serial validator. This design note is not a physical preregistration and
does not authorize source transmission by itself.

**Superseded pre-run snapshot — 2026-12-01 16:07 UTC:** the source-off smoke executor and
fault-injection coverage were complete, and the first one-shot Board C plan was frozen
at [the preregistration](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json)
(SHA-256 `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`).
Its status remains **NOT-RUN** pending commit/push and all hosted workflows.
The fresh 15:59:21 UTC A/B/C preflight passed and is
[here](../evidence/physical/raw32-bank-preflight-20261201T1559Z/collection.json).
The full suite passes 1,004 tests; build/map, compileall, CLI checks and diff
checks pass. Do not treat the frozen plan as target execution or as a pulse
experiment.

**First physical smoke — 2026-12-01 16:14–16:16 UTC:** the frozen Board C
plan executed once. BANK32 installed, reported 31,864 bytes free heap,
initialized, prepared/read back all 2,048 words, captured and transferred the
full 512-byte metadata and 8,192-byte payload. Both CRCs, row status/count,
marker and metadata-start schedule gates passed. The host then returned
**FAIL** because the firmware `BANKEND max_lateness_us` did not exactly match
the metadata-start lateness. Firmware samples schedule release before guard
and register setup; metadata samples `start_us` later. The exact consumed
BANKEND line was not preserved, so its numeric lateness value is unavailable.
The original receipt and payload remain unchanged.

Board C was restored to the exact 0.1.5 app image at 284,288-byte readback
SHA-256 `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`;
final A/B/C radio-off passed. No TX START command or controlled source event
occurred; ambient RF was not measured. See the
[attempt report](raw32-bank-smoke-20261201.md).

**Superseded successor-plan snapshot — 2026-12-01 16:36 UTC:** host checks now
preserve the BANKEND line and rows before validation, bound both CPU-local
lateness values at 1,000 µs, and check their source-defined order rather than
equality. Fresh A/B/C status/off profiles passed at 16:33:57 UTC. The new
[source-off plan](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`,
remains **NOT-RUN** pending commit and hosted checks. The original failed plan,
payload and restoration receipts remain immutable.

**Corrected smoke result — 2026-12-01 16:47 UTC:** the separate successor plan
ran after commit `56df5b1` passed all 12 hosted push/PR jobs. Board C completed
all 32×64 rows; independent raw-file recomputation matches the metadata/payload
CRC, SHA, status/count, prefill-marker and schedule fields in the primary
receipt. Firmware wait-release maximum lateness is 17 µs, the later metadata
start maximum is 33 µs, and row intervals are 2,178–2,206 µs (median 2,200).
These remain CPU-local timing values. Exact Board C 0.1.5 app-image
restoration and final A/B/C radio-off passed. No `TX START` command or
controlled source event was sent; ambient RF was not measured. See the
[two-attempt report](raw32-bank-smoke-20261201.md).

The separate standard-library [independent verifier](../tools/verify_raw32_bank_smoke.py)
passes 33 checks and writes
[`independent-verification.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/independent-verification.json),
SHA-256 `79D527058B9A4831A583F863405569E27BEE85D1E248E1C7F8673864BCD56E06`.
Its four synthetic fault tests pass. The complete local suite passes 1,013
tests; compileall and diff checks pass.

Next implementation is the missing bounded TX 0.1.22 gate-readback trace and
dual-serial bank/TX coordinator for the separate 24-bank pulse-envelope
screen. The proposal remains design-only; this smoke establishes no source
association or sample semantics.

The host now keeps the wire summary and rows before validation, checks both
lateness metrics against the same 1,000 µs bound, and verifies the expected
firmware-release ≤ later-metadata-start relationship. This is a semantic
validation correction, not a threshold change. The first plan and capture
remain **FAIL** and immutable; the separate corrected plan and capture passed.
No source-on experiment has been run.

## Scientific question and limits

Can short 64-word RAW32 snapshots preserve a reproducible response to the
existing four-pulse, 70 ms controlled source, and how do the rows compare with
source-off and PHY-prepared gate-off controls? The experiment evaluates the
finite code-domain acquisition path. It does not establish generic complex-I/Q
semantics, exact RF gate edges, calibrated RF or sample rate, carrier, power,
spectrum, ambient-RF absence or compliance.

The selected source is the pinned TX `TONEBURST` profile: four nominal 10 ms
on-pulses with three 10 ms gaps and a separate 100 ms SDK gate-off fallback.
The compressed 31-chip code remains a later experiment: no 3.2 ms source mode
exists, and its current 5 ms symbol-lateness allowance is too large to qualify
that timing.

## Fixed bank layout and protocol

- 32 rows × 64 RAW32 words, one row every 2.2 ms, first row at +1.0 ms and
  last at +69.2 ms after the flushed `BANKSTART` marker.
- The rows occupy all 2,048 host-saved words directly. There is no scratch
  copy. Thirty-two 16-byte metadata records use 512 bytes of `.bss`.
- The current 115200 baud profile transfers 8,704 metadata+payload bytes in
  about 0.76 s at ideal 8N1, after capture. The receiver lease is 8 s; runtime
  heap and target delivery time still need physical verification.
- `BANK PREPARE` verifies all 2,048 hardware words and starts a 1.5 s nonce
  lease. `BANK GO` consumes that token once. Each row records the CPU
  `micros()` offset, CCOUNT capture duration, status word and changed-word
  count. The hardware guard is checked during rows, and the 1,984 words beyond
  the 64-word capture window are checked after the bank.
- Acquisition integrity, final receiver-off, source state and interpretation
  remain separate gates. The firmware keeps RX open only for this finite bank
  and invokes the full `radioOff()` path on success, failure, cancellation and
  lease expiry. It turns the receiver off before metadata/payload delivery.
- A firmware start more than 1,000 µs late from a row's local CPU schedule
  aborts the bank. This is a firmware scheduling bound, not RF timing or a
  shared sample clock. `BANK ABORT` is checked during row waits; the
  8-second RX lease independently bounds an abandoned command.

Firmware and host details are in [`specimens/rawburst019bankruntime/README.md`](../specimens/rawburst019bankruntime/README.md),
[`main.cpp`](../specimens/rawburst019bankruntime/src/main.cpp),
[`rawburst_bank.py`](../python/sdr8266/rawburst_bank.py) and
[`capture_raw32_bank.py`](../tools/capture_raw32_bank.py).

## Source association score — exploratory only

The offline score fixes maximum one-sided Pearson correlation of row q64
values against the four-pulse template over 41 bank-start phases from −5 ms to
+5 ms in 250 µs steps; it also reports the on-minus-off q contrast. The
exploratory threshold is `r ≥ 0.65`, frozen before any future physical run.
This threshold is **not a confirmatory gate**. TX021's bounded-active records
were one 30 ms RAWBURST window, not pulse-labelled positives. The synthetic
model sampled q64 values with replacement and did not model temporal
autocorrelation or drift. In 4,000 modeled banks per layout, 32-row stationary
nulls still reached `r ≥ 0.65` once for ARM-only and once for stationary
active; a stationary-active null reached 0.6608. These are software model
results, not field false-alarm rates or physical detection probabilities.

The 32-row choice follows the additional final-pulse sample, not a proven score
advantage: worst-phase pulse coverage improves from `[2, 4, 4, 1]` at 31 rows
to `[2, 4, 4, 2]` at 32. See the fixed [TX021 score study](tx021-short-burst-template-score-20261201.md)
and its hash-linked [receipt](../evidence/derived/tx021-burst-template-score-20261201.json).

## Implementation gates and outcome

The isolated `BANK32-0.1.0` target builds under the pinned ESP8266 platform
and Arduino core. Static layout, saved-buffer fit, guard placement,
non-overlap, image header and 512-byte metadata BSS growth pass. The additional
1,260 bytes of protocol `.rodata` is reported separately; it shifts the BSS
address but is not BSS growth. Free heap, row cadence on the target, abort
behavior on hardware and radio-off readback are **NOT-RUN**. Exact image SHA,
source/config identity and build settings are in the [build receipt](../evidence/build/rawburst-bank-runtime-0.1.0-20261201.json)
and [map receipt](../evidence/build/rawburst-bank-runtime-0.1.0-map-20261201.json).

The fake-serial host checks cover handshake nonce/lease, exact row count and
status, marker changes, metadata/payload CRCs, lateness, end totals,
cancel/stop and final INFO off verification. They do not simulate ESP8266
register behavior. Focused tests: 13 fake-serial cases and 4 runtime-map cases
pass. A full local suite and repository diff check remain before commit.

## Physical sequence and stop rules

After local/hosted build qualification and fresh fingerprint-bound
status-only identification, the first hardware operation is one source-off
smoke on a single receiver. It issues no TX command. Required gates are
32/32 rows, exact status/count and marker checks, zero outside/guard damage,
the fixed 1,000 µs row-start bound, receiver-off before delivery and a fresh
post-run INFO radio-off check. Any failed row or failed recovery stops the
session, records the precise failure, restores the exact saved application
image and ends with a fresh radio-off verification. Do not retry a failed row
in place.

Only after the smoke passes should a new balanced source-off / ARM-only /
four-pulse comparison be preregistered. The existing TX edge-telemetry
successor is target-built but not flashed or physically timed; its `micros()`
measurements bracket firmware gate-register access and do not observe RF
transitions. Host timestamps bound command sequence only. The active protocol
must define its schedule and fixed descriptive analysis before any source
event. No physical `r ≥ 0.65` classification or `q=0.16` short-window rule is
qualified by the offline data.

Use Boards A/B/C only, reidentified from fingerprints after any port change.
Restore the exact receiver application images and leave all three ESP8266
radios verified off. The Pico/ESP8285 hybrid and ESP32-S3 boards are outside
this batch.
