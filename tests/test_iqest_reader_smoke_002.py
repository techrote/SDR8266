from __future__ import annotations

import copy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from tools import finalize_iqest_reader_smoke_002 as finalizer
from tools import qualify_iqest_reader_smoke_002 as smoke


def _timed_capture() -> dict:
    return {
        "measurements": {
            "capture_acceptance_state": "accepted",
            "rx_begin_received": True,
            "host_capture_timing": {
                "clock_domain": "host time.perf_counter_ns; serial API and host-read observations",
                "timestamps_are_wire_times": False,
                "capture_request_write_api_start_perf_counter_ns": 1_000,
                "capture_request_write_api_return_perf_counter_ns": 2_000,
                "rx_accept_line_complete_perf_counter_ns": 1_500,
                "rx_begin_first_byte_read_perf_counter_ns": 2_500,
                "rx_begin_line_complete_perf_counter_ns": 3_000,
            },
        },
    }


def _safe_tx_status() -> dict:
    return {
        "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "cpu_mhz": 80, "radio": "off",
        "tx_window_ms": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }


def _baseline(ports: dict[str, str]) -> dict:
    a = {"chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
         "firmware": "sdr8266-rawburst", "version": "0.1.3", "cpu_mhz": 80,
         "radio": "off"}
    c = {"chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
         "firmware": "sdr8266-rawburst", "version": "0.1.5", "cpu_mhz": 160,
         "serial_baud": 460800, "radio": "off", "map_safe": True}
    statuses = {"Board A": a, "Board B": _safe_tx_status(), "Board C": c}
    ba = {
        "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": a["firmware"], "version": a["version"], "cpu_mhz": 80,
        "radio": "off",
    }
    bb = _safe_tx_status()
    bc = c
    return {
        "schema": "sdr8266-e4-board-c-v2-identity-preflight-v1",
        "result": "PASS", "serial_accessed": True,
        "ports_by_board": ports,
        "completed_utc": "2026-12-05T00:00:00Z",
        "physical_operations": {"flash_write": False},
        "devices_by_board": {
            board: {
                "port_locator": ports[board], "status_result": "PASS",
                "radio_off_verified": True,
                "host_baud": {"Board A": 115200, "Board B": 115200, "Board C": 460800}[board],
                "commands_attempted": (["INFO", "TX GATE?"] if board == "Board B" else ["INFO?"]),
                **({"gate_response": "TG 0 0 0 0"} if board == "Board B" else {}),
                "firmware_status": {"Board A": ba, "Board B": bb, "Board C": bc}[board],
            }
            for board in ("Board A", "Board B", "Board C")
        },
    }


def _candidate_preflight(ports: dict[str, str]) -> dict:
    baseline = _baseline(ports)
    source = baseline["devices_by_board"]["Board B"]
    receiver = {
        "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": "sdr8266-rx-iqest", "version": "0.2.2-rawreg",
        "cpu_mhz": 160, "serial_baud": 115200, "radio": "off",
        "raw_register_capture_supported": True, "raw_register_output_limit": 64,
        "raw_register_record_bytes": 12, "rawreg_accept_ccount_supported": True,
        "rawreg_accept_ack_supported": True,
    }
    board_a = baseline["devices_by_board"]["Board A"]
    return {
        "schema": "sdr8266-iqest-source-association-preflight-v1",
        "result": "PASS", "s3_endpoints_opened": False,
        "ports_by_board": ports,
        "devices_by_board": {
            "Board A": board_a,
            "Board B": source,
            "Board C": {
                "port_locator": ports["Board C"], "radio_off_verified": True,
                "firmware_status": receiver,
            },
        },
    }


