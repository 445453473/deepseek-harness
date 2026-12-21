# -*- coding: utf-8 -*-
"""42355 第 3 轮执行暴露问题的回归：杠后补牌被退出抢先 / fixtures 自动 check / fix_attempt 口径 /
报告归因 / fan 出稿分段与起手杠 / 阶梯「同上」/ autogp 平台提示 / 补牌声明表述 / 多阶 waived。"""
from __future__ import annotations

import re
from types import SimpleNamespace

import tests.test_codec as tc
from core import artifacts, paths
from core.pipeline import flow, gates, ladder_list
from core.pipeline import state as state_mod
from features.operation import codec, hooks
from tests.test_pipeline_flow import CASES, M, REQS, write_cases, write_reqs
from tests.test_pipeline_flow import module  # noqa: F401  (fixture)

KB10001 = paths.KB_ROOT / "10001"
KB42320 = paths.KB_ROOT / "42320"


# ── A. 杠 → 补牌行无 play → 退出 ─────────────────────────────────────────

def _kong_draw_then_exit() -> str:
    return artifacts.read_text(KB10001 / "operation" / "data" / "NJ-GANG-007.md").replace(
        "3 B: take=8万; play=9万", "3 B: take=8万")


def test_kong_draw_without_play_then_exit_reported_at_data_check():
    ok = codec.parse_case_data(artifacts.read_text(KB10001 / "operation" / "data" / "NJ-GANG-007.md"), tc._catalog())
    assert codec.kong_exit_problems(ok) == []
    bad = codec.parse_case_data(_kong_draw_then_exit(), tc._catalog())
    probs = codec.kong_exit_problems(bad)
    assert len(probs) == 1 and probs[0].startswith("步3 B ") and "play=" in probs[0]
    out = hooks.start_problems(_kong_draw_then_exit(), {"用例ID": "X-01"}, tc._ctx(tc._catalog()))
    assert out and out[0].startswith("X-01 步3 B 杠后补牌行无 play")


def test_kong_draw_window_choice_before_exit_is_accepted():
    text = _kong_draw_then_exit().replace("3 B: take=8万", "3 B: take=8万; power=[出牌,杠]; gang=[1筒]; choose=过")
    assert codec.kong_exit_problems(codec.parse_case_data(text, tc._catalog())) == []


# ── B. fixtures 先自动 check ───────────────────────────────────────────────

def test_fixtures_cli_auto_checks_unless_no_check(monkeypatch, capsys):
    import cli
    calls: list[str] = []
    monkeypatch.setattr(cli.flow, "check", lambda m: calls.append("check") or {"stages": {"S": {"design": "specified", "fixture_ready": "pass", "data_ready": "pass"}}})
    monkeypatch.setattr(cli.flow, "fixtures", lambda m, s: calls.append("fixtures") or {})
    assert cli.main(["fixtures", "--module", "x", "--stage", "S"]) == 0
    assert calls == ["check", "fixtures"] and "check: S design=specified" in capsys.readouterr().out
    calls.clear()
    assert cli.main(["fixtures", "--module", "x", "--stage", "S", "--no-check"]) == 0
    assert calls == ["fixtures"]


# ── C. fix_attempt 与 diagnosis counts_fix_attempt 同口径 ──────────────────

ROW = {"case_id": "C-01", "players": 4, "so": "f.so", "formal_so": True, "live_run": True, "stage_id": "S"}


def _apply(result: str) -> dict:
    return state_mod.apply_run_result(M, "S", ["C-01"], [{**ROW, "result": result}], [4])["stages"]["S"]


def test_counted_fix_rerun_that_passes_is_recorded(module):
    assert _apply("fail")["fix_attempt"] == 0, "首次失败记 0"
    state_mod.apply_diagnosis(M, "S", [{"case_id": "C-01", "class": "case_defect", "evidence": "e", "action": "改卡"}])
    row = _apply("pass")
    assert row["exec"] == "passed" and row["fix_attempt"] == 1, "计次分类修复后复跑通过 → +1 并保留"
    assert _apply("fail")["fix_attempt"] == 0, "通过后再失败重新起算"


