# -*- coding: utf-8 -*-
"""轻量 Markdown 表格词法（GFM 管道表，`\\|` 为单元格内竖线）；机读规范见 core.kbmd。"""
from __future__ import annotations

import re
from typing import Any


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


def _is_sep(line: str) -> bool:
    cells = _cells(line)
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def parse_tables(text: str) -> list[list[dict[str, str]]]:
    """返回文档内所有表格；每张表是 dict 行列表（表头为 key）。"""
    lines = text.splitlines()
    tables: list[list[dict[str, str]]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and _is_sep(lines[i + 1]):
            headers = _cells(lines[i])
            rows: list[dict[str, str]] = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _cells(lines[i])
                if len(cells) < len(headers):
                    cells += [""] * (len(headers) - len(cells))
                rows.append({h.strip("`").strip(): v.strip("`").strip() for h, v in zip(headers, cells)})
                i += 1
            tables.append(rows)
            continue
        i += 1
    return tables


def first_table(text: str, required: list[str]) -> list[dict[str, str]]:
    for table in parse_tables(text):
        if not table:
            continue
        keys = set(table[0].keys())
        if all(any(r == k or r in k for k in keys) for r in required):
            return table
    return []


def section_text(text: str, heading: str) -> str:
    """取某个二级标题下的正文（不含子标题结构解析）。"""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            inside = line.strip() == "## " + heading.strip()
            continue
        if inside:
            if line.startswith("## "):
                break
            out.append(line)
    return "\n".join(out).strip()


def sub_section(text: str, heading: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("### "):
            inside = line.strip() == "### " + heading.strip()
            continue
        if inside:
            if line.startswith("### "):
                break
            out.append(line)
    return "\n".join(out).strip()


def fenced_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if current is None:
                current = []
            else:
                blocks.append("\n".join(current))
                current = None
            continue
        if current is not None:
            current.append(line)
    return blocks


def kv_table(text: str) -> dict[str, Any]:
    """`| 项 | 值 |` 两列表 → dict。"""
    out: dict[str, Any] = {}
    for table in parse_tables(text):
        if not table:
            continue
        columns = list(table[0].keys())
        if len(columns) != 2:
            continue
        key_col, value_col = columns[0], columns[1]
        for row in table:
            key = str(row.get(key_col, "")).strip()
            if key:
                out[key] = str(row.get(value_col, "")).strip()
    return out
