# -*- coding: utf-8 -*-
"""统一 Action 步骤格式守门：排序/×N/标准状态行/空值不列/权窗扫描。"""
from __future__ import annotations

import pytest

from features.shared import steps
from features.shared.game_ctx import TileCatalog


def _catalog() -> TileCatalog:
    tiles = []
    for num in range(1, 10):
        tiles.append({"id": "%d万" % num, "cn": "一万", "suit": "wan", "num": num, "value": 16 + num})
    for num in range(1, 10):
        tiles.append({"id": "%d条" % num, "cn": "一条", "suit": "tiao", "num": num, "value": 32 + num})
    for num in range(1, 10):
        tiles.append({"id": "%d筒" % num, "cn": "一筒", "suit": "tong", "num": num, "value": 48 + num})
    for num, (tid, cn) in enumerate((("东", "东风"), ("南", "南风"), ("西", "西风"), ("北", "北风")), 1):
        tiles.append({"id": tid, "cn": cn, "suit": "feng", "num": num, "value": 64 + num})
    for num, (tid, cn) in enumerate((("中", "红中"), ("发", "发财"), ("白", "白板")), 1):
        tiles.append({"id": tid, "cn": cn, "suit": "jian", "num": num, "value": 80 + num})
    return TileCatalog({"tiles": tiles, "copies_per_tile": 4})


@pytest.fixture(scope="module")
def catalog() -> TileCatalog:
    return _catalog()


def test_format_hand_order_and_compact(catalog):
    """万→条→筒→字升序；同牌 ×N 精简；字牌短名。"""
    values = [83, 35, 19, 35, 17, 65, 35, 34, 81, 49]
    assert steps.format_hand(values, catalog) == "1万 3万 2条 3条×3 1筒 东 中 白板"
    assert steps.format_hand([], catalog) == ""


def test_expand_hand_roundtrip(catalog):
    text = "1万 2万 5条×2 东 白板"
    values = steps.expand_hand(text, catalog)
    assert values == [17, 18, 37, 37, 65, 83]
    assert steps.format_hand(values, catalog) == text


def test_render_step_state_lines(catalog):
    """头行 + 标准状态行（逐字段换行；副露内嵌 cards；默认 self_check/空 play_check 不写；无 end_cards）。"""
    text = steps.render_step(
        3, "B", "action=吃; meld=1-2-3条; result=ok; play=4条", catalog=catalog,
        cards=[34, 35, 35, 35, 36, 65, 66, 67, 68, 81, 82],
        melds=["1-2-3条"],
        self_check=["出牌"],
        play_check=(36, []),
    )
    lines = text.splitlines()
    assert lines[0] == "3 B: action=吃; meld=1-2-3条; result=ok; play=4条"
    assert lines[1] == "    cards=2条 3条×3 4条 东 南 西 北 中 发｜副露：1-2-3条"
    assert len(lines) == 2

    full = steps.render_step(
        1, "A", "take=7筒; play=4条", catalog=catalog, cards=[36, 81],
        self_check=["出牌", "杠:7筒"], play_check=(36, [("B", ["碰"])]))
    assert full.splitlines()[1:] == ["    cards=4条 中;", "    self_check=[出牌,杠:7筒];",
                                     "    play_check=4条: B=[碰]"]

    plain = steps.render_step(1, "A", "take=6万; play=3条", catalog=catalog, cards=[17])
    assert plain.splitlines()[1] == "    cards=1万"
    assert "副露" not in plain


def test_play_check_lists_only_claim_seats(catalog):
    """play_check 只列有权限座位；无人可操作写 none。"""
    claims = [("B", ["吃", "碰", "杠"])]
    assert steps.play_check_value(35, claims, catalog) == "3条: B=[吃,碰,杠]"
    assert steps.play_check_value(35, [], catalog) == "3条: none"
    assert steps.play_check_value(35, [("B", ["吃"]), ("D", ["碰"])], catalog) == \
        "3条: B=[吃] D=[碰]"


def test_claim_scan_chi_only_next_seat(catalog):
    """吃仅下家；碰/杠任意家；字牌不可吃。"""
    hands = {
        "A": [17],
        "B": [33, 34],      # 下家：1条 2条 → 可吃 3条
        "C": [35, 35],      # 非下家：两张 3条 → 可碰
        "D": [35, 35, 35],  # 非下家：三张 3条 → 可碰/杠
    }
    scan = steps.claim_scan(hands, "A", 35, catalog)
    assert scan == [("B", ["吃"]), ("C", ["碰"]), ("D", ["碰", "杠"])]

    honor = {"A": [17], "B": [65, 65], "C": [65, 65, 65], "D": []}
    assert steps.claim_scan(honor, "A", 65, catalog) == [
        ("B", ["碰"]), ("C", ["碰", "杠"])]


def test_kong_candidates_and_self_check(catalog):
    """暗杠=手牌四张；补杠=手牌命中自碰副露；self_check 为可选动作清单。"""
    hand = [49, 49, 49, 49, 50, 50, 51]
    cand = steps.kong_candidates(hand, pong_values=[50], catalog=catalog)
    assert cand == {"an": [49], "bu": [50]}
    assert steps.self_check_options(catalog=catalog, kong_values=[49, 50]) == \
        ["出牌", "杠:1筒,2筒"]
    assert steps.self_check_options(catalog=catalog, hu=True) == ["胡", "出牌"]
    assert steps.self_check_options(catalog=catalog, hu=True, kong_values=[49]) == \
        ["胡", "出牌", "杠:1筒"]
    assert steps.self_check_value(["出牌"]) == "[出牌]"
    assert steps.self_check_value(["胡", "出牌"]) == "[胡,出牌]"


def test_machine_lines_ignore_state(catalog):
    """机读解析只认头行；状态行不产生噪声；状态行缩进校验。"""
    block = steps.render_step(1, "A", "take=6万; play=3条", catalog=catalog, cards=[17, 22])
    assert steps.iterate_machine_lines(block) == [(1, "A", "take=6万; play=3条")]
    assert steps.validate_block(block) == []
    broken = "1 A: take=6万\n  手牌：1万\n乱写一行"
    problems = steps.validate_block(broken)
    assert len(problems) == 2


def test_format_initial_hands(catalog):
    text = steps.format_initial_hands({0: [17, 17], 1: [35, 65]}, catalog, ["A", "B"])
    assert text == "A：1万×2\nB：3条 东"
