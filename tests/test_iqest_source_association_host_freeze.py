from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import py_compile
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from tools import freeze_iqest_source_association_host as freeze
from tools import finalize_iqest_source_association as finalize_tool
from tools import run_iqest_source_association as run_tool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from sdr8266 import iqest_source_association_finalizer as source_finalizer  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True,
                            text=True, check=False)
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


def _fixture_repo(repo: Path) -> None:
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Source Freeze Tests")
    _git(repo, "config", "user.email", "source-freeze@example.invalid")
    _git(repo, "config", "core.autocrlf", "true")
    for name in freeze.EXACT_PATHS:
        path = repo / Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture\n")
    attributes = (ROOT / ".gitattributes").read_bytes().replace(b"\r\n", b"\n")
    (repo / ".gitattributes").write_bytes(attributes)

    plan_path = ROOT / freeze.PLAN_PATH
    (repo / Path(freeze.PLAN_PATH)).write_bytes(plan_path.read_bytes())
    for name in (
        *(item["artifact_path"] for item in freeze.RESTORATION_IMAGES),
        *(item["receipt_path"] for item in freeze.RESTORATION_IMAGES),
        freeze.PINNED_PROVENANCE,
        freeze.PINNED_CANDIDATES,
    ):
        target = repo / Path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / Path(name)).read_bytes())
    rx_image = Path(freeze.EXACT_PATHS[7])
    tx_image = Path(freeze.EXACT_PATHS[8])
    (repo / rx_image).write_bytes((ROOT / rx_image).read_bytes())
    (repo / tx_image).write_bytes((ROOT / tx_image).read_bytes())
    map_path = repo / Path(freeze.RX_MAP_RECEIPT)
    map_bytes = b'{"result":"PASS"}\n'
    map_path.write_bytes(map_bytes)
    test_source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    for name, data in {
        "python/sdr8266/core.py": b"# fixture module\n",
        "python/sdr8266/iqest_source_association.py": b"# fixture scorer\n",
        "python/sdr8266/iqest_raw_replay.py": b"# fixture replay\n",
        "python/sdr8266/iqest_register_model.py": b"# fixture model\n",
        "python/sdr8266/rxwire.py": b"# fixture wire\n",
        "tools/run_iqest_source_association.py": b"# fixture runner\n",
        "tools/freeze_iqest_source_association_host.py": test_source,
        "tools/capture_iqest_raw_registers.py": b"# fixture capture\n",
        "tools/flash_iqest_raw_candidate.py": b"# fixture flash\n",
        "tools/qualify_iqest_raw_register_build.py": b"# fixture build\n",
        "tools/qualify_iqest_raw_register_map.py": b"# fixture map\n",
        "tools/replay_iqest_raw_register_capture.py": b"# fixture raw replay\n",
        "tools/restore_iqest_raw_candidate.py": b"# fixture restore\n",
        "specimens/rx/platformio.ini": b"[env:fixture]\n",
        "specimens/rx/src/main.cpp": b"// fixture excluded RX source\n",
        "specimens/rx/src/rawreg_main.cpp": b"// fixture RX\n",
        "specimens/tx/platformio.ini": b"[env:fixture]\n",
        "specimens/tx/src/main.cpp": b"// fixture TX\n",
        "tests/test_iqest_source_association.py": b"# fixture scorer test\n",
        "tests/test_iqest_source_association_host_freeze.py": test_source,
    }.items():
        path = repo / Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    _commit(repo, "Commit frozen-source fixture inputs")

    build_commit = _git(repo, "rev-parse", "HEAD")
    rx_source_paths = sorted(freeze.RX_REQUIRED_SOURCES)
    tx_source_paths = sorted({
        path for path in freeze._all_paths(repo, build_commit)
        if path.startswith("specimens/tx/") or path in freeze.TX_REQUIREMENTS
    })
    rx_receipt = {
        "result": "PASS",
        "schema": "sdr8266-iqest-raw-register-build-v1",
        "environment": "rxrawreg160timing",
        "firmware_version": "0.2.1-rawreg",
        "cpu_mhz": 160,
        "serial_baud": 115200,
        "source_commit_at_build": build_commit,
        "source_sha256": {
            path: hashlib.sha256(subprocess.check_output(
                ["git", "show", f"{build_commit}:{path}"], cwd=repo)).hexdigest().upper()
            for path in rx_source_paths
        },
        "image": {
            "sha256": freeze.RX_IMAGE_SHA256,
            "path": freeze.EXACT_PATHS[7],
            "bytes": 294128,
        },
        "memory_map_receipt": {
            "path": freeze.RX_MAP_RECEIPT,
            "sha256": hashlib.sha256(map_bytes).hexdigest().upper(),
        },
    }
    tx_receipt = {
        "result": "PASS",
        "specimen": "tx-fixed-2412-0.1.19",
        "bytes": 289824,
        "build_command": ["pio", "run", "-e", "fixed2412"],
        "working_tree_clean": True,
        "settings": freeze.TX_SETTINGS,
        "xtensa_toolchain_pin": "toolchain-xtensa@2.100300.220621",
        "source_commit": build_commit,
        "source_tree": _git(repo, "rev-parse", "HEAD^{tree}"),
        "source_input_sha256": {
            path: hashlib.sha256(subprocess.check_output(
                ["git", "show", f"{build_commit}:{path}"], cwd=repo)).hexdigest().upper()
            for path in tx_source_paths
        },
        "sha256": freeze.TX_IMAGE_SHA256,
        "firmware_file": Path(freeze.EXACT_PATHS[8]).name,
    }
    (repo / Path(freeze.RX_BUILD_RECEIPT)).write_text(
        json.dumps(rx_receipt, sort_keys=True) + "\n", encoding="utf-8")
    (repo / Path(freeze.TX_BUILD_RECEIPT)).write_text(
        json.dumps(tx_receipt, sort_keys=True) + "\n", encoding="utf-8")
    _commit(repo, "Bind fixture firmware artifacts to source")


