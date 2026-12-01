# Active continuation — SDR8266 — updated 2026-12-01 13:12 UTC

## Current continuation — TX022 matched-receiver implementation

Physical scope is Boards A/B/C only; all are ESP8266. The latest
status-only identity preflight at 12:12:38 UTC mapped A/COM21 to RAWBURST
0.1.3 (80 MHz / 115200), B/COM24 to TX 0.1.18 (stopped), and C/COM12 to
RAWBURST 0.1.5 (160 MHz / 460800). All three radio-off checks passed. The
[receipt](../evidence/physical/tx022-matched-receivers-20261201/preflight-20261201T1213Z/collection.json)
is historical for identity/state only; no device was operated after it, and a
new preflight is mandatory before plan freeze. S3 and Pico/ESP8285 devices
remain outside scope; the Pico cable is free.

Local commits `db7fce1`, `bbfc8d0`, and `061344c` now add the 12:12 status
receipt, 1 ms audio replay floor, and TX022 matched A/C implementation to
`campaign/initial-implementation`. TX022's design specifies 24 captures, eight
operator-started 30 ms windows, A/C separate q dispositions, and exact A/B/C
image restoration. Its paired board comparison is supplemental. Hosted checks
have not yet qualified this head.

The completed TX021 Board C q=0.16 batch is documented in the
[dated result](tx021-source-state-results-20261201.md). All six hosted checks
passed before its physical run, raw evidence and exact restore receipts are
preserved, issue #1 and Draft/HOLD PR #16 were updated, and no merge occurred.
The original float32 analysis failure remains preserved alongside the
post-run float64 correction. ARM-only remains PHY-prepared gate-off, not a
verified RF-off sham; sample clock, RF magnitude/frequency, and generic I/Q
meaning remain uncalibrated.

TX022 asks whether the unchanged q=0.16 detector transfers to A and reproduces
on C under the same TX 0.1.21 source and identical RAWBURST 0.1.9 settings. The
24-capture design, four-round schedule, fixed detector and prior-art boundary
are in the [design](tx022-matched-receivers-design-20261201.md) and
[metastudy](tx022-prior-art-metastudy-20261201.md). The tools bind six
target/restore images, all source hashes, identities and 240 ms maximum
commanded TX; paired A/C comparison is supplemental. Plan state is
**NOT-FROZEN / NOT-RUN**.

Two code reviews found and closed a same-plan concurrent-run race with a
persistent exclusive claim written before device operations. Added tests cover
a blocked first runner and a 12-caller atomic-claim race. The verifier checks
both receiver and campaign gate labels; its independent scope is RAW32
hash/CRC/q, while source-state and restoration semantics reuse pinned TX021
validators. Combined q disposition follows the independent A/C outcomes and
does not use the supplemental comparison as a gate. The audio replay minimum
is now configurable down to 1 ms, with sub-millisecond captures still rejected.
Twenty-two focused campaign/TX022 tests pass. The full local suite passes
**928 tests in 68.2 seconds**; compileall and `git diff --check` pass. Hosted
checks have not yet qualified TX022.

## Next executable action

Push the updated campaign branch and wait for all six hosted workflows. Then
reidentify A/B/C by fingerprints, collect a fresh status-only off preflight,
freeze and independently rebuild TX022 within
the 30-minute install window, and run the 24-row schedule once with explicit
operator opt-in. Stop at the first failed row; restore every attempted target
to its exact pinned application image and verify all A/B/C radios off. Analyze
and independently verify each receiver separately, preserve any failures,
then update issue #1 and Draft/HOLD PR #16. Do not merge.

The earlier 11:20 pre-run continuation and 09:30 historical summary below are
retained for audit history, not as active work queues.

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
