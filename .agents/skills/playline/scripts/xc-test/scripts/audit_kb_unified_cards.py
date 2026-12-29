#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审计 KB `*/data/*.md` 是否仍为「一体卡」（含机读番型ID 或 ## 期望结算）。

默认只报告；`--apply` 才拆写（先备份到同目录 `.unified-bak/`，不伪造数据）。
用法（在 xc-test 根或任意 cwd）：
  python3 scripts/audit_kb_unified_cards.py
  python3 scripts/audit_kb_unified_cards.py --apply
  python3 scripts/audit_kb_unified_cards.py --base 42320 --feature fan
"""
from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import artifacts, markdown, paths  # noqa: E402
from features.fan import scenario_settle  # noqa: E402


@dataclass
class Hit:
    base: str
    feature: str
    case_id: str
    data_path: Path
    reasons: list[str]
    can_split: bool
    note: str = ""


def _h2_titles(text: str) -> list[str]:
    return [ln[3:].strip() for ln in text.splitlines() if ln.startswith("## ")]


def _scan_card(base: str, feature: str, data_path: Path) -> Hit | None:
    text = artifacts.read_text(data_path)
    case_id = data_path.stem
    reasons: list[str] = []
    if ("| 番型ID |" in text) or ("| 番型 ID |" in text):
        reasons.append("含机读番型ID")
    if "期望结算" in _h2_titles(text):
        reasons.append("含##期望结算")
    if not reasons:
        return None
    settle_path = paths.kb_settlement(base, feature, case_id)
    can_split = feature == "fan" and ("期望结算" in reasons or "含机读番型ID" in reasons)
    note = ""
    if settle_path.is_file():
        note = "已有 settlement；apply 时备份后以 split 结果覆盖 settlement（scenario 去结算字段）"
    else:
        note = "无 settlement；apply 时可写出"
    if feature != "fan":
        can_split = False
        note = "非 fan：只列清单，不自动拆"
    return Hit(base, feature, case_id, data_path, reasons, can_split, note)


def iter_hits(bases: list[str] | None, feature: str | None) -> list[Hit]:
    root = paths.KB_ROOT
    if not root.is_dir():
        return []
    hits: list[Hit] = []
    for base_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if bases and base_dir.name not in bases:
            continue
        for feat_dir in sorted(p for p in base_dir.iterdir() if p.is_dir()):
            if feature and feat_dir.name != feature:
                continue
            data_dir = feat_dir / "data"
            if not data_dir.is_dir():
                continue
            for card in sorted(data_dir.glob("*.md")):
                hit = _scan_card(base_dir.name, feat_dir.name, card)
                if hit:
                    hits.append(hit)
    return hits


def _backup(path: Path, bak_root: Path) -> Path:
    bak_root.mkdir(parents=True, exist_ok=True)
    dest = bak_root / path.name
    n = 1
    while dest.exists():
        dest = bak_root / ("%s.%d" % (path.name, n))
        n += 1
    shutil.copy2(path, dest)
    return dest


def apply_split(hit: Hit) -> list[str]:
    """保守拆分：备份 data（及已有 settlement）后写 scenario + settlement。不编造绑定/结算行。"""
    if not hit.can_split:
        return ["skip: 不可自动拆 (%s)" % hit.note]
    text = artifacts.read_text(hit.data_path)
    scenario, settlement = scenario_settle.split_scenario_settlement(text, hit.case_id)
    if not settlement.strip():
        return ["skip: split 未产出 settlement（缺绑定/期望结算内容）"]
    # 拆后 scenario 仍含禁字段 → 不写
    leftover = scenario_settle.scenario_bind_problems(scenario)
    if leftover:
        return ["skip: split 后 scenario 仍有问题: %s" % "；".join(leftover)]
    settle_probs = scenario_settle.settlement_problems(settlement)
    if settle_probs:
        return ["skip: split 后 settlement 不完整: %s" % "；".join(settle_probs)]

    bak = hit.data_path.parent / ".unified-bak"
    msgs = ["backup data → %s" % _backup(hit.data_path, bak)]
    settle_path = paths.kb_settlement(hit.base, hit.feature, hit.case_id)
    if settle_path.is_file():
        msgs.append("backup settlement → %s" % _backup(settle_path, bak))
    settle_path.parent.mkdir(parents=True, exist_ok=True)
    artifacts.write_text(hit.data_path, scenario if scenario.endswith("\n") else scenario + "\n")
    artifacts.write_text(settle_path, settlement if settlement.endswith("\n") else settlement + "\n")
    msgs.append("wrote scenario + settlement")
    return msgs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="审计/拆分 KB 一体卡")
    ap.add_argument("--apply", action="store_true", help="备份后自动拆可拆项；默认只报告")
    ap.add_argument("--base", action="append", default=[], help="限定基座（可重复）")
    ap.add_argument("--feature", default=None, help="限定 feature（默认全部）")
    args = ap.parse_args(argv)

    hits = iter_hits(args.base or None, args.feature)
    if not hits:
        print("[audit] 未发现一体卡（data 无机读番型ID / ##期望结算）")
        return 0

    print("[audit] 发现 %d 张一体卡：" % len(hits))
    for h in hits:
        flag = "可拆" if h.can_split else "仅清单"
        print("- %s/%s/%s [%s] %s | %s" % (
            h.base, h.feature, h.case_id, flag, "、".join(h.reasons), h.note))

    if not args.apply:
        print("[audit] dry-run；加 --apply 才备份拆写")
        return 1 if hits else 0

    applied = skipped = 0
    for h in hits:
        for msg in apply_split(h):
            print("  %s/%s: %s" % (h.base, h.case_id, msg))
            if msg.startswith("skip"):
                skipped += 1
            elif msg.startswith("wrote"):
                applied += 1
    print("[audit] apply 完成：wrote≈%d，skip≈%d（见上）" % (applied, skipped))
    return 0 if applied or not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
