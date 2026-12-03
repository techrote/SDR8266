# TX022 matched Board A/C source-state screen — design

**Status: DRAFT / NOT FROZEN / NOT RUN.** This design becomes executable only
after code review and hosted qualification, then a fresh status-only A/B/C
identity preflight and a frozen plan. Physical execution requires the explicit
host opt-in `--allow-bounded-active`. No schedule may be regenerated after the
first target installation.

## Question and prior-art boundary

Using the same Board B TX 0.1.21 source, does the fixed code-domain threshold
`q=0.16` transfer to Board A and reproduce on Board C when the receivers run
identical RAWBURST 0.1.9 settings? Each receiver is scored independently across
source-off, PHY-prepared ARM-only gate-off, and bounded-active conditions. The
paired receiver-block comparison is supplemental; board values are never pooled
or threshold-fitted.

The detailed prior-art audit and reduced balanced schedule are in the
[metastudy](tx022-prior-art-metastudy-20261201.md). The preceding TX021 C-only
screen passed the fixed q rule and is the comparator, not part of this sample.
Earlier A/C 0.1.7 active-only results, 0.1.9 phase-slope runs, the mean-removed
RMS diagnostic, the crossover study, PR #21 retrospective results, and failed
READY/GO attempts retain their original dispositions and are excluded from the
TX022 decision.

## Fixed setup

- Board B: pinned TX 0.1.21 source, centered, channel 1 / requested 2412 MHz.
- Boards A and C: the same RAWBURST 0.1.9 RAW32 PREPARE/GO image at 80 MHz /
  115200 baud, channel 1, centered, 2,048 words, 0x5AA prefill.
- The plan binds all three fresh USB fingerprints, each board's current port
  locator, installed image hashes, original app-image restore hashes, all
  implementation source hashes, and a unique nonce and output path for each
  row. Current port names are not identities.
- A and C are each scheduled for 12 captures: four source-off, four ARM-only,
  and four bounded-active. No invalid row is replaced and the runner stops at
  its first failed row.
- The four paired round templates are in the
  [metastudy](tx022-prior-art-metastudy-20261201.md). Their seed-randomized
  order balances A-first/C-first 2:2. Within each receiver, ACTIVE occurs
  before and after each control twice and every condition appears in each
  within-block position at least once.
- There are eight permitted active windows, each commanded for 30 ms, for a
  maximum of 240 ms commanded active duration across the run. Each needs the
  explicit host opt-in and a matching source ACK/readback/stop receipt.

## Independent gates and fixed analysis

For every row, preserve acquisition integrity and source-state validation as
separate gates. Count/CRC/hash, READY/END, prefill readback, buffer guards,
overrun/unwritten checks and receiver-off status establish capture integrity.
Source-off requires no ARM or START and source radio-off status. ARM-only
requires the TX_ARMED acknowledgement, INFO cross-check, live tone-gate-off
readback, no TX START, capture within its existing lease, and ESTOP. ARM-only is
PHY-prepared and gate-off, **not a verified RF-off or zero-emission sham**.
Bounded-active requires exactly one operator-started 30 ms window, live
gate-on, GO timing admission, source STOP and radio-off verification. The
firmware's software timeout remains a fallback, not an independent RF timer.

The metric is the existing signed-10-bit RAW32 code-domain statistic over all
2,048 words:

```text
q = sqrt(mean((A/512)^2 + (B/512)^2))
```

The implementation promotes to float64 before squaring and is independently
checked with the standard-library integer RAW32 reference. For each receiver
separately, PASS requires all four source-off and all four ARM-only values to
be `q <= 0.16`, all four bounded-active values to be `q > 0.16`, and all
acquisition and source-state gates to pass. A valid threshold counterexample
is FAIL. Missing or invalid rows without a valid counterexample are
INCONCLUSIVE. The combined sample-domain result is PASS only if A and C both
pass; a valid counterexample on either is FAIL; otherwise it is INCONCLUSIVE.

The supplemental paired comparison reports q values and above/below-threshold
agreement for each matched round and condition. It does not change either
receiver disposition. Integrity, source control, sample-domain result, run
execution, and restoration remain separately visible in machine output.

The verifier independently extracts the signed-10-bit payload fields and
recomputes payload hashes, CRC, and q with standard-library operations. Its
source-state, campaign-binding, device-identity, and restoration checks reuse
the pinned TX021 validators; they are disposition cross-checks, not a second
implementation of those gate semantics.

## Stop, recovery, and interpretation

Before first device access, verify every planned output path is unused. The
runner atomically creates a persistent `.execution-claim.json` before any
device operation and binds its hash into the run receipt. A frozen plan is
one-shot even after a crash or successful closeout; inspect its receipts and
freeze a new plan with a new output root for any retry. The runner then
enumerates CH340 metadata, maps the saved A/B/C fingerprints to current ports,
leaves unmatched candidates unopened, and rechecks each initial profile and
radio-off state. The receiver images are installed on A and C; TX 0.1.21 is
installed on B after both receivers. If installation is attempted on a board,
restore its exact prior application image even after a failure. After the run,
obtain identity-bound A/B/C radio-off status and exact image readback for every
installed board. This is application-image restoration, not full-flash
restoration.

Do not infer calibrated RF output, power, frequency, spectrum, ambient-RF
absence, exact RF/capture overlap, or the sample-clock scale. Since q is
uncentered, constant high-magnitude code can exceed the threshold; this screen
does not establish varying signal, generic complex-I/Q meaning, or modem
recovery. The experiment makes no regulatory or compliance claim.
