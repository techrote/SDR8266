from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_raw32_pulse_envelope as prereg  # noqa: E402


PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
PROFILES = {
    "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
    "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
    "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
}


def _write_preflight(root: Path) -> Path:
    receipts = {}
    safe_off = {}
    for alias in "ABC":
        firmware, version, cpu_mhz, baud = PROFILES[alias]
        receipts[alias] = f"board-{alias.lower()}.json"
        (root / receipts[alias]).write_text(json.dumps({
            "result": "PASS",
            "device_alias": f"Board {alias}",
            "port": PORTS[alias],
            "usb_identity_sha256": IDENTITIES[alias],
            "capture_started": False,
            "rf_stimulus_used": False,
            "host_serial": {"baud": baud},
            "firmware": {
                "firmware": firmware,
                "version": version,
                "chip": "ESP8266EX",
                "flash_bytes": 4_194_304,
                "cpu_mhz": cpu_mhz,
                "radio": "off",
            },
        }), encoding="utf-8")
        safe_off[alias] = {
            "result": "PASS",
            "port": PORTS[alias],
            "usb_identity_sha256": IDENTITIES[alias],
            "radio_off_verified": True,
        }
    collection = {
        "schema": "sdr8266-raw32-preflight-collection/1",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preflight_profiles_passed": True,
        "preflight_safe_off": safe_off,
        "all_devices_radio_off_verified": True,
        "selected_ports": PORTS,
        "usb_identity_sha256_by_alias": IDENTITIES,
        "receipts": receipts,
    }
    path = root / "collection.json"
    path.write_text(json.dumps(collection), encoding="utf-8")
    return path


class PulseEnvelopePreflightTests(unittest.TestCase):
    def test_accepts_current_collection_safe_off_contract(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = _write_preflight(Path(temporary))
            collection, bindings = prereg._preflight(collection_path)

        self.assertEqual(set(collection["aliases"]), set("ABC"))
        self.assertEqual(bindings["collection"]["file"],
                         collection_path.relative_to(ROOT).as_posix())
        self.assertEqual(bindings["boards"]["B"]["file"],
                         (collection_path.parent / "board-b.json").relative_to(ROOT).as_posix())

    def test_rejects_mismatched_per_board_safe_off_identity(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = _write_preflight(Path(temporary))
            value = json.loads(collection_path.read_text(encoding="utf-8"))
            value["preflight_safe_off"]["C"]["usb_identity_sha256"] = "F" * 64
            collection_path.write_text(json.dumps(value), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Board C final safe-off receipt"):
                prereg._preflight(collection_path)

    def test_rejects_mismatched_per_board_safe_off_port(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = _write_preflight(Path(temporary))
            value = json.loads(collection_path.read_text(encoding="utf-8"))
            value["preflight_safe_off"]["A"]["port"] = "COM28"
            collection_path.write_text(json.dumps(value), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Board A final safe-off receipt"):
                prereg._preflight(collection_path)

    def test_rejects_stale_collection(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = _write_preflight(Path(temporary))
            value = json.loads(collection_path.read_text(encoding="utf-8"))
            value["created_utc"] = (datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat()
            collection_path.write_text(json.dumps(value), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "no more than 30 minutes old"):
                prereg._preflight(collection_path)


if __name__ == "__main__":
    unittest.main()
