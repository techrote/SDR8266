#!/usr/bin/env python3
"""Independent standard-library audit of the frozen E4 holdout plan/templates."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any


EXPECTED_REVISION = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
EXPECTED_FIRMWARE_REVISION = "ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0"
PROFILE_FRAMES = {
    0: "55d301a5f5",
    1: "55d3023c0c",
    2: "55d3039646",
}
PROFILES = (0, 1, 2)
BLOCKS = (1, 2, 3, 4, 5, 6)
FROZEN_SEED = 20261203


class VerificationError(RuntimeError):
    """Raised when a frozen artifact or source identity does not verify."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_text_sha256(data: bytes) -> str:
    return sha256(data.decode("utf-8").replace("\r\n", "\n").encode("utf-8"))


def read_json(path: Path) -> tuple[bytes, Any]:
    data = path.read_bytes()
    try:
        return data, json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"invalid JSON: {path}: {error}") from error


def safe_path(root: Path, relative: str) -> Path:
    normalized = relative.replace("\\", "/")
    parts = normalized.split("/")
    if not normalized or normalized.startswith("/") or re.match(r"^[a-zA-Z]:", normalized):
        raise VerificationError(f"unsafe path: {relative}")
    if any(part in ("", "..") for part in parts):
        raise VerificationError(f"unsafe path: {relative}")
    root = root.resolve()
    candidate = root.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise VerificationError(f"path escapes root: {relative}") from error
    return candidate


def read_pinned(root: Path, relative: str, expected_hash: str) -> bytes:
    if not re.fullmatch(r"[a-fA-F0-9]{64}", str(expected_hash)):
        raise VerificationError(f"invalid hash for {relative}")
    data = safe_path(root, relative).read_bytes()
    if sha256(data).lower() != expected_hash.lower():
        raise VerificationError(f"SHA-256 mismatch: {relative}")
    return data


def load_repeat_oracle(lab_root: Path) -> Any:
    oracle_path = lab_root / "tests/e4_repeat_shape_oracle.py"
    spec = importlib.util.spec_from_file_location("sdr8266_existing_e4_oracle", oracle_path)
    if spec is None or spec.loader is None:
        raise VerificationError("could not load the previously qualified independent E4 fit oracle")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class XorShift32:
    """Bit-for-bit mirror of the versioned schedule generator."""

    def __init__(self, seed: int) -> None:
        if not isinstance(seed, int) or seed < 1 or seed > 0xFFFFFFFF:
            raise VerificationError("invalid schedule seed")
        self.state = seed

    def next_uint32(self) -> int:
        self.state ^= (self.state << 13) & 0xFFFFFFFF
        self.state &= 0xFFFFFFFF
        self.state ^= self.state >> 17
        self.state &= 0xFFFFFFFF
        self.state ^= (self.state << 5) & 0xFFFFFFFF
        self.state &= 0xFFFFFFFF
        return self.state

    def next_int(self, limit: int) -> int:
        cutoff = 0x100000000 - (0x100000000 % limit)
        value = self.next_uint32()
        while value >= cutoff:
            value = self.next_uint32()
        return value % limit


def shuffle(values: list[Any], rng: XorShift32) -> list[Any]:
    result = list(values)
    for index in range(len(result) - 1, 0, -1):
        other = rng.next_int(index + 1)
        result[index], result[other] = result[other], result[index]
    return result


def permutations(values: tuple[int, ...]) -> list[list[int]]:
    if not values:
        return [[]]
    return [
        [value, *tail]
        for index, value in enumerate(values)
        for tail in permutations(values[:index] + values[index + 1 :])
    ]


def expected_schedule(seed: int) -> list[dict[str, Any]]:
    rng = XorShift32(seed)
    profile_orders = shuffle(permutations(PROFILES), rng)
    active_first_by_profile = {
        profile: set(shuffle(list(BLOCKS), rng)[:3]) for profile in PROFILES
    }
    rows: list[dict[str, Any]] = []
    for block_index, profile_order in enumerate(profile_orders):
        block = block_index + 1
        for slot_index, profile in enumerate(profile_order):
            active_first = block in active_first_by_profile[profile]
            role_order = ("active", "off") if active_first else ("off", "active")
            pair_id = f"b{block:02d}-p{profile}"
            for role in role_order:
                sequence = len(rows) + 1
                rows.append(
                    {
                        "sequence": sequence,
                        "capture_id": f"e4h-b{block:02d}-p{profile}-{'on' if role == 'active' else 'off'}",
                        "block": block,
                        "pair_index_in_block": slot_index + 1,
                        "pair_id": pair_id,
                        "profile": profile,
                        "role": role,
                        "active_first": active_first,
                        "expected_frame_hex": PROFILE_FRAMES[profile] if role == "active" else None,
                    }
                )
    return rows


