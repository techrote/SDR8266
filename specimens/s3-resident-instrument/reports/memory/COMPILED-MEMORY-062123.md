# Final-source compiled memory and admission model

**Source:** `062123a97105ba2ab1595f95bd68c6a6e115a0b9`  
**Tree:** `3ef5ab0e647795ab92b6659d0c4d61e219a48ff7`  
**Evidence class:** COMPILED_ARTIFACTS_PLUS_DECLARED_ALLOCATION_MODEL. Target runtime and hardware heap peaks remain unmeasured.

The final sixteen ordinary target receipts passed independent verification: 415 declared files rehashed, ELF section tables decoded, compiled ABI records bound to the exact source/tree/ELF, task allocation plans recomputed, and actual profile/memory/generator/compressor/ESP-DSP compile guards checked. Both complete configuration sets were required; duplicated batches and source mismatches are refused. The JSON contains all 32 sequential/concurrent allocation rows and per-image receipt, ELF, image, SDK configuration, compiled-type and task-plan identities.

The final source changes host test scheduling and malformed-record handling, workflows and documentation. The exact target allocation recipe is unchanged from fabc. All 32 allocation rows, including their static section totals, match that checkpoint. This conclusion was checked against the newly compiled final artifacts, not inferred solely from the source diff.

## What is allocated

The compiled owner `run_state` is 15,136 bytes and is counted once. It contains the 8,064-byte graph, 3,376-byte task context, 2,064-byte task report, 1,608-byte generated-source state and their enclosing members/alignment. Embedded static task controls are 340 bytes each; the event control is 36; each queue slot is 48. Worker stack requests use the actual one-byte target StackType_t.

| Task/queue placement | Sequential internal | Sequential PSRAM | Concurrent internal | Concurrent PSRAM |
|---|---:|---:|---:|---:|
| SRAM | 50,560 | 0 | 66,944 | 0 |
| PSRAM | 1,408 | 49,152 | 17,792 | 49,152 |
| Hybrid | 13,696 | 36,864 | 30,080 | 36,864 |

Those task/queue rows exclude the owner and graph workspaces. The concurrent difference is exactly the three 4,096/8,192/4,096-byte worker stacks. Control structures are already in the owner; adding them again would double-count memory.

Every placement uses sixteen 256-pair sample slots: 4,096 pairs total. The hybrid layout uses eight internal and eight external slots in a fixed round-robin ownership cycle. It therefore accesses PSRAM regularly, rather than using it only when an internal queue fills. Summary export stays internal; raw/event export and event retention use PSRAM. All placements have the same nominal queue duration: 128/64/32.768/16.384/8.192 ms at 32/64/125/250/500 ksps respectively. Placement alone does not increase burst capacity.

## Selected concurrent payload requests

The following totals include owner, tasks, queues and graph hot/cold allocations. ESP-DSP library payload is separate because its allocation domain must be established from runtime heap deltas under the selected SDK policy.

| Configuration | Internal payload | PSRAM payload | Separate ESP-DSP service payload |
|---|---:|---:|---:|
| channel-sram-esp-dsp-lookup-log10 | 84,112 | 0 | 0 |
| diagnostic-sram-esp-dsp-lookup-log10 | 100,528 | 0 | 960 |
| event-sram-esp-dsp-lookup-log10 | 90,800 | 0 | 0 |
| hybrid-sram-esp-dsp-lookup-log10 | 95,664 | 0 | 480 |
| multichannel-sram-esp-dsp-lookup-log10 | 90,400 | 0 | 0 |
| raw-reference-sram-esp-dsp-lookup-log10 | 82,112 | 0 | 0 |
| spectral-fast-sram-esp-dsp-lookup-log10 | 84,544 | 0 | 224 |
| spectral-hires-sram-esp-dsp-lookup-log10 | 101,568 | 0 | 1,984 |
| diagnostic-sram-portable-analytic-log10 | 102,576 | 0 | 0 |
| diagnostic-sram-portable-lookup-log10 | 102,576 | 0 | 0 |
| event-hybrid-esp-dsp-lookup-log10 | 45,232 | 45,568 | 0 |
| event-psram-esp-dsp-lookup-log10 | 32,944 | 57,856 | 0 |
| hybrid-hybrid-esp-dsp-lookup-log10 | 50,096 | 45,568 | 480 |
| hybrid-psram-esp-dsp-lookup-log10 | 37,808 | 57,856 | 480 |
| spectral-fast-sram-esp-dsp-lookup-threshold | 84,544 | 0 | 224 |
| spectral-hires-sram-portable-lookup-log10 | 105,664 | 0 | 0 |

