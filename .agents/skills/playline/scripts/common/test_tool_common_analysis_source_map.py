# -*- coding: utf-8 -*-
"""契约测试：反向追溯只接受真实 canonical 原子或存在的详设符号。"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-analysis.py")
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("tool_common_analysis_sm", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class SourceMapRefTest(unittest.TestCase):
    def _module(self, root: Path) -> Path:
        module = root / "42324"
        (module / "brief").mkdir(parents=True)
        (module / "brief" / "feature_index.json").write_text(
            json.dumps({"stages": [{"atoms": [{"id": "AT-ST-AUTO-001"}]}]}), encoding="utf-8")
        (module / "blueprint" / "server").mkdir(parents=True)
        (module / "blueprint" / "server" / "dd_data.md").write_text(
            "### GetFoo\n", encoding="utf-8")
        return module

    def _issues(self, module: Path, refs: list[str]) -> list[str]:
        rows = [{"file": "src/a.cpp", "status": "mapped", "dd_refs": refs}]
        issues: list[str] = []
        MODULE.validate_source_map(module, rows, {MODULE.norm_path("src/a.cpp")},
                                   MODULE.canonical_atoms(module), "source_map", issues)
        return issues

    def test_canonical_and_symbol_pass(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self.assertEqual(self._issues(module, ["AT-ST-AUTO-001"]), [])
            self.assertEqual(self._issues(module, ["blueprint/server/dd_data.md#GetFoo"]), [])

    def test_unknown_atom_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self.assertTrue(any("未知 canonical" in x for x in self._issues(module, ["AT-ST-AUTO-999"])))

    def test_bare_file_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self.assertTrue(any("必须是 文件#符号" in x for x in self._issues(module, ["blueprint/server/dd_data.md"])))

    def test_missing_symbol_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self.assertTrue(any("详设/符号不存在" in x for x in self._issues(module, ["blueprint/server/dd_data.md#NoSuch"])))

    def test_new_delivery_takes_precedence_over_old_index(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            spec = module / "brief"
            (spec / "stages").mkdir()
            (spec / "stages/阶段.md").write_text("# ST-001 阶段\n#### R-TEST-01 规则\n", encoding="utf-8")
            (spec / "source_manifest.json").write_text(json.dumps({"version": 2, "files": [{"path": "阶段.md"}]}), encoding="utf-8")
            self.assertEqual(MODULE.canonical_atoms(module), {"R-TEST-01"})
            (spec / "source_manifest.json").write_text('{"version": 1}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "版本"):
                MODULE.canonical_atoms(module)

    def test_code_root_relative_absolute_and_windows_separators(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            code = root / "代码"
            source = code / "src" / "a" / "same.cpp"
            source.parent.mkdir(parents=True)
            source.write_text("int a;", encoding="utf-8")
            source_set = {MODULE.norm_path(str(source))}
            for raw in (str(source), "src/a/same.cpp", r"src\a\same.cpp", str(source).replace("/", "\\")):
                issues = []
                files = MODULE.validate_source_map(module, [{"file": raw, "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#GetFoo"]}],
                                                   source_set, set(), "source_map", issues, code_root=str(code))
                self.assertEqual(issues, [])
                self.assertEqual(files, source_set)

    def test_relative_source_inventory_uses_nested_code_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            code = root / "nested" / "code"
            source = code / "src/game_demo/a.cpp"
            source.parent.mkdir(parents=True)
            source.write_text("int a;", encoding="utf-8")
            units = {"code_root": str(code), "source_files": ["src/game_demo/a.cpp"],
                     "shards": [{"id": "dd_data"}]}
            data = {"dd_data": {"checked_files": ["src/game_demo/a.cpp"],
                    "source_map": [{"file": "src/game_demo/a.cpp", "status": "mapped",
                                    "dd_refs": ["blueprint/server/dd_data.md#GetFoo"]}]}}
            slices = module / "land-source/runtime/source_slices.yaml"
            slices.parent.mkdir(parents=True)
            slices.write_text("slices:\n  dd_data:\n    - src/game_demo/a.cpp\n", encoding="utf-8")
            self.assertEqual(MODULE.source_slice_issues(module, units, data, required=True), [])

    def test_outside_and_same_basename_not_matched(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            code = root / "code"
            source = code / "src/a/same.cpp"
            source.parent.mkdir(parents=True)
            source.write_text("int a;", encoding="utf-8")
            source_set = {MODULE.norm_path(str(source))}
            for raw in ("src/b/same.cpp", "../outside.cpp", str(root / "outside.cpp")):
                issues = []
                MODULE.validate_source_map(module, [{"file": raw, "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#GetFoo"]}],
                                           source_set, set(), "source_map", issues, code_root=str(code))
                self.assertTrue(any("非本源" in x for x in issues), issues)

    def test_generated_status_requires_classified_member(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            code = root / "version" / "code"
            series = code / "src/game_demo"
            for name in ("ordinary.cpp", "demo_server/Version/generated.cpp", "m.PB.H"):
                path = series / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")
            sources, generated = MODULE.partition_source_files(str(code), "demo", "demo")
            self.assertEqual(sources, [str((series / "ordinary.cpp").resolve())])
            self.assertEqual(generated, {str((series / "demo_server/Version/generated.cpp").resolve()), str((series / "m.PB.H").resolve())})
            issues = []
            MODULE.validate_source_map(module, [{"file": "src/game_demo/ordinary.cpp", "status": "generated", "reuse_basis": "generator"}],
                                       set(sources), set(), "source_map", issues, str(code), generated)
            self.assertTrue(any("不是本系列生成文件" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
