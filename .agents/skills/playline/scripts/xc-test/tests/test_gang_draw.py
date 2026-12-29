# -*- coding: utf-8 -*-
"""杠后选补牌（P4）：replace DSL → 墙尾布局 / 声明 / expect；messages.bin 解码；compare 断言与违例。"""
from __future__ import annotations

import struct
from dataclasses import replace as dc_replace

import pytest

import tests.test_codec as tc
from core import artifacts, paths
from core.pipeline import run as run_mod
from execution import compare as compare_mod
from execution import messages as msg_mod
from execution.backend import ExecutionResult
from features.operation import cardgen, codec

KB10001 = paths.KB_ROOT / "10001" / "operation" / "data"
SPEC = {"from": "tail", "choose": True, "pool": 2, "refill": 1, "pair_extra_rule": "chong_fu_duo_fan",
        "declaration_kind": 2,
        "trace": {"offer": {"msg_id": 1289, "seat": 1, "cards": 3},
                  "result": {"msg_id": 1291, "seat": 2, "card": 3}}}
W8, T5, T6 = 24, 37, 38  # 8万 / 5条 / 6条


def _ctx(spec=SPEC, rule=None):
    return dc_replace(tc._ctx(tc._catalog()), game_def={"capabilities": {"kong": {"draw": dict(spec)}}} if spec else None,
                      rule=dict(rule or {}))


def _ming(header: str = "replace=[8万,5条]; take=8万") -> str:
    text = artifacts.read_text(KB10001 / "NJ-GANG-005.md")
    assert "4 B: take=8万; play=9条" in text
    return text.replace("4 B: take=8万; play=9条", "4 B: %s; play=9条" % header)


def _an(header: str = "replace=[5条,8万]; take=8万") -> str:
    text = artifacts.read_text(KB10001 / "NJ-GANG-007.md")
    assert "3 B: take=8万; play=9万" in text
    return text.replace("3 B: take=8万; play=9万", "3 B: %s; play=9万" % header)


def _encode(text: str, ctx):
    parsed = codec.parse_case_data(text, ctx.catalog)
    return codec.encode_case("T-01", "t", "gang", "none", "正确用例", parsed, ctx, base="10001")


# ── 编码 ─────────────────────────────────────────────────────────────────

def test_ming_gang_replace_encodes_tail_declaration_and_expect():
    scenario, expect = _encode(_ming(), _ctx())
    wall = scenario["initial_data"]["wall"]
    assert wall[-1] == W8 and wall[-2] == T5, "replace 顺序 = 墙尾翻牌顺序"
    assert scenario["initial_data"]["declarations"] == [{"kind": 2, "seat": 1, "cards": [W8]}]
    assert expect["gang_draws"]["draws"] == [{"seat": 1, "offer": sorted([W8, T5]), "pick": W8}]
    assert expect["gang_draws"]["trace"]["offer"]["msg_id"] == 1289
    assert "unsupported" not in expect


def test_an_gang_pick_second_candidate():
    scenario, expect = _encode(_an(), _ctx())
    wall = scenario["initial_data"]["wall"]
    assert wall[-1] == T5 and wall[-2] == W8
    assert expect["gang_draws"]["draws"][0]["pick"] == W8


def test_an_gang_expect_card_values_match_single_card_submit():
    scenario, expect = _encode(_an(), _ctx())
    sent = [i for a in scenario["actions"] for i in a["action_items"] if i["action_type"] == codec.GANG]
    want = [i for a in expect["actions"] for i in a["action_items"] if codec.GANG in i["power"]]
    assert sent[0]["card_values"] == want[0]["card_values"] == [0x37]
    assert want[0]["4"] == [[0x37] * 4], "候选组仍按四张"


def test_robbed_bu_gang_expects_no_draw(tmp_path):
    scenario, expect = _encode(artifacts.read_text(KB10001 / "NJ-GANG-008.md"), _ctx())
    assert expect["gang_draws"]["draws"] == [] and "unsupported" not in expect
    assert scenario["initial_data"]["declarations"] == []
    trace = _trace(expect)
    assert compare_mod.compare("window", expect, trace, messages=[])["status"] == "pass"
    path = tmp_path / "m.bin"
    path.write_bytes(_stream())
    res = compare_mod.compare("window", expect, trace, messages=msg_mod.read_stream(path))
    assert res["status"] == "fail" and res["diffs"][0]["kind"] == "gang_draw_count"


def test_missing_replace_stays_unsupported_and_check_reports():
    ctx = _ctx()
    text = artifacts.read_text(KB10001 / "NJ-GANG-005.md")
    _, expect = _encode(text, ctx)
    assert "gang_draws" not in expect and expect["unsupported"][0]["kind"] == "gang_draw_choice"
    probs = codec.gang_draw_problems(codec.parse_case_data(text, ctx.catalog), ctx)
    assert probs and "replace" in probs[0]


