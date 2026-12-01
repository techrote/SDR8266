"""Run an already-flashed radio-disabled PSRAM probe and validate its records."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time


def expected_fnv(size, iteration):
    value = 2166136261
    for i in range(size):
        byte = ((i * 73 + (i >> 8) * 19 + iteration * 97) ^ (i >> 16)) & 255
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def validate(records):
    infos = [r for r in records if r['type'] == 'info']
    if len(infos) != 1:
        raise ValueError('expected one info response')
    info = infos[0]
    if (info.get('profile') != 's3-psram-probe-0.1.0' or not info.get('initialized')
            or info.get('physical_bytes') != 2 * 1024 * 1024
            or info.get('mode') != 'quad' or info.get('clock_mhz') != 40):
        raise ValueError('unexpected PSRAM configuration or capacity')
    if any(r.get('radio_initialized', False) for r in records):
        raise ValueError('unexpected radio state')
    blocks = [r for r in records if r['type'] == 'block']
    expected = {(n, p) for n in (14536, 65536, 1048576) for p in range(3)}
    if len(blocks) != 9 or {(r['bytes'], r['pass']) for r in blocks} != expected:
        raise ValueError('missing or duplicate block checks')
    for r in blocks:
        if (not r.get('external') or r['zero_errors'] or r['errors']
                or r['fnv1a32'] != expected_fnv(r['bytes'], r['pass'])):
            raise ValueError('PSRAM content or host checksum mismatch')
    releases = [r for r in records if r['type'] == 'released']
    if len(releases) != 3 or {r['bytes'] for r in releases} != {14536, 65536, 1048576}:
        raise ValueError('missing allocation release')
    if any(r['heap_free_before'] != r['heap_free_after'] for r in releases):
        raise ValueError('PSRAM heap did not recover')
    allocations = [r for r in records if r['type'] == 'allocation']
    if len(allocations) != 1 or allocations[0] != {
        'type': 'allocation', 'bytes': 14536, 'injected': True,
        'allocated': False, 'radio_initialized': False,
    }:
        raise ValueError('forced allocation failure did not fail closed')


def receive(device, records, stop_type, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = device.readline()
        if b'SPROBE ' not in line:
            continue
        record = json.loads(line.split(b'SPROBE ', 1)[1])
        records.append(record)
        if record['type'] == stop_type:
            return
    raise TimeoutError(f'waiting for {stop_type}')


def main():
    import serial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    records = []
    result, error = 'FAIL', None
    try:
        device = serial.Serial(port=None, baudrate=115200, timeout=0.3)
        device.dtr, device.rts, device.port = False, False, args.port
        with device:
            # Discard startup logs; the firmware remains responsive after boot.
            time.sleep(2)
            device.reset_input_buffer()
            device.write(b'INFO?\n')
            receive(device, records, 'info')
            if records[-1].get('profile') != 's3-psram-probe-0.1.0':
                raise ValueError('incorrect firmware; no tests sent')
            device.write(b'TEST\n')
            receive(device, records, 'done')
            device.write(b'FAIL\n')
            receive(device, records, 'allocation')
        validate(records)
        result = 'PASS'
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
    receipt = {
        'schema': 's3-psram-probe-physical/1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'port': args.port, 'result': result, 'error': error,
        'image_sha256': hashlib.sha256(args.image.read_bytes()).hexdigest().upper(),
        'records': records,
        'scope': 'radio-disabled memory probe; not RF acquisition or telemetry qualification',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': result, 'error': error, 'records': len(records)}))
    return 0 if result == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
