# -*- coding: utf-8 -*-
"""断言调度：按断言档找声明该档的类型插件（feature.yaml allowed_assertion_profiles），
调插件钩子 `compare`；再依次套各插件的 `expect_extensions`（expect 附加断言）。"""
from __future__ import annotations

from typing import Any

from core import registry
from core.pipeline.ids import WINDOW_PROFILES  # noqa: F401  断言档常量单一来源（ids）


def profile_owner(profile: str) -> str | None:
    return next((str(d["type"]) for d in registry.plugins()
                 if profile in (d.get("allowed_assertion_profiles") or [])), None)


def _unsupported(expect: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """expect 声明 unsupported（更改点无断言项）：已比对部分通过也不判 pass。"""
    marks = expect.get("unsupported") or []
    if not marks or result.get("status") != "pass":
        return result
    return {**result, "status": "inconclusive", "reason": "断言不完整（unsupported）", "diffs": list(marks)}



def compare(profile: str, expect: dict[str, Any], settlement: dict[str, Any],
            messages: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    owner = profile_owner(profile)
    fn = registry.call_hook(owner, "assertions_module") if owner else None
    if fn is None:
        return {
            "status": "inconclusive",
            "reason": "assertion_profile %s 尚未实现（二期/三期契约）" % profile,
            "diffs": [],
        }
    result = fn.compare(profile, expect, settlement)
    for _, ext in registry.all_hooks("expect_extensions"):
        result = ext(expect, result, messages)
    return _unsupported(expect, result)


def compare_rejected(profile: str, expect: dict[str, Any], failure: dict[str, Any],
                     log_text: str | None) -> dict[str, Any]:
    """回放未结算（failure.json）时由断言档所属插件判定被拒是否成立；插件未实现 → inconclusive。"""
    owner = profile_owner(profile)
    mod = registry.call_hook(owner, "assertions_module") if owner else None
    fn = getattr(mod, "compare_rejected", None)
    if fn is None:
        return {"status": "inconclusive", "reason": "断言档 %s 无未结算判定" % profile, "diffs": []}
    return fn(profile, expect, failure, log_text)
