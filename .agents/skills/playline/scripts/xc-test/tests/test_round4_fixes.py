# -*- coding: utf-8 -*-
"""第 4 轮执行者问题回归。"""
from __future__ import annotations

from pathlib import Path

from features.operation import cardgen, reach
from tests.test_pipeline_flow import module  # noqa: F401  (fixture)


def _vals(cat, names: str) -> list[int]:
    return [cat.value(x) for x in names.split()]


LAN_13 = "3万 6万 9万 3条 6条 9条 3筒 6筒 9筒 东 西 北 中"


def test_lan_form_detected_from_catalog_suits():
    cat = cardgen.build_ctx("10001").catalog
    meta = reach.tile_meta(cat)
    tiles = _vals(cat, LAN_13 + " 南")
    assert not reach.is_win(tiles, 0, forms=("standard", "seven_pairs"), meta=meta)
    assert reach.is_win(tiles, 0, forms=("standard", "lan"), meta=meta)
    assert not reach.is_win(_vals(cat, LAN_13 + " 5万"), 0, forms=("lan",), meta=meta), "同门 147/258 混用不成星烂"
    assert not reach.is_win(tiles, 1, forms=("lan",), meta=meta), "有副露不成星烂"


def test_yaojiu_forms_and_rule_gating():
    cat = cardgen.build_ctx("10001").catalog
    meta = reach.tile_meta(cat)
    orphans = _vals(cat, "1万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板 1万")
    assert reach.is_win(orphans, 0, forms=("thirteen_orphans",), meta=meta)
    pair = _vals(cat, "1万 1万 9万 1条 9条 9条 东 南 西 北 中 中 发 白板")
    assert not reach.is_win(pair, 0, forms=("thirteen_orphans",), meta=meta)
    assert reach.is_win(pair, 0, forms=("yaojiu_pair",), meta=meta)
    hu = {"forms": ["standard", "yaojiu_pair"], "form_rules": {"yaojiu_pair": "shou_ti"}}
    assert reach.enabled_forms(hu, {"shou_ti": 0}) == ("standard",)
    assert reach.enabled_forms(hu, {"shou_ti": 2}) == ("standard", "yaojiu_pair")
    assert reach.enabled_forms(hu) == ("standard", "yaojiu_pair"), "无规则值不收窄（保守多报）"


# ── P2 / P3. 脚本番型卡：牌数守恒 + 胡张 / 手牌 / 组成与步骤对拍 ─────────────

FIX = Path(__file__).parent / "fixtures" / "round4"


def _fan_problems(text: str) -> list[str]:
    from features.fan import hooks as fan_hooks
    from tests.test_round1_pipeline import _game
    game = _game()
    sem = {"用例ID": "T-01", "模式": "无财神"}
    return fan_hooks.data_problems(text, sem, game, {}, lambda: game)


def test_scripted_fan_card_clean_has_no_problems():
    from features.fan import scripted
    from tests.test_round1_pipeline import _game
    assert _fan_problems((FIX / "scripted_fan_play_win.md").read_text(encoding="utf-8")) == []
    assert scripted.card_problems((FIX / "scripted_fan_kong.md").read_text(encoding="utf-8"), _game()) == []


def test_scripted_fan_conservation_reported_at_data_check():
    text = (FIX / "scripted_fan_play_win.md").read_text(encoding="utf-8").replace(
        "B：1万×2 2万", "B：1万×3 2万", 1)
    assert any(p.startswith("牌数守恒") and "1万×5" in p for p in _fan_problems(text))


def test_scripted_fan_win_tile_cross_checked_with_steps():
    text = (FIX / "scripted_fan_play_win.md").read_text(encoding="utf-8")
    probs = _fan_problems(text.replace("胡张：西", "胡张：白板"))
    assert any("胡张 白板" in p and "出牌即胡末张 play 为 西" in p for p in probs)
    kong = (FIX / "scripted_fan_kong.md").read_text(encoding="utf-8")
    probs = _fan_problems(kong.replace("胡张：5万", "胡张：1条"))
    assert any("胡张 1条" in p and "胡行 take 为 5万" in p for p in probs)


def test_scripted_fan_hand_and_composition_cross_checked():
    kong = (FIX / "scripted_fan_kong.md").read_text(encoding="utf-8")
    # 篡改组成左侧暗手（终局摘要）
    probs = _fan_problems(kong.replace(
        "组成：胡牌 123条 + 456条 + 5万×2", "组成：胡牌 123条 + 456条 + 5万 + 6万"))
    assert any("终局组成暗手" in p and "终局暗手" in p for p in probs)
    probs = _fan_problems(kong.replace("| 2万×4 + 1万×4", "| 2万×4 + 3万×4"))
    assert any("组成副露部分" in p for p in probs)
    play = (FIX / "scripted_fan_play_win.md").read_text(encoding="utf-8")
    probs = _fan_problems(play.replace("出牌即胡 东 + 南", "出牌即胡 南 + 南"))
    assert any("打出顺序不一致" in p for p in probs)


