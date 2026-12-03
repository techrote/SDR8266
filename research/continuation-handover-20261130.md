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

## Active continuation — RAW32 full-word diagnostic — 2026-11-30 18:28 UTC

The current coherent implementation batch is the opt-in rawburst 0.1.7 full-word
capture path and a six-capture balanced Board A/C test of whether bits 20–31
retain the known pre-capture `0x5AA` sentinel under matched receiver settings.
Those bits remain opaque. The scientific output is descriptive per-capture
match fraction, histogram and bit counts; no sample-width, source-attribution,
RF-amplitude or sample-clock claim is registered. Firmware build/map identity
is recorded above and in [the RAW32 evidence index](../docs/EVIDENCE.md).

The host pipeline now includes distinct privacy-preserving CH340 hardware-ID
fingerprints in the frozen preregistration, identity-gated status preflight and
final receiver OFF / source ESTOP attempts, A-then-C installation, capture and
independent byte-level verification, separate write/readback restoration, and
a separate session-closure verifier. Initial profile failure stays FAIL if
safe-off succeeds. Each later operation verifies the preregistered port to
fingerprint mapping before opening a device. The independent verifier checks
the 1-based capture sequence and recomputes sidecar payload hash/length from the
raw bytes. Focused host tests passed 59/59; the full repository suite, compile
checks, reproducible target build, hosted CI, commit/push and issue/PR updates
are still pending.

Physical acquisition remains **NOT-RUN**. The latest metadata-only enumeration
at 17:35 UTC found only COM16/COM27, both excluded S3 USB interfaces. Neither
was opened. No ESP8266 CH340 endpoint was available, so no fresh status, reset,
flash, capture or RF stimulus occurred in this turn. The current live A/B/C
firmware state is **UNVERIFIED**; last status-only profiles are the 17:21
receipts and the availability record is
[here](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1735Z.json).
The RAW32 preregistration is not frozen until new A/B/C status/off receipts are
collected. Board A and C must retain distinct profiles before ordered install;
Board B remains the bounded source and must end ESTOP/radio-off. The Pico W /
ESP8285 is not planned and its cable remains free; no S3 work is in scope.

An independent offline DSP continuation is underway on separate files. It will
adjudicate whether the existing 24-record RX-LO single-tone fit is edge-limited
because its current search starts at one cycle per record. It must preserve the
registered **INCONCLUSIVE** outcome and report only sample-domain model
comparisons. Next primary actions are finish the focused workflow audit, run the
full host suite and RAW32 firmware/map build, then commit/push the code/evidence
batch and update issue #1 and Draft/HOLD PR #16. When the boards return, first
reidentify all three ESP8266 devices and confirm their off profiles; freeze the
preregistration before any flashing or source event.

## Active continuation — RAW32 verification and sub-cycle model review — 2026-11-30 19:02 UTC

