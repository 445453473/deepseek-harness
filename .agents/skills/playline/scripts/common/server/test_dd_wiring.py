# -*- coding: utf-8 -*-
"""dd_wiring：详设焊装声明解析与闭合校验。"""
import importlib.util
import tempfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent / "dd_wiring.py"
SPEC = importlib.util.spec_from_file_location("dd_wiring", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

GOOD = ("### 焊装\n| 一句话 |\n| --- |\n"
        "| `a_step = CreateStep<A>(gi)` |\n| `b_step = CreateStep<B>(gi)` |\n"
        "| `SetFirstStep(a_step)` |\n| `SetResultStep(b_step)` |\n"
        "| `a_step->AddNext(b_step)` |\n### 直接跳转\n无\n## 2. 蓝图\n")


def _write(tmp_path, text):
    path = tmp_path / "dd_init.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_symbol_column_binds_bare_createstep(tmp_path):
    text = (
        "### 焊装\n| 一句话 | 符号 |\n| --- | --- |\n"
        "| `CreateStep<A>(gi)` | a_step |\n| `CreateStep<B>(gi)` | b_step |\n"
        "| `SetFirstStep(a_step)` | — |\n| `SetResultStep(b_step)` | — |\n"
        "| `a_step->AddNext(b_step)` | — |\n### 直接跳转\n无\n## 2. 蓝图\n"
    )
    design = MODULE.load(_write(tmp_path, text))
    assert design["classes"] == {"a_step": "A", "b_step": "B"}
    assert design["edges"]["a_step"]["next"] == ["b_step"]


def test_valid_wiring_is_loaded(tmp_path):
    design = MODULE.load(_write(tmp_path, GOOD))
    assert design["classes"] == {"a_step": "A", "b_step": "B"}
    assert design["edges"]["a_step"]["next"] == ["b_step"]
    assert design["first"] == "a_step" and design["result"] == "b_step"
    assert design["jumps"] == {}


def test_missing_first_result_or_edge_fails(tmp_path):
    for text in (
        GOOD.replace("| `SetFirstStep(a_step)` |\n", ""),
        GOOD.replace("| `SetResultStep(b_step)` |\n", ""),
        GOOD.replace("| `a_step->AddNext(b_step)` |\n", ""),
        GOOD.replace("### 直接跳转\n无\n", ""),
    ):
        with pytest.raises(ValueError):
            MODULE.load(_write(tmp_path, text))


def test_unreachable_and_unknown_refs_fail(tmp_path):
    with pytest.raises(ValueError, match="不可达"):
        MODULE.load(_write(tmp_path, GOOD.replace(
            "| `a_step->AddNext(b_step)` |\n",
            "| `a_step->AddNext(b_step)` |\n| `c_step = CreateStep<C>(gi)` |\n")))
    with pytest.raises(ValueError, match="未声明"):
        MODULE.load(_write(tmp_path, GOOD.replace(
            "| `a_step->AddNext(b_step)` |\n",
            "| `a_step->AddNext(c_step)` |\n")))


def test_jump_table_extends_reachability_and_rejects_unlisted(tmp_path):
    text = GOOD.replace("无\n", "| 来源类 | 目标步骤变量 |\n| --- | --- |\n| A | b_step |\n")
    design = MODULE.load(_write(tmp_path, text))
    assert design["jumps"] == {"A": ["b_step"]}
    with pytest.raises(ValueError, match="无法唯一定位"):
        MODULE.load(_write(tmp_path, text.replace("| A | b_step |", "| Missing | b_step |")))


def test_compare_reports_class_edge_and_step_drift():
    design = {"classes": {"a_step": "A"}, "edges": {"a_step": {"next": [], "next_set": []}},
              "first": "a_step", "result": "a_step", "jumps": {}}
    assert MODULE.compare_design(design, {"a_step": "A"}, {"a_step": {"next": [], "next_set": []}}) == []
    assert MODULE.compare_design(design, {"a_step": "B"}, {"a_step": {"next": [], "next_set": []}})
    code = "SetFirstStep(a_step);\nSetResultStep(a_step);\n"
    assert MODULE.compare_code(design, code, {"a_step": "A"}, {"a_step": {"next": [], "next_set": []}}, {}) == []
    assert MODULE.compare_code(design, "SetFirstStep(other);\nSetResultStep(a_step);\n",
                               {"a_step": "A"}, {"a_step": {"next": [], "next_set": []}}, {})