def test_uncounted_fix_rerun_that_passes_does_not_count(module):
    _apply("fail")
    state_mod.apply_diagnosis(M, "S", [{"case_id": "C-01", "class": "server_defect", "defect_id": "SD-1",
                                        "evidence": "e", "action": "等服务端"}])
    assert _apply("pass")["fix_attempt"] == 0


# ── D. report.md 归因 ─────────────────────────────────────────────────────

def test_report_rows_carry_diagnosis_attribution_and_summary(module):
    rows = [{**ROW, "case_id": "C-01", "result": "fail"}, {**ROW, "case_id": "C-02", "result": "fail"},
            {**ROW, "case_id": "C-03", "result": "pass"}]
    state_mod.apply_run_result(M, "S", ["C-01", "C-02", "C-03"], rows, [4])
    state_mod.apply_diagnosis(M, "S", [{"case_id": "C-01", "class": "server_defect", "defect_id": "SD-1",
                                        "evidence": "e", "action": "a"}])
    text = state_mod.render_report(M, {"S": "OP"})
    assert "| 归因 |" in text
    assert re.search(r"\| C-01 \| — \| 4 \| 未通过 \| server_defect / SD-1 \|", text)
    assert re.search(r"\| C-02 \| — \| 4 \| 未通过 \| 未归因 \|", text)
    assert re.search(r"\| C-03 \| — \| 4 \| 通过 \| — \|", text)
    assert "- 未通过归因：server_defect=1，未归因=1" in text
    assert "### S（未通过，修复 0 次）" in text


def test_report_roster_counts_unrun(module):
    rows = [{**ROW, "case_id": "C-01", "result": "pass"}]
    state_mod.apply_run_result(M, "S", ["C-01"], rows, [4])
    text = state_mod.render_report(
        M, {"S": "OP"}, names={"C-01": "甲", "C-02": "乙"},
        roster=[{"case_id": "C-01", "stage_id": "S", "players": 4},
                {"case_id": "C-02", "stage_id": "S", "players": 4}])
    assert "- 覆盖：合计=2，通过=1，未通过=0，阻断=0，未跑=1" in text
    assert "| C-02 | 乙 | 4 | 未跑 | — |" in text
    assert "未归因" not in text


# ── E. fan 出稿：只提示不改稿（多胡法裁段 / 起手暗杠）───────────────────

def test_draft_keeps_only_enabled_hu_segment():
    """脚本不删段：多胡法卡原样保留，只提示 Agent 裁剪。"""
    from pathlib import Path
    from features.fan import scripted

    src = (Path(__file__).resolve().parent / "fixtures" / "multi_segment_fan_card.md").read_text(encoding="utf-8")
    text, notes = scripted.keep_hu_segments(src, ["self", "rob"])
    assert text == src and len(notes) == 1 and "由 Agent" in notes[0]
    assert "【自摸】" in text.split("### Action步骤", 1)[1]
    assert "【点炮】" in text.split("### Action步骤", 1)[1]


def test_draft_keeps_all_segments_when_ambiguous_with_hint():
    from pathlib import Path
    from features.fan import scripted

    src = (Path(__file__).resolve().parent / "fixtures" / "multi_segment_fan_card.md").read_text(encoding="utf-8")
    text, notes = scripted.keep_hu_segments(src, ["self", "discard"])
    assert text == src and len(notes) == 1 and "由 Agent" in notes[0] and "【自摸】、【点炮】" in notes[0]
    text, notes = scripted.keep_hu_segments(src, ["rob"])
    assert text == src and "匹配 0 段" in notes[0]