Current batch is ESP8266-only. The latest metadata-only availability receipt is
[`availability-unavailable-20261130T1848Z.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1848Z.json): only excluded COM16/COM27 S3 interfaces (`303A:1001`) were enumerated; neither endpoint was opened. No CH340 ESP8266 interface appeared. Full PNP instance suffixes were not retained. Current live Board A/B/C firmware state is **UNVERIFIED**. Last status-only profiles remain the 17:21 receipts in the same batch folder: A rawburst 0.1.3 / 80 MHz / 115200, B TX 0.1.18 / 80 MHz, C rawburst 0.1.5 / 160 MHz / 460800; all then reported radio off.

The fixed `0x5AA` rawburst 0.1.7 full-word batch remains **NOT-FROZEN** and **NOT-RUN** until fresh A/B/C status receipts can bind the three CH340 hardware-ID fingerprints. It uses A/C matched 80 MHz / 115200 receivers, A,C,C,A,A,C order, one bounded 30 ms Board B source event per capture, separate count/CRC/sequence/guard/overrun, source stop and radio-off gates, then exact A/C flash restoration with readback hashes. No run plan should be generated from the stale 17:21 profiles.

The identity-gated preflight records initial profile checks separately from a final A/C OFF and B ESTOP closure. If Ctrl+C lands during one stop call, its serial context unwinds; the same identity is checked and that board gets one retry. Both attempts are recorded. The collection remains **FAIL** if an interruption occurred, even when the retry verifies radio-off. Full suite and firmware/map checks pass after this change.

Offline CAP20 work is complete in [`rawburst-subcycle-model-review-20261130.json`](../evidence/offline/rawburst-subcycle-model-review-20261130.json), generated by [`analyze_rawburst_subcycle.py`](../tools/analyze_rawburst_subcycle.py). It verifies all 24 payload/sidecar/run-order bindings and compares DC-only, complex trend and signed `±1/N` tone fits with four contiguous held-out blocks and identifiability diagnostics. A standard-library scalar grid reproduces selected vectorized values within `6.49e-15`; six synthetic tests cover tone sign, drift, noise, DC, out-of-range frequency and invalid inputs. At requested RX `-6`, four active records show tone/trend median residual fractions `0.0989/0.4025` and tone held-out error `0.116×` trend. At `+6/+12`, fitted tones are nearly DC with median Gram condition about `318,729`; all-active median held-out tone/trend ratio is `1.00002`. The registered RX-LO result remains **INCONCLUSIVE**. See [`docs/rawburst-subcycle-model.md`](../docs/rawburst-subcycle-model.md).

The regenerated sub-cycle artifact SHA-256 is `F81C6F9644C93F612E9CD68BD89BA123F2AD3C227828D321C2A9478461A9BCC8` and binds the corrected sources after whitespace cleanup.

The full local suite passes **612 tests**. Python compileall, direct analyzer help, and `git diff --check` pass. Rawburst 0.1.7 rebuild reproduces 284,752-byte image SHA-256 `B579104F60A5313AF76B18C4BE9662209272DCC9D02E7D3B4FF2087147A8F022`; linked map PASS has ELF SHA-256 `1C5F3445E35A4F028F7890469CB82557F77612CA760A8AC446F58C3C9F089F6A`, 8,192-byte buffer at `0x3FFE8000`, 64-byte guard, and saved-copy/heap placement.

After the fixed-sentinel 0.1.7 batch is physically restored, the leading representation follow-up is a distinct rawburst 0.1.8 profile with allowlisted `0x5AA`/`0xA55` upper-bit prefill selection and trailer echo, followed by a balanced pattern × source-on/off screen. Do not change 0.1.7 while this prerequisite is incomplete. That later profile needs separate source/build/map hashes, command and analyzer schemas, synthetic tests and preregistration. It has not been implemented. The optional Pico W / ESP8285 is not planned; its USB cable remains free. No S3 work is in scope.

Commit [`66f93ec`](https://github.com/techrote/SDR8266/commit/66f93ec12db76609c18bf66e0326d63599c35993) is pushed. Hosted qualification passed both jobs on [run 46490016075](https://github.com/techrote/SDR8266/actions/runs/46490016075). The campaign issue and PR are updated: [issue #1](https://github.com/techrote/SDR8266/issues/1#issuecomment-7288743329) and [PR #16](https://github.com/techrote/SDR8266/pull/16#issuecomment-7288743822). PR #16 remains Draft/HOLD; no merge. The next physical action is wait for fresh CH340 enumeration, reidentify all three ESP8266s, and confirm radio-off profiles before generating a preregistration or performing any flash/source event.

## Availability recheck — 2026-11-30 19:11 UTC

A new metadata-only Windows serial inventory found only COM16 and COM27 with
VID:PID `303A:1001`, both excluded S3 interfaces. Neither endpoint was opened;
no CH340/ESP8266 endpoint was present. The sanitized
[receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1911Z.json)
records zero serial queries, resets, flashes, captures or source commands. No
Pico access occurred. Current Board A/B/C live firmware remains
**UNVERIFIED**, and the fixed-sentinel RAW32 profile remains **NOT-FROZEN** and
**NOT-RUN**. The Pico cable is available; current continuation work is on the
ESP8266 repository and offline tools. When devices enumerate, reidentify all
three CH340 boards and collect fresh status/off receipts before preregistration
or any install/source event.

## Offline RAW32 spreadsheet exporter — 2026-11-30 19:20 UTC

The new [RAW32 CSV exporter](../tools/export_rawburst_raw32_csv.py), implemented in [rawburst_raw32_csv.py](../python/sdr8266/rawburst_raw32_csv.py), writes one spreadsheet row per validated full-word capture sample. It retains the exact 32-bit word in decimal and hex, signed A/B, dimensionless I/Q, opaque upper-12-bit values, and the exact 0x5AA match flag. The .csv.json companion binds payload, source capture receipt and CSV hashes, reports profile/rate basis without claiming physical sample rate or calibrated RF amplitude, and omits chip/flash IDs and UART transcripts. Existing outputs are preserved unless --force is used. See [export instructions](../docs/rawburst-csv-export.md).

Focused export tests passed 4/4. The complete local suite passed **616 tests**; Python compileall, direct CLI help, and git diff --check passed. No hardware was opened, reset, flashed or transmitted to by this host-only implementation.

The independent PHY re-audit verified the pinned local libphy.a hash 6320879D112258C817C0E9825B9C19A15B8F4711448FEB89B4D8FD29E48780E5 and symbol placement for ram_rxiq_get_mis; its callback table slot is invoked by SDK and ROM cover helpers. The ABI, argument meanings, timing requirements and side effects remain unknown. Do not call the function from application firmware with guessed arguments. The six-capture 0.1.7 sentinel batch remains the immediate physical candidate and still needs fresh A/B/C identity and radio-off receipts. After it is completed and restored, the preferred next experiment is a distinct 0.1.8 two-pattern (0x5AA/0xA55) by source-state screen with trailer echo and a balanced schedule; it needs separate firmware, build/map receipts, host schema, tests and preregistration.

Latest availability remains the 19:11 UTC metadata-only receipt: excluded COM16/COM27 S3 interfaces only, no CH340 candidate, no endpoint opened. Live Board A/B/C firmware remains **UNVERIFIED**; 0.1.7 is **NOT-FROZEN** and **NOT-RUN**. The Pico remains unused and its cable is free.

## Direct RAW32 replay in the Windows Workbench — 2026-11-30 19:37 UTC

Commit bda1536 adds a .raw32 file filter and routes selection through read_raw32(). The reader enforces rawburst 0.1.7 profile, full-word CRC/hash/length, capture-end count/guard and radio-off gates before the Workbench replaces its current sample buffer. Successful replay is labeled RAW32 CAPTURE REPLAY; the receipt remains available in detailed diagnostics and the nominal sample rate stays explicitly assumed. A failed open preserves the prior samples, metadata, rate, selection generation, origin and receipt. See the [CSV/replay guide](../docs/rawburst-csv-export.md).

Verification: **618 tests pass**; focused Workbench input/state checks pass 12/12, layout-policy checks pass 3/3, compileall and diff checks pass. The real Tk geometry qualification passed at 1180x760 and 900x580 with controls fitting and minimum plot sizes 1164x544 and 884x364 pixels. Its [receipt](../evidence/ui/workbench-layout-20261130T193629Z.json) records no serial port or audio use and CAP20 replay at the assumed 40 MS/s rate. The receipt tests CAP20 replay/geometry; RAW32 selection and failure isolation are covered by the UI-state tests.

The latest physical availability receipt remains [19:11 UTC](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1911Z.json). Only excluded S3 interfaces appeared; no CH340 ESP8266 port was present. The authorized Board A/B/C live firmware state remains **UNVERIFIED**, and fixed-sentinel 0.1.7 remains **NOT-FROZEN** and **NOT-RUN**. The Pico remains untouched and its cable is free.

## Current active continuation — RAW32 physical batch complete — 2026-11-30 20:09 UTC

The earlier availability-only state above is superseded by the fresh identity-
gated work at 19:47 UTC. Boards A/B/C were reidentified through their frozen
CH340 fingerprints: A COM21 rawburst 0.1.3 / 80 MHz / 115200 / off; B COM24 TX
0.1.18 / 80 MHz / off; C COM12 rawburst 0.1.5 / 160 MHz / 460800 / off. An
additional CH340 at COM28 was left unopened and unassigned. The optional Pico
was not accessed; its cable is free. No S3 endpoint was opened.

The frozen six-capture matched-receiver RAW32 experiment completed in
[`run-001`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001/)
after its preflight and preregistration were committed. Boards A and C ran the
same 0.1.7 / 80 MHz / 115200 receiver profile. Captures passed all count, CRC,
guard, overrun, source-stop and radio-off integrity gates in balanced
`A,C,C,A,A,C` order. Every capture had 0/2,048 upper-12-bit matches to the
prefilled `0x5AA`; all 2,048 upper-12 values were `0x003`. This is a
**DESCRIPTIVE_ONLY** result: no source-off sham was included, so source
association is **NOT-QUALIFIED**. The upper bits, nominal 40 MS/s scale and RF
output remain uninterpreted and uncalibrated.

The frozen restoration command's receipt is **FAIL** for A because firmware
0.1.3 does not report `serial_baud`; the command gate nevertheless required
that field. Its write verification and temporary full-image readback completed
before the status gate, but the failing receipt did not retain their digest.
This failure is preserved at
[`restoration.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/restoration.json).
A separate recovery then restored A's exact 284,304-byte preregistered image
(SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`),
records 115200 as the host INFO probe rate rather than a firmware claim, and
passes the independent recovery verifier. C's exact 284,288-byte restoration
was already verified. Final recovery status shows A/C on their preflight images
and A/B/C all radio off:
[recovery receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/recovery-20261130T200659Z.json),
[independent verification](../evidence/physical/esp8266-raw32-matched-receivers-20261130/recovery-verification-v4.json).

The first invocation of the recovery helper stopped in prereq code with
`module 'install_raw32_matched_receivers' has no attribute '_ports_from_plan'`
before any flash or status operation; the unused call was removed before the
single successful recovery run.

See the [full physical report](raw32-matched-receiver-batch-20261130.md).
The next implementation candidate is a separate two-pattern (`0x5AA` /
`0xA55`) RAW32 profile with trailer echo and a balanced source-on/source-off
schedule. It must establish source-state behavior without treating host command
cadence as RF sample timing. Continue on ESP8266; no Pico or S3 work is active.

## Resumed implementation — RAW32 0.1.8 prefill screen frozen — 2026-11-30 21:50 UTC

This update supersedes the preceding 19:11 availability note and the older
“0.1.8 candidate” queue. The 0.1.7 physical result is complete and preserved
in [the six-capture report](raw32-matched-receiver-batch-20261130.md): all six
captures had 0/2,048 matches to prefill `0x5AA`, upper bits were `0x003`, and
that run had no source-off control. The two-pattern screen therefore addresses
an unanswered buffer-selection question; source-on/off histogram distance
remains descriptive and cannot establish source attribution.

Implementation commit [`efab782`](https://github.com/techrote/SDR8266/commit/efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a)
adds an isolated rawburst 0.1.8 firmware image, strict host adapter, frozen
schedule generator, runner, analyzer, restoration and independent-verification
tools. Review corrections validate every evidence path before device work,
bind the image and PlatformIO hashes to the full source manifest, require all
24 implementation hashes, check every recorded device identity, and let
restoration proceed independently per positively identified board. A restore
without a complete run-order is labeled `RESTORED-UNVERIFIED`.

The pinned target build and linked map both pass. The image is 285,472 bytes,
SHA-256 `D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`,
built cleanly from `efab782`; the 8,192-byte capture area, 64-byte guard,
saved copy and heap placement pass the linker-map gate. The preregistration is
frozen as `NOT-RUN`, SHA-256
`0D05AB026DCCD829AD5123FB65ECC326AF7F62B0E73E50B13670B8E3A916C92A`.
It fixes 32 captures in four blocks, with 16 adjacent matched off/on pairs,
counterbalanced pair order, two receivers (A/C), complementary `0x5AA` /
`0xA55` prefills, and at most sixteen explicit 30 ms Board B events. The
pattern-follow effect gates, integrity gates, source-state controls and
interpretation boundaries are in the preregistration and
[batch note](rawburst018-prefill-screen-20261130.md).

Fresh status-only preflight at 21:29:27 UTC reidentified all three devices by
their CH340 fingerprints: A COM21 rawburst 0.1.3 / 80 MHz / 115200, B COM24 TX
0.1.18 / 80 MHz / 115200, and C COM12 rawburst 0.1.5 / 160 MHz / 460800. All
were centered and radio off; B shutdown checks passed. COM28 was unassigned and
unopened. The source commit, target image, map/build receipts, preflight and
preregistration are prepared for publication. **No firmware was installed and
no custom source event occurred in this batch yet.** Acquisition remains
**NOT-RUN** until these frozen files are committed and pushed, CI qualifies the
revision, and the three identities are rechecked immediately before install.

Verification to date: 661 repository unittest tests passed, Python compileall
and `git diff --check` passed, and the isolated 0.1.8 target rebuilt. This is
software/build evidence, not target execution or RF/sample calibration. The
Pico/ESP8285 remained untouched and its cable is available; S3 devices remain
outside scope.

## Active continuation — 0.1.8 prefill batch re-frozen — 2026-11-30 22:04 UTC

This section supersedes the 21:50 freeze note. The source change is only the
0.1.8 CI workflow; no firmware source or profile changed. Commit `f08393b`
fixed the initial CI artifact collision with `--force`, but Actions then
exposed that explicit relative output paths cannot be recorded relative to the
absolute repository root. Commit [`3474d94`](https://github.com/techrote/SDR8266/commit/3474d94fbc4d9a2cf0cdd4291f662723e457c826)
uses the receipt tool's in-repository defaults. The dedicated Windows/firmware
0.1.8 workflow passes on run 6; the wider repository host job passes and its
firmware matrix was still running at 22:04 UTC.
The wider firmware matrix subsequently completed successfully on run 291.

A fresh status-only probe at 22:00:03 UTC confirmed A/COM21 rawburst 0.1.3 / 80
MHz / 115200 / centered / off; B/COM24 TX 0.1.18 / 80 MHz / centered / off
with shutdown checks; and C/COM12 rawburst 0.1.5 / 160 MHz / 460800 / centered
/ off. All three CH340 identities matched the previous A/B/C assignments.
COM28 remains unassigned and unopened. No flash or source event has occurred.
The Pico cable remains free; no Pico or S3 operation occurred.

The current preregistration is
[`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json),
SHA-256 `89D1F15A62A198A5D5BD722CF2E9A4CA90ADCFD2A7C7EDAE0F15EBB6279CB53A`.
Its direct source/artifact/preflight validation passes without opening a
device. The older `preregistration.json` remains superseded because its
workflow source hash predates the final CI source. Commit/push the current
plan, wait for relevant hosted qualification, re-enumerate and compare A/B/C
CH340 fingerprints, then run install → 32-capture screen → fixed analysis →
exact A/C restore → independent restoration verification. On early runner
failure with no `run-order.json`, restore without `--run-order` and retain
`RESTORED-UNVERIFIED`; if the installation receipt is absent, do not run.

