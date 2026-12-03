# Active continuation — SDR8266 — updated 2026-12-03 04:01 UTC

## Current checkpoint — 2026-12-03 04:01 UTC

The active scope remains ESP8266 Boards A/B/C only. Source code at
`bd456b4` passed all seven exact-head hosted workflows; the pre-run plan was
frozen at `e8dc964`. The completed physical result is committed and pushed at
`ad335cf`; Issue #1 and PR #16 each have a dated result comment. PR #16 remains
open Draft/HOLD and unmerged. A second offline implementation batch is in
progress; preserve unrelated untracked `evidence/physical/tmpe80tztu4/` and do
not stage it.

The fresh 03:20:01 UTC [status-only
preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postci-20261203T0320Z/collection.json)
passed all A/B/C profile and radio-off gates. L=A/COM21 is RAWBURST
0.1.3/80 MHz; M=B/COM12 is stopped TX 0.1.18/80 MHz; R=C/COM24 is RAWBURST
0.1.5/160 MHz. Endpoint mapping is A unchanged with B/C paths swapped after
the user's left-to-right reconnect; hashes identify host USB paths, not unique
boards. COM28 was unmatched and remained unopened. The runner rechecked
fingerprints, profiles and final status/off after the run; no board has been
operated since its final all-off PASS.

The confirmed ceiling geometry is **31 cm antenna centre to antenna centre**,
**29 cm PCB edge gap**, same antenna direction, all boards face-down on artexed
gypsum, steel rail about 20 cm below. Cable routes/load details remain unknown
and as-found. No causal cable or geometry claim is supported.

The geometry-bound TX022 plan is seed `6707EBEBC0A0CFC1`, SHA-256
`EB65019DC487A21647C222F85CEB97D5C8558E3BB68B918C675E232D5E65BBB9`. Its
one-shot run completed 24/24 captures, eight bounded-active 30 ms windows,
zero retries and zero failed rows. Acquisition integrity and source-state
validation passed on both receivers. The fixed `q=0.16` gate passed
independently on A and C, with 12/12 matched classifications. Independent
standard-library replay recomputed all 24 payload hashes, CRCs and q values
without mismatch. Exact original app images were read back on A/B/C, and all
three radios were verified off. This is a **PASS** for transfer of the
sample-domain commanded-source-state rule under the recorded setup; calibrated
interpretation is **NOT-CALIBRATED**. This does not show absolute RF output,
exact RF/sample overlap, sample-rate calibration, or generic complex-I/Q
semantics. The separate A/C position crossover remains **NOT-RUN**.

Full transfer result and hashes are in
[`tx022-geometry-transfer-results-20261203.md`](tx022-geometry-transfer-results-20261203.md)
and the run directory
[`run-20261203T032053Z-6707EBEBC0A0CFC1`](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/).
The post-hoc [RAW32 shape report](tx022-raw32-shape-20261203.md) and
[machine-readable analysis](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/shape-analysis.json)
show active FFT peaks at +1/-1 bins (A/C), strong normalized near-DC
concentration, and high active lag-one coherence under both stated DC
definitions. The -2..+2 region is exploratory; no gate was added. The tool
revalidated the frozen TX022 source closure and all 24 acquisition/source /
restoration gates before shape analysis. The focused shape tests (3), TX022
regressions (14), generic RAW32 spectrum tests (8), and rawburst tests (7)
pass; repository compileall and diff check pass. The source tool and derived
report are not yet committed.

The supplied RECEIVER-INFERENCE-002 report is stale relative to the separate
PR #22 branch. Its current head is
`b981087cb13572b37cffd222b63dd1d1a2ac2a3e`; all eight hosted check rows pass.
That continuation already includes fixed/affine/one-pole E4 checks, randomized
repeat-shape and retrospective label-allocation audits. Evening exact-frame
recovery remains 0/9 for all three timing/response models; the broader cause
is INCONCLUSIVE. Do not expand those same-corpus retrospective models. The E4
review here was read-only and did not use any device.

Next offline action: prepare the prospective held-out E4 manifest/reader and
scoring boundary on the existing PR #22 branch before any new records arrive.
Keep E4 separate from this RAW32 result and do not use the 31 cm geometry as
an E4 result. The last physical state remains all three ESP8266 radios
verified off after exact application-image restore.

## Superseded checkpoint — 2026-12-03 03:22 UTC

The active scope remains Boards A/B/C (ESP8266EX). Branch
`campaign/initial-implementation` is at `bd456b4`; all seven hosted push/PR
workflows passed on that exact head. PR #16 remains Draft/HOLD and unmerged.
The TX021 replay hash correction and its 1,578-test local suite are recorded
in the superseded checkpoint below.

The fresh status-only preflight at
[`preflight-postci-20261203T0320Z`](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postci-20261203T0320Z/)
passed all board identity/profile and radio-off gates. L=A/COM21 is RAWBURST
0.1.3/80 MHz; M=B/COM12 is stopped TX 0.1.18/80 MHz; R=C/COM24 is RAWBURST
0.1.5/160 MHz. The current endpoint mapping is A unchanged and the documented
B/C hash exchange following the user's left-to-right unplug/replug. COM28
remains unmatched and was not opened. All three boards are verified off.

The user-confirmed geometry remains **31 cm antenna-centre to antenna-centre**,
**29 cm PCB edge gap**, same antenna direction, all boards face-down on artexed
gypsum, with the steel curtain rail about 20 cm below. The power and USB cable
routes/load remain as-found and partly unknown; hold fixed during the run and
make no causal cable claim. The setup receipt hash is
`1EB58CE49A38AEB469F56C2079A3FC1B7F441C1A2A7A3C28C7BF6711355935D9`.

A new geometry-transfer preregistration is frozen at
[`run-20261203T032053Z-6707EBEBC0A0CFC1/preregistration.json`](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/preregistration.json),
SHA-256 `EB65019DC487A21647C222F85CEB97D5C8558E3BB68B918C675E232D5E65BBB9`,
seed `6707EBEBC0A0CFC1`. It binds the fresh preflight (52 seconds old at
freeze) and setup hash; a read-only plan validation and independent gate audit
passed. This is a transfer replication of the existing fixed sample-domain
rule, not a spacing, rail or cable causality test. It fixes 24 captures (12
per receiver), q=0.16, four rows per condition per receiver, and no more than
eight operator-started 30 ms channel-1 source windows. The separate per-board
OFF/ARM/ACTIVE gates remain unchanged; stop at the first failed/invalid row,
with no retries or replacements. Independent runner review found safe-off on
all boards, exact app-image restore for every board with attempted install,
and fresh identity/profile/off verification in the `finally` path. One old
shared-engine help string still says six windows; the TX022 wrapper, frozen
plan and execution gates say eight, which governs this run.

The preregistration and preflight are being committed before physical activity.
Next execute the single frozen plan with `tools/run_tx022_matched_receivers.py`
and its explicit `--allow-bounded-active` flag, then run the fixed analyzer and
independent postrun verifier. Restore exact original app images and verify all
three radios off before closing the physical batch. Keep unrelated
`evidence/physical/tmpe80tztu4/` untracked and untouched.

## Superseded checkpoint — 2026-12-03 03:13 UTC

The active scope remains Boards A/B/C (ESP8266EX); PR #16 is Draft/HOLD and
unmerged. The confirmed ceiling layout remains 31 cm antenna-centre spacing,
29 cm PCB edge gap, same antenna direction, face-down, with the steel rail
about 20 cm below. This measurement was repeated in the setup receipt; do not
ask the user to restate or estimate it. The power and USB cable routes remain
as-found and incompletely described, so preserve their current state and make
no causal cable claim.

Hosted broad CI on `e5c7540` exposed a historical TX021 replay failure after
the geometry-only planner extension changed a source hash pinned in the old
TX021 plan. The replay fix separately pins the exact planner extension hash
`37F6150E9F7035B4BB88756D3FA3DEBC7532D5CCBBB1185B06C99BBC352CEAB9` and
normalizes only that inventory entry back to the frozen plan's original hash;
the three prior host-side corrections and all other frozen fields remain
strict. It rejects any other planner revision. The focused TX021/TX022 suites
pass 18/18; full local unittest passes 1,578/1,578; `compileall` passes. Hosted
CI must pass on the resulting exact head before any new board operation.

The last fresh physical status/off preflight is still the 02:31 UTC receipt
linked below and is stale for a new run. No board has been touched since the
one-shot v2 closeout. Next: push the correction, wait for exact-head hosted
qualification, then enumerate CH340 endpoints and make a new status-only A/B/C
preflight by the recorded endpoint fingerprints and profile readback. Do not
open COM28 or any S3/Pico endpoint. If fresh identity/profile/off checks pass,
freeze the new geometry-bound TX022 plan and run its 24-row one-shot protocol;
stop at first failed/invalid row, restore exact prior images, and verify every
board radio-off.

## Superseded checkpoint — 2026-12-03 03:01 UTC

The active scope remains the three ESP8266EX boards only. The current branch is
`campaign/initial-implementation` at `1485b4a7e5afbeb83dd9e8fbedca78f3f71e3822`;
PR #16 is still open Draft/HOLD. All seven available hosted push/PR workflows
passed on that exact head. Lifecycle v2 closeout was recorded in `95bfec8`;
TX022 geometry-transfer design and optional hash-bound `--station-observation`
plan mode were added in `1485b4a`. The current checkout has a positional
identity-remap correction and its focused tests in progress. Preserve the
unrelated untracked synthetic fixture `evidence/physical/tmpe80tztu4/` and do
not stage it.

### Completed lifecycle v2 physical batch

The one-shot v2 run at
[`rawburst019snapshot-lifecycle-v2-20261203T0229Z`](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-v2-20261203T0229Z/)
completed 02:28–02:30 UTC. Using candidate image SHA-256
`DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982`, Board B
made exactly one fixed 30 ms channel-1 / nominal 2412 MHz source-window start
and Board A made exactly one 1,024-word RAW32 capture. The source-control
operation gate passed, including its pre-GO gate readback and natural stop; it
does not establish causal source attribution or exact RF/sample overlap.

Acquisition integrity, snapshot stability and independent byte/lifecycle
replay passed. The fixed v1 timing limits also passed without modification:
the 10 ms point started at 10,006 µs and ended at 11,719 µs; the 100 ms point
started at 100,002 µs and ended at 101,633 µs. Prefix, tail and guard
comparisons had zero mismatches and matching CRC. The opaque 4,096-byte payload
CRC32 is `02CEDA5E`, SHA-256
`7A06309BA7311F40D9249C8D849C8CB5F6DD9496F71192573FC739013ADB9C9E`; its
5,948-byte frame SHA-256 is
`5E78998CE2DD23BADA78A4A809593BBDF9CF41ADB0F14B7CEB2C5D951C2A9D16`. No
sample words were unpacked.

Board A's exact prior RAWBURST 0.1.3 image was read back and matched at 284,304
bytes / SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`; the
runner recorded `restore_required=false`. The fresh [02:31 UTC post-run
preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postrun-20261203T0231Z/collection.json)
passed identity, profile and radio-off checks for L=A/COM21, M=B/COM12 and
R=C/COM24. Current recorded firmware is A RAWBURST 0.1.3/80 MHz, B stopped TX
0.1.18/80 MHz, and C RAWBURST 0.1.5/160 MHz, all off. COM28 was not opened;
S3 endpoints and the Pico were untouched.

Operator-confirmed geometry is **31 cm antenna-centre to antenna-centre**,
**29 cm PCB edge gap**, common PCB antenna-trace direction, all boards
face-down, on an artexed gypsum ceiling; the steel curtain rail is about 20 cm
below the row. Do not re-estimate those values from photos. The user's
previously reported close parallel couple-amp power lead and the USB cable
routes are setup conditions to record; no causal interference claim is
established.

### Next experiment and parallel offline work

Prior-art review found the generic matched receiver source-state question was
already answered by TX022 (A and C each passed frozen `q=0.16` under source-off,
ARM-only and bounded-active conditions). The best physical follow-up is a
single bounded geometry-transfer replication of that frozen protocol in the
current fixed ceiling line, preserving per-board gates, condition balance,
source and capture firmware/settings, stop rules and restoration. The
read-only preregistration audit is complete: preserve the four existing
balanced order templates, use a new seed, and bind the
[`setup-observation.json`](../evidence/physical/tx022-geometry-transfer-20261203/setup-observation.json)
receipt. The user-confirmed left-to-right replug assigned L=A, M=B and R=C;
the current B/C endpoint hashes are reversed relative to the old TX022 plan.
Since these hashes are host USB paths rather than unique board IDs, the new
geometry-only mode records this explicit positional remap and still requires
fresh profile checks. The override accepts only the documented B/C exchange
with A unchanged; any other permutation fails closed. Normal plan mode remains
strict. The focused TX022 suite passes 14/14; a dry-run using the 02:31
preflight passed the geometry builder and retained q=0.16, 24 rows and eight
30 ms source windows. That preflight is now stale for execution; collect a
fresh status-only preflight after exact-head CI and bind it into the actual
plan. Setup receipt SHA-256 is
`1EB58CE49A38AEB469F56C2079A3FC1B7F441C1A2A7A3C28C7BF6711355935D9`. It
records the high-current lead only as user-reported and leaves path/load
details unknown. Hold all cables and loads fixed during any run and make no
causal cable claim. Do not treat this as RF calibration or a radiated-only
mechanism test. PR #22 commit `b981087cb13572b37cffd222b63dd1d1a2ac2a3e`
passed both push and PR workflows; its one-pole sensitivity gate remains FAIL
at 0/9 rescues, and the label-randomization rank is exploratory, not a p-value.
No hardware is assigned to that work.
offline E4 scalar-response result (0/9 active exact-frame rescues, 0/9 matched-
off CRC accepts; frozen sensitivity FAIL) and profile-label randomization
audit; no hardware is assigned to that work.

Before a new physical run, fresh-fingerprint A/B/C and check firmware/radio-off
state, then use the identity-bound pinned TX022/RAWBURST artifacts, preserve
all per-row evidence, stop at the first failed/invalid row, restore exact
original images and verify all radios off. No source or receiver retry.

## Superseded checkpoint — 2026-12-03 02:20 UTC

The exact-head `.gitattributes` repair is at `676ab3f02457c13b63e1296b172d8c1a589ccfaf`; all eight applicable push/PR workflows passed. The current checkout is still on `campaign/initial-implementation`. PR #16 remains open Draft/HOLD and is not merged.

Fresh USB inventory found CH340 ports COM12, COM21, COM24 and unmatched COM28. The saved A/B/C endpoint fingerprints still map L=A/COM21, M=B/COM12 and R=C/COM24. The status/off preflight at [01:47 UTC](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postaudit-20261203T0147Z/collection.json) passed: A is ESP8266EX/4 MiB RAWBURST 0.1.3 at 80 MHz; B is ESP8266EX/4 MiB TX 0.1.18 stopped; C is ESP8266EX/4 MiB RAWBURST 0.1.5 at 160 MHz. Centering/shutdown checks and all three radio-off checks passed. The preflight used OFF/ESTOP/status-safe operations only. COM28 was not opened; COM16/COM27, all other S3 endpoints and the Pico were untouched.

The operator-confirmed station geometry remains **31 cm antenna-centre to antenna-centre**, **29 cm PCB edge gap**, with common antenna-trace direction and all boards facing down. Keep these supplied measurements; do not estimate them again from photos. The A/C position crossover remains separate and NOT-RUN.

### Completed RAWBURST 0.1.9 lifecycle v1 physical batch

The single bounded run is preserved at [run directory](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/). Board B made exactly one acknowledged fixed 30 ms channel-1/nominal 2412 MHz source-window start; Board A made one capture request for 1,024 RAW32 words. No retry was attempted.

Acquisition integrity **PASS** (4,096 opaque payload bytes); the original snapshot gate **PASS**; independent byte, CRC, SHA, tail and guard verification **PASS**. The delayed lifecycle gate **FAIL, timing only**. Its predeclared limits remain 2,500 µs maximum start lateness, 10,000 µs maximum duration from each target, and 5,000 µs maximum per scan. At 10 ms, the scan began at 15,405 µs (5,405 µs late), ended at 25,833 µs (15,833 µs from target), and the prefix/tail scans took 5,215/5,125 µs. At 100 ms, it began at 100,002 µs (2 µs late), ended at 110,428 µs (10,428 µs from target), and prefix/tail took 5,211/5,133 µs. Guard scans passed. All observed prefix/tail/guard values and CRCs matched with zero mismatches; no payload words were unpacked. This is not an acquisition, source-association, RF-calibration or sample-rate failure.

Board A was restored/read back to its exact prior 284,304-byte RAWBURST 0.1.3 image, SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`. Runner restoration and final-off checks passed with `restore_required=false`; the fresh 01:47 preflight independently reidentified A/B/C and again left all three verified radio-off. Raw frame SHA-256 is `D6EBDACF0B229C7F76F1C0F11AD7A85BFD4ACBEAF9A50FE187FE6B977868350E`; payload CRC32 is `AA1CAC49` and SHA-256 is `5D6230932183A62779BC75EC247F2A7CCBC4D07A11287EA878FB9F1D2ABB21E7`. The independent [byte/lifecycle audit](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/independent-byte-audit.json) is reproducible with [the verifier](../tools/verify_rawburst019snapshot_bytes.py).

