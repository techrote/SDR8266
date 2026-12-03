from __future__ import annotations

import unittest

from tools.qualify_workbench_layout import sizes_for_screen


class WorkbenchLayoutQualificationTests(unittest.TestCase):
    def test_large_desktop_keeps_full_standard_layout(self):
        self.assertEqual(
            sizes_for_screen(2560, 1440),
            (("standard", "1180x760", 1000, 500),
             ("minimum", "900x580", 850, 350)),
        )

    def test_hosted_1024_by_768_desktop_gets_fitting_standard_layout(self):
        self.assertEqual(
            sizes_for_screen(1024, 768),
            (("standard", "960x700", 880, 440),
             ("minimum", "900x580", 850, 350)),
        )

    def test_desktop_that_cannot_fit_minimum_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "too small"):
            sizes_for_screen(900, 640)


if __name__ == "__main__":
    unittest.main()
