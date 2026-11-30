"""Replay and rehearse S3 spool arithmetic/model cases; optionally query baseline status.

This preparation tool has no firmware build/flash, reset, RX or TX command path.
Physical spool implementation and results are recorded in the specimen evidence.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import statistics
import time

ROOT = Path(__file__).resolve().parents[2]
PLAN = Path(__file__).with_name('plan.json')
RESTORE_SHA = '9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D'
BASELINE_SHA = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
BASELINE_PATCH_SHA = '8001990E4CA6AD1AD92BB4D54B67032471524E94109B04DE27AA80866B52853A'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def load_plan(path=PLAN):
    plan = json.loads(Path(path).read_text(encoding='utf-8'))
    fixed = {
        'schema': 's3-psram-spool-plan/1', 'experiment': 'S3-PSRAM-SPOOL-001',
        'psram_mode': 'quad', 'psram_clock_mhz': 40, 'reported_psram_bytes': 2097152,
        'capture_ms': 4500, 'nominal_complex_rate_hz': 125000, 'component_bits': 8,
        'decimation': 128, 'rate_code': 6, 'max_pairs_per_frame': 512,
        'iqs_header_bytes': 24, 'iqs_crc_bytes': 4, 'spool_frame_capacity': 1200,
        'spool_byte_capacity': 1262400, 'guard_bytes_each': 32,
        'telemetry_reserve_bytes': 14536, 'minimum_unallocated_psram_reserve_bytes': 262144,
        'internal_queue_bytes': 16384,
        'baseline_image_sha256': BASELINE_SHA,
        'baseline_patch_sha256_lf': BASELINE_PATCH_SHA,
    }
    for key, value in fixed.items():
        if type(plan.get(key)) is not type(value) or plan[key] != value:
            raise ValueError(f'unreviewed plan setting: {key}')
    if plan['restore_image_sha256'] != RESTORE_SHA:
        raise ValueError('unreviewed restoration image')
    return plan


def budget(plan):
    pairs = math.ceil(plan['nominal_complex_rate_hz'] * plan['capture_ms'] / 1000)
    frames = math.ceil(pairs / plan['max_pairs_per_frame'])
    per_pair = 2 * plan['component_bits'] // 8
    wire = pairs * per_pair + frames * (plan['iqs_header_bytes'] + plan['iqs_crc_bytes'])
    allocations = plan['spool_byte_capacity'] + 2 * plan['guard_bytes_each'] + plan['telemetry_reserve_bytes']
    after = plan['reported_psram_bytes'] - allocations
    if frames >= plan['spool_frame_capacity'] or wire >= plan['spool_byte_capacity']:
        raise ValueError('nominal capture exceeds capped spool')
    if after < plan['minimum_unallocated_psram_reserve_bytes']:
        raise ValueError('insufficient nominal PSRAM reserve')
    return {
        'nominal_pairs': pairs, 'nominal_frames': frames, 'nominal_framed_bytes': wire,
        'spool_slack_bytes_at_nominal_rate': plan['spool_byte_capacity'] - wire,
        'external_allocation_bytes_including_guards_and_telemetry': allocations,
        'remaining_reported_psram_bytes': after,
        'runtime_gate': 'actual free and largest block plus full allocation/guard/CRC checks before radio start',
        'scope': 'arithmetic admission only; nominal rate is not RF sample-clock calibration',
    }


class SpoolModel:
    """Host-only whole-frame bounded spool oracle, not an embedded implementation."""
    def __init__(self, capacity, frame_capacity, guard_bytes=32, fail_allocation=False):
        if min(capacity, frame_capacity, guard_bytes) <= 0:
            raise ValueError('positive bounds required')
        self.capacity, self.frame_capacity, self.guard_bytes = capacity, frame_capacity, guard_bytes
        self.memory = None if fail_allocation else bytearray(b'\xA5' * guard_bytes + b'\0' * capacity + b'\x5A' * guard_bytes)
        self.used = self.frames = 0
        self.active = self.radio = self.overflow = False
        self.disabled = False
        self.state = 'unavailable' if fail_allocation else 'prepared'

    def check_guards(self):
        if (self.memory is None
                or self.memory[:self.guard_bytes] != b'\xA5' * self.guard_bytes
                or self.memory[-self.guard_bytes:] != b'\x5A' * self.guard_bytes):
            self.active = self.radio = False
            self.disabled = True
            self.state = 'failed'
            raise RuntimeError('spool guard corruption or unavailable allocation')

    def start(self):
        if self.memory is None or self.state != 'prepared':
            raise RuntimeError('capture unavailable')
        self.check_guards()
        self.active = self.radio = True
        self.state = 'capturing'

    def append(self, frame):
        if not self.active or not self.radio or not frame:
            raise RuntimeError('no active capture or empty frame')
        if self.frames >= self.frame_capacity or len(frame) > self.capacity - self.used:
            self.overflow = self.disabled = True
            self.active = self.radio = False
            self.state = 'failed'
            return False
        begin = self.guard_bytes + self.used
        self.memory[begin:begin + len(frame)] = frame
        self.used += len(frame)
        self.frames += 1
        return True

    def stop(self, *, verified_radio_off):
        if self.state != 'capturing':
            raise RuntimeError('no capture to stop')
        self.active = False
        self.radio = verified_radio_off is not True
        self.state = 'complete' if verified_radio_off is True else 'failed'
        if self.state == 'complete':
            self.check_guards()

    def export(self):
        if self.memory is None or self.state != 'complete' or self.active or self.radio or self.overflow or not self.frames:
            raise RuntimeError('export requires completed radio-off non-overflow capture')
        self.check_guards()
        self.state = 'exported'
        return bytes(self.memory[self.guard_bytes:self.guard_bytes + self.used])


def qualification_module():
    folder = ROOT / 'specimens/s3-psram-probe'
    sys.path.insert(0, str(folder))
    spec = importlib.util.spec_from_file_location('spool_prior_qualification', folder / 'analyze_qualification.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rehearse(plan, root=ROOT):
    module = qualification_module()
    baseline = module.analyze(root / plan['baseline_evidence'])
    runs = []
    for n in (1, 2, 3):
        directory = root / plan['baseline_evidence'] / f'quad-iqtel2-run{n}'
        meta = json.loads((directory / 'com27-iqs-telemetry-experiment.json').read_text())['iqs_stream']
        raw = module.verified_file(directory, meta)
        frames = module.parse_iqs(raw)
        spool = SpoolModel(plan['spool_byte_capacity'], plan['spool_frame_capacity'], plan['guard_bytes_each'])
        spool.start()
        offset = 0
        for _, _, count in frames:
            size = plan['iqs_header_bytes'] + count * 2 + plan['iqs_crc_bytes']
            if not spool.append(raw[offset:offset + size]):
                raise ValueError('retained capture overflowed proposed spool')
            offset += size
        try:
            spool.export()
        except RuntimeError:
            pass
        else:
            raise ValueError('premature export was not rejected')
        spool.stop(verified_radio_off=True)
        exported = spool.export()
        if exported != raw or module.parse_iqs(exported) != frames:
            raise ValueError('spool changed raw frames')
        telemetry = module.parse_block(module.verified_file(directory, meta['transport_telemetry']))
        trace_meta = meta['telemetry_host_read_trace']
        trace_data = module.verified_file(directory, trace_meta)
        if trace_meta.get('compression') == 'gzip':
            trace_data = gzip.decompress(trace_data)
            if digest(trace_data) != trace_meta['uncompressed_sha256']:
                raise ValueError('decompressed timing trace hash mismatch')
        completions = [r for r in json.loads(trace_data) if r['phase'] == 'iqs-frame-crc']
        if len(completions) != len(frames) or any(r['requested_bytes'] != 4 or r['returned_bytes'] != 4 for r in completions):
            raise ValueError('host CRC-read timing does not cover every frame')
        host_gaps = [(b['end_ns'] - a['end_ns']) / 1000 for a, b in zip(completions, completions[1:])]
        events = telemetry.events
        device_gaps = [b['enqueue_us_from_start'] - a['enqueue_us_from_start'] for a, b in zip(events, events[1:])]
        def gap_summary(gaps):
            return {'intervals': len(gaps), 'min_us': min(gaps), 'median_us': statistics.median(gaps),
                    'max_us': max(gaps), 'below_1ms': sum(g < 1000 for g in gaps),
                    'above_10ms': sum(g > 10000 for g in gaps)}
        runs.append({'run': n, 'result': 'PASS', 'frames': len(frames), 'bytes': len(raw),
                     'sha256': digest(raw), 'free_spool_bytes': spool.capacity - spool.used,
                     'saved_host_crc_completion_gaps': gap_summary(host_gaps),
                     'saved_device_enqueue_gaps': gap_summary(device_gaps),
                     'timing_scope': 'descriptive intervals on separate clocks; no host/device clock alignment'})
    # Byte-capacity failure must reject an entire frame without a partial write.
    tiny = SpoolModel(8, 2)
    tiny.start()
    if not tiny.append(b'123456'):
        raise ValueError('first capacity fixture frame rejected')
    before = bytes(tiny.memory)
    if tiny.append(b'789') or bytes(tiny.memory) != before or tiny.used != 6 or tiny.radio:
        raise ValueError('capacity failure was not atomic and inactive')
    try:
        tiny.export()
    except RuntimeError:
        pass
    else:
        raise ValueError('overflow capture was exported as valid')
    failed = SpoolModel(8, 2, fail_allocation=True)
    try:
        failed.start()
    except RuntimeError:
        pass
    else:
        raise ValueError('allocation-failed capture started')
    guarded = SpoolModel(8, 2)
    guarded.start()
    guarded.append(b'abc')
    guarded.stop(verified_radio_off=True)
    guarded.memory[0] ^= 1
    try:
        guarded.export()
    except RuntimeError:
        pass
    else:
        raise ValueError('guard-corrupted capture was exported')
    return {'result': 'PASS', 'input_claim_class': 'retained physical captures',
            'execution_claim_class': 'offline host model only', 'baseline_total_frames': baseline['total_frames'],
            'runs': runs, 'negative_cases': ['premature export', 'atomic capacity failure', 'allocation failure', 'guard corruption'],
            'scope': 'does not measure embedded allocation, timing, PSRAM bandwidth or new RF capture'}


SAFEINFO = ('SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 '
            'nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000')
CAPS = 'CAPS VERSION SAFEINFO FREQ RX_CAP RX_SPEC RX_IQS RX_IQS_TEL RX_RINGCAP'


def selected_board(manifest, board_id):
    if (manifest.get('schema') != 's3-luna-ready/1'
            or manifest.get('baseline_image_sha256') != BASELINE_SHA
            or manifest.get('restore_image_sha256') != RESTORE_SHA):
        raise ValueError('unreviewed board manifest or firmware identity; no port opened')
    boards = manifest.get('boards', [])
    if len(boards) != 2 or {b.get('board_id') for b in boards} != {'S3-A', 'S3-B'}:
        raise ValueError('board manifest must uniquely identify the allocated pair')
    board = next((b for b in boards if b['board_id'] == board_id), None)
    if board is None:
        raise ValueError('selected board is not allocated')
    required = {'chip': 'ESP32-S3', 'flash_bytes': 4194304, 'psram_bytes': 2097152,
                'usb_vid': 0x303A, 'usb_pid': 0x1001, 'private_identity_enrolled': True,
                'app_sha256': BASELINE_SHA, 'app_write_verified': True,
                'idle_status_verified': True, 'safeinfo_reply': SAFEINFO, 'caps_reply': CAPS}
    for key, value in required.items():
        if type(board.get(key)) is not type(value) or board[key] != value:
            raise ValueError(f'board manifest admission failed: {key}')
    if not isinstance(board.get('version_reply'), str) or not board['version_reply'].startswith('VERSION '):
        raise ValueError('board manifest lacks qualified VERSION response')
    version = json.loads(board['version_reply'][8:])
    if (version.get('revision') != '3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty'
            or version.get('profile') != 'esp32s3'):
        raise ValueError('board manifest VERSION is not the qualified S3 baseline')
    return board


def private_usb_serial(identity_map, board_id):
    if identity_map.get('schema') != 's3-private-board-identities/1':
        raise ValueError('unexpected private identity map schema')
    boards = identity_map.get('boards', [])
    if len(boards) != 2 or {b.get('board_id') for b in boards} != {'S3-A', 'S3-B'}:
        raise ValueError('private identity map must uniquely enroll the allocated pair')
    if any(not isinstance(b.get('usb_serial_number'), str) or not b['usb_serial_number'].strip() for b in boards):
        raise ValueError('private identity map lacks a usable USB identity')
    if len({b['usb_serial_number'].strip().casefold() for b in boards}) != 2:
        raise ValueError('private USB identities are not unique')
    matches = [b for b in boards if b.get('board_id') == board_id]
    if len(matches) != 1 or not isinstance(matches[0].get('usb_serial_number'), str) or not matches[0]['usb_serial_number'].strip():
        raise ValueError('selected board lacks a unique enrolled USB identity')
    return matches[0]['usb_serial_number'].strip().casefold()


def probe(board, identity_map, audit):
    """Only enrolled USB identity may select a port; never publish its value."""
    enrolled = private_usb_serial(identity_map, board['board_id'])
    import serial
    from serial.tools import list_ports
    found = [p for p in list_ports.comports()
             if isinstance(p.serial_number, str) and p.serial_number.strip().casefold() == enrolled]
    if len(found) != 1:
        return {'result': 'BLOCKED', 'reason': 'enrolled S3 USB identity absent or ambiguous; no port opened',
                'board_id': board['board_id']}
    endpoint = found[0]
    if (endpoint.vid, endpoint.pid) != (0x303A, 0x1001):
        return {'result': 'BLOCKED', 'reason': 'unexpected enrolled USB endpoint; no port opened',
                'board_id': board['board_id']}
    port = serial.Serial(port=None, baudrate=115200, timeout=0.25)
    port.dtr = port.rts = False
    port.port = endpoint.device
    audit['selected_board_id'] = board['board_id']
    audit['selected_port'] = endpoint.device
    with port:
        time.sleep(2)
        port.reset_input_buffer()
        replies = {}
        for command, expected in [('SAFEINFO?', SAFEINFO), ('VERSION?', board['version_reply']), ('CAPS', CAPS)]:
            audit['commands_attempted'].append(command)
            raw = (command + '\n').encode('ascii')
            written = port.write(raw)
            if written != len(raw):
                raise RuntimeError('short read-only command write')
            audit['commands_sent'].append(command)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                line = port.readline().decode('ascii', errors='replace').strip()
                # An early startup log may prefix the first reply; it may not
                # replace any part of the exact expected status/version/caps.
                if line == expected or line.endswith(expected):
                    replies[command] = expected
                    break
            else:
                raise TimeoutError(f'no qualified response to {command}')
    return {'result': 'PASS', 'port': endpoint.device, 'board_id': board['board_id'],
            'manifest_port': board.get('port'), 'relocated': endpoint.device.upper() != board.get('port', '').upper(),
            'read_only': True, 'replies': replies, 'usb_vid': '303A', 'usb_pid': '1001',
            'private_identity_matched': True, 'baseline_image_sha256': BASELINE_SHA,
            'scope': 'enrolled USB identity and exact baseline status only; no flash readback or actual spool allocation'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--probe-board', choices=['S3-A', 'S3-B'])
    parser.add_argument('--board-manifest', type=Path)
    parser.add_argument('--identity-map', type=Path)
    args = parser.parse_args()
    if args.probe_board and (not args.board_manifest or not args.identity_map):
        parser.error('--board-manifest and --identity-map are required for read-only physical preflight')
    if not args.probe_board and (args.board_manifest or args.identity_map):
        parser.error('--probe-board is required when specifying physical identity inputs')
    if args.output_dir.exists():
        parser.error('output directory must be new; evidence is never overwritten')
    args.output_dir.mkdir(parents=True)
    result = {'schema': 's3-psram-spool-preparation/1', 'created_utc': datetime.now(timezone.utc).isoformat(),
              'preparation': 'FAIL', 'hardware_preflight': {'result': 'NOT-RUN'},
              'physical_spool_capture': 'NOT-RUN by this preparation tool',
              'candidate_firmware': 'BUILT; see specimen build receipt',
              'commands_attempted': [], 'commands_sent': [], 'error': None}
    try:
        plan = load_plan()
        result['plan_sha256_lf'] = digest(PLAN.read_bytes().replace(b'\r\n', b'\n'))
        image = (ROOT / plan['baseline_image']).read_bytes()
        if digest(image) != plan['baseline_image_sha256']:
            raise ValueError('qualified baseline image hash mismatch')
        patch = (ROOT / plan['baseline_patch']).read_bytes().replace(b'\r\n', b'\n')
        if digest(patch) != plan['baseline_patch_sha256_lf']:
            raise ValueError('qualified baseline patch hash mismatch')
        result['budget'] = budget(plan)
        result['rehearsal'] = rehearse(plan)
        result['preparation'] = 'PASS'
        if args.probe_board:
            result['hardware_preflight'] = {'result': 'FAIL', 'reason': 'preflight attempted but not completed'}
            board = selected_board(json.loads(args.board_manifest.read_text()), args.probe_board)
            identity_map = json.loads(args.identity_map.read_text())
            result['board_manifest_sha256'] = digest(args.board_manifest.read_bytes())
            result['hardware_preflight'] = probe(board, identity_map, result)
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    receipt = args.output_dir / 'preparation.json'
    receipt.write_bytes((json.dumps(result, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'preparation': result['preparation'], 'hardware_preflight': result['hardware_preflight']['result'],
                      'physical_spool_capture': result['physical_spool_capture'], 'error': result['error']}))
    return 0 if result['preparation'] == 'PASS' and result['error'] is None and result['hardware_preflight']['result'] != 'BLOCKED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
