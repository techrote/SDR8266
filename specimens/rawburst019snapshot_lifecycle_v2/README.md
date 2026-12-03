# RAWBURST snapshot lifecycle 0.1.9 candidate 2

This isolated firmware candidate addresses the fixed-gate failure in the
candidate 1 physical timing run. Candidate 1 remains **FAIL**: the first
10 ms checkpoint began 5,405 µs late, the point ended 15,833 µs after target,
and its 1,024-word prefix and tail scans each exceeded the 5,000 µs scan limit.
Its observed full-word comparisons, CRCs and guard checks passed. No timing
threshold is changed here.

## Successor changes

After `radioOff()` returns, this candidate executes the complete 10 ms
prefix/tail/guard point before the redundant baseline post-off memory walks.
It then calculates the post-off saved-copy CRC, performs the baseline scans and
uses the existing 100 ms point. The 10 ms prefix is checked against the saved
copy CRC recorded before radio shutdown; the 100 ms prefix is checked against
the post-off CRC. The existing saved-copy stability check binds those values.

The three lifecycle scans keep full word comparisons, exact scan counts, CRCs,
and guard coverage. Their capture-buffer reads use a direct Xtensa word load
after one scan-level `memw`, instead of `readReg()`'s per-word `memw`. The CRC
loop uses eight reflected nibble-table updates per word instead of four
function calls into the byte-at-a-time bit loop. The load remains an explicit
volatile inline assembly operation with a compiler memory clobber. Offline
tests compare the nibble algorithm to `zlib.crc32` on fixed synthetic words.

Candidate 1's built ELF shows two `memw` instructions in each prefix-scan
iteration (`0x402010c1`, `0x402010ce`) and a per-word call into `crc32Word`
(`0x402010e4`). `crc32Word` calls the byte routine four times; that routine
has an eight-iteration bit loop. Candidate 2's linked prefix, tail and guard
scans have one `memw` at each function entry (`0x402010ab`, `0x40201165`,
`0x40201233`), direct `l32i` capture-buffer loads inside their loops, and
inline nibble CRC updates with no per-word CRC call. This is static instruction
evidence, not a measurement of runtime scan duration.

## Qualification status

- Focused parser, gate, ordering, bounds, CRC and source-contract tests: see
  `qualification-build-receipt.json`.
- Target build and linked memory map: see the same build receipt and
  `qualification-map.json`.
- Physical lifecycle timing: **PHYSICAL-NOT-RUN**. The optimization's timing
  effect and source-off behavior have not been physically tested.
- No firmware was flashed, no serial port was opened, and no RF or hardware
  operation was performed for this candidate.

The build receipt pins source/config/test/qualifier hashes and the image hash.
To rebuild in this repository's configured environment, run:

```powershell
python specimens/rawburst019snapshot_lifecycle_v2/qualify.py
```

Any later physical run must retain the fixed limits: start lateness at most
2,500 µs, point duration at most 10,000 µs from target, and each 1,024-word
scan at most 5,000 µs. Acquisition integrity, source association and timing
remain separate gates.
