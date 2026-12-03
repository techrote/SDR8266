# Welch PSD for finite captures

`python/sdr8266/welch.py` adds two-sided Welch power-density analysis for
complex captures. It averages overlapping Hann or rectangular windowed
periodograms, which gives a steadier noise-floor view than a single FFT at the
cost of lower segment resolution. Zero-padding interpolates the displayed
bins; it does not add resolving power.

Run it from the repository root:

```powershell
python tools/analyze_capture_welch.py evidence\capture.cap20 `
  --sample-rate-hz 40000000 --segment-length 256 --overlap 128 `
  --output evidence\capture.welch.json
```

The tool accepts RAW32 and CAP20 only through their existing strict capture
receipt validators, and accepts CF32/CFILE/IQ only with the adjacent format
metadata file. The sample-rate argument is required and used to build the Hz
axis; a rate saved in the receipt or sidecar is recorded for context and never
substituted. Keep that argument explicitly marked as assumed or measured by
your experiment. No absolute calibration is implied.

The report preserves payload and receipt/metadata hashes, transform settings,
segment count, a two-sided linear power-density vector, its dB representation,
and integrated input-sample power. PSD units follow the input normalization in
sample-units squared per Hz. DC can be preserved or removed per segment with
`--remove-segment-mean`. The 65,536-point FFT ceiling and batched processing
bound memory use.

This is descriptive host analysis only. It does not determine source identity,
RF power, sensitivity, bandwidth, continuity, or a calibrated sample clock.
