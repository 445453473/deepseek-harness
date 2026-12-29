# -*- coding: utf-8 -*-
"""operation 编码：DSL 解析、窗口编码与全量 KB 自洽性。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core import artifacts
from features.operation import codec

REPO = Path(__file__).resolve().parents[4]


def _catalog() -> codec.TileCatalog:
    suits = {"wan": 1, "tiao": 2, "tong": 3, "feng": 4, "jian": 5}
    names = {
        "wan": "万", "tiao": "条", "tong": "筒",
    }
    feng = ["东", "南", "西", "北"]
    jian = ["中", "发", "白"]
    tiles = []
    for suit, code in suits.items():
        if suit in names:
            for num in range(1, 10):
                cn = "%d%s" % (num, names[suit])
                tiles.append({"id": cn, "cn": cn, "suit": suit, "num": num,
                              "value": code * 16 + num})
        elif suit == "feng":
            for num, name in enumerate(feng, start=1):
                tiles.append({"id": name, "cn": name, "suit": suit, "num": num,
                              "value": code * 16 + num})
        elif suit == "jian":
            for num, name in enumerate(jian, start=1):
                tiles.append({"id": name, "cn": "白板" if name == "白" else name, "suit": suit,
                              "num": num, "value": code * 16 + num})
    return codec.TileCatalog({"tiles": tiles, "copies_per_tile": 4})


def _ctx(catalog: codec.TileCatalog) -> codec.GameCtx:
    return codec.GameCtx(
        game_id="TEST", players=4, variant="test", wall_size=84, hand_size=13,
        pool=sorted({t.value for t in catalog.tiles}), copies=4, rule={},
        wildcard_type="none", wildcard_tile="", wildcard_tile_value=None,
        wildcard_flip_index=82, format_commit="test", format_sha256={},
        catalog=catalog,
    )


def _case_text(negative: bool = False) -> str:
    steps = (
        "1 A: take=6万; play=3条\n"
        "2 B: power=[]; choose=吃:1-2-3条\n"
        "3 B: action=吃; result=fail"
        if negative else
        "1 A: take=6万; play=3条\n"
        "2 B: power=[吃,过]; chi=[1-2-3条]; choose=吃:1-2-3条\n"
        "2 C: power=[]; choose=none\n"
        "2 D: power=[]; choose=none\n"
        "3 B: action=吃; result=ok; meld=1-2-3条; play=6条"
    )
    return "\n".join([
        "# T-CHI-001 上家弃牌可吃",
        "",
        "## 语义定义",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| 用例ID | T-CHI-001 |",
        "| 动作 | chi |",
        "| 模式 | none |",
        "| 边界 | %s |" % ("negative" if negative else "positive"),
        "",
        "## 4 人",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| 用例维度 | 吃操作-单吃选择 |",
        "",
        "### 初始手牌",
        "",
        "```text",
        "A：3条 1万 1条 1万 2万 2万 2条 3万 3万 4条 4条 4万 5条",
        "B：1条 2条 1筒 1筒 2筒 2筒 3筒 3筒 4筒 4筒 6条 6条 5筒",
        "C：9万 1筒 1筒 2万 2筒 2筒 3万 3筒 3筒 4万 4万 4筒 4筒",
        "D：1万 1条 1条 2万 2条 2条 3万 4条 4条 4万 5条 5条 5万",
        "```",
        "",
        "### Action步骤",
        "",
        "```text",
        steps,
        "4 C: action=退出",
        "```",
    ])


def test_dsl_roundtrip():
    catalog = _catalog()
    assert catalog.value("1万") == 17
    assert catalog.value("2万") == 18
    assert catalog.value("3条") == 35
    lines = codec.parse_action_lines("1 A: take=6万; play=3条\n2 B: power=[吃,过]; choose=吃:1-2-3条")
    assert len(lines) == 2
    assert lines[1].list("power") == ["吃", "过"]


def test_chi_values_and_power_mapping():
    catalog = _catalog()
    ctx = type("Ctx", (), {"catalog": catalog})()
    assert codec._chi_values("1-2-3条", ctx) == [33, 34, 35]
    assert codec._chi_values("1条-2条-3条", ctx) == [33, 34, 35]


def test_positive_case_encodes_window():
    catalog = _catalog()
    ctx = _ctx(catalog)
    parsed = codec.parse_case_data(_case_text(), catalog)
    scenario, expect = codec.encode_case("T-CHI-001", "上家弃牌可吃", "chi", "none",
                                          "正确用例", parsed, ctx, base="10001")
    assert scenario["id"] == "T-CHI-001"
    assert len(scenario["initial_data"]["wall"]) == 84
    assert scenario["initial_data"]["banker_seat"] == 0
    assert scenario["source"]["format_commit"] == "test"
    assert expect["actions"][0]["step"] == 1
    item = expect["actions"][0]["action_items"][0]
    assert item["seat"] == 1
    assert item["power"] == [2, 6]
    assert item["2"] == [[33, 34, 35]]
    assert item["card_values"] == [33, 34, 35]
    assert item["result"] == "ok"


def test_empty_peng_marks_absent_on_window_profile():
    """权限里不写碰、又写 peng=[]：有权限窗档也要标 absent，漏碰不广播该座位时不算缺席。"""
    catalog = _catalog()
    ctx = _ctx(catalog)
    text = _case_text().replace(
        "2 B: power=[吃,过]; chi=[1-2-3条]; choose=吃:1-2-3条\n"
        "2 C: power=[]; choose=none\n"
        "2 D: power=[]; choose=none\n"
        "3 B: action=吃; result=ok; meld=1-2-3条; play=6条",
        "2 B: power=[过]; peng=[]; chi=[]; choose=过\n"
        "3 B: action=退出",
    )
    parsed = codec.parse_case_data(text, catalog)
    _, expect = codec.encode_case("T-PENG-001", "漏碰后无碰按钮", "peng", "none",
                                  "边界用例", parsed, ctx, base="10001",
                                  assertion_profile="window")
    item = next(it for step in expect["actions"] for it in step["action_items"] if it["seat"] == 1)
    assert codec.PUNG in item["absent"]
    assert codec.CHOW in item["absent"]
    assert codec.PUNG not in item["power"]


def test_negative_case_encodes_fail_attempt():
    catalog = _catalog()
    ctx = _ctx(catalog)
    parsed = codec.parse_case_data(_case_text(negative=True), catalog)
    _, expect = codec.encode_case("T-CHI-002", "对家弃牌不可吃", "chi", "none",
                                  "错误用例", parsed, ctx, base="10001")
    item = expect["actions"][0]["action_items"][0]
    assert item["power"] == []
    assert item["result"] == "fail"
    assert item["card_values"] == [33, 34, 35]


def _play_negative_case_text() -> str:
    return "\n".join([
        "# T-PLAY-001 飘财限制下只能打本次摸入牌",
        "",
        "## 语义定义",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| 用例ID | T-PLAY-001 |",
        "| 动作 | chi |",
        "| 模式 | none |",
        "| 边界 | negative |",
        "",
        "## 4 人",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| 用例维度 | 飘财-唯一可打 |",
        "",
        "### 初始手牌",
        "",
        "```text",
        "A：1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 4条",
        "B：1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 4条",
        "C：4条 1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条",
        "D：1万 2万 3万 4万 6万 7万 8万 9万 1条 2条 3条 4条 5条",
        "```",
        "",
        "### Action步骤",
        "",
        "```text",
        "1 A: take=白板; play=白板",
        "2 B: take=5万; play=5万",
        "3 C: take=9筒; power=[]; choose=打:4条; result=fail",
        "4 D: action=退出",
        "```",
    ])


def test_negative_play_attempt_encodes_reject():
    """负例伪造打出手牌：scenario 必须下发该打牌请求，expect 带上被拒的牌值。"""
    catalog = _catalog()
    ctx = _ctx(catalog)
    parsed = codec.parse_case_data(_play_negative_case_text(), catalog)
    scenario, expect = codec.encode_case("T-PLAY-001", "飘财限制下打手牌被拒绝", "chi", "none",
                                         "错误用例", parsed, ctx, base="10001")
    submitted = [item for action in scenario["actions"] for item in action["action_items"]]
    assert {"action_type": 1, "seat": 2, "card_values": [36], "flag": 0} in submitted
    assert submitted[-1]["action_type"] == 100
    item = expect["actions"][0]["action_items"][0]
    assert item["seat"] == 2
    assert item["power"] == []
    assert item["card_values"] == [36]
    assert item["result"] == "fail"


def _play_only_negative_case_text() -> str:
    """失败动作只写在 play=...;result=fail 的步骤里，没有 choose 窗口行。"""
    return _play_negative_case_text().replace(
        "3 C: take=9筒; power=[]; choose=打:4条; result=fail\n4 D: action=退出",
        "3 C: take=9筒; power=[]\n4 C: play=4条; result=fail\n5 D: action=退出",
    ).replace(
        "3 C: take=9筒; power=[]; choose=打:4条; result=fail",
        "3 C: take=9筒; power=[]\n4 C: play=4条; result=fail",
    )


def test_negative_play_only_step_still_encodes_action_and_exit():
    catalog = _catalog()
    ctx = _ctx(catalog)
    parsed = codec.parse_case_data(_play_only_negative_case_text(), catalog)
    scenario, expect = codec.encode_case("T-PLAY-002", "失败步骤单独编码", "chi", "none",
                                         "错误用例", parsed, ctx, base="10001")
    submitted = [item for action in scenario["actions"] for item in action["action_items"]]
    assert {"action_type": 1, "seat": 2, "card_values": [36], "flag": 0} in submitted
    assert submitted[-1]["action_type"] == 100
    item = next(i for action in expect["actions"] for i in action["action_items"]
                if i["result"] == "fail")
    assert item["card_values"] == [36]
    assert item["result"] == "fail"
