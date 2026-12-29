# -*- coding: utf-8 -*-
from core import markdown

DOC = """
# t

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | X-1 |
| 动作 | chi |

## 4 人

### 初始手牌

```text
A：1万 2万
B：3万
```

| 项 | 值 |
| --- | --- |
| 支持 | 是 |
"""


def test_kv_table_parses_two_column_tables():
    kv = markdown.kv_table(markdown.section_text(DOC, "语义定义"))
    assert kv["用例ID"] == "X-1"
    assert kv["动作"] == "chi"


def test_sections_and_blocks():
    assert "A：1万" in markdown.sub_section(markdown.section_text(DOC, "4 人"), "初始手牌")
    blocks = markdown.fenced_blocks(markdown.sub_section(DOC, "初始手牌"))
    assert blocks and "A：1万 2万" in blocks[0]


def test_parse_tables_multiple():
    tables = markdown.parse_tables(DOC)
    assert len(tables) >= 2
    assert any("X-1" in row.values() for table in tables for row in table)
