import copy
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / 'specimens/s3-psram-probe/run_performance.py'
SPEC = importlib.util.spec_from_file_location('psram_performance', PATH)
PERF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PERF)


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.records = [{'type': 'info', 'profile': 's3-quad-psram-perf-0.1.0',
                         'initialized': True, 'physical_bytes': 2097152,
                         'cpu_mhz': 240, 'psram_mhz': 40, 'radio_initialized': False}]
        for memory in ('internal', 'psram'):
            for cache in ('warm', 'evicted'):
                self.records.append({'type': 'record_write', 'memory': memory,
                                     'cache': cache, 'records': 1200, 'bytes': 14400,
                                     'repetitions': 31, 'errors': 0, 'min_cycles': 11000,
                                     'median_cycles': 12000, 'max_cycles': 13000})
            self.records.append({'type': 'stream_write', 'memory': memory,
                                 'bytes': 65536, 'repetitions': 31, 'errors': 0,
                                 'min_cycles': 230000, 'median_cycles': 240000,
                                 'max_cycles': 250000})
        self.records.append({'type': 'done', 'radio_initialized': False})

    def test_units_and_complete_fixture(self):
        results = PERF.validate(self.records)
        self.assertEqual(results[0]['median_cycles_per_record'], 10)
        self.assertEqual(results[0]['median_us_at_configured_cpu'], 50)
        self.assertEqual(results[2]['cached_store_loop_mib_per_second'], 62.5)

    def test_invalid_size_error_or_timing_is_rejected(self):
        for field, value in [('bytes', 1), ('records', 1199), ('errors', 1),
                             ('min_cycles', 0), ('max_cycles', 100), ('repetitions', 30)]:
            records = copy.deepcopy(self.records)
            records[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PERF.validate(records)

    def test_wrong_configuration_or_radio_state_fails(self):
        for field, value in [('cpu_mhz', 80), ('psram_mhz', 80),
                             ('initialized', False), ('radio_initialized', True)]:
            records = copy.deepcopy(self.records)
            records[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PERF.validate(records)

    def test_missing_duplicate_or_error_records_fail(self):
        for records in [self.records[:-1], self.records + [self.records[1]],
                        self.records + [{'type': 'error', 'error': 'allocation'}]]:
            with self.assertRaises(ValueError):
                PERF.validate(records)


if __name__ == '__main__':
    unittest.main()
