"""Describe component-code occupancy in fixed historical RAW32 and CAP20 cohorts."""

from __future__ import annotations

import hashlib
import json
import platform
import zlib
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import numpy as np

from .rawburst import decode_raw_burst


@dataclass(frozen=True)
class Cohort:
    name: str
    ledger: str
    sha256: str
    rows: int
    kind: str


BASE = "evidence/physical/"
READY = BASE + "rawburst-0.1.9-ready-go-20261201/"
COHORTS = (
    Cohort("C diagnostic", BASE + "rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json",
           "4E1FBEAB9AF9BCC28CC00A1632F65CA38F8F80438005DE21A156281B1F412AC1", 8, "raw32"),
    Cohort("Matched A/C v2", BASE + "rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/run-order.json",
           "95D890F10D1BA5BB39F59CED6166291D26497B167D2C52A4061456CF199DB5FA", 8, "raw32"),
    Cohort("READY/GO attempt 02 partial", READY + "attempt-02/run/run-order.json",
           "0689E67CDA2364FA7FB69E4FF713CC9F0D495D05794459CBF5D2700D9D2514E7", 1, "partial"),
    Cohort("READY/GO attempt 03 partial", READY + "attempt-03/run/run-order.json",
           "78FA510F4E49713F4A672FED51B435CDD307AC04E7C79A5C072A8237FC97CEC8", 1, "partial"),
    Cohort("Matched A/C CAP20", BASE + "esp8266-matched-rx-replication-20261130/run-001/run-order.json",
           "EA4FE5542D3BCDEAD0094F229B32799C559E7C08FE534A331CDBB79DD98B3831", 56, "matched"),
    Cohort("ASK/OOK CAP20", BASE + "rx/rawburst-asklevel-controlled-20261129T2105Z/scan-run.json",
           "99DA767E1024C5E9F12FDB69A9E8404588592E423C272FE1C500B7BDD3C46895", 48, "ask"),
)

# The older ASK ledger records only payload hashes. Pin the 48 capture-receipt
# hashes as SHA256 over concatenated binary SHA256 values in capture_index order.
ASK_SIDECAR_SET = "72162139BEC44B67DE497819535E65C061F37B4B2106BB0B897E03EC803A6B4C"
ASK_PLAN = "7A538804B890004456292DAB786175CBBFAB25DAD7B6042DC88F462B849065E6"


def _hash(data):
    return hashlib.sha256(data).hexdigest().upper()


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return _hash(text.encode("utf-8"))


def _relative_name(root, path):
    """Return a repository-relative name despite Windows short/long path aliases."""
    root = Path(root).resolve()
    current = Path(path).resolve()
    parts = []
    while True:
        try:
            if current.samefile(root):
                return Path(*reversed(parts)).as_posix()
        except OSError:
            pass
        parent = current.parent
        if parent == current:
            break
        parts.append(current.name)
        current = parent
    raise ValueError(f"file outside evidence root: {path}")


def _path(root, name):
    root = Path(root).resolve()
    relative = Path(name)
    if relative.is_absolute() or relative.drive or relative.root:
        raise ValueError(f"file outside evidence root: {name}")
    path = (root / relative).resolve()
    _relative_name(root, path)
    return path


def _verified(path, expected):
    data = path.read_bytes()
    if _hash(data) != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return data


def code_occupancy(payload: bytes, count: int, encoding: str) -> dict:
    """Count at the observed inner boundary while preserving all signed ten-bit codes."""
    iq, _ = decode_raw_burst(payload, count, encoding)
    codes = np.column_stack((iq.real * 512, -iq.imag * 512)).astype(np.int16)
    inner = (codes == -256) | (codes == 255)
    return {
        "samples": count, "components": 2 * count,
        "component_ranges_A_B": [[int(col.min()), int(col.max())] for col in codes.T],
        "minus_256_by_A_B": (codes == -256).sum(axis=0).tolist(),
        "plus_255_by_A_B": (codes == 255).sum(axis=0).tolist(),
        "inner_endpoint_components": int(inner.sum()),
        "samples_with_either_at_inner_endpoint": int(inner.any(axis=1).sum()),
        "samples_with_both_at_inner_endpoint": int(inner.all(axis=1).sum()),
        "outside_inner_interval_components": int(((codes < -256) | (codes > 255)).sum()),
        "encoded_endpoint_components": int(((codes == -512) | (codes == 511)).sum()),
    }


def _read_rows(spec, ledger):
    if spec.kind == "partial":
        if ledger["result"] != "FAIL" or ledger["captures"] or ledger["completed_sequence_count"] != 0:
            raise ValueError("expected an unaccepted partial row from a failed run")
        failure = ledger["failure"]
        records = [{**failure["preserved_partial_evidence"], **{
            k: failure[k] for k in ("receiver_alias", "sequence", "source_mode")}}]
    else:
        records = ledger["sequence" if spec.kind == "ask" else "captures"]
    if len(records) != spec.rows:
        raise ValueError(f"missing or extra rows in {spec.name}: expected {spec.rows}, found {len(records)}")
    index = {"ask": "capture_index", "matched": "sequence_index"}.get(spec.kind, "sequence")
    if [r[index] for r in records] != list(range(1, spec.rows + 1)):
        raise ValueError(f"incomplete or unordered ledger in {spec.name}")
    return records


