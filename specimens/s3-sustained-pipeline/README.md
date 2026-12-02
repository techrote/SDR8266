# S3-SUSTAINED-SDR-PIPELINE-001 — synthetic resident-processing preflight

**Draft/HOLD.** No hardware access, RF acquisition, Wi-Fi/PHY initialization, flashing or changes to the active S3 campaign. This is a radio-disabled standalone target-build candidate and offline engineering model, not a replacement for the receiver.

## Provenance and recovered boundaries

- PR #20, exact parent `c3bc9bcd3965abac5e473c1eeee44645ece54b03`: fixed 125 kpair/s signed IQ8, 512-pair IQS1 frames (1,024 payload + 28 overhead), 16 KiB internal versus 32 KiB hybrid queue, 1,262,400-byte finite spool. The 562,616-pair capture over 4.500940 s had no recorded losses.
- PR #21 synthesis `5de469a33e98cf71545f5971d90f3ce0a30f6c8f`: 7/10 hybrid runs exceed 16,384 B, 10/10 zero drops over 4.5 s; median occupancy slope 3,493.84 B/s. The independent device-event conservation estimate is 253,009 B/s removed, distinct from host goodput (~252 kB/s). 16 KiB added capacity buys 4.69 s only if that slope persists.
- r6/r8 matched crossover (4+4) already exists: median 252,236 vs 251,995 B/s, -0.095%; high water 16,874 vs 18,046 B; pump calls -13.96%. Timing spans omit some instrumentation work; failed-write to accept intervals include time between calls. Do not relabel these as CPU use or FIFO fullness.
- Donor ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294` uses internal acquisition/FIR working memory, producer-side whole IQS frame admission, segmented byte queue, independently serviced USB pump, or finite PSRAM spool exported after teardown. RF-ring linker and heap admission guards remain in the unchanged donor. The all-internal 32 KiB candidate refused admission. Per-frame DMA lost completion callbacks after repeated requests; 1,644 successful batch requests are below the historical failure region. CPU copy remains the reference. No new DMA is admitted.

The new code does not import or alter undocumented RF acquisition. It starts from a **synthetic IQ8 block interface**, suitable for independent numerical evaluation. Source review covered the retained r8 patch, queue profile builder, S3 synthesis, prior-art dossier and pinned ESP-DSP FFT header. Full upstream ESP-SDR/IDF source archaeology and live adapter integration remain open.

## Candidate architecture and accounting

```
generated IQ8 block -> serialized bounded slot queue -> resident DSP -> bounded result
                        (2 internal or 2 internal + 6 PSRAM)
