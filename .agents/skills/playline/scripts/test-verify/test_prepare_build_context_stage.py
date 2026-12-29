# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location(
    "prepare_build_context", _HERE / "prepare_build_context.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class ContextStageTests(unittest.TestCase):
    def test_4code_context_stays_in_4code(self):
        with tempfile.TemporaryDirectory() as raw:
            module = Path(raw) / "42355"
            ctx = _MOD.context_dir(module, "land-source")
            self.assertEqual(
                ctx,
                module / "land-source" / "runtime" / "build_context",
            )
            self.assertNotIn("accept-build", ctx.parts)

    def test_verify_context_keeps_verify_stage(self):
        with tempfile.TemporaryDirectory() as raw:
            module = Path(raw) / "42355"
            ctx = _MOD.context_dir(module, "accept-build")
            self.assertEqual(
                ctx,
                module / "accept-build" / "runtime" / "build_context",
            )

    def test_so_prep_context_uses_5_test_rule(self):
        with tempfile.TemporaryDirectory() as raw:
            module = Path(raw) / "42355"
            ctx = _MOD.context_dir(module, "replay-table")
            self.assertEqual(
                ctx,
                module / "replay-table" / "runtime" / "build_context",
            )
            self.assertNotIn("land-source", ctx.parts)

    def test_unknown_stage_rejected(self):
        with self.assertRaises(SystemExit):
            _MOD.context_dir(Path("/tmp/42355"), "not-a-stage")

    def test_logic_so_dir_follows_code_root_name(self):
        root = Path("/tmp/server/Logic/paohuzi_server")
        self.assertEqual(_MOD.logic_dir_name(root), "paohuzi_server")
        self.assertEqual(
            _MOD.logic_so_dir(root),
            "/build/server/Logic/paohuzi_server/build/bin/Debug",
        )
        self.assertNotIn("mahjong", _MOD.logic_so_dir(root))
