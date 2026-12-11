#!/usr/bin/env python3
"""Reconcile exact, explicitly reviewed Xtensa artifacts with the allocation model.

This deliberately binds each accepted application recipe to an exact source/tree.
It measures ELF sections and ABI sizes; dynamic payload requests are arithmetic,
not observed hardware heap peaks or proof that an allocation will be admitted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct

from task_resources import plan

SOURCE = "8216a5c1d771fc68346f3503a2026cbde978558a"
TREE = "313e064046dcd96af6470e1eaac45a90c998c4d0"
MODEL_SOURCES = {
    "specimens/s3-resident-instrument/main/app_main.c": "69d75a10645f08198daf34f16ea68f02595b3749b62928dd0ab080849d4a05ca",
    "specimens/s3-resident-instrument/common/sri_graph.c": "15c6691379e1ff6d23e5771b187e71e8899c849e515760dd5339888422ad45be",
    "specimens/s3-resident-instrument/common/sri_dsp.c": "e6f3e03ef17e4a41463b1405268a5210e618e1b5aacb4f62d6a8c1f83341e75a",
    "specimens/s3-resident-instrument/common/sri_multistage.c": "9669415dc4f344fe9d3c3f08fd7f2dec220392434bcc273ee16392cbcc75b32a",
    "specimens/s3-resident-instrument/idf/sri_tasks.c": "58fa628f457bb316ba6b1e4a7ea7c011e71ca2301eab5ff7ffed9c25b8bee34f",
}
REVIEWED_CHECKPOINTS = {
    SOURCE: {
        "tree": TREE,
        "sources": MODEL_SOURCES,
        "review": "Original allocation recipe; actual target ABI and artifact checks required.",
    },
    "fabc8e62be26bc70327b16d9f9aebda055e0608e": {
        "tree": "bfaef9c9601027c0b8c2c3c756c116ac2450d915",
        "sources": {
            **MODEL_SOURCES,
            "specimens/s3-resident-instrument/common/sri_dsp.c": "81341291ed0183ff9896efb495dab4fa87a169839aadd2620921fe02d0f6142a",
        },
        "review": "Reviewed 8216-to-fabc application recipe: only DSP float bit representation changed from memcpy to a C union; no allocation, workspace, state-layout or graph-default change. Target sizes and every artifact remain independently checked.",
    },
    "062123a97105ba2ab1595f95bd68c6a6e115a0b9": {
        "tree": "3ef5ab0e647795ab92b6659d0c4d61e219a48ff7",
        "sources": {
            **MODEL_SOURCES,
            "specimens/s3-resident-instrument/common/sri_dsp.c": "81341291ed0183ff9896efb495dab4fa87a169839aadd2620921fe02d0f6142a",
        },
        "review": "Reviewed exact fabc-to-062123 diff: native test scheduling/diagnostics, malformed host-record decoding, workflows and documentation only. All target application, graph, DSP, task and allocation source files are unchanged. No arbitrary future-source waiver is accepted; target sizes and every artifact remain independently checked.",
    },
}
PROFILES = ("raw-reference", "spectral-fast", "spectral-hires", "channel", "multichannel", "event", "hybrid", "diagnostic")
CONFIGURATIONS = {
    *(profile + "-sram-esp-dsp-lookup-log10" for profile in PROFILES),
    "diagnostic-sram-portable-analytic-log10", "diagnostic-sram-portable-lookup-log10",
    "event-hybrid-esp-dsp-lookup-log10", "event-psram-esp-dsp-lookup-log10",
    "hybrid-hybrid-esp-dsp-lookup-log10", "hybrid-psram-esp-dsp-lookup-log10",
    "spectral-fast-sram-esp-dsp-lookup-threshold", "spectral-hires-sram-portable-lookup-log10",
}


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def elf_sections(data: bytes) -> dict[str, int]:
    need(data[:6] == b"\x7fELF\x01\x01" and int.from_bytes(data[18:20], "little") == 94, "Require ELF32 little-endian Xtensa")
    offset = struct.unpack_from("<I", data, 32)[0]
    size, count, names_index = struct.unpack_from("<HHH", data, 46)
    need(size == 40 and 0 < names_index < count and offset + count * size <= len(data), "ELF section table bounds")
    entries = [struct.unpack_from("<10I", data, offset + i * size) for i in range(count)]
    names = entries[names_index]
    strings = data[names[4]:names[4] + names[5]]
    result = {}
    for row in entries[1:]:
        end = strings.find(b"\0", row[0])
        need(0 <= row[0] < end, "ELF section name bounds")
        result[strings[row[0]:end].decode("ascii")] = row[5]
    return result


def aligned(n: int) -> int:
    return (n + 15) & ~15


def graph_requests(profile: str, backend: str, sizes: dict[str, int]) -> tuple[int, int, int]:
    # Reviewed defaults and allocation function are guarded by MODEL_SOURCES.
    n = {"spectral-hires": 1024, "hybrid": 256, "diagnostic": 512}.get(profile, 128)
    hot = 16
    if profile in ("spectral-fast", "spectral-hires", "hybrid", "diagnostic"):
        hot += aligned((19 if backend == "esp-dsp" else 23) * n)
    if profile in ("channel", "multichannel"):
        channels = 1 if profile == "channel" else 3
        kernel = 1216 if channels == 1 else 1984
        hot += aligned(channels * sizes["sri_multistage"]) + aligned(channels * sizes["sri_graph_channel_output"])
        hot += channels * (aligned(kernel) + aligned(20 + 64 * 4))
    cold = aligned((256 + 2048 * 2) * 2) if profile in ("event", "hybrid", "diagnostic") else 16
    return hot, cold, n


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", choices=tuple(REVIEWED_CHECKPOINTS), default=SOURCE,
                        help="Exact reviewed source; a new source requires an explicit allocation review.")
    args = parser.parse_args()
    source = args.source
    recipe = REVIEWED_CHECKPOINTS[source]
    tree = recipe["tree"]
    model_sources = recipe["sources"]
    paths = sorted(p for root in args.artifacts for p in root.rglob("receipt.json"))
    need(len(paths) == 16, "Require both complete reviewed batches: exactly sixteen ordinary target receipts")
    need({p.parent.name for p in paths} == CONFIGURATIONS,
         "Require all sixteen distinct reviewed target configurations")
    rows = []
    receipts = []
    verified_files = 0
    for path in paths:
        directory = path.parent
        receipt = json.loads(path.read_bytes())
        need(directory.name == "-".join(receipt[k] for k in ("profile", "memory", "backend", "generator", "power_backend")),
             "Receipt configuration and directory disagree")
        need(receipt["source_commit"] == source and receipt["source_tree"] == tree, "Source checkpoint mismatch")
        need(all(receipt["sources"].get(k) == v for k, v in model_sources.items()), "Reviewed application recipe changed")
        for name, expected in receipt["files"].items():
            data = (directory / name).read_bytes()
            need(len(data) == expected["bytes"] and sha(data) == expected["sha256"], "Artifact identity differs: " + str(directory / name))
            verified_files += 1
        elf = (directory / "s3_resident_instrument.elf").read_bytes()
        sections = elf_sections(elf)
        need(all(sections.get(k) == v for k, v in receipt["section_bytes"].items()), "Independent ELF section sizes disagree")
        encoded_types = (directory / "compiled-types.json").read_bytes()
        types = json.loads(encoded_types)
        need(types["source_commit"] == source and types["source_tree"] == tree and types["elf_sha256"] == sha(elf),
             "Compiled type evidence source/ELF differs")
        need(all(x["status"] == "CONSISTENT" for x in types["types"].values()), "Inconsistent target type declarations")
        sizes = {k: v["bytes"] for k, v in types["types"].items()}
        need(sizes["run_state"] == 15136 and sizes["sri_graph"] == 8064 and sizes["sri_sample_slot"] == 48,
             "Reviewed target owner or slot layout differs")
        actual_plan = json.loads((directory / "task-resources.json").read_bytes())
        expected_plan = plan(types)
        need(all(actual_plan[k] == value for k, value in expected_plan.items()), "Target allocation plan differs from independent recomputation")
        need(actual_plan["input_types_sha256"] == sha(encoded_types), "Task plan compiled-types identity differs")
        commands = json.loads((directory / "compile_commands.json").read_bytes())
        entry = next(x for x in commands if x["file"].endswith("/main/app_main.c"))
        command = entry.get("command", " ".join(entry.get("arguments", [])))
        definitions = dict(re.findall(r"-D(SRI_\w+)=(\d+)(?:\s|$)", command))
        need(definitions["SRI_SOURCE_DIRTY"] == "0" and definitions["SRI_SAMPLE_RATE"] == "125000" and
             definitions["SRI_DURATION_MS"] == "2000" and
             int(definitions["SRI_PROFILE_ID"]) == PROFILES.index(receipt["profile"]) and
             int(definitions["SRI_MEMORY_ID"]) == ("sram", "psram", "hybrid").index(receipt["memory"]) and
             int(definitions["SRI_USE_LOOKUP"]) == ("analytic", "lookup").index(receipt["generator"]) and
             int(definitions["SRI_POWER_ID"]) == ("log10", "threshold").index(receipt["power_backend"]),
             "Actual compiled application configuration differs")
        sdk = (directory / "sdkconfig").read_text()
        need("CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192\n" in sdk and "CONFIG_FREERTOS_HZ=1000\n" in sdk,
             "Reviewed caller stack/tick configuration differs")
        need(("CONFIG_SPIRAM=y\n" in sdk) == (receipt["memory"] != "sram"), "Memory profile and SDK PSRAM choice disagree")
        if receipt["memory"] != "sram":
            need("CONFIG_SPIRAM_MODE_QUAD=y\n" in sdk and "CONFIG_SPIRAM_SPEED=40\n" in sdk,
                 "Reviewed quad-PSRAM SDK configuration differs")
        hot, cold, n = graph_requests(receipt["profile"], receipt["backend"], sizes)
        selected_esp_dsp = definitions["SRI_USE_ESP_DSP"] == "1"
        need(selected_esp_dsp == receipt["esp_dsp_selected"], "Selected ESP-DSP compile guard differs")
        # The backend request string remains esp-dsp for nonspectral images, but
        # CMake turns off SRI_USE_ESP_DSP there. Charge only the actual init guard.
        library_payload = {128: 224, 256: 480, 512: 960, 1024: 1984}[n] if selected_esp_dsp else 0
        static = {
            "dram_data_bss_noinit_bytes": sum(sections.get(k, 0) for k in (".dram0.data", ".dram0.bss", ".noinit")),
            "iram_vectors_text_data_bss_bytes": sum(sections.get(k, 0) for k in (".iram0.vectors", ".iram0.text", ".iram0.data", ".iram0.bss")),
            "flash_text_rodata_appdesc_bytes": sum(sections.get(k, 0) for k in (".flash.text", ".flash.rodata", ".flash.appdesc")),
        }
        artifact = {"configuration": directory.name, "receipt_sha256": sha(path.read_bytes()),
                    "elf_sha256": sha(elf), "image_sha256": receipt["files"]["s3_resident_instrument.bin"]["sha256"],
                    "image_bytes": receipt["files"]["s3_resident_instrument.bin"]["bytes"],
                    "sdkconfig_sha256": receipt["files"]["sdkconfig"]["sha256"],
                    "types_sha256": sha(encoded_types), "task_plan_sha256": sha((directory / "task-resources.json").read_bytes()),
                    "files_rehashed": len(receipt["files"]), "independent_ELF_section_check": True,
                    "compiled_sizes": sizes, "actual_application_definitions": definitions, "static_sections": static}
        receipts.append(artifact)
        for task in actual_plan["profiles"]:
            if task["memory"] != receipt["memory"]:
                continue
            cold_internal = cold if receipt["memory"] == "sram" else 0
            row = {"configuration": directory.name, "profile": receipt["profile"], "memory": receipt["memory"],
                   "backend": receipt["backend"], "esp_dsp_selected": selected_esp_dsp,
                   "generator": receipt["generator"], "power_backend": receipt["power_backend"],
                   "mode": task["mode"], "owner_internal_bytes": sizes["run_state"],
                   "task_internal_bytes": task["internal_request_bytes"], "task_psram_bytes": task["psram_request_bytes"],
                   "graph_hot_internal_bytes": hot, "graph_cold_internal_bytes": cold_internal,
                   "graph_cold_psram_bytes": cold - cold_internal,
                   "explicit_internal_payload_bytes": sizes["run_state"] + task["internal_request_bytes"] + hot + cold_internal,
                   "explicit_psram_payload_bytes": task["psram_request_bytes"] + cold - cold_internal,
                   "separate_esp_dsp_library_heap_payload_bytes": library_payload,
                   "library_allocation_domain": "MEASURE_WITH_RUNTIME_HEAP_DELTAS" if library_payload else "NOT_APPLICABLE_TO_THIS_SERVICE_STAGE",
                   "residual_internal_free_gate_bytes": 16384, "residual_largest_internal_gate_bytes": 4096,
                   **static}
            rows.append(row)
    report = {"schema": "sri-compiled-application-memory/1", "classification": "COMPILED_ARTIFACTS_PLUS_DECLARED_ALLOCATION_MODEL",
              "source_commit": source, "source_tree": tree, "receipts_checked": len(receipts), "declared_files_rehashed": verified_files,
              "auditor_sha256": sha(Path(__file__).read_bytes()), "reviewed_recipe_source_hashes": model_sources,
              "source_review": recipe["review"],
              "rows": rows, "receipts": receipts,
              "pool_duration_us_by_nominal_rate": {str(rate): 4096 * 1000000 / rate for rate in (32000, 64000, 125000, 250000, 500000)},
              "default_raw_frame": {"sample_pairs": 256, "payload_bytes": 512, "header_bytes": 64, "framed_bytes": 576,
                  "data_only_bytes_per_nominal_125ksps_second": 281250, "raw_lane_bytes": 16384,
                  "whole_frames_without_service": 28, "sample_pairs_in_whole_frames": 7168,
                  "nominal_us_in_whole_frames_at_125ksps": 57344},
              "exclusions": ["allocator overhead, alignment loss and fragmentation", "USB driver/rings and SDK system tasks",
                  "existing 8192-byte main task stack", "diagnostic pre-service benchmark allocations and its 2048-point library initialization",
                  "library heap payload domain until measured", "all hardware heap peaks and processing timing"],
              "notes": ["run_state contains task context/report/controls, graph and generator; count it exactly once.",
                  "Hybrid sample slots are eight internal and eight external in a fixed round-robin pool, not an overflow-only spill tier.",
                  "All layouts have the same 4096-pair pool; placement alone does not increase capacity.",
                  "The 1020-byte threshold table is linked flash rodata, not a dynamic workspace allocation.",
                  "Static dummy/alias/alignment sections are not added as independent application heap allocations.",
                  "Declared payload plus remaining-free gates is not a measured memory peak or admission guarantee."],
              "physical_memory_peak": "NOT_MEASURED", "target_execution": "NOT_RUN_BY_THIS_AUDIT"}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / ("compiled-memory-" + source[:4] + ".json")).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    with (args.output / ("compiled-memory-" + source[:4] + ".csv")).open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)
    print(json.dumps({"status": "PASS", "receipts": len(receipts), "files_rehashed": verified_files,
                      "allocation_rows": len(rows), "source_commit": source}), flush=True)


if __name__ == "__main__":
    main()
