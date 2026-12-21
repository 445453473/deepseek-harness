# -*- coding: utf-8 -*-
"""无窗断言可观测轮次（编码补摸切 + compare absent）；cardgen 自回合口径（无「过」/ 余牌门槛）。"""
from __future__ import annotations

from dataclasses import replace as dc_replace

import tests.test_codec as tc
from core import artifacts, paths
from execution import compare as compare_mod
from features.operation import assertions as op_assert
from features.operation import cardgen, codec

KB10001 = paths.KB_ROOT / "10001" / "operation" / "data"


def _encode(text: str, profile: str, ctx=None, auto_pad: bool | None = None):
    """默认关补轮；测可观测补轮的断言档须显式 auto_pad=True。"""
    ctx = ctx or tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    pad = True if auto_pad is None and profile in ("no_window", "window") else bool(auto_pad)
    return codec.encode_case("T-01", "t", "chi", "none", "错误用例", parsed, ctx, base="10001",
                             assertion_profile=profile, auto_pad=pad)


# ── codec：no_window 补一轮下家摸切 ─────────────────────────────────────────

def test_no_window_inserts_next_seat_draw_before_exit():
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    scenario, expect = _encode(text, "no_window")
    plain, _ = _encode(text, "window")
    types = [[(i["action_type"], i["seat"]) for i in a["action_items"]] for a in scenario["actions"]]
    # 补两轮：退出步上的无窗断言补一轮（D 摸切）；断言步再被顶离退出一轮（A 摸切）
    assert types == [[(codec.PLAY, 2)], [(codec.PLAY, 3)], [(codec.PLAY, 0)], [(codec.EXIT, 1)]]
    assert [a["step"] for a in scenario["actions"]] == [0, 1, 2, 3]
    # 摸切的是牌墙下一张；该张他家可碰（A 持 1万×2）时换成不可吃碰杠的张并调进牌墙
    head = len([x for x in codec.parse_case_data(text, tc._catalog()).steps if x.fields.get("take")])
    wall, natural = scenario["initial_data"]["wall"], plain["initial_data"]["wall"][head]
    pads = [scenario["actions"][i]["action_items"][0]["card_values"][0] for i in (1, 2)]
    assert pads == [wall[head], wall[head + 1]]
    hands = {h["seat"]: h["cards"] for h in scenario["initial_data"]["player_hands"]}
    assert hands[0].count(natural) >= 2 and pads[0] != natural
    assert all(hands[s].count(pads[0]) < 2 for s in (0, 1, 2))
    assert expect["actions"] == [{"step": 1, "action_items": [
        {"seat": 1, "power": [], "card_values": [], "result": "ok", "absent": [codec.CHOW]}]}]


def test_no_window_keeps_explicit_round():
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md").replace(
        "3 B: action=退出", "3 D: take=8万; play=9万\n4 D: action=退出")
    scenario, expect = _encode(text, "no_window")
    assert len(scenario["actions"]) == 4, "显式轮不重复补；断言步紧挨退出仍补一轮"
    assert scenario["actions"][1]["action_items"][0]["card_values"] == [tc._catalog().value("9万")]
    assert expect["actions"][0]["step"] == 1


def _peng_then_exit():
    text = artifacts.read_text(KB10001 / "NJ-PENG-001.md")
    lines = text.split("\n")
    start = next(i for i, x in enumerate(lines) if x.startswith("4 C:"))
    return "\n".join(lines[:start] + ["4 C: action=退出"] + lines[start + 3:])


def test_window_lookback_pads_next_seat_when_assert_step_precedes_exit():
    text = _peng_then_exit()
    ctx = tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    actions, _ = codec._build_actions(parsed, ctx)
    near = {(2, "B"): len(actions) - 2}
    assert codec._observable_draw(parsed, ctx, actions, near, lookback=0) is None
    seat, _ = codec._observable_draw(parsed, ctx, actions, near, lookback=1)
    assert seat == 2, "B 出牌后下家 C 摸切"
    assert codec._observable_draw(parsed, ctx, actions, {(2, "B"): 1}, lookback=1) is None


def test_window_far_from_exit_not_padded():
    text = _peng_then_exit()
    scenario, expect = _encode(text, "window")
    plain, plain_expect = _encode(text, "settlement_full")
    assert scenario["actions"] == plain["actions"] and expect["actions"]


def test_unpadded_profile_untouched():
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    scenario, _ = _encode(text, "settlement_full")
    assert len(scenario["actions"]) == 2


def test_draw_end_drops_trailing_exit():
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    ctx = tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    parsed = dc_replace(parsed, expect_text="流局")
    scenario, expect = codec.encode_case("T-01", "t", "chi", "none", "正确用例", parsed, ctx, base="10001",
                                         assertion_profile="window")
    assert int(scenario["actions"][-1]["action_items"][-1]["action_type"]) != codec.EXIT
    assert expect["settlement"]["end_type"] == codec.END_DRAW


def test_huangzhuang_expect_sets_end_draw():
    """期望写「荒庄」与「流局」同口径 → end_type=kEndDraw。"""
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    ctx = tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    parsed = dc_replace(parsed, expect_text="余牌≤20→荒庄（kEndDraw）")
    _, expect = codec.encode_case("T-01", "t", "chi", "none", "正确用例", parsed, ctx, base="10001",
                                  assertion_profile="window")
    assert expect["settlement"]["end_type"] == codec.END_DRAW
    assert expect["settlement"]["content"] == "draw"


