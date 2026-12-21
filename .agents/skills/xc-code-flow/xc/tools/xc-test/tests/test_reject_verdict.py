# -*- coding: utf-8 -*-
"""reject 判据：不补轮、同座位合法续打；未结算判定须 终止点 = 拒绝步（+1 预取）且日志可见目标座位被拒。"""
from __future__ import annotations

from dataclasses import replace as dc_replace

import tests.test_codec as tc
from core import artifacts, paths
from core.pipeline import run as run_mod
from execution.backend import ExecutionResult
from features.operation import codec

KB10001 = paths.KB_ROOT / "10001" / "operation" / "data"
LOG = ["refuse:seat=(?P<seat>\\d+)"]


def _reject_card() -> str:
    text = artifacts.read_text(KB10001 / "NJ-PENG-001.md")
    lines = text.split("\n")
    i = next(k for k, x in enumerate(lines) if x.startswith("3 B: action=碰"))
    j = next(k for k, x in enumerate(lines) if x.startswith("5 C: action=退出"))
    return "\n".join(lines[:i] + ["3 B: action=碰; meld=3条×3; result=ok",
                                  "4 B: power=[出牌]; choose=打:6条; result=fail", "5 B: action=退出"] + lines[j + 1:])


def _encode(text, caps=None):
    ctx = tc._ctx(tc._catalog())
    if caps is not None:
        ctx = dc_replace(ctx, game_def={"capabilities": caps})
    parsed = codec.parse_case_data(text, ctx.catalog)
    return codec.encode_case("T-01", "t", "peng", "none", "错误用例", parsed, ctx, base="10001",
                             assertion_profile="reject")


def test_reject_not_padded_and_continues_same_seat():
    scenario, expect = _encode(_reject_card(), {"reject": {"log": LOG}})
    acts = [(a["action_items"][-1]["action_type"], a["action_items"][-1]["seat"]) for a in scenario["actions"]]
    spec = expect["reject"]
    assert acts[spec["step"]] == (codec.PLAY, 1) and acts[spec["step"] + 1] == (codec.PLAY, 1)
    assert acts[-1][0] == codec.EXIT and len(acts) == spec["step"] + 3, "续打后即退出，不补他家轮次"
    follow = scenario["actions"][spec["step"] + 1]["action_items"][0]["card_values"]
    assert follow != spec["card_values"]
    assert spec["seat"] == 1 and spec["log"] == LOG


def _failure(expect, **kw):
    raw = {"settled": False, "hung": False, "last_step": expect["reject"]["step"] + 1, **kw}
    return raw


def _judge(tmp_path, expect, raw, log):
    (tmp_path / "gamelogic.log").write_text(log)
    return run_mod.judge("reject", expect, ExecutionResult("T-01", "rejected", raw=raw,
                                                           evidence={"raw_dir": str(tmp_path)}))


def test_reject_pass_requires_step_state_and_seat_log(tmp_path):
    _, expect = _encode(_reject_card(), {"reject": {"log": LOG}})
    assert _judge(tmp_path, expect, _failure(expect), "x refuse:seat=1 y")[0] == "pass"
    assert _judge(tmp_path, expect, _failure(expect), "x refuse:seat=2 y")[0] == "blocked", "他座位被拒不算"
    assert _judge(tmp_path, expect, _failure(expect, last_step=1), "refuse:seat=1")[0] == "blocked", "前序失败"
    assert _judge(tmp_path, expect, _failure(expect, hung=True), "refuse:seat=1")[0] == "blocked"
    assert _judge(tmp_path, expect, _failure(expect, settled=None), "refuse:seat=1")[0] == "blocked"


def test_reject_log_undeclared_is_blocked(tmp_path):
    _, expect = _encode(_reject_card(), {})
    verdict, summary = _judge(tmp_path, expect, _failure(expect), "refuse:seat=1")
    assert verdict == "blocked" and "reject_log_undeclared" in summary


def _round(powers):
    return {"traceRounds": [{"step": 1, "players": [{"seat": 1, "powers": [{"actionType": p} for p in powers]}]}]}


def test_no_window_extra_power_warns_and_fail_without_cards_inconclusive():
    from features.operation import assertions as op_assert
    exp = {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": [], "card_values": [], "result": "ok", "absent": [codec.CHOW]}]}]}
    out = op_assert.compare_window(exp, _round([codec.PUNG]))
    assert out["status"] == "pass" and out["warnings"][0]["extra"] == [codec.PUNG]
    exp = {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": [codec.PLAY], "card_values": [], "result": "fail"}]}]}
    out = op_assert.compare_window(exp, _round([codec.PLAY]))
    assert out["status"] == "inconclusive" and out["diffs"][0]["kind"] == "reject_unobservable"
