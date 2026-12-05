# IQEST command-accept timing — active continuation

**Updated 2026-12-05.** The `.2.2` source-off qualification is implemented and
locally qualified; physical execution is **NOT-RUN**. Do not start it until the
clean-source build receipt is generated and all exact-head hosted workflows
pass.

## Experiment

Frozen method: [PLAN.json](PLAN.json), SHA-256
`8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97`.
Question: with no controlled TX commanded, does receiver `.2.2` produce the
early command-accept receipt, internally consistent receiver-local CCOUNT
timing, and integrity-passing finite capture across 12 sequential records?
The 12 records are repeated protocol qualification; there is no distributional
repeatability threshold. Stop on the first failed or incomplete gate and do
not retry. This is not a source-association, RF-calibration, sample-clock, or
geometry experiment.

Board A/left is idle on rawburst `.13` / 80 MHz / 115200. Board B/middle is
TX-fixed `.18` / 80 MHz / 115200 with `TG 0 0 0 0`; the runner sends no Board B
command. Board C/right is the receiver on raw-register `.2.2` / 160 MHz /
115200. Capture profile is channel 1, 64 IQ outputs, window 11, decimation 16,
fixed gain, centered PLL, 5 s frame-transfer limit, and 10 s post-acquisition
header limit. The host ACK timer is explicitly a `perf_counter_ns` API/read
observation, not wire time. CCOUNT conversion uses only the firmware's nominal
CPU setting and is not RF timing calibration.

## Implementation and local checks

- Firmware `rxrawreg160accept` built successfully from source commit
  `a80124081f66739362d99dc511bb5b92d2663040`; PlatformIO reports 290,147
  bytes of flash usage and the binary is 294,304 bytes, SHA-256
  `F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55`.
  The clean-source build receipt is
  [`evidence/build/rx-iqest-raw-register-0.2.2-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.2-160mhz.json),
  SHA-256 `B7BB34DFE476A2CC20FACCA2B993E8608E7C6C48B080830E54E5FA42A5F8D171`.
  It records target execution as **NOT-RUN**.
- Memory-map gate PASS: exact 12,288-byte zero-initialized BSS buffer, aligned,
  inside BSS, with static headroom above 16 KiB.
- Focused changed-path tests: 104 passed across the runner, finalizer, raw-wire
  replay, RX wire, build, restore-v2, flash, source-association preflight, ROM
  recovery and memory-map modules.
- Relevant Python `py_compile` and `git diff --check` passed.
- Full local `unittest discover` did not yield a usable completion summary and
  was interrupted after its test workers exited. Treat the broad local suite
  as **INCONCLUSIVE**; exact-head hosted workflows remain required.

## Device scope and latest observed state

Only the three owner-mapped ESP8266 boards may be operated. A passive Windows
PnP check on 2026-12-05 saw the expected CH340 locators COM21, COM12 and COM24,
plus unmatched CH340 locators COM18, COM26 and COM28. COM16/COM27 remain
ESP32-S3-class and outside scope. This enumeration opened no serial endpoint
and says nothing about firmware or radio state. COM28 and all S3 endpoints
must remain unopened. Reidentify the selected A/B/C ports immediately before
operation; do not use a locator by itself as identity.

Last positive A/B/C firmware and radio-off receipt remains historical:
`evidence/physical/receiver-inference-002/device-state-refresh-20261204T1933Z.json`.
It reported A `.13`/off, B TX `.18`/off, C rawburst `.15`/off; Board B
TX-clock readback was unavailable. Recheck all three live before flashing.

## Next executable actions

1. Commit this implementation and its frozen plan/map receipt; push a child
   branch and open a Draft/HOLD PR based on PR #31's current branch. Do not
   merge or enable auto-merge.
2. From the clean committed checkout, build and qualify
   `rxrawreg160accept`. Preserve the source-bound build receipt and exact image.
3. Wait for all required exact-head hosted qualification and Windows/Ubuntu
   offline workflows to pass. Resolve failures before touching a board.
4. Create a fresh sanitized INFO-only A/B/C preflight at
   `evidence/physical/receiver-inference-002/`. It must positively identify
   each ESP8266EX/4 MiB profile and radio-off state on the explicit current
   port map. Do not open COM18/26/28 or COM16/27.
5. Prepare a fresh Board C ROM identity receipt from that baseline, flash only
   the source-bound `.2.2` image to Board C, and require exact full-image
   readback. Keep all Board A/B source controls off.
6. Run `tools/qualify_iqest_command_accept_timing.py` once with the explicit
   A/B/C port map, build receipt, flash receipt, and a new session directory
   under `evidence/physical/iqest-command-accept-timing-001/`.
7. Regardless of capture result, DISARM/read back Board C, obtain the current
   candidate-role preflight, and restore Board C with
   `tools/restore_iqest_raw_candidate_v2.py` using the pinned rawburst `.15`
   image, build receipt, original baseline, fresh ROM identity receipt and
   exact candidate flash receipt. Use recovery mode only if the candidate
   flash result is FAIL/INCONCLUSIVE and Board C cannot pass application INFO.
8. Run a fresh INFO-only all-board post-restore receipt, then invoke
   `tools/finalize_iqest_command_accept_timing.py`. Preserve all raw wire,
   capture, replay, flash, restore and status receipts. Any unresolved gate
   keeps the result BLOCKED/INCONCLUSIVE rather than PASS.

The prior R5 source-association session remains **INCOMPLETE (5/72)** and its
scientific score remains **NOT-RUN**. Do not retry or relabel it. If this source-
off batch passes and restores cleanly, design a new separately frozen source-
association run using the early ACK endpoint while retaining R5's scientific
gate unchanged. First recheck the exact R5 source and transmitter image pins;
do not infer or substitute a `.18`, `.19` or `.16` source profile.
