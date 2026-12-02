from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_ROOT = ROOT / "evidence" / "physical"
sys.path.insert(0, str(ROOT / "tools"))

import preregister_raw32_q_transfer as prereg  # noqa: E402

PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
PROFILES = {
    "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
    "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
    "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


@contextmanager
def _temporary_evidence_dir():
    with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
        path = Path(temporary)
        try:
            yield path
        finally:
            # Frozen plans deliberately become read-only. Clear that bit so
            # TemporaryDirectory can remove the fixture on Windows as well.
            for item in path.rglob("*"):
                if item.is_file():
                    try:
                        item.chmod(stat.S_IWRITE | stat.S_IREAD)
                    except OSError:
                        pass


def _write_preflight(root: Path, created_utc: datetime | None = None) -> Path:
    receipts: dict[str, str] = {}
    safe_off: dict[str, dict] = {}
    for alias in "ABC":
        firmware, version, cpu_mhz, baud = PROFILES[alias]
        receipts[alias] = f"board-{alias.lower()}.json"
        firmware_info = {
            "firmware": firmware,
            "version": version,
            "chip": "ESP8266EX",
            "flash_bytes": 4_194_304,
            "cpu_mhz": cpu_mhz,
            "channel": 0,
            "radio": "off",
        }
        if alias in "AC":
            firmware_info.update({"rx_pll_offset_units": 0, "map_safe": True})
        else:
            firmware_info.update({
                "tx_pll_offset_units": 0,
                "center_mhz": 0,
                "tone_gate_off_readback": True,
                "tx_clock_readback": False,
                "wifi_off_readback": True,
                "shutdown_checks_passed": True,
                "capabilities": "fixed-toneburst,rawburst-window",
            })
        receipt = {
            "result": "PASS",
            "device_alias": f"Board {alias}",
            "port": PORTS[alias],
            "usb_identity_sha256": IDENTITIES[alias],
            "capture_started": False,
            "rf_stimulus_used": False,
            "radio_off_verified": True,
            "host_serial": {"baud": baud, "format": "8N1"},
            "firmware": firmware_info,
        }
        (root / receipts[alias]).write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        safe_off[alias] = {
            "result": "PASS",
            "device_alias": f"Board {alias}",
            "port": PORTS[alias],
            "usb_identity_sha256": IDENTITIES[alias],
            "radio_off_verified": True,
        }

    collection = {
        "schema": "sdr8266-raw32-preflight-collection/1",
        "result": "PASS",
        "created_utc": (created_utc or datetime.now(timezone.utc)).isoformat(),
        "preflight_profiles_passed": True,
        "preflight_safe_off": safe_off,
        "all_devices_radio_off_verified": True,
        "selected_ports": PORTS,
        "usb_identity_sha256_by_alias": IDENTITIES,
        "receipts": receipts,
    }
    path = root / "collection.json"
    path.write_text(json.dumps(collection, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


class Raw32QTransferPreregistrationTests(unittest.TestCase):
    def test_pinned_sources_have_line_ending_stable_checkout_attributes(self) -> None:
        paths = [".gitattributes", *prereg.IMPLEMENTATION_FILES]
        for relative in sorted(set(paths)):
            completed = subprocess.run(
                ["git", "check-attr", "eol", "--", relative],
                cwd=ROOT, check=True, capture_output=True, text=True)
            self.assertEqual(completed.stdout.strip(), f"{relative}: eol: lf")

    def test_freeze_rejects_populated_output_directory(self) -> None:
        now = datetime.now(timezone.utc)
        with _temporary_evidence_dir() as evidence:
            preflight_dir = evidence / "preflight"
            preflight_dir.mkdir()
            collection_path = _write_preflight(preflight_dir, now)
            output_dir = evidence / "run"
            output_dir.mkdir()
            (output_dir / "unrelated.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "plan output directory must be empty"):
                prereg.freeze(output_dir / "preregistration.json", collection_path,
                              20261202, now_utc=now)

    def test_preflight_binds_all_boards_receipts_and_transient_ports(self) -> None:
        now = datetime.now(timezone.utc)
        with _temporary_evidence_dir() as evidence:
            collection_path = _write_preflight(evidence, now)
            preflight, bindings = prereg._validate_preflight(
                collection_path, now_utc=now)
            expected_collection_file = collection_path.relative_to(ROOT).as_posix()
            expected_board_hashes = {
                alias: _sha256(collection_path.parent / f"board-{alias.lower()}.json")
                for alias in "ABC"
            }

        self.assertEqual(set(preflight["boards"]), set("ABC"))
        self.assertTrue(preflight["ports_are_transient_locators"])
        self.assertEqual(preflight["age_seconds_at_freeze"], 0)
        self.assertEqual(bindings["collection"]["file"],
                         expected_collection_file)
        self.assertEqual(set(bindings["boards"]), set("ABC"))
        for alias in "ABC":
            self.assertEqual(preflight["boards"][alias]["port_at_preflight"], PORTS[alias])
            self.assertEqual(preflight["boards"][alias]["usb_identity_sha256"],
                             IDENTITIES[alias])
            self.assertEqual(bindings["boards"][alias]["sha256"],
                             expected_board_hashes[alias])

    def test_preflight_rejects_stale_collection(self) -> None:
        now = datetime.now(timezone.utc)
        with _temporary_evidence_dir() as evidence:
            collection_path = _write_preflight(evidence, now - timedelta(minutes=31))
            with self.assertRaisesRegex(ValueError, "at most 30 minutes old"):
                prereg._validate_preflight(collection_path, now_utc=now)

    def test_preflight_rejects_ambiguous_or_mismatched_identity_and_profile(self) -> None:
        now = datetime.now(timezone.utc)
        with _temporary_evidence_dir() as evidence:
            collection_path = _write_preflight(evidence, now)
            value = json.loads(collection_path.read_text(encoding="utf-8"))
            value["selected_ports"]["C"] = value["selected_ports"]["A"]
            collection_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "three distinct board ports"):
                prereg._validate_preflight(collection_path, now_utc=now)

        with _temporary_evidence_dir() as evidence:
            collection_path = _write_preflight(evidence, now)
            value = json.loads(collection_path.read_text(encoding="utf-8"))
            value["preflight_safe_off"]["B"]["usb_identity_sha256"] = "F" * 64
            collection_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "safe-off receipt differs"):
                prereg._validate_preflight(collection_path, now_utc=now)

        with _temporary_evidence_dir() as evidence:
            collection_path = _write_preflight(evidence, now)
            board_path = collection_path.parent / "board-a.json"
            value = json.loads(board_path.read_text(encoding="utf-8"))
            value["firmware"]["cpu_mhz"] = 160
            board_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "profile/identity/radio-off"):
                prereg._validate_preflight(collection_path, now_utc=now)

    def test_every_pinned_artifact_matches_its_build_receipt_and_specimen(self) -> None:
        artifacts = {key: prereg._build_artifact(key)
                     for key in prereg.ARTIFACT_SPECS}
        for key, (receipt_rel, image_rel, expected_specimen) in prereg.ARTIFACT_SPECS.items():
            with self.subTest(key=key):
                artifact = artifacts[key]
                self.assertEqual(artifact["specimen"], expected_specimen)
                self.assertEqual(artifact["receipt_file"], receipt_rel)
                self.assertEqual(artifact["image_file"], image_rel)
                self.assertEqual(artifact["image_sha256"], _sha256(ROOT / image_rel))
                receipt = json.loads((ROOT / receipt_rel).read_text(encoding="utf-8"))
                self.assertEqual(artifact["image_sha256"],
                                 receipt.get("artifact_sha256") or receipt.get("sha256"))
                self.assertEqual(artifact["image_bytes"],
                                 receipt.get("artifact_bytes") or receipt.get("bytes"))

    def test_target_build_sources_must_match_normalized_plan_hashes(self) -> None:
        artifacts = {
            "receiver_target": prereg._build_artifact("receiver_target"),
            "source_target": prereg._build_artifact("source_target"),
        }
        source_paths = (
            "specimens/rawburst019bankruntime/src/main.cpp",
            "specimens/rawburst019bankruntime/platformio.ini",
            "specimens/tx-burst-timing-0.1.24/src/main.cpp",
            "specimens/tx-burst-timing-0.1.24/platformio.ini",
        )
        hashes = {relative: prereg._sha256_text(ROOT / relative) for relative in source_paths}
        prereg._validate_target_receipts(artifacts, hashes)
        self.assertEqual(set(artifacts["receiver_target"]["build_source_sha256"]),
                         set(source_paths[:2]))
        self.assertEqual(set(artifacts["source_target"]["build_source_sha256"]),
                         set(source_paths[2:]))

        bad_hashes = dict(hashes)
        bad_hashes[source_paths[0]] = "0" * 64
        artifacts = {
            "receiver_target": prereg._build_artifact("receiver_target"),
            "source_target": prereg._build_artifact("source_target"),
        }
        with self.assertRaisesRegex(ValueError, "does not match the frozen target source"):
            prereg._validate_target_receipts(artifacts, bad_hashes)

    def test_restore_receipt_must_match_frozen_filename_and_profile(self) -> None:
        receipt_relative, image_relative, specimen = prereg.ARTIFACT_SPECS["restore_C"]
        source_receipt = json.loads((ROOT / receipt_relative).read_text(encoding="utf-8"))
        with _temporary_evidence_dir() as evidence:
            receipt_path = evidence / "restore-c.json"
            wrong_name = dict(source_receipt)
            wrong_name["firmware_file"] = "different-image.bin"
            receipt_path.write_text(json.dumps(wrong_name), encoding="utf-8")
            with patch.dict(prereg.ARTIFACT_SPECS, {
                    "restore_C": (receipt_path.relative_to(ROOT).as_posix(),
                                  image_relative, specimen)}):
                with self.assertRaisesRegex(ValueError, "firmware filename differs"):
                    prereg._build_artifact("restore_C")

            wrong_profile = json.loads(json.dumps(source_receipt))
            wrong_profile["settings"]["cpu_hz"] = "80000000L"
            receipt_path.write_text(json.dumps(wrong_profile), encoding="utf-8")
            with patch.dict(prereg.ARTIFACT_SPECS, {
                    "restore_C": (receipt_path.relative_to(ROOT).as_posix(),
                                  image_relative, specimen)}):
                with self.assertRaisesRegex(ValueError, "frozen ESP8266 profile"):
                    prereg._build_artifact("restore_C")

    def test_freeze_records_exact_schedule_profiles_limits_and_source_closure(self) -> None:
        now = datetime.now(timezone.utc)
        seed = 20261202
        with _temporary_evidence_dir() as evidence:
            # Keep the collection in a child directory so the plan output tree
            # stays clean and all output paths remain inside this evidence run.
            preflight_dir = evidence / "preflight"
            preflight_dir.mkdir()
            collection_path = _write_preflight(preflight_dir, now)
            plan_path = evidence / "plan" / "preregistration.json"
            plan = prereg.freeze(plan_path, collection_path, seed, now_utc=now)

            self.assertEqual(plan["schema"], prereg.PLAN_SCHEMA)
            self.assertEqual(plan["result"], "NOT-RUN")
            self.assertTrue(plan["immutability"]["exclusive_create"])
            self.assertTrue(plan["immutability"]["filesystem_read_only_after_freeze"])
            self.assertTrue(plan["immutability"]["mutating_the_plan_invalidates_the_experiment"])
            self.assertEqual(plan["schedule_seed"], seed)
            self.assertEqual(plan["schedule"], prereg.method.make_schedule(seed))
            prereg.method.validate_schedule(plan["schedule"], seed)
            self.assertEqual(len(plan["schedule"]), 24)
            for receiver in prereg.method.RECEIVERS:
                for condition in prereg.method.CONDITIONS:
                    self.assertEqual(sum(
                        row["receiver_alias"] == receiver and row["condition"] == condition
                        for row in plan["schedule"]), 4)

            self.assertEqual(plan["method"], {
                "module": "python/sdr8266/raw32_q_transfer.py",
                "schema": prereg.method.SCHEMA,
                "sample_words_per_bank": 2048,
                "metric": "TX021_Q_FULL_BANK_2048_V1",
                "metric_source": "python/sdr8266/raw32_bank_q.py:analyze_bank",
                "threshold": 0.16,
                "threshold_unit": "dimensionless full-bank code-domain RMS q",
                "classification": {
                    "bounded-active": "full_bank_q > 0.16",
                    "source-off": "full_bank_q <= 0.16",
                    "arm-only": "full_bank_q <= 0.16",
                },
                "scope": "whole-bank source association only; no row-to-RF or sample-clock timing claim",
            })
            self.assertEqual(plan["profiles"]["receiver"], {
                "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
                "cpu_mhz": 80, "baud": 115200, "channel": 1,
                "center_mhz": 2412, "rx_pll_offset_units": 0,
                "rows": 32, "words_per_row": 64, "words_per_bank": 2048,
                "first_row_us": 1000, "row_period_us": 3000,
                "max_row_lateness_us": 1000,
            })
            self.assertEqual(plan["profiles"]["source"], {
                "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
                "cpu_mhz": 80, "baud": 115200, "channel": 1,
                "center_mhz": 2412, "tone_k": 0, "ask_code": 63,
                "apwr_code": 32, "measured_rf_power": False,
                "event": "four 10 ms gate-on pulses; 70 ms epoch span; 40 ms aggregate gate-on",
                "max_event_span_ms": 70, "sdk_hard_gate_deadline_ms": 100,
                "max_per_event_gate_on_ms": 40, "max_events": 8,
                "max_total_gate_on_ms": 320, "max_gate_readback_lateness_us": 2000,
                "host_start_order": "TX START no earlier than 2 ms after host receives BANKSTART; readback ACK within 15 ms",
                "trace_required": "complete eight-edge trace and pattern-complete stop",
                "rf_edge_measured": False,
            })
            self.assertEqual(plan["independent_gates"]["clock_alignment"], "NOT-REQUIRED")
            self.assertIn("not a shared RF/sample clock", plan["clock_alignment_scope"])
            self.assertEqual(plan["implementation_file_sha256_semantics"],
                             prereg.IMPLEMENTATION_HASH_SEMANTICS)
            self.assertEqual(plan["implementation_file_sha256"].keys(),
                             set(prereg.IMPLEMENTATION_FILES))
            for relative, digest in plan["implementation_file_sha256"].items():
                self.assertEqual(digest, prereg._sha256_text(ROOT / relative), relative)
            self.assertEqual(plan["artifacts"]["restore_B"]["image_file"],
                             "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin")
            self.assertEqual(plan["artifacts"]["restore_C"]["image_file"],
                             "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin")
            self.assertEqual(plan["outputs"]["preregistration"],
                             plan_path.relative_to(ROOT).as_posix())
            self.assertEqual(plan_path.stat().st_mode & 0o222, 0)
            self.assertEqual(json.loads(plan_path.read_text(encoding="utf-8")), plan)

            frozen_bytes = plan_path.read_bytes()
            with self.assertRaises(FileExistsError):
                prereg.freeze(plan_path, collection_path, seed, now_utc=now)
            self.assertEqual(plan_path.read_bytes(), frozen_bytes)


if __name__ == "__main__":
    unittest.main()
