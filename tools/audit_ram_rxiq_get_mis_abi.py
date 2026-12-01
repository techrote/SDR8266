#!/usr/bin/env python3
"""Audit the pinned ESP8266 PHY callback ABI from local SDK disassembly.

This tool hashes an installed, read-only SDK archive and checks selected
symbols, relocations and call-site instruction patterns using the pinned
Xtensa objdump. It does not extract, execute or emulate PHY firmware, and it
does not access hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ARCHIVE_SHA256 = "6320879D112258C817C0E9825B9C19A15B8F4711448FEB89B4D8FD29E48780E5"
EXPECTED_VARIANT = "NONOSDK22x_190703"
EXPECTED_SYMBOLS = {
    ("phy_chip_v6_cal.o", "ram_rxiq_get_mis"): (0x1D54, 0x1CA),
    ("phy_chip_v6_cal.o", "ram_rxiq_cover_mg_mp"): (0x1F30, 0x1A4),
    ("phy_chip_v6_cal.o", "ram_rfcal_rxiq"): (0x20D8, 0x207),
    ("phy_chip_v6.o", "set_rx_gain_cal_iq"): (0x168, 0x352),
    ("phy_chip_v6.o", "set_rx_gain_testchip_50"): (0x6D0, 0x33D),
    ("phy_chip_v6.o", "phy_bb_rx_cfg"): (0x269C, 0x406),
    ("phy_chip_v6.o", "chip_v6_initialize_bb"): (0x2F70, 0x148),
    ("phy_chip_v6.o", "register_chipv6_phy"): (0x3B5C, 0x47F),
}

_MEMBER_RE = re.compile(r"^([^\s:]+\.o):\s+file format elf32-xtensa-le\s*$")
_SYMBOL_RE = re.compile(
    r"^([0-9a-fA-F]{8})\s+g\s+F\s+(\S+)\s+([0-9a-fA-F]{8})\s+(\S+)\s*$"
)
_RELOCATION_RE = re.compile(
    r"^\s*([0-9a-fA-F]{8})\s+(R_XTENSA_\S+)\s+(.+?)\s*$"
)
_FUNCTION_RE = re.compile(r"^\s*([0-9a-fA-F]{8})\s+<([^>]+)>:\s*$")


class AuditError(ValueError):
    """Raised when a pinned static audit check fails."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def parse_symbol_table(text: str) -> dict[tuple[str, str], tuple[int, int, str]]:
    """Parse defined global function symbols from ``objdump -t`` output."""
    member: str | None = None
    symbols: dict[tuple[str, str], tuple[int, int, str]] = {}
    for line in text.splitlines():
        member_match = _MEMBER_RE.match(line.strip())
        if member_match:
            member = member_match.group(1)
            continue
        match = _SYMBOL_RE.match(line.strip())
        if member is None or not match:
            continue
        address, section, size, name = match.groups()
        symbols[(member, name)] = (int(address, 16), int(size, 16), section)
    return symbols


def parse_relocations(text: str) -> dict[str, list[tuple[int, str, str]]]:
    """Group ``objdump -r`` relocation rows by archive member."""
    member: str | None = None
    relocations: dict[str, list[tuple[int, str, str]]] = {}
    for line in text.splitlines():
        member_match = _MEMBER_RE.match(line.strip())
        if member_match:
            member = member_match.group(1)
            relocations.setdefault(member, [])
            continue
        match = _RELOCATION_RE.match(line)
        if member is None or not match:
            continue
        address, kind, target = match.groups()
        relocations[member].append((int(address, 16), kind, target.strip()))
    return relocations


