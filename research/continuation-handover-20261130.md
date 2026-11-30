# SDR8266 campaign handover — 2026-11-30 11:30 UTC

This is a deliberate stop point after closing the current COM12/S3 telemetry
round and running the repository's host suite. Continue only after the owner
resumes the campaign.

## Specimen inventory and naming

The inventory is **three ESP8266 boards, two ESP32-S3 boards, and one hybrid
RP2040/Pico clone with an ESP8285N08**. COM27 is the second S3. Do not call any
ESP8266 a third S3. USB port names remain locators, not permanent identities.

## Work closed in this increment

- The COM12 rawburst 0.1.5 matched-baud screen measured a 2.444x median
  end-to-end payload-rate increase between the 115200 and 460800 baud host
  profiles. The metric includes the tested capture path and is not pure UART
  goodput; sample contents were not interpreted. The separate 14-capture
  COM12-versus-COM24 phase-slope screen passed its sample-domain gate
  (minimum lag-one coherence 0.99636, R² 0.95485 against a 0.95 threshold).
  This is one independent pairing screen, not calibrated RF characterization
  or matched image replication.
- COM27's IQTEL2 receive telemetry image (663,968 bytes,
  SHA-256 `4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`)
  initialized the receiver, then failed before acquisition in `fir_setup`:
  status 1 / detail 4, zero elapsed capture time, frames and sample pairs.
  The host preserved exact `IQTELERR\n`, the `RXIDLE` acknowledgment and
  radio-off readback. This identifies the immediate failure; it does not prove
  that telemetry storage is the only memory pressure source.
- COM27 was restored app-only to the known WiDAC `s3-metal-snapshot` image,
  write-verified, and read-only status confirmed radio initialization was not
  attempted and RX was disabled. See
  [post-restore status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-v2-post-restore-metal-status-20261130T1118Z.json).
- The full repository `unittest` suite passed: 470 tests in 62.213 seconds
  under Python 3.13.16. The targeted Python compile check and `git diff
  --check` passed. The `pytest` module is not installed; no package was added.
  The IQTEL2 image hash matches its build receipt. The full test run was
  software-only; no transmitter was enabled in this closure round.

