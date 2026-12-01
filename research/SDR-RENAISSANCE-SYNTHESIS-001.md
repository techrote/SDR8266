# SDR-RENAISSANCE-SYNTHESIS-001 — empirical synthesis

**Research / Draft-HOLD. Cloud analysis of retained evidence. No new hardware or RF operation.**

This evolving synthesis reads the laboratory across six frozen branch snapshots. The current ESP8266 and S3 branches have diverged: thirty and ten commits respectively after their common ancestor. A review of main or only the S3 branch would miss the newest RAW32 experiments. Original captures and historical gate outcomes remain unchanged.

## Sources and scope

The [source snapshot](../evidence/derived/sdr-renaissance-001/source-snapshot.json) records the exact heads, six PRs and fourteen issues at intake. The [accounting receipt](../evidence/derived/sdr-renaissance-001/corpus-accounting.json) inventories actual tracked blobs, using the [executable analyzer](../tools/research_corpus_accounting.mjs).

| Input | Pinned head | Tracked files |
|---|---|---:|
| ESP8266 continuation / PR #16 | ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0 | 7,752 |
| S3 PSRAM / PR #19 | b084fa202c9b4eb78e685ced9aa7dde5862e4213 | 7,196 |
| S3 spool / PR #20 | c3bc9bcd3965abac5e473c1eeee44645ece54b03 | 7,527 |
| Foundation main | 68e1828040d6ef8cc1f1a9f97846ff01b981a980 | 3,085 |
| BYTEBANG / PR #11 | 11ac0b9acb970e007fe509bbe5299e4f4d5d3c8c | 78 |
| C2 reference plan / PR #18 | b1725e4bf328a440b2637cf69948eee2343ad0c0 | 3,086 |

**DERIVED:** the six complete Git trees contain 2,857 distinct physical raw-or-trace blobs totaling 120,405,548 stored bytes across 2,930 paths. No shared raw/trace path has conflicting blob versions. Deduplication counts stored content, not independent trials. This inventory does not pretend to replay every capture.

Scope also includes the RP2040/ESP8285N08 hybrid's ROM identity/recovery work; it demonstrates no hybrid SDR acquisition or USB-rate advantage. C2 is planning only. BYTEBANG contains independent waveform/video/audio models and target builds, with physical waveform qualification NOT-RUN.

## New evidence changes the starting story

**E4:** historical fixed-profile tests report 22/24 exact active frames, then a same-profile 0/3 session, then a randomized matrix with 9/9 active versus 0/9 radio-off exact decodes. CF32 magnitude remained unsuccessful. This establishes specific fixed-message recovery and session dependence, not arbitrary-message acquisition or stable coherent I/Q.

**RAW32:** the newest ESP8266 continuation completed 32 captures across two receivers and complementary prefills. The registered upper-bit prefill-follow question failed: every returned upper field was 0x003. A separate post-hoc lower-twenty-bit code-norm calculation found higher active values in all sixteen matched pairs, median 82.6423x. Source association is promising and exploratory; the registered FAIL remains FAIL. See the [pinned completed screen](https://github.com/techrote/SDR8266/blob/ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0/research/rawburst018-prefill-screen-20261130.md).

**S3:** the successful finite spool and hybrid queue coexist with later per-frame AHB-GDMA completion failures near 1,756 cumulative callbacks. A faster eight-frame staged-copy benchmark does not qualify the failing per-frame mode. Destination permutation, backlog-two and handle-reinstall experiments constrain competing lifetime/phase hypotheses. See [S3 follow-up](S3-SPOOL-FOLLOWUP.md).

## Independently executed first increment

The mission's source-bound numerical receipts are separate from old summaries:

- [ESP8266 V8 replay](../evidence/derived/sdr-renaissance-001/esp8266-v8-review.json): thirty historical PLL CF32 records and thirty-two newest RAW32 payloads, with hashes and labels checked.
- [S3 V8 telemetry replay](../evidence/derived/sdr-renaissance-001/s3-v8-telemetry.json): thirty-one IQTEL streams, with independent SHA-256/CRC, counters and occupancy calculations.
- [Corpus accounting](../evidence/derived/sdr-renaissance-001/corpus-accounting.json): six complete tracked trees, with five executed analytic/failure tests.

Python parsers/tests are committed for hosted execution. They are **not** described as locally executed: the execution environment became unavailable after intake. The independent V8 work was executed. Further reports will separate those execution classes.

The S3 calculation finds positive queue-occupancy drift in later finite runs (about 3.5 kB/s under the hybrid profile), while earlier sixteen-KiB IQTEL baselines remained approximately stable. This limits the inference from larger capacity: it buys finite runway under the measured drift, not demonstrated indefinite streaming.

The RAW32 calculation finds a large source-state separation across the two-board campaign, including held-out-block and cross-board threshold checks. Those are retrospective validation on one shared campaign, not a prospective receiver test or calibration.

## Next discriminating choices

1. Freeze a simple RAW32 source-state metric and threshold, then repeat independently with source-off shams, counterbalanced initialization/gain state and device timing. This tests whether the new separation generalizes.
2. Separate E4 known-message detection from payload-blind single-lock acquisition. Preserve expected-message-search successes, but measure a decoder that never reselects timing based on payload or CRC.
3. Separate S3 queue capacity from service rate and DMA lifetime. A larger queue cannot fix a persistent service deficit; driver-event instrumentation around the repeatable timeout is more informative than another broad speed test.

The useful long-range architecture is bounded, explicitly represented acquisition with device indices/timing, integrity-preserving export and host inference. ESP8266 estimators, opaque code records and S3 IQS remain different observables. No cross-platform sensitivity ranking follows.

## Reproduce this increment

```sh
node --test tests/test_research_corpus_accounting.mjs
node tools/research_corpus_accounting.mjs . evidence/derived/sdr-renaissance-001/corpus-accounting.json
python -m unittest discover -s tests -p 'test_research_*.py'
python tools/research_s3_architecture.py --output dist/s3-architecture.json
python tools/research_esp8266_rf.py --latest-repository ../esp8266-corpus --output dist/esp8266-analysis.json
```

The main checkout must contain the frozen Git objects. The separate latest ESP8266 checkout is pinned to ae9ae88; firmware branches are not merged by this research. Hosted receipts and the substantial final synthesis will be added incrementally.
