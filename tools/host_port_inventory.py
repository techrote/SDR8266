#!/usr/bin/env python3
"""Write a passive, present-only Windows Ports-class inventory receipt."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.host_port_inventory import (  # noqa: E402
    HostPortInventoryError,
    create_inventory_receipt,
)


EVIDENCE_ROOT = ROOT / "evidence" / "physical" / "receiver-inference-002"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help=(
            "new JSON receipt path inside evidence/physical/receiver-inference-002; "
            "the parent directory must already exist"
        ),
    )
    args = parser.parse_args(argv)
    try:
        path, receipt = create_inventory_receipt(
            args.output,
            evidence_root=EVIDENCE_ROOT,
            repo_root=ROOT,
        )
    except HostPortInventoryError as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS",
        "receipt": path.relative_to(ROOT).as_posix(),
        "present_ports": len(receipt["ports"]),
        "ch340_candidates": len(receipt["ch340_candidate_ports"]),
        "excluded_s3_class": len(receipt["excluded_s3_ports"]),
        "serial_endpoints_opened": False,
        "rf_command_sent": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
