# -*- coding: utf-8 -*-
"""spec_ready 内容质量：挡套话 / 空改什么，避免浅规格漏进造数。"""
from __future__ import annotations

from core import artifacts, paths
from core.pipeline import flow
from tests.test_pipeline_flow import M, use_derived_chi
from tests.test_pipeline_flow import module  # noqa: F401
from tests.test_case_scaffold import _patch_assets_tail


def _spec_fails(sid: str) -> set[str]:
    sc = artifacts.read_json(paths.runtime_stage(M, sid, "check.json"))
    return {i["rule"] for i in sc["gates"]["spec_ready"]["items"] if i["status"] == "fail"}


def test_boilerplate_must_fails_spec_ready(module):
    use_derived_chi()
    _patch_assets_tail()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    from tests.test_pipeline_flow import finalize
    finalize()
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")
    text = artifacts.read_text(cpath)
    # 定稿后把必须改成套话 → limits_quality
    import re
    text = re.sub(
        r"- 必须：.+",
        "- 必须：本阶目标动作/番型正向可达且符合阶必须看见",
        text,
        count=1,
    )
    artifacts.write_text(cpath, text)
    flow.check(M)
    assert "limits_quality" in _spec_fails("OP-NJ-CHI")


def test_neg_must_exits_without_forced_reject(module):
    use_derived_chi()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    text = artifacts.read_text(paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-BND-01"))
    # 无窗用例：不造失败请求 / 不标 NEG；通过真实权限断言（定稿后写 traceRounds 一致）
    assert "（NEG）" not in text
    assert "吃被拒" not in text
    assert "result=fail" not in text


def test_thin_change_fails_when_based_on(module):
    use_derived_chi()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-BND-01")
    text = artifacts.read_text(cpath)
    import re
    text = re.sub(
        r"(## 改什么（相对 based_on）\n\| 项 \| based_on \| 本用例 \| 出处 \|\n\| --- \| --- \| --- \| --- \|\n).+",
        r"\1| 维度差分 | OP-NJ-CHI-POS-01 | 维度差分 | Agent |\n",
        text,
        count=1,
        flags=re.S,
    )
    artifacts.write_text(cpath, text)
    flow.check(M)
    assert "changes_quality" in _spec_fails("OP-NJ-CHI")


def test_dimension_template_change_fails(module):
    """批量过闸用的维度模板句也须挡掉。"""
    use_derived_chi()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    from tests.test_pipeline_flow import finalize
    finalize()
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-BND-01")
    text = artifacts.read_text(cpath)
    import re
    text = re.sub(
        r"(## 改什么（相对 based_on）\n\| 项 \| based_on \| 本用例 \| 出处 \|\n\| --- \| --- \| --- \| --- \|\n).+",
        r"\1| 负向不可达 | 正向可达 | 负向条件成立时目标动作无窗或被拒（OP-NJ-CHI） | Agent |\n",
        text,
        count=1,
        flags=re.S,
    )
    artifacts.write_text(cpath, text)
    flow.check(M)
    assert "changes_quality" in _spec_fails("OP-NJ-CHI")


def test_scene_body_leak_in_changes_fails(module):
    """改什么贴 Action DSL / 组成： → changes_quality（场景体属 KB）。"""
    use_derived_chi()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    cpath = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-BND-01")
    text = artifacts.read_text(cpath)
    import re
    text = re.sub(
        r"(## 改什么（相对 based_on）\n\| 项 \| based_on \| 本用例 \| 出处 \|\n\| --- \| --- \| --- \| --- \|\n).+",
        r"\1| 过程 | 短摸打 | take=5筒; play=5筒; power=[胡] | Agent |\n",
        text,
        count=1,
        flags=re.S,
    )
    artifacts.write_text(cpath, text)
    flow.check(M)
    assert "changes_quality" in _spec_fails("OP-NJ-CHI")


def test_assets_change_point_missing_fails(module):
    use_derived_chi()
    _patch_assets_tail()
    flow.check(M)
    flow.draft(M, ["OP-NJ-CHI"])
    sp = paths.stage_index(M, "OP-NJ-CHI")
    text = artifacts.read_text(sp)
    import re
    text = re.sub(r"(## 更改点\n).+", r"\1无", text)
    artifacts.write_text(sp, text)
    flow.check(M)
    assert "quality_change" in _spec_fails("OP-NJ-CHI")
