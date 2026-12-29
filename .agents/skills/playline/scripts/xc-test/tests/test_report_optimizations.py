# -*- coding: utf-8 -*-
"""42355 验证报告复盘优化项的回归测试。"""
from __future__ import annotations

import cli
from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import docs, flow, gates
from tests.test_pipeline_flow import (
    BASELINE_DRAW,
    CHI_POS,
    KB,
    M,
    REQS,
    use_derived_chi,
    write_cases,
    write_reqs,
)
from tests.test_pipeline_flow import CASES, module  # noqa: F401


def test_check_next_is_draft_when_spec_missing(module):
    """B1：spec_ready 未过（缺 6-stages 规格）时 next 应指向 draft，而非「波次空」。"""
    use_derived_chi()
    out = flow.check(M)
    assert out["gates"]["plan_ready"] == "pass"
    assert out["gates"]["spec_ready"] == "fail"
    step0 = out["next_steps"][0]
    assert ("draft --module %s" % M) in step0 or step0.endswith("--draft"), out["next_steps"]


def test_coverage_reuse_accepts_base_source(module):
    """B2：inventory 链内卡在 4-case 来源写基座时，覆盖=复用不算红。"""
    req = REQS[0].replace("| 基座 | in |", "| 复用 | in |")
    write_reqs([req, REQS[1]])
    write_cases(CASES)
    flow.check(M)
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    cov = [i for i in check["items"] if i.get("rule") == "coverage" and "覆盖=复用" in str(i.get("detail"))]
    assert cov == [], check["items"]


def test_cli_data_stage_draft_skips_existing_and_continues(module, capsys):
    """D1：批 --stage --draft 跳过已有 scenario，继续补齐缺稿。"""
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    assert not paths.case_scenario(M, KB, CHI_POS).is_file()
    rc = cli.main(["data", "--module", M, "--stage", KB, "--draft"])
    assert rc == 0, capsys.readouterr()
    assert paths.case_scenario(M, KB, CHI_POS).is_file()


def test_draft_missing_settlement_warns_and_writes_placeholder(module, monkeypatch):
    """B3/C1：缺 settlement 样板的出稿写占位并回报错误，不中断（不抛 DataError）。"""
    flow.check(M)
    ctx = gates.Ctx(M)
    c = ctx.cases_by_id[BASELINE_DRAW]
    monkeypatch.setattr(data_mod, "uses_settlement", lambda typ: True)

    def fake_settle_call(hook, *args, **kwargs):
        if hook == "settlement_problems":
            return ["期望结算胡法表无数据行（须至少一行胡法，勿只留表头）"]
        return kwargs.get("default")

    monkeypatch.setattr(data_mod, "_settle_call", fake_settle_call)
    msgs = data_mod.draft(M, ctx.base, c, ctx.cases_by_id, None, ctx.players)
    assert any("无胡法数据行" in m for m in msgs), msgs
    assert paths.case_settlement(M, KB, BASELINE_DRAW).is_file()
    assert paths.case_scenario(M, KB, BASELINE_DRAW).is_file()


def test_cli_limits_kb_case_returns_skipped_zero(module, tmp_path, capsys):
    """C2：知识库来源用例 limits 返回 skipped 且退出码 0。"""
    flow.check(M)
    results = tmp_path / "results.json"
    results.write_text("{}", encoding="utf-8")
    rc = cli.main(["limits", "--module", M, "--case", BASELINE_DRAW, "--results", str(results)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "skipped" in out and "知识库来源" in out


def test_ignored_so_files_only_lists_other_games(tmp_path, monkeypatch):
    """D2：out/so 下非本 game_id 的 SO 进 ignored_so 列表，不参与选择。"""
    from core.pipeline import so_prep

    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    d = so_prep.out_so_dir(M, "mahjong_server")
    d.mkdir(parents=True)
    (d / "lib42355-debug-Logic.3.7.0.3.so").write_text("mine")
    (d / "lib42332-debug-Logic.3.7.0.3.so").write_text("other")
    ignored = so_prep.ignored_so_files(M, "42355", logic_dir="mahjong_server")
    assert any(p.endswith("lib42332-debug-Logic.3.7.0.3.so") for p in ignored), ignored
    assert not any("42355" in p for p in ignored), ignored


def test_needs_module_rewrite_uses_live_draft_module_rules_result(monkeypatch):
    """B4：可读文件+模块规则时按 draft_module_rules 实测决定是否须改 new，不再按名/编号一刀切。"""
    from features.shared import scaffold_rules as sr

    deltas = [
        {"id": "kong_draw_tail", "change": "kong.draw.from=tail（墙尾补张）", "basis": "assets"},
        {"id": "self_turn_no_cancel", "change": "self_turn.cancel=false", "basis": "assets"},
    ]
    card = {"base": "10001", "case_id": "NJ-FAN-X", "feature": "fan", "kb_path": "x", "summary": "补牌"}
    monkeypatch.setattr(sr, "_module_rules_notes", lambda card, module: [])
    assert sr.needs_module_rewrite(card, deltas, module="42355") is None
    monkeypatch.setattr(sr, "_module_rules_notes", lambda card, module: ["自己回合不给过（self_turn.cancel=false）"])
    hit = sr.needs_module_rewrite(card, deltas, module="42355")
    assert hit and hit["change"] == "self_turn.cancel=false"
