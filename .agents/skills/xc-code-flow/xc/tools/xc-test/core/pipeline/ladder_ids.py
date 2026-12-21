# -*- coding: utf-8 -*-
"""阶梯阶 ID 查找（框架层不得硬编码阶/套字面量）。"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from core import type_plugins
from core.pipeline import ids, ladder_list


@lru_cache(maxsize=1)
def _rows() -> tuple[dict[str, Any], ...]:
    return tuple(ladder_list.parse())


def by_name(type_code: str, name_fragment: str) -> str:
    for row in _rows():
        sid = str(row.get("id") or "")
        if not sid or ids.stage_type(sid) != type_code:
            continue
        if name_fragment in str(row.get("name") or ""):
            return sid
    return ""


def op_type() -> str:
    return type_plugins.op_type()


def fan_type() -> str:
    return type_plugins.fan_type()


def token_in_stage(sid: str, token: str) -> bool:
    return ("-%s-" % token) in sid or sid.endswith("-%s" % token)