# ── P6 / P7. 过期提示给下一步命令；fixture 只作废内容变了的用例的旧结果 ─────────

def test_rewalk_hint_sequence():
    from core.pipeline import gates
    hint = gates.rewalk("m", "S", "C", "data")
    assert hint == ("下一步：data --module m --case C --render → limits --module m --case C --results <json> → "
                    "check --module m → fixtures --module m --stage S → run --module m --stage S --case C")
    assert "limits" not in gates.rewalk("m", "S", "C", "data", kb=True)
    assert gates.rewalk("m", "S", "C", "fixtures").startswith("下一步：fixtures --module m --stage S")


def test_invalidate_cases_keeps_unaffected_results(module):
    from core.pipeline import state as state_mod
    from tests.test_pipeline_flow import M
    doc = state_mod.load(M)
    for cid in ("A", "B"):
        state_mod.record_case(doc, case_id=cid, stage_id="S", ok=True, so="s", formal=True, live_run=True, players=4)
    state_mod.settle_stage(doc, "S", ["A", "B"], [4])
    doc["stages"]["S"]["fix_attempt"] = 1
    state_mod.save(M, doc)
    assert state_mod.invalidate_cases(M, "S", ["A"], ["A", "B"], [4], "fixture 已变") == ["A"]
    doc = state_mod.load(M)
    assert state_mod.case_exec(doc, "A") == "not_run" and doc["cases"]["A"]["invalidated"] == "fixture 已变"
    assert state_mod.case_exec(doc, "B") == "passed", "未命中卡结果保留"
    assert doc["stages"]["S"]["exec"] == "not_run" and doc["stages"]["S"]["fix_attempt"] == 1


def test_fixtures_refresh_status_fixture_ready_without_full_check(module, monkeypatch):
    """fixtures 成功后就地刷新 status.fixture_ready，避免 --no-check 后 run 仍拒。"""
    from core import artifacts, paths
    from core.pipeline import data as data_mod
    from core.pipeline import flow
    from tests.test_pipeline_flow import M, test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    stages = status.setdefault("stages", {})
    row = stages.setdefault("OP-NJ-DRAW", {})
    row["data_ready"] = "pass"
    row["fixture_ready"] = "fail"
    row["design"] = "specified"
    artifacts.write_json(paths.status_path(M), status)
    hands = [{"seat": i, "cards": [1, 2, 3]} for i in range(4)]
    monkeypatch.setattr(data_mod, "encode", lambda m, b, c, n: (
        {"initial_data": {"player_hands": hands, "wall": [4, 5]}},
        {"assertion_profile": c["assertion_profile"],
         "actions": [{"step": 0, "action_items": [{"seat": 0, "power": [1]}]}]}))
    flow.fixtures(M, "OP-NJ-DRAW")
    st = (artifacts.read_json(paths.status_path(M)).get("stages") or {}).get("OP-NJ-DRAW") or {}
    assert st.get("fixture_ready") == "pass", st


def test_fixtures_reencode_resets_only_changed_cases(module, monkeypatch):
    from core.pipeline import data as data_mod
    from core.pipeline import flow
    from core.pipeline import state as state_mod
    from tests.test_pipeline_flow import M, test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    flow.record(M, "OP-NJ-DRAW", [{"case_id": "OP-NJ-DRAW-FLOW-01", "players": 4, "result": "pass",
                                   "so": "f.so", "formal_so": True, "live_run": True}])
    rep = flow.fixtures(M, "OP-NJ-DRAW")
    assert not rep["OP-NJ-DRAW-FLOW-01"].get("exec_reset")
    assert state_mod.case_exec(state_mod.load(M), "OP-NJ-DRAW-FLOW-01") == "passed", "fixture 未变保留结果"
    hands = [{"seat": i, "cards": [1, 2, 3]} for i in range(4)]
    monkeypatch.setattr(data_mod, "encode", lambda m, b, c, n: (
        {"initial_data": {"player_hands": hands, "wall": [4, 6]}},
        {"assertion_profile": c["assertion_profile"], "actions": [{"step": 0, "action_items": [{"seat": 0}]}]}))
    rep = flow.fixtures(M, "OP-NJ-DRAW")
    assert rep["OP-NJ-DRAW-FLOW-01"]["exec_reset"] is True
    doc = state_mod.load(M)
    assert state_mod.case_exec(doc, "OP-NJ-DRAW-FLOW-01") == "not_run"
    assert state_mod.stage_exec(doc, "OP-NJ-DRAW") == "not_run"


