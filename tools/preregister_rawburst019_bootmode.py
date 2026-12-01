#!/usr/bin/env python3
"""Freeze the Board C RAW32 serial-session crossover before hardware use."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_acqdiag_v2 import (  # noqa: E402
    MAX_PREFLIGHT_AGE,
    MAX_PREFLIGHT_CLOCK_SKEW,
    build_plan as build_v2_plan,
    load_preflight,
)

SCHEMA = "sdr8266-rawburst019-bootmode-preregistration/1"
MISSION = "SDR8266-RX-001"
EVIDENCE_PARENT = Path("evidence/physical/rawburst-0.1.9-bootmode-crossover")
SEED_RE = re.compile(r"^[0-9A-F]{16}$")
SAMPLE_COUNT = 2048
MAX_TX_EVENTS = 4

BOOTMODE_IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst019.py",
    "python/sdr8266/rawburst019_serial_session.py",
    "python/sdr8266/rawburst019_bootmode_analysis.py",
    "tools/preregister_rawburst019_bootmode.py",
    "tools/rawburst019_bootmode_common.py",
    "tools/install_rawburst019_bootmode.py",
    "tools/run_rawburst019_bootmode.py",
    "tools/analyze_rawburst019_bootmode.py",
    "tools/verify_rawburst019_bootmode.py",
    "tools/restore_rawburst019_bootmode.py",
)

PRIOR_EVIDENCE = {
    "v2_plan": "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json",
    "v2_run_order": "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/run-order.json",
    "v2_primary_analysis": "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/analysis.json",
    "v2_independent_verification": "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/independent-verification.json",
    "v2_persistence_analysis": "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/persistence-analysis.json",
    "earlier_constant_active_payload": "evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.raw32",
    "earlier_constant_active_sidecar": "evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.raw32.capture.json",
}


def _canonical_source_sha256(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(source.encode("utf-8")).hexdigest().upper()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _repo_file(relative: str, *, root: Path = ROOT) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"repository reference must be relative: {relative}")
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"repository reference escapes the root: {relative}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"repository reference is missing: {relative}")
    return resolved


def expected_schedule(seed_hex: str) -> list[dict[str, Any]]:
    """Return a deterministic two-mode, source-order-balanced eight-row schedule."""
    if not isinstance(seed_hex, str) or not SEED_RE.fullmatch(seed_hex):
        raise ValueError("randomization seed must be 16 uppercase hexadecimal characters")
    rng = random.Random(int(seed_hex, 16))
    blocks = ["fresh-open-per-capture", "persistent-open-session"]
    rng.shuffle(blocks)
    rows: list[dict[str, Any]] = []
    block_positions = {mode: index + 1 for index, mode in enumerate(blocks)}
    for mode in blocks:
        pair_orders = ["active-first", "off-first"]
        rng.shuffle(pair_orders)
        for replicate, pair_order in enumerate(pair_orders, start=1):
            pair_id = ("FRESH" if mode == "fresh-open-per-capture" else "PERSISTENT") + f"-P{replicate}"
            modes = (("bounded-active", "source-off") if pair_order == "active-first"
                     else ("source-off", "bounded-active"))
            for source_mode in modes:
                rows.append({
                    "sequence": len(rows) + 1,
                    "pair_id": pair_id,
                    "pair_replicate": replicate,
                    "pair_order": pair_order,
                    "receiver_alias": "C",
                    "receiver_connection_mode": mode,
                    "connection_block_position": block_positions[mode],
                    "connection_block_pair_order": replicate,
                    "source_mode": source_mode,
                    "channel": 1,
                    "sample_count": SAMPLE_COUNT,
                    "prefill": "0x5AA",
                    "receiver_pll_offset_units": 0,
                    "source_pll_offset_units": 0,
                })
    return rows


def validate_schedule(rows: Any, seed_hex: str) -> None:
    """Require the exact seeded eight-row schedule, including pair order."""
    if not isinstance(rows, list) or len(rows) != 8:
        raise ValueError("boot-mode schedule must contain exactly eight capture rows")
    expected = expected_schedule(seed_hex)
    if json.dumps(rows, sort_keys=True, separators=(",", ":")) != json.dumps(
            expected, sort_keys=True, separators=(",", ":")):
        raise ValueError("schedule differs from the frozen seeded two-mode crossover")


def _planned_outputs(preflight_collection: dict[str, Any],
                     collection_hash: str) -> dict[str, str]:
    stamp = datetime.fromisoformat(
        str(preflight_collection["created_utc"]).replace("Z", "+00:00")
    ).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_root = EVIDENCE_PARENT / f"run-{stamp}-{collection_hash[:10]}"
    prefix = run_root.as_posix()
    return {
        "root": prefix,
        "preregistration": f"{prefix}/preregistration.json",
        "installation_checkpoint": f"{prefix}/installation.json",
        "run_order": f"{prefix}/run/run-order.json",
        "analysis": f"{prefix}/run/analysis.json",
        "independent_verification": f"{prefix}/run/independent-verification.json",
        "restoration_checkpoint": f"{prefix}/restoration.json",
    }


def _prior_evidence(root: Path) -> dict[str, dict[str, str]]:
    return {
        label: {"file": relative, "sha256": _sha256(_repo_file(relative, root=root))}
        for label, relative in PRIOR_EVIDENCE.items()
    }


def build_plan(preflight_dir: Path, *, seed_hex: str,
               now_utc: datetime | None = None,
               repo_root: Path = ROOT) -> dict[str, Any]:
    """Build a fresh, fixed-design C receiver crossover from status-only preflight."""
    if not isinstance(seed_hex, str) or not SEED_RE.fullmatch(seed_hex):
        raise ValueError("randomization seed must be 16 uppercase hexadecimal characters")
    root = Path(repo_root).resolve()
    created = datetime.now(timezone.utc) if now_utc is None else now_utc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)
    base = build_v2_plan(preflight_dir, now_utc=created, repo_root=root)

    preflight = base["preflight_collection_receipt"]
    preflight_path = _repo_file(preflight["file"], root=root)
    collection = json.loads(preflight_path.read_text(encoding="utf-8"))
    collection_hash = _sha256(preflight_path)
    outputs = _planned_outputs(collection, collection_hash)
    schedule = expected_schedule(seed_hex)
    implementation_hashes = dict(base["implementation_file_sha256"])
    for relative in BOOTMODE_IMPLEMENTATION_FILES:
        implementation_hashes[relative] = _canonical_source_sha256(
            _repo_file(relative, root=root))

    plan = dict(base)
    plan.update({
        "schema": SCHEMA,
        "created_utc": created.isoformat(),
        "implementation_file_sha256": implementation_hashes,
        "outputs": outputs,
        "receiver_profiles_during_run": {"C": base["receiver_profiles_during_run"]["C"]},
        "installation_order": ["C"],
        "randomization": {
            "seed_hex": seed_hex,
            "captures": 8,
            "matched_pairs": 4,
            "bounded_active_events": MAX_TX_EVENTS,
            "method": (
                "seeded block-order randomization of fresh-open versus persistent-open; "
                "each block has two adjacent source-state pairs with one active-first and "
                "one off-first pair"),
            "block_order": [schedule[0]["receiver_connection_mode"],
                            schedule[4]["receiver_connection_mode"]],
            "schedule_is_fixed": True,
        },
        "schedule": schedule,
        "scientific_question": (
            "On Board C, does receiver serial-open mode (one fresh connection per capture "
            "versus one persistent connection for a four-capture block) change the occurrence "
            "of constant lower-20 RAW32 records under paired bounded-active and source-off "
            "states, and does the normalized complex mean magnitude exceed the paired control "
            "within each source-state pair?"),
        "scope": (
            "One identified Board C receiver, Board B as a fixed bounded 2412 MHz tone source, "
            "four counterbalanced adjacent active/off pairs split across two receiver connection "
            "modes. The persistent session still explicitly reinitializes the radio before each "
            "capture. This is a source-state code-domain and acquisition-behavior comparison."),
        "source_waveform_model": {
            "mode": "RAWBURST_WINDOW unmodulated channel-1 tone gate",
            "firmware_profile": "TX 0.1.18 / tone_k=0 / ASK code 63 / analog scale code 32",
            "gate_pulse_ms": 30,
            "model_scope": (
                "Implementation-level waveform model only. The host gate/readback does not "
                "measure RF output or exact RF/capture overlap."),
        },
        "controls": {
            "matched_pair": (
                "two adjacent captures on Board C with identical firmware/settings, one bounded "
                "active source state and one verified source-off state"),
            "source_order": "within each connection-mode block, exactly one active-first and one off-first pair",
            "fresh_open_mode": (
                "the existing port wrapper opens and closes the receiver CH340 for each capture; "
                "opening may reset ESP8266, so protocol sequence is recorded as a manipulation check"),
            "persistent_open_mode": (
                "one caller-owned receiver serial object remains open across all four block captures; "
                "the receiver is explicitly initialized before every capture"),
            "connection_block_order": "randomized by the frozen 64-bit seed",
            "timing_limit": (
                "host gate admission is a safety margin only; there is no shared RF/sample clock or "
                "independent RF/capture overlap measurement"),
            "ambient_rf": "source-off confirms Board B radio off; ambient RF is not measured",
        },
        "fixed_analysis": {
            "acquisition_integrity": {
                "required_capture_count": 8,
                "required_sample_count_each": SAMPLE_COUNT,
                "checks": [
                    "strict RAW32 replay, exact payload size, CRC and SHA-256",
                    "READY/GO sequence, nonce, lease, prefill and sidecar binding",
                    "exact changed count, zero guard/outside/unwritten/overrun, radio-off after capture",
                    "source active-gate/admission/normal-stop or independent source-off checks",
                    "receiver USB identity matches the frozen preflight",
                ],
                "gate_result_is_separate_from_sample_content": True,
            },
            "complex_mean_magnitude": {
                "sample_convention": "z[n] = signed10(A[n])/512 - j*signed10(B[n])/512",
                "metric": "abs(arithmetic mean of the 2,048 decoded lower-20 complex code samples)",
                "pair_rule": "in each of the four pairs, active mean magnitude must be strictly greater than its source-off paired mean magnitude",
                "no_ratio_threshold": True,
                "no_pooling": True,
                "interpretation": "dimensionless coherent code-domain mean only; no calibrated amplitude or generic-I/Q claim",
            },
            "constant_record": {
                "sample_fields": "lower 20 bits only; upper 12 bits are opaque diagnostics",
                "primary_descriptive_fields": [
                    "distinct_lower20_word_count", "longest_identical_lower20_run", "distinct_full_u32_word_count"],
                "constant_definition": "exactly one distinct lower-20 word among 2,048 samples",
                "mode_comparison": "report active/off constant-record counts separately in each connection mode; no significance test",
            },
            "legacy_comparator": {
                "metric": "mean-removed normalized complex RMS and per-pair active/off ratio",
                "thresholds_applied": False,
                "reason": "the previous v2 fixed gate is preserved as a descriptive comparator; it is not reused as the boot-mode endpoint",
            },
            "replicate_unit": "capture pair; words within a capture are not independent trials",
        },
        "prior_evidence": _prior_evidence(root),
        "restoration": {
            "C": {
                "artifact": base["artifacts"]["restore_C"],
                "restore_to": "rawburst 0.1.5 / 160 MHz / 460800 baud",
                "verification": "exact application-image write/readback and profile check",
            },
            "A": {
                "action": "do not flash; status/off check only",
                "profile": "rawburst 0.1.3 / 80 MHz / 115200 baud retained",
            },
            "B": {
                "action": "do not flash; bounded-source stop/status and radio-off checks",
                "profile": "TX 0.1.18 centered/stopped retained",
            },
            "all_board_final_state": "A/B/C status verified radio-off; all PLL centers restored",
            "scope": "exact C application-image restoration only; not a full-flash restore",
        },
        "stop_criteria": [
            "before any flash, reject stale status-only preflight, source/build/map, target image, or C restoration mismatch",
            "stop before any device command if any selected port no longer matches its frozen hardware fingerprint",
            "stop on any receiver token/lease/prefill, serial framing, payload/hash/CRC, guard/outside/unwritten/overrun, or radio-off failure",
            "stop on any source gate, GO admission, active readback, stop/shutdown, or source-off status failure",
            "stop on the first failed capture and do not retry, replace, or reorder a row",
            "on interruption or runner failure, first make one bounded all-board safe-off attempt, then restore C and verify A/B/C off",
            "after the eight rows/four acknowledged active events, perform no additional capture or TX",
            "keep all S3, Pico/ESP8285, and unassigned endpoints unopened",
        ],
        "interpretation_boundary": (
            "A paired increase in mean-vector magnitude supports only a difference in these finite "
            "decoded code statistics under commanded source state. Constant records and their "
            "association with receiver-open mode are descriptive of the acquisition path. Neither "
            "result establishes calibrated RF output, absolute frequency/sample rate, generic I/Q "
            "semantics, sensitivity, spectrum, power, or compliance."),
    })
    return plan


def validate_plan(plan_path: Path, plan: dict[str, Any], *, live: bool = False,
                  repo_root: Path = ROOT) -> tuple[dict[str, str], dict[str, str]]:
    """Rebuild the complete plan from its frozen timestamp, seed and preflight."""
    root = Path(repo_root).resolve()
    path = Path(plan_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration path must remain inside the repository") from exc
    if not path.is_file():
        raise FileNotFoundError(f"preregistration is missing: {path}")
    from rawburst019_bootmode_common import read_json

    on_disk = read_json(path)
    if not isinstance(on_disk, dict) or on_disk != plan:
        raise ValueError("in-memory plan differs from frozen preregistration")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("boot-mode tool requires a frozen NOT-RUN preregistration")
    created = datetime.fromisoformat(str(plan["created_utc"]).replace("Z", "+00:00"))
    preflight_file = _repo_file(plan["preflight_collection_receipt"]["file"], root=root)
    rebuilt = build_plan(preflight_file.parent,
                         seed_hex=plan["randomization"]["seed_hex"],
                         now_utc=created, repo_root=root)
    if rebuilt != plan:
        raise ValueError("frozen plan differs from current preflight, sources, artifacts, or design")
    expected_path = root / plan["outputs"]["preregistration"]
    if path != expected_path.resolve():
        raise ValueError("preregistration path differs from its unique output map")
    ports = dict(plan["device_scope"]["selected_ports"])
    identities = dict(plan["usb_identity_sha256_by_alias"])
    if live:
        from sdr8266.serialbench import validate_candidate_fingerprint

        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def validate_preflight_freshness(plan: dict[str, Any], *,
                                 now_utc: datetime | None = None,
                                 repo_root: Path = ROOT) -> None:
    """Recheck collection and per-board receipt age immediately before install."""
    root = Path(repo_root).resolve()
    now = datetime.now(timezone.utc) if now_utc is None else now_utc
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    now = now.astimezone(timezone.utc)

    reference = plan.get("preflight_collection_receipt")
    if not isinstance(reference, dict) or not isinstance(reference.get("file"), str):
        raise ValueError("plan does not bind a status-only preflight collection")
    collection_path = _repo_file(reference["file"], root=root)
    collection, receipts, device_map = load_preflight(
        collection_path.parent, now_utc=now, repo_root=root)
    if (device_map.get("collection_sha256") != reference.get("sha256") or
            device_map.get("ports") != plan.get("device_scope", {}).get("selected_ports") or
            device_map.get("identities") != plan.get("usb_identity_sha256_by_alias")):
        raise ValueError("fresh preflight no longer matches the frozen identity map")
    for alias in "ABC":
        expected = plan.get("preflight_receipts", {}).get(alias, {})
        observed = receipts.get(alias, {})
        if expected.get("sha256") != observed.get("sha256"):
            raise ValueError(f"fresh Board {alias} status receipt differs from the frozen plan")

    created_text = collection.get("created_utc")
    if not isinstance(created_text, str):
        raise ValueError("preflight collection lacks a creation timestamp")
    created = datetime.fromisoformat(created_text.replace("Z", "+00:00"))
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("preflight collection timestamp must include a UTC offset")
    age = now - created.astimezone(timezone.utc)
    if age < -MAX_PREFLIGHT_CLOCK_SKEW or age > MAX_PREFLIGHT_AGE:
        raise ValueError("preflight collection must be no more than 30 minutes old at installation")


def write_plan(plan: dict[str, Any], *, repo_root: Path = ROOT) -> Path:
    root = Path(repo_root).resolve()
    relative = plan["outputs"]["preregistration"]
    output = root / relative
    try:
        output.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration output must remain inside the repository") from exc
    if output.exists():
        raise FileExistsError(f"refusing to overwrite frozen plan: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--seed", type=str.upper,
                        help="optional 64-bit hexadecimal randomization seed")
    args = parser.parse_args()
    seed = args.seed or secrets.token_hex(8).upper()
    try:
        plan = build_plan(args.preflight_dir, seed_hex=seed)
        output = write_plan(plan)
        validate_plan(output, plan)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS",
        "seed_hex": seed,
        "block_order": plan["randomization"]["block_order"],
        "capture_count": len(plan["schedule"]),
        "bounded_active_events": plan["randomization"]["bounded_active_events"],
        "preregistration": output.relative_to(ROOT).as_posix(),
        "sha256": _sha256(output),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
