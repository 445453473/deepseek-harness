# -*- coding: utf-8 -*-
"""人读产物标准：requirements/upstream 中文+计数；order/PLAN 只列可执行阶+计数；读回转机读。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import docs, fan_match, flow, ids, ladder_list

M = "99091"


@pytest.fixture()
def module(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    src = paths.sources(M)
    artifacts.write_yaml(src / "ladder.yaml", ladder_list.build_ladder())
    artifacts.write_yaml(src / "taxonomy.yaml", ladder_list.taxonomy_doc())
    artifacts.write_yaml(src / "module.yaml", {"module": M, "base": "10001", "players": [4], "features": ["fan"]})
    artifacts.write_json(src / "kb-catalog.json", {"cases": []})
    paths.requirements_md(M).parent.mkdir(parents=True, exist_ok=True)
    yield M


def _req_row(**kw) -> str:
    cols = {
        "REQ_ID": "REQ-FAN-01",
        "类型": "番型",
        "阶段ID": "FAN-A",
        "大类": "main-chain",
        "小类": "—",
        "功能": "测番",
        "家族": "FS",
        "组合": "shape=3n2",
        "关系": "—",
        "组合匹配": "exact",
        "挂阶建议": "—",
        "需求说明": "测",
        "条件": "—",
        "用例维度": "POS,BND",
        "来源": "1-spec",
        "覆盖": "基座",
        "状态": "in",
    }
    cols.update(kw)
    return "| " + " | ".join(cols[c] for c in docs.REQ_COLUMNS) + " |"


def _req_table(*rows: str) -> str:
    head = "| " + " | ".join(docs.REQ_COLUMNS) + " |\n|" + " --- |" * len(docs.REQ_COLUMNS) + "\n"
    return "# old\n\n" + head + "\n".join(rows) + "\n"


def test_normalize_requirements_zh_and_count(module):
    artifacts.write_text(
        paths.requirements_md(M),
        _req_table(_req_row(), _req_row(REQ_ID="REQ-FAN-02", 状态="waived")),
    )
    n = docs.normalize_requirements_md(M)
    assert n == 2
    text = artifacts.read_text(paths.requirements_md(M))
    assert text.startswith("# 需求（2）")
    assert "正向" in text and "边界" in text
    assert "纳入" in text and "不做" in text
    assert "原样沿用" in text
    assert "主链" in text
    # 表体不得再留机读维码 / 英文匹配枚举
    body = "\n".join(text.splitlines()[2:])
    assert "| POS" not in body and ",BND" not in body
    assert "| exact |" not in body and "| in |" not in body
    reqs, probs = docs.read_requirements(M)
    assert not probs
    assert reqs[0]["dimensions"] == ["POS", "BND"]
    assert reqs[0]["status"] == "in"
    assert reqs[0]["match"] == "exact"
    assert reqs[0]["class_id"] == "main-chain"
    assert reqs[0]["family"] == "FS"
    assert reqs[1]["status"] == "waived"


def test_normalize_upstream_zh_and_count(module):
    artifacts.write_text(
        docs.upstream_md(M),
        "# x\n\n| 上游ID | 类型 | 名称 | 出处 |\n| --- | --- | --- | --- |\n"
        "| R-1 | fan | 测 | 1-spec |\n",
    )
    n = docs.normalize_upstream_md(M)
    assert n == 1
    text = artifacts.read_text(docs.upstream_md(M))
    assert text.startswith("# 上游（1）")
    assert "番型" in text


def test_fan_match_apply_normalizes(module):
    artifacts.write_text(paths.requirements_md(M), _req_table(_req_row(组合匹配="new")))
    out = fan_match.apply(M)
    assert "applied" in out
    text = artifacts.read_text(paths.requirements_md(M))
    assert text.startswith("# 需求（1）")
    body_line = [l for l in text.splitlines() if l.startswith("| REQ-")][0]
    assert "POS" not in body_line
    assert "new" not in body_line or "本游戏新写" in body_line


def test_order_and_plan_only_active_with_counts(module):
    order = {
        "order": [
            {"stage_id": "KB-OP", "type": "OP", "class_id": "kb", "subclass_id": "",
             "case_ids": ["A", "B"], "groups": {"基座": ["A", "B"]}, "batch": True,
             "anchor_case": "", "requires": [], "covered_requires": [], "parallel_group": ""},
            {"stage_id": "OP-WAIVED", "type": "OP", "class_id": "main-chain", "subclass_id": "",
             "case_ids": ["C"], "groups": {}, "batch": False,
             "anchor_case": "", "requires": [], "covered_requires": [], "parallel_group": ""},
            {"stage_id": "OP-EMPTY", "type": "OP", "class_id": "main-chain", "subclass_id": "",
             "case_ids": [], "groups": {}, "batch": False,
             "anchor_case": "", "requires": [], "covered_requires": [], "parallel_group": ""},
        ]
    }
    status = {
        "gates": {g: "pass" for g in ids.GATES},
        "verify_gates": {"data_ready": "pending", "fixture_ready": "pending"},
        "stages": {
            "KB-OP": {"design": "specified", "exec": "not_run", "spec_ready": "pass"},
            "OP-WAIVED": {"design": "waived", "exec": "waived", "spec_ready": "waived"},
            "OP-EMPTY": {"design": "todo", "exec": "not_run", "spec_ready": "pending"},
        },
    }

    class Ctx:
        def stage(self, sid):
            row = next(r for r in order["order"] if r["stage_id"] == sid)
            return {**status["stages"][sid], "name": sid, "type": row["type"], "batch": row.get("batch")}

    md = flow.render_order(Ctx(), order, status)
    assert "共 1 阶 / 2 用例" in md
    assert "KB-OP" in md and "OP-WAIVED" not in md and "OP-EMPTY" not in md

    plan = flow.render_design_plan(Ctx(), order, status)
    assert "共 1 阶 / 2 用例" in plan
    assert "KB-OP" in plan and "OP-WAIVED" not in plan and "OP-EMPTY" not in plan