# ── P9. 知识库行 REQ_ID 可挂任一 in 需求（含派生），覆盖统计计入 ─────────────

def test_kb_row_may_hang_derived_requirement(module):
    from core import artifacts, paths
    from core.pipeline import flow
    from tests.test_pipeline_flow import BASELINE_DRAW, CASES, M, write_cases, write_reqs, REQS
    kb = ("| %s | 基座 | in | %%s | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — | — |"
          % (BASELINE_DRAW, BASELINE_DRAW))
    write_cases(CASES + [kb % "REQ-OP-NJ-DRAW-01"])
    flow.check(M)
    items = artifacts.read_json(paths.layer_check(M, "4-case"))["items"]
    assert not [i for i in items if i["id"] == BASELINE_DRAW and i["status"] == "fail"], items
    cov = artifacts.read_json(paths.coverage_path(M))
    row = next(r for r in cov["rows"] if r["req_id"] == "REQ-OP-NJ-DRAW-01" and r["dimension"] == "FLOW")
    assert {c["case_id"] for c in row["cases"]} == {"OP-NJ-DRAW-FLOW-01", BASELINE_DRAW}, "知识库行计入派生需求覆盖"
    write_reqs(REQS[:1] + [REQS[1].replace("| in |", "| waived |")])
    write_cases(CASES[:1] + [kb % "REQ-OP-NJ-CHI-01"])
    flow.check(M)
    items = artifacts.read_json(paths.layer_check(M, "4-case"))["items"]
    assert any(i["id"] == BASELINE_DRAW and i["rule"] == "req" and "只挂 in 需求" in i["detail"] for i in items)


# ── P11. 模块测试取值叠键未在卡内再声明 → config_override info（2-common）──────

def test_module_test_values_undeclared_on_kb_card_info(module, monkeypatch):
    from core.pipeline import data as data_mod
    from core.pipeline import gates
    from tests.test_pipeline_flow import M
    monkeypatch.setattr(data_mod, "config_overrides", lambda m, c: ["chi_pai=1（默认 0）"])
    items = gates.config_override_items(gates.Ctx(M), "KB-OP", [{"case_id": "A"}, {"case_id": "B"}])
    assert [i["status"] for i in items] == ["info"]
    assert items[0]["rule"] == "config_override"
    assert "2-common" in items[0]["detail"] and "A、B" in items[0]["detail"]


# ── P12. 窗口断言 bit 摘要不进 expect → 校验报「未生效」 ─────────────────────────

def test_window_assertion_field_reported_inert():
    from core import paths as p
    from features.operation import hooks as op_hooks
    from tests.kb_env import HAS_42320
    import pytest
    if not HAS_42320:
        pytest.skip("live KB 无基座 42320（base-only 预期）")
    text = (p.KB_ROOT / "42320" / "operation" / "data" / "GD-CHI-005.md").read_text(encoding="utf-8")
    assert "窗口断言" in text and op_hooks.inert_fields(text) == ["窗口断言"]
    assert op_hooks.inert_fields(text.replace("| 窗口断言 |", "| 其他 |")) == []
    assert op_hooks.INERT_FIELDS == ("窗口断言",)
    from tests.test_round1_pipeline import _game
    from features.operation import codec
    parsed = codec.parse_case_data(text, _game().catalog)
    _, expect = codec.encode_case("T", "t", "吃", "none", "正确用例", parsed, _game(), base="42320", format_sha256={})
    assert "bit" not in str(expect) and "窗口断言" not in str(expect), "bit 摘要不进 expect"


def test_inert_field_gate_reports_not_effective(module):
    from core import artifacts, paths as p
    from core.pipeline import gates
    from tests.kb_env import HAS_42320
    from tests.test_pipeline_flow import M
    import pytest
    if not HAS_42320:
        pytest.skip("live KB 无基座 42320（base-only 预期）")
    text = (p.KB_ROOT / "42320" / "operation" / "data" / "GD-CHI-005.md").read_text(encoding="utf-8")
    for cid in ("X-01", "X-02"):
        artifacts.write_text(p.case_scenario(M, "OP-NJ-DRAW", cid), text)
    cases = [{"case_id": "X-01"}, {"case_id": "X-02"}]
    [item] = gates.inert_field_items(gates.Ctx(M), "OP-NJ-DRAW", cases)
    assert item["status"] == "info" and item["rule"] == "inert_field"
    assert "「窗口断言」未生效" in item["detail"] and "X-01、X-02" in item["detail"]
    check = gates._check("data_ready", "S", [item], [])
    assert check["status"] == "pass" and check["items"] == [item], "info 留在明细、不挡闸"
