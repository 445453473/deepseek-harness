#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_logic_host_protocol.py - 按替换表修复 logic-host 源码中的旧协议命名

deploy_template.py 覆盖服务端系列目录后，logic-host 的源码可能仍引用旧协议命名，
导致编译失败。本脚本扫描这些文件，按 protocol_renames.json 自动替换。

用法:
  py -3 sync_logic_host_protocol.py [--logic-host-dir <dir>] [--check] [--module-dir <dir>] [--renames <json>]

  --logic-host-dir  logic-host 目录路径（默认自动推断）
  --renames         替换表 JSON（默认同目录 protocol_renames.json；缺失即跳过）
  --check           只检查不修改
  --module-dir      写预检日志到 <module_dir>/runtime/gates/server/verify/

退出码:
  0 = 已同步（无需替换）/ 已修复
  1 = error（文件缺失等）
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone, timedelta

_BJT = timezone(timedelta(hours=8))

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SKILL_ROOT = os.path.abspath(os.path.join(_SCRIPT_DIR, "..", "..", ".."))
_COMMON = os.path.join(_SKILL_ROOT, "xc", "tools", "common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
from bootstrap import workspace_root

_PROJECT_ROOT = str(workspace_root())

_DEFAULT_LOGIC_HOST = os.path.join(
    _PROJECT_ROOT,
    "xcodeDev", "game", "local-dev", "logic-host",
)

# 扫描的文件扩展名
_SCAN_EXTS = {".cpp", ".h", ".txt"}

# 替换表外置：默认读同目录 protocol_renames.json（[["旧","新"], ...]）。
# 引擎不写死任何玩法命名；缺失时视为无需替换。
_DEFAULT_RENAMES = os.path.join(_SCRIPT_DIR, "protocol_renames.json")


def load_renames(path):
    """读替换表 JSON，返回 [(old, new), ...]；缺失/为空返回空列表。"""
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        log("[WARN] 替换表读取失败，按空表处理: %s  %s" % (path, exc))
        return []
    pairs = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            pairs.append((str(item[0]), str(item[1])))
    return pairs


def log(msg):
    ts = datetime.now(tz=_BJT).strftime("%H:%M:%S")
    print("[sync] %s  %s" % (ts, msg))


def apply_renames(content, renames):
    """对内容按从长到短顺序应用替换，返回 (新内容, 变更列表)"""
    sorted_renames = sorted(renames, key=lambda x: len(x[0]), reverse=True)
    changes = []
    for old, new in sorted_renames:
        if old in content:
            count = content.count(old)
            content = content.replace(old, new)
            changes.append({"old": old, "new": new, "count": count})
    return content, changes


def scan_file(filepath, renames, dry_run=False):
    """扫描单个文件，返回变更列表"""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        log("[FAIL] 读取失败: %s  %s" % (filepath, e))
        return None

    new_content, changes = apply_renames(content, renames)
    if not changes:
        return []

    if not dry_run:
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(new_content)
        except Exception as e:
            log("[FAIL] 写入失败: %s  %s" % (filepath, e))
            return None

    return changes


def scan_logic_host(logic_host_dir, renames, dry_run=False):
    """扫描 logic-host 目录下所有目标文件"""
    if not os.path.isdir(logic_host_dir):
        log("[FAIL] logic-host 目录不存在: %s" % logic_host_dir)
        return None

    results = []
    total_changes = 0

    # 扫描 CMakeLists.txt + src/ 下的 .cpp/.h
    scan_files = []
    cmake_file = os.path.join(logic_host_dir, "CMakeLists.txt")
    if os.path.isfile(cmake_file):
        scan_files.append(cmake_file)

    src_dir = os.path.join(logic_host_dir, "src")
    if os.path.isdir(src_dir):
        for name in os.listdir(src_dir):
            filepath = os.path.join(src_dir, name)
            if os.path.isfile(filepath):
                ext = os.path.splitext(name)[1]
                if ext in _SCAN_EXTS:
                    scan_files.append(filepath)

    for filepath in scan_files:
        rel_path = os.path.relpath(filepath, _PROJECT_ROOT)
        changes = scan_file(filepath, renames, dry_run)
        if changes is None:
            results.append({"file": rel_path, "status": "error"})
        elif len(changes) == 0:
            pass  # 已同步，不输出
        else:
            total_changes += sum(c["count"] for c in changes)
            status = "fixed" if not dry_run else "mismatch"
            results.append({
                "file": rel_path,
                "status": status,
                "changes": changes,
            })
            for c in changes:
                log("  %s: %s -> %s (%d处)" % (
                    rel_path, c["old"], c["new"], c["count"]
                ))

    return results, total_changes


def write_preflight_log(module_dir, results, total_changes):
    """写预检日志"""
    if not module_dir:
        return
    verify_dir = os.path.join(
        module_dir, "runtime", "gates", "server", "verify"
    )
    os.makedirs(verify_dir, exist_ok=True)

    ts = datetime.now(tz=_BJT).strftime("%Y-%m-%dT%H-%M-%S")
    log_path = os.path.join(verify_dir, "protocol-sync-%s.json" % ts)

    data = {
        "timestamp": datetime.now(tz=_BJT).isoformat(),
        "total_changes": total_changes,
        "status": "fixed" if total_changes > 0 else "synced",
        "files": results,
    }

    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="同步 logic-host 协议命名")
    parser.add_argument("--logic-host-dir", default=_DEFAULT_LOGIC_HOST,
                        help="logic-host 目录路径")
    parser.add_argument("--check", action="store_true",
                        help="只检查不修改")
    parser.add_argument("--module-dir", default=None,
                        help="写预检日志到 <module_dir>/runtime/gates/server/verify/")
    parser.add_argument("--renames", default=_DEFAULT_RENAMES,
                        help="替换表 JSON（缺省同目录 protocol_renames.json）")
    args = parser.parse_args()

    renames = load_renames(args.renames)
    log("扫描目录: %s" % os.path.relpath(args.logic_host_dir, _PROJECT_ROOT))
    if not renames:
        log("[OK] 未配置替换表（%s），跳过" % os.path.relpath(args.renames, _PROJECT_ROOT))
        sys.exit(0)
    if args.check:
        log("模式: 只检查 (--check)")

    result = scan_logic_host(args.logic_host_dir, renames, args.check)
    if result is None:
        log("[FAIL] 扫描失败")
        sys.exit(1)

    results, total_changes = result

    if total_changes == 0:
        log("[OK] 已同步，无需替换")
    else:
        if args.check:
            log("[WARN] 发现 %d 处旧命名（--check 未修改）" % total_changes)
        else:
            log("[OK] 已修复 %d 处替换" % total_changes)

    if args.module_dir:
        write_preflight_log(args.module_dir, results, total_changes)

    sys.exit(0)


if __name__ == "__main__":
    main()
