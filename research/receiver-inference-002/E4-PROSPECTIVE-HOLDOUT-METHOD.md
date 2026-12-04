# E4 prospective profile-shape holdout — frozen offline method

**Status:** PREREGISTERED METHOD AND OFFLINE TOOLS; E4 HOLDOUT NOT RUN.
A separate status-only identity/radio-off preflight passed for A/B/C. No image
was installed, no E4 capture was taken, and no custom TX start occurred.

## Pre-capture amendment — 2026-12-03

An adversarial synthetic case showed that a significant active-minus-off
statistic could be driven entirely by an off-only template inversion while
active margins were zero, or only trivially positive. Before any holdout data
were collected, the primary gate was amended to test active profile specificity
separately as well as active-minus-off specificity. The frozen schedule and
capture assignments are unchanged. This is a method amendment based on a
software counterexample, not a result from physical data.

## Question

Does the E4 statistic preserve profile-specific payload-symbol shape in a new
owned ESP8266 session, after applying the same fixed header-only fit to active
and source-off captures? Report exact-frame recovery, raw scalar response, and
normalized profile-shape association as separate outcomes.

This is one-session source-state research. It does not identify an absolute
receiver transfer function, calibrated RF amplitude, sample cadence, or
generic complex-I/Q behavior. The historical ceiling geometry is recorded as
31 cm antenna-centre spacing and 29 cm PCB edge gap; that is fixed metadata,
not a causal geometry contrast. The operator reports a power cable runs very
close and parallel to the line of boards/antennas while supplying a couple of
amps; its exact clearance, parallel length and current spectrum are not
measured. Record that route as found, keep it fixed within a session, and treat
it as a possible coupling/noise covariate rather than attributing a result to
spacing.

## Fixed future-session protocol

- Session roles: Board A is the receiver, Board B is the source, and Board C
  remains idle with its radio off. Positively identify all three ESP8266EX
  boards and verify all radios off before setup.
- Use the admitted receiver image sdr8266-rx-iqest 0.1.10 on A and the
  admitted fixed-source image sdr8266-tx-fixed-2412 0.1.16 on B. Record exact
  running-image hashes and the exact original application-image hashes.
- Keep receiver channel 1, 4096 IQ_EST samples, decimation 16, window k=11,
  gain profile sp8esa-rf0-vga0 with RF/VGA 0/0 readback, PLL offset 0, and the
  1024-value E4 stream at stride 4. Do not change settings during the session.
- A source-active row sends exactly one profile frame in the authorized 2.4 GHz
  ISM band at 2412 MHz: one 40-bit fixed ASK frame lasting 1.2 seconds, APWR
  code 32, with the 1400 ms hard gate. Verify start, all 40 frame bits,
  completion, stop, and final source-off readback. A matched source-off row
  uses the same receiver prepare and capture path; the source must have a
  separately saved, hash-pinned TX INFO receipt proving radio off, zero TX
  window, gate off, and that a TX-clock disable call was issued. TX-clock
  readback is unavailable on this firmware and is not described as verified
  off. Never arm or start TX for an off row.
- Capture six blocks. Each block contains all three frame profiles in a
  randomized order, with one adjacent active/off pair per profile. For each
  profile, exactly three of six pairs are active-first and three are off-first.
  The deterministic schedule uses seed 20261203 and is frozen in
  e4-prospective-holdout-plan.json. All six profile permutations occur once.
- The schedule contains 18 pairs and 36 captures: six active and six off
  captures per profile. Make one attempt per row. Do not replace or retry a
  failed capture. Stop the session on a device-identity/profile mismatch,
  source-stop failure, source-off verification failure, incomplete or corrupt
  capture, or uncertainty about safe restoration.
- After capture, read back the original application images and verify all three
  radios off. Preserve preflight, per-capture source-state, and post-run
  receipts plus raw E4 files, `.e4u32.json` metadata, and capture sidecars. A
  separate hashed binding receipt for each row ties its scheduled ID, sequence,
  pair/profile/role, start/completion time, raw data, metadata, sidecar and
  source-state receipt together. The replay requires these identity, state, and
  restoration contents, verifies hashes and acquisition chronology, and checks
  that captures fall between preflight and post-run.