### Next executable action

An isolated lifecycle v2 candidate now exists under `specimens/rawburst019snapshot_lifecycle_v2/`. It preserves all v1 comparisons and fixed timing limits, moves the 10 ms checkpoint ahead of redundant baseline scans, and uses one scan-entry fence with inline CRC. Source/ELF evidence supports this timing hypothesis but does not establish runtime improvement. The clean-source build/map receipt passes with image SHA-256 `DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982`.

Commits `3345ca381de76231f5a19c0905b3163c51eb13c9` and `5b7e582` track the candidate source and clean-source qualification. Commit `133402ef8bea2b6fd85aa0f5079146546c1b75d6` adds explicit `--profile lifecycle-v2` support, exact image/build/map/source/config/gate/test pins, per-profile host-gate loading, v2 safe-off admission and strict restore-only receipt binding. Snapshot remains the default and lifecycle v1 is unchanged. The lifecycle runner suite passes 13/13; the full repository suite passes **1,575 tests in 186.096 s**. CLI help lists all three profiles. Hosted CI for this head is not yet run; the latest physical preflight remains 01:47 UTC with A/B/C identified and radio-off. After exact-head CI, take a fresh identity/status/off preflight before one new v2 run. V1 remains a preserved timing FAIL; do not change its thresholds or retry its consumed run.

The user-provided RECEIVER-INFERENCE-002 report names checkpoint `5e7845b3cc0f2794f10a08ac6f9078cdbc079208`, while GitHub currently reports PR #22 at `cdd5f1e7fee2823b6e36a2f79f7af5c9345a2b35`; the latest issue #1 comment confirms that remote head and its final-head workflows. Treat the pasted checkpoint as unintegrated continuation evidence until its files are reconciled. A separate retrospective E4 profile-label randomization replay reproduced all 216 assignments with an independent Python oracle. Its maximum observed active-minus-off profile-margin rank was 211–216/216 (exploratory rank, not a p-value). The method, replay, oracle and receipt remain in a detached audit worktree pending review/integration into PR #22. A bounded one-pole scalar response replay on the 18 retained evening E4 records is underway in that branch. Neither offline effort owns or operates hardware.

Preserve the unrelated untracked synthetic fixture `evidence/physical/tmpe80tztu4/` and do not stage it.

## Superseded checkpoint — 2026-12-03 01:17 UTC

The delayed-readout lifecycle candidate is still **TARGET-BUILD / NOT-RUN**.
Exact-head CI for `227a21cbba03d9b61087b56b6a21552daaffe8c1` passed the four
specialized RAWBURST/long-code workflows and failed both broad Windows host
jobs, before any device action. Each Windows run completed 1,570 tests with
the same three lifecycle runner errors: artifact validation rejected the
raw-byte-pinned `qualification-build-receipt.json` after Windows checkout
newline translation. The previously added checksum-only LF normalization did
not cover other pinned text assets.

`.gitattributes` now pins LF for this candidate's `platformio.ini` and
firmware source, preserves exact bytes for its qualification JSON and
checksum sidecar, and marks the firmware image binary. The tracked lifecycle
paths report the intended checkout attributes. Focused lifecycle runner tests
pass **9/9** locally and `git diff --check` passes. No board, port or RF action
occurred. This correction is uncommitted at this checkpoint; commit and push
it, require all seven workflows to pass on the new exact head, then make a
fresh A/B/C identity/status/off preflight before the single bounded run.

The operator has already confirmed 31 cm antenna-centre spacing, 29 cm PCB
edge gap and common trace direction. Do not ask for those values again.

## Current checkpoint — 2026-12-02 22:47 UTC

### Objective and completed physical batch

Continue acquisition research by integrating the isolated delayed-readout
diagnostic into the protected one-shot runner. The preceding RAWBURST 0.1.9
snapshot smoke is complete and preserved under
[`rawburst019snapshot-smoke-20261202T2217Z`](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2217Z/).
The post-CI identity/status/off preflight at 22:17:09 UTC passed, and the
runner completed at 22:17:32 UTC with overall **PASS**. One source event and
one receiver GO were attempted and acknowledged, each exactly once. No retry
is eligible for that consumed run.

Board B/COM12 supplied one fixed 30 ms channel-1 nominal 2412 MHz
`RAWBURST_WINDOW`; Board A/COM21 acquired one 1,024-word RAW32 frame. Board
C/COM24 stayed in its prior off state. The payload is 4,096 opaque bytes,
CRC32 `5E24D678`, SHA-256
`438F07CAC7530FB8C64094F076DAA4EC8B09F73181F6848105B36EC7BB12B932`; the
4,747-byte frame SHA-256 is
`6B496C002A1CB5BBD5F49621A6F0BAE20E3D933230185CACA051D68ED521FA60`. The
READY-to-GO interval was 386.4937 ms against the fixed 500 ms gate.

Acquisition integrity **PASS** (framing, count, CRC, identity and target
integrity fields). The snapshot-read stability gate **PASS** (prefix checks
before and after radio-off, saved-copy CRC before/after, tail and guard at the
recorded points). Source gate **PASS**, including the pre-GO live gate and
host admission estimate; it does not prove exact RF/sample overlap. Independent
byte-level audit by a separate read-only verifier matched the frame/payload,
CRC and hashes without unpacking values. Its [durable audit receipt](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2217Z/independent-byte-audit.json)
can be reproduced with the standard-library [verifier](../tools/verify_rawburst019snapshot_bytes.py).
These gates do not establish ADC/IQ
semantics, exclude transient writes that revert between read points, or
calibrate RF output, carrier or sample rate.