def test_huangzhuang_expect_sets_end_draw():
    """期望写「荒庄」与「流局」同口径 → end_type=kEndDraw。"""
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    ctx = tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    parsed = dc_replace(parsed, expect_text="余牌≤20→荒庄（kEndDraw）")
    _, expect = codec.encode_case("T-01", "t", "chi", "none", "正确用例", parsed, ctx, base="10001",
                                  assertion_profile="window")
    assert expect["settlement"]["end_type"] == codec.END_DRAW
    assert expect["settlement"]["content"] == "draw"


def test_no_window_unsafe_natural_tile_swapped_in_wall():
    text = artifacts.read_text(KB10001 / "NJ-CHI-011.md")
    ctx = tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    actions, steps = codec._build_actions(parsed, ctx)
    held = parsed.hands[3][0]
    seat, value = codec._observable_draw(parsed, ctx, actions, steps, natural=held)
    assert seat == 3 and value != held and value not in parsed.hands[3]


# ── compare：absent ───────────────────────────────────────────────────────

def _settle(powers):
    return {"traceRounds": [{"step": 1, "players": [{"seat": 1, "powers": [{"actionType": p} for p in powers]}]}]}


def _expect(power, absent):
    return {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": power, "card_values": [], "result": "ok", "absent": absent}]}]}


def test_compare_absent_passes_when_op_missing():
    assert op_assert.compare_window(_expect([], [codec.CHOW]), _settle([]))["status"] == "pass"
    # 目标座位恰为补轮摸打者：有〔出牌〕不影响无吃断言
    assert op_assert.compare_window(_expect([], [codec.GANG]), _settle([codec.PLAY]))["status"] == "pass"


def test_compare_absent_ignores_missing_cancel_when_no_powers():
    # 过胡锁：实跑座位在、权限空，不发「过」。胡不在即可。
    out = op_assert.compare_window(_expect([codec.CANCEL], [codec.HU]), _settle([]))
    assert out["status"] == "pass"


def test_compare_absent_fails_when_op_offered():
    out = op_assert.compare_window(_expect([], [codec.CHOW]), _settle([codec.CHOW, codec.CANCEL]))
    assert out["status"] == "fail" and out["diffs"][0]["kind"] == "no_window"
    out = op_assert.compare_window(_expect([codec.PLAY], [codec.CHOW]), _settle([]))
    assert out["diffs"][0]["lacking"] == [codec.PLAY]


# ── cardgen：自回合口径 ───────────────────────────────────────────────────

SELF = """# T

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | T-01 |
| 动作 | 杠 |
| 模式 | 无财神 |
| 边界 | 正向 |

## 验什么

牌墙：余 {remain}；余牌门槛；A 摸9筒

## 4 人

| 项 | 值 |
| --- | --- |
| 支持 | 是 |

### 初始手牌

```text
A：1万 3万 5万 7万 2条 4条 6条 8条 1筒 3筒 9筒×3
B：2万 4万 6万 8万 1条 3条 5条 7条 2筒 4筒 5筒 7筒 9条
C：3万 4万 6万 9万 2条 3条 5条 9条 2筒 5筒 6筒 7筒 8筒
D：5万 6万 7万 8万 1条 4条 6条 7条 8条 1筒 3筒 4筒 6筒
```

### Action步骤

```text
1 A: {line}
2 A: action=退出
```

## 期望

x

## 断言

window
"""


def _game(**game_def):
    return dc_replace(tc._ctx(tc._catalog()), game_def={"capabilities": game_def}, rule={"drawn_cnt": 20})


def _apply(tmp_path, remain, line, game, check_only=False):
    card = tmp_path / "T-01.md"
    card.write_text(SELF.format(remain=remain, line=line))
    result = cardgen.apply_card(card, cardgen.build_ctx("10001"), check_only, game=game)
    return result, card.read_text()


def test_self_turn_power_follows_game_def_cancel(tmp_path):
    (_, errors), text = _apply(tmp_path, 30, "take=9筒; play=1万", _game(self_turn={"cancel": False}))
    assert not errors
    assert "1 A: take=9筒; power=[出牌,杠]; gang=[9筒]; choose=出牌; play=1万" in text
    (_, errors), text = _apply(tmp_path, 30, "take=9筒; play=1万", _game())
    assert "power=[出牌,杠,过]" in text
    (_, errors), _ = _apply(tmp_path, 30, "take=9筒; power=[出牌,杠,过]; gang=[9筒]; choose=出牌; play=1万",
                            _game(self_turn={"cancel": False}), check_only=True)
    assert any("自回合权限含「过」" in e for e in errors)


def test_self_turn_kong_respects_remain_threshold(tmp_path):
    game = _game(self_turn={"cancel": False}, kong={"min_remain": "drawn_cnt"})
    # 余 21 → 摸后 20：不大于 20，不给杠
    (_, errors), text = _apply(tmp_path, 21, "take=9筒; power=[出牌]; gang=[]; play=1万", game)
    assert not errors and "cards=" in text
    # 余 22 → 摸后 21：给杠，卡面 gang=[] 与扫描不一致
    (_, errors), _ = _apply(tmp_path, 22, "take=9筒; power=[出牌]; gang=[]; play=1万", game, check_only=True)
    assert any("自身检测不一致" in e for e in errors)
    # 无门槛（KB 口径）：余 21 也给杠
    (_, errors), _ = _apply(tmp_path, 21, "take=9筒; power=[出牌]; gang=[]; play=1万", _game(), check_only=True)
    assert any("自身检测不一致" in e for e in errors)