- Each manifest row records the planned capture ID, sequence, block, pair,
  profile, role, and active-first assignment. Save status immediately before
  and after every row; for active rows also preserve the source's pre-arm INFO,
  start, completion, stop and final INFO evidence. For off rows, prove no START
  occurred. Bind all row evidence by SHA-256 and record Board B as source.

The JSON schedule is a protocol artifact, not a device controller. It contains
no port names, serial numbers, or private backup data.

## Frozen old-session templates

Before any future capture, form one 24-value normalized template per profile
from the pointwise mean of all three active records for that profile in the
historical randomized-matrix group. The exact old raw and sidecar hashes are
listed in e4-prospective-templates.json. All 18 old matrix records, including
the nine source-off records, are in the exclusion ledger. A future raw or
sidecar hash that overlaps any of them is rejected.

For every historical and future record, run one pinned preambleReceiver fit
using the same options: 61 periods across plus/minus 3% of the reported
cadence, 60% central aperture, integer sample starts, and the known 16-bit
55 D3 header only. Use the fit once for all 40 symbols. Report header score,
errors, acceptance, start, period, threshold, and signed mark-minus-space
span. Header acceptance is reported but does not gate a complete fit. A
complete 40-symbol window and finite non-zero header span are required for
shape analysis. No expected payload, profile, CRC, role, or source label may
affect fitting.

Normalize only symbols 16 through 39 using that record's header-derived
threshold and signed mark-minus-space span. The old templates never include
holdout data and are never refit. Score each active and matched-off tail
against the frozen template for its assigned profile. Also report each active
against both wrong-profile templates. Do not search over tail offsets or refit
the profile templates.

## Predeclared outcomes

1. **Acquisition integrity:** PASS only when all 36 scheduled files and
   sidecars are present, unique, source-pinned, exactly 1024 E4 values, and
   non-overlapping with the old raw and sidecar hashes. Otherwise the replay
   stops without a complete result.
2. **Source state:** PASS only when each active sidecar proves the exact
   planned frame, successful start/completion/stop, and final source-off
   readback, and each off row has a separately hashed source INFO record
   proving radio/gate/clock off. Receiver settings, running firmware, board
   roles, preflight, final all-off, and original-image readback must also match.
3. **Exact-frame recovery:** for every record, decode the 40 header-aligned
   levels with the header-derived threshold and polarity, then report exact
   expected-frame and CRC counts separately for active and off rows. This is
   an independent recovery result; it is not inferred from a shape score.
4. **Raw scalar response:** report per-record and matched-pair raw E4 means and
   RMS values. These unsigned, derived-register values are uncalibrated.
5. **Primary profile-specific shape test:** for every record, calculate its
   correlations to all three frozen templates. For each pair and each profile
   order assigned to that block, calculate the active correct-template minus
   best-wrong-template margin and the corresponding source-off margin. The
   randomization statistic is the mean of active margin minus off margin over
   all 18 pairs. Also report the separate active and off mean margins. Enumerate
   the 720 assignments of the six distinct profile permutations to the six
   blocks. Use this same 720-assignment space for two one-sided exact
   probabilities, counting ties in each: `p_active` for the active mean margin
   and `p_difference` for the active-minus-off mean margin. PASS requires both
   observed means to be positive and both p-values to be <= 0.05. This is a
   conjunctive intersection-union gate; no Bonferroni adjustment is needed
   because both component conditions must pass. The p-values are dependent and
   neither alone is the primary PASS decision. This blocks source-off-only
   template inversions and weak positive active margins from passing. The
   randomization object reports `status=COMPUTED` when all assignments were
   evaluated; only the separate `shape_gate.status` is the scientific
   PASS/FAIL/BLOCKED outcome. A missing or invalid pair blocks this test.
6. **Secondary source-state association:** for each pair, calculate active
   minus source-off correlation to the pair's assigned template. Enumerate all
   8,000 allowed within-pair order assignments, independently choosing three
   active-first blocks among six for each profile. Report its exact one-sided
   p-value and mean difference separately; it tests an active/off association,
   not profile-specific information recovery.
