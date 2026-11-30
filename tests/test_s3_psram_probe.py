import copy
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / 'specimens/s3-psram-probe/run_probe.py'
SPEC = importlib.util.spec_from_file_location('psram_probe', PATH)
PROBE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROBE)


class PsramProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = [{
            'type': 'info', 'profile': 's3-psram-probe-0.1.0', 'initialized': True,
            'physical_bytes': 2097152, 'mode': 'quad', 'clock_mhz': 40,
            'radio_initialized': False,
        }]
        for size in (14536, 65536, 1048576):
            for iteration in range(3):
                cls.records.append({
                    'type': 'block', 'bytes': size, 'pass': iteration,
                    'external': True, 'zero_errors': 0, 'errors': 0,
                    'fnv1a32': PROBE.expected_fnv(size, iteration),
                    'radio_initialized': False,
                })
            cls.records.append({'type': 'released', 'bytes': size,
                                'heap_free_before': 2000000, 'heap_free_after': 2000000})
        cls.records.extend([
            {'type': 'done', 'radio_initialized': False},
            {'type': 'allocation', 'bytes': 14536, 'injected': True,
             'allocated': False, 'radio_initialized': False},
        ])

    def test_complete_reference_passes(self):
        PROBE.validate(self.records)

    def test_wrong_mode_or_capacity_fails(self):
        for field, value in [('mode', 'octal'), ('physical_bytes', 0), ('initialized', False)]:
            records = copy.deepcopy(self.records)
            records[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PROBE.validate(records)

    def test_corruption_and_internal_fallback_fail(self):
        for field, value in [('external', False), ('errors', 1), ('zero_errors', 1), ('fnv1a32', 0)]:
            records = copy.deepcopy(self.records)
            records[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PROBE.validate(records)

    def test_missing_duplicate_records_fail(self):
        for records in [self.records[:-1], self.records + [self.records[1]]]:
            with self.assertRaises(ValueError):
                PROBE.validate(records)

    def test_radio_heap_leak_and_failed_injection_are_rejected(self):
        for index, field, value in [(0, 'radio_initialized', True),
                                    (4, 'heap_free_after', 1999999),
                                    (-1, 'allocated', True)]:
            records = copy.deepcopy(self.records)
            records[index][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PROBE.validate(records)


if __name__ == '__main__':
    unittest.main()
