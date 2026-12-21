# -*- coding: utf-8 -*-
"""42355 第 2 轮执行暴露问题的回归：起始行为座 / 按卡过期 / 改什么出处 / autogp 退出码 / fan draft 步号。"""
from __future__ import annotations

from pathlib import Path

import re

import pytest

import tests.test_codec as tc
from core import artifacts, paths
from features.operation import codec, hooks

KB10001 = paths.KB_ROOT / "10001" / "operation" / "data"


# ── 1. 自回合无出牌步：起始行为座 ──────────────────────────────────────────

def _self_turn_without_play() -> str:
    """NJ-GANG-007（B 暗杠）去掉补牌出牌步：只剩权限 / 杠 / 退出。"""
    text = artifacts.read_text(KB10001 / "NJ-GANG-007.md")
    text = re.sub(r"^3 B: take=8万; play=9万\n.*\n", "", text, flags=re.M)
    return text.replace("4 B: action=退出", "3 B: action=退出")


def test_first_actor_falls_back_to_first_power_or_action_seat():
    parsed = codec.parse_case_data(_self_turn_without_play(), tc._catalog())
    assert not any("play" in x.fields for x in parsed.steps)
    assert codec._first_actor(parsed) == 1
    assert codec.first_actor_problem(parsed) == ""


def test_first_actor_keeps_play_priority():
    parsed = codec.parse_case_data(artifacts.read_text(KB10001 / "NJ-GANG-005.md"), tc._catalog())
    assert codec._first_actor(parsed) == 0


def test_unrecognized_start_reported_at_data_check_with_location():
    text = artifacts.read_text(KB10001 / "NJ-GANG-007.md")
    block = re.search(r"```text\n(.*?)```", text.split("### Action步骤", 1)[1], re.S).group(1)
    text = text.replace(block, "1 B: gang=[]\n2 B: action=退出\n")
    parsed = codec.parse_case_data(text, tc._catalog())
    with pytest.raises(codec.EncodeError, match="步1 B"):
        codec._first_actor(parsed)
    probs = hooks.start_problems(text, {"用例ID": "X-01"}, tc._ctx(tc._catalog()))
    assert probs and probs[0].startswith("X-01 ") and "步1 B[gang]" in probs[0] and "play=" in probs[0]
    assert hooks.start_problems(_self_turn_without_play(), {}, tc._ctx(tc._catalog())) == []


# ── 2. 按卡计算 base-diff / index.md 依赖 ────────────────────────────────

from core.pipeline import data as data_mod  # noqa: E402
from core.pipeline import docs, flow, gates  # noqa: E402
from tests.test_pipeline_flow import M, _spec  # noqa: E402
from tests.test_pipeline_flow import module  # noqa: E402,F401  (fixture)

BD_HEAD = "| BD_ID | 差异 | 影响卡 | 依据 | 改法 |\n| --- | --- | --- | --- | --- |\n"
BD_ROWS = ["| BD-01 | 差异一 | NJ-GANG-007 | 1-spec X | 改法 |",
           "| BD-02 | 差异二 | NJ-GANG-008、NJ-GANG-013 | 1-spec Y | 改法 |"]


def _bd(rows, head=BD_HEAD):
    artifacts.write_text(docs.base_diff_md(M), head + "\n".join(rows) + "\n")


def _card(cid, kb_ref=None, change=""):
    return {"case_id": cid, "kb_ref": kb_ref or cid, "type": "OP", "change": change, "basis": ""}


def test_base_diff_sha_only_changes_for_hit_cards(module):  # noqa: F811
    _bd(BD_ROWS)
    a, b, c = _card("NJ-GANG-007-M01", "NJ-GANG-007"), _card("NJ-GANG-008"), _card("NJ-CHI-001")
    cited = _card("OP-NJ-X-POS-01", "—", change="补牌写 replace（BD-02）")
    before = {k["case_id"]: data_mod.base_diff_sha(M, k) for k in (a, b, c, cited)}
    assert before["NJ-CHI-001"] == "" and before["NJ-GANG-007-M01"] and before["NJ-GANG-008"]
    _bd([BD_ROWS[0], BD_ROWS[1].replace("NJ-GANG-013", "NJ-GANG-013、NJ-CHI-001")])
    after = {k["case_id"]: data_mod.base_diff_sha(M, k) for k in (a, b, c, cited)}
    assert after["NJ-CHI-001"] != "", "新命中的卡过期"
    assert {k: v for k, v in after.items() if k != "NJ-CHI-001"} == \
        {k: v for k, v in before.items() if k != "NJ-CHI-001"}, "同行其他卡不波及"
    _bd([BD_ROWS[0], BD_ROWS[1].replace("差异二", "差异二（改）")])
    edited = {k["case_id"]: data_mod.base_diff_sha(M, k) for k in (a, b, c, cited)}
    assert edited["NJ-GANG-007-M01"] == before["NJ-GANG-007-M01"]
    assert edited["NJ-GANG-008"] != before["NJ-GANG-008"] and edited["OP-NJ-X-POS-01"] != before["OP-NJ-X-POS-01"]