See the [COM12 matched-rate evidence](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[COM12 phase-slope result](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json),
[COM27 IQTEL2 failure and restoration receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json),
and [IQTEL2 build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json).

## Current known device state

- COM27: restored WiDAC `s3-metal-snapshot`; radio uninitialized/off and RX
  disabled at the verified 11:18 UTC status check.
- COM12: last recorded as radio-off after its receive characterization.
- COM24: last recorded with its bounded source stopped and radio off.
- COM16 was absent from the 10:33 UTC enumeration used by the V4 gate attempt;
  that attempt did not open either COM16 or COM24. No COM16 work was part of
  the COM27 telemetry round.
- COM21 was not touched or rechecked in this round.

The three ESP8266s, both S3s and the RP2040/ESP8285 specimen remain separate
hardware families with separate firmware and flash assumptions.

## Next queued technical direction — not started

An explicit PSRAM-only allocation for the 14,536-byte IQTEL2 block is the best
next candidate for recovering internal memory before FIR setup. It must use
`MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT` without internal fallback or DMA
capability; the IQS and FIR working buffers stay internal. The receiver
currently allocates telemetry before radio start and already returns a
pre-start error if allocation fails.

Do not reuse the previous octal mode by assumption. The hardware records report
2 MiB PSRAM but do not establish the bus mode or usable capacity. The prior
octal PSRAM build failed the fixed S3 linker guard with `_bss_end=0x3fcb1360`
past the RF ring at `0x3fcb0000`; a dynamic allocation may remove the event
array from static placement, but the next link map must prove all guards pass.
Keep external BSS placement disabled. Before another radio run, build a small
boot probe, establish the actual PSRAM mode/capability heap, check a full-buffer
write/read/CRC, exercise an allocation-failure path before RX, and verify no
PSRAM access can overlap a cache-disabled path. ESP-IDF documents that PSRAM
access is unavailable while flash cache is disabled ([ESP-IDF 5.5 S3 external
RAM guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html)).
No dynamic-PSRAM candidate has been built or flashed.

## Delivery state

The current branch is `campaign/initial-implementation`; PR #16 remains open
and Draft/HOLD. The current changes have not been merged. The principal issue
and receive/comparison milestone issues should point to this handover after the
branch update. No automatic merge is permitted.

## Resumed ESP8266 continuation — 2026-11-30 13:09 UTC

This section supersedes the S3-focused next-action queue above for the active
continuation. The historical S3 work remains recorded as history; it is outside
this run's physical scope. The active physical inventory is Boards A, B and C,
all ESP8266. The counterfeit Pico W / ESP8285 remains optional read-only
discovery and is not part of the present batch.

Fresh status-only INFO/STATUS receipts positively identify the current
profiles, without using port numbers as device identity:

- Board A, initially COM21: ESP8266EX / 4 MiB, rawburst 0.1.3 / 80 MHz /
  115200 baud, channel 0, RX offset 0, radio off.
- Board B, initially COM24: ESP8266EX / 4 MiB, TX 0.1.18 / 80 MHz, channel 0,
  TX offset 0, tone gate off, shutdown checks passed, radio off.
- Board C, initially COM12: ESP8266EX / 4 MiB, rawburst 0.1.5 / 160 MHz /
  460800 baud, channel 0, RX offset 0, radio off.

Receipts are in
[`evidence/physical/esp8266-rx-offset-bracket-20261130/preflight`](../evidence/physical/esp8266-rx-offset-bracket-20261130/preflight/).
No flash operation or custom transmission occurred during this status check.
Board C is not used by the current experiment.

The matched A/C source-attribution result remains **INCONCLUSIVE**: A failed
the full seven-offset slope gate near requested zero relative offset while C
passed; source-off sham phase estimates were usually too incoherent for
subtraction. The separate 14-capture C/B requested-setting screen passed its
sample-domain gate. These results support a smaller Board A near-DC screen,
not a repeated seven-offset sweep.

Current implementation in progress: add an independently tested RX 0.1.3
phase-loader path, a preregistered Board A RX-offset screen at requested RX
offsets +6, −6 and +12 with Board B TX fixed at zero, and a separate Windows
workbench plot-navigation improvement. The physical method is four randomized
blocks (24 total captures: 12 active and 12 source-off controls), counterbalanced
active/sham order, one fixed 30 ms channel-1 source event per active capture,
with active-only near-DC spread analysis and a paired coherence association
gate. Four repeats are a screen, not full qualification. The runner aborts on
the first failed identity, integrity, TX stop or restore gate. There have been
no source pulses in this resumed batch; freeze and commit the exact plan and
software before running it.

Absolute PLL/RF frequency, RF sample rate, power, spectrum, sensitivity,
bandwidth and compliance remain uncalibrated or NOT-RUN. Final physical
continuation must reidentify Boards A and B, use only their live-confirmed
profiles, and record Board A receiver-off/center and Board B source-off/gate
state before ending.

## Fresh ESP8266 status recheck — 2026-11-30 14:06 UTC

The current CH340 enumeration contained COM12, COM21 and COM24. Each was
queried read-only and matched to its expected ESP8266 role by firmware INFO or
TX STATUS; no S3 endpoint was present in the enumeration. Fresh receipts are
in [preflight-resumed](../evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/):

- Board A / COM21: ESP8266EX, 4 MiB, rawburst 0.1.3 / 80 MHz / 115200 baud,
  channel 0, RX offset 0, radio off.
- Board B / COM24: ESP8266EX, 4 MiB, TX 0.1.18 / 80 MHz / 115200 baud,
  channel 0, TX offset 0, tone gate off, shutdown checks passed, radio off.
- Board C / COM12: ESP8266EX, 4 MiB, rawburst 0.1.5 / 160 MHz / 460800 baud,
  channel 0, RX offset 0, radio off.

No capture, reset, flash or RF stimulus occurred. The focused Board A RX-LO
screen remains **NOT-RUN**. Its preregistration generator now requires the
fresh Board A and Board B receipts above; Board C is status-only and is not an
experimental participant.

## Frozen Board A RX-LO screen — 2026-11-30 14:13 UTC

The software batch was committed as `67aa681` (`Add controlled Board A RX-LO
screen`). The preregistration is
[`evidence/physical/esp8266-rx-offset-bracket-20261130/preregistration.json`](../evidence/physical/esp8266-rx-offset-bracket-20261130/preregistration.json),
SHA-256 `7739D150B4FD3D32D5CBE1C5F102E7236E57AAA722E5BB8EA235DD12ECE1C533`.
Its validator accepts the exact narrative, device profiles, restoration,
thresholds, 24-entry balanced schedule, 17 implementation hashes, firmware
artifacts and fresh Board A/B status receipts. No source event has occurred.

Before the physical run, push the software and plan commits and confirm the
campaign worktree is clean. Re-enumerate CH340 ports, then use only the live
Board A rawburst 0.1.3 port and Board B TX 0.1.18 port. The runner performs
another read-only profile/off check before the first capture. Current locators
are COM21 and COM24; abort if enumeration or identity differs. Execute:

```powershell
.venv\Scripts\python.exe tools/run_rawburst_rxlo_controlled_scan.py `
  --receiver-port COM21 --source-port COM24 `
  --preregistration evidence/physical/esp8266-rx-offset-bracket-20261130/preregistration.json `
  --output-dir evidence/physical/esp8266-rx-offset-bracket-20261130/run-001
```

The 24-capture screen has 12 fixed 30 ms TX events and 12 source-off controls;
stop at the first runner failure. Analyze only a complete run with final
Board A/Board B safe-off verified, then perform a fresh read-only status check
on parked Board C. Record all three final states before closing the physical
session. Results remain **NOT-RUN** until that batch produces retained captures,
sidecars, run order, postflight and analysis.