def _restoration_and_state(session: dict, ports: dict[str, str], role_sha: str,
                           now: datetime) -> tuple[dict, dict]:
    stamp = now.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    source_off_devices = {
        "Board A": {
            "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
            "firmware": "sdr8266-rawburst", "version": "0.1.3",
            "cpu_mhz": 80, "radio": "off",
        },
        "Board B": _safe_tx_status(),
    }
    flash = {"identity_preflight_sha256": "B" * 64}
    restoration = {
        "schema": finalizer.RESTORE_SCHEMA, "result": "PASS",
        "completed_utc": stamp, "radio_off_verified": True,
        "restore_firmware": "sdr8266-rawburst 0.1.5",
        "restore_cpu_mhz": 160, "restore_serial_baud": 460800,
        "restore_flash_bytes": 4 * 1024 * 1024,
        "write_flash_result": "PASS", "readback_result": "PASS",
        "restore_image_bytes": 284288,
        "restore_image_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
        "readback_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
        "rom_identity_match": "PASS", "port": ports["Board C"],
        "board": "Board C/right Wemos D1 mini",
        "candidate_image_sha256": session["candidate_image_sha256"],
        "candidate_flash_receipt_sha256": session["candidate_flash_receipt_sha256"],
        "candidate_build_receipt_sha256": session["build_receipt_sha256"],
        "candidate_role_preflight_sha256": role_sha,
        "preflight_sha256": flash["identity_preflight_sha256"],
        "prewrite_source_off_check": {
            "result": "PASS", "ports_by_board": ports,
            "devices_by_board": source_off_devices,
            "board_b_gate_response": "TG 0 0 0 0",
        },
    }
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    devices = {}
    for board, (firmware, version, cpu, baud) in profiles.items():
        status = {
            "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
            "firmware": firmware, "version": version, "cpu_mhz": cpu,
            "radio": "off", "serial_baud": baud,
        }
        if board == "Board B":
            status.update(_safe_tx_status())
        devices[board] = {
            "port_locator": ports[board], "status_result": "PASS",
            "radio_off_verified": True, "host_baud": baud,
            "firmware_status": status,
        }
    state = {
        "schema": parent_schema(), "result": "PASS",
        "ports_by_board": ports, "serial_accessed": True,
        "completed_utc": (now + timedelta(seconds=1)).astimezone(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z"),
        "devices_by_board": devices,
    }
    return restoration, state


def parent_schema() -> str:
    from tools import finalize_iqest_command_accept_timing as parent_finalizer
    return parent_finalizer.RESTORED_STATE_SCHEMA


class IQestReaderSmoke002Tests(unittest.TestCase):
    def test_rejects_known_s3_and_unmatched_esp32_ports_before_serial_access(self) -> None:
        for bad_port in ("COM16", "COM27", "COM28"):
            with self.subTest(port=bad_port), self.assertRaisesRegex(ValueError, "outside this ESP8266"):
                smoke._validate_ports(bad_port, "COM12", "COM24")

    def test_explicit_distinct_esp8266_locators_are_accepted_by_syntax_gate(self) -> None:
        self.assertEqual(smoke._validate_ports("COM21", "COM12", "COM24"), {
            "Board A": "COM21", "Board B": "COM12", "Board C": "COM24",
        })

    def test_preflash_baseline_requires_exact_a_b_c_restoration_profiles(self) -> None:
        ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        baseline = _baseline(ports)
        self.assertNotIn("serial_baud", baseline["devices_by_board"]["Board A"]["firmware_status"])
        self.assertNotIn("serial_baud", baseline["devices_by_board"]["Board B"]["firmware_status"])
        self.assertEqual(baseline["devices_by_board"]["Board C"]["firmware_status"]["serial_baud"], 460800)
        self.assertEqual(smoke._check_baseline_preflight(baseline, ports), [])
        mutations = (
            ("Board A host baud", lambda value: value["devices_by_board"]["Board A"].__setitem__(
                "host_baud", 460800)),
            ("Board B host baud", lambda value: value["devices_by_board"]["Board B"].__setitem__(
                "host_baud", 460800)),
            ("Board C host baud", lambda value: value["devices_by_board"]["Board C"].__setitem__(
                "host_baud", 115200)),
            ("Board A unexpected INFO baud", lambda value: value["devices_by_board"]["Board A"][
                "firmware_status"].__setitem__("serial_baud", 115200)),
            ("Board B unexpected INFO baud", lambda value: value["devices_by_board"]["Board B"][
                "firmware_status"].__setitem__("serial_baud", 115200)),
            ("Board C INFO baud", lambda value: value["devices_by_board"]["Board C"][
                "firmware_status"].__setitem__("serial_baud", 115200)),
            ("Board B version", lambda value: value["devices_by_board"]["Board B"][
                "firmware_status"].__setitem__("version", "0.1.19")),
            ("Board B gate", lambda value: value["devices_by_board"]["Board B"].__setitem__(
                "gate_response", "TG 0 0 0 0 0")),
            ("Board B gate query missing", lambda value: value["devices_by_board"]["Board B"][
                "commands_attempted"].remove("TX GATE?")),
            ("Board B gate query out of order", lambda value: value["devices_by_board"]["Board B"].__setitem__(
                "commands_attempted", ["TX GATE?", "INFO"])),
            ("Board B window", lambda value: value["devices_by_board"]["Board B"][
                "firmware_status"].__setitem__("tx_window_ms", 100)),
            ("Board C image role", lambda value: value["devices_by_board"]["Board C"][
                "firmware_status"].__setitem__("version", "0.2.2-rawreg")),
            ("source radio", lambda value: value["devices_by_board"]["Board B"][
                "firmware_status"].__setitem__("radio", "on")),
        )
        for label, mutate in mutations:
            with self.subTest(label=label):
                changed = copy.deepcopy(baseline)
                mutate(changed)
                self.assertTrue(smoke._check_baseline_preflight(changed, ports))

    def test_candidate_preflight_rejects_tx_019_even_if_other_off_fields_pass(self) -> None:
        ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        candidate = _candidate_preflight(ports)
        self.assertEqual(smoke._check_candidate_preflight_018(candidate, ports), [])
        changed = copy.deepcopy(candidate)
        changed["devices_by_board"]["Board B"]["firmware_status"]["version"] = "0.1.19"
        problems = smoke._check_candidate_preflight_018(changed, ports)
        self.assertTrue(problems)
        self.assertTrue(any("0.1.18" in problem for problem in problems))

    def test_plan_pins_source_off_one_shot_and_r5_endpoints(self) -> None:
        plan, digest = smoke._validate_plan()
        self.assertEqual(digest, smoke.PLAN_SHA256)
        self.assertEqual(plan["candidate"]["source_commit_at_build"],
                         smoke.protocol_freeze.BUILD_SOURCE_COMMIT)
        self.assertEqual(plan["candidate"]["host_reader_source_sha256"],
                         smoke.protocol_freeze.HOST_READER_SOURCE_SHA256)
        self.assertEqual(plan["candidate"]["host_reader_test_source_commit"],
                         smoke.protocol_freeze.HOST_READER_TEST_COMMIT)
        self.assertEqual(plan["candidate"]["host_reader_test_sha256"],
                         smoke.protocol_freeze.HOST_READER_TEST_SHA256)
        frozen_status = plan["candidate"]["host_execution_source_status_at_plan_freeze"]
        self.assertIn(frozen_status, {"INTEGRATED", "NOT-INTEGRATED"})
        live_status = "NOT-INTEGRATED" if frozen_status == "INTEGRATED" else "INTEGRATED"
        with patch.object(smoke.protocol_freeze, "host_execution_source_status",
                          return_value={"status": live_status}):
            plan_with_different_live_status, digest_with_different_live_status = smoke._validate_plan()
        self.assertEqual(plan_with_different_live_status["candidate"][
            "host_execution_source_status_at_plan_freeze"], frozen_status)
        self.assertEqual(digest_with_different_live_status, digest)
        self.assertEqual(plan["capture"]["count"], 1)
        self.assertEqual(plan["host_timing_gates"]["rx_accept_endpoint"]["limit_ns"], 200_000_000)
        self.assertEqual(plan["host_timing_gates"]["r5_rx_begin_endpoint"]["limit_ns"], 200_000_000)
        self.assertEqual(plan["host_timing_gates"]["active_source_transfer_gate"]["result_for_this_source_off_smoke"],
                         "NOT-TESTED; no TX START is issued")
        self.assertIn("KeyboardInterrupt",
                      plan["capture"]["keyboard_interrupt_partial_artifact"])
        self.assertEqual(plan["execution_readiness"]["status"], "NOT-READY")
        self.assertTrue(any("ef84a744" in reason
                            for reason in plan["execution_readiness"]["reasons"]))

    def test_committed_source_guard_fails_closed_when_required_blobs_are_missing(self) -> None:
        with self.assertRaisesRegex(ValueError, "not integrated into execution HEAD"):
            smoke._require_pinned_source_commits_in_head(
                head=smoke.protocol_freeze.BASE_COMMIT,
            )

    def test_ack_and_r5_header_endpoints_pass_at_their_independent_boundaries(self) -> None:
        capture = _timed_capture()
        timing = capture["measurements"]["host_capture_timing"]
        timing["rx_accept_line_complete_perf_counter_ns"] = (
            timing["capture_request_write_api_start_perf_counter_ns"] + 200_000_000
        )
        timing["rx_begin_line_complete_perf_counter_ns"] = (
            timing["capture_request_write_api_return_perf_counter_ns"] + 200_000_000
        )
        gates, problems = smoke._validate_timing_gates(capture)
        self.assertEqual(problems, [])
        self.assertEqual(gates["rx_accept_endpoint"]["result"], "PASS")
        self.assertEqual(gates["rx_accept_endpoint"]["elapsed_ns"], 200_000_000)
        self.assertEqual(gates["r5_rx_begin_endpoint"]["result"], "PASS")
        self.assertEqual(gates["r5_rx_begin_endpoint"]["elapsed_ns"], 200_000_000)
        self.assertEqual(gates["active_tx_start_to_capture_return"],
                         "NOT-TESTED; no TX START was issued")

    def test_ack_gate_fails_independently_without_weakening_r5_header_gate(self) -> None:
        capture = _timed_capture()
        timing = capture["measurements"]["host_capture_timing"]
        timing["rx_accept_line_complete_perf_counter_ns"] = (
            timing["capture_request_write_api_start_perf_counter_ns"] + 200_000_001
        )
        gates, problems = smoke._validate_timing_gates(capture)
        self.assertEqual(gates["rx_accept_endpoint"]["result"], "FAIL")
        self.assertEqual(gates["r5_rx_begin_endpoint"]["result"], "PASS")
        self.assertTrue(any("RX_ACCEPT-complete" in item for item in problems))

    def test_r5_header_gate_fails_independently_without_changing_ack_gate(self) -> None:
        capture = _timed_capture()
        timing = capture["measurements"]["host_capture_timing"]
        timing["rx_begin_line_complete_perf_counter_ns"] = (
            timing["capture_request_write_api_return_perf_counter_ns"] + 200_000_001
        )
        gates, problems = smoke._validate_timing_gates(capture)
        self.assertEqual(gates["rx_accept_endpoint"]["result"], "PASS")
        self.assertEqual(gates["r5_rx_begin_endpoint"]["result"], "FAIL")
        self.assertTrue(any("R5-CAPTURE-write-complete" in item for item in problems))

    def test_missing_or_boolean_endpoint_is_not_accepted_as_a_timestamp(self) -> None:
        capture = _timed_capture()
        timing = capture["measurements"]["host_capture_timing"]
        timing["rx_accept_line_complete_perf_counter_ns"] = True
        del timing["rx_begin_line_complete_perf_counter_ns"]
        gates, problems = smoke._validate_timing_gates(capture)
        self.assertEqual(gates["rx_accept_endpoint"]["result"], "FAIL")
        self.assertEqual(gates["r5_rx_begin_endpoint"]["result"], "FAIL")
        self.assertGreaterEqual(len(problems), 2)

    def test_source_off_capture_requires_complete_accept_ack_then_header(self) -> None:
        capture = _timed_capture()
        capture["measurements"]["capture_acceptance_state"] = "unknown"
        capture["measurements"]["rx_begin_received"] = False
        gates, problems = smoke._validate_timing_gates(capture)
        self.assertEqual(gates["rx_accept_endpoint"]["result"], "PASS")
        self.assertEqual(gates["r5_rx_begin_endpoint"]["result"], "PASS")
        self.assertTrue(any("complete early RX_ACCEPT_RAWREG" in item for item in problems))
        self.assertTrue(any("post-acquisition RX_BEGIN_RAWREG" in item for item in problems))

    def test_capture_contract_fails_closed_on_common_integrity_or_replay_gates(self) -> None:
        capture = _timed_capture()
        capture["firmware_readback_provenance"] = {"image_sha256": smoke.IMAGE_SHA256}
        replay = {"input_capture_receipt_result": "PASS"}
        with patch.object(smoke.parent_qualification, "_capture_gate_problems",
                          return_value=["CRC count mismatch"]):
            _timing, problems = smoke._capture_contract_problems(capture, replay)
        self.assertIn("CRC count mismatch", problems)
        with patch.object(smoke.parent_qualification, "_capture_gate_problems", return_value=[]):
            replay["input_capture_receipt_result"] = "FAIL"
            _timing, problems = smoke._capture_contract_problems(capture, replay)
        self.assertTrue(any("not bound to a complete passing capture" in item for item in problems))

    def test_envelope_requires_single_capture_no_tx_and_required_restore(self) -> None:
        session = {
            "schema": smoke.SESSION_SCHEMA,
            "experiment": smoke.EXPERIMENT,
            "plan_file": smoke.PLAN_PATH.as_posix(),
            "plan_sha256": smoke.PLAN_SHA256,
            "result": "PENDING_RESTORATION", "capture_gate_result": "PASS",
            "restoration_result": "REQUIRED",
            "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
            "controlled_tx_commanded": False, "controlled_tx_command_count": 0,
            "active_tx_start_to_capture_return_gate": "NOT-TESTED; no TX START was issued",
            "capture_attempt_count": 1,
            "captures": [{"capture_id": "capture-01", "result": "PASS"}],
        }
        finalizer._validate_session_envelope(session, smoke.PLAN_SHA256)
        mutations = (
            ("second row", lambda value: value["captures"].append(
                {"capture_id": "capture-02", "result": "PASS"})),
            ("TX command", lambda value: value.__setitem__("controlled_tx_commanded", True)),
            ("active 2s falsely passed", lambda value: value.__setitem__(
                "active_tx_start_to_capture_return_gate", "PASS")),
            ("restore omitted", lambda value: value.__setitem__("restoration_result", "NOT-REQUIRED")),
        )
        for label, mutate in mutations:
            with self.subTest(label=label):
                changed = copy.deepcopy(session)
                mutate(changed)
                with self.assertRaises(ValueError):
                    finalizer._validate_session_envelope(changed, smoke.PLAN_SHA256)

    def test_finalizer_requires_exact_015_readback_and_all_board_off(self) -> None:
        ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        now = datetime.now(timezone.utc)
        session = {
            "candidate_image_sha256": smoke.IMAGE_SHA256,
            "candidate_flash_receipt_sha256": "A" * 64,
            "build_receipt_sha256": smoke.BUILD_RECEIPT_SHA256,
        }
        role_sha = "C" * 64
        restoration, state = _restoration_and_state(session, ports, role_sha, now)
        finalizer._validate_restoration_proof(
            restoration, state, session, {"identity_preflight_sha256": "B" * 64},
            ports, role_sha, now=now + timedelta(seconds=2),
        )

        bad_restore = copy.deepcopy(restoration)
        bad_restore["readback_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "exact Board C .15 restoration"):
            finalizer._validate_restoration_proof(
                bad_restore, state, session, {"identity_preflight_sha256": "B" * 64},
                ports, role_sha, now=now + timedelta(seconds=2),
            )

        bad_state = copy.deepcopy(state)
        bad_state["devices_by_board"]["Board C"]["firmware_status"]["radio"] = "on"
        with self.assertRaisesRegex(ValueError, "final A/B/C identity/radio-off"):
            finalizer._validate_restoration_proof(
                restoration, bad_state, session, {"identity_preflight_sha256": "B" * 64},
                ports, role_sha, now=now + timedelta(seconds=2),
            )

    def test_finalizer_lifecycle_requires_receipt_order_and_fresh_postflight(self) -> None:
        start = datetime(2026, 12, 5, 1, 0, tzinfo=timezone.utc)

        def stamp(seconds: int) -> str:
            return (start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")

        session = {
            "capture_started_utc": stamp(5), "capture_return_utc": stamp(7),
            "receiver_disarm_completed_utc": stamp(8), "completed_utc": stamp(10),
        }
        chain = {
            "baseline": {"completed_utc": stamp(0)},
            "rom": {"completed_utc": stamp(1)},
            "flash": {"created_utc": stamp(2), "completed_utc": stamp(3)},
        }
        pre = {"completed_utc": stamp(4)}
        post = {"completed_utc": stamp(9)}
        finalizer._validate_lifecycle_order(session, chain, pre, post)
        stale_post = {"completed_utc": stamp(309)}
        session["completed_utc"] = stamp(310)
        with self.assertRaisesRegex(ValueError, "stale by more than five minutes"):
            finalizer._validate_lifecycle_order(session, chain, pre, stale_post)
        reversed_chain = copy.deepcopy(chain)
        reversed_chain["flash"]["created_utc"] = stamp(0)
        with self.assertRaisesRegex(ValueError, "chronology is reversed"):
            finalizer._validate_lifecycle_order({**session, "completed_utc": stamp(10)},
                                                reversed_chain, pre, post)

    def test_restoration_rom_identity_must_match_the_preflash_specimen(self) -> None:
        session = {"preflash_rom_identity_sha256": "A" * 64}
        preflash_rom = {"rom_chip_id_sha256": "B" * 64}
        restore = {
            "rom_identity_receipt_sha256": "A" * 64,
            "rom_chip_id_sha256_expected": "B" * 64,
            "rom_chip_id_sha256_observed": "B" * 64,
            "rom_identity_match": "PASS",
        }
        finalizer._validate_rom_continuity(restore, session, preflash_rom)
        for key in ("rom_identity_receipt_sha256", "rom_chip_id_sha256_expected",
                    "rom_chip_id_sha256_observed"):
            changed = copy.deepcopy(restore)
            changed[key] = "C" * 64
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "ROM identity"):
                finalizer._validate_rom_continuity(changed, session, preflash_rom)

    def test_validate_session_uses_no_local_image_artifact_for_finalization(self) -> None:
        capture_sha, replay_sha, wire_sha = "C" * 64, "D" * 64, "E" * 64
        flash_sha, baseline_sha, rom_sha = "F" * 64, "A" * 64, "B" * 64
        pre_sha, post_sha = "1" * 64, "2" * 64
        parent = Path("smoke-output")
        session_path = parent / "session.json"
        session = {
            "schema": smoke.SESSION_SCHEMA, "experiment": smoke.EXPERIMENT,
            "plan_file": smoke.PLAN_PATH.as_posix(), "plan_sha256": smoke.PLAN_SHA256,
            "result": "PENDING_RESTORATION", "capture_gate_result": "PASS",
            "restoration_result": "REQUIRED",
            "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
            "controlled_tx_commanded": False, "controlled_tx_command_count": 0,
            "active_tx_start_to_capture_return_gate": "NOT-TESTED; no TX START was issued",
            "capture_attempt_count": 1, "candidate_build_receipt_file": smoke.BUILD_RECEIPT_PATH.as_posix(),
            "candidate_build_receipt_sha256": smoke.BUILD_RECEIPT_SHA256,
            "candidate_image_sha256": smoke.IMAGE_SHA256, "candidate_image_bytes": 294304,
            "candidate_flash_receipt_file": "candidate-flash.json",
            "candidate_flash_receipt_sha256": flash_sha,
            "preflash_baseline_file": "preflash-baseline.json",
            "preflash_baseline_sha256": baseline_sha,
            "preflash_rom_identity_file": "rom-identity.json",
            "preflash_rom_identity_sha256": rom_sha,
            "pre_capture_source_off_verified": True,
            "pre_capture_preflight": {"file": "pre.json", "sha256": pre_sha,
                                      "result": "PASS", "problems": []},
            "post_capture_preflight": {"file": "post.json", "sha256": post_sha,
                                       "result": "PASS", "problems": []},
            "receiver_disarm": {"result": "PASS", "sdk_opmode_readback": "off"},
            "captures": [{
                "capture_id": "capture-01", "result": "PASS",
                "capture_artifact": {"file": "capture.json", "sha256": capture_sha},
                "replay_artifact": {"file": "replay.json", "sha256": replay_sha},
                "raw_wire_file": "wire.bin", "raw_wire_sha256": wire_sha,
                "timing_gates": {"rx_accept_endpoint": {"result": "PASS"}},
                "problems": [],
            }],
        }
        capture = {"raw_wire_file": "wire.bin", "raw_wire_sha256": wire_sha}
        replay = {"capture_receipt_sha256": capture_sha,
                  "raw_wire_file": "wire.bin", "result": "PASS"}
        files = {
            "session.json": session, "pre.json": {"result": "PASS"},
            "post.json": {"result": "PASS"}, "capture.json": capture,
            "replay.json": replay,
        }

        def load_object(path: Path, _label: str) -> dict:
            return files[path.name]

        def hash_path(path: Path) -> str:
            if path == smoke.ROOT / smoke.BUILD_RECEIPT_PATH:
                return smoke.BUILD_RECEIPT_SHA256
            return {
                "candidate-flash.json": flash_sha,
                "preflash-baseline.json": baseline_sha,
                "rom-identity.json": rom_sha,
                "pre.json": pre_sha, "post.json": post_sha,
                "capture.json": capture_sha, "replay.json": replay_sha,
                "wire.bin": wire_sha,
            }.get(path.name, "0" * 64)

        chain = {"flash": {"identity_preflight_sha256": baseline_sha},
                 "baseline": {}, "rom": {}}
        with (
            patch.object(finalizer, "_repo_file", side_effect=lambda path, _label: path),
            patch.object(finalizer, "_safe_child", side_effect=lambda _parent, name, _label: parent / name),
            patch.object(finalizer, "_load_object", side_effect=load_object),
            patch.object(finalizer, "_sha256", side_effect=hash_path),
            patch.object(smoke, "_validate_plan", return_value=({}, smoke.PLAN_SHA256)),
            patch.object(smoke, "_require_committed_freeze", return_value={}),
            patch.object(smoke.protocol_freeze, "validate_candidate_build",
                         return_value={"image_sha256": smoke.IMAGE_SHA256}),
            patch.object(smoke, "_validate_flash_chain", return_value=chain) as validate_chain,
            patch.object(smoke, "_check_candidate_preflight_018", return_value=[]),
            patch.object(smoke, "_capture_contract_problems",
                         return_value=({"rx_accept_endpoint": {"result": "PASS"}}, [])),
            patch.object(finalizer, "_validate_lifecycle_order"),
        ):
            checked_session, _, rows = finalizer._validate_session(session_path)
        self.assertIsNone(validate_chain.call_args.args[1])
        self.assertEqual(checked_session["candidate_image_sha256"], smoke.IMAGE_SHA256)
        self.assertEqual(len(rows), 1)

    def test_keyboard_interrupt_is_persisted_once_then_disarmed_and_postflighted(self) -> None:
        evidence_root = smoke.ROOT / "evidence" / "physical"
        with tempfile.TemporaryDirectory(prefix="reader-smoke-test-", dir=evidence_root) as temp:
            temp_root = Path(temp)
            output_dir = temp_root / "out"
            baseline_path = temp_root / "baseline.json"
            rom_path = temp_root / "rom.json"
            flash_path = temp_root / "flash.json"
            for path in (baseline_path, rom_path, flash_path):
                path.write_text("{}\n", encoding="utf-8")
            ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}

            def fake_preflight(_a: str, _b: str, _c: str, path: Path) -> dict:
                path.write_text("{}\n", encoding="utf-8")
                return {"result": "PASS", "completed_utc": smoke._utc_now()}

            partial_wire = output_dir / "capture-01.partial.s26wire"
            capture_attempt = output_dir / "capture-01.attempt.json"

            def interrupt_after_lower_layer_flush(*_args, **_kwargs):
                partial_wire.write_bytes(b"reader-buffered and serial-available bytes")
                capture_attempt.write_text(
                    '{"result":"INCONCLUSIVE","stage":"capture-transfer"}\n',
                    encoding="utf-8",
                )
                raise KeyboardInterrupt()

            run_capture = Mock(side_effect=interrupt_after_lower_layer_flush)
            replay = Mock()
            disarm = Mock(return_value={"result": "PASS", "sdk_opmode_readback": "off"})
            with (
                patch.object(smoke, "_validate_ports", return_value=ports),
                patch.object(smoke, "_validate_output_dir", return_value=output_dir),
                patch.object(smoke, "_validate_plan", return_value=({}, smoke.PLAN_SHA256)),
                patch.object(smoke, "_require_committed_freeze", return_value={}),
                patch.object(smoke.protocol_freeze, "validate_candidate_build",
                             return_value={"source_commit_at_build": "ef84a74464d05ea9bed91eb7ca5c58a35484ef0f"}),
                patch.object(smoke, "_validate_flash_chain", return_value={
                    "flash": {"completed_utc": smoke._utc_now()},
                    "baseline": {}, "baseline_path": baseline_path,
                    "rom": {}, "rom_path": rom_path,
                }),
                patch.object(smoke.capture_tool, "_load_flash_provenance",
                             return_value=(smoke.IMAGE_SHA256, {}, "0.2.2-rawreg")),
                patch.object(smoke.preflight_tool, "run_preflight", side_effect=fake_preflight) as preflight,
                patch.object(smoke, "_check_candidate_preflight_018", return_value=[]),
                patch.object(smoke.capture_tool, "run_capture", run_capture),
                patch.object(smoke.replay_tool, "replay_capture", replay),
                patch.object(smoke, "disarm_rx", disarm),
            ):
                session = smoke.run_smoke(
                    "COM21", "COM12", "COM24", smoke.ROOT / smoke.BUILD_RECEIPT_PATH,
                    smoke.ROOT / "specimens/rx/.pio/build/rxrawreg160accept/firmware.bin",
                    baseline_path, rom_path, flash_path, output_dir,
                )
            run_capture.assert_called_once()
            replay.assert_not_called()
            disarm.assert_called_once_with("COM24")
            self.assertEqual(preflight.call_count, 2)
            self.assertEqual(session["capture_attempt_count"], 1)
            self.assertEqual(session["capture_gate_result"], "FAIL")
            self.assertEqual(session["result"], "INCONCLUSIVE")
            self.assertEqual(session["captures"][0]["result"], "INCONCLUSIVE")
            interrupted = output_dir / session["captures"][0]["attempt_artifact"]["file"]
            record = smoke._load_object(interrupted, "interrupted attempt")
            self.assertEqual(record["result"], "INCONCLUSIVE")
            self.assertEqual(record["retry_or_replacement"], "PROHIBITED")
            self.assertEqual(record["capture_attempt_count"], 1)
            self.assertIn("currently available serial bytes",
                          record["capture_buffer_persistence"])
            self.assertIn("cannot be guaranteed", record["capture_buffer_persistence"])
            self.assertEqual(
                record["partial_wire_artifact"]["sha256"], smoke._sha256(partial_wire)
            )
            self.assertEqual(
                record["capture_library_attempt_artifact"]["sha256"],
                smoke._sha256(capture_attempt),
            )
            self.assertEqual(
                session["captures"][0]["partial_wire_artifact"]["sha256"],
                smoke._sha256(partial_wire),
            )
            self.assertEqual(
                session["captures"][0]["capture_library_attempt_artifact"]["sha256"],
                smoke._sha256(capture_attempt),
            )
            self.assertEqual(session["receiver_disarm"]["result"], "PASS")
            self.assertEqual(session["post_capture_preflight"]["result"], "PASS")

if __name__ == "__main__":
    unittest.main()
