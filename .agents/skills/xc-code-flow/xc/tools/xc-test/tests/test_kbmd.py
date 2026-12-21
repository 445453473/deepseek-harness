# -*- coding: utf-8 -*-
import pytest

from core import kbmd

DOC = """# 标题
> 用途；谁写；谁读

## 元信息
| 键 | 值 |
| --- | --- |
| 用例ID | X-001-M01 |
| 锚点 | 是 |
| 基于用例 | — |
| 配置引用 | CFG-a、CFG-b |

## 挂阶
| 用例ID | 阶ID | 备注 |
| --- | --- | --- |
| X-001 | OP-NJ-DRAW | a\\|b |
| X-002 | — | — |

## 说明
| 随便 | 写 |
| --- | --- |
| 1 | 2 |
"""


def test_meta_types_and_empty():
    fm, probs = kbmd.meta(DOC)
    assert probs == []
    assert fm == {"case_id": "X-001-M01", "anchor": True, "based_on": None, "config": ["CFG-a", "CFG-b"]}


def test_meta_rejects_frontmatter_and_unknown_key():
    assert "frontmatter" in kbmd.meta("---\na: 1\n---\n# t\n")[1][0]
    _, probs = kbmd.meta("# t\n\n## 元信息\n| 键 | 值 |\n| --- | --- |\n| 审核 | x |\n")
    assert probs == ["元信息未知键: 审核"]


def test_table_translates_headers_and_skips_notes():
    doc = kbmd.parse(DOC)
    assert doc["title"] == "标题" and doc["purpose"].startswith("用途")
    assert "说明" not in doc["sections"]
    rows = kbmd.table(doc, "挂阶")
    assert rows == [{"case_id": "X-001", "stage_id": "OP-NJ-DRAW", "note": "a|b"}, {"case_id": "X-002"}]


def test_strict_errors():
    with pytest.raises(kbmd.KbmdError, match="未知表头"):
        kbmd.table("## a\n| 怪 |\n| --- |\n| 1 |\n", "a")
    with pytest.raises(kbmd.KbmdError, match="一节只能一张表"):
        kbmd.table("## a\n| 键 |\n| --- |\n| 1 |\n\n| 值 |\n| --- |\n| 2 |\n", "a")
    with pytest.raises(kbmd.KbmdError, match="缺节"):
        kbmd.table("## a\n", "b")


def test_render_meta_roundtrip():
    items = [("case_id", "C"), ("anchor", False), ("kb_ref", None), ("config", [])]
    text = "\n".join(["# t", ""] + kbmd.render_meta(items))
    fm, probs = kbmd.meta(text)
    assert not probs and fm == {"case_id": "C", "anchor": False, "kb_ref": None, "config": []}
