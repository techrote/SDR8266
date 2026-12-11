# Compiled task and application memory budget — 8216 source checkpoint

**Disposition: experimental / Draft / HOLD. Evidence: actual Xtensa artifacts plus a source-bound allocation model. Physical peak memory and runtime admission are not measured.**

The independent audit rehashed **374 declared files across all 16 ordinary target configurations**, verified every ELF32 Xtensa identity, independently decoded the ELF section tables, matched compiled type evidence to each ELF/source/tree, and recomputed every supplied task allocation plan. It checked the actual compiler definitions, 1-kHz RTOS tick, 8-KiB main-task stack, and the internal-only versus quad-PSRAM SDK choices. All checks passed.

The exact source is [`8216a5c1d771fc68346f3503a2026cbde978558a`](https://github.com/techrote/SDR8266/commit/8216a5c1d771fc68346f3503a2026cbde978558a), tree `313e064046dcd96af6470e1eaac45a90c998c4d0`, from [workflow 48705584094](https://github.com/techrote/SDR8266/actions/runs/48705584094). The pinned SDK is ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and ESP-DSP is `a53a0756833c045311ea1d79a2badf495cdfde4c`. These are compilation receipts; no image was executed or flashed by this audit.

## Actual compiled ownership

| Compiled Xtensa object | Bytes | Treatment |
|---|---:|---|
| Enclosing application `run_state` | 15,136 | One internal allocation; count once |
| Resident graph | 8,064 | Already embedded in `run_state` |
| Task adapter context | 3,376 | Already embedded in `run_state` |
| Completed task report | 2,064 | Already embedded in `run_state` |
| Lookup source state | 1,608 | Already embedded in `run_state` |
| One sample descriptor/slot | 48 | Sixteen descriptors are separately allocated |
| Sample metadata | 40 | Included in each slot |
| Static task control | 340 | Three already embedded in task context |
| Static event-group control | 36 | Already embedded in task context |
| `StackType_t` | 1 | ESP-IDF stack-byte requests map directly to bytes |

The common ownership state is larger than a minimal single-purpose raw sender because the selectable instrument graph retains its observer, reporting, record assembly and source state. Optional FFT/window and channel working buffers are allocated only where used. The threshold power table contributes 1,020 bytes of linked flash rodata in these images; it is not heap or a per-frame allocation, and remains linked under log10 selections because the graph supports runtime compressor selection.

## Bounded task requests and placement

The application declares sixteen 256-pair slots, eight internal slots for the hybrid layout, event/summary/raw capacities of 16/8/16 KiB, and concurrent worker stacks of 4/8/4 KiB. The task-only requests are:

| Mode | Layout | Internal payload bytes | PSRAM payload bytes |
|---|---|---:|---:|
| Sequential | SRAM | 50,560 | 0 |
| Sequential | PSRAM | 1,408 | 49,152 |
| Sequential | Hybrid | 13,696 | 36,864 |
| Concurrent | SRAM | 66,944 | 0 |
| Concurrent | PSRAM | 17,792 | 49,152 |
| Concurrent | Hybrid | 30,080 | 36,864 |

These totals comprise 1,408 internal bytes of descriptors, queue timestamps and discard scratch; 8,192 sample-pool bytes; 40,960 export-ring bytes; and, in concurrent mode, 16,384 internal worker-stack bytes. They exclude the enclosing owner allocation and graph workspace, which are added in the next table. Static task/event controls must not be added a second time.

The **hybrid sample pool is a fixed round-robin pool with eight internal and eight PSRAM slots**. It regularly accesses PSRAM as cursors advance; it is not an overflow-only cold spill tier. Its summary ring stays internal, while raw and event export rings use PSRAM. In the PSRAM layout all sample and export rings are external, while descriptors, discard scratch and worker stacks remain internal. All graph hot workspaces remain internal. Event retention follows the selected memory layout.

All layouts hold the same 4,096 complex sample pairs. Nominal full-pool duration is 128 ms at 32 ksample/s, 64 ms at 64 ksample/s, 32.768 ms at 125 ksample/s, 16.384 ms at 250 ksample/s, and 8.192 ms at 500 ksample/s. These are arithmetic capacity/rate bounds; they do not measure actual burst tolerance or deadline behavior. Placement alone does not enlarge the pool.

## Application payload requirements

The following concurrent-mode totals add the actual 15,136-byte owner and reviewed default graph workspaces to the selected task allocation plan. They include the configured IQ16 channel batches. Each graph-hot request is internal; graph-cold retention is internal for SRAM and external otherwise.

| Instrument | Layout | Graph hot bytes | Graph cold bytes | Explicit internal payload | Explicit PSRAM payload | Separate ESP-DSP heap payload |
|---|---|---:|---:|---:|---:|---:|
| RAW-REFERENCE | sram | 16 | 16 | 82,112 | 0 | 0 |
| SPECTRAL-FAST | sram | 2,448 | 16 | 84,544 | 0 | 224 |
| SPECTRAL-HIRES | sram | 19,472 | 16 | 101,568 | 0 | 1,984 |
| CHANNEL | sram | 2,016 | 16 | 84,112 | 0 | 0 |
| MULTICHANNEL | sram | 8,304 | 16 | 90,400 | 0 | 0 |
| EVENT | sram | 16 | 8,704 | 90,800 | 0 | 0 |
| HYBRID | sram | 4,880 | 8,704 | 95,664 | 0 | 480 |
| DIAGNOSTIC | sram | 9,744 | 8,704 | 100,528 | 0 | 960 |
| EVENT | hybrid | 16 | 8,704 | 45,232 | 45,568 | 0 |
| EVENT | psram | 16 | 8,704 | 32,944 | 57,856 | 0 |
| HYBRID | hybrid | 4,880 | 8,704 | 50,096 | 45,568 | 480 |
| HYBRID | psram | 4,880 | 8,704 | 37,808 | 57,856 | 480 |

Sequential totals subtract 16,384 worker-stack bytes from the corresponding internal request. Their execution uses the already existing 8,192-byte main-task stack, whose allocation is outside these application payload totals.

The independently compiled portable HIRES alternative requests 105,664 internal payload bytes in concurrent SRAM mode; portable DIAGNOSTIC requests 102,576. Both analytic and lookup DIAGNOSTIC images retain the same owner layout. The threshold-compression FAST image has the same dynamic workspace requests as log10 FAST. `compiled-memory-8216.csv` retains all 32 selected-image/mode combinations without collapsing these alternatives.

Spectrum workspace is `19*N` bytes for an external ESP-DSP backend and `23*N` for the cached portable backend, rounded for 16-byte alignment and accompanied by a 16-byte graph allocation offset. The multistage CHANNEL hot workspace is 2,016 bytes; three-channel MULTICHANNEL uses 8,304 bytes. Default event storage is 8,704 bytes: 256 prehistory pairs plus two bounded 2,048-pair capture slots, all IQ8.

ESP-DSP's separate library allocations are kept explicit. The reviewed pinned implementation allocates 224, 480, 960 or 1,984 bit-reversal bytes for the ordinary configured FFT sizes 128, 256, 512 or 1,024. Small transforms use the static/ROM twiddle table rather than allocating another `N*4` heap buffer. The build preserves an `esp-dsp` backend request label for nonspectral RAW/EVENT/CHANNEL profiles, but their actual `SRI_USE_ESP_DSP=0` compile guard disables initialization and CMake omits the FFT component. Those images have zero library heap payload. The audit now checks the actual compile guard against `esp_dsp_selected` rather than inferring allocation from the request label. Its actual memory-domain effect must be checked with the emitted runtime heap deltas under the selected SDK policy.

The DIAGNOSTIC pre-service benchmark separately initializes a 2,048-point library configuration, which requires 8,192 twiddle bytes plus 3,968 bit-reversal bytes, and allocates its own temporary test buffers. Those earlier finite benchmark allocations are not simultaneous with the normal service request table. They prevent this table from being mistaken for the diagnostic application's overall boot-to-return peak.

## Compiled static sections

Independent ELF section decoding gives these ordinary SRAM/ESP-DSP/log10 image values:

| Instrument | DRAM data/BSS/noinit bytes | IRAM vectors/text/data/BSS bytes | Flash text/rodata/appdesc bytes | Firmware image bytes |
|---|---:|---:|---:|---:|
| RAW-REFERENCE | 13,596 | 59,687 | 177,908 | 249,136 |
| SPECTRAL-FAST | 13,668 | 59,855 | 198,796 | 270,240 |
| SPECTRAL-HIRES | 13,668 | 59,855 | 198,796 | 270,240 |
| CHANNEL | 13,596 | 59,687 | 177,908 | 249,136 |
| MULTICHANNEL | 13,596 | 59,687 | 177,908 | 249,136 |
| EVENT | 13,596 | 59,687 | 177,908 | 249,136 |
| HYBRID | 13,668 | 59,855 | 198,796 | 270,240 |
| DIAGNOSTIC | 13,692 | 59,855 | 218,232 | 289,696 |

Alias/dummy/alignment regions are not counted as independent application allocations. IRAM and DRAM address spaces are not treated as independent full-chip SRAM budgets. These linker quantities are separate from heap requests and available runtime heap. The JSON includes per-image ELF, firmware, SDK configuration, compiled-types and allocation-plan hashes.

## Admission, transport and local measurement

The allocator completes admission before worker start gates open. The ordinary task gate retains at least 16,384 internal free bytes and a 4,096-byte largest internal block after all explicit allocations. External task profiles require the verified applicable 2-MiB physical PSRAM size. These are refusal conditions, not proof of low latency or sufficient peak headroom. The separately gated receiver candidate retains its original, stricter 20-KiB post-Wi-Fi admission requirement and RF-ring linker constraints.

Allocator headers, alignment loss, fragmentation, USB driver/rings, SDK tasks, the existing main-task stack and unresolved library-domain effects are excluded from requested payload arithmetic. Physical measurements must record initial/admitted/free-after-cleanup values, largest blocks, stack watermarks and memory minima with their declared scope. Task report minima are named as global-since-boot values and may include previous diagnostic/finite runs. Memory layout, warm-cache observations and successful compilation cannot substitute for those measurements.

The raw export ring has its own 16-KiB reserve. With a 256-pair IQ8 block, each raw SRI frame is 512 payload bytes plus 64 framing bytes. Its data-only rate is therefore **281,250 B/s at the nominal 125,000-pair/s workload**, before configuration and statistics. This exceeds the earlier approximately 252-kB/s framed-service anchor; it is a format/rate calculation, not a measured failure of these images. Twenty-eight whole 576-byte records fit the raw ring, representing 7,168 pairs or 57.344 nominal milliseconds with no service. The event and summary reserves cannot be silently borrowed by raw traffic. Compact spectra and selective events address this transport demand directly.

The real host-thread lifecycle campaign complements the memory model. [Hosted run 48706389662](https://github.com/techrote/SDR8266/actions/runs/48706389662) at source `07470f71412623e7a9a65fc50984e965b4e2745a` passed 69 production-adapter cases on GCC/Clang sanitizers, ThreadSanitizer and Windows MSVC, including partial startup, all worker-stack refusal sites, 48 safe restarts and genuinely held-callback ownership. Its class is `HOST_CONCURRENCY_NOT_RTOS_TIMING`. A `STUCK_HELD` context keeps all reachable memory alive, withholds an unsafe owner-statistics snapshot and refuses restart; only subsequent local fault handling can establish physical recovery.

## Reproduction and limits

The reviewed source recipe is explicitly guarded in `labs/audit_target_memory.py`. Run it against the two downloaded, extracted 8216 ordinary-target artifacts:

```sh
python specimens/s3-resident-instrument/labs/audit_target_memory.py \
  --artifacts path/to/sri-targets-baseline path/to/sri-targets-memory \
  --output build/compiled-memory-8216
```

It requires exactly the sixteen expected source-bound receipts and checks every declared file before using the compiled ABI. A changed application recipe or source checkpoint is refused until reviewed rather than silently applying stale formulas. The reusable `labs/task_resources.py` can separately plan declared task configurations from a matching compiled-types receipt. No result here establishes sustained S3 processing throughput, actual PSRAM contention, physical memory peaks, RF behavior or board-population reliability.
