"""Hash-checked offline replay for finite ESP8266 ASK frame captures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from .ask import (
    ASK_FRAME_PROFILE_NAMES,
    decode_ask_envelope,
    decode_ask_frame,
    get_ask_frame_profile,
)
from .formats import read_cf32
from .rxwire import IQ_MOMENT_RECORD_DTYPE


def _read_hashed_neighbor(capture_path: Path, name: Any, digest: Any,
                          description: str) -> tuple[Path, bytes]:
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError(f"{description} must be a filename beside the capture receipt")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError(f"{description} SHA-256 is missing or malformed")
    path = capture_path.parent / name
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest.lower():
        raise ValueError(f"{description} SHA-256 does not match the capture receipt")
    return path, raw


def replay_ask_capture(capture_receipt_path: str | Path,
                       expected_profile_id: int | None = None) -> dict[str, Any]:
    """Re-decode one saved capture without opening a serial port or touching hardware."""
    receipt_path = Path(capture_receipt_path).resolve()
    receipt_raw = receipt_path.read_bytes()
    capture = json.loads(receipt_raw)
    if capture.get("claim_class") != "PHYSICAL":
        raise ValueError("ASK physical replay requires a PHYSICAL RX capture receipt")
    tx_config = capture.get("transmission_control", {}).get("configuration", {})
    recorded_profile_id = tx_config.get("frame_profile_id")
    if expected_profile_id is not None:
        # Also validates the closed profile set and rejects bool/string IDs.
        get_ask_frame_profile(expected_profile_id)
        if recorded_profile_id is not None and expected_profile_id != recorded_profile_id:
            raise ValueError("requested profile ID does not match capture transmission metadata")
    profile_id = (recorded_profile_id if expected_profile_id is None
                  else expected_profile_id)
    if profile_id is None:
        profile_id = 0
    expected_frame = get_ask_frame_profile(profile_id)
    recorded_frame = tx_config.get("frame_hex")
    recorded_expected = (get_ask_frame_profile(recorded_profile_id)
                         if recorded_profile_id is not None else expected_frame)
    if recorded_frame is not None and recorded_frame.lower() != recorded_expected.hex():
        raise ValueError("recorded ASK profile ID and frame bytes do not agree")

    cf32_path, cf32_raw = _read_hashed_neighbor(
        receipt_path, capture.get("complex_file"), capture.get("complex_sha256"), "CF32 input",
    )
    iq, iq_metadata = read_cf32(cf32_path)
    expected_samples = int(capture.get("requested_samples", capture.get("sample_count", -1)))
    if expected_samples != int(iq.size):
        raise ValueError("CF32 sample count does not match the capture receipt")

    decodes: dict[str, dict[str, Any]] = {
        "complex_iq_magnitude": decode_ask_frame(
            iq, float(iq_metadata["sample_rate_hz"]), expected_frame=expected_frame,
        ),
    }
    inputs: dict[str, dict[str, Any]] = {
        "capture_receipt": {
            "file": receipt_path.name,
            "sha256": hashlib.sha256(receipt_raw).hexdigest(),
        },
        "cf32": {
            "file": cf32_path.name,
            "sha256": hashlib.sha256(cf32_raw).hexdigest(),
            "sample_count": int(iq.size),
            "sample_rate_hz": float(iq_metadata["sample_rate_hz"]),
        },
    }

    e4_info = capture.get("e4_series")
    if isinstance(e4_info, dict):
        e4_path, e4_raw = _read_hashed_neighbor(
            receipt_path, e4_info.get("raw_file"), e4_info.get("raw_sha256"), "E4 input",
        )
        e4_meta_path, e4_meta_raw = _read_hashed_neighbor(
            receipt_path, e4_info.get("metadata_file"), e4_info.get("metadata_sha256"),
            "E4 metadata",
        )
        e4_meta = json.loads(e4_meta_raw)
        if e4_meta.get("raw_sha256") != e4_info.get("raw_sha256"):
            raise ValueError("E4 sidecar raw SHA-256 does not match the capture receipt")
        e4 = np.frombuffer(e4_raw, dtype="<u4")
        if e4.size != int(e4_info.get("sample_count", -1)):
            raise ValueError("E4 sample count does not match the capture receipt")
        decodes["e4_raw_register"] = decode_ask_envelope(
            e4, float(e4_info["sample_rate_hz_derived"]), expected_frame=expected_frame,
        )
        inputs["e4u32"] = {
            "file": e4_path.name,
            "sha256": hashlib.sha256(e4_raw).hexdigest(),
            "sample_count": int(e4.size),
            "sample_rate_hz": float(e4_info["sample_rate_hz_derived"]),
        }
        inputs["e4_metadata"] = {
            "file": e4_meta_path.name,
            "sha256": hashlib.sha256(e4_meta_raw).hexdigest(),
        }

    moment_info = capture.get("rx_iq_moment_register_series")
    if moment_info is not None:
        if not isinstance(moment_info, dict):
            raise ValueError("RX_IQ moment series metadata is malformed")
        moment_path, moment_raw = _read_hashed_neighbor(
            receipt_path, moment_info.get("raw_file"), moment_info.get("raw_sha256"),
            "RX_IQ moment input",
        )
        moment_meta_path, moment_meta_raw = _read_hashed_neighbor(
            receipt_path, moment_info.get("metadata_file"),
            moment_info.get("metadata_sha256"), "RX_IQ moment metadata",
        )
        moment_meta = json.loads(moment_meta_raw)
        if moment_meta.get("raw_sha256") != moment_info.get("raw_sha256"):
            raise ValueError("RX_IQ moment sidecar raw SHA-256 does not match the capture receipt")
        if moment_meta.get("field_semantics_verified") is not False:
            raise ValueError("RX_IQ moment fields must remain marked uninterpreted in v1")
        if moment_meta.get("register_addresses") != [
            "0x60000580", "0x60000584", "0x60000588", "0x6000058C",
        ]:
            raise ValueError("RX_IQ moment register address list is inconsistent")
        moment_stride = moment_info.get("sample_stride")
        moment_count = moment_info.get("sample_count")
        if (not isinstance(moment_stride, int) or isinstance(moment_stride, bool)
                or moment_stride <= 0 or not isinstance(moment_count, int)
                or isinstance(moment_count, bool)):
            raise ValueError("RX_IQ moment sample count/stride is malformed")
        expected_moment_count = (expected_samples + moment_stride - 1) // moment_stride
        if (moment_count != expected_moment_count
                or moment_meta.get("sample_count") != moment_count
                or moment_meta.get("iq_sample_stride") != moment_stride
                or len(moment_raw) != moment_count * IQ_MOMENT_RECORD_DTYPE.itemsize
                or moment_info.get("register_addresses") != moment_meta.get("register_addresses")
                or moment_meta.get("paired_iq_file") != cf32_path.name):
            raise ValueError("RX_IQ moment file count, stride, alignment or size is inconsistent")
        inputs["rxmom4u32"] = {
            "file": moment_path.name,
            "sha256": hashlib.sha256(moment_raw).hexdigest(),
            "sample_count": moment_count,
            "sample_stride": moment_stride,
            "register_addresses": moment_meta["register_addresses"],
            "field_semantics_verified": False,
        }
        inputs["rxmom4u32_metadata"] = {
            "file": moment_meta_path.name,
            "sha256": hashlib.sha256(moment_meta_raw).hexdigest(),
        }

    selected_name, selected = max(
        decodes.items(),
        key=lambda pair: (
            pair[1].get("result") == "PASS",
            pair[1].get("frame_detected", False),
            pair[0] == "e4_raw_register",
        ),
    )
    stats = capture.get("frame_stats", {})
    measurements = capture.get("measurements", {})
    integrity_pass = (
        capture.get("result") == "PASS"
        and capture.get("received_samples") in (None, expected_samples)
        and stats.get("crc_errors") == 0
        and stats.get("sequence_gaps") == 0
        and stats.get("dropped_samples_estimate", 0) == 0
        and stats.get("dropped_e4_samples_estimate", 0) == 0
        and measurements.get("dropped_samples_estimate", 0) == 0
    )
    frame_decoding = (
        "PASS" if selected.get("result") == "PASS" and selected.get("fixed_frame_match") is True
        else "INCONCLUSIVE" if selected.get("result") == "INCONCLUSIVE"
        else "FAIL"
    )
    result = "PASS" if integrity_pass and frame_decoding == "PASS" else (
        "INCONCLUSIVE" if integrity_pass and frame_decoding == "INCONCLUSIVE" else "FAIL"
    )
    return {
        "schema": "sdr8266-ask-capture-replay-v1",
        "claim_class": "OFFLINE-REPLAY",
        "result": result,
        "hardware_accessed": False,
        "capture_integrity": "PASS" if integrity_pass else "FAIL",
        "fixed_frame_decoding": frame_decoding,
        "frame_modulation": capture.get("transmission_control", {})
            .get("configuration", {}).get("frame_modulation", "UNKNOWN"),
        "frame_profile_id": profile_id,
        "frame_profile_name": ASK_FRAME_PROFILE_NAMES[profile_id],
        "profile_selection": (
            "capture-transmission-metadata" if recorded_profile_id is not None else
            "explicit-operator-override" if expected_profile_id is not None else
            "default-profile-0"
        ),
        "expected_frame_hex": expected_frame.hex(),
        "selected_metric": selected_name,
        "selected_decode": selected,
        "all_decodes": decodes,
        "input_files": inputs,
        "device_alias": capture.get("device_alias"),
        "receiver_firmware": capture.get("firmware"),
        "receiver_channel": capture.get("channel"),
        "receiver_window_k": capture.get("window_k", capture.get("estimator_window_k")),
        "receiver_sample_count": expected_samples,
        "raw_rx_iq_moment_snapshots": (
            None if "rxmom4u32" not in inputs else inputs["rxmom4u32"]
        ),
        "scope": (
            "Offline hash-checked decode of one saved finite IQ_EST capture. The E4 register and "
            "complex estimator are relative uncalibrated values; optional raw RX_IQ moment words "
            "remain uninterpreted. This replay does not access hardware "
            "or establish absolute RF amplitude, frequency, power, spectrum, EIRP or compliance."
        ),
    }