After this batch, prioritize a small source-window overlap gate: query Board
B's TX gate immediately after the RAW32 header and before payload drain. Keep
acquisition integrity, gate overlap and sample association as separate
outcomes. This is a hypothesis-driven next candidate, not evidence that the
current 30 ms source window was missed.

## Active continuation — 0.1.8 timing-contract correction — 2026-11-30 22:22 UTC

The `03c8baa` preregistration was committed/pushed and both hosted workflows
passed. Immediate live identity/source/hash validation passed. A/C then flashed
the exact 0.1.8 target and full image readbacks matched. The frozen schedule
stopped at sequence 1 (C, bounded-active) before any capture payload was
accepted: `RAW32 timing counters are out of the expected bounded range`.
The run receipt says 0/32 complete, `FAIL`, all-board safe-off PASS; preserve it
unchanged at [`run-0.1.8-screen-01/run-order.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-01/run-order.json).

Exact A/C restores passed write verification and full image readback to
0.1.3/0.1.5. The recovery receipt is `RESTORED-UNVERIFIED` only because the run
was incomplete. Independent status-only postflight at 22:20 UTC passes A/B/C
profiles centered/off; no further source event was issued. COM28 remains
unassigned. Pico cable remains free; Pico and S3 untouched.

Diagnosis from source (counter value itself not recorded): firmware 0.1.8
starts the command-to-capture CCOUNT after full line reception and prefill-token
validation, before sample-count parsing, and includes the 2,048-word prefill
write/readback. The host parser incorrectly
carried over the older `<80,000`-cycle cap. The fix now validates the 0.1.8
field as a positive uint32 diagnostic, retains the cap for earlier timed
firmware, and makes no change to the registered pattern gates. Targeted tests
54/54 and full suite 663/663 pass; compileall and diff checks pass. Firmware
image/map are unchanged. Commit this correction, wait for both hosted workflows,
generate/commit a replacement preregistration from a fresh off-state preflight,
recheck live identities, and use distinct install/run/restore paths. Do not
analyze the failed run or restart its schedule.

## Active continuation — resumed identity check — 2026-11-30 22:38 UTC

After the intentional pause, CH340 enumeration again found COM12/COM21/COM24
plus unassigned COM28. Fresh status-only identification at 22:37:52Z passed:
A COM21/rawburst 0.1.3, B COM24/fixed TX 0.1.18, C COM12/rawburst 0.1.5;
their fingerprints match the established A/B/C identities and all three end
centered/stopped and radio off. The [preflight collection](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2237Z/)
is the source for the replacement preregistration. No firmware was installed
and no RF stimulus was issued during this check.

## Active continuation — replacement prefill plan frozen — 2026-11-30 22:50 UTC

Correction commit [`0b6629a`](https://github.com/techrote/SDR8266/commit/0b6629a513b08ac2f8b47fdc38f2265a9ba31570)
contains the failed first attempt, full restoration evidence, fresh 22:37
status-only A/B/C preflight, version-specific timing parser fix, tests, and
operator instructions. Local validation: 663/663 tests, compileall and diff
checks pass. Hosted focused 0.1.8 qualification
[46530201694](https://github.com/techrote/SDR8266/actions/runs/46530201694) and
full repository qualification
[46530201754](https://github.com/techrote/SDR8266/actions/runs/46530201754) pass.

Replacement plan
[`preregistration-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json)
has SHA-256 `073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`.
Direct non-hardware validation passes: all 32 rows, source hashes, firmware and
restore artifacts, linked map, and 22:37 preflight collection/individual hashes
match. It remains **NOT-RUN**. Commit and qualify it; before installation, rerun
live fingerprint/profile/off checks. Use `installation-20261130T2237Z.json`,
`run-0.1.8-screen-02/`, and a distinct 2237Z restoration receipt. The exact
first run and recovery remain immutable. No second installation or source
transmission has occurred.

The current 22:37 preflight showed A COM21/rawburst 0.1.3/80 MHz/115200,
B COM24/TX 0.1.18/80 MHz/115200, C COM12/rawburst 0.1.5/160 MHz/460800;
all identified and off. COM28 remains unassigned/unopened. Pico and S3 devices
remain outside scope. The next research candidate after the physical batch is a
receiver PREPARE/READY then explicit GO handshake so the source starts after
prefill readback; it must not claim RF/sample overlap from host timing alone.

