# Resident energy-detector candidates

## Finding and evidence scope

The shorter decision-window candidate detected all eight declared 24-sample tone intervals in the held-out population, while the conservative candidate produced no trigger inside those intervals. It also produced fewer retained events outside the declared tone intervals on the impulsive-noise cases. Both candidates still missed every weak, very weak and strong-neighbor interval in this population. This is a useful operating-point comparison, not a sensitivity or universal-optimality claim.

The evidence is **actual production C host execution on generated IQ8**, with no target timing, physical RF or calibrated amplitude claim. The exact executable SHA-256 is `4492e835cf9e9cbb4eb25dfd51b4e349289a38ffec9f013173a02fe1e3baa9f5`. It reported `source_dirty: true` and a base source commit of `88bd1a9d4632205b4cfa6eca0e308d36ae3d9ab5`. This was a development build; these observations must not be attributed to that clean commit or to an ESP32-S3 execution.

The [retained summary](reports/detector-candidates-development.json) contains all 220 case outcomes, input hashes, output-record and native-report hashes, declared protocol, source identity, and hashes of the original full reports. Native output, original input and complete reports were retained under the campaign's `detector-comparison-v4` evidence directory. The tool regenerates the entire population; hosted runs can bind new results to a clean source revision.

### Clean-source replication

The complete 220-case campaign was repeated with the hosted native executable built at exact source **`a04e4bef5903013c17abbd4ac6b548008c07891c`**, which reports `source_dirty: false`. Its executable SHA-256 is `7125ac2c4fa527b9d69c3184b8e6cee0592296a948323b77dc7114407da16de6`. All input hashes, primary trigger scores and secondary raw-retention outcomes matched the development campaign exactly. The [clean replication receipt](reports/detector-candidates-a04-replication.json) preserves every output-record/native-report hash and full-report identities. This is a replication of the already inspected fixed experiment, not a new independent holdout or parameter-tuning exercise. It remains host execution, with no target timing or physical receiver claim.

## Fixed alternatives

All alternatives use two decision windows for attack, two for release, 256 pre-trigger samples, 512 post-trigger samples, 256-sample holdoff, 2048-pair capture capacity, two retained slots and bounded retrigger extension. Every alternative observes 256 samples during quiet-start initialization. Units are uncalibrated squared IQ8 codes.

| Parameter | Conservative | Sensitive | Rapid |
|---|---:|---:|---:|
| Decision-window samples | 32 | 32 | 8 |
| Warmup windows | 8 | 8 | 32 |
| Trigger / estimated floor ratio | 8 | 2.5 | 4 |
| Minimum trigger power | 64 | 8 | 16 |
| Release ratio | 2 | 1.25 | 1.5 |
| Noise-floor EMA coefficient | 0.0625 | 0.03125 | 0.015625 |

The coefficient differences are part of each candidate definition, so this is a comparison of complete operating points. It does not isolate decision-window length as the sole causal variable. Firmware defaults remain unchanged.

## Population and scoring

The generator is independent of the workbench's earlier generator: Python `random.Random`, Gaussian draws, analytic complex sinusoids and explicitly rounded/saturated signed IQ8. Eleven recipes cover low/high stationary noise, clear/moderate/weak/very-weak tones, 24-sample pulses, clipping, weak activity beside a continuous stronger tone, a noise-floor step and impulsive noise. Each recipe has four replicates. Every input has 32768 complex pairs at a declared 125000-pair/s workload rate. The C calls use blocks of 31, 127, 256 or 511 pairs.

Development seed `0x137A82D1` and holdout seed `0xA94C170B` are separate. The candidates and selection rule were fixed before development. Selection minimizes outside-truth retained events, then maximizes matched tone intervals, then minimizes median latency. The choice is recorded before holdout execution. Only conservative and the development-selected rapid candidate run on holdout.

