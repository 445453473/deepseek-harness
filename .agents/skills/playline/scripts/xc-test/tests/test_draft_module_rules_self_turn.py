# -*- coding: utf-8 -*-
"""operation draft_module_rules：self_turn.cancel=false 出稿去「过」。"""
from __future__ import annotations

import re
from types import SimpleNamespace

from features.operation import hooks


def test_draft_module_rules_strips_guo_when_cancel_false():
    """自己摸打行去掉「过」；别人打出后的认领窗保留「过」。"""
    game = SimpleNamespace(cap=lambda k: False if k == "self_turn.cancel" else None)
    src = "1 B: power=[杠,过]; gang=[9筒]\n3 B: take=8万; power=[出牌,杠,过]; choose=出牌; play=9万\n"
    text, notes = hooks.draft_module_rules(src, game)
    assert "power=[杠,过]" in text
    assert "power=[出牌,杠]" in text
    assert "power=[出牌,杠,过]" not in text
    assert any("self_turn.cancel=false" in n for n in notes)


def test_draft_module_rules_keeps_guo_when_cancel_true():
    game = SimpleNamespace(cap=lambda k: True if k == "self_turn.cancel" else None)
    src = "1 B: power=[杠,过]; choose=杠:9筒\n"
    text, notes = hooks.draft_module_rules(src, game)
    assert text == src
    assert notes == []


def test_exact_draft_skips_module_rules_mutation():
    """exact 出稿不得因 self_turn.cancel 改 power（须与 KB 卡一致）。"""
    import inspect
    from core.pipeline import data as data_mod
    src = inspect.getsource(data_mod.draft)
    assert "if exact:" in src and "draft_module_rules" in src


def test_draft_module_rules_rewrites_choose_guo_when_cancel_false():
    """cancel=false 时 choose=过 一并改掉（否则仍会点到过）。"""
    game = SimpleNamespace(cap=lambda k: False if k == "self_turn.cancel" else None)
    src = "1 B: power=[出牌,杠,过]; gang=[9筒]; choose=过\n"
    text, notes = hooks.draft_module_rules(src, game)
    assert "过" not in text
    assert "choose=出牌" in text or "choose=杠" in text
    assert any("choose=过" in n or "self_turn.cancel=false" in n for n in notes)


def test_draft_module_rules_strips_hu_power_when_no_window_marked():
    """scenario 标明 no_window / 无胡窗时，draft_module_rules 去掉 power 里的胡/自摸。"""
    game = SimpleNamespace(cap=lambda k: None)
    src = (
        "| assertion_profile | no_window |\n\n"
        "### Action步骤\n\n```text\n"
        "1 A: take=5万; power=[出牌,自摸]; play=5万\n"
        "2 B: power=[碰,胡]\n"
        "```\n"
    )
    text, notes = hooks.draft_module_rules(src, game)
    assert "自摸" not in text
    assert "胡" not in text.split("Action步骤", 1)[-1]
    assert "power=[出牌]" in text
    assert "power=[碰]" in text
    assert any("no_window" in n or "无胡窗" in n for n in notes)


def test_draft_module_rules_keeps_claim_window_pass():
    game = SimpleNamespace(cap=lambda k: False if k == "self_turn.cancel" else None)
    src = "6 A: power=[吃,过]; chi=[3-4-5万]; choose=过\n"
    text, _ = hooks.draft_module_rules(src, game)
    assert "choose=过" in text
    assert "power=[吃,过]" in text


def test_draft_module_rules_lifts_wall_in_verify_not_title():
    """编码读验什么里的余牌。标题里的余 2 不该被当成牌墙。"""
    def cap(key):
        if key == "kong.min_remain":
            return "drawn_cnt"
        return None

    game = SimpleNamespace(cap=cap, rule={"drawn_cnt": 20})
    src = "# 标题 牌墙：余 2\n\n## 验什么\n\n牌墙：余 2；要杠\n\n## 期望\n\n流局\n\n1 B: action=杠\n"
    text, notes = hooks.draft_module_rules(src, game)
    assert "标题 牌墙：余 2" in text
    assert "## 验什么\n\n牌墙：余 22" in text
    assert "流局" not in text.split("## 期望", 1)[-1]
    assert notes
    assert hooks.rule_delta_problems(text, game) == []
    assert hooks.rule_delta_problems(src, game)


