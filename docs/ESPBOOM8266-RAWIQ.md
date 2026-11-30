# ESPBoOm8266 raw-I/Q burst path investigation

## Source and evidence scope

The read-only reference is [kaboom748/ESPBoOm8266](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd), pinned at `6f50a340946980ca5411afb172490515c110f8dd` (2026-11-06, GPL-3.0). Its author credits ESPARGOS `esp-web-sdr` for the browser interface and claims the ESP8266 raw-I/Q capture port as their own work. No upstream source or UI is copied into this repository.

The project advertises up to 2,048 complex samples per capture, with two signed 10-bit components and a nominal 40 MS/s internal burst rate. The pinned sketch's capture primitive is direct MMIO control (`CTRL=0x3ff20e20`, `IQ_STATUS=0x3ff20e24`, `LAYOUT=0x3ff20e4c`) and a 2,048-word sample buffer at `0x3ffe8000`; the source does not name a public ROM or RFTest capture function. It arms, pulses, waits for DONE with a timeout, disarms, copies samples and validates counts. These are private hardware details inferred from one implementation, not a documented Espressif API. The receiver setup uses separate private SDK/ROM calls for radio/gain configuration. See the pinned [register and capture implementation](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/ESP8266_WebSDR/ESP8266_WebSDR.ino#L327-L401).

