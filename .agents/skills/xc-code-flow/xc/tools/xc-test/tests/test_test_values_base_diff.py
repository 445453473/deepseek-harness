# -*- coding: utf-8 -*-
"""D27 模块测试取值（`_common/config.md` 测试取值列）与 D28 `3-req/base-diff.md`。"""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import docs, flow, gates
from tests.test_pipeline_flow import BASELINE_DRAW, COMMON, M, items
from tests.test_pipeline_flow import module  # noqa: F401  (fixture)
from tests.test_kb_scope import KB_DRAW, _kb_setup

CFG_HEAD = ("| ID | key | 含义 | 取值 | 默认 | 测试取值 | 影响类型 | 来源 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n")


def _config(*rows: str) -> None:
    artifacts.write_text(paths.common_md(M, "config"), CFG_HEAD + "\n".join(rows) + "\n")


def _assets(rules: dict, caps: dict | None = None) -> None:
    artifacts.write_yaml(paths.sources(M, "assets.yaml"),
                         {"status": "ok", "rules": rules, "game_def": {"capabilities": caps or {}}})


def _req_items():
    flow.check(M)
    return items(artifacts.read_json(paths.layer_check(M, "2-common")))


# ── 测试取值 ──────────────────────────────────────────────────────────────

def test_config_value_and_problems():
    assert docs.config_value("true") == 1 and docs.config_value("关") == 0 and docs.config_value("16") == 16
    with pytest.raises(ValueError):
        docs.config_value("abc")
    row = {"key": "sw", "取值": "true / false", "测试取值": "true"}
    assert docs.test_value_problems(row, {"sw": 0}) == []
    assert "不在模块规则" in docs.test_value_problems({**row, "key": "nope"}, {"sw": 0})[0]
    assert "非法" in docs.test_value_problems({**row, "测试取值": "maybe"}, {"sw": 0})[0]
    assert "不在取值" in docs.test_value_problems({"key": "m", "取值": "-1 / 4 / 8", "测试取值": "5"}, {"m": 0})[0]
    assert docs.test_value_problems({"key": "b", "取值": "≥0", "测试取值": "3"}, {"b": 1}) == []
    assert "模式轴" in docs.test_value_problems({**row, "key": "mode"}, {"mode": 0}, mode_key="mode")[0]


def test_test_values_empty_dash_not_applied(module):
    _config("| CFG-sw | sw | 开关 | true / false | false | true | 操作 | s |",
            "| CFG-n | n | 数 | ≥0 | 1 | — | 操作 | s |")
    assert data_mod.module_test_values(M) == {"sw": 1}
    assert data_mod.test_values_sha(M)


def test_test_values_filtered_by_affected_type(module):
    _config("| CFG-op | op | 仅操作 | true / false | false | true | OP | s |",
            "| CFG-fan | fn | 仅番型 | true / false | false | true | 番型 | s |",
            "| CFG-all | al | 全部 | true / false | false | true | — | s |")
    assert data_mod.module_test_values(M, "OP") == {"op": 1, "al": 1}
    assert data_mod.module_test_values(M, "FAN") == {"fn": 1, "al": 1}
    assert data_mod.module_test_values(M) == {"op": 1, "fn": 1, "al": 1}
    assert data_mod.test_values_sha(M, "OP") != data_mod.test_values_sha(M, "FAN")


def test_req_ready_checks_test_values(module):
    _assets({"sw": 0, "mode": 0}, {"wildcard": {"config": {"key": "mode", "modes": {"none": 3}}}})
    _config("| CFG-sw | sw | 开关 | true / false | false | true | 操作 | s |",
            "| CFG-x | x | 缺键 | true / false | false | true | 操作 | s |",
            "| CFG-mode | mode | 模式 | 0 / 3 | 0 | 3 | 操作 | s |",
            "| CFG-bad | sw | 越界 | true / false | false | 7 | 操作 | s |")
    got = _req_items()
    assert ("CFG-sw", "test_value") not in got
    assert {("CFG-x", "test_value"), ("CFG-mode", "test_value"), ("CFG-bad", "test_value")} <= got


def test_config_md_requires_test_value_column(module):
    artifacts.write_text(paths.common_md(M, "config"), COMMON["config"].replace("| 测试取值 ", "").replace(
        "| — | 操作", "| 操作").replace("| --- | --- | --- | --- | --- | --- | --- | --- |",
                                      "| --- | --- | --- | --- | --- | --- | --- |"))
    assert any("测试取值" in d for d in docs.read_common(M)["problems"])


@dataclasses.dataclass(frozen=True)
class _Game:
    rule: dict


