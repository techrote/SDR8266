# Active continuation — ESP8266 raw-register acquisition

**Updated 2026-12-04 after physical batch completion.** The current batch
implemented and physically qualified a bounded receive-only capture that
retains the IQ_EST register words feeding each application IQ/E4 output. The
three-repeat application-transform conformance result is **PASS**. ROM
producer semantics, controlled-source association and calibrated physical
interpretation remain unresolved.

## Repository and integration state

- Worktree: `C:\cyd-diviner\SDR8266-rx-raw-register-replay-001`.
- Branch: `research/rx-raw-register-replay-001`, stacked on
  `research/iqest-register-model-001` at
  `36177c43196d0a21457512048abd310090e00d0b`.
- PR #30 is open Draft/HOLD and targets PR #29's branch. PR #29 and programme
  PR #21 also remain Draft/HOLD. Do not merge or enable auto-merge.
- Raw-register implementation head before the present evidence closeout is
  `c6182c7c534581724fcfc8031f3bd53171379122`. Its push, PR, and Windows/Ubuntu
  offline-lab workflows passed as runs `47360874544`, `47360887661`, and
  `47360888270`. The evidence/documentation closeout commit must receive fresh
  exact-head qualification before delivery is complete.

## Completed physical batch

The frozen method is in [`PLAN.md`](PLAN.md); the full result, artifacts and
claim limits are in [`RESULTS.md`](RESULTS.md). On 2026-12-04 15:28–15:33 UTC,
fresh INFO-only identity/off preflight passed on A/COM21, B/COM12 and C/COM24.
Only Board C was flashed. The exact `rxrawreg160` image passed full readback;
exactly three captures ran at channel 1, fixed RF0/VGA0 gain, centered PLL,
`k=11`, D=16 and 64 output records. All three captures and saved-wire replays
passed: 27/27 frames, 1,024 triplets / 12,288 bytes, zero CRC errors/gaps, and
exact I/Q, stride-four E4 and RX_BEGIN summary arithmetic. Each receiver
reported radio off before transfer. Board C was restored by exact 284,288-byte
readback of rawburst 0.1.5 / 160 MHz / 460800 baud. Final A/B/C INFO/off
identity passed. No controlled TX or ambient traffic decoding occurred.

Receipt set (all under `evidence/physical/receiver-inference-002/`):

- Passive map: `host-port-inventory-20261204T152713Z.json`.
- Identity/off preflight: `rawreg-preflight-20261204T152855Z.json`.
- Candidate flash/readback: `rawreg-flash-20261204T152913Z.json`.
- Repeats: `rawreg-capture-{1,2,3}-*.capture.json`, `.s26wire`, `.cf32`,
  `.e4u32`, adjacent metadata and `-independent-replay.json`.
- Restoration: `rawreg-restore-20261204T153142Z.json`.
- Final three-board status: `rawreg-final-identity-20261204T153248Z.json`.

The candidate image SHA-256 is
`0348628D4CCD377A9EAE1846A40E997671A89BFAA9D993ADBF12F22C13B29843`; the
restored image SHA-256 is
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. Last
observed devices: A rawburst 0.1.3 / 80 MHz / 115200 / off; B TX-fixed 0.1.18
/ 80 MHz / 115200 / off; C rawburst 0.1.5 / 160 MHz / 460800 / off. Board B
TX-clock readback remains unavailable. These are dated observations, not
permanent state guarantees.

## Scope and interpretation

- Use only the three positively identified ESP8266 boards. Current owner map:
  A/left/COM21, B/middle/COM12, C/right/COM24; locators must be reverified
  before later physical work.
- COM28 remains unmatched and unopened. COM16/COM27 and all other S3-class
  endpoints remain out of scope and unopened. Do not use the optional Pico /
  ESP8285 hybrid in this batch.
- Keep the fixed geometry at 31 cm antenna-centre spacing and 29 cm PCB edge
  gap; do not infer a geometry effect.
- Keep acquisition integrity, application arithmetic, source association,
  information recovery and calibrated physical interpretation as separate
  gates. This result passes only the first two for these three captures.
- Do not claim that raw E4 is power, that the IQ_EST words are ADC samples, or
  that any cadence is a calibrated RF sample rate. ROM implementation and
  declarations remain unavailable in the inspected local SDK/PHY archives.

## Next executable batch

Following the read-only ROM audit and raw-register result, the highest-value
next question is whether the captured register domain responds to a controlled
owned source. First inspect the exact bounded TX image/profile and existing
negative source-association results. Then implement an offline scorer with
synthetic positive, null, drift and wrong-order controls and freeze one
response metric before any new physical capture. If the metric survives that
gate, preregister randomized source-off/source-on/source-off blocks using
Board B as source, Board C as receiver, and Board A off. Separate TX start/stop
readback, RX integrity/replay and response analysis. The scorer must report a
code-domain association only; it cannot establish message recovery, ROM
semantics or RF calibration.
