#!/usr/bin/env python3
"""Restore Boards A/C to their exact preflight images after the 0.1.8 screen."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _hash, _install_image, _read_json, _repo_file, _source_status, _write_json,
)
from install_rawburst018_prefill_receivers import (  # noqa: E402
    _identities, _ports, _receiver_status, _safe_final, _validate_preregistration,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402


def _repository_path(path: Path, label: str) -> Path:
    """Resolve one evidence path and reject anything outside the checkout."""
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def restore(preregistration: Path, installation_receipt: Path,
            run_order_path: Path | None, output: Path) -> dict[str, Any]:
    # Validate every path before identity enumeration or any serial operation.
    preregistration = _repository_path(preregistration, "preregistration")
    installation_receipt = _repository_path(
        installation_receipt, "installation receipt")
    if run_order_path is not None:
        run_order_path = _repository_path(run_order_path, "run-order receipt")
    output = _repository_path(output, "restoration receipt")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite restoration receipt: {output}")
    plan = _read_json(preregistration)
    install = _read_json(installation_receipt)
    if (plan.get("schema") != "sdr8266-rawburst018-prefill-preregistration/1" or
            plan.get("result") != "NOT-RUN"):
        raise ValueError("restoration requires the frozen 0.1.8 NOT-RUN preregistration")
    _validate_preregistration(preregistration, plan, check_live_identities=False)
    identities, ports = _identities(plan), _ports(plan)
    if (install.get("schema") != "sdr8266-rawburst018-prefill-installation/1" or
            install.get("preregistration_sha256") != _hash(preregistration) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("target_image_sha256") != plan["target_image_sha256"]):
        raise ValueError("installation receipt does not bind the frozen plan and device map")
    if run_order_path is not None:
        run_order = _read_json(run_order_path)
        if (run_order.get("schema") != "sdr8266-rawburst018-prefill-run-order/1" or
                run_order.get("preregistration_sha256") != _hash(preregistration) or
                run_order.get("installation_receipt_sha256") != _hash(installation_receipt) or
                run_order.get("usb_identity_sha256_by_alias") != identities):
            raise ValueError("run-order receipt does not bind the frozen plan and installation")
    else:
        run_order = None
    steps: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for alias in ("A", "C"):
        try:
            validate_candidate_fingerprint(ports[alias], identities[alias])
            artifact = plan["artifacts"][f"restore_{alias}"]
            flash = _install_image(ports[alias], artifact, identities[alias])
            expected = plan["receiver_profiles_before_install"][alias]
            status = _receiver_status(
                alias, ports[alias], identities[alias],
                version=expected["version"], baud=expected["baud"])
            steps.append({"sequence": len(steps) + 1, "board_alias": alias,
                          "port": ports[alias],
                          "usb_identity_sha256": identities[alias],
                          "image_file": artifact["image_file"],
                          "image_sha256": artifact["image_sha256"],
                          "flash": flash, "post_restore_status": status,
                          "result": "PASS"})
        except (Exception, KeyboardInterrupt) as exc:
            failures.append({"board_alias": alias, "type": type(exc).__name__,
                             "message": str(exc)})
            steps.append({"sequence": len(steps) + 1, "board_alias": alias,
                          "port": ports[alias],
                          "usb_identity_sha256": identities[alias],
                          "result": "FAIL",
                          "failure": {"type": type(exc).__name__, "message": str(exc)}})

    final = _safe_final(ports, identities)
    restored_profiles = True
    for alias in ("A", "C"):
        expected = plan["receiver_profiles_before_install"][alias]
        info = final.get(alias, {}).get("firmware", {})
        restored_profiles &= (
            final.get(alias, {}).get("radio_off_verified") is True and
            info.get("version") == expected["version"] and
            info.get("cpu_mhz") == expected["cpu_mhz"] and
            final[alias].get("host_baud") == expected["baud"])
    safe_off = all(final.get(alias, {}).get("radio_off_verified") is True
                   and final.get(alias, {}).get("device_alias") == f"Board {alias}"
                   and final.get(alias, {}).get("port") == ports[alias]
                   and final.get(alias, {}).get("usb_identity_sha256") == identities[alias]
                   for alias in "ABC")
    restoration_gates_pass = (
        len(steps) == 2 and not failures and restored_profiles and safe_off)
    run_complete = (
        run_order_path is not None and
        run_order is not None and
        run_order.get("result") == "PASS" and
        run_order.get("completed_sequence_count") == 32 and
        run_order.get("all_devices_radio_off_verified") is True)
    result = ("PASS" if restoration_gates_pass and run_complete else
              "RESTORED-UNVERIFIED" if restoration_gates_pass else "FAIL")
    receipt: dict[str, Any] = {
        "schema": "sdr8266-rawburst018-prefill-restoration/1",
        "mission": "SDR8266-RX-001", "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.resolve().relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_receipt_file": installation_receipt.resolve().relative_to(ROOT).as_posix(),
        "installation_receipt_sha256": _hash(installation_receipt),
        "run_order_file": (run_order_path.resolve().relative_to(ROOT).as_posix()
                            if run_order_path else None),
        "run_order_sha256": _hash(run_order_path) if run_order_path else None,
        "restoration_mode": "full-run" if run_complete else "recovery-without-complete-run-order",
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "restoration_order": ["A", "C"], "steps": steps,
        "restored_profiles_verified": bool(restored_profiles),
        "final_safe_off_status": final,
        "all_devices_radio_off_verified": bool(safe_off),
        "failure": failures or None,
        "scope": "Write/readback and fresh status validation of the exact preregistered A/C app images; Board B received status/ESTOP safe-off only.",
    }
    _write_json(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--run-order", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = restore(args.preregistration, args.installation_receipt,
                          args.run_order, args.output)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
