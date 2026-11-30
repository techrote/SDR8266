import copy
import importlib.util
import itertools
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('s3_spool_prepare', ROOT / 'specimens/s3-spool/prepare.py')
PREP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREP)


def manifest():
    version = 'VERSION ' + json.dumps({'revision': '3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty',
                                     'profile': 'esp32s3', 'build_timestamp': 'fixture'})
    boards = []
    for board_id, port in [('S3-A', 'COM16'), ('S3-B', 'COM27')]:
        boards.append({'board_id': board_id, 'port': port, 'chip': 'ESP32-S3',
                       'flash_bytes': 4194304, 'psram_bytes': 2097152,
                       'usb_vid': 0x303A, 'usb_pid': 0x1001,
                       'private_identity_enrolled': True, 'app_sha256': PREP.BASELINE_SHA,
                       'app_write_verified': True, 'idle_status_verified': True,
                       'safeinfo_reply': PREP.SAFEINFO, 'version_reply': version,
                       'caps_reply': PREP.CAPS})
    return {'schema': 's3-luna-ready/1', 'baseline_image_sha256': PREP.BASELINE_SHA,
            'restore_image_sha256': PREP.RESTORE_SHA, 'boards': boards}


def identity_map():
    return {'schema': 's3-private-board-identities/1',
            'boards': [{'board_id': 'S3-A', 'usb_serial_number': 'fixture-a'},
                       {'board_id': 'S3-B', 'usb_serial_number': 'fixture-b'}]}


class SpoolModelTests(unittest.TestCase):
    def test_budget_has_exact_caps_and_reported_reserve(self):
        result = PREP.budget(PREP.load_plan())
        self.assertEqual(result['nominal_pairs'], 562500)
        self.assertEqual(result['nominal_frames'], 1099)
        self.assertEqual(result['nominal_framed_bytes'], 1155772)
        self.assertEqual(result['external_allocation_bytes_including_guards_and_telemetry'], 1277000)
        self.assertEqual(result['remaining_reported_psram_bytes'], 820152)

    def test_unreviewed_plan_values_and_identity_are_rejected(self):
        for field, value in [('capture_ms', 5000), ('capture_ms', True),
                             ('spool_byte_capacity', 1262401),
                             ('baseline_image_sha256', '0' * 64),
                             ('baseline_patch_sha256_lf', '0' * 64)]:
            with tempfile.TemporaryDirectory() as directory:
                plan = PREP.load_plan()
                plan[field] = value
                path = Path(directory) / 'plan.json'
                path.write_text(json.dumps(plan))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    PREP.load_plan(path)

    def test_export_requires_verified_stop_and_is_once_only(self):
        spool = PREP.SpoolModel(8, 2)
        spool.start()
        self.assertTrue(spool.append(b'abc'))
        with self.assertRaises(RuntimeError):
            spool.export()
        spool.stop(verified_radio_off=True)
        self.assertEqual(spool.export(), b'abc')
        for action in [spool.start, spool.export, lambda: spool.append(b'x')]:
            with self.assertRaises(RuntimeError):
                action()

    def test_failed_or_nonboolean_stop_cannot_export(self):
        for verified in [False, None, 1]:
            spool = PREP.SpoolModel(8, 2)
            spool.start()
            spool.append(b'abc')
            spool.stop(verified_radio_off=verified)
            self.assertTrue(spool.radio)
            with self.assertRaises(RuntimeError):
                spool.export()

    def test_byte_and_frame_overflow_are_atomic_and_inactive(self):
        for capacity, frames, first, rejected in [(8, 2, b'123456', b'789'),
                                                   (12, 1, b'abc', b'def')]:
            spool = PREP.SpoolModel(capacity, frames)
            spool.start()
            spool.append(first)
            before = bytes(spool.memory)
            self.assertFalse(spool.append(rejected))
            self.assertEqual(bytes(spool.memory), before)
            self.assertEqual(spool.used, len(first))
            self.assertEqual(spool.frames, 1)
            self.assertFalse(spool.active)
            self.assertFalse(spool.radio)
            with self.assertRaises(RuntimeError):
                spool.export()

    def test_allocation_failure_never_starts(self):
        spool = PREP.SpoolModel(8, 2, fail_allocation=True)
        with self.assertRaises(RuntimeError):
            spool.start()
        self.assertFalse(spool.radio)
        self.assertEqual(spool.state, 'unavailable')

    def test_corrupt_prefix_or_suffix_guard_blocks_start(self):
        for index in [0, -1]:
            spool = PREP.SpoolModel(8, 2)
            spool.memory[index] ^= 1
            with self.assertRaises(RuntimeError):
                spool.start()
            self.assertFalse(spool.radio)
            self.assertEqual(spool.state, 'failed')

    def test_corrupt_guard_blocks_stop_or_export(self):
        for corruption_stage in ['before_stop', 'before_export']:
            spool = PREP.SpoolModel(8, 2)
            spool.start()
            spool.append(b'abc')
            if corruption_stage == 'before_stop':
                spool.memory[-1] ^= 1
                with self.assertRaises(RuntimeError):
                    spool.stop(verified_radio_off=True)
            else:
                spool.stop(verified_radio_off=True)
                spool.memory[0] ^= 1
            with self.assertRaises(RuntimeError):
                spool.export()

    def test_existing_output_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            sentinel = Path(directory) / 'preparation.json'
            sentinel.write_bytes(b'keep evidence')
            with mock.patch('sys.argv', ['prepare.py', '--output-dir', directory]), \
                 self.assertRaises(SystemExit) as caught:
                PREP.main()
            self.assertEqual(caught.exception.code, 2)
            self.assertEqual(sentinel.read_bytes(), b'keep evidence')

    def test_retained_frames_rehearse_without_hardware(self):
        result = PREP.rehearse(PREP.load_plan())
        self.assertEqual(result['result'], 'PASS')
        self.assertEqual(result['execution_claim_class'], 'offline host model only')
        self.assertEqual(sum(r['frames'] for r in result['runs']), 3297)


