# GDMA fixed-RX TX-tail continuation v0.1.0

This is an isolated, radio-off successor to the source-tail discriminator. It holds the RX geometry at exactly 1,052 bytes and changes the declared TX length only for PSRAM two-descriptor splits:

    TX length = 1052 + ((32 - (first RX cut mod 32)) mod 32)

This exposes enough of the patterned internal-SRAM source tail (D0..EF, beginning at source byte 1052) to cover the candidate offset shortfall for each 32-byte split cut. SRAM and single-descriptor controls keep TX at 1,052 bytes. The capture receipt records RX and TX lengths independently for every condition and repeat.

The firmware does not initialize Wi-Fi/PHY or expose RF transmission. This finite GDMA memory-to-memory experiment does not establish RF acquisition, continuous capture, or general PSRAM DMA behavior.

## Build

Build with the pinned ESP-IDF 5.5.5 and GDMA v3.20 worktree:

    .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-continuation\build.ps1

The script creates a distinct v0.1.0 build directory, firmware artifact, size report, and hash-linked build receipt under specimens/s3-psram-probe/artifacts/.

## Physical campaign

The runner performs read-only identity and baseline preflight, writes only the app partition, verifies the new capability, captures the matrix, restores the IQTEL2 radio-off application, and checks final preflight. Preserve incomplete attempts.

Commissioning smoke on S3-A:

    .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-continuation\run_physical_campaign.ps1 -Boards @('S3-A') -Repetitions 1 -AttemptName physical-attempt00

Paired three-repeat campaign:

    .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-continuation\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3

Evidence is written under evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/. The run captures raw descriptor bytes, source backing, inter-segment canaries, board receipts and restoration evidence.

## Receipt-checked analysis

After a complete paired campaign:

    python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-continuation\summarize_tail_continuation.py --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-continuation-20261204\physical-attempt01 --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-continuation-20261204\physical-attempt01\derived-comparison

The summary rechecks source backing, per-trial TX/RX extents, raw data, board identity, candidate/build hashes, matrix, restore receipts and final radio-off preflight. A candidate source-offset association is not a hardware-mechanism proof. If the marker appears at predicted positions, that demonstrates the explicitly extended source stream supplied those bytes in this finite profile; absence does not explain the zero fill.

## Experimental question

The preceding discriminator kept the TX descriptor at 1,052 bytes. It could not tell whether the zero-filled candidate source-offset shortfall was caused by bytes missing from the declared TX stream. This experiment adds only the minimum continuation needed by each PSRAM split cut while retaining fixed RX accounting and SRAM/single-descriptor controls.

Report target PASS/FAIL, raw byte signatures, cross-board repeatability, candidate-source offsets, and the exact extension used for each condition separately. Do not infer a general GDMA, cache, or PSRAM mechanism from this specimen alone.

## Paired physical result — 2026-12-04

The S3-A/COM16 commissioning smoke completed all 26 conditions: 10 PASS and 16 target FAIL. It reported the complete D0.. source tail at every nonzero-extension PSRAM split candidate position. The 156-trial paired S3-A/COM16 and S3-B/COM27 campaign completed with 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched; all 60 byte-bearing raw segment hash pairs matched, while 18 matching target-timeout pairs had no bytes.

Across the 60 PSRAM split trials with nonzero TX extension, all 804/804 candidate-tail byte positions matched the captured source fixture and all 60 sequences were exact on both boards and every repeat. Per cut, TX was 1,055 (+3) bytes for cut 29, 1,054 (+2) for cut 30, 1,053 (+1) for cut 31, 1,083 (+31) for cut 33, and 1,082 (+30) for cut 34. RX remained fixed at 1,052 bytes. The cut-32 control required no continuation and exposed no marker. The extended TX stream therefore supplies these candidate source-tail bytes in this finite-copy profile. Target FAIL dispositions remain recorded because those appended bytes differ from the original 1,052-byte payload; they are not recast as target PASS.

The authoritative receipt-checked comparison is at ../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/derived-comparison-v3/derived-comparison.md (SHA-256 38565FB3B9DDE2D5B04777000D2C58C8554478F261ABBA6C81B0B9529ACFC9EB; JSON SHA-256 C64579A1C0D0AA85ED3E331BCC94A39B9F7BA59B529FFD6EB685BABC813AE737). The single-board smoke is retained at ../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt00/. The paired raw captures and restoration receipts are at ../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/.

Candidate application image SHA-256: 35B65B39856AFFEA5A6BACB2154FC5E065B4B456C3001B7E8886C8C7F57B56F1 (245,680 bytes). Build receipt SHA-256: AC0DC1A1A9589810D5EEDAF0C4682439CF4D764DD4F58C65A641AFF8A8FA2AB8. Both S3 boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. Firmware and physical test paths remained radio-off; no Wi-Fi/PHY, RF receive, transmission, or streaming path ran. Focused continuation tests passed 5/5, source-tail regression tests 6/6, flash-enrollment tests 24/24, and Python compilation passed.
