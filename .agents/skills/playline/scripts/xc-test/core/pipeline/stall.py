# -*- coding: utf-8 -*-
"""StallPolicy：用例验证管线停摆语义唯一入口。

- case_fix_cap（对外键仍兼容 `human`）：阶 `pending_human` / 用例自修达 FIX_LIMIT
  → 未绿用例不可作 based_on；作 requires **不挡**下游。
- ref：based_on 链引用了不可引用用例 → 整阶不可引用。
- bad：{不可引用用例: 原因}

Harness / check / record 只消费本 module，不各自解读 pending_human。
"""
from __future__ import annotations

from typing import Any


def analyze(ctx: Any, order: dict[str, Any]) -> dict[str, dict[str, str]]:
    stages = ctx.state.get("stages") or {}
    out: dict[str, dict[str, str]] = {
        "human": {},           # 兼容旧键
        "case_fix_cap": {},   # 与 human 同内容，语义更准
        "ref": {},
        "bad": {},
    }
    bad = out["bad"]
    for r in order.get("order") or []:
        sid = r["stage_id"]
        if r.get("waived") or ctx.stage_exec(sid) == "passed":
            continue
        cases = ctx.stage_cases(sid)
        human = (stages.get(sid) or {}).get("pending_human")
        if human:
            out["human"][sid] = human
            out["case_fix_cap"][sid] = human
            for c in cases:
                if ctx.case_exec(c["case_id"]) != "passed":
                    bad[c["case_id"]] = "%s %s" % (sid, human)
            continue
        hits = [
            (c["case_id"], ref)
            for c in cases
            for ref in ctx.based_on_chain(c["case_id"])
            if ref in bad
        ]
        if hits:
            cid, ref = hits[0]
            out["ref"][sid] = "%s 引用不可用用例 %s（%s）" % (cid, ref, bad[ref])
            for c in cases:
                bad.setdefault(c["case_id"], "所在阶 %s 停摆" % sid)
    return out


def case_fix_cap_stages(ctx: Any, order: dict[str, Any]) -> dict[str, str]:
    """Harness 队列用：达用例自修上限的阶 → 原因文案。"""
    return dict(analyze(ctx, order).get("case_fix_cap") or {})
