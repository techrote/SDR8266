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
session. At this 14:13 UTC handover point the screen was **NOT-RUN**; the
planned output files did not yet exist. This pre-execution status is superseded
by the executed result section below.

## Executed Board A RX-LO screen — 2026-11-30 14:15–14:18 UTC

The preceding frozen instructions were executed on the pushed
`campaign/initial-implementation` branch. The committed plan ran 24/24 captures
(12 active, 12 source-off) without flash or reset. Acquisition integrity,
bounded TX start/stop/shutdown, host gate-admission timing, source-off status
checks and final Board A/Board B safe-off all passed. Board C received only a
postflight status query and also remained centered/radio-off. See the
[run-order receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/run-order.json),
[analysis](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/analysis.json),
[Board A/B postflight](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/postflight.json)
and [Board C postflight](../evidence/physical/esp8266-rx-offset-bracket-20261130/postflight/board-c-status.json).

The preregistered near-DC spread disposition is **INCONCLUSIVE**. Active
coherence exceeded paired sham in 12/12 pairs (median contrast 0.508211), but
all source-off coherence was below 0.8, so phase subtraction was unavailable.
The active sample slopes were asymmetric: requested relative +6 (Board A RX
−6) had median `+0.000254600` cycles/sample and MAD `8.25e−6`; relative −6
(RX +6) and the −12 far control (RX +12) each returned zero slope in all four
captures. This is a source-associated coherent code-domain response and an
asymmetric sample-domain result, not calibrated frequency, RF power or a
resolved LO mechanism. Requested PLL offsets and the replay 40 MS/s remain
uncalibrated. No exact internal RF acquisition-trigger overlap was observed.

An independent peer replay manually unpacked all 24 little-endian CAP20 words,
verified every run-order hash and sidecar CRC, and reproduced the active slope,
coherence, DC and centered-RMS metrics without importing the primary analyzer
or offset module. The separate standard-library verifier in
[`tools/verify_rawburst_rxlo_controlled_scan.py`](../tools/verify_rawburst_rxlo_controlled_scan.py)
rechecks the complete chain and compares all 24 metric rows. Its
[verification receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/independent-verification.json)
preserves the registered **INCONCLUSIVE** result.

An alternate post-hoc multi-lag calculation with the existing
`summarize_short_record` routine retained the +6 median phase slope near
0.000254 cycles/sample through lags 1–64 (0.0002669 at lag 128); relative −6
and −12 remained zero across tested lags. This is another calculation on the
same records and does not identify a physical frequency or LO mechanism.

## Next candidate — TX/RX setter crossover

Historical 36- and 60-capture common-mode screens used Board B as the receiver
with rawburst 0.1.1, so they do not resolve the new Board A rawburst 0.1.3
asymmetry. The next candidate is a bounded offset-placement crossover with
Board A as receiver and Board B as source: compare `(source 0, receiver +6)`
with `(source −6, receiver 0)` at requested relative −6, and `(source 0,
receiver −6)` with `(source +6, receiver 0)` at relative +6. Repeat all four
active cells across four randomized blocks with one paired source-off capture
per cell: 32 captures, 16 bounded 30 ms pulses. Both firmware paths call the
same private SDK PLL helper. This tests whether the sample response follows
the requested relative setting and which board receives the nonzero offset
request; it cannot distinguish two separate SDK setter implementations. The
exact schedule, board selectors, analysis criteria and implementation hashes
must be frozen before any pulse. The last completed experiment left Boards A,
B and C radio-off.

## Resumed checkout and device check — 2026-11-30

The checkout is on `campaign/initial-implementation` at `fecbf70`, with the
completed screen evidence and documentation awaiting a coherent record commit.
Fresh Windows enumeration returned only COM16 and COM27 (`VID_303A&PID_1001`);
no ESP8266 CH340 endpoint appeared. Neither excluded port was opened, and no
hardware was queried or changed. The three ESP8266s remain at their last
positively verified radio-off profiles from the completed screen, but their
current live state has not been rechecked in this resumption. Do not begin the
offset-placement crossover until the ESP8266 boards enumerate and fresh
read-only status receipts positively identify Boards A and B. Offline work can
continue meanwhile.

## Resumed implementation continuation — 2026-11-30 15:56 UTC

The user's current scope supersedes older S3 queues and role assumptions: Boards A/B/C are ESP8266 only; no S3 endpoint was opened. The Pico W / ESP8285 is out of this batch and the user has released its USB cable for other use.