## Active continuation — 0.1.8 physical screen complete; lower-word follow-up — 2026-11-30 23:18 UTC

The 2237Z replacement plan has now completed 32/32 captures. Acquisition
integrity and final safe-off **PASS**; the frozen prefill-follow gate is
**FAIL**. Every capture's upper bits were `0x003`, so all four pattern-follow
cells scored 0.0. The corrected run-order SHA-256 is
`8C54A26F3712286E3EA32EC25AEE1F66DE2CE1BEACAB134FB965317F10A1822C`; the
target image remains `D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`.
The run-order binds the installation, fixed plan, source manifest and all 32
payload/sidecar hashes.

Separate new host tool `tools/analyze_rawburst018_low20_posthoc.py` and module
`python/sdr8266/rawburst018_low20.py` independently revalidate payload length,
SHA-256, CRC-32, sidecars, prefill readbacks, source gate/stop receipts and the
registered analysis. Its machine result is
`evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json`,
SHA-256 `7C0497E636883619A789B0B6D35D91BEAE5F9FD5243777641A60715D0FD214CE`.
Lower-20 signed A/B code-norm RMS was higher in all 16 active/off pairs,
median `82.6423×`, range `13.3724×`–`155.2052×`; A and C each had 8/8 higher
pairs. This is **POST-HOC / EXPLORATORY**, not a revised prefill result or
confirmatory source-attribution PASS. All RF-amplitude, ADC-voltage, sample-
clock and exact RF/sample-overlap interpretations remain uncalibrated.

Restoration and independent verification both **PASS**. Board C's first
restored-profile query at 115200 timed out; the recorded retry at 460800
identified rawburst 0.1.5, then exact image readback passed. Fresh preflight
`preflight-20261130T2312Z` SHA-256
`F9B1F23529E7D36AE578DFCFFB8C54620C547B8F7FAD222E3B5721271A29E4C3` passed
A/COM21 rawburst 0.1.3 / 80 MHz / 115200, B/COM24 TX 0.1.18 / 80 MHz / 115200,
and C/COM12 rawburst 0.1.5 / 160 MHz / 460800; all centered/stopped and
radio-off. COM28 remains unassigned/unopened. No Pico or S3 operation occurred.

Next batch: implement a hash-checked, smaller independent source-state screen
with one fixed prefill, four matched off/on pairs per receiver, a predeclared
lower-20 code-norm response gate, balanced event/control order, and independent
restoration. Build the gate margin into the runner before any physical event.
The PREPARE/READY→GO firmware handshake remains a useful separate candidate;
this run's residual gate and CCOUNT observations do not support claiming the
30 ms window was missed. Run four focused tests currently pass for the new host
analyzer; run the full local suite, compileall and diff checks before commit.

## Active continuation — fresh status-only reconciliation — 2026-11-30 23:37 UTC

After the completed 0.1.8 run, fresh CH340 fingerprints again map A/COM21,
B/COM24 and C/COM12; distinct COM28 remains unassigned and unopened. The
status-only [preflight collection](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2336Z/collection.json)
passes all three expected firmware identities/profiles, centered/stopped state
and radio-off checks (SHA-256
`7A41FC29B22F52200DEFBFC63AAB47F2C0F99B94D3AB6C49981AFFEEE6184EC0`). No
capture or RF stimulus occurred. Pico and S3 remain untouched/out of scope.

The uncommitted batch is the completed 0.1.8 physical evidence plus a
hash-validating exploratory lower-20 analyzer and tests. The registered
prefill gate remains FAIL; the 16/16 lower-word active/off result is
post-hoc. The independent audit confirmed the metric math. Its identified
schedule/sidecar provenance gap is closed with hash-bound cross-checks, exact
implementation hashes and tamper tests; six focused tests pass. The full
local qualification passes 669 tests, compileall for `python/`, `tests/` and
`tools/`, CLI help and `git diff --check`. Next: commit and push this evidence
batch, wait for hosted qualification, and report it on issue #1 and Draft/HOLD
PR #16. The next implementation candidate is a separate receiver
PREPARE/READY→one-shot GO protocol, followed by a smaller preregistered
lower-word source-state replication. Use one fixed prefill, balanced order,
independent A/C pairs, a conservative source-margin admission gate, and exact
restoration. Treat the current signal as commanded-source-state association;
the 0.1.8 timing makes temporal overlap plausible but does not establish exact
RF/sample overlap or calibrated RF emission.

## Active continuation — 0.1.9 READY/GO probe setup failure and correction — 2026-12-01 01:55 UTC

This section supersedes the earlier 0.1.9 **NOT-RUN / awaiting CI** status
above. Dedicated and full hosted CI passed on `94e0d70`, as did local build
receipt image validation. The frozen plan
[`preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preregistration.json)
remains unchanged with its original 16-capture schedule and metric.

Installation on A/C passed exact 287,216-byte image write verification and
readback (`286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`);
all three boards were radio-off. Attempt 1 stopped at the runner's first
negative-protocol PREPARE with `ERR RAW32 PREPARE failed radio_off=1`: 0/16
captures, no completed protocol probe, no valid GO, and no source event.
`run/run-order.json` hash is
`C8B5D0219693521D4DD24AF75AEDBEFF66F9895181AEB17211C20E00A0849E28`.

Exact A/0.1.3 and C/0.1.5 app images were restored and fully read back; final
A/B/C safe-off passed. Recovery is **RESTORED-UNVERIFIED** because acquisition
was incomplete. See
[`research/rawburst019-ready-go-20261201.md`](rawburst019-ready-go-20261201.md)
and [RX physical report](../docs/RX-PHYSICAL-TEST.md).

Source diagnosis: `probe_rawburst019_rejections()` sent PREPARE while the
receiver remained off. Firmware requires `rxReady`, set only by `INIT`; the
generic `radio_off=1` error confirms safe-off but not which guard returned
false, so `rxReady=false` is an inference from the recorded status and exact
host command path. The host probe has been corrected to INIT and verify
channel-1 RX-idle before each of its two PREPAREs, including reinitialization
after the wrong-token path. A regression test verifies both transitions and
final off state. Local verification now passes 713 tests, compileall and
`git diff --check`; this correction is not yet committed or hosted-qualified.

Fresh 01:55 UTC status-only reidentification passed A/COM21 rawburst 0.1.3,
B/COM24 TX 0.1.18, and C/COM12 rawburst 0.1.5 centered/stopped and radio-off.
The collection is
[`preflight-init-fix-20261201T0154Z`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preflight-init-fix-20261201T0154Z/collection.json),
SHA-256 `85BC74742C2F839BD2CA66EB4A46B5C4629D2F61B119DA273E85655CD34BB69E`.
COM28 was enumerated but unassigned and unopened. No Pico/ESP8285 or S3 device
was accessed. Next: commit/push and hosted-qualify the probe correction; freeze
a separate plan against this fresh preflight and its new implementation
hashes; commit/qualify it; then run a distinct install/run/restore attempt.
Never reuse or modify Attempt 1 receipts.

## Active continuation — Attempt 2 plan frozen — 2026-12-01 02:03 UTC

The corrected probe regression is committed and pushed through `959a9b9`.
An independent read-only audit found no blocker: each negative PREPARE follows
`INIT 1 0` and centered channel-1 RX-idle status, each invalid GO is followed
by verified radio-off, the second PREPARE is reinitialized, and no valid GO or
source-port access exists in the probe. Local full suite passes 713 tests;
compileall and diff checks pass. Hosted qualification for the current head is
still queued.

Attempt 2 is frozen separately at
[`attempt-02/preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/preregistration.json),
SHA-256 `CF2A394076BD1A0DAC8040F2075BBC025C035102B8E8BD3F7CE23349C08A9CBA`.
It binds the new host implementation to the 01:55 UTC restored-device
preflight (SHA-256
`85BC74742C2F839BD2CA66EB4A46B5C4629D2F61B119DA273E85655CD34BB69E`). Offline
installer and runner validation pass for the 16-row schedule, identities and
source hashes. The fixed analysis, thresholds and stop criteria exactly match
the original plan. The original Attempt 1 plan and failed run remain immutable.

