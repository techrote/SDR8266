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
