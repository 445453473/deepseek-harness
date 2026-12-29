#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-verify-apply-code-patches
# @layer: tool
# @stage: accept-build
# @profile: -
# @purpose: 对 land-source 生成的源码应用结构化补丁（锚点精确替换，幂等、可诊断）
# @owners: tools/test-verify

"""源码结构化补丁应用器。

用途：
  land-source 生成的代码位于 gitignore 目录（如 xcodeDev/gen/<id>/server），
  为验证补充的埋点会随重新生成丢失。本工具把这些埋点固化为补丁文件，
  在每次构建前幂等应用。

补丁格式（JSON）：
  {
    "version": 1,
    "name": "follow-circle-logging",
    "description": "ST-008 跟庄圈日志补点",
    "edits": [
      {
        "id": "followcircle-start-log",
        "file": "src/game_hzmj/xiaoshanmj_server/com_game/game_com_play.cpp",
        "anchor": "<原文本，必须在文件中唯一出现>",
        "replacement": "<替换后的文本>"
      }
    ]
  }

判定规则（幂等）：
  - 目标文件不存在                 -> skipped（本系列无该路径，不算失败）
  - replacement 已存在            -> already_applied（跳过）
  - anchor 唯一出现               -> applied（替换）
  - anchor 出现 0 次或多次         -> 失败（代码漂移，需人工核对）

用法：
  py -3 scripts/test-verify/tool-verify-apply-code-patches.py \
    --patch <补丁.json> --code-root <gen 代码根> [--dry-run] [--json]

退出码：
  0 = 全部 applied 或 already_applied
  1 = 有失败项（锚点漂移 / 文件缺失）
  2 = 参数错误或补丁格式非法
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))


def now_bjt() -> str:
    return datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S CST")


def load_patch(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ValueError("补丁读取失败: %s" % e)
    if not isinstance(doc, dict):
        raise ValueError("补丁必须是 JSON 对象")
    edits = doc.get("edits")
    if not isinstance(edits, list) or not edits:
        raise ValueError("补丁缺 edits 列表")
    for i, edit in enumerate(edits):
        if not isinstance(edit, dict):
            raise ValueError("edits[%d] 不是对象" % i)
        for key in ("file", "anchor", "replacement"):
            if not str(edit.get(key) or "").strip():
                raise ValueError("edits[%d] 缺 %s" % (i, key))
    return doc


def apply_edit(edit: dict, code_root: Path, dry_run: bool) -> dict:
    """应用单条编辑，返回 {id, status, detail}。"""
    rel = str(edit.get("file") or "").replace("\\", "/")
    anchor = str(edit.get("anchor") or "")
    replacement = str(edit.get("replacement") or "")
    edit_id = str(edit.get("id") or rel)
    target = (code_root / rel).resolve()

    result = {"id": edit_id, "file": rel, "status": "", "detail": ""}
    if not target.is_file():
        # 多逻辑系列共用补丁目录：本系列无该路径则跳过（非失败），避免 ynmjong 等误报（D1）
        result["status"] = "skipped"
        result["detail"] = "文件不存在（本系列跳过）: %s" % target
        return result

    try:
        text = target.read_text(encoding="utf-8")
    except OSError as e:
        result["status"] = "failed"
        result["detail"] = "读取失败: %s" % e
        return result

    if replacement in text:
        result["status"] = "already_applied"
        return result

    count = text.count(anchor)
    if count == 0:
        result["status"] = "failed"
        result["detail"] = "锚点未找到（代码已漂移，需核对后更新补丁）"
        return result
    if count > 1:
        result["status"] = "failed"
        result["detail"] = "锚点出现 %d 次，不唯一（需加长锚点）" % count
        return result

    if dry_run:
        result["status"] = "would_apply"
        return result

    target.write_text(text.replace(anchor, replacement, 1), encoding="utf-8")
    result["status"] = "applied"
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="对生成代码应用结构化补丁（幂等）")
    ap.add_argument("--patch", required=True, help="补丁 JSON 路径")
    ap.add_argument("--code-root", required=True, help="代码根（补丁里的 file 相对此目录）")
    ap.add_argument("--dry-run", action="store_true", help="只检查不写入")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    patch_path = Path(args.patch).resolve()
    code_root = Path(args.code_root).resolve()
    if not patch_path.is_file():
        print("[失败] 补丁不存在: %s" % patch_path, file=sys.stderr)
        return 2
    if not code_root.is_dir():
        print("[失败] 代码根不存在: %s" % code_root, file=sys.stderr)
        return 2
    try:
        patch = load_patch(patch_path)
    except ValueError as e:
        print("[失败] %s" % e, file=sys.stderr)
        return 2

    rows = [apply_edit(e, code_root, args.dry_run) for e in patch["edits"]]
    failed = [r for r in rows if r["status"] == "failed"]
    skipped = [r for r in rows if r["status"] == "skipped"]
    summary = {
        "patch": patch.get("name") or patch_path.stem,
        "code_root": str(code_root),
        "generated_at": now_bjt(),
        "dry_run": bool(args.dry_run),
        "total": len(rows),
        "applied": sum(1 for r in rows if r["status"] == "applied"),
        "already_applied": sum(1 for r in rows if r["status"] == "already_applied"),
        "would_apply": sum(1 for r in rows if r["status"] == "would_apply"),
        "skipped": len(skipped),
        "failed": len(failed),
        "edits": rows,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print("[%s] 补丁 %s -> %s" % (
            "DRY" if args.dry_run else "OK", summary["patch"], code_root))
        for r in rows:
            tag = {"applied": "已应用", "already_applied": "已存在",
                   "would_apply": "待应用", "skipped": "跳过",
                   "failed": "失败"}.get(r["status"], r["status"])
            print("  %-10s %-28s %s" % (tag, r["id"], r["detail"] or ""))
        print("  合计 %d：已应用 %d / 已存在 %d / 待应用 %d / 跳过 %d / 失败 %d" % (
            summary["total"], summary["applied"], summary["already_applied"],
            summary["would_apply"], summary["skipped"], summary["failed"]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