def verify_schedule(lab_root: Path, plan_path: Path, templates_path: Path) -> dict[str, Any]:
    plan_bytes, plan = read_json(plan_path)
    templates_bytes, templates = read_json(templates_path)
    del plan_bytes
    if plan.get("schema") != "sdr8266-e4-prospective-holdout-plan-v1":
        raise VerificationError("unexpected schedule schema")
    if plan.get("claim_class") != "PROSPECTIVE_PREREGISTRATION_NO_HARDWARE":
        raise VerificationError("schedule is not explicitly marked as offline preregistration")
    if plan.get("physical_operations") != "NOT_RUN" or plan.get("hardware_accessed") is not False:
        raise VerificationError("schedule falsely reports physical operations")
    if plan.get("seed") != FROZEN_SEED:
        raise VerificationError("schedule seed differs from the frozen preregistration")
    randomization = plan.get("randomization", {})
    if (randomization.get("profile_order_assignment_count") != 720
            or randomization.get("within_pair_order_assignment_count") != 8000):
        raise VerificationError("frozen randomization assignment counts differ")
    if plan.get("reference_template_sha256", "").lower() != canonical_text_sha256(templates_bytes).lower():
        raise VerificationError("schedule does not pin the exact frozen template artifact")
    actual_rows = plan.get("schedule")
    if not isinstance(actual_rows, list) or actual_rows != expected_schedule(plan.get("seed")):
        raise VerificationError("schedule rows differ from the independent seeded generator")
    rows_hash = sha256(json.dumps(actual_rows, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    if rows_hash.lower() != plan.get("schedule_sha256", "").lower():
        raise VerificationError("schedule row hash mismatch")
    if len(actual_rows) != 36 or sum(row["role"] == "active" for row in actual_rows) != 18:
        raise VerificationError("schedule record counts are invalid")
    for profile in PROFILES:
        active_first = {
            row["block"] for row in actual_rows
            if row["profile"] == profile and row["role"] == "active" and row["active_first"]
        }
        if len(active_first) != 3:
            raise VerificationError(f"profile {profile} does not balance active-first order")
    return {"schedule_rows": len(actual_rows), "schedule_hash": rows_hash}


def verify_templates(lab_root: Path, synthesis_root: Path, templates_path: Path) -> dict[str, Any]:
    template_bytes, artifact = read_json(templates_path)
    if artifact.get("schema") != "sdr8266-e4-prospective-reference-templates-v1":
        raise VerificationError("unexpected template schema")
    if artifact.get("claim_class") != "FROZEN_REFERENCE_FROM_RETROSPECTIVE_DATA":
        raise VerificationError("reference templates lack a retrospective-only claim label")
    if artifact.get("synthesis_revision") != EXPECTED_REVISION:
        raise VerificationError("unexpected archived synthesis revision")
    if artifact.get("firmware_source_revision") != EXPECTED_FIRMWARE_REVISION:
        raise VerificationError("unexpected E4 firmware source revision")
    templates = artifact.get("templates", {})
    template_hash_payload = b"".join(
        struct.pack("<d", float(value))
        for profile in PROFILES
        for value in templates.get(str(profile), [])
    )
    if sha256(template_hash_payload).lower() != artifact.get("template_value_sha256", "").lower():
        raise VerificationError("frozen template value hash mismatch")

    archive_path = lab_root / "research/receiver-inference-002/archive.json"
    inputs_path = lab_root / "evidence/derived/sdr-renaissance-001/dsp-inputs.json"
    archive_bytes, archive = read_json(archive_path)
    input_bytes, input_manifest = read_json(inputs_path)
    if canonical_text_sha256(archive_bytes).lower() != artifact["archive_manifest"]["sha256"].lower():
        raise VerificationError("archive manifest hash differs")
    if canonical_text_sha256(input_bytes).lower() != artifact["dsp_input_manifest"]["sha256"].lower():
        raise VerificationError("DSP input manifest hash differs")
    if input_manifest.get("source_commit") != EXPECTED_REVISION:
        raise VerificationError("DSP input source commit is not pinned")
    options = input_manifest.get("receiver_options")
    if options != {"aperture": 0.6, "minimumScore": 0.65, "clockRange": 0.03, "clockSteps": 61}:
        raise VerificationError("frozen receiver options differ")

    archive_rows = {
        row["path"]: row for row in archive.get("records", [])
        if row.get("format") == "e4u32" and row.get("group") == "randomized_matrix"
    }
    input_rows = {
        row["path"]: row for row in input_manifest.get("receivers", [])
        if row.get("label") == "randomized_matrix"
    }
    if len(archive_rows) != 18 or len(input_rows) != 18:
        raise VerificationError("expected all 18 old randomized-matrix captures")
    exclusions = artifact.get("old_capture_exclusion_ledger", [])
    if len(exclusions) != 18:
        raise VerificationError("old-capture exclusion ledger must list all 18 records")
    repeat_oracle = load_repeat_oracle(lab_root)
    tails_by_profile: dict[int, list[list[float]]] = {profile: [] for profile in PROFILES}
    expected_ledger = []
    active_sources = []

    for archived in archive_rows.values():
        relative_path = archived["path"]
        input_row = input_rows.get(relative_path)
        if input_row is None:
            raise VerificationError(f"missing DSP input row: {relative_path}")
        if archived.get("revision") != EXPECTED_REVISION or archived.get("root") != "synthesis":
            raise VerificationError(f"archive revision mismatch: {relative_path}")
        if archived.get("role") not in ("active", "off") or archived.get("count") != 1024:
            raise VerificationError(f"invalid archived record metadata: {relative_path}")
        expected_input_role = "active" if archived["role"] == "active" else "baseline"
        if input_row.get("role") != expected_input_role or input_row.get("sample_count") != 1024:
            raise VerificationError(f"archive/input role mismatch: {relative_path}")
        match = re.search(r"block0([1-3])-frame([0-2])-", relative_path, re.IGNORECASE)
        if match is None:
            raise VerificationError(f"missing block/profile in path: {relative_path}")
        block, profile = int(match.group(1)), int(match.group(2))
        if input_row.get("profile") != profile or input_row.get("expected", "").lower() != PROFILE_FRAMES[profile]:
            raise VerificationError(f"profile/frame mismatch: {relative_path}")
        if input_row.get("path") != relative_path or input_row.get("sha256", "").lower() != archived["sha256"].lower():
            raise VerificationError(f"archive/input path or hash mismatch: {relative_path}")
        raw_bytes = read_pinned(synthesis_root, relative_path, archived["sha256"])
        if len(raw_bytes) != 4096:
            raise VerificationError(f"old E4 record is not 1024 u32 values: {relative_path}")
        sidecar_bytes = read_pinned(
            synthesis_root, input_row["capture"], input_row["capture_receipt_sha256"]
        )
        sidecar = json.loads(sidecar_bytes.decode("utf-8"))
        e4_sidecar = sidecar.get("e4_series", {})
        metadata_name = e4_sidecar.get("metadata_file")
        metadata_sha = e4_sidecar.get("metadata_sha256", "")
        if not isinstance(metadata_name, str) or not metadata_name or Path(metadata_name).name != metadata_name:
            raise VerificationError(f"old E4 sidecar lacks a safe metadata filename: {relative_path}")
        metadata_relative = (Path(input_row["capture"]).parent / metadata_name).as_posix()
        metadata_bytes = read_pinned(synthesis_root, metadata_relative, metadata_sha)
        metadata = json.loads(metadata_bytes.decode("utf-8"))
        if (metadata.get("claim_class") != "PHYSICAL"
                or metadata.get("device_alias") != "Board A"
                or metadata.get("format") != "SDR8266-E4U32-v1"
                or metadata.get("endianness") != "little"
                or metadata.get("register") != "0x600005E4"
                or metadata.get("raw_file") != Path(relative_path).name
                or metadata.get("raw_sha256", "").lower() != archived["sha256"].lower()
                or metadata.get("sample_count") != 1024
                or metadata.get("iq_sample_stride") != 4
                or metadata.get("sample_decimation") != 16
                or metadata.get("estimator_window_k") != 11
                or metadata.get("estimator_channel") != 1
                or metadata.get("requested_pll_offset_units") != 0
                or metadata.get("raw_acquisition_sample_count") != 65536
                or metadata.get("raw_register_reads_represented_by_series") != 65536
                or abs(float(metadata.get("e4_sample_rate_hz_derived", 0)) - float(input_row["sample_rate"])) > 1e-9):
            raise VerificationError(f"old E4 metadata content differs from the pinned acquisition: {relative_path}")
        if (sidecar.get("claim_class") != "PHYSICAL"
                or sidecar.get("device_alias") != "Board A"
                or sidecar.get("firmware", {}).get("chip") != "ESP8266EX"
                or sidecar.get("firmware", {}).get("firmware") != "sdr8266-rx-iqest"
                or sidecar.get("firmware", {}).get("version") != "0.1.10"
                or sidecar.get("firmware", {}).get("radio") != "off"
                or sidecar.get("receiver_prepared_before_capture") is not True
                or sidecar.get("receiver_preparation", {}).get("readback_verified") is not True
                or sidecar.get("receiver_preparation", {}).get("gain_profile") != "sp8esa-rf0-vga0"
                or sidecar.get("receiver_preparation", {}).get("rf_gain_code") != 0
                or sidecar.get("receiver_preparation", {}).get("vga_gain_code") != 0
                or sidecar.get("receiver_prepare_pll_offset_units") != 0
                or sidecar.get("channel") != 1
                or sidecar.get("requested_samples") != 4096
                or sidecar.get("received_samples") != 4096
                or sidecar.get("sample_decimation") != 16
                or sidecar.get("window_k") != 11
                or sidecar.get("e4_series", {}).get("sample_count") != 1024
                or sidecar.get("e4_series", {}).get("sample_stride") != 4
                or e4_sidecar.get("raw_sha256", "").lower() != archived["sha256"].lower()
                or e4_sidecar.get("metadata_sha256", "").lower() != sha256(metadata_bytes).lower()
                or (archived["role"] == "off" and sidecar.get("transmitter_state_verified_off") is not True)):
            raise VerificationError(f"old capture sidecar fails fixed receiver checks: {relative_path}")
        if archived["role"] == "active":
            control = sidecar.get("transmission_control") or {}
            config = control.get("configuration") or {}
            final_info = control.get("final_info") or {}
            if (control.get("device_alias") != "Board B"
                    or config.get("frame_profile_id") != profile
                    or config.get("frame_hex", "").lower() != PROFILE_FRAMES[profile]
                    or config.get("center_frequency_hz") != 2412000000
                    or config.get("apwr_code") != 32
                    or config.get("frame_modulation") != "ASK"
                    or config.get("ask_mark") != 32
                    or config.get("ask_space") != 63
                    or config.get("tone_code") != 0
                    or config.get("space_is_attenuated_carrier") is not True
                    or config.get("symbol_rate_bps") != 33.333333333333336
                    or config.get("frame_duration_s") != 1.2
                    or config.get("hard_gate_deadline_ms") != 1400
                    or control.get("start_verified") is not True
                    or control.get("frame_complete_verified") is not True
                    or control.get("stop_verified") is not True
                    or control.get("start_command_sent") is not True
                    or control.get("estop_command_sent") is True):
                raise VerificationError(f"old active source status is invalid: {relative_path}")
            for state_name, state in (("pre-arm", control.get("firmware") or {}),
                                      ("final", final_info)):
                if (state.get("chip") != "ESP8266EX"
                        or state.get("firmware") != "sdr8266-tx-fixed-2412"
                        or state.get("version") != "0.1.16"
                        or state.get("radio") != "off"
                        or state.get("tx_window_ms") != 0
                        or state.get("tone_gate_off_readback") is not True
                        or state.get("tx_clock_disable_issued") is not True
                        or state.get("tx_clock_readback") is not False
                        or state.get("manual_mode_off_readback") is not True
                        or state.get("pbus_teardown_ok") is not True
                        or state.get("wifi_off_readback") is not True
                        or state.get("shutdown_checks_passed") is not True):
                    raise VerificationError(f"old {state_name} TX INFO is not a passing radio-off receipt: {relative_path}")
        elif sidecar.get("transmission_control") is not None:
            raise VerificationError(f"old source-off record contains a TX control: {relative_path}")

        ledger_row = {
            "block": block,
            "profile": profile,
            "role": archived["role"],
            "raw_path": relative_path,
            "raw_sha256": archived["sha256"].lower(),
            "metadata_path": metadata_relative,
            "metadata_sha256": sha256(metadata_bytes).lower(),
            "sidecar_path": input_row["capture"],
            "sidecar_sha256": input_row["capture_receipt_sha256"].lower(),
            "sample_count": 1024,
        }
        expected_ledger.append(ledger_row)
        if archived["role"] == "active":
            samples = repeat_oracle._decode_e4(raw_bytes, 1024, relative_path)
            fit, tail = repeat_oracle._fit_header_and_tail(samples, float(input_row["sample_rate"]))
            tails_by_profile[profile].append(tail)
            active_sources.append({
                **ledger_row,
                "sample_rate_hz_reported": input_row["sample_rate"],
                "header_fit": {
                    "start_sample": fit["start_sample"],
                    "period_samples": fit["period_samples"],
                    "clock_factor": fit["clock_factor"],
                    "score": fit["score"],
                    "header_errors": fit["header_errors"],
                    "accepted": fit["accepted"],
                    "threshold": fit["threshold"],
                    "mark_minus_space": fit["mark_minus_space"],
                },
            })

    expected_ledger.sort(key=lambda row: (row["block"], row["profile"], row["role"]))
    active_sources.sort(key=lambda row: (row["block"], row["profile"]))
    if exclusions != expected_ledger:
        raise VerificationError("old-capture exclusion ledger differs from the pinned archive")
    if len(active_sources) != 9 or any(len(tails_by_profile[profile]) != 3 for profile in PROFILES):
        raise VerificationError("template source count must be three active captures per profile")
    if len(artifact.get("active_template_sources", [])) != 9:
        raise VerificationError("active template source ledger count differs")

    maximum_template_error = 0.0
    for profile in PROFILES:
        recomputed = [
            sum(tail[index] for tail in tails_by_profile[profile]) / 3
            for index in range(24)
        ]
        stored = templates.get(str(profile))
        if not isinstance(stored, list) or len(stored) != 24:
            raise VerificationError(f"missing frozen values for profile {profile}")
        for actual, expected in zip(stored, recomputed):
            difference = abs(float(actual) - expected)
            maximum_template_error = max(maximum_template_error, difference)
            if difference > 1e-7:
                raise VerificationError(f"profile {profile} template differs from independent Python fit")

    for source in artifact.get("source_files", []):
        source_bytes = (lab_root / source["path"]).read_bytes()
        if canonical_text_sha256(source_bytes).lower() != source["sha256"].lower():
            raise VerificationError(f"source identity mismatch: {source['path']}")

    return {
        "historical_excluded_records": len(exclusions),
        "active_template_sources": len(active_sources),
        "profiles": list(PROFILES),
        "maximum_template_error": maximum_template_error,
        "template_artifact_sha256": canonical_text_sha256(template_bytes),
    }


def verify_all(lab_root: Path, synthesis_root: Path, plan_path: Path, templates_path: Path) -> dict[str, Any]:
    plan_summary = verify_schedule(lab_root, plan_path, templates_path)
    template_summary = verify_templates(lab_root, synthesis_root, templates_path)
    return {
        "status": "PASS",
        "plan": plan_summary,
        "templates": template_summary,
        "independent_fit_oracle": "tests/e4_repeat_shape_oracle.py (Python standard library)",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthesis_root", type=Path)
    parser.add_argument("lab_root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("templates", type=Path)
    args = parser.parse_args()
    result = verify_all(args.lab_root, args.synthesis_root, args.plan, args.templates)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
