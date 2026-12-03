# RAW32 word representation audit — 2026-12-02

## Question and disposition

Trace the existing ESP8266 RAWBURST receiver path and assess what its packed
lane codes mean. This is a read-only source and archive audit; no hardware was
operated and no files other than this note were changed.

**Disposition:** the firmware's transport of capture words is established, and
the low-lane signed-10 decode is an upstream implementation convention. The
physical source and effective width of those lanes remain unknown. Under that
decode, `-256` and `+255` are the endpoints of the signed-9 range. They are
inside the signed-10 range, not signed-10 rails, and are not established ADC
clipping or saturation values.

## Firmware path and guarantees

The local receiver pins PlatformIO Espressif8266 `4.2.1` and Arduino core
`3.1.2` in [`specimens/rawburst/platformio.ini`](../specimens/rawburst/platformio.ini).
The pinned core defaults to SDK `SDK22x_190703` / `NONOSDK22x_190703` in
`C:/Users/_/.platformio/packages/framework-arduinoespressif8266/tools/platformio-build.py:179-188`.
The inspected archive is
`C:/Users/_/.platformio/packages/framework-arduinoespressif8266/tools/sdk/lib/NONOSDK22x_190703/libphy.a`,
SHA-256 `6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`.

In [`specimens/rawburst/src/main.cpp`](../specimens/rawburst/src/main.cpp):

- Lines 37–59 place 2,048 volatile 32-bit words at `0x3ffe8000`, with 16
  guard words. Lines 202–250 initialize station/channel state and set a private
  PBUS receive profile; lines 236–249 show the fixed profile writes and
  readbacks.
- Lines 323–388 prefill, arm, pulse and wait on the private MMIO capture path
  (`CTRL=0x3ff20e20`, `STATUS=0x3ff20e24`, `LAYOUT=0x3ff20e4c`). The firmware
  copies each completed word unchanged, then checks completion/count, changed
  words, untouched tail, guard, disarm and radio-off. These are acquisition
  integrity checks, not a specification of the captured signal.
- CAP20 masks to the low 20 bits and packs them at lines 399–455. RAW32 CRCs
  all four bytes and emits the original word least-significant byte first at
  lines 458–494. INFO reports `CAP20-LSB20-S10` and `raw32-le-u32` at lines
  518–536. Neither label establishes analog units or ADC provenance.

The active 0.1.9 bank source uses the same path:
[`specimens/rawburst019longcodebankruntime/src/main.cpp`](../specimens/rawburst019longcodebankruntime/src/main.cpp)
lines 101–110, 394–408, 535–576, 1157–1160 and 1204–1252. It reads each word
into the saved buffer unchanged and emits four low-to-high bytes.

## Lane decode and endpoint evidence