def parse_disassembly(text: str) -> dict[tuple[str, str], tuple[int, str]]:
    """Map each disassembled symbol to its member, address and body text."""
    member: str | None = None
    current_name: str | None = None
    current_address = 0
    current_lines: list[str] = []
    functions: dict[tuple[str, str], tuple[int, str]] = {}

    def save() -> None:
        if member is not None and current_name is not None:
            functions[(member, current_name)] = (
                current_address, "\n".join(current_lines)
            )

    for line in text.splitlines():
        member_match = _MEMBER_RE.match(line.strip())
        if member_match:
            save()
            member = member_match.group(1)
            current_name = None
            current_lines = []
            continue
        function_match = _FUNCTION_RE.match(line)
        if function_match:
            save()
            current_address = int(function_match.group(1), 16)
            current_name = function_match.group(2)
            current_lines = [line]
            continue
        if current_name is not None:
            current_lines.append(line)
    save()
    return functions


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def _need_pattern(body: str, pattern: str, label: str) -> None:
    _need(re.search(pattern, body, re.IGNORECASE | re.MULTILINE) is not None,
          f"{label}: expected disassembly pattern was not found")


def _find_relocation(
    relocations: dict[str, list[tuple[int, str, str]]], member: str,
    address: int, target: str,
) -> tuple[int, str, str] | None:
    for row in relocations.get(member, []):
        if row[0] == address and target in row[2]:
            return row
    return None


