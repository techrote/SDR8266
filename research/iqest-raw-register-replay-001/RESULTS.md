# IQ_EST raw-register replay — implementation results

**Status: PASS for the frozen three-capture application-transform conformance
experiment.** Exact-head hosted qualification passed before hardware access;
the candidate was flashed to Board C with full readback, all three finite
captures and independent replays passed, Board C was restored with exact
readback, and the final three-board identity/off receipt passed. This does not
resolve IQ_EST ROM semantics or the physical interpretation of its registers.

## Question and claim boundary

This batch asks whether the receive application outputs exactly follow the
independent integer transform of the three uint32 words sampled on each
IQ_EST call: I/Q sum registers `0x600005DC` / `0x600005E0` and E4 register
`0x600005E4`. Historical captures contain only processed records and could
not answer this question. The PASS establishes application-level arithmetic
conformance for the captured raw words under the frozen settings. It does not
establish ROM producer semantics, ADC sample meaning, calibrated RF units,
source attribution, or sample/PLL calibration.

## Implementation and target evidence

- `specimens/rx/src/rawreg_main.cpp` implements opt-in `RX CAPTURE_RAWREG` in
  isolated receive-only `0.2.0-rawreg` profiles. It retains 12-byte raw
  triplets, emits the ordinary I/Q/E4 outputs, and shuts the receiver down
  before the binary serial transfer.
- The candidate checks 12 KiB runtime free heap in host INFO admission, in
  firmware before enabling RX, and again immediately before acquisition.
- The initial 12,288-byte raw buffer did not link alongside the ordinary
  4,096-output arrays. The exact linker diagnostic placed `.bss` end at
  `0x3FFFD608`, 0x1608 bytes beyond ESP8266 DRAM. The diagnostic profiles cap
  unrelated output/moment arrays at 64 records.
- Fresh local builds of `rx`, `rx160`, `rxrawreg`, and `rxrawreg160` all pass.
  Both raw-register map gates pass; the aligned 12,288-byte buffer resides in
  BSS, with 34,616 bytes static headroom at 80 MHz and 34,552 bytes at 160 MHz.
  This is linked-layout evidence, not a live heap measurement. The clean
  `b1214de` 160 MHz candidate image is 293,888 bytes, SHA-256
  `0348628D4CCD377A9EAE1846A40E997671A89BFAA9D993ADBF12F22C13B29843`; its
  source-bound build receipt is
  `evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json`. The 80 MHz image
  is 293,872 bytes, SHA-256
  `2CABCCC60DC2C1E62AD5874D75723E89D6B0B6E1064AAD7F55DC81375BE27330`.
