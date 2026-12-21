# -*- coding: utf-8 -*-
"""10001 基座：固定财神、入口番、136 张牌墙、起点阶基准例与抢杠编排。"""
from __future__ import annotations

from collections import Counter

from core import artifacts, kb_catalog, paths
from core.pipeline import data as data_mod
from features.fan import cardgen as fan_gen, codec as fan_codec
from features.operation import cardgen as op_gen
from tests.kb_env import HAS_42320, skip_unless_base

FAN_DIR = paths.base_dir("10001") / "fan" / "data"
# 未挂阶库存卡：规划器暂不编满（settlement 连乘另测）
_ENCODE_SKIP = frozenset({
    "NJ-FAN-DADIAO", "NJ-FAN-QINGQIDUI", "NJ-FAN-QINGYISE", "NJ-FAN-SHIFENG_CHUPAI",
})


def _cards():
    ctx = fan_gen.build_ctx("10001")
    for card in sorted(FAN_DIR.glob("*.md")):
        if card.stem in _ENCODE_SKIP:
            continue
        text = data_mod.load_kb_feature_text("10001", "fan", card.stem)
        yield card, fan_codec.parse_case_data(
            text, ctx.catalog,
            config_defaults=ctx.rules.get("case_config")), ctx


def test_fixed_joker_declared_for_10001():
    cfg = artifacts.read_yaml(paths.base_dir("10001") / "test-config.yaml")
    assert "fixed" in cfg["cai_shen_modes"]
    ctx = op_gen.build_ctx("10001")
    assert ctx.wildcard_type == "fixed"
    assert ctx.wildcard_tile_value == ctx.catalog.value("白板")


def test_fan_rules_follow_knowledge_table():
    rules = fan_gen.build_ctx("10001").rules
    names = {int(k): v for k, v in rules["fan_names"].items()}
    assert names == {
        1000: "平胡", 1001: "对对胡", 1002: "七对", 1005: "清七对",
        1010: "清一色", 1020: "全求人",
        1100: "自摸", 1101: "点炮", 1102: "杠上花", 1103: "抢杠胡", 1104: "杠上炮",
        2022: "十风",
    }
    assert {int(k): v for k, v in rules["fan_mult"].items()} == {
        1000: 1, 1001: 2, 1002: 4, 1005: 5,
        1010: 3, 1020: 2,
        1100: 2, 1101: 1, 1102: 2, 1103: 3, 1104: 1,
        2022: 4,
    }
    assert not {"天和", "地和", "天胡", "地胡"} & set(names.values())


def test_wall_is_136_with_honors():
    ctx = fan_gen.build_ctx("10001")
    assert len(ctx.pool) * ctx.copies == 136
    assert ctx.catalog.value("东") in ctx.pool and ctx.catalog.value("白板") in ctx.pool


def test_start_stage_examples_generated_and_clean():
    lm = kb_catalog.ladder_map(paths.base_dir("10001") / "fan")
    # base-only：挂阶可空；data 卡保留但不挂阶。勿为过测填挂阶。
    staged = [row for row in lm["cases"] if row.get("stage_id")]
    standards = {row["stage_id"]: row for row in lm["cases"] if row.get("standard_example")}
    if staged:
        assert set(standards) >= {"FAN-NJ-PINGHU", "FAN-NJ-DUIDUI", "FAN-NJ-HUN-QIDUI"}
        assert all(not row.get("provenance") or row.get("provenance") in ("—", "-")
                   for row in standards.values())
    else:
        assert standards == {}
    assert {d["stage_id"] for d in lm["disabled"]} == {"FAN-NJ-DADUI"}
    ctx = fan_gen.build_ctx("10001")
    for card in FAN_DIR.glob("*.md"):
        assert not fan_gen.apply_card(card, ctx, check_only=True), card.name


def test_dadiao_settlement_point_matches_fan_product():
    from features.fan import settlement

    row = fan_codec.parse_case_data(
        data_mod.load_kb_feature_text("10001", "fan", "NJ-FAN-DADIAO"),
        fan_gen.build_ctx("10001").catalog,
    ).expected["discard"]
    assert settlement.point_problems(int(row["point"]), [int(x) for x in row["fan_points"]], "product") == []


def test_cards_encode_with_136_wall_and_expected_settlement():
    seen = set()
    for card, fc, ctx in _cards():
        for method in fc.methods:
            scenario, expect = fan_codec.encode_case(fc, method, ctx, case_id=fc.case_id,
                                                     desc=fc.fan_name, base="10001")
            data = scenario["initial_data"]
            tiles = data["wall"] + [c for h in data["player_hands"] for c in h["cards"]]
            assert len(tiles) == 136 and max(Counter(tiles).values()) <= 4, card.name
            hu = expect["settlement"]["hu_results"][0]
            row = fc.expected[method]
            assert hu["fan_ids"] == row["vector"] and hu["point"] == row["point"], card.name
            assert hu["buffs"] == [], "10001 无牢庄"
            seen.add(method)
    assert seen == {"self", "discard", "rob"}


def test_rob_plan_peng_then_bu_gang_then_rob():
    card = FAN_DIR / "NJ-FAN-QIANGGANG.md"
    ctx = fan_gen.build_ctx("10001")
    fc = fan_codec.parse_case_data(data_mod.load_kb_feature_text("10001", "fan", "NJ-FAN-QIANGGANG"), ctx.catalog)
    scenario, expect = fan_codec.encode_case(fc, "rob", ctx, case_id=fc.case_id,
                                             desc=fc.fan_name, base="10001")
    items = [(i["action_type"], i["seat"]) for a in scenario["actions"] for i in a["action_items"]]
    assert (6, 1) in items and (3, 0) in items
    assert items[-2:] == [(4, 0), (5, 1)]
    assert expect["settlement"]["hu_results"][0]["code"] == "qiang_gang"
    text = card.read_text(encoding="utf-8")
    assert "kong=补杠" in text and "choose=胡:6条" in text


def test_chi_window_only_for_next_seat():
    text = (FAN_DIR / "NJ-FAN-QIANGGANG.md").read_text(encoding="utf-8")
    assert "B=[吃" not in text.split("3 C:", 1)[1].split("5 A:", 1)[0]
    if HAS_42320:
        gd = (paths.base_dir("42320") / "fan" / "data" / "GD-FAN-014.md").read_text(encoding="utf-8")
        assert "C=[吃]" not in gd


@skip_unless_base("42320")
def test_42320_keeps_lao_zhuang_buff():
    ctx = fan_gen.build_ctx("42320")
    fc = fan_codec.parse_case_data(
        data_mod.load_kb_feature_text("42320", "fan", "GD-FAN-001"), ctx.catalog,
        config_defaults=ctx.rules.get("case_config"))
    _, expect = fan_codec.encode_case(fc, "self", ctx, case_id=fc.case_id, desc="", base="42320")
    assert expect["settlement"]["hu_results"][0]["buffs"][0]["code"] == "lao_zhuang"