def test_game_without_choose_unaffected_and_rejects_replace():
    ctx = _ctx(spec=None)
    _, plain = _encode(artifacts.read_text(KB10001 / "NJ-GANG-005.md"), ctx)
    assert "gang_draws" not in plain and "unsupported" not in plain
    with pytest.raises(codec.EncodeError, match="仅用于能力"):
        _encode(_ming(), ctx)


def test_incomplete_game_def_spec_is_unsupported():
    spec = {k: v for k, v in SPEC.items() if k != "trace"}
    _, expect = _encode(_ming(), _ctx(spec))
    assert "gang_draws" not in expect and "trace" in expect["unsupported"][0]["detail"]


@pytest.mark.parametrize("header, message", [
    ("replace=[5条,6条]; take=8万", "take 不在 replace"),
    ("replace=[8万,5条,6条]; take=8万", "须 2 张候选"),
])
def test_replace_violations(header, message):
    ctx = _ctx()
    with pytest.raises(codec.EncodeError, match=message):
        _encode(_ming(header), ctx)
    assert any(message.split()[0] in p for p in
               codec.gang_draw_problems(codec.parse_case_data(_ming(header), ctx.catalog), ctx))


def test_replace_outside_draw_step_rejected():
    text = _ming().replace("1 A: take=6万; play=9筒", "1 A: replace=[6万,5条]; take=6万; play=9筒")
    with pytest.raises(codec.EncodeError, match="只写在杠后补牌步"):
        _encode(text, _ctx())


def test_pair_extra_rule_on_not_supported():
    with pytest.raises(codec.EncodeError, match="chong_fu_duo_fan"):
        _encode(_ming(), _ctx(rule={"chong_fu_duo_fan": 1}))


def _two_kongs(second: str) -> codec.ParsedCase:
    text = _an()
    extra = ("4 B: power=[出牌,杠,过]; gang=[1筒]; choose=杠:1筒\n"
             "5 B: action=杠; kong=暗杠; meld=1筒×4; result=ok\n"
             "6 B: %s; play=2万\n7 B: action=退出" % second)
    text = text.replace("4 B: action=退出", extra)
    return codec.parse_case_data(text, tc._catalog())


def test_second_kong_candidates_follow_leftover():
    ctx = _ctx()
    slots, draws = codec.gang_draw_layout(_two_kongs("replace=[5条,6条]; take=5条"), ctx)
    assert slots[:3] == [T5, W8, T6] and [d["pick"] for d in draws] == [W8, T5]
    with pytest.raises(codec.EncodeError, match="已翻候选"):
        codec.gang_draw_layout(_two_kongs("replace=[6条,7条]; take=6条"), ctx)


def test_same_seat_distinct_picks_declared_in_draw_order():
    decls, expect = codec.gang_draw_encode(_two_kongs("replace=[5条,6条]; take=5条"), _ctx())
    assert [d["cards"] for d in decls] == [[W8, T5]]
    assert [d["pick"] for d in expect["draws"]] == [W8, T5]


def test_same_seat_same_pick_declared_once():
    decls, _ = codec.gang_draw_encode(_two_kongs("replace=[5条,8万]; take=8万"), _ctx())
    assert [d["cards"] for d in decls] == [[W8]]


# ── 出稿补写 replace ─────────────────────────────────────────────────────

def _check(text: str, ctx) -> list[str]:
    parsed = codec.parse_case_data(text, ctx.catalog)
    return codec.gang_draw_problems(parsed, ctx) + codec.wall_problems(parsed, ctx)


def test_draft_fills_replace_for_missing_kong_draw():
    from features.operation import hooks
    ctx = _ctx()
    text = artifacts.read_text(KB10001 / "NJ-GANG-005.md")
    assert any("每个成立的杠须有补牌步" in p for p in _check(text, ctx))
    filled = hooks.fill_gang_draw_replace(text, ctx)
    assert "4 B: replace=[8万," in filled and "; take=8万; play=9条" in filled
    assert _check(filled, ctx) == []
    assert hooks.fill_gang_draw_replace(filled, ctx) == filled


def test_draft_fills_second_kong_from_leftover_candidate():
    from features.operation import hooks
    ctx = _ctx()
    raw = artifacts.read_text(KB10001 / "NJ-GANG-007.md").replace(
        "4 B: action=退出",
        "4 B: power=[出牌,杠,过]; gang=[1筒]; choose=杠:1筒\n"
        "5 B: action=杠; kong=暗杠; meld=1筒×4; result=ok\n"
        "6 B: take=5条; play=2万\n7 B: action=退出")
    filled = hooks.fill_gang_draw_replace(raw, ctx)
    offers = codec.gang_draw_offers(codec.parse_case_data(raw, ctx.catalog), ctx)
    first, second = (offers[k] for k in sorted(offers))
    assert W8 in first and T5 in second
    assert [v for v in first if v != W8][0] in second, "第二次候选沿用未选的陪翻张"
    assert _check(filled, ctx) == []


def test_draft_leaves_non_choose_games_alone():
    from features.operation import hooks
    text = artifacts.read_text(KB10001 / "NJ-GANG-005.md")
    assert hooks.fill_gang_draw_replace(text, _ctx(spec=None)) == text


