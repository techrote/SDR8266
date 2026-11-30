# V4 preregistration rationale

Status: **Draft/HOLD; offline design only.** No hardware, serial port, or radio was accessed while preparing this draft.

## Why the V3 timing model is retired

V3 assigned each frame a sample time from its host USB completion time. That assumption produces physically overlapping frame intervals: on COM16, 818 of 1,098 adjacent receipt gaps (74.5%) are shorter than the frame duration they were meant to separate. The independent COM27 receive-only capture showed the same pattern (815/1,098, 74.2%). The host times describe when buffered bytes reached the application, not when the corresponding RF samples were acquired. V3's result and all post-hoc sample-index sensitivity calculations are therefore **INCONCLUSIVE/non-confirmatory**.

## Fixed sample-index model

V4 treats each valid IQS frame as a contiguous extent `[sample_index, sample_index + count)` at the nominal 125,000 complex-pair/s rate. At the observed 512-pair frame size, each extent spans 4.096 ms. Continuity, CRC, sequence, flags, device-drop, and terminal-status gates must all pass. Host completion times remain in the receipt for transport auditing only; analysis never uses them as per-frame sample timestamps.

One common offset is used for the whole capture. Let `F0` be the host `perf_counter_ns` value recorded after the first valid frame's CRC is read, whose `sample_index` must be zero. For a candidate delay `D`, sample index `n` maps to `F0 - D + n / 125000 s`. The analysis evaluates `D = 4.096, 5.120, ..., 24.576 ms` (21 fixed points). This delay is positive because sample 0 precedes completion of its first frame.

The range comes only from source-off timing and frame geometry. The existing COM16 source-off and V3 captures put first-frame completion 23.6612 ms and 23.868 ms after the IQS configuration-line receipt. The first frame contains 512 pairs (4.096 ms). The lower delay bound is one complete nominal frame. The upper bound rounds the largest observed 23.868 ms interval upward to six frame durations (`6 * 4.096 = 24.576 ms`), leaving about 0.7 ms for frame quantization and host line-read scheduling. The step is one quarter frame (1.024 ms), fixed independently of any V3 power result. A maximum at either endpoint is inconclusive; do not widen the grid after seeing the response.

For each candidate origin, the five recorded OFF windows and five 30 ms source-pulse windows are mapped onto sample indices. A frame contributes only if its full half-open sample interval is inside one condition window. Per-frame host timestamps are ignored in this mapping, so the derived sample intervals remain contiguous and non-overlapping.

## Design and decision rule

The draft keeps COM16 as bounded RX-only IQS and COM24 as the fixed TX 0.1.18 `LOW_POWER_ISM_2412` source: channel 1 / nominal 2412 MHz, `tone_k=0`, `ASK=63`, `APWR=32`, and one 30 ms `RAWBURST_WINDOW` per ON condition. It fixes five OFF/ON pairs, with exactly two ON-then-OFF pair positions chosen uniformly from the ten balanced assignments using a fresh recorded seed.

At each origin, calculate uncentered per-frame mean `I²+Q²`, median power in each condition window, and the five paired dB changes. The observed statistic is the largest mean paired change over the entire 21-point origin grid. The null enumerates all ten allowed pair orders and repeats the full origin search for each, using the fraction of permutation maxima at least as large as observed. This accounts for origin search; the smallest possible exact p-value is 0.10.

An exploratory association lead requires all five pairs and every grid point to meet integrity and coverage gates, at least four positive pair changes, median change of at least 3 dB, exact p ≤ 0.10, and an interior maximizing origin. Otherwise report INCONCLUSIVE. The design allows exactly one 4.5 s capture and no retries or replacement pulses.

## Gates before any future source-on run

First run an independent 4.5 s source-off IQS capture with the COM24 source port unopened. It must pass the full stream, continuity, no-drop, and radio-off teardown gates. Separately rehearse the entire controller schedule and fault paths offline with mocks, including exact randomization accounting, timing receipts, bounded cutoff, emergency stop, disconnect/reset behavior, and safe-off verification. Freeze the preregistration, controller/analyzer hashes, mock receipt, and fresh random order before opening COM24. Any failed gate means no source-on.

The run remains Draft/HOLD. The 125 ksample-pair/s rate, source frequency/output, and TX acknowledgement-to-RF edge are not independently calibrated. A receiver code-power increase would be a relative association only; it cannot establish calibrated RF performance, identify a waveform, or demonstrate compliance.
