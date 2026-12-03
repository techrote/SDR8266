#!/usr/bin/env python3
"""Freeze the six-block TX 0.1.21 source-state comparison without hardware I/O."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import secrets
import sys
from datetime import datetime, timezone
from itertools import permutations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

SCHEMA = "sdr8266-tx021-source-state-preregistration/1"
SEED_LENGTH = 16
SAMPLE_COUNT = 2048
CONDITIONS = ("source-off", "arm-only", "bounded-active")
EVIDENCE_PARENT = Path("evidence/physical/tx021-source-state-20261201")
IDENTITY_BASELINE = Path(
    "evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json")

IMPLEMENTATION_FILES = (
    "python/sdr8266/tx021capture.py",
    "python/sdr8266/tx021analysis.py",
    "python/sdr8266/tx021_reference.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rawburst019.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst_replay.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "tools/preregister_tx021_source_attribution.py",
    "tools/run_tx021_source_attribution.py",
    "tools/analyze_tx021_source_attribution.py",
    "tools/verify_tx021_source_attribution.py",
    "research/tx021-source-state-design-20261201.md",
    "tools/install_raw32_matched_receivers.py",
    "tools/install_rawburst019_prepare_go_receivers.py",
    "tools/prepare_raw32_preflight.py",
    "specimens/tx/src/main.cpp",
    "specimens/tx/platformio.ini",
    "specimens/rawburst019/src/main.cpp",
    "specimens/rawburst019/platformio.ini",
)

ARTIFACT_SPECS = {
    "target_B": {
        "image_file": "dist/tx-armreadback-0.1.21/sdr8266-tx-fixed-2412-armreadback-0.1.21.bin",
        "receipt_file": "evidence/build/tx-fixed-2412-armreadback-0.1.21.json",
        "image_sha256": "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B",
    },
    "target_C": {
        "image_file": "dist/rawburst-0.1.9/sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin",
        "receipt_file": "evidence/build/rx-rawburst-raw32-prepare-go-0.1.9.json",
        "image_sha256": "286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C",
    },
    "restore_B": {
        "image_file": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "receipt_file": "evidence/build/tx-fixed-2412-0.1.18.json",
        "image_sha256": "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C",
    },
    "restore_C": {
        "image_file": "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "receipt_file": "evidence/build/rx-rawburst-460800-0.1.5.json",
        "image_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
    },
}


def _repo_file(relative: str, root: Path = ROOT) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"repository reference must be relative: {relative}")
    resolved_root = root.resolve()
    path = (resolved_root / candidate).resolve()
    try:
        path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"repository path escapes checkout: {relative}") from exc
    if not path.is_file():
        raise FileNotFoundError(f"repository input is missing: {relative}")
    return path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def expected_schedule(seed_hex: str,
                      receiver_identities: dict[str, str] | None = None
                      ) -> list[dict[str, Any]]:
    if (not isinstance(seed_hex, str) or len(seed_hex) != SEED_LENGTH or
            any(char not in "0123456789ABCDEF" for char in seed_hex)):
        raise ValueError("seed must be exactly 16 uppercase hexadecimal characters")
    rng = random.Random(int(seed_hex, 16))
    orders = list(permutations(CONDITIONS))
    rng.shuffle(orders)
    rows: list[dict[str, Any]] = []
    sequence = 0
    seen_nonces: set[str] = set()
    for block, order in enumerate(orders, start=1):
        for condition_position, condition in enumerate(order, start=1):
            sequence += 1
            nonce = f"{rng.getrandbits(32):08X}"
            while nonce in seen_nonces:
                nonce = f"{rng.getrandbits(32):08X}"
            seen_nonces.add(nonce)
            row = {
                "sequence": sequence,
                "block": block,
                "permutation": list(order),
                "position_in_block": condition_position,
                "condition_position_in_receiver_block": condition_position,
                "receiver_order_position": 1,
                "receiver_alias": "C",
                "condition": condition,
                "prefill": "5AA",
                "nonce": nonce,
                "payload": f"captures/capture-{sequence:02d}-C-{condition}.raw32",
                "channel": 1,
                "sample_count": SAMPLE_COUNT,
                "sample_rate_hz_user_supplied": 40_000_000,
                "source_alias": "B",
            }
            if receiver_identities is not None:
                row["receiver_identity_sha256"] = receiver_identities["C"]
                row["source_identity_sha256"] = receiver_identities["B"]
            rows.append(row)
    return rows


def _collection_inputs(preflight_dir: Path, root: Path, *,
                      allow_operator_reassignment: bool = False
                      ) -> tuple[dict[str, Any], dict[str, Any]]:
    directory = Path(preflight_dir).resolve()
    try:
        directory.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("preflight directory must remain inside this repository") from exc
    collection_path = directory / "collection.json"
    collection = _read_json(collection_path)
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True):
        raise ValueError("preflight collection must be a passing status-only, all-off receipt")
    ports = collection.get("selected_ports")
    identities = collection.get("usb_identity_sha256_by_alias")
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            len({str(value).casefold() for value in ports.values()}) != 3 or
            len(set(identities.values())) != 3):
        raise ValueError("preflight must bind three distinct Board A/B/C ports and identities")
    receipts: dict[str, Any] = {}
    expected_profiles = {
        "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    for alias in "ABC":
        item = collection.get("receipts", {}).get(alias)
        if not isinstance(item, str):
            raise ValueError(f"preflight collection omits Board {alias} receipt filename")
        path = directory / item
        receipt = _read_json(path)
        firmware = receipt.get("firmware", {})
        expected = expected_profiles[alias]
        status_fields_ok = (
            firmware.get("chip") == "ESP8266EX" and
            firmware.get("flash_bytes") == 4_194_304 and
            firmware.get("channel") == 0 and
            firmware.get("radio") == "off" and
            (firmware.get("rx_pll_offset_units", 0) == 0 if alias != "B" else
             firmware.get("tx_pll_offset_units") == 0 and
             firmware.get("center_mhz") == 0 and
             firmware.get("tone_gate_off_readback") is True and
             firmware.get("shutdown_checks_passed") is True and
             firmware.get("tx_clock_readback") is False) and
            (firmware.get("map_safe") is True if alias != "B" else True))
        if (receipt.get("result") != "PASS" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports[alias] or
                receipt.get("usb_identity_sha256") != identities[alias] or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                receipt.get("radio_off_verified_at_collection_end") is not True or
                not status_fields_ok or
                (firmware.get("firmware"), firmware.get("version"),
                 firmware.get("cpu_mhz"), receipt.get("host_serial", {}).get("baud")) != expected or
                firmware.get("radio") != "off"):
            raise ValueError(f"Board {alias} preflight does not match its frozen centered/off profile")
        receipts[alias] = {"file": path.relative_to(root).as_posix(),
                           "sha256": _sha256(path)}
    baseline_path = _repo_file(IDENTITY_BASELINE.as_posix(), root)
    baseline = _read_json(baseline_path)
    base_profiles = baseline.get("source_profile", {})
    base_receivers = baseline.get("receivers", {})
    expected_identities = {
        "A": base_receivers.get("A", {}).get("usb_identity_sha256"),
        "B": base_profiles.get("usb_identity_sha256"),
        "C": base_receivers.get("C", {}).get("usb_identity_sha256"),
    }
    if ((expected_identities != identities and not allow_operator_reassignment) or
            not set(ports.values()).issubset(set(collection.get("enumerated_ch340_ports", [])))):
        raise ValueError("fresh A/B/C fingerprints do not match the archived identity baseline")
    return collection, receipts


def build_plan(preflight_dir: Path, *, seed_hex: str,
               now_utc: datetime | None = None, repo_root: Path = ROOT,
               allow_operator_reassignment: bool = False) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    created = datetime.now(timezone.utc) if now_utc is None else now_utc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)
    collection, board_receipts = _collection_inputs(
        preflight_dir, root,
        allow_operator_reassignment=allow_operator_reassignment)
    collection_path = Path(preflight_dir).resolve() / "collection.json"
    stamp = created.strftime("%Y%m%dT%H%M%SZ")
    run_root = EVIDENCE_PARENT / f"run-{stamp}-{seed_hex}"
    outputs = {
        "root": run_root.as_posix(),
        "preregistration": (run_root / "preregistration.json").as_posix(),
        "installation": (run_root / "installation.json").as_posix(),
        "run_order": (run_root / "run-order.json").as_posix(),
        "analysis": (run_root / "analysis.json").as_posix(),
        "restoration": (run_root / "restoration.json").as_posix(),
    }
    artifacts: dict[str, Any] = {}
    for key, spec in ARTIFACT_SPECS.items():
        image = _repo_file(spec["image_file"], root)
        receipt = _repo_file(spec["receipt_file"], root)
        build_receipt = _read_json(receipt)
        if (build_receipt.get("result") != "PASS" or
                build_receipt.get("image_header_and_checksum") != "PASS" or
                build_receipt.get("sha256") != spec["image_sha256"] or
                build_receipt.get("bytes") != image.stat().st_size or
                _sha256(image) != spec["image_sha256"]):
            raise ValueError(f"{key} image/build receipt does not match the pinned artifact")
        artifacts[key] = {**spec, "bytes": image.stat().st_size,
                          "receipt_sha256": _sha256(receipt)}
    prior_artifacts = {
        "sdr_renaissance_esp8266": {
            "file": "research/sdr-renaissance-esp8266.md",
            "availability": "referenced by unmerged PR #21; absent from this checkout",
        },
        "esp8266_derived_analysis": {
            "file": "evidence/derived/sdr-renaissance-001/esp8266-analysis.json",
            "availability": "referenced by unmerged PR #21; absent from this checkout",
        },
        "next_experiments": {
            "file": "research/sdr-renaissance-next-experiments.json",
            "availability": "referenced by unmerged PR #21; absent from this checkout",
        },
    }
    implementations = {
        relative: _source_sha256(_repo_file(relative, root))
        for relative in IMPLEMENTATION_FILES
    }
    identities = dict(collection["usb_identity_sha256_by_alias"])
    schedule = expected_schedule(seed_hex, identities)
    identity_baseline = {
        "file": IDENTITY_BASELINE.as_posix(),
        "sha256": _sha256(_repo_file(IDENTITY_BASELINE.as_posix(), root)),
        "usb_identity_sha256_by_alias": dict(collection["usb_identity_sha256_by_alias"]),
    }
    if allow_operator_reassignment:
        identity_baseline["reassignment_override"] = "operator-position-replug"
    return {
        "schema": SCHEMA,
        "result": "NOT-RUN",
        "created_utc": created.isoformat(),
        "mission": "SDR8266-RX-001",
        "preflight_collection": {
            "file": collection_path.relative_to(root).as_posix(),
            "sha256": _sha256(collection_path),
            "created_utc": collection["created_utc"],
            "maximum_age_minutes_at_install": 30,
            "board_receipts": board_receipts,
        },
        "identity_baseline": identity_baseline,
        "preflight_enumeration": {
            "enumerated_ch340_ports": list(collection.get("enumerated_ch340_ports", [])),
            "selected_ports_at_preflight": dict(collection["selected_ports"]),
            "unmatched_ports_at_preflight": sorted(
                set(collection.get("enumerated_ch340_ports", [])) -
                set(collection["selected_ports"].values())),
            "source": "status-only preflight receipt; all later opens remap fingerprints to current enumeration",
        },
        "device_scope": {
            "selected_ports": dict(collection["selected_ports"]),
            "usb_identity_sha256_by_alias": dict(collection["usb_identity_sha256_by_alias"]),
            "board_A": "status-only, unchanged from RAWBURST 0.1.3 / 80 MHz / 115200",
            "board_B": "TX source and restored 0.1.18 / 80 MHz / 115200",
            "board_C": "RAWBURST 0.1.9 receiver 80 MHz / 115200; restored 0.1.5 / 160 MHz / 460800",
            "excluded": ["all S3 endpoints", "Pico/ESP8285 specimen", "unmatched CH340 candidates"],
        },
        "installation_order": ["B", "C"],
        "artifacts": artifacts,
        "implementation_file_sha256": implementations,
        "prior_art": {
            "pr_21_head": "5de469a33e98cf71545f5971d90f3ce0a30f6c8f",
            "status": "not merged; cloud-only derived analysis, not repository implementation",
            "pull_request": "https://github.com/techrote/SDR8266/pull/21",
            "pinned_references": prior_artifacts,
            "findings": {
                "rawburst_0_1_8_active_off": (
                    "all 16 of 16 active/off pairs across Boards A/C exceeded the proposed "
                    "fixed RAW RMS threshold; median pair ratio 82.6423x and minimum active / "
                    "maximum off ratio 12.71x"),
                "upper_bit_prefill_gate": "FAIL",
                "r1_threshold_origin": "fixed 0.16 normalized RAW RMS; frozen here without refit",
                "rawburst_0_1_9_board_c_retrospective": (
                    "Applying q=0.16 to four prior Board C RAWBURST 0.1.9 source-off and four "
                    "bounded-active records separates all 4/4 in each class retrospectively; "
                    "these records are prior art, not validation or unseen classifier evidence."),
            },
            "experiment_relation": (
                "This prospective screen tests the novel PHY-prepared ARM gate-off control and a "
                "balanced repeat under current TX 0.1.21 / RAWBURST 0.1.9. The PR #21 0.1.8 data "
                "and four prior 0.1.9 Board C pairs remain prior art; this is not an independent "
                "temporal session or fully unseen classifier validation."),
        },
        "design": {
            "question": (
                "Does the fixed q=0.16 RAW32 RMS threshold separate six bounded-active from "
                "six source-off and six PHY-prepared gate-off records on Board C under TX 0.1.21 / "
                "RAWBURST 0.1.9? ARM-only is not a verified RF-off sham."),
            "physical_session_scope": (
                "one campaign session on Board C; no independent temporal-session claim"),
            "blocks": 6,
            "rows": 18,
            "active_windows": 6,
            "within_block_orders": [list(value) for value in permutations(CONDITIONS)],
            "permutation_order_randomized": True,
            "receiver": "C",
            "one_of_each_permutation": True,
            "prefill": "5AA",
            "prefill_matches_registered_R1": True,
            "sample_count": SAMPLE_COUNT,
            "channel": 1,
            "nominal_center_frequency_hz": 2_412_000_000,
            "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_physically_calibrated": False,
            "analysis_metric": "sqrt(mean((A/512)^2 + (B/512)^2)) over each complete 2,048-word record",
            "fixed_threshold": 0.16,
            "threshold_rule": "all six source-off and six ARM-only rows <=0.16; all six bounded-active rows >0.16",
            "primary_detector": "fixed q=0.16 decision on each of 18 integrity-valid, source-control-valid rows",
            "descriptive_contrasts": ["arm-only minus source-off q", "bounded-active minus arm-only q", "mean-complex magnitude by condition"],
            "decision_rule": (
                "A valid control above 0.16 or a valid ACTIVE row at or below 0.16 is FAIL; "
                "PASS requires all 18 rows complete, with every source-off and ARM-only row at or "
                "below 0.16 and every bounded-active row above 0.16; missing/invalid rows without "
                "a valid counterexample are INCONCLUSIVE. Do not refit the threshold."),
            "stop_rule": "stop at the first failed row; no retry or replacement row",
            "source_gate_margin_after_go_us": 10_000,
            "arm_ack_to_go_max_ms": 1_000,
            "arm_lease_ms": 5_000,
            "bounded_pulse_ms": 30,
            "independent_sdk_deadline_ms": 100,
        },
        "randomization": {
            "seed_hex": seed_hex,
            "method": "seeded shuffle of the six condition permutations on Board C; fixed 5AA prefill; unique seeded 32-bit nonce per row",
            "block_order": [schedule[index * 3]["permutation"] for index in range(6)],
            "prefill_by_block": ["5AA"] * 6,
        },
        "schedule": schedule,
        "outputs": outputs,
        "restoration": {
            "restore_aliases": ["B", "C"],
            "install_target_aliases": ["B", "C"],
            "always_attempt_installed_targets_independently_on_exit": True,
            "exact_application_image_readback_required": True,
            "fresh_final_status_A_B_C_radio_off_required": True,
            "full_flash_restore": False,
        },
        "interpretation_limits": [
            "ARM enters WIFI_STA; ARM-only is not a verified RF-off or zero-emission sham.",
            "TX clock-disable call is reported as issued; independent TX-clock readback is unavailable.",
            "Peer RAW32 response is a relative code-domain observation, not calibrated RF output.",
            "The nominal sample rate is user-supplied and uncalibrated.",
            "This screen is one Board C session and does not establish independent temporal-session reproducibility.",
            "The fixed q=0.16 threshold has retrospective prior-art application to four prior Board C RAWBURST 0.1.9 source-off/active pairs (4/4 in each class); those pairs are not validation or fully unseen classifier evidence.",
            "PR #21 at 5de469a33e98cf71545f5971d90f3ce0a30f6c8f is unmerged cloud-only analysis; its 16/16 RAWBURST 0.1.8 A/C active/off pairs are prior art, not a temporal replicate.",
            "No claim of absolute frequency, power, spectrum, ambient-RF absence or compliance is supported.",
        ],
    }


def validate_plan(plan_path: Path, plan: dict[str, Any], *, repo_root: Path = ROOT) -> None:
    root = Path(repo_root).resolve()
    path = Path(plan_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration must be inside this repository") from exc
    if not path.is_file() or _read_json(path) != plan:
        raise ValueError("in-memory plan differs from the frozen plan file")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("expected a frozen NOT-RUN TX 0.1.21 preregistration")
    created = datetime.fromisoformat(str(plan["created_utc"]).replace("Z", "+00:00"))
    preflight_file = _repo_file(plan["preflight_collection"]["file"], root)
    rebuilt = build_plan(preflight_file.parent, seed_hex=plan["randomization"]["seed_hex"],
                         now_utc=created, repo_root=root)
    if rebuilt != plan:
        raise ValueError("plan differs from its pinned preflight, images, schedule or implementation sources")
    if path != _repo_file(plan["outputs"]["preregistration"], root):
        raise ValueError("preregistration path differs from the unique output path in the plan")
    rows = plan.get("schedule")
    identities = plan.get("device_scope", {}).get("usb_identity_sha256_by_alias", {})
    if rows != expected_schedule(plan["randomization"]["seed_hex"], identities):
        raise ValueError("frozen schedule differs from the seeded balanced design")


def write_plan(plan: dict[str, Any], *, repo_root: Path = ROOT) -> Path:
    root = Path(repo_root).resolve()
    output = _repo_file(plan["outputs"]["preregistration"], root) if (
        (root / plan["outputs"]["preregistration"]).is_file()) else (
        root / plan["outputs"]["preregistration"])
    try:
        output.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError("plan output must remain inside the repository") from exc
    if output.exists():
        raise FileExistsError(f"refusing to overwrite frozen plan: {output}")
    output.parent.mkdir(parents=True, exist_ok=False)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--seed", type=str.upper,
                        help="optional 64-bit uppercase hexadecimal randomization seed")
    args = parser.parse_args()
    seed = args.seed or secrets.token_hex(SEED_LENGTH // 2).upper()
    try:
        plan = build_plan(args.preflight_dir, seed_hex=seed)
        output = write_plan(plan)
        validate_plan(output, plan)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS", "schema": SCHEMA, "seed_hex": seed,
        "block_order": plan["randomization"]["block_order"],
        "prefill_by_block": plan["randomization"]["prefill_by_block"],
        "capture_count": len(plan["schedule"]),
        "bounded_active_events": plan["design"]["active_windows"],
        "preregistration": output.relative_to(ROOT).as_posix(),
        "sha256": _sha256(output),
        "physical_activity": False,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