def test_rule_overlay_chain(module, monkeypatch):
    """模块规则 ← 测试取值 ← 规则包 case_config ← 卡配置变更；模式轴随后由 for_mode 写入。"""
    from core import sources
    from features.operation import codec
    from features.shared import game_ctx

    _config("| CFG-a | a | A | ≥0 | 0 | 1 | 操作 | s |",
            "| CFG-b | b | B | ≥0 | 0 | 2 | 操作 | s |",
            "| CFG-c | c | C | ≥0 | 0 | 3 | 操作 | s |")
    artifacts.write_text(paths.sources(M, "format", "tiles.yaml"), "tiles: []\n")
    monkeypatch.setattr(sources, "load_model_from_sources", lambda m: SimpleNamespace(
        assets={}, format={}, feature_rules={}))
    monkeypatch.setattr(game_ctx, "build_game_ctx", lambda *a, **k: _Game(rule={"a": 0, "b": 0, "c": 0, "d": 9}))
    from core import feature_rules
    monkeypatch.setattr(feature_rules, "rules", lambda model, feature: {})
    _, game = data_mod._game(M, "OP")
    assert game.rule == {"a": 1, "b": 2, "c": 3, "d": 9}
    ctx = SimpleNamespace(rule=game.rule, rules={"case_config": [{"配置项": "b", "选用值": "5"}]})
    parsed = SimpleNamespace(config_changes=[{"配置项": "CFG-c", "选用值": "7"}])
    assert codec.case_rule(parsed, ctx) == {"a": 1, "b": 5, "c": 7, "d": 9}

    _config("| CFG-z | z | Z | ≥0 | 0 | 1 | 操作 | s |")
    with pytest.raises(data_mod.DataError, match="测试取值键不在模块规则"):
        data_mod._game(M, "OP")


# ── base-diff ────────────────────────────────────────────────────────────

BD_HEAD = "| BD_ID | 差异 | 影响卡 | 依据 | 改法 |\n| --- | --- | --- | --- | --- |\n"


def _base_diff(*rows: str) -> None:
    artifacts.write_text(docs.base_diff_md(M), BD_HEAD + "\n".join(rows) + "\n")


def _checks():
    flow.check(M)
    return (items(artifacts.read_json(paths.layer_check(M, "3-req"))),
            items(artifacts.read_json(paths.layer_check(M, "4-case"))))


def test_base_diff_optional(module):
    _kb_setup([KB_DRAW])
    assert not docs.base_diff_md(M).exists()
    req, case = _checks()
    assert not {r for _, r in req | case} & {"base_diff", "base_diff_ref"}


def test_base_diff_req_ready(module):
    _kb_setup([KB_DRAW])
    _base_diff("| BD-01 | 差异 | %s | 1-spec X | 改法 |" % BASELINE_DRAW,
               "| BD-01 | 重复 | %s | 1-spec X | 改法 |" % BASELINE_DRAW,
               "| BD-1 | 坏ID | %s | 1-spec X | 改法 |" % BASELINE_DRAW,
               "| BD-02 | 缺卡 | NO-SUCH-001 | — | 改法 |")
    req, _ = _checks()
    assert ("BD-01", "base_diff") in req
    assert ("BD-1", "base_diff") in req
    assert ("BD-02", "base_diff") in req
    detail = [i["detail"] for i in artifacts.read_json(paths.layer_check(M, "3-req"))["items"] if i["id"] == "BD-02"]
    assert any("kb-catalog" in d for d in detail) and any("依据" in d for d in detail)


def test_base_diff_case_ready_refs(module):
    _kb_setup([KB_DRAW.replace("| %s | — | — |" % BASELINE_DRAW,
                               "| %s | BD-09 | BD-01 |" % BASELINE_DRAW)])
    _base_diff("| BD-01 | 差异 | %s | 1-spec X | 改法 |" % BASELINE_DRAW,
               "| BD-02 | 差异 | NJ-CHI-001 | 1-spec X | 改法 |")
    req, case = _checks()
    assert not any(r == "base_diff" and i == "BD-01" for i, r in req)
    assert (BASELINE_DRAW, "base_diff_ref") in case
    detail = [i["detail"] for i in artifacts.read_json(paths.layer_check(M, "4-case"))["items"]
              if i["rule"] == "base_diff_ref"]
    assert detail and "BD-09" in detail[0] and "BD-01" not in detail[0]


def test_base_diff_card_must_be_in_cases(module):
    _kb_setup([KB_DRAW])
    _base_diff("| BD-01 | 差异 | %s | 1-spec X | 改法 |" % BASELINE_DRAW)
    ctx = gates.Ctx(M)
    ctx.all_cases = [c for c in ctx.all_cases if BASELINE_DRAW not in (c["case_id"], c["kb_ref"])]
    got = gates.base_diff_case_items(ctx)
    assert any(i["id"] == "BD-01" and i["status"] == "fail" and "不在 4-case" in i["detail"] for i in got)


def test_bd_ref_in_change_table():
    ctx = SimpleNamespace(base_diff=[{"bd_id": "BD-01"}])
    assert gates.bd_ref_problems(ctx, [{"项": "补牌", "出处": "BD-01"}]) == []
    assert "BD-03" in gates.bd_ref_problems(ctx, [{"项": "补牌", "本用例": "按 BD-03", "出处": "Agent"}])[0]
    assert docs.bd_refs("BD-01、BD-02；BD-1x BD-003") == ["BD-01", "BD-02", "BD-003"]
