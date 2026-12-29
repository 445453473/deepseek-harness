# -*- coding: utf-8 -*-
"""复测第 1 轮管线问题：阶梯完整性 / 多杠组合召回 / 认领窗与张数预检 / 吃后打牌被拒 / point 口径 /
明杠别名 / choose=胡 抢杠 / 测试取值叠键硬闸 / 限制切分 / 单行摘要 / 按用例 promote / run 快照合并。"""
from __future__ import annotations

import pytest

from core import artifacts, fan_composition, paths
from core.pipeline import docs, gates, ladder_list, state as state_mod
from execution.backend import ExecutionResult
from features.operation import codec, hooks as op_hooks, reach
from features.shared import kb_ctx
from tests import test_pipeline_flow as pf
from tests.test_pipeline_flow import module  # noqa: F401


# ── 阶梯完整性 ──────────────────────────────────────────────────────────

def test_ladder_cover_fails_on_enabled_stage_without_destination(module):
    artifacts.write_yaml(paths.sources(pf.M, "ladder.yaml"), ladder_list.build_ladder())
    ctx = gates.Ctx(pf.M)
    bad = [i for i in gates.ladder_cover_items(ctx) if i["status"] == "fail"]
    assert bad and all(i["rule"] == "ladder_cover" for i in bad)
    pf.sync_ladder()
    assert not [i for i in gates.ladder_cover_items(gates.Ctx(pf.M)) if i["status"] == "fail"]


# ── 多杠组合召回（组合抄自复测模块需求行） ───────────────────────────────

@pytest.mark.parametrize("comp", [
    "shape=3n2; meld>=2; src=self; kong_win=yes; kong_total=2",
    "meld>=2; kong_total>=2",
    "shape=3n2; meld>=3; src=self; kong_win=yes; kong_total>=3",
])
def test_multi_kong_compositions_get_carded_suggestion(comp):
    v = fan_composition.vocab()
    raw, probs = fan_composition.parse(comp, v)
    assert not probs
    rows, _ = fan_composition.all_rows(v)
    out = fan_composition.suggest(raw, fan_composition.family_of(raw, v), "", "", rows,
                                  own_base="10001", no_cai=True, v=v)
    assert out["suggestion"] in ("exact", "new"), out
    if out["suggestion"] == "exact":
        assert out["kb_ref"], out
    else:
        assert out["kb_ref"] == ""
    assert any(c["cards"] for c in out["candidates"])


# ── 认领窗 / 张数预检 ────────────────────────────────────────────────────

def _op_card(steps: str, hands: dict[str, str]) -> str:
    return "\n".join([
        "# T-1 x", "", "## 语义定义", "", "| 项 | 值 |", "| --- | --- |", "| 用例ID | T-1 |", "| 模式 | none |", "",
        "## 4 人", "", "### 初始手牌", "", "```text",
        *["%s：%s" % (s, h) for s, h in hands.items()], "```", "", "### Action步骤", "", "```text", steps, "```", ""])


HANDS = {"A": "1万 2万 3万 4万 5万 6万 7万 8万 9万 1筒 2筒 3筒 5条",
         "B": "1条 2条 8条 9条 1筒 3筒 5筒 7筒 9筒 东 南 西 北",
         "C": "5条 5条 9条 2筒 4筒 6筒 8筒 东 南 西 北 中 发",
         "D": "3条 7条 9条 2万 4万 6万 8万 北 中 发 白板 白板 1万"}


def _ctx():
    return kb_ctx.build_kb_ctx("10001", "operation")


def test_unexpected_claim_window_flagged_unless_declared():
    ctx = _ctx()
    missing = _op_card("1 A: play=5条\n2 B: take=9万; play=9万\n3 C: action=退出", HANDS)
    p = codec.parse_case_data(missing, ctx.catalog, ctx.seats)
    assert any("C 可碰" in x for x in reach.unexpected_claims(p, ctx.catalog))
    declared = _op_card("1 A: play=5条\n2 C: power=[碰,过]; peng=[5条]; choose=过\n3 C: action=退出", HANDS)
    p = codec.parse_case_data(declared, ctx.catalog, ctx.seats)
    assert not reach.unexpected_claims(p, ctx.catalog)
    blocked = _op_card("1 A: play=5条\n2 C: power=[]; peng=[]\n3 C: action=退出", HANDS)
    assert not reach.unexpected_claims(codec.parse_case_data(blocked, ctx.catalog, ctx.seats), ctx.catalog)


