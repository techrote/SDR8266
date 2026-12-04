# IQ_EST bounded-source association — frozen method, revision 5

**Status:** preregistered revision 5; physical execution not yet run.
**Plan:** [`plan.json`](plan.json), SHA-256 `D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
The initial pre-execution plan is preserved byte-for-byte as
[`plan-initial-v1.json`](plan-initial-v1.json), SHA-256
`B81D60AFCAAB901CCC04DF70F9155D049BBC3E6C370AC1B9847EBF91AF8FA590`;
revision 2 is preserved byte-for-byte as
[`plan-revision-2-before-wire-timing-gates.json`](plan-revision-2-before-wire-timing-gates.json),
SHA-256 `EBFAB2371D9B36FC664A71645687CA29E0574BD2DD78578D545BC2EBCF95A549`.
Revision 3 is preserved byte-for-byte at [`plan-revision-3-before-command-accept-timing.json`](plan-revision-3-before-command-accept-timing.json), SHA-256 `495E85C4E3543C8998A37D3EFECB98619F17AB0B3FEB90311C40B48C0B0F0BF6`. Revision 4 adds receiver-side command-accept timing and replaces an invalid host stop-read ordering check before any physical source-on data.

Revision 4 is preserved byte-for-byte at [`plan-revision-4-before-transfer-deadline.json`](plan-revision-4-before-transfer-deadline.json), SHA-256 `E5396611F5FDDB746D57428FE39053D8EFE382E8A4A9521966C15E4A225A8971`. A pre-execution wire-rate audit found its 1.0 s capture-return limit impossible: the fixed 115200-baud profile sends at least 12,864 payload bytes, requiring 1.117 s of 8N1 payload time before frame or text overhead. Revision 5 sets a 2.0 s bounded transfer-return limit; it does not change acquisition-overlap gates or the scientific threshold.

## Question and claim boundary

With Board C running the 160 MHz raw-register receiver candidate, does the
fixed Board B ASK frame produce a repeatable increase in the mean squared
signed IQ_EST output-code magnitude during the source-on receiver capture,
above same-block off/off drift and source-off center-slot shams?

A passing result supports only a **frame-level source-associated estimator-code
response at this fixed receiver station**. The setup does not separate radiative
coupling from conducted/common-ground coupling. It does not establish payload
recovery, the ROM IQ_EST producer's physical meaning, ADC interpretation,
sample rate, PLL frequency scale, calibrated RF amplitude/output, EIRP, spectral
mask, or regulatory compliance. TX firmware status and peer-receiver response
are not independent RF measurements.

## Specimens and fixed station

- Board A is left and idle; Board B is middle and the bounded source; Board C
  is right and the receiver. Positively identify each selected port before
  opening it. COM locators are not identities.
- The user-confirmed ceiling fixture has 31 cm adjacent antenna-centre spacing,
  29 cm PCB-edge gap, aligned antenna traces and boards facing down. It is
  artexed gypsum board with a steel curtain rail about 20 cm below. A nearby
  parallel current-carrying cable remains an unmeasured environmental
  covariate. No result is attributed to any one geometric/material factor.
- Do not open COM16, COM27 or any S3-class endpoint. Do not use the optional
  Pico/ESP8285 specimen.

## Pinned configurations

- **Board A:** rawburst 0.1.3, 80 MHz, 115200 baud, radio off.
- **Board B before source install:** TX fixed 0.1.18, 80 MHz, 115200 baud,
  safe-off and gate-off.
- **Board B during the run:** TX fixed 0.1.19, 80 MHz, fixed profile 0, frame
  `55d301a5f5`, 40 symbols × 30 ms (1.2 s), channel 1 / requested 2412 MHz,
  PLL offset 0, APWR code 32, ASK mark/space codes 32/63 and gate held on.
  The firmware enforces a 1.4 s hard deadline. Requested/settings values and
  internal gate readbacks are not calibrated RF output.
- **Board C during the run:** `rxrawreg160timing` 0.2.1-rawreg, 160 MHz and
  115200 baud; channel 1, 64 outputs, `k=11`, D=16, fixed RF0/VGA0 gain, PLL
  offset 0. This captures 1,024 IQ_EST calls into 64 three-word raw-register
  records and reports CCOUNT at accepted command and first IQ result. The
  candidate image is 294,128 bytes, SHA-256
  `6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624`.
- Rawburst 0.1.5 is the exact Board C restore image (284,288 bytes), SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- TX 0.1.18 is the exact Board B restore image (289,728 bytes), SHA-256
  `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`.
- TX 0.1.19 candidate is 289,824 bytes, SHA-256
  `D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`.

Every capture retains raw-register wire, decoded IQ output, capture-time
application replay, independent saved-wire replay, full capture receipt and
per-row Board B telemetry. The 64-output cap and transfer integrity establish
counts, checksums and the implemented transform only; the nominal RF/sample
clock scales remain uncalibrated.

## Randomized active and sham controls

The plan contains 24 blocks in a fixed shuffled order: 12 active `off / on /
off` blocks and 12 sham `off / source-off-sham / off` blocks. Each block's
three 64-output captures use the same Board C settings. The exact order and all
72 capture IDs are frozen in `plan.json`; do not redraw, reorder, replace or
retry a failed row.

For every capture, the host freshly reads Board B INFO and `TX GATE?` before
the receiver request. An active middle slot explicitly arms and starts profile
0 after Board C is prepared, then requires a live pre-capture `TG 1 1` response
whose ASK code matches the reported frame symbol. The host records monotonic
nanosecond endpoints at the start acknowledgment, active gate-query start and
response, RX CAPTURE write completion, RX_BEGIN receipt, capture return, and
natural-stop response read. The finalizer recomputes source/query/request/RX_BEGIN
intervals. The natural-stop response read occurs after capture in this runner;
its read time is recorded for diagnostics and is never used to infer sample
ordering.

The TG-reported whole-frame bound is `remaining_us + (39 - symbol_index) *
30,000`. The firmware handles serial commands before its symbol-update call,
so the reported index can lag the current symbol by one at a boundary. The
conservative bound subtracts one full 30 ms symbol, the full measured gate
query RTT, and the 500 µs firmware update allowance; it must still be at least
600 ms. Gate-query RTT and response-to-CAPTURE-write delay must each be no more
than 100 ms. The request endpoint is recorded immediately after the complete
serial write. Host receipt of `RX_BEGIN_RAWREG` must occur within 200 ms of that
write. The firmware prints the header after finite acquisition and radio
shutdown, so that receipt bounds acquisition completion. The 600 ms lower
bound minus the 100 ms gate-response-to-write allowance and 200 ms
write-to-header allowance leaves at least 300 ms under the source/receiver
firmware timing model.

The new receiver profile records its CCOUNT at valid command acceptance and
the first IQ_EST output. The saved-wire verifier independently checks both
header values against IQ record zero, recomputes the modular uint32 delta, and
requires a positive unambiguous delay no greater than 10 ms at 160 MHz. It then
derives all 63 modular uint32 intervals across the 64 IQ_EST outputs; each must
be positive and less than 2^31, and their span must be no more than 100 ms.
Every value must match the capture/control receipts. The three prior
source-off raw-register captures measured 54.58665–54.610175 ms across this
span, so 100 ms is a predeclared 1.8× allowance over that narrow baseline.
These are CPU-local application timing checks, not a calibrated RF sample
clock or aperture timestamp. The capture function must return within 2.0 s of
the source start acknowledgment. This is a bounded serial-transfer/operation
limit: the fixed 115200-baud capture contains at least 12,864 payload bytes,
so payload serialization alone takes about 1.117 s at 8N1, before 27 frame
headers/CRCs and the begin/end text records. It contributes nothing to the
source/acquisition overlap claim. Capture return is not compared with the
post-capture stop-line read time. A source-off sham issues no ARM or START
command.

Board A remains idle and radio-off throughout. Before and after each row,
Board B and Board C must be positively off; each block also checks Board A.

## Fixed analysis and decision rule

For each 64-result CF32 payload, reverse the exact `i16 / 32768` output
normalization and require every I/Q component to encode one exact signed
int16 code. Compute

`P = mean(I[j]^2 + Q[j]^2)`, `j = 0..63`,

in uncalibrated estimator-code-squared units. For each active block:

- `D = P_on - (P_off-before + P_off-after) / 2`
- `G = abs(P_off-after - P_off-before)`

For each sham block:

- `D_sham = P_sham-center - (P_off-before + P_off-after) / 2`

The scientific gate **PASS** requires at least 10 of 12 active `D > 0` and
`median(D) >= 3 × max(median(G), median(abs(D_sham)), 1 code²)`. No p-value is
computed. The threshold and rules are frozen before physical data.

Three gates remain separate:

1. **Acquisition integrity:** all 72 captures have exact role/image binding,
   expected counts, raw-register integrity and matching capture-time and
   independent replay. The finalizer independently derives command-accept-to-
   first-IQ CCOUNT timing and the complete 63-interval span from the hashed raw
   wire, matching the timed header and capture/control receipts.
2. **Source-state integrity:** all 72 rows recompute from fresh Board B
   pre/post INFO and gate telemetry, exact arm/start acknowledgment, ASK-code
   versus reported symbol, expected natural stop and the frozen slot/order.
   Active timing must pass the frozen 600/100/200 ms gates and 10 ms receiver
   CCOUNT-start gate. Natural-stop response read time is not timing evidence.
3. **Scientific response:** apply the fixed `D`, `G`, sham and threshold rule
   only after gates 1–2 pass and the session confirms all three boards off.

Any failed/missing operational evidence yields **INCONCLUSIVE / NOT-RUN** for
the scientific gate. A valid complete dataset that misses the fixed threshold
is **FAIL**. Preserve all outputs and do not tune the rule after observing data.

## Host source and qualification gate

The session runner now requires the tracked
[`host-source-freeze.json`](host-source-freeze.json). Create that receipt only
after the TX 0.1.19 build receipt has source provenance and the exact pinned
TX image hash still matches. The freezer requires a clean committed checkout,
then records Git blob IDs and SHA-256/byte counts for the frozen R5 plan and
method, all `tools/` and `python/sdr8266/` sources, RX/TX firmware/configuration,
the pinned candidate images and source-bound build receipts, both exact
restoration images and their legacy build receipts, selected qualification
tests, workflow, dependencies and `.gitattributes`. The .18 TX and .15 RX
restoration images are bound to exact hashes and historical clean-rebuild
parity receipts; their legacy receipts do not record source inputs and remain
explicitly **not source-bound**. The restore images are not substituted for
the candidate-build source-provenance gate.

```powershell
python tools/freeze_iqest_source_association_host.py --create
```

Commit the resulting receipt, push the branch, and wait for every required
workflow to pass on the resulting exact head. Confirm those hosted results
separately and record the full passing head SHA. The source-freeze tool does not
query GitHub: the operator supplies that SHA, and the R5 command checks that it
equals the local current `HEAD`. Before opening a serial port, the command also
checks the freeze, source ancestry, all frozen working-tree bytes, the plan,
images and build receipts. It permits untracked paths only below the two ESP8266
physical-evidence directories; any tracked modification or untracked path
elsewhere blocks capture. The session copies and hashes the freeze, and the
offline finalizer verifies that copy and its pre-serial PASS record.

Both operational CLIs run the source-freeze verifier before importing the
session coordinator or scorer. They then load a tiny cache helper directly from
its source and use a fresh empty CPython bytecode-cache namespace for project
imports. This prevents an ignored, stale `__pycache__` file from substituting
for the source bytes just checked. The freeze receipt itself is pinned to LF in
`.gitattributes`; the recorded working-tree hashes are specific to the checkout
that generated the freeze, so recreate and requalify the freeze if moving the
operation to a different checkout or OS.

```powershell
python tools/run_iqest_source_association.py --port-a <A> --port-b <B> --port-c <C> `
  --preflight <fresh-candidate-preflight.json> `
  --tx-flash-receipt <Board-B-TX-0.1.19-readback.json> `
  --rx-flash-receipt <Board-C-rawreg-0.2.1-readback.json> `
  --source-freeze research/iqest-source-association-001/host-source-freeze.json `
  --qualified-head <operator-confirmed-passing-head-SHA> `
  --output-dir evidence/physical/iqest-source-association-001/<new-session>
