# -*- coding: utf-8 -*-
"""Failing-first: lane-end compile gate (before mark implemented; not per-card G3S)."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "code-implement" / "tool-ci-check-compile.py"
    spec = importlib.util.spec_from_file_location("tool_ci_check_compile", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _py(expr: str) -> str:
    return '"%s" -c "%s"' % (sys.executable, expr.replace('"', '\\"'))


def _run_capture(mod, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mod.main(argv)
    text = buf.getvalue()
    payload = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            payload = json.loads(line)
            break
    return rc, payload, text


class CompileGateTests(unittest.TestCase):
    def test_missing_cmd_degrades(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            rc, payload, text = _run_capture(mod, ["--code-root", raw])
        self.assertEqual(rc, 0)
        self.assertIsNotNone(payload)
        self.assertTrue(payload["degraded"])
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["errors"], [])
        self.assertIn("降级", text)

    def test_empty_cmd_degrades(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            rc, payload, _text = _run_capture(
                mod, ["--code-root", raw, "--compile-cmd", ""]
            )
        self.assertEqual(rc, 0)
        self.assertTrue(payload["degraded"])

    def test_cmd_success_exits_zero(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            Path(raw, "marker").write_text("ok\n", encoding="utf-8")
            cmd = _py("import os,sys; sys.exit(0 if os.path.isfile('marker') else 3)")
            rc, payload, _text = _run_capture(
                mod, ["--code-root", raw, "--compile-cmd", cmd]
            )
        self.assertEqual(rc, 0)
        self.assertFalse(payload["degraded"])
        self.assertEqual(payload["status"], "PASS")

    def test_cmd_failure_blocks(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            cmd = _py("raise SystemExit(1)")
            rc, payload, _text = _run_capture(
                mod, ["--code-root", raw, "--compile-cmd", cmd]
            )
        self.assertNotEqual(rc, 0)
        self.assertEqual(payload["status"], "FAIL")
        self.assertTrue(payload["errors"])


def _load_mark_phase():
    path = (
        Path(__file__).resolve().parent
        / "code-implement"
        / "tool-ci-mark-phase.py"
    )
    spec = importlib.util.spec_from_file_location("tool_ci_mark_phase", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class LaneBundleCompileCmdTests(unittest.TestCase):
    def test_empty_compile_cmd_is_none(self):
        mp = _load_mark_phase()
        val = mp._lane_bundle_value("game-mahjong", "server", "compile_cmd")
        self.assertIsNone(val)


if __name__ == "__main__":
    unittest.main()
