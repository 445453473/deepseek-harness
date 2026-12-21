# -*- coding: utf-8 -*-
"""管线格式契约守门：KB 分节/校验节镜像/生成器 --check/文档单一来源。"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from adapters import feature_rules as fra
from core import paths
from features.shared import steps
from tests.kb_env import LIVE_BASES

TOOL = Path(__file__).resolve().parents[1]
KB = TOOL.parents[3] / "xc" / "knowledge" / "frameworks" / "test" / "game-mahjong"


def _rules(base: str, feature: str) -> dict:
    return fra.load(base, feature, "42332")["rules"]


def _operation_cards(base: str) -> list[Path]:
    root = paths.base_dir(base) / "operation" / "data"
    return sorted(list(root.glob("GD-*.md")) + list(root.glob("NJ-*.md")))


def test_kb_data_sections_are_declared_and_documented():
    """初始手牌 / Action步骤 在 data_subsections；H2 分节留在 data_sections。公共层 data-schema.md 写明这两个子节。"""
    problems: list[str] = []
    pairs = [(b, f) for b in LIVE_BASES for f in ("operation", "fan")]
    assert pairs, "live KB 无游戏基座"
    for base, feature in pairs:
        schema = (_rules(base, feature).get("schema") or {})
        sections = list(schema.get("data_sections") or [])
        subsections = list(schema.get("data_subsections") or [])
        for required in ("初始手牌", "Action步骤"):
            if required not in subsections:
                problems.append("%s/%s data_subsections 缺 %s" % (base, feature, required))
            if required in sections:
                problems.append("%s/%s data_sections 不应再放子节 %s" % (base, feature, required))
        if "Action校验步骤" in sections or "Action校验步骤" in subsections:
            problems.append("%s/%s 不应声明 Action校验步骤" % (base, feature))
        doc = paths.base_dir("_common") / feature / "rules" / "data-schema.md"
        if not doc.is_file():
            problems.append("%s/%s 缺公共层 data-schema.md" % (base, feature))
            continue
        text = doc.read_text()
        for required in ("### 初始手牌", "### Action步骤"):
            if required not in text:
                problems.append("%s/%s data-schema.md 缺 %s" % (base, feature, required))
    assert not problems, problems


def test_operation_cards_pass_card_format():
    """operation 卡：分节齐全、初始手牌张数正确、无校验节。"""
    problems: list[str] = []
    assert LIVE_BASES, "live KB 无游戏基座"
    cards = []
    for base in LIVE_BASES:
        cards.extend(_operation_cards(base))
    assert cards, "缺少 live operation 卡"
    for card in cards:
        for problem in steps.validate_card(card.read_text(),
                                           required_sections=["初始手牌", "Action步骤"],
                                           seats=list("ABCD"), hand_size=13):
            problems.append("%s: %s" % (card.name, problem))
    assert not problems, problems[:10]


def test_card_format_rejects_check_section_and_end_cards():
    """头行即断言：校验节、end_cards 状态行都不再是合法格式。"""
    hands = "\n".join("%s：%s" % (s, " ".join(["1万"] * 13)) for s in "ABCD")
    body = ("### 初始手牌\n\n```text\n%s\n```\n\n### Action步骤\n\n```text\n"
            "1 A: take=6万; play=3条\n    cards=1万×2\n```\n" % hands)
    assert steps.validate_card(body, required_sections=["初始手牌", "Action步骤"],
                               seats=list("ABCD"), hand_size=13) == []
    with_check = body + "\n### Action校验步骤\n\n```text\n1 A: take=6万; play=3条\n```\n"
    assert any("校验步骤" in p for p in steps.validate_card(
        with_check, required_sections=["初始手牌", "Action步骤"], seats=list("ABCD"), hand_size=13))
    assert steps.validate_block("1 A: play=3条\n    end_cards=1万") != []


def _run_check(module: str, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", module, "--check", *extra],
                          cwd=TOOL, capture_output=True, text=True, timeout=180)


def test_generators_check_clean():
    """两个 KB 卡生成器 --check 必须幂等（对 live 基座）。"""
    assert LIVE_BASES, "live KB 无游戏基座"
    for base in LIVE_BASES:
        op = _run_check("features.operation.cardgen", "--base", base)
        assert op.returncode == 0, op.stdout + op.stderr
        fan = _run_check("features.fan.cardgen", "--base", base)
        assert fan.returncode == 0, fan.stdout + fan.stderr