def test_wall_problems_counts_hands_and_draws():
    ctx = _ctx()
    game = _game()
    hands = {**HANDS, "D": HANDS["D"].replace("1万", "5条")}
    text = _op_card("1 A: take=5条; play=5条\n2 C: power=[碰,过]; peng=[5条]; choose=过\n3 C: action=退出", hands)
    p = codec.parse_case_data(text, ctx.catalog, ctx.seats)
    assert codec.wall_problems(p, game) and "5条×5" in codec.wall_problems(p, game)[0]


def test_failure_hint_decodes_last_power_round():
    caps = {"power": {"log": {"pattern": r"seat=(?P<seat>\d+),power=(?P<power>\d+)",
                              "bits": {2: "过", 4: "出牌", 16: "碰"}}}}
    log = "seat=0,power=4\nseat=1,power=4\nseat=0,power=4\nseat=3,power=18\n"
    assert op_hooks.failure_hint(log, caps) == "末轮权限 A=[出牌](4) D=[过,碰](18)"
    assert op_hooks.failure_hint(log, {}) == ""


def test_judge_failure_summary_single_line_with_hint():
    from core.pipeline import run as run_mod
    raw = {"last_step": 7, "actions_issued": 8, "total_actions": 9, "error": "no settlement"}
    verdict, text = run_mod.judge("window", {}, ExecutionResult("A", "rejected", raw=raw), lambda _t: "末轮权限 D=[碰]")
    assert verdict == "fail" and "\n" not in text
    assert "停在步 7" in text and "已发动作 8/9" in text and "末轮权限 D=[碰]" in text
    assert "\n" not in run_mod._compact([{"kind": "power", "expected": [1], "actual": [2]}])


# ── 吃后自回合打牌被拒 / 明杠别名 / choose=胡 抢杠 ───────────────────────

def test_bare_play_fail_after_claim_stays_on_play_row():
    from features.operation import cardgen
    ctx = _ctx()
    text = _op_card("1 A: play=3筒\n2 B: power=[吃,过]; chi=[1-2-3筒]; choose=吃:1-2-3筒\n"
                    "3 B: action=吃; meld=1-2-3筒; result=ok\n4 B: play=3筒; result=fail\n5 B: action=退出",
                    {**HANDS, "A": "1万 2万 3万 4万 5万 6万 7万 8万 9万 3筒 4筒 5筒 5条",
                     "B": "1条 2条 4条 6条 8条 1筒 2筒 3筒 7筒 9筒 东 南 西"})
    p = codec.parse_case_data(text, ctx.catalog, ctx.seats)
    results, _ = cardgen._attach_check_fields(p)
    assert results.get((4, "B")) == "fail" and (2, "B") not in results
    windows = {(2, "B"): 1, (4, "B"): 3}
    exp = codec.build_expect(p, _game(), windows)
    fails = [(a["step"], i) for a in exp["actions"] for i in a["action_items"] if i["result"] == "fail"]
    assert [s for s, _ in fails] == [3] and fails[0][1]["power"] == [codec.PLAY]


def _game():
    catalog = _ctx().catalog
    return codec.GameCtx(
        game_id="TEST", players=4, variant="test", wall_size=84, hand_size=13,
        pool=sorted({t.value for t in catalog.tiles}), copies=4, rule={},
        wildcard_type="none", wildcard_tile="", wildcard_tile_value=None,
        wildcard_flip_index=82, format_commit="test", format_sha256={}, catalog=catalog)


def test_ming_kong_alias():
    from features.fan import codec as fan_codec
    from features.shared import steps
    assert set(steps.MING_KONG) == {"明杠", "直杠"}
    cat = _ctx().catalog
    assert fan_codec._parse_meld_token("直杠 东×4", cat)["type"] == "ming_gang"
    assert fan_codec._parse_meld_token("明杠 东×4", cat)["type"] == "ming_gang"


def test_robbed_kong_by_choose_hu_needs_no_draw():
    ctx = _ctx()
    text = _op_card("1 A: take=东; play=东\n2 B: action=杠; kong=补杠; meld=东×4\n"
                    "3 C: power=[胡,过]; hu=[东]; choose=胡:东\n4 C: action=退出", HANDS)
    p = codec.parse_case_data(text, ctx.catalog, ctx.seats)
    assert codec._kongs_needing_draw(p) == []


# ── point 口径 / 番型分 — ──────────────────────────────────────────────────