Next: commit the new plan and procedure update, let the current relevant hosted
qualification complete, then qualify the plan commit before using the installer
on A/C. Run Attempt 2 once; always restore exact A/C app images and verify
all-board safe-off. Board states after Attempt 1 are A/COM21 rawburst 0.1.3,
B/COM24 TX 0.1.18, C/COM12 rawburst 0.1.5, centered/stopped and radio-off.
COM28 was left unopened. Pico/ESP8285 and S3 devices remain untouched/out of
scope.

## Active continuation — Attempt 2 failure, Attempt 3 frozen — 2026-12-01 02:27 UTC

Exact head `f8a65f24d17faa36b5485c9511e797a488adc4e4` passed the full PR
qualification and dedicated 0.1.9 qualification before physical work. Fresh
status-only checks reidentified A/COM21 at rawburst 0.1.3, B/COM24 at TX
0.1.18 and C/COM12 at rawburst 0.1.5, all centered/stopped and radio-off.
COM28 remained unassigned and unopened; S3/Pico ports were not opened.

Attempt 2 installed 0.1.9 on A/C with exact 287,216-byte image readback. The
first scheduled C/B1 active capture passed capture-level count/CRC/hash,
guard/outside, unwritten/overrun and receiver-off checks. One explicit 30 ms
Board B event passed live gate admission and normal stop/shutdown. The run
stopped 1/16 at `RAW32 0.1.9 device identity omits its READY/GO lease
capability`; root cause is that `rawburst_capture.py` omitted the advertised
`raw32_prepare_go` and `raw32_ready_lease_ms` fields from `device`. The
[immutable run-order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/run/run-order.json)
is **FAIL**; no pair completed and no registered scientific metric was
analyzed. The source stop receipt passed; no independent RF output was measured.

Exact prior A/C app images passed write verification and full readback. The
restoration receipt is **RESTORED-UNVERIFIED** because acquisition was
incomplete; restored profile/safe-off checks passed, followed by independent
status-only A/B/C postflight PASS with all radios off. See the [Attempt 2
postflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/postflight/)
and [batch report](rawburst019-ready-go-20261201.md).

The shared receipt serializer now preserves both 0.1.9 capabilities, and the
synthetic full READY/GO capture test validates `read_raw32()`. Local 713-test
suite, compileall and diff check pass. Attempt 3 is frozen separately at
[`attempt-03/preregistration.json`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preregistration.json),
SHA-256 `950FCFA7D104C655CF9F6952E9AC9E958A1A983178C7C3BB06628F4F22378092`.
Its new status-only collection is
[`preflight-20261201T0226Z`](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preflight-20261201T0226Z/collection.json),
SHA-256 `1B680ED2B0642B7D4F95EF1A347B95373F42962DDD13087D7C5AC8FD99D109C7`.
It retains the original 16-row schedule, score and stop rules; only the
preflight and host source hashes differ. The plan remains **NOT-RUN** pending
commit and hosted qualification. Next: qualify this head, execute Attempt 3
once, restore A/C unconditionally, then update Issue #1 and Draft/HOLD PR #16.

## Active continuation — Attempt 3 closed; host gate fix and RAW32 spectrum tool — 2026-12-01

Current committed base is `31a5d01d29c3ffceb6fa4a59f7bde2da7954907f` on
`campaign/initial-implementation`. Local changes include a runner condition
fix and regression, a strict-replay offline RAW32 spectrum module/CLI/tests,
updated research/docs, and Attempt 3 machine receipts. Review `git status`
before adding work; the failed attempt's receipts and prior plans are
immutable.

**Device ownership/state:** root owns the three authorized ESP8266 boards;
no subagent accessed serial hardware. Attempt 3 restoration finished at
02:41 UTC with exact A/0.1.3 and C/0.1.5 app-image readback/profile checks and
all-board radio-off checks passing. Verified profile record: A/COM21 rawburst
0.1.3 at 115200; B/COM24 TX 0.1.18; C/COM12 rawburst 0.1.5 at 460800; all
radio-off. Reidentify by USB fingerprint at next preflight. COM28 remained
unassigned/unopened. No S3/Pico/ESP8285 operation.

**Attempt 3:** frozen plan SHA
`950FCFA7D104C655CF9F6952E9AC9E958A1A983178C7C3BB06628F4F22378092`; exact
source head at physical execution was `31a5d01...`. Installation passed.
The first scheduled C/B1 active capture passed strict replay, READY/GO,
payload integrity, guard/overrun/unwritten, receiver-off, source gate and
normal stop. The host then rejected the correct active `source_off_control`
marker due an equality check inside the OR rejection predicate: 0/16 rows,
zero completed pairs, scientific result **NOT-ANALYZED**. One valid 30 ms
source event and one valid GO occurred. Capture SHA
`EC080CF29C758D39F9000712D8C74B6A127A6EEDA6BCACF25B42FC8B15EAE3A6`; receipt
SHA `9E60F9DAE55A598D7D84BEA30B72FBED94A801F5D9387800CD52243C1B705EE5`.
`attempt-03/results.md` contains the detailed result and restoration hashes.

The decoded complex code in that active capture is constant across 2,048
samples. The descriptive spectrum report records zero mean-removed Hann AC
bins/RMS and DC `−0.5 + 0.5j` in normalized uncalibrated code units; this does
not establish RF absence or explain the constant data. The new
`tools/analyze_raw32_spectrum.py` accepts only strict replay-valid payloads,
defaults to cycles/sample, and creates an Hz axis only from a marked explicit
scale. Its report avoids a largest-bin claim for a zero spectrum.

The runner now checks the active/source-off marker against the scheduled
condition, with tests for both correct markers and mismatches. Attempt 3 is
immutable and must never be rerun. Rerun the full unittest suite, compileall
and diff checks on the complete local batch, then commit, push and wait for
full plus dedicated RAW32 hosted qualification. Use the independent R&D notes
to select the next bounded batch; obtain a fresh status-only preflight and a
new preregistration tied to committed hashes before further receiver install
or source transmission. Update issue #1 and Draft/HOLD PR #16 after the next
coherent result. Do not merge.

## Pre-run continuation snapshot — 2026-12-01 03:59 UTC — superseded

This was the active pre-run record at 03:59 UTC. Its run-not-yet-started
status is superseded by the 04:46 UTC closeout below; retain the snapshot as
execution plan history.

**Objective / experiment:** advance the strict-replay RAW32 spectrum tool and
run the preregistered eight-capture Board C acquisition diagnostic. It compares
code statistics for requested RX offsets 0 and +12 with two adjacent,
counterbalanced source-off/bounded-active pairs per offset. +12 is exploratory,
not a validated positive control. Its active-record consistency screen is
reported separately; a low +12 control floor cannot suppress a centered PASS.
The four source events are each bounded to 30 ms. This is a descriptive
code-domain screen, not RF detection, significance or calibration. Attempt 3's
16-row plan and failure remain closed and immutable.

**Device ownership and latest verified state:** root owns only ESP8266 Boards
A/B/C. Status-only preflight passed at 03:46 UTC: A/COM21 rawburst 0.1.3 /
80 MHz / 115200, B/COM24 TX 0.1.18 stopped, C/COM12 rawburst 0.1.5 /
160 MHz / 460800; all radios off. Exact USB fingerprints match the durable
baseline. COM28 was enumerated as unassigned and unopened. This preflight used
no capture or RF stimulus. No S3/Pico/ESP8285 endpoint has been operated in
this continuation; the Pico remains available to another agent. Installation
and runner tools will repeat live identity/profile checks before acquisition.

