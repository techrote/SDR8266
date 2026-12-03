#!/usr/bin/env python3
"""One bounded COM12 ASK frame observed by two matched WiDAC S3 snapshots.

The fixed COM12 transmitter command is explicit and requires --rf-authorized.
S3 captures are finite 16 MS/s, 16,380-word snapshots; this is not a streaming
receiver or a calibrated RF measurement. Private hardware identifiers are
checked only in memory and are never written to the output receipt.
"""
from __future__ import annotations

import argparse
import binascii
import hashlib
import json
import math
import pathlib
import re
import shutil
import struct
import subprocess
import threading
import time
from datetime import datetime, timezone

import serial

SOURCE_SHA = "b1b1337317b077f31752557f1318417774e07873"
SOURCE_DIGEST = "95940fe8ab260e3d4820f4bbea0d1f66ba5c00e463c01994a80572e381e17bb1"
SDK_SHA = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
PROFILE = "s3-metal-snapshot"
SAMPLE_RATE_HZ = 16_000_000
SAMPLE_COUNT = 16_380
RAW_FORMAT = "LE32_I10_Q10_metadata12_native"
RECEIVERS = (("COM16", "rx16"), ("COM27", "rx27"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Endpoint:
    def __init__(self, port: str, baud: int = 115200):
        self.port = port.upper()
        self.ser = serial.Serial(port=None, baudrate=baud, timeout=0.10, write_timeout=2)
        self.ser.dtr = False
        self.ser.rts = False
        self.ser.port = self.port
        self.ser.open()

    def close(self) -> None:
        if self.ser.is_open:
            self.ser.close()

    def send(self, text: str) -> None:
        if "\n" in text or "\r" in text:
            raise ValueError("Only one bounded control line is permitted")
        payload = (text + "\n").encode("ascii")
        if self.ser.write(payload) != len(payload):
            raise OSError(f"short write to {self.port}")

    def line(self, deadline: float) -> bytes:
        while time.monotonic() < deadline:
            value = self.ser.readline()
            if value:
                return value.rstrip(b"\r\n")
        raise TimeoutError(f"line timeout on {self.port}")

    def text_until(self, predicate, timeout: float = 5.0) -> str:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self.line(deadline)
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace")
            if predicate(line):
                return line
            if line.startswith("ERR"):
                raise RuntimeError(f"{self.port} rejected command: {line[:160]}")
        raise TimeoutError(f"expected text response missing on {self.port}")


class S3(Endpoint):
    def metal_record(self, timeout: float = 5.0) -> tuple[dict, bytes | None]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self.line(deadline)
            if not raw:
                continue
            if not raw.startswith(b"METAL "):
                # The pinned application suppresses logs; retain only bounded,
                # nonsensitive protocol context if another line appears.
                raise RuntimeError(f"unexpected {self.port} line: {raw[:80]!r}")
            record = json.loads(raw[6:].decode("utf-8"))
            if not isinstance(record, dict) or record.get("schema") != 1:
                raise ValueError(f"invalid METAL record on {self.port}")
            if record.get("type") != "snapshot":
                return record, None
            size = record.get("raw_bytes")
            count = record.get("sample_count")
            if (type(count) is not int or not 1 <= count <= 16380 or size != count * 4
                    or record.get("raw_format") != RAW_FORMAT
                    or not re.fullmatch(r"[0-9a-f]{8}", record.get("crc32", ""))):
                raise ValueError(f"invalid snapshot descriptor on {self.port}")
            payload = self.exact(size, deadline)
            if self.exact(1, deadline) != b"\n":
                raise ValueError(f"missing binary trailing LF on {self.port}")
            actual = f"{binascii.crc32(payload) & 0xffffffff:08x}"
            if actual != record["crc32"]:
                raise ValueError(f"snapshot CRC mismatch on {self.port}")
            return record, payload
        raise TimeoutError(f"METAL record timeout on {self.port}")

    def exact(self, count: int, deadline: float) -> bytes:
        result = bytearray()
        while len(result) < count and time.monotonic() < deadline:
            part = self.ser.read(count - len(result))
            if part:
                result.extend(part)
        if len(result) != count:
            raise TimeoutError(f"short native payload on {self.port}: {len(result)}/{count}")
        return bytes(result)

    def request(self, command: str, kind: str, timeout: float = 5.0) -> dict:
        self.send("metal " + command)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            record, payload = self.metal_record(max(0.1, deadline - time.monotonic()))
            if payload is not None:
                raise RuntimeError("unexpected binary payload during control request")
            if record.get("type") == "error":
                raise RuntimeError(f"{self.port} metal error: {record.get('reason', 'unknown')}")
            if record.get("type") == kind:
                return record
        raise TimeoutError(f"missing {kind} response on {self.port}")

    def info(self) -> dict:
        info = self.request("info", "info")
        expected = {"profile": PROFILE, "source_sha": SOURCE_SHA,
                    "source_digest": SOURCE_DIGEST, "sdk_sha": SDK_SHA}
        for key, value in expected.items():
            if info.get(key) != value:
                raise RuntimeError(f"{self.port} runtime {key} mismatch")
        return info


def public_s3_info(info: dict) -> dict:
    keys = ("profile", "source_sha", "source_digest", "sdk", "sdk_sha",
            "backend_commit", "chip_revision", "cpu_mhz", "init_mode",
            "initialization_attempted", "initialized", "direct_rx_enabled",
            "wifi_driver_initialized", "nvs_enabled", "rx_ready",
            "transfer_failures", "continuous_capture")
    return {key: info[key] for key in keys if key in info}


def tx_json(tx: Endpoint, timeout: float = 4.0) -> dict:
    tx.ser.reset_input_buffer()
    tx.send("INFO")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = tx.line(deadline)
        if not raw:
            continue
        try:
            record = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(record, dict) and record.get("type") in ("hello", "info"):
            return record
    raise TimeoutError("COM12 INFO response missing")


def public_tx_info(info: dict) -> dict:
    keys = ("firmware", "version", "chip", "flash_bytes", "cpu_mhz",
            "radio", "shutdown_checks_passed", "tone_gate_off_readback",
            "pbus_teardown_ok", "manual_mode_off_readback", "wifi_off_readback",
            "tx_clock_disable_issued", "tx_clock_readback", "tx_pll_offset_units",
            "query_result")
    return {key: info[key] for key in keys if key in info}


def require_tx_off(info: dict) -> None:
    if (info.get("firmware") != "sdr8266-tx-fixed-2412" or info.get("version") != "0.1.16"
            or info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304
            or info.get("radio") != "off" or info.get("shutdown_checks_passed") is not True
            or info.get("tone_gate_off_readback") is not True
            or info.get("pbus_teardown_ok") is not True
            or info.get("manual_mode_off_readback") is not True
            or info.get("wifi_off_readback") is not True):
        raise RuntimeError("COM12 is not the verified TX 0.1.16 source in a checked radio-off state")


def start_tx(tx: Endpoint) -> tuple[str, str]:
    tx.send("TX ARM LOW_POWER_ISM_2412")
    armed = tx.text_until(lambda value: value.startswith("TX_ARMED "), timeout=4)
    if "channel=1" not in armed or "center_mhz=2412" not in armed or "radio=armed" not in armed:
        raise RuntimeError("COM12 arm acknowledgment does not match the fixed 2412 MHz profile")
    tx.send("TX START ASK_LEVEL_FRAME")
    started = tx.text_until(lambda value: value.startswith("TX_STARTING mode=fixed-ask-frame "), timeout=4)
    if "frame_hex=55d301a5f5" not in started or "bits=40" not in started or "channel=1" not in started:
        raise RuntimeError("COM12 did not acknowledge the expected fixed profile-0 frame")
    return armed, started


def start_pair_capture(devices: dict[str, S3], output: pathlib.Path, label: str,
                       arm_delay_us: int, start_source: bool,
                       tx: Endpoint | None = None) -> dict:
    runs = {name: {"armed": threading.Event(), "done": threading.Event(),
                   "records": [], "snapshots": [], "error": None}
            for name in devices}
    threads = []

    def worker(name: str, endpoint: S3, run_id: str):
        state = runs[name]
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                record, payload = endpoint.metal_record(max(0.1, deadline - time.monotonic()))
                state["records"].append(record)
                if record.get("type") == "error":
                    raise RuntimeError(f"{name} target error: {record.get('reason', 'unknown')}")
                if record.get("type") == "armed":
                    expected = {"id": run_id, "mode": "capture", "sample_count": SAMPLE_COUNT,
                                "nominal_rate_hz": SAMPLE_RATE_HZ, "repeats_requested": 1,
                                "arm_delay_us": arm_delay_us, "inter_snapshot_gap_us": 0,
                                "timeout_us": 20000}
                    if any(record.get(key) != value for key, value in expected.items()):
                        raise RuntimeError(f"{name} armed receipt differs from requested plan")
                    state["armed"].set()
                elif record.get("type") == "snapshot":
                    if payload is None or record.get("id") != run_id or record.get("repetition") != 1:
                        raise RuntimeError(f"{name} snapshot identity/count differs")
                    file = output / f"{label}-{name}.native32le"
                    file.write_bytes(payload)
                    state["snapshots"].append({"file": file.name, "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                        "header": record, "crc_verified": True})
                elif payload is not None:
                    raise RuntimeError(f"unexpected payload for {name}")
                elif record.get("type") == "run_end":
                    state["end"] = record
                    if (record.get("ok") is not True or record.get("captures_completed") != 1
                            or record.get("sample_count_each") != SAMPLE_COUNT
                            or record.get("nominal_rate_hz") != SAMPLE_RATE_HZ
                            or record.get("last_owner_restored") is not True
                            or record.get("last_canary_ok") is not True
                            or record.get("transfer_failures_delta") != 0):
                        raise RuntimeError(f"{name} run_end did not pass finite capture integrity")
                    state["done"].set()
                    return
            raise TimeoutError(f"{name} missing finite run_end")
        except BaseException as error:
            state["error"] = f"{type(error).__name__}: {error}"
            state["armed"].set()
            state["done"].set()

    run_ids = {name: f"{label}_{name}" for name in devices}
    for name, endpoint in devices.items():
        thread = threading.Thread(target=worker, args=(name, endpoint, run_ids[name]), daemon=True)
        thread.start()
        threads.append(thread)
    for name, endpoint in devices.items():
        endpoint.send(f"metal capture {run_ids[name]} {SAMPLE_RATE_HZ} {SAMPLE_COUNT} 1 {arm_delay_us} 0 20000")
    for name in devices:
        state = runs[name]
        if not state["armed"].wait(5) or state["error"]:
            raise RuntimeError(f"{name} failed before matching armed acknowledgment: {state['error']}")

    tx_armed = tx_started = None
    if start_source:
        if tx is None:
            raise ValueError("source endpoint is required for the active capture")
        tx_armed, tx_started = start_tx(tx)

    for name in devices:
        state = runs[name]
        if not state["done"].wait(25) or state["error"]:
            raise RuntimeError(f"{name} finite capture failed: {state['error']}")
    for thread in threads:
        thread.join(timeout=1)
    if any(len(runs[name]["snapshots"]) != 1 for name in devices):
        raise RuntimeError("paired capture snapshot count mismatch")
    return {"source_arm_ack": tx_armed, "source_start_ack": tx_started,
            "receivers": {name: {"armed": next(r for r in runs[name]["records"] if r.get("type") == "armed"),
                                 "snapshot": runs[name]["snapshots"][0],
                                 "run_end": runs[name]["end"]} for name in devices}}


def summarize_native(path: pathlib.Path) -> dict:
    payload = path.read_bytes()
    count = len(payload) // 4
    sum_mag2 = 0
    i_sum = q_sum = 0
    max_mag2 = 0
    nonzero = 0
    for (word,) in struct.iter_unpack("<I", payload):
        i = word & 0x3ff
        q_neg = (word >> 10) & 0x3ff
        if i & 0x200:
            i -= 0x400
        if q_neg & 0x200:
            q_neg -= 0x400
        q = -q_neg
        mag2 = i * i + q * q
        i_sum += i
        q_sum += q
        sum_mag2 += mag2
        max_mag2 = max(max_mag2, mag2)
        nonzero += mag2 != 0
    return {"sample_count": count, "mean_i_code": i_sum / count,
            "mean_q_code": q_sum / count, "complex_rms_code": math.sqrt(sum_mag2 / count),
            "peak_magnitude_code": math.sqrt(max_mag2), "nonzero_complex_words": nonzero,
            "scope": "descriptive signed 10-bit native code units; no RF calibration"}


def tx_stop(tx: Endpoint, timeout: float = 5.0) -> str:
    stop = tx.text_until(lambda value: value.startswith("TX_STOPPED "), timeout)
    required = ("reason=frame-complete", "radio=off", "shutdown_checks_passed=1",
                "gate_off_readback=1", "pbus_teardown_ok=1", "manual_mode_off_readback=1",
                "wifi_off_readback=1", "tx_clock_disable_issued=1", "tx_clock_readback=false",
                "previous_active=1", "previous_gate_active=1", "frame_profile_id=0")
    if not all(field in stop for field in required):
        raise RuntimeError("COM12 stop/readback did not pass: " + stop[:240])
    return stop


def reset_to_idle(port: str, esptool: str) -> dict:
    command = [esptool, "--chip", "esp32s3", "--port", port, "--baud", "115200",
               "--before", "default_reset", "--after", "watchdog_reset", "--no-stub", "chip_id"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    text = (result.stdout + "\n" + result.stderr)[-3000:]
    return {"command": ["esptool", *command[1:]], "returncode": result.returncode,
            "chip_id_confirmed": result.returncode == 0 and "ESP32-S3" in text}


def verify_idle_after_reenumeration(port: str, attempts: int = 12, interval_s: float = 0.5) -> dict:
    """Retry only the read-only app probe while native USB Serial/JTAG re-enumerates."""
    last_error = None
    for attempt in range(1, attempts + 1):
        probe = None
        try:
            probe = S3(port)
            info = probe.info()
            idle = (info.get("init_mode") == "none"
                    and info.get("initialization_attempted") is False
                    and info.get("initialized") is False
                    and info.get("direct_rx_enabled") is False
                    and info.get("wifi_driver_initialized") is False
                    and info.get("nvs_enabled") is False
                    and info.get("rx_ready") is False
                    and info.get("continuous_capture") is False)
            return {"app_idle_verified": idle, "postflight": public_s3_info(info),
                    "probe_attempts": attempt,
                    "postflight_error": None if idle else "expected radio-uninitialized startup flags"}
        except (serial.SerialException, TimeoutError) as error:
            last_error = f"{type(error).__name__}: {error}"
        finally:
            if probe is not None:
                probe.close()
        if attempt < attempts:
            time.sleep(interval_s)
    return {"app_idle_verified": False, "probe_attempts": attempts,
            "postflight_error": last_error or "read-only idle status did not pass"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tx-port", default="COM12")
    parser.add_argument("--rx16-port", default="COM16")
    parser.add_argument("--rx27-port", default="COM27")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--esptool", default=shutil.which("esptool"))
    parser.add_argument("--order", choices=("baseline-active", "active-baseline"), default="baseline-active",
                        help="order for the one source-off baseline and one explicit source frame")
    parser.add_argument("--rf-authorized", action="store_true",
                        help="required to emit the single fixed 2412 MHz ISM ASK profile-0 frame")
    args = parser.parse_args()
    if not args.rf_authorized:
        raise SystemExit("Refusing custom RF start without explicit --rf-authorized")
    if not args.esptool:
        raise SystemExit("esptool is required for post-capture return to idle startup")
    ports = [args.tx_port.upper(), args.rx16_port.upper(), args.rx27_port.upper()]
    if len(set(ports)) != 3 or not all(re.fullmatch(r"COM[1-9][0-9]*", port) for port in ports):
        raise SystemExit("three distinct COM ports are required")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    receipt = {"schema": "sdr8266-aux-dual-s3-capture/1", "claim_class": "PHYSICAL",
        "started_utc": utc_now(), "status": "IN PROGRESS",
        "ports": {"source": "COM12 ESP8266", "rx16": "COM16 ESP32-S3", "rx27": "COM27 ESP32-S3"},
        "source_plan": {"firmware": "sdr8266-tx-fixed-2412 0.1.16", "mode": "fixed ASK level frame",
            "profile_id": 0, "frame_hex": "55d301a5f5", "nominal_channel": 1,
            "nominal_center_mhz": 2412, "duration_ms": 1200,
            "controls": "ASK codes 32/63 and APWR input code 32; uncalibrated"},
        "receiver_plan": {"profile": PROFILE, "init_path": "wifi", "frequency_mhz": 2412,
            "offset_khz": 0, "manual_gain_index": 40, "nominal_rate_hz": SAMPLE_RATE_HZ,
            "sample_count": SAMPLE_COUNT, "nominal_sample_horizon_us": SAMPLE_COUNT / SAMPLE_RATE_HZ * 1e6,
            "capture_mode": "one finite snapshot each per baseline and active run"},
        "run_order": args.order,
        "limitations": ["16 MS/s is a configured internal clock selection, not a calibrated sample rate or useful RF bandwidth.",
            "Each snapshot is a finite native word burst; the two receiver clocks are not synchronized.",
            "AM/ASK code magnitudes and transmitter control codes are not calibrated RF amplitude or power.",
            "One frame pair cannot establish sensitivity, arbitrary payload recovery, continuous reception, EIRP, spectrum or compliance."],
        "snapshots": {}, "cleanup": {}}
    endpoints: dict[str, Endpoint] = {}
    tx: Endpoint | None = None
    source_started = False
    try:
        tx = Endpoint(args.tx_port)
        devices = {"rx16": S3(args.rx16_port), "rx27": S3(args.rx27_port)}
        endpoints.update({"tx": tx, **devices})
        tx_info = tx_json(tx)
        require_tx_off(tx_info)
        receipt["source_preflight"] = public_tx_info(tx_info)
        initial = {name: endpoint.info() for name, endpoint in devices.items()}
        for name, info in initial.items():
            if (info.get("init_mode") != "none" or info.get("initialized") is not False
                    or info.get("rx_ready") is not False or info.get("continuous_capture") is not False):
                raise RuntimeError(f"{name} is not in verified idle startup")
        receipt["receiver_preflight"] = {name: public_s3_info(info) for name, info in initial.items()}

        for name, endpoint in devices.items():
            init = endpoint.request("init wifi", "init")
            if init.get("ok") is not True or init.get("actual_mode") != "WiFi_NULL":
                raise RuntimeError(f"{name} could not initialize the Wi-Fi NULL receive path")
            tune = endpoint.request("tune 2412 0 40", "tune")
            diagnostics, payload = endpoint.metal_record(5)
            if payload is not None or diagnostics.get("type") != "rx_diagnostics":
                raise RuntimeError(f"{name} tune diagnostics are missing")
            if tune.get("ok") is not True or diagnostics.get("failure_stage") != "ready":
                raise RuntimeError(f"{name} requested tune/gain did not reach ready")
            receipt.setdefault("receiver_setup", {})[name] = {
                "init": {key: init.get(key) for key in ("ok", "requested", "actual_mode", "error_code", "rx_ready")},
                "tune": {key: tune.get(key) for key in ("ok", "frequency_mhz", "offset_khz", "manual_gain_index")},
                "failure_stage": diagnostics.get("failure_stage")}

        for cohort in args.order.split("-"):
            source_info_before = tx_json(tx)
            require_tx_off(source_info_before)
            receipt.setdefault("source_checks", []).append({
                "before_cohort": cohort, "info": public_tx_info(source_info_before)})
            if cohort == "baseline":
                receipt["baseline"] = start_pair_capture(devices, output, "baseline", 50000, False)
            else:
                source_started = True
                receipt["active"] = start_pair_capture(devices, output, "active", 500000, True, tx)
                receipt["source_stop"] = tx_stop(tx, timeout=8)
                source_started = False
                tx_info_after = tx_json(tx)
                require_tx_off(tx_info_after)
                receipt.setdefault("source_postflight", []).append(public_tx_info(tx_info_after))

        for cohort in ("baseline", "active"):
            for name in devices:
                snapshot = receipt[cohort]["receivers"][name]["snapshot"]
                summary = summarize_native(output / snapshot["file"])
                receipt["snapshots"][f"{cohort}_{name}"] = summary
        for name in devices:
            base = receipt["snapshots"][f"baseline_{name}"]["complex_rms_code"]
            active_rms = receipt["snapshots"][f"active_{name}"]["complex_rms_code"]
            receipt["snapshots"][f"comparison_{name}"] = {
                "active_to_baseline_complex_rms_ratio": active_rms / base if base > 0 else None,
                "baseline_rms_zero": base == 0,
                "interpretation": "single-pair descriptive code-domain comparison only"}
        receipt["status"] = "CAPTURE COMPLETE"
    except BaseException as error:
        if source_started and tx is not None:
            try:
                tx.send("TX ESTOP")
                receipt["source_emergency_stop"] = tx.text_until(
                    lambda value: value.startswith("TX_STOPPED "), timeout=5)
            except BaseException as stop_error:
                receipt["source_emergency_stop_error"] = f"{type(stop_error).__name__}: {stop_error}"
        receipt["status"] = "FAILED" if not isinstance(error, KeyboardInterrupt) else "INTERRUPTED"
        receipt["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        for endpoint in endpoints.values():
            endpoint.close()
        reset_results = {}
        for key, port in (("rx16", args.rx16_port.upper()), ("rx27", args.rx27_port.upper())):
            try:
                reset_results[key] = reset_to_idle(port, args.esptool)
                reset_results[key].update(verify_idle_after_reenumeration(port))
            except BaseException as reset_error:
                reset_results[key] = {"error": f"{type(reset_error).__name__}: {reset_error}"}
        receipt["cleanup"]["watchdog_reset"] = reset_results
        receipt["cleanup"]["status"] = (
            "PASS" if all(item.get("app_idle_verified") is True for item in reset_results.values())
            else "INCONCLUSIVE")
        if (receipt["status"] == "CAPTURE COMPLETE"
                and any(item.get("app_idle_verified") is not True
                        for item in reset_results.values())):
            receipt["status"] = "CAPTURE COMPLETE; CLEANUP INCONCLUSIVE"
        receipt["ended_utc"] = utc_now()
        (output / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(output.iterdir()) if path.is_file() and path.name != "artifact-hashes.json"}
        (output / "artifact-hashes.json").write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if receipt["cleanup"].get("status") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
