# BYTEBANG-TV-001 — delivery and qualification

**Disposition: implemented, independently tested Draft/HOLD research candidate. No automatic merge.**

The qualified implementation is [f68e8fabecc6d5b68687ba9af5d7d2606ca5d697](https://github.com/techrote/SDR8266/tree/f68e8fabecc6d5b68687ba9af5d7d2606ca5d697), tree `d68e13aa82550672576d13c46d3ad35de4fe0549`. All six delivery artifacts below identify this clean source. This report and [machine-readable delivery index](../../evidence/bytebang/delivery.json) are added afterward as documentation only; they do not change that compiled/tested implementation.

- [Integration PR #11 — Draft/HOLD](https://github.com/techrote/SDR8266/pull/11)
- [Mission issue #10](https://github.com/techrote/SDR8266/issues/10)
- [Host and sanitizer CI — PASS](https://github.com/techrote/SDR8266/actions/runs/46160828379)
- [Four-environment firmware CI — PASS](https://github.com/techrote/SDR8266/actions/runs/46160828430)
- [Quick start](README.md), [architecture](ARCHITECTURE.md), [physical evaluation](PHYSICAL-EVALUATION.md)

The native-radio campaign in [Draft PR #9](https://github.com/techrote/SDR8266/pull/9) remains separate. This mission did not modify or merge it. Main remained at bootstrap `ce0f142a07321713e706df0a68db29c8c7ce99e3` at closure inspection. The delivery index records PR #9's distinct initial and closure observations rather than overwriting its evolving history.

## Downloadable artifacts

| Artifact | Download | Contents |
|---|---|---|
| Windows host toolkit and evidence | [15269536749](https://github.com/techrote/SDR8266/actions/runs/46160828379/artifacts/15269536749) | Portable Python toolkit ZIP, checked example capture, nine-scene gallery, three firmware-core GIFs, benchmarks and qualification/model JSON |
| Linux host toolkit and evidence | [15269472102](https://github.com/techrote/SDR8266/actions/runs/46160828379/artifacts/15269472102) | Independently executed Linux equivalent |
| ESP8266 internal I2S/SLC | [15269930745](https://github.com/techrote/SDR8266/actions/runs/46160828430/artifacts/15269930745) | Firmware/ELF, exact configuration, resolved dependencies, source/image receipt, notices and SHA256SUMS |
| ESP32-S3 I2S DMA | [15270150549](https://github.com/techrote/SDR8266/actions/runs/46160828430/artifacts/15270150549) | Firmware/ELF, bootloader/partitions, configuration, dependency/source receipt, notices and hashes |
| ESP32-S3 SPI DMA | [15268764464](https://github.com/techrote/SDR8266/actions/runs/46160828430/artifacts/15268764464) | Separate SPI image and its matching bootloader/partition bundle |
| ESP32-S3 radio disabled | [15269961092](https://github.com/techrote/SDR8266/actions/runs/46160828430/artifacts/15269961092) | Separate image that rejects ARM/START, with its complete build bundle |

Actions retention currently ends **28 December 2026**. Download/archive these bundles or regenerate from the pinned source. Keep each S3 bundle together; its image and bootloader hashes are separately recorded. Reproducible recipes and precise image identity are established; byte-identical rebuilds across all hosts are not promised.

All six archives were downloaded and their advertised SHA-256 values checked. Every listed image and artifact-manifest file was verified, ZIP integrity was checked, and notices/licence files were confirmed in all firmware packages. The downloaded Windows toolkit was extracted without an SDK or Git checkout and passed the full **96-test** suite again on Linux. Native Windows execution is separately established by the Windows CI job.

## Executed qualification

| Gate | Result | Scope |
|---|---|---|
| Windows Server 2022 / Python 3.12.10 | 96 tests PASS | Host algorithms, CLI/TUI, protocol and actual package extraction |
| Ubuntu 24.04 / Python 3.12.10 | 96 tests PASS | Independent host execution with native C++ fixtures |
| ASan + UBSan | PASS | Seven production core/control cases and actual S3 parser/framer |
| Television integration, each OS | 90 required cases PASS | 18 profile/resolution models, 36 C++ exports independently decoded, 36 animated frames |
| Additional model reports, each OS | Executed and retained | 20 audio, 18 colour, 21 finite radio cases, 20 aperture budgets; 12 encoder benchmark rows |
| Target builds | Four PASS | ESP8266; S3 I2S, SPI, radio-disabled |
| Physical evidence | NOT RUN | Device, independently observed digital, analogue, RF and receiver classes |

The television matrix covers 64×48, 96×72, 128×96, 160×120, 256×192 and 320×240 under PAL625, PAL-like progressive and TAL at the 20 Mbit/s reference model clock. It does not assert these combinations sustain output on every MCU.

PLASMA, GATE and KALEIDO each have 12 distinct decoded firmware-core frames at 40 ms/frame. Their GIF bytes match across Windows and Linux. The host gallery was visually inspected from the final artifact. Small gallery differences between hosts are retained under their own hashes; byte equality of that rendered gallery is not an acceptance condition.

The independent decoder fits observed sync edges, checks the complete line lattice and field spacing, and rejects corrupted/truncated captures. It does not import producer raster timing. Two quantized-edge clock-estimation defects were corrected without loosening the final stability criterion; exact PAL64 and custom 8 Mbit/s TAL regressions pass, and deliberately displaced sync remains rejected.

## Compiled resource findings

| Firmware | firmware.bin bytes | Static linker RAM | Principal implementation boundary |
|---|---:|---:|---|
| ESP8266 I2S/SLC internal | 279,760 | 39,428 / 81,920 | Eight-line DMA ring; I2S GPIO routes remain disabled because GPIO3 conflicts with the usual USB-UART bridge |
| S3 I2S | 245,952 | 12,672 / 327,680 | Continuous-clock candidate, two whole DMA-capable frames; independent output observation still needed |
| S3 SPI | 249,264 | 12,872 / 327,680 | 1,024-byte transactions have gaps; no continuous PAL claim |
| S3 radio disabled | 217,440 | 12,592 / 327,680 | No native-radio transmission path; ARM/START rejected |

Static linker RAM excludes runtime frame allocations, driver buffers, task stacks and changing heap use. ESP8266 admits nominal requests from 4 through 80 Mbit/s in its documented discrete set; S3 admits 2/4/8/16 Mbit/s independently. These are configuration candidates, not observed sustained rates. No MCU CPU utilisation, peak/steady heap, physical underrun count, thermal result or physical stop latency was measured.

The final downloaded ESP8266 ELF independently places the halt routine at `0x40100100`, DMA ISR at `0x401001d4` and `system_get_time` at `0x40105fb4`, all in IRAM. The first software halt timestamp is latched, and interrupts are unmasked only after the final I2S enable write. This is code/build evidence; physical last-bit timing remains unobserved.

Final firmware.bin SHA-256 values:

```text
ESP8266 internal I2S/SLC
aa4ac7eedce19e99ba750cb699428b94138881b2fd14f7b57af754d351b1f162

ESP32-S3 I2S
df98a31630dc191aae44705bdae06945f922ef3bb0e4e4f069d452a10a3aabe9

ESP32-S3 SPI
0fba19f49197b39eb23cf1e596d7b9d829cb7874a118826cddb31b92511f97b1

ESP32-S3 radio disabled
9e7b7c8f1a42a92662ccc985074ce9b8e21987a757bd7c06634b7791a75b6738
```

The delivery JSON includes archive, ELF, bootloader and partition hashes, resolved linker statistics and disclosed build warnings. Warnings did not fail compilation: they include inactive-backend declarations, an unused external-clock member in an SDK initializer, the explicit deprecated ESP8266 Wi-Fi-off call and upstream script warnings.

## Useful model results

First-order sigma-delta is a practical initial baseline under the declared reconstruction models. At 1 kHz, 48 kHz audio and 32-times oversampling, SNR is 18.79 dB for word PWM/PDM, 26.98 dB for SD1 and 27.31 dB for bounded experimental SD2. SD2 performs worse than SD1 at 100 Hz and 18 kHz in the same sweep; it remains an experiment.

The eight-bar analytic colour comparison gives the following RGB RMSE in 8-bit channel units:

| Model bit clock | PAL chroma-line, SD1 | TAL 1 MHz chroma-line, SD1 |
|---|---:|---:|
| 20 Mbit/s | 79.73 | 2.98 |
| 40 Mbit/s | 17.71 | 2.78 |
| 80 Mbit/s | 7.83 | 0.87 |

PAL distributed-word PDM at 40 Mbit/s produces **NO_BURST** and is retained as negative evidence. `ACQUIRED` only means the known-carrier/parity analytic decoder recovered coefficients. Complete PAL eight-field burst blanking, the absolute colour-field epoch, acquisition PLL, electrical reconstruction and real receiver colour remain outstanding. Host LUT palettes add no signal chrominance.

The finite native-radio model makes delivery costs explicit. A 160×120 OSR8 frame contains 180,480 wire bits: 4.512 Mbit/s at 25 frames/s even before additional acquisition/transport overhead. With seeded 0.001 bit errors, only 26 of 120 rows pass both CRCs. Conditional payload BER uses header-admitted packets, while accepted-row coverage is reported separately. Known packet boundaries and ideal aperture arithmetic do not establish RF acquisition or continuous video.

WiDAC's historical software write rates, envelope periodicity, conditional payload recovery, native I/Q apertures and temperature observations are pinned in [WIDAC.md](WIDAC.md). None was newly reproduced here. Three S3 boards may support a later transmitter/two-receiver experiment only after identification and a separate authorized setup. The owner's SDR model and its actual coverage/bandwidth/capture modes remain unknown.

## Owner evaluation and outstanding work

Start with the [host quick start](README.md): render/decode a capture, exercise the TUI, try `chroma`, `palette`, `audio` and `radio-model`, then inspect the numeric receipts. No device connection is required for those steps.

For physical continuation, follow [PHYSICAL-EVALUATION.md](PHYSICAL-EVALUATION.md). It begins with passive discovery and current board/USB identity, verifies source/image hashes and exact flashing authority, then uses INFO/STATUS, a modest software benchmark and one explicitly admitted finite digital run. Explicit configuration is sent on the same connection before ARM. START acknowledgement alone is insufficient; the host requires positive completed work, zero reported faults and a verified STOPPED state, while retaining failures.

ESP8266 output remains internal. S3 preserves native USB GPIO19/20 and keeps its configured digital pins idle until admission. No GPIO wiring, soldering, external DAC, passive network, antenna or analogue circuit was added. Never connect an unconditioned GPIO to a 75-ohm input. Telemetry cannot qualify electrical composite or RF reception; conventional television-band emissions are not authorized by earlier 2.4 GHz research permissions.

Remaining implementation limits include S3 per-frame encoder-state reset, incomplete physical underrun observation, bounded custom TAL receiver acquisition, no arbitrary sparse raster order, no integrated audiovisual stream and no broadcast-compatible sound. LCD_CAM and ESP8266 HSPI are documented alternatives, not implemented backends in this delivery.

Recommended successors are [#12 physical qualification](https://github.com/techrote/SDR8266/issues/12), [#13 measured optimization](https://github.com/techrote/SDR8266/issues/13), [#14 TAL/PAL colour acquisition](https://github.com/techrote/SDR8266/issues/14) and [#15 separately gated native-radio video](https://github.com/techrote/SDR8266/issues/15). All are **NOT STARTED**. The expanded Visions, audio and graphical workbench directions remain later roadmap items.

The [adverse-development register](../../evidence/bytebang/adverse-development.json) preserves the unavailable Ninja package, Windows test-fixture timing defect, control/parser/IRQ defects, decoder failures and notice-packaging correction. Final qualification did not waive or weaken those gates.
