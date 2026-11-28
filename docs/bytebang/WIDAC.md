# WiDAC reference and finite radio television models

BYTEBANG-TV-001 keeps native-radio television **MODELLED** and physical emission
**NOT RUN / BLOCKED pending the declared physical gate**. Its S3
`radio_disabled` image is a buildable command-boundary specimen: `ARM` and
`START` are rejected, and it contains no radio initialization or private PHY
writes. It is not a native-radio television transmitter.

## Frozen reference and rights

The read-only `codex/sdr-prototype-record` branch of
[WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR/tree/03925cb6125583e7a7e0748d489a5e483239e11f)
was inspected at **03925cb6125583e7a7e0748d489a5e483239e11f**. Relevant original
sources and records are its
[measurement dossier](https://github.com/techrote/WiDAC-ESP32S3-SDR/blob/03925cb6125583e7a7e0748d489a5e483239e11f/docs/MEASUREMENTS.md),
[fast schedule](https://github.com/techrote/WiDAC-ESP32S3-SDR/blob/03925cb6125583e7a7e0748d489a5e483239e11f/experiments/sdr-metal/tx-s3/main/fast_schedule.h),
[decoder contract](https://github.com/techrote/WiDAC-ESP32S3-SDR/blob/03925cb6125583e7a7e0748d489a5e483239e11f/tools/perf/SDR-METAL-DEMOD.md),
[fan repeat](https://github.com/techrote/WiDAC-ESP32S3-SDR/blob/03925cb6125583e7a7e0748d489a5e483239e11f/evidence/FAN-FRAMED-REPEAT.md),
and [rights declaration](https://github.com/techrote/WiDAC-ESP32S3-SDR/blob/03925cb6125583e7a7e0748d489a5e483239e11f/COPYING.md).

WiDAC is mixed license: original imported Diviner code retains MIT terms;
ESPARGOS-derived receiver code is GPL-3.0 with its adapter GPL-3.0-or-later;
SDK binaries have their separate vendor terms. **No WiDAC source, capture or
vendor binary is copied by this mission.** The small Python payload model and
integer deadline oracle were independently written. Reading the experimental
technique does not confer a blanket source licence or validate its PHY ABI on
ESP-IDF 5.4, the different SDK used for the digital-peripheral candidates here.

## What the reference actually established

These are **EXTERNAL historical results**, not results newly reproduced here.

| Quantity | Historical finding | Necessary boundary |
|---|---|---|
| Finite fast TX loop | Requested 8.832 million writes/s was closely approached; one repetition emitted 8,831,950 of 8,832,000 words | 50-word tail retained; software stores are not recovered video bits |
| Alternating pattern sweep | Higher requests plateaued around 9.881 million writes/s | Tested loop/context, not an ultimate radio bandwidth limit |
| Minimal unpaced TX | 11,366,485–11,366,516 stores/s; a received envelope component at 5.719–5.724 MHz on the stronger receiver | Different loop from the paced sweep; only one of three initial snapshots passed the declared robust two-level gate, not an 11 Mbit/s decoded link |
| 4.416 Mbaud framed setting | RX1 53/3,072 and RX2 41/2,816 conditional payload bit errors | Known acquired frames only; 48/44 reconstructed source samples per channel across snapshots |
| 8.832 Mbaud original cohort | Neither receiver acquired matching headers in three snapshots | Payload BER unknown, not zero and not 100% |
| 8.832 Mbaud fan/moving-board repeat | RX2 acquired headers in three snapshots, 196/768 payload bit errors; RX1 acquired none | Separate changed cohort; not evidence that cooling caused improvement |
| Native receiver aperture | 16,380 words at nominal 80/40 MS/s cover 204.75/409.5 microseconds | Clock nominal; finite acquisition, not continuous transport |
| Outside-window temperature | Earlier TX driver readings reached 98.9°C; fan cohort TX indications 29.9–55.9°C | Sensor/calibration limits and changing board geometry prevent a causal thermal claim |

The original native receiver preserves signed I10 and native negative-Q10 with
metadata; its I8 conversion shifts by two without a Q inversion, inserted gap
samples or concatenation across apertures. Header/configuration count and
training fit select decoder trials; known payload accuracy does not select the
clock. A failed acquisition has no conditional BER denominator. USB drain time,
register-store cadence, native receiver clock, recovered symbols and usable
payload goodput must remain separate.

The 4.416 Mbaud audio specimen used four nominal 48 kHz source channels at
OSR16; the 8.832 Mbaud specimen used OSR32. Both were finite precomputed
transport experiments. Their framing and receiver acquisition consume resources
that a local peripheral's direct packed-bit output does not have, while a local
output still needs an independently measured reconstruction path before audio
fidelity is established. Neither the requested audio rate nor the radio write
rate establishes continuous multichannel playback. BYTEBANG's audio waveform
and WAV tools are separate from this mission's radio scanline packet model;
integrated television/audio radio transport remains unimplemented.

The rational scheduling idea is retained only as an offline mathematical oracle:
`floor(n * cpu_hz / requested_rate)` gives each ideal deadline without accumulated
integer-division drift. It neither models CPU stalls nor establishes physical
edge timing. Tests check the rational inequality independently rather than
comparing the scheduler to an identical implementation.

## Executable finite video model

`python/bytebang/radio.py` implements original `BBTV` version-1 scanline packets.
A line has geometry, frame identity, row identity, pulse-density oversampling,
header CRC32 and a separate payload CRC32. The payload contains one-bit
luminance density in MSB-first byte order. The independent decoder averages
per-pixel groups; it requires only packet metadata and received bits, not the
original source image. Failed or absent lines remain explicit `None` erasures.
No concealment silently changes those into valid pixels.

The channel deliberately starts at **known packet boundaries**. It can apply
seeded IID bit flips, packet erasure and sparse row updates. It does not model
RF propagation, receiver acquisition, clock recovery, spectral masks, gain
calibration, native capture dead time or an operational WiDAC link. Every
`run_experiment` receipt carries `MODELLED`, `SIMULATION`, `rf_executed=false` and
`acquisition_modelled=false`.

Two denominators are kept separate:

- Conditional payload BER compares source bits only behind structurally valid,
  matching headers, including payloads that subsequently fail their CRC. If
  no such headers survive, BER is null.
- The visual reconstruction accepts only payloads that pass their CRC. It
  reports accepted lines, missing rows and compared pixels. An empty visual
  comparison has null RMSE, never an invented perfect score.

`run_experiment` returns a JSON-compatible metrics dictionary and an immutable
reconstruction object. `row_stride` models sparse line updates. `aperture_budget`
reports ideal symbols in a finite aperture, with continuous throughput null.
`am_envelope_model` separately emits an offline real-carrier AM signal with
explicit Nyquist and bounded-array checks. Conventional PAL waveform and
experimental TAL chroma models are in the DSP workstream; their samples can be
used as inputs to subsequent finite-envelope models without calling them RF.

Run the independent tests from the repository root. On Linux/WSL:

```sh
PYTHONPATH=python python -m unittest discover -s tests/bytebang -p test_radio.py -v
python research/bytebang/radio/run_models.py --output dist/radio-models.json
```

On native Windows PowerShell:

```powershell
$env:PYTHONPATH = 'python'
python -m unittest discover -s tests/bytebang -p test_radio.py -v
python research/bytebang/radio/run_models.py --output dist/radio-models.json
```

The campaign refuses to overwrite an existing result; choose a new output path
for a second execution. Tests cover exact extreme-code payload bytes, finite density error,
header and payload corruption, truncation, nonzero padding, wrong version,
reordering, duplicates, foreign frames, sparse erasures, zero-denominator BER,
seed reproducibility, input/resource bounds, integer deadlines and independent
AM quarter-cycle values.

## Newly executed model findings

The checked-in [finite-models.json](../../research/bytebang/radio/finite-models.json)
pins the Python source SHA-256 and records 21 cases plus 20 aperture budgets.
These are ideal arithmetic and executed synthetic models, not transmitted
waveforms. With eight density bits per source pixel and this packet's 28-byte
per-line overhead, the resulting wire budgets are:

| Source size | Bits per complete frame | Ideal serial time at 4.416 Mbit/s | Ideal wire rate for 25 frames/s |
|---|---:|---:|---:|
| 64 × 48 | 35,328 | 8.000 ms | 0.8832 Mbit/s |
| 96 × 72 | 71,424 | 16.174 ms | 1.7856 Mbit/s |
| 128 × 96 | 119,808 | 27.130 ms | 2.9952 Mbit/s |
| 160 × 120 | 180,480 | 40.870 ms | 4.5120 Mbit/s |
| 256 × 192 | 436,224 | 98.783 ms | 10.9056 Mbit/s |
| 320 × 240 | 668,160 | 151.304 ms | 16.7040 Mbit/s |

Eight one-bit samples per pixel give nine possible independent boxcar levels;
they do not provide eight bits of per-pixel precision. Pulse-density carry
preserves additional spatial-average information but cannot invent local
amplitude resolution. Lower OSR and sparse updates reduce the wire budget with
explicit fidelity or missing-row tradeoffs.

A 160-pixel, OSR8 line requires 1,504 serialized bits, longer than the 904.176
ideal symbols inside a nominal 204.75-microsecond aperture at 4.416 Mbaud. Even
perfectly aligned observation cannot contain a complete such packet. A
64-pixel, OSR8 line is 736 bits and can ideally fit once; acquisition preamble,
clock search and uncertain aperture start can still defeat it. This points to
shorter packets or lower OSR as useful successors before attempting whole
continuous frames.

For the seeded 160 × 120 OSR8 toy channel, a 10% packet-drop setting retained
107/120 lines, with conditional payload BER zero over surviving headers and
13 explicit erased rows. At IID bit-error probability 0.001, only 26/120 rows
passed both CRCs; conditional BER over valid-header payloads was approximately
0.001022. Reporting only the retained picture's per-pixel RMSE would hide the
94 missing rows. The model therefore retains both denominators. These chosen
probabilities are synthetic inputs and were not fitted to historical WiDAC BER.

## Three S3 boards and an independent SDR

A future bounded experiment can allocate S3-A as the finite transmitter, S3-B
and S3-C as independent capture endpoints. Each receiver needs its own complete
receipt and independent loss/acquisition report; count a shared TX window once.
Keep native apertures separate, preserve negative acquisition outcomes, retain
a declared clock-trial policy, and compare identical source/configuration
identities. Do not rank board types from changed positions, gains or received
frame sets. A native-radio acquisition specimen would require a separate SDK
and private-PHY compatibility review; this mission does not activate one.

The owner's SDR **make, model, tuner, usable frequency range, instantaneous
sample bandwidth, direct-sampling options and capture format are unknown**.
Therefore a physical SDR capture plan is BLOCKED on device identification and
verified specifications. Conventional TV channels and 2.4 GHz native-radio
experiments require different receiver coverage; the word “SDR” establishes
neither. No specific tuning frequency, gain or capture bandwidth is assumed.

Before any successor RF execution, declare the lawful authorized contained
setup, frequencies and limits, independently measured output and stop behavior,
exact board identities/current port mappings, image hashes and recovery method.
Do not attach an improvised antenna or GPIO connection under the USB-only
constraint. The present compile-only and offline software remains usable while
those physical prerequisites are absent.