def evaluate_disassembly(
    symbol_text: str,
    relocation_text: str,
    disassembly_text: str,
    rx_source_text: str,
) -> dict[str, Any]:
    """Check the static callback/caller shape without running target code."""
    symbols = parse_symbol_table(symbol_text)
    relocations = parse_relocations(relocation_text)
    functions = parse_disassembly(disassembly_text)

    for key, expected in EXPECTED_SYMBOLS.items():
        actual = symbols.get(key)
        _need(actual is not None, f"missing defined symbol {key[0]}:{key[1]}")
        _need(actual[:2] == expected,
              f"{key[0]}:{key[1]} offset/size changed: {actual[:2]!r}")

    callback = functions.get(("phy_chip_v6_cal.o", "ram_rxiq_get_mis"))
    cover = functions.get(("phy_chip_v6_cal.o", "ram_rxiq_cover_mg_mp"))
    rfcal = functions.get(("phy_chip_v6_cal.o", "ram_rfcal_rxiq"))
    cal = functions.get(("phy_chip_v6.o", "set_rx_gain_cal_iq"))
    gain = functions.get(("phy_chip_v6.o", "set_rx_gain_testchip_50"))
    bb_cfg = functions.get(("phy_chip_v6.o", "phy_bb_rx_cfg"))
    bb_init = functions.get(("phy_chip_v6.o", "chip_v6_initialize_bb"))
    register = functions.get(("phy_chip_v6.o", "register_chipv6_phy"))
    _need(all((callback, cover, rfcal, cal, gain, bb_cfg, bb_init, register)),
          "one or more required disassembled function bodies are missing")
    callback_body = callback[1]
    cover_body = cover[1]
    rfcal_body = rfcal[1]
    cal_body = cal[1]
    gain_body = gain[1]
    bb_cfg_body = bb_cfg[1]
    bb_init_body = bb_init[1]
    register_body = register[1]

    for pattern, label in (
        (r"addi\s+a8,\s*a2,\s*-2", "callback shift argument"),
        (r"l32i\s+a9,\s*a13,\s*0x380", "callback MMIO read 0x60000580"),
        (r"l32i\s+a0,\s*a13,\s*0x384", "callback MMIO read 0x60000584"),
        (r"l32i\s+a6,\s*a13,\s*0x388", "callback MMIO read 0x60000588"),
        (r"l32i\s+a10,\s*a13,\s*0x38c", "callback MMIO read 0x6000058c"),
        (r"s8i\s+a2,\s*a3,\s*0", "callback first output-byte store"),
        (r"s8i\s+a0,\s*a12,\s*1", "callback second output-byte store"),
        (r"l8ui\s+a5,\s*a1,\s*96", "callback seventh stack argument"),
        (r"beqz\.n\s+a5,\s*1f0f", "callback diagnostic-print argument gate"),
        (r"R_XTENSA_ASM_EXPAND\s+__muldi3", "callback multiword multiply"),
        (r"R_XTENSA_ASM_EXPAND\s+__divdi3", "callback multiword divide"),
        (r"R_XTENSA_ASM_EXPAND\s+os_printf_plus", "callback diagnostic print"),
        (r"callx0\s+a0", "callback diagnostic-print call"),
    ):
        _need_pattern(callback_body, pattern, label)
    _need(_find_relocation(relocations, "phy_chip_v6_cal.o", 0x1F09,
                           "os_printf_plus") is not None,
          "callback diagnostic call relocation is missing")

    for pattern, label in (
        (r"l32i\s+a0,\s*a0,\s*72", "wrapper slot-18 function pointer load"),
        (r"addi\s+a7,\s*a1,\s*18", "wrapper two-byte output buffer"),
        (r"l8ui\s+a0,\s*a1,\s*18", "wrapper first output-byte read"),
        (r"l8ui\s+a0,\s*a1,\s*19", "wrapper second output-byte read"),
        (r"bgei\s+a2,\s*5", "wrapper first signed threshold check"),
        (r"blti\s+a2,\s*5", "wrapper second signed threshold check"),
    ):
        _need_pattern(cover_body, pattern, label)
    _need_pattern(cover_body, r"movi\.n\s+a2,\s*2|movi\s+a2,\s*2",
                  "wrapper two-iteration setup")
    _need_pattern(cover_body, r"s32i\s+a2,\s*a1,\s*76",
                  "wrapper two-iteration count stored to stack")
    _need_pattern(cover_body, r"l32i\s+a3,\s*a1,\s*76",
                  "wrapper iteration counter reload")
    _need_pattern(cover_body, r"addi\.n\s+a3,\s*a3,\s*-1",
                  "wrapper iteration counter decrement")
    _need_pattern(cover_body, r"bnez\s+a3,\s*1f7d",
                  "wrapper two-iteration loop back-edge")
    _need_pattern(cover_body, r"callx0\s+a0", "wrapper indirect slot-18 call")

    _need_pattern(cal_body, r"movi\.n\s+a12,\s*0",
                  "calibration four-iteration counter initialization")
    _need_pattern(cal_body, r"addi\.n\s+a12,\s*a12,\s*1",
                  "calibration iteration counter increment")
    _need_pattern(cal_body, r"beqi\s+a12,\s*4,\s*3a2",
                  "calibration four-iteration loop exit")
    _need_pattern(cal_body, r"j\s+30b",
                  "calibration loop back-edge")

    _need_pattern(register_body, r"l32r\s+a13,\s*3a7c",
                  "registration callback pointer literal load")
    _need_pattern(register_body, r"s32i\s+a13,\s*a2,\s*72",
                  "registration write to table slot 18")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x3A7C,
                           "ram_rxiq_get_mis") is not None,
          "PHY registration literal lacks the callback relocation")

    _need_pattern(rfcal_body, r"l32i\s+a0,\s*a0,\s*0x10c",
                  "RF calibration slot-67 pointer load")
    _need_pattern(rfcal_body, r"callx0\s+a0", "RF calibration indirect call")
    _need_pattern(cover_body, r"l32i\s+a0,\s*a0,\s*72",
                  "slot-67 wrapper invokes slot 18")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x15C,
                           "ram_rfcal_rxiq") is not None,
          "set_rx_gain_cal_iq lacks its RF calibration target")
    _need_pattern(cal_body, r"R_XTENSA_ASM_EXPAND\s+ram_rfcal_rxiq",
                  "calibration branch to RAM RF calibration")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x8BC,
                           "set_rx_gain_cal_iq") is not None,
          "RX gain calibration call relocation is missing")
    _need_pattern(gain_body, r"bbsi\s+a9,\s*16,\s*8bf",
                  "RX gain calibration config-bit gate")
    _need_pattern(gain_body, r"beqz\.n\s+a10,\s*8bf|beqz\s+a10,\s*8bf",
                  "RX gain calibration zero-argument gate")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x2A3A,
                           "set_rx_gain_testchip_50") is not None,
          "PHY RX configuration lacks its RX-gain calibration call")
    _need_pattern(bb_cfg_body, r"call0\s+2a3c",
                  "baseband configuration calls the gated RX-gain helper")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x3042,
                           "phy_bb_rx_cfg") is not None,
          "baseband initialization lacks its baseband configuration call")
    _need_pattern(bb_init_body, r"call0\s+3044",
                  "baseband initialization calls RX configuration")

    direct_call = re.search(r"\bram_rxiq_get_mis\s*\(", rx_source_text)
    _need(direct_call is None,
          "RX application source contains a direct callback invocation")

    return {
        "static_disassembly_checks": "PASS",
        "rx_application_direct_callback_check": "PASS",
        "symbols": {
            f"{member}:{name}": {
                "object_offset": f"0x{symbols[(member, name)][0]:X}",
                "size_bytes": symbols[(member, name)][1],
            }
            for member, name in EXPECTED_SYMBOLS
        },
        "callback_abi_shape": {
            "register_arguments_observed": ["a2", "a3", "a4", "a5", "a6", "a7"],
            "stack_arguments_observed": 1,
            "a2_behavior": "subtracts 2, then supplies an arithmetic-right-shift count",
            "a3_to_a6_behavior": "participate in an XOR-selected arithmetic path; source meanings unknown",
            "a7_behavior": "pointer to two one-byte outputs",
            "seventh_argument_behavior": "gates a diagnostic print path",
            "scalar_return": False,
            "mmio_reads": ["0x60000580", "0x60000584", "0x60000588", "0x6000058c"],
            "output_semantics": "INCONCLUSIVE",
        },
        "call_path": {
            "table_slot_18_install": "PASS",
            "ram_rfcal_rxiq_slot_67_call": "PASS",
            "slot_67_call_gate": (
                "inherited from the conditional RX-gain calibration caller; "
                "the call itself is unconditional inside ram_rfcal_rxiq"
            ),
            "ram_rxiq_cover_mg_mp_slot_18_call": "PASS",
            "wrapper_output_handling": "two signed-byte threshold checks against 5",
            "baseband_initialization_to_gated_rx_calibration_path": "PASS",
            "set_rx_gain_cal_iq_entry": "called by RX-gain helper only when config bit 16 is clear and its first argument is nonzero",
            "static_loop_counts": {
                "set_rx_gain_cal_iq_calls_ram_rfcal_rxiq": 4,
                "ram_rxiq_cover_mg_mp_calls_slot_18_per_invocation": 2,
                "slot_18_calls_if_entire_conditional_path_runs": 8,
            },
            "normal_path_reachability": "INCONCLUSIVE",
        },
        "unresolved": [
            "source-level prototype and input types",
            "meanings, units and valid ranges of a2 through a6",
            "the output-byte encoding and intended statistical meaning",
            "the valid observation window and whether four MMIO reads are a coherent snapshot",
            "callback side effects beyond the observed output stores and conditional diagnostic print",
            "whether ordinary application startup reaches the conditional SDK calibration path",
        ],
        "limitations": [
            "The audit checks a pinned archive's static disassembly only.",
            "It does not invoke, execute or emulate the callback.",
            "It does not establish that the SDK path ran on any device.",
            "The application check detects a named direct call in the RX source; it is not a complete linked-image call-graph proof.",
        ],
    }