def test_rule_delta_keeps_claim_pass_and_negative_wall():
    def cap(key):
        if key == "self_turn.cancel":
            return False
        if key == "kong.min_remain":
            return "drawn_cnt"
        return None

    game = SimpleNamespace(cap=cap, rule={"drawn_cnt": 20})
    claim = "2 B: power=[碰,杠,过]; choose=杠:9筒\n"
    assert hooks.rule_delta_problems(claim, game) == []
    self_turn = "1 A: take=6万; power=[出牌,过]; choose=过\n"
    assert hooks.rule_delta_problems(self_turn, game)
    negative = "## 验什么\n\n牌墙：余 21\n\n2 B: power=[碰]; gang=[]; choose=过\n"
    assert hooks.rule_delta_problems(negative, game) == []


def test_draft_module_rules_lifts_wall_below_kong_floor():
    def cap(key):
        if key == "self_turn.cancel":
            return True
        if key == "kong.min_remain":
            return "drawn_cnt"
        return None

    game = SimpleNamespace(cap=cap, rule={"drawn_cnt": 20})
    src = "牌墙：余 2。\n\n## 期望\n\n杠完流局。\n\n1 B: action=杠; kong=直杠\n"
    text, notes = hooks.draft_module_rules(src, game)
    assert "牌墙：余 22" in text
    assert "流局" not in text
    assert notes


_PENG = """# X 碰

### 初始手牌

```text
A：1万×2 2万 3万 4万×2 1条×2 2条×2 3条 4条×2
B：3条×2 6条×2 1筒×2 2筒×2 3筒×2 4筒×2 5筒
C：2万×2 3万 4万 9万 1筒×2 2筒×2 3筒×2 4筒×2
D：1万 2万 3万×2 4万 1条×2 2条×2 4条×2 5条×2
```

### Action步骤

```text
1 A: take=5万; play=3条
2 B: power=[碰,过]; peng=[3条]; choose=碰:3条
3 B: action=碰; meld=3条×3; result=ok; play=6条
4 C: take=6万; play=9万
5 C: action=退出
```
"""


def test_diverge_pass_then_same_tile_has_no_claim():
    text, notes = hooks.diverge_cross_stage(_PENG, {"now": "先漏过这张，同面再出时不给碰按钮并退出", "must": "漏过后同面再出，权限里没有碰"})
    assert notes
    assert "choose=过" in text
    assert "peng=[]" in text
    assert "action=退出" in text
    assert text.count("play=3条") == 2
    steps = []
    for line in text.splitlines():
        matched = re.match(r"\d+ ([A-D]): (.*)", line.strip())
        if matched:
            steps.append((matched.group(1), matched.group(2)))
    passer = next(seat for seat, header in steps
                  if "choose=过" in header and "peng=[" in header and "peng=[]" not in header)
    seen = False
    plays = 0
    for seat, header in steps:
        if "play=3条" in header:
            plays += 1
        if seen and plays < 2 and seat == passer and "take=" in header:
            raise AssertionError("过牌后摸牌会清掉漏碰: %s" % header)
        if (not seen and seat == passer and "choose=过" in header
                and "peng=[" in header and "peng=[]" not in header):
            seen = True
    assert seen and plays == 2
    again, notes2 = hooks.diverge_cross_stage(text, {"now": "先漏过这张，同面再出时不给碰按钮并退出", "must": "漏过后同面再出"})
    assert again == text and notes2 == []


def test_diverge_two_claims_then_bare_window():
    text, notes = hooks.diverge_cross_stage(_PENG, {"now": "连续吃或碰两次后，第三次窗口去掉吃和碰", "must": "第三次窗口不含吃、不含碰"})
    assert notes
    assert text.count("action=碰") == 2
    assert "peng=[]" in text and "chi=[]" in text
    assert "action=退出" in text
    again, notes2 = hooks.diverge_cross_stage(text, {"now": "第三次窗口去掉吃和碰", "must": "第三次窗口不含吃、不含碰"})
    assert again == text and notes2 == []


def test_diverge_unknown_delta_keeps_steps():
    text, notes = hooks.diverge_cross_stage(_PENG, {"now": "只改标题", "must": ""})
    assert text == _PENG and notes == []


