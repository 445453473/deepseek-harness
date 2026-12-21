#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: da-check-message-source
# @purpose: 校验 HLD 消息来源与原卡承接。
"""用法：tool-da-check-message-source.py --module-dir <module 或 2-arch>。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import requirement_cards as cards  # noqa: E402
from server import hld_proto_contract  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True, help="<module> 或 <module>/2-arch")
    args = parser.parse_args()
    path = Path(args.module_dir)
    arch = path if path.name == "2-arch" else path / "2-arch"
    errors = []
    count = 0
    try:
        documents = cards.read_delivery(arch.parent / "1-spec")
        ids = {card["id"] for doc in documents for card in doc["cards"]}
        if not ids:
            raise ValueError("需求交付未解析到原卡")
        proto_text = (arch / "hld_proto.md").read_text(encoding="utf-8-sig")
        define_text = (arch / "hld_define.md").read_text(encoding="utf-8-sig")
        result = hld_proto_contract.parse(proto_text)
        errors = hld_proto_contract.issues(result, ids)
        errors.extend(hld_proto_contract.event_issues(define_text, proto_text, result, ids))
        count = sum(row["layer"] in {"②", "③"} for row in result["messages"].values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        errors.append(f"输入不可读取：{exc}")

    lines = ["# 消息来源校验", "", f"结果：{'失败' if errors else '通过'}", "",
             f"②/③ 消息：{count}", "", "## 问题", ""]
    lines.extend(f"- {error}" for error in errors) if errors else lines.append("- 无")
    report = arch / "runtime" / "message_source_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{'FAIL' if errors else 'OK'} issues={len(errors)} report={report}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
