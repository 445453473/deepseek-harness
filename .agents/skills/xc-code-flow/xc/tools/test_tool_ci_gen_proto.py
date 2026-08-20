# -*- coding: utf-8 -*-
"""Failing-first: generate *.pb.h/*.pb.cc via game code_root/tool/gen_proto.bat."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_COMMON = Path(__file__).resolve().parent / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import template_dir  # noqa: E402


def _load():
    path = Path(__file__).resolve().parent / "code-implement" / "tool-ci-gen-proto.py"
    spec = importlib.util.spec_from_file_location("tool_ci_gen_proto", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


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


def _write_bat(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


_OK_BAT = "@echo off\r\necho GEN_PROTO_OK\r\nexit /b 0\r\n"
_FAIL_BAT = "@echo off\r\necho GEN_PROTO_FAIL\r\nexit /b 1\r\n"


class GenProtoGateTests(unittest.TestCase):
    def test_missing_script_errors_with_expected_path(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            rc, payload, text = _run_capture(mod, ["--code-root", raw])
        self.assertNotEqual(rc, 0)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["status"], "FAIL")
        self.assertTrue(payload["errors"])
        joined = "\n".join(payload["errors"]) + "\n" + text
        self.assertIn("找不到", joined)
        self.assertIn("gen_proto.bat", joined.replace("\\", "/"))
        expected = str((Path(raw) / "tool" / "gen_proto.bat").resolve())
        joined_norm = joined.replace("\\", "/")
        expected_norm = expected.replace("\\", "/")
        self.assertIn(
            expected_norm,
            joined_norm,
            msg="error must mention resolved script path %s; got %r" % (expected, joined),
        )

    def test_success_script_under_tool_dir(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            _write_bat(Path(raw, "tool", "gen_proto.bat"), _OK_BAT)
            rc, payload, text = _run_capture(mod, ["--code-root", raw])
        self.assertEqual(rc, 0)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["errors"], [])
        self.assertIn("GEN_PROTO_OK", text)

    def test_failing_script_blocks(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            _write_bat(Path(raw, "tool", "gen_proto.bat"), _FAIL_BAT)
            rc, payload, text = _run_capture(mod, ["--code-root", raw])
        self.assertNotEqual(rc, 0)
        self.assertEqual(payload["status"], "FAIL")
        self.assertTrue(payload["errors"])
        joined = "\n".join(payload["errors"]) + "\n" + text
        self.assertTrue("失败" in joined or "FAIL" in joined)
        self.assertIn("GEN_PROTO_FAIL", joined)

    def test_script_override_does_not_require_default_path(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            custom = Path(raw, "elsewhere", "my_gen.bat")
            _write_bat(custom, _OK_BAT)
            rc, payload, _text = _run_capture(
                mod, ["--code-root", raw, "--script", str(custom)]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(payload["status"], "PASS")

    def test_override_missing_script_errors(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            missing = Path(raw, "nope", "gen_proto.bat")
            rc, payload, text = _run_capture(
                mod, ["--code-root", raw, "--script", str(missing)]
            )
        self.assertNotEqual(rc, 0)
        self.assertEqual(payload["status"], "FAIL")
        joined = "\n".join(payload["errors"]) + "\n" + text
        self.assertIn("找不到", joined)


class BundleWiringTests(unittest.TestCase):
    def test_game_mahjong_declares_dynamic_gen_proto(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        tmpl = template_dir("game-mahjong", "code-implement")
        top = tmpl / "bundle.yaml"
        server = tmpl / "bundle.server.yaml"
        top_data = yaml.safe_load(top.read_text(encoding="utf-8"))
        server_data = yaml.safe_load(server.read_text(encoding="utf-8"))
        entries = [
            t.get("entry", "").replace("\\", "/")
            for t in ((top_data.get("validation") or {}).get("tools") or [])
            if t.get("when") == "before_mark_implemented"
        ]
        self.assertTrue(
            any(e.endswith("tool-ci-gen-proto.py") for e in entries),
            msg="bundle.yaml must declare tool-ci-gen-proto.py before mark_implemented",
        )
        post = ((server_data.get("lane_hooks") or {}).get("post_tools") or [])
        gen = next(
            (
                t
                for t in post
                if str(t.get("entry", "")).replace("\\", "/").endswith("tool-ci-gen-proto.py")
            ),
            None,
        )
        self.assertIsNotNone(
            gen,
            msg="bundle.server.yaml lane_hooks.post_tools must declare gen-proto",
        )
        args = " ".join((gen or {}).get("args") or [])
        self.assertIn("<code-root>", args)


if __name__ == "__main__":
    unittest.main()
