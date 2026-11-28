# SDR8266-FOUNDATION-CLOSURE-001

Scope: owner-authorized integration of the experimental receive/replay/DSP foundation after hosted qualification. Pre-closure reviewed source: `5d02da6c50889f3b7b7aa23c9603528d5865594e`. Preserve the campaign and all raw positive and negative evidence. This closure does not change either target firmware or run physical RF operations.

## Qualification correction

The five-setting PLL screen v1 summarized observations and returned PASS after analysis. v2 separates successful computation from acceptance. It requires three distinct baseline/active pairs per setting, valid paired frame counts, matching offset configuration, source-stop receipts and raw wire provenance. It recomputes the minimum-active/maximum-baseline IQ_EST RMS ratio and checks every active signed shift against the nominal relative shift. The closure screening thresholds are contrast >= 2, absolute shift error <= 25% of the nominal four-unit displacement (976.5625 Hz), and within-setting shift spread <= the same tolerance. These are retrospective, engineering-screen thresholds chosen for this closure; not calibrated specifications or a claim of independently preregistered validation. Center reference uses a circular median relative to the first center observation. Valid data that do not meet thresholds are INCONCLUSIVE; malformed or mismatched evidence fails.

New RX capture receipts carry SHA-256 of actual CF32 and its exact metadata bytes. Historical records were not silently rewritten: [archive manifest](../evidence/physical/tx/pll-offset-foundation-archive.json) pins 125 Git blobs in the pre-closure tree, covering comparison receipts, capture receipts, wire files, CF32 and sidecars for all 30 captures. These Git identities establish retrospective byte provenance, not capture-time CF32 hashes. The original [v1 result](../evidence/physical/tx/pll-offset-rx-tx-screen-20261128.json) remains immutable. Derived v2 receipts include SHA-256 of the checked bytes. CI replays the archival screen offline and fails on an integrity or acceptance failure. Synthetic negative controls test wrong direction, stationary feature, repetition spread, inadequate contrast, changed evidence, missing hashes and duplicate captures.

## Mainline scope

- Foundation: board identification, recoverable builds, bounded finite RX acquisition, serial framing, recorded replay, offline DSP and synthetic modem, graphical workbench with limited QA.
- Experimental TX specimens: explicit operator action only, unchanged firmware; existing firmware-level active-stop receipts do not establish RF blanking time, absolute power, spectrum, EIRP or compliance. Independent calibrated measurement remains NOT-RUN. No continuous or unrestricted transmitter is accepted.
- Physical OOK payload recovery: attempted, INCONCLUSIVE; physical BPSK not demonstrated. Continuous I/Q, live audio, receiver selectivity, full graphical visual QA, matched ESP32-S3 comparison remain follow-on gates.

## Evidence retention

Preserve all original captures and failures in this initial integration; do not rewrite the campaign history. [Evidence catalogue](EVIDENCE.md) and [roadmap](ROADMAP.md) index the broader campaign. New investigations should retain compact source/versioned checksums and curated witnesses in Git, with bulky repeated captures as hash-addressed artifacts or release assets and durable retention/access instructions. No private flash backups or unique device identifiers should be added. Archive byte identity is protected from automatic Git newline conversion. No bulk relocation or deletion in this closure.

## Offline reproduction

```
python -m unittest discover -v
python tools/analyze_pll_offset_screen.py --manifest evidence/physical/tx/pll-offset-foundation-archive.json
```

Hosted Windows tests and the offline archive replay plus all four pinned firmware builds must pass on the exact closure head before integration. Hosted builds do not requalify physical RF. Preserve the original physical scope and keep live TX investigations separately gated.
