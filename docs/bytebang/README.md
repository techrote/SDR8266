# SDR8266 // BYTEBANG-TV LAB

BYTEBANG-TV-001 is an implemented research candidate under [Draft/HOLD PR #11](https://github.com/techrote/SDR8266/pull/11). It produces packed one-bit television waveforms, decodes them independently, renders procedural scenes, compares encoders and supplies separately compiled ESP8266/S3 streaming specimens. All current signal imagery and fidelity measurements are software reconstructions. No board was flashed during this mission.

The [final delivery report](DELIVERY.md) provides the qualified source, exact CI/artifact links, image hashes and numerical findings.

## Install and run the host lab

Use Python 3.12. The downloadable host toolkit in the PR's Actions artifacts contains the same CLI and source; it does not need an ESP SDK. Install dependencies in an isolated environment.

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-bytebang.txt
.\.venv\Scripts\python.exe tools/bytebang.py profiles
.\.venv\Scripts\python.exe tools/bytebang.py tui
```

Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-bytebang.txt
.venv/bin/python tools/bytebang.py profiles
.venv/bin/python tools/bytebang.py tui
```

The commands below use `python` to mean that environment's interpreter. They are portable to both hosts. Output directories must be new; existing captures are not silently overwritten.

```bash
python tools/bytebang.py render --profile pal625 --width 160 --height 120 --scene plasma --encoder sigma-delta --frames 3 --output dist/plasma
python tools/bytebang.py verify --input dist/plasma/frame-000000
python tools/bytebang.py replay --input dist/plasma/frame-000000 --width 160 --height 120 --output dist/replayed.png
python tools/bytebang.py export --input dist/plasma/frame-000000 --format packed --output dist/plasma.bits
python tools/bytebang.py export --input dist/plasma/frame-000000 --format float32 --output dist/plasma.f32
```

Each generated frame contains `waveform.bits`, `manifest.json`, `source.png`, `decoded.png` and `decode.json`. The manifest specifies bit clock, exact bit count, MSB-first packing and SHA-256. A high bit is a normalized digital state, not an analogue voltage. The decoder derives synchronization from the packed waveform rather than trusting the source raster. `verify` checks artifact integrity; it does not establish waveform fidelity.

## Formats and scenes

| Profile | Timing | Implemented scope |
|---|---|---|
| `pal625` | 625 lines, 64 µs/line, 25 frames/s, 50 fields/s | Monochrome timing, half-line field parity, equalizing/serration pulses; no full PAL colour claim |
| `pal-progressive` | 312 lines, 64 µs/line, 50.080128 frames/s | PAL-like progressive model; real television compatibility untested |
| `tal` | Configurable line length, total lines, aperture, reversal and repetition | Deliberately nonstandard experimental raster family |

The host qualifies 64×48, 96×72, 128×96, 160×120, 256×192 and 320×240 at the reference 20 Mbit/s model clock. That matrix is not an MCU performance claim. Firmware configuration exposes profile, dimensions, scene, encoder and bit-rate selection with default geometry; arbitrary TAL timing/reversal is currently host-only and rejected by the device CLI.

Host scenes: `plasma`, `gate`, `kaleido`, `ashfire`, `rain`, `trails`, `phosphor`, `phasespace`, `testcard`. The portable firmware core implements PLASMA, GATE, KALEIDO and TESTCARD. The three animated scenes are exported from the actual C++ core and independently decoded into GIFs by qualification.

Custom host TAL example, saved as `tal.json`:

```json
{
  "profile": "tal",
  "width": 96,
  "height": 72,
  "sample_rate": 20000000,
  "line_us": 80,
  "active_start_us": 12,
  "active_end_us": 76,
  "active_start_line": 20,
  "line_repeat": 2,
  "reverse_x": true
}
```

```bash
python tools/bytebang.py render --config tal.json --scene gate --output dist/custom-tal
python tools/bytebang.py replay --config tal.json --input dist/custom-tal/frame-000000 --output dist/custom-tal-replay.png
```

Custom TAL geometry must also be supplied to replay because arbitrary aperture/raster dimensions cannot reliably be inferred from a black or unknown image. Receiver hints never override failed synchronization checks.

## Terminal workbench

```bash
python tools/bytebang.py tui --profile pal-progressive --scene kaleido
python tools/bytebang.py tui --mode replay --input dist/plasma/frame-000000
python tools/bytebang.py tui --profile tal --width 64 --height 48 --ticks 6 --script 3,2,1,B,C,X --output dist/tui-exercise
```

Keys: **1** format, **2** encoder, **3** scene, **4** resolution, **B** benchmark, **C** capture, **X** exit. The headless `--ticks`/`--script` path exercises the real interface for tests. Simulation continuously updates a source preview; its label explicitly distinguishes that preview from a reconstructed waveform. Capture generates and independently decodes a complete packed frame. Replay displays decoded input. Live mode polls INFO/STATUS, saves telemetry and offers verified software STOP; it never arms or starts a device.

Unknown device CPU use, physical rate, temperature or underruns appear as unknown, not as measured zero. Rates computed from model geometry are targets, not measured pin timing. Use [the physical procedure](PHYSICAL-EVALUATION.md) for live access.

## Colour, audio and finite radio models

```bash
python tools/bytebang.py chroma --mode pal --sample-rate 80000000 --encoder sigma-delta --output dist/pal-colour-line
python tools/bytebang.py chroma --mode tal-phase --sample-rate 20000000 --output dist/tal-colour-line
python tools/bytebang.py chroma --mode pal --sample-rate 40000000 --encoder pdm --output dist/pal-negative
python tools/bytebang.py palette --input dist/plasma/frame-000000 --palette phosphor --output dist/false-colour
python tools/bytebang.py audio --kind sine --frequency 1000 --duration 0.25 --encoder sigma-delta --output dist/audio
python tools/bytebang.py radio-model --scene gate --width 64 --height 48 --ber 0.0001 --drop 0.1 --seed 42 --output dist/radio
python tools/bytebang.py benchmark --word-bits 8 --output dist/encoder-benchmark.json
```

`chroma` retains the packed line and numeric diagnostics, including `NO_BURST`. Acquiring the analytic line decoder is not a colour fidelity PASS. The PAL primitive carries a nominal 4.43361875 MHz subcarrier with continuous phase and alternating V; complete eight-field burst blanking and an acquisition PLL remain unimplemented. TAL uses a lower, nonstandard 1 MHz subcarrier in this comparison. `palette` is explicitly host-only false colour and leaves the signal unchanged.

Audio exports reference/reconstructed PCM16 WAVs, the packed waveform and measured error. Sine, triangle, saw, square, bytebeat and FM sources are available. This is a separate one-bit synthesis experiment, not broadcast television sound. The radio model never opens hardware: packet boundaries are known, erasures are magenta, and conditional BER is separated from accepted-line coverage. It does not solve WiDAC acquisition or demonstrate RF transport.

## Reproduce qualification and builds

The host test suite needs a C++11 compiler (`g++` or `clang++`) for production-core oracle checks. GitHub Actions runs native Windows Server 2022/MinGW and Ubuntu 24.04; an additional Ubuntu job uses AddressSanitizer and UndefinedBehaviorSanitizer on the core and S3 parser.

```bash
python -m unittest discover -s tests/bytebang -v
python tools/bytebang_qualify.py --output dist/qualification
python tools/bytebang_package.py host --output dist/toolkit
```

Qualification produces 18 profile/resolution models, 36 C++ waveform cross-decodes and 36 animated frames: **90 required cases**, plus 20 audio cases, 18 colour cases, 21 radio-payload models and 20 aperture budgets. `artifact-manifest.json` hashes the resulting files. The host package is built from tracked files in a clean checkout; dirty release packaging is rejected. An extracted toolkit carries declared source identity but does not claim its extracted files are unchanged without a separate archive/hash check.

Firmware compile commands from the complete repository checkout (Linux/WSL; these do not flash):

```bash
python -m pip install -r requirements-bytebang-build.txt
pio run -d specimens/bytebang-tv-001/esp8266 -e esp8266_i2s_internal
pio run -d specimens/bytebang-tv-001/esp32s3 -e i2s
pio run -d specimens/bytebang-tv-001/esp32s3 -e spi
pio run -d specimens/bytebang-tv-001/esp32s3 -e radio_disabled
```

The S3 helper-tool pins target Linux x86-64; native Windows target compilation is not claimed. The Windows host lab is separately tested. Each CI firmware artifact includes `.bin`/`.elf`, configuration, effective SDK configuration where applicable, resolved dependencies, `build-receipt.json` and `SHA256SUMS`. S3 packages also include bootloader and partition images with declared flash offsets. A board profile is not board identification. Check the exact source revision and image hashes against the PR before physical evaluation.

Reproducibility here means a pinned build recipe and an identified, hash-checked output. Byte-identical firmware/ELF rebuilds across different hosts are not yet demonstrated; SDK build timestamps and debug paths can differ.

Actions artifacts have a 30-day retention policy; download them promptly or regenerate from the pinned source. The Git source, tests and evidence instructions remain available independently of artifact expiry.

## Research detail and limits

- [Architecture](ARCHITECTURE.md): contracts, buffering, model versus hardware features.
- [DSP](DSP.md): exact timing convention, decoder, encoders, scenes, colour/audio and measured models.
- [ESP8266](ESP8266.md) and [ESP32-S3](ESP32S3.md): actual peripheral implementation and clock/resource assumptions.
- [channel3 audit](CHANNEL3.md) and [WiDAC comparison](WIDAC.md): pinned historical evidence and provenance.
- [Independent firmware review](INDEPENDENT-FIRMWARE-REVIEW.md) and [host review](INDEPENDENT-HOST-REVIEW.md): defects found, corrections and review limits.
- [Physical evaluation](PHYSICAL-EVALUATION.md): owner steps and outstanding device/electrical/RF gates.

Digital bits, reconstructed analogue composite, modulated RF television and native-radio video transport are separate capabilities. Only the first has executed mathematical and host evidence here, plus compiled streaming candidates. No lower evidence class substitutes for an independently observed physical result.
