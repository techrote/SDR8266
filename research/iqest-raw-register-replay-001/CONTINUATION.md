# Active continuation — IQ_EST raw-register replay

**As of 2026-12-04.** Current batch: implement and physically qualify a
bounded receive-only conformance capture comparing each application IQ/E4
output with its exact raw IQ_EST register inputs. The plan is frozen before
capture; there is no controlled TX source and no decoded ambient traffic.

## Repository and integration state

- Active worktree: `C:\cyd-diviner\SDR8266-rx-raw-register-replay-001`.
- Branch: `research/rx-raw-register-replay-001`, currently a child of the
  IQ_EST model branch at `36177c43196d0a21457512048abd310090e00d0b`.
- Parent PR #29 is open Draft/HOLD at that head. Its push qualification,
  PR qualification and Windows/Ubuntu offline lab workflows passed. No
  further merge is authorized. The current child is not yet pushed or opened
  as a PR.
- The programme base PR #21 remains open Draft/HOLD. Do not merge or enable
  auto-merge for either PR.

## Question and frozen method

For each `rom_iq_est_enable` call, do the emitted signed I/Q records, sparse
stride-four E4 series, and RX_BEGIN E4 aggregate exactly match the independent
application transform of raw words read at `0x600005DC`, `0x600005E0`, and
`0x600005E4`? Existing physical captures did not retain these raw words.

See [`PLAN.md`](PLAN.md) for the exact channel, gain, PLL, k, decimation,
output count, repeats, controls, gates and restoration rules. It requires
three captures on Board C/right at channel 1, RF0/VGA0, centered PLL, k=11,
D=16, 64 output records, with explicit RX PREPARE before every capture. The
Board C image is the exact `rxrawreg160` build; restoration is pinned to
rawburst 0.1.5 / 160 MHz / 460800 baud, 284,288 bytes, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.

## Implementation status

- Firmware exposes the opt-in `RX CAPTURE_RAWREG` command only in separate
  80/160 MHz `0.2.0-rawreg` environments. Each raw record stores the three
  uint32 words; output and capture size are capped at 64.
- Host validation checks capability, fixed gain, centered PLL, record size,
  heap admission, frame totals, CRC/sequence, exact counts and the independent
  model. A complete application-transform mismatch is recorded as a durable
  `FAIL` and can be replayed independently. Partial/invalid attempts retain
  RX_BEGIN, device INFO, receiver preparation and partial-wire hash in an
  `.attempt.json` receipt. One-output requests are rejected before arming.
- The fixed-profile command is
  [`tools/capture_iqest_raw_registers.py`](../../tools/capture_iqest_raw_registers.py).
  It requests explicit RX PREPARE, then issues only the frozen receive
  capture. Each repeat must use a new output prefix.
- Candidate flashing is gated by a fresh Board A/B/C identity/off receipt and
  full exact-image readback using `tools/flash_iqest_raw_candidate.py`. The
  capture CLI requires that flash receipt and matching source-bound build
  receipt; live INFO must report 0.2.0-rawreg, 160 MHz, ESP8266EX and 4 MiB.
- The 12 KiB heap gate now runs in host INFO admission before preparation, in
  firmware before enabling RX, and again immediately before acquisition.
  `tools/restore_iqest_raw_candidate.py` performs a receipt-bound write
  verification, exact-length readback and post-restore radio-off status check.
- The first candidate build with the normal 4096-output buffers overflowed
  ESP8266 DRAM by `0x1608` bytes. The dedicated candidate profile reduces its
  unrelated output buffers to 64. Both candidate builds and SRAM-map gates
  have passed from clean commit `b1214de`. The 160 MHz image is 293,888 bytes,
  SHA-256 `0348628D4CCD377A9EAE1846A40E997671A89BFAA9D993ADBF12F22C13B29843`,
  and its tracked source-bound receipt is
  [`evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json).
  The 80 MHz image is 293,872 bytes, SHA-256
  `2CABCCC60DC2C1E62AD5874D75723E89D6B0B6E1064AAD7F55DC81375BE27330`.

## Device ownership and last observed state

- Current owner aliases: A/left/COM21, B/middle/COM12, C/right/COM24.
- Latest passive PnP receipt is
[`host-port-inventory-20261204T142013Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T142013Z.json).
  It lists COM12/21/24/28 as CH340s and COM16/27 as S3-class; all three Wemos
  data cables are reported connected. No endpoint was opened; current firmware
  identities and radio states are **NOT OBSERVED**. COM28 remains unmatched.
- COM16/27 and every other S3-class endpoint are outside scope. Do not open,
  reset, flash or operate them. Do not open unmatched COM28.
- Immediately before physical work, refresh and positively verify only the
  three expected ESP8266 aliases on COM21/12/24. Abort on any role, firmware,
  flash-size or radio-state mismatch. Board B and Board A stay off; only Board
  C may be flashed for this method.
- No serial port has been opened and no capture, flash, reset or RF operation
  has occurred in the current implementation batch.

## Verification checkpoint

- Focused raw-register/build/model/map/replay suite: 15/15 PASS.
- RX-wire suite: 25/25 PASS, including complete mismatch-to-FAIL replay and
  incomplete attempt receipt retention.
- Exact flash/preflight helper tests: 3/3 PASS.
- Historical source-bound E4 register-decimation tests: 4/4 PASS after the
  raw-register implementation was isolated in `rawreg_main.cpp` and original
  `main.cpp` restored byte-for-byte.
- Fresh builds of `rx`, `rx160`, `rxrawreg`, and `rxrawreg160` pass. The two
  raw-register map receipts pass with 34,616 bytes of linked static DRAM
  headroom at 80 MHz and 34,552 bytes at 160 MHz. The pinned rawburst restore
  image rebuild is 284,288 bytes and matches SHA-256
  `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- Focused tests pass: 15 raw-register/build/map/replay, 25 RX-wire, 3
  flash/preflight, 8 restoration, and 4 historical source-freeze. Full
  repository discovery passes: 909 tests, 3 skipped in 1,036.947 s; all skips
  are Windows symlink-permission cases (WinError 1314). `compileall` and
  `git diff --check` pass. The clean 160 MHz source-bound candidate receipt is
  recorded at `evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json`;
  exact-head hosted qualification remains pending. The receiver-inference
  offline-lab workflow now accepts this stacked PR base and explicitly runs
  the raw replay, flash, restore and RX-wire suites on Windows and Ubuntu.
- Physical conformance result: **NOT-RUN**.

## Next executable actions

1. Push the offline-lab trigger/test commit to Draft/HOLD PR #30. Require
   exact-head push qualification, PR qualification, and Windows/Ubuntu
   offline-lab results to pass before opening an ESP8266 serial endpoint.
2. Re-enumerate and INFO-check only the known COM21/12/24 Wemos ports; leave
   COM28/16/27 unopened. Verify all three identities, their expected roles
   and radio-off states, with Board B serving only as the off-state control.
3. Flash only Board C with the admitted 160 MHz candidate through the exact
   readback helper. Run the three fixed captures from `PLAN.md`, preserve every
   wire and receipt, independently replay each capture (including a possible
   scientific FAIL), then restore through the executable restoration helper
   and verify the final radio-off state.
4. Record PASS/FAIL/INCONCLUSIVE without retries or changed gates. Update
   `RESULTS.md`, `docs/EVIDENCE.md`, `docs/ROADMAP.md`, the Draft/HOLD PR, and
   issue #1 with exact evidence and restoration status. Do not merge.
