# -*- coding: utf-8 -*-
"""operation KB data 卡守门：单节格式、生成器幂等、状态行规范。

生成器：features/operation/cardgen.py（幂等，--check 仅校验）。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from core import paths
from features.operation import cardgen, codec
from features.shared import steps as step_fmt
from tests.kb_env import HAS_42320, skip_unless_base

pytestmark = skip_unless_base("42320")


def _cards() -> list[Path]:
    return sorted((paths.base_dir("42320") / "operation" / "data").glob("GD-*.md"))


def _block(text: str, heading: str) -> str:
    m = re.search(r"### %s\n\n```text\n(.*?)\n```" % re.escape(heading), text, re.S)
    return m.group(1) if m else ""


@pytest.fixture(scope="module")
def gen_ctx():
    assert HAS_42320
    return cardgen, cardgen.build_ctx("42320")


def test_cards_are_single_section_and_valid(gen_ctx):
    """每张卡：只有 Action步骤（头行即断言）；头行/状态行通过格式校验；断言行由头行派生。"""
    _, ctx = gen_ctx
    problems: list[str] = []
    cards = _cards()
    assert len(cards) >= 26, "应覆盖 26 张 operation 卡"
    for card in cards:
        text = card.read_text()
        steps_block = _block(text, "Action步骤")
        if not steps_block:
            problems.append("%s 缺 Action步骤 代码块" % card.name)
        if "### Action校验步骤" in text:
            problems.append("%s 仍含 Action校验步骤" % card.name)
        for problem in step_fmt.validate_block(steps_block):
            problems.append("%s/Action步骤: %s" % (card.name, problem))
        parsed = codec.parse_case_data(text, ctx.catalog)
        exits = [x for x in parsed.steps if x.fields.get("action") in codec.EXIT_NAMES]
        if not parsed.checks or len(parsed.checks) != len(parsed.steps) - len(exits):
            problems.append("%s 断言行未按头行派生" % card.name)
    assert not problems, problems[:8]


def test_cards_match_generator(gen_ctx):
    """KB 卡必须与生成器派生逐字一致（新增/变更用例须由生成器产出）。"""
    module, ctx = gen_ctx
    problems: list[str] = []
    for card in _cards():
        diff, errors = module.apply_card(card, ctx, check_only=True)
        if errors:
            problems.append("%s: %s" % (card.name, errors[:2]))
        elif diff:
            problems.append("%s 与生成器不一致（请重跑 xc-test kb --write）" % card.name)
    assert not problems, problems[:8]


def _mutated_errors(gen_ctx, tmp_path, name: str, *pairs: tuple[str, str]) -> list[str]:
    module, ctx = gen_ctx
    text = (paths.base_dir("42320") / "operation" / "data" / name).read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new, 1)
    card = tmp_path / name
    card.write_text(text, encoding="utf-8")
    return module.apply_card(card, ctx, check_only=True)[1]


def test_quality_window_needs_hand_support(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-PENG-001.md",
                             ("peng=[3条]; choose=碰:3条", "peng=[9万]; choose=碰:9万"))
    assert any("手牌仅" in e for e in errors), errors


def test_quality_no_window_needs_empty_window_row(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-CHI-011.md", ("2 B: power=[]; chi=[]", "2 B: power=[]"))
    assert any("断言=no_window" in e for e in errors), errors


def test_quality_negative_must_not_try_forbidden_op(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-CHI-011.md",
                             ("power=[]; chi=[]", "power=[]; chi=[]; choose=吃:1-2-3条"))
    assert any("不尝试被禁操作" in e for e in errors), errors


def test_quality_negative_claim_row_has_no_fail(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-CHI-016.md",
                             ("power=[出牌]; chi=[]", "power=[出牌,吃]; chi=[5-6-7条]; choose=吃:5-6-7条; result=fail"))
    assert any("抢权行不写 result=fail" in e for e in errors), errors


def test_quality_rejects_claim_fail_step(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-CHI-011.md",
                             ("2 B: power=[]; chi=[]", "2 B: power=[]; chi=[]\n3 B: action=吃; result=fail"))
    assert any("不设 action 失败步" in e for e in errors), errors


def test_quality_rejects_candidates_under_empty_power(gen_ctx, tmp_path):
    errors = _mutated_errors(gen_ctx, tmp_path, "GD-CHI-011.md", ("chi=[]", "chi=[1-2-3条]"))
    assert any("power=[] 时 chi 须为空" in e for e in errors), errors