Fresh enumeration found CH340 COM12, COM21 and COM24 alongside excluded COM16/COM27 and RP2 BOOT. Status-only firmware queries positively reidentified:

- Board A / COM21: ESP8266EX / 4 MiB, rawburst 0.1.3 / 80 MHz / 115200 baud, channel 0, centered, radio off.
- Board B / COM24: ESP8266EX / 4 MiB, TX 0.1.18 / 80 MHz, channel 0, centered, gate off, shutdown checks passing, radio off.
- Board C / COM12: ESP8266EX / 4 MiB, rawburst 0.1.5 / 160 MHz / 460800 baud, channel 0, centered, radio off.

The exact status receipts are [A](../evidence/physical/esp8266-offset-placement-20261130/preflight-current/board-a-status.json), [B](../evidence/physical/esp8266-offset-placement-20261130/preflight-current/board-b-status.json), and [C](../evidence/physical/esp8266-offset-placement-20261130/preflight-current/board-c-status.json). No explicit reset, flash, capture, source command, or RF stimulus was issued during these probes; serial-port open may cause the adapter's normal auto-reset behavior.

The selected first physical batch is the four-cell Board A/B offset-placement crossover. It matches requested relative −6/+6 while assigning the nonzero offset to the RX side or TX side, uses four randomized blocks, 16 active / 16 real source-off shams, and 16 short bounded source events. Board C is deliberately not opened inside this experiment. The corrected preregistration locks exact 32-entry randomized order, code/build/restoration hashes, expected status profiles, no-C policy for this run, per-cell source association, active coherence, stable selector values, the 2,500 µs lower-bound gate-margin criterion at the CAP20 host write, stop rules and restoration identities.

Independent read-only audits led to these pre-run safeguards: each assignment cell requires at least 3/4 active coherence values above its paired sham and median contrast ≥0.20, and an unassociated cell cannot drive a slope classification; Ctrl+C within CAP20 triggers receiver OFF/source abort and the outer runner proceeds to identity-checked ESTOP, safe-off checks and restoration. Restoration attempts Board A and Board B independently after both safe-off checks pass, and each flash requires the full expected live profile; ESTOP rejects absent/out-of-range prior-offset telemetry. Fixed-plan validation rejects schedule-seed edits, altered thresholds/method, and incomplete implementation-file hash lists. The shared, preregistered source-admission floor is 2,500 µs after subtracting the measured gate-reply-to-CAP20-write delay from the host-reply lower bound.

Builds completed with PlatformIO ESP8266 4.2.1, Arduino core 3.1.2 and pinned Xtensa toolchain. RX 0.1.6 is 284,576 bytes, SHA-256 `DC19697D4419EBFED8648EF3891793BFF3AC6757F62F28627403C1E439C82996`; the map gate passes at `_bss_end=0x3FFF33D0`, buffer `0x3FFE8000`/8,192 bytes, guard 64. TX 0.1.20 is 290,064 bytes, SHA-256 `BF6C7B461DCF2117DA938D8F838DC59B8324DD0AC2727723D45E624661C68A87`. These images are built but are not installed yet. Original Board A/B restoration images remain pinned as rawburst 0.1.3 and TX 0.1.18; restoration uses `esptool write_flash --verify --flash_size keep`, exact-length flash readback SHA and fresh radio-off firmware identity.

Other executable offline improvements completed:

- `tools/export_rawburst_capture_csv.py` exports hash/receipt-validated CAP20 records as Windows-friendly UTF-8-BOM/CRLF CSV, signed codes and normalized I/Q, with a sanitized JSON provenance companion.
- `tools/analyze_rawburst_tonefit.py` and the tone-fit qualifier fit a finite single complex sinusoid plus DC. Synthetic qualification passes 3/3 cases.
- `tools/analyze_rawburst_tonefit_batch.py` rechecks the earlier 24-capture Board A RX-LO run and reports a higher fitted single-tone fraction in all 12 source-on/sham pairs (medians 0.35464 vs 0.02175, paired median delta 0.33342; all four blocks 3/3 positive). The search-bound audit found 11/12 active frequency fits exactly at ±1/2048 cycles/sample; these are marked edge-limited, not treated as frequency estimates. This descriptive report does not change the registered RX-LO **INCONCLUSIVE** disposition or prove RF source attribution.
- The offline known-frame 2-FSK replay supports `normal`, `inverted` and `auto` I/Q sense; automatic mode reports ambiguous orientation if both branches match and flips CFO sign back to the original IQ convention.