def test_base_diff_unparsable_falls_back_to_whole_file(module):  # noqa: F811
    _bd(BD_ROWS, head="| 编号 | 差异 |\n| --- | --- |\n")
    assert data_mod.base_diff_sha(M, _card("NJ-CHI-001")) == data_mod.base_diff_sha(M)


def test_stale_fixture_inputs_per_card_and_legacy_record(module):  # noqa: F811
    _bd(BD_ROWS)
    a, b = _card("NJ-GANG-007"), _card("NJ-GANG-008")
    rec = {k["case_id"]: data_mod.fixture_inputs_sha(M, "OP", k) for k in (a, b)}
    legacy = {**rec["NJ-GANG-007"], "base_diff": data_mod.base_diff_sha(M)}
    assert data_mod.stale_fixture_inputs(M, a, legacy) == [], "旧记录（整文件指纹）文件未变不算过期"
    _bd([BD_ROWS[0], BD_ROWS[1] + "\n| BD-03 | 差异三 | NJ-GANG-008 | 1-spec Z | 改法 |"])
    assert data_mod.stale_fixture_inputs(M, a, rec["NJ-GANG-007"]) == []
    assert data_mod.stale_fixture_inputs(M, b, rec["NJ-GANG-008"]) == ["base_diff"]
    assert data_mod.stale_fixture_inputs(M, a, legacy) == ["base_diff"], "旧记录文件已变：保守过期"


def test_stage_index_edit_does_not_expire_case_locks(module):  # noqa: F811
    _spec()
    flow.data_draft(M, "OP-NJ-DRAW-FLOW-01")
    ctx = gates.Ctx(M)
    c = ctx.cases_by_id["OP-NJ-DRAW-FLOW-01"]
    before = gates.lock_now(ctx, c)
    idx = paths.stage_index(M, "OP-NJ-DRAW")
    text = artifacts.read_text(idx)
    assert "## 更改点\n无" in text
    artifacts.write_text(idx, text.replace("## 更改点\n无", "## 更改点\n退出动作改写"))
    assert gates.lock_now(gates.Ctx(M), c) == before


# ── 3. 改什么出处放行 1-spec 规则 ID ─────────────────────────────────────

def _spec_items(cid="OP-NJ-CHI-POS-01", sid="OP-NJ-CHI"):
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, sid, "check.json"))
    return [(i["id"], i["rule"], i["detail"]) for i in sc["gates"]["spec_ready"]["items"] if i["id"] == cid]


def _add_change_row(row, cid="OP-NJ-CHI-POS-01", sid="OP-NJ-CHI"):
    p = paths.case_index(M, sid, cid)
    artifacts.write_text(p, artifacts.read_text(p).rstrip() + "\n" + row + "\n")


def test_change_origin_accepts_existing_spec_rule_id(module):  # noqa: F811
    _spec()
    _add_change_row("| 摸牌 | — | 先摸后打 | R-DRAW-01 |")
    _add_change_row("| 吃牌 | — | 仅上家 | R-CHI-01、Agent |")
    assert _spec_items() == []


def test_change_origin_rejects_unknown_spec_id_and_free_text(module):  # noqa: F811
    _spec()
    _add_change_row("| 补牌 | — | 墙尾 | T-KONG-01 |")
    got = _spec_items()
    assert [(r, d) for _, r, d in got] == [("spec_origin", "改什么出处 T-KONG-01 不在模块 1-spec（1-sources/spec.yaml）")]
    _spec()
    _add_change_row("| 补牌 | — | 墙尾 | 规格书 |")
    assert any(r == "case_index" and "出处非法: 规格书" in d for _, r, d in _spec_items())
    assert docs.spec_origins([{"出处": "R-DRAW-01、BD-02、Agent"}]) == ["R-DRAW-01"]


# ── 4. autogp 退出码非 0 显式列为问题 ────────────────────────────────────

