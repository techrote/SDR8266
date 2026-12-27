# S3 spool-shaped PSRAM copy crossover

This isolated, radio-disabled specimen compares three deterministic copies into one guarded quad-PSRAM allocation:

1. CPU `memcpy` per frame: 1,098 full 1,052-byte frame-sized blocks plus a 908-byte final block.
2. AHB GDMA `esp_async_memcpy` per frame with data bursts disabled; each transfer completes before the internal source buffer is reused.
3. CPU staging of eight consecutive blocks (8,416 bytes) into a 32-byte-aligned internal buffer, AHB GDMA with 32-byte bursts, then one CPU copy for the 3,012-byte remainder.

The frame-shaped `IQC1` data is synthetic. It is not RF data, does not initialize Wi-Fi/PHY, and cannot transmit. The app waits for the explicit `RUN` command after boot. Each of 12 measured trials runs all three paths in a counterbalanced order. The destination is reset before each path, and the firmware checks every byte, every frame CRC, the whole-stream CRC32, both 32-byte guards, and DMA callback counts. Timed regions exclude console output and report fixture generation separately. Driver installation, submission, completion, eight-frame staging, tail staging, per-copy cycle latency, and internal/PSRAM heap values are reported independently.

## Pinned build

Build with the enrolled ESP-IDF 5.5.5 checkout at commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` and its pinned tools:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-spool-copy-crossover/build.ps1
```

The app image and hash-bound receipt are written under `specimens/s3-spool-copy-crossover/artifacts/`. The receipt records the source manifest, image SHA-256, selected sdkconfig, compiler, and `physical_execution: NOT-RUN`.

## Physical execution

The runner is restricted to the enrolled S3-A/S3-B identity map. It verifies the current radio-off baseline, ROM chip identity, and 4 MiB flash before app-only installation at `0x10000`. It sends exactly one explicit `RUN`, preserves the serial transcript, restores the qualified IQTEL2 baseline in a `finally` path, and performs a final read-only radio-off preflight. Private ROM logs remain outside the repository.

Run one board at a time and use a new attempt name for every attempt:

```powershell
python specimens/s3-spool-copy-crossover/run_physical.py --board-id S3-A --attempt-name physical-attempt01 --execute
```

The default output is `evidence/physical/auxiliary/s3-copy-crossover-20261205/<board>/<attempt>/`. Physical execution remains a finite synthetic memory-copy measurement. It does not initialize Wi-Fi/PHY, transmit, receive RF, or qualify live I/Q.

## Offline receipt analysis

After a physical capture has been authorized and independently performed, save the USB serial transcript as a text file and analyze it without connecting to hardware:

```powershell
python specimens/s3-spool-copy-crossover/analyze_copy_crossover.py `
  --input path/to/captured-copy-crossover.log `
  --build-receipt specimens/s3-spool-copy-crossover/artifacts/build-receipt.json `
  --output-dir path/to/new-analysis-directory
```

The analyzer checks the exact 12-trial order schedule, all 36 path results, copy extents, separate timing and memory fields, frame/stream CRCs, data and guard checks, radio-off declarations, and build/source/image hashes. It refuses to overwrite an existing output directory.

The offline analyzer validates all 36 path rows, their counterbalanced order, transfer timing fields, data/CRC/guard integrity, and the hash-bound build receipt. Its report does not infer physical installation or recovery from a device log; use the separate physical-run receipt for those gates.

## Physical S3-A result — 2026-12-05

The 206,816-byte ESP32-S3 candidate (SHA-256 `1CDFBE63B43A3FFA4B8ED60A9ECC6CC579BCC2D987CE4D034757B37799592A9B`) passed a 12-trial run on enrolled S3-A/COM16 at 240 MHz with 2 MiB quad PSRAM. Every trial copied the same 1,156,004-byte deterministic fixture: 1,098 full 1,052-byte frames plus a 908-byte tail. Each path appeared four times in each order position. All 36 path records passed content, per-frame CRC, whole-stream CRC, guard and completion-callback checks; expected CRC32 was `F603DB47`.

| Copy path | Median elapsed | p95 elapsed | Median throughput |
|---|---:|---:|---:|
| CPU `memcpy` per frame | 354,385 µs | 354,393 µs | 3.262 MB/s |
| AHB GDMA per frame, bursts off | 385,841 µs | 385,883 µs | 2.996 MB/s |
| Stage eight frames, 32-byte GDMA bursts, CPU tail | 300,705 µs | 300,739 µs | 3.844 MB/s |

In this workload, per-frame GDMA was 8.2% slower by median throughput than CPU copies; eight-frame staging with burst GDMA was 17.9% faster on S3-A. S3-B has now independently passed the same matrix with the same path ranking: CPU `memcpy` 3,261,981 B/s, per-frame GDMA 2,996,078 B/s, and staged/burst GDMA 3,844,254 B/s. The staged path was 17.9% faster than CPU copies on each board, with less than 0.002% board-to-board rate difference for each path.

This remains a spool-shaped synthetic memory-copy result, not a receiver improvement or RF acquisition measurement. The [paired comparison](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.md) reanalyzes both raw logs and validates each install/restore receipt; its [machine report](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.json) includes the analyzer hash. The paired result supports prototyping the staged path in the real receive spool under existing integrity, drop, memory-reserve and cadence checks, but does not yet justify adopting it.

The S3-A [physical receipt](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/physical-receipt.json), [complete serial transcript](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/serial-transcript.log), and [offline analysis](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/analysis/copy-crossover-analysis.md), together with the S3-B evidence linked by the [attempt ledger](../../evidence/physical/auxiliary/s3-copy-crossover-20261205/attempt-dispositions.md), bind both results to the candidate and restoration. S3-A attempt01 remains FAIL because a transient USB re-enumeration gap stopped it before `RUN`; its baseline restore and final radio-off preflight passed. Both boards finished on the IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. No RF command was issued.
