# BANK32 readback-verified gain-step method — 2026-12-02

## Research question

Under one fixed Board B source and fixed Board A receiver placement, do three
readback-verified relative PBUS receiver profiles produce RAW32 lane codes
outside the signed-9 interval, and does any such change remain attributable to
the bounded source under the existing fixed code-domain association score?

The starting evidence is the 122-record endpoint corpus: all decoded lanes
were within [-256, 255] under the pinned upstream signed-10 decoder
convention. The completed A/C long-code pilot then found Board A at 4/4 active
scores and Board C at 0/4, with all controls below the unchanged 0.80 gate.
Neither result varies receiver gain. The interpretation and limitations of
the signed-10 convention are in the
[word-representation audit](raw32-word-representation-audit-20261202.md);
the pilot result is in the
[long-code design and result record](raw32-longcode-pilot-design-20261202.md).

## Frozen design

Board A is the sole receiver. Board B supplies the existing fixed long-code
profile. Board C receives status-only identification and remains unflashed.
Receiver channel 1, CPU clock 80 MHz, UART 115200 baud, source/receiver
placement, source waveform, receiver offset zero, and all other firmware
settings stay fixed. The source and receiver locations must be measured and
recorded before freezing the physical plan; no distances or orientations are
inferred from old capture records.

The complete schedule has 36 banks: four seeded randomized blocks, each
containing the nine combinations of gain 0/1/2 and source-off, ARM-only, and
bounded-active. Each gain-condition cell therefore has four captures. Every
bank reinitializes the receiver at an explicit gain index and uses the existing
32 × 64 RAW32 layout at 100 ms row spacing. Rows 0–30 are scored. Row 31 is
retained but excluded from both fixed analyses.

The candidate gain settings are relative profile indices, not calibrated
gain units. The isolated target writes and verifies:

| Profile | PBUS bank 3/address 1 | PBUS bank 3/address 2 |
| --- | ---: | ---: |
| 0 | 0 | 6 |
| 1 | 0 | 14 |
| 2 | 0 | 22 |

All profiles also require PBUS bank 2/address 1 = 454 and the expected capture
layout readback. These values are grounded in pinned SDK disassembly and the
read-only upstream implementation match; they do not establish a dB scale or
monotonic RF response. The candidate source and profile checks are in
[the isolated target](../specimens/rawburst019gainstep/src/main.cpp) and
[its builder](../tools/build_rawburst_gain_bank.py).

## Fixed analysis gates

For each of the 31 scored rows, the payload contributes 64 words and two
10-bit lane codes per word: 3,968 lane codes per bank. A lane code is outside
the signed-9 interval exactly when bit 9 differs from bit 8. Counts are
reported per capture and per gain-condition cell. There is no adaptive row
selection, threshold tuning, or alignment search.

A gain 1 or 2 has the local candidate pattern when:

1. At least two of its four bounded-active captures contain an outside code.
2. All eight source-off/ARM-only controls at that gain contain zero outside
   codes.
3. Every capture in the 12-bank gain-0 baseline (active and both controls)
   contains zero outside codes.
Those local counts are descriptive until the global gates also pass:

4. All 24 source-off/ARM-only controls across gains 0–2 contain zero outside
   codes.
5. All 36 acquisition-integrity and source-event eligibility records pass.

Only then does the overall fixed endpoint screen receive PASS and list the
candidate gain as qualifying. That list also requires all 36 integrity and
source-event eligibility records to pass; incomplete or failed records leave
the scientific disposition INCONCLUSIVE.

The fourth condition is the preregistered global control requirement. The
per-candidate matched-control and gain-0 baseline counts remain visible as
separate diagnostics.

Source association is a separate gate. The existing fixed zero-lag Pearson
score uses the 31 row-q values and the unchanged long-code pattern. At a given
gain it requires all four active captures at |r| ≥ 0.80 and all eight
source-off/ARM-only controls at |r| < 0.80. This threshold passed synthetic
method qualification only; it is not a physical false-alarm calibration. A
controlled-source expansion requires both the endpoint and source-association
gates at the same gain, global control cleanliness, and all capture/source
eligibility gates.

## Source bounds and stop rules

The source has 12 scheduled bounded-active events, each at most 3,100 ms, for
a 37,200 ms aggregate commanded-duration cap. Every source event requires the
explicit host/operator token, matching ARM and START acknowledgments, source
completion/stop checks, and the fixed runner timing gate. ARM-only prepares the
PHY but does not issue START. Tone-gate readback and clock-disable commands do
not prove RF-zero; no independent RF power or gate-time measurement is made.

Stop on the first identity mismatch, profile/readback mismatch, capture
integrity failure, source-event failure, timeout, or safe-off failure. Do not
retry or resume. If either target flash is attempted, restore Board A's exact
RAWBURST 0.1.3 application image and Board B's exact TX 0.1.18 application
image, then verify the exact image hashes and software-reported radio-off on
A/B/C. Board C is never flashed. This is application-image restoration, not a
full-flash restore.

