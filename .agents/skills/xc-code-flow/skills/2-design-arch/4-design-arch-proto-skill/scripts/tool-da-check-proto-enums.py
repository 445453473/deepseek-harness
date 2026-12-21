#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hld_proto 枚举表闸门：① 消息带枚举字段的，必须在「① 通知 / 失败码枚举表」有一行
消息名 + XYID + 枚举类型 + 字段；slot 里声明过的常量必须逐条出现在文档。

只读产物，只写 runtime 报告。退出码 0 通过，1 有缺口。
"""

from __future__ import annotations
import sys

import argparse
import re
from pathlib import Path

import yaml

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text  # noqa: E402
from server import hld_proto_contract  # noqa: E402


def frozen_enum_issues(text: str, values: dict) -> list[str]:
    errors = []
    found = False
    try:
        for header, rows in hld_proto_contract.tables(text):
            if not {"消息", "XYID", "枚举类型", "常量", "值"}.issubset(header):
                continue
            found = True
            for row in rows:
                enum, constant, value = row["枚举类型"], row["常量"], row["值"]
                if enum in {"", "—", "-"}:
                    continue
                domain = values.get(enum)
                if not isinstance(domain, dict) or constant not in domain:
                    errors.append(f"枚举值域缺失：{enum}.{constant}")
                elif str(domain[constant]) != value:
                    errors.append(f"枚举值不一致：{enum}.{constant}")
    except ValueError as exc:
        errors.append(str(exc))
    if not found:
        errors.append("协议概要缺枚举表")
    return errors


def enum_coverage_issues(text: str, enum_fields: dict, declared: dict) -> list[str]:
    try:
        frozen = hld_proto_contract.parse(text)
        if not frozen["freeze_table"]:
            return ["协议概要缺冻结表"]
        rows = [row for header, rows in hld_proto_contract.tables(text)
                if {"消息", "XYID", "枚举类型", "常量", "值"}.issubset(header) for row in rows]
    except ValueError as exc:
        return [str(exc)]
    errors = []
    for msg, fields in enum_fields.items():
        if msg not in frozen["messages"]:
            continue
        xyid = frozen["messages"][msg]["xyid"]
        for field, enum in (fields or {}).items():
            if not any(row["消息"].split(".")[-1] == msg and row["XYID"] == str(xyid)
                       and row["枚举类型"] == enum for row in rows):
                errors.append(f"{msg}.{field} 缺枚举表行（XYID={xyid}，枚举 {enum}）")
    for key, constants in declared.items():
        msg, _, field = str(key).partition(".")
        enum = (enum_fields.get(msg) or {}).get(field)
        xyid = str((frozen["messages"].get(msg) or {}).get("xyid") or "")
        values = constants if isinstance(constants, (set, list, tuple)) else [constants]
        for constant in values:
            if not enum or not xyid or not any(row["消息"].split(".")[-1] == msg and row["XYID"] == xyid and row["枚举类型"] == enum
                                   and row["常量"] == str(constant) for row in rows):
                errors.append(f"枚举声明未承接：{key} {constant}")
    return errors


def load(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(read_text(path)) or {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args()

    module = Path(args.module_dir)
    arch = module / "2-arch" if (module / "2-arch").is_dir() else module
    runtime = arch / "runtime"
    hld = arch / "hld_proto.md"
    vocab = load(runtime / "slot_vocab.yaml")

    errors: list[str] = []
    text = ""
    if not hld.is_file():
        errors.append("缺 %s" % hld)
    else:
        text = read_text(hld)
        if vocab.get("enum_values"):
            errors.extend(frozen_enum_issues(text, vocab["enum_values"]))
        elif not any({"消息", "XYID", "枚举类型", "常量", "值"}.issubset(header)
                     for header, _rows in hld_proto_contract.tables(text)):
            errors.append("协议概要缺枚举表")
        declared = {}
        for path in [runtime / "slots.yaml"]:
            for _atom, rec in (load(path).get("atoms") or {}).items():
                for key, const in ((rec or {}).get("enums") or {}).items():
                    declared.setdefault(str(key), set()).add(str(const))
        errors.extend(enum_coverage_issues(text, vocab.get("enum_fields") or {}, declared))

    report = runtime / "proto_enum_check.md"
    lines = ["# hld_proto 枚举表校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    lines += ["- %s" % e for e in errors] if errors else ["- 无"]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors[:20]:
            print("- %s" % e)
        print("report=%s" % report)
        return 1
    print("OK report=%s" % report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
