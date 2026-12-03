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
    # The five outer iterations are proven by the function's own local-frame
    # initialization, not by its incoming seventh stack argument. Let S be
    # the callee entry SP (the caller's SP just before call0). The 80-byte
    # frame makes local a1+76 == S-4; CALL0's first stack argument at S+0 is
    # therefore callee a1+80. GCC 10.3 Xtensa source defines this layout.
    _need_pattern(cal_body, r"16c:.*addi\s+a1,\s*a1,\s*-80",
                  "calibration 80-byte local frame allocation")
    _need_pattern(
        cal_body,
        r"1c6:.*movi\.n\s+a0,\s*1"
        r"[\s\S]{0,100}?1c8:.*movi\.n\s+a15,\s*5"
        r"[\s\S]{0,100}?1ca:.*movi\.n\s+a12,\s*0"
        r"\n\s*1cc:.*l32i\.n\s+a2,\s*a1,\s*52"
        r"\n\s*1ce:.*s32i\s+a12,\s*a1,\s*76"
        r"\n\s*1d1:.*movnez\s+a15,\s*a0,\s*a2"
        r"\n\s*1d4:.*s32i\.n\s+a15,\s*a1,\s*48"
        r"\n\s*1d6:.*l32i\.n\s+a4,\s*a1,\s*48"
        r"\n\s*1d8:.*l32i\s+a3,\s*a1,\s*76"
        r"\n\s*1db:.*blt\s+a3,\s*a4,\s*1e1",
        "ordered five-iteration local counter initialization and limit",
    )
    _need_pattern(
        cal_body,
        r"426:[^\n]*l32i[ \t]+a3,[ \t]*a1,[ \t]*76"
        r"\n[ \t]*429:[^\n]*l32i(?:\.n)?[ \t]+a6,[ \t]*a13,[ \t]*4"
        r"\n[ \t]*42b:[^\n]*addi\.n[ \t]+a4,[ \t]*a3,[ \t]*1"
        r"\n[ \t]*42d:[^\n]*extui[ \t]+a3,[ \t]*a4,[ \t]*0,[ \t]*8"
        r"\n[ \t]*430:[^\n]*s32i[ \t]+a3,[ \t]*a1,[ \t]*76"
        r"\n[ \t]*433:[^\n]*slli[ \t]+a6,[ \t]*a6,[ \t]*2"
        r"\n[ \t]*436:[^\n]*or[ \t]+a5,[ \t]*a5,[ \t]*a6"
        r"\n[ \t]*439:[^\n]*s32i\.n[ \t]+a5,[ \t]*a13,[ \t]*4"
        r"\n[ \t]*43b:[^\n]*j[ \t]+1d6",
        "ordered outer counter increment, store, and loop back-edge",
    )

    # Preserve the argument flow at each indirect boundary.  These checks are
    # intentionally structural: the callee inputs depend on RF calibration
    # values and live caller state, so matching the exact binary does not make
    # those runtime values known.
    for pattern, label in (
        (r"l32i(?:\.n)?\s+a9,\s*a1,\s*28", "RX-gain config pointer reload"),
        (r"l32i(?:\.n)?\s+a9,\s*a9,\s*0", "RX-gain config word load"),
        (r"l32i(?:\.n)?\s+a10,\s*a1,\s*32", "RX-gain first input reload"),
        (r"bbsi\s+a9,\s*16,\s*8bf", "RX-gain config bit-16 skip gate"),
        (r"beqz\.n\s+a10,\s*8bf", "RX-gain nonzero first-input gate"),
        (r"movi\.n\s+a2,\s*0", "calibration selector argument zero"),
        (r"movi\.n\s+a3,\s*8", "calibration count argument eight"),
        (r"l32i(?:\.n)?\s+a4,\s*a1,\s*68", "calibration fourth argument source"),
        (r"l32i(?:\.n)?\s+a5,\s*a1,\s*24", "calibration fifth argument source"),
        (r"l8ui\s+a6,\s*a1,\s*100", "calibration sixth argument source"),
        (r"l8ui\s+a7,\s*a1,\s*104", "calibration seventh argument source"),
        (r"l8ui\s+a11,\s*a1,\s*108", "calibration stack argument source"),
        (r"s32i\.n\s+a11,\s*a1,\s*0", "calibration stack argument store"),
        (r"movi\.n\s+a15,\s*5", "calibration default outer-loop limit"),
        (r"movnez\s+a15,\s*a0,\s*a2", "calibration nonzero-selector loop override"),
        (r"l32i(?:\.n)?\s+a4,\s*a1,\s*48", "calibration outer-loop limit reload"),
        (r"l32i(?:\.n)?\s+a3,\s*a1,\s*76", "calibration outer-loop counter reload"),
        (r"blt\s+a3,\s*a4,\s*1e1", "calibration outer-loop condition"),
        (r"movi\.n\s+a2,\s*13", "RF-calibration first argument constant"),
        (r"l32i(?:\.n)?\s+a3,\s*a1,\s*60", "RF-calibration second argument source"),
        (r"l32i(?:\.n)?\s+a4,\s*a1,\s*64", "RF-calibration third argument source"),
        (r"addi\s+a5,\s*a1,\s*18", "RF-calibration fourth argument pointer"),
        (r"l32i(?:\.n)?\s+a6,\s*a1,\s*56", "RF-calibration fifth argument source"),
        (r"mov\.n\s+a7,\s*a14", "RF-calibration sixth argument source"),
        (r"l32i\s+a0,\s*a0,\s*0x10c", "slot-67 function pointer load"),
        (r"addi\s+a6,\s*a1,\s*19", "slot-67 first stack pointer argument"),
        (r"s32i\.n\s+a6,\s*a1,\s*0", "slot-67 seventh argument store"),
        (r"s32i\.n\s+a15,\s*a1,\s*4", "slot-67 eighth argument store"),
        (r"s32i(?:\.n)?\s+a7,\s*a1,\s*8", "slot-67 ninth argument store"),
        (r"l32i(?:\.n)?\s+a2,\s*a1,\s*20", "slot-67 first register argument reload"),
        (r"l8ui\s+a3,\s*a1,\s*16", "slot-67 second register argument reload"),
        (r"l8ui\s+a4,\s*a1,\s*17", "slot-67 third register argument reload"),
        (r"l32i(?:\.n)?\s+a5,\s*a1,\s*36", "slot-67 fourth register argument reload"),
        (r"l32i(?:\.n)?\s+a6,\s*a1,\s*40", "slot-67 fifth register argument reload"),
        (r"addi\s+a7,\s*a1,\s*18", "slot-67 sixth register argument pointer"),
        (r"l8ui\s+a15,\s*a1,\s*84", "wrapper eighth incoming argument load"),
        (r"l8ui\s+a0,\s*a1,\s*88", "wrapper ninth incoming argument load"),
        (r"s32i\.n\s+a0,\s*a1,\s*56", "wrapper ninth argument preservation"),
        (r"movi\.n\s+a2,\s*2", "wrapper two-call loop bound"),
        (r"l32i(?:\.n)?\s+a2,\s*a1,\s*64", "callback first argument provenance"),
        (r"l32i(?:\.n)?\s+a3,\s*a1,\s*24", "callback second argument provenance"),
        (r"l32i(?:\.n)?\s+a4,\s*a1,\s*20", "callback third argument provenance"),
        (r"l8ui\s+a5,\s*a1,\s*17", "callback fourth argument initial value"),
        (r"l8ui\s+a6,\s*a1,\s*16", "callback fifth argument initial value"),
        (r"l32i(?:\.n)?\s+a8,\s*a1,\s*68", "callback fourth-argument comparison input"),
        (r"l32i(?:\.n)?\s+a8,\s*a1,\s*72", "callback fifth-argument comparison input"),
        (r"movnez\s+a6,\s*a9,\s*a6", "callback fifth-argument mismatch clamp"),
        (r"movnez\s+a5,\s*a9,\s*a5", "callback fourth-argument mismatch clamp"),
        (r"l32i(?:\.n)?\s+a8,\s*a1,\s*56", "callback stack argument reload"),
        (r"s32i\.n\s+a8,\s*a1,\s*0", "callback stack argument store"),
        (r"addi\s+a7,\s*a1,\s*18", "callback output pointer"),
        (r"l32i\s+a0,\s*a0,\s*72", "slot-18 callback pointer load"),
        (r"callx0\s+a0", "slot-18 indirect callback call"),
        (r"bnez\s+a3,\s*1f7d", "wrapper two-call loop back-edge"),
    ):
        if label.startswith(("RX-gain", "calibration selector", "calibration count",
                             "calibration fourth", "calibration fifth",
                             "calibration sixth", "calibration seventh",
                             "calibration stack")):
            body = gain_body
        elif label.startswith(("calibration default", "calibration nonzero",
                               "calibration outer")):
            body = cal_body
        elif label.startswith("RF-calibration"):
            body = cal_body
        elif label.startswith("slot-67"):
            body = rfcal_body
        else:
            body = cover_body
        _need_pattern(
            body, pattern, label,
        )
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x319,
                           "ram_rfcal_rxiq") is not None,
          "argument-trace RF-calibration call relocation is missing")
    _need_pattern(
        gain_body,
        r"8a8:.*movi\.n\s+a2,\s*0\n\s*8aa:.*movi\.n\s+a3,\s*8"
        r"\n\s*8ac:.*l32i\s+a4,\s*a1,\s*68"
        r"\n\s*8af:.*l32i\.n\s+a5,\s*a1,\s*24"
        r"\n\s*8b1:.*l8ui\s+a6,\s*a1,\s*100"
        r"\n\s*8b4:.*l8ui\s+a7,\s*a1,\s*104"
        r"\n\s*8b7:.*l8ui\s+a11,\s*a1,\s*108"
        r"\n\s*8ba:.*s32i\.n\s+a11,\s*a1,\s*0"
        r"\n\s*8bc:.*call0\s+8c0",
        "ordered RX-gain calibration call argument setup",
    )
    _need_pattern(
        cal_body,
        r"30b:.*movi\.n\s+a2,\s*13\n\s*30d:.*l32i\.n\s+a3,\s*a1,\s*60"
        r"\n\s*30f:.*l32i(?:\.n)?\s+a4,\s*a1,\s*64"
        r"\n\s*312:.*addi\s+a5,\s*a1,\s*18"
        r"\n\s*315:.*l32i(?:\.n)?\s+a6,\s*a1,\s*56"
        r"\n\s*317:.*mov\.n\s+a7,\s*a14"
        r"\n\s*319:.*l32r\s+a0,\s*15c"
        r"[\s\S]{0,300}?31c:.*callx0\s+a0",
        "ordered RAM RF-calibration call argument setup",
    )
    _need_pattern(
        rfcal_body,
        r"220f:.*l32i\s+a0,\s*a0,\s*0x10c"
        r"\n\s*2212:.*mov\.n\s+a15,\s*a6"
        r"\n\s*2214:.*callx0\s+a0",
        "ordered slot-67 wrapper call setup",
    )
    _need_pattern(
        cover_body,
        r"1ff0:.*l32i\s+a0,\s*a0,\s*72"
        r"\n\s*1ff3:.*addi\s+a7,\s*a1,\s*18"
        r"\n\s*1ff6:.*callx0\s+a0",
        "ordered slot-18 callback call setup",
    )
    # set_rx_gain_testchip_50 passes a literal zero selector to the callee.
    # This selects five outer profile iterations; each has a four-call inner
    # loop.  The earlier v1 receipt counted only one outer iteration.
    outer_iterations = 5
    inner_calls = 4
    slot67_calls_per_rfcal = 1
    slot18_calls_per_wrapper = 2
    predicted_rfcal_calls = outer_iterations * inner_calls
    predicted_callback_calls = (
        predicted_rfcal_calls * slot67_calls_per_rfcal * slot18_calls_per_wrapper
    )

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
    _need_pattern(
        bb_cfg_body,
        r"2a18:.*movi\.n\s+a2,\s*1"
        r"\n\s*2a1a:.*l32r\s+a3,\s*2694"
        r"[\s\S]{0,1500}?2a3a:.*call0\s+2a3c",
        "ordered baseband RX-gain call with nonzero a2 and BSS config pointer",
    )
    # The helper's frame saves its incoming a2/a3 before the later entry gates.
    # At the callsite, phy_bb_rx_cfg sets a2=1 and loads a3 from the BSS pointer
    # literal; the prologue stores those values at [a1+32] and [a1+28].
    # set_rx_gain_testchip_50 then reloads the pointer for the config-bit tests
    # and reloads its saved a2 as the nonzero-gate input.
    _need_pattern(
        gain_body,
        r"6d2:[^\n]*addi[ \t]+a1,[ \t]*a1,[ \t]*-96"
        r"[\s\S]{0,100}?6d7:[^\n]*s32i\.n[ \t]+a2,[ \t]*a1,[ \t]*32"
        r"\n[ \t]*6d9:[^\n]*s32i\.n[ \t]+a3,[ \t]*a1,[ \t]*28"
        r"[\s\S]{0,2000}?6f8:[^\n]*l32i\.n[ \t]+a10,[ \t]*a3,[ \t]*0"
        r"\n[ \t]*6fa:[^\n]*s32i\.n[ \t]+a3,[ \t]*a1,[ \t]*28"
        r"\n[ \t]*6fc:[^\n]*extui[ \t]+a10,[ \t]*a10,[ \t]*16,[ \t]*1"
        r"\n[ \t]*6ff:[^\n]*bnez[ \t]+a10,[ \t]*922",
        "ordered helper argument saves and early config-bit-16 gate",
    )
    _need_pattern(
        gain_body,
        r"89d:[^\n]*l32i\.n[ \t]+a9,[ \t]*a1,[ \t]*28"
        r"\n[ \t]*89f:[^\n]*l32i\.n[ \t]+a9,[ \t]*a9,[ \t]*0"
        r"\n[ \t]*8a1:[^\n]*l32i\.n[ \t]+a10,[ \t]*a1,[ \t]*32"
        r"\n[ \t]*8a3:[^\n]*bbsi[ \t]+a9,[ \t]*16,[ \t]*8bf"
        r"[\s\S]{0,100}?8a6:[^\n]*beqz\.n[ \t]+a10,[ \t]*8bf",
        "ordered late config-bit-16 and saved-a2 entry gates",
    )
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x2694, ".bss") is not None,
          "RX-gain config pointer literal is not relocated to BSS")
    _need_pattern(disassembly_text, r"(?m)^\s*2694:\s*10\s+00\s+00\s+00",
                  "RX-gain config pointer BSS offset literal")
    _need_pattern(symbol_text,
                  r"00000010\s+g\s+O\s+\.bss\s+00000094\s+chip6_sleep_params",
                  "RX-gain config pointer BSS symbol")
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x3042,
                           "phy_bb_rx_cfg") is not None,
          "baseband initialization lacks its baseband configuration call")
    _need_pattern(
        bb_init_body,
        r"3035:.*l8ui\s+a9,\s*a12,\s*0"
        r"\n\s*3038:.*beqz\.n\s+a9,\s*3042"
        r"[\s\S]{0,500}?303f:.*callx0\s+a0"
        r"[\s\S]{0,100}?3042:.*call0\s+3044",
        "both baseband-init channel branches converge on RX configuration",
    )
    _need(_find_relocation(relocations, "phy_chip_v6.o", 0x3038,
                           ".irom0.text+0x00003042") is not None,
          "baseband-init conditional branch no longer targets the RX-config call")

    direct_call = re.search(r"\bram_rxiq_get_mis\s*\(", rx_source_text)
    _need(direct_call is None,
          "RX application source contains a direct callback invocation")

    return {
        "result": "INCONCLUSIVE",
        "historical_20261201_static_audit_result": (
            "PASS for the narrower static call-path checks; the later exact "
            "argument-resolution requirement remains inconclusive"
        ),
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
            "set_rx_gain_cal_iq_entry": "set_rx_gain_testchip_50 calls it only when the config word's bit 16 is clear and the helper's own a2 input is nonzero",
            "static_loop_counts": {
                "set_rx_gain_cal_iq_outer_iterations_when_called_from_testchip50": outer_iterations,
                "set_rx_gain_cal_iq_calls_ram_rfcal_rxiq_per_outer_iteration": inner_calls,
                "set_rx_gain_cal_iq_calls_ram_rfcal_rxiq_if_entry_gate_passes": predicted_rfcal_calls,
                "ram_rfcal_rxiq_calls_slot_67_per_invocation": slot67_calls_per_rfcal,
                "ram_rxiq_cover_mg_mp_calls_slot_18_per_invocation": slot18_calls_per_wrapper,
                "slot_18_calls_if_entire_conditional_path_runs": predicted_callback_calls,
                "superseded_20261201_estimate": (
                    "8 callback calls counted one outer calibration iteration; "
                    "the exact setter call passes a2=0, selecting five iterations"
                ),
            },
            "normal_path_reachability": "INCONCLUSIVE",
        },
        "call_argument_trace": {
            "result": "INCONCLUSIVE",
            "static_register_and_stack_mapping": "PASS",
            "exact_runtime_argument_values": "INCONCLUSIVE",
            "entry_gate_values": "INCONCLUSIVE",
            "firmware_call_recommendation": "PROHIBITED",
            "dynamic_entry_gates": [
                "phy_bb_rx_cfg calls set_rx_gain_testchip_50 with a2=1, so the helper a2-nonzero gate is statically satisfied on this call path",
                "the helper a3 pointer targets chip6_sleep_params at .bss+0x10; its runtime first-word bit 16 is not established by the static archive",
                "ordinary startup reachability remains conditional on the SDK RF-calibration branch"
            ],
            "ordinary_init_entry_trace": {
                "chip_v6_initialize_bb_to_phy_bb_rx_cfg": {
                    "call_site": "phy_chip_v6.o+0x3042",
                    "branch_convergence": "PASS; both outcomes of the preceding channel check reach the phy_bb_rx_cfg call",
                    "reachability_within_chip_v6_initialize_bb": "PASS"
                },
                "phy_bb_rx_cfg_to_set_rx_gain_testchip_50": {
                    "call_site": "phy_chip_v6.o+0x2a3a",
                    "register_arguments": {
                        "a2": "1 (literal)",
                        "a3": "pointer to chip6_sleep_params at .bss+0x10"
                    },
                    "helper_a2_nonzero_gate": "PASS",
                    "config_word_first_word_bit16": "INCONCLUSIVE",
                    "helper_config_bit16_clear_gate": "INCONCLUSIVE",
                    "combined_helper_entry_gate": "INCONCLUSIVE"
                },
                "set_rx_gain_testchip_50_entry_arguments": {
                    "function_frame_bytes": 96,
                    "entry_a2_saved_to": "[callee a1+32] at +0x6d7",
                    "entry_a3_saved_to": "[callee a1+28] at +0x6d9",
                    "entry_a2_reload_for_nonzero_gate": "[callee a1+32] to a10 at +0x8a1",
                    "entry_a3_reload_for_config_gate": "[callee a1+28] to a9 at +0x89d",
                    "config_bit16_checks": [
                        "extract and branch-to-skip at +0x6fc/+0x6ff",
                        "bit-test and branch-to-skip at +0x8a3"
                    ],
                    "a2_nonzero_gate": "PASS; phy_bb_rx_cfg supplies literal a2=1",
                    "config_bit16_clear_gates": "INCONCLUSIVE; chip6_sleep_params first-word value is runtime state"
                }
            },
            "outer_loop_counter_trace": {
                "function_frame_bytes": 80,
                "local_counter_slot": "callee a1+76 == callee entry SP-4",
                "caller_stack_argument_7_slot": "callee a1+80 == callee entry SP+0 == caller pre-call a1+0",
                "slots_are_distinct": True,
                "local_counter_initial_value": 0,
                "local_counter_initialization": "a12=0 stored to [a1+76] at set_rx_gain_cal_iq+0x1ce before the first load at +0x1d8",
                "limit_when_setter_passes_a2_zero": 5,
                "iterations_if_entry_gate_passes": outer_iterations,
                "result": "PASS"
            },
            "set_rx_gain_testchip_50_to_set_rx_gain_cal_iq": {
                "call_site": "phy_chip_v6.o+0x8bc",
                "register_arguments": {
                    "a2": "0 (literal)",
                    "a3": "8 (literal)",
                    "a4": "set_rx_gain_testchip_50 entry a6",
                    "a5": "set_rx_gain_testchip_50 entry a5",
                    "a6": "u8(set_rx_gain_testchip_50 entry stack argument 8)",
                    "a7": "u8(set_rx_gain_testchip_50 entry stack argument 9)",
                    "stack_argument_7": "u8(set_rx_gain_testchip_50 entry stack argument 10)"
                }
            },
            "set_rx_gain_cal_iq_to_ram_rfcal_rxiq": {
                "call_site": "phy_chip_v6.o+0x31c",
                "register_arguments": {
                    "a2": "13 (literal)",
                    "a3": "8 (literal from set_rx_gain_testchip_50)",
                    "a4": "outer-iteration calibration value (dynamic)",
                    "a5": "pointer to local two-byte result buffer",
                    "a6": "set_rx_gain_cal_iq entry a6",
                    "a7": "set_rx_gain_cal_iq entry a7"
                },
                "calls_per_outer_iteration": inner_calls,
                "outer_iterations_when_entered_from_testchip50": outer_iterations,
                "calls_if_entry_gate_passes": predicted_rfcal_calls
            },
            "ram_rfcal_rxiq_to_slot_67_wrapper": {
                "call_site": "phy_chip_v6_cal.o+0x2214",
                "register_arguments": {
                    "a2": "ram_rfcal_rxiq entry a2 (13 in this call path)",
                    "a3": "u8(local calibration result byte 0; dynamic)",
                    "a4": "u8(local calibration result byte 1; dynamic)",
                    "a5": "calibration table result stored at frame offset 36 (dynamic)",
                    "a6": "calibration table result stored at frame offset 40 (dynamic)",
                    "a7": "pointer to local result buffer at frame offset 18"
                },
                "stack_arguments": {
                    "7": "pointer to local byte at frame offset 19",
                    "8": "ram_rfcal_rxiq entry a6",
                    "9": "ram_rfcal_rxiq entry a7"
                },
                "calls_per_ram_rfcal_rxiq_invocation": slot67_calls_per_rfcal
            },
            "slot_67_wrapper_to_slot_18_callback": {
                "call_site": "phy_chip_v6_cal.o+0x1ff6",
                "callback_a2_minus_two_register": (
                    "11 (static arithmetic from callback a2=13; meaning unknown)"
                ),
                "register_arguments": {
                    "a2": "wrapper entry a2 (13 in this call path)",
                    "a3": "wrapper entry a3 (dynamic calibration byte)",
                    "a4": "wrapper entry a4 (dynamic calibration byte)",
                    "a5": "local byte 17 if it equals wrapper entry a6; otherwise 1",
                    "a6": "local byte 16 if it equals wrapper entry a5; otherwise 1",
                    "a7": "pointer to local two-byte callback result buffer at frame offset 18"
                },
                "stack_argument_7": "u8(wrapper entry stack argument 9)",
                "calls_per_wrapper_invocation": slot18_calls_per_wrapper,
                "calls_if_static_loop_and_dynamic_entry_conditions_hold": predicted_callback_calls
            },
            "unresolved": [
                "runtime value of chip6_sleep_params[0] and whether its bit 16 is clear at phy_bb_rx_cfg entry",
                "runtime values of the remaining RX calibration inputs",
                "runtime calibration table outputs feeding callback a3/a4/a5/a6",
                "semantic types, units and valid ranges of the callback inputs",
                "whether ordinary startup takes this conditional SDK path",
                "whether the callback contributes to RAWBURST capture data"
            ],
            "rawburst_data_provenance": "NOT-ESTABLISHED"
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
        "schema": "sdr8266-ram-rxiq-get-mis-abi-audit/3",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "INCONCLUSIVE",
        "historical_20261201_static_audit_result": (
            "PASS for the narrower static call-path checks; the later exact "
            "argument-resolution requirement remains inconclusive"
        ),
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
            "The exact archive passes static symbol, table, call-chain, register/stack "
            "source-mapping and loop-shape checks. It proves that chip_v6_initialize_bb "
            "reaches phy_bb_rx_cfg on both local branch outcomes, that this call passes "
            "a2=1 to set_rx_gain_testchip_50, and that set_rx_gain_cal_iq initializes "
            "its five-iteration counter locally. The config word at chip6_sleep_params "
            ".bss+0x10 and its bit-16 gate remain INCONCLUSIVE, as do broader startup "
            "reachability and runtime calibration values. Do not call the callback from "
            "application firmware. This audit does not establish that the callback ran "
            "during RAWBURST capture or supplies RAWBURST data."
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
