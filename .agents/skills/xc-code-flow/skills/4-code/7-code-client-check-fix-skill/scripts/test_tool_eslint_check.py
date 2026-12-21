# -*- coding: utf-8 -*-
"""契约测试：ESLint 启动失败不能被判为通过。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("tool-eslint-check.py")
SPEC = importlib.util.spec_from_file_location("tool_eslint_check", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class EslintCheckTest(unittest.TestCase):
    def test_tool_start_failure_fails_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            code = root / "client"
            code.mkdir()
            out = root / "eslint.json"
            with mock.patch.object(MODULE, "run_eslint", return_value=(127, "command not found")):
                rc = MODULE.main(["--code-root", str(code), "--game-id", "test",
                                  "--gate", "--no-fix", "--out", str(out)])
            self.assertEqual(rc, 1)
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "TOOL_ERROR")
            self.assertTrue(report["tool_error"])

    def test_baseline_matches_existing_and_blocks_new(self):
        with tempfile.TemporaryDirectory() as d:
            code = Path(d) / "client"
            target = code / "assets/42320/A.ts"
            target.parent.mkdir(parents=True)
            existing = {"file": str(target), "line": "1",
                        "message": "No magic number: 2424  bf-eslint-plugin/bf-no-magic-numbers"}
            new = {"file": str(target), "line": "2",
                   "message": "No magic number: 9999  bf-eslint-plugin/bf-no-magic-numbers"}
            fp = MODULE.error_fingerprint(existing, code)
            baseline = {(fp["file"], fp["rule"], fp["text"]): 1}
            remaining, matched, fixed = MODULE.apply_baseline([existing, new], baseline, code)
            self.assertEqual(matched, 1)
            self.assertEqual(fixed, 0)
            self.assertEqual(remaining, [new])

    def test_write_baseline_roundtrip_and_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            code = root / "client"
            target = code / "assets/42320/A.ts"
            target.parent.mkdir(parents=True)
            output = (
                "%s\n"
                "  1:1  error  No magic number: 2424  bf-eslint-plugin/bf-no-magic-numbers\n"
                % target
            )
            baseline = root / "client_eslint_baseline.json"
            with mock.patch.object(MODULE, "run_eslint", return_value=(1, output)):
                rc = MODULE.main(["--code-root", str(code), "--game-id", "test",
                                  "--baseline", str(baseline), "--write-baseline",
                                  "--gate", "--no-fix"])
                self.assertEqual(rc, 0)
                rc = MODULE.main(["--code-root", str(code), "--game-id", "test",
                                  "--baseline", str(baseline), "--gate", "--no-fix"])
                self.assertEqual(rc, 0)
            self.assertEqual(sum(MODULE.load_baseline(baseline).values()), 1)

    def test_new_error_beyond_baseline_fails_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            code = root / "client"
            target = code / "assets/42320/A.ts"
            target.parent.mkdir(parents=True)
            baseline = root / "client_eslint_baseline.json"
            baseline.write_text(json.dumps({"version": 1, "errors": [
                {"file": "assets/42320/A.ts", "rule": "bf-eslint-plugin/bf-no-magic-numbers",
                 "text": "No magic number: 2424", "count": 1}]}), encoding="utf-8")
            output = (
                "%s\n"
                "  2:1  error  No magic number: 9999  bf-eslint-plugin/bf-no-magic-numbers\n"
                % target
            )
            with mock.patch.object(MODULE, "run_eslint", return_value=(1, output)):
                rc = MODULE.main(["--code-root", str(code), "--game-id", "test",
                                  "--baseline", str(baseline), "--gate", "--no-fix"])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
