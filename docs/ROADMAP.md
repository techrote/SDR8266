# SDR8266 implementation roadmap

The original two-board plan is an investigation, not an assertion that all reported ESP8266 PHY modes will operate on these particular boards; auxiliary specimens are recorded separately.

## Completed TX022 ceiling geometry transfer — 2026-12-03

The one-shot transfer of the frozen TX022 `q=0.16` source-state screen to the
user's recorded ceiling layout passed on Boards A and C. All 24 captures
passed integrity and source-state checks, each receiver passed its own
unchanged fixed threshold, independent raw-data replay passed, and exact app
image restoration/final radio-off checks passed on A/B/C. There were no failed
rows or retries. This confirms the sample-domain commanded-source-state rule
under this setup; it does not attribute the response to spacing, the rail,
cables or radiated RF alone.

The setup record binds 31 cm antenna-centre spacing, 29 cm PCB edge gap, same
antenna direction, face-down boards, artexed gypsum and a steel rail about
20 cm below. The user's close parallel power lead and USB paths remain
as-found with route/load details unknown. Do not infer calibration or cable
causality. Per-board q ranges, exact hashes, all raw files, verification
provenance and restoration are in the [dated result report](../research/tx022-geometry-transfer-results-20261203.md)
and [evidence entry](EVIDENCE.md#tx022-ceiling-geometry-transfer--completed-2026-12-03).

Keep the separate A/C position crossover **NOT-RUN**; this experiment did not
move or swap positions. A follow-on descriptive analysis reran all TX022
integrity/source/restoration gates and found that every active record peaked
at mean-removed FFT bin +1 on A or -1 on C. The post-hoc bins -2..+2 power
share medians were 0.9283/0.9888 on A/C, compared with 0.0045–0.0487 across
the four control cells. Mean-removed lag-one coherence and the alternate
DC-retaining value are both published, since a DC offset changes the latter.
This is a same-run descriptive shape, not a new gate or calibrated frequency
result. See the [report](../research/tx022-raw32-shape-20261203.md) and
[24-row machine report](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/shape-analysis.json).

The supplied RECEIVER-INFERENCE-002 checkpoint predates the current PR #22
head. The current [continuation at `b981087`](https://github.com/techrote/SDR8266/blob/b981087cb13572b37cffd222b63dd1d1a2ac2a3e/research/receiver-inference-002/CONTINUATION.md)
already includes the affine-timing, scalar one-pole, repeat-shape and
retrospective profile-allocation audits. Fixed, affine and one-pole analysis
still recover 0/9 evening exact frames; the broader mechanism remains
INCONCLUSIVE. Repeat-shape and label-allocation findings are descriptive and
retrospective, not prospective validation. All eight current PR #22 hosted
check rows pass ([run 47023242515](https://github.com/techrote/SDR8266/actions/runs/47023242515),
[run 47023250239](https://github.com/techrote/SDR8266/actions/runs/47023250239)).

Do not expand retrospective models on the same E4 corpus. The next high-value
information is a separately captured, prospectively held-out ESP8266 session
with randomized profiles and matched source-off controls. For offline work,
freeze its acquisition manifest, reader and scoring boundary before any new
records arrive. Keep that branch's E4 inference separate from today's RAW32
shape result; calibrated interpretation and generic complex-I/Q semantics
remain **NOT-ESTABLISHED**.

## Superseded continuation — RAW32 word analysis / A-C position crossover priority — 2026-12-02

### Fresh ceiling-line identity and setup — 2026-12-02 20:39 UTC

After the operator reconnected the mounted devices from left to right, fresh
firmware status maps **L=A**, **M=B**, and **R=C**. A is RAWBURST 0.1.3 at
80 MHz, B is TX 0.1.18 stopped, and C is RAWBURST 0.1.5 at 160 MHz; the
identity-bound status/off preflight passed for all three. See the
[position map](../evidence/physical/esp8266-ceiling-line-20261202/position-map-20261202T2039Z.json)
and [preflight](../evidence/physical/esp8266-ceiling-line-20261202/replug-preflight-20261202T203938Z/collection.json).
COM28 remained unmatched and unopened; COM16/COM27 were not used. COM12's
current USB path hash matches an old C receipt while live firmware identifies
B. The Windows CH340 hardware IDs include `LOCATION` but no `SERIAL`, so these
hashes identify host USB paths rather than boards. COM names and USB path hashes
remain locators, not board identifiers.

The ceiling line gives Board B the middle station, so L/R are the A/C receiver
stations for the existing 48-bank crossover. The operator reports adjacent
Wemos PCB antenna-reference centers 31 cm apart, a 29 cm PCB edge gap, faces
down, and all antenna traces pointing the same direction. The measurement tool
and exact endpoint marks are not recorded. The steel rail is reported 20 cm
below the row; nearest antenna clearance, USB paths/fixation and the parallel
couple-amp power lead remain station context to record. The crossover remains
**NOT-RUN** until those conditions are frozen. The dated
[antenna geometry addendum](../evidence/physical/esp8266-ceiling-line-20261202/antenna-geometry-addendum-20261202T2116Z.json)
and [rig note](../research/esp8266-crossover-rig-20261202.md) preserve the
current partial measurements.

The isolated RAWBURST 0.1.9 snapshot diagnostic now has an offline build
receipt, durable image, linked SRAM-map gate and a fail-closed one-shot runner.
The smoke has been revised to use one explicitly authorized, fixed 30 ms
Board B channel-1 source event; the no-source ambient capture is excluded. It
retains one 1,024-word payload as opaque bytes, checks acquisition integrity
separately from snapshot read-point agreement, verifies Board B shutdown
before payload drain, restores Board A's exact prior image and checks all
radios off. It makes no sample-meaning or exact RF/sample-overlap claim. Target
flash/capture remains **NOT-RUN**. All eight exact-head checks passed on
`7108bc7`, then the first physical attempt stopped before image readback,
install, capture or TX because the host runner incorrectly required an INFO
`serial_baud` field omitted by legacy RAWBURST 0.1.3. Its own final A-off check
therefore failed closed; a dedicated recovery preflight immediately afterward
passed identity and radio-off checks for A/B/C. The runner now admits this
missing field only for A/0.1.3 queried at the known 115200 baud, with four
regression tests. Commit `1ac1641` records the fix, failure receipt and recovery
preflight. A new clean-source build receipt for that commit includes 37
focused tests and a passing map; its SHA-256 is
`282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795`. The
repinned runner passes its local artifact gate. This receipt/pin batch still
needs commit, push and new exact-head CI before another attempt. The completed
1,545-test local suite predates this four-test regression batch; the 37-test
focused snapshot/build suite passes after it. This diagnostic is a tooling
qualification step, not a replacement for the higher-value A/C crossover.

The Workbench now exposes exact validated RAW32 transport words in a separate,
modeless, paged window. It rechecks payload and receipt SHA-256 values before
display, labels words as little-endian and opaque, and preserves the main plot
canvas. Synthetic, CF32 and CAP20 state do not enable the viewer. The
implementation is commit
[`1f7e3ad`](https://github.com/techrote/SDR8266/commit/1f7e3add5c806fb66efc1cb65bcba6fa17bcc536);
all six applicable exact-head hosted jobs pass. The combined local suite now
passes **1,472 tests**, including the crossover geometry and RAW32 analysis
updates.
Real-Tk tests cover both standard and minimum sizes,
page navigation, hide/reopen, on-screen geometry, no modal grab, and unchanged
plot limits. The separate CAP20 layout qualifier passes. Screenshot-level
inspection could not run because the Windows computer-use kernels failed to
initialize; the limitation is recorded in the active continuation. No physical
receiver, serial port, source, or RF activity is part of this viewer.

An offline RAW32 lag-structure tool now reports exact-word recurrence and
per-bit change profiles through word-index lag 64 on receipt-validated files.
Its eight-capture acqdiag-v2 report is **DESCRIPTIVE_ONLY**: A's two active
captures have 0.765 and 0.663 adjacent exact-word fractions; C's are 0.162 and
1.000, with one constant record. Source-off controls vary too. A separate
source-pinned canary qualification confirms that RAWBURST 0.1.9 copies,
CRCs and serializes the full word, while CAP20 masks its low 20 bits; synthetic
canaries survive host capture/replay/inspection, and the chosen decoder uses
only low-20-bit lanes. The upper `0x003` word found in every retained capture
is present before host replay, but its producer-level physical meaning remains
unknown. See the [method and report](../research/raw32-lag-structure-20261202.md)
and [evidence entry](EVIDENCE.md#raw32-word-lag-and-upper-word-canary-qualification--offline--2026-12-02).

The prior 32-capture RAWBURST 0.1.8 prefill screen crossed receivers A/C,
source-off/bounded-active and both prefill values (`0x5AA`/`0xA55`): all
65,536 returned words had upper value `0x003`, while integrity passed and the
registered prefill-follow gate failed. An exact source audit found the 0.1.8
and 0.1.9 capture-copy, four-byte CRC and RAW32 serializer paths identical;
0.1.9 changes the PREPARE/GO lifecycle only. A repeat two-prefill sweep is not
selected. The upper-field producer and physical meaning remain unknown. See
the [cross-version audit](../research/raw32-prefill-cross-version-audit-20261202.md).

The separate gain-step analyzer now reports `word >> 20` histograms per
capture and by receiver gain/source state across the full 2,048-word banks,
including the guard row. Its independent verifier reconstructs each histogram
from payload bytes. The descriptive summaries do not feed the signed-lane or
source-association gates; both existing decision outputs are unchanged. The
physical gain-step campaign remains **NOT-RUN** pending the measured layout.

The radio-off RAWBURST 0.1.9 synthetic serializer target canary is now
implemented with a target build and passing linked memory-map gate. Its
identity-bound Board A runner checks that the current application bytes match
the exact pinned RAWBURST 0.1.3 restore image before any write, restores after
any attempted install, and supports restore-only recovery. It has no custom
transmit path, applies no RF stimulus, and sends only `INFO?` and the explicit
synthetic `CANARY` command. Local focused tests pass 24/24 and the full local
suite passes 1,498 tests. Physical execution is **NOT-RUN** until the source and
artifacts are now committed: source [`5af5b04`](https://github.com/techrote/SDR8266/commit/5af5b045d11b81afb61ec239bc1dc433d1a5f38c),
artifact [`4f53f7e`](https://github.com/techrote/SDR8266/commit/4f53f7e3da5d341387ed0e527376088a9747d53c).
The 287,616-byte image SHA-256 is
`5D24832244400CCE9C15665C880E0F372FA794C9442DE0B7D06A5B21FB98B1A0`; its
clean-source build receipt and map are preserved in the specimen. Physical
execution remains **NOT-RUN** until exact-head hosted CI passes and a fresh
committed identity/status/off preflight is collected. See the
[canary specimen](../specimens/rawburst019canary/README.md).

The user's current arrangement has the boards hanging on leads at roughly
30 cm spacing; those positions are not sufficiently measured for the 48-bank
A/C receiver-by-position plan. The proposed
[nonconductive crossover fixture](../research/esp8266-crossover-rig-20261202.md)
sets Board B at a fixed source mark and P1/P2 at symmetric nominal 300 mm
radius points, with marked yaw, height and cable routes. This is **design
only**, not measured geometry, and must be replaced by actual values before
plan freeze. P1/P2 outcomes are station-bundle effects (position, source
bearing, cable path and room), not pure translation effects. The current
geometry schema does not bind Board B's height, yaw or USB route; version it
and add those source fields to the plan and block receipts before any physical
plan is frozen. P0 is conceptual and outside this plan. The P1/P2 crossover
remains the highest-value physical experiment; additional uncharacterized
boards remain outside the current hardware scope.
All six exact-head push jobs pass on
[`1e8068f`](https://github.com/techrote/SDR8266/commit/1e8068fbf92741df5c22bf328e8aafab5a83b717):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46934632793),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46934632747),
and [RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46934632737).
The long-code-bank workflow was path-filtered.

The current physical priority is the already implemented **48-bank A/C
receiver-by-position crossover**. The prior 24-bank long-code pilot passed
acquisition integrity, source-event eligibility and restoration but failed its
fixed source-association gate: A was 4/4 active and C 0/4. Board identity and
position were not crossed. The subsequent 14-capture COM12/COM24 phase-slope
screen used different firmware/clock settings and does not resolve that
confound. The crossover installs one pinned BANK32-0.1.2 receiver image to
both A and C (80 MHz, 115200 baud, channel 1, zero RX offset) and restores each
board's exact prior application image; the pilot install and target readbacks
confirm this matching. The crossover reports four A/C-by-P1/P2 cells
separately, retains the fixed scorer and controls, and provides first-failure
stop, exact restore and independent replay. It remains **NOT-RUN** until
operator-measured P1/P2 geometry around fixed Board B is recorded. Its
versioned geometry input binds
reference points and angle/height conventions, distance method, cable routes,
nearby-conductor status and placement fixation; the plan, runner, block receipts
and independent verifier validate the same record. Refresh the identity/off
preflight within 30 minutes of freezing the plan.

The crossover now uses plan schema `/3`, geometry schema `/1`, position-record
schema `/2`, and placement-confirmation schema `/2`. Its immutable geometry
record binds Board B source and receiver reference points, bearing zero mark,
shared bearing/height/orientation conventions, each distance and measurement
method, cable routing, nearby-conductor status/description, and placement
fixation. The preregistration, runner, block confirmation receipts and
independent verifier validate the same normalized record and digest. This
schema update has exact-head hosted qualification passed for all six applicable
jobs on
[`02af7a2`](https://github.com/techrote/SDR8266/commit/02af7a2de45107ebb20b7fc8df41839767c4aa9f):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46933161042),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46933160982),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46933160993).
The long-code-bank workflow was path-filtered and did not trigger. No crossover
plan is frozen; old `/2` records are rejected by design, with no physical
receipts rewritten. Authorized updates are in [issue #1](https://github.com/techrote/SDR8266/issues/1#issuecomment-7353350000)
and [Draft/HOLD PR #16](https://github.com/techrote/SDR8266/pull/16#issuecomment-7353351493).

The separate 36-bank PBUS gain-step comparison remains a candidate for the
different question of lane-code support versus receiver profile. Its
selector-only smoke passed and exact restoration passed, but the sample
comparison remains **NOT-RUN**. It does not answer the A/C source-attribution
confound and is secondary to the position crossover.

## Secondary candidate — BANK32 relative gain-step — selector smoke PASS / 36-bank capture NOT-RUN — 2026-12-02

This separate 36-bank randomized Board A receiver comparison crosses
readback-verified PBUS profiles 0, 1 and 2, with Board B held as the bounded
long-code source and Board C status-only. It tests whether RAW32 lane codes
extend beyond the signed-9 interval under fixed placement and source
conditions. The exact method, separate fixed source-association gate, global
control rule, source cap, restoration and calibration limits are in the
[method note](../research/raw32-gain-step-method-20261202.md).

The target image and static map pass, and the geometry-free source-off selector
smoke has passed: only Board A was flashed, profiles 0/1/2 passed reported
PBUS/layout readbacks, exact A 0.1.3 restoration passed, and all three boards
ended radio-off. No samples were captured and no TX command or RF stimulus was
used. The 36-bank physical plan and capture remain NOT-RUN. Measured
fixed-layout geometry is still needed before plan freeze. The preregistration
now requires the structured
`sdr8266-raw32-fixed-layout/1` record through `--layout-json`; the exact record
is stored in the immutable plan and revalidated by the runner and independent
verifier. The completed smoke's [preflight](../evidence/physical/raw32-gain-step-selector-smoke-20261202/preflight-20261202T151820Z/collection.json),
[run receipt](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/selector-smoke.json),
[restoration](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/restoration.json),
and [hash manifest](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/batch-manifest.json)
are retained together. The 12:39:37 UTC status/off snapshot
[reidentified A/B/C](../evidence/physical/raw32-gain-step-20261202/preflight-reconnect-20261202T123927Z/collection.json)
is retained as the earlier reconnect check. A newer 14:31:54 UTC
[identity-bound A/B/C status/off preflight](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T1431Z/collection.json)
matches all three expected firmware profiles and verifies every radio off,
with no failures or interruptions. This newer receipt is not a frozen-plan
preflight: after geometry is measured, refresh it if it will be older than
30 minutes at eventual plan freeze. A fresh reconnect/status-only check at
15:45:05 UTC again positively matched A/COM21 to RAWBURST 0.1.3, B/COM24 to
TX 0.1.18, and C/COM12 to RAWBURST 0.1.5 and verified all three radios off
([receipt](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T154455Z/collection.json)).
It used no capture or RF stimulus and made no firmware changes. COM28 remained
unmatched/unopened. No S3 or Pico endpoint was used. This is a current status
snapshot, not a plan preflight; after geometry is measured, refresh it within
30 minutes of plan freeze.

The committed selector-smoke receipts now have an independent offline checker
at [`verify_raw32_gain_step_selector_smoke.py`](../tools/verify_raw32_gain_step_selector_smoke.py).
It binds the eight-file manifest, source closure at the recorded Git head,
fresh identity-bound preflight, pre-INIT candidate OFF status, all three PBUS
readbacks, no-capture/no-TX scope, exact A restoration, and final all-off. The
[machine verification result](../evidence/offline/raw32-gain-step-selector-smoke-verification-20261202.json)
is PASS. Fifteen focused tests and the full 1,448-test unittest suite pass;
`compileall` and `git diff --check` pass. All seven exact-head hosted workflows
(14 jobs) pass on `0b42219`; links are in the
[evidence record](../docs/EVIDENCE.md#bank32-gain-selector-smoke--pass--restored-36-bank-capture-not-run--2026-12-02).
The receipt format omits per-call port/fingerprint fields in
the initial/final OFF wrappers; the checker calls out this limit while
cross-checking their aliases through the detailed preflight and pinned runner
source.

An early implementation on pushed commit 15d5773 changed the frozen
long-code runtime source closure and failed existing source-hash and
saved-synthetic-receipt checks. The correction restores the historical
runtime/config files to the 77b20d1 versions and isolates the gain candidate
under specimens/rawburst019gainstep. The prior BANK32-0.1.2 image remains
bit-identical. The initial failed CI result is preserved. Corrective
implementation commit `d767328` and evidence commit `d67f3dc` pass the
candidate build, map gate, full 1,399-test local suite, and all eight exact-head
push/PR workflows (16 jobs); see the
[qualification record](../docs/EVIDENCE.md#bank32-gain-step-candidate--target-build--physical-not-run--2026-12-02).

**Current continuation update — exact head `2c42461`:** commit `d0cd338`
enforces the measured layout schema, and commit `f3482aa` extends the
hash-pinned SDK call-argument audit. The audit maps a conditional static path
to 20 `ram_rfcal_rxiq` calls and up to 40 slot-18 callback calls if the runtime
entry gate passes. Runtime values, gate state, and ordinary-startup reachability
remain INCONCLUSIVE; firmware invocation is PROHIBITED and RAWBURST provenance
is NOT-ESTABLISHED. The local full suite passes 1,408 tests, including 50
gain-step and 9 ABI-audit tests. All seven triggered exact-head workflows pass:
[push broad](https://github.com/techrote/SDR8266/actions/runs/46901769092),
[PR broad](https://github.com/techrote/SDR8266/actions/runs/46901785695),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46901769040),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46901785452),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46901769156),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46901785652), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46901785853).
No board was flashed, captured, or transmitted in this continuation. See the
[active handover](../research/active-continuation-20261130.md), [method](../research/raw32-gain-step-method-20261202.md),
and [SDK audit receipt](../evidence/offline/rx-iq-get-mis-abi-audit-20261201.json).

The map/freezer mismatch is corrected: the actual target-layout receipt calls
its ELF digest `elf_sha256`, while the build receipt calls the same digest
`target_elf_sha256`. The freezer, physical runner, and independent verifier
normalize either field, reject malformed or conflicting values, and require a
passing map schema/claim/geometry contract bound to the exact target ELF. A
committed-receipt regression exercises the freezer end-to-end.

A geometry-free source-off selector smoke is implemented in
[`run_raw32_gain_step_selector_smoke.py`](../tools/run_raw32_gain_step_selector_smoke.py).
It flashes only Board A after exact 0.1.3 app-image readback, checks profiles
0/1/2 while B remains status-checked TX 0.1.18, performs no RX capture or TX
ARM/START, and attempts exact A restoration after every target-flash attempt.
The tested restore-only path can recover A when only A is connected and
reports missing B/C off checks as failure; a failed checkpoint write does not
prevent the restore attempt. The 18 focused map/smoke tests pass. Physical
selector execution remains NOT-RUN until exact-head hosted CI and a new live
A/B/C preflight. The 36-bank gain comparison still needs measured layout before
plan freeze.

## BANK32 A/C long-code source-attribution pilot — **SCIENCE FAIL / restored** — 2026-12-02

The exact-head-CI-qualified correction `6c82e40` enabled a one-shot 24-bank
pilot. Acquisition integrity, source-event eligibility, and exact A/B/C
restoration with final software-reported radio-off passed. The receiver
scientific score gate failed under its frozen zero-lag `|r| >= 0.80` rule:
Board A detected 4/4 active captures with all 8 controls below threshold;
Board C detected 0/4 active captures, also with all 8 controls below threshold.
The score gate was not retuned, captures were not retried, and receiver outcomes
were not pooled. Eight 3.1 s source starts used the 24.8 s aggregate commanded
duration cap; it is not a calibrated RF gate-time measurement.

Independent score replay v2 passes its raw-byte, metadata, schedule and fixed
score checks while reporting the campaign result separately as **FAIL**. The
preserved V1 replay failure is a schema mismatch: production scores do not
store the V1 verifier's required 32 q rows. A separate descriptive report finds
active normalized q contrast of about 47.5% on A and 11.8% on C, with C active
q magnitude elevated but weakly patterned. A fixed ±2-row lag diagnostic does
not resolve C's score miss. These measurements do not calibrate RF power,
sample rate or RF timing and do not distinguish board response from physical
placement/multipath.

A second independent replay counts signed-9-range boundary values `-256` and
`+255` under the chosen upstream-convention signed-10 decode. Active code-0
boundary-code counts are 0/3,840 on A and 3,758/3,840 (97.86%) on C; active
code-1 counts are 4,096/4,096 on both, while all 16 controls have zero. The
original V1 [receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive.json)
is preserved; V2 corrects its semantics in the current hash-bound
[receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive-v2.json),
SHA-256 `E9CEBA38CFBD52EE87D19A347B931ABCC2E7AB7CED50902EA3D7C87478BF78A`.
Local RAWBURST copies each word unchanged; the upstream decoder is an
implementation convention, not an Espressif format specification. The cause
is unresolved; these counts do not establish ADC provenance, analog clipping,
saturation, headroom, or RF level and do not change the scientific **FAIL**.
See the [source audit](../research/raw32-word-representation-audit-20261202.md).

The frozen plan, 24 raw banks, production analysis, replay v2, descriptive
diagnostics and restoration receipts are in the
[completed run directory](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/).
The fresh [10:57 UTC A/B/C identity/off preflight](../evidence/physical/raw32-longcode-pilot-20261202/preflight-reconnect-20261202T1056Z/collection.json)
is recorded separately.
The complete local repository suite passes **1,311 tests** and `compileall`
passes. Exact-head hosted CI for replay, diagnostics and evidence passes on
[`44a1dfd`](https://github.com/techrote/SDR8266/commit/44a1dfdbcf5388a29806362639cf38aa698ec0e7):
14 jobs across seven workflows succeeded. The [push host qualification](https://github.com/techrote/SDR8266/actions/runs/46863818835),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863818800),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863818842),
[PR host qualification](https://github.com/techrote/SDR8266/actions/runs/46863829065),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863829073),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863828999), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46863828992)
all passed.
The qualification-record documentation follow-up also passed all 14 jobs on
[`2d3bfbc`](https://github.com/techrote/SDR8266/commit/2d3bfbc908274688f2b0a186abf93e1e931038b8): [push host](https://github.com/techrote/SDR8266/actions/runs/46865924516),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865924797),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865924522),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46865934081),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865934056),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865934061), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46865934166).
The endpoint-replay/crossover-schedule commit
[`dd66363`](https://github.com/techrote/SDR8266/commit/dd6636319c0d202e9d941884e9c8df77ff5ede3b)
also passed 14/14 jobs: [push host](https://github.com/techrote/SDR8266/actions/runs/46868840839),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868840884),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868840975),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46868852902),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868852987),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868853031), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46868852959).
The next experiment candidate is an eight-block, two-position A/C crossover
with B fixed. Seed-randomize four blocks each of A@P1/C@P2 and A@P2/C@P1,
with two of each assignment in each four-block half, no run longer than two,
and strict alternation excluded; every block collects one source-off,
ARM-only, and bounded-active bank per receiver. The
48-bank schedule gives four repeats per receiver-position cell and sixteen
active starts (49.6 s aggregate commanded-duration cap). Keep the original
fixed score unchanged and report outcomes by cell. This remains unfrozen until
position labels, placement geometry, and operator move confirmations are
explicit.
The deterministic schedule preview passes its focused tests, and the separate
freeze/runner/analyzer/independent-verifier implementation is complete. The
final local snapshot passes 46 focused crossover/endpoint/ARM tests, all four
CLI help checks, compileall, diff-check, and **1,349 repository tests**. The
adversarial source/recovery audit found no remaining blocker. The new tools
bind a deterministic 48-bank plan, exact firmware and restore artifacts,
fresh all-board preflight, explicit position geometry, first-failure stop, and
restore-only recovery; source starts require a separate operator token. The
signed-9-range boundary-code fraction remains descriptive and separate from
the fixed scientific gate.

## Current continuation checkpoint — 2026-12-02 11:36 UTC

Fresh PnP enumeration and saved USB-fingerprint matching identified Boards
A/B/C at COM21/COM24/COM12. The status/off preflight passed for RAWBURST 0.1.3,
stopped TX 0.1.18, and RAWBURST 0.1.5 respectively; all report centered and
radio-off. The unmatched CH340 at COM28 was not opened. COM16/COM27 remain
excluded S3 interfaces and were not opened. The receipt is
[here](../evidence/physical/raw32-longcode-crossover-20261202/preflight-reconnect-20261202T113632Z/collection.json).

Commit `da40116` is pushed, but one push-side host test failed in the existing
ARM-response deadline timing test; its PR-side counterpart passed, as did the
other six hosted jobs. Root cause was a Windows scheduling margin in the fake
serial test, not a production-path defect. The local test now uses the
production `perf_counter` basis and a 100 ms late arrival; it passed 100
repetitions. Before freezing a plan, record P1/P2 distance, bearing, height,
orientation, and cable route relative to fixed Board B; then use a fresh
fingerprint-bound all-board status/off preflight. No physical plan is frozen
and no crossover capture has occurred. The initial implementation commit
`6efcd52` passed 14/14 hosted jobs. A read-only method review then identified
odd/even time-order aliasing in strict alternation. The current plan schema v2
uses seeded randomized assignments stratified so each four-block half contains
two blocks of each assignment, with no run longer than two and strict
alternation excluded. Corrected commit `f03c5e9` passed all 14 exact-head jobs
across seven workflows: [push host](https://github.com/techrote/SDR8266/actions/runs/46880633906),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46880633885),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46880633869),
[PR host](https://github.com/techrote/SDR8266/actions/runs/46880648673),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46880648686),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46880648749), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46880648785).

After CI, fresh PnP enumeration matched saved A/B/C CH340 fingerprints to
COM21/COM24/COM12. Status/off checks passed for RAWBURST 0.1.3, stopped TX
0.1.18, and RAWBURST 0.1.5; all centered and radio-off. The unmatched COM28
was not opened; no S3 or Pico endpoint was operated. See the
[fresh preflight](../evidence/physical/raw32-longcode-crossover-20261202/preflight-postci-20261202T122848Z/collection.json).
A first host wrapper failed before PnP enumeration because of Python module
shadowing; no port was opened. Its [attempt receipt](../evidence/physical/raw32-longcode-crossover-20261202/preflight-attempts/preflight-python-path-shadow-20261202T1228Z.json)
preserves the exact failure. P1/P2 geometry relative to fixed Board B remains
the last input before a physical plan can be frozen.

## BANK32-0.1.2 source-off long-code smoke — **PASS / restored** — 2026-12-02

On exact-head hosted-CI PASS commit `807e3d4d5b29b09ad24b2c29851dd34f6e418644`,
fresh status-only preflight positively reidentified A/COM21 RAWBURST 0.1.3 /
80 MHz / 115200, B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 /
160 MHz / 460800; all were centered and radio-off. The frozen one-capture
Board C plan is
[`preregistration.json`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/preregistration.json),
SHA-256 `4E9E805E406B58B9724FFFA58106CB3BFA565829E200581F3B9990693CD6C816`.
It completed one source-off 32×64 RAW32 bank with 2,048 changed words, zero
outside/guard words, zero missed deadlines, 18 µs maximum firmware
wait-release lateness and 10–34 µs metadata-start lateness. Payload SHA-256 is
`59D6E47F3F3AABB1C0E021A2B669A279E232A374904A7DD749F87048A69724DE`; metadata
SHA-256 is `CF37462034A54B3A995E95768382228E8780066BDC2D9A6D4CD2E9F66B77931A`.
Exact C 0.1.5 application-image readback and final A/B/C radio-off receipts
pass. Board B received status queries only; there was no ARM or START. All row
timing is CPU-local, not RF/sample-clock calibration. The
[`run.json`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/run.json),
[`capture sidecar`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/capture/bank.bank.json),
[`restoration`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/restoration.json),
[independent smoke verification](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/independent-verification.json),
and [preflight](../evidence/physical/raw32-longcode-bank-preflight-20261202T0856Z/collection.json)
are preserved. The independent smoke replay passes all nine gates. The
standard-library campaign scorer replays raw bytes and fixed rows 0–30 scores;
it does not independently validate source-event acknowledgments or restoration,
which remain mandatory production-analysis gates. The current 79 focused
tests, compileall and diff checks pass locally. The 24-bank A/C
source-attribution pilot remains NOT-RUN pending exact-head CI and a fresh
status-only preflight.

## Board B ARM serial diagnostic — **PASS / restored** — 2026-12-02

The frozen, exact-head-CI-qualified
[`run-20261202T045030Z`](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/)
completed with one ARM, zero START, a complete 281-byte CRLF
`TX_ARMED ... center_mhz=2412` acknowledgment, ESTOP, exact TX 0.1.18
application-image readback, and fresh identity-matched A/B/C radio-off
postflight. The analyzer and the final
[independent v3 replay](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/independent-verification-v3.json)
pass. The first read waited 246.195 ms, below the old 250 ms per-read timeout;
its start was 9.7343 ms after the ARM write completed. The full ACK arrived
279.7809 ms after the write. This makes the q-transfer `readline()` partial
timeout a plausible explanation for `center_mhz=24`; missing raw UART bytes
in that failed run leave causation **INCONCLUSIVE**.

A later status-only check at 05:25:45 UTC reidentified A/COM21 RAWBURST 0.1.3,
B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5; all were centered and
radio-off. COM28 was unmatched/unopened; COM16/COM27 were not opened. See the
[current collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T0525Z/collection.json).
This status receipt predates the reader correction's hosted CI and is not a
plan preflight.

ARM gate-off register readback is not a measurement of RF-zero. No RF output,
spectrum, sample-clock calibration, or reliability result was obtained. The
initial pre-ARM startup/INFO failure remains preserved independently.

## Sparse BANK32 q transfer after ARM reader fix — **PASS / restored** — 2026-12-02

Commit `8abd841` added the host-side ARM reader correction: 3 s absolute
deadline, one-byte reads, 512-byte/4,096-read per-line bounds, eight-line
startup bound, 25 ms per-read scheduling tolerance, exact CRLF framing and all
13 fixed TX 0.1.24 fields. Partial or malformed acknowledgments fail closed
and route through ESTOP. The independent analyzer replays raw ARM reads and
source-control receipts. Full suite on that commit: **1,236 tests in
114.274 s**; compileall and diff checks passed. All 12 exact-head push/PR jobs
passed; no target firmware changed in that source correction.

After the 06:00:02 UTC status-only preflight, a fresh immutable 24-bank plan
was frozen at
[`run-20261202T0600Z-reader-8abd841`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/preregistration.json),
SHA-256 `0706350CAD29EF58806C6B078FD30489F07675D1682173675EEAF80B15A51B40`,
seed `60373811`, threshold `q=0.16`. The plan/evidence commit `8c65a3f`
passed all 12 exact-head hosted jobs before execution. Its
[run](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/run.json)
stopped at sequence 2, Board A bounded-active. Sequence 1 source-off passed
integrity replay at `q=0.01603727`. At sequence 2, BANKREADY and the complete
281-byte ARM acknowledgment passed, but host READY-to-GO took 1,660.5515 ms,
over the fixed 500 ms bound and 1,500 ms lease. The runner sent ESTOP, withheld
GO, sent no TX START, and recorded 0 ms commanded gate-on. The independent
[analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/analysis.json)
reports acquisition/source-control **FAIL**, q transfer/execution
**INCOMPLETE**, and target installation, exact restoration, and fresh all-board
radio-off **PASS**. No calibrated RF-zero measurement exists.

The 285 single-byte reads took 244.973 ms total, but 1,407.055 ms accumulated
between calls (median gap 4.977 ms). PySerial 3.5's
[timeout setter](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialutil.py)
reconfigures an open Windows port on every assignment, even when the value is
unchanged; its [Windows backend](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialwin32.py)
reapplies COM state. The host reader now skips redundant assignments while
preserving one-byte framing, exact raw receipts, timeout restoration, the hard
deadline and the 500 ms READY-to-GO stop bound. Independent audit confirmed a
late read still fails closed; Windows timeout granularity can delay an already
failing deadline-edge response. The full suite passes **1,236 tests in
127.520 s**, and compileall/diff checks pass. This physical plan is closed; do
not retry sequence 2. Commit `61ed41f` passed all push jobs; its PR host suite
exposed a flaky mock delay that began before the ARM command. The fixture now
anchors delay to the command write. Commit `2a4c245` passed all 12 exact-head
hosted jobs; its full local suite also passes (**1,236 tests in 112.285 s**).

The 06:50:58 UTC identity/off preflight passed for A/COM21 RAWBURST 0.1.3 / 80
MHz / 115200, B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 / 160 MHz
/ 460800. All are ESP8266EX, centered, and software-reported radio-off. COM28
remained unopened; COM16/27 were not opened. The new immutable 24-bank
[`plan`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/preregistration.json)
uses `q=0.16`, seed `1013669533`, and SHA-256
`AAEA7EF7D811013E0E14F0AA9D8A023552AD353ABF6B5E89C1EE348D997167CB`. The
preflight was fresh at freeze. Commit `84b6a93` passed all 12 exact-head hosted
jobs, and the frozen-plan audit passed with zero source-hash mismatches. The
plan completed all 24 cells. Independent [analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/analysis.json)
passes acquisition integrity, source control, installation/readback,
first-failure execution, receiver-separated q transfer, and restoration/
postflight. All 8/8 active banks exceeded `q=0.16`; all 16/16 source-off and
ARM-only controls were below it. A active q: 0.2951–0.4416; A controls:
0.0046–0.0211. C active q: 0.4535–0.5342; C controls: 0.0078–0.0451.
Each active event returned the 281-byte 2412 MHz ARM ACK in 282.393–283.487 ms
(median 283.003 ms), then passed its fixed start/edge/stop gates. Exact original
A/B/C images read back and fresh postflight confirmed all three radio-off.
Eight starts retain the 320 ms commanded gate-on upper bound. No RF edge,
output, or sample-clock calibration was made.

The q-transfer question is answered for sparse BANK32; further q-only
replication has low value. The follow-up host-only [TX021 fixed-window study](../research/tx021-fixed-window-study-20261202.md)
also passes: all six matched blocks separate active from both controls at 32,
64, 128 and 256 words, and every directly replayed window agrees with the
existing q reference. Because the original active stimulus was a 30 ms tone,
this does not establish 31-chip recovery or sample-time alignment. Use 64-word
rows as a practical candidate for the next preregistration, then implement a
bounded 31-chip long-code BANK32 snapshot and a prequalified fixed-alignment
matched-code analyzer. The pilot carries no CRC. The existing 31×64 layout candidate has a
compile-only receipt, so next work is runtime capture and decoding. Keep the
two earlier stopped q-transfer plans immutable and unpooled.

## Superseded pre-run continuation — Board B ARM serial diagnostic — 2026-12-02

The sparse BANK32 q-transfer experiment stopped at the first failed cell and
was restored; its frozen plan is closed. The next bounded question is whether
the earlier malformed ARM acknowledgment reflects the host's byte-at-a-time
serial reader or remains reproducible with exact chunked UART capture.

The first one-event diagnostic attempt stopped before ARM because it did not
receive a complete TX 0.1.24 safe-off `INFO`. It captured 21 unterminated boot
bytes, then a 354-byte startup/`TX_BOOT` line and a 44-byte partial HELLO over
one-byte reads before the 2 s response deadline. The parser correctly requires
a complete `type=info` response. The command ledger contains only `INFO\n`;
ARM intent/count and START count are zero. The exact TX 0.1.18 image was
restored and read back, and all three board postflight checks passed. The
[run receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/run.json),
[original analysis](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/analysis.json),
and [restoration receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/restoration.json)
remain unmodified. A `no_tx_start` analyzer failure is a failed completed-run
gate, not evidence that a START command was issued; the raw command ledger is
the basis for the observed command count.

The current working implementation in
[`serial_byte_capture.py`](../python/sdr8266/serial_byte_capture.py),
[`run_raw32_tx_arm_probe.py`](../tools/run_raw32_tx_arm_probe.py), and
[`analyze_raw32_tx_arm_probe.py`](../tools/analyze_raw32_tx_arm_probe.py)
adds bounded available-byte reads, raw chunk receipts, suffix-preserving
pushback, an immediate pre-write serial-queue guard, and a receipt verifier
that binds the guard to the ARM write. Timing output separates later host
read calls from any bytes that shared a chunk with the historical prefix.
Focused tests pass 17/17 serial-capture and 39/39 ARM-probe cases. The full
local suite passes **1,212 tests in 108.160 s**; `compileall` and
`git diff --check` pass. Commit `3952222` passed all 12 exact-head push/PR
hosted jobs.

The 04:07:51 UTC preflight matched A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200,
B/COM24 stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 / 160 MHz / 460800; all
were centered and radio-off. COM28 was unmatched/unopened; COM16/COM27 remain
excluded. The [preflight collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T040742Z/collection.json)
is the source for these dated identities, not a substitute for the required
post-CI recheck.

The post-CI identity/off preflight passed at 04:50:30 UTC. Saved fingerprints
matched A/COM21 RAWBURST 0.1.3 / 80 MHz / 115200, B/COM24 stopped TX 0.1.18,
and C/COM12 RAWBURST 0.1.5 / 160 MHz / 460800; all centered/radio-off. COM28
was unmatched/unopened; COM16/COM27 and Pico remained unused. The
[fresh collection](../evidence/physical/raw32-tx-arm-probe/preflight-20261202T045011Z/collection.json)
passed the preregistration validator. The new immutable plan
[`run-20261202T045030Z`](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/preregistration.json)
is **NOT-RUN**, SHA-256
`C9F63FA6255D4727D6599BDCD22BE0B2976DA076D5CEE6FC54C25A48038FA05A`; it is
bound to that preflight at 14.6 seconds old and to 28 implementation hashes.
The plan/evidence commit and its exact-head CI are the last gates before the
one-event physical run; the preflight must still be within its 30-minute
freshness window. The original plan and failed attempt remain immutable.

The successor run remains one ARM maximum, no START, followed promptly by
ESTOP/fresh safe-off INFO, exact TX 0.1.18 restoration, image readback and
fresh A/B/C radio-off checks. Its result can qualify host-visible protocol
behavior only; ARM does not prove RF silence, and this batch does not calibrate
RF output or sample rate. The Pico is not needed and its cable is available.

## Completed physical batch — sparse BANK32 q-transfer screen — **INCOMPLETE / restored** — 2026-12-02

The next experiment asks whether the fixed TX021 `q=0.16` full-record
classifier transfers from contiguous RAW32 captures to sparse 32×64 BANK32
captures. Its fixed schedule is four randomized blocks × receivers A/C ×
source-off, ARM-only, and bounded-active (24 banks). It applies q only to a
complete 2,048-word bank and keeps the two receivers' results separate. Each
receiver must have all four active banks above 0.16 and all eight controls at
or below 0.16.

The method, immutable-plan builder, hardware runner, independent artifact
replay, and focused tests are implemented in
[`raw32_q_transfer.py`](../python/sdr8266/raw32_q_transfer.py),
[`preregister_raw32_q_transfer.py`](../tools/preregister_raw32_q_transfer.py),
[`run_raw32_q_transfer.py`](../tools/run_raw32_q_transfer.py), and
[`analyze_raw32_q_transfer.py`](../tools/analyze_raw32_q_transfer.py). The plan
pins all transitive source/build dependencies, artifact identities, the fresh
A/B/C identity-and-off receipts, schedule seed, fixed thresholds, and output
paths. Its file is created exclusively and marked read-only. Source-off sends
no ARM or START; ARM-only requires the gate-off acknowledgment and a safe stop;
active START waits at least 2 ms after BANKSTART and requires the gate-readback
ack within 15 ms, a complete eight-edge trace, and pattern-complete stop. The
cap is eight starts / 320 ms aggregate commanded gate-on. No cross-device clock
map is used. CPU timing and gate-register readback do not measure an RF edge.

The analyzer also rechecks the saved Board B INFO profiles, ARM/STOP/timing
wire lines, installed image hashes and target firmware versions. It rejects
BANK32 0.1.0 records for this frozen 0.1.1 profile. The implementation closure
uses normalized UTF-8/LF text hashes so Windows checkout conversion does not
change source identity; firmware images and saved evidence retain exact-byte
hashes. Historical raw build hashes remain recorded, while target source checks
use the normalized hashes already present in the build receipts.

The separate [`raw32_bank_spectrum.py`](../python/sdr8266/raw32_bank_spectrum.py)
and [`analyze_raw32_bank_spectrum.py`](../tools/analyze_raw32_bank_spectrum.py)
tools validate BANK32 sidecars and metadata, transform each 64-word row
independently, and report DC, per-row spectra, and row-power variation in
cycles/sample. They never join rows across inter-row gaps or apply a detection
threshold. An independent direct-DFT fixture checks the FFT output. The
corrected retained Board C source-off BANK32-0.1.0 bank passed integrity and is
summarized in the [derived report](../evidence/derived/raw32-bank-source-off-spectrum-20261202.json).
Median Hann-weighted AC RMS is 0.003255 normalized code; zero-based row index 6
has the largest row RMS (0.221935) and a descriptive maximum at −5/64
cycles/sample. Row index 27's maximum at +5/64 is about 22 times lower in
power. The averaged spectrum is
therefore strongly variable across rows. One source-off bank cannot distinguish
ambient RF from receiver or acquisition behavior; this is not a stable-tone or
source-attribution result.

The corrected analyzer's focused suite passes **14/14** tests, including the
actual omitted receiver `center_mhz` schema and rejection of an explicit
nonzero value. The full repository suite passes **1,156 tests in 153.982 s**;
compileall, analyzer CLI help, and diff checks pass. Implementation commit
`1ef9db5` passed all 12 jobs across six exact-head push/PR workflows. After fresh PnP enumeration
and saved-fingerprint matches, the 01:38:38 UTC status-only preflight passed:
A/COM21 is RAWBURST 0.1.3 / 80 MHz / 115200, B/COM24 is stopped TX 0.1.18 / 80
MHz / 115200, and C/COM12 is RAWBURST 0.1.5 / 160 MHz / 460800. All three
profiles are centered and radio-off; Board B also passed ESTOP and shutdown
checks. COM28 remains unmatched and unopened; COM16/27 remain excluded.

The 24-cell q-transfer plan froze at seed `1118428927`, threshold 0.16, and
SHA-256
`623083BF8F1BD7D3319ED5CA8507F6A0761A77E60FDEC29DF6644D3AC5CB48F5` in
[`run-20261202T0138Z`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/).
Its preflight collection is
[`here`](../evidence/physical/raw32-q-transfer-20261202/preflight-20261202T0138Z/collection.json).
Execution ran 2026-12-02 01:50:07–01:56:37 UTC and stopped at the first failed
cell: sequence 18, block 3, Board A bounded-active. The ARM response was
`TX_ARMED channel=1 center_mhz=24`; the required fixed profile is 2412 MHz.
The runner sent no `TX START` for that cell and issued ESTOP. It saved only the
decoded response string, not raw UART bytes or terminator, so the cause is
unknown. Do not retry or replace any cell.

The first 17 complete banks each pass independent capture replay. Sequence 18
has no complete payload/metadata, so acquisition integrity is **FAIL** for the
run. The response mismatch makes source control **FAIL**. Five preceding
bounded-active events pass their host/firmware order and stop gates, with a
200 ms commanded gate-on upper bound against the frozen 320 ms cap; these are
not independently measured RF edges or output. All 12 completed controls are
at or below q=0.16 and all five complete active banks are above it, but neither
receiver has its required 4/4 active and 8/8 control cells. A has 2/4 active
and 6/8 controls; C has 3/4 active and 6/8 controls. The classifier-transfer
gate is **INCOMPLETE**, with no pooling, replacement, or threshold change.

The original [`analysis.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis.json)
incorrectly marked target installation/readback **FAIL** because it required
receiver `center_mhz=0`, a field omitted by BANK32-0.1.1 `reportIdentity()`.
The post-run [`analysis-corrected.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/analysis-corrected.json)
accepts the absent field while retaining channel 0, radio off and zero RX PLL
offset checks; an explicit nonzero center still fails. It hashes and preserves
the original report. This correction changes only target installation/readback
from **FAIL** to **PASS**: the overall result remains **FAIL / INCOMPLETE**.

Exact original images were read back for A/B/C and fresh postflight confirms all
three radio-off: A RAWBURST 0.1.3 / 80 MHz / 115200, B TX 0.1.18 stopped, C
RAWBURST 0.1.5 / 160 MHz / 460800. See the
[`run.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/run.json),
[`restoration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/restoration.json),
and [`postflight`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/postflight/collection.json).
The completed experiment establishes no RF calibration, row-to-RF timing,
sample meaning, absolute RF output or sample rate.

Next, diagnose the single malformed ARM acknowledgment with one bounded,
ARM-only Board B probe: capture exact UART bytes, line terminator, chunk timing
and timeout state, issue no START, then ESTOP, verify fresh INFO radio-off,
restore exact TX 0.1.18 and verify its image readback. Freeze a separate plan
and repeat identity/off preflight before touching hardware. The Pico remains
unused for this ESP8266 batch; its USB cable is free.

## Completed batch — UART SYNC transport diagnostic — **PASS / restored** — 2026-12-02 00:15 UTC

The radio-free serial diagnostic firmware, preregistration builder, three-board
runner, exact-image restoration/recovery path, and independent analyzer are
implemented. Both 80 MHz ESP8266 target images build and pass image validation:
115200 baud SHA-256
`21BF6FAADB272CD6838D01573F0E48990F4715ACA6FA3822FCF43F9447D3632E`; 460800
baud SHA-256
`C42DA8A58CC492191B918E6533B665C59C14C18F170958978F56DCD43FF1755C`. Source
SHA-256 is
`5653BA027F60E86AE0FC4F4D525CD2647B4FFAC4866D8E4F799A78F3FF3CBA9D`.

The fixed schedule is 54 board/baud/length/block cells and 324 `SYNC`
exchanges. Three randomized blocks use 9/41/73-byte replies. The preregistered
monotonic and ±20% 8N1 slope gate predicts 86.8056 µs/byte at 115200 and
21.7014 µs/byte at 460800. The 9-byte/460800 software-clock budget is ≤1.25 ms
per board and ≤2.5 ms for B+A and B+C. These limits characterize only the
serial diagnostic image; restoration resets its timebase, so any later
source/RX experiment must map clocks in that experiment's instrumented session.
The target has no Wi-Fi, PHY, RX, or TX APIs, and the run uses no capture or RF
stimulus.

The first 54-cell plan
[`run-20261201T2312Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/preregistration.json)
was frozen at SHA-256
`29DDC9586EA49D6336C316EDDBDF3AB4A42A094BE579E00A0D7FDE44E97439C1`, seed
`1108897813`, and remains immutable. Its first physical attempt stopped before
the first exchange and restored all boards; the host retry fix described below
addresses the observed timeout path. The follow-up 54-cell plan
[`run-20261201T2350Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/preregistration.json)
is separately frozen at SHA-256
`2BB5863005249601295E0F8EA1B4E44A35031A792088B10B7991F9A2F1A05C61`, seed
`3820491170`, bound to implementation head `54ac900`, and executed as a
separate immutable successor. Its preflight passed at 23:49:55 UTC, fingerprint-matched A/COM21,
B/COM24, and C/COM12 to their exact restored profiles, and verified all
three radio-off; COM28 was unmatched and unopened. The preflight was 22.7 s
old at plan freeze and 15m38s old at execution start, within the 1,800 s run
limit. Plan and four preflight receipts were committed as `9555d8f`; all six
exact-head push/PR workflows passed.

The first physical execution at 23:27–23:29 UTC stopped at Board A / 115200
before any scheduled exchange. The diagnostic image flashed and read back at
the frozen hash, but the host timed out waiting for its `INFO` line while
skipping non-ASCII boot output. The
[execution receipt](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/run.json)
records zero cells, no capture, no TX command, and no RF stimulus. Independent
analysis is `INCOMPLETE`, acquisition integrity is `INCONCLUSIVE`, and the
serialization and clock-map gates are `NOT-RUN`.

The likely defect is the host startup handshake: `_query_info` intends three
probes, but the first `_read_line` timeout escapes instead of retrying. The
garbled line is consistent with ESP8266 ROM boot output sampled at a different
baud, but the exact raw bytes were not retained and this reset hypothesis is
not proven. Firmware source, PlatformIO baud macro, frozen artifact and
flash/readback hashes agree. The code fix is host-only; this physical plan
must not be reused or edited.

Restoration and closeout passed at 23:29:44 UTC. Board A's exact original
RAWBURST 0.1.3 application was reflashed and read back at its pinned hash;
Boards B/C were not flashed and their exact pre-run image hashes had passed.
All three final original-profile radio-off checks and the fresh all-board
postflight passed. Receipts: [installation](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/installation.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/restoration.json),
[postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/postflight/collection.json),
and [offline analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/analysis.json).

The host-only INFO startup retry is implemented: it catches a bounded INFO
timeout, records each probe outcome, and waits a fixed 100 ms between at most
three probes. Fake-serial tests cover boot noise plus first-command loss
followed by recovery, and permanent timeout after the fixed attempt bound; the
focused runner suite passes 6/6; the post-fix full suite passes **1,106 tests in
122.430 s**, and compileall and diff checks pass. Commit `54ac900` passed all
six exact-head push/PR workflow runs (12 jobs). The successor run executed
00:05:32–00:15 UTC and passed 54/54 cells / 324 exchanges. Acquisition
integrity, all 18 monotonic/±20% 8N1 serialization checks, the 9-byte/460800
software-clock budget and exact restoration passed. Independent replay of the
offline analysis matched its receipt exactly. Source association is
`NOT-RUN`; no TX command, capture or RF stimulus occurred. Median observed
slopes for A/B/C were 84,988 / 86,776 / 87,070 ns/byte at 115200 baud
(expected 86,806), and 22,652 / 21,361 / 21,476 ns/byte at 460800 (expected
21,701). Clock-map uncertainties were A 1.187 ms, B 0.973 ms and C 0.964 ms;
combined B+A and B+C were 2.160 ms and 1.936 ms, within their fixed limits.
These are diagnostic-image software-clock results only, not RF/sample-clock
calibration. See the [run](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/run.json),
[analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/analysis.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/restoration.json),
and [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/postflight/collection.json).
All three exact original application images read back and all three final
radio-off checks passed.

The validator correction handles the literal `"80000000L"` CPU setting and
checks exact CPU/flash values, source/config/environment, deterministic target
paths, and duplicate receipt metadata; the live runner revalidates the full
artifact binding. Commit `4f13699` passed target firmware build but its hosted
Windows suite found three source/config hash failures after checkout changed
LF text to CRLF. The
[machine receipt](../evidence/offline/uart-sync-diagnostic-hosted-failure-20261201.json)
preserves that failure. Commit `5fc9cd3` canonicalizes UTF-8 source hashes to
LF and passed the full local suite (**1,104 tests in 113.093 s**, focused
diagnostic tests 19/19) plus all 12 push/PR hosted jobs. The six exact-head
workflow runs are linked from the
[active continuation](../research/active-continuation-20261130.md).

The next physical experiment is a new timing-independent sparse BANK32
whole-bank q-transfer screen. TX021/TX022 support `q=0.16` on contiguous
records, but its transfer to a sparse 2,048-word BANK32 capture is unresolved.
The one retained source-off bank independently measured
`q=0.01070014355197763`; that is a single post-hoc control only. Use 24 banks:
four randomized blocks × receivers A/C × source-off, PHY-prepared ARM-only,
and bounded-active. Per receiver, require all four active whole-bank q values
above 0.16 and all eight controls at or below it; do not pool receivers or
threshold individual rows/windows.

Use the existing TX 0.1.24 fixed four-pulse event for each of eight active
banks (≤320 ms aggregate commanded gate-on). Require START at least 2 ms after
BANKSTART, acknowledgment within 15 ms, the complete eight-edge timing trace
(each edge ≤2 ms late), and pattern-complete stop. Source-off sends no ARM or
START. ARM-only confirms PHY preparation and gate-off, but is not verified
RF-off. A new runner/plan will preserve identity, integrity, first-failure,
exact-image restoration and all-board radio-off gates. It will not use the
failed cross-device clock-map acceptance rule; the SYNC map resets with its
diagnostic firmware and cannot be transferred. Stop on the first failure and
make no replacement captures. A pass supports whole-bank source association
only, not row-to-RF alignment, sample meaning, calibrated RF level, or sample
rate.

Report this completed SYNC result on issue #1 and Draft/HOLD PR #16. Keep PR
#16 open/draft; no merge. The Pico is not in use and its cable is free; no S3
endpoint is in scope.

## Closed row-timed attempt — 2026-12-01 21:34 UTC (historical)

The frozen 24-bank A/C experiment remains **NOT-RUN**; its separate execution
stopped at the first source-off bank after a valid 32×64 capture because the
software clock-map uncertainty gate failed. Acquisition integrity passed for
that one bank; source association is **NOT-RUN**, and no `TX START` or controlled
RF stimulus occurred. Independent payload/metadata hashes and exact A/B/C
application restoration are recorded in the
[run report](../research/raw32-pulse-envelope-run-20261201.md) and
[machine receipts](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/).

A fresh status-only identity/off check at 21:33:45 UTC again positively matched
A/COM21 RAWBURST 0.1.3, B/COM24 TX 0.1.18 stopped/off, and C/COM12 RAWBURST
0.1.5; all three final radio-off checks passed. COM28 was unmatched and
unopened. The Pico and excluded S3 devices were not used.

This historical entry's selected serial-only SYNC diagnostic has been built;
its implementation and current scope are recorded at the top of this roadmap.
The diagnostic-image clock maps do not qualify a later source/RX session after
the timebase resets. Any later timing screen must map clocks in its own
instrumented session. The full protocol, schedule, and interpretation gates
are in the [dated run report](../research/raw32-pulse-envelope-run-20261201.md).

## Superseded pre-run snapshot — row-timed screen — 2026-12-01 21:01 UTC

The 24-bank A/C row-timed bounded-source implementation is **NOT-RUN**. No
target image from this batch has been flashed or transmitted. The [20:40 UTC
status-only preflight](../evidence/physical/raw32-pulse-envelope-preflight-20261201T204055Z/collection.json)
matched saved A/B/C identities and expected firmware;
all radios were off, with no capture or RF stimulus. COM28 was enumerated but
unmatched and unopened. Refresh identity and status after hosted qualification
if this preflight has expired. Pico and S3 endpoints remain unused; the Pico
cable is free.

Hosted firmware receipts on `204af71` failed because CI built TX timing 0.1.22
but not the 0.1.23/0.1.24 images required by the receipt collector. The workflow
now has explicit builds for both images and a host test that keeps all timing
receipt targets represented in CI. A preregistration/runtime mismatch is also
corrected: row-coverage minima are a fixed post-run gate, so valid balanced
banks continue without replacement; inadequate coverage produces
`INCONCLUSIVE-TIMING-COVERAGE`. The preregistration and analysis schemas are
version 3. Independent synthetic clock-skew tests cover +300 ppm and -450 ppm
maps, including uint32 wrap. A separate legal-bound counterexample shows the
fourth pulse can lack a fully classifiable row when the clock and edge
envelopes reach their registered maxima; this is a modeled timing outcome, not
a physical observation, and is now covered by a deterministic test.

Commit `5bf75f8`, `9272e71` and `c68332d` each pass all 12 hosted checks. A
local freeze attempt found that the preregistration expected
`preflight_safe_off.all_off`, a field the producer does not write. The freeze
tool now checks `all_devices_radio_off_verified` and each A/B/C safe-off result,
radio state, port and USB identity. Four regression cases cover producer-shape
acceptance, identity mismatch, port mismatch and stale collections. A second
consumer in the runner had the same obsolete `.all_off` check; a read-only
safety audit found it before any physical run. The runner now binds the
aggregate and each board's safe-off alias, radio state, port and identity to
the frozen plan. Three regression cases cover producer-shape acceptance,
identity mismatch and a false aggregate. The runner suite passes 9 tests and
the preregistration suite 4 tests; the full suite passes **1,074 tests**.
Compileall, CLI help and diff checks pass. The 12 checks on `c68332d` predate
the runner correction; the new commit needs exact-head hosted qualification.
Refresh the 20:40:55 UTC preflight if it expires before the run, then freeze a
new plan and execute the one-shot screen. PR #16 remains Draft/HOLD; no merge.

## Superseded continuation snapshot — 2026-12-01 17:01 UTC

The corrected Board C source-off bank smoke and exact app-image restoration
passed; the all-board radio-off receipt is **PASS**. Commit `56df5b1` passed
all 12 hosted jobs before the run. The separate standard-library verifier
passes 33 checks on the saved plan, image readbacks, metadata/payload, timing
fields and final safe-off; four synthetic verifier tests pass. The full local
suite passes **1,013 tests in 80.682 seconds**, with compileall and diff checks
passing. See the [completed two-attempt report](../research/raw32-bank-smoke-20261201.md)
and linked machine receipts.

The scientific next batch is the separate 24-bank time-resolved pulse-envelope
screen, preceded by implementing its missing bounded TX 0.1.22 gate-readback
trace and dual-serial bank/TX coordinator. The source-off smoke does not
establish source association or sample semantics; the next screen's 64-word
rows remain descriptive. Its proposal is
[here](../research/raw32-bank-pulse-envelope-next-experiment-20261201.md).
PR #16 remains open Draft/HOLD; no merge.

## Superseded status snapshot — 2026-12-01 16:51 UTC

Corrected source-off `BANK32-0.1.0` execution on Board C is **PASS**. Commit
`56df5b1` passed all 12 hosted push/PR jobs before the physical run. The
successor plan and its complete [run](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/run.json),
[capture sidecar](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/capture/bank.bank.json),
[installation](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/installation.json),
and [restoration](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/restoration.json)
receipts are linked from the [batch report](../research/raw32-bank-smoke-20261201.md).

All 32×64 rows passed count/status, marker, metadata/payload CRC, guard/outside,
lease and timing gates. The firmware wait-release maximum was 17 µs; the later
metadata-start maximum was 33 µs, within the unchanged 1,000 µs limit and in the
source-defined order. Inter-row starts were 2,178–2,206 µs, median 2,200 µs.
These are one-run CPU-local scheduling measurements, not RF timing or sample
clock calibration. Heap was 31,864 bytes before INIT and 30,896 bytes at
receiver-off completion.

Exact Board C 0.1.5 app-image readback restoration passed, as did the final
all-board radio-off checks. No `TX START` command or controlled source event
occurred; ambient RF was not measured. Final Board C profile is RAWBURST 0.1.5
at 160 MHz/460800 baud; A is RAWBURST 0.1.3 and B is stopped TX 0.1.18. COM28
was enumerated but unmatched and unopened. No S3 or Pico/ESP8285 device was
operated.

**Next selected implementation:** add the bounded TX 0.1.22 gate-readback
timing-trace producer plus a dual-serial bank/TX coordinator, then preregister
the separate 24-bank, two-receiver pulse-envelope screen. Use four source-off,
four PHY-prepared gate-off and four bounded-active banks per receiver; treat
each bank as one replicate and short-window q64/pulse-gap metrics as descriptive.
Do not transfer the full-record `q=0.16` gate to 64-word rows. The
[proposal](../research/raw32-bank-pulse-envelope-next-experiment-20261201.md)
and its source/stop requirements remain design-only until that implementation
is complete.

PR #16 remains open Draft/HOLD; no merge.

## Superseded pre-run status snapshot — 2026-12-01 16:36 UTC

The first frozen Board C `BANK32-0.1.0` source-off plan remains immutable and
its physical run is **FAIL** at the host's strict `BANKEND max_lateness_us`
equality check. The target transferred all 32 rows; payload/metadata integrity,
row status/count, payload markers and metadata-start schedule passed. The old
parser did not preserve the consumed BANKEND line, so its firmware lateness
value is unrecoverable. The [dated report](../research/raw32-bank-smoke-20261201.md)
links the exact run and restoration.

The corrected parser saves the raw end line and rows before checks, bounds both
CPU-local lateness metrics to 1,000 µs, and enforces their source-defined order
instead of equality. The threshold is unchanged. The full suite passes **1,009
tests in 84.144 seconds**; compileall, CLI help and `git diff --check` pass.

Fresh status-only A/B/C identification at 16:33:57 UTC matched the saved
fingerprints and expected profiles: A/COM21 RAWBURST 0.1.3, B/COM24 TX 0.1.18,
C/COM12 RAWBURST 0.1.5. All three ended centered/source-off and radio-off.
COM28 was enumerated but unmatched and unopened. The successor source-off plan
is [NOT-RUN](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`;
it passes offline structural/source/artifact validation. The plan and preflight
are not yet committed or hosted-qualified; wait for all checks on the new head
before flashing.

Board C's first attempt restoration read back the exact 284,288-byte 0.1.5 app
image; A/B/C radio-off receipts passed. No `TX START` command or controlled
source event was sent; ambient RF was not measured. This is app-image
restoration, not a full-flash restore. PR #16 remains open Draft/HOLD. S3 and
Pico/ESP8285 remain outside scope; the Pico cable is free.

## Superseded status snapshot — 2026-12-01 16:20 UTC

The frozen Board C `BANK32-0.1.0` source-off plan
[`preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json),
SHA-256 `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`,
was executed once at 16:14–16:16 UTC. The run disposition is **FAIL** at the
host's strict `BANKEND max_lateness_us` equality check. The target installed,
initialized, captured and transferred all 32 rows; metadata/payload lengths
and CRCs, row status/count, payload markers and metadata-start lateness passed.
The [dated report](../research/raw32-bank-smoke-20261201.md) links the exact
run and raw files.

The parser compared different timestamps: firmware measures row schedule
release before guard/register setup; metadata stores a later `start_us` just
before the capture pulse. Retained row metadata gives 34 µs maximum start
lateness, under the fixed 1,000 µs bound. The old parser consumed but did not
persist the `BANKEND` line before raising, so its firmware lateness number is
unrecoverable. The host correction now records the line and rows first, and
checks both values as distinct CPU-schedule measurements under the same fixed
bound. The original plan and capture remain immutable; a successor plan is
required.

Restoration is **PASS**: Board C's exact 0.1.5 app image readback matched all
284,288 bytes and its frozen SHA-256; A/B/C final radio-off checks passed.
Board B received status and ESTOP only. No TX START or controlled source event
occurred. This is app-image restoration, not a full-flash restore. Absolute RF
and sample-clock interpretation remain uncalibrated.

The active branch head is `e333a1c`; its full suite passed 1,004 tests and all
12 hosted jobs passed before the run. The corrected parser passes 16 focused
bank-parser tests, and the runner CLI safe-off summary is now derived from the
restoration receipt. Full-suite and hosted checks for these latest local
corrections are pending. Next, create a fresh fingerprinted A/B/C preflight,
freeze a new one-shot source-off plan, and wait for CI on that exact head. Do
not reuse the failed plan or its output directory. No TX/source or pulse
envelope work is unblocked yet.

PR #16 remains open Draft/HOLD. S3 and Pico/ESP8285 remain outside scope; the
Pico cable is free.

## Superseded pre-run snapshot — 2026-12-01 16:07 UTC

The one-shot Board C `BANK32-0.1.0` source-off smoke is implemented and frozen,
but **NOT-RUN**. Its immutable plan is
[`preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json),
SHA-256 `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`.
It permits one finite 32×64 capture on C, sends no command to the source, and
requires exact C app-image readback plus fresh A/B/C radio-off verification
after every target flash attempt. It makes no source-association, sample-clock
or RF calibration claim.

The fresh status-only preflight at 15:59:21 UTC mapped A/COM21, B/COM24 and
C/COM12 to the saved USB fingerprints. A reports RAWBURST 0.1.3 at
80 MHz/115200, B reports stopped TX 0.1.18, and C reports RAWBURST 0.1.5 at
160 MHz/460800. Centered/off and source shutdown checks pass for all three;
COM28 remains unmatched and unopened. See the
[preflight collection](../evidence/physical/raw32-bank-preflight-20261201T1559Z/collection.json).
No bank image has been flashed and no capture or RF stimulus has occurred.

The host executor now supports installation checkpoints, identity-based COM
remapping after reset, fingerprint-gated BANK32 OFF, restoration-only recovery,
exact C application-image readback, and best-effort safe-off for every
uniquely identified board. Twelve focused fault-injection tests pass. The
complete suite passes **1,004 tests in 82.468 seconds**; `compileall`, the
bank build/fixed-map checks, all three relevant CLI help checks, and
`git diff --check` pass. The target binary remains 291,184 bytes at SHA-256
`CC86BCD46125A728815609A67319E5249D3D9B188DAD4028AF3591EDBFDF1D23`.

Recent hosted CI runs exposed two workflow integration failures: at `01d9edf`
the main firmware job lacked the TX timing artifact required by receipt
validation; at `fd94ca6` both main firmware jobs could not locate the `esptool`
console executable. The workflow now builds the timing target, and the bank
builder invokes the pinned package through `python -m esptool`; the corrected
builder passes locally. The smoke code, updated receipts, fresh preflight and
frozen plan still need a commit and all six hosted checks before any flash.
PR #16 remains open Draft/HOLD. S3 and Pico/ESP8285 remain outside scope; the
Pico cable is free.

The pulse-envelope follow-up remains a separate design-only batch. Its
24-bank A/C protocol, three conditions and descriptive-only short-row analysis
are in the [metastudy note](../research/raw32-bank-pulse-envelope-next-experiment-20261201.md).
Do not run it until the source-off smoke passes and a new dual-serial runner,
fresh preflight and separate frozen plan are qualified.

## Superseded continuation snapshot — 2026-12-01 15:32 UTC

The TX021 RAW32 microblock reanalysis remains committed at `6b7d1f9`, with its
documentation at `8963fb3`. Integrity is **PASS** and scientific disposition
is **DESCRIPTIVE_ONLY**; complete captures, not 32/64/128/256-sample windows,
remain the independent units. The hash-linked result is in the
[dated analysis](../research/tx021-raw32-microblock-reanalysis-20261201.md)
and [derived receipt](../evidence/derived/raw32-microblocks-tx021-20261201.json).
At 64 samples, the source-off / ARM-only / bounded-active capture medians of
within-capture window medians were 0.007776 / 0.006915 / 0.622925. This
motivated a finite-bank implementation but does not qualify short-window
classification or pulse recovery.

An isolated executable `BANK32-0.1.0` receiver now implements 32 rows × 64
RAW32 words directly into the 2,048-word saved array. It pre-fills and reads
back the hardware region, enforces a one-shot 1.5 s nonce lease, checks each
row's status/count/marker, guard and outside-buffer integrity, enforces a
1,000 µs CPU-schedule bound, handles `BANK ABORT`, and fully calls `radioOff()`
before transfer on success or failure. The static runtime map and ESP8266 image
header pass. It adds 512 B metadata BSS and 1,260 B protocol `.rodata`; runtime
heap, cadence and physical behavior remain **NOT-RUN**. The exact artifact and
map are recorded in the [build receipt](../evidence/build/rawburst-bank-runtime-0.1.0-20261201.json)
and [map receipt](../evidence/build/rawburst-bank-runtime-0.1.0-map-20261201.json).

The host driver checks handshake/lease, both binary CRCs, all 32 metadata rows,
row marker changes, end totals, abort/stop recovery and an independent final
INFO radio-off report. Its 13 fake-serial tests and the 4 runtime-map tests
pass; physical capture is **NOT-RUN**. The [design/status record](../research/rawburst-snapshot-bank-design-20261201.md)
selects one source-off smoke after full local checks and hosted qualification.
The exploratory template threshold `r ≥ 0.65` is explicitly not a physical
confirmation gate because TX021 has no pulse-labelled positives and the
synthetic null model still admits counterexamples. The fixed 2.2 ms schedule
and `micros()` offsets describe device CPU scheduling, not RF edges or a shared
sample clock.

The training-only complex ASK replay is implemented in commit `b08166a`. It
fits symbol timing and complex mark/space direction only on its fixed preamble
and sync, then reports the held-out sequence/payload/CRC. On the retained 9-pair
corpus, the final source found candidate training frames in all 18 captures but
recovered **0/9 active and 0/9 control** CRC-valid frames. Candidate ordering
changed after the first replay and the initial source hash was not recorded, so
the result is explicitly **EXPLORATORY**, not a held-out confirmation. The
separate fixed-profile E4 comparator remains 9/9 active and 0/9 controls; no
generic complex-I/Q recovery claim follows. See the
[dated decoder note](../research/complex-ask-training-decoder-20261201.md).

The full repository suite passes **992 tests in 80.170 seconds**;
`compileall`, bank CLI help, and `git diff --check` pass. The checkout contains
eight local commits after remote head `8963fb3`, including ASK commit `b08166a`,
bank runtime/host commit `a4bc57f`, and continuation-doc commit `0c3d121`. A fresh
status-only preflight at 15:29:23 UTC matched all three recorded ESP8266
fingerprints and verified their expected A/B/C profiles radio-off; unmatched
COM28 was left unopened. The [preflight collection](../evidence/physical/raw32-bank-preflight-20261201T1529Z/collection.json)
records this identity and safe-off check. The bank implementation is committed;
push all eight local commits and qualify hosted workflows, then freshly
identify the ESP8266 receivers by fingerprint and restore exact images around
one source-off bank smoke. The Pico/ESP8285 and ESP32-S3 endpoints remain out
of this campaign; the Pico cable is free. If the smoke passes, the next physical
question is whether bank q64 rows track the existing fixed four-pulse toneburst
pattern on A and C. This needs a dual-serial coordinator and a separately frozen
24-bank protocol; row-q and pulse/gap scores remain descriptive because the
full-record `q=0.16` and synthetic `r ≥ 0.65` gates are not qualified for short
rows. The candidate controls, separate gates and required dual-serial host
implementation are recorded in the [follow-up design](../research/raw32-bank-pulse-envelope-next-experiment-20261201.md).

## Completed physical batch — TX022 matched A/C (2026-12-01 13:33 UTC)

TX022 completed on source head `2486456` after all six hosted workflows passed.
The fresh fingerprinted A/B/C preflight passed with all radios off; the plan was
frozen 27.7 seconds later. The single 24-row run completed with zero retries,
all acquisition/source-state gates PASS, and exact A/B/C application-image
readbacks plus final all-board radio-off PASS.

The unchanged q=0.16 rule passed separately on A and C: all four active rows
per receiver were above threshold; all four source-off and four ARM-only rows
were at or below it. Pair classifications agreed in 12/12 comparisons. ARM-only
is not a verified RF-off sham. This supports a repeatable relative code-domain
response under these exact settings; no sample-clock, carrier, power, spectrum,
ambient-RF or compliance calibration follows. Full methods and raw paths are in
the [dated result](../research/tx022-matched-receivers-results-20261201.md).

The first standalone verifier invocation found a wiring error: it requested
TX021 row-validation helpers from the CLI analyzer module rather than the
pinned `python/sdr8266/tx021analysis.py` module. The frozen verifier and plan
remain unchanged. A separate postrun compatibility driver applies the correct
in-memory aliases; independent standard-library RAW32 metrics verify all 24
rows, while source-state/campaign/restoration checks reuse pinned TX021 code.
The [compatibility receipt](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/verification-context.json)
records the original failure and all relevant hashes.

The postrun compatibility closeout passes **929 unittest tests in 69.0
seconds**, `compileall`, and `git diff --check`. The new bridge has a focused
unit test and a live-corpus integration PASS over all 24 captures.

The next action then was offline fixed-window reanalysis. That work is complete
and its current continuation is recorded above. Boards A/B/C ended TX022
restored and radio-off; COM28 was left unopened, no S3 or Pico/ESP8285 was
operated, and PR #16 remains Draft/HOLD.

## Superseded continuation status — 2026-12-01 13:12 UTC

The TX021 Board C q=0.16 batch, post-run precision correction, static PHY ABI
audit, and capture-time waterfall are on `campaign/initial-implementation` at
`b9914aa`. All six hosted workflows for that head passed; issue #1 and Draft/
HOLD PR #16 were updated. The C-only result remains a code-domain PASS with the
original float32 analysis failure preserved. ARM-only remains PHY-prepared
gate-off, not verified RF-off; sample-clock scale and RF interpretation remain
uncalibrated. Do not merge.

Local commits `db7fce1`, `bbfc8d0`, and `061344c` add the TX022 status receipt,
1 ms audio replay floor, and matched A/C implementation on this branch. The
TX022 design specifies 24 captures, eight operator-started 30 ms
windows, A/C separate q dispositions, and exact A/B/C image restoration. Its
paired board comparison is supplemental. A persistent atomic execution claim
now blocks concurrent or repeated use of the same frozen schedule; report
validation records that the standard-library q/hash/CRC reference is
independent while source-state/restoration checks reuse the pinned TX021
validators. Two focused audits prompted these hardening changes. Plan status is
**NOT-FROZEN / NOT-RUN**; TX022 hosted qualification and a fresh preflight are
still required before physical use.

The latest status-only preflight mapped A/COM21 to RAWBURST 0.1.3, B/COM24 to
stopped TX 0.1.18, and C/COM12 to RAWBURST 0.1.5; all were radio-off. No board
has been operated since that 12:12:38 UTC receipt. Full local qualification is
complete: **928 tests passed**, and compileall, diff checks, CLI help and 22
focused campaign/TX022 tests pass. Next push this head and wait for all six
workflows, then take a new fingerprinted
preflight and freeze TX022 within its 30-minute installation window. S3/Pico
devices remain excluded; the Pico cable is free.

## Current continuation status — 2026-12-01 11:58 UTC

The C-only TX 0.1.21 source-state batch completed at 11:37–11:42 UTC. The
frozen run has 18/18 captures and no retry. Target install, source-state gates,
run execution, exact B/C application-image readback, and final A/B/C radio-off
status pass. All six hosted workflows for source head `d2be787` completed
success before target installation. COM28 was unmatched and left unopened.

The first post-run analyzer output is preserved: its acquisition-integrity gate
rejected every row because the NumPy path squared complex64 magnitudes before
its float64 reduction; sample-domain disposition was INCONCLUSIVE. A versioned
post-run correction promotes I/Q to float64 before squaring, verifies the exact
frozen plan with only this source hash correction, and passes all unchanged
gates. The fixed q=0.16 rule classifies 6/6 source-off and 6/6 ARM-only gate-off
rows below threshold and 6/6 bounded-active rows above. ARM-only is not a
verified RF-off sham. The [dated report](../research/tx021-source-state-results-20261201.md)
links the plan, both analyses, all raw captures, installation, run-order and
restoration receipts. Calibration, sample-clock scale, exact RF/capture
overlap, ambient RF and generic complex-I/Q semantics remain open.

Fresh final profiles are A RAWBURST 0.1.3 / 80 MHz / 115200, B TX 0.1.18,
and C RAWBURST 0.1.5 / 160 MHz / 460800; all radio-off. No S3 or Pico/ESP8285
hardware was used. The next candidate is a balanced sequential A/C replication
with Board B as the same source and identical RAWBURST 0.1.9 settings. That
plan is not frozen. First integrate the two isolated host-only batches, finish
local/hosted qualification, and review prior art; then build a fresh
identity-bound preflight and plan. PR #16 remains Draft/HOLD.

## Current continuation status — 2026-12-01 09:30 UTC

The ESP8266-only Board C session crossover completed 8/8 captures under a
hash-frozen plan. Acquisition integrity, bounded source control, connection
manipulation and exact C restoration passed; all three boards ended
radio-off. The registered paired complex-code mean-magnitude gate passed in
all four active/off pairs. Exact constant records were not reproduced: 0/4 in
each connection mode. One persistent-session active capture had only 8 unique
lower-20 words and a 1,300-sample longest identical run; this does not meet the
predeclared exact-constant definition. With two pairs per mode and no
significance test, a connection-mode effect remains **INCONCLUSIVE**. See the
[dated crossover report](../research/rawburst019-bootmode-crossover-20261201.md),
[run order](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/run-order.json),
[analysis](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json),
[independent verification](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/independent-verification.json)
and [restoration](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/restoration.json).

The frozen v1 analyzer, verifier, runner and plan sources remain unchanged.
Supplementary paths preserve the observed path/count/schema/pair-order defects
without changing the metrics or thresholds. The schema-2 successor pins its
builder, installer, runner, verifier, analyzer, restorer and complete local
workflow import closure; mocked tests cover both randomized block orders and
the identity-bound pre-install safe-off case. Its open counters explicitly
cover scheduled capture sessions only. The independent PSD track has a
two-sided Welch implementation, strict finite-capture loader and explicit-rate
CLI. The 122-capture [endpoint corpus audit](../research/rawburst019-endpoint-corpus-20261201.md)
is hash-linked and independently replayable.

TX 0.1.21 now builds with an ARM-time tone-register readback and a fresh
clock-disable-call-issued flag. It reports clock readback unavailable, has not
been flashed, and has no physical results. A separate ROM-source audit found
that `rom_set_txclk_en` has no independent readback; ARM enters `WIFI_STA`, so
the future arm-only condition is not a verified RF-off sham.

The current device map is A/COM21, B/COM24 and C/COM12 by saved CH340
fingerprint; fresh status and final restoration checks report the expected
profiles and all radios off. COM28 remains unmatched and untouched. No S3 or
Pico/ESP8285 serial endpoint was opened or operated; the Pico cable is free.
The full local suite passes **863 tests in 66.121 s**; compileall and all
selected Welch, endpoint and schema-2 CLI help checks pass. The TX 0.1.21 target
build and image/checksum validation pass. The implementation/evidence batch is
committed locally as `73b02cb`; push, hosted qualification and updates to issue
#1 and Draft/HOLD PR #16 are pending. Before the next physical run, use fresh status-only identity
checks, a source controller that records ARM/readback and proves no `TX START`,
a frozen source-off/arm-only/bounded-active design, and final A/B/C radio-off
checks. Do not characterize ARM as zero RF or the ROM clock as read back.

| Stage | Issue | Mandatory outcome | Dependency / gate |
|---|---|---|---|
| M0 | #2 FOUNDATION | Reproducible build, device identification, radio-disabled serial diagnostic, capture/recovery | Board/backup identification; owner has authorized the three ESP8266 devices |
| M1 | #3 RX | Complex I/Q capture/replay and bounded sample transport | M0; raw-burst image/map and bounded snapshots pass integrity gates; five TX 0.1.18 fixed-RX-LO scans have independent response-gate outcomes FAIL/PASS/FAIL/FAIL/FAIL (19:15–19:25), and the separate 20:07 cross-common-mode screen is scientifically INCONCLUSIVE; the TX 0.1.19 OOK scan passed bounded capture/recovery but remains INCONCLUSIVE for source correlation; the 48-capture ASK-level/OOK gate-off run also passed capture/recovery but did not meet its raw-code-energy association threshold (9/12 directional blocks; 0.143× control); calibration and continuous capture remain open |
| M1 parallel | #4 DSP | Synthetic AM/FM/SSB/CW generators and demodulators with independent reference tests | None; offline |
| M2 | #7 WORKBENCH | Windows replay/spectrum/waterfall, tuning, audio demodulation/exports, plus bounded receiver-only finite capture | #4 for DSP; #3 for capture; continuous streaming is a later measured gate |
| M2 parallel | #5 TX | Offline feasibility, fail-closed controller, relative peer contrast and bounded 2.4 GHz ISM source tests; TX 0.1.18 one-shot gate and TX 0.1.19 fixed ASK/OOK windows physically exercised | Keep modeled, standard Wi-Fi, and custom-PHY emissions distinct; no calibrated RF or compliance claim from firmware readback or peer capture |
| M3 | #6 LINK | Synthetic/replay modem and controlled A/B comparison | #2–#4; #5 now has a bounded physical test but no calibrated RF qualification |
| M4 | #8 COMPARE | Compare retained WiDAC/S3 evidence and curate specimens; new cross-family physical operation is outside this continuation | Relevant ESP-SDR and DSP evidence is recorded; cross-family matched RF stimulus and direct memory comparisons belong to a separate campaign |

## Current continuation status — 2026-12-01 06:11 UTC

The corrected Board C RAW32 0.1.9 diagnostic closed at 8/8 with all capture,
source-stop, restoration and final A/B/C radio-off gates passing. Its independent
verifier reproduces the code-domain metrics exactly. It is one receiver and two
pairs, with no calibrated RF/sample-clock result. The closeout commit
[`45cb341`](https://github.com/techrote/SDR8266/commit/45cb3418b3b8c6f0232f3f9e2be7f9babd2928df)
passed all six hosted checks recorded below.

The matched centered A/C v2 workflow uses eight captures, two adjacent
counterbalanced source-off/active pairs per receiver, and no more than four
commanded 30 ms Board B gate pulses. The firmware separately reports a 100 ms
ESP8266 SDK timer callback as a software gate-off fallback. This is not a
hardware-timed guarantee or an RF-duration measurement; the exact start token
is required by the runner and independent verifier. Each receiver is judged
separately, and both must pass for replication.

The implementation commit [`4863a40`](https://github.com/techrote/SDR8266/commit/4863a408cb0ab8cc7e206d43bcd91a8516f30b6f)
passed its full and specimen hosted checks. A read-only safety review found the
duration field described 30 ms as the maximum event duration; that schema and
acknowledgment gate are now corrected locally. The corrected code passes 39
focused v2 tests and the full 780-test suite in 64.379 s; compileall and
selected CLI help pass. The
correction commit `62ed21c` is committed locally and awaits push/hosted
qualification. **The plan is NOT-FROZEN / NOT-RUN.**

No fresh device query has occurred since the 04:46 physical closeout. Last
recorded profiles were A/0.1.3, B/TX 0.1.18 and C/0.1.5, all radio-off after
exact C app-image restoration. No A/C v2 flash or source event has occurred.
Next: commit/push the duration correction and wait for hosted qualification;
then collect fresh status-only A/B/C identities/profiles/off receipts, freeze a
new plan, and qualify that plan before any installation or TX. PR #16 remains
open Draft/HOLD. No S3/Pico/ESP8285 device is part of this batch. See the
[physical closeout](RX-PHYSICAL-TEST.md#rawburst-019-board-c-acquisition-diagnostic--completed-2026-12-01),
[completed run](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json),
[independent verification](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json),
and [active continuation record](../research/continuation-handover-20261130.md).

After the matched physical batch closes, the next useful host-only candidate is
duration-aware audio replay: filtered rate conversion to an audio rate without
extending capture duration, a **TOO-SHORT** disposition for sub-millisecond
records, and explicit measured-versus-assumed input sample-rate labeling.

## Resumed matched A/C v2 — 2026-12-01 06:24 UTC

The duration correction is now pushed as `65c329f`, and all 12 current PR #16
hosted check rows pass. PR #16 remains open Draft/HOLD. A fresh status-only
receipt maps the saved A/B/C USB fingerprints to COM21/COM24/COM12; the fourth
CH340 at COM28 remains unassigned and unopened. A reports rawburst 0.1.3 / 80
MHz / 115200, B reports stopped TX 0.1.18, and C reports rawburst 0.1.5 / 160
MHz / 460800. All three boards end radio-off. No A/C experimental flash,
capture or source event has occurred.

The eight-row v2 plan is **NOT-RUN** and validates locally against the fresh
preflight. First generation exposed two host-tool defects: the target receipt
records the full repository-relative image path, and preregistration age
metadata was sampled a fraction of a second before the plan timestamp. The
artifact matcher now accepts only the exact image-relative path or exact
basename, the freeze time is captured once, and focused regression tests pass.
The corrected source, tests, preflight and plan still need one coherent commit
and hosted qualification before installing firmware or issuing any source
event. See the [preflight](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json),
[plan](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json),
and [active continuation](../research/continuation-handover-20261130.md).

## Attempt 3 closure and initial acquisition diagnostic — superseded status, 2026-12-01

Attempt 3 installed the exact 0.1.9 target on A/C and captured one valid
C/B1 bounded-active record. The runner rejected its correct
`source_off_control=false` marker, accepted 0/16 rows and stopped; there is no
completed pair and the registered metric remains **NOT-ANALYZED**. The capture
passes strict replay and hardware integrity/source-stop gates. Its descriptive
mean-removed spectrum contains zero AC bins, with a separate DC mean; this
finite code record does not establish RF absence or a source effect. See the
[Attempt 3 result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md).

The host predicate and active/control regression are corrected. The
strict-replay RAW32 spectrum explorer reports constant-record DC and zero AC
without a false largest-bin claim. The first eight-capture Board C diagnostic
candidate was later refined after review; its +12 setting is not treated as a
validated positive control, and the top-level disposition now preserves
independent per-offset outcomes. The pre-run plan and CI gate are recorded in
the [dated continuation snapshot](#pre-run-continuation-snapshot--board-c-acquisition-diagnostic--2026-12-01-0350-utc-superseded); the current outcome is above.
Attempt 3 receipts remain immutable.

### Eight-capture Board C diagnostic — initial candidate, superseded before commit

The independent acquisition review compared retained captures rather than
repeating the previous 16-row source screen. Attempt 2's centered active
record had 164 distinct signed A/B pairs, normalized mean-removed RMS 0.07430
and lag-one coherence 0.99480; Attempt 3's centered active record had one
distinct pair and zero AC RMS. Earlier 0.1.8 centered active records were
nonconstant. These different firmware/build conditions do not establish the
cause, so the next screen checks whether a requested +12 receiver offset
produces repeatable dynamic content while centering, source state and pair
order remain controlled.

This candidate runs four adjacent active/off pairs on Board C at offsets 0 and
+12, with one active-first and one off-first pair per offset and no more than
four 30 ms Board B events. Its initial positive-control designation and
cross-offset disposition were corrected before commit or physical operation.
Do not execute from this historical candidate description; use the final
plan and independent per-offset rules in the active continuation section.

The earlier candidate scientific screen was a preregistered same-hardware replication of
the exploratory lower20 code response using one identical 0.1.9 receiver image
on Boards A and C and the fixed Board B source. Its unchanged 16-capture
schedule contains eight adjacent source-off / bounded-active pairs, four per
receiver, with counterbalanced order. The original plan remains immutable at
[`preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preregistration.json).

Attempt 1 installed and read back the exact target image on A/C, then **FAIL**ed
in the protocol preflight on `ERR RAW32 PREPARE failed radio_off=1`. The runner
accepted 0/16 captures, completed no protocol safety probes, and issued no
source event. It verified all-board radio-off. The exact A 0.1.3 and C 0.1.5
app images were restored and full-readback verified; the recovery is
**RESTORED-UNVERIFIED** because acquisition did not complete. See the
[batch report](../research/rawburst019-ready-go-20261201.md) and
[run-order receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/run/run-order.json).

Source inspection identified the setup error: the wrong-nonce/expiry probe
sent PREPARE while the receiver was off, but firmware requires a preceding
`INIT`. The corrected probe initializes and verifies channel-1 RX-idle before
each PREPARE and reinitializes after the first fail-closed rejection. Local
qualification passes 713 tests, compileall and diff checks. The fix and its
regression test are committed in `04a2791` and `959a9b9`. A new separate plan
is frozen **NOT-RUN** at
[`attempt-02/preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/preregistration.json),
SHA-256 `CF2A394076BD1A0DAC8040F2075BBC025C035102B8E8BD3F7CE23349C08A9CBA`.
It binds to the fresh 01:55 UTC preflight; metric, thresholds and stop criteria
are byte-for-byte unchanged. Offline identity, hash and schedule validation
passes. Hosted qualification is queued for the current head. The corrected
probe has not yet been physically exercised.

The 01:55 UTC status-only preflight reidentified A/COM21, B/COM24 and C/COM12
and passed all centered/stopped radio-off checks. COM28 remained unassigned
and unopened. S3s are out of scope; the Pico/ESP8285 remains unused. No RF
calibration or generic I/Q claim follows from Attempt 1's protocol failure or
from the unchanged scientific plan.

## Resumed ESP8266 continuation — 2026-11-30

The active hardware scope for this continuation is **Boards A, B and C, all
ESP8266**. The two ESP32-S3 specimens are out of scope for physical work; the
hybrid remains optional read-only discovery. Historical S3 evidence stays in
the dated record and is not a current task.

Fresh status-only probes identify Board A as rawburst 0.1.3 / 80 MHz / 115200,
Board B as TX 0.1.18 / 80 MHz, and Board C as rawburst 0.1.5 / 160 MHz /
460800. All three report radio off. The exact machine receipts are linked in
the [continuation handover](../research/continuation-handover-20261130.md).

The recent matched Board A / C seven-offset replication was **INCONCLUSIVE**:
Board C passed the active phase-slope gate, Board A failed it with a coherence-
zero record and near-zero flattening, and sham phase was generally too
incoherent for subtraction. The separate Board C / Board B fourteen-capture
screen passed its sample-domain gate. These results motivate a smaller Board A
fixed-TX near-DC screen with a symmetric requested-relative ±6 pair and −12
far control.

The implementation batch is in progress: independently test the live rawburst
0.1.3 CAP20 phase-loader path, add a hash-pinned fixed-TX RX-offset runner and
pair analyzer, and retain the Windows replay workbench's compact pan/zoom
navigation. Before physical execution, freeze the exact schedule, controls,
scientific gates and abort rules in a committed preregistration. The planned
screen has four randomized blocks, 24 captures, 12 bounded 30 ms source events
and 12 source-off controls. Stop on the first identity, integrity, bounded-stop
or receiver-restoration failure. The sample-rate value remains replay metadata;
four repeats will be reported as screening evidence, not full qualification.

### Current continuation — RAW32 matched receivers, 2026-11-30 20:09 UTC

The older 24-capture RX-offset screen above is superseded as the immediate
experiment. The committed RAW32 matched-receiver batch used A/C on the same
0.1.7 / 80 MHz / 115200 profile, with six captures in balanced `A,C,C,A,A,C`
order and one bounded Board B source window per capture. All six passed finite
acquisition integrity and stop/off checks. The fixed upper-12-bit `0x5AA`
prefill sentinel matched 0/2,048 samples in every capture; all upper-12 values
were `0x003`. This is descriptive only: there was no source-off sham, no
source-attribution result, and no interpretation or calibration of the upper
bits or nominal 40 MS/s rate. See the [batch report](../research/raw32-matched-receiver-batch-20261130.md)
and its linked preregistration, raw captures, independent verification and
recovery receipts.

The frozen restoration runner returned **FAIL** because legacy Board A firmware
0.1.3 omits a `serial_baud` status field. The unchanged failure is preserved.
A separate recovery wrote and SHA-256-read back the exact preregistered A image;
the independent recovery verification passed. A/C are restored to their
preflight profiles and all three boards are verified radio off. The next
implementation candidate is a separate two-pattern (`0x5AA` / `0xA55`) RAW32
profile with trailer echo and balanced source-on/source-off controls.

## Initial implementation status — updated 2026-11-30

The 2026-11-29 receiver crossover did not reproduce an earlier E4-positive long-code result: RX 0.1.15/TX 0.1.16, RX 0.1.10/TX 0.1.16, and the exact historical RX 0.1.10/TX 0.1.14 pair were all INCONCLUSIVE under the same bounded `k=11` / +8 comparison. RX 0.1.16 was then built and tested at D=15 with six interleaved source-off/active low-IF pairs: transport was complete and cycle-derived cadence was 13.8–14.4k complex records/s, but no coded frame or calibrated characteristic was established. A matched RX 0.1.17 160 MHz screen then delivered 25.3k/s active cadence versus 13.9k/s at 80 MHz (1.82x), with complete transport but no low-IF frame decode. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc) and [D=15 physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc). At that earlier point both boards reported radio off: Board A RX 0.1.16, AGC restored, 5,952 free heap bytes; Board B TX 0.1.16, shutdown checks passing. Hosted qualification for commit 2949ae5 passed both workflows: [push run 46280570191](https://github.com/techrote/SDR8266/actions/runs/46280570191) and [PR run 46280574880](https://github.com/techrote/SDR8266/actions/runs/46280574880), covering Windows host tests/offline qualification and all four ESP8266 builds. The older positive remains historical evidence and is not upgraded to reproducible reception.

The later gate-window campaign used Board A / COM21 as the source (TX 0.1.18) and Board B / COM24 as the rawburst receiver (0.1.1). It added finite source-gate observation and five separate offset scans, including opposite-sideband and away-from-DC comparisons; see the dated continuation below for individual results and the overall disposition.

| Issue | Current disposition | Evidence |
|---|---|---|
| #2 FOUNDATION | PASS: original A/B pair identified and privately backed up; diagnostic and deterministic serial gates pass; radio-disabled 80 MHz FIR benchmark executed on both. Auxiliary COM12 / Board C passed three source-off 2,048-word CAP20 checks at 115,200 baud on rawburst 0.1.4 (median 71.949 kbit/s end-to-end effective payload rate); a later rawburst 0.1.5 / 460800 trial passed three captures with controlled COM24 30 ms pulses (median 175.304 kbit/s). The 2.4365x historical ratio remains confounded. A matched rawburst 0.1.5 source-off comparison at both baud rates passed all six integrity/off-state checks; median effective payload rates were 71.929 and 175.797 kbit/s, a descriptive 2.444x end-to-end ratio rather than pure UART goodput. | [Initial handover](INITIAL-IMPLEMENTATION.md), [compute test](COMPUTE-PHYSICAL-TEST.md), [build receipts](../evidence/build), [physical transport receipts](../evidence/physical/transport), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched source-off comparison](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md) |
| #3 RX | PASS for finite IQ_EST capture, paired E4 integrity, fixed-profile decoding through E4 under tested settings, and D=15 low-IF transport/cadence; neither low-IF screen decoded a frame. The independent rawburst path passes static SRAM and bounded CAP20 integrity/recovery. Matched rawburst 0.1.3/0.1.4 80/160 MHz finite DONE-cadence runs passed 25 captures on each of Boards A and C; normalized wall-time ratios were 0.999990 and 1.000000. This qualifies finite request-to-DONE cadence, not the RF sample clock or continuous capture. COM12 previously added three 2,048-word 0.1.4/115200 source-off checks and a separate 0.1.5/460800 three-capture run with controlled COM24 30 ms pulses. The subsequent matched rawburst 0.1.5 source-off comparison held CPU, channel, count and acquisition path fixed while varying UART baud; all six captures passed CRC/count/guard and receiver radio-off checks. Median end-to-end effective payload rates were 71.929 kbit/s at 115200 and 175.797 kbit/s at 460800 (2.444x). The timing includes target capture and host scheduling, not just UART transfer; CAP20 content was not analyzed in that source-off transport comparison. A separate 14-capture COM12/COM24 phase-slope screen passed its predeclared sample-domain gate (minimum coherence 0.99636; group-median slope R² 0.95485), but remains one independent pairing screen with uncalibrated PLL and sample-rate scales. Five separate TX 0.1.18 RX-LO scans completed all scheduled capture/recovery checks; response dispositions are FAIL/PASS/FAIL/FAIL/FAIL. A separate fixed-TX +6 / RX +12,0,−12 screen passed 36/36 capture/recovery checks but is INCONCLUSIVE for symmetric near-DC spread. The 20:07 cross-common-mode screen passed 60/60 acquisition/gate/recovery checks but is scientifically INCONCLUSIVE: one +18 far control failed the 11/12 sign screen; both +6 MADs were elevated while −6 was ambiguous, and +6 median code RMS was much lower. The TX 0.1.19 OOK scan passed 96/96 bounded capture/recovery checks but its preregistered source-correlation criterion was not met (6/12 positive pairs at each +6 setting; 10/12 required). A separate ASK32/ASK63 versus controlled OOK gate-off scan passed 48/48 capture/recovery checks but remained INCONCLUSIVE (9/12 directional blocks; 0.143× control energy variation). Absolute frequency, RF sample-rate calibration, sensitivity, general CF32 demodulation and continuous capture remain open | [RX physical report](RX-PHYSICAL-TEST.md), [matched 80/160 comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json), [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json), [COM12 source-off summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json), [COM12 460800 analysis](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json), [matched COM12 source-off analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [five-scan disposition](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json), [20:07 analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json), [raw-burst investigation](ESPBOOM8266-RAWIQ.md), [specimen](../specimens/rawburst/README.md) |
| #4 DSP | PASS for offline synthetic modulation, demodulation, fixture formats and reconstruction gates; scalar float/Q15 FIR cost and numeric equivalence measured on both ESP8266 boards | [DSP receipt](../evidence/dsp/offline-qualification.json), [on-target compute test](COMPUTE-PHYSICAL-TEST.md) |
| #5 TX | PASS for bounded TX 0.1.18 `RAWBURST_WINDOW` build/flash/control: one-shot 30 ms source window, 100 ms independent SDK deadline, live gate-query admission, explicit stop, radio-off and TX PLL-center restoration. All five source-scan schedules also passed their individual completion/recovery checks. TX 0.1.19 target build and Board A status identity pass; symbol/gate telemetry and header-triggered source stop are implemented; the 96-capture OOK run passed bounded stop/recovery checks but source correlation remains INCONCLUSIVE. The follow-up 48-capture ASK-level/OOK control run also passed recovery but found no qualified raw-energy association. This does not qualify absolute RF frequency or output; ASK/APWR codes and PLL settings remain uncalibrated. RF power, spectrum, EIRP and compliance are NOT-RUN | [TX physical report](TX-PHYSICAL-TEST.md), [TX 0.1.18 build](../evidence/build/tx-fixed-2412-0.1.18.json), [image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin), [19:15 scan](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-run.json), [19:17 scan](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json), [19:21 scan](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json), [19:23 scan](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json), [19:25 scan](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) |
| #6 LINK | PASS for deterministic BPSK generation/replay with explicit synthetic error accounting and for the fixed ASK profile/settings already decoded through E4. The new D=15 test establishes a repeatable relative peer contrast only; it yields no decoded digital frame. Arbitrary physical payloads, broader rates, link margin and continuous communication remain INCONCLUSIVE/NOT-RUN | [Campaign tool](../tools/qualify_link_campaign.py), [campaign receipt](../evidence/offline/link-campaign.json), [physical ASK report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [D=15 screen](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [CF32 fixtures and per-frame replay reports](../research/fixtures/link-campaign) |
| #7 WORKBENCH | PASS for recorded replay/DSP, receipt/hash-checked direct CAP20 replay, and finite receiver-only GUI capture; 10 UI-state tests and 337 hosted host tests pass. CAP20 sample-rate assumption and unknown continuity/gaps are explicit; hosted geometry/replay-state qualification passes at 960×700 and 900×580 (plots 944×484 and 884×364), while local qualification also passes at 1180×760. Continuous streaming and screenshot-level visual QA remain NOT-RUN | [Workbench](../tools/workbench.py), [CAP20 loader](../python/sdr8266/rawburst_replay.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json), [RX report](RX-PHYSICAL-TEST.md) |
| #8 COMPARE | PARTIAL: source-linked ESP-SDR receive adaptation was exercised on COM16/COM27. Both delivered gap-free 8-bit complex IQS at 125 ksample/s for 1.5 s (~244 kB/s payload); 250 ksample/s produced gaps and 2–8 Mbaud virtual-COM settings did not raise the framed ceiling. The first opt-in S3 `RX IQSTEL` profile (1,536 telemetry records) failed on COM27 at `esp_wifi_init` with `ESP_ERR_NO_MEM`. The 1,200-record build (SHA-256 `3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`) passed radio initialization but produced no IQS frames or valid telemetry block; its IQSEND status detail was not retained. COM27 was restored app-only to WiDAC and radio-off status reverified. The telemetry-disabled profile delivered 4.5 s of gap-free 8-bit IQS (562,593 pairs, 248.8 kB/s). The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the original V4-pinned safe image and receipt remain unchanged. V3 source attribution is INCONCLUSIVE with no retry. V4 is frozen with source-off and mock gates passing; its physical attempt was BLOCKED before either port opened because COM16 was absent, so there was no source START. Finite CAP20 and sparse-spectrum results are separately recorded. A matched COM12 rawburst 0.1.5 source-off test measured 2.444x median end-to-end payload-rate improvement from 115200 to 460800 baud; this is not pure UART goodput, and its captures were not interpreted; a separate COM12 phase-slope screen is recorded under #3. The radio-off S3/ESP8266 FIR comparison matched the host oracle and gives workload-specific cycle ratios; broad DSP/modem performance, directly comparable memory and calibrated same-stimulus RF remain NOT-RUN | [ESP-SDR prior-art survey](../research/esp32s3-sdr-prior-art-20261130.md), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [S3 receive specimen](../specimens/s3-rabbit-hole/README.md), [S3 physical receipts](../evidence/physical/auxiliary/s3-rabbit-hole-20261130), [COM27 IQS results](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json), [COM27 telemetry failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json), [V4 gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json), [matched COM12 baud analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [COM12 phase-slope screen](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json), [COM27 1,200-record telemetry attempt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json), [COM27 IQTEL2 FIR failure](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json), [IQTEL2 build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json), [S3 FIR results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore checks](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [comparison dossier](COMPARATIVE-INVESTIGATION.md), [prior-art survey](PRIOR-ART.md), [ESP8266 compute report](COMPUTE-PHYSICAL-TEST.md), [reference register](REFERENCES.md) |

Issue #5 also has a bounded source-execution follow-up: COM24 / TX 0.1.18 completed three operator-started 30 ms channel-1 source pulses during the COM12 transport trial, with per-capture active-gate, TX-stop and radio-off readbacks passing. RF output and spectrum remain unmeasured; see the [dated TX record](TX-PHYSICAL-TEST.md#com24-bounded-source-pulses-during-com12-transport-trial--2026-11-30) and [source receipts](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

Hosted qualification for current integrated commit [`465379d`](https://github.com/techrote/SDR8266/commit/465379d) passed both `host-windows` and `firmware` jobs in [PR run 46343324681](https://github.com/techrote/SDR8266/actions/runs/46343324681). The firmware job built and qualified the rawburst 160 MHz image and SRAM map; this CI result does not substitute for the physical cadence measurements above. PR #16 remains open as Draft/HOLD.

## Rawburst timing update — 2026-11-30

The preregistered rawburst 0.1.2 full-range cadence scan passed all 24 capture
and shutdown-integrity checks but **FAILED** its relative timing gate (R²
0.967917; the 256- and 512-sample medians both measured 2,541 cycles). Board A
then ran rawburst 0.1.3. Its radio-off host-QPC CCOUNT calibration estimated
80.001407 MHz with R² 0.9999999990 and −7.19 ppm half-fit difference. A new
prospective 25-capture high-count scan on 0.1.3 **PASSED** the finite
1,024–2,048-word cadence gate: 2.00390625 CCOUNT cycles/requested CAP20 word,
R² 0.9999631, identical repeat values, and 0.263% maximum group-median
residual. This is finite capture/DONE scaling; the undocumented RF acquisition
clock and host-delivered sample rate remain unmeasured. Both boards passed
post-run radio-off checks. See the [physical RX report](RX-PHYSICAL-TEST.md#focused-high-count-cap20-cadence--2026-11-30),
[focused preregistration](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json),
[run](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-run.json),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-analysis.json),
and [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json).

## Same-board cadence replication — 2026-11-30 01:16 UTC

The focused rawburst 0.1.3 high-count cadence PASS repeated on Board A / COM21
with a new randomized schedule, using the same Board B / COM24 TX 0.1.18
source. All 25 captures and all 25 source-stop checks passed. The fit exactly
matched the first run (2.00390625 CCOUNT cycles/requested word, R²=0.9999631,
0.263% maximum group-median residual, block-slope CV=0); the minimum nominal
gate-budget margin through DONE was 21.664 ms. This is a same-pair temporal
replication, not a second receiver board. Absolute RF sample rate and exact
source overlap remain INCONCLUSIVE/conditional. See the [repeat analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json),
[preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json)
and [postflight identities](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

The local 2026-11-30 recheck passes the full 355-test host suite and Python
compileall. A fresh PlatformIO 6.2.0 build reproduced the installed rawburst
0.1.3 image byte-for-byte (284,304 bytes; SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`); image
checksum and linked SRAM layout both pass. Re-running the focused analyzer
hash-checked the original 52 artifacts and reproduced its PASS. Hosted
qualification for this branch update remains pending.

## Follow-on progression
The initial campaign identified and privately backed up both boards, qualified their diagnostic serial paths, and installed receive and bounded fixture firmware. RX 0.1.1 was first replicated on both boards using AP fixture 0.1.1; RX 0.1.3/AP fixture 0.1.4 then established longer finite captures on both receiver boards. RX 0.1.4 pairs each 64-result IQ frame with a 16-word E4 frame while preserving the IQ record format. Board A physically delivered 16/16 captures with 128/128 valid paired frames per capture at 9,380.863 IQ results/s and 2,345.216 E4 readings/s; 8/8 source stops were verified. The fixed custom-tone test has since been repeated with both RX specimens: minimum active/max-baseline IQ_EST ratios were 15.370× on Board A and 9.597× / 10.750× on Board B. This is repeatable relative peer response, while tone identity, calibrated sensitivity and E4 gate timing remain inconclusive. TX 0.1.1 also passed 2/2 firmware-observed active-gate ESTOP checks. No calibrated output, spectrum or compliance result exists. AP fixture 0.1.2's GUI session and timeout evidence remains recorded; fixture 0.1.4 adds verified opmode off-state observation and finite session budgets. Issue #8 remains a source-scoped comparison, not a matched architecture benchmark. Same-stimulus RF, compute/memory matching, calibrated output and continuous-audio comparison remain unqualified. Continue receiver characterization, DSP/link improvements and transmission research; preserve failed results and separate measurements from simulations.

Foundation diagnostic 0.1.3 adds an explicit radio-disabled float/Q15 FIR microbenchmark and rejects out-of-range trial counts on-device. Both ESP8266 boards independently measured the same 17-tap, 256-output kernel: median counts were 5,849,224 float / 472,566 Q15 cycles on A and 5,849,222 / 472,566 cycles on B (12.378× cycle ratio), with 0.354 LSB RMS and 0.963 LSB peak difference. See [the physical compute report](COMPUTE-PHYSICAL-TEST.md) and its paired receipts. The boards have been restored to RX IQ_EST 0.1.1 (A) and TX toneburst 0.1.1 (B), with radio-off status reports. This closes an initial embedded arithmetic cost gate; it is not a complete demodulator or ESP8266/ESP32 matched compute result.

## Experimental allocation
Allocation through 18:41 UTC was Board A / COM21 RX IQ_EST 0.1.16 and Board B / COM24 TX 0.1.16, both radio-off; those statuses and full-flash backup manifests are recorded in the linked historical receipts. The RX 0.1.16 D=15 screen delivered 512/1,024-sample low-IF blocks at about 13.8–14.4k records/s with valid transport and at least 7.70× relative active/source-off contrast, but no decoded frame. Earlier rawburst work included a center-RX nine-level fit failure, a fixed +12 pass on one board pairing and a role-reversed failure. Those scans remain separate historical outcomes. See the [crossover report](RX-PHYSICAL-TEST.md#firmware-crossover-after-non-reproduced-e4-result--2026-11-29-1526-1541-utc), [D=15 result](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc), [raw-burst results](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc), and earlier [RX-LO results](RX-PHYSICAL-TEST.md).

The later TX 0.1.18 window tests used Board A / COM21 as source and Board B / COM24 as rawburst 0.1.1 receiver; each bounded source schedule reported shutdown and PLL-center restoration, and each receiver capture returned radio-off. Four separate seven-offset scans and one six-offset scan completed all scheduled CAP20 and recovery checks. Their response gates are 19:15 **FAIL** (minimum coherence 0.998695; monotonic medians; R²=0.9490436), 19:17 **PASS** (0.9991074; monotonic medians; R²=0.9874818), 19:21 **FAIL** (0.9940574; group medians strictly monotonic increasing, but one TX +6 capture slope is sign-inconsistent at +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775), 19:23 opposite-sideband **FAIL** (minimum coherence 0.7800703, nonmonotonic medians, R²=0.3639067), and 19:25 away-from-DC **FAIL** (minimum coherence 0.9995202, one −9/−6 median inversion, R²=0.9266436). Do not pool scans. Because only one of five predeclared response gates passes, controlled-setting response as repeatable behavior is **INCONCLUSIVE**. The 30 ms window and live gate readback improve source-control evidence; they do not timestamp the internal raw-sample trigger. The 40 MS/s replay rate and requested PLL values are uncalibrated, so no absolute RF-frequency or output claim follows. The five exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) and [19:25](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) analysis receipts are retained separately. Both original full-flash backups remain private and manifest-verified.

## 2026-11-29 continuation — RX LO offset attribution

The rawburst 0.1.1 receiver-control build passed the pinned target build and linked SRAM-map gate. Its fixed-RX-LO scan completed 14/14 integrity-checked captures at Board A RX +12 and Board B TX −12..+6. The preregistered phase-slope gate passes narrowly (minimum coherence 0.99397, monotonic medians, R² 0.95366). This improves evidence that the finite raw-I/Q path responds to controlled requested source settings while avoiding the earlier near-DC region. Neither PLL request has physical readback, TX gate state is unknown at the instantaneous capture, and the replay rate remains assumed; no absolute RF or receiver performance limit is established. Board A was restored to RX 0.1.16 and Board B remains TX 0.1.16; both freshly report radio off. Next work should separate sample-clock / tone frequency calibration from short-record phase estimates, retain the new RX-offset specimen, and continue independent computational SDR, workbench, and comparative issues. Receipts and scope are in the [RX result](RX-PHYSICAL-TEST.md#rx-lo-offset-scan-result--2026-11-29-1820-1824-utc).

## 2026-11-29 continuation — TX 0.1.18 gate window and five-scan RX-LO result

The 0.1.17 admission probe failed closed before CAP20: gate-query RTT 4,461 µs left a conservative 2,239 µs at host reply versus the 2,500 µs minimum; receiver/source radio-off and PLL-center recovery checks passed. TX 0.1.18 was then built as a 289,728-byte image with SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`. It adds an explicitly started one-shot 30 ms rawburst source gate and separate 100 ms SDK deadline, plus the read-only gate query. A single 2,048-sample / 5,120-byte CAP20 transfer passed its integrity and shutdown checks; 4.025 ms query RTT left 23,307 µs conservative margin at reply and the host issued CAP20 0.0303 ms later. The measured 68.669 kbit/s includes target capture, framing and host scheduling. See [TX physical evidence](TX-PHYSICAL-TEST.md), [build receipt](../evidence/build/tx-fixed-2412-0.1.18.json), [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and exact [firmware image](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

Three 14-capture RX-LO scans used source TX offsets −12, −9, −6, −3, 0, +3 and +6 twice each with rawburst RX offset +12. A fourth opposite-sideband scan requested RX −12 and TX −6..+12 twice each; a fifth away-from-DC scan returned to RX +12 and TX −12..+3. All 68 captures passed their individual transport and recovery checks, including gate admission and bounded source shutdown. Independent analyses give: 19:15 **FAIL** (minimum coherence 0.998695, monotonic medians, R²=0.9490436); 19:17 **PASS** (0.9991074, monotonic medians, R²=0.9874818); 19:21 **FAIL** (0.9940574, group medians strictly monotonic increasing, but one TX +6 capture is sign-inconsistent: +0.0006923 vs −0.0003095 cycles/sample; R²=0.7417775); 19:23 **FAIL** (0.7800703, nonmonotonic medians, R²=0.3639067); 19:25 **FAIL** (0.9995202, one −9/−6 median inversion, R²=0.9266436). The near-DC endpoints are candidate contributors to instability, not a verified cause: the away-from-DC scan also missed the full fit gate. The exact [19:15](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json), [19:17](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json), [19:21](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), [19:23 opposite-sideband](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json), and [19:25 away-from-DC](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) receipts remain separate. Do not pool the captures; repeatable controlled-setting response is **INCONCLUSIVE**. Earlier role-reversed failure remains independent evidence.

## 2026-11-29 continuation — fixed-TX receiver-offset spread comparison

The planned comparison fixed TX at requested +6 and ran 12 balanced RX setting blocks at +12, 0 and −12. All 36 2,048-sample CAP20 captures passed payload/hash/recovery checks; each TX schedule shut down and restored its center, and each receiver returned radio-off with the center-restore command state recorded. The RX firmware does not read back the physical PLL. The [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run receipt](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) keep this comparison separate from the prior five scans.

The near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control had phase-slope sign dominance 12/12 and MAD 1.8181e−5 cycles/sample. Relative −6 had MAD 0.4186× far, zero reversals and greater deviation in 2/12 blocks; relative +6 had MAD 21.618× far, four reversals and greater deviation in 11/12 blocks. Overall minimum coherence was 0.9041. The observed asymmetry does not support a symmetric near-DC effect. The rate and PLL requests remain uncalibrated; no absolute frequency, bandwidth, sensitivity or general receiver claim follows. Preserve separate DSP, workbench and comparison tasks; any later RF claim needs calibrated timing or independent measurement.

## Milestone handovers
For every milestone record exact source and toolchain, build/run results, artifacts, observed versus modeled measurements, failed attempts, installed board firmware (if applicable), and a concise next-mission checklist. Owner reviews Draft/HOLD prior to integration. Follow-up missions are driven by real evidence, not arbitrary specimen count.

## Mirrored gain-order qualification — 2026-11-29

The latest physical screen reverses the previous AGC-first sequence on the two identified ESP8266 boards: fixed/AGC/AGC/fixed, profile 0, `k=11`, 16× E4 decimation. E4 recovered the exact frame in 2/2 fixed-gain captures and 0/2 AGC captures. Two AGC radio-off baselines and one AGC active capture contain partial candidates and remain INCONCLUSIVE; this strengthens the observation that fixed gain may help this detector, but does not isolate gain from ambient RF or qualify AGC generally. All eight captures and replays passed integrity, and all four TX schedules and final off-state checks passed. Details: [physical report](TX-PHYSICAL-TEST.md#mirrored-receiver-gain-order--2026-11-29-05160517-utc), [runner](../tools/run_ask_gain_mirrored_screen.ps1), [aggregate evidence](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json).

The paired CF32/E4 analyzer verifies capture and sidecar hashes, then applies the independent E4 timing estimate to CF32 and E4 symbol interiors. Output rates are about 1,115 CF32 samples/s and 279 E4 readings/s with 4:1 index pairing. The two E4-positive fixed-gain captures show strong E4 mark/space separation (in-sample d-prime 3.43 and 4.47), while CF32 magnitude remains weak/inconsistent and paired-off DC removal yields no CRC-valid frame. An exploratory complex-vector measurement passes its synthetic rotated-ASK positive control but gives only 55% and 62.5% in-sample accuracy on the two fixed physical captures; the fitted phases differ by 125.34°, and matched radio-off projections give 50%. The complete [analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json) and method are in the [RX report](RX-PHYSICAL-TEST.md#paired-cf32-and-e4-estimator-analysis--2026-11-29). No phase-aware decoder change is justified. Next: reconstruct the upstream IQ_EST producer and E4 calibration/register semantics against the pinned firmware, then decide whether a new RX experiment is justified by a specific, falsifiable mechanism.

## Latest hosted qualification — 2026-11-28

Commit `018648339a046d3e938a092a0f18d37220509be0` passed both hosted workflow jobs: Windows host/offline qualification and all four ESP8266 firmware builds with image validation. See [Actions run 46186631141](https://github.com/techrote/SDR8266/actions/runs/46186631141), the [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093). The two downloadable artifacts expire 2026-12-28; checked-in firmware images and exact hashes are retained under `dist/`.

## Offline framed-link continuation — 2026-11-28

Issue #6 now has a deterministic BPSK CF32 capture/replay implementation on commit [a0ce444](https://github.com/techrote/SDR8266/commit/a0ce444328cdf1e8f4de44483841ff3a42a8384a). It validates frame sync, sequence and CRC, applies bounded constant-CFO correction, and reports bit-error denominators separately from unavailable payload bits. The 99-byte synthetic fixture passes CRC and 792/792 bits; the preamble-in-payload fixture passes CRC and 48/48 bits at 360 Hz injected CFO. Timing recovery is integer-sample only. The preamble-only CFO estimate reported here was superseded by the CRC-valid full-frame refinement documented in the 13:30 UTC continuation. Repository virtual-environment qualification passes 108 tests and offline replay; both hosted jobs pass on [push run 46149004896](https://github.com/techrote/SDR8266/actions/runs/46149004896) and [PR run 46149010093](https://github.com/techrote/SDR8266/actions/runs/46149010093). This does not qualify physical framed communication: Issue #6's A/B data link remains NOT-RUN.

## Campaign status through 2026-11-28 10:52 UTC

The latest receiver screen ran RX 0.1.4 on Board A with the owned standard-Wi-Fi AP beacon on Board B. Four source-off/on pairs were interleaved at receiver channels 13 and 1. The accepted 16 captures contain 2,048 valid paired IQ/E4 frames (65,536 IQ results and 16,384 sparse E4 readings), with no CRC errors, sequence gaps, or unverified AP stops. Cadence measured 8,528 cycles/IQ result (9,380.863 IQ results/s) and 2,345.216 E4 readings/s. The reproducible 90–110 ms log-E4 autocorrelation screen found the active peak exceeded baseline in only 2/4 pairs per channel; response/selectivity remains INCONCLUSIVE. The earlier split-terminal-marker attempt remains retained as a failure/inconclusive record.

The latest fixed-profile TX 0.1.1 comparison passed all six captures and three source-stop checks, measuring 19.702× minimum active/max-baseline estimator RMS (25.890 dB relative) at channel 1 / 2412 MHz. This is a functional relative observation from a peer estimator, not a power/spectrum measurement. Active-gate ESTOP passed 2/2 firmware-reported checks. After the RX 0.1.4 screen, Board B was restored from the bounded AP fixture to TX 0.1.1; read-only probes report Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A receipt](../evidence/physical/rx/board-a-final-after-e4-rx014-20261128T1033Z.json), [Board B receipt](../evidence/physical/tx/board-b-final-after-ap-e4-tx011-20261128T1033Z.json).

An additional bounded 2412 MHz TX comparison then used Board A RX 0.1.4 so the new sparse E4 stream could be evaluated during the existing four-burst profile. All six captures and 3/3 firmware-observed source stops passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios ranged from 77.972× to 179.223×; 1 ms E4 windows produced one 65.0–66.9 ms segment per active capture and did not resolve the four 10 ms gates or gaps. This derived relative E4 trace is uncalibrated and leaves physical pulse timing INCONCLUSIVE. Final probes again confirm Board A RX 0.1.4 and Board B TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json).

Latest native verification: 79 host tests pass, Python compileall and `git diff --check` pass. Hosted Windows checks and all four ESP8266 firmware builds, image receipt validation and artifact upload passed on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854). TX 0.1.1 remains installed and radio-off. Keep Issues #3 and #5 open for improved controlled receiver response and independent RF measurement; Issue #6's physical framed data link remains NOT-RUN.

### Role-reversed RX/TX repeat — 11:11 UTC

After the Board A receiver test, the boards were deliberately role-reversed: Board A / COM21 TX 0.1.1 and Board B / COM24 RX 0.1.4. Two identical three-pair interleaved tests ran at 2412 MHz within the authorized low-power 2.4 GHz ISM scope. All 12 captures validated (4,096 IQ and 1,024 E4 results each), with zero CRC errors, gaps or estimated drops; source-stop/readback checks passed 6/6. Board B produced 9.597× and 10.750× minimum active/max-baseline IQ_EST RMS contrasts. The earlier Board A RX 0.1.4 comparison measured 15.370×. These results show relative peer-estimator response on both receivers but do not identify the signal independently, calibrate sensitivity or isolate gain/AGC.

The E4 envelope did not repeat: one of the first three active records split into four unequal segments while its peers did not; all three repeated records showed one 66.0–66.9 ms segment. Physical four-gate timing remains INCONCLUSIVE. Final probes confirm the original assignments restored, radio off on both: [Board A RX 0.1.4](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B TX 0.1.1](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). The two comparison and analysis receipts are linked from the [TX report](TX-PHYSICAL-TEST.md).

Controller role-reversal support passes 79 native tests; Python compileall, `git diff --check`, hosted Windows tests and all four ESP8266 firmware builds pass. Hosted run [46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854) qualified commit `27ce9db`. No ESP32 board or repository was used for these radio tests.

### Short-window receiver timing test — 11:26 UTC

To observe the full programmed pattern within the nominal TX timer interval, the host controller gained a configurable but bounded `--samples` argument; its original 4,096-result default remains unchanged. A 768-result pilot measured 22.954 ms. The 2,560-result follow-up measured 76.512 ms at 33,458.804 IQ_EST results/s. Three interleaved Board A RX 0.1.4 / Board B TX 0.1.1 pairs at 2412 MHz produced a 22.100× minimum active/max-baseline contrast. All six IQ/E4 captures passed integrity and source stops passed 3/3.

The one-millisecond E4 analysis still reports a single 65.992–66.948 ms above-baseline segment per active capture, not four distinct gates; burst timing remains INCONCLUSIVE. Final Board A RX and Board B TX probes again passed with radio off. The implementation and evidence are linked from the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval). The local suite passes 80 host tests; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted Windows and all four ESP8266 builds on [run 46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).


## Balanced channel and CFO continuation — 2026-11-28 13:30 UTC

A bounded 13-channel receiver screen used Board A / COM21 with RX IQ_EST 0.1.4 and Board B / COM24 with fixed toneburst 0.1.1 at channel 1 / 2412 MHz. Receiver order was 1,13,2,12,3,11,4,10,5,9,6,8,7 then its exact reverse. All 52 IQ/E4 captures passed integrity checks, all 26 source stops passed, and both boards passed final radio-off probes. The conservative relative IQ_EST ratio was 27.549× on source channel 1 and 4.081× on the strongest off-channel stratum, channel 5. This is PRELIMINARY_ON_CHANNEL_EXCESS; channel selectivity and bandwidth remain INCONCLUSIVE because channel response varied between passes and gain/AGC plus ambient RF were uncontrolled. The detailed table, receipts and runner are in the [TX physical report](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen).

Issue #6 synthetic CFO evidence was improved on commit 7183871: after CRC-valid decoding, the decoder refines the phase slope over the full frame. The 0.4 Hz synthetic fixture now estimates 0.401100349 Hz; the 360 Hz preamble-in-payload fixture estimates 359.999223 Hz. Both have valid CRC and zero compared-bit errors. This is host-generated CF32 evidence only; physical framed ESP8266 communication remains NOT-RUN. The current campaign commit 191fb90 passed the native suite (112 tests), offline qualification and both hosted CI workflows: [push run 46151377932](https://github.com/techrote/SDR8266/actions/runs/46151377932) and [PR run 46151382526](https://github.com/techrote/SDR8266/actions/runs/46151382526). PR #9 remains Draft/HOLD.

## Focused receiver-channel continuation — 2026-11-28 13:55 UTC

A balanced repeat on channels 1, 5 and 11 added four active/off pairs per channel against the fixed Board B 2412 MHz tone. Board A's conservative IQ_EST ratios were 14.813×, 2.925× and 1.295× respectively. Channel 5's excess repeated in all four pairs; channel 11 remained below the conservative 2× threshold. All 24 captures and 12 bounded source stops passed; post-test status reports both ESP8266 radios off. The analyzer outputs are [channel 1 vs 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) and [channel 1 vs 11](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json), with method and limitations in the [TX report](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11). These results strengthen a relative source-channel-excess observation; calibrated receiver selectivity remains INCONCLUSIVE. The [PowerShell runner](../tools/run_tx_focus_channel_screen.ps1) was checked in preflight-only mode.

## Current-session radio recheck — 2026-11-28 14:51–14:53 UTC

COM21 and COM24 returned as CH340 devices and were confirmed over their live protocols as the two ESP8266EX boards; COM23 remained untouched. Board A RX IQ_EST 0.1.4 and Board B fixed TX toneburst 0.1.1 passed preflight radio-off checks. One channel-1 pair measured 24.410× relative IQ_EST RMS contrast. A separate three-pair repeat measured 23.855×, 20.225× and 24.407×, with a conservative 20.225× minimum-active / maximum-baseline ratio. All six captures and all three bounded source stops passed; both boards again reported radio off. Raw evidence and limitations are in the [RX report](RX-PHYSICAL-TEST.md) and [TX report](TX-PHYSICAL-TEST.md). This strengthens only the fixed-configuration relative response result; calibration and selectivity gates remain open.
Offline analysis of the three active CF32 captures found strongest IQ_EST bins at 7.548–7.621 kHz, while the three baselines peaked at DC or −8.17 Hz. This is a source-correlated baseband feature, not an independently classified RF tone or calibrated frequency measurement.

## Independent DSP oracle and impairment qualification — 2026-11-28 15:06 UTC

The host DSP lane now generates its own analytic AM, NFM, USB, LSB and keyed-CW sources, then checks eight input scenarios per mode. All 23 applicable recovery gates passed correlation ≥0.98 and gain-fitted SNR ≥20 dB. The report retains clipping, 3 rad phase-jump and 64-sample gap cases as measurements, and scopes whole-record mean subtraction out of AM/NFM recovery because it removes wanted coherent carrier energy at zero IF. The [DSP report](DSP-QUALIFICATION.md), [machine receipt](../evidence/dsp/impairment-qualification.json), deterministic CF32/WAV outputs, [runner](../tools/qualify_dsp_impairments.py) and tests are checked in; CI now regenerates and uploads the outputs. No physical RF or board was used by this DSP qualification.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## RX/TX 0.1.8 qualification update — 2026-11-28

The full Windows host suite passes 139 tests, Python compileall passes, and diff checks pass. RX 0.1.8 and TX 0.1.8 rebuild with the pinned PlatformIO ESP8266 platform 4.2.1 and Arduino core 3.1.2. RAM use is 81.4% for RX and 37.3% for TX; flash use is 26.6% and 26.4%. The [build receipts](../evidence/build) include image SHA-256 identities.

The latest two-board identity check confirms ESP8266EX / 4 MiB devices on COM21 and COM24, with RX 0.1.8 on A, fixed TX 0.1.8 on B, and both radios off. Fixed-gain and OOK physical frame reception remain INCONCLUSIVE; the detailed limits and captures are in the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc). PR #9 remains Draft/HOLD.

## Fresh two-board radio qualification — 2026-11-28 21:42–21:59 UTC

COM21 and COM24 re-enumerated as the two target CH340 bridges. Protocol identity confirms Board A ESP8266EX / RX IQ_EST 0.1.9 and Board B ESP8266EX / fixed TX 0.1.12; both are 4 MiB / 80 MHz. A fresh three-pair 10101010 pilot confirmed all framing and stop checks but was reclassified **INCONCLUSIVE** under the tightened requirement that one measurement path pass every pair (E4 2/3; CF32 magnitude 1/3). The new phase-invariant complex-vector analysis is exploratory and has no qualified threshold.

A separate k=10, decimation-1 bounded-toneburst screen confirmed the ordinary RX capture path and measured 38.794× minimum active / maximum radio-off IQ_EST RMS contrast. The strongest active DFT bins were +8.54–8.69 kHz while baselines peaked at DC; the active cadence varied 24.745–24.791 kresults/s and baseline cadence 25.999–26.819 kresults/s, so this frequency is not a calibrated CFO. All 6 captures passed 128/128 transport frames; transmitter shutdown checks and post-test radio-off probes passed. Raw-linked results and limits are in the [TX physical report](TX-PHYSICAL-TEST.md#k10-decimation-1-complex-response-screen--2026-11-28-21512159-utc).

The receive-only firmware accepts decimation 1 through RX CAPTURE; only RX CAPTURE_DECIMATED limits values to 4 or 16. RX 0.1.10 fractional-PLL control has been physically exercised at −4, +4 and +8 units on the identified ESP8266 boards. The earlier TX 0.1.14 long-code experiment passed the E4 code detector in 2/5 `k=12` pairs; a separate `k=11` repeat passed 3/3 for the known code. The later fixed 40-bit ASK frame decoded through E4 in 3/3 pairs at `k=11`, 3/3 at `k=10` in the original board roles, and 3/3 after reversing roles; all nine radio-off baselines were negative. Complex-I/Q magnitude did not decode. This supports a repeatable relative E4 result for one fixed frame, while broader receiver performance and the digital link remain limited. The 500-trial synthetic E4 gate screens are not calibrated noise models. Board A RX and Board B TX are restored, identified ESP8266EX / 4 MiB devices with both radios off; current receipts and limitations are in the [implementation handover](INITIAL-IMPLEMENTATION.md#fixed-ask-frame-continuation--2026-11-29) and [TX report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). PR #9 stays merged; continuation PR #16 remains Draft/HOLD.

## RX second-order routine audit — 2026-11-29

The RX 0.1.11 raw-register manifests and offline replay receipts hash the exact committed sidecar bytes; all four replays pass integrity, with both active E4 decodes and both negative radio-off controls preserved. The 218-test host suite and compileall passed, and hosted run `46261066524` passed the Windows/offline host and all four ESP8266 firmware-build jobs. Static inspection of the exact default SDK archive places `ram_rxiq_get_mis` in PHY table slot 18; the SDK's `ram_rxiq_cover_mg_mp` calls that slot at object offsets `0x1ff0` / `0x1ff6`. A read-only 64 KiB ROM dump from Board A / COM21 matches the pinned `ESP8266EX` ROM map and shows the parallel `rom_rxiq_cover_mg_mp` helper loading and calling slot 18 at `0x40008c0f` / `0x40008c15`; both sites supply a two-byte output buffer. Board A returned to RX 0.1.11, radio off, AGC restored; Board B remains TX 0.1.16, radio off. This resolves two helper call sites but not their application reachability, argument meanings or a safe way to capture outputs. The raw MMIO zeros remain uninterpreted. See the [audit note](../research/ram-rxiq-get-mis-audit.md), [receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json) and [RX report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

## IQ_EST mode comparison continuation — 2026-11-29

RX 0.1.12 adds the upstream IQ_EST mode-1 setting and reports it in firmware identity/capture metadata. Five controlled profile-0 captures per mode were run on ESP8266 Board A against the owned ESP8266 Board B ASK source at channel 1 / 2412 MHz. E4 decoded 5/5 active frames under both modes; CF32 magnitude decoded 0/5 under either. Mode 1's post-hoc known-bit statistic was closer to separation on average, but remained near chance and did not become CRC-valid decoding. The paired [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) therefore classifies mode-1 benefit as **INCONCLUSIVE**, not as an SNR result. Board A was returned to RX 0.1.11. Continue with upstream IQ_EST producer/E4 call-path analysis before changing embedded DSP; retain RX 0.1.12 as an independently buildable test specimen.

## Direct low-IF reconstruction continuation — 2026-11-29

RX 0.1.13–0.1.15 added an experimental direct estimator/NCO/CIC capture path. RX 0.1.13's first 100 kHz / D=256 fixed-frame decode was later invalidated when review exposed CIC accumulator wrap. The corrected RX 0.1.15 bounded CIC passes the independent wide-integer arithmetic oracle, but physical reception remains **INCONCLUSIVE**: 0/2 exact decodes with fixed gain and 0/2 with AGC at 100 kHz / D=256; the matched 50 kHz and RX 0.1.14 runs also decoded 0/2. Delivered cadence at D=256 was about 983 complex estimator records/s. The separate legacy IQ_EST/E4 route passed a two-pair control. The full trial table, source schedules, artifacts and limitations are in the [RX report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29). Board A was restored to RX 0.1.11 and Board B remains TX 0.1.16; fresh probes confirm both ESP8266 radios off ([A](../evidence/physical/rx/board-a-post-rx0111-restore-20261129T141340Z.json), [B](../evidence/physical/tx/board-b-status-after-lowif-20261129T141340Z.json)).

The deterministic host model now decodes profile 0 through the bounded fixed-point/NCO/CIC path across cycle-counter wrap; its 40 kHz residual-IF negative control does not decode. A hash-verified spectral comparison finds 92.3% of model magnitude energy below one symbol rate, versus a 10.9% median in four active physical captures and 13.6% in paired radio-off captures. Above four symbol rates, the median fractions are 1.2% in the model, 64.6% active and 57.7% radio-off. Active low-band changes are not directionally consistent and the high-band metric is descriptive with four pairs only. See the [comparison receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json). Commit [e077f36](https://github.com/techrote/SDR8266/commit/e077f36216a28b396a6ffcd3f8b22750c714d734) passes both hosted jobs ([push 46274742373](https://github.com/techrote/SDR8266/actions/runs/46274742373), [PR 46274747362](https://github.com/techrote/SDR8266/actions/runs/46274747362)). This suggests that another physical trial should have independent timing and a prespecified low-band envelope discriminator; the current spectra do not explain the physical miss. Preserve the established E4 frame as a separate path and continue offline DSP, workbench and comparative issue work independently.

## SP8ESA IQLIF arithmetic reconstruction — 2026-11-29

The pinned SP8ESA receive loop was reimplemented as an independent host-only arithmetic specimen in [`research/sp8esa_iqlif_reference.py`](../research/sp8esa_iqlif_reference.py). It models signed estimator-register conversion, the Q8 DC tracker, cycle-counter lookup-table NCO, second-order modulo-u32 CIC, normalization and int16 saturation. A direct wide-integer triangular-FIR oracle checks the CIC independently; synthetic ±4 kHz residual tones pass across cycle-counter wrap and the DC-only tail falls below three output counts. See the [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json) and [test module](../tests/test_sp8esa_iqlif_reference.py).

This is **DERIVED/SIMULATED**, not a physical receiver result. It does not reproduce the ROM estimator, analog front end, estimator noise, variable cadence or UART timing. RX 0.1.16 now accepts D=15; Board A produced 13.8–14.4k cycle-derived complex records/s over two finite screen lengths, with complete framing and at least 7.70× source-active/source-off RMS contrast. No low-IF coded frame decoded. The local matched 160 MHz image delivered 25.3k/s versus 13.9k/s at 80 MHz (1.82×), still below the upstream 36k/s report; the upstream implementation and measurement path differ. Next measure the IF/CIC response with a predeclared tone sweep, and independently inspect the finite raw-I/Q snapshot path before retrying coded reception. The [D=15 capture record](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) and [clock comparison](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) document the physical boundaries.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

A separate, preregistered five-condition scan completed 60/60 CAP20 capture/hash/recovery checks, with live gate admission, TX shutdown/offset-center restoration, and receiver radio-off checks passing. Every conservative gate-margin lower bound at host reply exceeded 2.5 ms (range 22.656–23.581 ms). Its analysis is scientifically **INCONCLUSIVE**: TX +12/RX −6 at relative +18 had 9/12 positive dominant signs against the 11/12 requirement. Both +6 groups had elevated matched-control MAD (49.50× and 13.01×), while the −6 group was ambiguous (1.11×, 6/12 block wins). The +6 groups' centered relative code RMS medians were about 0.026 versus about 0.22 for −6 and +18, consistent with weak-record instability as a possible confound. RX PLL has no hardware readback; requested units and 40 MS/s are uncalibrated. See the [RX report](RX-PHYSICAL-TEST.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc) and [EVIDENCE.md](EVIDENCE.md#cross-common-mode-requested-6-phase-spread-screen--2026-11-29-2005-2007-utc).

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC

The post-hoc [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json) rechecks the same 60 payloads and is **DERIVED-DESCRIPTIVE**, not a new physical result. Multi-lag estimates show noisy near-zero +6 behavior but stable control medians from lag 8 onward; the 2,048-point FFT cannot resolve the nominal +6 setting, and the +6/−6 peak bins do not establish phase direction. A clean signed-10-bit synthetic tone at matched relative RMS remains stable, so low RMS alone is insufficient as an explanation. Continue with a preregistered balanced ASK/OOK pattern, interleaved TX-on/level-zero windows and a far-offset control, scored by fixed pattern correlation or an alternate estimator. Physical RF interpretation stays **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:33–20:40 UTC

The [preregistered plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) record 96/96 CAP20 payload captures and 48 paired observations. All framing/hash, source gate/symbol/ASK63, source-stop, receiver radio-off and requested center-restore checks passed: bounded finite acquisition/recovery is **PASS**. RX PLL center is not hardware-read back.

The corrected [analysis](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for source correlation. The preregistered paired centered-RMS metric required at least 10/12 positive deltas at both requested +6 conditions; each achieved 6/12. No +6 source response is established. Secondary DC/raw-power measures are mixed; the far +18 DC change was positive in 10/12, but is not evidence for a +6 response. Supplied 40 MS/s and requested offsets are uncalibrated. The 4,472-cycle trigger-to-DONE figure is CPU accounting (55.9 μs at 80 MHz), not acquisition time. Mean DATA-header-to-full-stop-callback completion was 259.206 ms, with 5–7 frame bits reported started; this is not an RF-off timestamp, and emission may continue while receiver shutdown proceeds. Subsequent host instrumentation separates STOP command-write, TX_STOPPED acknowledgement and callback completion for future captures; it does not change this run's records.

Board A's [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json) reports TX 0.1.19/radio off and shutdown checks passing. The build artifacts are indexed in the [RX report](RX-PHYSICAL-TEST.md#tx-0119-one-symbol-ook-source-correlation-scan--2026-11-29-2033-2040-utc); firmware identity is also recorded in the [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), [image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), and checksum manifests ([image](../dist/tx-0.1.19/SHA256SUMS.txt), [distribution](../dist/SHA256SUMS.txt)). This scan does not establish calibrated RF frequency/amplitude, receiver sensitivity or bandwidth, or continuous acquisition.

## ASK-level rawburst follow-up — 2026-11-29 20:57–21:07 UTC

The initial runner's receiver-only control path timed out on the receiver `INFO` response before CAP20, so its [run](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) is retained as **INCOMPLETE**. Its 24 ASK source captures passed; its 24 receiver-only controls produced no payload. The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) replaced that path with explicitly started OOK gate-off controls. All 48 captures passed payload/hash/source-state/stop/recovery checks, and the [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) remains **INCONCLUSIVE**: 9/12 ASK-level deltas had one sign, but median absolute delta was only 0.143× paired OOK gate-off variation. No ASK-level response is established by this raw-RMS metric.

The next issue #3 hardware direction should use an alternate validated receiver observable, such as the existing scalar E4 path, rather than repeating this metric. Continue independent issue #4 DSP and issue #7 replay/workbench work while that receiver path is assessed. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) confirms Board A TX 0.1.19 and Board B rawburst RX 0.1.1 are radio-off; PLL and sample-rate calibration remain outstanding.

## E4 fixed-frame repeatability check — 2026-11-29 21:17–21:26 UTC

Three current, bounded reversed-role comparisons (Board B TX → Board A RX) each completed all fixed TX frames and passed capture integrity and stop checks, but each produced 0/3 E4 CRC-valid decodes. The last used RX 0.1.10 / TX 0.1.16, matching the earlier 3/3 E4 session; current failure after earlier success establishes poor across-session repeatability, not a firmware regression or calibrated receiver failure. Current final firmware is Board A RX 0.1.10 and Board B TX 0.1.16; both radios are off. The [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json) preserves the preregistrations, runs, offline analyses, historical reference and final status.

Do not pool these sessions. Next, keep issue #3 scoped to diagnosing E4/rawburst repeatability with capture timing, board placement and environmental conditions recorded together; continue issue #4 host DSP and issue #7 replay/workbench tasks independently. Requested carrier/PLL values, ASK/APWR scale and estimator codes remain uncalibrated.

## Randomized three-profile E4 discriminator — 2026-11-29 22:10–22:18 UTC

The new [preregistered matrix](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) completed nine balanced low-power fixed-profile source schedules and 18 matched finite captures. All capture hashes/framing/replays and bounded TX shutdown checks passed. E4 decoded 9/9 active fixed frames (3/3 for each of three immutable profiles); all nine radio-off controls and all nine CF32 magnitude decodes were negative. The separate [replay analysis](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) verifies the result from retained data.

This is a PASS for the exact within-session E4 matrix, not a resolution of the preceding 0/3 same-firmware session; across-session repeatability remains **INCONCLUSIVE**. Issue #3 should now record placement, orientation and session timing alongside any repeat before diagnosing receiver firmware. Issue #6 has one bounded fixed-frame link matrix but no general payload or continuous-link qualification. Both ESP8266 radios were reidentified off at completion ([A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json), [B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json)).

## Independent receiver-board cadence replication — 2026-11-30 01:45 UTC

Board C / COM12 was identified as ESP8266EX / 4 MiB / 26 MHz crystal / CH340,
then flashed with verified rawburst 0.1.3. The prospective randomized 25-
capture experiment used Board B / COM24 as the same bounded low-power channel-1
source. All captures, integrity guards, 25 TX_STOPPED checks and receiver
radio-off checks passed. The preregistered slope was 2.00390625 CCOUNT cycles
per requested word (R²=0.9999631), exactly matching the two independent Board
A scans and their per-count medians.

A radio-off Board C CCOUNT calibration estimated 80.001892 MHz (101/101
samples, R²=0.9999999993, −12.76 ppm half-fit difference), 6.06 ppm above the
Board A calibration. This calibrates the CPU counter, not the RF sample clock.
The nominal source budget passed conditionally; direct gate state at the actual
capture instant and host/USB queue delay remain unavailable. Absolute RF
sample rate remains **INCONCLUSIVE**. COM12 was restored to verified TX 0.1.16;
fresh status probes confirm Boards A, B and C are radio-off. See the [RX
physical report](RX-PHYSICAL-TEST.md#independent-rawburst-receiver-board-replication--2026-11-30-0145-utc),
[analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
and [restoration receipt](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json).

## Matched rawburst 80/160 MHz cadence replication — 2026-11-30

The preregistered 160 MHz profile passed on Board C and Board A with all 25
captures and 25 bounded-source stop checks passing on each. The measured
cycles/requested-word slope doubled from 2.00390625 to 4.0078125, while
independently calibrated 160/80 wall-time ratios were 1.000000 and 0.999990.
The predeclared finite DONE wall-clock cadence gate passed on both units.
This does not identify the RF sample rate; continuous capture and calibrated
RF limits remain open. Board A was restored to rawburst 0.1.3 / 80 MHz, Board C
retains rawburst 0.1.4 / 160 MHz, and Board B's TX source reports radio and
gate off. The full evidence is in the [RX physical report](RX-PHYSICAL-TEST.md#matched-80160-mhz-finite-done-cadence-experiment--2026-11-30),
[Board A comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
and [Board C comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json).

## Auxiliary ESP32-S3 receive exploration — 2026-11-30

The two owner-confirmed S3 boards ran the pinned ESP-SDR receive path with
radio-off startup and bounded operator-triggered captures. Gap-free USB IQS
was measured at 8-bit complex / 125 ksample/s on both; 250 ksample/s produced
gaps and higher virtual-COM baud settings did not raise the ~251 kB/s framed
ceiling. CAP20 and sparse-spectrum modes are distinct products. Both boards
were restored to the known WiDAC application with radio uninitialized. See
the [comparative record](COMPARATIVE-INVESTIGATION.md#esp32-s3-receive-and-native-usb-transport--2026-11-30)
and [specimen journal](../research/esp32s3-sdr-rabbit-holes-20261130.md).

The first preregistered COM16/COM24 cross-family attempt was **ABORTED BEFORE
TX**: the source-off CAP20 passed integrity, but command-to-`RXACTIVE` took
59.9897 ms against the 20 ms admission gate and the 30 ms source window. No TX
started and no paired source-on trial was collected; same-stimulus RF response
remains **NOT-RUN**. COM24 ended radio/gate off and COM16 passed app-only
restoration to the radio-uninitialized WiDAC image. The next step is a no-RF
investigation of RX initialization/admission latency; keep the existing gate
and write a new preregistration before another source-on attempt. See the
[final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
and [raw payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin).

## Corrected specimen inventory and cross-family timing follow-up — 2026-11-30

The current inventory is **three ESP8266 boards (COM21, COM24, COM12), two
ESP32-S3 boards (COM16, COM27), and one separate RP2040/ESP8285N08 hybrid**.
COM27 is the second S3; the Pico hybrid is not an ESP32-S3. Port numbers are
current locators and are rechecked independently before hardware operations.

At the initial cross-family probe, Board C / COM12 was identified read-only
as ESP8266EX / 4 MiB with reported rawburst 0.1.4 at 160 MHz and radio off;
the installed flash bytes were not read/hash-verified at that time. The later
matched COM12 transport comparison installed rawburst 0.1.5 and finished at
460800 baud with radio off (see the dated comparison section below). A separate
archived Board A IQ_EST analysis added CCOUNT
cadence distribution detail without treating sparse outliers as RF sample
loss. The COM12 identity receipt and cadence analysis are indexed in
[EVIDENCE.md](EVIDENCE.md).

COM27 independently repeated COM16's bounded source-off 8-bit / 125 ksample/s
IQS stream. Framing, CRCs and sample indices were continuous, but 815/1,098
host frame-completion gaps were shorter than a nominal frame span. The COM16
source-off capture had the same pattern (818/1,098). Therefore host frame
completion is not a valid per-frame sample clock. V3's five-pair COM24 source
pilot completed all source-off, bounded-start, stop and radio/gate-off checks,
but its preregistered source-attribution analysis is **INCONCLUSIVE** because
the host-time model assigns overlapping sample intervals. Its preliminary
+19.34 dB arithmetic is retained only as invalid diagnostic data, and V3
permits no retry.

V4 now freezes a contiguous sample-index timeline and fixed first-frame
capture-origin grid without using V3 power values. The preregistration
SHA-256 is `DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`;
the 4.5 s source-off admission and schema-v3 mock rehearsal passed, and 40
focused V4 tests pass. Active-disconnect recovery is source-backed but
simulated. V4 remains NOT-EXECUTED/SOURCE-ON-GATED: physical COM16/COM24 source
execution and the fixed run-lock receipt are NOT-RUN. V3 remains
INCONCLUSIVE and permits no retry. See the [V3 audit and V4 research note](../research/cross-family-iqs-source-on-20261130.md),
[frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json),
and [mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).

The opt-in S3 `RX IQSTEL` diagnostic adds receive-only queue/pump timing and host read-trace diagnostics. The original 1,536-record profile failed during Wi-Fi initialization with `ESP_ERR_NO_MEM`; the 1,200-record profile passed radio initialization but produced no IQS frames or valid telemetry block on COM27. Its exact IQSEND result was not retained, and the host timing trace is insufficient to identify the setup failure. COM27 was restored app-only to WiDAC with radio-off state reverified. The 12-byte-record IQTEL2 image built at 663,968 bytes (SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`) passed radio initialization on COM27 but failed before capture at FIR setup (status 1/detail 4); the exact IQTELERR response and radio-off teardown were preserved, then COM27 was restored to WiDAC; the telemetry-disabled 4.5-second 125 ksample/s capture remains the qualified physical baseline. Full hashes and scope are in [EVIDENCE.md](EVIDENCE.md).

Parallel continuation: retain the Board C finite rawburst receiver as a
radio-off receiver specimen; investigate and instrument S3 queue/USB service
timing on saved data before another high-rate capture; keep DSP and Windows
workbench replay work independent of physical RF gates. No calibrated RF
amplitude, sample-clock rate, sensitivity, spectrum, or compliance result was
established in this increment.

An explicit PSRAM-only IQTEL2 buffer remains an unbuilt S3 candidate. First
establish the actual PSRAM mode and usable capacity, prove the static layout
guards and buffer integrity, and test allocation failure before radio start.
The full campaign stop point, inventory and COM27 restoration state are in the
[2026-11-30 handover](../research/continuation-handover-20261130.md).

## Matched COM12 rawburst 0.1.5 source-off transport comparison — 2026-11-30

COM12 / Board C was reidentified as ESP8266EX with 4 MiB flash, a 26 MHz
crystal and CH340 bridge. The same rawburst 0.1.5 / 160 MHz application was
installed at 115200 and 460800 baud in 8N1. Six 2,048-word channel-1 CAP20
captures followed the registered 115200→460800 / 460800→115200 /
115200→460800 sequence. No source port was opened and no RF stimulus was
commanded. All six CRC/count/guard checks and receiver radio-off teardown
checks passed.

Median request-to-payload completion was 569.4525 ms at 115200 baud and
232.9957 ms at 460800 baud. Median effective payload rates were 71.9287 and
175.7972 kbit/s, a 2.4440× end-to-end ratio. The rates include target capture,
framing and host scheduling; they are not pure UART goodput. CAP20 data was
not unpacked, 40 MHz remains supplied replay metadata, and ambient RF was not
characterized. COM12 finished on rawburst 0.1.5 / 460800 with radio off.

See the [hash-linked analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
and the [raw captures and sidecars](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/).

## Matched ESP8266 receiver/source result — 2026-11-30

Issue #3 now has a same-image Board A / Board C rawburst 0.1.5 comparison
with independent Board B TX 0.1.18 source-off controls. The 56-capture
integrity and shutdown gates passed, but the seven-offset phase-slope
replication is **INCONCLUSIVE**: Board C passed (R² 0.98923, minimum
coherence 0.99565); Board A failed the full-range gate (R² 0.92089, with
medians flattening at the near-zero end). Board A's post-hoc negative-offset
subset is exploratory only. The batch does not measure RF sample rate or
absolute frequency. See the [RX result](RX-PHYSICAL-TEST.md#matched-board-a--board-c-rawburst-source-attribution-replication--2026-11-30-1238-1240-utc)
and [machine-readable batch summary](../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json).

Issue #5's Board B source gate also passed in all 28 events: each requested
30 ms window had active-gate, TX stop, center-restore and shutdown checks.
This remains a bounded command/recovery observation, not RF output
measurement; see the [TX report](TX-PHYSICAL-TEST.md#board-b-bounded-source-events-for-matched-ac-rawburst-experiment--2026-11-30).

The next candidate is a small Board A receiver-PLL bracket at a fixed Board B
source setting, with sham controls and an optional Board C reference. It will
test whether moving Board A away from the apparent near-DC flattening restores
a monotonic sample-domain response. Freeze its settings and gates before any
source event. The previous uncalibrated 40 MS/s value remains replay metadata.

## Current continuation state — 2026-11-30 13:09 UTC

This section supersedes the preceding candidate-queue paragraph for the
resumed campaign. The active physical scope is Boards A/B/C, all ESP8266; the
S3 specimens are historical and excluded from this continuation. The optional
hybrid is read-only unless separately authorized. Live profiles and radio-off
status are recorded in the [handover](../research/continuation-handover-20261130.md).

The A/C seven-offset replication is **INCONCLUSIVE**, with C passing and A
failing the active full-range phase-slope gate. The smaller Board A fixed-TX
screen at RX +6/−6/+12 is in implementation and has **NOT-RUN** status until
its exact plan is committed. Four blocks are a bounded screen; no RF or sample
clock calibration is implied.

Independent software work is complete in the current branch: the retained
56-capture phase metrics have an independent verifier; the Windows workbench
has shared pan/zoom controls; and original 2-FSK discriminator/replay code
passes its four-case synthetic qualification. The FSK path has no physical
receiver or transmitter qualification. Detailed artifacts are indexed in
[EVIDENCE.md](EVIDENCE.md), [RX-PHYSICAL-TEST.md](RX-PHYSICAL-TEST.md) and
[2FSK-REPLAY.md](2FSK-REPLAY.md).

## Recheck and implementation status — 2026-11-30 14:06 UTC

Fresh read-only INFO/STATUS checks again matched Board A / COM21 to rawburst
0.1.3 / 80 MHz, Board B / COM24 to TX 0.1.18 / 80 MHz, and Board C / COM12 to
rawburst 0.1.5 / 160 MHz / 460800; all three reported radio off. Receipts are
in the [resumed preflight folder](../evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/).

The rawburst 0.1.3 phase loader, controlled RX-LO runner, preregistration
generator/validator and independent analyzer are implemented. Full host
verification passed 516 tests; compileall and `git diff --check` passed. The
Windows workbench layout qualifier passed at 1180×760 and 900×580. An
independent peer review found no high-impact safety, integrity, timing or gate
defect. The frozen 24-capture plan is hash-validated against 17 implementation
inputs and the fresh Board A/B receipts; its SHA-256 is
`7739D150B4FD3D32D5CBE1C5F102E7236E57AAA722E5BB8EA235DD12ECE1C533`.

## Board A fixed-TX screen result — 2026-11-30 14:15–14:17 UTC

The frozen 24-capture plan completed with all 24 CAP20 integrity checks,
12/12 bounded TX shutdowns, 12/12 gate-timing checks, explicit source-off
controls and final Board A/B safe-off **PASS**. Board C was status-checked
afterward and also reported centered/radio-off. The source-association screen
passed: active lag-one coherence exceeded the paired source-off record in
12/12 pairs, with median contrast 0.5082.

The preregistered near-DC phase-slope spread result is **INCONCLUSIVE**. The
requested relative +6 group (Board A RX −6) had median slope +0.0002546
cycles/sample and MAD 8.25e−6; relative −6 and the −12 far control both had
zero slope and zero MAD across four captures. The result is asymmetric and
does not meet the two-sided spread hypothesis. Sham coherence was below 0.8,
so paired phase subtraction was unavailable. The relative coherence result is
not an RF power measurement; RX/TX offsets and the 40 MS/s replay rate remain
uncalibrated. See the full [RX report](RX-PHYSICAL-TEST.md#board-a-fixed-tx-screen-result--2026-11-30-1415-1417-utc)
and [hash-linked run evidence](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/).

An independent peer replay now confirms all 24 CAP20 hashes/CRCs and reproduces
the active phase/coherence metrics using separate unpacking and arithmetic. A
reusable standard-library verifier also compares all 24 per-capture metric
rows; its [verification receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/independent-verification.json)
preserves the registered **INCONCLUSIVE** result. The next candidate is a
Board A/Board B offset-placement crossover: reproduce relative −6/+6 with the
nonzero requested setting applied either on the receiver board or on the
source board. The four randomized blocks and paired source-off controls give
32 captures and 16 bounded pulses. Both firmware commands call the same private
SDK PLL helper, so this tests board-side application and radio context, not two
distinct SDK setter implementations. Earlier 36/60-capture screens used a
different receiver profile and role assignment; this smaller same-profile
crossover addresses an unanswered board-path question. Freeze its design and
criteria before any source event.

## Resumed implementation and physical batch — 2026-11-30 15:56 UTC

The active continuation uses only the three ESP8266 boards. A fresh CH340 inventory and firmware INFO/STATUS reidentified Board A / COM21 on rawburst 0.1.3 / 80 MHz / 115200, Board B / COM24 on TX 0.1.18 / 80 MHz, and Board C / COM12 on rawburst 0.1.5 / 160 MHz / 460800. All were centered/off. These status receipts are in [preflight-current](../evidence/physical/esp8266-offset-placement-20261130/preflight-current/); no explicit reset, flash, capture, or RF stimulus was issued during this check. COM16/COM27 and the hybrid were not queried.

The new TX/RX offset-placement screen tests matched requested relative settings −6/+6 while placing the nonzero request on Board A's receiver path or Board B's source path. It has four randomized blocks, one active/source-off pair per cell per block, 32 total CAP20 captures and 16 short bounded pulses. Every active capture requires a live TX/gate readback and at least 2,500 µs conservative gate margin at the CAP20 host write (host-reported remaining-time lower bound minus observed readback-reply-to-write delay). Source association must pass in every cell, and per-block contrasts must agree in at least 3/4 blocks. Selector telemetry, strict schedule/hash validation, interrupt recovery and independent per-board restoration are implemented. The Board C locator is excluded from this physical run; it remains at its verified profile.

RX 0.1.6 and TX 0.1.20 build cleanly with sampled PHY-selector telemetry. They are not yet installed and the 32-capture screen is **NOT-RUN** at this update. First commit/push the code and evidence, then reidentify A/B, flash the exact images, verify readback/identity/radio-off, freeze and commit the preregistration, and execute only from that clean revision.

Offline work added a hash-validating CAP20 CSV exporter, a complex single-tone fitting path and synthetic qualification, plus a batch report over the completed 24-capture RX-LO screen. The batch found larger tone-fit fractions in 12/12 active/sham pairs, but 11/12 active frequency fits are at the `1/2048` search boundary; the report treats them as edge-limited. The registered RX-LO outcome remains **INCONCLUSIVE**. The offline 2-FSK replay can test both complex-frequency senses and reports ambiguity when both match.

The unrelated Pico W / ESP8285 hybrid remains out of the planned work, and its USB cable is free for other use. No absolute RF/sample-rate calibration, power, spectrum, sensitivity, bandwidth or compliance result follows from these software and sample-domain results.

## Physical batch availability check — 2026-11-30 16:17 UTC

Immediately before installation, Windows port metadata enumeration found no ESP8266 CH340 interface; it listed only two excluded S3 USB interfaces. No serial endpoint was opened, no firmware/status query or explicit reset/flash/capture/source command was sent, and no custom RF stimulus occurred. The offset-placement run remains **NOT-RUN** until Board A and Board B are freshly enumerated and positively identified. See the sanitized [availability receipt](../evidence/physical/esp8266-offset-placement-20261130/preflight-unavailable-1617z.json). The S3s and Pico/ESP8285 were not operated.

Hosted qualification passed both `host-windows` and `firmware` jobs for commit `2ac5f6f` on [Actions run 46460641401](https://github.com/techrote/SDR8266/actions/runs/46460641401).

## Post-availability CAP20 geometry continuation — 2026-11-30

Fresh Windows serial metadata enumeration again found only COM16 and COM27,
both `VID_303A&PID_1001` S3 interfaces; no ESP8266 CH340 interface was present.
Neither excluded port was opened. The offset-placement experiment remains
**NOT-RUN** pending fresh Board A/B identification; no receiver/source firmware
or RF setting changed. The Pico W / ESP8285 is not planned in this batch and
its USB cable remains free. The exact metadata-only enumeration is in the
[16:48 availability receipt](../evidence/physical/esp8266-offset-placement-20261130/preflight-unavailable-1648z.json).

Offline work added a CAP20 code-geometry summary and a hash-validating analyzer
for the completed 56-capture Board A/C matched run. It reports encoded A/B code
occupancy, component covariance, complex pseudocovariance, circularity and
ellipse orientation/ratio. All 56 payloads and sidecars, run-order hashes and
112 source-status references validate; 28 matched source-on/off pairs are
complete. An independent standard-library scalar unpacker reproduced all
per-capture fields with zero numeric difference. Board A active/off median
circularities are 0.858574 (13/14 defined active records) / 0.045766; Board C
is 0.458086 / 0.034314 (14/14 defined active records). Circularity was higher
in 12/14 pairs per receiver, and no signed 10-bit endpoint code occurred. One
Board A active record has zero centered variance. This is a post-hoc code-domain
description; the registered phase-slope result remains **INCONCLUSIVE** and
no source attribution or physical sample calibration follows. See the
[method](rawburst-code-geometry.md), [analysis](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json)
and [independent check](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry-verification.json).

Hosted qualification for code-geometry commit [`fa91590`](https://github.com/techrote/SDR8266/commit/fa915904f21d2b166471d26464f4317f9ff5515b) passed both `host-windows` and `firmware` on [push run 46466964492](https://github.com/techrote/SDR8266/actions/runs/46466964492) and [PR run 46466985225](https://github.com/techrote/SDR8266/actions/runs/46466985225).

## RAW32 full-word transport and sentinel diagnostic — implementation state — 2026-11-30 17:35 UTC

Rawburst 0.1.7 adds an opt-in `RAW32` path that transports four little-endian bytes per captured word and checks CRC over the complete word. CAP20 remains available. The executable image is 284,752 bytes with SHA-256 `B579104F60A5313AF76B18C4BE9662209272DCC9D02E7D3B4FF2087147A8F022`; linked map qualification passes for the 8,192-byte capture buffer, 64-byte guard, saved copy and heap placement. Upper bits 20–31 remain opaque; the planned fixed output is descriptive sentinel match fractions, histograms and bit counts. It makes no ADC-width, source-association, calibrated amplitude or clock claim.

The host batch now has status-only A/B/C preflight collection with explicit alias/port fields and unique privacy-preserving CH340 hardware-ID fingerprints; identity-gated receiver OFF / source ESTOP closure; exact artifact and map hash validation; ordered A-then-C image installation with firmware-profile checkpoints and readback SHA; a six-capture balanced A/C runner; per-capture port/fingerprint/channel/count/baud/sequence binding; independent analysis comparison; interruption safe-off handling; separate write/readback restoration; and a closure verifier for all three software-reported radio-off states. Frozen COM-to-fingerprint mappings are checked before device commands; any remap stops the workflow before proceeding. Targeted host tests pass; the complete suite and hosted CI remain pending.

Physical plan: **NOT-FROZEN**. Physical run: **NOT-RUN**. Fresh Windows serial metadata at 17:35 UTC showed only COM16 and COM27 (`VID_303A&PID_1001`); no ESP8266 CH340 interface was present. Neither S3 endpoint was opened. No serial status query, flash, capture or transmission occurred. The latest availability record is [here](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1735Z.json). The last status-only A/B/C profiles are the 17:21 receipts in the same batch's preflight folder; current live firmware state is **UNVERIFIED** while the ESP8266 boards are absent.

Once the three boards enumerate, collect new status-only identities, generate the preregistration from those receipts, then commit and push it before installing or transmitting. Use the executable sequence in the [rawburst instructions](../specimens/rawburst/README.md#raw32-full-word-diagnostic-profile--017). Acquisition stays **NOT-RUN** until those steps finish. The later physical candidate is the existing selector-aware Board A/B TX/RX offset-placement crossover; it tests whether the sample-domain response follows requested setting placement and preserves the earlier failed source-attribution outcomes.

## Resume update — RAW32 identity and preflight closure — 2026-11-30 18:28 UTC

Fresh re-audit closed the remaining host-verification gaps: independent verification now checks each 1-based schedule sequence and compares the sidecar payload SHA-256 and byte count with the actual payload. Preflight records final receiver OFF / source ESTOP attempts separately from initial profile checks; an initial profile failure remains **FAIL** even if safe-off succeeds. Each alias is frozen to a SHA-256 fingerprint of its CH340 hardware ID, so raw adapter IDs are not retained. Physical scripts recheck each port/fingerprint mapping before status, flash, capture or stop operations.

The focused capture, install/restore, and RAW32 analyzer/verifier checks pass 59 tests. Full repository tests, compile checks, target build, hosted CI, commit/push, and issue/PR updates remain. Physical work remains **NOT-RUN** because the latest inventory contains only excluded COM16/COM27 endpoints; current live ESP8266 firmware state is **UNVERIFIED**.

## Resume update — RAW32 closure and sub-cycle DSP — 2026-11-30 18:42 UTC

The full repository suite now passes **612 tests**; Python compileall, direct
sub-cycle analyzer `--help`, and `git diff --check` pass. Rebuilding rawburst
0.1.7 reproduced the pinned 284,752-byte image SHA-256
`B579104F60A5313AF76B18C4BE9662209272DCC9D02E7D3B4FF2087147A8F022`. The
linked map check passes again for the 8,192-byte capture buffer, 64-byte guard,
saved copy and heap placement. The batch remains software-only.

The preflight now makes one identity-rechecked retry of the current board's
bounded OFF/ESTOP if `KeyboardInterrupt` interrupts that stop call. It records
both attempts; any interrupted stop keeps the collection result **FAIL** even
if retry confirms radio-off. A new regression test covers this path.

The independent CAP20 sub-cycle comparison is captured in the
[method note](rawburst-subcycle-model.md) and
[machine artifact](../evidence/offline/rawburst-subcycle-model-review-20261130.json).
It reports lower full-record tone residuals in active RX `-6` captures, but
no median held-out advantage across the complete active group; RX `+6/+12`
fits are strongly DC-confounded. The earlier preregistered screen remains
**INCONCLUSIVE**.

Fresh Windows serial metadata at 18:48 UTC found only excluded COM16 and COM27
S3 interfaces (`303A:1001`); neither was opened. No ESP8266 CH340 was present,
so installation and acquisition remain **NOT-RUN** and current live A/B/C
firmware state remains **UNVERIFIED**. The exact record is the sanitized
[availability receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1848Z.json).

The next experiment candidate is a separate rawburst 0.1.8 two-pattern upper
word prefill test, after fixed-sentinel 0.1.7 reaches physical restoration.
Keep 0.1.7 unchanged. It needs its own command, trailer echo, preregistration,
analysis, firmware/map receipts and tests. The Pico/ESP8285 is not scheduled;
its cable remains available.

## Publication and hosted qualification — 2026-11-30 19:02 UTC

Implementation commit [`66f93ec`](https://github.com/techrote/SDR8266/commit/66f93ec12db76609c18bf66e0326d63599c35993)
is pushed to `campaign/initial-implementation`. Hosted qualification passed
both `host-windows` and `firmware` on
[run 46490016075](https://github.com/techrote/SDR8266/actions/runs/46490016075).
The principal issue and existing Draft/HOLD PR have been updated:
[issue #1 continuation](https://github.com/techrote/SDR8266/issues/1#issuecomment-7288743329)
and [PR #16 continuation](https://github.com/techrote/SDR8266/pull/16#issuecomment-7288743822).
PR #16 remains open and Draft/HOLD; there was no merge.

## Availability recheck — 2026-11-30 19:11 UTC

A new metadata-only Windows serial inventory found only COM16 and COM27 with
VID:PID `303A:1001`, both excluded S3 interfaces. Neither endpoint was opened;
no CH340/ESP8266 endpoint was present. The sanitized
[receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1911Z.json)
records zero serial queries, resets, flashes, captures or source commands. No
Pico access occurred. Current Board A/B/C live firmware remains
**UNVERIFIED**, and the fixed-sentinel RAW32 profile remains **NOT-FROZEN** and
**NOT-RUN**. The Pico cable is available; current continuation work is on the
ESP8266 repository and offline tools. When devices enumerate, reidentify all
three CH340 boards and collect fresh status/off receipts before preregistration
or any install/source event.

## RAW32 spreadsheet inspection exporter — 2026-11-30 19:20 UTC

A host-only tool now exports a validated rawburst 0.1.7 RAW32 capture to a word-preserving CSV. Each row includes the original 32-bit word (decimal and hex), signed A/B codes, normalized I/Q, opaque upper-12-bit values and fixed-0x5AA match status. Its JSON companion binds the input payload, capture receipt and CSV by SHA-256, labels the sample rate as user-supplied and unmeasured, disclaims calibrated amplitude, and omits unique chip IDs and serial transcripts. Existing outputs require explicit --force to replace. See [implementation](../python/sdr8266/rawburst_raw32_csv.py), [CLI](../tools/export_rawburst_raw32_csv.py), [synthetic tests](../tests/test_rawburst_raw32_csv.py) and the [Windows export guide](rawburst-csv-export.md).

Verification passed: **616** unittest tests, Python compileall, direct CLI help, and git diff --check.

The physical fixed-sentinel batch remains **NOT-FROZEN** and **NOT-RUN**. The latest metadata-only inventory at 19:11 UTC found only excluded COM16/COM27 S3 interfaces; no endpoint was opened and no ESP8266 CH340 appeared. Current live Board A/B/C firmware is **UNVERIFIED**. The Pico was not accessed and its cable remains available. After fresh identification, complete the existing 0.1.7 batch and restoration before considering a separate 0.1.8 pattern-by-source-state screen. The local ram_rxiq_get_mis callback ABI and side effects remain unknown; do not call it with guessed arguments.

## RAW32 direct Workbench replay — 2026-11-30 19:37 UTC

Commit bda1536 adds direct .raw32 loading to the Windows Workbench through the strict read_raw32() validator. The UI labels the source RAW32 CAPTURE REPLAY, retains the capture receipt for diagnostics, and shows the nominal rate as assumed. Failed opens preserve the active sample buffer, metadata, rate, selection generation and receipt.

The complete suite passes **618 tests**. The focused Workbench state tests pass 12/12; layout-policy tests pass 3/3; compileall and diff checks pass. The real Tk geometry receipt passes at 1180×760 (plot 1164×544 px) and 900×580 (plot 884×364 px); controls fit and the existing 2,048-sample CAP20 replay displays its 40 MS/s rate as assumed, with gaps/drops unknown and audio/serial off. See [layout receipt](../evidence/ui/workbench-layout-20261130T193629Z.json).

Physical RAW32 0.1.7 remains **NOT-FROZEN** and **NOT-RUN**. Latest availability is the 19:11 UTC metadata-only receipt; A/B/C live firmware remains **UNVERIFIED**. The Pico remains unused and its cable is free.

## RAW32 0.1.8 prefill-selection screen — frozen, **NOT-RUN** — 2026-11-30 21:50 UTC

Commit [`efab782`](https://github.com/techrote/SDR8266/commit/efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a)
implements an isolated 0.1.8 RAW32 receiver that accepts only `0x5AA` and
`0xA55` prefill selections, verifies the full 2,048-word buffer by readback and
CRC before arming, and echoes the selected pattern in its trailer. The
identity-gated host workflow installs one target image on Boards A/C, checks
finite capture integrity separately from pattern-following and source-state
descriptions, and restores their exact prior images. Recovery validates paths
before hardware work, enforces the complete source/build manifest, checks
device identity in stored statuses, and continues per board after a missing
device. Without a complete run-order, recovery is `RESTORED-UNVERIFIED`.

The 80 MHz / 115200 build passes at 285,472 bytes with SHA-256
`D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`. The
linked layout passes for the 8,192-byte capture buffer, 64-byte guard, saved
copy and heap. A fresh status-only preflight at 22:00:03 UTC positively
reidentified A/COM21 on rawburst 0.1.3, B/COM24 on TX 0.1.18, and C/COM12 on
rawburst 0.1.5; all are centered and radio off. COM28 was unassigned and
unopened. The current preregistration is hash-bound to that preflight and the
complete source set:
[`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json)
(SHA-256 `89D1F15A62A198A5D5BD722CF2E9A4CA90ADCFD2A7C7EDAE0F15EBB6279CB53A`).
The earlier `preregistration.json` is retained as superseded history because
the CI workflow source changed; it cannot pass the current source-hash gate.

Its 32 captures form four blocks × A/C × two complementary prefills ×
source-off/bounded-active. It includes 16 adjacent matched off/on pairs with
counterbalanced order and at most sixteen explicit 30 ms Board B events. The
fixed score compares requested-prefill bit agreement against its complement:
cell PASS requires all four block scores ≥0.90, cell FAIL requires all four
absolute scores ≤0.10, and other outcomes are INCONCLUSIVE. Source-on/off
histogram distance is descriptive only. No upper-word semantics, source
attribution, RF level or sample-clock calibration is inferred. See the
[batch note](../research/rawburst018-prefill-screen-20261130.md).

Local verification passed **661 unittest tests**, compileall, diff checks,
target build and map qualification. The dedicated 0.1.8 hosted workflow and
the broader repository Windows/firmware qualification both pass on commit
`3474d94` ([prefill run](https://github.com/techrote/SDR8266/actions/runs/46522740443),
[full qualification](https://github.com/techrote/SDR8266/actions/runs/46522740659)).
These are host/build results, not physical execution. The current frozen plan
remains **NOT-RUN**; commit and push it before installing or transmitting.
Recheck all identities immediately before installation. No Pico or S3
operation is in scope.

## RAW32 0.1.8 first physical attempt — 2026-11-30 22:22 UTC

The 0.1.8 installation passed on A/C with complete 285,472-byte image
readbacks. Its frozen first run then **FAIL**ed at sequence 1 (Board C,
bounded-active) with `RAW32 timing counters are out of the expected bounded
range`; 0/32 captures were accepted and the runner verified all boards radio
off. The immutable [run-order](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-01/run-order.json)
records the failure. A/C were restored to their exact 0.1.3/0.1.5 images with
full image readback. Because the run was incomplete, restoration is correctly
`RESTORED-UNVERIFIED`; an independent 22:20 status-only postflight passes all
three original profiles centered and radio off.

The identified implementation mismatch is the 0.1.8 command-to-capture CCOUNT:
it includes the full prefill write/readback, but the shared parser reused the
older `<80,000`-cycle limit. The actual value is not in the failed receipt.
The host fix keeps that field as a positive uint32 diagnostic for 0.1.8 while
preserving the 0.1.7 bound; the predeclared pattern score and scientific gates
are unchanged. Focused tests pass 54/54, the full suite passes **663 tests**,
and compileall/diff checks pass. Source fix and replacement plan are being
committed/qualified separately before any second installation. No conclusion
about prefill-following or source association comes from this failed attempt.

## Resume after first RAW32 0.1.8 failure — 2026-11-30 22:38 UTC

The parser contract is corrected and locally qualified: 0.1.8 retains its
command-to-capture counter as positive uint32 diagnostic data while 0.1.7 keeps
the legacy `<80,000`-cycle bound. Counter timing begins after complete line
reception/prefill-selector validation, before count parsing, and includes the
full 2,048-word prefill/readback. Fresh status-only identity/profile/off checks
passed on A/B/C; exact fingerprints match the established map. Next: commit the
correction, pass both hosted workflows, freeze a new plan from
`preflight-20261130T2237Z`, revalidate identities immediately before install,
then execute the separate 32-capture attempt and exact restoration.
## RAW32 0.1.8 correction qualified; second attempt frozen — 2026-11-30 22:50 UTC

Commit `0b6629a` passes 663 local tests, compileall, diff checks, the focused
0.1.8 workflow and the full repository host/firmware workflow. Replacement plan
[`preregistration-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json)
is hash-bound to the corrected parser and 22:37 A/B/C status-only preflight;
SHA-256 `073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`.
The plan is **NOT-RUN**. Next: commit and qualify the plan, reidentify all three
fingerprints immediately before install, run the new 32-row schedule, then
restore A/C and independently verify all three radio-off states.

## RAW32 0.1.8 result and lower-word follow-up — 2026-11-30 23:15 UTC

The replacement 32-capture screen completed with acquisition-integrity
**PASS**, all devices radio-off, exact A/C restoration and independent
restoration verification **PASS**. Its original preregistered prefill-follow
gate is **FAIL**: all four cells scored 0.0 and every returned word had opaque
upper bits `0x003`. The upper-bit source-on/off TV distances are zero because
that analysis only uses the constant upper field.

A separate hash-validating post-hoc analysis found lower-20 signed A/B
code-norm RMS higher in all 16 bounded-active/off pairs (median `82.6423×`,
range `13.3724×`–`155.2052×`; A 8/8, C 8/8). This is **EXPLORATORY /
NOT-CONFIRMATORY** and does not revise the registered result or calibrate
amplitude, sample timing or RF output. The per-capture source-gate lower bound
at host reply was at least `22.162 ms`; the receiver's command-to-capture-start
counter was approximately `11.5 ms` at its reported CPU profile. The
`143.6 ms` payload-header delay happens after acquisition.

Run artifacts, restoration, a fresh 23:12 UTC A/B/C all-off check, and exact
hashes are linked in the [batch report](../research/rawburst018-prefill-screen-20261130.md).
The new offline analyzer is
[`analyze_rawburst018_low20_posthoc.py`](../tools/analyze_rawburst018_low20_posthoc.py).
Next, preregister a smaller independent replication with one fixed prefill,
four matched pairs per receiver, and a fixed lower-20 code-norm response gate.
Keep source-gate/stop, acquisition integrity, code-domain association and
calibration as separate outcomes. A PREPARE/READY→GO protocol remains a
separate acquisition improvement; the existing run's host/firmware timing does
not justify claiming a missed window.

Fresh 23:36 UTC status-only identity/profile verification again passed all
three ESP8266 boards centered/stopped and radio-off; its receipt and exact
hash are linked in the [batch report](../research/rawburst018-prefill-screen-20261130.md).
The current local suite passes **669 tests**, plus compileall, analyzer CLI
help and `git diff --check`.

## RAW32 0.1.9 Attempt 2 closed; Attempt 3 frozen — 2026-12-01 02:27 UTC

Attempt 2 installed the exact receiver image on A/C and completed one
scheduled C/B1 active capture before its runner failed receipt validation.
That single capture passed CRC, exact count, guard/outside, firmware
overrun/unwritten and receiver radio-off checks; Board B's one explicit 30 ms
event passed gate admission and normal stop/shutdown checks. The shared capture
serializer omitted the 0.1.9 device identity's advertised READY/GO flag and
lease duration, so strict replay rejected the otherwise complete receipt.
The frozen schedule stopped at 1/16; its paired source-state metric is
**NOT-ANALYZED** and the run is not evidence of a reproducible response.

A/C original app images passed write verification/full readback. The recovery
receipt remains **RESTORED-UNVERIFIED** because acquisition stopped early;
restored profiles and all-board safe-off passed, and separate status-only
postflight receipts independently confirmed A/0.1.3, B/TX 0.1.18 and C/0.1.5,
all radio-off. The serializer now copies the two fields from the pre-capture
INFO snapshot. The synthetic end-to-end test passes the strict RAW32 replay
validator; all 713 local tests and compile/diff checks pass.

The distinct [Attempt 3 plan](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preregistration.json)
is **NOT-RUN**, hash `950FCFA7D104C655CF9F6952E9AC9E958A1A983178C7C3BB06628F4F22378092`.
It uses the same 16-row balanced schedule, fixed metric, thresholds and stop
rules with the corrected source and fresh 02:26 A/B/C status preflight. Its
hosted qualification must pass before installation. Attempt 2 receipts remain
immutable. COM28 was not opened; no Pico/ESP8285 or S3 device was accessed.

## RAW32 0.1.9 Attempt 3 — runner condition defect; saved capture retained — 2026-12-01

Attempt 3 installed and verified the 0.1.9 image on A/C and made exactly one
scheduled C/B1 bounded-active capture. The strict-valid 2,048-word capture
passed CRC/hash/count, prefill/token, guard/outside, unwritten/overrun,
receiver-off, source gate and normal source-stop checks. The runner then
rejected the correct `source_off_control=false` active marker because it used
that expected value as an OR-of-failures condition. It stopped at 0/16 accepted
rows; no matched pair completed, and the fixed screen is **NOT-ANALYZED**.
See the [Attempt 3 result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md),
[run receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/run-order.json),
and [restoration receipt](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/restoration.json).

Strict replay and the new [offline RAW32 spectrum tool](raw32-spectrum.md)
show that the saved active record's decoded lower-20 code is constant across
2,048 samples: default mean removal gives zero displayed AC bins/RMS and a
separate `−0.5 + 0.5j` DC mean in normalized, uncalibrated code units. That
single record does not establish RF absence, a cause for the constant codes,
or a source effect. The tool requires strict replay validation and uses
cycles/sample by default; it emits no detection threshold or source-attribution
claim.

The host gate now checks that the source-off marker equals the inverse of the
scheduled active flag, with both expected and mismatched cases covered by a
regression. A/C exact prior app images and profiles were restored, and final
A/B/C radio-off checks passed. Current verified profiles are A/COM21 rawburst
0.1.3, B/COM24 TX 0.1.18 and C/COM12 rawburst 0.1.5. COM28 remained unopened;
Pico/ESP8285 and S3 devices were not operated. Next physical work requires a
commit/hosted qualification, fresh status-only preflight and a separate frozen
plan; Attempt 3 will not be resumed or altered.

## Pre-run continuation snapshot — Board C acquisition diagnostic — 2026-12-01 03:50 UTC — superseded

The 03:46 UTC status-only A/B/C preflight passed: A/COM21 rawburst 0.1.3 at
80 MHz/115200, B/COM24 TX 0.1.18 stopped, and C/COM12 rawburst 0.1.5 at
160 MHz/460800; all three radios were verified off. COM28 was unassigned and
unopened. No S3/Pico/ESP8285 endpoint was operated.

The first uncommitted plan is retained as superseded, **NOT-RUN** history
because it treated RX +12 as an established positive control despite the
historical Board A / 0.1.3 +12 null. A second uncommitted version corrected that
label but still allowed an inconclusive +12 control floor to mask a centered
PASS; it too is retained as superseded history. Final plan
[`attempt-03`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json)
is **NOT-RUN**, SHA-256
`D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
It keeps +12 exploratory and assigns each requested offset its own paired
screen result. Acquisition integrity, source-state validation, per-offset
code-domain response, RF output calibration and sample-clock calibration
remain independent outcomes.

Local analyzer/workflow regressions and final full-suite checks, followed by a
coherent source/evidence commit and hosted qualification, are the remaining
pre-install gates. After qualification, run the plan once, restore exact C
rawburst 0.1.5 / 160 MHz / 460800 baud, and verify all three radios off before
analysis. Do not retry failed rows or open any S3/Pico/unassigned endpoint.

## Acquisition diagnostic closeout — 2026-12-01 04:46 UTC

This closeout supersedes the 03:50 pre-run snapshot above. The plan-bound
Board C attempt completed 8/8; acquisition integrity, source stop/recovery,
wrong-nonce/expired-lease/duplicate-token probes, and restoration all passed.
The centered and exploratory +12 code-domain active/off screens each passed
two pairs, with ratios `8.1108`, `52.6146`, `102.7373`, and `152.0727`.
Independent standard-library replay reproduced every primary metric exactly
and verified the plan/source hashes, device identities/profiles, payloads,
analysis summaries, exact C app-image restoration, and final A/B/C radio-off
checks. This is one receiver and two pairs per offset; it does not calibrate RF
output, sample rate, exact overlap or generic I/Q semantics. The preregistered
+12 setting remains exploratory.

The receiver image was restored to C/0.1.5 / 160 MHz / 460800 baud; A/0.1.3
and B/TX 0.1.18 remain centered/stopped, with all three radios verified off.
This was app-image restoration, not a full-flash restore. No S3, Pico/ESP8285
or unassigned endpoint was operated. See the [attempt-03 run order](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json),
[analysis](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json),
[independent verification](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json),
and [restoration](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json).

The first independent-verifier draft accepted JSON exponent overflow such as
`1e999` as infinity in a comparison. This was found in audit after the replay;
the final verifier rejects non-finite parsed floats and non-integer or altered
source-admission margins. All stored admission values are finite integers at
the fixed 10,000 us requirement, so this hardening did not change the result.
The regenerated final report is SHA-256
`49706E8661D7226F095CFC9EE40A75CDF80587D0F01EE15141F299AE42A1B3AE`.

The next candidate is an 8-capture centered-only A/C replication under matched
0.1.9 / 80 MHz / 115200 receiver settings and the same bounded Board B source.
Use two adjacent source-off/active pairs per receiver, counterbalanced pair
order, a maximum of four 30 ms source windows, receiver-specific control-floor
and both-ratios-at-least-3 gates, and a cross-receiver PASS only if both
receivers pass. The current Board C centered active RMS values differ by about
4.9x, so report per-pair and per-receiver variation. This is a proposed next
batch, not yet preregistered or executed; it requires fresh status-only
identity checks and new evidence paths before using the existing ESP8266
authorization. Keep all S3 and Pico interfaces closed.

## Matched A/C v2 closeout — 2026-12-01 06:53 UTC

The frozen eight-capture run completed 8/8 with all acquisition, source-stop,
protocol-rejection and restoration gates passing. The registered code-domain
screen is **FAIL**, preserved unchanged: A-P1, C-P1 and A-P2 pass; C-P2 has
zero active mean-removed RMS against a `0.00478317` source-off control. The
independent verifier originally conflated run-order labels 1–8 with the
boot-local RAW32 token sequence. A verifier-only correction binds READY/END,
trailer and prefill CRC to the sequence in each captured sidecar; all eight
records have protocol sequence 1 and distinct nonces. The corrected replay is
**PASS** with maximum metric difference `0.0`; it confirms the scientific
**FAIL**. The exact errors, hashes and restored firmware are in the
[dated batch report](../research/rawburst019-acqdiag-v2-20261201.md).

Restoration passed exact A 0.1.3 and C 0.1.5 app-image readback; A/B/C all
ended radio-off. A/C were 0.1.9 / 80 MHz / 115200 during the run; B remained
TX 0.1.18. The Pico cable is available; no Pico or S3 operation belongs to this
continuation. A separate strict offline four-segment analysis found the C-P2
active record constant in lower-20 code throughout all 2,048 samples, while its
paired source-off record varied in every 512-sample window. This descriptive
analysis adds no threshold; the registered scientific **FAIL** remains
unchanged. The [persistence receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/persistence-analysis.json)
is **PASS** for strict replay and computation. The separate duration-aware
audio replay now includes a configurable minimum and bounded resampler kernel.
Both are host-only and use no new RF activity. PR #16 remains Draft/HOLD.

The next physical candidate is a focused Board C repeat of the unchanged
source-off/active pair gate under the matched v2 receiver/source settings, with
four adjacent pairs and counterbalanced order. It needs a new plan and hosted
qualification; no follow-up transmission has started.

## Row-timed matched A/C source screen — implementation / NOT-RUN — 2026-12-01

The previous 2,048-word screens showed full-record source-state response but
did not resolve whether individual finite receiver rows followed a bounded
four-pulse gate pattern. BANK32-0.1.1 now timestamps both endpoints of each of
32 × 64-word row transactions; TX 0.1.24 brackets every gate-register write
with a request and readback timestamp and exposes a binary CPU-clock SYNC
exchange. Separate receiver/source CPU-clock maps, source-off and ARM-only
controls, and a balanced 24-bank A/C schedule form a preregistered candidate.

Audit improved the control match: each control's pseudo-schedule will use the
actual TX START command-write offset from BANKSTART in its matching active
receiver/block, rather than assuming Windows realizes the requested 2 ms
delay. The 2 ms value is a minimum. The replay tests inject 2 ms of host delay;
clock classification labels disclose that their uncertainty envelopes are
empirical and conditional on an affine fit.

Both targets build successfully and the source/config receipts now bind the
exact raw worktree hashes pinned by the plan and runner. The TX SYNC response
layout and a terminal failure path for post-bank checkpoint errors are pinned
and regression-tested. The dated 17:53 status-only A/B/C preflight is stale;
the candidate remains **NOT-RUN** until commit/hosted qualification, fresh
identity/off checks, plan freeze, one-shot execution, exact application-image
restoration and final A/B/C radio-off verification. See the
[method and current batch record](../research/raw32-rowtimed-pulse-envelope-20261201.md).

## BANK32 long-code acquisition and matched-source pilot — implementation / setup-failure correction in progress — 2026-12-02

The receive-only BANK32-0.1.2 target now supports a 32 × 64-word RAW32 bank at
100 ms row spacing with 640-byte time-sync metadata and an 8 s lease. The
fixed 31-chip matcher scores signed-10 row q values against rows 0–30, excludes
the post-code row 31, performs no alignment search, and keeps its frozen
`|r| >= 0.80` gate. Source-off, ARM-only and bounded-active controls use the
same method and produce separate Board A/C results. The matched A/C pilot has
not collected any banks; the separate Board C source-off smoke passed.

The exact image/build and symbol-level SRAM map pass. Synthetic qualification
passes positives at the complete modeled 20–67.5 ms phase envelope, ±5,000 ppm
relative row/source scale and up to 5 ms source transition lateness, with zero
threshold hits in the selected null classes. These are synthetic method
results, not physical false-alarm estimates, clock calibration or RF
measurements. The host runner stops after the first failure, caps active
transmission at eight 3.1 s events (24.8 s total) and includes plan-bound
interrupted-run restoration.

The original local suite passed 1,281 tests, and hosted CI passed 8/8 on
`1cd3aaf5744f473ef68ab682425b71d8f5f615e7`. A fresh identity/status preflight
passed at 09:30 UTC; the source-off smoke already passed with exact restoration.
The first pilot launch then stopped during pre-flash original-image readback
because the runner referenced a helper missing from its restore-helper module.
No target image was written, no bank was captured and no active source event
occurred. A/B/C postflight at 09:33 UTC positively matched the expected
original firmware and radio-off states. The correction is under local
verification; it still requires commit and exact-head CI before a new plan or
physical retry. Preserve the older q-transfer result unchanged and do not
execute the superseded 31-chip queues in earlier entries.

- [Design and current gates](../research/raw32-longcode-pilot-design-20261202.md)
- [Target build](../evidence/build/rawburst-bank-runtime-0.1.2-20261202.json) · [map](../evidence/build/rawburst-bank-runtime-0.1.2-map-20261202.json)
- [Synthetic qualification](../evidence/derived/raw32-longcode-bank-synthetic-qualification-20261202.json)
- [Campaign freezer](../tools/preregister_raw32_longcode_pilot.py) · [runner/recovery](../tools/run_raw32_longcode_pilot.py) · [independent analyzer](../tools/analyze_raw32_longcode_pilot_campaign.py)

### Latest pilot disposition — 2026-12-02 09:44 UTC

The immutable 09:30 plan has SHA-256
`C84E058FD06B9BA4225E176D770D14DDD424FC8DFAF447B2C699FCE1F1EA3DC3` and seed
`FBFDC89729C42B68`. Its [run](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/run.json)
is **SETUP-FAIL**, with zero banks and zero active events. Its
[installation checkpoint](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/installation.json)
records `target_flash_attempted=false` and `flash_attempted_any=false`. The
[no-flash closeout](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0930Z/restoration.json)
reported radio-off false because the old helper path expected Board B TX
0.1.21 while it still held TX 0.1.18. The independent
[09:33:30 postflight](../evidence/physical/raw32-longcode-pilot-20261202/postflight-setup-failure-20261202T0933Z/collection.json)
reidentified all three original profiles and verified them off. There was no
ARM, START or custom transmission.

The working-tree correction routes image reads, target writes and restoration
through the identity-bound BANK32 smoke helpers, adds their smoke tests to the
frozen code/test closure, checkpoints baseline restore profiles before image
readback, and uses the shared dual-profile source-off recovery for Board B.
All 84 hosted-workflow-equivalent tests, compileall and `git diff --check` pass
locally. The old plan cannot be reused after the closure/source hash change.
Next: commit and pass all eight exact-head CI checks, then reidentify A/B/C,
collect a fresh status-only preflight, and freeze a new plan with the same seed
before one run. PR #16 remains Draft/HOLD; do not merge.

## Format-agnostic RAW32 word inspector — implemented / descriptive replay PASS — 2026-12-02

An offline inspector now validates the normal RAW32 capture receipt, payload
length, CRC, SHA-256 and target-reported radio-off gate, then analyzes the
original little-endian 32-bit words without decoding lanes. Its report includes
exact word histograms, per-bit occupancy and adjacent-word transition counts,
repeated-word runs and pairwise empirical distribution contrasts. It records
the analyzer and replay-validator source hashes, capture/receipt hashes, and
duplicate payloads. It applies no threshold and does not report a physical
sample rate or assign ADC, I/Q, analog-unit or calibration meaning.

Applied to the eight preserved `rawburst-0.1.9-acqdiag-v2` captures, the report
shows the same `0x003` upper-word pattern and one constant Board C active
record already documented in the persistence analysis. The original physical
source-association disposition remains unchanged. Implementation and evidence
are linked in the
[inspector research note](../research/raw32-word-inspector-20261202.md).
Continue with the frozen 36-bank gain/source comparison only after the measured
fixed-layout gate is supplied; the latest all-board identity/status/off check
is recorded separately at 16:26:56 UTC.

Commit `7f5c686` passed all six exact-head hosted push jobs across the broad,
RAWBURST 0.1.8, and RAWBURST 0.1.9 workflows; the long-code-bank workflow was
path-filtered for these changes. The six host/firmware contexts appear as pass
on PR #16. See the [mission update](https://github.com/techrote/SDR8266/issues/1#issuecomment-7352534729)
and [PR discussion](https://github.com/techrote/SDR8266/pull/16#issuecomment-7352535228).

## RAWBURST 0.1.9 radio-off serializer canary — first attempt FAIL / restored; corrected retry pending — 2026-12-02

The isolated Board A canary image and linked memory-map gate pass. Its
287,616-byte image has SHA-256
`5D24832244400CCE9C15665C880E0F372FA794C9442DE0B7D06A5B21FB98B1A0` and sends
five synthetic RAW32 words through the production serializer. It has no
capture or transmit path. Exact-head hosted qualification for the canary
passed on `67c60aed5be641cf39046a5a5aa937007dc78518`.

The 19:16 UTC physical attempt installed the image on Board A only after a
fresh identity/status/off preflight and exact readback of the pinned prior
0.1.3 application image. It then **FAILED** before the CANARY command: the
Windows serial-port open applied default DTR/RTS control-line states and reset
the target, so the sole `INFO?` command arrived before target setup had emitted
READY. The exact [run receipt](../specimens/rawburst019canary/runs/board-a-target-20261202T1916Z/run-state.json)
and byte-preserved transcript show no CANARY, capture, source start or RF
stimulus. Board A was restored and its application image read back exactly;
final A/B/C identity/status checks reported all radios off at 19:18:04 UTC.

The host correction sets DTR/RTS false before serial open, preserves startup
bytes, waits for READY and gates CANARY on centered/off INFO without retry.
Delayed READY, discarded pre-READY commands, and no-banner fallback are
covered by tests. The root canary/build/runner suite passes 30 tests after path
normalization; the preceding full suite passed 1,506 tests. A fresh build
receipt was regenerated at the current head for the updated host inputs while
the target image hash remained unchanged. The correction has not yet been
physically retried. The consumed preflight is stale and must not be reused.

The operator reports the boards are wire-hung and the latest photo gives about
35 cm between boards, but does not define antenna-reference distance or
measurement method. The image appears to show different heights/orientations
and a nearby metal curtain rail and eyelets. A roughly-two-amp power cable is
also very close and parallel; cable type, voltage, exact current and route
remain unmeasured. Treat these as station confounds, not established RF causes.
The operator may reroute the cable/boards or fit a longer USB cable. Wait for
confirmation that movement/reconnection is complete before fresh device
enumeration. The current crossover geometry schema `/2` and plan schema `/4`
bind source setup and nearby conductors; the proposed layout must still be
physically measured before freezing the 48-bank A/C crossover.

## Current device/session checkpoint — 2026-12-02 19:18 UTC

At the end of the failed canary attempt, A/COM21 was restored to RAWBURST
0.1.3/80 MHz, B/COM24 remained stopped TX 0.1.18, and C/COM12 remained
RAWBURST 0.1.5/160 MHz. The final status checks reported all three radio-off.
Do not treat COM numbers as durable identities. Because the operator may move
the boards/cable after this checkpoint, take a new identity/status/off
preflight after the layout is declared settled. COM16/COM27 and all S3 devices
remain excluded; the Pico/ESP8285 remains unused and its USB cable is free.

## RAWBURST 0.1.9 post-off snapshot smoke — complete / restored — 2026-12-02

The corrected physical smoke completed after the exact candidate head
`96cab9726c55728d8b79fcc787dccb6ecd69a3ae` passed all seven triggered hosted
workflows. The 22:17:09 UTC preflight identified A/COM21 RAWBURST 0.1.3,
B/COM12 stopped TX 0.1.18 and C/COM24 RAWBURST 0.1.5; all radios were off.
The run used one 30 ms nominal 2412 MHz Board B source window and one Board A
1,024-word opaque RAW32 capture. Acquisition integrity, the recorded
pre-/post-radio-off snapshot gate, source control, exact Board A image
restoration, and final A/B/C radio-off closure each passed. Frame/payload
hashes and scope limits are in [EVIDENCE](EVIDENCE.md#rawburst-019-snapshot-smoke--pass--restored--radio-off--2026-12-02)
and [RX-PHYSICAL-TEST](RX-PHYSICAL-TEST.md#rawburst-019-controlled-source-snapshot--pass--restored--2026-12-02).
The separate first attempt remains a failure before target action and is
preserved as such.

Next, extend the isolated snapshot diagnostic with fixed 10 ms and 100 ms
post-off reads of the captured prefix, unused tail and guard, recording actual
read-point timing while retaining the existing acquisition/stability gates.
This can test stability over a longer bounded interval without assigning
payload semantics. After implementation and exact-head qualification, one
newly preflighted bounded event may exercise the successor.

The A/C 48-bank receiver-by-position crossover remains **NOT-RUN**. The
operator confirmed a 29 cm PCB edge gap, 31 cm adjacent antenna-center spacing
and common trace direction; retain those values without estimating them again
from the photos. With B fixed at M, the L/R stations are each 31 cm from B on
opposite row bearings. Before freezing the crossover, record the height and
bearing references, closest rail clearance, cable routes/clearances and
repeatable fixation. The in-place checklist is in
[esp8266-crossover-rig-20261202.md](../research/esp8266-crossover-rig-20261202.md#in-place-geometry-closeout--required-before-freezing).

## RAWBURST 0.1.9 delayed-readout lifecycle v1 — historical pre-run TARGET-BUILD checkpoint

The following status was recorded before the 2026-12-03 physical run. It is
retained as the v1 design/build record and superseded by the completed result
below.

An isolated successor now records fixed 10 ms and 100 ms post-radio-off
observations of the capture prefix, unused tail and guard, with timing for
each point and scan. The offsets use target-local `micros()` relative to
`radioOff()` return; they are not an independently calibrated timebase.
Existing acquisition-integrity and snapshot.1 gates are
retained unchanged and the lifecycle gate is reported separately. The
289,936-byte target image is
`FC4B056965DC9D07BCA51F9159B51CC287377A8BB9121AF8A3140061D9DB9B81`; seven
focused host/gate tests pass and the SRAM map passes. The clean-input build
receipt and map identities are catalogued in [EVIDENCE](EVIDENCE.md#delayed-readout-lifecycle-successor--target-build--not-run--2026-12-02).
This target has **not** been flashed. It is integrated through explicit
`--profile lifecycle` in the restore-safe one-shot runner; `snapshot` remains
the default. Focused tests cover delayed DATA framing and natural source stop,
one start/GO, lifecycle failure restoration, profile-matched restore-only, and
a real pinned-image rejection before device I/O. The 1,569-test full local
suite passes. Push the implementation, require exact-head hosted CI, and take
a fresh identity/status/off preflight before one bounded physical event.

## Lifecycle v1 physical run — acquisition/snapshot/value PASS; timing FAIL; restored — 2026-12-03

At 01:26 UTC, after exact-head hosted CI passed, the one-shot runner made one
acknowledged fixed 30 ms Board B channel-1 / nominal 2412 MHz source-window
start and one Board A 1,024-word opaque RAW32 capture. There was no retry.
Acquisition integrity, the original snapshot gate, and an independent byte,
CRC, SHA, tail and guard audit **PASS**. The delayed lifecycle gate **FAILs on
timing only**; all prefix/tail/guard values and CRCs matched with zero
mismatches.

| Fixed lifecycle limit | 10 ms point | 100 ms point | Result |
| --- | ---: | ---: | --- |
| Maximum start lateness: 2,500 µs | 5,405 µs | 2 µs | 10 ms FAIL |
| Maximum point duration from target: 10,000 µs | 15,833 µs | 10,428 µs | Both FAIL |
| Maximum per-scan duration: 5,000 µs | Prefix 5,215; tail 5,125 µs | Prefix 5,211; tail 5,133 µs | Prefix/tail FAIL; guards PASS |

Board A was restored/read back to its exact 284,304-byte RAWBURST 0.1.3 image
(SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`);
the runner reports all A/B/C off and `restore_required=false`. A separate
01:47 UTC identity/status/safe-off preflight again mapped L=A/COM21,
M=B/COM12 and R=C/COM24 and passed for all three. See the [run receipt and
raw capture](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/),
[independent audit](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/independent-byte-audit.json),
and [fresh preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postaudit-20261203T0147Z/collection.json).
This result says nothing about calibrated sample or RF rate, RF level, ADC/IQ
semantics, source/sample overlap or payload meaning.

## Lifecycle v2 target candidate — build/map PASS; physical timing NOT-RUN — 2026-12-03

The isolated v2 candidate lives in
[`specimens/rawburst019snapshot_lifecycle_v2`](../specimens/rawburst019snapshot_lifecycle_v2/).
It keeps the v1 comparisons, CRCs, mismatch counts, guard and all three fixed
timing limits. The 10 ms observation now runs before redundant baseline scans;
source and ELF review also found two memory fences per sample and a per-word
CRC call in v1's scan loop, replaced in v2 by one scan-entry fence and inline
CRC. These source/assembly findings motivate the candidate but do not establish
runtime behavior. Its 11 focused tests, PlatformIO build and linked SRAM map
pass; the 290,256-byte image SHA-256 is
`DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982`.
After candidate source commit `3345ca381de76231f5a19c0905b3163c51eb13c9`,
the clean-source receipt (`source_worktree_clean=true`) has SHA-256
`E54A5AE50A8235C15BD027BA5EC9E5069FE25C1CB617618D1A26DAE9CA2E35F0` and the
map SHA-256 is
`5456A786646ABC86727A3BB5D4E0A71D96B7C1E5DE14C4D46DBC0FB110EC477F`. The
initial untracked-source receipt is superseded. Commit
`133402ef8bea2b6fd85aa0f5079146546c1b75d6` adds the exact-pinned
`lifecycle-v2` runner profile, separate host gate, v2 safe-off admission and
profile-bound restore-only recovery. Snapshot remains the default and
lifecycle v1 retains its historical result and behavior. The focused runner
suite passes 13/13 and the full local suite passes 1,575 tests. All eight
push/PR hosted checks passed on exact head
`70db1698542843d0ff528a65de238950057a6941`. The one v2 physical run then
passed the unchanged lifecycle timing limits: at 10 ms, start lateness was
6 µs and total duration from target was 1,719 µs; at 100 ms, lateness was
2 µs and duration was 1,633 µs. Prefix, tail and guard scans had zero
mismatches and matching CRCs. Acquisition integrity, snapshot stability,
source-control shutdown and independent byte/lifecycle replay also passed.
Board A's exact RAWBURST 0.1.3 image was restored/read back and fresh post-run
identity/radio-off checks passed for A/B/C. This single controlled-source
capture is not a causal source-attribution test and does not establish sample
semantics, exact RF/sample overlap, calibrated RF output or sample rate. Keep
the v1 timing FAIL and its limits unchanged; do not repeat either consumed
run. Full evidence and qualifications are in [EVIDENCE.md](EVIDENCE.md) and
[RX-PHYSICAL-TEST.md](RX-PHYSICAL-TEST.md).
