from __future__ import annotations

import unittest

from tests.e4_state_response_oracle import (
    TAUS,
    _response_coefficients,
    _self_test,
)


class E4StateResponseOracleTests(unittest.TestCase):
    def test_response_grid_is_frozen_to_eleven_points(self) -> None:
        self.assertEqual(TAUS, tuple(index / 20 for index in range(11)))

    def test_zero_response_time_is_ideal_rectangular_input(self) -> None:
        self.assertEqual(_response_coefficients(0.0), (0.0, 0.0))

    def test_response_coefficients_are_finite_and_bounded(self) -> None:
        for tau in TAUS[1:]:
            aperture, end_state = _response_coefficients(tau)
            self.assertGreater(aperture, 0.0)
            self.assertLess(aperture, 1.0)
            self.assertGreater(end_state, 0.0)
            self.assertLess(end_state, 1.0)

    def test_one_pole_synthetic_recovery_and_affine_invariance(self) -> None:
        self.assertEqual(_self_test(), {"status": "PASS", "checks": 3})


if __name__ == "__main__":
    unittest.main()
