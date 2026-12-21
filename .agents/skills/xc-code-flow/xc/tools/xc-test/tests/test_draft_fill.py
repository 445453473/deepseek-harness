# -*- coding: utf-8 -*-
"""draft 默认填充：更改点 / 必须 / 改什么；派生 new 留占位给 Agent。"""
from __future__ import annotations

import re

from core import artifacts, paths
from core.pipeline import docs, flow, gates
from tests.test_pipeline_flow import KB, M, REQS, use_derived_chi, write_cases, write_reqs
from tests.test_pipeline_flow import CASES
from tests.test_pipeline_flow import module  # noqa: F401
from tests.test_case_scaffold import _patch_assets_tail


def test_draft_emits_no_placeholder_when_deltas_known(module):
    write_reqs(REQS)
    write_cases(CASES)
    _patch_assets_tail()
    flow.check(M)
    for cid in gates.Ctx(M).stage_cases(KB):
        sp = paths.case_scenario(M, KB, cid["case_id"])
        if sp.is_file():
            sp.unlink()
    written = flow.draft(M, [KB])
    assert written
    for path in written:
        text = artifacts.read_text(path)
        assert docs.PLACEHOLDER not in text, path


def test_fill_defaults_rewrites_placeholders(module):
    use_derived_chi()
    _patch_assets_tail()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    p = paths.stage_index(M, "OP-NJ-CHI")
    text = artifacts.read_text(p)
    text = re.sub(
        r"(## 更改点\n).+",
        r"\1（Agent 写：本游相对阶梯清单的 expect / 按钮 / 退出动作差；开跑前写，禁止跑红后改）",
        text,
    )
    artifacts.write_text(p, text)
    assert docs.PLACEHOLDER in artifacts.read_text(p)
    n = flow.fill_draft_defaults(M, ["OP-NJ-CHI"])
    assert n >= 1
    assert docs.PLACEHOLDER not in artifacts.read_text(p)


def test_fill_defaults_meta_mismatch_preserves_agent_body(module):
    """派生 new：元信息一致时不冲 Agent 正文；kb_ref 与 4-case 不一致则按表重出。"""
    use_derived_chi()
    _patch_assets_tail()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")
    text = artifacts.read_text(cpath)
    body_mark = "AGENT_BODY_KEEP"
    text = text.replace("## 验什么\n", "## 验什么\n%s\n" % body_mark, 1)
    artifacts.write_text(cpath, text)
    assert flow.fill_draft_defaults(M, ["OP-NJ-CHI"]) == 0
    assert body_mark in artifacts.read_text(cpath), "元信息一致时不得冲掉 Agent 正文"
    text = artifacts.read_text(cpath).replace("| 知识库引用 | — |", "| 知识库引用 | YN-CHI-FAKE |")
    artifacts.write_text(cpath, text)
    n = flow.fill_draft_defaults(M, ["OP-NJ-CHI"])
    assert n >= 1
    out = artifacts.read_text(cpath)
    assert "| 知识库引用 | — |" in out


def test_draft_keeps_placeholder_for_derived_new(module):
    """派生 new 规格归 Agent：draft 留占位；fill-defaults 不得清掉。"""
    use_derived_chi()
    assert gates.Ctx(M).cases_by_id["OP-NJ-CHI-BND-01"]["kb_match"] == "new"
    flow.check(M)
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-BND-01")
    if cpath.is_file():
        cpath.unlink()
    flow.draft(M, ["OP-NJ-CHI"])
    assert docs.PLACEHOLDER in artifacts.read_text(cpath)
    flow.fill_draft_defaults(M, ["OP-NJ-CHI"])
    assert docs.PLACEHOLDER in artifacts.read_text(cpath), "fill-defaults 不得清派生 new 占位"
