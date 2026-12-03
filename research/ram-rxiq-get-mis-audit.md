# `ram_rxiq_get_mis` SDK and ROM caller audit

**Date:** 2026-11-29

**Claim class:** local SDK binary and physical ESP8266 ROM inspection

**Hardware:** Board A / COM21, identified as ESP8266EX; no flash was read or written for this audit, and no RF test was run.

## Source identity

The RX specimen pins Arduino ESP8266 core `3.1.2` (`framework-arduinoespressif8266@3.30102.0`) and PlatformIO Espressif8266 platform `4.2.1`. Its `platformio.ini` does not select an SDK variant. In the pinned core's `tools/platformio-build.py`, the first `NONOSDK_VERSIONS` entry is `SDK22x_190703` / `NONOSDK22x_190703`, and that entry is the default. The inspected archive is therefore:

`framework-arduinoespressif8266/tools/sdk/lib/NONOSDK22x_190703/libphy.a`

SHA-256: `6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`.

## SDK function and table installation

Using the core-pinned `xtensa-lx106-elf-nm` and `xtensa-lx106-elf-objdump` tools:

- `phy_chip_v6_cal.o` defines `ram_rxiq_get_mis` at object offset `0x1d54`, size `0x1ca` bytes.
- `phy_chip_v6.o` has an `R_XTENSA_32` data relocation to the symbol. In `register_chipv6_phy`, that pointer is installed at byte offset `72` in the PHY function table: slot **18** (zero-based).
- The function body reads words at offsets `0x380`, `0x384`, `0x388` and `0x38c` from literal base `0x60000200`, corresponding to `0x60000580..0x6000058c`.
- It reduces its first register argument (`a2`) by two and uses that value as an arithmetic right-shift count. Its sixth register argument (`a7`) is used as a pointer for two one-byte stores. The body also uses other arguments and multiword arithmetic.

This remains a computation over hardware state, not a four-word accessor. The source-level prototype, input meanings and units, output encoding, and exact receiver-state requirements are not exposed by the archive.

The same `phy_chip_v6_cal.o` member defines `ram_rxiq_cover_mg_mp` at object offset `0x1f30`. Its code loads table slot 18 at `0x1ff0`, calls it indirectly at `0x1ff6`, and passes a pointer to two local bytes in `a7`. The two returned bytes are read immediately afterward. This is an SDK-side caller in addition to the ROM caller found below; the higher-level path into either cover routine is still unresolved.

## Read-only Board A ROM inspection

COM21 enumerated as the USB-SERIAL CH340 at the previously recorded Board A port. Esptool `4.11.0` (the locally installed PlatformIO `tool-esptoolpy`) confirmed `ESP8266EX`, Wi-Fi feature and 26 MHz crystal. With the chip held in ROM serial download mode, `dump_mem` read 65,536 bytes from `0x40000000` into a private `%TEMP%` file. The raw file's SHA-256 is `32F199BF10DA9A08C6C4E1B556B29C7606656B8A6D04E4F17D5AFA74E5D98C68`. The ROM dump was not added to the repository. This operation reset the board but did not write flash or transmit RF.

The exact core's `tools/sdk/ld/eagle.rom.addr.v6.ld` maps:

- `rom_rxiq_get_mis` at `0x40006628`;
- `rom_dc_iq_est` at `0x4000615c`;
- `rom_rxiq_cover_mg_mp` at `0x40008b6c`.

Disassembly of the dump shows `rom_rxiq_cover_mg_mp` loading the function-table pointer through the ROM global at `0x3fffc730`, reading table slot 18 at instruction `0x40008c0f` (byte offset `72`), then calling that pointer at `0x40008c15`. The call site places a pointer to two local output bytes in `a7`; it reads those two bytes after the call. Combined with the SDK relocation, this identifies a ROM call site for the SDK-installed `ram_rxiq_get_mis` callback. The ROM and SDK RAM cover helpers both call slot 18. Separately, `rom_dc_iq_est` calls table slots 13 and 12; it is not evidence that `rom_dc_iq_est` itself invokes slot 18.

The ROM dump also contains a distinct ROM symbol named `rom_rxiq_get_mis`. Its body reads the same four MMIO offsets and computes two output bytes. Do not conflate this ROM implementation with the `ram_rxiq_get_mis` implementation installed into slot 18 by the selected SDK.

