
import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ba = load("baseline_accept", "tool-common-baseline-accept.py")


class TestBaselineAccept(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.module = self.root / "run" / "m"
        self.module.mkdir(parents=True)
        (self.module / "change.yaml").write_text(
            "game_info:\n  logic_series: s\n", encoding="utf-8")
        stable = self.root / "run" / "stable" / "s" / "m"
        stable.mkdir(parents=True)
        (stable / "baseline_manifest.yaml").write_text(yaml.safe_dump({
            "version": 1, "scopes": {"framework": "src/f"}, "capabilities": [{"id": "class:A"}],
        }, allow_unicode=True), encoding="utf-8")
        self.patch = patch.object(ba, "ROOT", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_tool(self, *extra):
        argv = ["x", "--module-dir", str(self.module), "--reviewer", "tester", *extra]
        with patch("sys.argv", argv):
            return ba.main()

    def test_clean_verified(self):
        with patch.object(ba, "git_state", return_value=("abc", True)):
            self.assertEqual(self.run_tool(), 0)
        ref = yaml.safe_load((self.root / "run" / "stable" / "s" / "m" /
                              "baseline_ref.yaml").read_text(encoding="utf-8"))
        self.assertEqual(ref["identity_status"], "verified")
        self.assertEqual(ref["accepted_version"]["reviewer"], "tester")

    def test_dirty_rejected(self):
        with patch.object(ba, "git_state", return_value=("abc", False)):
            self.assertEqual(self.run_tool(), 1)

    def test_dirty_allowed_unverified(self):
        with patch.object(ba, "git_state", return_value=("abc", False)):
            self.assertEqual(self.run_tool("--allow-dirty"), 0)
        ref = yaml.safe_load((self.root / "run" / "stable" / "s" / "m" /
                              "baseline_ref.yaml").read_text(encoding="utf-8"))
        self.assertEqual(ref["identity_status"], "unverified")

    def test_manifest_prefers_2arch_runtime(self):
        arch = self.module / "contract" / "runtime"
        arch.mkdir(parents=True)
        (arch / "baseline_manifest.yaml").write_text(yaml.safe_dump({
            "version": 1, "scopes": {"framework": "src/f"}, "capabilities": [{"id": "class:A"}],
        }, allow_unicode=True), encoding="utf-8")
        with patch.object(ba, "git_state", return_value=("abc", True)):
            self.assertEqual(self.run_tool(), 0)
        ref = yaml.safe_load((self.root / "run" / "stable" / "s" / "m" /
                              "baseline_ref.yaml").read_text(encoding="utf-8"))
        self.assertEqual(ref["source_manifest"],
                         "run/m/contract/runtime/baseline_manifest.yaml")

    def test_manifest_falls_back_to_1spec_runtime(self):
        stable = self.root / "run" / "stable" / "s" / "m"
        (stable / "baseline_manifest.yaml").unlink()
        fallback = self.module / "brief" / "runtime"
        fallback.mkdir(parents=True)
        (fallback / "baseline_manifest.yaml").write_text(yaml.safe_dump({
            "version": 1, "scopes": {"framework": "src/f"}, "capabilities": [{"id": "class:A"}],
        }, allow_unicode=True), encoding="utf-8")
        with patch.object(ba, "git_state", return_value=("abc", True)):
            self.assertEqual(self.run_tool(), 0)
        ref = yaml.safe_load((stable / "baseline_ref.yaml").read_text(encoding="utf-8"))
        self.assertEqual(ref["source_manifest"],
                         "run/m/brief/runtime/baseline_manifest.yaml")


if __name__ == "__main__":
    unittest.main()