class IqestSourceAssociationHostFreezeTests(unittest.TestCase):
    def test_isolated_pycache_ignores_same_second_same_size_stale_bytecode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module_name = "sdr8266_freeze_cache_probe"
            source = root / f"{module_name}.py"
            old_source = "value = 'old!!'\n"
            new_source = "value = 'new!!'\n"
            self.assertEqual(len(old_source), len(new_source))
            source.write_text(old_source, encoding="utf-8", newline="\n")
            py_compile.compile(str(source), doraise=True)
            stat = source.stat()
            source.write_text(new_source, encoding="utf-8", newline="\n")
            os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))

            previous_prefix = sys.pycache_prefix
            sys.pycache_prefix = None
            sys.path.insert(0, str(root))
            try:
                importlib.invalidate_caches()
                stale = importlib.import_module(module_name)
                self.assertEqual(stale.value, "old!!")
                del sys.modules[module_name]

                cache_context = runpy.run_path(
                    str(ROOT / "tools" / "verified_python_imports.py")
                )["fresh_bytecode_cache"]
                with cache_context():
                    importlib.invalidate_caches()
                    verified = importlib.import_module(module_name)
                    self.assertEqual(verified.value, "new!!")
                    del sys.modules[module_name]
            finally:
                sys.pycache_prefix = previous_prefix
                sys.path.remove(str(root))
                sys.modules.pop(module_name, None)

    def test_new_tx_build_source_after_receipt_blocks_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            _fixture_repo(repo)
            added_source = repo / "specimens/tx/src/unreviewed_new.cpp"
            added_source.write_text("// not covered by the pinned firmware build\n", encoding="utf-8")
            _commit(repo, "Add an unbound TX source input")
            with self.assertRaisesRegex(ValueError, "TX firmware source inventory changed"):
                freeze.create_freeze(repo)

    def test_new_rx_target_source_after_receipt_blocks_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            _fixture_repo(repo)
            added_source = repo / "specimens/rx/src/unreviewed_new.cpp"
            added_source.write_text("// not part of the pinned RX profile\n", encoding="utf-8")
            _commit(repo, "Add an unbound RX source input")
            with self.assertRaisesRegex(ValueError, "RX candidate build inputs changed"):
                freeze.create_freeze(repo)

    def test_freeze_verifies_committed_descendant_and_rejects_dirty_or_changed_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            _fixture_repo(repo)
            freeze_path = repo / Path(freeze.FREEZE_PATH)
            receipt = freeze.create_freeze(repo)
            self.assertEqual(receipt["result"], "PASS")
            self.assertGreater(receipt["source_file_count"], 10)
            self.assertIn("tests/test_iqest_source_association.py",
                          [row["path"] for row in receipt["files"]])
            restoration = receipt["restoration_artifacts"]
            self.assertEqual(len(restoration), 2)
            self.assertTrue(all(item["source_provenance"]
                                == "NOT_RECORDED_IN_LEGACY_BUILD_RECEIPT"
                                for item in restoration))
            self.assertTrue(all(item["historical_rebuild_parity"] == "PASS"
                                for item in restoration))
            _commit(repo, "Commit source freeze")

            verified = freeze.verify_freeze(repo, freeze_path)
            self.assertEqual(verified["result"], "PASS")
            self.assertEqual(verified["source_commit"], receipt["source_commit"])
            self.assertEqual(verified["plan_sha256"], freeze.PLAN_SHA256)
            qualified = _git(repo, "rev-parse", "HEAD")
            self.assertTrue(freeze.verify_freeze(repo, freeze_path, qualified)[
                "qualified_head_verified"])
            self.assertNotIn(b"\r\n", freeze_path.read_bytes())
            fresh_checkout = Path(temporary) / "fresh-windows-checkout"
            subprocess.run(
                ["git", "-c", "core.autocrlf=true", "clone", "--quiet",
                 str(repo), str(fresh_checkout)], check=True, capture_output=True,
            )
            fresh_freeze = fresh_checkout / Path(freeze.FREEZE_PATH)
            self.assertNotIn(b"\r\n", fresh_freeze.read_bytes())
            self.assertEqual(freeze.verify_freeze(
                fresh_checkout, fresh_freeze,
                _git(fresh_checkout, "rev-parse", "HEAD"),
            )["result"], "PASS")
            with self.assertRaisesRegex(ValueError, "does not equal the operator-supplied full qualification head"):
                freeze.verify_freeze(repo, freeze_path, "0" * 40)

            evidence_path = (repo / "evidence/physical/iqest-source-association-001"
                             / "test-receipt.json")
            evidence_path.parent.mkdir(parents=True)
            evidence_path.write_text("{}\n", encoding="utf-8")
            evidence_check = freeze.verify_freeze(repo, freeze_path, qualified)
            self.assertTrue(evidence_check["source_worktree_clean"])
            self.assertFalse(evidence_check["working_tree_clean"])
            self.assertEqual(evidence_check["allowed_untracked_evidence_count"], 1)
            evidence_path.unlink()
            evidence_path.parent.rmdir()
            evidence_path.parent.parent.rmdir()

            tx_receipt_path = repo / Path(freeze.TX_BUILD_RECEIPT)
            valid_tx_receipt = tx_receipt_path.read_bytes()
            damaged_tx_receipt = json.loads(valid_tx_receipt)
            damaged_tx_receipt["source_input_sha256"].pop("specimens/tx/src/main.cpp")
            tx_receipt_path.write_text(
                json.dumps(damaged_tx_receipt, sort_keys=True) + "\n", encoding="utf-8")
            _commit(repo, "Remove a required TX build source input")
            with self.assertRaisesRegex(ValueError, "TX build receipt source inventory differs"):
                freeze.verify_freeze(repo, freeze_path)
            tx_receipt_path.write_bytes(valid_tx_receipt)
            _commit(repo, "Restore complete TX build source inputs")
            self.assertEqual(freeze.verify_freeze(repo, freeze_path)["result"], "PASS")

            rx_receipt_path = repo / Path(freeze.RX_BUILD_RECEIPT)
            valid_rx_receipt = rx_receipt_path.read_bytes()
            damaged_rx_receipt = json.loads(valid_rx_receipt)
            damaged_rx_receipt["source_sha256"].pop("specimens/rx/src/rawreg_main.cpp")
            rx_receipt_path.write_text(
                json.dumps(damaged_rx_receipt, sort_keys=True) + "\n", encoding="utf-8")
            _commit(repo, "Remove a required RX build source input")
            with self.assertRaisesRegex(ValueError, "RX build receipt source inventory differs"):
                freeze.verify_freeze(repo, freeze_path)
            rx_receipt_path.write_bytes(valid_rx_receipt)
            _commit(repo, "Restore complete RX build source inputs")
            self.assertEqual(freeze.verify_freeze(repo, freeze_path)["result"], "PASS")

            restore_image = repo / Path(freeze.RESTORATION_IMAGES[0]["artifact_path"])
            valid_restore_image = restore_image.read_bytes()
            restore_image.write_bytes(valid_restore_image[:-1] + bytes([valid_restore_image[-1] ^ 1]))
            _commit(repo, "Corrupt a pinned restoration image")
            with self.assertRaisesRegex(ValueError, "pinned restoration image"):
                freeze.verify_freeze(repo, freeze_path)
            restore_image.write_bytes(valid_restore_image)
            _commit(repo, "Restore the pinned restoration image")
            self.assertEqual(freeze.verify_freeze(repo, freeze_path)["result"], "PASS")

            dirty_path = repo / "tools" / "uncommitted.py"
            dirty_path.write_text("# uncommitted\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unchanged tracked sources"):
                freeze.verify_freeze(repo, freeze_path)
            dirty_path.unlink()

            new_tool = repo / "tools" / "new_source.py"
            new_tool.write_text("# newly scoped input\n", encoding="utf-8")
            _commit(repo, "Add an unbound tool source")
            with self.assertRaisesRegex(ValueError, "source scope contains files"):
                freeze.verify_freeze(repo, freeze_path)

    def test_freeze_rejects_rewritten_claim_and_restoration_summaries(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            _fixture_repo(repo)
            freeze_path = repo / Path(freeze.FREEZE_PATH)
            freeze.create_freeze(repo)
            _commit(repo, "Commit source freeze")
            valid_bytes = freeze_path.read_bytes()

            tamper_cases = (
                ("claim_class", "fixed metadata is invalid: claim_class"),
                ("tx_build_receipt_file", "fixed metadata is invalid: tx_build_receipt_file"),
                ("scope_prefixes", "fixed metadata is invalid: scope_prefixes"),
                ("restoration_artifacts",
                 "restoration artifact summary does not match pinned artifacts"),
            )
            for field, expected_error in tamper_cases:
                damaged = json.loads(valid_bytes)
                if field == "claim_class":
                    damaged[field] = "PHYSICAL-QUALIFICATION"
                elif field == "tx_build_receipt_file":
                    damaged[field] = "evidence/build/unrelated.json"
                elif field == "scope_prefixes":
                    damaged[field] = []
                else:
                    damaged[field][0]["source_provenance"] = "SOURCE-BOUND"
                freeze_path.write_text(json.dumps(damaged, indent=2, sort_keys=True) + "\n",
                                       encoding="utf-8", newline="\n")
                _commit(repo, f"Tamper frozen {field} summary")
                with self.assertRaisesRegex(ValueError, expected_error):
                    freeze.verify_freeze(repo, freeze_path)

                freeze_path.write_bytes(valid_bytes)
                _commit(repo, f"Restore frozen {field} summary")
                self.assertEqual(freeze.verify_freeze(repo, freeze_path)["result"], "PASS")

    def test_cli_source_freeze_gate_runs_before_importing_session_coordinator(self) -> None:
        commands: list[list[str]] = []

        def fail_gate(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            commands.append(command)
            return subprocess.CompletedProcess(command, 2, "", "blocked by source freeze")

        argv = [
            "run_iqest_source_association.py", "--port-a", "COM21", "--port-b", "COM12",
            "--port-c", "COM24", "--preflight", "fresh.json", "--tx-flash-receipt", "tx.json",
            "--rx-flash-receipt", "rx.json", "--source-freeze", freeze.FREEZE_PATH,
            "--qualified-head", "a" * 40, "--output-dir", "session",
        ]
        with patch.object(run_tool.sys, "argv", argv), \
                patch.object(run_tool.subprocess, "run", side_effect=fail_gate), \
                patch("builtins.__import__", wraps=__import__) as importer, \
                redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as blocked:
                run_tool.main()
        self.assertEqual(blocked.exception.code, 2)
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][1], str(ROOT / "tools" / "freeze_iqest_source_association_host.py"))
        self.assertIn("--qualified-head", commands[0])
        imported_names = [call.args[0] for call in importer.call_args_list if call.args]
        self.assertNotIn("sdr8266.iqest_source_association_capture", imported_names)

    def test_finalizer_source_freeze_gate_runs_before_importing_scorer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            session_path = Path(temporary) / "session.json"
            session_path.write_text(json.dumps({
                "host_source_freeze_validation": {"qualified_head_sha": "a" * 40},
            }), encoding="utf-8")
            commands: list[list[str]] = []

            def fail_gate(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                return subprocess.CompletedProcess(command, 2, "", "blocked by source freeze")

            argv = ["finalize_iqest_source_association.py", "--session", str(session_path),
                    "--output", str(session_path.with_name("final.json"))]
            with patch.object(finalize_tool.sys, "argv", argv), \
                    patch.object(finalize_tool.subprocess, "run", side_effect=fail_gate), \
                    patch("builtins.__import__", wraps=__import__) as importer, \
                    redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as blocked:
                    finalize_tool.main()
            self.assertEqual(blocked.exception.code, 2)
            self.assertEqual(len(commands), 1)
            self.assertIn("--qualified-head", commands[0])
            imported_names = [call.args[0] for call in importer.call_args_list if call.args]
            self.assertNotIn("sdr8266.iqest_source_association_finalizer", imported_names)

    def test_finalizer_real_checkout_rejects_scorer_change_after_session_qualification(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            _fixture_repo(repo)
            freeze.create_freeze(repo)
            freeze_path = repo / Path(freeze.FREEZE_PATH)
            _commit(repo, "Commit source freeze for finalizer integration")
            head = _git(repo, "rev-parse", "HEAD")
            validation = freeze.verify_freeze(repo, freeze_path, head)
            session_dir = root / "session"
            session_dir.mkdir()
            raw_freeze = freeze_path.read_bytes()
            (session_dir / "host-source-freeze.json").write_bytes(raw_freeze)
            session = {
                "host_source_freeze_file": "host-source-freeze.json",
                "host_source_freeze_sha256": hashlib.sha256(raw_freeze).hexdigest().upper(),
                "host_source_freeze_validation": validation,
            }
            with patch.object(source_finalizer, "__file__",
                              str(repo / "python/sdr8266/iqest_source_association_finalizer.py")):
                self.assertEqual(source_finalizer._source_freeze_errors(session, session_dir), [])
                scorer = repo / "python/sdr8266/iqest_source_association.py"
                original = scorer.read_bytes()
                scorer.write_bytes(original + b"\n# post-qualification scorer edit\n")
                errors = source_finalizer._source_freeze_errors(session, session_dir)
                self.assertTrue(errors)
                self.assertIn("unchanged tracked sources", errors[0]["error"])
                scorer.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