def test_draft_module_rules_does_not_play_chowed_tile():
    game = SimpleNamespace(cap=lambda k: None)
    src = (
        "6 A: power=[吃]; chi=[3-4-5万]; choose=吃:3-4-5万\n"
        "    cards=1筒 3万 4万 5万\n"
        "7 A: take=8条; play=5万\n"
    )
    text, notes = hooks.draft_module_rules(src, game)
    assert "play=5万" not in text
    assert "play=1筒" in text
    assert notes
    assert hooks.chow_discard_problems(text) == []
    assert hooks.chow_discard_problems(src)
    offered = (
        "2 B: power=[吃,碰,杠,过]; chi=[1-2-3条,2-3-4条]; choose=吃:1-2-3条\n"
        "3 B: action=吃; meld=1-2-3条; play=4条\n"
    )
    assert hooks.chow_discard_problems(offered) == []


def test_draft_source_prefers_verified_scenario(tmp_path, monkeypatch):
    from core.pipeline import data as data_mod

    monkeypatch.setattr(data_mod.paths, "base_dir", lambda base: tmp_path / str(base))
    case = {
        "case_id": "C-M01", "stage_id": "KB-OP", "kb_match": "new",
        "kb_ref": "C-001", "source": "base", "kb_path": "10001/operation/data/C-001.md",
    }
    overlay = tmp_path / "42355" / "operation" / "verified" / "C-M01.md"
    overlay.parent.mkdir(parents=True)
    overlay.write_text("已验证\n", encoding="utf-8")
    src, old = data_mod.source_for_draft("42355", case, {}, None)
    assert src == overlay
    assert old == "C-M01"


def test_empty_settlement_has_no_data_rows():
    """C1：空表头 settlement 须被 settlement_problems 挡住；draft 拒写。"""
    import inspect
    from features.fan import scenario_settle as ss
    from core.pipeline import data as data_mod

    probs = ss.settlement_problems(ss.empty_settlement("X-001"))
    assert any("无数据行" in p for p in probs)
    src = inspect.getsource(data_mod.draft)
    assert "无胡法数据行" in src


def test_kb_settlement_seed_falls_back_from_verified(tmp_path, monkeypatch):
    """verified overlay 出稿时仍能从 kb_card 旁 settlement/ 取种子（B1/C1）。"""
    from core.pipeline import data as data_mod

    kb_root = tmp_path / "kb"
    card = kb_root / "10001" / "fan" / "data" / "F-001.md"
    settle = kb_root / "10001" / "fan" / "settlement" / "F-001.md"
    card.parent.mkdir(parents=True)
    settle.parent.mkdir(parents=True)
    card.write_text("# F-001\n", encoding="utf-8")
    settle.write_text("# F-001 结算\n\n## 期望结算\n\n| 座位 | 胡法 | 番型分 |\n| --- | --- | --- |\n| 0 | 自摸 | 1 |\n", encoding="utf-8")
    overlay = tmp_path / "42355" / "fan" / "verified" / "F-M01.md"
    overlay.parent.mkdir(parents=True)
    overlay.write_text("# F-M01\n\n无结算节\n", encoding="utf-8")
    monkeypatch.setattr(data_mod.paths, "KB_ROOT", kb_root)
    case = {
        "case_id": "F-M01", "kb_ref": "F-001", "kb_match": "new",
        "kb_path": "10001/fan/data/F-001.md",
    }
    seed = data_mod._kb_settlement_seed(overlay, case, "F-001", "F-M01")
    assert "期望结算" in seed
    assert "F-M01" in seed
    assert "F-001" not in seed.split("\n")[0]


def test_should_replay_skips_unchanged_pass():
    from core.pipeline.run import should_replay
    prev = {"fixture_sha256": "a", "so_sha256": "b"}
    assert should_replay(False, "passed", prev, "a", "b") is False
    assert should_replay(True, "passed", prev, "a", "b") is True
    assert should_replay(False, "failed", prev, "a", "b") is True
    assert should_replay(False, "passed", prev, "c", "b") is True
    assert should_replay(False, "passed", prev, "a", "d") is True
    assert should_replay(False, "passed", None, "a", "b") is True
