# -*- coding: utf-8 -*-
"""42355 验证暴露问题的回归：FLOW 断言 / 按阶阻断 / 配置合并 / 补牌 unsupported / 胡窗 / blocked 记录等。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import tests.test_codec as tc
from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import docs, flow, gates, ladder_list, state as state_mod
from execution import compare as compare_mod
from execution.backend import ExecutionResult
from features.operation import codec, reach
from tests.test_pipeline_flow import CASES, M, REQS, _spec, items, write_cases, write_reqs
from tests.test_pipeline_flow import module  # noqa: F401  (fixture)

KB10001 = paths.KB_ROOT / "10001" / "operation" / "data"


def _encode(text: str, ctx=None, profile: str = "window"):
    ctx = ctx or tc._ctx(tc._catalog())
    parsed = codec.parse_case_data(text, ctx.catalog)
    return codec.encode_case("T-01", "t", "draw", "none", "正确用例", parsed, ctx, base="10001",
                             assertion_profile=profile)


def _trace(expect: dict) -> dict:
    """按 expect 造一份「引擎如实回报」的 traceRounds。"""
    rounds = []
    for step in expect["actions"]:
        players = []
        for item in step["action_items"]:
            ops = ([{"actionType": item["power"][0] if item["power"] else 1, "cardValues": item["card_values"],
                     "result": "success"}] if item["card_values"] else [])
            powers = [{"actionType": p, "cardGroups": [{"cardValues": g} for g in item.get(str(p)) or []]}
                      for p in item["power"]]
            players.append({"seat": item["seat"], "powers": powers, "operations": ops})
        rounds.append({"step": step["step"], "players": players})
    return {"success": True, "endType": 0, "traceRounds": rounds}


# ── P1 FLOW expect ───────────────────────────────────────────────────────

def test_flow_case_asserts_draw_play_sequence():
    scenario, expect = _encode(artifacts.read_text(KB10001 / "NJ-DRAW-001.md"))
    assert len(expect["actions"]) == 4
    for step in expect["actions"]:
        actor = [i for i in step["action_items"] if i["power"]]
        assert len(step["action_items"]) == 4 and len(actor) == 1 and actor[0]["power"] == [codec.PLAY]
    trace = _trace(expect)
    assert compare_mod.compare("window", expect, trace)["status"] == "pass"
    trace["traceRounds"][1]["players"][3]["powers"] = [{"actionType": codec.HU}, {"actionType": codec.CANCEL}]
    res = compare_mod.compare("window", expect, trace)
    assert res["status"] == "fail" and res["diffs"][0]["kind"] == "power"


def test_window_case_keeps_window_only_expect():
    _, expect = _encode(artifacts.read_text(KB10001 / "NJ-CHI-001.md"))
    assert all(any(codec.CHOW in i["power"] or i["power"] == [] for i in s["action_items"])
               for s in expect["actions"])


def test_empty_window_expect_fails_quality():
    probs = data_mod.fixture_quality({"initial_data": {"player_hands": [{"seat": i, "cards": [1]} for i in range(4)],
                                                       "wall": [2]}},
                                     {"assertion_profile": "window", "actions": []}, 4, "window")
    assert any("expect.actions 为空" in p for p in probs)


# ── P7 配置变更 ───────────────────────────────────────────────────────────

CONFIG = ("\n## 配置变更\n\n| 配置项 | 默认值 | 选用值 | 变更原因 | 影响 | 验证点 |\n"
          "| --- | --- | --- | --- | --- | --- |\n| chi_pai | false | true | 开吃 | 吃 | 吃窗 |\n")


def _with_config(text: str, block: str = CONFIG) -> str:
    return text.replace("\n## 4 人", block + "\n## 4 人", 1)


def test_case_config_changes_merged_into_rule():
    import json
    from dataclasses import replace
    ctx = replace(tc._ctx(tc._catalog()), rule={"chi_pai": 0, "drawn_cnt": 20})
    scenario, _ = _encode(_with_config(artifacts.read_text(KB10001 / "NJ-CHI-001.md")), ctx)
    assert json.loads(scenario["rule"]) == {"chi_pai": 1, "drawn_cnt": 20}
    with pytest.raises(codec.EncodeError, match="不在模块规则键"):
        _encode(_with_config(artifacts.read_text(KB10001 / "NJ-CHI-001.md"),
                             CONFIG.replace("| chi_pai |", "| no_such |")), ctx)


# ── P4 杠后选补牌 ─────────────────────────────────────────────────────────

def test_gang_draw_choice_marks_unsupported_not_pass():
    from dataclasses import replace
    from core.pipeline import run as run_mod
    text = artifacts.read_text(KB10001 / "NJ-GANG-005.md")
    _, plain = _encode(text)
    assert "unsupported" not in plain
    ctx = replace(tc._ctx(tc._catalog()), game_def={"capabilities": {"kong": {"draw": {"from": "tail", "choose": True}}}})
    _, expect = _encode(text, ctx)
    assert expect["unsupported"][0]["kind"] == "gang_draw_choice"
    trace = _trace(expect)
    assert compare_mod.compare("window", plain, trace)["status"] == "pass"
    assert compare_mod.compare("window", expect, trace)["status"] == "inconclusive"
    verdict, _ = run_mod.judge("window", expect, ExecutionResult("T-01", "executed", raw=trace))
    assert verdict == "blocked"
    _, draw = _encode(artifacts.read_text(KB10001 / "NJ-DRAW-001.md"), ctx)
    assert "unsupported" not in draw, "无杠用例不受影响"


# ── P10 非预期胡窗 ────────────────────────────────────────────────────────

SEVEN_PAIRS_D = "D：8万×2 9万×2 8条×2 9条×2 8筒×2 9筒×2 东"


def _draw_with_d(hand: str) -> str:
    text = artifacts.read_text(KB10001 / "NJ-DRAW-001.md")
    lines = [hand if ln.startswith("D：") else ln for ln in text.splitlines()]
    return "\n".join(lines) + "\n"


def test_unexpected_hu_window_detects_seven_pairs_tenpai():
    cat = tc._catalog()
    parsed = codec.parse_case_data(_draw_with_d(SEVEN_PAIRS_D), cat)
    assert reach.unexpected_hu(parsed, cat) == [], "标准型下不成胡"
    probs = reach.unexpected_hu(parsed, cat, forms=("standard", "seven_pairs"))
    assert probs and "D 暗手 + 东" in probs[0]
    clean = codec.parse_case_data(_draw_with_d("D：8万×2 9万×2 8条×2 9条×2 5筒 8筒×2 9筒 东"), cat)
    assert reach.unexpected_hu(clean, cat, forms=("standard", "seven_pairs")) == []


def test_declared_hu_window_is_not_flagged():
    assert reach.is_win([17, 17, 18, 19, 20], 3)
    assert not reach.is_win([17, 17, 18, 19, 21], 3)
    assert reach.is_win([17, 17, 18, 18, 19, 19, 20, 20, 21, 21, 22, 22, 23, 23], 0, forms=("seven_pairs",))
    assert reach.is_win([17, 18, 19, 20, 83], 1, joker=83, pool=list(range(17, 26)))


def test_check_data_reports_unexpected_hu_with_game_def_forms(module):  # noqa: F811
    _spec()
    flow.data_draft(M, "OP-NJ-DRAW-FLOW-01")
    c = {**gates.Ctx(M).cases_by_id["OP-NJ-DRAW-FLOW-01"], "assertion_profile": "window"}
    p = paths.case_scenario(M, "OP-NJ-DRAW", "OP-NJ-DRAW-FLOW-01")
    parsed = codec.parse_case_data(artifacts.read_text(p), tc._catalog())
    if reach.unexpected_hu(parsed, tc._catalog(), forms=("standard", "seven_pairs")) == []:
        pytest.skip("基准例牌面已无七对听")
    from tests.test_pipeline_flow import BASE
    assert data_mod.check_data(M, BASE, c, [4]) == []
    artifacts.write_yaml(paths.sources(M, "assets.yaml"),
                         {"game_def": {"capabilities": {"hu": {"forms": ["standard", "seven_pairs"]}}}})
    assert any("非预期胡窗" in x for x in data_mod.check_data(M, BASE, c, [4]))


# ── P2 case_ready 按阶阻断 ────────────────────────────────────────────────

def _fan_rows():
    st = {s["id"]: s for s in ladder_list.build_ladder()["stages"]}["FAN-NJ-PINGHU"]
    dims = ",".join(st.get("dimensions") or ["POS"])
    req = "| REQ-FAN-NJ-PINGHU-01 | 番型 | FAN-NJ-PINGHU | %s | %s | 平胡 | 平胡 | — | %s | hld_fan §1 | in |" % (
        st.get("class_id"), st.get("subclass_id") or "—", dims)
    case = ("| FAN-NJ-PINGHU-POS-01 | REQ-FAN-NJ-PINGHU-01 | 番型 | FAN-NJ-PINGHU | 是 | 平胡自摸 | — | POS | — "
            "| new | — | 无 |")
    return req, case


def test_missing_baseline_blocks_only_stage_and_downstream(module):  # noqa: F811
    req, case = _fan_rows()
    write_reqs(REQS + [req])
    write_cases(CASES + [case])
    out = flow.check(M)
    case_check = artifacts.read_json(paths.layer_check(M, "4-case"))
    assert out["gates"]["case_ready"] == "fail"
    assert out["gates"]["plan_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "5-plan"))
    assert list(case_check["blocked_stages"]) == ["FAN-NJ-PINGHU"]
    assert out["stages"]["FAN-NJ-PINGHU"]["blocked"] and "blocked" not in out["stages"]["OP-NJ-CHI"]
    written = flow.draft(M)
    assert written and not any("FAN-NJ-PINGHU" in w for w in written)
    with pytest.raises(flow.FlowError, match="case_ready"):
        flow.draft(M, ["FAN-NJ-PINGHU"])
    assert "case_ready 阻断" in artifacts.read_text(paths.plan_md(M))


def test_module_level_case_failure_still_blocks_plan(module):  # noqa: F811
    write_cases(CASES + [CASES[0]])
    out = flow.check(M)
    assert out["gates"]["plan_ready"] == "fail"


# ── P8 kb_ref 限基座 ──────────────────────────────────────────────────────

def test_kb_ref_must_belong_to_module_base(module):  # noqa: F811
    rows = list(CASES)
    rows[2] = rows[2].replace("| NJ-CHI-011 |", "| NOPE-CHI-999 |")
    write_cases(rows)
    flow.check(M)
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    row = next(i for i in check["items"] if i["rule"] == "kb_ref")
    assert "不在 kb-catalog" in row["detail"] or "不在本模块基座" in row["detail"]


# ── P5 record blocked ────────────────────────────────────────────────────

def test_record_blocked_before_ready_writes_state(module):  # noqa: F811
    flow.check(M)
    with pytest.raises(flow.FlowError, match="reason"):
        flow.record(M, "OP-NJ-DRAW", [{"case_id": "OP-NJ-DRAW-FLOW-01", "players": 4, "result": "blocked"}])
    with pytest.raises(flow.FlowError, match="只能记 blocked"):
        flow.record(M, "OP-NJ-DRAW", [{"case_id": "OP-NJ-DRAW-FLOW-01", "players": 4, "result": "pass",
                                       "so": "x", "formal_so": True, "live_run": True}])
    out = flow.record(M, "OP-NJ-DRAW", [{"case_id": "OP-NJ-DRAW-FLOW-01", "players": 4, "result": "blocked",
                                         "reason": "人审未完成"}])
    assert out["exec"] == "blocked"
    doc = state_mod.load(M)
    assert doc["cases"]["OP-NJ-DRAW-FLOW-01"]["exec"] == "blocked"
    assert paths.state_path(M).is_file()
    assert "人审未完成" in artifacts.read_text(paths.run_report(M))


# ── P6 / P12 / P13 / P14 / P15 / P16 / P17 ──────────────────────────────

def test_draft_skips_waived_stage(module):  # noqa: F811
    req, _ = _fan_rows()
    write_reqs(REQS + [req.replace("| hld_fan §1 | in |", "| hld_fan 无此番 | waived |")])
    out = flow.check(M)
    assert out["stages"]["FAN-NJ-PINGHU"]["design"] == "waived", out["gates"]
    written = flow.draft(M)
    assert written and not paths.stage_index(M, "FAN-NJ-PINGHU").exists()
    with pytest.raises(flow.FlowError, match="waived"):
        flow.draft(M, ["FAN-NJ-PINGHU"])


def test_check_prunes_orphan_runtime_and_empty_fixtures_pending(module):  # noqa: F811
    artifacts.write_json(paths.runtime_stage(M, "FAN-NJ-PINGHU", "check.json"), {})
    flow.check(M)
    assert not paths.runtime_stage(M, "FAN-NJ-PINGHU").exists()
    assert artifacts.read_json(paths.fixtures_runtime(M, "check.json"))["status"] == "pending"


def test_waived_order_is_stable(module):  # noqa: F811
    req, _ = _fan_rows()
    write_reqs(REQS + [req.replace("| hld_fan §1 | in |", "| hld_fan 无此番 | waived |"),
                       "| REQ-OP-NJ-TING-01 | 操作 | OP-NJ-TING | main-chain | — | 报听 | 无 | — | POS | 无报听 | waived |"])
    a = list(flow.check(M)["stages"])
    b = list(flow.check(M)["stages"])
    assert a == b


def test_draft_change_rows_split_by_semicolon():
    ctx = SimpleNamespace(stage=lambda sid: {"must_see": "x", "forbid": "y",
                                             "change": "手牌：对子 → 暗刻；动作：碰 → 直杠+补牌；起点：基准例"})
    c = {"case_id": "OP-NJ-X-POS-01", "req_id": "R", "stage_id": "OP-NJ-X", "anchor": True, "dimension": "POS",
         "based_on": "", "kb_ref": "", "type": "OP", "name": "n"}
    md = flow.draft_case_md(ctx, c)
    assert "| 手牌 | 对子 | 暗刻 | 阶梯清单 |" in md
    assert "| 动作 | 碰 | 直杠+补牌 | 阶梯清单 |" in md
    assert "| 起点 | — | 基准例 | 阶梯清单 |" in md


def test_plans_point_data_ready_to_fixtures_without_review(module):  # noqa: F811
    _spec()
    flow.data_draft(M, "OP-NJ-DRAW-FLOW-01")
    ci = docs.read_case_index(paths.case_index(M, "OP-NJ-DRAW", "OP-NJ-DRAW-FLOW-01"))
    flow.limits(M, "OP-NJ-DRAW-FLOW-01", {"items": [{"kind": "必须", "item": x, "status": "pass", "evidence": "e"}
                                                    for x in ci["must"]]
                                          + [{"kind": "禁止", "item": x, "status": "pass", "evidence": "e"}
                                             for x in ci["forbid"]]})
    out = flow.check(M)
    assert out["stages"]["OP-NJ-DRAW"]["data_ready"] == "pass"
    plan = artifacts.read_text(paths.plan_md(M))
    assert "fixtures --stage OP-NJ-DRAW" in plan and "人审" not in plan
    flow.report(M)
    verify = artifacts.read_text(paths.verify_dir(M) / "PLAN.md")
    assert "待编码" in verify and "人审" not in verify


def test_case_config_refs_must_exist(module):  # noqa: F811
    _spec()
    p = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")
    artifacts.write_text(p, artifacts.read_text(p).replace("| 配置引用 | — |", "| 配置引用 | CFG-nope |"))
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    assert ("OP-NJ-CHI-POS-01", "config") in items(sc["gates"]["spec_ready"])


# ── P3 预检通道 ───────────────────────────────────────────────────────────

def test_diagnose_channel_needs_data_ready_and_never_writes_state(module, monkeypatch):  # noqa: F811
    from core.pipeline import run as run_mod
    from tests.test_pipeline_flow import _FakeEngine
    _spec()
    with pytest.raises(flow.FlowError, match="data_ready"):
        flow.diagnose_fixtures(M, "OP-NJ-DRAW")
    flow.data_draft(M, "OP-NJ-DRAW-FLOW-01")
    ci = docs.read_case_index(paths.case_index(M, "OP-NJ-DRAW", "OP-NJ-DRAW-FLOW-01"))
    flow.limits(M, "OP-NJ-DRAW-FLOW-01", {"items": [{"kind": "必须", "item": x, "status": "pass", "evidence": "e"}
                                                    for x in ci["must"]]
                                          + [{"kind": "禁止", "item": x, "status": "pass", "evidence": "e"}
                                             for x in ci["forbid"]]})
    flow.check(M)
    monkeypatch.setattr(data_mod, "encode", lambda m, b, c, n: (
        {"id": c["case_id"], "initial_data": {"player_hands": [{"seat": i, "cards": [1]} for i in range(4)],
                                              "wall": [2]}},
        {"assertion_profile": c["assertion_profile"], "actions": [{"step": 0, "action_items": []}]}))
    rep = flow.diagnose_fixtures(M, "OP-NJ-DRAW")
    assert rep["OP-NJ-DRAW-FLOW-01/4p"]["status"] == "generated"
    assert not paths.fixtures_index(M).exists()
    monkeypatch.setattr(run_mod, "_so", lambda *a, **k: {"status": "ok", "source": "4code", "path": "/x/lib.so", "debug": True, "gate_eligible": True})
    monkeypatch.setattr(run_mod, "_proto", lambda *a: paths.ROOT / "scenario.proto")
    monkeypatch.setattr(run_mod.compare_mod, "compare", lambda profile, expect, raw, **_: {"status": "pass"})
    out = run_mod.diagnose(M, "OP-NJ-DRAW", backend=_FakeEngine())
    assert out["rows"][0]["result"] == "pass" and out["rows"][0]["counts_as_evidence"] is False
    assert not paths.state_path(M).exists() and not paths.run_result(M).exists()
    assert (paths.diagnostics_dir(M) / "run-result.json").is_file()


# ── P9 sources --init ────────────────────────────────────────────────────

def test_init_modes_from_game_def_wildcard_config(tmp_path, monkeypatch):
    from core import module as module_mod
    monkeypatch.setattr(paths, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(paths, "XTEMP", tmp_path / "xt")
    artifacts.write_yaml(tmp_path / "assets/games/4p/77355.yaml", {
        "identity": {"players": 4},
        "capabilities": {"wildcard": {"type": "fixed",
                                      "config": {"key": "wan_fa_mo_shi", "modes": {"none": 3, "fixed": 0}}}}})
    # 兼容：仅有 Agent 结构化 yaml 时仍可读默认值
    artifacts.write_yaml(paths.module_dir("77355") / "contract/runtime/config_spec.yaml",
                         {"items": [{"key": "wan_fa_mo_shi", "default": 0}]})
    modes, source = module_mod._game_def_modes("77355", 4)
    assert modes == ["fixed", "none"] and "wan_fa_mo_shi" in source
    artifacts.write_yaml(tmp_path / "assets/games/4p/77356.yaml", {"identity": {"players": 4},
                                                                   "capabilities": {"wildcard": {"type": "none"}}})
    assert module_mod._game_def_modes("77356", 4)[0] == ["none"]
    artifacts.write_yaml(tmp_path / "assets/games/4p/77357.yaml", {"identity": {"players": 4},
                                                                   "capabilities": {"wildcard": {"type": "fixed"}}})
    assert module_mod._game_def_modes("77357", 4)[0] == []


def test_panel_config_keys_default_from_hld_config(tmp_path, monkeypatch):
    from adapters import arch as arch_adapter
    from core import module as module_mod
    monkeypatch.setattr(paths, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(paths, "XTEMP", tmp_path / "xt")
    arch = paths.module_dir("77358") / "contract"
    artifacts.write_text(arch / "hld_config.md", "\n".join([
        "# cfg",
        "",
        "| 原卡 ID | JSON 字段名 | 类型 | 合法取值 | 默认 | 说明 | 作用域 | key 依据 | 代码字段 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| `R-WILD-01` | `wan_fa_mo_shi` | int8 | 0=飞小鸡 / 3=硬麻将 | 0 | 玩法模式 | both | 玩法模式 | wan_fa_mo_shi |",
        "| `R-CHI-01` | `chi_pai` | bool | true / false | false | 吃牌 | both | 吃牌 | chi_pai |",
        "",
    ]))
    keys = arch_adapter.panel_config_keys(arch)
    assert [k.key for k in keys] == ["wan_fa_mo_shi", "chi_pai"]
    assert keys[0].default == "0" and keys[0].options.get("0") == "飞小鸡"
    assert keys[0].source_cards == ["R-WILD-01"]
    assert arch_adapter.panel_config_default(arch, "wan_fa_mo_shi") == "0"
    artifacts.write_yaml(tmp_path / "assets/games/4p/77358.yaml", {
        "identity": {"players": 4},
        "capabilities": {"wildcard": {"type": "fixed",
                                      "config": {"key": "wan_fa_mo_shi", "modes": {"none": 3, "fixed": 0}}}}})
    modes, source = module_mod._game_def_modes("77358", 4)
    assert modes == ["fixed", "none"] and "默认 0" in source
    # Agent 覆盖：同 key 以 config_spec 为准
    artifacts.write_yaml(arch / "runtime/config_spec.yaml",
                         {"items": [{"key": "wan_fa_mo_shi", "default": 3, "name": "硬麻将"}]})
    assert arch_adapter.panel_config_default(arch, "wan_fa_mo_shi") == "3"
    assert arch_adapter.panel_config_default(arch, "chi_pai") == "false"


def test_cai_shen_modes_vs_game_def_require_note_on_narrow(tmp_path, monkeypatch):
    """有财神游戏：收窄须 note；多报未声明模式红；全集无需 note。"""
    from core import module as module_mod
    monkeypatch.setattr(paths, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(paths, "XTEMP", tmp_path / "xt")
    artifacts.write_yaml(tmp_path / "assets/games/4p/77359.yaml", {
        "identity": {"players": 4},
        "capabilities": {"wildcard": {"type": "fixed",
                                      "config": {"key": "wan_fa_mo_shi",
                                                 "modes": {"none": 3, "fixed": 0}}}}})
    path = tmp_path / "test-config.yaml"
    base = {"schema_version": "xflow-test-module", "module": "77359",
            "features": {"operation": True}, "players": [4]}

    with pytest.raises(module_mod.InputError, match="cai_shen_modes_note"):
        module_mod._validate_test_config(
            "77359", {**base, "cai_shen_modes": ["none"]}, path)

    module_mod._validate_test_config(
        "77359",
        {**base, "cai_shen_modes": ["none"],
         "cai_shen_modes_note": "本轮只测硬麻将；人确认"},
        path)

    with pytest.raises(module_mod.InputError, match="未声明模式"):
        module_mod._validate_test_config(
            "77359", {**base, "cai_shen_modes": ["fixed", "none", "flip"]}, path)

    module_mod._validate_test_config(
        "77359", {**base, "cai_shen_modes": ["fixed", "none"]}, path)