Each captured 32-bit word contains signed 10-bit component A in bits 0–9 and B in bits 10–19. Compact `CAP20` sends those 20 bits per sample; `RAW?` sends the original 32-bit words. The browser uses `A − jB` as its complex convention. The 2,048-word capture region occupies 8,192 bytes, followed by 16 guard words; the declared structure is 0x2040 bytes total. The sketch requires the capture object and `_data_start` to be exactly at 0x3ffe8000 and validates that the private copy, BSS and guard areas do not overlap. Its [reference validation map](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/VALIDATION.md#L55-L74) reports storage at 0x3ffe8000, private copy at 0x3fff0b2c and heap start at 0x3fff3468 for that specific build. Those addresses must be recalculated and checked for our compiler/linker image; the upstream map is not portable evidence.

The nominal 40 MS/s rate describes the samples inside a short capture: 2,048 samples correspond to 51.2 μs. The upstream validation reports a 4,124-cycle trigger-to-DONE interval at 80 MHz (51.55 μs), which is consistent with that nominal rate but is not an independent calibrated sample-clock measurement. The same report gives about 470 ms to send one 2,048-sample compact burst at 115,200 baud and records losses on tested faster serial paths. Internal capture rate, UART transfer time and repeated-capture rate must therefore be measured separately. It is not a continuous 40 MS/s host stream. The reference configuration is NodeMCU / ESP-12E, 4 MiB flash, Arduino ESP8266 core 3.1.2, default NONOSDK22x_190703 and 80 MHz.

The upstream [validation note](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/VALIDATION.md) separates the v2 RF experiment from v4 build and serial-command checks. The v2 report observes spectrum-feature shifts while tuning and clipping changes with gain; it does not report strict Wi-Fi-frame decoding. The v4 validation says no RF capture was repeated. Serial truncation, CRC rejection and resynchronization are reported, so transport needs its own local qualification. The pinned v4 `setup()` tunes to 2462 MHz and takes one 2,048-word receive capture before reporting `READY`; it also configures station mode. No TX call appears in that sketch, but this boot-time receive activity and ordinary Wi-Fi initialization are not acceptable defaults for a receive-only diagnostic specimen. See the pinned [startup sequence](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/ESP8266_WebSDR/ESP8266_WebSDR.ino#L2900-L2925).

## Why it is relevant

This is the first identified same-chip alternative to our estimator-window stream. It may offer finite raw spectrum snapshots even while low-IF IQ_EST frames fail to decode. Its capture, memory placement, serial encoding and host replay can be investigated independently of the existing RX firmware.

An independent host decoder now handles the reviewed raw-word and CAP20 payloads in [`python/sdr8266/rawburst.py`](../python/sdr8266/rawburst.py). It checks exact byte counts and odd-sample zero padding, sign-extends both 10-bit components, applies the `A − jB` convention, and writes dimensionless `/512` CF32 with user-supplied sample rate explicitly marked unmeasured. The [synthetic fixture generator](../tools/generate_rawburst_fixture.py) emits both encodings of the same quantized 128 kHz tone. This qualifies only the host representation and replay conversion; it does not capture samples from an ESP8266.

Reproduce the retained fixture and convert either encoding:

```powershell
.\.venv\Scripts\python.exe tools\generate_rawburst_fixture.py `
  --output-dir evidence\offline\rawburst-tone-256
.\.venv\Scripts\python.exe tools\decode_rawburst.py `
  --input evidence\offline\rawburst-tone-256\tone-128khz-256.raw32 `
  --encoding raw32 --samples 256 --sample-rate-hz 2048000 `
  --output evidence\offline\rawburst-tone-256\decoded-raw32.cf32
.\.venv\Scripts\python.exe tools\decode_rawburst.py `
  --input evidence\offline\rawburst-tone-256\tone-128khz-256.cap20 `
  --encoding cap20 --samples 256 --sample-rate-hz 2048000 `
  --output evidence\offline\rawburst-tone-256\decoded-cap20.cf32
```

The tests decode boundary values (−512, −1, 0, 511), check raw32/CAP20 equivalence across odd and even sample counts, and reject truncation, extra bytes and nonzero pad bits. Identical CF32 bytes from both fixture encodings are a host-format result only; they do not establish local RF or receiver behavior.

The original sketch is not a safe blind candidate for these boards. Its setup performs tuning and capture before reporting ready, and it relies on a fixed data-section start, reserved memory/guard areas, and a specific 80 MHz / SDK configuration. The separate local specimen in [`specimens/rawburst`](../specimens/rawburst/README.md) implements startup radio-off, command-gated channels 1–13, a bounded CAP20 snapshot, timeout/disarm checks, post-capture radio-off and guard validation. Its 80 MHz ESP8266 image passes a static layout gate: `_data_start` and the 0x2040-byte capture/guard object begin at `0x3FFE8000`; `.bss` starts after that range; the 8 KiB saved copy is within `.bss`; and heap start follows `.bss`. This proves linked placement for that build only, not runtime DMA bounds.

The local target was flashed on Board A / COM21, physically executed, and subsequently restored to RX 0.1.16. Four bounded 2,048-sample CAP20 captures against Board B / COM24's fixed low-power channel-1 toneburst passed exact-count, CRC, unwritten-word, overrun, guard and post-capture radio-off checks. Each TX session returned its `TX_STOPPED` shutdown checks. The fourth transfer took 576.21 ms from CAP20 request to payload completion (71.09 kbit/s effective payload rate) and 581.83 ms through the END line, including target capture, framing, UART and host scheduling. The target reported 4,138 CPU cycles trigger-to-DONE. Neither value calibrates sample cadence.

All four replays have their strongest FFT bin at 0 Hz. Under the explicitly supplied and unmeasured 40 MS/s replay assumption, the fourth has dimensionless I/Q RMS 0.49474 and strongest-bin level −7.48 dBFS. A centered source, receiver DC, or a mixture is consistent with that result. No source-off raw snapshot was collected because it could contain uncontrolled ambient traffic; the host also cannot observe TX gate state at the instant the receiver snapshots. Therefore source-specific raw-I/Q detection is **INCONCLUSIVE**, while bounded physical acquisition/transport integrity is **PASS**. The [physical receipts](../evidence/physical/rx) and exact limitations are indexed in [`docs/RX-PHYSICAL-TEST.md`](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc).

### Controlled PLL-offset follow-up

The follow-up avoided an uncontrolled source-off raw capture by repeating the owned source with requested TX PLL offsets of +12 and −12 units (two captures each), then comparing four existing center captures. The source acknowledged each offset, and the stop protocol reported center restoration and radio-off after each record transfer. An independent mean-removed lag-one phase estimator gives a +12/−12 median difference of 0.00061147 cycles/sample, with minimum coherence 0.99846. The [hash-linked portable receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json) passes the predeclared relative-response criterion and indicates that the raw-I/Q sample-domain phase slope tracks the controlled source setting.

The absolute hertz interpretation is still unknown: both the nominal 976.5625 Hz per PLL unit and 40 MS/s replay rate are uncalibrated. No TX gate-state readback is sampled at the exact capture instant. Treat this as repeated source-correlated phase-slope evidence, not calibrated carrier frequency, received power, sensitivity, bandwidth or continuous-I/Q qualification. Board A is restored to RX 0.1.16, Board B is on TX 0.1.16, and both status probes show radio off.

## Local reconstruction sequence

1. Read the exact pinned sketch, private MMIO control sequence, memory map, word packing, CRC and serial state machine; record source hashes and preserve the upstream repository as read-only.
2. Build a minimal standalone ESP8266 specimen with radio disabled at startup, explicit receive initialization, no automatic capture, a bounded 2,048-sample maximum and an operator-started single burst.
3. Inspect the linked ELF/map and runtime heap/stack bounds. Reject the specimen if the buffer, guard or saved copy overlaps any live section or if the observed map differs from the assumed capture layout.
4. Add host-generated packing fixtures and independent unpack/CRC tests before touching hardware.
5. Flash only after fresh COM21/COM24 identity checks and the already-preserved full-flash backup check. Use an owner-controlled, bounded 2.4 GHz ISM source and verify count, CRC, guards, transport time and radio-off recovery. Do not take a raw source-off snapshot in an uncontrolled RF environment; use controlled cancellation/shielding or a separately qualified safe baseline method before attempting source-specific attribution.
6. Report burst sample rate, transfer rate and capture repetition rate as three separate quantities. Keep the existing IQ_EST/E4 and low-IF/CIC evidence separate.

No absolute RF power, calibrated frequency accuracy, sensitivity, selectivity, Wi-Fi frame decode, spectrum-mask or compliance conclusion follows from upstream reports or a successful local image build.

The physical follow-up now adds four controlled TX-offset captures at +12/−12 PLL units and compares them with four center captures. Its independent phase-slope analysis passes the relative-response gate; it does not calibrate the requested PLL step or the sample clock. See the [offset experiment](RX-PHYSICAL-TEST.md#controlled-tx-pll-offset-response--2026-11-29-1736-1741-utc) and the hash-linked [portable receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json).

The larger 20-record scan then tested ±3, ±6 and ±9 in addition to ±12 and center. Its predeclared full-range monotonicity/R² gate failed (R² 0.8063); only the post-hoc nonnegative branch was monotonic. In the negative branch, the two −9 records estimate 0.050 and 0.925 phase cycles over the short record under the nominal rate. This points to a near-DC finite-window ambiguity as a candidate mechanism, but its cause is not isolated. See the [multilevel result](RX-PHYSICAL-TEST.md#intermediate-tx-offset-scan-result--2026-11-29-1747-1754-utc) and [20-record receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json). The reconstruction therefore demonstrates finite raw capture and a relative response over part of the offset range, not uniformly useful raw-I/Q tuning.

## Full-word transport follow-up — 2026-11-30

Rawburst 0.1.7 now has a build-qualified `RAW32` command with full-word
little-endian transfer and CRC-32 over all bytes. CAP20 remains unchanged. The
low 20 bits keep the existing signed A/B convention; bits 20–31 are described
as opaque. Existing RAW32/CAP20 equivalence remains a synthetic host-format
result. No physical RAW32 capture has been completed.

The next focused physical diagnostic will compare each transported upper-word
value with the capture buffer's known `0x5AA` sentinel on Boards A and C after
both are placed on the same 80 MHz / 115200 profile. It reports per-capture
sentinel fractions, histograms and bit counts without a threshold. This does
not interpret upper bits as sample extension, ADC width, RF amplitude or source
response. The target/map and physical-preparation state are indexed in
[`docs/EVIDENCE.md`](EVIDENCE.md#raw32-transport-build-and-physical-batch-readiness--2026-11-30)
and the [rawburst guide](../specimens/rawburst/README.md#raw32-full-word-diagnostic-profile--017).
