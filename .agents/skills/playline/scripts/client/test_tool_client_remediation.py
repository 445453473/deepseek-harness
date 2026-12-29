# -*- coding: utf-8 -*-
"""remediation 清单：多报告聚合、按文件分组、change set 关联。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("tool_client_remediation", HERE / "tool-client-remediation.py")
R = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(R)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _json(path: Path, data: dict) -> None:
    _write(path, json.dumps(data, ensure_ascii=False))


def _fixture(tmp_path: Path) -> Path:
    client = tmp_path / "client"
    mod = tmp_path / "42332"
    _write(mod / "change.yaml",
           "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
           "project_info:\n  client_code_root: '%s'\n" % client)
    target = "assets/42320/script/layer/Foo.ts#Foo.bar"
    _write(mod / "blueprint/runtime/client_change_set.yaml", yaml.safe_dump({
        "changes": [{
            "atom": "AT-ST-001-001", "stage": "ST-001", "action": "edit",
            "change": "override-baseline", "target": target,
            "target_ref": {"file": "assets/42320/script/layer/Foo.ts", "symbol": "Foo.bar"},
            "how": "做某事",
        }],
    }, allow_unicode=True))
    rt4 = mod / "land-source/runtime"
    _json(rt4 / "client_change_check.json", {"gaps": [
        {"kind": "change_symbol_missing", "detail": target + " 目标符号不存在"}]})
    _json(rt4 / "client_ownership_check.json", {"violations": [
        {"kind": "undeclared_change", "detail": "script/layer/Foo.ts#Foo.baz 未声明"}]})
    _json(rt4 / "client_dup_symbol_check.json", {"findings": [
        {"kind": "DUP_02_undeclared", "file": "script/layer/Foo.ts",
         "symbol": "Foo.bar", "detail": "Foo.bar 有 2 个实现"}]})
    _json(rt4 / "client_eslint_check.json", {"remaining": [
        {"file": str(client / "assets/42320/script/layer/Foo.ts"), "line": 12,
         "message": "No magic number: 2424"}]})
    return mod


def test_collect_groups_by_file_and_links_change_set(tmp_path):
    mod = _fixture(tmp_path)
    result = R.collect(mod)
    rows = result["files"]["assets/42320/script/layer/Foo.ts"]
    kinds = {r["kind"] for r in rows}
    assert {"change_symbol_missing", "undeclared_change", "DUP_02_undeclared",
            "eslint"} <= kinds
    change = next(r for r in rows if r["kind"] == "change_symbol_missing")
    assert change["atom"] == "AT-ST-001-001"
    assert change["stage"] == "ST-001"
    assert change["action"].startswith("补代码")
    dup = next(r for r in rows if r["kind"] == "DUP_02_undeclared")
    assert "合并" in dup["action"]


def test_render_has_totals_and_file_sections(tmp_path):
    mod = _fixture(tmp_path)
    text = R.render(R.collect(mod))
    assert "# land-source 修复清单" in text
    assert "## 分类计数" in text
    assert "### `assets/42320/script/layer/Foo.ts`" in text
