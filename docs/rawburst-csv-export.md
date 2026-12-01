# CAP20 CSV export

Use `tools/export_rawburst_capture_csv.py` to inspect a finite CAP20 sample
record in a spreadsheet without unpacking bits by hand:

```powershell
.venv\Scripts\python.exe tools\export_rawburst_capture_csv.py `
  evidence\physical\path\capture.cap20 --output $env:TEMP\capture.csv
```

The command requires the adjacent `.capture.json` receipt. It validates the
CAP20 payload through the existing hash-checked replay reader and rechecks CRC
and any recorded integrity/end gates before writing. It creates the CSV and a
`.csv.json` provenance companion; existing files are preserved unless
`--force` is supplied.

The CSV columns are zero-based sample index, signed 10-bit component A, signed
10-bit component B, normalized I, and normalized Q. Component B is the stored
code before the sign inversion in the documented `Q=-B/512` convention. These
values are dimensionless codes, not calibrated RF amplitude. The companion
records source and export hashes, capture profile and rate basis while omitting
chip IDs and serial transcripts. Exporting a CSV reads only local files; the
tool never opens a serial port or changes radio state.

## RAW32 full-word CSV export

Use `tools/export_rawburst_raw32_csv.py` to inspect a finite `.raw32` capture in Excel or another spreadsheet without unpacking the 32-bit words manually:

```powershell
.venv\Scripts\python.exe tools\export_rawburst_raw32_csv.py `
  evidence\physical\path\capture.raw32 `
  --output $env:TEMP\capture.csv
```

The command requires the adjacent `.capture.json` receipt and validates the capture through `read_raw32()`: the supported 0.1.7 or 0.1.9 RAW32 profile, sample count and byte length, CRC-32, SHA-256, capture-end guard/count checks, continuity description, and radio-off state must pass. For 0.1.9 it also checks the one-shot READY/GO token and the recorded active-source or source-off control gates. It writes the CSV and a `capture.csv.json` provenance companion. Existing files are preserved unless `--force` is supplied. The command reads local files only; it does not open a serial port or change radio state.

Each row represents one complete little-endian 32-bit source word. Columns contain the zero-based sample index; unsigned raw word in decimal and hexadecimal; signed 10-bit A and B codes; normalized I and Q; bits 20–31 as an opaque upper-word value and hexadecimal value; and an exact match flag for the fixed `0x5AA` prefill. The convention is `I=A/512` and `Q=-B/512`; these dimensionless values are not calibrated RF amplitude. Upper bits do not establish ADC width or sample extension. The nominal sample-rate field is copied as user-supplied metadata and the physical sample clock remains unmeasured.

The companion binds the CSV, payload and source receipt with SHA-256 values, records the non-unique capture profile and row count, and omits chip IDs, flash IDs and serial transcripts. CSV output uses UTF-8 with BOM and CRLF rows for Windows spreadsheet import.

The existing Windows Workbench can also open `.raw32` directly through its Open I/Q action. It uses the same validated reader, retains the capture receipt for detailed diagnostics, labels the source `RAW32 CAPTURE REPLAY`, and keeps the nominal rate marked as assumed. This lets the DSP plots and replay controls use the capture without an intermediate CSV conversion; the reader remains local-file-only and performs no serial or radio operation.
