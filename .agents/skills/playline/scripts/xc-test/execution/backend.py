# -*- coding: utf-8 -*-
"""执行后端接口：encode / run / compare 三段解耦。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EncodedInput:
    feature: str
    players: int
    fixtures: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ExecutionResult:
    case_id: str
    status: str  # executed|rejected|error|blocked|pending
    reason: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    messages: list[dict[str, Any]] | None = None  # 引擎消息流；None = 后端未提供
    exit_code: int | None = None  # 引擎进程退出码；None = 后端未提供


class ExecutionBackend:
    name = "base"

    def encode(self, fixtures: list[dict[str, Any]], ctx: dict[str, Any]) -> EncodedInput:
        raise NotImplementedError

    def run(self, encoded: EncodedInput, ctx: dict[str, Any]) -> list[ExecutionResult]:
        raise NotImplementedError
