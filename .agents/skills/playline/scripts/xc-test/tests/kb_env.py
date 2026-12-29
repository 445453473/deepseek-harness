# -*- coding: utf-8 -*-
"""Live KB 环境探测：基座-only 时跳过需他游库/挂阶金标的用例。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core import paths


def kb_base_dir(base: str) -> Path:
    return paths.KB_ROOT / str(base)


def has_kb_base(base: str) -> bool:
    return kb_base_dir(base).is_dir() and (kb_base_dir(base) / "test-config.yaml").is_file()


def skip_unless_base(*bases: str):
    missing = [b for b in bases if not has_kb_base(b)]
    return pytest.mark.skipif(
        bool(missing),
        reason="live KB 无基座 %s（base-only 预期；勿为过测恢复他游库）" % "、".join(missing),
    )


HAS_42320 = has_kb_base("42320")
HAS_42355 = has_kb_base("42355")
LIVE_BASES = tuple(
    b.name for b in sorted(paths.KB_ROOT.iterdir())
    if b.is_dir() and b.name.isdigit() and (b / "test-config.yaml").is_file()
)
