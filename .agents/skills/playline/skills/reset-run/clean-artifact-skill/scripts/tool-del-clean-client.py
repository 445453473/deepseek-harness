#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@xc.asset tool-del-clean-client
@purpose 按已确认清单备份并清理客户端文件。
用法: py -3 tool-del-clean-client.py --root <目录> --plan <清单> --backup-dir <仓库外目录> [--apply]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(root: Path, items: list[dict]) -> list[dict]:
    root = root.resolve(strict=True)
    if not root.is_dir() or not isinstance(items, list) or not items:
        raise ValueError("客户端目录或清理清单无效")
    result = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("清单条目必须是对象")
        name = str(item.get("path") or "").replace("\\", "/")
        rel = PurePosixPath(name)
        if not name or rel.is_absolute() or ".." in rel.parts or re.match(r"^[A-Za-z]:", name):
            raise ValueError("清理路径必须是目录内相对路径: %s" % name)
        path = root.joinpath(*rel.parts)
        if not _inside(path.resolve(), root) or path.is_symlink() or not path.is_file():
            raise ValueError("清理目标必须是目录内的普通文件: %s" % name)
        if path.resolve() in seen:
            raise ValueError("清理目标重复: %s" % name)
        seen.add(path.resolve())
        raw = path.read_bytes()
        expected = str(item.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or _digest(raw) != expected:
            raise ValueError("文件指纹不匹配: %s" % name)
        action = item.get("action")
        new = None
        if action == "replace":
            replacements = item.get("replacements")
            if not isinstance(replacements, list) or not replacements:
                raise ValueError("替换项不能为空: %s" % name)
            new = raw
            for replacement in replacements:
                old = replacement.get("old")
                value = replacement.get("new")
                if not isinstance(old, str) or not old or not isinstance(value, str):
                    raise ValueError("替换文本无效: %s" % name)
                old_bytes = old.encode("utf-8")
                if new.count(old_bytes) != 1:
                    raise ValueError("替换文本必须唯一匹配: %s" % name)
                new = new.replace(old_bytes, value.encode("utf-8"), 1)
            if new == raw:
                raise ValueError("替换后没有变化: %s" % name)
        elif action != "delete":
            raise ValueError("未知清理动作: %s" % action)
        result.append({"path": path, "relative": rel, "sha256": expected, "action": action, "new": new})
    return result


def execute(root: Path, plan: list[dict], backup_root: Path, apply: bool) -> Path | None:
    root = root.resolve(strict=True)
    backup_root = backup_root.resolve(strict=True)
    if not backup_root.is_dir() or _inside(backup_root, root):
        raise ValueError("备份目录无效")
    for entry in plan:
        path = entry["path"]
        if not path.is_file() or path.is_symlink() or not _inside(path.resolve(), root) or _digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError("目标已变化，停止清理: %s" % path)
    for entry in plan:
        print("[%s] %s" % (entry["action"], entry["path"]))
    if not apply:
        return None
    archive = backup_root / ("client-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    archive.mkdir()
    for entry in plan:
        dst = archive.joinpath(*entry["relative"].parts)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(entry["path"], dst)
        if _digest(dst.read_bytes()) != entry["sha256"]:
            raise ValueError("备份校验失败: %s" % dst)
    for entry in plan:
        if _digest(entry["path"].read_bytes()) != entry["sha256"]:
            raise ValueError("备份后目标已变化，停止清理: %s" % entry["path"])
    for entry in plan:
        if entry["action"] == "delete":
            entry["path"].unlink()
        else:
            entry["path"].write_bytes(entry["new"])
    print("[backup] %s" % archive)
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按已确认清单清理客户端文件")
    parser.add_argument("--root", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--backup-dir", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        repo = Path(__file__).resolve().parents[4]
        backup = Path(args.backup_dir).resolve(strict=True)
        if _inside(backup, repo):
            raise ValueError("备份必须位于仓库外")
        data = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("清单版本无效")
        plan = prepare(Path(args.root), data.get("items"))
        execute(Path(args.root), plan, backup, args.apply)
        print("[OK] %s %d 项" % ("已清理" if args.apply else "预检", len(plan)))
        return 0
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print("[ERR] %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