This resolves the table slot and call sites in both the SDK RAM cover helper and the ROM cover helper. It does not show which application operation reaches either helper, prove that a helper ran during a particular past capture, or identify every argument's meaning, units, valid timing and side effects. The local RX firmware still does not call the routine directly, and no returned second-order values have been captured.

After the esptool reset, a sanitized RX `INFO` query on COM21 reported RX 0.1.11, ESP8266EX, 4 MiB, 80 MHz, `radio=off`, SDK opmode off, AGC restored and 8,128 free heap. A separate sanitized COM24 `INFO` query reported TX 0.1.16, ESP8266EX, 4 MiB, 80 MHz, `radio=off`, and all shutdown checks passing. Unique chip identifiers were discarded.

## Disposition

Do not call the callback from application firmware with guessed arguments. The physical RX 0.1.11 captures sampled the four MMIO locations directly and all returned zero; they did not record the callback's two computed output bytes. Those zero values neither confirm nor refute the upstream second-order-statistics interpretation. The table slot and both cover-helper call sites are now known; reachability from the application, exact ABI/state, and a safe way to capture returned values remain open.

## Reproduction

1. Confirm the connected target by enumerating COM21 and running chip identification with unique identifiers captured privately or redacted from logs.
2. Use the installed PlatformIO esptool `4.11.0` executable on COM21 with `--chip esp8266 --baud 115200 --after hard_reset dump_mem 0x40000000 0x10000 <private-temp-file>`. This reads ROM memory only; do not substitute a flash command.
3. Hash the exact 65,536-byte result. Wrap the binary as an executable Xtensa ELF with a linker section based at `0x40000000`, then disassemble the three mapped addresses with the pinned `xtensa-lx106-elf-objdump`.
4. Inspect the same pinned `libphy.a` relocation and `register_chipv6_phy` table write. Check the ROM call sequence at `rom_rxiq_cover_mg_mp` and distinguish table slot 18 from the separate ROM symbol.

The machine-readable summary is [`evidence/offline/rx-iq-get-mis-sdk-audit.json`](../evidence/offline/rx-iq-get-mis-sdk-audit.json).

## Natural SDK initialization reachability — 2026-12-01

A second read-only disassembly pass followed the function-table entry upstream
through the selected SDK archive `NONOSDK22x_190703/libphy.a` (SHA-256
`6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`). The
conditional route is:

```text
register_chipv6_phy
  -> register_phy_ops -> phy_init -> chip_v6_initialize_bb
  -> phy_bb_rx_cfg -> set_rx_gain_testchip_50
  -> [gated] set_rx_gain_cal_iq -> ram_rfcal_rxiq
  -> slot 67 ram_rxiq_cover_mg_mp -> slot 18 ram_rxiq_get_mis
```

This is a **static call-graph PASS** for reachability during one SDK RX gain/IQ
calibration path. The source contains dynamic gates; if `set_rx_gain_cal_iq`
executes, nested loops predict eight slot-18 calls. That count is a static
prediction, not observed execution. The matching core's RF-init configuration
defaults `rf_cal_use_flash` to 1, and Espressif describes partial calibration
as the default for this SDK generation, so actual ordinary-boot execution is
**INCONCLUSIVE**. No local receiver operation has been shown to reach the
callback, and its ABI, argument meanings and call window remain unresolved.

