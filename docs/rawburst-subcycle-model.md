# Rawburst sub-cycle model comparison — 2026-11-30

## Question and scope

The existing offline tone fit searched frequencies no closer to zero than one
cycle per 2,048-sample record. Most active RX-LO records reached that bound.
This follow-on compares three descriptive models on the retained 24 CAP20
records: a DC-only complex mean, a complex linear trend across the record, and
a complex sinusoid plus DC profiled over signed frequencies from `-1/N` to
`+1/N` cycles per stored sample (`N = 2048`). The tone search uses 1,025
uniform grid points. A fitted frequency is in sample-code units; the supplied
40 MS/s replay label is not treated as a calibrated sample clock.

The [analyzer](../tools/analyze_rawburst_subcycle.py) checks the 24 capture
payload hashes, capture receipts, run-order entries and original registered
analysis before fitting. It keeps all model curves and per-capture fits in the
[machine artifact](../evidence/offline/rawburst-subcycle-model-review-20261130.json).
Four contiguous equal-width holdout folds refit on the other three blocks and
report complex-code mean squared prediction error. The selected grid points
are also checked with a separate standard-library scalar implementation; the
maximum normalized RSS difference is `6.49e-15`. Six synthetic tests cover
positive and negative sub-cycle tones, noise, linear drift, DC-only input,
out-of-range tones, invalid inputs and the independent grid check.
The artifact SHA-256 is
`F81C6F9644C93F612E9CD68BD89BA123F2AD3C227828D321C2A9478461A9BCC8`.

## Result

Across the 12 source-on records, median full-record residual fraction was
`0.1068` for the profiled tone and `0.1314` for the linear trend. The median
held-out tone/trend error ratio across captures was `1.00002`, so the tone did
not improve the aggregate median prediction error.

The four captures at requested receiver offset `-6` are the most distinct
subgroup: median full-record residual fractions were `0.0989` for the tone and
`0.4025` for the trend; the median held-out tone error was `0.116×` the trend
error. For the eight source-on records at requested `+6` and `+12`, fitted
frequencies clustered at `-0.00195` cycles per record and the median finite
DC/tone Gram condition number was about `318,729`. Tone held-out error matched
the linear trend to within `0.004%`, consistent with strong DC/tone
confounding. The 12 source-off records show no aggregate holdout improvement
from the profiled tone over the trend.

This is post-hoc model comparison on finite code records. It adds no threshold,
does not alter the registered RX-LO **INCONCLUSIVE** outcome, and establishes no
RF source attribution, physical frequency, ADC rate, calibrated amplitude,
receiver sensitivity or usable bandwidth.

## Next experiment candidate

After the fixed-sentinel RAW32 0.1.7 batch has been physically completed and
restored, the highest-value representation follow-up is a separate RAW32 0.1.8
profile that accepts only the two prefill upper-bit patterns `0x5AA` and
`0xA55`, then echoes the selected pattern in its trailer. A balanced,
preregistered sentinel-pattern × source-on/off screen can test whether bits
20–31 retain the selected software prefill or vary independently of it. The
capture guard, full-word CRC, identity checks, source stops and safe-off gates
must remain independent. Matching the sentinel would show only that those
destination bits were unchanged on that capture path; it would not establish
ADC width or physical sample meaning.

Keep 0.1.7 and its fixed-`0x5AA` preregistration unchanged. The 0.1.8 profile
needs its own firmware/map receipts, host protocol and analysis schemas, and
implementation hashes. It has not been implemented or preregistered.
