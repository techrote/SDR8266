# Experimental 2-FSK replay

The host now has a separate finite-sample binary 2-FSK modulator and decoder
in [`python/sdr8266/fsk.py`](../python/sdr8266/fsk.py). This fills a DSP gap
beside the existing ASK and synthetic BPSK paths. It does not depend on the
ASK implementation or any transmitter firmware.

The decoder forms a phase-difference frequency discriminator, searches the
frame start and symbol period, estimates a common record-relative carrier
offset from the known preamble and sync bits, then requires a CRC-8 match. The
decision is insensitive to initial carrier phase and constant complex gain.
The default test frame is `55 d3 01 a5 f5`, with a 30 ms symbol interval and
120 Hz half-deviation in the synthetic model. The clock search is bounded to
±3% by default. Caller-provided sample rate, symbol rate and deviation are
assumptions; the tool does not translate estimates into calibrated RF units.
The carrier-offset estimate uses principal phase differences and is ambiguous
modulo the supplied sample rate; it is reported as record-relative only.

The decoder accepts `--iq-sense normal|inverted|auto` (default `normal`).
`inverted` conjugates the input to handle a reversed complex-frequency
convention. `auto` tries both senses. If both recover the expected frame, the
report keeps the recovered frame and `PASS` disposition but sets
`iq_sense_ambiguous=true`; `iq_sense_selected` is `ambiguous`, and
`iq_sense_representative` identifies the trial whose candidate is shown at
top level. The fitted carrier-offset sign is reported in the original input
IQ convention, including when inverted sense is used. This remains
known-frame recovery for the configured five-byte preamble/sync/CRC format;
it does not establish a general-purpose 2-FSK modem.

Run the deterministic model qualification and replay a saved finite CF32 file:

```powershell
python tools/qualify_2fsk.py
python tools/replay_2fsk.py `
  --input path\to\capture.cf32 `
  --output path\to\capture.2fsk-replay.json `
  --symbol-rate-bps 33.3333333333 `
  --deviation-hz 120 `
  --iq-sense auto
```

`replay_2fsk.py` reads the CF32 metadata sidecar, hashes both input files, and
records `hardware_accessed=false`. A CRC-valid frame that differs from the
requested expected frame returns `INCONCLUSIVE`. A preamble-like candidate
without a valid CRC also remains `INCONCLUSIVE`, rather than being counted as
a frame. The current small synthetic noise control produced such a candidate;
it did not produce a CRC-valid frame. That one seeded control is not a false
alarm-rate measurement.

The [qualification receipt](../evidence/offline/2fsk-synthetic-20261130.json)
records four deterministic controls: positive and negative carrier offsets
under complex AWGN, a CRC-valid but unexpected frame, and a noise-only record.
All four expected dispositions passed. In the two noisy positive cases the
decoder recovered the exact expected frame and CRC; fitted record-relative
offsets were 70.33 Hz for an injected +71 Hz and −93.08 Hz for an injected
−93 Hz. The estimated half-deviation was 120.85 Hz and 120.76 Hz for the
120 Hz model. This is **SIMULATED** qualification only.

The current 2,048-word rawburst CAP20 snapshot is far shorter than a 30 ms
symbol at the nominal, uncalibrated 40 MS/s analysis assumption. This decoder
is therefore a candidate for finite lower-rate IQ_EST CF32 records, not a
claim about rawburst CAP20 recovery. No 2-FSK physical source was run or
decoded. Physical recovery would first need a bounded source implementation
and a separately frozen protocol and acquisition plan.