Focused offset-placement plan/runner tests passed 18/18 after audit hardening; the CAP20 host API tests passed 36/36 after centralizing the gate margin. The full repository suite passed 567 tests in 104.166 seconds. `compileall`, CLI help for the changed plan tools, and `git diff --check` passed; both selector firmware builds were reproduced with their receipt hashes. Software commit `e42f0bc` is pushed. The independent batch review found no implementation or evidence blocker. The physical crossover remains **NOT-RUN** pending fresh Board A/B identification and the committed preregistration.

## Post-commit availability check — 2026-11-30 16:17 UTC

Immediately before firmware installation, read-only Windows port metadata enumeration found no ESP8266 CH340 endpoint; it listed only the two excluded S3 USB interfaces. Neither S3 serial endpoint was opened or operated. No ESP8266 firmware/status query, explicit reset, flash, capture, source command, or custom RF stimulus occurred in this check. The offset-placement physical run remains **NOT-RUN**, and the 15:40 Board A/B profiles are the last verified firmware state. The sanitized availability receipt is [here](../evidence/physical/esp8266-offset-placement-20261130/preflight-unavailable-1617z.json). Do not run or flash until fresh A/B CH340 endpoints appear and their firmware profiles are positively reidentified. Offline build, tests, and implementation are complete for this batch; the Pico cable remains free for the other agent.

Hosted qualification for commit `2ac5f6f` passed both `host-windows` and `firmware` jobs on [Actions run 46460641401](https://github.com/techrote/SDR8266/actions/runs/46460641401). The PR remains open Draft/HOLD; no merge was attempted.

## Offline CAP20 geometry continuation — 2026-11-30 16:48 UTC

Current read-only Windows serial metadata enumeration again found only COM16
and COM27 (`VID_303A&PID_1001`), both excluded S3 interfaces. No ESP8266 CH340
was present, and neither S3 serial endpoint was opened. The latest sanitized
receipt is [preflight-unavailable-1648z](../evidence/physical/esp8266-offset-placement-20261130/preflight-unavailable-1648z.json).
No live firmware status query was possible; the last verified A/B profiles
remain the earlier radio-off rawburst 0.1.3 / TX 0.1.18 profiles. Offset
placement remains **NOT-RUN** pending fresh A/B identity. The Pico/ESP8285 is
not planned; its USB cable remains free.

Added `summarize_code_geometry`, a hash-validating 56-capture matched-run
analyzer, and an independent standard-library scalar verifier. The analysis
checks payload/receipt/run-order hashes, CAP20 CRC/count/guard/overrun/off-state
flags, source-status references, and all 28 matched pairs. Full host suite:
577 tests passed in 139.339 seconds. The independent verifier passed with zero
numeric difference over all 56 captures and 28 pairs. See the [method](../docs/rawburst-code-geometry.md),
[analysis](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json)
and [verification receipt](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry-verification.json).

Board A source-on/off median circularity is 0.858574 (13/14 active records
defined) / 0.045766; Board C is 0.458086 / 0.034314 (14/14 active records
defined). Circularity is higher in 12/14 pairs per receiver. One A active
record has zero centered variance; no A/B endpoint codes occur. These are
post-hoc code-domain descriptions and do not change the registered matched
receiver **INCONCLUSIVE** result. No calibrated RF or sample-clock conclusion
follows.

Hosted qualification for geometry-analysis commit [`fa91590`](https://github.com/techrote/SDR8266/commit/fa915904f21d2b166471d26464f4317f9ff5515b) passed both `host-windows` and `firmware` on [push run 46466964492](https://github.com/techrote/SDR8266/actions/runs/46466964492) and [PR run 46466985225](https://github.com/techrote/SDR8266/actions/runs/46466985225).

Next executable physical step when fresh CH340 boards return: status-identify
Board A and Board B by firmware/profile, install and readback-verify the pinned
RX 0.1.6 / TX 0.1.20 images, recheck centered/radio-off/gate-off state, generate
and commit the selector-aware preregistration, then run the existing bounded
32-capture offset-placement controller with its 2,500 µs admission rule and
restore both boards. Board C stays excluded from that run. If ESP8266 ports
remain absent, continue offline work without operating COM16/COM27 or the Pico.
