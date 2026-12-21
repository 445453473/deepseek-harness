# -*- coding: utf-8 -*-
"""契约快照：flow YAML 与代码 / 两套 skill 树的关键契约一致，防止文档再漂移。"""
from pathlib import Path

from core import artifacts
from core.pipeline import ids

ROOT = Path(__file__).resolve().parents[4]
DESIGN_YAML = (ROOT / ".opencode" / "skills" / "sdd" / "3-design" / "test"
               / "test-design-skill" / "references" / "yaml" / "design.yaml")
SKILL_DIRS = [
    ROOT / ".opencode" / "skills" / "sdd" / "3-design" / "test",
    ROOT / ".opencode" / "skills" / "sdd" / "5-test-rule",
]

STALE_TOKENS = (
    "5-test-rule/test/", "1-data", "2-fixtures", "3-run", "4-fixed", "6-env",
    "0-sources", "1-req", "2-case", "3-plan", "4-stages", "3-design/test/_common",
    "3-excel/manifest", "3-excel/test-cases", "5-fixtures", "1-run/", "2-fixed/",
    "3-kb-evolve/", "0-test-source", "1-test-run-skill",
)
# 人读产物标题不得再用旧层号（代码注释里提及「禁止 5-fixtures」除外）
STALE_REPORT_TITLES = ("# 1-run", "# 2-fixed", "# 3-run", "# 4-fixed", "# 3-kb-evolve")
PIPELINE_PY = ROOT / "xc" / "tools" / "xc-test" / "core" / "pipeline"


def _nodes(doc: dict) -> dict:
    return {n["id"]: n for n in doc.get("nodes") or []}


def test_design_yaml_gates_follow_contract_order():
    doc = artifacts.read_yaml(DESIGN_YAML)
    nodes = _nodes(doc)
    assert list(nodes) == doc["stage_order"]
    gated = [n["gate"] for n in doc["nodes"] if n.get("gate")]
    assert gated == list(ids.GATES)
    assert set(doc["spec_once"]) | set(doc["per_stage"]) <= set(doc["stage_order"])
    assert not set(doc["spec_once"]) & set(doc["per_stage"])


def test_design_yaml_stops_at_specified():
    doc = artifacts.read_yaml(DESIGN_YAML)
    nodes = _nodes(doc)
    assert "excel" not in nodes and "review" not in nodes and "fixtures" not in nodes
    assert "data" not in nodes
    assert doc["terminal"] == "check"
    assert list(doc.get("per_stage") or []) == []
    assert nodes["check"]["gate"] == "spec_ready"


def test_skill_trees_have_no_stale_paths():
    for base in SKILL_DIRS:
        for suffix in ("*.md", "*.yaml", "*.yml", "*.tmpl"):
            for path in sorted(base.rglob(suffix)):
                text = path.read_text(encoding="utf-8")
                for token in STALE_TOKENS:
                    assert token not in text, "%s 含过期路径 %s" % (path.relative_to(ROOT), token)


EXTERNAL_DOC_DEPS = (
    # 禁外部方案/契约文档路径与编号；领域用语「通用基座」保留在 SKILL 正文，不在此列。
    "契约 §", ".zcode/docs/", "改造方案.md", "标准产物契约.md", "统一方案.md",
    "42332_12_9", "10001-基座补齐",
)


def test_skill_trees_are_self_contained():
    """技能包不得依赖外部方案/契约文档；规则须落在本包 references/。"""
    bases = list(SKILL_DIRS) + [ROOT / "xc/knowledge/frameworks/test/game-mahjong"]
    for base in bases:
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in {".md", ".yaml", ".yml"}:
                continue
            text = path.read_text(encoding="utf-8")
            for token in EXTERNAL_DOC_DEPS:
                assert token not in text, "%s 依赖外部文档片段 %s" % (
                    path.relative_to(ROOT), token)
    design_rules = (ROOT / "skills/3-design-detail/test-design-skill/references/rules.md")
    verify_rules = (ROOT / "skills"
                    / "gamelogic" / "test-gamelogic-rule-skill"
                    / "references" / "rules.md")
    assert design_rules.is_file() and verify_rules.is_file()


def test_pipeline_reports_have_no_stale_titles():
    for path in sorted(PIPELINE_PY.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for token in STALE_REPORT_TITLES:
            assert token not in text, "%s 含过期人读标题 %s" % (path.relative_to(ROOT), token)


def test_code_enums_are_the_source():
    from core.pipeline import flow, state
    assert ids.GATES and ids.VERIFY_GATES and ids.DIMENSIONS and ids.ASSERTION_PROFILES
    assert state.FAILURE_CLASSES and flow.PROMOTE_KINDS
    doc = artifacts.read_yaml(DESIGN_YAML)
    gated = [n["gate"] for n in doc["nodes"] if n.get("gate")]
    assert gated == list(ids.GATES)
