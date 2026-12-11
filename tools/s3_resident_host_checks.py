"""Independent end-to-end host checks for raw identity, IQS replay and FM validity."""
import argparse
import hashlib
import json
import struct
import subprocess
import zlib
from pathlib import Path

def records(path):
    data = path.read_bytes()
    offset = 0
    while offset < len(data):
        header = data[offset:offset + 64]
        assert len(header) == 64 and header[:6] == b"SRI2\x01" + header[5:6]
        assert struct.unpack_from("<H", header, 8)[0] == 64
        size = struct.unpack_from("<I", header, 12)[0]
        payload = data[offset + 64:offset + 64 + size]
        assert len(payload) == size
        assert zlib.crc32(payload, zlib.crc32(header[:60])) == struct.unpack_from("<I", header, 60)[0]
        yield {"kind": header[5], "flags": struct.unpack_from("<H", header, 6)[0],
            "encoding": struct.unpack_from("<H", header, 10)[0],
            "epoch": struct.unpack_from("<I", header, 24)[0],
            "first": struct.unpack_from("<Q", header, 32)[0],
            "time": struct.unpack_from("<Q", header, 40)[0],
            "stride": struct.unpack_from("<I", header, 52)[0],
            "count": struct.unpack_from("<I", header, 56)[0], "payload": payload}
        offset += 64 + size
    assert offset == len(data)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    assert not out.exists() or not any(out.iterdir()), "refuse evidence overwrite"
    out.mkdir(parents=True, exist_ok=True)
    engine = a.engine.resolve()
    checks = []
    def run(name, args, good=True):
        target = out / (name + ".sri")
        report = out / (name + ".json")
        result = subprocess.run([str(engine), "--output", str(target), "--report", str(report), *args],
                                capture_output=True, text=True, timeout=30)
        (out / (name + ".log")).write_text(result.stdout + result.stderr)
        assert (result.returncode == 0) == good, (name, result.returncode, result.stderr)
        if good:
            value = json.loads(report.read_text())
            assert value["status"] == "PASS"
            return target, value
        assert not target.exists(), "refusal must precede output creation"
        return None, None

    pairs = 4096
    raw = bytes(x for n in range(pairs) for x in ((17*n) & 255, (31*n) & 255))
    raw_path = out / "independent.iq8"
    raw_path.write_bytes(raw)
    origin = 2**53 + 29
    path, report = run("original-index-gap", ["--profile", "raw-reference", "--input", str(raw_path),
        "--generated-input", "--first-index", str(origin), "--epoch", "11", "--generation", "7",
        "--gap-at", "2048", "--gap-size", "13"])
    windows = [r for r in records(path) if r["kind"] == 1]
    assert b"".join(r["payload"] for r in windows) == raw
    offset = 0
    for r in windows:
        assert r["first"] == origin + offset + (13 if offset >= 2048 else 0)
        assert r["epoch"] == (12 if offset >= 2048 else 11)
        offset += r["count"]
    assert offset == pairs and report["first_index"] == str(origin)
    checks.append("IQ8 original bytes and >2^53 indices across explicit discontinuity")

    frames, expected = [], []
    first = origin
    for n in range(12):
        if n == 6:
            first += 17
        sequence = (0xfffffffe + n + (1 if n >= 6 else 0)) & 0xffffffff
        payload = raw[n * 512:(n + 1) * 512]
        flags = 1 if n == 6 else 2 if n == 8 else 0
        gain = 10 if n < 4 else 12
        header = struct.pack("<4sIQHBBHBB", b"IQS1", sequence, first, 256, 8, flags, 128, gain, 9)
        body = header + payload
        frames.append(body + struct.pack("<I", zlib.crc32(body)))
        expected.append({"sequence": sequence, "first_index": str(first), "count": 256,
            "decimation": 128, "bits": 8, "flags": flags, "gain": gain, "shift": 9,
            "mapped_epoch": 41 if n < 6 else 42})
        first += 256
    source = out / "independent.iqs"
    source.write_bytes(b"".join(frames))
    path, iq_report = run("iqs-original-frames", ["--profile", "raw-reference", "--input-iqs", str(source),
        "--rate", "125000", "--epoch", "41", "--generation", "19", "--source-config-id", "85"])
    windows = [r for r in records(path) if r["kind"] == 1]
    assert b"".join(r["payload"] for r in windows) == raw[:12 * 512]
    assert iq_report["source_kind"] == "ARCHIVED_IQS_REPLAY"
    assert iq_report["iqs_source"]["frames"] == expected
    assert iq_report["iqs_source"]["missing_samples"] == 17
    assert iq_report["iqs_source"]["missing_records"] == 1
    assert iq_report["iqs_source"]["raw_drop_flags"] == 1
    assert iq_report["iqs_source"]["gain_changes"] == 1
    for got, want in zip(windows, expected):
        assert got["first"] == int(want["first_index"]) and got["epoch"] == want["mapped_epoch"]
        assert got["time"] == 0 and got["flags"] & 8 and not got["flags"] & 16
    checks.append("IQS CRC, sequence wrap/loss, original gain/shift/indices, mapped epochs and replay provenance")
    path, _ = run("iqs-spectral-gap", ["--profile", "spectral-fast", "--input-iqs", str(source),
        "--rate", "125000", "--epoch", "41", "--fft", "128", "--hop", "128", "--average", "1"])
    spectra = [r for r in records(path) if r["kind"] == 2]
    assert len(spectra) == 24 and {r["epoch"] for r in spectra} == {41, 42}
    checks.append("spectral windows restart at IQS discontinuity without joining missing samples")
    for name, data in (("crc", source.read_bytes()[:-1] + bytes([source.read_bytes()[-1] ^ 1])),
                       ("truncated", source.read_bytes()[:-3]),
                       ("reordered", frames[1] + frames[0]),
                       ("text-prefix", b"console text\n" + source.read_bytes())):
        bad = out / ("invalid-" + name + ".iqs")
        bad.write_bytes(data)
        run("refuse-" + name, ["--input-iqs", str(bad), "--rate", "125000"], good=False)
    run("refuse-epoch-overflow", ["--input-iqs", str(source), "--rate", "125000", "--epoch", str(2**32-1)], good=False)
    run("refuse-iqs-relabel", ["--input-iqs", str(source), "--rate", "125000", "--first-index", "99"], good=False)
    checks.append("malformed, CRC, truncation, reorder, epoch overflow and source relabelling refusals")

    phase_data = b"\x40\x00" * 2048 + b"\x00\x00" * 2048 + b"\x00\x40" * 2048
    phase_source = out / "phase-gap.iq8"
    phase_source.write_bytes(phase_data)
    path, _ = run("rich-fm-validity", ["--profile", "channel", "--input", str(phase_source),
        "--generated-input", "--center-hz", "0", "--factor", "2", "--taps", "3", "--channel-format", "f32"])
    valid, invalid, zero_invalid = 0, 0, 0
    for r in records(path):
        if r["kind"] != 3:
            continue
        assert r["encoding"] == 8 and 1 <= r["count"] <= 64
        mask = struct.unpack_from("<Q", r["payload"], 20)[0]
        assert not mask >> r["count"]
        for n in range(r["count"]):
            i, q, envelope, fm = struct.unpack_from("<ffff", r["payload"], 28 + 16*n)
            present = bool(mask & (1 << n))
            valid += present
            invalid += not present
            if envelope == 0:
                assert not present
                zero_invalid += 1
    assert valid > 100 and invalid > 100 and zero_invalid > 100
    checks.append("per-output FM validity preserves undefined phase through zero-envelope intervals")
    original_digest = hashlib.sha256(source.read_bytes()).hexdigest()
    refused = subprocess.run([str(engine), "--input-iqs", str(source), "--output", str(source), "--rate", "125000"],
                             capture_output=True, timeout=30)
    assert refused.returncode and hashlib.sha256(source.read_bytes()).hexdigest() == original_digest
    checks.append("source overwrite refusal preserves authenticated input")
    result = {"schema": "sri-host-integration-checks/1", "status": "PASS", "checks": checks,
        "source_commit": report["source_commit"], "source_dirty": report.get("source_dirty", True), "engine_sha256": hashlib.sha256(engine.read_bytes()).hexdigest(),
        "hardware_execution": "NOT_RUN", "fm_valid_outputs": valid, "fm_invalid_outputs": invalid}
    (out / "host-checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))

if __name__ == "__main__":
    main()
