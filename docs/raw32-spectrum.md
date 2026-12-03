# Offline RAW32 spectrum explorer

`python/sdr8266/raw32_spectrum.py` and
[`tools/analyze_raw32_spectrum.py`](../tools/analyze_raw32_spectrum.py)
provide a descriptive spectrum view for finite RAW32 captures. They read local
files only. The analyzer first calls the strict `read_raw32()` replay validator;
missing or inconsistent capture receipts, payload CRC/SHA mismatch, sample
count/encoding errors, invalid capture-end checks, non-off radio state, or an
invalid 0.1.9 READY/GO token/source gate stop analysis.

From the repository root:

```powershell
python tools/analyze_raw32_spectrum.py path\capture.raw32 --output path\capture.spectrum.json
```

The output is a two-sided complex FFT in `fftshift` order, with a symmetric
Hann window and amplitudes normalized by the window sum. The frequency axis is
always available in cycles/sample. By default no Hz axis is produced, even if
the capture receipt contains a nominal or user-supplied rate. To add an
explicit scale, pass `--sample-rate-hz 40000000`; the report labels it
user-supplied and not independently calibrated. `--retain-dc` keeps the record
mean in the displayed FFT; otherwise the mean is removed and also reported
separately. `--force` is required to replace an existing output file.

Magnitudes use the existing signed-10-bit complex decode in normalized code
units. They are not voltage, RF amplitude, power, sensitivity or calibrated
frequency measurements. Relative dB values are referenced to the largest
displayed bin and are descriptive; the tool applies no detector or significance
threshold. A zero mean-removed spectrum is reported with no arbitrary peak bin,
zero nonzero-bin count, and the separate DC mean. The report records the FFT
bin count and omits the redundant all-zero bin vector. This describes only the
finite decoded record and does not establish RF absence or explain constant
samples.

For example, the strict-valid Attempt 3 physical record has 2,048 samples and
payload SHA-256
`EC080CF29C758D39F9000712D8C74B6A127A6EEDA6BCACF25B42FC8B15EAE3A6`. Its
decoded lower-20 code is constant, so the default report shows zero
mean-removed windowed AC content and a DC mean of `−0.5 + 0.5j` normalized
code. See the [physical result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md)
and full [spectrum report](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.spectrum.json).
That one bounded-active record does not complete its matched screen or establish
source association.
