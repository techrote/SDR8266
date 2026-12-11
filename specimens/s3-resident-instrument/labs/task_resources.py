#!/usr/bin/env python3
"""Plan bounded task allocations from actual compiled ABI sizes.

Input is compiled-types.json from the target receipt. This calculator does not
measure a heap peak or assert that a board admits the requested allocation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def power_two(value: int) -> bool:
    return value > 0 and value & (value - 1) == 0


def plan(types: dict, *, slots: int = 16, pairs: int = 256, internal_slots: int = 8,
         event: int = 16384, summary: int = 8192, raw: int = 16384,
         stacks: tuple[int, int, int] = (4096, 8192, 4096), rate: int = 125000,
         residual_free: int = 16384, residual_largest: int = 4096) -> dict:
    need(types.get("elf_class_bits") == 32 and types.get("elf_machine") == 94,
         "Require actual ELF32 Xtensa compiled-type evidence")

    def size(name: str, required: bool = True) -> int | None:
        item = types.get("types", {}).get(name, {})
        value = item.get("bytes")
        if item.get("status") != "CONSISTENT" or type(value) is not int or value <= 0:
            need(not required, "Missing or inconsistent compiled type: " + name)
            return None
        return value

    iq_bytes = size("sri_iq8")
    slot_bytes = size("sri_sample_slot")
    stack_element = size("StackType_t")
    need(iq_bytes == 2, "Source representation changed; update allocation model")
    need(power_two(slots) and slots <= 256 and 0 < pairs <= 512 and 0 <= internal_slots <= slots,
         "Invalid bounded sample pool")
    for capacity in (event, summary, raw):
        need(capacity == 0 or 128 <= capacity <= 1 << 20 and power_two(capacity), "Invalid export lane")
    need(len(stacks) == 3 and all(2048 <= n <= 65536 and n % stack_element == 0 for n in stacks),
         "Invalid task stacks")
    need(rate > 0 and residual_free >= 0 and residual_largest >= 0, "Invalid workload/admission settings")
    control = slots * slot_bytes + slots * 8 + pairs * iq_bytes
    pool = slots * pairs * iq_bytes
    transport = event + summary + raw
    rows = []
    for concurrent in (False, True):
        stack_bytes = sum(stacks) if concurrent else 0
        for memory in ("sram", "psram", "hybrid"):
            if memory == "sram":
                internal_pool, external_pool = pool, 0
                internal_lanes, external_lanes = transport, 0
            elif memory == "psram":
                internal_pool, external_pool = 0, pool
                internal_lanes, external_lanes = 0, transport
            else:
                internal_pool = internal_slots * pairs * iq_bytes
                external_pool = pool - internal_pool
                internal_lanes, external_lanes = summary, event + raw
            hot = control + internal_pool + internal_lanes + stack_bytes
            cold = external_pool + external_lanes
            rows.append({
                "mode": "concurrent" if concurrent else "sequential", "memory": memory,
                "internal_request_bytes": hot, "psram_request_bytes": cold,
                "pool_control_and_discard_internal_bytes": control,
                "sample_pool_internal_bytes": internal_pool, "sample_pool_psram_bytes": external_pool,
                "export_internal_bytes": internal_lanes, "export_psram_bytes": external_lanes,
                "worker_stack_internal_bytes": stack_bytes,
                "request_plus_residual_internal_free_bytes": hot + residual_free,
                "allocation_calls": 3 + slots + sum(n > 0 for n in (event, summary, raw)) + (3 if concurrent else 0),
                "physical_psram_gate_bytes": 0 if memory == "sram" else 2 * 1024 * 1024,
            })
    owner = {name: size(name, required=name in ("sri_tasks_context", "sri_tasks_report"))
             for name in ("run_state", "sri_tasks_context", "sri_tasks_report", "StaticTask_t", "StaticEventGroup_t")}
    return {
        "schema": "sri-task-allocation-plan/1", "classification": "COMPILED_ABI_DECLARED_ALLOCATION_MODEL",
        "source_commit": types.get("source_commit"), "source_tree": types.get("source_tree"),
        "elf_sha256": types.get("elf_sha256"), "compiled_owner_sizes": owner,
        "declared_settings": {
            "pool_slots": slots, "block_pairs": pairs, "internal_slots": internal_slots,
            "event_capacity": event, "summary_capacity": summary, "raw_capacity": raw,
            "worker_stack_bytes": list(stacks), "workload_rate_hz": rate,
            "minimum_internal_free": residual_free, "minimum_largest_internal": residual_largest,
        },
        "pool_complex_sample_capacity": slots * pairs,
        "nominal_full_pool_duration_us": slots * pairs * 1000000 / rate,
        "profiles": rows,
        "interpretation": [
            "Settings are declared inputs, not silently inferred from firmware; compare them with the source-bound application configuration.",
            "The same sample-pool capacity is used in all three memory layouts. Hybrid placement alone does not increase buffering duration.",
            "Context embeds static task/event controls; never add those sizes again to context or enclosing run_state.",
            "Task context/report and graph owner state are outside these adapter allocation requests; enclosing run_state contains them in the ordinary application.",
            "Graph hot/cold workspaces, ESP-DSP initialization, USB driver objects, allocator headers/alignment, fragmentation and scheduler system tasks are excluded.",
            "Residual free/largest-block admission remains a runtime gate; requested bytes plus reserve are not a measured memory peak or admission proof.",
            "Sequential mode executes on the caller's task. Its existing stack is excluded; only concurrent mode allocates these three worker stacks.",
            "Full-pool duration is nominal capacity/rate, not a deadline, burst-tolerance measurement or physical acquisition result.",
        ],
        "target_execution": "NOT_RUN_BY_THIS_TOOL", "physical_memory_peak": "NOT_MEASURED",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiled_types", type=Path)
    parser.add_argument("--expected-source", required=True)
    parser.add_argument("--slots", type=int, default=16)
    parser.add_argument("--pairs", type=int, default=256)
    parser.add_argument("--internal-slots", type=int, default=8)
    parser.add_argument("--event", type=int, default=16384)
    parser.add_argument("--summary", type=int, default=8192)
    parser.add_argument("--raw", type=int, default=16384)
    parser.add_argument("--stacks", type=int, nargs=3, default=(4096, 8192, 4096))
    parser.add_argument("--rate", type=int, default=125000)
    parser.add_argument("--residual-free", type=int, default=16384)
    parser.add_argument("--residual-largest", type=int, default=4096)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    encoded = args.compiled_types.read_bytes()
    types = json.loads(encoded)
    need(types.get("source_commit") == args.expected_source, "Compiled source does not match expected source")
    report = plan(types, slots=args.slots, pairs=args.pairs, internal_slots=args.internal_slots,
                  event=args.event, summary=args.summary, raw=args.raw, stacks=tuple(args.stacks),
                  rate=args.rate, residual_free=args.residual_free, residual_largest=args.residual_largest)
    report["input_types_sha256"] = hashlib.sha256(encoded).hexdigest()
    report["calculator_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
