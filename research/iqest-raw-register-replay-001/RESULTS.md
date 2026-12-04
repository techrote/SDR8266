# IQ_EST raw-register replay — implementation results

**Status:** Physical experiment **NOT-RUN**. All four local RX target profiles,
the two raw-register map gates, the focused host tests and the executable
restoration helper pass. Full repository discovery passes: **909 tests, 3
skipped** in 1,036.947 seconds; the skips are Windows symlink-permission cases
(WinError 1314). A clean committed source-bound candidate receipt now pins the
160 MHz image. Exact-head hosted qualification and fresh live identity/off
checks remain required before flashing.

## Question and claim boundary

This batch asks whether the receive application outputs exactly follow the
independent integer transform of the three uint32 words sampled on each
IQ_EST call: I/Q sum registers `0x600005DC` / `0x600005E0` and E4 register
`0x600005E4`. Historical captures contain only processed records and cannot
answer this question. Even a physical PASS will establish application-level
conformance only; it will not establish ROM output semantics, ADC sample
meaning, calibrated RF units, source attribution, or sample/PLL calibration.

## Implementation and target evidence

- `specimens/rx/src/rawreg_main.cpp` implements opt-in `RX CAPTURE_RAWREG` in
  isolated receive-only `0.2.0-rawreg` profiles. It retains 12-byte raw
  triplets, emits the ordinary I/Q/E4 outputs, and shuts the receiver down
  before the binary serial transfer.
- The candidate checks 12 KiB runtime free heap in the host INFO admission,
  in firmware before enabling RX, and again immediately before acquisition.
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
  the committed restoration build receipt. `esptool` 4.14.0 validates its
  image header/checksum.
- Candidate hashes recorded before the heap-before-PREPARE firmware guard are
  superseded by the clean committed builds above.

## Host verification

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
- Python `compileall` and `git diff --check`: **PASS**.
- Full repository unittest discovery: **909 tests, 3 skipped, PASS** in
  1,036.947 seconds. The skips are privilege-dependent Windows symlink cases
  (WinError 1314); no executed test failed.

Independent protocol/method reviews identified loss of mismatch evidence,
missing candidate identity/readback binding, a one-output decoder edge case,
and an underspecified restoration receipt path. The implementation now records
complete mismatch `FAIL`, binds live INFO to full candidate readback and a
source-bound build receipt, rejects one-output requests before arm, and uses
`tools/restore_iqest_raw_candidate.py` for exact restoration plus status
evidence. The plan records the final command sequence and fixed repeat rules.

## Hosted parent checkpoint

Parent IQ_EST model PR #29 remains open Draft/HOLD at
`36177c43196d0a21457512048abd310090e00d0b`, targeting
`research/sdr-renaissance-synthesis-001` at
`091a2c5d335e352c4fa32676c0b267786b6e235e`. Its historical exact-head push,
PR qualification and Windows/Ubuntu offline-lab runs passed at
`47341260980`, `47341323332`, and `47341323170`. These runs do not qualify the
uncommitted child branch. The current child has not yet been pushed or opened
as a PR. No merge or auto-merge is authorized.

## Physical state and next gate

Latest passive inventory is
[`host-port-inventory-20261204T142013Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T142013Z.json).
It lists CH340 candidates COM12/21/24/28 and excluded S3-class COM16/27; the
owner reports all three Wemos cables connected to this PC. No serial endpoint
was opened. Current live firmware identities and radio states are
**NOT OBSERVED**; COM28 remains unmatched. No reset, flash, capture, source
command or RF operation occurred in this implementation batch.

The frozen physical method is [`PLAN.md`](PLAN.md). After the implementation
and tracked source-bound build receipt are committed and exact-head hosted CI
passes, re-enumerate and positively identify only the three authorized ESP8266
aliases A/left, B/middle and C/right. Leave COM28, COM16, COM27 and all S3-class
endpoints unopened. Flash only C, run exactly three source-free captures,
independently replay each wire, then restore through the tested helper and
verify the final three-board radio-off state. Preserve every attempt. A
complete model mismatch is **FAIL**; identity, transport, shutdown or
restoration failures are **INCONCLUSIVE**.
