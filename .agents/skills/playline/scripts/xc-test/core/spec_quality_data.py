# -*- coding: utf-8 -*-
"""规格质量闸套话词表（数据文件承载，框架源码不含业务字面量）。"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from core import paths

_DOC = paths.TOOL_ROOT / "assets" / "spec_quality" / "boiler.json"


@lru_cache(maxsize=1)
def _doc() -> dict[str, Any]:
    return json.loads(_DOC.read_text(encoding="utf-8"))


def boiler_must() -> tuple[str, ...]:
    return tuple(_doc()["must"])


def thin_change() -> tuple[str, ...]:
    return tuple(_doc()["thin_change"])


def thin_change_substr() -> tuple[str, ...]:
    return tuple(_doc()["thin_substr"])


def data_schema_hint_keys() -> tuple[str, ...]:
    return tuple(_doc()["data_schema_keys"])