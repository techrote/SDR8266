# RAW32 bank pulse-envelope follow-up — 2026-12-01

**Status: source-off prerequisite PASS / design recommendation only / NOT-PREREGISTERED / NOT-RUN.**
The corrected single-bank `BANK32-0.1.0` smoke passed on Board C after exact
app-image restoration and all-board safe-off. Its integrity/runtime result is
recorded in [the dated report](raw32-bank-smoke-20261201.md). This proposal
remains design-only and does not authorize or schedule a source-on run by
itself.

## Question

After the bank smoke passes, test whether 64-word RAW32 rows follow the existing
four-pulse toneburst envelope, rather than merely recording elevated activity
somewhere in a full capture. The short-window analysis is descriptive. Existing
full-record `q=0.16` classification is not qualified on 64-word rows, and the
exploratory synthetic phase-grid `r ≥ 0.65` screen has null counterexamples.

## What prior evidence answers

TX021 and TX022 show the fixed full-record code-domain `q=0.16` screen separates
their bounded-active and source-off captures under their exact settings. TX021
microblocks show descriptive active/control differences in 64-word q
summaries. None labels those short rows against individual transmitter pulse
and gap intervals, and none executes the new bank runtime. Absolute RF output,
sample rate and cross-board RF timing remain uncalibrated.

## Candidate bounded protocol

After the source-off smoke and exact receiver restoration, freshly fingerprint
all three ESP8266 boards and freeze a 24-bank run: 12 banks each on receivers A
and C; four source-radio-off, four PHY-prepared gate-off, and four bounded-active
rows per receiver. Interleave receiver and condition order. For each of eight
active rows, Board B emits the existing fixed four-pulse 10 ms on / 10 ms gap
pattern. Enforce the firmware's 100 ms event timeout and cap nominal gate-on
time at 320 ms aggregate. No retries or replacement rows.

Keep these gates independent:

- Acquisition integrity: bank handshake and lease, row count/status/markers,
  metadata and payload CRCs, guard/outside checks, lateness bound, bank end, and
  independent final receiver radio-off INFO.
- Source state: operator-started event only, expected ACK and gate readback,
  complete `TX_BURST_TIMING` trace, source stop/timeout, shutdown checks, and
  final source radio-off INFO. PHY-prepared gate-off is not a verified RF-off
  sham.
- Analysis: retain each bank as the replicate; report its full q64 row sequence
  and fixed pulse/gap contrast descriptively. The existing phase-grid score may
  also be reported as exploratory. Do not apply full-record `q=0.16` or
  `r ≥ 0.65` as a confirmation threshold on bank rows.
- Closeout: restore exact A/B/C application images and verify all three radios
  off. Stop at the first invalid capture or source trace.

## Required host implementation

The existing `capture_raw32_bank.py` opens one receiver and returns after the
bank is complete. Implement a small dual-serial runner only after the source-off
smoke passes. It should prepare the receiver, issue GO, start the bounded source
event promptly, collect both full streams without crossing their control/data
protocols, and bind both device identities and all timing lines into a receipt.
Host write times and each board's local CPU timestamps may describe software
ordering; they do not create a shared RF/sample clock or identify RF edges.

## Prior-art sources reviewed

- `research/tx022-matched-receivers-results-20261201.md`
- `research/tx021-raw32-microblock-reanalysis-20261201.md`
- `research/tx021-short-burst-template-score-20261201.md`
- `research/rawburst-snapshot-bank-design-20261201.md`
- `docs/ROADMAP.md`
- Relevant bank receiver and TX timing firmware/host parsers

Machine records include `evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/analysis.json`,
`evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json`,
`evidence/derived/raw32-microblocks-tx021-20261201.json`, and
`evidence/derived/tx021-burst-template-score-20261201.json`. The recommendation
was independently produced by a read-only metastudy; no hardware or serial
ports were used.
