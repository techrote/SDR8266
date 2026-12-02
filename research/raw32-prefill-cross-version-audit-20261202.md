# RAW32 upper-word prefill cross-version audit — 2026-12-02

## Question and disposition

Does the opaque upper 12-bit field in a full RAW32 transport word follow the
selected buffer prefill, or is it overwritten before the payload reaches the
host? The retained physical experiments already answer the prefill question
for RAWBURST 0.1.8, and the 0.1.9 source comparison finds the same capture-word
copy, CRC, and serializer. A new two-prefill sweep would repeat that
discriminator and is **NOT-RUN / NOT-NEEDED**.

The strongest supported description is that the upper field is part of the
32-bit value read from the capture-memory path and sent before host replay. Its
physical meaning, internal producer, and relation to any ADC or RF status field
remain unknown.

## Existing physical result

The completed 0.1.8 prefill-selection screen crossed two receivers (A/C), two
prefills (`0x5AA`/`0xA55`), and source-off/bounded-active conditions in 32
captures. The full pre-arm buffer readback and capture integrity checks passed.
The registered prefill-follow gate failed: all four receiver-by-source cells
had zero selected-prefill following. Independent histogram recomputation over
all 65,536 words found `word >> 20 == 0x003` for every returned word. Each cell
contains eight captures (four per prefill), each payload is 8,192 bytes, and
the sidecar CRCs match.

This establishes that, in this tested 0.1.8 capture path, the upper field did
not retain either selected prefill and did not vary with the commanded source
state. It does not identify the field as ADC data, a status tag, or any other
specific hardware value.

- [Frozen 0.1.8 prefill-screen method and disposition](rawburst018-prefill-screen-20261130.md)
- [Run-order receipt](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/run-order.json), SHA-256 `8C54A26F3712286E3EA32EC25AEE1F66DE2CE1BEACAB134FB965317F10A1822C`
- [Registered analysis](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/analysis.json), SHA-256 `1828364E6E9B5676A7E3956CEC1BEA20FD4E790DEBBA5EBC574C623BA1BB84CC`
- Acquisition integrity: **PASS**; prefill-follow scientific gate: **FAIL**.

## Source and build comparison

Both firmware sources use the same capture-memory address and control/status/
layout registers. Both copy each completed 32-bit capture word unchanged into
the saved-word buffer. The exact `raw32Crc()` and `sendRaw32()` function bodies
are byte-for-byte identical: CRC and serialization cover all four bytes in
little-endian order. The CAP20 path separately masks to 20 bits.

The relevant 0.1.9 difference is lifecycle: 0.1.8 writes and reads back the
prefill immediately before capture; 0.1.9 performs the prefill/readback in
`PREPARE`, then one-shot `GO` validates that state. The word copy and RAW32
serializer are unchanged.

| Version | Source SHA-256 | Build commit | Image SHA-256 | ELF SHA-256 |
|---|---|---|---|---|
| 0.1.8 | `FBDB4C49434D34661CB2131BC275A174E74DFFB8574C961E8BDAADA1031D6676` | `efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a` | `D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0` | `F4642B8BD2E101DB171D4CB07C606054B93F6E6A4E8C7D5AAD9481A0C3F33433` |
| 0.1.9 | `21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D` | `ef39fece3686b384d70e4b46f69f719255d535b4` | `286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C` | `3B59FA63FAA8F78D8B69853E7A2B5D9BBFBF311D00E955171140AD197D4C0CAB` |

The later 0.1.9 acqdiag-v2 run used `0x5AA` only and also observed `0x003`
throughout its source-off and bounded-active payloads. It confirms the newer
PREPARE/GO image path but does not change the registered 0.1.8 prefill result.

The [Espressif ESP8266 ADC FAQ](https://docs.espressif.com/projects/esp-faq/en/latest/software-framework/peripherals/adc.html)
states that internal RF ADC bitmap and register details are not public. The
separate `ram_rxiq_get_mis` SDK helper is not linked to this RAW32 capture path
in the available source/archive audit. Neither source comparison establishes
ADC provenance, analog units, calibrated I/Q, RF level, or sample-clock rate.

## Next distinct experiment

The implemented 36-bank PBUS gain-step campaign is a different perturbation:
it crosses readback-verified receiver profiles 0/1/2 with source-off,
ARM-only, and bounded-active conditions. Add `word >> 20` histograms by gain
and source condition as a descriptive secondary analysis, separate from its
predeclared signed-lane discriminator and source-association gate. A change
would show gain dependence under those tested settings; no change would leave
the field's meaning unresolved. This experiment remains **NOT-RUN** until the
operator records the measured fixed-layout geometry and a fresh device
preflight is bound to a committed plan. The 48-bank A/C position crossover
remains the higher-priority source-association experiment.