7. **Other outcomes:** report exact-frame-plus-CRC recovery, raw scalar response,
   profile-wise margins, and all pair values independently. Do not tune a
   threshold from the holdout or promote a secondary result to the primary
   profile-specific claim.

The primary test is a randomized-order comparison within one session. Its
inference does not extend to another board, location, geometry, or session.
The per-profile templates are retrospective references; the six new blocks do
not provide six independent RF calibrations. Report all gates separately and
do not translate a PASS into absolute RF, regulatory, or sample-clock claims.

## Executable entry points

- Regenerate/verify the fixed plan:
  node research/receiver-inference-002/e4_prospective_holdout.mjs plan
  dist/e4-plan.json 20261203 --verify research/receiver-inference-002/e4-prospective-holdout-plan.json
- Recompute/verify the old reference templates:
  node research/receiver-inference-002/e4_prospective_holdout.mjs templates
  dist/e4-templates.json ../SDR8266 --verify research/receiver-inference-002/e4-prospective-templates.json
- Replay a future manifest after it is frozen and checked in:
  node research/receiver-inference-002/e4_prospective_holdout.mjs replay
  dist/e4-holdout.json research/receiver-inference-002/e4-prospective-holdout-plan.json
  evidence/physical/<session>/capture-manifest.json
  research/receiver-inference-002/e4-prospective-templates.json ../SDR8266
- Independently verify a future replay with the Python fit/statistics oracle:
  python tests/e4_prospective_replay_oracle.py ../SDR8266 . <plan.json>
  <capture-manifest.json> <templates.json> <replay.json>

## Capture controller and restoration

The controller does not flash or restore boards. Before a physical capture,
install the pinned RX 0.1.10 image on Board A and TX 0.1.16 image on Board B
using the existing authorized flash/readback procedure; leave Board C on its
original idle image. Build a session JSON only from actual receipts: it must
bind the plan SHA, fresh all-board identity/off preflight, verified target and
original-image hashes/readbacks, fixed setup geometry, and the as-found cable
route. The controller validates those receipts before opening any serial port
or issuing an active command. The reported nearby high-current cable is a
fixed covariate; its clearance and parallel length remain unmeasured.

For a completed preflight/session proof and a new empty evidence directory:

```powershell
python tools/sdr8266.py tx-e4-holdout `
  --synthesis-root <evidence-root> `
  --receiver-port <Board-A-port> --source-port <Board-B-port> `
  --idle-port <Board-C-port> --output-dir <new-empty-capture-dir> `
  --session <plan-bound-pre-capture-session.json> `
  --plan research/receiver-inference-002/e4-prospective-holdout-plan.json
```

`--dry-run` performs local plan/session-path validation and is tested to make
zero serial opens. The real command makes only the 36 planned captures. It
does not create install or restore receipts. A controller error, incomplete
capture, TX-stop uncertainty or failed safe-off check leaves the session
incomplete; do not resume or replace rows in that directory.

After all 36 rows, restore the exact original application images and verify
their readback and all-board radio-off state. Complete a session JSON with
actual postrun and restoration receipts, then run the offline finalizer:

```powershell
python tools/sdr8266.py tx-e4-holdout-finalize `
  --synthesis-root <evidence-root> `
  --capture-manifest <incomplete-capture-manifest.json> `
  --session <completed-plan-bound-session.json> `
  --output <new-final-capture-manifest.json> `
  --plan research/receiver-inference-002/e4-prospective-holdout-plan.json `
  --templates research/receiver-inference-002/e4-prospective-templates.json
```

The finalizer is offline, refuses to overwrite, and rejects missing or changed
preflight/install/postrun/restoration receipts. Only its finalized manifest is
eligible for the Node replay and independent Python replay oracle. Neither the
controller nor this method provides RF power or sample-rate calibration.

The replay is deliberately not runnable to a physical result until a new
36-capture manifest and its source-state receipts exist. The status-only
preflight is not a receiver measurement or part of the holdout sample.