These are requested payload bytes, not measured peak heap consumption. Exclusions are allocator metadata/alignment loss and fragmentation, USB driver/rings, SDK system tasks, the existing 8,192-byte main task stack, and the separate diagnostic benchmark stage. The ordinary service additionally requires at least 16,384 internal bytes free and a 4,096-byte largest block after task admission. A sum of payload and residual gates does not prove that a fragmented real heap will admit a configuration.

The `esp-dsp` request label on RAW, CHANNEL, MULTICHANNEL and EVENT does not activate an FFT backend. Actual `SRI_USE_ESP_DSP=0` prevents its service initialization, so their separate library allocation is zero. Portable DIAGNOSTIC links optimized kernels for comparison during a prior benchmark while its resident portable service also has zero ESP-DSP initialization payload. The 2,048-point diagnostic benchmark's separate 8,192-byte twiddle plus 3,968-byte bit-reversal allocation is outside these service-stage totals. Smaller selected FFT services use ROM/static twiddles and the checked bit-reversal payload only. The 1,020-byte threshold table is linked flash rodata in all final images, with no extra dynamic allocation.

## Transport and runtime interpretation

A default raw record holds 256 complex IQ8 pairs: 512 payload bytes plus the 64-byte SRI2 header. At the nominal 125 ksps workload this requires 281,250 framed bytes/s before metadata. The retained physical goodput anchor is approximately 252 kB/s framed, so memory availability cannot by itself make sustained raw forwarding feasible. The 16 KiB raw lane holds 28 complete default frames, or 7,168 pairs / nominal 57.344 ms without service; event and summary reserves are independent and are not borrowed by raw traffic.

The task API records free heap before allocation, after admission and after task cleanup, with cumulative minima and stack watermarks. The current SRI_TARGET console reports admission plus minima since boot; it does not print the two post-task-cleanup free fields. Its minima are not independent per-profile peaks, and cleanup fields in the API would still cover task storage rather than the subsequently freed graph, owner and library. Local comparison should reset or establish a baseline and retain this measurement scope. No measured full-application heap restoration is claimed here.

Deadlines assume finite production callbacks. Sequential execution cannot preempt a callback that violates that contract; concurrent failure reports STUCK_HELD, preserves shared allocations and refuses restart. Export priority selects EVENT, SUMMARY and RAW between complete frames; a partial record remains active so priority does not corrupt framing. Driver-accepted bytes still require a separate host CRC receipt.

The ordinary SRAM images do not require PSRAM. The explicit PSRAM/hybrid candidates require the actual applicable 2 MiB quad configuration at 40 MHz; the source rejects another detected capacity. Existing receiver linker/ring checks and the original 20 KiB post-Wi-Fi residual gate remain separate and unchanged. This ordinary-image audit does not waive those receiver gates.

## Exact artifacts and reproduction

Primary workflow: `48709853096` at the source above. Baseline artifact `16486265340`, archive SHA-256 `51cfb7c6348d03161e0161c1fa56d6dc04b13cb029b8cccab38e3ae92e025776`. Memory artifact `16485502035`, archive SHA-256 `af9eff15c8e3b0c03ed5bb7dc10f17558497bb1ba4f7fdc3fbbe8904c3fe9a6b`. All individual files were independently rehashed after the archive checks.

Use the supplement auditor with `--source 062123a97105ba2ab1595f95bd68c6a6e115a0b9 --artifacts <baseline-directory> <memory-directory> --output <report-directory>`. Its direct output uses the source prefix `compiled-memory-0621`; this report retains the same JSON/CSV bytes under the clearer `062123` delivery names. The auditor accepts only explicitly reviewed source/tree/recipe hashes and still validates all actual target artifacts.

The matching final lifecycle report qualifies host ownership under actual OS threads and sanitizers. Neither report establishes target DSP throughput, target concurrency timing, physical SRAM/PSRAM contention or live USB goodput. Those finite radio-disabled measurements are the next local evaluation stage after current board identity, owner authorization and restoration baseline have been established.
