# `ram_rxiq_get_mis` local SDK audit

**Date:** 2026-11-29  
**Claim class:** local SDK binary inspection  
**Hardware accessed:** no

## Source identity

The RX specimen pins Arduino ESP8266 core `3.1.2` (`framework-arduinoespressif8266@3.30102.0`) and PlatformIO Espressif8266 platform `4.2.1`. Its `platformio.ini` does not select an SDK variant. In the pinned core's `tools/platformio-build.py`, the first `NONOSDK_VERSIONS` entry is `SDK22x_190703` / `NONOSDK22x_190703`, and that entry is the default. The inspected archive is therefore:

`framework-arduinoespressif8266/tools/sdk/lib/NONOSDK22x_190703/libphy.a`

SHA-256: `6320879d112258c817c0e9825b9c19a15b8f4711448feb89b4d8fd29e48780e5`.

## Symbol evidence

Using the pinned `xtensa-lx106-elf-nm` and `xtensa-lx106-elf-objdump` tools:

- `phy_chip_v6_cal.o` defines `ram_rxiq_get_mis` at object offset `0x1d54`, size `0x1ca` bytes.
- `phy_chip_v6.o` has an undefined reference to the symbol. Its object data contains an `R_XTENSA_32` relocation to the symbol; this is a pointer-table relocation, not a direct call instruction in that object.
- The function body loads words at offsets `0x380`, `0x384`, `0x388` and `0x38c` from a literal base value of `0x60000200`, corresponding to the four candidate addresses `0x60000580..0x6000058c`.
- The first register argument (`a2`) is reduced by two and used as an arithmetic right-shift count for those words. The sixth register argument (`a7`) is saved and used as a pointer for two one-byte stores. The body also uses the other register arguments and 64-bit multiply/divide helpers.

This is a computation over hardware state, not a documented four-word accessor. The exact source-level prototype, meanings and units of the inputs and output bytes, caller, initialization requirements, and valid call window remain unknown. The inspected `libphy.a` does not identify a supported public API for calling it.

## Disposition

Do not call the routine from firmware using a guessed prototype. RX 0.1.11's four zero-valued direct MMIO snapshots only establish what those reads returned during the paired capture; they do not establish the routine's computed output or refute the external second-order-statistics interpretation.

The next useful static step is to resolve the PHY function-table slot and its ROM/runtime caller for this exact SDK before designing a wrapper. Only after the ABI and required receiver state are established should a bounded on-device read be considered. No additional physical test or RF operation was performed for this audit.

## Reproduction

From a PlatformIO-installed ESP8266 core, run the core-pinned `xtensa-lx106-elf-nm.exe -A -S` against the archive and inspect `ram_rxiq_get_mis`; then run `xtensa-lx106-elf-objdump.exe -dr` on the same archive and inspect the member `phy_chip_v6_cal.o`. Confirm the SDK variant from the pinned core's `tools/platformio-build.py` default and the specimen's `platformio.ini` before treating the disassembly as applicable.

The machine-readable summary is [`evidence/offline/rx-iq-get-mis-sdk-audit.json`](../evidence/offline/rx-iq-get-mis-sdk-audit.json).
