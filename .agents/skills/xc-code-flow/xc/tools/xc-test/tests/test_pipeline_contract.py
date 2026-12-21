# -*- coding: utf-8 -*-
"""测试管线契约：skills / 闸与 ID 常量 / 阶梯孪生 / 10001 基座。

运行：cd xc/tools/xc-test && python3 -m pytest -q tests/test_pipeline_contract.py
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SK = ROOT / ".opencode" / "skills" / "sdd"
DESIGN = SK / "3-design" / "test"
VERIFY = SK / "5-test-rule" / "gamelogic"
VERIFY_ORCH = SK / "5-test-rule" / "test-rule-skill"
KB = ROOT / "xc" / "knowledge" / "frameworks" / "test" / "game-mahjong"
LADDER = KB / "_common" / "ladder"
XT = ROOT / "xc" / "tools" / "xc-test"
if str(XT) not in sys.path:
    sys.path.insert(0, str(XT))

import yaml  # noqa: E402

from core import kb_catalog  # noqa: E402
from core.pipeline import docs, ids, ladder_list  # noqa: E402

MAIN_SKILL_FILES = sorted(list(DESIGN.glob("*/SKILL.md")) + list(VERIFY.glob("*/SKILL.md")) + [
    DESIGN / "test-design-skill/references/yaml/design.yaml",
    VERIFY / "5-test-run-skill/references/yaml/run.yaml",
    VERIFY / "6-test-fixed-skill/references/yaml/fix.yaml",
    VERIFY / "test-gamelogic-rule-skill/references/yaml/advance.yaml",
    VERIFY / "test-gamelogic-rule-skill/SKILL.md",
    VERIFY_ORCH / "SKILL.md",
    VERIFY_ORCH / "references/yaml/flow.yaml",
    VERIFY_ORCH / "references/yaml/flow-gamelogic.yaml",
])
STALE = tuple(re.compile(r"(?<![\w-])%s" % re.escape(t)) for t in (
    "1-operation/", "2-fan/", "<track>", "1-base", "req-map.yaml", "deltas.md", "deps.yaml",
    "NOT_OPEN", "DEFERRED.md", "progression.md", "runtime/test/sources/", "ladder-state",
    "functions.md", "cli.py flow", "cli.py design", "cli.py ladder", "cli.py replay", "cli.py fix ",
    "migrate-state", "kb_evolve.py", "0-test-source", "5-fixtures", "1-test-run-skill",
    "2-test-fixed-skill", "3-test-kb-evolve", "6-test-fixture-skill",
))
VERSION_WORD = re.compile(r"\bv[12]\b|V2|契约-v|旧|兼容|迁移|legacy|deprecated|compat")


def _yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


class SkillsTest(unittest.TestCase):
    def test_main_files_exist(self):
        self.assertGreaterEqual(len(MAIN_SKILL_FILES), 15)
        for path in MAIN_SKILL_FILES:
            self.assertTrue(path.is_file(), path)

    def test_skill_dirs_match_names(self):
        want_d = {f"{i}-test-{s}-skill" for i, s in enumerate(
            ["source", "common", "base", "case", "plan", "stage", "check"], 1)}
        want_d.add("test-design-skill")
        got_d = {p.name for p in DESIGN.iterdir() if p.is_dir()}
        self.assertEqual(want_d, got_d)
        want_v = {
            "fan-regen-skill",
            "test-gamelogic-rule-skill",
            "1-test-env-skill", "2-test-so-prep-skill", "3-test-data-skill", "4-test-fixture-skill",
            "5-test-run-skill", "6-test-fixed-skill", "7-test-kb-evolve-skill",
        }
        got_v = {p.name for p in VERIFY.iterdir() if p.is_dir()}
        self.assertEqual(want_v, got_v)
        self.assertTrue((VERIFY_ORCH / "SKILL.md").is_file())
        self.assertTrue((VERIFY_ORCH / "references/yaml/flow-gamelogic.yaml").is_file())

    def test_no_stale_tokens_or_version_wording(self):
        hits = []
        for path in MAIN_SKILL_FILES:
            for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                hits += ["%s:%d %s" % (path.relative_to(ROOT), no, t.pattern) for t in STALE if t.search(line)]
                if VERSION_WORD.search(line):
                    hits.append("%s:%d 版本字样" % (path.relative_to(ROOT), no))
        self.assertEqual([], hits)

    def test_skills_use_top_level_cli(self):
        for name in ("test-design-skill", "1-test-source-skill", "5-test-plan-skill",
                     "6-test-stage-skill", "7-test-check-skill"):
            self.assertRegex((DESIGN / name / "SKILL.md").read_text(encoding="utf-8"),
                             r"cli\.py (sources|check|draft)\b", name)
        self.assertIn("cli.py run ", (VERIFY / "5-test-run-skill/SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("run --rerun", (VERIFY / "6-test-fixed-skill/SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("promote --module <module> --apply",
                      (VERIFY / "7-test-kb-evolve-skill/SKILL.md").read_text(encoding="utf-8"))

    def test_skill_trees_have_no_dangling_references(self):
        for skill in list(DESIGN.glob("*/SKILL.md")) + list(VERIFY.glob("*/SKILL.md")):
            for ref in re.findall(r"`(references/[^`]+)`", skill.read_text(encoding="utf-8")):
                self.assertTrue((skill.parent / ref).is_file(), "%s → %s" % (skill.relative_to(ROOT), ref))

    def test_skill_tables_match_parser_columns(self):
        req = (DESIGN / "3-test-base-skill/SKILL.md").read_text(encoding="utf-8")
        case = (DESIGN / "4-test-case-skill/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("| " + " | ".join(docs.REQ_COLUMNS) + " |", req)
        self.assertIn("| " + " | ".join(docs.CASE_COLUMNS) + " |", case)

    def test_no_human_review_stated(self):
        stage = (DESIGN / "6-test-stage-skill/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("无人审", stage)
        self.assertNotIn("approved_sha", stage)
        self.assertIn("fix_attempt", (VERIFY / "5-test-run-skill/SKILL.md").read_text(encoding="utf-8"))


class GateContractTest(unittest.TestCase):
    """闸 / 维度 / ID 规则只在 ids.py；design.yaml 与之一致。"""

    def setUp(self):
        self.design = _yaml(DESIGN / "test-design-skill/references/yaml/design.yaml")

    def test_gates_and_dimensions(self):
        self.assertFalse((LADDER / "generation-gate.yaml").exists())
        self.assertEqual(list(ids.GATES), [n["gate"] for n in self.design["nodes"] if n.get("gate")])
        self.assertTrue(ids.DIMENSIONS and ids.VERIFY_GATES)

    def test_rhythm_matches_design_yaml(self):
        self.assertEqual(list(self.design.get("per_stage") or []), [])
        self.assertTrue(set(self.design["spec_once"]) >= {"common", "req", "cases", "plan", "spec"})
        self.assertEqual(self.design["terminal"], "check")

    def test_id_rules_match_code(self):
        self.assertEqual("", ids.stage_id_problem("FAN-GJ-QIDUI"))
        self.assertTrue(ids.stage_id_problem("OP-NJ-01"))
        self.assertIsNotNone(ids.parse_req_id("REQ-OP-NJ-CHI-01"))
        self.assertIsNotNone(ids.parse_case_id("OP-NJ-CHI-POS-01"))


class LadderListTest(unittest.TestCase):
    def test_ladder_list_clean(self):
        self.assertEqual([], ladder_list.ladder_problems())

    def test_ladder_list_is_single_source(self):
        for name in ("operation-stages.yaml", "fan-stages.yaml", "cross-deps.yaml", "cross-deps.md"):
            self.assertFalse((LADDER / name).exists(), name)
        stages = ladder_list.build_ladder()["stages"]
        self.assertTrue(stages)
        self.assertTrue(all(s["name"] and s["suite"] for s in stages))

    def test_no_macro_or_unlocks_column(self):
        for name in ("ladder-list.md", "operation-stages.md", "fan-stages.md"):
            text = (LADDER / name).read_text(encoding="utf-8")
            self.assertNotIn("$nj_closure_required", text, name)
            self.assertNotIn("通过后解锁", text, name)

    def test_common_ladder_has_no_version_wording(self):
        for path in list(LADDER.glob("*.md")) + list(LADDER.glob("*.yaml")):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bv2\b|契约-v", path.name)


class BaseKnowledgeTest(unittest.TestCase):
    def test_10001_operation_start_stage_has_baseline(self):
        """base-only：挂阶可空；有挂阶时才要求 OP-NJ-DRAW 基准例。勿为过测填挂阶。"""
        doc = kb_catalog.ladder_map(KB / "10001/operation")
        rows = [c for c in doc["cases"] if c.get("stage_id") == "OP-NJ-DRAW" and c.get("standard_example")]
        staged = [c for c in doc["cases"] if c.get("stage_id")]
        if not staged:
            self.assertEqual([], rows)
            self.assertTrue((KB / "10001/operation/data/NJ-DRAW-001.md").is_file())
            return
        self.assertEqual(1, len(rows))
        self.assertTrue((KB / "10001/operation/data" / ("%s.md" % rows[0]["case_id"])).is_file())
        self.assertFalse({"class_id", "cai", "kb_path", "fan_name", "review"} & set(rows[0]))
        self.assertTrue(not rows[0].get("provenance") or rows[0].get("provenance") in ("—", "-"))
        self.assertNotIn("OP-NJ-DRAW", [g["stage_id"] for g in doc.get("gaps") or []])

    def test_10001_fan_not_fabricated(self):
        self.assertFalse(list(KB.glob("*/*/ladder-map.yaml")), "ladder-map 只用 md")
        doc = kb_catalog.ladder_map(KB / "10001/fan")
        self.assertNotIn("审核", (KB / "10001/fan/ladder-map.md").read_text(encoding="utf-8"))
        for row in doc.get("cases") or []:
            self.assertTrue(not row.get("provenance") or row.get("provenance") in ("—", "-"))
            card = (KB / "10001/fan/data" / ("%s.md" % row["case_id"])).read_text(encoding="utf-8")
            self.assertNotIn("agent_provisional", card)
            self.assertNotIn("待人工确认", card)

    def test_kb_is_markdown_except_whitelist(self):
        non_md = sorted(str(p.relative_to(KB)) for p in KB.rglob("*") if p.is_file() and p.suffix != ".md")
        allowed = re.compile(r"^(\d+/test-config\.yaml|[^/]+/[^/]+/rules/config\.yaml)$")
        self.assertEqual([], [p for p in non_md if not allowed.match(p)])
        self.assertEqual([], kb_catalog.format_problems())


if __name__ == "__main__":
    unittest.main()
