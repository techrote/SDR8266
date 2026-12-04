# E4 Board-C/right-side replication — DRAFT method

**Status: DRAFT, NOT EXECUTABLE; physical execution NOT-RUN.** The offline v2
path now includes the plan-bound prepare/restore adapter and journals, finite
capture controller, physical-receipt replay, CF32-aware finalizer, independent
sample replay, and a session builder that snapshots and hashes its exact
inputs before finalization. The builder does not access devices, draw a seed,
or transmit. It cannot authenticate physical actions or independently prove
the host CSPRNG origin. At the last qualified PR #28 head the Board C v2
regression family passed 231 tests with two skipped, including archive
extraction and independent replay. The freeze-admission correction committed
at `c42c959e9e20637f0fb1da3a38d6348b5035d9e5` passes 234 Board C tests with
two skipped, including 21/21 freeze tests; its
exact-head hosted qualification remains pending. Python compilation, draft-plan
JSON parsing, and `git diff --check` pass. Commit
`5706c926adbb8afcdb4aa9d5c9472335acd526e4` records the qualified offline
session builder in Draft/HOLD [PR #28](https://github.com/techrote/SDR8266/pull/28),
based on the PR #21 checkpoint. A production freeze attempt was generated at
that exact head, but the resulting executable plan copied draft-only prose
that still said source review and seed generation were pending. Independent
review therefore marked it **NOT ADMITTED FOR PHYSICAL EXECUTION**. Preserve
its hashes and seed receipt as a superseded attempt; do not edit or use that
plan. The freeze implementation now derives completed freeze gates and open
operation-time gates separately when it creates an executable plan. This
source correction requires new exact-head hosted qualification and a new
independent source review before a replacement production seed may be drawn.
No physical prepare/capture/restore or TX has been run. The companion
[draft plan](e4-board-c-replication-draft-plan.json) remains explicitly
`DRAFT_NOT_EXECUTABLE` and must never be passed to hardware tooling.

## Question and scope

Does the frozen E4 profile-shape result repeat when the receiver is Board C at
the right-hand station, with Board B still the source? Report exact-frame
recovery, scalar response, profile-specific shape, and source-state association
as separate gates.

The first 36-row Board-A/left session passed the primary shape gate narrowly:
9/18 active rows and 0/18 off controls recovered the expected frame plus CRC;
active-specificity p=0.04028 and active-minus-off p=0.04722 across 720
assignments. Its source-state association was p=0.000125 over 8,000
assignments. These results motivate an independent session; they do not supply
calibration or establish generic I/Q demodulation.

The new comparison changes receiver identity and side together. Board C/right
versus Board A/left is therefore a **combined board-and-path replication**,
not an isolated receiver-board effect or a left/right path effect. Do not pool
the two sessions to rescue a failed Board-C gate.

The fixed room layout is the operator-confirmed **31 cm antenna-centre
spacing** and **29 cm PCB edge gap**, with all three PCB antenna traces in the
same direction and all boards facing down on the artexed gypsum ceiling. The
steel curtain rail is about 20 cm below. The close, parallel high-current
cable supplies about 2 A; its clearance, parallel length, and current spectrum
are unmeasured. Keep the cable, load, boards, and surrounding objects as found
and record them as covariates. At session start, record the load's observable
operating state and note any observed load switching during each block. If its
state is not observable, record `unknown`; do not change the load or add
instrumentation for this draft. Do not attribute a result to geometry or cable
coupling.

## Explicit role map and firmware

| Board alias | Station | Role | Original app | Session app |
|---|---|---|---|---|
| Board A | left | idle, radio off | rawburst 0.1.3, 80 MHz, 115200 baud | same original app; no write |
| Board B | middle | source | fixed TX 0.1.18, 80 MHz, 115200 baud | fixed TX 0.1.16, 80 MHz, 115200 baud |
| Board C | right | receiver | rawburst 0.1.5, 160 MHz, 460800 baud | RX IQ_EST 0.1.10, 80 MHz, 115200 baud |

The TX split is intentional and exact: Board B's original/restoration image is
TX 0.1.18 (`b09cf8…f93a2c`); the session image is TX 0.1.16
(`5ec14e…c69b34`) to match the preceding Board A session. Source review found
that 0.1.18 preserves the fixed ASK profile table but adds other TX paths and
loop work. The images and timing context are not equivalent. Keep the pinned
0.1.16 session image and 0.1.18 restoration image unless a separately
reviewed, hash-bound plan explicitly changes the source profile.

The draft plan binds the observed original-app and session-app SHA-256
identities. A role-aware implementation must verify each board's live INFO,
chip, baud profile, radio-off state, and exact original app readback before any
write. It may install the RX image only on C and the TX image only on B. A must
remain on its original idle image. Port locators are supplied by the operator
after enumeration and are never evidence of board identity.

Baud changes are role-specific. Board C's original rawburst image is queried at
460800 baud, then the installed RX 0.1.10 image is queried/captured at 115200
baud; after restoration, its original rawburst image is queried again at
460800. Board A remains rawburst 0.1.3 at 115200 throughout. Board B stays at
115200. The draft plan pins each phase's firmware, CPU clock, serial baud and
application-image SHA so a port alias alone cannot authorize a write.

## Fixed acquisition and controls

- Capture exactly six blocks, each containing all three profiles in one
  randomized order. Use one adjacent active/off pair per profile per block.
  Every distinct order of profiles 0, 1, and 2 occurs once across the six
  blocks. For each profile, exactly three pairs are active-first and three
  off-first.
- The checked-in seed `20261204` is a deterministic fixture for reproducing
  this non-executable draft schedule; it is not a random draw. Before any
  physical provisioning or capture, freeze and host-qualify the method,
  analysis and toolchain, then request exactly four raw bytes per draw from the
  host OS CSPRNG. Interpret each as an unsigned big-endian `uint32`; retain the
  raw bytes, record and reject every zero value (XorShift32's zero state is
  absorbing), and accept the first nonzero value in `1..2^32-1`. Do not
  modulo-reduce the seed or redraw to seek a preferred schedule. Only then
  generate and review a new executable plan. A separate pre-capture receipt
  must bind every raw draw and the accepted seed to the draw tool, UTC time,
  host/runtime, frozen method/analysis hash, generator version/source hash,
  template hash, schedule hash and full plan-file hash. Independent replay can
  verify the receipt's hash links and deterministic schedule but cannot prove
  that the recorded bytes actually came from an OS CSPRNG. If provenance is
  absent, report assignment enumeration only as a conditional/model-based
  fraction, not an exact design-based p-value. The deterministic seed in this
  checked-in draft is a fixture only. A separate production seed was drawn for
  the superseded executable-plan attempt described above; that plan is not
  admitted for physical execution. The draft contains 18 matched pairs and 36 rows: six active
  and six off rows per profile. Make one attempt
  per row; no retries, replacements, or result-dependent schedule changes.
- Keep receiver settings fixed: channel 1, 4096 IQ_EST samples, decimation 16,
  window k=11, sp8esa-rf0-vga0 with RF/VGA 0/0 readback, PLL offset 0, and
  E4 1024 values at stride 4.
- Each active row sends one existing fixed ASK profile frame at 2412 MHz in
  the authorized 2.4 GHz ISM band: 33.3333 bit/s, mark/space 32/63, tone code
  0, 1.2 s frame, APWR 32 and firmware hard gate 1400 ms. Require explicit
  operator arming, checked start, all 40 bits, completion, explicit stop, and
  final source-off readback. The firmware reports a TX-clock-disable command
  but has no TX-clock readback; record that limitation without calling the
  clock independently verified off.
- Off rows use the same receiver preparation/capture path. They must never
  arm or start TX. Save a separate, hash-bound Board B TX INFO source-state
  receipt showing radio off, zero TX window, gate off, and clock-disable
  command issued.
- Before and after every row, verify the selected receiver and idle board are
  radio off when not actively capturing, and record Board B status. On active
  rows retain pre-arm, start, completion, stop, and final INFO evidence. Each
  capture binding covers its ID, sequence, pair/profile/role, times, raw E4,
  sidecar, metadata, and source-state receipt.

## Stop and restoration gates

The v2 adapter performs a fresh Board B INFO/profile/off check immediately
before each Board B application-image write in prepare, restore and rollback.
If the exact admitted TX source is active, it sends only bounded ESTOP and
requires a new verified off readback before proceeding. The durable pre-write
proof must directly precede the write intent, and independent receipt replay
enforces that order. This closes the preflight-to-write gap in the software
sequence; it does not make the final INFO check and flash write atomic against
an independent operator.

Stop the entire run on a board/profile/baud/image mismatch, duplicated or
ambiguous role-to-port map, failed source stop or off check, missing source
state, incomplete/corrupt capture, unexpected TX command on an off row, or any
uncertainty about recovery. Do not continue with later rows and do not repair
the schedule in place.

After capture, restore Board B's original TX 0.1.18 app and Board C's original
rawburst 0.1.5 app. Board A should still have its untouched rawburst 0.1.3
app. Read back and hash-check all three original app images and positively
verify every radio off. Do not finalize or analyze a physical result unless
the plan-bound post-run receipt proves these conditions and brackets all
capture times. Preserve raw E4 data, metadata, sidecars, per-row source states,
the original finalized manifest, and the distinct derived replay manifest.

## Frozen references and analysis

Reuse the existing old-session reference templates without refitting:
[e4-prospective-templates.json](e4-prospective-templates.json), SHA-256
2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778. The
template corpus contains only the nine earlier active matrix records, and its
exclusion ledger covers all 18 old matrix records. Also exclude the first
Board-A physical session and its derived copies by raw, metadata, and sidecar
hash. Do not reuse capture IDs across sessions.

Use the same header-only fitting and scoring contract as the first session:
one fit per record, 61 cadence candidates across ±3%, 60% central aperture,
integer starts, known 16-bit 55 D3 header only; apply the fit to all 40
symbols. Normalize payload symbols 16–39 only from that record's header
threshold and signed mark-minus-space span. Neither profile, source role,
expected payload, CRC, nor outcome may affect fit selection. Do not search
tail offsets or refit templates. The exact receiver options are
aperture=0.6, minimumScore=0.65, clockRange=0.03, and clockSteps=61.

Report these independently:

1. **Integrity:** all 36 scheduled identities, hashes, counts, sidecars,
   bindings, role fields, row order, capture chronology, and the all-original /
   all-off restoration receipt pass.
2. **Source state:** active TX evidence matches the scheduled profile and
   proves successful start/completion/stop/final radio-off; off rows prove no
   START and have their own Board B radio-off receipts.
3. **Exact information recovery:** expected-frame and CRC results for active
   and off captures, overall and by profile × block. This is not inferred
   from any scalar or shape score.
4. **Scalar response:** raw E4 mean/RMS per record and matched pair, with no
   RF-power or gain-calibration claim.
5. **Primary profile-shape gate:** calculate each record's correlations to all
   three frozen templates. Per pair, compute active and off correct-template
   minus best-wrong-template margins. Enumerate the same **720** assignments
   of six distinct profile orders to six blocks and report exact one-sided
   p_active and p_difference, counting ties. PASS requires positive active
   mean margin and positive active-minus-off mean margin, with both p-values
   <=0.05. Keep the same conjunctive gate unchanged.
6. **Secondary source-state association:** per pair, compute active minus off
   correlation to the assigned template; enumerate the same **8,000** allowed
   within-pair order assignments (20 choices per profile across three
   profiles). Report its one-sided p-value and statistic separately. This
   does not substitute for frame recovery or the primary gate.
7. **Secondary profile × block table:** for every profile/block cell, report
   active exact-frame-plus-CRC as 0/1 and the active correct-minus-best-wrong
   margin. Also show profile totals and per-profile margin direction. This is
   descriptive and does not change the primary test.
8. **Secondary leave-one-block-out sensitivity:** recompute the descriptive
   active-specificity mean using the 15 active rows left after dropping each
   block in turn. Report every value and sign. This exposes block sensitivity;
   it is not another primary test and cannot alter the preregistered decision.
9. **Secondary aligned E4/CF32 energy association:** use exactly the E4 metadata
   mapping `E4[n]` to `CF32[4n]` and compute
   `Pearson r(log1p(E4[n]), log1p(|CF32[4n]|^2))` over 1,024 values per row.
   Report every capture and matched-pair Fisher-z(active minus off), plus the
   overall, profile and block summaries. Enumerate the same 8,000 balanced
   within-profile active-first assignments, one-sided with ties counted within
   `1e-12`. Design-based inference requires the recorded pre-capture seed
   provenance above; otherwise the assignment fraction is conditional/model-
   based. Do no lag, timing or feature search. The Board A result is
   `EXPLORATORY_POSTHOC`; for Board C this is a predeclared secondary
   estimator-output association only and does not alter any other gate.
10. **Secondary fixed-lag specificity diagnostic:** for each record, compute
    `Pearson r(log1p(E4[n]), log1p(|CF32[4n+δ]|^2))` at the fixed IQ-output
    offsets `δ = [0, 1, 2, 3, 4, 16, 64, 256]`. Use every in-range pair with
    count `floor((4095−δ)/4)+1`; discard overflow pairs and never wrap. Report
    all capture values, matched-pair Fisher-z(active minus off) differences,
    valid counts, and descriptive profile/block summaries at every offset.
    Compute no p-values and select no offset. This fixed-offset diagnostic is
    **RETROSPECTIVE_DESCRIPTIVE_ONLY** for the existing Board A records and a
    non-gating future Board C outcome. Neighboring offsets are dependent and
    may share slow-envelope or acquisition-state variation; the result cannot
    identify direct estimator coupling or E4 physical semantics and cannot
    change a primary gate.

Use these fixed descriptive layouts in the eventual v2 report. A cell contains
active exact-frame-plus-CRC (0/1) followed by the active
correct-minus-best-wrong margin; it does not represent a significance test.

| Profile | Block 1 | Block 2 | Block 3 | Block 4 | Block 5 | Block 6 | Exact active frames |
|---|---|---|---|---|---|---|---|
| 0 | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | …/6 |
| 1 | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | …/6 |
| 2 | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | 0/1; margin=… | …/6 |

| Omitted block | Active-specificity mean on 15 retained active rows | Sign |
|---|---:|---|
| 1 | … | positive / zero / negative |
| 2 | … | positive / zero / negative |
| 3 | … | positive / zero / negative |
| 4 | … | positive / zero / negative |
| 5 | … | positive / zero / negative |
| 6 | … | positive / zero / negative |

The Board-A session motivates the last two reports: active exact recovery was
3/6, 1/6, and 5/6 for profiles 0, 1, and 2; profile 1's active shape margin
was negative in all six pairs; blocks 5 and 6 account for five of nine exact
active recoveries; omitting either block makes the aggregate active-specificity
mean negative. These are exploratory observations. They do not justify a new
profile-specific threshold, removal of rows, a changed primary gate, or pooling
the sessions.

## Readiness gates before a physical run

**Status update — 2026-12-04:** the v2 implementation includes role-pinned
identity/state receipts, OS-CSPRNG seed-freeze machinery, journaled
prepare/restore, one-pass finite capture, physical-receipt replay, a
CF32-aware finalizer, an independent replay oracle, and a session builder. The
builder snapshots the plan, manifest, templates, seed/state receipts,
terminals, journals, and capture-file bytes; the finalizer and independent
replay consume those same snapshots. It writes an overwrite-protected archive
with input and output hashes only after both validations pass. This is an
offline evidence-processing guarantee, not proof that the captured physical
events occurred.

The implementation and method remain frozen only as a **draft**. A production
seed was drawn for the superseded executable-plan attempt described at the
top of this document; its plan is not admitted because it copied stale
draft-only enforcement prose. No Board C v2 physical operation has occurred.
The corrected freezer and draft identities require new exact-head hosted
qualification and independent source review before drawing a replacement
production seed. The checked-in plan must remain `DRAFT_NOT_EXECUTABLE`.

Before physical execution: (1) finish focused local and exact-head hosted
qualification without claiming an incomplete full-suite run; (2) independently
review and record the exact source inventory, firmware images and build
receipts; (3) after that method/source freeze, draw a replacement host
OS-CSPRNG seed, preserve every raw draw and regenerate the executable plan;
(4) independently re-enumerate and identify A/B/C, confirm exact original
images, roles, baud and radio-off state; and (5) run the single frozen 36-row
protocol with no retries, restore A/B/C to their exact original images, verify
source and receiver off states, and finish the archive finalizer and independent
replay. Stop on any identity, image, capture, schedule, stop or restoration
mismatch. The source is Board B with TX 0.1.16 and its restoration image is TX
0.1.18; Board C uses RX IQ_EST 0.1.10 and restores rawburst 0.1.5; Board A
remains idle on rawburst 0.1.3.

The existing v1 controller and readers hardcode A as receiver and C as idle;
the v2 path is separate and leaves those historical records unchanged. Fixed
scientific thresholds, the 60% primary aperture, 40%/80% diagnostics, 61
header-only timing candidates, 720 profile assignments, and the 36-row
schedule are unchanged. The comparison remains a combined receiver-and-station
replication. The campaign's ESP8266 authorization does not make this draft plan
executable by itself.
