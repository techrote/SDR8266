# TX022 prior-art metastudy — 2026-12-01

## Question

TX022 asks whether the fixed, previously proposed code-domain rule
`q = sqrt(mean((A/512)^2 + (B/512)^2))` with threshold `0.16` transfers to
Board A and reproduces on Board C under the same Board B TX 0.1.21 source and
equivalent RAWBURST 0.1.9 receiver settings. Each receiver must pass its own
source-off, PHY-prepared ARM-only gate-off, and bounded-active rows. Earlier
records stay prior art and are not pooled into the new schedule.

## Evidence reviewed

- The unmerged PR #21 analysis at head
  `5de469a33e98cf71545f5971d90f3ce0a30f6c8f` reports a retrospective fixed
  threshold separation across 16 RAWBURST 0.1.8 active/off pairs on A/C. Its
  upper-bit prefill-follow gate failed. The data motivated the frozen scalar
  threshold; they are not independent validation.
- The A/C RAWBURST 0.1.7 six-capture run at
  `evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001` used
  bounded-active records only, without source-off sham. Its sentinel result
  was descriptive and cannot establish source attribution.
- The A/C phase-slope campaign at
  `evidence/physical/esp8266-matched-rx-replication-20261130/run-001` used
  RAWBURST 0.1.5, 160 MHz / 460800, RX +12, and a different phase-slope
  endpoint. Board C passed its relative gate and A failed; the overall result
  was INCONCLUSIVE. It motivates separate board dispositions, not q-threshold
  claims.
- The A/C RAWBURST 0.1.9 v2 acquisition diagnostic at
  `evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run`
  used a mean-removed RMS endpoint and had a registered C-P2 flat-record FAIL.
- The C bootmode crossover at
  `evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run`
  passed four paired mean-magnitude comparisons. Flat-record recurrence was
  NOT-REPRODUCED and a connection-mode effect remained INCONCLUSIVE.
- The four earlier C RAWBURST 0.1.9 source-off/active pairs and their
  retrospective q decisions remain prior art, as documented in
  `research/tx021-source-state-design-20261201.md`.
- The immediately preceding C-only TX021 run at
  `evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4`
  passed all six records per condition at q=0.16. Its source-off q maximum was
  0.008635, ARM-only maximum was 0.008593, and bounded-active minimum was
  0.553295. It is a same-day C comparator, not a row in TX022.
- Failed READY/GO attempts 01/02 and the rejected 0.1.9 attempt-03 schedule
  are retained at
  `evidence/physical/rawburst-0.1.9-ready-go-20261201` and
  `evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03`; they contain
  no accepted scheduled q observations. The 122-capture endpoint corpus is
  retrospective context, not q-threshold validation.

## Schedule recommendation

Use 24 new captures and eight bounded 30 ms active windows. Four paired rounds
are enough to give each receiver four observations per source condition, put
each condition in each within-block position at least once, balance ACTIVE
before/after each control 2:2 for each receiver, and balance A-first/C-first
rounds 2:2. This is the smallest paired design with both receiver-order
balance and the planned ACTIVE-versus-control order balance. Three rounds
would leave one receiver first twice and the other once. Six blocks per
receiver are useful for full permutation and directed-transition coverage,
which are outside this fixed-threshold transfer question.

The four paired templates are fixed below; the seed randomizes their round
order and the per-capture nonce. `OFF` means source radio-off with no ARM or
START; `ARM` means PHY-prepared with tone gate read back off, not a verified
RF-off sham; `ACTIVE` means one explicit bounded 30 ms event.

| Template | First receiver block | Second receiver block |
|---|---|---|
| 1 | A: OFF, ARM, ACTIVE | C: ACTIVE, ARM, OFF |
| 2 | C: ARM, ACTIVE, OFF | A: OFF, ACTIVE, ARM |
| 3 | A: ARM, ACTIVE, OFF | C: OFF, ACTIVE, ARM |
| 4 | C: ARM, OFF, ACTIVE | A: ACTIVE, OFF, ARM |

For each board separately, PASS requires all four OFF and four ARM-only rows
to have `q <= 0.16`, all four ACTIVE rows to have `q > 0.16`, and every
acquisition-integrity and source-control gate to pass. A valid threshold
counterexample is FAIL. Missing or invalid rows without a counterexample are
INCONCLUSIVE. The combined disposition is PASS only when A and C both pass;
never pool their values or fit board-specific thresholds.

## Limits

The schedule does not cover all six condition permutations, balance every
directed adjacent transition, or estimate general carryover. It answers the
fixed-threshold screen and transfer question only. Since q is uncentered, a
constant high-magnitude code record can still exceed threshold. No calibrated
RF output, carrier, spectrum, ambient-RF absence, exact RF/capture overlap,
sample-clock scale, generic complex-I/Q meaning, or RF-silent ARM state follows.

This review was read-only. No hardware or RF operation was performed.