**Current artifacts:** branch `campaign/initial-implementation`, base/head
`0db9d1c1520f4153c31c34aa743a137c39490dd0`, PR #16 remains open Draft/HOLD.
The attempt-01 candidate (plan SHA
`E7B138FE616ACDCFADE959A00F8CE47EA75F9FCBD43CB4C5BC092E64570EE269`) and
attempt-02 candidate (SHA
`C1F235805B440E6499DD72C989548F335E5A10E9FBDEA205C5DA46E15F13BCF2`) are
retained as superseded **NOT-RUN** history. The current attempt-03 plan is
**NOT-RUN**, SHA
`D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`, and
offline plan validation passes. No install, capture or source event has
occurred for this diagnostic.

**Completed software outcome:** fixed the Attempt 3 active/control marker bug;
added strict replay-only RAW32 spectrum analysis; and added the fixed-seed
diagnostic, plan validation, Board-C-only install, one-shot runner, analyzer and
recovery-safe restoration path. An independent review exposed the invalid
positive-control assumption and a cross-offset disposition coupling; both are
corrected with regressions. All 736 repository `unittest` tests pass;
`compileall`, `git diff --check` and exact attempt-03 plan validation pass.
Commit `0db9d1c` is hosted-qualified; these new corrections, plan and records
are still uncommitted and require their own hosted qualification.

**Next executable sequence:** stage and review the complete source/docs/evidence
batch; commit and push; wait for full repository and dedicated RAW32 hosted
checks. If all pass, run the Board-C-only install and frozen eight-row schedule
once, stopping at the first failure. Regardless of runner outcome, restore
exact C rawburst 0.1.5 / 160 MHz / 460800 and verify A/B/C radio-off before
analysis. Never retry a row. Update issue #1 and PR #16 with the result while
keeping PR #16 Draft/HOLD; do not merge. Keep COM28, all S3 interfaces and the
Pico/ESP8285 closed.

## Active continuation record — 2026-12-01 05:05 UTC

