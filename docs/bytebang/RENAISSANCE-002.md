# BYTEBANG — Waveform Renaissance 002

**Draft/HOLD. Offline models only.** Stacked on PR #11 at 11ac0b9acb970e007fe509bbe5299e4f4d5d3c8c; historical results belong to f68e8fabecc6d5b68687ba9af5d7d2606ca5d697, not this successor. All historical negative evidence is retained unchanged. No radio, device, electrical or output-peripheral code is added or modified. No firmware image is supplied.

## Owner launch

Download [workbench.html](../../research/bytebang/renaissance/workbench.html) from this branch (raw file) and open locally in Firefox, Edge or Chromium. No server, Python, Node, network or installation is required for the interactive application. It is a self-contained browser application, not a native Windows EXE. Select a specimen, representation, reconstruction interval, word size and seed, then Generate. View source/reconstructed frames and audio independently, inspect waveform, error spectrum, meaningful packed-bit prefix, fidelity and storage, animate frames, export source/reconstructed WAV, reconstructed PNG, GIF, packed streams, dictionary raster and JSON. Frame animation and audio preview are independent controls, not a phase-locked media player. Changing a selector does not change the existing result until Generate is pressed.

## Numerical methods

Q16 levels range 0..65536; SD1 carries a nonnegative integer residual. Leaky SD2 uses e1 + trunc((e1-e2)/2) with an explicit fail-closed state bound of +/-4Q; it is not the ideal second-order modulator. PWM/distributed PDM hold partial words until complete or explicitly finalised. Stochastic uses xorshift32; ordered dither uses a fixed sixteen-phase threshold table. The byte packer is MSB-first with canonical zero padding; concatenate meaningful bits before packing. Independent cumulative-area oracle uses exact integer sums. C++11 memory-only encoder uses no heap or I/O and streams bits through a caller sink. Caller is responsible for sink storage and lifecycle.

The fixed 32-bit dictionary uses up to 64 entries, literal escapes, a nine-byte header including meaningful count, and raw fallback. Storage comparisons include the header, entries, index and tail. Decode rejects invalid indices, truncated literals and noncanonical padding. Current dictionary construction is host-only and not memory-economical on small MCUs; output bitrate is unchanged.

The 147 executed JS checks include 72 partition comparisons, 24 dictionary round-trips, 4 independent cumulative-area witnesses, two million-sample state campaigns (1,048,576 each), 18 coherent-tone observations and malformed/lifecycle checks. See core-receipt.json. Coherent-tone measurements use exact DFT fits for harmonics 1–5; reported SNR is aligned RMS error against DC-removed source, not a standard analogue instrument specification. FFT spectrum is a Hann-windowed prefix of at most 8192 samples; raster spectra describe serial component order. Reconstruction is integrate-and-dump, not a physical low-pass filter.

## Gallery

Six 96x64, 12-frame, 12-fps original RGB specimens share state with a 16 kHz audio synthesizer: diffusing dither garden, coupled phase fields, spectral lattice, advection/feedback, four-neighbor binary automaton with persistent trails, and intersecting wavefields. They are RGB component streams, **not** PAL colour frames. State survives arbitrary encoding partitions and the complete raster frame sequence. The two audio and raster streams retain separate state. Gallery-cli.js exports 12-frame GIFs, first-frame PPMs, PCM WAVs, packed data, dictionary and SHA-256 receipt. GIF previews quantise RGB332; PPM and workbench PNG retain reconstructed RGB. The six default comparisons use distinct encoder modes, so cross-specimen metrics do not establish comparative encoder rankings.

## Donor simulation

tv-continuity.py extends the existing PAL625/progressive/TAL producer with a Q16 cumulative-area encoder across three frame sequences. It independently decodes each frame using the donor sync/raster decoder and records residuals, frame offsets and source-output metrics. The colour-line experiment carries state across nominal frame boundaries using the existing known-frequency/parity primitive and retains failed burst fits. It is not full PAL eight-field colour framing, blind PLL acquisition or electrical compatibility. No standard timing is inferred from the gallery.

## Qualification and scope

Run from repository root:
```
node research/bytebang/renaissance/qualify.js
node research/bytebang/renaissance/gallery-cli.js dist/renaissance
python research/bytebang/renaissance/verify-gallery.py dist/renaissance
g++ -std=c++11 -O2 -Wall -Wextra -Werror research/bytebang/renaissance/native_fixture.cpp -o encoder-parity
node research/bytebang/renaissance/native-parity.js ./encoder-parity
```
For television and gallery verification, install requirements-bytebang.txt and set PYTHONPATH=python. Run tv-continuity.py with an output directory. Windows/Linux CI is specified separately and is not a PASS until jobs complete. Native target toolchain/resource reports, Windows GUI interaction, full PAL colour framing, independent long-run arbitrary hostile SD2 stability, target performance and device qualification remain open. No physical testing is authorised. Existing donor notices and license files remain unchanged; new sources and original generated content are part of this repository; no third-party audiovisual assets are used.
