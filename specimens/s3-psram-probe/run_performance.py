"""Measure radio-disabled internal/quad-PSRAM store kernels on an installed app."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time


def validate(records):
    info = [r for r in records if r['type'] == 'info']
    if len(info) != 1 or info[0].get('profile') != 's3-quad-psram-perf-0.1.0':
        raise ValueError('wrong performance firmware identity')
    if (not info[0]['initialized'] or info[0]['physical_bytes'] != 2097152
            or info[0]['cpu_mhz'] != 240 or info[0]['psram_mhz'] != 40):
        raise ValueError('unexpected memory/CPU configuration')
    if info[0]['radio_initialized'] is not False:
        raise ValueError('radio state failed')
    done = [r for r in records if r['type'] == 'done']
    if len(done) != 1 or done[0]['radio_initialized'] is not False:
        raise ValueError('missing radio-off completion')
    kernels = [r for r in records if r['type'] in ('record_write', 'stream_write')]
    keys = {(r['type'], r['memory'], r.get('cache')) for r in kernels}
    expected = {('record_write', m, c) for m in ('internal', 'psram') for c in ('warm', 'evicted')}
    expected |= {('stream_write', m, None) for m in ('internal', 'psram')}
    if len(kernels) != 6 or keys != expected or len(records) != 8:
        raise ValueError('missing, duplicate or unexpected kernel records')
    results = []
    for r in kernels:
        if r['errors'] or r['repetitions'] != 31 or not 0 < r['min_cycles'] <= r['median_cycles'] <= r['max_cycles']:
            raise ValueError('kernel content or timing check failed')
        expected_bytes = 14400 if r['type'] == 'record_write' else 65536
        if r['bytes'] != expected_bytes or (r['type'] == 'record_write' and r['records'] != 1200):
            raise ValueError('workload size changed')
        result = dict(r)
        result['median_us_at_configured_cpu'] = r['median_cycles'] / 240
        if r['type'] == 'record_write':
            result['median_cycles_per_record'] = r['median_cycles'] / 1200
        else:
            result['cached_store_loop_mib_per_second'] = (65536 / 1048576) / (r['median_cycles'] / 240_000_000)
        results.append(result)
    return results


def read_until(port, records, kind):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        line = port.readline()
        if b'MPERF ' in line:
            item = json.loads(line.split(b'MPERF ', 1)[1])
            records.append(item)
            if item['type'] == kind:
                return
    raise TimeoutError(f'no {kind} record')


def main():
    import serial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    record = {'schema': 's3-quad-psram-performance/1', 'port': args.port,
              'created_utc': datetime.now(timezone.utc).isoformat(), 'result': 'FAIL',
              'image_sha256': hashlib.sha256(args.image.read_bytes()).hexdigest().upper(),
              'records': [], 'error': None,
              'scope': 'cache-backed CPU store kernels; no RF, DMA or USB bandwidth measurement'}
    try:
        port = serial.Serial(port=None, baudrate=115200, timeout=0.3)
        port.dtr = port.rts = False
        port.port = args.port
        with port:
            time.sleep(2)
            port.reset_input_buffer()
            port.write(b'INFO?\n')
            read_until(port, record['records'], 'info')
            if record['records'][0].get('profile') != 's3-quad-psram-perf-0.1.0':
                raise ValueError('incorrect firmware; BENCH not sent')
            port.write(b'BENCH\n')
            read_until(port, record['records'], 'done')
        record['analysis'] = validate(record['records'])
        record['result'] = 'PASS'
    except Exception as exc:
        record['error'] = f'{type(exc).__name__}: {exc}'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': record['result'], 'error': record['error']}))
    return 0 if record['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
