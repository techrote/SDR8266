# RAW32/CAP20 component-code endpoint audit — 2026-12-01

## Question and method

The RAW32 v2 result includes a fully overwritten C-P2 record with zero
mean-removed RMS. An earlier valid-but-unaccepted active record is also
constant. This offline audit asks whether their signed component values are
unique to those flat records or recur elsewhere under the retained source-state
labels.

`tools/analyze_rawburst019_endpoint_corpus.py` hash-checks six pinned ledgers,
their plans, every selected payload and capture sidecar before decoding. It
replays 122 records: 120 ledger-admitted rows and two strict-valid captures
preserved from failed/unaccepted READY/GO attempts. It uses the existing signed
10-bit A/B decoder (`[-512, 511]`) for RAW32 and CAP20; the upper twelve RAW32
bits remain opaque. The complete per-record result, source hashes, cohort
denominators and runtime are in the [machine receipt](../evidence/derived/rawburst019-endpoint-corpus-20261201T0826Z.json).

## Result

Across all 122 records, every decoded A/B code stayed within the empirical
inner interval `[-256, 255]`; none used the outer signed-10 values
`-512` or `511`. At least one component reached `-256` or `+255` in every
source-on row below. Fully stopped controls had no such component. This pattern
also appears in most historical OOK gate-off symbol captures:

| Cohort | Source condition | Rows with an inner endpoint |
|---|---|---:|
| RAW32 0.1.9 Board C diagnostic | bounded active | 4/4 |
| RAW32 0.1.9 Board C diagnostic | source stopped | 0/4 |
| RAW32 0.1.9 matched A/C v2 | bounded active | 4/4 |
| RAW32 0.1.9 matched A/C v2 | source stopped | 0/4 |
| Earlier READY/GO attempt 02 | valid active, schedule unaccepted | 1/1 |
| Earlier READY/GO attempt 03 | valid active, schedule unaccepted | 1/1 |
| Matched A/C CAP20 | source on | 28/28 |
| Matched A/C CAP20 | source stopped | 0/28 |
| Historical ASK/OOK CAP20 | ASK32 | 12/12 |
| Historical ASK/OOK CAP20 | ASK63 | 12/12 |
| Historical ASK/OOK CAP20 | OOK gate-off symbols | 23/24 |

The C-P2 constant word decodes to A `-256`, B `+255`; the earlier constant
active word decodes to A `-256`, B `-256`. These are values under the existing
signed-10 interpretation, not a new signed-9 interpretation.

## Limits and next question

Endpoint occupancy is a code-domain observation. It does not establish
clipping, ADC saturation, RF amplitude, calibrated frequency, or generic I/Q
semantics. The historical OOK-off rows are gate-off symbols inside a running
frame, with possible neighboring-symbol overlap; they are not continuous
no-tone shams. The ASK codes are uncalibrated control labels, not measured
output levels.

The result supports keeping a small receiver-open/persistent-session crossover
as the next reproducibility check for the two flat Board C records. A later
bounded **armed-but-never-started** source condition would distinguish PHY
preparation from the explicitly gated tone; it needs its own fixed control and
source-state verification before any physical use. The completed v2 primary
scientific disposition remains **FAIL** and is not reinterpreted by this
post-hoc audit.

## Follow-up status — Board C session crossover — 2026-12-01 08:30 UTC

The proposed receiver-open/persistent-session crossover has now completed
under a separate hash-frozen plan. All four paired active/off mean-magnitude
directions passed. Neither connection mode produced an exact constant lower-20
record (0/4 in each mode), so the earlier exact flat-record pattern was not
reproduced. Persistent-session pair 1 active had only 8 distinct words and a
1,300-sample identical run; the event definition was not changed. With two
pairs per mode and no significance test, the connection-mode effect remains
**INCONCLUSIVE**. See the [crossover report](rawburst019-bootmode-crossover-20261201.md)
and its [analysis](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json).

This follow-up does not change the retrospective corpus denominators or
interpretation. Inner-endpoint occupancy remains code-domain evidence, and
neither source-off firmware state nor firmware gate readback characterizes
ambient RF or calibrated output. The next candidate remains a separately
preregistered armed-but-never-started control; it should compare PHY
preparation with the gated tone only after a new runner version fixes the
latent persistent-first session counter path. No new thresholds should be
derived from the crossover's 8-word record.
