# -*- coding: utf-8 -*-
"""M2 fan 插件单测：KB 解析 → 44 槽位编码、配对一致性、财神放置守卫、结算数学。

资源与 test_codec 同模式：42332 sources tiles + assets game def 纯内存构造；
KB 直读 42320/fan（仓库内文件，无 xtemp 设计产物依赖）。
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
import yaml

from adapters import feature_rules as fra
from adapters import kb as kb_adapter
from core import paths
from core.pipeline import data as data_mod
from features.fan import codec as fan_codec
from features.fan import settlement as C
from features.fan import planner_core as pc
from features.shared import game_ctx as shared

TILES_FILE = next((p for p in (paths.sources("42332", "format", "tiles.yaml"),
                    paths.VENDORED_FORMAT / "mahjong" / "tiles.yaml") if p.is_file()),
                   paths.VENDORED_FORMAT / "mahjong" / "tiles.yaml")
GAME_DEF_FILE = Path(__file__).resolve().parents[1] / "assets/games/4p/42332.yaml"
RULES_FILE = Path(__file__).resolve().parents[1] / "assets/rules/4p/42332.json"

from tests.kb_env import HAS_42320

pytestmark = [
    pytest.mark.skipif(
        not (TILES_FILE.is_file() and GAME_DEF_FILE.is_file()),
        reason="需要 42332 sources tiles / assets game def"),
    pytest.mark.skipif(not HAS_42320, reason="live KB 无基座 42320（base-only 预期）"),
]


@pytest.fixture(scope="module")
def fan_ctx():
    tiles_doc = yaml.safe_load(TILES_FILE.read_text())
    game_def = yaml.safe_load(GAME_DEF_FILE.read_text())
    rules = json.loads(RULES_FILE.read_text())
    assets_doc = {"status": "ok", "game_def": game_def, "rules": rules}
    fan_rules = fra.load("42320", "fan", "42332")["rules"]
    return shared.build_game_ctx(assets_doc, {"commit": "test", "sha256": {}},
                                 tiles_doc, rules=fan_rules)


@pytest.fixture(scope="module")
def fan_cases(fan_ctx):
    doc, cases, problems = kb_adapter.parse("42320", ["fan"])
    assert not problems, problems
    out = []
    for case in cases:
        if case.feature != "fan" or not case.data_path:
            continue
        data_file = paths.base_dir(case.base) / case.data_path
        text = data_mod.load_kb_feature_text(case.base, "fan", Path(case.data_path).stem) if data_file.is_file() else ""
        if not text:
            text = data_file.read_text()
        fc = fan_codec.parse_case_data(text, fan_ctx.catalog,
                                      config_defaults=(fan_ctx.rules or {}).get("case_config"))
        out.append((case, fc))
    return out


def _planned(fan_cases):
    out = []
    for case, fc in fan_cases:
        for method in fc.methods:
            if method in fc.expected:
                out.append((case, fc, method))
    return out


def test_44_planned_slots(fan_cases):
    assert len(_planned(fan_cases)) == 44
    methods = Counter(method for _, _, method in _planned(fan_cases))
    assert methods["self"] == 37
    assert methods["discard"] == 7


def test_encode_all_44(fan_cases, fan_ctx):
    for case, fc, method in _planned(fan_cases):
        case_id = "%s-%s" % (fc.case_id, method.upper())
        scenario, expect = fan_codec.encode_case(fc, method, fan_ctx,
                                                 case_id=case_id, desc=case_id, base="42320")
        hands = {p["seat"]: p["cards"] for p in scenario["initial_data"]["player_hands"]}
        assert all(len(v) == 13 for v in hands.values()), case_id
        assert len(scenario["initial_data"]["wall"]) == 84, case_id
        assert scenario["scenario_scope"] == "full"
        assert expect["settlement"]["win_results"], case_id
        assert sum(int(x["score"]) for x in expect["settlement"]["win_results"]) == 0, case_id


def test_pair_consistency(fan_cases):
    groups: dict[str, list] = {}
    for _, fc, method in _planned(fan_cases):
        groups.setdefault(fc.case_id, []).append(fc)
    for hand_id, fcs in groups.items():
        vectors = {tuple(fc.expected[m]["vector"]) for fc in fcs for m in fc.expected}
        assert len(vectors) == 1, hand_id


def test_joker_placement_guard(fan_cases, fan_ctx):
    joker = 83
    for case, fc, method in _planned(fan_cases):
        case_id = "%s-%s" % (fc.case_id, method.upper())
        scenario, _ = fan_codec.encode_case(fc, method, fan_ctx,
                                            case_id=case_id, desc=case_id, base="42320")
        hands = {p["seat"]: p["cards"] for p in scenario["initial_data"]["player_hands"]}
        wall = scenario["initial_data"]["wall"]
        # 禁止区：非赢家手牌不得有白板
        for seat, cards in hands.items():
            if seat != 0:
                assert joker not in cards, case_id
        # 无财基型：赢家手牌也不得有白板；有财：恰好 1 张（将位/飘后保留）
        if fc.cai_rule == "无":
            assert joker not in hands[0], case_id
        # 沉尾位必须在场（fixed 财神在场口径；三财飘 4 张用满时除外）
        if fc.piao_count < 3:
            assert joker in wall, case_id


def test_is_seven_pairs_variants():
    base = [17, 17, 18, 18, 19, 19, 20, 20, 21, 21, 22, 22, 23, 23]
    assert C.is_seven_pairs(base)
    quad = [17, 17, 17, 17, 18, 18, 19, 19, 20, 20, 21, 21, 22, 22]
    assert C.is_seven_pairs(quad)
    double_quad = [17, 17, 17, 17, 18, 18, 18, 18, 19, 19, 20, 20, 21, 21]
    assert C.is_seven_pairs(double_quad)
    triple_quad = [17, 17, 17, 17, 18, 18, 18, 18, 19, 19, 19, 19, 20, 20]
    assert C.is_seven_pairs(triple_quad)


def test_settlement_self_and_discard():
    fan_hand = {"final": {"melds": [], "win_tile": 66}}
    res_self = {"point": 2, "method": "self", "winner": 0, "from_seat": -1,
                "buffs": [{"code": "lao_zhuang", "value": 8}],
                "win_results": C.settlement_win_results(
                    {"point": 2, "method": "self", "winner": 0, "players": 4}, fan_hand, 8)}
    assert [x["score"] for x in res_self["win_results"]] == [48, -16, -16, -16]
    res_discard = {"point": 2, "method": "discard", "winner": 1, "from_seat": 0, "players": 4}
    rows = C.settlement_win_results(res_discard, fan_hand, 8)
    assert [x["score"] for x in rows] == [-16, 16, 0, 0]


def test_dia_diao_che_discard_not_planned(fan_cases):
    rules = fra.load("42320", "fan", "42332")["rules"]
    for case, fc, method in _planned(fan_cases):
        if fc.fan_name == "大吊车":
            assert method == "self"
    # 规则声明层面：大吊车 planner 能力仅自摸
    assert rules["planner"]["methods"]["大吊车"] == ["self"]


def test_self_must_pass_one_round_before_hu(fan_cases, fan_ctx):
    """非天地胡/非杠后自摸的自摸场景必须过一轮（四家各出牌一次）才能胡。"""
    rules = fra.load("42320", "fan", "42332")["rules"]
    conditions = rules.get("fan_conditions") or {}
    for case, fc, method in _planned(fan_cases):
        if method != "self":
            continue
        case_id = "%s-%s" % (fc.case_id, method.upper())
        scenario, _ = fan_codec.encode_case(fc, method, fan_ctx,
                                            case_id=case_id, desc=case_id, base="42320")
        hu_steps = [a["step"] for a in scenario["actions"]
                    for i in a["action_items"] if int(i["action_type"]) == 5]
        assert len(hu_steps) == 1, case_id
        if fc.fan_id in (2424, 2425):
            continue  # 天/地胡专用流程
        if (conditions.get(fc.fan_name) or {}).get("gang"):
            continue  # 杠后补牌自摸（杠上开花/连杠/豪杠开/豪杠爆/杠飘）首巡即胡，不要求过一轮
        hu_step = hu_steps[0]
        # 胡之前：每个其他座位都有一次出牌（type=1）→ 完整过一轮
        played_seats = {int(i["seat"]) for a in scenario["actions"]
                        if int(a["step"]) < hu_step
                        for i in a["action_items"] if int(i["action_type"]) == 1}
        assert played_seats >= {1, 2, 3}, "%s 胡前未过一轮：出牌座位 %s" % (case_id, played_seats)
        assert hu_step >= 4, "%s 胡步 %d < 4（未过一轮）" % (case_id, hu_step)
