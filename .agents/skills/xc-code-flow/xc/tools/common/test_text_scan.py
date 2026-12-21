# -*- coding: utf-8 -*-
"""契约测试：text_scan 公共实现的递归取串与标识符抽取。"""
from __future__ import annotations

import re

import text_scan

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def test_walk_strings_collects_nested_leaves():
    value = {"a": "x", "b": ["y", {"c": "z"}], "d": 1, "e": None}
    assert list(text_scan.walk_strings(value)) == ["x", "y", "z"]


def test_extract_idents_strips_parens_and_dedups():
    cell = "Foo（注释） Bar(Baz) Foo override stub"
    assert text_scan.extract_idents(cell, IDENT_RE, {"Baz"}) == ["Foo", "Bar"]


def test_extract_idents_keeps_order():
    assert text_scan.extract_idents("B A B C", IDENT_RE, set()) == ["B", "A", "C"]
