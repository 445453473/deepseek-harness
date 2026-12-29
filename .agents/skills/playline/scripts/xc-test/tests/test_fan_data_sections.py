# -*- coding: utf-8 -*-
"""fan KB data 卡节完整性守门：`### 初始手牌` / `### Action步骤`（operation data 卡同构）。

运行前置与 test_fan_codec 相同（42332 sources tiles + assets game def）。
生成器：.zcode/scripts/fan_card_sections.py（幂等，--check 仅校验）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from adapters import feature_rules as fra
from core import paths
from core.pipeline import data as data_mod
from features.fan import codec as fan_codec
from features.shared import game_ctx as shared

TILES_FILE = paths.sources("42332", "format", "tiles.yaml")
GAME_DEF_FILE = Path(__file__).resolve().parents[1] / "assets/games/4p/42332.yaml"
RULES_FILE = Path(__file__).resolve().parents[1] / "assets/rules/4p/42332.json"

from tests.kb_env import HAS_42320

pytestmark = [
    pytest.mark.skipif(
        not (TILES_FILE.is_file() and GAME_DEF_FILE.is_file()),
        reason="需要 42332 sources tiles / assets game def"),
    pytest.mark.skipif(not HAS_42320, reason="live KB 无基座 42320（base-only 预期）"),
]


@pytest.fixture(scope="module")
def ctx():
    tiles_doc = yaml.safe_load(TILES_FILE.read_text())
    game_def = yaml.safe_load(GAME_DEF_FILE.read_text())
    rules = json.loads(RULES_FILE.read_text())
    fan_rules = fra.load("42320", "fan", "42332")["rules"]
    return shared.build_game_ctx({"status": "ok", "game_def": game_def, "rules": rules},
                                 {"commit": "test", "sha256": {}}, tiles_doc, rules=fan_rules)


def _cards() -> list[Path]:
    return sorted((paths.base_dir("42320") / "fan" / "data").glob("GD-FAN-*.md"))


def test_cards_have_required_sections():
    """每张 fan KB 卡必须含 初始手牌 / Action步骤 两节（operation 同构）。"""
    missing = []
    for md in _cards():
        text = md.read_text()
        for title in ("### 初始手牌", "### Action步骤"):
            if title not in text:
                missing.append("%s 缺 %s" % (md.name, title))
    assert not missing, missing


def _tile_count(body: str) -> int:
    """手牌文本张数：`2条×2` 记 2，其余 token 记 1。"""
    total = 0
    for token in str(body or "").split():
        if "×" in token:
            num = token.split("×", 1)[1]
            total += int(num) if num.isdigit() else 1
        else:
            total += 1
    return total


def test_hands_sections_match_plan(ctx):
    """初始手牌块必须与 plan 派生一致（四家各 13 张，合计 52 张）。"""
    problems = []
    checked = 0
    for md in _cards():
        merged = data_mod.load_kb_feature_text("42320", "fan", md.stem)
        scenario = md.read_text()
        fc = fan_codec.parse_case_data(merged, ctx.catalog, config_defaults=ctx.rules.get("case_config"))
        for method in fc.methods:
            if method not in ("self", "discard"):
                continue
            if not (fc.expected or {}).get(method):
                continue
            expected = fc.abcd_hands_text(method, ctx)
            lines = expected.splitlines()
            if len(lines) != 4 or any(_tile_count(line.split("：", 1)[-1]) != 13 for line in lines):
                problems.append("%s/%s 手牌张数异常" % (md.name, method))
                continue
            if expected not in scenario:
                problems.append("%s/%s 初始手牌与 plan 不一致（请重跑 fan_card_sections.py）"
                                % (md.name, method))
            checked += 1
    assert checked >= 37, "应覆盖 37 张卡的声明方法"
    assert not problems, problems[:5]


def test_action_steps_match_plan(ctx):
    """Action步骤块必须与 plan 派生一致（逐 step 逐人）。"""
    problems = []
    for md in _cards():
        merged = data_mod.load_kb_feature_text("42320", "fan", md.stem)
        scenario = md.read_text()
        fc = fan_codec.parse_case_data(merged, ctx.catalog, config_defaults=ctx.rules.get("case_config"))
        for method in fc.methods:
            if method not in ("self", "discard"):
                continue
            if not (fc.expected or {}).get(method):
                continue
            expected = fc.action_steps_text(method, ctx)
            if not expected:
                continue
            if expected not in scenario:
                problems.append("%s/%s Action步骤与 plan 不一致（请重跑 fan_card_sections.py）"
                                % (md.name, method))
    assert not problems, problems[:5]


MACHINE = re.compile(r"^(\d+) ([A-D]): (.*)$")


def _fields(body: str) -> dict[str, str]:
    out = {}
    for part in body.split("; "):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _listed(value: str) -> list[str]:
    raw = str(value or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [x.strip() for x in raw.split(",") if x.strip()]


def test_choice_targets_and_kong_draws():
    """choose 目标必须在候选组内；每次杠执行后必须紧跟 take（杠后补摸）。"""
    problems: list[str] = []
    for md in _cards():
        lines = (md.read_text().split("### Action步骤", 1)[-1].split("```text", 1)[-1]
                 .split("```", 1)[0].splitlines())
        parsed = []
        for raw in lines:
            m = MACHINE.match(raw.strip())
            if m:
                parsed.append((int(m.group(1)), m.group(2), _fields(m.group(3))))
        for idx, (step, seat, fields) in enumerate(parsed):
            choose = str(fields.get("choose") or "")
            if choose.startswith("杠:"):
                target = choose.split(":", 1)[1]
                if target not in _listed(fields.get("gang", "")):
                    problems.append("%s %d %s choose=杠:%s 不在 gang 候选"
                                    % (md.name, step, seat, target))
            elif choose.startswith("吃:"):
                target = choose.split(":", 1)[1]
                if target not in _listed(fields.get("chi", "")):
                    problems.append("%s %d %s choose=吃:%s 不在 chi 候选"
                                    % (md.name, step, seat, target))
            if fields.get("action") == "杠":
                nxt = parsed[idx + 1][2] if idx + 1 < len(parsed) else {}
                if "take" not in nxt:
                    problems.append("%s %d %s 杠后缺 take 补摸" % (md.name, step, seat))
    assert not problems, problems[:10]
