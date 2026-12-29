# -*- coding: utf-8 -*-

# @xc.asset id: text_scan
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 文本扫描公共实现：递归取串、从表格单元格抽取标识符
# @owners: tools/common

"""文本扫描公共实现：递归收集字符串、从表格单元格抽取标识符。

单一实现，供 contract / blueprint / land-source / review 等脚本引用，避免各处各写一份。
"""
from __future__ import annotations

import re


def walk_strings(value):
    """递归产出字符串、列表、字典里所有字符串叶子。"""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from walk_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from walk_strings(item)


def extract_idents(cell: str, ident_re: re.Pattern[str], skip_symbols) -> list[str]:
    """去掉成对括号内容后按 ident_re 抽取唯一标识符，跳过 skip_symbols 与 override/stub。"""
    cleaned = re.sub(r"（[^）]*）|\([^)]*\)", " ", cell)
    idents: list[str] = []
    for token in ident_re.findall(cleaned):
        if token in skip_symbols or token in {"override", "stub"}:
            continue
        if token not in idents:
            idents.append(token)
    return idents