- The exact local restoration profile, rawburst 0.1.5 / 160 MHz / 460800 baud,
  rebuilds to 284,288 bytes and SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`, matching
  the committed restoration build receipt. `esptool` 4.14.0 validates both
  image headers/checksums.
- Candidate hashes recorded before the heap-before-PREPARE firmware guard are
  superseded by the clean committed builds above.

## Host and hosted verification

- Raw-register build/model/map/replay suite: **15/15 PASS**.
- RX-wire suite: **25/25 PASS**, including a complete integrity-valid
  scientific mismatch preserved as durable `FAIL` and independently replayed,
  plus partial transport attempt retention.
- Candidate flash/preflight suite: **3/3 PASS**, including stale preflight,
  exact source/image binding and persisted readback mismatch.
- Executable restoration suite: **8/8 PASS**, covering exact full-readback
  plus radio-off status, recovery after failed or incomplete candidate flash,
  wrong-port and contradictory PASS-receipt rejection, inconclusive restore
  readback mismatch, and actionable redacted esptool diagnostics.
- Historical source-bound E4 register-decimation tests: **4/4 PASS** with
  `main.cpp` restored byte-for-byte.
- Full repository unittest discovery: **909 tests, 3 skipped, PASS** in
  1,036.947 seconds. The skips are privilege-dependent Windows symlink cases
  (WinError 1314); no executed test failed.
- Exact-head hosted qualification passed on code head
  `c6182c7c534581724fcfc8031f3bd53171379122`: push run
  [47360874544](https://github.com/techrote/SDR8266/actions/runs/47360874544),
  PR run
  [47360887661](https://github.com/techrote/SDR8266/actions/runs/47360887661),
  and Windows/Ubuntu offline-lab run
  [47360888270](https://github.com/techrote/SDR8266/actions/runs/47360888270)
  all completed successfully. These exact-head checks ran before the
  evidence/documentation closeout commit; that later commit requires its own
  exact-head checks.

Independent protocol/method reviews identified loss of mismatch evidence,
missing candidate identity/readback binding, a one-output decoder edge case,
and an underspecified restoration receipt path. The implementation now records
complete mismatch `FAIL`, binds live INFO to full candidate readback and a
source-bound build receipt, rejects one-output requests before arm, and uses
`tools/restore_iqest_raw_candidate.py` for exact restoration plus status
evidence. The frozen plan's example capture-receipt suffix was corrected after
the physical run to match the executable's actual `*.capture.json` output.
The first repeat's PowerShell wrapper stopped after the completed capture
because it checked the wrong filename and therefore did not start replay in
that shell invocation. The receipt and wire were present, were independently
replayed in a follow-up command, and passed; no capture was retried or changed.
The registered gates and data were unchanged.

## Frozen physical batch — 2026-12-04 15:28–15:33 UTC

The source-off, three-repeat protocol in [`PLAN.md`](PLAN.md) was run on Board
C/right. The current identity/off preflight passed at
[`rawreg-preflight-20261204T152855Z.json`](../../evidence/physical/receiver-inference-002/rawreg-preflight-20261204T152855Z.json):
A/COM21 was rawburst 0.1.3 at 80 MHz, B/COM12 was TX-fixed 0.1.18 at 80 MHz,
and C/COM24 was rawburst 0.1.5 at 160 MHz; all identified as ESP8266EX / 4 MiB
and reported radio off. COM28 stayed unmatched/unopened; COM16/27 remained
outside scope and unopened. No controlled source, TX command, RF measurement,
seed draw, or ambient traffic decoding occurred.

The `rxrawreg160` candidate passed full flash write verification and exact
293,888-byte readback at
[`rawreg-flash-20261204T152913Z.json`](../../evidence/physical/receiver-inference-002/rawreg-flash-20261204T152913Z.json):
readback SHA-256 matched the pinned image at
`0348628D4CCD377A9EAE1846A40E997671A89BFAA9D993ADBF12F22C13B29843`.
All captures used channel 1, `sp8esa-rf0-vga0`, centered PLL, `k=11`, D=16,
and 64 outputs (1,024 raw register triplets). Each returned 27 valid frames,
12,288 raw-register bytes, no CRC errors or sequence gaps, an acknowledged
radio-off state before serial transfer, and exact capture-time and independent
wire replay agreement:

| Repeat | Capture, saved wire and independent replay | Raw E4 mean (uncalibrated code) | Wire SHA-256 |
|---|---|---:|---|
| 1 | [capture](../../evidence/physical/receiver-inference-002/rawreg-capture-1-20261204T153036Z.capture.json), [wire](../../evidence/physical/receiver-inference-002/rawreg-capture-1-20261204T153036Z.s26wire), [replay](../../evidence/physical/receiver-inference-002/rawreg-capture-1-20261204T153036Z-independent-replay.json) | 406,057 | `39354f1bc37d5d5dcd11056a355f6bf4bde2633ae8c3bec8c6316f312cfe5e7f` |
| 2 | [capture](../../evidence/physical/receiver-inference-002/rawreg-capture-2-20261204T153115Z.capture.json), [wire](../../evidence/physical/receiver-inference-002/rawreg-capture-2-20261204T153115Z.s26wire), [replay](../../evidence/physical/receiver-inference-002/rawreg-capture-2-20261204T153115Z-independent-replay.json) | 48,589 | `ebdd113c5a4f1d9d577e1d00de4f97b14e8822f43ae263ffc7a482a5c1f82f93` |
| 3 | [capture](../../evidence/physical/receiver-inference-002/rawreg-capture-3-20261204T153130Z.capture.json), [wire](../../evidence/physical/receiver-inference-002/rawreg-capture-3-20261204T153130Z.s26wire), [replay](../../evidence/physical/receiver-inference-002/rawreg-capture-3-20261204T153130Z-independent-replay.json) | 56,038 | `1758e667beabce59fa26a00ca83c44d489f33126400de08749eab8d7d32f2ca5` |

For all three repeats, the capture-time model reports 64 exact I/Q outputs,
16 exact stride-four E4 outputs, and an exact RX_BEGIN E4 summary. Independent
saved-wire replay independently reports **PASS** with the same 1,024 raw
triplets and no mismatch. The varying E4 code means are descriptive only;
there was no controlled source and no calibrated interpretation.

Restoration passed at
[`rawreg-restore-20261204T153142Z.json`](../../evidence/physical/receiver-inference-002/rawreg-restore-20261204T153142Z.json):
Board C's 284,288-byte rawburst 0.1.5 image read back exactly with SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`, and
post-restore INFO reported ESP8266EX / 4 MiB / 160 MHz / 460800 baud / map-safe
/ radio-off. The final three-board
[identity/off receipt](../../evidence/physical/receiver-inference-002/rawreg-final-identity-20261204T153248Z.json)
passed: A/COM21 rawburst 0.1.3/off, B/COM12 TX-fixed 0.1.18/off, C/COM24
rawburst 0.1.5/off. Thus acquisition integrity, application-transform
conformance and restoration each **PASS** independently. Source association,
ROM producer semantics, ADC interpretation, E4 physical meaning, calibrated RF
amplitude/frequency and absolute sample/PLL scale remain **NOT-TESTED** or
**BLOCKED** as appropriate.

## Stacked PR state and next research batch

PR [#30](https://github.com/techrote/SDR8266/pull/30) remains open Draft/HOLD,
stacked on PR #29 at `36177c43196d0a21457512048abd310090e00d0b`; the programme
base PR #21 remains Draft/HOLD. No merge or auto-merge is authorized.

The next high-value direction is a prospective source-association test in the
raw-register domain, separate from the completed transform-conformance gate.
First audit the available bounded TX profile and implement an offline scorer
with synthetic positive, null, drift and wrong-order controls. Freeze one
response metric before any new physical captures. A later physical method may
use Board B as the owned bounded source and Board C as receiver, with randomized
source-off/source-on/source-off blocks and separate source-shutdown,
acquisition/replay and response-analysis gates. Keep Board A off. Do not infer
payload recovery or physical RF calibration from a scalar source-associated
code response.