class BaselinePreflightTests(unittest.TestCase):
    def test_manifest_gate_rejects_unverified_or_wrong_metadata(self):
        for field, value in [('chip', 'ESP8266EX'), ('app_sha256', '0' * 64),
                             ('app_write_verified', False), ('idle_status_verified', False),
                             ('usb_vid', 0x1A86), ('safeinfo_reply', 'SAFEINFO radio=on'),
                             ('caps_reply', PREP.CAPS + ' RX_IQS_SPOOL_V1')]:
            data = manifest()
            data['boards'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PREP.selected_board(data, 'S3-A')
        data = manifest()
        data['boards'][1]['board_id'] = 'S3-A'
        with self.assertRaises(ValueError):
            PREP.selected_board(data, 'S3-A')

    def test_private_identity_must_be_unique_and_present(self):
        duplicated_serial = identity_map()
        duplicated_serial['boards'][1]['usb_serial_number'] = 'FIXTURE-A'
        for data in [{'schema': 'wrong'}, {'schema': 's3-private-board-identities/1', 'boards': []},
                     {'schema': 's3-private-board-identities/1', 'boards': [
                         {'board_id': 'S3-A', 'usb_serial_number': 'a'},
                         {'board_id': 'S3-A', 'usb_serial_number': 'b'}]}, duplicated_serial]:
            with self.assertRaises(ValueError):
                PREP.private_usb_serial(data, 'S3-A')

    def probe_with(self, endpoints, replies=None, failed_write=False):
        import serial
        from serial.tools import list_ports
        device = mock.MagicMock()
        device.write.side_effect = RuntimeError('fixture write failed') if failed_write else lambda data: len(data)
        if replies is not None:
            device.readline.side_effect = lambda: next(replies, b'')
        ticks = itertools.count()
        audit = {'commands_attempted': [], 'commands_sent': []}
        with mock.patch.object(list_ports, 'comports', return_value=endpoints), \
             mock.patch.object(serial, 'Serial', return_value=device) as constructor, \
             mock.patch.object(PREP.time, 'sleep'), \
             mock.patch.object(PREP.time, 'monotonic', side_effect=lambda: next(ticks)):
            try:
                result = PREP.probe(PREP.selected_board(manifest(), 'S3-A'), identity_map(), audit)
                return result, audit, device, constructor.call_count
            except Exception as exc:
                return exc, audit, device, constructor.call_count

    def test_absent_ambiguous_or_wrong_usb_endpoint_never_opens(self):
        good = SimpleNamespace(device='COM42', serial_number='fixture-a', vid=0x303A, pid=0x1001)
        wrong = SimpleNamespace(device='COM16', serial_number='fixture-a', vid=0x1A86, pid=0x7523)
        for endpoints in [[], [good, good], [wrong], [SimpleNamespace(
                device='COM16', serial_number='unallocated', vid=0x303A, pid=0x1001)]]:
            result, audit, _, opened = self.probe_with(endpoints)
            self.assertEqual(result['result'], 'BLOCKED')
            self.assertEqual(opened, 0)
            self.assertEqual(audit['commands_attempted'], [])

    def test_relocated_enrolled_identity_uses_only_readonly_commands(self):
        endpoint = SimpleNamespace(device='COM42', serial_number='FIXTURE-A', vid=0x303A, pid=0x1001)
        board = PREP.selected_board(manifest(), 'S3-A')
        replies = iter([(PREP.SAFEINFO + '\n').encode(),
                        (board['version_reply'] + '\n').encode(), (PREP.CAPS + '\n').encode()])
        result, audit, device, opened = self.probe_with([endpoint], replies)
        self.assertEqual(result['result'], 'PASS')
        self.assertTrue(result['relocated'])
        self.assertEqual(opened, 1)
        self.assertEqual(device.port, 'COM42')
        self.assertFalse(device.dtr)
        self.assertFalse(device.rts)
        self.assertEqual(audit['commands_sent'], ['SAFEINFO?', 'VERSION?', 'CAPS'])
        self.assertNotIn('fixture-a', json.dumps(result).lower())

    def test_failed_response_preserves_successful_write_accounting(self):
        endpoint = SimpleNamespace(device='COM42', serial_number='fixture-a', vid=0x303A, pid=0x1001)
        result, audit, _, _ = self.probe_with([endpoint], iter([b'WRONG\n']))
        self.assertIsInstance(result, TimeoutError)
        self.assertEqual(audit['commands_attempted'], ['SAFEINFO?'])
        self.assertEqual(audit['commands_sent'], ['SAFEINFO?'])

    def test_failed_write_is_attempted_without_claiming_sent(self):
        endpoint = SimpleNamespace(device='COM42', serial_number='fixture-a', vid=0x303A, pid=0x1001)
        result, audit, _, _ = self.probe_with([endpoint], failed_write=True)
        self.assertIsInstance(result, RuntimeError)
        self.assertEqual(audit['commands_attempted'], ['SAFEINFO?'])
        self.assertEqual(audit['commands_sent'], [])


if __name__ == '__main__':
    unittest.main()