Board A was restored and read back to the exact prior 284,304-byte RAWBURST
0.1.3 application image, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`.
Runner restoration and final A/B/C radio-off checks all **PASS**;
`restore_required=false`. The closeout profiles were A/COM21 RAWBURST 0.1.3
at 80 MHz, B/COM12 TX 0.1.18 stopped, C/COM24 RAWBURST 0.1.5 at 160 MHz.
COM28 remained unmatched/unopened; COM16/COM27 and every S3 endpoint were
untouched. The separate 22:02 host-gate failure and its recovery preflight
remain preserved as **FAIL before target action** followed by recovery **PASS**.

The candidate image was 288,288 bytes, SHA-256
`C7C46B4B25A41032EFF8C5AF034C39D20B271337BA34C781E6F613D92AF28C4E`, from
the 37-test clean-source qualification receipt
`282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795`.
All seven triggered hosted workflows pass on `96cab9726c55728d8b79fcc787dccb6ecd69a3ae`;
all seven also pass on verifier commit `e4a5461a7767c3668291ff32d10fb233621f5972`.
The local full suite had passed 1,545 tests before the four baud regressions;
the post-fix focused 37-test set, Python compilation and artifact checks pass.
The independent frame/payload verifier passes 12 synthetic positive and
negative tests and the retained physical receipt. It requires exact ordered
READY/END fields, type-checks receipt values, parses exact stop tokens, and
checks both image readbacks against the pinned Board A image. Its receipt
assertions remain explicitly distinct from independently measured facts.

An isolated delayed-readout target is now **TARGET-BUILD / NOT-RUN**. Source
commit `8f2de5fc374aac932a3b66c387afe5cdae6f7259` adds same-buffer prefix,
tail and guard rereads at fixed 10 ms and 100 ms offsets after `radioOff()`;
target-local `micros()` offsets are recorded (not an independent timebase
calibration), and current acquisition/snapshot gates remain unchanged.
Seven focused target/gate tests pass. The clean-input build receipt
`2F9D9BE125A843FDC1F2CABC82AF5877F40151FE9B3687BA98E34CE87B35F9B0` binds
the 289,936-byte image SHA-256
`FC4B056965DC9D07BCA51F9159B51CC287377A8BB9121AF8A3140061D9DB9B81` and a
passing SRAM map SHA-256
`73757452DE21FE752BCF1AA93B6CEF3E0CDC8B4EA0436927434359188CE37E67`.
Qualification commit is `4933d593dfea34e6855a3ce9d45ebc1965ecb044`; no
device has received this candidate. Exact-head hosted CI is still pending.

### Next executable work

The physical runner still needs an explicit lifecycle profile, strict extended
trailer schema, separately reported delayed-read gate, candidate artifact pins,
safe-off recognition and restore-only support. Keep the snapshot.1 default
unchanged. Add focused fake-serial tests for delayed DATA header/natural stop,
one start/GO, lifecycle failure with restoration, and ambiguous GO with no
retry. After exact-head hosted qualification, take a fresh identity/status/off
preflight and use one newly authorized-by-command bounded event. Do not reuse
the consumed preflight or run an unbounded sweep.

### Layout and next physical comparison

The operator clarified adjacent boards have a **29 cm PCB edge gap** and
**31 cm antenna-reference center spacing**, with antenna traces pointing the
same direction; all board faces point down. Board B is M and is the proposed
fixed source; A/C at L/R are each 31 cm from its antenna center along the row,
with opposite bearings. The ceiling is artexed gypsum board; the steel tube
rail is reported 20 cm below the row. This confirms useful station geometry
but does not yet freeze it: the measurement tool/endpoints/resolution, bearing
and height datums, closest rail clearance, fixation/strain relief and USB and
high-current cable routes are still missing. The roughly two-amp parallel
lead is a possible fixed station condition, not an established interference
cause. The 48-bank A/C position crossover remains **NOT-RUN** until these
conditions are recorded. No retaping or unplugging is required merely to
continue offline work.

The 22:43 supplementary photos show taped ceiling locations, hanging leads and
a ruler on the lower trim/rail area. Its endpoints are not visibly aligned to
the PCB antenna reference centers, so the photos do not alter or independently
verify the user's already-confirmed 31 cm spacing; do not estimate it again
from perspective.

Preserve untracked `evidence/physical/tmpe80tztu4/`; never stage it. The Pico/
ESP8285 and all S3 hardware remain outside this continuation.

## Superseded checkpoint — 2026-12-02 22:10 UTC

### Objective and active batch

Continue the ESP8266 acquisition campaign after repairing a legacy-profile
guard exposed by the first RAWBURST 0.1.9 snapshot smoke attempt. The exact
candidate head `7108bc7367d98cfafa37230aa6b20e8f0dfe3b2d` passed all eight
hosted push/PR workflows; the full local suite passed 1,545 tests. The fresh
21:58:11 UTC status/off preflight mapped L=A/COM21 (RAWBURST 0.1.3, 80 MHz),
M=B/COM12 (TX 0.1.18 stopped), R=C/COM24 (RAWBURST 0.1.5, 160 MHz); all
three were radio-off. COM28 remained unmatched/unopened and COM16/COM27 were
not opened.

The attempt at
[22:02 UTC](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2202Z/run-receipt.json)
failed before Board A image readback, install, capture or TX. The host runner
incorrectly required an INFO `serial_baud` field that the known 0.1.3 firmware
does not emit, so it also refused its Board A OFF operation. The dedicated
[22:02:04 recovery preflight](../evidence/physical/esp8266-ceiling-line-20261202/preflight-recovery-20261202T2202Z/collection.json)
then positively reidentified A/B/C and passed centered/radio-off checks on
all three. No source-start command was issued; preserve both receipts and do
not treat the failed runner's all-off gate as a pass.

Local code accepts a missing reported baud only for Board A RAWBURST 0.1.3
when the host selected its known 115200-baud profile. A present wrong baud or
missing baud on another profile still fails closed. The fix and four regressions
are committed locally in `1ac1641`; 37 focused snapshot/build tests pass. The
new clean-source build receipt records that commit with 37 tests and a passing
map. Its SHA-256 is
`282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795`, and the
builder SHA-256 remains
`5230C74F926A99026544493C05F1819790B5871F8A255A57E5A57EFACAF4B66A`. The
smoke runner is repinned locally; its artifact gate, CLI help, Python
compilation and `git diff --check` pass. The receipt/runner pin batch is not
yet committed or pushed. Commit it, push both changes, and wait for every
exact-head workflow. Then collect a fresh status/off preflight and make one
actual bounded 30 ms source event with one opaque 1,024-word Board A capture.
Do not retry after a source-start attempt.

The isolated snapshot image remains 288,288 bytes, SHA-256
`C7C46B4B25A41032EFF8C5AF034C39D20B271337BA34C781E6F613D92AF28C4E`; its
cross-host layout fix passed exact-head CI. The checks compare the source
prefix at two read points, saved-copy CRC before/after `radioOff`, unused tail
and guard sentinels. PASS will establish agreement only at these read points;
it will not exclude transient changes between them, assign ADC/IQ semantics or
calibrate sample/RF rate. A specialist recommends, after this smoke, an
isolated successor with fixed 10 ms and 100 ms post-off rereads and timing
receipts while keeping the current gates unchanged.

The user confirmed 31 cm adjacent Wemos antenna-reference spacing, 29 cm PCB
edge gap, faces down and common antenna direction. The rail's nearest antenna
clearance, measurement endpoints/method, bearing/height references, fixation,
USB paths and close parallel couple-amp power-lead path remain unrecorded.
The 48-bank A/C crossover is useful because it crosses the earlier A/C score
split with position, but stays **NOT-RUN** until those station conditions are
measured and fixed. Preserve untracked `evidence/physical/tmpe80tztu4/` and do
not stage it. Pico/ESP8285 and all S3 boards remain outside this continuation.

## Superseded checkpoint — 2026-12-02 21:51 UTC

The cross-host qualification fix and runner artifact pins were committed and
pushed at `7108bc7`, after the 21:51 checkpoint. Exact-head hosted jobs and the
1,545-test local suite subsequently passed. The first physical attempt exposed
the unreported legacy 0.1.3 UART baud field; see the current checkpoint above.

## Superseded checkpoint — 2026-12-02 21:16 UTC

The 21:16 checkpoint recorded L=A, M=B, R=C from the 20:39 profile/off
preflight; adjacent operator-reported antenna-reference centers at 31 cm,
29 cm PCB edge gap, all faces down and common trace direction; and the still
incomplete rail/cable/fixation record. It selected a one-shot RAWBURST 0.1.9
snapshot diagnostic using one explicit fixed 30 ms Board B channel-1 source
event and one opaque 1,024-word Board A capture. The image was 288,288 bytes,
SHA-256
`C7C46B4B25A41032EFF8C5AF034C39D20B271337BA34C781E6F613D92AF28C4E`; the
linked map reported 47,336 bytes RAM. The uncontrolled source-off capture had
already been excluded after review of the ambient-traffic restriction. At
that checkpoint the build receipt still recorded uncommitted source; initial
focused results were 21 implementation/parser/runner tests and 8 builder
tests. The later review identified and fixed the final-status recovery gap and
added production serial-abort coverage, as recorded in the current checkpoint.

## Superseded checkpoint — 2026-12-02 20:40 UTC

### Objective and next experiments

Continue experimental ESP8266 receiver/acquisition work. The highest-value
physical experiment remains the existing 48-bank A/C receiver-by-position
crossover, which separates the earlier A-versus-C source-association split
from receiver identity versus receiver station. The user has now mapped the
ceiling positions by reconnecting the mounted boards in order: **L=A, M=B,
R=C**. Board B is at the middle source station; L/R are the two receiver
stations. The crossover is still **NOT-RUN** because the 31 cm measurement is
PCB-center to PCB-center and antenna-reference distance, yaw, rail clearance,
cable paths and fixation remain unrecorded. Do not infer antenna geometry from
the PCB centers.

In parallel, an isolated RAWBURST 0.1.9 post-radio-off snapshot diagnostic has
passed local parser tests (14), target build and linked SRAM-map qualification.
Image SHA-256 is
`C7C46B4B25A41032EFF8C5AF034C39D20B271337BA34C781E6F613D92AF28C4E`;
image size is 288,288 bytes and RAM use is 47,336 bytes. A specialist is
implementing a fail-closed one-shot runner and recovery tests. The target has
not been flashed or run. After exact-head qualification, the planned first
physical check is one no-external-source 1,024-word capture on A to exercise a
nonempty tail check; it will report acquisition integrity separately from
snapshot agreement at the observed read points. It will not assign sample
semantics or exclude transient changes that revert.

### Devices and last verified state

The user reconnected the boards one at a time from left to right. Fresh
firmware-profile queries and the 20:39:39 UTC status/off collection identify:

| Position | Alias | Port | Profile | Last status |
|---|---|---|---|---|
| L | A | COM21 | RAWBURST 0.1.3, 80 MHz, host 115200 | centered/radio-off |
| M | B | COM12 | TX 0.1.18, host 115200 | stopped/radio-off |
| R | C | COM24 | RAWBURST 0.1.5, 160 MHz, host 460800 | centered/radio-off |

The [fresh preflight](../evidence/physical/esp8266-ceiling-line-20261202/replug-preflight-20261202T203938Z/collection.json)
passed all three profile and safe-off checks. It performed no capture, flash
write or source start. COM28 remained unmatched and unopened; COM16/COM27 were
not opened. A useful identity caveat was observed: the Windows CH340 hardware
IDs include a `LOCATION` field but no `SERIAL` field, so their hashes identify
USB paths, not ESP8266 boards. COM12 reports Board B firmware while its path
hash matches an older C receipt. Use ordered physical connection plus live
firmware profile to assign L/M/R; do not infer board ownership from COM or USB
path hash alone.

### Current setup and next action

Operator report: three boards taped to an artexed gypsum ceiling, 31 cm
PCB-center spacing, all faces down; a steel-tube rail is 20 cm below the row.
The close parallel power lead carrying roughly a couple of amps remains
uncharacterized. The [position map](../evidence/physical/esp8266-ceiling-line-20261202/position-map-20261202T2039Z.json)
and [rig note](esp8266-crossover-rig-20261202.md) preserve the limits. Before
freezing the crossover, obtain antenna-point distances (or explicitly retain
PCB-center distances with antenna offsets unknown), common yaw/antenna-axis
orientation, actual rail clearance, cable/power-lead routes, and repeatable
fixation. Keep P1/P2 as station bundles; no RF calibration is implied.

The previous no-RF serializer canary failed before CANARY/capture, was restored
exactly, and all three radios were off afterward. Its corrected serial-open
path and the TX021 exact-plan hash exception are pushed at `9a3770a`; all
triggered exact-head push/PR workflows now pass. No S3 or Pico work is part of
this continuation. Preserve untracked `evidence/physical/tmpe80tztu4/`; do not
stage it. Current uncommitted snapshot files remain under review.

## Superseded checkpoint — 2026-12-02 19:46 UTC

### Objective and next experiment

Continue experimental ESP8266 receiver/acquisition work with independently
checked firmware, host tools and physical evidence. The no-RF RAWBURST 0.1.9
serializer canary has one failed physical attempt caused by host/target startup
synchronization; firmware restoration and all-board radio-off checks passed.
The host synchronization fix is implemented, locally qualified and passed its
exact-head canary workflow. Retry the canary once after the operator confirms
the boards and nearby power lead have settled, beginning with a fresh committed
identity/status/off preflight. The larger physical priority remains the
measured-layout 48-bank A/C receiver-by-position crossover; it is NOT-RUN until
actual geometry and the station environment are recorded and frozen.

### Devices and last verified state

At 19:18:04 UTC after canary restoration: A/COM21 was RAWBURST 0.1.3 at
80 MHz, B/COM24 was stopped TX 0.1.18, and C/COM12 was RAWBURST 0.1.5 at
160 MHz. The failure run recorded each radio off; A's exact 0.1.3 app image
readback matched SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`.
These are last-run locators, not permanent identities. The user may now move
the boards/cables and may unplug one ESP8266 to fit a longer USB cable, so do
not open serial ports until they confirm the layout is settled. Reidentify all
boards after reconnect; COM locators may change. S3 endpoints and the Pico/ESP8285 remain unused and outside scope;
the Pico cable is free. Additional boards remain outside scope pending positive
identity and authorization.

### Canary attempt and correction

The status-only preflight is
[`preflight-20261202T1908Z`](../evidence/physical/rawburst019canary/preflight-20261202T1908Z/collection.json).
The first one-shot attempt is recorded in
[`run-state.json`](../specimens/rawburst019canary/runs/board-a-target-20261202T1916Z/run-state.json)
and its byte-preserved transcript. Target image write/readback passed, but the
runner timed out: opening the Windows pySerial port applied default DTR/RTS
control-line states, resetting Board A; the only host payload was `INFO?\n`,
which arrived before the centered/off READY banner. No CANARY was sent, no
capture or custom TX occurred, and no RF stimulus was used. Board A's original
image was restored and read back exactly; final A/B/C radio-off checks passed.

The host fix sets DTR/RTS false before opening the port, waits for READY before
INFO, and sends CANARY only after a valid centered/off INFO response. Startup
bytes remain in the transcript; no command retry was added. Tests simulate
delayed READY and a target that discards pre-READY commands. The target image
remains 287,616 bytes, SHA-256
`5D24832244400CCE9C15665C880E0F372FA794C9442DE0B7D06A5B21FB98B1A0`; its
linked map gate passes. The latest exact-head RAWBURST 0.1.9 workflow on commit
`67c60aed5be641cf39046a5a5aa937007dc78518` passed. The retry has not run.

### Station layout and interpretation

The user reports the boards hang on wires and supplied a photo reporting about
35 cm between boards, with arrows for facing. The measurement endpoints remain
unclear. The photo appears to show different heights/orientations and a nearby
metal curtain rail/eyelets. It is a provisional observation, not frozen
geometry. A very close, parallel power lead carrying roughly a couple of amps
was also reported; its AC/DC type, voltage, exact current, switching content,
route and distance from antenna references are unmeasured. Record both the
metalwork and power lead as station context, not established interference
causes. The user can reroute existing leads/boards while plugged in; wait for
confirmation before fresh status preflight. See the design-only
[crossover fixture](esp8266-crossover-rig-20261202.md). Geometry schema `/2`
and crossover plan `/4` now bind Board B height, orientation, cable route,
nearby conductors and fixation as well as receiver positions. The symmetric
P1/P2 layout remains a proposal, not measured geometry. A 35 cm source-to-
receiver antenna-reference radius is usable if that is what the measurement
means; keep S/P1/P2 at one height and receivers at one consistent orientation.
P1/P2 contrasts are station-bundle comparisons, not pure translation effects.

Acquisition integrity, controlled-source association and calibrated
interpretation remain separate gates. Host command cadence does not calibrate
the sample clock. Previous source-association failures remain failures; the
crossed receiver/position experiment is intended to distinguish receiver
identity from position after the setup is measured.

### Exact repository state

Branch `campaign/initial-implementation`, HEAD
`67c60aed5be641cf39046a5a5aa937007dc78518`; PR #16 stays open Draft/HOLD.
The canary physical attempt is **FAIL / restored**, retry **NOT-RUN**. The
full suite passed 1,506 tests before the latest host-path normalization; 30
root canary/build/runner tests and 42 crossover tests pass at the current
head. Exact-head canary workflow 46953849908 passed. The current
untracked `evidence/physical/tmpe80tztu4/` is pre-existing and must be preserved.

### Immediate execution sequence

1. Wait for user confirmation that cable/boards are no longer moving.
2. Re-enumerate and positively match A/B/C, then make and commit a fresh
   status-only radio-off preflight. Do not reuse the consumed 19:08 preflight.
3. Run the corrected no-RF one-shot on A, verify CANARY payload/count/CRC and
   trailer, restore the exact 0.1.3 image, and verify all three boards off.
4. Update evidence, roadmap, issue #1 and PR #16. Then use actual measured
   geometry to freeze and run the existing receiver/position crossover.

## Superseded detailed checkpoint — 2026-12-02 18:52 UTC

The new offline [`RAW32 lag-structure analyzer`](../tools/analyze_raw32_lag_structure.py)
measures exact-word recurrence and bit-change distributions at word-index lags
1–64 without assigning physical time or sample meaning. Its receipt-validated
[eight-capture acqdiag-v2 report](../evidence/derived/raw32-lag-structure-acqdiag-v2-20261202.json)
has report SHA-256
`14ADCDCE23BB80F9AC965AC25A0AB072D2C11FD937E47D6F450296A19D5DDF17`. Lag-1
exact match fractions were 0.765/0.663 for A active, 0.162/1.000 for C active,
0.006/0.096 for A source-off, and 0.122/0.029 for C source-off. The 1.000 C
active record is constant. These descriptive results do not change the earlier
source-association **FAIL**.

Source inspection and a synthetic canary regression localize the upper-word
pattern before host replay: the acqdiag-v2 plan pins RAWBURST 0.1.9 source
SHA-256 `21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D`,
whose capture copy is unmasked and whose RAW32 CRC/serializer processes all
four bytes. The new test exercises upper values `0x000`, `0x003`, `0x5AA`,
`0xA55`, and `0xFFF` through host capture/replay/inspection; CAP20 remains the
separate masked path and the chosen decoder depends on low 20 bits only. The
physical captures' upper word `0x003` differs from the verified `0x5AA`
prefill, but its producer-level physical meaning remains unknown. See the
[research note](raw32-lag-structure-20261202.md) and
[representation audit](raw32-word-representation-audit-20261202.md).
The completed 32-capture RAW32 0.1.8 screen crossed both `0x5AA` and `0xA55`
with two receivers and source-off/bounded-active conditions; all 65,536 words
had upper value `0x003`, with integrity **PASS** and prefill-follow **FAIL**.
The 0.1.8/0.1.9 exact capture-copy, four-byte CRC, and serializer comparison
shows no relevant transport change; 0.1.9 only moves prefill/readback into its
PREPARE/GO lifecycle. A repeat two-prefill sweep is therefore not selected.
See the [cross-version audit](raw32-prefill-cross-version-audit-20261202.md).
The distinct 36-bank PBUS gain-step analyzer now adds sparse upper-12-bit
histograms per capture and by gain/source-state cell, covering all 2,048 words
including row 31. Its independent verifier recomputes those bins from payload
bytes and rejects altered histogram output. The report schema is `/2`; the
fixed endpoint and source-association rules are unchanged and remain separate
from the descriptive histograms. Eighty-five focused tests pass, and an
independent review found no difference to the previous gate outputs across 15
synthetic cases. Any future gain-step preregistration must be refrozen against
the updated analyzer/verifier hashes. The gain-step physical experiment remains
**NOT-RUN** pending measured layout.

