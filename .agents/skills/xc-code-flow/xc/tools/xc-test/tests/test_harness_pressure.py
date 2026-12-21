# -*- coding: utf-8 -*-
"""writing-skills 压力场景 smoke：双基座不串游 + playbook 序锁 + KB 脊柱角色头。"""
from __future__ import annotations

from pathlib import Path

from core.pipeline import harness, repair, state as state_mod

ROOT = Path(__file__).resolve().parents[4]  # xc-flow
KB = ROOT / "xc/knowledge/frameworks/test/game-mahjong"


def test_fix_limit_is_ten():
    assert state_mod.FIX_LIMIT == 10


def test_promote_cap_default_positive():
    assert harness.PROMOTE_CAP >= 1


def test_playbook_case_defect_order_locked():
    """METHODS 唯一 home=repair；与 experience-playbook 约定序一致。"""
    assert repair.METHODS["case_defect"][0] == "limits-align"
    assert repair.METHODS["case_defect"][-1] == "narrow-scope"
    assert repair.METHODS["implementation_defect"][1] == "rerun-same"
    assert "kb-ref-resync" in repair.METHODS["case_defect"]
    assert repair.method_action("based-on-chain") == "diverge_cross_stage"
    playbook = Path(__file__).resolve().parents[1] / "scripts/test-harness/experience-playbook.md"
    assert "diverge_cross_stage" in playbook.read_text(encoding="utf-8")
    assert harness.METHODS is repair.METHODS


def test_kb_spine_readme_and_consume_roles():
    readme = (KB / "_common" / "README.md").read_text(encoding="utf-8")
    consume = (KB / "_common" / "CONSUME.md").read_text(encoding="utf-8")
    assert "学习脊柱" in readme
    assert "与验证流程对齐" in readme
    assert "core.pipeline.repair" in readme
    assert "附录" in consume and "禁止手改" in consume
    assert "学习脊柱" in consume and ("不是" in consume)


def test_consume_generator_matches_spine_contract():
    """kb --write 不得冲掉「附录 / 非脊柱入口」口径。"""
    from core import kb_catalog
    _docs, parts, _probs = kb_catalog.build_parts()
    text = kb_catalog.render_consume(parts, kb_catalog.case_rows())
    assert "附录" in text and "学习脊柱" in text
    assert "差分行" in text
    assert "promote-writeback.md" in text


def test_kb_index_ladder_role_headers():
    """各基座 index/ladder-map 须声明角色，避免当第二全表。"""
    checks = [
        ("10001/fan/index.md", "角色=登记表"),
        ("10001/fan/ladder-map.md", "角色=挂阶差分"),
        ("42332/fan/index.md", "角色=登记表"),
        ("42332/fan/ladder-map.md", "角色=挂阶差分"),
        ("42355/fan/index.md", "角色=登记表"),
        ("42355/fan/ladder-map.md", "角色=挂阶差分"),
        ("10001/operation/index.md", "角色=登记表"),
        ("10001/operation/ladder-map.md", "角色=挂阶差分"),
    ]
    for rel, marker in checks:
        text = (KB / rel).read_text(encoding="utf-8")
        assert marker in text, "%s 缺角色头 %s" % (rel, marker)


def test_pressure_42332_has_gd_fans_not_polluting_42355():
    d32 = KB / "42332" / "fan" / "data"
    d55 = KB / "42355" / "fan" / "data"
    gd = sorted(p.name for p in d32.glob("GD-FAN-*.md")) if d32.is_dir() else []
    assert len(gd) >= 13, "42332 应有 ≥13 张 GD-FAN-*：%s" % gd
    # 42355 不得出现萧山 GD-FAN 卡
    leak = list(d55.glob("GD-FAN-*.md")) if d55.is_dir() else []
    assert not leak, "42355 串入 GD-FAN：%s" % leak


def test_pressure_shifeng_only_on_42332_if_present():
    s32 = KB / "42332" / "fan" / "data" / "GD-FAN-SHIFENG_ZIMO.md"
    s55 = list((KB / "42355" / "fan" / "data").glob("*SHIFENG*")) if (KB / "42355" / "fan" / "data").is_dir() else []
    assert s32.is_file(), "压力场景1：42332 应有 GD-FAN-SHIFENG_ZIMO"
    assert not s55, "压力场景1：42355 不应有 SHIFENG 卡：%s" % s55
