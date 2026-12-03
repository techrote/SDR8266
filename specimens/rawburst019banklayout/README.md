# RAW32 compile-only bank layout candidate

This isolated specimen is based on the TX021-pinned RAW32 0.1.9 receiver source.
The pinned specimen at `specimens/rawburst019` remains byte-exact. This copy adds
only compile-time storage geometry and separately named build environments.

## Candidate geometries

- `31x64-scratch64`: 31 records × 64 RAW32 words plus one 64-word scratch block
  uses exactly 2,048 words in the existing saved-word array. The 31 metadata
  records use 496 bytes.
- `32x64-direct`: 32 records × 64 words fill the same 2,048-word array exactly,
  provided a future acquisition helper copies into each final destination. Its
  metadata uses 512 bytes. That helper is not implemented or qualified.

Both variants preserve the hardware capture base and exact 16-word (64-byte)
hardware guard. Metadata is separately placed in BSS; map comparison against
this specimen's same-source baseline checks exact metadata size and BSS growth.
A map pass establishes static ELF geometry only. Runtime heap, bank acquisition,
copy timing, target execution and physical behavior are **NOT-RUN** or
**NOT-IMPLEMENTED**.

## Build and receipt

From the repository root, run:

```powershell
.venv\Scripts\python.exe tools\build_rawburst019_bank_layout_candidate.py --force
```

The script verifies the original pinned source/config hashes, builds the copied
baseline and both candidate targets, validates their linked maps and image
headers, and writes hash-linked records under `evidence/build/`. The outputs
must not be flashed.