def _run_objdump(objdump: Path, *args: str) -> str:
    completed = subprocess.run(
        [str(objdump), *args], check=True, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return completed.stdout


def _framework_root_from_archive(archive: Path) -> Path | None:
    resolved = archive.resolve()
    for parent in resolved.parents:
        if parent.name == "framework-arduinoespressif8266":
            return parent
    return None


def audit_archive(archive: Path, objdump: Path, *, rx_source: Path | None = None) -> dict[str, Any]:
    """Audit an installed archive and return a machine-readable receipt."""
    archive = archive.resolve()
    objdump = objdump.resolve()
    _need(archive.is_file(), "SDK archive does not exist")
    archive_digest = sha256_file(archive)
    _need(archive_digest == EXPECTED_ARCHIVE_SHA256,
          "SDK archive SHA-256 mismatch; refusing to interpret another PHY build")
    _need(archive.parent.name == EXPECTED_VARIANT,
          f"archive directory must be exactly {EXPECTED_VARIANT}")
    _need(objdump.is_file(), "Xtensa objdump executable does not exist")
    _need(objdump.name.lower().startswith("xtensa-lx106-elf-objdump"),
          "objdump must be the explicit Xtensa LX106 objdump executable")

    rx_source = (rx_source or ROOT / "specimens" / "rx" / "src" / "main.cpp").resolve()
    _need(rx_source.is_file(), "RX application source file does not exist")

    symbol_text = _run_objdump(objdump, "-t", str(archive))
    relocation_text = _run_objdump(objdump, "-r", str(archive))
    disassembly_text = _run_objdump(objdump, "-dr", str(archive))
    static = evaluate_disassembly(
        symbol_text, relocation_text, disassembly_text,
        rx_source.read_text(encoding="utf-8"),
    )

    version_output = subprocess.run(
        [str(objdump), "--version"], check=True, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    ).stdout.splitlines()
    framework_root = _framework_root_from_archive(archive)
    sdk_selector = "NOT-INSPECTED"
    rf_cal_use_flash: int | None = None
    core_source_hash: str | None = None
    if framework_root is not None:
        build_script = framework_root / "tools" / "platformio-build.py"
        core_phy = framework_root / "cores" / "esp8266" / "core_esp8266_phy.cpp"
        if build_script.is_file():
            build_text = build_script.read_text(encoding="utf-8", errors="replace")
            if ("(\"SDK22x_190703\", \"NONOSDK22x_190703\")" in build_text and
                    "nonosdk_version = NONOSDK_VERSIONS[0]" in build_text):
                sdk_selector = "PASS"
            else:
                sdk_selector = "MISMATCH"
                raise AuditError("installed core does not default to the pinned SDK variant")
        if core_phy.is_file():
            core_text = core_phy.read_text(encoding="utf-8", errors="replace")
            core_source_hash = hashlib.sha256(core_phy.read_bytes()).hexdigest().upper()
            match = re.search(r"/\*\s*\[114\]\s*=\*/\s*(\d+)", core_text)
            if match:
                rf_cal_use_flash = int(match.group(1))

    return {
        "schema": "sdr8266-ram-rxiq-get-mis-abi-audit/1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "PASS",
        "claim_class": "LOCAL-SDK-STATIC-DISASSEMBLY",
        "sdk_archive": {
            "variant": EXPECTED_VARIANT,
            "relative_path": "tools/sdk/lib/NONOSDK22x_190703/libphy.a",
            "sha256": archive_digest,
            "size_bytes": archive.stat().st_size,
            "core_default_variant_check": sdk_selector,
        },
        "objdump": {
            "executable_name": objdump.name,
            "version_first_line": version_output[0] if version_output else "UNKNOWN",
            "sha256": sha256_file(objdump),
        },
        "source_inputs": {
            "rx_application": "specimens/rx/src/main.cpp",
            "rx_application_sha256": hashlib.sha256(rx_source.read_bytes()).hexdigest().upper(),
            "core_phy_source_sha256": core_source_hash,
            "rf_cal_use_flash_default_from_core_source": rf_cal_use_flash,
        },
        **static,
        "hardware_accessed": False,
        "callback_invoked": False,
        "interpretation": (
            "Static binary inspection establishes the pinned table and call-site shape only. "
            "It does not establish callback semantics or ordinary-path execution."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True,
                        help="exact local NONOSDK22x_190703/libphy.a")
    parser.add_argument("--objdump", type=Path, required=True,
                        help="explicit xtensa-lx106-elf-objdump executable")
    parser.add_argument("--rx-source", type=Path,
                        help="RX application source (defaults to repository specimen)")
    parser.add_argument("--output", type=Path,
                        help="optional JSON receipt path; stdout is always rendered")
    args = parser.parse_args(argv)
    try:
        receipt = audit_archive(args.archive, args.objdump, rx_source=args.rx_source)
    except (OSError, subprocess.CalledProcessError, AuditError) as exc:
        print(f"audit failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8", newline="\n")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