The isolated RAWBURST 0.1.9 radio-off serializer target canary is implemented
and target-built. It synthesizes a five-word payload with varied upper 12 bits
on Board A only, sends it through the production RAW32 serializer, and then
restores the exact prior 0.1.3 app image. Its one-shot runner verifies A's
current app bytes against the exact pinned 0.1.3 image before any flash write;
a mismatch fails before install or restore and preserves the existing app. The
runner restores after any attempted install, supports restore-only recovery,
and finishes with A/B/C off checks. Focused tests pass 24/24 and the current
full local suite passes **1,498 tests**. The linked map gate passes. The build
was rebuilt cleanly from source commit
[`5af5b04`](https://github.com/techrote/SDR8266/commit/5af5b045d11b81afb61ec239bc1dc433d1a5f38c)
and its durable image, checksum, map, and build receipt were committed in
[`4f53f7e`](https://github.com/techrote/SDR8266/commit/4f53f7e3da5d341387ed0e527376088a9747d53c).
The 287,616-byte image SHA-256 is
`5D24832244400CCE9C15665C880E0F372FA794C9442DE0B7D06A5B21FB98B1A0`; the
build receipt SHA-256 is
`B03D5DDF6BEA9D9B726CD7D0CE5F70CCA14EB8F696D8B34522B6024343AFF23A`, reports
`source_worktree_clean=true`, and pins PlatformIO 6.2.0, ESP8266 platform
4.2.1, Arduino framework 3.30102.0, GCC 10.3.0 and esptool 4.14.0. The linked
map receipt SHA-256 is
`3E580AC0F17A8C78A5F69C34382061CF52AC65368C6C9560AC28FFD2AA9C5057`.
These are target-build/layout results, not target execution. No device has
been opened for this canary; push and qualify the committed head, then collect
a new committed status-only preflight before the one-shot.

After the user reported reconnecting the boards, non-invasive CH340 USB
fingerprint matching maps A/B/C to current locators COM21/COM24/COM12. No
serial port has been opened in this resumed round, and firmware/radio status
has not been freshly queried. The last formal A/B/C status/off collection was
17:56:43 UTC and is stale. COM16/COM27 remain excluded; no S3 or Pico endpoint
was opened. Other boards mentioned by the user remain outside the active
physical scope until their family and identity are positively established.

The user describes the current boards as hanging on leads about 30 cm apart
and asked for a more repeatable setup. A design-only fixture note proposes a
600 × 600 mm nonconductive base, fixed Board B source point, and symmetric P1/P2
receiver marks at a nominal 300 mm radius; the values are not measurements and
must not be used to freeze the plan. See the
[fixture design](esp8266-crossover-rig-20261202.md) and its
[top-view drawing](figures/esp8266-crossover-rig.svg). The next geometry step
is to build and measure this fixture, then enter actual antenna-reference
distances, bearings, heights, yaw, cable routes, nearby conductors and fixation
in a successor plan. Peer review confirmed the coordinate math but found that
the current geometry schema has no structured Board B height, yaw or cable
route fields. Version that schema and bind the source fields before freezing a
plan. Interpret P1/P2 as station bundles (position, bearing, cable path and
local room), not pure translation. Keep conceptual P0 outside the current
three-board plan.

The read-only source audit also identified a distinct future acquisition gate:
RAWBURST 0.1.9 reads the mapped capture window once into saved words, verifies
the copy and serializes it, but does not reread that window after capture. A
streaming second read with mismatch count and CRC could qualify snapshot
stability without assigning sample semantics. This is a secondary next
implementation after the active canary/gain-analysis batch; the 48-bank A/C
position crossover remains the highest-value physical experiment.
All six applicable exact-head push jobs pass on
[`1e8068f`](https://github.com/techrote/SDR8266/commit/1e8068fbf92741df5c22bf328e8aafab5a83b717):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46934632793),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46934632747),
and [RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46934632737).
Long-code-bank qualification was path-filtered and did not trigger.

The Windows Workbench now has a separate **Words…** viewer for validated
`.raw32` captures. It rereads the payload and receipt, binds the view to both
SHA-256 values, and shows little-endian 32-bit words with zero-based file
indices, hex values, and explicitly opaque bit context. It is modeless,
hideable, paged, and disabled for CAP20/CF32/synthetic data. The change is
[`1f7e3ad`](https://github.com/techrote/SDR8266/commit/1f7e3add5c806fb66efc1cb65bcba6fa17bcc536).
Its six exact-head hosted jobs pass: [broad qualification](https://github.com/techrote/SDR8266/actions/runs/46932487431),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46932487363),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46932487472).
The canary-specific runner, build-receipt and firmware wiring suite passes
24 tests, and the current full repository suite passes **1,498 tests**.
`compileall`, `py_compile`, and `git diff --check` pass. The Workbench’s real-Tk
test covers both standard and minimum windows, paging, hide/reopen, on-screen
geometry, no modal grab, and unchanged plot bounds. The standalone CAP20 layout
qualifier also passes. Screenshot-level inspection was not available because
the Windows computer-use kernels failed to initialize; geometry and widget
behavior were still executed locally. No serial ports, audio, boards, or radios
were used for this software batch.

The **next physical priority is the existing 48-bank A/C receiver-by-position
crossover**, which addresses the unresolved receiver-versus-placement cause of
the earlier source-association **FAIL**. That pilot passed integrity and
restoration, while A passed 4/4 active cells and C 0/4; receiver identity was
not crossed through two positions. The later 14-capture COM12/COM24
phase-slope screen used different firmware and clock settings and does not
resolve that confound. The crossover keeps the fixed scorer and tests A/C at
both measured P1/P2 positions around fixed Board B, with separately reported
cells, balanced source-off and ARM-only controls, first-failure stop, exact
restore, and independent replay. Its 16 bounded source starts reserve at most
49.6 seconds of commanded duration. It installs the same pinned BANK32-0.1.2
receiver image/settings on both A and C (80 MHz/115200 baud/channel 1/zero RX
offset), then restores the exact previous images; the pilot install receipt
confirms both target image readbacks. It remains **NOT-RUN** until actual P1/P2
layout is measured and recorded.

The crossover geometry contract is now versioned: plan `/3`, geometry `/1`,
and position-record/placement-confirmation `/2`. It binds source/receiver
reference points; bearing, shared height and orientation conventions; measured
distance and method; cable route; nearby-conductor status/description; and
placement fixation. The runner carries the full geometry and digest into each
block receipt, while the analyzer and independent verifier check that record
against the plan. The old `/2` plan is rejected by design; no such plan was
frozen, and historical capture evidence is unchanged. Exact-head hosted CI
passed all six applicable jobs on
[`02af7a2`](https://github.com/techrote/SDR8266/commit/02af7a2de45107ebb20b7fc8df41839767c4aa9f):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46933161042),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46933160982),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46933160993).
The long-code-bank workflow was path-filtered and did not trigger. The new
[issue update](https://github.com/techrote/SDR8266/issues/1#issuecomment-7353350000)
and [PR #16 update](https://github.com/techrote/SDR8266/pull/16#issuecomment-7353351493)
record both software batches and the next physical gate. PR #16 remains open,
Draft/HOLD, and unmerged.

The 36-bank PBUS gain-step comparison remains a distinct, lower-priority
question about lane-code support versus receiver profile; its selector smoke
passed, but the sample comparison remains **NOT-RUN**. It cannot replace the
position crossover for source attribution. Board A/B/C passed a fresh
identity/status/off preflight at 17:56:43 UTC after the user reconnected them;
the [receipt](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T1756Z/collection.json)
has SHA-256 `A47A0E28AC2694F1E20E000603CD466443D801E69D39A0D7F8F875D1C8DD6EAF`
and maps A/COM21 to RAWBURST 0.1.3, B/COM24 to stopped TX 0.1.18, and C/COM12
to RAWBURST 0.1.5, with all three software-reported centered/stopped and
radio-off. COM28 remained unmatched and unopened. No capture, flash, TX start,
or RF stimulus was used. Refresh identity/off again within 30 minutes of plan
freeze, after measured geometry is supplied. Do not infer placement from
earlier runs.
COM16/COM27 and all S3 endpoints remain outside scope. The Pico/ESP8285 was
not used; its cable remains free.

## Latest reconnect and implementation checkpoint — 2026-12-02 16:26 UTC

After the user reconnected the boards, fresh PnP fingerprints were matched
against the saved A/B/C USB identities. The status-only
[preflight](../evidence/physical/raw32-gain-step-20261202/preflight-user-reconnect-20261202T162646Z/collection.json)
passed at 16:26:56 UTC: Board A/COM21 is RAWBURST 0.1.3 at 80 MHz, Board B/COM24
is stopped TX 0.1.18, and Board C/COM12 is RAWBURST 0.1.5 at 160 MHz. All three
reported centered/stopped and radio-off. COM28 is unmatched and was not opened.
COM16/COM27 and all S3 endpoints were left unopened. The Pico/ESP8285 was not
used; its USB cable is free. No capture, flash, or RF stimulus occurred.

The new offline
[RAW32 word inspector](../tools/inspect_raw32_words.py) analyzes exact
receipt-validated words without assuming a sample format. Its retrospective
[eight-capture report](../evidence/derived/raw32-word-inspection-acqdiag-v2-20261201.json)
SHA-256 `E9F45C88A93AFC25BB29FD6823E8DF1B092B693A8CA7628D6F5129B4DA395059`
reproduces the `0x003` upper-word pattern and the single constant Board C
active record already present in the persistence audit. The original source
gate result is unchanged. The active research write-up is
[here](raw32-word-inspector-20261202.md).

Independent standard-library replay matches every report hash, CRC, word
histogram, bit-plane count, run summary and pairwise contrast. Seven focused
inspector tests and all 1,455 repository tests pass; `compileall` passes. The
CLI collision guard rejects report paths equal to a capture payload or
sidecar. Exact-head hosted push CI passed all six jobs across the broad,
RAWBURST 0.1.8 and RAWBURST 0.1.9 workflows on commit
[`7f5c686`](https://github.com/techrote/SDR8266/commit/7f5c6866a2de52a81278dc4d15ab96dda044a676):
[broad](https://github.com/techrote/SDR8266/actions/runs/46928393015),
[0.1.8](https://github.com/techrote/SDR8266/actions/runs/46928393013), and
[0.1.9](https://github.com/techrote/SDR8266/actions/runs/46928392938). The PR
check page shows all six host/firmware contexts passing. The long-code-bank
workflow was path-filtered and not triggered by these changes. The mission
[issue update](https://github.com/techrote/SDR8266/issues/1#issuecomment-7352534729)
and [PR #16 comment](https://github.com/techrote/SDR8266/pull/16#issuecomment-7352535228)
are posted. PR #16 remains open Draft/HOLD and unmerged.

The 36-bank gain/source experiment remains **NOT-RUN** because the measured
fixed-layout record is still missing. Do not infer antenna geometry from prior
runs. Once the measurements are available, refresh the status/off preflight
within 30 minutes of freezing the plan, then run the existing frozen analysis
and independent verification. Continue offline implementation and saved-data
work while the layout input is pending.

## Separate candidate — isolated BANK32 gain-step experiment — selector smoke PASS / 36-bank capture NOT-RUN

The current question is whether readback-verified receiver PBUS profiles 0, 1,
and 2 change observed RAW32 lane-code support beyond the signed-9 interval
under one fixed controlled source. The upstream signed-10 decoder is a
convention; the captured words' analog source and effective width remain
unknown. This experiment can challenge invariant signed-9 support. It cannot
identify ADC provenance, clipping, calibrated gain, RF level, or sample-clock
rate.

The 36-bank implementation is in
[`specimens/rawburst019gainstep`](../specimens/rawburst019gainstep/),
[`preregister_raw32_gain_step.py`](../tools/preregister_raw32_gain_step.py),
[`run_raw32_gain_step.py`](../tools/run_raw32_gain_step.py),
[`analyze_raw32_gain_step.py`](../tools/analyze_raw32_gain_step.py), and
[`verify_raw32_gain_step.py`](../tools/verify_raw32_gain_step.py). Four seeded
randomized blocks each contain all three gains crossed with source-off,
ARM-only, and bounded-active. Each cell has four banks. The source is Board B
at its fixed 2.412 GHz long-code profile; receiver Board A stays at channel 1,
80 MHz, 115200 baud, and a fixed physical location. Board C is status-only and
never flashed. The maximum is 12 active starts × 3.1 s = 37.2 s commanded
duration. The plan is not frozen and no capture has been made. The candidate
image was flashed to Board A only for a geometry-free source-off selector
smoke and was restored by exact application-image readback.

The fixed endpoint discriminator counts either 10-bit lane when bit 9 differs
from bit 8 on rows 0–30 (3,968 lane codes per bank); row 31 is excluded. A
candidate gain needs hits in at least two of four active banks, clean matched
controls at that gain, a fully clean gain-0 baseline, and zero endpoint codes
in all 24 source-off/ARM-only controls across the experiment. A separate fixed
zero-lag source-association gate requires all four active scores at or above
0.80 and all eight same-gain controls below 0.80. The 0.80 threshold is
synthetic-method-qualified only. A combined result requires both gates at the
same gain plus all 36 integrity and source-event checks. Any missing gate
remains INCONCLUSIVE; no threshold or analysis window changes after capture.

Candidate `BANK32-GAIN-0.1.0` has source-inspected radio-off startup, adds no
transmit path, defaults to profile 0, and verifies exact PBUS/layout readbacks
for explicit `INIT` profile selection. It is isolated from the historical
BANK32-0.1.2 source.
The local image is 292,224 bytes, SHA-256
`34E9A48AF9775C2921A40073F4C7BE5E847E55C0EE2AB10B5565B231741E24F6`; target
build and map gates pass. The reproducible build is bound to implementation
commit `d767328`.

**Completed selector smoke — PASS / restored.** After exact-head CI passed on
`e6f35425bf49c53f31b9a214774b796a6720bb89`, fresh preflight at 15:18:30 UTC
reidentified A/COM21 as RAWBURST 0.1.3, B/COM24 as stopped TX 0.1.18, and
C/COM12 as RAWBURST 0.1.5; all three were centered/stopped and radio-off.
COM28 was unmatched and not opened. The runner verified A's initial
284,304-byte 0.1.3 application readback, flashed only A with the exact
292,224-byte candidate, and passed INIT/INFO readback for profiles 0/1/2.
The fixed PBUS fields were `gain_pbus_b2_a1=454` and
`gain_pbus_b3_a1=0`; `gain_pbus_b3_a2` was 6/14/22; the layout readback stayed
`50462976`. Each profile ended OFF. There was no capture, TX ARM/START, or RF
stimulus. The runner restored exact A 0.1.3 and final OFF checks passed on
A/B/C. This establishes selector/runtime readbacks only; it does not show that
sample codes change or measure RF output. The [batch manifest](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/batch-manifest.json),
[raw smoke receipt](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/selector-smoke.json),
[restoration receipt](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/restoration.json),
and [fresh preflight](../evidence/physical/raw32-gain-step-selector-smoke-20261202/preflight-20261202T151820Z/collection.json)
record the run.

The current local tree passes all 1,433 unittest tests, Python `compileall`,
`git diff --check`, and the eight-input receipt/build hash cross-check. The 13
focused selector recovery tests also pass.

**Implementation correction:** pushed commit `15d5773` placed the new build
environment and gain code in the frozen historical long-code runtime. Exact
hosted CI then failed existing source-hash and saved-synthetic-receipt checks.
Commit `d767328` restores that runtime's source/configuration to the `77b20d1`
blobs and compiles the candidate from its own specimen. The old image remains
bit-identical. Local compileall, all 50 focused gain-step tests, all 1,399
repository tests, and the candidate build/map gates pass. All eight exact-head
push/PR workflow runs (16 jobs) also pass on `d67f3dc`: [push broad](https://github.com/techrote/SDR8266/actions/runs/46893241140), [PR broad](https://github.com/techrote/SDR8266/actions/runs/46893254843), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46893240671), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46893254979), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46893241143), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46893254787), [push BANK32](https://github.com/techrote/SDR8266/actions/runs/46893241471), and [PR BANK32](https://github.com/techrote/SDR8266/actions/runs/46893254882). The BANK32 workflow compiles and tests the new analysis, runner, independent verifier, isolated target, and restored historical runtime. No board was flashed during the failed CI round.

The documentation/evidence follow-up [51c83f9](https://github.com/techrote/SDR8266/commit/51c83f9c7661954659a7649bd6e7e1d49e9393e8) passes all seven triggered workflows (14 jobs), including the [PR broad qualification](https://github.com/techrote/SDR8266/actions/runs/46895137044). Mission issue [#1](https://github.com/techrote/SDR8266/issues/1#issuecomment-7347649902) and Draft/HOLD PR [#16](https://github.com/techrote/SDR8266/pull/16#issuecomment-7347659048) have been updated. PR #16 remains open, Draft/HOLD, and unmerged.

Commit [69302a8](https://github.com/techrote/SDR8266/commit/69302a80e0fa932f58813d15b26d5908b48fba1c) records the corrected continuation actions and passes all seven triggered workflows (14 jobs). Commit [d0cd338](https://github.com/techrote/SDR8266/commit/d0cd338a0409392668ee1d443d59a8c4452e6e65) upgrades the gain-step preregistration to schema /2: measured layout is now a structured `--layout-json` input, stored in the immutable plan and validated independently by the runner and campaign verifier. All eight exact-head push/PR workflows (16 jobs) pass on d0cd338: [push broad](https://github.com/techrote/SDR8266/actions/runs/46899358380), [PR broad](https://github.com/techrote/SDR8266/actions/runs/46899377666), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46899358002), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46899377869), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46899357988), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46899377899), [push long-code bank](https://github.com/techrote/SDR8266/actions/runs/46899357992), and [PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46899377957).

Commit `f3482aa` adds a fixture-backed register/stack argument-flow audit against the pinned ESP8266 `libphy.a`. The static call path resolves to 20 conditional `ram_rfcal_rxiq` calls and up to 40 slot-18 callback calls if its runtime entry gate passes; the previous eight-call estimate is superseded. Runtime values, dynamic gates, and ordinary startup reachability remain INCONCLUSIVE. The callback must not be invoked from application firmware, and this does not establish that it supplies RAWBURST samples. See [the updated audit note](ram-rxiq-get-mis-audit.md) and [machine receipt](../evidence/offline/rx-iq-get-mis-abi-audit-20261201.json). The local full suite passes 1,408 tests, including 50 gain-step and 9 ABI-audit tests. The exact-head hosted workflow set for this continuation record is a required preflight gate.

**Previous identity and safe-off check — 2026-12-02 15:45 UTC:** the fresh
status-only [preflight](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T154455Z/collection.json)
reidentified Board A/COM21 as RAWBURST 0.1.3 at 80 MHz, Board B/COM24 as
fixed-profile TX 0.1.18, and Board C/COM12 as RAWBURST 0.1.5 at 160 MHz.
All three expected firmware profiles passed and all radios were verified off.
The check used no capture or RF stimulus. COM28 remains unmatched and was not
opened. COM16/COM27 and all S3 endpoints remain outside this continuation; the
Pico/ESP8285 was not used and its USB cable is available.

The earlier selector-smoke preflight and restoration receipts still establish
that A's exact RAWBURST 0.1.3 application image was read back after the gain
selector run. The new status-only preflight made no firmware changes.

**Independent smoke-evidence verifier — local PASS:**
[`tools/verify_raw32_gain_step_selector_smoke.py`](../tools/verify_raw32_gain_step_selector_smoke.py)
checks the committed smoke manifest hashes, all 14 prerequisite source hashes
at recorded HEAD `e6f35425`, the 30-minute preflight timing gate, Board A's
radio-off candidate status before INIT, profiles 0/1/2, no capture/TX, exact
restoration, and final all-off evidence. Its
[machine result](../evidence/offline/raw32-gain-step-selector-smoke-verification-20261202.json)
is PASS. Fifteen focused verifier tests and the 1,448-test repository suite
pass; `compileall` and `git diff --check` pass. Seven exact-head hosted
workflows (14 jobs) also pass on commit `0b42219`; the detailed run links are
in the [evidence record](../docs/EVIDENCE.md#bank32-gain-selector-smoke--pass--restored-36-bank-capture-not-run--2026-12-02).
The original smoke's initial/final
per-action safe-off wrappers contain A/B/C labels but omit their own USB
fingerprints; the verifier reports this limit and cross-binds those aliases
through the detailed preflight and pinned runner source.

**Separate offline PHY finding:** a pinned archive trace found only bit-18 and
bit-27 direct first-word mutations of `chip6_sleep_params`; both preserve the
RX-gain gate's bit 16. BSS is cleared before the conditional startup path into
PHY registration, so bit 16 is statically predicted clear if that post-clear
path reaches RX setup and no ROM/non-archive code changes it. Runtime path
reachability and RAWBURST provenance remain inconclusive. The
[dated audit note](ram-rxiq-get-mis-audit.md#bss-config-bit-16-writer-and-startup-trace--2026-12-02)
and [machine summary](../evidence/offline/rx-iq-config-bit16-static-trace-20261202.json)
preserve this separately from the selector smoke.

The earlier 14:31:54 UTC status/off preflight
[`collection.json`](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T1431Z/collection.json)
reidentified A/COM21 as RAWBURST 0.1.3, B/COM24 as stopped TX 0.1.18, and
C/COM12 as RAWBURST 0.1.5. All three expected profiles and safe-off checks
passed at that earlier checkpoint. It did not capture, flash, or transmit;
Board B's bounded safe-off returned `TX_STOPPED` with no prior active source.
This is a status snapshot,
not yet a frozen-plan preflight: retain it only if geometry is supplied and
plan freeze occurs within 30 minutes; otherwise collect a new one. The earlier
12:39:37 UTC receipt remains preserved. COM28 was unmatched/unopened.
COM16/COM27 and all other S3 endpoints remain outside scope and unopened. The
Pico/ESP8285 is unused and its USB cable is available.

**Implementation correction:** the real passing map receipt uses
`elf_sha256`, while its passing target-build receipt uses `target_elf_sha256`;
the freezer and independent verifier previously compared only the latter map
key and rejected this exact valid pair. Both now accept the two supported
aliases only when each present value is valid 64-hex SHA-256 and aliases agree.
They also require the target-layout schema, claim class, map PASS, nested
geometry PASS, and exact ELF digest. The physical runner rechecks the contract
before flashing. A regression calls the freezer against the actual committed
build/map receipts and rejects mismatched, missing, malformed, conflicting,
null, or nonpassing map metadata.

The geometry-free selector smoke is implemented in
[`run_raw32_gain_step_selector_smoke.py`](../tools/run_raw32_gain_step_selector_smoke.py).
It binds a fresh (<=30 minute) A/B/C identity/status-off preflight, checks
Board A's exact RAWBURST 0.1.3 app image before any write, flashes only A,
reads back profiles 0/1/2, keeps Board B at stopped TX 0.1.18 with status-only
checks during the selector sequence, and restores exact A 0.1.3 after every
target-flash attempt. It performs no receiver capture and issues no TX ARM or
START. Restoration permits A-only recovery, records missing B/C off checks as
failed, and continues restore when the pre-restore smoke receipt write fails.
The focused suite covers those recovery paths and pre/post off gates. At
historical head `2c42461`, the physical smoke was **NOT-RUN** pending exact-head
hosted CI and a fresh preflight. It is now complete and recorded above. The
then-current worktree passed 13 selector-smoke tests, 5 map-binding tests, the
1,433-test unittest suite, Python `compileall`, and `git diff --check`; those
software checks did not operate hardware.

**Next executable action:** do not freeze the 36-bank comparison until the
operator supplies the measured fixed layout:
Board B and A antenna reference points, distance and measurement method,
bearing convention, shared height datum, both board orientations, both cable
routes, nearby conductors (or explicit none-observed), and placement/fixation
procedure. Save it as `sdr8266-raw32-fixed-layout/1`; do not infer values from
the earlier pilot. Collect another identity-bound preflight within 30 minutes
of freezing that measured-layout plan. The one-shot runner then flashes and
restores A/B only, leaves C unflashed, and stops on the first failed gate.

Earlier dated sections below are retained as detailed history; the prior A/C
position crossover candidate is not the active next experiment.

## Superseded candidate — A/C receiver-position crossover implementation — local PASS / physical NOT-RUN

The long-code A/C pilot remains an acquisition/source-event/restoration
**PASS** with a fixed scientific-score **FAIL**: Board A passed 4/4 active
captures and Board C passed 0/4 under the unchanged zero-lag `|r| >= 0.80`
gate. This suggests either a receiver-specific response or a placement/path
effect; those explanations are still confounded. The endpoint replay correction
also established that `-256/+255` are signed-9-range boundaries under the
chosen upstream signed-10 decode, not signed-10 rails. Their physical source
and transformation remain unknown.

The balanced receiver-by-position follow-up is now fully implemented in
[`preregister_raw32_longcode_crossover.py`](../tools/preregister_raw32_longcode_crossover.py),
[`run_raw32_longcode_crossover.py`](../tools/run_raw32_longcode_crossover.py),
[`analyze_raw32_longcode_crossover.py`](../tools/analyze_raw32_longcode_crossover.py),
and [`verify_raw32_longcode_crossover.py`](../tools/verify_raw32_longcode_crossover.py).
It defines eight balanced assignment blocks and 48 banks (two receivers ×
source-off, ARM-only and bounded-active in every block), with four active
repeats in every receiver-position cell and a 49.6 s aggregate commanded
source-duration cap. A method review identified odd/even time-order aliasing
in strict alternation before any plan was frozen. Crossover/plan schema v2 now
uses a seeded, stratified randomized assignment sequence: two of each
assignment per four-block half, no run longer than two, and strict alternation
excluded. The exact sequence is fixed in the preregistration. It keeps
acquisition integrity, source-event eligibility,
position confirmations, fixed score, restoration and final safe-off as
independent gates. The operator token is required before a run; interruptions
permit restore-only recovery and never resume capture.

The final software snapshot passes 46 focused crossover/endpoint/ARM tests,
all four CLI help checks, compileall, `git diff --check`, and the complete
local suite: **1,349 tests PASS**. The independent adversarial source review
found no remaining plan, stopped-prefix, or recovery-helper blocker. The
crossover plan has not been frozen and no crossover capture has occurred. The
initial implementation commit `6efcd52` passed all 14 exact-head hosted jobs
across seven push/PR workflows: [push host](https://github.com/techrote/SDR8266/actions/runs/46877803083),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46877802682),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46877802820),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46877811821),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46877811799),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46877812168), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46877812044).
Commit `f03c5e9` contains the method-corrected schema-v2 schedule and passed all
14 exact-head hosted jobs across seven push/PR workflows: [push host](https://github.com/techrote/SDR8266/actions/runs/46880633906),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46880633885),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46880633869),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46880648673),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46880648686),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46880648749), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46880648785).
Earlier head `da40116` had one push-only Windows
scheduling failure in the
pre-existing ARM-deadline test. The test now uses the production clock basis
and a larger late-arrival margin; the isolated correction passed 100
repetitions before this 1,346-test run.

Fresh 12:28 UTC PnP enumeration matched the saved Board A/B/C CH340
fingerprints to COM21/COM24/COM12; the status/off preflight passed for RAWBURST
0.1.3, stopped TX 0.1.18, and RAWBURST 0.1.5, all centered and radio-off. The
unmatched COM28 was not opened; no S3 or Pico endpoint was operated. A first
host wrapper failed before PnP enumeration due to Python module-path shadowing;
its [attempt receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-attempts/preflight-python-path-shadow-20261202T1228Z.json)
records that no port was opened. The corrected
[post-CI preflight](../evidence/physical/raw32-longcode-crossover-20261202/preflight-postci-20261202T122848Z/collection.json)
is the current device-state receipt. Physical P1/P2 geometry relative to fixed
Board B is still needed; the operator has been asked for distance, bearing,
height, orientation, and cable routing. Until those positions are recorded, do
not generate a physical preregistration.

The Pico/ESP8285 remains unused and its USB cable is available. Excluded S3
serial interfaces may be listed by PnP but must not be opened or operated.

## Current batch — BANK32 long-code A/C pilot — acquisition PASS / fixed-score FAIL / restored

The corrected BANK32 setup completed its one-shot frozen 24-bank A/C pilot.
The runner recorded 24/24 captures and source-state records, exactly eight
active starts, no retry, and 24,800 ms of commanded gate-on allowance used
against the preregistered cap. Acquisition integrity, source-event eligibility,
restoration, and final safe-off pass. The independent campaign score replay
reproduces all 24 fixed correlations. The scientific result remains **FAIL**:
Board A passes all four active captures and keeps all eight controls below the
frozen `|r| >= 0.80` threshold; Board C passes zero of four active captures and
keeps all eight controls below it. No pooling, threshold change, lag rescue,
or retry was applied.

The receive-only BANK32-0.1.2 image is 291,488 bytes,
`7623135E21F3AABB1C0E021A2B669A279E232A374904A7DD749F87048A69724DE`. It
captures 32 × 64 RAW32 words at 100 ms row spacing with a final guard row.
Scoring uses rows 0–30, no alignment search and the same fixed 31-chip source
pattern. The frozen plan is
[`preregistration.json`](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/preregistration.json),
SHA-256 `EFA9494D70632894B00BB8EA809A998E739E9F5912EF9D441C46FF20224FE28F`.
The run, production analysis, exact restoration, independent score replay v2,
descriptive score and endpoint diagnostics, and fresh postflight are
[here](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/).

The independent v2 replay passes as a verifier while preserving the campaign
FAIL. It independently verifies all payload and metadata hashes, signed-10 q
rows, fixed correlations, and production classifications. Its scope excludes
source acknowledgments and restoration, which have separate production gates.
The V1 verifier failure remains unchanged and is a schema/output mismatch:
production per-capture records have scalar scores but do not emit the V1
verifier's required 32-row q array. The V2 source and tests are
[`verify_raw32_longcode_pilot_scores_v2.py`](../tools/verify_raw32_longcode_pilot_scores_v2.py)
and its focused test file; the archived receipt records their hashes.

Post-hoc descriptive replay finds average active q around 0.593 on code-1 rows
and 0.364 on code-0 rows for A, versus 0.641 and 0.569 for C. The normalized
active q contrast is about 47.5% for A and 11.8% for C. The fixed q feature
shows substantial bounded-source activity at C, but much weaker code-level
contrast. A fixed diagnostic of row lags −2..+2 does not raise any C active
score to threshold. This points first toward receiver/path-dependent envelope
contrast, then unmeasured RF-time alignment or relative-clock behavior; capture
corruption is less likely because all hashes and acquisition gates pass. The
evidence does not distinguish board behavior from placement or multipath and
does not identify q as calibrated RF power.

The new read-only analyzer and six focused tests are
[`analyze_raw32_longcode_score_diagnostics.py`](../tools/analyze_raw32_longcode_score_diagnostics.py)
and its test file. Its report is explicitly `DESCRIPTIVE-ONLY`; the 0.80 score
gate and campaign result remain unchanged. The independent replay test suite
also passes four focused tests. The complete local suite passes **1,311 tests**
and `compileall` passes. Exact-head hosted qualification passes on commit
[`44a1dfd`](https://github.com/techrote/SDR8266/commit/44a1dfdbcf5388a29806362639cf38aa698ec0e7):
all 14 jobs across seven workflows succeeded. Runs: [push qualification](https://github.com/techrote/SDR8266/actions/runs/46863818835),
[push RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863818800),
[push RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863818842),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/46863829065),
[PR RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863829073),
[PR RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863828999), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46863828992).
The qualification-record documentation follow-up passed 14/14 jobs on
[`2d3bfbc`](https://github.com/techrote/SDR8266/commit/2d3bfbc908274688f2b0a186abf93e1e931038b8): [push host](https://github.com/techrote/SDR8266/actions/runs/46865924516),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865924797),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865924522),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46865934081),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865934056),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865934061), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46865934166).

A second independent, read-only replay counts the signed-9-range boundary
values `-256` and `+255` under the chosen upstream-convention signed-10 decode.
On active code-0 rows, A has 0/3,840 boundary-code samples and C has 3,758/3,840
(97.86%); on code-1 rows both have 4,096/4,096. All 16 controls have zero.
The V1 receipt
[`endpoint-occupancy-descriptive.json`](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive.json)
is preserved unchanged. Its semantics are superseded by the hash-bound
[V2 receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive-v2.json),
SHA-256 `E9CEBA38CFBD52EE87D19A347B931ABCC2E7AB7CED50902EA3D7C87478BF78A`,
from [`analyze_raw32_longcode_endpoint_occupancy.py`](../tools/analyze_raw32_longcode_endpoint_occupancy.py)
and its [four focused tests](../tests/test_analyze_raw32_longcode_endpoint_occupancy.py).
The local capture copies words unchanged; the pinned upstream decoder is an
implementation convention, not an Espressif format specification. The values
are inside the signed-10 range; their cause is unresolved. They do not establish
ADC provenance, analog clipping/saturation, headroom, or RF level and do not
alter the fixed-score **FAIL**. See the
[word-representation audit](raw32-word-representation-audit-20261202.md).

An earlier first launch stopped before flash because the runner imported a
missing image-hash helper. That immutable attempt has zero banks and zero TX;
the corrective recovery change is in commit `6c82e40`. The corrected physical
run did install temporary candidate firmware, then read back exact original
A/B/C images and passed final all-board safe-off. Board B's restoration
artifact annotation `NOT-READ` describes the pre-run status-identified
baseline; the same receipt's later restoration `readback_sha256_check=PASS`
confirms the original TX 0.1.18 image was read back after restoration.

After the owner reconnected the boards, the 10:18, 10:57, and fresh 11:36 UTC
fingerprint-bound status/off preflights passed. The latest
[11:36 receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-reconnect-20261202T113632Z/collection.json)
maps A/COM21 to RAWBURST 0.1.3 / 80 MHz / 115200, B/COM24 to stopped TX 0.1.18,
and C/COM12 to RAWBURST 0.1.5 / 160 MHz / 460800; all three are centered and
radio-off. COM28 is unmatched and unopened. COM16/COM27 S3 interfaces were
enumerated but not opened. No Pico was used; its cable remains available.

**Next high-value experiment:** a counterbalanced receiver-by-position
crossover with Board B fixed. Move A and C through two explicitly recorded
positions, keep receiver and source profiles unchanged, and collect four
repeats per receiver-position cell for source-off, ARM-only and bounded-active.
Eight alternating assignment blocks yield 48 banks and sixteen 3.1 s active
starts (49.6 s aggregate commanded-duration cap). This preserves four active
replicates per cell while crossing both receiver identities through both
locations. The deterministic [schedule preview](../tools/preview_raw32_longcode_crossover.py)
and its [schedule/position gate](../python/sdr8266/raw32_longcode_crossover.py)
pass 10 focused tests, but are explicitly **SCHEDULE-PREVIEW-ONLY**: capture,
installation, restoration, and final safe-off are not yet integrated into a
physical runner. Keep the zero-lag
`|r| >= 0.80` gate unchanged and report each board-position cell separately.
Add endpoint fractions as a second descriptive measure, with no new gate.
Before freezing, record P1/P2 geometry relative to fixed B (distance, bearing,
height, orientation, and cable route). If results follow location, investigate
path and placement; if they follow C in both locations, investigate
board-specific receiver behavior. No code-identity decoy run should precede
this diagnosis.

All 10 crossover schedule tests and four endpoint-replay tests pass locally,
and the five new Python files pass `py_compile`. Exact-head hosted
qualification for commit [`dd66363`](https://github.com/techrote/SDR8266/commit/dd6636319c0d202e9d941884e9c8df77ff5ede3b)
passed all 14 jobs across seven workflows: [push host](https://github.com/techrote/SDR8266/actions/runs/46868840839),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868840884),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868840975),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46868852902),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868852987),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868853031), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46868852959).

## Superseded continuation snapshot — 2026-12-02 09:16 UTC

## Current batch — BANK32 long-code acquisition and matched-source pilot

**Implementation/build/synthetic checks: PASS. Board C source-off smoke and
exact restoration: PASS. Matched-source pilot: NOT-RUN.**
The new receive-only BANK32-0.1.2 target captures 32 × 64 RAW32 words at 100 ms
row spacing, with 640-byte time-sync metadata, a bounded 8 s lease and a final
post-code guard row. Its 291,488-byte image SHA-256 is
`7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00`; header,
checksum and symbol-level SRAM-map gates pass. The fixed scorer uses rows 0–30
against the 31-chip Board B pilot, excludes row 31, has no alignment search,
and retains the preregistered `|r| >= 0.80` gate. Synthetic positives cover the
admitted 20–67.5 ms row phase, ±5,000 ppm relative scale and 0–5 ms source
transition lateness; selected synthetic nulls produced no threshold hits.
This qualifies the method only; it does not calibrate RF timing, sample rate,
or RF power.

The full repository suite previously passed **1,281 tests**; the last
exact-head hosted CI was **8/8 PASS** on
`807e3d4d5b29b09ad24b2c29851dd34f6e418644` (push and PR full qualification,
RAWBURST 0.1.8, RAWBURST 0.1.9 and BANK32 long-code). The new verifier changes
are not yet on that hosted head. The current 79 focused bank/pilot/verifier
tests, compileall and `git diff --check` pass locally. A read-only source and
independent-verifier audit found no physical blocker. The A/C pilot remains a
separate frozen-method
candidate: four randomized blocks × two receivers × source-off, ARM-only and
bounded-active = 24 captures; first-failure stop, no retries or threshold
changes, eight 3.1 s source events maximum (24.8 s aggregate commanded
gate-on), exact A/B/C application-image restoration/readback and final off.

Fresh fingerprint matching and status-only preflight passed at 08:57:23 UTC:
A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200, B/COM24 TX 0.1.18 stopped and
radio-off, C/COM12 RAWBURST 0.1.5 / 160 MHz / 460800; all centered and
radio-off. The one-shot frozen Board C source-off smoke completed **PASS**.
Capture integrity passed for 32×64 RAW32 words, 640 metadata bytes, 8,192
payload bytes, 2,048 changed words, zero guard/outside words, zero missed
deadlines and 18 µs maximum firmware wait-release lateness. Direct standard
library decoding independently reproduced payload/metadata CRCs and SHA-256
and the 32-row metadata schedule (10–34 µs metadata-start lateness; 99,977–
100,006 µs inter-row intervals). The independent smoke receipt passes all
nine checks and binds verifier source SHA-256
`4C83740C0EAEF1891F3B0532107215A90CF4EFD872557CE6C8E2D461B494488D`.
These are CPU-local scheduling values, not an RF or shared sample-clock
measurement. Exact Board C 0.1.5 application-image
readback (`85C2CE0F…9AF59CBF`) and final A/B/C radio-off checks passed. The
smoke runner sent Board B STATUS only and no ARM/START; source association was
not tested. The campaign's standard-library scorer passes all seven focused
tests. Its PASS is scoped to raw-byte integrity, metadata/schedule checks,
fixed rows 0–30 scoring, and agreement with production metrics/classification;
it does not independently validate source-event acknowledgments or restoration.
The production campaign analyzer keeps those gates mandatory for overall PASS.

COM28 is an unmatched CH340 and remains unopened. COM16/COM27 are excluded S3
endpoints and remain untouched. The Pico/ESP8285 is unused and its USB cable
remains available.

**Next executable action:** commit/push this verifier-and-evidence batch and
require exact-head hosted CI. After CI, take a fresh fingerprint-bound A/B/C
status-only preflight, freeze the source-attribution plan, and run its 24 banks
once. The fixed `|r| >= 0.80` detector and source controls remain unchanged.
Preserve every failure and finish with exact image readback and verified
all-board radio-off. PR #16 stays Draft/HOLD; do not merge.

This 09:16 snapshot is superseded by the 09:44 UTC continuation record above.
Older entries below preserve dated evidence and prior queues; do not execute a
superseded next-work note from the historical log.

## Completed prior batch — Sparse BANK32 q transfer — PASS / restored

## CURRENT BATCH — Sparse BANK32 q transfer — **PASS / restored**

After the Windows timeout-setter fix and a deterministic fake-serial test, the
new exact-head-CI-qualified 24-bank plan completed all cells. Independent
analysis passes acquisition integrity, source control, installation/readback,
first-failure execution, exact restoration/all-board radio-off, and the fixed
whole-bank q-transfer gate. The immutable plan used seed `1013669533`,
`q=0.16`, and SHA-256
`AAEA7EF7D811013E0E14F0AA9D8A023552AD353ABF6B5E89C1EE348D997167CB`.

Each receiver completed four 2,048-word source-off banks, four ARM-only banks,
and four bounded-active banks. All 8/8 active captures were above threshold;
all 16/16 controls were at or below it. A active q was 0.2951–0.4416, with
source-off 0.0051–0.0211 and ARM-only 0.0046–0.0183. C active q was
0.4535–0.5342, source-off 0.0213–0.0451, and ARM-only 0.0078–0.0300. All
24 banks independently replayed and all 24 source-control records passed.

Eight exact 281-byte `center_mhz=2412` ARM replies completed in 282.393–
283.487 ms (median 283.003 ms); each bounded start, ACK trace, and stop passed.
The previously failed 06:00 attempt took 1,660.55 ms before GO, withheld GO,
and sent zero START; it remains unchanged and incomplete. This successful run
shows the timeout correction makes the fixed 500 ms READY-to-GO path usable.
Eight active starts retain the 320 ms aggregate commanded gate-on upper bound.
This is sample-domain/source-control evidence only: ARM gate-off is not RF-zero,
no output power or RF edge was measured, and RF/sample clocks remain
uncalibrated.

The [run](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/run.json),
[independent analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/analysis.json),
[exact restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/restoration.json),
and [radio-off postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/postflight/collection.json)
record **PASS / restored**. Postflight reidentified A/COM21 RAWBURST 0.1.3 /
80 MHz / 115200, B/COM24 TX 0.1.18 stopped, and C/COM12 RAWBURST 0.1.5 /
160 MHz / 460800, all software-reported radio-off. COM28 stayed unopened;
COM16/27 and the Pico were not touched.

## Follow-up analysis — TX021 fixed windows — **PASS / descriptive only**

The host-only [study](tx021-fixed-window-study-20261202.md) integrity-checked
and replayed all 18 retained Board C TX021 captures in fixed non-overlapping
32/64/128/256-word windows. Direct signed-10 q values matched the prior
microblock reference to max absolute difference `0.0`. For every size, all six
matched blocks put bounded-active above both source-off and ARM-only; active
and control capture-median and nested-window envelopes were disjoint. The
lowest 64-word active nested q was `0.498415`, versus `0.010994` maximum across
controls. This is descriptive only: one Board C session, windows are nested,
and active stimulus was a 30 ms tone rather than the 31-chip pilot. No timing,
chip recovery, or q=0.16 subwindow gate is claimed. See the [derived receipt](../evidence/derived/tx021-fixed-window-study-20261202.json).

## Superseded planning note — 31-chip BANK32 confirmation

This plan was implemented as the current batch at the top of this record. The
64-word row was a practical preregistration choice, not an optimality result.
The fixed-alignment matched-code screen carries no CRC and remains
unexecuted physically. Preserve separate A/C decisions and source-off,
ARM-only and bounded-active controls. No sample-rate, row-to-RF timing or
absolute RF interpretation follows from the earlier q result. See
[`rawburst-snapshot-bank-design-20261201.md`](rawburst-snapshot-bank-design-20261201.md).

The reader fix is commit `61ed41f`; deterministic test fixture fix is
`2a4c245`; the fresh plan/preflight record is `84b6a93`; exact physical run and
results are recorded in commit `eacf37d`. Do not resume either older stopped
q-transfer plan.

## Superseded pre-run record — Board B one-event ARM serial diagnostic

This section preserves the earlier ARM diagnostic and q-transfer context.
It is superseded by the completed q-transfer PASS and the fixed-window/31-chip
follow-on above; dated experiment records remain unchanged. The earlier sparse
BANK32 plans stopped at their first failures and were restored. Do not retry
either plan or replace a cell. The bounded question at that time was whether the malformed
`TX_ARMED ... center_mhz=24` seen there is caused by host byte-at-a-time
capture/line framing or is still present in a fresh Board B acknowledgment.
This is a one-event protocol diagnostic, not a source-reliability test.

The first separate diagnostic attempt used Board B / TX 0.1.24, but stopped
before ARM because it did not capture a complete safe-off `INFO`. The raw run
recorded a 21-byte unterminated boot capture, then 354 bytes in the first
response line and a 44-byte partial startup HELLO before the 2 s total
deadline. The 354-byte line contained startup output and `TX_BOOT`; the runner
requires a complete `type=info` response and correctly did not treat HELLO as
status. Its only normal command write was `INFO\n`; ARM intent/count and START
count were zero. Preserve the original FAIL analysis and receipts. The exact
TX 0.1.18 image was restored and read back, and the A/B/C postflight passed.
See the [attempt run](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/run.json),
[original analysis](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/analysis.json),
and [restoration](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/restoration.json).

Commit `3952222` adds bounded `in_waiting` chunk reads with exact
raw-byte capture, source-tagged replay pushback, preserved line suffixes, and
serial-queue checks. Analyzer fixes now isolate the first nonempty read after
the historical partial ARM prefix and prevent later empty reads from being
interpreted as prefix-to-remainder delay; ARM guard receipts are cross-bound
and their pass bit and time order are verified. Focused tests currently pass
17/17 (`test_serial_byte_capture.py`) and 39/39
(`test_raw32_tx_arm_probe.py`). The full suite passes **1,212 tests in
108.160 s**; `compileall` and `git diff --check` pass. Commit `3952222` passed
all **12 exact-head push/PR hosted jobs**.

The 04:07:51 UTC read-only preflight positively matched Board A/COM21 RAWBURST
0.1.3 at 80 MHz/115200, Board B/COM24 TX 0.1.18 stopped/centered, and Board
C/COM12 RAWBURST 0.1.5 at 160 MHz/460800. All three were radio-off; COM28 was
unmatched and unopened, and COM16/COM27 were left outside scope. The exact
receipt is [preflight collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T040742Z/collection.json).
That preflight predates the final code push and is historical only for the
successor plan.

Post-CI identity mapping and the status-only A/B/C preflight passed at
04:50:30 UTC: A/COM21 RAWBURST 0.1.3 at 80 MHz/115200, B/COM24 stopped TX
0.1.18, and C/COM12 RAWBURST 0.1.5 at 160 MHz/460800; all centered/radio-off.
COM28 was unmatched and unopened; COM16/COM27 and Pico remained unused. The
[fresh collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T045011Z/collection.json)
passed the plan validator. The successor
[`run-20261202T045030Z` plan](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/preregistration.json)
is **NOT-RUN**, SHA-256
`C9F63FA6255D4727D6599BDCD22BE0B2976DA076D5CEE6FC54C25A48038FA05A`; it binds
the 04:50:30 preflight at 14.6 seconds old and all 28 implementation hashes.
The plan/evidence commit must pass exact-head CI while that preflight remains
within the 30-minute freshness limit.

After plan qualification: confirm preflight freshness, capture startup and
command responses in bounded chunks;
require a complete safe-off INFO before the sole ARM; send no START; promptly
ESTOP and verify fresh INFO; restore and read back TX 0.1.18; then verify A/B/C
radio-off. A passing ARM acknowledgment will establish host-visible command
behavior only. ARM is not a verified zero-RF state, and no RF output or sample
clock calibration is part of this diagnostic. The Pico cable is free; hybrid
work is optional, read-only discovery only, and not a delivery gate.

## Current state — sparse BANK32 q transfer — **INCOMPLETE / restored**

The question is whether the existing TX021 `q=0.16` classifier transfers from
contiguous RAW32 records to sparse 32×64 BANK32 records. The fixed schedule is
four randomized blocks × A/C receivers × source-off, ARM-only, bounded-active
(24 banks). q is computed only over each full 2,048-word bank. Each receiver
passes only if all four active banks are above 0.16 and all eight controls are
at or below 0.16; results are not pooled.

The method, immutable-plan builder, runner, and independent artifact analyzer
are implemented in [`raw32_q_transfer.py`](../python/sdr8266/raw32_q_transfer.py),
[`preregister_raw32_q_transfer.py`](../tools/preregister_raw32_q_transfer.py),
[`run_raw32_q_transfer.py`](../tools/run_raw32_q_transfer.py), and
[`analyze_raw32_q_transfer.py`](../tools/analyze_raw32_q_transfer.py). The plan
binds the complete code/build dependency closure, the source and receiver build
receipts, A/B/C identities and original restore images, schedule, controls,
thresholds, output paths, and fresh preflight. It is exclusively created and
made read-only.

The runner uses `capture_raw32_bank_on_serial` with the reviewed TX 0.1.24 ARM,
START and STOP protocol helpers; it omits the previous cross-device SYNC map.
Source-off sends INFO only during normal execution, with no ARM/START. ARM-only
requires ARM gate-off acknowledgment and ESTOP/readback, with no START. Each
active start occurs at least 2 ms after host receipt of BANKSTART; the gate-on
readback ACK must arrive within 15 ms. Accept only a complete eight-edge trace,
≤2,000 µs reported lateness, pattern-complete stop, and final radio-off. Eight
events bound commanded gate-on to 320 ms. Stop after the first failure; no
replacements. Capture integrity, source lifecycle, q-transfer classification,
restoration, and fresh postflight are reported as distinct gates. The control
telemetry is firmware-side CPU/register readback, not RF-edge measurement.

The analyzer independently checks the saved Board B profile, fixed ARM/STOP
acknowledgments, timing-trace wire line, installed firmware readbacks and exact
BANK32 0.1.1 receiver version. Frozen code pins use normalized UTF-8/LF hashes
to survive Windows checkout conversion; image, plan, capture and receipt hashes
remain exact-byte hashes. The two target build receipts retain their historical
raw-worktree hashes, and source checks use their normalized fields.

The separate row-spectrum analyzer is implemented in
[`raw32_bank_spectrum.py`](../python/sdr8266/raw32_bank_spectrum.py) and
[`analyze_raw32_bank_spectrum.py`](../tools/analyze_raw32_bank_spectrum.py). It
validates each BANK32 and transforms all 32 rows independently, reporting DC,
per-row spectra and average row power in cycles/sample. It never concatenates
samples across inter-row gaps or applies a detector threshold. A direct-DFT reference
fixture and tone, DC, variation and corruption cases pass.

The retained corrected Board C source-off BANK32-0.1.0 bank passes integrity.
Its [derived report](../evidence/derived/raw32-bank-source-off-spectrum-20261202.json)
shows median Hann-weighted AC RMS 0.003255 normalized code; zero-based row index
6 is a strong outlier (0.221935) with a descriptive maximum at −5/64
cycles/sample. Row index 27's +5/64 maximum has about 22 times less power. The
average spectrum is driven by
variable rows, so one bank cannot distinguish ambient RF from receiver or
acquisition behavior. This remains descriptive and uncalibrated.

The corrected analyzer's focused suite passes **14/14** tests, including the
actual omitted receiver `center_mhz` schema and rejection of an explicit
nonzero value. The full suite passes **1,156 tests in 153.982 s**; compileall,
analyzer CLI help and diff checks pass.
Implementation commit `1ef9db5` passed all 12 jobs across six exact-head
push/PR workflows. Fresh PnP fingerprints matched A/COM21, B/COM24 and C/COM12;
the sequential status-only preflight passed at 01:38:38 UTC. Current firmware is
A RAWBURST 0.1.3 / 80 MHz / 115200, B stopped TX 0.1.18 / 80 MHz / 115200,
C RAWBURST 0.1.5 / 160 MHz / 460800. All report centered and radio-off; B also
passed ESTOP/shutdown. Unassigned COM28 stayed unopened; COM16/27 stayed
excluded. The full receipt is
[`preflight-20261202T0138Z`](../evidence/physical/raw32-q-transfer-20261202/preflight-20261202T0138Z/collection.json).

The completed 24-bank plan froze at q=0.16, seed `1118428927`, SHA-256
`623083BF8F1BD7D3319ED5CA8507F6A0761A77E60FDEC29DF6644D3AC5CB48F5`:
[`preregistration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/preregistration.json).
The run started at 01:50:07 UTC and stopped at 01:53:35 on sequence 18, block 3,
Board A bounded-active. The source ARM response was the decoded line
`TX_ARMED channel=1 center_mhz=24`, which fails the expected 2412 MHz profile.
No `TX START` was sent for sequence 18; ESTOP followed. Raw UART bytes and line
terminator were not retained, so this does not establish whether the short line
came from a partial timeout read or another transport/firmware issue. No cell
was retried or replaced.

Sequences 1–17 have complete payloads and independently pass bank replay.
Sequence 18 has incomplete bank metadata and no complete payload, making run
acquisition integrity **FAIL**. The source-control gate also **FAILS**. The
first five bounded-active events passed their host/firmware timing and stop
checks; commanded gate-on totals 200 ms of the frozen 320 ms cap. For the 17
complete banks, the 12 controls are all q≤0.16 and the five active banks are
all q>0.16. A has 2/4 active and 6/8 controls; C has 3/4 active and 6/8
controls. The full-bank q-transfer result is **INCOMPLETE** and remains
receiver-separated.

The first frozen [`analysis.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis.json)
has a target-installation false negative: receiver `center_mhz` is omitted by
BANK32-0.1.1 `reportIdentity()`. The supplemental
[`analysis-corrected.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis-corrected.json)
accepts the absent field but still requires channel 0, radio off and zero RX
offset; explicit nonzero center fails. Its input hash ties it to the preserved
original. Corrected target installation/readback is **PASS**; acquisition and
source control remain **FAIL**, whole-bank q transfer **INCOMPLETE**,
restoration/radio-off **PASS**, and overall disposition **FAIL / INCOMPLETE**.

All exact original A/B/C images were read back and the fresh all-board
postflight confirms radio-off: A RAWBURST 0.1.3 / 80 MHz / 115200, B TX 0.1.18
stopped, C RAWBURST 0.1.5 / 160 MHz / 460800. Machine receipts and the dated
result are in
[`raw32-q-transfer-results-20261202.md`](raw32-q-transfer-results-20261202.md)
and [`run-20261202T0138Z`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/).

**Next executable batch:** diagnose the ARM acknowledgment with one
ARM-only/no-START Board B probe running TX 0.1.24. Preserve raw bytes,
terminator, read chunks/timing and timeout outcome; send ESTOP, verify INFO
radio-off, restore exact TX 0.1.18 and verify its image readback. First add a
small regression-tested host capture path, freeze a separate bounded plan, and
freshly fingerprint/preflight devices. The previous q-transfer plan remains
immutable and receives no retry or replacement.

## Completed supporting analysis — source-off row spectrum

The corrected Board C BANK32 source-off capture passes integrity. Its
independent row-by-row spectrum report shows median Hann-weighted AC RMS
0.003255 normalized code; zero-based row 6 is an outlier at 0.221935, with a
descriptive maximum at −5/64 cycles/sample. Row 27's +5/64 maximum has about
22 times less power. One capture cannot separate ambient RF, receiver effects
and acquisition artifacts. See the
[`derived report`](../evidence/derived/raw32-bank-source-off-spectrum-20261202.json).

## Completed batch — UART SYNC diagnostic — **PASS / restored** — 2026-12-02 00:05–00:15 UTC

The radio-free serial diagnostic firmware, balanced schedule, executor,
restoration path and independent analyzer are implemented. Target builds for
115200 and 460800 baud passed. The line-ending fix passed the prior
**1,104-test** full suite and 19/19 focused tests. The new bounded INFO retry
and two startup-race regressions pass the post-fix full suite (**1,106 tests in
122.430 s**) and focused runner suite (6/6); compileall and diff checks pass.
`5fc9cd3` is
the qualified implementation head; its push and PR workflows passed all 12
hosted jobs. Plan/preflight evidence is committed as `a445bf3`, also passing
all six exact-head push/PR workflow runs (12 jobs). The image hashes are
115200 `21BF6FAADB272CD6838D01573F0E48990F4715ACA6FA3822FCF43F9447D3632E` and
460800 `C42DA8A58CC492191B918E6533B665C59C14C18F170958978F56DCD43FF1755C`;
the source hash is
`5653BA027F60E86AE0FC4F4D525CD2647B4FFAC4866D8E4F799A78F3FF3CBA9D`.

The fresh preflight at 2026-12-01 23:12:10 UTC fingerprint-matched A/COM21,
B/COM24, C/COM12; COM28 was unmatched and unopened. A was RAWBURST 0.1.3 /
80 MHz / 115200, B was stopped TX 0.1.18 / 80 MHz / 115200, and C was RAWBURST
0.1.5 / 160 MHz / 460800. All expected centered/stopped radio-off checks
passed. The immutable 54-cell plan SHA-256 is
`29DDC9586EA49D6336C316EDDBDF3AB4A42A094BE579E00A0D7FDE44E97439C1`, seed
`1108897813`.

Its physical execution at 23:27:48–23:29:44 UTC stopped at the first
installation handshake, Board A / 115200. The serial-only image flashed and
read back at the frozen hash; the host then timed out waiting for `INFO` and
logged garbled boot output. **Zero schedule cells** ran. The independent
analysis is `INCOMPLETE`; acquisition integrity is `INCONCLUSIVE`, while the
serialization and diagnostic-clock-map gates are `NOT-RUN`. There was no
capture, TX command, or RF stimulus. The likely defect is that
`_query_info`'s intended three-probe loop does not catch `_read_line`'s first
timeout. Garbled output is consistent with ROM boot text at a different baud,
but the raw bytes were not retained, so that reset hypothesis is not proven.

Restoration is **PASS**. Board A's exact RAWBURST 0.1.3 image hash
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE` was
reflashed and read back. B/C were not flashed and exact pre-run images were
read back; all three final original-profile radio-off checks and fresh
postflight passed. The run, installation, independent analysis, restoration
and postflight receipts are in
[`run-20261201T2312Z`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/).
Do not edit or rerun this frozen plan. A host-only retry now catches bounded
INFO timeouts, records each probe outcome, and adds a fixed 100 ms retry delay.
Fake-serial tests cover boot noise/first-command loss followed by recovery and
permanent timeout after three probes; the focused runner suite passes 6/6.
The retry implementation commit `54ac900` passed its six exact-head push/PR
workflow runs (12 jobs): [push main](https://github.com/techrote/SDR8266/actions/runs/46772572222),
[push RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46772572239),
[push PREPARE-GO](https://github.com/techrote/SDR8266/actions/runs/46772572249),
[PR main](https://github.com/techrote/SDR8266/actions/runs/46772580925),
[PR RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46772581001),
and [PR PREPARE-GO](https://github.com/techrote/SDR8266/actions/runs/46772580981).
The fresh 23:49:55 UTC status-only preflight again fingerprint-matched A/COM21,
B/COM24, and C/COM12; COM28 was unmatched and unopened. All expected centered/
stopped profiles and radio-off checks passed. Its collection is
[`collection.json`](../evidence/physical/uart-sync-diagnostic-preflight-20261201T2349Z/collection.json).

A distinct successor plan was frozen `NOT-RUN` at
[`run-20261201T2350Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/preregistration.json),
SHA-256
`2BB5863005249601295E0F8EA1B4E44A35031A792088B10B7991F9A2F1A05C61`, seed
`3820491170`, with the same 54-cell method and unchanged image hashes. It is
bound to implementation head `54ac900`; plan and preflight receipts were
committed as `9555d8f`, whose six exact-head push/PR workflows passed. The
23:49:55 UTC status-only preflight was 15m38s old when execution started at
00:05:32 UTC, within its fixed 30-minute limit. All 54 cells / 324 exchanges
passed. The independent analysis replay matched the receipt exactly. Acquisition
integrity, the per-cell monotonic/±20% 8N1 serialization gate, the 9-byte/
460800 diagnostic clock-map budget, and restoration all passed. Source
association is `NOT-RUN`; the run sent no TX command, started no capture, and
used no RF stimulus.

Across the three randomized blocks, median observed slopes were 84,988 / 86,776
/ 87,070 ns per byte for A/B/C at 115200 baud (expected 86,806), and 22,652 /
21,361 / 21,476 ns per byte at 460800 (expected 21,701). Clock-map uncertainty
was A 1.187 ms, B 0.973 ms, C 0.964 ms; combined B+A was 2.160 ms and B+C was
1.936 ms. These qualify only the diagnostic-image software clocks and
host-visible serial path. They do not calibrate RF/sample clocks or transfer
across a firmware reset. The [run](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/run.json),
[analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/analysis.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/restoration.json)
and [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/postflight/collection.json)
receipts are linked from the batch directory. Restoration read back the exact
original application hashes on A/B/C; final centered/stopped radio-off checks
and fresh postflight all passed. Current profiles are A/COM21 RAWBURST 0.1.3,
B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5; all three are radio-off.

The fixed schedule contains 54 board/baud/length/block cells and 324
`SYNC` exchanges. Three blocks randomize 9/41/73-byte responses within each
baud session; A/C run 115200 then 460800 and B reverses the baud order. A
preregistered monotonic response and ±20% 8N1 slope gate tests predicted
86.8056 µs/byte at 115200 and 21.7014 µs/byte at 460800. The 9-byte/460800
software-clock budget is ≤1.25 ms per diagnostic-image device and ≤2.5 ms for
B+A or B+C. Passing this budget is a diagnostic transport result only: firmware
changes reset the timebase, so any later source/RX comparison must map clocks
inside that experiment's own instrumented session.

Target image SHA-256: 115200 `21BF6FAADB272CD6838D01573F0E48990F4715ACA6FA3822FCF43F9447D3632E`;
460800 `C42DA8A58CC492191B918E6533B665C59C14C18F170958978F56DCD43FF1755C`.
The source SHA-256 is `5653BA027F60E86AE0FC4F4D525CD2647B4FFAC4866D8E4F799A78F3FF3CBA9D`.
The target source has no Wi-Fi, PHY, RX, or TX APIs. Earlier plan-freeze and
Windows hash failures remain preserved in the
[freeze-attempt receipt](../evidence/physical/uart-sync-diagnostic-preflight-20261201T2236Z/plan-freeze-attempt.json)
and [hosted failure receipt](../evidence/offline/uart-sync-diagnostic-hosted-failure-20261201.json).
The current physical status, frozen plan, and restoration are summarized at
the top of this continuation. PR #16 remains OPEN / Draft/HOLD; do not merge.
The Pico is unused and its cable is free; no S3 endpoint is in scope.

The saved source-off BANK32 bank was independently reanalyzed with the fixed
whole-bank TX021 metric: `q=0.01070014355197763`, below 0.16, with an explicit
PASS against `tx021_reference.analyze_raw32_bytes`. This is one post-hoc bank,
not a replicated control or source-association result. The next physical
candidate is a separate 24-bank sparse-bank q transfer screen: four randomized
blocks × A/C receivers × source-off, ARM-only, and bounded-active. Each active
bank uses TX 0.1.24's fixed four-pulse event; cap aggregate commanded gate-on
at 320 ms across eight active banks. Require START ≥2 ms after `BANKSTART`,
ACK ≤15 ms, the complete eight-edge trace (each edge ≤2 ms late), and
pattern-complete stop. Source-off sends no ARM/START; ARM-only verifies prepared
and gate-off but is not verified RF-off. Apply `q=0.16` only to the complete
2,048-word bank, separately per receiver: all four active values above and all
eight controls at or below threshold. This is whole-bank transfer evidence,
not row-to-RF timing. Do not reuse the failed row-timed plan or its
cross-device clock-map gate; a later row-timing build needs its own in-session
clock map because firmware changes reset these software clocks.

Next executable step: implement a separate timing-independent sparse BANK32
whole-bank q-transfer method/runner/analyzer and preregistration for A/C
receivers with B as the bounded source. Freeze four randomized blocks × two
receivers × source-off, ARM-only, bounded-active (24 banks). Preserve the fixed
`q=0.16` classifier only on each complete 2,048-word bank: per receiver all
four active banks must exceed 0.16, and all eight controls must be at or below
it. Do not reuse or mutate the stopped row-timed plan, pool receivers, replace
captures, or threshold rows/windows.

Reuse `capture_raw32_bank_on_serial`, `raw32_bank_q.analyze_bank`, TX 0.1.24
protocol/trace helpers, and the existing pulse-envelope runner's identity,
restoration, and postflight structure. Each active bank uses the fixed
four-pulse event; cap total commanded gate-on at 320 ms across eight events.
Require START ≥2 ms after `BANKSTART`, ACK ≤15 ms, the complete eight-edge
trace with each edge ≤2 ms late, and pattern-complete stop. Source-off sends
no ARM/START; ARM-only requires prepared/gate-off and is not verified RF-off.
Omit cross-device clock-map acceptance, since those maps are firmware-session
local. Stop at first identity, protocol, integrity, timing, stop, or safe-off
failure; no replacement captures. Test schedule/provenance, full-bank scoring,
command ordering, bounded start/ACK and trace, first-failure, and restoration.
Only whole-bank source association can follow a pass, not row-to-RF timing,
sample meaning, absolute RF level, or sample-rate interpretation.

Implementation files to add: `python/sdr8266/raw32_q_transfer.py`,
`tools/preregister_raw32_q_transfer.py`, `tools/run_raw32_q_transfer.py`,
`tools/analyze_raw32_q_transfer.py`, plus focused `tests/` coverage. The
completed SYNC batch is now ready to report on issue #1 and Draft/HOLD PR #16;
keep the PR open and draft, with no merge.

## Superseded physical batch — row-timed source screen, first attempt — 2026-12-01 21:34 UTC

The frozen 24-bank A/C plan is
[`run-20261201T2109Z/preregistration.json`](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/preregistration.json),
SHA-256 `BF37194F038B5D93C4F57BCC6EC0781762E1005F16D2A66B4B26C8B7C02A34CF`.
It remains immutable and `NOT-RUN`; its separate execution receipt is
**STOPPED_FIRST_FAILURE** at bank 1. The first cell was Board C / source-off.
All 32×64 raw words were captured and passed the capture's row/status/CRC/end
gates. The empirical software clock-map gate failed: Board B's map uncertainty
was 1,729,928 ns, Board C's was 2,010,305 ns, and combined uncertainty was
3,740,233 ns against 1,250,000 ns per device / 2,500,000 ns combined. No
`TX START` was sent, no source-association comparison ran, and the 24-bank
schedule stopped without retries. Full evidence and limitations are in the
[physical result report](raw32-pulse-envelope-run-20261201.md).

The independent
[bank verification receipt](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/independent-verification.json)
recomputes the 8,192-byte payload SHA-256/CRC-32 as
`96B443D352B3E5E0D3D8E5C03EE28C177EAE996A93602354330579606E6C7A7C` /
`7872E624` and the 640-byte metadata SHA-256/CRC-32 as
`3F33C35E656A7C3525B5F0813714256B70C3DDC16C048959C9C8A323D5CD8689` /
`9587B9B9`. It confirms **restoration PASS**: original A/B/C application
images were written and read back by hash, with all three final radio-off
checks **PASS**. The devices were restored to A/COM21 RAWBURST 0.1.3,
B/COM24 TX 0.1.18 stopped/off, and C/COM12 RAWBURST 0.1.5 centered/off. A new
21:33:45 UTC status-only check positively reidentified the same three boards
by their saved USB fingerprints and again passed centered/stopped and radio-
off for all three. Its collection is
[`raw32-pulse-envelope-preflight-20261201T2133Z/collection.json`](../evidence/physical/raw32-pulse-envelope-preflight-20261201T2133Z/collection.json).
COM28 was enumerated but left unopened; no Pico or S3 endpoint was used, and
the Pico cable remains free.

The failure mechanism is measurable: six SYNC exchanges per device gave max
half non-device RTTs of 1.604 ms (source) and 1.779 ms (receiver), already over
the 1.25 ms limit; maximum fit residuals were only 0.126 ms and 0.231 ms.
This points to host/device path latency as the dominant measured term, but does
not separate UART wire time, USB/driver delay, host scheduling, or path
asymmetry. It is an empirical software-clock result, not an RF edge or sample
clock measurement.

**Historical next implementation (superseded above):** create a dedicated serial-only diagnostic image with
no Wi-Fi, PHY, capture, or TX code. Build matched 115200 and 460800 baud
targets from the same source. A fixed `SYNC` command will return 9, 41, or 73
bytes while preserving the same marker and two device timestamps in the first
nine bytes; the remaining bytes will be deterministic padding. Measure all
six baud/length cells on A/B/C in three randomized blocks, with six exchanges
per cell per block. Fit `DeviceClockMap` separately for each board/cell and
compare within-block median non-device RTT slopes against 8N1 response
serialization predictions of 86.8 µs/byte at 115200 and 21.7 µs/byte at
460800; lock the slope tolerance before collection. The command remains fixed
so only response airtime changes within each baud.

Run no capture, ARM, or `TX START`; flashing this image temporarily replaces
each board's current app image and requires exact restoration to the pinned
A/B/C applications plus fresh all-board radio-off verification. Advance a
later source screen only if each 9-byte 460800 clock map is ≤1.25 ms and both
B+A and B+C combined maps are ≤2.5 ms. The revised interpretation above
supersedes this carry-over: diagnostic-image maps reset when firmware is
restored and cannot qualify a later source/RX session. Map clocks in the actual
instrumented firmware session. The fixed thresholds and failed 24-bank plan
remain unchanged. This diagnostic estimates UART response time; intercept and
spread still include USB/driver delay, host scheduling, and path asymmetry.
The historical COM12 2.444× payload result motivates testing higher baud but
does not establish SYNC precision.

Software qualification for the current runner fix is commit `caed66a`, with
all 12 hosted checks and 1,074 local tests passing. PR #16 remains Draft/HOLD;
update Issue #1 and PR #16 with this closed result. No merge.

## Superseded pre-run snapshot — row-timed bounded-source screen — 2026-12-01 21:01 UTC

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

## Superseded continuation — corrected BANK32 smoke PASS — 2026-12-01 16:47 UTC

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

## Superseded continuation — bank runtime and ASK decoder result — 2026-12-01 15:32 UTC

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

## Superseded evidence batch — 2026-12-01 08:29 UTC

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
