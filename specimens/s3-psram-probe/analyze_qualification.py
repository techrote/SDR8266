"""Offline hash/CRC/index replay of the quad-PSRAM receiver and memory runs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 's3-rabbit-hole/tools'))
from iqs_telemetry import parse_block
from run_performance import validate as validate_performance

HEADER = struct.Struct('<4sIQHBBHBB')


def parse_iqs(raw):
    offset, expected_index, expected_sequence = 0, 0, 0
    frames = []
    while offset < len(raw):
        header = raw[offset:offset + HEADER.size]
        if len(header) != HEADER.size:
            raise ValueError('truncated IQS header')
        magic, sequence, index, count, bits, flags, decimation, gain, shift = HEADER.unpack(header)
        if (magic != b'IQS1' or sequence != expected_sequence or index != expected_index
                or not count or bits != 8 or flags or decimation != 128 or shift != 7):
            raise ValueError('IQS identity, settings or continuity mismatch')
        end = offset + HEADER.size + count * 2
        if end + 4 > len(raw):
            raise ValueError('truncated IQS payload/CRC')
        expected_crc, = struct.unpack_from('<I', raw, end)
        if zlib.crc32(raw[offset:end]) & 0xFFFFFFFF != expected_crc:
            raise ValueError('IQS CRC mismatch')
        frames.append((sequence, index, count))
        expected_sequence += 1
        expected_index += count
        offset = end + 4
    if not frames:
        raise ValueError('empty IQS stream')
    return frames


def verified_file(directory, metadata):
    data = (directory / metadata['artifact']).read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != metadata['artifact_sha256'].upper():
        raise ValueError('artifact hash mismatch')
    return data


def analyze(root):
    runs = []
    for n in (1, 2, 3):
        directory = root / f'quad-iqtel2-run{n}'
        receipt = json.loads((directory / 'com27-iqs-telemetry-experiment.json').read_text())
        stream = receipt['iqs_stream']
        if stream['result'] != 'PASS' or stream['continuity'] != 'PASS':
            raise ValueError('receiver did not pass')
        if any(c['result'] != 'PASS' for c in receipt['idle_checks']):
            raise ValueError('receiver off-state gate failed')
        frames = parse_iqs(verified_file(directory, stream))
        telemetry = parse_block(verified_file(directory, stream['transport_telemetry']))
        if not telemetry.complete or len(telemetry.events) != len(frames):
            raise ValueError('incomplete telemetry')
        for frame, event in zip(frames, telemetry.events):
            if (frame[:2] != (event['frame_sequence'], event['sample_index'])
                    or not event['enqueued']):
                raise ValueError('telemetry/frame mismatch')
        trace_meta = stream['telemetry_host_read_trace']
        trace_bytes = verified_file(directory, trace_meta)
        if trace_meta.get('compression') == 'gzip':
            trace_bytes = gzip.decompress(trace_bytes)
            if hashlib.sha256(trace_bytes).hexdigest().upper() != trace_meta['uncompressed_sha256']:
                raise ValueError('uncompressed trace hash mismatch')
        json.loads(trace_bytes)
        times = [e['enqueue_us_from_start'] for e in telemetry.events]
        intervals = [b-a for a,b in zip(times,times[1:])]
        runs.append({
            'run': n, 'result': 'PASS', 'frames': len(frames),
            'samples': sum(f[2] for f in frames),
            'capture_elapsed_us': telemetry.header['capture_elapsed_us'],
            'payload_goodput_bytes_per_second': stream['host_payload_goodput_bytes_per_second'],
            'queue_high_water_bytes': telemetry.header['queue_high_water_bytes'],
            'fifo_accept_calls': telemetry.header['accepted_write_calls'],
            'fifo_zero_writes': telemetry.header['zero_write_attempts'],
            'queue_remaining_bytes': telemetry.header['queue_remaining_bytes'],
            'enqueue_interval_us': {'min': min(intervals), 'median': statistics.median(intervals), 'max': max(intervals)},
            'image_sha256': receipt['firmware_image_sha256'],
        })
    if len({r['image_sha256'] for r in runs}) != 1:
        raise ValueError('receiver images differ')
    memory = []
    for n in (1, 2):
        receipt = json.loads((root / f'com27-memory-performance-{n}.json').read_text())
        if receipt['result'] != 'PASS':
            raise ValueError('memory performance run failed')
        memory.append({'run': n, 'image_sha256': receipt['image_sha256'],
                       'kernels': validate_performance(receipt['records'])})
    return {'schema': 's3-quad-psram-qualification/1', 'result': 'PASS',
            'receiver_runs': runs, 'total_frames': sum(r['frames'] for r in runs),
            'total_samples': sum(r['samples'] for r in runs), 'memory_runs': memory,
            'scope': 'COM27 only; finite receiver transport and CPU memory kernels; no calibrated RF claims'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence_directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.evidence_directory)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': result['result'], 'frames': result['total_frames'],
                      'samples': result['total_samples']}))


if __name__ == '__main__':
    main()
