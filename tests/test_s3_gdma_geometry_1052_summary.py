import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


CAPTURE_TEST = load_module(
    "s3_gdma_geometry_1052_capture_test_fixture",
    ROOT / "tests" / "test_s3_gdma_geometry_1052_capture.py",
)
SUMMARY = load_module(
    "s3_gdma_geometry_1052_summary",
    ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052" /
    "summarize_gdma_geometry_1052.py",
)
CAPTURE = load_module(
    "s3_gdma_geometry_1052_capture",
    ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052" /
    "capture_gdma_geometry_1052.py",
)


class GdmaGeometry1052SummaryTests(unittest.TestCase):
    def make_run(self, geometry_id, domain, command_id):
        records = CAPTURE_TEST.records_for(geometry_id, domain, command_id)
        analyzed = CAPTURE.analyze_case(domain, geometry_id, command_id, records)
        return {
            "result": analyzed["result"],
            "target_result": analyzed["target_result"],
            "geometry_id": geometry_id,
            "memory_domain": domain,
            "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry_id]),
            "command_id": command_id,
            "case": analyzed["case"],
            "result_record": analyzed["result_record"],
            "completion": analyzed["completion"],
        }

    def condition(self, geometry_id, domain):
        return {
            "geometry_id": geometry_id,
            "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry_id]),
            "memory_domain": domain,
            "burst_bytes": 32,
        }

    def test_each_geometry_domain_pair_passes_independent_summary_validation(self):
        for geometry_id in CAPTURE.GEOMETRIES:
            for domain in ("sram", "psram"):
                with self.subTest(geometry=geometry_id, domain=domain):
                    SUMMARY._validate_run(
                        self.make_run(geometry_id, domain, 5),
                        self.condition(geometry_id, domain), "S3-A",
                    )

    def test_overlapping_destination_buffers_are_rejected(self):
        run = self.make_run("g4-1048", "psram", 6)
        run["case"]["destination_addresses"][1] = run["case"]["destination_addresses"][0]
        with self.assertRaisesRegex(ValueError, "allocations overlap"):
            SUMMARY._validate_run(run, self.condition("g4-1048", "psram"), "S3-B")


if __name__ == "__main__":
    unittest.main()
