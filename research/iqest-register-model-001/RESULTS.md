# IQ_EST register conversion model — 2026-12-04

## Question and result

What exact transformation does the candidate RX application apply to the
32-bit register words it reads at `0x600005DC`, `0x600005E0`, and
`0x600005E4`, and can an independent implementation reproduce that arithmetic
without assigning physical units to those words?

**Application arithmetic: PASS.** The new pure-Python reference implements the
source-visible shifts, decimation averages, signed-16 saturation, phase-zero
E4 stride, and host complex-code normalization. Fixed vectors cover all
firmware windows `k=8..12` and decimation factors `D=1,4,16`. The model is in
[`iqest_register_model.py`](../../python/sdr8266/iqest_register_model.py), its
tests in [`test_iqest_register_model.py`](../../tests/test_iqest_register_model.py),
and the clean-checkout receipt generator is
[`qualify_iqest_register_model.py`](../../tools/qualify_iqest_register_model.py).
The [conformance receipt](conformance.json) records 9/9 fixed vector groups
as PASS and binds source commit `94aec64a77e2544a6ca48e2f0b786dfb70776060`,
the RX source/config, model, tests, qualifiers and historical build receipts
(SHA-256 `93221b942dec746cb93c4bb8f7bfc67a6a5e7da4d17bef17c5d70e7f93da0ca6`).
The separate [Xtensa compiler receipt](compiler-semantics.json) records 5/5
compile-time assertions as PASS for the same source commit and pinned
toolchain `2.100300.220621` / GCC `10.3.0` (SHA-256
`0474e22769152633ee2fb97a909ff63de8ffbbd3e55591fc94f986c210bd8cb5`). Both
receipts explicitly say target execution was NOT RUN.

**Physical register interpretation: BLOCKED / unresolved.** The installed
Arduino ESP8266 core `3.1.2` / framework `3.30102.0` selects
`NONOSDK22x_190703` by default under PlatformIO platform `4.2.1`. Its
`libphy.a` SHA-256 is
`6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`. The
core ROM map `eagle.rom.addr.v6.ld` (SHA-256
`0ec3902b6b35e553f5bbc6daff297e11afaa7227436200b60b438cba1dccbba7`)
places `rom_iq_est_enable` at `0x40006430` and `rom_iq_est_disable` at
`0x40006400`. Searching the pinned SDK tree finds these names only in the
address map: no matching implementation or prototype is present. The retained
ROM disassembly concerns
the separate `ram_rxiq_get_mis` callback and moment registers `0x580..0x58C`;
it does not establish the I/Q sum registers or E4. The application path
assumes the ROM call returns a completed result. Nothing here establishes the
ADC conversion count, estimator accumulator scale, reset/hold timing, or E4
meaning.

## Fixed arithmetic

For each output index `m` and raw window `d`, the source reinterprets the I/Q
register bit patterns as signed 32-bit words, applies an arithmetic right
shift by `k`, sums `D` shifted window values, divides the signed sum by `D`
with C++ truncation toward zero, and clamps to `[-32768,32767]`:

```text
I[m] = sat16(trunc0(sum_d(i32(Iraw[mD+d]) >> k) / D))
Q[m] = sat16(trunc0(sum_d(i32(Qraw[mD+d]) >> k) / D))
```

E4 values are read as unsigned 32-bit words, accumulated in a 64-bit group
sum, divided by `D` with floor semantics, and only output records `0,4,8,...`
are written to the sparse E4 stream. The `RX_BEGIN` E4 mean/min/max summary
uses every raw E4 read. For `N` output records the E4 series count is
`ceil(N/4)`.

The target source uses `static_cast<int32_t>(uint32_word)` and right-shifts
negative values. Five compile-time assertions using the pinned Xtensa GCC
`gnu++17` mode confirm two's-complement reinterpretation, arithmetic negative
right shift, and signed division truncation for the exact target toolchain.
The C++ choices are not portable across arbitrary implementations, so the
reference states the checked target behavior explicitly. It does not hide the distinction
between arithmetic shift (rounding negative values down by powers of two) and
the later signed division (truncating toward zero).