```

The 2026-12-04 TX 0.1.19 legacy build receipt is not source-bound yet. It must
be regenerated from a clean source commit and confirmed byte-identical to the
pinned `D71C33AE...AAD101` image before source-freeze generation. A hosted
workflow pass is a commit qualification gate; it does not establish physical
execution, safe RF output, or calibrated measurements.

## Abort, recovery and restoration

- Stop after the first missing, malformed, identity-failed, integrity-failed,
  source-state-failed or replay-failed row. Preserve completed and partial
  artifacts and do not proceed to later rows.
- If active start or acknowledgment is ambiguous, assume TX may be active and
  issue one `TX ESTOP`, then require stop response plus fresh INFO/off and
  `TX GATE?` off. Do not flush the TX input after START; preserve any natural
  stop line already queued. The host runner has a single-ESTOP guard and an
  explicit Ctrl+C cleanup path while the source serial handle is still open.
- On receiver error or interruption, send `RX DISARM` and verify fresh
  Board C INFO/off. End the source, receiver and idle-board states off.
- Before installing the Board C candidate, create a ROM identity receipt from
  the fresh A/B/C baseline. The preparation tool rechecks the selected CH340
  and live Board C rawburst 0.1.5/off status before issuing `chip_id`, and
  stores only the normalized chip-ID hash. If the candidate cannot boot or
  pass its runtime preflight, use the matching ROM recovery tool to restore
  the exact rawburst 0.1.5 image; it rechecks that ROM identity, verifies the
  complete flash readback, and requires final Board C radio-off status. The
  recovery command is:

  ```powershell
  python tools/recover_iqest_raw_candidate_rom.py --port <C> --identity-preflight <fresh .13/.18/.15 baseline.json> --rom-identity <Board C ROM identity.json> --output evidence/physical/receiver-inference-002/<new-rom-recovery>.json
  ```

  Prepare the ROM identity with:

  ```powershell
  python tools/prepare_iqest_raw_candidate_rom_identity.py --port <C> --identity-preflight <fresh .13/.18/.15 baseline.json> --output evidence/physical/receiver-inference-002/<new-rom-identity>.json
  ```

  The prepared identity may be older when recovery is needed; recovery checks
  that the baseline was fresh when identity was prepared, rejects a future
  identity timestamp, verifies the unchanged source receipt hashes, and
  re-probes the selected port's ROM chip-ID hash before writing. Preparation
  timestamps retain microsecond precision for strict baseline ordering.
- Restore Board B TX 0.1.18 and Board C rawburst 0.1.5 with exact full-image
  readback. Restore Board B first; then save a fresh candidate-role A/B/C
  radio-off preflight (A=.13, B=.18 with gate off, C=.2.1) and pass it to
  `restore_iqest_raw_candidate.py --candidate-role-preflight` before the Board C
  restore write. Leave Board A rawburst 0.1.3 unchanged. Run a separate fresh
  final A/B/C preflight after both restoration readbacks and require radio-off
  on all three.
- If the Board B write is interrupted or fails before app status is verified,
  use the pinned ROM recovery action in
  `tools/flash_iqest_source_association_tx.py` with that flash receipt. If a
  fully verified TX .19 install later stops answering, the same recovery path
  also accepts its PASS receipt, but only with the exact .19 image readback,
  postflash safe-off status and gate-off telemetry recorded. Recovery probes
  the ESP8266 ROM chip ID, matches its one-way SHA-256 to the pre-write
  identity, writes the exact .18 image and verifies full readback and safe-off
  status. Do not unplug/reassign ports during recovery; re-enumerate and
  positively identify if a cable or host connection changes.

\n
