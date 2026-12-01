"""Independent parsing of the TX 0.1.22 bounded toneburst edge trace."""

from __future__ import annotations

from typing import Any


TRACE_PREFIX = "TX_BURST_TIMING "
EXPECTED_GATE_STATES = (True, False, True, False, True, False, True, False)
EXPECTED_EDGE_OFFSETS_US = (0, 10_000, 20_000, 30_000,
                            40_000, 50_000, 60_000, 70_000)


def parse_toneburst_timing_line(line: str) -> dict[str, Any]:
    """Recompute schedule lateness and validate one firmware trace line.

    A complete trace only validates CPU-side gate-register readback timing.
    It does not measure an RF edge, carrier, sample clock, or output power.
    Incomplete traces remain parseable so ESTOP and timeout outcomes are kept.
    """
    if not isinstance(line, str) or not line.startswith(TRACE_PREFIX):
        raise ValueError("not a TX_BURST_TIMING trace line")
    fields: dict[str, str] = {}
    for token in line[len(TRACE_PREFIX):].split():
        if "=" not in token:
            raise ValueError("malformed TX_BURST_TIMING field")
        key, value = token.split("=", 1)
        if key in fields:
            raise ValueError(f"duplicate TX_BURST_TIMING field {key}")
        fields[key] = value

    required = {
        "clock", "radio_off", "trace_complete", "edge_count", "expected_count",
        "overflow", "max_lateness_us", "edges_us",
    }
    if set(fields) != required:
        raise ValueError("TX_BURST_TIMING fields do not match the pinned schema")
    if fields["clock"] != "micros_gate_readback":
        raise ValueError("unsupported TX_BURST_TIMING clock label")

    def bit(name: str) -> bool:
        if fields[name] not in ("0", "1"):
            raise ValueError(f"TX_BURST_TIMING {name} must be 0 or 1")
        return fields[name] == "1"

    try:
        edge_count = int(fields["edge_count"], 10)
        expected_count = int(fields["expected_count"], 10)
        reported_lateness = int(fields["max_lateness_us"], 10)
    except ValueError as exc:
        raise ValueError("TX_BURST_TIMING count/lateness fields must be decimal") from exc
    if expected_count != len(EXPECTED_GATE_STATES):
        raise ValueError("TX_BURST_TIMING expected edge count differs from fixed profile")
    if not 0 <= edge_count <= expected_count:
        raise ValueError("TX_BURST_TIMING edge count is outside the fixed buffer")
    if reported_lateness < 0:
        raise ValueError("TX_BURST_TIMING maximum lateness cannot be negative")

    overflow = bit("overflow")
    complete_flag = bit("trace_complete")
    radio_off = bit("radio_off")
    edges: list[dict[str, int | bool]] = []
    encoded_edges = fields["edges_us"]
    if encoded_edges == "none":
        if edge_count != 0:
            raise ValueError("TX_BURST_TIMING edge count does not match empty trace")
    else:
        for item in encoded_edges.split(","):
            pieces = item.split(":")
            if len(pieces) != 2 or pieces[0] not in ("0", "1"):
                raise ValueError("TX_BURST_TIMING edge must use gate:offset syntax")
            try:
                offset = int(pieces[1], 10)
            except ValueError as exc:
                raise ValueError("TX_BURST_TIMING edge offset must be decimal") from exc
            if offset < 0:
                raise ValueError("TX_BURST_TIMING edge offset cannot be negative")
            edges.append({"gate_on": pieces[0] == "1", "actual_offset_us": offset})
    if len(edges) != edge_count:
        raise ValueError("TX_BURST_TIMING edge count does not match edge list")

    schedule_errors: list[int] = []
    previous_offset = -1
    for index, edge in enumerate(edges):
        offset = int(edge["actual_offset_us"])
        if offset < previous_offset:
            raise ValueError("TX_BURST_TIMING edge offsets are not monotonic")
        previous_offset = offset
        if bool(edge["gate_on"]) != EXPECTED_GATE_STATES[index]:
            raise ValueError("TX_BURST_TIMING edge gate sequence differs from fixed profile")
        schedule_errors.append(offset - EXPECTED_EDGE_OFFSETS_US[index])

    computed_lateness = max((max(0, error) for error in schedule_errors), default=0)
    if reported_lateness != computed_lateness:
        raise ValueError("TX_BURST_TIMING reported maximum lateness is inconsistent")
    computed_complete = edge_count == expected_count and not overflow
    if complete_flag != computed_complete:
        raise ValueError("TX_BURST_TIMING complete flag is inconsistent")

    return {
        "schema": "sdr8266-tx-burst-timing-trace/1",
        "trace_integrity": "PASS",
        "trace_completion": "COMPLETE" if computed_complete else "INCOMPLETE",
        "radio_off_result": "PASS" if radio_off else "FAIL",
        "clock": fields["clock"],
        "edge_count": edge_count,
        "expected_edge_count": expected_count,
        "overflow": overflow,
        "max_lateness_us": computed_lateness,
        "lateness_gate": "NOT-APPLIED",
        "edges": edges,
        "schedule_errors_us": schedule_errors,
        "rf_edge_measured": False,
        "rf_power_or_frequency_calibrated": False,
    }
