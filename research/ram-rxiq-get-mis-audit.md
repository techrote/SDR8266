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
