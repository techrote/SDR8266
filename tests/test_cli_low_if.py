from __future__ import annotations

import argparse
import contextlib
import io
import unittest

from tools.sdr8266 import build_parser


class LowIfCliTests(unittest.TestCase):
    @staticmethod
    def _subparser(parser: argparse.ArgumentParser, name: str) -> argparse.ArgumentParser:
        action = next(
            item for item in parser._actions
            if isinstance(item, argparse._SubParsersAction)
        )
        return action.choices[name]

    def test_low_if_options_accept_bounds_without_expanding_help(self) -> None:
        parser = build_parser()
        rx_parser = self._subparser(parser, "rx-capture")
        tx_parser = self._subparser(parser, "tx-ask-link")
        toneburst_parser = self._subparser(parser, "tx-toneburst-test")

        rx_help = rx_parser.format_help()
        tx_help = tx_parser.format_help()
        toneburst_help = toneburst_parser.format_help()
        self.assertLess(len(rx_help), 8_000)
        self.assertLess(len(tx_help), 8_000)
        self.assertLess(len(toneburst_help), 8_000)
        self.assertIn("HZ", rx_help)
        self.assertIn("HZ", tx_help)
        self.assertIn("--low-if-hz", toneburst_help)
        self.assertNotIn("20000, 20001", tx_help)

        rx_args = rx_parser.parse_args([
            "--board", "A", "--port", "COM21", "--source-label", "fixture",
            "--channel", "1", "--low-if-hz", "20000", "--low-if-decimation", "4",
        ])
        tx_args = tx_parser.parse_args([
            "--board", "A", "--port", "COM21", "--source-board", "B",
            "--source-port", "COM24", "--low-if-hz", "400000",
            "--low-if-decimation", "32",
        ])
        self.assertEqual(rx_args.low_if_hz, 20_000)
        self.assertEqual(rx_args.low_if_decimation, 4)
        self.assertEqual(tx_args.low_if_hz, 400_000)
        self.assertEqual(tx_args.low_if_decimation, 32)

        toneburst_args = toneburst_parser.parse_args([
            "--board", "A", "--port", "COM21", "--source-board", "B",
            "--source-port", "COM24", "--low-if-hz", "100000",
            "--low-if-decimation", "15",
        ])
        self.assertEqual(toneburst_args.low_if_hz, 100_000)
        self.assertEqual(toneburst_args.low_if_decimation, 15)

    def test_low_if_options_reject_values_outside_supported_range(self) -> None:
        tx_parser = self._subparser(build_parser(), "tx-ask-link")
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                tx_parser.parse_args([
                    "--board", "A", "--port", "COM21", "--source-board", "B",
                    "--source-port", "COM24", "--low-if-hz", "19999",
                ])
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                tx_parser.parse_args([
                    "--board", "A", "--port", "COM21", "--source-board", "B",
                    "--source-port", "COM24", "--low-if-decimation", "513",
                ])
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                tx_parser.parse_args([
                    "--board", "A", "--port", "COM21", "--source-board", "B",
                    "--source-port", "COM24", "--low-if-decimation", "3",
                ])


if __name__ == "__main__":
    unittest.main()
