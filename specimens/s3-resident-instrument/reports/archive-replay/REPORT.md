# Archived physical-input replay through the resident production graph

**Disposition: experimental / Draft / HOLD. Evidence class: `REPLAY_OF_ARCHIVED_PHYSICAL_INPUT`.**

All 20 retained IQS runs from the finite internal/hybrid queue campaign were replayed through all eight production graph profiles: **160/160 cases passed**. Every original IQS frame identity was independently checked. The campaign contains **21,971 frames and 11,247,915 acquired complex IQ8 samples**; its nine recorded sample-gap events represent 4,608 absent samples and remain explicit discontinuities. No missing sample is synthesized. A second complete execution reproduced all 160 SRI output SHA-256 hashes exactly.

The processing executable is the clean Linux artifact from source [`a04e4bef5903013c17abbd4ac6b548008c07891c`](https://github.com/techrote/SDR8266/commit/a04e4bef5903013c17abbd4ac6b548008c07891c), workflow run [48702059032](https://github.com/techrote/SDR8266/actions/runs/48702059032), artifact `16480859577`. Its SHA-256 is `7125ac2c4fa527b9d69c3184b8e6cee0592296a948323b77dc7114407da16de6`. The independently written replay laboratory is bound by its SHA-256 in `manifest.json` and `engine-artifact.json`. This is an explicit source checkpoint, not qualification of subsequent source changes.

## Populations and identity preservation

The original inputs are unchanged Git blobs from source [`c3bc9bcd3965abac5e473c1eeee44645ece54b03`](https://github.com/techrote/SDR8266/commit/c3bc9bcd3965abac5e473c1eeee44645ece54b03), under `evidence/physical/auxiliary/s3-txq-sweep-20261130/`. `manifest.json` records each original path, blob SHA, file SHA-256, byte count, sample/frame counts, historical firmware image SHA-256 and gap accounting. Historical filenames contain the original port assignment purely as evidence identity; they are not local hardware instructions.

The strict production C IQS reader and independent Python parser agree on every original frame's sequence, first sample index, count, decimation, bit depth, flags, gain and shift. The exported original frame list is hashed per input. Replay explicitly maps contiguous segments to epochs beginning at 41 and assigns fresh generations beginning at 1001. The historical IQS format did not store these mappings; they are not represented as original recorded values. The acquisition configuration ID remains zero because that identity is unavailable in this archive. Processing configuration identities are independently present. Source timestamps remain zero/unknown throughout.

The sample rate of 125,000 pairs/s is the retained nominal capture request, not a calibrated clock measurement. Sample indexing and missing-sample accounting use the recorded integer indices, rather than interpolated time. Six of the ten internal-queue captures contain gaps; all ten hybrid captures are contiguous within these finite records. This population retains the original single-board limitations.

## Traffic and useful output

The denominator is the same **22,495,830 bytes of original IQ8 payload** for each profile. Output bytes include all SRI framing, configuration, statistical records, events and selected observations. Thus raw forwarding exceeds the payload-only reference slightly; compact profiles can reduce traffic substantially. The replay exporter was deliberately given ample service (65,536 bytes per input block), so these figures describe encoded output volume and do not establish USB capacity or sustained target throughput.

| Profile | FFT / hop / averages | Selected channels | Total framed output bytes | Raw IQ8 payload / framed output |
|---|---:|---:|---:|---:|
| RAW-REFERENCE | — | — | 24,025,159 | 0.936× |
| SPECTRAL-FAST | 128/128/16 | — | 1,325,760 | 16.968× |
| SPECTRAL-HIRES | 1024/1024/8 | — | 1,773,002 | 12.688× |
| CHANNEL | — | 1 × D16 | 3,857,285 | 5.832× |
| MULTICHANNEL | — | 3 × D32 | 5,720,765 | 3.932× |
| EVENT | — | — | 1,081,077 | 20.809× |
| HYBRID | 256/128/16 | — | 2,986,446 | 7.533× |
| DIAGNOSTIC | 512/256/4 | — | 7,566,800 | 2.973× |

![Encoded volume for the same 20 original captures](archived-volume.svg)

SPECTRAL-FAST emitted 5,475 observations and reduced traffic by 16.97× for this population. SPECTRAL-HIRES emitted 1,354 higher-resolution observations and reduced traffic by 12.69×. CHANNEL and MULTICHANNEL produced 702,481 and 1,053,042 selected output pairs, respectively, with explicit group delay, frequency, output rate, stride and IQ16 scale. Their ratios include channel framing and warm-up behavior.

Each event-capable profile retained 414 candidate windows containing a total of 439,040 original IQ8 pairs, verified byte for byte against the archived inputs. This is the sum of retained-window sizes; it is not a claim about unique samples if windows overlap. EVENT reduced total exported traffic by 20.81× across all runs, but its per-run ratio ranged from 8.46× to 184.92×. That variation is useful evidence that event traffic depends on observed activity. HYBRID combines compact spectra and the same raw event retention at 7.53× reduction. DIAGNOSTIC emits more frequent spectral observations and event data at 2.97× reduction.

The historical RF populations have no independently labeled signal-event ground truth. Consequently, 414 retained candidates do not establish 414 meaningful RF signals, detector precision, missed-event rate, calibrated amplitude, receiver sensitivity or successful demodulation. The result establishes implementation behavior on authentic archived input.

## Independent checks

The laboratory parses SRI framing independently of the production encoder. It verifies both source and derived record CRCs, all lane sequences, source flags, generation/configuration/rate, complete raw-reference coverage, event chunk offsets/coverage, output bounds within each original contiguous segment, and transport delivered-byte/record accounting. Every raw-reference pair and every exported event pair exactly matches its original IQS bytes. No output record is allowed to bridge an original sample gap.

For the two retained demonstration captures, an independent float64 complex **direct DFT** checks the first exported spectral observation in every available contiguous epoch. It uses the declared periodic Hann or rectangular window, coherent-amplitude normalization, overlap, Welch averaging and logarithmic encoding. The selected observations cover FFT sizes 128, 256, 512 and 1,024, including restarted processing after sample gaps: **7,680 full-bin compressed-code comparisons, maximum absolute difference 0 codes**, against a predeclared tolerance of one code. This is a log-code comparison on these archived observations; it supplements, rather than replaces, the broader independent power-domain DSP regressions.

There were no replay export refusals or pending output records under the ample offline service budget. Host processing timing distributions are retained per case for reproducibility; they are desktop execution measurements and must not be extrapolated into ESP32-S3 throughput. The logical-time transport laboratory and later physical target service measurements address different questions.

## Reproduce and inspect

Fetch the historical source object if a shallow checkout does not contain it. Obtain or build a clean native engine from the intended exact source, then run:

```sh
python specimens/s3-resident-instrument/labs/replay_archived.py \
  --engine build/sri-native/sri_host \
  --expected-source a04e4bef5903013c17abbd4ac6b548008c07891c \
  --direct-dft --output build/archive-replay-a04
```

The output directory must be new. `--run` can select a retained run ID and `--profiles` can select a subset. The script checks the executable's source identity and clean-source flag before accepting any case. Each completed case is recorded immediately in `cases.jsonl` with an updated `PROGRESS.json`; failures retain the failing case and do not produce a completion claim.

The two original demonstrations are available under `fixtures/archived/`: a contiguous hybrid capture and an internal capture with two explicit sample gaps. Their files and manifests are bundled for offline evaluator use, with original bytes and download paths preserved. The default workbench demonstration remains generated. Full output streams and native per-frame reports are retained for those two cases by the laboratory; the remaining cases keep compact receipts and hashes to bound retained storage.

`manifest.json` contains all input identities and aggregate results; `cases.jsonl` contains individual processing/transport receipts and oracle results; `summary.csv` supports comparison; `repeatability.json` records the independent second execution; and `engine-artifact.json` binds the executable to its hosted build artifact. No target was flashed or executed, no new RF acquisition occurred, and no historical restoration baseline was changed by this campaign.
