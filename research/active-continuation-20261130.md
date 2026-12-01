# Active continuation — SDR8266 — updated 2026-12-01 11:20 UTC

## Current continuation — 2026-12-01 11:20 UTC

The active hardware scope is the three ESP8266 boards A/B/C. The two S3
boards and Pico/ESP8285 remain historical inventory and are outside this
campaign; the Pico and its cable are not in use.

Fresh status-only preflight at 11:20:07 UTC remapped the archived USB
fingerprints to A=COM21, B=COM24, C=COM12. Profiles are A RAWBURST 0.1.3 at
80 MHz/115200, B TX 0.1.18 stopped, C RAWBURST 0.1.5 at 160 MHz/460800; all
three are radio-off and centered. COM28 was unmatched and unopened. No target
image has been installed and no campaign capture or custom TX has occurred.

The selected batch is one C-only 18-row source-state screen: Board B TX 0.1.21
and Board C RAWBURST 0.1.9; six blocks use all six permutations of source-off,
ARM-only gate-off, and bounded-active. There are six scheduled 30 ms channel-1
windows. The sole primary detector is the fixed q=0.16 rule. PR #21's 0.1.8
screen and four existing 0.1.9 C pairs are prior art, not new validation or an
independent temporal replicate. ARM-only is PHY-prepared gate-off, not verified
RF-off. Calibration remains out of scope.

The final [NOT-RUN preregistration](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json)
has SHA-256 `C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604`.
It pins target/restore images, host code, the design note and the 11:20 all-off
preflight. The two earlier 11:20 and 11:28 plans are unrun historical
snapshots; their source closure predates the final aggregate-result and design
note pinning, so use only the 11:29 plan.

The implementation passes 34 focused tests and 898 repository tests;
compileall, plan build and plan verification pass. The aggregate result now
requires terminal runner PASS and hash-validated restoration PASS, while
`sample_domain_disposition` remains separate. Commit `1d10d98` is pushed;
the aggregate correction and final plan need a follow-up commit and hosted CI.
No campaign image or capture has been run. Before physical execution, repeat
identity/status preflight if the current preflight exceeds its 30-minute age
limit. The runner requires explicit `--allow-bounded-active`; it stops on the
first failed row, restores attempted B/C targets by exact application image
readback, then requires fresh identity-bound A/B/C radio-off status.

Next after this batch: execute the frozen screen, analyze separate acquisition
integrity/source-state/q gates, record restoration, and update issue #1 and
Draft/HOLD PR #16 without merging. A useful follow-on is a host-only,
archive-hash-pinned `ram_rxiq_get_mis` ABI disassembly auditor; do not call the
undocumented callback with guessed arguments.

The earlier 09:30 summary below is retained as historical context. Its proposed
next action has been superseded by the C-only q-threshold batch above.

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
