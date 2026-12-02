# Format-agnostic RAW32 word inspection — 2026-12-02

## Question and scope

The firmware transports each saved 32-bit word unchanged, but the capture
producer and word meaning remain unresolved. The existing replay path converts
low-word fields under a pinned upstream signed-10 convention; that convention
is useful for testing, but is not an ESP8266 format specification. This
inspector adds an independent way to examine the bytes without adopting a
lane, ADC, I/Q, timing, or calibration interpretation.

The input is one or more `.raw32` files with their adjacent
`.capture.json` receipts. The normal RAW32 replay validator must pass first;
the inspector then re-reads and hashes the exact payload and receipt to detect
a change between validation and word extraction.

## Implementation

- [`python/sdr8266/raw32_inspector.py`](../python/sdr8266/raw32_inspector.py)
  retains each little-endian 32-bit transport word and reports a sorted exact
  word histogram, set counts and adjacent-index transitions for bits 0–31,
  repeated-word runs, and pairwise empirical word-distribution contrasts. It
  accepts up to 64 captures per batch and exposes each pair's firmware-profile
  match and limited source-control-flag match.
- [`tools/inspect_raw32_words.py`](../tools/inspect_raw32_words.py) emits the
  report as JSON. It refuses to overwrite an existing report without
  `--force`, and never allows the output path to replace an input payload or
  capture receipt.
- [`tests/test_raw32_inspector.py`](../tests/test_raw32_inspector.py) covers
  little-endian word preservation, exact histograms, bit-plane counts,
  repeated runs, pairwise total variation, duplicate-file disclosure, and
  tampered-payload rejection.

The pairwise total-variation value compares normalized exact-word histograms.
It does not align word positions; bits use LSB-first indexing, and transition
counts refer only to adjacent word indices in the file. Each capture is the
replicate unit. Pairs are generated mechanically; matching firmware and the
recorded source-control flags do not establish that all acquisition settings
match. No threshold or RF/source classification is applied. The report
intentionally omits the user-supplied sample-rate field.

Example on Windows:

```powershell
.\.venv\Scripts\python.exe tools\inspect_raw32_words.py `
  evidence\physical\run-a\capture-01.raw32 `
  evidence\physical\run-a\capture-02.raw32 `
  --output evidence\derived\run-a-word-inspection.json
```

Use `--force` only when replacing a report file; input payloads and receipts
are protected from becoming output destinations.

## Retrospective application to the acquisition diagnostic v2 run

The tool processed all eight validated 2,048-word captures in
[`rawburst-0.1.9-acqdiag-v2-20261201`](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/).
The machine report is
[`raw32-word-inspection-acqdiag-v2-20261201.json`](../evidence/derived/raw32-word-inspection-acqdiag-v2-20261201.json).
It was generated at 2026-12-02 16:41:00 UTC and has SHA-256
`E9F45C88A93AFC25BB29FD6823E8DF1B092B693A8CA7628D6F5129B4DA395059`.
The report binds inspector module SHA-256
`B582250BAF286171E3241E96867CA68E23B4C01F534C92A5F248AA50553F4A68` and
RAW32 replay-validator SHA-256
`68536BF9F37A659A66C9AB2CFBA30105151EA331D1A3DB7DF41CECD6CFF0DDDA`.
All eight records show bits 20 and 21 set for every word, with bits 22–31
clear. Thus the observed upper-word pattern is `0x003` throughout this run;
this reproduces the prior upper-bit observation and does not identify those
bits' purpose.

The format-agnostic run summary also shows the already-known capture
heterogeneity directly in complete-word terms:

| Receiver and condition | Distinct words | Longest equal-word run |
| --- | ---: | ---: |
| A bounded-active, capture 01 | 361 | 887 |
| A source-off, capture 02 | 1,891 | 2 |
| C source-off, capture 03 | 72 | 3 |
| C bounded-active, capture 04 | 139 | 72 |
| C bounded-active, capture 05 | 1 | 2,048 |
| C source-off, capture 06 | 95 | 3 |
| A source-off, capture 07 | 99 | 5 |
| A bounded-active, capture 08 | 359 | 675 |

One C active capture is constant across the complete record, consistent with
the preserved persistence diagnostic. Other active and source-off records vary
widely. This does not distinguish a receiver state change, source association,
ambient conditions, or acquisition behavior. The original scientific gate
result remains unchanged; this is a retrospective descriptive computation,
not new physical evidence.

The report was independently recomputed from the eight source payloads and
sidecars with a standard-library-only script. Hashes, CRCs, exact histograms,
all bit-plane counts/transitions, run summaries, and all 28 pairwise metrics
matched with zero differences. The capture/source match flags also matched
their receipts. The original analysis and independent verifier remain **FAIL**.
Seven focused inspector tests and the complete **1,455-test** repository suite
pass; `compileall` passes. The CLI help and payload/receipt output-collision
guard also pass.

## Physical state and next experiment

After the boards were reconnected, the fresh
[status/off preflight](../evidence/physical/raw32-gain-step-20261202/preflight-user-reconnect-20261202T162646Z/collection.json)
at 2026-12-02 16:26:56 UTC matched the saved A/B/C identities to COM21/COM24/
COM12 and verified RAWBURST 0.1.3 on A, stopped TX 0.1.18 on B, RAWBURST 0.1.5
on C, and radio-off state on all three. COM28 remained unmatched and unopened.
No capture, flash, or RF stimulus was used in that check.

The existing 36-bank gain/source comparison remains **NOT-RUN** until the
measured fixed-layout record is available. Reidentify and refresh all three
status/off checks after the layout is recorded and within the plan's freshness
window; do not infer geometry from prior runs. When that physical batch is
completed, run this inspector on its RAW32 captures as a separate descriptive
view while preserving endpoint and source-association gates independently.

## Continuation selection update — 2026-12-02 17:21 UTC

A focused read-only audit of the retained pilots and crossover implementation
found that the 48-bank A/C receiver-by-position crossover is the most direct
next experiment for source attribution. The 24-bank pilot remains **FAIL**
under its fixed gate (A 4/4 active, C 0/4), and it did not cross receiver
identity through physical positions. The separate COM12/COM24 phase-slope
screen used a different firmware/clock pairing. Neither result resolves the
receiver-versus-placement confound. The existing crossover keeps the fixed
scorer and separates four A/C-by-P1/P2 cells; it needs operator-measured P1/P2
layout around fixed Board B and a fresh status/off preflight within 30 minutes
of plan freeze. Its geometry input was extended to a versioned, hash-bound
record that includes exact reference points, shared bearing/height/orientation
conventions, distance method, cable routing, nearby-conductor status and
description, and placement fixation. The 36-bank gain-step comparison remains
a distinct secondary code-support question and does not replace this crossover.