The pinned, read-only upstream reference is
[`kaboom748/ESPBoOm8266` at commit `6f50a340946980ca5411afb172490515c110f8dd`](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd).
Its `iqSigned10` masks to 10 bits and sign-extends at 512; `iqDecode` takes A
from bits 0–9 and B from bits 10–19 ([source lines 1916–1930](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/ESP8266_WebSDR/ESP8266_WebSDR.ino#L1916-L1930)).
That code is the chosen decoder convention, not a vendor format specification.

For one 32-bit word `w`, the convention is:

```text
A = w & 0x3ff;       B = (w >> 10) & 0x3ff
signed10(x) = x if x < 0x200 else x - 0x400
-256 is lane code 0x300; +255 is lane code 0x0ff
signed-10 extrema are -512 (0x200) and +511 (0x1ff)
```

Thus the codes `0x000..0x0ff` and `0x300..0x3ff` comprise the signed-9 range
when interpreted as signed 10-bit values. Equivalently, bit 9 equals bit 8.
The hash-bound 122-record audit reports all decoded lanes within `[-256, 255]`
and no outer signed-10 codes:
[`research/rawburst019-endpoint-corpus-20261201.md`](rawburst019-endpoint-corpus-20261201.md),
especially lines 11–24 and 41–52. This proves only the observed code support in
those captures. It does not distinguish sign extension, a ±256 code clamp,
truncation, or another upstream transformation.

## SDK and documentation boundary

The local SDK binary audit found `phy_chip_v6_cal.o:ram_rxiq_get_mis` at object
offset `0x1d54`, size `0x1ca`; it reads MMIO `0x60000580..0x6000058c` and
computes two output bytes. The audit found SDK/ROM call paths through a PHY
function-table slot, but did not find a RAWBURST call or a link from those two
bytes to the 32-bit capture buffer. See
[`research/ram-rxiq-get-mis-audit.md`](ram-rxiq-get-mis-audit.md), lines 11–28,
34–50 and 61–82. Do not equate this helper with the RAW32 lane source.

Espressif's [ADC FAQ](https://docs.espressif.com/projects/esp-faq/en/latest/software-framework/peripherals/adc.html)
describes the conventional ESP8266 ADC as 10-bit and says its internal RF
integration leaves ADC bitmap/register details undocumented (FAQ lines 13–24).
It does not document the RAWBURST MMIO path or identify these words as ADC
samples. The capture source remains private and undocumented; no evidence here
establishes analog clipping, RF level, ADC aperture, estimator encoding, or
calibrated I/Q semantics.

## Bounded follow-up experiment

The exploratory proposal below was implemented as a separate
[36-bank gain-step campaign](raw32-gain-step-method-20261202.md). That current
method note supersedes the earlier 64-word description and records the final
global-control, source-association, integrity, restoration, and geometry
requirements. The original proposal is retained as dated research history.

**Question:** can readback-verified receiver gain steps produce low-lane codes
outside the signed-9 interval under the same controlled source condition?

Use one ESP8266 receiver at a fixed location, channel, CPU clock and source
placement. Add an opt-in firmware selector for small PBUS gain profiles 0, 1
and 2, verify each profile's PBUS readback, and acquire four 64-word active
captures per profile in randomized blocks. At each profile, acquire four
64-word source-off and four armed-but-not-started control captures. Use the
same predeclared point in the source schedule for every active capture. Keep
the approved 2.4 GHz source bounded with explicit start, enforced short stop,
and tested recovery. Stop and restore the gain-0 profile if a PBUS readback,
capture-integrity, TX-stop or radio-off check fails.

**Fixed primary discriminator:** for each 10-bit lane code `x`, count it as
outside the signed-9 interval iff `((x >> 9) & 1) != ((x >> 8) & 1)`—equivalently,
the signed-10 decode is below `-256` or above `+255`. Report the numerator and
denominator (`128 lane codes per 64-word capture; 512 per four-capture
gain/state`) per capture, then per gain/state, with input hashes. Predeclare a
reproducible expansion as at least one such code in two or more of four active
captures at gain 1 or 2 and none in the matched controls. Keep endpoint
occupancy descriptive and separate from acquisition integrity and
source-association gates.

A reproducible expansion would disprove an invariant sign-extended signed-9
format. No expansion would remain **INCONCLUSIVE** between sign extension, a
code clamp, and other transformations; it would not establish analog clipping.
The upstream implementation exposes `pbus_set_rxbbgain` and explicitly says
gain indices are uncalibrated and high values can clip the receiver
([pinned source lines 1986–2003](https://github.com/kaboom748/ESPBoOm8266/blob/6f50a340946980ca5411afb172490515c110f8dd/ESP8266_WebSDR-v1beta/ESP8266_WebSDR/ESP8266_WebSDR.ino#L1986-L2003)).
Accordingly, treat the profiles as relative settings, not dB or RF-level
measurements.

### Local implementation feasibility

The local RAWBURST and BANK32 initialization paths have no runtime gain
selector. [`specimens/rawburst019longcodebankruntime/src/main.cpp`](../specimens/rawburst019longcodebankruntime/src/main.cpp)
currently writes PBUS bank 3/address 1 = `0` and bank 3/address 2 = `6`, then
reports fixed `RF0/VGA0`; the one-shot RAW32 path uses the same baseline
([`specimens/rawburst/src/main.cpp`](../specimens/rawburst/src/main.cpp)). The
pinned local SDK's `phy_chip_v6.o` exports `pbus_set_rxbbgain` at object offset
`0x630` (size `0x6e`). Its disassembly matches the pinned upstream mapping:
indices 0, 1, 2 correspond to bank-3 values `(0,6)`, `(0,14)`, `(0,22)`.
This is local binary/source evidence plus an upstream implementation match, not
vendor-backed calibration or a dB scale.

The isolated implementation should be a separate compile-gated gain target
with a distinct firmware version; keep BANK32-0.1.2's default behavior fixed.
Extend `INIT` compatibly with an optional index limited to 0–2. After setting
the profile, require readbacks of PBUS bank 2/address 1, bank 3/address 1,
bank 3/address 2, and the capture layout before acknowledging success. Include
the gain index and readbacks in `INIT` and `INFO`; turn RX off on mismatch.
Because `pbus_set_rxbbgain` is an internal pinned-SDK symbol, any call through
its ABI must be gated to the exact SDK archive identity. A direct PBUS-profile
write in a separate specimen is another option, but should not be folded into
the fixed-gain runtime.

A useful follow-up design is 36 banks: four randomized repetitions for each
gain (0, 1, 2) crossed with source-off, ARM-only, and bounded-active, with one
fresh INIT/lease per bank. Hold receiver/source position, channel, clock and
waveform fixed. Use the existing bounded source event and stop/recovery checks.
For the fixed primary discriminator, count lane codes with bit 9 different
from bit 8 on scored rows 0–30: 3,968 codes per bank and 15,872 per four-bank
gain/state cell. Two or more of four active banks with any such codes at gain
1 or 2, and none in matched controls, would disprove an invariant
sign-extended signed-9 representation. No such code remains **INCONCLUSIVE**
between sign extension, a clamp and other transformations. Neither result
establishes analog clipping, RF level, or gain in dB. The current fixed-BANK32
builder, plan and verifier are version-locked, so the gain target needs its own
build/map receipt and version-aware host plan/runner/verifier.
