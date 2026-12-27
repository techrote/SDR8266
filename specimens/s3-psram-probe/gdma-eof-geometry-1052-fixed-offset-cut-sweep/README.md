# GDMA fixed-offset descriptor-cut sweep v0.1.0

This radio-off ESP32-S3 specimen follows the fixed-offset burst sweep. It fixes the configured GDMA burst at 32 bytes and fixes the shared second destination at offset 64 inside a 1,152-byte allocation. It sweeps first descriptor cuts at 24, 28, 32, 33, 36, and 40 bytes. For every cut, the matrix includes a separate-allocation chain, a shared-allocation chain in PSRAM and internal SRAM, plus a single-descriptor control in both memory domains.

The matrix has 26 conditions, three repetitions per condition on S3-A and S3-B (156 trials). Each shared allocation reports the entire inter-segment gap. Radio and RF initialization are absent. The app-only campaign preflights both enrolled devices before writing, installs the candidate, captures raw descriptor bytes, restores the IQTEL2 radio-off baseline, and verifies final preflight.

## Build

Build against the pinned ESP-IDF 5.5.5 worktree and GDMA patch:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-cut-sweep\build.ps1
```

The build emits `s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-0.1.0.bin` and a hash-linked build receipt under `specimens/s3-psram-probe/artifacts/`.

## Physical capture

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-cut-sweep\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3
```

The campaign writes raw UART records and per-board flash, restore, and preflight receipts under `evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/`.

## Receipt-checked analysis

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-fixed-offset-cut-sweep\summarize_fixed_offset_cut_sweep.py `
  --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204\physical-attempt01 `
  --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204\physical-attempt01\derived-comparison
```

The derived comparison rechecks each raw capture using the independent analyzer and validates board identity, firmware hashes, the preregistered matrix, restoration receipts, and final radio-off preflight. It reports raw-byte associations against the deterministic source pattern; those associations do not establish the internal DMA/cache mechanism.

## Evidence status

No physical result is recorded here until the campaign and independent summary complete. This finite memory-to-memory experiment does not qualify RF reception, continuous streaming, or arbitrary PSRAM DMA behavior.
