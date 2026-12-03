# Duration-aware audio replay

Workbench audio export converts demodulated samples to 48 kHz mono PCM16. The
WAV header identifies that output format and rate; source sample-rate provenance
is stored in a credential-free sibling file named `<capture>.wav.json`. The
sidecar records input rate and basis, input/output sample counts and durations,
mode, cutoff, gain, trimmed filter delay, disposition and claim class. It omits
source paths, device identities and serial details.

Input sample-rate basis is preserved as `measured`, `assumed`, `generated`, or
`metadata`, matching the Workbench's evidence label. The compact audio controls
let the operator set a minimum replay duration from 1 to 60,000 ms (default
250 ms); the selected value is enforced by both playback and export and is
included in measurement/WAV provenance. The 1 ms floor is fixed: a capture
shorter than 1 ms is always `TOO-SHORT`, even if a smaller value is entered
outside the UI. A capture exactly at 1 ms is eligible when the selected minimum
is 1 ms. This is a usability guard, not a demodulation limit.

Rate conversion rounds the output count to the nearest sample, so represented
duration differs from the input duration by at most half a 48 kHz output
sample. Disposition uses the input capture duration, before rounding. This
matters near the threshold: a 0.999975 ms input rounds to a 1 ms output clip
but remains `TOO-SHORT`. FIR delay compensation restores the removed tail with
zeros; it does not extend the event by changing its rate.

The windowed-sinc resampler rejects a requested filter kernel above 16,385 taps
before allocation. This gives very-low cutoff selections a clear validation
error instead of permitting an unexpectedly large temporary array.

The analytic host qualification is reproducible with:

```powershell
python tools/qualify_audio_replay.py
python -m unittest discover -s tests -p 'test_dsp*.py' -v
python -m unittest discover -s tests -p 'test_workbench*.py' -v
```

The original anti-alias/duration receipt is
[duration-aware-replay-qualification.json](../evidence/audio/duration-aware-replay-qualification.json).
The added hard-floor receipt is
[duration-aware-replay-1ms-floor-qualification.json](../evidence/audio/duration-aware-replay-1ms-floor-qualification.json).
The 40 MS/s synthetic fixture passed the 5 kHz pass-tone tolerance and rejected
a 30 kHz tone that would alias to 18 kHz at a ratio below 0.001. Its 25 ms
input produced 1,200 output samples with zero duration error. The
4,096-sample 40 MS/s case is marked `TOO-SHORT` under the default 250 ms policy
while preserving duration to within half an output sample. The boundary fixture
marks 39,999 samples at 40 MS/s `TOO-SHORT` although its output rounds to 48
samples (1 ms), and marks exactly 40,000 input samples `READY` at a 1 ms setting.
Workbench tests also
verified mono PCM16 at 48 kHz, configurable duration gating, selected-threshold
provenance, successful playback and sidecar field limits. DSP tests cover
invalid cutoff and pathological kernel rejection.

The [Workbench layout receipt](../evidence/ui/workbench-layout-20261201T070049Z.json)
passes at both 1180×760 and the 900×580 minimum window. The audio controls fit,
and CAP20 replay retains a 40 MS/s **assumed** label in the 1164×544 and
884×364 plot areas. The geometry check opened no serial port and played no
audio; it is not screenshot or listening evidence. After imposing the 1 ms
floor, the updated [layout receipt](../evidence/ui/workbench-audio-1ms-floor-layout.json)
also passes at those sizes and shows the same assumed-rate labels. Receipt
SHA-256 for the original layout check:
`55EEE5596B66A71705995D8034DE2A2A0683DD8984E91C0E7062C6D643A13250`.

These are synthetic DSP and host-file checks only. They do not calibrate the
ESP8266 sample clock, establish physical RF recovery, or constitute a listening
study. The 1 ms floor and default 250 ms threshold are replay usability policies.