The host kind-2 payload is a packed record `(cycle_count, i16, q16)`, despite
the protocol constant's historical `KIND_IQ_CF32` name. Host tooling later
forms complex values by dividing each signed code by 32768. This is coordinate
normalization only; it does not convert estimator codes into calibrated RF
amplitude.

## Independent checks and evidence limits

The fixed tests use explicit bit-pattern vectors for sign reinterpretation,
negative shifts, the `-1 / D` truncation boundary, all four int16 clamp edges,
wide unsigned E4 accumulation, mean/min/max, and ten output records with
stride-four E4 values `[10,14,18]`. They reject invalid windows, decimations,
word ranges, incomplete groups, and the firmware's 4096-output limit.

Local focused verification passed: 14 new model tests plus 22 existing RX wire
tests (36 total); Python compilation, all nine fixed receipt-vector groups,
source-fragment checks, and `git diff --check` also passed. The full repository
suite has not been run locally in this batch; exact-head hosted qualification
is still required. The pinned PlatformIO Xtensa toolchain
`2.100300.220621` / GCC `10.3.0` also passed five compile-time `gnu++17`
assertions for uint32-to-int32 conversion, negative right shift and signed
division. This compiles but does not execute target code; the probe is added to
the firmware qualification job. The source commit for the current code and
receipts is `94aec64a77e2544a6ca48e2f0b786dfb70776060`.

The saved `.s26wire`, `.cf32`, and `.e4u32` captures contain already
postprocessed records. They can check framing, signed record decoding, and
stride/count alignment, but cannot replay the raw-register arithmetic because
the per-invocation I/Q/E4 words were not retained. Therefore this is a source
conformance reference tested on hand-calculated values, not a comparison to
raw physical register observations.

The historical firmware receipts for RX 0.1.16 (80 MHz) and RX 0.1.17 (160
MHz) pin their build settings and image hashes but predate complete source
input provenance. They are not proof that either binary was built from this
exact source tree or is currently installed on a board. The exact source file,
build profile and historical receipt hashes used for this model are captured
in [`conformance.json`](conformance.json). `specimens/rx/README.md`
previously labeled the candidate 0.1.12; its header is corrected to identify
the current build profiles while preserving its version-specific historical
notes.

No serial ports were opened, no board was reset/flashed, no seed was drawn, and
no RF or capture command was used for this offline batch. The latest passive
Windows inventory receipt at 2026-12-04 13:08:44Z
([machine receipt](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T130844Z.json),
SHA-256 `a97d81b103d0d2dd9062490ef2548df4ce3e7ce72fb5d027a9701034d6c93c33`)
sees CH340 candidates COM12/21/24/28 and excluded S3-class COM16/27. COM28
remains unmatched. No serial endpoint was opened; radio state was not observed.
The snapshot does not positively identify any board or map COM locators to
Board A/B/C.

## Next experiment

The most direct follow-up is an opt-in raw-register diagnostic, capped at 64
output records. It would retain all three raw words for each underlying
IQ_EST call, then compare firmware I/Q records, sparse E4, and `RX_BEGIN`
statistics to this exact model. Three uint32 words per raw call cost 768 bytes
at D=1, 3,072 bytes at D=4, and 12,288 bytes at D=16. The current principal
static arrays and lookup table use about 41,474 bytes, so the D=16 addition
would bring those known allocations to about 53,762 bytes before stack, heap,
and protocol temporaries. This is an estimate, not a fit proof. A 512-byte
payload ceiling would require 24 frames for the D=16 raw stream. Linked SRAM
placement and a runtime free-heap admission check before receiver preparation
are hard gates. The diagnostic must also verify exact raw byte count, CRC and
frame sequence, group alignment across frame boundaries, and exact replay of
I/Q, E4 stride, and `RX_BEGIN` statistics. Any successful comparison would
establish only that the firmware output matches its declared transformation
of those captured register words. It would not recover ROM semantics or
calibrate the RF observation model. See the raw-register design and stop
criteria in the active continuation record.
