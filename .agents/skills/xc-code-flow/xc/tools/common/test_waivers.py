#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""waivers 契约：scope 过滤、过期失效、永久单列、旧格式兼容。"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import waivers  # noqa: E402


def test_scope_and_expiry() -> None:
    entries = [
        {"id": "a", "reason": "本玩法明确不提供洗牌能力", "scope": "capability", "expires": "2099-01-01"},
        {"id": "b", "reason": "本玩法明确不提供洗牌能力", "scope": "capability"},
        {"id": "c", "reason": "本玩法明确不提供洗牌能力", "scope": "capability", "expires": "2000-01-01"},
        {"id": "d", "reason": "本玩法明确不提供洗牌能力", "scope": "proto"},
    ]
    active, problems, permanent = waivers.select(entries, "capability")
    assert set(active) == {"a", "b"}
    assert permanent == ["b"]
    assert any("c" in p and "expired" in p for p in problems)


def test_placeholder_reason_rejected() -> None:
    rows = [{"id": "p", "reason": "TBDTBDTBD", "scope": "all"}]
    active, problems, _ = waivers.select(rows, "capability")
    assert not active and any("placeholder" in p for p in problems)


def test_bad_scope_rejected() -> None:
    rows = [{"id": "q", "reason": "本玩法明确不提供洗牌能力", "scope": "capabilty"}]
    active, problems, _ = waivers.select(rows, "capability")
    assert not active and any("bad scope" in p for p in problems)


def test_bad_review_at_rejected() -> None:
    rows = [{"id": "r", "reason": "本玩法明确不提供洗牌能力", "scope": "all", "review_at": "next-week"}]
    active, problems, _ = waivers.select(rows, "capability")
    assert not active and any("review_at" in p for p in problems)


def test_legacy_single_entry_rejected() -> None:
    rows = waivers.parse({"id": "x", "reason": "本玩法明确不提供洗牌能力", "scope": "proto"})
    assert rows == []


def test_load_missing_is_empty(tmp_path: Path) -> None:
    rows, problems = waivers.load(tmp_path / "nope.yaml")
    assert rows == [] and problems == []


def test_expiry_boundary(tmp_path: Path) -> None:
    path = tmp_path / "waivers.yaml"
    path.write_text(
        "version: 1\nwaivers:\n"
        "  - id: y\n    reason: 本玩法明确不提供洗牌能力\n"
        "    scope: capability\n    expires: 2026-01-01\n",
        encoding="utf-8",
    )
    rows, _ = waivers.load(path)
    active, _, _ = waivers.select(rows, "capability", today=dt.date(2026, 1, 1))
    assert "y" in active
    active, _, _ = waivers.select(rows, "capability", today=dt.date(2026, 1, 2))
    assert "y" not in active
