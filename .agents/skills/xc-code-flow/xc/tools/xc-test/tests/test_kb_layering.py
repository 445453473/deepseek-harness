# -*- coding: utf-8 -*-
"""KB 分层守门：公共标准单源、游戏层只留差异、家族引用、目录与 CLI 幂等。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from adapters import feature_rules as fra
from core import kb_catalog, paths
from tests.kb_env import LIVE_BASES, skip_unless_base

ROOT = Path(__file__).resolve().parents[4]
CLI = ROOT / "xc" / "tools" / "xc-test" / "cli.py"
KB = paths.KB_ROOT
STANDARD_DOCS = {"scope.md", "scenario.md", "quality.md", "schema.md", "data-schema.md", "fixture.md"}


def _rules_doc(base: str, feature: str) -> dict:
    return yaml.safe_load((paths.base_dir(base) / feature / "rules" / fra.CONFIG).read_text())


def test_game_operation_rules_are_thin_wrappers():
    assert LIVE_BASES, "live KB 无游戏基座"
    for base in LIVE_BASES:
        doc = _rules_doc(base, "operation")
        assert doc["extends"] == "_common"
        assert set(doc) <= {"schema_version", "feature", "extends", "base", "display_name"}, doc
        assert fra.load(base, "operation")["rules"]["hu"]["forms"]
        rules_dir = paths.base_dir(base) / "operation" / "rules"
        present = {p.name for p in rules_dir.glob("*.md")}
        assert not (present & STANDARD_DOCS), "%s 仍复制公共文档: %s" % (base, present)


@skip_unless_base("42320")
def test_fan_game_rules_keep_only_game_differences():
    doc = _rules_doc("42320", "fan")
    assert doc["extends"] == "_common"
    for inherited in ("methods", "modes", "case_id", "assertion", "scenario", "schema"):
        assert inherited not in doc, "fan 游戏层仍重复声明 %s" % inherited
    rules_dir = paths.base_dir("42320") / "fan" / "rules"
    present = {p.name for p in rules_dir.glob("*.md")}
    assert not (present & {"data-schema.md", "schema.md", "fixture.md"}), present


@skip_unless_base("42320")
def test_fan_conditions_cover_composition_rows():
    """家族只由 composition.md 判别；条件表番型都在组合表内，条件表不再写家族。"""
    from core import fan_composition, kbmd
    rules = fra.load("42320", "fan")["rules"]
    conditions = rules["fan_conditions"]
    assert all("family" not in cond for cond in conditions.values())
    comp = kbmd.table((paths.base_dir("42320") / "fan" / "composition.md").read_text(), "组合")
    assert set(conditions) <= {r["fan_name"] for r in comp}
    assert "fan_families" not in rules and fan_composition.vocab().family_ids


def test_rules_layers_are_config_plus_knowledge():
    allowed = {fra.CONFIG, fra.KNOWLEDGE}
    for rules_dir in KB.glob("*/*/rules"):
        assert (rules_dir / fra.CONFIG).is_file(), rules_dir
        stray = {p.name for p in rules_dir.iterdir() if p.suffix != ".md"} - allowed
        assert not stray, "%s 非白名单文件: %s" % (rules_dir, stray)
        doc = yaml.safe_load((rules_dir / fra.CONFIG).read_text())
        assert set(doc) <= fra.CONFIG_KEYS, (rules_dir, set(doc) - fra.CONFIG_KEYS)


def test_knowledge_rejects_unregistered_section(tmp_path):
    path = tmp_path / fra.KNOWLEDGE
    path.write_text("# x\n\n## 未登记\n\n| 键 | 值 |\n| --- | --- |\n| a | b |\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未登记的知识节"):
        fra.knowledge_rules(path, {})


def test_common_layer_has_no_version_wording():
    bad = []
    for path in (KB / "_common").rglob("*.md"):
        text = path.read_text()
        for token in ("v2", "V2", "存量", "旧格式", "首版", "首期"):
            if token in text:
                bad.append("%s 含 %s" % (path.name, token))
    assert not bad, bad


def test_catalog_docs_and_json_are_current(tmp_path, monkeypatch):
    assert kb_catalog.check() == []
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    kb_catalog.write("m1")
    catalog = paths.sources_dir("m1") / "kb-catalog.json"
    assert catalog.is_file()
    from core import contracts
    assert contracts.check_file(catalog, "xflow-source-kb-catalog") == []


def test_kb_cli_check_passes():
    proc = subprocess.run([sys.executable, str(CLI), "kb", "--check"],
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_migrated_42320_mode_cards_live_in_42320():
    old = ("10001-GD-CHI-001", "10001-GD-PENG-001", "10001-GD-PENG-002",
           "10001-GD-GANG-001", "10001-FJ-CHI-001", "10001-FJ-PENG-001",
           "10001-FJ-GANG-001")
    for case_id in old:
        assert not (paths.base_dir("10001") / "operation" / "data" / ("%s.md" % case_id)).exists()
    from tests.kb_env import HAS_42320
    if not HAS_42320:
        return
    for case_id in ("GD-CHI-016", "GD-PENG-017", "GD-PENG-018",
                    "GD-GANG-019", "FJ-CHI-017", "FJ-PENG-019",
                    "FJ-GANG-020"):
        assert (paths.base_dir("42320") / "operation" / "data" / ("%s.md" % case_id)).is_file()


def test_format_problems_flags_non_md_and_embedded_blocks(tmp_path, monkeypatch):
    assert kb_catalog.format_problems() == []
    (tmp_path / "77001" / "fan" / "rules").mkdir(parents=True)
    (tmp_path / "77001" / "test-config.yaml").write_text("players: [4]\n", encoding="utf-8")
    (tmp_path / "77001" / "fan" / "rules" / "rules.yaml").write_text("a: 1\n", encoding="utf-8")
    (tmp_path / "77001" / "fan" / "index.md").write_text("# x\n\n```yaml\na: 1\n```\n", encoding="utf-8")
    monkeypatch.setattr(paths, "KB_ROOT", tmp_path)
    got = kb_catalog.format_problems()
    assert any("非 md 文件不在白名单" in p and "rules.yaml" in p for p in got), got
    assert any("内嵌 yaml" in p for p in got), got
    assert not any("test-config.yaml" in p for p in got), got