separate model: production -> processing completion queue -> atomic export admission -> service/drain
```

Queue ownership: copy on offer, borrowed pointer on peek, release only after processing. No concurrent access is supported by this portable state machine; dual-core admission needs synchronization, not merely assigning tasks. No DMA descriptors or zero-copy claims. Target batching drains four at a time within a serialized synthetic loop, not independent scheduled producers. Application timing excludes printing, but wall includes signal generation. Queue counters are 64-bit, essential conservation remains enabled in every profile. Firmware fails closed on allocation refusal. The actual static/dynamic target usage and optimized FFT performance require CI/board evidence.

| Profile | Mode | Notes |
|---|---|---|
| reference | raw preview | two internal slots, stage timing off |
| timed | raw preview | same slots and workload, stage timers on |
| batch | raw preview | eight slots, six in PSRAM, four-block drain |
| spectrum128 / spectrum512 | periodic Hann complex FFT | portable radix-2 versus pinned ESP-DSP, power averaged over all complete windows; code-domain, no RF calibration |
| decim | 4x | 33-tap Hamming-windowed low-pass FIR, float/Q15 independently evaluated, causal output index includes 16-input-sample group delay |
| trigger | single bounded event | energy hysteresis, 128 samples before, trigger sample and 128 after; reset incomplete event on discontinuity |
| stats | energy sum | 64-bit aggregate, normalized externally |

The target reports a final average spectrum and at most 512 preview pairs (not a sustained output stream). Spectrum128 uses four windows per block, spectrum512 one; model compact rows are a separate hypothesized wire contract. The host evaluator reads saved log text only and can make an SVG; no serial control. Native tests include independent direct DFT, fixed/float FIR bounds and alias rejection, full queue and duplicate-release refusal, counter crossing 32 bits, restart and discontinuous triggers. No recorded physical captures are reprocessed by this new specimen.

### Throughput budget (model, nominal 125,000 pairs/s)
A 512-pair frame every 4,096 us implies 256,835.94 framed B/s. Under the retained device-event service estimate 253,009 B/s, nominal deficit is 3,826.94 B/s (distinct from fitted observed queue slope). Each copy of every IQ8 payload moves 250,000 B/s of reads and 250,000 B/s of writes; queue transfers and framing can add more; the synthetic queue also copies an index. SRAM and PSRAM placement must be measured separately. DMA request/completion counters are intentionally absent because this candidate starts no DMA.

| Model export | Hypothetical bytes / cadence | B/s |
|---|---:|---:|
| raw / batched raw | 1052 / block | 256835.94 |
| decimation 2 | 540 / block | 131835.94 |
| decimation 4 | 284 / block | 69335.94 |
| compact spectrum128 | 156 / 4 blocks | 9521.48 |
| compact spectrum512 | 540 / 4 blocks | 32958.98 |
| stats | 64 / 16 blocks | 976.56 |
| event | 542 / event | rate-dependent |

Decimation wire budget assumes steady full blocks, no warm-up or discontinuity; spectral rows assume hypothetical 8-bit log-power quantization and one summary per four blocks. The target currently emits floating-point average powers, not that wire format. Reduced export volume does not increase raw acquisition throughput. The model approximates processing completions and service at block boundaries, retains partial queued bytes, atomic record rejection, overlapping stalls, delayed jobs, restart and refused allocations; it cannot reproduce USB transactions, concurrent DMA, host read scheduling or real-time deadlines. Model time ends with possible pending work; do not treat undrained results as loss-free delivered data.

## Reproduction and validation

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror pipeline.c native_test.c -lm -o s3-test
./s3-test
# From repository root:
python -m unittest tests.test_s3_sustained_pipeline -v
python tools/s3_sustained_model.py --output model.json
python tools/s3_sustained_evaluator.py saved-synthetic-log.txt --svg spectrum.svg
```

Build profiles with exact ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c` checkouts:
```sh
idf.py -C specimens/s3-sustained-pipeline -B build-s3-spectrum -D IDF_TARGET=esp32s3 -D SDKCONFIG=build-s3-spectrum/sdkconfig -D LAB_PROFILE=spectrum512 -D ESP_DSP_DIR=/path/to/esp-dsp build
```
Hosted workflow builds all eight profiles independently, saves map, ELF, app, config, CMake cache, compile commands and exact hashes. Neither local toolchain availability nor hosted build implies physical qualification. Use CI run and artifact receipts rather than asserting build success from source. The pinned donor uses quad PSRAM 40 MHz; the standalone candidate requires PSRAM, with no all-internal fallback. Existing receiver guards are untouched and must be revalidated if a live adapter is subsequently admitted.

## Luna handoff (no execution in this mission)

1. Review native qualification and exact target image receipts. Keep the donor r6/r8 as immutable controls. Do not use synthetic firmware as a receiver image.
2. If approved for physical radio-disabled testing, compare reference/timed and batch using identical finite synthetic workloads; record internal/PSRAM allocation, processing/copy and wall times, failures, numerical bounds. Compare ESP-DSP with portable FFT before any RF integration. These are compute and ownership tests only.
3. Freeze a shared numerical interface for Sol A: signed interleaved IQ8 codes, complex pair index, nominal pair rate, gaps explicit, FFT unshifted order, periodic Hann coherent-gain normalization (not PSD), decimation causal timestamps and group delay. No dependency on Sol A infrastructure.
4. Live integration remains a separate HOLD gate: audited input adapter to existing decimated blocks, concurrency ownership validation, monotonic acquisition/processing/export counters, repeatable raw reference/telemetry crossover, explicit USB transport experiment. Preserve RF-ring and fail-closed admission guards, no board changes here. Validate long-duration completion behavior without assuming batching solves DMA faults.

**Open:** actual receive-only new pipeline, independent acquisition/export tasks, live raw/decimated/compact-spectrum transport, continuous trigger/re-arm, DMA callbacks, USB driver crossover, physical timing, data from authorized recorded replay, new exact compiled images pending CI. This is an initial executable slice, not the full mission definition of done.