def test_point_modes():
    from features.fan import settlement
    assert not settlement.point_problems(32, [3, 2], "pow2_fan")
    assert settlement.point_problems(5, [3, 2], "pow2_fan")
    assert not settlement.point_problems(5, [3, 2], "sum_fan")
    assert not settlement.point_problems(6, [3, 2], "product")
    assert not settlement.point_problems(7, [], "pow2_fan"), "番型分 — 不校验"
    assert not settlement.point_problems(7, [3], None)


def test_rewrite_expected_points_pow2():
    from features.fan import scenario_settle
    card = ("## 期望结算\n\n| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| 自摸 | 0 | — | [1000, 1100] | [1, 2] | 2 | 0:6,1:-2,2:-2,3:-2 | 平胡自摸 |\n")
    out = scenario_settle.rewrite_expected_points(card, "pow2_fan")
    assert "| 8 |" in out and "0:24,1:-8,2:-8,3:-8" in out


def test_suite_method_uses_stage_name_not_suite():
    from core.pipeline import data as data_mod
    from features.fan import hooks as fan_hooks
    assert fan_hooks.suite_method(data_mod._suite_name("FAN-NJ-PINGHU")) == "自摸"
    assert fan_hooks.suite_method(data_mod._suite_name("FAN-NJ-GANGSHANGPAO")) == ""
    assert fan_hooks.suite_method(data_mod._suite_name("FAN-NJ-QIANGGANG")) == "抢杠"


def test_fan_point_check_reads_capability():
    from features.fan import hooks as fan_hooks
    card = ("## 期望结算\n\n| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| 自摸 | 0 | — | [1] | [3] | 3 | 0:9,1:-3,2:-3,3:-3 | x |\n")
    gd = {"capabilities": {"settlement": {"point": "pow2_fan"}}}
    assert fan_hooks.point_problems(card, gd)
    assert not fan_hooks.point_problems(card.replace("| [3] | 3 |", "| [3] | 8 |"), gd)
    assert not fan_hooks.point_problems(card.replace("| [3] | 3 |", "| — | 3 |"), gd)
    assert not fan_hooks.point_problems(card, {})


def test_fan_assertion_skips_undeclared_fan_points():
    from features.fan import assertions
    hu = {"seat": 0, "point": 8, "fanIds": [1], "code": "zi_mo", "fromSeat": -1}
    exp = {"settlement": {"success": True, "huResults": [{**hu, "fanPoints": []}],
                          "winResults": [{"seat": 0, "score": 3}, {"seat": 1, "score": -3}]}}
    got = {"success": True, "huResults": [{**hu, "fanPoints": [3]}],
           "winResults": [{"seat": 0, "score": 3}, {"seat": 1, "score": -3}]}
    out = assertions.compare_settlement_full(exp, got)
    assert not [d for d in out["diffs"] if d["kind"].startswith("fan_points")]


def test_fan_settlement_profiles_ignore_settlement_table():
    from features.fan import assertions
    exp = {"settlement": {
        "success": True, "end_type": 1,
        "hu_results": [{"seat": 0, "fan_ids": [10, 20], "point": 1}],
        "win_results": [{"seat": 0, "score": 8}, {"seat": 1, "score": -8}],
    }}
    got = {"success": True, "endType": 1,
           "huResults": [{"seat": 0, "fanIds": [99], "point": 99}],
           "winResults": [{"seat": 0, "score": 1}, {"seat": 1, "score": 2}]}
    assert assertions.compare_settlement_reach(exp, got)["status"] == "pass"
    assert assertions.compare_settlement_full(exp, got)["status"] == "pass"
    assert assertions.compare("settlement_reach", exp, got)["status"] == "pass"
    no_hu = {**got, "huResults": [], "endType": 0}
    assert assertions.compare_settlement_reach(exp, no_hu)["status"] == "fail"
    assert assertions.compare_settlement_full(exp, no_hu)["status"] == "fail"


# ── 测试取值叠键硬闸 / 限制切分 / 报告单行 ─────────────────────────────────

def test_limits_split_keeps_brackets_and_backticks():
    assert docs.split_top("a；`power=[]; hu=[]`；b") == ["a", "`power=[]; hu=[]`", "b"]
    assert docs.split_top("无窗（power=[]; hu=[]）; c") == ["无窗（power=[]; hu=[]）", " c"]


def test_report_summary_one_line():
    assert state_mod.one_line("[\n  {\"a\": 1}\n]") == "[ {\"a\": 1} ]"
    assert state_mod.one_line("") == "—"
    assert state_mod.one_line("x|y") == "x/y"