def test_draft_module_rules_tips_dealer_kong_without_mutating():
    """draft_module_rules 只提示起手暗杠须显式 take；不改正文（dealer_kong_take 仅作探测）。"""
    from features.fan import scripted
    from tests.kb_env import HAS_42320
    if not HAS_42320:
        import pytest
        pytest.skip("live KB 无基座 42320（base-only 预期）")
    game = SimpleNamespace(
        catalog=tc._catalog(), seats=["A", "B", "C", "D"],
        cap=lambda k: False if k == "self_turn.cancel" else None,
        players=4, wildcard_type="none", wildcard_tile_value=None, rules={},
        rule={}, wildcard_mode_config={},
    )
    src = artifacts.read_text(KB42320 / "fan" / "data" / "GD-FAN-029.md")
    patched = scripted.dealer_kong_take(src, game)
    assert patched != src
    block = patched.split("### Action步骤", 1)[1]
    heads = re.findall(r"^\d+ [A-D]: .*$", block, re.M)
    assert heads[0] == "1 A: take=1万; power=[出牌,杠]; gang=[1万]; choose=杠:1万"
    assert heads[1].startswith("2 A: action=杠; kong=暗杠; meld=1万×4")
    assert scripted.dealer_kong_take(patched, game) == patched, "已有摸牌不重复补"
    text, notes = scripted.draft_module_rules(src, game)
    assert text == src and any("起手暗杠" in n and "不自动补步" in n for n in notes)


# ── F. 阶梯清单「同上」机械展开 ───────────────────────────────────────────

def test_ladder_ditto_expanded_to_previous_row():
    rows = {r["id"]: r for r in ladder_list.parse()}
    for r in rows.values():
        for key, _ in ladder_list.DITTO_COLUMNS:
            assert str(r[key]).strip() != "同上", (r["id"], key)
    assert rows["FAN-NJ-HAO-4"]["forbid"] == rows["FAN-NJ-HAO-2"]["forbid"]
    assert rows["FAN-NJ-XINGLAN-7"]["forbid"] == "对子；副露"
    head = ("| 序 | 阶ID | 大类/小类 | 名称 | 基于阶 | 改什么 | 必须看见 | 不要夹带 | 必需依赖 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
    text = head + "| 1 | OP-NJ-DRAW | main-chain | 甲 | — | 同上 | 看 | 同上 | — |\n"
    row = ladder_list.parse("## 表\n\n" + text)[0]
    assert row["forbid"] == "同上", "首行无上一行可展开 → 原样保留，由 ladder_problems 报"


# ── H. 同座多次补牌表述统一 ───────────────────────────────────────────────

def test_data_schema_multi_kong_draw_wording_is_neutral():
    text = artifacts.read_text(paths.KB_ROOT / "_common" / "operation" / "rules" / "data-schema.md")
    assert "同座选同牌面" not in text and "不改选同面规避" not in text
    assert "已知服务端缺陷" in text and "SD6" not in text and "脚本不拦" in text


# ── I. 一条需求挂多阶 waived：逐阶记状态 ─────────────────────────────────

def test_waived_requirement_waives_every_listed_stage(module):
    # 显式挂多阶再 waived（默认 REQS 基座行阶段列为 —，不能靠 replace 注入）
    waived = (
        "| REQ-OP-MOPAI-01 | 操作 | OP-NJ-DRAW、OP-NJ-PENG | main-chain | — | 摸牌出牌过 | — | — | — | "
        "exact | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 无此能力 | — | waived |"
    )
    write_reqs([waived, REQS[1]])
    write_cases(CASES[1:])
    out = flow.check(M)
    for sid in ("OP-NJ-DRAW", "OP-NJ-PENG"):
        assert out["stages"][sid]["design"] == "waived", sid
    order = artifacts.read_yaml(paths.design_runtime(M, "5-plan", "order.yaml"))
    assert {r["stage_id"] for r in order["order"] if r.get("waived")} >= {"OP-NJ-DRAW", "OP-NJ-PENG"}
    assert gates.Ctx(M).waived("OP-NJ-PENG")
    plan = artifacts.read_json(paths.layer_check(M, "5-plan"))
    assert not any(i["id"] == "OP-NJ-PENG" and i["rule"] == "cases" for i in plan["items"])
