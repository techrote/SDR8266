# Active continuation — RECEIVER-INFERENCE-002

**Active as of 2026-12-04 · Board C/right capture completed 36/36 with integrity PASS; restore/postrun PASS; receipt replay FAIL / finalization BLOCKED / inference NOT RUN · prospective journal and metadata fixes pass focused regressions · baseline checks at 25af3 pass; current inventory/docs head requires fresh exact-head qualification · 11:44Z identity preflight PASS for A/B/C, all off · 12:18Z passive PnP v3 scan sees six ports without storing friendly names · PR #28 and PR #21 remain Draft/HOLD**

## Current checkpoint — Board C/right E4 session

### Latest qualification and device checkpoint — 2026-12-04 11:44Z

At PR #28 head `25af3f5bf7282a01483cef31e705c62e9a2346aa`, push qualification
[47324913722](https://github.com/techrote/SDR8266/actions/runs/47324913722), PR
qualification [47324921735](https://github.com/techrote/SDR8266/actions/runs/47324921735),
and Windows/Ubuntu offline lab
[47324921732](https://github.com/techrote/SDR8266/actions/runs/47324921732)
all passed. This is the exact-head baseline for the prospective journal and
metadata fixes. The separate passive Windows inventory implementation,
receipts, and closeout documentation are a follow-on commit; the combined
head must receive its own exact-head checks before PR/issue closeout.

The fresh INFO-only [identity receipt](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T114424Z.json)
(SHA-256 `aa08d4acb651ef95a516c7872795e5d60e9dfa7095681deacd5649478e393a89`)
passed on selected A/COM21, B/COM12, C/COM24. They report ESP8266EX / 4 MiB;
A is rawburst 0.1.3 at 80 MHz / 115200, B is TX fixed 0.1.18 at 80 MHz /
115200, and C is rawburst 0.1.5 at 160 MHz / 460800. All report radio off.
Board B's shutdown predicates pass except TX-clock readback remains
unavailable. The script sent only INFO/INFO? to the three selected ports; it
sent no reset, flash, capture, seed, TX, or RF command. Opening CH340 may
induce an unobserved reset.

The actual present-only inventory receipt
[`host-port-inventory-20261204T114442Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T114442Z.json)
(SHA-256 `0c1f5d15ed8d3c1f335eadb0a7bafca0b079ebb78a28ec92d38baa4411e60ebc`)
records six Ports-class devices: four CH340 candidates (COM12/21/24/28) and
two excluded S3-class ports (COM16/27). The new CLI ran only
`Get-PnpDevice -Class Ports -PresentOnly`; it opened no serial endpoint and
stored no full PnP instance IDs. COM28 remains unmatched; A/B/C are determined
by explicit INFO identity, never by COM number. The frozen method file remains
unchanged because its canonical method hash is part of the 09:31 plan; its
pre-execution status is a source-freeze snapshot. The current physical outcome
below supersedes that status text for session status. Do not edit old plan,
seed, journals, or captures, and do not repeat the 36-row signal sweep solely
to repair its software evidence gate.

A privacy refinement changed the inventory schema to v3 and produced a new
[present-only receipt](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T121815Z.json)
(SHA-256 `858fa64f86b21b2df692eb0f1e8f946951e2a2acd6242724b115e796f36d2430`).
It again observes six present Ports-class devices: CH340 candidates COM12/21/24/28
and excluded S3-class COM16/27. It keeps only COM locator, standard status,
VID/PID and broad classification; PnP friendly names are parsed transiently to
extract COM and then discarded. The receipt explicitly says serial endpoints
were not opened, radio state was not observed, and no RF command was sent.
The earlier v2 receipt remains unchanged as historical evidence. Nine focused
inventory tests pass, including a customized-name privacy control. The complete
local unittest run was interrupted during the existing timing-aperture oracle
after sustained CPU work and produced no suite summary; treat that local run as
INCOMPLETE. Exact-head hosted workflows remain required.

The frozen 36-row session ran once on 2026-12-04. All 36 rows were retained,
all per-row artifact validations passed, and receiver disarm passed. The exact
original Board A/B/C images were restored and the independent postrun snapshot
passed with every radio off. Board B's TX-clock readback remains unavailable;
its other shutdown predicates passed.

The raw prepare, capture, restore, preflight and postrun receipts are under
[`evidence/physical/receiver-inference-002`](../../evidence/physical/receiver-inference-002/).
The [physical replay diagnostic](../../evidence/physical/receiver-inference-002/session-builder/physical-replay-failure.json)
records acquisition integrity `PASS`, physical receipt replay `FAIL`, session
finalization `BLOCKED`, and scientific inference `NOT-RUN`. The pinned
validator rejects the restore journal's `restore_classify/verified` records:
the live classifier checked INFO/off, but those journal events omitted
`radio_state` and `radio_off_verified`. The first rejection is Board A at
journal sequence 2; B and C classification records omit the same fields.
Do not add inferred fields to the raw journal or recompute its hash chain.

An independent [capture-artifact audit](../../evidence/physical/receiver-inference-002/session-builder/capture-artifact-audit.json)
recomputed all 252 direct manifest file hashes and 36 unique nested wire-file
hashes; all pass, as do the 36 row artifact validations. It also found that all
36 capture sidecars point `metadata_file` and `complex_metadata_file` at the
same current CF32 metadata file, while only `complex_metadata_sha256` and the
manifest hash match its final bytes. The generic `metadata_sha256` alias is
stale in all 36 rows. Preserve these sidecars unchanged. The prospective
producer now updates both aliases after enrichment, and both the finalizer and
independent replay oracle enforce the equality.

The prospective restore-journal fix records the checked INFO/off readback on
future classification events; the metadata producer, finalizer, and replay
oracle now require both aliases to match enriched CF32 metadata bytes. Focused
local regression modules pass: live adapter 24, capture 7, finalizer 24, and
replay oracle 11. The full repository suite passed 895 tests with 3 skips before
these regressions.

Exact-head baseline checks at `25af3f5` passed all three workflows. The
follow-on passive inventory/docs commit requires its own exact-head runs. The
executed physical plan remains bound to its pre-fix source and is not eligible
for finalization with modified source. No new physical run is planned to repair
the software evidence gate; a future run needs a distinct scientific purpose,
new method review, and new freeze.

## Frozen experimental question — Board C/right E4 replication

The preregistered scientific question was whether the frozen E4 profile-shape result repeats
with Board C/right as receiver, Board B/middle as the fixed source, and Board
A/left idle. This changes receiver and station together; it cannot isolate a
board-only or path-only effect. Preserve the registered 60% aperture primary,
fixed 40%/80% diagnostics, 61 header-only timing candidates, 720 profile-order
assignments, thresholds, 36-row schedule, stop conditions, TX 0.1.16 session
image, TX 0.1.18 restoration image, and the confirmed 31 cm antenna-centre
spacing / 29 cm PCB edge gap. The steel rail and nearby parallel high-current
cable remain unisolated covariates.

The paired four-phase synthetic replay is complete on [Draft/HOLD PR #27](https://github.com/techrote/SDR8266/pull/27), exact head
`da51a00dc3ff68b5121f7d1fa669edcd70a33927`, based on PR #21 checkpoint
`091a2c5d335e352c4fa32676c0b267786b6e235e`. Push qualification
[47276180343](https://github.com/techrote/SDR8266/actions/runs/47276180343), PR
qualification [47276187638](https://github.com/techrote/SDR8266/actions/runs/47276187638),
and offline lab [47276187635](https://github.com/techrote/SDR8266/actions/runs/47276187635)
passed. Node and independent Python replay match 369,294 numeric fields across
46,656 holdout rows. This remains synthetic score/threshold behavior, not a
physical phase result. PR #27 remains open Draft/HOLD.

## PR #28 session-builder and freeze correction

The last fully qualified PR #28 head is `5706c926adbb8afcdb4aa9d5c9472335acd526e4`,
based on PR #21 at `091a2c5d335e352c4fa32676c0b267786b6e235e`. Its push
qualification [47291283131](https://github.com/techrote/SDR8266/actions/runs/47291283131),
PR qualification [47291291531](https://github.com/techrote/SDR8266/actions/runs/47291291531),
and Windows/Ubuntu offline lab [47291291610](https://github.com/techrote/SDR8266/actions/runs/47291291610)
passed. Windows host tests ran 889 tests and passed; firmware and offline-lab
jobs passed. The Board C v2 focused suite previously passed 231 tests with two
skipped. PR #28 remains open Draft/HOLD.

After those checks passed, a production freeze package was recorded at
[`board-c-v2-session-20261204T080036Z`](../../evidence/physical/receiver-inference-002/board-c-v2-session-20261204T080036Z/).
Its plan SHA is `140953d1d6c2a824cf5db3f38b257bd3a1a40fbaa222fca579e12fe06cd87f22`,
seed-receipt SHA `1734a44d0cbed7c0e075c98c510a171cb78258512efe5f2681bbf1154856f4e2`,
schedule SHA `b39716e547ec4edf77bc7501aab2cce6b4221f91543e35d78476c42f5561ed15`,
and reviewed-source manifest `dc24bd686029f3ff698d3e85a9702dee730b3505e68b5b627b42495ed8c6d214`.
The source, plan, seed, and independent replay hashes link, and the 36-row
schedule revalidates. However, the plan's state says `FROZEN_EXECUTABLE` while
its copied reason and required-gate list still say exact-head checks, review,
seed, and plan generation are pending. Independent audit therefore classified
it **NOT_ADMITTED_FOR_PHYSICAL_EXECUTION**. Preserve the five freeze files
unchanged; do not edit or use that plan or seed. The separate
[admission audit](../../evidence/physical/receiver-inference-002/board-c-v2-session-20261204T080036Z-admission-audit.json)
records the contradiction and no-operation status.

The committed correction at `c42c959e9e20637f0fb1da3a38d6348b5035d9e5` derives a truthful frozen-plan gate summary,
rejects stale enforcement text, requires a hash-matched 75-path source-review
attestation plus explicit successful PR #28 push/PR/offline-lab run attestations
with exact head/base SHAs before any seed draw, and records the required READY
prepare journal plus plan/port-bound runtime preflight before capture. The
current registered manifest is `564cba3af68e04ea1cfd8c80879efc825941e0dae3a044aea4ce6e09054bc3da`;
the draft SHA is `463c51b835a6994bab11b4741fa09a7a45be4050fe296244c19348269c8e675f`.
Local Board C v2 discovery passes 234 tests with two skipped; the final freeze
module passes 21/21 after its last negative-case expansion. Compilation,
draft JSON validation, and `git diff --check` passed. Review and qualification
fields remain caller attestations: code checks their schema and hash links but
cannot query GitHub or authenticate a reviewer.

At PR #28 head `29debfc7e8b5a9dda6e148f209baded57b8d8f43`, based on
`091a2c5d335e352c4fa32676c0b267786b6e235e`, the exact-head push qualification
[`47303048543`](https://github.com/techrote/SDR8266/actions/runs/47303048543),
PR qualification
[`47303056531`](https://github.com/techrote/SDR8266/actions/runs/47303056531),
and Windows/Ubuntu offline lab
[`47303056450`](https://github.com/techrote/SDR8266/actions/runs/47303056450)
all passed. Independent source review confirmed the registered 75-path set
and method/draft hashes remained unchanged. The replacement package at
[`board-c-v2-session-20261204T093122Z`](../../evidence/physical/receiver-inference-002/board-c-v2-session-20261204T093122Z/)
contains the exact-head review, executable 36-row plan, detached OS-CSPRNG
seed receipt, freeze summary, plan/seed replay record, and package manifest.
The frozen plan SHA is
`761dbf4197a5757313cf25f560cd958e022d9bceb30e4dd92684d382efc79333`, schedule
SHA `bc33f87d856826f3d76d2a9bcc3200d2d0e99ffb5b0a1f68e54e026fd5adf933`, and
seed-receipt SHA
`c3465b093dc132fb702d7af0b0dc80f25a5e4103d8e10d302557cdc48bad9ef1`.
Separate byte-only plan/seed validation passed through the physical replay
validator. It checks hash links and regenerated schedule consistency but shares
the registered finalizer and schedule generator; it is not an independent
schedule algorithm and cannot prove the recorded bytes originated from the host
OS CSPRNG. The source review is also a structured caller attestation.
This plan supersedes the rejected 080036Z attempt; that earlier package remains
byte-for-byte preserved and must never be used. No hardware, capture, flash,
transmission, or RF measurement was performed during the replacement freeze.

## Historical pre-capture device state — 08:54Z (superseded)

The following identity and inventory notes describe the pre-capture baseline;
they are not the current hardware state. Current restoration/postrun results
are in the checkpoint above.

The latest INFO-only identity receipt is
[`device-state-refresh-20261204T0854Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T0854Z.json),
SHA-256 `49abd33a2fdd693855dc19638cb9a44f20e535f39296e8a1e96fa776d85436e4`.
It reidentified A/COM21 as rawburst 0.1.3 at 80 MHz/115200, B/COM12 as TX
0.1.18 at 80 MHz/115200, and C/COM24 as rawburst 0.1.5 at 160 MHz/460800.
All reported ESP8266EX, 4 MiB and radio off. Board B's shutdown predicates
passed but TX-clock readback remains unavailable. Only the three selected
CH340 endpoints were opened for INFO/INFO?; no reset command, flash, capture,
seed draw, TX or RF measurement occurred. An open-induced reset was not
independently observed. This is a baseline, not the final operation-time
preflight.

An earlier passive `Win32_SerialPort` inventory
[`host-port-inventory-20261204T081321Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T081321Z.json),
SHA-256 `edb0a1ffafba596a63b61c675470cc73a6ebb7cbab24405d65caefabd695104f`,
saw only excluded COM16/COM27 `303A:1001`; both stayed unopened and omitted the
CH340 endpoints. The owner confirmed the three USB data cables were connected
to this PC. A present-only `Get-PnpDevice -Class Ports` snapshot
[`host-port-inventory-20261204T085309Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T085309Z.json),
SHA-256 `7cf66ac3c557ba01e9b865c2c642fa4a9388b8ac8ad688c2ec9e8670df8369f8`,
found CH340 candidates COM21/COM12/COM24/COM28 and excluded COM16/COM27. A/B/C
passed the selected-endpoint INFO preflight; COM28 remains unmatched and
unopened. Earlier 05:55 identity details remain in its
[`historical receipt`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T055501Z.json).
No port-map inference is made from a COM number alone.

The 08:46 passive WMI snapshot
[`host-port-inventory-20261204T084608Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T084608Z.json),
SHA-256 `f30fe79e04f9cfc455d4d5200eef883910c9fe9ac3c77b76d9012f2b08e93db8`,
reported only the S3-class devices because its Win32 serial class omitted the
CH340 candidates; the later present-only Ports-class inventory supersedes that
endpoint-presence result. All S3 ports remained unopened.

Pre-capture sequence (completed or superseded; retained for history only):

1. Commit the replacement preregistration package and this active-record update,
   push PR #28, then require exact-head qualification and offline replay on that
   artifact-bearing head. Do not change any of the 75 registered source files.
2. Re-enumerate and positively identify A/B/C for operation-time preflight;
   verify exact original images, baud, role and radio-off state. The 08:54 INFO
   receipt is only a baseline. Bind the original-state receipt to the frozen
   plan and selected ports. Prepare B/C only, require READY terminals+journals,
   then collect fresh plan/port-bound runtime preflight before capture.
3. Execute the 36 rows once with no retries and the pinned bounded TX/stop
   behavior. Restore exact originals, verify image readback and all boards off,
   then record postrun state, finalize the archive, and run independent replay.
   Keep integrity, source association, information recovery and calibrated
   interpretation as separate gates.

PR #21 stays open Draft/HOLD; no merge is authorized. The Pico/ESP8285 hybrid
is optional, and COM16/COM27 plus all other S3 endpoints remain excluded.

## Previous completed offline batch — residual timing, aperture and raw-window phase grid

The frozen [method](E4-TIMING-APERTURE-PHASE-METHOD.md),
[freeze](e4-timing-aperture-phase-freeze.json), executable Node grid,
independent Python oracle and
[result](e4-timing-aperture-phase-result.json) preserve the source-bound
D=16/stride-four path while crossing four generated signal-start positions
within a fixed 64-tick stride (`0,16,32,48`) with central analysis apertures
`40%,60%,80%`. The acquisition windows stay phase-zero; existing ±1-retained-
sample start and ±2% period jitter remain. Analysis timing is fixed at
128/16; no timing fit or holdout selection is used.

All 24 domain/aperture/phase cells use separate 95th-percentile thresholds
from 216 calibration scores. The hash-bound sidecar contains 31,104 holdout
rows, producing 144 summaries with 216 scores apiece across six 36-row blocks.
The seed schedule balances each raw-window phase with all nine start/period
jitter combinations (four calibration and eight holdout repetitions per
combination). The independent Python replay matches **436,833 numeric fields**.

At 60%, generated direct-ASK threshold exceedance rises from 34.7% to 45.4%
for E4 and 35.6% to 44.4% for CF32 log-power from raw phase 0 to phase 48;
filtered ASK remains around 64–67%. State-only exceedance reaches 11.6% in
one cell. Phase is balanced between seed strata but not paired within each
seed. These are descriptive synthetic case fractions only; they establish no
physical phase response, calibrated false-positive rate, RF sensitivity,
register meaning or sample clock. No hardware or physical recording was used.

Fixture geometry remains **31 cm antenna-centre-to-centre and 29 cm PCB edge
gap**. At the time of this offline grid batch, the latest device receipt was
the sanitized 2026-12-03T182410Z receipt. A later INFO-only refresh is recorded
in the active entry above. This grid batch itself used no physical acquisition
or active firmware operation.

The base D=16 assay is re-frozen for the updated source identities: freeze
SHA-256 `d1b210faf9a124b4aeb5158608a76c5e7b4f2455496f89888c21ffccaac9cc40`,
result SHA-256 `1ae1e4d9210d1a1bf21cee97772a1445d8b7a6befca5918438bd2188f44f3123`,
and holdout JSONL SHA-256
`588fd4fbc4b8e2347ee65eaae2bc4eafbec66835b828198949be53ef7284d603`.
Grid freeze SHA-256
`e2b741dbe233fee25d5825e7ad43e7013f96df2bc3bd61373232a2406d48b349`, result
SHA-256 `1a670d5a8c1831d3b8beed175cfb9496d7fcf39814b66df6202c73c1c166e2f4`,
and holdout JSONL SHA-256
`83dee356900356b1f385c090af6844e1886474d62e1fe824d77456445693f01b`.

The first exact-head workflow run on `880be7c` passed the Windows replay and
firmware jobs but both Ubuntu offline jobs stopped at the frozen-source
identity check. The freeze had hashed `specimens/rx/src/main.cpp` as Windows
CRLF worktree bytes, while Ubuntu checks out LF bytes. The file now has an
explicit `eol=lf` attribute; its canonical source SHA-256 is
`b72e5b663e9f7cae8bf6fbb7c5e3cd89d7d7d52e0057695378a31b919cc79215`.
The base and grid freezes/results were regenerated and the independent Python
oracles pass locally (39,377 and 436,833 numeric fields, respectively). The
holdout payload hashes are unchanged. The full local unittest discovery was
started but interrupted during its long integration tests, so no full-suite
PASS is claimed for that grid batch. The later paired-phase commit at PR #27's
`da51a00` head passed its exact-head push qualification, PR qualification and
Windows/Linux offline-laboratory workflows; see the active entry above.

The subsequent paired four-phase synthetic replay is recorded in the active
entry above and in PR #27. It used fresh seed ranges and shared noise streams;
its holdout was not used to retune the completed grid.

## Previous completed batch — source-bound D=16 and stride-four observation replay

The [frozen method](E4-REGISTER-DECIMATION-METHOD.md),
[source freeze](e4-register-decimation-freeze.json), Node generator,
independent Python oracle, compact [machine result](e4-register-decimation-result.json),
and hash-bound holdout table
[e4-register-decimation-result.holdout.jsonl](e4-register-decimation-result.holdout.jsonl)
model the pinned receiver path: `E4[n] = floor(sum(raw[64*n:64*n+16])/16)`.
This is a D=16 integer register mean at phase-zero output indices `0,4,8,…`;
the 48 intervening register reads do not enter E4 but advance the synthetic
filtered state. The 1,024 retained values map to 65,536 synthetic raw ticks;
they do not establish elapsed time or RF sample rate. CF32-like synthetic
values average the 16 real/imaginary estimator codes before float32
`log1p(re²+im²)` conversion.

At retained noise 0.25, the new held-out exact-order threshold exceedance rates
for E4 / CF32-log-power are 4.5% / 6.9% for state-only, 5.2% / 8.0% for
state plus drift, 36.1% / 40.3% for direct ASK, 63.5% / 63.5% for filtered
ASK, 50.0% / 50.3% for mixed ASK plus drift, and 4.5% / 7.6% for wrong-order
permutation. The earlier scalar-grid assay gives a similar qualitative
pattern. These are generated-case fractions, not physical error rates,
sensitivity, p-values, or register-semantic evidence. Residual timing remains
±1 retained sample with uncorrected ±2% symbol-period mismatch.

The final independent replay matches **39,377 numeric fields** over 3,456
held-out trials, 288 calibration scores, and 12 model/domain summaries. The
focused regression ran **2 tests** and passed in 90 seconds. E4's source-level
RMS ratio remains about 3.257 for the synthetic state-only model while its
median order score stays below zero; scalar contrast still does not require
payload following in this generated example.

Final freeze SHA-256:
`7dbf3e19dd11a07ca1caf589021b6a52d0741be6aee7e7d7083f20ddd8b1df95`;
result SHA-256:
`92db20409679170eb51409fa7a013db33082cef12052ed0d0eada81a45d06da6`;
holdout JSONL SHA-256:
`588fd4fbc4b8e2347ee65eaae2bc4eafbec66835b828198949be53ef7284d603`.

No physical recording was read and no board, serial port, firmware, seed draw,
capture, or RF was used. The source pins establish the digital aggregation
path, not the physical quantity represented by `0x600005E4`; E4 and CF32 are
still outputs of one IQ_EST loop. Geometry remains **31 cm antenna-centre to
antenna-centre** and **29 cm PCB edge gap**. Physical acquisition and active
firmware operations remain under Luna's separate ownership; this research
increment remains offline.

The planned residual timing/aperture grid was completed in the section above.
Its results remain synthetic and do not identify E4 semantics. The later
paired-phase follow-up and its exact-head CI are recorded in the active entry
at the top of this file.

## Historical scope and device identity — 2026-12-03 (superseded)

The owner has removed the ESP32-S3 boards from this campaign. Preserve their
dated records as read-only historical evidence; do not open, reset, flash, or
operate COM16, COM27, or any other S3 endpoint. The Pico W / ESP8285 hybrid is
optional and is not used in this batch. Current board aliases are A/left,
B/middle, C/right; locators are transient and require re-enumeration before
physical work. The physical layout is fixed at **31 cm antenna-centre spacing
and 29 cm PCB-edge gap**, with all traces aligned and boards facing down.

The latest sanitized [read-only identity receipt](../../evidence/physical/receiver-inference-002/device-state-refresh-20261203T182410Z.json)
re-enumerated the selected CH340s and positively identified A/COM21 as
ESP8266EX / rawburst 0.1.3 / 80 MHz / 115200, B/COM12 as ESP8266EX / TX fixed
0.1.18 / 80 MHz / 115200, and C/COM24 as ESP8266EX / rawburst 0.1.5 / 160
MHz / 460800. All three reported 4 MiB flash and radio off. Board B reported
all available shutdown predicates passing and `tx_clock_disable_issued=true`,
but `tx_clock_readback=false`; this is not independent RF output evidence.
Opening each selected CH340 may have reset that ESP8266. No reset command,
flash read/write, seed draw, capture, or TX occurred.

The host operation tools require explicit port and role selection, then check
the selected USB descriptor and firmware identity. A wrongly mapped compatible
CH340 can still be opened for INFO before the firmware mismatch is rejected;
opening may reset it. Before any future physical command, establish a fresh
owner-verified port map independently, and never pass COM16, COM27, or an
unverified endpoint. No device tool was invoked for this offline closeout.

The first attempt is retained as a sanitized
[FAIL receipt](../../evidence/physical/receiver-inference-002/device-state-refresh-20261203T182237Z.json):
Board A returned its expected rawburst 0.1.3 INFO fields and radio-off state,
but the new preflight incorrectly required a JSON `type` field that the
rawburst `INFO ` protocol does not send. B and C were not opened on that
attempt. The validator now checks the transport-specific response contract;
the focused suite passes 15 tests and the repeat preflight passed on all three
boards. The TX version split is deliberate: the Board C draft retains B's
exact 0.1.18 original image and restoration target, and installs the exact
0.1.16 session image to match the prior Board A session. The binaries are not
equivalent; do not substitute one for the other.

## Objective and active result

Determine why the owned ESP8266 E4 statistic stays active/off-associated when
the evening captures fail to recover their fixed message. The bounded
header-fitted affine-clock test is complete. On 18 source-pinned records, the
fixed and affine receivers both recover 0/9 active tails; the affine receiver
produces 0/9 CRC-valid matched-off candidates. The predeclared affine
timing-rescue criterion FAILS; the broader timing cause remains INCONCLUSIVE.
The earlier 9/9 active/off scalar RMS contrast is preserved and is not
information recovery.

The subsequent frozen randomized-matrix holdout finds repeatable normalized
payload-symbol shape: own-profile active correlation exceeds matched-off in
9/9 held-out folds and wrong-profile templates in 8/9. Own-template medians
for profiles 0/1/2 are 0.908/0.858/0.990. The same header search accepted 2/9
off fits; this is descriptive sample-index shape evidence, not new frame
recovery or a physical timing result.

The frozen first-order scalar response replay on the 18 evening records
produces no new active exact-frame rescue over the fixed baseline (0/9) and no
matched-off CRC-valid accept (0/9). The preregistered sensitivity gate FAILS
for lack of active recovery. It weakens this one-pole explanation for the
corpus but leaves the observation mechanism INCONCLUSIVE; it does not change
either the fixed-clock or affine-clock 0/9 frame results.

A separate RETROSPECTIVE_EXPLORATORY allocation audit covers the 18
randomized-matrix records, not the evening-failure group. The active-minus-off
profile-margin statistic is 0.5786094466270262; 210 of 216 within-block label
allocations are lower, with six tied at the maximum and none higher (ascending
rank interval 211–216/216). This is a descriptive rank, not a p-value or
prospective confirmation. The independent Python replay exactly reproduces
the 216 statistics and all nine observed active/off fold scores. It changes
none of the fixed, affine or one-pole 0/9 frame-recovery outcomes.

A post-run review corrected the receipt's “additional recovery” calculation
from a net aggregate-count difference to a per-record exact-frame rescue
(header accepted, expected frame and CRC valid, with no exact baseline match).
The records and 0/9 result are unchanged; a synthetic equal-count loss/rescue
case now guards the decision logic. The frozen timing grid and threshold were
not changed.

The frozen 36-row prospective holdout has since completed in one physical
session. Integrity and source-state gates PASS; 9/18 active and 0/18 off rows
recover the expected frame plus CRC. The profile-shape gate passes narrowly
(720 assignments: active-specificity p=0.04028; active-minus-off p=0.04722);
the separate source-state association is p=0.000125 over 8,000 assignments.
This is one-session sample-domain evidence only. Exact original application
images were restored and read back on A/B, C remained unflashed, and all three
radios were verified off at 07:49:45 UTC. See the current continuation entry
at the end of this file for identities, hashes and the next implementation.

Retrospective randomization review found that the frozen Board-A plan's
date-like seed `20261203` has no separate random-draw provenance receipt in the
repository. The 720/8,000 enumerations and recorded gate outcomes are retained,
but their p-values are nominal conditional on the registered assignment
model; they are not independently verified exact design-based probabilities.
Future physical inference requires a documented host-CSPRNG seed draw before
capture, or conditional/model-based language for assignment fractions.

A source-bound post-hoc decomposition now makes the narrow shape result's
limits visible without changing its frozen gate or adding p-values. Active
own-minus-best-wrong mean margins were +0.312 (profile 0), -0.321 (profile 1),
and +0.090 (profile 2); profile 1 was negative in all six rows and recovered
only 1/6 frames. Leave-one-block-out overall margins turn negative when block
5 (-0.0398) or block 6 (-0.0436) is omitted. This is block-sensitive,
single-session descriptive evidence, not a new confirmatory test. The
[decomposition report](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json)
is regenerated by the hash-checking offline tool and independently checked in
the focused tests.

The first offline Board-C v2 implementation slice is now present. The
role-aware plan loader and `tx-e4-board-c-v2-dry-run` CLI pin the A-idle /
B-source / C-receiver role map, exact image/CPU/baud profiles, source and RX
settings, the 31 cm antenna-centre spacing and 29 cm PCB gap, and the 36-row
balanced schedule. It also requires recording the nearby load's observable
state at session start and any observed switching by block, or marking it
unknown; the load remains untouched. The preview lists the B/C-only planned
write set and C's 460800 → 115200 → 460800 baud transition. It opens no serial
ports and creates no output files; the plan remains explicitly
DRAFT_NOT_EXECUTABLE. Focused unit tests and the separate standard-library plan
oracle pass. A separate offline provision/restore decision path is now added
below. Neither path opens serial, reads or writes flash, or produces physical
preparation/restoration receipts. A pure byte-only evidence finalizer has since
been added (see the current implementation entry below); it validates supplied
receipts but does not create them. A physical capture producer, physical
receipt writer, and independent replay were still unimplemented at that dated
stage. The end-to-end session builder was identified in a later 2026-12-03
checkpoint; its implementation and current qualification state are recorded
in the active entry at the top of this file.

The E4/CF32 aligned-energy reanalysis uses the metadata-fixed `E4[n]` to
`CF32[4n]` pairing, with no timing search. Its receipt reports active median
r=0.71360, off median r=-0.08950, mean paired Fisher-z=0.94732, and an
exploratory balanced-assignment rank of 1/8,000. The metric was selected after
the Board-A result and remains **EXPLORATORY_POSTHOC**; a fixed definition is
now listed only as a secondary future Board-C outcome.

The pinned RX 0.1.10 source snapshot (`eadfcbf`) supports the four-to-one
mapping: each decimation-16 output combines its own IQ_EST and E4 average, and
E4 is stored for every fourth output with the paired frame timestamp. The
build receipt pins the binary image but does not record its source commit, so
the source review is supporting mechanism evidence rather than an exact
source-to-image proof.

The current Board-C draft SHA-256 is
`5886caa461296d3733226c5f5cc5262fc722a6683aea902bb03b7ab180a4912e`. Plan
validation now rejects an alternate structurally valid schedule even if its
schedule digest is recomputed under the registered seed. The offline
provision/restore decision code pins local image hashes, ESP8266EX family,
4 MiB flash capacity, and exact firmware, version, CPU, baud, image and
all-radio-off evidence; Board A is never assigned a write, and B/C support
per-board partial-restore decisions. It binds the canonical plan, current port
map, and recomputed provision preview. It exposes decisions only and has no
serial or flash implementation.

## Ownership and physical state

The capture-session restoration receipt at `2026-12-03T07:49:45Z` confirmed
the exact original A/B app images, left C unflashed, and all three radios off.
The latest sequential read-only identity/status refresh completed at
`2026-12-03T12:57:44Z`; the [sanitized receipt](../../evidence/physical/receiver-inference-002/device-state-refresh-20261203T125744Z.json)
records its source hashes and observations (SHA-256
`66f1ad49b3c46e144cbab750dfb4ac7c9ed9ad1320cbec0f2973290d39ee32b3`):

| Alias / position | Port locator | Verified runtime profile | Radio |
|---|---|---|---|
| A / left | COM21 | rawburst 0.1.3, 80 MHz, queried at 115200 | off |
| B / middle | COM12 | TX fixed 0.1.18, 80 MHz, 115200 | off |
| C / right | COM24 | rawburst 0.1.5, 160 MHz, 460800 | off |

All three positively reported ESP8266EX and 4 MiB flash. Board B passed its
firmware shutdown checks; TX-clock disable was issued but has no clock
readback. COM28 remained unmatched and unopened. COM16/COM27, the S3 endpoints,
were left unopened. Opening the three INFO/status ports can automatically
reset an ESP8266, so a reset may have occurred; no reset command, flash,
capture, or TX operation was issued during this refresh. The fixed setup is
31 cm antenna-centre spacing / 29 cm PCB edge gap with all traces in the same
direction. No Pico/ESP8285 operation occurred.

## Reproducibility identity

- Branch: `research/receiver-inference-002`; PR #22 remains Draft/HOLD on PR #21.
- Raw data and capture-sidecar revision: synthesis
  `c3bc9bcd3965abac5e473c1eeee44645ece54b03`.
- Frozen method: [E4-AFFINE-METHOD.md](E4-AFFINE-METHOD.md).
- Executable analysis: [e4_affine.mjs](e4_affine.mjs) and
  [e4_affine_replay.mjs](e4_affine_replay.mjs).
- Result: [e4-affine-receipt.json](e4-affine-receipt.json), with all 18 data
  and sidecar SHA/count identities, both manifest hashes, and canonical source
  hashes. The archive pins 18 records across nine active/off pairs and three
  separate evening strata.
- Frozen matrix method: [E4-REPEAT-SHAPE-METHOD.md](E4-REPEAT-SHAPE-METHOD.md).
- Matrix replay and result: [e4_repeat_shape_replay.mjs](e4_repeat_shape_replay.mjs),
  [repeat_shape.mjs](repeat_shape.mjs), and
  [e4-repeat-shape-receipt.json](e4-repeat-shape-receipt.json). The independent
  Python oracle verifies the input identities, header fits and all fold scores.
- Frozen scalar response method:
  [E4-STATE-RESPONSE-METHOD.md](E4-STATE-RESPONSE-METHOD.md). Its separate
  [algorithm](e4_state_response.mjs), [pinned replay](e4_state_response_replay.mjs),
  [receipt](e4-state-response-receipt.json), and independent standard-library
  Python oracle verify all 18 source files and sidecars. The header-only model
  selection leaves source role, expected tail and CRC out of the fit.
- Retrospective profile-label allocation method:
  [E4-RANDOMIZATION-METHOD.md](E4-RANDOMIZATION-METHOD.md), replay
  [e4_randomization_replay.mjs](e4_randomization_replay.mjs), independent
  standard-library oracle [e4_randomization_oracle.py](e4_randomization_oracle.py),
  and [receipt](e4-profile-label-randomization-receipt.json). This covers the
  separate randomized-matrix captures and is explicitly exploratory, not a
  p-value or prospective physical validation.
- Aligned E4/CF32 energy association:
  [method](E4-IQ-ALIGNED-ENERGY-METHOD.md), Node replay
  [e4_iq_energy_coupling_replay.mjs](e4_iq_energy_coupling_replay.mjs),
  independent Python replay [e4_iq_energy_coupling_oracle.py](e4_iq_energy_coupling_oracle.py),
  and [receipt](e4-iq-energy-coupling-receipt.json). This post-hoc Board-A
  result uses only E4[n] to CF32[4n], includes all 36 rows, and is not
  confirmatory.
- Fixed-lag E4/CF32 temporal-specificity diagnostic:
  [method](E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md), Node implementation
  [e4_iq_energy_fixed_lag_diagnostic.mjs](e4_iq_energy_fixed_lag_diagnostic.mjs),
  independent standard-library [Python oracle](e4_iq_energy_fixed_lag_oracle.py),
  [receipt](e4-iq-energy-fixed-lag-diagnostic-receipt.json), and focused
  synthetic/replay tests. It rechecks every raw E4/CF32 stream and independently
  recomputes per-capture correlations, paired Fisher-z differences, and every
  descriptive summary at fixed offsets `[0,1,2,3,4,16,64,256]`, without lag
  selection or p-values. Active correlation remains high at neighboring
  offsets and declines only gradually, compatible with a shared smooth envelope
  or changing acquisition state; this does not isolate direct estimator
  coupling. The checked-in receipt SHA-256 is
  `0c14476d2a6ab5a80e8ae363f9e388924cb9f617e6568a73c4a24575446b17a8`. The
  independent calculation compares 2,800 numeric fields; it reuses the frozen
  base Python oracle for evidence-structure, metadata, and sidecar semantics,
  so the statistics are independent but the entire validator chain is not.
- Pinned capture code explains the gain fields: startup INFO is recorded before
  RX PREPARE, while all 18 sidecars record the fixed profile and successful
  RF/VGA 0/0 readback before capture. This is programmed/read-back state, not
  calibrated analog gain.

## Remaining uncertainty and next executable action

The affine and first-order response grids did not recover exact frames. Affine
fitted drift landed at ±0.5 symbol for 5/9 active and 5/9 off records, and
median training-correlation increase was similar for active and off records;
fitted drift is not a physical clock measurement. The one-pole response model
produced no active rescue and should not be expanded on this same corpus. The
matrix shape result is only three blocks per profile and belongs to that
randomized capture series. Its retrospective label-allocation rank is
exploratory and does not supply prospective confirmation. The E4 scale and
RF/sample timing remain uncalibrated. Firmware, IQ-estimator-mode and transmitter strata differ across
the evening groups, so keep them separate. Further mechanism identification
needs a prospectively held-out owned session with matched source-off controls;
continue under the active physical continuation and do not reinterpret this
retrospective result as a physical validation.

The offline v2 slice includes strict Board C plan loading, no-serial plan and
provision/restore decision CLIs, exact local image binding, exact
firmware/version/CPU/baud/image state classification, chip-family and 4 MiB
flash-capacity checks, Board-A no-write and B/C partial-restore decisions.
The checked-in draft plan is pinned at
`5886caa461296d3733226c5f5cc5262fc722a6683aea902bb03b7ab180a4912e`; tests
reject a structurally valid, rehashed alternate schedule. A new synthetic-only
transaction model exercises all-board preflight, B/C-only writes, reverse
rollback and retryable partial restoration using explicitly marked fake
device/receipt doubles. It requires `physical_execution_permitted=false`, has
no serial/esptool adapter, CLI, persistent receipt writer or TX START route,
and cannot consume the checked-in draft: its admission gate rejects before any
callback. A review found and fixed a final-readback reset edge; each final
readback is now followed by a fresh exact-profile/radio-off query, with a fake
reset regression test. The fixed-lag diagnostic remains retrospective and
descriptive; its independent Python oracle recomputes the full report and
2,800 numeric fields. The synthetic markers are misuse guardrails, not
physical authorization; these entrypoints must remain simulator-only. The
focused v2/fixed-lag checks and independent plan oracle pass. The full local
suite passes 671 tests with two expected skips; the focused Board-C
transaction/plan/decision/CLI set passes 41 with one expected Windows
symlink-privilege skip. Code head `9eebe05432554f6b9bd7ab4febeccb879f4125e8`
passes all four exact-head hosted runs: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47099636474),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47099636559),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47099645544),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47099645491).
No seed has been drawn and no hardware, serial port, firmware or RF was
touched in this batch.

The deterministic `20261204` seed remains only an offline draft fixture. For a
future executable plan, draw four raw bytes from the host OS CSPRNG, decode
unsigned big-endian, record and reject zero draws, accept the first nonzero
uint32 without modulo reduction, and bind all raw draws plus host/runtime,
method, generator, template, schedule and whole-plan hashes in the pre-capture
receipt. Do not draw until the method/toolchain are frozen, hosted-qualified
and the physical session is ready. The human-readable primary and aligned-
energy method drafts now specify the same four-byte, big-endian, nonzero seed
rule and provenance as the plan. This correction is documentation-only
relative to the hosted code head above. The documentation closeout head
`7a1a2eebf5865be045c10b613348c42d9da480f6` also passes all four exact-head
checks: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47100964375),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47100964429),
[PR qualification](https://github.com/techrote/SDR8266/actions/runs/47100975555),
and [PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47100975595).
The offline-only candidate generator and independent standard-library
schedule/receipt oracle are now implemented. With the deterministic test
vector `20261204`, the candidate reproduces the draft's complete 36-row
schedule. The receipt binds the pinned draft, current method and analysis
sources, generator, template, supplied seed bytes, schedule and full serialized
candidate. Its claims explicitly state that caller-supplied bytes do not prove
OS-CSPRNG origin and physical execution is prohibited. The CLI rejects
duplicate JSON keys and invalid UTC dates. Fifteen focused candidate tests
and the full local suite (686 passed, 2 skipped) pass. All four exact-head
hosted checks pass at `f4759cf5a2bc82d3496e9bfb859817f3a7bf30c6`:
[push qualification](https://github.com/techrote/SDR8266/actions/runs/47105552611),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47105552703),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47105562332),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47105562235).
No actual seed draw, serial operation, flash, capture or RF operation occurred.
The method remains DRAFT: the physical controller and capture producer have
not qualified, and there is no independent physical-receipt replay, so the
method/toolchain are not frozen enough for a real seed draw. The new byte-only
finalizer validates a supplied evidence bundle but creates no physical
receipts, authenticates no capture, and does not authorize hardware. Physical
prepare/restore, capture, and independent physical-receipt replay require
separate review and a dedicated hardware adapter. The next implementation is
a separate fail-closed B-source/C-receiver prepare/restore adapter, with no TX
START in either path. A future Board-C/right
replication is a combined board-and-path comparison, not a pure receiver-board
effect. Preserve the registered **31 cm antenna-centre spacing / 29 cm PCB
edge gap**, cable route and load, report Board C separately, and keep both
E4/CF32 outcomes secondary to the existing gates.

### Board C v2 offline transaction and evidence-finalizer batch — 2026-12-03

The synthetic transaction model now binds a separately frozen plan to the
candidate receipt, regenerated 36-row schedule, registered generator and
analysis/source bytes, plan-pinned original/session images, and distinct board
port locators. It checks all three original states before simulated writes,
writes B then C, requires Board B's complete TX safe-off readback and zero
window, reverses known attempted writes on failure, fails closed on unknown
partial images, and permits retry of only boards still on session images.
Board A remains verify-only. These paths use marked fake devices and receipts;
there is no serial/esptool backend or TX START operation.

The pure offline finalizer checks an executable-shaped plan and 36 capture
records, strict JSON/UTC and relative paths, raw/sidecar/metadata/source-state/
binding hashes, fixed receiver settings, source controls, Board A idle status,
and exact original-image/all-radio-off restoration receipts. Its only positive
result is internally bound evidence readiness for a later offline replay. It
does not establish OS-CSPRNG origin, independently verify source-code hashes,
perform physical operations, authorize a run, or decode E4. Board A's legacy
INFO baud/format fields are optional where the firmware omits them; the host
query baud is recorded separately. Board C rawburst 0.1.5 continues to require
explicit 460800/8N1 INFO. A finite-float parser rejects exponent overflow.

The finalizer now rejects noncanonical or prefixed command traces, duplicate
response fields, unknown TX response fields, incomplete frame counters, and
firmware-reported lateness above 500 us. Its response allowlists match the
repository TX firmware response format and host completion predicate. The
focused finalizer suite passes 18 tests; the full local Python suite passes 717 tests
with two expected Windows symlink-privilege skips. Python compilation,
`git diff --check`, the independent Board-C plan oracle, and the offline
workbench check pass. All four exact-head hosted workflows passed: [push
qualification](https://github.com/techrote/SDR8266/actions/runs/47118568295),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47118568328),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47118580605),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47118580495).
The PR body now records this batch while preserving Draft/HOLD. The fresh
identity refresh above is the latest device record; no seed has been drawn and
no flash, capture or TX occurred in that code batch. A follow-on independent
byte-replay oracle and E4/CF32 innovation-specificity audit are recorded in
the current batch entry below; physical execution remains blocked until the
complete toolchain is independently reviewed and qualified.

Prior-art check: the separate [TX022 ceiling transfer report](https://github.com/techrote/SDR8266/blob/ad335cfc75a633c9e25490a42f52994df64807ee/research/tx022-geometry-transfer-results-20261203.md)
already tested Board A and Board C under the confirmed 31 cm antenna-centre /
29 cm PCB-gap layout, with Board B as the source and identical RAWBURST 0.1.9
receiver profiles. Its 24 captures passed the fixed RAW32 `q=0.16` source-state
gate for both receivers and all 12 matched condition classifications agreed.
This is not E4 evidence: it does not test expected-frame recovery or E4
profile-shape reproducibility. Keep the current C-only E4 replication as that
separate Board-C/right cross-session question; do not rerun TX022's q test.

## Continuation update — E4 prospective holdout frozen — 2026-12-03

This PR #22 increment remains offline; no device, serial, firmware or RF
operation occurred. The new [method](E4-PROSPECTIVE-HOLDOUT-METHOD.md),
deterministic [36-row plan](e4-prospective-holdout-plan.json), and frozen
[template artifact](e4-prospective-templates.json) make the next session
reproducible. The plan SHA-256 is
`b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`; the
template SHA-256 is
`2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`.
The schedule freezes seed 20261203, six blocks, six profile permutations,
three active-first and three off-first pairs for each profile, and an 8,000
assignment exact one-sided randomization test. Templates average the old three
active tails per profile; the exclusion ledger pins all 18 old raw/sidecar
records.

The new Node reader validates the schedule, hashes, roles, settings, TX INFO
state, and final restore/off declarations; it reports acquisition, source
state, exact-frame-plus-CRC, raw scalar, and profile-shape outcomes separately.
The independent Python fit/statistics oracle agrees on the frozen schedule and
templates. Its maximum template error is 1.11e-16. Synthetic future-capture
tests pass 3/3, including exact active recovery, off false-positive control,
the 8,000-assignment primary test, cross-language replay parity, and rejection
of an unsafe TX window. The separate prospective Node self-test passes 22/22,
in addition to 52/52 existing E4 checks. This is software qualification only;
the physical holdout is NOT-RUN and Windows/Linux Actions for this head are
pending.

For a future physical session, use the user's already-confirmed 31 cm antenna
centre spacing and 29 cm board edge gap; do not re-ask. Main-branch records
place Board A left / Board B middle / Board C right and record the ceiling,
rail and as-found cable routing. The last recorded all-off state is in the
main branch active continuation; this offline PR #22 turn did not recheck it.
Before acquisition, refresh identity/radio-off status, restore the exact
pinned RX/TX images on A/B, leave C idle/off, capture per-row TX INFO receipts,
and end with exact original-image readback plus all-board radio-off verification.

## Historical first preflight — 2026-12-03

This update supersedes the preceding port-availability statement. The user
reconnected all three ESP8266 boards. A read-only identity plus safe-off
preflight passed at `2026-12-03T05:49:42.140340Z` and was retained under
[`evidence/physical/receiver-inference-002/preflight-20261203T054941Z`](../../evidence/physical/receiver-inference-002/preflight-20261203T054941Z).
Board A is left / COM21, ESP8266EX 4 MiB RAWBURST 0.1.3, 80 MHz and 115200
baud; Board B is middle / COM12, ESP8266EX 4 MiB TX 0.1.18, 80 MHz and 115200
baud; Board C is right / COM24, ESP8266EX 4 MiB RAWBURST 0.1.5, 160 MHz and
460800 baud. All three reported radio off. Board B also reported gate off,
shutdown checks passed and TX-clock disable issued; firmware has no TX-clock
readback. COM28 was unmatched and unopened. The enumerated COM16/COM27
VID_303A/PID_1001 endpoints remain out of scope and untouched. No firmware was
flashed, no E4 capture was taken and no custom TX was started.

The stable USB-location hash fields were removed from the four fresh preflight
JSON receipts before publication. The adjacent redaction ledger preserves the
original and sanitized file hashes and the exact fields removed. The port
locators are retained only to document this enumeration; reidentify devices
on any later enumeration.

Physical setup is fixed as the user confirmed: antenna centers 31 cm apart,
PCB edges 29 cm apart, all three PCB antenna traces in the same direction,
boards taped face-down to the artexed gypsum-board ceiling, with the steel
curtain rail about 20 cm below. The user reports a high-current cable very
close and parallel to the antenna line, supplying a couple of amps; clearance,
parallel length and current spectrum were not measured. Keep that cable, load,
and nearby objects as found during this one-session run and record the visible
route without inventing a distance. It is a covariate; the planned comparison
does not isolate geometry or RF path.

Current frozen artifact identities:

- Plan SHA-256: `b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`.
- Templates SHA-256: `2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`.
- Schedule SHA-256: `1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9`.
- Replay source SHA-256: `834a2615f750dec4046ad23adb3e06a4d87c573e2558a70b78efe11a06f96913`.

Before physical capture, an adversarial synthetic counterexample amended the
primary gate (before any new holdout capture): PASS now requires positive
active and active-minus-off margins, with one-sided `p_active` and
`p_difference` both <= 0.05 on the same 720 assignments. The independent
counterexample rejects a false pass driven by source-off inversion or a weak
active margin. The synthetic strong-profile fixture remains software-only;
it yields active mean 0.609277, off mean -0.050416, difference 0.659694,
`p_active` 0.001389 and `p_difference` 0.001389. The independent Python oracle
and Node reader agree; no physical inference follows from those fixtures.

At this point in the work the receipt adapter had not yet been implemented.

## Historical continuation — adapter audit and device availability before replug — 2026-12-03

The E4 provisioning/restoration adapter now exists in
`python/sdr8266/e4_holdout_provision.py`. It binds pinned original and target
app images, verifies exact app readbacks, installs RX 0.1.10 only on A and TX
0.1.16 only on B, never flashes C, and can restore A/B. It creates the
plan-bound preflight/install/postrun receipts required by the capture
controller. The independent audit found two needed safeguards: runtime-loss
fallback must prove the expected installed image before recovery writes, and
failure text must not expose serial identifiers. Both fixes are now in place;
all 8 provisioning tests and the 63-test focused controller/TX suite pass.
The full repository suite passes 610 tests with one Windows symlink-privilege
skip. No device has been flashed or captured.

A follow-up read-only audit added two finalization checks: the offline
finalizer now requires Board C's exact rawburst 0.1.5 radio-off receipt during
runtime preflight, before and after every row, and at runtime postrun; it also
requires Board A/B postrun off evidence. Capture failure text now passes through
the same port/USB/serial-identifier redactor used by provisioning. The host
natural-stop wait uses 250 ms UART slack after the 1.4 s firmware gate, plus a
separate 100 ms final-read grace (1.75 s maximum from the received
`TX_STARTING` acknowledgment). A retained 504-byte stop line takes about 44 ms
at 115200 baud. Firmware teardown/log scheduling has no independent worst-case
measurement; this host wait does not calibrate RF duration or power.

Restoration runtime-loss fallback remains intentionally strict. If firmware
INFO is lost, it writes the pinned original only after the alias-specific
target app is read back exactly. A corrupted/partial target image fails closed;
the adapter will not infer Board A/B ownership from a COM locator and flash
size. Preserve that receipt and positively reidentify the physical board
before a manual recovery write.

The earlier 05:49 identity/off preflight is not current readiness. At
`2026-12-03T06:32Z`, a new read-only Windows serial-port enumeration showed
only COM16 and COM27, the excluded ESP32-S3 endpoints. Neither was opened.
COM21, COM12 and COM24 were absent. Positively identify all three ESP8266s and
verify radio-off again when they are available; COM values are transient
locators.

The latest read-only Windows enumeration at `2026-12-03T07:15:35Z` again
showed only COM16 and COM27, both excluded ESP32-S3 endpoints. Neither was
opened; no ESP8266 endpoint was present.

The physical layout is confirmed: **31 cm antenna-centre spacing and 29 cm
PCB edge gap**, all three antenna traces the same way, boards facing down on
the artexed gypsum ceiling, steel rail about 20 cm below. Keep the reported
nearby parallel high-current cable, its load and other surroundings unchanged;
clearance and parallel length remain unmeasured. This experiment is limited to
the recorded one-session setup and cannot isolate the RF path.

Frozen identities remain: plan `b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf`,
templates `2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778`,
schedule `1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9`,
and replay source `834a2615f750dec4046ad23adb3e06a4d87c573e2558a70b78efe11a06f96913`.

After fresh positive device identification, prepare in a new evidence
directory using
`python tools/sdr8266.py tx-e4-holdout-prepare --synthesis-root .
--receiver-port <A-port> --source-port <B-port> --idle-port <C-port>
--output-dir evidence/physical/receiver-inference-002/<session>/prepare
--cable-route "as photographed; nearby high-current cable close and parallel,
supplying a couple of amps; clearance and parallel length not measured"
--install-pinned-images`. Run the frozen 36 rows once, without retries or
replacement captures. Then restore and verify exact original A/B image hashes,
confirm C remains original and all three radios are off, finalize only a
complete capture, and run both pinned Node and independent Python replay.

At that historical point physical preparation was **BLOCKED / NOT-RUN** by the
missing ESP8266 endpoints. The subsequent completed run is recorded below.

## Historical checkpoint — E4 single-session holdout completed — 2026-12-03

This section preserves the physical-session handover as recorded at that
checkpoint. Its next-action queue is superseded by the active offline-only
continuation at the top of this file.

### Physical state and exact source

Fresh enumeration at `2026-12-03T07:26:31Z` showed CH340 endpoints COM12,
COM21 and COM24 and additional COM28; S3 endpoints COM16/COM27 were not
opened. Sequential INFO at `2026-12-03T07:32:25Z` positively mapped the
user's left-to-right board labels as follows:

| Alias | Position | Last locator | Pre-run firmware | Post-run state |
|---|---|---|---|---|
| Board A | left | COM21 | rawburst 0.1.3, 80 MHz, 115200 | original image restored/read back; radio off |
| Board B | middle | COM12 | TX 0.1.18, 80 MHz, 115200 | original image restored/read back; radio off |
| Board C | right | COM24 | rawburst 0.1.5, 160 MHz, 460800 | not flashed; original read back; radio off |

COM28 was unmatched and unopened. COM16/COM27 and all S3 endpoints remained
untouched. No Pico/hybrid operation occurred. Last verified post-run receipt
time is `2026-12-03T07:49:45Z`; it reports all radios off. Board B's firmware
reports TX-clock-disable issued but has no TX-clock readback. No independent RF
output instrument was used.

The capture session temporarily installed RX 0.1.10 on A and TX 0.1.16 on B.
The frozen 36 rows ran once with 18 active and 18 matched-off captures across
the three profiles. The original A/B application images were read back exactly
after restoration; C was never flashed. The physical geometry is the user's
confirmed **31 cm antenna-centre spacing** and **29 cm PCB edge gap**, traces
aligned, boards facing down on the artexed gypsum ceiling, steel rail about
20 cm below. The reported close parallel cable supplied about 2 A; clearance,
parallel length and current spectrum were not measured. No geometry/cable
effect is isolated.

### Result and evidence identities

- Final original manifest SHA-256:
  `e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5`.
- Derived replay manifest SHA-256:
  `ae70da3ee04090bfc233ecaf38fbd0da6efe91071392ea9e1ddb3cb333325ebf`.
- Restoration session receipt SHA-256:
  `9ac78965036460283c59a172bc7ff0b0ab3482e7dbec9cbf018dc85218a8f6c4`.
- Host source SHA-256 used for the physical run: `tools/sdr8266.py`
  `5da92a974f0c0b959c2ff460cea8be7c927fdc2f26d1af2206764dfabfd57fd2`,
  `python/sdr8266/txcontrol.py`
  `565f3ecb03224ad4e1fba5f5debfa72c73503ed1e16f71e063f5da497f86ec15`,
  `python/sdr8266/e4_holdout_provision.py`
  `5c7ae4067142ae8d5ccd78dc081373359dba44b348874c52299cd133d29d3e45`,
  and `python/sdr8266/receipt_redaction.py`
  `86e7daedceddac929103f5db1f01beab0f023da21c7ca2cbc03ef676cd8c5101`.
- Capture evidence:
  [`evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z`](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z).
- Both Node and independent Python readers passed through an invocation
  receipt. The pinned readers expected phase/alias duplicated in each
  source-state reference; the physical manifest instead stores them inside
  the referenced hash-bound receipt. The adapter verifies all 36 original
  receipts and adds only those two derived fields to a separate replay copy.
  The Python oracle consumed that adapted manifest; the invocation receipt
  binds both manifests, plans, templates, tools and reports. The original
  capture manifest was not changed.
- The post-hoc profile/block report is
  [`e4-holdout-descriptive-decomposition.json`](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json),
  SHA-256 `cb0ad096565d34a164f61b3f68fec77c0614225f08696e03d847787c0b3fd786`;
  its generator SHA-256 is `f0288c6c67e9fb45eb2006b21026ebf990aee19e2b81ce7c73264ab02ca73c7f`.
- The transient incomplete capture accumulator embeds a startup INFO
  transcript containing an unnecessary per-chip identifier. The original is
  retained locally and excluded from Git. Its byte-preserving redacted mirror
  and [redaction ledger](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.source-redaction.json)
  are committed; one `chip_id` value changed and every other byte stayed the
  same. The original hash is linked to the mirror, and offline replay reads
  finalized row evidence rather than the original accumulator.
- Acquisition integrity and source-state: **PASS**.
- Exact expected frame plus CRC: 9/18 active; 0/18 off.
- Profile-shape primary gate: **PASS in this single session**, narrowly;
  active-specificity p=0.0402778 and active-minus-off p=0.0472222 (720
  assignments).
- Post-hoc profile/block decomposition (no new p-values): exact active frame
  recovery was 3/6, 1/6, and 5/6 for profiles 0, 1, and 2. Active
  own-minus-best-wrong mean margins were +0.312, -0.321, and +0.090; all six
  profile-1 margins were negative. Exact active recoveries by block were
  1,1,1,1,3,2. Omitting block 5 or 6 makes the overall active-margin mean
  negative (-0.0398 or -0.0436). This is explicitly **POST_HOC_DESCRIPTIVE_ONLY**;
  it does not revise the narrow primary PASS. See the
  [hash-bound decomposition](../../evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-holdout-descriptive-decomposition.json)
  and its [tool](../../tools/e4_holdout_descriptive_decomposition.py).
- Source-state association: p=0.000125 (8,000 assignments). This does not
  establish frame recovery, calibrated power, sample rate, or generic I/Q.
- Local software after the decomposition addition: 623 unittest cases PASS
  with one Windows symlink-privilege skip; the six new decomposition tests
  pass, and the CLI regenerates the hash-bound report.
  Node prospective self-check 22/22; independent replay agrees within
  1.49e-8 scalar/fit and 2.22e-16 shape error. Hosted Windows/Linux CI is
  pending for this branch head.

### Next executable action at this historical checkpoint (superseded)

Implement a separately versioned role-aware E4 experiment path so receiver and
idle board aliases are explicit in plans, provision/restore receipts,
controller ports, replay validation and evidence. Then preregister a new
Board-C/right-side 36-row replication with Board B as source and Board A idle;
install RX 0.1.10 only on C, preserve the same profiles/settings and frozen
analysis gates, and restore B/C originals with all-board off verification.
Keep the result separate from this Board-A/left-side session. The comparison
tests the combined receiver-and-path condition, not a pure board effect.

## Current offline implementation and observation batch — 2026-12-03

The pure-byte [Board C v2 replay oracle](../../python/sdr8266/e4_board_c_v2_replay_oracle.py)
independently validates the executable-shaped plan, candidate schedule,
session/capture claims, 36-row evidence references, hashes, chronology,
metadata, source state and idle-radio checks. It recomputes the fixed
header-only fit, one expected-frame/CRC check per complete fit, and the
registered 720- and 8,000-assignment summaries. It does not import the
finalizer or trust `replay_ready`. The header-acceptance flag is reported but
does not gate a complete fit, as specified by the frozen method. Red-team
review found and fixed two acceptance gaps: noncanonical UTC strings and
missing template hash cross-binding. The
eight focused tests cover both, plus mutated raw bytes, rehashed metadata,
off-row TX activity, forged readiness and geometry. The positive fixture uses
synthetic evidence only; no physical Board C capture exists. The oracle cannot
authenticate hardware activity or seed origin, and fixed sample-rate metadata
is not sample-clock calibration.

The retrospective [E4/CF32 innovation audit](e4_iq_innovation_specificity.mjs)
and [independent Python replay](e4_iq_innovation_specificity_oracle.py) check
all 36 raw E4/CF32 streams, fixed stride-4 mapping, sidecars, metadata, source
states and scheduled pairs. Active zero-lag first-difference r mean/median is
`-0.024/+0.005`; off is `-0.203/-0.156`. Specificity score S is
`-0.033/+0.004` active and `-0.245/-0.188` off; mean paired active-minus-off
S is `+0.212` (median `+0.153`). The positive pair contrast comes mainly from
more-negative off scores, so it does not show positive exact-lag fast
co-variation in active captures. This remains
**RETROSPECTIVE_EXPLORATORY**; no p-values are computed. Differencing can erase
a smoothed response, and the paired estimator outputs share receiver
acquisition machinery. The [receipt](e4-iq-innovation-specificity-receipt.json)
SHA-256 is `7989f56633c799d64c09168c164304825ee3864a577bf5b07f468ed81ce67e93`.
Its known-delay control protects the positive-lag convention (`r(4)=0.997913`,
`r(0)=0.027700`); slow-envelope, aligned-fast, independent-stream controls
and Node/Python numeric parity pass.

Current local verification: the full suite passes 729 tests with two expected
Windows symlink-privilege skips; the combined new and existing E4/CF32 focused
set passes 19 tests. The receiver-inference workflow now includes both new
test suites and the innovation report artifact. The initial code head exposed
a Windows CRLF checkout mismatch for the two source-hashed scripts; explicit
LF attributes and an LF-only regression fixed it in commit
[`3fd59ff`](https://github.com/techrote/SDR8266/commit/3fd59ffb5bbf53fc82c6079520aad7d16ff7e2fc).
All four exact-head workflows now pass: [push qualification](https://github.com/techrote/SDR8266/actions/runs/47129327567),
[push receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129327509),
[PR receiver lab](https://github.com/techrote/SDR8266/actions/runs/47129348207),
and [PR qualification](https://github.com/techrote/SDR8266/actions/runs/47129347670).
The latest positively identified physical state remains the sanitized 12:57Z
receipt above; this code batch only enumerated port presence and opened no
serial port. No new seed draw, flash, capture or TX occurred. The geometry
remains **31 cm antenna-centre spacing / 29 cm PCB
edge gap**, with traces aligned. Next is the separately reviewed
physical prepare/restore/capture/receipt path for a Board-C/right-side
replication with Board B as source and A idle. That tests a combined
receiver-and-path condition, not a pure board effect. The draft pins TX 0.1.16
because the prior Board-A session used that exact source image; Board B's
current/restoration image is TX 0.1.18. Source review found the fixed ASK
profile table and start/stop semantics unchanged, but the binary hashes differ
and 0.1.18 adds another main-loop path. Do not substitute 0.1.18 without a
reviewed plan/hash revision. Keep the v1 A-receiver/C-idle path unchanged. Do
not draw a seed or execute the draft until the v2 toolchain is reviewed and
qualified.

## Read-only Board C v2 identity preflight — implemented, not executed — 2026-12-03

The separate [identity/status preflight](../../tools/e4_board_c_v2_identity.py)
and [implementation](../../python/sdr8266/e4_board_c_v2_identity.py) require
explicit Board A/B/C port locators, enumerate before serial I/O, qualify the
three selected VID/PID descriptors as CH340, and stop before opening any port
if a selection is missing, ambiguous, duplicated, or not CH340. On selected
ports only, it checks the pinned rawburst/TX firmware, ESP8266EX family, flash
size, CPU and baud profile, and all available radio-off/shutdown readbacks.
Its receipt uses an allowlist and accurately records that the PySerial/OS
enumeration backend may inspect metadata for unselected endpoints even though
application code does not access or persist USB serial numbers/full hardware
IDs. Receipt paths are exclusive-create and restricted to the physical
receiver-inference evidence tree. Failed opens are recorded as attempts; open
may automatically reset an ESP8266; interruption receives a terminal FAIL
receipt where storage permits, and serial streams close in a nested cleanup.

The focused fake-device suite passes **14/14**, Python compilation and CLI help
pass, and `git diff --check` passes. All identity tests use mocked descriptors
and serial devices. This implementation was not invoked against real ports:
no hardware was enumerated or opened, no reset/readback occurred, no seed was
drawn, and no capture/TX/flash operation occurred. A future operator command
requires a fresh positive map; COM locators remain transient. The checked
geometry remains **31 cm antenna-centre-to-centre and 29 cm PCB edge gap**.

The action proposed here—applying the unchanged one-symbol-history model to the
separate 36-capture holdout—is **COMPLETED AND SUPERSEDED** by the latest entry
at the end of this file. The frozen model was not retuned, no p-values or gate
were added, and no hardware was accessed.

## E4 one-symbol-history replay — completed — 2026-12-03

Method and exact-byte sources were frozen before model replay in commit
[`60c6be2`](https://github.com/techrote/SDR8266/commit/60c6be23fa5dcb5536f8c5b2a9b34f602447c962).
The pre-replay review confirmed unique source lists, matching hashes and model
specification, and that both runners validate the freeze before reading raw
captures. Five focused Python tests and six Node synthetic checks passed.

The model replay ran once against the lab repository root at `c4239af`; the
Node receipt contains all 18 per-record results and has SHA-256
`44cbc4c2d11f2ed5b434d37269251d84bde7dc3eea3287b5a2883859fb5e2604`.
Every raw-file hash/count and sidecar hash matched the tracked lab manifests.
The independent Python `numpy.linalg.lstsq` oracle matched 923 numeric fields;
maximum relative difference was `1.50e-10` (within the frozen tolerance).

Source-root audit correction: the archive and DSP-input manifests are tracked
in the lab repository (`aedcbc` and `a1f1f50` respectively), while the raw E4
records and sidecars are also present in the declared synthesis commit
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`. Direct Git-blob hashing checked
all 18 raw files and 18 sidecars against the frozen SHA-256 values and sample
lengths with zero mismatches. The Node run used the lab copies; this Git-tree
check establishes that the analyzed bytes are identical to the pinned
synthesis source. The source revision is therefore verified for these input
bytes. No waveforms were decoded during the Git-tree hash check.

| Model | Active mean / median G | Matched-off mean / median G | Paired active-minus-off mean / median | Active G greater in |
|---|---:|---:|---:|---:|
| Predecessor | `+0.00930 / +0.00181` | `-0.08201 / -0.03947` | `+0.09131 / +0.03963` | `5/9` |
| Successor | `-0.01798 / -0.00761` | `-0.16322 / -0.03961` | `+0.14525 / +0.03200` | `5/9` |

The active median gain is tiny for the predecessor model and negative for the
successor model. Both paired mean contrasts are largely driven by worse
source-off prediction; active gain beats off in only 5/9 pairs. The
predecessor contrast also changes sign by block (`+0.174`, `+0.230`,
`-0.129` for blocks 1–3), with 0/3 active gains greater than off in block 3.
This is **INCONCLUSIVE** for a repeatable sample-domain history effect and
does not identify RF memory, estimator memory, timing, aperture phase or
receiver state. No p-values or gates were used. Acquisition/content integrity
and archived source identity PASS; calibrated sample-rate/frequency scale
remains **NOT CALIBRATED**. No hardware or serial port was used.

The separately frozen 36-capture holdout replay is now complete; see the latest
continuation entry below. Its result is retrospective and inconclusive for
active-specific history. The established physical geometry remains **31 cm
antenna-centre to antenna-centre; 29 cm PCB edge gap**.

## E4 Board A holdout one-symbol-history replay — completed — 2026-12-03

This is **RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY**: the 36-row Board A
holdout and its frame/profile outcomes were already known. The unchanged static,
predecessor and successor one-symbol model reused the exact 61-period ±3%
uniform-index header fit from each baseline row. It scored predecessor symbols
`k=16..39` and successor symbols `k=16..38`; training remained `k=1..14`.
No fit changes, p-values, confidence intervals, significance tests or gate were
introduced.

| Model | Active mean / median G; positive | Matched-off mean / median G; positive | Paired active-minus-off mean / median | Active G > off |
|---|---:|---:|---:|---:|
| Predecessor | `+0.00607 / +0.00057; 12/18` | `-0.13488 / -0.05286; 2/18` | `+0.14094 / +0.09161` | `16/18` |
| Successor | `-0.02115 / +0.00687; 9/18` | `-0.13741 / -0.07486; 2/18` | `+0.11625 / +0.07690` | `14/18` |

The active predecessor gain is small and the successor mean is negative. The
large paired contrasts mostly reflect poor source-off predictions. Off rows
use the matched active row's profile frame only as a placebo label and retain
`expected_frame_hex: null`; best-header selection makes these rows a biased
comparison, not a calibrated null. Profile and block patterns vary. The result
is **INCONCLUSIVE** for active-specific history, and does not identify RF,
estimator-memory, timing, aperture or receiver-state mechanisms. It changes
neither baseline recovery (9/18 active, 0/18 off) nor any existing gate.

All 36 E4 files, capture sidecars, source states and bindings were verified via
the original physical manifest and invocation-pinned adapted manifest. The
existing uniform-index replay reproduces the archived baseline. The final
[Node result](e4-holdout-symbol-history-result.json) has SHA-256
`db01833795fb828c1538e93b131fd128a54effc70407cc175052e493c3c91d48`; the
independent [NumPy oracle](e4_holdout_symbol_history_oracle.py) matches 2,218
numeric fields (maximum absolute difference `0.328125` on raw SSE; maximum
relative difference `6.58e-10`, within `1e-6` absolute / `2e-8` relative).
The four focused tests pass, including byte-identical regeneration of the
adapted manifest and source-off placebo-label checks. The final
[method](E4-HOLDOUT-SYMBOL-HISTORY-METHOD.md) and
[freeze](e4-holdout-symbol-history-freeze.json) record the full analyzer import
closure and the fixed decisions.

The first Node/Python replay had matching numeric values but its integrated
test used a nonexistent `b01-p0-on` ID and raised `KeyError: b01-p0-on`. The
test now groups by pair ID and role. The preliminary freeze/result are retained
in `e4-holdout-symbol-history-freeze-prequalification.json` and
`e4-holdout-symbol-history-result-prequalification.json`; the final replay
reproduces the same row-level values. Before that first numerical run, two
checks also stopped early: the prior result's operations field is the explicit
string `NONE; no hardware, serial ports, capture, seed, or transmission used`,
not exactly `NONE`; and the baseline analyzer must receive its adapted manifest.
Passing the original manifest produced the exact error `source-state receipt
is repeated or recorded at the wrong phase for e4h-b01-p2-on`. Both were
resolved before the successful baseline recomputation and model analysis.

Exact-head hosted validation then caught two cross-platform pre-replay checks:
the Windows workbench self-check compared CRLF and LF text literally, and the
Linux holdout replay rejected the Windows-CRLF hashes of imported `core.mjs`
and `research_estimator_dsp.mjs` (`frozen input identities changed`). The
receipt-checked workbench checker is restored unchanged, and Git is instructed
to preserve it and its embedded workbench as raw LF bytes; the imported source
closure is pinned to LF. The final freeze was refreshed with only those
canonical source-byte identities and the replay was rerun. The independent
NumPy oracle again matches 2,218 fields, and all 36 row values plus all summary
and decomposition tables match the preserved preliminary report exactly. The
failed CI runs stopped before evaluating holdout model values. A clean Windows
checkout then revealed CRLF conversion in the hash-bound template and
historical model-result JSON; both are now pinned to LF and the final replay
was rerun. A separate clean Windows worktree with `core.autocrlf=true` passes
all frozen identity and embedded-workbench checks; its Node result SHA is
`db01833795fb828c1538e93b131fd128a54effc70407cc175052e493c3c91d48`, and
independent NumPy parity again covers 2,218 fields. No model/data decision
changed and no physical operation occurred.

No physical operation occurred in this batch. Geometry remains as recorded:
**31 cm antenna-centre-to-centre, 29 cm PCB edge gap**, with antenna traces
aligned. The next implementation batch is software-only qualification of the
Board C/right transaction, restoration and receipt path against synthetic
devices/evidence and the independent replay oracle. Reconcile the draft's TX
0.1.16 image with current TX 0.1.18 first. No serial/device execution, seed
draw, flashing, capture or transmission is part of that offline batch; the
planned receiver/source roles would test Board C plus the right-side path, not
a pure board effect.

## E4/CF32 order-specificity and v2 evidence gate — prior checkpoint, superseded below — 2026-12-03

The newest offline R&D batch froze a separate observation-domain question:
does the scheduled 24-bit tail order predict the samples better than the same
mark/space count under cyclic rotations? Per-row header fits and timing were
fixed to the exact existing holdout fits; there was no tail refit, timing
search, p-value, threshold, randomization or seed. E4 exact-order scores were
positive on 13/18 active rows (median `+0.169`, mean `-0.060`), while matched-
off placebo rows had 0/18 best rotations at zero and median score `-0.359`.
The paired active-minus-off median was `+0.501`, positive in 16/18 pairs. All
9 previously decoded active rows scored positive; the 9 rows that failed exact
decoding were mixed (4/9 positive, median `-0.089`). CF32 log-magnitude was
weak and inconsistent: only 1/18 active rows had best rotation zero; median
active exact-order score was `-0.636`. Its positive paired median was
outlier-driven.

This suggests some E4 captures retain bit-order structure, concentrated in
rows that already decode. It does not establish payload information in failed
captures. E4 and CF32 come from the same receiver/session, so this is not
independent receiver validation, E4 register interpretation, RF calibration,
or a generic demodulator. The frozen [method](E4-ORDER-SPECIFICITY-METHOD.md),
[Node assay](e4_order_specificity.mjs), independent
[Python oracle](e4_order_specificity_oracle.py),
[freeze](e4_order_specificity_freeze.json), and
[result](e4_order_specificity_result.json) bind the input bytes. Result SHA-256
is `0b6bf128caed2d4cfc9964095bdba821a50d781e0eea0404195ec2ffe8186917`; the
independent implementations matched 9,577 numeric fields (maximum relative
difference `4.86e-13`). Four focused tests pass. A one-symbol-shift synthetic
control has best rotation 1 and negative exact-order advantage; its structure
score is zero because unshifted order ties the median nonzero rotations.

The Board C v2 offline implementation now includes identity/state receipts,
journaled prepare/restore and physical-receipt replay, one-pass capture, and
the corrected review-source closure: actual physical replay, capture/state
code, runtime dependencies, focused tests, exact five app images and build
receipts. CI covers the new capture path. The finalizer and independent oracle
carry paired CF32 bytes/metadata through row-local references, exact schedule
binding, finite-value, metadata and four-to-one cadence checks. A failed row
retains its source-state receipt but is not counted complete.

At the end of this 2026-12-03 checkpoint, an independent audit found one
remaining physical gate: no production session builder or finalizer linkage
consumed the seed-bound prepare terminal, capture, restore terminal and both
journals as one chain. At that time the finalizer did not itself
replay/cross-bind prepare and restore. The new session-builder work is tracked
in the active entry at the top and is not yet physically qualified. No
production seed was drawn and no board, serial port, flash or RF was accessed
in this offline batch. The device state at that checkpoint was the 18:24Z
sanitized refresh. Geometry is fixed at **31 cm
antenna-centre-to-centre, 29 cm PCB gap, same antenna direction and boards
facing down**. The nearby power cable is reported close/parallel and supplying
a couple of amps; its clearance, parallel length and spectrum are unmeasured,
with no causal interpretation.

The 2026-12-03 next action was to implement finalization around a replayed
session bundle; that finalizer work is recorded below. The current
session-builder orchestration is a separate, still-unqualified gate.

## RECEIVER-INFERENCE-002 end-to-end session binding — locally qualified — 2026-12-03

The previous `replay_ready` path could accept a schema-shaped session with
self-asserted restoration/all-off booleans without replaying the prepare and
restore journals. That bypass is closed. The Board C v2 finalizer now requires
raw seed receipt bytes, the explicit A/B/C port map, both terminal receipts,
both journal files, and raw preflight/runtime/postrun state receipts. It
replays the exact four transaction files in a fresh temporary evidence root,
checks capture seed/port/prepare/preflight/runtime hashes, binds the restore
and state receipt hashes into `session.physical_evidence`, and requires the
chronology prepare < runtime state < capture < restore < postrun. The
reviewed-source inventory now includes the bundle validator; the independent
physical replay remains a separate output in the finalizer receipt.

Synthetic tests prove that the old session-shaped claim alone fails, and that
missing or altered restore evidence, a restore journal linked to another
prepare, stale capture/state hashes, wrong original-image identity, or an
early postrun readback cannot produce `replay_ready`. A complete synthetic
bundle passes. The finalizer, physical-replay, and inventory suites pass 24,
21, and 14 tests respectively. The full local Python suite passes **844 tests
with 3 expected platform-dependent skips**. Python compilation and
`git diff --check` pass. The exact E4/CF32 order-specificity replay and
independent Python oracle pass for all 36 rows/18 pairs and 9,577 numeric
fields (maximum relative difference `4.86e-13`). A clean `core.autocrlf=true`
checkout also preserves all assay hashes and passes the Node replay, Python
oracle, and four focused assay tests; freeze/result byte identities are
unchanged.

This is structural receipt validation only: the replay cannot prove OS CSPRNG
origin or independently authenticate serialized physical actions. No
production seed was drawn and no board/port was opened, flashed, captured, or
used for TX in this offline batch. The confirmed layout remains **31 cm
antenna-centre-to-centre, 29 cm PCB edge gap**, antenna traces aligned and all
boards facing down. The close parallel high-current cable remains an
unmeasured covariate. The candidate stays Draft/HOLD until exact-head hosted
checks pass; no physical run is admitted by this local qualification alone.

Next: push and qualify this exact code head on Windows/Linux CI. Before any
later physical batch, refresh device identities, produce a new reviewed-source
receipt against the now-complete inventory, draw and preserve a separate host
CSPRNG seed receipt, then execute only the pinned Board C/right combined
board-and-path replication with TX 0.1.16 for the session and Board B's
original TX 0.1.18 for restoration. Preserve the user's confirmed geometry;
do not rerun the already-settled RAWBURST q=0.16 classification sweep.

## RECEIVER-INFERENCE-002 Board B pre-write off gate — locally qualified — 2026-12-03

An independent physical-safety review found a narrow gap: Board B's initial
radio-off preflight happened before the remaining Board C checks, so the source
could be re-armed between preflight and a later Board B flash write. The live
prepare, restore and rollback paths now make a fresh INFO query immediately
before each Board B application-image write and require the exact admitted TX
profile plus all existing off predicates. If the source has been re-armed, the
adapter writes a bounded ESTOP attempt to the journal, requires ESTOP success,
and performs a fresh INFO/off readback before it records the pre-write proof.
That proof is durably journaled directly before the Board B write intent; the
independent physical replay rejects missing, misordered or mismatched proof.
Fake-device tests cover re-armed Board B in prepare and restore with successful
and failed ESTOP, and reject a write unless the off proof is adjacent to its
intent. The final serial check and flash operation are not atomic with respect
to an independent operator, and the journal cannot authenticate physical truth.

The focused live/replay/finalizer/freeze set passes **84 tests**. The complete
local suite passes **854 tests with 3 expected platform-dependent skips**;
Python compilation and staged/unstaged `git diff --check` pass. No hardware,
serial port, seed draw, flash, capture or RF operation occurred. Exact-head
hosted checks passed for implementation commit
`162acb43a025e5cb3cff79861325ff4a21935d05`: [qualification push run #630](https://github.com/techrote/SDR8266/actions/runs/47200947548),
[qualification PR run #631](https://github.com/techrote/SDR8266/actions/runs/47200961852),
[offline lab push run #73](https://github.com/techrote/SDR8266/actions/runs/47200947564),
and [offline lab PR run #74](https://github.com/techrote/SDR8266/actions/runs/47200961965)
all passed on their Windows/Linux jobs. PR #22 remains Draft/HOLD.

The next high-value physical question remains the frozen 36-capture Board
C/right replication with Board B as the source. A source review confirms E4
and CF32 are gathered and averaged by the same IQ_EST decimation loop, so
additional retrospective E4-versus-CF32 scores have less ability to explain
the cause than an independent receiver/session. The Board C experiment changes
board and station together and must be interpreted as a combined board-and-path
replication. Preserve the confirmed setup exactly: **31 cm antenna-centre to
antenna-centre, 29 cm PCB edge gap**, aligned antenna traces and boards facing
down. Treat the nearby steel rail and close parallel high-current cable as
unmeasured environmental covariates.

Before physical execution, create a fresh reviewed-source receipt and new
OS-CSPRNG seed receipt, refresh the three ESP8266 identities, and execute only
the pinned plan. Keep Board B TX 0.1.16 as the session source and restore its
original TX 0.1.18 image. Do not repeat the failed timing rescues or the
already-settled RAWBURST q=0.16 classification sweep.

## RECEIVER-INFERENCE-002 pinned firmware provenance and pre-seed source gate — 2026-12-03

The five firmware images admitted by the frozen Board C v2 plan have now been
rebuilt from their exact historical source commits in fresh temporary project
directories. All five clean builds reproduce the tracked image byte-for-byte,
and each ESP8266 image header/checksum passes. This establishes source-to-image
build parity for the pinned candidates; it does not establish which image is
currently on a physical device or measure RF output. Exact commits, source/tree
and PlatformIO config hashes, co-located old-receipt hashes, settings, output
hashes and execution environment are preserved in the
[machine receipt](../../evidence/build/pinned-firmware-provenance.json).

The qualification method is recorded in
[PINNED-FIRMWARE-PROVENANCE.md](PINNED-FIRMWARE-PROVENANCE.md). The historical
build receipts did not bind source commit or tree, so their original hashes
were insufficient by themselves. The new qualification verifies each
candidate commit/tree and source/config/receipt/image tuple, extracts the
commit with `git archive`, starts with an absent `.pio` project build
directory, runs the pinned PlatformIO environment, validates the image
checksum, then requires exact SHA-256 equality. The local run used PlatformIO
6.2.0, esptool 4.14.0, platform `espressif8266@4.2.1`, Arduino framework
3.30102.0 and Xtensa toolchain 2.100300.220621. It ran on Windows 11 / Python
3.13.16 with the existing package cache reused; each extracted source/build
workspace was fresh. The firmware workflow repeats the parity check in its
Ubuntu 24.04 / Python 3.12.10 environment and requires identity parity with the
committed machine receipt.

The firmware receipt generator now records the clean Git commit/tree, complete
tracked specimen input hashes, build command, and canonical Git-blob bytes;
it refuses to emit provenance when the worktree is dirty. This avoids
line-ending-dependent source hashes. The freezer now rehashes the complete
registered operational, firmware, build, and test inventory immediately
before requesting any seed bytes. An altered operational path or firmware
receipt therefore fails before consuming a seed. The candidate manifest and
machine receipt are both in that inventory.

The complete local suite passes **860 tests with 3 expected
platform-dependent skips**; after final inventory additions, the focused
freeze/receipt/provenance suite passes **23 tests**. Python compilation and
`git diff --check` pass. Exact-head hosted qualification for this batch remains
pending. No physical or serial activity, seed draw, flash, capture, or RF
occurred. The recorded layout remains **31 cm antenna-centre to antenna-centre
and 29 cm PCB edge gap**, aligned traces, boards facing down.

Next: push this exact implementation and require all hosted jobs, including
historical rebuild parity. If they pass, reidentify the three ESP8266s and
verify radio-off, produce a fresh reviewed-source receipt and separate host
CSPRNG seed receipt, then execute only the frozen Board C/right 36-capture
replication with Board B as source. Restore Board B to its exact original TX
0.1.18 image. Keep the geometry fixed; interpret the result as a combined
Board-C/right-station replication. PR #22 remains Draft/HOLD.