def test_config_override_info_when_module_test_value_undeclared_on_card(module):
    """模块测试取值叠键且卡内未再声明 → config_override info（类型级 home=2-common）。"""
    from core.pipeline import data as data_mod
    artifacts.write_text(paths.common_md(pf.M, "config"), pf.COMMON["config"].replace(
        "| CFG-mode | mode | 财神模式 | 无财神 | 无财神 | — | 操作 | hld_config §1 |",
        "| CFG-k | k | 开关 | true / false | false | true | 操作 | hld_config §1 |"))
    case = {"case_id": "C1", "stage_id": "KB-OP", "source": "base"}
    path = paths.case_scenario(pf.M, "KB-OP", "C1")
    artifacts.write_text(path, "# C1\n\n## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n| 用例ID | C1 |\n")
    assert data_mod.config_overrides(pf.M, case) == ["k=1（默认 0）"]
    items = gates.config_override_items(gates.Ctx(pf.M), "KB-OP", [case])
    assert len(items) == 1 and items[0]["status"] == "info" and items[0]["rule"] == "config_override"
    assert "2-common" in items[0]["detail"] and "C1" in items[0]["detail"]
    assert data_mod.config_overrides(pf.M, {**case, "source": "derived"}) == []


def test_config_override_passes_when_kb_card_declares_like_guo_hu_lock(module):
    """GUO-HU-LOCK 式：卡内「配置变更」已声明叠键 → 无 config_override 项。"""
    from core.pipeline import data as data_mod
    artifacts.write_text(paths.common_md(pf.M, "config"), pf.COMMON["config"].replace(
        "| CFG-mode | mode | 财神模式 | 无财神 | 无财神 | — | 操作 | hld_config §1 |",
        "| CFG-k | k | 开关 | true / false | false | true | 操作 | hld_config §1 |"))
    case = {"case_id": "YN-OP-GUO-HU-LOCK", "stage_id": "KB-OP", "source": "base"}
    path = paths.case_scenario(pf.M, "KB-OP", "YN-OP-GUO-HU-LOCK")
    artifacts.write_text(path, (
        "# YN-OP-GUO-HU-LOCK\n\n## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n| 用例ID | YN-OP-GUO-HU-LOCK |\n\n"
        "## 配置变更\n\n"
        "| 配置项 | 默认值 | 选用值 | 变更原因 | 影响 | 验证点 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| k | 0 | 1 | 本卡验过胡锁，须开启过手胡 | 同巡第二次同张无胡窗 | step4 power 不含胡 |\n"))
    assert data_mod.config_overrides(pf.M, case) == []
    assert gates.config_override_items(gates.Ctx(pf.M), "KB-OP", [case]) == []


# ── run 快照合并 / 按用例 promote ─────────────────────────────────────────

def test_snapshot_merges_partial_rerun(module):
    from core.pipeline import run as run_mod
    row = lambda cid, res: {"case_id": cid, "players": 4, "result": res, "fixture_sha256": cid}  # noqa: E731
    run_mod.snapshot(pf.M, "OP-NJ-CHI", [row("A", "pass"), row("B", "fail")], [{"case_id": "A"}, {"case_id": "B"}])
    run_mod.snapshot(pf.M, "OP-NJ-CHI", [row("B", "pass")], [{"case_id": "B"}])
    snap = paths.stage_snapshot(pf.M, "OP-NJ-CHI")
    got = {r["case_id"]: r["result"] for r in artifacts.read_json(snap / "run-result.json")["results"]}
    assert got == {"A": "pass", "B": "pass"}
    assert [f["case_id"] for f in artifacts.read_json(snap / "fixtures.json")["fixtures"]] == ["A", "B"]


def test_promote_plan_lists_passed_case_of_unfinished_stage(module):
    from core.pipeline import flow
    pf.use_derived_chi()
    doc = state_mod.load(pf.M)
    doc.setdefault("cases", {})["OP-NJ-CHI-BND-01"] = {"stage_id": "OP-NJ-CHI", "exec": "passed"}
    doc.setdefault("stages", {})["OP-NJ-CHI"] = {"exec": "failed"}
    state_mod.save(pf.M, doc)
    items = {i["case_id"]: i for i in flow.promote_plan(pf.M)["items"]}
    assert "OP-NJ-CHI-BND-01" in items and "未全过" in items["OP-NJ-CHI-BND-01"]["stage_pending"]
