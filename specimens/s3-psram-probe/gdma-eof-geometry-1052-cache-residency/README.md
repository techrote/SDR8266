# ESP32-S3 GDMA destination-cache residency discriminator

This standalone ESP-IDF specimen investigates CPU-visible PSRAM bytes around
the 1,052-byte GDMA EOF boundary. It keeps the previously studied descriptor
geometry fixed and changes whether the destination cache lines are cold or
explicitly read into the CPU cache before the operation.

The firmware is radio-off. It uses the enrolled ESP32-S3 AHB-GDMA/PSRAM test
path only; it does not initialize Wi-Fi, the PHY, or an RF transmission path.

## Fixed geometry and arms

Each run uses a 1,152-byte, 32-byte-aligned PSRAM allocation and a shared
destination at offset 64. The receive descriptors transfer 33 and 1,019 bytes
(1,052 bytes total); the terminal TX descriptor extends the source by five
bytes and uses a configured burst of 32 bytes. The examined 31-byte window is
at destination offsets `[1052,1083)`, spanning the EOF edge and the remainder
of its 32-byte cache line.

For each full-allocation prefill (`0xA5` and `0x5A`), the firmware runs:

- `DMA_COLD`: invalidate after the C2M pre-operation sync; do not read the
  destination window before GDMA.
- `DMA_WARM`: read and save the window after that sync and before GDMA.
- `NO_DMA_WARM`: matching warm-cache control with no transfer.
- `CPU_ZERO_WARM`: matching warm-cache control, writing zeros only to
  `[1057,1083)` before the post-operation M2C sync.

Each of the eight conditions is repeated three times per board by default.
The firmware snapshots CPU-visible window bytes as soon as both GDMA channels
report idle and before the M2C sync, then snapshots again after M2C. It emits
the saved warm bytes only after taking the pre-M2C snapshot, so serial output
cannot precede that measured read. The complete post-M2C allocation and
descriptor records are retained for offline checking.

The experiment distinguishes cache-visible states and compares them with
no-transfer and known-CPU-write controls. A byte pattern alone does not prove
which bus master wrote it or establish the silicon's internal transaction
semantics.

## Build

The build script checks the pinned ESP-IDF v5.5.5 commit and the required
GDMA/cache instrumentation patch before building. It produces an application-
only image and a SHA-256-bound build receipt:

```powershell
& .\build.ps1
```

The candidate image is written to
`../artifacts/s3-gdma-eof-geometry-1052-cache-residency-0.1.0.bin`.
The matching `.build.json` receipt records source hashes, SDK configuration,
instrumentation hashes, memory use, geometry, and the no-radio scope.

## Physical campaign

The paired runner first preflights both enrolled board identities against the
radio-off restoration baseline. It flashes only the app partition, captures
the preregistered matrix on each selected board, and restores and preflights
that baseline in a `finally` path. Campaign directories are never overwritten.
Do not bypass these identity, image-hash, capability-mode, or restore checks.

```powershell
& .\run_physical_campaign.ps1
```

The default captures three repetitions on each enrolled S3. Receipts are
written under
`evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/`.
The campaign does not transmit RF. A failed or incomplete capture is retained
and reported; it is not interpreted as a passing DMA result.

## Offline analysis and evidence scope

The capture tool validates protocol identity, condition completeness, cache
window placement, alignment, control behavior, descriptor data and the full
allocation. The comparison tool matches the complete condition/repetition
matrices between board receipts and reports per-row allocation hashes and
outcomes. The source-tail analyzer is retained as a separate analysis because
it checks a different descriptor-side hypothesis.

Host fixtures and parser tests validate software behavior only. A successful
build proves that the candidate can be produced with the pinned toolchain. A
physical capture proves only the observations in its receipt. Neither is a
general ESP32-S3 SDR or RF-performance qualification.

## Paired physical result — 2026-12-05

S3-A/COM16 and S3-B/COM27 each completed all 24 records and were restored
app-only to the IQTEL2 radio-off baseline. Both passed final preflight. All
24 cross-board condition/repetition pairs matched. Each board's 12 DMA runs
remained target `FAIL`; the six NO_DMA and six CPU_ZERO controls passed.

In all six DMA_WARM repetitions per board, the pre-M2C CPU snapshot retained
the selected 31-byte canary, while the post-M2C snapshot showed five marker
bytes followed by 26 zeros. In all six DMA_COLD repetitions, the pre-M2C
snapshot already matched that post-M2C pattern. NO_DMA preserved the canary
in both snapshots, and CPU_ZERO produced the expected five canary bytes plus
26 zeros in both snapshots. This demonstrates a cache-residency effect on
CPU-visible pre-M2C bytes for this test, but does not identify the source of
the DMA suffix zeros or the underlying hardware mechanism.

See the [paired comparison report](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md)
and [raw evidence](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/).
The app image SHA-256 is `DF855DA37D28E6C466569EEBB6E15C5B023BA38C18A57D3A79CE17272391BA71`.
No Wi-Fi/PHY or RF path ran.

The measured cache effect agrees with the
[ESP-IDF v5.5.5 ESP32-S3 memory-synchronization guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/mm_sync.html).
The pinned implementation requires aligned cache-line ranges unless
`UNALIGNED` is requested (and disallows `UNALIGNED` for M2C). This specimen
syncs the full allocation, which is 64-byte aligned and 1,152 bytes long;
both satisfy the reported 32-byte line constraint. The exact local source
hashes and the M2C/C2M implementation details are in the
[paired report](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md).
