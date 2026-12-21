# -*- coding: utf-8 -*-
"""Failing-first tests for tools/template script layout + @xc.asset headers."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tool-common-check-asset-layout.py")
    spec = importlib.util.spec_from_file_location("check_asset_layout", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _header(asset_id: str) -> str:
    return (
        "# -*- coding: utf-8 -*-\n"
        "# @xc.asset id: %s\n"
        "# @layer: tool\n"
        "print(0)\n" % asset_id
    )


def _repo(tmp: Path) -> Path:
    (tmp / "xc" / "tools").mkdir(parents=True)
    (tmp / "xc" / "knowledge" / "template").mkdir(parents=True)
    return tmp


class AssetHeaderTests(unittest.TestCase):
    def test_missing_header_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo / "xc" / "tools" / "task" / "tool-tk-demo.py",
                "print(1)\n",
            )
            errs = mod.check(repo)
            self.assertTrue(any("tool-tk-demo.py" in e and "asset" in e.lower() for e in errs))

    def test_id_must_equal_stem(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo / "xc" / "tools" / "task" / "tool-tk-demo.py",
                _header("wrong-id"),
            )
            errs = mod.check(repo)
            self.assertTrue(any("stem" in e and "tool-tk-demo" in e for e in errs))

    def test_matching_header_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo / "xc" / "tools" / "task" / "tool-tk-demo.py",
                _header("tool-tk-demo"),
            )
            self.assertEqual(mod.check(repo), [])

    def test_skips_opencode_skills(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo / ".opencode" / "skills" / "demo-skill" / "scripts" / "foo.py",
                "print(1)\n",
            )
            self.assertEqual(mod.check(repo), [])

    def test_skips_test_files(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo / "xc" / "tools" / "task" / "test_tool_tk_demo.py",
                "print(1)\n",
            )
            _write(
                repo / "xc" / "tools" / "task" / "tool-tk-demo.py",
                _header("tool-tk-demo"),
            )
            self.assertEqual(mod.check(repo), [])


class CommonPlacementTests(unittest.TestCase):
    def test_tool_common_at_root_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "tools"
                / "tool-common-check-profile-boundary.py",
                _header("tool-common-check-profile-boundary"),
            )
            errs = mod.check(repo)
            self.assertTrue(any("common/" in e and "profile-boundary" in e for e in errs))

    def test_phase_scripts_at_root_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            tools = repo / "xc" / "tools"
            _write(
                tools / "tool-common-check-phase.py",
                _header("tool-common-check-phase"),
            )
            errs = mod.check(repo)
            self.assertTrue(any("common/" in e and "check-phase" in e for e in errs))

    def test_tool_common_in_common_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "tools"
                / "common"
                / "tool-common-check-profile-boundary.py",
                _header("tool-common-check-profile-boundary"),
            )
            self.assertEqual(mod.check(repo), [])


class TestColocationTests(unittest.TestCase):
    def test_ci_test_at_tools_root_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            tools = repo / "xc" / "tools"
            _write(
                tools / "code-implement" / "tool-ci-check-compile.py",
                _header("tool-ci-check-compile"),
            )
            _write(tools / "test_tool_ci_check_compile.py", "print(1)\n")
            errs = mod.check(repo)
            self.assertTrue(any("test_tool_ci_check_compile.py" in e for e in errs))

    def test_ci_test_beside_impl_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            tools = repo / "xc" / "tools" / "code-implement"
            _write(tools / "tool-ci-check-compile.py", _header("tool-ci-check-compile"))
            _write(tools / "test_tool_ci_check_compile.py", "print(1)\n")
            self.assertEqual(mod.check(repo), [])

    def test_phase_test_at_root_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            tools = repo / "xc" / "tools"
            _write(
                tools / "common" / "tool-common-change-phase-impl.py",
                _header("tool-common-change-phase-impl"),
            )
            _write(tools / "test_tool_common_change_phase_impl.py", "print(1)\n")
            errs = mod.check(repo)
            self.assertTrue(
                any("test_tool_common_change_phase_impl.py" in e for e in errs)
            )


class ToolTplMappingTests(unittest.TestCase):
    def test_tpl_script_without_matching_launcher_is_error(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "design-detail"
                / "scripts"
                / "tpl-dd-script-check-design-md.py",
                _header("tpl-dd-script-check-design-md"),
            )
            errs = mod.check(repo)
            self.assertTrue(
                any("tool-dd-check-design-md.py" in e and "missing" in e.lower() for e in errs)
            )

    def test_matching_launcher_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "design-detail"
                / "scripts"
                / "tpl-dd-script-check-design-md.py",
                _header("tpl-dd-script-check-design-md"),
            )
            _write(
                repo
                / ".xflow"
                / "xc"
                / "tools"
                / "design-detail"
                / "tool-dd-check-design-md.py",
                _header("tool-dd-check-design-md"),
            )
            self.assertEqual(mod.check(repo), [])

    def test_run_gates_alias_to_check_gates(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "code-implement"
                / "scripts"
                / "server"
                / "tpl-ci-script-run-gates.py",
                _header("tpl-ci-script-run-gates"),
            )
            _write(
                repo
                / ".xflow"
                / "xc"
                / "tools"
                / "code-implement"
                / "tool-ci-check-gates.py",
                _header("tool-ci-check-gates"),
            )
            self.assertEqual(mod.check(repo), [])

    def test_skips_spec_check_and_common_tpl_mapping(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = _repo(Path(raw))
            _write(
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "spec-check"
                / "scripts"
                / "tpl-sc-script-check-refs.py",
                _header("tpl-sc-script-check-refs"),
            )
            _write(
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "common"
                / "principle-check"
                / "scripts"
                / "tpl-pc-script-run.py",
                _header("tpl-pc-script-run"),
            )
            self.assertEqual(mod.check(repo), [])


if __name__ == "__main__":
    unittest.main()
