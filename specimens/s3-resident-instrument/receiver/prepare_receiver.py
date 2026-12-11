#!/usr/bin/env python3
"""Prepare a separate exact-pin safe-RX checkout; never build, flash or run it.

The original r6 patch, aperture linker guards and admission thresholds are
unchanged. All new active-capture work is behind a default-OFF CMake option.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ESP_SDR = "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
ESP_DSP = "a53a0756833c045311ea1d79a2badf495cdfde4c"
ESP_IDF = "b774170ff46c393eeb5e495ea37936038d3f4f4f"

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Exact source insertion mismatch: {old[:100]!r}")
    return text.replace(old, new, 1)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare(firmware, manifest):
    here = Path(__file__).resolve().parent
    repo = here.parents[2]
    patch = repo / "specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-hybrid-r6.patch"
    if git(firmware, "rev-parse", "HEAD") != ESP_SDR:
        raise RuntimeError("Unexpected ESP-SDR source; no adaptation applied")
    if git(firmware, "status", "--porcelain", "--untracked-files=all"):
        raise RuntimeError("Receiver checkout must be clean; preserve prior work separately")
    guards = [firmware / "main/targets/esp32s3/sram_guard.ld",
              firmware / "main/targets/esp32s3/linker.lf"]
    before = {str(p.relative_to(firmware)): sha(p) for p in guards}
    subprocess.run(["git", "-C", str(firmware), "apply", "--check", str(patch)], check=True)
    subprocess.run(["git", "-C", str(firmware), "apply", str(patch)], check=True)
    ring_path = firmware / "main/common/ring_capture.c"
    ring = ring_path.read_text()
    ring = replace_once(ring, '#include "ring_capture.h"', '#include "ring_capture.h"\n#if defined(SRI_RX_COOPERATIVE)\n#include "sri_rx_cooperative.h"\n#endif')
    ring = replace_once(ring,
        "bool ring_capture_iqs_telemetry_prepare(void) {\n    telemetry_prepare_result = RING_IQS_PREPARE_OK;",
        "bool ring_capture_iqs_telemetry_prepare(void) {\n    telemetry_prepare_result = RING_IQS_PREPARE_OK;\n"
        "#if defined(SRI_RX_COOPERATIVE)\n    if (!sri_rx_prepare()) {\n"
        "        telemetry_prepare_result = RING_IQS_PREPARE_INTERNAL_RESERVE;\n        return false;\n    }\n#endif")
    ring = replace_once(ring, "    bool pushed = false;\n#if defined(S3_IQS_SPOOL)",
        "#if defined(SRI_RX_COOPERATIVE)\n    if (iqs.bits == 8u)\n"
        "        sri_rx_offer(iqs.frame_index, (const int8_t *)(iqs.out + sizeof(h)), h.samples, h.flags);\n"
        "#endif\n    bool pushed = false;\n#if defined(S3_IQS_SPOOL)")
    ring = replace_once(ring, "    const bool dual = (spec || iq) && ring_capture_dual_active();",
        "#if defined(SRI_RX_COOPERATIVE)\n"
        "    if (!sri_rx_begin(iq && cfg->iq_telemetry)) {\n        if (iq) fir_free();\n"
        "        fail(r, RING_FAIL_ARG, 9);\n        return;\n    }\n#endif\n"
        "    const bool dual = (spec || iq) && ring_capture_dual_active();")
    ring = replace_once(ring, "            if (written >= THRESHOLD) continue;\n            /* Start a slice",
        "            if (written >= THRESHOLD) continue;\n"
        "#if defined(SRI_RX_COOPERATIVE)\n            if (iq && cfg->iq_telemetry && sri_rx_pending()) {\n"
        "                uint32_t resident_pairs = sri_rx_budget_cycles() / cpp + 256u;\n"
        "                uint32_t resident_limit = prepared || !need_next ? THRESHOLD + LATE_LIMIT / 2\n"
        "                    : THRESHOLD - prep_pairs - LATE_LIMIT;\n"
        "                if (written + resident_pairs < resident_limit) sri_rx_service();\n"
        "                /* Refresh the hardware position after every added slice. */\n"
        "                write_index = REG_READ(DUMP_WRITE_INDEX_REG) & RING_MASK;\n"
        "                written = (write_index - expected) & RING_MASK;\n"
        "                if (written >= THRESHOLD) continue;\n            }\n#endif\n"
        "            /* Start a slice")
    ring = replace_once(ring, "    portCLEAR_INTERRUPT_MASK_FROM_ISR(irq);\n\n    /* Drain",
        "    portCLEAR_INTERRUPT_MASK_FROM_ISR(irq);\n#if defined(SRI_RX_COOPERATIVE)\n"
        "    sri_rx_finish(r->status, r->elapsed_us);\n#endif\n\n    /* Drain")
    ring_path.write_text(ring)
    receiver_path = firmware / "main/targets/esp32s3/receiver.c"
    receiver = receiver_path.read_text()
    receiver = replace_once(receiver, '#include "ring_capture.h"', '#include "ring_capture.h"\n#if defined(SRI_RX_COOPERATIVE)\n#include "sri_rx_cooperative.h"\n#include <stdlib.h>\n#endif')
    receiver = replace_once(receiver, '    if (!strcmp(line, "SAFEINFO?")) {',
        '#if defined(SRI_RX_COOPERATIVE)\n    if (!strcmp(line, "SRIRESULT?")) {\n'
        '        if (rx_wifi_initialized || rx_wifi_started || rx_ready) { reply("ERR radio_on\\n"); return; }\n'
        '        char *result = heap_caps_malloc(1536, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);\n'
        '        if (!result) { reply("ERR result_memory\\n"); return; }\n'
        '        size_t bytes = sri_rx_result(result, 1536);\n'
        '        if (bytes) reply(result); else reply("ERR result_capacity\\n");\n'
        '        free(result); return;\n    }\n#endif\n'
        '    if (!strcmp(line, "SAFEINFO?")) {')
    receiver = replace_once(receiver, "static bool spool_capture_id_valid;",
        "static bool spool_capture_id_valid;\nstatic uint32_t spool_capture_frequency_mhz;")
    receiver = replace_once(receiver, "    esp_fill_random(spool_capture_id, sizeof(spool_capture_id));",
        "    spool_capture_frequency_mhz = frequency_mhz;\n    esp_fill_random(spool_capture_id, sizeof(spool_capture_id));")
    receiver = replace_once(receiver, "    spool_put_u32(header + 64, frequency_mhz);",
        "    spool_put_u32(header + 64, spool_capture_frequency_mhz);")
    receiver_path.write_text(receiver)
    cmake_path = firmware / "main/CMakeLists.txt"
    cmake = cmake_path.read_text()
    cmake = replace_once(cmake, "idf_component_register(SRCS", '''option(SRI_RX_COOPERATIVE "Compile bounded resident IQ8 moments; local RF approval remains separate" OFF)
if(SRI_RX_COOPERATIVE)
    if(NOT IDF_TARGET STREQUAL "esp32s3" OR NOT S3_IQS_TELEMETRY)
        message(FATAL_ERROR "SRI_RX_COOPERATIVE requires the exact S3 safe-RX telemetry candidate")
    endif()
    list(APPEND sources "common/sri_cooperative.c" "common/sri_rx_cooperative.c")
    list(APPEND probes SRI_RX_COOPERATIVE)
endif()

idf_component_register(SRCS''')
    cmake_path.write_text(cmake)
    copied = []
    for name in ["sri_types.h", "sri_atomic.h", "sri_cooperative.h", "sri_cooperative.c"]:
        dst = firmware / "main/common" / name
        shutil.copyfile(here.parent / "common" / name, dst)
        copied.append(dst)
    for name in ["sri_rx_cooperative.h", "sri_rx_cooperative.c"]:
        dst = firmware / "main/common" / name
        shutil.copyfile(here / name, dst)
        copied.append(dst)
    after = {str(p.relative_to(firmware)): sha(p) for p in guards}
    if before != after:
        raise RuntimeError("Aperture/linker protection changed")
    for token in ["TXQ_MIN_INTERNAL_FREE_AFTER_WIFI", "TXQ_MIN_INTERNAL_LARGEST_AFTER_WIFI"]:
        if token not in ring:
            raise RuntimeError("Original post-Wi-Fi gate disappeared")
    changed = [firmware / p for p in git(firmware, "diff", "--name-only").splitlines()] + copied
    record = dict(schema="sri-safe-rx-preparation/1", disposition="DRAFT_HOLD_COMPILE_ONLY",
        esp_sdr_commit=ESP_SDR, esp_dsp_commit=ESP_DSP, esp_idf_commit=ESP_IDF,
        idf_compatibility_deviation_from_upstream="25fe69f946311abdaf9ad56591f25fedbc20ac98",
        mission_commit=git(repo,"rev-parse","HEAD"), original_patch_sha256=sha(patch),
        default_gate="OFF", raw_export="preserved", hardware_operation="NOT_RUN",
        linker_guard_sha256=after, files_sha256={str(p.relative_to(firmware)):sha(p) for p in changed})
    manifest.write_text(json.dumps(record, indent=2)+"\n")
    print(json.dumps({"prepared":str(firmware),"manifest":str(manifest),"gate":"OFF","hardware":"NOT_RUN"}))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--firmware",type=Path,required=True)
    ap.add_argument("--manifest",type=Path,required=True)
    a=ap.parse_args();prepare(a.firmware.resolve(),a.manifest.resolve())

if __name__ == "__main__":
    main()