# ── cardgen ──────────────────────────────────────────────────────────────

def test_cardgen_keeps_replace_and_flags_bad_take(tmp_path):
    ctx = cardgen.build_ctx("10001")
    card = tmp_path / "NJ-GANG-005.md"
    card.write_text(_ming())
    changed, errors = cardgen.apply_card(card, ctx, check_only=False)
    assert not errors
    assert "4 B: replace=[8万,5条]; take=8万; play=9条" in card.read_text()
    assert cardgen.apply_card(card, ctx, check_only=True) == (False, [])
    card.write_text(_ming("replace=[5条,6条]; take=8万"))
    _, errors = cardgen.apply_card(card, ctx, check_only=True)
    assert any("take 不在 replace" in e for e in errors)


# ── messages.bin / compare ───────────────────────────────────────────────

def _varint(value: int) -> bytes:
    value &= (1 << 64) - 1
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _f(no: int, value: int) -> bytes:
    return _varint(no << 3) + _varint(value)


def _packed(no: int, values: list[int]) -> bytes:
    body = b"".join(_varint(v) for v in values)
    return _varint((no << 3) | 2) + _varint(len(body)) + body


def _record(chair: int, msg_id: int, payload: bytes, kind: str = "post_message") -> bytes:
    name = kind.encode()
    body = (struct.pack(">iIi", chair, msg_id, 0) + struct.pack(">H", len(name)) + name
            + struct.pack(">I", len(payload)) + payload)
    return struct.pack(">I", len(body)) + body


def _stream(offer=(W8, T5), pick=W8, seat=1) -> bytes:
    return b"".join([
        _record(-1, 1291, _f(2, -1) + _packed(4, [W8, T5])),                       # 开局广播，未选
        _record(seat, 1289, _f(1, seat) + _f(2, 14) + _packed(3, list(offer)) + _f(4, offer[0])),
        _record(-1, 1291, _f(1, 14) + _f(2, seat) + _f(3, pick) + _packed(4, [T5, T6])),
        _record(1, 779, b"", "send_message"),
    ])


def test_messages_stream_decodes_offer_and_negative_seat(tmp_path):
    path = tmp_path / "messages.bin"
    path.write_bytes(_stream())
    rows = msg_mod.read_stream(path)
    assert [r["msg_id"] for r in rows] == [1291, 1289, 1291, 779]
    first = msg_mod.decode(rows[0]["payload"])
    assert msg_mod.scalar(first, 2) == -1
    offer = msg_mod.decode(rows[1]["payload"])
    assert msg_mod.ints(offer, 3) == [W8, T5] and msg_mod.scalar(offer, 1) == 1


def _expect():
    _, expect = _encode(_ming(), _ctx())
    return expect


def _trace(expect):
    from tests.test_pipeline_fixes import _trace as window_trace
    return window_trace(expect)


def test_compare_gang_draw_pass_and_wrong_pick_fails(tmp_path):
    expect = _expect()
    trace = _trace(expect)
    path = tmp_path / "m.bin"
    path.write_bytes(_stream())
    ok = compare_mod.compare("window", expect, trace, messages=msg_mod.read_stream(path))
    assert ok["status"] == "pass" and ok["checked_gang_draws"] == 1
    path.write_bytes(_stream(pick=T5))
    bad = compare_mod.compare("window", expect, trace, messages=msg_mod.read_stream(path))
    assert bad["status"] == "fail" and bad["diffs"][0]["kind"] == "gang_draw_pick"
    path.write_bytes(_stream(offer=(W8, T6)))
    bad = compare_mod.compare("window", expect, trace, messages=msg_mod.read_stream(path))
    assert [d["kind"] for d in bad["diffs"]] == ["gang_draw_offer"]


def test_compare_gang_draw_count_and_missing_stream():
    expect = _expect()
    trace = _trace(expect)
    res = compare_mod.compare("window", expect, trace, messages=[])
    assert res["status"] == "fail" and res["diffs"][0]["kind"] == "gang_draw_count"
    res = compare_mod.compare("window", expect, trace)
    assert res["status"] == "inconclusive"
    verdict, _ = run_mod.judge("window", expect, ExecutionResult("T-01", "executed", raw=trace))
    assert verdict == "blocked", "无消息流不得判 pass"
    verdict, _ = run_mod.judge("window", expect, ExecutionResult(
        "T-01", "executed", raw=trace, messages=[{"msg_id": 1289, "payload": b""}]))
    assert verdict == "fail"


def test_hu_groups_off_drops_hu_candidates_from_expect():
    text = artifacts.read_text(KB10001 / "NJ-GANG-008.md")
    _, on = _encode(text, _ctx())
    assert any("5" in i for s in on["actions"] for i in s["action_items"])
    ctx = dc_replace(_ctx(), game_def={"capabilities": {"kong": {"draw": dict(SPEC)}, "hu": {"groups": False}}})
    _, off = _encode(text, ctx)
    items = [i for s in off["actions"] for i in s["action_items"]]
    assert not any("5" in i for i in items) and any(5 in i["power"] for i in items)
