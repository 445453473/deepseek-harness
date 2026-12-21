#!/usr/bin/env python3
"""从 dd §1 表机械生成 rule_ledger 初稿（不代替评审）。

每个有「调整/新增」行的 dd 生成一条 manual 规则，landing 指向该篇。
真实断言仍由评审补。主流程不再用契约脚本读这份账。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
                if (p / "xc" / "tools" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import requirement_cards as cards  # noqa: E402

CHANGE_RE = re.compile(r"调整|新增")


def _has_change_row(text: str) -> bool:
    listing = text.split("## 2.", 1)[0]
    for line in listing.splitlines():
        if line.strip().startswith("|") and CHANGE_RE.search(line):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    module = Path(args.module_dir)
    out = module / "3-design" / "runtime" / "rule_ledger.yaml"
    if out.is_file() and not args.force:
        print("SKIP exists: %s" % out)
        return 0
    rules = []
    for p in sorted((module / "3-design" / "server").glob("dd_*.md")):
        text = p.read_text(encoding="utf-8")
        if not _has_change_row(text):
            continue
        match = cards.REFERENCE.search(text)
        token = match.group(0) if match else "###"
        rules.append({
            "id": "RL-%s-01" % p.stem,
            "source": p.name,
            "landing": {"file": p.name, "token": token},
            "manual": True,
            "manual_reason": "从 dd §1 表机械生成，断言待评审补充",
        })
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({"version": 1, "rules": rules}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("OK rules=%d -> %s" % (len(rules), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
