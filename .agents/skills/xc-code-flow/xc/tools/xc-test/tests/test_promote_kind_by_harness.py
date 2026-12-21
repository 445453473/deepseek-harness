# -*- coding: utf-8 -*-
"""harness 定种与 agent 同等效力进入 promote_plan。"""
from core.pipeline import flow


def test_kind_by_ok_includes_harness():
    assert flow.KIND_BY_OK == frozenset({"agent", "harness"})


def test_kind_problems_accepts_harness_confirm_shape():
    # 最小结构：缺用例表时仍先过 kind_by 门
    class _Ctx:
        cases_by_id = {}
        base = "10001"

        def kb_row(self, _):
            return {}

    item = {"kind": "confirm", "kind_by": "harness", "case_id": "X", "kb_id": "Y"}
    probs = flow._kind_problems(_Ctx(), item)
    assert "种类未由" not in "；".join(probs)