## Interpretation

The target build passes static memory-map and image checks. Source inspection
shows radio-off startup, a profile-0 default, no transmit path, and explicit
gain selection only through INIT. The image is 292,224 bytes with SHA-256
34E9A48AF9775C2921A40073F4C7BE5E847E55C0EE2AB10B5565B231741E24F6. No target
execution or physical selector smoke has occurred.

No qualifying endpoint expansion is INCONCLUSIVE between sign extension,
clamping, and other transformations. An endpoint-only expansion rejects
invariant signed-9 support under the tested settings, but does not prove a
controlled source response. A same-gain source-association pass strengthens
controlled attribution but does not establish ADC provenance, analog
clipping/saturation, calibrated gain, RF level, sensitivity, or RF sample
rate. Host command timing and request-to-DONE cadence are not a shared RF
sample clock.

## Fixed-layout record

The preregistration accepts a structured JSON record through `--layout-json`;
the old free-text `--layout-description` option is not accepted. The record is
copied into the immutable plan as `fixed_layout`, and both the live runner and
the independent campaign verifier validate its schema and measurements.

The record must contain:

- `schema`: `sdr8266-raw32-fixed-layout/1`.
- `height_reference`: the shared vertical datum for both board heights.
- `source` and `receiver`: fixed aliases B and A, respectively; each gives the
  measured antenna reference point, height in metres, and orientation.
- `separation`: a positive measured distance in metres, measurement method,
  exact `from_reference_point` and `to_reference_point` strings matching the
  source and receiver records, and bearing degrees in `[0, 360)`.
- `bearing_convention`: one of `clockwise_from_true_north_receiver_to_source`,
  `clockwise_from_magnetic_north_receiver_to_source`, or
  `clockwise_from_local_axis_receiver_to_source`. The last option requires a
  top-level `bearing_zero_axis` description; the field must be JSON `null` for
  either north-based convention. All bearings run clockwise from the stated
  zero toward Board B, measured from Board A.
- `cable_routing`: separate descriptions for the source and receiver cables.
- `nearby_conductors`: an explicit inventory. Use `{"none_observed": true,
  "items": []}` only when no nearby conductive objects were observed. If any
  were observed, use `none_observed: false` and provide one or more objects with
  a description and location relative to the layout.
- `placement_procedure` and `fixation_method`: how the reference points are
  placed at the measured geometry and what keeps the boards from moving.

All descriptive fields must be concrete, at least eight characters long, and
must not contain `unknown`, `TBD`, `TODO`, `N/A`, `not measured`, or
`not recorded`. Measurements must be finite JSON numbers rather than strings;
heights may be zero or greater. The record is rejected if fields are omitted,
extra, internally inconsistent, or use a placeholder. These checks make the
plan reproducible; they do not certify measurement accuracy or environmental
RF isolation.

The CLI form is:

```powershell
python tools/preregister_raw32_gain_step.py `
  --output <empty-run-directory>/preregistration.json `
  --preflight <fresh-preflight>/collection.json `
  --layout-json <measured-fixed-layout.json>
```

## Execution preconditions and artifacts

The 2026-12-02 12:39:37 UTC status-only
[A/B/C preflight](../evidence/physical/raw32-gain-step-20261202/preflight-reconnect-20261202T123927Z/collection.json)
matched Board A to RAWBURST 0.1.3, Board B to stopped TX 0.1.18, and Board C
to RAWBURST 0.1.5, all centered/radio-off. It is retained as a reconnect
snapshot and is not fresh enough for a later plan. Refresh after exact-head CI
and within 30 minutes of freezing.

Before that preflight, measure and complete the fixed-layout JSON record above.
Use actual source/receiver reference points and a single height datum, record
the chosen bearing convention, describe both cable paths and nearby conductors,
and state the placement and fixation procedure. Preserve the record in the
frozen plan so this receiver-only comparison can be reproduced. If the physical
layout cannot be established, continue software and saved-data work without
claiming a completed physical batch.

The preregistration, one-shot runner, raw payload capture bridge, analyzer, and
verifier are linked from the
[active continuation record](active-continuation-20261130.md). The historical
BANK32-0.1.2 source/configuration remains pinned; the gain target has its own
source tree and build environment. The first candidate commit changed the
historical source closure and failed exact-head host checks. Commit `d767328`
restores the baseline and isolates the target. Focused and full local suites
and the static target build pass. All eight exact-head push/PR workflows
(16 jobs) passed on `d67f3dc`; the initial CI failure remains recorded in the
roadmap and must not be replaced by the later pass. Never replace the
historical synthetic receipt.
