# rawburst 0.1.8 prefill screen

This is a separate receiver build for the next upper-word experiment. It keeps
the frozen 0.1.7 source and build environment unchanged.

The only accepted RAW32 prefill tokens are `5AA` and `A55`:

```text
RAW32 <count> <5AA|A55>
```

The firmware reports both legal values in `INFO?` and echoes the selected token
as `prefill=` in `RAW32END`. An invalid or missing token is rejected before the
capture begins and requests receiver-off. The capture still uses the established
2048-word linked buffer and guard, full-word CRC, exact count, changed/outside
checks, source-stop path and radio-off check.

The `RAW32DATA` command-to-capture CCOUNT starts after complete RAW32 line
reception and prefill-selector validation, before sample-count parsing. It
includes the full 2,048-word prefill write/readback and arm setup. Retain it as
a positive uint32 firmware-operation diagnostic; the older prefill-free
`<80,000`-cycle host gate does not apply. It is not an RF sample clock or a
source-overlap measurement. The capture-start-to-DONE CCOUNT remains a separate
positive uint32 hardware-path diagnostic.

Build with the pinned ESP8266 platform and framework:

```powershell
pio run -e rawburst018080raw32
```

Run the independent SRAM/map qualification against the resulting ELF before
installing the image:

```powershell
python tools/qualify_rawburst_map.py `
  --elf specimens/rawburst018/.pio/build/rawburst018080raw32/firmware.elf `
  --output evidence/build/rawburst-memory-map-0.1.8-raw32.json
```

This firmware only changes the finite capture prefill marker. The selected
upper bits are a diagnostic buffer-fill label; they are not ADC width, RF
amplitude, calibrated sample rate, or a generic I/Q claim. The frozen
two-receiver/source-state protocol, identity map, exact restoration images and
hash set are in the
[`0.1.8 replacement preregistration`](../../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json).
That file is committed before installation or any source event. The physical
analysis keeps prefill behavior, acquisition integrity, and the descriptive
source-on/off histogram comparison as separate claims.
