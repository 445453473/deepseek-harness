#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reference-parity 契约：advisory，只报告不失败；缺参考时 SKIP。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-reference-parity.py")
SERIES = "test"

REF_CLASS = "class CommonGameMixCard : public Step\n{\npublic:\n    virtual void Mix();\n};\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_ref(root: Path) -> Path:
    common = root / "ref" / "src" / ("game_%s" % SERIES) / "common_game"
    write(common / "common_game_context.h", REF_CLASS)
    write(common / "protocol" / "ref_protocol.proto", "message MsgMixCard { }\n")
    return root / "ref"


def build_cur(root: Path) -> Path:
    common = root / "cur" / "src" / ("game_%s" % SERIES) / "common_game"
    write(common / "common_game_context.h", "class CommonGameStart : public Step\n{\n};\n")
    write(common / "protocol" / "test_protocol.proto", "message MsgStart { }\n")
    return root / "cur"


def run(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(root), "--series", SERIES, "--out", "report.md", *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


class ReferenceParityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_missing_reference_class_is_report_only(self) -> None:
        ref = build_ref(self.root)
        cur = build_cur(self.root)
        proc = run(self.root, "--reference-root", str(ref), "--code-root", str(cur))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = (self.root / "report.md").read_text(encoding="utf-8")
        self.assertIn("CommonGameMixCard", text)
        self.assertIn("MsgMixCard", text)

    def test_no_reference_skips(self) -> None:
        cur = build_cur(self.root)
        proc = run(self.root, "--code-root", str(cur))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("skip (no same-series reference", (self.root / "report.md").read_text(encoding="utf-8"))

    def test_other_series_is_not_the_standard(self) -> None:
        simple = self.root / "src" / "game_simple" / "common_game"
        write(simple / "common_game_context.h", REF_CLASS)
        write(simple / "protocol" / "common_protocol.proto", "message MsgMixCard { }\n")
        cur = build_cur(self.root)
        proc = run(self.root, "--reference-root", str(self.root / "src" / "game_simple"), "--code-root", str(cur))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = (self.root / "report.md").read_text(encoding="utf-8")
        self.assertIn("skip (no same-series reference", text)
        self.assertNotIn("MsgMixCard", text)

    def test_no_series_is_input_error(self) -> None:
        proc = run(self.root, "--reference-root", str(self.root / "nope"))
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
