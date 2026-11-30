# Finite CAP20 single-tone fit

`tools/analyze_rawburst_tonefit.py` describes one validated CAP20 snapshot with
a complex sinusoid plus a fitted constant:

```text
x[n] = c + a exp(j 2 pi f n) + residual[n]
```

It searches the signed complex-frequency range `[-0.5, +0.5)` cycles/sample,
with a default minimum magnitude of one cycle across the record. This excludes
tones too close to zero to separate reliably from the fitted sample mean. The
implementation uses an oversampled FFT to find a candidate, then refines that
candidate by least-squares frequency search. `explained_fraction_of_centered_power`
is the amount of mean-removed code variance accounted for by this one-tone
model.

Run the deterministic synthetic checks with:

```powershell
python tools/qualify_rawburst_tonefit.py
```

Analyze one existing capture by giving its CAP20 payload and a new output path:

```powershell
python tools/analyze_rawburst_tonefit.py `
  --input evidence\physical\path\capture.cap20 `
  --output evidence\offline\capture-tonefit.json
```

The tool first validates the adjacent capture receipt, payload hash, packed
sample count and radio-off state. It preserves the payload and receipt hashes
in a new JSON result. Existing output files are never overwritten.

Every non-silent record receives a strongest-tone fit, including noise. The
reported explained fraction is therefore descriptive and subject to the
frequency-search selection bias; it is not a detection threshold, confidence
interval or transmitter-attribution test. Frequencies are record-relative and
converted to hertz only under the capture's user-supplied, uncalibrated replay
rate. The CAP20 samples are dimensionless codes, not RF volts or power. A
single-tone model also does not describe arbitrary modulated signals.
