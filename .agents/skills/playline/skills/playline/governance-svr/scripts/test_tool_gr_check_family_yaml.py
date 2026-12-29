# -*- coding: utf-8 -*-
"""家族 YAML 上游输入声明的契约测试。"""
import importlib.util
import unittest
import tempfile
from pathlib import Path
import yaml

spec = importlib.util.spec_from_file_location("family_check", Path(__file__).with_name("tool-gr-check-family-yaml.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class UpstreamTest(unittest.TestCase):
    def test_code_waves_for_both_families(self):
        skills = mod.repo_root() / "skills/land-source"
        for family in mod.FAMILIES:
            import sys
            sys.path.insert(0, str(mod.repo_root() / "scripts" / "common"))
            from bootstrap import workspace_root
            data = yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / "1-code-data-skill" / "data.yaml").read_text(encoding="utf-8-sig"))
            rows = {r["type"]: r for r in data["modules"]}
            self.assertEqual({rows[k]["wave"] for k in ("define", "config")}, {1})
            self.assertEqual(rows["data"]["wave"], 2)
            self.assertEqual(set(rows["data"]["depends_on"]), {"define", "config"})
            core = yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / "2-code-core-skill" / "core.yaml").read_text(encoding="utf-8-sig"))
            rows = {r["type"]: r for r in core["modules"]}
            self.assertEqual(rows["context"]["wave"], 1)
            self.assertEqual(rows["algorithm"]["wave"], 2)
            self.assertEqual(set(rows["algorithm"]["depends_on"]), {"context", "fantype"} if "fantype" in rows else {"context"})
            if "fantype" in rows:
                self.assertEqual(rows["fantype"]["wave"], 1)
            for row in rows.values():
                for dep in row.get("depends_on", []):
                    self.assertLess(rows[dep]["wave"], row["wave"])

    def test_wave_instructions_gate_previous_wave(self):
        skills = mod.repo_root() / "skills/land-source"
        for name in ("1-code-data-skill", "2-code-core-skill"):
            text = (skills / name / "SKILL.md").read_text(encoding="utf-8-sig")
            self.assertIn("depends_on", text)
            self.assertIn("更早波次", text)
            self.assertIn("依赖失败的条目记录阻塞", text)
            self.assertIn("land-source.start.json", text)
            self.assertIn("SHA-256", text)

    def test_checks_nested_and_route_knowledge_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "packs/demo/frameworks/server/base/a.md"
            p.parent.mkdir(parents=True)
            p.write_text("a", encoding="utf-8")
            old = __import__("os").environ.get("PLAYLINE_WORKSPACE")
            __import__("os").environ["PLAYLINE_WORKSPACE"] = str(root)
            data = {"route_input_files": ["knowledge/frameworks/server/base/a.md"],
                    "modules": [{"type": "x", "input_files": ["knowledge/frameworks/server/base/missing.md"]}]}
            try:
                issues = mod.knowledge_path_issues(root, data, "demo")
            finally:
                if old is None:
                    __import__("os").environ.pop("PLAYLINE_WORKSPACE", None)
                else:
                    __import__("os").environ["PLAYLINE_WORKSPACE"] = old
            self.assertEqual(len(issues), 1)
            self.assertIn("missing.md", issues[0])
    def test_core_waves_and_algorithm_fantype_dependency(self):
        skills = mod.repo_root() / ".dsh" / "skills" / "sdd"
        for family in mod.FAMILIES:
            import sys
            sys.path.insert(0, str(mod.repo_root() / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / family / "stage-yaml" / "2-blueprint-core-skill" / "core.yaml"
            rows = {row["type"]: row for row in yaml.safe_load(path.read_text(encoding="utf-8-sig"))["modules"]}
            self.assertEqual(rows["context"]["wave"], 1)
            self.assertEqual(rows["fantype"]["wave"], 1)
            self.assertEqual(rows["algorithm"]["wave"], 2)
            self.assertIn("run/<module>/blueprint/server/dd_fantype.md", rows["algorithm"]["input_files"])

    def test_each_module_and_output(self):
        path = "run/<module>/contract/hld_flow.md"
        data = {"required_upstream": [path], "modules": [
            {"type": "a", "input_files": [path]}, {"type": "b", "input_files": []}]}
        self.assertEqual(len(mod.required_upstream_issues(data, {"hld_flow.md"})), 1)
        data["modules"][1]["input_files"] = [path]
        self.assertEqual(mod.required_upstream_issues(data, {"hld_flow.md"}), [])
        self.assertEqual(len(mod.required_upstream_issues(data, {"wrong.md"})), 2)

    def test_both_families_declare_and_inject_required_inputs(self):
        skills = mod.repo_root() / ".dsh" / "skills" / "sdd"
        cases = [
            ("blueprint/server/write-blueprint-step-skill", "step.yaml", None, "hld_flow.md"),
            ("blueprint/server/2-blueprint-core-skill", "core.yaml", "algorithm", "hld_fan.md"),
            ("blueprint/server/4-blueprint-logic-skill", "logic.yaml", "logic", "hld_flow.md"),
        ]
        for family in mod.FAMILIES:
            outputs = mod.arch_outputs(skills, family)
            for skill, file, typ, output in cases:
                import sys
                sys.path.insert(0, str(mod.repo_root() / "scripts" / "common"))
                from bootstrap import workspace_root
                data = yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / Path(skill).name / file).read_text(encoding="utf-8-sig"))
                expected = "run/<module>/contract/" + output
                self.assertEqual(mod.required_upstream_issues(data, outputs), [])
                rows = [row for row in data["modules"] if typ is None or row["type"] == typ]
                self.assertTrue(rows)
                for row in rows:
                    self.assertIn(expected, row["input_files"])
                    self.assertIn(expected, row.get("required_upstream", data.get("required_upstream", [])))


if __name__ == "__main__":
    unittest.main()
