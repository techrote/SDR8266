# Fifth-source compiled memory audit

Source: `fabc8e62be26bc70327b16d9f9aebda055e0608e`
Tree: `bfaef9c9601027c0b8c2c3c756c116ac2450d915`
Evidence: **COMPILED_ARTIFACTS_PLUS_DECLARED_ALLOCATION_MODEL**. No target execution, hardware heap peak or successful physical admission is inferred.

All sixteen ordinary target receipts and 415 declared files were rehashed. ELF section tables were independently decoded as ELF32 little-endian Xtensa; source/tree/ELF-bound type records were checked; task allocation plans were recomputed; actual application compile definitions and quad-PSRAM SDK choices were checked. The JSON retains each receipt, ELF, image, SDK configuration, type and task-plan digest and all 32 sequential/concurrent allocation rows. The CSV provides the allocation and static-section table.

This source changed the DSP float-to-bit representation from `memcpy` to a C union. Review of the exact source diff and recipe hashes found no allocation, workspace, graph-default or state-layout change. Actual target owner remains 15,136 bytes, graph 8,064, task context 3,376, task report 2,064, sample slot 48, static task control 340, static event control 36 and target StackType_t one byte. Every explicit application allocation total matches the corrected 8216 report.

## Concurrent application requests

Payload bytes include owner state exactly once, task/queue allocations and graph hot/cold requests. The separate ESP-DSP column is a library initialization payload outside those totals; its memory domain still requires runtime heap deltas. All rows exclude allocator overhead/fragmentation, USB and SDK allocations, the pre-existing 8,192-byte main stack and diagnostic pre-service benchmark peaks.

| Configuration | Internal payload | PSRAM payload | Separate ESP-DSP payload |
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

The backend request label `esp-dsp` appears on nonspectral images, but their actual `SRI_USE_ESP_DSP=0` guard prevents service initialization and their library payload is zero. Portable DIAGNOSTIC links the comparison wrapper for a separate benchmark; its resident portable service still has zero library initialization payload. This report excludes that earlier benchmark stage rather than silently adding its 2,048-point allocations to every service.

The fixed hybrid pool alternates eight internal and eight external slots through the same round-robin ownership cycle; it is not an overflow-only PSRAM tier. All layouts contain the same 4,096 sample pairs, or a nominal 32.768 ms at the 125 ksps workload anchor. Hybrid summary export stays internal; raw/event lanes and event retention use PSRAM. The 1,020-byte threshold table occupies linked flash rodata, with no dynamic allocation.

The default 256-pair raw records require 281,250 framed bytes/s at nominal 125 ksps before additional metadata. That arithmetic exceeds the retained approximately 252 kB/s framed transport anchor; neither more buffering nor compiled memory feasibility demonstrates indefinite raw delivery. Full raw-reference and transport refusal accounting remain necessary.

## Source review and refusal

The supplement auditor accepts only the exact reviewed 8216, fabc and 062123 source/tree pairs. For 062123, the exact fabc-to-062123 diff contains host tests/decoder, workflows and documentation; target recipe files are unchanged. This is a whitelist established through review, not a runtime override for arbitrary future source. The 062123 artifacts must still pass all checks before any final-source report is issued.

A recheck of the original 8216 batches passed sixteen receipts/374 files with the expanded auditor. Passing fabc artifacts with the 062123 source selection was rejected with `Source checkpoint mismatch`. Repeating one eight-image batch twice was rejected because the required sixteen distinct configurations were absent.

## Artifact provenance and qualification boundary

Baseline artifact `16485358304`: archive SHA-256 `f5a88af44aecf97751ef1094d9cd5bcb862c4dad84e6e7f2db46d038f3455f40`. Memory artifact `16485410753`: archive SHA-256 `754c97317b4cbd138baafbf06fbba4430bb5cf8469bad3142e888d2616beb92a`. Both came from primary run `48708343398`.

At this source the ordinary target and receiver compile jobs passed, while the aggregate workflow retained a Windows threaded-test failure and skipped downstream packages. The memory audit therefore qualifies the stated artifact identities and declared allocation model only. The failed host drain-budget assumption, controlled reproduction and corrected independently hosted campaign are retained in the acquisition reports; they do not retrospectively turn the fifth aggregate workflow green.

Reproduce with the supplement's `labs/audit_target_memory.py --source fabc8e62be26bc70327b16d9f9aebda055e0608e --artifacts <baseline-directory> <memory-directory> --output <report-directory>`. Runtime admission and peak measurements remain part of the radio-disabled local handoff. Existing receiver linker/ring and 20 KiB post-Wi-Fi residual gates remain unchanged.