Do not invoke the callback directly or infer its output from the four MMIO
words. The next safe offline action is to recover the calibration branch's
caller values from the exact archive/core, or to design an ABI-preserving
observation through the natural calibration path only after the prototype and
valid call window are proven. No callback instrumentation or physical capture
was performed. See [Espressif's RF calibration guidance](https://docs.espressif.com/projects/esp-faq/en/latest/development-environment/debugging.html)
and the preserved [machine receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json).

## Exact argument-flow follow-up — 2026-12-02

The fixture-backed auditor now traces register and stack argument sources
through the conditional call chain in the same hash-pinned archive. The static
source mapping passes; exact runtime argument values, dynamic gate values, and
ordinary startup reachability remain **INCONCLUSIVE**. The updated machine
receipt is
[`rx-iq-get-mis-abi-audit-20261201.json`](../evidence/offline/rx-iq-get-mis-abi-audit-20261201.json).

At `set_rx_gain_testchip_50+0x8bc`, the SDK calls `set_rx_gain_cal_iq` only if
the config word at the first helper's `a3` pointer has bit 16 clear and the
helper's `a2` input is nonzero. When that gate passes, the call supplies
`a2=0` and `a3=8`; the other register and stack arguments are caller inputs or
bytes loaded from its incoming stack. This zero selector chooses five outer
iterations in `set_rx_gain_cal_iq`; its inner loop calls `ram_rfcal_rxiq` four
times per outer iteration. Therefore the exact static schedule is 20
`ram_rfcal_rxiq` calls if the gate passes. Each invocation calls table slot 67
once, and `ram_rxiq_cover_mg_mp` calls slot 18 twice, for a conditional static
prediction of 40 callback calls.

The earlier eight-call estimate counted only the four inner calls in one
outer iteration. It is superseded by this five-iteration trace. The callback
arguments' source expressions and local output pointers are mapped, but several
numeric inputs depend on runtime calibration results and the dynamic entry
gate. The audit result is consequently **INCONCLUSIVE**, despite the static
symbol, call-chain, argument-source and loop checks passing. Do not call the
callback from application firmware. This result does not show that ordinary
startup ran the callback, that any previous RAWBURST capture exercised it, or
that it supplies RAWBURST sample data. No hardware was used for this follow-up.

## Initialization gate and counter confirmation — 2026-12-02

The updated exact-archive audit follows the caller values into
`set_rx_gain_testchip_50` and resolves the counter initialization. It checks
`NONOSDK22x_190703/libphy.a` at SHA-256
`6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`. The
machine receipt remains **INCONCLUSIVE** overall because the BSS configuration
word and broader ordinary-startup reachability are not known at runtime.

Within `chip_v6_initialize_bb`, the channel check at `+0x3038` branches directly
to `phy_bb_rx_cfg` at `+0x3042` when zero; when nonzero, the intervening
`chip_v6_set_chan` call falls through to that same call. This proves local
branch convergence inside the function. It does not prove that the function is
called on every ordinary boot.

At `phy_bb_rx_cfg+0x3a0` (`+0x2a3a`), the caller sets `a2=1` at `+0x2a18` and
loads `a3` from a literal at `+0x2a1a`. The literal at `+0x2694` relocates to
`.bss+0x10`, the start of `chip6_sleep_params`. In the helper,
`set_rx_gain_testchip_50` saves incoming `a2` to `[a1+32]` and `a3` to
`[a1+28]`; it later reloads them for the nonzero-`a2` gate and configuration
bit checks. The passed `a2=1` resolves the nonzero gate to **PASS** on this
static call path. The configuration pointer's first word is runtime BSS state:
the helper checks bit 16 in both its early skip branch (`+0x6fc/+0x6ff`) and its
later entry gate (`+0x8a3`). Whether bit 16 is clear at these checks is
**INCONCLUSIVE**. The combined gate therefore remains **INCONCLUSIVE**.

The five-iteration loop count is supported by local initialization, not by an
unknown incoming stack value. `set_rx_gain_cal_iq` allocates an 80-byte frame
at `+0x16c`, writes literal zero from `a12` to `[a1+76]` at `+0x1ce`, then
first reloads that slot at `+0x1d8`. The setter supplies `a2=0` at `+0x8a8`,
so the callee's `movnez` leaves its default limit of five. The loop increments
and stores the local counter at `+0x426..+0x430`, then returns to its condition
at `+0x43b`.

The caller also writes its outgoing seventh argument to `[caller a1+0]` at
`+0x8ba` before the `call0` at `+0x8bc`. Here caller `a1` is the caller's
current stack pointer at the call site. The local RX toolchain reports GCC
10.3.0. Its Xtensa target uses `a2` through `a7` for six argument words;
`FIRST_PARM_OFFSET` is zero, and the backend places argument words beyond six
on the stack. The callsites here use `call0`, for which the target's
non-windowed `WINDOW_SIZE` is zero. GCC maps the incoming argument pointer to
the caller's pre-call stack pointer plus the callee's frame size. Therefore,
if S is the callee entry SP (equal to caller pre-call `a1`), the caller's
stack argument at S+0 appears at callee `[a1+80]` after the 80-byte frame. The
initialized counter at callee `[a1+76]` is S-4, so the slots are distinct.
This is corroborated by the observed caller store, callee frame allocation,
and local counter store in the exact archive. See the GCC 10.3
[Xtensa argument-pointer definition](https://github.com/gcc-mirror/gcc/blob/releases/gcc-10.3.0/gcc/config/xtensa/xtensa.h#L183-L189),
[target and stack argument layout](https://github.com/gcc-mirror/gcc/blob/releases/gcc-10.3.0/gcc/config/xtensa/xtensa.h#L390-L432),
[argument mapping](https://github.com/gcc-mirror/gcc/blob/releases/gcc-10.3.0/gcc/config/xtensa/xtensa.c#L1996-L2044),
and [incoming argument-pointer elimination](https://github.com/gcc-mirror/gcc/blob/releases/gcc-10.3.0/gcc/config/xtensa/xtensa.c#L2572-L2592).

Conditional on the helper gates passing and the shown static loops running,
the resulting schedule is five outer iterations, four `ram_rfcal_rxiq` calls
per iteration, one slot-67 call per RF-calibration invocation, and two slot-18
calls per cover-wrapper invocation: 20 RF-calibration calls and 40 callback
calls. This is still a static conditional count, not observed execution or an
RF sample-rate calibration. The callback remains prohibited from direct
firmware invocation, and no hardware was used for this follow-up.

## BSS config bit-16 writer and startup trace — 2026-12-02

A later object-relocation pass refined the earlier statement that the
`chip6_sleep_params` bit-16 state was wholly unknown. The exact pinned
`NONOSDK22x_190703/libphy.a` archive SHA-256 is still
`6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`;
`phy_chip_v6.o` has SHA-256
`6c30e830837b39ae0e874c562cbcef1c8ba2a2b9c7fb0794525e1f690c7b8d66`.
The `chip6_sleep_params` object is `.bss+0x10`, size `0x94`.

Among all direct first-word stores found in the pinned archive:

- `phy_chip_v6.o::tx_cap_init` loads word 0 at `+0xe78`, ORs `0x00040000`
  (bit 18) at `+0xe7a`, then stores at `+0xe7d`; it preserves bit 16.
- `phy_sleep.o::pm_wakeup_init` ORs `0x08000000` (bit 27) into word 0 at
  `+0xcf1..+0xcf8`, calls `register_chipv6_phy`, then clears bit 27 with mask
  `0xf7ffffff` at `+0xd0b..+0xd10`; both stores preserve bit 16.
- The earlier apparent low-word writer was misattributed. In
  `phy_chip_v6_ana.o::chip_v6_set_chan_offset`, literal relocations at `+0xf58`
  and `+0xf5c` resolve to `chip6_phy_init_ctrl` and `phy_freq_offset`; its
  `s16i` stores target `phy_freq_offset`, not `chip6_sleep_params`.

In `libmain.a::app_main.o`, the BSS-zeroing loop at `.irom0.text+0xfc8..+0xfdb`
precedes a conditional startup path through local entry `+0xa8` to
`register_chipv6_phy` at `+0xb1`; another branch at `+0xc45` can bypass that
path. On the branch that reaches RX setup after BSS clearing, the archive's
known first-word stores leave bit 16 clear. `phy_bb_rx_cfg` passes `a2=1` and
the pointer to `chip6_sleep_params` into `set_rx_gain_testchip_50`; under those
conditions the static entry-gate inputs predict bit 16 clear and the nonzero
selector satisfied. The machine summary is
[`rx-iq-config-bit16-static-trace-20261202.json`](../evidence/offline/rx-iq-config-bit16-static-trace-20261202.json).

This is a pinned-archive **static prediction**, conditional on the BSS-cleared
startup branch being reached and on no ROM or non-archive code mutating the
word. It is not a runtime observation, does not prove that a prior RAWBURST
capture exercised the calibration path, and does not establish sample
provenance. The overall runtime disposition remains **INCONCLUSIVE**. Do not
invoke the callback directly; no firmware, RF, or hardware operation was part
of this audit.
