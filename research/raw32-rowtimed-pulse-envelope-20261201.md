# Row-timed bounded-source screen — 2026-12-01

## Status

This is the selected ESP8266 physical experiment after the matched RAW32
microblock screen failed to establish source attribution and TX021/TX022 showed
that full-record response alone did not answer whether individual acquisition
rows follow the source gate pattern. The implementation and target builds are
complete locally. **Physical execution is NOT-RUN**: the last available
status-only A/B/C preflight is older than the 30-minute freeze limit, so it must
not be used to create a run plan. The expired collection is retained for
historical review at [`collection.json`](../evidence/physical/raw32-pulse-envelope-preflight-20261201T175309Z/collection.json)
with its per-board receipts in the same directory.

The Pico/ESP8285 specimen is outside the experiment; its cable is free. S3
devices and ports are excluded.

## Question and fixed design

For each matched receiver (Board A and Board C), do signed-10-bit code-domain
q64 values from complete 64-word receiver capture transactions fall inside the
observed software-time envelopes of the transmitter's gate-on windows more
often or at higher median magnitude than the transmitter's in-train gaps? Do
the within-bank on-minus-gap medians exceed source-off and ARM-only
pseudo-schedule controls in the same receiver/block?

The fixed schedule has four blocks. Each block contains one bank for every
Board A/Board C × source-off/ARM-only/bounded-active cell, shuffled from the
frozen seed. A whole 32-row bank is the replicate; rows remain nested
observations. There are 24 banks total, with no replacements or retries.

Each receiver bank contains 32 rows × 64 packed words. Row targets begin 1,000
µs after BANKSTART and repeat every 3,000 µs. The target records `micros()` at
the row transaction start and immediately after hardware DONE. Analysis
computes one signed-10-bit q64 per row as `sqrt(mean(I²+Q²))/512` and uses the
complete firmware transaction interval for software-time classification.
That interval is not the PHY sample aperture.

The source image is TX 0.1.24, centered on channel 1 / nominal 2412 MHz, with
the fixed ASK/APWR codes 63/32 and tone k=0. A bounded-active bank has four
10 ms gate-on windows separated by 10 ms gate-off gaps (70 ms from first
through last edge), with a 100 ms hard stop. The transmitter starts radio-off,
requires the explicit host confirmation flag for START, and is stopped and
verified off after the pattern. APWR/ASK values are uncalibrated codes.

The source and receiver `micros()` clocks are fitted separately to host
monotonic time using three binary SYNC exchanges before and after every bank.
The accepted map envelope is at most 1.25 ms per device and 2.5 ms combined.
These are empirical envelopes from observed exchange times and fit residuals,
not formal guarantees against unobserved transport asymmetry or nonlinear
clock drift. Analysis therefore calls rows `inside-observed-on-envelope` or
`inside-observed-gap-envelope`; those labels are conditional on the affine
clock maps and empirical envelopes.

For controls, the active bank's actual host TX START command-write offset from
its receiver BANKSTART receipt is applied to the matching control bank's
BANKSTART receipt. This matches Windows sleep/dispatch delay across each
receiver/block rather than assuming that the requested 2 ms minimum is the
realized start delay. Active TX START must be no earlier than BANKSTART + 2 ms;
its gate-on readback acknowledgement must arrive within 15 ms of BANKSTART.
This is host ordering and firmware register-state timing, not an RF edge.

## Frozen interpretation and stop rules

Each of the 24 banks must have at least four rows inside the observed on
envelope and four inside the observed gap envelope. Each of the four pulses
and three in-train gaps must have at least one row inside its corresponding
envelope. A failure yields **INCONCLUSIVE-TIMING-COVERAGE**, not a weaker
analysis. Coverage is interpreted after the complete, valid, fixed schedule;
it does not interrupt later scheduled banks and does not permit replacements.
For each receiver, the descriptive source-association screen passes
only if active on-minus-gap median q64 is positive and exceeds both matched
control contrasts in at least three of four blocks. This is a descriptive
screen, not a significance test.

A pre-run deterministic boundary check found a legal case that misses one
pulse's coverage. With TX START at +2 ms, first gate epoch at +6.2 ms, the
fourth rising edge 2 ms late, and a 100 µs write/readback bracket, that pulse
spans +68.2 to +76.2 ms. At the maximum 1.25 ms map envelope on each device,
only about +70.7 to +73.7 ms can contain a definitely-on complete row. The
adjacent legal row starts are +70 ms and +74 ms when one row is 1 ms late, so
neither clears the bound. This is a derived timing example, not a physical
observation; the other pulse rows may still pass. The fixed outcome remains
`INCONCLUSIVE-TIMING-COVERAGE` without replacements or post-result threshold
changes.

Acquisition integrity, transmitter firmware state/stop, timing coverage,
source association, and calibrated interpretation are separate gates. Runtime
stop criteria are identity/profile mismatch, failed row or artifact integrity,
late/overlapping edge bracket, missing/wrong acknowledgement, incomplete trace,
exceeded clock envelope, or failed safe-off. Row-coverage minima are a fixed
post-run interpretation gate: after each valid bank, continue the preassigned
balanced schedule even if later analysis finds insufficient coverage. Report
`INCONCLUSIVE-TIMING-COVERAGE`; never retry or replace a bank. Restore all three
boards to the frozen exact application images and verify all radios off.

## Implementation and local verification

- Receiver BANK32-0.1.1 image: 291,440 bytes,
  SHA-256 `F5D973742DFC2D864A743F60BA489C0650D0271A16E713D9693DCB39E8F63E13`;
  640-byte timestamped row metadata and static SRAM-map qualification PASS.
- Transmitter TX 0.1.24 image: 291,664 bytes,
  SHA-256 `5768271EC72EF8C480143101326C64ED1D5AE28D65EBD26BDFCE670C4F8A737F`;
  bounded write/readback edge brackets and binary 9-byte SYNC protocol build
  qualification PASS.
- The preregistration binds both target receipts to raw worktree hashes of
  their exact source and PlatformIO configuration. The runner rechecks those
  bindings and the TX SYNC response layout before any flash attempt. A
  post-bank receipt checkpoint failure has a terminal `RUNNER-FAIL` outcome
  and still goes through restoration.
- An independent re-audit found and prompted correction of the control timing
  anchor. A replay fixture now injects 2 ms of host start delay and verifies
  that matched pseudo-schedules use the realized delay. It also checks that
  affine-clock classifications are explicitly labeled as empirical.
- Local hosted qualification, fresh A/B/C identity preflight, immutable plan
  freeze, one-shot run, exact-image restoration, independent raw-file replay,
  and final radio-off verification remain to be completed in that order.

Target builds are compile evidence only. No image in this batch has been
flashed and no bounded-active event has been sent. The method does not
calibrate the nominal 40 MS/s sample scale, RF frequency, RF power, spectrum,
sensitivity, or compliance and does not establish generic I/Q demodulation.
