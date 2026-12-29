# -*- coding: utf-8 -*-
"""测试知识库基座 ID（来自 change.yaml，避免在框架层硬编码基座字面量）。"""
from __future__ import annotations

from functools import lru_cache

from core import artifacts, paths


@lru_cache(maxsize=1)
def game_id() -> str:
    """无 change.yaml 时返回空串（单测隔离环境）。"""
    from core import module as core_module

    if not paths.CHANGE.is_file():
        return ""
    doc = artifacts.read_yaml(paths.CHANGE) or {}
    return core_module.resolve_base(doc)[0]