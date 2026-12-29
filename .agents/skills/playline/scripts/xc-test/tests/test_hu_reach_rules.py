# -*- coding: utf-8 -*-
"""非预期胡窗检测的玩法口径：点炮开关、打出财神不可胡、规则包 `hu` 段接入 kb --check。"""
from __future__ import annotations

from core import paths
from features.operation import cardgen, codec, reach
from features.shared.game_ctx import expand_tiles
from tests.kb_env import skip_unless_base


def _parsed(base: str, name: str, *pairs: tuple[str, str]):
    ctx = cardgen.build_ctx(base)
    text = (paths.base_dir(base) / "operation" / "data" / name).read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new, 1)
    return codec.parse_case_data(text, ctx.catalog), ctx


def test_seven_pairs_discard_detected_only_when_discard_allowed():
    parsed, ctx = _parsed("10001", "NJ-DRAW-001.md", ("9筒×2 中\n", "9筒×2 东\n"))
    opts = reach.hu_options({"forms": ["standard", "seven_pairs"]})
    assert any("D 暗手 + 东" in x for x in reach.unexpected_hu(parsed, ctx.catalog, **opts))
    opts = reach.hu_options({"forms": ["standard", "seven_pairs"], "discard": False})
    assert reach.unexpected_hu(parsed, ctx.catalog, **opts) == []


@skip_unless_base("42320")
def test_joker_discard_not_huable_when_disabled():
    parsed, ctx = _parsed("42320", "GD-GANG-019.md")
    joker = ctx.catalog.value("白板")
    pool = sorted({t.value for t in ctx.catalog.tiles})
    hits = reach.unexpected_hu(parsed, ctx.catalog, joker=joker, pool=pool, forms=("standard",))
    assert any("打 白板" in x for x in hits)
    assert not any("打 白板" in x for x in reach.unexpected_hu(
        parsed, ctx.catalog, joker=joker, pool=pool, forms=("standard",), joker_discard_hu=False))


@skip_unless_base("42320")
def test_kb_check_reports_self_draw_hu_window():
    parsed, ctx = _parsed("42320", "GD-GANG-007.md", ("2条×2 3条×2 4条 9条\n", "1条 2条×2 3条×2 4条\n"))
    assert any("非预期自摸窗" in x for x in cardgen.hu_reach_problems(parsed, ctx))


def test_explicit_empty_hu_on_self_draw_is_asserted_no_window():
    ctx = cardgen.build_ctx("10001")
    hand = expand_tiles("1万 2万 3万 4万 5万 6万 7万 8万 9万 1条×3 2筒", ctx.catalog)
    bare = codec.ParsedCase(
        hands={0: hand},
        steps=[codec.ActionLine(1, "A", {"take": "2筒", "power": "[出牌]", "play": "2筒"})],
    )
    asserted = codec.ParsedCase(
        hands={0: hand},
        steps=[codec.ActionLine(1, "A", {"take": "2筒", "power": "[出牌]", "hu": "[]", "play": "2筒"})],
    )
    assert any("非预期自摸窗" in x for x in reach.unexpected_hu(bare, ctx.catalog))
    assert reach.unexpected_hu(asserted, ctx.catalog) == []


def test_explicit_empty_hu_is_asserted_no_window():
    swap = ("9筒×2 中\n", "9筒×2 东\n")
    opts = reach.hu_options({"forms": ["standard", "seven_pairs"]})
    parsed, ctx = _parsed("10001", "NJ-DRAW-001.md", swap, ("2 B: take=南", "2 D: power=[]; hu=[]\n2 B: take=南"))
    assert reach.unexpected_hu(parsed, ctx.catalog, **opts) == [], "卡面 hu=[] 即断言无胡窗（规则挡住）"
    parsed, ctx = _parsed("10001", "NJ-DRAW-001.md", swap, ("2 B: take=南", "2 D: power=[]\n2 B: take=南"))
    assert any("D 暗手 + 东" in x for x in reach.unexpected_hu(parsed, ctx.catalog, **opts))
