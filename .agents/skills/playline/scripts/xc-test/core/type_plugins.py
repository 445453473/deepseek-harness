# -*- coding: utf-8 -*-
"""用例类型插件索引（避免在框架层写死类型码字面量）。"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from core import registry


@lru_cache(maxsize=1)
def _ordered() -> tuple[dict[str, Any], ...]:
    return tuple(registry.plugins())


@lru_cache(maxsize=1)
def operation() -> dict[str, Any]:
    return _ordered()[0]


@lru_cache(maxsize=1)
def fan() -> dict[str, Any]:
    return _ordered()[1]


def op_type() -> str:
    return str(operation()["type"])


def fan_type() -> str:
    return str(fan()["type"])


def fan_name() -> str:
    return str(fan()["name"])


def op_name() -> str:
    return str(operation()["name"])