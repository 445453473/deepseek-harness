# -*- coding: utf-8 -*-
"""4-case 双文件布局：合并读、来源约束、新旧并存、旧布局兼容。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import docs, flow
from tests.test_pipeline_flow import CASE_HEAD, DERIVED_EXACT_CASES, M, write_cases
from tests.test_pipeline_flow import module  # noqa: F401


def test_split_merge_equals_legacy_order(module):
    write_cases(DERIVED_EXACT_CASES)
    merged, probs = docs.read_cases(M)
    assert not probs
    assert [c["case_id"] for c in merged if c["source"] == "derived"] == [
        "OP-NJ-DRAW-FLOW-01", "OP-NJ-CHI-POS-01", "OP-NJ-CHI-BND-01"]
    assert all(c["source"] in ("base", "reuse") for c in merged if c["source"] != "derived")


def test_wrong_source_in_file_fails(module):
    write_cases(DERIVED_EXACT_CASES)
    text = artifacts.read_text(paths.base_cases_md(M))
    text += "| OP-BAD-POS-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | x | — | POS | — | new | — | — | — | — |\n"
    artifacts.write_text(paths.base_cases_md(M), text)
    _, probs = docs.read_cases(M)
    assert any("base-cases.md" in p and "基座/复用" in p for p in probs)


def test_conflict_with_legacy_fails(module):
    write_cases(DERIVED_EXACT_CASES)
    artifacts.write_text(paths.cases_md(M), CASE_HEAD)
    out, probs = docs.read_cases(M)
    assert out == []
    assert any("并存" in p for p in probs)


def test_legacy_layout_fails(module, tmp_path, monkeypatch):
    write_cases(DERIVED_EXACT_CASES)
    rows, _ = docs.read_cases(M)
    # 压成旧单文件
    lines = []
    for c in rows:
        src_cn = {"base": "基座", "reuse": "复用", "derived": "派生"}[c["source"]]
        lines.append(
            "| %s | %s | %s | %s | 操作 | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (c["case_id"], src_cn, c["case_status"], c["req_id"] or "—",
               c["stage_raw"] or "—", "是" if c["anchor"] else ("—" if c["source"] != "derived" else "否"),
               c["name"], c["condition"] or "—", c["dimension"], c["based_on"] or "—",
               c["kb_match"] or "—", c["kb_ref"] or "—", c["comp_diff"] or "—",
               c["change"] or "—", c["basis"] or "—"))
    paths.base_cases_md(M).unlink()
    paths.derived_cases_md(M).unlink()
    artifacts.write_text(paths.cases_md(M), CASE_HEAD + "\n".join(lines) + "\n")
    assert paths.case_layout(M) == "legacy"
    out = flow.check(M)
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    assert any(i["rule"] == "layout" and i["status"] == "fail" for i in check["items"])
    assert out["gates"]["case_ready"] == "fail"


def test_duplicate_across_files_fails(module):
    write_cases(DERIVED_EXACT_CASES)
    der = artifacts.read_text(paths.derived_cases_md(M))
    # 把派生锚点也塞进 base（同时改来源为基座伪装会触来源错；这里用同 ID 基座行）
    artifacts.write_text(
        paths.base_cases_md(M),
        artifacts.read_text(paths.base_cases_md(M))
        + "| OP-NJ-DRAW-FLOW-01 | 基座 | in | — | 操作 | — | — | dup | — | POS | — | exact | NJ-DRAW-001 | — | — | — |\n")
    _, probs = docs.read_cases(M)
    assert any("跨文件重复" in p for p in probs)
