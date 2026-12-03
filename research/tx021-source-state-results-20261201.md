# TX 0.1.21 source-state RAW32 screen — 2026-12-01

## Disposition

The physical run completed 18/18 scheduled captures without retry or row
replacement. Installation, per-row acquisition and source-control receipts,
runner execution, exact application-image restoration, and final identity-bound
radio-off checks pass. A post-run, versioned arithmetic correction produces a
**PASS** for the fixed `q=0.16` sample-domain rule: 6/6 source-off, 6/6
PHY-prepared ARM-only gate-off, and 6/6 bounded-active rows fall on their
predeclared sides of the threshold.

The first analysis output is preserved unchanged as
[analysis-initial-float32-precision-failure.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis-initial-float32-precision-failure.json).
It reports acquisition-integrity **FAIL** and sample-domain **INCONCLUSIVE**
because its NumPy implementation squared a float32 magnitude before promoting
the reduction to float64. All rows reached that comparison; the raw payload,
hash, CRC, READY/END, and source-control checks passed. The largest q
discrepancy against the independent integer RAW32 oracle was `1.3039536e-8`,
and every frozen threshold classification agreed.

The corrected
[analysis.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json)
uses float64 I/Q components before squaring. It retains the exact q definition,
`0.16` threshold, row schedule, raw captures and source gates. It reports
acquisition integrity, source-state validation, run execution, restoration,
and sample-domain disposition **PASS**. Its post-run correction metadata names
both analyzer source hashes and the preserved initial analysis. The
[reanalysis tool](../tools/reanalyze_tx021_source_attribution_precision.py)
accepts only this exact plan and its two recorded host-side source changes:
the q precision correction and the runner's later persistent exclusive-claim
guard. It pins the original runner hash from the frozen plan and the exact
post-run guarded runner hash; all other rebuilt plan content must still match.
The physical TX021 run predates the claim guard, and its frozen plan and receipts
remain unchanged. The guard was added after review found simultaneous invocations
of one frozen schedule could race; it writes a durable atomic claim before
future campaigns touch hardware.

This is a single Board C session and a code-domain source-state screen. ARM-only
means PHY-prepared with the tone gate verified off. Because the path enters
`WIFI_STA` and has no independent RF measurement, it is not a verified
zero-emission or RF-off sham. The experiment does not calibrate sample rate,
carrier, RF power, spectrum, ambient RF, capture/source overlap, or the meaning
of the upper twelve RAW32 bits. It establishes no general complex-I/Q
interpretation or regulatory claim.

## Frozen question and method

The question was whether the existing, fixed dimensionless metric

```text
q = sqrt(mean((A/512)^2 + (B/512)^2))
```

separates bounded source activity from two no-START receiver controls on Board
C. The 0.16 threshold was frozen from earlier work. PR #21's 0.1.8 analysis
and four earlier 0.1.9 Board C pairs were recorded as prior art; they were not
counted as validation or independent temporal replication.

Board B ran pinned TX 0.1.21 and Board C ran RAWBURST 0.1.9 at 80 MHz / 115200
baud. Each 2,048-word RAW32 capture used a verified 0x5AA prefill and one
one-shot PREPARE/GO transaction. Six blocks each used one occurrence of all
three conditions in a seeded permutation, for 18 captures total. There were
exactly six fixed 30 ms bounded-active windows on requested channel 1 / nominal
2412 MHz. Board A was status-only. The fixed rule required all source-off and
ARM-only rows to have `q <= 0.16` and all bounded-active rows to have `q >
0.16`; any valid counterexample would fail, and no invalid rows were to be
substituted.

The frozen [plan](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json)
has SHA-256
`C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604`. Its
status-only [preflight](../evidence/physical/tx021-source-state-20261201/preflight-20261201T1119Z/collection.json)
passed at 11:20:07 UTC. All six hosted push/PR qualification workflows for
`d2be787` completed successfully by 11:36:52 UTC, before the runner's first
target installation at 11:37:27 UTC.

## Results by gate

| Gate | Result | Evidence |
|---|---|---|
| Target install and exact B/C readback | PASS | [installation.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/installation.json) |
| Capture integrity | PASS after precision correction; 18/18 | [analysis.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json) |
| Source-state controls | PASS; 18/18 | [analysis.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json) |
| Fixed q detector | PASS after precision correction; 6/6 per condition | [analysis.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json) |
| Run execution | PASS; 18/18, no retries | [run-order.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/run-order.json) |
| Restoration and final A/B/C safe-off | PASS | [restoration.json](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/restoration.json) |
| Calibrated RF interpretation | NOT-CALIBRATED | No independent calibrated RF instrument was used. |

Corrected q ranges were:

| Condition | Rows | q range | Fixed rule |
|---|---:|---:|---|
| Source-off | 6 | 0.006902–0.008635 | All `<= 0.16` |
| ARM-only, gate off | 6 | 0.006461–0.008593 | All `<= 0.16` |
| Bounded-active | 6 | 0.553295–0.669033 | All `> 0.16` |

All six active windows had a valid bounded START and STOP/source-off receipt.
All six ARM-only rows included the ARM acknowledgement, matching INFO
cross-check, live gate-off readback, no `TX START`, and ESTOP. All six source-off
rows had the scheduled radio-off checks and no ARM/START command. The fixed
decision rule had no counterexamples.

## Restoration and retained artifacts

The runner remapped A/B/C from saved USB fingerprints to COM21/COM24/COM12;
unmatched COM28 was left unopened. Board B was restored to the exact TX 0.1.18
application image; Board C to the exact RAWBURST 0.1.5 image. Their application
image readbacks match the pinned bytes and SHA-256 values in the restoration
receipt. Board A was not rewritten. Fresh final status passed for A/B/C with
radio off. This is app-image restoration, not full-flash restoration.

The [run order](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/run-order.json)
SHA-256 is
`4FB29BD023ACFB36E5851479C8B625C3763F676CBBBBF74CEB257788F9FED165`; the
[restoration receipt](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/restoration.json)
SHA-256 is
`46DCFC0EC447F1BCA1532F986F07D4DB681F4B9458A499C7EFD9D93D2A25725F`. The
corrected analysis SHA-256 is
`9DC910CF23EB03B3A12C2F38BCC468A510E97C1FC956DC156D3973746163914E`; the
preserved initial precision-failure analysis SHA-256 is
`5371BC254C7982BB68C26ADA9CD399A14D65BBF3096F255DB93DADBFDC4E8D87`.

All eighteen RAW32 payloads and capture sidecars are retained under
[captures/](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/captures/).
The plan verifier passed before the physical run. Local focused TX021 tests,
the 898-test historical suite baseline, compileall, and whitespace checks
passed before this continuation. The precision correction adds an 18-row
varied-code regression and a strict post-run plan-validation test. The full
repository suite and hosted qualification for the correction/evidence commits
remain to be recorded in the continuation update.

## Next experiment candidate

Build a fresh preregistered two-receiver replication with Board B as the same
bounded source and Boards A/C running equivalent RAWBURST 0.1.9 settings
sequentially. Keep q=0.16 fixed, include source-off / ARM-only / bounded-active
controls for each receiver, counterbalance receiver order and condition order,
and judge receiver gates separately before describing cross-board agreement.
The runner and plan must bind each row to its receiver identity, keep the
active-window cap explicit, and restore the exact prior A/B/C application
images. This is a candidate only; no A/C comparison plan is frozen yet.

No S3 or Pico/ESP8285 hardware was accessed. No S3 endpoint was opened. The
Pico and its USB cable remain free for other work.