The primary match requires the **trigger index itself** to lie inside an analytically declared added-tone interval. That strict temporal definition means a late short-pulse trigger can count as both a missed interval and an outside-truth retained event. Noise-floor steps and impulses are negative cases for this declared task. The report preserves these outcomes instead of relabelling them after inspection.

Secondary raw-retention coverage was added after selection without changing the primary score or candidate choice. It reports complete captured intervals and exact original-byte overlap. Temporal overlap is descriptive; it does not prove the trigger's cause. The tool now emits these secondary metrics directly for subsequent runs.

## Observed results

Each row contains 44 generated cases, 56 declared tone intervals and 11.534336 seconds of nominal input exposure. Latencies are input samples, not processing time. A 125000-pair/s label makes one input sample 8 microseconds, but that conversion is not a measured target deadline.

| Population / candidate | Matched / truth | Missed | Outside-truth retained events | Median trigger latency | p95 / maximum latency |
|---|---:|---:|---:|---:|---:|
| Development / conservative | 24 / 56 | 32 | 46 | 54 | 67 / 67 |
| Development / sensitive | 26 / 56 | 30 | 48 | 55 | 377 / 793 |
| Development / rapid | 32 / 56 | 24 | 20 | 12.5 | 17 / 17 |
| Holdout / conservative | 24 / 56 | 32 | 49 | 56 | 75 / 80 |
| Holdout / rapid | 32 / 56 | 24 | 16 | 11 | 14 / 16 |

The holdout difference is concentrated in brief pulses and impulsive noise:

| Holdout recipe | Truth intervals | Conservative matches / outside events | Rapid matches / outside events |
|---|---:|---:|---:|
| Clear bursts | 8 | 8 / 0 | 8 / 0 |
| Moderate bursts | 8 | 8 / 0 | 8 / 0 |
| Weak bursts | 8 | 0 / 0 | 0 / 0 |
| Very weak bursts | 8 | 0 / 0 | 0 / 0 |
| Brief 24-sample bursts | 8 | 0 / 2 | 8 / 0 |
| Clipped bursts | 8 | 8 / 0 | 8 / 0 |
| Strong-neighbor activity | 8 | 0 / 0 | 0 / 0 |
| Noise-floor step | 0 | 0 / 4 | 0 / 4 |
| Impulsive noise | 0 | 0 / 43 | 0 / 12 |
| Low/high stationary noise | 0 | 0 / 0 | 0 / 0 |

## Raw-retention tradeoff

| Held-out coverage | Conservative | Rapid |
|---|---:|---:|
| Truth onsets retained | 26 / 56 | 32 / 56 |
| Complete truth intervals retained | 2 / 56 | 8 / 56 |
| Truth samples retained | 13616 / 98496 | 12760 / 98496 |
| Outside-truth triggers whose retained bytes overlap truth | 2 | 0 |

The rapid candidate captures more onsets and all short pulse intervals, yet retains fewer total tone samples. Its fixed post-trigger window begins earlier and ends earlier on long bursts. A longer post window would change storage/transport demand and must be evaluated as a separate configuration. These outcomes justify selectable controls and explicit event spans rather than declaring one candidate universally better.

## Reproduction and next target measurement

Run the full declared comparison with a source-bound native executable:

    python tools/s3_resident_detector_compare.py --engine native/sri_host.exe --output detector-comparison

The output must be a new directory. It contains preregistered protocol, selection-before-holdout, original IQ8/truth, C records and receipts, every miss/outside event, HTML comparison and summary JSON. `--replicates 1 --pairs 8192` is a smaller functional smoke; it changes exposure and must not be compared numerically with this campaign as if identical.

Local hardware evaluation should first measure the radio-disabled EVENT and HYBRID profiles with fixed generated fixtures, then compare observer service costs, queue loss, slot occupancy and export refusal. The host outcome provides no estimate of actual LX7 throughput. Receiver activation remains separately gated and requires the owner's local approval.
