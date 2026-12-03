# RAW32 bank geometry candidate — 2026-12-01

## Outcome

**PASS — compile/link geometry only.** A same-source 0.1.9 baseline and two
separately named candidate environments were built from the isolated specimen
`specimens/rawburst019banklayout`. The candidate source and config hashes are
recorded in each build receipt; the pinned originals under
`specimens/rawburst019` remain byte-exact.

- `31x64-scratch64`: 31 × 64 payload words (1,984) + 64 scratch words = the
  existing 2,048-word / 8,192-byte saved buffer exactly. Metadata is 31 × 16 =
  496 bytes; linked `.bss` growth is exactly 496 bytes.
- `32x64-direct`: 32 × 64 payload words = the same buffer exactly, with no
  scratch. Metadata is 32 × 16 = 512 bytes; linked `.bss` growth is exactly
  512 bytes. This layout requires a future direct-to-final-destination copy
  helper; that helper is not implemented or qualified.

The pinned hardware capture region still begins at `0x3FFE8000`. The source's
existing guard is 16 32-bit words (64 bytes), at `0x3FFEA000` through
`0x3FFEA040` exclusive; its size and placement are unchanged in both maps.
Metadata and the saved-word array are in `.bss`, exactly sized and nonoverlapping.
The same-source baseline `_bss_end` is `0x3FFF3708`; candidate ends are
`0x3FFF38F8` (31-row) and `0x3FFF3908` (32-row).

These are static map results. Runtime heap headroom, direct-copy timing, bank
acquisition, target execution and physical reception are **NOT-RUN** or
**NOT-IMPLEMENTED**. Neither candidate image may be flashed based on this batch.

## Build identity

- Implementation commit: `a0764f32887e97514b12c99f1584f126d3c4c493`
- Candidate source: `specimens/rawburst019banklayout/src/main.cpp`, normalized
  SHA-256 `806256E8E1F953A131437219E1E5170D995B5C45C96DCD42267DA61775CFAC8B`
- Candidate PlatformIO config: `specimens/rawburst019banklayout/platformio.ini`,
  normalized SHA-256 `2B971047B1F0155963A4F4CA4E6BF8DC042B2A65D4D47025C5DBEA6E86C88FEC`
- Copied/pinned base source SHA-256:
  `21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D`
- Copied/pinned base PlatformIO config SHA-256:
  `19C81B882268B3D255ABCF1CE70EE9BD1B4A1496142629152D61D8823064278F`
- Build: PlatformIO Core 6.2.0, ESP8266 platform 4.2.1, Arduino core
  `3.30102.0`, 80 MHz, 115200 baud, `dout`; esptool 4.14.0 validated both
  image headers/checksums.

The baseline ELF SHA-256 is
`3B59FA63FAA8F78D8B69853E7A2B5D9BBFBF311D00E955171140AD197D4C0CAB`.
Candidate ELFs and images are hash-bound in the [31-row build receipt](../evidence/build/rawburst019-bank-layout-candidate-31x64-20261201.json)
and [32-row build receipt](../evidence/build/rawburst019-bank-layout-candidate-32x64-20261201.json).
The [31-row map receipt](../evidence/build/rawburst-memory-map-0.1.9-bank-layout-candidate-31x64.json)
and [32-row map receipt](../evidence/build/rawburst-memory-map-0.1.9-bank-layout-candidate-32x64.json)
bind their ELF hashes to the same-source baseline map.

## Failed attempts retained

The original [528-byte FAIL map receipt](../evidence/build/rawburst-memory-map-0.1.9-bank-layout-candidate.json)
is preserved unchanged (SHA-256
`B4636BB5BEA7783FEF84C8CB541A0351356C6D49DD06D8BDB805AEB984C60166`). It
reported `.bss` growth of 528 bytes against the expected 496. The correction
uses the separate specimen, a same-source baseline, and metadata placement that
keeps the existing saved buffer and metadata nonoverlapping; the corrected
31-row and 32-row map checks now pass.

The first post-commit receipt regeneration also stopped before completing a
build receipt because of a builder error. Exact error:

```text
NameError: name 'protected_pinned_sources' is not defined. Did you mean: 'validate_pinned_sources'?
```

The builder now passes the already-validated pinned-hash mapping into receipt
creation. The successful receipts bind the source/config as clean at the
implementation commit, include the copied-base hashes, and identify the exact
builder and map-qualifier hashes. The initial error did not affect a device or
invalidate the later successful rebuild.

## Checks

- `python -m unittest tests.test_rawburst_bank_layout -v` — 8 passed.
- `python -m unittest tests.test_rawburst_map -v` — 3 passed.
- `python -m compileall -q tools/build_rawburst019_bank_layout_candidate.py tools/qualify_rawburst_bank_layout.py tests/test_rawburst_bank_layout.py` — passed.
- `python tools/build_rawburst019_bank_layout_candidate.py --force` — PASS;
  same-source baseline and both candidate builds/maps passed.
- `git diff --check` — passed.

No hardware, serial port, radio, Pico or S3 was operated in this batch.
