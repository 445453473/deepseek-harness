# -*- coding: utf-8 -*-
"""派生番型出稿：改什么还没进 Action 时不要照抄 based_on。"""
from features.fan import hooks


_QIDUI = """# C 七对

## 语义定义

| 项 | 值 |
| --- | --- |
| 番型名 | 七对 |

## 4 人

### 初始手牌

```text
A：1万×2 3万×2 5万×2 7万×2 2筒×2 4筒×2 6筒
B：3万 4万
```

### Action步骤

```text
1 A: take=中; play=中
5 A: take=6筒; power=[胡,出牌]; hu=[6筒]; choose=胡:6筒; result=ok
```

### 终局

组成：胡牌 1万×2 + 3万×2 + 5万×2 + 7万×2
胡张：6筒

## 断言

settlement_full
"""

_MING = """# C 杠上花

## 语义定义

| 项 | 值 |
| --- | --- |
| 番型名 | 杠上花 |

## 4 人

### 初始手牌

```text
A：1万 2万 3万 9万×3 4条 5条 6条 5筒 7筒 8筒 9筒
B：1万 2万 5万 6万 2条 5条×3 6条×2 8条 3筒 发
C：1万 2万×2 4万
D：1万 6万
```

### Action步骤

```text
1 A: take=1筒; play=1筒
2 B: take=南; play=南
3 C: take=中; play=中
4 D: take=9万; play=9万
5 A: power=[碰,杠,过]; peng=[9万]; gang=[9万]; choose=杠:9万
6 A: action=杠; kong=明杠; meld=9万×4; result=ok
7 A: replace=[5筒,7条]; take=5筒; power=[胡,出牌]; hu=[5筒]; choose=胡:5筒; result=ok
```

### 终局

组成：胡牌 123万
胡张：5筒

## 断言

settlement_full
"""


def test_honor_some_rewrites_a_suited_pair():
    text, notes = hooks.diverge_cross_stage(_QIDUI, {
        "title": "# FAN-NJ-HUNQIDUI-POS-01 混七对-正向",
        "changes": [{"项": "字牌", "based_on": "不限", "本用例": "honor=some（数牌+字七对）"}],
    })
    assert any("字牌" in n for n in notes)
    assert "| 番型名 | 混七对 |" in text
    people = text.split("## 4 人", 1)[1]
    assert "1万×2" not in people
    assert "白板×2" in people
    assert "hu=[6筒]" in text


def test_second_kong_is_not_a_copy():
    text, notes = hooks.diverge_cross_stage(_MING, {
        "title": "# FAN-NJ-MING-2-POS-01 双杠上花-正向",
        "changes": [{"项": "连杠", "based_on": "1", "本用例": "2"}],
    })
    assert any("连杠" in n for n in notes)
    assert text != _MING
    assert text.count("kong=") == 2
    assert "kong=补杠" in text
    assert "hu=[5筒]" not in text
    assert "play=4条" in text
    assert "hu=[5条]" in text
    assert "| 番型名 | 双杠上花 |" in text


def test_unknown_delta_keeps_action():
    text, notes = hooks.diverge_cross_stage(_QIDUI, {
        "title": "# X 别的-正向",
        "changes": [{"项": "备注", "based_on": "无", "本用例": "只改说明"}],
    })
    assert text == _QIDUI
    assert notes == []
