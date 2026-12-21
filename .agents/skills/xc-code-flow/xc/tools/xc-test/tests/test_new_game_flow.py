# -*- coding: utf-8 -*-
"""L6 新游戏只加数据（续）：合成 3 人游戏走 flow.check 六闸全流程（_common → 3-req → 4-case → 5-plan →
spec/stage → 4-fixtures，真编码），并编番型卡（点炮段被游戏能力 hu.discard=false 挡住）。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import docs, flow, gates
from tests import test_new_game_data_only as ng
from tests import test_pipeline_flow as pf
from tests.test_new_game_data_only import game  # noqa: F401  (fixture)

M, SID, CID = ng.M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01"
DRAW = "GD-DRAW-901"
REQS = ["| REQ-OP-MOPAI-01 | 操作 | — | main-chain | — | 摸打 | — | — | — | — | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | 基座 | in |",
        "| REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | main-chain | — | 单吃 | — | — | — | — | — | 吃 | 仅上家 | POS,BND | 1-spec R-CHI-01 | 派生 | in |"]
NEG = "OP-NJ-CHI-BND-01"
CASES = ["| %s | 基座 | in | REQ-OP-MOPAI-01 | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — | — |" % (DRAW, DRAW),
         "| %s | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃选择-吃过 | 仅上家 | POS | %s | new | — | — | — | 合成基座无吃卡 |"
         % (CID, DRAW),
         "| %s | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非下家不可吃 | 非下家 | BND | %s | new | — | — | — | 合成基座无吃卡 |"
         % (NEG, CID)]


def _neg_card(pos: str) -> str:
    """POS 卡换 B/C 手牌：A 打 3万，持 1万 2万 的 C 非下家 → 无吃窗。"""
    lines = pos.replace(CID, NEG).splitlines()
    b = next(i for i, x in enumerate(lines) if x.startswith("B："))
    c = next(i for i, x in enumerate(lines) if x.startswith("C："))
    lines[b], lines[c] = "B：" + lines[c][2:], "C：" + lines[b][2:]
    text = "\n".join(lines) + "\n"
    for a, z in (("| 边界 | 正向 |", "| 边界 | 边界 |"), ("吃操作-可吃", "吃操作-不可吃"),
                 ("bit=8; min=1", "forbid bit=8"), ("2 B: power=[吃,过]; chi=[1-2-3万]; choose=吃:1-2-3万\n3 B: action=退出",
                                                    "2 C: power=[]; chi=[]\n3 C: action=退出"),
                 ("上家弃牌可吃", "非下家不可吃"), ("## 断言\n\nwindow", "## 断言\n\nno_window")):
        assert a in text, a
        text = text.replace(a, z)
    return text


def _verify_text(case: dict) -> str:
    """new 用例不继承 KB Index，验什么须可观察且勿只抄用例名（见 gates.quality_spec_case_items）。"""
    cid = case["case_id"]
    if cid == CID:
        return "下家面对上家打出可吃张时出现吃窗并可选择吃"
    if cid == NEG:
        return "非下家持牌时对上家打出张不出现吃窗"
    if cid == DRAW:
        return "三人固定座摸打后庄家打出，下家可继续操作链"
    return "场景断言与卡面一致：%s" % case["name"]


def _finalize():
    """模拟 Agent 定稿（同 test_pipeline_flow.finalize，只处理本模块存在的阶）。"""
    import re
    p = paths.stage_index(M, SID)
    artifacts.write_text(p, artifacts.read_text(p).replace(
        "（Agent 写：本游相对阶梯清单的 expect / 按钮 / 退出动作差；开跑前写，禁止跑红后改）", "无"))
    for c in gates.Ctx(M).cases:
        p = paths.case_index(M, c["stage_id"], c["case_id"])
        if not p.is_file():
            continue
        text = artifacts.read_text(p).replace("## 验什么\n（Agent 写）", "## 验什么\n%s" % _verify_text(c))
        text = text.replace("- 必须：（Agent 写）", "- 必须：牌面满足%s" % c["name"])
        text = text.replace("- 禁止：（Agent 写）", "- 禁止：夹带其他操作")
        text = re.sub(
            r"\|\s*（Agent 写）\s*\|\s*([^|]+)\|\s*（Agent 写）\s*\|\s*Agent\s*\|",
            r"| 出牌者 | \1 | 非上家不可吃 | Agent |",
            text,
        )
        if c["based_on"] and text.rstrip().endswith("| --- | --- | --- | --- |"):
            text = text.rstrip() + "\n| 出牌者 | 上家 | 非上家 | Agent |\n"
        artifacts.write_text(p, text)


@pytest.fixture()
def flow_game(game, monkeypatch):
    for name, text in pf.COMMON.items():
        artifacts.write_text(paths.common_md(M, name), text)
    artifacts.write_text(docs.upstream_md(M), "| 上游ID | 类型 | 名称 | 出处 |\n| --- | --- | --- | --- |\n"
                                             "| R-DRAW-01 | 操作 | 摸牌 | 1-spec |\n| R-CHI-01 | 操作 | 吃牌 | 1-spec |\n")
    artifacts.write_yaml(paths.sources(M, "spec.yaml"), {"requirements": [{"id": "R-DRAW-01", "stage": "1-spec", "name": "摸牌"},
                                                                {"id": "R-CHI-01", "stage": "1-spec", "name": "吃牌"}]})
    artifacts.write_text(paths.requirements_md(M), pf.REQ_HEAD + "\n".join(REQS) + "\n")
    monkeypatch.setattr(pf, "M", M)
    pf.write_cases(CASES, base=[])
    # 合成基座无吃卡：卸掉吃阶挂阶，允许派生 new（否则 live 拷贝里的 NJ-CHI-* 会挡 kb_available）
    pf.unhang(SID)
    return game


def _ready(sid, cards):
    """Agent 写卡 → cardgen 补 cards → 刷新 lock → limits 自检 → check → fixtures（真编码）。"""
    for cid, text in cards:
        data = paths.case_scenario(M, sid, cid)
        if text is not None:
            flow.data_draft(M, cid)
            data.write_text(text, encoding="utf-8")
        _, errors = data_mod.cardgen_apply(data, ng.BASE, "OP", check_only=False, module=M)
        assert errors == [], (cid, errors)
        # 手改 scenario 后须重锁（lock 含 scenario_sha256）
        assert flow.data_render(M, cid) == []
        flow.check(M)
    for cid, _ in cards:
        if paths.case_index(M, sid, cid).is_file():
            ci = docs.read_case_index(paths.case_index(M, sid, cid))
            flow.limits(M, cid, {"items": [{"kind": k, "item": x, "status": "pass", "evidence": "e"}
                                           for k, xs in (("必须", ci["must"]), ("禁止", ci["forbid"])) for x in xs]})
    out = flow.check(M)
    assert out["stages"][sid]["data_ready"] == "pass", [
        i for g in artifacts.read_json(paths.runtime_stage(M, sid, "check.json"))["gates"].values()
        for i in g["items"] if i["status"] == "fail"]
    rep = flow.fixtures(M, sid)
    assert {r["status"] for r in rep.values()} == {"generated"}, rep
    assert flow.check(M)["stages"][sid]["fixture_ready"] == "pass", artifacts.read_json(paths.fixtures_runtime(M, "check.json"))


def test_synthetic_game_passes_six_gates(flow_game):
    _, _, card = flow_game
    out = flow.check(M)
    for layer in ("2-common", "3-req", "4-case", "5-plan"):
        bad = [i for i in artifacts.read_json(paths.layer_check(M, layer))["items"] if i["status"] == "fail"]
        assert not bad, (layer, bad)
    flow.draft(M)
    _finalize()
    flow.check(M)
    pos = card.read_text(encoding="utf-8").replace(ng.CASE["case_id"], CID)
    _ready("KB-OP", [(DRAW, None)])
    flow.record(M, "KB-OP", [{"case_id": DRAW, "players": 3, "result": "pass", "so": "s.so", "formal_so": True,
                              "live_run": True}])
    flow.check(M)
    _ready(SID, [(CID, pos), (NEG, _neg_card(pos))])
    out = flow.check(M)
    for g in ("req_ready", "case_ready", "plan_ready", "spec_ready"):
        assert out["gates"][g] == "pass", (g, artifacts.read_json(paths.fixtures_runtime(M, "check.json")))
    for g in ("data_ready", "fixture_ready"):
        assert out["verify_gates"][g] == "pass", (g, out.get("verify_gates"))