#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-da-check-routes
# @purpose: 核对已声明的原卡分流覆盖和引用，不决定业务归属。
"""用法：tool-da-check-routes.py --module-dir <模块> --routes <分流文件> --modules <模块列表>。"""
import argparse
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
                if (p / "xc" / "tools" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import requirement_cards as cards


def check_routes(data: dict, card_ids: set[str], modules: set[str]) -> list[str]:
    if not isinstance(data, dict) or not isinstance(data.get("cards"), dict):
        return ["分流 cards 必须是映射"]
    entries = data["cards"]
    errors = ["原卡未分流：%s" % card for card in sorted(card_ids - set(entries))]
    errors += ["未知原卡：%s" % card for card in sorted(set(entries) - card_ids)]
    for card, item in entries.items():
        if not isinstance(item, dict):
            errors.append("%s: 分流项必须是对象" % card)
            continue
        extra = set(item) - {"modules", "evidence", "excluded", "pending"}
        if extra:
            errors.append("%s: 未知字段 %s" % (card, ",".join(sorted(extra))))
        selected = item.get("modules")
        if not isinstance(selected, list) or any(not isinstance(x, str) for x in selected):
            errors.append("%s: modules 必须是字符串列表" % card)
            continue
        if len(selected) != len(set(selected)):
            errors.append("%s: 模块重复" % card)
        unknown = set(selected) - modules
        if unknown:
            errors.append("%s: 未知模块 %s" % (card, ",".join(sorted(unknown))))
        if not str(item.get("evidence") or "").strip():
            errors.append("%s: 缺依据" % card)
        if not selected and not str(item.get("excluded") or "").strip():
            errors.append("%s: 缺排除依据" % card)
        if str(item.get("pending") or "").strip() not in {"", "无", "—"}:
            errors.append("%s: 存在未决项" % card)
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--routes", required=True)
    parser.add_argument("--modules", required=True, help="允许的模块名，英文逗号分隔")
    args = parser.parse_args()
    try:
        docs = cards.read_delivery(Path(args.module_dir) / "1-spec")
        ids = {card["id"] for doc in docs for card in doc["cards"]}
        if not ids:
            raise ValueError("需求交付无编号原卡")
        data = yaml.safe_load(Path(args.routes).read_text(encoding="utf-8-sig"))
        errors = check_routes(data, ids, {x.strip() for x in args.modules.split(",") if x.strip()})
    except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
        errors = ["输入不可读取：%s" % exc]
    for error in errors:
        print("FAIL " + error)
    print("分流检查：%s，问题 %d" % ("失败" if errors else "通过", len(errors)))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
