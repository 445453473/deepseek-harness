# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tool-common-run-hooks.py")
    spec = importlib.util.spec_from_file_location("run_hooks", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class RunHooksTests(unittest.TestCase):
    def test_runs_declared_plugin_and_writes_report(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "hook.py"
            plugin.write_text(
                "def run(ctx):\n"
                "    return [{'severity': 'P1', 'message': 'demo ' + ctx['hook']}]\n",
                encoding="utf-8",
            )
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {
                "profile": "demo",
                "code_root": "code",
                "plugins": {"checks": [{"id": "demo", "stage": "land-source", "hook": "x", "entry": str(plugin)}]},
            }
            module_dir = root / "run" / "m1"
            rc = mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(module_dir)])
            self.assertEqual(rc, 0)
            report = module_dir / "land-source" / "runtime" / "hooks_x.md"
            self.assertTrue(report.is_file())
            self.assertIn("demo x", report.read_text(encoding="utf-8"))

    def test_missing_entry_blocks(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {
                "profile": "demo",
                "code_root": "code",
                "plugins": {"checks": [{"id": "demo", "stage": "land-source", "hook": "x", "entry": str(root / "nope.py")}]},
            }
            rc = mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(root / "run" / "m1")])
            self.assertEqual(rc, 1)

    def test_plugin_error_blocks(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "hook.py"
            plugin.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {
                "profile": "demo",
                "code_root": "code",
                "plugins": {"checks": [{"id": "demo", "stage": "land-source", "hook": "x", "entry": str(plugin)}]},
            }
            rc = mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(root / "run" / "m1")])
            self.assertEqual(rc, 1)

    def test_zero_selected_requires_flag(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {"profile": "demo", "code_root": "code", "plugins": {"checks": []}}
            module_dir = root / "run" / "m1"
            self.assertEqual(mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(module_dir)]), 0)
            self.assertEqual(mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(module_dir), "--require-selected"]), 1)

    def test_default_hook_matches_stage_close(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "hook.py"
            plugin.write_text("def run(ctx):\n    return []\n", encoding="utf-8")
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {
                "profile": "demo",
                "code_root": "code",
                "plugins": {"checks": [{"id": "demo", "stage": "land-source", "entry": str(plugin)}]},
            }
            rc = mod.main(["--stage", "land-source", "--hook", "stage_close", "--module", "m1", "--module-dir", str(root / "run" / "m1"), "--require-selected"])
            self.assertEqual(rc, 0)

    def test_p0_blocks(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "hook.py"
            plugin.write_text("def run(ctx):\n    return [{'severity': 'P0', 'message': 'bad'}]\n", encoding="utf-8")
            mod.repo_root = lambda: root
            mod.profile_data = lambda _root=None: {
                "profile": "demo",
                "code_root": "code",
                "plugins": {"checks": [{"id": "demo", "stage": "land-source", "hook": "x", "entry": str(plugin)}]},
            }
            rc = mod.main(["--stage", "land-source", "--hook", "x", "--module", "m1", "--module-dir", str(root / "run" / "m1")])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
