"""Bounded, integrity-checked packed waveform interchange; no pickle/code loading."""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import numpy as np

FORMAT = "BYTEBANG-CAPTURE/1"
MAX_BYTES = 64 * 1024 * 1024
MAX_MANIFEST = 128 * 1024

@dataclass(frozen=True)
class Capture:
    packed: np.ndarray
    bit_count: int
    sample_rate: float
    manifest: dict

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def source_identity():
    root = Path(__file__).resolve().parents[2]
    try:
        actual = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=root,
                                         text=True, stderr=subprocess.DEVNULL).strip()
        if Path(actual).resolve() != root.resolve():
            raise ValueError("outer repository is not toolkit provenance")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip())
        return {"commit": commit, "dirty": dirty}
    except (OSError, ValueError, subprocess.CalledProcessError):
        embedded = root / "BYTEBANG-SOURCE.json"
        if embedded.is_file() and embedded.stat().st_size < 8192:
            try:
                value = json.loads(embedded.read_text(encoding="utf-8"))
                def valid_sha(item):
                    return isinstance(item, str) and len(item) == 40 and all(c in "0123456789abcdef" for c in item)
                if not isinstance(value, dict) or not valid_sha(value.get("commit")) or not valid_sha(value.get("tree")):
                    raise ValueError("invalid embedded source identity")
                return {"commit": value["commit"], "tree": value["tree"], "dirty": None,
                        "provenance": "declared package source receipt", "extracted_file_integrity": "NOT_CHECKED"}
            except (ValueError, OSError):
                return {"commit": None, "dirty": None, "provenance": "invalid embedded source receipt"}
        return {"commit": None, "dirty": None}

def _validate_count(count, rate, size):
    if type(count) is not int or not 0 < count <= MAX_BYTES * 8:
        raise ValueError("bit_count must be a bounded positive integer")
    if isinstance(rate, bool) or not isinstance(rate, (float, int)) or not math.isfinite(rate):
        raise ValueError("sample_rate must be finite")
    if not 1 <= rate <= 160_000_000 or size != (count + 7) // 8:
        raise ValueError("sample rate or packed size does not match bounded waveform")

def _validate_padding(data, count):
    unused = (-count) % 8
    if unused and data[-1] & ((1 << unused) - 1):
        raise ValueError("nonzero trailing bits outside declared waveform")

def save_capture(directory, waveform, *, source="SIMULATION", extra=None):
    if source not in {"SIMULATION", "REPLAY", "LIVE_DEVICE"}:
        raise ValueError("invalid source class")
    packed = np.asarray(waveform.packed)
    if packed.dtype != np.uint8 or packed.ndim != 1:
        raise ValueError("packed waveform must be uint8 vector")
    data = packed.tobytes()
    count, rate = waveform.bit_count, waveform.sample_rate
    _validate_count(count, rate, len(data))
    _validate_padding(data, count)
    manifest = {
        "format": FORMAT, "source": source,
        "evidence_class": "MODELLED" if source == "SIMULATION" else "UNQUALIFIED_CAPTURE",
        "created_utc": datetime.now(timezone.utc).isoformat(), "source_identity": source_identity(),
        "host": {"platform": platform.platform(), "python": platform.python_version(), "numpy": np.__version__},
        "packing": "MSB_FIRST", "byte_count": len(data), "bit_count": count,
        "sample_rate_hz": rate, "waveform_sha256": sha256(data), "duration_seconds": count / rate,
        "metadata": dict(waveform.metadata), "physical_observation": "NOT_RUN",
    }
    if extra is not None:
        manifest["analysis"] = extra
    encoded = json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n"
    if len(encoded) > MAX_MANIFEST:
        raise ValueError("manifest exceeds size limit")
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=False)
    (target / "waveform.bits").write_bytes(data)
    (target / "manifest.json").write_bytes(encoded)
    return manifest

def load_capture(directory):
    target = Path(directory)
    meta, raw = target / "manifest.json", target / "waveform.bits"
    if meta.is_symlink() or raw.is_symlink():
        raise ValueError("capture components must be regular files, not symlinks")
    if meta.stat().st_size > MAX_MANIFEST:
        raise ValueError("manifest exceeds size limit")
    manifest = json.loads(meta.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("unsupported capture format")
    if manifest.get("packing") != "MSB_FIRST" or manifest.get("source") not in {"SIMULATION", "REPLAY", "LIVE_DEVICE"}:
        raise ValueError("unsupported packing or source")
    size = raw.stat().st_size
    if size > MAX_BYTES:
        raise ValueError("waveform exceeds size limit")
    count, rate = manifest.get("bit_count"), manifest.get("sample_rate_hz")
    _validate_count(count, rate, size)
    if manifest.get("byte_count") != size:
        raise ValueError("manifest byte count mismatch")
    data = raw.read_bytes()
    if len(data) != size or sha256(data) != manifest.get("waveform_sha256"):
        raise ValueError("waveform integrity mismatch")
    _validate_padding(data, count)
    return Capture(np.frombuffer(data, dtype=np.uint8), count, rate, manifest)

def write_json(path, value):
    target = Path(path)
    encoded = json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(encoded)

def save_image(path, pixels, *, palette=None):
    from PIL import Image
    target = Path(path)
    if target.exists():
        raise FileExistsError(target)
    values = np.asarray(pixels)
    if values.dtype != np.uint8 or values.ndim not in (2, 3) or values.size > 320 * 240 * 4:
        raise ValueError("preview requires bounded uint8 pixels")
    if values.ndim == 3 and values.shape[-1] not in (3, 4):
        raise ValueError("invalid colour channel count")
    if palette is not None:
        lut = np.asarray(palette)
        if lut.dtype != np.uint8 or lut.shape != (256, 3) or values.ndim != 2:
            raise ValueError("palette requires 256 RGB entries")
        values = lut[values]
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(values).save(target)
