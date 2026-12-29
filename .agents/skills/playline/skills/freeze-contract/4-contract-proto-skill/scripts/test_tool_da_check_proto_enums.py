#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""proto-enums 契约：带枚举字段的消息必须在 hld_proto 枚举表出现。"""

from __future__ import annotations

import os
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-da-check-proto-enums.py")
SPEC = importlib.util.spec_from_file_location("check_proto_enums", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_hld_enum_values_are_checked_against_complete_baseline():
    text = ("| 消息 | XYID | 枚举类型 | 常量 | 值 |\n"
            "| --- | --- | --- | --- | --- |\n| MsgNotify | 100 | NotifyFlag | kStart | 1 |\n")
    values = {"NotifyFlag": {"kStart": 1, "kStop": 2}}
    assert MODULE.frozen_enum_issues(text, values) == []
    assert any("不一致" in issue for issue in MODULE.frozen_enum_issues(text.replace("| 1 |", "| 9 |"), values))
    assert any("缺失" in issue for issue in MODULE.frozen_enum_issues(text, {}))
    assert any("缺枚举表" in issue for issue in MODULE.frozen_enum_issues("# 概要", values))


def test_malformed_enum_table_is_rejected():
    text = "| 消息 | XYID | 枚举类型 | 常量 | 值 |\n| --- | --- | --- | --- | --- |\n| MsgX | 1 | E | A |\n"
    assert any("列数" in issue for issue in MODULE.frozen_enum_issues(text, {}))


def test_enum_coverage_matches_exact_hld_message_number_and_constant():
    text = ("| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgX | 800 | S→C | ① | state | flag |\n\n"
            "| 消息 | XYID | 枚举类型 | 常量 | 值 |\n| --- | --- | --- | --- | --- |\n"
            "| pkg.MsgX | 800 | EnumX | kRight | 1 |\n")
    mapping = {"MsgX": {"flag": "EnumX"}}
    declared = {"MsgX.flag": "kRight"}
    assert MODULE.enum_coverage_issues(text, mapping, declared) == []
    wrong_number = text.replace("| pkg.MsgX | 800 |", "| pkg.MsgX | 8000 |")
    assert MODULE.enum_coverage_issues(wrong_number, mapping, declared)
    wrong_name = text.replace("| pkg.MsgX | 800 |", "| pkg.MsgXX | 800 |")
    assert MODULE.enum_coverage_issues(wrong_name, mapping, declared)
    wrong_constant = text.replace("| kRight |", "| kWrong |") + "\n说明：kRight\n"
    assert MODULE.enum_coverage_issues(wrong_constant, mapping, declared)


def test_same_field_multiple_declared_constants_are_all_checked():
    text = ("| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgX | 800 | S→C | ① | state | flag |\n\n"
            "| 消息 | XYID | 枚举类型 | 常量 | 值 |\n| --- | --- | --- | --- | --- |\n"
            "| MsgX | 800 | EnumX | kOne | 1 |\n")
    mapping = {"MsgX": {"flag": "EnumX"}}
    declared = {"MsgX.flag": {"kOne", "kTwo"}}
    errors = MODULE.enum_coverage_issues(text, mapping, declared)
    assert any("kTwo" in error for error in errors)
    complete = text + "| MsgX | 800 | EnumX | kTwo | 2 |\n"
    assert MODULE.enum_coverage_issues(complete, mapping, declared) == []


def test_declared_constant_cannot_use_wrong_xyid():
    text = ("| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgX | 800 | S→C | ① | state | flag |\n\n"
            "| 消息 | XYID | 枚举类型 | 常量 | 值 |\n| --- | --- | --- | --- | --- |\n"
            "| MsgX | 800 | EnumX | kOne | 1 |\n"
            "| MsgX | 801 | EnumX | kTwo | 2 |\n")
    errors = MODULE.enum_coverage_issues(text, {"MsgX": {"flag": "EnumX"}}, {"MsgX.flag": {"kOne", "kTwo"}})
    assert any("kTwo" in error for error in errors)


def test_cli_uses_hld_without_slots_or_registry(tmp_path):
    arch = tmp_path / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "hld_proto.md").write_text(
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
        "| MsgX | 800 | S→C | ① | state | flag |\n\n"
        "| 消息 | XYID | 枚举类型 | 常量 | 值 |\n| --- | --- | --- | --- | --- |\n"
        "| MsgX | 800 | EnumX | kStart | 1 |\n", encoding="utf-8")
    (runtime / "slot_vocab.yaml").write_text(yaml.safe_dump({
        "enum_fields": {"MsgX": {"flag": "EnumX"}},
        "enum_values": {"EnumX": {"kStart": 1, "kStop": 2}},
    }), encoding="utf-8")
    assert _run(tmp_path).returncode == 0
    (arch / "hld_proto.md").write_text(
        (arch / "hld_proto.md").read_text(encoding="utf-8").replace("| kStart | 1 |", "| kStart | 9 |"),
        encoding="utf-8")
    assert _run(tmp_path).returncode == 1


def _setup(root: Path, hld: str) -> Path:
    module = root / "42324"
    arch = module / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "hld_proto.md").write_text(hld, encoding="utf-8")
    (runtime / "registry.yaml").write_text(
        yaml.safe_dump({"version": 1, "protocol": [{"id": "MSG-X", "name": "MsgX", "xyid": 800}]}),
        encoding="utf-8",
    )
    (runtime / "slot_vocab.yaml").write_text(
        yaml.safe_dump({"version": 1, "enum_fields": {"MsgX": {"flag": "EnumX"}}}),
        encoding="utf-8",
    )
    return module


def _run(module: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "# proto\n\n| MsgX | 800 | EnumX | flag |\n")
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "# proto\n\n（无枚举表）\n")
        r = _run(module)
        assert r.returncode == 1
        assert "MsgX" in r.stdout + r.stderr

    print("PASS proto enums")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
