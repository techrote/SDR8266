#!/usr/bin/env python3
"""Run reproducible synthetic link, transmitter-model and interlock checks."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import digital, dsp, fixtures
from sdr8266.controller import MockOutput, OfflineExperimentController, State


class FakeClock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def run(output_path: Path) -> dict[str, object]:
    payload = bytes(range(64)) + b"SDR8266 experimental synthetic link"
    tx = digital.encode_frame(payload, sequence=7, samples_per_symbol=8, sample_rate_hz=24000.0)
    rx = digital.channel(tx, 24000.0, snr_db=22.0, cfo_hz=0.4, phase_rad=1.2,
                         timing_offset_samples=3, seed=8266)
    decoded = digital.decode_frame(rx, samples_per_symbol=8)
    link = {
        "result": "PASS" if decoded.frame_valid and decoded.payload == payload else "FAIL",
        "claim_class": "DERIVED/SIMULATED",
        "sequence": decoded.sequence,
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "decoded_payload_equal": decoded.payload == payload,
        "frame_crc_valid": decoded.frame_valid,
        "preamble_bit_errors": decoded.bit_errors,
        "timing_offset_recovered_samples": decoded.sample_offset,
        "channel": {"snr_db": 22.0, "cfo_hz": 0.4, "phase_rad": 1.2,
                    "timing_offset_samples": 3, "seed": 8266},
        "rf_or_hardware_used": False,
    }

    quantization: dict[str, object] = {}
    for mode in ("am", "nfm", "usb", "lsb", "cw"):
        iq, metadata = fixtures.make_fixture(mode, 24000.0, 1.0, 1000.0, 8266)
        full_scale = max(float(np.max(np.abs(iq))), 1e-15)
        normalized = iq / full_scale
        q_iq = dsp.quantize_iq(normalized, bits=4, full_scale=1.0)
        error = q_iq - normalized
        phase_jumps, largest_phase_step = dsp.phase_jumps(q_iq)
        quantization[mode.upper()] = {
            "claim_class": "DERIVED/SIMULATED",
            "model": metadata.get("modulation"),
            "component_bits": 4,
            "iq_evm_rms_percent": float(dsp.rms(error) / max(dsp.rms(normalized), 1e-15) * 100.0),
            "quantization_snr_db": dsp.snr_db(normalized, q_iq),
            "clipped_components": int(np.count_nonzero((np.abs(normalized.real) > 1.0) |
                                                        (np.abs(normalized.imag) > 1.0))),
            "phase_steps_over_0_9pi": phase_jumps,
            "largest_phase_step_rad": largest_phase_step,
            "rf_or_hardware_used": False,
        }

    clock = FakeClock()
    output = MockOutput()
    controller = OfflineExperimentController(output, clock)
    startup_off = not output.enabled and controller.state == State.DISARMED
    bad_ack_rejected = False
    try:
        controller.arm("ARM", 1.0)
    except PermissionError:
        bad_ack_rejected = not output.enabled
    controller.arm(controller.ACK, 1.0)
    armed = output.enabled
    clock.advance(0.3)
    heartbeat_ok = controller.heartbeat()
    clock.advance(0.51)
    stopped_state = controller.poll()
    interlock = {
        "claim_class": "NATIVE-EXECUTED-MOCK",
        "startup_off": startup_off,
        "bad_ack_rejected": bad_ack_rejected,
        "explicit_ack_arm_enabled_mock_output": armed,
        "heartbeat_seen": heartbeat_ok,
        "heartbeat_timeout_disarmed": stopped_state == State.DISARMED and not output.enabled,
        "stop_reason": controller.reason,
        "hardware_backend_present": False,
        "physical_tx_claim": False,
    }

    result = "PASS" if link["result"] == "PASS" and all(interlock[key] for key in
                                                           ("startup_off", "bad_ack_rejected",
                                                            "explicit_ack_arm_enabled_mock_output",
                                                            "heartbeat_seen", "heartbeat_timeout_disarmed")) else "FAIL"
    report: dict[str, object] = {
        "mission": "SDR8266-OFFLINE-001",
        "result": result,
        "claim_class": "NATIVE-EXECUTED / DERIVED-SIMULATED",
        "synthetic_link": link,
        "quantized_waveform_models": quantization,
        "fail_closed_controller_mock": interlock,
        "scope": "Synthetic baseband and inert mock only. No ESP8266, RF backend, emitted waveform, spectrum or compliance measurement.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    output_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "evidence" / "offline" / "transmission-link.json"
    report = run(output_path)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