def _autogp_run(tmp_path, monkeypatch, capsys, rc, files):
    import json
    import subprocess

    from execution import autogp
    from execution.backend import EncodedInput
    run_dir = tmp_path / "run"

    def fake_run(argv, **kw):
        case = run_dir / "raw" / "C-01"
        case.mkdir(parents=True, exist_ok=True)
        for name in files:
            (case / name).write_text(json.dumps({"error": "x"}))
        return subprocess.CompletedProcess(argv, rc, "", "")

    backend = autogp.AutogpBackend(image="x", platform="linux/amd64")
    monkeypatch.setattr(backend, "docker_available", lambda: True)
    monkeypatch.setattr(autogp.subprocess, "run", fake_run)
    out = backend.run(EncodedInput(feature="operation", players=4, fixtures=[{"id": "C-01"}]),
                      {"run_dir": run_dir, "so_path": str(tmp_path / "x.so"), "proto_path": str(tmp_path / "p")})
    return out[0], capsys.readouterr().out


def test_autogp_nonzero_exit_with_settlement_blocks(tmp_path, monkeypatch, capsys):
    from core.pipeline import run as run_mod
    res, out = _autogp_run(tmp_path, monkeypatch, capsys, 1, ["settlement.json"])
    assert res.status == "executed" and res.exit_code == 1
    assert "[backend][problem] autogp 退出码 1" in out
    verdict, summary = run_mod.judge("settlement_full", {"assertion_profile": "settlement_full"}, res)
    assert verdict == "blocked" and "退出码 1" in summary


def test_autogp_nonzero_exit_with_failure_is_explained(tmp_path, monkeypatch, capsys):
    from core.pipeline import run as run_mod
    res, _ = _autogp_run(tmp_path, monkeypatch, capsys, 1, ["failure.json"])
    assert res.status == "rejected" and res.exit_code == 1
    verdict, _ = run_mod.judge("window", {"assertion_profile": "window", "actions": []}, res)
    assert verdict == "fail"


def test_report_lists_engine_exit_problems(module):  # noqa: F811
    from core.pipeline import state as state_mod
    rows = [{"case_id": "OP-NJ-DRAW-FLOW-01", "players": 4, "stage_id": "OP-NJ-DRAW", "result": "pass",
             "engine_exit_code": 1, "summary": "引擎拒绝"},
            {"case_id": "OP-NJ-CHI-POS-01", "players": 4, "stage_id": "OP-NJ-CHI", "result": "pass",
             "engine_exit_code": 0, "summary": ""}]
    assert state_mod.engine_exit_problems(rows) == ["OP-NJ-DRAW-FLOW-01/4p 引擎退出码 1 → 通过（引擎拒绝）"]
    artifacts.write_json(paths.run_result(M), {"results": rows})
    text = state_mod.render_report(M, {"OP-NJ-DRAW": "OP", "OP-NJ-CHI": "OP"})
    assert "## 问题：引擎退出码非 0" in text and "OP-NJ-DRAW-FLOW-01/4p 引擎退出码 1" in text
    assert "OP-NJ-CHI-POS-01/4p 引擎退出码" not in text


# ── 5. fan draft 步号误报 ────────────────────────────────────────────────

def test_render_groups_reports_written_step_number():
    from features.operation import cardgen
    cat = tc._catalog()
    hands = {s: [cat.value("1万")] * 2 for s in "ABCD"}
    node = cardgen.Node("A", {"take": "1万", "play": "1万", "power": ["出牌", "过"], "choose": "出牌"}, step=9)
    _, errors = cardgen.render_groups([[node]], hands, cat, turn={"cancel": False})
    assert errors == ["A 步9 自回合权限含「过」：能力 self_turn.cancel=false"]
    parsed = codec.parse_case_data(artifacts.read_text(KB10001 / "NJ-GANG-007.md"), cat)
    groups = cardgen.build_groups(parsed, cat, [])
    assert [n.step for g in groups for n in g] == [1, 2, 3, 4]


def test_scripted_rejects_multi_segment_card_instead_of_misnumbered_steps(tmp_path):
    from features.fan import scripted
    fixture = Path(__file__).resolve().parent / "fixtures" / "multi_segment_fan_card.md"
    text = fixture.read_text(encoding="utf-8")
    assert scripted.segment_names(text) == ["自摸", "点炮"]
    dst = tmp_path / "NJ-FAN-MULTI-SEG.md"
    dst.write_text(text)
    changed, errors = scripted.apply_card(dst, None, True)
    assert not changed and len(errors) == 1 and "须单段编排" in errors[0]
    assert "【自摸】" in errors[0] and "【点炮】" in errors[0]
    assert not any("步3" in e for e in errors)