def _audit_cohort(root, spec):
    ledger_path = _path(root, spec.ledger)
    ledger = json.loads(_verified(ledger_path, spec.sha256))
    rows = _read_rows(spec, ledger)
    plan_name = ledger["preregistration" if spec.kind == "matched" else "preregistration_file"]
    plan_hash = ASK_PLAN if spec.kind == "ask" else ledger["preregistration_sha256"]
    _verified(_path(root, plan_name), plan_hash)
    if spec.kind == "ask":
        receipt_hashes = [_hash(_path(root, row["capture_receipt_file"]).read_bytes()) for row in rows]
        if _hash(b"".join(bytes.fromhex(h) for h in receipt_hashes)) != ASK_SIDECAR_SET:
            raise ValueError("ASK capture receipt set SHA-256 mismatch")
    else:
        receipt_hashes = [row["capture_receipt_sha256"] for row in rows]

    report_rows = []
    seen = set()
    for number, (row, receipt_hash) in enumerate(zip(rows, receipt_hashes), 1):
        raw = spec.kind in ("raw32", "partial")
        folder = ledger_path.parent if raw else root
        payload_path = _path(folder, row["capture_file" if spec.kind == "ask" else "payload_file"])
        receipt_path = _path(folder, row["capture_receipt_file"])
        if str(receipt_path) != str(payload_path) + ".capture.json" or payload_path in seen:
            raise ValueError(f"repeated path or mismatched adjacent sidecar at row {number}")
        seen.add(payload_path)
        payload = _verified(payload_path, row["payload_sha256"])
        receipt = json.loads(_verified(receipt_path, receipt_hash))
        if (receipt["payload_sha256"] != row["payload_sha256"] or receipt["payload_bytes"] != len(payload)
                or receipt["sample_count"] != 2048 or receipt["result"] != "PASS"
                or receipt["radio_state_after_capture"] != "off"
                or receipt["encoding"] != ("raw32-le-u32" if raw else "cap20-lsb-first-signed-10-bit-A-B")):
            raise ValueError(f"capture receipt identity mismatch: {receipt_path}")
        if raw or spec.kind == "matched":
            crc = f"{zlib.crc32(payload):08X}"
            if crc != receipt["payload_crc32_expected"] or crc != receipt["payload_crc32_actual"]:
                raise ValueError(f"capture CRC-32 mismatch: {payload_path}")
        source = row["source_mode" if raw else ("state" if spec.kind == "ask" else "condition")]
        receiver = row["receiver_alias"] if raw else ("B" if spec.kind == "ask" else row["receiver"])
        if spec.kind != "ask" and receipt.get("source_off_control", False) is not (source in ("source_off", "source-off")):
            raise ValueError(f"source-state mismatch: {receipt_path}")
        evidence = {}
        if spec.kind == "matched":
            for key in ("source_status_preflight", "source_status_postflight"):
                _verified(_path(root, row[key]), row[key + "_sha256"])
                evidence[key] = {"path": row[key], "sha256": row[key + "_sha256"]}
        report_rows.append({
            "index": number, "receiver_alias": receiver, "source_mode": source,
            "payload": {"path": _relative_name(root, payload_path), "sha256": row["payload_sha256"]},
            "capture_receipt": {"path": _relative_name(root, receipt_path), "sha256": receipt_hash},
            **evidence,
            **code_occupancy(payload, receipt["sample_count"], "raw32" if raw else "cap20"),
        })

    by_mode = defaultdict(list)
    for row in report_rows:
        by_mode[row["source_mode"]].append(row)
    summaries = {}
    for mode, group in sorted(by_mode.items()):
        summaries[mode] = {
            "capture_rows": len(group),
            "rows_with_inner_endpoint": sum(r["inner_endpoint_components"] > 0 for r in group),
            "component_denominator": sum(r["components"] for r in group),
            "inner_endpoint_components": sum(r["inner_endpoint_components"] for r in group),
            "outside_inner_interval_components": sum(r["outside_inner_interval_components"] for r in group),
            "median_per_row_inner_endpoint_component_fraction": median(
                r["inner_endpoint_components"] / r["components"] for r in group),
        }
    return {
        "name": spec.name, "ledger": {"path": spec.ledger, "sha256": spec.sha256},
        "preregistration": {"path": plan_name, "sha256": plan_hash},
        "parent_run_result": ledger["result"], "parent_failure": (
            ledger["failure"]["message"] if spec.kind == "partial" else None),
        "preserved_unaccepted_capture": spec.kind == "partial", "row_denominator": spec.rows,
        "source_modes": summaries, "rows": report_rows,
    }


def audit_corpus(repo_root: Path) -> dict:
    root = repo_root.resolve()
    cohorts = [_audit_cohort(root, spec) for spec in COHORTS]
    module_path = Path(__file__).resolve()
    cli_path = root / "tools/analyze_rawburst019_endpoint_corpus.py"
    return {
        "schema": "sdr8266-rawburst-endpoint-corpus/1", "claim_class": "DESCRIPTIVE_POSTHOC",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "runtime": {"python": platform.python_version(), "os": platform.platform()},
        "generator_sources": [
            {"path": _relative_name(root, module_path),
             "sha256_lf_normalized": _source_hash(module_path)},
            {"path": _relative_name(root, cli_path),
             "sha256_lf_normalized": _source_hash(cli_path)},
        ],
        "signed_field_range": [-512, 511], "observed_inner_interval": [-256, 255],
        "method": "Counts use the signed 10-bit A and B fields for both payload encodings. "
                  "Upper RAW32 bits are opaque. Source modes follow each pinned ledger. "
                  "OOK off labels denote scheduled symbols within a running frame.",
        "interpretation": "Code occupancy describes these saved samples. The physical origin of the boundaries is unknown.",
        "row_denominator": sum(c["row_denominator"] for c in cohorts), "cohorts": cohorts,
    }
