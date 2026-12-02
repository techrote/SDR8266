# RAW32 word-lag structure — 2026-12-02

## Question and method

The receipt-validated RAW32 inspector already reports adjacent-word
transitions and repeated runs. This follow-up checks exact-word recurrence and
per-bit change structure at word-index lags 1 through 64, asking whether
structure extends beyond adjacent words in the retained acquisition-diagnostic
captures. It treats each 32-bit value as an opaque transport word. It applies
no thresholds and converts no lag to time or frequency.

The analyzer validates each capture and receipt with the existing replay and
inspection path, then binds the analysis read to both payload and receipt
SHA-256 values. The fixed batch contains all eight 2,048-word captures from the
2026-12-01 RAWBURST 0.1.9 acqdiag-v2 run, not a selected subset. The
[machine report](../evidence/derived/raw32-lag-structure-acqdiag-v2-20261202.json)
has SHA-256
`14ADCDCE23BB80F9AC965AC25A0AB072D2C11FD937E47D6F450296A19D5DDF17` and binds
all eight input payload and receipt hashes plus the analyzer, RAW32 inspector,
and replay-validator source hashes.

## Results

| Capture | Receipt condition | Lag 1 exact-word fraction | Lag 2 exact-word fraction | Lag 1 mean Hamming distance |
|---|---|---:|---:|---:|
| A active, capture 01 | bounded-active commanded | 0.765 | 0.761 | 0.756 bits |
| A off, capture 02 | source-off | 0.006 | 0.003 | 6.668 bits |
| C off, capture 03 | source-off | 0.122 | 0.059 | 4.099 bits |
| C active, capture 04 | bounded-active commanded | 0.162 | 0.114 | 2.064 bits |
| C active, capture 05 | bounded-active commanded | 1.000 | 1.000 | 0 bits |
| C off, capture 06 | source-off | 0.029 | 0.012 | 5.072 bits |
| A off, capture 07 | source-off | 0.096 | 0.046 | 6.574 bits |
| A active, capture 08 | bounded-active commanded | 0.663 | 0.663 | 0.883 bits |

The C capture 05 result means all adjacent words in that receipt-validated
record are identical; this confirms the earlier persistence finding. The two A
active records also contain much higher exact recurrence than their two
source-off records, while the two C active records differ sharply from each
other. These are descriptive summaries of eight captures. Word pairs within
one capture are dependent observations, the capture sample is small, and the
source flags record host commands rather than an independent RF measurement.
No receiver-performance gate or source-association conclusion follows from
these fractions; the previous A/C source-association **FAIL** is unchanged.

## Capture-buffer and transport localization

The eight-capture word-inspection receipt independently reports upper value
`0x003` in every word, including source-off records; the acqdiag-v2 plan bound
the 0.1.9 prefill to `0x5AA`, and its readback recorded all 2,048 words changed
with clean outside/guard counts. The selected RAWBURST 0.1.9 source is bound
by the [acqdiag-v2 preregistration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json)
to source SHA-256
`21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D` and
image SHA-256
`286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`.
In that source, `capture()` copies each 32-bit register word to the saved-word
buffer unchanged; `raw32Crc()` covers byte shifts 0, 8, 16, and 24; and
`sendRaw32()` emits those same four bytes. The host capture path stores the
validated received payload unchanged. By comparison, `sendCap20()` explicitly
masks with `0xFFFFF`. This establishes that the `0x003` word is present before
host replay; it does not distinguish a capture-engine field from fixed
producer output or define its physical meaning.

The source-pinned [canary regression](../tests/test_raw32_word_transport_canary.py)
checks those exact source paths and uses an independent bitwise CRC reference
with upper-word canaries `0x000`, `0x003`, `0x5AA`, `0xA55`, and `0xFFF` while
holding low-20-bit values constant across the canaries. Full-word replay and
inspection preserve all five values, while decoded complex output is identical
for each repeated low-20-bit word. The existing [fake-serial capture test](../tests/test_rawburst_capture.py)
also passes the canary payload, including embedded CR/LF bytes, through the
host capture writer and checks exact file bytes and full-word CRC. This is
source and synthetic host-path qualification; it is not a target-side execution
or disassembly result.

## Scope and replay

Six focused lag tests and two canary tests pass, as does the full **1,472-test**
repository suite. `compileall`, the CLI help check, and byte-for-byte repeated
report generation pass.
All six applicable exact-head push jobs passed on
[`1e8068f`](https://github.com/techrote/SDR8266/commit/1e8068fbf92741df5c22bf328e8aafab5a83b717):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46934632793),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46934632747),
and [RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46934632737).
The long-code-bank workflow was path-filtered.

The report disposition is **DESCRIPTIVE_ONLY**. It does not establish ADC
provenance, IQ lane meaning, analog clipping, RF level, sample-clock rate,
physical time, or frequency. The analysis used saved files only; no serial
port, board, capture, firmware write, or RF stimulus was used.

The executable implementation is
[`raw32_lag_structure.py`](../python/sdr8266/raw32_lag_structure.py), with CLI
[`analyze_raw32_lag_structure.py`](../tools/analyze_raw32_lag_structure.py)
and six focused synthetic/integrity tests in
[`test_raw32_lag_structure.py`](../tests/test_raw32_lag_structure.py). Replay
the original fixed set from PowerShell with:

```powershell
$captureRoot = "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run"
$captureFiles = @(Get-ChildItem -LiteralPath $captureRoot -Filter "*.raw32" |
    Sort-Object Name | ForEach-Object { $_.FullName })
python tools/analyze_raw32_lag_structure.py $captureFiles `
    --output evidence/derived/raw32-lag-structure-acqdiag-v2-20261202.json --force
```

The prior
[eight-capture bit-plane inspection](../evidence/derived/raw32-word-inspection-acqdiag-v2-20261201.json)
and [RAW32 representation audit](raw32-word-representation-audit-20261202.md)
remain the complementary word-level references. This report does not replace
either one or reinterpret the original source-attribution result.