**Objective / completed batch:** implement and execute the first corrected
RAW32 0.1.9 Board C acquisition diagnostic. The final frozen plan at
[`attempt-03/preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json)
has SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`.
Its immutable `NOT-RUN` value is the pre-execution field; the physical and
analysis receipts below record the completed work.

**Device ownership and verified state:** root operated only the three
ESP8266 boards. Board A / COM21 is rawburst 0.1.3 / 80 MHz / 115200; Board B /
COM24 is TX 0.1.18, centered, stopped; Board C / COM12 is rawburst 0.1.5 /
160 MHz / 460800. The restoration receipt verifies all three radios off and
the exact C app-image readback (not a full-flash restore). The Pico cable was
not used; no Pico/ESP8285 or S3 endpoint was opened. COM28 was not opened.

**Completed result:** 8/8 finite captures passed acquisition-integrity gates.
Four bounded 30 ms Board B events passed gate/admission/stop checks; wrong
nonce, expired lease and duplicate-token checks passed. Both the centered and
exploratory +12 matched active/off code-domain RMS screens passed, two pairs
each. Ratios: 8.1108, 52.6146, 102.7373 and 152.0727. Centered active RMS
varied from 0.03927 to 0.19194. This is one Board C/image and two pairs per
condition; it does not establish calibrated RF detection/output, sample-clock
measurement, exact RF overlap, generic I/Q validation or independent receiver
replication. Source-off firmware status does not characterize ambient RF.

**Independent verification:**
[`tools/verify_rawburst019_acqdiag.py`](../tools/verify_rawburst019_acqdiag.py)
uses only the Python standard library and does not import the primary replay
or analyzer. Its
[final receipt](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json)
binds the exact plan, source/build hashes, A/B/C identities/profiles, contained
paths, eight payload/sidecar CRC/SHA chains, independently decoded metrics,
registered pair/offset screens, analysis summaries, restoration and final
radio-off state. Maximum primary-versus-independent metric difference was
`0.0`.

An independent audit found that the first verifier draft rejected `NaN` but
accepted JSON exponent overflow such as `1e999` as infinity. The final parser
rejects all non-finite parsed floats; source admission now requires integer
microsecond margins and the fixed 10,000 us requirement. The recorded receipts
contain finite integers, all pairs still verify, and the regenerated final
receipt SHA-256 is
`49706E8661D7226F095CFC9EE40A75CDF80587D0F01EE15141F299AE42A1B3AE`.

Primary evidence:
[installation](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/installation.json),
[run order](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json)
(SHA-256 `4E1FBEAB9AF9BCC28CC00A1632F65CA38F8F80438005DE21A156281B1F412AC1`),
[analysis](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json)
(SHA-256 `79E8411C0C3EB2B9823F9B1B1185073D2B28725EFAF7362F186389BCFFD1A111`),
[restoration](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json)
(SHA-256 `D2B2EBA342BBD171C6CE9E4323658C55272D78E80808C4C0A1B63580F4447F78`),
and [independent verification](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json).
The separate 16-row READY/GO failure remains under
`rawburst-0.1.9-ready-go-20261201/attempt-03/`; do not conflate the trees.

**Current artifacts and immediate work:** closeout commit
[`45cb341`](https://github.com/techrote/SDR8266/commit/45cb3418b3b8c6f0232f3f9e2be7f9babd2928df)
is pushed to `campaign/initial-implementation`; PR #16 remains open
Draft/HOLD. The full suite passes 741 tests; compileall, targeted verifier
tests and `git diff --check` pass. All six hosted jobs pass: [full push](https://github.com/techrote/SDR8266/actions/runs/46579858947),
[full PR](https://github.com/techrote/SDR8266/actions/runs/46579866040),
[0.1.9 push](https://github.com/techrote/SDR8266/actions/runs/46579858751),
[0.1.9 PR](https://github.com/techrote/SDR8266/actions/runs/46579865934),
[0.1.8 push](https://github.com/techrote/SDR8266/actions/runs/46579858977), and
[0.1.8 PR](https://github.com/techrote/SDR8266/actions/runs/46579865912). Update
issue #1 and PR #16 with this closeout while preserving Draft/HOLD. Do not
merge.

**Next candidate:** centered-only 8-capture Board A/C replication on identical
RAW32 0.1.9 / 80 MHz / 115200 receiver profiles, Board B TX 0.1.18 centered;
two adjacent source-off/active pairs per receiver, balanced order, receiver
order A→C then C→A, at most four 30 ms windows. Require both controls above
0.001 RMS and both active/off ratios >=3 per receiver; cross-receiver PASS
only if both A and C pass. Report each pair because Board C centered active
RMS varied ~4.9x. Earlier 0.1.8 ratios are post-hoc. This candidate needs a
versioned multi-receiver schema/tool path, fresh status-only identity checks,
new preregistration/evidence paths, exact A 0.1.3 and C 0.1.5 app-image
restores, and final all-board off verification. Existing ESP8266 authorization
applies; all S3/Pico/ESP8285 interfaces remain closed.

## Active continuation — matched A/C v2 implementation — 2026-12-01 06:11 UTC

**Current mission:** implement and run the centered-only matched Board A/C
replication described above. The base v2 implementation commit is pushed; the
safety-audit correction is committed locally as `62ed21c` and awaits push/hosted
qualification. Its plan is still **NOT-FROZEN / NOT-RUN**. Do not reuse the
03:46 single-board preflight, the prior attempt-03 plan, or its evidence
directory.

**Protocol frozen in software:** Boards A and C will use identical RAW32 0.1.9
/ 80 MHz / 115200 settings. Board B remains TX 0.1.18 at requested offset 0.
Each receiver gets two adjacent source-off/active pairs, one active-first and
one off-first, in schedule A-P1, C-P1, C-P2, A-P2. The eight-capture run allows
at most four commanded 30 ms channel-1 gate pulses. Board B separately reports
a 100 ms ESP8266 SDK timer callback deadline as a software gate-off fallback;
this is not a hardware-timed guarantee or an RF-duration measurement. Both
values are frozen and the exact start receipt is checked. Per receiver, both
source-off mean-removed RMS values must be above 0.001 and both active/off
ratios must be at least 3. A receiver control-floor miss is **INCONCLUSIVE**
for that pair; cross-receiver PASS requires both A and C to pass. The method
measures commanded-source-state association in lower-20 sample-code RMS, not
calibrated RF detection, output, sample rate, exact overlap or generic
complex-I/Q behavior.

**Device state / scope:** last physical closeout at 04:46 UTC restored Board C
to exact rawburst 0.1.5 / 160 MHz / 460800 baud app image; Board A remained
rawburst 0.1.3 / 80 MHz / 115200; Board B remained TX 0.1.18 stopped. All three
radios were verified off. No fresh device query has occurred for v2. Reidentify
the three ESP8266 boards and collect new status-only A/B/C receipts after
hosted software qualification. Do not open or operate any S3 or Pico/ESP8285
endpoint.

**Implementation:** preregistration validates a <=30-minute v2-path preflight,
durable USB fingerprints, baseline profiles, exact A/C restore images, target
image/map/build receipts, output confinement and all code hashes. Separate
install/run/analyze/restore tools bind receipts and stop on first row failure;
the standard-library verifier independently decodes RAW32 lower-20 signed
fields, checks payload/CRC/READY/END/guard and TX stop evidence, and recomputes
the pair and receiver results without pooling. The runner distinguishes
attempted active rows from accepted source-start/gate/stop/post-capture-off
receipts. A methods audit found checkpoint writes could block final safe-off;
install/run now safe-off before the terminal checkpoint, and restore continues
exact A/C image restores and final safe-off across checkpoint-write failures
while reporting a non-PASS evidence result.

**Local verification:** the corrected v2 code passes 39 focused tests and the
full suite passes 780 tests in 64.379 s; compileall and selected CLI help pass.
These are host-only results. Base commit `4863a40` passed all hosted checks. The corrected
duration-schema code is not yet committed or hosted-qualified.

**Next executable sequence:** push `62ed21c` on `campaign/initial-implementation`
and wait for full and RAW32 hosted jobs. If they pass, reidentify A/B/C, run
`tools/prepare_raw32_preflight.py` into a new v2 evidence path, generate the
unique plan with `tools/preregister_rawburst019_acqdiag_v2.py`, validate and
commit/push it, then wait for hosted plan checks. Only then install the target
on A/C and run the eight frozen rows once. Regardless of run PASS/FAIL or
interrupt, use the v2 restorer on exact A 0.1.3 and C 0.1.5 images, then verify
all three radios off before analysis. Never retry a capture row. After analysis
and independent verification, update ROADMAP, RX report, Evidence index, this
handover, issue #1 and PR #16; keep PR #16 Draft/HOLD and do not merge.

**Next implementation candidate after this batch:** duration-aware Windows
audio replay for finite captures. Convert with a documented anti-alias filter
to a standard output rate while preserving input sample duration; mark very
short records **TOO-SHORT** instead of padding them into apparent playback, and
carry measured-versus-assumed input-rate status into WAV metadata and the UI.

## Active continuation — fresh A/C status and v2 plan — 2026-12-01 06:24 UTC

**Objective:** complete the matched centered Board A/C RAW32 0.1.9 replication
screen, then choose one next implementation from the evidence. Historical
S3, Pico/ESP8285 and other repository tasks are out of this active scope.

**Repository:** `campaign/initial-implementation` was clean at `65c329f`
before the current v2 validation fixes; that commit is pushed and its 12 PR
#16 checks pass. PR #16 remains open Draft/HOLD. Current local edits fix the
exact target image path check and make the preregistration freshness timestamp
deterministic. A first plan attempt surfaced the exact errors `build receipt
image name differs for rx-rawburst-raw32-prepare-go-0.1.9` and, after that
fix, `frozen plan differs from current preflight, sources, artifacts or fixed
design`; a 34 ms recomputation difference in age metadata caused the latter.
Both causes are fixed and covered by tests. The failed generated draft was
discarded before it was frozen or used.

**Current physical identities and state:** current CH340 candidates matched
saved fingerprints as Board A/COM21, Board B/COM24, Board C/COM12; COM28 is an
unassigned CH340 and was not opened. Fresh status-only preflight at
[`preflight-20261201T0618Z`](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json)
reports A rawburst 0.1.3 / 80 MHz / 115200, B stopped TX 0.1.18, C rawburst
0.1.5 / 160 MHz / 460800 and all radios off. No A/C flash, capture or source
event occurred. The Pico and S3 endpoints were not opened or operated.

**Experiment and plan:** the fixed v2 protocol gives each receiver two
adjacent source-off/active pairs, counterbalances pair order, and allows four
commanded 30 ms Board B gate events. The separate 100 ms SDK timer deadline is
a firmware software fallback, not a hardware-timed RF duration bound. Each
receiver independently needs both off controls above 0.001 RMS and both
active/off ratios >=3.0; no cross-board pooling. The current
[`preregistration.json`](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json)
is **NOT-RUN**, hashes to `DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C`,
and validates against the fresh preflight.

**Next executable step:** run full local tests and compile/help checks, finish
the independent duration-aware audio host implementation in parallel, then
commit the v2 preregistration fix, all preflight/plan evidence and relevant
docs. Push and wait for the plan's hosted qualification. Re-enumerate CH340s
and recheck the frozen A/B/C fingerprint map immediately before install; stop
if mappings change. Install and run the eight-row schedule once, restore exact
A 0.1.3/C 0.1.5 app images after any outcome, verify A/B/C all-off, then analyze
and independently verify. Do not use COM28. Update issue #1 and PR #16 after
the completed evidence-bearing batch; keep the PR Draft/HOLD.

**Following research candidate:** after the physical result, assess strict
within-record persistence/coherence on the exact eight RAW32 payloads, using
four fixed 512-sample segments per capture and keeping each receiver and pair
separate. Existing multi-lag and segmented-spectrum references can answer
whether a whole-record code RMS contrast is sustained or transient; do not
claim RF causality, calibrated rate/amplitude or generic I/Q semantics.

## Active continuation — v2 physical closeout and offline follow-ons — 2026-12-01 06:53 UTC

This record supersedes the 06:24 v2 pre-run status above. The frozen matched
A/C RAW32 0.1.9 run is **COMPLETE**, not awaiting more physical work. No Pico
use is planned in this batch; its USB cable is free. No S3 or Pico/ESP8285
endpoint was accessed.

**Repo and branch:** `campaign/initial-implementation`, pushed base `b28a242`
(`Freeze matched RAW32 A/C v2 plan`). PR #16 remains open Draft/HOLD. Local
uncommitted work currently contains the post-run independent-verifier
correction and tests, physical installation/run/analysis/restoration receipts,
the duration-aware audio work, and the current persistence-analysis output as
it becomes available. Preserve those scopes in separate coherent commits.

**Experiment and scientific outcome:** the fixed schedule A-P1, C-P1, C-P2,
A-P2 completed 8/8, four bounded 30 ms commanded pulses total. Acquisition
integrity, source-state, gate/admission/stop and protocol rejection gates
passed. The registered per-pair code-domain outcome is **FAIL**: A-P1 3.67523,
C-P1 21.15882 and A-P2 104.89826 pass; C-P2 is 0.0 because the active record
has zero mean-removed RMS. Its source-off control is 0.00478317. The primary
analysis disposition stays **FAIL**; do not pool captures, change the gate, or
reinterpret zero code RMS as RF absence.

**Independent replay correction:** frozen plan SHA-256
`DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C` pins the
pre-run verifier hash `7B41BF1CF31299913172279EF5AB24B1478E8EC07F92BA7B3A79ECF90FEC87DD`.
After the run, its independent verifier incorrectly equated run-order labels
1–8 with boot-local RAW32 token sequence. The plan and payloads remain
unchanged. The corrected verifier hash is
`4EBA91343560CE0E4FB057DDBB814ED2FF5857405774002601123ECD33747308`; its
replay receipt is **PASS**, SHA-256
`96EEED9B4F428137F2D64A2CFC9D9FC5D32728942821681694C8D5ADA4BE9168`, with
maximum primary-vs-independent metric difference `0.0` and scientific
disposition **FAIL**. The separate [batch report](rawburst019-acqdiag-v2-20261201.md)
records the exact four verifier mismatch errors, causes and corrections.

**Verified hardware state after restoration:** A/COM21 rawburst 0.1.3 /
80 MHz / 115200; B/COM24 TX 0.1.18 stopped; C/COM12 rawburst 0.1.5 /
160 MHz / 460800. The restoration receipt records exact A/C application-image
readback and all A/B/C radios off. This was app-image restoration, not a
full-flash restore. There has been no hardware operation after that verified
closeout.

**Independent host implementation, uncommitted:** duration-aware audio replay
now has a configurable 0–60,000 ms minimum duration control (default 250 ms),
and DSP resampling rejects kernels above 16,385 taps before allocation. The
focused DSP/Workbench suite passes 32 tests. Workbench layout geometry passes
at 1180×760 and 900×580 without opening serial or audio. The strict offline
persistence analyzer also passes 8/8 replayed captures: its separate receipt
(`28F65B5B8A26706D78F8BAC1B5FBBF520443B898C387D871B3237C52D167E8C8`) shows
C-P2 active capture 5 constant in all four 512-sample windows, while its paired
source-off record varies in all four. It uses no threshold and leaves the
registered scientific **FAIL** unchanged.

**Next executable action:** run the full repository test suite, compileall,
audio synthetic qualification and diff checks; the audio qualification docs
now describe the configurable threshold, kernel bound and measured window
geometry. Then commit the
physical closeout/verifier plus persistence analyzer, and commit host audio as
a separate batch. Push and wait for hosted checks before updating issue #1 and
PR #16; keep PR #16 Draft/HOLD. The next physical candidate is a four-pair
Board C repeat with the same pair gate and counterbalanced source-off/active
order. Freeze it under a new plan and qualify it before any capture or TX; begin
with fresh fingerprinted status-only identification of A/B/C.

## Resume update — Board C session crossover — 2026-12-01 08:30 UTC

This current scope contains only the three authorized ESP8266 boards. The
historical S3 and hybrid inventory above is retained as dated evidence; no S3
or Pico/ESP8285 endpoint was opened or operated in this batch. The Pico is not
planned for current work and its cable is free.

**Hardware:** saved USB fingerprints and fresh status checks mapped A/COM21,
B/COM24 and C/COM12. COM28 is an unmatched CH340 and was not opened. A is
rawburst 0.1.3 / 80 MHz / 115200 off; B is stopped TX 0.1.18 off; C is restored
to rawburst 0.1.5 / 160 MHz / 460800 off. Exact C app-image readback and final
A/B/C safe-off passed. No full-flash restore was performed.

**Completed physical batch:** frozen plan
`evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/preregistration.json`
is SHA-256 `EB59787B703F5B1061A19582FA1D0A1AE18A1FB8147504AC4A73F0B99A962EF6`.
It completed eight captures: two paired bounded-active/source-off comparisons
for each of fresh-open-per-capture and persistent-open-session. Four bounded
30 ms source events were used. Acquisition integrity, firmware source-state,
the boot/session sequence manipulation and restoration all passed. The
preregistered complex mean-magnitude direction gate passed in all four pairs.
Exact constant lower-20 records were not reproduced (0/4 per mode); the
persistent active P1 still had only 8 distinct words and a 1,300-sample
identical run. With two pairs per mode and descriptive-only counts, the
connection-mode effect remains **INCONCLUSIVE**. The [detailed report](rawburst019-bootmode-crossover-20261201.md)
links every receipt and interpretation limit.

**Corrections:** the frozen verifier source remains unchanged at its plan hash.
Its run first exposed absolute-path/basename, cumulative-vs-block open count,
and summary-schema comparisons. The supplemental verifier resolved paths to
the exact payload rows, checked counts by scope and compared the summary
field-by-field. The frozen analyzer omitted `pair_order` in its capture
summary; its supplemental wrapper propagated that planned label without
changing metrics. Both exact original errors and source hashes are in the
independent verification and analysis receipts. The raw captures, plan and
primary metric were not edited.

**Offline batch:** the six-ledger endpoint audit replayed 122 RAW32/CAP20
records; its descriptive limits remain in
[`rawburst019-endpoint-corpus-20261201.md`](rawburst019-endpoint-corpus-20261201.md).
The separate DSP specialist added two-sided Welch PSD and an explicit-rate
capture CLI with six synthetic/reference tests; it does not calibrate sample
rate. A read-only audit also found the runner's fresh-block counter would be
wrong if a future randomized plan places the persistent block first. The
current frozen order is fresh first and its counts pass. Keep the completed
plan sources unchanged; fix the latent case in a new runner version before any
future plan.

**Repo and delivery:** branch `campaign/initial-implementation`, base
`2d01aba`. Run the integrated suite after seven new verifier/analyzer
regression tests, compileall and diff checks; then review, commit and push the
coherent code/evidence batch. Wait for hosted qualification and update issue #1
and Draft/HOLD PR #16. Do not merge. The next physical candidate is a separate
Board B armed-but-never-started control, requiring explicit gate/clock-off
checks, no TX START, a fresh fixed plan and final A/B/C off verification.

## Continuation refresh — 2026-12-01 09:30 UTC

The completed Board C crossover remains 8/8 with its preregistered active/off
mean-magnitude gate **PASS** in all four pairs, exact constant records
**NOT-REPRODUCED**, connection-mode effect **INCONCLUSIVE**, and exact C 0.1.5
app-image restoration plus A/B/C radio-off **PASS**. The final
[machine receipt](../evidence/derived/rawburst019-endpoint-corpus-20261201T0826Z.json)
link is corrected. The independent Welch host analysis requires an explicit
rate and makes no sample-clock calibration claim.

The versioned RAWBURST runner/preregistration path fixes block-local counters
for both randomized block orders, pins its selected local workflow sources,
rejects v1/v2 plan substitution, and now attempts fingerprint-bound safe-off
if a supported identified board is active before install. The completed local
suite passes 863 tests; compileall and selected CLI help checks pass.

TX 0.1.21 is built and image-validated at SHA-256
`21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`, but it
has not been flashed. ARM status records the tone-gate register readback and
the ROM TX-clock disable call as issued. The clock has no independent readback;
the ARM condition enters `WIFI_STA`, so it is not an RF-off sham. Current
Board B remains TX 0.1.18, last verified stopped/radio-off at 08:29 UTC; all
three ESP8266 boards have had no physical operation since restoration.

Implementation/evidence commit `73b02cb` is local on
`campaign/initial-implementation`; push and hosted qualification are pending.
The staged diff check has one intentional blank-at-EOF warning in a source file
whose exact hash is frozen by the completed plan; other files pass. After hosted
qualification, update issue #1 and Draft/HOLD PR #16. Before any arm-only
physical follow-up, build a new pinned host controller
and frozen source-off/arm-only/bounded-active plan for TX 0.1.21, then perform a
fresh A/B/C identity/status check and record verified restoration and all-board
radio-off. No S3 or Pico/ESP8285 operation is in scope; the Pico cable remains
free.
